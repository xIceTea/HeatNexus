"""Einrichtung einer Anlage hinter der LON-Bridge: Ablauf, Eintrag, Sperren und neue Suche."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from functools import partial
import json
import re
import socket
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed, flush_store

from custom_components.heatnexus.const import (
    CONF_KNOTEN,
    CONF_SYSTEMS,
    CONF_VERBINDUNG,
    DOMAIN,
    VERBINDUNG_LON,
)
from custom_components.heatnexus.exceptions import WindhagerWriteError
from custom_components.heatnexus.geraete import LON_KESSEL

from .lon_nachbildung import Bus, Nachbildung, kesselanlage, pruefanlage

pytestmark = [pytest.mark.requires_ha, pytest.mark.usefixtures("socket_enabled")]

PASSWORT = "prüfwort"
KENNUNG = "02a4c6e8000f"


@pytest.fixture(autouse=True)
def _umgebung(enable_custom_integrations, monkeypatch):
    """Eigene Integrationen laden; der Abstand der Anfragen entfällt im Test."""
    from custom_components.heatnexus.client import lon_leitung

    urspruenglich = lon_leitung.Bridge.__init__
    monkeypatch.setattr(
        lon_leitung.Bridge,
        "__init__",
        lambda self, host, port, passwort: urspruenglich(self, host, port, passwort, 0),
    )
    # „localhost" meint sonst je nach Rechner zuerst ::1, und dorthin lässt die Testumgebung nicht.
    monkeypatch.setattr(
        asyncio, "open_connection", partial(asyncio.open_connection, family=socket.AF_INET)
    )


@pytest.fixture
async def bridge(socket_enabled):
    server = Nachbildung(Bus(pruefanlage("biowin-1403")), PASSWORT)
    server.port = await server.starten()
    yield server
    await server.beenden()


async def _absenden(hass, port: int, passwort: str = PASSWORT) -> dict:
    ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    return await hass.config_entries.flow.async_configure(
        ablauf["flow_id"],
        {"host": "127.0.0.1", "password": passwort, "anschluss": {"port": port}},
    )


async def _einrichten(hass, port: int):
    schritt = await _absenden(hass, port)
    assert schritt["step_id"] == "fertig", schritt.get("errors")
    fertig = await hass.config_entries.flow.async_configure(schritt["flow_id"], {"label": "Haus"})
    await hass.async_block_till_done(wait_background_tasks=True)
    return fertig["result"]


async def test_auch_nach_langem_aufraeumen_wird_das_laden_nachgeholt(hass, bridge, monkeypatch):
    """Bis das Aufräumen fertig ist, gilt der Eintrag noch nicht als gescheitert."""
    from custom_components import heatnexus

    begonnen = asyncio.Event()
    schritt = await _absenden(hass, bridge.port)
    zuruecknehmen = heatnexus._einrichtung_zuruecknehmen

    async def warten(*args, **kwargs):
        begonnen.set()
        await asyncio.Event().wait()

    async def langsam(*args):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=5))
        await asyncio.sleep(0)
        await zuruecknehmen(*args)

    monkeypatch.setattr(heatnexus, "_einrichtung_zuruecknehmen", langsam)
    with patch("custom_components.heatnexus._anlagen_einbinden", warten):
        absenden = asyncio.create_task(
            hass.config_entries.flow.async_configure(schritt["flow_id"], {"label": "Haus"})
        )
        await begonnen.wait()
        absenden.cancel()
        with pytest.raises(asyncio.CancelledError):
            await absenden
    neu = hass.config_entries.async_entries(DOMAIN)[0]
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert neu.state is ConfigEntryState.LOADED
    await hass.config_entries.async_unload(neu.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize("abschnitt", ["_anlagen_vorbereiten", "_anlagen_einbinden"])
async def test_ein_verlassener_dialog_laesst_keinen_fehler_zurueck(
    hass, bridge, hass_storage, abschnitt
):
    """Home Assistant bricht das Laden ab, wenn der Nutzer die Seite währenddessen verlässt."""
    weiter = asyncio.Event()
    begonnen = asyncio.Event()
    schritt = await _absenden(hass, bridge.port)

    async def warten(*args, **kwargs):
        begonnen.set()
        await weiter.wait()

    with patch(f"custom_components.heatnexus.{abschnitt}", warten):
        absenden = asyncio.create_task(
            hass.config_entries.flow.async_configure(schritt["flow_id"], {"label": "Haus"})
        )
        await begonnen.wait()
        absenden.cancel()
        with pytest.raises(asyncio.CancelledError):
            await absenden
    neu = hass.config_entries.async_entries(DOMAIN)[0]
    assert neu.state is ConfigEntryState.SETUP_ERROR
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=5))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert neu.state is ConfigEntryState.LOADED
    # Home Assistant verschiebt das Speichern nach der echten Uhr, die der Test nicht vorstellt.
    await flush_store(hass.config_entries._store)
    gesichert = hass_storage["core.config_entries"]["data"]["entries"]
    assert neu.entry_id in [e["entry_id"] for e in gesichert]
    await hass.config_entries.async_unload(neu.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
async def eintrag(hass, bridge):
    neu = await _einrichten(hass, bridge.port)
    yield neu
    await hass.config_entries.async_unload(neu.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_die_fassung_steht_gleich_nach_dem_einlesen_am_kessel(hass, eintrag):
    """Der Kessel ist schon vor dem Einlesen angelegt; da war seine Fassung noch nicht gelesen."""
    from homeassistant.helpers import device_registry as dr

    await _naechster_abruf(hass, eintrag)
    geraete = dr.async_entries_for_config_entry(dr.async_get(hass), eintrag.entry_id)
    fassungen = {g.name: g.sw_version for g in geraete if "BioWIN" in g.name or "Kreis" in g.name}
    assert len(fassungen) == 4
    assert all(fassungen.values()), fassungen


def _client(eintrag):
    return eintrag.runtime_data["coordinators"]["127.0.0.1"].client


async def test_der_abschluss_nennt_die_bridge(hass, bridge):
    schritt = await _absenden(hass, bridge.port)
    assert schritt["step_id"] == "fertig"
    assert "verbindung_bridge" in schritt["data_schema"].schema
    assert "verbindung" not in schritt["data_schema"].schema


@pytest.mark.parametrize(("klasse", "name"), sorted(LON_KESSEL.items()))
async def test_der_abschluss_nennt_den_kessel_zuerst(hass, bridge, klasse, name):
    hass.config.language = "de"
    bridge.bus = Bus(kesselanlage(klasse))
    schritt = await _absenden(hass, bridge.port)
    assert (
        schritt["description_placeholders"]["gefunden"] == f"{name}, Kreis 15, Kreis 16, Kreis 17"
    )


async def test_der_eintrag_fuehrt_die_geraete_am_bus(eintrag, bridge):
    from custom_components.heatnexus.client.lonbridge import LonBridgeClient

    system = eintrag.data[CONF_SYSTEMS][0]
    assert system[CONF_VERBINDUNG] == VERBINDUNG_LON
    assert system["port"] == bridge.port
    assert system["kennung"] == KENNUNG == eintrag.unique_id
    assert {k["nodeId"] for k in system[CONF_KNOTEN]} == {
        int(z.split()[0]) for z in bridge.bus.knoten()
    }
    assert isinstance(_client(eintrag), LonBridgeClient)


@pytest.mark.parametrize(
    ("klasse", "name"),
    [
        ("1203", "JetWIN"),
        ("1403", "BioWIN"),
        ("1404", "SilvaWIN"),
        ("1407", "FireWIN"),
        ("1409", "LogWIN"),
        ("140a", "VarioWIN"),
        ("140b", "BioWIN XL"),
        ("140c", "BioWIN 2"),
    ],
)
async def test_jeder_kessel_laesst_sich_einrichten(hass, bridge, caplog, klasse, name):
    """Vom Formular bis zum Zustand in Home Assistant, mit dem Namen des Kessels."""
    bridge.bus = Bus(kesselanlage(klasse))
    neu = await _einrichten(hass, bridge.port)
    try:
        client = _client(neu)
        kessel = [d for d in client.devices if str(d.get("oid", "")).startswith("/1/60/")]
        temperatur = er.async_get(hass).async_get_entity_id(
            "sensor", DOMAIN, f"{kessel[0]['id'].split('-')[0]}-0-0-7-0"
        )
        soll = bridge.bus.saetze["/1/60/0/0/7/0"]["value"]
        assert name in kessel[0]["device_name"]
        assert not client.erkennung_unvollstaendig
        assert client.nur_lesend
        assert float(hass.states.get(temperatur).state) == float(soll)
        assert [r.message for r in caplog.records if r.levelname == "ERROR"] == []
        await _naechster_abruf(hass, neu)
        sichtbar = [e for e in _entitaeten(hass, neu) if not e.disabled_by]
        ohne_wert = {
            f"02a4c6e8{int(o.split('/')[2]):04x}-{'-'.join(o.split('/')[3:])}"
            for o, satz in bridge.bus.saetze.items()
            if satz.get("value") in ("-", "-.-", "3276.7")
        }
        leer = {e.unique_id for e in sichtbar if hass.states.is_state(e.entity_id, "unavailable")}
        assert leer <= ohne_wert
        namen = [(e.device_id, e.original_name) for e in sichtbar]
        assert len(namen) == len(set(namen))
        assert not [n for _, n in namen if re.search(r"\(\d+/\d+\)", n or "")]
    finally:
        await hass.config_entries.async_unload(neu.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)


async def _naechster_abruf(hass, eintrag):
    """Die Meldung entsteht aus einem Kesselwert; im ersten Abruf fehlt er noch."""
    await next(iter(eintrag.runtime_data["coordinators"].values())).async_refresh()
    await hass.async_block_till_done()


def _entitaeten(hass, eintrag):
    return er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)


@pytest.mark.parametrize(
    ("code", "stoerung", "text"),
    [(0, "off", "Keine Störung"), (346, "on", "Verkleidungstür offen")],
)
async def test_der_alarmcode_des_kessels_wird_zur_meldung(hass, bridge, code, stoerung, text):
    """Am Bus gibt es keinen Meldungstext; Module melden gar nichts und bekommen keine leere Anzeige."""
    hass.config.language = "de"
    bridge.bus.kessel[60][5] = code.to_bytes(2, "big")
    neu = await _einrichten(hass, bridge.port)
    try:
        await _naechster_abruf(hass, neu)
        ids = {e.unique_id: e.entity_id for e in _entitaeten(hass, neu) if "-fe01" in e.unique_id}
        kessel = {k.partition("-")[2]: hass.states.get(v).state for k, v in ids.items()}
        assert len(ids) == 4, ids
        assert kessel["fe01stoerung"] == stoerung
        assert kessel["fe01text"] == text
        assert kessel["fe01liste"] == str(int(code > 0))
    finally:
        await hass.config_entries.async_unload(neu.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_die_adresse_genuegt(hass, bridge, monkeypatch):
    """Schweigt unter der Adresse eine Steuerung, fragt die Einrichtung am Port der Bridge."""
    from custom_components.heatnexus import config_flow

    monkeypatch.setattr(config_flow, "bridge_port", lambda _port: bridge.port)
    schritt = await _absenden(hass, 80)
    assert schritt["step_id"] == "fertig", schritt["errors"]


async def test_die_eigene_seite_der_bridge_stoert_die_suche_nicht(hass, bridge, monkeypatch):
    """Am Webport antwortet die Seite der Bridge; die Adressen einer Steuerung kennt sie nicht."""
    from aiohttp import web

    from custom_components.heatnexus import config_flow

    async def seite(_anfrage):
        return web.Response(text="<!doctype html>", content_type="text/html")

    app = web.Application()
    app.router.add_get("/", seite)
    laeufer = web.AppRunner(app)
    await laeufer.setup()
    ort = web.TCPSite(laeufer, "127.0.0.1", 0)
    await ort.start()
    monkeypatch.setattr(config_flow, "bridge_port", lambda _port: bridge.port)
    try:
        schritt = await _absenden(hass, laeufer.addresses[0][1])
        assert schritt["step_id"] == "fertig", schritt["errors"]
    finally:
        await laeufer.cleanup()


async def test_die_adresse_genuegt_auch_im_netz_der_steuerung(hass, bridge, monkeypatch):
    """Die Bridge arbeitet auch in einem Heimnetz, das eine Steuerung selbst belegt."""
    from custom_components.heatnexus import config_flow

    monkeypatch.setattr(config_flow, "bridge_port", lambda _port: bridge.port)
    monkeypatch.setattr(config_flow, "_im_reservierten_netz", lambda _host: True)
    schritt = await _absenden(hass, 80)
    assert schritt["step_id"] == "fertig", schritt["errors"]


async def test_am_port_der_bridge_kommt_keine_http_anfrage(hass, bridge, monkeypatch):
    from custom_components.heatnexus import config_flow

    monkeypatch.setattr(config_flow, "LON_PORT", bridge.port)
    assert (await _absenden(hass, bridge.port))["step_id"] == "fertig"
    assert not [z for z in bridge.zeilen if z.startswith("GET")]


async def test_eine_neue_adresse_bleibt_bei_der_bridge(hass, eintrag, bridge):
    """Neu konfigurieren behält Verbindungsart und Geräte am Bus."""
    ablauf = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": eintrag.entry_id}
    )
    ergebnis = await hass.config_entries.flow.async_configure(
        ablauf["flow_id"],
        {"anlage": "127.0.0.1", "host": "localhost", "anschluss": {"port": bridge.port}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ergebnis["reason"] == "reconfigure_successful"
    system = eintrag.data[CONF_SYSTEMS][0]
    assert (system["host"], system[CONF_VERBINDUNG]) == ("localhost", VERBINDUNG_LON)
    assert system[CONF_KNOTEN]


async def test_ein_neustart_sucht_nicht_erneut(hass, eintrag, bridge):
    bridge.zeilen.clear()
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "SCAN" not in bridge.zeilen


@pytest.mark.parametrize(
    ("lage", "erwartet"),
    [
        ("passwort", "lon_passwort"),
        ("TXOFF", "lon_sender_aus"),
        ("WAIT", "lon_sender_wartet"),
        ("SILENT", "lon_bus_still"),
        ("RATE", "lon_bus_andere_rate"),
        ("TAKEN", "lon_nummer_belegt"),
        ("FAULT", "lon_sender_stoerung"),
        ("leer", "lon_keine_geraete"),
        ("fassung", "lon_fassung_fremd"),
    ],
)
async def test_das_formular_nennt_den_grund_der_bridge(hass, bridge, lage, erwartet):
    if lage.isupper():
        bridge.sender_an, bridge.sperrgrund = False, lage
    elif lage == "leer":
        bridge.bus.knoten = list
    elif lage == "fassung":
        bridge.begruessung = "HNLON 9 0.1.0 {zufall}"
    schritt = await _absenden(hass, bridge.port, "falsch" if lage == "passwort" else PASSWORT)
    assert schritt["errors"] == {"base": erwartet}
    # Den Benutzernamen kennt nur die Steuerung.
    assert "username" not in schritt["data_schema"].schema


async def test_ohne_bridge_bleibt_die_meldung_der_steuerung(hass, bridge):
    port = bridge.port
    await bridge.beenden()
    schritt = await _absenden(hass, port)
    assert schritt["errors"] == {"base": "cannot_connect"}


async def test_dieselbe_anlage_kommt_kein_zweites_mal(hass, eintrag, bridge):
    ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    schritt = await hass.config_entries.flow.async_configure(
        ablauf["flow_id"],
        {"host": "localhost", "password": PASSWORT, "anschluss": {"port": bridge.port}},
    )
    assert schritt["errors"] == {"base": "steuerung_bekannt"}


async def test_ein_stummes_geraet_aendert_die_erkennung_nicht(hass, eintrag, bridge):
    """Auch ein nicht geladener Eintrag kennt alle Geräte seiner Anlage."""
    await hass.config_entries.async_unload(eintrag.entry_id)
    alle = bridge.bus.knoten()
    bridge.bus.knoten = lambda: alle[1:]
    ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    schritt = await hass.config_entries.flow.async_configure(
        ablauf["flow_id"],
        {"host": "localhost", "password": PASSWORT, "anschluss": {"port": bridge.port}},
    )
    assert schritt["errors"] == {"base": "steuerung_bekannt"}


async def test_die_pruefung_haelt_den_laufenden_abruf_an(hass, eintrag, bridge):
    import asyncio

    from custom_components.heatnexus.steuerungen import bus_freigeben

    client = _client(eintrag)
    async with bus_freigeben(hass):
        abruf = asyncio.create_task(client._fetch_oid("/1/60/0/0/9/0"))
        await asyncio.sleep(0.05)
        assert not abruf.done()
        assert client.bridge._schreiber is None
    assert (await abruf)[1] is not None


async def test_ein_neues_passwort_geht_an_die_bridge(hass, eintrag, bridge):
    bridge.passwort = "neu"
    ablauf = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "reauth", "entry_id": eintrag.entry_id, "unique_id": KENNUNG},
        data=dict(eintrag.data),
    )
    falsch = await hass.config_entries.flow.async_configure(
        ablauf["flow_id"], {"host": "127.0.0.1", "password": "falsch"}
    )
    assert falsch["errors"] == {"base": "lon_passwort"}
    ergebnis = await hass.config_entries.flow.async_configure(
        ablauf["flow_id"], {"host": "127.0.0.1", "password": "neu"}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ergebnis["reason"] == "reauth_successful"
    system = eintrag.data[CONF_SYSTEMS][0]
    assert (system["password"], system[CONF_VERBINDUNG]) == ("neu", VERBINDUNG_LON)
    assert system[CONF_KNOTEN]


async def test_jedes_schreiben_wird_abgelehnt(eintrag, bridge):
    client = _client(eintrag)
    bridge.zeilen.clear()
    with pytest.raises(WindhagerWriteError) as abgelehnt:
        await client.update("/1/15/0/3/58/0", "1.0")
    assert abgelehnt.value.translation_key == "lon_nur_lesen"
    # Gelesen wird mit 0B02 und 0E..20 bis 0E..22, alles andere wäre kein Lesen.
    rahmen = [bytes.fromhex(z.split()[3]) for z in bridge.zeilen if z.startswith("Q")]
    assert all(
        r[:2] == b"\x0b\x02" or ((r[0], r[3] >> 2) == (0x0E, 8) and r[3] < 0x23) for r in rahmen
    )


async def test_die_automatik_laesst_sich_nicht_einrichten(hass, eintrag):
    from custom_components.heatnexus.automatik.verwaltung import verwaltung_holen

    verwaltung = verwaltung_holen(hass)
    _, kreis = verwaltung.heizkreise(eintrag)[0]
    hass.states.async_set("sensor.raum", "21.0")
    roh = {
        "heizkreis": kreis["device_id"],
        "raeume": ["sensor.raum"],
        "wetter": "weather.ort",
    }
    with pytest.raises(ValueError, match="LON-Bridge"):
        await verwaltung.einrichten(eintrag, roh)


async def test_die_geraeteseite_verweist_auf_die_seite_der_bridge(eintrag):
    """Die Seite liegt auf Port 80, nicht auf dem Port der Werte."""
    from custom_components.heatnexus.entity import steuerung_info

    info = steuerung_info(eintrag.runtime_data["coordinators"]["127.0.0.1"])
    assert info["configuration_url"] == "http://127.0.0.1"
    assert (info["manufacturer"], info["model"]) == ("HeatNexus", "LON-Bridge")


async def test_zeitprogramme_folgen_gleich_nach_den_ersten_werten(hass, eintrag):
    """Sonst stünde im Panel bis zum nächsten Abruf, es gäbe keine."""
    await hass.async_block_till_done(wait_background_tasks=True)
    assert eintrag.runtime_data["coordinators"]["127.0.0.1"].data["objects"]


@pytest.mark.parametrize(
    ("host", "port", "anzeige"),
    [
        ("192.0.2.5", 7654, "192.0.2.5"),
        ("192.0.2.5:7654", 80, "192.0.2.5"),
        ("192.0.2.5", 7701, "192.0.2.5:7701"),
        ("2001:db8::5", 7654, "[2001:db8::5]"),
        ("192.0.2.5", 80, "192.0.2.5"),
    ],
)
def test_die_anzeige_nennt_eine_adresse_fuer_den_browser(host, port, anzeige):
    from custom_components.heatnexus.client.transport import anzeigeadresse

    assert anzeigeadresse(host, port) == anzeige


async def test_neu_einlesen_nimmt_ein_neues_geraet_auf_und_behaelt_ein_stummes(
    hass, eintrag, bridge
):
    alle = bridge.bus.knoten()
    neu = "77 02a4c6e8004d 9001001c040a0507"
    # Das erste Gerät schweigt, ein neues ist dazugekommen.
    bridge.bus.knoten = lambda: [*alle[1:], neu]
    laden = hass.config_entries.async_setup
    with patch.object(hass.config_entries, "async_setup", wraps=laden) as geladen:
        await hass.services.async_call(DOMAIN, "rediscover", blocking=True, return_response=True)
        await hass.async_block_till_done(wait_background_tasks=True)
    knoten = {k["nodeId"] for k in eintrag.data[CONF_SYSTEMS][0][CONF_KNOTEN]}
    assert knoten == {77, *(int(z.split()[0]) for z in alle)}
    assert eintrag.unique_id == KENNUNG
    assert geladen.call_count <= 1


# --- Im Heimnetz gefunden ---------------------------------------------------------------------


async def _melden(hass, port: int, name: str = "heatnexus-lon-a1b2", host: str = "127.0.0.1"):
    """Die Bridge meldet sich per mDNS, wie Home Assistant es an die Einrichtung weitergibt."""
    from ipaddress import ip_address

    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

    fund = ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        port=port,
        hostname=f"{name}.local.",
        type="_heatnexus-lon._tcp.local.",
        name=f"{name}._heatnexus-lon._tcp.local.",
        properties={},
    )
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "zeroconf"}, data=fund
    )


async def _koppeln(hass, fund: dict, passwort: str = PASSWORT) -> dict:
    return await hass.config_entries.flow.async_configure(fund["flow_id"], {"password": passwort})


def _offene_funde(hass) -> list[str]:
    return [
        f["context"]["title_placeholders"]["name"]
        for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    ]


async def test_eine_gefundene_bridge_fragt_nur_nach_dem_passwort(hass, bridge):
    fund = await _melden(hass, bridge.port)
    assert fund["step_id"] == "bridge"
    assert [str(f) for f in fund["data_schema"].schema] == ["password"]
    assert _offene_funde(hass) == ["LON-Bridge a1b2"]

    schritt = await _koppeln(hass, fund)
    assert schritt["step_id"] == "fertig", schritt.get("errors")
    fertig = await hass.config_entries.flow.async_configure(schritt["flow_id"], {"label": "Haus"})
    await hass.async_block_till_done(wait_background_tasks=True)
    eintrag = fertig["result"]
    assert eintrag.unique_id == KENNUNG
    assert eintrag.data[CONF_SYSTEMS][0]["port"] == bridge.port

    assert (await _melden(hass, bridge.port))["reason"] == "already_configured"
    await hass.config_entries.async_unload(eintrag.entry_id)


@pytest.mark.parametrize(
    ("name", "bekannt"),
    [
        ("heatnexus-lon-a1b2", True),
        ("heatnexus-lon-a1b2.local", True),
        ("heatnexus-lon-a1b2.fritz.box", True),
        ("heatnexus-lon-c3d4.fritz.box", False),
    ],
)
async def test_eine_bridge_unter_ihrem_namen_wird_nicht_noch_einmal_angeboten(
    hass, bridge, name, bekannt
):
    """Der Router hängt dem Namen seine eigene Endung an."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    system = {"host": name, "port": bridge.port, "verbindung": "lon_bridge"}
    MockConfigEntry(domain=DOMAIN, data={CONF_SYSTEMS: [system]}).add_to_hass(hass)
    fund = await _melden(hass, bridge.port)
    assert (fund.get("reason") == "already_configured") == bekannt


