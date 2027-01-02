"""Brennstoff im Lager: Verbrauch je Tag, Vorrat seit der Lieferung, Datum „reicht bis“."""

from __future__ import annotations

from collections.abc import Callable
import dataclasses
from datetime import date, datetime, timedelta
from itertools import pairwise
import math
from typing import Any

from ..geraete import BEFUND
from . import abgas, form, kessel, lagerprognose, lagersensor
from .lagersensor import KG_JE_RM
from .pflege import JAHR_MIN_TAGE, VORSCHAU_TAGE, datum_vorschau

EINHEIT = {"pellets": "t", "hackgut": "Srm", "scheitholz": "Rm"}
# Heizwert je Lagereinheit (LWF-Merkblatt 12): Pellets 4,8 kWh/kg, Hackgut Fichte W30 je
# Schüttraummeter, Scheitholz Buche W20 je Raummeter; daraus `KG_JE_RM`.
HEIZWERT = {"pellets": 4800.0, "hackgut": 745.0, "scheitholz": 1885.0}
# Jahresnutzungsgrad im Feld 70 bis 90 % (DBFZ KombiOpt 2018, BMVIT 28a/2011); 0,8 liegt in der Mitte.
WIRKUNGSGRAD = 0.8
KORREKTUR_MIN, KORREKTUR_MAX = 0.5, 2.0
# Gelernt wird erst ab so viel gerechnetem Verbrauch: 20 Schritte des Eingabefelds und 5 % des Vorrats.
LERNEN_AB_MENGE, LERNEN_AB_ANTEIL = 0.2, 0.05
KORREKTUREN = 3
# Was eine Buchung am Stand des Lagers ersetzt.
STANDFELDER = ("bestand", "seit", "seit_gezaehlt", "stand_fest")
MITTEL_TAGE = 14
BALD_TAGE = 7
# So lange bleibt ein Tag für den Energiezähler offen; Tage ohne Zählerstand füllt die Rechnung nach.
ENERGIE_OFFEN_TAGE = 14
# Mehr Zuwachs an einem Tag ist kein Verbrauch, sondern ein Sprung im Zähler.
MAX_JE_TAG = {"zaehler": 1.0, "anheizen": 20.0}
# Je Funktionstyp der Zähler der Steuerung und was er zählt (Verbrauch oder Anheizvorgänge).
ZAEHLER = {fct: b["brennstoff"]["zaehler"] for fct, b in BEFUND.items() if b.get("brennstoff")}
_ZAEHLWEISE = {fct: b["brennstoff"]["weise"] for fct, b in BEFUND.items() if b.get("brennstoff")}


def art_von(fct_type: int | None, brennstoff_code: float | None) -> str:
    """Pellets, Hackgut oder Scheitholz nach Baureihe; die PuroWIN meldet ihn in `38/127`."""
    return abgas.brennstoff(fct_type, brennstoff_code).split("_")[0]


def weise_von(fct_type: int | None, hat_zaehler: bool) -> str:
    """Woraus der Verbrauch kommt: Zähler der Steuerung, Anheizvorgänge oder erzeugte Wärme."""
    weise = _ZAEHLWEISE.get(fct_type)
    if weise == "anheizen":
        return weise
    return "zaehler" if weise == "zaehler" and hat_zaehler else "waerme"


def fuellmenge(nennleistung: float | None) -> float:
    """Füllraum in kg Buche laut Anleitung: LogWIN Premium bis 30 kW 50 kg, darüber 64 kg.

    Der LogWIN Klassik fasst 37 kg; die Steuerung unterscheidet beide nicht, der Wert ist einstellbar.
    """
    return 64.0 if (nennleistung or 0) >= 35 else 50.0


def korrektur(lager: dict[str, Any]) -> float:
    """Mittel der gelernten Korrekturen; ohne Lieferung mit Rest 1."""
    werte = lager.get("korrekturen") or []
    return sum(werte) / len(werte) if werte else 1.0


def mit_anpassung(lager: dict[str, Any], prozent: int) -> dict[str, Any]:
    """Der Verbrauch um `prozent` mehr oder weniger als gerechnet, statt der gelernten Korrekturen.

    Ohne `verbraucht` lernt kein „Min“ davor neu; sonst verdrängte ein Nachtrag die Anpassung.
    """
    neu = lager | {"korrekturen": [round(1 + prozent / 100, 2)] if prozent else []}
    if lieferungen := lager.get("lieferungen"):
        neu["lieferungen"] = [_ohne_lernen(e) for e in lieferungen]
    return neu


def _ohne_lernen(eintrag: dict[str, Any]) -> dict[str, Any]:
    if not (grundlage := eintrag.get("grundlage")):
        return eintrag
    return eintrag | {"grundlage": {k: v for k, v in grundlage.items() if k != "verbraucht"}}


def _anpassung(lager: dict[str, Any], verbrauch: dict[str, float], heute: date) -> dict[str, Any]:
    """Womit das Fenster den Vorrat zur neuen Anpassung rechnet; gezählte Säcke haben keine.

    Mit Messwert zählt nur der Verbrauch, der auf einen veralteten folgt.
    """
    gebucht, _ = _gebucht(lager)
    if lager.get("von_hand") or gebucht is None:
        return {}
    roh = bestand(lager, verbrauch, klemmen=False) or 0.0
    if (gemessen := _messstand(lager, heute)) is not None:
        gebucht = roh = gemessen[0]
        if lagersensor.veraltet(gemessen[1], heute):
            roh = _abzueglich(gebucht, verbrauch, gemessen[1][:10])
    return {
        "anpassung": {
            "prozent": round((korrektur(lager) - 1) * 100),
            "gebucht": gebucht,
            "verbraucht": round((gebucht - roh) / korrektur(lager), 4),
        }
    }


def _deltas(zaehler: dict[str, float], grenze: float) -> dict[str, float]:
    """Zuwachs je Tag; über Tage ohne Stand verteilt er sich gleich auf jeden dieser Tage."""
    staende = sorted((t, w) for t, w in zaehler.items() if w is not None)
    ergebnis: dict[str, float] = {}
    for (tag_a, a), (tag_b, b) in pairwise(staende):
        anfang = date.fromisoformat(tag_a)
        tage = (date.fromisoformat(tag_b) - anfang).days
        if tage < 1 or not 0 <= b - a <= grenze * tage:
            continue
        for i in range(1, tage + 1):
            ergebnis[(anfang + timedelta(days=i)).isoformat()] = (b - a) / tage
    return ergebnis


def tagesverbrauch(
    lager: dict[str, Any],
    tage_k: dict[str, dict[str, Any]],
    zaehler: dict[str, float],
    mit_korrektur: bool = True,
) -> dict[str, float]:
    """Verbrauch je Tag in der Lagereinheit, mit der gelernten Korrektur."""
    weise, art = lager.get("weise"), lager.get("art", "pellets")
    if weise == "zaehler":
        roh = _deltas(zaehler, MAX_JE_TAG["zaehler"])
    elif weise == "anheizen":
        je_fuellung = (lager.get("fuellmenge") or fuellmenge(None)) / KG_JE_RM
        roh = {t: n * je_fuellung for t, n in _deltas(zaehler, MAX_JE_TAG["anheizen"]).items()}
    else:
        nenner = (lager.get("wirkungsgrad") or WIRKUNGSGRAD) * (
            lager.get("heizwert") or HEIZWERT[art]
        )
        waerme = kessel.belegte_waerme(tage_k, lager.get("nennleistung"))
        roh = {t: kwh / nenner for t, kwh in waerme.items()}
    faktor = korrektur(lager) if mit_korrektur else 1.0
    return {t: round(v * faktor, 4) for t, v in roh.items()}


