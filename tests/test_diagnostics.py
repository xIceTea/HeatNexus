"""Diagnoseexport: was drinsteht – und vor allem, was nicht.

Der Export landet in Fehlerberichten und wird oft ungelesen weitergereicht.
Adresse und Seriennummer dürfen darin nicht auftauchen, auch nicht als Teil
einer zusammengesetzten Kennung wie ``12345678-0-7-0``. Genau das prüft diese
Datei; alles andere am Export ist Beiwerk.
"""

from __future__ import annotations

from datetime import timedelta
import json
import math
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

SERIENNUMMER = "0000ABCD1234"
# `info/deviceinfo` nennt die Seriennummer je nach Steuerung unter zwei Namen.
GERAETEINFO = {
    "device": "MB6621",
    "serialnumber": "00100900000000001",
    "serialnr": "00100900000000002",
}
ADRESSE = "192.0.2.10"
# MAC-Adresse und Seriennummer, wie die Steuerung sie unter `39/112` und
# `39/115` meldet. Die MAC stammt aus dem Bereich für Dokumentation.
MAC = "00:00:5E:00:53:01"
SERIENNUMMER_39_115 = "1408000012345"


@pytest.fixture(scope="module")
def diagnostics():
    from custom_components.heatnexus import diagnostics

    return diagnostics


async def _geraetezustand_get(url, semaphore=None, frist=None):
    """Nur `info/devices/status` antwortet; die Seriennummer klein geschrieben wie manche Route."""
    if url.endswith("/api/1.0/info/devices/status"):
        return [{"NeuronID": SERIENNUMMER.lower(), "Connected": True, "Busy": False}], 200
    return None, 404


def _client():
    return SimpleNamespace(
        basis=f"http://{ADRESSE}",
        _get=_geraetezustand_get,
        neuron_by_node={"60": SERIENNUMMER},
        steuerung_kennung=lambda: f"steuerung-{SERIENNUMMER}",
        oids={"/1/60/0/0/7/0", "/1/60/0/2/1/0"},
        poll_oids={"/1/60/0/0/7/0"},
        poll_class={"/1/60/0/0/7/0": "fast", "/1/60/0/2/1/0": "slow"},
        abrufklasse=lambda oid: {"/1/60/0/0/7/0": "fast", "/1/60/0/2/1/0": "slow"}.get(oid),
        abrufplan={"/1/60/0/0/7/0"},
        abrufumfang=lambda: {"adressen": 1, "anfragen_je_durchlauf": 1.0, "takte": {"fast": 1}},
        _dynamic_oids=set(),
        time_programs=[],
        _objects_supported=True,
        _vollstaendig=True,
        request_count=42,
        levels=["info", "operate"],
        enable_advanced=False,
        writable_advanced=False,
        host=ADRESSE,
        geraeteinfo=dict(GERAETEINFO),
        ist_touch=False,
        statistik=lambda: {"logische_anfragen": 42, "logische_anfragen_je_stunde": 120},
        auth_errors=0,
        _abgemeldet={"/1/60/0/9/9/0"},
        _metadaten_luecken=set(),
        sprache="de",
    )


def _coordinator():
    return SimpleNamespace(
        label="Heizhaus",
        last_update_success=True,
        last_exception=None,
        update_interval=None,
        _fehlschlaege=0,
        client=_client(),
        verbindung=SimpleNamespace(diagnose=dict),
        protokoll=None,
        data={
            "devices": [
                {
                    "id": f"{SERIENNUMMER}-0-7-0",
                    # Die frühere, adressgebundene Kennung. Sie hängt an jeder
                    # Beschreibung und trägt die Adresse mit Bindestrichen –
                    # ohne sie in der Vorlage bewiese der Test unten nichts.
                    "alt_id": "192-168-178-100-1-60-0-0-7-0",
                    "alt_device_id": "192-168-178-100-1-60-0",
                    "device_id": f"{SERIENNUMMER}-0",
                    "device_name": "PuroWIN",
                    "fct_type": 25,
                    "type": "temperature",
                    "level": "info",
                    "oid": "/1/60/0/0/7/0",
                },
                {
                    "id": f"{SERIENNUMMER}-2-1-0",
                    "alt_id": "192-168-178-100-1-60-0-2-1-0",
                    "alt_device_id": "192-168-178-100-1-60-0",
                    "device_id": f"{SERIENNUMMER}-0",
                    "device_name": "PuroWIN",
                    "fct_type": 25,
                    "type": "enum_sensor",
                    "level": "service",
                    "oid": "/1/60/0/2/1/0",
                },
            ],
            "status": {"60": "keine Meldung"},
            "oids": {
                "/1/60/0/0/7/0": "63.5",
                "/1/60/0/39/112/0": MAC,
                "/1/60/0/39/115/0": SERIENNUMMER_39_115,
                # Kurze Werte bleiben stehen: Eine „0“ überall zu ersetzen, zerstörte den Export.
                "/1/60/0/39/61/0": "15",
            },
        },
    )


