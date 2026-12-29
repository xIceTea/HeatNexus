"""Solar ES und IO5500: Erkennung über die Menü-Ebenen je Instanz, ohne gepflegte Tabelle."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

PRAEFIX = "/1/20/0"

# Ebene -> Adressen, die die erfundene Anlage darin meldet; die Instanz ist der letzte Teil der OID.
EBENEN = {
    "116": [f"{PRAEFIX}/0/14/0", f"{PRAEFIX}/0/250/0"],
    "117": [f"{PRAEFIX}/0/14/1"],
    "118": [f"{PRAEFIX}/0/61/0"],
    "106": [f"{PRAEFIX}/8/0/0"],
}


async def keine_geraetetexte():
    from custom_components.heatnexus import geraetetexte

    return geraetetexte.Texte()


async def _erkennen(monkeypatch, sprache: str = "de"):
    from custom_components.heatnexus.client import WindhagerHttpClient

    c = WindhagerHttpClient("192.0.2.10", "geheim", levels=["info", "operate"], sprache=sprache)
    c.geraeteinfo = {"device": "MB66xx", "version": "1.0"}
    c.werksbezeichnung = {"20": "Solar ES"}

    async def fetch(url, semaphore=None):
        funktion = {"fctId": 0, "fctType": 13, "lock": False, "name": "Solar"}
        return [
            {"nodeId": 20, "neuronId": "0000SOLAR001", "name": "Solar", "functions": [funktion]}
        ]

    async def menue_ebenen(prefix):
        return {e: len(oids) for e, oids in EBENEN.items()}

    async def read_menu(prefix, menu_id, expected, gewuenscht, schluessel="OID"):
        return [{"OID": oid, "writeProt": True, "value": "40"} for oid in EBENEN[menu_id]]

    async def statische_adressen():
        return set()

    monkeypatch.setattr(c, "fetch", fetch)
    monkeypatch.setattr(c, "_menue_ebenen", menue_ebenen)
    monkeypatch.setattr(c, "_read_menu", read_menu)
    monkeypatch.setattr(c, "_statische_adressen", statische_adressen)
    monkeypatch.setattr(c, "geraeteinfo_holen", AsyncMock(return_value={}))
    monkeypatch.setattr(c, "_lade_geraetetexte", keine_geraetetexte)
    await c._discover()
    return c, {d["oid"]: d for d in c.devices if d.get("oid")}


async def test_solar_es_wird_je_instanz_mit_ihrem_namen_angelegt(monkeypatch):
    c, je_oid = await _erkennen(monkeypatch)
    assert "20/0/13" in c._struktur
    kollektor_1, kollektor_2 = je_oid[f"{PRAEFIX}/0/14/0"], je_oid[f"{PRAEFIX}/0/14/1"]
    assert kollektor_1["name"] == "Kollektortemperatur (Kollektor 1)"
    assert kollektor_2["name"] == "Kollektortemperatur (Kollektor 2)"
    assert kollektor_2["id"].endswith("-14-1") and kollektor_1["id"] != kollektor_2["id"]
    assert je_oid[f"{PRAEFIX}/0/61/0"]["name"] == "Solar Speichertemperatur (Speicher 1)"
    assert kollektor_1["level"] == "info" and kollektor_1["enabled_default"]


@pytest.mark.parametrize(("oid", "ebene"), [("/8/0/0", "operate"), ("/0/250/0", "info")])
async def test_einstellungen_und_unbenannte_werte_bleiben_ab_werk_aus(monkeypatch, oid, ebene):
    _, je_oid = await _erkennen(monkeypatch)
    assert je_oid[f"{PRAEFIX}{oid}"]["level"] == ebene
    assert not je_oid[f"{PRAEFIX}{oid}"]["enabled_default"]


async def test_die_instanz_folgt_der_sprache(monkeypatch):
    _, je_oid = await _erkennen(monkeypatch, "en")
    eintrag = je_oid[f"{PRAEFIX}/0/14/1"]
    assert eintrag["name"] == "Collector temperature (Collector 2)"
    assert eintrag["name_de"] == "Kollektortemperatur (Kollektor 2)"


def test_io5500_nennt_die_dritte_instanz_nach_ihrer_ebene():
    from custom_components.heatnexus.client import instanzen

    assert instanzen.instanz(12, ["118"]) == instanzen.Ebene("Energiezählkreis", 3, True)
    assert instanzen.instanz(13, ["106", "108"]) is None
    assert instanzen.instanz(9, ["116"]) is None