def energie_buchen(
    stand: dict[str, Any], lager: dict[str, Any], roh: dict[str, float], heute: date
) -> dict[str, Any]:
    """Den Energiezähler um neuen Verbrauch erhöhen; `gebucht` hält je Tag fest, was schon zählt.

    Ein neuer Heizwert und eine gelernte Korrektur gelten nur für neuen Verbrauch, damit der Zähler nie fällt.
    """
    faktor = lager.get("heizwert") or HEIZWERT[lager.get("art", "pellets")]
    aus_waerme = lager.get("weise") == "waerme"
    if aus_waerme:
        # Aus Wärme gerechnet kürzt sich der Heizwert heraus; gebucht wird deshalb gleich die Energie.
        roh, faktor = {t: v * faktor for t, v in roh.items()}, 1.0
    # Wechselt die Rechenweise, ihr Wirkungsgrad oder die Füllmenge, sind die gebuchten Mengen nicht vergleichbar.
    basis = {"waerme": "wirkungsgrad", "anheizen": "fuellmenge"}.get(lager.get("weise") or "")
    grundlage = [lager.get("weise"), lager.get(basis) if basis else None]
    ab = stand.get("ab")
    if ab is None:
        # Verbrauch vor dem ersten Lauf gehört nicht in den Zähler.
        tag = heute.isoformat()
        return {
            "kwh": 0.0,
            "ab": tag,
            "gebucht": {tag: roh.get(tag, 0.0)},
            "grundlage": grundlage,
        }
    gebucht = dict(stand.get("gebucht") or {})
    # Frühere Stände führen keine Füllmenge; das allein ist kein Wechsel.
    if stand.get("grundlage", grundlage) not in (grundlage, [lager.get("weise"), None]):
        gebucht = {t: m for t, m in roh.items() if t >= ab}
    neu = 0.0
    for tag, menge in roh.items():
        if tag >= ab and (zuwachs := menge - gebucht.get(tag, 0.0)) > 0:
            neu += zuwachs
            gebucht[tag] = menge
    ab = max(ab, (heute - timedelta(days=ENERGIE_OFFEN_TAGE)).isoformat())
    return {
        "kwh": round(stand.get("kwh", 0.0) + neu * faktor * korrektur(lager), 3),
        "ab": ab,
        "gebucht": {t: m for t, m in gebucht.items() if t >= ab},
        "grundlage": grundlage,
    }


def _gebucht(lager: dict[str, Any]) -> tuple[float | None, str]:
    """Der gebuchte Stand und sein Tag; nach „Max“ gilt das volle Lager, bis eine Buchung es ablöst."""
    stand = lager.get("max") or lager
    return stand.get("bestand"), stand.get("seit") or ""


def gueltig(lager: dict[str, Any]) -> dict[str, Any]:
    """Das Lager ohne ein „Max“, das nicht mehr gilt.

    Eine Fassung ohne „Max“ bucht daran vorbei. Hat die Rechnung das Lager gefüllt und nicht der Sensor,
    gilt „voll“ nur, solange die Menge reicht.
    """
    if not (voll := lager.get("max")):
        return lager
    nummer = lager.get("lieferung_zaehler") or 0
    vorbei = voll.get("zaehler", nummer) != nummer
    if vorbei or (voll.get("gerechnet") and (lager.get("bestand") or 0.0) <= voll["bestand"]):
        return {k: v for k, v in lager.items() if k != "max"}
    return lager


def _seit_buchung(lager: dict[str, Any], verbrauch: dict[str, float], faktor: float) -> float:
    """Verbrauch seit dem gebuchten Stand; `seit_gezaehlt` ist, was der Stand an seinem Tag schon enthält."""
    stand = lager.get("max") or lager
    seit = stand.get("seit") or ""
    summe = sum(v for t, v in verbrauch.items() if t > seit)
    if (gezaehlt := stand.get("seit_gezaehlt")) is not None:
        summe += max(verbrauch.get(seit, 0.0) - gezaehlt * faktor, 0.0)
    return summe


def bestand(
    lager: dict[str, Any], verbrauch: dict[str, float], klemmen: bool = True
) -> float | None:
    """Vorrat heute: Stand der letzten Lieferung minus Verbrauch seither, nicht unter null.

    Ohne `klemmen` bleibt ein Überhang negativ; die Lieferliste rechnet damit spätere Änderungen nach.
    """
    gebucht, _ = _gebucht(lager)
    if gebucht is None:
        return None
    wert = round(gebucht - _seit_buchung(lager, verbrauch, korrektur(lager)), 3)
    return max(wert, 0.0) if klemmen else wert


def vorrat(lager: dict[str, Any], verbrauch: dict[str, float], heute: date) -> float | None:
    """Der angezeigte Vorrat: der Messwert, ohne messenden Sensor die Rechnung.

    Ein veralteter Messwert ist der Ausgangspunkt, von dem die Rechnung weiterläuft.
    """
    if (gemessen := _messstand(lager, heute)) is None:
        return bestand(lager, verbrauch)
    wert, zeit = gemessen
    if not lagersensor.veraltet(zeit, heute):
        return wert
    return max(_abzueglich(wert, verbrauch, zeit[:10]), 0.0)


def _messstand(lager: dict[str, Any], heute: date) -> tuple[float, str] | None:
    """Der Messwert, von dem der Vorrat ausgeht; ist er veraltet, gilt ein jüngeres „Max“."""
    gemessen = lagersensor.messwert(lager.get("gemessen"))
    if gemessen and lagersensor.veraltet(gemessen[1], heute) and _max_juenger(lager, gemessen[1]):
        return None
    return gemessen


def _max_juenger(lager: dict[str, Any], zeit: str) -> bool:
    return bool(voll := lager.get("max")) and voll["seit"] >= zeit[:10]


def _messwert_vor(lager: dict[str, Any], tag: str) -> tuple[float, str] | None:
    """Der Messwert vor einer Lieferung, außer „Max“ schaltete seitdem."""
    gemessen = lagersensor.messwert_vor(lager, tag)
    return None if gemessen and _max_juenger(lager, gemessen[1]) else gemessen


def _schon_gemessen(lager: dict[str, Any], menge: float, tag: str) -> tuple[float, str] | None:
    """Der Messwert vor dem Liefertag, wenn er die Lieferung schon enthält, weil der Wagen früher kam."""
    gestiegen = menge > 0 and 2 * lagersensor.anstieg(lager, tag) >= menge
    return _messwert_vor(lager, tag) if gestiegen else None


def _abzueglich(stand: float, verbrauch: dict[str, float], seit: str) -> float:
    return round(stand - sum(v for t, v in verbrauch.items() if t > seit), 3)


def _gelernt(lager: dict[str, Any], rest: float | None, roh: dict[str, float]) -> float | None:
    """Tatsächlicher durch gerechneten Verbrauch seit der letzten Buchung."""
    gebucht, _ = _gebucht(lager)
    # Gezählte Säcke sind der Verbrauch selbst; eine Korrektur machte aus einem Sack mehr oder weniger.
    if lager.get("von_hand") or rest is None or gebucht is None:
        return None
    return _verhaeltnis(gebucht, rest, _seit_buchung(lager, roh, 1.0))


