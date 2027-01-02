"""Die Befehle der Seite „Einstellungen“: Felder aus dem Dialog, Prüfung, Folge und Speichern."""

from __future__ import annotations

import asyncio
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from .anlagenkatalog import erkennen
from .conftest import requires_ha

pytestmark = requires_ha()

PLUS = "biowin-1415-puffer"
TOUCH = "biowin-1415-touch2"
HOST, ZWEITER = "192.0.2.10", "192.0.2.11"
GEHEIM = "streng-geheim"
JE_ANLAGE = {
    "levels": ["info", "operate", "service", "oem"],
    "enable_advanced": True,
    "writable_advanced": True,
    "funktionen_aus": ["brennstoff"],
    "aufgenommen": ["SN1-0-1-2-0"],
    "zusatzwerte": [],
}


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


async def _eintrag(hass, *namen: str, geladen: bool = True, **anders):
    """Ein Eintrag mit je einer Steuerung aus dem Katalog; die Entitäten stehen im Register."""
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.einstellungen_befehle import async_register_einstellungen

    hosts = (HOST, ZWEITER)[: len(namen)]
    eintrag = MockConfigEntry(
        version=2,
        minor_version=2,
        domain=DOMAIN,
        title="Heizung",
        data={
            "systems": [
                {"host": h, "label": f"Haus {i}", "password": GEHEIM, "username": "Service"}
                for i, h in enumerate(hosts, 1)
            ]
        },
        options={h: {**deepcopy(JE_ANLAGE), **anders} for h in hosts},
    )
    eintrag.add_to_hass(hass)
    async_register_einstellungen(hass)
    if not geladen:
        return eintrag
    koordinatoren = {}
    for host, name in zip(hosts, namen, strict=True):
        client, _, daten = await erkennen(name, "alles")
        if name == TOUCH:
            client.geraeteinfo = {
                "device": "mb6620-TEM/MB6621",
                "version": "v3.2.0",
                "serialnumber": "00100400000000001",
            }
        if name == PLUS:
            client.geraeteinfo = {
                "device": "dhcom1bimx6ull/IWP05",
                "version": "V 2.42",
                "serialnumber": "01198200000000001",
            }
        koordinatoren[host] = SimpleNamespace(
            client=client, data=daten, takt=60, host=host, protokoll=None, last_update_success=True
        )
        for d in client.devices:
            er.async_get(hass).async_get_or_create(
                "number" if d["type"] == "number" else "sensor",
                DOMAIN,
                d["id"],
                config_entry=eintrag,
            )
    eintrag.mock_state(hass, ConfigEntryState.LOADED)
    eintrag.runtime_data = {"coordinators": koordinatoren, "einlesen_offen": set()}
    return eintrag


async def _rufen(hass, hass_ws_client, befehl: str = "", token: str | None = None, **daten):
    ws = await hass_ws_client(hass, *([token] if token else []))
    await ws.send_json({"id": 5, "type": f"heatnexus/einstellungen{befehl}", **daten})
    return await ws.receive_json()


async def _lesen(hass, hass_ws_client) -> dict:
    antwort = await _rufen(hass, hass_ws_client)
    assert antwort["success"], antwort
    return antwort["result"]["eintraege"][0]


async def _speichern(hass, hass_ws_client, eintrag, **daten) -> dict:
    return await _rufen(hass, hass_ws_client, "/speichern", entry_id=eintrag.entry_id, **daten)


def _je_kennung(felder: list[dict]) -> dict[str, dict]:
    return {f["kennung"]: f for f in felder}


async def _dialog(hass, eintrag, schritt: str, eingabe: dict | None = None):
    """Den Schritt im Options-Dialog öffnen; mit Eingabe über seine Vorgaben hinweg speichern."""
    ablauf = hass.config_entries.options
    menue = await ablauf.async_init(eintrag.entry_id)
    formular = await ablauf.async_configure(menue["flow_id"], {"next_step_id": schritt})
    if eingabe is None:
        ablauf.async_abort(menue["flow_id"])
        return formular["data_schema"].schema
    return await ablauf.async_configure(menue["flow_id"], eingabe)


@pytest.mark.parametrize("name", [PLUS, TOUCH])
async def test_jede_option_des_dialogs_hat_ein_feld(hass, hass_ws_client, name):
    """Bricht, sobald der Dialog eine Option bekommt, die das Panel nicht zeigt."""
    from custom_components.heatnexus.einstellungen_felder import OHNE_FELD, kennung_von

    eintrag = await _eintrag(hass, name)
    # Der Dialog lädt die Abhängigkeiten; danach nimmt der laufende Webserver keine Pfade mehr an.
    schemata = {s: await _dialog(hass, eintrag, s) for s in ("allgemein", "anlage_0")}
    gelesen = await _lesen(hass, hass_ws_client)
    for schritt, felder in (
        ("allgemein", gelesen["alle"]),
        ("anlage_0", gelesen["steuerungen"][0]["felder"]),
    ):
        verlangt = {kennung_von(str(marke)) for marke in schemata[schritt]} - OHNE_FELD
        assert verlangt and verlangt <= set(_je_kennung(felder)), schritt


@pytest.mark.parametrize("name", [PLUS, TOUCH])
async def test_kennungen_sind_eindeutig_und_jedes_feld_ist_beschriftet(hass, hass_ws_client, name):
    await _eintrag(hass, name)
    gelesen = await _lesen(hass, hass_ws_client)
    felder = [*gelesen["alle"], *gelesen["steuerungen"][0]["felder"]]
    kennungen = [f["kennung"] for f in felder]

    assert len(kennungen) == len(set(kennungen))
    assert not [f["kennung"] for f in felder if f["name"] == f["kennung"]]
    assert {f["bereich"] for f in gelesen["alle"]} == {
        "pelletpreis",
        "oberflaeche",
        "erweitert",
    }
    assert {f["bereich"] for f in gelesen["steuerungen"][0]["felder"]} == {
        "verbindung",
        "abruf",
        "werte",
        "lager",
        "erweitert",
    }


async def test_ein_ausgeschaltetes_dashboard_gilt_nicht_als_angepasst(hass, hass_ws_client):
    """Neue Einträge legen es ausgeschaltet an, ältere eingeschaltet."""
    eintrag = await _eintrag(hass, PLUS)
    vorher = (await _lesen(hass, hass_ws_client))["kurz"]["erweitert"]
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, "dashboard": False})
    await hass.async_block_till_done()

    assert (await _lesen(hass, hass_ws_client))["kurz"]["erweitert"] == vorher


async def test_die_zeile_verbindung_nennt_einen_eigenen_port(hass, hass_ws_client):
    eintrag = await _eintrag(hass, PLUS)
    system = {**eintrag.data["systems"][0], "port": 8181}
    hass.config_entries.async_update_entry(eintrag, data={**eintrag.data, "systems": [system]})
    steuerung = (await _lesen(hass, hass_ws_client))["steuerungen"][0]

    assert steuerung["kurz"]["verbindung"] == f"{HOST}:8181"


