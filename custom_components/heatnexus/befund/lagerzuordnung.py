"""Welche eigenen Sensoren an welchem Lager hängen: die Optionen einer Steuerung, je Kessel nach Präfix."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..const import CONF_LAGERSENSOREN

MIN = "min"
MAX = "max"
MESSWERT = "messwert"
VOLL = "voll"
SCHALTER = (MIN, MAX)
ENTITAETEN = (*SCHALTER, MESSWERT)
AN = "an"
AUS = "aus"


def sinn(art: str) -> str:
    """Das Feld, das sagt, ob „an“ oder „aus“ das Erreichen meldet."""
    return f"{art}_sinn"


def je_kessel(optionen: Any, host: str) -> dict[str, dict[str, Any]]:
    """Die Zuordnungen einer Steuerung, Kessel nach Präfix; ohne Sensor leer."""
    je_anlage = optionen.get(host) if isinstance(optionen, Mapping) else None
    zuordnungen = je_anlage.get(CONF_LAGERSENSOREN) if isinstance(je_anlage, Mapping) else None
    return dict(zuordnungen or {})


def umbenennen(
    zuordnungen: Mapping[str, Mapping[str, Any]], umbenannt: Mapping[str, str]
) -> dict[str, dict[str, Any]]:
    """Dieselben Zuordnungen mit den neuen Entitäts-IDs."""
    return {
        prefix: {
            feld: umbenannt.get(wert, wert) if feld in ENTITAETEN else wert
            for feld, wert in zuordnung.items()
        }
        for prefix, zuordnung in zuordnungen.items()
    }
