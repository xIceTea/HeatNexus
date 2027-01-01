"""Werte des Kessels beim Eintritt einer Störung, für den Diagnose-Export.

Festgehalten wird nur, was der Abruf ohnehin liest. Welche Adressen das sind, steht je Baureihe
in `geraete/*.py`.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .. import geraete
from . import meldungszahl

# Wie der Fehlerspeicher im Feuerungsautomaten.
JE_KESSEL = 10
# Kehrt dieselbe Störung in dieser Zeit wieder, zählt die letzte Aufnahme mit, statt einen Platz zu belegen.
WIEDERKEHR = timedelta(hours=24)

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
        # Als Menge: Zwei Erzeuger eines Knotens können denselben Code führen.
        neu = set()
        for prefix in _erzeuger(coordinator):
            code = meldungszahl.alarmcode(coordinator, prefix)
            if code is None:
                continue
            vorher = self._codes.get(prefix)
            self._codes[prefix] = code
            if code and vorher is not None and code != vorher:
                neu.add(meldungszahl.aus_alarmcode(code, prefix, zeit))
        return sorted(neu)


def _erzeuger(coordinator: Any) -> dict[str, tuple[str, ...]]:
    """Je Erzeuger seine Adressen; Puffer und Heizkreise desselben Knotens führen keine."""
    gefunden: dict[str, tuple[str, ...]] = {}
    for d in (coordinator.data or {}).get("devices") or []:
        teile = str(d.get("oid") or "").split("/")
        adressen = geraete.BEFUND.get(d.get("fct_type"), {}).get("momentaufnahme")
        if len(teile) >= 4 and adressen:
            gefunden["/".join(teile[:4])] = adressen
    return gefunden


def _adressen(coordinator: Any, knoten: int) -> list[str]:
    """Die Adressen der Erzeuger an einem Knoten; mit Wärmepumpe am Kessel sind es zwei Funktionen."""
    return [
        f"{prefix}{adresse}"
        for prefix, adressen in _erzeuger(coordinator).items()
        if prefix.split("/")[2] == str(knoten)
        for adresse in adressen
    ]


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
        jetzt = zeit.isoformat(timespec="seconds")
        if liste and _kehrt_wieder(liste[-1], meldungen, zeit):
            liste[-1] |= {"wiederholt": liste[-1].get("wiederholt", 0) + 1, "zuletzt": jetzt}
        else:
            eintraege = [_meldung(m, zeit) for m in meldungen]
            liste.append({"zeit": jetzt, "meldungen": eintraege, "werte": werte})
            del liste[:-JE_KESSEL]
        aufgenommen = True
    return aufgenommen


def _kehrt_wieder(aufnahme: dict[str, Any], meldungen: list[Meldung], zeit: datetime) -> bool:
    """Ob die letzte Aufnahme dieselben Störungen führt und jünger ist als `WIEDERKEHR`."""
    try:
        bekannt = {(m["art"], m["code"]) for m in aufnahme["meldungen"]}
        zuletzt = datetime.fromisoformat(aufnahme.get("zuletzt") or aufnahme["zeit"])
    except (KeyError, TypeError, ValueError):
        return False
    return bekannt == {(m[2], m[3]) for m in meldungen} and zeit - zuletzt < WIEDERKEHR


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
