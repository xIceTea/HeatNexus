"""Wärmepumpe im Dauerbetrieb: Starts je Stunde, Volumenstrom unter Minimum, Laufzeit der E-Heizung.

Je Takt schreibt `fortschreiben` den Höchstwert des Tages fort; `befunde` zeigt die letzten 14 Tage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from typing import Any

from . import form

STARTS_FENSTER = timedelta(minutes=60)
# Unter diesem Anteil des Mindestvolumenstroms gilt der Volumenstrom als zu gering.
VOLUMENSTROM_ANTEIL = 0.8
VOLUMENSTROM_DAUER_MIN = 10.0
EHEIZUNG_FENSTER = timedelta(hours=24)
EHEIZUNG_DAUER_H = 12.0
# Vor der Fassung 1.20 meldete die Steuerung die Laufzeit der E-Heizung schon nach 6 h.
EHEIZUNG_DAUER_ALT_H = 6.0
EHEIZUNG_FASSUNG = (1, 20)
# Fehlen mehr Takte, beginnt eine Dauer neu, statt die Lücke mitzuzählen.
TAKT_LUECKE = timedelta(minutes=15)
# So alt darf ein Wert sein, damit er bis zum Takt gilt; ein älterer belegt nur bis zu seiner Lesung.
WERT_FRISCH = timedelta(minutes=5)
ANZEIGE_TAGE = 14
BELASTBAR_TAGE = 7


@dataclass(frozen=True)
class Messung:
    """Ein Takt; ohne Wert `None`. `eheizung` über 0 heißt, die E-Heizung läuft."""

    starts: float | None = None
    volumenstrom: float | None = None
    minimum: float | None = None
    leistung: float | None = None
    eheizung: float | None = None
    # Planmäßiger Abstand zwischen zwei Lesungen des Volumenstroms.
    abstand: timedelta = timedelta(0)
    # Die Zähler, aus denen `starts` summiert ist.
    zaehler: tuple[str, ...] = ()


def _zeit(text: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def _starts(lauf: dict[str, Any], zeit: datetime, zaehler: float, aus: tuple[str, ...]) -> float:
    """Starts in den letzten 60 Minuten aus dem Zählerstand; ein kleinerer Stand beginnt neu."""
    if lauf.get("aus", []) != list(aus):
        # Eine Summe aus anderen Zählern springt um ganze Zählerstände.
        lauf.update(aus=list(aus), proben=[])
    proben = [
        p
        for p in lauf.get("proben") or []
        if (t := _zeit(p[0])) is not None and zeit - t <= STARTS_FENSTER
    ]
    # Auch eine zurückgestellte Uhr beginnt neu: Sonst lägen bis zu zwei Stunden im Fenster.
    if proben and (zaehler < proben[-1][1] or _zeit(proben[-1][0]) > zeit):  # type: ignore[operator]
        proben = []
    proben.append([zeit.isoformat(), zaehler])
    lauf["proben"] = proben
    return zaehler - proben[0][1]


def _unter_minimum(lauf: dict[str, Any], zeit: datetime, m: Messung) -> float:
    """Minuten am Stück mit laufender Wärmepumpe und zu geringem Volumenstrom."""
    zuletzt, beginn = _zeit(lauf.get("zuletzt")), _zeit(lauf.get("beginn"))
    if zuletzt is None or zeit - zuletzt > TAKT_LUECKE:
        beginn = None
    unter = (m.leistung or 0) > 0 and (m.minimum or 0) > 0
    unter = unter and m.volumenstrom < m.minimum * VOLUMENSTROM_ANTEIL  # type: ignore[operator]
    # Ein selten gelesener Wert steht über mehrere Takte; belegt ist er nur bis zur letzten Lesung.
    belegt = zeit - m.abstand if m.abstand > WERT_FRISCH else zeit
    dauer = max(0.0, (belegt - beginn).total_seconds() / 60) if beginn else 0.0
    if unter and beginn is None:
        beginn = zeit
    lauf.update(zuletzt=zeit.isoformat(), beginn=beginn.isoformat() if unter and beginn else None)
    return dauer


def _eheizung(lauf: dict[str, Any], zeit: datetime, an: bool) -> float:
    """Stunden mit laufender E-Heizung in den letzten 24 h; ein Zustand gilt bis zum nächsten Takt."""
    zuletzt = _zeit(lauf.get("zuletzt"))
    stuecke = [list(s) for s in lauf.get("stuecke") or []]
    if lauf.get("an") and zuletzt is not None and zeit - zuletzt <= TAKT_LUECKE:
        if stuecke and stuecke[-1][1] == lauf["zuletzt"]:
            stuecke[-1][1] = zeit.isoformat()
        else:
            stuecke.append([lauf["zuletzt"], zeit.isoformat()])
    ab = zeit - EHEIZUNG_FENSTER
    stuecke = [s for s in stuecke if (e := _zeit(s[1])) is not None and e > ab]
    sekunden = sum((_zeit(e) - max(_zeit(a), ab)).total_seconds() for a, e in stuecke)  # type: ignore[operator]
    lauf.update(zuletzt=zeit.isoformat(), an=an, stuecke=stuecke)
    return sekunden / 3600


def _hoechstwert(eintrag: dict[str, Any], feld: str, wert: float) -> None:
    eintrag[feld] = round(max(eintrag.get(feld) or 0, wert), 2)


def fortschreiben(
    lauf: dict[str, Any], eintrag: dict[str, Any], zeit: datetime, m: Messung
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Einen Takt in Laufstand und den Tag von `zeit` schreiben; liefert neue Fassungen von beiden."""
    lauf = {k: dict(v) for k, v in lauf.items() if isinstance(v, dict)}
    eintrag = dict(eintrag)
    if m.starts is not None:
        starts = _starts(lauf.setdefault("starts", {}), zeit, m.starts, m.zaehler)
        _hoechstwert(eintrag, "starts_h", starts)
    if m.volumenstrom is not None and m.minimum is not None:
        dauer = _unter_minimum(lauf.setdefault("volumenstrom", {}), zeit, m)
        _hoechstwert(eintrag, "vs_min", dauer)
    else:
        lauf.pop("volumenstrom", None)
    if m.eheizung is not None:
        stunden = _eheizung(lauf.setdefault("eheizung", {}), zeit, m.eheizung > 0)
        _hoechstwert(eintrag, "eh_h", stunden)
    return lauf, eintrag


