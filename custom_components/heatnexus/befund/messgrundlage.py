"""Was der Befund je Takt über Automatik, Räume und Umstellungen an der Steuerung festhält."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from ..automatik.eingaben import NICHT_ERREICHBAR, ist_thermostat, zahl
from ..automatik.regel import absenkung_laeuft

# Typen der Beschreibungen, deren Wert man an der Steuerung einstellt.
STELLWERTE = frozenset({"number", "select", "switch", "time", "date"})
# Die Restzeit einer Vorgabe zählt an der Steuerung herunter; ihr Wechsel ist keine Umstellung.
NICHT_VERGLEICHEN = ("/2/10/0",)
# So lange nach einem Schreibvorgang über HeatNexus gilt derselbe Wert im Abruf als dessen Folge.
NACHLAUF_S = 1800


def automatik(laufzeit: Any, jetzt: datetime) -> dict[str, Any]:
    """Zustand, Fremdwärme, eigene Absenkung in K und Verschiebung der Heizkurve; ohne Automatik leer."""
    if laufzeit is None:
        return {}
    g = laufzeit.gedaechtnis
    absenkung = 0.0
    if (
        absenkung_laeuft(g, jetzt)
        and g.absenkung_basis is not None
        and g.absenkung_soll is not None
    ):
        absenkung = round(g.absenkung_basis - g.absenkung_soll, 1)
    kurve = getattr(laufzeit, "kurve", None)
    return {
        "zustand": str(getattr(laufzeit.zustand, "value", laufzeit.zustand)),
        "vorrang": bool(laufzeit.vorrang_liefert()) if laufzeit.konfig.get("vorrang") else None,
        "absenkung": absenkung,
        "kurve": getattr(kurve, "verschiebung", None),
        "block": getattr(laufzeit, "messblock", None),
        "pv": (getattr(laufzeit, "pv_tage", None) or {}).get(jetzt.date().isoformat()),
    }


def anforderung(entity_id: str, zustand: str, attribute: Mapping[str, Any]) -> float | None:
    """Wärmeanforderung eines Thermostats in Prozent; ohne Prozentwert 0 oder 100 nach `hvac_action`."""
    if not ist_thermostat(entity_id) or zustand in NICHT_ERREICHBAR:
        return None
    if zustand == "off":
        return 0.0
    if (prozent := zahl(attribute.get("heating_power"))) is not None:
        return prozent
    aktion = attribute.get("hvac_action")
    return None if aktion is None else (100.0 if aktion == "heating" else 0.0)


def stellwerte(daten: Mapping[str, Any]) -> dict[str, str]:
    """Die gelesenen Werte aller Stellwerte einer Anlage, nach voller Adresse."""
    werte = daten.get("oids") or {}
    adressen = {
        d["oid"]
        for d in daten.get("devices") or []
        if d.get("type") in STELLWERTE and d.get("oid") and not d["oid"].endswith(NICHT_VERGLEICHEN)
    }
    return {a: str(werte[a]) for a in adressen if werte.get(a) is not None}


class Umstellungen:
    """Erkennt Umstellungen: geschrieben über HeatNexus außerhalb der Automatik oder an der Anlage."""

    def __init__(self) -> None:
        self._vorher: dict[str, str] | None = None
        self._gesehen = 0
        # Adressen, die die Automatik seit dem letzten Takt geschrieben hat.
        self.automatik: list[str] = []

    def pruefen(
        self, client: Any, daten: Mapping[str, Any], jetzt: float
    ) -> list[tuple[str, str, str]]:
        """Neue Umstellungen seit dem letzten Takt als `(Adresse, Wert, Quelle)`.

        Der erste Takt nach dem Start legt nur den Bezug fest.
        """
        geschrieben = [e for e in getattr(client, "schreibvorgaenge", ()) if e[0] > self._gesehen]
        if geschrieben:
            self._gesehen = geschrieben[-1][0]
        gefunden = [(e[2], e[3], "heatnexus") for e in geschrieben if e[4] != "automatik"]
        self.automatik = [e[2] for e in geschrieben if e[4] == "automatik"]
        jetzt_werte = stellwerte(daten)
        vorher, self._vorher = self._vorher, jetzt_werte
        if vorher is None:
            return gefunden
        frisch = [e for e in getattr(client, "schreibvorgaenge", ()) if jetzt - e[1] <= NACHLAUF_S]
        for adresse, wert in sorted(jetzt_werte.items()):
            alt = vorher.get(adresse)
            if alt is None or _gleich(alt, wert):
                continue
            if not any(e[2] == adresse and _gleich(e[3], wert) for e in frisch):
                gefunden.append((adresse, wert, "anlage"))
        return gefunden


def eingriffe(adressen: list[str], prefix: str) -> int:
    """Ein Eingriff je Takt mit Schreiben an diesem Heizkreis; Temperatur und Dauer zählen als einer."""
    return int(any(a.startswith(f"{prefix}/") for a in adressen))


def _gleich(a: str, b: str) -> bool:
    """Gleich als Zahl, sonst als Text; die Steuerung meldet „15.0“, wo „15“ geschrieben wurde."""
    x, y = zahl(a), zahl(b)
    return x == y if x is not None and y is not None else a == b
