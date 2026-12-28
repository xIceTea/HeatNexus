"""Profil und LON-Bus ohne gespeicherte Wahl: Der Client entscheidet bei jedem Start.

Gespeichert wird nur eine Abweichung; „automatisch“ hat keinen Schlüssel.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

from . import test_andere_baureihe as _baureihe  # noqa: E402
from .test_einrichtung_abruf import HOST, OHNE_TOUCH, TOUCH, _abruffeld, _optionen  # noqa: E402

EBENEN = "info,operate,service"


async def _keine_adressen():
    return set()


async def _anlage(
    monkeypatch, *, lon, typ: int | None = 9, bus: bool = True, grundumfang: bool = True
):
    """Eine Erkennung mit einem Kessel; ohne `typ` meldet `/1` nur den Adressraum."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    c = WindhagerHttpClient(HOST, "geheim", lon=lon, lon_grundumfang=grundumfang)
    c.geraeteinfo, c.werksbezeichnung = dict(OHNE_TOUCH), {"60": "Kessel"}
    funktionen = [{"fctId": 32, "fctType": -1, "lock": False, "name": "NV's"}] if bus else []
    if typ is not None:
        funktionen.append({"fctId": 0, "fctType": typ, "lock": False, "name": "Kessel"})

    async def fetch(_url, semaphore=None):
        return [{"nodeId": 60, "neuronId": "0000KESSEL01", "name": "K", "functions": funktionen}]

    async def menues(prefix, _fct_type):
        ungemeldet = _baureihe.UNGEMELDET
        return dict(ungemeldet["datenpunkte"]) if prefix == ungemeldet["praefix"] else {}

    async def adressraum(prefix, *_ziel):
        c.gelesen.append(prefix)

    c.gelesen = []
    monkeypatch.setattr(c, "fetch", fetch)
    monkeypatch.setattr(c, "_read_function_menus", menues)
    monkeypatch.setattr(c, "_lese_nv", adressraum)
    monkeypatch.setattr(c, "_statische_adressen", _keine_adressen)
    monkeypatch.setattr(c, "geraeteinfo_holen", AsyncMock(return_value={}))
    monkeypatch.setattr(c, "_lade_geraetetexte", _baureihe.keine_geraetetexte)
    await c._discover()
    return c


@pytest.mark.parametrize(
    ("lage", "erwartet"),
    [
        pytest.param({"typ": None}, True, id="biowin-nur-adressraum-gemeldet"),
        pytest.param({"typ": 9}, True, id="biowin-gemeldet"),
        pytest.param({"typ": 9, "bus": False}, False, id="biowin-am-touch-ohne-adressraum"),
        pytest.param({"typ": 25}, False, id="andere-baureihe-mit-adressraum"),
    ],
)
async def test_ohne_wahl_entscheidet_die_erkennung_ueber_den_bus(monkeypatch, lage, erwartet):
    c = await _anlage(monkeypatch, lon=None, **lage)
    assert c.lon is erwartet
    # Der Grundumfang liest den Adressraum überall, wo es ihn gibt.
    assert c.gelesen == (["/1/60/32"] if lage.get("bus", True) else [])
    assert c.export_discovery()["lon"] is erwartet


@pytest.mark.parametrize("wahl", [True, False])
@pytest.mark.parametrize("typ", [None, 25])
async def test_eine_gespeicherte_wahl_zum_bus_gilt_weiter(monkeypatch, wahl, typ):
    assert (await _anlage(monkeypatch, lon=wahl, typ=typ)).lon is wahl


async def test_ein_uebernommener_stand_meldet_fehlende_buswerte(monkeypatch):
    ohne_bus = (await _anlage(monkeypatch, lon=False, typ=None)).export_discovery()
    mit_bus = (await _anlage(monkeypatch, lon=None, typ=None)).export_discovery()
    client = await _anlage(monkeypatch, lon=None, typ=None)

    client.restore_discovery(ohne_bus)
    assert (client.lon, client.bus_fehlt) == (True, True)
    # Vor dem Ende des Vollabzugs gespeichert, fehlen sie weiter.
    client.restore_discovery(client.export_discovery())
    assert (client.lon, client.bus_fehlt) == (True, True)
    client.restore_discovery(mit_bus)
    assert (client.lon, client.bus_fehlt) == (True, False)


async def test_der_vollabzug_holt_die_fehlenden_buswerte(monkeypatch):
    ohne_bus = (await _anlage(monkeypatch, lon=False, typ=None)).export_discovery()
    client = await _anlage(monkeypatch, lon=None, typ=None)
    client.restore_discovery(ohne_bus)
    await client._discover()
    assert not client.bus_fehlt
    assert client.export_discovery()["lon"] is True


@pytest.mark.parametrize(("typ", "bus_fehlt"), [(9, True), (25, False)])
async def test_der_adressraum_bleibt_ohne_bus_und_grundumfang_bekannt(monkeypatch, typ, bus_fehlt):
    ohne = await _anlage(monkeypatch, lon=False, typ=typ, grundumfang=False)
    assert ohne.mit_adressraum
    client = await _anlage(monkeypatch, lon=None, typ=typ, grundumfang=False)
    abdruck = client._struktur
    client.restore_discovery(ohne.export_discovery())
    assert client.bus_fehlt is bus_fehlt
    # Ohne Bus gleicht der Abdruck dem alten; ein geänderter Aufbau wird nicht gemeldet.
    assert (client._struktur == abdruck) is not bus_fehlt


