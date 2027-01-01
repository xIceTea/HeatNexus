"""Kesseltemperatur aus dem Status, den ein Pufferlademodul vom gebundenen Kessel empfängt.

Ein Kessel, den das Bediengerät nicht als Knoten führt, ist sonst nirgends zu sehen.
Adressen und Kennungen sind erfunden.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

PRAEFIX_NV = "/1/15/32"
STATUS_OID = f"{PRAEFIX_NV}/0/44/0"
GEBUNDEN = "0x0300010000600a1e7fff01f40190157c0000000000000000000000000000"
LEER = "0x" + "00" * 30


@pytest.mark.parametrize(
    ("status", "erwartet"),
    [
        ("0x0300010000a51cfc7fff01f40190157c", 74.2),
        ("0x0300010000a51a907fff01f40190157c", 68.0),
        ("0x0300010000600a1e7fff01f40190157c", 25.9),
        ("0x0300000005b407807fff01f400961194", 19.2),
        ("0x0200010002921e847fff003c11940000", 78.12),
    ],
)
def test_die_kesseltemperatur_steht_in_den_bytes_sechs_und_sieben(status, erwartet):
    from custom_components.heatnexus.lon import pmx_status

    assert pmx_status(status)["kesseltemperatur"] == pytest.approx(erwartet)


@pytest.mark.parametrize("wert", [LEER, "", None, "-", "0xzz", "0x0300"])
def test_ohne_gebundenen_kessel_gibt_es_keinen_status(wert):
    from custom_components.heatnexus.lon import pmx_status

    assert pmx_status(wert) is None


@pytest.mark.parametrize(
    ("status", "erwartet"),
    [
        ("0x030002c800681c7a300c01f40190157c", 100.0),
        ("0x0300040000681c667fff01f40190157c", 0.0),
        ("0x03000264006800007fff", 50.0),
    ],
)
def test_die_kesselleistung_steht_in_byte_drei_in_halben_prozent(status, erwartet):
    from custom_components.heatnexus.lon import pmx_status

    assert pmx_status(status)["kesselleistung"] == erwartet


def test_die_marke_ohne_wert_ist_keine_temperatur():
    from custom_components.heatnexus.lon import pmx_status

    assert pmx_status("0x03000100006a7fff7fff")["kesseltemperatur"] is None


async def keine_geraetetexte():
    from custom_components.heatnexus import geraetetexte

    return geraetetexte.Texte()


async def _erkennen(
    monkeypatch,
    status: str | None,
    mit_kessel: bool = False,
    lon: bool = False,
    lon_kessel: bool = False,
    ohne_namen: bool = False,
):
    """Ein Pufferlademodul (fct 16) mit Bus-Eingang, auf Wunsch neben einem eigenen Kessel."""
    from custom_components.heatnexus import client

    c = client.WindhagerHttpClient("192.0.2.10", "geheim", levels=["info", "operate"], lon=lon)
    c.geraeteinfo = {"device": "MB66xx", "version": "1.0"}
    c.werksbezeichnung = {"15": "WFBPK"}
    knoten = [
        {
            "nodeId": 15,
            "neuronId": "0000MODUL001",
            "name": "WFBPK",
            "functions": [
                {"fctId": 0, "fctType": 16, "lock": False, "name": "Pufferladen"},
                {"fctId": 32, "fctType": -1, "lock": False, "name": "NV's"},
            ],
        }
    ]
    if ohne_namen:
        c.werksbezeichnung = {}
        knoten[0].pop("name")
        knoten[0]["functions"] = [f for f in knoten[0]["functions"] if f["fctType"] == -1]
    if mit_kessel:
        knoten.append(
            {
                "nodeId": 60,
                "neuronId": "0000BIOWIN01",
                "name": "BioWIN",
                "functions": [{"fctId": 0, "fctType": 9, "lock": False, "name": "BioWIN"}],
            }
        )

    if lon_kessel:
        knoten.append(
            {
                "nodeId": 55,
                "neuronId": "0000FIRE0001",
                "programId": "0000001407000000",
                "functions": [],
            }
        )

    async def fetch(url, semaphore=None):
        return knoten

    async def get(url, semaphore=None, frist=None):
        if url.endswith(f"lookup{PRAEFIX_NV}"):
            return [{"id": 0, "count": 1}], 200
        if f"lookup{PRAEFIX_NV}/0" in url:
            return [{"nvIndex": 44, "nvName": "B1_nviPmxSta", "value": "-"}], 200
        return None, 404

    async def read_function_menus(prefix, fct_type):
        if fct_type == 9:
            return {f"{prefix}/0/7/0": {"writeProt": True, "unit": "°C", "value": "76.4"}}
        return {}

    async def statische_adressen():
        return set()

    async def fetch_oids(oids):
        return {o: status if o == STATUS_OID else "0.0" for o in oids if status or o != STATUS_OID}

    monkeypatch.setattr(c, "fetch", fetch)
    monkeypatch.setattr(c, "_get", get)
    monkeypatch.setattr(c, "_read_function_menus", read_function_menus)
    monkeypatch.setattr(c, "_statische_adressen", statische_adressen)
    monkeypatch.setattr(c, "_lade_geraetetexte", keine_geraetetexte)

    async def fetch_object(oid):
        return None, 404

    monkeypatch.setattr(c, "fetch_oids", fetch_oids)
    monkeypatch.setattr(c, "fetch_object", fetch_object)
    await c._discover()
    await c._apply_metadata()
    return c


def _am_bus(c) -> list[dict]:
    return [d for d in c.devices if d.get("type") == "kessel_am_bus"]


async def test_ein_gebundener_kessel_zeigt_seine_temperatur_am_modul(monkeypatch):
    """Auch ohne den Bus-Schalter: Sonst bliebe der Kessel unsichtbar."""
    c = await _erkennen(monkeypatch, GEBUNDEN)

    werte = {d["feld"]: d for d in _am_bus(c)}
    assert set(werte) == {"kesseltemperatur", "kesselleistung"}
    temperatur = werte["kesseltemperatur"]
    assert temperatur["oid"] == STATUS_OID
    assert all(d["enabled_default"] for d in werte.values())
    assert (temperatur["unit"], werte["kesselleistung"]["unit"]) == ("°C", "%")
    assert temperatur["id"].endswith("-kesseltemperatur")
    modul = next(d for d in c.devices if d.get("fct_type") == 16 and d not in _am_bus(c))
    assert temperatur["device_id"] == modul["device_id"]


async def test_ohne_gebundenen_kessel_entsteht_keine_temperatur(monkeypatch):
    c = await _erkennen(monkeypatch, LEER)

    assert _am_bus(c) == []
    assert STATUS_OID not in c.oids


async def test_fuehrt_die_steuerung_den_kessel_selbst_entfaellt_die_temperatur(monkeypatch):
    """Sein Datenpunkt liefert dieselbe Zahl."""
    c = await _erkennen(monkeypatch, GEBUNDEN, mit_kessel=True)

    assert _am_bus(c) == []


async def test_ein_lon_kessel_nach_klasse_zaehlt_als_eigener_kessel(monkeypatch):
    c = await _erkennen(monkeypatch, GEBUNDEN, lon_kessel=True)

    assert _am_bus(c) == []


async def test_ein_ausgebliebener_abruf_verwirft_die_werte_nicht(monkeypatch):
    c = await _erkennen(monkeypatch, None)

    assert len(_am_bus(c)) == 2
    assert STATUS_OID in c.oids


def test_der_kesselstatus_laeuft_im_mittleren_takt():
    """Er dient als Temperatur einer Wärmequelle und darf nicht eine Viertelstunde nachhinken."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    beschreibung = {
        "type": "kessel_am_bus",
        "nv_name": "B1_nviPmxSta",
        "device_class": "temperature",
    }
    assert WindhagerHttpClient._poll_klasse(beschreibung) == "normal"


