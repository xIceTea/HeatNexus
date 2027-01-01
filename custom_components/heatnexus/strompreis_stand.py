"""Stand der Karte „Strompreis“: Preise von heute und morgen, Einstufung, Vergleich mit den Pellets.

Preise in ct/kWh, Zeiten in Ortszeit. Die Karte liest nur; an der Anlage ändert sie nichts.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import strompreis, stromtarif
from .befund.pflegeziele import praefix
from .client.gemeinsam import _uhrzeit
from .helpers import get_oid_value
from .preisabruf import MORGEN_AB
from .stromtarif import STUNDE

ART = "strompreis"
KENNUNG = "strom"
HYBRIDMANAGER, WAERMEPUMPEN = 26, (7, 27)
# Am Hybridmanager: `54/0` Kosten Pellets, `54/1` Wärmemenge Pellets (kWh/kg), `54/2` Wirkungsgrad Pelletskessel.
PELLETS = {"kosten": "/54/0/0", "heizwert": "/54/1/0", "wirkungsgrad": "/54/2/0"}
# `50/5` Betriebswahl; nur im Eco-Betrieb (7) vergleicht der Hybridmanager die Kosten.
BETRIEBSWAHL, ECO = "/50/5/0", 7
# `54/7` Zeitprogramm Stromtarife nennt je Schaltpunkt 0 bis 4 für `54/8` Tarif 1 bis `54/12` Tarif 5.
TARIFPROGRAMM = "/54/7/0"
TARIFE = tuple(f"/54/{8 + n}/0" for n in range(5))
# `52/87` Ø COP Heizen heute; im Stillstand meldet die Steuerung 0.
COP_HEUTE = "/52/87/0"
# Ab diesem Anteil am Vergleichspreis nennt die Karte den Abstand des Tarifs an der Steuerung.
TARIF_ABWEICHUNG = 0.1
# Prognosen reichen je nach Quelle bis zu vier Tage voraus.
PROGNOSETAGE = 3
# Die ersten zwei Buchstaben des Wochentags; je nach Baureihe deutsch, englisch oder niederländisch.
WOCHENTAGE = (
    ("mo", "ma"),
    ("di", "tu"),
    ("mi", "we", "wo"),
    ("do", "th"),
    ("fr", "vr"),
    ("sa", "za"),
    ("so", "su", "zo"),
)


@dataclass(frozen=True)
class Anlage:
    """Woran die Karte hängt: Präfix des Hybridmanagers und der Wärmepumpe, soweit vorhanden."""

    hybrid: str | None
    waermepumpe: str | None


def anlage_von(coordinator: Any) -> Anlage | None:
    """Hybridmanager oder Wärmepumpe der Anlage; an einem reinen Kessel gibt es keine Karte."""
    je_fct: dict[int, str] = {}
    ohne_eco = set()
    for b in (getattr(coordinator, "data", None) or {}).get("devices") or []:
        fct, prefix = b.get("fct_type"), praefix(b.get("oid") or "")
        if prefix and fct in (HYBRIDMANAGER, *WAERMEPUMPEN):
            je_fct.setdefault(fct, prefix)
            if b["oid"].endswith(BETRIEBSWAHL) and ECO not in (b.get("allowed") or (ECO,)):
                ohne_eco.add(prefix)
    # Mit einer Elektroheizung statt eines Pelletskessels gibt es nichts zu vergleichen.
    if je_fct.get(HYBRIDMANAGER) in ohne_eco:
        del je_fct[HYBRIDMANAGER]
    if not je_fct:
        return None
    return Anlage(
        je_fct.get(HYBRIDMANAGER), next((je_fct[f] for f in WAERMEPUMPEN if f in je_fct), None)
    )


def abruf(coordinator: Any, options: Mapping[str, Any]) -> set[str]:
    """Was der Vergleich braucht, unabhängig vom gewählten Umfang; ohne Strompreis nichts."""
    anlage = anlage_von(coordinator) if strompreis.eingetragen(options) else None
    if anlage is None or anlage.hybrid is None:
        return set()
    adressen = {f"{anlage.hybrid}{a}" for a in (*PELLETS.values(), *TARIFE)}
    return adressen | ({f"{anlage.waermepumpe}{COP_HEUTE}"} if anlage.waermepumpe else set())


def cop(coordinator: Any, tage: Mapping[str, Mapping[str, Any]], prefix: str) -> float | None:
    """Der COP von heute; steht die Wärmepumpe, der letzte gültige Tageswert."""
    if (heute := get_oid_value(coordinator, COP_HEUTE, prefix)) and heute > 0:
        return heute
    return next(
        (w for t in sorted(tage, reverse=True) if (w := tage[t].get("cop")) and w > 0), None
    )


def pelletpreis(coordinator: Any, prefix: str) -> tuple[float | None, list[str]]:
    """Preis je kWh Wärme aus Pellets in ct und, was dafür fehlt."""
    werte = {n: get_oid_value(coordinator, a, prefix) for n, a in PELLETS.items()}
    if fehlt := [n for n, w in werte.items() if not w or w <= 0]:
        return None, fehlt
    nutzbar = werte["heizwert"] * werte["wirkungsgrad"] / 100  # type: ignore[operator]
    return werte["kosten"] / 1000 / nutzbar * 100, []  # type: ignore[operator]


def tarifnummer(bloecke: Any, jetzt: datetime) -> int | None:
    """Der Tarif, der nach dem Zeitprogramm gerade gilt (0 bis 4); vor dem ersten Schaltpunkt der des Vortags."""
    for zurueck in range(8):
        tag = WOCHENTAGE[(jetzt - timedelta(days=zurueck)).weekday()]
        punkte = [
            (_uhrzeit(p.get("time")), p.get("value"))
            for b in bloecke or ()
            if isinstance(b, Mapping)
            and any(str(d).strip().lower()[:2] in tag for d in b.get("weekdays") or ())
            for p in b.get("switchPoints") or ()
            if zurueck or _uhrzeit(p.get("time")) <= jetzt.strftime("%H:%M")
        ]
        if punkte:
            wert = max(punkte)[1]
            return int(wert) if isinstance(wert, int | float) and 0 <= wert < len(TARIFE) else None
    return None


def tarif_jetzt(coordinator: Any, prefix: str, jetzt: datetime) -> dict[str, Any] | None:
    """Nummer und Preis (ct/kWh) des Tarifs, mit dem die Steuerung gerade rechnet."""
    bloecke = ((coordinator.data or {}).get("objects") or {}).get(f"{prefix}{TARIFPROGRAMM}")
    if (nummer := tarifnummer(bloecke, jetzt)) is None:
        return None
    preis = get_oid_value(coordinator, TARIFE[nummer], prefix)
    return {"nummer": nummer + 1, "preis": round(preis * 100, 2)} if preis else None


def _ort(zeit: datetime) -> str:
    return dt_util.as_local(zeit).isoformat()


def fenster(
    stunden: Iterable[stromtarif.Stunde], passt: Callable[[stromtarif.Stunde], bool], ab: datetime
) -> list[list[str]]:
    """Zusammenhängende Stunden, für die `passt` gilt, als Beginn und Ende; vergangene entfallen."""
    laeufe: list[list[datetime]] = []
    for s in stunden:
        if s.beginn + STUNDE <= ab or not passt(s):
            continue
        if laeufe and laeufe[-1][1] == s.beginn:
            laeufe[-1][1] = s.beginn + STUNDE
        else:
            laeufe.append([s.beginn, s.beginn + STUNDE])
    return [[_ort(a), _ort(e)] for a, e in laeufe]


def _tag(stunden: list[stromtarif.Stunde], tag: date) -> list[stromtarif.Stunde]:
    zone = dt_util.get_default_time_zone()
    return stromtarif.tag_vollstaendig(stunden, tag, zone) or []


def _mittel(tag: list[stromtarif.Stunde]) -> float | None:
    return sum(s.preis for s in tag) / len(tag) if tag else None


def tagesmittel(stunden: list[stromtarif.Stunde], jetzt: datetime) -> float | None:
    """Das Mittel des laufenden Tages in ct/kWh; ohne vollständigen Tag `None`."""
    return _mittel(_tag(stunden, dt_util.as_local(jetzt).date()))


def _stufen(tag: list[stromtarif.Stunde]) -> dict[datetime, int]:
    preise = [s.preis for s in tag]
    return {s.beginn: stromtarif.kategorie(s.preis, preise) for s in tag}


def _prognose(stunden: list[stromtarif.Stunde], jetzt: datetime) -> dict[str, Any]:
    """Tage nach morgen mit Mittel und günstigster Stunde; die Börse legt nur den Folgetag fest.

    Vor der Veröffentlichung am frühen Nachmittag ist auch der Folgetag noch eine Prognose.
    """
    ort = dt_util.as_local(jetzt)
    tage = []
    for n in range(2, 2 + PROGNOSETAGE):
        tag = ort.date() + timedelta(days=n)
        if not (preise := _tag(stunden, tag)):
            break
        beste = min(preise, key=lambda s: s.preis)
        mittel = sum(s.preis for s in preise) / len(preise)
        tage.append([tag.isoformat(), round(mittel, 2), _ort(beste.beginn), round(beste.preis, 2)])
    return {"prognose": tage, "morgen_prognose": ort.hour < MORGEN_AB}


def _waermepumpe(
    heute: list[stromtarif.Stunde], morgen: list[stromtarif.Stunde], jetzt: datetime
) -> dict[str, Any]:
    """Günstig, mittel, teuer nach dem Rang im Tag, wie der Energy Pilot rechnet."""
    stufen = _stufen(heute) | _stufen(morgen)
    guenstig = fenster([*heute, *morgen], lambda s: stufen[s.beginn] == stromtarif.GUENSTIG, jetzt)
    beste = min(heute, key=lambda s: s.preis)
    return {
        "stufen": stufen,
        "guenstig": guenstig[:1],
        "beste": {"zeit": _ort(beste.beginn), "preis": round(beste.preis, 2)},
    }


def _vergleich(
    coordinator: Any, anlage: Anlage, tage: Mapping[str, Mapping[str, Any]], jetzt: datetime
) -> dict[str, Any]:
    """Der Strompreis, bei dem Wärmepumpe und Pellets gleich viel kosten, und der Tarif der Steuerung."""
    waermepreis, fehlt = pelletpreis(coordinator, anlage.hybrid or "")
    zahl = cop(coordinator, tage, anlage.waermepumpe) if anlage.waermepumpe else None
    if zahl is None:
        fehlt.append("cop")
    return {
        "gleichstand": round(waermepreis * zahl, 2) if waermepreis and zahl else None,
        "cop": zahl,
        "fehlt": fehlt,
        "tarif": tarif_jetzt(coordinator, anlage.hybrid or "", jetzt),
    }


def stand(
    hass: HomeAssistant,
    options: Mapping[str, Any],
    coordinator: Any,
    tage_von: Callable[[str], Mapping[str, Mapping[str, Any]]],
    jetzt: datetime,
) -> dict[str, Any] | None:
    """Was die Karte zeigt; ohne Strompreis, Hybridmanager oder Wärmepumpe `None`."""
    anlage = anlage_von(coordinator)
    quelle = strompreis.lesen(hass, options, jetzt) if anlage else None
    if anlage is None or quelle is None or (quelle.fest and anlage.hybrid is None):
        return None
    ort = dt_util.as_local(jetzt)
    heute, morgen = (
        _tag(quelle.stunden, ort.date()),
        _tag(quelle.stunden, ort.date() + timedelta(days=1)),
    )
    mittel = _mittel(heute)
    ergebnis: dict[str, Any] = {
        "fest": quelle.fest,
        "hybrid": anlage.hybrid is not None,
        "jetzt": None if quelle.jetzt is None else round(quelle.jetzt, 2),
        "mittel": None if mittel is None else round(mittel, 2),
        **_prognose(quelle.stunden, jetzt),
    }
    stufen: dict[datetime, int] = {}
    if anlage.hybrid:
        ergebnis |= _vergleich(coordinator, anlage, tage_von(anlage.waermepumpe or ""), ort)
        grenze = ergebnis["gleichstand"]
        if grenze is not None:
            ergebnis["guenstig"] = fenster(heute, lambda s: s.preis < grenze, jetzt)
        bezug = quelle.jetzt if quelle.fest else mittel
        if (tarif := ergebnis["tarif"]) and bezug and bezug > 0:
            abstand = tarif["preis"] - bezug
            ergebnis["abstand"] = (
                round(abstand, 2) if abs(abstand) >= bezug * TARIF_ABWEICHUNG else None
            )
    elif heute:
        teil = _waermepumpe(heute, morgen, jetzt)
        stufen = teil.pop("stufen")
        ergebnis |= teil
    for name, tag in (("heute", heute), ("morgen", morgen)):
        ergebnis[name] = [
            [
                _ort(s.beginn),
                round(s.preis, 2),
                stufen.get(s.beginn),
                s.beginn <= jetzt < s.beginn + STUNDE,
            ]
            for s in tag
        ]
    return ergebnis


def befund(ergebnis: Mapping[str, Any]) -> dict[str, Any]:
    """Der Stand als Kennwert der Auswertung, damit ihn „Im Blick“ anheften kann."""
    preis = ergebnis["jetzt"]
    return {
        "art": ART,
        "status": "unauffaellig" if preis is not None else "braucht_daten",
        "wert": preis,
        "einheit": "ct/kWh",
        "stufe": "",
        "angaben": dict(ergebnis),
        "grund": None if preis is not None else "preis",
    }


def abschnitt(befunde: list[dict[str, Any]]) -> dict[str, Any]:
    """Der Abschnitt „Strom“ mit Preis und Heizkosten."""
    return {"art": KENNUNG, "kennung": KENNUNG, "titel": "", "befunde": befunde}
