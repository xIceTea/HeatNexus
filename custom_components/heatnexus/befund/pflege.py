"""Pflege eines Wärmeerzeugers: Termine aus Restzählern, Stunden seit Service oder Kalender."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import pairwise
import math
from typing import Any

from ..geraete import BEFUND
from . import form

ZAEHLER = "zaehler"
SEIT_SERVICE = "seit_service"
KALENDER = "kalender"
# Eine Pflege, die kein Zähler meldet, sondern ein Ereignis: Der Kaminkehrer läuft, sobald
# die Betriebsart ihn zeigt. Es gibt keinen Termin, nur die Tage, an denen er da war.
EREIGNIS = "ereignis"
# Wert der Betriebsart `2/59` für die Kaminkehrerfunktion.
KAMINKEHRER_WERT = 9
# Eine Pflege nach gezählter Laufzeit einer Wärmequelle; der Rest sinkt, solange sie Wärme liefert.
LAUFZEIT = "laufzeit"
# Der Kessel erledigt es selbst nach verbrauchtem Brennstoff; der Restzähler führt Kilogramm.
SELBST = "selbst"
ARTEN = ("reinigung", "hauptreinigung", "wartung", "asche", "jahresreinigung", "ascheaustragung")
FENSTER_TAGE = 14
VERLAUF_TAGE = 30
RUHE_H_JE_TAG = 0.5
SPRUNG_ANTEIL = 0.1
# Ein Rücksetzen hebt den Zähler auf das ganze Intervall; ein gelernter kleiner Höchstwert darf
# Schwankungen um wenige Stunden nicht zur erledigten Pflege machen.
SPRUNG_MIN_H = 24.0
# Der Restzähler sinkt nach Brennstoffmenge, nicht nach Betriebsstunden: Liegen mehr als so viele
# zwischen zwei Abrufen, steht nicht fest, wann er ablief.
ABLAUF_LUECKE_H = 10.0
# Ab hier ist das `max` eines Datenpunkts sein Wertebereich, kein Intervall.
OHNE_MAX = 65534
BALD_TAGE = 7
NIE_BALD = -(10**6)
STUFEN = {"vorlaeufig": 7, "belastbar": 14}
VORSCHAU_TAGE = 365
# Unter so vielen Tagen Verlauf im letzten Jahr gilt die Vorschau nach Jahreszeit nicht.
JAHR_MIN_TAGE = 300
# Ab so vielen Betriebsstunden im Verlauf gilt die Abnahme je Betriebsstunde als gelernt.
JE_STUNDE_MIN_H = 24.0
# Mehr als das zählt auch ein Kessel unter Volllast nicht herunter; dann wurde das Intervall verstellt.
JE_STUNDE_MAX = 2.0
# Je Tag gilt die verlässlichste Quelle einer Erledigung: Taste vor nachgetragenem Datum,
# dieses vor erkanntem Sprung, dieser vor Statistik; ein übernommener Tag ohne Herkunft zuletzt.
QUELLEN_RANG = {"uebernommen": 0, "statistik": 1, "sprung": 2, "nachgetragen": 3, "taste": 4}


@dataclass(frozen=True)
class Pflege:
    """Eine Pflegearbeit: woran sie hängt und wie ihr Termin entsteht."""

    art: str
    weise: str
    adresse: str | None = None
    intervall_tage: int | None = None
    frist_monate: int | None = None
    # Der Schalter, mit dem die Steuerung diese Meldung an- und abstellt.
    schalter: str | None = None
    # `41/51` Streikbetrieb: Bleibt diese Pflege liegen, taktet der Kessel; leere Klassen heißt alle.
    streik: str | None = None
    streik_klassen: tuple[str, ...] = ()
    # Betriebsstunden vom Ablauf des Zählers bis zum Notbetrieb; `None` kündigt ihn ohne Zahl an.
    notbetrieb_nach_h: float | None = None
    # Die Restlaufzeit eines Ereignisses; ihre Langzeitstatistik kennt auch frühere Einsätze.
    restlaufzeit: str | None = None
    # Geräteklassen, deren Restzähler dem Brennstoff folgt statt den Betriebsstunden.
    nach_menge: tuple[str, ...] = ()
    # Die Pflege `mit`, bei deren Ablauf der Kessel diese hier gleich mitmeldet.
    zugleich: dict[str, Any] | None = None


PFLEGE: dict[int, tuple[Pflege, ...]] = {
    fct: tuple(Pflege(**e) for e in b["pflege"]) for fct, b in BEFUND.items() if b.get("pflege")
}
# Pflege nach Kalender je Funktionstyp und Geräteklasse.
KALENDERPFLEGE: dict[tuple[int, str], tuple[Pflege, ...]] = {
    (fct, klasse): tuple(Pflege(**e) for e in eintraege)
    for fct, b in BEFUND.items()
    for klasse, eintraege in (b.get("kalenderpflege") or {}).items()
}


def befund_kennung(device_id: str, befund_art: str) -> str | None:
    """Kennung des Terminsensors zu einem Befund `pflege_<art>`; andere Befunde haben keinen."""
    if not befund_art.startswith("pflege_"):
        return None
    return f"{device_id}-befund-pflege-{befund_art.removeprefix('pflege_')}"


def zahl(wert: object) -> float | None:
    """Eine gespeicherte Zahl; Text, Wahrheitswert oder nichts gelten nicht."""
    if isinstance(wert, int | float) and not isinstance(wert, bool):
        return float(wert)
    return None


def hoechst(max_feld: object, gesehen: float | None) -> float | None:
    """Das Intervall: das `max` des Datenpunkts, wenn es eines ist, sonst der größte gesehene Wert."""
    grenze = zahl(max_feld)
    return grenze if grenze is not None and 0 < grenze < OHNE_MAX else gesehen


def sprung(alt: float | None, neu: float | None, hoechst_: float | None) -> bool:
    """Ein Restzähler springt nach erledigter Pflege um mehr als ein Zehntel des Intervalls."""
    if alt is None or neu is None or not hoechst_:
        return False
    return neu - alt > max(SPRUNG_ANTEIL * hoechst_, SPRUNG_MIN_H)


def zurueckgesetzt(alt: float | None, neu: float | None) -> bool:
    """Die Stunden seit Service fallen nach dem Service auf weniger als die Hälfte."""
    return alt is not None and neu is not None and alt > 0 and neu < alt / 2


def abnahme_je_tag(verlauf: dict[str, float], heute: date) -> tuple[float | None, int]:
    """Abnahme je Kalendertag über die letzten 14 vollen Tage; Sprünge nach oben zählen nicht."""
    grenze, bis = (heute - timedelta(days=FENSTER_TAGE + 1)).isoformat(), heute.isoformat()
    punkte = sorted((d, r) for d, r in verlauf.items() if grenze <= d < bis and zahl(r) is not None)
    if len(punkte) < 2:
        return None, 0
    abnahme = sum(max(0.0, a - b) for (_, a), (_, b) in pairwise(punkte))
    tage = (date.fromisoformat(punkte[-1][0]) - date.fromisoformat(punkte[0][0])).days
    return (round(abnahme / tage, 2) if tage else None), tage


def jahresverlauf(tage_kessel: dict[str, dict[str, Any]], heute: date) -> dict[str, float]:
    """Betriebsstunden je Kalendertag (`MM-TT`) im letzten Jahr; leer, wenn zu wenig Verlauf da ist."""
    grenze = (heute - timedelta(days=VORSCHAU_TAGE)).isoformat()
    punkte = sorted((d, zahl(v.get("bh"))) for d, v in tage_kessel.items() if d >= grenze)
    je_tag: dict[str, float] = {}
    for (tag_a, a), (tag_b, b) in pairwise(punkte):
        folgetag = (date.fromisoformat(tag_b) - date.fromisoformat(tag_a)).days == 1
        if a is not None and b is not None and folgetag and 0 <= b - a <= 24:
            je_tag[tag_b[5:]] = round(b - a, 2)
    return je_tag if len(je_tag) >= JAHR_MIN_TAGE else {}


def je_betriebsstunde(
    verlauf: dict[str, float], tage_kessel: dict[str, dict[str, Any]], heute: date
) -> float | None:
    """Um wie viel der Restzähler je Betriebsstunde sinkt; `None`, solange zu wenig gelaufen ist."""
    punkte = [
        (date.fromisoformat(tag), rest, bh)
        for tag, rest in sorted(verlauf.items())
        if tag < heute.isoformat()
        and zahl(rest) is not None
        and (bh := zahl(tage_kessel.get(tag, {}).get("bh"))) is not None
    ]
    abnahme = gelaufen = 0.0
    for (tag_a, rest_a, bh_a), (tag_b, rest_b, bh_b) in pairwise(punkte):
        stunden, weniger = bh_b - bh_a, rest_a - rest_b
        # Ein Zähler auf null steht still; ganze Stunden runden je Seite um bis zu eine.
        plausibel = 0 <= weniger <= JE_STUNDE_MAX * stunden + 1
        if rest_b > 0 and plausibel and stunden <= 24 * (tag_b - tag_a).days:
            abnahme, gelaufen = abnahme + weniger, gelaufen + stunden
    return round(abnahme / gelaufen, 3) if gelaufen >= JE_STUNDE_MIN_H else None


def gewichtet(jahr: dict[str, float], je_stunde: float | None) -> dict[str, float]:
    """Das Vorjahr in Stunden des Restzählers; ohne gelerntes Verhältnis leer."""
    return {tag: stunden * je_stunde for tag, stunden in jahr.items()} if je_stunde else {}


def vorschau(rest: float, heute: date, jahr: dict[str, float]) -> date | None:
    """Der Tag, an dem die Stunden des Vorjahrs den Rest aufbrauchen; über ein Jahr keiner."""
    ersatz = sum(jahr.values()) / len(jahr) if jahr else 0.0
    summe = 0.0
    for i in range(VORSCHAU_TAGE + 1):
        tag = heute + timedelta(days=i)
        if summe >= rest:
            return tag
        summe += jahr.get((tag + timedelta(days=1)).strftime("%m-%d"), ersatz)
    return None


def _monate(tag: date, monate: int) -> date:
    jahr, monat = divmod(tag.month - 1 + monate, 12)
    ziel = date(tag.year + jahr, monat + 1, 1)
    folgemonat = date(ziel.year + ziel.month // 12, ziel.month % 12 + 1, 1)
    return ziel.replace(day=min(tag.day, (folgemonat - timedelta(days=1)).day))


def _hoechst_mit(eintrag: dict[str, Any], rest: float, max_feld: object) -> float | None:
    """Das Intervall nach dem gespeicherten Stand und dem neuen Wert."""
    alt = zahl(eintrag.get("rest"))
    return hoechst(
        max_feld, max(x for x in (zahl(eintrag.get("hoechst")), rest, alt) if x is not None)
    )


def erledigt_seit_stand(
    eintrag: dict[str, Any], rest: float | None, max_feld: object, pflege: Pflege
) -> bool:
    """Ob der neue Wert gegenüber dem gespeicherten Stand eine erledigte Pflege zeigt."""
    alt, rest = zahl(eintrag.get("rest")), zahl(rest)
    if rest is None or pflege.weise not in (ZAEHLER, SEIT_SERVICE):
        return False
    if pflege.weise == SEIT_SERVICE:
        return zurueckgesetzt(alt, rest)
    return sprung(alt, rest, _hoechst_mit(eintrag, rest, max_feld))


def _menge_verringert(
    kleiner: dict[str, Any] | None, rest: float, voll: float
) -> tuple[dict[str, Any] | None, float]:
    """Ob die Menge bis zur Austragung kleiner gestellt ist: erst nach zwei gleich niedrigen Ständen.

    Ein einzelner niedriger Stand entsteht auch, wenn HeatNexus während der Austragung aus war.
    Zurück kommen der gemerkte niedrige Stand und die Menge, die jetzt gilt.
    """
    spielraum = SPRUNG_ANTEIL * voll
    if voll - rest <= spielraum:
        return None, voll
    if kleiner and abs(rest - kleiner["rest"]) <= spielraum:
        return None, max(rest, kleiner["rest"])
    return {"rest": rest}, voll


def _selbst_fortschreiben(eintrag: dict[str, Any], rest: float, heute: date) -> dict[str, Any]:
    """Den Verbrauch über jede Austragung hinweg zählen; der Verlauf führt ihn als fallenden Stand."""
    tag, alt = heute.isoformat(), zahl(eintrag.get("rest"))
    voll = max(x for x in (zahl(eintrag.get("hoechst")), alt, rest) if x is not None)
    neu, verbraucht = dict(eintrag), zahl(eintrag.get("verbraucht")) or 0.0
    verlauf = dict(eintrag.get("verlauf") or {})
    if alt is not None and rest - alt > SPRUNG_ANTEIL * voll:
        neu["zuletzt"] = tag
        frueher = eintrag.get("kleiner")
        kleiner, gilt = _menge_verringert(frueher, rest, voll)
        if gilt < voll:
            # Die erste niedrige Austragung zählte noch mit der alten Menge.
            zuviel = voll - gilt
            verbraucht -= zuviel
            verlauf = {d: r + zuviel if d >= frueher["tag"] else r for d, r in verlauf.items()}
            voll = gilt
        verbraucht += alt + max(0.0, voll - rest)
        neu["kleiner"] = kleiner and kleiner | {"tag": tag}
    elif alt is not None:
        verbraucht += max(0.0, alt - rest)
    grenze = (heute - timedelta(days=VERLAUF_TAGE)).isoformat()
    verlauf[tag] = -round(verbraucht, 3)
    return neu | {
        "hoechst": voll,
        "verbraucht": round(verbraucht, 3),
        "verlauf": {d: r for d, r in verlauf.items() if d >= grenze},
    }


def _zaehler_fortschreiben(
    eintrag: dict[str, Any], rest: float, heute: date, max_feld: object, pflege: Pflege
) -> dict[str, Any]:
    tag, alt = heute.isoformat(), zahl(eintrag.get("rest"))
    neu = dict(eintrag) | {"hoechst": _hoechst_mit(eintrag, rest, max_feld)}
    if sprung(alt, rest, neu["hoechst"]):
        neu |= {
            "zuletzt": tag,
            "gemeldet": None,
            "erledigt": erledigt_ergaenzen(eintrag.get("erledigt") or [], tag, "sprung"),
        }
    elif (
        pflege.frist_monate
        and rest <= 0
        and not (eintrag.get("gemeldet") or eintrag.get("quittiert"))
    ):
        neu["gemeldet"] = tag
    if rest > 0:
        neu.pop("quittiert", None)
    grenze = (heute - timedelta(days=VERLAUF_TAGE)).isoformat()
    verlauf = {**(eintrag.get("verlauf") or {}), tag: rest}
    neu["verlauf"] = {d: r for d, r in verlauf.items() if d >= grenze}
    return neu


def fortschreiben(
    eintrag: dict[str, Any], rest: float | None, heute: date, max_feld: object, pflege: Pflege
) -> dict[str, Any]:
    """Den gespeicherten Stand einer Pflege um einen Messwert ergänzen; liefert einen neuen Eintrag."""
    if rest is None:
        return dict(eintrag)
    if pflege.weise == SEIT_SERVICE:
        neu = dict(eintrag)
        if zurueckgesetzt(zahl(eintrag.get("rest")), rest):
            tag = heute.isoformat()
            neu["zuletzt"] = tag
            neu["erledigt"] = erledigt_ergaenzen(eintrag.get("erledigt") or [], tag, "sprung")
    elif pflege.weise == SELBST:
        neu = _selbst_fortschreiben(eintrag, rest, heute)
    else:
        neu = _zaehler_fortschreiben(eintrag, rest, heute, max_feld, pflege)
    return neu | {"rest": rest}


def ablaufstand(eintrag: dict[str, Any], rest: float, bh: float) -> float | None:
    """Betriebsstunden beim Ablauf des Restzählers, auch wenn er zwischen zwei Abrufen ablief.

    `bh + rest` ist eine Schätzung, spätestens beim ersten Abruf ohne Rest war der Zähler abgelaufen.
    Nach einer langen Lücke und bei gefallenen Betriebsstunden ist der Ablauf unbekannt.
    """
    if rest > 0:
        return bh + rest
    zuvor, ablauf = zahl(eintrag.get("bh")), zahl(eintrag.get("bh_ablauf"))
    if zuvor is None or ablauf is None or bh < zuvor:
        return None
    if ablauf > zuvor and bh - zuvor > ABLAUF_LUECKE_H:
        return None
    return min(ablauf, bh)


def notbetrieb_angaben(pflege: Pflege, eintrag: dict[str, Any]) -> dict[str, Any]:
    """Der drohende Notbetrieb einer abgelaufenen Pflege, mit Betriebsstunden nur bei bekanntem Ablauf."""
    if not eintrag.get("streik"):
        return {}
    bh, ablauf = zahl(eintrag.get("bh")), zahl(eintrag.get("bh_ablauf"))
    if pflege.notbetrieb_nach_h is None or bh is None or ablauf is None:
        return {"notbetrieb": True}
    stunden = pflege.notbetrieb_nach_h - (bh - ablauf)
    return {"notbetrieb": True} | ({"notbetrieb_in_h": stunden} if stunden > 0 else {})


def laufzeit_rest(eintrag: dict[str, Any]) -> float | None:
    """Der Rest samt der Laufzeit über das Intervall hinaus; dann ist er negativ."""
    rest = zahl(eintrag.get("rest"))
    return None if rest is None else rest - (zahl(eintrag.get("ueber")) or 0.0)


def laufzeit_bekannt_ab(verlauf: dict[str, float]) -> str | None:
    """Der erste Tag, seit dem die Laufzeit lückenlos gezählt ist.

    Ein Stand von genau null kann eine angehaltene Zählung sein; bis dahin gilt sie als unbekannt.
    """
    null = max((d for d, r in verlauf.items() if r == 0), default="")
    return min((d for d in verlauf if d > null), default=None)


def _setzpunkt(eintrag: dict[str, Any]) -> dict[str, Any] | None:
    """Was den Rest zuletzt bestimmt hat: die jüngste Reinigung oder ein später von Hand gesetzter Rest."""
    gesetzt = eintrag.get("setzpunkt")
    for e in reversed(eintrag.get("erledigt") or []):
        if punkt := e.get("setzpunkt"):
            if gesetzt is None or punkt["gelaufen"] > gesetzt["gelaufen"]:
                return punkt
            # Lief dazwischen nichts, entscheidet der Tag; ältere Stände kennen ihn nicht.
            davor = punkt["gelaufen"] < gesetzt["gelaufen"] or e["tag"] < gesetzt.get("tag", "")
            return gesetzt if davor else punkt
    return gesetzt


def _gelaufen(eintrag: dict[str, Any]) -> float:
    """Die insgesamt gezählten Stunden; sie steigen nur."""
    return max((eintrag.get("gelaufen") or {}).values(), default=0.0)


def _gelaufen_bis(eintrag: dict[str, Any], tag: str) -> float | None:
    """Die Stunden am Ende eines Tages; vor dem ersten gezählten Tag sind sie unbekannt."""
    staende = eintrag.get("gelaufen") or {}
    return max((h for d, h in staende.items() if d <= tag), default=None)


def _mit_setzpunkten(eintrag: dict[str, Any], intervall: object) -> dict[str, Any]:
    """Eine Kopie mit gezählten Stunden und Setzpunkten.

    Fehlen sie oder passen sie nicht zum Rest, stammt der Stand aus einer älteren Fassung;
    dann entstehen sie aus Rest und Verlauf.
    """
    neu, rest = deepcopy(eintrag), laufzeit_rest(eintrag)
    if rest is None:
        return neu
    if punkt := _setzpunkt(neu):
        gerechnet = punkt["rest"] + punkt["gelaufen"] - _gelaufen(neu)
        if math.isclose(gerechnet, rest, abs_tol=0.001):
            return neu
    verlauf, stunden = eintrag.get("verlauf") or {}, 0.0
    ab = laufzeit_bekannt_ab(verlauf)
    tage = sorted(d for d in verlauf if ab is not None and d >= ab)
    neu["gelaufen"] = dict.fromkeys(tage[:1], 0.0)
    for vorher, tag in pairwise(tage):
        stunden += max(verlauf[vorher] - (rest if tag == tage[-1] else verlauf[tag]), 0.0)
        neu["gelaufen"][tag] = round(stunden, 6)
    return _aus_verlauf(neu, rest + _gelaufen(neu), verlauf.get(ab), zahl(intervall))


def _aus_verlauf(
    eintrag: dict[str, Any], gesamt: float, anfang: float | None, voll: float | None
) -> dict[str, Any]:
    """Die Setzpunkte eines älteren Stands; `gesamt` ist der heutige Rest samt aller gezählten Stunden."""
    liste = deepcopy(_erledigt(eintrag))
    bekannt = [e for e in liste if _gelaufen_bis(eintrag, e["tag"]) is not None]
    for e in liste:
        e.pop("setzpunkt", None)
    if voll is None or not bekannt:
        return eintrag | {"setzpunkt": {"rest": gesamt, "gelaufen": 0.0}}
    for e in bekannt:
        bis = _gelaufen_bis(eintrag, e["tag"])
        e["setzpunkt"] = {"rest": gesamt - bis if e is bekannt[-1] else voll, "gelaufen": bis}
    return eintrag | {"erledigt": liste, "setzpunkt": {"rest": anfang, "gelaufen": 0.0}}


def _berechnet(
    eintrag: dict[str, Any], gelaufen: float, heute: date, intervall: object
) -> dict[str, Any]:
    """Rest und Verlauf aus Setzpunkt und gezählten Stunden; das Intervall ist die Obergrenze.

    Ein negativer Rest steht als null da; die Stunden darüber hinaus führt `ueber`, der Verlauf mit Vorzeichen.
    """
    if (punkt := _setzpunkt(eintrag)) is None:
        berechnet = ("rest", "ueber", "verlauf", "gelaufen")
        return {k: v for k, v in eintrag.items() if k not in berechnet}
    rest, voll = round(punkt["rest"] + punkt["gelaufen"] - gelaufen, 6), zahl(intervall)
    if voll is not None and rest > voll:
        punkt["rest"] -= rest - voll
        rest = voll
    grenze = (heute - timedelta(days=VERLAUF_TAGE)).isoformat()
    staende = {**(eintrag.get("gelaufen") or {}), heute.isoformat(): gelaufen}
    staende = {d: h for d, h in staende.items() if d >= grenze}
    return eintrag | {
        "rest": max(rest, 0.0),
        "ueber": max(-rest, 0.0),
        "hoechst": voll,
        "gelaufen": staende,
        "verlauf": {d: round(rest + gelaufen - h, 6) for d, h in staende.items()},
    }


def laufzeit_abziehen(
    eintrag: dict[str, Any], stunden: float, heute: date, intervall: object
) -> dict[str, Any]:
    """Gezählte Laufzeit vom Rest abziehen, auch über null hinaus; ohne gesetzten Rest zählt nichts."""
    if laufzeit_rest(eintrag) is None:
        return dict(eintrag)
    neu = _mit_setzpunkten(eintrag, intervall)
    return _berechnet(neu, round(_gelaufen(neu) + stunden, 6), heute, intervall)


def laufzeit_gesetzt(
    eintrag: dict[str, Any], rest: float, heute: date, intervall: object
) -> dict[str, Any]:
    """Ein von Hand gesetzter Rest gilt, auch wenn danach eine Erledigung davor gelöscht wird."""
    neu = _mit_setzpunkten(eintrag, intervall)
    for e in neu.get("erledigt") or []:
        e.pop("setzpunkt", None)
    neu["setzpunkt"] = {"rest": rest, "gelaufen": _gelaufen(neu), "tag": heute.isoformat()}
    return _berechnet(neu, _gelaufen(neu), heute, intervall)


def laufzeit_erledigt(eintrag: dict[str, Any], heute: date, intervall: object) -> dict[str, Any]:
    """Nach der Reinigung: Rest auf das Intervall, heute als Erledigung über die Taste."""
    return laufzeit_nachgetragen(eintrag, heute, heute, intervall)


def laufzeit_nachgetragen(
    eintrag: dict[str, Any], tag: date, heute: date, intervall: object
) -> dict[str, Any]:
    """Eine Reinigung eintragen; heute wirkt wie die Taste, ein früherer Tag rechnet die Laufzeit seither ab."""
    neu = _mit_setzpunkten(eintrag, intervall)
    neu = _eingetragen(neu, tag, heute, intervall)
    return _berechnet(neu, _gelaufen(neu), heute, intervall)


def _eingetragen(
    eintrag: dict[str, Any],
    tag: date,
    heute: date,
    intervall: object,
    bisher: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Die Reinigung mit ihrem Setzpunkt; vor dem bekannten Verlauf behält die jüngste den bisherigen."""
    kennung, voll = tag.isoformat(), zahl(intervall)
    schon_da = tag != heute and erledigung_bekannt(eintrag, kennung)
    neu = zuletzt_gesetzt(eintrag, kennung, "taste" if tag == heute else "nachgetragen")
    bis = _gelaufen(neu) if tag == heute else _gelaufen_bis(neu, kennung)
    if bis is not None and not schon_da:
        punkt = {"rest": voll or 0.0, "gelaufen": bis}
    else:
        punkt = bisher if bis is None and neu["zuletzt"] == kennung else None
    if punkt:
        next(e for e in neu["erledigt"] if e["tag"] == kennung)["setzpunkt"] = punkt
    return neu


