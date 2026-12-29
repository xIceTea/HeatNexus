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
KURATIERT = {"2/1": "fast", "37/53": "slow", "9/75": "fast"}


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
    geaendert = {oid for oid in standard if standard[oid] == "normal" != schongang[oid]}
    assert geaendert
    for oid in geaendert:
        assert schongang[oid] == "slow", oid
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


@pytest.mark.parametrize("name", ANLAGEN)
async def test_im_schongang_laufen_sollwerte_mittel_und_festwerte_traege(name):
    client = await anlage(name)
    standard = plan(client, PROFIL_STANDARD)
    schongang = plan(client, PROFIL_SCHONGANG)

    herabgestuft = {oid for oid in standard if standard[oid] == "fast" != schongang[oid]}
    assert herabgestuft
    for oid in herabgestuft:
        gnmn = gnmn_aus_oid(oid)
        assert schongang[oid] == "normal", oid
        assert gnmn not in client._THERMOSTATWERTE, oid
    # Gemessene Werte und Zustände bleiben schnell.
    for oid in standard:
        if standard[oid] == "fast" and "temperature" in arten(client, oid):
            namen = {d.get("name", "") for d in client.devices if d.get("oid") == oid}
            if not any("soll" in n.lower() for n in namen):
                assert schongang[oid] == "fast", oid


async def test_nennleistung_taeglich_und_kesselsoll_mittel_im_schongang():
    client = await anlage("purowin-uml-puffer")
    schongang = plan(client, PROFIL_SCHONGANG)
    assert schongang["/1/60/0/39/61/0"] == "taeglich"
    assert plan(client, PROFIL_STANDARD)["/1/60/0/39/61/0"] == "taeglich"
    assert schongang["/1/60/0/1/7/0"] == "normal"
    assert plan(client, PROFIL_STANDARD)["/1/60/0/1/7/0"] == "fast"


async def test_im_schongang_am_touch_kommt_der_alarmcode_aus_dem_stoerspeicher(monkeypatch):
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    alarmcode = "/1/60/0/2/0/0"
    eintraege = [{"id": 2, "knoten": 60, "code": "0384", "aktiv": True}]

    async def stoerspeicher(_meldungen=None):
        client.stoerspeicher_vorhanden = True
        client._stoerspeicher = eintraege
        return eintraege

    gelesen: list[str] = []
    lesen = client._fetch_oid

    async def fetch_oid(oid):
        gelesen.append(oid)
        return await lesen(oid)

    monkeypatch.setattr(client, "_fetch_stoerspeicher", stoerspeicher)
    monkeypatch.setattr(client, "_fetch_oid", fetch_oid)
    client.geraeteinfo = dict(TOUCH)
    client._rest.add(alarmcode)

    daten = await client.fetch_all()
    assert daten["oids"][alarmcode] == "384"
    assert alarmcode not in gelesen
    assert alarmcode not in client.abrufplan
    # Was der Störspeicher liefert, bleibt nicht als offener Rest liegen.
    assert alarmcode not in client._rest

    eintraege[0]["aktiv"] = False
    # Ohne Eintrag gilt, was die Anlage ohne Störung selbst meldet: „00000“.
    assert (await client.fetch_all())["oids"][alarmcode] == "00000"

    # Im Standard liest der Abruf die Adresse wieder selbst.
    client.profil_waehlen(PROFIL_STANDARD)
    assert alarmcode in client.abrufplan


def _stoerspeicher_mit(monkeypatch, client, eintraege: list[dict]) -> None:
    async def stoerspeicher(_meldungen=None):
        client.stoerspeicher_vorhanden = True
        client._stoerspeicher = eintraege
        return eintraege

    monkeypatch.setattr(client, "_fetch_stoerspeicher", stoerspeicher)


async def test_der_wechsel_auf_den_stoerspeicher_aendert_den_angezeigten_alarmcode_nicht(
    monkeypatch,
):
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    alarmcode = "/1/60/0/2/0/0"
    client.profil_waehlen(PROFIL_STANDARD)
    gelesen = (await client.fetch_all())["oids"][alarmcode]
    assert int(gelesen) == 0

    _stoerspeicher_mit(monkeypatch, client, [])
    client.profil_waehlen(PROFIL_SCHONGANG)
    await client.fetch_all()
    assert alarmcode not in client.abrufplan
    assert (await client.fetch_all())["oids"][alarmcode] == gelesen


