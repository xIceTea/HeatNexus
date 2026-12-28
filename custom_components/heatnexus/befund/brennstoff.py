"""Brennstoff im Lager: Verbrauch je Tag, Vorrat seit der Lieferung, Datum „reicht bis“."""

from __future__ import annotations

import dataclasses
from datetime import date, timedelta
from itertools import pairwise
from typing import Any

from ..geraete import BEFUND
from . import abgas, form, kessel, lagerprognose
from .pflege import JAHR_MIN_TAGE, VORSCHAU_TAGE, datum_vorschau

EINHEIT = {"pellets": "t", "hackgut": "Srm", "scheitholz": "Rm"}
# Heizwert je Lagereinheit (LWF-Merkblatt 12): Pellets 4,8 kWh/kg, Hackgut Fichte W30 je
# Schüttraummeter, Scheitholz Buche W20 je Raummeter; daraus 488 kg Buche je Raummeter.
HEIZWERT = {"pellets": 4800.0, "hackgut": 745.0, "scheitholz": 1885.0}
KG_JE_RM = 488.0
# Jahresnutzungsgrad im Feld 70 bis 90 % (DBFZ KombiOpt 2018, BMVIT 28a/2011); 0,8 liegt in der Mitte.
WIRKUNGSGRAD = 0.8
KORREKTUR_MIN, KORREKTUR_MAX = 0.5, 2.0
# Gelernt wird erst ab so viel gerechnetem Verbrauch: 20 Schritte des Eingabefelds und 5 % des Vorrats.
LERNEN_AB_MENGE, LERNEN_AB_ANTEIL = 0.2, 0.05
KORREKTUREN = 3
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
    """Der Verbrauch um `prozent` mehr oder weniger als gerechnet, statt der gelernten Korrekturen."""
    return lager | {"korrekturen": [round(1 + prozent / 100, 2)] if prozent else []}


def _anpassung(lager: dict[str, Any], verbrauch: dict[str, float]) -> dict[str, Any]:
    """Womit das Fenster den Vorrat zur neuen Anpassung rechnet; gezählte Säcke haben keine."""
    if lager.get("von_hand") or lager.get("bestand") is None:
        return {}
    gebucht = lager["bestand"]
    roh = bestand(lager, verbrauch, klemmen=False) or 0.0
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


def _seit_lieferung(lager: dict[str, Any], verbrauch: dict[str, float], faktor: float) -> float:
    """Verbrauch seit der letzten Lieferung; `seit_gezaehlt` ist, was der Vorrat am Liefertag schon enthält."""
    seit = lager.get("seit") or ""
    summe = sum(v for t, v in verbrauch.items() if t > seit)
    if (gezaehlt := lager.get("seit_gezaehlt")) is not None:
        summe += max(verbrauch.get(seit, 0.0) - gezaehlt * faktor, 0.0)
    return summe