async def test_eine_anlage_hinter_der_lon_bridge_ist_gekennzeichnet(hass, hass_ws_client):
    from custom_components.heatnexus.const import CONF_VERBINDUNG, VERBINDUNG_LON

    eintrag = await _eintrag(hass, PLUS)
    assert (await _lesen(hass, hass_ws_client))["steuerungen"][0]["lon_bridge"] is False
    system = {**eintrag.data["systems"][0], CONF_VERBINDUNG: VERBINDUNG_LON}
    hass.config_entries.async_update_entry(eintrag, data={**eintrag.data, "systems": [system]})

    assert (await _lesen(hass, hass_ws_client))["steuerungen"][0]["lon_bridge"] is True


async def test_ueber_die_lon_bridge_fehlen_die_felder_zum_verstellen(hass, hass_ws_client):
    """Eco und Comfort bleiben, solange ein anderer Eintrag sie braucht."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_VERBINDUNG, DOMAIN, VERBINDUNG_LON

    def kennungen(angaben: dict) -> set[str]:
        return {
            feld["kennung"] for feld in (*angaben["alle"], *angaben["steuerungen"][0]["felder"])
        }

    eintrag = await _eintrag(hass, PLUS)
    verstellen = {"writable_advanced", "stoerung_zuruecksetzen", "eco_temperatur", "comfort_dauer"}
    vorher = kennungen(await _lesen(hass, hass_ws_client))
    assert verstellen <= vorher

    system = {**eintrag.data["systems"][0], CONF_VERBINDUNG: VERBINDUNG_LON}
    hass.config_entries.async_update_entry(eintrag, data={**eintrag.data, "systems": [system]})
    danach = kennungen(await _lesen(hass, hass_ws_client))
    assert not verstellen & danach
    assert {"label", "abruf", "sprache"} <= danach

    weiterer = MockConfigEntry(
        domain=DOMAIN, version=2, data={"systems": [{"host": "192.0.2.77", "password": "x"}]}
    )
    weiterer.add_to_hass(hass)
    gemischt = kennungen(await _lesen(hass, hass_ws_client))
    assert "eco_temperatur" in gemischt and "writable_advanced" not in gemischt


class _LonBridge:
    """Leitung zu einer LON-Bridge; `antwort` ist ihr Zustand oder der Fehler."""

    fassung = "0.1.0"
    offen = 0

    def __init__(self, *_) -> None:
        type(self).offen += 1

    async def zustand(self) -> dict:
        if isinstance(self.antwort, dict):
            return self.antwort
        raise self.antwort("weg")

    async def schliessen(self) -> None:
        type(self).offen -= 1


@pytest.fixture
async def lon(hass, hass_ws_client, monkeypatch):
    """Ein Eintrag mit LON-Bridge, der nicht geladen ist, und die Abfrage des Menüs."""
    from custom_components.heatnexus import einstellungen_befehle
    from custom_components.heatnexus.const import CONF_VERBINDUNG, VERBINDUNG_LON

    eintrag = await _eintrag(hass, PLUS)
    system = {**eintrag.data["systems"][0], CONF_VERBINDUNG: VERBINDUNG_LON}
    hass.config_entries.async_update_entry(eintrag, data={**eintrag.data, "systems": [system]})
    bridge = type("Bridge", (_LonBridge,), {"antwort": {"sender": "on"}})
    monkeypatch.setattr(einstellungen_befehle, "Bridge", bridge)
    monkeypatch.setattr(einstellungen_befehle, "koordinator", lambda *_: None)
    ws = await hass_ws_client(hass)

    async def fragen() -> dict:
        await ws.send_json_auto_id({"type": "heatnexus/lon_stand"})
        return (await ws.receive_json())["result"]

    return SimpleNamespace(eintrag=eintrag, bridge=bridge, fragen=fragen)


async def test_lon_stand_nennt_gefundene_bridges(hass, lon, monkeypatch):
    funde = [
        {"context": {"unique_id": "heatnexus-lon-1a2b"}},
        {"context": {"unique_id": "00:23:43:00:00:01"}},
        {"context": {}},
    ]
    monkeypatch.setattr(
        hass.config_entries.flow, "async_progress_by_handler", lambda *_, **__: funde
    )
    assert (await lon.fragen())["gefunden"] == ["heatnexus-lon-1a2b"]


async def test_lon_stand_ohne_geladene_anlage(hass, lon, monkeypatch):
    """Mit ausgeschaltetem Sender lädt die Anlage nicht; das Menü nennt den Grund dennoch."""
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.client.lonbridge import Abgewiesen
    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.exceptions import CannotConnect
    from custom_components.heatnexus.hinweise import hinweis_kennung

    da = {"erreichbar": True, "firmware": "0.1.0", "zustand": "nicht_verbunden"}
    lon.eintrag.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    for antwort, stand in (
        ({"sender": "off"}, {**da, "sender": "off"}),
        # Eine Gerätesuche hält die Leitung länger besetzt, als das Menü wartet.
        (TimeoutError, {**da, "sender": None}),
        (CannotConnect, {"erreichbar": False}),
        (
            lambda *_: CannotConnect(translation_key="lon_fassung_fremd"),
            {**da, "sender": "version"},
        ),
        (Abgewiesen, {**da, "sender": "password"}),
    ):
        lon.bridge.antwort = antwort
        assert (await lon.fragen())["bridges"] == {HOST: stand}

    lon.bridge.antwort = {"sender": "on"}
    ir.async_create_issue(
        hass,
        DOMAIN,
        hinweis_kennung("nicht_erreichbar", HOST, lon.eintrag.entry_id),
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key="lon_keine_geraete",
    )
    assert (await lon.fragen())["bridges"] == {HOST: {**da, "sender": "no_devices"}}
    # Eine liegen gebliebene Verbindung verdrängte die der Anlage.
    assert lon.bridge.offen == 0

    lon.eintrag.mock_state(hass, ConfigEntryState.SETUP_IN_PROGRESS)
    lon.bridge.antwort = CannotConnect
    beschaeftigt = {HOST: {"erreichbar": True, "zustand": "liest_ein"}}
    assert (await lon.fragen())["bridges"] == beschaeftigt
    # Auch ein offenes „Neu konfigurieren“ spricht gerade mit der Bridge, die Bitte um ein Passwort nicht.
    lon.eintrag.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    for quelle, erwartet in (
        ("reconfigure", beschaeftigt),
        ("reauth", {HOST: {"erreichbar": False}}),
    ):
        ablauf = {"context": {"source": quelle, "entry_id": lon.eintrag.entry_id}}
        monkeypatch.setattr(
            hass.config_entries.flow,
            "async_progress_by_handler",
            lambda *_, ablauf=ablauf, **__: [ablauf],
        )
        assert (await lon.fragen())["bridges"] == erwartet


async def test_lon_stand_fragt_keine_bridge_die_im_hintergrund_geladen_wird(hass, lon):
    """Der Eintrag läuft mit seinen anderen Steuerungen; der Grund steht im Hinweis."""
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.hinweise import hinweis_kennung

    async def verboten(self) -> dict:
        raise AssertionError("Das Menü hat die Bridge gefragt")

    lon.bridge.zustand = verboten
    da = {"erreichbar": True, "zustand": "nicht_verbunden"}
    assert (await lon.fragen())["bridges"] == {HOST: {"erreichbar": True, "zustand": "liest_ein"}}
    for hinweis, stand in (
        ("lon_sender_aus", {**da, "sender": "off"}),
        ("lon_bus_still", {**da, "sender": "silent"}),
        ("lon_keine_antwort", {"erreichbar": False}),
    ):
        ir.async_create_issue(
            hass,
            DOMAIN,
            hinweis_kennung("nicht_erreichbar", HOST, lon.eintrag.entry_id),
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key=hinweis,
        )
        assert (await lon.fragen())["bridges"] == {HOST: stand}
    lon.eintrag.runtime_data = {**(lon.eintrag.runtime_data or {}), "abgewiesen": {HOST}}
    assert (await lon.fragen())["bridges"] == {HOST: {**da, "sender": "password"}}


async def test_lon_stand_nur_fuer_administratoren(
    hass, lon, hass_ws_client, hass_read_only_access_token
):
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json_auto_id({"type": "heatnexus/lon_stand"})
    assert (await ws.receive_json())["error"]["code"] == "unauthorized"


async def test_lon_stand_wenn_der_eintrag_waehrend_der_frage_laedt(hass, lon):
    from homeassistant.config_entries import ConfigEntryState

    async def laedt(self) -> dict:
        lon.eintrag.mock_state(hass, ConfigEntryState.SETUP_IN_PROGRESS)
        return {"sender": "off"}

    lon.eintrag.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    lon.bridge.zustand = laedt
    assert (await lon.fragen())["bridges"] == {HOST: {"erreichbar": True, "zustand": "liest_ein"}}


async def test_zwei_menues_fragen_die_bridge_gemeinsam(hass, lon, hass_ws_client):
    from homeassistant.config_entries import ConfigEntryState

    lon.eintrag.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    weiter, gefragt = asyncio.Event(), []

    async def langsam(self) -> dict:
        gefragt.append(self)
        await weiter.wait()
        return {"sender": "off"}

    lon.bridge.zustand = langsam
    zweites = await hass_ws_client(hass)
    erstes = asyncio.create_task(lon.fragen())
    await zweites.send_json_auto_id({"type": "heatnexus/lon_stand"})
    await asyncio.sleep(0.05)
    weiter.set()
    antwort = (await zweites.receive_json())["result"]
    assert (await erstes)["bridges"] == antwort["bridges"]
    assert antwort["bridges"][HOST]["sender"] == "off"
    assert len(gefragt) == 1


async def test_lon_stand_einer_geladenen_anlage(hass, lon, monkeypatch):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import einstellungen_befehle
    from custom_components.heatnexus.const import DOMAIN

    client = SimpleNamespace(bridge=lon.bridge(), steuerung_kennung=lambda: "k")
    steuerung = SimpleNamespace(client=client, last_update_success=True)
    monkeypatch.setattr(einstellungen_befehle, "koordinator", lambda *_: steuerung)
    stand = {
        "erreichbar": True,
        "firmware": "0.1.0",
        "sender": "on",
        "zustand": "verbunden",
        "neu": None,
    }
    assert (await lon.fragen())["bridges"] == {HOST: stand}

    er.async_get(hass).async_get_or_create(
        "update", DOMAIN, "k-firmware", suggested_object_id="bridge"
    )
    for zustand, neu in (("on", "0.2.0"), ("off", None)):
        hass.states.async_set("update.bridge", zustand, {"latest_version": "0.2.0"})
        assert (await lon.fragen())["bridges"] == {HOST: {**stand, "neu": neu}}
    # Die Leitung der Anlage bleibt offen.
    assert lon.bridge.offen == 1


async def test_touch_nennt_je_profil_alter_und_tage(hass, hass_ws_client):
    await _eintrag(hass, TOUCH, laufzeit_tage=30)
    steuerung = (await _lesen(hass, hass_ws_client))["steuerungen"][0]
    abruf = _je_kennung(steuerung["felder"])["abruf"]
    je_wert = {o["wert"]: o for o in abruf["auswahl"]}

    assert len(je_wert) == 8
    # Eigene Minuten stehen in ihren Feldern, nicht in der Zeile.
    eigene = je_wert.pop("individuell")
    assert (eigene["messwerte"], eigene["einstellwerte"], eigene["tage"]) == (None, None, None)
    assert all(o["messwerte"] and o["betriebswerte"] and o["tage"] for o in je_wert.values())
    assert abruf["wert"] == "automatisch"
    assert abruf["stand"]["wirksam"] == "schongang_30"
    assert je_wert["automatisch"]["tage"] == je_wert["schongang_30"]["tage"]
    assert (steuerung["modell"], steuerung["software"]) == ("InfoWIN Touch", "3.2.0")
    felder = _je_kennung(steuerung["felder"])
    # Der Hinweis zu einem geschlossenen Port schickt nach „Verbindung“.
    assert {felder[name]["bereich"] for name in ("modbus", "modbus_port")} == {"verbindung"}
    assert steuerung["zustand"] == "verbunden"


async def test_plus_nennt_beide_profile_ohne_tage(hass, hass_ws_client):
    await _eintrag(hass, PLUS)
    steuerung = (await _lesen(hass, hass_ws_client))["steuerungen"][0]
    abruf = _je_kennung(steuerung["felder"])["abruf"]

    assert (steuerung["modell"], steuerung["software"]) == ("InfoWIN Plus", "2.42")
    assert [o["wert"] for o in abruf["auswahl"]] == [
        "automatisch",
        "standard",
        "schongang",
        "individuell",
    ]
    assert {o["tage"] for o in abruf["auswahl"]} == {None}
    assert abruf["stand"]["wirksam"] == "standard"


@pytest.mark.parametrize("name", [PLUS, TOUCH])
async def test_die_zahl_der_werte_im_alltag_stimmt_mit_der_erkennung(hass, monkeypatch, name):
    """Gezählt mit allen Fachebenen, verglichen mit einer Erkennung in der Wahl „Für den Alltag“."""
    from custom_components.heatnexus.einstellungen_felder import werte_zahlen

    from .anlagenkatalog import UMFAENGE

    monkeypatch.setitem(UMFAENGE, "alltag", {"levels": ["info", "operate", "service"]})
    alles, _, _ = await erkennen(name, "alles")
    alltag, _, _ = await erkennen(name, "alltag")

    zahlen = werte_zahlen(alles.devices, alles.levels)
    assert zahlen["alltag"] == sum(bool(d.get("enabled_default", True)) for d in alltag.devices)
    assert zahlen["fachparameter"] and zahlen["herstellerparameter"]
    # Ein einzeln aufgenommener Wert macht aus „noch nicht eingelesen“ keine Zahl.
    einzeln = {**alltag.devices[0], "id": "x", "oid": "/1/60/0/37/41/0", "level": "oem"}
    werte = [*alltag.devices, einzeln]
    assert werte_zahlen(werte, alltag.levels)["herstellerparameter"] is None


@pytest.mark.parametrize("befehl", ["", "/speichern"])
async def test_nur_administratoren(hass, hass_ws_client, hass_read_only_access_token, befehl):
    eintrag = await _eintrag(hass, PLUS)
    vorher = deepcopy(dict(eintrag.options))
    daten = {"entry_id": eintrag.entry_id, "alle": {"hilfe": False}} if befehl else {}
    antwort = await _rufen(hass, hass_ws_client, befehl, hass_read_only_access_token, **daten)

    assert antwort["error"]["code"] == "unauthorized"
    assert dict(eintrag.options) == vorher


@pytest.mark.parametrize("geladen", [True, False])
async def test_kein_passwort_in_der_antwort(hass, hass_ws_client, geladen):
    eintrag = await _eintrag(hass, TOUCH, PLUS, geladen=geladen)
    gelesen = await _rufen(hass, hass_ws_client)
    gespeichert = await _speichern(hass, hass_ws_client, eintrag, alle={"hilfe": False})

    text = json.dumps([gelesen, gespeichert])
    assert GEHEIM not in text
    # Meldungen dürfen das Wort nennen, ein Feld dieses Namens gibt es nicht.
    assert '"password"' not in text


@pytest.mark.parametrize(
    ("schritt", "dialog", "panel"),
    [
        ("anlage_0", {"kesselart": "hackgut"}, {"kesselart": "hackgut"}),
        ("anlage_0", {"lon": "an", "zeitwerte": True}, {"lon": "an", "zeitwerte": True}),
        ("anlage_0", {"label": "Keller"}, {"label": "Keller"}),
        ("anlage_0", {"abruf": "schongang"}, {"abruf": "schongang"}),
        ("anlage_0", {"modbus": "aus"}, {"modbus": "aus"}),
        ("anlage_0", {"zusatzgruppen": ["laufzeit"]}, {"zusatzwerte": "laufzeit"}),
        (
            "anlage_0",
            {"levels": ["service"], "enable_advanced": False},
            {"umfang": "alltag"},
        ),
        ("allgemein", {"hilfe": False, "eco_dauer": 90}, {"hilfe": False, "eco_dauer": 90}),
        ("allgemein", {"sprache": "nl"}, {"sprache": "nl"}),
        ("allgemein", {"vorlagen": []}, {"vorlagen": []}),
    ],
)
@pytest.mark.parametrize("name", [PLUS, TOUCH])
async def test_panel_und_dialog_speichern_dasselbe(
    hass, hass_ws_client, name, schritt, dialog, panel
):
    from custom_components.heatnexus.einstellungen_felder import kennung_von
    from custom_components.heatnexus.optionsformular import zusatzkandidaten

    eintrag = await _eintrag(hass, name)
    vorher = (deepcopy(dict(eintrag.data)), deepcopy(dict(eintrag.options)))
    schema = await _dialog(hass, eintrag, schritt)
    if panel.get("zusatzwerte") == "laufzeit":
        kandidaten = zusatzkandidaten(eintrag, HOST)
        panel = {"zusatzwerte": [k["id"] for k in kandidaten if k["gruppe"] == "laufzeit"]}
        assert panel["zusatzwerte"]
    je_feld = {kennung_von(str(marke)): str(marke) for marke in schema}
    if "modbus" in dialog and name == PLUS:
        pytest.skip("Modbus TCP gibt es nur am InfoWIN Touch")
    if dialog.get("abruf") and name == TOUCH:
        dialog = panel = {"abruf": "schongang_14"}
    fertig = await _dialog(hass, eintrag, schritt, {je_feld[k]: w for k, w in dialog.items()})
    assert fertig["type"] == "create_entry", fertig
    ueber_dialog = (dict(eintrag.data), dict(eintrag.options))
    assert ueber_dialog != vorher

    hass.config_entries.async_update_entry(eintrag, data=vorher[0], options=vorher[1])
    daten = {"alle": panel} if schritt == "allgemein" else {"steuerungen": {HOST: panel}}
    antwort = await _speichern(hass, hass_ws_client, eintrag, bestaetigt=True, **daten)

    assert antwort["success"], antwort
    assert (dict(eintrag.data), dict(eintrag.options)) == ueber_dialog


@pytest.mark.parametrize("weg", ["dialog", "panel"])
async def test_umbenannte_ids_ziehen_die_preis_entitaeten_nach(hass, hass_ws_client, weg):
    """Das Umbenennen ändert die gespeicherten Optionen; das Speichern danach stellt sie nicht zurück."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.verweise import verweise_verfolgen

    alt, neu = "sensor.haus_1_preis", "sensor.keller_preis"
    eintrag = await _eintrag(hass, PLUS, PLUS, stromtarif_quelle=alt)
    hass.config_entries.async_update_entry(
        eintrag, options={**eintrag.options, "strompreis_entitaet": alt}
    )
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, "haus1")}, name="Haus 1"
    )
    er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        "preis",
        config_entry=eintrag,
        device_id=geraet.id,
        suggested_object_id="haus_1_preis",
    )
    verweise_verfolgen(hass)

    eingabe = {"label": "Keller", "ids_anpassen": True}
    if weg == "dialog":
        assert (await _dialog(hass, eintrag, "anlage_0", eingabe))["type"] == "create_entry"
    else:
        # Die zweite Steuerung wird mitgespeichert und verweist auf eine Entität der ersten.
        beide = {HOST: eingabe, ZWEITER: {"modulpumpe": True}}
        antwort = await _speichern(
            hass, hass_ws_client, eintrag, bestaetigt=True, steuerungen=beide
        )
        assert antwort["success"], antwort
    await hass.async_block_till_done()

    assert er.async_get(hass).async_get(neu) is not None
    assert eintrag.options["strompreis_entitaet"] == neu
    assert [eintrag.options[h]["stromtarif_quelle"] for h in (HOST, ZWEITER)] == [neu, neu]