def _verhaeltnis(gebucht: float, rest: float, berechnet: float) -> float | None:
    # Nach wenigen Tagen ist das Verhältnis aus gezähltem und gerechnetem Verbrauch nur Rundung.
    if berechnet < max(LERNEN_AB_MENGE, LERNEN_AB_ANTEIL * gebucht):
        return None
    verhaeltnis = round((gebucht - rest) / berechnet, 3)
    # Außerhalb der Grenzen war der alte Vorrat falsch eingetragen, nicht der Verbrauch falsch gerechnet.
    return verhaeltnis if KORREKTUR_MIN <= verhaeltnis <= KORREKTUR_MAX else None


def _vor_eintragung(
    lager: dict[str, Any],
    menge: float,
    tag: str,
    verbrauch: dict[str, float],
    aktuell: float | None,
) -> tuple[dict[str, Any], float | None, bool, str | None]:
    """Lager und Vorrat vor einer Eintragung, ob ein Sensor diesen Vorrat bestimmt und der Tag seiner Messung."""
    voll = lager.get("max")
    if voll and menge > 0 and tag <= voll["seit"]:
        # „Max“ hat diese Lieferung schon gesehen; gebucht wird sie auf den Stand davor.
        ohne = {k: v for k, v in lager.items() if k != "max"}
        return ohne, bestand(ohne, verbrauch, klemmen=False), False, None
    if (gemessen := _messwert_vor(lager, tag)) is not None:
        am = gemessen[1][:10]
        return lager, _abzueglich(gemessen[0], verbrauch, am), True, am
    return lager, aktuell, bool(voll or lager.get("stand_fest")), None


def _angezeigt(lager: dict[str, Any], roh: dict[str, float], heute: date) -> dict[str, float]:
    """Der Verbrauch, wie ihn der Befund abzieht; aus Wärme gerechnet fehlt darin der laufende Tag."""
    faktor, ohne_heute = korrektur(lager), lager.get("weise") == "waerme"
    return {t: v * faktor for t, v in roh.items() if not ohne_heute or t < heute.isoformat()}


def _heute_enthalten(
    grund: dict[str, Any], gemessen_am: str | None, roh: dict[str, float], tag: str
) -> float:
    """Was der neue Stand vom Verbrauch heute schon enthält; `bestand` zieht nur den Rest des Tages ab.

    `gemessen_am` ist der Tag, an dem der Stand gezählt oder gemessen wurde, sonst `None`.
    """
    if gemessen_am == tag or grund.get("weise") != "waerme":
        return roh.get(tag, 0.0)
    # Aus Wärme gerechnet fehlt dem Stand der laufende Tag noch, außer eine Buchung von heute zählte ihn.
    stand = grund.get("max") or grund
    gezaehlt = gemessen_am is None and stand.get("seit") == tag
    return stand.get("seit_gezaehlt", 0.0) if gezaehlt else 0.0


def _spaeteres_min(lieferungen: list[dict[str, Any]], tag: str) -> int | None:
    """Der Platz des ersten „Min“ nach einem Tag; sein Bestand gilt auch für eine vergessene Lieferung."""
    spaeter = (
        nr for nr, e in enumerate(lieferungen) if e.get("gemessen") == "min" and e["tag"] > tag
    )
    return next(spaeter, None)


def _nachtragen(lager: dict[str, Any], eintrag: dict[str, Any], minimum: int) -> dict[str, Any]:
    """Eine vergessene Lieferung vor „Min“: Der Vorrat bleibt, das Gelernte rechnet mit ihr neu."""
    lieferungen = list(lager["lieferungen"])
    lieferungen[minimum] = {k: v for k, v in lieferungen[minimum].items() if k != "lieferung_fehlt"}
    platz = next(nr for nr, e in enumerate(lieferungen) if e["tag"] > eintrag["tag"])
    lieferungen.insert(platz, eintrag)
    _weiterreichen(lieferungen, platz + 1, eintrag["menge"], eintrag["tag"])
    neu = lager | {"lieferung_zaehler": eintrag["id"], "lieferungen": lieferungen}
    neu["korrekturen"] = _nachgelernt(lager, lieferungen)
    return _max_mitzaehlen(neu)


def geliefert(
    lager: dict[str, Any],
    menge: float,
    rest: float | None,
    heute: date,
    roh: dict[str, float],
    aktuell: float | None = None,
    preis: float | None = None,
    notiz: str | None = None,
    tag: date | None = None,
    saecke: int | None = None,
    sensor: dict[str, Any] | None = None,
    lernen: bool = True,
) -> dict[str, Any]:
    """Eine Lieferung; mit `rest` lernt die Rechnung aus dem tatsächlichen Verbrauch.

    `tag` ist der Liefertag für Liste und Kostenjahr; gebucht wird der Vorrat beim Eintragen.
    `roh` reicht bis heute, `sensor` sind die Angaben von „Min“ zu seinem Eintrag.
    """
    liefertag = (tag or heute).isoformat()
    lieferungen = list(lager.get("lieferungen") or [])
    # Eine feste Kennung je Lieferung; der Zähler vergibt keine Nummer zweimal.
    kennung = int(lager.get("lieferung_zaehler") or 0) + 1
    # In den Eintrag kommt nur, was angegeben ist, dazu die gelernte Korrektur für das Löschen.
    zusatz = {"preis": preis, "notiz": notiz or None, "saecke": saecke, **(sensor or {})}
    eintrag = {"tag": liefertag, "menge": menge, "rest": rest, "id": kennung}
    eintrag |= {feld: wert for feld, wert in zusatz.items() if wert is not None}
    if menge > 0 and (minimum := _spaeteres_min(lieferungen, liefertag)) is not None:
        return _nachtragen(lager, eintrag, minimum)
    verbrauch = _angezeigt(lager, roh, heute)
    grund, davor, davor_fest, gemessen_am = _vor_eintragung(
        lager, menge, liefertag, verbrauch, aktuell
    )
    # Mehr als „voll“ passt nicht hinein; ohne „Max“ begrenzt es nur einen gemessenen Stand.
    voll = grund["max"]["bestand"] if "max" in grund else None
    if voll is None and gemessen_am and rest is None:
        voll = lager.get("voll")
    korrekturen = list(lager.get("korrekturen") or [])
    if lernen and (gelernt := _gelernt(grund, rest, roh)) is not None:
        eintrag["korrektur"] = gelernt
        korrekturen = [*korrekturen, gelernt][-KORREKTUREN:]
    if rest is None and davor is not None:
        eintrag |= {"davor": round(davor, 3)} | ({"davor_fest": True} if davor_fest else {})
        # Löschen stellt ein abgelöstes „Max“ wieder her.
        eintrag |= {"max": grund["max"]} if menge > 0 and "max" in grund else {}
    # Ein gerechneter Vorrat unter null heißt leer; der Überhang zählt nicht gegen die neue Menge.
    stand = (rest if rest is not None else max(davor or 0.0, 0.0)) + menge
    gemessen_am = heute.isoformat() if rest is not None else gemessen_am
    neu = lagersensor.nach_buchung(lager, liefertag)
    gemessen = lagersensor.messwert(neu.get("gemessen"))
    if gemessen is None and rest is None:
        gemessen = _schon_gemessen(lager, menge, liefertag)
    if gemessen is not None:
        # Der Sensor hat die Lieferung schon gesehen.
        gemessen_am = gemessen[1][:10]
        stand = max(_abzueglich(gemessen[0], verbrauch, gemessen_am), 0.0)
        eintrag["stand_gemessen"] = True
    neu = {k: v for k, v in neu.items() if k != "stand_fest"} | {
        "lieferung_zaehler": kennung,
        "bestand": round(stand, 3),
        "seit": heute.isoformat(),
        "seit_gezaehlt": _heute_enthalten(grund, gemessen_am, roh, heute.isoformat()),
        "korrekturen": korrekturen,
        "lieferungen": [*lieferungen, eintrag],
    }
    gerechnet = "max" not in grund and (lager.get("max") or {}).get("gerechnet")
    if gerechnet and rest is None and gemessen is None and (davor or 0.0) >= 0:
        # Ein Nachtrag vor „voll“ bleibt beim Stichtag von „voll“, sonst gälte es nach dem Löschen nicht mehr.
        neu |= {k: lager[k] for k in ("seit", "seit_gezaehlt") if k in lager}
        neu["bestand"] = _vorrat_um(lager, menge)
    if voll is not None:
        neu = _auf_voll_begrenzt(neu, menge, voll, roh.get(heute.isoformat(), 0.0))
    return _max_mitzaehlen(neu)


