"""Pufferlage: Schwelle, Abstand und Trend eines Puffers, gemessen an belegten Schaltpunkten."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def p():
    load_standalone("befund")
    return load_standalone("befund.pufferlage")


T0 = datetime(2026, 8, 17, 16, 0)


def verlauf(p, werte, liefernd=False, schritt=5):
    v = p.Verlauf()
    for i, w in enumerate(werte):
        v = p.fortschreiben(v, T0 + timedelta(minutes=schritt * i), w, liefernd)
    return v


def test_anfordernder_puffer_schaltet_bei_soll_minus_halber_hysterese(p):
    # Sollwert 59,5 °C, Hysterese 16 K: die Anforderung kam bei 51,4 °C oben, vorher 51,8 °C.
    vorher = p.Werte(soll=59.5, hysterese=16.0, tpe=51.8, anforderung=False)
    dabei = p.Werte(soll=59.5, hysterese=16.0, tpe=51.4, anforderung=True)
    assert p.schwelle(vorher, liefernd=False) == (51.5, False)
    v = verlauf(p, [vorher])
    assert p.befund(vorher, v, False, 3).wert == pytest.approx(0.3)
    v = verlauf(p, [vorher, dabei])
    befund = p.befund(dabei, v, False, 3)
    assert befund.wert == pytest.approx(-0.1)
    assert befund.angaben["fall"] == "unter"
    assert befund.angaben["anforderung"] is True


def test_liefernder_puffer_ohne_anforderung_nennt_die_schwelle_bei_anforderung(p):
    # 9/57 = 57 °C, Hysterese 17 K: bei einer Anforderung 74 °C Soll, Schwelle 65,5 °C.
    ruhe = p.Werte(soll=0.0, hysterese=17.0, extern=57.0, tpe=66.9)
    assert p.schwelle(ruhe, liefernd=True) == (65.5, True)
    befund = p.befund(ruhe, verlauf(p, [ruhe], True), True, 3)
    assert befund.wert == pytest.approx(1.4)
    assert befund.angaben["bei_anforderung"] is True
    angefordert = p.Werte(soll=74.0, hysterese=17.0, extern=57.0, tpe=65.3)
    assert p.befund(angefordert, verlauf(p, [ruhe, angefordert], True), True, 3).wert == (
        pytest.approx(-0.2)
    )


def test_anfordernder_puffer_ohne_soll_zeigt_nichts(p):
    ruhe = p.Werte(soll=0.0, hysterese=16.0, extern=57.0, tpe=40.0)
    assert p.befund(ruhe, p.Verlauf(), False, 3) is None


def test_sollwert_ohne_schwelle_ueber_null_gilt_als_ohne_anforderung(p):
    rest = p.Werte(soll=1.1, hysterese=17.0, extern=57.0, tpe=60.0)
    assert p.schwelle(rest, liefernd=True) == (65.5, True)
    assert p.befund(rest, p.Verlauf(), False, 3) is None


def test_sollsprung_ueber_die_temperatur_oben_ist_ein_eigener_fall(p):
    vorher = p.Werte(soll=70.0, hysterese=17.0, tpe=63.0)
    nachher = p.Werte(soll=74.0, hysterese=17.0, tpe=63.0)
    v = verlauf(p, [vorher, nachher], True)
    befund = p.befund(nachher, v, True, 3)
    assert befund.wert == pytest.approx(-2.5)
    assert befund.angaben["fall"] == "sollsprung"
    # Fällt die Temperatur danach weiter, bleibt es derselbe Fall, bis sie die Schwelle wieder erreicht.
    weiter = p.Werte(soll=74.0, hysterese=17.0, tpe=62.5)
    v = p.fortschreiben(v, T0 + timedelta(minutes=10), weiter, True)
    assert p.befund(weiter, v, True, 3).angaben["fall"] == "sollsprung"
    v = p.fortschreiben(
        v, T0 + timedelta(minutes=15), p.Werte(soll=74.0, hysterese=17.0, tpe=66.0), True
    )
    assert v.sprung is False


def test_andere_modulfunktion_zeigt_nichts(p):
    w = p.Werte(soll=59.5, hysterese=16.0, tpe=55.0)
    assert p.befund(w, p.Verlauf(), False, 1) is None
    assert p.befund(w, p.Verlauf(), False, 2) is not None
    # Ohne gelesene Modulfunktion ist die Regel nicht belegt.
    assert p.befund(w, p.Verlauf(), False, None) is None


def test_trend_und_minuten_bis_zur_schwelle(p):
    werte = [p.Werte(soll=59.5, hysterese=16.0, tpe=56.0 - 0.5 * i) for i in range(7)]
    v = verlauf(p, werte)
    befund = p.befund(werte[-1], v, False, 3)
    assert befund.angaben["trend"] == pytest.approx(-6.0)
    # 1,5 K über der Schwelle bei −6 K/h: 15 Minuten.
    assert befund.angaben["minuten"] == 15


def test_trend_braucht_drei_werte_ueber_zehn_minuten(p):
    assert p.trend([(T0, 50.0), (T0 + timedelta(minutes=5), 49.0)]) is None
    assert (
        p.trend([(T0, 50.0), (T0 + timedelta(minutes=2), 49.9), (T0 + timedelta(minutes=4), 49.8)])
        is None
    )


def test_ohne_temperatur_oben_fehlt_die_lage(p):
    w = p.Werte(soll=59.5, hysterese=16.0)
    befund = p.befund(w, p.Verlauf(), False, 3)
    assert befund.status == "braucht_daten"
    assert befund.grund == "tpe"


def test_hysterese_setzt_die_schwelle(p):
    # Die halbe Hysterese liegt unter dem Sollwert; ohne gelesene Hysterese gibt es keine Schwelle.
    assert p.schwelle(p.Werte(soll=60.0, hysterese=10.0), liefernd=False) == (55.0, False)
    assert p.schwelle(p.Werte(soll=60.0, hysterese=20.0), liefernd=False) == (50.0, False)
    ohne = p.Werte(soll=60.0, tpe=52.0)
    assert p.schwelle(ohne, liefernd=False) == (None, False)
    assert p.befund(ohne, p.Verlauf(), False, 3) is None
