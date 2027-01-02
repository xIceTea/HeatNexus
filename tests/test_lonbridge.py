"""Verbindung zur LON-Bridge und eine ganze Anlage über den Bus, verglichen mit REST."""

from __future__ import annotations

import asyncio
import functools
import json
from pathlib import Path
import re
import time

import pytest

from .anlagenkatalog import HOST, UMFAENGE, Nachspiel
from .conftest import requires_ha
from .lon_kern import KERN, VEROEFFENTLICHT, KernBridge
from .lon_nachbildung import (
    FASSUNGEN,
    Bus,
    Nachbildung,
    kesselanlage,
    modulanlage,
    pruefanlage,
)

pytestmark = [requires_ha(), pytest.mark.usefixtures("socket_enabled")]

PASSWORT = "prüfwort"
ANLAGEN = ("biowin-1403", "logwin-puffer", "purowin-uml-puffer", "biowin-hybrid")
# Diese beiden Felder enthalten die Adresse der Steuerung.
OHNE_VERGLEICH = {"alt_id", "alt_device_id"}
LEISTUNG = "/1/60/0/0/9/0"


@pytest.fixture(autouse=True)
def ohne_lesepause(monkeypatch):
    """Zwischen zwei Lesungen nach dem Schreiben wartet kein Test."""
    from custom_components.heatnexus.client import lon_schreiben

    monkeypatch.setattr(lon_schreiben, "LESE_PAUSE_S", 0)


@pytest.fixture
async def bruecke():
    """Eine nachgebildete Bridge mit der BioWIN; zurück kommen sie und eine Funktion für Clients."""
    from custom_components.heatnexus.client.lonbridge import LonBridgeClient

    server = Nachbildung(Bus(pruefanlage("biowin-1403")), PASSWORT)
    port = await server.starten()
    clients = []

    def client(passwort: str = PASSWORT, host: str = "127.0.0.1", **mehr):
        neu = LonBridgeClient(host, passwort, port=port, **mehr)
        neu.bridge._abstand_s = 0
        clients.append(neu)
        return neu

    yield server, client
    for offen in clients:
        await offen.close()
    await server.beenden()


# --- Verbindung und Fehler ---------------------------------------------------------------------


async def test_die_verbindungspruefung_liefert_die_struktur(bruecke):
    _, client = bruecke
    struktur, status = await client().probe()
    assert status == 200
    assert [(k["nodeId"], k["neuronId"]) for k in struktur][:2] == [
        (15, "02a4c6e8000f"),
        (16, "02a4c6e80010"),
    ]
    assert struktur[0]["functions"] == [
        {"name": "Kreis 15", "fctId": 0, "fctType": 14, "lock": False}
    ]
    # Der Kessel und das Bediengerät nennen keine Funktion.
    assert [k["functions"] for k in struktur if k["nodeId"] in (60, 90)] == [[], []]


async def test_falsches_passwort_ist_ein_anmeldefehler(bruecke):
    server, client = bruecke
    falsch = client("falsch")
    assert await falsch.probe() == (None, 401)
    assert falsch.auth_errors == 1
    assert "falsch" not in "".join(server.zeilen)


@pytest.mark.parametrize("grund", ["TIMEOUT", "BUSY", "NACK"])
async def test_ohne_antwort_bleibt_der_letzte_wert(bruecke, grund):
    from custom_components.heatnexus.client.gemeinsam import FEHLGESCHLAGEN

    server, client = bruecke
    c = client()
    await c.probe()
    server.bus.anfragen.clear()
    fragen = []
    server.stoerung = lambda knoten, apdu: fragen.append(apdu) or grund
    assert await c._fetch_oid(LEISTUNG) == (LEISTUNG, FEHLGESCHLAGEN)
    assert len(fragen) == 1, "HeatNexus wiederholt nicht"
    assert c.auth_errors == 0


@pytest.mark.parametrize(
    ("grund", "text"),
    [
        ("DENIED", "lon_abgelehnt"),
        ("TXOFF", "lon_sender_aus"),
        ("WAIT", "lon_sender_wartet"),
        ("SILENT", "lon_bus_still"),
        ("RATE", "lon_bus_andere_rate"),
        ("TAKEN", "lon_nummer_belegt"),
        ("FAULT", "lon_sender_stoerung"),
    ],
)
async def test_absage_der_bridge_ist_kein_anmeldefehler(bruecke, grund, text):
    from custom_components.heatnexus.client.gemeinsam import FEHLGESCHLAGEN

    server, client = bruecke
    c = client()
    await c.probe()
    server.stoerung = lambda knoten, apdu: grund
    assert await c._fetch_oid(LEISTUNG) == (LEISTUNG, FEHLGESCHLAGEN)
    assert c._letzter_lesefehler.translation_key == text
    assert c.auth_errors == 0


async def test_knotensuche_bei_ausgeschaltetem_sender(bruecke):
    from custom_components.heatnexus.exceptions import CannotConnect

    server, client = bruecke
    server.sender_an = False
    with pytest.raises(CannotConnect) as fehler:
        await client().probe()
    assert fehler.value.translation_key == "lon_sender_aus"


async def test_sucht_die_bridge_schon_selbst_wartet_die_suche(bruecke, monkeypatch):
    """Die Suche auf der Seite der Bridge dauert Sekunden; danach ist die eigene an der Reihe."""
    from custom_components.heatnexus.client import lon_leitung

    monkeypatch.setattr(lon_leitung, "BESETZT_PAUSE_S", 0)
    server, client = bruecke
    server.sender_an, server.sperrgrund = False, "BUSY"
    befehl, suchen = server._befehl, []

    def zaehlen(schreiber, art, teile):
        if art == "SCAN":
            suchen.append(1)
            server.sender_an = len(suchen) == 3
        befehl(schreiber, art, teile)

    monkeypatch.setattr(server, "_befehl", zaehlen)
    assert await client().bridge.suchen()
    assert len(suchen) == 3


async def test_schweigt_die_bridge_wird_neu_verbunden(bruecke, monkeypatch):
    from custom_components.heatnexus.client import lon_leitung
    from custom_components.heatnexus.client.gemeinsam import FEHLGESCHLAGEN

    server, client = bruecke
    c = client()
    await c.probe()
    monkeypatch.setattr(lon_leitung, "ANTWORT_S", 0.05)
    server.stoerung = lambda knoten, apdu: "stumm"
    assert await c._fetch_oid(LEISTUNG) == (LEISTUNG, FEHLGESCHLAGEN)
    assert c._letzter_lesefehler.translation_key == "lon_keine_antwort"
    server.stoerung = None
    monkeypatch.setattr(lon_leitung, "ANTWORT_S", 5)
    assert (await c._fetch_oid(LEISTUNG))[1] is not FEHLGESCHLAGEN
    assert server.anmeldungen == 2


