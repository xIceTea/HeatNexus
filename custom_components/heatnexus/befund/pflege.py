"""Pflege eines Wärmeerzeugers: Termine aus Restzählern, Stunden seit Service oder Kalender."""

from __future__ import annotations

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
# Ab hier ist das `max` eines Datenpunkts sein Wertebereich, kein Intervall.
OHNE_MAX = 65534
BALD_TAGE = 7
NIE_BALD = -(10**6)
STUFEN = {"vorlaeufig": 7, "belastbar": 14}
VORSCHAU_TAGE = 365
# Unter so vielen Tagen Verlauf im letzten Jahr gilt die Vorschau nach Jahreszeit nicht.
JAHR_MIN_TAGE = 300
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
    # Spätestens so viele Monate nach der letzten Erledigung, auch wenn der Zähler noch Rest hat.
    turnus_monate: int | None = None
    # Der Schalter, mit dem die Steuerung diese Meldung an- und abstellt.
    schalter: str | None = None
    # Die Restlaufzeit eines Ereignisses; ihre Langzeitstatistik kennt auch frühere Einsätze.
    restlaufzeit: str | None = None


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


def vorschau(rest: float, heute: date, jahr: dict[str, float]) -> date | None:
    """Der Tag, an dem die Betriebsstunden des Vorjahrs den Rest aufbrauchen; über ein Jahr keiner."""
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
    elif pflege.frist_monate and rest <= 0 and not eintrag.get("gemeldet"):
        neu["gemeldet"] = tag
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


def laufzeit_stand(
    eintrag: dict[str, Any], rest: float, heute: date, intervall: object
) -> dict[str, Any]:
    """Den Rest einer Laufzeitpflege setzen und je Tag merken; das Intervall ist die Obergrenze.

    Ein negativer Rest steht als null da; die Stunden darüber hinaus führt `ueber`, der Verlauf mit Vorzeichen.
    """
    tag, grenze = heute.isoformat(), (heute - timedelta(days=VERLAUF_TAGE)).isoformat()
    if (obergrenze := zahl(intervall)) is not None:
        rest = min(rest, obergrenze)
    verlauf = {**(eintrag.get("verlauf") or {}), tag: rest}
    return dict(eintrag) | {
        "rest": max(rest, 0.0),
        "ueber": max(-rest, 0.0),
        "hoechst": zahl(intervall),
        "verlauf": {d: r for d, r in verlauf.items() if d >= grenze},
    }


def laufzeit_abziehen(
    eintrag: dict[str, Any], stunden: float, heute: date, intervall: object
) -> dict[str, Any]:
    """Gezählte Laufzeit vom Rest abziehen, auch über null hinaus; ohne gesetzten Rest zählt nichts."""
    if (rest := laufzeit_rest(eintrag)) is None:
        return dict(eintrag)
    return laufzeit_stand(eintrag, round(rest - stunden, 6), heute, intervall)


def laufzeit_erledigt(eintrag: dict[str, Any], heute: date, intervall: object) -> dict[str, Any]:
    """Nach der Reinigung: Rest auf das Intervall, heute als Erledigung über die Taste."""
    neu = zuletzt_gesetzt(eintrag, heute.isoformat(), "taste")
    neu = laufzeit_stand(neu, zahl(intervall) or 0.0, heute, intervall)
    return _zuwachs_merken(eintrag, neu, heute.isoformat())


def laufzeit_nachgetragen(
    eintrag: dict[str, Any], tag: date, heute: date, intervall: object
) -> dict[str, Any]:
    """Eine Reinigung eintragen; heute wirkt wie die Taste, ein früherer Tag rechnet die Laufzeit seither ab."""
    if tag == heute:
        return laufzeit_erledigt(eintrag, heute, intervall)
    neu = zuletzt_gesetzt(eintrag, tag.isoformat(), "nachgetragen")
    neu = laufzeit_angleichen(eintrag, neu, heute, intervall)
    return _zuwachs_merken(eintrag, neu, tag.isoformat())


def _mit_zuwachs(eintrag: dict[str, Any], tag: str, zuwachs: float | None) -> dict[str, Any]:
    """Den Eintrag eines Tages mit anderem `zuwachs`; `None` heißt unbekannt."""
    liste = [dict(e) for e in eintrag["erledigt"]]
    for e in liste:
        if e["tag"] == tag:
            e.pop("zuwachs", None)
            if zuwachs is not None:
                e["zuwachs"] = round(zuwachs, 6)
    return eintrag | {"erledigt": liste}


