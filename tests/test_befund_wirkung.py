"""Wirkung der Automatik: Schreib- gegen Rechenwochen, Wert erst mit belastbarer Spanne."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def w():
    load_standalone("automatik")
    load_standalone("befund")
    return load_standalone("befund.wirkung")


# Ein Montag in einer Schreibwoche der Zählung.
START = date(2026, 1, 12)


def reihe(w, starts_je_woche, pv=None):
    """Je Woche sieben Heiztage mit 10 Gradtagen; der Block folgt dem Kalender."""
    tage, kreis, starts = [], {}, 1000.0
    for n, je_tag in enumerate(starts_je_woche):
        for i in range(7):
            tag = START + timedelta(days=7 * n + i)
            starts += je_tag
            datum = tag.isoformat()
            tage.append(
                {
                    "datum": datum,
                    "starts": starts,
                    "bh": 100.0 + n * 7 + i,
                    "at": 10.0,
                    "heiztag": True,
                }
            )
            kreis[datum] = {
                "block": w.SCHREIBT if n % 2 == 0 else w.HAETTE,
                "eingriff_h": {"sonnentag": 1.0, "heizpause": 2.0},
                "komfort_kh": 0.5 if n % 2 == 0 else 0.4,
                "pv_kwh": None if pv is None else pv[n],
            }
    return tage, kreis


def test_ohne_messung_und_ohne_wochen_nennt_die_messung(w):
    tage, kreis = reihe(w, [5, 6])
    for k in kreis.values():
        k["block"] = None
    befund = w.befund(tage, kreis, False, START + timedelta(days=13))
    assert (befund.status, befund.grund, befund.wert) == ("sammelt", "messung", None)


def test_unterschied_im_rauschen_bleibt_ohne_wert(w):
    tage, kreis = reihe(w, [5, 6, 7, 5, 6, 7])
    befund = w.befund(tage, kreis, True, START + timedelta(days=41))
    assert (befund.status, befund.grund, befund.wert) == ("sammelt", "wochen", None)
    spanne = befund.angaben["starts"]["spanne"]
    assert spanne[0] <= 0 <= spanne[1]


def test_klarer_unterschied_zeigt_wert_und_spanne(w):
    tage, kreis = reihe(w, [4, 6, 4.2, 6.1, 3.9, 5.9, 4.1, 6.0])
    befund = w.befund(tage, kreis, True, START + timedelta(days=55))
    assert befund.status == "unauffaellig"
    assert befund.einheit == "%"
    assert befund.wert == pytest.approx(-32.0, abs=2)
    unten, oben = befund.angaben["starts"]["spanne"]
    assert unten < befund.wert < oben < 0
    assert befund.stufe == "belastbar"
    assert befund.angaben["wochen"] == {"schreibt": 4, "haette": 4}


def test_pv_geht_als_kovariate_ein(w):
    # Die Rechenwochen hatten mehr Sonne; ohne Kovariate sähe die Automatik schlechter aus.
    tage, kreis = reihe(w, [5, 4, 5.1, 4.1, 4.9, 3.9], pv=[0, 10, 0.5, 10.5, 0, 10])
    v = w.vergleich(w._wochen(tage, kreis), "s")
    assert v["mit_pv"] is True


def test_woche_mit_beiden_bloecken_zaehlt_nicht(w):
    tage, kreis = reihe(w, [5, 6, 5, 6])
    kreis[tage[3]["datum"]]["block"] = w.HAETTE
    assert len(w._wochen(tage, kreis)) == 3


def test_aktivitaet_und_komfort_je_block(w):
    tage, kreis = reihe(w, [5, 6])
    befund = w.befund(tage, kreis, True, START + timedelta(days=13))
    assert befund.angaben["aktivitaet"] == [
        [START.isoformat(), "schreibt", {"sonnentag": 7.0, "heizpause": 14.0}, None],
        [
            (START + timedelta(days=7)).isoformat(),
            "haette",
            {"sonnentag": 7.0, "heizpause": 14.0},
            None,
        ],
    ]
    assert befund.angaben["komfort"] == {"schreibt": 3.5, "haette": 2.8}


def test_mehrere_heizkreise_brauchen_denselben_block(w):
    a = {
        "2026-01-05": {
            "block": "schreibt",
            "eingriff_h": {"heizpause": 1.0},
            "komfort_kh": 1.0,
            "pv_kwh": 2.0,
        }
    }
    b = {
        "2026-01-05": {
            "block": "haette",
            "eingriff_h": {"heizpause": 2.0},
            "komfort_kh": None,
            "pv_kwh": 3.0,
        }
    }
    c = {
        "2026-01-05": {
            "block": None,
            "eingriff_h": {"sonnentag": 0.5},
            "komfort_kh": 3.0,
            "pv_kwh": None,
        }
    }
    assert w.zusammenfuehren(a, b)["2026-01-05"]["block"] is None
    tag = w.zusammenfuehren(a, c)["2026-01-05"]
    assert tag == {
        "block": "schreibt",
        "eingriff_h": {"heizpause": 1.0, "sonnentag": 0.5},
        "komfort_kh": 2.0,
        "pv_kwh": 2.0,
        "eingriffe": None,
    }


def test_eingriffe_je_woche_nur_mit_zaehler(w):
    tage, kreis = reihe(w, [5, 6])
    for i, datum in enumerate(sorted(kreis)[:7]):
        kreis[datum]["eingriffe"] = 1 if i % 2 == 0 else 0
    zeilen = w.befund(tage, kreis, True, START + timedelta(days=13)).angaben["aktivitaet"]
    # Die erste Woche zählt vier Eingriffe; die zweite stammt aus einem Archiv ohne Zähler.
    assert [z[3] for z in zeilen] == [4, None]


def test_spanne_als_attribute_nur_mit_wert(w):
    angaben = {"starts": {"spanne": [-40.0, -24.0]}}
    mit = {"art": "starts", "wert": -32.0, "angaben": angaben}
    assert w.attribute(mit) == {"spanne_unten": -40.0, "spanne_oben": -24.0}
    assert w.attribute(mit | {"wert": None}) == {}
    assert w.attribute(mit | {"art": "laufzeit"}) == {}
    assert w.attribute(None) == {}


def wochen(werte, g=70.0, pv=None):
    """Wochen für den Vergleich direkt: `(Block, Starts je Gradtag)` je Woche."""
    return [
        {"block": b, "s": s, "h": s, "g": g, "pv": None if pv is None else pv[i]}
        for i, (b, s) in enumerate(werte)
    ]


def test_wochen_zaehlen_nach_gradtagen(w):
    liste = wochen([("schreibt", 0.8), ("schreibt", 0.8), ("haette", 1.0), ("haette", 1.0)])
    # Eine fast warme Woche mit einem Gradtag zieht das Mittel kaum.
    liste.append({"block": "haette", "s": 3.0, "h": 3.0, "g": 1.0, "pv": None})
    assert w.vergleich(liste, "s")["prozent"] == pytest.approx(-21.1, abs=0.1)


def test_pv_bereinigung_rechnet_die_sonne_heraus(w):
    # Ohne Sonne 1,0 Starts je Gradtag, Schreiben −0,2, je kWh PV −0,02; Rechenwochen sonniger.
    plan = [("schreibt", 0), ("schreibt", 2), ("haette", 9), ("haette", 11), ("schreibt", 1)]
    liste = wochen([(b, 1.0 - 0.2 * (b == "schreibt") - 0.02 * pv) for b, pv in plan])
    for eintrag, (_, pv) in zip(liste, plan, strict=True):
        eintrag["pv"] = float(pv)
    v = w.vergleich(liste, "s")
    # Roh lägen beide Gruppen fast gleich; bereinigt auf die Sonne der Rechenwochen −25 %.
    assert v["mit_pv"] is True
    assert v["prozent"] == pytest.approx(-25.0, abs=0.1)
    assert (v["schreibt"], v["haette"]) == (pytest.approx(0.6), pytest.approx(0.8))


def test_pv_ohne_streuung_rechnet_ohne_pv(w):
    liste = wochen(
        [("schreibt", 0.8), ("schreibt", 0.9), ("haette", 1.0), ("haette", 1.1)], pv=[5.0] * 4
    )
    v = w.vergleich(liste, "s")
    assert v is not None
    assert v["mit_pv"] is False


def test_spanne_traegt_die_unsicherheit_des_bezugs(w):
    s = [0.7, 0.9, 0.8]
    h = [0.9, 1.3, 1.1]
    v = w.vergleich(wochen([("schreibt", x) for x in s] + [("haette", x) for x in h]), "s")
    ms, mh = sum(s) / 3, sum(h) / 3
    rest = sum((x - ms) ** 2 for x in s) + sum((x - mh) ** 2 for x in h)
    s2 = rest / 4
    b1, r = ms - mh, (ms - mh) / mh
    var = (s2 * (1 / 3 + 1 / 3) - 2 * r * (-s2 / 3) + r**2 * s2 / 3) / mh**2
    breite = 2.776 * var**0.5
    assert v["spanne"] == [
        pytest.approx(100 * (r - breite), abs=0.1),
        pytest.approx(100 * (r + breite), abs=0.1),
    ]
    assert b1 < 0


def test_t_quantil_ueber_dreissig_freiheitsgraden(w):
    assert w._t(40) == pytest.approx(2.021, abs=0.001)
    assert w._t(60) == pytest.approx(2.000, abs=0.001)
    assert w._t(120) == pytest.approx(1.980, abs=0.001)


def test_rechenwoche_zaehlt_vorgemerkte_stunden(w):
    tag = {
        "datum": "2026-01-19",
        "zustand_h": {"programm": 24.0},
        "vorgemerkt_h": {"sonnentag": 3.0},
    }
    assert w.kreistage([tag])["2026-01-19"]["eingriff_h"] == {"sonnentag": 3.0}


def test_attribute_anderer_befunde_mit_zahl_unter_starts(w):
    """Andere Kennwerte führen unter ``angaben.starts`` eine Zahl."""
    anderer = {"art": "laufzeit", "wert": 42.0, "angaben": {"starts": 3.0}}
    assert w.attribute(anderer) == {}


def test_zwei_heizkreise_ergeben_keinen_tag_mit_48_stunden(w):
    kreis = {"2026-01-05": {"block": "schreibt", "eingriff_h": {"abwesend": 24.0}}}
    assert w.zusammenfuehren(kreis, kreis)["2026-01-05"]["eingriff_h"] == {"abwesend": 24.0}
