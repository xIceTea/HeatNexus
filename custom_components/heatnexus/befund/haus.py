"""Befunde zum Haus: ab welcher Außentemperatur geheizt wird und wie lange es Wärme hält."""

from __future__ import annotations

import math
from statistics import median
from typing import Any

from . import form

HEIZTAG_STUNDEN = 2
NACHT_H = 8
# Die Steuerung schaltet an der aktuellen Außentemperatur 1 K unter TA Heizbetrieb ein, 1 K darüber aus.
SCHALTPUNKT_K = 1.0
# So weit darf ein Schaltpunkt danebenliegen: Stundenmittel verschmieren den Moment des Schaltens.
TOLERANZ_K = 1.0
# Je Seite zählt der zweite Wert von außen; eine verirrte Stunde verschiebt ihn nicht.
RANG = 2
# Zustände der Automatik, in denen sie an der Steuerung etwas verändert hat.
AUTOMATIK_EINGRIFFE = ("nur_ww", "sonnentag", "heizpause", "abwesend")
# Freigabe des Hausmodells: Fehler höchstens 0,5 K und höchstens 0,8 × „Raum bleibt“.
FREIGABE_K = 0.5
FREIGABE_ANTEIL = 0.8
# So viele Vergleichstage braucht die Freigabe des Hausmodells (`automatik/hausmodell.FREIGABE_TAGE`).
FREIGABE_VERGLEICHE = 14


def heiztag(tag: dict[str, Any]) -> bool:
    """Ein Tag, an dem der Heizkreis mindestens zwei Stunden ein Vorlauf-Soll hatte."""
    return (tag.get("heizh") or 0) >= HEIZTAG_STUNDEN


def _automatik_tag(tag: dict[str, Any]) -> bool:
    """Ob die Automatik an diesem Tag an der Steuerung etwas verändert hat; ohne Angabe nicht."""
    if (tag.get("automatik_h") or 0) > 0 or (tag.get("eingriffe") or 0) > 0:
        return True
    zustand = tag.get("zustand_h") or {}
    return any(zustand.get(z) for z in AUTOMATIK_EINGRIFFE)


def _seite(ist: float, soll: float) -> float:
    return round(ist - soll, 1)


def _ursache(seite: str, aus: float, soll_heizen: list[float], eingestellt: float) -> str:
    """`raumsoll`, wenn der Kreis zu früh ausschaltet und das bei `1/1` + 1 K geschieht."""
    if seite != "aus" or not soll_heizen or aus >= eingestellt + SCHALTPUNKT_K - TOLERANZ_K:
        return "unbekannt"
    grenze = median(soll_heizen) + SCHALTPUNKT_K
    return "raumsoll" if abs(aus - grenze) <= TOLERANZ_K else "unbekannt"


def heizgrenze(
    tage: list[dict[str, Any]], eingestellt: float | None = None, seit: str | None = None
) -> form.Befund:
    """Wo der Heizkreis ein- und ausschaltet, aus Stunden mit und ohne Heizen.

    Ohne Heizen gibt es Stunden nur oberhalb des Einschaltpunkts, mit Heizen nur unterhalb des
    Ausschaltpunkts. Es zählen Tage nach der letzten Änderung von TA Heizbetrieb ohne Automatik.
    """
    tage = [t for t in tage if (seit is None or t["datum"] > seit) and not _automatik_tag(t)]
    heizt = sorted(
        (h for t in tage for h in (t.get("schalt") or {}).get("heizt", [])), reverse=True
    )
    ruht = sorted(r for t in tage for r in (t.get("schalt") or {}).get("ruht", []))
    zahl = [sum((t.get("schalt") or {}).get("n", [0, 0])[i] for t in tage) for i in (0, 1)]
    angaben: dict[str, Any] = {"n_heizt": zahl[0], "n_ruht": zahl[1]}
    if seit is not None:
        angaben["seit"] = seit
    if len(heizt) < RANG or len(ruht) < RANG or ruht[RANG - 1] >= heizt[RANG - 1][0]:
        return form.Befund("heizgrenze", form.SAMMELT, angaben=angaben, grund="schaltpunkte")
    ein, aus = ruht[RANG - 1], heizt[RANG - 1][0]
    wert = round((ein + aus) / 2, 1)
    angaben |= {"ein": ein, "aus": aus}
    auffaellig = False
    if eingestellt is not None:
        seiten = {
            "ein": _seite(ein, eingestellt - SCHALTPUNKT_K),
            "aus": _seite(aus, eingestellt + SCHALTPUNKT_K),
        }
        seite = max(seiten, key=lambda k: abs(seiten[k]))
        auffaellig = abs(seiten[seite]) > TOLERANZ_K
        angaben |= {"abweichung": round(wert - eingestellt, 1), "seiten": seiten}
        if auffaellig:
            soll_heizen = [h[1] for h in heizt[:RANG]]
            angaben |= {"seite": seite, "ursache": _ursache(seite, aus, soll_heizen, eingestellt)}
    status = form.status_aus(form.BELASTBAR, auffaellig)
    return form.Befund("heizgrenze", status, wert, "°C", form.BELASTBAR, angaben)


def nacht(tau: float, raum: float | None, aussen: float | None) -> dict[str, Any] | None:
    """Raum nach acht Stunden ohne Heizung: T(t) = Ta + (Ti − Ta)·e^(−t/τ)."""
    if raum is None or aussen is None or not tau:
        return None
    nach = aussen + (raum - aussen) * math.exp(-NACHT_H / tau)
    return {"von": raum, "nach": round(nach, 1), "aussen": aussen, "stunden": NACHT_H}


def waermespeicher(
    modell: dict[str, Any] | None, raum: float | None, aussen: float | None
) -> form.Befund:
    """τ aus dem Hausmodell der Automatik, dazu die Nacht ohne Heizung."""
    if not modell:
        return form.fehlt("waermespeicher", "raeume")
    tau = modell.get("auskuehlzeit_h")
    if not tau or modell.get("status") != "aktiv":
        # Ein Wert aus wenigen Vergleichstagen ist nicht belegt; erst die Freigabe zählt.
        stand = modell.get("vergleiche")
        fortschritt = (
            None
            if stand is None
            else form.fortschritt(stand, FREIGABE_VERGLEICHE, "vergleichstage")
        )
        return form.Befund(
            "waermespeicher",
            form.SAMMELT,
            angaben={k: modell.get(k) for k in ("grund", "tage")},
            grund="ungenau" if stand is not None and fortschritt is None else None,
            fortschritt=fortschritt,
        )
    bleibt = modell.get("fehler_bleibt")
    sonne = modell.get("sonne_k_h") or 0
    angaben = {
        "raum": raum,
        "nacht": nacht(tau, raum, aussen),
        "sonne": sonne if sonne > 0 else None,
        "fehler": modell.get("fehler"),
        "ziel": round(min(FREIGABE_K, FREIGABE_ANTEIL * bleibt), 2) if bleibt else FREIGABE_K,
        "vergleiche": modell.get("vergleiche", 0),
        "tage": modell.get("tage", 0),
    }
    return form.Befund(
        "waermespeicher", form.UNAUFFAELLIG, float(tau), "h", form.BELASTBAR, angaben
    )