async def test_mit_dem_bus_schalter_bleibt_auch_der_rohe_status(monkeypatch):
    c = await _erkennen(monkeypatch, GEBUNDEN, lon=True)

    assert len(_am_bus(c)) == 2
    roh = [d for d in c.devices if d.get("nv_name") == "B1_nviPmxSta" and d not in _am_bus(c)]
    assert len(roh) == 1
    assert roh[0]["enabled_default"] is False
    assert STATUS_OID in c.oids


def _sensor(wert, feld="kesseltemperatur"):
    from custom_components.heatnexus.sensor.ableitungen import WindhagerKesselAmBusSensor

    entitaet = WindhagerKesselAmBusSensor.__new__(WindhagerKesselAmBusSensor)
    entitaet.coordinator = SimpleNamespace(data={"oids": {STATUS_OID: wert}})
    entitaet._oid = STATUS_OID
    entitaet._descriptor = {"type": "kessel_am_bus", "nv_name": "B1_nviPmxSta"}
    entitaet._feld = feld
    return entitaet


def test_der_sensor_liest_die_temperatur_aus_dem_status():
    assert _sensor(GEBUNDEN).native_value == pytest.approx(25.9)


def test_der_sensor_liest_die_leistung_aus_dem_status():
    assert _sensor(GEBUNDEN, "kesselleistung").native_value == 0.0