async def test_kein_code_65535_bleibt_ohne_stoereintrag_stehen(monkeypatch):
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    alarmcode = "/1/60/0/2/0/0"
    client.profil_waehlen(PROFIL_STANDARD)
    await client.fetch_all()
    # 65535 liegt über dem gemeldeten Bereich und heißt „kein Code“, also keine Störung.
    client._letzte_werte[alarmcode] = "65535"

    _stoerspeicher_mit(monkeypatch, client, [])
    client.profil_waehlen(PROFIL_SCHONGANG)
    await client.fetch_all()
    assert alarmcode not in client.abrufplan
    assert (await client.fetch_all())["oids"][alarmcode] == "65535"


async def test_ein_informationseintrag_setzt_keinen_alarmcode(monkeypatch):
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    alarmcode = "/1/60/0/2/0/0"
    eintraege = [{"knoten": 60, "code": "0123", "aktiv": True, "symbol": "I"}]
    _stoerspeicher_mit(monkeypatch, client, eintraege)
    client.profil_waehlen(PROFIL_SCHONGANG)
    await client.fetch_all()
    assert int((await client.fetch_all())["oids"][alarmcode]) == 0

    eintraege[0]["symbol"] = "E"
    assert (await client.fetch_all())["oids"][alarmcode] == "123"


# Funktionen neben dem Kessel, die `2/0` Alarmcode selbst führen.
ANDERE_ALARMCODES = {
    "biowin-1415-puffer": {"/1/60/3/2/0/0"},
    "biowin-hybrid": {"/1/60/1/2/0/0", "/1/60/2/2/0/0"},
}


@pytest.mark.parametrize(("name", "andere"), ANDERE_ALARMCODES.items())
async def test_nur_der_alarmcode_des_kessels_kommt_aus_dem_stoerspeicher(name, andere, monkeypatch):
    from custom_components.heatnexus import geraete

    client = await anlage(name)
    kessel = "/1/60/0/2/0/0"
    fct = client._funktionstyp(kessel)
    assert "2/0" in geraete.AUS_STOERSPEICHER[fct]
    eintraege = [
        {
            "knoten": 60,
            "code": "0384",
            "aktiv": True,
            "symbol": "E",
            "funktionstyp": fct,
        }
    ]
    _stoerspeicher_mit(monkeypatch, client, eintraege)
    client.profil_waehlen(PROFIL_SCHONGANG)
    for oid in andere | {kessel}:
        client.register_poll_oid(oid)

    daten = (await client.fetch_all())["oids"]
    assert kessel not in client.abrufplan
    assert andere <= client.abrufplan
    assert daten[kessel] == "384"
    for oid in andere:
        assert daten.get(oid) != "384", oid


async def test_ohne_stoerspeicher_bleibt_der_alarmcode_im_abruf():
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = dict(TOUCH)
    client.stoerspeicher_vorhanden = False
    assert "/1/60/0/2/0/0" in client.abrufplan


async def test_der_alarmcode_kommt_auch_ohne_touch_aus_dem_stoerspeicher():
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = {"device": "MB6621", "version": "0.10.8"}
    client.profil_waehlen(PROFIL_SCHONGANG)
    client.stoerspeicher_vorhanden = True
    assert "/1/60/0/2/0/0" not in client.abrufplan