@pytest.fixture
def export(diagnostics, hass):
    """Der fertige Diagnoseexport eines Eintrags mit einer Anlage."""
    eintrag = SimpleNamespace(
        entry_id="eintrag1",
        version=1,
        subentries={},
        options={ADRESSE: {"levels": ["info"]}, "password": "geheim"},
        runtime_data={
            "name": "HeatNexus",
            "fassung": "1.11.0",
            "coordinators": {ADRESSE: _coordinator()},
        },
    )
    return diagnostics.async_get_config_entry_diagnostics(hass, eintrag)


async def test_der_export_nennt_die_fassung_der_integration(export):
    """`version` ist die Fassung des Eintragsschemas und beantwortet die Frage nicht."""
    daten = await export
    assert daten["eintrag"]["fassung"] == "1.11.0"
    assert daten["eintrag"]["home_assistant"]


async def test_der_export_nennt_die_anlagen_durchnummeriert(export):
    daten = await export
    assert daten["eintrag"]["anlagen"] == 1
    assert list(daten["anlagen"]) == ["anlage_1"]
    assert daten["anlagen"]["anlage_1"]["bezeichnung"] == "Heizhaus"


async def test_keine_mac_und_keine_seriennummer_der_steuerung_unter_den_werten(export):
    """`async_redact_data` greift dort nicht: Die Schlüssel sind Adressen, keine Feldnamen."""
    daten = await export
    text = json.dumps(daten)
    assert MAC not in text
    assert MAC.replace(":", "") not in text
    assert SERIENNUMMER_39_115 not in text
    werte = daten["anlagen"]["anlage_1"]["werte"]
    assert werte["/1/60/0/39/61/0"] == "15"
    assert werte["/1/60/0/0/7/0"] == "63.5"


async def test_eine_mac_in_einem_text_wird_ersetzt(diagnostics):
    """Auch eine MAC, die nicht unter `39/112` steht, etwa in einer Meldung."""
    text = diagnostics._anonymisieren("Gerät 00-00-5e-00-53-02 meldet sich", {})
    assert "00-00-5e-00-53-02" not in text


async def test_der_name_einer_person_bleibt_draussen(diagnostics):
    """Die Automatik führt Personen für die Abwesenheit; der Export landet in öffentlichen Berichten."""
    konfig = {"personen": ["person.erika"], "raeume": ["climate.wohnzimmer"]}
    assert diagnostics._anonymisieren(konfig, {}) == {
        "personen": ["person.<name>"],
        "raeume": ["climate.wohnzimmer"],
    }


@pytest.mark.parametrize("behaelter", [tuple, set, frozenset])
async def test_kennungen_in_tupeln_und_mengen_werden_ersetzt(diagnostics, behaelter):
    """Auch verschachtelt; im fertigen Export werden beide ohnehin zu Listen."""
    werte = {"a": [behaelter(["12345678-0-7-0"])], "b": behaelter(["192.0.2.7"]), "c": (1, None)}
    assert diagnostics._anonymisieren(werte, {"12345678": "SN1-1"}) == {
        "a": [["SN1-1-0-7-0"]],
        "b": ["<adresse>"],
        "c": [1, None],
    }


async def test_zeitspannen_sehen_nur_aehnlich_aus(diagnostics):
    spannen = "06:00-08:00-12:00"
    assert diagnostics._anonymisieren(spannen, {}) == spannen


