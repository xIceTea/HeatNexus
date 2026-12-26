"""Der Weg zur Anlage: lesen, schreiben, und was bei Fehlern passiert.

Geprüft wird gegen eine Sitzungsattrappe, nicht gegen ein Gerät. Was hier
zählt, ist das Verhalten an den Rändern: Ein Zeichensatz, den die Steuerung
benutzt und Python nicht erwartet; eine Antwort ohne JSON; ein abgelehnter
Schreibvorgang; ein einzelner `401`, der noch kein falsches Passwort ist.

Für jeden dieser Fälle gab es einmal einen Fehlerbericht.
"""

from __future__ import annotations

import asyncio
import json
import time

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def client_module():
    from custom_components.heatnexus import client

    return client


class _Antwort:
    """Was `aiohttp` zurückgibt, so weit der Client es anfasst."""

    def __init__(self, status: int = 200, rohdaten: bytes = b"{}"):
        self.status = status
        self._rohdaten = rohdaten
        self.request_info = None
        self.history = ()

    async def read(self) -> bytes:
        return self._rohdaten

    async def text(self) -> str:
        return self._rohdaten.decode("latin-1")

    async def json(self):
        return json.loads(self._rohdaten.decode("utf-8"))


class _Anfrage:
    """Was `session.request` liefert: ein Kontext um die Antwort, wie bei aiohttp."""

    def __init__(self, erzeuger):
        self._erzeuger = erzeuger

    async def __aenter__(self):
        return await self._erzeuger()

    async def __aexit__(self, *_args):
        return False


def _scheitert(fehler: Exception):
    """Eine Anfrage, die mit `fehler` abbricht."""

    async def erzeuger():
        raise fehler

    return lambda *_args, **_kwargs: _Anfrage(erzeuger)


class _Sitzung:
    """Merkt sich jede Anfrage und gibt der Reihe nach vorbereitete Antworten."""

    def __init__(self, *antworten: _Antwort):
        self._antworten = list(antworten) or [_Antwort()]
        self.anfragen: list[tuple] = []
        self.fristen: list = []

    def request(self, methode, url, data=None, timeout=None):
        self.anfragen.append((methode, str(url), data))
        self.fristen.append(timeout)
        antwort = self._antworten.pop(0) if len(self._antworten) > 1 else self._antworten[0]

        async def erzeuger():
            return antwort

        return _Anfrage(erzeuger)

    async def close(self):
        return None


@pytest.fixture
def client(client_module):
    def bauen(*antworten: _Antwort):
        c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")
        c._session = _Sitzung(*antworten)
        return c

    return bauen


async def test_die_sitzung_schickt_keinen_user_agent(client_module, monkeypatch):
    """Das Bediengerät protokolliert jede Anfrage; ohne Kennung bleibt die Zeile kurz."""
    import aiohttp

    gebaut: dict = {}

    class _Erfasst:
        def __init__(self, **kwargs):
            gebaut.update(kwargs)

        async def close(self):
            return None

    monkeypatch.setattr(aiohttp, "ClientSession", _Erfasst)
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")
    await c._ensure_session()

    assert "User-Agent" in gebaut["skip_auto_headers"]
    assert any(isinstance(m, aiohttp.DigestAuthMiddleware) for m in gebaut["middlewares"])


# ---------------------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------------------
async def test_ein_wert_wird_gelesen_und_gezaehlt(client):
    c = client(_Antwort(200, b'{"value": "63.5"}'))
    assert await c._fetch_oid("/1/60/0/0/7/0") == ("/1/60/0/0/7/0", "63.5")
    assert c.request_count == 1
    assert c.request_errors == 0


async def test_die_leermarke_der_anlage_wird_kein_nullwert(client):
    """`-.-` heißt „kein Fühler angeschlossen". Eine 0 daraus wäre gelogen."""
    c = client(_Antwort(200, b'{"value": "-.-"}'))
    assert await c._fetch_oid("/1/60/0/0/7/0") == ("/1/60/0/0/7/0", None)


async def test_eine_unlesbare_antwort_laesst_den_wert_stehen(client):
    oid = "/1/60/0/0/7/0"
    c = client(_Antwort(200, b'{"OID": "/1/60/0/0/7/0", "value": "6'))
    c.poll_oids = {oid}
    c._letzte_werte = {oid: "61.5"}

    assert c._gelesenes_uebernehmen([await c._fetch_oid(oid)]) == {oid}

    assert c._letzte_werte[oid] == "61.5"


async def test_ein_umlaut_aus_der_dos_codepage_kommt_lesbar_an(client):
    """`ü` liegt dort auf 0x81 – ein Byte, das CP1252 nicht einmal kennt."""
    c = client(_Antwort(200, '{"name": "Südbau"}'.encode("cp850")))
    daten, status = await c._get("http://egal/")
    assert status == 200
    assert daten["name"] == "Südbau"


async def test_eine_antwort_ohne_json_bricht_nichts_ab(client):
    """Die Steuerung antwortet auf manche Adressen mit reinem Text."""
    c = client(_Antwort(503, b"endpoint <log> does not exist."))
    assert await c._get("http://egal/") == (None, 503)


async def test_ein_fehlender_datenpunkt_liefert_keinen_wert(client):
    c = client(_Antwort(404, b"not found"))
    assert await c._fetch_oid("/1/60/0/9/99/0") == ("/1/60/0/9/99/0", None)