def bestand(
    lager: dict[str, Any], verbrauch: dict[str, float], klemmen: bool = True
) -> float | None:
    """Vorrat heute: Stand der letzten Lieferung minus Verbrauch seither, nicht unter null.

    Ohne `klemmen` bleibt ein Überhang negativ; die Lieferliste rechnet damit spätere Änderungen nach.
    """
    if lager.get("bestand") is None:
        return None
    wert = round(lager["bestand"] - _seit_lieferung(lager, verbrauch, korrektur(lager)), 3)
    return max(wert, 0.0) if klemmen else wert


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
) -> dict[str, Any]:
    """Eine Lieferung; mit `rest` lernt die Rechnung aus dem tatsächlichen Verbrauch.

    `tag` ist der Liefertag für Liste und Kostenjahr; gebucht wird der Vorrat beim Eintragen.
    """
    neu = dict(lager)
    korrekturen = list(lager.get("korrekturen") or [])
    berechnet = _seit_lieferung(lager, roh, 1.0)
    gelernt = None
    # Gezählte Säcke sind der Verbrauch selbst; eine Korrektur machte aus einem Sack mehr oder weniger.
    lernen = not lager.get("von_hand")
    # Nach wenigen Tagen ist das Verhältnis aus gezähltem und gerechnetem Verbrauch nur Rundung.
    genug = berechnet >= max(LERNEN_AB_MENGE, LERNEN_AB_ANTEIL * (lager.get("bestand") or 0.0))
    if lernen and rest is not None and lager.get("bestand") is not None and genug:
        tatsaechlich = lager["bestand"] - rest
        verhaeltnis = round(tatsaechlich / berechnet, 3)
        # Außerhalb der Grenzen war der alte Vorrat falsch eingetragen, nicht der Verbrauch falsch gerechnet.
        if KORREKTUR_MIN <= verhaeltnis <= KORREKTUR_MAX:
            gelernt = verhaeltnis
            korrekturen = [*korrekturen, gelernt][-KORREKTUREN:]
    # Ein gerechneter Vorrat unter null heißt leer; der Überhang zählt nicht gegen die neue Menge.
    vorher = rest if rest is not None else max(aktuell or 0.0, 0.0)
    # In den Eintrag kommt nur, was angegeben ist, dazu die gelernte Korrektur für das Löschen.
    eintrag = {"tag": (tag or heute).isoformat(), "menge": menge, "rest": rest}
    davor = round(aktuell, 3) if rest is None and aktuell is not None else None
    zusatz = {
        "preis": preis,
        "notiz": notiz or None,
        "saecke": saecke,
        "korrektur": gelernt,
        "davor": davor,
    }
    eintrag |= {feld: wert for feld, wert in zusatz.items() if wert is not None}
    # Eine feste Kennung je Lieferung; der Zähler vergibt keine Nummer zweimal.
    kennung = int(lager.get("lieferung_zaehler") or 0) + 1
    eintrag["id"] = kennung
    neu |= {
        "lieferung_zaehler": kennung,
        "bestand": round(vorher + menge, 3),
        "seit": heute.isoformat(),
        "korrekturen": korrekturen,
        "lieferungen": [*(lager.get("lieferungen") or []), eintrag],
    }
    return neu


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


def platz_der_lieferung(lager: dict[str, Any], kennung: int) -> int | None:
    """Der Platz einer Lieferung im Archiv; ein eingetragener Bestand ist keine Lieferung."""
    for nr, eintrag in enumerate(lager.get("lieferungen") or []):
        if eintrag.get("id") == kennung and (eintrag.get("menge") or 0) > 0:
            return nr
    return None


def zuletzt_eingetragen(lager: dict[str, Any]) -> int | None:
    """Die zuletzt eingetragene Befüllung; nur sie gab der Steuerung das Warnlevel Lagerraum."""
    mit_menge = [e for e in lager.get("lieferungen") or [] if (e.get("menge") or 0) > 0]
    return mit_menge[-1].get("id") if mit_menge else None


def lieferung_bearbeiten(
    lager: dict[str, Any], nr: int, neu: dict[str, Any] | None
) -> dict[str, Any]:
    """Eine Lieferung ändern (`neu`) oder löschen (`None`).

    Eine geänderte Menge wirkt auf den Vorrat, bis eine spätere Eintragung einen gezählten Rest trägt.
    """
    lieferungen = list(lager.get("lieferungen") or [])
    if not 0 <= nr < len(lieferungen):
        return dict(lager)
    if neu is None:
        return _ohne_lieferung(lager, lieferungen, nr)
    return _lieferung_geaendert(lager, lieferungen, nr, neu)


def _weiterreichen(lieferungen: list[dict[str, Any]], ab: int, aenderung: float) -> float | None:
    """Reicht eine Änderung des Stands durch die späteren Lieferungen; ein leeres Lager fängt Überhang ab.

    `None` heißt: Ein späterer Rest hält den Vorrat fest.
    """
    for stelle in range(ab, len(lieferungen)):
        eintrag = lieferungen[stelle]
        if eintrag.get("rest") is not None:
            return None
        if (davor := eintrag.get("davor")) is not None:
            lieferungen[stelle] = eintrag | {"davor": round(davor + aenderung, 3)}
            aenderung = max(davor + aenderung, 0.0) - max(davor, 0.0)
    return aenderung


