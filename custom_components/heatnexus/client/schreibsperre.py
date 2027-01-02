"""Datenpunkte, die HeatNexus anzeigt, aber nicht schreibt.

Die Entität bleibt bestehen; ein Schreibversuch endet mit einer Meldung, die den Grund nennt.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from decimal import Decimal, InvalidOperation

from .. import geraete
from ..const import FCT_NV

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
# Gesamtzähler: Brennerstarts, Betriebsstunden, Anheizvorgänge, Brennstoffverbrauch gesamt.
# Sie nehmen nur Werte über dem aktuellen Stand an; so lässt sich ein verlorener Stand nachtragen.
NUR_AUFWAERTS = frozenset({"2/80", "2/81", "20/112", "23/103"})
ZAEHLBEREICH = 65534
NACHTRAG_ANTEIL = Decimal("0.9")
# Knoten der Pellet-, Hackgut- und Holzkessel; ein DAP-Kessel meldet dort in `/1` keine Funktion.
_KESSELKNOTEN = range(60, 70)


def funktionen(struktur: Iterable[str]) -> Iterator[tuple[str, str, int]]:
    """`(Knoten, fctId, fctType)` jeder Funktion im Abdruck aus `/1`."""
    for eintrag in struktur:
        teile = eintrag.split("/")
        if len(teile) == 3 and teile[2].isdigit():
            yield teile[0], teile[1], int(teile[2])


def _ungemeldete_kessel(struktur: list[str], erkannt: Mapping[str, int]) -> int:
    """Kesselknoten, die in `/1` keine Funktion melden; im Zweifel zählt der Knoten."""
    gemeldet = {k for k, _, f in funktionen(struktur) if f != FCT_NV}
    zahl = 0
    for knoten in {e for e in struktur if e.isdigit() and int(e) in _KESSELKNOTEN} - gemeldet:
        typen = [f for p, f in erkannt.items() if p.split("/")[2:3] == [knoten]]
        zahl += not typen or any(f in _KESSELARTEN for f in typen)
    return zahl


def kesselzahl(struktur: list[str], erkannt: Mapping[str, int] | None = None) -> int:
    """Wie viele Kessel mit eigenen Sperren die Anlage hat.

    `erkannt` sind die Funktionstypen der Erkennung je Präfix, auch die per Fingerabdruck.
    """
    gemeldet = sum(1 for *_, fct_type in funktionen(struktur) if fct_type in _KESSELARTEN)
    return gemeldet + _ungemeldete_kessel(struktur, erkannt or {})


def funktionstyp(
    struktur: list[str], praefix: str, erkannt: Mapping[str, int] | None = None
) -> int | None:
    """Der Funktionstyp zu einem Präfix `/1/<Knoten>/<fctId>` aus `/1`, sonst aus der Erkennung."""
    teile = praefix.strip("/").split("/")[1:]
    gemeldet = next((f for k, i, f in funktionen(struktur) if [k, i] == teile), None)
    return gemeldet if gemeldet is not None else (erkannt or {}).get(praefix)


def grund(gnmn: str, fct_type: int | None, kessel: int | None) -> str | None:
    """Der Übersetzungsschlüssel, mit dem ein Schreibversuch abgewiesen wird, sonst `None`.

    `kessel` ist `None`, solange HeatNexus den Aufbau der Anlage nicht kennt.
    """
    if kessel is None:
        return "schreiben_aufbau_unbekannt" if gnmn in _JE_KESSEL else None
    if fct_type is None:
        # Eine Funktion ohne bekannten Typ kann ein Kessel sein; seine Werte bleiben gesperrt.
        regel = MEHRERE_KESSEL if gnmn in _JE_KESSEL else None
    else:
        regel = geraete.SCHREIBSPERRE.get(fct_type, {}).get(gnmn)
    if regel == IMMER:
        return "schreiben_fernzugriff"
    if regel == MEHRERE_KESSEL and kessel > 1:
        return "schreiben_zwei_kessel"
    return None


def schritt(roh: str) -> str:
    """Der kleinste Schritt eines Zählers, wie ihn sein gemeldeter Stand zeigt: `12.30` zählt in 0.01."""
    return str(Decimal(1).scaleb(-len(roh.strip().partition(".")[2])))


def hoechster_nachtrag(roh: str, gemeldet: float | None) -> int | None:
    """Bis wohin sich ein Zähler nachtragen lässt: neun Zehntel seines Bereichs, damit er nicht überläuft.

    Ein gemeldeter Bereich unter dem Stand ist falsch; dann gelten 16 Bit in Schritten des Stands.
    """
    stand = Decimal(roh.strip())
    for bereich in (gemeldet, ZAEHLBEREICH * Decimal(schritt(roh))):
        if bereich is not None and stand < Decimal(str(bereich)):
            return int(Decimal(str(bereich)) * NACHTRAG_ANTEIL)
    return None


def im_raster(wert: object, roh: str) -> str | None:
    """`wert` mit den Nachkommastellen des Stands `roh`; liegt er zwischen zwei Schritten, ``None``."""
    try:
        zahl, raster = Decimal(str(wert).strip()), Decimal(schritt(roh))
        return str(zahl.quantize(raster)) if zahl % raster == 0 else None
    except InvalidOperation:
        return None


def zuschlag(roh: str, dazu: float) -> str | None:
    """Der Stand `roh` um `dazu` erhöht; trifft `dazu` die Schritte des Zählers nicht, ``None``."""
    try:
        return im_raster(Decimal(roh.strip()) + Decimal(str(dazu)), roh)
    except InvalidOperation:
        return None
