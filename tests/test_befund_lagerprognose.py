"""Lagerprognose: Kennlinie, Jahresgang, Spanne und das frühere Datum, an erfundenen Reihen."""

from __future__ import annotations

from datetime import date, timedelta
import itertools
import math

import pytest

from .conftest import load_standalone

HAEUSER = {
    "normal": (0.004, 0.003),
    "warmwasser": (0.008, 0.0004),
    "ohne_sommer": (0.0, 0.004),
}


@pytest.fixture(scope="module")
def m():
    load_standalone("befund")
    return load_standalone("befund.lagerprognose"), load_standalone("befund.brennstoff")


def aussen(tag: date, versatz: float = 0.0) -> float:
    """Sinus-Jahresgang mit einer Schwankung über fünf Tage."""
    jahr = 9.5 - 9.0 * math.cos(2 * math.pi * (tag.timetuple().tm_yday - 20) / 365)
    return jahr + versatz + 3 * math.sin(tag.toordinal() * 2 * math.pi / 5)


def bedarf(tag: date, haus: str = "normal", versatz: float = 0.0) -> float:
    sockel, zuwachs = HAEUSER[haus]
    return sockel + zuwachs * max(0.0, 15 - aussen(tag, versatz))


def reihen(heute: date, anzahl: int, haus: str = "normal", versatz: float = 0.0):
    tage = [heute - timedelta(days=i) for i in range(anzahl, 0, -1)]
    return (
        {t.isoformat(): bedarf(t, haus, versatz) for t in tage},
        {t.isoformat(): aussen(t, versatz) for t in tage},
    )


def vorrat_bis(heute: date, leer: date, haus: str = "normal") -> float:
    return sum(bedarf(heute + timedelta(days=i), haus) for i in range((leer - heute).days))


def befund(bs, rest: float, verbrauch, at, heute: date):
    lager = {"art": "pellets", "weise": "zaehler", "bestand": rest, "seit": heute.isoformat()}
    return bs.befund(lager, verbrauch, heute, at)


def abstand(b, tag: date) -> int:
    return (date.fromisoformat(b.angaben["datum"]) - tag).days


def test_im_herbst_zaehlt_der_kommende_winter(m):
    heute, leer = date(2026, 10, 1), date(2026, 12, 15)
    verbrauch, at = reihen(heute, 45)
    rest = vorrat_bis(heute, leer)
    assert abs(abstand(befund(m[1], rest, verbrauch, at, heute), leer)) <= 14
    assert befund(m[1], rest, verbrauch, at, heute).angaben["grundlage"] == "aussen"
    # Ohne genug Verlauf bleibt das Mittel der letzten Tage, und das liegt Monate daneben.
    kurz = dict(list(verbrauch.items())[-13:])
    assert abstand(befund(m[1], rest, kurz, at, heute), leer) > 60


@pytest.mark.parametrize("haus", HAEUSER)
@pytest.mark.parametrize("anzahl", [14, 45, 400])
def test_nie_spaeter_als_bisher_und_spanne_umschliesst_das_datum(m, haus, anzahl):
    pflege = load_standalone("befund.pflege")
    for monat in range(1, 13):
        heute = date(2027, monat, 8)
        verbrauch, at = reihen(heute, anzahl, haus)
        mittel, jahr = m[1]._mittel(verbrauch, heute), m[1]._jahr(verbrauch, heute)
        for rest in (0.3, 1.5, 4.0):
            bisher, ruht = pflege.datum_vorschau(rest, mittel, heute, jahr, ruhe=0.0)
            a = befund(m[1], rest, verbrauch, at, heute).angaben
            if ruht:
                assert a["ruht"] is True
                continue
            assert a.get("datum", "9") <= (bisher.isoformat() if bisher else "9")
            assert a.get("frueh", "0") <= a.get("datum", "9") <= a.get("spaet", "9")
            assert not (monat in (5, 6, 7, 8) and "frueh" in a)


