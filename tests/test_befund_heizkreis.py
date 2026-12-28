"""Befunde zum Heizkreis: Räume am Ziel, Übergangszeit nachts, Vorlauf erreicht Soll."""

from __future__ import annotations

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def hk():
    load_standalone("befund")
    return load_standalone("befund.heizkreis")


def stunde(zeit, at=10.0, vl=45.0, vi=45.0, raeume=None, eingriff=False, soll=21.0):
    return {
        "zeit": zeit,
        "at": at,
        "vl": vl,
        "vi": vi,
        "soll": soll,
        "eingriff": eingriff,
        "raeume": raeume or {},
    }


def tagesstunden(datum, raum_ist, ziel=21.0, at=10.0):
    raum = {"climate.a": [raum_ist, ziel]}
    return [stunde(f"{datum} {h:02d}", at=at, raeume=raum) for h in range(6, 22)]


def test_raeume_anteile_je_raum(hk):
    stunden = []
    for d in range(1, 8):
        stunden += tagesstunden(f"2026-10-{d:02d}", 21.2)
        stunden += [stunde(f"2026-10-{d:02d} 22", raeume={"climate.a": [23.5, 21.0]})]
    befund = hk.raeume(stunden, grenze=17.0)
    werte = befund.angaben["je_raum"]["climate.a"]
    assert werte["am"] + werte["ueber"] == 100
    assert werte["ueber"] == 6  # 7 von 119 Stunden
    assert befund.status == "unauffaellig"
    assert befund.stufe == "belastbar"


def test_raeume_hinweis_ab_15_prozent_darueber(hk):
    stunden = []
    for d in range(1, 8):
        stunden += tagesstunden(f"2026-10-{d:02d}", 21.0)[:12]
        stunden += tagesstunden(f"2026-10-{d:02d}", 23.3)[12:]
    assert hk.raeume(stunden, grenze=17.0).status == "hinweis"


def test_raeume_ohne_heizen_und_nach_eingriff_zaehlen_nicht(hk):
    kalt = {"climate.a": [18.0, 21.0]}
    stunden = [
        stunde("2026-10-01 10", vl=0.0, raeume=kalt),
        stunde("2026-10-01 11", eingriff=True, raeume=kalt),
        stunde("2026-10-01 12", raeume=kalt),
        stunde("2026-10-01 14", raeume={"climate.a": [21.0, 21.0]}),
    ]
    werte = hk.raeume(stunden, grenze=17.0).angaben["je_raum"]["climate.a"]
    assert werte["stunden"] == 1
    assert werte["am"] == 100


def test_raeume_ohne_ziel_nimmt_das_raumsoll(hk):
    stunden = [stunde("2026-10-01 10", raeume={"sensor.a": [21.2, None]}, soll=21.0)]
    werte = hk.raeume(stunden, grenze=17.0).angaben["je_raum"]["sensor.a"]
    assert werte["am"] == 100


def test_raeume_ohne_messwerte_sammelt(hk):
    assert hk.raeume([stunde("2026-10-01 10")], grenze=17.0).status == "sammelt"
    assert hk.naechte([stunde("2026-10-01 03")]).status == "sammelt"


def test_raeume_ohne_ist_oder_ziel_sammeln(hk):
    stunden = [
        stunde("2026-10-01 10", raeume={"climate.a": [None, 21.0]}),
        stunde("2026-10-01 11", raeume={"sensor.b": [21.0, None]}, soll=None),
    ]
    assert hk.raeume(stunden, grenze=17.0).status == "sammelt"


def test_naechte_vor_dem_anstieg(hk):
    stunden = []
    for d in range(1, 9):
        datum = f"2026-10-{d:02d}"
        nacht = {"climate.a": [20.3, 20.0]}
        stunden += [stunde(f"{datum} {h:02d}", at=11.0, raeume=nacht) for h in range(5)]
        stunden += [stunde(f"{datum} 05", at=11.0, raeume={"climate.a": [20.4, 22.5]})]
    befund = hk.naechte(stunden)
    assert befund.wert == pytest.approx(0.3)
    assert befund.status == "unauffaellig"
    assert len(befund.angaben["naechte"]) == 8


