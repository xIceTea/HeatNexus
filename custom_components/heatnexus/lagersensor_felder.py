"""Felder für eigene Sensoren am Brennstofflager: Formular, Übernahme und Prüfung, je Kessel."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from .befund.brennstoff import EINHEIT
from .befund.brennstofflauf import kesselziele, vorgabe, vorgabe_mit_stand
from .befund.lagersensor import OHNE_WERT, einheit_passt
from .befund.lagerzuordnung import (
    AN,
    AUS,
    ENTITAETEN,
    MAX,
    MESSWERT,
    MIN,
    SCHALTER,
    VOLL,
    je_kessel,
    sinn,
)
from .befund.laufzeit import befund_holen
from .const import CONF_LAGERSENSOREN, DOMAIN

# Je Kessel ein Satz Felder; die Texte in translations/ sind für zwei Kessel geschrieben.
KESSEL_MAX = 2
MIN_BESTAND = "min_bestand"
BESTAND_MAX = 1000
SCHALTER_DOMAENEN = ["binary_sensor", "input_boolean"]
MESSWERT_DOMAENEN = ["sensor", "number", "input_number"]

DOPPELT = "lagersensor_doppelt"
BESTAND_FEHLT = "lagersensor_bestand"
VOLL_FEHLT = "lagersensor_voll"
EINHEIT_FREMD = "lagersensor_einheit"
EIGENER_WERT = "lagersensor_eigener"


def schluessel(feld: str, nr: int) -> str:
    """Der Name eines Felds im Formular; ab dem zweiten Kessel mit Nummer."""
    return f"lager_{feld}" if nr == 0 else f"lager_{feld}_{nr + 1}"


def kessel_von(coordinator: Any) -> dict[str, str]:
    """Die Kessel mit Lager, Präfix und Brennstoff, nach Adresse geordnet."""
    if coordinator is None:
        return {}
    ziele = kesselziele(coordinator)[:KESSEL_MAX]
    if not ziele or (archiv := _archiv(coordinator)) is None:
        return {z.prefix: vorgabe(coordinator, z)["art"] for z in ziele}
    return {z.prefix: vorgabe_mit_stand(coordinator, archiv, z)["art"] for z in ziele}


def _archiv(coordinator: Any) -> Any:
    """Das Archiv der Steuerung; es kennt den Brennstoff auch, wenn sie ihn gerade nicht meldet."""
    if (hass := getattr(coordinator, "hass", None)) is None:
        return None
    sammler = befund_holen(hass).sammler.values()
    return next((s.archiv for s in sammler if s.coordinator is coordinator), None)


def felder(kessel: Mapping[str, str], je_anlage: Mapping[str, Any]) -> dict:
    """Die Felder aller Kessel, vorbelegt mit der gespeicherten Zuordnung."""
    gespeichert = je_anlage.get(CONF_LAGERSENSOREN) or {}
    schema: dict = {}
    for nr, (prefix, art) in enumerate(kessel.items()):
        schema |= _felder_je_kessel(nr, EINHEIT[art], gespeichert.get(prefix) or {})
    return schema


def _felder_je_kessel(nr: int, einheit: str, zuordnung: Mapping[str, Any]) -> dict:
    def wahl(feld: str) -> vol.Optional:
        vorschlag = {"suggested_value": zuordnung.get(feld)}
        return vol.Optional(schluessel(feld, nr), description=vorschlag)

    def richtung(art: str) -> vol.Required:
        return vol.Required(schluessel(sinn(art), nr), default=zuordnung.get(sinn(art), AN))

    schalter = EntitySelector(EntitySelectorConfig(domain=SCHALTER_DOMAENEN))
    meldet = SelectSelector(
        SelectSelectorConfig(
            options=[AN, AUS], mode=SelectSelectorMode.DROPDOWN, translation_key="lagerschalter"
        )
    )
    bestand = NumberSelector(
        NumberSelectorConfig(
            min=0,
            max=BESTAND_MAX,
            step=0.01,
            unit_of_measurement=einheit,
            mode=NumberSelectorMode.BOX,
        )
    )
    return {
        wahl(MIN): schalter,
        richtung(MIN): meldet,
        wahl(MIN_BESTAND): bestand,
        wahl(MAX): schalter,
        richtung(MAX): meldet,
        wahl(MESSWERT): EntitySelector(EntitySelectorConfig(domain=MESSWERT_DOMAENEN)),
        wahl(VOLL): bestand,
    }


def _zuordnung(eingabe: Mapping[str, Any], nr: int) -> dict[str, Any]:
    """Die Zuordnung eines Kessels; Angaben ohne ihren Sensor fallen weg."""

    def wert(feld: str) -> Any:
        return eingabe.get(schluessel(feld, nr))

    neu: dict[str, Any] = {f: wert(f) for f in ENTITAETEN if wert(f)}
    neu |= {sinn(art): wert(sinn(art)) or AN for art in SCHALTER if art in neu}
    if MIN in neu and wert(MIN_BESTAND) is not None:
        neu[MIN_BESTAND] = float(wert(MIN_BESTAND))
    if neu and wert(VOLL):
        neu[VOLL] = float(wert(VOLL))
    return neu


def uebernehmen(
    je_anlage: Mapping[str, Any],
    neu: dict[str, Any],
    eingabe: Mapping[str, Any],
    kessel: Sequence[str],
) -> None:
    """Die Zuordnungen in die Optionen setzen; ein Kessel ohne Feld behält seine.

    Ein Kessel, der erst nach dem Öffnen des Dialogs bekannt wurde, hat keine Felder in der Eingabe.
    """
    zuordnungen = dict(je_anlage.get(CONF_LAGERSENSOREN) or {})
    for nr, prefix in enumerate(kessel):
        if schluessel(sinn(MIN), nr) not in eingabe:
            continue
        zuordnungen.pop(prefix, None)
        if zuordnung := _zuordnung(eingabe, nr):
            zuordnungen[prefix] = zuordnung
    if zuordnungen:
        neu[CONF_LAGERSENSOREN] = zuordnungen


def fehler(
    hass: HomeAssistant,
    entry: ConfigEntry,
    optionen: Mapping[str, Any],
    host: str,
    kessel: Mapping[str, str],
) -> tuple[str, str] | None:
    """Was an einer geänderten Zuordnung nicht passt, als Meldung und Feld; `optionen` sind die künftigen."""
    neu = je_kessel(optionen, host)
    if neu == je_kessel(entry.options, host):
        return None
    vergeben = _vergeben(hass, entry, optionen)
    for nr, (prefix, art) in enumerate(kessel.items()):
        zuordnung = neu.get(prefix) or {}
        for feld in ENTITAETEN:
            if feld in zuordnung and vergeben.count(zuordnung[feld]) > 1:
                return DOPPELT, schluessel(feld, nr)
        if befund := _unvollstaendig(hass, zuordnung, art):
            return befund[0], schluessel(befund[1], nr)
    return None


def _vergeben(hass: HomeAssistant, entry: ConfigEntry, optionen: Mapping[str, Any]) -> list[str]:
    """Jede am Lager zugeordnete Entität, über alle Kessel, Steuerungen und Einträge."""
    andere: list[Mapping[str, Any]] = [
        e.options or {}
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != entry.entry_id
    ]
    return [
        zuordnung[feld]
        for stand in (optionen, *andere)
        for host in stand
        for zuordnung in je_kessel(stand, host).values()
        for feld in ENTITAETEN
        if feld in zuordnung
    ]


def _unvollstaendig(
    hass: HomeAssistant, zuordnung: Mapping[str, Any], art: str
) -> tuple[str, str] | None:
    voll, unten = zuordnung.get(VOLL), zuordnung.get(MIN_BESTAND)
    if MAX in zuordnung and not voll:
        return VOLL_FEHLT, VOLL
    if MIN in zuordnung and (unten is None or (voll and unten >= voll)):
        return BESTAND_FEHLT, MIN_BESTAND
    messwert = zuordnung.get(MESSWERT, "")
    eintrag = er.async_get(hass).async_get(messwert)
    if eintrag and eintrag.platform == DOMAIN:
        # Der Vorrat von HeatNexus ist gerechnet; als Messwert hielte er sich selbst fest.
        return EIGENER_WERT, MESSWERT
    zustand = hass.states.get(messwert)
    einheit = zustand.attributes.get("unit_of_measurement") if zustand else None
    if einheit is None and eintrag:
        einheit = eintrag.unit_of_measurement
    if einheit == "%":
        return None if voll else (VOLL_FEHLT, VOLL)
    # Ohne Wert fehlt oft auch die Einheit; dann zählt sie erst mit der ersten Messung.
    if zustand is None or zustand.state in OHNE_WERT:
        return None
    return None if einheit_passt(einheit, art) else (EINHEIT_FREMD, MESSWERT)