def _max_mitzaehlen(lager: dict[str, Any]) -> dict[str, Any]:
    """„Max“ merkt sich die letzte Buchung, die es kennt; an ihr fällt eine vorbeigebuchte auf."""
    if not (voll := lager.get("max")):
        return lager
    return lager | {"max": voll | {"zaehler": lager.get("lieferung_zaehler") or 0}}


def _auf_voll_begrenzt(
    lager: dict[str, Any], menge: float, voll: float, heute_gezaehlt: float
) -> dict[str, Any]:
    """Eine Buchung löst „Max“ ab; mehr als `voll` passt mit einer Lieferung nicht hinein."""
    neu = {k: v for k, v in lager.items() if k != "max"}
    if menge > 0 and neu["bestand"] > voll:
        # Voll ist das Lager jetzt; was der Kessel heute schon verbraucht hat, fehlt ihm nicht mehr.
        stand = {"bestand": voll, "seit": neu["seit"], "seit_gezaehlt": heute_gezaehlt}
        neu["max"] = stand | {"gerechnet": True}
    return neu


def schalter_werten(
    lager: dict[str, Any],
    art: str,
    erreicht: bool | None,
    quelle: str,
    seit: datetime,
    jetzt: datetime,
    stand: float,
    roh: Callable[[], dict[str, float]],
) -> dict[str, Any]:
    """Den Zustand von „min“ oder „max“ merken; ein Wechsel auf „erreicht“ setzt den Bestand auf `stand`.

    `roh` gibt den gerechneten Verbrauch; ihn braucht nur eine Buchung.
    """
    schalter = lager.get("schalter") or {}
    merker, wechsel = lagersensor.bewerten(schalter.get(art), erreicht, quelle, seit, jetzt)
    neu = lager | {"schalter": schalter | {art: merker}}
    if wechsel is None or not wechsel.erreicht:
        return neu
    if art == "max":
        if wechsel.erneut and wechsel.davor < lagersensor.TAG:
            # Rutschende Pellets geben den Schalter kurz frei; voll war das Lager beim ersten Mal.
            return neu
        tag = jetzt.date().isoformat()
        voll = {"bestand": stand, "seit": tag, "seit_gezaehlt": roh().get(tag, 0.0)}
        return _max_mitzaehlen(neu | {"max": voll})
    return _min_buchen(neu, wechsel, stand, jetzt.date(), roh)


def _min_buchen(
    lager: dict[str, Any],
    wechsel: lagersensor.Wechsel,
    stand: float,
    heute: date,
    roh: Callable[[], dict[str, float]],
) -> dict[str, Any]:
    """„Min“ bucht wie ein gezählter Bestand, einmal je Lieferung.

    War es ohne Lieferung einen Tag lang nicht erreicht, fehlt eine: Der Bestand gilt, gelernt wird nichts.
    """
    fehlt = lagersensor.gesperrt(lager, LERNEN_AB_MENGE)
    letzte = (lager.get("lieferungen") or [{}])[-1]
    if fehlt and wechsel.davor < lagersensor.TAG:
        return lager
    if (letzte.get("menge") or 0) > 0 and letzte["tag"] >= _vortag(heute.isoformat()):
        # Die Lieferung steht schon da, auch seit gestern, der Wagen kommt noch; gebucht ginge sie verloren.
        return lager
    voll, voll_seit = _voll(lager)
    verbrauch = roh()
    sensor = {
        "gemessen": "min",
        "voll": voll,
        "voll_seit": voll_seit,
        "lieferung_fehlt": fehlt or None,
        "grundlage": _grundlage(lager, verbrauch, wechsel.zeit_bekannt),
    }
    lernen = wechsel.zeit_bekannt and not fehlt
    return geliefert(lager, 0.0, stand, heute, verbrauch, sensor=sensor, lernen=lernen)


def _grundlage(lager: dict[str, Any], roh: dict[str, float], lernt: bool) -> dict[str, Any] | None:
    """Der gebuchte Stand vor „Min“, den Löschen zurückholt, und der Verbrauch seitdem.

    `verbraucht` ist der gerechnete Verbrauch ohne Korrektur, aus dem „Min“ lernt; `abgezogen` der mit ihr.
    """
    gebucht, _ = _gebucht(lager)
    if gebucht is None:
        return None
    faktor = korrektur(lager)
    abgezogen = _seit_buchung(lager, {t: v * faktor for t, v in roh.items()}, faktor)
    grundlage = {k: lager[k] for k in (*STANDFELDER, "max", "lieferung_zaehler") if k in lager}
    grundlage["abgezogen"] = round(abgezogen, 4)
    return grundlage | ({"verbraucht": round(_seit_buchung(lager, roh, 1.0), 4)} if lernt else {})


def _neu_lernen(eintrag: dict[str, Any], aenderung: float, tag: str) -> dict[str, Any]:
    """Ein „Min“, vor dem eine Lieferung vom `tag` jetzt anders zählt, mit seiner neuen Korrektur."""
    if (grundlage := eintrag.get("grundlage")) is None:
        return eintrag
    voll = grundlage.get("max")
    if voll and tag > voll["seit"]:
        dazu = round((grundlage.get("nach_max") or 0.0) + aenderung, 3)
        grundlage = grundlage | {"nach_max": dazu}
    else:
        grundlage = gueltig(grundlage | {"bestand": _vorrat_um(grundlage, aenderung)})
    if "verbraucht" not in grundlage:
        return eintrag | {"grundlage": grundlage}
    neu = {k: v for k, v in eintrag.items() if k != "korrektur"} | {"grundlage": grundlage}
    gelernt = _verhaeltnis(_stand_davor(grundlage), eintrag["rest"], grundlage["verbraucht"])
    if gelernt is not None and not eintrag.get("lieferung_fehlt"):
        neu["korrektur"] = gelernt
    return neu


def _stand_davor(grundlage: dict[str, Any]) -> float:
    """Der gebuchte Stand, von dem „Min“ ausging, samt nachgetragener Lieferungen nach „Max“."""
    return (_gebucht(grundlage)[0] or 0.0) + (grundlage.get("nach_max") or 0.0)


def _korrekturen_aus(lieferungen: list[dict[str, Any]]) -> list[float]:
    return [e["korrektur"] for e in lieferungen if e.get("korrektur") is not None]