async def test_nur_pruefen_speichert_nichts(hass, hass_ws_client):
    eintrag = await _eintrag(hass, PLUS)
    vorher = (deepcopy(dict(eintrag.data)), deepcopy(dict(eintrag.options)))
    antwort = await _speichern(
        hass,
        hass_ws_client,
        eintrag,
        alle={"sprache": "nl"},
        steuerungen={HOST: {"label": "Keller", "ids_anpassen": True}},
        nur_pruefen=True,
        bestaetigt=True,
    )

    assert antwort["result"] == {"folge": "laedt_neu", "anzahl": 0, "hinweis_tage": {}}
    assert (dict(eintrag.data), dict(eintrag.options)) == vorher


@pytest.mark.parametrize("name", [PLUS, TOUCH])
async def test_entfernen_verlangt_die_bestaetigung(hass, hass_ws_client, name):
    eintrag = await _eintrag(hass, name)
    vorher = deepcopy(dict(eintrag.options))
    wahl = {"steuerungen": {HOST: {"umfang": "fachparameter"}}}
    ohne = await _speichern(hass, hass_ws_client, eintrag, **wahl)

    assert ohne["result"]["folge"] == "entfernt_entitaeten"
    assert ohne["result"]["anzahl"] > 0
    assert dict(eintrag.options) == vorher

    mit = await _speichern(hass, hass_ws_client, eintrag, bestaetigt=True, **wahl)
    assert mit["result"] == ohne["result"]
    assert eintrag.options[HOST]["levels"] == ["info", "operate", "service"]


