"""Der Strompreis des Tages als Tarif im Hybridmanager: höchstens ein Schreibvorgang am Tag.

Geschrieben wird nur der Tarif, der laut Zeitprogramm der Steuerung immer gilt; das Programm bleibt unberührt.
Der Wert davor ist gespeichert und kommt zurück, sobald die Funktion ausgeschaltet ist.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from contextlib import suppress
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
from .erkennungsstand import anlagenname, laufzeitdaten, systems
from .exceptions import WindhagerError
from .helpers import get_oid_value, parse_value
from .hinweise import hinweis_kennung
from .speicher import UNLESBAR, ablegen, datei_sichern, sicher_ablegen

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
HERKUNFT = "hybridpreis"
TAKT = timedelta(minutes=10)
_LAEUFE = "hybridpreis"
HINWEIS = "hybridpreis_alter_tarif"

BETRIEBSART = "/50/7/0"
KOSTEN_PELLETS = strompreis_stand.PELLETS["kosten"]
BETRIEBSWAHL, ECO = strompreis_stand.BETRIEBSWAHL, strompreis_stand.ECO
KLEINSTER, GROESSTER = 0.01, 655.35
# Die Steuerung meldet einen neuen Wert nicht immer schon beim nächsten Lesen.
RUECKLESEN_VERSUCHE = 3
RUECKLESEN_PAUSE_S = 1.0
# So oft am Tag versucht HeatNexus, den alten Tarif zurückzustellen.
VERSUCHE = 3
# So viele Takte ruht die Übergabe, wenn erst eine Anfrage das Hindernis gezeigt hat.
RUHE_TAKTE = 5

# Warum heute kein Preis übergeben ist, als Schlüssel für die Karte „Strompreis“.
GRUND_BETRIEBSART = "betriebsart"
GRUND_PROGRAMM = "zeitprogramm"
GRUND_PREIS = "preis"
GRUND_LESEN = "nicht_lesbar"
GRUND_FEHLER = "fehler"


@dataclass
class Lauf:
    """Stand einer Anlage: was gesichert und geschrieben ist und warum gerade nicht geschrieben wird."""

    host: str
    coordinator: Any
    ablage: Ablage
    merker: dict[str, Any] = field(default_factory=dict)
    grund: str | None = None
    # Der Tag, an dem ein gescheitertes Schreiben noch einmal durch Lesen geprüft wurde.
    geprueft: str | None = None
    beendet: bool = False
    ruhe: int = 0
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
    """Die gesicherten Tarife des Eintrags, je Hybridmanager unter seiner dauerhaften Kennung."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._hass = hass
        self._speicher, self._sperre = _speicher(hass, entry), asyncio.Lock()

    async def alle(self) -> dict[str, dict[str, Any]]:
        return dict(await self._speicher.async_load() or {})

    async def zum_melden(self) -> list[dict[str, Any]]:
        """Die gesicherten Tarife für einen Hinweis; eine unlesbare Datei hält das Entfernen nicht auf."""
        try:
            return list((await self.alle()).values())
        except UNLESBAR as fehler:
            _LOGGER.error("Gesicherte Strompreise nicht lesbar: %s", fehler)
            with suppress(OSError):
                await self._hass.async_add_executor_job(datei_sichern, self._speicher.path)
            return []

    async def eigener(self, client: Any, host: str, prefix: str | None) -> dict[str, Any]:
        """Der Merker dieser Steuerung; Seriennummer und Hybridmanager erkennen ihn wieder."""
        for kennung, merker in (await self.alle()).items():
            alt = _praefix(merker["adresse"])
            jetzt = next(
                (p for p in (alt, prefix) if p and client._geraetekennung(p) == kennung), None
            )
            if jetzt is None:
                continue
            neu = merker | {"host": host, "adresse": jetzt + merker["adresse"].removeprefix(alt)}
            if neu != merker:
                await self.sichern(neu)
            return neu
        return {}

    async def sichern(self, merker: dict[str, Any]) -> bool:
        """Ob der Merker in der Datei steht."""
        async with self._sperre:
            daten = {**await self.alle(), merker["kennung"]: dict(merker)}
            return await sicher_ablegen(self._speicher, daten)

    async def loeschen(self, kennung: str) -> None:
        async with self._sperre:
            daten = await self.alle()
            daten.pop(kennung, None)
            await ablegen(self._speicher, daten)


