"""Datenpunkte, die HeatNexus anzeigt, aber nicht schreibt.

Die Entität bleibt bestehen; ein Schreibversuch endet mit einer Meldung, die den Grund nennt.
"""

from __future__ import annotations

from collections.abc import Iterable

from .client.gemeinsam import gnmn_aus_oid

# Öffnet am Bediengerät einen Zugang von außen; das entscheidet man dort, nicht aus Home Assistant.
FERNZUGRIFF: dict[int, frozenset[str]] = {7: frozenset({"51/114"}), 14: frozenset({"51/114"})}

# An Anlagen mit zwei Kesseln stellt das Bediengerät diese Werte selbst ein und hält sie gleich.
KESSEL_FCT_TYPES = frozenset({9, 10, 25})
ZWEI_KESSEL = frozenset({"20/118", "2/72", "59/7"})


def _praefix(oid: str | None) -> str | None:
    teile = str(oid or "").strip("/").split("/")
    return "/".join(teile[:3]) if len(teile) == 6 else None


def _kesselzahl(beschreibungen: Iterable[dict]) -> int:
    return len(
        {
            _praefix(b.get("oid"))
            for b in beschreibungen
            if b.get("fct_type") in KESSEL_FCT_TYPES and _praefix(b.get("oid"))
        }
    )


def grund(beschreibung: dict, alle: Iterable[dict]) -> str | None:
    """Der Übersetzungsschlüssel, mit dem ein Schreibversuch abgewiesen wird, sonst `None`."""
    fct_type = beschreibung.get("fct_type")
    gnmn = gnmn_aus_oid(beschreibung.get("oid"))
    if gnmn in FERNZUGRIFF.get(fct_type, ()):
        return "schreiben_fernzugriff"
    if fct_type in KESSEL_FCT_TYPES and gnmn in ZWEI_KESSEL and _kesselzahl(alle) > 1:
        return "schreiben_zwei_kessel"
    return None
