"""Heizkosten je Erzeuger und Tag: Wärme und Kosten buchen, je Heute, Monat und Jahr zusammenfassen.

Gebucht wird nur neuer Verbrauch zum Preis seiner Zeit; ein späterer Preis ändert vergangene Tage nicht.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

# So lange bleibt ein Kesseltag offen; Tage ohne Zählerstand füllt die Rechnung nach.
OFFEN_TAGE = 14
# Mehr Zuwachs in einem Schritt ist kein Verbrauch, sondern ein Sprung im Zähler.
SPRUNG_KWH = 500.0
# Unter dieser Wärme wäre ein Preis je kWh Zufall.
MIN_WAERME_KWH = 1.0
# Ab diesem Anteil nennt die Karte beide Pelletpreise.
PREIS_ABWEICHUNG = 0.1

Tage = dict[str, dict[str, float]]


@dataclass(frozen=True)
class Messung:
    """Zählerstände einer Wärmepumpe in kWh; ohne eigenen Stromzähler rechnet `cop` den Strom."""

    waerme: Mapping[str, float | None]
    strom: float | None = None
    kuehlen: float | None = None
    cop: float | None = None
    # Tageszähler beginnen um Mitternacht bei 0; ein kleinerer Stand ist dann schon neuer Verbrauch.
    taeglich: bool = False

    @property
    def werte(self) -> dict[str, float]:
        """Die gemeldeten Stände; fehlende bleiben weg."""
        roh = {**self.waerme, "strom": self.strom, "kuehlen": self.kuehlen}
        return {n: float(w) for n, w in roh.items() if w is not None}


def _zuwachs(neu: float, alt: float, taeglich: bool) -> float:
    schritt = neu - alt if neu >= alt else (neu if taeglich else 0.0)
    return schritt if schritt <= SPRUNG_KWH else 0.0


def pumpe_buchen(
    tage: Tage, stand: Mapping[str, float], m: Messung, preis: float | None, heute: date
) -> tuple[Tage, dict[str, float]]:
    """Den Zuwachs seit dem letzten Stand auf heute buchen; `preis` in ct/kWh.

    Fehlt Preis oder Strom, bleibt der alte Stand stehen, und der Verbrauch zählt beim nächsten Mal.
    """
    if preis is None or not m.waerme.keys() & m.werte.keys():
        return tage, dict(stand)
    if "strom" not in m.werte and not m.cop:
        return tage, dict(stand)
    zuwachs = {
        n: _zuwachs(w, stand[n], m.taeglich and n in m.waerme)
        for n, w in m.werte.items()
        if n in stand
    }
    waerme = sum(zuwachs.get(n, 0.0) for n in m.waerme)
    # Ein neu gewählter Stromzähler hat noch keinen alten Stand; dieser eine Schritt wird gerechnet.
    strom = zuwachs.get("strom") if "strom" in zuwachs else (waerme / m.cop if m.cop else 0.0)
    eintrag = dict(tage.get(heute.isoformat()) or {})
    for name, wert in (
        ("kwh", waerme),
        ("ct", (strom or 0.0) * preis),
        ("kuehlen", zuwachs.get("kuehlen", 0.0)),
    ):
        eintrag[name] = round(eintrag.get(name, 0.0) + wert, 4)
    return {**tage, heute.isoformat(): eintrag}, {**stand, **m.werte}


def brennstoff_buchen(
    tage: Tage, verbrauch: Mapping[str, float], kwh_je: float, ct_je: float | None, heute: date
) -> Tage:
    """Neuen Verbrauch buchen; `menge` hält je Tag fest, was schon zählt. Preise je Lagereinheit.

    Verbrauch vor dem ersten Lauf gehört nicht in die Kosten.
    """
    if ct_je is None:
        return tage
    if not tage:
        tag = heute.isoformat()
        return {tag: {"kwh": 0.0, "ct": 0.0, "menge": verbrauch.get(tag, 0.0)}}
    ab = max(min(tage), (heute - timedelta(days=OFFEN_TAGE)).isoformat())
    neu = dict(tage)
    for tag, menge in verbrauch.items():
        eintrag = neu.get(tag) or {"kwh": 0.0, "ct": 0.0, "menge": 0.0}
        if tag < ab or (zuwachs := menge - eintrag["menge"]) <= 0:
            continue
        neu[tag] = {
            "kwh": round(eintrag["kwh"] + zuwachs * kwh_je, 4),
            "ct": round(eintrag["ct"] + zuwachs * ct_je, 4),
            "menge": menge,
        }
    return neu


def lieferpreis(lieferungen: Iterable[Mapping[str, Any]]) -> float | None:
    """€ je Lagereinheit der letzten Lieferung mit Preis; die Liste beginnt mit der neuesten."""
    return next(
        (e["preis"] / e["menge"] for e in lieferungen if e.get("preis") and e.get("menge")), None
    )


def preise_abweichend(steuerung: float | None, lieferung: float | None) -> dict[str, float] | None:
    """Beide Pelletpreise, wenn sie deutlich auseinanderliegen."""
    if not steuerung or not lieferung:
        return None
    if abs(lieferung - steuerung) < steuerung * PREIS_ABWEICHUNG:
        return None
    return {"steuerung": round(steuerung, 2), "lieferung": round(lieferung, 2)}


def _summe(tage: Tage, ab: str) -> dict[str, Any]:
    gewaehlt = [e for t, e in tage.items() if t >= ab]
    # Der Zähler trennt Heizen und Kühlen nicht; ein Preis je kWh Wärme gilt nur an Tagen ohne Kühlen.
    nur_heizen = [e for e in gewaehlt if not e.get("kuehlen")]
    waerme = sum(e["kwh"] for e in nur_heizen)
    return {
        "kwh": round(sum(e["kwh"] for e in gewaehlt), 1),
        "kosten": round(sum(e["ct"] for e in gewaehlt) / 100, 2),
        "je_kwh": round(sum(e["ct"] for e in nur_heizen) / waerme, 1)
        if waerme >= MIN_WAERME_KWH
        else None,
        "kuehlt": len(nur_heizen) < len(gewaehlt),
    }


def zeitraeume(
    erzeuger: Iterable[tuple[Mapping[str, Any], Tage]], heute: date
) -> dict[str, dict[str, Any]]:
    """Je Heute, Monat und Jahr die Summe und die Erzeuger; das Jahr ist das Kalenderjahr."""
    liste = list(erzeuger)
    beginn = {
        "heute": heute.isoformat(),
        "monat": heute.replace(day=1).isoformat(),
        "jahr": heute.replace(month=1, day=1).isoformat(),
    }
    ergebnis = {}
    for name, ab in beginn.items():
        teile = [{**angaben, **_summe(tage, ab)} for angaben, tage in liste]
        ersten = [min(tage) for _, tage in liste if tage]
        ergebnis[name] = {
            "kosten": round(sum(t["kosten"] for t in teile), 2),
            "erzeuger": teile,
            # Am ersten Tag fehlen die Stunden davor; auch dann nennt die Karte den Beginn.
            "seit": min(ersten) if ersten and min(ersten) >= ab else None,
        }
    return ergebnis