async def test_die_steuerung_nennt_sich_selbst(client):
    """Eine Anfrage liefert Modell und Firmwarestand der Steuerung."""
    c = client(_Antwort(200, b'{"device": "MB6621", "version": "0.10.1", "serialnumber": "123"}'))
    await c._lese_geraeteinfo()
    assert c.geraeteinfo["device"] == "MB6621"
    assert c._session.anfragen[0][1].endswith("/api/1.0/info/deviceinfo")


async def test_der_webserver_nennt_seine_lon_anwendung(client):
    c = client(
        _Antwort(200, b'{"device": "MB6621", "version": "0.10.1"}'),
        _Antwort(200, b'{"name": "MB6611_LOP", "version": "V 1.02"}'),
    )
    await c._lese_geraeteinfo()
    assert c.geraeteinfo["lonapp"] == "V 1.02"
    assert c._session.anfragen[1][1].endswith("/WsFUP7030/api/1.0/info/LONApp")


async def test_ohne_geraeteinfo_bleibt_sie_fuer_den_naechsten_lauf_leer(client):
    """Die LON-Fassung allein füllte die Auskunft, und `deviceinfo` würde nie neu gelesen."""
    c = client(_Antwort(503, b""), _Antwort(200, b'{"version": "V 1.02"}'))

    await c._lese_geraeteinfo()

    assert c.geraeteinfo == {}
    assert len(c._session.anfragen) == 1


@pytest.mark.parametrize(
    "antwort",
    [
        _Antwort(503, b""),
        _Antwort(200, b"kein json"),
        _Antwort(200, b'{"device": "", "version": ""}'),
        _Antwort(200, b'{"device": "mb6620-TEM/MB6621"}'),
    ],
)
async def test_ohne_brauchbare_antwort_bleibt_die_bekannte_auskunft(client, antwort):
    c = client(antwort)
    bekannt = c.geraeteinfo = {"device": "mb6620-TEM/MB6621", "version": "v3.3.0"}

    assert await c.geraeteinfo_auffrischen() is False

    assert c.geraeteinfo == bekannt
    assert c.geraeteinfo_gelesen is False


async def test_ein_netzfehler_laesst_die_bekannte_auskunft_stehen(client):
    c = client()
    bekannt = c.geraeteinfo = {"device": "mb6620-TEM/MB6621", "version": "v3.3.0"}

    async def _get(*_args, **_kwargs):
        raise TimeoutError

    c._get = _get

    assert await c.geraeteinfo_auffrischen() is False
    assert c.geraeteinfo == bekannt


async def test_eine_gleiche_auskunft_kostet_eine_anfrage(client):
    c = client(_Antwort(200, b'{"device": "MB6621", "version": "0.10.1"}'))
    c.geraeteinfo = {"device": "MB6621", "version": "0.10.1", "lonapp": "V 1.02"}

    assert await c.geraeteinfo_auffrischen() is False

    assert c.geraeteinfo["lonapp"] == "V 1.02"
    assert (len(c._session.anfragen), c.geraeteinfo_gelesen) == (1, True)


async def test_neue_software_behaelt_die_lon_fassung_ohne_neue_antwort(client):
    c = client(_Antwort(200, b'{"device": "MB6621", "version": "0.10.2"}'), _Antwort(503, b""))
    c.geraeteinfo = {"device": "MB6621", "version": "0.10.1", "lonapp": "V 1.02"}

    assert await c.geraeteinfo_auffrischen() is True

    assert c.geraeteinfo == {"device": "MB6621", "version": "0.10.2", "lonapp": "V 1.02"}


async def test_eine_andere_steuerung_erbt_die_lon_fassung_nicht(client):
    c = client(_Antwort(200, b'{"device": "MB6620", "version": "3.3.0"}'), _Antwort(404, b""))
    c.geraeteinfo = {"device": "MB6621", "version": "0.10.1", "lonapp": "V 1.02"}

    assert await c.geraeteinfo_auffrischen() is True

    assert c.geraeteinfo == {"device": "MB6620", "version": "3.3.0"}


async def test_gestrichene_objekte_fallen_aus_dem_stand(client):
    c = client()
    bekannt, gestrichen = "/1/15/0/4/1/0", "/1/15/1/4/1/0"
    c.time_programs = [{"oid": bekannt, "type": "time_program"}]
    c._letzte_objekte = {bekannt: [1], gestrichen: [2]}

    async def lesen(oid):
        return None, 0

    c.fetch_object = lesen

    assert await c._fetch_time_programs() == {bekannt: [1]}


async def test_die_uhr_der_steuerung_wird_mit_home_assistant_verglichen(client, monkeypatch):
    from datetime import datetime

    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.client import systemzeit

    jetzt = datetime(2026, 11, 1, 12, 0, 0, tzinfo=dt_util.get_default_time_zone())
    monkeypatch.setattr(systemzeit.dt_util, "now", lambda: jetzt)
    c = client(_Antwort(200, b'{"dateTime": "2026-11-01T13:00:30"}'))

    zeit = await c._systemzeit_lesen()

    assert zeit["abweichung"] == 3630
    assert c._session.anfragen[0][1].endswith("/WsAdmin/api/1.0/systemtime")


async def test_ohne_uhr_fragt_der_client_nicht_weiter(client):
    c = client(_Antwort(404, b""))

    assert await c._systemzeit_lesen() is None
    assert await c._systemzeit_lesen() is None
    assert len(c._session.anfragen) == 1


