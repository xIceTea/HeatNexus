"""Wann eine Bedienung freigegeben ist.

Eine Regel nennt je Adresse die Werte, bei denen bedient werden darf, oder die,
bei denen nicht (`{"ausser": (...)}`). Alle
Regeln müssen gelten; ein fehlender Wert sperrt. Das Modul kommt ohne Home
Assistant aus.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence


def _ganzzahl(wert: object) -> str | None:
    """`3.0` und `3` gelten als derselbe Schaltwert."""
    try:
        return str(int(float(str(wert))))
    except (TypeError, ValueError, OverflowError):
        return None


def adressen(regeln: Mapping[str, object] | None, praefix: str) -> list[str]:
    """Die vollständigen OIDs, die eine Regel liest."""
    return [f"{praefix}/{adresse}/0" for adresse in regeln or {}]


def _erfuellt(ist: str | None, regel: Sequence[str] | Mapping[str, Sequence[str]]) -> bool:
    """Erlaubtliste, oder `{"ausser": (...)}` für alle Werte außer den genannten."""
    if ist is None:
        return False
    if isinstance(regel, Mapping):
        return ist not in {_ganzzahl(w) for w in regel.get("ausser", ())}
    return ist in {_ganzzahl(w) for w in regel}


def freigegeben(
    regeln: Mapping[str, Sequence[str] | Mapping[str, Sequence[str]]] | None,
    praefix: str,
    werte: Mapping[str, object],
) -> bool:
    """Ob jede Regel mit den aktuellen Werten erfüllt ist."""
    return all(
        _erfuellt(_ganzzahl(werte.get(f"{praefix}/{adresse}/0")), regel)
        for adresse, regel in (regeln or {}).items()
    )