async def test_zwei_steuerungen_und_fremde_wahlen_bleiben(hass, hass_ws_client):
    """Eine Änderung an einer Steuerung lässt die andere, Sparbestand und Aufgenommenes gleich."""
    eintrag = await _eintrag(hass, TOUCH, PLUS, stromtarif_quelle="sensor.preis")
    vorher = deepcopy(dict(eintrag.options))
    antwort = await _speichern(
        hass, hass_ws_client, eintrag, steuerungen={ZWEITER: {"modulpumpe": True}}
    )

    assert antwort["result"] == {"folge": "sofort", "anzahl": 0}
    assert eintrag.options[HOST] == vorher[HOST]
    assert eintrag.options[ZWEITER]["modulpumpe"] is True
    for schluessel in ("funktionen_aus", "aufgenommen", "stromtarif_quelle", "levels"):
        assert eintrag.options[ZWEITER][schluessel] == vorher[ZWEITER][schluessel]


@pytest.mark.parametrize(
    ("daten", "fehler", "stelle"),
    [
        ({"alle": {"gibt_es_nicht": 1}}, "feld_unbekannt", "gibt_es_nicht"),
        ({"alle": {"kesselart": "hackgut"}}, "feld_unbekannt", "kesselart"),
        ({"alle": {"hilfe": "ja"}}, "falscher_typ", "hilfe"),
        ({"alle": {"update_interval": True}}, "falscher_typ", "update_interval"),
        ({"alle": {"update_interval": 5}}, "wert_ungueltig", "update_interval"),
        ({"alle": {"update_interval": 90.5}}, "wert_ungueltig", "update_interval"),
        ({"alle": {"sprache": "fr"}}, "wert_ungueltig", "sprache"),
        ({"alle": {"heizraum": "light.keller"}}, "wert_ungueltig", "heizraum"),
        ({"alle": {"heizraum": "keller"}}, "wert_ungueltig", "heizraum"),
        ({"steuerungen": {"192.0.2.99": {}}}, "steuerung_unbekannt", "192.0.2.99"),
        ({"steuerungen": {HOST: {"username": "USER"}}}, "feld_unbekannt", "username"),
        ({"steuerungen": {HOST: {"label": " "}}}, "wert_ungueltig", "label"),
        ({"steuerungen": {HOST: {"label": None}}}, "falscher_typ", "label"),
        ({"steuerungen": {HOST: {"levels": ["chef"]}}}, "wert_ungueltig", "levels"),
        ({"steuerungen": {HOST: {"levels": [1]}}}, "falscher_typ", "levels"),
        ({"steuerungen": {HOST: {"marken": ["fremd"]}}}, "wert_ungueltig", "marken"),
        ({"steuerungen": {HOST: {"umfang": "individuell"}}}, "wert_ungueltig", "umfang"),
        (
            {"steuerungen": {HOST: {"umfang": "alltag", "levels": []}}},
            "umfang_doppelt",
            "umfang",
        ),
    ],
)
async def test_eine_falsche_eingabe_speichert_nichts(hass, hass_ws_client, daten, fehler, stelle):
    """Auch der gültige Teil derselben Eingabe bleibt liegen."""
    eintrag = await _eintrag(hass, PLUS)
    vorher = deepcopy(dict(eintrag.options))
    daten = {**daten, "alle": {"stoerung_zuruecksetzen": True, **daten.get("alle", {})}}
    antwort = await _speichern(hass, hass_ws_client, eintrag, bestaetigt=True, **daten)

    assert antwort["error"] == {"code": fehler, "message": stelle}
    assert dict(eintrag.options) == vorher