async def test_nach_drei_absagen_gilt_die_steuerung_als_ohne_uhr(client):
    c = client(_Antwort(503, b"endpoint <WsAdmin> does not exist."))

    for _ in range(5):
        assert await c._systemzeit_lesen() is None

    assert len(c._session.anfragen) == 3
    assert c.systemzeit_vorhanden is False


async def test_eine_einzelne_503_laesst_die_uhr_bestehen(client):
    c = client(_Antwort(503, b""), _Antwort(200, b'{"dateTime": "2026-11-01T13:00:30"}'))

    assert await c._systemzeit_lesen() is None
    assert c.systemzeit_vorhanden is None
    assert (await c._systemzeit_lesen())["uhrzeit"].startswith("2026-11-01T13:00:30")


async def test_ohne_auskunft_bleibt_die_geraeteinfo_leer(client):
    """Ältere Steuerungen kennen den Endpunkt nicht – das ist kein Fehler."""
    c = client(_Antwort(404, b"not found"))
    await c._lese_geraeteinfo()
    assert c.geraeteinfo == {}


async def test_die_knotenliste_nennt_die_werksbezeichnung(client):
    """`lookup /1` gibt unter `device` nur eine Zahl, `nodes` den Namen."""
    c = client(
        _Antwort(
            200,
            b'[{"nodeId": 15, "name": "eigener Name", '
            b'"device": {"id": 38, "name": "UMUMLZ", "DeviceClass": "29.01"}}]',
        )
    )
    await c._lese_knotendaten()
    assert c.werksbezeichnung == {"15": "UMUMLZ"}
    assert c._session.anfragen[0][1].endswith("/api/1.0/nodes")


async def test_ohne_knotenliste_bleibt_die_werksbezeichnung_leer(client):
    c = client(_Antwort(404, b"not found"))
    await c._lese_knotendaten()
    assert c.werksbezeichnung == {}


async def test_die_verbindungspruefung_gibt_den_status_mit(client):
    """Der Status geht mit, nicht nur das Ergebnis.

    Der Einrichtungsdialog muss „nicht erreichbar" von „Passwort falsch"
    unterscheiden können; dazu braucht er die Zahl.
    """
    c = client(_Antwort(200, b"[1]"))
    daten, status = await c.probe()
    assert (daten, status) == ([1], 200)
    assert c._session.anfragen[0][1].endswith("/api/1.0/lookup/1")


# ---------------------------------------------------------------------------
# Abgewiesene Anfragen
# ---------------------------------------------------------------------------
async def test_ein_einzelner_401_ist_noch_kein_falsches_passwort(client):
    """Er kann auch ein verbrauchter Digest-Nonce sein. Erst mehrere zählen."""
    c = client(_Antwort(401, b""), _Antwort(200, b"{}"))
    await c._get("http://egal/")
    assert c.auth_errors == 1
    await c._get("http://egal/")
    assert c.auth_errors == 0


async def test_ein_abbruch_wird_als_fehler_gezaehlt(client, client_module):
    c = client()
    c._session.request = _scheitert(OSError("Netz weg"))
    with pytest.raises(OSError):
        await c._get("http://egal/")
    assert c.request_errors == 1
    # Gezählt wird sie trotzdem: Sonst sähe die Statistik besser aus als die Lage.
    assert c.request_count == 1


async def test_fehlantworten_zaehlen_je_status(client):
    """Ein 504 ist eine Antwort, kein Abbruch: Die Statistik führt ihn getrennt."""
    c = client(_Antwort(504), _Antwort(502, b""), _Antwort(504), _Antwort(200))
    for _ in range(4):
        await c._get("http://egal/")
    assert c.request_errors == 0
    assert c.statistik()["fehlantworten"] == {502: 1, 504: 2}


# ---------------------------------------------------------------------------
# Schreiben
# ---------------------------------------------------------------------------
async def test_ein_wert_wird_geschrieben(client):
    c = client(_Antwort(200, b""))
    await c.update("/1/15/0/3/4/0", "21.5")
    methode, url, rumpf = c._session.anfragen[0]
    assert methode == "PUT"
    assert url.endswith("/api/1.0/datapoint")
    assert rumpf == b'{"OID":"/1/15/0/3/4/0","value":"21.5"}'


async def test_schreibvorgaenge_tragen_ihre_herkunft(client):
    from custom_components.heatnexus.client.transport import SCHREIBHERKUNFT

    c = client(_Antwort(200, b""))
    await c.update("/1/15/0/3/50/0", 6)
    marke = SCHREIBHERKUNFT.set("automatik")
    try:
        await c.update("/1/15/0/3/4/0", "19.5")
    finally:
        SCHREIBHERKUNFT.reset(marke)
    vorgaenge = [(e[0], e[2], e[3], e[4]) for e in c.schreibvorgaenge]
    assert vorgaenge == [
        (1, "/1/15/0/3/50/0", "6", None),
        (2, "/1/15/0/3/4/0", "19.5", "automatik"),
    ]


async def test_ein_zahlwert_geht_als_zeichenkette(client):
    c = client(_Antwort(200, b""))
    await c.update("/1/15/0/3/50/0", 3)
    assert c._session.anfragen[0][2] == b'{"OID":"/1/15/0/3/50/0","value":"3"}'


async def test_ein_abgelehnter_schreibvorgang_bleibt_nicht_still(client):
    """Sonst meldete die Oberfläche „übernommen", und nichts wäre übernommen.

    Als `HomeAssistantError`, damit an der Entität ein Satz steht und kein
    Stapelauszug von aiohttp.
    """
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    c = client(_Antwort(409, b"invalid Identifier"))
    with pytest.raises(WindhagerWriteError):
        await c.update("/1/15/0/3/51/0", "21.5")


