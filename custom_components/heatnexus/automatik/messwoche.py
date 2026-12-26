"""Wirkung messen: Wochen, in denen die Automatik schreibt, und Wochen, in denen sie nur rechnet.

Die Wochen wechseln nach dem Kalender ab einem festen Montag; so liegen alle Heizkreise im
selben Wechsel, und ein Neustart ändert nichts. Sicherheit und Rücknahme schreiben immer.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from . import regel

SCHREIBT = "schreibt"
HAETTE = "haette"
# Ein Montag als Anfang der Zählung.
BEZUG = date(2024, 1, 1)


def block(tag: date) -> str:
    """Ob in der Woche dieses Tags geschrieben oder nur gerechnet wird."""
    return SCHREIBT if ((tag - BEZUG).days // 7) % 2 == 0 else HAETTE


def block_heute(konfig: dict[str, Any], tag: date) -> str | None:
    """Der Block eines Heizkreises; ohne eingeschaltete Messung oder außerhalb von „Schalten“ keiner."""
    if not konfig.get("aktiv") or konfig.get("modus") != "schalten" or not konfig.get("messung"):
        return None
    return block(tag)


def eingriff_laeuft(g: regel.Gedaechtnis, jetzt: datetime) -> bool:
    """Ob an der Steuerung noch ein eigener Eingriff steht: „Nur Warmwasser“ oder eine Vorgabe."""
    return g.saison == regel.NUR_WW or regel.absenkung_laeuft(g, jetzt)


class MesswocheMixin:
    """Der Wechsel der Wochen als Teil der Laufzeit eines Heizkreises."""

    messblock: str | None

    def _messwoche_laden(self, z: dict[str, Any]) -> None:
        roh = z.get("messblock")
        self.messblock = roh if roh in (SCHREIBT, HAETTE) else None

    async def _messwoche_wechseln(self, jetzt: datetime) -> None:
        """Zu Beginn einer Rechenwoche eigene Eingriffe zurücknehmen; danach gilt alles als beobachtet."""
        neu = block_heute(self.konfig, jetzt.date())
        vorher = self.messblock
        if neu == vorher:
            return
        if neu == HAETTE:
            await self._nachgelesen_zuruecknehmen(jetzt)
            # Lehnt die Steuerung die Rücknahme ab, bleibt es beim Schreiben; der nächste Lauf versucht es neu.
            if eingriff_laeuft(self.gedaechtnis, jetzt):
                return
            self.beobachtet_seit = jetzt
        elif vorher == HAETTE:
            # Vorgemerktes wurde nie geschrieben; die Schreibwoche beginnt ohne fremdes Gedächtnis.
            self.gedaechtnis_leeren()
        self.messblock = neu
