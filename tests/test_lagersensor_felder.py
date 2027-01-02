"""Eigene Sensoren am Lager zuordnen: Felder im Dialog und im Panel, Prüfung, Speichern ohne Neuladen."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from . import test_einstellungen_befehle as _e
from .conftest import requires_ha

pytestmark = requires_ha()

HOST, ZWEITER, PLUS = _e.HOST, _e.ZWEITER, _e.PLUS
MIN, LAGER = "binary_sensor.min", "sensor.lager"


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return


def _gespeichert(eintrag, host: str = HOST):
    return eintrag.options[host].get("lagersensoren")


async def _setzen(hass, hass_ws_client, eintrag, host: str = HOST, **werte):
    return await _e._speichern(hass, hass_ws_client, eintrag, steuerungen={host: werte})


async def test_speichern_wirkt_sofort_und_liest_nichts_neu_ein(hass, hass_ws_client):
    from custom_components.heatnexus import aenderungsfolge

    eintrag = await _e._eintrag(hass, PLUS)
    vorher = dict(eintrag.options)
    werte = {"lager_min": MIN, "lager_min_sinn": "aus", "lager_min_bestand": 0.8}
    antwort = await _setzen(hass, hass_ws_client, eintrag, **werte)

    assert antwort["result"]["folge"] == "sofort"
    [zuordnung] = _gespeichert(eintrag).values()
    assert zuordnung == {"min": MIN, "min_sinn": "aus", "min_bestand": 0.8}
    anlagen = eintrag.runtime_data["coordinators"]
    art = aenderungsfolge.aenderungsart(
        *(
            aenderungsfolge.abrufvorgaben_ergaenzen(dict(o), anlagen)
            for o in (vorher, eintrag.options)
        )
    )
    assert art == aenderungsfolge.LAGERSENSOR

    await _setzen(hass, hass_ws_client, eintrag, zeitwerte=True)
    assert _gespeichert(eintrag)
    # Ein geleertes Feld nimmt die Zuordnung zurück.
    await _setzen(hass, hass_ws_client, eintrag, lager_min=None)
    assert _gespeichert(eintrag) is None


async def test_der_dialog_speichert_dasselbe_und_meldet_fehler_am_feld(hass):
    eintrag = await _e._eintrag(hass, PLUS)
    ergebnis = await _e._dialog(hass, eintrag, "anlage_0", {"label": "Haus 1", "lager_min": MIN})
    assert ergebnis["errors"] == {"lager_min_bestand": "lagersensor_bestand"}
    assert _gespeichert(eintrag) is None

    eingabe = {"label": "Haus 1", "lager_min": MIN, "lager_min_bestand": 0.8}
    await hass.config_entries.options.async_configure(ergebnis["flow_id"], eingabe)
    [zuordnung] = _gespeichert(eintrag).values()
    assert zuordnung == {"min": MIN, "min_sinn": "an", "min_bestand": 0.8}


@pytest.mark.parametrize(
    ("einheit", "werte", "fehler", "feld"),
    [
        ("%", {"lager_messwert": LAGER}, "lagersensor_voll", "lager_voll"),
        ("%", {"lager_messwert": LAGER, "lager_voll": 6}, None, None),
        ("t", {"lager_messwert": LAGER}, None, None),
        ("cm", {"lager_messwert": LAGER}, "lagersensor_einheit", "lager_messwert"),
        (None, {"lager_max": MIN}, "lagersensor_voll", "lager_voll"),
        (None, {"lager_min": MIN}, "lagersensor_bestand", "lager_min_bestand"),
        (
            None,
            {
                "lager_min": MIN,
                "lager_min_bestand": 7,
                "lager_max": "input_boolean.x",
                "lager_voll": 6,
            },
            "lagersensor_bestand",
            "lager_min_bestand",
        ),
        (
            None,
            {"lager_min": MIN, "lager_min_bestand": 1, "lager_max": MIN, "lager_voll": 6},
            "lagersensor_doppelt",
            "lager_min",
        ),
    ],
)
async def test_was_nicht_passt_wird_am_feld_abgelehnt(
    hass, hass_ws_client, einheit, werte, fehler, feld
):
    if einheit:
        hass.states.async_set(LAGER, "50", {"unit_of_measurement": einheit})
    eintrag = await _e._eintrag(hass, PLUS)
    antwort = await _setzen(hass, hass_ws_client, eintrag, **werte)
    assert antwort["success"] is (fehler is None)
    if fehler:
        assert (antwort["error"]["code"], antwort["error"]["message"]) == (fehler, feld)
        assert _gespeichert(eintrag) is None


async def test_ein_wert_von_heatnexus_ist_kein_messwert(hass, hass_ws_client):
    """Der gerechnete Vorrat als Messwert hielte sich selbst fest."""
    from homeassistant.helpers import entity_registry as er

    eintrag = await _e._eintrag(hass, PLUS)
    eigener = er.async_get(hass).async_get_or_create("number", "heatnexus", "SN-vorrat")
    hass.states.async_set(eigener.entity_id, "2.5", {"unit_of_measurement": "t"})
    antwort = await _setzen(hass, hass_ws_client, eintrag, lager_messwert=eigener.entity_id)
    fehler = antwort["error"]
    assert (fehler["code"], fehler["message"]) == ("lagersensor_eigener", "lager_messwert")


async def test_prozent_braucht_den_vollen_bestand_auch_ohne_wert(hass, hass_ws_client):
    eintrag = await _e._eintrag(hass, PLUS)
    hass.states.async_set(LAGER, "unavailable", {"unit_of_measurement": "%"})
    antwort = await _setzen(hass, hass_ws_client, eintrag, lager_messwert=LAGER)
    assert antwort["error"]["code"] == "lagersensor_voll"


async def test_dieselbe_entitaet_an_zwei_kesseln_wird_abgelehnt(hass, hass_ws_client):
    eintrag = await _e._eintrag(hass, PLUS, PLUS)
    werte = {"lager_min": MIN, "lager_min_bestand": 0.8}
    assert (await _setzen(hass, hass_ws_client, eintrag, **werte))["success"]
    antwort = await _setzen(hass, hass_ws_client, eintrag, ZWEITER, **werte)
    assert antwort["error"]["code"] == "lagersensor_doppelt"


async def test_ohne_geladene_anlage_bleibt_die_zuordnung(hass, hass_ws_client):
    zuordnung = {"/1/60/0": {"min": MIN, "min_sinn": "an", "min_bestand": 0.8}}
    eintrag = await _e._eintrag(hass, PLUS, geladen=False, lagersensoren=zuordnung)
    antwort = await _setzen(hass, hass_ws_client, eintrag, zeitwerte=True)
    assert antwort["success"]
    assert _gespeichert(eintrag) == zuordnung


def test_zwei_kessel_haben_eigene_felder():
    from custom_components.heatnexus import lagersensor_felder as lf

    kessel = {"/1/15/0": "pellets", "/1/60/0": "hackgut"}
    schema = {str(m): p for m, p in lf.felder(kessel, {}).items()}
    assert len(schema) == 14
    assert schema["lager_voll"].config["unit_of_measurement"] == "t"
    assert schema["lager_voll_2"].config["unit_of_measurement"] == "Srm"

    neu: dict = {}
    eingabe = {"lager_messwert_2": LAGER, "lager_voll_2": 40, "lager_voll": 6}
    # Die Richtung hat im Formular immer einen Wert.
    eingabe |= {"lager_min_sinn": "an", "lager_min_sinn_2": "an"}
    lf.uebernehmen({}, neu, eingabe, list(kessel))
    assert neu == {"lagersensoren": {"/1/60/0": {"messwert": LAGER, "voll": 40.0}}}


def test_die_zuordnung_folgt_einer_umbenennung():
    from custom_components.heatnexus.verweise import (
        anlagenoptionen_umschreiben,
        optionen_nachziehen,
    )

    def optionen(entitaet):
        return {HOST: {"lagersensoren": {"/1/60/0": {"min": entitaet, "min_bestand": 0.8}}}}

    assert anlagenoptionen_umschreiben(optionen(MIN), MIN, "binary_sensor.neu") == optionen(
        "binary_sensor.neu"
    )
    assert anlagenoptionen_umschreiben(optionen(MIN), "sensor.x", "sensor.y") == {}
    offen = optionen(MIN)
    optionen_nachziehen(offen, {MIN: "binary_sensor.neu"})
    assert offen == optionen("binary_sensor.neu")


@pytest.mark.parametrize("feld", ["min", "max", "messwert"])
def test_der_volle_bestand_bleibt_bei_jedem_sensor(feld):
    from custom_components.heatnexus import lagersensor_felder as lf

    neu: dict = {}
    eingabe = {f"lager_{feld}": "sensor.x", "lager_min_sinn": "an", "lager_voll": 6}
    lf.uebernehmen({}, neu, eingabe, ["/1/60/0"])
    assert neu["lagersensoren"]["/1/60/0"]["voll"] == 6.0
    ohne: dict = {}
    lf.uebernehmen({}, ohne, {"lager_min_sinn": "an", "lager_voll": 6}, ["/1/60/0"])
    assert ohne == {}


def test_ein_beim_oeffnen_unbekannter_kessel_behaelt_seine_zuordnung():
    from custom_components.heatnexus import lagersensor_felder as lf

    gespeichert = {"lagersensoren": {"/1/60/0": {"min": MIN}, "/1/61/0": {"messwert": LAGER}}}
    neu: dict = {}
    lf.uebernehmen(gespeichert, neu, {"lager_min_sinn": "an"}, ["/1/60/0", "/1/61/0"])
    assert neu["lagersensoren"] == {"/1/61/0": {"messwert": LAGER}}


def test_ohne_meldung_gilt_der_zuletzt_gelesene_brennstoff():
    """Eine PuroWIN mit Pellets, deren Brennstoffwahl gerade fehlt: Die Felder stehen weiter in Tonnen."""
    from custom_components.heatnexus import lagersensor_felder as lf
    from custom_components.heatnexus.befund.abgasziele import ABGAS
    from custom_components.heatnexus.befund.archiv import Archiv
    from custom_components.heatnexus.befund.laufzeit import befund_holen

    kessel, adresse = "/1/60/0", "/1/60/0/38/127/0"
    beschreibung = {"oid": adresse, "prefix": kessel, "type": "sensor", "fct_type": 25}
    beschreibung |= {"device_id": "puro", "device_name": "PuroWIN"}
    geraete = [beschreibung, beschreibung | {"oid": kessel + ABGAS}]
    hass = SimpleNamespace(data={})
    anlage = SimpleNamespace(
        hass=hass, data={"devices": geraete, "oids": {adresse: None}}, client=None
    )
    assert lf.kessel_von(anlage) == {kessel: "hackgut"}
    archiv = Archiv()
    archiv.kesselwerte_setzen(kessel, {"/38/127/0": 2.0})
    befund_holen(hass).sammler["puro"] = SimpleNamespace(coordinator=anlage, archiv=archiv)

    assert lf.kessel_von(anlage) == {kessel: "pellets"}
