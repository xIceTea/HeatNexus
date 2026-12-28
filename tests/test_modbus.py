"""Modbus TCP neben REST: Verbindung, Rückrechnung und Weiche je Adresse.

Die Verbindung läuft gegen einen kleinen Modbus-Server auf 127.0.0.1, die Weiche gegen eine
Verbindungsattrappe und eine REST-Attrappe. Erwartete Werte stammen aus einem echten
Modbus-Abzug einer AeroWIN DELUXE mit Infinity PLUS Wall (Klassen 2016 und 2102).
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import struct
import time
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import AsyncMock

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

WP, HK = "60", "15"
NEURON = {WP: "00d0a100003c", HK: "00d0a100000f"}
PROGRAMM = {WP: "90010020160a0501", HK: "90010021020a0501"}
BASIS = {WP: 2000, HK: 1000}
# typeId je Adresse aus den REST-Metadaten, wie die Erkennung sie ablegt.
TYPEN = {
    "/1/60/0/50/76/0": 13,
    "/1/60/0/50/26/0": 15,
    "/1/60/0/39/118/0": 16,
    "/1/60/0/50/31/0": 4,
    "/1/60/0/50/68/0": 9,
    "/1/60/0/52/50/0": 4,
    "/1/60/9/0/15/0": 13,
    "/1/15/0/3/58/0": 13,
    "/1/15/0/3/50/0": 9,
    "/1/15/0/1/1/0": 13,
    "/1/15/0/0/1/0": 13,
    "/1/15/0/59/52/0": 13,
    "/1/15/0/2/9/0": 9,
    "/1/15/3/0/118/0": 13,
}


@pytest.fixture(scope="module")
def modbus():
    from custom_components.heatnexus.client import modbus

    return modbus


@pytest.fixture(scope="module")
def gemeinsam():
    from custom_components.heatnexus.client import gemeinsam

    return gemeinsam


@pytest.fixture(autouse=True)
async def _anlagen_schliessen():
    """Ein wartender Neuversuch darf den Test nicht überleben."""
    yield
    while Anlage.offen:
        await Anlage.offen.pop().c.modbus_schliessen()


def _zuordnung(basen: dict[str, int] | None = None, programm: dict[str, str] | None = None) -> dict:
    basen = basen or BASIS
    programm = programm or PROGRAMM
    return {
        str(int(NEURON[k], 16)): {
            "RegisterBase": basen[k],
            "ProgramID": int(programm[k], 16),
            "NeuronID": int(NEURON[k], 16),
            "NodeID": int(k),
        }
        for k in (WP, HK)
    }


class Attrappe:
    """Modbus-Verbindung ohne Netz: Register → Wort oder Fehler."""

    def __init__(self, modbus, register: dict[int, object]) -> None:
        """Register vorgeben; jede andere Adresse antwortet mit 02."""
        self.m = modbus
        self.register = register
        self.verbunden = False
        self.gelesen: list[int] = []
        self.aufbauten = 0
        self.verbinden_scheitert = False

    async def verbinden(self) -> None:
        if self.verbinden_scheitert:
            raise self.m.ModbusVerbindungsfehler("abgelehnt")
        self.aufbauten += 1
        self.verbunden = True

    async def lesen(self, adresse: int, anzahl: int = 1) -> int:
        self.gelesen.append(adresse if anzahl == 1 else (adresse, anzahl))
        woerter = [
            self.register.get(a, self.m.UngueltigeAdresse())
            for a in range(adresse, adresse + anzahl)
        ]
        for antwort in woerter:
            if isinstance(
                antwort, (self.m.ModbusVerbindungsfehler, self.m.ModbusZeitueberschreitung)
            ):
                self.verbunden = False
            if isinstance(antwort, Exception):
                raise antwort
        return sum(wort << (16 * i) for i, wort in enumerate(woerter))

    async def schliessen(self) -> None:
        self.verbunden = False


class Anlage:
    """Client mit Erkennungsstand einer AeroWIN DELUXE am Touch 3.3.0, REST und Modbus als Attrappen."""

    offen: ClassVar[list[Anlage]] = []

    def __init__(
        self,
        modbus,
        register: dict[int, object],
        rest: dict[str, object] | None = None,
        client=None,
    ) -> None:
        """Register und REST-Werte vorgeben; REST ohne Vorgabe liefert „1.0“, ``None`` heißt „-.-“, ein Fehler fliegt."""
        from custom_components.heatnexus.client import WindhagerHttpClient

        self.offen.append(self)
        self.c = c = client or WindhagerHttpClient("192.0.2.10", "geheim")
        c.geraeteinfo = {"device": "mb6620-TEM/MB6621", "version": "3.3.0"}
        c.neuron_by_node = dict(NEURON)
        c.geraeteklasse = {WP: "2016", HK: "2102"}
        c.modbus_typen = dict(TYPEN)
        c.modbus = c.modbus if client else True
        self.verbindung = Attrappe(modbus, register)
        self.ziele: list[tuple[str, int]] = []

        def bauen(host, port):
            self.ziele.append((host, port))
            return self.verbindung

        c.modbus_verbindung_bauen = bauen
        # Die Gegenprobe läse weitere Register; ihre eigenen Tests schalten sie ein.
        self.weg = c._modbus_weg = modbus.ModbusWeg(geprueft=True)
        # Antworten unter `config/ModbusTcp/`, dazu welche Routen gelesen wurden.
        self.an: tuple[object, int] = ({"enabled": True}, 200)
        self.port: tuple[object, int] = (502, 200)
        self.zuordnung: tuple[object, int] = (_zuordnung(), 200)
        self.routen: list[str] = []
        self.rest = rest or {}
        self.rest_gelesen: list[str] = []

        async def _get(url, _semaphore=None, frist=None):
            c.anfrage_zaehlen()
            if "/config/ModbusTcp/" in url:
                route = url.rsplit("/", 1)[1]
                self.routen.append(route)
                return {"enabled": self.an, "port": self.port, "registry": self.zuordnung}[route]
            oid = url.split("/api/1.0/datapoint", 1)[1]
            self.rest_gelesen.append(oid)
            wert = self.rest.get(oid, "1.0")
            if isinstance(wert, Exception):
                raise wert
            return ({"value": wert}, 200) if wert is not None else ({"value": "-.-"}, 200)

        c._get = _get

    async def lesen(self, oid: str):
        """Einen Wert lesen; einen fälligen Verbindungsaufbau vorher abwarten."""
        if self.c.modbus and (z := self.c._modbus_ziel(oid)):
            self.c._modbus_bereit(self.weg, z[0])
            if self.weg.auftrag is not None:
                await self.weg.auftrag
        return await self.sofort(oid)

    async def sofort(self, oid: str):
        """Lesen wie der Abruf, ohne auf den Verbindungsaufbau zu warten."""
        return (await self.c._fetch_oid(oid))[1]


# ---------------------------------------------------------------------------
# Rückrechnung gegen den Abzug
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("oid", "adresse", "wort", "erwartet"),
    [
        ("/1/60/0/50/76/0", 2108, 325, "32.5"),  # Vorlauftemperatur, typeId 13
        ("/1/60/0/50/26/0", 2109, 1000, "100.0"),  # Aktuelle Leistung, typeId 15
        ("/1/60/0/39/118/0", 2250, 130, "1.30"),  # Softwareversion, typeId 16
        ("/1/60/0/50/31/0", 2128, 70, "70"),  # Silentmode Faktor, typeId 4
        ("/1/60/0/50/68/0", 2125, 2, "2"),  # Betriebswahl Wärmepumpe, typeId 9
        ("/1/15/0/3/58/0", 1059, 0xFFFD, "-0.3"),  # Behaglichkeit, int16
        ("/1/15/0/3/50/0", 1050, 1, "1"),  # Betriebswahl Heizkreis
    ],
)
async def test_rueckrechnung_wie_rest(modbus, oid, adresse, wort, erwartet):
    a = Anlage(modbus, {adresse: wort})
    assert await a.lesen(oid) == erwartet
    assert a.verbindung.gelesen == [adresse]
    assert a.rest_gelesen == []


async def test_faktor_ungleich_typeid_bleibt_rest(modbus):
    """Puffertemperatur oben: Anleitung Faktor 1, typeId 13 heißt 0,1 – die Adresse bleibt bei REST."""
    a = Anlage(modbus, {2017: 45}, rest={"/1/60/9/0/15/0": "45.5"})
    assert await a.lesen("/1/60/9/0/15/0") == "45.5"
    assert a.verbindung.gelesen == []


async def test_ohne_typeid_bleibt_rest(modbus):
    a = Anlage(modbus, {2108: 325}, rest={"/1/60/0/50/76/0": "32.5"})
    a.c.modbus_typen = {}
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    assert a.verbindung.gelesen == []


# ---------------------------------------------------------------------------
# Weiche
# ---------------------------------------------------------------------------
async def test_raumtemperatur_sollwert_heizen_nie_ueber_modbus(modbus):
    """`1/1` hat kein Register; Register 26 liest `1/101`, nicht `1/1`."""
    a = Anlage(modbus, {1026: 215}, rest={"/1/15/0/1/1/0": "21.5"})
    assert await a.lesen("/1/15/0/1/1/0") == "21.5"
    assert a.verbindung.gelesen == []
    assert a.rest_gelesen == ["/1/15/0/1/1/0"]


async def test_zaehler_nie_ueber_modbus(modbus):
    a = Anlage(modbus, {2186: 906}, rest={"/1/60/0/52/50/0": "747"})
    assert await a.lesen("/1/60/0/52/50/0") == "747"
    assert a.verbindung.gelesen == []


async def test_ohne_schalter_kein_modbus(modbus):
    a = Anlage(modbus, {2108: 325}, rest={"/1/60/0/50/76/0": "32.5"})
    a.c.modbus = False
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    assert a.verbindung.aufbauten == 0
    assert a.routen == []


@pytest.mark.parametrize(
    "geraeteinfo",
    [
        {"device": "mb6620-TEM/MB6621", "version": "2.0.11"},
        {"device": "MB6621", "version": "3.3.0"},
        {},
    ],
)
async def test_nur_am_touch_ab_3_1_wird_nach_modbus_gefragt(modbus, geraeteinfo):
    a = Anlage(modbus, {2108: 325}, rest={"/1/60/0/50/76/0": "32.5"})
    a.c.geraeteinfo = geraeteinfo
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    assert a.verbindung.aufbauten == 0
    assert a.routen == []


async def test_ohne_baureihe_mit_registern_wird_nicht_nach_modbus_gefragt(modbus):
    a = Anlage(modbus, {2108: 325}, rest={"/1/60/0/50/76/0": "32.5"})
    a.c.geraeteklasse = {WP: "1415", HK: "1415"}
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    assert a.routen == []


# Wärmemenge Heizen: bis Touch 3.6.1 `52/59` auf Register 190, ab 3.6.2 `60/18` als 32 Bit auf 252/253.
WAERME_ALT, WAERME_NEU = "/1/60/0/52/59/0", "/1/60/0/60/18/0"


async def test_waermemenge_vor_touch_3_6_2_auf_register_190(modbus):
    a = Anlage(modbus, {2190: 1234, 2252: 1, 2253: 0}, rest={WAERME_NEU: "5"})
    a.c.geraeteinfo["version"] = "3.6.1"
    a.c.modbus_typen.update({WAERME_ALT: 16, WAERME_NEU: 6})
    assert await a.lesen(WAERME_ALT) == "12.34"
    assert await a.lesen(WAERME_NEU) == "5"
    assert a.verbindung.gelesen == [2190]


async def test_waermemenge_ab_touch_3_6_2_als_32_bit_in_einer_anfrage(modbus):
    """Unteres Wort auf 252, oberes auf 253; beide Wörter kommen aus einer Anfrage."""
    a = Anlage(modbus, {2190: 1234, 2252: 0x2345, 2253: 0x0001}, rest={WAERME_ALT: "12.34"})
    a.c.geraeteinfo["version"] = "3.6.2"
    a.c.modbus_typen.update({WAERME_ALT: 16, WAERME_NEU: 6})
    assert await a.lesen(WAERME_NEU) == "74565"
    assert await a.lesen(WAERME_ALT) == "12.34"
    assert a.verbindung.gelesen == [(2252, 2)]


@pytest.mark.parametrize("fassung", [None, (), (3, 6, 1)])
def test_unbekannte_fassung_nutzt_die_alte_tabelle(modbus, fassung):
    assert modbus.ziel("2016", WAERME_ALT, fassung) == (190, 2, False, 1)
    assert modbus.ziel("2016", "/1/60/0/60/19/0", fassung) is None
    assert modbus.ziel("2016", "/1/60/0/60/19/0", (3, 7, 0)) == (254, 0, False, 2)


async def test_modbus_zaehlt_keine_http_anfrage(modbus):
    a = Anlage(modbus, {2108: 325, 2109: 1000})
    await a.lesen("/1/60/0/50/76/0")
    vorher = a.c.anfragen_insgesamt
    await a.lesen("/1/60/0/50/26/0")
    assert a.c.anfragen_insgesamt == vorher
    assert a.verbindung.aufbauten == 1


async def test_zuordnung_nicht_lesbar_heisst_modbus_aus(modbus):
    for status in (401, 403, 404):
        a = Anlage(modbus, {2108: 325}, rest={"/1/60/0/50/76/0": "32.5"})
        a.zuordnung = (None, status)
        assert await a.lesen("/1/60/0/50/76/0") == "32.5"
        assert await a.lesen("/1/60/0/50/76/0") == "32.5"
        assert a.verbindung.gelesen == []
        assert a.routen.count("registry") == 1
        assert a.c.modbus_zustand()["grund"] == ("ohne_register" if status == 404 else "zugang")


# ---------------------------------------------------------------------------
# Automatisch: Die Auskunft des Touch entscheidet, ob Modbus liest
# ---------------------------------------------------------------------------
VORLAUF = "/1/60/0/50/76/0"
OHNE_BASIS = _zuordnung({WP: 65535, HK: 65535})


@pytest.mark.parametrize(
    ("antworten", "grund"),
    [
        pytest.param({"an": ({"enabled": False}, 200)}, "server_aus", id="server-aus"),
        pytest.param(
            {"an": ({"enabled": False}, 200), "zuordnung": (None, 404)},
            "server_aus_ohne_register",
            id="server-aus-ohne-liste",
        ),
        pytest.param({"zuordnung": (None, 404)}, "ohne_register", id="ohne-liste"),
        pytest.param({"zuordnung": (OHNE_BASIS, 200)}, "ohne_register", id="ohne-basis"),
        pytest.param({"an": (None, 401), "zuordnung": (None, 401)}, "zugang", id="401"),
        pytest.param({"an": (None, 403), "zuordnung": (None, 403)}, "zugang", id="403"),
        pytest.param({"an": (None, 401), "zuordnung": (None, 404)}, "zugang", id="401-ohne-liste"),
        pytest.param({"an": (None, 403), "zuordnung": (None, 404)}, "zugang", id="403-ohne-liste"),
        pytest.param({"an": (None, 404), "zuordnung": (None, 404)}, "nicht_vorhanden", id="404"),
        pytest.param({"zuordnung": (None, 503)}, "nicht_lesbar", id="serverfehler"),
    ],
)
async def test_fehlt_eine_bedingung_liest_rest_ohne_verbindungsaufbau(modbus, antworten, grund):
    a = Anlage(modbus, {2108: 325}, rest={VORLAUF: "32.4"})
    vars(a).update(antworten)
    assert await a.lesen(VORLAUF) == "32.4"
    assert a.verbindung.aufbauten == 0 and a.ziele == []
    zustand = a.c.modbus_zustand()
    assert (zustand["grund"], zustand["liest"]) == (grund, False)
    # Nur eine gestörte Antwort ist ein Ausfall; an den anderen Gründen ändert Warten nichts.
    assert zustand["ausfall"] is (grund == "nicht_lesbar")


async def test_alle_bedingungen_erfuellt_liest_modbus(modbus):
    a = Anlage(modbus, {2108: 325})
    assert await a.lesen(VORLAUF) == "32.5"
    assert a.routen == ["enabled", "registry", "port"]
    zustand = a.c.modbus_zustand()
    assert (zustand["grund"], zustand["liest"]) == (None, True)


@pytest.mark.parametrize("antwort", [(None, 0), (None, 404), (None, 401), ("ja", 200), ({}, 200)])
async def test_ohne_auskunft_ueber_den_server_entscheidet_die_zuordnung(modbus, antwort):
    a = Anlage(modbus, {2108: 325})
    a.an = a.port = antwort
    assert await a.lesen(VORLAUF) == "32.5"
    assert a.ziele == [("192.0.2.10", 502)]


async def test_port_vom_touch_und_der_port_der_optionen_schlaegt_ihn(modbus):
    a = Anlage(modbus, {2108: 325})
    a.port = (1502, 200)
    await a.lesen(VORLAUF)
    assert a.ziele == [("192.0.2.10", 1502)]
    b = Anlage(modbus, {2108: 325})
    b.port, b.c.modbus_port = (1502, 200), 8502
    await b.lesen(VORLAUF)
    assert b.ziele == [("192.0.2.10", 8502)] and "port" not in b.routen


async def test_hinter_einer_weiterleitung_verbindet_nur_ein_eigener_port(modbus):
    """Port 502 am Router kann zu einem anderen Touch führen; dessen Werte dürfen hier nie ankommen."""
    a = Anlage(modbus, {2108: 325}, rest={VORLAUF: "32.4"})
    a.c.port = 8080
    assert await a.lesen(VORLAUF) == "32.4"
    assert a.ziele == [] and a.c.modbus_zustand()["grund"] == "weiterleitung"
    b = Anlage(modbus, {2108: 325})
    b.c.port, b.c.modbus_port = 8080, 8502
    assert await b.lesen(VORLAUF) == "32.5"
    assert b.ziele == [("192.0.2.10", 8502)]


@pytest.mark.parametrize(("an", "grund"), [(True, "port_zu"), (None, "nicht_erreichbar")])
async def test_abgelehnte_verbindung_nennt_den_port_nur_bei_laufendem_server(modbus, an, grund):
    a = Anlage(modbus, {2108: 325}, rest={VORLAUF: "32.4"})
    a.an = ({"enabled": an}, 200)
    a.verbindung.verbinden_scheitert = True
    assert await a.lesen(VORLAUF) == "32.4"
    zustand = a.c.modbus_zustand()
    assert (zustand["grund"], zustand["port"]) == (grund, 502)


async def test_server_spaeter_eingeschaltet_liest_modbus_ohne_neustart(modbus, monkeypatch):
    a = Anlage(modbus, {2108: 325}, rest={VORLAUF: "32.4"})
    a.an = ({"enabled": False}, 200)
    assert await a.lesen(VORLAUF) == "32.4"
    a.an = ({"enabled": True}, 200)
    jetzt = time.monotonic()
    monkeypatch.setattr(modbus, "_uhr", lambda: jetzt + modbus.NEUVERSUCH_S + 1)
    assert await a.lesen(VORLAUF) == "32.5"


async def test_am_ausgeschalteten_server_wird_die_auskunft_selten(modbus, monkeypatch):
    """Jede Auskunft ist eine Zeile im Zugriffsprotokoll; ein Tag darf kein Vielfaches davon kosten."""
    a = Anlage(modbus, {2108: 325})
    a.an = ({"enabled": False}, 200)
    zeit = [time.monotonic()]
    monkeypatch.setattr(modbus, "_uhr", lambda: zeit[0])
    for _ in range(24 * 60):
        await a.lesen(VORLAUF)
        zeit[0] += 60
    assert 24 <= a.routen.count("enabled") <= 32


async def test_neuversuch_kommt_auch_ohne_abruf(modbus, monkeypatch):
    """Im Schongang kommt der nächste Abruf oft viel später als das Ende der Pause."""
    monkeypatch.setattr(modbus, "NEUVERSUCH_S", 0.01)
    a = Anlage(modbus, {2108: 325}, rest={VORLAUF: "32.4"})
    a.an = ({"enabled": False}, 200)
    assert await a.lesen(VORLAUF) == "32.4"
    a.an = ({"enabled": True}, 200)
    for _ in range(200):
        if a.weg.steht:
            break
        await asyncio.sleep(0.01)
    assert a.weg.steht
    assert await a.lesen(VORLAUF) == "32.5"


async def test_nach_dem_schliessen_kommt_kein_neuversuch(modbus, monkeypatch):
    monkeypatch.setattr(modbus, "NEUVERSUCH_S", 0.01)
    a = Anlage(modbus, {2108: 325}, rest={VORLAUF: "32.4"})
    a.an = ({"enabled": False}, 200)
    await a.lesen(VORLAUF)
    await a.c.modbus_schliessen()
    vorher = len(a.routen)
    await asyncio.sleep(0.05)
    assert len(a.routen) == vorher and a.weg.wecker.cancelled()


async def test_401_an_den_routen_fragt_nicht_nach_dem_passwort(modbus):
    from custom_components.heatnexus.client import WindhagerHttpClient

    c = WindhagerHttpClient("192.0.2.10", "geheim")

    async def _get(_url, _semaphore=None, frist=None):
        c.auth_errors += 1
        return None, 401

    c._get = _get
    for route in ("enabled", "registry", "port"):
        await c._modbus_route(route)
    assert c.auth_errors == 0


async def test_an_den_modbus_routen_wird_nur_gelesen(modbus):
    a = Anlage(modbus, {2108: 325})

    def _anfrage(*_a, **_k):
        raise AssertionError("nur GET ist erlaubt")

    a.c._anfrage = a.c._ensure_session = _anfrage
    a.an, a.zuordnung = ({"enabled": False}, 200), (None, 404)
    await a.lesen(VORLAUF)
    assert set(a.routen) == {"enabled", "registry"}


# ---------------------------------------------------------------------------
# Der Verbindungsaufbau hält den Abruf nicht auf
# ---------------------------------------------------------------------------
async def test_eine_haengende_auskunft_haelt_keinen_abruf_auf(modbus):
    """Nimmt `enabled` an, ohne zu antworten, liest jeder Durchlauf über REST und fragt nicht erneut."""
    a = Anlage(modbus, {2108: 325}, rest={VORLAUF: "32.4"})
    antworten = a.c._get

    async def _get(url, _semaphore=None, frist=None):
        ergebnis = await antworten(url)
        if url.endswith("/enabled"):
            await asyncio.Event().wait()
        return ergebnis

    a.c._get = _get
    for _ in range(3):
        async with asyncio.timeout(0.5):
            assert await a.sofort(VORLAUF) == "32.4"
        await asyncio.sleep(0)
    assert a.routen == ["enabled"]
    # Vor der ersten Antwort ist nichts ausgefallen.
    assert a.c.modbus_zustand()["ausfall"] is False
    # Auch ein Abbruch setzt die Pause, sonst begänne der nächste Durchlauf von vorn.
    a.weg.auftrag.cancel()
    await asyncio.gather(a.weg.auftrag, return_exceptions=True)
    assert await a.sofort(VORLAUF) == "32.4"
    assert a.routen == ["enabled"] and a.weg.neuversuch_ab > time.monotonic()
    assert a.c.modbus_zustand()["grund"] == "nicht_lesbar"


async def test_eine_volle_warteschlange_haelt_keinen_abruf_auf(modbus):
    """Während des Einlesens wartet die Auskunft hinter Hunderten Anfragen; danach steht der Weg."""
    a = Anlage(modbus, {2108: 325}, rest={VORLAUF: "32.4"})
    antworten, schlange = a.c._get, a.c._semaphore

    async def _get(url, semaphore=None, frist=None):
        async with semaphore or schlange:
            return await antworten(url)

    a.c._get = _get
    plaetze = 0
    while not schlange.locked():
        await schlange.acquire()
        plaetze += 1
    async with asyncio.timeout(0.5):
        assert await a.sofort(VORLAUF) == "32.4"
        assert await a.sofort(VORLAUF) == "32.4"
    assert a.routen == []
    for _ in range(plaetze):
        schlange.release()
    await a.weg.auftrag
    assert await a.sofort(VORLAUF) == "32.5"


async def test_neue_zuordnung_haelt_die_anderen_module_nicht_auf(modbus):
    a = Anlage(modbus, {2108: 325}, rest={"/1/15/0/0/1/0": "22.0"})
    assert await a.lesen(VORLAUF) == "32.5"
    a.weg.basis_verloren[HK] = time.monotonic() - modbus.BASIS_NEU_S - 1
    antworten, offen = a.c._get, asyncio.Event()

    async def _get(url, _semaphore=None, frist=None):
        if url.endswith("/registry"):
            await offen.wait()
        return await antworten(url)

    a.c._get = _get
    async with asyncio.timeout(0.5):
        assert await a.sofort("/1/15/0/0/1/0") == "22.0"
        assert await a.sofort(VORLAUF) == "32.5"
    offen.set()
    await a.weg.auftrag
    a.verbindung.register[1001] = 221
    assert await a.sofort("/1/15/0/0/1/0") == "22.1"


async def test_schliessen_waehrend_des_aufbaus_laesst_keine_verbindung_offen(modbus):
    a = Anlage(modbus, {2108: 325}, rest={VORLAUF: "32.4"})
    begonnen, weiter = asyncio.Event(), asyncio.Event()
    verbinden = a.verbindung.verbinden

    async def _verbinden():
        begonnen.set()
        await weiter.wait()
        await verbinden()

    a.verbindung.verbinden = _verbinden
    abruf = asyncio.create_task(a.sofort(VORLAUF))
    await begonnen.wait()
    await a.c.close()
    weiter.set()
    await abruf
    assert not a.verbindung.verbunden
    # Eine späte Aufgabe nach dem Entladen beginnt keinen neuen Aufbau.
    a.weg.neuversuch_ab, vorher = 0.0, len(a.routen)
    await a.sofort(VORLAUF)
    await asyncio.sleep(0)
    assert len(a.routen) == vorher and not a.verbindung.verbunden


# ---------------------------------------------------------------------------
# Gegenprobe: Führt der Router Modbus zu einem anderen Touch als HTTP?
# ---------------------------------------------------------------------------
ISTWERTE = {"/1/15/0/0/1/0": 1001, "/1/15/0/0/2/0": 1003, "/1/15/3/0/118/0": 1012}


@pytest.mark.parametrize(
    ("woerter", "dieselbe"),
    [
        pytest.param((220, 451, 500), True, id="gleich"),
        pytest.param((220, 470, 500), True, id="ein-wert-hat-sich-geaendert"),
        pytest.param((195, 312, 480), False, id="andere-anlage"),
        pytest.param((195, 0xFFFF, 480), False, id="andere-anlage-negativ"),
        pytest.param((220, 312, 480), False, id="ein-wert-zufaellig-gleich"),
        pytest.param((195, None, None), True, id="ein-einzelner-wert-reicht-nicht"),
    ],
)
async def test_gegenprobe_vergleicht_istwerte_ueber_beide_wege(modbus, woerter, dieselbe):
    register = {r: w for r, w in zip(ISTWERTE.values(), woerter, strict=True) if w is not None}
    rest = dict(zip(ISTWERTE, ("22.0", "45.0", "50.0"), strict=True))
    a = Anlage(modbus, {2108: 325, **register}, rest={VORLAUF: "32.4", **rest})
    a.c.modbus_typen["/1/15/0/0/2/0"] = 13
    a.weg.geprueft = False
    assert await a.lesen(VORLAUF) == ("32.5" if dieselbe else "32.4")
    assert a.c.modbus_zustand()["grund"] == (None if dieselbe else "weiterleitung")
    assert a.verbindung.verbunden is dieselbe


async def test_gegenprobe_bleibt_offen_wenn_http_nicht_antwortet(modbus, monkeypatch):
    """Ohne Vergleich gilt die Anlage nicht als dieselbe; der nächste Aufbau prüft neu."""
    fremd = dict(zip(ISTWERTE.values(), (195, 312, 480), strict=True))
    a = Anlage(modbus, {2108: 325, **fremd}, rest={VORLAUF: "32.4"})
    a.rest |= dict.fromkeys(ISTWERTE, TimeoutError())
    a.c.modbus_typen["/1/15/0/0/2/0"] = 13
    a.weg.geprueft = False
    assert await a.lesen(VORLAUF) == "32.4"
    assert a.c.modbus_zustand()["grund"] == "nicht_lesbar"
    a.rest |= dict(zip(ISTWERTE, ("22.0", "45.0", "50.0"), strict=True))
    jetzt = time.monotonic()
    monkeypatch.setattr(modbus, "_uhr", lambda: jetzt + modbus.NEUVERSUCH_S + 1)
    assert await a.lesen(VORLAUF) == "32.4"
    assert a.c.modbus_zustand()["grund"] == "weiterleitung"


async def test_gegenprobe_laeuft_nur_beim_ersten_verbinden(modbus, monkeypatch):
    a = Anlage(modbus, {2108: 325, 1001: 220, 1012: 500}, rest={"/1/15/3/0/118/0": "50.0"})
    a.rest["/1/15/0/0/1/0"] = "22.0"
    a.weg.geprueft = False
    assert await a.lesen(VORLAUF) == "32.5"
    assert sorted(a.rest_gelesen) == ["/1/15/0/0/1/0", "/1/15/3/0/118/0"]
    a.verbindung.verbunden = False
    jetzt = time.monotonic()
    monkeypatch.setattr(modbus, "_uhr", lambda: jetzt + modbus.NEUVERSUCH_S + 1)
    assert await a.lesen(VORLAUF) == "32.5"
    assert (a.verbindung.aufbauten, len(a.rest_gelesen)) == (2, 2)


# ---------------------------------------------------------------------------
# Rückfälle
# ---------------------------------------------------------------------------
async def test_verbindungsfehler_liest_ueber_rest_bis_zum_neuversuch(modbus, monkeypatch):
    a = Anlage(
        modbus, {2108: modbus.ModbusVerbindungsfehler("getrennt")}, rest={"/1/60/0/50/76/0": "32.5"}
    )
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    a.verbindung.register[2108] = 326
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"  # kein Neuaufbau je Adresse
    assert a.verbindung.aufbauten == 1
    jetzt = time.monotonic()
    monkeypatch.setattr(modbus, "_uhr", lambda: jetzt + modbus.NEUVERSUCH_S + 1)
    assert await a.lesen("/1/60/0/50/76/0") == "32.6"
    assert a.verbindung.aufbauten == 2  # neu aufgebaut, Zuordnung neu gelesen
    assert a.routen.count("registry") == 2


async def test_verbindung_abgelehnt_liest_ueber_rest(modbus):
    a = Anlage(modbus, {2108: 325}, rest={"/1/60/0/50/76/0": "32.5"})
    a.verbindung.verbinden_scheitert = True
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    assert a.routen == ["enabled", "registry", "port"]  # ein Versuch, nicht einer je Adresse


async def test_zeitueberschreitung_ist_lesefehler_ohne_rest(modbus, gemeinsam):
    a = Anlage(modbus, {2108: modbus.ModbusZeitueberschreitung("frist")})
    assert await a.lesen("/1/60/0/50/76/0") is gemeinsam.FEHLGESCHLAGEN
    assert a.rest_gelesen == []


async def test_nach_zeitueberschreitung_kostet_die_naechste_adresse_keine_frist(modbus, gemeinsam):
    a = Anlage(modbus, {2108: modbus.ModbusZeitueberschreitung("frist"), 2109: 1000})
    assert await a.lesen("/1/60/0/50/76/0") is gemeinsam.FEHLGESCHLAGEN
    assert await a.lesen("/1/60/0/50/26/0") == "1.0"  # REST bis zum Neuversuch
    assert a.verbindung.gelesen == [2108]


async def test_zuordnung_mit_netzfehler_bricht_den_abruf_nicht_ab(modbus):
    a = Anlage(modbus, {2108: 325}, rest={"/1/60/0/50/76/0": "32.5"})
    rest_get = a.c._get

    async def _get(url, _semaphore=None, frist=None):
        if url.endswith("/config/ModbusTcp/registry"):
            raise TimeoutError
        return await rest_get(url, _semaphore)

    a.c._get = _get
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    assert a.c.modbus_zustand()["grund"] == "nicht_lesbar"


async def test_zuordnung_mit_serverfehler_laesst_modbus_an(modbus):
    a = Anlage(modbus, {2108: 325}, rest={"/1/60/0/50/76/0": "32.5"})
    a.zuordnung = (None, 503)
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    assert a.c.modbus_zustand()["grund"] == "nicht_lesbar"


@pytest.mark.parametrize("ausnahme", ["UngueltigeFunktion", "GeraetAntwortetNicht"])
async def test_ausnahme_an_einer_adresse_rest_probe_mit_wert(modbus, ausnahme):
    """01 oder 04 bei antwortendem Modul: einmal REST; liefert REST, bleibt die Adresse bei REST."""
    a = Anlage(
        modbus, {1001: getattr(modbus, ausnahme)(), 1250: 331}, rest={"/1/15/0/0/1/0": "22.0"}
    )
    assert await a.lesen("/1/15/0/0/1/0") == "22.0"
    assert await a.lesen("/1/15/0/0/1/0") == "22.0"
    assert a.verbindung.gelesen.count(1001) == 1
    assert a.rest_gelesen.count("/1/15/0/0/1/0") == 2


async def test_ausnahme_03_und_rest_ohne_wert_wird_leer_ohne_weitere_probe(modbus):
    a = Anlage(modbus, {1027: modbus.UngueltigerWert(), 1250: 331}, rest={"/1/15/0/59/52/0": None})
    assert await a.lesen("/1/15/0/59/52/0") is None
    assert await a.lesen("/1/15/0/59/52/0") is None
    assert a.rest_gelesen.count("/1/15/0/59/52/0") == 1
    assert a.verbindung.gelesen.count(1027) == 2  # weiter über Modbus, ohne REST


@pytest.mark.parametrize(
    ("ausnahme", "gelesen"),
    [("UngueltigeFunktion", [1063, 1063]), ("GeraetAntwortetNicht", [1063, 1250, 1063])],
)
async def test_ausnahme_bei_lebendem_modul_und_rest_ohne_wert_wird_leer(modbus, ausnahme, gelesen):
    """Der Datenpunkt fehlt wirklich: leer statt Lesefehler, danach eine Anfrage je Durchlauf."""
    a = Anlage(modbus, {1063: getattr(modbus, ausnahme)(), 1250: 331}, rest={"/1/15/3/2/9/0": None})
    a.c.modbus_typen["/1/15/3/2/9/0"] = 9
    assert await a.lesen("/1/15/3/2/9/0") is None
    assert await a.lesen("/1/15/3/2/9/0") is None
    assert a.rest_gelesen.count("/1/15/3/2/9/0") == 1
    assert a.verbindung.gelesen == gelesen


async def test_nach_gelungenem_lesen_ist_ein_stilles_modul_wieder_ein_lesefehler(modbus, gemeinsam):
    """Ein nachgerüsteter Fühler liefert; schweigt das Modul später, bleibt sein Wert stehen."""
    oid = "/1/15/0/0/1/0"
    a = Anlage(modbus, {1001: modbus.GeraetAntwortetNicht(), 1250: 331}, rest={oid: None})
    assert await a.lesen(oid) is None
    a.verbindung.register[1001] = 221
    assert await a.lesen(oid) == "22.1"
    a.verbindung.register.update(
        {1001: modbus.GeraetAntwortetNicht(), 1250: modbus.GeraetAntwortetNicht()}
    )
    assert await a.lesen(oid) is gemeinsam.FEHLGESCHLAGEN


async def test_04_am_ganzen_modul_lesefehler_ohne_rest(modbus, gemeinsam):
    a = Anlage(modbus, {1001: modbus.GeraetAntwortetNicht(), 1250: modbus.GeraetAntwortetNicht()})
    assert await a.lesen("/1/15/0/0/1/0") is gemeinsam.FEHLGESCHLAGEN
    assert a.rest_gelesen == []


@pytest.mark.parametrize("fehler", ["ModbusZeitueberschreitung", "ModbusVerbindungsfehler"])
async def test_haengende_modulprobe_pausiert_modbus(modbus, fehler):
    """Hängt die Modulprobe, baut die nächste Adresse keine Verbindung neu auf."""
    a = Anlage(
        modbus,
        {1001: modbus.GeraetAntwortetNicht(), 1250: getattr(modbus, fehler)("x"), 2108: 325},
        rest={"/1/15/0/0/1/0": "22.0", "/1/60/0/50/76/0": "32.5"},
    )
    assert await a.lesen("/1/15/0/0/1/0") == "22.0"
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    assert a.verbindung.gelesen == [1001, 1250]
    assert a.verbindung.aufbauten == 1


async def test_02_an_der_basis_modul_ueber_rest_bis_neue_zuordnung(modbus, monkeypatch):
    a = Anlage(modbus, {2108: 325}, rest={"/1/15/0/0/1/0": "22.0", "/1/15/0/3/58/0": "-0.3"})
    assert await a.lesen("/1/15/0/0/1/0") == "22.0"  # 1001 und 1250 mit 02
    assert await a.lesen("/1/15/0/3/58/0") == "-0.3"
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"  # die Wärmepumpe bleibt bei Modbus
    assert a.verbindung.gelesen == [1001, 1250, 2108]
    # Nach einer Stunde liest der Client die Zuordnung neu; jetzt antwortet die Basis.
    a.verbindung.register[1001] = 221
    jetzt = time.monotonic()
    monkeypatch.setattr(modbus, "_uhr", lambda: jetzt + 3601)
    assert await a.lesen("/1/15/0/0/1/0") == "22.1"
    assert a.routen.count("registry") == 2


async def test_vertauschte_basen_kein_wert_des_falschen_moduls(modbus, monkeypatch):
    """Nach „Register-Mapping“ wandern die Basen; beim Neuaufbau gilt die neue Zuordnung."""
    a = Anlage(modbus, {2108: 325, 1108: 999})
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"
    # Das Touch startet neu: Verbindung weg, Wärmepumpe jetzt an 1000, Infinity an 2000.
    a.verbindung.register = {2108: modbus.ModbusVerbindungsfehler("getrennt"), 1108: 330}
    a.zuordnung = (_zuordnung({WP: 1000, HK: 2000}), 200)
    a.rest["/1/60/0/50/76/0"] = "33.0"
    assert await a.lesen("/1/60/0/50/76/0") == "33.0"  # Rückfall im Durchlauf des Abrisses
    jetzt = time.monotonic()
    monkeypatch.setattr(modbus, "_uhr", lambda: jetzt + modbus.NEUVERSUCH_S + 1)
    # Nach dem Neuversuch über die neue Basis 1000.
    assert await a.lesen("/1/60/0/50/76/0") == "33.0"
    assert a.verbindung.gelesen[-1] == 1108


def test_knoten_ohne_neuron_id_faellt_aus_der_zuordnung(modbus):
    neuronen = {WP: NEURON[WP], HK: None}
    basen, fremd = modbus.basen_aus_zuordnung(_zuordnung(), neuronen, {WP: "2016", HK: "2102"})
    assert basen == {WP: BASIS[WP]}
    assert fremd == set()


async def test_ausnahme_waehrend_die_zuordnung_ohne_den_knoten_neu_kommt(modbus):
    """Liest ein anderer Vorgang die Zuordnung neu und fehlt der Knoten dort, liest REST."""
    a = Anlage(modbus, {}, rest={"/1/15/0/0/1/0": "22.0"})
    lesen = a.verbindung.lesen

    async def _lesen(adresse, anzahl=1):
        a.c._modbus_weg.basen = {WP: BASIS[WP]}
        return await lesen(adresse, anzahl)

    a.verbindung.lesen = _lesen
    assert await a.lesen("/1/15/0/0/1/0") == "22.0"
    assert a.verbindung.gelesen == [1001]


async def test_fremde_programmnummer_modul_ueber_rest(modbus):
    a = Anlage(modbus, {1001: 221}, rest={"/1/15/0/0/1/0": "22.0"})
    a.zuordnung = (_zuordnung(programm={WP: PROGRAMM[WP], HK: "90010020160a0501"}), 200)
    assert await a.lesen("/1/15/0/0/1/0") == "22.0"
    assert a.verbindung.gelesen == []


async def test_neue_erkennung_vergisst_die_rest_proben(modbus):
    a = Anlage(
        modbus, {1001: modbus.GeraetAntwortetNicht(), 1250: 331}, rest={"/1/15/0/0/1/0": "22.0"}
    )
    await a.lesen("/1/15/0/0/1/0")
    a.verbindung.register[1001] = 221
    a.c.modbus_erkannt({oid: {"typeId": t} for oid, t in TYPEN.items()})
    assert await a.lesen("/1/15/0/0/1/0") == "22.1"


# ---------------------------------------------------------------------------
# Abfragemenge: Was über Modbus kommt, kostet keine HTTP-Anfrage
# ---------------------------------------------------------------------------
UEBER_MODBUS = {
    "/1/60/0/50/76/0": (2108, 325),
    "/1/60/0/50/26/0": (2109, 1000),
    "/1/15/0/0/1/0": (1001, 221),
    "/1/15/0/3/58/0": (1059, 5),
}
NUR_REST = "/1/60/0/52/50/0"


def _anlage_mit_plan(modbus) -> Anlage:
    a = Anlage(modbus, dict(UEBER_MODBUS.values()))
    a.c.devices = [
        {"type": "sensor", "id": oid, "oid": oid, "device_id": oid.split("/")[2]}
        for oid in (*UEBER_MODBUS, NUR_REST)
    ]
    a.c._compute_poll_oids()
    assert a.c.abrufplan == {*UEBER_MODBUS, NUR_REST}
    return a


def _lage(a: Anlage) -> dict:
    from types import SimpleNamespace

    from custom_components.heatnexus.abruflage import lage

    budget = SimpleNamespace(
        laufzeit_tage=60,
        unter_budget=False,
        anfragen=0,
        seit="2026-12-01T00:00:00+00:00",
        dringend=False,
        hinweis_erreicht=False,
    )
    return lage(SimpleNamespace(client=a.c, takt=60, protokoll=budget))


async def _plan_lesen(a: Anlage) -> None:
    for oid in sorted(a.c.abrufplan):
        await a.lesen(oid)


async def test_werte_ueber_modbus_zaehlen_nicht_als_anfrage(modbus):
    a = _anlage_mit_plan(modbus)
    a.c.modbus = False
    ohne = a.c.abrufumfang()
    ohne_lage = _lage(a)
    assert ohne["adressen_ueber_modbus"] == 0 and ohne_lage["modbus"] is None

    a.c.modbus = True
    await _plan_lesen(a)
    mit = a.c.abrufumfang()
    assert mit["adressen"] == 5 and mit["adressen_ueber_modbus"] == 4
    rest = mit["anfragen_je_durchlauf"] - mit["nebenher_je_durchlauf"]
    assert rest == pytest.approx(1 / mit["takte"][a.c.abrufklasse(NUR_REST)], abs=0.1)
    # Der Heizkreis kommt ganz über Modbus und bleibt in der Tabelle, mit null Anfragen.
    assert {"geraet": HK, "anfragen_je_durchlauf": 0.0} in mit["je_geraet"]
    mit_lage = _lage(a)
    assert mit_lage["modbus"] == {"werte": 4, "ausfall": False, "hinweis": None, "port": 502}
    assert mit_lage["protokoll"]["hinweis_am"] > ohne_lage["protokoll"]["hinweis_am"]

    # Reißt die Verbindung ab, zählt jede Adresse wieder als Anfrage.
    a.verbindung.register[2108] = modbus.ModbusVerbindungsfehler("getrennt")
    await a.lesen("/1/60/0/50/76/0")
    assert a.c.abrufumfang()["anfragen_je_durchlauf"] == ohne["anfragen_je_durchlauf"]
    aus_lage = _lage(a)
    assert aus_lage["modbus"] == {"werte": 0, "ausfall": True, "hinweis": None, "port": 502}
    assert aus_lage["protokoll"]["hinweis_am"] == ohne_lage["protokoll"]["hinweis_am"]


@pytest.mark.parametrize(("status", "hinweis"), [(404, "ohne_register"), (503, None)])
async def test_ohne_zuordnung_zaehlt_jede_adresse_als_anfrage(modbus, status, hinweis):
    a = _anlage_mit_plan(modbus)
    a.zuordnung = (None, status)
    await _plan_lesen(a)
    assert a.c.abrufumfang()["adressen_ueber_modbus"] == 0
    assert _lage(a)["modbus"] == {
        "werte": 0,
        "ausfall": hinweis is None,
        "hinweis": hinweis,
        "port": 502,
    }


async def test_was_im_betrieb_zu_rest_wechselt_zaehlt_wieder(modbus):
    a = _anlage_mit_plan(modbus)
    # Die Wärmepumpe verliert ihre Basis, am Heizkreis antwortet eine Adresse nur über REST.
    del a.verbindung.register[2108], a.verbindung.register[2109]
    a.verbindung.register |= {1001: modbus.UngueltigeFunktion()}
    await _plan_lesen(a)
    assert a.c.modbus_gelesen(a.c.abrufplan) == {"/1/15/0/3/58/0"}
    assert _lage(a)["modbus"] == {"werte": 1, "ausfall": False, "hinweis": None, "port": 502}


# ---------------------------------------------------------------------------
# Verbindung gegen einen Modbus-Server
# ---------------------------------------------------------------------------
@pytest.fixture
def _sockets_erlauben():
    try:
        import pytest_socket
    except ImportError:
        yield
        return
    pytest_socket.enable_socket()
    yield


async def _server(antwort):
    """Server auf 127.0.0.1; `antwort(tid, pdu)` liefert die Bytes nach dem Kopf oder None (schweigen)."""
    verbindungen = []

    async def bedienen(leser, schreiber):
        verbindungen.append(schreiber)
        try:
            while kopf := await leser.readexactly(7):
                tid, _proto, laenge, _unit = struct.unpack(">HHHB", kopf)
                pdu = await leser.readexactly(laenge - 1)
                roh = antwort(tid, pdu)
                if roh is not None:
                    schreiber.write(roh)
                    await schreiber.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass

    server = await asyncio.start_server(bedienen, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1], verbindungen


def _rahmen(tid: int, pdu: bytes) -> bytes:
    return struct.pack(">HHHB", tid, 0, len(pdu) + 1, 1) + pdu


@pytest.mark.usefixtures("_sockets_erlauben")
async def test_verbindung_liest_register_und_ausnahme(modbus):
    werte = {2108: 325}

    def antwort(tid, pdu):
        fc, adresse, anzahl = struct.unpack(">BHH", pdu)
        assert (fc, anzahl) == (3, 1)
        if adresse in werte:
            return _rahmen(tid, struct.pack(">BBH", 3, 2, werte[adresse]))
        return _rahmen(tid, bytes([0x83, 4]))

    server, port, _ = await _server(antwort)
    v = modbus.ModbusVerbindung("127.0.0.1", port, frist=2)
    try:
        await v.verbinden()
        assert await v.lesen(2108) == 325
        with pytest.raises(modbus.GeraetAntwortetNicht):
            await v.lesen(2017)
        assert await v.lesen(2108) == 325  # dieselbe Verbindung
        assert v.verbunden
    finally:
        await v.schliessen()
        server.close()


@pytest.mark.usefixtures("_sockets_erlauben")
async def test_ein_abgebrochener_abruf_schliesst_die_verbindung(modbus):
    """Sonst käme die späte Antwort bei der nächsten Anfrage an."""
    gefragt = asyncio.Event()
    server, port, _ = await _server(lambda _tid, _pdu: gefragt.set())
    v = modbus.ModbusVerbindung("127.0.0.1", port, frist=5)
    try:
        await v.verbinden()
        auftrag = asyncio.create_task(v.lesen(2108))
        await gefragt.wait()
        auftrag.cancel()
        with pytest.raises(asyncio.CancelledError):
            await auftrag
        assert not v.verbunden
    finally:
        await v.schliessen()
        server.close()


@pytest.mark.usefixtures("_sockets_erlauben")
async def test_verbindung_liest_zwei_woerter_in_einer_anfrage(modbus):
    anfragen = []

    def antwort(tid, pdu):
        anfragen.append(struct.unpack(">BHH", pdu))
        return _rahmen(tid, struct.pack(">BBHH", 3, 4, 0x2345, 0x0001))

    server, port, _ = await _server(antwort)
    v = modbus.ModbusVerbindung("127.0.0.1", port, frist=2)
    try:
        await v.verbinden()
        assert await v.lesen(2252, 2) == 0x12345
        assert anfragen == [(3, 2252, 2)]
    finally:
        await v.schliessen()
        server.close()


@pytest.mark.usefixtures("_sockets_erlauben")
async def test_fremde_kennung_ist_rahmenfehler(modbus):
    server, port, _ = await _server(
        lambda tid, _pdu: _rahmen(tid + 1, struct.pack(">BBH", 3, 2, 1))
    )
    v = modbus.ModbusVerbindung("127.0.0.1", port, frist=2)
    try:
        await v.verbinden()
        with pytest.raises(modbus.ModbusVerbindungsfehler):
            await v.lesen(2108)
        assert not v.verbunden
    finally:
        server.close()


@pytest.mark.usefixtures("_sockets_erlauben")
async def test_schweigen_ist_zeitueberschreitung(modbus):
    server, port, _ = await _server(lambda _tid, _pdu: None)
    v = modbus.ModbusVerbindung("127.0.0.1", port, frist=0.2)
    try:
        await v.verbinden()
        with pytest.raises(modbus.ModbusZeitueberschreitung):
            await v.lesen(2108)
        assert not v.verbunden
    finally:
        server.close()


@pytest.mark.usefixtures("_sockets_erlauben")
async def test_abgelehnte_verbindung(modbus):
    server, port, _ = await _server(lambda _tid, _pdu: None)
    server.close()
    await server.wait_closed()
    v = modbus.ModbusVerbindung("127.0.0.1", port, frist=1)
    with pytest.raises(modbus.ModbusVerbindungsfehler):
        await v.verbinden()


@pytest.mark.usefixtures("_sockets_erlauben")
async def test_die_auskunft_hat_eine_eigene_kurze_frist(modbus, monkeypatch):
    """Die Steuerung nimmt an und schweigt; das Zeitfenster der Sitzung wartete zwei Minuten."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    server, port, _ = await _server(lambda _tid, _pdu: None)
    c = WindhagerHttpClient("127.0.0.1", "geheim", port=port)
    monkeypatch.setattr(modbus, "FRIST_S", 0.1)
    try:
        async with asyncio.timeout(3):
            assert await c._modbus_route("enabled") == (None, 0)
    finally:
        await c.close()
        server.close()


