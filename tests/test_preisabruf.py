"""Stundenpreise vom Dienst der Preis-Integration, wenn die Entität nur den laufenden Preis trägt."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

VORMITTAG = "2026-01-05T09:30:00+00:00"
NACHMITTAG = "2026-01-05T13:30:00+00:00"


@pytest.fixture
async def berlin(hass):
    await hass.config.async_set_time_zone("Europe/Berlin")


def _entitaet(hass, plattform, geraetename="Zuhause", kennung="DE-LU"):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(domain=plattform)
    eintrag.add_to_hass(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id, identifiers={(plattform, kennung)}, name=geraetename
    )
    entitaet = er.async_get(hass).async_get_or_create(
        "sensor", plattform, f"{kennung}-preis", config_entry=eintrag, device_id=geraet.id
    )
    hass.states.async_set(entitaet.entity_id, "0.12", {"unit_of_measurement": "EUR/kWh"})
    return eintrag, entitaet.entity_id


def _dienst(hass, plattform, antwort):
    from homeassistant.core import SupportsResponse

    from custom_components.heatnexus.preisabruf import DIENSTE

    aufrufe = []

    async def rufen(call):
        aufrufe.append(dict(call.data))
        return antwort(call.data)

    hass.services.async_register(
        plattform, DIENSTE[plattform], rufen, supports_response=SupportsResponse.ONLY
    )
    return aufrufe


def _nordpool_tag(daten):
    """Viertelstunden eines Liefertags in €/MWh, Zeiten in UTC."""
    beginn = datetime.fromisoformat(f"{daten['date']}T00:00:00+01:00")
    viertel = timedelta(minutes=15)
    return {
        daten["areas"]: [
            {
                "start": dt_util.as_utc(beginn + i * viertel).isoformat(),
                "end": dt_util.as_utc(beginn + (i + 1) * viertel).isoformat(),
                "price": 100.0 + i // 4,
            }
            for i in range(96)
        ]
    }


def _lesen(hass, entity_id):
    from custom_components.heatnexus import strompreis

    optionen = {"strompreis_art": "entitaet", "strompreis_entitaet": entity_id}
    return strompreis.lesen(hass, optionen, dt_util.utcnow()).stunden


async def test_nord_pool_liefert_die_stunden_in_ct_je_kwh(hass, freezer, berlin):
    freezer.move_to(VORMITTAG)
    eintrag, entity_id = _entitaet(hass, "nordpool", "Nord Pool DE-LU")
    aufrufe = _dienst(hass, "nordpool", _nordpool_tag)
    _lesen(hass, entity_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    stunden = _lesen(hass, entity_id)
    assert (len(stunden), stunden[0].preis, stunden[23].preis) == (24, 10.0, 12.3)
    assert aufrufe == [{"config_entry": eintrag.entry_id, "date": "2026-01-05", "areas": "DE-LU"}]

    # Nachmittags kommt der Folgetag dazu, danach ruft nichts mehr ab.
    freezer.move_to(NACHMITTAG)
    _lesen(hass, entity_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(_lesen(hass, entity_id)) == 48
    freezer.tick(timedelta(hours=2))
    _lesen(hass, entity_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [a["date"] for a in aufrufe] == ["2026-01-05", "2026-01-05", "2026-01-06"]


async def test_tibber_nimmt_die_wohnung_der_entitaet_und_rechnet_das_ende(hass, freezer, berlin):
    freezer.move_to(VORMITTAG)
    _, entity_id = _entitaet(hass, "tibber", "Zuhause", "wohnung-1")

    def antwort(daten):
        beginn = datetime.fromisoformat(daten["start"])
        reihe = [
            {
                "start_time": (beginn + i * timedelta(minutes=15)).isoformat(),
                "price": 0.2 + i % 4 / 10,
            }
            for i in range(96)
        ]
        return {"prices": {"Ferienhaus": [], "Zuhause": reihe}}

    _dienst(hass, "tibber", antwort)
    _lesen(hass, entity_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    stunden = _lesen(hass, entity_id)
    # Vier Viertelstunden von 20 bis 50 ct; ohne Ende je Eintrag zählte die erste viermal so viel.
    assert len(stunden) == 24
    assert {round(s.preis, 6) for s in stunden} == {35.0}


async def test_ein_fehler_behaelt_die_alten_preise_und_wartet_mit_dem_naechsten_versuch(
    hass, freezer, berlin, caplog
):
    freezer.move_to(VORMITTAG)
    _, entity_id = _entitaet(hass, "nordpool")
    gut = True

    def antwort(daten):
        if not gut:
            raise HomeAssistantError("keine Verbindung")
        return _nordpool_tag(daten)

    aufrufe = _dienst(hass, "nordpool", antwort)
    _lesen(hass, entity_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    gut = False
    freezer.move_to(NACHMITTAG)
    for _ in range(3):
        assert len(_lesen(hass, entity_id)) == 24
        await hass.async_block_till_done(wait_background_tasks=True)
    assert len(aufrufe) == 2
    freezer.tick(timedelta(minutes=31))
    _lesen(hass, entity_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(aufrufe) == 3
    warnungen = [
        r for r in caplog.records if "nicht abrufbar" in r.getMessage() and r.levelname == "WARNING"
    ]
    assert len(warnungen) == 1


async def test_das_attribut_data_geht_vor_und_andere_entitaeten_rufen_nichts_ab(
    hass, freezer, berlin
):
    from custom_components.heatnexus.preisabruf import kann_tagespreise, tagespreise

    freezer.move_to(VORMITTAG)
    hass.states.async_set("sensor.epex", "1", {"data": [1]})
    hass.states.async_set("sensor.einzeln", "1")
    assert tagespreise(hass, "sensor.epex") == [1]
    assert tagespreise(hass, "sensor.einzeln") is None
    assert [kann_tagespreise(hass, f"sensor.{n}") for n in ("epex", "einzeln", "fehlt")] == [
        True,
        False,
        False,
    ]
    # Eine gleichnamige Integration ohne den Dienst liefert keine Liste.
    _, entity_id = _entitaet(hass, "nordpool")
    assert not kann_tagespreise(hass, entity_id)
    assert tagespreise(hass, entity_id) is None


@requires_ha()
async def test_preise_von_heute_bleiben_wenn_der_folgetag_scheitert(hass, freezer, berlin, caplog):
    freezer.move_to(NACHMITTAG)
    _, entity_id = _entitaet(hass, "nordpool")

    def antwort(daten):
        if daten["date"] == "2026-01-06":
            raise HomeAssistantError("keine Verbindung")
        return _nordpool_tag(daten)

    _dienst(hass, "nordpool", antwort)
    _lesen(hass, entity_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(_lesen(hass, entity_id)) == 24

    # Der anhaltende Fehler steht einmal als Warnung im Protokoll.
    freezer.tick(timedelta(minutes=31))
    _lesen(hass, entity_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    warnungen = [
        r for r in caplog.records if "Folgetag" in r.getMessage() and r.levelname == "WARNING"
    ]
    assert len(warnungen) == 1


@requires_ha()
async def test_westlich_der_boersenzeit_fragt_niemand_nach_der_letzten_stunde(hass, freezer):
    """In London endet der Tag eine Stunde nach dem Börsentag; deren Preis kommt erst mittags."""
    await hass.config.async_set_time_zone("Europe/London")
    freezer.move_to(VORMITTAG)
    _, entity_id = _entitaet(hass, "nordpool")
    aufrufe = _dienst(hass, "nordpool", _nordpool_tag)
    for _ in range(3):
        _lesen(hass, entity_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        freezer.tick(timedelta(minutes=31))
    assert [a["date"] for a in aufrufe] == ["2026-01-05"]

    aufrufe.clear()
    freezer.move_to(datetime.fromisoformat(NACHMITTAG) + timedelta(hours=2))
    for _ in range(3):
        _lesen(hass, entity_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        freezer.tick(timedelta(minutes=31))
    assert [a["date"] for a in aufrufe] == ["2026-01-05", "2026-01-06"]