def test_der_sensor_bleibt_ohne_status_leer():
    assert _sensor(LEER).native_value is None


# Die älteste HA-Fassung lässt beim Abbau gelegentlich ein verzögertes Speichern der Registry stehen.
@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_ein_kessel_als_quelle_nimmt_die_temperatur_vom_bus(
    hass, enable_custom_integrations, monkeypatch
):
    """Wer keinen Fühler wählt, bekommt den Wert, den das Modul vom Kessel empfängt."""
    from homeassistant.data_entry_flow import FlowResultType
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN, SUBEINTRAG_QUELLE

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        data={CONF_SYSTEMS: [{"host": "192.0.2.10", "label": "Anlage 1"}]},
    )
    eintrag.add_to_hass(hass)
    # Kein Neuladen im Hintergrund: Es liefe über das Testende hinaus.
    neu_laden = []
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", neu_laden.append)
    kennung = "0000MODUL001-nv-0-44-b1-nvipmxsta-kesseltemperatur"
    sensor = er.async_get(hass).async_get_or_create("sensor", DOMAIN, kennung, config_entry=eintrag)
    leistung = {"id": "0000MODUL001-leistung", "type": "kessel_am_bus", "feld": "kesselleistung"}
    temperatur = {"id": kennung, "type": "kessel_am_bus", "feld": "kesseltemperatur"}
    er.async_get(hass).async_get_or_create("sensor", DOMAIN, leistung["id"], config_entry=eintrag)
    koordinator = SimpleNamespace(data={"devices": [leistung, temperatur]})
    eintrag.runtime_data = {"coordinators": {"192.0.2.10": koordinator}}

    ablauf = await hass.config_entries.subentries.async_init(
        (eintrag.entry_id, SUBEINTRAG_QUELLE), context={"source": "user"}
    )
    await hass.config_entries.subentries.async_configure(
        ablauf["flow_id"],
        {
            "name": "FireWIN",
            "art": "kessel",
            "bedingung_art": "zustand",
            "quelle": "binary_sensor.brenner",
        },
    )
    ergebnis = await hass.config_entries.subentries.async_configure(ablauf["flow_id"], {})

    assert ergebnis["type"] is FlowResultType.CREATE_ENTRY
    assert ergebnis["data"]["temperatur"] == sensor.entity_id
    assert neu_laden == [eintrag.entry_id]


async def test_ohne_werksbezeichnung_heisst_das_geraet_nach_seinem_knoten(monkeypatch):
    c = await _erkennen(monkeypatch, GEBUNDEN, ohne_namen=True)
    assert {d["device_name"] for d in _am_bus(c)} == {"Knoten 15"}