def test_ein_unlesbares_zahlenfeld_ist_kein_geleertes():
    """Das Panel schickt für Unlesbares leeren Text; nur `None` entfernt einen freiwilligen Wert."""
    from custom_components.heatnexus.einstellungen_felder import FALSCHER_TYP, Feld

    feld = Feld("preis", False, None, {"art": "zahl", "grenzen": None})

    assert feld.fehler("") == FALSCHER_TYP
    assert feld.fehler(None) is None


async def test_ein_unbekannter_eintrag_wird_abgewiesen(hass, hass_ws_client):
    await _eintrag(hass, PLUS, geladen=False)
    antwort = await _rufen(hass, hass_ws_client, "/speichern", entry_id="fremd")
    assert antwort["error"]["code"] == "eintrag_unbekannt"


@pytest.mark.parametrize(
    ("ebenen", "aktiv", "wahl"),
    [
        (["info", "operate", "service"], False, "alltag"),
        (["info", "operate", "service"], True, "fachparameter"),
        (["info", "operate", "service", "oem"], True, "herstellerparameter"),
        (["info", "operate"], False, "individuell"),
        (["info", "operate"], True, "individuell"),
        (["info", "operate", "oem"], True, "individuell"),
        (["info", "operate", "service", "oem"], False, "individuell"),
    ],
)
async def test_jede_mischung_bleibt_beim_speichern_anderer_felder(
    hass, hass_ws_client, ebenen, aktiv, wahl
):
    eintrag = await _eintrag(hass, PLUS, levels=ebenen, enable_advanced=aktiv)
    felder = _je_kennung((await _lesen(hass, hass_ws_client))["steuerungen"][0]["felder"])
    assert felder["umfang"]["wert"] == wahl
    assert ("individuell" in [a["wert"] for a in felder["umfang"]["auswahl"]]) is (
        wahl == "individuell"
    )

    eingabe = {"umfang": wahl, "kesselwert": "brennkammer"}
    antwort = await _speichern(hass, hass_ws_client, eintrag, steuerungen={HOST: eingabe})
    assert antwort["result"]["folge"] == "sofort"
    assert eintrag.options[HOST]["levels"] == ebenen
    assert eintrag.options[HOST]["enable_advanced"] is aktiv


async def test_ein_nicht_geladener_eintrag_bleibt_bedienbar(hass, hass_ws_client):
    """Ohne Anlage fehlen Profil und Zusatzwerte; gespeichert bleiben sie, Löschen fragt nach."""
    bleibt = {
        "profil": "schongang",
        "laufzeit_tage": 14,
        "zusatzwerte": ["SN1-laufzeit"],
        "modbus": "aus",
        "stromtarif_quelle": "sensor.preis",
    }
    eintrag = await _eintrag(hass, TOUCH, geladen=False, **bleibt)
    steuerung = (await _lesen(hass, hass_ws_client))["steuerungen"][0]
    assert steuerung["zustand"] == "nicht_verbunden"
    assert (steuerung["modell"], steuerung["kurz"]["abruf"]) == (None, None)
    assert not {"abruf", "zusatzwerte", "modbus"} & set(_je_kennung(steuerung["felder"]))

    antwort = await _speichern(
        hass, hass_ws_client, eintrag, steuerungen={HOST: {"zeitwerte": True}}
    )
    assert antwort["result"] == {"folge": "liest_neu_ein", "anzahl": 0}
    assert bleibt.items() <= eintrag.options[HOST].items()

    ohne = await _speichern(
        hass, hass_ws_client, eintrag, steuerungen={HOST: {"writable_advanced": False}}
    )
    assert ohne["result"] == {"folge": "entfernt_entitaeten", "anzahl": None}
    assert eintrag.options[HOST]["writable_advanced"] is True


