"""Eine neue Betriebswahl beendet das Ferienprogramm, wie am InfoWIN Touch.

Der Touch schreibt nach jeder Wahl an `3/50` Betriebswahl den kleinsten Wert, den die Anlage für
`3/78` Urlaubsprogramm bis Datum meldet. Das Modul kommt ohne Home Assistant aus.
"""

from __future__ import annotations

from datetime import date, datetime
import logging
from typing import Any

_LOGGER = logging.getLogger(__name__)

BETRIEBSWAHL = "3/50"
URLAUB_BIS = "3/78"


def _datum(wert: object) -> date | None:
    try:
        return datetime.strptime(str(wert).strip(), "%d.%m.%Y").date()
    except (TypeError, ValueError):
        return None


def ruht(wert: object, heute: date) -> bool:
    """Ob kein Ferienprogramm ansteht: Ohne Programm führt die Steuerung das heutige Datum mit."""
    bis = _datum(wert)
    return bis is not None and bis <= heute


def ende_aus_metadaten(meta: dict | None) -> str | None:
    """Der Wert, der das Ferienprogramm beendet: der gemeldete Mindestwert, wenn schreibbar."""
    if not meta or meta.get("writeProt") is not False:
        return None
    wert = str(meta.get("minValue") or "").strip()
    return wert if _datum(wert) else None


def adressen(beschreibungen: list[dict[str, Any]]) -> list[str]:
    """`3/78` jeder Betriebswahl, die ein Ferienprogramm beendet; ohne gelesenen Wert entfiele das."""
    gefunden = []
    for d in beschreibungen:
        if not d.get("ferien_ende"):
            continue
        oid = str(d.get("oid") or "")
        praefix = d.get("prefix") if d.get("type") == "climate" else oid.rsplit("/", 3)[0]
        if praefix:
            gefunden.append(f"{praefix}/{URLAUB_BIS}/0")
    return gefunden


def schreibwert(ende: str | None, aktuell: object, heute: date) -> str | None:
    """Was nach der Betriebswahl an `3/78` geht; nichts, wenn kein Ferienprogramm ansteht.

    Ein vergangenes Datum hat das Programm schon beendet; ein zweiter Schreibzugriff brächte nichts.
    """
    bis = _datum(aktuell)
    if not ende or bis is None or bis < heute:
        return None
    return ende


async def beenden(client: Any, daten: dict | None, oid: str, ende: str | None, heute: date) -> bool:
    """Ein anstehendes Ferienprogramm beenden; ob ein neuer Wert gilt.

    Läuft nach der Betriebswahl für sich: scheitert es, bleibt die Wahl stehen und es gibt eine Warnung.
    """
    wert = schreibwert(ende, ((daten or {}).get("oids") or {}).get(oid), heute)
    if not wert:
        return False
    try:
        await client.update(oid, wert)
    except Exception as err:
        _LOGGER.warning("Ferienprogramm an %s nicht beendet: %s", oid, err)
        return False
    return True