def laufzeit_geloescht(
    eintrag: dict[str, Any], tag: str, heute: date, intervall: object
) -> dict[str, Any]:
    """Eine Reinigung löschen; der Rest steht danach wie ohne sie."""
    neu = erledigung_entfernt(_mit_setzpunkten(eintrag, intervall), tag)
    return _berechnet(neu, _gelaufen(neu), heute, intervall)


def laufzeit_geaendert(
    eintrag: dict[str, Any], tag: str, neuer_tag: date, heute: date, intervall: object
) -> dict[str, Any]:
    """Einen falschen Tag durch den richtigen ersetzen: löschen und neu eintragen."""
    if tag == neuer_tag.isoformat():
        return dict(eintrag)
    neu = _mit_setzpunkten(eintrag, intervall)
    bisher = next(e.get("setzpunkt") for e in _erledigt(neu) if e["tag"] == tag)
    neu = _eingetragen(erledigung_entfernt(neu, tag), neuer_tag, heute, intervall, bisher)
    return _berechnet(neu, _gelaufen(neu), heute, intervall)


def _termin(
    art: str, datum: date, heute: date, bald: int, angaben: dict[str, Any], stufe: str
) -> form.Befund:
    tage = (datum - heute).days
    status = form.status_aus(stufe, tage < bald)
    angaben = angaben | {"datum": datum.isoformat()}
    return form.Befund(art, status, float(tage), "d", stufe, angaben)


