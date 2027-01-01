"""Aus Archiv und Kontext einer Anlage die Abschnitte des Reiters „Auswertung“ bauen."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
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
    waermepumpe_grenzen,
    wirkung,
)
from .archiv import Archiv
from .pflegeziele import Ziel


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
    # Tag der letzten Änderung von `3/21` TA Heizbetrieb; die Heizgrenze zählt erst danach.
    ta_heiz_seit: str | None = None


@dataclass(frozen=True)
class Kessel:
    """Ein Kessel mit Nennleistung und den Zählern seit Inbetriebnahme."""

    kennung: str
    name: str
    nennleistung: float | None = None
    zaehler: tuple[float, float] | None = None
    # Grenze je Start, soweit die Baureihe eine belegt; Einstellungen als (Name, Wert, Einheit).
    taktgrenze_h: float | None = None
    # Kesseltemperatur, die ein Lauf erreichen soll; ohne Herstellerangabe nur die Messung.
    mindest_c: float | None = None
    einstellungen: tuple[tuple[str, float, str], ...] = ()
    # Dasselbe zur Mindesttemperatur des Kessels.
    mindesttemperatur: tuple[tuple[str, float, str], ...] = ()
    # Blockade- und Abbruchzähler als (Adresse, Name).
    zaehlernamen: tuple[tuple[str, str], ...] = ()
    # Der Lauf, der gerade brennt, wie eine Zeile der Laufliste.
    laeuft: list[Any] | None = None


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
    starts_je_stunde: float | None = None
    eheizung_max: float = waermepumpe_grenzen.EHEIZUNG_DAUER_H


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
    `versorgte_wirkung` ihre Tage für die Wirkung der Automatik, `versorgte_at` ihr Tagesmittel außen.
    """

    land: str | None
    heizkreise: list[Kreis] = field(default_factory=list)
    kessel: list[Kessel] = field(default_factory=list)
    waermequelle_extern: bool = False
    versorgte_heiztage: dict[str, bool] = field(default_factory=dict)
    versorgte_wirkung: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Ob an einem Heizkreis dieses Kessels die Messung der Wirkung eingeschaltet ist.
    messung: bool = False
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
    # Die Heizgrenze zählt Stunden; auch ein Tag mit Neustart trägt seine.
    tage = archiv.tage_heizkreis(kreis.kennung, alle=True)
    if not kreis.raeume:
        speicher = form.fehlt("waermespeicher", "raeume")
    elif kreis.modell is None:
        # Das Hausmodell gehört zur Automatik; ohne eingerichteten Heizkreis gibt es keins.
        speicher = form.fehlt("waermespeicher", "automatik")
    else:
        speicher = haus.waermespeicher(kreis.modell, kreis.raum, kreis.aussen_nacht)
    befunde = [
        _als_dict(speicher),
        _als_dict(
            haus.heizgrenze(tage, kreis.ta_heiz, kreis.ta_heiz_seit), eingestellt=kreis.ta_heiz
        ),
    ]
    return {"art": "haus", "kennung": kreis.kennung, "titel": kreis.name, "befunde": befunde}


def _heizkreis(archiv: Archiv, kreis: Kreis, heizgrenze: float | None) -> dict[str, Any]:
    if kreis.raeume:
        stunden = archiv.stunden(kreis.kennung)
        raeume = heizkreis.raeume(stunden, heizgrenze, kreis.raeume)
        naechte = heizkreis.naechte(stunden, kreis.raeume)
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


def wirkungstage(archiv: Archiv, kennungen: list[str]) -> dict[str, dict[str, Any]]:
    """Je Tag Block der Messung, Stunden mit Eingriff, Unbehagen und PV über die Heizkreise."""
    return wirkung.zusammenfuehren(
        *(wirkung.kreistage(archiv.tage_heizkreis(k)) for k in kennungen)
    )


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
    archiv: Archiv,
    k: Kessel,
    kontext: Kontext,
    grenze: float,
    heizgrenze: float | None,
    anlagentage: tuple[dict[str, float], dict[str, bool]],
) -> dict[str, Any]:
    at_je_tag, heiz_je_tag = anlagentage
    eigene = wirkungstage(archiv, [kreis.kennung for kreis in kontext.heizkreise])
    kreis = wirkung.zusammenfuehren(eigene, kontext.versorgte_wirkung)
    tage = [
        t | {"heiztag": heiz_je_tag.get(t["datum"], False)}
        for t in archiv.tage_kessel(k.kennung, at_je_tag)
    ]
    heute = kontext.heute or date.today()
    befunde = [
        _als_dict(
            kessel.laufzeit(tage, k.zaehler, archiv.laeufe(k.kennung), k.taktgrenze_h, k.laeuft),
            einstellungen=[list(e) for e in k.einstellungen] or None,
            zaehlerwochen=kessel.zaehlerwochen(
                archiv.kesselzaehler.get(k.kennung, {}), k.zaehlernamen, heute
            )
            or None,
        ),
        _als_dict(wirkung.befund(tage, kreis, kontext.messung, heute)),
        _als_dict(
            kessel.energie(tage, grenze, heizgrenze, k.nennleistung),
            nennleistung=k.nennleistung,
            rechengrenze=grenze,
        ),
    ]
    laeufe = archiv.laeufe(k.kennung)
    if temperatur := kessel.kesseltemperatur(tage, laeufe, k.mindest_c, heute, k.laeuft):
        gelesen = [list(e) for e in k.mindesttemperatur] or None
        befunde.append(_als_dict(temperatur, einstellungen=gelesen))
    return {"art": "kessel", "kennung": k.kennung, "titel": k.name, "befunde": befunde}


