"""Befunde zum Kessel aus Zählern und Leistung; verglichen nur mit dem Kessel selbst."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from itertools import pairwise
from statistics import mean, median
from typing import Any

from . import form, gradtage
from .kessellauf import merkmale

FENSTER = 28
SOCKEL_MIN_TAGE = 14
SOCKEL_AT = 18.0
LAUFZEIT_STUFEN = {"vorlaeufig": 7, "belastbar": 14}
ENERGIE_VORLAEUFIG = 7
ENERGIE_BELASTBAR = 30
WOCHE = 7
PUNKT_ABSTAND = 3
MIN_PUNKTE = 3
# Mehr Zuwachs an einem Tag ist kein Betrieb, sondern ein Sprung im Zähler.
MAX_JE_TAG = {"starts": 100.0, "bh": 24.0}
# Die Betriebsstunden sind ganzzahlig und kommen im langsamen Takt: So viel länger kann
# der Kessel an einem Tag gelaufen sein, als ihr Zuwachs sagt.
LAUF_RESERVE_H = 2.0
# Gradtage des Vergleichs: 20 °C minus Tagesmittel an jedem Heiztag, auch an milden Tagen.
RAUM = 20.0
# So viele Läufe zeigt die Laufliste.
LISTE_MAX = 30
# Ab so vielen gemessenen Läufen steht die Dauer von Zündung und Ausbrand als Median.
DAUER_MIN_LAEUFE = 3
# So weit dürfen erster und letzter Stand vom Rand der Woche entfernt sein; sonst zählt sie anderes.
BEZUG_TAGE = 2


def deltas(tage: list[dict[str, Any]], feld: str) -> list[float | None]:
    """Tageszuwachs eines Zählers; Rücksprung, unmöglicher Zuwachs und fehlende Tage davor sind Lücken."""
    werte: list[float | None] = []
    vorher = zuletzt = None
    for t in tage:
        jetzt, tag = t.get(feld), date.fromisoformat(t["datum"])
        folgt = zuletzt is not None and (tag - zuletzt).days == 1
        delta = None if jetzt is None or vorher is None or not folgt else jetzt - vorher
        werte.append(delta if delta is not None and 0 <= delta <= MAX_JE_TAG[feld] else None)
        if jetzt is not None:
            vorher, zuletzt = jetzt, tag
    return werte


def belegte_waerme(tage: dict[str, dict[str, Any]], nenn: float | None) -> dict[str, float]:
    """Wärme je Tag, soweit die Betriebsstunden `2/81` sie tragen; ohne Zählerstand zählt der Tag.

    Ein Rücksprung des Zählers oder Wärme ohne Brennerlauf nimmt den Tag heraus.
    """
    belegt: dict[str, float] = {}
    vorher = None
    for datum, t in sorted(tage.items()):
        kwh, bh = t.get("kwh"), t.get("bh")
        lauf = None if bh is None or vorher is None else bh - vorher
        if kwh is not None and kwh >= 0 and _getragen(kwh, lauf, nenn):
            belegt[datum] = kwh
        vorher = bh if bh is not None else vorher
    return belegt


def _getragen(kwh: float, lauf: float | None, nenn: float | None) -> bool:
    """Mehr als Nennleistung über die gezählten Stunden samt Reserve liefert kein Kessel.

    Ohne Nennleistung fehlt das Maß für die Reserve; dann braucht Wärme einen Stundenzuwachs.
    """
    if lauf is None:
        return True
    if lauf < 0:
        return False
    if not nenn:
        return lauf > 0 or kwh == 0
    return kwh <= (lauf + LAUF_RESERVE_H) * nenn


def laeufe_je_tag(laeufe: dict[str, list[list[Any]]]) -> list[list[Any]]:
    """Je Tag `[Datum, Läufe, Minuten, Anteil unter Mindestlaufzeit]`; ohne `20/28` ist der Anteil offen."""
    zeilen = []
    for datum, liste in sorted(laeufe.items()):
        zeilen.append([datum, len(liste), sum(lauf[1] for lauf in liste), _anteil_unter(liste)])
    return zeilen


def _anteil_unter(laeufe: list[list[Any]]) -> float | None:
    """Anteil unter `20/28` Minimale Laufzeit; ein Lauf mit bekannter Ursache seines Endes zählt nicht."""
    bekannt = [
        lauf for lauf in laeufe if len(lauf) > 2 and lauf[2] and not merkmale(lauf).get("ursache")
    ]
    unter = sum(lauf[1] < lauf[2] for lauf in bekannt)
    return round(unter / len(bekannt), 2) if bekannt else None


def laufliste(
    laeufe: dict[str, list[list[Any]]], hoechstens: int | None = LISTE_MAX
) -> list[list[Any]]:
    """Die letzten Läufe als `[Datum, Beginn, Minuten, Merkmale]`, neueste zuerst."""
    alle = [
        [datum, lauf[0], lauf[1], merkmale(lauf)]
        for datum, liste in sorted(laeufe.items())
        for lauf in liste
    ]
    return alle[::-1][:hoechstens]


def _anteil_kurz(zeilen: list[list[Any]], laeufe: dict[str, list[list[Any]]]) -> float | None:
    """Anteil der Läufe unter `20/28` Minimale Laufzeit über die Tage der Liste."""
    return _anteil_unter([lauf for z in zeilen for lauf in laeufe.get(z[0], [])])


def zuwachs(staende: dict[str, float], bis: date) -> int | None:
    """Zuwachs eines Zählers in den sieben Tagen bis `bis`; ein Rücksprung zählt als Lücke.

    Ohne Stand vom Beginn und vom Ende der Woche bleibt er offen.
    """
    anfang = bis - timedelta(days=WOCHE)
    tage = {d: w for d, w in staende.items() if d <= bis.isoformat()}
    bezug = max((d for d in tage if d <= anfang.isoformat()), default=None)
    if bezug is None or date.fromisoformat(bezug) < anfang - timedelta(days=BEZUG_TAGE):
        return None
    if date.fromisoformat(max(tage)) < bis - timedelta(days=BEZUG_TAGE):
        return None
    reihe = [w for d, w in sorted(tage.items()) if d >= bezug]
    return round(sum(max(b - a, 0) for a, b in pairwise(reihe)))


def zaehlerwochen(
    tage: dict[str, dict[str, float]], namen: tuple[tuple[str, str], ...], heute: date
) -> list[list[Any]]:
    """Je Zähler `[Name, Zuwachs der letzten 7 Tage, Zuwachs der 7 Tage davor]`."""
    zeilen = []
    for adresse, name in namen:
        staende = {d: werte[adresse] for d, werte in tage.items() if adresse in werte}
        jetzt = zuwachs(staende, heute)
        if jetzt is not None:
            zeilen.append([name, jetzt, zuwachs(staende, heute - timedelta(days=WOCHE))])
    return zeilen


def dauer_median(laeufe: dict[str, list[list[Any]]], feld: str) -> float | None:
    """Median der gemessenen Dauer von Zündung oder Ausbrand über die letzten Tage mit Lauf, in Minuten."""
    letzte = [lauf for _, liste in sorted(laeufe.items())[-FENSTER:] for lauf in liste]
    werte = [m[feld] for lauf in letzte if (m := merkmale(lauf)).get(feld) is not None]
    return round(median(werte), 1) if len(werte) >= DAUER_MIN_LAEUFE else None


def laufzeit(
    tage: list[dict[str, Any]],
    zaehler: tuple[float, float] | None,
    laeufe: dict[str, list[list[Any]]] | None = None,
    grenze_h: float | None = None,
    laeuft: list[Any] | None = None,
) -> form.Befund:
    """Laufzeit je Start und Starts je Tag über die letzten Heiztage; dazu der Gesamtstand.

    Tage mit Alarmcode zählen nicht: Notbetrieb und Störung kürzen die Läufe. `grenze_h` gibt die
    Baureihe vor; ohne sie bleibt es bei der Messung.
    """
    if not tage and zaehler is None:
        return form.fehlt("laufzeit", "kessel")
    paare = list(zip(tage, deltas(tage, "starts"), deltas(tage, "bh"), strict=True))
    fenster = [
        p for p in paare if p[0].get("heiztag") and not p[0].get("stoerung") and None not in p[1:]
    ][-FENSTER:]
    starts = sum(p[1] for p in fenster)
    stunden = sum(p[2] for p in fenster)
    angaben = {
        "starts": starts,
        "stunden": stunden,
        "starts_tag": round(starts / len(fenster), 2) if fenster else None,
        "zaehler": list(zaehler) if zaehler else None,
        "gesamt_h_je_start": round(zaehler[1] / zaehler[0], 2) if zaehler and zaehler[0] else None,
        "je_tag": [[t["datum"], b, bool(t.get("heiztag"))] for t, _, b in paare],
        "laeufe": laeufe_je_tag(laeufe or {})[-FENSTER:],
    }
    angaben["laufliste"] = laufliste(laeufe or {})
    angaben["laeuft"] = laeuft
    # Ohne belegte Grenze kennzeichnet die Oberfläche keinen Lauf als kurz.
    angaben["kurz_min"] = None if grenze_h is None else round(grenze_h * 60)
    angaben["zuendung_min"] = dauer_median(laeufe or {}, "zuendung")
    angaben["ausbrand_min"] = dauer_median(laeufe or {}, "ausbrand")
    angaben["anteil_kurz"] = _anteil_kurz(angaben["laeufe"], laeufe or {})
    if not starts:
        return form.Befund(
            "laufzeit", form.SAMMELT, angaben=angaben, grund=None if fenster else "heiztage"
        )
    stufe = form.stufe(len(fenster), **LAUFZEIT_STUFEN)
    wert = round(stunden / starts, 1)
    kurz = grenze_h is not None and stufe != form.SAMMELT and wert < grenze_h
    status = form.HINWEIS if kurz else form.UNAUFFAELLIG
    return form.Befund("laufzeit", status, wert, "h", stufe, angaben)


def kesseltemperatur(
    tage: list[dict[str, Any]],
    laeufe: dict[str, list[list[Any]]],
    mindest: float | None = None,
    heute: date | None = None,
    laeuft: list[Any] | None = None,
) -> form.Befund | None:
    """Höchste Kesseltemperatur in Modulation über die letzten Heiztage mit Messung.

    Ein Hinweis erscheint, wenn kein Lauf `mindest` erreicht; die Grenze gibt die Baureihe vor.
    Blieb ein Lauf der letzten sieben Tage zu lange nahe der Mindesttemperatur, kommt er sofort.
    """
    je_tag = []
    for tag in (t["datum"] for t in tage if t.get("heiztag")):
        werte = [w for x in laeufe.get(tag, []) if (w := merkmale(x).get("tk_max")) is not None]
        if werte:
            je_tag.append([tag, max(werte)])
    je_tag = je_tag[-FENSTER:]
    kalt = _zuletzt_kalt(laeufe, heute, laeuft)
    if not je_tag and kalt is None:
        return None
    wert = max((w for _, w in je_tag), default=kalt and kalt[3].get("tk_max"))
    stufe = form.stufe(len(je_tag), **LAUFZEIT_STUFEN)
    status = form.HINWEIS
    if kalt is None:
        status = form.status_aus(stufe, mindest is not None and wert < mindest)
    angaben = {"je_tag": je_tag, "kalt": kalt and [kalt[0], kalt[3]["kalt_min"]]}
    return form.Befund("kesseltemperatur", status, wert, "°C", stufe, angaben)


def _zuletzt_kalt(
    laeufe: dict[str, list[list[Any]]], heute: date | None, laeuft: list[Any] | None
) -> list[Any] | None:
    """Der jüngste Lauf der letzten sieben Tage, der zu lange nahe der Mindesttemperatur blieb."""
    if heute is None:
        return None
    ab = (heute - timedelta(days=WOCHE)).isoformat()
    letzte = [laeuft] if laeuft else []
    # Bei vielen kurzen Läufen reicht die Laufliste keine sieben Tage zurück.
    letzte += laufliste({tag: liste for tag, liste in laeufe.items() if tag > ab}, None)
    return next((lauf for lauf in letzte if lauf[3].get("kalt_min")), None)


def _wochenpunkte(tage: list[dict[str, Any]]) -> list[list[float]]:
    """Gleitende 7-Tage-Mittel von Außentemperatur und Wärme, jeden dritten Tag ein Punkt.

    Ein Fenster mit fehlenden Tagen fällt weg; es mischte sonst verschiedene Witterungen.
    """
    punkte = []
    for i in range(WOCHE - 1, len(tage), PUNKT_ABSTAND):
        woche = tage[i - WOCHE + 1 : i + 1]
        spanne = date.fromisoformat(woche[-1]["datum"]) - date.fromisoformat(woche[0]["datum"])
        if spanne.days != WOCHE - 1:
            continue
        at = round(mean(t["at"] for t in woche), 1)
        punkte.append([at, round(mean(t["kwh"] for t in woche), 1)])
    return punkte


def _gerade(punkte: list[list[float]], heizgrenze: float | None) -> float | None:
    """Mehr Wärme je Kelvin kälter, über die Wochenpunkte unter der Heizgrenze."""
    unten = [p for p in punkte if heizgrenze is None or p[0] < heizgrenze]
    if len(unten) < MIN_PUNKTE:
        return None
    mx, my = mean(p[0] for p in unten), mean(p[1] for p in unten)
    nenner = sum((p[0] - mx) ** 2 for p in unten)
    if not nenner:
        return None
    steigung = round(-sum((p[0] - mx) * (p[1] - my) for p in unten) / nenner, 1)
    # Weniger Wärme bei Kälte beschreibt kein Haus; die Daten taugen dann nicht für die Gerade.
    return steigung if steigung > 0 else None


def _ohne_waerme(tage: list[dict[str, Any]], nenn: float | None) -> form.Befund:
    """Ohne Tageswärme nennt der Grund genau das, was fehlt; der erste volle Tag kommt von selbst."""
    if not nenn:
        return form.fehlt("energie", "nennleistung")
    if tage and not any(t.get("stunden") for t in tage):
        return form.fehlt("energie", "energie")
    return form.Befund("energie", form.SAMMELT, grund="volltag")


def energie(
    tage: list[dict[str, Any]], grenze: float, heizgrenze: float | None, nenn: float | None = None
) -> form.Befund:
    """(Wärme − Sockel) je Gradtag nach VDI 3807 über die letzten 28 Tage mit Gradtag.

    Es zählen nur Tage, deren Wärme die Betriebsstunden tragen; ohne Wärme über dem Sockel kein Wert.
    """
    roh = [t for t in tage if t.get("kwh") is not None and t.get("at") is not None]
    if not roh:
        return _ohne_waerme(tage, nenn)
    belegt = belegte_waerme({t["datum"]: t for t in tage}, nenn)
    mit_kwh = [t for t in roh if t["datum"] in belegt]
    sommer = [t["kwh"] for t in mit_kwh if not t.get("heiztag") and t["at"] >= SOCKEL_AT]
    punkte = _wochenpunkte(mit_kwh)
    angaben: dict[str, Any] = {"punkte": punkte, "gerade": _gerade(punkte, heizgrenze)}
    angaben["sockel"] = None
    if len(sommer) < SOCKEL_MIN_TAGE:
        stand = form.fortschritt(len(sommer), SOCKEL_MIN_TAGE, "sommertage")
        return form.Befund("energie", form.SAMMELT, angaben=angaben, fortschritt=stand)
    sockel = mean(sommer)
    fenster = [t for t in mit_kwh if gradtage.gradtag(t["at"], grenze) > 0][-FENSTER:]
    gt = sum(gradtage.gradtag(t["at"], grenze) for t in fenster)
    heiztage = [t for t in mit_kwh if t.get("heiztag")]
    angaben |= {
        "sockel": round(sockel, 1),
        "gradtage": round(gt, 1),
        "heiztage": len(heiztage),
        "ohne_gradtag": sum(gradtage.gradtag(t["at"], grenze) == 0 for t in heiztage[-FENSTER:]),
    }
    if not gt:
        # Genug Heiztage, aber keiner unter der Rechengrenze: Das Tagesmittel außen ist zu hoch.
        if len(heiztage) >= ENERGIE_VORLAEUFIG:
            return replace(form.fehlt("energie", "aussen"), angaben=angaben)
        stand = form.fortschritt(len(heiztage), ENERGIE_VORLAEUFIG, "heiztage")
        return form.Befund("energie", form.SAMMELT, angaben=angaben, fortschritt=stand)
    wert = round((sum(t["kwh"] for t in fenster) - sockel * len(fenster)) / gt, 1)
    if wert <= 0:
        return form.Befund("energie", form.SAMMELT, angaben=angaben, grund="sockel")
    stufe = form.stufe(len(heiztage), ENERGIE_VORLAEUFIG, ENERGIE_BELASTBAR)
    return form.Befund("energie", form.UNAUFFAELLIG, wert, "kWh/Kd", stufe, angaben)
