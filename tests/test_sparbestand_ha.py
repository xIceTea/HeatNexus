"""WebSocket-Befehle des Sparbestands: Wahl durchrechnen für alle, übernehmen nur für Administratoren."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .anlagenkatalog import HOST, erkennen
from .conftest import requires_ha

pytestmark = requires_ha()

TOUCH_2 = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}


@pytest.fixture
async def anlage(hass):
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.entity import steuerung_kennung
    from custom_components.heatnexus.sparbestand_befehle import async_register_sparbestand

    client, _, daten = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = dict(TOUCH_2)
    koordinator = SimpleNamespace(client=client, data=daten, takt=300, label="Heizhaus")
    eintrag = MockConfigEntry(domain=DOMAIN, data={}, options={HOST: {"levels": ["info"]}})
    eintrag.add_to_hass(hass)
    eintrag.mock_state(hass, ConfigEntryState.LOADED)
    eintrag.runtime_data = {"coordinators": {HOST: koordinator}}
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, steuerung_kennung(koordinator))}
    )
    async_register_sparbestand(hass)
    return SimpleNamespace(eintrag=eintrag, geraet=geraet.id, koordinator=koordinator)


async def _senden(ws, **nachricht) -> dict:
    await ws.send_json_auto_id(nachricht)
    return await ws.receive_json()


async def test_die_rechnung_nennt_heute_und_die_wahl(hass, hass_ws_client, anlage):
    ws = await hass_ws_client(hass)
    antwort = await _senden(ws, type="heatnexus/sparbestand", geraet=anlage.geraet, aus=["befund"])
    assert antwort["success"], antwort
    ergebnis = antwort["result"]
    assert ergebnis["funktionen"] == ["thermostat", "automatik", "befund", "brennstoff"]
    assert ergebnis["braucht"] == {"automatik": ["thermostat"]}
    assert ergebnis["angebot"] is True and ergebnis["touch"] is True
    assert ergebnis["gespeichert"] is None
    assert ergebnis["heute"]["aus"] == [] and ergebnis["wahl"]["aus"] == ["befund"]
    for teil in ("heute", "wahl"):
        assert set(ergebnis[teil]) == {"aus", "schongang", "standard", "abgeschaltet"}
        assert set(ergebnis[teil]["schongang"]) == {
            "anfragen_je_durchlauf",
            "abstand_s",
            "laufzeit_tage",
        }
        assert set(ergebnis[teil]["standard"]) == {"anfragen_je_durchlauf", "tage_bis_hinweis"}
    assert (
        ergebnis["wahl"]["schongang"]["anfragen_je_durchlauf"]
        < ergebnis["heute"]["schongang"]["anfragen_je_durchlauf"]
    )


async def test_ein_unbekanntes_geraet_ist_ein_fehler(hass, hass_ws_client, anlage):
    ws = await hass_ws_client(hass)
    antwort = await _senden(ws, type="heatnexus/sparbestand", geraet="gibt-es-nicht")
    assert antwort["error"]["code"] == "nicht_gefunden"
    unbekannt = await _senden(ws, type="heatnexus/sparbestand", geraet=anlage.geraet, aus=["x"])
    assert unbekannt["error"]["code"] == "invalid_format"


async def test_uebernehmen_schreibt_die_wahl_in_die_optionen(hass, hass_ws_client, anlage):
    ws = await hass_ws_client(hass)
    antwort = await _senden(
        ws, type="heatnexus/sparbestand/uebernehmen", geraet=anlage.geraet, aus=["thermostat"]
    )
    assert antwort["success"], antwort
    assert antwort["result"] == {"aus": ["thermostat"], "neuladen": True}
    assert anlage.eintrag.options[HOST] == {"levels": ["info"], "funktionen_aus": ["thermostat"]}

    gleich = await _senden(
        ws,
        type="heatnexus/sparbestand/uebernehmen",
        geraet=anlage.geraet,
        aus=["thermostat", "automatik"],
    )
    assert gleich["result"]["neuladen"] is False


@pytest.mark.parametrize(
    "info",
    [
        {"device": "MB6621", "version": "0.10.9"},
        {"device": "mb6620-TEM/MB6621", "version": "v3.3.0"},
        {},
    ],
)
async def test_ohne_angebot_wird_nichts_abgewaehlt(hass, hass_ws_client, anlage, info):
    """C3: Abwählen nur am Touch mit Software 2.x; alles wieder anwählen geht überall."""
    anlage.koordinator.client.geraeteinfo = info
    ws = await hass_ws_client(hass)
    antwort = await _senden(
        ws, type="heatnexus/sparbestand/uebernehmen", geraet=anlage.geraet, aus=["befund"]
    )
    assert antwort["error"]["code"] == "kein_angebot"
    assert "funktionen_aus" not in anlage.eintrag.options[HOST]

    leer = await _senden(ws, type="heatnexus/sparbestand/uebernehmen", geraet=anlage.geraet, aus=[])
    assert leer["success"], leer
    assert anlage.eintrag.options[HOST]["funktionen_aus"] == []


async def test_ohne_angebot_laesst_sich_einzeln_wieder_anwaehlen(hass, hass_ws_client, anlage):
    """C15: Touch getauscht; die Karte „Abruf“ wählt eine Funktion nach der anderen wieder an."""
    optionen = {HOST: {"levels": ["info"], "funktionen_aus": ["befund", "brennstoff"]}}
    hass.config_entries.async_update_entry(anlage.eintrag, options=optionen)
    anlage.koordinator.client.geraeteinfo = {"device": "MB6621", "version": "0.10.9"}
    ws = await hass_ws_client(hass)

    weniger = await _senden(
        ws, type="heatnexus/sparbestand/uebernehmen", geraet=anlage.geraet, aus=["brennstoff"]
    )
    assert weniger["success"], weniger
    assert anlage.eintrag.options[HOST]["funktionen_aus"] == ["brennstoff"]

    neu = await _senden(
        ws, type="heatnexus/sparbestand/uebernehmen", geraet=anlage.geraet, aus=["thermostat"]
    )
    assert neu["error"]["code"] == "kein_angebot"


async def test_nur_administratoren_uebernehmen(
    hass, hass_ws_client, hass_read_only_access_token, anlage
):
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    rechnen = await _senden(ws, type="heatnexus/sparbestand", geraet=anlage.geraet)
    assert rechnen["success"], rechnen
    antwort = await _senden(
        ws, type="heatnexus/sparbestand/uebernehmen", geraet=anlage.geraet, aus=["befund"]
    )
    assert antwort["error"]["code"] == "unauthorized"
    assert "funktionen_aus" not in anlage.eintrag.options[HOST]
