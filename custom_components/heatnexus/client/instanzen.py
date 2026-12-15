"""Menü-Ebenen, die dieselben Adressen je Instanz führen, etwa je Kollektor oder Speicher.

Die Zuordnung Ebene → Instanz steht in `MapToInstance.xml` des Herstellers; die Instanz ist der
letzte Teil der OID. Welche Adresse in welcher Ebene steht, liefert nur das Gerät selbst.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple


class Ebene(NamedTuple):
    """Eine Menü-Ebene einer Instanz; `messwerte` heißt Soll- und Istwerte statt Einstellungen."""

    art: str
    nummer: int
    messwerte: bool


def _ebenen(art: str, ids: tuple[str, ...], messwerte: bool) -> dict[str, Ebene]:
    return {ebene: Ebene(art, nr, messwerte) for nr, ebene in enumerate(ids, start=1)}


EBENEN: dict[int, dict[str, Ebene]] = {
    # IO5500: Die dritte Instanz trägt die Nummer 3, nicht 2; der Name folgt der Ebene.
    12: _ebenen("Energiezählkreis", ("116", "117", "118"), True),
    # Solar ES: Kollektor und Speicher teilen sich die Instanznummern 0 und 1.
    13: {
        **_ebenen("Kollektor", ("106", "107"), False),
        **_ebenen("Speicher", ("108", "109", "111", "112"), False),
        **_ebenen("Kollektor", ("116", "117"), True),
        **_ebenen("Speicher", ("118", "119", "120", "121"), True),
    },
}


def instanz(fct_type: int | None, ebenen: Iterable[str] | None) -> Ebene | None:
    """Die Instanz einer Adresse aus den Ebenen, in denen sie steht; mehrdeutig heißt keine."""
    tabelle = EBENEN.get(fct_type, {}) if isinstance(fct_type, int) else {}
    treffer = [tabelle[e] for e in ebenen or () if e in tabelle]
    if not treffer or len({(t.art, t.nummer) for t in treffer}) > 1:
        return None
    return Ebene(treffer[0].art, treffer[0].nummer, any(t.messwerte for t in treffer))
