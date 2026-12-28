"""Einheit je Baureihe: Dieselbe Einheitenkennung der Anlage bedeutet nicht überall dasselbe."""

from __future__ import annotations

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

OID = "/1/60/0/59/102/0"


def _client(fct_type: int):
    from custom_components.heatnexus.client import WindhagerHttpClient

    c = WindhagerHttpClient("192.0.2.10", "geheim")
    c.neuron_by_node = {"60": "0000ABCD1234"}
    c.oids = {OID}
    c.devices = [
        c._deskriptor(
            id="SN1-0-59-102-0", oid=OID, name="Marktpreis jetzt", fct_type=fct_type, type="sensor"
        )
    ]
    return c


async def _einlesen(client, monkeypatch) -> dict:
    meta = {"OID": OID, "value": "35.79", "unit": "¤/kWh", "typeId": 4, "writeProt": False}

    async def get(url, semaphore=None, frist=None):
        return meta, 200

    monkeypatch.setattr(client, "_get", get)
    await client._apply_metadata()
    return client.devices[0]


async def test_marktpreis_der_waermepumpe_steht_in_ct_je_kwh(monkeypatch):
    d = await _einlesen(_client(27), monkeypatch)

    assert d["unit"] == "ct/kWh"


@pytest.mark.parametrize("fct_type", [25])
async def test_andere_baureihen_behalten_die_einheit_der_anlage(monkeypatch, fct_type):
    d = await _einlesen(_client(fct_type), monkeypatch)

    assert d["unit"] == "¤/kWh"
