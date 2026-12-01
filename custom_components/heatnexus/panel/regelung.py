"""Abschnitt „Regelung“ im Systemstatus: Heizkreise, Hybridmanager, SG Ready und Automatik.

Unabhängig von der Zahl der Erzeuger, auch ohne eigenen Erzeuger. SG Ready steht
nur hier, nicht bei den Zeilen der Anlage. Ohne Regelndes bleibt der Abschnitt weg.
"""

from __future__ import annotations

from typing import Any

from ..dashboard.anlagen import erzeuger_von
from ..geraete.statuszeilen import GEMEINSAM
from .hybrid import rolle
from .suche import kennung as _kennung
from .suche import zeilen_aus

# Woran die Zeile des Hybridmanagers erkennt, welcher Erzeuger gerade liefert.
LEISTUNG = r"kesselleistung|^aktuelle leistung$"


def _hybridmanager(anlage: dict[str, Any], erzeuger: list[dict[str, Any]]) -> dict | None:
    """Betriebsart des Hybridmanagers und die Leistung jedes Erzeugers."""
    teil = next((t for t in anlage["teile"] if rolle(t) == "hybrid"), None)
    if teil is None:
        return None
    lieferanten = [
        {"name": e["name"], "entity": leistung}
        for e in erzeuger
        if (leistung := _kennung(e["entitaeten"], LEISTUNG))
    ]
    return {
        "betriebsart": _kennung(teil["entitaeten"], r"^betriebsart$"),
        "lieferanten": lieferanten,
    }


def regelung(anlage: dict[str, Any]) -> dict[str, Any]:
    """Was die Anlage selbst zur Regelung beiträgt; die Automatik trägt erst das Panel ein."""
    erzeuger = erzeuger_von(anlage["teile"])
    alle = [e for teil in anlage["teile"] for e in teil["entitaeten"]]
    vorlage = tuple(z.zeile for z in GEMEINSAM if z.panel and z.regelung)
    return {
        "hybrid": _hybridmanager(anlage, erzeuger),
        "zeilen": zeilen_aus(alle, vorlage),
        "automatik": None,
    }


def abschliessen(abschnitt: dict[str, Any] | None, automatik: str | None) -> dict[str, Any] | None:
    """Die Automatik eintragen; ohne Hybridmanager, Zeilen und Automatik entfällt der Abschnitt.

    Die Zeile „Heizkreise“ braucht die Automatik ebenfalls und zählt deshalb nicht eigens.
    """
    if abschnitt is None:
        return None
    abschnitt = {**abschnitt, "automatik": automatik}
    if not (abschnitt["hybrid"] or abschnitt["zeilen"] or automatik):
        return None
    return abschnitt