async def test_ohne_bridge_endet_der_abruf_beim_ersten_versuch(bruecke, monkeypatch):
    """Eine stromlose Bridge schweigt, statt abzulehnen: Jede weitere Anfrage kostete die volle Frist."""
    from custom_components.heatnexus.client import lon_leitung
    from custom_components.heatnexus.exceptions import CannotConnect

    _, client = bruecke
    c = client()
    await c.probe()
    await c.async_init()
    versuche = []

    async def schweigen(*_args, **_mehr):
        versuche.append(1)
        await asyncio.sleep(60)

    c.bridge._trennen()
    monkeypatch.setattr(lon_leitung, "VERBINDUNG_TIMEOUT", 0.05)
    monkeypatch.setattr(lon_leitung, "NEUVERSUCH_S", 0)
    monkeypatch.setattr(lon_leitung.asyncio, "open_connection", schweigen)
    with pytest.raises(CannotConnect) as fehler:
        await c.fetch_all(25)
    assert fehler.value.translation_key == "lon_keine_antwort" and len(versuche) == 1


@pytest.mark.parametrize("grund", ["SILENT", "TXOFF"])
async def test_ein_gescheiterter_abruf_nennt_den_grund_der_bridge(bruecke, grund):
    from custom_components.heatnexus.client.lon_fehler import _ABSAGEN
    from custom_components.heatnexus.exceptions import CannotConnect

    server, client = bruecke
    c = client()
    await c.probe()
    await c.async_init()
    await c.fetch_all()
    server.stoerung = lambda *_: grund
    with pytest.raises(CannotConnect) as fehler:
        await c.fetch_all(25)
    assert fehler.value.translation_key == _ABSAGEN[grund]


async def test_ein_unbekannter_name_heisst_bridge_ohne_antwort(bruecke, monkeypatch):
    import socket

    from custom_components.heatnexus.client import lon_leitung
    from custom_components.heatnexus.client.lon_fehler import ausfallgrund
    from custom_components.heatnexus.exceptions import CannotConnect, NameUnbekannt

    async def unbekannt(*args, **kwargs):
        raise socket.gaierror(11001, "getaddrinfo failed")

    monkeypatch.setattr(lon_leitung.asyncio, "open_connection", unbekannt)
    with pytest.raises(NameUnbekannt) as fehler:
        await bruecke[1]().fetch_all()
    assert ausfallgrund(fehler.value) == "lon_keine_antwort"
    assert ausfallgrund(CannotConnect()) is ausfallgrund(TimeoutError()) is None


async def test_nach_einem_abbruch_verbindet_die_naechste_anfrage(bruecke):
    from custom_components.heatnexus.client.gemeinsam import FEHLGESCHLAGEN

    server, client = bruecke
    c = client()
    await c.probe()
    server.trennen()
    await asyncio.sleep(0.05)
    assert (await c._fetch_oid(LEISTUNG))[1] is not FEHLGESCHLAGEN


async def test_ein_abgebrochener_abruf_verschiebt_keine_antwort(bruecke):
    server, client = bruecke
    c = client()
    await c.probe()
    richtig = await c._fetch_oid(LEISTUNG)
    server.stoerung = lambda knoten, apdu: "stumm"
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05):
            await c._fetch_oid("/1/60/0/0/7/0")
    server.stoerung = None
    assert await c._fetch_oid(LEISTUNG) == richtig


async def test_nicht_erreichbar_versucht_es_nicht_je_anfrage(unused_tcp_port):
    from custom_components.heatnexus.client.lon_leitung import Bridge
    from custom_components.heatnexus.exceptions import CannotConnect

    bridge = Bridge("127.0.0.1", unused_tcp_port, PASSWORT)
    fehler = []
    for _ in range(2):
        with pytest.raises(CannotConnect) as info:
            await bridge.suchen()
        fehler.append(info.value)
    assert fehler[0] is fehler[1]


@pytest.mark.parametrize(
    ("zeile", "grund"),
    [
        ("HNLON 2 0.1.0 {zufall}", "lon_fassung_fremd"),
        # Was nach der Fassung kommt, darf eine andere Firmware ändern.
        ("HNLON 2 0.9.0", "lon_fassung_fremd"),
        ("HTTP/1.1 400 Bad Request", "lon_keine_bridge"),
        ("HNLON x 0.1.0 {zufall}", "lon_keine_bridge"),
        ("HNLON 1 0.1.0 00", "lon_keine_bridge"),
    ],
)
async def test_etwas_anderes_als_eine_bridge(bruecke, zeile, grund):
    from custom_components.heatnexus.exceptions import CannotConnect

    server, client = bruecke
    server.begruessung = zeile
    with pytest.raises(CannotConnect) as fehler:
        await client().probe()
    assert fehler.value.translation_key == grund


async def test_nach_dem_schliessen_verbindet_keine_wartende_anfrage(bruecke):
    from custom_components.heatnexus.exceptions import CannotConnect

    server, client = bruecke
    c = client()
    await c.probe()
    async with c.bridge.anhalten():
        wartend = asyncio.create_task(c.bridge.frage(60, bytes.fromhex("0B020A")))
        await asyncio.sleep(0)
        await c.bridge.schliessen()
        vorher = len(server.zeilen)
    with pytest.raises(CannotConnect):
        await wartend
    assert len(server.zeilen) == vorher
    assert c.bridge._lebenszeichen is None


async def test_schliessen_waehrend_des_verbindens_laesst_nichts_offen(bruecke):
    from custom_components.heatnexus.exceptions import CannotConnect

    _, client = bruecke
    c = client()
    oeffnen = c.bridge._oeffnen

    async def geschlossen_waehrenddessen():
        await c.bridge.schliessen()
        await oeffnen()

    c.bridge._oeffnen = geschlossen_waehrenddessen
    with pytest.raises(CannotConnect) as fehler:
        await c.bridge.frage(60, bytes.fromhex("0B020A"))
    assert fehler.value.translation_key == "verbindung_geschlossen"
    assert c.bridge._lebenszeichen is None
    assert c.bridge._schreiber is None


async def test_grossbuchstaben_in_der_adresse(bruecke):
    _, client = bruecke
    c = client(host="LON-Bridge.local")
    c.bridge.host = "127.0.0.1"
    await c.probe()
    daten, status = await c.fetch_object("/1/15/0/3/61/0")
    assert status == 200 and daten["value"]


async def test_zwischen_zwei_anfragen_liegt_der_abstand(bruecke):
    _, client = bruecke
    c = client()
    await c.probe()
    c.bridge._abstand_s = 0.1
    begonnen = time.monotonic()
    await asyncio.gather(*(c._fetch_oid(LEISTUNG) for _ in range(3)))
    assert time.monotonic() - begonnen >= 0.28


async def test_nach_einer_absage_der_bridge_folgt_die_naechste_frage_sofort(bruecke):
    """Der Bus hat davon nichts gemerkt; ein ganzer Abruf dauerte sonst 20 Sekunden."""
    server, client = bruecke
    c = client()
    await c.probe()
    server.stoerung = lambda knoten, apdu: "WAIT"
    await c._fetch_oid(LEISTUNG)
    c.bridge._abstand_s, c.bridge._zuletzt = 5, 0.0
    begonnen = time.monotonic()
    await asyncio.gather(*(c._fetch_oid(LEISTUNG) for _ in range(3)))
    assert time.monotonic() - begonnen < 2