def eheizung_grenze(fassung: str | None) -> float:
    """Die Grenze der Steuerung nach `4/92` Softwareversion; ohne lesbare Fassung die aktuelle."""
    treffer = re.search(r"(\d+)\.(\d+)", fassung or "")
    if treffer and (int(treffer[1]), int(treffer[2])) < EHEIZUNG_FASSUNG:
        return EHEIZUNG_DAUER_ALT_H
    return EHEIZUNG_DAUER_H


def _teile(starts_max: float | None, eheizung_max: float) -> tuple[tuple[str, str, str, Any], ...]:
    """Art, Tagesfeld, Einheit und die Prüfung auf einen Hinweis; ohne Grenze nie einer."""
    return (
        ("wp_starts", "starts_h", "", lambda w: starts_max is not None and w > starts_max),
        ("wp_volumenstrom", "vs_min", "min", lambda w: w >= VOLUMENSTROM_DAUER_MIN),
        ("wp_eheizung", "eh_h", "h", lambda w: w > eheizung_max),
    )


def befunde(
    tage: dict[str, dict[str, Any]],
    heute: date,
    starts_max: float | None,
    eheizung_max: float = EHEIZUNG_DAUER_H,
) -> list[form.Befund]:
    """Je gemessenem Teil der Höchstwert der letzten 14 Tage; ohne Messung kein Befund."""
    ab = (heute - timedelta(days=ANZEIGE_TAGE - 1)).isoformat()
    ergebnis = []
    for art, feld, einheit, auffaellig in _teile(starts_max, eheizung_max):
        reihe = [
            [t, e[feld]]
            for t, e in sorted(tage.items())
            if t >= ab and isinstance(e.get(feld), int | float)
        ]
        if not reihe:
            continue
        wert = max(w for _, w in reihe)
        stufe = form.BELASTBAR if len(reihe) >= BELASTBAR_TAGE else form.VORLAEUFIG
        angaben = {"je_tag": reihe, "tage_auffaellig": sum(bool(auffaellig(w)) for _, w in reihe)}
        status = form.status_aus(stufe, bool(auffaellig(wert)))
        ergebnis.append(form.Befund(art, status, wert, einheit, stufe, angaben))
    return ergebnis
