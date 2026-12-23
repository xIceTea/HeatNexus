"""Der Strompreis des Tages als Tarif im Hybridmanager: höchstens ein Schreibvorgang am Tag.

Geschrieben wird nur der Tarif, der laut Zeitprogramm der Steuerung immer gilt; das Programm bleibt unberührt.
Der Wert davor ist gespeichert und kommt zurück, sobald die Funktion ausgeschaltet ist.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import strompreis, strompreis_stand
from .client.transport import schreibherkunft
from .const import CONF_HYBRIDPREIS, DOMAIN
from .erkennungsstand import laufzeitdaten, systems
from .exceptions import WindhagerError
from .helpers import parse_value

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
HERKUNFT = "hybridpreis"
TAKT = timedelta(minutes=10)
_LAEUFE = "hybridpreis"
HINWEIS = "hybridpreis_alter_tarif"

BETRIEBSWAHL, BETRIEBSART = "/50/5/0", "/50/7/0"
KOSTEN_PELLETS = strompreis_stand.PELLETS["kosten"]
# Betriebsart 7: Der Hybridmanager vergleicht die Kosten nur im Eco-Betrieb.
ECO = 7
KLEINSTER, GROESSTER = 0.01, 655.35
# Die Steuerung meldet einen neuen Wert nicht immer schon beim nächsten Lesen.
RUECKLESEN_VERSUCHE = 3
RUECKLESEN_PAUSE_S = 1.0

# Warum heute kein Preis übergeben ist, als Schlüssel für die Karte „Strompreis“.
GRUND_BETRIEBSART = "betriebsart"
GRUND_PROGRAMM = "zeitprogramm"
GRUND_PREIS = "preis"
GRUND_LESEN = "nicht_lesbar"
GRUND_FEHLER = "fehler"


@dataclass
class Lauf:
    """Stand einer Anlage: was gesichert und geschrieben ist und warum gerade nicht geschrieben wird."""

    coordinator: Any
    ablage: Ablage
    merker: dict[str, Any] = field(default_factory=dict)
    grund: str | None = None
    sperre: asyncio.Lock = field(default_factory=asyncio.Lock)


def hybridmanager(coordinator: Any) -> str | None:
    """Der Hybridmanager, der Kosten vergleicht: mit Pelletpreis, Tarifprogramm und Eco-Betrieb."""
    anlage = strompreis_stand.anlage_von(coordinator)
    if anlage is None or anlage.hybrid is None:
        return None
    je_oid = {d.get("oid"): d for d in (coordinator.data or {}).get("devices") or []}
    wahl = je_oid.get(f"{anlage.hybrid}{BETRIEBSWAHL}") or {}
    vorhanden = all(
        f"{anlage.hybrid}{a}" in je_oid for a in (KOSTEN_PELLETS, strompreis_stand.TARIFPROGRAMM)
    )
    return anlage.hybrid if vorhanden and ECO in (wahl.get("allowed") or ()) else None


def eingeschaltet(options: Mapping[str, Any], host: str) -> bool:
    """Ob diese Steuerung den Preis bekommen soll; ohne eingetragenen Strompreis nie."""
    return bool((options.get(host) or {}).get(CONF_HYBRIDPREIS)) and strompreis.eingetragen(options)


def _speicher(hass: HomeAssistant, entry: ConfigEntry) -> Store[dict[str, Any]]:
    return Store(hass, STORE_VERSION, f"{DOMAIN}.hybridpreis_{entry.entry_id}")


class Ablage:
    """Der gesicherte Tarif einer Steuerung; alle Steuerungen des Eintrags teilen sich eine Datei."""

    def __init__(self, speicher: Store[dict[str, Any]], sperre: asyncio.Lock, kennung: str) -> None:
        self._speicher, self._sperre, self.kennung = speicher, sperre, kennung

    async def async_load(self) -> dict[str, Any] | None:
        return (await self._speicher.async_load() or {}).get(self.kennung)

    async def async_save(self, merker: dict[str, Any]) -> None:
        async with self._sperre:
            daten = await self._speicher.async_load() or {}
            await self._speicher.async_save({**daten, self.kennung: dict(merker)})

    async def async_remove(self) -> None:
        async with self._sperre:
            daten = dict(await self._speicher.async_load() or {})
            daten.pop(self.kennung, None)
            await (self._speicher.async_save(daten) if daten else self._speicher.async_remove())


def einziger_tarif(bloecke: Any) -> int | None:
    """Der Tarif (0 bis 4), wenn das Zeitprogramm in der ganzen Woche nur einen nutzt."""
    werte = {
        p.get("value")
        for b in bloecke or ()
        if isinstance(b, Mapping)
        for p in b.get("switchPoints") or ()
    }
    if len(werte) != 1:
        return None
    [wert] = werte
    return int(wert) if isinstance(wert, int | float) and wert in range(5) else None


def tagespreis(hass: HomeAssistant, options: Mapping[str, Any], jetzt: datetime) -> float | None:
    """Der feste Preis oder das Mittel des Tages in der Einheit des Tarifs, je kWh auf zwei Stellen."""
    preise = strompreis.lesen(hass, options, jetzt)
    if preise is None:
        return None
    cent = preise.jetzt if preise.fest else strompreis_stand.tagesmittel(preise.stunden, jetzt)
    return None if cent is None else round(min(max(cent / 100, KLEINSTER), GROESSTER), 2)


async def eintrag_starten(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Je Anlage mit eingeschalteter Funktion oder offener Sicherung einen Takt starten."""
    daten = laufzeitdaten(entry)
    if not daten:
        return
    laeufe: dict[str, Lauf] = daten.setdefault(_LAEUFE, {})
    speicher, sperre = _speicher(hass, entry), asyncio.Lock()
    for system in systems(entry):
        host = system[CONF_HOST]
        coordinator = (daten.get("coordinators") or {}).get(host)
        if coordinator is None or host in laeufe:
            continue
        prefix = hybridmanager(coordinator)
        if prefix is None:
            continue
        # Die Kennung trägt die Seriennummer des Hybridmanagers und übersteht eine neue Adresse.
        kennung = coordinator.client._geraetekennung(prefix)
        ablage = Ablage(speicher, sperre, kennung)
        merker = await ablage.async_load() or {}
        if not merker and not eingeschaltet(entry.options or {}, host):
            continue
        lauf = laeufe[host] = Lauf(coordinator, ablage, merker)

        async def takt(_jetzt: datetime | None = None, _lauf=lauf, _host=host) -> None:
            await _takt(hass, entry, _host, _lauf)

        entry.async_on_unload(async_track_time_interval(hass, takt, TAKT))
        entry.async_create_background_task(hass, takt(), f"{DOMAIN} Tagespreis {host}")


