"""Die Befehle der Seite „Einstellungen“: Felder aus dem Dialog, Prüfung, Folge und Speichern."""

from __future__ import annotations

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
            client.geraeteinfo = {"device": "mb6620-TEM/MB6621", "version": "v3.2.0"}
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
    assert {f["bereich"] for f in gelesen["alle"]} == {"oberflaeche", "erweitert"}
    assert {f["bereich"] for f in gelesen["steuerungen"][0]["felder"]} == {
        "verbindung",
        "abruf",
        "werte",
        "erweitert",
    }


async def test_touch_nennt_je_profil_alter_und_tage(hass, hass_ws_client):
    await _eintrag(hass, TOUCH, laufzeit_tage=30)
    steuerung = (await _lesen(hass, hass_ws_client))["steuerungen"][0]
    abruf = _je_kennung(steuerung["felder"])["abruf"]
    je_wert = {o["wert"]: o for o in abruf["auswahl"]}

    assert len(je_wert) == 7
    assert all(o["messwerte"] and o["betriebswerte"] and o["tage"] for o in je_wert.values())
    assert abruf["wert"] == "automatisch"
    assert abruf["stand"]["wirksam"] == "schongang_30"
    assert je_wert["automatisch"]["tage"] == je_wert["schongang_30"]["tage"]
    assert (steuerung["modell"], steuerung["software"]) == ("InfoWIN Touch", "3.2.0")
    assert {"modbus", "modbus_port"} <= set(_je_kennung(steuerung["felder"]))
    assert steuerung["zustand"] == "verbunden"


async def test_plus_nennt_beide_profile_ohne_tage(hass, hass_ws_client):
    await _eintrag(hass, PLUS)
    abruf = _je_kennung((await _lesen(hass, hass_ws_client))["steuerungen"][0]["felder"])["abruf"]

    assert [o["wert"] for o in abruf["auswahl"]] == ["automatisch", "standard", "schongang"]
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

    zahlen = werte_zahlen(alles.devices)
    assert zahlen["alltag"] == sum(bool(d.get("enabled_default", True)) for d in alltag.devices)
    assert zahlen["fachparameter"] and zahlen["herstellerparameter"]
    assert werte_zahlen(alltag.devices)["herstellerparameter"] is None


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

    assert antwort["result"] == {"folge": "laedt_neu", "anzahl": 0}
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

    namen = texte["options"]["step"]["steuerung_neu"]["data"]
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


async def _webserver(hass):
    from homeassistant.setup import async_setup_component
    from pytest_homeassistant_custom_component.common import mock_component

    # Sonst richtet der Ablauf sie erst ein, wenn der Server schon läuft und keine Wege mehr annimmt.
    for teil in ("frontend", "lovelace", "repairs", "websocket_api"):
        mock_component(hass, teil)
    assert await async_setup_component(hass, "http", {})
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
    eingabe = {"anlage": HOST, "host": ZWEITER, "port": 80, "username": "Service"}

    falsch = await client.post(schritt, json={**eingabe, "port": 0})
    antwort = await client.post(schritt, json={**eingabe, "password": "ganz-neu"})
    text = await antwort.text()

    assert falsch.status == 400
    assert "port" in (await falsch.json())["errors"]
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