async def test_ein_gateway_fehler_beim_schreiben_wird_wiederholt(client, monkeypatch):
    from custom_components.heatnexus.client import transport

    async def ohne_pause(_sekunden):
        return None

    monkeypatch.setattr(transport.asyncio, "sleep", ohne_pause)
    c = client(_Antwort(502, b""), _Antwort(200, b""))
    await c.update("/1/15/0/3/4/0", "21.5")
    assert len(c._session.anfragen) == 2


async def test_ein_bleibender_gateway_fehler_heisst_ohne_antwort(client, monkeypatch):
    from custom_components.heatnexus.client import transport
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    async def ohne_pause(_sekunden):
        return None

    monkeypatch.setattr(transport.asyncio, "sleep", ohne_pause)
    c = client(*[_Antwort(504, b"") for _ in range(3)])
    with pytest.raises(WindhagerWriteError) as fehler:
        await c.update("/1/15/0/3/4/0", "21.5")
    assert fehler.value.translation_key == "schreiben_ohne_antwort"
    assert len(c._session.anfragen) == 3


async def test_ein_schreibversuch_hat_ein_eigenes_kurzes_zeitfenster(client):
    """Das Fenster der Sitzung reicht für ein ganzes Menü; ein Dienstaufruf wartete so zwei Minuten."""
    from custom_components.heatnexus.const import ANFRAGE_TIMEOUT, SCHREIB_TIMEOUT

    c = client(_Antwort(200, b""))
    await c.update("/1/15/0/3/4/0", "21.5")
    (frist,) = c._session.fristen
    assert frist.total == SCHREIB_TIMEOUT <= 20 < ANFRAGE_TIMEOUT