def _nachgelernt(lager: dict[str, Any], lieferungen: list[dict[str, Any]]) -> list[float]:
    """Die Korrekturen des Lagers mit dem, was „Min“ neu gelernt hat; der Platz zählt vom Ende.

    Stehen alle in den Einträgen, kommen sie von dort: Eine verdrängte rückt dann nach.
    """
    werte = list(lager.get("korrekturen") or [])
    gemerkt = _korrekturen_aus(lager["lieferungen"])
    if werte == gemerkt[-KORREKTUREN:]:
        return _korrekturen_aus(lieferungen)[-KORREKTUREN:]
    lernend = [e for e in lager["lieferungen"] if "verbraucht" in (e.get("grundlage") or {})]
    bisher = {e.get("id"): e.get("korrektur") for e in lernend}
    spaeter = 0
    for eintrag in reversed(lieferungen):
        neu, kennung = eintrag.get("korrektur"), eintrag.get("id")
        if kennung in bisher and neu != bisher[kennung]:
            platz = len(werte) - spaeter
            if bisher[kennung] is not None and platz > 0:
                platz -= 1
                del werte[platz]
            if neu is not None and platz >= 0:
                werte.insert(platz, neu)
        spaeter += neu is not None
    return werte[-KORREKTUREN:]


def _voll(lager: dict[str, Any]) -> tuple[float | None, str | None]:
    """Wogegen der Balken misst: der volle Bestand, sonst der gebuchte Stand, nach „Min“ der davor."""
    if lager.get("voll"):
        return lager["voll"], None
    letzte = (lager.get("lieferungen") or [{}])[-1]
    if not lager.get("max") and letzte.get("gemessen") == "min":
        # Ohne Stand davor misst der Balken nichts: Der Rest bei „Min“ ist kein volles Lager.
        return letzte.get("voll"), letzte.get("voll_seit")
    gebucht, seit = _gebucht(lager)
    return gebucht, seit or None


def _stand_vor(zaehler: dict[str, float], tag: str) -> float | None:
    """Der letzte bekannte Stand vor einem Tag."""
    frueher = [t for t, w in zaehler.items() if t < tag and w is not None]
    return zaehler[max(frueher)] if frueher else None


def sack_buchen(zaehler: dict[str, float], heute: date, menge: float) -> dict[str, float]:
    """Die Stände, die ein Sack ändert; ohne Stand heute gilt der letzte bekannte als Vortag."""
    tag = heute.isoformat()
    basis = _stand_vor(zaehler, tag) or 0.0
    # Auch nach dem Fortschreiben: Ohne Vortag verteilte sich der Sack auf die Lücke davor.
    neu = {tag: round(zaehler.get(tag, basis) + menge, 6)}
    if (vortag := (heute - timedelta(days=1)).isoformat()) not in zaehler:
        neu[vortag] = basis
    return neu


def sack_zuruecknehmen(
    zaehler: dict[str, float], heute: date, menge: float
) -> dict[str, float] | None:
    """Ein Sack vom heutigen Stand zurück, höchstens bis zum letzten Stand davor; sonst `None`."""
    tag = heute.isoformat()
    if zaehler.get(tag) is None:
        return None
    neu = round(zaehler[tag] - menge, 6)
    return None if neu < (_stand_vor(zaehler, tag) or 0.0) - 1e-9 else {tag: neu}


def stand_fortschreiben(zaehler: dict[str, float], heute: date) -> dict[str, float]:
    """Der letzte Stand gilt auch heute; ein Tag ohne Sack zählt so 0."""
    tag = heute.isoformat()
    if tag in zaehler or (stand := _stand_vor(zaehler, tag)) is None:
        return {}
    return {tag: stand}


def platz_der_lieferung(lager: dict[str, Any], kennung: int, auch_min: bool = False) -> int | None:
    """Der Platz einer Lieferung im Archiv, mit `auch_min` auch der von „Min“.

    Ein eingetragener Bestand ist keine Lieferung.
    """
    for nr, eintrag in enumerate(lager.get("lieferungen") or []):
        ist_min = auch_min and eintrag.get("gemessen") == "min"
        if eintrag.get("id") == kennung and ((eintrag.get("menge") or 0) > 0 or ist_min):
            return nr
    return None


def zuletzt_eingetragen(lager: dict[str, Any]) -> int | None:
    """Die zuletzt eingetragene Befüllung; nur sie gab der Steuerung das Warnlevel Lagerraum.

    Nach „Min“ keine mehr: Sein Bestand gilt, was auch immer sich davor ändert.
    """
    for eintrag in reversed(lager.get("lieferungen") or []):
        if (eintrag.get("menge") or 0) > 0:
            return eintrag.get("id")
        if eintrag.get("gemessen") == "min":
            return None
    return None


def lieferung_bearbeiten(
    lager: dict[str, Any], nr: int, neu: dict[str, Any] | None
) -> dict[str, Any]:
    """Eine Lieferung ändern (`neu`) oder löschen (`None`).

    Eine geänderte Menge wirkt auf den Vorrat, bis eine spätere Eintragung einen gezählten Rest trägt.
    """
    lieferungen = list(lager.get("lieferungen") or [])
    if not 0 <= nr < len(lieferungen):
        return dict(lager)
    if neu is None and lieferungen[nr].get("gemessen") == "min":
        ergebnis = _ohne_min(lager, lieferungen, nr)
    elif neu is None:
        ergebnis = _ohne_lieferung(lager, lieferungen, nr)
    else:
        ergebnis = _lieferung_geaendert(lager, lieferungen, nr, neu)
    return gueltig(ergebnis)


def _grenzen(lager: dict[str, Any]) -> list[str]:
    """Je Sensoreintrag der letzte Liefertag, der noch davor zählt.

    „Max“ und ein Messwert können die Lieferung ihres Tages schon gesehen haben, „Min“ nicht.
    """
    lieferungen = lager.get("lieferungen") or []
    grenzen = {_vortag(e["tag"]) for e in lieferungen if e.get("gemessen") == "min"}
    # Ein „Max“ bleibt in dem Eintrag stehen, der es abgelöst hat, und in dem „Min“, das ab ihm lernte.
    traeger = [lager, *lieferungen, *(e.get("grundlage") or {} for e in lieferungen)]
    volle = (t["max"] for t in traeger if t.get("max"))
    grenzen |= {voll["seit"] for voll in volle if not voll.get("gerechnet")}
    for zeit, _ in lager.get("gemessen") or []:
        grenzen |= {zeit[:10], _vortag(zeit[:10])}
    return sorted(grenzen)


def _vortag(tag: str) -> str:
    return (date.fromisoformat(tag) - timedelta(days=1)).isoformat()


def ueber_sensor(lager: dict[str, Any], alt: str, neu: str) -> bool:
    """Ob ein neuer Liefertag die Lieferung über einen Sensoreintrag schiebt; dann zählt sie anders."""
    return any((alt <= grenze) != (neu <= grenze) for grenze in _grenzen(lager))


def _haelt_fest(eintrag: dict[str, Any]) -> bool:
    """Ob ein Rest oder ein Sensor den Stand an diesem Eintrag bestimmt, was auch davor war."""
    return eintrag.get("rest") is not None or any(
        eintrag.get(feld) for feld in ("davor_fest", "stand_gemessen")
    )


