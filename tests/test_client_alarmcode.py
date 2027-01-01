"""Ohne Gerätemeldungen und Störspeicher entsteht die Meldung des Kessels aus `2/0` Alarmcode."""

from __future__ import annotations

import pytest

from .anlagenkatalog import erkennen
from .conftest import requires_ha

pytestmark = requires_ha()

ALARMCODE = "/1/60/0/2/0/0"


async def _kessel(code: str | None, vorhanden: bool | None = False):
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.stoerspeicher_vorhanden = vorhanden
    client._letzte_werte[ALARMCODE] = code
    return client


@pytest.mark.parametrize(
    ("code", "meldung"),
    [
        ("0", "OK"),
        ("65535", "OK"),
        ("346", "E346"),
        ("101", "A101"),
        ("524", "I524"),
        ("9", "A009"),
        ("998", "E998"),
    ],
)
async def test_der_alarmcode_wird_zur_geraetemeldung(code, meldung):
    client = await _kessel(code)
    assert client.meldungen_ergaenzen({}, None) == {"60": meldung}


async def test_ohne_gelesenen_alarmcode_gibt_es_keine_auskunft():
    client = await _kessel(None)
    assert client.meldungen_ergaenzen({}, None) == {}


async def test_vorhandene_meldungen_bleiben_unveraendert():
    client = await _kessel("346")
    assert client.meldungen_ergaenzen({"60": "PUR 09  OK"}, None) == {"60": "PUR 09  OK"}
    assert client.meldungen_ergaenzen({}, []) == {}


async def test_vor_der_antwort_des_stoerspeichers_wird_nichts_abgeleitet():
    client = await _kessel("346", vorhanden=None)
    assert client.meldungen_ergaenzen({}, None) == {}


async def test_abruf_und_nachlesen_liefern_die_abgeleitete_meldung(monkeypatch):
    client = await _kessel("346")

    async def ohne_antwort(*_args, **_kwargs):
        return None

    async def ohne_meldungen():
        client._letzte_meldungen = {}
        return {}, None

    async def nichts_gelesen(*_args, **_kwargs):
        return set(), 0

    monkeypatch.setattr(client, "_fetch_stoerspeicher", ohne_antwort)
    monkeypatch.setattr(client, "_meldungen_lesen", ohne_meldungen)
    monkeypatch.setattr(client, "_lese_faellige", nichts_gelesen)
    assert (await client.fetch_all())["status"] == {"60": "E346"}
    assert await client.meldungsliste_nachlesen() == ({"60": "E346"}, None)