async def _takt(hass: HomeAssistant, entry: ConfigEntry, host: str, lauf: Lauf) -> None:
    # Während des Herunterfahrens sichert Home Assistant verzögert, geschrieben würde sofort.
    if hass.is_stopping or lauf.sperre.locked() or not lauf.coordinator.last_update_success:
        return
    heute = dt_util.now().date().isoformat()
    async with lauf.sperre:
        try:
            with schreibherkunft(HERKUNFT):
                if eingeschaltet(entry.options or {}, host):
                    preis = tagespreis(hass, entry.options or {}, dt_util.utcnow())
                    lauf.grund = await uebergeben(lauf, preis, heute)
                    ir.async_delete_issue(
                        hass, DOMAIN, _hinweis_kennung(entry, lauf.ablage.kennung)
                    )
                elif lauf.merker:
                    kennung = lauf.ablage.kennung
                    if await zuruecksetzen(lauf, heute):
                        ir.async_delete_issue(hass, DOMAIN, _hinweis_kennung(entry, kennung))
                    elif lauf.merker.get("versuch") == heute:
                        _hinweis(hass, entry, kennung, lauf.merker)
        except WindhagerError as fehler:
            lauf.grund = GRUND_FEHLER
            _LOGGER.warning("Strompreis an den Hybridmanager %s gescheitert: %s", host, fehler)


async def _tarif_lesen(lauf: Lauf, adresse: str) -> float | None:
    wert = parse_value(await lauf.coordinator.client.nachlesen(adresse))
    return None if wert is None else round(float(wert), 2)


async def _schreiben(lauf: Lauf, adresse: str, wert: float) -> bool:
    """Schreiben und zurücklesen; `False`, wenn die Steuerung etwas anderes meldet."""
    await lauf.coordinator.client.update(adresse, f"{wert:.2f}")
    for _ in range(RUECKLESEN_VERSUCHE):
        if await _tarif_lesen(lauf, adresse) == wert:
            return True
        await asyncio.sleep(RUECKLESEN_PAUSE_S)
    return False


def _eigener(merker: Mapping[str, Any], ist: float) -> bool:
    """Ob HeatNexus den Wert geschrieben hat; nach einem Abbruch gilt noch der bestätigte davor."""
    return ist in (merker.get("neu"), merker.get("zuletzt"))


async def _heute_erledigt(lauf: Lauf) -> str | None:
    """Der Grund von heute; ein Abbruch nach dem Schreiben klärt sich durch Lesen."""
    m = lauf.merker
    if m.get("grund") == GRUND_FEHLER and await _tarif_lesen(lauf, m["adresse"]) == m["neu"]:
        lauf.merker = m | {"grund": None, "zuletzt": m["neu"]}
        await lauf.ablage.async_save(lauf.merker)
    return lauf.merker.get("grund")