def _weiterreichen(
    lieferungen: list[dict[str, Any]],
    ab: int,
    aenderung: float,
    tag: str,
    hoechstens: float = math.inf,
) -> float | None:
    """Reicht eine Änderung vom `tag` durch die späteren Lieferungen; ein leeres Lager fängt Überhang ab.

    Über `hoechstens` füllt keine Lieferung das Lager; bei der letzten begrenzt es der Aufrufer.
    `None` heißt: Ein späterer Rest oder ein Sensor hält den Vorrat fest; „Min“ lernt dann neu.
    """
    for stelle in range(ab, len(lieferungen)):
        eintrag = lieferungen[stelle]
        if _haelt_fest(eintrag):
            lieferungen[stelle] = _neu_lernen(eintrag, aenderung, tag)
            return None
        if (davor := eintrag.get("davor")) is not None:
            lieferungen[stelle] = eintrag | {"davor": round(davor + aenderung, 3)}
            aenderung = max(davor + aenderung, 0.0) - max(davor, 0.0)
            if stelle < len(lieferungen) - 1:
                platz = hoechstens - max(davor, 0.0) - (eintrag.get("menge") or 0.0)
                aenderung = min(aenderung, platz)
    return aenderung


def _vorrat_um(lager: dict[str, Any], zuwachs: float) -> float:
    return max(round((lager.get("bestand") or 0.0) + zuwachs, 3), 0.0)


def _ohne_lieferung(
    lager: dict[str, Any], lieferungen: list[dict[str, Any]], nr: int
) -> dict[str, Any]:
    vorher = list(lieferungen)
    alt = lieferungen.pop(nr)
    ohne = list(lieferungen)
    # Ohne die Lieferung gilt an ihrem Tag der Stand davor, auch ein Überhang unter null.
    stand = alt.get("rest") if alt.get("rest") is not None else alt.get("davor")
    ergebnis = dict(lager) | {"lieferungen": lieferungen}
    ergebnis["korrekturen"] = _korrekturen_ohne(lager, alt, vorher, lieferungen)
    aenderung = None
    if not alt.get("stand_gemessen"):
        weniger = min(stand or 0.0, 0.0) - (alt.get("menge") or 0.0)
        aenderung = _weiterreichen(lieferungen, nr, weniger, alt["tag"])
        ergebnis["korrekturen"] = _nachgelernt(ergebnis | {"lieferungen": ohne}, lieferungen)
    if not lieferungen and alt.get("rest") is None:
        if not _haelt_fest(alt):
            # Ohne Eintragung und ohne gezählten Rest ist der Vorrat wieder unbekannt.
            return {
                k: v for k, v in ergebnis.items() if k not in ("bestand", "seit", "seit_gezaehlt")
            }
        ergebnis["stand_fest"] = True
    # Ein „Max“, das der Sensor seitdem gemeldet hat, geht dem abgelösten vor.
    abgeloest = (lager.get("max") or {"gerechnet": True}).get("gerechnet")
    if "max" in alt and nr == len(lieferungen) and abgeloest:
        ergebnis = _max_mitzaehlen(ergebnis | {"max": alt["max"]})
    # `seit` bleibt stehen: Der Verbrauch danach zählt weiter vom selben Tag.
    if aenderung is not None:
        ergebnis["bestand"] = _vorrat_um(lager, aenderung)
    return ergebnis


def _ohne_min(lager: dict[str, Any], lieferungen: list[dict[str, Any]], nr: int) -> dict[str, Any]:
    """Das Lager, als hätte „Min“ nicht geschaltet: Bestand und Korrektur von davor gelten wieder."""
    vorher = list(lieferungen)
    alt = lieferungen.pop(nr)
    ohne = list(lieferungen)
    grundlage = alt.get("grundlage") or {}
    ergebnis = lager | {"korrekturen": _korrekturen_ohne(lager, alt, vorher, lieferungen)}
    if nr < len(lieferungen):
        # Spätere Lieferungen gingen vom Bestand bei „Min“ aus.
        direkt = _naechstes_min(lieferungen, nr, alt)
        davor = _stand_davor(grundlage) - grundlage.get("abgezogen", 0.0)
        voll = (grundlage.get("max") or {}).get("bestand", math.inf)
        aenderung = None
        if not direkt:
            aenderung = _weiterreichen(lieferungen, nr, davor - alt["rest"], alt["tag"], voll)
        ergebnis["korrekturen"] = _nachgelernt(ergebnis | {"lieferungen": ohne}, lieferungen)
        if aenderung is not None:
            ergebnis["bestand"] = _vorrat_um(lager, aenderung)
            if ergebnis["bestand"] > voll and "max" not in lager:
                stand = {k: lager[k] for k in ("seit", "seit_gezaehlt") if k in lager}
                ergebnis["max"] = stand | {"bestand": voll, "gerechnet": True}
                ergebnis = _max_mitzaehlen(ergebnis)
        return ergebnis | {"lieferungen": lieferungen}
    stand = grundlage
    if grundlage.get("nach_max"):
        stand = grundlage["max"] | {"bestand": _stand_davor(grundlage)}
    ergebnis = {k: v for k, v in ergebnis.items() if k not in STANDFELDER}
    ergebnis |= {k: stand[k] for k in STANDFELDER if k in stand} | {"lieferungen": lieferungen}
    if "max" in stand and "max" not in lager:
        ergebnis["max"] = stand["max"]
    return _max_mitzaehlen(ergebnis)


def _naechstes_min(lieferungen: list[dict[str, Any]], nr: int, alt: dict[str, Any]) -> bool:
    """Das nächste „Min“ ohne das gelöschte `alt` vom Platz `nr`: Fehlt keine Lieferung mehr, lernt es.

    Ob es direkt vom Bestand bei `alt` ausging; dann gilt der Stand davor mit dem Verbrauch vor beiden.
    """
    spaeter = range(nr, len(lieferungen))
    platz = next((i for i in spaeter if lieferungen[i].get("gemessen") == "min"), None)
    if platz is None:
        return False
    eintrag = dict(lieferungen[platz])
    davor, danach = alt.get("grundlage") or {}, eintrag.get("grundlage") or {}
    vom_alten = (danach.get("seit"), danach.get("bestand")) == (alt["tag"], alt["rest"])
    direkt = platz == nr and vom_alten and "max" not in danach
    if direkt:
        summen = {
            feld: round(davor[feld] + danach[feld], 4)
            for feld in ("abgezogen", "verbraucht")
            if feld in davor and feld in danach
        }
        ohne = {k: v for k, v in davor.items() if k != "verbraucht"}
        eintrag["grundlage"] = ohne | summen or None
    war_offen = eintrag.pop("lieferung_fehlt", None)
    if war_offen and lagersensor.gesperrt({"lieferungen": lieferungen[:platz]}, LERNEN_AB_MENGE):
        eintrag["lieferung_fehlt"] = True
    elif war_offen or direkt:
        eintrag = _neu_lernen(eintrag, 0.0, alt["tag"])
    lieferungen[platz] = eintrag
    return direkt


def _korrekturen_ohne(
    lager: dict[str, Any],
    alt: dict[str, Any],
    vorher: list[dict[str, Any]],
    nachher: list[dict[str, Any]],
) -> list[float]:
    """Die Korrekturen ohne die der gelöschten Lieferung; eine verdrängte rückt nach."""
    korrekturen = list(lager.get("korrekturen") or [])
    if alt.get("korrektur") is None or not korrekturen:
        return korrekturen
    if _korrekturen_aus(vorher)[-len(korrekturen) :] == korrekturen:
        return _korrekturen_aus(nachher)[-KORREKTUREN:]
    # Ältere Einträge kennen ihre Korrektur nicht; dann fällt nur der eigene Wert heraus.
    if alt["korrektur"] in korrekturen:
        stelle = len(korrekturen) - 1 - korrekturen[::-1].index(alt["korrektur"])
        korrekturen.pop(stelle)
    return korrekturen