async def test_ohne_aenderung_wird_nichts_geschrieben(hass, hass_ws_client):
    eintrag = await _eintrag(hass, TOUCH)
    gelesen = await _lesen(hass, hass_ws_client)
    vorher = deepcopy(dict(eintrag.options))
    antwort = await _speichern(
        hass,
        hass_ws_client,
        eintrag,
        alle={f["kennung"]: f["wert"] for f in gelesen["alle"]},
        steuerungen={HOST: {f["kennung"]: f["wert"] for f in gelesen["steuerungen"][0]["felder"]}},
    )
    assert antwort["result"] == {"folge": "sofort", "anzahl": 0}
    assert dict(eintrag.options) == vorher


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
async def test_die_texte_der_ablaeufe_sind_vollstaendig(hass, sprache):
    """Jede Meldung, die einer der Abläufe liefern kann, hat im Panel einen Text."""
    from pathlib import Path

    from custom_components.heatnexus.einstellungen_felder import ablauftexte_laden

    datei = Path(__file__).parents[1] / f"custom_components/heatnexus/translations/{sprache}.json"
    texte = json.loads(datei.read_text(encoding="utf-8"))
    geladen = await ablauftexte_laden(hass, sprache)

    schritt = texte["options"]["step"]["steuerung_neu"]
    namen = {**schritt["data"], **schritt["sections"]["anschluss"]["data"]}
    assert geladen["felder"] == {k: v for k, v in namen.items() if k != "password"}
    assert set(geladen["felder"]) == {"label", "host", "port", "username"}
    for ablauf in ("config", "options"):
        verlangt = {**texte[ablauf]["error"], **texte[ablauf]["abort"]}
        assert set(verlangt) <= set(geladen["meldungen"])
    assert geladen["meldungen"] == {
        **texte["config"]["abort"],
        **texte["config"]["error"],
        **texte["options"]["abort"],
        **texte["options"]["error"],
    }


async def _webserver(hass, *, websocket: bool = False):
    from homeassistant.setup import async_setup_component
    from pytest_homeassistant_custom_component.common import mock_component

    # Sonst richtet der Ablauf sie erst ein, wenn der Server schon läuft und keine Wege mehr annimmt.
    for teil in ("frontend", "lovelace", "repairs", *(() if websocket else ("websocket_api",))):
        mock_component(hass, teil)
    assert await async_setup_component(hass, "http", {})
    if websocket:
        assert await async_setup_component(hass, "websocket_api", {})
    assert await async_setup_component(hass, "config", {})


@pytest.mark.parametrize("pfad", ["flow", "options/flow"])
async def test_die_ablaeufe_verlangen_einen_administrator(
    hass, hass_client, hass_read_only_access_token, pfad
):
    await _webserver(hass)
    eintrag = await _eintrag(hass, PLUS)
    client = await hass_client(hass_read_only_access_token)
    handler = {"handler": "heatnexus", "entry_id": eintrag.entry_id}
    if pfad != "flow":
        handler = {"handler": eintrag.entry_id}

    antwort = await client.post(f"/api/config/config_entries/{pfad}", json=handler)

    assert antwort.status == 401
    assert not hass.config_entries.flow.async_progress()
    assert not hass.config_entries.options.async_progress()


async def test_der_ablauf_zum_entfernen_antwortet_wie_das_panel_es_erwartet(hass, hass_client):
    """Menü, Auswahl, Rückfrage mit Angaben; ein DELETE beendet den Ablauf ohne Folgen."""
    await _webserver(hass)
    eintrag = await _eintrag(hass, PLUS, PLUS)
    client = await hass_client()
    pfad = "/api/config/config_entries/options/flow"

    menue = await (await client.post(pfad, json={"handler": eintrag.entry_id})).json()
    schritt = f"{pfad}/{menue['flow_id']}"
    auswahl = await client.post(schritt, json={"next_step_id": "steuerung_entfernen"})
    frage = await (await client.post(schritt, json={"host": ZWEITER})).json()

    assert menue["type"] == "menu"
    assert (await auswahl.json())["type"] == "form"
    assert {"geraete", "automatiken", "quellen"} <= set(frage["description_placeholders"])
    assert (await client.delete(schritt)).status == 200
    assert not hass.config_entries.options.async_progress()
    assert [s["host"] for s in eintrag.data["systems"]] == [HOST, ZWEITER]


async def test_die_adresse_aendern_geht_ueber_rest_ohne_das_passwort_zu_zeigen(
    hass, hass_client, monkeypatch
):
    from custom_components.heatnexus import config_flow
    from custom_components.heatnexus.exceptions import CannotConnect

    async def stumm(*_args, **_kwargs):
        raise CannotConnect

    monkeypatch.setattr(config_flow, "validate_connection", stumm)
    await _webserver(hass)
    eintrag = await _eintrag(hass, PLUS)
    client = await hass_client()
    pfad = "/api/config/config_entries/flow"
    start = {"handler": "heatnexus", "entry_id": eintrag.entry_id}
    beginn = await (await client.post(pfad, json=start)).json()
    schritt = f"{pfad}/{beginn['flow_id']}"
    eingabe = {"anlage": HOST, "host": ZWEITER, "anschluss": {"port": 80}}

    falsch = await client.post(schritt, json={**eingabe, "anschluss": {"port": 0}})
    antwort = await client.post(schritt, json={**eingabe, "password": "ganz-neu"})
    text = await antwort.text()

    assert falsch.status == 400
    assert "port" in str((await falsch.json())["errors"]["base"])
    assert (await antwort.json())["errors"] == {"base": "cannot_connect"}
    assert "ganz-neu" not in text and GEHEIM not in text
    assert GEHEIM not in json.dumps(beginn)


async def test_eine_weitere_steuerung_geht_bis_zur_hoechstzahl(hass, hass_ws_client):
    eintrag = await _eintrag(hass, PLUS)
    assert (await _lesen(hass, hass_ws_client))["weitere_moeglich"] is True

    muster = eintrag.data["systems"][0]
    systeme = [{**muster, "host": f"192.0.2.{i}"} for i in range(10, 16)]
    hass.config_entries.async_update_entry(eintrag, data={**eintrag.data, "systems": systeme})

    assert (await _lesen(hass, hass_ws_client))["weitere_moeglich"] is False


QUELLENWEG = "/api/config/config_entries/subentries/flow"


@pytest.fixture
def ohne_neuladen(hass, monkeypatch):
    """Der nachgebildete Eintrag lässt sich nicht neu laden; der Ablauf plant es nach dem Sichern."""
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", lambda _kennung: None)


