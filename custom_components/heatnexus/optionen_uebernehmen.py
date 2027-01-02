"""Eingaben der Optionen in den Eintrag übernehmen, für den Options-Dialog und das Panel gleich.

Was eine Eingabe bedeutet, steht nur hier; beide Wege speichern deshalb dasselbe.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from . import (
    abrufwahl,
    aufnehmen,
    lagersensor_felder,
    loeschrecht,
    pelletpreis_felder,
    sparbestand,
    strompreis,
    stromtarif_takt,
)
from .const import (
    ABRUF_FELDER,
    ABRUFMINUTEN,
    CONF_AUSSENTEMPERATUR,
    CONF_HEIZRAUM,
    CONF_IDS_ANPASSEN,
    CONF_LABEL,
    CONF_SPRACHE,
    CONF_SPRACHE_ANLAGE,
    CONF_STARTWERTE,
    CONF_STROMTARIF,
    CONF_STROMTARIF_QUELLE,
    CONF_SYSTEMS,
    CONF_UPDATE_INTERVAL,
    CONF_VORLAGEN,
    CONF_ZUSATZGRUPPEN,
    CONF_ZUSATZWERTE,
    DOMAIN,
    SPRACHE_WIE_HEATNEXUS,
    STARTWERTE_VORGABE,
)
from .formulare import (
    UEBERSTEUERUNG,
    gruppen_aufloesen,
    modbus_lesen,
    normalize_options,
    uebersteuerung_gespeichert,
)
from .geraetetexte import SPRACHE_AUTO
from .migration import entity_ids_umbenennen
from .optionsformular import ALLGEMEINE_SCHALTER, GEMEINSAM
from .verweise import optionen_nachziehen


def _setzen(options: dict[str, Any], schluessel: str, wert: Any, vorgabe: Any) -> None:
    """Einen Wert übernehmen; die unveränderte Vorgabe eines fehlenden Schlüssels bleibt weg.

    Sonst gälte das erste Speichern nach der Einrichtung als Änderung und lüde den Eintrag neu.
    """
    if schluessel in options or wert != vorgabe:
        options[schluessel] = wert


def allgemein_uebernehmen(
    options: dict[str, Any],
    user_input: Mapping[str, Any],
    vorlagen: Mapping[str, str],
    nutzer: Mapping[str, str] | None = None,
) -> None:
    """Die Eingaben aus „Allgemein“; die gemeinsame Sprache verteilt erst `sprache_verteilen`."""
    uebersteuerung = uebersteuerung_gespeichert(options)
    options[CONF_UPDATE_INTERVAL] = int(user_input[CONF_UPDATE_INTERVAL])
    startwerte = int(user_input.get(CONF_STARTWERTE, STARTWERTE_VORGABE))
    _setzen(options, CONF_STARTWERTE, startwerte, STARTWERTE_VORGABE)
    # .get statt [] – ein fehlendes Feld darf den Dialog nicht mit
    # „Unknown error occurred“ abbrechen lassen.
    for schluessel, vorgabe in ALLGEMEINE_SCHALTER:
        _setzen(options, schluessel, bool(user_input.get(schluessel, vorgabe)), vorgabe)
    for schluessel, vorgabe, *_ in UEBERSTEUERUNG:
        wert = float(user_input.get(schluessel, vorgabe))
        _setzen(options, schluessel, wert, uebersteuerung.get(schluessel, vorgabe))
    # Ohne gespeicherte Auswahl gelten alle Vorlagen, auch künftige; „alle“ bleibt deshalb ungespeichert.
    gewaehlt = [v for v in user_input.get(CONF_VORLAGEN, []) if v in vorlagen]
    if CONF_VORLAGEN in options or set(gewaehlt) != set(vorlagen):
        options[CONF_VORLAGEN] = gewaehlt
    options[CONF_SPRACHE] = user_input.get(CONF_SPRACHE, SPRACHE_AUTO)
    options[CONF_SPRACHE_ANLAGE] = user_input.get(CONF_SPRACHE_ANLAGE, SPRACHE_WIE_HEATNEXUS)
    _fuehler_uebernehmen(options, user_input)
    loeschrecht.uebernehmen(options, user_input, nutzer or {})
    strompreis.uebernehmen(options, user_input)
    strompreis.uebernehmen(options, user_input, pelletpreis_felder.VORGABEN)


def _fuehler_uebernehmen(options: dict[str, Any], user_input: Mapping[str, Any]) -> None:
    """Außentemperatur und Fühler Heizraum; ein leeres Feld nimmt die Wahl zurück."""
    for feld in (CONF_AUSSENTEMPERATUR, CONF_HEIZRAUM):
        if gewaehlt := (user_input.get(feld) or "").strip():
            options[feld] = gewaehlt
        else:
            options.pop(feld, None)


def sprache_verteilen(hass: HomeAssistant, entry: ConfigEntry, wahl: str) -> None:
    """Die eigene Wahl gilt nur hier; die gemeinsame geht an jeden anderen Eintrag."""
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        if eintrag.entry_id == entry.entry_id:
            continue
        if (eintrag.options or {}).get(CONF_SPRACHE) != wahl:
            hass.config_entries.async_update_entry(
                eintrag, options={**eintrag.options, CONF_SPRACHE: wahl}
            )


def gemeinsames_verteilen(
    hass: HomeAssistant, entry: ConfigEntry, optionen: Mapping[str, Any]
) -> None:
    """Die gemeinsamen Werte gehen an jeden anderen Eintrag, auch wenn sie dort bisher abwichen."""
    gemeinsam = {s: optionen[s] for s in GEMEINSAM if s in optionen}
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        if eintrag.entry_id == entry.entry_id:
            continue
        vorher = eintrag.options or {}
        neu = {s: w for s, w in vorher.items() if s not in GEMEINSAM} | gemeinsam
        if neu != vorher:
            hass.config_entries.async_update_entry(eintrag, options=neu)


@dataclass(frozen=True)
class Steuerungseingabe:
    """Eine geprüfte Eingabe des Schritts „Steuerung“: Optionen der Anlage und was in ihre Daten gehört."""

    optionen: dict[str, Any]
    bezeichnung: str
    ids_anpassen: bool
    gruppen: list[str]


def steuerung_lesen(
    je_anlage: Mapping[str, Any],
    user_input: Mapping[str, Any],
    kandidaten: list[dict],
    kessel: Sequence[str] = (),
) -> Steuerungseingabe:
    """Die Optionen einer Steuerung aus der Eingabe; was kein Feld hat, bleibt wie gespeichert.

    `kessel` nennt die Kessel, für die das Formular Felder zum Lager hatte.
    """
    user_input = dict(user_input)
    gewaehlt = [user_input.pop(feld, None) for feld in ABRUF_FELDER]
    wahl = next((w for w in gewaehlt if w), None)
    minuten = {s: user_input.pop(s) for s, *_ in ABRUFMINUTEN if s in user_input}
    bezeichnung = (user_input.pop(CONF_LABEL, None) or "").strip()
    ids_anpassen = bool(user_input.pop(CONF_IDS_ANPASSEN, False))
    gruppen = user_input.pop(CONF_ZUSATZGRUPPEN, [])
    modbus_lesen(je_anlage, user_input)
    # Ohne geladene Anlage fehlt der Stromtarif im Formular; die gespeicherte Preis-Entität bleibt.
    if CONF_STROMTARIF not in user_input and CONF_STROMTARIF_QUELLE in je_anlage:
        user_input[CONF_STROMTARIF_QUELLE] = je_anlage[CONF_STROMTARIF_QUELLE]
    # Ohne Kandidaten stand das Feld nicht im Formular. Die gespeicherte
    # Auswahl bleibt dann stehen, statt beim Bestätigen wegzufallen.
    if kandidaten:
        user_input[CONF_ZUSATZWERTE] = gruppen_aufloesen(kandidaten, gruppen)
    else:
        user_input[CONF_ZUSATZWERTE] = list(je_anlage.get(CONF_ZUSATZWERTE, []))
    neu = normalize_options(user_input)
    neu.update({s: je_anlage[s] for s, *_ in UEBERSTEUERUNG if s in je_anlage})
    abrufwahl.uebernehmen(je_anlage, neu, wahl, minuten)
    sparbestand.behalten(je_anlage, neu)
    aufnehmen.behalten(je_anlage, neu)
    lagersensor_felder.uebernehmen(je_anlage, neu, user_input, kessel)
    return Steuerungseingabe(neu, bezeichnung, ids_anpassen, gruppen)


def mit_einzelwerten(
    eingabe: Steuerungseingabe, kandidaten: list[dict], gewaehlt: list[str]
) -> Steuerungseingabe:
    """Dieselbe Eingabe mit einzeln gewählten Zusatzwerten; Unbekanntes fällt weg."""
    bekannt = {k["id"] for k in kandidaten}
    einzeln = [k for k in gewaehlt if k in bekannt]
    return replace(eingabe, optionen={**eingabe.optionen, CONF_ZUSATZWERTE: einzeln})


def steuerungen_uebernehmen(
    hass: HomeAssistant,
    entry: ConfigEntry,
    eingaben: Mapping[str, Steuerungseingabe],
    options: dict[str, Any],
) -> None:
    """Die Eingaben in die Optionen setzen, dazu die Bezeichnungen in die Daten des Eintrags."""
    # Erst alle Optionen: Eine Umbenennung zieht auch die Verweise der anderen Steuerungen nach.
    options.update({host: eingabe.optionen for host, eingabe in eingaben.items()})
    for host, eingabe in eingaben.items():
        bezeichnung_uebernehmen(hass, entry, host, eingabe, options)
        # Erneutes Speichern hebt einen Stopp nach fehlgeschlagener Selbstprüfung auf.
        if eingabe.optionen.get(CONF_STROMTARIF):
            stromtarif_takt.neu_pruefen(hass, entry, host)


def bezeichnung_uebernehmen(
    hass: HomeAssistant, entry: ConfigEntry, host: str, eingabe: Steuerungseingabe, options: dict
) -> None:
    """Die Bezeichnung in die Anlagendaten schreiben; sie gehört nicht zu den Optionen."""
    systeme = entry.data.get(CONF_SYSTEMS, [])
    vorher = next((s for s in systeme if s[CONF_HOST] == host), {})
    neu = dict(vorher)
    # Die Vorgabe ohne gespeicherte Bezeichnung ist die Adresse; sie schreibt nichts fest.
    if eingabe.bezeichnung and eingabe.bezeichnung != (vorher.get(CONF_LABEL) or host):
        neu[CONF_LABEL] = eingabe.bezeichnung
    if eingabe.ids_anpassen and eingabe.bezeichnung:
        alt = vorher.get(CONF_LABEL) or host
        umbenannt = entity_ids_umbenennen(hass, entry, alt, eingabe.bezeichnung)
        # Diese Optionen überschreiben gleich die gespeicherten, in denen die neuen IDs schon stehen.
        optionen_nachziehen(options, umbenannt)
    if neu == vorher:
        return
    neue = [neu if s[CONF_HOST] == host else s for s in systeme]
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_SYSTEMS: neue})