def datum_vorschau(
    rest: float,
    rate: float | None,
    heute: date,
    jahr: dict[str, float],
    ruhe: float = RUHE_H_JE_TAG,
) -> tuple[date | None, bool]:
    """Wann der Rest aufgebraucht ist: nach dem Vorjahr, sonst linear; `True`, wenn er ruht."""
    if jahr:
        return vorschau(rest, heute, jahr), False
    if rate is None or rate <= 0 or rate < ruhe:
        return None, True
    tage = math.ceil(max(rest, 0.0) / rate)
    return (heute + timedelta(days=tage) if tage <= VORSCHAU_TAGE else None), False


def _erledigt(eintrag: dict[str, Any]) -> list[dict[str, Any]]:
    """Die Erledigungen; solange die Liste nie gebaut wurde (ohne Recorder), steht das letzte Datum darin."""
    if "erledigt" in eintrag:
        return eintrag["erledigt"] or []
    zuletzt = eintrag.get("zuletzt")
    return [{"tag": zuletzt, "quelle": "uebernommen"}] if zuletzt else []


def _selbst(art: str, eintrag: dict[str, Any], heute: date) -> form.Befund:
    """Wann der Kessel es das nächste Mal selbst erledigt; nie ein Hinweis, niemand muss handeln."""
    rest = zahl(eintrag.get("rest")) or 0.0
    rate, tage = abnahme_je_tag(eintrag.get("verlauf") or {}, heute)
    stufe = form.stufe(tage, **STUFEN)
    angaben = {"rest_kg": rest, "kg_je_tag": rate, "zuletzt": eintrag.get("zuletzt")}
    if eintrag.get("gesperrt"):
        angaben["gesperrt"] = True
        return form.Befund(art, form.UNAUFFAELLIG, None, "d", form.BELASTBAR, angaben)
    if stufe == form.SAMMELT:
        return form.Befund(art, form.SAMMELT, angaben=angaben)
    datum, ruht = datum_vorschau(rest, rate, heute, {})
    if datum is None:
        angaben["ruht" if ruht else "ueber_jahr"] = True
        return form.Befund(art, form.UNAUFFAELLIG, None, "d", stufe, angaben)
    return _termin(art, datum, heute, NIE_BALD, angaben | {"vorjahr": False}, stufe)


