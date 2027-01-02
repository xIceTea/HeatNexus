"""Digest-Anmeldung an der Anlage.

Bis 1.5.0 lag dafür eine eigene Datei im Projekt, abgeleitet von `requests`.
Jetzt macht es aiohttp selbst — und das ist der Grund für diesen Test: Die
Anmeldung ist der einzige Weg zur Anlage. Fällt sie aus, antwortet die
Steuerung auf **jede** Anfrage mit `401`, und die Integration steht still.

Geprüft wird gegen einen kleinen Server, der sich genauso verhält wie die
Steuerung: erst eine Aufforderung (`401` mit `WWW-Authenticate: Digest`), dann
die Antwort nur, wenn die Rückgabe stimmt.
"""

from __future__ import annotations

import hashlib

import pytest

from .conftest import requires_digest_auth, requires_ha

pytestmark = [requires_ha(), requires_digest_auth()]

BENUTZER = "USER"
PASSWORT = "geheim"
NONCE = "dcd98b7102dd2f0e8b11d0f600bfb0c093"
REALM = "Windhager"


def _erwartete_antwort(methode: str, pfad: str, nonce_count: str, cnonce: str, qop: str) -> str:
    """Die Rückgabe, die ein richtig rechnender Client schicken muss."""
    ha1 = hashlib.md5(f"{BENUTZER}:{REALM}:{PASSWORT}".encode()).hexdigest()
    ha2 = hashlib.md5(f"{methode}:{pfad}".encode()).hexdigest()
    if qop:
        return hashlib.md5(f"{ha1}:{NONCE}:{nonce_count}:{cnonce}:{qop}:{ha2}".encode()).hexdigest()
    return hashlib.md5(f"{ha1}:{NONCE}:{ha2}".encode()).hexdigest()


def _kopf_zerlegen(kopf: str) -> dict[str, str]:
    felder = {}
    for teil in kopf.removeprefix("Digest ").split(","):
        if "=" not in teil:
            continue
        schluessel, wert = teil.split("=", 1)
        felder[schluessel.strip()] = wert.strip().strip('"')
    return felder


@pytest.fixture
async def anlage(aiohttp_server, socket_enabled):
    """Ein Server, der sich wie die Steuerung anmelden lässt."""
    from aiohttp import web

    versuche: list[str] = []

    async def datenpunkt(request: web.Request) -> web.Response:
        kopf = request.headers.get("Authorization", "")
        versuche.append(kopf)
        if not kopf.startswith("Digest "):
            return web.Response(
                status=401,
                headers={
                    "WWW-Authenticate": (
                        f'Digest realm="{REALM}", qop="auth", nonce="{NONCE}", '
                        'opaque="5ccc069c403ebaf9f0171e9517f40e41"'
                    )
                },
            )
        felder = _kopf_zerlegen(kopf)
        erwartet = _erwartete_antwort(
            request.method,
            request.path_qs,
            felder.get("nc", ""),
            felder.get("cnonce", ""),
            felder.get("qop", ""),
        )
        if felder.get("response") != erwartet:
            return web.Response(status=401, text="falsche Antwort")
        return web.json_response({"OID": "/1/15/0/0/0/0", "value": "12.5"})

    app = web.Application()
    app.router.add_get("/api/1.0/lookup/1/15/0/0/0/0", datenpunkt)
    server = await aiohttp_server(app)
    server.versuche = versuche
    return server


async def test_die_anlage_laesst_sich_anmelden(anlage):
    """Der ganze Weg: Aufforderung, Rückgabe, Nutzdaten."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(f"{anlage.host}:{anlage.port}", PASSWORT, username=BENUTZER)
    try:
        daten, status = await client._get(
            f"http://{anlage.host}:{anlage.port}/api/1.0/lookup/1/15/0/0/0/0"
        )
    finally:
        await client.close()

    assert status == 200
    assert daten["value"] == "12.5"
    # Erst ohne Anmeldung, dann mit: Genau so verhält sich auch die Steuerung.
    assert anlage.versuche[0] == ""
    assert anlage.versuche[-1].startswith("Digest ")


async def test_falsches_passwort_kommt_nicht_durch(anlage):
    """Die Gegenprobe.

    Ohne sie wäre der Test oben wertlos: Er bliebe auch dann grün, wenn der
    Server die Anmeldung gar nicht prüfte.
    """
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(f"{anlage.host}:{anlage.port}", "falsch", username=BENUTZER)
    try:
        _, status = await client._get(
            f"http://{anlage.host}:{anlage.port}/api/1.0/lookup/1/15/0/0/0/0"
        )
    finally:
        await client.close()

    assert status == 401


async def test_jeder_sendeversuch_zaehlt_auch_die_aufforderung(anlage):
    """Das InfoWIN Touch protokolliert auch die 401; danach meldet sich der Client gleich mit an."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(f"{anlage.host}:{anlage.port}", PASSWORT, username=BENUTZER)
    url = f"http://{anlage.host}:{anlage.port}/api/1.0/lookup/1/15/0/0/0/0"
    try:
        await client._get(url)
        assert (client.anfragen_insgesamt, client.anmeldeaufforderungen) == (2, 1)
        await client._get(url)
    finally:
        await client.close()

    assert client.anfragen_insgesamt == len(anlage.versuche) == 3
    assert client.anmeldeaufforderungen == 1


