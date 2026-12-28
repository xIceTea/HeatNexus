"""Eine Menüwurzel ohne Antwort ist eine Lücke, keine Absage."""

from __future__ import annotations

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

PRAEFIX = "/1/60/0"


@pytest.fixture
def anlage():
    from custom_components.heatnexus import client

    c = client.WindhagerHttpClient("192.0.2.10", "geheim", levels=["info", "operate"])
    c._wurzel_luecken, c._wurzel_ueberbrueckt = set(), set()
    return c


def _antwort(c, monkeypatch, status=None, fehler=None):
    async def menue_abruf(url):
        if fehler:
            raise fehler
        return None, status

    monkeypatch.setattr(c, "_menue_abruf", menue_abruf)


@pytest.mark.parametrize("status", [0, 502, 504])
async def test_eine_wurzel_ohne_antwort_bleibt_als_luecke(anlage, monkeypatch, status):
    _antwort(anlage, monkeypatch, status=status)
    assert await anlage._menue_ebenen(PRAEFIX) is None
    assert PRAEFIX in anlage._wurzel_luecken
    assert anlage.erkennung_unvollstaendig


async def test_eine_zeitueberschreitung_ist_ebenfalls_eine_luecke(anlage, monkeypatch):
    _antwort(anlage, monkeypatch, fehler=TimeoutError())
    assert await anlage._menue_ebenen(PRAEFIX) is None
    assert PRAEFIX in anlage._wurzel_luecken


async def test_eine_wurzel_ohne_menueliste_ist_keine_luecke(anlage, monkeypatch):
    _antwort(anlage, monkeypatch, status=404)
    assert await anlage._menue_ebenen(PRAEFIX) is None
    assert not anlage._wurzel_luecken


async def test_eine_gemeldete_funktion_liest_einzeln_weiter(anlage, monkeypatch):
    _antwort(anlage, monkeypatch, status=504)
    assert await anlage._read_function_menus(PRAEFIX, 9) == {}
    assert not anlage._wurzel_luecken


def test_die_bekannten_beschreibungen_des_teils_bleiben(anlage):
    kennung = anlage._geraetekennung(PRAEFIX)
    bekannt = [
        {"id": "a", "oid": f"{PRAEFIX}/0/7/0", "device_id": kennung},
        {"id": "b", "type": "sensor", "device_id": kennung},
        {"id": "c", "oid": "/1/60/1/0/7/0", "device_id": "anderes"},
    ]
    anlage._geraete_waehrend_einlesen = bekannt
    anlage._wurzel_luecken = {PRAEFIX}
    anlage.devices, anlage.oids = [], set()
    anlage._wurzel_luecken_ueberbruecken()
    assert {d["id"] for d in anlage.devices} == {"a", "b"}
    assert anlage.oids == {f"{PRAEFIX}/0/7/0"}
    assert anlage.erkennung_unvollstaendig


def test_eine_schweigende_wurzel_ohne_bekannten_teil_ist_keine_luecke(anlage):
    """Ein Bediengerät ohne eigene Funktion antwortet auf jede gesuchte mit 5xx."""
    anlage._geraete_waehrend_einlesen = [{"id": "a", "oid": "/1/15/0/0/7/0", "device_id": "x"}]
    anlage._wurzel_luecken = {"/1/90/0"}
    anlage.devices, anlage.oids = [], set()
    anlage._wurzel_luecken_ueberbruecken()
    assert not anlage.devices
    assert not anlage.erkennung_unvollstaendig


async def test_ein_lon_adressraum_ohne_antwort_haelt_die_erkennung_nicht_auf(anlage, monkeypatch):
    """Manche Bediengeräte beantworten ihren Adressraum nie."""
    _antwort(anlage, monkeypatch, status=500)
    anlage._wurzel_ueberbrueckt = set()
    await anlage._lese_nv("/1/90/32")
    assert not anlage.erkennung_unvollstaendig
    assert anlage._wurzel_ueberbrueckt == {"/1/90/32"}


async def test_eine_lon_ebene_ohne_antwort_behaelt_die_bekannten_werte(anlage, monkeypatch):
    praefix = "/1/60/32"

    async def ebenen(_prefix):
        return {"1": 3}

    async def ebene(*_args, **_kw):
        raise TimeoutError

    monkeypatch.setattr(anlage, "_menue_ebenen", ebenen)
    monkeypatch.setattr(anlage, "_read_menu", ebene)
    anlage._geraete_waehrend_einlesen = [{"id": "nv", "oid": f"{praefix}/1/2/0"}]
    anlage.devices, anlage.oids = [], set()

    await anlage._lese_nv(praefix)
    anlage._wurzel_luecken_ueberbruecken()

    assert [d["id"] for d in anlage.devices] == ["nv"]


def test_von_einem_lon_adressraum_bleiben_nur_seine_adressen(anlage):
    kennung = anlage._geraetekennung("/1/60/0")
    anlage._geraete_waehrend_einlesen = [
        {"id": "nv", "oid": "/1/60/32/1/2/0", "device_id": kennung},
        {"id": "kessel", "oid": "/1/60/0/0/7/0", "device_id": kennung},
    ]
    anlage._wurzel_ueberbrueckt = {"/1/60/32"}
    anlage.devices, anlage.oids = [], set()
    anlage._wurzel_luecken_ueberbruecken()
    assert [d["id"] for d in anlage.devices] == ["nv"]


async def test_eine_ebene_ohne_angekuendigte_laenge_wird_zu_ende_gelesen(anlage, monkeypatch):
    """Nennt die Menüliste keine Anzahl, endet das Lesen erst mit der kurzen Seite."""
    seiten = {
        "": [{"OID": f"{PRAEFIX}/0/{n}/0"} for n in range(10)],
        "?offset=10": [{"OID": f"{PRAEFIX}/0/{n}/0"} for n in range(10, 14)],
    }

    async def menue_abruf(url):
        return seiten[url.partition(f"{PRAEFIX}/7")[2]], 200

    monkeypatch.setattr(anlage, "_menue_abruf", menue_abruf)
    anlage._menue_luecken = {}
    assert len(await anlage._read_menu(PRAEFIX, "7", 0, None)) == 14