def _praefix(adresse: str) -> str:
    """Der Hybridmanager `/1/<Knoten>/<Funktion>` zur Adresse seines Tarifs."""
    return adresse.rsplit("/", 3)[0]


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
    ablage = Ablage(hass, entry)
    try:
        offen = await ablage.alle()
    except UNLESBAR as fehler:
        # Die Datei nennt die Preise, die zurückgestellt werden müssen; leer beginnen verlöre sie.
        _LOGGER.error("%s: Hybridpreis ruht, Datei nicht lesbar: %s", entry.title, fehler)
        return
    for system in systems(entry):
        host = system[CONF_HOST]
        coordinator = (daten.get("coordinators") or {}).get(host)
        if coordinator is None or host in laeufe:
            continue
        # Beim Start kann Hybridmanager oder Preis noch fehlen; beides prüft der Takt.
        if not offen and not ((entry.options or {}).get(host) or {}).get(CONF_HYBRIDPREIS):
            continue
        lauf = laeufe[host] = Lauf(host, coordinator, ablage)

        async def takt(_jetzt: datetime | None = None, _lauf=lauf) -> None:
            await _takt(hass, entry, _lauf)

        entry.async_on_unload(async_track_time_interval(hass, takt, TAKT))
        entry.async_create_background_task(hass, takt(), f"{DOMAIN} Tagespreis {host}")


def eintrag_stoppen(entry: ConfigEntry) -> None:
    """Keinen Takt mehr schreiben lassen, wenn der Eintrag ohne Entladen verschwindet."""
    for lauf in ((laufzeitdaten(entry) or {}).get(_LAEUFE) or {}).values():
        lauf.beendet = True


async def _takt(hass: HomeAssistant, entry: ConfigEntry, lauf: Lauf) -> None:
    # Während des Herunterfahrens sichert Home Assistant verzögert, geschrieben würde sofort.
    if hass.is_stopping or lauf.sperre.locked() or not lauf.coordinator.last_update_success:
        return
    optionen: Mapping[str, Any] = entry.options or {}
    heute = dt_util.now().date().isoformat()
    async with lauf.sperre:
        if lauf.beendet:
            return
        if lauf.ruhe:
            lauf.ruhe -= 1
            return
        await _merker_laden(hass, entry, lauf)
        try:
            with schreibherkunft(HERKUNFT):
                if eingeschaltet(optionen, lauf.host):
                    preis = tagespreis(hass, optionen, dt_util.utcnow())
                    lauf.grund = await uebergeben(lauf, preis, heute)
                    if lauf.merker and not _versucht(lauf, heute):
                        _hinweis_loeschen(hass, entry, lauf.merker["kennung"])
                elif lauf.merker:
                    await _aufraeumen(hass, entry, lauf, heute)
        except WindhagerError as fehler:
            lauf.grund = GRUND_FEHLER
            _LOGGER.warning("Strompreis an den Hybridmanager %s gescheitert: %s", lauf.host, fehler)


async def _merker_laden(hass: HomeAssistant, entry: ConfigEntry, lauf: Lauf) -> None:
    """Die eigene Sicherung holen; eine fremde unter derselben Adresse wird zum Hinweis."""
    if lauf.merker:
        return
    prefix = hybridmanager(lauf.coordinator)
    lauf.merker = await lauf.ablage.eigener(lauf.coordinator.client, lauf.host, prefix)
    if lauf.merker or prefix is None:
        return
    for merker in (await lauf.ablage.alle()).values():
        if merker["host"] == lauf.host:
            _hinweis(hass, entry, merker)


