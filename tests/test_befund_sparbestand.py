"""Befund im Sparbestand: Abgewählte Teile melden nichts zum Abruf an, die Pflege bleibt."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from . import test_befund_ha as ha
from .conftest import requires_ha

pytestmark = requires_ha()

HOST = "192.0.2.10"


async def _angemeldet(hass, aus: list[str]) -> set[str]:
    """Was der Sammler beim ersten Takt anmeldet, wenn an der Anlage `aus` abgewählt ist."""
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.const import DOMAIN

    koordinator = ha.Coordinator()
    angemeldet: set[str] = set()
    koordinator.client = SimpleNamespace(
        steuerung_kennung=lambda: "steuerung-SN1",
        register_poll_oid=lambda oid, klasse=None: angemeldet.add(oid),
        unregister_poll_oid=lambda oid, klasse=None: None,
    )
    eintrag = MockConfigEntry(
        domain=DOMAIN, state=ConfigEntryState.LOADED, options={HOST: {"funktionen_aus": aus}}
    )
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {HOST: koordinator}}
    verwaltung = befund_holen(hass)
    await verwaltung.eintrag_starten(eintrag)
    sammler = next(s for s in verwaltung.sammler.values() if s.entry is eintrag)
    await sammler.messen(dt_util.now())
    await verwaltung.eintrag_stoppen(eintrag)
    return angemeldet


async def test_ohne_abwahl_meldet_der_befund_den_kessel_an(hass):
    assert await _angemeldet(hass, []) == {f"{ha.KESSEL}/2/80/0"}


@pytest.mark.parametrize("aus", [["befund"], ["befund", "brennstoff"]])
async def test_abgewaehlt_meldet_der_befund_nichts_an(hass, aus):
    assert await _angemeldet(hass, aus) == set()
