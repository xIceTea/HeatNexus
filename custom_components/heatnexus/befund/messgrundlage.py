"""Was der Befund je Takt über Automatik, Räume und Umstellungen an der Steuerung festhält."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any

from ..automatik.eingaben import NICHT_ERREICHBAR, ist_thermostat, zahl
from ..automatik.regel import absenkung_laeuft
from ..automatik.steller import WW_LADUNG
from ..client.gemeinsam import gleicher_wert
from ..client.schreibsperre import NUR_AUFWAERTS
from ..ferienprogramm import URLAUB_BIS, ruht
from ..helpers import get_oid_value

# Typen der Beschreibungen, deren Wert man an der Steuerung einstellt.
STELLWERTE = frozenset({"number", "select", "switch", "time", "date"})
# Restzeit einer Vorgabe und Gesamtzähler laufen an der Steuerung weiter; ihr Wechsel ist keine Umstellung.
NICHT_VERGLEICHEN = ("/2/10/0", *(f"/{gnmn}/0" for gnmn in sorted(NUR_AUFWAERTS)))
# Während der Warmwasserladung (`2/9`) stellt die Steuerung `3/50` Betriebswahl selbst um.
BETRIEBSWAHL = "/3/50/0"
BETRIEBSART = "/2/9/0"
# `5/60` Einmalige Warmwasserladefreigabe; nach der Ladung setzt die Steuerung sie zurück.
WW_FREIGABE = "/5/60/0"
# So lange nach einem Schreibvorgang über HeatNexus gilt derselbe Wert im Abruf als dessen Folge.
NACHLAUF_S = 1800
# Herkunft der Schreibvorgänge, die von selbst laufen; sie sind keine Umstellung von Hand.
SELBSTTAETIG = frozenset({"automatik", "stromtarif", "hybridpreis"})
# Der Energy Pilot schaltet `50/59` Grundzustand hin und zurück; nur `60/5` zählt als Umstellung.
ENERGY_PILOT = "energy_pilot"
GRUNDZUSTAND = "/50/59/0"
# Einstellungen am Kessel, mit denen man den Brenner abstellt: `39/90` Brenner sperren, `9/75` Betriebswahl
# (AUS, Serviceausbrand) und `39/95` Brennstoffzuführung anfordern.
STOPP_KESSEL = ("/39/90/0", "/9/75/0", "/39/95/0")
# Dasselbe über die Wärmeanforderung: `3/50` Betriebswahl des Heizkreises und `20/15` Betriebswahl des Puffers.
STOPP_ANLAGE = ("/3/50/0", "/20/15/0")
# Zustände, in denen die Automatik an die Steuerung schreibt; beim Beobachten nur vorgemerkt.
EINGRIFFE = frozenset({"sonnentag", "nur_ww", "heizpause", "abwesend", "heizkurve"})


def im_abruf(coordinator: Any, prefix: str, adresse: str | None) -> bool:
    """Ob die Adresse ohnehin zyklisch gelesen wird; der Befund fragt für sie nichts zusätzlich an."""
    plan = getattr(getattr(coordinator, "client", None), "abrufplan", None)
    return (
        adresse is not None and isinstance(plan, set | frozenset) and f"{prefix}{adresse}" in plan
    )


def abgerufen(coordinator: Any, prefix: str, adresse: str | None) -> float | None:
    """Der Wert einer Adresse, die ohnehin zyklisch gelesen wird; sonst `None`."""
    if not im_abruf(coordinator, prefix, adresse):
        return None
    return get_oid_value(coordinator, adresse, prefix)  # type: ignore[arg-type]


def zuletzt_gestellt(client: Any, prefix: str, jetzt: float) -> timedelta | None:
    """Wie lange die letzte Umstellung von Hand her ist, die diesen Kessel abstellen kann."""
    zeiten = [
        e[1]
        for e in getattr(client, "schreibvorgaenge", ())
        if not _selbsttaetig(e) and _stellt_ab(str(e[2]), prefix)
    ]
    return timedelta(seconds=jetzt - max(zeiten)) if zeiten else None


def _stellt_ab(adresse: str, prefix: str) -> bool:
    return adresse.endswith(STOPP_ANLAGE) or adresse in {f"{prefix}{a}" for a in STOPP_KESSEL}


def automatik(laufzeit: Any, jetzt: datetime) -> dict[str, Any]:
    """Zustand, Fremdwärme, eigene Absenkung in K und Verschiebung der Heizkurve; ohne Automatik leer.

    Beim Beobachten und in Rechenwochen gilt, was an der Steuerung wirkt; das Vorgemerkte steht getrennt.
    """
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
    kurve = getattr(getattr(laufzeit, "kurve", None), "verschiebung", None)
    zustand = str(getattr(laufzeit.zustand, "value", laufzeit.zustand))
    vorgemerkt = None
    if getattr(laufzeit, "beobachten", False):
        vorgemerkt = zustand
        zustand = "programm" if zustand in EINGRIFFE else zustand
        absenkung, kurve = 0.0, 0.0 if kurve is not None else None
    return {
        "zustand": zustand,
        "zustand_vorgemerkt": vorgemerkt,
        "vorrang": bool(laufzeit.vorrang_liefert()) if laufzeit.konfig.get("vorrang") else None,
        "absenkung": absenkung,
        "kurve": kurve,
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


def abruf(daten: Mapping[str, Any]) -> set[str]:
    """`2/9` Betriebsart jedes Heizkreises, soweit beschrieben; sie erkennt die Warmwasserladung."""
    beschreibungen = daten.get("devices") or []
    vorhanden = {d.get("oid") for d in beschreibungen}
    kreise = {d.get("prefix") for d in beschreibungen if d.get("type") == "climate"}
    return {f"{p}{BETRIEBSART}" for p in kreise if p and f"{p}{BETRIEBSART}" in vorhanden}


def stellwerte(daten: Mapping[str, Any]) -> dict[str, str]:
    """Die gelesenen Werte aller Stellwerte einer Anlage, nach voller Adresse."""
    werte = daten.get("oids") or {}
    adressen = {
        d["oid"]
        for d in daten.get("devices") or []
        if d.get("type") in STELLWERTE and d.get("oid") and not d["oid"].endswith(NICHT_VERGLEICHEN)
    }
    return {a: str(werte[a]) for a in adressen if werte.get(a) is not None}


def _von_selbst(adresse: str, wert: str, heute: date) -> bool:
    """Ob die Steuerung diesen Wert ohne Zutun einstellt."""
    if adresse.endswith(f"/{URLAUB_BIS}/0"):
        return ruht(wert, heute)
    return adresse.endswith(WW_FREIGABE) and gleicher_wert(wert, "0")


class Umstellungen:
    """Erkennt Umstellungen: geschrieben über HeatNexus außerhalb der Automatik oder an der Anlage."""

    def __init__(self) -> None:
        self._vorher: dict[str, str] | None = None
        self._gesehen = 0
        self._ladung: set[str] = set()
        # Adressen, die die Automatik seit dem letzten Takt geschrieben hat.
        self.automatik: list[str] = []

    def pruefen(
        self, client: Any, daten: Mapping[str, Any], jetzt: float, heute: date
    ) -> list[tuple[str, str, str, str | None]]:
        """Neue Umstellungen seit dem letzten Takt als `(Adresse, Wert, Quelle, alter Wert)`.

        Der erste Takt nach dem Start legt nur den Bezug fest.
        """
        geschrieben = [e for e in getattr(client, "schreibvorgaenge", ()) if e[0] > self._gesehen]
        if geschrieben:
            self._gesehen = geschrieben[-1][0]
        jetzt_werte = stellwerte(daten)
        vorher, self._vorher = self._vorher, jetzt_werte
        gefunden = [
            (e[2], e[3], "heatnexus", (vorher or {}).get(e[2]))
            for e in geschrieben
            if not _selbsttaetig(e)
        ]
        self.automatik = [e[2] for e in geschrieben if e[4] == "automatik"]
        ladung, self._ladung = self._ladung, _in_ladung(daten)
        ladung |= self._ladung
        if vorher is None:
            return gefunden
        frisch = [e for e in getattr(client, "schreibvorgaenge", ()) if jetzt - e[1] <= NACHLAUF_S]
        for adresse, wert in sorted(jetzt_werte.items()):
            alt = vorher.get(adresse)
            if alt is None or gleicher_wert(alt, wert):
                continue
            if _von_selbst(adresse, wert, heute):
                continue
            # Beginn und Ende der Ladung: die Steuerung stellt um und zurück.
            if adresse.endswith(BETRIEBSWAHL) and adresse[: -len(BETRIEBSWAHL)] in ladung:
                continue
            if not any(e[2] == adresse and gleicher_wert(e[3], wert) for e in frisch):
                gefunden.append((adresse, wert, "anlage", alt))
        return gefunden


def _selbsttaetig(eintrag: tuple) -> bool:
    """Ein Schreibvorgang `(Nummer, Zeit, Adresse, Wert, Herkunft)`, der keine Umstellung von Hand ist."""
    herkunft = eintrag[4]
    return herkunft in SELBSTTAETIG or (
        herkunft == ENERGY_PILOT and str(eintrag[2]).endswith(GRUNDZUSTAND)
    )


def _in_ladung(daten: Mapping[str, Any]) -> set[str]:
    """Präfixe der Heizkreise, deren Betriebsart gerade eine Warmwasserladung ist."""
    ergebnis = set()
    for adresse, wert in (daten.get("oids") or {}).items():
        if adresse.endswith(BETRIEBSART) and (z := zahl(wert)) is not None and int(z) in WW_LADUNG:
            ergebnis.add(adresse[: -len(BETRIEBSART)])
    return ergebnis


def eingriffe(adressen: list[str], prefix: str) -> int:
    """Ein Eingriff je Takt mit Schreiben an diesem Heizkreis; Temperatur und Dauer zählen als einer."""
    return int(any(a.startswith(f"{prefix}/") for a in adressen))
