"""Access to the bundled Windhager device database (device_db.json).

The database is generated from the official Windhager files
de-parameters.json (OID names + enum texts) and parameterLayer.json
(which datapoints belong to the Info-/Betreiberebene of each function
type). It enables automatic discovery of function types that have no
hand-curated entity table, e.g. BioWIN or AeroWIN devices.
"""

from __future__ import annotations

from functools import lru_cache
import json
import os


@lru_cache(maxsize=1)
def _db() -> dict:
    path = os.path.join(os.path.dirname(__file__), "device_db.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _tabelle(sprache: str) -> dict:
    """Namen und Enums einer Sprache; Deutsch liegt auf oberster Ebene."""
    if sprache == "de":
        return _db()
    return (_db().get("sprachen") or {}).get(sprache) or {}


def hat_tabelle(sprache: str) -> bool:
    """Ob die Herstellerdaten diese Sprache führen."""
    return bool(_tabelle(sprache))


def get_name(gnmn: str, sprache: str = "de") -> str | None:
    """Display name for a 'gn/mn' datapoint in the given language."""
    return (_tabelle(sprache).get("names") or {}).get(gnmn)


def get_enum(gnmn: str, sprache: str = "de") -> dict[int, str] | None:
    """Enum value->text mapping for a 'gn/mn' datapoint, if any.

    Die Texte werden beschnitten: In der Herstellerdatei hängt an einzelnen
    Einträgen ein Leerzeichen (`"Fehler Vorratsbehälter "`). Als Zustand einer
    Entität ist das sichtbar – und es macht aus einem Zustand zwei, sobald
    jemand in einer Automation darauf vergleicht.
    """
    e = (_tabelle(sprache).get("enums") or {}).get(gnmn)
    if not e:
        return None
    return {int(k): str(v).strip() for k, v in e.items()}


def get_layers(fct_type: int | None) -> dict | None:
    """Info/operate datapoint lists for a function type."""
    return _db()["layers"].get(str(fct_type))


def get_conditions(fct_type: int) -> dict[str, list[dict]]:
    """Sichtbarkeitsbedingungen eines Funktionstyps: Adresse -> Bedingungssätze.

    Trifft keiner der Sätze zu, führt die Anlage den Datenpunkt zwar, er bleibt
    aber ohne Funktion.
    """
    return (_db()["layers"].get(str(fct_type)) or {}).get("conditions") or {}


def _merkmal(fct_type: int | None, schluessel: str):
    return (_db()["layers"].get(str(fct_type)) or {}).get(schluessel)


def get_objekte(fct_type: int | None) -> frozenset[str]:
    """Adressen, die der Hersteller über den object-Endpunkt liest."""
    return frozenset(_merkmal(fct_type, "objekte") or ())


def get_programme(fct_type: int | None) -> frozenset[str]:
    """Zeitprogramme unter den Objekt-Datenpunkten, erkannt am Herstellernamen."""
    return frozenset(a for a in get_objekte(fct_type) if "programm" in (get_name(a) or "").lower())


def get_ruecksetzwerte(fct_type: int | None) -> dict[str, str]:
    """Rücksetzbare Datenpunkte: Adresse -> Wert, auf den sie zurückgesetzt werden."""
    return dict(_merkmal(fct_type, "ruecksetzen") or {})


def get_neustart(fct_type: int | None) -> frozenset[str]:
    """Adressen, deren Änderung einen Neustart der Steuerung auslöst."""
    return frozenset(_merkmal(fct_type, "neustart") or ())


def geladen() -> bool:
    """Ob die Datenbank schon im Zwischenspeicher liegt."""
    return _db.cache_info().currsize > 0


def preload() -> None:
    """Datenbank einlesen.

    Home Assistant verbietet blockierende Dateizugriffe in der Ereignisschleife;
    deshalb wird die Datei beim Einrichten einmal in einem Arbeitsthread
    geladen und liegt danach im Zwischenspeicher.
    """
    _db()
