"""Wirkung der Automatik: Schreib- gegen Rechenwochen, Brennerstarts und Laufzeit je Gradtag.

Die Wochen sind die Einheit, nicht die Tage: Das Wetter einer Woche hängt zusammen. Die Spanne ist
ein 95-%-Vertrauensbereich; ein Wert erscheint erst, wenn sie die Null ausschließt.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ..automatik.messwoche import BEZUG, HAETTE, SCHREIBT
from . import form
from .kessel import RAUM, deltas

# Mindestens so viele Heiztage mit Gradtag braucht eine Woche, um zu zählen.
WOCHE_MIN_TAGE = 5
GRUPPE_MIN_WOCHEN = 2
BELASTBAR_WOCHEN = 4
AKTIVITAET_WOCHEN = 4
# Zustände der Automatik, in denen sie am Heizkreis eingreift.
EINGRIFFE = ("sonnentag", "nur_ww", "heizpause", "abwesend", "heizkurve")
# 97,5-%-Quantil der t-Verteilung je Freiheitsgrad bis 30; darüber die Reihe in `_t`.
T_QUANTIL = (
    12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042,
)  # fmt: skip


def _t(freiheitsgrade: int) -> float:
    """97,5-%-Quantil; über 30 Freiheitsgrade die Cornish-Fisher-Reihe, genauer als 0,001."""
    if freiheitsgrade <= len(T_QUANTIL):
        return T_QUANTIL[freiheitsgrade - 1]
    z, n = 1.959964, freiheitsgrade
    return (
        z
        + (z**3 + z) / (4 * n)
        + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * n**2)
        + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * n**3)
    )


def woche(tag: str) -> int:
    """Nummer der Woche ab dem Bezugsmontag der Messung."""
    return (date.fromisoformat(tag) - BEZUG).days // 7


def _summen(*teile: dict[str, float]) -> dict[str, float]:
    summe: dict[str, float] = {}
    for teil in teile:
        for schluessel, wert in teil.items():
            summe[schluessel] = summe.get(schluessel, 0.0) + wert
    return summe


def _laengste(*teile: dict[str, float]) -> dict[str, float]:
    """Je Zustand die längste Zeit eines Heizkreises; eine Summe ergäbe Tage mit mehr als 24 h."""
    return {
        z: max(t.get(z, 0.0) for t in teile) for z in dict.fromkeys(k for t in teile for k in t)
    }


def kreistage(tage: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Aus den Tagen eines Heizkreises: Block, Stunden je Eingriff, Unbehagen in K·h, PV."""
    return {
        t["datum"]: {
            "block": t.get("block"),
            "eingriff_h": {
                z: h
                for z, h in _summen(t.get("zustand_h") or {}, t.get("vorgemerkt_h") or {}).items()
                if z in EINGRIFFE and h > 0
            },
            "komfort_kh": t.get("komfort_kh"),
            "pv_kwh": t.get("pv_kwh"),
            "eingriffe": t.get("eingriffe"),
        }
        for t in tage
    }


