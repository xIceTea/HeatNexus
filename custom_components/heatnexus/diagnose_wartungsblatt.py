"""Wartungsblatt für den Diagnoseexport: Softwarestände, Zähler und Einstellungen des Kessels.

Zusammengestellt aus dem letzten Abruf und dem Einlesen, ohne eigene Anfrage an die Steuerung.
"""

from __future__ import annotations

import re
from typing import Any

from .const import FCT_BIOWIN, FCT_PUROWIN, OID_SOFTWAREVERSION
from .device_db import get_name
from .geraete import quittung
from .geraete.automatikkessel import FCT_TYPE as FCT_HOLZKESSEL

_TYP_UND_STUNDEN = ("12/38", "39/61", "2/81")
_ZUFUEHRUNG = ("14/19", "14/11", "14/10", "14/20")
# Funktionstyp des Kessels -> Adressen in der Reihenfolge des Blatts.
ADRESSEN = {
    FCT_BIOWIN: (*_TYP_UND_STUNDEN, "2/80", "23/103", *quittung.BIOWIN, "14/75", *_ZUFUEHRUNG),
    FCT_PUROWIN: (*_TYP_UND_STUNDEN, "2/80", *quittung.PUROWIN, "14/75", *_ZUFUEHRUNG),
    FCT_HOLZKESSEL: (*_TYP_UND_STUNDEN, "20/112"),
}
# Nicht jeder Kessel führt diese Restlaufzeiten; ohne Datenpunkt entfällt die Zeile.
NUR_GEFUEHRT = {"20/62", "39/91", "39/92"}
# „Gerätetyp“ heißt auch 12/38; 39/61 nennt die Leistung in kW.
NAMEN = {"39/61": "Nennleistung"}
# Acht Byte aus Hersteller, Geräteklasse und Fassung; anderes geht nicht in den Export.
_PROGRAMM_ID = re.compile(r"[0-9A-Fa-f]{16}")


def wartungsblatt(coordinator: Any) -> dict[str, Any]:
    """Stand der Steuerung, je Modul Programm-ID und Software, je Kessel Zähler und Einstellungen.

    Ein Wert, den der Abruf nicht liefert, steht als `None` da.
    """
    client = coordinator.client
    daten = coordinator.data or {}
    werte = daten.get("oids") or {}
    beschreibungen = daten.get("devices") or []
    gefuehrt = {b.get("oid") for b in beschreibungen}
    auskunft = getattr(client, "geraeteinfo", None) or {}
    return {
        "steuerung": {"geraet": auskunft.get("device"), "fassung": auskunft.get("version")},
        "module": _module(client, werte),
        "kessel": {
            praefix: [
                _zeile(werte, praefix, gnmn)
                for gnmn in ADRESSEN[fct_type]
                if gnmn not in NUR_GEFUEHRT or f"{praefix}/{gnmn}/0" in gefuehrt
            ]
            for praefix, fct_type in _kessel(beschreibungen)
        },
    }


def _zeile(werte: dict, praefix: str, gnmn: str) -> dict[str, Any]:
    adresse = f"{praefix}/{gnmn}/0"
    return {
        "name": NAMEN.get(gnmn) or get_name(gnmn),
        "adresse": adresse,
        "wert": werte.get(adresse),
    }


def _kessel(beschreibungen: list[dict]) -> list[tuple[str, int]]:
    """Präfix und Funktionstyp jedes Kessels, dessen Blatt bekannt ist."""
    gefunden = {
        "/" + "/".join(b["oid"].strip("/").split("/")[:3]): b["fct_type"]
        for b in beschreibungen
        if b.get("oid") and b.get("fct_type") in ADRESSEN
    }
    return sorted(gefunden.items())


def _module(client: Any, werte: dict) -> dict[str, dict[str, Any]]:
    """Je Knoten Programm-ID und Softwareversion; die Version führt jede Funktion des Moduls."""
    programme = {
        nummer: programm_id
        for nummer, programm_id in (getattr(client, "programm_id", None) or {}).items()
        if _PROGRAMM_ID.fullmatch(programm_id)
    }
    staende: dict[str, list[str]] = {}
    for oid in sorted(getattr(client, "oids", None) or ()):
        teile = oid.strip("/").split("/")
        if "/".join(teile[3:5]) == OID_SOFTWAREVERSION:
            staende.setdefault(teile[1], []).append("/" + "/".join(teile[:3]))
    module = {}
    for nummer in sorted({*programme, *staende}):
        zeilen = [
            _zeile(werte, praefix, OID_SOFTWAREVERSION) for praefix in staende.get(nummer, ())
        ]
        module[nummer] = {
            "programm_id": programme.get(nummer),
            "software": next((z for z in zeilen if z["wert"]), zeilen[0] if zeilen else None),
        }
    return module