async def test_keine_seriennummer_im_export(export):
    """Auch nicht als Teil einer Kennung – dort steckt sie in jeder Zeile."""
    daten = await export
    assert SERIENNUMMER not in json.dumps(daten)


def test_die_seriennummer_eines_getauschten_moduls_faellt(diagnostics):
    """Verwaiste Kennungen stehen noch im Register und in den Labels."""
    alt = {"marken": ["0010BB000009-0-0-7-0"], "id": "steuerung-0010bb000009"}
    neu = {"marken": ["<seriennummer>-0-0-7-0"], "id": "steuerung-<seriennummer>"}
    assert diagnostics._anonymisieren(alt, {}) == neu


async def test_der_export_nennt_geraetezustand_und_moduluhren(export):
    anlage = (await export)["anlagen"]["anlage_1"]
    assert anlage["geraetezustand"]["status"] == 200
    assert anlage["geraetezustand"]["antwort"][0]["Connected"] is True
    assert anlage["moduluhren"] == {}


async def test_die_seriennummer_faellt_auch_klein_geschrieben(export):
    assert SERIENNUMMER.lower() not in json.dumps(await export)


async def test_keine_seriennummer_der_steuerung_im_export(export):
    daten = await export
    text = json.dumps(daten)
    assert GERAETEINFO["serialnumber"] not in text
    assert GERAETEINFO["serialnr"] not in text


async def test_die_produktkennung_bleibt_stehen(export):
    """Die ersten sechs Stellen nennen nur die Bauform des Bediengeräts, nicht die Anlage."""
    steuerung = next(iter((await export)["anlagen"].values()))["steuerung"]
    assert steuerung["produktkennung"] == "001009"


async def test_keine_adresse_im_export(export):
    daten = await export
    text = json.dumps(daten)
    assert ADRESSE not in text
    # **Auch nicht mit Bindestrichen.** Die frühere Kennung trägt die Adresse
    # als `192-168-178-100-…`; ein Muster, das nach Punkten sucht, sieht sie
    # nicht. Bis 1.5.0-beta.4 stand sie deshalb in jeder Zeile des Exports.
    assert ADRESSE.replace(".", "-") not in text
    # Der Optionsschlüssel ist die Adresse der Anlage; er wird durchnummeriert
    # wie der Abschnitt darunter.
    assert "anlage_1" in daten["eintrag"]["optionen"]


async def test_jede_anlage_behaelt_ihre_eigenen_optionen(diagnostics, hass):
    """Ein gemeinsamer Platzhalter ließe von zwei Anlagen nur eine übrig.

    Genau daran war nicht mehr zu sehen, dass eine Option nur an einer der
    beiden gesetzt war.
    """
    zweite = "192.0.2.11"
    eintrag = SimpleNamespace(
        entry_id="eintrag1",
        version=1,
        subentries={},
        options={
            ADRESSE: {"modulpumpe": False},
            zweite: {"modulpumpe": True},
        },
        runtime_data={
            "name": "HeatNexus",
            "fassung": "1.11.1",
            "coordinators": {ADRESSE: _coordinator(), zweite: _coordinator()},
        },
    )
    daten = await diagnostics.async_get_config_entry_diagnostics(hass, eintrag)

    optionen = daten["eintrag"]["optionen"]
    assert optionen["anlage_1"] == {"modulpumpe": False}
    assert optionen["anlage_2"] == {"modulpumpe": True}


def _eintrag(host, coordinator):
    return SimpleNamespace(
        entry_id="eintrag1",
        version=1,
        subentries={},
        options={host: {"levels": ["info"]}},
        runtime_data={"name": "HeatNexus", "coordinators": {host: coordinator}},
    )