async def _aufraeumen(hass: HomeAssistant, entry: ConfigEntry, lauf: Lauf, heute: str) -> None:
    """Nach dem Ausschalten zurückstellen; ein gescheiterter Versuch steht als Hinweis da."""
    merker = lauf.merker
    try:
        await zuruecksetzen(lauf, heute)
    finally:
        if not lauf.merker:
            _hinweis_loeschen(hass, entry, merker["kennung"])
        elif _versucht(lauf, heute):
            _hinweis(hass, entry, lauf.merker)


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


async def _heute_erledigt(lauf: Lauf, heute: str) -> str | None:
    """Der Grund von heute; ein Abbruch nach dem Schreiben klärt sich durch einmaliges Lesen."""
    m = lauf.merker
    if m["grund"] == GRUND_FEHLER and lauf.geprueft != heute:
        lauf.geprueft = heute
        if await _tarif_lesen(lauf, m["adresse"]) == m["neu"]:
            lauf.merker = m | {"grund": None, "zuletzt": m["neu"]}
            await lauf.ablage.sichern(lauf.merker)
    return lauf.merker["grund"]


def _versucht(lauf: Lauf, heute: str) -> bool:
    """Ob die Versuche zum Zurückstellen für heute verbraucht sind."""
    return lauf.merker.get("versuche") == [heute, VERSUCHE]


def _hindernis(lauf: Lauf, prefix: str) -> str | None:
    """Was schon der Bestand ausschließt; das spart der Steuerung die Anfragen vor dem Schreiben."""
    c = lauf.coordinator
    if get_oid_value(c, BETRIEBSART, prefix) not in (None, ECO):
        return GRUND_BETRIEBSART
    programm = (c.data.get("objects") or {}).get(f"{prefix}{strompreis_stand.TARIFPROGRAMM}")
    if programm is not None and einziger_tarif(programm) is None and not lauf.merker:
        return GRUND_PROGRAMM
    return None


async def uebergeben(lauf: Lauf, preis: float | None, heute: str) -> str | None:
    """Den Preis des Tages schreiben, wenn er sich ändert; zurück kommt der Grund, falls nicht."""
    if lauf.merker.get("tag") == heute:
        return await _heute_erledigt(lauf, heute)
    client = lauf.coordinator.client
    prefix = hybridmanager(lauf.coordinator)
    if prefix is None:
        return GRUND_LESEN
    if preis is None or (grund := _hindernis(lauf, prefix)):
        return GRUND_PREIS if preis is None else grund
    if _versucht(lauf, heute):
        return GRUND_FEHLER
    lauf.ruhe = RUHE_TAKTE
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
    if (ist := await _tarif_lesen(lauf, adresse)) is None:
        return GRUND_LESEN
    lauf.ruhe = 0
    # Einen fremden Wert hat jemand an der Steuerung eingestellt; er gilt ab jetzt als Sicherung.
    vorher = lauf.merker["vorher"] if lauf.merker and _eigener(lauf.merker, ist) else ist
    bisher = lauf.merker
    lauf.merker = {
        "kennung": client._geraetekennung(prefix),
        "host": lauf.host,
        "adresse": adresse,
        "vorher": vorher,
        "neu": preis,
        "zuletzt": ist,
        "tag": heute,
        "grund": None,
    }
    if ist != preis:
        # Erst sichern, dann schreiben: Ein Abbruch dazwischen verliert den alten Tarif nicht.
        lauf.merker["grund"] = GRUND_FEHLER
        if not await lauf.ablage.sichern(lauf.merker):
            lauf.merker, lauf.ruhe = bisher, RUHE_TAKTE
            return GRUND_FEHLER
        if not await _schreiben(lauf, adresse, preis):
            _LOGGER.warning("Der Hybridmanager übernimmt den Strompreis %.2f nicht", preis)
            return GRUND_FEHLER
    lauf.merker |= {"grund": None, "zuletzt": preis}
    await lauf.ablage.sichern(lauf.merker)
    return None


