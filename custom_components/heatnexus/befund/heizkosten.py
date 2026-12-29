"""Heizkosten je Erzeuger und Tag: Wärme und Kosten buchen, je Heute, Monat und Jahr zusammenfassen.

Gebucht wird nur neuer Verbrauch zum Preis seiner Zeit; ein späterer Preis ändert vergangene Tage nicht.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

# So lange bleibt ein Kesseltag offen; Tage ohne Zählerstand füllt die Rechnung nach.
OFFEN_TAGE = 14
# Mehr Zuwachs in einem Schritt bis zu 24 h ist ein Sprung im Zähler; danach wächst die Grenze mit.
SPRUNG_KWH = 500.0
# Unter dieser Wärme wäre ein Preis je kWh Zufall.
MIN_WAERME_KWH = 1.0
# Ab diesem Anteil nennt die Karte beide Pelletpreise.
PREIS_ABWEICHUNG = 0.1

# Nach so langer Pause über Mitternacht hat die Steuerung ihre Tageszähler sicher zurückgesetzt.
LUECKE_S = 2 * 3600
TAG_S = 24 * 3600
# Im Stand: der Beginn der Namen von Stromzählern und der Zeitpunkt der Messung.
STROM, ZEIT = "strom", "zeit"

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
    # Unter diesem Namen steht der Strom im Stand; ein anderer Zähler beginnt neu.
    zaehler: str = STROM
    zeit: datetime | None = None

    @property
    def werte(self) -> dict[str, float]:
        """Die gemeldeten Stände; fehlende bleiben weg."""
        roh = {**self.waerme, self.zaehler: self.strom, "kuehlen": self.kuehlen}
        return {n: float(w) for n, w in roh.items() if w is not None}


def _alter_stand(stand: Mapping[str, float], m: Messung) -> dict[str, float]:
    """Der Vergleichsstand; nach einer langen Lücke über Mitternacht begannen Tageszähler bei 0.

    Der Strom der Lücke gehört zu Wärme, die niemand gesehen hat; diesen Schritt rechnet der COP.
    """
    alt = dict(stand)
    if not (m.taeglich and m.zeit and (seit := stand.get(ZEIT))):
        return alt
    anderer_tag = datetime.fromtimestamp(seit, m.zeit.tzinfo).date() != m.zeit.date()
    if anderer_tag and m.zeit.timestamp() - seit > LUECKE_S:
        alt = {n: 0.0 if n in m.waerme else w for n, w in alt.items() if not n.startswith(STROM)}
    return alt


def _tagesanteile(stand: Mapping[str, float], m: Messung, heute: date) -> dict[str, float]:
    """Welcher Teil des Zuwachses auf welchen Tag fällt; nach einem Ausfall gleichmäßig über die Zeit."""
    seit = stand.get(ZEIT)
    if m.taeglich or not (m.zeit and seit) or m.zeit.timestamp() - seit <= LUECKE_S:
        return {heute.isoformat(): 1.0}
    bis, von = m.zeit.timestamp(), seit
    anteile: dict[str, float] = {}
    while von < bis:
        tag = datetime.fromtimestamp(von, m.zeit.tzinfo).date()
        mitternacht = datetime.combine(tag + timedelta(days=1), time(0), m.zeit.tzinfo)
        ende = min(mitternacht.timestamp(), bis)
        anteile[tag.isoformat()] = (ende - von) / (bis - seit)
        von = ende
    return anteile


def _grenze(stand: Mapping[str, float], m: Messung) -> float:
    """Der größte glaubhafte Zuwachs seit dem letzten Stand; Tageszähler nennen höchstens einen Tag."""
    seit = stand.get(ZEIT)
    if m.taeglich or not (m.zeit and seit):
        return SPRUNG_KWH
    return SPRUNG_KWH * max(1.0, (m.zeit.timestamp() - seit) / TAG_S)


def _zuwachs(stand: Mapping[str, float], m: Messung) -> dict[str, float]:
    """Je Zähler der Zuwachs; springt einer oder fällt ein Gesamtzähler, zählt der ganze Schritt nicht."""
    alt, zuwachs = _alter_stand(stand, m), {}
    for name, neu in m.werte.items():
        if name not in alt:
            continue
        # Fällt ein Tageszähler, ist sein Stand schon neuer Verbrauch.
        zurueck = neu if m.taeglich and name in m.waerme else 0.0
        zuwachs[name] = neu - alt[name] if neu >= alt[name] else zurueck
    gefallen = not m.taeglich and any(w < alt[n] for n, w in m.werte.items() if n in alt)
    if gefallen or any(w > _grenze(stand, m) for w in zuwachs.values()):
        return dict.fromkeys(zuwachs, 0.0)
    return zuwachs


def pumpe_buchen(
    tage: Tage, stand: Mapping[str, float], m: Messung, preis: float | None, heute: date
) -> tuple[Tage, dict[str, float]]:
    """Den Zuwachs seit dem letzten Stand buchen; `preis` in ct/kWh.

    Nach einem Ausfall gilt der Preis der Rückkehr; frühere Preise sind dann nicht bekannt.
    Fehlt Preis oder Strom, bleibt der alte Stand stehen, und der Verbrauch zählt beim nächsten Mal.
    """
    if preis is None or not m.waerme.keys() & m.werte.keys():
        return tage, dict(stand)
    if m.zaehler not in m.werte and not m.cop:
        return tage, dict(stand)
    anteile = _tagesanteile(stand, m, heute)
    zuwachs = _zuwachs(stand, m)
    waerme = sum(zuwachs.get(n, 0.0) for n in m.waerme)
    # Ein neu gewählter Stromzähler hat noch keinen alten Stand; dieser eine Schritt wird gerechnet.
    gerechnet = m.zaehler not in zuwachs
    if not gerechnet:
        strom = zuwachs[m.zaehler]
    elif m.cop:
        strom = waerme / m.cop
    else:
        # Ohne alten Zählerstand und ohne COP ist der Strom dieses Schritts unbekannt, nicht null.
        waerme = strom = 0.0
    werte = {"kwh": waerme, "ct": strom * preis, "kuehlen": zuwachs.get("kuehlen", 0.0)}
    gebucht = {}
    for tag, anteil in anteile.items():
        eintrag = dict(tage.get(tag) or {})
        for name, wert in werte.items():
            eintrag[name] = round(eintrag.get(name, 0.0) + wert * anteil, 4)
        if gerechnet and waerme:
            eintrag["geschaetzt"] = 1.0
        gebucht[tag] = eintrag
    # Der Stand eines ausgefallenen oder anderen Stromzählers entfällt, sonst zählte sein Strom doppelt.
    neu = {n: w for n, w in stand.items() if not n.startswith(STROM)} | m.werte
    if m.zeit:
        neu[ZEIT] = m.zeit.timestamp()
    return tage | gebucht, neu


def brennstoff_buchen(
    tage: Tage,
    verbrauch: Mapping[str, float],
    kwh_je: float,
    ct_je: float | None,
    heute: date,
    menge: str = "menge",
    neu_ansetzen: bool = False,
    ruecknahme: bool = False,
) -> Tage:
    """Neuen Verbrauch buchen; `menge` nennt das Feld, das je Tag festhält, was schon zählt.

    Mit `ruecknahme` kürzt ein kleinerer Verbrauch den Tag anteilig, etwa ein zurückgenommener Sack.

    Verbrauch vor dem ersten Lauf und während einer Pause gehört nicht in die Kosten.
    """
    if ct_je is None:
        return tage
    if not tage:
        tag = heute.isoformat()
        return {tag: {"kwh": 0.0, "ct": 0.0, menge: verbrauch.get(tag, 0.0)}}
    ab = max(min(tage), (heute - timedelta(days=OFFEN_TAGE)).isoformat())
    neu = dict(tage)
    for tag, stand in verbrauch.items():
        if tag < ab:
            continue
        eintrag = neu.get(tag) or {"kwh": 0.0, "ct": 0.0, menge: 0.0}
        if ruecknahme and stand < eintrag.get(menge, 0.0):
            # Anteilig statt zum Preis von jetzt; der kann seit dem Buchen ein anderer sein.
            anteil = stand / eintrag[menge]
            gekuerzt = {n: round(eintrag[n] * anteil, 4) for n in ("kwh", "ct")}
            neu[tag] = eintrag | gekuerzt | {menge: stand}
            continue
        # Rechnet HeatNexus jetzt aus Wärme statt aus dem Zähler, ist der alte Stand nicht vergleichbar.
        zuwachs = 0.0 if neu_ansetzen or menge not in eintrag else stand - eintrag[menge]
        if zuwachs <= 0 and menge in eintrag and not neu_ansetzen:
            continue
        neu[tag] = {
            "kwh": round(eintrag["kwh"] + max(zuwachs, 0.0) * kwh_je, 4),
            "ct": round(eintrag["ct"] + max(zuwachs, 0.0) * ct_je, 4),
            menge: stand,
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
        "geschaetzt": any(e.get("geschaetzt") for e in gewaehlt),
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
        for teil, (angaben, _) in zip(teile, liste, strict=True):
            teil["geschaetzt"] |= bool(angaben.get("geschaetzt"))
        ersten = [min(tage) for _, tage in liste if tage]
        ergebnis[name] = {
            "kosten": round(sum(t["kosten"] for t in teile), 2),
            "erzeuger": teile,
            # Am ersten Tag fehlen die Stunden davor; auch dann nennt die Karte den Beginn.
            "seit": min(ersten) if ersten and min(ersten) >= ab else None,
        }
    return ergebnis