async def test_typeid_steht_im_erkennungscache(modbus):
    """Ein Start aus dem Zwischenspeicher liest keine Metadaten; der typeId kommt von dort."""
    a = Anlage(modbus, {2108: 325})
    a.c.modbus_erkannt({"/1/60/0/50/76/0": {"typeId": 13}, "/1/15/0/1/1/0": {"typeId": 13}})
    assert a.c.modbus_typen == {"/1/60/0/50/76/0": 13}
    b = Anlage(modbus, {2108: 325})
    b.c.modbus_typen = {}
    b.c.restore_discovery({**a.c.export_discovery(), "oids": [], "devices": []})
    assert await b.lesen("/1/60/0/50/76/0") == "32.5"


async def test_laden_aus_dem_zwischenspeicher_baut_die_ziele_neu(modbus):
    """Ein Laden nach dem ersten Abruf ersetzt die Ziele, die der Abruf schon gebaut hatte."""
    a = Anlage(modbus, {2108: 325})
    a.c.geraeteinfo["version"] = "2.0.11"
    assert await a.lesen("/1/60/0/50/76/0") == "1.0"
    stand = {**a.c.export_discovery(), "oids": [], "devices": []}
    stand["geraeteinfo"] = {"device": "mb6620-TEM/MB6621", "version": "3.3.0"}
    a.c.restore_discovery(stand)
    assert await a.lesen("/1/60/0/50/76/0") == "32.5"


