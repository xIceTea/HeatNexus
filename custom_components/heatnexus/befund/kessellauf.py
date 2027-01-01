"""Brennerläufe aus `2/1` Betriebsphase: Flamme, Dauer von Zündung und Ausbrand, Ursache des Endes."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from ..client.gemeinsam import alarmcode_stoerung
from ..error_texts import ist_alarm
from ..geraete.brenner import BETRIEBSPHASEN
from .archiv import LAUF_LUECKE, Archiv, zeitpunkt

ZUENDPHASE = 6
STABILISIERUNG = 7
MODULATION = 8
AUSBRAND = 17
# Brennerphase aus `20/108` Betriebszustand.
REINIGUNGSAUSBRAND = 0x0513
STOERUNG_BYTE = 0x99
# `2/0` Alarmcode, mit dem der Kessel in den taktenden Notbetrieb geht.
NOTBETRIEB = frozenset({320, 321, 322, 323, 325, 326, 390})
# Fehler und Infos, zu denen die Steuerung „Brenner gesperrt“ oder „Kessel geht in den Ausbrand“ schreibt.
# Alarme sperren den Brenner ohnehin; jede andere Meldung gilt nicht als Ursache.
BRENNER_GESPERRT = frozenset({247, 345, 346, 395, 582, 595})
# Der Alarmcode kommt im langsameren Takt als die Phase; so lange nach dem Ende gilt er noch dem Lauf.
NACHLAUF = timedelta(minutes=10)
# Eine Dauer zählt nur, wenn an beiden Wechseln der Phase höchstens so viel zwischen zwei Abrufen lag.
GENAU = timedelta(seconds=90)
# Unter 6 °C startet der Frostschutz des Kessels, bis 12 °C läuft er. Bis zur Zündung vergehen Minuten,
# deshalb zählt die obere Grenze.
FROST_C = 12.0
# Eigene Rechengrenze, kein Gerätewert: Endet die Modulation so bald nach einer Umstellung, gilt sie als Ursache.
UMSTELLUNG_WIRKT = timedelta(minutes=5)


def haelt_den_brenner_auf(alarm: float | None) -> bool:
    """Ob der `2/0` Alarmcode den Brenner sperrt oder in den Notbetrieb schickt; „Wartung“ tut das nicht."""
    if not alarmcode_stoerung(alarm):
        return False
    code = int(alarm or 0)
    return code in NOTBETRIEB or code in BRENNER_GESPERRT or ist_alarm(code)


def lauf_luecke(abstand: timedelta) -> timedelta:
    """Ab wann ein Lauf als unbeobachtet gilt; ein einzelner ausgefallener Abruf reicht dafür nicht."""
    return max(LAUF_LUECKE, 2 * abstand)


@dataclass(frozen=True)
class Takt:
    """Was ein Abruf ergab; `None` heißt: nicht gelesen."""

    # Zeitpunkt des Abrufs von `2/1` Betriebsphase.
    zeit: datetime
    phase: int
    # Planmäßiger Abstand zum nächsten Abruf; so ungenau sind Beginn und Ende bekannt.
    abstand: timedelta = timedelta(0)
    # `0/7` Kesseltemperatur in °C.
    temperatur: float | None = None
    # `2/0` Alarmcode; 0 heißt: keine Meldung.
    alarm: int | None = 0
    brennerphase: int | None = None
    # Gelesene Höchstlaufzeit der Modulation in Minuten.
    grenze_min: float | None = None
    # Wie lange der letzte Schreibvorgang von Hand über HeatNexus her ist.
    gestellt_vor: timedelta | None = None
    mindest: float | None = None
    # BioWIN 2 und PuroWIN zünden selbst; nur dort zählen Zünd- und Ausbranddauer.
    zuendet_selbst: bool = True
    # Darunter liegt der Kessel nahe seiner Mindesttemperatur; ab so vielen Minuten am Stück wird es gemerkt.
    kalt_unter: float | None = None
    kalt_ab_min: float | None = None
    # Wer gerade Wärme anfordert, siehe `anlass.py`; leer ohne Beleg.
    anlass: tuple[str, ...] = ()


def merkmale(lauf: list[Any]) -> dict[str, Any]:
    """Das vierte Feld eines gespeicherten Laufs; ältere Läufe haben keins."""
    return lauf[3] if len(lauf) > 3 and isinstance(lauf[3], dict) else {}


def _mindest(t: Takt) -> float | None:
    """`20/28` Minimale Laufzeit, bei langsamem Abruf um dessen Abstand gekürzt: Kurz gilt nur, was es sicher war."""
    if t.mindest is None or t.abstand <= GENAU:
        return t.mindest
    return max(t.mindest - t.abstand.total_seconds() / 60, 0.0)


class Verfolger:
    """Ein Kessel: verfolgt die Phasen und schreibt seine Läufe ins Archiv; der Stand lebt im Speicher."""

    def __init__(self) -> None:
        self._vergessen()
        # Zeitpunkt des letzten Abrufs und die Abstände, die davor und danach galten.
        self._abruf: datetime | None = None
        self._vorher = self._naechster = timedelta(0)

    def rueckblick(self, zeit: datetime, abstand: timedelta) -> timedelta:
        """Der Abstand für die Pause vor diesem Abruf: Unter dem Budget ändert er sich mit jedem."""
        if zeit != self._abruf:
            self._abruf, self._vorher, self._naechster = zeit, self._naechster, abstand
        return max(self._vorher, abstand)

    def _vergessen(self) -> None:
        """Von vorn beginnen: beim Start und nach einer Lücke, in der niemand die Phase las."""
        self._phase: int | None = None
        self._gelesen: datetime | None = None
        # Beginn der Phase und ob er auf `GENAU` bekannt ist.
        self._seit: datetime | None = None
        self._seit_genau = False
        # Dauer der eben beendeten Phase in Minuten, soweit genau bekannt.
        self._dauer: float | None = None
        # Der Alarmcode zu Beginn des Laufs oder nach einem Neustart: Was da schon anstand, hat den
        # Lauf nicht nachweislich beendet.
        self._alarm: int | None = None
        self._grund: str | None = None
        self._ende: datetime | None = None
        # Ob die laufende Zündung bei kaltem Kessel begann.
        self._frost = False
        # Wer die Wärme dieser Zündung anforderte.
        self._anlass: tuple[str, ...] = ()
        # Seit wann die Modulation ununterbrochen nahe der Mindesttemperatur läuft.
        self._kalt_seit: datetime | None = None

    def takt(self, archiv: Archiv, kessel: str, t: Takt) -> None:
        """Einen Abruf verbuchen: Lauf beginnen, fortführen oder mit Ursache beenden."""
        if t.zeit == self._gelesen:
            return
        t = replace(t, abstand=self.rueckblick(t.zeit, t.abstand))
        if self._gelesen and not timedelta(0) < t.zeit - self._gelesen <= lauf_luecke(t.abstand):
            self._vergessen()
        if self._phase is None or self._alarm is None:
            self._alarm = t.alarm
        self._uhr(t)
        if t.phase != MODULATION:
            self._kalt_seit = None
        if t.phase == ZUENDPHASE != self._phase:
            kalt = t.temperatur is not None and t.temperatur < FROST_C
            self._frost = kalt and t.zuendet_selbst
            self._anlass = ()
        if t.phase in (ZUENDPHASE, STABILISIERUNG):
            # Der erste Beleg gilt: Was später dazukommt, hat den Lauf nicht angefordert.
            self._anlass = self._anlass or t.anlass
        elif t.phase not in BETRIEBSPHASEN:
            # Auch ohne gelesene Zündphase beginnt der nächste Lauf ohne den alten Anlass.
            self._anlass = ()
        if t.phase in BETRIEBSPHASEN:
            self._brennt(archiv, kessel, t)
        else:
            self._ruht(archiv, kessel, t)
        self._gelesen, self._phase = t.zeit, t.phase

    def _uhr(self, t: Takt) -> None:
        """Bei einem Wechsel die Dauer der beendeten Phase bestimmen; nach einer Lücke bleibt sie offen."""
        self._dauer = None
        if t.phase == self._phase:
            return
        dicht = self._gelesen is not None and t.zeit - self._gelesen <= GENAU
        if dicht and self._seit_genau and self._seit is not None and t.zuendet_selbst:
            self._dauer = round((t.zeit - self._seit).total_seconds() / 60, 1)
        self._seit, self._seit_genau = t.zeit, dicht

    def _dauer_merken(self, archiv: Archiv, kessel: str) -> None:
        feld = {ZUENDPHASE: "zuendung", AUSBRAND: "ausbrand"}.get(self._phase or 0)
        if feld and self._dauer is not None:
            archiv.lauf_merken(kessel, {feld: self._dauer})

    def _umgestellt(self, t: Takt) -> bool:
        return t.gestellt_vor is not None and t.gestellt_vor <= t.abstand + UMSTELLUNG_WIRKT

    def _brennt(self, archiv: Archiv, kessel: str, t: Takt) -> None:
        archiv.kessel_lauf(kessel, t.zeit, True, _mindest(t), lauf_luecke(t.abstand))
        self._ende = None
        self._dauer_merken(archiv, kessel)
        beginn = zeitpunkt(archiv.lauf_offen[kessel]["beginn"], t.zeit)
        if beginn == t.zeit or self._phase is None:
            self._alarm, self._grund = t.alarm, None
        if self._phase == ZUENDPHASE and self._frost:
            archiv.lauf_merken(kessel, {"frost": True})
        if self._anlass and (t.phase == STABILISIERUNG or self._phase == ZUENDPHASE):
            archiv.lauf_merken(kessel, {"anlass": list(self._anlass)})
        if t.phase == MODULATION:
            self._grund = None
            if t.temperatur is not None and t.zuendet_selbst:
                archiv.lauf_hoechstwert(kessel, "tk_max", t.temperatur)
            self._mindesttemperatur(archiv, kessel, t)
        elif t.phase == AUSBRAND:
            if self._phase == MODULATION:
                self._grund = self._stoppgrund(t, beginn)
            if t.brennerphase == REINIGUNGSAUSBRAND:
                self._grund = "reinigungsausbrand"

    def _mindesttemperatur(self, archiv: Archiv, kessel: str, t: Takt) -> None:
        """Die längste Zeit am Stück merken, in der die Modulation unter `kalt_unter` bleibt."""
        if t.temperatur is None or t.kalt_unter is None or t.temperatur >= t.kalt_unter:
            self._kalt_seit = None
            return
        self._kalt_seit = self._kalt_seit or t.zeit
        minuten = (t.zeit - self._kalt_seit).total_seconds() / 60
        if t.kalt_ab_min and minuten > t.kalt_ab_min:
            archiv.lauf_hoechstwert(kessel, "kalt_min", round(minuten))

    def _ruht(self, archiv: Archiv, kessel: str, t: Takt) -> None:
        offen = archiv.lauf_offen.get(kessel)
        if offen is None:
            nachlauf = self._ende is not None and t.zeit - self._ende <= NACHLAUF
            if nachlauf and (ursache := self._alarmursache(t)):
                archiv.lauf_nachtragen(kessel, {"ursache": ursache})
                self._ende = None
            return
        beobachtet = t.zeit - zeitpunkt(offen["zuletzt"], t.zeit) <= lauf_luecke(t.abstand)
        if beobachtet:
            self._dauer_merken(archiv, kessel)
            if self._phase == MODULATION and self._umgestellt(t):
                self._grund = "umstellung"
            alarm = self._alarmursache(t)
            if ursache := alarm or self._grund:
                archiv.lauf_merken(kessel, {"ursache": ursache})
            self._ende = None if alarm else t.zeit
        archiv.kessel_lauf(kessel, t.zeit, False, luecke=lauf_luecke(t.abstand))

    def _alarmursache(self, t: Takt) -> str | None:
        if t.alarm in NOTBETRIEB:
            return "notbetrieb"
        stoerphase = t.brennerphase is not None and t.brennerphase >> 8 == STOERUNG_BYTE
        if stoerphase or (t.alarm != self._alarm and haelt_den_brenner_auf(t.alarm)):
            return "stoerung"
        return None

    def _stoppgrund(self, t: Takt, beginn: datetime) -> str | None:
        """Warum die Modulation endete; ein Abruftakt zählt als Unschärfe der Laufzeit."""
        if t.grenze_min and t.zeit - beginn >= timedelta(minutes=t.grenze_min) - t.abstand:
            return "hoechstlaufzeit"
        return "umstellung" if self._umgestellt(t) else None
