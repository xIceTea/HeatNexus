"""Werte des Kessels beim Eintritt einer Störung: wann eine Aufnahme entsteht und was darin steht."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

KESSEL = "/1/60/0"
HEIZKREIS = "/1/15/0"
JETZT = datetime(2026, 12, 22, 12, 0)
ALT = {"code": 346, "symbol": "E", "knoten": 60, "zuerst": "2026-12-19 08:00:00"}
NEU = {"code": 255, "symbol": "A", "knoten": 60, "zuerst": "2026-12-22 11:59:00"}


@pytest.fixture
def m():
    from custom_components.heatnexus.befund import momentaufnahme

    return momentaufnahme


@pytest.fixture
def archiv():
    from custom_components.heatnexus.befund.archiv import Archiv

    return Archiv()


def _anlage(speicher=None, vorhanden=True, code=None, devices=None, **oids) -> SimpleNamespace:
    from homeassistant.util import dt as dt_util

    werte = {f"{KESSEL}/0/7/0": "63.5", f"{KESSEL}/2/1/0": "7", f"{KESSEL}/3/50/0": "1"}
    if code is not None:
        werte[f"{KESSEL}/2/0/0"] = code
    return SimpleNamespace(
        client=SimpleNamespace(
            stoerspeicher_vorhanden=vorhanden,
            gelesen={f"{KESSEL}/0/7/0": dt_util.utcnow() - timedelta(seconds=300)},
        ),
        data={
            "stoerspeicher": speicher,
            "oids": werte,
            "devices": devices
            or [
                {"oid": f"{KESSEL}/0/7/0", "fct_type": 9},
                {"oid": f"{HEIZKREIS}/0/1/0", "fct_type": 14},
            ],
        },
    )


def _folge(m, archiv, *anlagen) -> list[dict]:
    beobachter = m.Beobachter()
    for anlage in anlagen:
        m.messen(anlage, archiv, beobachter, JETZT)
    return archiv.momentaufnahmen.get("60", [])


def test_eine_neue_stoerung_haelt_werte_mit_alter_fest(m, archiv):
    (aufnahme,) = _folge(m, archiv, _anlage([ALT]), _anlage([ALT, NEU]), _anlage([ALT, NEU]))
    assert aufnahme["zeit"] == "2026-12-22T12:00:00"
    assert aufnahme["meldungen"] == [
        {"art": "A", "code": 255, "gemeldet": "2026-12-22T11:59:00", "abstand_s": 60}
    ]
    werte = aufnahme["werte"]
    assert werte[f"{KESSEL}/0/7/0"]["wert"] == "63.5"
    assert 299 <= werte[f"{KESSEL}/0/7/0"]["alter_s"] <= 302
    # Ohne Zeitpunkt des Abrufs bleibt das Alter offen; Einstellungen gehören nicht hinein.
    assert werte[f"{KESSEL}/2/1/0"] == {"wert": "7", "alter_s": None}
    assert set(werte) == {f"{KESSEL}/0/7/0", f"{KESSEL}/2/1/0"}


def test_der_erste_abruf_nach_dem_start_ergibt_keine_aufnahme(m, archiv):
    assert _folge(m, archiv, _anlage([ALT, NEU])) == []


@pytest.mark.parametrize(
    "meldung",
    [
        NEU | {"symbol": "I", "code": 581},
        NEU | {"knoten": 15},
        NEU | {"code": 187},
        NEU | {"symbol": "E", "code": 387},
    ],
    ids=["Info", "Heizkreis", "AL 187", "FE 387"],
)
def test_diese_meldungen_ergeben_keine_aufnahme(m, archiv, meldung):
    _folge(m, archiv, _anlage([]), _anlage([meldung]))
    assert archiv.momentaufnahmen == {}


def test_ein_kurz_leerer_stoerspeicher_macht_alte_eintraege_nicht_neu(m, archiv):
    assert _folge(m, archiv, _anlage([ALT]), _anlage([]), _anlage([ALT])) == []


def test_ohne_stoerspeicher_zaehlt_der_wechsel_des_alarmcodes(m, archiv):
    codes = ("0", "346", None, "346", "0", "346")
    aufnahmen = _folge(m, archiv, *(_anlage(vorhanden=False, code=c) for c in codes))
    assert [a["meldungen"][0]["code"] for a in aufnahmen] == [346, 346]


def test_ein_anliegender_alarmcode_beim_start_ergibt_keine_aufnahme(m, archiv):
    assert _folge(m, archiv, _anlage(vorhanden=False, code="346")) == []


def test_die_elfte_aufnahme_verdraengt_die_erste(m, archiv):
    speicher = [NEU | {"code": 300 + n, "symbol": "E"} for n in range(11)]
    aufnahmen = _folge(m, archiv, *(_anlage(speicher[:n]) for n in range(12)))
    assert [a["meldungen"][0]["code"] for a in aufnahmen] == list(range(301, 311))


def test_an_der_duowin_kommen_beide_teile_in_eine_aufnahme(m, archiv):
    holz = "/1/60/1"
    geraete = [
        {"oid": f"{KESSEL}/0/7/0", "fct_type": 9},
        {"oid": f"{holz}/0/7/0", "fct_type": 10},
    ]
    mit = _anlage([NEU], devices=geraete)
    mit.data["oids"][f"{holz}/0/7/0"] = "41.0"
    (aufnahme,) = _folge(m, archiv, _anlage([], devices=geraete), mit)
    assert {f"{KESSEL}/0/7/0", f"{holz}/0/7/0"} <= set(aufnahme["werte"])


def test_das_archiv_behaelt_die_aufnahmen_und_laedt_ohne_sie(m, archiv):
    from custom_components.heatnexus.befund.archiv import Archiv

    aufnahmen = _folge(m, archiv, _anlage([]), _anlage([NEU]))
    roh = archiv.als_dict()
    assert Archiv.aus_dict(roh).momentaufnahmen == {"60": aufnahmen}
    del roh["momentaufnahmen"]
    assert Archiv.aus_dict(roh).momentaufnahmen == {}
    assert Archiv.aus_dict(roh | {"momentaufnahmen": {"60": "x"}}).momentaufnahmen == {}


def test_jeder_erzeuger_nennt_hoechstens_zwoelf_adressen():
    from custom_components.heatnexus import geraete

    for fct, befund in geraete.BEFUND.items():
        adressen = befund["momentaufnahme"]
        assert 0 < len(adressen) <= 12, fct
        assert len(set(adressen)) == len(adressen), fct