def _umfang(optionen: dict) -> dict:
    from custom_components.heatnexus.erkennungsstand import umfang_der_anlage

    hass = SimpleNamespace(
        config=SimpleNamespace(language="de"),
        config_entries=SimpleNamespace(async_entries=lambda _domain: []),
    )
    eintrag = SimpleNamespace(
        entry_id="e", data={"systems": [{"host": HOST}]}, options={HOST: optionen}
    )
    return umfang_der_anlage(hass, eintrag, HOST)


def test_der_fingerabdruck_des_bestands_bleibt():
    from custom_components.heatnexus.erkennungsstand import umfang_fingerprint

    ohne, aus, an = (_umfang(o) for o in ({}, {"lon": False}, {"lon": True}))
    assert (ohne["lon"], aus["lon"], an["lon"]) == (None, False, True)
    assert umfang_fingerprint(ohne) == umfang_fingerprint(aus) == f"{EBENEN}|0000|USER"
    assert umfang_fingerprint(an) == f"{EBENEN}|0001|USER"


def test_nur_aus_ist_eine_abwahl_des_busses():
    from custom_components.heatnexus.erkennungsstand import bus_abgewaehlt
    from custom_components.heatnexus.stilllegung import quelle_abgeschaltet, umfang_verkleinert

    def verkleinert(alt, neu):
        return umfang_verkleinert({HOST: {"lon": alt}}, {HOST: {"lon": neu}})

    assert verkleinert(True, False) and verkleinert(None, False)
    # „Automatisch“ nimmt keine Entität weg, auch wenn der Bus vorher an war.
    assert not verkleinert(True, None) and not verkleinert(False, None)
    assert not quelle_abgeschaltet("SN-nv-x", {HOST: {"lon": None}})
    assert quelle_abgeschaltet("SN-nv-x", {HOST: {"lon": False}})
    # Ein Stand mit Buswerten gilt nach „aus“ nicht mehr, sonst bleibt er.
    assert bus_abgewaehlt({"lon": True}, {"lon": False})
    assert not bus_abgewaehlt({"lon": True}, {"lon": None})
    assert not bus_abgewaehlt({}, {"lon": False})


@pytest.mark.parametrize(
    ("eingabe", "erwartet"),
    [("automatisch", None), (None, None), ("an", True), (True, True), ("aus", False)],
)
def test_automatisch_schreibt_keinen_schluessel_fuer_den_bus(eingabe, erwartet):
    from custom_components.heatnexus.formulare import normalize_options

    assert normalize_options({"lon": eingabe}).get("lon") is erwartet
    assert ("lon" in normalize_options({"lon": eingabe})) is (erwartet is not None)


@pytest.mark.parametrize("info", [TOUCH, OHNE_TOUCH])
async def test_optionen_ohne_aenderung_speichern_weder_profil_noch_bus(monkeypatch, info):
    optionen = await _optionen(info, monkeypatch)
    optionen.config_entry.data = {"systems": [{"host": HOST, "username": "USER"}]}
    optionen._host = HOST
    monkeypatch.setattr(type(optionen), "async_create_entry", lambda _self, data: data)
    felder, _ = optionen._abruf(HOST)
    vorgabe = _abruffeld(felder).default()
    assert vorgabe == "automatisch"

    gespeichert = await optionen.async_step_system(
        {str(_abruffeld(felder)): vorgabe, "lon": "automatisch", "levels": []}
    )

    assert not {"profil", "lon"} & set(gespeichert[HOST])


def test_ohne_gespeichertes_profil_entscheidet_die_steuerung_beim_start():
    """Die Einrichtung speichert kein Profil, auch wenn sie das Bediengerät nicht erkennt."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(HOST, "geheim")
    client.profil_waehlen(None)
    assert client.profil == "standard"
    # Beim Start antwortet die Steuerung und ist ein InfoWIN Touch.
    client.geraeteinfo = dict(TOUCH)
    assert client.profil == "schongang"


def test_eine_neue_steuerung_uebernimmt_profil_bus_und_modbus_nicht():
    from custom_components.heatnexus.steuerungen import optionen_fuer_neue

    vorbild = {"profil": "standard", "lon": True, "modbus": True, "laufzeit_tage": 30}
    eintrag = SimpleNamespace(data={"systems": [{"host": HOST}]}, options={HOST: vorbild})
    assert optionen_fuer_neue(eintrag) == {"laufzeit_tage": 30}


def test_eine_neue_steuerung_uebernimmt_sparbestand_und_kesselart_nicht():
    from custom_components.heatnexus.steuerungen import optionen_fuer_neue

    vorbild = {
        "funktionen_aus": ["thermostat"],
        "kesselart": "hackgut",
        "kesselwert": "leistung",
        "modulpumpe": True,
    }
    eintrag = SimpleNamespace(data={"systems": [{"host": HOST}]}, options={HOST: vorbild})
    assert optionen_fuer_neue(eintrag) == {}


def test_eine_neue_steuerung_schreibt_keinen_strompreis_ohne_eigene_wahl():
    from custom_components.heatnexus.steuerungen import optionen_fuer_neue

    vorbild = {
        "hybridpreis": True,
        "stromtarif": True,
        "stromtarif_quelle": "sensor.preis",
        "wp_stromzaehler": "sensor.zaehler",
    }
    eintrag = SimpleNamespace(data={"systems": [{"host": HOST}]}, options={HOST: vorbild})
    assert optionen_fuer_neue(eintrag) == {}