async def test_lebenszeichen(bruecke, monkeypatch):
    from custom_components.heatnexus.client import lon_leitung

    monkeypatch.setattr(lon_leitung, "LEBENSZEICHEN_S", 0.05)
    server, client = bruecke
    c = client()
    await c.probe()
    await asyncio.sleep(0.2)
    assert "PING" in server.zeilen
    await c.close()
    assert c.bridge._lebenszeichen is None


# --- Nur lesen, bis auf einen Wert ----------------------------------------------------------------

KORREKTUR = "/1/15/0/3/58/0"


def _schreibbefehle(server) -> list[tuple[int, bytes]]:
    return [(k, a) for k, a in server.bus.anfragen if a[:1] == b"\x0e" and a[3] == 0x23]


async def test_jeder_schreibweg_wird_abgelehnt(bruecke):
    """Ab Werk ist auch der Korrekturwert gesperrt."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    server, client = bruecke
    c = client()
    await c.probe()
    vorher = len(server.bus.anfragen)
    wege = (
        lambda: c.update(KORREKTUR, "0.5"),
        lambda: c.update("/1/15/0/3/50/0", "1"),
        lambda: c.write_object("/1/15/0/3/61/0", {"value": []}),
        # Ein Gesamtzähler und eine unbekannte Adresse nennen denselben Grund.
        lambda: c.update("/1/60/0/23/103/0", "1"),
        lambda: c.update("/1/99/0/0/0/0", "1"),
    )
    for weg in wege:
        with pytest.raises(WindhagerWriteError) as fehler:
            await weg()
        assert fehler.value.translation_key == "lon_nur_lesen"
    for methode in ("PUT", "POST", "DELETE"):
        with pytest.raises(WindhagerWriteError):
            async with c._anfrage(methode, c.basis):
                pass
    with pytest.raises(WindhagerWriteError):
        await c.bridge.frage(60, bytes.fromhex("0B030AC8"))
    assert len(server.bus.anfragen) == vorher


async def test_mit_schalter_schreibt_die_bridge_den_korrekturwert(bruecke):
    server, client = bruecke
    c = client()
    c.schreiben_erlaubt = True
    gemeldet = []
    c.nach_zuruecklesen = lambda *werte: gemeldet.append(werte)
    await c.probe()
    alt = server.bus.saetze[KORREKTUR]["value"]
    await c.update(KORREKTUR, "-0.5")
    assert server.bus.saetze[KORREKTUR]["value"] == "-0.5"
    assert [k for k, _ in _schreibbefehle(server)] == [15]
    eintrag = c.schreibprotokoll[-1]
    assert (eintrag["adresse"], eintrag["vorher"], eintrag["geschrieben"]) == (
        "15/0/3/58/0",
        alt,
        "-0.5",
    )
    assert (eintrag["zurueckgelesen"], eintrag["gleich"]) == ("-0.5", True)
    assert gemeldet == [(KORREKTUR, alt, "-0.5", "-0.5", True)]
    schreiben = (await c.diagnose())["schreiben"]
    assert schreiben["erlaubt"] is True
    assert schreiben["protokoll"] == [eintrag]
    assert [v[2:4] for v in c.schreibvorgaenge] == [(KORREKTUR, "-0.5")], (
        "gilt als eigenes Schreiben"
    )


@pytest.mark.parametrize(
    ("oid", "wert", "grund"),
    [
        ("/1/15/0/3/50/0", "1", "lon_nur_lesen"),
        ("/1/15/0/3/58/1", "0.5", "lon_nur_lesen"),
        ("/1/60/0/3/58/0", "0.5", "lon_nur_lesen"),
        ("/1/99/0/3/58/0", "0.5", "lon_nur_lesen"),
        (KORREKTUR, "3.1", "wert_ausserhalb"),
        (KORREKTUR, "-3.5", "wert_ausserhalb"),
        (KORREKTUR, "x", "wert_ausserhalb"),
    ],
)
async def test_mit_schalter_bleibt_jeder_andere_wert_gesperrt(bruecke, oid, wert, grund):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    server, client = bruecke
    c = client()
    c.schreiben_erlaubt = True
    await c.probe()
    with pytest.raises(WindhagerWriteError) as fehler:
        await c.update(oid, wert)
    assert fehler.value.translation_key == grund
    assert not _schreibbefehle(server)
    with pytest.raises(WindhagerWriteError):
        await c.write_object("/1/15/0/3/61/0", {"value": []})


@pytest.mark.parametrize("merkmal", ["_sicherheit", "_pruefen", "writeProt"])
async def test_meldet_das_geraet_einen_schutz_schreibt_heatnexus_nicht(bruecke, merkmal):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    server, client = bruecke
    c = client()
    c.schreiben_erlaubt = True
    await c.probe()
    server.bus.saetze[KORREKTUR][merkmal] = True
    with pytest.raises(WindhagerWriteError) as fehler:
        await c.update(KORREKTUR, "0.5")
    assert fehler.value.translation_key == "lon_nur_lesen"
    assert not _schreibbefehle(server)


async def test_ein_abweichender_wert_wird_gemeldet_und_nicht_wiederholt(bruecke, monkeypatch):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    server, client = bruecke
    c = client()
    c.schreiben_erlaubt = True
    gemeldet = []
    c.nach_zuruecklesen = lambda *werte: gemeldet.append(werte)
    await c.probe()
    nachgeholt = []
    monkeypatch.setattr(c, "nachholen", nachgeholt.append)
    server.bus.uebernimmt = False
    alt = server.bus.saetze[KORREKTUR]["value"]
    with pytest.raises(WindhagerWriteError) as fehler:
        await c.update(KORREKTUR, "1.5")
    assert fehler.value.translation_key == "lon_zurueckgelesen"
    assert fehler.value.translation_placeholders == {"alt": alt, "soll": "1.5"}
    assert len(_schreibbefehle(server)) == 1, "HeatNexus schreibt nicht ein zweites Mal"
    assert gemeldet == [(KORREKTUR, alt, "1.5", alt, False)]
    eintrag = c.schreibprotokoll[-1]
    assert (eintrag["vorher"], eintrag["zurueckgelesen"], eintrag["gleich"]) == (alt, alt, False)
    assert nachgeholt == [[KORREKTUR]], "der nächste Abruf liest, was wirklich gilt"


async def test_ein_verspaetet_uebernommener_wert_ist_kein_fehler(bruecke):
    server, client = bruecke
    c = client()
    c.schreiben_erlaubt = True
    await c.probe()
    satz = server.bus.saetze[KORREKTUR]
    server.bus.uebernimmt = False
    gelesen = []

    def spaet(knoten, apdu):
        if _schreibbefehle(server) and apdu[3] == 0x21:
            gelesen.append(apdu)
            if len(gelesen) == 2:
                satz["value"] = "1.5"

    server.stoerung = spaet
    await c.update(KORREKTUR, "1.5")
    assert len(gelesen) == 2 and len(_schreibbefehle(server)) == 1
    assert c.schreibprotokoll[-1]["gleich"] is True


async def test_schweigt_der_heizkreis_nach_dem_schreiben_gilt_nichts_als_abweichend(bruecke):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    server, client = bruecke
    c = client()
    c.schreiben_erlaubt = True
    gemeldet = []
    c.nach_zuruecklesen = lambda *werte: gemeldet.append(werte)
    await c.probe()
    server.stoerung = lambda knoten, apdu: (
        "TIMEOUT" if _schreibbefehle(server) and apdu[3] == 0x21 else None
    )
    with pytest.raises(WindhagerWriteError) as fehler:
        await c.update(KORREKTUR, "1.0")
    assert fehler.value.translation_key == "lon_nicht_zurueckgelesen"
    assert not gemeldet
    eintrag = c.schreibprotokoll[-1]
    assert (eintrag["zurueckgelesen"], eintrag["gleich"]) == (None, None)


async def test_ein_abbruch_nach_dem_senden_laesst_den_alten_wert_im_protokoll(bruecke, monkeypatch):
    server, client = bruecke
    c = client()
    c.schreiben_erlaubt = True
    await c.probe()
    alt, nachgeholt = server.bus.saetze[KORREKTUR]["value"], []
    monkeypatch.setattr(c, "nachholen", nachgeholt.append)

    async def abgebrochen(*_):
        raise asyncio.CancelledError

    monkeypatch.setattr(c, "_zuruecklesen", abgebrochen)
    with pytest.raises(asyncio.CancelledError):
        await c.update(KORREKTUR, "1.0")
    eintrag = c.schreibprotokoll[-1]
    assert (eintrag["vorher"], eintrag["geschrieben"], eintrag["gleich"]) == (alt, "1.0", None)
    assert nachgeholt == [[KORREKTUR]]


async def test_verstummt_die_bridge_beim_schreiben_bleibt_der_alte_wert_im_protokoll(
    bruecke, monkeypatch
):
    from custom_components.heatnexus.exceptions import CannotConnect, mit_text

    server, client = bruecke
    c = client()
    c.schreiben_erlaubt = True
    await c.probe()
    alt = server.bus.saetze[KORREKTUR]["value"]
    fragen, nachgeholt = c.bridge.frage, []
    monkeypatch.setattr(c, "nachholen", nachgeholt.append)

    async def frage(knoten, apdu):
        if apdu[3] == 0x23:
            raise mit_text(CannotConnect, "lon_keine_antwort", anlage="bridge")
        return await fragen(knoten, apdu)

    monkeypatch.setattr(c.bridge, "frage", frage)
    with pytest.raises(CannotConnect):
        await c.update(KORREKTUR, "1.0")
    eintrag = c.schreibprotokoll[-1]
    assert (eintrag["vorher"], eintrag["geschrieben"], eintrag["fehler"]) == (
        alt,
        "1.0",
        "lon_keine_antwort",
    )
    assert nachgeholt == [[KORREKTUR]]


async def test_ohne_quittung_steht_der_alte_wert_im_protokoll(bruecke):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    server, client = bruecke
    c = client()
    c.schreiben_erlaubt = True
    await c.probe()
    alt = server.bus.saetze[KORREKTUR]["value"]
    server.stoerung = lambda knoten, apdu: "TIMEOUT" if apdu[3] == 0x23 else None
    with pytest.raises(WindhagerWriteError) as fehler:
        await c.update(KORREKTUR, "1.0")
    assert fehler.value.translation_key == "schreiben_nicht_erreichbar"
    eintrag = c.schreibprotokoll[-1]
    assert (eintrag["vorher"], eintrag["geschrieben"], eintrag["zurueckgelesen"]) == (
        alt,
        "1.0",
        None,
    )


async def test_pfade_ohne_gegenstueck_kosten_keine_anfrage(bruecke):
    server, client = bruecke
    c = client()
    await c.probe()
    vorher = len(server.zeilen)
    for pfad in (
        "/api/1.0/datapoints", "/api/1.0/info/deviceinfo", "/WsFUP7030/api/1.0/info/LONApp",
        "/api/1.0/nodes", "/api/1.0/lookup/1/60/32", "/api/1.0/lookup/1/90/0", "/api/1.0/lookup/2",
        "/api/1.0/lookup/1/60/0/3/50/0", "/api/1.0/object/1/60/0/0/9/0/../x",
    ):  # fmt: skip
        assert await c._get(f"{c.basis}{pfad}") == (None, 404), pfad
    assert await c._ressource("xml/EbenenTexte_de.xml") is None
    assert (await c.fetch("/1"))[0]["nodeId"] == 15
    assert len(server.zeilen) == vorher


# --- Knotensuche ----------------------------------------------------------------------------------


async def test_ein_stummes_geraet_bleibt_ein_getauschtes_geht(bruecke):
    server, client = bruecke
    c = client()
    await c.probe()
    struktur = server.bus.daten["struktur"]
    # Knoten 16 schweigt, auf 17 sitzt ein neues Gerät.
    server.bus.daten["struktur"] = [k for k in struktur if k["nodeId"] != 16]
    next(k for k in struktur if k["nodeId"] == 17)["neuronId"] = "0a0b0c0d0e0f"
    neu = await c.neu_suchen()
    assert [k["nodeId"] for k in neu] == [15, 16, 17, 60, 90]
    assert neu[2]["neuronId"] == "0a0b0c0d0e0f"


async def test_die_gespeicherte_struktur_braucht_keine_suche(bruecke):
    server, client = bruecke
    struktur, _ = await client().probe()
    zweiter = client(struktur=json.loads(json.dumps(struktur)))
    assert (await zweiter._fetch_oid(LEISTUNG))[1] is not None
    assert server.zeilen.count("SCAN") == 1


async def test_ohne_antwort_bleibt_der_bekannte_name(bruecke):
    server, client = bruecke
    c = client()
    await c.probe()
    antwort = server.bus.antwort
    # `4/5` Funktionsname schweigt, alles andere antwortet.
    server.bus.antwort = lambda k, a: (
        None if a[3:4] == b"\x22" and a[5:7] == b"\x04\x05" else antwort(k, a)
    )
    neu = await c.neu_suchen()
    assert [f["name"] for k in neu[:3] for f in k["functions"]] == [
        "Kreis 15",
        "Kreis 16",
        "Kreis 17",
    ]


async def test_die_kennung_der_steuerung_bleibt_bei_einem_neuen_geraet(bruecke):
    _, client = bruecke
    struktur, _ = await client().probe()
    c = client(struktur=struktur, seriennummer="02a4c6e80010")
    c.neuron_by_node = {k["nodeId"]: k["neuronId"] for k in struktur}
    assert c.steuerung_kennung() == "steuerung-02a4c6e80010"


async def test_ohne_gueltige_seriennummer_kein_geraet(bruecke):
    from custom_components.heatnexus.exceptions import CannotConnect

    server, client = bruecke
    for knoten, nummer in zip(
        server.bus.daten["struktur"], ("000000000000", "KAT", "1", "", "0g0000000000"), strict=True
    ):
        knoten["neuronId"] = nummer
    with pytest.raises(CannotConnect) as fehler:
        await client().probe()
    assert fehler.value.translation_key == "lon_keine_geraete"


@pytest.mark.parametrize(
    "zeile",
    [
        "0 02A4C6E8003C 9000011403000001",
        "127 02A4C6E8003C 9000011403000001",
        "60 02A4C6E8003C 90",
        "60 02A4C6E8003C " + "9" * 32,
    ],
)
async def test_eine_unmoegliche_zeile_der_suche_zaehlt_nicht(bruecke, zeile):
    server, client = bruecke
    server.bus.knoten = lambda: [zeile, "15 02A4C6E8000F 9000011403000001"]
    assert [k.nummer for k in await client().bridge.suchen()] == [15]


async def test_die_suche_endet_bei_zu_vielen_geraeten(bruecke):
    from custom_components.heatnexus.exceptions import CannotConnect

    server, client = bruecke
    server.bus.knoten = lambda: [f"15 {n:012X} 9000011403000001" for n in range(1, 66)]
    with pytest.raises(CannotConnect) as fehler:
        await client().bridge.suchen()
    assert fehler.value.translation_key == "lon_keine_bridge"


async def test_ein_stummes_geraet_haelt_die_anderen_nicht_auf(bruecke):
    """Nach drei Zeitüberschreitungen in Folge ruht es, danach prüft je eine Anfrage."""
    from custom_components.heatnexus.client import lon_leitung

    server, client = bruecke
    c = client()
    await c.probe()
    server.stoerung = lambda knoten, _: "TIMEOUT" if knoten == 17 else None

    async def fragen(anzahl: int) -> int:
        vorher = sum(z.split()[2:3] == ["17"] for z in server.zeilen)
        anfragen = (c._bus_fragen(17, b"\x0b\x02\x04") for _ in range(anzahl))
        ergebnis = await asyncio.gather(*anfragen, return_exceptions=True)
        assert all(isinstance(e, lon_leitung.KeineAntwort) for e in ergebnis)
        return sum(z.split()[2:3] == ["17"] for z in server.zeilen) - vorher

    assert await fragen(10) == lon_leitung.STUMM_AB
    assert (await c._fetch_oid(LEISTUNG))[1] is not None
    c.bridge._stumm[17] = (lon_leitung.STUMM_AB, 0.0)
    assert await fragen(5) == 1
    c.bridge._stumm[17] = (lon_leitung.STUMM_AB, 0.0)
    server.stoerung = lambda knoten, _: "NACK" if knoten == 17 else None
    assert await fragen(5) == 5


async def test_unbekannte_nummern_nehmen_keine_anderen_mit(bruecke):
    """Eine Ebene über zehn Plätzen, von denen höchstens zehn antworten."""
    from custom_components.heatnexus.client import lon_apdu

    server, client = bruecke
    ohne = {21, 22, 23, 28, 33, 38, 39, 43, 44, 48, 49, 53, 55, 56}
    ebenen = lon_apdu.dap_ebenen("1403")
    # Diese Ebene nennt die Steuerung nicht, der Testanlage fehlen ihre Werte.
    del ebenen[160]
    erwartet = {
        gnmn
        for punkte in ebenen.values()
        for gnmn in punkte
        if ohne.isdisjoint(lon_apdu.dap_punkt("1403", gnmn).quellen)
    }
    assert 0 < len(erwartet.intersection(ebenen[158])) <= 10 < len(ebenen[158])
    for nummer in ohne:
        server.bus.kessel[60].pop(nummer, None)
    c = client()
    saetze = []
    await c.probe()
    for ebene in ebenen:
        saetze += await c._read_menu("/1/60/0", str(ebene), len(ebenen[ebene]), None)
    assert {"/".join(s["OID"].split("/")[4:6]) for s in saetze} == erwartet


async def test_unbekannte_werte_loesen_kein_nachlesen_aus(bruecke):
    """Kennt ein Kessel eine ganze Ebene nicht, liest HeatNexus nicht jede Adresse einzeln nach."""
    from custom_components.heatnexus.client import lon_apdu

    server, client = bruecke
    for gnmn in lon_apdu.dap_ebenen("1403")[160]:
        for nummer in lon_apdu.dap_punkt("1403", gnmn).quellen:
            server.bus.kessel[60].pop(nummer, None)
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    await c.async_init()
    assert "/1/60/0" not in c._menue_luecken


async def test_ein_platz_ohne_antwort_ist_eine_luecke(bruecke):
    """Schweigt er dauerhaft, gilt er nach drei Läufen als nicht vorhanden."""
    server, client = bruecke
    oid = "/1/60/0/14/74/0"
    c = client(**UMFAENGE["betreiber"])
    server.stoerung = lambda _, apdu: "TIMEOUT" if apdu == b"\x0b\x02\x35" else None
    await c.async_init_basic()
    laeufe = []
    for _ in range(3):
        await c.async_init(erzwingen=True)
        laeufe.append((c.erkennung_unvollstaendig, oid in c.oids))
    assert laeufe == [(True, False), (True, False), (False, False)]
    server.stoerung = None
    await c.async_init(erzwingen=True)
    assert (c.erkennung_unvollstaendig, oid in c.oids) == (False, True)


@pytest.mark.parametrize("klasse", ["1203", "1403", "1404", "1407", "1409", "140a", "140b", "140c"])
async def test_jede_kesselklasse_wird_eingelesen(bruecke, klasse):
    from custom_components.heatnexus.client import lon_apdu
    from custom_components.heatnexus.geraete import LON_KESSEL

    server, client = bruecke
    server.bus.daten["struktur"] = [
        {"nodeId": 60, "neuronId": "02a4c6e8003c", "programId": f"000000{klasse}000000"}
    ]
    server.bus.antwort = lambda k, a: b"\x0b\x01" + a[2:] + b"\x01\x02" * 6
    c = client(**UMFAENGE["alles"])
    geraete, daten = await _einlesen(c)
    punkte = {g for ebene in lon_apdu.dap_ebenen(klasse).values() for g in ebene}
    gelesen = {"/".join(o.split("/")[4:6]) for o in daten["oids"] if o.startswith("/1/60/0/")}
    assert LON_KESSEL[klasse] in {d.get("device_name") for d in geraete.values()}
    # Datum und Uhrzeit des Kessels liest der Abruf getrennt von den Werten.
    assert punkte - gelesen <= {"2/70", "2/72"}


@pytest.mark.parametrize(
    ("klasse", "gnmn"),
    [("1403", "23/89"), ("1403", "0/45"), ("1407", "23/97"), ("1409", "0/9"), ("1203", "9/32")],
)
async def test_was_nur_der_bus_nennt_kommt_dazu(bruecke, klasse, gnmn):
    """Diese Werte führt der Kessel am Bus, obwohl die Steuerung sie in keiner Ebene nennt."""
    from custom_components.heatnexus.client import lon_apdu

    server, client = bruecke
    knoten = next(k for k in server.bus.daten["struktur"] if k["nodeId"] == 60)
    knoten["programId"] = f"000000{klasse}000000"
    (nummer,) = lon_apdu.dap_punkt(klasse, gnmn).quellen
    server.bus.kessel[60][nummer] = bytes((1, 44, 0, 100, 2, 88))
    geraete, daten = await _einlesen(client(**UMFAENGE["alles"]))
    oid = f"/1/60/0/{gnmn}/0"
    assert oid in {d.get("oid") for d in geraete.values()}
    assert daten["oids"][oid] not in (None, "-", "-.-")


@pytest.mark.parametrize(("code", "meldung"), [(0, "OK"), (215, "E215")])
@pytest.mark.parametrize(
    ("anlage", "knoten", "klasse"),
    [
        ("biowin-1403", 60, "1403"),
        ("biowin-1403", 60, "1404"),
        ("biowin-1403", 60, "140a"),
        ("logwin-puffer", 65, "1409"),
        ("purowin-uml-puffer", 60, "1414"),
    ],
)
async def test_die_stoerung_kommt_aus_dem_alarmcode(anlage, knoten, klasse, code, meldung):
    """Meldungen und Störspeicher gibt es am Bus nicht; `2/0` Alarmcode nennt die Störung trotzdem."""
    from custom_components.heatnexus.client.lonbridge import LonBridgeClient

    bus = Bus(pruefanlage(anlage))
    eintrag = next(k for k in bus.daten["struktur"] if k["nodeId"] == knoten)
    eintrag["programId"] = f"000000{klasse}000000"
    if knoten in bus.kessel:
        bus.kessel[knoten][5] = code.to_bytes(2, "big")
    else:
        bus.saetze[f"/1/{knoten}/0/2/0/0"]["value"] = str(code)
    server = Nachbildung(bus, PASSWORT)
    client = LonBridgeClient("127.0.0.1", PASSWORT, port=await server.starten(), levels=["info"])
    client.bridge._abstand_s = 0
    try:
        geraete, daten = await _einlesen(client)
    finally:
        await client.close()
        await server.beenden()
    assert daten["status"] == {str(knoten): meldung}
    assert "stoerung" in {d["type"] for d in geraete.values()}


# --- Ältere Fassungen und Einlesezeit --------------------------------------------------------------


def _ohne_laufnummer(anfragen) -> list[tuple[int, bytes]]:
    """Die Anfragen ohne die Zählnummer, die jede Modulanfrage trägt."""
    return [(k, a[:1] + a[2:] if a[0] == 0x0E else a) for k, a in anfragen]


@pytest.mark.parametrize(
    ("klasse", "fehlt"),
    [
        pytest.param(k, fehlt, id=fassung)
        for k, je_fassung in FASSUNGEN.items()
        for fassung, fehlt in je_fassung.items()
    ],
)
async def test_jede_fassung_wird_ohne_luecke_gelesen(bruecke, klasse, fehlt):
    """Was eine Fassung nicht kennt, fehlt ohne Nachlesen; alle übrigen Werte stimmen."""
    from custom_components.heatnexus.client import lon_apdu

    server, client = bruecke
    server.bus = Bus(kesselanlage(klasse))
    for nummer in fehlt:
        del server.bus.kessel[60][nummer]
    c = client(**UMFAENGE["alles"])
    _, daten = await _einlesen(c)
    # Datum und Uhrzeit liest der Abruf getrennt, die beiden Hextexte wiederholen Zustand und Phase.
    # Zustand und Phase des Ölkessels prüft `test_lon_apdu.py`.
    anderswo = {"2/70", "2/72", "20/109", "20/110"}
    anderswo |= {"2/1", "2/59"} if klasse == "1203" else set()
    soll = {
        oid: None if satz["value"] in ("-", "-.-", "6553.5") else satz["value"]
        for oid, satz in server.bus.saetze.items()
        if oid.startswith("/1/60/0/")
        and _gnmn(oid) not in anderswo
        and not set(lon_apdu.dap_punkt(klasse, _gnmn(oid)).quellen) & set(fehlt)
    }
    anders = {o: (w, daten["oids"].get(o)) for o, w in soll.items() if daten["oids"].get(o) != w}
    kessel = [a for k, a in server.bus.anfragen if k == 60]
    assert anders == {}
    assert not c.erkennung_unvollstaendig
    assert max((kessel.count(bytes((0x0B, 0x02, n))) for n in fehlt), default=0) <= 1


@pytest.mark.parametrize("nummer", [1, 8])
async def test_eine_verlorene_antwort_ist_keine_luecke(bruecke, nummer):
    """Ein Modulplatz schweigt einmal; sonst läse HeatNexus nach einer Minute alles noch einmal."""
    server, client = bruecke
    c = client()
    await c.async_init_basic()
    gefragt = []

    def stoerung(knoten, apdu):
        if knoten == 15 and apdu[0] == 0x0E and apdu[3] == 0x21 and not apdu[8] & 0x40:
            gefragt.append(apdu)
            return "TIMEOUT" if len(gefragt) == nummer else None
        return None

    server.stoerung = stoerung
    await c.async_init()
    assert len(gefragt) > nummer
    assert not c.erkennung_unvollstaendig


async def test_eine_stromlose_bridge_zaehlt_als_stoerung_der_verbindung(bruecke):
    from custom_components.heatnexus.client.antwortzeit import IM_ABRUF
    from custom_components.heatnexus.exceptions import CannotConnect

    server, client = bruecke
    c = client()
    await c.async_init_basic()
    await c.bridge.schliessen()
    c.bridge._geschlossen = False
    await server.beenden()
    fehler, marke = c.request_errors, IM_ABRUF.set(True)
    with pytest.raises(CannotConnect):
        await c.fetch_all()
    IM_ABRUF.reset(marke)
    assert c.request_errors == fehler + 1
    assert c.messreihe.eintraege()[-1][1] is None


async def test_das_einlesen_zaehlt_die_geraete_mit(bruecke, monkeypatch):
    server, client = bruecke
    c = client()
    gesehen, lesen = [], c._ebene

    async def mitlesen(*args):
        gesehen.append(c.einlesen_geraet)
        return await lesen(*args)

    monkeypatch.setattr(c, "_ebene", mitlesen)
    await c.async_init_basic()
    await c.async_init()
    zahlen = [stand for stand in gesehen if stand]
    assert zahlen == sorted(zahlen) and len(set(zahlen)) > 1
    assert {gesamt for _, gesamt in zahlen} == {len(server.bus.knoten())}
    assert c.einlesen_geraet is None


async def test_das_einlesen_fragt_nichts_doppelt(bruecke):
    server, client = bruecke
    c = client(**UMFAENGE["alles"])
    await c.async_init_basic()
    server.bus.anfragen.clear()
    await c.async_init()
    anfragen = _ohne_laufnummer(server.bus.anfragen)
    assert len(anfragen) == len(set(anfragen))


async def test_der_erste_abruf_uebernimmt_das_eingelesene(bruecke):
    """Er liest nur, was das Einlesen nicht schon geholt hat; der nächste fragt wieder am Bus."""
    server, client = bruecke
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    await c.async_init()
    eingelesen = set(_ohne_laufnummer(server.bus.anfragen))
    server.bus.anfragen.clear()
    erster = await c.fetch_all()
    gelesen = set(_ohne_laufnummer(server.bus.anfragen))
    assert gelesen & eingelesen == set()
    oid = "/1/60/0/0/7/0"
    server.bus.kessel[60][4] = bytes.fromhex("1194")
    zweiter = await c.fetch_all()
    assert erster["oids"][oid] != "45.00"
    assert zweiter["oids"][oid] == "45.00"


async def test_zeitprogramme_halten_die_ersten_werte_nicht_auf(bruecke):
    """Jedes kostet am Bus Dutzende Anfragen; sie folgen im Abruf danach."""
    server, client = bruecke
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    await c.async_init()
    server.bus.anfragen.clear()
    erster = await c.fetch_all()
    davor = len(server.bus.anfragen)
    zweiter = await c.fetch_all()
    assert davor < 20
    assert erster["oids"]["/1/60/0/0/7/0"]
    assert not erster["objects"] and zweiter["objects"]
    # Ein Abgleich kennt die Programme schon; er darf keinen Takt auslassen.
    await c.async_init(erzwingen=True)
    assert not c.programme_folgen


async def test_ein_neustart_der_bridge_laesst_kein_zeitprogramm_liegen(bruecke):
    """Fällt er in das erste Lesen, kommen die Programme gleich danach und nicht im trägen Takt."""
    from custom_components.heatnexus.exceptions import CannotConnect

    server, client = bruecke
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    await c.async_init()
    await c.fetch_all()
    server.stoerung = lambda knoten, apdu: "WAIT"
    with pytest.raises(CannotConnect):
        await c.fetch_all()
    server.stoerung = None
    daten = await c.fetch_all()
    assert c.time_programs and {p["oid"] for p in c.time_programs} <= daten["objects"].keys()


@pytest.mark.parametrize(
    ("grund", "stand"), [("TXOFF", "off"), ("SILENT", "silent"), ("RATE", "rate")]
)
async def test_die_bridge_nennt_warum_der_sender_schweigt(bruecke, grund, stand):
    server, client = bruecke
    server.sender_an, server.sperrgrund = False, grund
    assert (await client().bridge.zustand())["sender"] == stand


async def test_der_abruf_nach_den_grunddaten_fragt_nichts_doppelt(bruecke):
    """Solange er läuft, steht die Einrichtung still."""
    server, client = bruecke
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    gelesen = set(_ohne_laufnummer(server.bus.anfragen))
    server.bus.anfragen.clear()
    await c.fetch_all()
    assert gelesen and not gelesen & set(_ohne_laufnummer(server.bus.anfragen))


async def test_alte_antworten_gelten_nicht(bruecke, monkeypatch):
    from custom_components.heatnexus.client import lon_speicher

    server, client = bruecke
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    await c.async_init()
    monkeypatch.setattr(lon_speicher, "HALTBAR_S", 0)
    server.bus.kessel[60][4] = bytes.fromhex("1194")
    assert (await c.fetch_all())["oids"]["/1/60/0/0/7/0"] == "45.00"


@pytest.mark.parametrize(
    ("knoten", "anfrage"), [(15, b"\x0e\x06\x21\x04\x02\xc8\x00\x40"), (60, b"\x0b\x02\x0c")]
)
async def test_die_uhr_liest_jeder_abruf_neu(bruecke, knoten, anfrage):
    """Eine gemerkte Uhrzeit wäre beim ersten Abruf schon falsch."""
    server, client = bruecke
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    await c.async_init()
    c.register_poll_oid(f"/1/{knoten}/0/2/72/0")
    server.bus.anfragen.clear()
    await c.fetch_all()
    assert _ohne_laufnummer(server.bus.anfragen).count((knoten, anfrage)) == 1


async def test_ein_stummer_wert_beim_ersten_abruf_ist_kein_ausfall(bruecke):
    """Die übrigen Werte stammen aus dem Einlesen; die Anlage gilt weiter als erreichbar."""
    server, client = bruecke
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    await c.async_init()
    server.stoerung = lambda *_: "TIMEOUT"
    assert (await c.fetch_all())["oids"]["/1/60/0/0/7/0"]


def test_jeder_grund_der_firmware_hat_einen_text():
    """Ohne Eintrag bliebe ein Grund, den nur der Nutzer beheben kann, eine stumme Anlage."""
    from custom_components.heatnexus.client.lon_fehler import _ABSAGEN

    quelle = Path(__file__).parent.parent / "firmware/lon-bridge/components/kern/lon_protokoll.c"
    text = quelle.read_text("utf-8")
    gruende = set(re.findall(r'(?:return|absagen\([^;]*) "([A-Z]+)"', text))
    assert gruende >= {"TXOFF", "WAIT", "SILENT", "TAKEN", "FAULT", "DENIED"}
    assert gruende - _ABSAGEN.keys() <= {"AUTH", "BUSY", "NACK", "TIMEOUT"}


@pytest.mark.parametrize(
    "datei", ["strings", "translations/de", "translations/en", "translations/nl"]
)
def test_jede_meldung_der_bridge_steht_in_beiden_dialogen(datei):
    """Ohne Text zeigte der Dialog den nackten Schlüssel."""
    from custom_components.heatnexus.client.lon_fehler import MELDUNGEN

    ort = Path(__file__).parent.parent / f"custom_components/heatnexus/{datei}.json"
    texte = json.loads(ort.read_text("utf-8"))
    for dialog in ("config", "options"):
        assert not MELDUNGEN - texte[dialog]["error"].keys(), dialog


KESSELTEMPERATUR = "/1/60/0/0/7/0"


async def test_werte_jetzt_abfragen_liest_am_bus_und_bleibt_stehen(bruecke):
    """Nach dem Einlesen und währenddessen; der nächste Abruf fällt nicht auf den alten Stand zurück."""
    server, client = bruecke
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    await c.async_init()
    server.bus.kessel[60][4] = bytes.fromhex("1194")
    assert (await c.fetch_oids([KESSELTEMPERATUR]))[KESSELTEMPERATUR] == "45.00"
    assert (await c.fetch_all())["oids"][KESSELTEMPERATUR] == "45.00"

    gelesen, weiter = asyncio.Event(), asyncio.Event()
    urspruenglich = c._apply_metadata

    async def angehalten():
        gelesen.set()
        await weiter.wait()
        return await urspruenglich()

    c._apply_metadata = angehalten
    einlesen = asyncio.create_task(c.async_init(erzwingen=True))
    await gelesen.wait()
    server.bus.kessel[60][4] = bytes.fromhex("1388")
    jetzt = await c.fetch_oids([KESSELTEMPERATUR])
    weiter.set()
    await einlesen
    assert jetzt[KESSELTEMPERATUR] == "50.00"
    assert (await c.fetch_all())["oids"][KESSELTEMPERATUR] == "50.00"


@pytest.mark.parametrize(
    ("knoten", "stelle", "falsch"),
    [
        pytest.param(60, b"\x0b\x02\x04", lambda a: a[:2] + b"\x05" + a[3:], id="nummer"),
        pytest.param(
            15, b"\x21\x04\x03\xbd", lambda a: a[:1] + bytes([a[1] ^ 1]) + a[2:], id="laufnummer"
        ),
        pytest.param(15, b"\x21\x04\x03\xbd", lambda a: a[:5] + b"\x01\x83" + a[7:], id="adresse"),
    ],
)
async def test_eine_falsche_antwort_wird_nicht_gemerkt(bruecke, knoten, stelle, falsch):
    """Das Nachlesen geht wieder an den Bus, statt die verworfene Antwort zu wiederholen."""
    server, client = bruecke
    c = client(**UMFAENGE["betreiber"])
    await c.async_init_basic()
    echt, gefragt = server.bus.antwort, []

    def antwort(nummer, apdu):
        roh = echt(nummer, apdu)
        if nummer != knoten or stelle not in apdu:
            return roh
        gefragt.append(apdu)
        return falsch(roh) if len(gefragt) == 1 else roh

    server.bus.antwort = antwort
    await c.async_init()
    assert len(gefragt) == 2
    assert not c.erkennung_unvollstaendig


# Je Modul Messwerte aus einer seiner Infoebenen, danach Werte, die es führt, aber in keiner Ebene nennt.
MODULE = [
    ("1c03", 15, {"22/75": "109", "22/76": "109"}, ()),
    (
        "1d02",
        15,
        {"0/8": "114", "1/8": "114", "43/101": "114", "1/102": "109", "22/75": "109"},
        (),
    ),
    ("1d02", 16, {"43/101": "114"}, ()),
    (
        "1c04",
        4,
        {"1/7": "109", "22/65": "104", "1/22": "112", "1/100": "112"},
        ("2/9", "23/83"),
    ),
]


@pytest.mark.parametrize(("klasse", "fct_type", "ebenen", "einzeln"), MODULE)
async def test_messwerte_eines_moduls_erscheinen_ohne_werksebene(klasse, fct_type, ebenen, einzeln):
    """Was ein Modul als Messwert führt, zeigt HeatNexus schon in der Infoebene."""
    from custom_components.heatnexus.client.lonbridge import LonBridgeClient

    server = Nachbildung(Bus(modulanlage(klasse, fct_type, ebenen, einzeln)), PASSWORT)
    client = LonBridgeClient("127.0.0.1", PASSWORT, port=await server.starten(), levels=["info"])
    client.bridge._abstand_s = 0
    try:
        geraete, daten = await _einlesen(client)
    finally:
        await client.close()
        await server.beenden()
    fehlt = {g for g in (*ebenen, *einzeln) if daten["oids"].get(f"/1/16/0/{g}/0") != "42"}
    assert fehlt == set()
    assert all(d["level"] == "info" for d in geraete.values() if d.get("oid") in daten["oids"])


async def test_zeitprogramme_ausserhalb_der_ebenen():
    """`5/62` Warmwasser Legionellen Zeitprogramm nennt am Netzwerk nur eine Datei der Steuerung."""
    from custom_components.heatnexus.client.lonbridge import LonBridgeClient

    daten = pruefanlage("uml-puffer")
    vorlage = next(
        o["data"] for o in daten["objekte"].values() if (o["data"] or {}).get("subtypeId") == 14
    )
    oid = "/1/15/0/5/62/0"
    daten["objekte"][oid] = {"status": 200, "data": {**vorlage, "OID": oid, "name": "05-062"}}
    server = Nachbildung(Bus(daten), PASSWORT)
    client = LonBridgeClient("127.0.0.1", PASSWORT, port=await server.starten())
    client.bridge._abstand_s = 0
    try:
        _, gelesen = await _einlesen(client)
    finally:
        await client.close()
        await server.beenden()
    assert gelesen["objects"][oid]


# --- Dieselbe Anlage über REST und über den Bus ---------------------------------------------------


def _gnmn(oid: str) -> str:
    return "/".join(oid.split("/")[4:6])


def _vom_adressraum(oid: str | None) -> bool:
    return str(oid).split("/")[3:4] == ["32"]


def _mit_alarmcode(beschreibungen: dict, knoten: str) -> bool:
    adressen = [str(d.get("oid")) for d in beschreibungen.values()]
    return any(o.startswith(f"/1/{knoten}/") and o.endswith("/2/0/0") for o in adressen)


async def _einlesen(client) -> tuple[dict, dict]:
    await client.async_init_basic()
    await client.async_init()
    daten = await client.fetch_all()
    if getattr(client, "programme_folgen", None) is False and client.time_programs:
        # Über die Bridge kommen Texte und Zeitprogramme erst im zweiten Abruf.
        daten = await client.fetch_all()
    return {d["id"]: d for d in client.devices}, daten


@pytest.mark.parametrize("umfang", UMFAENGE)
@pytest.mark.parametrize("anlage", ANLAGEN)
@pytest.mark.parametrize(
    "bridge",
    [Nachbildung, *(functools.partial(KernBridge, quelle=q) for q in (KERN, *VEROEFFENTLICHT))],
    ids=["nachbildung", "firmware", *(f"firmware-{q.name}" for q in VEROEFFENTLICHT)],
)
async def test_dieselben_entitaeten_und_werte_wie_ueber_rest(anlage, umfang, bridge):
    """Kennung, Beschreibung, Einheit und Wert gleich, bis auf die erlaubten Abweichungen."""
    from custom_components.heatnexus.client import WindhagerHttpClient
    from custom_components.heatnexus.client.lonbridge import LonBridgeClient

    pruefdaten = pruefanlage(anlage)
    rest = WindhagerHttpClient(HOST, "x", **UMFAENGE[umfang])
    spiel = Nachspiel(anlage, pruefdaten)
    spiel.einsetzen(rest)
    soll, soll_daten = await _einlesen(rest)

    server = bridge(Bus(pruefdaten), PASSWORT)
    port = await server.starten()
    lon = LonBridgeClient("127.0.0.1", PASSWORT, port=port, **UMFAENGE[umfang])
    lon.bridge._abstand_s = 0
    try:
        ist, ist_daten = await _einlesen(lon)
    finally:
        await lon.close()
        await server.beenden()

    # Ohne `2/0` Alarmcode meldet ein Gerät am Bus keine Störung.
    # Der LON-Adressraum fehlt über die Bridge, ebenso die `39/112` MAC-Adresse eines Kessels mit Netzwerk.
    soll = {
        k: d
        for k, d in soll.items()
        if "-nv-" not in k
        and not _vom_adressraum(d.get("oid"))
        and not str(d.get("oid")).endswith("/39/112/0")
        and not ("-fe01" in k and not _mit_alarmcode(soll, d["node_id"]))
    }
    assert (ist.keys() - soll.keys(), soll.keys() - ist.keys()) == (set(), set())
    anders = [
        f"{k}.{feld}: {d.get(feld)!r} -> {ist[k].get(feld)!r}"
        for k, d in soll.items()
        for feld in sorted((d.keys() | ist[k].keys()) - OHNE_VERGLEICH)
        if d.get(feld) != ist[k].get(feld)
    ]
    for quelle in ("oids", "objects"):
        werte, neu = soll_daten[quelle], ist_daten[quelle]
        anders += [
            f"{quelle} {o}: {werte.get(o)!r} -> {neu.get(o)!r}"
            for o in sorted(werte.keys() | neu.keys())
            if not _vom_adressraum(o) and not o.endswith("/39/112/0") and werte.get(o) != neu.get(o)
        ]
    assert not anders, "\n".join(anders)
