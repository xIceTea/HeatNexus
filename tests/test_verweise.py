"""Gespeicherte Entitäts-IDs folgen einer Umbenennung im Entitätsregister."""

from __future__ import annotations

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


def test_automatik_nennt_nur_geaenderte_felder():
    from custom_components.heatnexus.verweise import automatik_umschreiben

    konfig = {"wetter": "weather.a", "aussen": "sensor.x", "raeume": ["sensor.x", "sensor.y"]}

    assert automatik_umschreiben(konfig, "sensor.x", "sensor.z") == {
        "aussen": "sensor.z",
        "raeume": ["sensor.z", "sensor.y"],
    }
    assert automatik_umschreiben(konfig, "sensor.q", "sensor.z") == {}


def test_auch_die_raeume_der_heizkurve_folgen():
    """Sonst gilt der umbenannte Raum der Heizkurve als nicht erreichbar, und sie steht."""
    from custom_components.heatnexus.verweise import automatik_umschreiben

    konfig = {
        "raeume": ["climate.a"],
        "heizkurve": {"aktiv": True, "raeume": ["climate.a", "climate.b"]},
    }
    assert automatik_umschreiben(konfig, "climate.a", "climate.c") == {
        "raeume": ["climate.c"],
        "heizkurve": {"raeume": ["climate.c", "climate.b"]},
    }


def test_bedingung_ohne_treffer_bleibt_unveraendert():
    from custom_components.heatnexus.verweise import bedingung_umschreiben

    regel = {"art": "differenz", "quelle": "sensor.vl", "gegen": "sensor.rl", "ein": 5.0}

    assert bedingung_umschreiben(regel, "sensor.rl", "sensor.ruecklauf") == {
        **regel,
        "gegen": "sensor.ruecklauf",
    }
    assert bedingung_umschreiben(regel, "sensor.anderes", "sensor.neu") is None


async def test_aussentemperatur_und_waermequelle_folgen(hass):
    from homeassistant.config_entries import ConfigSubentryData
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import (
        CONF_AUSSENTEMPERATUR,
        DOMAIN,
        SUBEINTRAG_QUELLE,
    )
    from custom_components.heatnexus.verweise import verweise_verfolgen

    regel = {"art": "schwelle", "quelle": "sensor.solar_vl", "ein": 40.0, "aus": 35.0}
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        options={CONF_AUSSENTEMPERATUR: "sensor.aussen"},
        subentries_data=[
            ConfigSubentryData(
                data={
                    "host": "192.0.2.10",
                    "id": "q1",
                    "art": "solar",
                    "vorlauf": "sensor.solar_vl",
                    "bedingung": regel,
                },
                subentry_type=SUBEINTRAG_QUELLE,
                title="Solar",
                unique_id=None,
            )
        ],
    )
    eintrag.add_to_hass(hass)
    verweise_verfolgen(hass)
    register = er.async_get(hass)
    aussen = register.async_get_or_create("sensor", "test", "aussen", suggested_object_id="aussen")
    solar = register.async_get_or_create(
        "sensor", "test", "solar_vl", suggested_object_id="solar_vl"
    )

    register.async_update_entity(aussen.entity_id, new_entity_id="sensor.garten")
    register.async_update_entity(solar.entity_id, new_entity_id="sensor.kollektor")
    await hass.async_block_till_done()

    assert eintrag.options[CONF_AUSSENTEMPERATUR] == "sensor.garten"
    (sub,) = eintrag.subentries.values()
    assert sub.data["bedingung"] == {**regel, "quelle": "sensor.kollektor"}
    assert sub.data["vorlauf"] == "sensor.kollektor"


async def test_aenderungen_waehrend_des_neuladens_laden_nicht_noch_einmal(hass):
    import asyncio
    from unittest.mock import patch

    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import _async_options_updated
    from custom_components.heatnexus.const import CONF_AUSSENTEMPERATUR, DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, options={CONF_AUSSENTEMPERATUR: "sensor.neu"})
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"optionen": {CONF_AUSSENTEMPERATUR: "sensor.alt"}}
    freigabe = asyncio.Event()
    aufrufe: list[str] = []

    async def neu_laden(entry_id: str) -> bool:
        aufrufe.append(entry_id)
        await freigabe.wait()
        return True

    with patch.object(hass.config_entries, "async_reload", neu_laden):
        laeufe = [hass.async_create_task(_async_options_updated(hass, eintrag)) for _ in range(2)]
        await asyncio.sleep(0)
        freigabe.set()
        await asyncio.gather(*laeufe)

    assert aufrufe == [eintrag.entry_id]
    assert "neuladen" not in eintrag.runtime_data