def mit_angaben(alt: dict[str, Any], neu: dict[str, Any]) -> dict[str, Any]:
    """Der Eintrag einer Lieferung mit den genannten neuen Angaben."""
    geaendert = dict(alt)
    for feld in ("menge", "tag"):
        if neu.get(feld) is not None:
            geaendert[feld] = neu[feld]
    # Eine neue Menge passt nicht mehr zur Zahl der Säcke.
    if neu.get("menge") is not None and neu["menge"] != alt.get("menge"):
        geaendert.pop("saecke", None)
    # Preis und Notiz: genannt und leer heißt entfernen, nicht genannt heißt behalten.
    for feld in ("preis", "notiz"):
        if feld in neu and neu[feld] in (None, ""):
            geaendert.pop(feld, None)
        elif feld in neu:
            geaendert[feld] = neu[feld]
    return geaendert


def _lieferung_geaendert(
    lager: dict[str, Any],
    lieferungen: list[dict[str, Any]],
    nr: int,
    neu: dict[str, Any],
) -> dict[str, Any]:
    alt = lieferungen[nr]
    lieferungen[nr] = mit_angaben(alt, neu)
    aenderung = None
    ergebnis = dict(lager) | {"lieferungen": lieferungen}
    if neu.get("menge") is not None and not alt.get("stand_gemessen"):
        mehr = neu["menge"] - (alt.get("menge") or 0.0)
        aenderung = _weiterreichen(lieferungen, nr + 1, mehr, alt["tag"])
        ergebnis["korrekturen"] = _nachgelernt(lager, lieferungen)
    if aenderung is not None:
        ergebnis["bestand"] = _vorrat_um(lager, aenderung)
    return ergebnis


