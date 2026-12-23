"""Werte des Kessels beim Eintritt einer Störung, für den Diagnose-Export.

Festgehalten wird nur, was der Abruf ohnehin liest. Welche Adressen das sind, steht je Baureihe
in `geraete/*.py`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from .. import geraete
from ..client.gemeinsam import alarmcode_stoerung
from ..error_texts import ist_alarm
from . import meldungszahl

# Wie der Fehlerspeicher im Feuerungsautomaten.
JE_KESSEL = 10

Meldung = tuple[str, str, str, int, int]


class Beobachter:
    """Merkt sich die bekannten Störungen; der erste Abruf nach dem Start gilt als bekannt."""

    def __init__(self) -> None:
        self._gesehen: set[Meldung] | None = None
        self._codes: dict[str, int] = {}

    def neue(self, coordinator: Any, zeit: datetime) -> list[Meldung]:
        """Störungen, die seit dem letzten Abruf dazukamen."""
        speicher = (coordinator.data or {}).get("stoerspeicher")
        if speicher is not None:
            # Ein vorübergehend leerer Speicher darf alte Einträge nicht wieder zu neuen machen.
            aktuell = set(meldungszahl.aus_speicher(speicher))
            neu = set() if self._gesehen is None else aktuell - self._gesehen
            self._gesehen = (self._gesehen or set()) | aktuell
            return sorted(neu)
        if getattr(coordinator.client, "stoerspeicher_vorhanden", None) is False:
            return self._aus_alarmcode(coordinator, zeit)
        return []

    def _aus_alarmcode(self, coordinator: Any, zeit: datetime) -> list[Meldung]:
        neu = []
        for oid, wert in ((coordinator.data or {}).get("oids") or {}).items():
            if not oid.endswith(meldungszahl.ALARMCODE):
                continue
            stoerung = alarmcode_stoerung(wert)
            if stoerung is None:
                continue
            code = int(float(wert)) if stoerung else 0
            vorher = self._codes.get(oid)
            self._codes[oid] = code
            if code and vorher is not None and code != vorher:
                art = "A" if ist_alarm(code) else "E"
                tag, uhr = zeit.date().isoformat(), zeit.strftime("%H:%M:%S")
                neu.append((tag, uhr, art, code, int(oid.split("/")[2])))
        return neu


def _adressen(coordinator: Any, knoten: int) -> list[str]:
    """Die Adressen der Erzeuger an einem Knoten; an der DuoWIN sind es zwei Funktionen."""
    gefunden: dict[str, None] = {}
    for d in (coordinator.data or {}).get("devices") or []:
        teile = str(d.get("oid") or "").split("/")
        if len(teile) < 4 or teile[2] != str(knoten):
            continue
        for adresse in geraete.BEFUND.get(d.get("fct_type"), {}).get("momentaufnahme", ()):
            gefunden["/".join(teile[:4]) + adresse] = None
    return list(gefunden)


def messen(coordinator: Any, archiv: Any, beobachter: Beobachter, zeit: datetime) -> bool:
    """Je Kessel mit einer neuen Störung eine Aufnahme; wahr, wenn eine dazukam."""
    je_knoten: dict[int, list[Meldung]] = {}
    for meldung in beobachter.neue(coordinator, zeit):
        if (meldung[2], meldung[3]) not in meldungszahl.VERBINDUNG:
            je_knoten.setdefault(meldung[4], []).append(meldung)
    aufgenommen = False
    for knoten, meldungen in je_knoten.items():
        werte = _werte(coordinator, _adressen(coordinator, knoten))
        if not werte:
            continue
        liste = archiv.momentaufnahmen.setdefault(str(knoten), [])
        liste.append(
            {
                "zeit": zeit.isoformat(timespec="seconds"),
                "meldungen": [_meldung(m, zeit) for m in meldungen],
                "werte": werte,
            }
        )
        del liste[:-JE_KESSEL]
        aufgenommen = True
    return aufgenommen


def _meldung(meldung: Meldung, zeit: datetime) -> dict[str, Any]:
    tag, uhr, art, code, _ = meldung
    gemeldet = f"{tag}T{uhr}"
    abstand = zeit - datetime.fromisoformat(gemeldet)
    return {
        "art": art,
        "code": code,
        "gemeldet": gemeldet,
        "abstand_s": round(abstand.total_seconds()),
    }


def _werte(coordinator: Any, adressen: list[str]) -> dict[str, dict[str, Any]]:
    """Wert und Alter in Sekunden je Adresse; was der Abruf nicht führt, entfällt."""
    oids = (coordinator.data or {}).get("oids") or {}
    gelesen = getattr(coordinator.client, "gelesen", None) or {}
    jetzt = dt_util.utcnow()
    werte = {}
    for oid in adressen:
        if (wert := oids.get(oid)) is None:
            continue
        stand = gelesen.get(oid)
        alter = None if stand is None else round((jetzt - stand).total_seconds())
        werte[oid] = {"wert": wert, "alter_s": alter}
    return werte