def _vorrat_um(lager: dict[str, Any], zuwachs: float) -> float:
    return max(round((lager.get("bestand") or 0.0) + zuwachs, 3), 0.0)


def _ohne_lieferung(
    lager: dict[str, Any], lieferungen: list[dict[str, Any]], nr: int
) -> dict[str, Any]:
    vorher = list(lieferungen)
    alt = lieferungen.pop(nr)
    # Ohne die Lieferung gilt an ihrem Tag der Stand davor, auch ein Überhang unter null.
    stand = alt.get("rest") if alt.get("rest") is not None else alt.get("davor")
    aenderung = min(stand or 0.0, 0.0) - (alt.get("menge") or 0.0)
    aenderung = _weiterreichen(lieferungen, nr, aenderung)
    ergebnis = dict(lager) | {"lieferungen": lieferungen}
    ergebnis["korrekturen"] = _korrekturen_ohne(lager, alt, vorher, lieferungen)
    if not lieferungen and alt.get("rest") is None:
        # Ohne Eintragung und ohne gezählten Rest ist der Vorrat wieder unbekannt.
        return {k: v for k, v in ergebnis.items() if k not in ("bestand", "seit", "seit_gezaehlt")}
    # `seit` bleibt stehen: Der Verbrauch danach zählt weiter vom selben Tag.
    if aenderung is not None:
        ergebnis["bestand"] = _vorrat_um(lager, aenderung)
    return ergebnis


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
    gemerkt = [e["korrektur"] for e in vorher if e.get("korrektur") is not None]
    if gemerkt[-len(korrekturen) :] == korrekturen:
        return [e["korrektur"] for e in nachher if e.get("korrektur") is not None][-KORREKTUREN:]
    # Ältere Einträge kennen ihre Korrektur nicht; dann fällt nur der eigene Wert heraus.
    if alt["korrektur"] in korrekturen:
        stelle = len(korrekturen) - 1 - korrekturen[::-1].index(alt["korrektur"])
        korrekturen.pop(stelle)
    return korrekturen


def _lieferung_geaendert(
    lager: dict[str, Any],
    lieferungen: list[dict[str, Any]],
    nr: int,
    neu: dict[str, Any],
) -> dict[str, Any]:
    alt = lieferungen[nr]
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
    lieferungen[nr] = geaendert
    aenderung = None
    if neu.get("menge") is not None:
        aenderung = _weiterreichen(lieferungen, nr + 1, neu["menge"] - (alt.get("menge") or 0.0))
    ergebnis = dict(lager) | {"lieferungen": lieferungen}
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
    """Die Lieferungen nach Liefertag, neueste zuerst; ein Bestand ohne Menge zählt nicht."""
    lieferungen = [dict(e) for e in lager.get("lieferungen") or [] if (e.get("menge") or 0) > 0]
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


def _danach(lieferungen: list[dict[str, Any]], nr: int) -> list[float] | None:
    """Die Stände davor der späteren Lieferungen, wie `_weiterreichen` sie durchgeht; `None` bei Rest."""
    staende = []
    for eintrag in lieferungen[nr + 1 :]:
        if eintrag.get("rest") is not None:
            return None
        if eintrag.get("davor") is not None:
            staende.append(eintrag["davor"])
    return staende


def _wirkung(
    lager: dict[str, Any], verbrauch: dict[str, float], vorrat: float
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
            {"danach": _danach(lieferungen, nr)}
            | ({"ohne": ohne} if ohne is not None and ohne != vorrat else {})
            | ({"zuletzt_eingetragen": True} if eintrag.get("id") == letzte else {})
        )
    return wirkung


