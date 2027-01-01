"""Gas- und Ölkessel (fctType 6).

Ohne gepflegte Datenpunkttabelle: Name, Rang, Symbol und Schaubildteil sind
belegt, die Datenpunkte kommen aus den Menü-Ebenen der Anlage.
"""

from __future__ import annotations

from . import statuszeilen

FCT_TYPE = 6
MODELL = "Gas-/Ölkessel"
RANG = 12
SYMBOL = "mdi:fire"
SCHAUBILD = "kessel"

STATUSZEILEN = statuszeilen.KESSEL
EXTRA_OIDS: tuple[str, ...] = ()
KESSELART: str | None = "gas_oel"

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
NAMEN: dict[str, str] = {}

NUR_BUS: tuple[str, ...] = ()
ENTITAETEN: list[dict] = []

# Was der Befund auswertet. Kein Abgaswächter: Brennwertgeräte kondensieren, ihre
# Abgastemperatur sagt nichts über Belag am Tauscher.
BEFUND = {
    # Was bei einer Störung festgehalten wird, siehe `befund/momentaufnahme.py`.
    "momentaufnahme": ("/0/7/0", "/0/9/0", "/0/11/0"),
    "pflege": (
        {"art": "wartung", "weise": "seit_service", "adresse": "/60/29/0", "intervall_tage": 365},
    ),
}
