"""Wie lange und ab welchem Betrag sich ein Nachtrag zurücknehmen lässt.

Zurück darf nur Nachgetragenes, nie echt Gezähltes, auch wenn mehrere Installationen dieselbe Anlage bedienen.
"""

from __future__ import annotations

from collections.abc import Mapping
import time
from typing import Any

from homeassistant.util import dt as dt_util

from ..client.gemeinsam import gnmn_aus_oid

STUNDE_S = 3600
# Mehr zählt keine Anlage in einer Stunde: Brennerstarts, Stunden, Anheizvorgänge, Tonnen.
JE_STUNDE = {"2/80": 12, "2/81": 2, "20/112": 12, "23/103": 0.1}


def gross_genug(adresse: str, sprung: float) -> bool:
    """Ob eine Anlage länger als eine Stunde braucht, um den Sprung selbst zu zählen."""
    return sprung > JE_STUNDE.get(gnmn_aus_oid(adresse) or "", float("inf"))


def abgelaufen(adresse: str, nachtrag: Mapping[str, Any], beginn: float | None) -> bool:
    """Ob die Anlage den Sprung seit dem Nachtrag selbst gezählt haben könnte.

    Bis dahin fiele eine Rücknahme von anderswo am kleineren Stand auf, auch nach einem Neustart.
    `beginn` ist die Laufzeituhr des Nachtrags aus diesem Lauf; es gilt die Uhr, die weiter ist.
    """
    je_stunde = JE_STUNDE.get(gnmn_aus_oid(adresse) or "")
    zeit = dt_util.parse_datetime(nachtrag["zeit"])
    if je_stunde is None or zeit is None:
        return True
    seither = (dt_util.utcnow() - zeit).total_seconds()
    if beginn is not None:
        seither = max(seither, time.monotonic() - beginn)
    return not 0 <= seither < nachtrag["sprung"] / je_stunde * STUNDE_S