async def test_ein_401_beim_schreiben_ist_eine_abgewiesene_anmeldung(client):
    """Kein „Wert abgelehnt“: Das Passwort stimmt nicht, und der Zähler der Anmeldung läuft mit."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    c = client(_Antwort(401, b""), _Antwort(200, b""))
    with pytest.raises(WindhagerWriteError) as fehler:
        await c.update("/1/15/0/3/4/0", "21.5")
    assert fehler.value.translation_key == "anmeldung_abgewiesen"
    assert c.auth_errors == 1
    await c.update("/1/15/0/3/4/0", "21.5")
    assert c.auth_errors == 0


async def test_ein_403_beim_schreiben_bleibt_eine_absage_an_den_wert(client):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    c = client(_Antwort(403, b'{"reason": "write protected"}'))
    with pytest.raises(WindhagerWriteError) as fehler:
        await c.update("/1/15/0/3/4/0", "21.5")
    assert fehler.value.translation_key == "wert_abgelehnt"
    assert c.auth_errors == 0


class _StrengeAntwort(_Antwort):
    """`text()` wie aiohttp ohne Zeichensatz im Kopf: UTF-8, ohne Nachsicht."""

    async def text(self) -> str:
        return self._rohdaten.decode("utf-8")


async def test_ein_fehlertext_in_der_dos_codepage_bleibt_ein_schreibfehler(client):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    c = client(_StrengeAntwort(409, "Ungültig".encode("cp850")))
    with pytest.raises(WindhagerWriteError) as fehler:
        await c.update("/1/15/0/3/51/0", "21.5")
    assert fehler.value.translation_key == "wert_abgelehnt"


@pytest.mark.parametrize("ursache", ["verbindung", "zeit"])
async def test_ohne_verbindung_beim_schreiben_kommt_eine_meldung(client, ursache):
    """Statt eines Stapelauszugs von aiohttp steht an der Entität ein übersetzter Satz."""
    import aiohttp

    from custom_components.heatnexus.exceptions import WindhagerWriteError

    c = client()
    fehler = aiohttp.ClientConnectionError("weg") if ursache == "verbindung" else TimeoutError()
    c._session.request = _scheitert(fehler)
    with pytest.raises(WindhagerWriteError) as gemeldet:
        await c.update("/1/15/0/3/51/0", "21.5")
    assert gemeldet.value.translation_key == "schreiben_nicht_erreichbar"


async def test_entladen_waehrend_der_wiederholung_heisst_nicht_verbunden(client, monkeypatch):
    from custom_components.heatnexus.client import transport
    from custom_components.heatnexus.exceptions import CannotConnect

    c = client(_Antwort(502, b""), _Antwort(200, b""))

    async def entladen_in_der_pause(_sekunden):
        await c.close()

    monkeypatch.setattr(transport.asyncio, "sleep", entladen_in_der_pause)
    with pytest.raises(CannotConnect):
        await c.update("/1/15/0/3/4/0", "21.5")


# ---------------------------------------------------------------------------
# object-Endpunkt (Zeitprogramme)
# ---------------------------------------------------------------------------
def test_die_adresse_des_objekt_endpunkts_bleibt_unkodiert(client):
    """Die Schrägstriche gehören in den Suchteil, nicht als %2F.

    Der lokale Endpunkt liest `OID` groß geschrieben als vollständigen Pfad;
    die Form des Portals (`?node_id=&function_id=&oid=`) beantwortet er nicht.
    """
    c = client()
    assert str(c._object_url("/1/15/0/5/64/0")) == (
        "http://192.0.2.10/api/1.0/object?OID=/1/15/0/5/64/0"
    )


@pytest.mark.parametrize(
    ("host", "port", "basis"),
    [
        ("192.0.2.10", None, "http://192.0.2.10"),
        ("192.0.2.10", 80, "http://192.0.2.10"),
        ("192.0.2.10", 8080, "http://192.0.2.10:8080"),
        ("heizung.local", 8080, "http://heizung.local:8080"),
        ("2001:db8::1", None, "http://[2001:db8::1]"),
        ("2001:db8::1", 8080, "http://[2001:db8::1]:8080"),
        ("[2001:db8::1]", None, "http://[2001:db8::1]"),
        ("[2001:db8::1]:8080", None, "http://[2001:db8::1]:8080"),
        ("192.0.2.29:8080", None, "http://192.0.2.29:8080"),
        ("192.0.2.29:8080", 80, "http://192.0.2.29:8080"),
        ("192.0.2.29:8080", 8081, "http://192.0.2.29:8081"),
        ("heizung.local:8080", None, "http://heizung.local:8080"),
    ],
)
def test_die_url_entsteht_aus_host_und_port(client_module, host, port, basis):
    c = client_module.WindhagerHttpClient(host, "geheim", port=port)
    assert str(c._object_url("/1/15/0/5/64/0")) == f"{basis}/api/1.0/object?OID=/1/15/0/5/64/0"


@pytest.mark.parametrize(
    ("system", "port"),
    [
        ({"host": "192.0.2.29"}, 80),
        ({"host": "192.0.2.29", "port": 8080}, 8080),
        ({"host": "192.0.2.29:8080"}, 8080),
        ({"host": "192.0.2.29:8080", "port": 80}, 8080),
        ({"host": "192.0.2.29:8080", "port": 8081}, 8081),
        ({"host": "heizung.local:8080"}, 8080),
        ({"host": "2001:db8::1"}, 80),
        ({"host": "[2001:db8::1]"}, 80),
        ({"host": "[2001:db8::1]:8080"}, 8080),
    ],
)
def test_ein_port_im_gespeicherten_host_gilt_ohne_eigenes_portfeld(system, port):
    from custom_components.heatnexus.client.transport import port_von

    assert port_von(system) == port


def test_der_client_fuehrt_den_port_aus_dem_host(client_module):
    c = client_module.WindhagerHttpClient("192.0.2.29:8080", "geheim")
    assert (c.host, c.port) == ("192.0.2.29:8080", 8080)


async def test_nachlesen_meldet_den_wert_der_anlage_trotz_vormerkung(client):
    """Ein Schreiben merkt seinen Wert vor; das Nachlesen zeigt, was die Anlage wirklich führt."""
    c = client(_Antwort(200, b"{}"), _Antwort(200, b'{"value": "1.7"}'))

    await c.update("/1/60/0/43/77/0", "6.7")

    assert await c.nachlesen("/1/60/0/43/77/0") == "1.7"


async def test_nachlesen_ohne_antwort_ist_none(client):
    c = client(_Antwort(500, b""))
    assert await c.nachlesen("/1/60/0/43/77/0") is None


async def test_lesen_und_schreiben_gehen_an_den_angegebenen_port(client_module):
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim", port=8080)
    c._session = _Sitzung(_Antwort(200, b'{"value": "63.5"}'))

    await c._fetch_oid("/1/60/0/0/7/0")
    await c.probe()
    await c.update("/1/60/0/0/7/0", "64")

    assert [url for _methode, url, _rumpf in c._session.anfragen] == [
        "http://192.0.2.10:8080/api/1.0/datapoint/1/60/0/0/7/0",
        "http://192.0.2.10:8080/api/1.0/lookup/1",
        "http://192.0.2.10:8080/api/1.0/datapoint",
    ]


async def test_ein_zeitprogramm_wird_gelesen(client):
    rohdaten = b'{"value": [{"weekdays": ["Mo"], "switchPoints": [{"time": "06:00"}]}]}'
    c = client(_Antwort(200, rohdaten))
    daten, status = await c.fetch_object("/1/15/0/5/64/0")
    assert status == 200
    assert daten["value"][0]["weekdays"] == ["Mo"]


async def test_ein_unlesbares_objekt_meldet_status_null(client):
    """`0` heißt: gar keine Antwort. Das ist etwas anderes als ein Fehlercode."""
    c = client()
    c._session.request = _scheitert(OSError("Netz weg"))
    assert await c.fetch_object("/1/15/0/5/64/0") == (None, 0)


async def test_ein_zeitprogramm_wird_geschrieben(client):
    c = client(_Antwort(200, b""))
    await c.write_object("/1/15/0/5/64/0", {"value": [{"weekdays": ["Mo"]}]})
    methode, url, rumpf = c._session.anfragen[0]
    assert methode == "PUT"
    assert "OID=/1/15/0/5/64/0" in url
    assert json.loads(rumpf)["value"][0]["weekdays"] == ["Mo"]


async def test_ein_name_mit_umlaut_geht_unveraendert_hinaus(client):
    c = client(_Antwort(200, b""))
    await c.write_object("/1/15/0/4/5/0", {"value": "Wärme"})
    assert "Wärme".encode() in c._session.anfragen[0][2]


@pytest.mark.parametrize("zeichensatz", ["utf-8", "cp1252", "cp850"])
async def test_ein_name_mit_umlaut_wird_in_jedem_zeichensatz_gelesen(client, zeichensatz):
    c = client(_Antwort(200, '{"value": "Wärme"}'.encode(zeichensatz)))
    assert await c.fetch_object("/1/15/0/4/5/0") == ({"value": "Wärme"}, 200)


async def test_ein_abgelehntes_zeitprogramm_bleibt_nicht_still(client):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    c = client(_Antwort(400, b"bad request"))
    with pytest.raises(WindhagerWriteError):
        await c.write_object("/1/15/0/5/64/0", {"value": []})


# ---------------------------------------------------------------------------
# Werte lesen
# ---------------------------------------------------------------------------
async def test_ein_wert_kommt_ueber_den_datapoint_endpunkt(client):
    """Der Abruf braucht den Wert, nicht den Metadatensatz."""
    c = client(_Antwort(200, json.dumps({"OID": "/1/60/0/0/7/0", "value": "63.5"}).encode()))

    oid, wert = await c._fetch_oid("/1/60/0/0/7/0")

    assert (oid, wert) == ("/1/60/0/0/7/0", "63.5")
    methode, url, _rumpf = c._session.anfragen[-1]
    assert methode == "GET"
    assert url.endswith("/api/1.0/datapoint/1/60/0/0/7/0")


async def test_ein_gateway_fehler_beim_lesen_wird_einmal_wiederholt(client, monkeypatch):
    from custom_components.heatnexus.client import transport

    async def ohne_pause(_sekunden):
        return None

    monkeypatch.setattr(transport.asyncio, "sleep", ohne_pause)
    c = client(_Antwort(502, b""), _Antwort(200, json.dumps({"value": "63.5"}).encode()))

    assert await c._fetch_oid("/1/60/0/0/7/0") == ("/1/60/0/0/7/0", "63.5")
    assert len(c._session.anfragen) == 2


async def test_ein_bleibender_gateway_fehler_beim_lesen_laesst_den_wert_stehen(client, monkeypatch):
    from custom_components.heatnexus.client import transport
    from custom_components.heatnexus.client.gemeinsam import FEHLGESCHLAGEN

    async def ohne_pause(_sekunden):
        return None

    monkeypatch.setattr(transport.asyncio, "sleep", ohne_pause)
    c = client(_Antwort(502, b""), _Antwort(502, b""))

    _oid, wert = await c._fetch_oid("/1/60/0/0/7/0")

    assert wert is FEHLGESCHLAGEN
    assert len(c._session.anfragen) == 2


async def test_nach_504_wird_nicht_nachgefragt(client, monkeypatch):
    """504 heißt: Das Gerät antwortet nicht; eine Wiederholung träfe den Suchlauf des Webservers."""
    from custom_components.heatnexus.client import transport
    from custom_components.heatnexus.client.gemeinsam import FEHLGESCHLAGEN

    async def ohne_pause(_sekunden):
        return None

    monkeypatch.setattr(transport.asyncio, "sleep", ohne_pause)
    c = client(_Antwort(504, b""), _Antwort(200, json.dumps({"value": "63.5"}).encode()))

    _oid, wert = await c._fetch_oid("/1/60/0/0/7/0")

    assert wert is FEHLGESCHLAGEN
    assert len(c._session.anfragen) == 1


async def test_eine_leermarke_wird_kein_messwert(client):
    """`-.-` heißt „kein Wert", nicht 0."""
    c = client(_Antwort(200, json.dumps({"value": "-.-"}).encode()))

    assert await c._fetch_oid("/1/60/0/0/9/0") == ("/1/60/0/0/9/0", None)


