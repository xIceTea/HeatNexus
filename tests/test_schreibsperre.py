"""Datenpunkte, die angezeigt, aber nicht geschrieben werden."""

from __future__ import annotations

import asyncio

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def sperre():
    from custom_components.heatnexus.client import schreibsperre

    return schreibsperre


def _kessel(knoten: int, gnmn: str = "0/7") -> dict:
    return {"oid": f"/1/{knoten}/0/{gnmn}/0", "fct_type": 9}


def test_fernzugriff_wird_nie_geschrieben(sperre):
    for fct_type in (7, 14):
        beschreibung = {"oid": "/1/60/4/51/114/0", "fct_type": fct_type}
        assert sperre.grund(beschreibung, []) == "schreiben_fernzugriff"


def test_an_zwei_kesseln_bleiben_kombikessel_uhrzeit_und_konfiguration_beim_bediengeraet(sperre):
    alle = [_kessel(60), _kessel(65)]
    for gnmn in ("20/118", "2/72", "59/7"):
        assert sperre.grund(_kessel(65, gnmn), alle) == "schreiben_zwei_kessel"


def test_an_einem_kessel_bleibt_alles_schreibbar(sperre):
    alle = [_kessel(60), _kessel(60, "2/1")]
    assert sperre.grund(_kessel(60, "59/7"), alle) is None
    assert sperre.grund(_kessel(60, "3/50"), [_kessel(60), _kessel(65)]) is None


def _client(geraete: list[dict]):
    """Ein Client ohne Anlage; jeder PUT wird nur gemerkt."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "x")
    client.devices = geraete
    client.gesendet = []

    async def put(url, rumpf, oid):
        client.gesendet.append(oid)
        return 200, ""

    client._put = put
    return client


def test_der_client_schreibt_den_fernzugriff_nicht():
    """Jeder Schreibweg geht durch `client.update`, auch einer ohne Entität."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    oid = "/1/60/4/51/114/0"
    client = _client([{"oid": oid, "fct_type": 7}])
    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update(oid, "1"))
    assert fehler.value.translation_key == "schreiben_fernzugriff"
    assert client.gesendet == []


def test_waehrend_des_einlesens_bleibt_der_kombikessel_gesperrt():
    """Ohne Geräteliste ist die Zahl der Kessel offen; im Zweifel wird gesperrt."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _client([])
    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update("/1/60/0/20/118/0", "1"))
    assert fehler.value.translation_key == "schreiben_beim_einlesen"
    assert client.gesendet == []

    client.devices = [_kessel(60)]
    client._geraete_waehrend_einlesen = [_kessel(60)]
    with pytest.raises(WindhagerWriteError):
        asyncio.run(client.update("/1/60/0/59/7/0", "1"))

    client._geraete_waehrend_einlesen = None
    asyncio.run(client.update("/1/60/0/59/7/0", "1"))
    assert client.gesendet == ["/1/60/0/59/7/0"]