async def test_nur_anfragen_des_abrufs_zaehlen_fuer_den_durchlauf(anlage):
    """Schreiben und andere Anfragen nebenher strecken den Abstand am Touch nicht."""
    from custom_components.heatnexus.client import WindhagerHttpClient
    from custom_components.heatnexus.client.antwortzeit import IM_ABRUF

    client = WindhagerHttpClient(f"{anlage.host}:{anlage.port}", PASSWORT, username=BENUTZER)
    url = f"http://{anlage.host}:{anlage.port}/api/1.0/lookup/1/15/0/0/0/0"
    try:
        token = IM_ABRUF.set(True)
        try:
            await client._get(url)
        finally:
            IM_ABRUF.reset(token)
        await client._get(url)
    finally:
        await client.close()

    assert client.anfragen_im_abruf == 2
    assert client.anfragen_insgesamt == 3


@pytest.fixture
async def steuerung(aiohttp_server, socket_enabled):
    """Wie `anlage`, dazu Schreiben, Objekte, Fehlantworten und eine Antwort, die ausbleibt.

    `folge[(Methode, Pfad)]` nennt die Status der angemeldeten Antworten der Reihe nach, danach 200.
    """
    import asyncio

    from aiohttp import web

    versuche: list[str] = []
    folge: dict[tuple[str, str], list[int]] = {}

    async def antworten(request: web.Request) -> web.Response:
        kopf = request.headers.get("Authorization", "")
        versuche.append(kopf)
        if not kopf.startswith("Digest "):
            return web.Response(
                status=401,
                headers={
                    "WWW-Authenticate": f'Digest realm="{REALM}", qop="auth", nonce="{NONCE}"'
                },
            )
        if request.path.endswith("/0/7/0"):
            await asyncio.sleep(5)
        status = (folge.get((request.method, request.path)) or [200]).pop(0)
        return web.json_response({"value": "12.5"}, status=status)

    app = web.Application()
    app.router.add_route("*", "/api/1.0/{pfad:.*}", antworten)
    server = await aiohttp_server(app)
    server.versuche = versuche
    server.folge = folge
    return server


@pytest.fixture
def ohne_pausen(monkeypatch):
    from custom_components.heatnexus.client import transport

    monkeypatch.setattr(transport, "LESE_WIEDERHOLPAUSE_S", 0)
    monkeypatch.setattr(transport, "SCHREIB_WIEDERHOLPAUSE_S", 0)
    monkeypatch.setattr(transport, "ANFRAGE_TIMEOUT", 0.5)


def _verbinden(server):
    from custom_components.heatnexus.client import WindhagerHttpClient

    return WindhagerHttpClient(f"{server.host}:{server.port}", PASSWORT, username=BENUTZER)


async def test_wiederholtes_lesen_nach_502_zaehlt_jeden_versuch(steuerung, ohne_pausen):
    client = _verbinden(steuerung)
    steuerung.folge[("GET", "/api/1.0/datapoint/1/60/0/1/7/0")] = [502]
    try:
        _, status = await client._datapoint_lesen("/1/60/0/1/7/0")
    finally:
        await client.close()
    assert status == 200
    # Aufforderung, 502, Wiederholung.
    assert client.anfragen_insgesamt == len(steuerung.versuche) == 3


async def test_schreiben_mit_wiederholung_zaehlt_jeden_versuch(steuerung, ohne_pausen):
    client = _verbinden(steuerung)
    steuerung.folge[("PUT", "/api/1.0/datapoint")] = [503, 502]
    try:
        await client.update("/1/60/0/3/50/0", "3")
    finally:
        await client.close()
    assert client.anfragen_insgesamt == len(steuerung.versuche) == 4


async def test_objekt_und_zeitueberschreitung_zaehlen_je_einmal(steuerung, ohne_pausen):
    client = _verbinden(steuerung)
    try:
        _, status = await client.fetch_object("/1/60/0/3/61/0")
        assert status == 200
        with pytest.raises(TimeoutError):
            await client._get(f"{client.basis}/api/1.0/datapoint/1/60/0/0/7/0")
    finally:
        await client.close()
    # Aufforderung und Objekt, dann die Anfrage ohne Antwort.
    assert client.anfragen_insgesamt == len(steuerung.versuche) == 3


@pytest.mark.parametrize("name", ["InfoWIN.fritz.box", "heizung-küche", "Heizung-KÜCHE.local"])
async def test_jede_schreibweise_des_namens_liest_auch_objekte(steuerung, monkeypatch, name):
    """Zeitprogramme und Versionen kommen über `object`; die Anmeldung gilt je Ursprung."""
    import socket

    import aiohttp

    async def aufloesen(_self, host, port=0, family=socket.AF_INET):
        ziel = {"hostname": host, "host": "127.0.0.1", "port": port}
        return [{**ziel, "family": socket.AF_INET, "proto": 0, "flags": 0}]

    monkeypatch.setattr(aiohttp.ThreadedResolver, "resolve", aufloesen)
    client = _verbinden(steuerung)
    client.host = name
    try:
        # Die erste Anfrage legt fest, für welche Adresse die Anmeldung gilt.
        await client._get(f"{client.basis}/api/1.0/datapoint/1/60/0/1/7/0")
        _, status = await client.fetch_object("/1/60/0/3/61/0")
    finally:
        await client.close()
    assert status == 200


async def test_eine_anfrage_nach_dem_schliessen_zaehlt_nicht(steuerung):
    """Sie geht nicht hinaus und landet darum nicht im Protokoll des Touch."""
    from custom_components.heatnexus.exceptions import CannotConnect

    client = _verbinden(steuerung)
    await client._get(f"{client.basis}/api/1.0/datapoint/1/60/0/1/7/0")
    await client.close()
    with pytest.raises(CannotConnect):
        await client._get(f"{client.basis}/api/1.0/datapoint/1/60/0/1/7/0")
    assert client.anfragen_insgesamt == len(steuerung.versuche) == 2
