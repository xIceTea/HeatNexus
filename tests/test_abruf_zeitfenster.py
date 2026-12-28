"""Das Zeitfenster eines Abrufdurchlaufs."""

from __future__ import annotations

import time

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def client_module():
    from custom_components.heatnexus import client

    return client


@pytest.fixture
def client(client_module):
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")
    c.neuron_by_node = {"60": "0000ABCD1234"}

    async def ohne_anlage(url, semaphore=None, frist=None):
        return None, 599

    c._get = ohne_anlage
    c.oids = set()
    return c


def _anlage(client, monkeypatch, antworten: dict):
    """Jede Adresse liefert ihren Wert aus `antworten`; fehlt sie, scheitert sie."""
    from custom_components.heatnexus.client.gemeinsam import FEHLGESCHLAGEN

    gefragt: list[str] = []

    async def fetch_oid(oid):
        gefragt.append(oid)
        return oid, antworten.get(oid, FEHLGESCHLAGEN)

    monkeypatch.setattr(client, "_fetch_oid", fetch_oid)
    return gefragt


# ---------------------------------------------------------------------------
# Zeitfenster: ein Block, der nicht mehr passt, wird nicht begonnen
# ---------------------------------------------------------------------------
@pytest.fixture
def uhr(monkeypatch):
    stand = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: stand[0])
    return stand


async def test_ein_block_wird_nach_der_gemessenen_dauer_bemessen(client, monkeypatch, uhr):
    """Bekannt ist eine Sekunde je Wert; nach zwölf Sekunden passen noch drei."""
    from custom_components.heatnexus.const import POLL_BLOCK

    gelesen: list[str] = []

    async def fetch_oid(oid):
        uhr[0] += 1.0
        gelesen.append(oid)
        return oid, "1"

    monkeypatch.setattr(client, "_fetch_oid", fetch_oid)
    client.poll_oids = {f"/oid/{nummer:02d}" for nummer in range(40)}
    client.poll_class = dict.fromkeys(client.poll_oids, "fast")

    await client.fetch_all(budget=POLL_BLOCK + 3)

    assert len(gelesen) == POLL_BLOCK + 3
    assert uhr[0] <= 1000.0 + POLL_BLOCK + 3


async def test_gelesene_werte_bleiben_auch_bei_abbruch(client, monkeypatch):
    """Bricht der Coordinator den Durchlauf ab, ist das Gelesene schon im Bestand."""
    import asyncio

    from custom_components.heatnexus.const import POLL_BLOCK

    zaehler = [0]

    async def fetch_oid(oid):
        zaehler[0] += 1
        if zaehler[0] > POLL_BLOCK:
            raise asyncio.CancelledError
        return oid, "1"

    monkeypatch.setattr(client, "_fetch_oid", fetch_oid)
    client.poll_oids = {f"/oid/{nummer:02d}" for nummer in range(40)}
    client.poll_class = dict.fromkeys(client.poll_oids, "fast")

    with pytest.raises(asyncio.CancelledError):
        await client.fetch_all()

    assert len(client._letzte_werte) == POLL_BLOCK
    assert len(client._rest) == 40 - POLL_BLOCK


# ---------------------------------------------------------------------------
# Noch offen: nur was das Zeitfenster nicht mehr gelesen hat
# ---------------------------------------------------------------------------
async def test_eine_misslungene_lesung_bleibt_nicht_offen(client, monkeypatch):
    client.poll_oids = {"/oid/a", "/oid/b"}
    client.poll_class = dict.fromkeys(client.poll_oids, "fast")
    _anlage(client, monkeypatch, {"/oid/a": "1"})

    await client.fetch_all()

    assert "/oid/b" in client._rest
    assert client.noch_offen == 0


async def test_das_zeitfenster_laesst_die_ungelesenen_offen(client, monkeypatch, uhr):
    from custom_components.heatnexus.const import POLL_BLOCK

    async def fetch_oid(oid):
        uhr[0] += 1.0
        return oid, "1"

    monkeypatch.setattr(client, "_fetch_oid", fetch_oid)
    client.poll_oids = {f"/oid/{nummer:02d}" for nummer in range(40)}
    client.poll_class = dict.fromkeys(client.poll_oids, "fast")

    await client.fetch_all(budget=POLL_BLOCK + 3)

    assert client.noch_offen == 40 - (POLL_BLOCK + 3)


