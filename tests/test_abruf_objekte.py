"""Zeitprogramme und Textobjekte im Abruf."""

from __future__ import annotations

import pytest

from . import anlagenkatalog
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
# Zeitprogramme: Ein Verbindungsfehler ist keine Auskunft der Anlage
# ---------------------------------------------------------------------------
def _programme(client, monkeypatch, antwort):
    client.time_programs = [
        {"oid": "/1/60/0/3/61/0", "type": "time_program"},
        {"oid": "/1/60/0/3/62/0", "type": "time_program"},
    ]
    client.devices = list(client.time_programs)

    async def fetch_object(oid):
        return antwort(oid)

    monkeypatch.setattr(client, "fetch_object", fetch_object)


BLOECKE = [{"weekdays": ["Mo"], "switchPoints": []}]


async def test_ohne_verbindung_bleiben_die_zeitprogramme(client, monkeypatch):
    _programme(client, monkeypatch, lambda _oid: (None, 0))

    assert await client._fetch_time_programs() == {}

    assert client._objects_supported is None
    assert len(client.devices) == 2
    assert len(client.time_programs) == 2


async def test_ohne_endpunkt_entfallen_die_zeitprogramme(client, monkeypatch):
    _programme(client, monkeypatch, lambda _oid: ({"reason": "unknown endpoint"}, 404))

    await client._fetch_time_programs()

    assert client._objects_supported is False
    assert client.devices == []


async def test_ein_teilausfall_behaelt_den_vorigen_stand(client, monkeypatch):
    _programme(
        client,
        monkeypatch,
        lambda oid: ({"value": BLOECKE}, 200) if oid.endswith("61/0") else (None, 0),
    )
    client._letzte_objekte = {"/1/60/0/3/62/0": BLOECKE}

    objekte = await client._fetch_time_programs()

    assert set(objekte) == {"/1/60/0/3/61/0", "/1/60/0/3/62/0"}


# ---------------------------------------------------------------------------
# object-Endpunkt: Eine Absage entscheidet erst nach einem vollen Durchlauf
# ---------------------------------------------------------------------------
def _stapelweise(client, monkeypatch, antwort):
    """Sechs Zeitprogramme, je Aufruf mit knappem Fenster genau ein Stapel."""
    import asyncio

    client.time_programs = [
        {"oid": f"/1/60/0/3/{60 + n}/0", "type": "time_program"} for n in range(6)
    ]
    client.devices = list(client.time_programs)

    async def fetch_object(oid):
        await asyncio.sleep(0.05)
        return antwort(oid)

    monkeypatch.setattr(client, "fetch_object", fetch_object)


async def _ein_stapel(client):
    import time

    await client._fetch_time_programs(time.monotonic() + 0.01)


async def test_absage_im_ersten_stapel_entscheidet_noch_nicht(client, monkeypatch):
    erster = {f"/1/60/0/3/{60 + n}/0" for n in range(3)}
    _stapelweise(
        client,
        monkeypatch,
        lambda oid: ({"reason": "gesperrt"}, 404) if oid in erster else ({"value": BLOECKE}, 200),
    )

    await _ein_stapel(client)

    assert client._objects_supported is None
    assert len(client.time_programs) == 6
    assert len(client.devices) == 6

    await _ein_stapel(client)

    assert client._objects_supported is True
    assert len(client.time_programs) == 6


async def test_absage_in_allen_stapeln_entscheidet_nach_dem_durchlauf(client, monkeypatch):
    _stapelweise(client, monkeypatch, lambda _oid: ({"reason": "unknown endpoint"}, 404))

    await _ein_stapel(client)

    assert client._objects_supported is None

    await _ein_stapel(client)

    assert client._objects_supported is False
    assert client.devices == []


# ---------------------------------------------------------------------------
# Textobjekte: beim Start und einmal am Tag, Zeitprogramme im trägen Takt
# ---------------------------------------------------------------------------
async def test_textobjekte_nur_beim_start_und_einmal_am_tag(client, monkeypatch):
    from custom_components.heatnexus.client.abrufumfang import TAG_S

    programm = {"oid": "/1/60/0/3/61/0", "type": "time_program"}
    text = {"oid": "/1/60/0/4/92/0", "type": "string_sensor", "objekt": True}
    client.time_programs, client.objekt_texte = [programm], [text]
    client.devices = [programm, text]
    gefragt: list[str] = []

    async def fetch_object(oid):
        gefragt.append(oid)
        return ({"value": BLOECKE if oid == programm["oid"] else "V1.0"}, 200)

    monkeypatch.setattr(client, "fetch_object", fetch_object)

    await client._fetch_time_programs()
    assert gefragt == [programm["oid"], text["oid"]]

    gefragt.clear()
    await client._fetch_time_programs()
    assert gefragt == [programm["oid"]]

    client._texte_angestanden -= TAG_S
    gefragt.clear()
    await client._fetch_time_programs()
    assert gefragt == [programm["oid"], text["oid"]]


async def test_ein_scheiterndes_textobjekt_wartet_auf_den_traegen_takt(client, monkeypatch):
    from custom_components.heatnexus.const import POLL_SLOW

    programm = {"oid": "/1/60/0/3/61/0", "type": "time_program"}
    text = {"oid": "/1/60/0/4/92/0", "type": "string_sensor", "objekt": True}
    client.time_programs, client.objekt_texte = [programm], [text]
    client.devices = [programm, text]
    gefragt: list[str] = []

    async def fetch_object(oid):
        gefragt.append(oid)
        return (None, 502) if oid == text["oid"] else ({"value": BLOECKE}, 200)

    monkeypatch.setattr(client, "fetch_object", fetch_object)
    await client.fetch_all()
    assert text["oid"] in gefragt

    # Zwischen zwei trägen Takten fragt kein Durchlauf das Textobjekt.
    gefragt.clear()
    for _ in range(client._takte()[POLL_SLOW] - 1):
        await client.fetch_all()
    assert gefragt == []

    await client.fetch_all()
    assert gefragt == [programm["oid"], text["oid"]]


