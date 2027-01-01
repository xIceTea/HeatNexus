"""Der Beginn der letzten Lagerraumbefüllung an `39/107` Lagerraum befüllen."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from .conftest import requires_ha
from .test_plattformen import _entitaet

pytestmark = requires_ha()

OID = "/1/60/0/39/107/0"
START = datetime(2026, 9, 16, 12, 44, tzinfo=UTC)


@pytest.fixture
def uhr(monkeypatch):
    from custom_components.heatnexus.sensor import befuellung

    stand = SimpleNamespace(jetzt=START)
    monkeypatch.setattr(befuellung.dt_util, "utcnow", lambda: stand.jetzt)
    return stand


def _sensor(wert: str | None):
    from custom_components.heatnexus import sensor

    werte = {} if wert is None else {OID: wert}
    return _entitaet(sensor.enum_sensor, werte, type="enum_sensor", enum="39/107", oid=OID)


async def _starten(entity, alt=None):
    """Den Sensor anmelden, wie nach einem Neustart mit dem alten Zustand."""

    async def letzter():
        return alt

    entity.hass = SimpleNamespace(config=SimpleNamespace(components=set()))

    async def abgelegt():
        return None

    entity.async_get_last_state = letzter
    entity.async_get_last_extra_data = abgelegt
    entity.async_on_remove = lambda _: None
    await entity.async_added_to_hass()


def _melden(entity, koordinator, wert):
    koordinator.data["oids"][OID] = wert
    entity._freigabe_merken()


def _beginn(entity):
    return (entity.extra_state_attributes or {}).get("letzte_befuellung")


def test_nur_die_freigabe_der_befuellung_merkt_sich_den_beginn():
    from custom_components.heatnexus import sensor

    entity, _ = _entitaet(sensor.enum_sensor, {}, type="enum_sensor", enum="2/9")
    assert type(entity) is sensor.WindhagerEnumSensor
    assert type(_sensor("0")[0]) is sensor.WindhagerBefuellungSensor


async def test_der_beginn_bleibt_bis_zur_naechsten_befuellung(uhr):
    entity, koordinator = _sensor("0")
    await _starten(entity)
    assert _beginn(entity) is None
    _melden(entity, koordinator, "1")
    uhr.jetzt = START + timedelta(minutes=30)
    # Ein Aussetzer mitten in der Befüllung beginnt keine neue.
    _melden(entity, koordinator, None)
    _melden(entity, koordinator, "1")
    _melden(entity, koordinator, "0")
    assert _beginn(entity) == START.isoformat()
    uhr.jetzt = START + timedelta(days=60)
    _melden(entity, koordinator, "1")
    assert _beginn(entity) == uhr.jetzt.isoformat()


@pytest.mark.parametrize("frei", [True, False])
async def test_ein_neustart_behaelt_den_beginn(uhr, frei):
    entity, _ = _sensor("1" if frei else "0")
    zustand = entity._labels[1 if frei else 0]
    uhr.jetzt = START + timedelta(hours=1)
    alt = SimpleNamespace(state=zustand, attributes={"letzte_befuellung": START.isoformat()})
    await _starten(entity, alt)
    assert _beginn(entity) == START.isoformat()


def test_der_verlauf_liefert_die_letzte_freigabe():
    from custom_components.heatnexus.sensor.befuellung import letzter_beginn

    folge = ["Gesperrt", "Freigegeben", "Gesperrt", "Freigegeben", "unavailable", "Freigegeben"]
    verlauf = [
        SimpleNamespace(state=s, last_changed=START + timedelta(hours=i))
        for i, s in enumerate([*folge, "Gesperrt"])
    ]
    assert letzter_beginn(verlauf, "Freigegeben") == START + timedelta(hours=3)
    assert letzter_beginn(verlauf[:1], "Freigegeben") is None


async def test_der_erste_start_liest_die_aufzeichnung(recorder_mock, hass, freezer):
    """Vor dem ersten Merken steht die letzte Befüllung nur im Verlauf von Home Assistant."""
    from pytest_homeassistant_custom_component.components.recorder.common import (
        async_wait_recording_done,
    )

    entity, _ = _sensor("0")
    entity.hass, entity.entity_id = hass, "sensor.freigabe"
    entity.async_write_ha_state = lambda: None
    beginn = None
    for zustand in (entity._labels[0], entity._labels[1], entity._labels[0]):
        freezer.tick(timedelta(hours=1))
        hass.states.async_set(entity.entity_id, zustand)
        if zustand == entity._labels[1]:
            beginn = hass.states.get(entity.entity_id).last_changed
    await async_wait_recording_done(hass)
    await entity._aus_verlauf()
    assert _beginn(entity) == beginn.isoformat()


@pytest.mark.parametrize("lief_schon", [True, False])
async def test_ein_neustart_nach_einem_ausfall_fragt_die_aufzeichnung(
    recorder_mock, hass, freezer, lief_schon
):
    """„Nicht verfügbar“ trägt keinen Beginn; eine laufende Freigabe beginnt damit nicht neu."""
    from pytest_homeassistant_custom_component.components.recorder.common import (
        async_wait_recording_done,
    )

    entity, _ = _sensor("1")
    entity.hass, entity.entity_id = hass, "sensor.freigabe"
    entity.async_write_ha_state = lambda: None
    entity.async_on_remove = lambda _: None
    gesperrt, frei = entity._labels[0], entity._labels[1]
    beginn = None
    for zustand in (gesperrt, frei, "unavailable") if lief_schon else (gesperrt, "unavailable"):
        freezer.tick(timedelta(hours=1))
        hass.states.async_set(entity.entity_id, zustand)
        if zustand == frei:
            beginn = hass.states.get(entity.entity_id).last_changed
    await async_wait_recording_done(hass)
    freezer.tick(timedelta(hours=1))
    alt = hass.states.get(entity.entity_id)

    async def letzter():
        return alt

    entity.async_get_last_state = letzter
    await entity.async_added_to_hass()
    await hass.async_block_till_done(wait_background_tasks=True)

    from homeassistant.util import dt as dt_util

    erwartet = beginn if lief_schon else dt_util.utcnow()
    assert _beginn(entity) == erwartet.isoformat()
