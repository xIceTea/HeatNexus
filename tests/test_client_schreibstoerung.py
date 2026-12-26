"""Jeder Schreibweg des Clients gegen jede Störung der Steuerung.

Ein kleiner Server nimmt die Schreibaufträge an und stört sie auf Wunsch. Danach gilt immer:
Der Fehler kommt übersetzt an, der Wert steht nicht als geschrieben da, und der nächste Auftrag
geht durch.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from .conftest import requires_digest_auth, requires_ha

pytestmark = [requires_ha(), requires_digest_auth()]

WERT = "/1/15/0/3/51/0"
ZAEHLER = "/1/60/0/2/80/0"
PROGRAMM = "/1/15/0/3/61/0"

# Was aus der Störung wird: abgelehnt, keine verwertbare Antwort oder nicht erreichbar.
STOERUNGEN = {
    "401": "anmeldung",
    "403": "abgelehnt",
    "404": "abgelehnt",
    "409": "abgelehnt",
    "500": "ohne_antwort",
    "503": "ohne_antwort",
    "abbruch": "nicht_erreichbar",
    "halbe_antwort": "nicht_erreichbar",
    "stille": "nicht_erreichbar",
}


def _meldungen(abgelehnt: str) -> dict[str, str]:
    return {
        "anmeldung": "anmeldung_abgewiesen",
        "abgelehnt": abgelehnt,
        "ohne_antwort": "schreiben_ohne_antwort",
        "nicht_erreichbar": "schreiben_nicht_erreichbar",
    }


STOERSPEICHER = {
    "anmeldung": "stoerspeicher_abgelehnt",
    "abgelehnt": "stoerspeicher_abgelehnt",
    "ohne_antwort": "stoerspeicher_abgelehnt",
    "nicht_erreichbar": "stoerspeicher_nicht_erreichbar",
}


async def _ruecknahme(client):
    async def beginnen(stand: float, ziel: float) -> None:
        """Der Beginn wird hier nicht gesichert."""

    await client.nachtrag_zuruecknehmen(ZAEHLER, lambda stand: (stand, 20.0), beginnen)


WEGE = {
    "wert": (lambda c: c.update(WERT, "21.5"), _meldungen("wert_abgelehnt")),
    "zaehler": (lambda c: c.update(ZAEHLER, "120"), _meldungen("wert_abgelehnt")),
    "ruecknahme": (_ruecknahme, _meldungen("wert_abgelehnt")),
    "programm": (
        lambda c: c.write_object(PROGRAMM, {"value": []}),
        _meldungen("zeitprogramm_abgelehnt"),
    ),
    "quittieren": (lambda c: c.stoerung_quittieren(7), STOERSPEICHER),
    "zuruecksetzen": (lambda c: c.stoerung_zuruecksetzen(7), STOERSPEICHER),
    "loeschen": (lambda c: c.stoerung_loeschen(7), STOERSPEICHER),
}


@pytest.fixture
async def steuerung(aiohttp_server, socket_enabled, monkeypatch):
    """Server und Client; `stoerung` gilt für jeden Schreibauftrag, Lesen gelingt immer."""
    from aiohttp import web

    from custom_components.heatnexus.client import WindhagerHttpClient, transport

    for name in ("SCHREIB_WIEDERHOLPAUSE_S", "NACHFASS_INTERVALL"):
        monkeypatch.setattr(transport, name, 0)
    for name in ("SCHREIB_TIMEOUT", "ANFRAGE_TIMEOUT"):
        monkeypatch.setattr(transport, name, 0.3)
    stand = SimpleNamespace(stoerung=None, auftraege=0)

    async def antworten(request: web.Request) -> web.StreamResponse:
        if request.method == "GET":
            zaehler = {"value": "100", "writeProt": False, "minValue": "0", "maxValue": "65534"}
            return web.json_response(zaehler)
        await request.read()
        stand.auftraege += 1
        if stand.stoerung is None:
            return web.json_response({})
        if stand.stoerung == "stille":
            await asyncio.sleep(1)
        elif stand.stoerung == "abbruch":
            request.transport.close()
        elif stand.stoerung == "halbe_antwort":
            antwort = web.StreamResponse(status=500, headers={"Content-Length": "100"})
            await antwort.prepare(request)
            await antwort.write(b"{")
            request.transport.close()
            return antwort
        else:
            return web.json_response({"error": "x"}, status=int(stand.stoerung))
        return web.Response()

    app = web.Application()
    app.router.add_route("*", "/{pfad:.*}", antworten)
    server = await aiohttp_server(app)
    stand.client = WindhagerHttpClient(f"{server.host}:{server.port}", "geheim")
    stand.client.time_programs = [{"oid": PROGRAMM}]
    stand.nachgelesen = []
    monkeypatch.setattr(stand.client, "nachholen", stand.nachgelesen.extend)
    monkeypatch.setattr(stand.client, "programm_nachholen", stand.nachgelesen.append)
    yield stand
    await stand.client.close()


@pytest.mark.parametrize("stoerung", STOERUNGEN)
@pytest.mark.parametrize("weg", WEGE)
async def test_eine_stoerung_kommt_uebersetzt_an_und_hinterlaesst_nichts(steuerung, weg, stoerung):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = steuerung.client
    schreiben, meldungen = WEGE[weg]
    art = STOERUNGEN[stoerung]
    steuerung.stoerung = stoerung

    with pytest.raises(WindhagerWriteError) as fehler:
        await schreiben(client)

    assert fehler.value.translation_key == meldungen[art]
    assert client._vorgemerkt == {}
    assert not getattr(client, "schreibvorgaenge", ())
    # Ohne Antwort kann der Wert trotzdem stehen: Er wird nachgelesen, ein Nachtrag bleibt offen.
    offen = art in ("ohne_antwort", "nicht_erreichbar")
    adressen = {
        "wert": {WERT},
        "zaehler": {ZAEHLER},
        "ruecknahme": {ZAEHLER},
        "programm": {PROGRAMM},
    }
    assert set(steuerung.nachgelesen) == (adressen.get(weg, set()) if offen else set())
    assert set(client._nachtraege) == (
        {ZAEHLER} if offen and weg in ("zaehler", "ruecknahme") else set()
    )

    # Keine Sperre bleibt hängen: Ein anderer Auftrag geht gleich danach durch.
    steuerung.stoerung = None
    async with asyncio.timeout(5):
        await client.update(WERT, "20.0")
    assert client._vorgemerkt[WERT][0] == "20.0"


@pytest.mark.parametrize("weg", ["wert", "zaehler", "programm"])
async def test_nur_ein_gateway_fehler_wird_wiederholt(steuerung, weg):
    from custom_components.heatnexus.const import SCHREIB_WIEDERHOLUNGEN
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    schreiben, _ = WEGE[weg]
    for stoerung, auftraege in (("404", 1), ("500", 1), ("503", SCHREIB_WIEDERHOLUNGEN + 1)):
        steuerung.stoerung, steuerung.auftraege = stoerung, 0
        steuerung.client._nachtraege.clear()
        with pytest.raises(WindhagerWriteError):
            await schreiben(steuerung.client)
        assert steuerung.auftraege == auftraege, stoerung
