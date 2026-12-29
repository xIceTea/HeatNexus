"""Gespeicherte Verweise auf Entitäten folgen, wenn deren ID umbenannt wird.

Automatik, Wärmequellen, die Fühler unter „Allgemein“ und die Preis-Entitäten halten Entitäts-IDs fest. Ohne Nachziehen zeigten sie nach einer Umbenennung ins Leere.
"""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from . import pelletpreis_felder, strompreis, waermequelle
from .automatik.verwaltung import verwaltung_holen
from .befund.lagerzuordnung import umbenennen
from .const import (
    CONF_AUSSENTEMPERATUR,
    CONF_HEIZRAUM,
    CONF_LAGERSENSOREN,
    CONF_STROMTARIF_QUELLE,
    CONF_WP_STROMZAEHLER,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

AUTOMATIK_FELDER = ("wetter", "pv", "pv_ist", "aussen")
AUTOMATIK_LISTEN = ("raeume", "personen", "fenster", "vorrang")
BEDINGUNG_FELDER = ("quelle", "gegen")
ALLGEMEINE_FELDER = (
    CONF_AUSSENTEMPERATUR,
    CONF_HEIZRAUM,
    strompreis.CONF_ENTITAET,
    pelletpreis_felder.CONF_ENTITAET,
)
ANLAGENFELDER = (CONF_STROMTARIF_QUELLE, CONF_WP_STROMZAEHLER)
_HORCHER = "verweise_horcher"


def automatik_umschreiben(konfig: Mapping[str, Any], alt: str, neu: str) -> dict[str, Any]:
    """Die geänderten Felder einer Automatik; leer, wenn sie `alt` nicht nennt."""
    aenderung: dict[str, Any] = {feld: neu for feld in AUTOMATIK_FELDER if konfig.get(feld) == alt}
    for feld in AUTOMATIK_LISTEN:
        liste = list(konfig.get(feld) or [])
        if alt in liste:
            aenderung[feld] = [neu if eintrag == alt else eintrag for eintrag in liste]
    kurve = konfig.get("heizkurve")
    raeume = list(kurve.get("raeume") or []) if isinstance(kurve, Mapping) else []
    if alt in raeume:
        # Die Verwaltung übernimmt die Felder der Heizkurve einzeln.
        aenderung["heizkurve"] = {"raeume": [neu if raum == alt else raum for raum in raeume]}
    return aenderung


def _anlage_umschreiben(je_anlage: Mapping[str, Any], umbenannt: Mapping[str, str]) -> dict:
    """Die Optionen einer Anlage mit den neuen IDs; jeder Verweis rückt einmal weiter."""
    neu = dict(je_anlage)
    neu |= {f: umbenannt[a] for f in ANLAGENFELDER if (a := je_anlage.get(f, "")) in umbenannt}
    if zuordnungen := je_anlage.get(CONF_LAGERSENSOREN):
        neu[CONF_LAGERSENSOREN] = umbenennen(zuordnungen, umbenannt)
    return neu


def anlagenoptionen_umschreiben(
    optionen: Mapping[str, Any], alt: str, neu: str
) -> dict[str, dict[str, Any]]:
    """Die Optionen je Anlage, die `alt` als Preis, Stromzähler oder Sensor am Lager nennen, mit `neu`."""
    return {
        host: geaendert
        for host, je_anlage in optionen.items()
        if isinstance(je_anlage, Mapping)
        and (geaendert := _anlage_umschreiben(je_anlage, {alt: neu})) != je_anlage
    }


# Fühler einer Wärmequelle neben ihrer Bedingung.
QUELLE_FELDER = ("temperatur", "vorlauf", "ruecklauf")


def optionen_nachziehen(optionen: dict[str, Any], umbenannt: Mapping[str, str]) -> None:
    """Noch nicht gespeicherte Optionen auf die neuen IDs umstellen; `umbenannt` nennt je alter ID die neue."""
    for feld in ALLGEMEINE_FELDER:
        if (alt := optionen.get(feld, "")) in umbenannt:
            optionen[feld] = umbenannt[alt]
    for host, je_anlage in optionen.items():
        if isinstance(je_anlage, Mapping):
            optionen[host] = _anlage_umschreiben(je_anlage, umbenannt)


def bedingung_umschreiben(regel: Mapping[str, Any], alt: str, neu: str) -> dict[str, Any] | None:
    """Die Bedingung mit der neuen ID; `None`, wenn sie `alt` nicht nennt."""
    if not any(regel.get(feld) == alt for feld in BEDINGUNG_FELDER):
        return None
    return {
        schluessel: neu if schluessel in BEDINGUNG_FELDER and wert == alt else wert
        for schluessel, wert in regel.items()
    }


@callback
def verweise_verfolgen(hass: HomeAssistant) -> None:
    """Einmal je Instanz am Entitätsregister horchen."""
    daten = hass.data.setdefault(DOMAIN, {})
    if _HORCHER in daten:
        return

    async def umbenannt(ereignis: Event[er.EventEntityRegistryUpdatedData]) -> None:
        if ereignis.data.get("action") != "update":
            return
        alt, neu = ereignis.data.get("old_entity_id"), ereignis.data.get("entity_id")
        if isinstance(alt, str) and isinstance(neu, str) and alt != neu:
            await verweise_umschreiben(hass, alt, neu)

    daten[_HORCHER] = hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, umbenannt)


async def verweise_umschreiben(hass: HomeAssistant, alt: str, neu: str) -> None:
    """Jeden gespeicherten Verweis auf `alt` auf `neu` umstellen."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        optionen: Mapping[str, Any] = entry.options or {}
        if allgemein := {f: neu for f in ALLGEMEINE_FELDER if optionen.get(f) == alt}:
            hass.config_entries.async_update_entry(entry, options={**optionen, **allgemein})
        if anlagen := anlagenoptionen_umschreiben(entry.options or {}, alt, neu):
            hass.config_entries.async_update_entry(entry, options={**entry.options, **anlagen})
        for sub in waermequelle.subeintraege(entry):
            daten = sub.data or {}
            neue: dict[str, Any] = {f: neu for f in QUELLE_FELDER if daten.get(f) == alt}
            regel = daten.get("bedingung")
            if isinstance(regel, Mapping) and (
                umgeschrieben := bedingung_umschreiben(regel, alt, neu)
            ):
                neue["bedingung"] = umgeschrieben
            if neue:
                hass.config_entries.async_update_subentry(entry, sub, data={**daten, **neue})
    verwaltung = verwaltung_holen(hass)
    await verwaltung.laden()
    for device_id, _konfig in verwaltung.konfigurationen():
        # Eine ungültige Automatik hält die übrigen nicht auf.
        try:
            geaendert = await verwaltung.umschreiben(
                device_id, lambda konfig: automatik_umschreiben(konfig, alt, neu)
            )
        except ValueError as fehler:
            _LOGGER.warning("Automatik %s folgt %s nicht: %s", device_id, neu, fehler)
            continue
        if geaendert:
            _LOGGER.debug("Automatik %s folgt %s -> %s", device_id, alt, neu)