async def test_der_umfang_eines_anderen_profils_laesst_den_abruf_unberuehrt():
    from custom_components.heatnexus.client.abrufumfang import ziele_im_profil
    from custom_components.heatnexus.helpers import poll_takte

    client = await anlage("biowin-1415-touch2")
    client.geraeteinfo = {"device": "MB6621", "version": "0.10.8"}
    client.stoerspeicher_vorhanden = True
    alarmcode = "/1/60/0/2/0/0"
    plan, klassen = set(client.abrufplan), dict(client.poll_class)
    zwischenstand = client._plan_zwischenstand
    # Eine eben angemeldete Entität wartet auf ihr Erstlesen.
    client._rest.add(alarmcode)

    schongang = client.abrufumfang_im_profil(
        PROFIL_SCHONGANG,
        poll_takte(client.update_interval, ziele_im_profil(PROFIL_SCHONGANG, client.ist_touch, ())),
    )

    assert alarmcode in client._rest
    assert client._plan_zwischenstand is zwischenstand
    assert client.abrufplan == plan and client.poll_class == klassen
    # Der Störspeicher ersetzt den Alarmcode auch in der Rechnung.
    assert schongang["adressen"] == len(plan) - 1
    client.profil_waehlen(PROFIL_SCHONGANG)
    umfang = client.abrufumfang()
    assert schongang["anfragen_je_durchlauf"] == umfang["anfragen_je_durchlauf"]
    assert schongang["adressen_je_klasse"] == umfang["adressen_je_klasse"]


@pytest.mark.parametrize("name", ANLAGEN)
async def test_was_die_automatik_liest_bleibt_im_schongang_schnell(name):
    from custom_components.heatnexus.automatik.laufzeit import ABRUF

    client = await anlage(name)
    klassen = plan(client, PROFIL_SCHONGANG)
    heizkreise = [d["prefix"] for d in client.devices if d.get("type") == "climate"]
    gefunden = [f"{p}{a}" for p in heizkreise for a in ABRUF if f"{p}{a}" in klassen]
    assert any(oid.endswith("/1/2/0") for oid in gefunden)
    for oid in gefunden:
        # `3/53` Absenkbetrieb ändert nur der Nutzer; er kostet im Schongang keine Anfrage mehr als bisher.
        assert klassen[oid] == ("slow" if oid.endswith("/3/53/0") else "fast"), oid


def test_automatikwerte_bleiben_im_schongang_nur_am_heizkreis_schnell():
    from custom_components.heatnexus.const import FCT_CLIMATE, POLL_FAST, POLL_NORMAL

    kessel = {"oid": "/1/60/0/0/2/0", "fct_type": 9, "type": "temperature", "name": "Kessel Soll"}
    heizkreis = {**kessel, "oid": "/1/16/0/0/2/0", "fct_type": FCT_CLIMATE}
    assert WindhagerHttpClient._schnell_im_schongang(kessel) == POLL_NORMAL
    assert WindhagerHttpClient._schnell_im_schongang(heizkreis) == POLL_FAST


def test_die_zugaben_der_automatik_stehen_im_abruf():
    from custom_components.heatnexus.automatik.laufzeit import ABRUF, BEHAGLICHKEIT, VORLAUF_IST

    assert {VORLAUF_IST, BEHAGLICHKEIT} <= set(ABRUF)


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


def kuratiert(client) -> dict[str, str]:
    """`gn/mn` und Takt der Datenpunkte, deren Takt die kuratierte Tabelle festlegt."""
    return {
        gnmn_aus_oid(d["oid"]): klasse
        for d in client.devices
        if (klasse := client._kuratierte_klasse(d))
    }


async def test_die_kuratierte_tabelle_setzt_den_takt_in_beiden_profilen():
    client = await anlage("purowin-uml-puffer")
    assert kuratiert(client) == KURATIERT
    kessel = next(oid for oid in client.abrufplan if oid.endswith("/9/75/0"))
    for profil in (PROFIL_STANDARD, PROFIL_SCHONGANG):
        klassen = plan(client, profil)
        assert klassen[kessel] == "fast", profil
        assert klassen[kessel.replace("/9/75/0", "/37/53/0")] == "slow", profil


async def test_ein_geladener_erkennungsstand_kennt_den_takt_der_tabelle():
    client = await anlage("purowin-uml-puffer")
    neu = WindhagerHttpClient(HOST, "x")
    neu.restore_discovery(client.export_discovery())

    kessel = next(oid for oid in neu.abrufplan if oid.endswith("/9/75/0"))
    assert neu.abrufklasse(kessel) == "fast"
    assert kuratiert(neu) == KURATIERT


