"""Was eine Änderung der Optionen auslöst: sofort wirksam, neu laden, neu einlesen, Entitäten löschen.

Der Wächter der Optionen handelt nach `aenderungsart`; `folge` sagt dasselbe vor dem Speichern an.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from . import aufnehmen, sparbestand, stilllegung, stromtarif_takt
from .const import CONF_LAGERSENSOREN
from .erkennungsstand import (
    NUR_LAUFZEIT_OPTIONEN,
    abrufvorgaben_ergaenzen,
    laufzeitdaten,
    nur_anzeige_geaendert,
    nur_geaendert,
    nur_oberflaeche_geaendert,
    systems,
    umfang_der_anlage,
    umfang_fingerprint,
)

STROMTARIF = "stromtarif"
ANZEIGE = "anzeige"
LAGERSENSOR = "lagersensor"
OBERFLAECHE = "oberflaeche"
LAUFZEIT = "laufzeit"
SPARBESTAND = "sparbestand"
NEULADEN = "neuladen"

SOFORT = "sofort"
LAEDT_NEU = "laedt_neu"
LIEST_NEU_EIN = "liest_neu_ein"
ENTFERNT = "entfernt_entitaeten"

# Was eine Abwahl löscht statt abschaltet; ohne geladene Anlage bleibt die Zahl offen.
LOESCHENDE_ABWAHL = ("levels", "writable_advanced", "lon", "lon_grundumfang")


def aenderungsart(vorher: dict[str, Any], jetzt: dict[str, Any]) -> str:
    """Zu welcher Gruppe eine Änderung ganz gehört; gemischt oder darüber hinaus lädt sie neu."""
    if stromtarif_takt.nur_stromtarif_geaendert(vorher, jetzt):
        return STROMTARIF
    if nur_anzeige_geaendert(vorher, jetzt):
        return ANZEIGE
    if nur_geaendert(vorher, jetzt, frozenset({CONF_LAGERSENSOREN})):
        return LAGERSENSOR
    if nur_oberflaeche_geaendert(vorher, jetzt) or nur_geaendert(
        vorher, jetzt, aufnehmen.NUR_LISTE
    ):
        return OBERFLAECHE
    if nur_geaendert(vorher, jetzt, NUR_LAUFZEIT_OPTIONEN):
        return LAUFZEIT
    if nur_geaendert(vorher, jetzt, sparbestand.NUR_WAHL) and sparbestand.gleich_wirksam(
        vorher, jetzt
    ):
        return SPARBESTAND
    return NEULADEN


def folge(
    hass: HomeAssistant, entry: ConfigEntry, optionen: Mapping[str, Any], *, daten_neu: bool
) -> dict[str, Any]:
    """Die stärkste Folge dieser Optionen und die Zahl der Entitäten, die das Speichern löscht.

    `daten_neu` heißt: Auch die Daten des Eintrags ändern sich, etwa der Name einer Steuerung.
    Ohne fertig eingelesene Steuerung lässt sich nicht zählen, was eine Abwahl löscht; die Zahl ist dann None.
    """
    daten = laufzeitdaten(entry) or {}
    koordinatoren = daten.get("coordinators") or {}
    vorher = abrufvorgaben_ergaenzen(dict(entry.options or {}), koordinatoren)
    jetzt = abrufvorgaben_ergaenzen(dict(optionen), koordinatoren)
    if not daten_neu and (vorher == jetzt or aenderungsart(vorher, jetzt) != NEULADEN):
        return {"folge": SOFORT, "anzahl": 0}
    weg: set[str] = set()
    liest_neu = unbekannt = False
    # Vor dem Ende des Einlesens ist die Liste der Beschreibungen leer oder halb.
    halb = {*(daten.get("einlesen_offen") or ()), *(daten.get("einlesen_gescheitert") or ())}
    for system in systems(entry):
        host = system[CONF_HOST]
        alt = umfang_der_anlage(hass, entry, host)
        neu = umfang_der_anlage(hass, entry, host, optionen)
        client = getattr(koordinatoren.get(host), "client", None)
        liest_neu |= umfang_fingerprint(alt) != umfang_fingerprint(neu)
        if client is not None:
            # „Automatisch“ und „aus“ teilen sich den Fingerabdruck; ein gelesener Bus fällt trotzdem weg.
            liest_neu |= neu["lon"] is False and alt["lon"] is None and bool(client.lon)
        if client is not None and host not in halb:
            weg |= stilllegung.entfallende_entitaeten(hass, entry, alt, neu, client)
        else:
            unbekannt |= stilllegung.umfang_verkleinert(
                {host: {k: alt[k] for k in LOESCHENDE_ABWAHL}},
                {host: {k: neu[k] for k in LOESCHENDE_ABWAHL}},
            )
    if unbekannt:
        return {"folge": ENTFERNT, "anzahl": None}
    if weg:
        return {"folge": ENTFERNT, "anzahl": len(weg)}
    return {"folge": LIEST_NEU_EIN if liest_neu else LAEDT_NEU, "anzahl": 0}