@pytest.mark.parametrize(
    ("status", "rohdaten"),
    [
        (502, b'{"code": 502, "message": "Bad Gateway"}'),
        (502, b"<html><body>502 Bad Gateway</body></html>"),
        (503, b""),
        (504, b'{"code": 504, "reason": "No response from Device"}'),
        (500, b"kaputt"),
        (401, b""),
        (403, b""),
    ],
)
async def test_eine_fehlerantwort_ist_kein_messwert(client, status, rohdaten):
    """Ein Fehlerstatus heißt: Die Anfrage kam nicht an. Der letzte Wert bleibt stehen."""
    from custom_components.heatnexus.client.gemeinsam import FEHLGESCHLAGEN

    c = client(_Antwort(status, rohdaten))

    assert await c._fetch_oid("/1/60/0/0/7/0") == ("/1/60/0/0/7/0", FEHLGESCHLAGEN)
    assert c._letzter_lesefehler.translation_placeholders["status"] == str(status)
    assert c._abgemeldet == set()


async def test_nur_schreibbar_bleibt_ein_leerer_wert(client):
    """`409` ohne unbekannte Kennung ist eine Auskunft der Anlage, kein Ausfall."""
    rohdaten = json.dumps({"code": 409, "reason": "datapoint is write only"}).encode()
    c = client(_Antwort(409, rohdaten))

    assert await c._fetch_oid("/1/60/0/0/7/0") == ("/1/60/0/0/7/0", None)
    assert c._letzter_lesefehler is None


async def test_eine_unbekannte_kennung_wird_abgemeldet(client):
    from custom_components.heatnexus.client.abruf import ABLEHNUNGEN_BIS_ABMELDEN

    rohdaten = json.dumps({"code": 409, "reason": "invalid Identifier"}).encode()
    c = client(_Antwort(409, rohdaten))

    for _ in range(ABLEHNUNGEN_BIS_ABMELDEN):
        assert await c._fetch_oid("/1/60/0/0/7/0") == ("/1/60/0/0/7/0", None)
    assert c._abgemeldet == {"/1/60/0/0/7/0"}


