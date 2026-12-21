"""Brennerläufe aus `2/1` Betriebsphase: Flamme, Dauer von Zündung und Ausbrand, Ursache des Endes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from .archiv import LAUF_LUECKE, Archiv

# `2/1` Betriebsphase: Stabilisierung, Modulation und Ausbrand; dieselbe Flamme wie „Brenner in Betrieb“.
FLAMME = frozenset({7, 8, 17})
ZUENDPHASE = 6
MODULATION = 8
AUSBRAND = 17
# Brennerphase aus `20/108` Betriebszustand.
REINIGUNGSAUSBRAND = 0x0513
STOERUNG_BYTE = 0x99
# `2/0` Alarmcode, mit dem der Kessel in den taktenden Notbetrieb geht.
NOTBETRIEB = frozenset({320, 321, 322, 323, 325, 326})
# Der Alarmcode kommt im langsameren Takt als die Phase; so lange nach dem Ende gilt er noch dem Lauf.
NACHLAUF = timedelta(minutes=10)
# Eine Dauer zählt nur, wenn an beiden Wechseln der Phase höchstens so viel zwischen zwei Abrufen lag.
GENAU = timedelta(seconds=90)
# Unter 6 °C startet der Frostschutz des Kessels, bis 12 °C läuft er. Bis zur Zündung vergehen Minuten,
# deshalb zählt die obere Grenze.
FROST_C = 12.0
# So schnell beendet der Kessel nach einer Umstellung die Modulation.
REAKTION = timedelta(minutes=5)
# Nach einer langen Lücke im Abruf bleibt die Laufzeit offen, statt jede Grenze zu erreichen.
UNSCHAERFE_MAX = timedelta(minutes=30)


@dataclass(frozen=True)
class Takt:
    """Was zu einem Zeitpunkt vorliegt; `None` heißt: nicht gelesen."""

    zeit: datetime
    phase: int
    # Aus einem neuen Abruf, nicht der schon bekannte Wert.
    frisch: bool = True
    # `0/7` Kesseltemperatur in °C.
    temperatur: float | None = None
    # `2/0` Alarmcode, sobald er eine Störung meldet.
    alarm: int | None = None
    brennerphase: int | None = None
    # Gelesene Höchstlaufzeit der Modulation in Minuten.
    grenze_min: float | None = None
    # Wie lange der letzte Schreibvorgang von Hand über HeatNexus her ist.
    gestellt_vor: timedelta | None = None
    mindest: float | None = None
    # BioWIN 2 und PuroWIN zünden selbst; nur dort zählen Zünd- und Ausbranddauer.
    zuendet_selbst: bool = True


def merkmale(lauf: list[Any]) -> dict[str, Any]:
    """Das vierte Feld eines gespeicherten Laufs; ältere Läufe haben keins."""
    return lauf[3] if len(lauf) > 3 and isinstance(lauf[3], dict) else {}


class Verfolger:
    """Ein Kessel: verfolgt die Phasen und schreibt seine Läufe ins Archiv; der Stand lebt im Speicher."""

    def __init__(self) -> None:
        self._phase: int | None = None
        self._gelesen: datetime | None = None
        # Beginn der Phase und ob er auf `GENAU` bekannt ist.
        self._seit: datetime | None = None
        self._seit_genau = False
        # Dauer der eben beendeten Phase in Minuten, soweit genau bekannt.
        self._dauer: float | None = None
        # Der Alarmcode zu Beginn des Laufs: Was da schon anstand, hat ihn nicht beendet.
        self._alarm: int | None = None
        self._grund: str | None = None
        self._ende: datetime | None = None
        # Ob die laufende Zündung bei kaltem Kessel begann.
        self._frost = False

    def takt(self, archiv: Archiv, kessel: str, t: Takt) -> None:
        """Einen Takt verbuchen: Lauf beginnen, fortführen oder mit Ursache beenden."""
        self._uhr(t)
        if t.phase == ZUENDPHASE != self._phase:
            kalt = t.temperatur is not None and t.temperatur < FROST_C
            self._frost = kalt and t.zuendet_selbst
        if t.phase in FLAMME:
            self._brennt(archiv, kessel, t)
        else:
            self._ruht(archiv, kessel, t)
        if t.frisch or t.phase != self._phase:
            self._gelesen = t.zeit
        self._phase = t.phase

    def _uhr(self, t: Takt) -> None:
        """Bei einem Wechsel die Dauer der beendeten Phase bestimmen; nach einer Lücke bleibt sie offen."""
        self._dauer = None
        if t.phase == self._phase:
            return
        dicht = self._gelesen is not None and self._abstand(t) <= GENAU
        if dicht and self._seit_genau and self._seit is not None and t.zuendet_selbst:
            self._dauer = round((t.zeit - self._seit).total_seconds() / 60, 1)
        self._seit, self._seit_genau = t.zeit, dicht

    def _dauer_merken(self, archiv: Archiv, kessel: str) -> None:
        feld = {ZUENDPHASE: "zuendung", AUSBRAND: "ausbrand"}.get(self._phase or 0)
        if feld and self._dauer is not None:
            archiv.lauf_merken(kessel, {feld: self._dauer})

    def _abstand(self, t: Takt) -> timedelta:
        """Zeit seit dem letzten Abruf: So ungenau ist ein Wechsel der Phase bekannt."""
        return t.zeit - self._gelesen if self._gelesen else timedelta(0)

    def _umgestellt(self, t: Takt) -> bool:
        return t.gestellt_vor is not None and t.gestellt_vor <= self._abstand(t) + REAKTION

    def _brennt(self, archiv: Archiv, kessel: str, t: Takt) -> None:
        archiv.kessel_lauf(kessel, t.zeit, True, t.mindest)
        self._ende = None
        self._dauer_merken(archiv, kessel)
        beginn = datetime.fromisoformat(archiv.lauf_offen[kessel]["beginn"])
        if beginn == t.zeit or self._phase is None:
            self._alarm, self._grund = t.alarm, None
        if self._phase == ZUENDPHASE and self._frost:
            archiv.lauf_merken(kessel, {"frost": True})
        if t.phase == MODULATION:
            self._grund = None
            if t.temperatur is not None and t.zuendet_selbst:
                archiv.lauf_hoechstwert(kessel, "tk_max", t.temperatur)
        elif t.phase == AUSBRAND:
            if self._phase == MODULATION:
                self._grund = self._stoppgrund(t, beginn)
            if t.brennerphase == REINIGUNGSAUSBRAND:
                self._grund = "reinigungsausbrand"

    def _ruht(self, archiv: Archiv, kessel: str, t: Takt) -> None:
        offen = archiv.lauf_offen.get(kessel)
        if offen is None:
            nachlauf = self._ende is not None and t.zeit - self._ende <= NACHLAUF
            if nachlauf and (ursache := self._alarmursache(t)):
                archiv.lauf_nachtragen(kessel, {"ursache": ursache})
                self._ende = None
            return
        beobachtet = t.zeit - datetime.fromisoformat(offen["zuletzt"]) <= LAUF_LUECKE
        if beobachtet:
            self._dauer_merken(archiv, kessel)
            if self._phase == MODULATION and self._umgestellt(t):
                self._grund = "umstellung"
            alarm = self._alarmursache(t)
            if ursache := alarm or self._grund:
                archiv.lauf_merken(kessel, {"ursache": ursache})
            self._ende = None if alarm else t.zeit
        archiv.kessel_lauf(kessel, t.zeit, False)

    def _alarmursache(self, t: Takt) -> str | None:
        if t.alarm in NOTBETRIEB:
            return "notbetrieb"
        stoerphase = t.brennerphase is not None and t.brennerphase >> 8 == STOERUNG_BYTE
        if stoerphase or (t.alarm is not None and t.alarm != self._alarm):
            return "stoerung"
        return None

    def _stoppgrund(self, t: Takt, beginn: datetime) -> str | None:
        """Warum die Modulation endete; ein Abruftakt zählt als Unschärfe der Laufzeit."""
        takt = min(self._abstand(t), UNSCHAERFE_MAX)
        if t.grenze_min and t.zeit - beginn >= timedelta(minutes=t.grenze_min) - takt:
            return "hoechstlaufzeit"
        return "umstellung" if self._umgestellt(t) else None
