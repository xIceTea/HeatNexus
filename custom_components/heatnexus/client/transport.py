"""Der Weg zur Anlage: Sitzung, Digest-Anmeldung, Dekodierung, Endpunkte.

Hier steht, wie eine Anfrage gestellt und eine Antwort gelesen wird – nicht,
was sie bedeutet. Nicht jede Antwort ist UTF-8; welche Codepage sonst gilt,
entscheidet `_decode`.
"""

from __future__ import annotations

import asyncio
from collections import Counter, deque
from collections.abc import Awaitable, Callable, Iterable, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
import json
import logging
import time
from typing import TYPE_CHECKING, Any, NamedTuple

import aiohttp
from homeassistant.const import CONF_HOST, CONF_PORT
from yarl import URL

from ..const import (
    ANFRAGE_TIMEOUT,
    CONF_VERBINDUNG,
    FETCH_CONCURRENCY,
    GATEWAY_FEHLER,
    LESE_TIMEOUT,
    LESE_WIEDERHOLBAR,
    LESE_WIEDERHOLPAUSE_S,
    LESE_WIEDERHOLUNGEN,
    LON_PORT,
    NACHFASS_ANZAHL,
    NACHFASS_INTERVALL,
    POLL_CONCURRENCY,
    RUECKNAHME_UNGEKLAERT,
    SCHREIB_TIMEOUT,
    SCHREIB_WIEDERHOLPAUSE_S,
    SCHREIB_WIEDERHOLUNGEN,
    STANDARD_PORT,
    VERBINDUNG_LON,
    VERBINDUNG_TIMEOUT,
)
from ..energy_pilot_lauf import FREI_WAEHREND
from ..exceptions import CannotConnect, UmstellungLaeuft, WindhagerWriteError, mit_text
from . import schreibsperre
from .antwortzeit import IM_ABRUF, Messreihe
from .gemeinsam import (
    FEHLGESCHLAGEN,
    endliche_zahl,
    gnmn_aus_oid,
    hat_zwischenspeicher,
    praefix_aus_oid,
)
from .modulstille import knoten_aus_oid

_LOGGER = logging.getLogger(__name__)
# Wer gerade schreibt: Automatik, Stromtarif oder Energy Pilot; so erkennt der Befund Umstellungen von Hand.
SCHREIBHERKUNFT: ContextVar[str | None] = ContextVar("heatnexus_schreibherkunft", default=None)
# Kontext von Home Assistant zum laufenden Schreiben; so ist bekannt, wer einen Zähler nachträgt.
SCHREIBKONTEXT: ContextVar[Any] = ContextVar("heatnexus_schreibkontext", default=None)
SCHREIBVORGAENGE_MAX = 50
# Absagen ohne Antwort der Anlage; der Wert kann trotzdem stehen.
OHNE_ANTWORT = frozenset({"schreiben_nicht_erreichbar", "schreiben_ohne_antwort"})
# Meldet die Anlage einen Nachtrag nicht binnen dieser Zeit, gilt er als nicht übernommen.
NACHTRAG_GILT_S = 3600
# Ein Zähler wird aus dem gelesenen Stand geschrieben; danach hätte er schon weitergezählt.
ZAEHLER_FRISCH_S = 10
# Gelungen, ohne Antwort oder ohne Anmeldung; jeder andere Status auf `cacheCtl=0` lehnt den Zusatz ab.
ZUSATZ_NICHT_ABGELEHNT = GATEWAY_FEHLER | {0, 200, 401, 403}


@contextmanager
def schreibherkunft(name: str) -> Iterator[None]:
    """Was in diesem Block geschrieben wird, trägt die Herkunft `name`."""
    marke = SCHREIBHERKUNFT.set(name)
    try:
        yield
    finally:
        SCHREIBHERKUNFT.reset(marke)


class ZaehlerVeraltet(Exception):
    """Der gelesene Zählerstand ist zu alt, um daraus noch zu schreiben."""


class GesendeterStand(NamedTuple):
    """Ein geschriebener Stand eines Gesamtzählers, den die Anlage noch nicht gemeldet hat."""

    stand: float
    ziel: float
    begonnen: float
    kontext: Any
    # Ohne angenommenen PUT oder nach dem Nachfassen kann der Zähler den Stand auch selbst erreicht haben.
    spaet: bool = True


@contextmanager
def schreibkontext(kontext: Any) -> Iterator[None]:
    """Was in diesem Block geschrieben wird, geschieht im Auftrag von `kontext`."""
    marke = SCHREIBKONTEXT.set(kontext)
    try:
        yield
    finally:
        SCHREIBKONTEXT.reset(marke)


def host_trennen(host: str) -> tuple[str, int | None]:
    """Host ohne Klammern und der Port, der im Host steht.

    Nur ein einzelner Doppelpunkt mit Ziffern trennt einen Port ab; IPv6 ohne Klammern führt keinen.
    """
    if host.startswith("["):
        name, _, rest = host[1:].partition("]")
        return name, _portzahl(rest[1:]) if rest.startswith(":") else None
    name, trenner, port = host.rpartition(":")
    if trenner and name and ":" not in name and (zahl := _portzahl(port)):
        return name, zahl
    return host, None


def antwortgrund(antwort: object) -> str:
    """Der Grund, den die Anlage einer Absage beilegt (`reason`), aus Text oder gelesener Antwort."""
    if isinstance(antwort, str):
        try:
            antwort = json.loads(antwort)
        except ValueError:
            return ""
    return str(antwort.get("reason") or "") if isinstance(antwort, dict) else ""


def _portzahl(text: str) -> int | None:
    """Eine gültige Portnummer aus Ziffern, sonst ``None``."""
    if not (text.isascii() and text.isdigit()):
        return None
    zahl = int(text)
    return zahl if 1 <= zahl <= 65535 else None


def wirksamer_port(host: str, port: int | None) -> int:
    """Port der Verbindung; ein Port im Host gilt, solange kein anderer als 80 gesetzt ist."""
    gesetzt = int(port or STANDARD_PORT)
    im_host = host_trennen(host)[1]
    return im_host if im_host and gesetzt == STANDARD_PORT else gesetzt


