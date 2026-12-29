"""Prognosekorrektur: gelernter Versatz der Temperatur, Faktor der Sonne."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from .conftest import load_standalone

TZ = timezone(timedelta(hours=2))
START = datetime(2026, 9, 1, 0, 5, tzinfo=TZ)


@pytest.fixture(scope="module")
def k():
    load_standalone("automatik")
    return load_standalone("automatik.korrektur")


def lernen(k, tage: int, fehler_je_stunde, korrektur=None):
    """Täglich jede Stunde vormerken und messen; Fehler als Funktion der Stunde."""
    korrektur = korrektur or k.Temperaturkorrektur()
    for tag in range(tage):
        for stunde in range(24):
            zeit = START + timedelta(days=tag, hours=stunde)
            korrektur.vormerken([(zeit.replace(minute=0), 15.0)], zeit - timedelta(hours=1))
            korrektur.messen(zeit, 15.0 + fehler_je_stunde(stunde))
    return korrektur


def test_ohne_genug_tage_kein_versatz(k):
    korrektur = lernen(k, 6, lambda h: -2.0)
    heute = (START + timedelta(days=6)).date()
    assert korrektur.lerntage(14, heute) == 6
    assert korrektur.versatz(8, 14, heute) is None


def test_vorlaeufig_gibt_es_den_versatz_schon_nach_einem_tag(k):
    """Nur zur Anzeige: Der bisherige Mittelwert steht da, bevor die Korrektur wirkt."""
    korrektur = lernen(k, 2, lambda h: -2.0)
    heute = (START + timedelta(days=2)).date()
    assert korrektur.tagesversatz(14, heute) is None
    assert korrektur.tagesversatz(14, heute, vorlaeufig=True) == pytest.approx(-2.0)


def test_versatz_je_tageszeit(k):
    korrektur = lernen(k, 7, lambda h: -3.0 if h < 12 else 1.0)
    heute = (START + timedelta(days=7)).date()
    assert korrektur.versatz(8, 14, heute) == pytest.approx(-3.0)
    assert korrektur.versatz(15, 14, heute) == pytest.approx(1.0)
    assert korrektur.tagesversatz(14, heute) == pytest.approx(-1.0)


def test_fenster_von_drei_tagen(k):
    korrektur = k.Temperaturkorrektur()
    for tag in range(10):
        fehler = -4.0 if tag < 7 else 2.0
        for stunde in range(24):
            zeit = START + timedelta(days=tag, hours=stunde)
            korrektur.vormerken([(zeit.replace(minute=0), 15.0)], zeit - timedelta(hours=1))
            korrektur.messen(zeit, 15.0 + fehler)
    heute = (START + timedelta(days=10)).date()
    assert korrektur.versatz(8, 3, heute) == pytest.approx(2.0)
    assert korrektur.versatz(8, 14, heute) == pytest.approx((7 * -4.0 + 3 * 2.0) / 10)


def test_versatz_ist_begrenzt(k):
    korrektur = lernen(k, 7, lambda h: -12.0)
    heute = (START + timedelta(days=7)).date()
    assert korrektur.versatz(3, 14, heute) == -k.VERSATZ_MAX


def test_eine_stunde_wird_nur_einmal_gemessen(k):
    korrektur = k.Temperaturkorrektur()
    zeit = START.replace(hour=10)
    korrektur.vormerken([(zeit.replace(minute=0), 15.0)], zeit - timedelta(hours=1))
    korrektur.messen(zeit, 13.0)
    korrektur.messen(zeit + timedelta(minutes=5), 20.0)
    assert korrektur.als_dict()["fehler"] == [[zeit.date().isoformat(), 10, -2.0]]


def test_alte_fehler_fallen_heraus(k):
    korrektur = lernen(k, 20, lambda h: -1.0)
    heute = (START + timedelta(days=20)).date()
    daten = {eintrag[0] for eintrag in korrektur.als_dict()["fehler"]}
    assert len(daten) == k.FENSTER_MAX
    assert min(daten) > (heute - timedelta(days=k.FENSTER_MAX + 1)).isoformat()


def test_temperaturkorrektur_uebersteht_den_store(k):
    korrektur = lernen(k, 3, lambda h: -1.5)
    kopie = k.Temperaturkorrektur(korrektur.als_dict())
    assert kopie.als_dict() == korrektur.als_dict()
    assert k.Temperaturkorrektur("kaputt").als_dict() == {"vorgemerkt": {}, "fehler": []}


# --- Sonne -------------------------------------------------------------------
def pv_tage(k, anzahl: int, prognose: float, ist: float, korrektur=None):
    korrektur = korrektur or k.Pvkorrektur()
    for tag in range(anzahl):
        morgen = START + timedelta(days=tag, hours=6)
        korrektur.prognose_merken(morgen, prognose)
        korrektur.prognose_merken(
            morgen + timedelta(hours=3), prognose * 2
        )  # späterer Wert zählt nicht
        korrektur.ist_merken(morgen + timedelta(hours=12), ist / 2)
        korrektur.ist_merken(morgen + timedelta(hours=14), ist)
    return korrektur


def test_pv_faktor_aus_ist_und_prognose(k):
    korrektur = pv_tage(k, 7, 10.0, 8.8)
    heute = (START + timedelta(days=7)).date()
    assert korrektur.faktor(14, heute) == pytest.approx(0.88)
    assert korrektur.bester_ist(heute) == pytest.approx(8.8)


def test_klarer_tag_folgt_der_jahreszeit(k):
    sommer = k.klarer_tag(48.0, START.date().replace(month=6, day=21))
    winter = k.klarer_tag(48.0, START.date().replace(month=12, day=21))
    assert 4.0 < sommer / winter < 5.5


def test_bester_tag_wird_auf_den_sonnenstand_von_heute_umgerechnet(k):
    korrektur = pv_tage(k, 7, 10.0, 8.8)
    heute = (START + timedelta(days=7)).date()
    spaeter = heute.replace(month=heute.month + 1) if heute.month < 12 else heute
    roh = korrektur.bester_ist(spaeter)
    umgerechnet = korrektur.bester_ist(spaeter, breite=48.0)
    assert roh == pytest.approx(8.8)
    assert umgerechnet != pytest.approx(roh)
    erwartet = max(
        8.8 * k.klarer_tag(48.0, spaeter) / k.klarer_tag(48.0, (START + timedelta(days=t)).date())
        for t in range(7)
    )
    assert umgerechnet == pytest.approx(erwartet)


def test_vergangene_tage_auf_heute_umrechnen(k):
    heute = START.date().replace(month=11, day=15)
    september = START.date().replace(month=9, day=15)
    werte = k.auf_heute({september.isoformat(): 10.0}, heute, 48.0)
    assert werte == [
        pytest.approx(10.0 * k.klarer_tag(48.0, heute) / k.klarer_tag(48.0, september))
    ]
    assert werte[0] < 10.0
    assert k.auf_heute({september.isoformat(): 10.0}, heute, None) == [10.0]


def test_pv_faktor_braucht_tage_und_zaehlt_heute_nicht(k):
    korrektur = pv_tage(k, 7, 10.0, 8.8)
    assert korrektur.faktor(14, (START + timedelta(days=6)).date()) is None


def test_vorlaeufig_gibt_es_den_pv_faktor_schon_nach_einem_tag(k):
    korrektur = pv_tage(k, 1, 10.0, 11.2)
    heute = (START + timedelta(days=1)).date()
    assert korrektur.faktor(14, heute) is None
    assert korrektur.faktor(14, heute, vorlaeufig=True) == pytest.approx(1.12)


def test_eine_prognose_nach_dem_vormittag_zaehlt_nicht(k):
    """Wer abends einrichtet, bekommt für diesen Tag kein Paar – die Tagesprognose fehlt dann."""
    korrektur = k.Pvkorrektur()
    abend = START + timedelta(hours=19)
    korrektur.prognose_merken(abend, 0.125)
    korrektur.ist_merken(abend, 16.5)
    assert korrektur.lerntage(14, (START + timedelta(days=1)).date()) == 0


def test_ein_unmoeglicher_tag_verzerrt_den_faktor_nicht(k):
    """Ein Verhältnis über zehn ist ein Datenfehler; ein trüber Tag mit wenig Ertrag zählt weiter."""
    korrektur = k.Pvkorrektur(
        {
            "tage": {
                "2026-09-01": {"prognose": 0.125, "ist": 16.5},
                "2026-09-02": {"prognose": 16.33, "ist": 15.28},
                "2026-09-03": {"prognose": 16.0, "ist": 2.0},
            }
        }
    )
    heute = (START + timedelta(days=3)).date()
    assert korrektur.lerntage(14, heute) == 2
    assert korrektur.faktor(14, heute, vorlaeufig=True) == pytest.approx(
        (15.28 + 2.0) / (16.33 + 16.0), abs=0.001
    )


def test_pv_faktor_ist_begrenzt(k):
    korrektur = pv_tage(k, 7, 10.0, 30.0)
    assert korrektur.faktor(14, (START + timedelta(days=7)).date()) == k.FAKTOR_MAX


def test_prognose_vor_fuenf_uhr_zaehlt_nicht(k):
    korrektur = k.Pvkorrektur()
    korrektur.prognose_merken(START.replace(hour=4), 99.0)
    korrektur.prognose_merken(START.replace(hour=5), 10.0)
    assert korrektur.als_dict()["tage"][START.date().isoformat()]["prognose"] == 10.0


def test_pvkorrektur_uebersteht_den_store(k):
    korrektur = pv_tage(k, 3, 10.0, 8.0)
    assert k.Pvkorrektur(korrektur.als_dict()).als_dict() == korrektur.als_dict()
    assert k.Pvkorrektur(None).als_dict() == {"tage": {}}


def test_sonnenquote_mit_faktor(k):
    assert k.sonnenquote_korrigiert(10.0, 0.88, 11.0) == pytest.approx(80.0)
    assert k.sonnenquote_korrigiert(20.0, 1.0, 11.0) == 100.0
    assert k.sonnenquote_korrigiert(10.0, None, 11.0) is None
    assert k.sonnenquote_korrigiert(10.0, 0.9, None) is None


def test_kurz_fehlender_messwert_verschenkt_die_stunde_nicht(k):
    korrektur = k.Temperaturkorrektur()
    zeit = START.replace(hour=10)
    korrektur.vormerken([(zeit.replace(minute=0), 15.0)], zeit - timedelta(hours=1))
    korrektur.messen(zeit, None)
    korrektur.messen(zeit + timedelta(minutes=5), 13.0)
    assert korrektur.als_dict()["fehler"] == [[zeit.date().isoformat(), 10, -2.0]]


def test_ein_zaehler_der_erst_am_morgen_springt_zaehlt_gestern_nicht_als_heute(k):
    korrektur = k.Pvkorrektur()
    korrektur.ist_merken(START + timedelta(hours=20), 40.0)
    morgen = START + timedelta(days=1)
    for stunde, kwh in ((0, 40.0), (5, 40.0), (7, 0.0), (18, 8.0)):
        korrektur.ist_merken(morgen + timedelta(hours=stunde), kwh)
    assert korrektur._tage[morgen.date().isoformat()]["ist"] == 8.0


def test_ein_zaehler_der_einen_ganzen_tag_steht_zaehlt_auch_danach_nicht(k):
    korrektur = k.Pvkorrektur()
    korrektur.ist_merken(START + timedelta(hours=20), 12.0)
    for tage, stunde, kwh in ((1, 12, 12.0), (2, 5, 12.0), (2, 9, 0.0), (2, 18, 3.0)):
        korrektur.ist_merken(START + timedelta(days=tage, hours=stunde), kwh)
    assert korrektur._tage[(START + timedelta(days=2)).date().isoformat()]["ist"] == 3.0
