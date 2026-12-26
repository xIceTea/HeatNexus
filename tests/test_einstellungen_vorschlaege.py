"""Die Punkte der Karte „HeatNexus vervollständigen“: wann einer passt, eingerichtet oder ignoriert ist."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .conftest import requires_ha
from .test_einstellungen_befehle import PLUS, TOUCH, _eintrag, _lesen, _rufen

pytestmark = requires_ha()


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


async def _punkte(hass, hass_ws_client) -> dict[str, bool]:
    eintrag = await _lesen(hass, hass_ws_client)
    return {p["punkt"]: p["eingerichtet"] for p in eintrag["vorschlaege"]}


def _option(hass, eintrag, **werte) -> None:
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, **werte})


@pytest.mark.parametrize("waermepumpe", [False, True])
async def test_strompreis_nur_mit_waermepumpe_oder_hybridmanager(
    hass, hass_ws_client, monkeypatch, waermepumpe
):
    from custom_components.heatnexus import strompreis_stand

    anlage = strompreis_stand.Anlage(None, "/1/20/0") if waermepumpe else None
    monkeypatch.setattr(strompreis_stand, "anlage_von", lambda _: anlage)
    eintrag = await _eintrag(hass, PLUS)
    assert ("strompreis" in await _punkte(hass, hass_ws_client)) is waermepumpe
    if waermepumpe:
        _option(hass, eintrag, strompreis_fest=30.0)
        assert (await _punkte(hass, hass_ws_client))["strompreis"] is True


async def test_strompreis_nur_mit_seinen_feldern(hass, monkeypatch):
    from custom_components.heatnexus import strompreis_stand
    from custom_components.heatnexus.einstellungen_vorschlaege import vorschlaege

    monkeypatch.setattr(strompreis_stand, "anlage_von", lambda _: object())
    eintrag = await _eintrag(hass, PLUS)
    for felder, erwartet in (({"strompreis_art"}, True), (set(), False)):
        punkte = await vorschlaege(hass, eintrag, felder, frozenset())
        assert any(p["punkt"] == "strompreis" for p in punkte) is erwartet


async def test_automatik_nennt_die_anlage_ihres_heizkreises(hass, hass_ws_client):
    """„Einrichten“ zeigt sonst die Heizkreise der Anlage, die gerade gewählt ist."""
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.automatik.verwaltung import verwaltung_holen
    from custom_components.heatnexus.const import DOMAIN

    eintrag = await _eintrag(hass, PLUS)
    [(_, kreis), *_] = verwaltung_holen(hass).heizkreise(eintrag)
    geraete = dr.async_get(hass)
    anlegen = {"config_entry_id": eintrag.entry_id}
    steuerung = geraete.async_get_or_create(identifiers={(DOMAIN, "steuerung")}, **anlegen)
    geraet = geraete.async_get_or_create(identifiers={(DOMAIN, kreis["device_id"])}, **anlegen)
    geraete.async_update_device(geraet.id, via_device_id=steuerung.id)
    stand = await _lesen(hass, hass_ws_client)
    [punkt] = [p for p in stand["vorschlaege"] if p["punkt"] == "automatik"]
    assert punkt["anlage"] == steuerung.id


@pytest.mark.parametrize("misst", [False, True])
async def test_aussentemperatur_nur_ohne_eigenen_fuehler(hass, hass_ws_client, monkeypatch, misst):
    from custom_components.heatnexus import einstellungen_vorschlaege

    monkeypatch.setattr(einstellungen_vorschlaege, "_misst_aussen", lambda _: misst)
    eintrag = await _eintrag(hass, PLUS)
    assert ("aussentemperatur" in await _punkte(hass, hass_ws_client)) is not misst
    if not misst:
        _option(hass, eintrag, aussentemperatur="sensor.garten")
        assert (await _punkte(hass, hass_ws_client))["aussentemperatur"] is True


async def test_eine_anlage_mit_fuehler_wird_erkannt(hass, hass_ws_client):
    await _eintrag(hass, TOUCH)
    assert "aussentemperatur" not in await _punkte(hass, hass_ws_client)


async def test_lieferung_nur_mit_lager_und_bis_zum_ersten_vorrat(hass, hass_ws_client, monkeypatch):
    from custom_components.heatnexus import einstellungen_vorschlaege
    from custom_components.heatnexus.befund.archiv import Archiv
    from custom_components.heatnexus.befund.laufzeit import befund_holen

    eintrag = await _eintrag(hass, PLUS)
    assert "brennstoff" not in await _punkte(hass, hass_ws_client)
    archiv = Archiv()
    befund_holen(hass).sammler["a"] = SimpleNamespace(
        entry=eintrag, coordinator=None, archiv=archiv, anlage_id="a"
    )
    monkeypatch.setattr(
        einstellungen_vorschlaege,
        "brennstoffziele",
        lambda _: [SimpleNamespace(prefix="k", device_id="g")],
    )
    assert (await _punkte(hass, hass_ws_client))["brennstoff"] is False
    archiv.lager_setzen("k", {"bestand": 4.0})
    assert (await _punkte(hass, hass_ws_client))["brennstoff"] is True


async def test_ignoriertes_fehlt_und_der_eintrag_laedt_nicht_neu(
    hass, hass_ws_client, hass_read_only_access_token
):
    eintrag = await _eintrag(hass, PLUS)
    vorher = dict(eintrag.options)
    assert (await _punkte(hass, hass_ws_client))["quellen"] is False
    daten = {"entry_id": eintrag.entry_id, "punkte": ["quellen"]}
    fremd = await _rufen(
        hass, hass_ws_client, "/ignorieren", token=hass_read_only_access_token, **daten
    )
    assert fremd["error"]["code"] == "unauthorized"
    assert (await _rufen(hass, hass_ws_client, "/ignorieren", **daten))["success"]
    assert "quellen" not in await _punkte(hass, hass_ws_client)
    assert dict(eintrag.options) == vorher


async def test_waehrend_erster_start_offen_ist_gibt_es_keine_vorschlaege(hass, hass_ws_client):
    eintrag = await _eintrag(hass, PLUS)
    _option(hass, eintrag, erster_start=True)
    assert await _punkte(hass, hass_ws_client) == {}


async def test_ohne_antwort_der_steuerung_gibt_es_keine_vorschlaege(hass, hass_ws_client):
    eintrag = await _eintrag(hass, PLUS)
    for coordinator in eintrag.runtime_data["coordinators"].values():
        coordinator.last_update_success = False
    assert await _punkte(hass, hass_ws_client) == {}
