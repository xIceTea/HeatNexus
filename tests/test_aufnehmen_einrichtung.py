"""Neu laden nach dem Aufnehmen: Die Anlage beantwortet nur die neue Adresse, keine volle Erkennung."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest

from .anlagenkatalog import HOST, Nachspiel
from .conftest import requires_ha
from .test_ebene_auf_zeit import ANLAGE, WERK

pytestmark = requires_ha()


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    """Die Testumgebung lädt eigene Integrationen nur auf ausdrücklichen Wunsch."""
    return enable_custom_integrations


@pytest.fixture
async def eingerichtet(hass):
    """Ein Touch, einmal voll erkannt; zurück kommen Eintrag und die Nachspiele je Client."""
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_fire_time_changed,
    )

    from custom_components.heatnexus import WindhagerHttpClient
    from custom_components.heatnexus.const import CONF_LEVELS, CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.einlesen import MELDUNG_VERZOEGERUNG

    spiele: list[Nachspiel] = []

    class NachspielClient(WindhagerHttpClient):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            spiele.append(Nachspiel(ANLAGE))
            spiele[-1].einsetzen(self)

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="Anlage",
        data={"name": "Anlage", CONF_SYSTEMS: [{"host": HOST, "password": "x", "label": "Anlage"}]},
        options={HOST: {CONF_LEVELS: ["info", "operate"]}},
    )
    eintrag.add_to_hass(hass)
    with patch("custom_components.heatnexus.WindhagerHttpClient", NachspielClient):
        assert await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        yield eintrag, spiele
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=MELDUNG_VERZOEGERUNG + 1))
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.async_block_till_done()


def _menues(anfragen: list[tuple[str, int]]) -> list[str]:
    """Anfragen, die nur eine Erkennung stellt: die Menüs einer Funktion."""
    return [
        pfad
        for pfad, _status in anfragen
        if pfad.startswith("/api/1.0/lookup")
        and pfad.removeprefix("/api/1.0/lookup").strip("/").count("/") in (2, 3)
    ]


async def test_neu_laden_nach_dem_aufnehmen_liest_keine_menues(hass, eingerichtet):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import CONF_AUFGENOMMEN

    eintrag, spiele = eingerichtet
    client = spiele[-1]
    assert _menues(client.anfragen), "die erste Einrichtung erkennt voll"
    kennung = eintrag.runtime_data["coordinators"][HOST].client._kennung(WERK)
    register = er.async_get(hass)
    assert not [
        e
        for e in er.async_entries_for_config_entry(register, eintrag.entry_id)
        if e.unique_id == kennung
    ]

    optionen = {**eintrag.options, HOST: {**eintrag.options[HOST], CONF_AUFGENOMMEN: [kennung]}}
    hass.config_entries.async_update_entry(eintrag, options=optionen)
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    neu = spiele[-1]
    assert neu is not client, "neu geladen"
    assert not _menues(neu.anfragen), _menues(neu.anfragen)[:5]
    assert f"/api/1.0/lookup{WERK}" in {pfad for pfad, _status in neu.anfragen}
    angelegt = [
        e
        for e in er.async_entries_for_config_entry(register, eintrag.entry_id)
        if e.unique_id == kennung
    ]
    assert angelegt and angelegt[0].disabled_by is None
