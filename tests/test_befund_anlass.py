"""Wer die Wärme eines Brennerlaufs anforderte, je Zeile der belegten Signale."""

from __future__ import annotations

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def m():
    load_standalone("automatik")
    load_standalone("automatik.regel")
    load_standalone("befund")
    return load_standalone("befund.anlass")


def test_der_puffer_fordert_an_und_der_heizkreis_folgt_nur(m):
    """Am Heizkreis steigt `1/7` mit; ohne eigenen Vorlaufsollwert fordert er nichts an."""
    kreis = m.Verbraucher(vorlauf_soll=0.0, betriebsart=2)
    assert m.anlass(3, 77.0, [m.Puffer(brenner=1)], [kreis]) == ("puffer",)


def test_das_puffermodul_ohne_ausgang_nennt_die_betriebsart(m):
    kreis = m.Verbraucher(vorlauf_soll=5.0, ww_ist=50.0, ww_soll=48.0)
    assert m.anlass(3, 70.0, [m.Puffer(betriebsart=13)], [kreis]) == ("puffer",)
    assert m.anlass(3, 70.0, [m.Puffer(betriebsart=2)], [kreis]) == ()


@pytest.mark.parametrize(
    ("kreis", "erwartet"),
    [
        ({"betriebsart": 3}, ("warmwasser",)),
        ({"betriebsart": 2, "ladepumpe": 1}, ()),
        ({"ladepumpe": 1}, ("warmwasser",)),
        ({"ww_ist": 40.0, "ww_soll": 48.0, "ww_hysterese": 5.0}, ("warmwasser",)),
        (
            {"ww_ist": 40.0, "ww_soll": 48.0, "ww_hysterese": 5.0, "vorlauf_soll": 35.0},
            ("warmwasser", "heizkreis"),
        ),
        # Zwischen Einschaltpunkt und Sollwert ist offen, ob eine Ladung läuft.
        ({"ww_ist": 46.0, "ww_soll": 48.0, "ww_hysterese": 5.0, "vorlauf_soll": 35.0}, ()),
        # Ohne gelesene Hysterese gilt die Werkseinstellung.
        ({"ww_ist": 44.0, "ww_soll": 48.0}, ()),
        ({"ww_ist": 42.0, "ww_soll": 48.0}, ("warmwasser",)),
        ({"ww_ist": 50.0, "ww_soll": 48.0, "vorlauf_soll": 35.0}, ("heizkreis",)),
        ({"ww_ist": 50.0, "ww_soll": 48.0, "vorlauf_soll": 5.0}, ()),
        ({"vorlauf_soll": 35.0}, ()),
    ],
)
def test_warmwasser_und_heizkreis(m, kreis, erwartet):
    """Der Heizkreis steht nur da, wenn die Anlage auch das Warmwasser erkennen lässt."""
    assert m.anlass(3, 60.0, [], [m.Verbraucher(**kreis)]) == erwartet


@pytest.mark.parametrize(
    ("zweiter", "erwartet"),
    [({}, ()), ({"betriebsart": 2}, ("heizkreis",)), ({"ww_signal": False}, ("heizkreis",))],
    ids=["warmwasser_offen", "warmwasser_bekannt", "ohne_warmwasser"],
)
def test_ein_kreis_mit_offenem_warmwasser_verhindert_den_heizkreis(m, zweiter, erwartet):
    erster = m.Verbraucher(vorlauf_soll=35.0, betriebsart=2)
    assert m.anlass(3, 60.0, [], [erster, m.Verbraucher(**zweiter)]) == erwartet


@pytest.mark.parametrize(("art", "erwartet"), [(9, "kaminkehrer"), (8, "handbetrieb")])
def test_kaminkehrer_und_handbetrieb_stehen_allein(m, art, erwartet):
    assert m.anlass(art, 0.0, [m.Puffer(brenner=1)], []) == (erwartet,)


def test_ohne_beleg_kein_grund(m):
    laedt = m.Verbraucher(betriebsart=3)
    assert m.anlass(3, 5.0, [m.Puffer(brenner=1)], [laedt]) == ()
    assert m.anlass(3, 60.0, [m.Puffer()], [laedt]) == ()
    assert m.anlass(None, None, [], []) == ()
