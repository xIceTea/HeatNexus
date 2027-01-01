"""Bewertungen der Automatik: was gemessen wird und was entscheidet."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from .conftest import load_standalone

TZ = timezone(timedelta(hours=2))
MORGEN = datetime(2026, 9, 27, 9, 0, tzinfo=TZ)


@pytest.fixture(scope="module")
def mods():
    load_standalone("automatik")
    p = load_standalone("automatik.profile")
    return p, load_standalone("automatik.regel"), load_standalone("automatik.bewertung")


def lage(r, **felder):
    basis = {
        "jetzt": MORGEN,
        "at": 12.0,
        "at_gedaempft": 11.8,
        "soll": 21.0,
        "raeume": ((21.4, None),),
        "sonnenquote": 78.0,
        "mittel_heute": 12.0,
        "sonnenuntergang": MORGEN.replace(hour=18, minute=55),
        "fruehester_beginn": MORGEN.replace(hour=7, minute=12),
        "betriebswahl": 1,
        "grenze_steuerung": 17.0,
    }
    basis.update(felder)
    return r.Lage(**basis)


def test_sonnentag_traegt_beginn_sonne_und_raeume(mods):
    p, r, b = mods
    liste = b.bewerten(lage(r), r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.SONNENTAG)
    kern = {x.name for x in liste if x.entscheidend}
    assert {"beginn", "sonne", "raeume", "programmwahl"} <= kern
    sonne = next(x for x in liste if x.name == "sonne")
    assert (sonne.wert, sonne.schwelle, sonne.einheit, sonne.erfuellt) == (78.0, 60.0, "%", True)


def test_heizpause_misst_mit_den_schwellen_der_regel(mods):
    p, r, b = mods
    w = p.werte(p.STANDARD)
    stand = lage(r, sonnenquote=70.0, raeume=((20.6, None),))
    liste = {x.name: x for x in b.bewerten(stand, r.Gedaechtnis(), w, r.Zustand.HEIZPAUSE)}
    assert (liste["sonne"].schwelle, liste["sonne"].erfuellt) == (w.sonnenquote + 20.0, False)
    assert (liste["raeume"].schwelle, liste["raeume"].erfuellt) == (-0.5, True)


def test_heizpause_markiert_nur_den_vermerkten_anlass(mods):
    p, r, b = mods
    w = p.werte(p.STANDARD)
    # Gedämpfte AT und Tagesmittel sind erfüllt, die Pause trägt aber die Prognose.
    stand = lage(r, at_gedaempft=19.5, mittel_heute=18.0, at_prognose=(19.0, 19.5))
    liste = b.bewerten(stand, r.Gedaechtnis(), w, r.Zustand.HEIZPAUSE, anlass="at_prognose")
    kern = {x.name for x in liste if x.entscheidend}
    assert "at_prognose" in kern
    assert not {"at_gedaempft", "tagesmittel"} & kern


def test_ohne_vermerk_tragen_alle_erfuellten_anlaesse(mods):
    p, r, b = mods
    w = p.werte(p.STANDARD)
    stand = lage(r, at_gedaempft=19.5, mittel_heute=18.0)
    liste = b.bewerten(stand, r.Gedaechtnis(), w, r.Zustand.HEIZPAUSE)
    assert {"at_gedaempft", "tagesmittel"} <= {x.name for x in liste if x.entscheidend}


def test_im_programm_entscheidet_die_erste_unerfuellte(mods):
    p, r, b = mods
    stand = lage(r, jetzt=MORGEN.replace(hour=5))
    liste = b.bewerten(stand, r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.PROGRAMM)
    assert [x.name for x in liste if x.entscheidend] == ["beginn"]


def test_beginn_nennt_vor_dem_fenster_den_fruehesten_beginn(mods):
    p, r, b = mods
    stand = lage(r, jetzt=MORGEN.replace(hour=5))
    liste = {
        x.name: x
        for x in b.bewerten(stand, r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.PROGRAMM)
    }
    assert (liste["beginn"].erfuellt, liste["beginn"].schwelle) == (False, "07:12")


def test_beginn_nennt_nach_dem_fenster_dessen_ende(mods):
    p, r, b = mods
    stand = lage(r, jetzt=MORGEN.replace(hour=17, minute=9))
    liste = {
        x.name: x
        for x in b.bewerten(stand, r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.PROGRAMM)
    }
    assert (liste["beginn"].erfuellt, liste["beginn"].schwelle) == (False, "16:55")


def test_beginn_nennt_im_fenster_dessen_ende(mods):
    p, r, b = mods
    liste = {
        x.name: x
        for x in b.bewerten(lage(r), r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.PROGRAMM)
    }
    assert (liste["beginn"].erfuellt, liste["beginn"].schwelle) == (True, "16:55")


def test_vorrang_nennt_seine_quelle(mods):
    p, r, b = mods
    stand = lage(r, vorrang_laeuft=True, vorrang_minuten=12.0, vorrang_name="Solaranlage")
    liste = {
        x.name: x
        for x in b.bewerten(stand, r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.PROGRAMM)
    }
    assert (liste["vorrang"].erfuellt, liste["vorrang"].quelle) == (True, "Solaranlage")


def test_kern_liefert_nur_entscheidende_als_dict(mods):
    p, r, b = mods
    liste = b.bewerten(lage(r), r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.SONNENTAG)
    kern = b.kern(liste)
    assert kern
    assert all(e["entscheidend"] for e in kern)


def test_ohne_programm_bewerten_die_raeume_keinen_frostschutz(mods):
    p, r, b = mods
    stand = lage(r, soll=4.9, betriebswahl=6)
    raeume = next(
        x
        for x in b.bewerten(stand, r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.PROGRAMM)
        if x.name == "raeume"
    )
    assert (raeume.wert, raeume.erfuellt) == (None, False)


def test_im_nur_warmwasser_der_automatik_gilt_der_gemerkte_sollwert(mods):
    p, r, b = mods
    g = r.Gedaechtnis(saison=r.NUR_WW, saison_soll=21.0)
    stand = lage(r, soll=4.9, betriebswahl=6)
    raeume = next(
        x for x in b.bewerten(stand, g, p.werte(p.STANDARD), r.Zustand.NUR_WW) if x.name == "raeume"
    )
    assert raeume.wert == 0.4


def test_unbekannte_anwesenheit_in_der_absenkung_steht_nicht_als_anwesend(mods):
    p, r, b = mods
    stand = lage(r, abwesend=None)
    liste = b.bewerten(stand, r.Gedaechtnis(), p.werte("standard"), r.Zustand.ABWESEND, "abwesend")
    abwesend = next(x for x in liste if x.name == "abwesend")
    assert (abwesend.erfuellt, abwesend.entscheidend) == (True, True)


@pytest.mark.parametrize("betriebsart", [2, 0])
def test_ruht_der_kreis_ist_milde_prognose_erfuellt_die_betriebsart_entscheidet(mods, betriebsart):
    p, r, b = mods
    stand = lage(r, at_prognose=(19.5, 19.6), betriebsart=betriebsart)
    liste = b.bewerten(stand, r.Gedaechtnis(), p.werte("standard"), r.Zustand.PROGRAMM)
    assert next(x for x in liste if x.name == "at_prognose").erfuellt
    assert [x.name for x in liste if x.entscheidend] == ["betriebsart"]


# BioWIN: `3/2` TA Absenkbetrieb 20 °C, `3/21` TA Heizbetrieb 17 °C; ein milder Tag trüge die Heizpause.
OHNE_ABSCHALTEN = {
    "at": 19.0,
    "at_steuerung": 19.0,
    "mittel_heute": 18.0,
    "grenze_absenk": 20.0,
    "absenkbetrieb": 18.0,
    "sonnenquote": 20.0,
}


@pytest.mark.parametrize(
    ("felder", "werte"),
    [
        ({}, (19.0, 21.0)),
        # Über der Heizgrenze steht der Kreis im Standby; die Pause hielte er deshalb nicht auf.
        ({"betriebsart": 8}, (19.0, 21.0)),
        ({"absenkbetrieb": 5.0, "grenze_absenk": 5.0}, (None, None)),
    ],
)
def test_bleibt_die_heizpause_nur_am_abschalten_haengen_steht_das_da(mods, felder, werte):
    p, r, b = mods
    w, stand = p.werte(p.STANDARD), lage(r, **{**OHNE_ABSCHALTEN, **felder})
    e = r.entscheiden(stand, r.Gedaechtnis(), w)
    assert (e.zustand, e.aktionen) == (r.Zustand.PROGRAMM, ())
    kern = [x for x in b.bewerten(stand, r.Gedaechtnis(), w, e.zustand) if x.entscheidend]
    assert [(x.name, x.erfuellt) for x in kern] == [("absenkgrenze", False)]
    assert (kern[0].wert, kern[0].schwelle) == werte


@pytest.mark.parametrize(
    "felder",
    [
        {"at_steuerung": 21.5},  # schaltet ab
        {"at": 5.0, "at_steuerung": 5.0, "mittel_heute": 5.0},  # kein Anlass
        {"raeume": ((20.0, None),)},  # zu kalt für eine Pause
        {"modell_freigegeben": True},  # das Hausmodell nennt den Grund selbst
    ],
)
def test_ohne_aussicht_auf_eine_heizpause_fehlt_die_absenkgrenze(mods, felder):
    p, r, b = mods
    stand = lage(r, **{**OHNE_ABSCHALTEN, **felder})
    liste = b.bewerten(stand, r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.PROGRAMM)
    assert "absenkgrenze" not in {x.name for x in liste}


def _entscheidend(b, r, p, stand, zustand, **werte):
    w = replace(p.werte(p.STANDARD), **werte)
    liste = b.bewerten(stand, r.Gedaechtnis(), w, zustand)
    return [x.name for x in liste if x.entscheidend]


def test_nur_warmwasser_nennt_das_tagesmittel_und_die_grenze_der_regel(mods):
    p, r, b = mods
    stand = lage(r, mittel_heute=16.4, mittel_morgen=16.1, vorrang_tage=3)
    liste = b.bewerten(stand, r.Gedaechtnis(), p.werte(p.STANDARD), r.Zustand.NUR_WW)
    mittel = next(x for x in liste if x.name == "tagesmittel")
    assert (mittel.wert, mittel.schwelle, mittel.erfuellt) == (16.1, 16.0, True)


def test_ohne_sonnentag_entscheidet_keine_sonne(mods):
    p, r, b = mods
    stand = lage(r, sonnenquote=20.0)
    assert _entscheidend(b, r, p, stand, r.Zustand.PROGRAMM, sonnentag=True) == ["sonne"]
    assert _entscheidend(b, r, p, stand, r.Zustand.PROGRAMM, sonnentag=False) == []


def test_beim_handeingriff_entscheidet_keine_bedingung(mods):
    p, r, b = mods
    stand = lage(r, sonnenquote=20.0)
    assert _entscheidend(b, r, p, stand, r.Zustand.PAUSIERT) == []


def test_sind_alle_thermostate_aus_entscheidet_die_sonne(mods):
    p, r, b = mods
    stand = lage(r, sonnenquote=20.0, raeume=(), aus=(21.0,))
    assert _entscheidend(b, r, p, stand, r.Zustand.PROGRAMM, sonnentag=True) == ["sonne"]