@pytest.mark.parametrize("name", ANLAGEN)
async def test_im_standard_aendert_nur_die_kuratierte_klasse_den_plan(name, monkeypatch):
    client = await anlage(name)
    mit = plan(client, PROFIL_STANDARD)
    # Ohne die Vorgabe der Tabelle entsteht die Einstufung allein aus Art und Name.
    monkeypatch.setattr(WindhagerHttpClient, "_kuratierte_klasse", staticmethod(lambda _d: None))
    client._plan_veraltet = True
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
    zugang = {"host": HOST, "password": "geheim"}
    assert _client_bauen(zugang, gewaehlt).profil == PROFIL_SCHONGANG
    assert _client_bauen(zugang, ohne).profil == PROFIL_STANDARD
    # Das Profil ändert den Takt, nicht den Bestand: Der Erkennungsstand bleibt gültig.
    assert umfang_fingerprint(gewaehlt) == umfang_fingerprint(ohne)


async def test_die_gruppe_liest_nur_der_schongang_und_nur_ihre_traegen_stellwerte():
    client = await anlage("purowin-uml-puffer")
    heizkreis = next(d["prefix"] for d in client.devices if d.get("type") == "climate")
    heizbetrieb, absenkbetrieb = f"{heizkreis}/3/51/0", f"{heizkreis}/3/53/0"

    client.profil_waehlen(PROFIL_STANDARD)
    assert client.mitzulesen(heizbetrieb, "21.5") == (set(), set())
    client.profil_waehlen(PROFIL_SCHONGANG)
    assert client.mitzulesen(heizbetrieb, "21.5") == ({absenkbetrieb}, set())
    # Die Dauer der Vorgabe teilt die Gruppe, läuft aber mit dem Thermostat schnell.
    assert client.mitzulesen(f"{heizkreis}/3/4/0", "23.0")[0] == set()
    for oid in client.abrufplan:
        gruppe, folgen = client.mitzulesen(oid, "1")
        assert oid not in gruppe | folgen
        assert gruppe | folgen <= client.abrufplan
        assert {client.abrufklasse(nachbar) for nachbar in gruppe} <= {"slow"}


async def test_ein_belegter_folgewert_wird_mitgelesen(monkeypatch):
    from custom_components.heatnexus.client import abruf

    client = await anlage("biowin-1415-touch2")
    warnlevel = next(oid for oid in client.abrufplan if oid.endswith("/43/77/0"))
    befuellgrad = warnlevel.replace("/43/77/0", "/43/78/0")

    assert befuellgrad in client.mitzulesen(warnlevel, "5.0")[1]
    # Die Herstellerliste führt beide in keiner gemeinsamen Gruppe; es verbindet sie nur die Tabelle.
    monkeypatch.setattr(abruf, "FOLGEWERTE", {})
    assert befuellgrad not in client.mitzulesen(warnlevel, "5.0")[1]


@pytest.mark.parametrize("name", ["biowin-1403", "biowin-1415-puffer", "biowin-hybrid"])
async def test_nach_der_betriebswahl_des_kessels_wird_die_betriebsart_mitgelesen(name):
    """Die Auswahl zeigt `2/59` Betriebsart; ohne Nachlesen stünde dort nach dem Schreiben der alte Stand."""
    client = await anlage(name)
    assert "/1/60/0/2/59/0" in client.mitzulesen("/1/60/0/9/75/0", "0")[1]


async def test_nach_der_bestaetigten_reinigung_wird_der_restzaehler_mitgelesen():
    """Ohne Nachlesen von `20/61` Laufzeit bis Reinigung wartet das Panel vergeblich auf den neuen Stand."""
    client = await anlage("biowin-1403")
    praefix = next(oid for oid in client.abrufplan if oid.endswith("/20/61/0"))[: -len("/20/61/0")]
    assert f"{praefix}/20/61/0" in client.mitzulesen(f"{praefix}/14/74/0", "1")[1]


async def test_der_plan_folgt_jeder_an_und_abmeldung():
    client = await anlage("purowin-uml-puffer")
    erste, zweite = [
        d["oid"] for d in client.devices if d.get("oid") and d["oid"] not in client.abrufplan
    ][:2]
    client.register_poll_oid(erste)
    assert erste in client.abrufplan

    # Eine An- und eine Abmeldung lassen die Zahl der Adressen gleich; der Plan folgt trotzdem.
    client.register_poll_oid(zweite)
    client.unregister_poll_oid(erste)
    assert zweite in client.abrufplan
    assert erste not in client.abrufplan