@pytest.mark.parametrize(
    ("host", "adressart"),
    [
        ("192.0.2.10", {"art": "ipv4"}),
        ("192.0.2.10:8080", {"art": "ipv4"}),
        ("2001:db8::1", {"art": "ipv6"}),
        ("[2001:db8::1]:8080", {"art": "ipv6"}),
        ("kessel.example", {"art": "name", "grossbuchstaben": False, "nicht_ascii": False}),
        ("Kessel.example:8080", {"art": "name", "grossbuchstaben": True, "nicht_ascii": False}),
        ("keller-küche", {"art": "name", "grossbuchstaben": False, "nicht_ascii": True}),
        ("Keller-KÜCHE", {"art": "name", "grossbuchstaben": True, "nicht_ascii": True}),
    ],
)
async def test_der_export_nennt_die_art_der_adresse_aber_nicht_die_adresse(
    diagnostics, hass, host, adressart
):
    """Auch kein Fehlertext verrät sie: aiohttp nennt den Namen klein oder als `xn--…`."""
    from yarl import URL

    from custom_components.heatnexus.client.transport import netzadresse

    coordinator = _coordinator()
    coordinator.client.host = host
    coordinator.client.basis = f"http://{netzadresse(host, None)}"
    url = URL(coordinator.client.basis)
    fehler = OSError(f"Cannot connect to host {url.raw_host}:80 ({url.host})")
    coordinator.last_exception = fehler

    async def scheitern(_url, *_args, **_kwargs):
        raise fehler

    coordinator.client._get = scheitern

    ergebnis = await diagnostics.async_get_config_entry_diagnostics(
        hass, _eintrag(host, coordinator)
    )

    assert ergebnis["anlagen"]["anlage_1"]["adressart"] == adressart
    text = json.dumps(ergebnis, ensure_ascii=False, default=str).lower()
    for form in {host, url.host, url.raw_host}:
        assert form.lower() not in text


async def test_das_passwort_bleibt_draussen(export):
    daten = await export
    assert daten["eintrag"]["optionen"]["password"] != "geheim"


async def test_die_seriennummer_bleibt_wiedererkennbar(export):
    """Geschwärzt, aber gleichbleibend – sonst ließe sich nichts zuordnen."""
    daten = await export
    kennungen = [b["id"] for b in daten["anlagen"]["anlage_1"]["beschreibungen"]]
    # `SN<Anlage>-<lfd. Seriennummer>`, dahinter unverändert die Datenpunktadresse.
    assert kennungen == ["SN1-1-0-7-0", "SN1-1-2-1-0"]


async def test_geraete_stehen_einmal_mit_ihrer_zahl(export):
    """Je Gerät eine Zeile, nicht je Datenpunkt."""
    geraete = (await export)["anlagen"]["anlage_1"]["geraete"]
    assert len(geraete) == 1
    assert geraete[0]["name"] == "PuroWIN"
    assert geraete[0]["entitaeten"] == 2


async def test_entitaeten_werden_nach_typ_und_ebene_gezaehlt(export):
    anlage = (await export)["anlagen"]["anlage_1"]
    assert anlage["entitaeten_nach_typ"] == {"enum_sensor": 1, "temperature": 1}
    assert anlage["entitaeten_nach_ebene"] == {"info": 1, "service": 1}


async def test_das_abrufverhalten_geht_mit(export):
    """Ohne die Zahlen ist jede Aussage über den Abruf geschätzt."""
    assert (await export)["anlagen"]["anlage_1"]["abrufverhalten"]["logische_anfragen"] == 42


async def test_der_export_nennt_was_die_sichtbarkeitsregeln_wegnehmen(diagnostics, hass):
    """Je Adresse die Regel, die Schaltadresse und ihr Wert; ohne Adresse und Seriennummer der Anlage."""
    grund = {"regel": "baureihe", "schalter": "5/6", "wert": 0, "gilt_ausser": ["0"]}
    eintrag = {"praefix": "/1/60/0", "fct_type": 2, "adresse": "59/18", "gruende": [grund]}
    koordinator = _coordinator()
    koordinator.client.wegnahmebericht = lambda: [eintrag]
    daten = await diagnostics.async_get_config_entry_diagnostics(
        hass,
        SimpleNamespace(
            entry_id="eintrag1",
            version=1,
            subentries={},
            options={},
            runtime_data={"name": "HeatNexus", "coordinators": {ADRESSE: koordinator}},
        ),
    )

    assert daten["anlagen"]["anlage_1"]["wegnahmebericht"] == [eintrag]
    assert ADRESSE not in json.dumps(daten)


async def test_ohne_stand_der_sichtbarkeit_steht_kein_wegnahmebericht_im_export(export):
    assert (await export)["anlagen"]["anlage_1"]["wegnahmebericht"] is None