async def zuruecksetzen(lauf: Lauf, heute: str) -> bool:
    """Den gesicherten Tarif zurückschreiben, außer jemand hat ihn geändert."""
    if _versucht(lauf, heute):
        return False
    m, vorher = lauf.merker, lauf.merker["vorher"]
    tag, bisher = m.get("versuche") or (heute, 0)
    m["versuche"] = [heute, bisher + 1 if tag == heute else 1]
    await lauf.ablage.sichern(m)
    if (ist := await _tarif_lesen(lauf, m["adresse"])) is None:
        return False
    if ist == vorher and m["grund"] == GRUND_FEHLER and m["neu"] != vorher:
        # Ein unbestätigter Preis kann noch ankommen; erst der nächste Takt räumt auf.
        m |= {"grund": None}
        await lauf.ablage.sichern(m)
        return False
    if ist != vorher and _eigener(m, ist) and not await _schreiben(lauf, m["adresse"], vorher):
        return False
    lauf.merker = {}
    await lauf.ablage.loeschen(m["kennung"])
    return True


def _hinweis_kennung(entry: ConfigEntry, kennung: str) -> str:
    return hinweis_kennung(HINWEIS, kennung, entry.entry_id)


def _hinweis_loeschen(hass: HomeAssistant, entry: ConfigEntry, kennung: str) -> None:
    ir.async_delete_issue(hass, DOMAIN, _hinweis_kennung(entry, kennung))


def _hinweis(hass: HomeAssistant, entry: ConfigEntry, merker: Mapping[str, Any]) -> None:
    """Den alten Tarif nennen, wenn HeatNexus ihn nicht selbst zurückstellen konnte."""
    if merker["neu"] == merker["vorher"] == merker["zuletzt"]:
        return
    nummer = next(
        n for n, a in enumerate(strompreis_stand.TARIFE, 1) if merker["adresse"].endswith(a)
    )
    ir.async_create_issue(
        hass,
        DOMAIN,
        _hinweis_kennung(entry, merker["kennung"]),
        is_fixable=False,
        is_persistent=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key=HINWEIS,
        translation_placeholders={
            "anlage": anlagenname(hass, entry, merker["host"]),
            "tarif": str(nummer),
            "preis": f"{merker['vorher']:.2f}",
        },
    )


async def steuerung_entfernen(hass: HomeAssistant, entry: ConfigEntry, host: str) -> None:
    """Vor dem Entfernen einer Steuerung zurückstellen; gelingt es nicht, bleibt ein Hinweis."""
    lauf = ((laufzeitdaten(entry) or {}).get(_LAEUFE) or {}).get(host)
    if lauf is None:
        for merker in await Ablage(hass, entry).zum_melden():
            if merker["host"] == host:
                _hinweis(hass, entry, merker)
        return
    async with lauf.sperre:
        lauf.beendet = True
        await _merker_laden(hass, entry, lauf)
        try:
            with schreibherkunft(HERKUNFT):
                if lauf.merker:
                    await zuruecksetzen(lauf, dt_util.now().date().isoformat())
        except WindhagerError as fehler:
            _LOGGER.warning("Alter Strompreis an %s nicht zurückgestellt: %s", host, fehler)
        # Die Sicherung bleibt: Kommt dieselbe Steuerung wieder, gilt noch ihr alter Tarif.
        if lauf.merker:
            _hinweis(hass, entry, lauf.merker)


async def entfernen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Beim Löschen des Eintrags den alten Tarif nennen; die Verbindung ist dann schon zu."""
    for merker in await Ablage(hass, entry).zum_melden():
        _hinweis(hass, entry, merker)
    await _speicher(hass, entry).async_remove()


def stand(entry: ConfigEntry, host: str) -> dict[str, Any] | None:
    """Was die Karte „Strompreis“ zur Übergabe zeigt; ausgeschaltet `None`."""
    lauf = ((laufzeitdaten(entry) or {}).get(_LAEUFE) or {}).get(host)
    if lauf is None or not eingeschaltet(entry.options or {}, host):
        return None
    preis = lauf.merker.get("neu") if lauf.grund is None else None
    return {"preis": None if preis is None else round(preis * 100, 2), "grund": lauf.grund}
