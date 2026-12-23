"""Heizkosten im Takt des Befunds: Zähler und Preise der Anlage lesen, buchen und als Befund ausgeben."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import date
import math
from typing import Any

from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_conversion import EnergyConverter

from .. import strompreis_stand
from ..const import CONF_WP_STROMZAEHLER
from ..helpers import get_oid_value, parse_value
from . import brennstoff, brennstofflauf, heizkosten, waermepumpelauf
from .pflegelauf import geraetename

ART = "heizkosten"
# `52/60` Wärmemenge Heizen heute und `52/62` Wärmemenge Warmwasser heute.
WAERME_HEUTE = {"heizen": waermepumpelauf.TAGESZAEHLER["q"], "ww": waermepumpelauf.WW_HEUTE}


def zaehlerstand(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Der Stromzähler aus Home Assistant in kWh; ohne Wert oder Energieeinheit `None`."""
    zustand = hass.states.get(entity_id) if entity_id else None
    wert = parse_value(zustand.state) if zustand else None
    einheit = zustand.attributes.get("unit_of_measurement") if zustand else None
    if wert is None or not math.isfinite(wert) or einheit not in EnergyConverter.VALID_UNITS:
        return None
    return EnergyConverter.convert(float(wert), einheit, UnitOfEnergy.KILO_WATT_HOUR)


def _messung(
    coordinator: Any, archiv: Any, z: waermepumpelauf.WpZiel, strom: float | None
) -> heizkosten.Messung:
    if z.fct_type == 7:
        return heizkosten.Messung(
            {n: get_oid_value(coordinator, a, z.prefix) for n, a in WAERME_HEUTE.items()},
            strom=strom,
            cop=strompreis_stand.cop(coordinator, archiv.wp_tage(z.prefix), z.prefix),
            taeglich=True,
        )
    werte = waermepumpelauf.zaehler(coordinator, z)
    return heizkosten.Messung({"heizen": werte["wz"]}, strom=werte["sz"], kuehlen=werte["kz"])


def _lager(coordinator: Any, archiv: Any, z: Any) -> dict[str, Any]:
    return brennstofflauf.vorgabe(coordinator, z) | archiv.lager(z.prefix)


def _pelletpreis_steuerung(coordinator: Any, lager: Mapping[str, Any]) -> float | None:
    """`54/0` Kosten Pellets am Hybridmanager in € je t; an anderem Brennstoff ohne Bedeutung."""
    anlage = strompreis_stand.anlage_von(coordinator)
    if lager.get("art") != "pellets" or anlage is None or anlage.hybrid is None:
        return None
    return get_oid_value(coordinator, strompreis_stand.PELLETS["kosten"], anlage.hybrid) or None


def _preise(coordinator: Any, lager: Mapping[str, Any]) -> tuple[float | None, float | None]:
    """€ je Lagereinheit laut Steuerung und laut letzter Lieferung."""
    lieferung = heizkosten.lieferpreis(brennstoff.lieferliste(dict(lager)))
    return _pelletpreis_steuerung(coordinator, lager), lieferung


def messen(
    coordinator: Any, archiv: Any, preis: float | None, strom: float | None, heute: date
) -> None:
    """Je Wärmepumpe und Kessel den neuen Verbrauch zum Preis von jetzt buchen."""
    pumpen = waermepumpelauf.ziele_von(coordinator)
    for z in pumpen:
        # Ein gewählter Zähler gilt der einen Wärmepumpe der Anlage.
        eigener = strom if len(pumpen) == 1 else None
        tage, stand = heizkosten.pumpe_buchen(
            archiv.kosten_tage(z.prefix),
            archiv.kosten_stand.get(z.prefix, {}),
            _messung(coordinator, archiv, z, eigener),
            preis,
            heute,
        )
        archiv.kosten[z.prefix], archiv.kosten_stand[z.prefix] = tage, stand
    for z in brennstofflauf.ziele_von(coordinator):
        lager = _lager(coordinator, archiv, z)
        steuerung, lieferung = _preise(coordinator, lager)
        je_einheit = steuerung or lieferung
        faktor = brennstoff.korrektur(lager)
        heizwert = lager.get("heizwert") or brennstoff.HEIZWERT[lager.get("art", "pellets")]
        grad = lager.get("wirkungsgrad") or brennstoff.WIRKUNGSGRAD
        verbrauch = brennstoff.tagesverbrauch(
            lager,
            archiv.tage_k.get(z.prefix, {}),
            archiv.zaehler(z.prefix),
            mit_korrektur=False,
        )
        archiv.kosten[z.prefix] = heizkosten.brennstoff_buchen(
            archiv.kosten_tage(z.prefix),
            verbrauch,
            heizwert * grad * faktor,
            je_einheit * 100 * faktor if je_einheit else None,
            heute,
        )


def befund(coordinator: Any, archiv: Any, mit_zaehler: bool, heute: date) -> dict[str, Any] | None:
    """Der Kennwert „Heizkosten“; `None`, solange kein Erzeuger etwas gebucht hat."""
    erzeuger, abweichung, ohne_preis = [], None, []
    pumpen = waermepumpelauf.ziele_von(coordinator)
    for z in pumpen:
        geschaetzt = z.fct_type == 7 and not (mit_zaehler and len(pumpen) == 1)
        erzeuger.append((z, {"art": "waermepumpe", "geschaetzt": geschaetzt}))
    for z in brennstofflauf.ziele_von(coordinator):
        lager = _lager(coordinator, archiv, z)
        preise = _preise(coordinator, lager)
        abweichung = abweichung or heizkosten.preise_abweichend(*preise)
        if not any(preise):
            ohne_preis.append(lager.get("art", "pellets"))
        erzeuger.append((z, {"art": lager.get("art", "pellets"), "geschaetzt": False}))
    je_art = Counter(angaben["art"] for _, angaben in erzeuger)
    for z, angaben in erzeuger:
        angaben["name"] = (
            geraetename(coordinator, z.device_id) if je_art[angaben["art"]] > 1 else None
        )
    gebucht = [(angaben, tage) for z, angaben in erzeuger if (tage := archiv.kosten_tage(z.prefix))]
    if not gebucht:
        return None
    raeume = heizkosten.zeitraeume(gebucht, heute)
    return {
        "art": ART,
        "status": "unauffaellig",
        "wert": raeume["heute"]["kosten"],
        "einheit": "€",
        "stufe": "",
        "angaben": {
            "zeitraeume": raeume,
            "pelletpreise": abweichung,
            "ohne_preis": sorted(set(ohne_preis)),
        },
        "grund": None,
    }


def zaehler_der_anlage(options: Mapping[str, Any], host: str) -> str | None:
    """Der gewählte Stromzähler der Wärmepumpe an dieser Steuerung."""
    return str(((options or {}).get(host) or {}).get(CONF_WP_STROMZAEHLER) or "").strip() or None
