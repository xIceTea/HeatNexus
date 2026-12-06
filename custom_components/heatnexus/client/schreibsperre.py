"""Datenpunkte, die HeatNexus anzeigt, aber nicht schreibt.

Die Entität bleibt bestehen; ein Schreibversuch endet mit einer Meldung, die den Grund nennt.
"""

from __future__ import annotations

from .. import geraete

IMMER = "immer"
MEHRERE_KESSEL = "mehrere Kessel"

# Jede gesperrte `gn/mn`, gleich welcher Funktion; die meisten Schreibvorgänge enden hier.
GESPERRT = frozenset(gnmn for regeln in geraete.SCHREIBSPERRE.values() for gnmn in regeln)
_JE_KESSEL = frozenset(
    gnmn
    for regeln in geraete.SCHREIBSPERRE.values()
    for gnmn, regel in regeln.items()
    if regel == MEHRERE_KESSEL
)
# Kesselregler am Bus mit eigener Uhr; Gas/Öl und Zusatzheizung zählen nicht mit.
_KESSELARTEN = frozenset(
    fct for fct, regeln in geraete.SCHREIBSPERRE.items() if MEHRERE_KESSEL in regeln.values()
)


def _funktionen(struktur: list[str]):
    """`(Knoten, fctId, fctType)` jeder Funktion im Abdruck aus `/1`."""
    for eintrag in struktur:
        teile = eintrag.split("/")
        if len(teile) == 3 and teile[2].isdigit():
            yield teile[0], teile[1], int(teile[2])


def kesselzahl(struktur: list[str]) -> int:
    """Wie viele Funktionen der Anlage zu einem Kessel mit eigenen Sperren gehören."""
    return sum(1 for *_, fct_type in _funktionen(struktur) if fct_type in _KESSELARTEN)


def funktionstyp(struktur: list[str], praefix: str) -> int | None:
    """Der Funktionstyp zu einem Präfix `/1/<Knoten>/<fctId>`, sofern `/1` ihn nennt."""
    teile = praefix.strip("/").split("/")[1:]
    return next((f for k, i, f in _funktionen(struktur) if [k, i] == teile), None)


def grund(gnmn: str | None, fct_type: int | None, kessel: int | None) -> str | None:
    """Der Übersetzungsschlüssel, mit dem ein Schreibversuch abgewiesen wird, sonst `None`.

    `kessel` ist `None`, solange HeatNexus den Aufbau der Anlage nicht kennt.
    """
    if kessel is None:
        return "schreiben_aufbau_unbekannt" if gnmn in _JE_KESSEL else None
    regel = geraete.SCHREIBSPERRE.get(fct_type, {}).get(gnmn)
    if regel == IMMER:
        return "schreiben_fernzugriff"
    if regel == MEHRERE_KESSEL and kessel > 1:
        return "schreiben_zwei_kessel"
    return None
