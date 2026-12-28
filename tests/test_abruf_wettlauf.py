"""Was während eines Durchlaufs neuer gelesen wird, überschreibt der Durchlauf nicht."""

from __future__ import annotations

import asyncio

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

SOLL, LANGSAM = "/1/60/0/3/50/0", "/1/60/0/0/7/0"
PROGRAMME = [f"/1/60/0/3/{n}/0" for n in range(61, 67)]


def _bloecke(zeit: str) -> list[dict]:
    return [{"weekdays": ["Mo"], "switchPoints": [{"time": zeit, "value": 1}]}]


class Halt:
    """Hält eine Anfrage an, bis der Test sie freigibt."""

    def __init__(self) -> None:
        """Noch nicht erreicht, noch nicht freigegeben."""
        self.erreicht, self.weiter = asyncio.Event(), asyncio.Event()

    async def warten(self) -> None:
        self.erreicht.set()
        await self.weiter.wait()


@pytest.fixture
def client():
    from custom_components.heatnexus.client import WindhagerHttpClient

    c = WindhagerHttpClient("192.0.2.10", "geheim")
    c.neuron_by_node = {"60": "0000ABCD1234"}
    c.oids = set()

    async def ohne_anlage(url, semaphore=None, frist=None):
        return None, 599

    c._get = ohne_anlage
    return c


def _programme(client, oids) -> None:
    client.devices = [{"oid": oid, "type": "time_program"} for oid in oids]
    client._compute_poll_oids()


async def test_ein_gespeichertes_zeitprogramm_bleibt(client):
    """Der Nutzer speichert, während der träge Takt noch andere Programme liest."""
    stand = {oid: _bloecke("06:00") for oid in PROGRAMME}
    _programme(client, PROGRAMME)
    halt = None

    async def fetch_object(oid):
        wert = stand[oid]
        if halt and oid == PROGRAMME[-1]:
            await halt.warten()
        return {"value": wert}, 200

    client.fetch_object = fetch_object
    await client.fetch_all()
    halt = Halt()
    client._tick = client._takte()["slow"]
    lauf = asyncio.create_task(client.fetch_all())
    await asyncio.wait_for(halt.erreicht.wait(), 5)
    stand[PROGRAMME[0]] = _bloecke("09:00")
    await client.refresh_object(PROGRAMME[0])
    halt.weiter.set()

    assert (await lauf)["objects"][PROGRAMME[0]] == _bloecke("09:00")


async def test_ein_neu_eingelesenes_zeitprogramm_bleibt_im_abruf(client):
    """Das Einlesen im Hintergrund endet, während der Durchlauf Programme liest."""
    _programme(client, PROGRAMME[:1])

    async def fetch_object(oid):
        if len(client.devices) == 1:
            _programme(client, PROGRAMME[:2])
        return {"value": _bloecke("06:00")}, 200

    client.fetch_object = fetch_object
    await client.fetch_all()
    client._tick = client._takte()["slow"]

    assert set((await client.fetch_all())["objects"]) == set(PROGRAMME[:2])


async def test_ein_bestaetigter_schreibwert_bleibt(client):
    """Der Block hat den Stellwert vor dem Schreiben gelesen und wartet noch auf eine andere Adresse."""
    client.poll_oids = {SOLL, LANGSAM}
    client._plan_profil = client.profil
    anlage, halt, gelesen = {SOLL: "1", LANGSAM: "60.0"}, Halt(), asyncio.Event()

    async def fetch_oid(oid):
        wert = anlage[oid]
        if oid == LANGSAM:
            await halt.warten()
        else:
            gelesen.set()
        return oid, wert

    client._fetch_oid = fetch_oid
    lauf = asyncio.create_task(client.fetch_all())
    await asyncio.wait_for(asyncio.gather(halt.erreicht.wait(), gelesen.wait()), 5)
    anlage[SOLL] = "2"
    client.vormerken(SOLL, "2")
    assert await client.fetch_oids([SOLL]) == {SOLL: "2"}
    halt.weiter.set()

    assert (await lauf)["oids"] == {SOLL: "2", LANGSAM: "60.0"}


@pytest.mark.parametrize("bestaetigt", [True, False])
async def test_eine_spaete_sammellesung_ersetzt_den_schreibwert_nicht(client, bestaetigt):
    """Die Abfragetaste beginnt vor dem Schreiben und endet nach ihm."""
    client.poll_oids = {SOLL, LANGSAM}
    client._plan_profil = client.profil
    client._letzte_werte[SOLL] = "2"
    anlage, halt, gelesen = {SOLL: "1", LANGSAM: "60.0"}, Halt(), asyncio.Event()

    async def fetch_oid(oid):
        wert = anlage[oid]
        if oid == LANGSAM:
            await halt.warten()
        else:
            gelesen.set()
        return oid, wert

    client._fetch_oid = fetch_oid
    taste = asyncio.create_task(client.fetch_oids([SOLL, LANGSAM]))
    await asyncio.wait_for(asyncio.gather(halt.erreicht.wait(), gelesen.wait()), 5)
    anlage[SOLL] = "2"
    client.vormerken(SOLL, "2")
    if bestaetigt:
        await client.fetch_oids([SOLL])
    halt.weiter.set()

    assert (await taste)[LANGSAM] == "60.0"
    assert client.gemeldeter_wert(SOLL) == "2"