async def uebergeben(lauf: Lauf, preis: float | None, heute: str) -> str | None:
    """Den Preis des Tages schreiben, wenn er sich ändert; zurück kommt der Grund, falls nicht."""
    if lauf.merker.get("tag") == heute:
        return await _heute_erledigt(lauf)
    client = lauf.coordinator.client
    prefix = hybridmanager(lauf.coordinator)
    if prefix is None:
        return GRUND_LESEN
    # Vor dem Schreiben frisch lesen: Der Bestand kann im langsamen Takt Stunden alt sein.
    betriebsart = parse_value(await client.nachlesen(f"{prefix}{BETRIEBSART}"))
    if betriebsart is None:
        return GRUND_LESEN
    if betriebsart != ECO:
        return GRUND_BETRIEBSART
    programm = await client.refresh_object(f"{prefix}{strompreis_stand.TARIFPROGRAMM}")
    if programm is None:
        return GRUND_LESEN
    nummer = einziger_tarif(programm)
    adresse = None if nummer is None else f"{prefix}{strompreis_stand.TARIFE[nummer]}"
    # Ein Tarif, der nicht mehr allein gilt, bekommt zuerst seinen alten Wert zurück.
    if lauf.merker and lauf.merker["adresse"] != adresse and not await zuruecksetzen(lauf, heute):
        return GRUND_FEHLER
    if adresse is None:
        return GRUND_PROGRAMM
    if preis is None:
        return GRUND_PREIS
    if (ist := await _tarif_lesen(lauf, adresse)) is None:
        return GRUND_LESEN
    # Einen fremden Wert hat jemand an der Steuerung eingestellt; er gilt ab jetzt als Sicherung.
    vorher = lauf.merker["vorher"] if lauf.merker and _eigener(lauf.merker, ist) else ist
    lauf.merker = {"adresse": adresse, "vorher": vorher, "neu": preis, "zuletzt": ist, "tag": heute}
    if ist != preis:
        # Erst sichern, dann schreiben: Ein Abbruch dazwischen verliert den alten Tarif nicht.
        lauf.merker["grund"] = GRUND_FEHLER
        await lauf.ablage.async_save(lauf.merker)
        if not await _schreiben(lauf, adresse, preis):
            _LOGGER.warning("Der Hybridmanager übernimmt den Strompreis %.2f nicht", preis)
            return GRUND_FEHLER
    lauf.merker |= {"grund": None, "zuletzt": preis}
    await lauf.ablage.async_save(lauf.merker)
    return None


async def zuruecksetzen(lauf: Lauf, heute: str) -> bool:
    """Den gesicherten Tarif zurückschreiben, außer jemand hat ihn geändert; ein Versuch am Tag."""
    adresse, vorher = lauf.merker["adresse"], lauf.merker["vorher"]
    if (ist := await _tarif_lesen(lauf, adresse)) is None:
        return False
    if ist != vorher and _eigener(lauf.merker, ist):
        if lauf.merker.get("versuch") == heute:
            return False
        lauf.merker["versuch"] = heute
        await lauf.ablage.async_save(lauf.merker)
        if not await _schreiben(lauf, adresse, vorher):
            return False
    lauf.merker = {}
    await lauf.ablage.async_remove()
    return True


def _hinweis_kennung(entry: ConfigEntry, kennung: str) -> str:
    return f"{HINWEIS}_{entry.entry_id}_{kennung}"


def _hinweis(hass: HomeAssistant, entry: ConfigEntry, kennung: str, merker: dict) -> None:
    """Den alten Tarif nennen, wenn HeatNexus ihn nicht selbst zurückstellen konnte."""
    nummer = next(
        n for n, a in enumerate(strompreis_stand.TARIFE, 1) if merker["adresse"].endswith(a)
    )
    ir.async_create_issue(
        hass,
        DOMAIN,
        _hinweis_kennung(entry, kennung),
        is_fixable=False,
        is_persistent=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key=HINWEIS,
        translation_placeholders={"tarif": str(nummer), "preis": f"{merker['vorher']:.2f}"},
    )


async def steuerung_entfernen(hass: HomeAssistant, entry: ConfigEntry, host: str) -> None:
    """Vor dem Entfernen einer Steuerung zurückstellen; gelingt es nicht, bleibt ein Hinweis."""
    lauf = ((laufzeitdaten(entry) or {}).get(_LAEUFE) or {}).pop(host, None)
    if lauf is None:
        return
    async with lauf.sperre:
        if not lauf.merker:
            return
        try:
            with schreibherkunft(HERKUNFT):
                fertig = await zuruecksetzen(lauf, dt_util.now().date().isoformat())
        except WindhagerError:
            fertig = False
        if not fertig:
            _hinweis(hass, entry, lauf.ablage.kennung, lauf.merker)
            lauf.merker = {}
            await lauf.ablage.async_remove()


async def entfernen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Beim Löschen des Eintrags den alten Tarif nennen; die Verbindung ist dann schon zu."""
    speicher = _speicher(hass, entry)
    for kennung, merker in (await speicher.async_load() or {}).items():
        if merker["neu"] != merker["vorher"]:
            _hinweis(hass, entry, kennung, merker)
    await speicher.async_remove()


def stand(entry: ConfigEntry, host: str) -> dict[str, Any] | None:
    """Was die Karte „Strompreis“ zur Übergabe zeigt; ausgeschaltet `None`."""
    lauf = ((laufzeitdaten(entry) or {}).get(_LAEUFE) or {}).get(host)
    if lauf is None or not eingeschaltet(entry.options or {}, host):
        return None
    preis = lauf.merker.get("neu") if lauf.grund is None else None
    return {"preis": None if preis is None else round(preis * 100, 2), "grund": lauf.grund}