async def test_ein_abgebrochener_abruf_laesst_den_rest_offen(client, monkeypatch):
    import asyncio

    from custom_components.heatnexus.const import POLL_BLOCK

    zaehler = [0]

    async def fetch_oid(oid):
        zaehler[0] += 1
        if zaehler[0] > POLL_BLOCK:
            raise asyncio.CancelledError
        return oid, "1"

    monkeypatch.setattr(client, "_fetch_oid", fetch_oid)
    client.poll_oids = {f"/oid/{nummer:02d}" for nummer in range(40)}
    client.poll_class = dict.fromkeys(client.poll_oids, "fast")

    with pytest.raises(asyncio.CancelledError):
        await client.fetch_all()

    assert client.noch_offen == 40 - POLL_BLOCK


async def test_eine_neu_angemeldete_adresse_zaehlt_nicht_als_offen(client, monkeypatch):
    client.poll_oids = {"/oid/a"}
    client.poll_class = {"/oid/a": "fast"}
    _anlage(client, monkeypatch, {"/oid/a": "1"})
    await client.fetch_all()

    client.register_poll_oid("/oid/neu")

    assert client.noch_offen == 0


async def test_ein_abruf_ohne_werte_erbt_keinen_alten_rest(client, monkeypatch):
    client._ungelesen = 7

    async def scheitert():
        raise RuntimeError("keine Antwort")

    monkeypatch.setattr(client, "_meldungen_lesen", scheitert)
    with pytest.raises(RuntimeError):
        await client.fetch_all()

    assert client.noch_offen == 0


async def test_ein_abbruch_vor_den_werten_laesst_das_faellige_offen(client, monkeypatch):
    """Der Zähler rückt vor dem Lesen weiter; träge Adressen warteten sonst eine volle Runde."""
    import asyncio

    from custom_components.heatnexus.const import POLL_SLOW

    client.poll_oids = {"/oid/fast", "/oid/slow"}
    client.poll_class = {"/oid/fast": "fast", "/oid/slow": "slow"}
    gefragt = _anlage(client, monkeypatch, {"/oid/fast": "1", "/oid/slow": "1"})
    await client.fetch_all()
    client._tick = client._takte()[POLL_SLOW]
    gefragt.clear()

    lesen = client._meldungen_lesen

    async def haengt():
        raise asyncio.CancelledError

    monkeypatch.setattr(client, "_meldungen_lesen", haengt)
    with pytest.raises(asyncio.CancelledError):
        await client.fetch_all()
    assert gefragt == []

    monkeypatch.setattr(client, "_meldungen_lesen", lesen)
    await client.fetch_all()
    assert "/oid/slow" in gefragt


# ---------------------------------------------------------------------------
# Langsame Steuerung: Eine hängende Adresse kostet nicht den Durchlauf
# ---------------------------------------------------------------------------
async def test_eine_haengende_adresse_haelt_die_uebrigen_nicht_auf(client, monkeypatch):
    import asyncio

    gefragt: list[str] = []

    async def fetch_oid(oid):
        gefragt.append(oid)
        if oid == "/oid/00":
            await asyncio.sleep(60)
        return oid, "1"

    monkeypatch.setattr(client, "_fetch_oid", fetch_oid)
    client.poll_oids = {f"/oid/{nummer:02d}" for nummer in range(40)}
    client.poll_class = dict.fromkeys(client.poll_oids, "fast")

    await client.fetch_all(budget=0.3)
    assert len(client._letzte_werte) == 14
    assert "/oid/00" in client._rest

    gefragt.clear()
    client._sekunden_je_wert = None
    await client.fetch_all(budget=0.3)
    assert gefragt[-1] == "/oid/00"
    assert len(client._letzte_werte) == 39


async def test_ohne_jede_antwort_im_zeitfenster_ist_der_durchlauf_gescheitert(client, monkeypatch):
    import asyncio

    from custom_components.heatnexus.client import abruf

    async def fetch_oid(oid):
        await asyncio.sleep(60)

    monkeypatch.setattr(abruf, "BLOCK_MINDESTFRIST", 0.05)
    monkeypatch.setattr(client, "_fetch_oid", fetch_oid)
    client.poll_oids = {"/oid/a", "/oid/b"}
    client.poll_class = dict.fromkeys(client.poll_oids, "fast")

    with pytest.raises(TimeoutError):
        await client.fetch_all(budget=0.1)
    assert client._rest == {"/oid/a", "/oid/b"}


async def test_eine_anfrage_im_abruf_hat_eine_eigene_frist(client):
    from custom_components.heatnexus.const import LESE_TIMEOUT

    fristen = []

    async def get(url, semaphore=None, frist=None):
        fristen.append(frist)
        return {"value": "1"}, 200

    client._get = get
    assert await client._fetch_oid("/1/60/0/0/0/0") == ("/1/60/0/0/0/0", "1")
    assert fristen == [LESE_TIMEOUT]
