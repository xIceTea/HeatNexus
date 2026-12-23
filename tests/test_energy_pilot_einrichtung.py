"""Haken „Energy Pilot aktivieren“ in der Einrichtung: liest nur, der Haken wirkt nach dem Laden."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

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


async def _bis_fertig(hass, struktur, energy_pilot: str | None):
    """Bis zum Abschluss; `energy_pilot` ist der Wert von `60/5` Energy Pilot aktivieren."""
    lesen = AsyncMock(return_value=energy_pilot)
    with (
        patch(
            "custom_components.heatnexus.config_flow.validate_connection",
            AsyncMock(return_value=struktur),
        ),
        patch("custom_components.heatnexus.config_flow.wert_lesen", lesen),
    ):
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"],
            {"host": HOST, "username": "USER", "password": "geheim"},
        )
    assert (ablauf["type"], ablauf["step_id"]) == ("form", "fertig")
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


def _felder(ablauf) -> dict:
    return {str(k): k for k in ablauf["data_schema"].schema}


async def test_ohne_waermepumpe_gibt_es_keinen_haken(hass):
    ablauf, lesen = await _bis_fertig(hass, OHNE_WAERMEPUMPE, "0")
    assert not {"energy_pilot", "energy_pilot_aktiv"} & set(_felder(ablauf))
    lesen.assert_not_called()


async def test_ohne_lesbares_60_5_gibt_es_keinen_haken(hass):
    ablauf, _lesen = await _bis_fertig(hass, MIT_WAERMEPUMPE, None)
    assert not {"energy_pilot", "energy_pilot_aktiv"} & set(_felder(ablauf))


async def test_bei_aktivem_energy_pilot_steht_nur_der_hinweis(hass):
    ablauf, lesen = await _bis_fertig(hass, MIT_WAERMEPUMPE, "1")
    felder = _felder(ablauf)
    assert "energy_pilot_aktiv" in felder and "energy_pilot" not in felder
    assert lesen.call_args.args[-1] == "/1/60/0/60/5/0"
    ablauf, angestossen = await _abschliessen(hass, ablauf, {})
    assert ablauf["type"] == "create_entry"
    assert angestossen == []


async def test_ohne_haken_entsteht_der_eintrag_ohne_anstoss(hass):
    ablauf, _lesen = await _bis_fertig(hass, MIT_WAERMEPUMPE, "0")
    # Ab Werk aus: Wer nur absendet, schaltet die Wärmepumpe nicht um.
    assert _felder(ablauf)["energy_pilot"].default() is False
    ablauf, angestossen = await _abschliessen(hass, ablauf, {})
    assert ablauf["type"] == "create_entry"
    assert angestossen == []


async def test_der_haken_stoesst_den_ablauf_erst_nach_dem_laden_an(hass):
    """Die Einrichtung selbst schreibt nichts; sie liest nur `60/5` Energy Pilot aktivieren."""
    ablauf, lesen = await _bis_fertig(hass, MIT_WAERMEPUMPE, "0")
    assert lesen.call_count == 1
    ablauf, angestossen = await _abschliessen(hass, ablauf, {"energy_pilot": True})
    assert ablauf["type"] == "create_entry"
    assert angestossen == [(HOST, "/1/60/0", 1)]