def test_naechte_nennen_das_mittel_der_geheizten_naechte(hk):
    """Der Hinweis stützt sich auf die geheizten Nächte, also steht deren Mittel daneben."""
    stunden = []
    for d in range(1, 9):
        datum = f"2026-10-{d:02d}"
        vl, ist = (35.0, 18.5) if d > 5 else (0.0, 21.0)
        nacht = {"climate.a": [ist, 20.0]}
        stunden += [stunde(f"{datum} {h:02d}", at=11.0, vl=vl, raeume=nacht) for h in range(5)]
        stunden += [stunde(f"{datum} 05", at=11.0, vl=vl, raeume={"climate.a": [ist, 22.5]})]
    befund = hk.naechte(stunden)
    assert befund.wert == pytest.approx(1.0)
    assert befund.angaben["geheizt"] == 3
    assert befund.angaben["geheizt_mittel"] == pytest.approx(-1.5)


def test_naechte_ausserhalb_des_bands_sammeln(hk):
    raum = {"climate.a": [20.3, 20.0]}
    stunden = [stunde(f"2026-10-01 {h:02d}", at=-2.0, raeume=raum) for h in range(6)]
    assert hk.naechte(stunden).status == "sammelt"


def test_vorlauf_anteil_und_folge(hk):
    tage = [
        {"datum": f"2026-10-{d:02d}", "at": 12.0, "heizh": 20, "unter": int(d < 4), "folge": 1}
        for d in range(1, 11)
    ]
    befund = hk.vorlauf(tage)
    assert befund.wert == pytest.approx(1.5)
    assert befund.status == "unauffaellig"
    for t in tage[:3]:
        t |= {"unter": 4, "folge": 4}
    assert hk.vorlauf(tage).status == "hinweis"


def test_naechte_ein_ausreisser_kippt_den_befund_nicht(hk):
    stunden = []
    for d in range(1, 9):
        datum = f"2026-10-{d:02d}"
        ist = 29.7 if d == 1 else 20.3
        nacht = {"climate.a": [ist, 20.0]}
        stunden += [stunde(f"{datum} {h:02d}", at=11.0, raeume=nacht) for h in range(5)]
        stunden += [stunde(f"{datum} 05", at=11.0, raeume={"climate.a": [20.4, 22.5]})]
    befund = hk.naechte(stunden)
    assert befund.wert == pytest.approx(0.3)
    assert befund.status == "unauffaellig"


def test_raeume_nur_die_heute_gewaehlten(hk):
    stunden = tagesstunden("2026-10-01", 21.0)
    stunden += [stunde("2026-10-01 22", raeume={"climate.alt": [18.0, 21.0]})]
    befund = hk.raeume(stunden, grenze=17.0, gewaehlt=["climate.a"])
    assert set(befund.angaben["je_raum"]) == {"climate.a"}


def test_raeume_meist_ueber_ziel_ist_ein_hinweis(hk):
    stunden = []
    for d in range(1, 8):
        stunden += tagesstunden(f"2026-10-{d:02d}", 22.3)
    befund = hk.raeume(stunden, grenze=17.0)
    assert befund.angaben["zu_warm"] is True
    assert befund.status == "hinweis"


def test_raeume_am_ziel_sind_nicht_zu_warm(hk):
    stunden = []
    for d in range(1, 8):
        stunden += tagesstunden(f"2026-10-{d:02d}", 21.3)
    befund = hk.raeume(stunden, grenze=17.0)
    assert befund.angaben["zu_warm"] is False
    assert befund.status == "unauffaellig"


