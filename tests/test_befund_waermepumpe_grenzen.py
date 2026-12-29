"""Wärmepumpe im Dauerbetrieb: Starts je Stunde, Volumenstrom unter Minimum, Laufzeit der E-Heizung."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from .conftest import load_standalone

BEGINN = datetime(2026, 12, 10, 8)
HEUTE = date(2026, 12, 11)


@pytest.fixture(scope="module")
def gr():
    load_standalone("befund")
    return load_standalone("befund.waermepumpe_grenzen")


def _lauf(gr, proben: list[tuple[datetime, object]]) -> dict:
    """Schreibt die Proben der Reihe nach fort und liefert die Tage."""
    lauf: dict = {}
    tage: dict = {}
    for zeit, messung in proben:
        tag = zeit.date().isoformat()
        lauf, tage[tag] = gr.fortschreiben(lauf, tage.get(tag, {}), zeit, messung)
    return tage


def _befund(gr, tage: dict, art: str, starts_max: int | None = 3):
    return next((b for b in gr.befunde(tage, HEUTE, starts_max) if b.art == art), None)


def _starts(gr, anzahl: int) -> dict:
    """Ein Takt alle fünf Minuten über zwei Stunden; in der ersten Stunde `anzahl` Starts."""
    proben = []
    for i in range(25):
        zaehler = 100 + min(i, anzahl)
        proben.append((BEGINN + timedelta(minutes=5 * i), gr.Messung(starts=zaehler)))
    return _lauf(gr, proben)


@pytest.mark.parametrize(("anzahl", "hinweis"), [(3, False), (4, True)])
def test_starts_je_stunde(gr, anzahl, hinweis):
    b = _befund(gr, _starts(gr, anzahl), "wp_starts")
    assert b.wert == anzahl
    assert (b.status == gr.form.HINWEIS) is hinweis


def test_starts_ohne_grenze_der_baureihe_ohne_hinweis(gr):
    b = _befund(gr, _starts(gr, 6), "wp_starts", starts_max=None)
    assert b.wert == 6
    assert b.status == gr.form.UNAUFFAELLIG


def test_zuruecksetzen_des_zaehlers_zaehlt_keine_starts(gr):
    proben = [
        (BEGINN + timedelta(minutes=5 * i), gr.Messung(starts=z))
        for i, z in enumerate([500, 501, 2, 3])
    ]
    assert _befund(gr, _lauf(gr, proben), "wp_starts").wert == 1


def test_die_umstellung_auf_winterzeit_verdoppelt_die_starts_nicht(gr):
    """Um 3 Uhr springt die Ortszeit auf 2 Uhr; je Stunde bleiben es drei Starts."""
    beginn = datetime(2026, 10, 25)
    proben = []
    for minute in range(0, 6 * 60, 5):
        ortszeit = beginn + timedelta(minutes=minute - (60 if minute >= 180 else 0))
        proben.append((ortszeit, gr.Messung(starts=100 + minute // 20)))
    assert max(tag["starts_h"] for tag in _lauf(gr, proben).values()) == 3


def _volumenstrom(gr, minuten: int) -> dict:
    """Jede Minute ein Takt: `minuten` lang 0,3 bei Minimum 0,5, davor und danach genug."""
    proben = []
    for i in range(minuten + 3):
        unter = 1 <= i <= minuten
        m = gr.Messung(volumenstrom=0.3 if unter else 0.9, minimum=0.5, leistung=60.0)
        proben.append((BEGINN + timedelta(minutes=i), m))
    return _lauf(gr, proben)


@pytest.mark.parametrize(("minuten", "hinweis"), [(9, False), (11, True)])
def test_volumenstrom_unter_minimum(gr, minuten, hinweis):
    b = _befund(gr, _volumenstrom(gr, minuten), "wp_volumenstrom")
    assert b.wert == minuten
    assert (b.status == gr.form.HINWEIS) is hinweis


@pytest.mark.parametrize(("lesungen", "minuten"), [(1, 0), (2, 30)])
def test_ein_selten_gelesener_volumenstrom_zaehlt_nur_bis_zur_letzten_lesung(gr, lesungen, minuten):
    """Eine Lesung alle 30 Minuten steht über sechs Takte; allein belegt sie keine Dauer."""
    abstand = timedelta(minutes=30)
    proben = []
    for i in range(6 * lesungen + 1):
        unter = i < 6 * lesungen
        m = gr.Messung(0, 0.3 if unter else 0.9, 0.5, leistung=60.0, abstand=abstand)
        proben.append((BEGINN + timedelta(minutes=5 * i), m))
    assert _befund(gr, _lauf(gr, proben), "wp_volumenstrom").wert == minuten


def test_volumenstrom_knapp_unter_minimum_zaehlt_nicht(gr):
    m = gr.Messung(volumenstrom=0.45, minimum=0.5, leistung=60.0)
    tage = _lauf(gr, [(BEGINN + timedelta(minutes=i), m) for i in range(30)])
    assert _befund(gr, tage, "wp_volumenstrom").wert == 0


def test_volumenstrom_ohne_leistung_zaehlt_nicht(gr):
    m = gr.Messung(volumenstrom=0.0, minimum=0.5, leistung=0.0)
    tage = _lauf(gr, [(BEGINN + timedelta(minutes=i), m) for i in range(30)])
    assert _befund(gr, tage, "wp_volumenstrom").wert == 0


def _eheizung(gr, stunden: float) -> dict:
    """Takt alle fünf Minuten; die E-Heizung läuft `stunden` lang, dann einen Tag nicht."""
    an = round(stunden * 12)
    proben = [
        (BEGINN + timedelta(minutes=5 * i), gr.Messung(eheizung=1.0 if i < an else 0.0))
        for i in range(an + 12 * 24)
    ]
    return _lauf(gr, proben)


@pytest.mark.parametrize(("stunden", "hinweis"), [(12.0, False), (12.5, True)])
def test_e_heizung_in_24_stunden(gr, stunden, hinweis):
    b = _befund(gr, _eheizung(gr, stunden), "wp_eheizung")
    assert b.wert == pytest.approx(stunden)
    assert (b.status == gr.form.HINWEIS) is hinweis


@pytest.mark.parametrize(
    ("fassung", "grenze"),
    [
        ("V 1.10", 6.0),
        ("V 1.20", 12.0),
        ("V 1.30", 12.0),
        ("V 2.05", 12.0),
        (None, 12.0),
        ("", 12.0),
    ],
)
def test_die_grenze_der_e_heizung_folgt_der_fassung(gr, fassung, grenze):
    assert gr.eheizung_grenze(fassung) == grenze


def test_eine_aeltere_fassung_meldet_schon_nach_sechs_stunden(gr):
    (b,) = gr.befunde(_eheizung(gr, 6.5), HEUTE, 3, gr.eheizung_grenze("V 1.10"))
    assert b.status == gr.form.HINWEIS


def test_e_heizung_zaehlt_nur_das_fenster_von_24_stunden(gr):
    # Zweimal 4 h mit 18 h Pause: zusammen 8 h, in keinem Fenster von 24 h mehr als 6 h.
    muster = [1.0] * 48 + [0.0] * 216 + [1.0] * 48 + [0.0] * 12
    proben = [
        (BEGINN + timedelta(minutes=5 * i), gr.Messung(eheizung=w)) for i, w in enumerate(muster)
    ]
    b = _befund(gr, _lauf(gr, proben), "wp_eheizung")
    assert b.wert == pytest.approx(6.0)
    assert b.status == gr.form.UNAUFFAELLIG


def test_baureihe_ohne_werte_hat_keinen_befund(gr):
    m = gr.Messung(leistung=60.0)
    tage = _lauf(gr, [(BEGINN + timedelta(minutes=5 * i), m) for i in range(30)])
    assert gr.befunde(tage, HEUTE, 3) == []


def test_alte_tage_fallen_aus_der_anzeige(gr):
    tage = {"2026-11-01": {"starts_h": 9}, HEUTE.isoformat(): {"starts_h": 2}}
    b = _befund(gr, tage, "wp_starts")
    assert b.wert == 2
    assert b.angaben["je_tag"] == [[HEUTE.isoformat(), 2]]


def test_ein_weiterer_zaehler_zaehlt_keine_starts(gr):
    """Kommt der zweite Startzähler dazu, springt die Summe um seinen ganzen Stand."""
    proben = [
        (BEGINN, gr.Messung(starts=812, zaehler=("/52/49/0",))),
        (BEGINN + timedelta(minutes=5), gr.Messung(starts=812, zaehler=("/52/49/0",))),
    ]
    beide = ("/52/49/0", "/52/57/0")
    proben += [
        (BEGINN + timedelta(minutes=5 * i), gr.Messung(starts=5540 + i, zaehler=beide))
        for i in (2, 3)
    ]
    assert _befund(gr, _lauf(gr, proben), "wp_starts").wert == 1