def _zaehler(
    art: str, pflege: Pflege, eintrag: dict[str, Any], heute: date, jahr: dict[str, float]
) -> form.Befund:
    rest = zahl(eintrag.get("rest")) or 0.0
    angaben: dict[str, Any] = {
        "rest_h": rest,
        "zuletzt": eintrag.get("zuletzt"),
        "erledigt": _erledigt(eintrag),
    }
    if eintrag.get("abgestellt"):
        # Die Steuerung meldet diese Pflege nicht; ihr Zähler ist dann kein Termin.
        angaben["abgestellt"] = True
        return form.Befund(art, form.UNAUFFAELLIG, None, "d", form.BELASTBAR, angaben)
    if gemeldet := eintrag.get("gemeldet"):
        frist = _monate(date.fromisoformat(gemeldet), pflege.frist_monate or 0)
        angaben["gemeldet"] = gemeldet
        return _termin(art, frist, heute, 10**6, angaben, form.BELASTBAR)
    rate, tage = abnahme_je_tag(eintrag.get("verlauf") or {}, heute)
    stufe = form.stufe(tage, **STUFEN)
    angaben |= {"abnahme_je_tag": rate, "vorjahr": bool(jahr)}
    if pflege.weise == LAUFZEIT:
        # Gezählt nur, solange die Quelle als liefernd galt; die Anzeige nennt das.
        angaben |= {"laufzeit": True, "intervall_h": zahl(eintrag.get("hoechst"))}
        aelter = laufzeit_bekannt_ab(eintrag.get("verlauf") or {})
        angaben["verlauf_ab"] = min(eintrag.get("gelaufen") or {}, default=aelter)
    if eintrag.get("quittiert"):
        # Die Wartung ist eingetragen, der Zähler am Kessel nur noch nicht zurückgesetzt.
        angaben["quittiert"] = True
        return form.Befund(art, form.UNAUFFAELLIG, None, "d", form.BELASTBAR, angaben)
    if rest <= 0:
        angaben |= notbetrieb_angaben(pflege, eintrag)
        # Ein Zähler auf null sinkt nicht weiter; die fehlende Abnahme heißt hier fällig, nicht Ruhe.
        return _termin(art, heute, heute, BALD_TAGE, angaben, form.BELASTBAR)
    if stufe == form.SAMMELT and not jahr:
        return form.Befund(art, form.SAMMELT, angaben=angaben)
    stufe = form.VORLAEUFIG if stufe == form.SAMMELT else stufe
    datum, ruht = datum_vorschau(rest, rate, heute, jahr)
    if datum is None:
        angaben[("ruht" if ruht else "ueber_jahr")] = True
        return form.Befund(art, form.UNAUFFAELLIG, None, "d", stufe, angaben)
    return _termin(art, datum, heute, BALD_TAGE, angaben, stufe)


