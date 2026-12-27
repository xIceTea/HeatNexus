"""Was der Diagnoseexport eigens bei der Steuerung nachfragt.

Nur beim Erstellen des Exports, die Moduluhren zusätzlich alle paar Stunden für den Hinweis
in `moduluhren.py`: Am InfoWIN Touch kostet jede Anfrage eine Protokollzeile.
"""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)

GERAETEZUSTAND = "/api/1.0/info/devices/status"
DATUM, UHRZEIT = "2/70", "2/72"

TAG_S = 24 * 3600
# So nah an einem ganzen Tag lohnt es, das Datum ein zweites Mal zu lesen.
TAGESWECHSEL_S = 15 * 60


async def geraetezustand(client) -> dict[str, Any]:
    """Verbunden, belegt und Verlust der letzten Telegramme je Gerät, so wie die Steuerung es meldet.

    Ältere Steuerungen kennen die Route nicht; dann stehen Status oder Fehler da.
    """
    try:
        daten, status = await client._get(f"{client.basis}{GERAETEZUSTAND}")
    except Exception as fehler:
        _LOGGER.debug("Gerätezustand von %s nicht lesbar: %s", client.basis, fehler)
        return {"status": None, "fehler": f"{type(fehler).__name__}: {fehler}"}
    return {"status": status, "antwort": daten if status == 200 else None}


async def moduluhren(client, jetzt: datetime | None = None) -> dict[str, dict]:
    """Datum und Uhrzeit je Modul und die Abweichung zu Home Assistant in Sekunden.

    Gelesen wird vom Bus: Ein älterer Wert aus dem Abruf sähe aus wie eine nachgehende Uhr.
    """
    uhren: dict[str, dict] = {}
    for praefix in _module(getattr(client, "oids", None) or ()):
        datum = await _wert(client, f"{praefix}/{DATUM}/0")
        uhrzeit = await _wert(client, f"{praefix}/{UHRZEIT}/0")
        abweichung = _abweichung(datum, uhrzeit, jetzt or dt_util.now())
        if datum and abweichung is not None and abs(abs(abweichung) - TAG_S) <= TAGESWECHSEL_S:
            # Um Mitternacht kann das Datum noch vom Vortag sein, die Uhrzeit schon vom neuen Tag.
            datum = await _wert(client, f"{praefix}/{DATUM}/0")
            abweichung = _abweichung(datum, uhrzeit, jetzt or dt_util.now())
        uhren[praefix] = {"datum": datum, "uhrzeit": uhrzeit, "abweichung_s": abweichung}
    return uhren


def _module(oids) -> list[str]:
    """Je Knoten die erste Funktion, die Datum oder Uhrzeit führt; die Uhr gehört dem Modul."""
    je_knoten: dict[str, tuple[int, str]] = {}
    for oid in oids:
        teile = str(oid).strip("/").split("/")
        if len(teile) != 6 or "/".join(teile[3:5]) not in (DATUM, UHRZEIT):
            continue
        knoten, funktion = teile[1], int(teile[2])
        if knoten not in je_knoten or funktion < je_knoten[knoten][0]:
            je_knoten[knoten] = (funktion, f"/1/{knoten}/{funktion}")
    return sorted(praefix for _, praefix in je_knoten.values())


async def _wert(client, oid: str) -> str | None:
    if oid not in client.oids:
        return None
    try:
        daten, status = await client.datapoint_vom_bus(oid)
    except Exception as fehler:
        _LOGGER.debug("Moduluhr %s nicht lesbar: %s", oid, fehler)
        return None
    if status != 200 or not isinstance(daten, dict):
        return None
    return client._wert_oder_none(daten.get("value"))


def _abweichung(datum: str | None, uhrzeit: str | None, jetzt: datetime) -> int | None:
    """Sekunden vor (positiv) oder nach Home Assistant; ohne Datum nur die Tageszeit, auf ±12 h gefaltet."""
    if (zeit := _zeit(datum, uhrzeit)) is not None:
        return round((zeit - jetzt).total_seconds())
    if datum is not None:
        return None
    try:
        tageszeit = datetime.strptime(str(uhrzeit), "%H:%M")
    except ValueError:
        return None
    sekunden = (
        (tageszeit.hour - jetzt.hour) * 3600 + (tageszeit.minute - jetzt.minute) * 60 - jetzt.second
    )
    return (sekunden + 43200) % 86400 - 43200


def _zeit(datum: str | None, uhrzeit: str | None) -> datetime | None:
    """`TT.MM.JJJJ` und `hh:mm` als Ortszeit in der Zeitzone von Home Assistant; `00.00.0000` ist keine Zeit."""
    try:
        zeit = datetime.strptime(f"{datum} {uhrzeit}", "%d.%m.%Y %H:%M")
    except (TypeError, ValueError):
        return None
    return zeit.replace(tzinfo=dt_util.get_default_time_zone())
