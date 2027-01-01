"""Strompreis des Hauses: Eintragen im Panel, Folge des Speicherns und Vorschlag für den Energy Pilot."""

from __future__ import annotations

from copy import deepcopy

import pytest

from .conftest import requires_ha
from .test_einstellungen_befehle import (
    HOST,
    PLUS,
    _dialog,
    _eintrag,
    _je_kennung,
    _lesen,
    _speichern,
)

pytestmark = requires_ha()

WAERMEPUMPE = "aerowin-deluxe"
ENTITAET = {
    "strompreis_art": "entitaet",
    "strompreis_entitaet": "sensor.boerse",
    "strompreis_zuschlag": 15.5,
    "strompreis_steuer": 20,
}


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


async def test_die_felder_stehen_im_eigenen_bereich_und_nennen_ihre_bedingung(hass, hass_ws_client):
    await _eintrag(hass, WAERMEPUMPE)
    felder = _je_kennung((await _lesen(hass, hass_ws_client))["alle"])
    preis = {k: f for k, f in felder.items() if f["bereich"] == "strompreis"}

    assert list(preis) == [
        "strompreis_art",
        "strompreis_fest",
        "strompreis_entitaet",
        "strompreis_liefert",
        "strompreis_zuschlag",
        "strompreis_steuer",
    ]
    assert [a["wert"] for a in preis["strompreis_art"]["auswahl"]] == ["fest", "entitaet"]
    assert preis["strompreis_fest"]["wert"] is None
    assert preis["strompreis_fest"]["nur_bei"] == {"strompreis_art": "fest"}
    assert preis["strompreis_steuer"]["nur_bei"] == {
        "strompreis_art": "entitaet",
        "strompreis_liefert": "marktpreis",
    }
    assert preis["strompreis_entitaet"]["stand"]["faktoren"]["€/mwh"] == 0.1


@pytest.mark.parametrize(
    ("waehrung", "einheit"),
    [("EUR", "ct/kWh"), ("SEK", "öre/kWh"), ("CHF", "Rp./kWh"), ("PLN", "PLN-ct/kWh")],
)
async def test_die_preisfelder_nennen_die_waehrung_von_home_assistant(
    hass, hass_ws_client, waehrung, einheit
):
    hass.config.currency = waehrung
    await _eintrag(hass, WAERMEPUMPE)
    felder = _je_kennung((await _lesen(hass, hass_ws_client))["alle"])
    for kennung in ("strompreis_fest", "strompreis_zuschlag"):
        assert felder[kennung]["grenzen"]["einheit"] == einheit
    teiler = felder["strompreis_entitaet"]["stand"]["faktoren"]
    assert [teiler[e] for e in (einheit.lower(), f"{waehrung}/mwh".lower())] == [1.0, 0.1]


@pytest.mark.parametrize("eingetragen", [False, True])
async def test_ohne_waermepumpe_fehlt_der_strompreis_solange_keiner_eingetragen_ist(
    hass, hass_ws_client, eingetragen
):
    eintrag = await _eintrag(hass, PLUS)
    if eingetragen:
        hass.config_entries.async_update_entry(
            eintrag, options={**eintrag.options, "strompreis_fest": 30.0}
        )
        await hass.async_block_till_done()

    felder = (await _lesen(hass, hass_ws_client))["alle"]
    assert ("strompreis" in {f["bereich"] for f in felder}) is eingetragen


@pytest.mark.parametrize("eingabe", [{"strompreis_fest": 34.5}, ENTITAET])
async def test_speichern_wirkt_sofort_und_laesst_den_energy_pilot_stehen(
    hass, hass_ws_client, eingabe
):
    eintrag = await _eintrag(hass, WAERMEPUMPE, stromtarif=True, stromtarif_quelle="sensor.markt")
    # Das erste Speichern schreibt Intervall und Sprache aus und lädt deshalb einmal neu.
    await _speichern(hass, hass_ws_client, eintrag, alle={"hilfe": False})
    vorher = deepcopy(eintrag.options[HOST])

    antwort = await _speichern(hass, hass_ws_client, eintrag, alle=eingabe)

    assert antwort["success"], antwort
    assert antwort["result"]["folge"] == "sofort"
    assert {k: eintrag.options.get(k) for k in eingabe} == eingabe
    assert eintrag.options[HOST] == vorher


async def test_leeren_nimmt_den_preis_zurueck(hass, hass_ws_client):
    eintrag = await _eintrag(hass, WAERMEPUMPE)
    await _speichern(hass, hass_ws_client, eintrag, alle={"strompreis_fest": 34.5})
    await _speichern(hass, hass_ws_client, eintrag, alle={"strompreis_fest": None})

    assert not [k for k in eintrag.options if k.startswith("strompreis")]


@pytest.mark.parametrize(
    "eingabe",
    [{"strompreis_fest": 0}, {"strompreis_steuer": 120}, {"strompreis_entitaet": "light.flur"}],
)
async def test_eine_unpassende_eingabe_wird_abgewiesen(hass, hass_ws_client, eingabe):
    eintrag = await _eintrag(hass, WAERMEPUMPE)
    antwort = await _speichern(hass, hass_ws_client, eintrag, alle=eingabe)

    assert antwort["error"]["code"] == "wert_ungueltig"
    assert antwort["error"]["message"] == next(iter(eingabe))


async def test_der_dialog_speichert_dasselbe(hass, hass_ws_client):
    eintrag = await _eintrag(hass, WAERMEPUMPE)
    vorher = deepcopy(dict(eintrag.options))
    await _dialog(hass, eintrag, "allgemein", dict(ENTITAET))
    ueber_dialog = dict(eintrag.options)
    hass.config_entries.async_update_entry(eintrag, options=vorher)
    await _speichern(hass, hass_ws_client, eintrag, alle=ENTITAET)

    assert dict(eintrag.options) == ueber_dialog


@pytest.mark.parametrize(
    ("attribute", "stand"),
    [({"data": [{"start_time": "x"}]}, {"vorschlag": "sensor.boerse"}), ({}, None)],
)
async def test_der_energy_pilot_bekommt_nur_eine_quelle_mit_tagesliste_vorgeschlagen(
    hass, hass_ws_client, attribute, stand
):
    eintrag = await _eintrag(hass, WAERMEPUMPE)
    hass.states.async_set("sensor.boerse", "8.1", attribute)
    await _speichern(hass, hass_ws_client, eintrag, alle=ENTITAET)
    steuerung = (await _lesen(hass, hass_ws_client))["steuerungen"][0]
    quelle = _je_kennung(steuerung["felder"])["stromtarif_quelle"]

    assert quelle["stand"] == stand
    assert quelle["wert"] is None
