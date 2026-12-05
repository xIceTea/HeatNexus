"""Datenpunkte, die angezeigt, aber nicht geschrieben werden."""

from __future__ import annotations

import asyncio

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

# Abdruck aus `/1`: Knoten, dazu `Knoten/fctId/fctType` je Funktion.
EIN_KESSEL = ["60", "60/0/9", "60/4/7", "60/1/14"]
DUOWIN = ["60", "60/0/9", "65", "65/0/9"]


@pytest.fixture(scope="module")
def sperre():
    from custom_components.heatnexus.client import schreibsperre

    return schreibsperre


def test_fernzugriff_wird_nie_geschrieben(sperre):
    for fct_type in (7, 14):
        assert sperre.grund("51/114", fct_type, 1) == "schreiben_fernzugriff"


def test_an_zwei_kesseln_bleiben_kombikessel_uhrzeit_und_konfiguration_beim_bediengeraet(sperre):
    kessel = sperre.kesselzahl(DUOWIN)
    assert kessel == 2
    for gnmn in ("20/118", "2/72", "59/7"):
        assert sperre.grund(gnmn, 9, kessel) == "schreiben_zwei_kessel"


def test_an_einem_kessel_bleibt_alles_schreibbar(sperre):
    assert sperre.kesselzahl(EIN_KESSEL) == 1
    assert sperre.grund("59/7", 9, 1) is None
    assert sperre.grund("3/50", 9, 2) is None


def test_gas_oel_und_zusatzheizung_zaehlen_nicht_als_kessel(sperre):
    assert sperre.kesselzahl(["60", "60/0/9", "61", "61/0/6", "62", "62/0/8"]) == 1


def test_der_funktionstyp_kommt_aus_dem_abdruck(sperre):
    assert sperre.funktionstyp(EIN_KESSEL, "/1/60/4") == 7
    assert sperre.funktionstyp(EIN_KESSEL, "/1/61/0") is None


class _Verboten(list):
    """Eine Liste, die beim Durchlaufen scheitert."""

    def __iter__(self):
        raise AssertionError("durchsucht")


def _client(struktur: list[str] | None):
    """Ein Client ohne Anlage; jeder PUT wird nur gemerkt."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "x")
    client._struktur = struktur
    client.gesendet = []

    async def put(url, rumpf, oid):
        client.gesendet.append(oid)
        return 200, ""

    client._put = put
    return client


def _abgewiesen(client, oid: str) -> str:
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update(oid, "1"))
    return fehler.value.translation_key


def test_der_client_schreibt_den_fernzugriff_nicht():
    """Jeder Schreibweg geht durch `client.update`, auch einer ohne Entität."""
    client = _client(EIN_KESSEL)
    assert _abgewiesen(client, "/1/60/4/51/114/0") == "schreiben_fernzugriff"
    assert client.gesendet == []


def test_der_client_sperrt_die_kesselwerte_nur_an_mehreren_kesseln():
    client = _client(DUOWIN)
    assert _abgewiesen(client, "/1/65/0/59/7/0") == "schreiben_zwei_kessel"

    client._struktur = list(EIN_KESSEL)
    asyncio.run(client.update("/1/60/0/59/7/0", "1"))
    assert client.gesendet == ["/1/60/0/59/7/0"]


def test_ohne_bekannten_aufbau_bleiben_die_kesselwerte_gesperrt():
    client = _client(None)
    assert _abgewiesen(client, "/1/60/0/20/118/0") == "schreiben_aufbau_unbekannt"
    asyncio.run(client.update("/1/60/0/3/50/0", "1"))
    assert client.gesendet == ["/1/60/0/3/50/0"]


def test_ein_gewoehnliches_schreiben_durchsucht_nichts():
    client = _client(_Verboten(EIN_KESSEL))
    client.devices = _Verboten()
    asyncio.run(client.update("/1/60/0/3/50/0", "1"))
    assert client.gesendet == ["/1/60/0/3/50/0"]