def _pflege(archiv: Archiv, geraet: Pflegegeraet, heute: date) -> dict[str, Any]:
    gefunden: dict[tuple[str, str], tuple[form.Befund, dict[str, Any]]] = {}
    for z in geraet.ziele:
        # Das Vorjahr des Kessels gibt die Jahreszeit vor, im Maß des jeweiligen Zählers.
        jahr = pflege.jahresverlauf(archiv.tage_k.get(z.prefix, {}), heute)
        eintrag = archiv.pflege_eintrag(z.prefix, z.pflege.art)
        if z.nach_menge:
            jahr = pflege.gewichtet(jahr, eintrag.get("je_stunde"))
        befund = pflege.befund(z.pflege, eintrag, heute, jahr)
        if befund.status == form.SAMMELT:
            _, tage = pflege.abnahme_je_tag(eintrag.get("verlauf") or {}, heute)
            stand = form.fortschritt(tage, pflege.STUFEN["vorlaeufig"], "tage")
            befund = replace(befund, fortschritt=stand)
        gefunden[(z.prefix, z.pflege.art)] = (befund, eintrag)
    for z in geraet.ziele:
        regel = z.pflege.zugleich if z.zugleich else None
        if regel and (fruehere := gefunden.get((z.prefix, regel["mit"]))):
            eigene = gefunden[(z.prefix, z.pflege.art)]
            befund = pflege.zusammengelegt(eigene, fruehere, regel["anteil"])
            gefunden[(z.prefix, z.pflege.art)] = (befund, eigene[1])
    befunde = [_als_dict(befund) for befund, _ in gefunden.values()]
    return {"art": "pflege", "kennung": geraet.kennung, "titel": geraet.name, "befunde": befunde}


def _abgas(archiv: Archiv, g: Abgasgeraet, heute: date) -> dict[str, Any]:
    tage = archiv.abgas_tage(g.prefix)
    dt, verlust = abgas.vergleich(
        tage, g.bezug_ab, heute, g.ohne_leistung, g.brennstoff, g.nachgerechnet_bis
    )
    befunde = [_als_dict(dt)] + ([_als_dict(verlust)] if g.mit_o2 else [])
    return {"art": "abgas", "kennung": g.kennung, "titel": g.name, "befunde": befunde}


def _brennstoff(
    archiv: Archiv, g: Brennstoffgeraet, heute: date, at_je_tag: dict[str, float]
) -> dict[str, Any]:
    lager = g.vorgabe | archiv.lager(g.prefix)
    verbrauch = brennstoff.tagesverbrauch(
        lager, archiv.tage_k.get(g.prefix, {}), archiv.zaehler(g.prefix)
    )
    befunde = [_als_dict(brennstoff.befund(lager, verbrauch, heute, at_je_tag))]
    return {"art": "brennstoff", "kennung": g.kennung, "titel": g.name, "befunde": befunde}


def _waermepumpe(archiv: Archiv, g: Waermepumpengeraet, heute: date) -> dict[str, Any]:
    tage = waermepumpe.tagewerte(archiv.wp_tage(g.prefix), g.fct_type)
    # fctType 27 zählt den Strom gesamt; Warmwasser steckt darin, Heizen allein nicht.
    befund = waermepumpe.vergleich(tage, g.bezug_ab, heute, inkl_warmwasser=g.fct_type == 27)
    dauer = waermepumpe_grenzen.befunde(
        archiv.wp_tage(g.prefix), heute, g.starts_je_stunde, g.eheizung_max
    )
    return {
        "art": "waermepumpe",
        "kennung": g.kennung,
        "titel": g.name,
        "befunde": [_als_dict(befund)] + [_als_dict(b) for b in dauer],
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
    gemessen: list[float] = []
    eingestellt: list[float] = []
    for kreis in kontext.heizkreise:
        teil = _haus(archiv, kreis)
        eigene = teil["befunde"][1]["wert"]
        gemessen += [eigene] if eigene is not None else []
        eingestellt += [kreis.ta_heiz] if kreis.ta_heiz is not None else []
        # Solange gesammelt wird, gilt die Einstellung: dort schaltet die Steuerung belegt.
        eigene = eigene if eigene is not None else kreis.ta_heiz
        abschnitte += [teil, _heizkreis(archiv, kreis, eigene)]
    heizgrenze = next(iter(gemessen + eingestellt), None)
    tage = _anlagentage(archiv, kontext)
    abschnitte += [_kessel(archiv, k, kontext, grenze, heizgrenze, tage) for k in kontext.kessel]
    abschnitte += [a for g in kontext.puffer if (a := _puffer(g)) is not None]
    heute = kontext.heute or date.today()
    abschnitte += [_pflege(archiv, g, heute) for g in kontext.pflege if g.ziele]
    abschnitte += [_abgas(archiv, g, heute) for g in kontext.abgas]
    abschnitte += [_brennstoff(archiv, g, heute, tage[0]) for g in kontext.brennstoff]
    abschnitte += [_waermepumpe(archiv, g, heute) for g in kontext.waermepumpe]
    if not kontext.kessel and kontext.waermequelle_extern:
        abschnitte.append({"art": "waermeerzeuger", "kennung": "", "titel": "", "befunde": []})
    return {"lage": _lage(abschnitte, archiv), "abschnitte": abschnitte}
