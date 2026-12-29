"""Einzelne Fach- und Herstellerparameter: die Liste ohne Anfrage und die Prüfung einer Adresse."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest

from . import anlagenkatalog
from .anlagenkatalog import FEHLT, HOST, erkennen
from .conftest import requires_ha
from .test_ebene_auf_zeit import AUSWAHL, BETREIBER, HYSTERESE, KESSEL, WERK

pytestmark = requires_ha()

TOUCH = "biowin-1415-touch2"
PLUS = "biowin-1415-puffer"
OHNE_INVALID = ({"code": 409, "message": "Conflict", "reason": "busy"}, 409)


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


@pytest.fixture
def aufbau(hass, hass_ws_client, monkeypatch):
    """Eine geladene Steuerung aus dem Katalog; zurück kommt, was die Tests daran brauchen."""
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.einstellungen_befehle import async_register_einstellungen

    monkeypatch.setitem(
        anlagenkatalog.UMFAENGE, "alltag", {"levels": ["info", "operate", "service"]}
    )
    monkeypatch.setitem(
        anlagenkatalog.UMFAENGE, "nur_gelesen", {"levels": ["info", "operate", "service", "oem"]}
    )

    async def _bauen(name: str = TOUCH, umfang: str = "betreiber", gemerkt: tuple[str, ...] = ()):
        client, spiel, _ = await erkennen(name, umfang)
        eintrag = MockConfigEntry(
            domain=DOMAIN,
            data={"systems": [{"host": HOST, "label": "Haus", "password": "x"}]},
            options={HOST: {"aufgenommen": [client._kennung(oid) for oid in gemerkt]}},
        )
        eintrag.add_to_hass(hass)
        eintrag.mock_state(hass, ConfigEntryState.LOADED)
        koordinator = SimpleNamespace(client=client, last_update_success=True)
        eintrag.runtime_data = {"coordinators": {HOST: koordinator}, "einlesen_offen": set()}
        async_register_einstellungen(hass)
        spiel.anfragen.clear()

        async def rufen(befehl: str = "", token: str | None = None, **daten) -> dict:
            ws = await hass_ws_client(hass, *([token] if token else []))
            ziel = {"entry_id": eintrag.entry_id, "adresse": HOST, **daten}
            await ws.send_json({"id": 5, "type": f"heatnexus/einstellungen/werte{befehl}", **ziel})
            return await ws.receive_json()

        async def wert(oid: str) -> dict:
            antwort = await rufen()
            assert antwort["success"], antwort
            return _je_oid(antwort["result"])[oid]

        return SimpleNamespace(
            client=client, spiel=spiel, eintrag=eintrag, rufen=rufen, wert=wert, hass=hass
        )

    return _bauen


def _je_oid(ergebnis: dict) -> dict[str, dict]:
    return {w["oid"]: w for geraet in ergebnis["geraete"] for w in geraet["werte"]}


def _entitaet(anlage, oid: str, **felder):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    return er.async_get(anlage.hass).async_get_or_create(
        "sensor", DOMAIN, anlage.client._kennung(oid), config_entry=anlage.eintrag, **felder
    )


def _abschalten(anlage, entitaet, von) -> None:
    from homeassistant.helpers import entity_registry as er

    er.async_get(anlage.hass).async_update_entity(entitaet.entity_id, disabled_by=von)


@pytest.mark.parametrize("name", [TOUCH, PLUS, "duowin"])
async def test_die_liste_fuehrt_je_funktion_genau_die_fachwerte_und_fragt_nichts(aufbau, name):
    from custom_components.heatnexus.client.gemeinsam import EBENENFOLGE
    from custom_components.heatnexus.const import FCT_ENTITY_MAP
    from custom_components.heatnexus.device_db import get_layers

    anlage = await aufbau(name, "alles")
    anlage.client._struktur = None
    antwort = await anlage.rufen()
    assert antwort["success"], antwort

    erwartet, tasten = {}, set()
    for praefix, funktion in anlage.spiel.funktionen.items():
        if not any((d.get("oid") or "").startswith(f"{praefix}/") for d in anlage.client.devices):
            continue
        frei: set[str] = set()
        for liste, ebene in EBENENFOLGE:
            adressen = set((get_layers(funktion["fct_type"]) or {}).get(liste, []))
            if ebene in ("service", "oem"):
                erwartet |= {f"{praefix}/{a}/0": ebene for a in adressen - frei}
            frei |= adressen
        for definition in FCT_ENTITY_MAP.get(funktion["fct_type"], []):
            if definition["platform"] == "button":
                tasten.add(f"{praefix}{definition['oid']}")
    geliefert = {oid: w["ebene"] for oid, w in _je_oid(antwort["result"]).items()}
    assert geliefert.items() <= erwartet.items()
    assert erwartet.keys() - geliefert.keys() <= tasten
    assert geliefert and all(g["werte"] for g in antwort["result"]["geraete"])
    assert anlage.spiel.anfragen == []
    assert antwort["result"]["touch"] is anlage.client.ist_touch


async def test_lon_werte_ergeben_kein_zweites_geraet(aufbau):
    """Sie liegen an der Funktion 32 des Knotens und gehören zum Gerät der Hauptfunktion."""
    anlage = await aufbau()
    vorher = (await anlage.rufen())["result"]["geraete"]
    kessel = next(
        d
        for d in anlage.client.devices
        if d.get("device_id") == anlage.client._geraetekennung(KESSEL) and d.get("oid")
    )
    knoten = KESSEL.rsplit("/", 1)[0]
    anlage.client.devices.append(kessel | {"id": "lon-wert", "oid": f"{knoten}/32/0/26/0"})
    assert (await anlage.rufen())["result"]["geraete"] == vorher


async def test_ein_wert_nennt_name_bereich_kosten_und_das_geraet_seinen_namen(aufbau):
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.const import DOMAIN

    anlage = await aufbau()
    register = dr.async_get(anlage.hass)
    geraet = register.async_get_or_create(
        config_entry_id=anlage.eintrag.entry_id,
        identifiers={(DOMAIN, anlage.client._geraetekennung(KESSEL))},
        name="Kessel",
    )
    antwort = await anlage.rufen()
    assert antwort["result"]["geraete"][0]["name"] == "Kessel"
    register.async_update_device(geraet.id, name_by_user="Mein Kessel")
    ergebnis = (await anlage.rufen())["result"]
    assert "Mein Kessel" in {g["name"] for g in ergebnis["geraete"]}

    wert = _je_oid(ergebnis)[WERK]
    assert wert.keys() == {
        "oid",
        "name",
        "bereich",
        "ebene",
        "zustand",
        "von_hand_aus",
        "gemerkt",
        "bleibt",
        "grundbestand",
        "vorhanden",
        "kosten",
    }
    assert wert["name"] and wert["ebene"] == "oem" and wert["kosten"] > 0
    assert BETREIBER not in _je_oid(ergebnis)


async def test_der_zustand_folgt_der_entitaet(aufbau):
    from homeassistant.helpers.entity_registry import RegistryEntryDisabler

    anlage = await aufbau(gemerkt=(WERK,))
    ohne = await anlage.wert(HYSTERESE)
    assert (ohne["zustand"], ohne["gemerkt"], ohne["bleibt"]) == ("ohne", False, False)
    wartet = await anlage.wert(WERK)
    assert (wartet["zustand"], wartet["kosten"], wartet["bleibt"]) == ("wartet", None, True)

    entitaet = _entitaet(anlage, WERK)
    an = await anlage.wert(WERK)
    assert (an["zustand"], an["kosten"], an["bleibt"]) == ("an", None, True)
    _abschalten(anlage, entitaet, RegistryEntryDisabler.USER)
    aus = await anlage.wert(WERK)
    assert (aus["zustand"], aus["gemerkt"], aus["bleibt"]) == ("aus", True, False)
    assert (an["von_hand_aus"], aus["von_hand_aus"]) == (False, True)

    von_hand = _entitaet(anlage, HYSTERESE, disabled_by=RegistryEntryDisabler.INTEGRATION)
    ab_werk = await anlage.wert(HYSTERESE)
    assert (ab_werk["zustand"], ab_werk["von_hand_aus"]) == ("aus", False)
    _abschalten(anlage, von_hand, None)
    assert (await anlage.wert(HYSTERESE))["zustand"] == "an"


@pytest.mark.parametrize(
    ("umfang", "oid", "gemerkt", "bleibt"),
    [
        ("alles", HYSTERESE, (), False),
        ("alles", HYSTERESE, (HYSTERESE,), True),
        ("alles", WERK, (WERK,), True),
        ("alles", WERK, (), False),
        # Ab Werk aus, also von Hand eingeschaltet.
        ("alltag", HYSTERESE, (), True),
        ("nur_gelesen", WERK, (), True),
    ],
)
async def test_was_ohne_sofort_aktivieren_an_bleibt(aufbau, umfang, oid, gemerkt, bleibt):
    anlage = await aufbau(umfang=umfang, gemerkt=gemerkt)
    _entitaet(anlage, oid)
    wert = await anlage.wert(oid)
    assert (wert["zustand"], wert["grundbestand"], wert["bleibt"]) == ("an", False, bleibt)


async def test_der_grundbestand_bleibt_an(aufbau, monkeypatch):
    from custom_components.heatnexus.const import FCT_ENTITY_MAP

    fest = {"oid": HYSTERESE.removeprefix(KESSEL), "name": "Fest", "platform": "number"}
    monkeypatch.setitem(FCT_ENTITY_MAP, 9, [*FCT_ENTITY_MAP[9], fest])
    anlage = await aufbau(umfang="alles")
    _entitaet(anlage, HYSTERESE)
    wert = await anlage.wert(HYSTERESE)
    assert wert["grundbestand"] and wert["bleibt"]


async def test_taste_ohne_freigabe_fehlt_und_laesst_sich_nicht_pruefen(aufbau, monkeypatch):
    from custom_components.heatnexus.const import FCT_ENTITY_MAP

    taste = {"oid": AUSWAHL.removeprefix(KESSEL), "name": "Taste", "platform": "button"}
    monkeypatch.setitem(FCT_ENTITY_MAP, 9, [*FCT_ENTITY_MAP[9], taste])
    anlage = await aufbau()
    assert AUSWAHL not in _je_oid((await anlage.rufen())["result"])
    assert (await anlage.rufen("/pruefen", oid=AUSWAHL))["error"]["code"] == "wert_unbekannt"
    anlage.client.writable_advanced = True
    assert AUSWAHL in _je_oid((await anlage.rufen())["result"])


async def test_vorhanden_folgt_der_erkennung(aufbau):
    anlage = await aufbau(umfang="alltag")
    assert (await anlage.wert(HYSTERESE))["vorhanden"] is True
    assert (await anlage.wert(WERK))["vorhanden"] is None
    anlage.client.aufgenommen_geprueft = frozenset({anlage.client._kennung(WERK)})
    assert (await anlage.wert(WERK))["vorhanden"] is False

    antwort = await anlage.rufen("/pruefen", oid=HYSTERESE)
    assert antwort["result"] == {"vorhanden": True}
    assert anlage.spiel.anfragen == [], "mit Beschreibung ist nichts zu fragen"


@pytest.mark.parametrize(
    ("einzel", "vorhanden"),
    [
        (None, True),
        # Die Anlage antwortet, die Erkennung legt ohne Wert aber nichts an.
        (({"OID": WERK, "writeProt": True, "typeId": 1}, 200), False),
        ((None, 404), False),
        (FEHLT, False),
        (OHNE_INVALID, None),
        ((None, 500), None),
        ((None, 0), None),
    ],
)
async def test_pruefen_fragt_eine_adresse_und_aendert_nichts(aufbau, einzel, vorhanden):
    anlage = await aufbau()
    client, spiel = anlage.client, anlage.spiel
    if einzel is not None:
        spiel.einzel[WERK] = einzel

    def stand() -> dict:
        return deepcopy(
            {
                "erkennung": client.export_discovery(),
                "devices": client.devices,
                "oids": client.oids,
                "poll_oids": client.poll_oids,
                "abrufplan": client.abrufplan,
                "aufgenommen": client.aufgenommen,
                "geprueft": client.aufgenommen_geprueft,
                "menu_meta": client.menu_meta,
                "optionen": dict(anlage.eintrag.options),
            }
        )

    vorher = stand()
    antwort = await anlage.rufen("/pruefen", oid=WERK)
    assert antwort["result"] == {"vorhanden": vorhanden}
    assert spiel.anfragen and {pfad.rsplit("/api/1.0/")[-1] for pfad, _ in spiel.anfragen} <= {
        f"lookup{WERK}",
        f"datapoint{WERK}",
    }
    assert stand() == vorher


async def test_ohne_antwort_endet_die_pruefung_nach_ihrer_frist(aufbau, monkeypatch):
    from custom_components.heatnexus import einzelwerte

    anlage = await aufbau()

    async def _schweigt(url, semaphore=None):
        await asyncio.Event().wait()

    anlage.client._get = _schweigt
    monkeypatch.setattr(einzelwerte, "PRUEFEN_MAX_S", 0.01)
    assert (await anlage.rufen("/pruefen", oid=WERK))["result"] == {"vorhanden": None}


async def test_die_pruefung_sagt_dasselbe_wie_das_anlegen(aufbau):
    """Sonst bliebe ein Haken ohne Entität, oder ein vorhandener Wert wäre gesperrt."""
    anlage = await aufbau()
    client = anlage.client
    bekannt = {d["id"] for d in client.devices}
    alle = _je_oid((await anlage.rufen())["result"])
    offen = [oid for oid in alle if client._kennung(oid) not in bekannt]
    geprueft = {oid: await client.adresse_pruefen(oid) for oid in offen}

    client.aufgenommen = frozenset(client._kennung(oid) for oid in offen)
    assert await client.aufgenommene_nachlegen()
    angelegt = {d["oid"] for d in client.devices if d["id"] in client.aufgenommen}
    assert {oid for oid, da in geprueft.items() if da} == angelegt
    assert angelegt and False in geprueft.values()


@pytest.mark.parametrize("befehl", ["", "/pruefen"])
@pytest.mark.parametrize(
    ("daten", "fehler", "stelle"),
    [
        ({"entry_id": "fehlt"}, "eintrag_unbekannt", "fehlt"),
        ({"adresse": "192.0.2.99"}, "steuerung_unbekannt", "192.0.2.99"),
    ],
)
async def test_unbekannte_ziele_werden_abgewiesen(aufbau, befehl, daten, fehler, stelle):
    anlage = await aufbau()
    oid = {"oid": WERK} if befehl else {}
    antwort = await anlage.rufen(befehl, **oid, **daten)
    assert antwort["error"] == {"code": fehler, "message": stelle}


@pytest.mark.parametrize("oid", [BETREIBER, "/1/99/0/40/92/0", f"{KESSEL}/99/99/0", "quatsch"])
async def test_fremde_adressen_erreichen_die_anlage_nicht(aufbau, oid):
    anlage = await aufbau()
    antwort = await anlage.rufen("/pruefen", oid=oid)
    assert antwort["error"] == {"code": "wert_unbekannt", "message": oid}
    assert anlage.spiel.anfragen == []


@pytest.mark.parametrize("befehl", ["", "/pruefen"])
async def test_nicht_geladen_oder_beim_einlesen_gibt_es_keine_liste(aufbau, befehl):
    from homeassistant.config_entries import ConfigEntryState

    anlage = await aufbau()
    oid = {"oid": WERK} if befehl else {}
    anlage.eintrag.runtime_data["einlesen_offen"].add(HOST)
    assert (await anlage.rufen(befehl, **oid))["error"]["code"] == "liest_ein"
    anlage.eintrag.runtime_data["einlesen_offen"].clear()
    anlage.eintrag.mock_state(anlage.hass, ConfigEntryState.NOT_LOADED)
    assert (await anlage.rufen(befehl, **oid))["error"]["code"] == "nicht_geladen"


@pytest.mark.parametrize("befehl", ["", "/pruefen"])
async def test_nur_administratoren(aufbau, hass_read_only_access_token, befehl):
    anlage = await aufbau()
    oid = {"oid": WERK} if befehl else {}
    antwort = await anlage.rufen(befehl, hass_read_only_access_token, **oid)
    assert antwort["error"]["code"] == "unauthorized"
    assert anlage.spiel.anfragen == []
