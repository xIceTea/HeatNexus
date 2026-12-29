"""Schaltet eine eigene Absenkung den Heizkreis ab, endet sie und beginnt an diesem Tag nicht neu."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from . import test_automatik_ha as ha
from .conftest import load_standalone, requires_ha
from .test_automatik_kurve_ha import _mit_kurve, _programm_fest
from .test_automatik_regel import MORGEN, _vh, lage, modell_absenkung, sonnentag

anlage = ha.anlage
szenario = ha.szenario
VORLAUF_SOLL = f"{ha.PREFIX}/1/2/0"
RAUMSOLL = f"{ha.PREFIX}/1/1/0"
BETRIEBSART = f"{ha.PREFIX}/2/9/0"
RESTZEIT = f"{ha.PREFIX}/2/10/0"
BEENDET = "Heizkreis durch die Absenkung abgeschaltet – Absenkung beendet."
WAR_AUS = "Heizkreis heute durch eine Absenkung abgeschaltet – keine Absenkung."
JETZT = MORGEN + timedelta(hours=1)
# Eigene Vorgabe läuft, die Steuerung hat den Kreis danach abgeschaltet, obwohl es kalt genug ist.
AUS = {
    "jetzt": JETZT,
    "soll": 19.5,
    "betriebsart": 4,
    "restzeit": 120.0,
    "at_steuerung": 12.0,
    "vl_soll": 0.0,
    "kreis_aus_seit": JETZT - timedelta(minutes=40),
}


@pytest.fixture(scope="module")
def m():
    load_standalone("automatik")
    load_standalone("automatik.profile")
    return load_standalone("automatik.regel")


@pytest.fixture(scope="module")
def vh(m):
    return load_standalone("automatik.vorhersage")


@pytest.fixture(scope="module")
def w():
    return load_standalone("automatik.profile").werte("standard")


def arten(e):
    return [a.art for a in e.aktionen]


# --- Sonnentag -----------------------------------------------------------------
@pytest.mark.parametrize("prognose_ok", [True, False])
def test_geht_der_kreis_bei_der_absenkung_aus_endet_sie(m, w, prognose_ok):
    g = sonnentag(m, absenkung_soll=19.5)
    e = m.entscheiden(lage(m, **AUS, prognose_ok=prognose_ok), g, w)
    assert (e.zustand, arten(e)) == (m.Zustand.PROGRAMM, ["absenkung_ende"])
    assert e.begruendung == BEENDET
    assert (e.gedaechtnis.absenkung_art, e.gedaechtnis.sonne_sperre) == (
        None,
        JETZT.date().isoformat(),
    )


def test_an_diesem_tag_beginnt_kein_neuer_sonnentag(m, w):
    heute = JETZT.date().isoformat()
    e = m.entscheiden(lage(m, jetzt=JETZT), m.Gedaechtnis(sonne_sperre=heute), w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())
    assert e.begruendung == WAR_AUS
    gestern = m.Gedaechtnis(sonne_sperre=(JETZT - timedelta(days=1)).date().isoformat())
    assert arten(m.entscheiden(lage(m, jetzt=JETZT), gestern, w)) == ["absenken"]


def test_auch_im_absenkbetrieb_der_steuerung_endet_die_absenkung(m, w):
    """Zählt die Steuerung den abgesenkten Raumsoll als Absenkbetrieb, gilt dort eine tiefere Heizgrenze."""
    g = sonnentag(m, absenkung_soll=19.5)
    e = m.entscheiden(lage(m, **{**AUS, "betriebsart": 2}), g, w)
    assert arten(e) == ["absenkung_ende"]


@pytest.mark.parametrize(
    "felder",
    [
        {"kreis_aus_seit": None, "vl_soll": 28.0},  # heizt weiter
        {"kreis_aus_seit": JETZT - timedelta(minutes=20)},  # noch kein zweiter Abruf
        {"kreis_aus_seit": MORGEN - timedelta(minutes=5)},  # schon vor der Absenkung aus
        {"at_steuerung": 16.5},  # nahe der Heizgrenze
        {"at_steuerung": 13.5, "soll": 14.0},  # nahe dem Raumsoll
        {"at_steuerung": None},
        {"grenze_steuerung": None},
        {"betriebsart": 8},  # Standby Heizgrenze
        {"betriebsart": 3},  # Warmwasserladung
        {"betriebsart": None},
        {"betriebswahl": 6},  # nur Warmwasser gewählt
        {"restzeit": 0.0},  # die Vorgabe gilt an der Steuerung nicht mehr
        {"restzeit": None},
    ],
)
def test_ohne_klaren_grund_laeuft_die_absenkung_weiter(m, w, felder):
    g = sonnentag(m, absenkung_soll=19.5)
    mit = lage(m, **{**AUS, **felder})
    assert m.entscheiden(mit, g, w) == m.entscheiden(replace(mit, kreis_aus_seit=None), g, w)


@pytest.mark.parametrize("art", ["PAUSE", "ABWESEND"])
def test_gewolltes_abschalten_beendet_nichts(m, art):
    g = replace(sonnentag(m, absenkung_soll=19.5), absenkung_art=getattr(m, art))
    assert not m.absenkung_schaltet_ab(lage(m, **AUS), g)


# --- Hausmodell ------------------------------------------------------------------
@pytest.mark.parametrize("mit_vorhersage", [True, False])
def test_die_stufe_des_hausmodells_endet_und_beginnt_heute_nicht_neu(m, w, vh, mit_vorhersage):
    v = _vh(vh, "absenkung") if mit_vorhersage else None
    stand = lage(m, **AUS, vorhersage=v, modell_freigegeben=True)
    e = m.entscheiden(stand, modell_absenkung(m), w)
    assert (arten(e), e.begruendung) == (["absenkung_ende"], BEENDET)
    wieder = lage(m, jetzt=JETZT, vorhersage=v, modell_freigegeben=True)
    assert not m.entscheiden(wieder, e.gedaechtnis, w).aktionen


def test_nach_dem_sonnentag_senkt_auch_das_hausmodell_heute_nicht_ab(m, w, vh):
    ende = m.entscheiden(lage(m, **AUS), sonnentag(m, absenkung_soll=19.5), w)
    v = _vh(vh, "absenkung")
    stand = lage(m, jetzt=JETZT, vorhersage=v, modell_freigegeben=True)
    e = m.entscheiden(stand, ende.gedaechtnis, w)
    assert (e.aktionen, e.begruendung) == ((), WAR_AUS)
    gestern = m.Gedaechtnis(sonne_sperre=(JETZT - timedelta(days=1)).date().isoformat())
    assert arten(m.entscheiden(stand, gestern, w)) == ["absenken"]


def test_die_pause_des_hausmodells_geht_dann_nicht_in_eine_absenkung_ueber(m, w, vh):
    heute = JETZT.date().isoformat()
    g = modell_absenkung(m, absenkung_art=m.PAUSE, absenkung_soll=10.0, sonne_sperre=heute)
    stand = lage(m, jetzt=JETZT, vorhersage=_vh(vh, "absenkung"), modell_freigegeben=True)
    e = m.entscheiden(stand, g, w)
    assert arten(e) == ["absenkung_ende"]
    assert e.gedaechtnis.absenkung_art is None
    assert arten(m.entscheiden(stand, replace(g, sonne_sperre=None), w)) == ["absenken"]


# --- Die Sperre überdauert jeden Wechsel ---------------------------------------------
def test_die_sperre_bleibt_nach_sicherheit_und_nur_warmwasser(m, w):
    heute = JETZT.date().isoformat()
    g = m.Gedaechtnis(sonne_sperre=heute)
    kalt = m.entscheiden(lage(m, jetzt=JETZT, raum=15.0), g, w)
    assert kalt.zustand == m.Zustand.SICHERHEIT
    warm = lage(m, jetzt=JETZT, at=20.0, at_gedaempft=20.0, mittel_heute=20.0, mittel_morgen=20.0)
    hinein = m.entscheiden(warm, g, w)
    assert arten(hinein) == ["nur_ww"]
    zurueck = m._zurueck(warm, hinein.gedaechtnis, "")
    sperren = [e.gedaechtnis.sonne_sperre for e in (kalt, hinein, zurueck)]
    assert sperren == [heute] * 3


@pytest.mark.parametrize("sprache", ["en", "nl"])
@pytest.mark.parametrize(
    "text",
    [
        BEENDET,
        WAR_AUS,
        "Heizkreis durch die Absenkung abgeschaltet – Heizkurve beginnt danach neu.",
    ],
)
def test_die_gruende_kommen_uebersetzt_an(sprache, text):
    uebersetzt = load_standalone("texte").Woerterbuch(sprache).satz(text)
    assert not any(wort in uebersetzt for wort in ("Heizkreis", "Absenkung", "Heizkurve"))


# --- Ablauf in Home Assistant ------------------------------------------------------
def _abgesenkt(sz, soll: str, vorlauf: str) -> None:
    """Die Steuerung zeigt die eigene Vorgabe und den Vorlauf-Soll dazu."""
    sz.oids.update({RAUMSOLL: soll, VORLAUF_SOLL: vorlauf, BETRIEBSART: "4", RESTZEIT: "100"})


async def _laeufe(sz, freezer, minuten: int) -> None:
    for _ in range(minuten // 5):
        freezer.tick(timedelta(minutes=5))
        await sz.laufzeit.auswerten(takt=True)


@requires_ha()
@pytest.mark.parametrize(("vorlauf", "endet"), [("0", True), ("28.0", False), ("5.0", False)])
async def test_der_sonnentag_endet_wenn_der_kreis_ausgeht(szenario, freezer, vorlauf, endet):
    sz = await szenario(ws=False, modus="schalten")
    await sz.takte()
    assert sz.geschrieben == ha.ABSENKUNG
    sz.geschrieben.clear()
    _abgesenkt(sz, "19.5", vorlauf)
    await _laeufe(sz, freezer, 120)
    assert sz.geschrieben == ([ha.ENDE] if endet else [])


@requires_ha()
async def test_waehrend_der_warmwasserladung_zaehlt_ein_leerer_vorlauf_nicht(szenario, freezer):
    sz = await szenario(ws=False, modus="schalten")
    await sz.takte()
    sz.geschrieben.clear()
    _abgesenkt(sz, "19.5", "0")
    sz.oids[BETRIEBSART] = "3"
    await _laeufe(sz, freezer, 60)
    assert (sz.geschrieben, sz.laufzeit._kreis_aus_seit) == ([], None)
    sz.oids[BETRIEBSART] = "4"
    await _laeufe(sz, freezer, 5)
    assert sz.laufzeit._kreis_aus_seit == ha._jetzt()


@requires_ha()
async def test_ein_anderer_heizkreis_beendet_die_absenkung_nicht(szenario, freezer):
    sz = await szenario(ws=False, modus="schalten")
    await sz.takte()
    sz.geschrieben.clear()
    _abgesenkt(sz, "19.5", "34.0")
    fremd = f"{ha.PREFIX[:-1]}{int(ha.PREFIX[-1]) + 1}"
    sz.oids.update({f"{fremd}/1/2/0": "0", f"{fremd}/2/9/0": "4", f"{fremd}/2/10/0": "300"})
    await _laeufe(sz, freezer, 120)
    assert sz.geschrieben == []


@requires_ha()
@pytest.mark.parametrize(("vorlauf", "endet"), [("0", True), ("33.0", False)])
async def test_die_heizkurve_beginnt_neu_wenn_der_kreis_ausgeht(
    hass, szenario, monkeypatch, freezer, vorlauf, endet
):
    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    await sz.laufzeit.auswerten()
    sz.geschrieben.clear()
    _abgesenkt(sz, "20.0", vorlauf)
    await _laeufe(sz, freezer, 40)
    assert sz.geschrieben == ([ha.ENDE] if endet else [])
    assert (sz.laufzeit.kurve.verschiebung == 0.0) is endet
    if endet:
        texte = [eintrag.get("text") for eintrag in sz.protokoll]
        assert "Heizkreis durch die Absenkung abgeschaltet – Heizkurve beginnt danach neu." in texte
