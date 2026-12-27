"""Namen der Zeitprogramme an beiden Heizkreis-Baureihen.

Der Infinity-Heizkreis (fctType 1) führt drei Programme für die Raumtemperatur
(`3/61`–`3/63`) und drei für die Vorlauftemperatur (`58/78`–`58/80`). Die
Herstellertabelle nennt beide Sätze gleich „Programm 1“ bis „Programm 3“.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from .conftest import load_standalone, requires_ha

KOMPONENTE = Path(__file__).parent.parent / "custom_components" / "heatnexus"
RAUM = ("3/61", "3/62", "3/63")
VORLAUF = ("58/78", "58/79", "58/80")
KNOTEN = 15
SERIE = "0000INFINI01"


@pytest.fixture(scope="module")
def geraete():
    return load_standalone("geraete")


@pytest.fixture(scope="module")
def db():
    return json.loads((KOMPONENTE / "device_db.json").read_text(encoding="utf-8"))


def _name(geraete, db, fct_type: int, gnmn: str) -> str | None:
    """Der Name, den die Erkennung einer Adresse gibt: Baureihe vor Herstellertabelle."""
    return geraete.NAMEN.get(fct_type, {}).get(gnmn) or db["names"].get(gnmn)


def test_die_herstellertabelle_nennt_beide_saetze_gleich(db):
    """Die Voraussetzung: Ohne eigene Namen hängt die Erkennung die Adresse an."""
    assert [db["names"][a] for a in RAUM] == [db["names"][a] for a in VORLAUF]


def test_jedes_zeitprogramm_des_infinity_heizkreises_heisst_anders(geraete, db):
    programme = [a for a in db["layers"]["1"]["objekte"] if a in RAUM + VORLAUF]
    namen = [_name(geraete, db, 1, a).casefold() for a in programme]
    assert len(programme) == 6
    assert len(set(namen)) == len(namen)


def test_die_raumprogramme_heissen_an_beiden_baureihen_gleich(geraete, db):
    assert [_name(geraete, db, 1, a) for a in RAUM] == [_name(geraete, db, 14, a) for a in RAUM]


def test_die_vorlaufprogramme_nennen_ihre_bezugsgroesse(geraete, db):
    assert [_name(geraete, db, 1, a) for a in VORLAUF] == [
        "Programm 1 Vorlauftemperatur",
        "Programm 2 Vorlauftemperatur",
        "Programm 3 Vorlauftemperatur",
    ]


def test_die_sollwerte_fuer_raum_und_vorlauf_heissen_verschieden(geraete, db):
    sollwerte = ("3/51", "3/53", "58/81", "58/82")
    assert set(db["layers"]["1"]["groups"]["Vorlauftemperatur Sollwerte"]) == {"58/81", "58/82"}
    namen = [_name(geraete, db, 1, a).casefold() for a in sollwerte]
    assert len(set(namen)) == len(namen)


async def _keine_geraetetexte():
    from custom_components.heatnexus import geraetetexte

    return geraetetexte.Texte()


async def _erkennen(monkeypatch, sprache="de", fct_type=1):
    from custom_components.heatnexus import client

    c = client.WindhagerHttpClient(
        "192.0.2.10", "geheim", levels=["info", "operate"], sprache=sprache
    )
    c.geraeteinfo = {"device": "MB66xx", "version": "1.0"}
    c.werksbezeichnung = {str(KNOTEN): "Infinity"}

    async def fetch(url, semaphore=None):
        return [
            {
                "nodeId": KNOTEN,
                "neuronId": SERIE,
                "name": "Heizkreise",
                "functions": [
                    {"fctId": 0, "fctType": fct_type, "lock": False, "name": "Heizkreis 1"}
                ],
            }
        ]

    async def leer(*_args):
        return {}

    async def keine_adressen():
        return set()

    monkeypatch.setattr(c, "fetch", fetch)
    monkeypatch.setattr(c, "_read_function_menus", leer)
    monkeypatch.setattr(c, "_statische_adressen", keine_adressen)
    monkeypatch.setattr(c, "geraeteinfo_holen", AsyncMock(return_value={}))
    monkeypatch.setattr(c, "_lade_geraetetexte", _keine_geraetetexte)
    await c._discover()
    c._namen_vereindeutigen()
    return c


@requires_ha()
async def test_die_erkennung_haengt_keine_adresse_an(monkeypatch):
    c = await _erkennen(monkeypatch)
    namen = {d["oid"].split("/1/15/0/", 1)[1][:-2]: d["name"] for d in c.devices if d.get("oid")}
    assert [namen[a] for a in RAUM] == ["Programm 1", "Programm 2", "Programm 3"]
    assert namen["58/78"] == "Programm 1 Vorlauftemperatur"
    assert not [n for n in namen.values() if "(" in n]


@requires_ha()
async def test_der_name_aendert_die_kennung_nicht(monkeypatch):
    c = await _erkennen(monkeypatch)
    kennungen = {d["oid"]: d["id"] for d in c.devices if d.get("oid")}
    assert kennungen["/1/15/0/58/78/0"] == f"{SERIE}-0-58-78-0"
    assert kennungen["/1/15/0/3/61/0"] == f"{SERIE}-0-3-61-0"


@requires_ha()
async def test_auf_englisch_tragen_die_gepflegten_namen_keine_adresse(monkeypatch):
    """Die Herstellertabelle nennt beide Sätze auch englisch gleich; der gepflegte Name trennt sie."""
    c = await _erkennen(monkeypatch, sprache="en")
    namen = {d["oid"].split("/1/15/0/", 1)[1][:-2]: d["name"] for d in c.devices if d.get("oid")}
    assert namen["58/78"] == "Program 1 flow temperature"
    assert namen["58/81"] == "Flow temperature heating mode"
    assert not [n for n in namen.values() if "(" in n]


def test_jeder_gepflegte_name_hat_eine_englische_fassung(geraete):
    """Ohne Fassung fiele ein gepflegter Name auf Englisch auf die mehrdeutige Herstellertabelle zurück."""
    from custom_components.heatnexus.client.erkennung import NAME_OVERRIDES

    englisch = json.loads((KOMPONENTE / "sprachen" / "en.json").read_text(encoding="utf-8"))
    gepflegt = {n for tabelle in geraete.NAMEN.values() for n in tabelle.values()} | set(
        NAME_OVERRIDES.values()
    )
    assert sorted(gepflegt - set(englisch)) == []


@requires_ha()
async def test_auf_englisch_tragen_auch_gepflegte_kernnamen_keine_adresse(monkeypatch):
    """Die Warmwasserwerte am Heizkreis heißen beim Hersteller gleich wie ihre Nachbarn."""
    c = await _erkennen(monkeypatch, sprache="en", fct_type=14)
    namen = {d["oid"].split("/1/15/0/", 1)[1][:-2]: d["name"] for d in c.devices if d.get("oid")}
    assert namen.get("5/6") == "DHW circulation pump mode"
    assert "(" not in namen.get("5/0", "")


@requires_ha()
@pytest.mark.parametrize("fct_type", [1, 9, 10, 14, 16, 20, 25])
async def test_auf_englisch_keine_adresse_die_es_auf_deutsch_nicht_gibt(monkeypatch, fct_type):
    """Heißen zwei Werte nur auf Englisch gleich, trennt sie der übersetzte deutsche Name."""
    namen = {}
    for sprache in ("de", "en"):
        c = await _erkennen(monkeypatch, sprache=sprache, fct_type=fct_type)
        namen[sprache] = {d["id"]: d["name"] for d in c.devices if d.get("oid")}
    nur_englisch = [
        name
        for kennung, name in namen["en"].items()
        if "(" in name and "(" not in namen["de"].get(kennung, "(")
    ]
    assert nur_englisch == []


def _namen_je_kennung(c) -> dict[str, str]:
    return {d["id"]: d["name"] for d in c.devices if d.get("oid")}


@requires_ha()
@pytest.mark.parametrize(
    ("sprache", "erwartet"),
    [("en", "System setpoint DHW mode"), ("nl", "Installatie streefwaarde warmwaterbedrijf")],
)
async def test_der_gepflegte_name_von_0_97_wird_uebersetzt(monkeypatch, sprache, erwartet):
    """`0/97` Anlage Sollwert Warmwasserbetrieb trägt den gepflegten Namen der Sprache."""
    deutsch = _namen_je_kennung(await _erkennen(monkeypatch, sprache="de", fct_type=25))
    fremd = _namen_je_kennung(await _erkennen(monkeypatch, sprache=sprache, fct_type=25))
    sensor = next(k for k, n in deutsch.items() if n == "Anlage Sollwert Warmwasserbetrieb")
    assert fremd[sensor] == erwartet
    assert "Alarmtext" not in deutsch.values()


@requires_ha()
async def test_ein_eintrag_mit_zusatz_traegt_seinen_eigenen_namen(monkeypatch):
    """Die E-Heizung an `56/6` heißt nicht wie die Betriebsphase derselben Adresse."""
    deutsch = _namen_je_kennung(await _erkennen(monkeypatch, sprache="de", fct_type=27))
    englisch = _namen_je_kennung(await _erkennen(monkeypatch, sprache="en", fct_type=27))
    kennung = next(k for k, n in deutsch.items() if n == "E-Heizung")
    assert englisch[kennung] == "E-Heater"
