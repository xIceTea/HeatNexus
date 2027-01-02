"""Alle Automatiken: Einstellungen und Zustand im Store, Start und Stopp je Eintrag.

Die Einstellungen liegen bewusst nicht in Subeinträgen: Deren Änderung weckt
die Update-Listener des Eintrags und kann die ganze Integration neu laden.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from types import MappingProxyType
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from ..const import (
    AUTOMATIK_GERAET_ENDUNG,
    DOMAIN,
    SIGNAL_NEUE_ENTITAETEN,
    SUBEINTRAG_AUTOMATIK,
)
from ..hinweise import hinweis_kennung
from ..registrierung import (
    geraet_suchen,
    geraetename,
    in_untereintrag_verschieben,
    untereintraege,
)
from ..sparbestand import AUTOMATIK, aus_der_anlage
from ..speicher import ablegen, datei_sichern
from ..texte import woerterbuch, woerterbuch_des_eintrags
from . import konfig as konfig_modul
from . import lernablage, prognoseablage, ruecknahme
from .laufzeit import SIGNAL_AKTUALISIERT, Laufzeit
from .regel import NUR_WW

_LOGGER = logging.getLogger(__name__)

STORE_KEY = f"{DOMAIN}.automatik"
STORE_VERSION = 1
SPEICHER_VERZOEGERUNG_S = 30
# Läufe ohne neuen Zustand ändern nur Verlauf und Messwerte; die gehen gesammelt in den Store.
SPEICHER_RUHIG_S = 600
DATEN_SCHLUESSEL = f"{DOMAIN}_automatik"
SIGNAL_NEU = f"{DOMAIN}_automatik_neu_{{}}"
DOMAENE_JE_ART = {
    "modus": "select",
    "ausrichtung": "select",
    "zustand": "sensor",
    "empfehlung": "sensor",
    "empfehlung_uebernehmen": "button",
    "empfehlung_verwerfen": "button",
    "gedaempft": "sensor",
    "heizgrenze": "sensor",
    "abweichung": "sensor",
    "sonnenquote": "sensor",
    "auskuehlzeit": "sensor",
    "eingriffe": "sensor",
    "letzter_eingriff": "sensor",
    "naechste_entscheidung": "sensor",
    "stoerung": "binary_sensor",
}
ARTEN = tuple(DOMAENE_JE_ART)
SYSTEM_DOMAENE = {
    "status": "sensor",
    "automatiken": "sensor",
    "eingriffe": "sensor",
    "letzter_eingriff": "sensor",
    "naechste_entscheidung": "sensor",
    "stoerung": "binary_sensor",
    "prognose": "binary_sensor",
    "sonnentag_heute": "sensor",
    "nur_ww_heute": "sensor",
    "vorrang_heute": "sensor",
    "absenkung_bis": "sensor",
    "modus_seit": "sensor",
    "raeume": "sensor",
    "prognose_max": "sensor",
    "prognose_mittel": "sensor",
    "prognosekorrektur": "sensor",
    "sonnentag_aktiv": "binary_sensor",
    "nur_ww_aktiv": "binary_sensor",
    "ueber_heizgrenze": "binary_sensor",
}
# Mehrere Heizkreise teilen sich meist eine Wetter-Entität; gefragt wird sie einmal.
PROGNOSE_GUELTIG = timedelta(minutes=50)


def verwaltung_holen(hass: HomeAssistant) -> Verwaltung:
    """Die eine Verwaltung je Home-Assistant-Instanz."""
    if (verwaltung := hass.data.get(DATEN_SCHLUESSEL)) is None:
        verwaltung = hass.data[DATEN_SCHLUESSEL] = Verwaltung(hass)
    return verwaltung


AUTOMATIK_MARKE = "-automatik-"


def system_kennung(entry_id: str) -> str:
    """Kennung des System-Geräts „HeatNexus Automatik“ eines Eintrags."""
    return f"{entry_id}{AUTOMATIK_GERAET_ENDUNG}"


def system_unique_id(entry_id: str, art: str) -> str:
    """Kennung einer System-Entität; die Marke `-automatik-` kennt auch die Suche nach Verwaisten."""
    return f"{entry_id}{AUTOMATIK_MARKE}system-{art}"


def geraet_kennung(device_id: str) -> str:
    """Kennung des Automatik-Geräts eines Heizkreises."""
    return f"{device_id}{AUTOMATIK_GERAET_ENDUNG}"


def unique_id(device_id: str, art: str) -> str:
    """Kennung einer Automatik-Entität; hängt an der Kennung des Heizkreises."""
    return f"{device_id}{AUTOMATIK_MARKE}{art}"


def _geraete_umhaengen(register: dr.DeviceRegistry, entry: ConfigEntry, sub_id: str) -> None:
    """Automatik-Geräte vom Haupteintrag in den Untereintrag verschieben.

    Hängt ein Gerät an beiden, steht es zweimal in der Übersicht der Integration.
    """
    for geraet in dr.async_entries_for_config_entry(register, entry.entry_id):
        zuordnung = untereintraege(geraet, entry.entry_id)
        if None not in zuordnung or not any(
            bereich == DOMAIN and str(wert).endswith(AUTOMATIK_GERAET_ENDUNG)
            for bereich, wert in geraet.identifiers
        ):
            continue
        in_untereintrag_verschieben(register, geraet, entry.entry_id, sub_id)


def _normalisiert(roh: Any) -> dict[str, Any]:
    """Nur Heizkreise mit Einstellungen als Zuordnung; Fremdes fällt weg und steht im Protokoll."""
    heizkreise = roh.get("heizkreise") if isinstance(roh, dict) else None
    ergebnis: dict[str, Any] = {}
    for device_id, eintrag in (heizkreise if isinstance(heizkreise, dict) else {}).items():
        if not isinstance(eintrag, dict) or not isinstance(eintrag.get("konfig"), dict):
            _LOGGER.warning("Automatik: unlesbarer Eintrag %s im Store verworfen", device_id)
            continue
        zustand = eintrag.get("zustand")
        ergebnis[str(device_id)] = {
            **eintrag,
            "zustand": zustand if isinstance(zustand, dict) else {},
        }
    return {"heizkreise": ergebnis}


def _kurve_zusammenfuehren(
    alt: dict[str, Any], aenderung: dict[str, Any], jetzt: datetime
) -> dict[str, Any]:
    """Felder der Heizkurve einzeln übernehmen; beim Einschalten beginnen die sieben Tage „hätte“.

    Ein Nachspiel gehört zu seinem Beginn; beim Einschalten entfällt es und läuft neu.
    """
    if not isinstance(aenderung.get("heizkurve"), dict):
        return aenderung
    vorher = konfig_modul.heizkurve(alt.get("heizkurve"))
    neu = {**vorher, **aenderung["heizkurve"]}
    if neu.get("aktiv") and not vorher["aktiv"]:
        neu["seit"] = jetzt.isoformat()
        neu.pop("vorlauf", None)
    return {**aenderung, "heizkurve": neu}


class _AutomatikStore(Store[dict[str, Any]]):
    """Eine andere Fassung des Stores geht durch dieselbe Prüfung wie jeder Ladevorgang."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]
    ) -> dict[str, Any]:
        return _normalisiert(old_data)