def _zuwachs_merken(alt: dict[str, Any], neu: dict[str, Any], tag: str) -> dict[str, Any]:
    """Am Eintrag merken, um wie viele Stunden er den Rest gehoben hat; das Löschen nimmt sie zurück."""
    danach = next((e["tag"] for e in neu["erledigt"] if e["tag"] > tag), None)
    vorhanden = next((e for e in _erledigt(alt) if e["tag"] == tag), None)
    if danach is not None:
        # Ohne die spätere Reinigung zählt jetzt diese; bei bekannter Laufzeit rechnet der Verlauf.
        ab = laufzeit_bekannt_ab(alt.get("verlauf") or {})
        bekannt = vorhanden is None and ab is not None and tag >= ab
        return _mit_zuwachs(neu, danach, None) if bekannt else neu
    vorher, nachher = laufzeit_rest(alt), laufzeit_rest(neu)
    bisher = 0.0 if vorhanden is None else zahl(vorhanden.get("zuwachs"))
    if vorher is None or nachher is None or bisher is None:
        return neu
    return _mit_zuwachs(neu, tag, bisher + nachher - vorher)


def laufzeit_geloescht(
    eintrag: dict[str, Any], tag: str, heute: date, intervall: object
) -> dict[str, Any]:
    """Eine Reinigung löschen; war es die jüngste, steht der Rest danach wie ohne sie.

    Ältere Einträge kennen ihren `zuwachs` nicht; dann rechnet `laufzeit_angleichen` aus dem Verlauf.
    """
    neu = erledigung_entfernt(eintrag, tag)
    weg = next((e for e in _erledigt(eintrag) if e["tag"] == tag), {})
    zuwachs, rest = zahl(weg.get("zuwachs")), laufzeit_rest(eintrag)
    if danach := next((e for e in neu["erledigt"] if e["tag"] > tag), None):
        # Der Rest vor der nächsten Reinigung enthielt den Zuwachs dieser.
        if zuwachs and (folgender := zahl(danach.get("zuwachs"))) is not None:
            return _mit_zuwachs(neu, danach["tag"], folgender + zuwachs)
        return neu
    if zuwachs is None or rest is None:
        return laufzeit_angleichen(eintrag, neu, heute, intervall)
    # Die Taste hob den Verlauf erst ab ihrem Tag, ein Nachtrag rückte ihn ganz.
    ab = tag if weg["quelle"] == "taste" else ""
    alt = eintrag.get("verlauf") or {}
    verlauf = {d: round(r - zuwachs, 6) if d >= ab else r for d, r in alt.items()}
    return laufzeit_stand(neu | {"verlauf": verlauf}, round(rest - zuwachs, 6), heute, intervall)


def laufzeit_geaendert(
    eintrag: dict[str, Any], tag: str, neuer_tag: date, heute: date, intervall: object
) -> dict[str, Any]:
    """Einen falschen Tag durch den richtigen ersetzen: löschen und neu eintragen."""
    if tag == neuer_tag.isoformat():
        return dict(eintrag)
    ohne = laufzeit_geloescht(eintrag, tag, heute, intervall)
    return laufzeit_nachgetragen(ohne, neuer_tag, heute, intervall)


def laufzeit_gesetzt(
    eintrag: dict[str, Any], rest: float, heute: date, intervall: object
) -> dict[str, Any]:
    """Ein von Hand gesetzter Rest gilt, auch wenn danach eine Erledigung gelöscht wird."""
    neu = laufzeit_stand(eintrag, rest, heute, intervall)
    if "erledigt" in neu:
        neu["erledigt"] = [dict(e) | {"zuwachs": 0.0} for e in neu["erledigt"]]
    return neu


def laufzeit_angleichen(
    alt: dict[str, Any], neu: dict[str, Any], heute: date, intervall: object
) -> dict[str, Any]:
    """Mit einem anderen Tag der letzten Reinigung ist der Rest das Intervall ohne die Laufzeit seither.

    Bleibt der Tag gleich oder ist die Laufzeit seither unbekannt, bleibt auch der Rest.
    """
    verlauf, voll, stand = alt.get("verlauf") or {}, zahl(intervall), laufzeit_rest(alt)
    ab, seit = laufzeit_bekannt_ab(verlauf), neu.get("zuletzt")
    if voll is None or stand is None or ab is None or not seit:
        return neu
    if seit == alt.get("zuletzt") or seit < ab:
        return neu
    staende = [verlauf[d] for d in sorted(verlauf) if d >= seit] + [stand]
    rest = round(voll - sum(max(a - b, 0.0) for a, b in pairwise(staende)), 6)
    # Der Verlauf rückt mit; sonst läse die Abnahme je Tag den neuen Rest als Laufzeit.
    gerueckt = {d: round(r + rest - stand, 6) for d, r in verlauf.items() if d >= ab}
    return laufzeit_stand(neu | {"verlauf": gerueckt}, rest, heute, intervall)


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


