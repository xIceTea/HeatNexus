"""Temperatur-Zeitprogramme der Heizkreise: Sollwert zur Zeit, Ende der Komfortzeit.

Ein Schaltpunkt gilt bis zum nächsten; vor dem ersten gilt der letzte des
Vortags weiter, über Tage ohne Block hinweg. Ohne Home Assistant.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

TAGE = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")


def _minuten(text: Any) -> int | None:
    teile = str(text).strip().split(":")
    if len(teile) != 2 or not all(t.isdigit() for t in teile):
        return None
    stunde, minute = int(teile[0]), int(teile[1])
    return stunde * 60 + minute if stunde < 24 and minute < 60 else None


def _punkte(bloecke: Any, tag: date) -> list[tuple[int, float]]:
    code = TAGE[tag.weekday()]
    punkte: list[tuple[int, float]] = []
    for block in bloecke if isinstance(bloecke, list) else []:
        if not isinstance(block, dict) or code not in (block.get("weekdays") or []):
            continue
        for punkt in block.get("switchPoints") or []:
            if not isinstance(punkt, dict):
                continue
            minute = _minuten(punkt.get("time"))
            try:
                wert = float(punkt.get("value"))
            except (TypeError, ValueError):
                continue
            if minute is not None:
                punkte.append((minute, wert))
    return sorted(punkte)


def _wert_um_mitternacht(bloecke: Any, tag: date) -> float | None:
    """Der letzte Schaltpunkt vor diesem Tag; Tage ohne Block ändern nichts, nach sieben der eigene."""
    for zurueck in range(1, len(TAGE) + 1):
        if punkte := _punkte(bloecke, tag - timedelta(days=zurueck)):
            return punkte[-1][1]
    return None


def soll_je_minute(bloecke: Any, tag: date) -> list[tuple[int, float]]:
    """Schaltpunkte des Tages; vorn ab 0:00 der Wert, der beim Tageswechsel gilt."""
    heute = _punkte(bloecke, tag)
    if heute and heute[0][0] == 0:
        return heute
    vorher = _wert_um_mitternacht(bloecke, tag)
    return heute if vorher is None else [(0, vorher), *heute]


def soll_um(bloecke: Any, zeit: datetime) -> float | None:
    """Sollwert zur angegebenen Zeit; None, wenn kein Programm gilt."""
    punkte = soll_je_minute(bloecke, zeit.date())
    minute = zeit.hour * 60 + zeit.minute
    gueltig = [wert for start, wert in punkte if start <= minute]
    return gueltig[-1] if gueltig else None


def hoechster_soll(bloecke: Any, jetzt: datetime) -> float | None:
    """Der höchste Sollwert von heute und morgen; `None`, wenn kein Programm gilt."""
    tage = (jetzt.date(), jetzt.date() + timedelta(days=1))
    return max((wert for tag in tage for _, wert in soll_je_minute(bloecke, tag)), default=None)


def horizont(bloecke: Any, jetzt: datetime, rueckfall: time = time(22, 0)) -> datetime:
    """Erste Zeit nach jetzt, zu der der Sollwert unter den aktuellen fällt; sonst der Rückfall."""
    aktuell = soll_um(bloecke, jetzt)
    minute = jetzt.hour * 60 + jetzt.minute
    if aktuell is not None:
        for start, wert in soll_je_minute(bloecke, jetzt.date()):
            if start > minute and wert < aktuell:
                return jetzt.replace(hour=start // 60, minute=start % 60, second=0, microsecond=0)
    return jetzt.replace(hour=rueckfall.hour, minute=rueckfall.minute, second=0, microsecond=0)


def naechster_wechsel(bloecke: Any, jetzt: datetime) -> datetime | None:
    """Der nächste Schaltpunkt mit anderem Sollwert, höchstens eine Woche voraus; sonst `None`."""
    if (aktuell := soll_um(bloecke, jetzt)) is None:
        return None
    minute = jetzt.hour * 60 + jetzt.minute
    for abstand in range(len(TAGE) + 1):
        tag = jetzt.date() + timedelta(days=abstand)
        for start, wert in soll_je_minute(bloecke, tag):
            if (abstand or start > minute) and wert != aktuell:
                return datetime.combine(tag, time(start // 60, start % 60), jetzt.tzinfo)
    return None