# ---------------------------------------------------------------------------
# Schreiben ohne Antwort: Die Anlage kann das Programm trotzdem übernommen haben
# ---------------------------------------------------------------------------
def _schreiben_scheitert(client, monkeypatch, fehler):
    async def put(url, rumpf, oid):
        if isinstance(fehler, Exception):
            raise fehler
        return fehler, ""

    monkeypatch.setattr(client, "_put", put)


@pytest.mark.parametrize("ausfall", ["ohne Verbindung", "HTTP 500"])
async def test_ein_programm_ohne_antwort_wird_nachgelesen(client, monkeypatch, ausfall):
    from custom_components.heatnexus.exceptions import WindhagerWriteError, mit_text

    oid = "/1/60/0/3/61/0"
    gelesen: list[str] = []
    antwort = [({"value": BLOECKE}, 200)]

    def lesen(adresse):
        gelesen.append(adresse)
        return antwort[0]

    _programme(client, monkeypatch, lesen)
    fehler = mit_text(WindhagerWriteError, "schreiben_nicht_erreichbar", oid=oid, anlage="Haus")
    _schreiben_scheitert(client, monkeypatch, 500 if ausfall == "HTTP 500" else fehler)
    await client.fetch_all()
    gelesen.clear()

    with pytest.raises(WindhagerWriteError):
        await client.write_object(oid, {"value": []})
    # Schweigt die Anlage noch, liest der Durchlauf danach erneut.
    antwort[0] = (None, 0)
    await client.fetch_all()
    neu = [{"weekdays": ["Di"], "switchPoints": []}]
    antwort[0] = ({"value": neu}, 200)
    daten = await client.fetch_all()
    await client.fetch_all()

    assert gelesen == [oid, oid]
    assert daten["objects"][oid] == neu


async def test_ein_abgelehntes_programm_wird_nicht_nachgelesen(client, monkeypatch):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    gelesen: list[str] = []

    def lesen(adresse):
        gelesen.append(adresse)
        return {"value": BLOECKE}, 200

    _programme(client, monkeypatch, lesen)
    _schreiben_scheitert(client, monkeypatch, 409)
    await client.fetch_all()
    gelesen.clear()
    with pytest.raises(WindhagerWriteError):
        await client.write_object("/1/60/0/3/61/0", {"value": []})
    await client.fetch_all()

    assert gelesen == []


async def test_absagen_neben_fehlenden_antworten_entscheiden_nicht(client, monkeypatch):
    """Ein Teil lehnt ab, ein Teil antwortet nicht: Der Endpunkt kann trotzdem da sein."""
    _programme(
        client,
        monkeypatch,
        lambda oid: ({"reason": "gesperrt"}, 404) if oid.endswith("61/0") else (None, 0),
    )

    await client._fetch_time_programs()

    assert client._objects_supported is None
    assert len(client.devices) == 2


async def test_ohne_endpunkt_ist_nicht_jeder_durchlauf_ein_traeger(client, monkeypatch):
    client.time_programs = [{"oid": "/1/60/0/3/61/0", "type": "time_program"}]
    client._objects_supported = False
    client._tick = 1
    geprueft = []

    async def struktur(antwort):
        geprueft.append(antwort)

    monkeypatch.setattr(client, "_struktur_pruefen", struktur)
    await client._vor_den_werten(1, 0.0, None)

    assert geprueft == []


# ---------------------------------------------------------------------------
# Eine gespeicherte Absage gilt nur bis zum nächsten vollständigen Einlesen
# ---------------------------------------------------------------------------
async def _abgleich_nach_absage(client_module, mit_endpunkt: bool):
    """Eine Anlage mit gespeicherter Absage lädt und gleicht sich ab wie nach einem Update."""
    gelesen, _, _ = await anlagenkatalog.erkennen("uml-puffer", "betreiber")
    stand = gelesen.export_discovery() | {"objects_supported": False}
    client = client_module.WindhagerHttpClient(
        anlagenkatalog.HOST, "x", **anlagenkatalog.UMFAENGE["betreiber"]
    )
    spiel = anlagenkatalog.Nachspiel("uml-puffer")
    spiel.einsetzen(client)
    if not mit_endpunkt:
        spiel.daten["objekte"] = {}
    client.restore_discovery(stand)
    await client.async_init(erzwingen=True)
    return client


async def test_ein_abgleich_hebt_die_gespeicherte_absage_auf(client_module):
    client = await _abgleich_nach_absage(client_module, mit_endpunkt=True)

    await client.fetch_all()

    assert client._objects_supported is True
    assert client.time_programs
    assert {tp["oid"] for tp in client.time_programs} & set(client._letzte_objekte)


async def test_ohne_endpunkt_fragt_der_abgleich_nur_einen_durchlauf(client_module, monkeypatch):
    client = await _abgleich_nach_absage(client_module, mit_endpunkt=False)
    gefragt = []

    async def fetch_object(oid):
        gefragt.append(oid)
        return None, 404

    monkeypatch.setattr(client, "fetch_object", fetch_object)
    await client.fetch_all()
    assert gefragt
    assert client._objects_supported is False

    gefragt.clear()
    for _ in range(3):
        client._tick = 0
        await client.fetch_all()
    client.restore_discovery(client.export_discovery())
    await client.fetch_all()

    assert gefragt == []