async def _quelle_rufen(client, weg: str, eingabe: dict) -> tuple[int, dict]:
    antwort = await client.post(weg, json=eingabe)
    return antwort.status, await antwort.json()


async def _quelle_anlegen(client, eintrag, regel: dict, **anders) -> dict:
    """Alle Schritte bis zur fertigen Quelle an der ersten Steuerung."""
    _, schritt = await _quelle_rufen(
        client, QUELLENWEG, {"handler": [eintrag.entry_id, "waermequelle"]}
    )
    weg = f"{QUELLENWEG}/{schritt['flow_id']}"
    if schritt["step_id"] == "user":
        await _quelle_rufen(client, weg, {"host": HOST})
    erster = {"name": "Ofen", "art": "ofen", "bedingung_art": "schwelle", **anders}
    await _quelle_rufen(client, weg, {"quelle": "sensor.abgas", **erster})
    return (await _quelle_rufen(client, weg, regel))[1]


@pytest.mark.usefixtures("ohne_neuladen")
async def test_eine_quelle_anlegen_geht_ueber_rest(hass, hass_client, hass_ws_client):
    """Zwei Steuerungen: erst die Steuerung, dann beide Formulare; danach steht die Quelle an ihrer."""
    await _webserver(hass, websocket=True)
    eintrag = await _eintrag(hass, PLUS, PLUS)
    client = await hass_client()

    _, beginn = await _quelle_rufen(
        client, QUELLENWEG, {"handler": [eintrag.entry_id, "waermequelle"]}
    )
    weg = f"{QUELLENWEG}/{beginn['flow_id']}"
    _, erster = await _quelle_rufen(client, weg, {"host": ZWEITER})
    eingabe = {"name": "", "art": "ofen", "bedingung_art": "differenz"}
    _, ohne_namen = await _quelle_rufen(client, weg, eingabe)
    eingabe |= {"name": "Ofen", "quelle": "sensor.abgas"}
    _, letzter = await _quelle_rufen(client, weg, eingabe)
    status, fehlt = await _quelle_rufen(client, weg, {})
    regel = {"gegen": "sensor.raum", "ein": 20, "saecke": "viele"}
    _, saecke = await _quelle_rufen(client, weg, regel)
    _, fertig = await _quelle_rufen(client, weg, {**regel, "saecke": "15"})

    assert (beginn["step_id"], erster["step_id"], letzter["step_id"]) == ("user", "quelle", "regel")
    # Nur diese Feldarten zeichnet das Panel; eine neue braucht dort ein Bedienteil.
    arten = {
        next(iter(feld["selector"])) if "selector" in feld else feld["type"]
        for feld in erster["data_schema"] + letzter["data_schema"]
    }
    assert arten <= {"string", "boolean", "text", "select", "entity", "number"}
    assert ohne_namen["errors"] == {"name": "name_fehlt"}
    assert status == 400
    assert set(fehlt["errors"]) == {"gegen", "ein"}
    assert all(text.startswith("required key") for text in fehlt["errors"].values())
    assert saecke["errors"] == {"saecke": "saecke_ungueltig"}
    assert fertig["type"] == "create_entry"
    gelesen = (await _lesen(hass, hass_ws_client))["steuerungen"]
    assert [len(s["quellen"]) for s in gelesen] == [0, 1]
    quelle = gelesen[1]["quellen"][0]
    assert (quelle["name"], quelle["art"], quelle["buch"]) == ("Ofen", "Ofen", True)
    assert quelle["id"] in eintrag.subentries


@pytest.mark.usefixtures("ohne_neuladen")
async def test_ein_beim_aendern_geleertes_feld_bleibt_leer(hass, hass_client):
    await _webserver(hass)
    eintrag = await _eintrag(hass, PLUS)
    client = await hass_client()
    regel = {"ein": 60, "aus": 40, "saecke": "15", "reinigung_h": 500}
    await _quelle_anlegen(client, eintrag, regel)
    (sub_id,) = eintrag.subentries
    kennung = eintrag.subentries[sub_id].data["id"]

    _, beginn = await _quelle_rufen(
        client,
        QUELLENWEG,
        {"handler": [eintrag.entry_id, "waermequelle"], "subentry_id": sub_id},
    )
    weg = f"{QUELLENWEG}/{beginn['flow_id']}"
    eingabe = {"name": "Ofen", "art": "ofen", "bedingung_art": "schwelle"}
    _, ohne_entitaet = await _quelle_rufen(client, weg, eingabe)
    await _quelle_rufen(client, weg, {**eingabe, "quelle": "sensor.abgas"})
    _, fertig = await _quelle_rufen(client, weg, {"ein": 60})

    assert beginn["step_id"] == "quelle"
    assert ohne_entitaet["errors"] == {"quelle": "quelle_fehlt"}
    assert (fertig["type"], fertig["reason"]) == ("abort", "reconfigure_successful")
    daten = eintrag.subentries[sub_id].data
    assert daten["bedingung"] == {"art": "schwelle", "quelle": "sensor.abgas", "ein": 60.0}
    assert daten["id"] == kennung
    assert not {"saecke", "reinigung_h"} & set(daten)


@pytest.mark.usefixtures("ohne_neuladen")
async def test_eine_quelle_entfernen_nimmt_geraet_und_entitaet_mit_und_laedt_neu(
    hass, hass_client, hass_ws_client, monkeypatch
):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import _async_options_updated

    await _webserver(hass, websocket=True)
    eintrag = await _eintrag(hass, PLUS)
    await _quelle_anlegen(await hass_client(), eintrag, {"ein": 60})
    (sub_id,) = eintrag.subentries
    zuordnung = {"config_entry_id": eintrag.entry_id, "config_subentry_id": sub_id}
    geraet = dr.async_get(hass).async_get_or_create(identifiers={("heatnexus", "q")}, **zuordnung)
    lieferung = er.async_get(hass).async_get_or_create(
        "binary_sensor",
        "heatnexus",
        "SN1-waermequelle-q1",
        config_entry=eintrag,
        config_subentry_id=sub_id,
        device_id=geraet.id,
    )
    gelesen = (await _lesen(hass, hass_ws_client))["steuerungen"][0]["quellen"][0]
    geladen = []

    async def neu_laden(kennung):
        geladen.append(kennung)

    monkeypatch.setattr(hass.config_entries, "async_reload", neu_laden)
    eintrag.add_update_listener(_async_options_updated)
    ws = await hass_ws_client(hass)
    loeschen = {"type": "config_entries/subentries/delete", "entry_id": eintrag.entry_id}
    await ws.send_json({"id": 5, **loeschen, "subentry_id": sub_id})
    antwort = await ws.receive_json()
    await hass.async_block_till_done()

    assert gelesen["lieferung"] == lieferung.entity_id
    assert antwort["success"], antwort
    assert not eintrag.subentries
    assert er.async_get(hass).async_get(lieferung.entity_id) is None
    assert dr.async_get(hass).async_get(geraet.id) is None
    assert geladen == [eintrag.entry_id]


