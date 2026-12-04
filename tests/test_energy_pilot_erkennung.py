"""Energy Pilot an der nachgespielten AeroWIN DELUXE: Schalter ohne Serviceebene, `59/99` und ihre erneute Suche."""

from __future__ import annotations

import logging

import pytest

from .anlagenkatalog import HOST, UMFAENGE, Nachspiel
from .conftest import requires_ha

pytestmark = requires_ha()

WP = "/1/60/0"
FEHLT_404 = (
    {"code": 404, "message": "Not Found", "reason": "Could not find requested resource"},
    404,
)
BETRIEBSWAHL = {
    "OID": f"{WP}/59/99/0",
    "groupNr": 59,
    "memberNr": 99,
    "name": "59-099",
    "value": "2",
    "enum": "[0,1,2,3]",
    "minValue": "0",
    "maxValue": "3",
    "step": "1",
    "typeId": 9,
    "unit": "",
    "writeProt": False,
}


def oid(gnmn: str) -> str:
    return f"{WP}/{gnmn}/0"


def _setzen(spiel: Nachspiel, adresse: str, wert: str) -> None:
    """Einen Wert in Menü und Einzelantwort zugleich ändern."""
    punkte = spiel.funktionen[WP]["datapoints"]
    if adresse in punkte:
        punkte[adresse] = {**punkte[adresse], "value": wert}
    daten, status = spiel.einzel[adresse]
    spiel.einzel[adresse] = ({**daten, "value": wert}, status)


async def _erkennen(umfang: str, energy_pilot: str = "0"):
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(HOST, "x", **UMFAENGE[umfang])
    spiel = Nachspiel("aerowin-deluxe")
    _setzen(spiel, oid("60/5"), energy_pilot)
    # Wie das Modul: Bei Energy Pilot aus kennt es die Betriebswahl nicht.
    spiel.einzel[oid("59/99")] = FEHLT_404
    spiel.einsetzen(client)
    await client.async_init_basic()
    await client.async_init()
    await client.fetch_all()
    return client, spiel


def _je_adresse(client) -> dict[str, dict]:
    return {
        d["oid"].removeprefix(f"{WP}/"): d
        for d in client.devices
        if str(d.get("oid") or "").startswith(WP)
    }


@pytest.mark.parametrize("umfang", sorted(UMFAENGE))
async def test_60_5_ist_ohne_serviceebene_eine_bedienbare_auswahl(umfang):
    client, _spiel = await _erkennen(umfang)
    schalter = _je_adresse(client)["60/5/0"]
    assert (schalter["type"], schalter["level"], schalter["schreibweg"]) == (
        "select",
        "operate",
        "energy_pilot",
    )
    assert schalter["id"] == "KAT11N060-0-60-5-0"


async def test_bei_energy_pilot_aus_fehlen_betriebswahl_und_einstellungen_ohne_meldung(caplog):
    caplog.set_level(logging.WARNING)
    client, _spiel = await _erkennen("betreiber")
    adressen = _je_adresse(client)
    assert "59/99/0" not in adressen
    assert "59/92/0" not in adressen
    assert not [r for r in caplog.records if "59/99" in r.getMessage()]


async def test_bei_energy_pilot_an_ist_die_betriebswahl_eine_auswahl():
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(HOST, "x", **UMFAENGE["betreiber"])
    spiel = Nachspiel("aerowin-deluxe")
    _setzen(spiel, oid("60/5"), "1")
    spiel.einzel[oid("59/99")] = (dict(BETRIEBSWAHL), 200)
    spiel.einsetzen(client)
    await client.async_init_basic()
    await client.async_init()
    adressen = _je_adresse(client)
    assert (adressen["59/99/0"]["type"], adressen["59/99/0"]["level"]) == ("select", "operate")
    assert "59/92/0" in adressen


async def test_eine_spaeter_antwortende_betriebswahl_wird_ohne_rediscover_eingelesen():
    """Nach Aus/Ein der Wärmepumpe kennt das Modul `59/99`; der langsame Takt findet sie."""
    client, spiel = await _erkennen("betreiber", energy_pilot="1")
    assert "59/99/0" not in _je_adresse(client)
    await client._schaltwerte_pruefen()
    assert client._struktur_geaendert is False
    spiel.einzel[oid("59/99")] = (dict(BETRIEBSWAHL), 200)
    await client._schaltwerte_pruefen()
    assert client._struktur_geaendert is True
    client._struktur_geaendert = False
    await client.async_init(erzwingen=True)
    assert _je_adresse(client)["59/99/0"]["type"] == "select"


async def test_bei_energy_pilot_aus_wird_die_betriebswahl_nicht_gesucht():
    client, spiel = await _erkennen("betreiber")
    spiel.anfragen.clear()
    await client._schaltwerte_pruefen()
    assert not [u for u, _ in spiel.anfragen if "/59/99/" in u]