def kosten_je_jahr(lieferungen: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Preis und Menge je Kalenderjahr aus den Lieferungen mit Preis, neueste zuerst, dazu €/Einheit."""
    je_jahr: dict[str, dict[str, float]] = {}
    for lieferung in lieferungen:
        if lieferung.get("preis") is None:
            continue
        summe = je_jahr.setdefault(lieferung["tag"][:4], {"preis": 0.0, "menge": 0.0})
        summe["preis"] += lieferung["preis"]
        summe["menge"] += lieferung.get("menge") or 0.0
    return {
        jahr: {
            "preis": round(summe["preis"], 2),
            "menge": round(summe["menge"], 3),
            "je_einheit": round(summe["preis"] / summe["menge"], 2) if summe["menge"] else None,
        }
        for jahr, summe in sorted(je_jahr.items(), reverse=True)
    }


def lieferliste(lager: dict[str, Any]) -> list[dict[str, Any]]:
    """Die Lieferungen und „Min“ nach Tag, neueste zuerst; ein eingetragener Bestand zählt nicht."""
    lieferungen = [
        {k: v for k, v in e.items() if k != "grundlage"}
        for e in lager.get("lieferungen") or []
        if (e.get("menge") or 0) > 0 or e.get("gemessen") == "min"
    ]
    return sorted(lieferungen, key=lambda e: (e.get("tag") or "", e.get("id") or 0), reverse=True)


def _jahr(verbrauch: dict[str, float], heute: date) -> dict[str, float]:
    grenze = (heute - timedelta(days=VORSCHAU_TAGE)).isoformat()
    jahr = {t[5:]: v for t, v in verbrauch.items() if grenze <= t < heute.isoformat()}
    return jahr if len(jahr) >= JAHR_MIN_TAGE else {}


def _mittel(verbrauch: dict[str, float], heute: date) -> float | None:
    """Mittel je Kalendertag über die letzten 14 Tage; Tage ohne Wert zählen nicht."""
    grenze = (heute - timedelta(days=MITTEL_TAGE)).isoformat()
    werte = [v for t, v in verbrauch.items() if grenze <= t < heute.isoformat()]
    return sum(werte) / len(werte) if werte else None


def _lagerraum(lager: dict[str, Any]) -> dict[str, Any]:
    """Der Lagerraum der Steuerung, wo sie ein Warnlevel führt; der Dialog nennt dann die Grenze."""
    return {"lagerraum": lager["lagerraum"]} if lager.get("lagerraum") else {}


def vorrat_nach(
    lager: dict[str, Any], verbrauch: dict[str, float], nr: int, neu: dict[str, Any] | None
) -> float | None:
    """Der Vorrat heute, wenn die Lieferung an Platz `nr` geändert (`neu`) oder gelöscht wird."""
    return bestand(lieferung_bearbeiten(lager, nr, neu), verbrauch)


def _danach(lager: dict[str, Any], nr: int) -> list[float] | None:
    """Die Stände davor der späteren Lieferungen, wie `_weiterreichen` sie durchgeht; `None` bei Rest."""
    lieferungen = lager.get("lieferungen") or []
    if lager.get("max") or lieferungen[nr].get("stand_gemessen"):
        return None
    staende = []
    for eintrag in lieferungen[nr + 1 :]:
        if _haelt_fest(eintrag):
            return None
        if eintrag.get("davor") is not None:
            staende.append(eintrag["davor"])
    return staende


def _wirkung(
    lager: dict[str, Any], verbrauch: dict[str, float], gerechnet: float
) -> dict[int, dict[str, Any]]:
    """Je Lieferung, was Löschen und eine neue Menge am Vorrat ändern; der Dialog nennt das Warnlevel."""
    lieferungen = lager.get("lieferungen") or []
    letzte = zuletzt_eingetragen(lager)
    wirkung: dict[int, dict[str, Any]] = {}
    for nr, eintrag in enumerate(lieferungen):
        if (eintrag.get("menge") or 0) <= 0:
            continue
        ohne = vorrat_nach(lager, verbrauch, nr, None)
        wirkung[eintrag.get("id")] = (
            {"danach": _danach(lager, nr)}
            | ({"ohne": ohne} if ohne is not None and ohne != gerechnet else {})
            | ({"zuletzt_eingetragen": True} if eintrag.get("id") == letzte else {})
        )
    return wirkung


def _lagerraum_mit_wirkung(
    lager: dict[str, Any], verbrauch: dict[str, float], liste: list[dict[str, Any]]
) -> dict[str, Any]:
    """Lagerraum samt dem, womit der Dialog das Warnlevel nach einer Korrektur nachrechnet.

    Das Warnlevel kommt aus der Rechnung, auch wenn ein Sensor den angezeigten Vorrat misst.
    """
    gebucht, _ = _gebucht(lager)
    if not lager.get("lagerraum") or gebucht is None:
        return _lagerraum(lager)
    roh = bestand(lager, verbrauch, klemmen=False) or 0.0
    wirkung = _wirkung(lager, verbrauch, max(roh, 0.0))
    for eintrag in liste:
        eintrag |= wirkung.get(eintrag.get("id"), {})
    return {
        "lagerraum": lager["lagerraum"]
        | {"gebucht": gebucht, "verbraucht": round(gebucht - roh, 4)}
    }


def _nach_temperatur(
    datum: date | None, p: lagerprognose.Prognose, heute: date
) -> tuple[date | None, dict[str, Any]]:
    """Das frühere aus dem bisherigen Datum und der Kennlinie, dazu die Spanne, wo sie gilt."""

    def tag(tage: int) -> date:
        return heute + timedelta(days=tage)

    angaben: dict[str, Any] = {}
    if p.tage is not None and (datum is None or tag(p.tage) < datum):
        datum = tag(p.tage)
        angaben["grundlage"] = "jahresgang" if p.nur_jahresgang else "aussen"
    if datum is None or not lagerprognose.spanne_gilt(p, (datum - heute).days, heute):
        return datum, angaben
    if p.kalt is not None:
        angaben["frueh"] = min(datum, tag(p.kalt)).isoformat()
    if p.mild is not None:
        angaben["spaet"] = max(datum, tag(p.mild)).isoformat()
    return datum, angaben


def _leer_im_kalten(
    datum: date | None, p: lagerprognose.Prognose | None, heute: date
) -> dict[str, str]:
    """Der Tag, an dem das Lager im kalten Verlauf leer ist, in jedem Monat; ohne Kennlinie nichts."""
    if p is None or p.kalt is None:
        return {}
    kalt = heute + timedelta(days=p.kalt)
    return {"kalt": min(kalt, datum or kalt).isoformat()}


def _sensorangaben(lager: dict[str, Any], heute: date) -> dict[str, Any]:
    """Was ein zugeordneter Sensor zum Vorrat beiträgt; ohne ihn nichts."""
    angaben: dict[str, Any] = {}
    if (gemessen := lagersensor.messwert(lager.get("gemessen"))) is not None:
        zeit = gemessen[1]
        angaben["gemessen"] = {"zeit": zeit, "veraltet": lagersensor.veraltet(zeit, heute)}
    lieferungen = lager.get("lieferungen") or []
    if lieferungen and lieferungen[-1].get("lieferung_fehlt"):
        angaben["lieferung_fehlt"] = True
    if lager.get("einheit_fremd"):
        angaben["einheit_fremd"] = True
    if lager.get("voll_fehlt"):
        angaben["voll_fehlt"] = True
    gelernt = next((e for e in reversed(lieferungen) if e.get("korrektur") is not None), {})
    # Eine Anpassung von Hand ersetzt die gelernte Korrektur; dann stammt sie nicht mehr aus der Messung.
    if gelernt.get("gemessen") and gelernt["korrektur"] in (lager.get("korrekturen") or [])[-1:]:
        angaben["korrektur_gemessen"] = gelernt["tag"]
    return angaben


def _lieferstand(lager: dict[str, Any], verbrauch: dict[str, float], heute: date) -> dict[str, Any]:
    """Womit das Fenster den Vorrat nach einer Lieferung ankündigt, wo ein Sensor ihn bestimmt.

    `voll` begrenzt einen gemessenen Stand; eine Menge bis zum doppelten `anstieg` ist schon gemessen.
    Eine Lieferung bis `fest_bis` ändert den Vorrat nicht, bis `min_bis` auch das Warnlevel Lagerraum
    nicht. Schiebt ein neuer Liefertag sie über eine der `grenzen`, zählt sie wie neu eingetragen.
    """
    if not (grenzen := _grenzen(lager)):
        return {}
    reihe, voll = lager.get("gemessen") or [], lager.get("max")
    vor_min = [
        _vortag(e["tag"]) for e in lager.get("lieferungen") or [] if e.get("gemessen") == "min"
    ]
    fest = vor_min + [_vortag(zeit[:10]) for zeit, _ in reihe[-1:]]
    fest += [voll["seit"]] if voll else []
    stand: dict[str, Any] = {"grenzen": grenzen}
    if fest:
        stand["fest_bis"] = max(fest)
    if vor_min:
        stand["min_bis"] = max(vor_min)
    if reihe:
        vortag = _messwert_vor(lager, heute.isoformat())
        davor = (
            _abzueglich(vortag[0], verbrauch, vortag[1][:10])
            if vortag
            else bestand(lager, verbrauch)
        )
        stand["davor"] = max(davor or 0.0, 0.0)
        if vortag and lager.get("voll"):
            stand["voll"] = lager["voll"]
        if vortag and (gestiegen := lagersensor.anstieg(lager, heute.isoformat())):
            stand["anstieg"] = gestiegen
    if voll:
        stand["hoechstens"] = voll["bestand"]
    return {"lieferstand": stand}


def befund(
    lager: dict[str, Any],
    verbrauch: dict[str, float],
    heute: date,
    at_je_tag: dict[str, float] | None = None,
) -> form.Befund:
    """Tage, bis der Vorrat aufgebraucht ist; das Datum in den Angaben."""
    menge = vorrat(lager, verbrauch, heute)
    if menge is None:
        # Die Einheit braucht schon die erste Befüllung, etwa für die Eingabe in Säcken.
        einheit = {"einheit": EINHEIT.get(lager.get("art", "pellets"))} | _lagerraum(lager)
        einheit |= _sensorangaben(lager, heute)
        return dataclasses.replace(form.fehlt("brennstoff", "vorrat"), angaben=einheit)
    mittel, jahr = _mittel(verbrauch, heute), _jahr(verbrauch, heute)
    lieferungen = lieferliste(lager)
    voll, voll_seit = _voll(lager)
    angaben: dict[str, Any] = {
        "bestand": menge,
        "voll": voll,
        "voll_seit": voll_seit,
        "einheit": EINHEIT.get(lager.get("art", "pellets")),
        "je_tag": round(mittel, 4) if mittel is not None else None,
        "korrektur": round(korrektur(lager), 2),
        "vorjahr": bool(jahr),
        "lieferungen": lieferungen,
        "kosten": kosten_je_jahr(lieferungen),
    }
    angaben |= _lagerraum_mit_wirkung(lager, verbrauch, lieferungen)
    angaben |= _anpassung(lager, verbrauch, heute) | _sensorangaben(lager, heute)
    angaben |= _lieferstand(lager, verbrauch, heute)
    gezaehlt = lager.get("weise") == "zaehler" or bool(lager.get("korrekturen"))
    stufe = form.BELASTBAR if gezaehlt else form.VORLAEUFIG
    if menge <= 0:
        # Ein leeres Lager ist ein Hinweis, auch bevor genug Tage für eine Vorschau da sind.
        angaben |= {"leer": True, "datum": heute.isoformat()}
        return form.Befund("brennstoff", form.HINWEIS, 0.0, "d", stufe, angaben)
    if mittel is None and not jahr:
        return form.Befund("brennstoff", form.SAMMELT, angaben=angaben, grund="verbrauch")
    datum, ruht = datum_vorschau(menge, mittel, heute, jahr, ruhe=0.0)
    p = lagerprognose.prognose(menge, verbrauch, at_je_tag or {}, heute)
    if ruht:
        # Steht der Kessel im Sommer, gilt der kalte Verlauf weiter; daraus entsteht der Bestelltag.
        angaben |= _leer_im_kalten(None, p, heute) | {"ruht": True}
        return form.Befund("brennstoff", form.UNAUFFAELLIG, None, "d", stufe, angaben)
    if p is not None and not (jahr and heute.month in lagerprognose.VORJAHR_ALLEIN):
        datum, mehr = _nach_temperatur(datum, p, heute)
        angaben |= mehr
    angaben |= _leer_im_kalten(datum, p, heute)
    if datum is None:
        angaben["ueber_jahr"] = True
        return form.Befund("brennstoff", form.UNAUFFAELLIG, None, "d", stufe, angaben)
    tage = (datum - heute).days
    angaben["datum"] = datum.isoformat()
    status = form.HINWEIS if tage < BALD_TAGE else form.UNAUFFAELLIG
    return form.Befund("brennstoff", status, float(tage), "d", stufe, angaben)
