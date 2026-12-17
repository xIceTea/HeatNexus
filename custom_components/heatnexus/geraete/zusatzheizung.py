"""Zusatzheizung (fctType 8).

Ohne gepflegte Datenpunkttabelle: Name, Rang, Symbol und Schaubildteil sind
belegt, die Datenpunkte kommen aus den Menü-Ebenen der Anlage.
"""

from __future__ import annotations

from . import statuszeilen

FCT_TYPE = 8
MODELL = "Zusatzheizung"
RANG = 12
SYMBOL = "mdi:heating-coil"
# Heizstäbe im Vorlauf der Inneneinheit: eigenes Teil mit der Zeichnung des Heizstabs.
SCHAUBILD = "heizstab"

STATUSZEILEN = statuszeilen.KESSEL
EXTRA_OIDS: tuple[str, ...] = ()
KESSELART: str | None = None

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
NAMEN: dict[str, str] = {}

NUR_BUS: tuple[str, ...] = ()
ENTITAETEN: list[dict] = []