@pytest.mark.parametrize(
    ("lage", "erwartet"),
    [("passwort", "lon_passwort"), ("TXOFF", "lon_sender_aus"), ("weg", "lon_keine_antwort")],
)
async def test_das_koppeln_nennt_den_grund_und_geht_danach_weiter(hass, bridge, lage, erwartet):
    fund = await _melden(hass, bridge.port)
    if lage == "TXOFF":
        bridge.sender_an = False
    elif lage == "weg":
        await bridge.beenden()
    schritt = await _koppeln(hass, fund, "falsch" if lage == "passwort" else PASSWORT)
    assert (schritt["step_id"], schritt["errors"]) == ("bridge", {"base": erwartet})
    if lage == "weg":
        await bridge.starten(port=bridge.port)
    bridge.sender_an = True
    assert (await _koppeln(hass, fund))["step_id"] == "fertig"


async def test_zwei_bridges_stehen_einzeln_bereit(hass, bridge):
    """Auch hinter derselben Adresse bleibt die zweite Bridge offen, wenn die erste gekoppelt ist."""
    zweite = Nachbildung(Bus(pruefanlage("logwin-puffer")), PASSWORT)
    port = await zweite.starten()
    fund = await _melden(hass, bridge.port)
    await _melden(hass, port, "heatnexus-lon-c3d4")
    assert sorted(_offene_funde(hass)) == ["LON-Bridge a1b2", "LON-Bridge c3d4"]

    schritt = await _koppeln(hass, fund)
    fertig = await hass.config_entries.flow.async_configure(schritt["flow_id"], {"label": "Haus"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _offene_funde(hass) == ["LON-Bridge c3d4"]
    await hass.config_entries.async_unload(fertig["result"].entry_id)
    await zweite.beenden()


async def test_eine_gekoppelte_bridge_zieht_an_ihre_neue_adresse_um(hass, eintrag, bridge):
    alt = bridge.port
    await bridge.beenden()
    bridge.port = await bridge.starten()
    assert bridge.port != alt
    ergebnis = await _koppeln(hass, await _melden(hass, bridge.port))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ergebnis["reason"] == "adresse_nachgefuehrt"
    system = eintrag.data[CONF_SYSTEMS][0]
    assert (system["port"], system[CONF_VERBINDUNG]) == (bridge.port, VERBINDUNG_LON)


async def test_ein_ersatzgeraet_uebernimmt_den_eintrag(hass, eintrag, bridge):
    """Anderer Name, anderes Passwort, dieselbe Anlage: kein neuer Eintrag, alle Entitäten bleiben."""
    # IDs stehen erst kurz nach dem Einlesen fest; das Neuladen nimmt die Wartezeit vorweg.
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    vorher = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
    }
    await bridge.beenden()
    ersatz = Nachbildung(bridge.bus, "anderes-wort")
    port = await ersatz.starten()
    fund = await _melden(hass, port, "heatnexus-lon-c3d4")
    ergebnis = await _koppeln(hass, fund, "anderes-wort")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ergebnis["reason"] == "adresse_nachgefuehrt"
    assert hass.config_entries.async_entries(DOMAIN) == [eintrag]
    system = eintrag.data[CONF_SYSTEMS][0]
    assert (system["port"], system["password"]) == (port, "anderes-wort")
    assert eintrag.runtime_data["coordinators"]["127.0.0.1"].last_update_success
    nachher = er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
    assert {e.unique_id: e.entity_id for e in nachher} == vorher
    await ersatz.beenden()


async def test_die_diagnose_gelingt_auch_ohne_bridge(hass, eintrag, bridge):
    from custom_components.heatnexus.diagnostics import async_get_config_entry_diagnostics

    await bridge.beenden()
    export = await async_get_config_entry_diagnostics(hass, eintrag)
    assert export["anlagen"]["anlage_1"]["lon_bridge"]["bridge"] == {"fehler": "CannotConnect"}


async def test_das_formular_nennt_die_anleitung_zur_bridge(hass, bridge):
    from custom_components.heatnexus.const import ANLEITUNG_LON_BRIDGE

    ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert ablauf["description_placeholders"]["lon_bridge"] == ANLEITUNG_LON_BRIDGE
    fehler = await _absenden(hass, bridge.port, "falsch")
    assert fehler["description_placeholders"]["lon_bridge"] == ANLEITUNG_LON_BRIDGE


async def test_eine_zweite_bridge_am_selben_bus_ersetzt_die_erste_nicht(hass, eintrag, bridge):
    zweite = Nachbildung(bridge.bus, PASSWORT)
    fund = await _melden(hass, await zweite.starten(), "heatnexus-lon-c3d4")
    schritt = await _koppeln(hass, fund)
    assert schritt["errors"] == {"base": "steuerung_bekannt"}
    assert eintrag.data[CONF_SYSTEMS][0]["port"] == bridge.port
    await zweite.beenden()


# --- Diagnose und Firmware --------------------------------------------------------------------------


async def test_die_diagnose_nennt_bridge_und_geraete_ohne_kennungen(hass, eintrag, bridge):
    """Der Export landet in Fehlerberichten; Adresse, Passwort, Seriennummern und Namen fehlen."""
    from custom_components.heatnexus.diagnostics import async_get_config_entry_diagnostics

    export = await async_get_config_entry_diagnostics(hass, eintrag)
    lon = export["anlagen"]["anlage_1"]["lon_bridge"]
    assert lon["firmware"] == "0.1.0"
    assert lon["bridge"] == {"sender": "on", "frames": 12, "crc": 1, "sent": 9, "timeouts": 2}
    assert {(g["nummer"], g["klasse"]) for g in lon["geraete"]} >= {(60, "1403"), (15, "1c01")}
    text = json.dumps(export, default=str, ensure_ascii=False).lower()
    knoten = [z.split() for z in bridge.bus.knoten()]
    for verboten in ("127.0.0.1", PASSWORT, *(k[1].lower() for k in knoten)):
        assert verboten not in text
    assert "kreis" not in json.dumps(lon).lower()


@pytest.mark.parametrize(("neueste", "zustand"), [("0.2.0", "on"), ("0.1.0", "off")])
async def test_eine_neuere_firmware_erscheint_als_update(
    hass, bridge, monkeypatch, neueste, zustand
):
    from custom_components.heatnexus import update, verwaiste

    monkeypatch.setattr(update, "FIRMWARE_LON_BRIDGE", neueste)
    neu = await _einrichten(hass, bridge.port)
    coordinators = neu.runtime_data["coordinators"]
    kennung = update.kennung(coordinators["127.0.0.1"])
    entity_id = er.async_get(hass).async_get_entity_id("update", DOMAIN, kennung)
    anzeige = hass.states.get(entity_id)
    assert anzeige.state == zustand
    assert anzeige.attributes["installed_version"] == "0.1.0"
    assert anzeige.attributes["supported_features"] == 0
    assert kennung in verwaiste.bekannte_kennungen(neu, coordinators)
    await hass.config_entries.async_unload(neu.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_ohne_veroeffentlichte_firmware_gibt_es_keine_update_entitaet(hass, eintrag):
    from custom_components.heatnexus.entity import steuerung_info

    assert hass.states.async_entity_ids("update") == []
    info = steuerung_info(eintrag.runtime_data["coordinators"]["127.0.0.1"])
    assert (info["model"], info["sw_version"]) == ("LON-Bridge", "0.1.0")


async def test_das_panel_bietet_ueber_die_bridge_nichts_zum_verstellen_an(hass, eintrag):
    from custom_components.heatnexus.panel import panel_daten

    (anlage,) = panel_daten(hass)["anlagen"]
    assert anlage["nur_lesend"] is True and anlage["bridge_seite"] == "http://127.0.0.1"
    assert anlage["schnellzugriff"] == anlage["schnellzugriff_ruhend"] == []
    assert anlage["steuerung"]["lagerraum"] is None and anlage["steuerung"]["heizkreise"]
    assert {k["schluessel"] for k in anlage["steuerung"]["kessel"]} <= {"fuel_selected"}
    assert anlage["zeitprogramme"] and all(p["nur_lesend"] for p in anlage["zeitprogramme"])
    assert anlage["wartung"]["tasten"] == []
    assert '"nachtrag"' not in json.dumps(anlage["wartung"], default=str)


async def test_die_ebenen_bieten_ueber_die_bridge_nichts_zum_aendern_an(eintrag):
    from custom_components.heatnexus.client.ebene_auf_zeit import Sitzung

    sitzung = Sitzung(_client(eintrag), "/1/15/0", 14)
    await sitzung.oeffnen()
    await sitzung.lesen("operate")
    werte = [w for b in sitzung.bereiche("operate") for w in b["werte"] if w["gelesen"]]
    assert werte and {w["nur_lesen"] for w in werte} == {"bridge"}


async def test_das_dashboard_zeigt_ueber_die_bridge_keine_bedienfelder(hass, eintrag):
    from custom_components.heatnexus.dashboard.anlagen import anlagen_lesen
    from custom_components.heatnexus.dashboard.kacheln import teilkarten
    from custom_components.heatnexus.dashboard.karten import kachel

    teile = [t for a in anlagen_lesen(hass) for t in a["teile"]]
    karten = [kachel(e) for t in teile for e in t["entitaeten"]]
    karten += [k for t in teile for k in teilkarten(t)]
    assert {"climate", "number", "select"} <= {
        k["entity"].split(".")[0] for k in karten if "entity" in k
    }
    assert not [k for k in karten if k["type"] == "thermostat" or "features" in k]


def test_der_hinweis_findet_das_geraet_auch_ueber_ipv6(hass):
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.coordinator import _geraetelink

    neu = MockConfigEntry(domain=DOMAIN, data={})
    neu.add_to_hass(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=neu.entry_id,
        identifiers={(DOMAIN, "bridge")},
        configuration_url="http://[2001:db8::5]",
    )
    assert _geraetelink(hass, neu, "2001:db8::5") == f"/config/devices/device/{geraet.id}"


async def test_nach_dem_ausfall_gilt_die_verbindung_nicht_als_gestoert(hass, eintrag, bridge):
    """Sonst stünde eine Viertelstunde lang „Gestört“ neben frischen Werten."""
    from custom_components.heatnexus import verbindung

    coordinator = eintrag.runtime_data["coordinators"]["127.0.0.1"]
    await coordinator.async_refresh()
    bridge.stoerung = lambda *_: "TIMEOUT"
    for _ in range(3):
        await coordinator.async_refresh()
    assert not coordinator.last_update_success
    coordinator.verbindung.stand = verbindung.Stand(verbindung.GESTOERT)
    bridge.stoerung = None
    coordinator.client.bridge._stumm.clear()
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.verbindung.stand.zustand != verbindung.GESTOERT
    assert coordinator.verbindung.fenster.fehler == 0


async def test_ein_neustart_der_bridge_ist_kein_ausfall(hass, eintrag, bridge, monkeypatch):
    """Erst ist sie weg, dann hört sie eine Minute nur mit."""
    from custom_components.heatnexus.exceptions import CannotConnect, mit_text

    coordinator = eintrag.runtime_data["coordinators"]["127.0.0.1"]
    await coordinator.async_refresh()

    async def weg():
        raise mit_text(CannotConnect, "lon_keine_antwort", anlage="x")

    with monkeypatch.context() as ohne_netz:
        ohne_netz.setattr(coordinator.client.bridge, "bereitstellen", weg)
        for _ in range(2):
            await coordinator.async_refresh()
    bridge.stoerung = lambda *_: "WAIT"
    for _ in range(2):
        await coordinator.async_refresh()
        assert coordinator.last_update_success
    bridge.stoerung = None
    await coordinator.async_refresh()
    assert coordinator.ausfallgrund is None


async def test_eine_bridge_die_immer_neu_startet_ist_ein_ausfall(hass, eintrag):
    """Verziehen wird ein Neustart je Fehlserie, gleich welcher Grund davor stand."""
    coordinator = eintrag.runtime_data["coordinators"]["127.0.0.1"]
    await coordinator.async_refresh()
    from custom_components.heatnexus.exceptions import CannotConnect, mit_text

    def naechster(grund):
        coordinator._fehlschlaege += 1
        coordinator._ausfallgrund_merken(mit_text(CannotConnect, grund, anlage="x"))
        return coordinator._ist_ausfall()

    assert not any(naechster(g) for g in ("lon_bus_still", "lon_bus_still", "lon_sender_wartet"))
    assert [naechster(g) for g in ("lon_keine_antwort", "lon_sender_wartet")] == [False, True]


async def test_mithoeren_beendet_keinen_ausfall(hass, eintrag):
    """Auch nicht den, für den die Bridge keinen Grund nannte."""
    from custom_components.heatnexus.exceptions import CannotConnect, mit_text

    coordinator = eintrag.runtime_data["coordinators"]["127.0.0.1"]
    coordinator._fehlschlaege, coordinator.last_update_success = 4, False
    coordinator._ausfallgrund_merken(mit_text(CannotConnect, "lon_sender_wartet", anlage="x"))
    assert coordinator._ist_ausfall()


@pytest.mark.parametrize("danach", ["WAIT", "TIMEOUT"])
async def test_ein_ausfall_gilt_bis_zum_ersten_gelungenen_abruf(hass, eintrag, bridge, danach):
    """Nach dem Einschalten hört die Bridge erst mit; die alten Werte kämen sonst kurz zurück."""
    coordinator = eintrag.runtime_data["coordinators"]["127.0.0.1"]
    await coordinator.async_refresh()
    for grund in ("TXOFF", danach):
        bridge.stoerung = lambda *_, g=grund: g
        await coordinator.async_refresh()
        assert not coordinator.last_update_success
    bridge.stoerung = None
    coordinator.client.bridge._stumm.clear()
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.verbindung.fenster.fehler == 0


async def test_die_einstellungen_bieten_keine_wahl_zum_bus(hass, eintrag):
    """Über die Bridge kommt jeder Wert vom Bus; „Derzeit aus.“ wäre falsch."""
    from custom_components.heatnexus.einstellungen_befehle import _steuerung
    from custom_components.heatnexus.einstellungen_felder import steuerungsfelder, texte_laden

    texte = await texte_laden(hass, "de")
    felder = steuerungsfelder(hass, eintrag, "127.0.0.1", texte)
    assert "levels" in felder and not {"lon", "lon_grundumfang"} & set(felder)
    assert _steuerung(hass, eintrag, eintrag.data["systems"][0], texte)["felder"]


async def test_ohne_schreibweg_keine_auswertung_zur_automatik(hass, eintrag):
    from dataclasses import replace

    from custom_components.heatnexus.befund.laufzeit import befund_holen, geraete_der_anlage

    coordinator = eintrag.runtime_data["coordinators"]["127.0.0.1"]
    arten = {art for *_, liste in geraete_der_anlage(coordinator) for art in liste}
    nur_automatik = {"starts", "raeume", "naechte", "waermespeicher"}
    sammler = befund_holen(hass).sammler

    def karten(**dazu):
        staende = (s.stand(replace(s.kontext(), **dazu)) for s in sammler.values())
        return {b["art"] for s in staende for a in s["abschnitte"] for b in a["befunde"]}

    assert "heizgrenze" in karten() and not nur_automatik & karten()
    # Heizt der Kessel eine Anlage mit Automatik mit, bleibt deren Wirkung sichtbar.
    assert nur_automatik & karten(messung=True) == {"starts"}
    assert nur_automatik & karten(versorgte_wirkung={"2027-01-01": {}}) == {"starts"}
    assert {"laufzeit", "energie", "heizgrenze"} <= arten and not nur_automatik & arten
    coordinator.client.nur_lesend = False
    assert nur_automatik <= {art for *_, liste in geraete_der_anlage(coordinator) for art in liste}


@pytest.mark.parametrize(
    ("grund", "schluessel", "versuche"),
    [
        ("TXOFF", "lon_sender_aus", 1),
        ("TIMEOUT", "lon_keine_geraete", 3),
        ("SILENT", "lon_bus_still", 3),
        ("WAIT", "lon_sender_wartet", 3),
    ],
)
async def test_der_hinweis_zum_ausfall_nennt_die_ursache(
    hass, eintrag, bridge, grund, schluessel, versuche
):
    """Ohne Adresse, denn Hinweise stehen in jedem Diagnose-Export; der Takt bleibt, wie gewählt."""
    from homeassistant.helpers import issue_registry as ir

    coordinator = eintrag.runtime_data["coordinators"]["127.0.0.1"]
    # Was das Einlesen gemerkt hat, ist danach verbraucht.
    await coordinator.async_refresh()
    bridge.stoerung = lambda *_: grund
    takt = coordinator.update_interval
    for versuch in range(versuche):
        assert coordinator.last_update_success, versuch
        # Schweigt der Bus oder hört die Bridge erst mit, folgt die Frage schneller.
        pause = {"SILENT": 15, "WAIT": 35}.get(grund) if versuch else None
        assert coordinator.update_interval == (timedelta(seconds=pause) if pause else takt)
        await coordinator.async_refresh()
    assert coordinator.update_interval == takt
    assert not coordinator.last_update_success
    (hinweis,) = [i for i in ir.async_get(hass).issues.values() if "nicht_erreichbar" in i.issue_id]
    assert hinweis.translation_key == schluessel
    assert hinweis.translation_placeholders["geraet"].startswith("/config/devices/device/")
    assert coordinator.ausfallgrund == schluessel
    assert coordinator.update_interval.total_seconds() == coordinator.takt

    # Ein neuer Grund kommt auch mitten im Ausfall an.
    bridge.stoerung = lambda *_: "RATE"
    coordinator.client.bridge._stumm.clear()
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    (zustand,) = [s for s in hass.states.async_all("sensor") if s.attributes.get("grund")]
    assert zustand.attributes["grund"] == "lon_bus_andere_rate"

    bridge.stoerung = None
    coordinator.client.bridge._stumm.clear()
    await coordinator.async_refresh()
    assert coordinator.last_update_success and coordinator.ausfallgrund is None
    assert not [i for i in ir.async_get(hass).issues.values() if "nicht_erreichbar" in i.issue_id]


async def test_mit_schalter_schreibt_die_entitaet_den_korrekturwert(
    hass, eintrag, bridge, monkeypatch
):
    """Der Nutzer schreibt über die Entität; ein abweichender Wert kommt in die Reparaturen."""
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.client import lon_schreiben
    from custom_components.heatnexus.client.ebene_auf_zeit import Sitzung
    from custom_components.heatnexus.einstellungen_felder import steuerungsfelder, texte_laden
    from custom_components.heatnexus.panel import panel_daten
    from custom_components.heatnexus.repairs import adresshinweise_entfernen

    monkeypatch.setattr(lon_schreiben, "LESE_PAUSE_S", 0)
    oid = "/1/15/0/3/58/0"
    assert panel_daten(hass)["anlagen"][0]["korrektur_stellbar"] is False
    assert _client(eintrag).schreiben_erlaubt is False
    optionen = dict(eintrag.options)
    optionen["127.0.0.1"] = {**optionen.get("127.0.0.1", {}), "lon_schreiben": True}
    hass.config_entries.async_update_entry(eintrag, options=optionen)
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _client(eintrag).schreiben_erlaubt is True
    assert "lon_schreiben" in steuerungsfelder(
        hass, eintrag, "127.0.0.1", await texte_laden(hass, "de")
    )

    (entitaet,) = [
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
        if e.domain == "number" and e.unique_id == "02a4c6e8000f-0-3-58-0"
    ]
    (anlage,) = panel_daten(hass)["anlagen"]
    assert anlage["nur_lesend"] is True and anlage["korrektur_stellbar"] is True
    assert entitaet in [k.get("dauerhaft") for k in anlage["steuerung"]["heizkreise"]]
    sitzung = Sitzung(_client(eintrag), "/1/15/0", 14)
    await sitzung.oeffnen()
    await sitzung.lesen("operate")
    werte = [w for b in sitzung.bereiche("operate") for w in b["werte"] if w["gelesen"]]
    assert [w["oid"] for w in werte if w["nur_lesen"] != "bridge"] == [oid]

    async def stellen(wert: float) -> None:
        await hass.services.async_call(
            "number", "set_value", {"entity_id": entitaet, "value": wert}, blocking=True
        )

    await stellen(-0.5)
    assert bridge.bus.saetze[oid]["value"] == "-0.5"
    bridge.bus.uebernimmt = False
    with pytest.raises(HomeAssistantError) as fehler:
        await stellen(1.5)
    assert fehler.value.translation_key == "lon_zurueckgelesen"
    antwort = await sitzung.schreiben(oid, 1.5)
    assert (antwort["geschrieben"], antwort["bestaetigt"]) == (True, False)
    (hinweis,) = [
        i for i in ir.async_get(hass).issues.values() if "lon_zurueckgelesen" in i.issue_id
    ]
    assert hinweis.translation_placeholders == {
        "anlage": "Haus",
        "alt": "-0.5",
        "soll": "1.5",
        "ist": "-0.5",
    }
    bridge.bus.uebernimmt = True
    await stellen(1.0)
    assert not [i for i in ir.async_get(hass).issues.values() if "lon_zurueckgelesen" in i.issue_id]
    bridge.bus.uebernimmt = False
    with pytest.raises(HomeAssistantError):
        await stellen(2.0)
    adresshinweise_entfernen(hass, eintrag.entry_id, "127.0.0.1")
    assert not [i for i in ir.async_get(hass).issues.values() if "lon_zurueckgelesen" in i.issue_id]
