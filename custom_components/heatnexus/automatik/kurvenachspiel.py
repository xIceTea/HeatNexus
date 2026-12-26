"""Adaptive Heizkurve: die sieben Tage vor dem Einschalten aus dem Rekorder nachspielen.

Ohne Home Assistant bis auf das Lesen. Ein Wert gilt bis zur nächsten Zeile des Rekorders;
`unavailable` und `unknown` beenden ihn. Gerechnet wird mit `heizkurve.nachspielen`.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, tzinfo
import logging
from typing import Any

from . import eingaben, heizkurve

_LOGGER = logging.getLogger(__name__)

FRIST_S = 60
# Warum ein Nachspiel keine Tage brachte; die Anzeige nennt den Grund.
REKORDER = "rekorder"
FRIST = "frist"
FEHLER = "fehler"
BETRIEBSART = "betriebsart"
KEINE_WERTE = "keine_werte"
TAKT = heizkurve.Schwellen().takt
# Protokoll ohne Nachspiel: je Grund ein ganzer Satz, so greift die Übersetzung.
OHNE_NACHSPIEL = {
    REKORDER: "Kein Rekorder. "
    "Die Automatik rechnet die Heizkurve 7 Tage lang und schreibt ab {datum}.",
    FRIST: "Verlauf nicht innerhalb von 60\u202fs gelesen. "
    "Die Automatik rechnet die Heizkurve 7 Tage lang und schreibt ab {datum}.",
    FEHLER: "Verlauf nicht lesbar. "
    "Die Automatik rechnet die Heizkurve 7 Tage lang und schreibt ab {datum}.",
    BETRIEBSART: "Betriebsart des Heizkreises fehlt im Verlauf. "
    "Die Automatik rechnet die Heizkurve 7 Tage lang und schreibt ab {datum}.",
}
# `seit` liegt eine Woche oder länger zurück; das Nachspiel änderte nichts mehr.
ABGELAUFEN = "abgelaufen"
# Takte, in denen die Automatik ausgeschaltet war, rechnet auch der Betrieb nicht.
AUTOMATIK_AUS = "aus"


def probe_aus(zustand: Any, frisch: bool, fenster: bool, fremd: bool) -> heizkurve.Probe:
    """Ein Thermostat als Probe; ohne Prozentwert zählt `hvac_action` als 0 oder 100 %."""
    if zustand is None:
        return heizkurve.Probe(None, None, None, gueltig=False)
    a = zustand.attributes
    gueltig = frisch and zustand.state not in (*eingaben.NICHT_ERREICHBAR, "off")
    anforderung = eingaben.zahl(a.get("heating_power"))
    if anforderung is None and a.get("hvac_action") is not None:
        anforderung = 100.0 if a.get("hvac_action") == "heating" else 0.0
    return heizkurve.Probe(
        eingaben.zahl(a.get("current_temperature")),
        eingaben.zahl(a.get("temperature")),
        anforderung,
        gueltig=gueltig,
        fenster=fenster,
        fremdwaerme=fremd,
    )


class Reihe:
    """Die Zeilen einer Entität; `um` liefert den Zustand, der zu einer Zeit galt."""

    def __init__(self, zustaende: Sequence[Any]) -> None:
        zeilen = sorted(zustaende, key=lambda z: z.last_updated)
        self._zeiten = [z.last_updated for z in zeilen]
        self._zeilen = zeilen

    def __bool__(self) -> bool:
        """Wahr, sobald der Rekorder eine Zeile hat."""
        return bool(self._zeilen)

    def um(self, zeit: datetime) -> Any:
        i = bisect_right(self._zeiten, zeit) - 1
        if i < 0 or self._zeilen[i].state in eingaben.NICHT_ERREICHBAR:
            return None
        return self._zeilen[i]

    def an(self, zeit: datetime) -> bool:
        return (z := self.um(zeit)) is not None and z.state == "on"

    def aussen(self, zeit: datetime) -> float | None:
        """Die Außentemperatur; Fehlwerte eines defekten Fühlers fehlen wie im Betrieb."""
        if (z := self.um(zeit)) is None:
            return None
        return eingaben.temperatur(z.state, eingaben.AUSSEN_BEREICH)


@dataclass(frozen=True)
class Eingaben:
    """Was das Nachspiel braucht, auf der Schleife gesammelt; Entitäten als `entity_id`."""

    seit: datetime
    zone: tzinfo
    raeume: tuple[str, ...]
    # Je Raum die Fensterkontakte an seinem Gerät; ohne eigene gilt `gemeinsam`.
    fenster: Mapping[str, tuple[str, ...]]
    gemeinsam: tuple[str, ...]
    # Je Ofen im Raum die Räume, die er wärmt.
    oefen: Mapping[str, frozenset[str]]
    aussen: str | None
    betriebsart: str | None
    # Der Text von `2/9` = 2 Absenkbetrieb in jeder Sprache; der Rekorder hält nur den Text.
    absenkbetrieb: frozenset[str]
    zustand: str | None
    # Zustand der Automatik → Text für `warten` oder `zuruecksetzen`.
    warten_je_zustand: Mapping[str, str]
    andere_je_zustand: Mapping[str, str]
    # Was der Rekorder nicht hält (Betriebswahl, Raumeinfluss), mit dem heutigen Wert.
    warten_heute: str | None
    grenze_k: float
    raum_fehlt: timedelta
    tau_h: float
    namen: Mapping[str, str] = field(default_factory=dict)
    stand: heizkurve.Stand = field(default_factory=heizkurve.Stand)

    @property
    def von(self) -> datetime:
        return heizkurve.haette_von(self.seit)

    def entitaeten(self) -> tuple[list[str], list[str]]:
        """Thermostate (mit Attributen) und die übrigen Entitäten, die das Nachspiel liest."""
        uebrige = {*self.gemeinsam, *self.oefen}
        uebrige |= {e for liste in self.fenster.values() for e in liste}
        uebrige |= {e for e in (self.aussen, self.betriebsart, self.zustand) if e}
        return list(self.raeume), sorted(uebrige - set(self.raeume))


def _takte(e: Eingaben) -> Iterator[datetime]:
    """Die Takte vor `seit` in UTC; die Zeitumstellung verschiebt sie nicht."""
    zeit, ende = e.von.astimezone(UTC), e.seit.astimezone(UTC)
    while zeit < ende:
        yield zeit
        zeit += TAKT


def _gedaempft(e: Eingaben, aussen: Reihe) -> Iterator[float | None]:
    """Die gedämpfte AT je Takt; sie beginnt mit dem Mittel des ersten Tages, wie im Betrieb."""
    erster_tag = [
        w for t in _takte(e) if t < e.von + heizkurve.TAG and (w := aussen.aussen(t)) is not None
    ]
    mittel = sum(erster_tag) / len(erster_tag) if erster_tag else None
    stufen = None if mittel is None else (mittel, mittel)
    takt_s = TAKT.total_seconds()
    for t in _takte(e):
        if (at := aussen.aussen(t)) is not None:
            stufen = eingaben.daempfen(stufen, at, takt_s, e.tau_h)
        yield None if stufen is None else stufen[1]


def _proben(e: Eingaben, r: Mapping[str, Reihe], t: datetime) -> dict[str, heizkurve.Probe]:
    gemeinsam = any(r[f].an(t) for f in e.gemeinsam)
    fremd = {raum for ofen, raeume in e.oefen.items() if r[ofen].an(t) for raum in raeume}
    proben = {}
    for raum in e.raeume:
        eigene = e.fenster.get(raum) or ()
        fenster = any(r[f].an(t) for f in eigene) if eigene else gemeinsam
        proben[raum] = probe_aus(r[raum].um(t), True, fenster, raum in fremd)
    return proben


def _umfeld(e: Eingaben, r: Mapping[str, Reihe], t: datetime, at: float | None) -> heizkurve.Umfeld:
    zustand = r[e.zustand].um(t) if e.zustand else None
    zustand = zustand.state if zustand is not None else None
    art = r[e.betriebsart].um(t) if e.betriebsart else None
    absenk = "Absenkbetrieb" if art is not None and art.state in e.absenkbetrieb else None
    warten = e.warten_je_zustand.get(zustand or "") or e.warten_heute or absenk
    # Wie im Betrieb gewinnt das Zurücksetzen über das Warten.
    andere = e.andere_je_zustand.get(zustand or "")
    return heizkurve.Umfeld(
        jetzt=t.astimezone(e.zone),
        grenze_k=e.grenze_k,
        at_gedaempft=at,
        warten=warten,
        zuruecksetzen=andere,
        raum_fehlt=e.raum_fehlt,
        namen=e.namen,
    )


def rechnen(
    e: Eingaben, zustaende: Mapping[str, Sequence[Any]]
) -> tuple[heizkurve.Stand, tuple[tuple[datetime, str, float], ...], int] | str:
    """Das Nachspiel aus den Zeilen des Rekorders; ohne Betriebsart im Verlauf nur der Grund."""
    thermostate, uebrige = e.entitaeten()
    reihen = {k: Reihe(zustaende.get(k) or ()) for k in (*thermostate, *uebrige)}
    if not e.betriebsart or not reihen[e.betriebsart]:
        return BETRIEBSART
    proben, umfelder = [], []
    for t, at in zip(_takte(e), _gedaempft(e, reihen.get(e.aussen) or Reihe(())), strict=True):
        zustand = reihen[e.zustand].um(t) if e.zustand else None
        if zustand is not None and zustand.state == AUTOMATIK_AUS:
            continue
        proben.append(_proben(e, reihen, t))
        umfelder.append(_umfeld(e, reihen, t, at))
    return heizkurve.nachspielen(e.seit, proben, umfelder, e.stand)


def _datum(zeit: datetime) -> str:
    return f"{zeit:%d.%m. %H:%M}"


def zusammenfassung(
    vorlauf: Mapping[str, Any], von: datetime, bis: datetime, ab: datetime, jetzt: datetime
) -> str:
    """Der Eintrag im Protokoll: was nachgespielt wurde, oder warum nicht, und ab wann sie schreibt."""
    if vorlage := OHNE_NACHSPIEL.get(vorlauf.get("grund")):
        return vorlage.format(datum=_datum(ab))
    erster, letzter, tage = f"{von:%d.%m.}", f"{bis:%d.%m.}", vorlauf.get("tage", 0)
    if ab <= jetzt:
        return (
            f"Aus dem Verlauf {erster}–{letzter} vorberechnet, {tage} von 7 Tagen gezählt. "
            "Ab sofort stellt die Automatik die Heizkurve selbst."
        )
    return (
        f"Aus dem Verlauf {erster}–{letzter} vorberechnet, {tage} von 7 Tagen gezählt. "
        f"Ab {_datum(ab)} stellt die Automatik die Heizkurve selbst."
    )


async def lesen(hass: Any, e: Eingaben) -> dict[str, list[Any]]:
    """Die Zeilen des Rekorders für das Nachspiel; Attribute nur für die Thermostate."""
    from homeassistant.components.recorder import get_instance, history

    def abfrage() -> dict[str, list[Any]]:
        zustaende: dict[str, list[Any]] = {}
        for gruppe, ohne_attribute in zip(e.entitaeten(), (False, True), strict=True):
            if gruppe:
                zustaende |= history.get_significant_states(
                    hass,
                    e.von,
                    e.seit,
                    gruppe,
                    significant_changes_only=False,
                    no_attributes=ohne_attribute,
                )
        return zustaende

    return await get_instance(hass).async_add_executor_job(abfrage)
