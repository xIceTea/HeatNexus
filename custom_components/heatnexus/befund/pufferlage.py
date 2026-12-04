"""Lage eines Puffers zu seiner nächsten Anforderung: Schwelle, Abstand, Trend; nur lesen.

Ein anfordernder Puffer schaltet, sobald die Temperatur oben (TPE) unter `1/15` Puffertemperatur
Sollwert − ½ `9/35` Hysterese fällt. Ein liefernder Puffer ohne laufende Anforderung führt `1/15` = 0;
eine externe Anforderung setzt ihn auf `9/57` + `9/35`, die Schwelle liegt dann bei `9/57` + ½ `9/35`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from . import form

FCT_PUFFER = 16
SOLL = "/1/15/0"
HYSTERESE = "/9/35/0"
EXTERN = "/9/57/0"
TPE = "/21/65/0"
ANFORDERUNG = "/1/100/0"
MODULFUNKTION = "/20/4/0"
ADRESSEN = (SOLL, HYSTERESE, EXTERN, TPE, ANFORDERUNG)
# `20/4` Modulfunktionen: 2 Pufferladung mit TPE, 3 Pufferladung mit TPE/TPA.
MIT_SCHWELLE = (2, 3)
TREND_FENSTER = timedelta(minutes=30)
TREND_MIN_SPANNE = timedelta(minutes=10)
# Steigt die Schwelle um mehr als das über die Temperatur oben, war es ein Sollsprung.
SPRUNG_K = 0.5
# Weiter als so viele Minuten nennt die Lage keine Zeit bis zur Schwelle.
MINUTEN_MAX = 24 * 60


@dataclass(frozen=True)
class Werte:
    """Die gelesenen Werte eines Puffers; fehlt einer, ist er `None`."""

    soll: float | None = None
    hysterese: float | None = None
    extern: float | None = None
    tpe: float | None = None
    anforderung: bool | None = None


@dataclass
class Verlauf:
    """Was ein Puffer zwischen den Takten braucht: Temperaturen oben, letzte Schwelle, Sollsprung."""

    punkte: list[tuple[datetime, float]] = field(default_factory=list)
    schwelle: float | None = None
    tpe: float | None = None
    sprung: bool = False


def schwelle(w: Werte, liefernd: bool) -> tuple[float | None, bool]:
    """Die Schwelle und ob sie erst bei einer externen Anforderung gälte."""
    if w.hysterese is None:
        return None, False
    # Ein Sollwert, der keine Schwelle über 0 °C ergibt, steht für „keine Anforderung“.
    if w.soll is not None and w.soll - w.hysterese / 2 > 0:
        return round(w.soll - w.hysterese / 2, 1), False
    if liefernd and w.extern is not None:
        return round(w.extern + w.hysterese / 2, 1), True
    return None, False


def trend(punkte: Iterable[tuple[datetime, float]]) -> float | None:
    """Änderung der Temperatur oben in K/h über die letzten 30 min, als Ausgleichsgerade."""
    liste = list(punkte)
    if not liste:
        return None
    ende = liste[-1][0]
    fenster = [(t, w) for t, w in liste if ende - t <= TREND_FENSTER]
    if len(fenster) < 3 or ende - fenster[0][0] < TREND_MIN_SPANNE:
        return None
    xs = [(t - fenster[0][0]).total_seconds() / 3600 for t, _ in fenster]
    ys = [w for _, w in fenster]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    nenner = sum((x - mx) ** 2 for x in xs)
    return round(sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / nenner, 1)


def fortschreiben(v: Verlauf, zeit: datetime, w: Werte, liefernd: bool) -> Verlauf:
    """Ein Takt: Temperatur merken und erkennen, ob die Schwelle über die Temperatur gesprungen ist."""
    if w.tpe is None:
        return v
    punkte = [(t, x) for t, x in v.punkte if zeit - t <= TREND_FENSTER] + [(zeit, w.tpe)]
    jetzt, _ = schwelle(w, liefernd)
    sprung = v.sprung
    if jetzt is None or w.tpe >= jetzt:
        sprung = False
    elif v.schwelle is not None and v.tpe is not None and v.tpe >= v.schwelle:
        sprung = jetzt > v.schwelle + SPRUNG_K
    return Verlauf(punkte, jetzt, w.tpe, sprung)


def befund(w: Werte, v: Verlauf, liefernd: bool, modulfunktion: int | None) -> form.Befund | None:
    """Abstand der Temperatur oben zur Schwelle in K; ohne Schwelle oder bei anderer Modulfunktion nichts."""
    if modulfunktion is not None and modulfunktion not in MIT_SCHWELLE:
        return None
    wert, bei_anforderung = schwelle(w, liefernd)
    if wert is None:
        return None
    if w.tpe is None:
        return form.fehlt("pufferlage", "tpe")
    abstand = round(w.tpe - wert, 1)
    steigung = trend(v.punkte)
    angaben: dict[str, Any] = {
        "schwelle": wert,
        "tpe": w.tpe,
        "trend": steigung,
        "bei_anforderung": bei_anforderung,
        "anforderung": w.anforderung,
        "fall": "sollsprung" if v.sprung else ("unter" if abstand < 0 else "ueber"),
        "minuten": _minuten(abstand, steigung),
    }
    return form.Befund("pufferlage", form.UNAUFFAELLIG, abstand, "K", form.BELASTBAR, angaben)


def _minuten(abstand: float, steigung: float | None) -> int | None:
    """Minuten bis zur Schwelle bei gleichem Trend, auf 5 min gerundet; nur bei fallender Temperatur."""
    if abstand <= 0 or steigung is None or steigung >= 0:
        return None
    minuten = abstand / -steigung * 60
    return int(round(minuten / 5) * 5) if minuten <= MINUTEN_MAX else None
