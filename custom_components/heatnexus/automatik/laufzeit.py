"""Automatik eines Heizkreises zur Laufzeit: Auslöser, Eingänge, Ablauf.

Ausgewertet wird im Takt von fünf Minuten; nur Takte zählen für die Ruhe.
Ereignisse wie Moduswechsel, Lieferbeginn oder Bestätigung lösen einen Lauf außer der Reihe aus.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from dataclasses import replace
from datetime import date, datetime, time, timedelta
import logging
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    EventStateChangedData,
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from ..client.transport import SCHREIBHERKUNFT
from ..const import (
    AUTOMATIK_ABRUF,
    AUTOMATIK_ANMELDUNG,
    DOMAIN,
    FCT_HEIZKREIS_INFINITY,
    SIGNAL_BETRIEBSWAHL_GEWAEHLT,
)
from ..helpers import get_oid_value, modul_stumm
from ..hinweise import hinweis_kennung
from ..registrierung import geraetename
from ..texte import als_daten, woerterbuch
from . import (
    bewertung,
    dynamik,
    eingaben,
    hausmodell,
    korrektur,
    nachladen,
    profile,
    regel,
    regellauf,
    seitenleiste,
    stundenmodus,
    tagesansicht,
)
from .brand import BrandMixin
from .kurvenlauf import KurveMixin
from .messwoche import HAETTE, MesswocheMixin, eingriff_laeuft
from .quellen import QuellenMixin, ortszeit
from .steller import (
    GEPRUEFT,
    OID_BETRIEBSWAHL,
    OID_DAUER,
    OID_TEMPERATUR,
    PROGRAMM_1,
    RAUMSOLL_TOLERANZ,
    SCHONFRIST,
    TOLERANZ_MIN,
    WW_LADUNG,
    Hindernis,
    Stand,
    Steller,
    braucht_bestaetigung,
    gealtert,
    nur_ww_wert,
    passt,
)
from .vorausschau import LERNZEIT, VorausschauMixin
from .vorhaben import BEENDEN, Vorhaben
from .vorhaben import aus_dict as vorhaben_aus_dict

_LOGGER = logging.getLogger(__name__)

TAKT = timedelta(minutes=5)
PROGNOSE_TAKT = timedelta(hours=1)
PROGNOSE_MAX_ALTER = timedelta(hours=6)
# Bleibt die Prognose aus, wird sie in diesem Abstand wieder gefragt, bis eine kommt.
PROGNOSE_WIEDERHOLEN_S = 120
ABWESEND_NACH_MIN = 30
# Ein ausgefallener Fühler meldet in HA seinen letzten Wert weiter; bleibt er so lange gleich, zählt er nicht.
RAUM_VERALTET = timedelta(hours=12)
STUFEN_FRISCH = timedelta(hours=3)
# Ein Messwert steht höchstens so lange für die Zeit davor; das Nachtragen lässt bis zu zwei Stunden offen.
AUSSEN_LUECKE_S = 2 * 3600.0
# Danach sagt der alte Stand ohne Prognose nichts mehr; die Dämpfung beginnt neu.
AUSSEN_VERALTET_S = 24 * 3600.0
FENSTER_DAUER_MIN = 30
PAUSE_BIS_STUNDE = 5
SICHERHEIT_WIEDERHOLEN_S = 60
# So lange dürfen die Räume zu kalt sein, ohne wärmer zu werden, bis ein Hinweis erscheint.
RAUM_KALT_MAX = timedelta(hours=1)
RAUM_ERHOLT_K = 0.2
# So lange wartet eine Rücknahme höchstens auf frische Werte.
NACHLESEN_S = 15
VERLAUF_LAENGE = 64
# So lange wartet die Regel nach dem Start auf den ersten Abruf der Werte in `ABRUF`.
STEUERUNG_WARTEN = timedelta(minutes=10)
MODUS_ARTEN = ("absenkung", "nur_ww", "heizpause")
RAUMANSTIEG_K = 0.1  # Anstieg der Raumtemperatur, ab dem ein Fenster als wieder geschlossen gilt
# Diese Adressen braucht die Automatik, auch wenn keine Entität sie abonniert.
# Heizgrenzen der Steuerung (`3/21`, `3/2`) gehören dazu: an ihnen richtet sich die Regel aus.
# Vorlauf-Ist (Hausmodell), Behaglichkeit und Raumsoll Absenkbetrieb sind Zugaben; auf die beiden letzten
# wartet die Regel, wenn die Steuerung sie führt.
VORLAUF_IST = "/0/2/0"
BEHAGLICHKEIT = "/3/58/0"
ABSENKBETRIEB = "/3/53/0"
ABRUF = tuple(f"/{gnmn}/0" for gnmn in AUTOMATIK_ABRUF)
ZUGABEN = {VORLAUF_IST, BEHAGLICHKEIT, ABSENKBETRIEB}
HEIZGRENZEN = {
    "heizbetrieb": ("/3/21/0", "Heizbetrieb"),
    "absenkbetrieb": ("/3/2/0", "Absenkbetrieb"),
}

SIGNAL_AKTUALISIERT = f"{DOMAIN}_automatik_{{}}"
SIGNAL_SYSTEM = f"{DOMAIN}_automatik_system_{{}}"
EREIGNIS_EMPFEHLUNG = f"{DOMAIN}_automatik_empfehlung"
EMPFEHLUNG_MAX = timedelta(hours=6)
# So lange gilt nach einer Rücknahme der Raumsoll vor dem Eingriff, solange `1/1` noch den geschriebenen zeigt.
SOLL_NACHLAUF = timedelta(minutes=10)


def _als_automatik(
    schreiben: Callable[[str, str], Awaitable[None]],
) -> Callable[[str, str], Awaitable[None]]:
    """Schreibvorgänge der Automatik tragen ihre Herkunft; der Befund zählt sie nicht als Umstellung."""

    async def schreiben_als_automatik(oid: str, wert: str) -> None:
        marke = SCHREIBHERKUNFT.set("automatik")
        try:
            await schreiben(oid, wert)
        finally:
            SCHREIBHERKUNFT.reset(marke)

    return schreiben_als_automatik


def _messwert(zustand: Any) -> Any:
    """Was sich bei einem lebendigen Fühler ändert: der Zustand oder die Ist-Temperatur."""
    merkmal = eingaben.messmerkmal(zustand.entity_id)
    return zustand.attributes.get(merkmal) if merkmal else zustand.state


def _ganzzahl(wert: float | None) -> int | None:
    return None if wert is None else int(wert)


def _kommazahl(wert: Any) -> float | None:
    """Eine Zahl aus dem Store; Unlesbares ergibt nichts."""
    if isinstance(wert, bool) or not isinstance(wert, int | float):
        return None
    return float(wert)


def _tageswerte(roh: Any) -> dict[str, float]:
    """Minuten je Tag aus dem Store; Unlesbares entfällt."""
    if not isinstance(roh, dict):
        return {}
    return {str(k): w for k, v in roh.items() if (w := _kommazahl(v)) is not None}


def naechster_morgen(jetzt: datetime) -> datetime:
    """Das nächste 05:00 nach `jetzt`; so lange hält eine Pause."""
    ziel = jetzt.replace(hour=PAUSE_BIS_STUNDE, minute=0, second=0, microsecond=0)
    return ziel if ziel > jetzt else ziel + timedelta(days=1)


def _gueltige_empfehlung(wert: Any) -> dict[str, Any] | None:
    """Eine gespeicherte Empfehlung gilt nur vollständig und mit lesbarer Zeit."""
    if not isinstance(wert, dict) or not isinstance(wert.get("begruendung"), str):
        return None
    try:
        regel.Zustand(wert["zustand"])
        seit = datetime.fromisoformat(wert["seit"])
    except (KeyError, TypeError, ValueError):
        return None
    return wert if seit.tzinfo is not None else None


def _gueltig_verworfen(wert: Any) -> dict[str, Any]:
    """Verworfene Zustände eines Tages; alles Unlesbare zählt als nichts verworfen."""
    if not isinstance(wert, dict) or not isinstance(wert.get("tag"), str):
        return {}
    zustaende = wert.get("zustaende")
    if not isinstance(zustaende, list) or not all(isinstance(z, str) for z in zustaende):
        return {}
    return {"tag": wert["tag"], "zustaende": zustaende}


def _verlauf_laden(roh: Any) -> dict[str, Any]:
    """Der gespeicherte Tagesverlauf; Fremdes ergibt einen leeren."""
    verlauf = roh if isinstance(roh, dict) else {}
    return {"datum": str(verlauf.get("datum") or ""), "stunden": dict(verlauf.get("stunden") or {})}


class Laufzeit(QuellenMixin, VorausschauMixin, KurveMixin, MesswocheMixin, BrandMixin):
    """Die Automatik eines Heizkreises."""

    # Was die Automatik vorschlägt, solange sie nicht selbst schreibt.
    empfehlung: dict[str, Any] | None

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: Any,
        beschreibung: dict[str, Any],
        konfig: dict[str, Any],
        zustand: dict[str, Any] | None,
        speichern: Callable[[], None],
        entry_id: str,
        prognose: Callable[[str, str], Awaitable[list[dict[str, Any]] | None]],
        speichern_ruhig: Callable[[], None] | None = None,
        prognose_gesichert: Callable[[str, str], tuple[datetime, list[dict[str, Any]]] | None]
        | None = None,
        speichern_sofort: Callable[[], None] | None = None,
    ) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.entry_id = entry_id
        self.device_id: str = beschreibung["device_id"]
        self.prefix: str = beschreibung.get("prefix", "")
        self.infinity = beschreibung.get("fct_type") == FCT_HEIZKREIS_INFINITY
        # Die Steuerung meldet Umlaute mitunter als Ersatzzeichen; das Gerät trägt den gepflegten Namen.
        self._rohname: str = beschreibung.get("device_name") or self.device_id
        self.konfig = konfig
        self._speichern = speichern
        # Ohne neuen Zustand genügt ein seltener Schreibvorgang; der Verlauf ist kein Notfall.
        self._speichern_ruhig = speichern_ruhig or speichern
        self._speichern_sofort = speichern_sofort or speichern
        self._gespeichert: tuple[Any, ...] | None = None
        self._nur_ww_gesichert = False
        self._prognose_quelle = prognose
        self._prognose_gesichert = prognose_gesichert or (lambda _wetter, _art: None)
        z = zustand or {}
        self.gedaechtnis = regel.gedaechtnis_aus_dict(z.get("gedaechtnis"))
        # Eine Rücknahme ist gescheitert; der Eingriff im Gedächtnis steht noch an der Steuerung.
        self.ruecknahme_offen = z.get("ruecknahme_offen") is True
        self.steller = Steller(
            self.prefix,
            beschreibung.get("preset_allowed") or [],
            self._schreiben,
            Stand.aus_dict(z.get("stand")),
        )
        self._stufen_laden(z)
        # Tag und AT der letzten Stunde davor; `verlauf` hält nur den laufenden Tag.
        self._at_vor_mitternacht: tuple[str, float | None] = ("", None)
        self.pausiert_bis = ortszeit(z.get("pausiert_bis"))
        self.beobachtet_seit = ortszeit(z.get("beobachtet_seit")) or dt_util.now()
        # Ohne Vorgeschichte gilt der Start als letzte Anforderung; das verzögert nur Warmwasser.
        self.anforderung_zuletzt = ortszeit(z.get("anforderung_zuletzt")) or dt_util.now()
        self.pv_tage = _tageswerte(z.get("pv_tage"))
        try:
            self.zustand = regel.Zustand(z.get("zustand") or regel.Zustand.PROGRAMM)
        except ValueError:
            self.zustand = regel.Zustand.PROGRAMM
        self.begruendung = str(z.get("begruendung") or "")
        # Was die Steuerung nicht angenommen hat; der Zustand ist so lange nur geplant.
        self.vorhaben: Vorhaben | None = vorhaben_aus_dict(z.get("vorhaben"))
        self._grenzen_laden(z)
        self.temperatur = korrektur.Temperaturkorrektur(z.get("temperatur"))
        self.pv = korrektur.Pvkorrektur(z.get("pv"))
        self.verlauf: dict[str, Any] = _verlauf_laden(z.get("verlauf"))
        self._fluechtiges_vorbereiten()
        self._ablauf_vorbereiten()
        self._laeufe_laden(z)
        self._offenes_laden(z)
        self._kurve_laden(z)
        self._messwoche_laden(z)

    def _fluechtiges_vorbereiten(self) -> None:
        """Was nur im Speicher lebt: Lage, Prognose, Fenster, Abwesenheit, fehlende Daten."""
        self.lage: regel.Lage | None = None
        # Warum die eigene Vorgabe nach einem Handeingriff noch an der Steuerung läuft.
        self._ende_offen: Hindernis | None = None
        self.stumm = self._ausgefallen()
        self.stunden: list[dict[str, Any]] = []
        self._tage: list[tuple[date, float | None, float | None]] = []
        self._sonnenzeiten = {}
        self._prognose_zeit: datetime | None = None
        self._prognose_versuch: Callable[[], None] | None = None
        self._prognose_fehlt_seit: datetime | None = None
        self._verlauf: deque[tuple[float, float]] = deque(maxlen=VERLAUF_LAENGE)
        self._fenster_bis: datetime | None = None
        self._fenster_offen_seit: dict[str, datetime] = {}
        self._weg_seit: datetime | None = None
        self._daten_fehlen_seit: datetime | None = None
        self._kreis_aus_seit: datetime | None = None
        self._raeume_fehlen_seit: datetime | None = None
        # Restzeit `2/10` und seit wann sie so dasteht; sie zählt minütlich herunter.
        self._restzeit: tuple[float | None, datetime | None] = (None, None)
        # Letzter Abruf seit dem Start; der Bestand davor kann aus dem Lesespeicher stammen.
        self._abgerufen: datetime | None = None
        # Seit wann gespeicherte Zeiten in der Zukunft liegen; bis zum Abgleich mit der Steuerung.
        self._uhr_offen: datetime | None = None
        self._nachladen: Any = None
        # Raumfühler, deren Wert laut Verlauf eingefroren ist; ein neuer Wert löst sie.
        self.eingefroren: set[str] = set()
        self._gestartet = dt_util.now()
        self._wartet = False
        # Ruhe der Automatik: was gerade gezählt wird; nach einem Neustart beginnt die Zählung neu.
        self.stabil = dynamik.Verlauf()
        self.anstehend: dynamik.Anstehend | None = None
        self._takt_offen = False
        self._empfehlung_weg = 0
        self.regellauf = regellauf.Regellauf()
        self.bewertungen: tuple[bewertung.Bewertung, ...] = ()

    def _laeufe_laden(self, z: dict[str, Any]) -> None:
        """Wie lange Vorrangquellen lieferten und Sonnentag oder nur Warmwasser heute galten."""
        self.vorrang = eingaben.lauf_aus_dict(z.get("vorrang"))
        self.vorrang_verlauf = _tageswerte(z.get("vorrang_verlauf"))
        # Während Home Assistant aus war, hat niemand die Quelle gesehen; der Stillstand zählt nicht.
        if self.vorrang.seit is not None:
            gesehen = self.vorrang_verlauf.get(self.vorrang.datum, self.vorrang.minuten)
            self.vorrang = eingaben.Lauf(self.vorrang.datum, gesehen)
        modus = z.get("modus_lauf")
        self.modus_lauf = (
            {art: eingaben.lauf_aus_dict(modus.get(art)) for art in MODUS_ARTEN}
            if isinstance(modus, dict)
            else self._lauf_aus_protokoll(dt_util.now())
        )
        # Eine Absenkung endet an der Steuerung von selbst, auch während Home Assistant aus war.
        bis = self.gedaechtnis.absenkung_bis
        if bis is not None and bis <= dt_util.now():
            for art in ("absenkung", "heizpause"):
                if (lauf := self.modus_lauf[art]).seit is not None:
                    beendet = eingaben.lauf_fortschreiben(lauf, dt_util.as_local(bis), False)
                    self.modus_lauf[art] = beendet

    # --- Eigenschaften -------------------------------------------------------
    @property
    def werte(self) -> profile.Werte:
        return profile.werte(
            self.konfig["profil"], self.konfig.get("eigene"), self.konfig["ausrichtung"]
        )

    @property
    def prognose_frisch(self) -> bool:
        """Ob die Wetterprognose jünger als sechs Stunden ist."""
        zeit = self._prognose_zeit
        return zeit is not None and dt_util.now() - zeit <= PROGNOSE_MAX_ALTER

    @property
    def aktiv(self) -> bool:
        return bool(self.konfig.get("aktiv"))

    @property
    def beobachten(self) -> bool:
        """Im Modus „Beobachten“ und in den Rechenwochen der Messung geht nichts an die Steuerung."""
        return self.konfig.get("modus") == "beobachten" or self.messblock == HAETTE

    @property
    def bezeichnung(self) -> str:
        """„Anlage · Heizkreis“; zwei Anlagen führen oft gleichnamige Heizkreise."""
        anlage = getattr(self.coordinator, "label", None)
        return f"{anlage} · {self.name}" if anlage else self.name

    @property
    def empfehlen(self) -> bool:
        """Eingriffe, die weniger heizen, warten auf eine Bestätigung."""
        return self.konfig.get("modus") == "empfehlen"

    def als_dict(self) -> dict[str, Any]:
        """Was im Store bleibt."""
        return {
            "gedaechtnis": regel.gedaechtnis_als_dict(self.gedaechtnis),
            "stand": self.steller.stand.als_dict(),
            "ruecknahme_offen": self.ruecknahme_offen,
            # Wohin eine Rücknahme schreibt, wenn der Eintrag ohne laufende Verbindung entfernt wird.
            "host": getattr(self.coordinator, "host", None),
            "prefix": self.prefix,
            "stufen": list(self.stufen) if self.stufen else None,
            "stufen_zeit": self.stufen_zeit.isoformat() if self.stufen_zeit else None,
            "stufen_start": self.stufen_start.isoformat() if self.stufen_start else None,
            "pausiert_bis": self.pausiert_bis.isoformat() if self.pausiert_bis else None,
            "beobachtet_seit": self.beobachtet_seit.isoformat(),
            "anforderung_zuletzt": self.anforderung_zuletzt.isoformat(),
            "pv_tage": self.pv_tage,
            "temperatur": self.temperatur.als_dict(),
            "pv": self.pv.als_dict(),
            "verlauf": self.verlauf,
            "vorrang": eingaben.lauf_als_dict(self.vorrang),
            "vorrang_verlauf": dict(self.vorrang_verlauf),
            "modus_lauf": {
                art: eingaben.lauf_als_dict(lauf) for art, lauf in self.modus_lauf.items()
            },
            "zustand": self.zustand.value,
            "begruendung": self.begruendung,
            "vorhaben": self.vorhaben.als_dict() if self.vorhaben else None,
            "grenze_steuerung": self.grenze_zuletzt,
            "grenze_absenk": self.absenk_zuletzt,
            "absenkbetrieb": self.absenkbetrieb_zuletzt,
            "empfehlung": self.empfehlung,
            "verworfen": self.verworfen,
            "hausmodell": hausmodell.als_dict(self.hausmodell) if self.hausmodell else None,
            "hausmodell_tag": self._fehler_tag,
            "hausmodell_gelernt": self._modell_gelernt,
            "heizkurve": self.kurve_als_dict(),
            "messblock": self.messblock,
        }

    # --- Lebenszyklus --------------------------------------------------------
    def _ablauf_vorbereiten(self) -> None:
        """Ein Lauf zur Zeit; Schreiben von Hand und Rücknahme warten auf dieselbe Sperre."""
        self._sperre = asyncio.Lock()
        self._vorgemerkt = False
        self._gestoppt = False
        self._beendet = False
        self._laufend: asyncio.Task[Any] | None = None
        self._aufgaben: set[asyncio.Task[Any]] = set()
        self._angemeldet = False
        self._abmelden: list[Callable[[], None]] = []
        self._wiederholung: Callable[[], None] | None = None
        self._fehlschlaege = 0
        # Seit wann die Räume zu kalt sind und ihr tiefster Wert seitdem.
        self._kalt: tuple[datetime, float] | None = None
        self._erzwingen = False
        # Ein Neustart der Laufzeit (jede Einstellung) lernt und trägt nur einmal am Tag nach.
        self._gelernt_am: date | None = None
        self._nachgetragen_am: date | None = None
        # Der erste Lauf nach dem Laden aus dem Store; ein Neustart mit neuen Einstellungen zählt nicht.
        self._erster_lauf = True

    def _eintragsaufgabe(
        self, ablauf: Coroutine[Any, Any, Any], name: str, hintergrund: bool = False
    ) -> asyncio.Task[Any]:
        """Eine Aufgabe am Konfigurationseintrag: Beim Entladen bricht HA sie ab oder wartet sie ab."""
        entry = self.hass.config_entries.async_get_entry(self.entry_id)
        if entry is None:  # ohne Eintrag in der Registry, etwa in Tests
            if hintergrund:
                return self.hass.async_create_background_task(ablauf, name)
            return self.hass.async_create_task(ablauf, name)
        if hintergrund:
            return entry.async_create_background_task(self.hass, ablauf, name)
        return entry.async_create_task(self.hass, ablauf, name)

    def _aufgabe(self, ablauf: Coroutine[Any, Any, Any], hintergrund: bool = False) -> None:
        """Eine Aufgabe, die `stoppen` abbricht; ein laufender Lauf endet vorher regulär."""
        name = f"heatnexus_automatik_{self.device_id}"
        aufgabe = self._eintragsaufgabe(ablauf, name, hintergrund)
        self._aufgaben.add(aufgabe)
        aufgabe.add_done_callback(self._aufgaben.discard)

    async def starten(self, *, im_hintergrund: bool = False) -> None:
        """Auslöser anmelden, Prognose holen, einmal auswerten.

        `im_hintergrund` lässt Prognose und ersten Lauf nach dem Start folgen; das Setup wartet nicht.
        """
        self._gestoppt = False
        if self.aktiv and self.konfig["modus"] == "schalten":
            self.ruecknahme_erledigt()
        self._sonnenzeiten.clear()
        self._gestartet = dt_util.now()
        self._ausloeser_anmelden()
        if im_hintergrund:
            self._aufgabe(self._anlaufen(), hintergrund=True)
        else:
            await self._prognose_takt(self._gestartet)
            await self.auswerten()
        # Beim Warten auf Prognose und Lauf kann das Entladen dazwischenkommen.
        if not self._gestoppt:
            self._nebenlaeufe_starten(self._gestartet.date())

    def _nebenlaeufe_starten(self, heute: date) -> None:
        """Nachtragen und Hausmodell; was heute schon lief oder noch läuft, bleibt."""
        if self._nachgetragen_am != heute:
            self._nachgetragen_am = heute
            self._nachladen = self._eintragsaufgabe(
                nachladen.heute_nachtragen(self.hass, self),
                f"heatnexus_automatik_{self.device_id}",
                hintergrund=True,
            )
        if self._gelernt_am != heute and not self.heute_gelernt(heute):
            self._lernen_starten()
        else:
            self._abmelden.append(
                async_track_time_change(self.hass, self._hausmodell_takt, **LERNZEIT)
            )

    def _lernen_anstossen(self) -> None:
        self._gelernt_am = dt_util.now().date()
        super()._lernen_anstossen()

    def modell_neu_lernen(self) -> None:
        """Das Hausmodell verwerfen und sofort neu lernen; ein laufender Lernlauf endet vorher."""
        self._lernen_beenden()
        self.hausmodell_neu(sofort=not self._beendet)

    def _ausloeser_anmelden(self) -> None:
        client = self.coordinator.client
        if not self._angemeldet:
            for gnmn, klasse in AUTOMATIK_ANMELDUNG.items():
                client.register_poll_oid(f"{self.prefix}/{gnmn}/0", klasse)
            self._angemeldet = True
        k = self.konfig
        quellen = [*k["raeume"], *k["personen"], *k["fenster"], *k["vorrang"]]
        quellen += [e for e in (k.get("pv"), k.get("pv_ist"), k.get("aussen")) if e]
        self._abmelden.append(async_track_state_change_event(self.hass, quellen, self._ereignis))
        self._abmelden.append(self.coordinator.async_add_listener(self._merken))
        self._abmelden.append(async_track_time_interval(self.hass, self._takt, TAKT))
        self._abmelden.append(
            async_track_time_change(self.hass, self._stundentakt, minute=0, second=5)
        )
        self._abmelden.append(
            async_track_time_interval(self.hass, self._prognose_takt, PROGNOSE_TAKT)
        )
        self._abmelden.append(self._prognose_versuch_abbrechen)

    async def _anlaufen(self) -> None:
        """Erste Prognose und erster Lauf; die gesicherte Prognose gilt, bis eine neue kommt."""
        try:
            self._prognose_wiederherstellen()
            await self._prognose_takt(dt_util.now())
            await self.auswerten()
        except Exception:  # der Takt versucht es wieder; das Setup bleibt davon unberührt
            _LOGGER.exception("Automatik %s: Erster Lauf nach dem Start gescheitert", self.name)

    def aussetzen(self) -> None:
        """Auslöser abmelden; danach beginnt kein Lauf mehr, ein laufender endet regulär."""
        self._gestoppt = True
        for abmelden in self._abmelden:
            abmelden()
        self._abmelden.clear()
        if self._wiederholung:
            self._wiederholung()
            self._wiederholung = None
        for aufgabe in list(self._aufgaben):
            if aufgabe is not self._laufend:
                aufgabe.cancel()

    async def abwarten(self) -> None:
        """Warten, bis ein laufender Lauf, eine Rücknahme oder ein Schreiben von Hand fertig ist."""
        async with self._sperre:
            pass

    def stoppen(self) -> None:
        """Endgültig anhalten: Auslöser abmelden und die Arbeit im Hintergrund abbrechen."""
        self._beendet = True
        self.aussetzen()
        if self._nachladen is not None and not self._nachladen.done():
            self._nachladen.cancel()
        self._nachgetragen_am = None
        self._lernen_beenden()
        self._gelernt_am = None
        self._kurve_abmelden()
        self._brand_abmelden()
        ir.async_delete_issue(self.hass, DOMAIN, self.prognose_kennung)
        if self._angemeldet:
            client = self.coordinator.client
            for gnmn, klasse in AUTOMATIK_ANMELDUNG.items():
                client.unregister_poll_oid(f"{self.prefix}/{gnmn}/0", klasse)
            self._angemeldet = False

    async def neu_starten(self, konfig: dict[str, Any]) -> None:
        """Mit geänderten Einstellungen weiterlaufen; Zustand, Nachtragen und Lernen bleiben."""
        self.aussetzen()
        ir.async_delete_issue(self.hass, DOMAIN, self.prognose_kennung)
        await self.abwarten()
        self.konfig = konfig
        # Ein entfernter Kontakt beginnt mit neuer Wartezeit, wenn er später wieder dazukommt.
        seit = self._fenster_offen_seit
        self._fenster_offen_seit = {k: t for k, t in seit.items() if k in konfig["fenster"]}
        # Entlädt der Eintrag, während umgestellt wird, läuft diese Laufzeit nicht wieder an.
        if not self._beendet:
            await self.starten()

    def _heizkreis_gelesen(self) -> datetime | None:
        """Wann alles zuletzt gelesen wurde, was einen Handeingriff zeigt.

        Schweigt nur der Heizkreis, gelingt der Abruf trotzdem; seine Werte sind dann alt.
        """
        gesamt, client = self.coordinator.gelesen_um, self.coordinator.client
        gelesen, plan = getattr(client, "gelesen", {}), getattr(client, "abrufplan", ())
        oids = (f"{self.prefix}{adresse}" for adresse in GEPRUEFT)
        zeiten = [gelesen[oid] for oid in oids if oid in plan and oid in gelesen]
        return min([gesamt, *zeiten]) if gesamt is not None else None

    # --- Auslöser ------------------------------------------------------------
    @callback
    def _merken(self, *_: Any) -> None:
        # Auch ein gescheiterter Abruf oder ein eigenes Schreiben weckt hier; frisch gelesen ist dann nichts.
        self._abgerufen = self._heizkreis_gelesen()
        stumm = self._ausgefallen()
        if stumm != self.stumm:
            self.stumm = stumm
            async_dispatcher_send(self.hass, SIGNAL_AKTUALISIERT.format(self.device_id))
        # Nur ein neuer Wert ist ein frisch gelesener; Nachlesen anderer Adressen weckt hier auch.
        if (rest := self._wert(OID_DAUER)) != self._restzeit[0]:
            self._restzeit = (rest, dt_util.now())
        if self._wartet and not self._steuerung_fehlt(dt_util.now()):
            self._wartet = False
            self._aufgabe(self.auswerten())

    @callback
    def _ereignis(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data.get("entity_id")
        alt, neu = event.data.get("old_state"), event.data.get("new_state")
        veraendert = alt is None or neu is None or _messwert(alt) != _messwert(neu)
        if veraendert and alt is not None and neu is not None:
            self.eingefroren.discard(entity_id)
        if neu is not None and neu.attributes.get("hvac_action") == "heating":
            self.anforderung_zuletzt = dt_util.now()
        if veraendert and entity_id in self.konfig["raeume"]:
            self._raum_verfolgen()
        if entity_id in self.konfig["vorrang"]:
            self._vorrang_fortschreiben(dt_util.now())
            beginnt = neu is not None and neu.state == "on" and (alt is None or alt.state != "on")
            if beginnt:
                self._lieferbeginn()

    async def _takt(self, _jetzt: datetime) -> None:
        # Jeder Takt zählt; auch ohne neuen Messwert öffnet sich etwa das Fenster ab Sonnenaufgang.
        await self.auswerten(takt=True)

    async def _prognose_takt(self, _jetzt: datetime) -> None:
        """Die Prognose holen; ohne Antwort bald noch einmal, bis eine kommt."""
        geliefert = await self._prognose_holen()
        beendet = self._gestoppt or not self.aktiv
        if geliefert or beendet or self._prognose_versuch is not None:
            return
        self._prognose_versuch = async_call_later(
            self.hass, PROGNOSE_WIEDERHOLEN_S, self._prognose_nochmal
        )

    async def _prognose_nochmal(self, jetzt: datetime) -> None:
        self._prognose_versuch = None
        await self._prognose_takt(jetzt)

    def _prognose_versuch_abbrechen(self) -> None:
        if self._prognose_versuch is not None:
            self._prognose_versuch()
            self._prognose_versuch = None

    # --- Ablauf --------------------------------------------------------------
    async def auswerten(self, takt: bool = False) -> None:
        """Ein Lauf der Regel; läuft nie doppelt.

        Kommt ein Anlass während eines Laufs, folgt ein weiterer; ein Takt bleibt vorgemerkt.
        """
        if self._gestoppt:
            return
        self._takt_offen |= takt
        if self._vorgemerkt:
            return
        self._vorgemerkt = True
        try:
            await self._sperre.acquire()
        except asyncio.CancelledError:
            self._vorgemerkt = False
            raise
        try:
            self._vorgemerkt = False
            self._laufend = asyncio.current_task()
            if not self._gestoppt:
                await self._auswerten()
        finally:
            self._laufend = None
            self._sperre.release()

    def _uhr_abgleichen(self, jetzt: datetime) -> None:
        """Ging die Uhr beim Speichern vor, wären Handeingriff und Rückkehr sonst bis dorthin gesperrt."""
        self.steller.uhr_abgleichen(jetzt)
        if regel.haelt(self.gedaechtnis.saison_seit, jetzt):
            self.gedaechtnis = replace(self.gedaechtnis, saison_seit=jetzt)
        if regel.haelt(self._abgerufen, jetzt):
            self._abgerufen = None
        if regel.haelt(self._kreis_aus_seit, jetzt):
            self._kreis_aus_seit = None
        morgen = naechster_morgen(jetzt)
        voraus = (
            self._kurve_uhr_abgleichen(jetzt) != self.kurve
            or regel.haelt(self.gedaechtnis.absenkung_von, jetzt)
            or regel.haelt(self.anforderung_zuletzt, jetzt)
            or regel.haelt(self.pausiert_bis, morgen)
        )
        if voraus and (self._uhr_offen is None or regel.haelt(self._uhr_offen, jetzt)):
            self._uhr_offen = jetzt
        # Geht die Uhr nur nach dem Start noch nach, stimmen die gespeicherten Zeiten gleich wieder.
        if self._uhr_offen is None or regel.dauer(self._uhr_offen, jetzt) < SCHONFRIST:
            return
        self.kurve = self._kurve_uhr_abgleichen(jetzt)
        self.anforderung_zuletzt = regel.hoechstens(self.anforderung_zuletzt, jetzt)
        self.pausiert_bis = regel.hoechstens(self.pausiert_bis, morgen)
        if self._vorgabe_nachstellen(jetzt):
            self._uhr_offen = None

    def _vorgabe_nachstellen(self, jetzt: datetime) -> bool:
        """Die eigene Vorgabe an die Restzeit `2/10` anpassen; falsch, solange kein frischer Abruf vorliegt.

        Um so viel, wie die Steuerung früher fertig ist, ging die Uhr beim Schreiben vor.
        """
        g = self.gedaechtnis
        if g.absenkung_von is None or g.absenkung_bis is None:
            return True
        if self.beobachten:
            voraus = regel.dauer(jetzt, g.absenkung_von)
        else:
            rest = self._restzeit_jetzt(jetzt)
            frisch = (
                self._abgerufen is not None
                and self._uhr_offen is not None
                and regel.dauer(self._uhr_offen, self._abgerufen) >= SCHONFRIST
            )
            if rest is None or not frisch or self._ww_laedt():
                return False
            voraus = regel.dauer(jetzt, g.absenkung_bis) - timedelta(minutes=rest)
        if voraus <= timedelta(minutes=TOLERANZ_MIN):
            return True
        minuten = voraus / timedelta(minutes=1)
        von = regel.nach_minuten(g.absenkung_von, -minuten)
        self.gedaechtnis = replace(
            g,
            absenkung_von=regel.hoechstens(von, jetzt),
            absenkung_bis=regel.nach_minuten(g.absenkung_bis, -minuten),
            # Sonnenuntergang und Vorhersage hängen am Tag, nicht an der Uhr beim Schreiben.
            absenkung_ziel=g.absenkung_ziel and g.absenkung_ziel - timedelta(days=voraus.days),
        )
        return True

    async def _auswerten(self) -> None:
        bestaetigung = self._bestaetigung()
        takt, self._takt_offen = self._takt_offen, False
        jetzt = dt_util.now()
        self._uhr_abgleichen(jetzt)
        self._daempfen(jetzt)
        self._lernen(jetzt)
        self._vorrang_fortschreiben(jetzt)
        self._ablauf_merken(jetzt)
        lage = self._lage(jetzt)
        self.lage = lage
        if not self.aktiv:
            self.empfehlung = None
            # `3/50` läuft an der Steuerung nicht ab; ohne Automatik bliebe der Heizkreis aus.
            # Die Vorgabe der Heizkurve endet ebenso sofort, nicht erst am Schaltpunkt.
            g = self.gedaechtnis
            kurve = g.absenkung_art == regel.KURVE and regel.absenkung_laeuft(g, jetzt)
            offen = self.ruecknahme_offen or g.saison == regel.NUR_WW or kurve
            if offen and not self._steuerung_fehlt(jetzt):
                await self._ruecknahme_nachholen(jetzt)
            # Ohne Automatik gibt es keinen Block der Messung; das Archiv vermerkt keinen.
            self.messblock = None
            self._setzen(regel.Zustand.AUS, "Automatik ausgeschaltet.")
            return
        self._wartet = self._steuerung_fehlt(jetzt)
        if self._wartet:
            self._warten(bestaetigung, takt)
            return
        if self.ruecknahme_offen and self.konfig["modus"] != "schalten":
            await self._ohne_regel_zuruecknehmen(jetzt)
            return
        if lage.stumm:
            # Zugestimmt wird einem Eingriff nach frischen Werten; so lange bleibt die Empfehlung offen.
            self._bestaetigt_offen |= bestaetigung
            bestaetigung = False
        await self._messwoche_wechseln(jetzt)
        geprueft = await self._handeingriff_pruefen(lage, jetzt)
        if geprueft is None:
            # Der nächste Abruf weckt den Lauf wieder.
            self._wartet = True
            self._warten(bestaetigung, takt)
            return
        lage = geprueft
        kandidat = self._kandidat(lage, bestaetigung)
        bestaetigt = self._bestaetigt(bestaetigung, kandidat)
        kandidat = self._ende_statt_folge(kandidat, jetzt, bestaetigt)
        halten_vorher = self.stabil.halten_bis
        sofort = bestaetigt or self._rueckkehr_nach_dem_start(kandidat)
        entscheidung = self._stabilisieren(kandidat, lage, takt, sofort)
        entscheidung = self._ohne_verworfenes(entscheidung, bestaetigt, jetzt)
        # Die Heizkurve ist die unterste Stufe: Sie rechnet nach Regel und Ruhe und weicht jedem Eingriff.
        entscheidung = self._kurve_rechnen(entscheidung, lage)
        angenommen = await self._ausfuehren(entscheidung, lage, jetzt, bestaetigt)
        if not angenommen:
            # Gehalten wird nur, was die Steuerung angenommen hat; Empfohlenes und Verworfenes nicht.
            self.stabil = replace(self.stabil, halten_bis=halten_vorher)
        self._sicherheit_pruefen(entscheidung, angenommen)
        self.steller.abgleichen(self.gedaechtnis, jetzt)
        self._protokollieren(jetzt, lage, kandidat, entscheidung, angenommen)
        if self.steller.empfohlen:
            self._empfohlen(jetzt, entscheidung)
            return
        ueberholt = self._empfehlung_ueberholt(kandidat, takt and not lage.stumm)
        self._empfehlung_pruefen(jetzt, entscheidung, ueberholt, angenommen, bestaetigt)
        vorhaben = self._offenes_vorhaben(kandidat, entscheidung, jetzt, bestaetigt)
        self._setzen(entscheidung.zustand, entscheidung.begruendung, vorhaben)

    def _offenes_vorhaben(
        self,
        kandidat: regel.Entscheidung,
        entscheidung: regel.Entscheidung,
        jetzt: datetime,
        bestaetigt: bool,
    ) -> Vorhaben | None:
        """Was die Steuerung gerade nicht annimmt.

        Nach einer Ablehnung zählt die Ruhe denselben Eingriff neu; bis zum nächsten Versuch bleibt er stehen.
        """
        if self.steller.hindernis is not None:
            return Vorhaben.aus(entscheidung, self.steller.hindernis)
        if self._ende_offen is not None:
            return Vorhaben(self._ende_offen, BEENDEN, regel.Zustand.PAUSIERT.value)
        if self.beobachten or self.empfehlen or (anstehend := self.anstehend) is None:
            return None
        if self.vorhaben is None or not self.vorhaben.gleicht(kandidat):
            return None
        budget = self._budget(bestaetigt)
        hindernis = self.steller.hindernis_fuer(kandidat, jetzt=jetzt, budget=budget)
        naechster = anstehend.halten_bis or jetzt + (anstehend.noetig - anstehend.zaehler) * TAKT
        return self.vorhaben.weiter(kandidat, hindernis, naechster)

    def _kandidat(self, lage: regel.Lage, bestaetigung: bool) -> regel.Entscheidung:
        """Was die Regel will; offen empfohlen oder heute verworfen wartet es nicht auf den Brand."""
        kandidat = regel.entscheiden(lage, self.gedaechtnis, self.werte)
        ende = bool(kandidat.aktionen) and not braucht_bestaetigung(kandidat.aktionen)
        if kandidat.wartet is None or (ende and not bestaetigung):
            return kandidat
        sofort = regel.entscheiden(replace(lage, brand_seit=None), self.gedaechtnis, self.werte)
        return sofort if self._schon_empfohlen(sofort, lage.jetzt) else kandidat

    def _ende_statt_folge(
        self, kandidat: regel.Entscheidung, jetzt: datetime, bestaetigt: bool
    ) -> regel.Entscheidung:
        """Das Ende einer Heizpause wartet weder auf Zustimmung noch auf das Tagesbudget."""
        if kandidat.ende is None or self.steller.zulaessig(
            kandidat,
            jetzt=jetzt,
            budget=self._budget(bestaetigt),
            beobachten=self.beobachten,
            empfehlen=self.empfehlen and not bestaetigt,
        ):
            return kandidat
        return kandidat.ende

    def _rueckkehr_nach_dem_start(self, kandidat: regel.Entscheidung) -> bool:
        """Im ersten Lauf nach dem Start gilt die Rückkehr aus nur Warmwasser sofort, ohne Takte zu zählen."""
        erster, self._erster_lauf = self._erster_lauf, False
        return erster and any(aktion.art == "zurueck" for aktion in kandidat.aktionen)

    def _stabilisieren(
        self, kandidat: regel.Entscheidung, lage: regel.Lage, takt: bool, bestaetigt: bool
    ) -> regel.Entscheidung:
        """Die Regel will etwas; ob es schon gilt, entscheidet die Ruhe über mehrere Takte."""
        if self._schon_empfohlen(kandidat, lage.jetzt):
            self.anstehend = None
            return kandidat
        ergebnis = dynamik.stabilisieren(
            kandidat,
            self.gedaechtnis,
            self.stabil,
            lage,
            self.werte,
            takt=takt,
            erzwingen=bestaetigt,
        )
        self.stabil, self.anstehend = ergebnis.verlauf, ergebnis.anstehend
        return ergebnis.entscheidung

    def _schon_empfohlen(self, kandidat: regel.Entscheidung, jetzt: datetime) -> bool:
        """Eine offene oder heute verworfene Empfehlung desselben Zustands wird nicht neu gezählt."""
        if not self.empfehlen or not braucht_bestaetigung(kandidat.aktionen):
            return False
        zustand = kandidat.zustand.value
        offen = self.empfehlung is not None and self.empfehlung["zustand"] == zustand
        return offen or zustand in self._heute_verworfen(jetzt)

    def _protokollieren(
        self,
        jetzt: datetime,
        lage: regel.Lage,
        kandidat: regel.Entscheidung,
        entscheidung: regel.Entscheidung,
        angenommen: bool,
    ) -> None:
        """Den Lauf in den Regellauf schreiben; ohne Änderung entsteht keine Zeile."""
        self.bewertungen = bewertung.bewerten(
            lage,
            self.gedaechtnis,
            self.werte,
            kandidat.zustand,
            anlass=regel.anlass(kandidat.gedaechtnis),
            wartet=kandidat.wartet is not None,
        )
        if self.anstehend is not None:
            ergebnis = "haelt" if self.anstehend.halten_bis else "zaehlt"
        elif not entscheidung.aktionen:
            ergebnis = "bleibt"
        elif self.steller.empfohlen:
            ergebnis = "empfohlen"
        elif self.beobachten:
            ergebnis = "haette"
        else:
            ergebnis = "schreibt" if angenommen else "abgelehnt"
        self.regellauf.eintragen(
            regellauf.eintrag(
                jetzt,
                kandidat.zustand,
                entscheidung.zustand,
                self.anstehend,
                ergebnis,
                self.bewertungen,
            )
        )

    def ruhe_loesen(self) -> None:
        """Nach einem Moduswechsel gilt kein Halten mehr; ein laufender Zähler bleibt."""
        self.stabil = replace(self.stabil, halten_bis=None)

    def _empfehlung_ueberholt(self, kandidat: regel.Entscheidung, takt: bool) -> bool:
        """Will die Regel `ende_laeufe` Takte lang etwas anderes, ist die Empfehlung überholt."""
        if self.empfehlung is None or kandidat.zustand.value == self.empfehlung["zustand"]:
            self._empfehlung_weg = 0
            return False
        if takt:
            self._empfehlung_weg += 1
        return self._empfehlung_weg >= self.werte.ende_laeufe

    def _warten(self, bestaetigung: bool, takt: bool) -> None:
        """Bis zum ersten Abruf bleiben Bestätigung und Takt für den nächsten Lauf."""
        self._bestaetigt_offen |= bestaetigung
        self._takt_offen |= takt
        # Die Werte stehen schon in der Lage; die Sensoren zeigen sie, auch wenn die Regel noch wartet.
        async_dispatcher_send(self.hass, SIGNAL_AKTUALISIERT.format(self.device_id))
        async_dispatcher_send(self.hass, SIGNAL_SYSTEM.format(self.entry_id))

    async def _handeingriff_pruefen(self, lage: regel.Lage, jetzt: datetime) -> regel.Lage | None:
        """Hat jemand eine eigene Aktion von Hand geändert, pausiert die Automatik.

        None: Ob der Raumsoll der eigene ist, zeigt erst der nächste Abruf; bis dahin ruht der Lauf.
        """
        self._ende_offen = None
        if self.beobachten:
            return lage
        geklaert = await self._korrektur_klaeren()
        pausiert = self.pausiert_bis is not None and jetzt < self.pausiert_bis
        if geklaert:
            self.gedaechtnis = self.steller.nachgelesen(
                self.gedaechtnis,
                jetzt=jetzt,
                rest_min=lage.restzeit,
                raumsoll=self._raumsoll(),
                abgerufen=self._abgerufen,
                betriebswahl=lage.betriebswahl,
                betriebsart=lage.betriebsart,
            )
        elif self.steller.unbestaetigt and not pausiert:
            return None
        if not pausiert:
            if not (grund := self._von_hand(lage.betriebswahl, jetzt)):
                return lage if geklaert else None
            g = self.gedaechtnis
            nur_wahl = lage.restzeit and self._von_hand(None, jetzt) is None
            self._kurve_waermer_gestellt(lage)
            self._pausieren(jetzt, grund)
            if nur_wahl and regel.absenkung_laeuft(g, jetzt):
                # Die Pause gilt sofort; die eigene Vorgabe bleibt im Gedächtnis, bis sie beendet ist.
                self.gedaechtnis = replace(g, saison_seit=jetzt, pause_sperre=None)
        if regel.absenkung_laeuft(self.gedaechtnis, jetzt):
            await self._eigene_vorgabe_beenden(lage, jetzt)
        return replace(lage, pausiert_bis=self.pausiert_bis)

    async def _eigene_vorgabe_beenden(self, lage: regel.Lage, jetzt: datetime) -> None:
        """Nach umgestellter Betriebswahl liefe die eigene Vorgabe ohne Aufsicht weiter.

        Erst nachlesen: Was nicht genau der eigenen entspricht, stammt von Hand und bleibt stehen.
        """
        if self.steller.gesperrt(jetzt, sicherheit=True):
            self._ende_offen = self.steller.sperre(sicherheit=True)
            return
        if not await self._frisch_gelesen():
            self._ende_offen = Hindernis("ohne_antwort", jetzt + TAKT)
            return
        # Während der Ladung ist eine Umstellung von Hand nicht zu erkennen.
        if self._ww_laedt():
            if self.vorhaben is not None and self.vorhaben.text == BEENDEN:
                self._ende_offen = replace(self.vorhaben.hindernis, ab=jetzt + TAKT)
            return
        if not await self._korrektur_klaeren():
            self._ende_offen = Hindernis("ohne_antwort", jetzt + TAKT)
            return
        ohne = regel.ohne_absenkung(self.gedaechtnis)
        rest, raumsoll = self._wert(OID_DAUER), self._raumsoll()
        if not rest or not passt(self.gedaechtnis, jetzt, rest, raumsoll):
            self.gedaechtnis = ohne
            return
        ende = regel.Entscheidung(
            regel.Zustand.PAUSIERT,
            (regel.Aktion("absenkung_ende", sicherheit=True),),
            "Eigene Eingriffe zurückgenommen.",
            ohne,
        )
        await self._ausfuehren(ende, lage, jetzt, False)
        self._ende_offen = self.steller.hindernis

    def _von_hand(self, betriebswahl: int | None, jetzt: datetime) -> str | None:
        """Der Handeingriff gegen eine eigene Aktion; ohne `betriebswahl` zählt nur die Absenkung."""
        rest = self._wert(OID_DAUER)
        wert, seit = self._restzeit
        return self.steller.handeingriff(
            self.gedaechtnis,
            jetzt=jetzt,
            betriebswahl=betriebswahl,
            rest_min=rest,
            betriebsart=_ganzzahl(self._wert("/2/9/0")),
            abgerufen=self._abgerufen,
            raumsoll=self._raumsoll_geklaert(),
            gelesen=seit if wert == rest else None,
        )

    async def _ausfuehren(
        self, entscheidung: regel.Entscheidung, lage: regel.Lage, jetzt: datetime, bestaetigt: bool
    ) -> bool:
        """Die Entscheidung schreiben und das Gedächtnis dem anpassen, was die Steuerung annahm."""
        if any(aktion.minuten is not None for aktion in entscheidung.aktionen):
            neu = replace(entscheidung.gedaechtnis, absenkung_korrektur=lage.behaglichkeit)
            entscheidung = replace(entscheidung, gedaechtnis=neu)
        laeuft = regel.absenkung_laeuft(self.gedaechtnis, jetzt)
        zuletzt = self.steller.stand.zuletzt
        offen = self.steller.unbestaetigt
        angenommen = await self.steller.ausfuehren(
            entscheidung,
            jetzt=jetzt,
            betriebswahl=lage.betriebswahl,
            budget=self._budget(bestaetigt),
            beobachten=self.beobachten,
            erzwingen=self._erzwingen or bestaetigt,
            empfehlen=self.empfehlen and not bestaetigt,
            soll_vorher=self.gedaechtnis.absenkung_soll if laeuft else None,
        )
        self._erzwingen = False
        if self.steller.stand.zuletzt != zuletzt or self.steller.unbestaetigt != offen:
            # Für den Handeingriff zählt erst ein Abruf nach der Schonfrist; dieses Nachlesen
            # stellt ihn vor dem nächsten Takt bereit.
            adressen = [f"{self.prefix}{adresse}" for adresse in GEPRUEFT]
            self.coordinator.nachfassen(adressen, anzahl=1, abstand=SCHONFRIST.total_seconds())
        if angenommen:
            self.gedaechtnis = entscheidung.gedaechtnis
            return True
        if self.steller.erledigt:
            self.gedaechtnis = regel.nach_teilerfolg(self.gedaechtnis, self.steller.erledigt, jetzt)
        # Ein Raumsoll ohne neue Dauer gilt in der laufenden Absenkung; sonst sähe er nach Handeingriff aus.
        halb = self.steller.halb_soll
        if halb is not None and regel.absenkung_laeuft(self.gedaechtnis, jetzt):
            self.gedaechtnis = replace(self.gedaechtnis, absenkung_soll=halb)
        return False

    def _setzen(
        self, zustand: regel.Zustand, begruendung: str, vorhaben: Vorhaben | None = None
    ) -> None:
        wechsel = zustand != self.zustand
        self.zustand = zustand
        self.begruendung = begruendung
        self.vorhaben = vorhaben
        if wechsel:
            _LOGGER.info("Automatik %s: %s – %s", self.name, zustand.name, begruendung)
        jetzt = dt_util.now()
        self._modus_fortschreiben(jetzt)
        self._aktion_merken(jetzt)
        self._nur_ww_melden()
        self._kalte_raeume_melden(jetzt)
        self._seitenleiste()
        self._sichern()
        async_dispatcher_send(self.hass, SIGNAL_AKTUALISIERT.format(self.device_id))
        async_dispatcher_send(self.hass, SIGNAL_SYSTEM.format(self.entry_id))

    def _sichern(self) -> None:
        """Bald speichern, was die Steuerung betrifft; sonst nur gedrosselt."""
        merkmal = (
            self.zustand,
            self.gedaechtnis,
            self.steller.stand,
            self.pausiert_bis,
            self.vorhaben and (self.vorhaben.hindernis.grund, self.vorhaben.zustand),
            self.empfehlung,
            self.verworfen,
        )
        if merkmal == self._gespeichert:
            self._speichern_ruhig()
            return
        # Nur Warmwasser läuft an der Steuerung nie ab; nach einem Absturz weiß nur der Speicher davon.
        davor, self._nur_ww_gesichert = self._nur_ww_gesichert, self._nur_ww_moeglich()
        self._gespeichert = merkmal
        if self._nur_ww_gesichert and not davor:
            self._speichern_sofort()
        else:
            self._speichern()

    def _nur_ww_moeglich(self) -> bool:
        """Ob nur Warmwasser gilt oder gelten kann, weil die Antwort der Steuerung fehlt."""
        offen = (a.art for u in self.steller.unbestaetigt for a in u.entscheidung.aktionen)
        return self.gedaechtnis.saison == regel.NUR_WW or "nur_ww" in offen

    # --- Empfehlung ----------------------------------------------------------
    def _offenes_laden(self, z: dict[str, Any]) -> None:
        """Was auf einen Lauf wartet: Bestätigung, offene Empfehlung."""
        self._bestaetigt_offen = False
        self.empfehlung = _gueltige_empfehlung(z.get("empfehlung"))
        self.verworfen: dict[str, Any] = _gueltig_verworfen(z.get("verworfen"))
        self._soll_ersatz: tuple[float, float, datetime] | None = None
        # Ob die Steuerung `3/58` zu einer Vorgabe zählt; das zeigt die erste eigene mit Korrekturwert.
        self._korrektur_zaehlt = False
        # Seit wann diese Frage mangels Antwort auf `3/4` offen ist; so lange urteilt niemand über `1/1`.
        self._korrektur_offen: datetime | None = None
        self._hausmodell_laden(z)
        # Was zuletzt in der Seitenleiste steht: Beginn und Begründung der Empfehlung.
        self._gemeldet: tuple[str, str] | None = None

    def _taste(self, art: str) -> str | None:
        """Die Entität einer Taste; sie entsteht erst nach dem ersten Lauf."""
        from .verwaltung import unique_id

        return er.async_get(self.hass).async_get_entity_id(
            "button", DOMAIN, unique_id(self.device_id, art)
        )

    def _seitenleiste(self) -> None:
        """Eine offene Empfehlung steht in der Seitenleiste; ist sie erledigt, verschwindet sie."""
        empfehlung = self.empfehlung if self.empfehlen and self.werte.melden else None
        if empfehlung is None:
            self.meldung_entfernen()
            return
        stand = (empfehlung["seit"], empfehlung["begruendung"])
        if stand == self._gemeldet:
            return
        w = woerterbuch(self.hass)
        titel = f"{w('Empfehlung der Automatik')} – {self.bezeichnung}"
        text = w.satz(empfehlung["begruendung"])
        verweis = w("Im Reiter Automatik übernehmen oder verwerfen")
        seitenleiste.melden(self.hass, "empfehlung", self.device_id, titel, text, verweis)
        self._gemeldet = stand

    def meldung_entfernen(self) -> None:
        """Die Benachrichtigung zur Empfehlung aus der Seitenleiste nehmen."""
        if self._gemeldet is not None:
            seitenleiste.entfernen(self.hass, "empfehlung", self.device_id)
            self._gemeldet = None

    def _heute_verworfen(self, jetzt: datetime) -> list[str]:
        if self.verworfen.get("tag") != jetzt.date().isoformat():
            return []
        return list(self.verworfen["zustaende"])

    def _ohne_verworfenes(
        self, entscheidung: regel.Entscheidung, bestaetigt: bool, jetzt: datetime
    ) -> regel.Entscheidung:
        """Was heute verworfen wurde, wird nicht erneut empfohlen; an der Steuerung bleibt alles."""
        if bestaetigt or not self.empfehlen or not braucht_bestaetigung(entscheidung.aktionen):
            return entscheidung
        if entscheidung.zustand.value not in self._heute_verworfen(jetzt):
            return entscheidung
        zustand = regel.zustand_aus(self.gedaechtnis, jetzt)
        text = f"Verworfen: {entscheidung.begruendung}"
        return regel.Entscheidung(zustand, (), text, self.gedaechtnis)

    def _bestaetigung(self) -> bool:
        """Eine offene Bestätigung abholen; ohne offene Empfehlung zählt sie nicht."""
        offen, self._bestaetigt_offen = self._bestaetigt_offen, False
        return offen and self.empfehlung is not None

    def _bestaetigt(self, bestaetigung: bool, entscheidung: regel.Entscheidung) -> bool:
        """Die Zustimmung gilt nur für den Zustand, den der Nutzer gesehen hat."""
        if not bestaetigung or self.empfehlung is None:
            return False
        if not braucht_bestaetigung(entscheidung.aktionen):
            return True
        return entscheidung.zustand.value == self.empfehlung["zustand"]

    def _budget(self, bestaetigt: bool) -> int:
        """Eine Bestätigung ist die Entscheidung des Nutzers; das Tagesbudget hält sie nicht auf."""
        if not bestaetigt:
            return self.werte.budget
        return max(self.werte.budget, self.steller.stand.eingriffe + 1)

    def _empfohlen(self, jetzt: datetime, entscheidung: regel.Entscheidung) -> None:
        """An der Steuerung bleibt alles, wie es ist; der Zustand zeigt das, die Begründung den Vorschlag."""
        self._empfehlung_merken(jetzt, entscheidung)
        zustand = regel.zustand_aus(self.gedaechtnis, jetzt)
        self._setzen(zustand, f"Empfehlung: {entscheidung.begruendung}")

    def _empfehlung_merken(self, jetzt: datetime, entscheidung: regel.Entscheidung) -> None:
        """Eine neue Empfehlung melden; dieselbe bleibt still und frischt nur ihre Begründung auf."""
        neu = entscheidung.zustand.value
        if self.empfehlung is not None and self.empfehlung.get("zustand") == neu:
            self.empfehlung = {**self.empfehlung, "begruendung": entscheidung.begruendung}
            return
        self.empfehlung = {
            "zustand": neu,
            "begruendung": entscheidung.begruendung,
            "seit": jetzt.isoformat(),
        }
        self.hass.bus.async_fire(
            EREIGNIS_EMPFEHLUNG,
            {
                "heizkreis": self.device_id,
                "name": self.bezeichnung,
                "zustand": neu,
                "begruendung": als_daten(woerterbuch(self.hass).satz(entscheidung.begruendung)),
                "taste": self._taste("empfehlung_uebernehmen"),
                "verwerfen": self._taste("empfehlung_verwerfen"),
            },
        )

    def _empfehlung_pruefen(
        self,
        jetzt: datetime,
        entscheidung: regel.Entscheidung,
        ueberholt: bool,
        angenommen: bool,
        bestaetigt: bool,
    ) -> None:
        """Eine offene Empfehlung gilt, bis sie überholt ist."""
        if self.empfehlung is None:
            return
        seit = datetime.fromisoformat(self.empfehlung["seit"])
        if (
            (angenommen and (entscheidung.aktionen or bestaetigt))
            or ueberholt
            or jetzt - seit > EMPFEHLUNG_MAX
            or not self.empfehlen
        ):
            self.empfehlung = None

    async def empfehlung_uebernehmen(self) -> None:
        """Die offene Empfehlung ausführen: Die Regel rechnet sofort neu und darf schreiben."""
        if self.empfehlung is None:
            return
        # Läuft gerade eine Auswertung, holt der folgende Lauf die Bestätigung nach.
        self._bestaetigt_offen = True
        await self.auswerten()

    async def empfehlung_verwerfen(self) -> None:
        """Die offene Empfehlung verwerfen; derselbe Vorschlag kommt heute nicht wieder."""
        async with self._sperre:
            if self.empfehlung is None:
                return
            jetzt = dt_util.now()
            tag = jetzt.date().isoformat()
            zustand = self.empfehlung["zustand"]
            verworfen = sorted({*self._heute_verworfen(jetzt), zustand})
            self.verworfen = {"tag": tag, "zustaende": verworfen}
            if zustand == regel.Zustand.HEIZPAUSE.value:
                # Ohne Heizpause rechnet die Regel neu; ein Ausstieg aus nur Warmwasser bleibt möglich.
                self.gedaechtnis = replace(self.gedaechtnis, pause_sperre=tag)
            self.steller.vermerken(jetzt, "verworfen", self.empfehlung["begruendung"])
            self.empfehlung = None
        await self.auswerten()

    async def _schreiben(self, oid: str, wert: str) -> None:
        await _als_automatik(self.coordinator.client.update)(oid, wert)
        if oid == f"{self.prefix}{OID_BETRIEBSWAHL}":
            self._ruecksprung_ersetzen()

    def _ruecksprung_ersetzen(self, vorher: int | None = None) -> None:
        """Das Thermostat springt nach einer Vorgabe sonst auf das alte nur Warmwasser zurück."""
        async_dispatcher_send(
            self.hass, SIGNAL_BETRIEBSWAHL_GEWAEHLT, self.coordinator, self.prefix, vorher
        )

    def _nur_ww_vergessen(self) -> None:
        """Eigenes nur Warmwasser gilt nicht mehr; danach stellt es niemand mehr zurück."""
        if self.gedaechtnis.saison == regel.NUR_WW and self.steller.stand.erwartet is not None:
            vorher = self.steller.stand.betriebswahl_vorher
            self._ruecksprung_ersetzen(PROGRAMM_1 if vorher is None else vorher)

    def _pausieren(self, jetzt: datetime, grund: str) -> None:
        self._nur_ww_vergessen()
        self.pausiert_bis = naechster_morgen(jetzt)
        self.gedaechtnis = regel.Gedaechtnis(saison=regel.HEIZEN, saison_seit=jetzt)
        self.steller.freigeben()
        text = f"{grund} Pausiert bis {self.pausiert_bis:%H:%M}."
        self.steller.vermerken(jetzt, "eingriff", text)

    async def uebernehmen(self) -> None:
        """Eine Pause nach Handeingriff sofort aufheben."""
        async with self._sperre:
            self.pausiert_bis = None
        await self.auswerten()

    async def zuruecknehmen(self) -> None:
        """Eigene Eingriffe zurücknehmen und das Gedächtnis leeren; nie während eines Laufs."""
        async with self._sperre:
            # Eine früher ignorierte Meldung bliebe sonst auch bei einem neuen Fehlschlag verborgen.
            ir.async_delete_issue(self.hass, DOMAIN, self._ruecknahme_kennung)
            await self._nachgelesen_zuruecknehmen(dt_util.now())

    async def _ohne_regel_zuruecknehmen(self, jetzt: datetime) -> None:
        """Außer in „Automatisch“ ruht die Regel, bis der offene eigene Eingriff zurückgenommen ist."""
        self.empfehlung = None
        await self._ruecknahme_nachholen(jetzt)
        if self.ruecknahme_offen:
            text = "Eigene Eingriffe noch nicht zurückgenommen, die Automatik versucht es erneut."
        else:
            text = "Eigene Eingriffe zurückgenommen."
        self._setzen(regel.zustand_aus(self.gedaechtnis, jetzt), text)

    async def _ruecknahme_nachholen(self, jetzt: datetime) -> None:
        """Erst nachlesen, dann zurücknehmen; was inzwischen von Hand umgestellt ist, bleibt stehen."""
        g = self.gedaechtnis
        abgelaufen = g.saison != regel.NUR_WW and not regel.absenkung_laeuft(g, jetzt)
        if abgelaufen or (self.beobachten and not self.ruecknahme_offen):
            # An der Steuerung steht nichts Eigenes; es geht nichts hinaus.
            await self._zuruecknehmen()
            return
        if not await self._frisch_gelesen():
            self._ruecknahme_gescheitert()
            return
        if self._ww_laedt():
            return  # während der Ladung ist eine Umstellung von Hand nicht zu erkennen
        if not await self._korrektur_klaeren():
            self._ruecknahme_gescheitert()
            return
        self._vorgabe_abgleichen(jetzt)
        await self._zuruecknehmen()

    async def _nachgelesen_zuruecknehmen(self, jetzt: datetime) -> None:
        """Zurücknehmen, ohne eine eben gesetzte Vorgabe von Hand zu beenden.

        Ohne vollständige Antwort zählt der letzte Abruf: Ausschalten und Entfernen warten nicht.
        """
        steht = eingriff_laeuft(self.gedaechtnis, jetzt) or self.steller.unbestaetigt
        an_der_steuerung = not self.beobachten or self.ruecknahme_offen
        # Kurz nach dem eigenen Schreiben zeigt die Steuerung noch den alten Wert.
        lesbar = self.steller.nach_eigenem_schreiben(jetzt)
        if steht and an_der_steuerung and lesbar and await self._nachgelesen_und_klar():
            self._vorgabe_abgleichen(jetzt)
        await self._zuruecknehmen()

    async def _nachgelesen_und_klar(self) -> bool:
        """Ob nach kurzem Nachlesen feststeht, welcher Raumsoll zur eigenen Vorgabe gehört."""
        if not await self._frisch_gelesen():
            return False
        try:
            async with asyncio.timeout(NACHLESEN_S):
                return await self._korrektur_klaeren()
        except TimeoutError:
            return False

    def _je_gemeldet(self, oid: str, werte: Mapping[str, Any]) -> bool:
        """Ob die Anlage für die Adresse schon einen Wert gemeldet hat."""
        return (
            werte.get(oid) is not None or self.coordinator.client.gemeldeter_wert(oid) is not None
        )

    async def _frisch_gelesen(self) -> bool:
        """Ob die Steuerung in kurzer Zeit alles beantwortet hat, was einen Handeingriff zeigt."""
        adressen = [f"{self.prefix}{adresse}" for adresse in GEPRUEFT]
        vorher = dict((self.coordinator.data or {}).get("oids") or {})
        # Nach einer Stille des Moduls sind die Werte leer; was es früher meldete, muss trotzdem wieder kommen.
        gemeldet = {oid for oid in adressen if self._je_gemeldet(oid, vorher)}
        try:
            async with asyncio.timeout(NACHLESEN_S):
                gelesen = await self.coordinator.werte_nachlesen(adressen) or {}
        except TimeoutError:
            return False
        # `2/9` Betriebsart meldet nicht jede Steuerung; was der Abruf nie brachte, fehlt nicht.
        noetig = gemeldet | {f"{self.prefix}{OID_BETRIEBSWAHL}"}
        if all(gelesen.get(oid) is not None for oid in noetig):
            self._abgerufen = dt_util.now()
            return True
        # `3/50` ohne `2/9` sähe während einer Warmwasserladung wie ein Handeingriff aus.
        if gelesen:
            self.coordinator.data["oids"].update({oid: vorher.get(oid) for oid in gelesen})
        return False

    def _vorgabe_abgleichen(self, jetzt: datetime) -> None:
        """Eigenes ohne Antwort übernehmen; eine Vorgabe von Hand aus dem Gedächtnis nehmen."""
        self.gedaechtnis = self.steller.nachgelesen(
            self.gedaechtnis,
            jetzt=jetzt,
            rest_min=self._wert(OID_DAUER),
            raumsoll=self._raumsoll(),
            abgerufen=self._abgerufen,
            betriebswahl=_ganzzahl(self._wert("/3/50/0")),
            betriebsart=_ganzzahl(self._wert("/2/9/0")),
        )
        # Ein Versuch ohne Antwort ist noch zu frisch, um ihn von einem Eingriff zu unterscheiden.
        if self.steller.unbestaetigt:
            return
        if grund := self._von_hand(None, jetzt):
            self.steller.vermerken(jetzt, "eingriff", grund)
            self.gedaechtnis = regel.ohne_absenkung(self.gedaechtnis)

    @property
    def _ruecknahme_kennung(self) -> str:
        return hinweis_kennung("automatik_ruecknahme", self.device_id)

    def _ruecknahme_gescheitert(self) -> None:
        """Der Eingriff bleibt im Gedächtnis; die Meldung steht, bis die Rücknahme gelingt."""
        self.ruecknahme_offen = True
        self._meldung(self._ruecknahme_kennung, "automatik_ruecknahme", bleibt=True)
        self._speichern()

    def ruecknahme_erledigt(self) -> None:
        """Nichts mehr zurückzunehmen: zurückgestellt, oder „Automatisch“ führt den Eingriff weiter."""
        self.ruecknahme_offen = False
        ir.async_delete_issue(self.hass, DOMAIN, self._ruecknahme_kennung)

    async def _zuruecknehmen(self) -> None:
        jetzt = dt_util.now()
        aktionen: list[regel.Aktion] = []
        # Ohne erwarteten Wert ist nur Warmwasser bloß beobachtet und steht nicht an der Steuerung.
        if self.gedaechtnis.saison == regel.NUR_WW and self.steller.stand.erwartet is not None:
            if (fremd := self._fremde_betriebswahl()) is None:
                aktionen.append(regel.Aktion("zurueck", sicherheit=True))
            else:
                self.steller.vermerken(
                    jetzt, "eingriff", f"Betriebswahl von Hand auf {fremd} gestellt."
                )
        if regel.absenkung_laeuft(self.gedaechtnis, jetzt):
            aktionen.append(regel.Aktion("absenkung_ende", sicherheit=True))
        if aktionen:
            entscheidung = regel.Entscheidung(
                regel.Zustand.AUS,
                tuple(aktionen),
                "Eigene Eingriffe zurückgenommen.",
                regel.Gedaechtnis(),
            )
            if not await self.steller.ausfuehren(
                entscheidung,
                jetzt=jetzt,
                betriebswahl=_ganzzahl(self._wert("/3/50/0")),
                budget=0,
                # Ein offener Eingriff steht wirklich an der Steuerung, auch im Beobachten.
                beobachten=self.beobachten and not self.ruecknahme_offen,
                erzwingen=True,
            ):
                # Das Gedächtnis bleibt, damit ein Wiedereinschalten den Eingriff kennt.
                erledigt = self.steller.erledigt
                self.gedaechtnis = regel.nach_teilerfolg(self.gedaechtnis, erledigt, jetzt)
                self._ruecknahme_gescheitert()
                return
        self.ruecknahme_erledigt()
        self._nur_ww_vergessen()
        if aktionen:
            self._soll_ersetzen(jetzt)
        self.gedaechtnis = regel.Gedaechtnis()
        self.steller.freigeben()
        self._speichern()

    def _fremde_betriebswahl(self) -> int | None:
        """Die Betriebswahl, wenn jemand sie nach dem eigenen Schreiben umgestellt hat; sonst `None`."""
        aktuell = _ganzzahl(self._wert("/3/50/0"))
        erwartet = self.steller.stand.erwartet
        # Während der Warmwasserladung stellt die Steuerung `3/50` selbst um.
        ladung = self._ww_laedt()
        if aktuell is None or erwartet is None or aktuell == erwartet or ladung:
            return None
        # Kurz nach dem Schreiben kann noch die vorherige Wahl dastehen; sie erneut zu schreiben schadet nie.
        if aktuell == self.steller.stand.betriebswahl_vorher:
            return None
        return aktuell

    async def heizgrenzen_setzen(self, werte: dict[str, float]) -> None:
        """Heizgrenzen der Steuerung von Hand setzen: kein Budget, kein Eingriff der Automatik."""
        async with self._sperre:
            await self._heizgrenzen_schreiben(werte)

    async def _heizgrenzen_schreiben(self, werte: dict[str, float]) -> None:
        geschrieben: dict[str, float] = {}
        fehler: Exception | None = None
        for name, wert in werte.items():
            try:
                await self.coordinator.client.update(
                    f"{self.prefix}{HEIZGRENZEN[name][0]}", f"{wert:.1f}"
                )
            except Exception as grund:  # jede Ablehnung der Steuerung geht als Meldung zurück
                fehler = grund
                break
            geschrieben[name] = wert
        # Was schon an der Steuerung steht, gehört ins Protokoll, auch wenn der Rest scheiterte.
        if geschrieben:
            self._heizgrenzen_vermerken(geschrieben)
        if fehler is not None:
            offen = ", ".join(HEIZGRENZEN[n][1] for n in werte if n not in geschrieben)
            raise ValueError(f"Die Steuerung hat {offen} nicht übernommen: {fehler}") from fehler

    def _heizgrenzen_vermerken(self, werte: dict[str, float]) -> None:
        text = ", ".join(
            f"{HEIZGRENZEN[name][1]} {wert:.1f}\u202f°C".replace(".", ",")
            for name, wert in werte.items()
        )
        paare = [(HEIZGRENZEN[name][0], f"{wert:.1f}") for name, wert in werte.items()]
        self.steller.vermerken(
            dt_util.now(), "einstellung", f"Heizgrenzen der Steuerung: {text}.", paare
        )
        self._speichern()
        if (auffrischen := getattr(self.coordinator, "async_request_refresh", None)) is not None:
            self._eintragsaufgabe(auffrischen(), f"heatnexus_auffrischen_{self.device_id}")
        async_dispatcher_send(self.hass, SIGNAL_AKTUALISIERT.format(self.device_id))

    def gedaechtnis_leeren(self) -> None:
        """Beim Wechsel vom Beobachten zum Schalten: Beobachtetes wurde nie geschrieben."""
        self.gedaechtnis = regel.Gedaechtnis()
        self.steller.freigeben()

    # --- Sicherheit ----------------------------------------------------------
    def _sicherheit_pruefen(self, entscheidung: regel.Entscheidung, angenommen: bool) -> None:
        sicherheit = any(aktion.sicherheit for aktion in entscheidung.aktionen)
        kennung = hinweis_kennung("automatik_sicherheit", self.device_id)
        if not sicherheit or angenommen:
            if self._fehlschlaege:
                ir.async_delete_issue(self.hass, DOMAIN, kennung)
            self._fehlschlaege = 0
            return
        # Bis zur geplanten Wiederholung zählt kein weiterer Lauf als Fehlschlag.
        if self._wiederholung is not None:
            return
        self._fehlschlaege += 1
        if self._fehlschlaege == 1:
            self._wiederholung = async_call_later(
                self.hass, SICHERHEIT_WIEDERHOLEN_S, self._wiederholen
            )
            return
        self._meldung(kennung, "automatik_sicherheit")

    def _nur_ww_melden(self) -> None:
        """Steht der Kreis nach einem Versuch ohne Antwort auf nur Warmwasser, bleibt er nicht still aus."""
        kennung = hinweis_kennung("automatik_nur_ww", self.device_id)
        if (lage := self.lage) is None:
            return
        ungeklaert = self.gedaechtnis.saison != regel.NUR_WW and self.steller.nur_ww_ungeklaert(
            lage.betriebswahl, lage.betriebsart, self._abgerufen
        )
        if ungeklaert:
            self._meldung(kennung, "automatik_nur_ww", ir.IssueSeverity.WARNING)
        # Während einer Warmwasserladung bleibt die Meldung stehen, auch eine ignorierte.
        elif ungeklaert is not None:
            ir.async_delete_issue(self.hass, DOMAIN, kennung)

    def _kalte_raeume_melden(self, jetzt: datetime) -> None:
        """Bleiben die Räume kalt, ohne dass die Automatik etwas zurückzunehmen hat, sagt es ein Hinweis."""
        kennung = hinweis_kennung("automatik_kalt", self.device_id)
        g = self.gedaechtnis
        eigener = g.saison == regel.NUR_WW or regel.absenkung_laeuft(g, jetzt)
        kalt = None if eigener else regel.raum_zu_kalt(self.lage)
        if kalt is None or self.zustand != regel.Zustand.SICHERHEIT:
            self._kalt = None
            # Ohne Urteil bleibt der Hinweis: Mit ihm verschwände auch „Ignorieren“.
            if eigener or not self.aktiv or not regel.raum_ohne_urteil(self.lage):
                ir.async_delete_issue(self.hass, DOMAIN, kennung)
            return
        if (
            self._kalt is None
            or regel.haelt(self._kalt[0], jetzt)
            or kalt >= self._kalt[1] + RAUM_ERHOLT_K
        ):
            # Wird es wärmer, heizt die Anlage; die Frist beginnt neu, auch nach vorgehender Uhr.
            self._kalt = (jetzt, kalt)
            return
        self._kalt = (self._kalt[0], min(self._kalt[1], kalt))
        if regel.dauer(self._kalt[0], jetzt) >= RAUM_KALT_MAX:
            self._meldung(kennung, "automatik_kalt", ir.IssueSeverity.WARNING)

    def _meldung(
        self,
        kennung: str,
        schluessel: str,
        stufe: ir.IssueSeverity = ir.IssueSeverity.ERROR,
        bleibt: bool = False,
        bezug: dict[str, Any] | None = None,
        **platzhalter: str,
    ) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            kennung,
            is_fixable=False,
            is_persistent=bleibt,
            severity=stufe,
            translation_key=schluessel,
            translation_placeholders={"heizkreis": self.name, **platzhalter},
            **(bezug or {}),
        )

    async def _wiederholen(self, _jetzt: datetime) -> None:
        self._wiederholung = None
        # Der einmalige Sicherheitsversuch übergeht die Sperre nach einer Ablehnung.
        self._erzwingen = True
        await self.auswerten()

    # --- Eingänge ------------------------------------------------------------
    def _grenzen_laden(self, z: dict[str, Any]) -> None:
        """Heizgrenzen sind Einstellungen; bis zum ersten Abruf gelten die zuletzt gelesenen."""
        self.grenze_zuletzt: float | None = _kommazahl(z.get("grenze_steuerung"))
        self.absenk_zuletzt: float | None = _kommazahl(z.get("grenze_absenk"))
        self.absenkbetrieb_zuletzt: float | None = _kommazahl(z.get("absenkbetrieb"))

    def _stufen_laden(self, z: dict[str, Any]) -> None:
        """Die gedämpfte AT mit ihrem Zeitpunkt und dem Beginn der laufenden Dämpfung."""
        roh = z.get("stufen")
        # Der Store schreibt „nan“ als `null`; eine unlesbare Dämpfung beginnt neu.
        stufen = [eingaben.zahl(s) for s in roh] if isinstance(roh, list | tuple) else []
        eins, zwei = stufen if len(stufen) == 2 else (None, None)
        self.stufen: tuple[float, float] | None = (
            None if eins is None or zwei is None else (eins, zwei)
        )
        self.stufen_zeit = ortszeit(z.get("stufen_zeit"))
        self.stufen_start = ortszeit(z.get("stufen_start"))

    def grenze_heizbetrieb(self) -> float | None:
        """TA Heizbetrieb (`3/21`); bis zum ersten Abruf nach dem Start die zuletzt gelesene."""
        if (wert := self._wert("/3/21/0")) is not None:
            self.grenze_zuletzt = wert
        self.grenze_absenk()
        return self.grenze_zuletzt

    def grenze_absenk(self) -> float | None:
        """TA Absenkbetrieb (`3/2`); bis zum ersten Abruf nach dem Start die zuletzt gelesene."""
        if (wert := self._wert("/3/2/0")) is not None:
            self.absenk_zuletzt = wert
        return self.absenk_zuletzt

    def absenkbetrieb(self) -> float | None:
        """Raumsoll Absenkbetrieb (`3/53`); nach dem ersten Abruf immer der zuletzt gelesene."""
        if (wert := self._wert(ABSENKBETRIEB)) is not None:
            self.absenkbetrieb_zuletzt = wert
        return self.absenkbetrieb_zuletzt

    def _ablauf_merken(self, jetzt: datetime) -> None:
        """Läuft eine eigene Absenkung ab, gilt bis zum Abruf der Raumsoll vor dem Eingriff."""
        g = self.gedaechtnis
        abgelaufen = g.absenkung_bis is not None and g.absenkung_bis <= jetzt
        if abgelaufen and self._soll_ersatz is None:
            self._soll_ersetzen(jetzt)

    def _soll_ersetzen(self, jetzt: datetime) -> None:
        """Den Raumsoll vor der eigenen Absenkung merken, bis `1/1` nicht mehr den geschriebenen zeigt."""
        g = self.gedaechtnis
        if g.absenkung_soll is not None and g.absenkung_basis is not None:
            self._soll_ersatz = (g.absenkung_soll + self._korrektur(), g.absenkung_basis, jetzt)

    def _soll(self, jetzt: datetime) -> float | None:
        """Raumsoll `1/1`; direkt nach einer Rücknahme steht dort bis zum Abruf der geschriebene Wert."""
        soll = self._wert("/1/1/0")
        if self._soll_ersatz is None:
            return soll
        geschrieben, basis, seit = self._soll_ersatz
        nachlauf = regel.dauer(seit, jetzt) < SOLL_NACHLAUF
        if soll is not None and abs(soll - geschrieben) < 0.05 and nachlauf:
            return basis
        self._soll_ersatz = None
        return soll

    def _kreis_aus(self, jetzt: datetime) -> datetime | None:
        """Seit wann der Vorlauf-Soll 0 ist; während der Warmwasserladung und ungelesen zählt es nicht."""
        vorlauf = self._wert("/1/2/0")
        aus = vorlauf is not None and vorlauf <= 0
        zaehlt = aus and not self._ww_laedt()
        self._kreis_aus_seit = (self._kreis_aus_seit or jetzt) if zaehlt else None
        return self._kreis_aus_seit

    def _ww_laedt(self) -> bool:
        """Ob `2/9` Betriebsart eine Warmwasserladung meldet; der Heizkreis steht dabei still."""
        return _ganzzahl(self._wert("/2/9/0")) in WW_LADUNG

    def _restzeit_jetzt(self, jetzt: datetime) -> float | None:
        """Die Restzeit `2/10` aus dem letzten Abruf, auf `jetzt` fortgeschrieben."""
        rest = self._wert(OID_DAUER)
        wert, seit = self._restzeit
        return gealtert(rest, seit if wert == rest else None, jetzt)

    def _wert(self, adresse: str) -> float | None:
        return get_oid_value(self.coordinator, adresse, self.prefix)

    def _eigene_vorgabe(self) -> regel.Gedaechtnis:
        """Die eigene Vorgabe, die an der Steuerung stehen kann; zuerst der letzte Versuch ohne Antwort."""
        offene = [o.entscheidung.gedaechtnis for o in self.steller.unbestaetigt]
        return next((g for g in reversed(offene) if g.absenkung_soll is not None), self.gedaechtnis)

    def _korrektur(self) -> float:
        """Um so viel zeigt `1/1` während der eigenen Vorgabe neben dem geschriebenen Raumsoll."""
        return self._eigene_vorgabe().absenkung_korrektur if self._korrektur_zaehlt else 0.0

    def _raumsoll(self) -> float | None:
        """`1/1` ohne den Behaglichkeit Korrekturwert, soweit die Steuerung ihn zu einer Vorgabe zählt."""
        soll = self._wert("/1/1/0")
        return None if soll is None else round(soll - self._korrektur(), 2)

    def _raumsoll_geklaert(self) -> float | None:
        """Wie `_raumsoll`; `None`, solange offen ist, ob der Korrekturwert darin steckt."""
        return None if self._korrektur_abwarten() else self._raumsoll()

    async def _korrektur_klaeren(self) -> bool:
        """Ob die Steuerung `3/58` zu einer Vorgabe zählt, sobald `1/1` nur mit der anderen Annahme passt.

        Das entscheidet `3/4`: Steht dort nicht der eigene Raumsoll, kam die Änderung von Hand.
        False: Die Antwort fehlt noch, und seither gab es keinen Abruf; danach gilt `1/1`, wie es dasteht.
        """
        if not self._andere_annahme_passt():
            self._korrektur_offen = None
            return True
        adresse = f"{self.prefix}{OID_TEMPERATUR}"
        gelesen = await self.coordinator.werte_nachlesen([adresse, f"{self.prefix}/1/1/0"]) or {}
        vorgabe = self._wert(OID_TEMPERATUR) if gelesen.get(adresse) is not None else None
        if vorgabe is None:
            self._korrektur_offen = self._korrektur_offen or dt_util.now()
            return not self._korrektur_abwarten()
        self._korrektur_offen = None
        soll = self._eigene_vorgabe().absenkung_soll
        eigene = soll is not None and abs(vorgabe - soll) < 0.05
        if eigene and self._andere_annahme_passt():
            self._korrektur_zaehlt = not self._korrektur_zaehlt
        return True

    def _korrektur_abwarten(self) -> bool:
        """Ob seit der fehlenden Antwort auf `3/4` noch kein voller Abruf gelang."""
        seit = self._korrektur_offen
        return seit is not None and (self._abgerufen is None or self._abgerufen <= seit)

    def _andere_annahme_passt(self) -> bool:
        g, gezeigt = self._eigene_vorgabe(), self._wert("/1/1/0")
        soll = g.absenkung_soll
        if gezeigt is None or soll is None or not g.absenkung_korrektur:
            return False

        def passt_mit(korrektur: float) -> bool:
            return abs(gezeigt - korrektur - soll) <= RAUMSOLL_TOLERANZ

        gilt = self._korrektur()
        return passt_mit(g.absenkung_korrektur - gilt) and not passt_mit(gilt)

    def _behaglichkeit(self) -> float:
        """Die Behaglichkeit `3/58` jetzt; ungelesen 0."""
        return self._wert(BEHAGLICHKEIT) or 0.0

    def _tag_beginnen(self, heute: str) -> None:
        """Den Tagesverlauf auf `heute` stellen; vom Vortag bleibt die AT der letzten Stunde."""
        if self.verlauf["datum"] != heute:
            gestern = (date.fromisoformat(heute) - timedelta(days=1)).isoformat()
            stunden = self.verlauf["stunden"] if self.verlauf["datum"] == gestern else {}
            self._at_vor_mitternacht = (heute, (stunden.get("23") or {}).get("at"))
            self.verlauf = {"datum": heute, "stunden": {}}

    def wert(self, adresse: str) -> float | None:
        """Ein Wert des Heizkreises, Adresse relativ zum Präfix."""
        return self._wert(adresse)

    def zahl(self, entity_id: str | None) -> float | None:
        if not entity_id or (zustand := self.hass.states.get(entity_id)) is None:
            return None
        # „nan“ und „inf“ liest `float` als Zahl; die gedämpfte AT hätte danach nie wieder einen Wert.
        return eingaben.zahl(zustand.state)

    def seit(self, entity_id: str) -> datetime | None:
        """Seit wann der Sensor denselben Wert zeigt."""
        if (zustand := self.hass.states.get(entity_id)) is None:
            return None
        # Beim Thermostat ändert sich der Zustand nur mit der Betriebsart, der Messwert als Merkmal.
        return zustand.last_updated if eingaben.ist_thermostat(entity_id) else zustand.last_changed

    def messung(self, entity_id: str) -> eingaben.Messung | None:
        """Ist, eigenes Ziel und Wärmeanforderung eines Raums."""
        if (zustand := self.hass.states.get(entity_id)) is None:
            return None
        return eingaben.raum_messung(entity_id, zustand.state, zustand.attributes)

    def veraltet(self, entity_id: str) -> bool:
        """Ob ein Raumfühler zu lange denselben Wert zeigt."""
        if entity_id in self.eingefroren:
            return True
        seit = self.seit(entity_id)
        return seit is not None and dt_util.utcnow() - seit > RAUM_VERALTET

    def _raeume_ohne_ofen(self) -> tuple[tuple[float, float | None], ...] | None:
        """Räume, die kein Ofen wärmt; `None`, solange keiner liefert oder eine Absenkung trägt."""
        g = self.gedaechtnis
        # Nach dem Abschalten bleibt der Ofenraum warm; er zählt bis zum Ende der Absenkung nicht mit.
        traegt = g.absenkung_art == regel.SONNE and g.absenkung_anlass == regel.ANLASS_VORRANG
        liefert = set(self.vorrang_liefert())
        raeume = list(self.konfig["raeume"])
        oefen = {o: r for o, r in self._kurve_oefen(raeume).items() if traegt or o in liefert}
        if not oefen:
            return None
        am_ofen = frozenset().union(*oefen.values())
        ohne = self._messungen([r for r in raeume if r not in am_ofen])
        return tuple((m.ist, m.ziel) for m in ohne if not m.aus)

    def _messungen(self, raeume: list[str] | None = None) -> list[eingaben.Messung]:
        """Alle gültigen Räume; ohne eigenes Ziel gilt die Wunschtemperatur der Einrichtung."""
        ergebnis = []
        for kennung in self.konfig["raeume"] if raeume is None else raeume:
            if self.veraltet(kennung) or (m := self.messung(kennung)) is None:
                continue
            if m.ziel is None and not m.aus:
                m = m._replace(ziel=self.konfig.get("raum_ziel"))
            ergebnis.append(m)
        return ergebnis

    def _raum(self, messungen: list[eingaben.Messung] | None = None) -> float | None:
        werte: list[float | None] = [
            m.ist for m in (self._messungen() if messungen is None else messungen)
        ]
        return eingaben.raumwert(werte, self.konfig["raum_art"])

    def _ruhig(self, jetzt: datetime) -> bool | None:
        """Ob seit zwei Stunden kein Thermostat Wärme anfordert; ohne Thermostat `None`."""
        if not eingaben.hat_thermostat(self.konfig["raeume"]):
            return None
        ruhe = regel.dauer(self.anforderung_zuletzt, jetzt)
        return ruhe >= timedelta(hours=self.werte.ruhe_h)

    def _aussen(self) -> float | None:
        if self.konfig.get("aussen"):
            return eingaben.temperatur(self.zahl(self.konfig["aussen"]), eingaben.AUSSEN_BEREICH)
        return self._aussen_anlage()

    def _aussen_anlage(self) -> float | None:
        """`0/0` Aussentemperatur der Anlage; ein defekter Fühler meldet dort etwa −51 °C."""
        return eingaben.temperatur(self._wert("/0/0/0"), eingaben.AUSSEN_BEREICH)

    def _schweigt(self) -> bool:
        """Ob die Werte der Steuerung alt sind: Ausfall, oder seit dem Start noch kein Abruf."""
        return self._ausgefallen() or not self.coordinator.erste_antwort.is_set()

    def _ausgefallen(self) -> bool:
        """Ob der letzte Abruf der Steuerung gescheitert ist oder das Modul des Heizkreises schweigt."""
        if not getattr(self.coordinator, "last_update_success", True):
            return True
        adressen = (OID_TEMPERATUR, OID_BETRIEBSWAHL, OID_DAUER)
        return modul_stumm(self.coordinator, *(f"{self.prefix}{oid}" for oid in adressen))

    def _aussen_alt(self) -> bool:
        """Ob die Außentemperatur von der Steuerung kommt und diese schweigt."""
        return not self.konfig.get("aussen") and self._schweigt()

    def _daempfen(self, jetzt: datetime) -> None:
        if (at := self._aussen()) is None or self._aussen_alt():
            return
        # Ohne Vorgeschichte das Tagesmittel: Nachmittags läge der Messwert weit darüber.
        if self.stufen is None and (mittel := self.tagesmittel(jetzt.date())) is not None:
            self.stufen = (mittel, mittel)
            self.stufen_zeit = jetzt
            self.stufen_start = jetzt
        dauer = (jetzt - self.stufen_zeit).total_seconds() if self.stufen_zeit else 0.0
        if dauer > AUSSEN_LUECKE_S:
            # Nach einem Ausfall steht das Tagesmittel für die Lücke, der erste Messwert läge weit daneben.
            mittel = self.tagesmittel(jetzt.date())
            if mittel is None and dauer > AUSSEN_VERALTET_S:
                self.stufen, self.stufen_start = None, jetzt
            at, dauer = (at, AUSSEN_LUECKE_S) if mittel is None else (mittel, dauer)
        self.stufen = eingaben.daempfen(self.stufen, at, dauer, self.werte.tau_h)
        self.stufen_zeit = jetzt

    def aussen_entitaet(self) -> str | None:
        """Die Entität des Außenfühlers: eigene Wahl oder der Fühler des Heizkreises."""
        if self.konfig.get("aussen"):
            return self.konfig["aussen"]
        return er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{self.device_id}-0-0-0"
        )

    def stunde_nachtragen(self, stunde: int, **werte: float | None) -> None:
        """Werte einer vergangenen Stunde von heute ergänzen; Vorhandenes bleibt."""
        self._tag_beginnen(dt_util.now().date().isoformat())
        eintrag = self.verlauf["stunden"].setdefault(str(stunde), {})
        for name, wert in werte.items():
            if wert is not None and eintrag.get(name) is None:
                eintrag[name] = wert

    def _aktion_merken(self, jetzt: datetime) -> None:
        """Was in dieser Stunde an der Steuerung gilt; spätere Stunden zeigen nur den Plan."""
        self._tag_beginnen(jetzt.date().isoformat())
        stunde = self.verlauf["stunden"].setdefault(str(jetzt.hour), {})
        stunde["aktion"] = tagesansicht.aktion(self.gedaechtnis, jetzt.hour, jetzt.date())

    def _steuerung_fehlt(self, jetzt: datetime) -> bool:
        """Ob Werte aus `ABRUF` seit dem Start fehlen.

        Bis zur ersten Antwort der Steuerung immer, danach höchstens `STEUERUNG_WARTEN`.
        """
        if not self.coordinator.erste_antwort.is_set():
            # Die Frist für einzelne fehlende Werte beginnt erst mit der Antwort.
            self._gestartet = jetzt
            return True
        oids = (self.coordinator.data or {}).get("oids") or {}
        noetig = {f"{self.prefix}{adresse}" for adresse in ABRUF if adresse not in ZUGABEN}
        gefuehrt = getattr(self.coordinator.client, "oids", None) or ()
        noetig |= {f"{self.prefix}{a}" for a in (BEHAGLICHKEIT, ABSENKBETRIEB)} & set(gefuehrt)
        fehlt = any(oid not in oids for oid in noetig)
        return fehlt and jetzt - self._gestartet < STEUERUNG_WARTEN

    def _lauf_aus_protokoll(self, jetzt: datetime) -> dict[str, eingaben.Lauf]:
        """Ohne gespeicherte Laufzeiten der heutige Stand aus den geschriebenen Eingriffen."""
        minuten = stundenmodus.minuten(
            self.steller.stand.protokoll, jetzt.date(), jetzt, nur_ww_wert(self.steller.angeboten)
        )
        heute = jetzt.date().isoformat()
        return {art: eingaben.Lauf(heute, minuten[art]) for art in MODUS_ARTEN}

    def _modus_fortschreiben(self, jetzt: datetime) -> None:
        """Laufzeiten der Modi; im Beobachten ging nichts an die Steuerung."""
        g = self.gedaechtnis
        absenkung = regel.absenkung_laeuft(g, jetzt)
        laeuft = {
            "absenkung": absenkung and g.absenkung_art not in (regel.PAUSE, regel.KURVE),
            "nur_ww": g.saison == regel.NUR_WW,
            "heizpause": absenkung and g.absenkung_art == regel.PAUSE,
        }
        self.modus_lauf = {
            art: eingaben.lauf_fortschreiben(lauf, jetzt, laeuft[art] and not self.beobachten)
            for art, lauf in self.modus_lauf.items()
        }

    @callback
    def _stundentakt(self, _jetzt: datetime) -> None:
        """Zur vollen Stunde vermerken, was gilt; eine ruhige Stunde bliebe sonst leer."""
        jetzt = dt_util.now()
        self._modus_fortschreiben(jetzt)
        self._aktion_merken(jetzt)
        self._speichern_ruhig()
        async_dispatcher_send(self.hass, SIGNAL_SYSTEM.format(self.entry_id))

    def stufen_uebernehmen(self, stufen: tuple[float, float], zeit: datetime) -> None:
        """Die aus dem Tag nachgerechnete gedämpfte AT übernehmen, wenn die eigene jünger ist."""
        # Ein heute gesetzter Startwert beruht auf einer Schätzung, der nachgerechnete auf Messwerten.
        # Nur einen eben geschätzten Wert ersetzen; ein laufender springt sonst bei jedem Neustart.
        if self.stufen_start is not None and dt_util.now() - self.stufen_start > STUFEN_FRISCH:
            return
        self.stufen = stufen
        self.stufen_zeit = zeit
        self.stufen_start = dt_util.start_of_local_day(zeit.date())

    def nachgetragen(self) -> None:
        """Nach dem Nachtragen speichern und die Oberfläche auffrischen."""
        self._speichern()
        async_dispatcher_send(self.hass, SIGNAL_AKTUALISIERT.format(self.device_id))

    def kwh(self, entity_id: str | None) -> float | None:
        if entity_id is None or (wert := self.zahl(entity_id)) is None:
            return None
        zustand = self.hass.states.get(entity_id)
        einheit = str(zustand.attributes.get("unit_of_measurement") or "") if zustand else ""
        return wert / 1000 if einheit == "Wh" else wert

    def _lernen(self, jetzt: datetime) -> None:
        """Messwerte für die Prognosekorrektur und den Verlauf des Tages ablegen."""
        alt = self._aussen_alt()
        at = None if alt else self._aussen()
        self.temperatur.messen(jetzt, at)
        self.pv.prognose_merken(jetzt, self.kwh(self.konfig.get("pv")))
        self._pv_tag_merken(jetzt)
        if self.konfig.get("pv_ist"):
            self.pv.ist_merken(jetzt, self.kwh(self.konfig["pv_ist"]))
        self._tag_beginnen(jetzt.date().isoformat())
        stunde = self.verlauf["stunden"].setdefault(str(jetzt.hour), {})
        if alt:
            # Die Räume liefern weiter; die Außentemperatur dieser Stunde kommt mit dem nächsten Abruf.
            stunde.setdefault("raum", self._raum())
        elif stunde.get("at") is None:
            gedaempft = round(self.stufen[1], 2) if self.stufen else None
            stunde.update(at=at, raum=self._raum(), gedaempft=gedaempft)

    def _raum_verfolgen(self) -> None:
        if (raum := self._raum()) is None:
            return
        jetzt = dt_util.now()
        if self._fenster_bis and self._verlauf and raum > self._verlauf[-1][1] + RAUMANSTIEG_K:
            self._fenster_bis = None
        self._verlauf.append((jetzt.timestamp(), raum))
        if self.konfig.get("fenster_erkennung") and eingaben.temperatursturz(
            list(self._verlauf), self.werte.fenster_k_je_h
        ):
            self._fenster_bis = regel.nach_minuten(jetzt, FENSTER_DAUER_MIN)

    def _sturz_haelt(self, jetzt: datetime) -> bool:
        """Ob ein erkannter Temperatursturz noch als offenes Fenster gilt."""
        return regel.haelt(self._fenster_bis, jetzt)

    def _offene_fenster(self) -> list[tuple[datetime, str]]:
        """Beginn und Name je offenem Fensterkontakt; ein kurzer Aussetzer beginnt nicht von vorn."""
        offen = []
        for kennung in self.konfig["fenster"]:
            if (zustand := self.hass.states.get(kennung)) is None:
                continue
            if zustand.state == "on":
                seit = self._fenster_offen_seit.setdefault(kennung, zustand.last_changed)
                offen.append((seit, zustand.name))
            elif zustand.state == "off":
                self._fenster_offen_seit.pop(kennung, None)
        return offen

    def _abwesend(self, jetzt: datetime) -> bool | None:
        """Ob seit 30 Minuten alle weg sind; `None`, wenn in der Absenkung der Stand einer Person fehlt."""
        personen = self.konfig["personen"]
        zustaende = [z.state if (z := self.hass.states.get(p)) else "" for p in personen]
        if not personen or "home" in zustaende:
            self._weg_seit = None
            return False
        g = self.gedaechtnis
        abgesenkt = g.absenkung_art == regel.ABWESEND and regel.absenkung_laeuft(g, jetzt)
        if any(zustand in nachladen.UNGUELTIG for zustand in zustaende):
            self._weg_seit = None
            return None if abgesenkt else False
        # Eine laufende Absenkung belegt, dass die Wartezeit um war: nach einem Neustart oder fehlendem Stand.
        schon_weg = ABWESEND_NACH_MIN if abgesenkt else 0
        self._weg_seit = self._weg_seit or regel.nach_minuten(jetzt, -schon_weg)
        return regel.dauer(self._weg_seit, jetzt) >= timedelta(minutes=ABWESEND_NACH_MIN)

    def _pausenende_zaehlt(self) -> bool:
        """Ob der letzte Lauf das Ende der Heizpause zählte oder wegen der Haltezeit zurückhielt."""
        pause = self.gedaechtnis.absenkung_art == regel.PAUSE
        return pause and self.anstehend is not None and self.anstehend.pausenende

    @property
    def name(self) -> str:
        """Name des Heizkreises wie in der Geräteliste."""
        return geraetename(self.hass, self.device_id, self.entry_id, self._rohname)

    def _stundenwerte(self, jetzt: datetime) -> list[tuple[datetime, float | None]]:
        """Korrigierte Stundenprognose von heute und morgen, mit Zeitpunkt."""
        werte = []
        for tag in (jetzt.date(), jetzt.date() + timedelta(days=1)):
            for stunde, prognose in self.stundenprognose(tag, jetzt.date()).items():
                zeit = datetime.combine(tag, time(stunde), jetzt.tzinfo)
                werte.append((zeit, prognose["korrigiert"]))
        return werte

    def _at_vorstunde(self, jetzt: datetime) -> float | None:
        """AT zu Beginn der vorigen Stunde; um 0 Uhr die des Vortags von 23 Uhr."""
        heute = jetzt.date().isoformat()
        if self.verlauf.get("datum") != heute:
            return None
        if jetzt.hour == 0:
            tag, at = self._at_vor_mitternacht
            return at if tag == heute else None
        stunde = (self.verlauf.get("stunden") or {}).get(str(jetzt.hour - 1)) or {}
        return stunde.get("at")

    @staticmethod
    def _at_prognose(
        stundenwerte: list[tuple[datetime, float | None]], jetzt: datetime
    ) -> tuple[float, ...]:
        """Korrigierte AT der nächsten zwei vollen Stunden; fehlt eine, ist das Ergebnis leer."""
        je_stunde = {(zeit.date(), zeit.hour): wert for zeit, wert in stundenwerte}
        werte = []
        for abstand in (1, 2):
            zeit = jetzt + timedelta(hours=abstand)
            if (wert := je_stunde.get((zeit.date(), zeit.hour))) is None:
                return ()
            werte.append(float(wert))
        return tuple(werte)

    @staticmethod
    def _at_stunden(
        stundenwerte: list[tuple[datetime, float | None]], jetzt: datetime
    ) -> tuple[tuple[datetime, float], ...]:
        """Korrigierte AT von der laufenden Stunde bis zum Ende einer Vorgabe oder zu einer langen Lücke."""
        ende = regel.nach_minuten(jetzt, regel.MAX_MINUTEN)
        werte: list[tuple[datetime, float]] = []
        for zeit, wert in eingaben.stunden_ueberbruecken(stundenwerte):
            stunden = regel.dauer(jetzt, zeit) / timedelta(hours=1)
            if stunden <= -1:
                continue
            if zeit > ende or stunden > len(werte):
                break
            werte.append((zeit, wert))
        return tuple(werte)

    def _lage(self, jetzt: datetime) -> regel.Lage:
        messungen = self._messungen()
        if any(m.heizt for m in messungen):
            self.anforderung_zuletzt = jetzt
        raum = self._raum(messungen)
        at = self._aussen()
        frisch = (
            self._prognose_zeit is not None and jetzt - self._prognose_zeit <= PROGNOSE_MAX_ALTER
        )
        daten_ok = raum is not None and at is not None and frisch
        if daten_ok:
            self._daten_fehlen_seit = None
        elif self._daten_fehlen_seit is None:
            self._daten_fehlen_seit = jetzt
        # Genug Räume: mindestens die Hälfte der eingerichteten liefert einen Wert.
        if 2 * len(messungen) >= len(self.konfig["raeume"]) and messungen:
            self._raeume_fehlen_seit = None
        elif self._raeume_fehlen_seit is None:
            self._raeume_fehlen_seit = jetzt
        aufgang, untergang = self.sonne(jetzt.date())
        stundenwerte = self._stundenwerte(jetzt)
        offen = self._offene_fenster()
        lage = regel.Lage(
            jetzt=jetzt,
            at=at,
            at_gedaempft=self.stufen[1] if self.stufen else None,
            at_vor_einer_stunde=self._at_vorstunde(jetzt),
            soll=self._soll(jetzt),
            raeume=tuple((m.ist, m.ziel) for m in messungen if not m.aus),
            aus=tuple(m.ist for m in messungen if m.aus),
            raum_art=self.konfig["raum_art"],
            raeume_ohne_ofen=self._raeume_ohne_ofen(),
            ruhig=self._ruhig(jetzt),
            sonnenquote=self.sonnenquote(jetzt.date(), self.konfig.get("pv"), jetzt.date(), jetzt),
            mittel_heute=self.tagesmittel(jetzt.date(), jetzt.date()),
            mittel_morgen=self.tagesmittel(jetzt.date() + timedelta(days=1), jetzt.date()),
            minimum_bis_morgen=eingaben.minimum_bis_morgen(stundenwerte, jetzt),
            sonnenuntergang=untergang,
            betriebswahl=_ganzzahl(self._wert("/3/50/0")),
            betriebsart=_ganzzahl(self._wert("/2/9/0")),
            grenze_steuerung=self.grenze_heizbetrieb(),
            daten_ok=daten_ok,
            prognose_ok=frisch,
            daten_fehlen_seit=self._daten_fehlen_seit,
            raeume_fehlen_seit=self._raeume_fehlen_seit,
            fenster_offen=bool(offen) or self._sturz_haelt(jetzt),
            fenster_seit=min((seit for seit, _ in offen), default=None),
            fenster_namen=tuple(name for _, name in offen),
            abwesend=self._abwesend(jetzt),
            pausiert_bis=self.pausiert_bis,
            sonnenaufgang=aufgang,
            fruehester_beginn=dynamik.fruehester_beginn(self.werte, jetzt, aufgang),
            at_prognose=self._at_prognose(stundenwerte, jetzt),
            at_stunden=self._at_stunden(stundenwerte, jetzt),
            behaglichkeit=self._behaglichkeit(),
            grenze_absenk=self.grenze_absenk(),
            absenkbetrieb=self.absenkbetrieb(),
            infinity=self.infinity,
            absenkung_moeglich=self._wert("/2/10/0") is not None,
            restzeit=self._restzeit_jetzt(jetzt),
            at_steuerung=self._aussen_anlage(),
            vl_soll=self._wert("/1/2/0"),
            kreis_aus_seit=self._kreis_aus(jetzt),
            beobachten=self.beobachten,
            stumm=self._schweigt(),
            pausenende_zaehlt=self._pausenende_zaehlt(),
            **self._vorrang_lage(jetzt),
            **self._brand_lage(jetzt),
        )
        return replace(
            lage,
            vorhersage=self.vorhersage_fuer(jetzt, lage),
            modell_freigegeben=self.modell_steuert(),
            sonne_gelernt=self.sonne_gelernt(),
            tagessoll=self._tagessoll(lage.betriebswahl, jetzt),
        )
