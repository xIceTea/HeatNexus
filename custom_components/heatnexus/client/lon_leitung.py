"""Die Leitung zur LON-Bridge: Anmeldung, eine Anfrage zur Zeit, Abstand, Fristen und Knotensuche."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import hashlib
import hmac
import re
import socket
import time
from typing import NamedTuple, NoReturn

from homeassistant.exceptions import HomeAssistantError

from ..const import LON_PORT, STANDARD_PORT, VERBINDUNG_TIMEOUT
from ..exceptions import CannotConnect, NameUnbekannt, WindhagerWriteError, mit_text
from . import lon_apdu
from .transport import host_trennen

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
# Mehr Geräte merkt sich die Bridge nicht; 127 ist ihre eigene Nummer.
GERAETE_MAX = 64
EIGENE_NUMMER = 127

# Knotennummer, Seriennummer und Programmkennung aus einer Zeile der Knotensuche.
_GERAET = re.compile(r"([0-9]{1,3}) ([0-9a-f]{12}) ([0-9a-f]{16})")
_FIRMWARE = re.compile(r"[0-9A-Za-z.+-]{1,32}")
_ZAEHLER = re.compile(r"\b([a-z]{1,16})=([a-z]{1,16}|[0-9]{1,10})\b")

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


# Das nennt die Bridge von sich aus und es vergeht nicht von selbst: Ein zweiter Versuch klärt nichts.
ENDGUELTIG = {"lon_sender_aus", "lon_bus_andere_rate", "lon_nummer_belegt", "lon_sender_stoerung"}

# Die Bridge selbst schweigt; am Bus antwortet kein Gerät.
LON_KEINE_ANTWORT = "lon_keine_antwort"
LON_KEINE_GERAETE = "lon_keine_geraete"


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
            raise mit_text(CannotConnect, LON_KEINE_ANTWORT, anlage=self.host) from fehler
        except asyncio.CancelledError:
            # Die Antwort käme später und passte nicht zur nächsten Anfrage.
            self._trennen()
            raise
        except (OSError, EOFError, ValueError, asyncio.LimitOverrunError) as fehler:
            self._trennen()
            raise mit_text(CannotConnect, LON_KEINE_ANTWORT, anlage=self.host) from fehler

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

    async def bereitstellen(self) -> None:
        """Die Verbindung vorab aufbauen; ein falsches Passwort klärt erst die erste Anfrage."""
        async with self._sperre:
            with suppress(Abgewiesen):
                await self._verbinden()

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


def ausfallgrund(fehler: BaseException | None) -> str | None:
    """Warum über die Bridge keine Werte kommen; `None` bei einer Steuerung mit Netzanschluss."""
    if isinstance(fehler, KeineAntwort):
        return LON_KEINE_GERAETE
    if isinstance(fehler, NameUnbekannt):
        # Den Namen im Heimnetz meldet die Bridge selbst; ohne Strom kennt ihn niemand.
        return LON_KEINE_ANTWORT
    schluessel = getattr(fehler, "translation_key", None)
    return schluessel if str(schluessel).startswith("lon_") else None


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


def _knoten(teile: list[str]) -> Knoten | None:
    """Eine Zeile der Knotensuche; ohne brauchbare Nummer oder Kennung `None`."""
    if not (treffer := _GERAET.fullmatch(" ".join(teile).lower())):
        return None
    nummer, neuron_id, programm_id = int(treffer[1]), treffer[2], treffer[3]
    if not 0 < nummer < EIGENE_NUMMER or not neuron_id.strip("0"):
        return None
    return Knoten(nummer, neuron_id, programm_id)
