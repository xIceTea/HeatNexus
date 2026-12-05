"""Was der Abruf einer Anlage kostet: Anfragen je Durchlauf, und am InfoWIN Touch Abstand und Laufzeit.

Reine Rechnung ohne Home Assistant; das Budget in `protokoll.py` und der Diagnose-Export nutzen sie.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
import math
from typing import Any

from ..const import LAUFZEIT_VORGABE, LAUFZEITEN_TAGE

# Eine Protokollzeile je Anfrage, ohne Kennung des Absenders.
ZEILE_BYTE = 150
# Ab hier der erste Hinweis auf das volle Zugriffsprotokoll.
HINWEIS_BYTE = 20_000_000
# Längster Abstand zwischen zwei Abrufen; was darüber hinausgeht, tragen die folgenden ab.
ABSTAND_MAX_S = 3600
TAG_S = 86400


def laufzeit_gueltig(wahl: object) -> int:
    """Die gewählte Laufzeit bis zum Hinweis, auch als Text; ohne gültige Wahl die Vorgabe."""
    try:
        zahl = float(str(wahl))
    except ValueError:
        return LAUFZEIT_VORGABE
    return int(zahl) if zahl in LAUFZEITEN_TAGE else LAUFZEIT_VORGABE


def anfragen_je_tag(laufzeit_tage: int) -> int:
    """So viele Anfragen am Tag erreichen den Hinweis erst nach `laufzeit_tage`."""
    return HINWEIS_BYTE // ZEILE_BYTE // max(1, laufzeit_tage)


def kosten_s(laufzeit_tage: int) -> float:
    """Zeit, die eine Anfrage vom Tagesbudget beansprucht."""
    return TAG_S / anfragen_je_tag(laufzeit_tage)


def tage_bis_hinweis(anfragen: float, abstand_s: float) -> float | None:
    """Tage bis zum Hinweis, wenn je `abstand_s` ein Durchlauf mit `anfragen` läuft."""
    if anfragen <= 0 or abstand_s <= 0:
        return None
    return HINWEIS_BYTE / ZEILE_BYTE / (anfragen * TAG_S / abstand_s)


def rechnung(
    anfragen: float, laufzeit_tage: int, takt_s: int, takte: Mapping[str, int]
) -> dict[str, Any]:
    """Abstand unter dem Budget, Alter der Werte je Klasse und die Laufzeit, die der Abstand trägt.

    Kostet ein Durchlauf mehr Zeit, als der längste Abstand abträgt, reicht die Laufzeit nur so weit.
    """
    bedarf = anfragen * kosten_s(laufzeit_tage)
    abstand = min(ABSTAND_MAX_S, max(takt_s, math.ceil(bedarf)))
    tage = tage_bis_hinweis(anfragen, abstand)
    return {
        "laufzeit_tage": laufzeit_tage,
        "abstand_s": abstand,
        "alter_s": {klasse: abstand * takt for klasse, takt in takte.items()},
        "laufzeit_gehalten": bedarf <= ABSTAND_MAX_S,
        "tage_bis_hinweis": None if tage is None else round(tage, 1),
    }


def umfang(
    adressen: Mapping[str, tuple[str, str | None]], takte: Mapping[str, int], nebenher: float
) -> dict[str, Any]:
    """Anfragen je Durchlauf aus dem Abrufplan, je Klasse und je Gerät.

    `adressen` ordnet jeder Adresse Klasse und Gerät zu; `nebenher` sind Meldungen,
    Störspeicher und Objekte im Mittel je Durchlauf.
    """
    je_geraet: dict[str, float] = {}
    for klasse, geraet in adressen.values():
        schluessel = geraet or "anlage"
        je_geraet[schluessel] = je_geraet.get(schluessel, 0.0) + 1 / takte.get(klasse, 1)
    werte = sum(je_geraet.values())
    return {
        "adressen": len(adressen),
        "adressen_je_klasse": dict(sorted(Counter(k for k, _ in adressen.values()).items())),
        "takte": dict(takte),
        "nebenher_je_durchlauf": round(nebenher, 2),
        "anfragen_je_durchlauf": round(werte + nebenher, 1),
        "je_geraet": [
            {"geraet": geraet, "anfragen_je_durchlauf": round(anzahl, 2)}
            for geraet, anzahl in sorted(je_geraet.items(), key=lambda e: -e[1])
        ],
    }
