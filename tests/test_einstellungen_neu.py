"""Neue Einstellungen, die Karte „Erster Start“ und das Update, wie der Server sie dem Panel nennt."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest

from .conftest import requires_ha
from .test_einstellungen_befehle import (
    HOST,
    PLUS,
    TOUCH,
    ZWEITER,
    _eintrag,
    _lesen,
    _rufen,
    _speichern,
)

pytestmark = requires_ha()

# Wächst diese Zahl, steht eine neue Einstellung im Bestand und erschiene ohne gelben Punkt.
BESTAND_ANZAHL = 36


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


def _felder(eintrag: dict) -> list[dict]:
    return [*eintrag["alle"], *(f for s in eintrag["steuerungen"] for f in s["felder"])]


# Die Sensoren am Lager und der Pelletpreis kamen nach dem gelben Punkt dazu und tragen ihn, bis sie gesehen sind.
LAGER = {
    f"lager_{feld}"
    for feld in ("min", "min_sinn", "min_bestand", "max", "max_sinn", "messwert", "voll")
}
PELLETPREIS = {f"pelletpreis_{feld}" for feld in ("entitaet", "einheit", "vorlauf")}


def _neue(eintrag: dict) -> set[str]:
    return {f["kennung"] for f in _felder(eintrag) if f["neu"]}


async def _antwort(hass, hass_ws_client) -> dict:
    return (await _rufen(hass, hass_ws_client))["result"]


async def _gesehen(hass, hass_ws_client, *kennungen: str) -> dict:
    return await _rufen(hass, hass_ws_client, "/gesehen", kennungen=list(kennungen))


def _neue_option(monkeypatch) -> None:
    """Dem Schritt „Allgemein“ des Dialogs eine Option hinzufügen, wie es eine spätere Fassung täte."""
    import voluptuous as vol

    from custom_components.heatnexus import einstellungen_felder

    vorher = einstellungen_felder.allgemein_schema

    def _schema(*angaben, **weitere):
        schema, platzhalter = vorher(*angaben, **weitere)
        return schema.extend({vol.Required("brandneu", default=False): bool}), platzhalter

    monkeypatch.setattr(einstellungen_felder, "allgemein_schema", _schema)


def test_der_bestand_waechst_nicht():
    from custom_components.heatnexus.einstellungen_neu import BESTAND

    assert len(BESTAND) == BESTAND_ANZAHL


async def test_jede_einstellung_hat_eine_kennung_und_die_vorhandenen_sind_nicht_neu(
    hass, hass_ws_client
):
    await _eintrag(hass, PLUS, TOUCH)
    antwort = await _antwort(hass, hass_ws_client)
    felder = _felder(antwort["eintraege"][0])

    assert felder and all(isinstance(f["kennung"], str) and f["kennung"] for f in felder)
    # Seit dem gelben Punkt dazugekommen und deshalb neu, bis der Nutzer es gesehen hat.
    assert _neue(antwort["eintraege"][0]) == LAGER | PELLETPREIS | {"einzelwerte"}
    assert {f["kennung"] for f in felder if f["bereich"] == "lager"} == LAGER
    assert antwort["nie_geoeffnet"] is True


async def test_das_brennstofflager_erklaert_seine_felder(hass, hass_ws_client):
    """Die Seite nennt den Bereich schon; ohne Erklärung bliebe offen, was „Min“ ist."""
    await _eintrag(hass, PLUS, TOUCH)
    eintrag = (await _antwort(hass, hass_ws_client))["eintraege"][0]
    lager = [f for f in _felder(eintrag) if f["bereich"] == "lager"]
    assert lager
    assert all(f["erklaerung"] and not f["name"].startswith(("Lager:", "Storage:")) for f in lager)


async def test_eine_hinzugekommene_einstellung_ist_neu_bis_sie_gesehen_ist(
    hass, hass_ws_client, monkeypatch
):
    from custom_components.heatnexus.strompreis import OPTIONEN

    await _eintrag(hass, PLUS)
    await _gesehen(hass, hass_ws_client, *OPTIONEN, *LAGER, *PELLETPREIS, "einzelwerte")
    assert (await _antwort(hass, hass_ws_client))["nie_geoeffnet"] is False

    _neue_option(monkeypatch)
    assert _neue(await _lesen(hass, hass_ws_client)) == {"brandneu"}
    assert (await _gesehen(hass, hass_ws_client, "brandneu"))["success"]
    assert not _neue(await _lesen(hass, hass_ws_client))


async def test_gesehen_gilt_je_benutzer_und_waechst_nur(hass, hass_ws_client, hass_admin_user):
    from custom_components.heatnexus.anordnung import (
        anordnung_lesen,
        anordnung_zuruecksetzen,
        gesehene_einstellungen,
    )

    await _eintrag(hass, PLUS)
    await _gesehen(hass, hass_ws_client, "a")
    await _gesehen(hass, hass_ws_client, "b")
    await anordnung_zuruecksetzen(hass, hass_admin_user.id)

    assert await gesehene_einstellungen(hass, hass_admin_user.id) == {"a", "b"}
    assert await gesehene_einstellungen(hass, "jemand-anderes") is None
    gespeichert = (await anordnung_lesen(hass, hass_admin_user.id))["einstellungen"]
    assert gespeichert["einstellungen_gesehen"] == ["a", "b"]


async def test_gesehen_nur_fuer_administratoren(hass, hass_ws_client, hass_read_only_access_token):
    await _eintrag(hass, PLUS)
    antwort = await _rufen(
        hass, hass_ws_client, "/gesehen", hass_read_only_access_token, kennungen=["a"]
    )
    assert antwort["error"]["code"] == "unauthorized"


# --- Karte „Erster Start“ --------------------------------------------------------------


async def _erster_start(hass, hass_ws_client, *namen: str, **laufzeit):
    """Ein Eintrag aus der Einrichtung: Der Merker steht, dazu der Stand des Einlesens."""
    eintrag = await _eintrag(hass, *namen)
    hass.config_entries.async_update_entry(
        eintrag, options={**eintrag.options, "erster_start": True}
    )
    eintrag.runtime_data |= laufzeit
    return eintrag, (await _lesen(hass, hass_ws_client))["erster_start"]


@pytest.mark.parametrize(
    ("laufzeit", "erwartet"),
    [
        ({}, "offen"),
        ({"einlesen_offen": {ZWEITER}}, "wartet"),
        ({"einlesen_offen": {ZWEITER}, "ersteinlesen": {ZWEITER}}, "liest_ein"),
        ({"einlesen_offen": {ZWEITER}, "ersteinlesen": {HOST}}, "wartet"),
        ({"einlesen_offen": set(), "ersteinlesen": {HOST, ZWEITER}}, "offen"),
        (
            {
                "einlesen_offen": {ZWEITER},
                "ersteinlesen": {HOST, ZWEITER},
                "einlesen_gescheitert": {HOST},
            },
            None,
        ),
        ({"einlesen_gescheitert": {HOST}}, None),
    ],
)
async def test_die_karte_kommt_nach_dem_vollstaendigen_einlesen(
    hass, hass_ws_client, laufzeit, erwartet
):
    _, stand = await _erster_start(hass, hass_ws_client, PLUS, TOUCH, **laufzeit)
    assert stand == erwartet


async def test_eine_verstummte_steuerung_wird_nicht_mehr_eingelesen(hass, hass_ws_client):
    eintrag, stand = await _erster_start(
        hass, hass_ws_client, TOUCH, einlesen_offen={HOST}, ersteinlesen={HOST}
    )
    assert stand == "liest_ein"
    eintrag.runtime_data["coordinators"][HOST].last_update_success = False
    assert (await _lesen(hass, hass_ws_client))["erster_start"] == "wartet"


async def test_das_einlesen_nennt_das_geraet_das_es_gerade_liest(hass, hass_ws_client):
    eintrag, _ = await _erster_start(
        hass, hass_ws_client, TOUCH, einlesen_offen={HOST}, ersteinlesen={HOST}
    )
    client = eintrag.runtime_data["coordinators"][HOST].client
    client.einlesen_geraet = (2, 5)
    assert (await _lesen(hass, hass_ws_client))["einlesen"] == {"n": 2, "gesamt": 5}
    client.einlesen_geraet = None
    assert (await _lesen(hass, hass_ws_client))["einlesen"] is None


async def test_bei_zwei_steuerungen_nennt_das_einlesen_kein_geraet(hass, hass_ws_client):
    """Die Zahlen sprängen sonst zurück, sobald die erste Steuerung fertig ist."""
    beide = {HOST, ZWEITER}
    eintrag, _ = await _erster_start(
        hass, hass_ws_client, PLUS, TOUCH, einlesen_offen=beide, ersteinlesen=beide
    )
    for koordinator in eintrag.runtime_data["coordinators"].values():
        koordinator.client.einlesen_geraet = (2, 5)
    assert (await _lesen(hass, hass_ws_client))["einlesen"] is None


async def test_ein_bestehender_eintrag_bekommt_keine_karte(hass, hass_ws_client):
    await _eintrag(hass, TOUCH)
    assert (await _lesen(hass, hass_ws_client))["erster_start"] is None


async def test_erledigt_ohne_aenderung_nimmt_nur_den_merker_weg(hass, hass_ws_client):
    eintrag, _ = await _erster_start(hass, hass_ws_client, TOUCH)
    vorher = deepcopy(dict(eintrag.options))
    antwort = await _speichern(hass, hass_ws_client, eintrag, erster_start_erledigt=True)

    assert antwort["result"] == {"folge": "sofort", "anzahl": 0}
    assert dict(eintrag.options) == {k: v for k, v in vorher.items() if k != "erster_start"}
    assert (await _lesen(hass, hass_ws_client))["erster_start"] is None


async def test_der_merker_verschaerft_die_folge_nicht(hass, hass_ws_client):
    """Eine andere Laufzeit gilt sofort, auch wenn mit ihr der Merker entfällt."""
    from custom_components.heatnexus.erkennungsstand import abrufvorgaben_ergaenzen

    eintrag, _ = await _erster_start(hass, hass_ws_client, TOUCH)
    vorher = deepcopy(dict(eintrag.options))
    antwort = await _speichern(
        hass,
        hass_ws_client,
        eintrag,
        steuerungen={HOST: {"zusatzwerte": []}},
        erster_start_erledigt=True,
    )
    assert antwort["result"]["folge"] == "sofort"
    koordinatoren = eintrag.runtime_data["coordinators"]
    assert abrufvorgaben_ergaenzen(vorher, koordinatoren) == abrufvorgaben_ergaenzen(
        dict(eintrag.options), koordinatoren
    )


async def test_ohne_bestaetigung_bleibt_auch_der_merker(hass, hass_ws_client):
    eintrag, _ = await _erster_start(hass, hass_ws_client, PLUS)
    antwort = await _speichern(
        hass,
        hass_ws_client,
        eintrag,
        steuerungen={HOST: {"umfang": "alltag"}},
        erster_start_erledigt=True,
    )
    assert antwort["result"]["folge"] == "entfernt_entitaeten"
    assert eintrag.options["erster_start"] is True


async def test_der_wegfallende_merker_laedt_den_eintrag_nicht_neu(hass, monkeypatch):
    from custom_components.heatnexus import _async_options_updated

    neu_geladen = []

    async def _neuladen(kennung):
        neu_geladen.append(kennung)

    monkeypatch.setattr(hass.config_entries, "async_reload", _neuladen)
    optionen = {HOST: {"levels": ["info"]}}
    eintrag = SimpleNamespace(
        entry_id="e1",
        data={"systems": [{"host": HOST}]},
        options=optionen,
        subentries={},
        runtime_data={"optionen": {**optionen, "erster_start": True}, "coordinators": {}},
    )
    await _async_options_updated(hass, eintrag)
    await asyncio.sleep(0)

    assert not neu_geladen
    assert eintrag.runtime_data["optionen"] == optionen


# --- Version und Update ----------------------------------------------------------------


async def test_die_version_steht_da_und_das_update_kommt_aus_dem_register(hass, hass_ws_client):
    """Gefunden wird die Entität über die Nummer des Repositorys, auch umbenannt; fremde zählen nicht."""
    from homeassistant.helpers import entity_registry as er
    from homeassistant.loader import async_get_integration

    await _eintrag(hass, PLUS)
    register = er.async_get(hass)
    register.async_get_or_create("update", "hacs", "4711", suggested_object_id="heatnexus_update")
    ohne = await _antwort(hass, hass_ws_client)
    eigene = register.async_get_or_create(
        "update", "hacs", "1318436907", suggested_object_id="umbenannt"
    )
    mit = await _antwort(hass, hass_ws_client)

    assert ohne["update"] is None
    assert mit["update"] == eigene.entity_id
    assert ohne["fassung"] == str((await async_get_integration(hass, "heatnexus")).version)
