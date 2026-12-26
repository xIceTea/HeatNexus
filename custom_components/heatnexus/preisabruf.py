"""Stundenpreise zu einer Preis-Entität: aus ihrem Attribut `data` oder vom Dienst ihrer Integration.

Die Entitäten von Nord Pool und Tibber tragen nur den laufenden Preis; die Preise eines Tages gibt je ein Dienst.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN
from .stromtarif import STUNDE

_LOGGER = logging.getLogger(__name__)

NORDPOOL, TIBBER = "nordpool", "tibber"
DIENSTE = {NORDPOOL: "get_prices_for_date", TIBBER: "get_prices"}
# Die Preise des Folgetags erscheinen am frühen Nachmittag; davor lohnt kein Abruf.
MORGEN_AB = 13
PAUSE = timedelta(minutes=30)
# Ein Liefertag an der Börse zählt in dieser Zeitzone.
BOERSENZEIT = "Europe/Brussels"


@dataclass
class Ablage:
    """Die zuletzt geholten Preise einer Entität und wann der nächste Abruf frühestens läuft."""

    preise: list[dict[str, Any]] = field(default_factory=list)
    fruehestens: datetime | None = None
    gestoert: bool = False


_ABLAGEN: HassKey[dict[str, Ablage]] = HassKey(f"{DOMAIN}_preisabruf")


def _dienst_eintrag(hass: HomeAssistant, entity_id: str) -> er.RegistryEntry | None:
    eintrag = er.async_get(hass).async_get(entity_id)
    if eintrag is None or eintrag.platform not in DIENSTE:
        return None
    # Die gleichnamige Integration aus dem Marketplace kennt den Dienst nicht.
    return (
        eintrag if hass.services.has_service(eintrag.platform, DIENSTE[eintrag.platform]) else None
    )


def kann_tagespreise(hass: HomeAssistant, entity_id: str) -> bool:
    """Ob sich zu dieser Entität die Preise des ganzen Tages lesen lassen."""
    zustand = hass.states.get(entity_id)
    if zustand is None:
        return False
    return bool(zustand.attributes.get("data")) or _dienst_eintrag(hass, entity_id) is not None


@callback
def tagespreise(hass: HomeAssistant, entity_id: str) -> Any:
    """Die Preisliste im Format des Attributs `data`; fehlt etwas, holt es ein Abruf im Hintergrund."""
    zustand = hass.states.get(entity_id)
    if zustand is not None and (daten := zustand.attributes.get("data")):
        return daten
    if (eintrag := _dienst_eintrag(hass, entity_id)) is None:
        return None
    ablage = hass.data.setdefault(_ABLAGEN, {}).setdefault(entity_id, Ablage())
    jetzt = dt_util.utcnow()
    wartet = ablage.fruehestens is not None and jetzt < ablage.fruehestens
    if not wartet and _fehlt(ablage.preise, *_zeitraum()):
        ablage.fruehestens = jetzt + PAUSE
        hass.async_create_background_task(
            _holen(hass, eintrag, ablage), f"{DOMAIN} Strompreise {entity_id}"
        )
    return ablage.preise


def _zeitraum() -> tuple[datetime, datetime]:
    """Heute von 0 Uhr an, ab dem frühen Nachmittag samt dem Folgetag."""
    ort = dt_util.now()
    tage = 2 if ort.hour >= MORGEN_AB else 1
    beginn = dt_util.start_of_local_day(ort.date())
    return beginn, dt_util.start_of_local_day(ort.date() + timedelta(days=tage))


def _fehlt(preise: list[dict[str, Any]], beginn: datetime, ende: datetime) -> bool:
    return (
        not preise or preise[0]["start_time"] > beginn or max(p["end_time"] for p in preise) < ende
    )


async def _holen(hass: HomeAssistant, eintrag: er.RegistryEntry, ablage: Ablage) -> None:
    holen = _nordpool if eintrag.platform == NORDPOOL else _tibber
    beginn, ende = _zeitraum()
    bis, naechste = _veroeffentlicht(await dt_util.async_get_time_zone(BOERSENZEIT))
    preise: list[dict[str, Any]] = []
    fehler: Exception | None = None
    try:
        preise, fehler = await holen(hass, eintrag, beginn, min(ende, bis))
    except Exception as err:
        fehler = err
    if fehler is not None:
        # Eine anhaltende Störung steht einmal als Warnung im Protokoll.
        stufe = logging.DEBUG if ablage.gestoert else logging.WARNING
        satz = "Strompreise zu %s nicht abrufbar: %s"
        if preise:
            satz = "Strompreise zu %s für den Folgetag nicht abrufbar: %s"
        _LOGGER.log(stufe, satz, eintrag.entity_id, fehler)
    ablage.gestoert = fehler is not None
    if preise:
        ablage.preise = preise
    if fehler is None and bis < ende and not _fehlt(preise, beginn, bis):
        # Außerhalb der Börsenzeitzone reicht der Tag über die veröffentlichten Preise hinaus.
        ablage.fruehestens = naechste


def _veroeffentlicht(zone: Any) -> tuple[datetime, datetime]:
    """Bis wann die Börse Preise genannt hat und wann die nächsten kommen."""
    ort = dt_util.utcnow().astimezone(zone)
    heute = ort.replace(hour=0, minute=0, second=0, microsecond=0)
    da = ort.hour >= MORGEN_AB
    naechste = (heute + timedelta(days=int(da))).replace(hour=MORGEN_AB)
    return dt_util.as_utc(heute + timedelta(days=1 + da)), dt_util.as_utc(naechste)


async def _rufen(hass: HomeAssistant, dienst: str, daten: dict[str, Any]) -> dict[str, Any]:
    antwort = await hass.services.async_call(
        dienst, DIENSTE[dienst], daten, blocking=True, return_response=True
    )
    return antwort or {}


def _geraet(hass: HomeAssistant, eintrag: er.RegistryEntry) -> dr.DeviceEntry | None:
    return dr.async_get(hass).async_get(eintrag.device_id) if eintrag.device_id else None


async def _nordpool(
    hass: HomeAssistant, eintrag: er.RegistryEntry, beginn: datetime, ende: datetime
) -> tuple[list[dict[str, Any]], Exception | None]:
    """Je Liefertag ein Aufruf; der Dienst rechnet je MWh, die Entität je kWh.

    Scheitert der Folgetag, kommen die Preise von heute zusammen mit dem Fehler zurück.
    """
    geraet, zone = _geraet(hass, eintrag), await dt_util.async_get_time_zone(BOERSENZEIT)
    gebiet = next((k[1] for k in geraet.identifiers if k[0] == NORDPOOL), None) if geraet else None
    tag, letzter = beginn.astimezone(zone).date(), (ende - STUNDE).astimezone(zone).date()
    preise: list[tuple[Any, Any, float]] = []
    while gebiet and tag <= letzter:
        daten = {"config_entry": eintrag.config_entry_id, "date": tag.isoformat(), "areas": gebiet}
        try:
            antwort = await _rufen(hass, NORDPOOL, daten)
        except Exception as fehler:
            if not preise:
                raise
            return _ordnen(preise), fehler
        preise += [
            (p["start"], p["end"], p["price"] / 1000)
            for p in antwort.get(gebiet) or ()
            if p.get("price") is not None
        ]
        tag += timedelta(days=1)
    return _ordnen(preise), None


async def _tibber(
    hass: HomeAssistant, eintrag: er.RegistryEntry, beginn: datetime, ende: datetime
) -> tuple[list[dict[str, Any]], Exception | None]:
    """Alle Wohnungen des Kontos in einem Aufruf; die Entität gehört zu der mit ihrem Gerätenamen."""
    daten = {"start": beginn.isoformat(), "end": ende.isoformat()}
    wohnungen = (await _rufen(hass, TIBBER, daten)).get("prices") or {}
    geraet = _geraet(hass, eintrag)
    preise = wohnungen.get(geraet.name) if geraet else None
    if preise is None and len(wohnungen) == 1:
        [preise] = wohnungen.values()
    return _ordnen((p["start_time"], None, p["price"]) for p in preise or ()), None


def _ordnen(preise: Iterable[tuple[Any, Any, float]]) -> list[dict[str, Any]]:
    """Nach Beginn sortiert; ohne Ende gilt ein Preis bis zum nächsten, höchstens eine Stunde."""
    zeiten = {}
    for beginn, ende, preis in preise:
        if (start := dt_util.parse_datetime(str(beginn))) is not None and start.tzinfo:
            zeiten[dt_util.as_utc(start)] = (dt_util.parse_datetime(str(ende)), preis)
    starts = sorted(zeiten)
    ergebnis, dauer = [], STUNDE
    for i, start in enumerate(starts):
        ende, preis = zeiten[start]
        if ende is None:
            # Der letzte Eintrag dauert so lange wie der vor ihm.
            dauer = min(starts[i + 1] - start, STUNDE) if i + 1 < len(starts) else dauer
            ende = start + dauer
        ergebnis.append({"start_time": start, "end_time": ende, "price_per_kwh": preis})
    return ergebnis