def test_zu_warme_raeume_nennen_den_anteil_ueber_dem_ziel_als_anlass(hk):
    stunden = []
    for d in range(1, 8):
        stunden += tagesstunden(f"2026-10-{d:02d}", 22.3)
    befund = hk.raeume(stunden, grenze=17.0)
    assert befund.angaben["anlass"] == {"art": "warm", "anteil": 100}


def test_ein_kalter_raum_ist_der_anlass_mit_seinem_anteil(hk):
    def kalt(h):
        return 19.0 if h < 10 else 21.0

    stunden = []
    for d in range(1, 8):
        datum = f"2026-10-{d:02d}"
        stunden += [
            stunde(
                f"{datum} {h:02d}", raeume={"climate.a": [21.0, 21.0], "climate.b": [kalt(h), 21.0]}
            )
            for h in range(6, 22)
        ]
    befund = hk.raeume(stunden, grenze=17.0)
    assert befund.status == "hinweis"
    assert befund.angaben["anlass"] == {"art": "unter", "anteil": 25, "raum": "climate.b"}


@pytest.mark.parametrize("ist", [20.2, 21.8])
def test_raeume_innerhalb_1_k_sind_am_ziel(hk, ist):
    """Raumregelung hält auf 0,9 bis 1,8 K genau; das Band „am Ziel“ ist ±1 K."""
    stunden = []
    for d in range(1, 8):
        stunden += tagesstunden(f"2026-10-{d:02d}", ist)
    befund = hk.raeume(stunden, grenze=17.0)
    assert befund.angaben["je_raum"]["climate.a"]["am"] == 100
    assert befund.status == "unauffaellig"


def _naechte(vl):
    stunden = []
    for d in range(1, 9):
        datum = f"2026-10-{d:02d}"
        nacht = {"climate.a": [21.6, 20.0]}
        stunden += [stunde(f"{datum} {h:02d}", at=11.0, vl=vl, raeume=nacht) for h in range(5)]
        stunden += [stunde(f"{datum} 05", at=11.0, raeume={"climate.a": [21.6, 22.5]})]
    return stunden


def test_naechte_ohne_heizen_sind_kein_hinweis(hk):
    """Ohne Heizen in der Nacht zeigt der Abstand nur, wie langsam das Haus auskühlt."""
    befund = hk.naechte(_naechte(vl=0.0))
    assert befund.wert == pytest.approx(1.6)
    assert (befund.status, befund.angaben["geheizt"]) == ("unauffaellig", 0)
    befund = hk.naechte(_naechte(vl=40.0))
    assert (befund.status, befund.angaben["geheizt"]) == ("hinweis", 8)


def test_vorlauf_zaehlt_die_letzten_28_heiztage(hk):
    """Ein behobener Mangel fällt aus dem Fenster und hält keinen Hinweis mehr."""
    alt = [{"datum": f"2026-09-{d:02d}", "heizh": 20, "unter": 6, "folge": 6} for d in range(1, 6)]
    neu = [{"datum": f"2026-10-{d:02d}", "heizh": 20, "unter": 0, "folge": 0} for d in range(1, 29)]
    befund = hk.vorlauf(alt + neu)
    assert befund.status == "unauffaellig"
    assert befund.angaben["heiztage"] == 28


def test_ohne_hinweis_gibt_es_keinen_anlass(hk):
    stunden = []
    for d in range(1, 8):
        stunden += tagesstunden(f"2026-10-{d:02d}", 21.3)
    assert hk.raeume(stunden, grenze=17.0).angaben["anlass"] is None


def test_naechte_nur_die_heute_gewaehlten(hk):
    stunden = []
    for d in range(1, 9):
        for h in range(6):
            ziel = 22.5 if h == 5 else 20.0
            raeume = {"climate.a": [20.0, ziel], "climate.keller": [15.0, ziel]}
            stunden.append(stunde(f"2026-10-{d:02d} {h:02d}", at=11.0, raeume=raeume))
    assert hk.naechte(stunden, ["climate.a"]).wert == 0.0
    assert hk.naechte(stunden).wert == -2.5