async def test_ein_einzelnes_404_meldet_nicht_ab(client):
    """Eine Ablehnung kann vorübergehend sein; die nächste Antwort bringt den Wert."""
    c = client(_Antwort(404, b""), _Antwort(200, json.dumps({"value": "63.5"}).encode()))
    c.poll_oids = {"/1/60/0/0/7/0"}

    assert await c._fetch_oid("/1/60/0/0/7/0") == ("/1/60/0/0/7/0", None)
    assert await c._fetch_oid("/1/60/0/0/7/0") == ("/1/60/0/0/7/0", "63.5")
    assert c._abgemeldet == set()
    assert "/1/60/0/0/7/0" in c.poll_oids


async def test_eine_gelungene_antwort_beginnt_die_zaehlung_neu(client):
    from custom_components.heatnexus.client.abruf import ABLEHNUNGEN_BIS_ABMELDEN

    vorher = [_Antwort(404, b"")] * (ABLEHNUNGEN_BIS_ABMELDEN - 1)
    gelungen = _Antwort(200, json.dumps({"value": "63.5"}).encode())
    c = client(*vorher, gelungen, *vorher, gelungen)

    for _ in range(2 * ABLEHNUNGEN_BIS_ABMELDEN):
        await c._fetch_oid("/1/60/0/0/7/0")

    assert c._abgemeldet == set()


async def test_dauerhaftes_404_meldet_nach_der_grenze_ab(client):
    from custom_components.heatnexus.client.abruf import ABLEHNUNGEN_BIS_ABMELDEN

    c = client(_Antwort(404, b""))
    c.poll_oids = {"/1/60/0/0/7/0"}

    for _ in range(ABLEHNUNGEN_BIS_ABMELDEN - 1):
        await c._fetch_oid("/1/60/0/0/7/0")
    assert c._abgemeldet == set()
    await c._fetch_oid("/1/60/0/0/7/0")

    assert c._abgemeldet == {"/1/60/0/0/7/0"}
    assert "/1/60/0/0/7/0" not in c.poll_oids


async def test_ein_abgewiesener_wert_zaehlt_einmal_als_anmeldefehler(client):
    c = client(_Antwort(401, b""))

    await c._fetch_oid("/1/60/0/0/7/0")

    assert c.auth_errors == 1


class _NachAdresse(_Sitzung):
    """Antwortet je Adresse; was nicht in `antworten` steht, bekommt `rest`."""

    def __init__(self, antworten: dict[str, _Antwort], rest: _Antwort):
        super().__init__(rest)
        self._je_adresse = antworten

    def request(self, methode, url, data=None, timeout=None):
        self.anfragen.append((methode, str(url), data))
        antwort = next(
            (a for oid, a in self._je_adresse.items() if str(url).endswith(oid)),
            self._antworten[0],
        )

        async def erzeuger():
            return antwort

        return _Anfrage(erzeuger)


def _mit_abrufplan(client_module, sitzung, oids: list[str]):
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")
    c._session = sitzung
    c.oids = set(oids)
    c.poll_oids = set(oids)
    c.poll_class = dict.fromkeys(oids, "fast")
    c.devices = []
    c._tick = 1
    return c


async def test_lauter_gatewayfehler_sind_ein_ausfall(client_module):
    """Antwortet nur noch der Webserver vor der Steuerung, scheitert der Durchlauf."""
    from custom_components.heatnexus.exceptions import CannotConnect

    oids = ["/1/60/0/0/7/0", "/1/60/0/0/8/0"]
    sitzung = _NachAdresse({}, _Antwort(502, b"<html>Bad Gateway</html>"))
    c = _mit_abrufplan(client_module, sitzung, oids)
    c._letzte_werte = {"/1/60/0/0/7/0": "63.5"}

    with pytest.raises(CannotConnect):
        await c.fetch_all()

    assert c._letzte_werte["/1/60/0/0/7/0"] == "63.5"


async def test_ein_bekannter_wert_bleibt_bei_einem_gatewayfehler_stehen(hass, client_module):
    """Ein einzelner Fehler bricht den Durchlauf nicht ab und leert keine Anzeige.

    `hass` übersetzt die Fehlermeldung in der Warnung zum Teilausfall.
    """
    oids = ["/1/60/0/0/7/0", "/1/60/0/0/8/0"]
    sitzung = _NachAdresse(
        {"/1/60/0/0/8/0": _Antwort(200, b'{"value": "41.0"}')},
        _Antwort(502, b'{"code": 502, "message": "Bad Gateway"}'),
    )
    c = _mit_abrufplan(client_module, sitzung, oids)
    c._letzte_werte = {"/1/60/0/0/7/0": "63.5"}

    daten = await c.fetch_all()

    assert daten["oids"]["/1/60/0/0/7/0"] == "63.5"
    assert daten["oids"]["/1/60/0/0/8/0"] == "41.0"
    assert "/1/60/0/0/7/0" in c._rest


# ---------------------------------------------------------------------------
# Ein Knoten, der nicht antwortet
# ---------------------------------------------------------------------------
class _StummeSitzung:
    """Nimmt die Verbindung an und antwortet nie."""

    def __init__(self):
        self.anfragen: list[tuple] = []

    def request(self, methode, url, data=None):
        self.anfragen.append((methode, str(url), data))
        return _scheitert(TimeoutError())()

    async def close(self):
        return None