async def test_die_spaeter_begonnene_lesung_gilt(client):
    """Zwei Lesungen derselben Adresse: Die frühere endet zuerst, die spätere bringt den neuen Wert."""
    client.poll_oids = {SOLL}
    client._plan_profil = client.profil
    antworten = [("1", Halt()), ("2", Halt())]
    offen = list(antworten)

    async def fetch_oid(oid):
        wert, halt = offen.pop(0)
        await halt.warten()
        return oid, wert

    client._fetch_oid = fetch_oid
    laeufe = []
    for _, halt in antworten:
        laeufe.append(asyncio.create_task(client.fetch_oids([SOLL])))
        await asyncio.wait_for(halt.erreicht.wait(), 5)
    for lauf, (_, halt) in zip(laeufe, antworten, strict=True):
        halt.weiter.set()
        await lauf

    assert client.gemeldeter_wert(SOLL) == "2"


async def test_eine_zurueckgesetzte_stoerung_bleibt_zurueckgesetzt(client):
    """Die Störung wird zurückgesetzt, während der Durchlauf nach den Meldungen Werte liest."""
    client.devices = [{"type": "device_status", "id": "x", "device_id": "g"}]
    client.poll_oids = {LANGSAM}
    client._plan_profil = client.profil
    eintrag = {
        "id": 154,
        "nodeId": 60,
        "code": 346,
        "symbol": "E",
        "FE01Msg": "PUR 09E346",
        "active": True,
        "status": "new",
        "subnet": 1,
        "timestamp": "2026-10-14 21:33:00",
        "lastRxTime": "2026-10-14 21:33:25",
    }
    anlage, halt = {"liste": [eintrag], "meldung": "PUR 09E346"}, Halt()

    async def get(url, semaphore=None, frist=None):
        if url.endswith("/fehlerlog"):
            return list(anlage["liste"]), 200
        if url.endswith("/heartbeat"):
            return {"peerId": 60, "subnet": 1}, 200
        if url.endswith("/lookup/1"):
            return [{"nodeId": 60, "FE01msg": anlage["meldung"]}], 200
        if url.endswith(LANGSAM):
            await halt.warten()
            return {"value": "61.0"}, 200
        return None, 404

    client._get = get
    lauf = asyncio.create_task(client.fetch_all())
    await asyncio.wait_for(halt.erreicht.wait(), 5)
    anlage.update(liste=[], meldung="PUR 09  OK")
    await client._fetch_stoerspeicher(await client._fetch_status())
    halt.weiter.set()
    daten = await lauf

    assert daten["status"] == {"60": "PUR 09  OK"}
    assert daten["stoerspeicher"] == []


LAUFZEIT = "/1/60/0/2/81/0"


def _staende(client, *staende):
    ergebnis = []
    for stand in staende:
        client._gelesenes_uebernehmen([(LAUFZEIT, stand)])
        ergebnis.append(client._letzte_werte[LAUFZEIT])
    return ergebnis


def test_eine_einzelne_falsche_null_erreicht_den_zaehler_nicht(client):
    """`2/81` Betriebsstunden läuft nur aufwärts; ein Aussetzer zählte sonst alles doppelt."""
    assert _staende(client, "10000", "10003", "0") == ["10000", "10003", "10003"]
    assert LAUFZEIT in client._rest
    assert _staende(client, "10003", "10004") == ["10003", "10004"]


def test_ein_bestaetigter_neubeginn_gilt(client):
    """Nach dem Tausch der Platine beginnt das Zählwerk von vorn."""
    assert _staende(client, "10003", "0", "0", "1") == ["10003", "10003", "0", "1"]


def test_ein_messwert_darf_sofort_fallen(client):
    client._gelesenes_uebernehmen([("/1/60/0/0/7/0", "70")])
    client._gelesenes_uebernehmen([("/1/60/0/0/7/0", "0")])
    assert client._letzte_werte["/1/60/0/0/7/0"] == "0"


@pytest.mark.parametrize("wert", ["nan", "inf", "-inf"])
def test_was_keine_endliche_zahl_ist_zaehlt_als_fehlend(client, wert):
    assert client._wert_oder_none(wert) is None


def test_eine_leermarke_vor_der_null_hebelt_die_bestaetigung_nicht_aus(client):
    assert _staende(client, "10003", None, "0", "10004") == ["10003", None, None, "10004"]


@pytest.mark.parametrize("wert", ["01E40000", "0501340e1234"])
def test_ein_hextext_bleibt_erhalten(client, wert):
    assert client._wert_oder_none(wert) == wert


@pytest.mark.parametrize(
    ("oid", "einheit", "geschuetzt"),
    [
        ("/1/60/0/52/81/0", "kWh", True),
        ("/1/60/0/43/17/0", "kg", False),
        ("/1/60/0/23/103/0", "kg", True),
    ],
)
def test_welche_zaehler_eine_bestaetigung_brauchen(client, oid, einheit, geschuetzt):
    """Eine Restmenge in kg zählt abwärts, ein Energiezähler nicht."""
    client.devices = [
        {
            "id": "z",
            "oid": oid,
            "type": "sensor",
            "fct_type": 9,
            "state_class": "total_increasing",
            "unit": einheit,
        }
    ]
    client._compute_poll_oids()
    client._gelesenes_uebernehmen([(oid, "5000")])
    client._gelesenes_uebernehmen([(oid, "0")])
    assert client._letzte_werte[oid] == ("5000" if geschuetzt else "0")
