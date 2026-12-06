"""Aufnehmen und Herausnehmen aus der Menüansicht: vormerken, mit dem Ende der Sitzung anwenden."""

from __future__ import annotations

from . import test_ebene_auf_zeit_ha as _ha
from .conftest import requires_ha
from .test_ebene_auf_zeit import (  # noqa: F401  (autouse)
    AUSWAHL,
    BETREIBER,
    HYSTERESE,
    KESSEL,
    WERK,
    _ohne_wartezeit,
)
from .test_ebene_auf_zeit_ha import _oeffnen, _senden

pytestmark = requires_ha()
anlage = _ha.anlage


def _entitaet(hass, anlage, oid: str, **felder):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    return er.async_get(hass).async_get_or_create(
        "number",
        DOMAIN,
        anlage.client._kennung(oid),
        config_entry=anlage.eintrag,
        **felder,
    )


async def _wert(ws, anlage, oid: str, ebene: str) -> dict:
    antwort = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung, ebene=ebene)
    return next(w for b in antwort["result"]["bereiche"] for w in b["werte"] if w["oid"] == oid)


async def _tippen(ws, anlage, oid: str, an: bool) -> dict:
    antwort = await _senden(
        ws, type="heatnexus/service/aufnehmen", geraet=anlage.kennung, oid=oid, an=an
    )
    assert antwort["success"], antwort
    return antwort["result"]


async def test_aufnehmen_schaltet_erst_nach_dem_ablauf_der_sitzung_ein(
    hass, hass_ws_client, anlage
):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.ebene_auf_zeit import RUHE_S

    registry = er.async_get(hass)
    eintrag = _entitaet(hass, anlage, BETREIBER, disabled_by=er.RegistryEntryDisabler.INTEGRATION)
    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    vorher = (await _wert(ws, anlage, BETREIBER, "operate"))["aufnahme"]
    assert vorher == {"zustand": "aus", "vorgemerkt": None, "kosten": 0.0}

    getippt = await _tippen(ws, anlage, BETREIBER, True)
    assert getippt["aufnahme"]["vorgemerkt"] is True and getippt["vorgemerkt"] == 1
    assert registry.async_get(eintrag.entity_id).disabled_by is not None, "erst am Ende"

    hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].zuletzt -= RUHE_S + 1
    antwort = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert antwort["error"]["code"] == "keine_sitzung"
    assert registry.async_get(eintrag.entity_id).disabled_by is None
    assert anlage.eintrag.options["anlage"]["aufgenommen"] == [eintrag.unique_id]


async def test_zweiter_tipp_nimmt_die_vormerkung_zurueck(hass, hass_ws_client, anlage):
    from homeassistant.helpers import entity_registry as er

    eintrag = _entitaet(hass, anlage, BETREIBER, disabled_by=er.RegistryEntryDisabler.USER)
    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    await _tippen(ws, anlage, BETREIBER, True)
    zurueck = await _tippen(ws, anlage, BETREIBER, False)
    assert zurueck["aufnahme"]["vorgemerkt"] is None and zurueck["vorgemerkt"] == 0
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)
    assert er.async_get(hass).async_get(eintrag.entity_id).disabled_by is (
        er.RegistryEntryDisabler.USER
    )


async def test_herausnehmen_setzt_den_nutzer_und_kein_abgleich_schaltet_wieder_ein(
    hass, hass_ws_client, anlage
):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import sparbestand

    registry = er.async_get(hass)
    eintrag = _entitaet(hass, anlage, BETREIBER)
    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    await _tippen(ws, anlage, BETREIBER, False)
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)
    eintrag = registry.async_get(eintrag.entity_id)
    assert eintrag.disabled_by is er.RegistryEntryDisabler.USER
    for aus in (set(), {eintrag.unique_id}):
        sparbestand.abgleichen(registry, registry.async_get(eintrag.entity_id), aus)
        assert registry.async_get(eintrag.entity_id).disabled_by is er.RegistryEntryDisabler.USER