def _mit_turnus(
    art: str, pflege: Pflege, eintrag: dict[str, Any], heute: date, nach_zaehler: form.Befund
) -> form.Befund:
    """Der frühere Termin aus Zähler und Kalender; eine gemeldete Wartung behält ihre Frist."""
    abgestellt = bool(eintrag.get("abgestellt"))
    angaben = nach_zaehler.angaben | ({"abgestellt": True} if abgestellt else {})
    if not (zuletzt := eintrag.get("zuletzt")):
        if abgestellt:
            return form.Befund(art, form.BRAUCHT_DATEN, angaben=angaben, grund="zuletzt")
        return replace(nach_zaehler, angaben=angaben | {"ohne_kalender": True})
    if eintrag.get("gemeldet") and not abgestellt:
        return nach_zaehler
    grenze = _monate(date.fromisoformat(zuletzt), pflege.turnus_monate or 0)
    datum = nach_zaehler.angaben.get("datum")
    if datum and datum <= grenze.isoformat() and not abgestellt:
        return nach_zaehler
    angaben = {k: w for k, w in angaben.items() if k not in ("ruht", "ueber_jahr", "gemeldet")}
    angaben["grenze"] = KALENDER
    return _termin(art, grenze, heute, BALD_TAGE, angaben, form.BELASTBAR)


def _zaehler(
    art: str, pflege: Pflege, eintrag: dict[str, Any], heute: date, jahr: dict[str, float]
) -> form.Befund:
    rest = zahl(eintrag.get("rest")) or 0.0
    angaben: dict[str, Any] = {
        "rest_h": rest,
        "zuletzt": eintrag.get("zuletzt"),
        "erledigt": _erledigt(eintrag),
    }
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
        angaben["verlauf_ab"] = laufzeit_bekannt_ab(eintrag.get("verlauf") or {})
    if rest <= 0:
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

    `jahr` sind die Betriebsstunden je Kalendertag des Vorjahrs; damit überspringt die Vorschau den Sommer.
    """
    art = f"pflege_{pflege.art}"
    if pflege.weise == EREIGNIS:
        angaben = {"ereignis": True, "erledigt": _erledigt(eintrag)}
        return form.Befund(art, form.UNAUFFAELLIG, stufe=form.BELASTBAR, angaben=angaben)
    if pflege.weise in (ZAEHLER, LAUFZEIT, SELBST):
        if zahl(eintrag.get("rest")) is None:
            ohne_rest = form.fehlt(art, "pflege")
            if not pflege.turnus_monate or not (
                eintrag.get("zuletzt") or eintrag.get("abgestellt")
            ):
                return ohne_rest
            # Der Kalender braucht nur den Tag der letzten Pflege.
            angaben = {"zuletzt": eintrag.get("zuletzt"), "erledigt": _erledigt(eintrag)}
            return _mit_turnus(art, pflege, eintrag, heute, replace(ohne_rest, angaben=angaben))
        if pflege.weise == SELBST:
            return _selbst(art, eintrag, heute)
        nach_zaehler = _zaehler(art, pflege, eintrag, heute, jahr or {})
        if pflege.turnus_monate:
            return _mit_turnus(art, pflege, eintrag, heute, nach_zaehler)
        return nach_zaehler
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
    """Eine Erledigung von Hand in die Liste einsortieren; `zuletzt` bleibt der jüngste Tag."""
    liste = erledigt_ergaenzen(_erledigt(eintrag), tag, quelle)
    zuletzt, gemeldet = liste[-1]["tag"], eintrag.get("gemeldet")
    # Eine Pflege vor der Meldung hat sie nicht erledigt; ihre Frist läuft weiter.
    offen = gemeldet if gemeldet and zuletzt < gemeldet else None
    return dict(eintrag) | {"zuletzt": zuletzt, "gemeldet": offen, "erledigt": liste}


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
    """Eine Erledigung aus der Liste nehmen; `zuletzt` folgt dem jüngsten verbleibenden Tag."""
    liste = [dict(e) for e in eintrag.get("erledigt") or [] if e.get("tag") != tag]
    neu = dict(eintrag) | {"erledigt": liste}
    if liste:
        neu["zuletzt"] = liste[-1]["tag"]
    else:
        neu.pop("zuletzt", None)
    return neu