async def test_die_registrierung_zaehlt_was_home_assistant_fuehrt(diagnostics, hass):
    """Zwei Entitäten sind registriert, eine davon abgeschaltet und verwaist.

    Erst diese Zahlen zeigen, ob eine vermisste Entität gar nicht entstand,
    abgeschaltet wurde oder aus einer früheren Erkennung übrig ist.
    """
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    konfig = MockConfigEntry(domain="heatnexus", entry_id="eintrag1", data={}, options={})
    konfig.add_to_hass(hass)
    registrierung = er.async_get(hass)
    registrierung.async_get_or_create(
        "sensor", "heatnexus", f"{SERIENNUMMER}-0-7-0", config_entry=konfig
    )
    registrierung.async_get_or_create(
        "sensor",
        "heatnexus",
        "fremde-kennung",
        config_entry=konfig,
        disabled_by=er.RegistryEntryDisabler.INTEGRATION,
    )

    eintrag = SimpleNamespace(
        entry_id="eintrag1",
        version=1,
        subentries={},
        options={},
        runtime_data={"name": "HeatNexus", "coordinators": {ADRESSE: _coordinator()}},
    )
    zahlen = (await diagnostics.async_get_config_entry_diagnostics(hass, eintrag))["registrierung"]
    assert zahlen["entitaeten"] == 2
    assert zahlen["abgeschaltet"] == 1
    assert zahlen["nach_bereich"] == {"sensor": 2}
    assert zahlen["verwaist"] == 1
    assert zahlen["verwaiste_kennungen"] == ["fremde-kennung"]
    # Die verwaiste Zeile ist abgeschaltet, steht also niemandem im Weg.
    assert zahlen["verwaist_aktiv"] == 0


async def test_die_diagnose_nennt_manuell_eingeschaltete(diagnostics, hass):
    """Ab Werk aus und trotzdem aktiv: Das war jemand von Hand."""
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    konfig = MockConfigEntry(domain="heatnexus", entry_id="eintrag2", data={}, options={})
    konfig.add_to_hass(hass)
    registrierung = er.async_get(hass)
    registrierung.async_get_or_create(
        "sensor", "heatnexus", f"{SERIENNUMMER}-0-7-0", config_entry=konfig
    )

    koordinator = _coordinator()
    koordinator.data["devices"][0]["enabled_default"] = False
    eintrag = SimpleNamespace(
        entry_id="eintrag2",
        version=1,
        subentries={},
        options={},
        runtime_data={"name": "HeatNexus", "coordinators": {ADRESSE: koordinator}},
    )
    zahlen = (await diagnostics.async_get_config_entry_diagnostics(hass, eintrag))["registrierung"]
    assert zahlen["manuell_eingeschaltet"] == 1


def test_eine_adresse_wird_als_schluessel_erkannt(diagnostics):
    assert diagnostics._ist_adresse("192.0.2.10")
    assert not diagnostics._ist_adresse("levels")
    assert not diagnostics._ist_adresse(42)


async def test_jede_beschreibung_nennt_ihre_klasse_und_ob_sie_gelesen_wird(export):
    """Ohne beides ist bei einem Fehlerbericht offen, warum ein Wert fehlt."""
    anlage = (await export)["anlagen"]["anlage_1"]
    nach_oid = {b["oid"]: b for b in anlage["beschreibungen"]}

    assert nach_oid["/1/60/0/0/7/0"]["poll_klasse"] == "fast"
    assert nach_oid["/1/60/0/0/7/0"]["im_abruf"] is True
    assert nach_oid["/1/60/0/2/1/0"]["im_abruf"] is False
    assert anlage["anlage"]["abrufklassen"] == {"fast": 1}


def test_der_export_nennt_das_profil_des_abrufs_je_anlage(diagnostics):
    """Das geltende Profil und die Wahl; ohne Wahl entscheidet die Art der Steuerung."""
    coordinator = _coordinator()
    coordinator.client.profil, coordinator.client.profil_wahl = "schongang", None

    umfang = diagnostics._anlage(coordinator)["anlage"]

    assert (umfang["profil"], umfang["profil_gewaehlt"]) == ("schongang", None)


