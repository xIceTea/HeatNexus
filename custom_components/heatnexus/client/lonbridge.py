"""Zugriff auf eine Anlage über die LON-Bridge, nur lesend.

`Bridge` hält die Verbindung und stellt eine Anfrage zur Zeit. `LonBridgeClient` beantwortet
damit die Pfade der REST-Schnittstelle; alles darüber bleibt gleich.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from contextlib import asynccontextmanager, suppress
from contextvars import ContextVar
from copy import deepcopy
from functools import partial
import hashlib
import hmac
import json
import logging
import re
import socket
import time
from typing import Any, NamedTuple, NoReturn
from urllib.parse import parse_qs, urlsplit

from homeassistant.exceptions import HomeAssistantError

from ..const import LON_PORT, MENU_PAGE_SIZE, STANDARD_PORT, VERBINDUNG_TIMEOUT
from ..exceptions import (
    CannotConnect,
    InvalidAuth,
    NameUnbekannt,
    WindhagerWriteError,
    mit_text,
)
from ..geraete import geraeteklasse
from . import lon_apdu
from .kern import WindhagerHttpClient
from .transport import host_trennen, wirksamer_port

_LOGGER = logging.getLogger(__name__)

FASSUNG = "1"
ABSTAND_S = 0.25
# Die Bridge wartet je Versuch eine Sekunde und versucht es zweimal; schweigt sie länger, ist sie weg.
ANTWORT_S = 5
SUCHE_S = 30
LEBENSZEICHEN_S = 30
# Nach einem Fehlschlag gilt er so lange für alle wartenden Anfragen.
NEUVERSUCH_S = 10
# Die Bridge grüßt sofort; eine Steuerung schweigt, bis sie gefragt wird.
GRUSS_S = 3
# Nach so vielen Zeitüberschreitungen in Folge ruht ein Gerät; danach entscheidet je eine Anfrage.
STUMM_AB = 3
STUMM_PAUSE_S = 45
# So viele Einlesungen in Folge gilt ein Platz ohne Antwort als Lücke, danach als nicht vorhanden.
LUECKE_LAEUFE = 3
# So lange übernimmt der nächste Abruf eine Antwort aus dem Einlesen.
HALTBAR_S = 180
# Mehr Geräte merkt sich die Bridge nicht; 127 ist ihre eigene Nummer.
GERAETE_MAX = 64
EIGENE_NUMMER = 127

# Knotennummer, Seriennummer und Programmkennung aus einer Zeile der Knotensuche.
_GERAET = re.compile(r"([0-9]{1,3}) ([0-9a-f]{12}) ([0-9a-f]{16})")
_FIRMWARE = re.compile(r"[0-9A-Za-z.+-]{1,32}")
_ZAEHLER = re.compile(r"\b([a-z]{1,16})=([a-z]{1,16}|[0-9]{1,10})\b")
_FUNKTIONSLISTE = "4/1"
_FUNKTIONSNAME = "4/5"
# Zeitprogramme, die in keiner Ebene stehen; am Netzwerk nennt sie die Steuerung in einer Datei.
_ZEITPROGRAMME = frozenset(("3/61", "3/62", "3/63", "4/80", "5/61", "5/62", "5/64"))
# Funktionstypen, die auch die Steuerung nennt; die übrigen Kessel erkennt HeatNexus an den Datenpunkten.
_FCT_JE_KLASSE = {"1409": 10}
# Wer gerade liest. Ein Knopfdruck daneben gehört zu keinem Durchgang und bekommt nur frische Werte.
EINLESEN, ABRUF = "einlesen", "abruf"
_DURCHGANG: ContextVar[str | None] = ContextVar("heatnexus_lon_durchgang", default=None)
# Datum und Uhrzeit liest jeder Abruf neu.
_UHR = frozenset(("2/70", "2/72"))


# Absagen, die nicht am gefragten Gerät liegen: Der Nutzer muss etwas tun oder warten.
_ABSAGEN = {
    "TXOFF": "lon_sender_aus",
    "WAIT": "lon_sender_wartet",
    "SILENT": "lon_bus_still",
    "RATE": "lon_bus_andere_rate",
    "TAKEN": "lon_nummer_belegt",
    "FAULT": "lon_sender_stoerung",
    "DENIED": "lon_abgelehnt",
}


class KeineAntwort(TimeoutError):
    """Der Knoten am Bus antwortet nicht; der letzte Wert bleibt stehen."""


class GeraetRuht(KeineAntwort):
    """Ein stummes Gerät wird gerade nicht gefragt; jede Anfrage kostete die anderen Zeit."""


class Abgewiesen(Exception):
    """Die Bridge weist das Passwort ab."""


class Knoten(NamedTuple):
    """Ein Gerät am Bus aus der Knotensuche."""

    nummer: int
    neuron_id: str
    programm_id: str


class Bridge:
    """Die Verbindung zur LON-Bridge: Anmeldung, eine Anfrage zur Zeit, Abstand und Frist."""

    def __init__(self, host: str, port: int, passwort: str, abstand_s: float = ABSTAND_S) -> None:
        self.host, self.port = host_trennen(host)[0], port
        self._passwort = passwort
        self._abstand_s = abstand_s
        self._sperre = asyncio.Lock()
        self._leser: asyncio.StreamReader | None = None
        self._schreiber: asyncio.StreamWriter | None = None
        self._lebenszeichen: asyncio.Task | None = None
        self._geschlossen = False
        # Firmware der Bridge aus ihrer Begrüßung.
        self.fassung: str | None = None
        self._nummer = 0
        self._zuletzt = 0.0
        self._fehler: tuple[float, Exception] | None = None
        # Je Gerät die Zeitüberschreitungen in Folge und das Ende der Pause.
        self._stumm: dict[int, tuple[int, float]] = {}

    def _ruhe_pruefen(self, knoten: int) -> None:
        anzahl, bis = self._stumm.get(knoten, (0, 0.0))
        if anzahl >= STUMM_AB and time.monotonic() < bis:
            raise GeraetRuht("node is silent")

    def _antwort_merken(self, knoten: int, art: str, wert: str) -> None:
        if art == "E" and wert == "TIMEOUT":
            anzahl = self._stumm.get(knoten, (0, 0.0))[0] + 1
            self._stumm[knoten] = (anzahl, time.monotonic() + STUMM_PAUSE_S)
        elif art == "A" or wert == "NACK":
            self._stumm.pop(knoten, None)

    def stumm_zaehler(self, knoten: int) -> int:
        """Zeitüberschreitungen in Folge; die nächste Antwort setzt sie zurück."""
        return self._stumm.get(knoten, (0, 0.0))[0]

    async def frage(self, knoten: int, apdu: bytes) -> tuple[bytes, float]:
        """Eine Leseanfrage stellen; zurück kommen die Antwort und ihre Dauer ab dem Senden."""
        if not lon_apdu.nur_lesend(apdu):
            raise mit_text(WindhagerWriteError, "lon_nur_lesen")
        async with self._sperre:
            # Erst hier: Gleichzeitig gestellte Anfragen warten schon, wenn das Gerät verstummt.
            self._ruhe_pruefen(knoten)
            await self._verbinden()
            await asyncio.sleep(self._zuletzt + self._abstand_s - time.monotonic())
            self._nummer += 1
            begonnen = time.monotonic()
            try:
                art, wert = await self._austausch(knoten, apdu)
            finally:
                self._zuletzt = time.monotonic()
            dauer = self._zuletzt - begonnen
            self._antwort_merken(knoten, art, wert)
        if art == "A":
            with suppress(ValueError):
                return bytes.fromhex(wert), dauer
        self._absage(wert)

    async def _austausch(self, knoten: int, apdu: bytes) -> tuple[str, str]:
        """Senden und die Zeile mit derselben Nummer abwarten; ältere Antworten fallen weg."""
        nummer = str(self._nummer)
        async with self._gespraech(ANTWORT_S):
            await self._senden(f"Q {nummer} {knoten} {apdu.hex().upper()}")
            while True:
                art, _, rest = (await self._zeile()).partition(" ")
                kennung, _, wert = rest.partition(" ")
                if art in ("A", "E") and kennung == nummer:
                    return art, wert

    def _absage(self, grund: str) -> NoReturn:
        """Aus der Absage der Bridge der passende Fehler; keiner davon ist ein Anmeldefehler."""
        if text := _ABSAGEN.get(grund):
            raise mit_text(CannotConnect, text, anlage=self.host)
        raise KeineAntwort(grund or "invalid answer")

    async def zustand(self) -> dict[str, int | str]:
        """Stand des Senders und Zähler der Bridge."""
        async with self._sperre:
            await self._verbinden()
            async with self._gespraech(ANTWORT_S):
                await self._senden("STAT")
                while not (zeile := await self._zeile()).startswith("S "):
                    pass
        return {k: int(w) if w.isdecimal() else w for k, w in _ZAEHLER.findall(zeile)}

    @asynccontextmanager
    async def anhalten(self):
        """Die Leitung freigeben: Die Bridge führt nur eine, und so lange warten die Anfragen hier."""
        async with self._sperre:
            self._trennen()
            yield

    async def suchen(self) -> list[Knoten]:
        """Alle Geräte am Bus; ohne gültige Seriennummer zählt ein Gerät nicht."""
        gefunden: dict[str, Knoten] = {}
        self._stumm.clear()
        async with self._sperre:
            await self._verbinden()
            async with self._gespraech(SUCHE_S):
                await self._senden("SCAN")
                while (zeile := await self._zeile()) != "OK":
                    art, *teile = zeile.split()
                    if art == "ERR":
                        self._absage(teile[0] if teile else "")
                    if art == "N" and (knoten := _knoten(teile)):
                        gefunden[knoten.neuron_id] = knoten
                    if len(gefunden) > GERAETE_MAX:
                        self._trennen()
                        raise mit_text(CannotConnect, "lon_keine_bridge", anlage=self.host)
        return sorted(gefunden.values())

    async def schliessen(self) -> None:
        """Lebenszeichen beenden und die Verbindung trennen; wartende Anfragen verbinden nicht neu."""
        self._geschlossen = True
        aufgabe, self._lebenszeichen = self._lebenszeichen, None
        if aufgabe:
            aufgabe.cancel()
            await asyncio.gather(aufgabe, return_exceptions=True)
        schreiber = self._schreiber
        self._trennen()
        if schreiber:
            with suppress(OSError):
                await schreiber.wait_closed()

    @asynccontextmanager
    async def _gespraech(self, frist: float):
        """Frist und Leitung einer Anfrage; schweigt die Bridge oder reißt die Leitung, wird getrennt."""
        try:
            async with asyncio.timeout(frist):
                yield
        except KeineAntwort:
            # Die Bridge hat geantwortet, die Leitung bleibt.
            raise
        except TimeoutError as fehler:
            self._trennen()
            raise mit_text(
                CannotConnect, "verbinden_zeitueberschreitung", anlage=self.host
            ) from fehler
        except asyncio.CancelledError:
            # Die Antwort käme später und passte nicht zur nächsten Anfrage.
            self._trennen()
            raise
        except (OSError, EOFError, ValueError, asyncio.LimitOverrunError) as fehler:
            self._trennen()
            raise self._verbindungsfehler(fehler) from fehler

    def _verbindungsfehler(self, fehler: Exception) -> CannotConnect:
        grund = str(fehler) or type(fehler).__name__
        return mit_text(CannotConnect, "verbinden_fehler", anlage=self.host, fehler=grund)

    def _offen_pruefen(self) -> None:
        if self._geschlossen:
            raise mit_text(CannotConnect, "verbindung_geschlossen", anlage=self.host)

    async def _verbinden(self) -> None:
        """Eine angemeldete Verbindung bereitstellen; ein frischer Fehlschlag gilt auch für die nächsten."""
        self._offen_pruefen()
        if self._leser and not self._leser.at_eof():
            return
        self._trennen()
        if self._fehler and time.monotonic() < self._fehler[0]:
            raise self._fehler[1].with_traceback(None)
        try:
            await self._oeffnen()
            # Währenddessen entladen: `schliessen` sah diese Verbindung noch nicht.
            self._offen_pruefen()
        except (HomeAssistantError, Abgewiesen) as fehler:
            self._trennen()
            self._fehler = (time.monotonic() + NEUVERSUCH_S, fehler)
            raise
        except BaseException:
            self._trennen()
            raise
        self._fehler = None
        if self._lebenszeichen is None:
            self._lebenszeichen = asyncio.create_task(self._lebenszeichen_senden())

    async def _oeffnen(self) -> None:
        try:
            async with self._gespraech(VERBINDUNG_TIMEOUT):
                self._leser, self._schreiber = await asyncio.open_connection(self.host, self.port)
                begruessung = (await self._zeile()).split()
        except CannotConnect as fehler:
            if isinstance(fehler.__cause__, socket.gaierror):
                raise NameUnbekannt from fehler
            raise
        zufall = begruessung[3] if len(begruessung) == 4 else ""
        if begruessung[:2] != ["HNLON", FASSUNG] or not re.fullmatch(r"[0-9a-fA-F]{32}", zufall):
            raise mit_text(CannotConnect, "lon_keine_bridge", anlage=self.host)
        self.fassung = begruessung[2] if _FIRMWARE.fullmatch(begruessung[2]) else None
        ausweis = hmac.new(self._passwort.encode(), bytes.fromhex(zufall), hashlib.sha256)
        async with self._gespraech(ANTWORT_S):
            await self._senden(f"AUTH {ausweis.hexdigest()}")
            antwort = await self._zeile()
        if antwort == "ERR AUTH":
            raise Abgewiesen
        if antwort != "OK":
            raise mit_text(CannotConnect, "lon_keine_bridge", anlage=self.host)

    def _trennen(self) -> None:
        if self._schreiber:
            self._schreiber.close()
        self._leser = self._schreiber = None

    async def _senden(self, zeile: str) -> None:
        if self._schreiber is None:
            raise ConnectionResetError("not connected")
        self._schreiber.write(f"{zeile}\n".encode("ascii"))
        await self._schreiber.drain()

    async def _zeile(self) -> str:
        """Die nächste Zeile; eine halbe Zeile am Ende heißt, dass die Leitung getrennt ist."""
        if self._leser is None:
            raise ConnectionResetError("not connected")
        roh = await self._leser.readuntil(b"\n")
        return roh.decode("ascii", "replace").strip()

    async def _lebenszeichen_senden(self) -> None:
        """Die Verbindung offen halten; ist sie weg, verbindet erst die nächste Anfrage neu."""
        while True:
            await asyncio.sleep(LEBENSZEICHEN_S)
            async with self._sperre:
                if self._leser is None or time.monotonic() - self._zuletzt < LEBENSZEICHEN_S:
                    continue
                with suppress(CannotConnect):
                    async with self._gespraech(ANTWORT_S):
                        await self._senden("PING")
                        while await self._zeile() != "OK":
                            pass


def bridge_port(port: int) -> int:
    """Der Port der Bridge; die Vorgabe 80 des Formulars steht für den üblichen."""
    return LON_PORT if port == STANDARD_PORT else port


async def bridge_antwortet(host: str, port: int) -> bool:
    """Ob sich unter dieser Adresse eine LON-Bridge meldet; gesendet wird nichts."""
    schreiber = None
    try:
        async with asyncio.timeout(GRUSS_S):
            leser, schreiber = await asyncio.open_connection(host_trennen(host)[0], port)
            return (await leser.readline()).startswith(b"HNLON ")
    except (OSError, ValueError):
        return False
    finally:
        if schreiber:
            schreiber.close()


async def geraete_am_bus(host: str, port: int, passwort: str) -> list[dict]:
    """An der Bridge anmelden und die Geräte am Bus samt Funktionen lesen."""
    client = LonBridgeClient(host=host, port=port, password=passwort)
    try:
        return await client.neu_suchen()
    except Abgewiesen as fehler:
        raise InvalidAuth from fehler
    except TimeoutError as fehler:
        raise CannotConnect from fehler
    finally:
        await client.close()


def _knoten(teile: list[str]) -> Knoten | None:
    """Eine Zeile der Knotensuche; ohne brauchbare Nummer oder Kennung `None`."""
    if not (treffer := _GERAET.fullmatch(" ".join(teile).lower())):
        return None
    nummer, neuron_id, programm_id = int(treffer[1]), treffer[2], treffer[3]
    if not 0 < nummer < EIGENE_NUMMER or not neuron_id.strip("0"):
        return None
    return Knoten(nummer, neuron_id, programm_id)


class _Antwort:
    """Das Wenige, was `fetch_object` von einer HTTP-Antwort braucht."""

    def __init__(self, daten: Any, status: int) -> None:
        self.status = status
        self._daten = daten

    async def read(self) -> bytes:
        return json.dumps(self._daten).encode()


class LonBridgeClient(WindhagerHttpClient):
    """Der Client einer Anlage hinter der LON-Bridge; er liest und schreibt nie."""

    nur_lesend = True

    def __init__(
        self, *args: Any, struktur: list[dict] | None = None, seriennummer: str = "", **kwargs: Any
    ) -> None:
        super().__init__(*args, **kwargs)
        self.bridge = Bridge(self.host, wirksamer_port(self.host, self.port), self.password)
        # Das Ergebnis der Knotensuche; `/1` kommt nur daraus.
        self.knoten: list[dict] = deepcopy(list(struktur or []))
        self._seriennummer = seriennummer
        self._lauf = 0
        self._ebenen_je_funktion: dict[str, dict[int, int]] = {}
        # Plätze ohne Antwort: im laufenden Einlesen und je Platz die Läufe in Folge.
        self._platz_stumm: set[str] = set()
        self._platz_fehlt: dict[tuple[str, int], set[int]] = {}
        self._stumme_laeufe: dict[str, int] = {}
        self._strukturart: dict[str, int] = {}
        # Nutzdaten je Knoten und Anfrage samt Zeitpunkt; der Abruf vergisst, was er davon genommen hat.
        self._antworten: dict[tuple[int, bytes], tuple[float, bytes | None]] = {}
        self._genommen: set[tuple[int, bytes]] = set()
        self._uebernommen = 0
        self._reihe = asyncio.Lock()
        # Beide Wege führen hier zur selben Antwort; ein zweiter Versuch wäre doppelte Last.
        self._datapoint_statt_lookup = False

    async def close(self) -> None:
        """Verbindung zur Bridge und Sitzung schließen."""
        await super().close()
        await self.bridge.schliessen()

    def steuerung_kennung(self) -> str | None:
        """Die Kennung vom Einrichten; ein später gefundenes Gerät mit kleinerer Nummer ändert sie nicht."""
        if self._seriennummer:
            return f"steuerung-{self._seriennummer}"
        return super().steuerung_kennung()

    async def _schreiben_roh(self, oid, value, dazu: float | None = None):
        """Ohne die Prüfungen davor ablehnen; sie läsen am Bus und nennten einen anderen Grund."""
        raise mit_text(WindhagerWriteError, "lon_nur_lesen")

    # --- Die zwei Stellen des Transports ------------------------------------------------------

    def _meldungssensoren_anlegen(self, node_id, device_id: str, primaer: tuple) -> None:
        """Nur wo es einen `2/0` Alarmcode gibt; am Bus meldet sonst nichts eine Störung."""
        adressen = (str(d.get("oid")) for d in self.devices)
        if any(a.startswith(f"{device_id}/") and a.endswith("/2/0/0") for a in adressen):
            super()._meldungssensoren_anlegen(node_id, device_id, primaer)

    async def _get(self, url: str, semaphore=None, frist: float | None = None):
        """Einen REST-Pfad vom Bus beantworten; ohne Gegenstück dort 404 ohne Anfrage."""
        if self._geschlossen:
            raise mit_text(CannotConnect, "verbindung_geschlossen", anlage=self.host)
        _, _, pfad, suche, _ = urlsplit(str(url))
        art, _, oid = pfad.removeprefix("/api/1.0/").partition("/")
        if art not in ("lookup", "datapoint", "object"):
            return None, 404
        teile = oid.split("/")
        if teile[0] != "1" or not all(t.isdecimal() for t in teile):
            return None, 404
        try:
            antwort = await self._beantworten(art, teile, parse_qs(suche))
        except lon_apdu.NichtVorhanden:
            return None, 404
        except lon_apdu.LonFehler as fehler:
            raise KeineAntwort(str(fehler)) from fehler
        except Abgewiesen:
            self.auth_errors += 1
            return None, 401
        return (None, 404) if antwort is None else (antwort, 200)

    @asynccontextmanager
    async def _anfrage(self, methode: str, url, *, zaehler: str | None = None, **kwargs):
        """Objekte lesen; jedes Schreiben endet hier."""
        if methode != "GET":
            raise mit_text(WindhagerWriteError, "lon_nur_lesen")
        pfad, _, suche = str(url).partition("?")
        oid = parse_qs(suche).get("OID", [""])[0]
        daten, status = await self._get(f"{pfad}{oid}")
        yield _Antwort(daten, status)

    async def _beantworten(self, art: str, teile: list[str], suche: dict) -> Any:
        zahlen = [int(t) for t in teile]
        if len(zahlen) == 1:
            return await self._struktur_holen()
        praefix = "/" + "/".join(teile[:3])
        if len(zahlen) < 3 or not self._funktion_vorhanden(*zahlen[1:3]):
            return None
        if art == "object":
            return await self._objekt(zahlen) if len(zahlen) == 6 else None
        if len(zahlen) == 6:
            satz = await self._datensatz(zahlen)
            return _ohne_inhalt(satz) if satz else None
        if len(zahlen) == 3:
            ebenen = self._ebenen_je_funktion[praefix] = await self._ebenen(*zahlen[1:3])
            return [{"id": ebene, "count": anzahl} for ebene, anzahl in ebenen.items()]
        if len(zahlen) == 4:
            return await self._ebene(praefix, zahlen, suche)
        return None

    async def _bus(
        self, knoten: int, anfrage: bytes, pruefen: Callable[[bytes], bytes], merken: bool = True
    ) -> bytes:
        """Die geprüften Nutzdaten einer Anfrage; innerhalb eines Durchgangs genügt je Anfrage eine.

        Außerhalb, etwa bei „Werte jetzt abfragen“, geht jede an den Bus und verwirft den alten Stand.
        """
        schluessel = (knoten, lon_apdu.ohne_laufnummer(anfrage))
        durchgang = _DURCHGANG.get()
        # Die Bridge stellt ohnehin eine Anfrage zur Zeit; gleiche warten hier auf die erste.
        async with self._reihe:
            if durchgang == ABRUF:
                self._genommen.add(schluessel)
            gelesen, daten = self._antworten.get(schluessel, (float("-inf"), None))
            if merken and durchgang and time.monotonic() - gelesen <= HALTBAR_S:
                self._uebernommen += durchgang == ABRUF
                if daten is None:
                    raise lon_apdu.NichtVorhanden("refused before")
                return daten
            self._antworten.pop(schluessel, None)
            antwort = await self._bus_fragen(knoten, anfrage)
            try:
                daten = pruefen(antwort)
            except lon_apdu.NichtVorhanden:
                self._antwort_merken(knoten, anfrage, None)
                raise
            if merken:
                self._antwort_merken(knoten, anfrage, daten)
            return daten

    def _antwort_merken(self, knoten: int, anfrage: bytes, daten: bytes | None) -> None:
        """Geprüfte Nutzdaten merken; `None` heißt, das Gerät kennt den Punkt nicht."""
        if _DURCHGANG.get():
            schluessel = (knoten, lon_apdu.ohne_laufnummer(anfrage))
            self._antworten[schluessel] = (time.monotonic(), daten)

    async def _bus_fragen(self, knoten: int, anfrage: bytes) -> bytes:
        """Die Anfrage stellen, gezählt und gemessen wie eine REST-Anfrage."""
        self.request_count += 1
        self.anfrage_zaehlen()
        try:
            antwort, dauer = await self.bridge.frage(knoten, anfrage)
        except Exception as fehler:
            self.request_errors += 1
            if not isinstance(fehler, Abgewiesen | GeraetRuht):
                self.messreihe.fehler()
            raise
        self.auth_errors = 0
        self.request_seconds += dauer
        self.messreihe.antwort(dauer)
        return antwort

    async def diagnose(self) -> dict[str, Any]:
        """Zustand am Bus für den Export: je Gerät Nummer, Klasse und Funktionen, ohne Namen und Seriennummer."""
        try:
            zaehler = await self.bridge.zustand()
        except (CannotConnect, Abgewiesen) as fehler:
            zaehler = {"fehler": type(fehler).__name__}
        return {
            "firmware": self.bridge.fassung,
            "bridge": zaehler,
            "geraete": [
                {
                    "nummer": k["nodeId"],
                    "klasse": geraeteklasse(k.get("programId")),
                    "funktionen": [f["fctType"] for f in k.get("functions", [])],
                    "zeitueberschreitungen": self.bridge.stumm_zaehler(k["nodeId"]),
                }
                for k in self.knoten
            ],
            # Je Ebene die Plätze, die es auf diesem Gerät nicht gibt.
            "fehlende_plaetze": {
                f"{praefix}#{ebene}": len(plaetze)
                for (praefix, ebene), plaetze in sorted(self._platz_fehlt.items())
            },
            "stumme_plaetze": len(self._platz_stumm),
        }

    # --- Struktur -----------------------------------------------------------------------------

    async def _struktur_holen(self) -> list[dict]:
        if not self.knoten:
            await self.neu_suchen()
        return self.knoten

    async def neu_suchen(self) -> list[dict]:
        """Geräte am Bus suchen und ihre Funktionen lesen; ein bekanntes, stummes Gerät bleibt."""
        gefunden = await self.bridge.suchen()
        neu = [await self._knoten_lesen(knoten) for knoten in gefunden]
        self.knoten = knoten_vereinen(self.knoten, neu)
        if not self.knoten:
            raise mit_text(CannotConnect, "lon_keine_geraete", anlage=self.host)
        self._ebenen_je_funktion.clear()
        return self.knoten

    async def _knoten_lesen(self, knoten: Knoten) -> dict:
        klasse = geraeteklasse(knoten.programm_id)
        if lon_apdu.ist_dap_klasse(klasse):
            typ = _FCT_JE_KLASSE.get(klasse or "")
            funktionen = [] if typ is None else [{"fctId": 0, "fctType": typ, "lock": False}]
        else:
            funktionen = await self._funktionen_lesen(knoten.nummer)
        return {
            "nodeId": knoten.nummer,
            "neuronId": knoten.neuron_id,
            "programId": knoten.programm_id,
            "name": "",
            "functions": funktionen,
        }

    async def _funktionen_lesen(self, knoten: int) -> list[dict]:
        """Funktionen eines Moduls samt Namen; schweigt es auch beim zweiten Mal, hat es keine."""
        for _ in range(2):
            try:
                roh = await self._bloecke_lesen(knoten, 0, _FUNKTIONSLISTE, lon_apdu.FUNKTIONSLISTE)
                break
            except lon_apdu.NichtVorhanden:
                return []
            except (KeineAntwort, lon_apdu.LonFehler) as fehler:
                _LOGGER.debug("Funktionen von Knoten %s nicht lesbar: %s", knoten, fehler)
        else:
            return []
        funktionen = lon_apdu.funktionen_aus(roh)
        for funktion in funktionen:
            if not funktion["lock"]:
                name = await self._funktionsname(knoten, funktion["fctId"])
                # Ohne Antwort fehlt der Name, und `knoten_vereinen` nimmt den bekannten.
                funktion |= {} if name is None else {"name": name}
        return funktionen

    async def _funktionsname(self, knoten: int, fct: int) -> str | None:
        try:
            return lon_apdu.text_aus(
                await self._bloecke_lesen(knoten, fct, _FUNKTIONSNAME, lon_apdu.TEXT), self._decode
            )
        except (KeineAntwort, lon_apdu.LonFehler) as fehler:
            _LOGGER.debug("Name der Funktion %s/%s nicht lesbar: %s", knoten, fct, fehler)
            return None

    def _klasse(self, knoten: int) -> str | None:
        eintrag = next((k for k in self.knoten if k["nodeId"] == knoten), None)
        return geraeteklasse(eintrag["programId"]) if eintrag else None

    def _kesselklasse(self, knoten: int) -> str | None:
        """Die Geräteklasse, wenn der Knoten ein Kessel mit Datenpunktnummern ist."""
        klasse = self._klasse(knoten)
        return klasse if lon_apdu.ist_dap_klasse(klasse) else None

    def _funktion_vorhanden(self, knoten: int, fct: int) -> bool:
        if self._kesselklasse(knoten):
            return fct == 0
        return any(
            f["fctId"] == fct for k in self.knoten if k["nodeId"] == knoten for f in k["functions"]
        )

    async def _statische_adressen(self) -> set[str]:
        """Die Adressen außerhalb der Ebenen; eine Datei dazu gibt es am Bus nicht."""
        return set(_ZEITPROGRAMME)

    # --- Ebenen und Datenpunkte ----------------------------------------------------------------

    async def async_init(self, erzwingen: bool = False) -> None:
        """Einlesen und merken, welche Plätze der Ebenen dabei ohne Antwort blieben."""
        self._platz_stumm = set()
        self._platz_fehlt = {}
        self._antworten.clear()
        marke = _DURCHGANG.set(EINLESEN)
        try:
            await super().async_init(erzwingen)
        finally:
            _DURCHGANG.reset(marke)
        # Was das Nachlesen gefunden hat, steht in `oids` und fehlt nicht mehr.
        offen = self._platz_stumm - (self.oids or set())
        self._stumme_laeufe = {p: self._stumme_laeufe.get(p, 0) + 1 for p in offen}

    async def fetch_all(self, budget: float | None = None):
        """Abrufen; was das Einlesen eben erst geholt hat, übernimmt genau ein Abruf."""
        self._uebernommen = 0
        marke = _DURCHGANG.set(ABRUF)
        try:
            return await super().fetch_all(budget)
        finally:
            _DURCHGANG.reset(marke)
            for schluessel in self._genommen:
                self._antworten.pop(schluessel, None)
            self._genommen.clear()

    def _rest_ausfall_pruefen(self, vorher: tuple[int, int]) -> None:
        """Übernommene Antworten zählen nicht als Anfrage; mit ihnen ist der Abruf nicht gescheitert."""
        if not self._uebernommen:
            super()._rest_ausfall_pruefen(vorher)

    async def geraeteinfo_auffrischen(self) -> bool:
        """Nach jedem Laden die Firmware der Bridge auf die Geräteseite nachziehen."""
        return await super().geraeteinfo_auffrischen() or self.bridge.fassung is not None

    @property
    def erkennung_unvollstaendig(self) -> bool:
        """Auch ein Platz ohne Antwort ist eine Lücke; die Steuerung selbst meldet ihn nicht."""
        return super().erkennung_unvollstaendig or any(
            laeufe < LUECKE_LAEUFE for laeufe in self._stumme_laeufe.values()
        )

    def _kurze_ebene(
        self, prefix: str, menu_id: str, items: list, erwartet: int, schluessel: str
    ) -> None:
        """Was das Gerät ausdrücklich nicht kennt, fehlt der Ebene nicht."""
        fehlt = self._platz_fehlt.get((prefix, int(menu_id)), ())
        super()._kurze_ebene(prefix, menu_id, items, erwartet - len(fehlt), schluessel)

    def _platzname(self, praefix: str, knoten: int, ebene: int, platz: int) -> str:
        """Die OID eines Kesselpunkts; bei einem Modul nennt sie erst die Antwort."""
        if klasse := self._kesselklasse(knoten):
            return f"{praefix}/{lon_apdu.dap_ebenen(klasse)[ebene][platz]}/0"
        return f"{praefix}#{ebene}.{platz}"

    async def _ebenen(self, knoten: int, fct: int) -> dict[int, int]:
        if klasse := self._kesselklasse(knoten):
            return {ebene: len(punkte) for ebene, punkte in lon_apdu.dap_ebenen(klasse).items()}
        ebenen: dict[int, int] = {}
        for bereich in lon_apdu.EBENENBEREICHE:
            daten = await self._ebus(knoten, lon_apdu.ebenen_anfrage, bereich, fct)
            ebenen |= lon_apdu.ebenen(daten, bereich)
        return ebenen

    async def _ebene(self, praefix: str, zahlen: list[int], suche: dict) -> list[dict]:
        """Die Datenpunkte einer Ebene, wie REST in Zehnerseiten oder mit `count=-1` alle.

        Ein Platz ohne Antwort bleibt als leerer Satz stehen: Eine kurze Seite gälte als letzte.
        """
        _, knoten, fct, ebene = zahlen
        ebenen = self._ebenen_je_funktion.get(praefix) or await self._ebenen(knoten, fct)
        plaetze = range(ebenen.get(ebene, 0))
        if suche.get("count") != ["-1"]:
            ab = int(suche.get("offset", ["0"])[0])
            plaetze = plaetze[ab : ab + MENU_PAGE_SIZE]
        gelesen: dict[int, bytes] = {}
        saetze: list[dict] = []
        stumm: KeineAntwort | None = None
        for platz in plaetze:
            try:
                satz = await self._eintrag(praefix, knoten, fct, ebene, platz, gelesen)
                saetze.append(_ohne_inhalt(satz))
            except lon_apdu.NichtVorhanden:
                saetze.append({})
                self._platz_fehlt.setdefault((praefix, ebene), set()).add(platz)
            except (lon_apdu.LonFehler, KeineAntwort) as fehler:
                stumm = fehler if isinstance(fehler, KeineAntwort) else KeineAntwort(str(fehler))
                saetze.append({})
                self._platz_stumm.add(self._platzname(praefix, knoten, ebene, platz))
        if stumm and not any(saetze):
            raise stumm
        return saetze

    async def _eintrag(
        self, praefix: str, knoten: int, fct: int, ebene: int, platz: int, gelesen: dict[int, bytes]
    ) -> dict:
        if klasse := self._kesselklasse(knoten):
            gnmn = lon_apdu.dap_ebenen(klasse)[ebene][platz]
            return await self._kesselpunkt(f"{praefix}/{gnmn}/0", knoten, klasse, gnmn, gelesen)
        anfrage = lon_apdu.eintrag_anfrage(self._naechster_lauf(), ebene, platz, fct)
        daten = await self._bus(knoten, anfrage, partial(_eintrag_pruefen, anfrage))
        b = lon_apdu.beschreibung(daten)
        if f"{b.gn}/{b.mn}" not in _UHR:
            # Der Abruf fragt denselben Punkt nach seiner Adresse; die Antwort ist dieselbe.
            einzeln = lon_apdu.punkt_anfrage(0, b.gn, b.mn, fct)
            self._antwort_merken(knoten, einzeln, daten)
        return await self._modulpunkt(
            f"{praefix}/{b.gn}/{b.mn}/0", [knoten, fct, b.gn, b.mn, 0], daten
        )

    async def _datensatz(self, zahlen: list[int]) -> dict | None:
        _, knoten, fct, gn, mn, idx = zahlen
        oid = "/" + "/".join(map(str, zahlen))
        merken = f"{gn}/{mn}" not in _UHR
        if klasse := self._kesselklasse(knoten):
            if idx:
                return None
            return await self._kesselpunkt(oid, knoten, klasse, f"{gn}/{mn}", {}, merken)
        anfrage = lon_apdu.punkt_anfrage(self._naechster_lauf(), gn, mn, fct, idx)
        pruefen = partial(_eintrag_pruefen, anfrage, adresse=(gn, mn))
        daten = await self._bus(knoten, anfrage, pruefen, merken)
        return await self._modulpunkt(oid, [knoten, fct, gn, mn, idx], daten)

    async def _kesselpunkt(
        self,
        oid: str,
        knoten: int,
        klasse: str,
        gnmn: str,
        gelesen: dict[int, bytes],
        merken: bool = True,
    ) -> dict:
        """Ein Datenpunkt des Kessels; mehrere teilen sich über `gelesen` ihre Quellen."""
        if (punkt := lon_apdu.dap_punkt(klasse, gnmn)) is None:
            raise lon_apdu.NichtVorhanden(oid)
        while offen := lon_apdu.dap_quellen(punkt, gelesen):
            for nummer in offen:
                pruefen = partial(lon_apdu.dap_nutzdaten, nummer=nummer)
                anfrage = lon_apdu.dap_anfrage(nummer)
                gelesen[nummer] = await self._bus(knoten, anfrage, pruefen, merken)
        return lon_apdu.dap_satz(oid, klasse, punkt, gelesen)

    async def _modulpunkt(self, oid: str, ort: list[int], daten: bytes) -> dict:
        """Ein Datenpunkt eines Moduls; nur Werte zu vier Byte brauchen eine zweite Anfrage."""
        knoten, fct, gn, mn, idx = ort
        b = lon_apdu.beschreibung(daten)
        wert = None
        if b.type_id in lon_apdu.VIER_BYTE:
            wert = await self._ebus(knoten, lon_apdu.wert_anfrage, gn, mn, fct, idx)
        satz = lon_apdu.ebus_satz(oid, daten, wert)
        if b.type_id == lon_apdu.LANGSTRUKTUR:
            self._strukturart[oid] = satz["subtypeId"]
        return satz

    def _naechster_lauf(self) -> int:
        self._lauf = (self._lauf + 1) & 0xFF
        return self._lauf

    async def _ebus(self, knoten: int, bauen: Callable[..., bytes], *daten: int) -> bytes:
        anfrage = bauen(self._naechster_lauf(), *daten)
        return await self._bus(knoten, anfrage, partial(lon_apdu.ebus_nutzdaten, anfrage=anfrage))

    # --- Texte und Zeitprogramme ----------------------------------------------------------------

    async def _bloecke_lesen(
        self, knoten: int, fct: int, gnmn: str, art: int, idx: int = 0
    ) -> bytes:
        gn, mn = map(int, gnmn.split("/"))
        roh = b""
        for block in range(lon_apdu.strukturbloecke(art)):
            roh += await self._ebus(knoten, lon_apdu.wert_anfrage, gn, mn, fct, idx, block)
            # Ein Text endet mit der ersten Null; der Rest ist leer.
            if art == lon_apdu.TEXT and b"\x00" in roh:
                break
        return roh

    async def _objekt(self, zahlen: list[int]) -> dict | None:
        """Der Inhalt eines Textes oder Zeitprogramms; andere Strukturen kennt HeatNexus nicht."""
        _, knoten, fct, gn, mn, idx = zahlen
        oid = "/" + "/".join(map(str, zahlen))
        if self._kesselklasse(knoten) or oid not in self._strukturart:
            satz = await self._datensatz(zahlen)
            if satz is None or satz["typeId"] != lon_apdu.LANGSTRUKTUR:
                return None
            if self._kesselklasse(knoten):
                return {**satz, "value": "" if satz["value"] == "-" else satz["value"]}
        art = self._strukturart[oid]
        if art not in (lon_apdu.TEXT, lon_apdu.ZEITPROGRAMM):
            return None
        roh = await self._bloecke_lesen(knoten, fct, f"{gn}/{mn}", art, idx)
        if art == lon_apdu.TEXT:
            wert: Any = lon_apdu.text_aus(roh, self._decode)
        else:
            wert = lon_apdu.zeitprogramm_aus(roh)
        return {"OID": oid, "typeId": lon_apdu.LANGSTRUKTUR, "subtypeId": art, "value": wert}


def _eintrag_pruefen(
    anfrage: bytes, antwort: bytes, adresse: tuple[int, int] | None = None
) -> bytes:
    """Die Nutzdaten einer Beschreibung; `adresse` nennt den gefragten Punkt, ein Platz kennt ihn nicht."""
    daten = lon_apdu.ebus_nutzdaten(antwort, anfrage)
    b = lon_apdu.beschreibung(daten)
    if adresse not in (None, (b.gn, b.mn)):
        raise lon_apdu.LonFehler("answer for another data point")
    return daten


def _ohne_inhalt(satz: dict) -> dict:
    """Texte und Zeitprogramme nennt die Steuerung ohne Inhalt; ihn liefert das Objekt."""
    if satz["typeId"] == lon_apdu.LANGSTRUKTUR:
        satz.pop("value", None)
    return satz


def knoten_vereinen(bekannt: Iterable[dict], gefunden: Iterable[dict]) -> list[dict]:
    """Neue Suche über den alten Stand legen; ein bekanntes Gerät ohne Antwort bleibt stehen."""
    je_neuron = {k["neuronId"]: k for k in bekannt}
    neu = {k["neuronId"]: k for k in gefunden}
    belegt = {k["nodeId"] for k in neu.values()}
    # Sitzt inzwischen ein anderes Gerät auf der Adresse, wurde das alte getauscht.
    alt = {n: k for n, k in je_neuron.items() if n not in neu and k["nodeId"] not in belegt}
    for neuron, knoten in neu.items():
        vorher = je_neuron.get(neuron, {}).get("functions", [])
        namen = {f["fctId"]: f["name"] for f in vorher}
        knoten["functions"] = [
            {"name": namen.get(f["fctId"], ""), **f} for f in knoten["functions"] or vorher
        ]
    return sorted([*alt.values(), *neu.values()], key=lambda k: k["nodeId"])