async def test_ungueltige_automatik_haelt_die_uebrigen_nicht_auf(hass):
    from unittest.mock import patch

    from custom_components.heatnexus import verweise

    class Verwaltung:
        def __init__(self) -> None:
            self.eingestellt: list[str] = []

        async def laden(self) -> None:
            return None

        def konfigurationen(self):
            return [("hk1", {"aussen": "sensor.x"}), ("hk2", {"aussen": "sensor.x"})]

        async def umschreiben(self, device_id: str, aendern) -> bool:
            if device_id == "hk1":
                raise ValueError("Raumfühler und Wetter-Entität sind nötig.")
            self.eingestellt.append(device_id)
            return bool(aendern({"aussen": "sensor.x"}))

    verwaltung = Verwaltung()
    with patch.object(verweise, "verwaltung_holen", return_value=verwaltung):
        await verweise.verweise_umschreiben(hass, "sensor.x", "sensor.y")

    assert verwaltung.eingestellt == ["hk2"]


def test_preis_entitaet_des_stromtarifs_folgt_je_anlage():
    from custom_components.heatnexus.verweise import anlagenoptionen_umschreiben

    optionen = {
        "192.0.2.10": {"stromtarif": True, "stromtarif_quelle": "sensor.preis"},
        "192.0.2.11": {"stromtarif_quelle": "sensor.anderer"},
        "sprache": "de",
    }
    assert anlagenoptionen_umschreiben(optionen, "sensor.preis", "sensor.markt") == {
        "192.0.2.10": {"stromtarif": True, "stromtarif_quelle": "sensor.markt"}
    }
    assert anlagenoptionen_umschreiben(optionen, "sensor.x", "sensor.y") == {}


def test_noch_nicht_gespeicherte_optionen_folgen():
    from custom_components.heatnexus.verweise import optionen_nachziehen

    optionen = {
        "aussentemperatur": "sensor.a_x",
        "heizraum": "sensor.fremd",
        "sprache": "de",
        "192.0.2.10": {"wp_stromzaehler": "sensor.a_b_x", "modbus": True},
    }
    # Eine neue ID kann einer anderen alten gleichen; jeder Verweis rückt nur einmal weiter.
    optionen_nachziehen(optionen, {"sensor.a_b_x": "sensor.a_b_b_x", "sensor.a_x": "sensor.a_b_x"})

    assert optionen == {
        "aussentemperatur": "sensor.a_b_x",
        "heizraum": "sensor.fremd",
        "sprache": "de",
        "192.0.2.10": {"wp_stromzaehler": "sensor.a_b_b_x", "modbus": True},
    }


async def test_umbenannte_preis_entitaet_landet_in_den_optionen(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.verweise import verweise_umschreiben

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        options={"192.0.2.10": {"stromtarif": True, "stromtarif_quelle": "sensor.preis"}},
    )
    eintrag.add_to_hass(hass)
    await verweise_umschreiben(hass, "sensor.preis", "sensor.markt")
    assert eintrag.options["192.0.2.10"]["stromtarif_quelle"] == "sensor.markt"


@pytest.mark.parametrize(
    "feld", ["aussentemperatur", "heizraum", "strompreis_entitaet", "pelletpreis_entitaet"]
)
async def test_umbenannte_entitaet_unter_allgemein_folgt(hass, feld):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.verweise import verweise_umschreiben

    eintrag = MockConfigEntry(domain=DOMAIN, options={feld: "sensor.alt", "sprache": "de"})
    eintrag.add_to_hass(hass)
    await verweise_umschreiben(hass, "sensor.alt", "sensor.neu")
    assert eintrag.options == {feld: "sensor.neu", "sprache": "de"}