async def test_sparbestand_aus_schaltet_nur_seine_ab_und_aufgenommenes_bleibt(
    hass, hass_ws_client, anlage
):
    """C15: Was der Sparbestand abschaltete, kommt wieder; Herausgenommenes bleibt aus, Aufgenommenes an."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import sparbestand

    registry = er.async_get(hass)
    integration = er.RegistryEntryDisabler.INTEGRATION
    gespart = _entitaet(hass, anlage, "/1/60/0/14/75/0")
    raus = _entitaet(hass, anlage, "/1/60/0/43/77/0")
    rein = _entitaet(hass, anlage, BETREIBER)
    wahl = {gespart.unique_id, raus.unique_id, rein.unique_id}
    for e in (gespart, raus, rein):
        sparbestand.abgleichen(registry, registry.async_get(e.entity_id), wahl)
        assert registry.async_get(e.entity_id).disabled_by is integration

    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    await _tippen(ws, anlage, BETREIBER, True)
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)
    registry.async_update_entity(raus.entity_id, disabled_by=er.RegistryEntryDisabler.USER)
    for e in (gespart, raus, rein):
        sparbestand.abgleichen(registry, registry.async_get(e.entity_id), wahl)
    assert registry.async_get(rein.entity_id).disabled_by is None, "Wahl gilt, Nutzer behält"

    for e in (gespart, raus, rein):
        sparbestand.abgleichen(registry, registry.async_get(e.entity_id), set())
    assert registry.async_get(gespart.entity_id).disabled_by is None
    assert registry.async_get(raus.entity_id).disabled_by is er.RegistryEntryDisabler.USER
    assert registry.async_get(rein.entity_id).disabled_by is None


async def test_adresse_ohne_entitaet_kommt_in_die_liste_und_laedt_neu(
    hass, hass_ws_client, anlage, monkeypatch
):
    neu_laden: list[str] = []
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", neu_laden.append)
    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    werk = (await _wert(ws, anlage, WERK, "oem"))["aufnahme"]
    assert werk["zustand"] == "ohne" and werk["kosten"] > 0
    await _tippen(ws, anlage, WERK, True)
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)

    kennung = anlage.client._kennung(WERK)
    assert anlage.eintrag.options["anlage"]["aufgenommen"] == [kennung]
    assert neu_laden == [anlage.eintrag.entry_id]
    await _oeffnen(hass, ws, anlage.kennung)
    assert (await _wert(ws, anlage, WERK, "oem"))["aufnahme"]["zustand"] == "wartet"
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)


async def test_entladen_verwirft_die_vormerkungen(hass, hass_ws_client, anlage):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.ebene_auf_zeit import _schliessen

    eintrag = _entitaet(hass, anlage, BETREIBER, disabled_by=er.RegistryEntryDisabler.USER)
    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    await _tippen(ws, anlage, BETREIBER, True)
    _schliessen(hass, anlage.kennung, anwenden=False)
    assert er.async_get(hass).async_get(eintrag.entity_id).disabled_by is not None


async def test_herausnehmen_vor_der_entitaet_nimmt_die_kennung_aus_der_liste(
    hass, hass_ws_client, anlage, monkeypatch
):
    """M1: Wartet ein Wert noch auf seine Entität, nimmt Herausnehmen ihn aus der Liste."""
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", lambda _: None)
    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    await _tippen(ws, anlage, WERK, True)
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)
    kennung = anlage.client._kennung(WERK)
    assert anlage.eintrag.options["anlage"]["aufgenommen"] == [kennung]

    await _oeffnen(hass, ws, anlage.kennung)
    assert (await _wert(ws, anlage, WERK, "oem"))["aufnahme"]["zustand"] == "wartet"
    assert (await _tippen(ws, anlage, WERK, False))["aufnahme"]["vorgemerkt"] is False
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)

    assert anlage.eintrag.options["anlage"]["aufgenommen"] == []
    assert kennung not in anlage.client.aufgenommen, "eine laufende Erkennung legt sie nicht an"
    await _oeffnen(hass, ws, anlage.kennung)
    assert (await _wert(ws, anlage, WERK, "oem"))["aufnahme"]["zustand"] == "ohne"
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)


async def test_taste_der_fachebene_ohne_freigabe_ist_nicht_aufnehmbar(
    hass, hass_ws_client, anlage, monkeypatch
):
    """M1: Die Erkennung legt eine solche Taste nicht an; sie bliebe für immer „wartet“."""
    from custom_components.heatnexus.const import FCT_ENTITY_MAP

    taste = {"oid": AUSWAHL.removeprefix(KESSEL), "name": "Taste", "platform": "button"}
    monkeypatch.setitem(FCT_ENTITY_MAP, 9, [*FCT_ENTITY_MAP[9], taste])
    assert not anlage.client.writable_advanced
    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    assert "aufnahme" not in await _wert(ws, anlage, AUSWAHL, "service")
    assert "aufnahme" in await _wert(ws, anlage, HYSTERESE, "service")
    antwort = await _senden(
        ws, type="heatnexus/service/aufnehmen", geraet=anlage.kennung, oid=AUSWAHL, an=True
    )
    assert antwort["error"]["code"] == "nicht_aufnehmbar"

    anlage.client.writable_advanced = True
    assert "aufnahme" in await _wert(ws, anlage, AUSWAHL, "service"), "mit Freigabe bedienbar"
    taste["ebene"] = "oem"
    assert "aufnahme" not in await _wert(ws, anlage, AUSWAHL, "service"), "Werksebene nie"
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)
