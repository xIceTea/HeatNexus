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
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import strompreis, strompreis_stand
from .client.transport import schreibherkunft
from .const import CONF_HYBRIDPREIS, DOMAIN
from .erkennungsstand import laufzeitdaten, systems
from .exceptions import WindhagerError
from .helpers import get_oid_value, parse_value

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
HERKUNFT = "hybridpreis"
TAKT = timedelta(minutes=10)
_LAEUFE = "hybridpreis"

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
        self._speicher, self._sperre, self._kennung = speicher, sperre, kennung

    async def async_load(self) -> dict[str, Any] | None:
        return (await self._speicher.async_load() or {}).get(self._kennung)

    async def async_save(self, merker: dict[str, Any]) -> None:
        async with self._sperre:
            daten = await self._speicher.async_load() or {}
            await self._speicher.async_save({**daten, self._kennung: dict(merker)})

    async def async_remove(self) -> None:
        async with self._sperre:
            daten = dict(await self._speicher.async_load() or {})
            daten.pop(self._kennung, None)
            await (self._speicher.async_save(daten) if daten else self._speicher.async_remove())


async def entfernen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Die Sicherungen eines gelöschten Eintrags; ohne Eintrag stellt niemand mehr zurück."""
    await _speicher(hass, entry).async_remove()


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
        # Die Seriennummer hält die Sicherung bei der Steuerung, auch bei neuer Adresse.
        ablage = Ablage(speicher, sperre, coordinator.client.steuerung_kennung() or host)
        merker = await ablage.async_load() or {}
        if not merker and not eingeschaltet(entry.options or {}, host):
            continue
        lauf = laeufe[host] = Lauf(coordinator, ablage, merker)

        async def takt(_jetzt: datetime | None = None, _lauf=lauf, _host=host) -> None:
            await _takt(hass, entry, _host, _lauf)

        entry.async_on_unload(async_track_time_interval(hass, takt, TAKT))
        entry.async_create_background_task(hass, takt(), f"{DOMAIN} Tagespreis {host}")


async def _takt(hass: HomeAssistant, entry: ConfigEntry, host: str, lauf: Lauf) -> None:
    if lauf.sperre.locked() or not lauf.coordinator.last_update_success:
        return
    async with lauf.sperre:
        try:
            with schreibherkunft(HERKUNFT):
                if eingeschaltet(entry.options or {}, host):
                    preis = tagespreis(hass, entry.options or {}, dt_util.utcnow())
                    lauf.grund = await uebergeben(lauf, preis, dt_util.now().date().isoformat())
                elif lauf.merker:
                    await zuruecksetzen(lauf)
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


async def uebergeben(lauf: Lauf, preis: float | None, heute: str) -> str | None:
    """Den Preis des Tages schreiben, wenn er sich ändert; zurück kommt der Grund, falls nicht."""
    c = lauf.coordinator
    prefix = hybridmanager(c)
    if prefix is None:
        return GRUND_LESEN
    nummer = einziger_tarif(
        ((c.data or {}).get("objects") or {}).get(f"{prefix}{strompreis_stand.TARIFPROGRAMM}")
    )
    if nummer is None:
        return GRUND_PROGRAMM
    adresse = f"{prefix}{strompreis_stand.TARIFE[nummer]}"
    if lauf.merker and lauf.merker["adresse"] != adresse and not await zuruecksetzen(lauf):
        return GRUND_LESEN
    if lauf.merker.get("tag") == heute:
        return lauf.merker.get("grund")
    if get_oid_value(c, BETRIEBSART, prefix) != ECO:
        return GRUND_BETRIEBSART
    if preis is None:
        return GRUND_PREIS
    if (ist := await _tarif_lesen(lauf, adresse)) is None:
        return GRUND_LESEN
    # Steht dort nicht der zuletzt geschriebene Preis, hat ihn jemand geändert; dieser Wert gilt als Sicherung.
    vorher = lauf.merker["vorher"] if lauf.merker.get("neu") == ist else ist
    lauf.merker = {"adresse": adresse, "vorher": vorher, "neu": preis, "tag": heute, "grund": None}
    if ist != preis:
        # Erst sichern, dann schreiben: Ein Abbruch dazwischen verliert den alten Tarif nicht.
        lauf.merker["grund"] = GRUND_FEHLER
        await lauf.ablage.async_save(lauf.merker)
        if await _schreiben(lauf, adresse, preis):
            lauf.merker["grund"] = None
        else:
            _LOGGER.warning("Der Hybridmanager übernimmt den Strompreis %.2f nicht", preis)
    await lauf.ablage.async_save(lauf.merker)
    return lauf.merker["grund"]


async def zuruecksetzen(lauf: Lauf) -> bool:
    """Den gesicherten Tarif zurückschreiben, außer jemand hat ihn inzwischen geändert."""
    adresse, vorher = lauf.merker["adresse"], lauf.merker["vorher"]
    if (ist := await _tarif_lesen(lauf, adresse)) is None:
        return False
    if ist == lauf.merker["neu"] != vorher and not await _schreiben(lauf, adresse, vorher):
        return False
    lauf.merker = {}
    await lauf.ablage.async_remove()
    return True


def stand(entry: ConfigEntry, host: str) -> dict[str, Any] | None:
    """Was die Karte „Strompreis“ zur Übergabe zeigt; ausgeschaltet `None`."""
    lauf = ((laufzeitdaten(entry) or {}).get(_LAEUFE) or {}).get(host)
    if lauf is None or not eingeschaltet(entry.options or {}, host):
        return None
    preis = lauf.merker.get("neu") if lauf.grund is None else None
    return {"preis": None if preis is None else round(preis * 100, 2), "grund": lauf.grund}