@pytest.mark.usefixtures("ohne_neuladen")
async def test_die_hoechstzahl_der_quellen_steht_in_der_antwort(hass, hass_client, hass_ws_client):
    from custom_components.heatnexus.const import QUELLEN_MAX

    await _webserver(hass, websocket=True)
    eintrag = await _eintrag(hass, PLUS)
    client = await hass_client()
    for nummer in range(QUELLEN_MAX):
        assert not (await _lesen(hass, hass_ws_client))["steuerungen"][0]["quellen_voll"]
        await _quelle_anlegen(client, eintrag, {"ein": 60}, name=f"Ofen {nummer}")

    assert (await _lesen(hass, hass_ws_client))["steuerungen"][0]["quellen_voll"]
    _, voll = await _quelle_rufen(
        client, QUELLENWEG, {"handler": [eintrag.entry_id, "waermequelle"]}
    )
    assert (voll["type"], voll["reason"]) == ("abort", "zu_viele")


@pytest.mark.usefixtures("ohne_neuladen")
async def test_quellen_verlangen_einen_administrator(
    hass, hass_client, hass_ws_client, hass_read_only_access_token
):
    await _webserver(hass, websocket=True)
    eintrag = await _eintrag(hass, PLUS)
    await _quelle_anlegen(await hass_client(), eintrag, {"ein": 60})
    (sub_id,) = eintrag.subentries
    fremd = await hass_client(hass_read_only_access_token)

    antwort = await fremd.post(QUELLENWEG, json={"handler": [eintrag.entry_id, "waermequelle"]})
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    loeschen = {"type": "config_entries/subentries/delete", "entry_id": eintrag.entry_id}
    await ws.send_json({"id": 5, **loeschen, "subentry_id": sub_id})

    assert antwort.status == 401
    assert (await ws.receive_json())["error"]["code"] == "unauthorized"
    assert sub_id in eintrag.subentries


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
async def test_die_texte_der_quellen_sind_vollstaendig(hass, sprache):
    """Schritte, Meldungen und Bauarten so, wie das Panel sie nachschlägt."""
    from custom_components.heatnexus.const import QUELLEN_ARTEN
    from custom_components.heatnexus.einstellungen_quellen import quellentexte_laden

    texte = await quellentexte_laden(hass, sprache)

    assert {f"quellenart.options.{art}" for art in QUELLEN_ARTEN} <= set(texte)
    assert {
        "step.quelle.data.name",
        "step.regel.description",
        "step.regel.data_description.saecke",
        "error.name_fehlt",
        "abort.zu_viele",
        "abort.reconfigure_successful",
    } <= set(texte)


@pytest.mark.parametrize("weg", ["panel", "dialog"])
async def test_gemeinsame_werte_gelten_auch_vom_zweiten_eintrag_aus(hass, hass_ws_client, weg):
    """Das Panel liest Eco und Erklärungen aus dem ersten Eintrag; geändert wird im zweiten."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.panel import _hilfe_gewuenscht, _uebersteuerung

    erster = MockConfigEntry(
        version=2,
        minor_version=2,
        domain=DOMAIN,
        title="Erster",
        data={"systems": []},
        options={"eco_temperatur": 15.0, "comfort_temperatur": 24.0, "update_interval": 90},
    )
    erster.add_to_hass(hass)
    zweiter = await _eintrag(hass, PLUS)
    if weg == "panel":
        antwort = await _speichern(
            hass, hass_ws_client, zweiter, alle={"hilfe": False, "eco_temperatur": 17.0}
        )
        assert antwort["success"], antwort
    else:
        schema = await _dialog(hass, zweiter, "allgemein")
        eingabe = {str(m): m.default() for m in schema if callable(getattr(m, "default", None))}
        eingabe = {k: v for k, v in eingabe.items() if v is not None}
        await _dialog(
            hass, zweiter, "allgemein", eingabe | {"hilfe": False, "eco_temperatur": 17.0}
        )

    assert _uebersteuerung(hass)["eco"]["temperatur"] == 17.0
    assert not _hilfe_gewuenscht(hass)
    # Was im zweiten Eintrag unverändert blieb, behält der erste.
    assert erster.options["comfort_temperatur"] == 24.0
    assert erster.options["update_interval"] == 90


async def test_abweichende_gemeinsame_werte_zeigen_den_geltenden_und_gleichen_sich_an(
    hass, hass_ws_client
):
    """Zwei Einträge mit eigenem Eco von früher: Die Seite zeigt, was das Panel nimmt."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.optionsformular import allgemein_schema
    from custom_components.heatnexus.panel import _uebersteuerung

    erster = MockConfigEntry(
        version=2,
        minor_version=2,
        domain=DOMAIN,
        data={"systems": []},
        options={"eco_temperatur": 18.0, "hilfe": False},
    )
    erster.add_to_hass(hass)
    zweiter = await _eintrag(hass, PLUS)
    hass.config_entries.async_update_entry(
        zweiter, options={**zweiter.options, "eco_temperatur": 16.0, "hilfe": True}
    )

    def vorbelegt(**wie) -> dict:
        schema, _ = allgemein_schema(hass, zweiter, {}, **wie)
        return {str(m): m.default() for m in schema.schema if str(m) in ("eco_temperatur", "hilfe")}

    assert vorbelegt() == {"eco_temperatur": 18.0, "hilfe": False}
    assert vorbelegt(nur_vorgaben=True)["hilfe"] is True

    antwort = await _speichern(hass, hass_ws_client, zweiter, alle={"eco_temperatur": 16.0})
    assert antwort["success"], antwort
    assert _uebersteuerung(hass)["eco"]["temperatur"] == 16.0
    assert erster.options["eco_temperatur"] == zweiter.options["eco_temperatur"] == 16.0
    assert zweiter.options["hilfe"] is erster.options["hilfe"] is False


async def test_eine_geleerte_aussentemperatur_verschwindet_aus_jedem_eintrag(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.optionen_uebernehmen import gemeinsames_verteilen

    wahl = {"aussentemperatur": "sensor.garten", "sprache": "de"}
    erster, zweiter = (
        MockConfigEntry(version=2, minor_version=2, domain=DOMAIN, options=wahl) for _ in range(2)
    )
    erster.add_to_hass(hass)
    zweiter.add_to_hass(hass)
    gemeinsames_verteilen(hass, zweiter, {"sprache": "de"})
    assert dict(erster.options) == {"sprache": "de"}


async def test_die_wahl_der_vorlagen_gilt_fuer_jeden_eintrag(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.optionen_uebernehmen import gemeinsames_verteilen
    from custom_components.heatnexus.optionsformular import mit_gemeinsamen

    erster, zweiter = (
        MockConfigEntry(version=2, minor_version=2, domain=DOMAIN, options=o)
        for o in ({"vorlagen": ["stoerung_melden"]}, {})
    )
    erster.add_to_hass(hass)
    zweiter.add_to_hass(hass)
    assert mit_gemeinsamen(hass, zweiter.options)["vorlagen"] == ["stoerung_melden"]
    gemeinsames_verteilen(hass, zweiter, {"vorlagen": []})
    assert erster.options["vorlagen"] == []