async def test_ein_schweigender_knoten_wird_uebergangen(client_module):
    """Sonst stünde die Einrichtung, bis das Zeitfenster der Anlage abläuft."""
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")
    c._session = _StummeSitzung()

    assert await c._menue_ebenen("/1/90/0") is None
    assert await c._ungemeldete_funktionen("/1/90", []) == []


async def test_eine_stumme_menue_ebene_kostet_nur_ihre_datenpunkte(client_module, monkeypatch):
    """Sonst verliert eine einzelne Zeitüberschreitung die ganze Funktion."""
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")

    async def ebenen(prefix):
        return {"1": 2, "2": 2}

    async def lesen(prefix, menu_id, count, pruefer=None, schluessel="OID"):
        if menu_id == "1":
            raise TimeoutError
        return [{"OID": f"{prefix}/{menu_id}/7/0"}]

    monkeypatch.setattr(c, "_menue_ebenen", ebenen)
    monkeypatch.setattr(c, "_read_menu", lesen)

    datenpunkte = await c._read_function_menus("/1/60/0", 25)

    assert list(datenpunkte) == ["/1/60/0/2/7/0"]
    assert c._menue_luecken == {"/1/60/0": None}


class _EinmalStumm:
    """Eine Ebene läuft in die Zeitüberschreitung, die andere antwortet."""

    def __init__(self, fehler):
        self.fehler = fehler
        self.anfragen: list[str] = []

    def request(self, methode, url, data=None):
        self.anfragen.append(str(url))
        return _scheitert(self.fehler)()

    async def close(self):
        return None


async def test_ein_verbindungsfehler_beendet_den_erkennungslauf(client_module, monkeypatch):
    """Nur eine Zeitüberschreitung wird übergangen – ein Fehler nicht.

    Sonst gälte ein halber Erkennungsstand als vollständig und würde in dieser
    Form gespeichert.
    """
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")

    async def ebenen(prefix):
        return {"1": 2}

    async def lesen(prefix, menu_id, count, pruefer=None, schluessel="OID"):
        raise OSError("Leitung weg")

    monkeypatch.setattr(c, "_menue_ebenen", ebenen)
    monkeypatch.setattr(c, "_read_menu", lesen)

    with pytest.raises(OSError):
        await c._read_function_menus("/1/60/0", 25)


# ---------------------------------------------------------------------------
# Vorgemerkte Werte: was geschrieben wurde, steht sofort da
# ---------------------------------------------------------------------------
async def test_ein_geschriebener_wert_steht_sofort_im_bestand(client):
    """Sonst springt ein Schalter zurück und Sekunden später wieder um."""
    c = client(_Antwort(200, b"{}"))
    await c.update("/1/60/0/9/75/0", "3")

    # Die Anlage meldet noch den alten Wert.
    assert c.ueberlagern({"/1/60/0/9/75/0": "1"}) == {"/1/60/0/9/75/0": "3"}


async def test_die_vormerkung_endet_mit_der_bestaetigung(client):
    """Meldet die Anlage denselben Wert, ist nichts mehr vorzumerken."""
    c = client(_Antwort(200, b"{}"))
    await c.update("/1/60/0/9/75/0", "3")

    assert c.ueberlagern({"/1/60/0/9/75/0": "3"}) == {"/1/60/0/9/75/0": "3"}
    assert c._vorgemerkt == {}
    # Danach gilt wieder, was die Anlage meldet – auch ein Rückfall auf 1.
    assert c.ueberlagern({"/1/60/0/9/75/0": "1"}) == {"/1/60/0/9/75/0": "1"}


async def test_die_vormerkung_endet_auch_bei_anderer_schreibweise(client):
    """Die Anlage meldet „21.0“, wo „21“ geschrieben wurde; eine spätere Bedienung am Gerät zählt."""
    c = client(_Antwort(200, b"{}"))
    await c.update("/1/60/0/9/75/0", "21")

    assert c.ueberlagern({"/1/60/0/9/75/0": "21.0"}) == {"/1/60/0/9/75/0": "21.0"}
    assert c.ueberlagern({"/1/60/0/9/75/0": "19.0"}) == {"/1/60/0/9/75/0": "19.0"}


async def test_die_vormerkung_verfaellt(client, monkeypatch):
    """Ohne Frist bliebe ein nie bestätigter Wert für immer stehen."""
    from custom_components.heatnexus.const import VORMERK_MAX_ALTER_S

    c = client(_Antwort(200, b"{}"))
    await c.update("/1/60/0/9/75/0", "3")
    ((_wert, gesetzt),) = c._vorgemerkt.values()

    monkeypatch.setattr(time, "monotonic", lambda: gesetzt + VORMERK_MAX_ALTER_S + 1)
    assert c.ueberlagern({"/1/60/0/9/75/0": "1"}) == {"/1/60/0/9/75/0": "1"}
    assert c._vorgemerkt == {}


async def test_eine_wiederholung_ueberschreibt_den_neueren_wert_nicht(client, monkeypatch):
    """Das erste Schreiben scheitert am Gateway; während seiner Pause wählt der Nutzer neu."""
    from custom_components.heatnexus.client import transport

    monkeypatch.setattr(transport, "SCHREIB_WIEDERHOLPAUSE_S", 0.05)
    c = client(_Antwort(503), _Antwort(200))
    erstes = asyncio.create_task(c.update("/1/15/0/3/50/0", "0"))
    await asyncio.sleep(0.005)
    await c.update("/1/15/0/3/50/0", "2")
    await erstes

    assert [json.loads(rumpf)["value"] for *_, rumpf in c._session.anfragen] == ["0", "0", "2"]