def _lagerraum_mit_wirkung(
    lager: dict[str, Any], verbrauch: dict[str, float], vorrat: float, liste: list[dict[str, Any]]
) -> dict[str, Any]:
    """Lagerraum samt dem, womit der Dialog das Warnlevel nach einer Korrektur nachrechnet."""
    if not lager.get("lagerraum"):
        return {}
    roh = bestand(lager, verbrauch, klemmen=False) or 0.0
    wirkung = _wirkung(lager, verbrauch, vorrat)
    for eintrag in liste:
        eintrag |= wirkung.get(eintrag.get("id"), {})
    gebucht = lager["bestand"]
    return {
        "lagerraum": lager["lagerraum"]
        | {"gebucht": gebucht, "verbraucht": round(gebucht - roh, 4)}
    }


def _nach_temperatur(
    datum: date | None,
    vorrat: float,
    verbrauch: dict[str, float],
    at_je_tag: dict[str, float],
    heute: date,
) -> tuple[date | None, dict[str, Any]]:
    """Das frühere aus dem bisherigen Datum und der Kennlinie, dazu die Spanne, wo sie gilt."""
    p = lagerprognose.prognose(vorrat, verbrauch, at_je_tag, heute)
    if p is None:
        return datum, {}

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


def befund(
    lager: dict[str, Any],
    verbrauch: dict[str, float],
    heute: date,
    at_je_tag: dict[str, float] | None = None,
) -> form.Befund:
    """Tage, bis der Vorrat aufgebraucht ist; das Datum in den Angaben."""
    vorrat = bestand(lager, verbrauch)
    if vorrat is None:
        # Die Einheit braucht schon die erste Befüllung, etwa für die Eingabe in Säcken.
        einheit = {"einheit": EINHEIT.get(lager.get("art", "pellets"))} | _lagerraum(lager)
        return dataclasses.replace(form.fehlt("brennstoff", "vorrat"), angaben=einheit)
    mittel, jahr = _mittel(verbrauch, heute), _jahr(verbrauch, heute)
    lieferungen = lieferliste(lager)
    angaben: dict[str, Any] = {
        "bestand": vorrat,
        "voll": lager["bestand"],
        "voll_seit": lager.get("seit") or None,
        "einheit": EINHEIT.get(lager.get("art", "pellets")),
        "je_tag": round(mittel, 4) if mittel is not None else None,
        "korrektur": round(korrektur(lager), 2),
        "vorjahr": bool(jahr),
        "lieferungen": lieferungen,
        "kosten": kosten_je_jahr(lieferungen),
    }
    angaben |= _lagerraum_mit_wirkung(lager, verbrauch, vorrat, lieferungen)
    angaben |= _anpassung(lager, verbrauch)
    gezaehlt = lager.get("weise") == "zaehler" or bool(lager.get("korrekturen"))
    stufe = form.BELASTBAR if gezaehlt else form.VORLAEUFIG
    if vorrat <= 0:
        # Ein leeres Lager ist ein Hinweis, auch bevor genug Tage für eine Vorschau da sind.
        angaben |= {"leer": True, "datum": heute.isoformat()}
        return form.Befund("brennstoff", form.HINWEIS, 0.0, "d", stufe, angaben)
    if mittel is None and not jahr:
        return form.Befund("brennstoff", form.SAMMELT, angaben=angaben, grund="verbrauch")
    datum, ruht = datum_vorschau(max(vorrat, 0.0), mittel, heute, jahr, ruhe=0.0)
    if ruht:
        return form.Befund(
            "brennstoff", form.UNAUFFAELLIG, None, "d", stufe, angaben | {"ruht": True}
        )
    if not (jahr and heute.month in lagerprognose.VORJAHR_ALLEIN):
        datum, mehr = _nach_temperatur(datum, vorrat, verbrauch, at_je_tag or {}, heute)
        angaben |= mehr
    if datum is None:
        angaben["ueber_jahr"] = True
        return form.Befund("brennstoff", form.UNAUFFAELLIG, None, "d", stufe, angaben)
    tage = (datum - heute).days
    angaben["datum"] = datum.isoformat()
    status = form.HINWEIS if tage < BALD_TAGE else form.UNAUFFAELLIG
    return form.Befund("brennstoff", status, float(tage), "d", stufe, angaben)