class Verwaltung:
    """Hält die Laufzeiten und den gemeinsamen Store."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store = _AutomatikStore(hass, STORE_VERSION, STORE_KEY)
        self._lade_sperre = asyncio.Lock()
        self._daten: dict[str, Any] = {"heizkreise": {}}
        self._geladen = False
        self._geplant = False
        self.laufzeiten: dict[str, Laufzeit] = {}
        self._prognose_store: Store = prognoseablage.ablage(hass)
        self._prognosen: prognoseablage.Prognosen = {}
        self._prognose_sperre = asyncio.Lock()
        # Je Wetter-Entität und Vorhersageart der letzte Fehler, bis ein Abruf gelingt.
        self.prognose_fehler: dict[tuple[str, str], tuple[datetime, str]] = {}
        # Je Heizkreis eine Sperre: Zwei Änderungen zugleich rechneten sonst mit demselben alten Stand.
        self._sperren: dict[str, asyncio.Lock] = {}
        # Heizkreise, deren Automatik gerade gelöscht wird; das Einlesen startet dort keine neue.
        self._wird_entfernt: set[str] = set()

    async def laden(self) -> None:
        """Den Store einmal lesen; zwei Einträge, die zugleich starten, warten aufeinander."""
        async with self._lade_sperre:
            if self._geladen:
                return
            self._daten = _normalisiert(await self._roh_laden())
            # Gespeichertes geht noch einmal durch die Prüfung; neue Regeln gelten auch für Altes.
            for eintrag in self._daten["heizkreise"].values():
                if neu := konfig_modul.pruefen(
                    eintrag["konfig"], eintrag["konfig"].get("eigene") or ()
                ):
                    eintrag["konfig"] = neu
            self._prognosen = await prognoseablage.laden(self._prognose_store)
            self._geladen = True

    async def _roh_laden(self) -> Any:
        """Der Inhalt des Stores; ist er unlesbar, bleibt eine Kopie und die Automatik beginnt leer."""
        try:
            return await self._store.async_load()
        except Exception:  # eine unlesbare Datei darf das Setup nicht verhindern
            _LOGGER.exception("Automatik: Store %s unlesbar, beginne ohne Einstellungen", STORE_KEY)
        try:
            await self.hass.async_add_executor_job(datei_sichern, self._store.path)
        except OSError as fehler:
            _LOGGER.error("Automatik: Store %s nicht gesichert: %s", STORE_KEY, fehler)
        return None

    @callback
    def speichern(self) -> None:
        """Verzögert sichern; viele Läufe kurz hintereinander ergeben einen Schreibvorgang."""
        self._geplant = True
        self._store.async_delay_save(self._abzug, SPEICHER_VERZOEGERUNG_S)

    @callback
    def speichern_sofort(self) -> None:
        """Gleich sichern, was nach einem Absturz sonst niemand mehr weiß.

        `async_delay_save` hielte sich auch mit 0 an einen früher gesetzten, späteren Termin.
        """
        self.hass.async_create_task(self._schreiben(), "heatnexus automatik speichern")

    async def _schreiben(self) -> None:
        """Ersetzt einen wartenden Schreibvorgang, daher immer mit dem Stand aller Heizkreise."""
        await ablegen(self._store, self._abzug())

    @callback
    def speichern_ruhig(self) -> None:
        """Gedrosselt sichern; ein schon geplanter Schreibvorgang nimmt es mit."""
        if self._geplant:
            return
        self._geplant = True
        self._store.async_delay_save(self._abzug, SPEICHER_RUHIG_S)

    def _abzug(self) -> dict[str, Any]:
        self._geplant = False
        for device_id, laufzeit in self.laufzeiten.items():
            if eintrag := self._daten["heizkreise"].get(device_id):
                eintrag["zustand"] = laufzeit.als_dict()
        return self._daten

    @property
    def geladen(self) -> bool:
        return self._geladen

    def kennungen(self, entry_id: str) -> dict[str, str]:
        """Kennung -> Domäne jeder Automatik-Entität eines Eintrags, System eingeschlossen."""
        kreise = {
            unique_id(device_id, art): DOMAENE_JE_ART[art]
            for device_id, eintrag in self._daten["heizkreise"].items()
            if (eintrag.get("konfig") or {}).get("entry_id") == entry_id
            for art in ARTEN
        }
        if not kreise:
            return {}
        return kreise | {system_unique_id(entry_id, art): d for art, d in SYSTEM_DOMAENE.items()}

    @staticmethod
    def subeintrag(entry: ConfigEntry) -> str | None:
        """Der Untereintrag, der die Geräte der Automatik bündelt; ohne ihn None."""
        return next(
            (
                sub.subentry_id
                for sub in (entry.subentries or {}).values()
                if sub.subentry_type == SUBEINTRAG_AUTOMATIK
            ),
            None,
        )

    def _subeintrag_anlegen(self, entry: ConfigEntry) -> str:
        """Nur ein Behälter für die Geräte: die Einstellungen bleiben im Store."""
        if (vorhanden := self.subeintrag(entry)) is not None:
            return vorhanden
        sub = ConfigSubentry(
            data=MappingProxyType({}),
            subentry_type=SUBEINTRAG_AUTOMATIK,
            title="HeatNexus Automatik",
            unique_id=SUBEINTRAG_AUTOMATIK,
        )
        self.hass.config_entries.async_add_subentry(entry, sub)
        return sub.subentry_id

    def _system_anlegen(self, entry: ConfigEntry) -> None:
        sub_id = self._subeintrag_anlegen(entry)
        register = dr.async_get(self.hass)
        # Erst umhängen: Ein vorhandenes Gerät darf `async_get_or_create` nicht stillschweigend verschieben.
        _geraete_umhaengen(register, entry, sub_id)
        register.async_get_or_create(
            config_entry_id=entry.entry_id,
            config_subentry_id=sub_id,
            identifiers={(DOMAIN, system_kennung(entry.entry_id))},
            name=woerterbuch(self.hass)("HeatNexus Automatik"),
            manufacturer="HeatNexus",
            model=woerterbuch(self.hass)("Automatik-System"),
        )

    def _system_entfernen(self, entry_id: str) -> None:
        """Mit der letzten Automatik des Eintrags gehen System-Entitäten und -Gerät."""
        register = er.async_get(self.hass)
        for art, domaene in SYSTEM_DOMAENE.items():
            kennung = system_unique_id(entry_id, art)
            if entity_id := register.async_get_entity_id(domaene, DOMAIN, kennung):
                register.async_remove(entity_id)
        geraete = dr.async_get(self.hass)
        if geraet := geraet_suchen(geraete, system_kennung(entry_id), entry_id):
            geraete.async_remove_device(geraet.id)
        if (entry := self.hass.config_entries.async_get_entry(entry_id)) and (
            sub_id := self.subeintrag(entry)
        ):
            self.hass.config_entries.async_remove_subentry(entry, sub_id)

    def eingerichtet(self, entry_id: str) -> list[str]:
        """Die Heizkreise des Eintrags, für die eine Automatik eingerichtet ist."""
        return [
            device_id
            for device_id, eintrag in self._daten["heizkreise"].items()
            if (eintrag.get("konfig") or {}).get("entry_id") == entry_id
        ]

    def konfigurationen(self) -> list[tuple[str, dict[str, Any]]]:
        """Heizkreis und Einstellungen jeder gespeicherten Automatik."""
        return [
            (device_id, eintrag["konfig"])
            for device_id, eintrag in self._daten["heizkreise"].items()
            if isinstance(eintrag, dict) and isinstance(eintrag.get("konfig"), dict)
        ]

    def konfig(self, device_id: str) -> dict[str, Any] | None:
        """Die gespeicherten Einstellungen eines Heizkreises."""
        eintrag = self._daten["heizkreise"].get(device_id)
        return eintrag.get("konfig") if eintrag else None

    @staticmethod
    def heizkreise(entry: ConfigEntry) -> list[tuple[Any, dict[str, Any]]]:
        """Alle Heizkreise eines Eintrags: Coordinator und Klima-Beschreibung."""
        daten = getattr(entry, "runtime_data", None) or {}
        treffer: list[tuple[Any, dict[str, Any]]] = []
        for coordinator in (daten.get("coordinators") or {}).values():
            for beschreibung in (coordinator.data or {}).get("devices", []):
                if beschreibung.get("type") == "climate" and beschreibung.get("device_id"):
                    treffer.append((coordinator, beschreibung))
        return treffer

    async def prognose(self, wetter: str, art: str) -> list[dict[str, Any]] | None:
        """Vorhersage einer Wetter-Entität, kurz zwischengespeichert; ein Fehler steht in `prognose_fehler`."""
        async with self._prognose_sperre:
            jetzt = dt_util.now()
            treffer = self._prognosen.get((wetter, art))
            # Eine leere gesicherte Vorhersage gilt nicht als Treffer.
            if treffer and treffer[1] and jetzt - treffer[0] < PROGNOSE_GUELTIG:
                return treffer[1]
            try:
                antwort = await self.hass.services.async_call(
                    "weather",
                    "get_forecasts",
                    {"entity_id": wetter, "type": art},
                    blocking=True,
                    return_response=True,
                )
            except HomeAssistantError as fehler:
                # Einmal als Warnung, danach leise, bis die Entität wieder liefert.
                _LOGGER.log(
                    logging.DEBUG if (wetter, art) in self.prognose_fehler else logging.WARNING,
                    "Automatik: %s liefert keine Vorhersage (%s): %s",
                    wetter,
                    art,
                    fehler,
                )
                self.prognose_fehler[(wetter, art)] = (jetzt, str(fehler) or type(fehler).__name__)
                return None
            self.prognose_fehler.pop((wetter, art), None)
            daten = list(((antwort or {}).get(wetter) or {}).get("forecast") or [])
            if not daten:
                # Template-Wetter rechnet erst nach dem Start; leer heißt: noch keine Vorhersage.
                return None
            self._prognosen[(wetter, art)] = (jetzt, daten)
            self._prognose_store.async_delay_save(self._prognosen_abzug, SPEICHER_RUHIG_S)
            return daten

    def _prognosen_abzug(self) -> dict[str, Any]:
        return prognoseablage.abzug(self._prognosen)

    def prognose_gesichert(
        self, wetter: str, art: str
    ) -> tuple[datetime, list[dict[str, Any]]] | None:
        """Die letzte Vorhersage mit ihrer Zeit; sie kann aus der Ablage stammen."""
        return self._prognosen.get((wetter, art))

    # --- je Eintrag ----------------------------------------------------------
    async def eintrag_starten(self, entry: ConfigEntry) -> None:
        """Alle eingerichteten Automatiken des Eintrags starten."""
        await self.laden()
        await self._nachholen(entry)

        @callback
        def _neu() -> None:
            entry.async_create_task(
                self.hass,
                self._nachholen(entry, nach_signal=True),
                f"heatnexus_nachholen_{entry.entry_id}",
            )

        entry.async_on_unload(
            async_dispatcher_connect(self.hass, SIGNAL_NEUE_ENTITAETEN.format(entry.entry_id), _neu)
        )

    async def _nachholen(self, entry: ConfigEntry, *, nach_signal: bool = False) -> None:
        # Ein Heizkreis kann erst nach dem Vollabzug bekannt sein.
        abgewaehlt = self._im_sparbestand(entry)
        for device_id, eintrag in list(self._daten["heizkreise"].items()):
            # `eintrag_stoppen` hält an; eine neue Laufzeit bliebe danach stehen. Nach gescheitertem
            # Entladen gilt derselbe Zustand noch, deshalb prüft ihn nur das Signal.
            entlaedt = entry.state is ConfigEntryState.UNLOAD_IN_PROGRESS
            if entry.disabled_by is not None or (nach_signal and entlaedt):
                return
            konfig = eintrag.get("konfig") or {}
            if device_id in abgewaehlt or device_id in self._wird_entfernt:
                continue
            if konfig.get("entry_id") == entry.entry_id and device_id not in self.laufzeiten:
                # Eine Automatik, die nicht startet, hält weder die anderen noch den Eintrag auf.
                try:
                    await self._starten(entry, device_id, im_hintergrund=True)
                except Exception:  # protokolliert und gemeldet in `_starten`
                    continue

    def _im_sparbestand(self, entry: ConfigEntry) -> set[str]:
        """Die Heizkreise der Anlagen, an denen der Sparbestand die Automatik abgewählt hat."""
        coordinators = (getattr(entry, "runtime_data", None) or {}).get("coordinators") or {}
        return {
            beschreibung["device_id"]
            for host, coordinator in coordinators.items()
            if AUTOMATIK in aus_der_anlage(entry, host)
            for beschreibung in (coordinator.data or {}).get("devices", [])
            if beschreibung.get("type") == "climate" and beschreibung.get("device_id")
        }

    def _nur_lesend(self, entry: ConfigEntry, device_id: str) -> bool:
        """Ob HeatNexus an der Anlage dieses Heizkreises nichts ändern kann."""
        return any(
            beschreibung["device_id"] == device_id
            and getattr(coordinator.client, "nur_lesend", False)
            for coordinator, beschreibung in self.heizkreise(entry)
        )

    async def _starten(
        self, entry: ConfigEntry, device_id: str, im_hintergrund: bool = False
    ) -> bool:
        treffer = next((t for t in self.heizkreise(entry) if t[1]["device_id"] == device_id), None)
        eintrag = self._daten["heizkreise"].get(device_id)
        if treffer is None or eintrag is None:
            return False
        coordinator, beschreibung = treffer
        kennung = hinweis_kennung("automatik_start", device_id)
        try:
            # Das System-Gerät muss stehen, bevor der Heizkreis darauf verweist.
            self._system_anlegen(entry)
            laufzeit = Laufzeit(
                self.hass,
                coordinator,
                beschreibung,
                eintrag["konfig"],
                eintrag.get("zustand"),
                self.speichern,
                entry.entry_id,
                self.prognose,
                self.speichern_ruhig,
                self.prognose_gesichert,
                self.speichern_sofort,
            )
            self.laufzeiten[device_id] = laufzeit
            async_dispatcher_send(self.hass, SIGNAL_NEU.format(entry.entry_id))
            await laufzeit.starten(im_hintergrund=im_hintergrund)
        except Exception:
            name = geraetename(
                self.hass, device_id, entry.entry_id, beschreibung.get("device_name") or device_id
            )
            self._start_gescheitert(device_id, kennung, name)
            raise
        ir.async_delete_issue(self.hass, DOMAIN, kennung)
        return True

    def _start_gescheitert(self, device_id: str, kennung: str, name: str) -> None:
        _LOGGER.exception("Automatik %s: Start gescheitert", name)
        if (laufzeit := self.laufzeiten.pop(device_id, None)) is not None:
            laufzeit.stoppen()
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            kennung,
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="automatik_start",
            translation_placeholders={"heizkreis": name},
        )

    async def eintrag_stoppen(self, entry: ConfigEntry) -> None:
        """Die Automatiken des Eintrags anhalten; ihr Zustand bleibt im Store, beim Deaktivieren ohne nur Warmwasser.

        Ein laufender Lauf endet vorher; danach schreibt keine Automatik des Eintrags mehr.
        """
        gestoppt = [lz for lz in self.laufzeiten.values() if lz.entry_id == entry.entry_id]
        abgewaehlt = self._im_sparbestand(entry)
        for laufzeit in gestoppt:
            laufzeit.stoppen()
        for laufzeit in gestoppt:
            await laufzeit.abwarten()
            # Ein deaktivierter Eintrag oder eine abgewählte Automatik startet nicht von selbst
            # wieder; `3/50` liefe sonst nie ab.
            ruht = entry.disabled_by is not None or laufzeit.device_id in abgewaehlt
            if ruht and laufzeit.gedaechtnis.saison == NUR_WW:
                await laufzeit.zuruecknehmen()
        self._abzug()
        for laufzeit in gestoppt:
            self.laufzeiten.pop(laufzeit.device_id, None)
        await ablegen(self._store, self._daten)
        await ablegen(self._prognose_store, self._prognosen_abzug())

    async def untereintrag_pruefen(self, entry: ConfigEntry) -> None:
        """Fehlt „HeatNexus Automatik“, obwohl Automatiken eingerichtet sind, hat der Nutzer sie gelöscht.

        Jede Automatik des Eintrags wird dann entfernt, eigene Eingriffe an der Steuerung zurückgenommen.
        """
        if self.subeintrag(entry) is not None:
            return
        for device_id in self.eingerichtet(entry.entry_id):
            await self.entfernen(device_id)

    async def eintrag_entfernt(self, entry: ConfigEntry) -> None:
        """Einstellungen eines gelöschten Eintrags verwerfen; eigenes nur Warmwasser vorher zurücknehmen."""
        await self.laden()
        kreise = self._daten["heizkreise"]
        weg = [
            k
            for k, e in kreise.items()
            if (e.get("konfig") or {}).get("entry_id") == entry.entry_id
        ]
        for device_id in weg:
            await self._ohne_laufzeit_zuruecknehmen(entry, device_id)
        self._daten["heizkreise"] = {k: e for k, e in kreise.items() if k not in weg}
        for device_id in weg:
            await lernablage.entfernen(self.hass, device_id)
        await self._schreiben()

    # --- Bedienung -----------------------------------------------------------
    async def einrichten(self, entry: ConfigEntry, roh: dict[str, Any]) -> dict[str, Any]:
        """Eine Automatik anlegen; sie startet im Beobachtungsmodus."""
        await self.laden()
        roh = _kurve_zusammenfuehren({}, roh, dt_util.now())
        konfig = konfig_modul.pruefen({**roh, "entry_id": entry.entry_id, "modus": "beobachten"})
        if konfig is None:
            raise ValueError("Raumfühler und Wetter-Entität sind nötig.")
        konfig = konfig_modul.klima_vorgabe(konfig, [])
        device_id = konfig["heizkreis"]
        if device_id in self.laufzeiten:
            raise ValueError("Für diesen Heizkreis gibt es schon eine Automatik.")
        if self._nur_lesend(entry, device_id):
            raise ValueError(
                "Die Automatik ändert Einstellungen der Heizung. Über die LON-Bridge ist das nicht möglich."
            )
        if device_id in self._im_sparbestand(entry):
            raise ValueError(
                "An dieser Anlage sind Automatik oder Thermostat im Sparbestand abgewählt. Im Reiter „Wartung“, Karte „Abruf“, lassen sie sich wieder anwählen."
            )
        if device_id in self._daten["heizkreise"]:
            # Eine Automatik, die nicht gestartet ist, wird ersetzt; ihr nur Warmwasser bliebe stehen.
            await self._ohne_laufzeit_zuruecknehmen(entry, device_id)
            if device_id in self.laufzeiten:  # zweimal „Einrichten“ zugleich
                raise ValueError("Für diesen Heizkreis gibt es schon eine Automatik.")
        self._daten["heizkreise"][device_id] = {"konfig": konfig, "zustand": {}}
        try:
            gestartet = await self._starten(entry, device_id)
        except Exception as fehler:
            del self._daten["heizkreise"][device_id]
            # Die Antwort an das Panel nennt den Fehler; eine Reparaturmeldung bliebe ohne Automatik stehen.
            ir.async_delete_issue(self.hass, DOMAIN, hinweis_kennung("automatik_start", device_id))
            if not self.kennungen(entry.entry_id):
                self._system_entfernen(entry.entry_id)
            raise ValueError("Die Automatik ließ sich nicht starten.") from fehler
        if not gestartet:
            del self._daten["heizkreise"][device_id]
            raise ValueError("Diesen Heizkreis kennt die Anlage nicht.")
        self.speichern()
        return konfig

    def _sperre(self, device_id: str) -> asyncio.Lock:
        return self._sperren.setdefault(device_id, asyncio.Lock())

    async def einstellen(self, device_id: str, aenderung: dict[str, Any]) -> dict[str, Any]:
        """Einstellungen ändern; ein Wechsel weg von „Automatisch" nimmt laufende Eingriffe zurück."""
        async with self._sperre(device_id):
            return await self._einstellen(device_id, aenderung)

    async def umschreiben(
        self, device_id: str, aendern: Callable[[dict[str, Any]], dict[str, Any]]
    ) -> bool:
        """`aendern` auf die geltenden Einstellungen anwenden; so überschreiben sich zwei Änderungen nicht."""
        async with self._sperre(device_id):
            aenderung = aendern(self.konfig(device_id) or {})
            if aenderung:
                await self._einstellen(device_id, aenderung, umbenannt=True)
            return bool(aenderung)

    async def _einstellen(
        self, device_id: str, aenderung: dict[str, Any], *, umbenannt: bool = False
    ) -> dict[str, Any]:
        eintrag = self._daten["heizkreise"].get(device_id)
        if eintrag is None:
            raise ValueError("Für diesen Heizkreis gibt es keine Automatik.")
        alt = eintrag["konfig"]
        aenderung = _kurve_zusammenfuehren(alt, aenderung, dt_util.now())
        neu = konfig_modul.pruefen({**alt, **aenderung}, alt["eigene"])
        if neu is None:
            raise ValueError("Raumfühler und Wetter-Entität sind nötig.")
        neu = konfig_modul.klima_vorgabe(neu, alt["raeume"])
        gescheitert: Exception | None = None
        if (laufzeit := self.laufzeiten.get(device_id)) is not None:
            schreibt_alt = alt["aktiv"] and alt["modus"] != "beobachten"
            schreibt_neu = neu["aktiv"] and neu["modus"] != "beobachten"
            gewechselt = (alt["aktiv"], alt["modus"]) != (neu["aktiv"], neu["modus"])
            # Ohne „Automatisch" läuft kein Eingriff ohne Zustimmung weiter; die Regel rechnet sofort neu.
            selbst_neu = neu["aktiv"] and neu["modus"] == "schalten"
            # Kein Lauf mit den alten Einstellungen mehr, solange umgestellt wird.
            laufzeit.aussetzen()
            await laufzeit.abwarten()
            if schreibt_alt and not selbst_neu and gewechselt:
                await laufzeit.zuruecknehmen()
            # Nur Beobachtetes verwerfen; ein nicht zurückgenommener Eingriff bleibt bekannt.
            if schreibt_neu and alt["modus"] == "beobachten" and not laufzeit.ruecknahme_offen:
                laufzeit.gedaechtnis_leeren()
            if neu["modus"] == "beobachten" and alt["modus"] != "beobachten":
                laufzeit.beobachtet_seit = dt_util.now()
            if gewechselt:
                laufzeit.ruhe_loesen()
            # Vor dem Neustart: Der Speicher darf den neuen Zustand nie mit dem alten Modus sichern.
            eintrag["konfig"] = neu
            # Ein Fehler beim Neustart zählt danach: Die Laufzeit hat die neue Konfiguration schon.
            try:
                await laufzeit.neu_starten(neu)
            except Exception as fehler:
                gescheitert = fehler
            # Andere Räume oder anderes Wetter: Das gelernte Hausmodell passt nicht mehr.
            # Eine umbenannte Entität ist dieselbe; ihre Lernstunden bleiben.
            anders = any(alt.get(k) != neu.get(k) for k in ("raeume", "raum_art", "wetter"))
            if anders and not umbenannt:
                laufzeit.modell_neu_lernen()
        eintrag["konfig"] = neu
        self.speichern()
        async_dispatcher_send(self.hass, SIGNAL_AKTUALISIERT.format(device_id))
        if gescheitert is not None:
            raise gescheitert
        return neu

    async def heizgrenzen(self, device_id: str, werte: dict[str, float]) -> None:
        """Heizgrenzen der Steuerung des Heizkreises setzen."""
        if (laufzeit := self.laufzeiten.get(device_id)) is None:
            raise ValueError("Für diesen Heizkreis gibt es keine Automatik.")
        await laufzeit.heizgrenzen_setzen(werte)

    async def uebernehmen(self, device_id: str) -> None:
        """Nach einem Handeingriff sofort weitermachen."""
        if (laufzeit := self.laufzeiten.get(device_id)) is None:
            raise ValueError("Für diesen Heizkreis gibt es keine Automatik.")
        await laufzeit.uebernehmen()

    async def empfehlung_uebernehmen(self, device_id: str) -> None:
        """Die offene Empfehlung eines Heizkreises bestätigen."""
        if (laufzeit := self.laufzeiten.get(device_id)) is None:
            raise ValueError("Für diesen Heizkreis gibt es keine Automatik.")
        await laufzeit.empfehlung_uebernehmen()

    async def empfehlung_verwerfen(self, device_id: str) -> None:
        """Die offene Empfehlung eines Heizkreises verwerfen."""
        if (laufzeit := self.laufzeiten.get(device_id)) is None:
            raise ValueError("Für diesen Heizkreis gibt es keine Automatik.")
        await laufzeit.empfehlung_verwerfen()

    async def hausmodell_neu(self, device_id: str) -> None:
        """Das Hausmodell eines Heizkreises verwerfen und aus dem Verlauf neu lernen."""
        if (laufzeit := self.laufzeiten.get(device_id)) is None:
            raise ValueError("Für diesen Heizkreis gibt es keine Automatik.")
        laufzeit.modell_neu_lernen()

    async def entfernen(self, device_id: str) -> None:
        """Automatik löschen: eigene Eingriffe zurücknehmen, Entitäten und Meldungen abräumen."""
        async with self._sperre(device_id):
            self._wird_entfernt.add(device_id)
            try:
                await self._entfernen(device_id)
            finally:
                self._wird_entfernt.discard(device_id)
        self._sperren.pop(device_id, None)

    async def _ohne_laufzeit_zuruecknehmen(self, entry: ConfigEntry, device_id: str) -> None:
        """Ein nicht geladener Eintrag hat keine laufende Automatik; nur Warmwasser bliebe sonst stehen."""
        kennung = hinweis_kennung("automatik_ruecknahme", device_id)
        ir.async_delete_issue(self.hass, DOMAIN, kennung)
        zustand = self._daten["heizkreise"][device_id].get("zustand")
        if await ruecknahme.nach_dem_entfernen(entry, zustand):
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            kennung,
            is_fixable=False,
            is_persistent=True,
            severity=ir.IssueSeverity.ERROR,
            translation_key="automatik_ruecknahme",
            translation_placeholders={
                "heizkreis": geraetename(
                    self.hass,
                    device_id,
                    entry.entry_id,
                    woerterbuch_des_eintrags(self.hass, entry)("Heizkreis"),
                )
            },
        )

    async def _entfernen(self, device_id: str) -> None:
        if (laufzeit := self.laufzeiten.pop(device_id, None)) is not None:
            laufzeit.stoppen()
            await laufzeit.zuruecknehmen()
            laufzeit.meldung_entfernen()
        elif entry := self.hass.config_entries.async_get_entry(
            (self.konfig(device_id) or {}).get("entry_id") or ""
        ):
            await self._ohne_laufzeit_zuruecknehmen(entry, device_id)
        # Die Meldung einer gescheiterten Rücknahme bleibt: Der Eingriff steht noch an der Steuerung.
        for art in (
            "automatik_kalt",
            "automatik_nur_ww",
            "automatik_sicherheit",
            "automatik_start",
        ):
            ir.async_delete_issue(self.hass, DOMAIN, hinweis_kennung(art, device_id))
        await lernablage.entfernen(self.hass, device_id)
        entry_id = ((self._daten["heizkreise"].pop(device_id, None) or {}).get("konfig") or {}).get(
            "entry_id"
        )
        register = er.async_get(self.hass)
        for art in ARTEN:
            kennung = unique_id(device_id, art)
            if entity_id := register.async_get_entity_id(DOMAENE_JE_ART[art], DOMAIN, kennung):
                register.async_remove(entity_id)
        geraete = dr.async_get(self.hass)
        if geraet := geraet_suchen(geraete, geraet_kennung(device_id), entry_id):
            geraete.async_remove_device(geraet.id)
        if entry_id and not self.kennungen(entry_id):
            self._system_entfernen(entry_id)
            async_dispatcher_send(self.hass, SIGNAL_NEU.format(entry_id))
        await self._schreiben()
