"""Der zyklische Abruf einer Anlage."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
import traceback
from typing import TYPE_CHECKING

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client.antwortzeit import IM_ABRUF, Messreihe
from .client.lon_fehler import (
    ENDGUELTIG,
    LON_SENDER_WARTET,
    NACHFRAGE_S,
    ausfallgrund,
)
from .client.transport import host_trennen, netzadresse
from .const import (
    ABRUF_RESERVE,
    ABRUF_TIMEOUT,
    AUSFALL_NACH,
    AUTH_FEHLER_GRENZE,
    BACKOFF_MAX,
    DOMAIN,
    ERSTABRUF_TIMEOUT,
    MODULUHR_FRIST,
    NACHFASS_ANZAHL,
    NACHFASS_INTERVALL,
    UPDATE_INTERVAL,
)
from .error_texts import busausfall_gemeldet
from .exceptions import WindhagerError, mit_text
from .hinweise import eintragsbezug, hinweis_kennung
from .moduluhren import Uhrenpruefung
from .protokoll import Protokollbudget
from .schreibfolge import Schreibfolge
from .zirkulation import steht_still

if TYPE_CHECKING:
    from .verbindung_lauf import VerbindungLauf

FEHLER_ABRUF = "Unerwarteter Fehler beim Abruf von %s"
_LOGGER = logging.getLogger(__name__)


def _geraetelink(hass, entry, host: str) -> str:
    """Der Weg zum Gerät der Steuerung, nie ihre Adresse: Hinweise stehen in jedem Diagnose-Export."""
    seite = f"http://{netzadresse(host_trennen(host)[0], None)}"
    for geraet in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id):
        if geraet.configuration_url == seite:
            return f"/config/devices/device/{geraet.id}"
    return f"/config/integrations/integration/{DOMAIN}"


def stoerung_melden(
    hass, entry, host: str, label: str, fehler: BaseException | None = None
) -> None:
    """Ein Problem in die Reparaturen von Home Assistant eintragen.

    Eine Benachrichtigung verschwindet mit einem Klick und kommt nie
    wieder; ein Reparatureintrag bleibt stehen, bis das Problem weg ist,
    und löst sich von selbst auf, sobald die Anlage wieder antwortet.

    Eine LON-Bridge nennt den Grund; der Hinweis sagt dann, was genau zu tun ist.
    """
    texte = {"anlage": label or host}
    if grund := ausfallgrund(fehler):
        texte["geraet"] = _geraetelink(hass, entry, host)
    ir.async_create_issue(
        hass,
        DOMAIN,
        hinweis_kennung("nicht_erreichbar", host, entry.entry_id),
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=grund or "nicht_erreichbar",
        translation_placeholders=texte,
        **eintragsbezug(hass, entry.entry_id),
    )


def lon_zurueckgelesen(
    hass,
    entry,
    host: str,
    label: str,
    oid: str,
    vorher: str | None,
    soll: str,
    ist: str,
    gleich: bool,
) -> None:
    """Nach dem Schreiben über die LON-Bridge einen abweichenden Wert melden.

    Ein gelungenes Schreiben löscht die Meldung desselben Heizkreises.
    """
    kennung = hinweis_kennung("lon_zurueckgelesen", host, entry.entry_id)
    if gleich:
        offen = ir.async_get(hass).async_get_issue(DOMAIN, kennung)
        if offen is not None and (offen.data or {}).get("oid") == oid:
            ir.async_delete_issue(hass, DOMAIN, kennung)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        kennung,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="lon_zurueckgelesen",
        translation_placeholders={
            "anlage": label or host,
            "alt": vorher or "-",
            "soll": soll,
            "ist": ist,
        },
        data={"oid": oid},
        **eintragsbezug(hass, entry.entry_id),
    )


class WindhagerDataUpdateCoordinator(DataUpdateCoordinator):
    """Fragt eine Anlage zyklisch ab."""

    # Jede Anlage gehört zu einem Eintrag; die Basisklasse lässt ihn offen.
    config_entry: ConfigEntry

    def __init__(
        self,
        hass,
        client,
        entry,
        host,
        label,
        verbindung: VerbindungLauf,
        update_interval=UPDATE_INTERVAL,
    ):
        """Coordinator für genau eine Anlage."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {host}",
            config_entry=entry,
            update_interval=timedelta(seconds=update_interval),
            # Unveränderte Daten lösen keinen Durchlauf durch alle Entitäten
            # aus. Eine Anlage im Standby meldet minutenlang dieselben Werte –
            # bei dreistelliger Entitätszahl jedes Mal ein vollständiger
            # Rundlauf ohne Ergebnis.
            #
            # Achtung, das hat eine Nebenwirkung: Was sich nur *mit der Zeit*
            # ändert, darf nicht am Takt des Coordinators hängen. Die
            # optimistische Anzeige des Thermostats prüft ihren Ablauf deshalb
            # seither in der Eigenschaft selbst (`_optimistisch_gueltig`) und
            # nicht mehr nur beim Eintreffen neuer Daten.
            always_update=False,
        )
        self.client = client
        # Jedes Schreiben des Clients zeigt seinen Wert sofort und liest ihn samt Gruppe nach.
        self.schreibfolge = Schreibfolge(self)
        self.host = host
        self.label = label
        # Der gewählte Takt. Bei Störungen wird langsamer gefragt, danach
        # wieder genau hierauf zurückgestellt.
        self._takt = update_interval
        # Fehlschläge in Folge, gleich welcher Art; die erste Antwort setzt sie zurück.
        self._fehlschlaege = 0
        # Was die LON-Bridge beim letzten Fehlschlag als Ursache nannte.
        self.ausfallgrund: str | None = None
        # Ein Ausfall, den die LON-Bridge begründet hat.
        self._ausfall = False
        # Ob in dieser Fehlserie schon ein Neustart der Bridge verziehen ist.
        self._neustart = False
        # Fehler im eigenen Code, die schon mit Ablauf im Protokoll stehen.
        self._gemeldete_fehler: set[tuple[str, str, int | None]] = set()
        # Startet den Vollabzug, wenn sich der Aufbau der Anlage ändert; gesetzt beim Einbinden.
        self.bei_strukturaenderung: Callable[[], None] | None = None
        # Bewertet die Antwortzeiten nach jedem Abruf.
        self.verbindung = verbindung
        # Gehalten, solange ein Abruf läuft; `async_shutdown` wartet ihn damit ab.
        self._abruf_laeuft = asyncio.Lock()
        # Gesetzt, sobald seit dem Start ein voller Abruf im Bestand steht; ein Vorabstand zählt nicht.
        self.erste_antwort = asyncio.Event()
        # Ende des letzten gelungenen Abrufs; die ersten Fehlschläge lassen `last_update_success` wahr.
        self.gelesen_um: datetime | None = None
        # Der Bestand ohne Werte, mit dem eine stille Anlage beginnt.
        self._startbestand: dict | None = None
        # Die Frist des laufenden Abrufs; `async_shutdown` lässt sie bei einer stillen Anlage ablaufen.
        self._frist: asyncio.Timeout | None = None
        # Nur am InfoWIN Touch: zählt die Anfragen für dessen Zugriffsprotokoll.
        self.protokoll: Protokollbudget | None = None
        self._uhrenpruefung = Uhrenpruefung()

    @property
    def takt(self) -> int:
        """Das gewählte Abfrageintervall in Sekunden, ohne Rückfall nach Fehlschlägen."""
        return int(self._takt)

    @callback
    def ohne_antwort_starten(self) -> None:
        """Mit der gespeicherten Geräteliste ohne Werte beginnen, solange die Anlage schweigt.

        Die Liste hält die Entitäten fest; bis zur ersten Antwort sind sie „nicht verfügbar“.
        """
        self.data = self._startbestand = {
            "devices": self.client.geraeteliste,
            "oids": {},
            "objects": {},
            "status": {},
        }
        self.last_update_success = False

    @callback
    def _async_refresh_finished(self) -> None:
        """Den ersten vollen Abruf melden, sobald seine Werte im Bestand stehen."""
        super()._async_refresh_finished()
        if self.erste_antwort.is_set() or not self.last_update_success or self._fehlschlaege:
            return
        self.erste_antwort.set()
        # Gleicht der Abruf dem Vorabstand, weckte Home Assistant die Wartenden nicht.
        self.async_update_listeners()

    @property
    def _ohne_werte(self) -> bool:
        """Ob es keinen gelesenen Stand gibt; die Geräteliste allein ist keiner."""
        return not self.data or self.data is self._startbestand

    def _rueckfall_s(self) -> int:
        """Nach jedem Fehlschlag in Folge den Abstand verdoppeln, sonst der gewählte Takt.

        Eine Anlage, die nicht antwortet, antwortet auch dreißig Sekunden
        später nicht – sie bekommt dann aber trotzdem alle dreißig Sekunden
        eine volle Runde Anfragen. Ist die Steuerung nur überlastet, hält der
        gleichbleibende Takt sie genau darin fest.

        Nennt eine LON-Bridge den Grund, belastet die Frage die Anlage nicht. Im gewählten Takt
        sieht der Nutzer gleich, dass sein Handgriff geholfen hat. Schweigt die Bridge oder der Bus
        oder hört sie erst mit, folgt die Frage schneller, bis der Ausfall feststeht; sonst stünden
        alte Werte lange wie neue da.
        """
        if self.ausfallgrund in NACHFRAGE_S and not self._ausfall:
            return min(self._takt, NACHFRAGE_S[self.ausfallgrund])
        if not self._fehlschlaege or self.ausfallgrund:
            return self._takt
        return max(self._takt, min(self._takt * 2**self._fehlschlaege, BACKOFF_MAX))

    def _abstand_setzen(self, budget_s: int | None) -> None:
        """Den Abstand bis zum nächsten Abruf einmal bilden; am Touch mindestens den des Budgets."""
        neu = timedelta(seconds=max(self._rueckfall_s(), budget_s or 0))
        if self.update_interval != neu:
            _LOGGER.debug("Abruf von %s alle %d s", self.host, neu.total_seconds())
            self.update_interval = neu

    def _fehler_protokollieren(self, satz: str, fehler: Exception) -> None:
        """Einen Fehler im eigenen Code einmal mit Ablauf melden, bei jedem weiteren Abruf nur auf Debug."""
        ablauf = traceback.extract_tb(fehler.__traceback__)
        merkmal = (satz, type(fehler).__name__, ablauf[-1].lineno if ablauf else None)
        stufe = logging.DEBUG if merkmal in self._gemeldete_fehler else logging.ERROR
        self._gemeldete_fehler.add(merkmal)
        _LOGGER.log(stufe, satz, self.host, exc_info=True)

    def _hinweis_kennung(self, art: str) -> str:
        return hinweis_kennung(art, self.host, self.config_entry.entry_id)

    def _ausfallgrund_merken(self, fehler: BaseException) -> None:
        """Den Grund festhalten; wechselt er im Ausfall, erfährt es sonst niemand."""
        neu = ausfallgrund(fehler)
        if neu != self.ausfallgrund and not self.last_update_success:
            # Beim zweiten Fehlschlag in Folge weckt Home Assistant die Zuhörer nicht mehr.
            self.hass.loop.call_soon(self.async_update_listeners)
        if neu == LON_SENDER_WARTET and self.last_update_success and not self._neustart:
            # Die Bridge ist nach einem Neustart zurück; was davor war, zählt einmal nicht mit.
            self._neustart = True
            self._fehlschlaege = 1
        self.ausfallgrund = neu

    def _ist_ausfall(self) -> bool:
        """Ob der Fehlschlag die Werte kostet; mit Bridge gilt das dann bis zum nächsten gelungenen Abruf."""
        if self._fehlschlaege < AUSFALL_NACH and self.ausfallgrund not in ENDGUELTIG:
            return self._ausfall
        self._ausfall = self._ausfall or self.ausfallgrund is not None
        return True

    def _stoerung_melden(self, fehler: BaseException) -> None:
        stoerung_melden(self.hass, self.config_entry, self.host, self.label, fehler)

    def _stoerung_zuruecknehmen(self) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, self._hinweis_kennung("nicht_erreichbar"))

    def _zirkulation_pruefen(self, daten: dict) -> None:
        """Ein Reparatureintrag, solange die Zirkulationspumpe nach ihren Schaltzeiten nie läuft."""
        stillstand = steht_still(daten)
        if stillstand is None:
            return
        kennung = self._hinweis_kennung("zirkulation_ohne_ein")
        if not stillstand:
            ir.async_delete_issue(self.hass, DOMAIN, kennung)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            kennung,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="zirkulation_ohne_ein",
            translation_placeholders={"anlage": self.label or self.host},
            **eintragsbezug(self.hass, self.config_entry.entry_id),
        )

    def _stumme_module_melden(self, daten: dict) -> None:
        """Ein Reparatureintrag, solange Module nicht antworten; die Steuerung kann das mit AL 186 selbst melden."""
        kennung = self._hinweis_kennung("modul_stumm")
        module = daten.get("stumme_module") or {}
        if not module or busausfall_gemeldet(daten):
            ir.async_delete_issue(self.hass, DOMAIN, kennung)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            kennung,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="modul_stumm",
            translation_placeholders={
                "anlage": self.label or self.host,
                "module": ", ".join(module.values()),
            },
            **eintragsbezug(self.hass, self.config_entry.entry_id),
        )

    def _strukturaenderung_weitergeben(self) -> None:
        """Eine geänderte Anlagenstruktur an den Vollabzug weiterreichen.

        Ohne Empfänger bleibt die Meldung beim Client, bis einer angeschlossen ist.
        """
        if self.bei_strukturaenderung is not None and self.client.strukturaenderung_abholen():
            self.bei_strukturaenderung()

    async def _async_update_data(self):
        """Werte der Anlage holen; danach die Verbindung bewerten, auch nach einem Fehlschlag."""
        async with self._abruf_laeuft:
            erfolgreich = False
            vorher = self.client.anfragen_im_abruf
            try:
                erster = not self.erste_antwort.is_set()
                daten = await self._abrufen()
                # Ein einzelner Fehlschlag liefert alte Werte; gelungen ist nur ein Abruf ohne ihn.
                erfolgreich = self._fehlschlaege == 0
                if erfolgreich:
                    self.gelesen_um = dt_util.now()
                if erfolgreich and not self._ohne_werte:
                    # Wer ab hier schreibt oder nachliest, ändert schon den neuen Stand.
                    self.data = daten
                    if not erster:
                        await self._moduluhren_pruefen(daten)
                return daten
            finally:
                self._verbindung_bewerten(erfolgreich)
                self._abstand_setzen(await self._protokoll_fuehren(vorher))

    async def _moduluhren_pruefen(self, daten: dict) -> None:
        """Moduluhren gegen Home Assistant, mit eigener Frist; ein Fehler hier kostet den Abruf nicht."""
        try:
            async with asyncio.timeout(MODULUHR_FRIST):
                await self._uhrenpruefung.pruefen(
                    self.hass,
                    self.config_entry.entry_id,
                    self.host,
                    self.label or self.host,
                    self.client,
                    daten,
                )
        except Exception as fehler:
            _LOGGER.debug("Moduluhren von %s nicht geprüft: %s", self.host, fehler)

    async def _protokoll_nachholen(self) -> None:
        """Das Budget anlegen, sobald die Steuerung als InfoWIN Touch bekannt ist.

        Es zählt ab dem Start des Clients, also auch die Anfragen des Einrichtens.
        """
        if self.protokoll is None and self.client.ist_touch:
            self.protokoll = await Protokollbudget.laden(
                self.hass, self.config_entry.entry_id, self.host, self.label, self.client
            )
            self.client.zugriffsprotokoll = self.protokoll

    async def _protokoll_fuehren(self, vorher: int) -> int | None:
        """Am Touch jede Anfrage zählen; zurück kommt im Schongang der Abstand des Budgets, sonst None.

        Nur die Anfragen des Durchlaufs strecken ihn. Ein Fehler hier verdeckt das Ergebnis nicht.
        """
        try:
            await self._protokoll_nachholen()
            if self.protokoll is None:
                return None
            self.protokoll.nachfuehren()
            if not self.protokoll.unter_budget:
                return None
            return self.protokoll.abstand(self.client.anfragen_im_abruf - vorher, self._takt)
        except Exception as err:
            self._fehler_protokollieren("Zählung für das Zugriffsprotokoll von %s gescheitert", err)
            return None

    async def async_shutdown(self) -> None:
        """Keine neuen Abrufe mehr starten, einen laufenden abwarten, das Budget sichern.

        Vor der ersten Antwort hat ein Abruf Minuten Zeit; darauf wartet das Entladen nicht.

        Sofort gespeichert: Ein verzögerter Schreibauftrag überschriebe sonst den nächsten Start.
        Nur einmal: Home Assistant ruft beim Entladen erneut auf, dann kann der Zähler weiter sein.
        """
        if self._shutdown_requested:
            return
        await super().async_shutdown()
        # Eine abgelaufene Frist lässt sich nicht mehr verschieben; ihr Abruf endet ohnehin gerade.
        frist = self._frist
        if frist is not None and not frist.expired() and not self.erste_antwort.is_set():
            frist.reschedule(self.hass.loop.time())
        async with self._abruf_laeuft:
            pass
        try:
            await self._protokoll_nachholen()
            if self.protokoll is not None:
                await self.protokoll.async_entladen()
        except Exception:
            _LOGGER.exception("Zähler des Zugriffsprotokolls von %s nicht gespeichert", self.host)

    def _verbindung_bewerten(self, erfolgreich: bool) -> None:
        """Ein Fehler hier darf das Ergebnis des Abrufs nicht verdecken."""
        messreihe = getattr(self.client, "messreihe", None)
        if not isinstance(messreihe, Messreihe):
            return
        try:
            self.verbindung.nach_abruf(messreihe, self.client.noch_offen, erfolgreich)
        except Exception as err:
            self._fehler_protokollieren("Bewertung der Verbindung zu %s gescheitert", err)

    async def _gemessen_abrufen(self, budget: float):
        """Der Abruf selbst; nur seine Anfragen zählen für die Antwortzeit."""
        token = IM_ABRUF.set(True)
        try:
            return await self.client.fetch_all(budget=budget)
        finally:
            IM_ABRUF.reset(token)

    def _letzter_stand(self) -> dict:
        """Die zuletzt gelesenen Werte mit der Geräteliste, die jetzt gilt.

        Die Liste ist kein Messwert: Nach einem Einlesen darf sie nicht veralten.
        """
        return {**self.data, "devices": self.client.geraeteliste}

    async def _abrufen(self):
        """Werte der Anlage holen."""
        # Mehrere abgewiesene Anfragen hintereinander heißen: Das Passwort
        # stimmt nicht mehr. Home Assistant fragt dann von sich aus danach,
        # statt die Anlage still als „nicht verfügbar" stehen zu lassen.
        if self.client.auth_errors >= AUTH_FEHLER_GRENZE:
            if not self.last_update_success and not isinstance(
                self.last_exception, ConfigEntryAuthFailed
            ):
                # Nach einem Ausfall weckt Home Assistant die Zuhörer beim nächsten Fehler nicht.
                self.hass.loop.call_soon(self.async_update_listeners)
            raise mit_text(ConfigEntryAuthFailed, "anmeldung_abgewiesen", anlage=self.host)
        fenster = ERSTABRUF_TIMEOUT if self.client.erster_abruf else ABRUF_TIMEOUT
        try:
            # Der Abruf bekommt sein Zeitfenster mit und hört von selbst
            # rechtzeitig auf. Die Zeitüberschreitung bleibt der Notnagel für
            # eine Anlage, die gar nicht mehr antwortet.
            async with asyncio.timeout(fenster) as self._frist:
                data = await self._gemessen_abrufen(fenster - ABRUF_RESERVE)
                self._strukturaenderung_weitergeben()
                self._fehlschlaege = 0
                if self._ausfall and self.verbindung:
                    self.verbindung.ausfall_vorbei(self.client.messreihe)
                self.ausfallgrund = None
                self._ausfall = self._neustart = False
                self._gemeldete_fehler = {m for m in self._gemeldete_fehler if m[0] != FEHLER_ABRUF}
                self._stoerung_zuruecknehmen()
                self._zirkulation_pruefen(data)
                self._stumme_module_melden(data)
                return data
        except TimeoutError as err:
            self._fehlschlaege += 1
            self._ausfallgrund_merken(err)
            # Ausfall und Rückkehr schreibt Home Assistant je einmal, sobald die Werte wegfallen.
            _LOGGER.debug(
                "Zeitüberschreitung beim Abruf von %s (Versuch %d)", self.host, self._fehlschlaege
            )
            if self._ist_ausfall():
                self._stoerung_melden(err)
                raise mit_text(
                    UpdateFailed, "antwortet_nicht", anlage=self.host, fehler=err
                ) from err
            # Ein verpasster Abruf lässt die zuletzt gelesenen Werte stehen. Gibt es
            # noch keine, bleibt es ein Fehlschlag: Ein leeres Ergebnis als Erfolg zeigte
            # jedem Leser eine Anlage ohne Datenpunkte, und die Entitäten würden stillgelegt.
            if self._ohne_werte:
                raise mit_text(UpdateFailed, "keine_werte", anlage=self.host, fehler=err) from err
            return self._letzter_stand()
        except ConfigEntryAuthFailed:
            raise
        except (aiohttp.ClientError, OSError, WindhagerError) as err:
            self._fehlschlaege += 1
            self._ausfallgrund_merken(err)
            _LOGGER.debug("Fehler beim Abruf von %s: %s", self.host, err)
            if self._ist_ausfall():
                self._stoerung_melden(err)
                raise mit_text(
                    UpdateFailed, "abfrage_fehler", anlage=self.host, fehler=err
                ) from err
            # Ein einzelner Fehlschlag lässt die zuletzt gelesenen Werte stehen.
            # Alle Entitäten für einen Takt auf „nicht verfügbar" zu setzen
            # reißt jede Statistik auf. Ohne Werte bleibt es ein Fehlschlag.
            if self._ohne_werte:
                raise mit_text(
                    UpdateFailed, "abfrage_fehler", anlage=self.host, fehler=err
                ) from err
            return self._letzter_stand()
        except Exception as err:
            # Ein Fehler im eigenen Code ist kein Ausfall der Anlage: kein Zählen, keine Störung.
            self._fehler_protokollieren(FEHLER_ABRUF, err)
            raise mit_text(UpdateFailed, "abfrage_fehler", anlage=self.host, fehler=err) from err
        finally:
            self._frist = None

    @callback
    def wert_uebernehmen(self, oid: str, wert: str | None) -> None:
        """Einen anderswo gelesenen Wert des Abrufplans in den Bestand legen und die Zuhörer wecken."""
        if oid not in self.client.abrufplan or self.data is None:
            return
        # Ein kurz zuvor geschriebener Wert läge sonst beim nächsten Durchlauf wieder darüber.
        self.client._vorgemerkt.pop(oid, None)
        self.client._gelesenes_uebernehmen([(oid, wert)], nur_plan=True)
        self.data.setdefault("oids", {})[oid] = wert
        self.async_update_listeners()

    async def werte_nachlesen(self, oids: list[str]) -> dict | None:
        """Einzelne Adressen sofort lesen und in den Bestand legen; None bei Fehlschlag.

        Geweckt werden nur die Zuhörer – kein Durchlauf durch die ganze Anlage.
        """
        try:
            gelesen = await self.client.fetch_oids(oids)
        except Exception as err:
            # Nachlesen ist eine Beschleunigung: Der reguläre Durchlauf holt den Wert ohnehin.
            _LOGGER.debug("Gezieltes Nachlesen von %s fehlgeschlagen: %s", oids, err)
            return None
        if gelesen and self.data is not None:
            self.data.setdefault("oids", {}).update(gelesen)
            self.async_update_listeners()
        return gelesen

    def nachfassen(
        self,
        oids: list[str],
        anzahl: int = NACHFASS_ANZAHL,
        abstand: float = NACHFASS_INTERVALL,
    ) -> None:
        """Adressen außerhalb des Takts nachlesen, `anzahl` Mal im `abstand`.

        Als Aufgabe des Eintrags: Beim Entladen bricht Home Assistant sie ab.
        """
        self.config_entry.async_create_background_task(
            self.hass,
            self._nachfass_lauf(list(oids), anzahl, abstand),
            name=f"{DOMAIN}_nachfassen_{self.host}",
        )

    def meldungen_nachfassen(
        self, anzahl: int = NACHFASS_ANZAHL, abstand: float = NACHFASS_INTERVALL
    ) -> None:
        """Nach einer Aktion die Meldungsliste sofort und danach kurz engmaschig neu lesen."""
        self.config_entry.async_create_background_task(
            self.hass, self._meldungen_lauf(anzahl, abstand), name=f"{DOMAIN}_meldungen_{self.host}"
        )

    async def _meldungen_lauf(self, anzahl: int, abstand: float) -> None:
        vorher = (self.data or {}).get("stoerspeicher")
        for runde in range(anzahl):
            if runde:
                await asyncio.sleep(abstand)
            try:
                status, liste = await self.client.meldungsliste_nachlesen()
            except Exception as err:
                # Nachlesen beschleunigt nur; der reguläre Durchlauf holt die Liste ohnehin.
                _LOGGER.debug("Meldungsliste nicht nachlesbar: %s", err)
                return
            if self.data is not None:
                self.data["status"] = status
                self.data["stoerspeicher"] = liste
                self.async_update_listeners()
            if liste != vorher:
                return

    async def _nachfass_lauf(self, oids: list[str], anzahl: int, abstand: float) -> None:
        for _ in range(anzahl):
            await asyncio.sleep(abstand)
            if await self.werte_nachlesen(oids) is None:
                return