# ---------------------------------------------------------------------------
# Wahl in den Optionen
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("optionen", "an", "port"),
    [
        ({}, True, None),
        # Die Betas legten einen Wahrheitswert ab, „aus“ auch ohne Zutun des Nutzers.
        ({"modbus": True}, True, None),
        ({"modbus": False}, True, None),
        ({"modbus": "aus"}, False, None),
        ({"modbus_port": 8502}, True, 8502),
    ],
)
async def test_die_wahl_wirkt_auf_den_client_und_laesst_den_erkennungsstand(
    hass, optionen, an, port
):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import _client_bauen
    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.erkennungsstand import umfang_der_anlage, umfang_fingerprint

    host, ohne = "192.0.2.10", "192.0.2.20"
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SYSTEMS: [{"host": host}, {"host": ohne}]},
        options={host: optionen, ohne: {}},
    )
    eintrag.add_to_hass(hass)
    umfang = umfang_der_anlage(hass, eintrag, host)
    client = _client_bauen({"host": host, "password": "geheim"}, umfang)
    assert (client.modbus, client.modbus_port) == (an, port)
    assert umfang_fingerprint(umfang) == umfang_fingerprint(umfang_der_anlage(hass, eintrag, ohne))


@pytest.mark.parametrize("optionen", [{}, {"modbus": False}, {"modbus": True}])
async def test_ein_bestehender_eintrag_liest_ueber_modbus_und_fragt_oefter_ab(
    hass, modbus, optionen
):
    """Register kosten keine Anfrage: Unter dem Budget wird der Abstand kürzer, nie unter das Intervall."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import _client_bauen
    from custom_components.heatnexus.client.abrufumfang import abstand_s, kosten_s
    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.erkennungsstand import umfang_der_anlage

    host = "192.0.2.10"

    async def durchlaeufe(gespeichert: dict) -> tuple[set[str], list[int]]:
        eintrag = MockConfigEntry(
            domain=DOMAIN, data={CONF_SYSTEMS: [{"host": host}]}, options={host: gespeichert}
        )
        eintrag.add_to_hass(hass)
        umfang = umfang_der_anlage(hass, eintrag, host)
        client = _client_bauen({"host": host, "password": "geheim"}, umfang)
        a = Anlage(modbus, dict(UEBER_MODBUS.values()), client=client)
        abstaende = []
        for adressen in ((*UEBER_MODBUS, NUR_REST),) * 2 + (tuple(UEBER_MODBUS),):
            vorher = a.c.anfragen_insgesamt
            for oid in adressen:
                await a.lesen(oid)
            abstaende.append(abstand_s((a.c.anfragen_insgesamt - vorher) * kosten_s(120), 60))
        return a.c.modbus_gelesen(UEBER_MODBUS), abstaende

    ueber_modbus, mit = await durchlaeufe(optionen)
    ohne_modbus, ohne = await durchlaeufe({"modbus": "aus"})
    assert ueber_modbus == set(UEBER_MODBUS) and ohne_modbus == set()
    assert mit[1] < ohne[1] and mit[2] == 60 < ohne[2]


def _optionsdialog(monkeypatch, client):
    from types import SimpleNamespace

    from custom_components.heatnexus.config_flow import WindhagerOptionsFlow

    koordinator = SimpleNamespace(client=client)
    eintrag = SimpleNamespace(options={}, runtime_data={"coordinators": {client.host: koordinator}})
    optionen = WindhagerOptionsFlow()
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))
    return optionen


@pytest.mark.parametrize(
    ("geraeteinfo", "feld"),
    [
        ({"device": "mb6620-TEM/MB6621", "version": "3.3.0"}, True),
        ({"device": "mb6620-TEM/MB6621", "version": "3.1.0"}, True),
        ({"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}, False),
        ({"device": "MB6621", "version": "0.10.8"}, False),
    ],
)
async def test_felder_nur_am_touch_ab_3_1(geraeteinfo, feld, monkeypatch):
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.geraeteinfo = geraeteinfo
    felder, _ = _optionsdialog(monkeypatch, client)._modbusfelder(client.host, {})
    assert [str(k) for k in felder] == (["modbus", "modbus_port"] if feld else [])


@pytest.mark.parametrize(
    ("gespeichert", "vorgabe"),
    [
        ({}, "automatisch"),
        ({"modbus": False}, "automatisch"),
        ({"modbus": True}, "automatisch"),
        ({"modbus": "aus"}, "aus"),
    ],
)
async def test_das_feld_zeigt_die_gespeicherte_wahl(modbus, monkeypatch, gespeichert, vorgabe):
    a = Anlage(modbus, {2108: 325})
    felder, _ = _optionsdialog(monkeypatch, a.c)._modbusfelder(a.c.host, gespeichert)
    feld = next(iter(felder))
    assert feld.default() == vorgabe
    assert felder[feld].config["options"] == ["automatisch", "aus"]


async def test_der_text_am_feld_folgt_dem_zustand(modbus, monkeypatch):
    a = Anlage(modbus, {2108: 325})
    dialog = _optionsdialog(monkeypatch, a.c)

    def feld(je_anlage=None) -> str:
        return str(next(iter(dialog._modbusfelder(a.c.host, je_anlage or {})[0])))

    assert feld() == "modbus"
    await a.lesen(VORLAUF)
    assert feld() == "modbus_laeuft"
    b = Anlage(modbus, {2108: 325})
    b.an = b.zuordnung = (None, 401)
    dialog = _optionsdialog(monkeypatch, b.c)
    await b.lesen(VORLAUF)
    assert feld() == "modbus_zugang"
    assert feld({"modbus": "aus"}) == "modbus"


AUS, OHNE_LISTE = ({"enabled": False}, 200), (None, 404)


@pytest.mark.parametrize(
    ("antworten", "port_zu", "hinweis"),
    [
        ({"an": AUS}, False, "server_aus"),
        ({"an": AUS, "zuordnung": OHNE_LISTE}, False, "server_aus_ohne_register"),
        ({"zuordnung": OHNE_LISTE}, False, "ohne_register"),
        ({}, True, "port_zu"),
        ({"c.port": 8080}, False, "weiterleitung"),
        # Kein Hinweis: Modbus läuft, der Zugang reicht nicht, das Touch kennt die Routen nicht.
        ({}, False, None),
        ({"an": (None, 403), "zuordnung": (None, 403)}, False, None),
        ({"an": (None, 404), "zuordnung": OHNE_LISTE}, False, None),
        ({"an": (None, 404)}, True, None),
        ({"an": (None, 404), "c.port": 8080}, False, None),
    ],
)
async def test_hinweis_nur_wo_der_nutzer_etwas_tun_kann(
    modbus, monkeypatch, antworten, port_zu, hinweis
):
    a = _anlage_mit_plan(modbus)
    a.c.port = antworten.get("c.port", 80)
    vars(a).update(antworten)
    a.verbindung.verbinden_scheitert = port_zu
    await _plan_lesen(a)
    assert (_lage(a)["modbus"] or {}).get("hinweis") == hinweis
    dialog = _optionsdialog(monkeypatch, a.c)
    felder, platzhalter = dialog._modbusfelder(a.c.host, {})
    assert (str(next(iter(felder))) == f"modbus_{hinweis}") is (hinweis is not None)
    assert platzhalter == {"port": "502"}
    # „Aus“ in den Optionen: kein Hinweis, weder dort noch in der Karte.
    a.c.modbus = False
    assert _lage(a)["modbus"] is None
    assert str(next(iter(dialog._modbusfelder(a.c.host, {"modbus": "aus"})[0]))) == "modbus"


async def test_ein_neustart_des_touch_ist_ein_ausfall_und_kein_hinweis(modbus, monkeypatch):
    a = _anlage_mit_plan(modbus)
    await _plan_lesen(a)
    a.verbindung.verbunden, a.verbindung.verbinden_scheitert = False, True
    await _plan_lesen(a)
    assert _lage(a)["modbus"] == {"werte": 0, "ausfall": True, "hinweis": None, "port": 502}


def test_jede_lage_hat_ihren_text_in_jeder_sprache(modbus):
    import json
    from pathlib import Path

    import custom_components.heatnexus as paket
    from custom_components.heatnexus.const import MODBUS_FELDER

    assert {f"modbus_{grund}" for grund in modbus.BEHEBBAR} < set(MODBUS_FELDER)
    for datei in (Path(paket.__file__).parent / "translations").glob("*.json"):
        schritt = json.loads(datei.read_text("utf-8"))["options"]["step"]["system"]
        for teil in ("data", "data_description"):
            assert {*MODBUS_FELDER, "modbus_port"} <= set(schritt[teil]), datei.stem
        texte = schritt["data_description"]
        assert len({texte[feld] for feld in MODBUS_FELDER}) == len(MODBUS_FELDER)
        # Das Initialisieren vergibt alle Register neu; genannt wird es nur, wo sie fehlen.
        ohne = {feld for feld in MODBUS_FELDER if "apping" in texte[feld]}
        assert ohne == {"modbus_server_aus_ohne_register", "modbus_ohne_register"}


@pytest.mark.parametrize("feld", ["modbus", "modbus_laeuft", "modbus_zugang", "modbus_port_zu"])
@pytest.mark.parametrize("wahl", ["automatisch", "aus"])
def test_gespeichert_wird_nur_aus(feld, wahl):
    from custom_components.heatnexus.formulare import modbus_lesen, normalize_options

    eingabe = {feld: wahl, "modbus_port": 8502}
    modbus_lesen({}, eingabe)
    ergebnis = normalize_options(eingabe)
    assert ergebnis.get("modbus") == ("aus" if wahl == "aus" else None)
    assert ergebnis["modbus_port"] == 8502
    assert feld not in ergebnis or feld == "modbus"


@pytest.mark.parametrize("wert", [True, False, None, "automatisch"])
def test_automatisch_schreibt_keinen_schluessel_fuer_modbus(wert):
    from custom_components.heatnexus.formulare import normalize_options

    assert not {"modbus", "modbus_port"} & set(normalize_options({"modbus": wert}))


def test_ohne_geladene_anlage_bleibt_die_wahl_stehen():
    from custom_components.heatnexus.formulare import modbus_lesen, normalize_options

    eingabe: dict = {}
    modbus_lesen({"modbus": "aus", "modbus_port": 8502}, eingabe)
    gespeichert = normalize_options(eingabe)
    assert (gespeichert["modbus"], gespeichert["modbus_port"]) == ("aus", 8502)


def test_ein_geleerter_port_nimmt_wieder_den_vom_touch():
    from custom_components.heatnexus.formulare import modbus_lesen, normalize_options

    eingabe = {"modbus": "automatisch"}
    modbus_lesen({"modbus_port": 8502}, eingabe)
    assert "modbus_port" not in normalize_options(eingabe)


# ---------------------------------------------------------------------------
# REST fällt aus, der Modbus-Server läuft weiter
# ---------------------------------------------------------------------------
class RestSitzung:
    """Beantwortet jede REST-Anfrage mit demselben Status oder gar nicht."""

    def __init__(self) -> None:
        """Zu Beginn antwortet die Weboberfläche."""
        self.status: int | None = 200

    @asynccontextmanager
    async def request(self, _methode, url, **_):
        if self.status is None:
            raise OSError("Verbindung abgelehnt")
        rumpf = b"[]" if url.endswith("/lookup/1") else b'{"value": "55.0"}'
        yield SimpleNamespace(status=self.status, read=AsyncMock(return_value=rumpf))

    async def close(self) -> None:
        """Nichts zu schließen."""


@pytest.mark.parametrize("status", [None, 502])
async def test_ohne_rest_ist_der_durchlauf_trotz_modbus_gescheitert(modbus, status, monkeypatch):
    """Meldungen und Werte ohne Register stünden sonst ohne Ende still, ohne dass es auffällt."""
    from custom_components.heatnexus.client import transport
    from custom_components.heatnexus.exceptions import CannotConnect

    monkeypatch.setattr(transport, "LESE_WIEDERHOLPAUSE_S", 0)
    a = Anlage(modbus, {2108: 325})
    ueber_modbus, nur_rest = "/1/60/0/50/76/0", "/1/60/0/20/61/0"
    await a.lesen(ueber_modbus)
    c = a.c
    del c._get
    c._session = sitzung = RestSitzung()
    c.oids, c.poll_oids = set(), {ueber_modbus, nur_rest}
    c.devices = [{"type": "device_status", "id": "x", "device_id": "g"}]
    c.profil_wahl = "standard"
    c._plan_profil = c.profil
    assert (await c.fetch_all())["oids"] == {ueber_modbus: "32.5", nur_rest: "55.0"}

    sitzung.status = status
    with pytest.raises(CannotConnect):
        await c.fetch_all()

    sitzung.status = 200
    assert (await c.fetch_all())["oids"][ueber_modbus] == "32.5"