def befund(
    pflege: Pflege, eintrag: dict[str, Any], heute: date, jahr: dict[str, float] | None = None
) -> form.Befund:
    """Der Befund einer Pflege: Tage bis zur Fälligkeit, das Datum in den Angaben.

    `jahr` sind die Stunden je Kalendertag des Vorjahrs; damit überspringt die Vorschau den Sommer.
    """
    art = f"pflege_{pflege.art}"
    if pflege.weise == EREIGNIS:
        angaben = {"ereignis": True, "erledigt": _erledigt(eintrag)}
        return form.Befund(art, form.UNAUFFAELLIG, stufe=form.BELASTBAR, angaben=angaben)
    if pflege.weise in (ZAEHLER, LAUFZEIT, SELBST):
        if zahl(eintrag.get("rest")) is None:
            return form.fehlt(art, "pflege")
        if pflege.weise == SELBST:
            return _selbst(art, eintrag, heute)
        return _zaehler(art, pflege, eintrag, heute, jahr or {})
    if not (zuletzt := eintrag.get("zuletzt")):
        return form.fehlt(art, "zuletzt")
    intervall = pflege.intervall_tage or 0
    datum = date.fromisoformat(zuletzt) + timedelta(days=intervall)
    angaben = {
        "zuletzt": zuletzt,
        "stunden": zahl(eintrag.get("rest")),
        "erledigt": _erledigt(eintrag),
    }
    return _termin(art, datum, heute, min(BALD_TAGE, intervall // 7), angaben, form.BELASTBAR)


def ohne_verlaengerung(voll: float, korrektur: float) -> float:
    """Das Intervall, mit dem der Kessel vergleicht; nach einer Verkürzung bleibt der kleinere Wert."""
    return voll / max(1.0, 1 + korrektur / 100)


def zusammengelegt(
    eigene: tuple[form.Befund, dict[str, Any]],
    fruehere: tuple[form.Befund, dict[str, Any]],
    anteil: float,
) -> form.Befund:
    """Der Termin der früheren Pflege, wenn der Kessel beim Ablauf ihres Zählers beide meldet.

    Dafür bleibt beim Ablauf weniger als `anteil` des früheren Intervalls übrig.
    """
    (befund_, eintrag), (frueher, stand) = eigene, fruehere
    rest, ablauf, voll = (
        zahl(eintrag.get("rest")),
        zahl(stand.get("rest")),
        zahl(stand.get("hoechst")),
    )
    korrektur, datum = zahl(eintrag.get("korrektur")), frueher.angaben.get("datum")
    if rest is None or ablauf is None or voll is None or korrektur is None or not datum:
        return befund_
    # Bis zur ersten beobachteten Erledigung gilt der größte gesehene Rest.
    intervall = zahl(eintrag.get("intervall")) or ohne_verlaengerung(voll, korrektur)
    if not 0 < rest - ablauf < anteil * intervall:
        return befund_
    angaben = {k: v for k, v in befund_.angaben.items() if k not in ("ueber_jahr", "ruht")}
    angaben |= {"datum": datum, "zugleich": True}
    return replace(frueher, art=befund_.art, angaben=angaben)


def erledigungen(reihe: list[tuple[str, float]], pflege: Pflege, max_feld: object) -> list[str]:
    """Jeder Tag mit erledigter Pflege in einer Stundenreihe `(JJJJ-MM-TT HH, Wert)`."""
    werte = [w for _, w in reihe if zahl(w) is not None]
    if pflege.weise == EREIGNIS:
        return sorted({zeit[:10] for zeit, wert in reihe if (zahl(wert) or 0) > 0})
    hoch = hoechst(max_feld, max(werte) if werte else None)
    tage: list[str] = []
    davor = False
    for (_, alt), (zeit, neu) in pairwise(reihe):
        if pflege.weise == SEIT_SERVICE:
            erledigt = zurueckgesetzt(alt, neu)
        else:
            erledigt = sprung(alt, neu, hoch)
        # Das Mittel der Rücksetzstunde liegt zwischen alt und neu; zwei Sprünge in Folge sind einer.
        if erledigt and not davor:
            tage.append(zeit[:10])
        davor = erledigt
    return sorted(dict.fromkeys(tage))


def erledigt_ergaenzen(liste: list[dict[str, Any]], tag: str, quelle: str) -> list[dict[str, Any]]:
    """Eine Erledigung in die Liste; am selben Tag bleibt die verlässlichere Quelle stehen."""
    rang = QUELLEN_RANG.get(quelle, 0)
    vorhanden = next((e for e in liste if e.get("tag") == tag), None)
    if vorhanden and QUELLEN_RANG.get(vorhanden.get("quelle"), 0) >= rang:
        return [dict(e) for e in liste]
    rest = [dict(e) for e in liste if e.get("tag") != tag]
    rest.append((vorhanden or {}) | {"tag": tag, "quelle": quelle})
    return sorted(rest, key=lambda e: e["tag"])


def zuletzt_gesetzt(eintrag: dict[str, Any], tag: str, quelle: str) -> dict[str, Any]:
    """Eine Erledigung von Hand in die Liste einsortieren; `zuletzt` bleibt der jüngste Tag.

    `quittiert` hält den Tag der erledigten Meldung, bis der Zähler wieder über null steht.
    """
    liste = erledigt_ergaenzen(_erledigt(eintrag), tag, quelle)
    zuletzt, gemeldet = liste[-1]["tag"], eintrag.get("gemeldet")
    neu = dict(eintrag) | {"zuletzt": zuletzt, "gemeldet": gemeldet, "erledigt": liste}
    # Eine Pflege vor der Meldung hat sie nicht erledigt; ihre Frist läuft weiter.
    if gemeldet and zuletzt >= gemeldet:
        neu |= {"gemeldet": None, "quittiert": gemeldet}
    return neu


def erledigung_geaendert(eintrag: dict[str, Any], tag: str, neuer_tag: str) -> dict[str, Any]:
    """Einen falschen Tag durch den richtigen ersetzen, gleich wie weit beide auseinanderliegen."""
    if tag == neuer_tag:
        return dict(eintrag)
    ohne = erledigung_entfernt(dict(eintrag) | {"erledigt": _erledigt(eintrag)}, tag)
    return zuletzt_gesetzt(ohne, neuer_tag, "nachgetragen")


def erledigung_bekannt(eintrag: dict[str, Any], tag: str) -> bool:
    """Steht der Tag in der Liste; ohne gespeicherte Liste zählt das Datum der letzten Pflege."""
    if "erledigt" not in eintrag:
        return eintrag.get("zuletzt") == tag
    return any(e.get("tag") == tag for e in eintrag["erledigt"])


def erledigung_entfernt(eintrag: dict[str, Any], tag: str) -> dict[str, Any]:
    """Eine Erledigung aus der Liste nehmen; `zuletzt` folgt dem jüngsten verbleibenden Tag.

    Liegt der vor einer quittierten Meldung, läuft deren Frist ab dem ursprünglichen Tag weiter.
    """
    liste = [dict(e) for e in eintrag.get("erledigt") or [] if e.get("tag") != tag]
    neu = dict(eintrag) | {"erledigt": liste}
    if liste:
        neu["zuletzt"] = liste[-1]["tag"]
    else:
        neu.pop("zuletzt", None)
    if (quittiert := neu.get("quittiert")) and neu.get("zuletzt", "") < quittiert:
        neu["gemeldet"] = neu.pop("quittiert")
    return neu
