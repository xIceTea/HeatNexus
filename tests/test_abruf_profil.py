"""Profil je Anlage: im Schongang laufen Einstellwerte träge, Betriebswerte und Thermostat nicht.

Geprüft an den Testanlagen des Katalogs, ohne Netz.
"""

from __future__ import annotations

import pytest

from .anlagenkatalog import HOST, erkennen
from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():
    from custom_components.heatnexus.client import WindhagerHttpClient
    from custom_components.heatnexus.client.gemeinsam import gnmn_aus_oid
    from custom_components.heatnexus.const import (
        BETRIEBSWERTE,
        CONF_PROFIL,
        POLL_TYPEN_STELLWERT,
        PROFIL_SCHONGANG,
        PROFIL_STANDARD,
    )

TOUCH = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
ANLAGEN = ("purowin-uml-puffer", "biowin-1415-touch2")
# Die Einträge der kuratierten Tabelle, die ihre Klasse selbst nennen.
KURATIERT = {"37/53": "slow", "9/75": "fast"}


def plan(client, profil: str) -> dict[str, str]:
    """Adresse und Klasse des Abrufplans im gewählten Profil."""
    client.profil_waehlen(profil)
    return {oid: client.abrufklasse(oid) for oid in client.abrufplan}


def je_durchlauf(client, klassen: dict[str, str]) -> float:
    """Anfragen je Durchlauf im Mittel: jede Adresse zählt mit dem Kehrwert ihres Takts."""
    takte = client._takte()
    return sum(1 / takte[klasse] for klasse in klassen.values())


def arten(client, oid: str) -> set[str]:
    return {d["type"] for d in client.devices if d.get("oid") == oid}


async def anlage(name: str):
    client, _, _ = await erkennen(name, "betreiber")
    client.update_interval = 60
    return client


@pytest.mark.parametrize("name", ANLAGEN)
async def test_im_schongang_sinkt_die_zahl_der_abfragen_je_durchlauf(name):
    client = await anlage(name)
    standard = plan(client, PROFIL_STANDARD)
    schongang = plan(client, PROFIL_SCHONGANG)

    # Dieselben Adressen bleiben im Abruf; nur ihr Takt ändert sich.
    assert set(standard) == set(schongang)
    geaendert = {oid for oid in standard if standard[oid] != schongang[oid]}
    assert geaendert
    for oid in geaendert:
        assert (standard[oid], schongang[oid]) == ("normal", "slow"), oid
        assert arten(client, oid) <= POLL_TYPEN_STELLWERT, oid
        assert gnmn_aus_oid(oid) not in BETRIEBSWERTE, oid


# Ersparnis je Durchlauf bei 60 s, an den Testanlagen gezählt.
ERSPARNIS = {"purowin-uml-puffer": 0.10, "uml-puffer": 0.07}


@pytest.mark.parametrize(("name", "mindestens"), ERSPARNIS.items())
async def test_der_schongang_spart_die_gezaehlten_abfragen(name, mindestens):
    client = await anlage(name)
    standard = je_durchlauf(client, plan(client, PROFIL_STANDARD))
    schongang = je_durchlauf(client, plan(client, PROFIL_SCHONGANG))
    assert 1 - schongang / standard >= mindestens


def test_betriebswerte_sind_die_liste_des_specs_und_die_sonden():
    assert {"39/95", "39/57", "43/79"}.isdisjoint(BETRIEBSWERTE)
    assert {f"43/{mn}" for mn in range(34, 42)} <= BETRIEBSWERTE
    assert {"3/50", "20/15", "2/16", "3/78", "3/4", "5/6"} <= BETRIEBSWERTE


@pytest.mark.parametrize("name", ANLAGEN)
async def test_betriebswerte_bleiben_im_schongang_im_mittleren_takt(name):
    client = await anlage(name)
    standard = plan(client, PROFIL_STANDARD)
    schongang = plan(client, PROFIL_SCHONGANG)

    betriebswerte = [oid for oid in standard if gnmn_aus_oid(oid) in BETRIEBSWERTE]
    assert betriebswerte
    for oid in betriebswerte:
        assert schongang[oid] == standard[oid] != "slow", oid


@pytest.mark.parametrize("name", ANLAGEN)
async def test_thermostatwerte_bleiben_in_beiden_profilen_schnell(name):
    client = await anlage(name)
    heizkreise = [d["prefix"] for d in client.devices if d.get("type") == "climate"]
    assert heizkreise
    for profil in (PROFIL_STANDARD, PROFIL_SCHONGANG):
        klassen = plan(client, profil)
        for praefix in heizkreise:
            for oid in client.climate_oids(praefix):
                assert klassen.get(oid, "fast") == "fast", (profil, oid)


@pytest.mark.parametrize("name", ANLAGEN)
async def test_das_profil_laesst_kennungen_und_entitaeten_unberuehrt(name):
    client = await anlage(name)
    client.profil_waehlen(PROFIL_STANDARD)
    vorher = [(d["id"], d.get("enabled_default", True)) for d in client.devices]
    abgeschaltet = set(client.abgeschaltet)

    plan(client, PROFIL_SCHONGANG)

    assert [(d["id"], d.get("enabled_default", True)) for d in client.devices] == vorher
    assert set(client.abgeschaltet) == abgeschaltet


