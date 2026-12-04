"""Eine neue Betriebswahl beendet das Ferienprogramm, wie am InfoWIN Touch.

Der Touch schreibt nach jeder Wahl an `3/50` Betriebswahl den kleinsten Wert, den die Anlage für
`3/78` Urlaubsprogramm bis Datum meldet. Das Modul kommt ohne Home Assistant aus.
"""

from __future__ import annotations

from datetime import date, datetime

BETRIEBSWAHL = "3/50"
URLAUB_BIS = "3/78"


def _datum(wert: object) -> date | None:
    try:
        return datetime.strptime(str(wert).strip(), "%d.%m.%Y").date()
    except (TypeError, ValueError):
        return None


def ende_aus_metadaten(meta: dict | None) -> str | None:
    """Der Wert, der das Ferienprogramm beendet: der gemeldete Mindestwert, wenn schreibbar."""
    if not meta or meta.get("writeProt") is not False:
        return None
    wert = str(meta.get("minValue") or "").strip()
    return wert if _datum(wert) else None


def schreibwert(ende: str | None, aktuell: object, heute: date) -> str | None:
    """Was nach der Betriebswahl an `3/78` geht; nichts, wenn kein Ferienprogramm ansteht.

    Ein vergangenes Datum hat das Programm schon beendet; ein zweiter Schreibzugriff brächte nichts.
    """
    bis = _datum(aktuell)
    if not ende or bis is None or bis < heute:
        return None
    return ende
