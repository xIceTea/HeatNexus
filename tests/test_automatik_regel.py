"""Entscheidungsregel der Automatik.

Geprüft wird vor allem, wann sie nicht eingreift: Ein falscher Eingriff heizt
zu wenig oder überschreibt eine Bedienung.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
import random
import re
from zoneinfo import ZoneInfo

import pytest

from .conftest import load_standalone

TZ = timezone(timedelta(hours=2))
MORGEN = datetime(2026, 9, 27, 7, 0, tzinfo=TZ)
UNTERGANG = datetime(2026, 9, 27, 18, 55, tzinfo=TZ)
AUFGANG = datetime(2026, 9, 27, 6, 50, tzinfo=TZ)
# Vor dem frühesten Beginn: Die Sonne zählt nicht, ohne dass die übrige Lage sich ändert.
SPAET = MORGEN + timedelta(hours=1)


@pytest.fixture(scope="module")
def m():
    load_standalone("automatik")
    load_standalone("automatik.profile")
    return load_standalone("automatik.regel")


@pytest.fixture(scope="module")
def w():
    return load_standalone("automatik.profile").werte("standard")


def lage(m, **felder):
    basis = {
        "jetzt": MORGEN,
        "at": 12.0,
        "at_gedaempft": 11.8,
        "raum": 21.4,
        "soll": 21.0,
        "sonnenquote": 78.0,
        "mittel_heute": 12.0,
        "mittel_morgen": 10.0,
        "sonnenuntergang": UNTERGANG,
        "betriebswahl": 1,
        "grenze_steuerung": 17.0,
    }
    basis.update(felder)
    # Ein einzelner Raumwert steht für einen Raum ohne eigenes Ziel.
    raum = basis.pop("raum")
    basis.setdefault("raeume", () if raum is None else ((raum, None),))
    return m.Lage(**basis)


def sonnentag(m, **felder):
    return m.Gedaechtnis(
        absenkung_art=m.SONNE,
        absenkung_von=MORGEN,
        absenkung_bis=MORGEN + timedelta(hours=3),
        absenkung_basis=21.0,
        **felder,
    )


def nur_ww(m, seit: timedelta):
    return m.Gedaechtnis(saison=m.NUR_WW, saison_seit=MORGEN - seit, saison_soll=21.0)


# --- Sicherheit, Pause, Fenster, Daten -------------------------------------
def test_frost_holt_nur_ww_zurueck(m, w):
    e = m.entscheiden(lage(m, at=2.0, betriebswahl=6), nur_ww(m, timedelta(hours=1)), w)
    assert e.zustand == m.Zustand.SICHERHEIT
    assert [a.art for a in e.aktionen] == ["zurueck"]
    assert e.aktionen[0].sicherheit is True
    assert e.gedaechtnis.saison == m.HEIZEN


def test_kalter_raum_beendet_eine_laufende_absenkung(m, w):
    e = m.entscheiden(lage(m, jetzt=MORGEN + timedelta(hours=1), raum=15.5), sonnentag(m), w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.aktionen[0].sicherheit is True


def test_frost_blockiert_keinen_sonnentag(m, w):
    """Eine befristete Absenkung um wenige Kelvin birgt kein Frostrisiko."""
    e = m.entscheiden(lage(m, at=1.0), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.SONNENTAG
    assert [a.art for a in e.aktionen] == ["absenken"]


def test_zwei_stunden_ohne_daten_in_nur_ww_fuehren_zurueck(m, w):
    stand = lage(m, daten_ok=False, raum=None, daten_fehlen_seit=MORGEN - timedelta(hours=2))
    e = m.entscheiden(stand, nur_ww(m, timedelta(days=1)), w)
    assert [a.art for a in e.aktionen] == ["zurueck"]


@pytest.mark.parametrize(("stunden", "aktionen"), [(1, []), (2, ["zurueck"])])
def test_fehlen_die_meisten_raeume_endet_nur_ww_nach_zwei_stunden(m, w, stunden, aktionen):
    """Ein einzelner warmer Raum darf die übrigen nicht verdecken."""
    seit = MORGEN - timedelta(hours=stunden)
    stand = lage(m, at=14.0, raeume_fehlen_seit=seit, betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(days=1)), w)
    assert [a.art for a in e.aktionen] == aktionen


def test_fehlende_raeume_beenden_nur_ww_im_sommer_nicht(m, w):
    """Fühler mit gleichem Wert über Stunden gelten als stumm; bei 26 °C außen eilt nichts."""
    seit = MORGEN - timedelta(hours=5)
    stand = lage(m, at=26.0, at_gedaempft=24.0, raum=24.5, raeume_fehlen_seit=seit, betriebswahl=6)
    assert m.entscheiden(stand, nur_ww(m, timedelta(days=5)), w).aktionen == ()


def test_offener_kontakt_wartet_auf_die_meisten_raeume(m, w):
    stand = lage(
        m,
        raum=18.0,
        fenster_offen=True,
        fenster_seit=MORGEN - timedelta(hours=1),
        raeume_fehlen_seit=MORGEN - timedelta(minutes=10),
        betriebswahl=6,
    )
    assert m.entscheiden(stand, nur_ww(m, timedelta(days=1)), w).aktionen == ()


def test_frostschutz_nimmt_den_kaelteren_aussenfuehler(m, w):
    stand = lage(m, at=19.0, at_steuerung=-8.0, betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(days=1)), w)
    assert e.zustand == m.Zustand.SICHERHEIT
    assert [a.art for a in e.aktionen] == ["zurueck"]


@pytest.mark.parametrize(("at_steuerung", "beginnt"), [(-8.0, False), (20.0, True)])
def test_misst_die_steuerung_frost_beginnt_nur_ww_nicht(m, w, at_steuerung, beginnt):
    stand = lage(
        m,
        at=20.5,
        at_gedaempft=21.0,
        mittel_heute=20.0,
        mittel_morgen=20.0,
        at_steuerung=at_steuerung,
        jetzt=SPAET,
    )
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert (e.gedaechtnis.saison == m.NUR_WW) is beginnt


@pytest.mark.parametrize(
    ("minuten", "raum", "aktionen"),
    [(5, 18.0, []), (30, 18.0, ["zurueck"]), (30, 21.4, [])],
)
def test_offener_kontakt_haelt_nur_ww_hoechstens_eine_halbe_stunde(m, w, minuten, raum, aktionen):
    seit = MORGEN - timedelta(minutes=minuten)
    stand = lage(m, raum=raum, fenster_offen=True, fenster_seit=seit, betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(days=1)), w)
    assert [a.art for a in e.aktionen] == aktionen


def test_offener_kontakt_laesst_auch_spaeter_keinen_eingriff_beginnen(m, w):
    seit = MORGEN - timedelta(hours=3)
    e = m.entscheiden(lage(m, fenster_offen=True, fenster_seit=seit), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.FENSTER
    assert e.aktionen == ()


@pytest.mark.parametrize(
    ("namen", "stunden", "text"),
    [
        (("Küche",), 1, "Fenster offen: Küche, seit {:%H:%M}. "),
        (("Küche", "Bad"), 1, "Fenster offen: Küche, Bad, seit {:%H:%M}. "),
        (("Küche",), 30, "Fenster offen: Küche, seit {:%d.%m. %H:%M}. "),
    ],
)
def test_offene_kontakte_stehen_mit_namen_und_beginn_da(m, w, namen, stunden, text):
    seit = MORGEN - timedelta(hours=stunden)
    # Home Assistant liefert die Zeit in UTC, gezeigt wird sie in der Zone des Hauses.
    stand = lage(m, fenster_offen=True, fenster_seit=seit.astimezone(UTC), fenster_namen=namen)
    begruendung = m.entscheiden(stand, m.Gedaechtnis(), w).begruendung
    ende = "alle geschlossen sind" if len(namen) > 1 else "es geschlossen ist"
    assert begruendung == f"{text.format(seit)}Die Automatik entscheidet weiter, sobald {ende}."


def test_erkannter_temperatursturz_nennt_kein_fenster(m, w):
    e = m.entscheiden(lage(m, fenster_offen=True), m.Gedaechtnis(), w)
    assert e.begruendung == m.FENSTER_TEXT


def test_pause_hat_vorrang_vor_allem_ausser_sicherheit(m, w):
    stand = lage(m, pausiert_bis=MORGEN + timedelta(hours=22))
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.PAUSIERT
    assert e.aktionen == ()
    assert "05:00" in e.begruendung


def test_offenes_fenster_friert_ein(m, w):
    alt = sonnentag(m)
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), raum=18.0, fenster_offen=True)
    e = m.entscheiden(stand, alt, w)
    assert e.zustand == m.Zustand.FENSTER
    assert e.aktionen == ()
    assert e.gedaechtnis == alt


def test_ohne_raumwert_keine_entscheidung(m, w):
    e = m.entscheiden(lage(m, raum=None), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.KEINE_DATEN
    assert e.aktionen == ()


def test_fehlen_die_raeume_laenger_als_die_wartezeit_endet_die_absenkung(m, w):
    jetzt = MORGEN + timedelta(hours=1)
    stand = lage(m, jetzt=jetzt, raum=None, raeume_fehlen_seit=jetzt - timedelta(minutes=20))
    e = m.entscheiden(stand, sonnentag(m), w)
    assert e.zustand == m.Zustand.KEINE_DATEN
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.aktionen[0].sicherheit
    assert e.gedaechtnis.absenkung_art is None


def test_innerhalb_der_wartezeit_laeuft_die_absenkung_weiter(m, w):
    jetzt = MORGEN + timedelta(hours=1)
    alt = sonnentag(m)
    stand = lage(m, jetzt=jetzt, raum=None, raeume_fehlen_seit=jetzt - timedelta(minutes=5))
    e = m.entscheiden(stand, alt, w)
    assert e.zustand == m.Zustand.KEINE_DATEN
    assert e.aktionen == ()
    assert e.gedaechtnis == alt


def test_wartezeit_null_beendet_sofort(m, w):
    jetzt = MORGEN + timedelta(hours=1)
    stand = lage(m, jetzt=jetzt, raum=None, raeume_fehlen_seit=jetzt)
    e = m.entscheiden(stand, sonnentag(m), replace(w, raum_fehlt_min=0.0))
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]


def test_zu_wenige_raeume_halten_neue_entscheidungen_an(m, w):
    stand = lage(m, raeume_fehlen_seit=MORGEN)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.KEINE_DATEN
    assert e.aktionen == ()


def test_unter_der_frostgrenze_kein_sonnentag_ohne_modell(m, w):
    stand = lage(m, at=-8.0, at_gedaempft=-6.0)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.PROGRAMM
    assert e.aktionen == ()
    assert "-6,0\u202f°C" in e.begruendung


def test_frostgrenze_ist_einstellbar(m, w):
    stand = lage(m, at=-8.0, at_gedaempft=-6.0)
    e = m.entscheiden(stand, m.Gedaechtnis(), replace(w, sonne_frost_at=-10.0))
    assert e.zustand == m.Zustand.SONNENTAG


def test_ohne_prognose_laeuft_die_absenkung_weiter(m, w):
    alt = sonnentag(m)
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), daten_ok=False)
    e = m.entscheiden(stand, alt, w)
    assert e.zustand == m.Zustand.KEINE_DATEN
    assert e.aktionen == ()
    assert e.gedaechtnis == alt


@pytest.mark.parametrize(
    ("felder", "text"),
    [
        ({"prognose_ok": False, "daten_ok": False}, "Wettervorhersage fehlt"),
        ({"at": None, "daten_ok": False}, "Außentemperatur fehlt"),
        (
            {"raum": None, "prognose_ok": False, "daten_ok": False},
            "Raumtemperatur und Wettervorhersage fehlen",
        ),
        (
            {"raum": None, "at": None, "prognose_ok": False, "daten_ok": False},
            "Raumtemperatur, Außentemperatur und Wettervorhersage fehlen",
        ),
        (
            {"raum": None, "at": None, "prognose_ok": False, "soll": None, "daten_ok": False},
            "Raumtemperatur, Außentemperatur, Wettervorhersage und Raumsollwert fehlen",
        ),
        ({"daten_ok": False}, "Messwerte oder Prognose fehlen"),
    ],
)
def test_ohne_daten_nennt_die_begruendung_was_fehlt(m, w, felder, text):
    e = m.entscheiden(lage(m, **felder), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.KEINE_DATEN
    assert e.begruendung == f"{text} – keine neue Entscheidung."


# --- Saison ------------------------------------------------------------------
def test_warme_gedaempfte_at_schaltet_nur_ww(m, w):
    e = m.entscheiden(lage(m, at=17.5, at_gedaempft=18.2, mittel_heute=None), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.NUR_WW
    assert [a.art for a in e.aktionen] == ["nur_ww"]
    assert e.gedaechtnis.saison_soll == 21.0


def test_milde_prognose_schaltet_nur_ww(m, w):
    e = m.entscheiden(lage(m, at=17.5, mittel_heute=17.5, mittel_morgen=17.0), m.Gedaechtnis(), w)
    assert [a.art for a in e.aktionen] == ["nur_ww"]


def test_kalte_nacht_in_der_prognose_verhindert_nur_ww(m, w):
    stand = lage(
        m,
        fruehester_beginn=SPAET,
        at=17.5,
        mittel_heute=17.5,
        mittel_morgen=17.0,
        minimum_bis_morgen=13.7,
    )
    assert m.entscheiden(stand, m.Gedaechtnis(), w).aktionen == ()


def test_warme_nacht_in_der_prognose_erlaubt_nur_ww(m, w):
    stand = lage(m, at=17.5, mittel_heute=17.5, mittel_morgen=17.0, minimum_bis_morgen=16.2)
    assert [a.art for a in m.entscheiden(stand, m.Gedaechtnis(), w).aktionen] == ["nur_ww"]


def test_kalte_luft_jetzt_verhindert_nur_ww_trotz_gedaempfter_at(m, w):
    stand = lage(m, fruehester_beginn=SPAET, at=14.0, at_gedaempft=18.2, mittel_heute=None)
    assert m.entscheiden(stand, m.Gedaechtnis(), w).aktionen == ()


def test_nur_ww_merkt_seinen_grund(m, w):
    warm = m.entscheiden(lage(m, at=17.5, at_gedaempft=18.2, mittel_heute=None), m.Gedaechtnis(), w)
    mild = m.entscheiden(
        lage(m, at=17.5, mittel_heute=17.5, mittel_morgen=17.0), m.Gedaechtnis(), w
    )
    assert (warm.gedaechtnis.saison_grund, mild.gedaechtnis.saison_grund) == (
        "gedaempft",
        "prognose",
    )


def test_nur_ww_nach_prognose_nennt_die_prognose(m, w):
    g = replace(nur_ww(m, timedelta(hours=1)), saison_grund="prognose")
    e = m.entscheiden(
        lage(m, at_gedaempft=12.8, mittel_heute=17.5, mittel_morgen=17.0, betriebswahl=6), g, w
    )
    assert e.zustand == m.Zustand.NUR_WW
    assert "Prognose" in e.begruendung and "12,8" not in e.begruendung


def test_kuehler_raum_verhindert_nur_ww(m, w):
    e = m.entscheiden(lage(m, at_gedaempft=18.5, raum=20.3), m.Gedaechtnis(), w)
    assert e.aktionen == ()


def test_von_hand_gewaehlter_standby_bleibt(m, w):
    e = m.entscheiden(lage(m, at_gedaempft=18.5, betriebswahl=0), m.Gedaechtnis(), w)
    assert e.aktionen == ()


def test_hysterese_haelt_nur_ww_zwischen_den_schwellen(m, w):
    stand = lage(m, at_gedaempft=16.5, raum=20.2, betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(days=2)), w)
    assert e.zustand == m.Zustand.NUR_WW
    assert e.aktionen == ()


def test_kuehle_at_und_kuehler_raum_fuehren_zurueck(m, w):
    stand = lage(m, at_gedaempft=15.8, raum=20.4, betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(days=2)), w)
    assert [a.art for a in e.aktionen] == ["zurueck"]
    assert e.gedaechtnis.saison == m.HEIZEN


def test_mindestdauer_blockiert_die_rueckkehr(m, w):
    stand = lage(m, at_gedaempft=15.8, raum=20.4, betriebswahl=6)
    assert m.entscheiden(stand, nur_ww(m, timedelta(hours=3)), w).aktionen == ()


def test_zu_kalter_raum_kehrt_trotz_mindestdauer_zurueck(m, w):
    stand = lage(m, at_gedaempft=17.0, raum=19.9, betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(hours=3)), w)
    assert [a.art for a in e.aktionen] == ["zurueck"]


def _heizbedarf(m, **felder):
    basis = {
        "at": 16.7,
        "at_gedaempft": 16.4,
        "raeume": ((18.4, 19.0), (21.1, 21.5)),
        "ruhig": False,
        "betriebswahl": 6,
        "grenze_steuerung": 18.0,
    }
    basis.update(felder)
    return lage(m, raum=None, **basis)


def test_heizbedarf_unter_der_einschaltschwelle_holt_nur_ww_zurueck(m, w):
    e = m.entscheiden(_heizbedarf(m), nur_ww(m, timedelta(hours=3)), w)
    assert [a.art for a in e.aktionen] == ["zurueck"]
    assert "16,7" in e.begruendung and "17,0" in e.begruendung


def test_heizbedarf_ueber_der_einschaltschwelle_haelt_nur_ww(m, w):
    e = m.entscheiden(_heizbedarf(m, at=17.2), nur_ww(m, timedelta(hours=3)), w)
    assert e.aktionen == ()


def test_ruhige_thermostate_unter_der_einschaltschwelle_halten_nur_ww(m, w):
    e = m.entscheiden(_heizbedarf(m, ruhig=True), nur_ww(m, timedelta(hours=3)), w)
    assert e.aktionen == ()


def test_anforderung_bei_raeumen_ueber_ziel_haelt_nur_ww(m, w):
    stand = _heizbedarf(m, raeume=((19.2, 19.0), (21.6, 21.5)))
    assert m.entscheiden(stand, nur_ww(m, timedelta(hours=3)), w).aktionen == ()


def test_nur_ww_misst_gegen_den_gemerkten_sollwert(m, w):
    stand = lage(m, soll=5.0, raum=19.9, betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(hours=3)), w)
    assert [a.art for a in e.aktionen] == ["zurueck"]


# --- Sonnentag ---------------------------------------------------------------
def test_sonnentag_senkt_ab(m, w):
    e = m.entscheiden(lage(m), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.SONNENTAG
    (aktion,) = e.aktionen
    assert aktion.art == "absenken"
    assert aktion.soll == 19.5
    assert aktion.minuten == 400
    assert e.gedaechtnis.absenkung_ziel == UNTERGANG - timedelta(hours=2)
    assert "16:55" in e.begruendung


@pytest.mark.parametrize(
    ("gedaempft", "soll"),
    [(10.0, 19.5), (9.0, 19.5), (7.0, 20.0), (5.0, 20.0), (2.0, 20.5), (0.0, 20.5)],
)
def test_sonnentag_senkt_bei_kaelte_weniger_ab(m, w, gedaempft, soll):
    stand = lage(m, at=gedaempft, at_gedaempft=gedaempft)
    (aktion,) = m.entscheiden(stand, m.Gedaechtnis(), w).aktionen
    assert aktion.soll == soll


def _absenkung_auf_pfad(m, w, vh, pfad, soll):
    """Die erste Entscheidung mit Raumsoll-Vorgabe auf einem der Absenkpfade."""
    raum = soll + 0.2
    if pfad == "abwesend":
        return m.entscheiden(lage(m, soll=soll, raum=raum, abwesend=True), m.Gedaechtnis(), w)
    if pfad == "vorausschau":
        stand = lage(m, **MILD, soll=soll, raum=raum, vorhersage=_vh(vh, "absenkung"))
        return m.entscheiden(stand, m.Gedaechtnis(), w)
    start = m.entscheiden(lage(m, soll=soll, raum=raum), m.Gedaechtnis(), w)
    if pfad == "sonne":
        return start
    spaeter = MORGEN + timedelta(minutes=401)
    return m.entscheiden(lage(m, jetzt=spaeter, soll=soll, raum=raum), start.gedaechtnis, w)


@pytest.mark.parametrize("soll", [20.7, 21.0, 21.3])
@pytest.mark.parametrize("pfad", ["abwesend", "sonne", "verlaengert", "vorausschau"])
def test_absenkziele_halten_bereich_und_raster_der_steuerung(m, w, vh, pfad, soll):
    """`3/4` Raumtemperatur-Vorgabe nimmt 6 bis 30 °C in 0,5 K; das Gedächtnis kennt den geschriebenen Wert."""
    e = _absenkung_auf_pfad(m, w, vh, pfad, soll)
    (aktion,) = [a for a in e.aktionen if a.art == "absenken"]
    assert aktion.soll >= m.VORGABE_MIN
    assert (aktion.soll * 2).is_integer()
    assert aktion.soll <= soll
    assert e.gedaechtnis.absenkung_soll == aktion.soll


def test_vorgabe_begrenzen_rundet_ohne_gleitkommafehler(m):
    assert m.vorgabe_begrenzen(20.6 - 0.1) == 20.5
    assert m.vorgabe_begrenzen(17.7) == 17.5
    assert m.vorgabe_begrenzen(3.0) == m.VORGABE_MIN
    assert m.vorgabe_begrenzen(35.0) == m.VORGABE_MAX


def test_kleinere_absenkung_steht_in_der_begruendung(m, w):
    stand = lage(m, at=5.0, at_gedaempft=5.0)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.begruendung.endswith("Gedämpfte AT 5,0\u202f°C – Absenkung nur 1,0 K.")
    assert e.gedaechtnis.absenkung_soll == 20.0


def test_volle_absenkung_ab_einstellbarer_temperatur(m, w):
    stand = lage(m, at=5.0, at_gedaempft=5.0)
    e = m.entscheiden(stand, m.Gedaechtnis(), replace(w, sonne_voll_at=5.0))
    assert e.aktionen[0].soll == 19.5
    assert "nur" not in e.begruendung


def test_verlaengerung_folgt_der_kaelte(m, w):
    alt = sonnentag(m, absenkung_ziel=UNTERGANG - timedelta(hours=2), absenkung_soll=19.5)
    stand = lage(m, jetzt=MORGEN + timedelta(hours=3, minutes=1), at_gedaempft=5.0)
    (aktion,) = m.entscheiden(stand, alt, w).aktionen
    assert aktion.art == "absenken"
    assert aktion.soll == 20.0


def test_vor_dem_fruehesten_beginn_keine_neue_absenkung(m, w):
    e = m.entscheiden(lage(m, fruehester_beginn=MORGEN + timedelta(minutes=30)), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.PROGRAMM
    assert e.aktionen == ()


def test_ohne_sperre_beginnt_der_sonnentag_auch_frueh(m, w):
    e = m.entscheiden(lage(m, jetzt=MORGEN - timedelta(hours=5)), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.SONNENTAG


def test_liefernde_vorrangquelle_wartet_nicht_auf_den_beginn(m, w):
    stand = lage(
        m,
        fruehester_beginn=MORGEN + timedelta(hours=2),
        sonnenquote=10.0,
        vorrang_laeuft=True,
        vorrang_minuten=30.0,
    )
    assert m.entscheiden(stand, m.Gedaechtnis(), w).zustand == m.Zustand.SONNENTAG


def test_kurzer_resttag_gibt_kurze_absenkung(m, w):
    stand = lage(m, jetzt=datetime(2026, 9, 27, 15, 0, tzinfo=TZ))
    (aktion,) = m.entscheiden(stand, m.Gedaechtnis(), w).aktionen
    assert aktion.minuten == 115


def test_zu_spaet_am_tag_keine_absenkung(m, w):
    stand = lage(m, jetzt=datetime(2026, 9, 27, 16, 30, tzinfo=TZ))
    assert m.entscheiden(stand, m.Gedaechtnis(), w).aktionen == ()


def test_zu_wenig_sonne_keine_absenkung(m, w):
    e = m.entscheiden(lage(m, sonnenquote=45.0), m.Gedaechtnis(), w)
    assert e.aktionen == ()
    assert "45 %" in e.begruendung


def test_kuehler_raum_keine_absenkung(m, w):
    e = m.entscheiden(lage(m, raum=20.6), m.Gedaechtnis(), w)
    assert e.aktionen == ()


def test_absenkung_wird_einmal_verlaengert(m, w):
    start = m.entscheiden(lage(m), m.Gedaechtnis(), w).gedaechtnis
    spaeter = MORGEN + timedelta(minutes=401)
    e = m.entscheiden(lage(m, jetzt=spaeter, raum=21.2, soll=19.5), start, w)
    (aktion,) = e.aktionen
    assert aktion.art == "absenken"
    assert aktion.soll == 19.5
    assert aktion.minuten == int((UNTERGANG - timedelta(hours=2) - spaeter).total_seconds() // 60)
    assert e.gedaechtnis.verlaengert is True
    noch_spaeter = spaeter + timedelta(minutes=aktion.minuten + 1)
    ende = m.entscheiden(lage(m, jetzt=noch_spaeter), e.gedaechtnis, w)
    assert ende.aktionen == ()
    assert ende.gedaechtnis.absenkung_art is None


def test_laufende_absenkung_nennt_das_geschriebene_ziel(m, w):
    start = m.entscheiden(lage(m), m.Gedaechtnis(), w)
    (aktion,) = start.aktionen
    staerker = replace(w, absenkung_k=w.absenkung_k + 0.5)
    e = m.entscheiden(lage(m, jetzt=MORGEN + timedelta(hours=1)), start.gedaechtnis, staerker)
    assert e.aktionen == ()
    assert f"{aktion.soll:.1f}".replace(".", ",") in e.begruendung


def test_verlaengerung_merkt_das_neue_ziel(m, w):
    start = m.entscheiden(lage(m), m.Gedaechtnis(), w).gedaechtnis
    spaeter = MORGEN + timedelta(minutes=401)
    e = m.entscheiden(lage(m, jetzt=spaeter, raum=21.2, soll=19.5), start, w)
    (aktion,) = e.aktionen
    assert e.gedaechtnis.absenkung_soll == aktion.soll


def test_gedaechtnis_ohne_geschriebenes_ziel_bleibt_lesbar(m):
    g = m.gedaechtnis_aus_dict({"absenkung_art": m.SONNE, "absenkung_basis": 21.0})
    assert g.absenkung_soll is None
    assert m.gedaechtnis_aus_dict(
        m.gedaechtnis_als_dict(replace(g, absenkung_soll=19.5))
    ) == replace(g, absenkung_soll=19.5)


def test_kuehler_raum_beendet_den_sonnentag(m, w):
    start = m.entscheiden(lage(m), m.Gedaechtnis(), w).gedaechtnis
    stand = lage(m, jetzt=MORGEN + timedelta(hours=2), raum=20.1, soll=19.5)
    e = m.entscheiden(stand, start, w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.gedaechtnis.absenkung_art is None


def test_starke_stufe_braucht_milde_aussenluft(m, w):
    stark = replace(w, stark=True)
    lg = lage(m, sonnenquote=90.0, raum=22.5, at=3.5, ruhig=True)
    e = m.entscheiden(lg, m.Gedaechtnis(), stark)
    assert e.zustand != m.Zustand.NUR_WW


def test_nur_ww_endet_wenn_es_seit_einer_stunde_kalt_ist(m, w):
    g = nur_ww(m, timedelta(hours=30))
    lg = lage(m, at=8.0, at_vor_einer_stunde=9.0, at_gedaempft=16.5, ruhig=None)
    e = m.entscheiden(lg, g, w)
    assert [a.art for a in e.aktionen] == ["zurueck"]


def test_starke_stufe_schaltet_nur_ww_bis_sonnenuntergang(m, w):
    stark = replace(w, stark=True)
    stand = lage(m, raum=22.2, sonnenquote=85.0, at=18.0)
    e = m.entscheiden(stand, m.Gedaechtnis(), stark)
    assert [a.art for a in e.aktionen] == ["nur_ww"]
    assert e.gedaechtnis.stark_bis == UNTERGANG
    abend = m.entscheiden(lage(m, jetzt=UNTERGANG, raum=21.5, betriebswahl=6), e.gedaechtnis, stark)
    assert [a.art for a in abend.aktionen] == ["zurueck"]


# --- Abwesenheit -------------------------------------------------------------
def test_abwesenheit_senkt_ab_und_endet_bei_rueckkehr(m, w):
    weg = m.entscheiden(lage(m, abwesend=True), m.Gedaechtnis(), w)
    (aktion,) = weg.aktionen
    assert (aktion.art, aktion.soll, aktion.minuten) == ("absenken", 18.0, 400)
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), soll=18.0)
    zurueck = m.entscheiden(stand, weg.gedaechtnis, w)
    assert [a.art for a in zurueck.aktionen] == ["absenkung_ende"]


def test_laufende_abwesenheit_schreibt_nicht_erneut(m, w):
    weg = m.entscheiden(lage(m, abwesend=True), m.Gedaechtnis(), w).gedaechtnis
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), abwesend=True, soll=18.0)
    e = m.entscheiden(stand, weg, w)
    assert e.zustand == m.Zustand.ABWESEND
    assert e.aktionen == ()


# --- Speichern ---------------------------------------------------------------
def test_gedaechtnis_uebersteht_den_store(m, w):
    g = m.entscheiden(lage(m), m.Gedaechtnis(), w).gedaechtnis
    assert m.gedaechtnis_aus_dict(m.gedaechtnis_als_dict(g)) == g


def test_kaputtes_gedaechtnis_wird_leer(m):
    assert m.gedaechtnis_aus_dict({"saison_seit": "kein datum", "unbekannt": 1}) == m.Gedaechtnis()
    assert m.gedaechtnis_aus_dict(None) == m.Gedaechtnis()


def test_wechsel_auf_nur_ww_beendet_laufende_absenkung(m, w):
    warm = lage(m, at=17.5, jetzt=MORGEN + timedelta(hours=1), at_gedaempft=18.5, betriebswahl=3)
    e = m.entscheiden(warm, sonnentag(m), w)
    assert e.zustand == m.Zustand.NUR_WW
    assert [a.art for a in e.aktionen] == ["absenkung_ende", "nur_ww"]


# --- Räume gegen ihr eigenes Ziel --------------------------------------------
def test_raeume_am_eigenen_ziel_erlauben_den_sonnentag(m, w):
    """Ohne Raumfühler am Heizkreis ist der Sollwert nur eine Verschiebung der Heizkurve."""
    stand = lage(m, raum=20.7, soll=22.0, raeume=((20.4, 20.5), (21.0, 21.0)))
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.SONNENTAG
    assert e.aktionen[0].soll == 20.5


def test_kaeltester_raum_zaehlt_gegen_sein_ziel(m, w):
    stand = lage(
        m,
        raum=20.0,
        soll=22.0,
        raeume=((22.0, 20.0), (19.0, 20.0)),
        raum_art="minimum",
    )
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.aktionen == ()
    assert "−1,0 K" in e.begruendung


def test_raum_ohne_eigenes_ziel_misst_gegen_den_sollwert(m, w):
    stand = lage(m, raum=20.6, soll=21.0, raeume=((20.6, None),))
    assert m.entscheiden(stand, m.Gedaechtnis(), w).aktionen == ()


def test_nur_ww_endet_wenn_ein_raum_unter_sein_ziel_faellt(m, w):
    stand = lage(m, raum=21.5, soll=22.0, raeume=((19.2, 20.5),), betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(hours=3)), w)
    assert [a.art for a in e.aktionen] == ["zurueck"]


def test_nur_ww_bleibt_wenn_die_raeume_ihr_ziel_halten(m, w):
    stand = lage(m, raum=20.4, soll=22.0, raeume=((20.4, 20.5),), betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(hours=3)), w)
    assert e.zustand == m.Zustand.NUR_WW
    assert e.aktionen == ()


def test_waermeanforderung_verhindert_nur_ww(m, w):
    stand = lage(m, fruehester_beginn=SPAET, at_gedaempft=18.5, ruhig=False)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.aktionen == ()
    assert "fordern Wärme an" in e.begruendung


def test_ruhige_raeume_erlauben_nur_ww(m, w):
    e = m.entscheiden(lage(m, at=17.5, at_gedaempft=18.5, ruhig=True), m.Gedaechtnis(), w)
    assert [a.art for a in e.aktionen] == ["nur_ww"]


def test_ausgeschalteter_sonnentag_senkt_nicht_ab(m, w):
    e = m.entscheiden(lage(m), m.Gedaechtnis(), replace(w, sonnentag=False))
    assert e.zustand == m.Zustand.PROGRAMM
    assert e.aktionen == ()


def test_ausschalten_beendet_einen_laufenden_sonnentag(m, w):
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), soll=19.5)
    e = m.entscheiden(stand, sonnentag(m), replace(w, sonnentag=False))
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.gedaechtnis.absenkung_art is None


def test_waermeanforderung_verhindert_nur_ww_am_sehr_sonnigen_tag(m, w):
    stand = lage(m, raum=22.2, sonnenquote=85.0, ruhig=False, at=18.0)
    e = m.entscheiden(stand, m.Gedaechtnis(), replace(w, stark=True))
    assert [a.art for a in e.aktionen] == ["absenken"]


def test_waermeanforderung_beendet_nur_ww_des_sonnentags(m, w):
    stark = replace(w, stark=True)
    start = m.entscheiden(
        lage(m, raum=22.2, sonnenquote=85.0, at=18.0),
        m.Gedaechtnis(),
        stark,
    )
    stand = lage(m, jetzt=MORGEN + timedelta(hours=2), raum=22.0, betriebswahl=6, ruhig=False)
    e = m.entscheiden(stand, start.gedaechtnis, stark)
    assert [a.art for a in e.aktionen] == ["zurueck"]


@pytest.mark.parametrize("betriebsart", [5, 6, 9, 10, 11])
def test_sonderbetrieb_der_steuerung_setzt_die_automatik_aus(m, w, betriebsart):
    """Estrich, Urlaub, Hand-, Test- und Kaminkehrerbetrieb laufen über `3/50` weiter im Programm."""
    stand = lage(m, at_gedaempft=18.5, betriebsart=betriebsart)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.PAUSIERT
    assert e.aktionen == ()


def test_warmwasserladung_ist_kein_sonderbetrieb(m, w):
    e = m.entscheiden(lage(m, betriebsart=3), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.SONNENTAG


def test_im_absenkbetrieb_beginnt_kein_sonnentag(m, w):
    e = m.entscheiden(lage(m, betriebsart=2), m.Gedaechtnis(), w)
    assert all(a.art != "absenken" for a in e.aktionen)


# --- Befristete Vorgabe, die nicht von der Automatik stammt -------------------
# App, Bediengerät oder Klima-Karte schreiben `3/4` + `2/10`; `2/9` zeigt dann 4.
FREMD = {"betriebsart": 4, "soll": 24.0, "raeume": ((22.0, 21.5),)}


@pytest.mark.parametrize("felder", [{}, {"restzeit": 120.0}, {"betriebsart": 1, "restzeit": 120.0}])
def test_fremde_vorgabe_wird_nicht_abgesenkt(m, w, felder):
    e = m.entscheiden(lage(m, **{**FREMD, **felder}), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.PAUSIERT
    assert e.aktionen == ()
    assert "Vorgabe" in e.begruendung


def test_fremde_vorgabe_nennt_sollwert_und_ende(m, w):
    e = m.entscheiden(lage(m, **FREMD, restzeit=120.0), m.Gedaechtnis(), w)
    assert e.begruendung == "Vorgabe 24,0\u202f°C an der Steuerung bis 09:00 – keine Eingriffe."


def test_fremde_vorgabe_verhindert_die_heizpause(m, w):
    stand = lage(m, **{**FREMD, **TRUEB, "soll": 24.0, "raeume": ((23.0, 21.5),)}, restzeit=300.0)
    assert m.entscheiden(stand, m.Gedaechtnis(), w).aktionen == ()


def test_fremde_vorgabe_verhindert_nur_ww_und_abwesenheit(m, w):
    warm = lage(m, at=17.5, at_gedaempft=18.2, mittel_heute=None, restzeit=60.0, betriebsart=4)
    assert m.entscheiden(warm, m.Gedaechtnis(), w).aktionen == ()
    weg = lage(m, abwesend=True, restzeit=60.0, betriebsart=4)
    assert m.entscheiden(weg, m.Gedaechtnis(), w).aktionen == ()


def test_abgelaufene_vorgabe_gibt_die_regel_frei(m, w):
    e = m.entscheiden(lage(m, **FREMD, restzeit=0.0), m.Gedaechtnis(), w)
    assert [a.art for a in e.aktionen] == ["absenken"]


def test_ueberschriebene_eigene_absenkung_wird_nicht_beendet(m, w):
    """Die Restzeit passt nicht zur eigenen Absenkung: Die Vorgabe gilt als fremd."""
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), raum=19.0, restzeit=300.0, betriebsart=4)
    e = m.entscheiden(stand, sonnentag(m, absenkung_soll=19.5), w)
    assert e.aktionen == ()
    assert e.zustand == m.Zustand.PAUSIERT


def test_kalter_raum_beendet_keine_fremde_vorgabe(m, w):
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), raum=15.5, restzeit=300.0, betriebsart=4)
    e = m.entscheiden(stand, sonnentag(m, absenkung_soll=19.5), w)
    assert e.zustand == m.Zustand.SICHERHEIT
    assert e.aktionen == ()


@pytest.mark.parametrize("restzeit", [None, 0.0, 3.0])
def test_eigene_absenkung_mit_vorgabe_an_der_steuerung_verlaengert_weiter(m, w, restzeit):
    alt = sonnentag(m, absenkung_ziel=UNTERGANG - timedelta(hours=2), absenkung_soll=19.5)
    stand = lage(m, jetzt=MORGEN + timedelta(hours=3, minutes=1), betriebsart=4, restzeit=restzeit)
    assert [a.art for a in m.entscheiden(stand, alt, w).aktionen] == ["absenken"]


def test_eigene_absenkung_endet_trotz_vorgabe_an_der_steuerung(m, w):
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), raum=19.0, restzeit=118.0, betriebsart=4)
    e = m.entscheiden(stand, sonnentag(m, absenkung_soll=19.5), w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]


def test_fremde_vorgabe_nach_abgelaufener_eigener_wird_nicht_verlaengert(m, w):
    alt = sonnentag(m, absenkung_ziel=UNTERGANG - timedelta(hours=2), absenkung_soll=19.5)
    stand = lage(m, jetzt=MORGEN + timedelta(hours=3, minutes=1), betriebsart=4, restzeit=90.0)
    assert m.entscheiden(stand, alt, w).aktionen == ()


def test_nur_ww_endet_bei_fremder_vorgabe_ohne_heizpause(m, w):
    g = replace(nur_ww(m, timedelta(hours=1)), stark_bis=MORGEN + timedelta(hours=8))
    jetzt = MORGEN + timedelta(hours=9)
    stand = lage(m, **MILD, jetzt=jetzt, betriebswahl=6, betriebsart=4, restzeit=60.0)
    assert [a.art for a in m.entscheiden(stand, g, w).aktionen] == ["zurueck"]


# --- Wärmequellen mit Vorrang vor dem Kessel -----------------------------------
def lange_absenkung(m):
    return replace(sonnentag(m), absenkung_bis=MORGEN + timedelta(hours=6))


def test_liefernde_vorrangquelle_bestaetigt_den_sonnentag(m, w):
    stand = lage(m, sonnenquote=40.0, vorrang_laeuft=True, vorrang_name="Solaranlage")
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.SONNENTAG
    assert e.begruendung.startswith("Solaranlage liefert")


# --- Heizpause ---------------------------------------------------------------
@pytest.mark.parametrize(
    ("at", "erwartet"),
    [
        (25.0, 17.0),  # Deckel: unten (16) + 1
        (17.9, 16.0),  # AT − 1,5 = 16,4, auf 0,5 abgerundet
        (16.9, 15.0),
        (6.0, 6.0),  # Untergrenze der Vorgabe
        (None, None),
    ],
)
def test_pause_soll_liegt_knapp_unter_der_at_der_steuerung(m, w, at, erwartet):
    # Grenze 17 (Steuerung), Hysterese 1 → Rückkehr unter 16.
    assert m.pause_soll(lage(m, at_steuerung=at), w) == erwartet


def pause(m, **felder):
    werte = {
        "absenkung_art": m.PAUSE,
        "absenkung_von": MORGEN,
        "absenkung_bis": MORGEN + timedelta(minutes=400),
        "absenkung_basis": 21.0,
        "absenkung_soll": 17.0,
    }
    werte.update(felder)
    return m.Gedaechtnis(**werte)


MILD = {"at": 18.5, "at_steuerung": 18.5, "mittel_heute": 17.5, "ruhig": True}


@pytest.mark.parametrize(
    ("g", "erwartet"),
    [
        ("leer", "PROGRAMM"),
        ("nur_ww", "NUR_WW"),
        ("pause", "HEIZPAUSE"),
        ("sonne", "SONNENTAG"),
        ("abgelaufen", "PROGRAMM"),
    ],
)
def test_zustand_aus_dem_gedaechtnis(m, g, erwartet):
    gedaechtnisse = {
        "leer": m.Gedaechtnis(),
        "nur_ww": nur_ww(m, timedelta(hours=1)),
        "pause": pause(m),
        "sonne": sonnentag(m),
        "abgelaufen": replace(sonnentag(m), absenkung_bis=MORGEN + timedelta(minutes=10)),
    }
    assert m.zustand_aus(gedaechtnisse[g], MORGEN + timedelta(minutes=30)) == m.Zustand[erwartet]


def test_milder_tag_beginnt_die_heizpause(m, w):
    e = m.entscheiden(lage(m, **MILD), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.HEIZPAUSE
    assert [(a.art, a.soll, a.minuten) for a in e.aktionen] == [("pause", 17.0, 400)]
    assert e.gedaechtnis.absenkung_art == m.PAUSE
    assert e.gedaechtnis.saison == m.HEIZEN


@pytest.mark.parametrize(
    "abweichung",
    [
        {"at_steuerung": 17.0},  # unter unten + 1,5
        {"ruhig": False},
        {"raum": 20.4},  # 0,6 K unter Ziel
        {"betriebswahl": 0},
        {"absenkung_moeglich": False},
        {"mittel_heute": 12.0, "at_gedaempft": 11.8, "sonnenquote": 30.0},
    ],
)
def test_ohne_bedingung_keine_heizpause(m, w, abweichung):
    e = m.entscheiden(lage(m, **{**MILD, **abweichung}), m.Gedaechtnis(), w)
    assert all(a.art != "pause" for a in e.aktionen)


@pytest.mark.parametrize(
    ("jetzt", "pause"),
    [(MORGEN, True), (UNTERGANG - timedelta(hours=1), False), (MORGEN - timedelta(hours=5), False)],
)
def test_sonne_als_anlass_der_heizpause_gilt_nur_bei_tag(m, w, jetzt, pause):
    nur_sonne = {**MILD, "mittel_heute": 12.0, "at_gedaempft": 11.8, "sonnenquote": 90.0}
    e = m.entscheiden(
        lage(m, **nur_sonne, jetzt=jetzt, fruehester_beginn=AUFGANG), m.Gedaechtnis(), w
    )
    assert any(a.art == "pause" for a in e.aktionen) is pause


# Trüb und mild, die Räume deutlich über Ziel, kein Thermostat fordert Wärme an.
TRUEB = {
    "at": 13.5,
    "at_steuerung": 13.5,
    "at_gedaempft": 13.0,
    "mittel_heute": 13.0,
    "sonnenquote": 15.0,
    "raum": 22.2,
    "ruhig": True,
}


def test_milder_trueber_tag_mit_warmen_raeumen_beginnt_die_heizpause(m, w):
    e = m.entscheiden(lage(m, **TRUEB), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.HEIZPAUSE
    assert [(a.art, a.soll) for a in e.aktionen] == [("pause", 12.0)]
    assert e.begruendung.startswith("Räume +1,2 K über Ziel")


@pytest.mark.parametrize(
    "abweichung",
    [
        {"raum": 21.8},  # nur 0,8 K über Ziel
        {"ruhig": None},  # ohne Thermostate kein Beleg, dass die Räume nichts brauchen
        {"at_steuerung": 11.5},  # unter dem milden Band
    ],
)
def test_ohne_warme_raeume_bei_milder_at_keine_heizpause(m, w, abweichung):
    e = m.entscheiden(lage(m, **{**TRUEB, **abweichung}), m.Gedaechtnis(), w)
    assert all(a.art != "pause" for a in e.aktionen)


def test_nach_einer_beendeten_pause_heute_keine_neue(m, w):
    g = m.Gedaechtnis(pause_sperre=MORGEN.date().isoformat())
    e = m.entscheiden(lage(m, **MILD), g, w)
    assert all(a.art != "pause" for a in e.aktionen)


def _abgesenkt(m):
    return m.Gedaechtnis(
        absenkung_art=m.ABWESEND,
        absenkung_von=MORGEN - timedelta(minutes=300),
        absenkung_bis=MORGEN + timedelta(minutes=100),
        absenkung_basis=21.0,
        absenkung_soll=18.0,
    )


@pytest.mark.parametrize("minuten", [0, 97])
def test_unbekannte_anwesenheit_beendet_und_verlaengert_nichts(m, w, minuten):
    stand = lage(m, jetzt=MORGEN + timedelta(minutes=minuten), soll=18.0, abwesend=None)
    e = m.entscheiden(stand, _abgesenkt(m), w)
    assert (e.zustand, e.aktionen, e.gedaechtnis) == (m.Zustand.ABWESEND, (), _abgesenkt(m))
    assert e.begruendung == "Anwesenheit unbekannt – abgesenkt bis 08:40."


def test_mit_unbekannter_anwesenheit_beginnt_keine_absenkung(m, w):
    grau = {"sonnenquote": 10.0, "abwesend": None}
    assert m.entscheiden(lage(m, **grau), m.Gedaechtnis(), w).aktionen == ()
    # Auch nach dem Ablauf nicht: Danach gilt wieder das Programm.
    e = m.entscheiden(lage(m, **grau, jetzt=MORGEN + timedelta(minutes=101)), _abgesenkt(m), w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())
    assert e.gedaechtnis.absenkung_art is None


def test_rueckkehr_beendet_die_absenkung_sofort(m, w):
    e = m.entscheiden(lage(m, soll=18.0, abwesend=False), _abgesenkt(m), w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.begruendung == "Wieder jemand zu Hause – Absenkung beendet."


def test_tiefere_abwesenheit_bleibt_vor_der_heizpause(m, w):
    g = m.Gedaechtnis(
        absenkung_art=m.ABWESEND,
        absenkung_von=MORGEN - timedelta(hours=1),
        absenkung_bis=MORGEN + timedelta(hours=5),
        absenkung_basis=21.0,
        absenkung_soll=16.5,
    )
    e = m.entscheiden(lage(m, **MILD, abwesend=True), g, w)
    assert e.zustand == m.Zustand.ABWESEND
    assert e.aktionen == ()
    assert e.gedaechtnis.absenkung_soll == 16.5


def test_beginnende_abwesenheit_unter_dem_pausenziel_geht_vor(m, w):
    e = m.entscheiden(lage(m, **MILD, abwesend=True, soll=19.5, raum=19.6), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.ABWESEND
    assert [(a.art, a.soll) for a in e.aktionen] == [("absenken", 16.5)]


def test_laufende_pause_wartet(m, w):
    e = m.entscheiden(lage(m, **MILD, jetzt=MORGEN + timedelta(hours=1), vl_soll=0.0), pause(m), w)
    assert e.zustand == m.Zustand.HEIZPAUSE
    assert e.aktionen == ()


def test_pause_wird_kurz_vor_ablauf_erneuert(m, w):
    jetzt = MORGEN + timedelta(minutes=380)
    e = m.entscheiden(lage(m, **MILD, jetzt=jetzt, vl_soll=0.0), pause(m), w)
    assert [(a.art, a.minuten, a.erneuern) for a in e.aktionen] == [("pause", 400, True)]
    assert e.gedaechtnis.absenkung_bis == jetzt + timedelta(minutes=400)


def test_erneuern_senkt_den_sollwert_nie(m, w):
    jetzt = MORGEN + timedelta(minutes=380)
    felder = {**MILD, "at": 16.5, "at_steuerung": 16.5, "jetzt": jetzt}
    e = m.entscheiden(lage(m, **felder), pause(m), w)
    assert [(a.art, a.soll, a.erneuern) for a in e.aktionen] == [("pause", 17.0, True)]
    assert e.gedaechtnis.absenkung_soll == 17.0


def test_pause_rueckt_bei_steigender_at_nach(m, w):
    g = pause(m, absenkung_soll=12.0)
    e = m.entscheiden(lage(m, **MILD, jetzt=MORGEN + timedelta(hours=1)), g, w)
    assert [(a.art, a.soll, a.erneuern) for a in e.aktionen] == [("pause", 17.0, True)]


@pytest.mark.parametrize(
    "abweichung",
    [
        {"raum": 20.0},  # 1 K unter Ziel, rueckkehr_k 0,8
        {"ruhig": False},
        {"vl_soll": 35.0},  # Steuerung heizt wieder
    ],
)
def test_pause_endet(m, w, abweichung):
    jetzt = MORGEN + timedelta(hours=1)
    stand = lage(m, **{**MILD, "jetzt": jetzt, "sonnenquote": 40.0, **abweichung})
    e = m.entscheiden(stand, pause(m), w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.gedaechtnis.absenkung_art is None
    assert e.gedaechtnis.pause_sperre == jetzt.date().isoformat()


# Grenze 17 (Steuerung), Hysterese 1 → Rückkehr unter 16.
def _kuehl(m, at, **felder):
    """Eine laufende Pause eine Stunde nach Beginn, trüb, die Räume am Ziel."""
    werte = {**MILD, "jetzt": MORGEN + timedelta(hours=1), "sonnenquote": 15.0, "vl_soll": 0.0}
    return lage(m, **{**werte, "at": at, "at_steuerung": at, **felder})


@pytest.mark.parametrize(
    ("geschrieben", "at", "endet"),
    [
        (17.0, 16.0, False),  # an der Rückkehrgrenze
        (17.0, 15.9, True),
        (19.0, 15.9, True),  # höher geschrieben: Die Rückkehrgrenze gilt trotzdem
        (16.0, 16.0, False),  # kältester üblicher Beginn: AT 17,5 °C
        (16.0, 15.9, True),
        (15.5, 15.9, False),  # Beginn bei AT 17 °C, darunter gilt der Raumsoll
        (15.5, 14.4, True),
        (12.0, 11.0, False),  # im milden Band bei 13,5 °C begonnen
        (12.0, 10.9, True),
        (None, 16.0, False),
        (None, 15.9, True),
    ],
)
def test_fallende_at_beendet_die_pause(m, w, geschrieben, at, endet):
    e = m.entscheiden(_kuehl(m, at), pause(m, absenkung_soll=geschrieben), w)
    assert [a.art for a in e.aktionen] == (["absenkung_ende"] if endet else [])
    assert (e.gedaechtnis.absenkung_art is None) is endet


@pytest.mark.parametrize(("at", "endet"), [(4.0, False), (3.9, True)])
def test_am_unteren_anschlag_endet_die_pause_unter_dem_milden_band(m, w, at, endet):
    """Heizgrenze 10 °C, mildes Band ab 5 °C: 6,0 °C ist geschrieben, gleich bei welcher AT."""
    stand = _kuehl(m, at, grenze_steuerung=10.0)
    e = m.entscheiden(stand, pause(m, absenkung_soll=m.VORGABE_MIN), w)
    assert [a.art for a in e.aktionen] == (["absenkung_ende"] if endet else [])


def test_das_ende_bei_kaelte_nennt_seinen_grund_und_sperrt_den_tag(m, w):
    e = m.entscheiden(_kuehl(m, 15.4), pause(m), w)
    assert e.begruendung == "Außen 15,4\u202f°C unter 16,0\u202f°C – Heizpause beendet."
    # Wärmt es am selben Tag wieder auf, beginnt keine neue Pause.
    spaeter = lage(m, **MILD, jetzt=MORGEN + timedelta(hours=5))
    folge = m.entscheiden(spaeter, e.gedaechtnis, w)
    assert all(a.art != "pause" for a in folge.aktionen)


def test_bei_kaelte_wird_die_pause_kurz_vor_ablauf_nicht_verlaengert(m, w):
    jetzt = MORGEN + timedelta(minutes=380)
    e = m.entscheiden(_kuehl(m, 14.0, jetzt=jetzt), pause(m), w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]


def test_steigende_at_hebt_auch_das_ende_der_pause(m, w):
    """Mild bei 13,5 °C begonnen, mittags 18,5 °C: Abends endet sie an der Rückkehrgrenze."""
    g = m.entscheiden(lage(m, **TRUEB), m.Gedaechtnis(), w).gedaechtnis
    mittags = lage(m, **MILD, jetzt=MORGEN + timedelta(hours=5), vl_soll=0.0)
    g = m.entscheiden(mittags, g, w).gedaechtnis
    assert g.absenkung_soll == 17.0
    e = m.entscheiden(_kuehl(m, 15.9, jetzt=MORGEN + timedelta(hours=11)), g, w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]


@pytest.mark.parametrize(
    "felder",
    [
        {"at": 13.5, "raum": 22.2, "sonnenquote": 15.0},  # warme Räume im milden Band
        {"at": 13.0, "at_prognose": (18.0, 18.5)},  # die Prognose trägt, kältester Beginn
        {"at": 17.5, "mittel_heute": 17.5},  # Tagesmittel, kältester Beginn
        {"at": 17.5, "sonnenquote": 85.0, "jetzt": MORGEN + timedelta(hours=2)},
        {
            "at": 17.5,
            "sonnenquote": 15.0,
            "vorrang_laeuft": True,
            "vorrang_minuten": 90.0,
        },
        # Niedrige Heizgrenze: Der Raumsoll steht schon am unteren Anschlag der Vorgabe.
        {"at": 5.0, "raum": 22.2, "grenze_steuerung": 10.0},
    ],
    ids=["raeume", "prognose", "tagesmittel", "sonne", "vorrang", "anschlag"],
)
def test_eine_eben_begonnene_pause_haelt_eine_etwas_kaeltere_at_aus(m, w, felder):
    basis = {"ruhig": True, "sonnenquote": 15.0, "mittel_heute": 12.0, **felder}
    basis["at_steuerung"] = basis["at"]
    beginn = m.entscheiden(lage(m, **basis), m.Gedaechtnis(), w)
    assert [a.art for a in beginn.aktionen] == ["pause"]
    # Ein halbes Kelvin kälter und der Anlass ist vorbei: Die Pause läuft unverändert weiter.
    danach = _kuehl(m, basis["at"] - 0.5, grenze_steuerung=basis.get("grenze_steuerung", 17.0))
    danach = replace(danach, jetzt=beginn.gedaechtnis.absenkung_von + timedelta(minutes=5))
    e = m.entscheiden(danach, beginn.gedaechtnis, w)
    assert (e.zustand, e.aktionen) == (m.Zustand.HEIZPAUSE, ())
    assert e.gedaechtnis == beginn.gedaechtnis


def test_nach_nur_warmwasser_unter_der_rueckkehrgrenze_haelt_die_pause(m, w):
    """Nur Warmwasser endet bei 15 °C an der Kälte, warme Räume tragen danach die Pause."""
    kuehl = {"at": 15.0, "at_steuerung": 15.0, "at_vor_einer_stunde": 15.0, "raum": 22.2}
    stand = lage(m, **{**TRUEB, **kuehl}, betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(hours=1)), w)
    assert [a.art for a in e.aktionen] == ["zurueck", "pause"]
    assert m.entscheiden(_kuehl(m, 14.5), e.gedaechtnis, w).aktionen == ()
    ende = m.entscheiden(_kuehl(m, 12.4), e.gedaechtnis, w)
    assert [a.art for a in ende.aktionen] == ["absenkung_ende"]


def test_bei_fremdwaerme_folgt_auf_das_ende_bei_kaelte_die_absenkung(m, w):
    stand = _kuehl(m, 15.0, vorrang_laeuft=True, vorrang_minuten=90.0)
    e = m.entscheiden(stand, pause(m, absenkung_anlass="vorrang"), w)
    assert [a.art for a in e.aktionen] == ["absenken"]
    assert e.begruendung.startswith("Außen 15,0\u202f°C unter 16,0\u202f°C – Heizpause beendet. ")


def test_ohne_at_der_steuerung_laeuft_die_pause_aus(m, w):
    """Ohne den Wert endet nichts vorzeitig, verlängert wird aber auch nicht."""
    ohne = _kuehl(m, 5.0, at_steuerung=None)
    assert m.entscheiden(ohne, pause(m), w).zustand == m.Zustand.HEIZPAUSE
    knapp = replace(ohne, jetzt=MORGEN + timedelta(minutes=390))
    assert m.entscheiden(knapp, pause(m), w).aktionen == ()
    vorbei = replace(ohne, jetzt=MORGEN + timedelta(minutes=401))
    e = m.entscheiden(vorbei, pause(m), w)
    assert (e.zustand, e.gedaechtnis.absenkung_art) == (m.Zustand.PROGRAMM, None)


def test_ohne_wettervorhersage_endet_die_pause_trotzdem_bei_kaelte(m, w):
    stand = _kuehl(m, 15.0, daten_ok=False, prognose_ok=False)
    assert [a.art for a in m.entscheiden(stand, pause(m), w).aktionen] == ["absenkung_ende"]


def test_mit_lauter_abgeschalteten_raeumen_endet_die_pause_an_der_at(m, w):
    """Ohne Raum mit Ziel beendet sonst nichts die Pause."""
    stand = _kuehl(m, 15.0, raum=None, aus=(18.0,))
    assert [a.art for a in m.entscheiden(stand, pause(m), w).aktionen] == ["absenkung_ende"]


def test_endet_die_pause_folgt_der_sonnentag_wenn_er_passt(m, w):
    g = pause(m)
    stand = lage(m, **{**MILD, "ruhig": False}, jetzt=MORGEN + timedelta(hours=3), sonnenquote=85.0)
    e = m.entscheiden(stand, g, w)
    assert e.zustand == m.Zustand.SONNENTAG
    assert [a.art for a in e.aktionen] == ["absenken"]
    assert e.gedaechtnis.absenkung_art == m.SONNE
    assert e.begruendung.startswith("Thermostate fordern Wärme an – Heizpause beendet. ")


def test_folgt_auf_die_pause_ein_eingriff_liegt_ihr_ende_allein_bei(m, w):
    """Darf der Sonnentag nicht geschrieben werden, endet die Pause trotzdem."""
    e = m.entscheiden(_kuehl(m, 12.0, sonnenquote=90.0), pause(m), w)
    assert (e.zustand, [a.art for a in e.aktionen]) == (m.Zustand.SONNENTAG, ["absenken"])
    assert (e.ende.zustand, [a.art for a in e.ende.aktionen]) == (
        m.Zustand.PROGRAMM,
        ["absenkung_ende"],
    )
    assert e.ende.begruendung == "Außen 12,0\u202f°C unter 16,0\u202f°C – Heizpause beendet."
    assert e.ende.gedaechtnis == m.Gedaechtnis(pause_sperre="2026-09-27")


@pytest.mark.parametrize("sonnenquote", [15.0, 90.0])
def test_ist_niemand_da_folgt_auf_die_pause_die_abwesenheit(m, w, sonnenquote):
    stand = _kuehl(m, 12.0, abwesend=True, sonnenquote=sonnenquote)
    e = m.entscheiden(stand, pause(m), w)
    assert e.zustand == m.Zustand.ABWESEND
    assert [(a.art, a.soll, a.minuten) for a in e.aktionen] == [("absenken", 18.0, 400)]
    assert e.begruendung == (
        "Außen 12,0\u202f°C unter 16,0\u202f°C – Heizpause beendet. "
        "Niemand zu Hause – 18,0\u202f°C bis 14:40."
    )
    assert e.gedaechtnis.pause_sperre == "2026-09-27"
    assert [a.art for a in e.ende.aktionen] == ["absenkung_ende"]


def test_im_absenkbetrieb_beginnt_nur_warmwasser_erst_mit_dem_ziel_des_tages(m, w):
    """19 °C liegen über dem Absenksoll 17, aber unter dem Tagessoll 21 °C; ein eigenes Ziel gilt immer."""
    warm = {"at_gedaempft": 19.0, "at": 18.5, "at_steuerung": 18.5, "soll": 17.0}

    def zustand(**mehr):
        stand = lage(m, **{**warm, "sonnenquote": None, **mehr})
        return m.entscheiden(stand, m.Gedaechtnis(), w).zustand

    nachts = {"betriebsart": m.ABSENKBETRIEB}
    assert zustand(raum=19.0, **nachts) != m.Zustand.NUR_WW
    assert zustand(raum=19.0, betriebsart=1) == m.Zustand.NUR_WW
    assert zustand(raeume=((19.0, 19.0),), **nachts) == m.Zustand.NUR_WW


@pytest.mark.parametrize(
    ("felder", "gemerkt"),
    [
        # Nachts zeigt `1/1` 16 °C; am Tag will das Zeitprogramm 21 °C, mehr als die Räume haben.
        ({"soll": 16.0, "raum": 19.0, "tagessoll": 21.0}, None),
        ({"soll": 16.0, "raum": 21.0, "tagessoll": 21.0}, 21.0),
        ({"soll": 21.0, "raum": 21.0, "tagessoll": 21.0}, 21.0),
        # Heizt das Zeitprogramm nur am Wochenende, nennt es davor den Wert von `3/53` Absenkbetrieb.
        ({"soll": 16.0, "raum": 19.0, "tagessoll": 16.0, "absenkbetrieb": 16.0}, None),
        (
            {
                "soll": 16.5,
                "raum": 19.0,
                "tagessoll": 16.5,
                "absenkbetrieb": 16.0,
                "behaglichkeit": 0.5,
            },
            None,
        ),
        ({"soll": 16.0, "raum": 22.0, "tagessoll": 22.0, "absenkbetrieb": 16.0}, 22.0),
        # Ohne Zeitprogramm trennt `3/53` Absenkbetrieb Tag und Nacht, `3/58` hebt beide an.
        ({"soll": 16.0, "raum": 19.0, "absenkbetrieb": 16.0}, None),
        ({"soll": 16.5, "raum": 19.0, "absenkbetrieb": 16.0, "behaglichkeit": 0.5}, None),
        ({"soll": 21.0, "raum": 21.0, "absenkbetrieb": 16.0}, 21.0),
        ({"soll": 16.0, "raum": 19.0}, None),
        # Ein eigenes Ziel braucht den Raumsollwert nicht.
        ({"soll": 16.0, "raeume": ((21.0, 21.0),), "tagessoll": 21.0}, 16.0),
        # Alle Thermostate aus: Eingeschaltet messen die Räume wieder am gemerkten Ziel.
        ({"soll": 16.0, "raeume": (), "aus": (21.0,), "tagessoll": 21.0}, 21.0),
    ],
)
@pytest.mark.parametrize("betriebsart", [0, 8, 3])
def test_im_standby_misst_nur_warmwasser_am_ziel_des_tages(m, w, betriebsart, felder, gemerkt):
    warm = {"at_gedaempft": 19.0, "at": 18.5, "at_steuerung": 18.5, "sonnenquote": None}
    stand = lage(m, **warm, betriebsart=betriebsart, **felder)
    g = m.entscheiden(stand, m.Gedaechtnis(), w).gedaechtnis
    assert (g.saison == m.NUR_WW, g.saison_soll) == (gemerkt is not None, gemerkt)


@pytest.mark.parametrize(("nachts", "gemerkt"), [(True, None), (False, 21.0)])
def test_nach_einer_pause_zaehlt_nur_ihr_bezug_vom_tag(m, w, nachts, gemerkt):
    """Den Kreis hat die Pause abgeschaltet; ob ihr Bezug vom Tag stammt, steht im Gedächtnis."""
    warm = {"at_gedaempft": 19.0, "at": 18.5, "at_steuerung": 18.5, "sonnenquote": None}
    stand = lage(m, **warm, betriebsart=4, soll=15.0, jetzt=MORGEN + timedelta(hours=1))
    g = pause(m, absenkung_nachts=nachts, absenkung_basis=16.0 if nachts else 21.0)
    neu = m.entscheiden(stand, g, w).gedaechtnis
    assert neu.saison_soll == gemerkt


def test_eine_pause_aus_der_nacht_laeuft_ab_und_wird_nicht_verlaengert(m, w):
    """Ihr Bezug kann der Absenksoll sein; danach zeigt `1/1` wieder das Ziel des Programms."""
    stand = lage(m, **MILD, jetzt=MORGEN + timedelta(minutes=380), vl_soll=0.0)
    nachts = m.entscheiden(stand, pause(m, absenkung_nachts=True), w)
    assert (nachts.zustand, nachts.aktionen) == (m.Zustand.HEIZPAUSE, ())
    tags = m.entscheiden(stand, pause(m), w)
    assert [a.erneuern for a in tags.aktionen] == [True]


@pytest.mark.parametrize("felder", [{"abwesend": True}, {"sonnenquote": 90.0}])
def test_nach_einer_pause_aus_der_nacht_geht_es_erst_ins_programm(m, w, felder):
    """Ihr Bezug ist der Absenksoll 18 °C; am Tag ergäbe er 15 statt 18 °C."""
    nachts = {"jetzt": MORGEN - timedelta(hours=6), "betriebsart": m.ABSENKBETRIEB, "soll": 18.0}
    g = m.entscheiden(lage(m, **{**TRUEB, **nachts}), m.Gedaechtnis(), w).gedaechtnis
    assert (g.absenkung_art, g.absenkung_basis, g.absenkung_nachts) == (m.PAUSE, 18.0, True)
    assert m.gedaechtnis_aus_dict(m.gedaechtnis_als_dict(g)) == g
    e = m.entscheiden(_kuehl(m, 10.0, jetzt=MORGEN, **felder), g, w)
    assert (e.zustand, [a.art for a in e.aktionen]) == (m.Zustand.PROGRAMM, ["absenkung_ende"])
    assert e.gedaechtnis == m.Gedaechtnis(pause_sperre="2026-09-27")


# Die Vorgabe ist abgelaufen, die Räume liegen 1,6 K über Ziel und trügen eine neue Pause.
ABGELAUFEN = {"jetzt": MORGEN + timedelta(minutes=402), "raum": 22.6}


@pytest.mark.parametrize(
    "felder",
    [{"at": 14.5}, {"at": 16.5, "vl_soll": 35.0, "pausenende_zaehlt": True}],
    ids=["zu_kalt", "steuerung_heizt"],
)
def test_laeuft_die_pause_beim_zaehlen_ab_beginnt_heute_keine_neue(m, w, felder):
    felder = {**ABGELAUFEN, **felder}
    e = m.entscheiden(_kuehl(m, felder.pop("at"), **felder), pause(m), w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())
    assert e.gedaechtnis == m.Gedaechtnis(pause_sperre="2026-09-27")


def test_laeuft_die_pause_ohne_ende_ab_darf_eine_neue_beginnen(m, w):
    e = m.entscheiden(_kuehl(m, 16.5, vl_soll=35.0, **ABGELAUFEN), pause(m), w)
    assert [a.art for a in e.aktionen] == ["pause"]


def test_eine_gestern_abgelaufene_pause_sperrt_heute_nicht(m, w):
    gestern = pause(
        m,
        absenkung_von=MORGEN - timedelta(minutes=1000),
        absenkung_bis=MORGEN - timedelta(minutes=600),
    )
    e = m.entscheiden(_kuehl(m, 14.5, raum=22.6), gestern, w)
    assert [a.art for a in e.aktionen] == ["pause"]


def test_kalte_raeume_beenden_die_pause_ohne_sonnentag(m, w):
    stand = lage(m, **MILD, raum=19.5, jetzt=MORGEN + timedelta(hours=3), sonnenquote=85.0)
    e = m.entscheiden(stand, pause(m), w)
    assert e.zustand == m.Zustand.PROGRAMM
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]


def test_pause_ohne_ende_im_gedaechtnis_bricht_nicht_ab(m, w):
    g = m.Gedaechtnis(absenkung_art=m.PAUSE, absenkung_soll=17.0)
    e = m.entscheiden(lage(m, fruehester_beginn=SPAET, **{**MILD, "at_steuerung": None}), g, w)
    assert e.zustand != m.Zustand.HEIZPAUSE
    assert e.aktionen == ()


def test_im_beobachten_beendet_der_vorlauf_die_pause_nicht(m, w):
    jetzt = MORGEN + timedelta(hours=1)
    e = m.entscheiden(lage(m, **MILD, jetzt=jetzt, vl_soll=35.0, beobachten=True), pause(m), w)
    assert e.aktionen == ()
    assert e.zustand == m.Zustand.HEIZPAUSE


def test_vorlauf_im_nachlauf_beendet_die_pause_nicht(m, w):
    jetzt = MORGEN + timedelta(minutes=5)
    e = m.entscheiden(lage(m, **MILD, jetzt=jetzt, vl_soll=42.0), pause(m), w)
    assert e.aktionen == ()


def test_kurzfassung_der_heizpause(m):
    assert (
        m.kurz(m.Zustand.HEIZPAUSE, m.Gedaechtnis(absenkung_soll=16.5))
        == "Heizpause · 16,5\u202f°C"
    )


def test_ende_des_starken_sonnentags_geht_in_die_heizpause(m, w):
    g = replace(nur_ww(m, timedelta(hours=1)), stark_bis=MORGEN + timedelta(hours=8))
    jetzt = MORGEN + timedelta(hours=9)
    e = m.entscheiden(lage(m, **MILD, jetzt=jetzt, betriebswahl=6), g, w)
    assert [a.art for a in e.aktionen] == ["zurueck", "pause"]
    assert e.zustand == m.Zustand.HEIZPAUSE
    assert e.gedaechtnis.saison == m.HEIZEN
    assert e.gedaechtnis.absenkung_art == m.PAUSE


def test_schweigt_die_steuerung_endet_nur_warmwasser_ohne_neue_heizpause(m, w):
    g = replace(nur_ww(m, timedelta(hours=1)), stark_bis=MORGEN + timedelta(hours=8))
    jetzt = MORGEN + timedelta(hours=9)
    e = m.entscheiden(lage(m, **MILD, jetzt=jetzt, betriebswahl=6, stumm=True), g, w)
    assert [a.art for a in e.aktionen] == ["zurueck"]
    assert e.zustand == m.Zustand.PROGRAMM


def test_schweigt_die_steuerung_verlaengert_sich_nur_laufendes(m, w):
    """Ein abgelaufener Sonnentag geht bis zu seinem Ziel weiter, ein neuer beginnt nicht."""
    g = sonnentag(m, absenkung_ziel=MORGEN + timedelta(hours=9))
    jetzt = MORGEN + timedelta(hours=3, minutes=5)
    weiter = m.entscheiden(lage(m, jetzt=jetzt, stumm=True), g, w)
    neu = m.entscheiden(lage(m, jetzt=jetzt, stumm=True), m.Gedaechtnis(), w)
    assert [a.art for a in weiter.aktionen] == ["absenken"]
    assert (neu.zustand, neu.aktionen) == (m.Zustand.PROGRAMM, ())


def test_nach_beendeter_pause_gleitet_nur_ww_nicht_in_eine_neue(m, w):
    heute = MORGEN.date().isoformat()
    g = replace(
        nur_ww(m, timedelta(hours=1)), stark_bis=MORGEN + timedelta(hours=8), pause_sperre=heute
    )
    jetzt = MORGEN + timedelta(hours=9)
    e = m.entscheiden(lage(m, **MILD, jetzt=jetzt, betriebswahl=6), g, w)
    assert [a.art for a in e.aktionen] == ["zurueck"]
    assert e.gedaechtnis.pause_sperre == heute


def test_einstieg_in_nur_ww_behaelt_die_sperre(m, w):
    heute = MORGEN.date().isoformat()
    felder = {**MILD, "at_gedaempft": 19.0, "mittel_morgen": 17.5}
    e = m.entscheiden(lage(m, **felder), m.Gedaechtnis(pause_sperre=heute), w)
    assert [a.art for a in e.aktionen] == ["nur_ww"]
    assert e.gedaechtnis.pause_sperre == heute


def test_sicherheit_beendet_die_pause_und_sperrt_sie_fuer_heute(m, w):
    jetzt = MORGEN + timedelta(hours=1)
    e = m.entscheiden(lage(m, **{**MILD, "jetzt": jetzt, "raum": 15.5}), pause(m), w)
    assert e.zustand == m.Zustand.SICHERHEIT
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.gedaechtnis.pause_sperre == jetzt.date().isoformat()


def test_sicherheit_behaelt_eine_bestehende_sperre(m, w):
    g = m.Gedaechtnis(pause_sperre="2026-09-26")
    e = m.entscheiden(lage(m, raum=15.5), g, w)
    assert e.zustand == m.Zustand.SICHERHEIT
    assert e.gedaechtnis.pause_sperre == "2026-09-26"


def test_kalte_raeume_gehen_ohne_heizpause_ins_programm(m, w):
    e = m.entscheiden(
        lage(m, **{**MILD, "raum": 19.5}, betriebswahl=6), nur_ww(m, timedelta(hours=1)), w
    )
    assert [a.art for a in e.aktionen] == ["zurueck"]


def test_sicherheit_geht_nie_in_die_heizpause(m, w):
    e = m.entscheiden(
        lage(m, **{**MILD, "at": 2.0}, betriebswahl=6), nur_ww(m, timedelta(hours=1)), w
    )
    assert [a.art for a in e.aktionen] == ["zurueck"]


def test_vorrangtage_machen_einen_knapp_kuehlen_tag_mild(m, w):
    felder = {
        "at": 18.0,
        "at_steuerung": 18.0,
        "mittel_heute": 16.5,
        "mittel_morgen": 16.5,
        "minimum_bis_morgen": 16.5,
        "at_gedaempft": 15.0,
        "ruhig": True,
    }
    ohne = m.entscheiden(lage(m, **felder), m.Gedaechtnis(), w)
    mit = m.entscheiden(lage(m, **felder, vorrang_tage=2), m.Gedaechtnis(), w)
    assert "nur_ww" not in [a.art for a in ohne.aktionen]
    assert "nur_ww" in [a.art for a in mit.aktionen]
    assert (
        mit.begruendung == "Prognose heute und morgen im Mittel ab 16,0\u202f°C – nur Warmwasser."
    )


def test_vorrangquelle_ersetzt_eine_fehlende_sonnenquote(m, w):
    stand = lage(m, sonnenquote=None, vorrang_laeuft=True)
    assert [a.art for a in m.entscheiden(stand, m.Gedaechtnis(), w).aktionen] == ["absenken"]


def test_ohne_waerme_der_vorrangquellen_endet_der_sonnentag_nach_vier_stunden(m, w):
    spaeter = MORGEN + timedelta(hours=4)
    stand = lage(m, jetzt=spaeter, soll=19.5, vorrang_laeuft=False, vorrang_minuten=5.0)
    g = replace(lange_absenkung(m), absenkung_anlass="vorrang")
    e = m.entscheiden(stand, g, w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.gedaechtnis.absenkung_art is None


def test_mit_waerme_der_vorrangquellen_laeuft_der_sonnentag_weiter(m, w):
    spaeter = MORGEN + timedelta(hours=4)
    stand = lage(m, jetzt=spaeter, soll=19.5, vorrang_laeuft=True, vorrang_minuten=60.0)
    assert m.entscheiden(stand, lange_absenkung(m), w).aktionen == ()


def test_vor_vier_stunden_zaehlt_fehlende_waerme_nicht(m, w):
    stand = lage(m, jetzt=MORGEN + timedelta(hours=2), soll=19.5, vorrang_minuten=0.0)
    assert m.entscheiden(stand, lange_absenkung(m), w).aktionen == ()


# --- Ausgeschaltete Thermostate -----------------------------------------------
def test_ausgeschaltete_raeume_sind_kein_fehlender_messwert(m, w):
    stand = lage(m, at=17.5, at_gedaempft=18.5, raeume=(), aus=(19.0, 18.5))
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.NUR_WW
    assert stand.raum == 18.75


def test_ausgeschaltete_raeume_holen_nur_ww_nicht_zurueck(m, w):
    stand = lage(m, raeume=(), aus=(19.0,), betriebswahl=6)
    e = m.entscheiden(stand, nur_ww(m, timedelta(hours=3)), w)
    assert e.zustand == m.Zustand.NUR_WW
    assert e.aktionen == ()


def test_ausgeschalteter_raum_zaehlt_nicht_gegen_die_anderen(m, w):
    stand = lage(m, raeume=((21.0, 21.0),), aus=(15.0,))
    assert m.abweichung(stand, 22.0) == 0.0


# --- Heizgrenze der Steuerung --------------------------------------------------
def test_hohe_heizgrenze_der_steuerung_haelt_den_heizkreis_im_programm(m, w):
    stand = lage(
        m, fruehester_beginn=SPAET, mittel_heute=19.0, mittel_morgen=19.0, grenze_steuerung=20.0
    )
    assert m.entscheiden(stand, m.Gedaechtnis(), w).aktionen == ()


def test_niedrige_heizgrenze_der_steuerung_erlaubt_nur_ww(m, w):
    stand = lage(m, at=17.5, mittel_heute=19.0, mittel_morgen=19.0, grenze_steuerung=18.0)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert [a.art for a in e.aktionen] == ["nur_ww"]
    assert "18,0\u202f°C" in e.begruendung


def test_ohne_heizgrenze_der_steuerung_gilt_der_rueckfall(m, w):
    stand = lage(m, grenze_steuerung=None)
    assert m.grenze(stand, w) == m.HEIZGRENZE_RUECKFALL == 17.0


@pytest.mark.parametrize("wert", [-5.0, 45.0])
def test_unplausible_heizgrenze_gilt_als_fehlend(m, w, wert):
    assert m.grenze(lage(m, grenze_steuerung=wert), w) == m.HEIZGRENZE_RUECKFALL


def test_versatz_der_ausrichtung_verschiebt_die_heizgrenze(m, w):
    eco = replace(w, grenze_versatz=-2.0)
    stand = lage(m, at=17.5, mittel_heute=16.5, mittel_morgen=16.5, grenze_steuerung=18.0)
    assert m.grenze(stand, eco) == 16.0
    assert [a.art for a in m.entscheiden(stand, m.Gedaechtnis(), eco).aktionen] == ["nur_ww"]


# Merkmale deutscher Sätze: Umlaute und häufige kurze Wörter.
DEUTSCH = re.compile(
    r"[äöüÄÖÜß]|\b(und|der|die|das|nicht|bis|von|mit|keine|seit|oder|für|zum|zur|Uhr|heute|"
    r"Raum|Räume|Außen|Absenkung|Programm|Warmwasser|Sonnentag|Prognose|Heizpause)\b"
)


def test_jede_begruendung_kommt_auf_englisch_an(m, w):
    """Ein festes Zufallsraster über Lage und Gedächtnis; kein Satz bleibt deutsch."""
    texte = load_standalone("texte")
    englisch = texte.Woerterbuch("en")
    zufall = random.Random(7)
    gedaechtnisse = [
        m.Gedaechtnis(),
        nur_ww(m, timedelta(hours=1)),
        nur_ww(m, timedelta(hours=30)),
        replace(nur_ww(m, timedelta(hours=1)), stark_bis=UNTERGANG),
        replace(nur_ww(m, timedelta(hours=1)), stark_bis=MORGEN),
        sonnentag(m),
        replace(sonnentag(m), absenkung_bis=MORGEN - timedelta(minutes=1)),
        m.Gedaechtnis(
            absenkung_art=m.ABWESEND,
            absenkung_von=MORGEN,
            absenkung_bis=MORGEN + timedelta(hours=6),
        ),
        pause(m),
        pause(m, absenkung_soll=12.0),
    ]
    reste = set()
    for _ in range(4000):
        felder = {
            "jetzt": MORGEN + timedelta(hours=zufall.choice([0, 3, 7, 11.5, 13])),
            "at": zufall.choice([None, 2.0, 12.0, 15.5, 16.5, 20.0]),
            "at_gedaempft": zufall.choice([None, 11.8, 16.0, 20.0]),
            "raum": zufall.choice([None, 15.0, 19.5, 20.6, 21.4, 22.2, 23.5]),
            "ruhig": zufall.choice([None, True, False]),
            "sonnenquote": zufall.choice([None, 30.0, 78.0, 95.0]),
            "mittel_heute": zufall.choice([None, 12.0, 19.0]),
            "betriebswahl": zufall.choice([None, 0, 1, 6]),
            "betriebsart": zufall.choice([None, 5]),
            "daten_ok": zufall.random() > 0.1,
            "daten_fehlen_seit": zufall.choice([None, MORGEN - timedelta(hours=3)]),
            "fenster_offen": zufall.random() < 0.1,
            "abwesend": zufall.random() < 0.1,
            "pausiert_bis": zufall.choice([None, None, MORGEN + timedelta(hours=2)]),
            "fruehester_beginn": zufall.choice([None, MORGEN + timedelta(hours=2)]),
            "vorrang_laeuft": zufall.choice([None, True, False]),
            "vorrang_minuten": zufall.choice([None, 0.0, 120.0]),
            "vorrang_name": zufall.choice([None, "Solar"]),
            "at_steuerung": zufall.choice([None, 12.0, 17.0, 18.5, 22.0]),
            "vl_soll": zufall.choice([None, 0.0, 35.0]),
            "vorrang_tage": zufall.choice([None, 0, 2]),
        }
        e = m.entscheiden(lage(m, **felder), zufall.choice(gedaechtnisse), w)
        uebersetzt = englisch.satz(e.begruendung).replace("Solar", "")
        if DEUTSCH.search(uebersetzt):
            reste.add(e.begruendung)
    assert not reste, sorted(reste)


@pytest.mark.parametrize(
    ("zustand", "felder", "erwartet"),
    [
        ("SONNENTAG", {"absenkung_soll": 19.5}, "Sonnentag · 19,5\u202f°C"),
        ("SONNENTAG", {}, "Sonnentag"),
        ("ABWESEND", {"absenkung_soll": 18.0}, "Abwesend · 18,0\u202f°C"),
        ("NUR_WW", {}, "Nur Warmwasser"),
        ("PROGRAMM", {"absenkung_soll": 19.5}, None),
        ("AUS", {}, None),
    ],
)
def test_die_kurzfassung_nennt_zustand_und_geschriebenen_sollwert(m, zustand, felder, erwartet):
    assert m.kurz(m.Zustand[zustand], m.Gedaechtnis(**felder)) == erwartet


def test_die_kurzfassung_nennt_das_ende_der_pause(m):
    assert m.kurz(m.Zustand.PAUSIERT, m.Gedaechtnis(), MORGEN) == f"Pausiert bis {MORGEN:%H:%M}"


def test_jede_kurzfassung_kommt_auf_englisch_an(m):
    englisch = load_standalone("texte").Woerterbuch("en")
    gedaechtnis = m.Gedaechtnis(absenkung_soll=19.5)
    reste = {
        text
        for zustand in m.Zustand
        if (text := m.kurz(zustand, gedaechtnis, MORGEN)) and DEUTSCH.search(englisch.satz(text))
    }
    assert not reste, sorted(reste)


def test_programm_nennt_den_von_der_steuerung_ausgeschalteten_heizkreis(m, w):
    """Ohne Vorlauf-Soll heizt die Steuerung nicht; „heizt nach Programm“ wäre falsch."""
    felder = {"at": 17.6, "at_steuerung": 17.6, "vl_soll": 0.0, "ruhig": False}
    e = m.entscheiden(lage(m, fruehester_beginn=SPAET, **felder), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.PROGRAMM
    assert e.begruendung == (
        "Kein Eingriff – der Heizkreis ist an der Steuerung aus, AT 17,6\u202f°C. "
        "Die Räume fordern Wärme an."
    )


@pytest.mark.parametrize("betriebswahl", [0, 6])
def test_programm_nennt_den_per_betriebswahl_abgeschalteten_heizkreis(m, w, betriebswahl):
    """Standby oder WW-Betrieb an der Steuerung: Begründung und Marke sagen beide „aus“."""
    felder = {"at": 8.0, "at_steuerung": 8.0, "vl_soll": 35.0, "betriebswahl": betriebswahl}
    e = m.entscheiden(lage(m, fruehester_beginn=SPAET, **felder), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.PROGRAMM
    assert (
        e.begruendung == "Kein Eingriff – der Heizkreis ist an der Steuerung aus, AT 8,0\u202f°C."
    )


@pytest.mark.parametrize(
    ("sprache", "erwartet"),
    [
        (
            "en",
            "No intervention – the heating circuit is off at the controller, outdoor temp. 17.6\u202f°C.",
        ),
        (
            "nl",
            "Geen ingreep – het verwarmingscircuit staat uit op de regelaar, buitentemp. 17,6\u202f°C.",
        ),
    ],
)
def test_ausgeschalteter_heizkreis_auf_englisch_und_niederlaendisch(m, w, sprache, erwartet):
    felder = {"at": 17.6, "at_steuerung": 17.6, "vl_soll": 0.0}
    e = m.entscheiden(lage(m, fruehester_beginn=SPAET, **felder), m.Gedaechtnis(), w)
    assert load_standalone("texte").Woerterbuch(sprache).satz(e.begruendung) == erwartet


@pytest.mark.parametrize(
    ("sprache", "kalt", "unbekannt"),
    [
        (
            "en",
            "Outdoor 15.4\u202f°C below 16.0\u202f°C – heating pause ended.",
            "Presence unknown – set back until 08:40.",
        ),
        (
            "nl",
            "Buiten 15,4\u202f°C onder 16,0\u202f°C – verwarmingspauze beëindigd.",
            "Aanwezigheid onbekend – verlaagd tot 08:40.",
        ),
    ],
)
def test_ende_bei_kaelte_und_unbekannte_anwesenheit_uebersetzt(m, w, sprache, kalt, unbekannt):
    satz = load_standalone("texte").Woerterbuch(sprache).satz
    assert satz(m.entscheiden(_kuehl(m, 15.4), pause(m), w).begruendung) == kalt
    offen = m.entscheiden(lage(m, soll=18.0, abwesend=None), _abgesenkt(m), w)
    assert satz(offen.begruendung) == unbekannt


def test_programm_mit_vorlauf_heizt(m, w):
    e = m.entscheiden(lage(m, fruehester_beginn=SPAET, vl_soll=42.0), m.Gedaechtnis(), w)
    assert e.begruendung.startswith("Heizt nach Programm")


@pytest.mark.parametrize(("anlass", "endet"), [("quote", False), ("vorrang", True)])
def test_vorrangpruefung_beendet_nur_den_sonnentag_der_vorrangquelle(m, w, anlass, endet):
    g = replace(lange_absenkung(m), absenkung_anlass=anlass)
    lg = lage(m, jetzt=MORGEN + timedelta(hours=4, minutes=30), vorrang_minuten=0.0)
    e = m.entscheiden(lg, g, w)
    assert any(a.art == "absenkung_ende" for a in e.aktionen) is endet


# --- Vorausschau mit dem Hausmodell -------------------------------------------
@pytest.fixture(scope="module")
def vh(m):
    return load_standalone("automatik.vorhersage")


def _vh(vh, stufe, rueckkehr=False, stunden=10):
    bis = MORGEN + timedelta(hours=stunden)
    return vh.Vorhersage(stufe, bis, 20.9, (), 20.8, 0.2, rueckkehr)


def modell_absenkung(m, **felder):
    werte = {
        "absenkung_art": m.SONNE,
        "absenkung_von": MORGEN - timedelta(hours=1),
        "absenkung_bis": MORGEN + timedelta(hours=3),
        "absenkung_ziel": MORGEN + timedelta(hours=10),
        "absenkung_basis": 21.0,
        "absenkung_soll": 19.5,
        "absenkung_anlass": "modell",
    }
    werte.update(felder)
    return m.Gedaechtnis(**werte)


@pytest.mark.parametrize(
    ("stufe", "zustand", "art"),
    [
        ("pause", "HEIZPAUSE", "pause"),
        ("absenkung", "SONNENTAG", "absenken"),
        ("programm", "PROGRAMM", None),
    ],
)
def test_vorausschau_waehlt_die_stufe(m, w, vh, stufe, zustand, art):
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, stufe)), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand[zustand]
    assert [a.art for a in e.aktionen] == ([art] if art else [])
    if art:
        assert e.aktionen[0].minuten <= 600 and e.gedaechtnis.absenkung_anlass == "modell"
        assert e.gedaechtnis.absenkung_ziel == MORGEN + timedelta(hours=10)


def test_vorausschau_schreibt_den_sollwert_der_stufe(m, w, vh):
    pause_e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "pause")), m.Gedaechtnis(), w)
    absenk_e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "absenkung")), m.Gedaechtnis(), w)
    assert (pause_e.aktionen[0].soll, pause_e.aktionen[0].minuten) == (17.0, 400)
    assert absenk_e.aktionen[0].soll == round(21.0 - w.absenkung_k, 1)
    assert (
        pause_e.begruendung == "Räume halten laut Prognose bis 17:00 über 20,9\u202f°C – Heizpause."
    )


def test_vorausschau_endet_am_horizont(m, w, vh):
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "pause", stunden=3)), m.Gedaechtnis(), w)
    assert e.aktionen[0].minuten == 180


def test_horizont_unter_einer_stunde_beginnt_keine_stufe(m, w, vh):
    v = _vh(vh, "pause", stunden=0.5)
    e = m.entscheiden(lage(m, **MILD, vorhersage=v), m.Gedaechtnis(), w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())
    eigen = replace(pause(m), absenkung_anlass="modell")
    e = m.entscheiden(lage(m, **MILD, vorhersage=v), eigen, w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]


def test_rueckkehr_beendet_den_eingriff_des_modells(m, w, vh):
    g = replace(pause(m), absenkung_anlass="modell")
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "pause", rueckkehr=True)), g, w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.zustand == m.Zustand.PROGRAMM
    assert e.begruendung == "Raum 21,4\u202f°C weicht von der Vorhersage ab – zurück ins Programm."
    assert e.gedaechtnis.absenkung_art is None
    assert e.gedaechtnis.pause_sperre == MORGEN.date().isoformat()


def test_nach_der_rueckkehr_beginnt_heute_keine_neue_stufe(m, w, vh):
    g = m.Gedaechtnis(pause_sperre=MORGEN.date().isoformat())
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "pause")), g, w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())


def test_ohne_vorhersage_gilt_die_bisherige_regel(m, w):
    e = m.entscheiden(lage(m, **MILD), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.HEIZPAUSE  # wie test_milder_tag_beginnt_die_heizpause
    assert e.gedaechtnis.absenkung_anlass != m.ANLASS_MODELL


def test_heizpause_vermerkt_ihren_anlass(m, w):
    e = m.entscheiden(lage(m, **MILD), m.Gedaechtnis(), w)
    assert m.anlass(e.gedaechtnis) == "tagesmittel"


@pytest.mark.parametrize(
    ("felder", "erwartet"),
    [
        ({"saison": "nur_ww", "saison_grund": "gedaempft"}, "at_gedaempft"),
        ({"saison": "nur_ww", "saison_grund": "prognose"}, "tagesmittel"),
        ({"saison": "nur_ww", "stark_bis": datetime(2026, 9, 27, 18, tzinfo=TZ)}, "sonne"),
        ({"absenkung_art": "sonne", "absenkung_anlass": "quote"}, "sonne"),
        ({"absenkung_art": "sonne", "absenkung_anlass": "vorrang"}, "vorrang"),
        ({"absenkung_art": "pause", "absenkung_anlass": "modell"}, "hausmodell"),
        ({"absenkung_art": "abwesend"}, "abwesend"),
        ({"absenkung_art": "pause"}, None),
        ({}, None),
    ],
)
def test_anlass_aus_dem_gedaechtnis(m, felder, erwartet):
    assert m.anlass(m.Gedaechtnis(**felder)) == erwartet


def test_laufende_modellpause_mit_genug_rest_bleibt(m, w, vh):
    g = replace(pause(m), absenkung_anlass="modell")
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "pause")), g, w)
    assert (e.zustand, e.aktionen, e.gedaechtnis) == (m.Zustand.HEIZPAUSE, (), g)


def test_laufende_modellpause_kurz_vor_ablauf_wird_erneuert(m, w, vh):
    g = pause(m, absenkung_bis=MORGEN + timedelta(minutes=20), absenkung_anlass="modell")
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "pause")), g, w)
    assert [(a.art, a.erneuern, a.minuten) for a in e.aktionen] == [("pause", True, 400)]
    assert e.gedaechtnis.absenkung_von == MORGEN
    assert e.gedaechtnis.absenkung_bis == MORGEN + timedelta(minutes=400)


def test_modellabsenkung_wechselt_in_die_heizpause(m, w, vh):
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "pause")), modell_absenkung(m), w)
    assert [(a.art, a.erneuern) for a in e.aktionen] == [("pause", False)]
    assert e.zustand == m.Zustand.HEIZPAUSE
    assert (e.gedaechtnis.absenkung_art, e.gedaechtnis.absenkung_von) == (m.PAUSE, MORGEN)
    assert e.gedaechtnis.absenkung_basis == 21.0


def test_programm_beendet_die_modellabsenkung(m, w, vh):
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "programm")), modell_absenkung(m), w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.zustand == m.Zustand.PROGRAMM
    assert e.gedaechtnis.absenkung_art is None


def test_abwesenheit_geht_der_vorausschau_vor(m, w, vh):
    stand = lage(m, **MILD, abwesend=True, vorhersage=_vh(vh, "pause"))
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.ABWESEND
    assert e.gedaechtnis.absenkung_anlass is None


def test_laufende_pause_der_bisherigen_regel_endet_nach_ihren_bedingungen(m, w, vh):
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "programm")), pause(m), w)
    assert e.zustand == m.Zustand.HEIZPAUSE
    assert all(a.art != "absenkung_ende" for a in e.aktionen)
    assert e.gedaechtnis.absenkung_anlass is None


def test_mit_vorhersage_beginnt_kein_sonnentag_der_bisherigen_regel(m, w, vh):
    stand = lage(m, betriebswahl=1, vorhersage=_vh(vh, "programm"))
    assert m.entscheiden(stand, m.Gedaechtnis(), w).aktionen == ()


@pytest.mark.parametrize(
    ("stufe", "g", "rueckkehr", "stunden"),
    [
        ("pause", None, False, 10),
        ("absenkung", None, False, 10),
        ("programm", None, False, 10),
        ("programm", "eigen", False, 10),
        ("pause", "eigen", True, 10),
        ("pause", None, False, 0.5),
        ("pause", "eigen", False, 0.5),
    ],
)
@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_jede_begruendung_der_vorausschau_ist_uebersetzt(
    m, w, vh, stufe, g, rueckkehr, stunden, sprache
):
    alt = modell_absenkung(m) if g else m.Gedaechtnis()
    v = _vh(vh, stufe, rueckkehr=rueckkehr, stunden=stunden)
    e = m.entscheiden(lage(m, **MILD, vorhersage=v), alt, w)
    uebersetzt = load_standalone("texte").Woerterbuch(sprache).satz(e.begruendung)
    assert uebersetzt != e.begruendung
    if sprache == "en":
        assert not DEUTSCH.search(uebersetzt), uebersetzt


def test_programm_sperrt_nach_dem_ende_der_modellstufe_den_tag(m, w, vh):
    e = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "programm")), modell_absenkung(m), w)
    assert e.gedaechtnis.pause_sperre == MORGEN.date().isoformat()
    folge = m.entscheiden(lage(m, **MILD, vorhersage=_vh(vh, "pause")), e.gedaechtnis, w)
    assert folge.aktionen == ()


def test_modellpause_ohne_vorhersage_endet_vor_dem_horizont(m, w):
    abend = MORGEN.replace(hour=21, minute=35)
    g = pause(
        m,
        absenkung_von=MORGEN,
        absenkung_bis=abend + timedelta(minutes=10),
        absenkung_ziel=MORGEN.replace(hour=22, minute=0),
        absenkung_anlass="modell",
    )
    e = m.entscheiden(lage(m, **MILD, jetzt=abend), g, w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.gedaechtnis.absenkung_art is None


@pytest.mark.parametrize("prognose_ok", [True, False])
def test_modellpause_endet_nicht_an_der_at(m, w, prognose_ok):
    """Das Modell hat die fallende AT eingerechnet; ohne Vorhersage gilt weiter sein Horizont."""
    stand = _kuehl(m, 8.0, modell_freigegeben=True, prognose_ok=prognose_ok, daten_ok=prognose_ok)
    e = m.entscheiden(stand, _modellpause(m), w)
    assert e.aktionen == ()
    assert e.gedaechtnis == _modellpause(m)


def test_modellpause_ohne_vorhersage_wird_nicht_verlaengert(m, w):
    g = pause(
        m,
        absenkung_bis=MORGEN + timedelta(minutes=20),
        absenkung_ziel=MORGEN + timedelta(hours=10),
        absenkung_anlass="modell",
    )
    e = m.entscheiden(lage(m, **MILD), g, w)
    assert (e.zustand, e.aktionen, e.gedaechtnis) == (m.Zustand.HEIZPAUSE, (), g)


def test_abgelaufene_modellabsenkung_ohne_vorhersage_wird_nicht_verlaengert(m, w):
    g = modell_absenkung(m, absenkung_bis=MORGEN - timedelta(minutes=5))
    e = m.entscheiden(lage(m, **MILD), g, w)
    assert e.aktionen == ()
    assert e.gedaechtnis.absenkung_art is None


def test_modellpause_ohne_zielwert_der_pause_wird_nicht_verlaengert(m, w, vh):
    g = pause(
        m,
        absenkung_bis=MORGEN + timedelta(minutes=20),
        absenkung_ziel=MORGEN + timedelta(hours=10),
        absenkung_anlass="modell",
    )
    stand = lage(m, **{**MILD, "at_steuerung": None}, vorhersage=_vh(vh, "pause"))
    assert m.entscheiden(stand, g, w).aktionen == ()


def _modellpause(m):
    return pause(
        m,
        absenkung_bis=MORGEN + timedelta(minutes=300),
        absenkung_ziel=MORGEN + timedelta(hours=10),
        absenkung_anlass="modell",
    )


@pytest.mark.parametrize(
    ("felder", "grund"),
    [
        ({"raum": 20.0}, "Räume"),
        ({"ruhig": False}, "Thermostate fordern Wärme an"),
    ],
)
def test_modellpause_ohne_vorhersage_endet_bei_unkomfort(m, w, felder, grund):
    stand = lage(m, **{**MILD, **felder}, modell_freigegeben=True)
    e = m.entscheiden(stand, _modellpause(m), w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.zustand == m.Zustand.PROGRAMM
    assert e.gedaechtnis.absenkung_art is None
    assert e.gedaechtnis.pause_sperre == MORGEN.date().isoformat()
    assert grund in e.begruendung
    assert e.begruendung.endswith("Heizpause beendet.")
    folge = m.entscheiden(stand, e.gedaechtnis, w)
    assert folge.aktionen == ()


def test_modellpause_ohne_vorhersage_mit_ruhigen_raeumen_bleibt(m, w):
    stand = lage(m, **MILD, modell_freigegeben=True)
    g = _modellpause(m)
    e = m.entscheiden(stand, g, w)
    assert (e.zustand, e.aktionen, e.gedaechtnis) == (m.Zustand.HEIZPAUSE, (), g)


def test_modellabsenkung_ohne_vorhersage_endet_bei_zu_kalten_raeumen(m, w):
    stand = lage(m, **{**MILD, "raum": 20.0}, modell_freigegeben=True)
    e = m.entscheiden(stand, modell_absenkung(m), w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.gedaechtnis.absenkung_art is None
    assert e.gedaechtnis.pause_sperre == MORGEN.date().isoformat()
    assert e.begruendung.endswith("Absenkung beendet.")
    ruhig = m.entscheiden(lage(m, **MILD, modell_freigegeben=True), modell_absenkung(m), w)
    assert ruhig.aktionen == ()


@pytest.mark.parametrize("sprache", ["en", "nl"])
@pytest.mark.parametrize("art", ["pause", "absenkung"])
def test_unkomfort_begruendung_ohne_vorhersage_ist_uebersetzt(m, w, sprache, art):
    g = _modellpause(m) if art == "pause" else modell_absenkung(m)
    stand = lage(m, **{**MILD, "raum": 20.0, "ruhig": False}, modell_freigegeben=True)
    e = m.entscheiden(stand, g, w)
    uebersetzt = load_standalone("texte").Woerterbuch(sprache).satz(e.begruendung)
    assert uebersetzt != e.begruendung
    if sprache == "en":
        assert not DEUTSCH.search(uebersetzt), uebersetzt


@pytest.mark.parametrize(
    "abweichung", [{"werte": {"sonnentag": False}}, {"lage": {"betriebsart": 2}}]
)
def test_modellabsenkung_folgt_schalter_und_absenkbetrieb(m, w, vh, abweichung):
    werte = replace(w, **abweichung.get("werte", {}))
    stand = lage(m, **MILD, **abweichung.get("lage", {}), vorhersage=_vh(vh, "absenkung"))
    e = m.entscheiden(stand, m.Gedaechtnis(), werte)
    assert all(a.art != "absenken" for a in e.aktionen)
    assert e.gedaechtnis.absenkung_anlass is None
    pause_e = m.entscheiden(replace(stand, vorhersage=_vh(vh, "pause")), m.Gedaechtnis(), werte)
    assert [a.art for a in pause_e.aktionen] == ["pause"]


def test_ausgeschalteter_sonnentag_beendet_die_modellabsenkung(m, w, vh):
    stand = lage(m, **MILD, vorhersage=_vh(vh, "absenkung"))
    e = m.entscheiden(stand, modell_absenkung(m), replace(w, sonnentag=False))
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.begruendung == "Sonnentag ausgeschaltet – Absenkung beendet."


def test_nach_dem_horizont_beginnt_die_bisherige_regel_keine_pause(m, w):
    abend = MORGEN.replace(hour=21, minute=35)
    g = pause(
        m,
        absenkung_von=MORGEN,
        absenkung_bis=abend + timedelta(minutes=10),
        absenkung_ziel=MORGEN.replace(hour=22, minute=0),
        absenkung_anlass="modell",
    )
    stand = lage(m, **MILD, jetzt=abend, modell_freigegeben=True)
    ende = m.entscheiden(stand, g, w)
    assert [a.art for a in ende.aktionen] == ["absenkung_ende"]
    assert ende.gedaechtnis.pause_sperre == MORGEN.date().isoformat()
    danach = m.entscheiden(replace(stand, jetzt=abend + timedelta(minutes=5)), ende.gedaechtnis, w)
    assert danach.aktionen == ()


def test_freigegebenes_modell_ohne_vorhersage_beginnt_keine_alte_stufe(m, w):
    stand = lage(m, **MILD, modell_freigegeben=True)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())


def test_ohne_freigabe_beginnt_die_bisherige_regel_wie_bisher(m, w):
    e = m.entscheiden(lage(m, **MILD, modell_freigegeben=False), m.Gedaechtnis(), w)
    assert [(a.art, a.soll, a.minuten) for a in e.aktionen] == [("pause", 17.0, 400)]


@pytest.mark.parametrize("mit_vorhersage", [False, True])
@pytest.mark.parametrize(("pausensoll", "abwesend"), [(15.0, False), (19.0, True)])
def test_abwesenheit_ersetzt_nur_eine_hoehere_modellstufe(
    m, w, vh, mit_vorhersage, pausensoll, abwesend
):
    g = pause(
        m,
        absenkung_soll=pausensoll,
        absenkung_ziel=MORGEN + timedelta(hours=10),
        absenkung_anlass="modell",
    )
    v = _vh(vh, "pause") if mit_vorhersage else None
    stand = lage(m, **MILD, abwesend=True, vorhersage=v, modell_freigegeben=True)
    e = m.entscheiden(stand, g, w)
    if abwesend:
        assert e.zustand == m.Zustand.ABWESEND
        assert [(a.art, a.soll) for a in e.aktionen] == [("absenken", 18.0)]
    else:
        assert (e.zustand, e.aktionen, e.gedaechtnis) == (m.Zustand.HEIZPAUSE, (), g)


@pytest.mark.parametrize("abweichung", [{"sonnentag": False}, {"betriebsart": 2}])
def test_modellpause_endet_ohne_sonnentag_text_wenn_die_absenkung_verboten_ist(
    m, w, vh, abweichung
):
    werte = replace(w, sonnentag=abweichung.get("sonnentag", True))
    betriebsart = {"betriebsart": abweichung["betriebsart"]} if "betriebsart" in abweichung else {}
    stand = lage(m, **MILD, **betriebsart, vorhersage=_vh(vh, "absenkung"))
    g = replace(pause(m), absenkung_anlass="modell")
    e = m.entscheiden(stand, g, werte)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert (
        e.begruendung == "Die Heizpause hält laut Prognose nicht bis 17:00 – zurück ins Programm."
    )
    assert e.gedaechtnis.pause_sperre == MORGEN.date().isoformat()


@pytest.mark.parametrize(
    ("sonnentag", "betriebsart", "text"),
    [
        (True, 8, "Der Raumsollwert für den Tag ist noch nicht bekannt – kein Eingriff."),
        (True, 3, "Der Raumsollwert für den Tag ist noch nicht bekannt – kein Eingriff."),
        (False, 1, "Die Heizpause hält laut Prognose nicht bis 17:00 – kein Eingriff."),
    ],
)
def test_eine_verbotene_absenkung_nennt_ihren_grund(m, w, vh, sonnentag, betriebsart, text):
    """Gewählt ist die Absenkung, weil sie hält; ihr fehlt der Bezug, oder sie ist ausgeschaltet."""
    stand = lage(m, **MILD, betriebsart=betriebsart, vorhersage=_vh(vh, "absenkung"))
    e = m.entscheiden(stand, m.Gedaechtnis(), replace(w, sonnentag=sonnentag))
    assert (e.begruendung, e.aktionen) == (text, ())


def test_laufende_modellabsenkung_bleibt_im_absenkbetrieb(m, w, vh):
    g = modell_absenkung(m, absenkung_bis=MORGEN + timedelta(hours=2))
    stand = lage(m, **MILD, betriebsart=2, vorhersage=_vh(vh, "absenkung"))
    e = m.entscheiden(stand, g, w)
    assert (e.zustand, e.aktionen) == (m.Zustand.SONNENTAG, ())


@pytest.mark.parametrize("sprache", ["en", "nl"])
@pytest.mark.parametrize(("g", "sonnentag"), [(None, False), ("pause", False), (None, True)])
def test_verbotene_absenkung_ist_uebersetzt(m, w, vh, sprache, g, sonnentag):
    alt = replace(pause(m), absenkung_anlass="modell") if g else m.Gedaechtnis()
    stand = lage(m, **MILD, betriebsart=8, vorhersage=_vh(vh, "absenkung"))
    e = m.entscheiden(stand, alt, replace(w, sonnentag=sonnentag))
    uebersetzt = load_standalone("texte").Woerterbuch(sprache).satz(e.begruendung)
    assert uebersetzt != e.begruendung
    if sprache == "en":
        assert not DEUTSCH.search(uebersetzt), uebersetzt


# Nachts mild, laut Prognose bald über der Heizgrenze; die Räume am Ziel, kein Thermostat fordert.
BALD = {
    "jetzt": MORGEN - timedelta(hours=5),
    "fruehester_beginn": MORGEN,
    "at": 15.5,
    "at_steuerung": 15.5,
    "at_gedaempft": 14.0,
    "mittel_heute": 14.0,
    "sonnenquote": 10.0,
    "ruhig": True,
}


def test_bald_abschaltende_steuerung_beginnt_die_heizpause_auch_nachts(m, w):
    e = m.entscheiden(lage(m, **BALD, at_prognose=(18.2, 18.6)), m.Gedaechtnis(), w)
    assert e.zustand == m.Zustand.HEIZPAUSE
    assert e.begruendung.startswith("AT laut Prognose über 18,0\u202f°C")


@pytest.mark.parametrize("prognose", [(12.6, 12.3), (18.2, 18.6)])
def test_im_absenkbetrieb_beginnt_keine_pause_aus_der_prognose(m, w, prognose):
    """`3/2` TA Absenkbetrieb 5 °C: Der Kreis ist nachts aus, die Pause reichte bis in den Morgen."""
    stand = lage(m, **BALD, at_prognose=prognose, betriebsart=m.ABSENKBETRIEB, grenze_absenk=5.0)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())


@pytest.mark.parametrize("betriebsart", [0, 8, 3])
def test_ist_der_kreis_schon_aus_traegt_die_prognose_keine_pause(m, w, betriebsart):
    stand = lage(m, **BALD, at_prognose=(18.2, 18.6), betriebsart=betriebsart)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())


@pytest.mark.parametrize(("betriebsart", "nachts"), [(0, True), (8, True), (3, True), (1, False)])
def test_eine_pause_bei_abgeschaltetem_kreis_kann_nachts_begonnen_haben(m, w, betriebsart, nachts):
    stand = lage(m, **BALD, raum=22.4, betriebsart=betriebsart)
    g = m.entscheiden(stand, m.Gedaechtnis(), w).gedaechtnis
    assert (g.absenkung_art, g.absenkung_nachts) == (m.PAUSE, nachts)


def test_am_morgen_beginnt_bei_abgeschaltetem_kreis_kein_sonnentag(m, w):
    """Sein Bezug wäre der Absenksoll; die Abwesenheit danach hielte 15 °C."""
    stand = lage(m, soll=18.0, betriebsart=0)
    assert m.entscheiden(stand, m.Gedaechtnis(), w).aktionen == ()
    heizt = m.entscheiden(lage(m, betriebsart=1), m.Gedaechtnis(), w)
    assert heizt.zustand is m.Zustand.SONNENTAG


@pytest.mark.parametrize("betriebsart", [0, 4])
def test_eine_pause_vom_tag_geht_trotz_abgeschaltetem_kreis_direkt_weiter(m, w, betriebsart):
    """Den Kreis hat die Pause abgeschaltet; ein Umweg über das Programm kostete einen Schreibvorgang."""
    stand = _kuehl(m, 10.0, jetzt=MORGEN, abwesend=True, betriebsart=betriebsart)
    e = m.entscheiden(stand, pause(m), w)
    assert [(a.art, a.soll) for a in e.aktionen] == [("absenken", 18.0)]


def test_warme_raeume_beginnen_die_pause_auch_im_absenkbetrieb(m, w):
    stand = lage(m, **BALD, raum=22.4, at_prognose=(12.6, 12.3), betriebsart=m.ABSENKBETRIEB)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert [a.art for a in e.aktionen] == ["pause"]
    assert e.begruendung.startswith("Räume +1,4 K über Ziel")


@pytest.mark.parametrize("prognose", [(), (18.2,), (17.5, 18.6)])
def test_ohne_klare_prognose_kein_bald_aus(m, w, prognose):
    assert m.bald_aus(lage(m, **BALD, at_prognose=prognose), w) is None


@pytest.mark.parametrize(
    ("felder", "g", "erwartet"),
    [
        ({"betriebswahl": 1, "soll": 21.0}, None, (21.0, 0.4)),
        ({"betriebswahl": 6, "soll": 4.9}, None, (None, None)),
        ({"betriebswahl": 0, "soll": 4.9}, None, (None, None)),
        ({"betriebswahl": 6, "soll": 4.9}, "nur_ww", (21.0, 0.4)),
        ({"betriebswahl": 6, "soll": 4.9, "raeume": ((21.4, 21.0),)}, None, (None, 0.4)),
    ],
)
def test_raeume_zum_ziel_ohne_programm_ohne_frostschutz(m, felder, g, erwartet):
    gedaechtnis = nur_ww(m, timedelta(hours=1)) if g == "nur_ww" else m.Gedaechtnis()
    bezug, abstand = m.raeume_zum_ziel(lage(m, **felder), gedaechtnis)
    assert (bezug, None if abstand is None else round(abstand, 2)) == erwartet


def test_ohne_prognose_endet_ein_sehr_sonniger_tag_zur_gesetzten_zeit(m, w):
    alt = replace(nur_ww(m, timedelta(hours=2)), stark_bis=MORGEN + timedelta(hours=1))
    stand = lage(m, jetzt=MORGEN + timedelta(hours=2), daten_ok=False)
    e = m.entscheiden(stand, alt, w)
    assert e.zustand == m.Zustand.PROGRAMM
    assert [a.art for a in e.aktionen] == ["zurueck"]


def test_ohne_prognose_endet_nur_warmwasser_in_kalten_raeumen(m, w):
    stand = lage(m, raum=19.8, daten_ok=False)
    e = m.entscheiden(stand, nur_ww(m, timedelta(hours=2)), w)
    assert [a.art for a in e.aktionen] == ["zurueck"]


def test_ohne_prognose_bleibt_nur_warmwasser_ohne_anlass(m, w):
    alt = nur_ww(m, timedelta(hours=2))
    e = m.entscheiden(lage(m, daten_ok=False), alt, w)
    assert e.zustand == m.Zustand.KEINE_DATEN
    assert e.aktionen == ()
    assert e.gedaechtnis == alt


def test_ohne_prognose_endet_die_absenkung_in_kalten_raeumen(m, w):
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), raum=20.0, daten_ok=False)
    e = m.entscheiden(stand, sonnentag(m), w)
    assert e.zustand == m.Zustand.PROGRAMM
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.gedaechtnis.absenkung_art is None


def test_ohne_prognose_endet_die_heizpause_bei_waermebedarf(m, w):
    stand = lage(m, jetzt=MORGEN + timedelta(hours=1), ruhig=False, daten_ok=False)
    e = m.entscheiden(stand, pause(m), w)
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]
    assert e.gedaechtnis.pause_sperre == stand.jetzt.date().isoformat()


# --- Adaptive Heizkurve als unterste Stufe ----------------------------------
def kurve(m, **felder):
    werte = {
        "absenkung_art": m.KURVE,
        "absenkung_von": MORGEN - timedelta(hours=1),
        "absenkung_bis": MORGEN + timedelta(hours=2),
        "absenkung_basis": 22.0,
        "absenkung_soll": 21.0,
    }
    werte.update(felder)
    return m.Gedaechtnis(**werte)


def test_die_vorgabe_der_heizkurve_zeigt_ihren_zustand(m):
    g = kurve(m)
    assert m.zustand_aus(g, MORGEN) == m.Zustand.HEIZKURVE
    assert m.kurz(m.Zustand.HEIZKURVE, g) == "Heizkurve · 21,0\u202f°C"


def test_abwesend_ersetzt_die_heizkurve_und_rechnet_vom_programm(m, w):
    e = m.entscheiden(lage(m, soll=21.0, abwesend=True, sonnenquote=10.0), kurve(m), w)
    assert e.zustand == m.Zustand.ABWESEND
    assert e.aktionen[0].soll == 22.0 - m.ABWESEND_K
    assert e.gedaechtnis.absenkung_art == m.ABWESEND


def test_die_heizpause_ersetzt_die_heizkurve(m, w):
    e = m.entscheiden(lage(m, soll=21.0, raum=22.2, **MILD, sonnenquote=10.0), kurve(m), w)
    assert e.zustand == m.Zustand.HEIZPAUSE
    assert e.gedaechtnis.absenkung_basis == 22.0


def test_die_vorausschau_ersetzt_die_heizkurve(m, w, vh):
    e = m.entscheiden(lage(m, soll=21.0, **MILD, vorhersage=_vh(vh, "pause")), kurve(m), w)
    assert e.zustand == m.Zustand.HEIZPAUSE
    assert [a.art for a in e.aktionen] == ["pause"]


def test_der_sonnentag_ersetzt_die_heizkurve(m, w):
    e = m.entscheiden(lage(m, soll=21.0, raum=22.2, betriebsart=m.VORGABE), kurve(m), w)
    assert e.zustand == m.Zustand.SONNENTAG
    assert e.aktionen[0].soll == round(22.0 - w.absenkung_k, 1)


def test_der_starke_sonnentag_beendet_die_vorgabe_der_heizkurve(m, w):
    stand = lage(m, soll=21.0, raum=23.2, sonnenquote=85.0, at=18.0, betriebsart=m.VORGABE)
    e = m.entscheiden(stand, kurve(m), replace(w, stark=True))
    assert e.zustand == m.Zustand.NUR_WW
    assert [a.art for a in e.aktionen] == ["absenkung_ende", "nur_ww"]
    assert e.gedaechtnis.absenkung_art is None


def test_die_eigene_vorgabe_der_heizkurve_ist_keine_fremde(m, w):
    stand = lage(m, soll=21.0, betriebsart=m.VORGABE, restzeit=110.0, sonnenquote=10.0)
    e = m.entscheiden(stand, kurve(m), w)
    assert e.zustand == m.Zustand.PROGRAMM
    assert e.aktionen == ()


def test_nur_warmwasser_in_reichweite_sobald_die_thermostate_ruhig_waeren(m, w):
    warm = lage(m, at=20.0, at_gedaempft=19.5, ruhig=False, mittel_heute=18.0, mittel_morgen=18.0)
    assert m.entscheiden(warm, m.Gedaechtnis(), w).zustand != m.Zustand.NUR_WW
    assert m.nur_ww_in_reichweite(warm, m.Gedaechtnis(), w) is True
    assert m.nur_ww_in_reichweite(lage(m, at=5.0, at_gedaempft=5.0), m.Gedaechtnis(), w) is False


def test_der_dialogtext_zur_fremdwaerme_nennt_die_bedingungen_der_absenkung(m):
    """Fremdwärme macht den Tag zum Sonnentag; dessen übrige Bedingungen gelten weiter."""
    from pathlib import Path

    js = Path(__file__).parents[1] / "custom_components/heatnexus/frontend/teile/einrichtung.js"
    abschnitt = (
        js.read_text(encoding="utf-8")
        .split('"5 · Optional: Fremdwärme"')[1]
        .split('"6 · Optional')[0]
    )
    text = " ".join(re.findall(r'b\("([^"]+)"', abschnitt))
    letzter_beginn = m.VORLAUF_UNTERGANG + timedelta(minutes=m.MIN_MINUTEN)
    assert letzter_beginn == timedelta(hours=3)
    for teil in (
        "zählt der Tag als Sonnentag",
        "drei Stunden vor Sonnenuntergang",
        "Sonnentag ohne Hausmodell ab",
        "Heizpause",
    ):
        assert teil in text, teil
    assert "Sobald eine dieser Quellen liefert, senkt" not in text
    # Drei Stunden gelten für den Beginn; die Absenkung endet zwei Stunden vor Sonnenuntergang.
    assert "Absenkung beginnt nur bei eingeschaltetem Sonnentag" in text


@pytest.mark.parametrize(
    ("felder", "aus"),
    [
        ({"betriebswahl": 1, "vl_soll": 35.0}, False),
        ({"betriebswahl": 0, "vl_soll": 35.0}, True),  # Standby
        ({"betriebswahl": 6}, True),  # WW-Betrieb
        ({"betriebswahl": 1, "vl_soll": 0.0}, True),  # über der Heizgrenze der Steuerung
        ({"betriebswahl": 7, "vl_soll": 40.0}, False),  # Handbetrieb heizt
        # Während der Warmwasserladung stellt die Steuerung `3/50` selbst um.
        ({"betriebswahl": 6, "betriebsart": 3, "vl_soll": 35.0}, False),
        ({"betriebswahl": 0, "betriebsart": 17, "vl_soll": 35.0}, False),
        ({"betriebswahl": 6, "betriebsart": 18, "vl_soll": 35.0}, False),
        ({"betriebswahl": 6, "betriebsart": 18, "vl_soll": 0.0}, True),
    ],
)
def test_heizkreis_aus_folgt_betriebswahl_und_vorlauf_soll(m, felder, aus):
    assert m.heizkreis_aus(lage(m, **felder)) is aus
    assert m.heizkreis_aus(None) is False


@pytest.mark.parametrize(
    ("abwesend", "erwartet"), [(False, ["absenkung_ende"]), (None, []), (True, [])]
)
def test_heimkehr_beendet_die_absenkung_auch_ohne_wettervorhersage(m, w, abwesend, erwartet):
    stand = lage(m, soll=18.0, abwesend=abwesend, daten_ok=False, prognose_ok=False)
    e = m.entscheiden(stand, _abgesenkt(m), w)
    assert [a.art for a in e.aktionen] == erwartet


# `2/9` Betriebsart in der Nacht: Absenkbetrieb, durch die Heizgrenze aus, Warmwasserladung.
NACHTS = [2, 0, 8, 21, 3, 17, 18]


@pytest.mark.parametrize("betriebsart", NACHTS)
def test_abwesenheit_beginnt_erst_mit_dem_heizbetrieb(m, w, betriebsart):
    """Der Absenksoll als Bezug hielte sonst auch am Tag 15 statt 18 °C."""
    nachts = lage(m, soll=18.0, abwesend=True, betriebsart=betriebsart)
    e = m.entscheiden(nachts, m.Gedaechtnis(), w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())
    e = m.entscheiden(lage(m, abwesend=True), m.Gedaechtnis(), w)
    assert e.gedaechtnis.absenkung_soll == 18.0


def test_eine_abwesenheit_vom_tag_verlaengert_auch_nachts(m, w):
    abgelaufen = replace(_abgesenkt(m), absenkung_bis=MORGEN)
    stand = lage(m, soll=18.0, abwesend=True, betriebsart=m.ABSENKBETRIEB)
    e = m.entscheiden(stand, abgelaufen, w)
    assert [(a.art, a.soll) for a in e.aktionen] == [("absenken", 18.0)]


def test_eine_pause_aus_1_17_gilt_als_nachts_begonnen(m):
    """Der Stand kennt das Feld nicht; mit Absenksoll als Bezug folgten sonst 15 °C."""
    daten = m.gedaechtnis_als_dict(pause(m))
    assert m.gedaechtnis_aus_dict(daten) == pause(m)
    del daten["absenkung_nachts"]
    assert m.gedaechtnis_aus_dict(daten) == pause(m, absenkung_nachts=True)
    ohne = m.gedaechtnis_als_dict(_abgesenkt(m))
    del ohne["absenkung_nachts"]
    assert m.gedaechtnis_aus_dict(ohne) == _abgesenkt(m)


# --- Heizpause am Raumsoll Absenkbetrieb -------------------------------------
# `3/21` TA Heizbetrieb 18, `3/2` TA Absenkbetrieb 5, `3/53` Absenkbetrieb 14 °C; Rückkehr unter 17 °C.
def _absenk(m, at, **felder):
    werte = {
        "jetzt": MORGEN + timedelta(hours=1),
        "at": at,
        "at_steuerung": at,
        "mittel_heute": 12.0,
        "sonnenquote": 15.0,
        "raum": 21.0,
        "ruhig": True,
        "vl_soll": 0.0,
        "grenze_steuerung": 18.0,
        "grenze_absenk": 5.0,
        "absenkbetrieb": 14.0,
    }
    return lage(m, **{**werte, **felder})


WARMER_TAG = {"mittel_heute": 18.5}
WARME_RAEUME = {"raum": 22.5}


def _endet_unter(m, g, w, **felder):
    """Die höchste AT in Zehnteln, bei der die Pause endet, plus ein Zehntel."""
    for zehntel in range(250, -50, -1):
        stand = _absenk(m, zehntel / 10, **{"jetzt": MORGEN + timedelta(hours=3), **felder})
        if [a.art for a in m.entscheiden(stand, g, w).aktionen] == ["absenkung_ende"]:
            return (zehntel + 1) / 10
    return None


@pytest.mark.parametrize(
    ("felder", "erwartet"),
    [
        ({"absenkbetrieb": None}, 17.0),  # Steuerung ohne `3/53`: AT − 1,5
        ({}, 14.0),
        ({"absenkbetrieb": 14.3}, 14.0),
        ({"absenkbetrieb": 20.0, "at": 25.0}, 18.0),  # Rückkehrgrenze + 1
        ({"absenkbetrieb": 20.0, "at": 25.0, "grenze_steuerung": 22.0}, 18.0),  # fester Wert am UML
        ({"absenkbetrieb": 20.0, "at": 25.0, "grenze_steuerung": 22.0, "infinity": True}, 20.0),
        ({"at": 14.0}, 12.5),
    ],
)
def test_der_raumsoll_der_pause_liegt_hoechstens_am_absenkbetrieb(m, w, felder, erwartet):
    assert m.pause_soll(_absenk(m, **{"at": 18.5, **felder}), w) == erwartet


def test_pause_am_milden_tag_schaltet_ab_und_endet_nach_der_hoechsten_at(m, w):
    e = m.entscheiden(_absenk(m, 18.5, **WARMER_TAG), m.Gedaechtnis(), w)
    assert [(a.art, a.soll) for a in e.aktionen] == [("pause", 14.0)]
    assert _endet_unter(m, e.gedaechtnis, w) == 16.0


def test_steigt_die_at_endet_die_pause_frueher_ohne_neu_zu_schreiben(m, w):
    g = m.entscheiden(_absenk(m, 14.0, **WARME_RAEUME), m.Gedaechtnis(), w).gedaechtnis
    assert (g.absenkung_soll, _endet_unter(m, g, w)) == (12.5, 11.5)
    e = m.entscheiden(_absenk(m, 19.0, **WARMER_TAG), g, w)
    assert (e.zustand, e.aktionen) == (m.Zustand.HEIZPAUSE, ())
    # Fällt die AT danach, bleibt die höchste stehen.
    g = m.entscheiden(_absenk(m, 17.0), e.gedaechtnis, w).gedaechtnis
    assert _endet_unter(m, g, w) == 16.5


def test_nach_mildem_beginn_haelt_die_pause_ein_kelvin_kaelter_aus(m, w):
    g = m.entscheiden(_absenk(m, 14.0, **WARME_RAEUME), m.Gedaechtnis(), w).gedaechtnis
    e = m.entscheiden(_absenk(m, 13.0), g, w)
    assert (e.zustand, e.aktionen, e.gedaechtnis) == (m.Zustand.HEIZPAUSE, (), g)


def test_bei_niedriger_heizgrenze_gilt_derselbe_abstand(m, w):
    """Der Raumsoll steht am unteren Anschlag von 6 °C und sagt nichts über die AT beim Beginn."""
    weit = replace(w, hysterese=3.0)
    felder = {"grenze_steuerung": 10.0, "mittel_heute": 8.0}
    e = m.entscheiden(_absenk(m, 7.0, **felder, **WARME_RAEUME), m.Gedaechtnis(), weit)
    assert [(a.art, a.soll) for a in e.aktionen] == [("pause", 6.0)]
    assert _endet_unter(m, e.gedaechtnis, weit, **felder) == 4.5


@pytest.mark.parametrize(
    ("at", "felder", "beginnt"),
    [
        (14.0, {"grenze_absenk": 14.0, "grenze_steuerung": 17.0, "raum": 22.5}, False),
        (15.0, {"grenze_absenk": 14.0, "grenze_steuerung": 17.0, "raum": 22.5}, False),
        (15.1, {"grenze_absenk": 14.0, "grenze_steuerung": 17.0, "raum": 22.5}, True),
        (18.5, {"absenkbetrieb": 5.0, **WARMER_TAG}, False),
        (18.5, {"absenkbetrieb": 6.0, **WARMER_TAG}, True),
        # Fehlt einer der beiden Werte, hält er den Beginn nicht auf.
        (18.5, {"grenze_absenk": None, **WARMER_TAG}, True),
        (18.5, {"absenkbetrieb": None, "grenze_absenk": 20.0, **WARMER_TAG}, True),
    ],
)
def test_die_pause_beginnt_nur_wo_die_steuerung_dann_abschaltet(m, w, at, felder, beginnt):
    e = m.entscheiden(_absenk(m, at, **felder), m.Gedaechtnis(), w)
    assert [a.art for a in e.aktionen] == (["pause"] if beginnt else [])


def test_aus_nur_warmwasser_folgt_ohne_abschaltung_das_programm(m, w):
    felder = {"grenze_absenk": 14.0, "at_vor_einer_stunde": 14.0, "betriebswahl": 6, "raum": 22.5}
    e = m.entscheiden(_absenk(m, 14.0, **felder), nur_ww(m, timedelta(hours=1)), w)
    assert [a.art for a in e.aktionen] == ["zurueck"]


def test_bei_abwesenheit_ersetzt_die_tiefere_pause_die_absenkung(m, w):
    stand = _absenk(m, 18.5, **WARMER_TAG, soll=20.0, raum=20.2, abwesend=True)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert [(a.art, a.soll) for a in e.aktionen] == [("pause", 14.0)]


def test_kurz_vor_ablauf_schreibt_die_pause_den_raumsoll_zur_jetzigen_at(m, w):
    g = m.entscheiden(_absenk(m, 18.5, **WARMER_TAG), m.Gedaechtnis(), w).gedaechtnis
    knapp = g.absenkung_bis - timedelta(minutes=20)
    e = m.entscheiden(_absenk(m, 16.5, jetzt=knapp), replace(g, absenkung_soll=17.0), w)
    # AT 16,5 − 1,5 läge darüber; ein Raumsoll über `3/53` schaltete nicht ab.
    assert [(a.art, a.soll, a.erneuern) for a in e.aktionen] == [("pause", 14.0, True)]
    assert (e.gedaechtnis.absenkung_von, e.gedaechtnis.pause_at_max) == (g.absenkung_von, 18.5)


def test_eine_pause_ohne_hoechste_at_endet_an_der_rueckkehrgrenze(m, w):
    """Ein älterer Stand kennt die höchste AT nicht; ein tiefer Raumsoll verrät sie nicht mehr."""
    daten = m.gedaechtnis_als_dict(pause(m, absenkung_soll=12.5, absenkung_nachts=False))
    del daten["pause_at_max"]
    g = m.gedaechtnis_aus_dict(daten)
    assert _endet_unter(m, g, w) == 17.0
    assert m.entscheiden(_absenk(m, 19.0), g, w).gedaechtnis.pause_at_max is None


def test_die_hoechste_at_uebersteht_den_speicher_und_endet_mit_der_pause(m, w):
    g = m.entscheiden(_absenk(m, 18.5, **WARMER_TAG), m.Gedaechtnis(), w).gedaechtnis
    assert m.gedaechtnis_aus_dict(m.gedaechtnis_als_dict(g)) == g
    e = m.entscheiden(_absenk(m, 15.9, jetzt=MORGEN + timedelta(hours=3)), g, w)
    assert e.gedaechtnis == m.Gedaechtnis(pause_sperre="2026-09-27")


@pytest.mark.parametrize(
    ("at", "felder", "erwartet"),
    [
        (6.0, {}, ("absenken", 19.5)),
        (6.1, {}, ("pause", 6.0)),
        (12.0, {"absenkbetrieb": 5.0}, ("absenken", 19.5)),
    ],
)
def test_ohne_abschaltung_senkt_das_hausmodell_statt_zu_pausieren(m, w, vh, at, felder, erwartet):
    stand = _absenk(m, at, vorhersage=_vh(vh, "pause"), **felder)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert [(a.art, a.soll) for a in e.aktionen] == [erwartet]


def test_ohne_abschaltung_wird_die_absenkung_des_hausmodells_verlaengert(m, w, vh):
    g = modell_absenkung(m, absenkung_bis=MORGEN + timedelta(hours=1, minutes=5))
    e = m.entscheiden(_absenk(m, 5.5, vorhersage=_vh(vh, "pause")), g, w)
    assert [(a.art, a.soll, a.erneuern) for a in e.aktionen] == [("absenken", 19.5, True)]


@pytest.mark.parametrize("felder", [{"sonnentag": False}, {"betriebsart": 2}])
def test_ohne_abschaltung_und_ohne_absenkung_greift_das_hausmodell_nicht_ein(m, w, vh, felder):
    werte = replace(w, sonnentag=felder.get("sonnentag", True))
    stand = _absenk(m, 5.5, vorhersage=_vh(vh, "pause"), betriebsart=felder.get("betriebsart", 1))
    e = m.entscheiden(stand, m.Gedaechtnis(), werte)
    assert (e.aktionen, e.gedaechtnis) == ((), m.Gedaechtnis())
    assert "schaltet den Heizkreis für eine Heizpause nicht ab" in e.begruendung


@pytest.mark.parametrize("stufe", ["pause", "absenkung"])
@pytest.mark.parametrize("betriebsart", [0, 8, 17, 21])
def test_nachts_nimmt_das_hausmodell_den_absenksoll_nicht_als_bezug(m, w, vh, betriebsart, stufe):
    """Schaltet die Steuerung den Kreis nachts ab, zeigt `1/1` trotzdem den Absenksoll."""
    stand = _absenk(m, 5.5, soll=18.0, betriebsart=betriebsart, vorhersage=_vh(vh, stufe))
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert (e.zustand, e.aktionen, e.gedaechtnis) == (m.Zustand.PROGRAMM, (), m.Gedaechtnis())


@pytest.mark.parametrize(
    ("beginn", "folge"), [(1, [("absenken", 19.5)]), (0, [("absenkung_ende", None)])]
)
def test_nach_der_pause_senkt_das_hausmodell_nur_gegen_den_tagessoll(m, w, vh, beginn, folge):
    """Während der Pause zeigt `2/9` den abgeschalteten Kreis, auch wenn sie am Tag begann."""
    soll = 21.0 if beginn else 18.0
    stand = _absenk(m, 18.5, soll=soll, betriebsart=beginn, vorhersage=_vh(vh, "pause"))
    g = m.entscheiden(stand, m.Gedaechtnis(), w).gedaechtnis
    assert (g.absenkung_art, g.absenkung_basis) == (m.PAUSE, soll)
    stand = _absenk(m, 18.5, soll=14.0, betriebsart=0, vorhersage=_vh(vh, "absenkung"))
    e = m.entscheiden(stand, g, w)
    assert [(a.art, a.soll) for a in e.aktionen] == folge


def test_wird_es_milder_wechselt_das_hausmodell_einmal_in_die_pause(m, w, vh):
    g, arten = m.Gedaechtnis(), []
    for at in (5.8, 6.2, 5.8, 6.2, 5.8):
        e = m.entscheiden(_absenk(m, at, vorhersage=_vh(vh, "pause")), g, w)
        g = e.gedaechtnis
        arten += [a.art for a in e.aktionen]
    assert arten == ["absenken", "pause"]


def test_ohne_abschaltung_laeuft_die_absenkung_des_hausmodells_weiter(m, w, vh):
    g = modell_absenkung(m)
    e = m.entscheiden(_absenk(m, 6.0, vorhersage=_vh(vh, "pause")), g, w)
    assert (e.zustand, e.aktionen, e.gedaechtnis) == (m.Zustand.SONNENTAG, (), g)


@pytest.mark.parametrize(
    ("behaglichkeit", "felder", "soll"),
    [
        (0.5, {}, 13.5),
        (0.3, {}, 13.5),
        # Negativ liegt der Raumsoll ohnehin tiefer, falls der Wert zählt.
        (-0.5, {}, 14.0),
        (0.5, {"absenkbetrieb": 6.5}, 6.0),
        (0.6, {"absenkbetrieb": 6.5}, None),
        (0.5, {"absenkbetrieb": None}, 17.0),
    ],
)
def test_mit_behaglichkeit_bleibt_die_pause_unter_dem_absenkbetrieb(
    m, w, behaglichkeit, felder, soll
):
    """Zählt die Steuerung `3/58` zur Vorgabe, läge der Raumsoll sonst über `3/53`."""
    stand = _absenk(m, 18.5, **WARMER_TAG, **felder, behaglichkeit=behaglichkeit)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert [a.soll for a in e.aktionen] == ([] if soll is None else [soll])


def _stunden(jetzt, *werte):
    """Stundenprognose ab der laufenden vollen Stunde."""
    volle = jetzt.replace(minute=0)
    return tuple((volle + timedelta(hours=h), wert) for h, wert in enumerate(werte))


NEUN = MORGEN.replace(hour=9, minute=0)
# Nach Beginn bei 18,5 °C endet die Pause unter 16,0 °C, laut dieser Prognose um 12 Uhr.
ABKUEHLUNG = (18.5, 17.5, 16.5, 15.5, 14.5)


@pytest.mark.parametrize(
    ("minute", "werte", "felder", "minuten"),
    [
        (0, ABKUEHLUNG, {}, 210),
        (20, (18.5, 18.5, 16.5, 15.5), {}, 190),
        # Genau am Pausenende endet sie noch nicht.
        (0, (18.5, 17.5, 16.5, 16.0, 15.9), {}, 270),
        (0, (18.5,) * 8, {}, 400),
        # Die Prognose liegt jetzt 1 K zu tief; so verschoben fällt es erst um 13 Uhr unter 16,0 °C.
        (0, (17.5, 16.5, 15.5, 15.0, 14.5), {}, 270),
        (0, (), {}, 400),
        (0, (18.5,), {}, 400),
        (0, ABKUEHLUNG, {"absenkbetrieb": None}, 400),
    ],
)
def test_die_vorgabe_reicht_bis_zur_prognosestunde_unter_dem_pausenende(
    m, w, minute, werte, felder, minuten
):
    jetzt = NEUN.replace(minute=minute)
    stand = _absenk(
        m, 18.5, jetzt=jetzt, **WARMER_TAG, **felder, at_stunden=_stunden(jetzt, *werte)
    )
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert [a.minuten for a in e.aktionen] == [minuten]
    assert e.gedaechtnis.absenkung_bis == jetzt + timedelta(minutes=minuten)
    assert f"bis {jetzt + timedelta(minutes=minuten):%H:%M}." in e.begruendung


def test_eine_doppelte_prognosestunde_rechnet_wie_ohne_prognose(m, w):
    """Im März sind 2 und 3 Uhr derselbe Augenblick, wenn der Wetterdienst keine Zeitzone nennt."""
    wien = ZoneInfo("Europe/Vienna")
    zwei, *rest = (datetime(2027, 3, 28, stunde, tzinfo=wien) for stunde in (2, 3, 4, 5))
    stunden = tuple((zeit, 18.5 if zeit.hour < 4 else 10.0) for zeit in (zwei, *rest))
    stand = _absenk(m, 18.5, jetzt=rest[0], **WARMER_TAG, at_stunden=stunden)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert [a.minuten for a in e.aktionen] == [400]


def _pausenverlauf(m, w, beginn, stunden, **felder):
    """Dauer je Vorgabe und das Ende, wenn es 24 Stunden lang 18,5 °C bleibt."""
    g, vorgaben = m.Gedaechtnis(), []
    for schritt in range(0, 24 * 60, 5):
        jetzt = beginn + timedelta(minutes=schritt)
        stand = {**WARMER_TAG, "at_stunden": _stunden(jetzt, *stunden), **felder}
        e = m.entscheiden(_absenk(m, 18.5, jetzt=jetzt, **stand), g, w)
        g = e.gedaechtnis
        vorgaben += [a.minuten for a in e.aktionen]
        if g.absenkung_art is None:
            return vorgaben, jetzt, g
    return vorgaben, None, g


@pytest.mark.parametrize("beginn", [NEUN - timedelta(hours=1), NEUN.replace(hour=20)])
@pytest.mark.parametrize(
    ("stunden", "erwartet"),
    [((18.5, 18.5, 15.5), [150, 145, 145]), ((18.5,) * 8, [400, 400, 400])],
)
def test_jede_vorgabe_folgt_der_prognose_und_nach_der_dritten_endet_die_pause(
    m, w, beginn, stunden, erwartet
):
    """Gezählt wird je Pause, auch über Mitternacht; bleibt es warm, schriebe sie sonst laufend neu."""
    vorgaben, ende, g = _pausenverlauf(m, w, beginn, stunden)
    assert vorgaben == erwartet
    # Zweimal in der letzten halben Stunde verlängert, die dritte läuft aus.
    assert ende == beginn + timedelta(minutes=sum(erwartet) - 2 * 25)
    assert g.pause_sperre == ende.date().isoformat()


def _ab(von, bis):
    """Beginn und Ende einer Pause in Stunden um `MORGEN`."""
    return {
        "absenkung_von": MORGEN + timedelta(hours=von),
        "absenkung_bis": MORGEN + timedelta(hours=bis),
    }


@pytest.mark.parametrize(
    ("felder", "pausenfelder", "erwartet"),
    [
        ({}, {}, "2026-09-27"),  # eigener Neustart oder ein gescheitertes Verlängern
        ({}, _ab(-12, -10), "2026-09-26"),
        # Lief sie über Mitternacht aus, begann am neuen Tag noch keine; ausgereizt zählt ihr Ende.
        ({}, _ab(-13, -5), "2026-09-26"),
        ({}, _ab(-13, -5) | {"pause_vorgaben": 3}, "2026-09-27"),
        # Eine Pause aus der Nacht maß am Absenksoll; am Tag darf eine richtige beginnen.
        ({}, {"absenkung_nachts": True}, None),
        ({"raeume": ()}, {"absenkung_nachts": True}, None),
        ({"raeume": ((22.5, 21.0),)}, {"absenkung_nachts": True}, "2026-09-27"),
        # Ohne `3/53` Absenkbetrieb zählt niemand Vorgaben; das Hausmodell plant selbst neu.
        ({"absenkbetrieb": None}, {}, None),
        ({}, {"absenkung_anlass": "modell"}, None),
    ],
)
def test_eine_abgelaufene_pause_sperrt_den_tag_ihres_beginns(m, w, felder, pausenfelder, erwartet):
    jetzt = MORGEN + timedelta(hours=3)
    werte = {"absenkung_bis": MORGEN + timedelta(hours=2), "pause_vorgaben": 1, **pausenfelder}
    stand = _absenk(m, 18.5, **{**WARMER_TAG, "jetzt": jetzt, **felder})
    e = m.entscheiden(stand, pause(m, **werte), w)
    begonnen = [a.art for a in e.aktionen] == ["pause"]
    heute = erwartet == jetzt.date().isoformat()
    if stand.raeume:
        assert begonnen is not heute
    assert e.gedaechtnis.pause_sperre == erwartet


def test_ohne_absenkbetrieb_wird_die_pause_weiter_verlaengert(m, w):
    """Dort kürzt keine Prognose, und das Ende hängt am geschriebenen Raumsoll."""
    vorgaben, ende, _ = _pausenverlauf(m, w, NEUN, (18.5, 18.5, 15.5), absenkbetrieb=None)
    assert (vorgaben, ende) == ([400] * 4, None)


def test_steigt_die_at_noch_rueckt_das_pausenende_mit(m, w):
    """Beginn bei 15,0 °C, Höchstwert 20,0 °C: Die Pause endet unter 17,0 °C, nicht unter 12,5 °C."""
    stunden = _stunden(NEUN, 15.0, 17.0, 19.0, 20.0, 17.8, 16.2, 14.9)
    stand = _absenk(m, 15.0, jetzt=NEUN, raum=23.0, ruhig=True, at_stunden=stunden)
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert [(a.art, a.minuten) for a in e.aktionen] == [("pause", 330)]
    # Gemerkt wird nur die gemessene AT; die Prognose kann sich noch ändern.
    assert e.gedaechtnis.pause_at_max == 15.0


def test_auch_eine_verlaengerte_pause_reicht_nur_bis_zur_kaelte(m, w):
    stand = _absenk(m, 18.5, jetzt=NEUN, **WARMER_TAG)
    g = m.entscheiden(stand, m.Gedaechtnis(), w).gedaechtnis
    knapp = NEUN + timedelta(minutes=375)
    stunden = _stunden(knapp, 18.5, 18.0, 17.0, 15.0)
    e = m.entscheiden(_absenk(m, 18.4, jetzt=knapp, at_stunden=stunden), g, w)
    assert [(a.minuten, a.erneuern) for a in e.aktionen] == [(195, True)]
    assert e.gedaechtnis.absenkung_von == NEUN


def test_die_felder_der_pause_ueberstehen_den_speicher(m, w):
    stand = _absenk(m, 18.5, jetzt=NEUN, **WARMER_TAG, at_stunden=_stunden(NEUN, *ABKUEHLUNG))
    g = m.entscheiden(stand, m.Gedaechtnis(), w).gedaechtnis
    g = replace(g, absenkung_korrektur=0.5, pause_vorgaben=2)
    daten = m.gedaechtnis_als_dict(g)
    assert m.gedaechtnis_aus_dict(daten) == g
    for name in ("absenkung_korrektur", "pause_vorgaben"):
        del daten[name]
    aelter = m.gedaechtnis_aus_dict(daten)
    # Die laufende Pause hat wenigstens eine Vorgabe geschrieben.
    assert aelter == replace(g, absenkung_korrektur=0.0, pause_vorgaben=1)


@pytest.mark.parametrize(
    ("nachts", "raeume", "minuten"),
    [
        (0, ((22.5, None),), 400),
        (0, ((22.5, 21.0),), 90),
        (1, ((22.5, None),), 90),
    ],
)
def test_nur_eine_pause_die_verlaengert_werden_kann_endet_mit_der_prognose(
    m, w, nachts, raeume, minuten
):
    """Beginnt sie womöglich nachts, läuft sie nur ab; gekürzt begänne sie stündlich neu."""
    jetzt = MORGEN + timedelta(hours=1)
    stunden = tuple((jetzt + timedelta(hours=i), at) for i, at in enumerate((18.5, 10.0, 9.0)))
    stand = _absenk(
        m, 18.5, **WARMER_TAG, jetzt=jetzt, at_stunden=stunden, raeume=raeume, betriebsart=nachts
    )
    e = m.entscheiden(stand, m.Gedaechtnis(), w)
    assert [(a.art, a.minuten) for a in e.aktionen] == [("pause", minuten)]


OFEN = {"vorrang_laeuft": True, "vorrang_name": "Kachelofen", "ruhig": False}


@pytest.mark.parametrize(
    ("raeume", "ohne", "senkt"),
    [
        ((24.6, 19.6, 19.3), (19.6, 19.3), False),
        ((24.6, 21.2, 21.1), (21.2, 21.1), True),
        # Bereich des Ofens unbekannt: Der kälteste Raum entscheidet.
        ((24.6, 19.6, 19.3), (), False),
        ((24.6, 21.2, 21.1), (), True),
    ],
)
def test_ein_warmer_ofenraum_verdeckt_keine_kalten_raeume(m, w, raeume, ohne, senkt):
    paare = {"raeume": tuple((r, 21.0) for r in raeume)}
    e = m.entscheiden(
        lage(m, **OFEN, **paare, raeume_ohne_ofen=tuple((r, 21.0) for r in ohne)),
        m.Gedaechtnis(),
        w,
    )
    assert (e.zustand is m.Zustand.SONNENTAG) is senkt


def test_eine_laufende_absenkung_endet_wenn_die_raeume_ohne_ofen_auskuehlen(m, w):
    raeume = tuple((r, 21.0) for r in (25.0, 17.9, 17.8))
    e = m.entscheiden(
        lage(m, **OFEN, raeume=raeume, raeume_ohne_ofen=raeume[1:]),
        sonnentag(m, absenkung_anlass=m.ANLASS_VORRANG),
        w,
    )
    assert [a.art for a in e.aktionen] == ["absenkung_ende"]


def test_ofen_am_abend_nennt_die_grenze(m, w):
    e = m.entscheiden(lage(m, **OFEN, jetzt=UNTERGANG - timedelta(hours=1)), m.Gedaechtnis(), w)
    assert e.begruendung == (
        "Kachelofen liefert – eine Absenkung beginnt nur bis drei Stunden vor Sonnenuntergang."
    )


@pytest.mark.parametrize(
    ("felder", "senkt"),
    [
        ({}, False),
        ({"vorrang_laeuft": True}, True),
        ({"sonne_gelernt": False}, True),
        ({"sonne_gelernt": False, "sonnenquote": 20.0}, False),
    ],
)
def test_was_das_hausmodell_nicht_kennt_entscheidet_die_regel(m, w, felder, senkt):
    """Die Vorschau rechnet ohne Ofenwärme; im Winter lernt sie keinen Sonnengewinn."""
    e = m.entscheiden(
        lage(m, jetzt=SPAET + timedelta(hours=2), modell_freigegeben=True, **felder),
        m.Gedaechtnis(),
        w,
    )
    assert (e.zustand is m.Zustand.SONNENTAG) is senkt


def test_die_begruendung_nennt_die_geschriebene_absenkung(m, w):
    e = m.entscheiden(lage(m, at_gedaempft=4.3, soll=21.3, raum=21.5), m.Gedaechtnis(), w)
    tiefe = 21.3 - e.aktionen[0].soll
    assert f"Absenkung nur {tiefe:.1f} K".replace(".", ",") in e.begruendung


@pytest.mark.parametrize(
    ("aenderung", "erwartet"),
    [
        ({}, 15.0),
        ({"fenster_offen": True}, None),
        ({"raeume": ((15.0, 14.0),)}, None),
        ({"raeume": ((15.0, 14.0),), "vl_soll": 0.0}, None),
        ({"raeume": ((15.0, 14.0),), "betriebswahl": 0}, 15.0),
        ({"raeume": ((20.0, 21.0),), "aus": (9.0,), "raum_art": "minimum"}, None),
        ({"raeume": ((16.0, 21.0),)}, None),
    ],
    ids=["kalt", "fenster", "niedriges_ziel", "ziel_erreicht", "kreis_aus", "raum_aus", "grenze"],
)
def test_nur_ungewollt_kalte_raeume_zaehlen(m, aenderung, erwartet):
    lage = m.Lage(
        jetzt=datetime(2026, 1, 10, 12), soll=21.0, betriebswahl=1, raeume=((15.0, None),)
    )
    assert m.raum_zu_kalt(replace(lage, **aenderung)) == erwartet