async def test_die_kuratierte_klasse_kommt_in_der_beschreibung_an():
    client = await anlage("purowin-uml-puffer")
    gefunden = {
        gnmn_aus_oid(d["oid"]): d["poll_class"] for d in client.devices if d.get("poll_class")
    }
    assert gefunden == KURATIERT
    kessel = next(d["oid"] for d in client.devices if d.get("poll_class") == "fast")
    for profil in (PROFIL_STANDARD, PROFIL_SCHONGANG):
        klassen = plan(client, profil)
        assert klassen[kessel] == "fast", profil
        assert klassen[kessel.replace("/9/75/0", "/37/53/0")] == "slow", profil


async def test_ein_alter_erkennungsstand_bekommt_die_kuratierte_klasse_beim_laden():
    client = await anlage("purowin-uml-puffer")
    stand = client.export_discovery()
    for d in stand["devices"]:
        d.pop("poll_class", None)

    neu = WindhagerHttpClient(HOST, "x")
    neu.restore_discovery(stand)

    gefunden = {gnmn_aus_oid(d["oid"]): d["poll_class"] for d in neu.devices if d.get("poll_class")}
    assert gefunden == KURATIERT


@pytest.mark.parametrize("name", ANLAGEN)
async def test_im_standard_aendert_nur_die_kuratierte_klasse_den_plan(name):
    client = await anlage(name)
    mit = plan(client, PROFIL_STANDARD)
    # Ohne die Vorgabe der Tabelle entsteht die Einstufung allein aus Art und Name.
    for d in client.devices:
        d["poll_class"] = None
    ohne = plan(client, PROFIL_STANDARD)

    assert set(mit) == set(ohne)
    assert {gnmn_aus_oid(oid) for oid in mit if mit[oid] != ohne[oid]} <= set(KURATIERT)


def test_ohne_wahl_gilt_am_touch_der_schongang():
    client = WindhagerHttpClient(HOST, "x")
    assert client.profil == PROFIL_STANDARD
    client.geraeteinfo = dict(TOUCH)
    assert client.profil == PROFIL_SCHONGANG
    client.profil_waehlen(PROFIL_STANDARD)
    assert client.profil == PROFIL_STANDARD
    client.geraeteinfo = {}
    client.profil_waehlen(PROFIL_SCHONGANG)
    assert client.profil == PROFIL_SCHONGANG
    # Ein unbekannter Eintrag zählt wie keiner.
    client.profil_waehlen("unsinn")
    assert client.profil == PROFIL_STANDARD


async def test_die_spaet_bekannte_steuerung_stellt_den_plan_um():
    client, spiel, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.update_interval = 60
    vorher = {oid: client.abrufklasse(oid) for oid in client.abrufplan}

    spiel.daten["endpunkte"]["/api/1.0/info/deviceinfo"] = [dict(TOUCH), 200]
    await client._lese_geraeteinfo()

    nachher = {oid: client.abrufklasse(oid) for oid in client.abrufplan}
    assert je_durchlauf(client, nachher) < je_durchlauf(client, vorher)


async def test_die_wahl_steht_in_den_optionen_der_anlage(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import _client_bauen
    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.erkennungsstand import umfang_der_anlage, umfang_fingerprint

    andere = "192.0.2.20"
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SYSTEMS: [{"host": HOST}, {"host": andere}]},
        options={HOST: {CONF_PROFIL: PROFIL_SCHONGANG}, andere: {CONF_PROFIL: "unsinn"}},
    )
    eintrag.add_to_hass(hass)

    gewaehlt = umfang_der_anlage(hass, eintrag, HOST)
    ohne = umfang_der_anlage(hass, eintrag, andere)

    assert gewaehlt["profil"] == PROFIL_SCHONGANG
    assert ohne["profil"] is None
    zugang = {"host": HOST, "password": "geheim"}
    assert _client_bauen(zugang, gewaehlt).profil == PROFIL_SCHONGANG
    assert _client_bauen(zugang, ohne).profil == PROFIL_STANDARD
    # Das Profil ändert den Takt, nicht den Bestand: Der Erkennungsstand bleibt gültig.
    assert umfang_fingerprint(gewaehlt) == umfang_fingerprint(ohne)


async def test_mitgelesen_wird_die_gruppe_des_werts_soweit_sie_im_abruf_steht():
    client = await anlage("purowin-uml-puffer")
    heizkreis = next(d["prefix"] for d in client.devices if d.get("type") == "climate")
    temperatur, dauer = f"{heizkreis}/3/4/0", f"{heizkreis}/2/10/0"

    assert client.mitzulesen(temperatur) == {dauer}
    assert client.mitzulesen(dauer) == {temperatur}
    # Ohne Gruppe in den Herstellerdaten und ohne belegten Folgewert bleibt es bei der Adresse.
    assert client.mitzulesen(f"{heizkreis}/3/78/0") == set()
    for oid in client.abrufplan:
        nachbarn = client.mitzulesen(oid)
        assert oid not in nachbarn
        assert nachbarn <= client.abrufplan


async def test_ein_belegter_folgewert_wird_mitgelesen(monkeypatch):
    from custom_components.heatnexus.client import abruf

    client = await anlage("biowin-1415-touch2")
    warnlevel = next(oid for oid in client.abrufplan if oid.endswith("/43/77/0"))
    befuellgrad = warnlevel.replace("/43/77/0", "/43/78/0")

    assert befuellgrad in client.mitzulesen(warnlevel)
    # Die Herstellerliste führt beide in keiner gemeinsamen Gruppe; es verbindet sie nur die Tabelle.
    monkeypatch.setattr(abruf, "FOLGEWERTE", {})
    assert befuellgrad not in client.mitzulesen(warnlevel)