def test_die_klasse_folgt_dem_takt_in_dem_gelesen_wird(diagnostics):
    """Meldet der Befund eine träge Adresse an, steht ihr tatsächlicher Takt im Export."""
    coordinator = _coordinator()
    coordinator.client.abrufplan = {"/1/60/0/0/7/0", "/1/60/0/2/1/0"}
    coordinator.client.abrufklasse = {"/1/60/0/0/7/0": "fast", "/1/60/0/2/1/0": "befund"}.get
    anlage = diagnostics._anlage(coordinator)
    nach_oid = {b["oid"]: b for b in anlage["beschreibungen"]}
    assert nach_oid["/1/60/0/2/1/0"]["poll_klasse"] == "befund"
    assert anlage["anlage"]["abrufklassen"] == {"befund": 1, "fast": 1}


def test_am_touch_im_schongang_rechnet_das_budget_den_abstand(diagnostics):
    from custom_components.heatnexus.client import abrufumfang as au

    coordinator = _coordinator()
    assert "rechnung" not in diagnostics._anlage(coordinator)["abfragemenge"]
    takte = {"fast": 1, "normal": 4, "befund": 10, "slow": 30}
    coordinator.client.abrufumfang = lambda: {"anfragen_je_durchlauf": 46.0, "takte": takte}
    coordinator.protokoll = SimpleNamespace(laufzeit_tage=14, unter_budget=True, diagnose=dict)
    coordinator.takt = 300

    rechnung = diagnostics._anlage(coordinator)["abfragemenge"]["rechnung"]
    assert rechnung["abstand_s"] == math.ceil(46 * au.kosten_s(14))
    assert rechnung["alter_s"]["slow"] == 30 * rechnung["abstand_s"]
    assert rechnung["laufzeit_gehalten"] is True
    # Die Laufzeit steht einmal im Export, beim Zugriffsprotokoll.
    assert "laufzeit_tage" not in rechnung


def test_am_touch_im_standard_gilt_der_takt_als_abstand(diagnostics):
    coordinator = _coordinator()
    coordinator.client.abrufumfang = lambda: {"anfragen_je_durchlauf": 53.0, "takte": {}}
    coordinator.protokoll = SimpleNamespace(laufzeit_tage=14, unter_budget=False, diagnose=dict)
    coordinator.takt = 60

    assert diagnostics._anlage(coordinator)["abfragemenge"]["rechnung"] == {
        "abstand_s": 60,
        "alter_s": {},
        "laufzeit_gehalten": None,
        "tage_bis_hinweis": 1.7,
    }


def test_ein_zeitprogramm_wird_nicht_als_fehlend_gelesen(diagnostics):
    """Es läuft über den object-Endpunkt; die Frage nach dem Abruf entfällt."""
    koordinator = _coordinator()
    koordinator.data["devices"] = [
        {
            "id": f"{SERIENNUMMER}-5-64-0",
            "device_id": f"{SERIENNUMMER}-0",
            "device_name": "PuroWIN",
            "type": "time_program",
            "oid": "/1/60/0/5/64/0",
        }
    ]

    anlage = diagnostics._anlage(koordinator)

    assert anlage["beschreibungen"][0]["im_abruf"] is None


async def test_ohne_aufzeichnung_steht_kein_verlauf_im_export(export):
    assert (await export)["verlauf"] == {"aufgezeichnet": False}


PUMPE = f"{SERIENNUMMER}-0-2-2-0-pufferladepumpe"


def _mit_aufzeichnung(hass, monkeypatch, abfrage):
    """Recorder ersetzen: `abfrage` liefert die Zustände, die Abfrage läuft im Executor."""
    from homeassistant.components import recorder
    from homeassistant.components.recorder import history

    monkeypatch.setattr(history, "get_significant_states", abfrage)
    instanz = SimpleNamespace(async_add_executor_job=hass.async_add_executor_job)
    monkeypatch.setattr(recorder, "get_instance", lambda _hass: instanz)
    hass.config.components.add("recorder")


