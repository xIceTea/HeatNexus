"""Frage nach dem Energy Pilot in der Einrichtung: liest nur, „Ja“ wirkt nach dem Laden."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha
from .test_einrichtung import AttrappenClient
from .test_einrichtungsablauf import _aufraeumen, _eigene_integration  # noqa: F401

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from custom_components.heatnexus.const import DOMAIN

HOST = "192.0.2.10"
KENNUNG = "0000ABCD1234"
MIT_WAERMEPUMPE = [
    {
        "nodeId": 60,
        "neuronId": KENNUNG,
        "functions": [{"fctId": 0, "fctType": 27, "lock": False, "name": "Wärmepumpe"}],
    }
]
OHNE_WAERMEPUMPE = [{"nodeId": 15, "neuronId": KENNUNG, "functions": []}]


async def _bis_nach_scope(hass, struktur, energy_pilot: str | None):
    """Bis hinter „Umfang“; `energy_pilot` ist der gelesene Wert von `60/5`."""
    lesen = AsyncMock(return_value=energy_pilot)
    with (
        patch(
            "custom_components.heatnexus.config_flow.validate_connection",
            AsyncMock(return_value=struktur),
        ),
        patch("custom_components.heatnexus.config_flow.wert_lesen", lesen),
        # Ohne Frage entsteht der Eintrag schon hier und lädt sofort.
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"], {"name": "Haus", "count": 1}
        )
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"],
            {"label": "Haus", "host": HOST, "username": "USER", "password": "geheim"},
        )
        ablauf = await hass.config_entries.flow.async_configure(ablauf["flow_id"], {})
        await hass.async_block_till_done()
    return ablauf, lesen


async def _abschliessen(hass, ablauf, eingabe):
    angestossen = []
    with (
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
        patch(
            "custom_components.heatnexus.energy_pilot.anstossen",
            lambda _hass, _eintrag, host, praefix, ziel: angestossen.append((host, praefix, ziel)),
        ),
    ):
        ablauf = await hass.config_entries.flow.async_configure(ablauf["flow_id"], eingabe)
        await hass.async_block_till_done()
    return ablauf, angestossen


async def test_ohne_waermepumpe_gibt_es_keinen_schritt(hass):
    ablauf, lesen = await _bis_nach_scope(hass, OHNE_WAERMEPUMPE, "0")
    assert ablauf["type"] == "create_entry"
    lesen.assert_not_called()


async def test_ohne_lesbares_60_5_gibt_es_keinen_schritt(hass):
    ablauf, _lesen = await _bis_nach_scope(hass, MIT_WAERMEPUMPE, None)
    assert ablauf["type"] == "create_entry"


async def test_bei_aktivem_energy_pilot_steht_nur_der_hinweis(hass):
    ablauf, lesen = await _bis_nach_scope(hass, MIT_WAERMEPUMPE, "1")
    assert (ablauf["type"], ablauf["step_id"]) == ("form", "energy_pilot_aktiv")
    assert list(ablauf["data_schema"].schema) == []
    assert lesen.call_args.args[-1] == "/1/60/0/60/5/0"
    ablauf, angestossen = await _abschliessen(hass, ablauf, {})
    assert ablauf["type"] == "create_entry"
    assert angestossen == []


async def test_nein_legt_den_eintrag_an_ohne_anstoss(hass):
    ablauf, _lesen = await _bis_nach_scope(hass, MIT_WAERMEPUMPE, "0")
    assert (ablauf["type"], ablauf["step_id"]) == ("form", "energy_pilot")
    ablauf, angestossen = await _abschliessen(hass, ablauf, {"einschalten": False})
    assert ablauf["type"] == "create_entry"
    assert angestossen == []


async def test_ja_stoesst_den_ablauf_erst_nach_dem_laden_an(hass):
    """Die Einrichtung selbst schreibt nichts; sie liest nur `60/5`."""
    ablauf, lesen = await _bis_nach_scope(hass, MIT_WAERMEPUMPE, "0")
    assert lesen.call_count == 1
    ablauf, angestossen = await _abschliessen(hass, ablauf, {"einschalten": True})
    assert ablauf["type"] == "create_entry"
    assert angestossen == [(HOST, "/1/60/0", 1)]


@pytest.mark.parametrize("schritt", ["energy_pilot", "energy_pilot_aktiv"])
def test_die_schritte_stehen_in_jeder_sprache(schritt):
    import json

    from .conftest import COMPONENT_DIR

    for datei in (
        "strings.json",
        "translations/de.json",
        "translations/en.json",
        "translations/nl.json",
    ):
        schritte = json.loads((COMPONENT_DIR / datei).read_text(encoding="utf-8"))["config"]["step"]
        assert "{anlage}" in schritte[schritt]["description"], datei