def zusammenfuehren(*quellen: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Mehrere Heizkreise je Tag: ein Block nur, wenn alle mit Messung denselben tragen."""
    je_tag: dict[str, list[dict[str, Any]]] = {}
    for quelle in quellen:
        for datum, eintrag in quelle.items():
            je_tag.setdefault(datum, []).append(eintrag)
    ergebnis = {}
    for datum, eintraege in je_tag.items():
        bloecke = {e["block"] for e in eintraege if e.get("block") in (SCHREIBT, HAETTE)}
        komfort = [e["komfort_kh"] for e in eintraege if e.get("komfort_kh") is not None]
        pv = [e["pv_kwh"] for e in eintraege if e.get("pv_kwh") is not None]
        zahl = [e["eingriffe"] for e in eintraege if e.get("eingriffe") is not None]
        ergebnis[datum] = {
            "block": bloecke.pop() if len(bloecke) == 1 else None,
            "eingriff_h": _laengste(*(e.get("eingriff_h") or {} for e in eintraege)),
            "komfort_kh": sum(komfort) / len(komfort) if komfort else None,
            "pv_kwh": max(pv) if pv else None,
            "eingriffe": sum(zahl) if zahl else None,
        }
    return ergebnis


def _wochen(tage: list[dict[str, Any]], kreis: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Je Woche mit einem Block: Starts, Betriebsstunden, Gradtage, PV je Tag."""
    gesammelt: dict[int, dict[str, Any]] = {}
    for t, s, h in zip(tage, deltas(tage, "starts"), deltas(tage, "bh"), strict=True):
        k = kreis.get(t["datum"]) or {}
        if k.get("block") is None or s is None or h is None or t.get("at") is None:
            continue
        if not t.get("heiztag") or t["at"] >= RAUM:
            continue
        w = gesammelt.setdefault(
            woche(t["datum"]), {"bloecke": set(), "tage": 0, "s": 0.0, "h": 0.0, "g": 0.0, "pv": []}
        )
        w["bloecke"].add(k["block"])
        w["tage"] += 1
        w["s"] += s
        w["h"] += h
        w["g"] += RAUM - t["at"]
        w["pv"].append(k.get("pv_kwh"))
    return [
        {
            "block": w["bloecke"].pop(),
            "s": w["s"] / w["g"],
            "h": w["h"] / w["g"],
            "g": w["g"],
            "pv": None if None in w["pv"] else sum(w["pv"]) / len(w["pv"]),
        }
        for _, w in sorted(gesammelt.items())
        if len(w["bloecke"]) == 1 and w["tage"] >= WOCHE_MIN_TAGE and w["g"] > 0
    ]


def _loesen(matrix: list[list[float]], rechts: list[float]) -> list[float] | None:
    """Lineares Gleichungssystem nach Gauß; `None`, wenn es keine eindeutige Lösung hat."""
    n = len(rechts)
    a = [[*zeile, r] for zeile, r in zip(matrix, rechts, strict=True)]
    for i in range(n):
        pivot = max(range(i, n), key=lambda z: abs(a[z][i]))
        if abs(a[pivot][i]) < 1e-12:
            return None
        a[i], a[pivot] = a[pivot], a[i]
        for z in range(n):
            if z != i:
                faktor = a[z][i] / a[i][i]
                a[z] = [x - faktor * y for x, y in zip(a[z], a[i], strict=True)]
    return [a[i][n] / a[i][i] for i in range(n)]


def _regression(
    wochen: list[dict[str, Any]], feld: str, mit_pv: bool
) -> tuple[list[float], list[list[float]], int] | None:
    """Gewichtet nach Gradtagen: Koeffizienten, ihre Kovarianz und die Freiheitsgrade."""
    zeilen = [[1.0, float(w["block"] == SCHREIBT)] + ([w["pv"]] if mit_pv else []) for w in wochen]
    gewichte = [w["g"] for w in wochen]
    y = [w[feld] for w in wochen]
    k = len(zeilen[0])
    freiheitsgrade = len(wochen) - k
    if freiheitsgrade < 1:
        return None
    paare = list(zip(gewichte, zeilen, y, strict=True))
    xtx = [[sum(g * z[i] * z[j] for g, z, _ in paare) for j in range(k)] for i in range(k)]
    beta = _loesen(xtx, [sum(g * z[i] * yi for g, z, yi in paare) for i in range(k)])
    inverse = [_loesen(xtx, [float(i == j) for i in range(k)]) for j in range(k)]
    if beta is None or any(spalte is None for spalte in inverse):
        return None
    rest = sum(
        g * (yi - sum(b * x for b, x in zip(beta, z, strict=True))) ** 2 for g, z, yi in paare
    )
    streuung = rest / freiheitsgrade
    kovarianz = [[streuung * inverse[j][i] for j in range(k)] for i in range(k)]  # type: ignore[index]
    return beta, kovarianz, freiheitsgrade


def vergleich(wochen: list[dict[str, Any]], feld: str) -> dict[str, Any] | None:
    """Schreib- gegen Rechenwochen, bereinigt um PV, wo jede Woche PV kennt und die Rechnung trägt.

    Liefert bereinigte Mittel, den Unterschied in Prozent der Rechenwochen und seine 95-%-Spanne.
    """
    haette = [w for w in wochen if w["block"] == HAETTE]
    if min(len(wochen) - len(haette), len(haette)) < GRUPPE_MIN_WOCHEN:
        return None
    mit_pv = all(w["pv"] is not None for w in wochen)
    ergebnis = _regression(wochen, feld, True) if mit_pv else None
    if ergebnis is None:
        mit_pv, ergebnis = False, _regression(wochen, feld, False)
    if ergebnis is None:
        return None
    beta, kovarianz, freiheitsgrade = ergebnis
    pv_mittel = sum(w["pv"] for w in haette) / len(haette) if mit_pv else 0.0
    a = [1.0, 0.0] + ([pv_mittel] if mit_pv else [])
    bezug = sum(x * b for x, b in zip(a, beta, strict=True))
    if bezug <= 0:
        return None
    anteil = beta[1] / bezug
    # Delta-Methode: Die Unsicherheit des Bezugs geht in die Spanne des Quotienten ein.
    gradient = [(float(i == 1) - anteil * x) / bezug for i, x in enumerate(a)]
    varianz = sum(
        gi * kovarianz[i][j] * gj for i, gi in enumerate(gradient) for j, gj in enumerate(gradient)
    )
    breite = _t(freiheitsgrade) * max(varianz, 0.0) ** 0.5
    return {
        "schreibt": round(bezug + beta[1], 3),
        "haette": round(bezug, 3),
        "prozent": round(100 * anteil, 1),
        "spanne": [round(100 * (anteil - breite), 1), round(100 * (anteil + breite), 1)],
        "mit_pv": mit_pv,
    }


def _aktivitaet(kreis: dict[str, dict[str, Any]], heute: date) -> list[list[Any]]:
    """Die letzten Wochen: Montag, Block, Stunden je Eingriff (in Rechenwochen nur vorgemerkt), Eingriffe."""
    zeilen = []
    for n in range(AKTIVITAET_WOCHEN - 1, -1, -1):
        montag = heute - timedelta(days=heute.weekday() + 7 * n)
        tage = [kreis.get((montag + timedelta(days=i)).isoformat()) for i in range(7)]
        tage = [t for t in tage if t]
        if not tage:
            continue
        bloecke = {t.get("block") for t in tage} - {None}
        block = bloecke.pop() if len(bloecke) == 1 else None
        stunden = _summen(*(t["eingriff_h"] for t in tage))
        zahl = [t["eingriffe"] for t in tage if t.get("eingriffe") is not None]
        zeilen.append(
            [
                montag.isoformat(),
                block,
                {z: round(h, 1) for z, h in stunden.items()},
                sum(zahl) if zahl else None,
            ]
        )
    return zeilen


def _komfort(kreis: dict[str, dict[str, Any]]) -> dict[str, float | None]:
    """Unbehagen in K·h je Woche, gemittelt über die Tage je Block."""
    ergebnis: dict[str, float | None] = {}
    for block in (SCHREIBT, HAETTE):
        werte = [
            t["komfort_kh"]
            for t in kreis.values()
            if t.get("block") == block and t.get("komfort_kh") is not None
        ]
        ergebnis[block] = round(7 * sum(werte) / len(werte), 1) if werte else None
    return ergebnis


def attribute(befund: dict[str, Any] | None) -> dict[str, float]:
    """Grenzen der 95-%-Spanne für die Entität; ohne Wert keine."""
    b = befund or {}
    if b.get("art") != "starts" or b.get("wert") is None:
        return {}
    spanne = ((b.get("angaben") or {}).get("starts") or {}).get("spanne")
    if not spanne:
        return {}
    return {"spanne_unten": spanne[0], "spanne_oben": spanne[1]}


def befund(
    tage: list[dict[str, Any]], kreis: dict[str, dict[str, Any]], messung: bool, heute: date
) -> form.Befund:
    """Kennwert „Starts mit Automatik“: Unterschied der Brennerstarts je Gradtag in Prozent."""
    wochen = _wochen(tage, kreis)
    starts = vergleich(wochen, "s")
    angaben = {
        "messung": messung,
        "wochen": {b: sum(w["block"] == b for w in wochen) for b in (SCHREIBT, HAETTE)},
        "aktivitaet": _aktivitaet(kreis, heute),
        "komfort": _komfort(kreis),
        "starts": starts,
        "laufzeit": vergleich(wochen, "h"),
    }
    if starts is None or starts["spanne"][0] <= 0 <= starts["spanne"][1]:
        grund = "wochen" if messung or any(angaben["wochen"].values()) else "messung"
        return form.Befund("starts", form.SAMMELT, angaben=angaben, grund=grund)
    stufe = (
        form.BELASTBAR if min(angaben["wochen"].values()) >= BELASTBAR_WOCHEN else form.VORLAEUFIG
    )
    return form.Befund("starts", form.UNAUFFAELLIG, starts["prozent"], "%", stufe, angaben)
