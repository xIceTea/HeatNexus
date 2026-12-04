"""Aus Archiv und Kontext einer Anlage die Abschnitte des Reiters „Auswertung“ bauen."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

from . import (
    abgas,
    brennstoff,
    form,
    gradtage,
    haus,
    heizkreis,
    kessel,
    pflege,
    pufferlage,
    waermepumpe,
)
from .archiv import Archiv
from .pflegeziele import Ziel

# Ab so vielen Stunden mit Eingriff der Automatik zählt ein Tag als Tag mit Eingriff.
EINGRIFF_H = 2


@dataclass(frozen=True)
class Kreis:
    """Ein Heizkreis mit dem, was die Befunde von außen brauchen."""

    kennung: str
    name: str
    raeume: list[str]
    modell: dict[str, Any] | None = None
    raum: float | None = None
    aussen_nacht: float | None = None
    ta_heiz: float | None = None
    ta_absenk: float | None = None


@dataclass(frozen=True)
class Kessel:
    """Ein Kessel mit Nennleistung und den Zählern seit Inbetriebnahme."""

    kennung: str
    name: str
    nennleistung: float | None = None
    zaehler: tuple[float, float] | None = None


@dataclass(frozen=True)
class Pflegegeraet:
    """Ein Gerät mit Pflegearbeiten; die Kennung ist sein Gerät."""

    kennung: str
    name: str
    ziele: list[Ziel] = field(default_factory=list)


@dataclass(frozen=True)
class Abgasgeraet:
    """Ein Kessel mit Abgaswächter; `bezug_ab` ist der Tag der letzten Reinigung, wenn bekannt."""

    kennung: str
    name: str
    prefix: str
    ohne_leistung: bool
    brennstoff: str
    bezug_ab: str | None
    mit_o2: bool
    nachgerechnet_bis: str | None = None


@dataclass(frozen=True)
class Brennstoffgeraet:
    """Ein Kessel mit Lager; `vorgabe` trägt Art, Weise und Werte der Anlage."""

    kennung: str
    name: str
    prefix: str
    vorgabe: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Waermepumpengeraet:
    """Eine Wärmepumpe; `bezug_ab` ist der Tag der letzten Verdampferreinigung, wenn bekannt."""

    kennung: str
    name: str
    prefix: str
    fct_type: int
    bezug_ab: str | None = None


@dataclass(frozen=True)
class Puffergeraet:
    """Ein Puffer mit seinen Werten; `liefernd`, wenn an derselben Steuerung ein Kessel hängt."""

    kennung: str
    name: str
    werte: pufferlage.Werte
    verlauf: pufferlage.Verlauf
    liefernd: bool = False
    modulfunktion: int | None = None


@dataclass(frozen=True)
class Kontext:
    """Was zur Anlage gehört; ohne Kessel und mit fremder Wärme folgt ein Verweis.

    `versorgte_heiztage` sind die Heiztage der Anlagen ohne eigenen Kessel, die dieser mitheizt;
    `versorgte_eingriffe` ihre Tage mit Eingriff der Automatik, `versorgte_at` ihr Tagesmittel außen.
    """

    land: str | None
    heizkreise: list[Kreis] = field(default_factory=list)
    kessel: list[Kessel] = field(default_factory=list)
    waermequelle_extern: bool = False
    versorgte_heiztage: dict[str, bool] = field(default_factory=dict)
    versorgte_eingriffe: dict[str, bool | None] = field(default_factory=dict)
    versorgte_at: dict[str, float] = field(default_factory=dict)
    pflege: list[Pflegegeraet] = field(default_factory=list)
    heute: date | None = None
    abgas: list[Abgasgeraet] = field(default_factory=list)
    brennstoff: list[Brennstoffgeraet] = field(default_factory=list)
    waermepumpe: list[Waermepumpengeraet] = field(default_factory=list)
    puffer: list[Puffergeraet] = field(default_factory=list)


def _als_dict(befund: form.Befund, **vergleich: Any) -> dict[str, Any]:
    gesetzt = {k: v for k, v in vergleich.items() if v is not None}
    return asdict(befund) | {"vergleich": gesetzt}


def _haus(archiv: Archiv, kreis: Kreis) -> dict[str, Any]:
    tage = archiv.tage_heizkreis(kreis.kennung)
    if not kreis.raeume:
        speicher = form.fehlt("waermespeicher", "raeume")
    elif kreis.modell is None:
        # Das Hausmodell gehört zur Automatik; ohne eingerichteten Heizkreis gibt es keins.
        speicher = form.fehlt("waermespeicher", "automatik")
    else:
        speicher = haus.waermespeicher(kreis.modell, kreis.raum, kreis.aussen_nacht)
    befunde = [
        _als_dict(speicher),
        _als_dict(haus.heizgrenze(tage, kreis.ta_heiz), eingestellt=kreis.ta_heiz),
    ]
    return {"art": "haus", "kennung": kreis.kennung, "titel": kreis.name, "befunde": befunde}


def _heizkreis(archiv: Archiv, kreis: Kreis, heizgrenze: float | None) -> dict[str, Any]:
    if kreis.raeume:
        stunden = archiv.stunden(kreis.kennung)
        raeume = heizkreis.raeume(stunden, heizgrenze, kreis.raeume)
        naechte = heizkreis.naechte(stunden)
    else:
        raeume = form.fehlt("raeume", "raeume")
        naechte = form.fehlt("naechte", "raeume")
    befunde = [
        _als_dict(raeume),
        _als_dict(naechte, ta_absenk=kreis.ta_absenk),
        _als_dict(heizkreis.vorlauf(archiv.tage_heizkreis(kreis.kennung))),
    ]
    return {"art": "heizkreis", "kennung": kreis.kennung, "titel": kreis.name, "befunde": befunde}


def heiztage(archiv: Archiv, kennungen: list[str]) -> dict[str, bool]:
    """Je Tag, ob einer der Heizkreise geheizt hat."""
    heiz_je_tag: dict[str, bool] = {}
    for kennung in kennungen:
        for t in archiv.tage_heizkreis(kennung):
            heiz_je_tag[t["datum"]] = heiz_je_tag.get(t["datum"], False) or haus.heiztag(t)
    return heiz_je_tag


def aussentage(archiv: Archiv, kennungen: list[str]) -> dict[str, float]:
    """Je Tag das Tagesmittel außen; der erste Heizkreis mit Wert zählt."""
    at_je_tag: dict[str, float] = {}
    for kennung in kennungen:
        for t in archiv.tage_heizkreis(kennung):
            if t.get("at") is not None:
                at_je_tag.setdefault(t["datum"], t["at"])
    return at_je_tag


def eingriffstage(archiv: Archiv, kennungen: list[str]) -> dict[str, bool | None]:
    """Je Tag, ob die Automatik an einem Heizkreis mindestens zwei Stunden eingriff; `None` ohne Angabe."""
    tage: dict[str, bool | None] = {}
    for kennung in kennungen:
        for t in archiv.tage_heizkreis(kennung):
            tage[t["datum"]] = _oder(tage.get(t["datum"]), _eingriff(t.get("automatik_h")))
    return tage


def _eingriff(stunden: int | None) -> bool | None:
    return None if stunden is None else stunden >= EINGRIFF_H


def _oder(a: bool | None, b: bool | None) -> bool | None:
    """Wahr, wenn eins wahr ist; unbekannt nur, wenn beide unbekannt sind."""
    if a is None or b is None:
        return b if a is None else a
    return a or b


def _anlagentage(archiv: Archiv, kontext: Kontext) -> tuple[dict[str, float], dict[str, bool]]:
    """Tagesmittel außen und ob an dem Tag ein Heizkreis geheizt hat, auch ein mitversorgter."""
    at_je_tag = aussentage(archiv, [k.kennung for k in kontext.heizkreise])
    # Im Verbund gilt je Tag das kältere Mittel: Ein Fühler im Warmen misst zu hoch, zu tief keiner.
    for datum, at in kontext.versorgte_at.items():
        at_je_tag[datum] = min(at, at_je_tag.get(datum, at))
    heiz_je_tag = heiztage(archiv, [k.kennung for k in kontext.heizkreise])
    for datum, geheizt in kontext.versorgte_heiztage.items():
        heiz_je_tag[datum] = heiz_je_tag.get(datum, False) or geheizt
    return at_je_tag, heiz_je_tag


def _kessel(
    archiv: Archiv, k: Kessel, kontext: Kontext, grenze: float, heizgrenze: float | None
) -> dict[str, Any]:
    at_je_tag, heiz_je_tag = _anlagentage(archiv, kontext)
    eingriffe = eingriffstage(archiv, [kreis.kennung for kreis in kontext.heizkreise])
    for datum, eingriff in kontext.versorgte_eingriffe.items():
        eingriffe[datum] = _oder(eingriffe.get(datum), eingriff)
    tage = [
        t | {"heiztag": heiz_je_tag.get(t["datum"], False), "eingriff": eingriffe.get(t["datum"])}
        for t in archiv.tage_kessel(k.kennung, at_je_tag)
    ]
    befunde = [
        _als_dict(kessel.laufzeit(tage, k.zaehler, archiv.laeufe(k.kennung))),
        _als_dict(kessel.starts(tage)),
        _als_dict(
            kessel.energie(tage, grenze, heizgrenze, k.nennleistung),
            nennleistung=k.nennleistung,
            rechengrenze=grenze,
        ),
    ]
    return {"art": "kessel", "kennung": k.kennung, "titel": k.name, "befunde": befunde}


def _pflege(archiv: Archiv, geraet: Pflegegeraet, heute: date) -> dict[str, Any]:
    befunde = []
    for z in geraet.ziele:
        # Die Pflegezähler laufen mit den Betriebsstunden; ihr Vorjahr gibt die Jahreszeit vor.
        jahr = pflege.jahresverlauf(archiv.tage_k.get(z.prefix, {}), heute)
        eintrag = archiv.pflege_eintrag(z.prefix, z.pflege.art)
        befunde.append(_als_dict(pflege.befund(z.pflege, eintrag, heute, jahr)))
    return {"art": "pflege", "kennung": geraet.kennung, "titel": geraet.name, "befunde": befunde}


def _abgas(archiv: Archiv, g: Abgasgeraet, heute: date) -> dict[str, Any]:
    tage = archiv.abgas_tage(g.prefix)
    dt, verlust = abgas.vergleich(
        tage, g.bezug_ab, heute, g.ohne_leistung, g.brennstoff, g.nachgerechnet_bis
    )
    befunde = [_als_dict(dt)] + ([_als_dict(verlust)] if g.mit_o2 else [])
    return {"art": "abgas", "kennung": g.kennung, "titel": g.name, "befunde": befunde}


def _brennstoff(archiv: Archiv, g: Brennstoffgeraet, heute: date) -> dict[str, Any]:
    lager = g.vorgabe | archiv.lager(g.prefix)
    verbrauch = brennstoff.tagesverbrauch(
        lager, archiv.tage_k.get(g.prefix, {}), archiv.zaehler(g.prefix)
    )
    befunde = [_als_dict(brennstoff.befund(lager, verbrauch, heute))]
    return {"art": "brennstoff", "kennung": g.kennung, "titel": g.name, "befunde": befunde}


def _waermepumpe(archiv: Archiv, g: Waermepumpengeraet, heute: date) -> dict[str, Any]:
    tage = waermepumpe.tagewerte(archiv.wp_tage(g.prefix), g.fct_type)
    # fctType 27 zählt den Strom gesamt; Warmwasser steckt darin, Heizen allein nicht.
    befund = waermepumpe.vergleich(tage, g.bezug_ab, heute, inkl_warmwasser=g.fct_type == 27)
    return {
        "art": "waermepumpe",
        "kennung": g.kennung,
        "titel": g.name,
        "befunde": [_als_dict(befund)],
    }


def _puffer(g: Puffergeraet) -> dict[str, Any] | None:
    befund = pufferlage.befund(g.werte, g.verlauf, g.liefernd, g.modulfunktion)
    if befund is None:
        return None
    return {"art": "puffer", "kennung": g.kennung, "titel": g.name, "befunde": [_als_dict(befund)]}


def _lage(abschnitte: list[dict[str, Any]], archiv: Archiv) -> dict[str, Any]:
    befunde = [b for a in abschnitte for b in a["befunde"]]
    tage = [d for eintraege in archiv.tage_hk.values() for d in eintraege]
    lage: dict[str, Any] = {"befunde": len(befunde), "seit": min(tage) if tage else None}
    for name, status in (
        ("unauffaellig", form.UNAUFFAELLIG),
        ("hinweise", form.HINWEIS),
        ("sammelt", form.SAMMELT),
        ("braucht_daten", form.BRAUCHT_DATEN),
    ):
        lage[name] = sum(b["status"] == status for b in befunde)
    return lage


def anlage(archiv: Archiv, kontext: Kontext) -> dict[str, Any]:
    """Haus und Heizkreis je Heizkreis, danach Kessel oder der Verweis auf den Wärmeerzeuger."""
    grenze = gradtage.rechengrenze(kontext.land)
    abschnitte: list[dict[str, Any]] = []
    heizgrenze = None
    for kreis in kontext.heizkreise:
        teil = _haus(archiv, kreis)
        eigene = teil["befunde"][1]["wert"]
        heizgrenze = heizgrenze if heizgrenze is not None else eigene
        abschnitte += [teil, _heizkreis(archiv, kreis, eigene)]
    abschnitte += [_kessel(archiv, k, kontext, grenze, heizgrenze) for k in kontext.kessel]
    abschnitte += [a for g in kontext.puffer if (a := _puffer(g)) is not None]
    heute = kontext.heute or date.today()
    abschnitte += [_pflege(archiv, g, heute) for g in kontext.pflege if g.ziele]
    abschnitte += [_abgas(archiv, g, heute) for g in kontext.abgas]
    abschnitte += [_brennstoff(archiv, g, heute) for g in kontext.brennstoff]
    abschnitte += [_waermepumpe(archiv, g, heute) for g in kontext.waermepumpe]
    if not kontext.kessel and kontext.waermequelle_extern:
        abschnitte.append({"art": "waermeerzeuger", "kennung": "", "titel": "", "befunde": []})
    return {"lage": _lage(abschnitte, archiv), "abschnitte": abschnitte}
