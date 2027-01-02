"""Modbus TCP neben REST: Verbindung, Registertabelle und Weiche je Adresse, nur lesen.

Am InfoWIN Touch ab 3.1.0 führt Windhager für einen Teil der Datenpunkte ein Register. Läuft der
Server am Touch und hat er Register, liest der Abruf diese Adressen darüber; alles andere, die
Erkennung und das Schreiben bleiben REST. Unter `config/ModbusTcp/` wird nur gelesen, nie gestellt.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable, Iterable
import contextlib
from dataclasses import dataclass, field
from decimal import Decimal
import json
import logging
from pathlib import Path
import struct
import time

import aiohttp

from .. import geraete
from ..const import STANDARD_PORT
from ..exceptions import WindhagerError
from .antwortzeit import IM_ABRUF
from .gemeinsam import FEHLGESCHLAGEN, endliche_zahl
from .transport import host_trennen

_LOGGER = logging.getLogger(__name__)

MODBUS_PORT = 502
FRIST_S = 10.0
# Eine abgelehnte Verbindung wird frühestens nach dieser Pause neu versucht, nicht je Adresse.
NEUVERSUCH_S = 60.0
# Jeder weitere Fehlversuch verdoppelt die Pause bis zu dieser: Die Auskunft kostet Zeilen im
# Zugriffsprotokoll des Touch, und ein ausgeschalteter Server ist der Normalfall.
NEUVERSUCH_MAX_S = 3600.0
# So viele Istwerte vergleicht die Gegenprobe; bis zu diesem Abstand (K) gelten zwei als gleich.
GEGENPROBE_WERTE = 6
GEGENPROBE_SPIEL = 0.2
# Eine verlorene Basis wird höchstens so oft über die Zuordnung neu gesucht.
BASIS_NEU_S = 3600.0
# Warum Modbus nicht liest; der Zustand nennt den Grund.
SERVER_AUS = "server_aus"
SERVER_AUS_OHNE_REGISTER = "server_aus_ohne_register"
OHNE_REGISTER = "ohne_register"
# Weder Auskunft noch Zuordnung: Dieses Touch führt Modbus nicht.
NICHT_VORHANDEN = "nicht_vorhanden"
PORT_ZU = "port_zu"
ZUGANG = "zugang"
WEITERLEITUNG = "weiterleitung"
FREMDES_MODUL = "fremdes_modul"
NICHT_LESBAR = "nicht_lesbar"
NICHT_ERREICHBAR = "nicht_erreichbar"
# Gründe, die sich am Touch oder im Netz beheben lassen: Optionen und Karte „Abruf“ nennen den Weg.
BEHEBBAR = (SERVER_AUS, SERVER_AUS_OHNE_REGISTER, OHNE_REGISTER, PORT_ZU, WEITERLEITUNG)
# Ohne Grund ist die Verbindung abgerissen; mit diesen beiden kam gerade keine Antwort.
VORUEBERGEHEND = (None, NICHT_LESBAR, NICHT_ERREICHBAR)
# Softwareversion, an jeder Klasse belegt: Antwortet sie, lebt das Modul.
MODUL_PROBE = 250
KEINE_BASIS = 65535
# Nachkommastellen je typeId nach der Auflösung des Touch; ein anderer typeId bleibt bei REST.
STELLEN_JE_TYP = {4: 0, 6: 0, 9: 0, 13: 1, 15: 1, 16: 2}
_DATEI = json.loads((Path(__file__).parent.parent / "modbus_register.json").read_text("utf-8"))
TABELLE: dict[str, dict[str, list[int]]] = {
    k: v for k, v in _DATEI.items() if not k.startswith("_")
}
# Ab dieser Touch-Fassung geänderte Register; `None` heißt: Adresse ohne Register.
AB_FASSUNG: dict[tuple[int, ...], dict[str, dict[str, list[int] | None]]] = dict(
    sorted(
        (tuple(int(t) for t in fassung.split(".")), klassen)
        for fassung, klassen in _DATEI["_ab_fassung"].items()
    )
)
# Rückgabe der Weiche: Diese Adresse liest REST.
REST = object()
_uhr = time.monotonic


class ModbusFehler(WindhagerError):
    """Ein Modbus-Lesevorgang ist gescheitert; der Abruf wertet ihn wie einen Ausfall."""


class ModbusVerbindungsfehler(ModbusFehler):
    """Verbindung abgelehnt, getrennt oder Antwort ohne gültigen Rahmen."""


class ModbusZeitueberschreitung(ModbusFehler):
    """Keine Antwort innerhalb der Frist bei stehender Verbindung."""


class ModbusAusnahme(ModbusFehler):
    """Ausnahmeantwort des Servers."""

    code = 0


class UngueltigeFunktion(ModbusAusnahme):
    """01: Funktion oder Typ ohne Auflösung."""

    code = 1


class UngueltigeAdresse(ModbusAusnahme):
    """02: Basis oder Offset steht nicht in der Tabelle."""

    code = 2


class UngueltigerWert(ModbusAusnahme):
    """03: Wert nicht als Zahl lesbar, etwa ohne Fühler."""

    code = 3


class GeraetAntwortetNicht(ModbusAusnahme):
    """04: Modul still oder Datenpunkt dem Modul unbekannt."""

    code = 4


AUSNAHMEN = {
    k.code: k
    for k in (UngueltigeFunktion, UngueltigeAdresse, UngueltigerWert, GeraetAntwortetNicht)
}


def als_text(wort: int, stellen: int, vorzeichen: bool, woerter: int = 1) -> str:
    """Registerwert in den Rohtext, den REST liefern würde: `325` mit einer Stelle wird „32.5“."""
    bits = 16 * woerter
    if vorzeichen and wort >= 1 << (bits - 1):
        wort -= 1 << bits
    return str(Decimal(wort).scaleb(-stellen)) if stellen else str(wort)


class ModbusVerbindung:
    """Eine Dauerverbindung, eine Anfrage zur Zeit, Funktion 3 je Wert."""

    def __init__(self, host: str, port: int = MODBUS_PORT, frist: float = FRIST_S) -> None:
        self.host, self.port, self.frist = host, port, frist
        self._leser: asyncio.StreamReader | None = None
        self._schreiber: asyncio.StreamWriter | None = None
        self._kennung = 0
        self._sperre = asyncio.Lock()

    @property
    def verbunden(self) -> bool:
        return self._schreiber is not None

    async def verbinden(self) -> None:
        try:
            self._leser, self._schreiber = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self.frist
            )
        except (OSError, TimeoutError) as fehler:
            raise ModbusVerbindungsfehler(str(fehler) or type(fehler).__name__) from fehler

    async def schliessen(self) -> None:
        schreiber, self._leser, self._schreiber = self._schreiber, None, None
        if schreiber is not None:
            schreiber.close()
            with contextlib.suppress(OSError):
                await schreiber.wait_closed()

    async def lesen(self, adresse: int, anzahl: int = 1) -> int:
        """Register ab `adresse` lesen, unteres Wort zuerst; liefert den Wert ohne Vorzeichen."""
        async with self._sperre:
            if self._schreiber is None or self._leser is None:
                raise ModbusVerbindungsfehler("not connected")
            self._kennung = (self._kennung + 1) & 0xFFFF
            try:
                self._schreiber.write(
                    struct.pack(">HHHBBHH", self._kennung, 0, 6, 1, 3, adresse, anzahl)
                )
                await self._schreiber.drain()
                pdu = await asyncio.wait_for(self._antwort(), self.frist)
            except TimeoutError as fehler:
                await self.schliessen()
                raise ModbusZeitueberschreitung(f"register {adresse}") from fehler
            except (OSError, asyncio.IncompleteReadError, ModbusVerbindungsfehler) as fehler:
                await self.schliessen()
                raise ModbusVerbindungsfehler(str(fehler) or type(fehler).__name__) from fehler
            except asyncio.CancelledError:
                # Die Antwort käme noch; die nächste Anfrage läse sie als ihre eigene.
                await self.schliessen()
                raise
        return self._wert(pdu, anzahl)

    async def _antwort(self) -> bytes:
        assert self._leser is not None
        kennung, protokoll, laenge, _unit = struct.unpack(">HHHB", await self._leser.readexactly(7))
        if kennung != self._kennung or protokoll != 0 or not 2 < laenge < 260:
            raise ModbusVerbindungsfehler("frame does not match request")
        return await self._leser.readexactly(laenge - 1)

    @staticmethod
    def _wert(pdu: bytes, anzahl: int) -> int:
        if len(pdu) == 2 and pdu[0] == 0x83:
            raise AUSNAHMEN.get(pdu[1], ModbusAusnahme)(f"exception {pdu[1]:02d}")
        if len(pdu) == 2 + 2 * anzahl and pdu[:2] == bytes([3, 2 * anzahl]):
            woerter = struct.unpack(f">{anzahl}H", pdu[2:])
            return sum(wort << (16 * i) for i, wort in enumerate(woerter))
        raise ModbusVerbindungsfehler("response without register value")


@dataclass
class ModbusWeg:
    """Zustand der Weiche einer Anlage: Zuordnung und was sie über einzelne Adressen gelernt hat."""

    verbindung: ModbusVerbindung | None = None
    port: int = MODBUS_PORT
    # Ob der Server am Touch läuft; ``None``, solange das Touch es nicht sagt.
    laeuft: bool | None = None
    # Ob Verbindung und Zuordnung schon einmal standen: Erst dann ist ein Abriss ein Ausfall.
    stand: bool = False
    # Knoten → Basis aus der letzten Zuordnung.
    basen: dict[str, int] = field(default_factory=dict)
    # Warum der letzte Verbindungsaufbau scheiterte.
    grund: str | None = None
    # Knoten mit fremder Programmnummer: REST bis zur nächsten Erkennung.
    module_fremd: set[str] = field(default_factory=set)
    # Knoten, deren Basis mit 02 antwortet → Zeitpunkt; REST, bis die Zuordnung neu gelesen ist.
    basis_verloren: dict[str, float] = field(default_factory=dict)
    # Adressen, die nach einer Ausnahme über REST einen Wert lieferten.
    rest_adressen: set[str] = field(default_factory=set)
    # Adressen, deren Ausnahme REST mit Leerwert bestätigt hat: `None` ohne Modul- und REST-Probe.
    ohne_wert: set[str] = field(default_factory=set)
    neuversuch_ab: float = 0.0
    fehlversuche: int = 0
    zaehler: Counter = field(default_factory=Counter)
    # Ob hinter diesem Port dasselbe Touch antwortet wie über REST.
    geprueft: bool = False
    # Liest Auskunft und Zuordnung und verbindet, während der Abruf bei REST bleibt.
    auftrag: asyncio.Task | None = None
    # Startet den Neuversuch nach der Pause; im Schongang kommt der nächste Abruf oft viel später.
    wecker: asyncio.TimerHandle | None = None

    @property
    def steht(self) -> bool:
        """Ob Verbindung und Zuordnung stehen."""
        return self.grund is None and self.geprueft and self.verbunden

    @property
    def verbunden(self) -> bool:
        return self.verbindung is not None and self.verbindung.verbunden

    @property
    def ausfall(self) -> bool:
        """Modbus sollte lesen, steht aber nicht: Die Werte kommen bis zum Neuversuch über REST."""
        if self.steht or not self.fehlversuche:
            return False
        return bool(self.stand or self.laeuft) and self.grund in VORUEBERGEHEND

    def vergessen(self) -> None:
        """Was bis zur nächsten Erkennung gilt, verwerfen."""
        self.neuversuch_ab, self.fehlversuche = 0.0, 0
        self.module_fremd.clear()
        self.rest_adressen.clear()
        self.ohne_wert.clear()


def ziel(
    klasse: str | None, oid: str, fassung: tuple[int, ...] | None = None
) -> tuple[int, int, bool, int] | None:
    """Offset, Nachkommastellen, Vorzeichen und Wortzahl einer Adresse an dieser Touch-Fassung.

    Ohne Register oder nur über REST: ``None``. Eine unbekannte Fassung liest die Grundtabelle.
    """
    teile = oid.strip("/").split("/")
    if len(teile) != 6 or teile[5] != "0" or klasse not in TABELLE:
        return None
    schluessel = "/".join(teile[2:5])
    eintrag = TABELLE[klasse].get(schluessel)
    for ab, klassen in AB_FASSUNG.items():
        if fassung and fassung >= ab and schluessel in klassen.get(klasse, {}):
            eintrag = klassen[klasse][schluessel]
    if not eintrag or eintrag[3]:
        return None
    return eintrag[0], eintrag[1], bool(eintrag[2]), eintrag[4] if len(eintrag) > 4 else 1


def basen_aus_zuordnung(
    daten: dict, neuronen: dict[str, str], klassen: dict[str, str]
) -> tuple[dict, set]:
    """Knoten → Basis aus `config/ModbusTcp/registry`; dazu die Knoten mit fremder Programmnummer."""
    basen: dict[str, int] = {}
    fremd: set[str] = set()
    for knoten, neuron in neuronen.items():
        try:
            eintrag = daten.get(str(int(neuron, 16)))
        except (TypeError, ValueError):
            continue
        if not isinstance(eintrag, dict):
            continue
        basis = eintrag.get("RegisterBase")
        if (
            not isinstance(basis, int)
            or basis == KEINE_BASIS
            or basis % 1000
            or not 1000 <= basis <= 64000
        ):
            continue
        try:
            klasse = geraete.geraeteklasse(format(int(eintrag.get("ProgramID") or 0), "016x"))
        except (TypeError, ValueError):
            klasse = None
        if klasse != klassen.get(knoten):
            fremd.add(knoten)
            continue
        basen[knoten] = basis
    return basen, fremd


class ModbusMixin:
    """Weiche je Adresse im Client: Register über Modbus, alles andere über REST."""

    # Ob HeatNexus Modbus nutzen darf; das setzt der Eintrag, nicht die Verbindungsprüfung.
    modbus: bool = False
    auth_errors: int
    # Port aus den Optionen, etwa für eine Weiterleitung; ohne ihn gilt der Port vom Touch.
    modbus_port: int | None = None
    MODBUS_REST = REST
    modbus_verbindung_bauen: Callable[[str, int], ModbusVerbindung] = ModbusVerbindung
    # typeId je Adresse mit Register, aus den Metadaten der Erkennung.
    modbus_typen: dict[str, int] = {}
    _modbus_weg: ModbusWeg | None = None
    # Adresse → (Knoten, Offset, Stellen, Vorzeichen, Wortzahl); neu gebaut nach Erkennung und Laden.
    _modbus_ziele: dict[str, tuple[str, int, int, bool, int]] | None = None

    @property
    def modbus_fassung(self) -> tuple[int, ...] | None:
        """Softwarefassung des InfoWIN Touch aus der Geräteauskunft, unlesbar ``None``."""
        if not self.ist_touch:
            return None
        try:
            return tuple(
                int(t)
                for t in str(self.geraeteinfo.get("version") or "").lstrip("vV").split(".")[:3]
            )
        except ValueError:
            return None

    @property
    def modbus_moeglich(self) -> bool:
        """Vor Software 3.1.0 kennt kein InfoWIN Touch Modbus; ab dann entscheidet seine Auskunft."""
        return (self.modbus_fassung or ()) >= (3, 1, 0)

    def modbus_erkannt(self, meta: dict[str, dict]) -> None:
        """Nach der Erkennung: typeId der Adressen mit Register merken, Ziele neu bilden."""
        fassung = self.modbus_fassung
        self.modbus_typen = {
            oid: m["typeId"]
            for oid, m in meta.items()
            if isinstance(m, dict)
            and isinstance(m.get("typeId"), int)
            and ziel(self._klasse_von(oid), oid, fassung)
        }
        self.modbus_neu_bilden()

    def modbus_neu_bilden(self) -> None:
        """Nach der Erkennung oder neuer Software: Ziele neu bilden, Gelerntes verwerfen."""
        self._modbus_ziele = None
        if self._modbus_weg is not None:
            self._modbus_weg.vergessen()

    async def modbus_vorschau(self, struktur: list[dict]) -> tuple[str | None, int | None]:
        """Einmal vor der Einrichtung: „laeuft“ oder ein behebbarer Grund, dazu der Port.

        Ohne Modul mit Registern oder ohne klare Auskunft gibt es nichts zu sagen (``None``).
        """
        self._seriennummern_sammeln(struktur)
        if not self.modbus_moeglich or TABELLE.keys().isdisjoint(self.geraeteklasse.values()):
            return None, None
        weg = self._modbus_weg = ModbusWeg()
        grund = await self._modbus_auskunft(weg)
        if grund is None:
            return "laeuft", weg.port
        return (grund if grund in BEHEBBAR else None), weg.port

    def modbus_zustand(self) -> dict:
        """Für Optionen, Diagnose und Wartung: erlaubt, liest, Grund, Port, Basen und Zähler."""
        weg = self._modbus_weg or ModbusWeg()
        return {
            "an": bool(self.modbus and self.modbus_moeglich),
            "liest": weg.steht,
            "grund": weg.grund,
            "hinweis": weg.grund if weg.grund in BEHEBBAR else None,
            "ausfall": weg.ausfall,
            "port": weg.port,
            "basen": dict(weg.basen),
            "zaehler": dict(weg.zaehler),
        }

    def modbus_gelesen(self, adressen: Iterable[str]) -> set[str]:
        """Welche dieser Adressen zurzeit über Modbus kommen; steht der Weg nicht, keine."""
        weg = self._modbus_weg
        if not self.modbus or weg is None or not weg.steht:
            return set()
        knoten = weg.basen.keys() - weg.basis_verloren.keys() - weg.module_fremd
        return {
            oid
            for oid in adressen
            if (z := self._modbus_ziel(oid)) and z[0] in knoten and oid not in weg.rest_adressen
        }

    async def modbus_schliessen(self) -> None:
        """Einen laufenden Aufbau abbrechen und abwarten, dann trennen: Danach steht nichts mehr offen."""
        if (weg := self._modbus_weg) is None:
            return
        if weg.auftrag is not None:
            weg.auftrag.cancel()
            await asyncio.gather(weg.auftrag, return_exceptions=True)
        if weg.wecker is not None:
            weg.wecker.cancel()
        if weg.verbindung is not None:
            await weg.verbindung.schliessen()

    def _klasse_von(self, oid: str) -> str | None:
        teile = oid.strip("/").split("/")
        return self.geraeteklasse.get(teile[1]) if len(teile) > 1 else None

    def _modbus_ziele_bauen(self) -> dict[str, tuple[str, int, int, bool, int]]:
        """Ziel je Adresse mit typeId, wenn die Stellen des typeId zum Register passen."""
        if not self.modbus_moeglich:
            return {}
        fassung, ziele = self.modbus_fassung, {}
        for oid, typ in self.modbus_typen.items():
            treffer = ziel(self._klasse_von(oid), oid, fassung)
            if treffer is not None and STELLEN_JE_TYP.get(typ) == treffer[1]:
                ziele[oid] = (oid.strip("/").split("/")[1], *treffer)
        return ziele

    def _modbus_ziel(self, oid: str) -> tuple[str, int, int, bool, int] | None:
        if self._modbus_ziele is None:
            self._modbus_ziele = self._modbus_ziele_bauen()
        return self._modbus_ziele.get(oid)

    async def _modbus_lesen(self, oid: str) -> object:
        """Wert über Modbus, ``FEHLGESCHLAGEN``, ``None`` oder ``REST``, wenn REST lesen soll."""
        if not self.modbus or (z := self._modbus_ziel(oid)) is None:
            return REST
        weg = self._modbus_weg = self._modbus_weg or ModbusWeg()
        knoten, offset, stellen, vorzeichen, woerter = z
        if knoten in weg.module_fremd or oid in weg.rest_adressen:
            return REST
        if not self._modbus_bereit(weg, knoten):
            return REST
        try:
            wort = await weg.verbindung.lesen(weg.basen[knoten] + offset, woerter)
        except ModbusVerbindungsfehler as fehler:
            _LOGGER.debug("%s: Modbus getrennt (%s), REST bis zum Neuversuch", self.host, fehler)
            weg.zaehler["rueckfall_verbindung"] += 1
            await self._modbus_pause(weg)
            return REST
        except ModbusZeitueberschreitung as fehler:
            # Ein hängender Server kostet sonst jede weitere Adresse die volle Frist.
            weg.zaehler["zeitueberschreitung"] += 1
            self._letzter_lesefehler = fehler
            await self._modbus_pause(weg)
            return FEHLGESCHLAGEN
        except ModbusAusnahme as ausnahme:
            weg.zaehler[f"ausnahme_{ausnahme.code:02d}"] += 1
            return await self._modbus_ausnahme(weg, oid, knoten, ausnahme)
        weg.zaehler["modbus"] += 1
        weg.fehlversuche = 0
        weg.ohne_wert.discard(oid)
        return als_text(wort, stellen, vorzeichen, woerter)

    async def _modbus_pause(self, weg: ModbusWeg) -> None:
        """Verbindung schließen; bis zum Neuversuch liest REST, ohne neuen Aufbau je Adresse."""
        jetzt = _uhr()
        # Gleichzeitige Lesevorgänge scheitern an derselben Trennung; sie zählt einmal.
        if jetzt >= weg.neuversuch_ab:
            pause = min(NEUVERSUCH_S * 2 ** min(weg.fehlversuche, 10), NEUVERSUCH_MAX_S)
            weg.neuversuch_ab = jetzt + pause
            weg.fehlversuche += 1
            if weg.wecker is not None:
                weg.wecker.cancel()
            weg.wecker = asyncio.get_running_loop().call_later(pause, self._modbus_anstossen, weg)
        if weg.verbindung is not None:
            with contextlib.suppress(ModbusFehler, OSError):
                await weg.verbindung.schliessen()

    def _modbus_bereit(self, weg: ModbusWeg, knoten: str) -> bool:
        """Ob der Knoten jetzt über Modbus liest; was dazu fehlt, holt ein eigener Auftrag.

        Der Abruf wartet nie darauf: Bis der Weg steht, liest REST.
        """
        jetzt = _uhr()
        verloren = weg.basis_verloren.get(knoten)
        if weg.verbunden:
            faellig = verloren is not None and jetzt - verloren >= BASIS_NEU_S
        else:
            faellig = jetzt >= weg.neuversuch_ab
        if faellig:
            self._modbus_anstossen(weg)
        return weg.steht and knoten in weg.basen and verloren is None

    def _modbus_anstossen(self, weg: ModbusWeg) -> None:
        """Den Aufbau starten, wenn keiner läuft und der Client offen ist."""
        if not self._geschlossen and (weg.auftrag is None or weg.auftrag.done()):
            weg.auftrag = asyncio.create_task(self._modbus_verbinden(weg))

    async def _modbus_verbinden(self, weg: ModbusWeg) -> None:
        """Den Weg aufbauen; scheitert es oder bricht es ab, steht der Grund da und die Pause läuft."""
        # Diese Antwortzeiten gehören nicht zum Durchlauf, der den Auftrag gestartet hat.
        IM_ABRUF.set(False)
        grund: str | None = NICHT_LESBAR
        try:
            grund = await self._modbus_auskunft(weg)
        finally:
            weg.grund = grund
            if grund is None:
                weg.stand = True
            else:
                _LOGGER.debug("%s: Modbus liest nicht: %s", self.host, grund)
                await self._modbus_pause(weg)

    async def _modbus_auskunft(self, weg: ModbusWeg) -> str | None:
        """Auskunft und Zuordnung lesen, dann verbinden; zurück kommt, was daran fehlt."""
        steht, status = weg.verbunden, 0
        if not steht:
            daten, status = await self._modbus_route("enabled")
            laeuft = daten.get("enabled") if isinstance(daten, dict) else None
            weg.laeuft = laeuft if isinstance(laeuft, bool) else None
        grund = await self._modbus_zuordnung(weg)
        if weg.laeuft is False:
            return SERVER_AUS_OHNE_REGISTER if grund == OHNE_REGISTER else SERVER_AUS
        if weg.laeuft is None and grund == OHNE_REGISTER:
            return ZUGANG if status in (401, 403) else NICHT_VORHANDEN
        if grund is None and not steht:
            return await self._modbus_aufbauen(weg)
        return grund

    async def _modbus_route(self, name: str) -> tuple[object, int]:
        """Eine Route unter `config/ModbusTcp/` lesen; ohne Antwort in der Frist ``(None, 0)``.

        Die Frist läuft je Anfrage, nicht in der Warteschlange: Ein Einlesen dauert Minuten.
        """
        try:
            daten, status = await self._get(
                f"{self.basis}/api/1.0/config/ModbusTcp/{name}", frist=FRIST_S
            )
        except (WindhagerError, aiohttp.ClientError, OSError, TimeoutError) as fehler:
            _LOGGER.debug("%s: Modbus-Auskunft %s nicht lesbar: %s", self.host, name, fehler)
            return None, 0
        if status in (401, 403):
            # Fehlende Rechte an dieser Route sagen nichts über das Passwort.
            self.auth_errors = max(0, self.auth_errors - 1)
        return daten if status == 200 else None, status

    async def _modbus_zuordnung(self, weg: ModbusWeg) -> str | None:
        """Basen der Module neu lesen; zurück kommt, was daran fehlt."""
        daten, status = await self._modbus_route("registry")
        if isinstance(daten, dict):
            weg.basen, fremd = basen_aus_zuordnung(daten, self.neuron_by_node, self.geraeteklasse)
            weg.module_fremd |= fremd
            weg.basis_verloren.clear()
            if weg.basen:
                return None
            return FREMDES_MODUL if fremd else OHNE_REGISTER
        if status == 404:
            return OHNE_REGISTER
        if status in (401, 403):
            return ZUGANG
        weg.zaehler["zuordnung_fehler"] += 1
        return NICHT_LESBAR

    async def _modbus_aufbauen(self, weg: ModbusWeg) -> str | None:
        """Mit dem Port aus den Optionen oder vom Touch verbinden; abgelehnt kommt der Grund zurück."""
        port = self.modbus_port
        if port is None and self.port != STANDARD_PORT:
            # Hinter einer Weiterleitung kann derselbe Port am Router zu einem anderen Touch führen.
            return WEITERLEITUNG if weg.laeuft else NICHT_ERREICHBAR
        if port is None:
            daten, _ = await self._modbus_route("port")
            port = daten if type(daten) is int and 0 < daten < 65536 else MODBUS_PORT
        if weg.verbindung is None or weg.port != port:
            weg.geprueft = weg.geprueft and weg.port == port
            weg.port = port
            weg.verbindung = self.modbus_verbindung_bauen(host_trennen(self.host)[0], port)
        try:
            await weg.verbindung.verbinden()
        except ModbusVerbindungsfehler as fehler:
            _LOGGER.debug("%s: Modbus nicht erreichbar: %s", self.host, fehler)
            weg.zaehler["verbindungsfehler"] += 1
            return PORT_ZU if weg.laeuft and not weg.stand else NICHT_ERREICHBAR
        try:
            dieselbe = weg.geprueft or await self._modbus_gegenprobe(weg)
        except (ModbusVerbindungsfehler, ModbusZeitueberschreitung) as fehler:
            _LOGGER.debug("%s: Modbus-Gegenprobe abgebrochen: %s", self.host, fehler)
            return NICHT_ERREICHBAR
        if dieselbe is None:
            return NICHT_LESBAR
        weg.geprueft = dieselbe
        return None if dieselbe else WEITERLEITUNG

    async def _modbus_gegenprobe(self, weg: ModbusWeg) -> bool | None:
        """Einmal je Port einige Istwerte über beide Wege lesen, ob dasselbe Touch antwortet.

        Ein Router kann HTTP und Modbus zu zwei Anlagen leiten. Sollwerte stehen dort oft gleich;
        weicht die Mehrheit der Istwerte ab, ist es eine andere. Unter zwei Werten gilt sie als dieselbe.
        Antwortet HTTP nicht, bleibt es offen (``None``); der nächste Aufbau prüft neu.
        """
        gleich = verglichen = gescheitert = 0
        for oid in sorted(self.modbus_typen):
            z = self._modbus_ziel(oid)
            if z is None or z[0] not in weg.basen or oid.split("/")[4] != "0":
                continue
            knoten, offset, stellen, vorzeichen, woerter = z
            try:
                wort = await weg.verbindung.lesen(weg.basen[knoten] + offset, woerter)
            except ModbusAusnahme:
                continue
            _, wert = await self._fetch_oid_rest(oid)
            if wert is FEHLGESCHLAGEN:
                gescheitert += 1
                if gescheitert == GEGENPROBE_WERTE:
                    break
                continue
            if (ueber_rest := endliche_zahl(wert)) is None:
                continue
            ueber_modbus = float(als_text(wort, stellen, vorzeichen, woerter))
            verglichen += 1
            gleich += abs(ueber_modbus - ueber_rest) <= GEGENPROBE_SPIEL
            if verglichen == GEGENPROBE_WERTE:
                break
        if verglichen < 2:
            return None if gescheitert else True
        return 2 * gleich >= verglichen

    async def _modbus_ausnahme(
        self, weg: ModbusWeg, oid: str, knoten: str, ausnahme: ModbusAusnahme
    ) -> object:
        """Ausnahme an einer Adresse: erst das Modul prüfen, dann einmal REST fragen."""
        if oid in weg.ohne_wert:
            return None
        # Ein anderer Lesevorgang kann die Zuordnung inzwischen ohne diesen Knoten neu gelesen haben.
        if (basis := weg.basen.get(knoten)) is None:
            return REST
        if isinstance(ausnahme, (UngueltigeAdresse, GeraetAntwortetNicht)):
            try:
                await weg.verbindung.lesen(basis + MODUL_PROBE)
            except UngueltigeAdresse:
                if isinstance(ausnahme, UngueltigeAdresse):
                    weg.basis_verloren[knoten] = _uhr()
                    return REST
            except GeraetAntwortetNicht:
                if isinstance(ausnahme, GeraetAntwortetNicht):
                    return FEHLGESCHLAGEN  # Modul getrennt: REST liefe in denselben Fehler
            except (ModbusVerbindungsfehler, ModbusZeitueberschreitung):
                weg.zaehler["rueckfall_verbindung"] += 1
                await self._modbus_pause(weg)
                return REST
            except ModbusFehler:
                return REST
        _, wert = await self._fetch_oid_rest(oid)
        weg.zaehler["rest_probe"] += 1
        if wert is FEHLGESCHLAGEN:
            return wert
        if wert is not None:
            weg.rest_adressen.add(oid)
            return wert
        # Das Modul lebt und REST hat auch keinen Wert: Der Datenpunkt fehlt wirklich.
        self._nicht_gefunden.discard(oid)
        weg.ohne_wert.add(oid)
        return None
