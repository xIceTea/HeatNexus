"""Der Client: Zustand, Aufbau aus den Mixins, Start.

`async_init_basic` liest Struktur und kuratierten Kern unter dem
Einrichtungs-Timeout; `async_init` liest den Rest im Hintergrund. Alles
andere steht in den Modulen daneben.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable, Iterable
import copy
from datetime import datetime
import logging
import time

from .. import geraetetexte
from ..const import (
    DEFAULT_LEVELS,
    DEFAULT_USERNAME,
    ERKENNUNG_MIN_ANTEIL,
    ERKENNUNG_MIN_DATENPUNKTE,
    FETCH_CONCURRENCY,
    POLL_CONCURRENCY,
    STRUKTUR_WARTETAKTE_MAX,
    UPDATE_INTERVAL,
)
from .ableitungen import AbleitungenMixin
from .abruf import AbrufMixin
from .antwortzeit import Messreihe
from .erkennung import ErkennungMixin
from .kennungen import KennungenMixin
from .menues import MenuesMixin
from .metadaten import MetadatenMixin
from .modbus import ModbusMixin
from .modulstille import Modulstille
from .netzwerkvariablen import NetzwerkvariablenMixin
from .stoerspeicher import StoerspeicherMixin
from .systemzeit import SystemzeitMixin
from .transport import GesendeterStand, TransportMixin, wirksamer_port

_LOGGER = logging.getLogger(__name__)


class WindhagerHttpClient(
    TransportMixin,
    MenuesMixin,
    NetzwerkvariablenMixin,
    KennungenMixin,
    ErkennungMixin,
    MetadatenMixin,
    AbleitungenMixin,
    AbrufMixin,
    StoerspeicherMixin,
    SystemzeitMixin,
    ModbusMixin,
):
    """Zugriff auf eine Anlage: Erkennung, Metadaten und zyklischer Abruf."""

    # Solange `True`, stellt HeatNexus den Energy Pilot um; Schreiben auf die Funktion mit
    # `energy_pilot_praefix` lehnt der Client dann ab, außer `50/59` und `60/5`.
    energy_pilot_umstellung: bool = False
    energy_pilot_praefix: str | None = None

    def __init__(
        self,
        host,
        password,
        levels: list | None = None,
        enable_advanced: bool = False,
        writable_advanced: bool = False,
        zeitwerte: bool = False,
        zusatzwerte: list[str] | None = None,
        lon: bool | None = False,
        lon_grundumfang: bool = True,
        username: str | None = None,
        update_interval: int = UPDATE_INTERVAL,
        sprache: str = "de",
        port: int | None = None,
    ) -> None:
        self._zugang_anlegen(host, port, password, username)
        # Abfrageintervall des Coordinators; es begrenzt, wie oft eine träge Poll-Klasse drankommt.
        self.update_interval = int(update_interval or UPDATE_INTERVAL)
        # Welche Bedienebenen überhaupt angelegt werden (Auswahl bei der
        # Einrichtung). Service- und Werksebene gelten als "fortgeschritten":
        # ihre Entities sind nur auf Wunsch aktiv bzw. bedienbar.
        self.levels = list(levels or DEFAULT_LEVELS)
        self.enable_advanced = enable_advanced
        self.writable_advanced = writable_advanced
        # Ob Uhrzeit- und Datumsfelder von sich aus aktiv sind.
        self.zeitwerte = zeitwerte
        # Kennungen der abgeleiteten Werte, die der Nutzer angekreuzt hat.
        self.zusatzwerte = set(zusatzwerte or ())
        # Geschriebene Werte, bis die Anlage sie bestätigt: OID -> (Wert, Zeit).
        self._vorgemerkt: dict[str, tuple[str, float]] = {}
        # Was zur Auswahl stünde, auch das Nichtgewählte; sonst bliebe der Auswahldialog leer.
        self.zusatzkandidaten: list[dict] = []
        self._zusatz_neu: list[dict] = []
        self._zusatz_lauft = False
        # `None` überlässt den Bus der Erkennung (`_bus_entscheiden`); `lon` ist, was gerade gilt.
        self.lon_wahl = lon
        self.lon = bool(lon)
        # Ob im übernommenen Stand Buswerte fehlen und ob `/1` einen LON-Adressraum meldet.
        self.bus_fehlt = self.mit_adressraum = False
        # Der Aufbau der Anlage kommt auch ohne den vollen Adressraum: Pumpe,
        # Mischer und die Kernmesswerte des Erzeugers, und nur dort, wo kein
        # Datenpunkt dieselbe Größe schon führt.
        self.lon_grundumfang = lon_grundumfang
        # In welcher Sprache das Textwerk der Steuerung gelesen wird, und was
        # sie geliefert hat. Vor dem ersten Erkennungslauf ist es leer.
        self.sprache = sprache or "de"
        self._texte = geraetetexte.Texte()
        self.oids: set | None = None
        self.devices: list[dict] = []
        # Modell und Firmwarestand der Steuerung; leer, solange sie den Endpunkt nicht beantwortet hat.
        self.geraeteinfo: dict = {}
        # nodeId -> Werksbezeichnung des Bausteins, aus `nodes`.
        self.werksbezeichnung: dict[str, str] = {}
        # nodeId -> Geräteklasse aus der `programId`, wählt das Modell.
        self.geraeteklasse: dict[str, str] = {}
        # nodeId -> neuronId (Seriennummer des Bausteins). Grundlage aller
        # dauerhaften Kennungen; wird bei der Discovery aus /1 gefüllt.
        self.neuron_by_node: dict[str, str] = {}
        # Metadaten aus den Menü-Ebenen: OID -> vollständiger Datenpunkt.
        # Damit entfällt für diese OIDs die einzelne Metadaten-Abfrage.
        self.menu_meta: dict = {}
        self._abrufplan_anlegen()
        self._objekte_anlegen()
        # Poll-Klasse je OID und Zähler der Abrufdurchläufe. Zusammen sorgen
        # sie dafür, dass träge Werte nicht im 30-Sekunden-Takt gelesen werden.
        self.poll_class: dict[str, str] = {}
        self._tick = 0
        # Was im letzten Durchlauf nicht mehr in die Zeit passte. Es kommt im
        # nächsten zuerst dran, sonst stünden dieselben Werte immer hinten an.
        self._rest: set[str] = set()
        # Datenpunkte, die die Anlage wiederholt ablehnt (404, oder 409 mit unbekannter
        # Kennung). Sie werden nicht wieder angefragt.
        self._abgemeldet: set[str] = set()
        # Ob diese Steuerung eine ganze Menü-Ebene auf einmal liefert; `None` bis zum ersten Versuch.
        self._sammelseite: bool | None = None
        # Je Funktion mit Lücke im Menü die Adressen kurzer Ebenen; `None` heißt die ganze Funktion.
        self._menue_luecken: dict[str, set[str] | None] = {}
        # Ob Einzeladressen über `datapoint` statt `lookup` zu lesen sind; offen bis zur ersten Antwort.
        self._datapoint_statt_lookup: bool | None = None
        self._letzte_werte: dict[str, str | None] = {}
        # Wann jeder Wert zuletzt von der Steuerung kam, in UTC; ein stehen gebliebener Wert ist älter.
        self.gelesen: dict[str, datetime] = {}
        self._letzte_objekte: dict = {}
        self._letzte_meldungen: dict[str, str] = {}
        # Knoten mit Meldung, die in der letzten Antwort aus `/1` fehlten.
        self._knoten_vermisst: set[str] = set()
        self._erkennungslauf_anlegen()
        self._verbindung_anlegen()

    def _zaehlerpruefung_anlegen(self) -> None:
        """Zähler, ihr letzter Stand und die, deren kleinerer Stand noch auf Bestätigung wartet."""
        self._zaehler: set[str] = set()
        self._zaehlerstand: dict[str, float] = {}
        self._rueckschritte: set[str] = set()

    def _objekte_anlegen(self) -> None:
        """Zeitprogramme und Textobjekte des object-Endpunkts."""
        self._zaehlerpruefung_anlegen()
        # Zeitprogramme (typeId 30) werden nicht über lookup, sondern über den
        # object-Endpunkt gelesen. Liste der Programm-Deskriptoren + Flag, ob
        # das Gerät den object-Endpunkt lokal unterstützt (None = noch ungetestet).
        self.time_programs: list[dict] = []
        self._objects_supported: bool | None = None
        # Objekte mit einfachem Textwert (z.B. Modulinfo, Softwarestand).
        # Sie werden wie normale Werte behandelt, nicht als Zeitprogramm.
        self._object_texts: dict = {}
        # Textobjekte als Deskriptoren, dazu die Adressen, die schon einmal
        # über den object-Endpunkt versucht wurden.
        self.objekt_texte: list[dict] = []
        self._objekte_versucht: set[str] = set()
        # Textobjekte, deren letztes Lesen scheiterte; der nächste träge Takt fragt sie erneut.
        self._texte_nachlesen: set[str] = set()
        # Ohne Antwort geschriebene Zeitprogramme; der nächste Durchlauf liest sie.
        self._programme_nachlesen: set[str] = set()
        # Zeitpunkt (monoton), zu dem die Textobjekte zuletzt alle anstanden.
        self._texte_angestanden: float | None = None
        # Laufender langsamer Takt: ungelesene Objekte und die Antworten der gelesenen.
        self._objekte_offen: list[dict] = []
        self._objekte_status: list[int] = []

    def _zugang_anlegen(
        self, host: str, port: int | None, password: str, username: str | None
    ) -> None:
        """Adresse und Anmeldung der Steuerung; ohne Port gilt der im Host, sonst Port 80."""
        self.host = host
        self.port = wirksamer_port(host, port)
        self.password = password
        # „USER" und „Service" liefern dieselben Datenpunkte; die Einrichtung probiert beide.
        self.username = username or DEFAULT_USERNAME

    def _abrufplan_anlegen(self) -> None:
        """Welche Adressen der zyklische Abruf liest und warum."""
        # Folgenummer je Adresse, ab der eine Lesung gilt; eine früher begonnene ist überholt.
        self._folge = 0
        self._gilt_ab: dict[str, int] = {}
        # Statisch immer gepollte OIDs (aktive Entities + Climate).
        self.poll_oids: set = set()
        # Kennungen der in HA abgeschalteten Entitäten; ihre Adressen ruhen, wenn kein interner Leser sie braucht.
        self.abgeschaltet: set[str] = set()
        self._ruhend: set[str] = set()
        # Je Leser eine Funktion: Beschreibungen hinein, Adressen heraus; sie stehen vor dem ersten Abruf im Plan.
        self.interne_leser: tuple[Callable[[list[dict]], Iterable[str]], ...] = ()
        # Eine Entität wurde abgeschaltet; der Plan entsteht beim nächsten Abruf neu.
        self._plan_veraltet = False
        # Profil, mit dem der Plan entstand; None, solange keiner berechnet ist.
        self._plan_profil: str | None = None
        # Zählt jede Änderung am Plan; mit ihm gilt der zwischengespeicherte Plan.
        self._planstand = 0
        # Dazu die Adressen, die der Störspeicher statt eines Abrufs liefert.
        self._plan_zwischenstand: tuple[tuple, frozenset[str], frozenset[str]] | None = None
        # Je Präfix der Funktionstyp und die beschriebenen Adressen ohne Stellwert, aus dem letzten Plan.
        self._funktionstypen: dict[str, int] = {}
        self._messwerte: set[str] = set()
        # Dynamisch angemeldete OIDs, etwa eine vom Nutzer eingeschaltete Service-Entity.
        self._dynamic_oids: set = set()
        # Klassen der Anmeldungen, je Klasse gezählt; getrennt, weil ein neues Einlesen `poll_class` ersetzt.
        self._dynamic_klassen: dict[str, dict[str, int]] = {}
        # Wie viele Entitäten eine dynamisch angemeldete Adresse brauchen.
        self._oid_nutzer: dict[str, int] = {}
        # Ablehnungen in Folge je Adresse, bis `ABLEHNUNGEN_BIS_ABMELDEN` sie abmeldet.
        self._ablehnungen: dict[str, int] = {}
        # Adressen, deren letzte Antwort 404 war; so antwortet die Steuerung auch, wenn das Modul fehlt.
        self._nicht_gefunden: set[str] = set()
        # Module am Bus, von denen seit ihrer letzten Antwort jede Lesung scheiterte.
        self._stille = Modulstille()
        # Werte aus der Zeit vor der Stille; jeder gilt erst nach einer neuen Lesung wieder.
        self._veraltet: set[str] = set()

    def _erkennungslauf_anlegen(self) -> None:
        """Was ein Erkennungslauf über sich selbst festhält."""
        # nodeId -> `programId`: Bauart und Softwarestand des Moduls, an jeder Anlage gleich.
        self.programm_id: dict[str, str] = {}
        # Ist der vollständige Abzug (Menü-Ebenen) bereits gelaufen?
        self._vollstaendig = False
        # Die Geräteliste vor einem laufenden Erkennungslauf; sonst None.
        self._geraete_waehrend_einlesen: list[dict] | None = None
        # Nummer und Anzahl der Geräte, solange das Einlesen von einem zum nächsten geht.
        self.einlesen_geraet: tuple[int, int] | None = None
        # Adressen, zu denen der letzte Lauf keine Metadaten erhielt, weil die Anlage nicht antwortete.
        self._metadaten_luecken: set[str] = set()
        # Je Programm die Läufe in Folge, in denen `lookup` und `object` scheiterten.
        self._programm_gescheitert: dict[str, int] = {}
        # Teile, deren Menüwurzel ohne Antwort blieb und für die kein Einzelweg greift.
        self._wurzel_luecken: set[str] = set()
        # Der letzte Lauf fand zu wenig; der alte Stand gilt, ist aber nicht neu bestätigt.
        self._erkennung_mager = False
        # LON-Adressräume ohne Antwort: Bekanntes bleibt, der Lauf gilt trotzdem als vollständig.
        self._wurzel_ueberbrueckt: set[str] = set()
        # Freie Funktionen aus `/1` mit Namen, dazu jede Menüwurzel ohne Antwort in diesem Lauf.
        self._teilnamen: dict[str, str] = {}
        self._wurzel_ohne_antwort: set[str] = set()
        # Abdruck der freien Funktionen aus `/1`, gegen den der Abruf die Struktur prüft.
        self._struktur: list[str] | None = None
        # Zuletzt gemeldeter abweichender Abdruck und ob die Meldung noch abzuholen ist.
        self._struktur_gemeldet: list[str] | None = None
        self._struktur_geaendert = False
        # Abweichung, die auf ihre Bestätigung im nächsten Takt wartet.
        self._struktur_kandidat: list[str] | None = None
        # Pause nach gescheiterten Läufen, in langsamen Takten: zuletzt gewählt und noch offen.
        self._struktur_pause = 0
        self._struktur_wartetakte = 0

    @property
    def stumme_teile(self) -> list[str]:
        """Freie Funktionen, deren Menüwurzel nicht antwortete und die keinen Datenpunkt ergaben."""
        # Meldungssensoren hängen am Knoten, nicht an einer Adresse; sie zählen nicht als Wert.
        mit_werten = {d.get("device_id") for d in self.devices or () if d.get("oid")}
        return sorted(
            name
            for prefix, name in self._teilnamen.items()
            if prefix in self._wurzel_ohne_antwort
            and self._geraetekennung(prefix) not in mit_werten
        )

    @property
    def erkennung_unvollstaendig(self) -> bool:
        """Sagen, ob der letzte Erkennungslauf Adressen ohne Antwort zurückließ."""
        return bool(self._metadaten_luecken or self._wurzel_luecken or self._erkennung_mager)

    @property
    def magerlauf(self) -> bool:
        """Sagen, ob der letzte Lauf zu wenig fand und der alte Stand stehen blieb."""
        return self._erkennung_mager

    @property
    def einlesen_laeuft(self) -> bool:
        """Sagen, ob gerade ein Erkennungslauf die Geräteliste neu aufbaut."""
        return self._geraete_waehrend_einlesen is not None

    def _verbindung_anlegen(self) -> None:
        """Sitzung, Warteschlangen und Zähler der Anfragen an die Anlage."""
        # Anzahl der Anfragen an die Anlage (für die Startmeldung)
        self.request_count = 0
        # Abfragestatistik: Ohne Zahlen ist jede Optimierung geraten. Gezählt
        # werden alle Anfragen, ihre Gesamtdauer und die Fehlschläge; die
        # Diagnose rechnet daraus Mittelwert und Anfragen je Stunde.
        self.request_seconds = 0.0
        self.queue_seconds = 0.0
        self.request_errors = 0
        # Antworten ab 500 je Status. `request_errors` zählt nur Anfragen ganz ohne Antwort.
        self.fehlantworten: Counter[int] = Counter()
        # Abgewiesene Anfragen in Folge (401/403). Erst wenn es mehrere sind,
        # ist es wirklich das Passwort und nicht ein verbrauchter Nonce.
        self.auth_errors = 0
        self.poll_count = 0
        self.poll_seconds = 0.0
        self.messreihe = Messreihe()
        # Was der letzte Durchlauf gekostet hat – geht in die Diagnose ein.
        self._poll_anfragen = 0
        # Was der letzte Durchlauf in seiner Zeit nicht mehr gelesen hat; Fehlschläge zählen nicht.
        self._ungelesen = 0
        # HTTP-Status der letzten Antwort auf `fetch`.
        self._letzter_status = 0
        # Der letzte Fehler einer einzelnen Lesung und ob ein Teilausfall schon
        # im Protokoll steht.
        self._letzter_lesefehler: Exception | None = None
        self._teilausfall_gemeldet = False
        # Zuletzt gemessene Dauer je gelesenem Wert; bemisst den nächsten Block.
        self._sekunden_je_wert: float | None = None
        # Adressen ohne Antwort im letzten Durchlauf; sie kommen im nächsten zuletzt.
        self._ohne_antwort: set[str] = set()
        # Davon im letzten Durchlauf wirklich gesendet; nur sie zählen für ein stummes Modul.
        self._erfolglos: set[str] = set()
        self.gestartet = time.monotonic()
        self._zaehlersperren: dict[str, asyncio.Lock] = {}
        self._zaehler_gelesen: dict[str, tuple[float, float]] = {}
        # Je Adresse geht ein Schreiben nach dem anderen hinaus, samt Wiederholungen.
        self._schreibfolgen: dict[str, asyncio.Lock] = {}
        self._nachtraege: dict[str, GesendeterStand] = {}
        # Gesamtzähler, deren Wert erst in den Bestand darf, wenn Befund und Sensoren zuhören.
        self.zurueckgehalten: set[str] = set()
        self._session = None
        # Nach `close()` gesetzt: Der Client öffnet dann keine Sitzung mehr.
        self._geschlossen = False
        self._semaphore = asyncio.Semaphore(FETCH_CONCURRENCY)
        # Für das zyklische Abrufen einzelner Werte gilt eine eigene, höhere
        # Grenze: Dort sind die Antworten klein, und die Warteschlange war der
        # Flaschenhals, nicht die Anlage.
        self._poll_semaphore = asyncio.Semaphore(POLL_CONCURRENCY)

    @property
    def erster_abruf(self) -> bool:
        """Sagen, ob der erste Abruf noch aussteht.

        Er ist der größte: Solange kein Wert dasteht, ist jede Poll-Klasse
        fällig – auch die trägen, die sonst nur jeden fünfzehnten Durchlauf
        drankommen. Er braucht deshalb ein größeres Zeitfenster als der Takt
        danach.
        """
        return self._tick == 0

    async def async_init_basic(self) -> None:
        """Grunddaten lesen: Anlagenstruktur und die wichtigsten Datenpunkte.

        Kostet nur wenige Anfragen. Danach sind Geräte und Kernwerte in Home
        Assistant sichtbar; der vollständige Abzug folgt im Hintergrund.
        """
        if self.oids is not None:
            return

        begonnen = time.monotonic()
        self.request_count = 0
        await self._discover(nur_kern=True)
        await self._apply_metadata()
        self._compute_poll_oids()
        self._vollstaendig = False
        _LOGGER.info(
            "%s: Grunddaten gelesen – %d Entitäten, %d Anfragen, %.1f s. "
            "Die Anlage wird im Hintergrund vollständig eingelesen.",
            self.host,
            len(self.devices),
            self.request_count,
            time.monotonic() - begonnen,
        )

    # Was ein Erkennungslauf neu aufbaut. Scheitert er, gilt wieder der Stand davor.
    _ERKENNUNGSSTAND = (
        "devices",
        "oids",
        "menu_meta",
        "poll_oids",
        "_ruhend",
        "poll_class",
        "time_programs",
        "objekt_texte",
        "zusatzkandidaten",
        "_menue_luecken",
        "_texte",
        "_vollstaendig",
        "_struktur",
        "_schaltstand",
        "ohne_behaelter",
        "lon",
        "bus_fehlt",
        "mit_adressraum",
    )

    def _stand_sichern(self) -> dict:
        """Flache Kopie des Erkennungsstands, bevor ein Lauf ihn neu aufbaut."""
        return {name: copy.copy(getattr(self, name)) for name in self._ERKENNUNGSSTAND}

    def _stand_zuruecksetzen(self, stand: dict) -> None:
        """Den gesicherten Erkennungsstand wieder einsetzen."""
        for name, wert in stand.items():
            setattr(self, name, wert)
        self._strukturlauf_gescheitert()

    def _strukturlauf_gescheitert(self) -> None:
        """Der alte Abdruck gilt wieder; die Abweichung meldet sich nach wachsender Pause neu."""
        self._struktur_gemeldet = None
        self._struktur_pause = min(self._struktur_pause * 2 or 1, STRUKTUR_WARTETAKTE_MAX)
        self._struktur_wartetakte = self._struktur_pause

    def _erkennung_zu_mager(self, vorheriger: dict | None) -> bool:
        """Prüfen, ob dieser Lauf deutlich weniger fand als der Stand davor.

        Eine Steuerung, die gerade schwächelt, meldet weniger Datenpunkte;
        dieser Lauf räumte sonst still die halbe Anlage ab. Der alte Stand
        bleibt dann stehen, der nächste Lauf versucht es erneut.
        """
        vorher = len(vorheriger.get("oids") or ()) if vorheriger else 0
        if vorher and vorheriger.get("struktur") not in (None, self._struktur):
            # Fehlt eine Funktion nun in `/1`, fehlen ihre Datenpunkte zu Recht.
            vorher = len(self._noch_vorhanden(vorheriger["oids"], vorheriger["struktur"]))
        if vorher < ERKENNUNG_MIN_DATENPUNKTE:
            return False
        jetzt = len(self.oids or ())
        if jetzt >= vorher * ERKENNUNG_MIN_ANTEIL:
            return False
        _LOGGER.warning(
            "%s meldet nur %d von zuvor %d Datenpunkten – der bekannte Stand bleibt. "
            "Bleibt es dabei, hilft der Dienst heatnexus.rediscover.",
            self.host,
            jetzt,
            vorher,
        )
        return True

    def _stummes_modul_entfallen(self, vorheriger: dict | None) -> bool:
        """Ob in `/1` ein Modul fehlt, das zuletzt nicht antwortete; sein Stand bleibt erhalten.

        Ein ausgebautes Modul entfällt mit dem Dienst `heatnexus.rediscover`; der beginnt ohne alten Stand.
        """
        knoten = {e for e in (vorheriger or {}).get("struktur") or () if "/" not in e}
        fehlend = (knoten - set(self._struktur or ())) & self._stille.offene_knoten()
        if fehlend:
            _LOGGER.info(
                "%s führt Modul %s nicht mehr; es antwortete zuletzt nicht, der bekannte Stand bleibt",
                self.host,
                ", ".join(sorted(fehlend)),
            )
        return bool(fehlend)

    def _noch_vorhanden(self, oids, alter_abdruck: list[str]) -> list[str]:
        """Die Datenpunkte ohne die Knoten und Funktionen, die seit `alter_abdruck` entfielen.

        Funktionen, die `/1` nie nannte, zählen weiter: Sie stammen aus der Suche am Knoten.
        """
        entfallen = set(alter_abdruck) - set(self._struktur or ())
        funktionen = {"/1/" + e.rsplit("/", 1)[0] for e in entfallen if e.count("/") == 2}
        knoten = {f"/1/{e}" for e in entfallen if "/" not in e}
        return [
            oid
            for oid in oids
            if (praefix := self._praefix_aus_oid(oid)) not in funktionen
            and praefix.rsplit("/", 1)[0] not in knoten
        ]

    async def async_init(self, erzwingen: bool = False) -> None:
        """Anlage vollständig einlesen (getrennt vom zyklischen Abruf).

        Mit ``erzwingen`` läuft der Abzug auch dann, wenn bereits ein
        vollständiger Stand vorliegt – so gleicht eine neue Fassung der
        Integration einen aus dem Cache übernommenen Stand ab.
        """
        if self._vollstaendig and not erzwingen:
            return

        begonnen = time.monotonic()
        self.request_count = 0
        self._erkennung_mager = False
        # Der bisherige Stand als Rückfall, solange er vollständig war.
        vorheriger = self.export_discovery() if self._vollstaendig else None
        stand = self._stand_sichern()
        # Der Abruf liefert bis zum Ende des Laufs die bekannte Geräteliste, nicht die halbe.
        self._geraete_waehrend_einlesen = stand["devices"]
        try:
            await self._discover()
            nach_discovery = self.request_count
            await self._apply_metadata()
            self._compute_poll_oids()
        except BaseException:
            self._stand_zuruecksetzen(stand)
            raise
        finally:
            self._geraete_waehrend_einlesen = None
            self.einlesen_geraet = None
        self._vollstaendig = True

        if self._stummes_modul_entfallen(vorheriger) or self._erkennung_zu_mager(vorheriger):
            self._erkennung_mager = True
            self.restore_discovery(vorheriger | {"geraeteinfo": self.geraeteinfo})
            self._strukturlauf_gescheitert()
            return

        if self._objects_supported is False:
            # Eine gespeicherte Absage kann von einer Störung stammen; der nächste Durchlauf entscheidet neu.
            self._objects_supported = None
        self.aufgenommen_geprueft = frozenset(self.aufgenommen)
        _LOGGER.info(
            "%s eingelesen: %d Datenpunkte, %d Entitäten, davon %d aktiv – "
            "%d Anfragen (%d für die Menü-Ebenen), %.1f s",
            self.host,
            len(self.oids),
            len(self.devices),
            len(self.poll_oids),
            self.request_count,
            nach_discovery,
            time.monotonic() - begonnen,
        )
