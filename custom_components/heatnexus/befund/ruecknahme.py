"""Wie lange und ab welchem Betrag sich ein Nachtrag zurücknehmen lässt.

Zurück darf nur Nachgetragenes, nie echt Gezähltes, auch wenn mehrere Installationen dieselbe Anlage bedienen.
"""

from __future__ import annotations

from collections.abc import Mapping
import time
from typing import Any

from homeassistant.util import dt as dt_util

from ..client.gemeinsam import gnmn_aus_oid

FRIST_S = 3600
# Mehr als das zählt keine Anlage in der Frist: Brennerstarts, Stunden, Anheizvorgänge, Tonnen.
IN_DER_FRIST = {"2/80": 12, "2/81": 2, "20/112": 12, "23/103": 0.1}


def gross_genug(adresse: str, sprung: float) -> bool:
    """Ob ein Zähler den Sprung in der Frist nicht auch durch eigenes Zählen erreichen kann."""
    return sprung > IN_DER_FRIST.get(gnmn_aus_oid(adresse) or "", float("inf"))


def abgelaufen(nachtrag: Mapping[str, Any], begonnen: Mapping[str, float]) -> bool:
    """Ob die Frist vorbei ist; `begonnen` hält je Nachtrag die Laufzeituhr dieses Laufs.

    Wanduhr und Laufzeituhr zählen beide: Die eine lässt sich verstellen, die andere anhalten.
    """
    if (start := begonnen.get(nachtrag["zeit"])) is None:
        return True
    zeit = dt_util.parse_datetime(nachtrag["zeit"])
    if zeit is None or time.monotonic() - start > FRIST_S:
        return True
    return (dt_util.utcnow() - zeit).total_seconds() > FRIST_S