def netzadresse(host: str, port: int | None) -> str:
    """Host und Port, wie sie in einer URL stehen; Port 80 entfällt, IPv6 steht in Klammern."""
    port = wirksamer_port(host, port)
    name = host_trennen(host)[0]
    if ":" in name:
        name = f"[{name}]"
    if port != STANDARD_PORT:
        return f"{name}:{port}"
    return name


def anzeigeadresse(host: str, port: int | None) -> str:
    """Die Adresse für den Nutzer; ohne den üblichen Port der LON-Bridge, denn ihre Seite liegt auf 80."""
    if wirksamer_port(host, port) == LON_PORT:
        return netzadresse(host_trennen(host)[0], STANDARD_PORT)
    return netzadresse(host, port)


def port_von(system: Mapping[str, Any]) -> int:
    """Port einer gespeicherten Steuerung; ältere Einträge führen keinen und nutzen 80."""
    return wirksamer_port(str(system.get(CONF_HOST) or ""), system.get(CONF_PORT))


def hinter_bridge(system: Mapping[str, Any]) -> bool:
    """Ob HeatNexus diese Steuerung über eine LON-Bridge liest."""
    return system.get(CONF_VERBINDUNG) == VERBINDUNG_LON


class TransportMixin:
    """Sitzung, Anfragen und Antworten der Anlage."""

    # Jede Anfrage seit dem Start, nie zurückgesetzt: Das InfoWIN Touch protokolliert jede.
    anfragen_insgesamt: int = 0
    # Davon die Anfragen der Durchläufe; nur sie strecken am Touch den Abstand.
    anfragen_im_abruf: int = 0
    # Davon die Aufforderungen zur Anmeldung (401); auch sie stehen im Protokoll.
    anmeldeaufforderungen: int = 0
    # Erfährt Adresse und Wert jedes gelungenen Schreibens; der Abruf der Anlage hängt sich hier ein.
    nach_dem_schreiben: Callable[[str, str], None] | None = None
    # Erfährt Adresse, Sprung, zurückgelesenen Stand, Kontext und ob die Anlage ihn erst spät meldete.
    # Bei einer Rücknahme ist der Sprung negativ, bei einer nicht angenommenen null.
    nach_dem_nachtrag: Callable[[str, float, str, Any, bool], None] | None = None
    # Kesselzahl zum Abdruck aus `/1` und den erkannten Typen; beide werden neu gebaut, nie geändert.
    _kessel_je_aufbau: tuple[list[str], dict[str, int] | None, int] | None = None
    # Je Präfix der Funktionstyp aus dem letzten Abrufplan.
    _funktionstypen: dict[str, int]
    # Je Gesamtzähler eine Sperre: Zwischen Lesen und Verbuchen kommt kein zweiter Nachtrag.
    _zaehlersperren: dict[str, asyncio.Lock]
    _zaehler_gelesen: dict[str, tuple[float, float]]
    # Ob die Steuerung `cacheCtl=0` schon einmal beantwortet hat.
    _zusatz_angenommen: bool = False
    _schreibfolgen: dict[str, asyncio.Lock]
    _nachtraege: dict[str, GesendeterStand]
    _rueckschritte: set[str]
    zurueckgehalten: set[str]
    # Zugang, Warteschlangen und Zähler; `kern.py` legt sie an.
    host: str
    port: int
    _semaphore: asyncio.Semaphore
    _poll_semaphore: asyncio.Semaphore
    request_count: int
    request_errors: int
    request_seconds: float
    queue_seconds: float
    auth_errors: int
    fehlantworten: Counter[int]
    messreihe: Messreihe
    energy_pilot_umstellung: bool
    energy_pilot_praefix: str | None
    _struktur: list[str] | None
    geraeteinfo: dict
    _gilt_ab: dict[str, int]
    _vorgemerkt: dict[str, tuple[str, float]]

    if TYPE_CHECKING:
        # Der Abruf stellt sie bereit (`abruf.py`).
        def modul_stumm(self, oid: str) -> bool: ...

        async def fetch_oids(self, oids: Iterable[str]) -> dict: ...

        @property
        def stumme_module(self) -> dict[str, str]: ...

        def nachholen(self, oids: Iterable[str]) -> None: ...

        def programm_nachholen(self, oid: str) -> None: ...

        def vormerken(self, oid: str, wert: str) -> None: ...

        def naechste_folge(self) -> int: ...

        def _gelesenes_uebernehmen(
            self,
            ergebnisse: Iterable[tuple[str, Any]],
            nur_plan: bool = False,
            beginn: int | None = None,
        ) -> set[str]: ...

    def anfrage_zaehlen(self) -> None:
        """Eine Anfrage zählen, und für den Durchlauf, wenn sie aus ihm kommt."""
        self.anfragen_insgesamt += 1
        if IM_ABRUF.get():
            self.anfragen_im_abruf += 1

    async def _zaehlende_middleware(
        self, anfrage: aiohttp.ClientRequest, weiter: aiohttp.ClientHandlerType
    ) -> aiohttp.ClientResponse:
        """Hinter der Digest-Anmeldung: zählt jeden Sendeversuch, auch den, der mit 401 endet."""
        self.anfrage_zaehlen()
        antwort = await weiter(anfrage)
        if antwort.status == 401:
            self.anmeldeaufforderungen += 1
        return antwort

    @property
    def basis(self) -> str:
        """Anfang jeder URL an die Steuerung."""
        return f"http://{netzadresse(self.host, self.port)}"

    # Codepages für Antworten, die kein UTF-8 sind. cp1252 liest die Umlaute der DOS-Codepage
    # cp850 (0x81–0x9A, „ß" auf 0xE1) ohne Fehler als Satzzeichen; es gilt die Deutung mit den
    # meisten Umlauten, bei Gleichstand cp1252.
    _ZEICHENSAETZE = ("cp1252", "cp850")
    # ä ö ü Ä Ö Ü ß als Codepunkte; deutsche Literale zählen sonst als Anzeigetext.
    _UMLAUTE = frozenset(map(chr, (0xE4, 0xF6, 0xFC, 0xC4, 0xD6, 0xDC, 0xDF)))

    async def _ensure_session(self):
        """Sitzung mit Digest-Authentifizierung bereitstellen.

        Die Anmeldung übernimmt aiohttp selbst (ab 3.12, in Home Assistant ab
        2025.6).

        `preemptive=True` schickt die Anmeldung nach der ersten Antwort gleich
        mit, statt sich jedes Mal einen `401` abzuholen. Bei einer Steuerung,
        die pro Abruf dutzende Anfragen bekommt, ist das die halbe Last.
        """
        if self._geschlossen:
            # Nach dem Entladen öffnet eine späte Aufgabe keine neue Sitzung mehr.
            raise mit_text(CannotConnect, "verbindung_geschlossen", anlage=self.host)
        if self._session is None:
            self._session = aiohttp.ClientSession(
                # Ohne eigene Grenze wartet aiohttp fünf Minuten auf eine
                # Antwort. `sock_connect` trennt dabei die nicht erreichbare
                # Anlage von der, die annimmt und dann schweigt.
                timeout=aiohttp.ClientTimeout(
                    total=ANFRAGE_TIMEOUT, sock_connect=VERBINDUNG_TIMEOUT
                ),
                connector=aiohttp.TCPConnector(
                    # Mehr Verbindungen als gleichzeitige Anfragen bringen
                    # nichts: Die Steuerung ist der Engpass, nicht das Netz.
                    # Ohne eigene Grenze macht aiohttp bis zu 100 auf.
                    limit=FETCH_CONCURRENCY + POLL_CONCURRENCY,
                    limit_per_host=FETCH_CONCURRENCY + POLL_CONCURRENCY,
                    # Der C-Auflöser (aiodns) verlangt unter Windows eine
                    # bestimmte Ereignisschleife und bricht sonst ab. Er brächte
                    # hier ohnehin nichts – die Anlage steht unter einer festen
                    # Adresse, meist einer IP.
                    resolver=aiohttp.ThreadedResolver(),
                ),
                middlewares=(
                    aiohttp.DigestAuthMiddleware(login=self.username, password=self.password),
                    self._zaehlende_middleware,
                ),
                # Das Bediengerät schreibt jede Anfrage samt Kennung ins Protokoll.
                skip_auto_headers=("User-Agent",),
            )

    async def close(self):
        """Close the client session."""
        self._geschlossen = True
        await self.modbus_schliessen()
        if self._session:
            await self._session.close()
            self._session = None

    @classmethod
    def _decode(cls, raw: bytes) -> str:
        """Antwort dekodieren.

        Die Anlagen liefern Text nicht durchgängig als UTF-8: von Hand
        vergebene Funktionsnamen kommen im Zeichensatz der Steuerung zurück.
        Ohne passenden Rückfall stünden Fragezeichen in Geräte- und
        Entitätsnamen.
        """
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            pass
        deutungen = []
        for zeichensatz in cls._ZEICHENSAETZE:
            try:
                deutungen.append(raw.decode(zeichensatz))
            except UnicodeDecodeError:
                continue
        # cp850 bildet jedes Byte ab, die Liste ist also nie leer.
        return max(deutungen, key=lambda text: sum(z in cls._UMLAUTE for z in text))

    async def _get(self, url: str, semaphore=None, frist: float | None = None):
        """GET auf die Anlage; gibt (json_oder_None, status) zurück.

        Gemessen wird die reine Antwortzeit der Anlage – **innerhalb** der
        Warteschlange. Wird die Wartezeit mitgezählt, misst man bei drei
        gleichzeitigen Anfragen und zweihundert Aufträgen nur noch die eigene
        Warteschlange und hält eine schnelle Anlage für langsam.

        `frist` (s) ersetzt das Zeitfenster der Sitzung und beginnt ebenfalls erst nach dem Warten.
        """
        eigene = {"timeout": aiohttp.ClientTimeout(total=frist)} if frist else {}
        self.request_count += 1
        angefragt = time.monotonic()
        async with semaphore or self._semaphore:
            # Erst nach dem Warten: Wer in der Zwischenzeit entlädt, bekommt `CannotConnect`.
            await self._ensure_session()
            begonnen = time.monotonic()
            self.queue_seconds += begonnen - angefragt
            status: int | None = None
            abgebrochen = False
            try:
                async with self._session.request("GET", url, **eigene) as ret:
                    raw = await ret.read()
                    status = ret.status
            except asyncio.CancelledError:
                # Ein Abbruch ist keine Antwort der Steuerung.
                abgebrochen = True
                raise
            except Exception:
                self.request_errors += 1
                raise
            finally:
                dauer = time.monotonic() - begonnen
                self.request_seconds += dauer
                if not abgebrochen:
                    self._messen(dauer, status)
        # Ein `401`, der bis hierher durchkommt, ist die Auskunft der Anlage,
        # dass das Passwort nicht stimmt – die Aufforderung selbst hat aiohttp
        # schon beantwortet. Gezählt wird beides, damit ein einzelner
        # verbrauchter Digest-Nonce nicht gleich nach dem Passwort fragen lässt.
        if ret.status in (401, 403):
            self.auth_errors += 1
        else:
            self.auth_errors = 0
        if ret.status >= 500:
            self.fehlantworten[ret.status] += 1
        try:
            return json.loads(self._decode(raw)), ret.status
        except ValueError:
            return None, ret.status

    def _messen(self, dauer: float, status: int | None) -> None:
        """Antwortzeit oder Fehlantwort für die Bewertung; Anmeldefehler zählen nicht."""
        if status is None or status >= 500:
            self.messreihe.fehler()
        elif status not in (401, 403):
            self.messreihe.antwort(dauer)

    @asynccontextmanager
    async def _anfrage(self, methode: str, url, *, zaehler: str | None = None, **kwargs):
        """Eine Anfrage in der Warteschlange; nach `close()` endet sie als `CannotConnect`.

        Für `zaehler` geht sie nur hinaus, solange dessen Stand frisch gelesen ist.
        """
        async with self._semaphore:
            await self._ensure_session()
            if zaehler is not None and not self._zaehler_frisch(zaehler):
                raise ZaehlerVeraltet
            async with self._session.request(methode, url, **kwargs) as antwort:
                yield antwort

    async def _ressource(self, pfad: str) -> str | None:
        """Eine Ressourcendatei der Anlage als Text lesen (`/res/<pfad>`).

        Gibt ``None`` zurück, wenn die Anlage sie nicht kennt – diese Dateien
        sind eine Zugabe, kein Teil der Datenschnittstelle.
        """
        try:
            async with self._anfrage("GET", f"{self.basis}/res/{pfad}") as ret:
                if ret.status != 200:
                    return None
                return self._decode(await ret.read())
        except Exception as fehler:
            _LOGGER.debug("Ressource %s nicht lesbar: %s", pfad, fehler)
            return None

    async def fetch(self, url, semaphore=None):
        """GET /api/1.0/lookup<url> and return the parsed JSON."""
        data, self._letzter_status = await self._get(f"{self.basis}/api/1.0/lookup{url}", semaphore)
        _LOGGER.debug("Antwort von %s: %s", url, data)
        return data

    async def _fetch_json(self, oid):
        """Fetch one OID and return (oid, json_or_None, http_status).

        Manche Steuerungen beantworten `lookup` nur für Struktur und Menü-Ebenen;
        dort liefert `datapoint` den Metadatensatz. Welcher Weg trägt, gilt ab der ersten Antwort.
        """
        try:
            if self._datapoint_statt_lookup:
                data, status = await self._get(f"{self.basis}/api/1.0/datapoint{oid}")
                return oid, data, status
            data, status = await self._get(f"{self.basis}/api/1.0/lookup{oid}")
            if status == 200:
                self._datapoint_statt_lookup = False
            elif status == 404 and self._datapoint_statt_lookup is None:
                data, status = await self._get(f"{self.basis}/api/1.0/datapoint{oid}")
                if status == 200:
                    self._datapoint_statt_lookup = True
            return oid, data, status
        except Exception as e:
            _LOGGER.debug("Metadaten zu %s nicht lesbar: %s", oid, e)
            return oid, None, 0

    @staticmethod
    def _wert_oder_none(value):
        """Rohwert übernehmen; die Leermarken der Anlage werden zu None.

        `-.-` ist die Auskunft der Steuerung, dass zu diesem Datenpunkt kein
        Messwert vorliegt (Fühler nicht angeschlossen). Ein `0` daraus zu
        machen wäre eine Falschaussage.
        """
        if value in (None, "-.-", "-", ""):
            return None
        # Rohe Zeichenkette behalten, sonst gehen Nachkommastellen verloren;
        # die Entitäten zerlegen den Wert selbst.
        roh = str(value)
        # Kein Messwert. Nur als Wort: Ein Hextext wie `01E40000` ist für Python ebenfalls unendlich.
        return None if roh.strip().lower().lstrip("+-") in ("nan", "inf", "infinity") else roh

    async def _fetch_oid(self, oid):
        """Einen Wert lesen; Rückgabe ``(oid, Wert oder None)``.

        Adressen mit Register liest bei eingeschaltetem Modbus die Weiche, alles andere REST.
        Ohne Antwort der Anlage kommt ``FEHLGESCHLAGEN`` statt ``None``, damit der letzte Wert stehen bleibt.
        """
        if self.modbus and (wert := await self._modbus_lesen(oid)) is not self.MODBUS_REST:
            return oid, wert
        return await self._fetch_oid_rest(oid)

    async def _fetch_oid_rest(self, oid):
        """Einen Wert über `datapoint` lesen; der Datensatz trägt Metadaten, der Abruf nimmt nur den Wert."""
        try:
            data, status = await self._datapoint_im_abruf(oid)
            if self._abmelden(oid, data, status):
                return oid, None
            if status in (0, 401, 403) or status >= 500:
                # Abgewiesen oder vom vorgeschalteten Webserver beantwortet: kein Messwert.
                # Den Anmeldefehler zählt `_get`.
                _LOGGER.debug("Lesen von %s scheitert mit HTTP %s", oid, status)
                self._letzter_lesefehler = mit_text(
                    CannotConnect, "wert_abruf_status", anlage=self.host, status=status
                )
                return oid, FEHLGESCHLAGEN
            if status == 200 and data is None:
                # Ein unlesbarer Rumpf ist keine Auskunft über den Wert.
                self._letzter_lesefehler = mit_text(
                    CannotConnect, "werte_nicht_lesbar", anlage=self.host
                )
                return oid, FEHLGESCHLAGEN
            value = data.get("value") if isinstance(data, dict) else None
            return oid, self._wert_oder_none(value)
        except Exception as e:
            # Je Adresse nur Debug: Bei einem Ausfall scheitert jede. Die Sammelzeile
            # schreibt der Abruf.
            _LOGGER.debug("Fehler beim Lesen von %s: %s", oid, e)
            self._letzter_lesefehler = e
            return oid, FEHLGESCHLAGEN

    async def _datapoint_im_abruf(self, oid) -> tuple[object, int]:
        """`_datapoint_lesen`; lehnt die Steuerung `cacheCtl=0` ab, zählt die Antwort ohne den Zusatz.

        Hat sie ihn schon angenommen, kann diese Antwort einen Stand von vor einem Nachtrag tragen.
        Dann bleibt der letzte Wert stehen.
        """
        data, status = await self._datapoint_lesen(oid)
        if status in ZUSATZ_NICHT_ABGELEHNT or not self._ohne_speicher(oid):
            return data, status
        data, status = await self._datapoint_holen(oid)
        if status == 200 and (self._zusatz_angenommen or oid in self._nachtraege):
            return None, 0
        return data, status

    async def _datapoint_lesen(self, oid) -> tuple[object, int]:
        """GET auf `datapoint`, einen Gesamtzähler am Zwischenspeicher der Steuerung vorbei."""
        if not self._ohne_speicher(oid):
            return await self._datapoint_holen(oid)
        data, status = await self._datapoint_holen(oid, "?cacheCtl=0")
        if status == 200:
            self._zusatz_angenommen = True
        return data, status

    def _ohne_speicher(self, oid: str) -> bool:
        """Ob `cacheCtl=0` an die Lesung gehört: für Gesamtzähler, wo die Steuerung zwischenspeichert.

        Nach einem Nachtrag käme sonst der alte Stand zurück. Ohne Auskunft der Steuerung ist ein
        Speicher nicht ausgeschlossen, der Zusatz geht dann mit.
        """
        if gnmn_aus_oid(oid) not in schreibsperre.NUR_AUFWAERTS:
            return False
        return self._speicher_moeglich()

    def _speicher_moeglich(self) -> bool:
        return not self.geraeteinfo or hat_zwischenspeicher(self.geraeteinfo)

    async def datapoint_vom_bus(self, oid) -> tuple[object, int]:
        """Ein Wert, wie er jetzt am Modul steht; lehnt die Steuerung `cacheCtl=0` ab, ohne den Zusatz."""
        if self._speicher_moeglich():
            data, status = await self._datapoint_holen(oid, "?cacheCtl=0")
            if status in ZUSATZ_NICHT_ABGELEHNT:
                return data, status
        return await self._datapoint_holen(oid)

    async def _datapoint_holen(self, oid, zusatz: str = "") -> tuple[object, int]:
        """GET auf `datapoint`; 502 und 503 werden nach kurzer Pause einmal wiederholt.

        Der vorgeschaltete Webserver weist vereinzelt eine Anfrage ab, die gleich danach gelingt.
        """
        url = f"{self.basis}/api/1.0/datapoint{oid}{zusatz}"
        for versuch in range(LESE_WIEDERHOLUNGEN + 1):
            data, status = await self._get(url, self._poll_semaphore, frist=LESE_TIMEOUT)
            if status not in LESE_WIEDERHOLBAR or versuch == LESE_WIEDERHOLUNGEN:
                break
            await asyncio.sleep(LESE_WIEDERHOLPAUSE_S)
        return data, status

    async def _put(self, url, rumpf: bytes, oid: str) -> tuple[int, str]:
        """PUT, nach einem Gateway-Fehler mit wachsender Pause wiederholt; zurück Status und Antwort.

        Die Sitzung wird je Versuch geholt: Wer in der Pause entlädt, bekommt `CannotConnect`.
        Ein `401` ist eine abgewiesene Anmeldung und zählt wie beim Lesen;
        `403` bleibt eine Absage an den Wert.
        """
        # Ein späteres Schreiben wartet, sonst überschriebe die Wiederholung den neueren Wert.
        async with self._schreibfolgen.setdefault(oid, asyncio.Lock()):
            status, body = await self._put_mit_wiederholung(url, rumpf, oid)
        if status == 401:
            self.auth_errors += 1
            raise mit_text(WindhagerWriteError, "anmeldung_abgewiesen", anlage=self.host)
        self.auth_errors = 0
        return status, body

    async def _put_mit_wiederholung(self, url, rumpf: bytes, oid: str) -> tuple[int, str]:
        """Die Versuche von `_put`; nur ein Gateway-Fehler wird wiederholt."""
        frist = aiohttp.ClientTimeout(total=SCHREIB_TIMEOUT, sock_connect=VERBINDUNG_TIMEOUT)
        mehr = {"zaehler": oid} if gnmn_aus_oid(oid) in schreibsperre.NUR_AUFWAERTS else {}
        for versuch in range(SCHREIB_WIEDERHOLUNGEN + 1):
            try:
                async with self._anfrage("PUT", url, data=rumpf, timeout=frist, **mehr) as ret:
                    status = ret.status
                    body = self._decode(await ret.read()) if status >= 400 else ""
            except ZaehlerVeraltet as fehler:
                if versuch:
                    break  # Der vorige Versuch kann gewirkt haben; es bleibt bei dessen Gateway-Fehler.
                raise mit_text(WindhagerWriteError, "zaehler_zu_langsam", oid=oid) from fehler
            except (aiohttp.ClientError, TimeoutError) as fehler:
                raise mit_text(
                    WindhagerWriteError, "schreiben_nicht_erreichbar", oid=oid, anlage=self.host
                ) from fehler
            if status not in GATEWAY_FEHLER or versuch == SCHREIB_WIEDERHOLUNGEN:
                break
            await asyncio.sleep(SCHREIB_WIEDERHOLPAUSE_S * (versuch + 1))
        return status, body

    def _umstellung_sperrt(self, oid: str) -> None:
        """Während der Umstellung des Energy Pilot nimmt dessen Funktion nur `50/59` und `60/5` an."""
        praefix = self.energy_pilot_praefix
        if not self.energy_pilot_umstellung or not praefix:
            return
        rest = str(oid).removeprefix(f"{praefix}/").split("/")
        if str(oid).startswith(f"{praefix}/") and "/".join(rest[:2]) not in FREI_WAEHREND:
            raise mit_text(UmstellungLaeuft, "energy_pilot_schreibsperre")

    async def _stummes_modul_sperrt(self, oid: str) -> None:
        """Ein Modul, das auch jetzt nicht antwortet, nimmt keinen Wert an."""
        if self.modul_stumm(oid):
            await self.fetch_oids([oid])
        if self.modul_stumm(oid):
            name = self.stumme_module.get(knoten_aus_oid(oid), "")
            raise mit_text(WindhagerWriteError, "modul_stumm", modul=name, oid=oid)

    def schreibsperre_grund(self, oid: str) -> str | None:
        """Der Übersetzungsschlüssel, mit dem ein Schreiben auf `oid` abgewiesen wird, sonst `None`."""
        gnmn = gnmn_aus_oid(oid)
        if gnmn not in schreibsperre.GESPERRT:
            return None
        struktur, fct_type, kessel = self._struktur, None, None
        erkannt = self._funktionstypen
        if struktur is not None:
            stand = self._kessel_je_aufbau
            if stand is None or stand[0] is not struktur or stand[1] is not erkannt:
                stand = (struktur, erkannt, schreibsperre.kesselzahl(struktur, erkannt))
                self._kessel_je_aufbau = stand
            kessel = stand[2]
            fct_type = schreibsperre.funktionstyp(struktur, praefix_aus_oid(oid), erkannt)
        return schreibsperre.grund(gnmn, fct_type, kessel)

    def _schreibsperre_pruefen(self, oid: str) -> None:
        """Gesperrte Datenpunkte abweisen; jeder Schreibweg führt hier durch."""
        if schluessel := self.schreibsperre_grund(oid):
            raise mit_text(WindhagerWriteError, schluessel, oid=oid)

    def _zaehler_frisch(self, oid: str) -> bool:
        """Ob der Stand gerade erst gelesen ist; eine angehaltene Instanz zeigt nur eine der Uhren."""
        laufzeit, wanduhr = self._zaehler_gelesen[oid]
        alter = max(time.monotonic() - laufzeit, time.time() - wanduhr)
        return alter <= ZAEHLER_FRISCH_S

    async def _zaehler_lesen(self, oid: str) -> tuple[dict[str, Any], float | None]:
        """Metadaten und Stand eines Gesamtzählers frisch von der Anlage."""
        try:
            self._zaehler_gelesen[oid] = (time.monotonic(), time.time())
            daten, status = await self._datapoint_lesen(oid)
        except (aiohttp.ClientError, CannotConnect) as fehler:
            raise mit_text(WindhagerWriteError, "zaehler_stand_unbekannt", oid=oid) from fehler
        except TimeoutError as fehler:
            raise mit_text(WindhagerWriteError, "zaehler_zu_langsam", oid=oid) from fehler
        m = daten if status == 200 and isinstance(daten, dict) else {}
        stand = endliche_zahl(m.get("value"))
        if stand is not None:
            # Eine früher begonnene Lesung kann darunter liegen und bestätigte sonst eine Rücknahme.
            self._gilt_ab[oid] = self.naechste_folge()
            # Ein älterer Nachtrag, den die Anlage inzwischen führt, wird vorher verbucht.
            self._nachtrag_pruefen(oid, m["value"])
        return m, stand

    async def _zaehler_pruefen(self, oid: str, value, dazu: float | None) -> tuple[float, Any]:
        """Einen Gesamtzähler nur über seinen Stand schreiben; liefert Stand vorher und neuen Wert.

        Stand und Schreibschutz werden frisch gelesen; ein Zuschlag `dazu` kommt auf diesen Stand.
        Der neue Wert trägt die Stellen des Stands; was zwischen zwei Schritten liegt, wird abgewiesen.
        """
        m, stand = await self._zaehler_lesen(oid)
        offen = self._nachtraege.get(oid)
        if oid in self.zurueckgehalten or (offen and offen.ziel < offen.stand):
            raise mit_text(WindhagerWriteError, "nachtrag_ungeklaert")
        if dazu is not None and stand is not None:
            value = schreibsperre.zuschlag(str(m["value"]), dazu)
            if value is None:
                raise mit_text(
                    WindhagerWriteError,
                    "zaehler_schritt",
                    oid=oid,
                    wert=str(dazu),
                    schritt=schreibsperre.schritt(str(m["value"])),
                )
        neu = endliche_zahl(value)
        if stand is None or neu is None:
            raise mit_text(WindhagerWriteError, "zaehler_stand_unbekannt", oid=oid)
        if m.get("writeProt") is not False:
            raise mit_text(WindhagerWriteError, "zaehler_schreibgeschuetzt", oid=oid)
        if neu <= stand:
            raise mit_text(
                WindhagerWriteError, "zaehler_nur_aufwaerts", oid=oid, stand=m["value"], wert=value
            )
        oben = schreibsperre.hoechster_nachtrag(str(m["value"]), endliche_zahl(m.get("maxValue")))
        if oben is not None and neu > oben:
            raise mit_text(
                WindhagerWriteError,
                "zaehler_ueber_hoechstwert",
                oid=oid,
                wert=value,
                max=str(oben),
            )
        gesendet = schreibsperre.im_raster(value, str(m["value"]))
        if gesendet is None:
            raise mit_text(
                WindhagerWriteError,
                "zaehler_schritt",
                oid=oid,
                wert=value,
                schritt=schreibsperre.schritt(str(m["value"])),
            )
        return stand, gesendet

    async def _ruecknahme_pruefen(
        self, oid: str, offener: Callable[[float], tuple[float, float]]
    ) -> tuple[float, str]:
        """Stand jetzt und Stand ohne den Nachtrag; was seither gezählt wurde, bleibt.

        `offener` bekommt den gelesenen Stand und nennt den höchsten bekannten und den Sprung; ist der
        Nachtrag bis dahin zurückgenommen, wirft es.
        """
        m, stand = await self._zaehler_lesen(oid)
        if stand is None:
            raise mit_text(WindhagerWriteError, "zaehler_stand_unbekannt", oid=oid)
        if m.get("writeProt") is not False:
            raise mit_text(WindhagerWriteError, "zaehler_schreibgeschuetzt", oid=oid)
        hoechster, sprung = offener(stand)
        # Darunter hat der Zähler neu begonnen, etwa nach Tausch der Regelung.
        if stand < hoechster:
            raise mit_text(
                WindhagerWriteError,
                "nachtrag_passt_nicht",
                oid=oid,
                stand=m["value"],
                wert=schreibsperre.im_raster(hoechster, str(m["value"])) or hoechster,
            )
        if (ziel := schreibsperre.zuschlag(str(m["value"]), -sprung)) is None:
            raise mit_text(
                WindhagerWriteError,
                "zaehler_schritt",
                oid=oid,
                wert=str(sprung),
                schritt=schreibsperre.schritt(str(m["value"])),
            )
        return stand, ziel

    async def _nachtrag_verbuchen(self, oid: str) -> str | None:
        """Lesen, bis die Anlage den neuen Stand meldet; zurück kommt er, sonst ``None``.

        Verbucht wird, was die Anlage führt. Meldet sie ihn erst später, verbucht ihn jedes Lesen danach.
        """
        for _ in range(NACHFASS_ANZAHL):
            await asyncio.sleep(NACHFASS_INTERVALL)
            try:
                daten, status = await self._datapoint_lesen(oid)
            except (aiohttp.ClientError, CannotConnect, TimeoutError):
                continue
            roh = daten.get("value") if status == 200 and isinstance(daten, dict) else None
            # Hat ein Abruf ihn inzwischen verbucht, fehlt er unter den offenen.
            verbucht = oid not in self._nachtraege and endliche_zahl(roh) is not None
            if self._nachtrag_pruefen(oid, roh) or verbucht:
                self._gelesenes_uebernehmen([(oid, str(roh))], nur_plan=True)
                return str(roh)
        _LOGGER.warning(
            "%s: Die Anlage meldet den Nachtrag auf %s noch nicht; verbucht wird er beim nächsten Lesen",
            self.host,
            oid,
        )
        self.nachholen([oid])
        return None

    def _nachtrag_pruefen(self, oid: str, roh: object) -> bool:
        """Meldet die Anlage den Stand eines offenen Nachtrags, geht sein Sprung einmal an die Zuhörer.

        So hebt jeder Speicher seine Stände, bevor der neue Stand in den Bestand kommt.
        """
        if (offen := self._nachtraege.get(oid)) is None:
            return False
        if (jetzt := endliche_zahl(roh)) is None:
            return False
        zurueck = offen.ziel < offen.stand
        gemeldet = jetzt >= offen.ziel and not (zurueck and jetzt >= offen.stand)
        if not gemeldet and time.monotonic() - offen.begonnen <= NACHTRAG_GILT_S:
            return False
        del self._nachtraege[oid]
        if gemeldet:
            # Ein früher geschriebener Stand läge sonst bis zu seinem Ablauf über dem neuen.
            self._vorgemerkt.pop(oid, None)
            if zurueck:
                # Der kleinere Stand ist gewollt und gilt mit der ersten Lesung.
                self._rueckschritte.add(oid)
        if self.nach_dem_nachtrag is not None and (gemeldet or zurueck):
            # Verbucht wird genau das Geschriebene; was die Anlage dabei zählte, bleibt Zuwachs.
            sprung = round(offen.ziel - offen.stand, 6) if gemeldet else RUECKNAHME_UNGEKLAERT
            self.nach_dem_nachtrag(oid, sprung, str(roh), offen.kontext, offen.spaet)
        return gemeldet

    def ruecknahme_uebernehmen(
        self, oid: str, stand: float, ziel: float, alter_s: float, kontext: Any
    ) -> None:
        """Eine vor dem Neustart begonnene Rücknahme weiter prüfen, bis die Anlage sie meldet."""
        begonnen = time.monotonic() - alter_s
        self._nachtraege.setdefault(oid, GesendeterStand(stand, ziel, begonnen, kontext))

    async def update(self, oid, value, *, dazu: float | None = None):
        """PUT a new value to a datapoint and book it into the shared store.

        `dazu` hebt einen Gesamtzähler um diesen Betrag über den Stand, den die Anlage gerade meldet.
        """
        await self._buchen(oid, self._schreiben_roh(oid, value, dazu=dazu))

    async def _buchen(self, oid: str, schreiben: Awaitable[Any]) -> None:
        """Das Schreiben abwarten und seinen Wert in den Bestand legen."""
        try:
            value = await schreiben
        except WindhagerWriteError as fehler:
            # Ohne Antwort kann der Wert trotzdem stehen; der nächste Durchlauf liest ihn.
            if fehler.translation_key in OHNE_ANTWORT:
                self.nachholen([oid])
            raise
        if value is None:
            return  # Ein Zähler zeigt erst den Stand, den die Anlage meldet.
        self.vormerken(oid, value)
        if self.nach_dem_schreiben is not None:
            self.nach_dem_schreiben(oid, str(value))

    async def _schreiben_roh(self, oid, value, dazu: float | None = None):
        """Sperren prüfen, PUT, Absage übersetzen und den Schreibvorgang merken; ohne Bestand.

        Ein Gesamtzähler meldet danach seinen Sprung; Dienst und Menüansicht schreiben beide hier.
        Zurück kommt der gesendete Wert, bei einem Gesamtzähler der Stand, den die Anlage danach
        meldet, oder ``None``, solange sie ihn nicht meldet.
        """
        self._schreibsperre_pruefen(oid)
        self._umstellung_sperrt(oid)
        await self._stummes_modul_sperrt(oid)
        if gnmn_aus_oid(oid) not in schreibsperre.NUR_AUFWAERTS:
            if dazu is not None:
                raise ValueError(f"dazu only applies to total counters, not {oid}")
            await self._senden(oid, value)
            return value
        async with self._zaehlersperren.setdefault(oid, asyncio.Lock()):
            stand, value = await self._zaehler_pruefen(oid, value, dazu)
            return await self._zaehler_senden(oid, stand, value)

    async def nachtrag_zuruecknehmen(
        self,
        oid: str,
        offener: Callable[[float], tuple[float, float]],
        beginnen: Callable[[float, float], Awaitable[None]],
    ) -> None:
        """Den Sprung eines gespeicherten Nachtrags abziehen, der einzige Weg zu einem kleineren Stand.

        `beginnen` sichert Stand und Ziel vor dem PUT; wirft es, wird nicht geschrieben.
        """
        self._schreibsperre_pruefen(oid)
        self._umstellung_sperrt(oid)
        await self._stummes_modul_sperrt(oid)

        async def schreiben() -> str | None:
            async with self._zaehlersperren.setdefault(oid, asyncio.Lock()):
                stand, ziel = await self._ruecknahme_pruefen(oid, offener)
                await beginnen(stand, float(ziel))
                return await self._zaehler_senden(oid, stand, ziel)

        await self._buchen(oid, schreiben())

    async def _zaehler_senden(self, oid: str, stand: float, value: Any) -> str | None:
        """Einen geprüften Zählerstand schreiben und verbuchen, was die Anlage danach meldet.

        Offen ist er schon vor dem PUT: Ein Abruf kann den neuen Stand vor dessen Antwort lesen.
        """
        frueher = self._nachtraege.get(oid)
        self._nachtraege[oid] = GesendeterStand(
            stand, float(value), time.monotonic(), SCHREIBKONTEXT.get()
        )
        try:
            await self._senden(oid, value)
            if offen := self._nachtraege.get(oid):
                self._nachtraege[oid] = offen._replace(spaet=False)
            return await self._nachtrag_verbuchen(oid)
        except WindhagerWriteError as fehler:
            if fehler.translation_key in OHNE_ANTWORT:
                await self._nachtrag_verbuchen(oid)
            elif frueher is not None:
                self._nachtraege[oid] = frueher
            else:
                self._nachtraege.pop(oid, None)
            raise
        finally:
            # Auch nach einem Abbruch: Was ab jetzt gemeldet wird, belegt das Schreiben nicht mehr sicher.
            if offen := self._nachtraege.get(oid):
                self._nachtraege[oid] = offen._replace(spaet=True)

    async def _senden(self, oid, value) -> None:
        """PUT; eine Absage der Anlage wird zur übersetzten Meldung."""
        rumpf = json.dumps(
            {"OID": oid, "value": str(value)}, separators=(",", ":"), ensure_ascii=False
        )
        url = f"{self.basis}/api/1.0/datapoint"
        status, body = await self._put(url, rumpf.encode(), oid)
        if status >= 400:
            _LOGGER.debug("Schreiben auf %s scheitert mit HTTP %s: %s", oid, status, body)
            schluessel = "schreiben_ohne_antwort" if status >= 500 else "wert_abgelehnt"
            raise mit_text(
                WindhagerWriteError, schluessel, oid=oid, status=status, grund=antwortgrund(body)
            )
        self._schreibvorgang_merken(oid, str(value))
        _LOGGER.debug("Auf %s geschrieben: %s", oid, value)

    def _schreibvorgang_merken(self, oid: str, wert: str) -> None:
        """Die letzten Schreibvorgänge `(Nummer, Zeit, Adresse, Wert, Herkunft)` für den Befund."""
        liste = self.__dict__.setdefault("schreibvorgaenge", deque(maxlen=SCHREIBVORGAENGE_MAX))
        nummer = liste[-1][0] + 1 if liste else 1
        liste.append((nummer, time.monotonic(), oid, wert, SCHREIBHERKUNFT.get()))

    async def nachlesen(self, oid: str) -> str | None:
        """Den Wert so lesen, wie die Anlage ihn führt; eine Vormerkung bleibt außen vor.

        Steht die Adresse im Abruf, geht die Antwort in den Bestand; so liest sie niemand doppelt.
        """
        beginn = self.naechste_folge()
        _, wert = await self._fetch_oid(oid)
        if wert is FEHLGESCHLAGEN:
            return None
        self._gelesenes_uebernehmen([(oid, wert)], nur_plan=True, beginn=beginn)
        return wert

    def _object_url(self, full_oid: str) -> URL:
        """Build the object-endpoint URL.

        Lokal bestätigt: der Endpunkt liest die OID aus dem Query-Parameter
        `OID` (groß) als VOLLSTÄNDIGEN Pfad (z.B. /1/15/0/3/61/0). Slashes
        bleiben im Suchteil unkodiert. Ohne `encoded=True`: Sonst schreibt yarl
        den Rechnernamen nicht um, und die Anmeldung gilt nicht für die Adresse.
        """
        return URL(f"{self.basis}/api/1.0/object?OID={full_oid}")

    async def fetch_object(self, full_oid):
        """GET a structured object (Zeitprogramm) via ?OID=<full_oid>.

        Returns (json_or_None, http_status). Das Gerät liefert hier u.a.
        {"value": [{"weekdays": [...], "switchPoints": [{"time","value"}...]}]}.
        """
        try:
            frist = aiohttp.ClientTimeout(total=LESE_TIMEOUT)
            async with self._anfrage("GET", self._object_url(full_oid), timeout=frist) as ret:
                status = ret.status
                raw = await ret.read()
            try:
                return json.loads(self._decode(raw)), status
            except ValueError:
                return None, status
        except Exception as e:
            _LOGGER.debug("Objekt %s nicht lesbar: %s", full_oid, e)
            return None, 0

    async def write_object(
        self, full_oid, payload: dict, abgelehnt: str = "zeitprogramm_abgelehnt"
    ):
        """PUT a structured object (Zeitprogramm, Name) via ?OID=<full_oid>."""
        try:
            await self._objekt_senden(full_oid, payload, abgelehnt)
        except WindhagerWriteError as fehler:
            # Ohne Antwort kann das Programm trotzdem stehen; der nächste Durchlauf liest es.
            if fehler.translation_key in OHNE_ANTWORT:
                self.programm_nachholen(full_oid)
            raise

    async def _objekt_senden(self, full_oid, payload: dict, abgelehnt: str) -> None:
        """PUT eines Objekts; eine Absage der Anlage wird zur übersetzten Meldung."""
        self._umstellung_sperrt(full_oid)
        await self._stummes_modul_sperrt(full_oid)
        # Umlaute unverändert als UTF-8, wie das Bediengerät sie sendet.
        rumpf = json.dumps(payload, ensure_ascii=False).encode()
        status, body = await self._put(self._object_url(full_oid), rumpf, full_oid)
        if status >= 400:
            _LOGGER.debug(
                "Schreiben auf Objekt %s scheitert mit HTTP %s: %s", full_oid, status, body
            )
            schluessel = "schreiben_ohne_antwort" if status >= 500 else abgelehnt
            raise mit_text(WindhagerWriteError, schluessel, oid=full_oid, status=status)
        _LOGGER.debug("Auf Objekt %s geschrieben: %s", full_oid, payload)

    async def probe(self):
        """Verbindung prüfen: Anlagenstruktur und HTTP-Status zurückgeben.

        Wird vom Einrichtungsdialog benutzt, damit dort zwischen „nicht
        erreichbar" und „Passwort falsch" unterschieden werden kann.
        """
        return await self._get(f"{self.basis}/api/1.0/lookup/1")