def test_kennlinie_findet_sockel_und_zuwachs(m):
    heute = date(2027, 10, 1)
    verbrauch, at = reihen(heute, 400)
    tage = [((heute - date.fromisoformat(t)).days - 1, v, at[t]) for t, v in verbrauch.items()]
    assert m[0].kennlinie(tage) == pytest.approx(HAEUSER["normal"], rel=0.1)


def test_verbrauch_ohne_zuwachs_bei_kaelte_rechnet_wie_bisher(m):
    heute = date(2026, 11, 20)
    _, at = reihen(heute, 120)
    # Je kälter, desto weniger: ein zweiter Wärmeerzeuger übernimmt.
    verbrauch = {t: 0.001 + 0.002 * max(0.0, w + 5) for t, w in at.items()}
    b = befund(m[1], 1.0, verbrauch, at, heute)
    assert b.angaben["datum"]
    assert not {"grundlage", "frueh", "spaet"} & set(b.angaben)


def test_spanne_erst_mit_vierzehn_heiztagen(m):
    heute = date(2026, 11, 1)
    verbrauch, _ = reihen(heute, 28)
    for heiztage, gezeigt in ((13, False), (14, True)):
        at = {t: 5.0 if i < heiztage else 16.0 for i, t in enumerate(reversed(verbrauch))}
        verbrauch = {t: 0.004 + 0.003 * max(0.0, 15 - w) for t, w in at.items()}
        assert ("frueh" in befund(m[1], 1.0, verbrauch, at, heute).angaben) is gezeigt


def test_spaetestens_ueber_ein_jahr_fehlt(m):
    heute = date(2027, 2, 1)
    verbrauch, at = reihen(heute, 45, "ohne_sommer")
    gefunden = [
        a
        for i in range(1, 60)
        if "frueh" in (a := befund(m[1], i / 10, verbrauch, at, heute).angaben)
    ]
    assert gefunden
    p = m[0].prognose(500.0, verbrauch, at, heute)
    assert (p.tage, p.kalt, p.mild) == (None, None, None)


@pytest.mark.parametrize("stufe", [0.01, 0.025])
def test_stufen_des_zaehlers_verschieben_das_datum_kaum(m, stufe):
    heute = date(2026, 10, 15)
    verbrauch, at = reihen(heute, 45)
    summe = alt = 0.0
    grob = {}
    for tag, wert in verbrauch.items():
        summe += wert
        neu = math.floor(summe / stufe) * stufe
        grob[tag], alt = neu - alt, neu
    fein = date.fromisoformat(befund(m[1], 1.5, verbrauch, at, heute).angaben["datum"])
    assert abs(abstand(befund(m[1], 1.5, grob, at, heute), fein)) <= 5


def test_ohne_brauchbaren_aussenwert_gilt_der_jahresgang(m):
    heute = date(2026, 10, 15)
    verbrauch, at = reihen(heute, 45)
    ohne = befund(m[1], 1.5, verbrauch, {}, heute)
    assert ohne.angaben["grundlage"] == "jahresgang"
    warm = befund(m[1], 1.5, verbrauch, dict.fromkeys(at, 22.0), heute)
    assert warm.angaben["datum"] == ohne.angaben["datum"]


def test_jahresgang_ohne_sprung(m):
    tag = date(2027, 1, 1)
    werte = [m[0].jahresgang(tag + timedelta(days=i)) for i in range(800)]
    assert max(abs(a - b) for a, b in itertools.pairwise(werte)) < 0.25
    assert m[0].jahresgang(date(2028, 2, 15)) == 1.5


@pytest.mark.parametrize("monat", [6, 7, 8])
def test_im_sommer_gilt_mit_vorjahr_allein_das_vorjahr(m, monat):
    """Die im Winter gelernte Kennlinie überschätzt den Verbrauch der warmen Monate."""
    _, bs = m
    heute = date(2027, monat, 1)
    verbrauch, at = reihen(heute, 380, "ohne_sommer")
    rest = vorrat_bis(heute, date(2027, 12, 1), "ohne_sommer")
    b = befund(bs, rest, verbrauch, at, heute)
    assert b.angaben["vorjahr"] is True
    assert "grundlage" not in b.angaben
    assert abstand(b, date(2027, 12, 1)) in range(-3, 4)