def _eintrag_mit_pumpe(hass):
    """Eine Anlage mit Pufferladepumpe: Beschreibung, registrierte Entität und Eintrag."""
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    konfig = MockConfigEntry(domain="heatnexus", entry_id="eintrag1", data={}, options={})
    konfig.add_to_hass(hass)
    registrierung = er.async_get(hass)
    pumpe = registrierung.async_get_or_create(
        "binary_sensor", "heatnexus", PUMPE, config_entry=konfig
    )
    # Gleiche Kennung in einem anderen Bereich: gehört nicht zum Datenpunkt.
    registrierung.async_get_or_create("sensor", "heatnexus", PUMPE, config_entry=konfig)
    koordinator = _coordinator()
    koordinator.data["devices"].append(
        {"id": PUMPE, "type": "binary_sensor", "name": "Pufferladepumpe", "oid": "/1/60/0/2/2/0"}
    )
    eintrag = SimpleNamespace(
        entry_id="eintrag1",
        version=1,
        subentries={},
        options={},
        runtime_data={"name": "HeatNexus", "coordinators": {ADRESSE: koordinator}},
    )
    return eintrag, pumpe.entity_id


async def test_der_verlauf_nennt_jeden_wechsel_einer_pumpe(diagnostics, hass, monkeypatch):
    """Die Kennung trägt die Seriennummer; auch im Verlauf steht nur der Platzhalter."""
    from homeassistant.core import State
    from homeassistant.util import dt as dt_util

    eintrag, entity_id = _eintrag_mit_pumpe(hass)
    jetzt = dt_util.utcnow()
    zustaende = [
        State(entity_id, "off", last_changed=jetzt - timedelta(hours=2)),
        State(entity_id, "on", last_changed=jetzt - timedelta(hours=1)),
    ]
    gefragt = []

    def abfrage(_hass, _von, _bis, kennungen, **_):
        gefragt.extend(kennungen)
        return {entity_id: zustaende}

    _mit_aufzeichnung(hass, monkeypatch, abfrage)
    verlauf = (await diagnostics.async_get_config_entry_diagnostics(hass, eintrag))["verlauf"]

    assert gefragt == [entity_id]
    ((kennung, eintrag_verlauf),) = verlauf["entitaeten"].items()
    assert SERIENNUMMER not in kennung
    assert eintrag_verlauf["name"] == "Pufferladepumpe"
    assert [wert for _, wert in eintrag_verlauf["werte"]] == ["off", "on"]


async def test_ein_fehler_der_aufzeichnung_laesst_den_export_stehen(diagnostics, hass, monkeypatch):
    eintrag, _ = _eintrag_mit_pumpe(hass)

    def abfrage(*_args, **_kwargs):
        raise RuntimeError("Datenbank gesperrt")

    _mit_aufzeichnung(hass, monkeypatch, abfrage)
    daten = await diagnostics.async_get_config_entry_diagnostics(hass, eintrag)

    assert daten["verlauf"] == {"aufgezeichnet": True, "fehler": "RuntimeError"}
    assert daten["anlagen"]["anlage_1"]["werte"]


async def test_der_export_nennt_die_aufnahmen_der_eigenen_anlage(diagnostics, hass):
    from custom_components.heatnexus.befund.laufzeit import SCHLUESSEL

    eigene, fremde = _coordinator(), _coordinator()
    aufnahme = {"zeit": "2026-12-22T12:00:00", "werte": {"/1/60/0/0/7/0": {"wert": MAC}}}
    hass.data[SCHLUESSEL] = SimpleNamespace(
        sammler={
            "a": SimpleNamespace(
                coordinator=fremde, archiv=SimpleNamespace(momentaufnahmen={"61": []})
            ),
            "b": SimpleNamespace(
                coordinator=eigene, archiv=SimpleNamespace(momentaufnahmen={"60": [aufnahme]})
            ),
        }
    )
    eintrag = SimpleNamespace(
        entry_id="eintrag1",
        version=1,
        subentries={},
        options={},
        runtime_data={"name": "HeatNexus", "fassung": "1", "coordinators": {ADRESSE: eigene}},
    )
    daten = await diagnostics.async_get_config_entry_diagnostics(hass, eintrag)
    aufnahmen = daten["anlagen"]["anlage_1"]["momentaufnahmen"]
    assert list(aufnahmen) == ["60"]
    # Die Schwärzung des Exports gilt auch hier.
    assert aufnahmen["60"][0]["werte"]["/1/60/0/0/7/0"]["wert"] == "<mac>"
