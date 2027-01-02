"""Support for Windhager Climate."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import date
import logging
import time
from typing import TYPE_CHECKING, Any

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import (
    ATTR_HVAC_MODE,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    DOMAIN,
    OVERRIDE_DURATION_MIN,
    SIGNAL_BETRIEBSWAHL_GEWAEHLT,
    SIGNAL_BETRIEBSWAHL_UNTERWEGS,
)
from .dienste import Anmelden, an_der_plattform_anmelden
from .entity import async_setup_entities, geraet_info
from .exceptions import WindhagerValueError, WindhagerWriteError, mit_text
from .ferienprogramm import URLAUB_BIS, beenden
from .helpers import get_oid_value, modul_stumm
from .hinweise import hinweis_kennung

if TYPE_CHECKING:
    from .coordinator import WindhagerDataUpdateCoordinator

# Der Coordinator holt jeden Wert gebündelt, und die Anfragen an die Anlage
# begrenzt der Client über seine eigene Warteschlange. Eine zweite Bremse in
# Home Assistant würde nur den Abruf verzögern, den es gar nicht gibt.
PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)


def heute() -> date:
    """Das heutige Datum in der Zeitzone von Home Assistant."""
    return dt_util.now().date()


# Raumtemperatur-Sollwertgrenzen laut Betreiberebene (3/51, 3/53: 10..30 °C)
MIN_TEMP = 10.0
MAX_TEMP = 30.0

# Obergrenze der Dauer (2/10), wie die Anlage sie selbst meldet: 0 bis 400 min.
OVERRIDE_DURATION_MAX = 400

# Betriebswahl (3/50), in die für eine befristete Vorgabe geschaltet wird, wenn
# der Kreis gerade aus ist. „Programm 1" ist das erste Heizprogramm und die
# Voreinstellung der Anlage.
HEIZPROGRAMM = 1

# Merker für den Rücksprung. Er steht in den Attributen, damit er einen
# Neustart von Home Assistant übersteht: Sonst bliebe ein Heizkreis, dessen
# Vorgabe während des Neustarts abläuft, für immer im Heizprogramm stehen.
ATTR_MODUS_DAVOR = "modus_vor_vorgabe"
# Die heizende Betriebswahl vor dem Ausschalten; das Einschalten stellt sie wieder her.
ATTR_MODUS_VOR_AUS = "modus_vor_aus"

# Sicherheits-Fallback: spätestens nach dieser Zeit wird der optimistische
# Sollwert verworfen, auch wenn das Gerät ihn nie exakt bestätigt.
OPTIMISTIC_MAX_AGE_S = 120
# So oft in Folge versucht der Rücksprung mit jedem Abruf zu schreiben; danach meldet er sich
# als Reparatur und versucht es im langsamen Takt weiter, bis es gelingt oder jemand umstellt.
RUECKSPRUNG_VERSUCHE = 3
RUECKSPRUNG_TAKT_S = 900
NAME_HOECHSTENS_BYTE = 20

# Ab 2026.11 liest Home Assistant Einheit, Ist- und Sollwert unter `native_*`;
# die alten Namen sind abgekündigt. Erkannt an der Schnittstelle, nicht an der Fassung.
NATIVE_TEMPERATUREN = hasattr(ClimateEntity, "native_current_temperature")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    """Set up Windhager climates from a config entry."""
    an_der_plattform_anmelden(dienste_anmelden)
    async_setup_entities(hass, entry, async_add_entities, {"climate": WindhagerThermostatClimate})


def dienste_anmelden(anmelden: Anmelden) -> None:
    """Die Aktionen am Thermostat."""
    anmelden(
        "set_current_temp_compensation",
        {
            vol.Required("compensation"): vol.All(vol.Coerce(float), vol.Range(min=-3.0, max=3.0)),
        },
        "set_current_temp_compensation",
    )
    # Eco und Comfort sind dieselbe befristete Vorgabe wie ein gesetzter
    # Sollwert, nur mit eigener Dauer. Als Dienst statt als zwei
    # Zahlen-Entitäten, damit die Umschaltung aus einem Aus-Modus für alle
    # Wege gilt – Oberfläche, Automation und Sprachassistent.
    anmelden(
        "set_vorgabe",
        {
            vol.Required("temperature"): vol.All(
                vol.Coerce(float), vol.Range(min=MIN_TEMP, max=MAX_TEMP)
            ),
            vol.Optional("duration", default=OVERRIDE_DURATION_MIN): vol.All(
                vol.Coerce(float), vol.Range(min=0, max=OVERRIDE_DURATION_MAX)
            ),
        },
        "async_set_vorgabe",
    )

    anmelden(
        "heizkreis_umbenennen",
        {vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1))},
        "async_umbenennen",
    )


def _gemerkter_modus(attribute, name: str, erlaubt: list[str]) -> int | None:
    """Eine gemerkte Betriebswahl aus dem letzten Zustand; unlesbar oder nicht angeboten gilt als keine.

    Der gespeicherte Zustand stammt nicht von der Anlage; an `3/50` geht nur ein Wert, den sie anbietet.
    """
    gemerkt = attribute.get(name)
    if gemerkt is None:
        return None
    try:
        modus = int(gemerkt)
    except (TypeError, ValueError):
        modus = None
    if modus is None or str(modus) not in erlaubt:
        _LOGGER.debug("Gemerkte Betriebswahl %s=%r unlesbar oder nicht angeboten", name, gemerkt)
        return None
    return modus


class WindhagerBaseThermostat(CoordinatorEntity, RestoreEntity, ClimateEntity):
    """Base class for Windhager thermostats."""

    coordinator: WindhagerDataUpdateCoordinator

    # Das Thermostat ist die Hauptfunktion seines Geräts und trägt deshalb
    # keinen eigenen Namen: Es heißt wie der Heizkreis, an dem es hängt.
    _attr_has_entity_name = True
    _attr_name = None

    if NATIVE_TEMPERATUREN:
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_target_temperature_step = 0.5
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator, device_info: dict):
        """Initialize the thermostat."""
        super().__init__(coordinator)
        self.client = self.coordinator.client
        self._id = device_info.get("id", "")
        self._name = device_info.get("name", "")
        # IMPORTANT: prefix now contains node AND function id ("/1/15/0").
        # The old code used only the node id and hardcoded fctId 0 in every
        # path, which silently broke for any function with fctId != 0.
        self._prefix = device_info.get("prefix", "")
        self._ferien_ende = device_info.get("ferien_ende")
        # Presets auf die vom Gerät gemeldeten Betriebswahl-Werte einschränken
        # (z.B. hat ein Heizkreis ohne WW keinen Modus 6 "WW-Betrieb")
        allowed = device_info.get("preset_allowed")
        if allowed:
            self._preset_modes = [str(v) for v in allowed if 0 <= v <= 7]
        else:
            self._preset_modes = ["0", "1", "2", "3", "4", "5", "6", "7"]
        self._attr_translation_key = "heatnexus_climate"
        # Optimistisch gesetzter Sollwert: wird sofort angezeigt und beim
        # nächsten Coordinator-Update (das den geschriebenen Wert vom Gerät
        # zurückliest) wieder verworfen. Verhindert das "Zurückspringen" des
        # Schiebereglers während der ~Sekunden bis zum nächsten Poll.
        self._optimistic_target: float | None = None
        self._optimistic_ts: float = 0.0
        # Optimistische Betriebswahl (Modus/Voreinstellung) – sofort anzeigen,
        # bis der Poll den neuen Wert bestätigt.
        self._optimistic_mode: int | None = None
        self._optimistic_mode_ts: float = 0.0
        # Betriebswahl, in die nach Ablauf einer befristeten Vorgabe
        # zurückgesprungen wird. None heißt: kein Rücksprung vorgemerkt.
        self._modus_davor: int | None = None
        self._modus_vor_aus: int | None = None
        # Wurde die vorgemerkte Vorgabe überhaupt schon einmal als laufend
        # gelesen? Vorher kann sie nicht abgelaufen sein.
        self._vorgabe_gesehen = False
        self._ruecksprung_fehler = 0
        self._ruecksprung_naechster = 0.0
        # Zählt eigene Wahlen der Betriebswahl; ein älterer Rücksprung merkt sich danach nichts mehr.
        self._wahl = 0
        # Zahl der Wahlen, die die Auswahl gerade schreibt; so lange wartet der Rücksprung.
        self._wahl_unterwegs = 0
        self._ablauf_abbrechen: CALLBACK_TYPE | None = None
        self._device_info = geraet_info(coordinator, device_info)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Frische Gerätedaten eingetroffen.

        Den optimistisch gesetzten Wert (deine Eingabe) anzeigen, BIS ein Poll
        ihn bestätigt – d.h. erst verwerfen, wenn der zurückgelesene Sollwert
        (1/1) ~dem gesetzten Wert entspricht. So springt die Anzeige nicht
        kurz auf den alten Wert, während das Gerät noch nachzieht. Zeit-Fallback
        verhindert ein dauerhaftes Hängenbleiben.
        """
        now = time.monotonic()
        if self._optimistic_target is not None:
            actual = self.get_oid_value("/1/1/0")
            confirmed = actual is not None and abs(actual - self._optimistic_target) < 0.3
            expired = (now - self._optimistic_ts) > OPTIMISTIC_MAX_AGE_S
            if confirmed or expired:
                self._optimistic_target = None
        if self._optimistic_mode is not None:
            # WICHTIG: direkt 3/50 lesen (nicht raw_selected_mode, das gäbe den
            # optimistischen Wert zurück und würde nie bestätigen).
            raw = self.get_oid_value("/3/50/0")
            actual_mode = int(raw) if raw is not None else None
            confirmed = actual_mode == self._optimistic_mode
            expired = (now - self._optimistic_mode_ts) > OPTIMISTIC_MAX_AGE_S
            if confirmed or expired:
                self._optimistic_mode = None
        self._ruecksprung_pruefen()
        super()._handle_coordinator_update()

    @callback
    def _ruecksprung_pruefen(self) -> None:
        """Nach Ablauf einer befristeten Vorgabe in den alten Modus zurück.

        Vorgemerkt wird nur, wenn für die Vorgabe überhaupt umgeschaltet werden
        musste – also aus Standby oder WW-Betrieb heraus.

        Zurückgesprungen wird ausschließlich aus genau dem Heizprogramm, in das
        umgeschaltet wurde. Hat jemand die Betriebswahl inzwischen selbst
        verstellt, ist das eine Entscheidung; sie zu überschreiben wäre
        übergriffig. Der Merker fällt dann einfach weg.

        Vorausgesetzt wird, dass die Vorgabe einmal laufend gelesen wurde:
        `3/50` und `2/10` erreichen die Entität nicht zwangsläufig gemeinsam
        (`entity.async_update` liest gezielt einzelne Adressen). Eine frische
        Betriebswahl neben einer alten Restzeit sähe sonst aus wie eine bereits
        abgelaufene Vorgabe.
        """
        if self._modus_davor is None or time.monotonic() < self._ruecksprung_naechster:
            return
        if self._wahl_unterwegs:
            return
        # Unbekannt heißt nicht abgelaufen.
        rest = self.raw_custom_temp_remaining_time()
        if rest is None:
            return
        if rest > 0:
            self._vorgabe_gesehen = True
            return
        if not self._vorgabe_gesehen:
            return

        roh = self.get_oid_value("/3/50/0")
        # Ohne gelesene Betriebswahl bleibt der Merker für den nächsten Abruf stehen.
        if roh is None:
            return
        jetzt = int(roh)
        ziel, self._modus_davor = self._modus_davor, None
        self._vorgabe_gesehen = False
        if jetzt != HEIZPROGRAMM:
            _LOGGER.debug("Rücksprung entfällt: Betriebswahl steht auf %s", jetzt)
            self._ruecksprung_erledigt()
            return

        self._set_optimistic_mode(ziel)
        self._im_hintergrund(self._modus_schreiben(ziel), "ruecksprung")

    async def _modus_schreiben(self, modus: int) -> None:
        """Die Betriebswahl setzen; scheitert es, bleibt der Merker für den nächsten Versuch."""
        wahl = self._wahl
        try:
            await self.client.update(f"{self._prefix}/3/50/0", str(modus))
        except asyncio.CancelledError:
            # Beim Entladen bleibt der Merker, damit der gespeicherte Zustand ihn trägt.
            if wahl == self._wahl:
                self._modus_davor, self._vorgabe_gesehen = modus, True
            raise
        except Exception as err:
            if wahl != self._wahl:
                _LOGGER.debug("Rücksprung auf Betriebswahl %s entfällt: neue Wahl", modus)
                return
            self._optimistic_mode = None
            self._modus_davor, self._vorgabe_gesehen = modus, True
            self._ruecksprung_fehler += 1
            if self._ruecksprung_fehler < RUECKSPRUNG_VERSUCHE:
                _LOGGER.debug("Rücksprung auf Betriebswahl %s fehlgeschlagen: %s", modus, err)
            else:
                self._ruecksprung_melden(modus, err)
            self.async_write_ha_state()
            return
        self._ruecksprung_erledigt()

    def _ruecksprung_melden(self, modus: int, err: Exception) -> None:
        """Nach dem letzten schnellen Versuch: Reparaturmeldung und langsamer Takt."""
        self._ruecksprung_naechster = time.monotonic() + RUECKSPRUNG_TAKT_S
        if self._ruecksprung_fehler > RUECKSPRUNG_VERSUCHE:
            _LOGGER.debug("Rücksprung auf Betriebswahl %s fehlgeschlagen: %s", modus, err)
            return
        _LOGGER.warning("Rücksprung auf Betriebswahl %s fehlgeschlagen: %s", modus, err)
        geraet = getattr(self, "device_entry", None)
        name = (geraet.name_by_user or geraet.name) if geraet is not None else None
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._ruecksprung_kennung(),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="ruecksprung_gescheitert",
            translation_placeholders={"heizkreis": name or self._name or self._id},
        )

    def _ruecksprung_kennung(self) -> str:
        return hinweis_kennung("ruecksprung", self._id)

    def _ruecksprung_erledigt(self) -> None:
        """Rücksprung gelungen oder hinfällig: Zähler, Takt und eine Reparaturmeldung zurücksetzen."""
        if self._ruecksprung_fehler >= RUECKSPRUNG_VERSUCHE:
            ir.async_delete_issue(self.hass, DOMAIN, self._ruecksprung_kennung())
        self._ruecksprung_fehler = 0
        self._ruecksprung_naechster = 0.0

    async def async_added_to_hass(self) -> None:
        """Rücksprung und Betriebswahl vor dem Ausschalten über den Neustart hinweg übernehmen.

        Ohne das bliebe ein Heizkreis, dessen Vorgabe während eines Neustarts
        abläuft, für immer im Heizprogramm stehen.
        """
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_BETRIEBSWAHL_GEWAEHLT, self._betriebswahl_gewaehlt
            )
        )
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_BETRIEBSWAHL_UNTERWEGS, self._betriebswahl_unterwegs
            )
        )
        # Eine Meldung von vor dem Neuladen hat keinen Zähler mehr; scheitert es wieder, kommt sie neu.
        ir.async_delete_issue(self.hass, DOMAIN, self._ruecksprung_kennung())
        if (merker := await self._gemerkte_merker()) is None:
            return
        erlaubt = self._preset_modes
        self._modus_vor_aus = _gemerkter_modus(merker, ATTR_MODUS_VOR_AUS, erlaubt)
        if (davor := _gemerkter_modus(merker, ATTR_MODUS_DAVOR, erlaubt)) is None:
            return
        self._modus_davor = davor
        # Über einen Neustart hinweg gilt die Vorgabe als gesehen: Der Merker
        # entsteht nur mit einer laufenden Vorgabe, und der erste Abruf danach
        # liest alle Werte gemeinsam.
        self._vorgabe_gesehen = True

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        """Die Merker für den Neustart; Attribute sichert Home Assistant bei „nicht verfügbar“ nicht."""
        return RestoredExtraData(
            {ATTR_MODUS_DAVOR: self._modus_davor, ATTR_MODUS_VOR_AUS: self._modus_vor_aus}
        )

    async def _gemerkte_merker(self) -> Mapping[str, Any] | None:
        """Die abgelegten Merker; Bestände früherer Fassungen stehen nur in den Attributen."""
        if (daten := await self.async_get_last_extra_data()) is not None:
            return daten.as_dict()
        letzter = await self.async_get_last_state()
        return None if letzter is None else letzter.attributes

    async def async_will_remove_from_hass(self) -> None:
        """Den geplanten Ablauf verwerfen; beim Abschalten erfährt der Abruf es selbst."""
        if self._ablauf_abbrechen is not None:
            self._ablauf_abbrechen()
            self._ablauf_abbrechen = None
        if (eintrag := self.registry_entry) is not None and eintrag.disabled_by is not None:
            self.client.entitaet_abgeschaltet(self.unique_id)
        await super().async_will_remove_from_hass()

    def _im_hintergrund(self, coro, name: str) -> None:
        """Eine Aufgabe am Konfigurationseintrag starten; sie hält den Start nicht auf."""
        eintrag = getattr(getattr(self, "platform", None), "config_entry", None)
        kennung = f"heatnexus_{name}_{self._id}"
        if eintrag is not None:
            eintrag.async_create_background_task(self.hass, coro, kennung)
        else:
            self.hass.async_create_background_task(coro, kennung)

    def _ablauf_planen(self) -> None:
        """Die Anzeige nach Ablauf der Zeitgrenze neu schreiben, auch ohne Abruf."""
        if self._ablauf_abbrechen is not None:
            self._ablauf_abbrechen()
        self._ablauf_abbrechen = async_call_later(
            self.hass, OPTIMISTIC_MAX_AGE_S + 1, self._optimistisch_abgelaufen
        )

    @callback
    def _optimistisch_abgelaufen(self, _jetzt) -> None:
        self._ablauf_abbrechen = None
        self.async_write_ha_state()

    def _stand(self) -> tuple:
        """Anzeige und Merker vor einem Schreibversuch."""
        return (
            self._optimistic_target,
            self._optimistic_ts,
            self._optimistic_mode,
            self._optimistic_mode_ts,
            self._modus_davor,
            self._vorgabe_gesehen,
            self._modus_vor_aus,
        )

    async def _schreiben(self, stand: tuple, *werte: tuple[str, str]) -> None:
        """Nacheinander schreiben; scheitert es, gilt wieder der Stand davor."""
        gewaehlt = False
        try:
            for adresse, wert in werte:
                await self.client.update(f"{self._prefix}{adresse}", wert)
                gewaehlt = gewaehlt or adresse == "/3/50/0"
        except asyncio.CancelledError:
            # Ohne geschriebene Dauer liefe nie eine Vorgabe ab; der nächste Abruf prüft den Rücksprung.
            if self._modus_davor is not None:
                self._vorgabe_gesehen = True
            # Ob die Betriebswahl ankam, ist offen; ein neuer Aufruf richtet sich nach dem gelesenen Stand.
            self._optimistic_mode = None
            raise
        except Exception:
            merker = (self._modus_davor, self._vorgabe_gesehen, self._modus_vor_aus)
            (
                self._optimistic_target,
                self._optimistic_ts,
                self._optimistic_mode,
                self._optimistic_mode_ts,
                self._modus_davor,
                self._vorgabe_gesehen,
                self._modus_vor_aus,
            ) = stand
            if gewaehlt:
                # Die Betriebswahl steht schon an der Steuerung; ihre Merker gelten.
                self._modus_davor, self._vorgabe_gesehen, self._modus_vor_aus = merker
            self.async_write_ha_state()
            raise

    @property
    def unique_id(self) -> str:
        return self._id

    @property
    def device_info(self) -> DeviceInfo:
        return self._device_info

    @property
    def preset_modes(self) -> list[str]:
        return self._preset_modes

    @property
    def available(self) -> bool:
        return super().available and not modul_stumm(self.coordinator, f"{self._prefix}/3/50/0")

    def get_oid_value(self, path: str) -> float | None:
        """Get OID value relative to this function's prefix."""
        return get_oid_value(self.coordinator, path, self._prefix)

    def _optimistisch_gueltig(self, seit: float) -> bool:
        """Ob eine optimistische Anzeige noch gelten darf.

        **Zeit statt Takt.** Der Coordinator verwirft unveränderte Daten
        stillschweigend (`always_update=False`); auf seine Benachrichtigung ist
        deshalb kein Verlass. Nimmt die Anlage einen Schreibvorgang nicht
        an, ändert sich nichts, es feuert nichts, und die optimistische
        Anzeige bliebe für immer stehen. Genau der Fall, den die Zeitgrenze
        abfangen soll.
        """
        return (time.monotonic() - seit) <= OPTIMISTIC_MAX_AGE_S

    def raw_selected_mode(self) -> int | None:
        """Get selected mode (Betriebswahl 3/50), optimistisch bevorzugt."""
        if self._optimistic_mode is not None and self._optimistisch_gueltig(
            self._optimistic_mode_ts
        ):
            return self._optimistic_mode
        value = self.get_oid_value("/3/50/0")
        return int(value) if value is not None else None

    def raw_custom_temp_remaining_time(self) -> int | None:
        """Get remaining time of a manual temperature override (2/10)."""
        value = self.get_oid_value("/2/10/0")
        return int(value) if value is not None else None

    # Betriebswahl-Werte, in denen der HEIZKREIS nicht heizt und das
    # Thermostat als "Aus" gelten soll:
    #   0 = Standby (Frostschutz, Sollwert ~5 °C)
    #   6 = WW-Betrieb (nur Warmwasser, Heizkörper aus)
    # Ein Kreis im WW-Betrieb zeigt damit "Aus" statt "Leerlauf", während der
    # Modus (preset) weiterhin "WW-Betrieb" nennt.
    OFF_MODES = {0, 6}

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Heizen oder aus; ohne lesbare Betriebswahl unbekannt."""
        mode = self.raw_selected_mode()
        if mode is None:
            return None
        return HVACMode.OFF if mode in self.OFF_MODES else HVACMode.HEAT

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return the current running hvac operation."""
        mode = self.raw_selected_mode()
        if mode in self.OFF_MODES:
            return HVACAction.OFF
        pump = self.get_oid_value("/1/20/0")
        if pump is not None:
            return HVACAction.HEATING if pump != 0 else HVACAction.IDLE
        return None if mode is None else HVACAction.HEATING

    @property
    def extra_state_attributes(self) -> dict:
        """Zusatzinfos: Override-Restzeit (Timer) als Feedback nach dem Setzen."""
        remaining = self.raw_custom_temp_remaining_time()  # 2/10 in Minuten
        attrs = {
            "override_aktiv": remaining > 0 if remaining is not None else None,
            "override_restzeit_min": remaining,
        }
        mode = self.raw_selected_mode()
        if mode is not None:
            attrs["betriebswahl"] = mode
        if self._modus_davor is not None:
            attrs[ATTR_MODUS_DAVOR] = self._modus_davor
        if self._modus_vor_aus is not None:
            attrs[ATTR_MODUS_VOR_AUS] = self._modus_vor_aus
        return attrs

    async def _werte_nachlesen(self) -> None:
        """Die Werte dieses Heizkreises gezielt lesen und eintragen."""
        await self.coordinator.werte_nachlesen(self.client.climate_oids(self._prefix))

    async def async_update(self) -> None:
        """Nur die Werte dieses Heizkreises neu lesen, nicht die ganze Anlage."""
        await self._werte_nachlesen()

    @property
    def preset_mode(self) -> str | None:
        """Die Betriebswahl `3/50`, auch während einer befristeten Vorgabe.

        Die Vorgabe zeigt `override_aktiv`; Voreinstellung 7 ist der Handbetrieb.
        """
        mode = self.raw_selected_mode()
        if mode is None:
            return None
        key = str(mode)
        return key if key in self._preset_modes else None

    def _set_optimistic_mode(self, mode: int) -> None:
        """Betriebswahl sofort optimistisch anzeigen (Modus + Voreinstellung)."""
        self._optimistic_mode = mode
        self._optimistic_mode_ts = time.monotonic()
        # frische Eingabe gewinnt: alten optimistischen Sollwert nicht behalten
        self._optimistic_target = None
        self._ablauf_planen()
        self.async_write_ha_state()

    def _ruecksprung_verwerfen(self) -> None:
        """Eine eigene Wahl der Betriebswahl ersetzt den vorgemerkten oder laufenden Rücksprung."""
        self._wahl += 1
        self._modus_davor = None
        self._vorgabe_gesehen = False
        self._ruecksprung_erledigt()

    @callback
    def _betriebswahl_gewaehlt(self, coordinator, prefix: str, vorher: int | None = None) -> None:
        """Eine Wahl über Auswahl oder Automatik gilt wie eine am Thermostat.

        Mit `vorher` gilt für einen vorgemerkten Rücksprung diese Betriebswahl.
        """
        if coordinator is self.coordinator and prefix == self._prefix:
            if vorher not in (None, HEIZPROGRAMM) and self._modus_davor is not None:
                self._modus_davor = vorher
                self.async_write_ha_state()
                return
            self._ruecksprung_verwerfen()
            # Ein laufender Rücksprung zeigt sonst weiter sein Ziel an.
            self._optimistic_mode = None
            self.async_write_ha_state()

    @callback
    def _betriebswahl_unterwegs(self, coordinator, prefix: str, beginnt: bool) -> None:
        """Den Rücksprung anhalten, solange die Auswahl schreibt, und ihn danach nachholen."""
        if coordinator is not self.coordinator or prefix != self._prefix:
            return
        # Nach einem Neuladen kann das Ende ohne den Anfang ankommen.
        self._wahl_unterwegs = max(0, self._wahl_unterwegs + (1 if beginnt else -1))
        if not self._wahl_unterwegs:
            self._ruecksprung_pruefen()

    def _vorgabe_beenden(self) -> list[tuple[str, str]]:
        """Was eine laufende Vorgabe beendet; sie endet mit einer neuen Betriebswahl."""
        return [("/2/10/0", "0")] if (self.raw_custom_temp_remaining_time() or 0) > 0 else []

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set new preset mode (Betriebswahl)."""
        if preset_mode not in self._preset_modes:
            raise mit_text(
                WindhagerValueError, "voreinstellung_unbekannt", voreinstellung=preset_mode
            )
        # Sofort anzeigen (z.B. WW-Betrieb -> Heizprogramm 1 bleibt stehen, und
        # bei Heizmodi springt hvac_mode sofort auf HEIZEN).
        stand = self._stand()
        vorgabe = self._vorgabe_beenden()
        self._ruecksprung_verwerfen()
        self._modus_vor_aus = None
        self._set_optimistic_mode(int(preset_mode))
        await self._schreiben(stand, ("/3/50/0", preset_mode), *vorgabe)
        await self._ferienprogramm_beenden()

    async def async_set_hvac_mode(self, hvac_mode: str) -> None:
        """OFF = Standby oder die Wahl vor der Vorgabe; HEAT = die heizende Betriebswahl vor dem Ausschalten, sonst Programm 1."""
        stand = self._stand()
        modus = self.raw_selected_mode()
        heizt = modus is not None and modus not in self.OFF_MODES
        if hvac_mode == HVACMode.OFF:
            # In Standby lädt die Steuerung kein Warmwasser; ein Kreis im WW-Betrieb ist schon aus.
            if modus in self.OFF_MODES:
                self._ruecksprung_verwerfen()
                return
            davor = self._modus_davor
            new_mode = davor if davor in self.OFF_MODES else 0
            # Ein nur für eine Vorgabe eingeschaltetes Heizprogramm ist nicht die Wahl davor.
            if heizt and davor not in self.OFF_MODES:
                self._modus_vor_aus = modus if davor is None else davor
        else:
            gemerkt, self._modus_vor_aus = self._modus_vor_aus, None
            new_mode = HEIZPROGRAMM if gemerkt is None or gemerkt in self.OFF_MODES else gemerkt
        self._ruecksprung_verwerfen()
        # HEAT behält eine Betriebswahl, die schon heizt; nur Standby und WW-Betrieb schalten um.
        if hvac_mode != HVACMode.OFF and heizt:
            self.async_write_ha_state()
            return
        self._set_optimistic_mode(new_mode)
        await self._schreiben(stand, ("/3/50/0", str(new_mode)), *self._vorgabe_beenden())
        await self._ferienprogramm_beenden()

    async def _ferienprogramm_beenden(self) -> None:
        """Ein anstehendes Ferienprogramm endet mit der gewählten Betriebswahl, wie am Touch."""
        oid = f"{self._prefix}/{URLAUB_BIS}/0"
        if await beenden(self.client, self.coordinator.data, oid, self._ferien_ende, heute()):
            self.coordinator.async_update_listeners()

    async def async_set_temperature(self, **kwargs) -> None:
        """Set the room comfort setpoint as a timed override (like the app)."""
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            raise mit_text(WindhagerValueError, "temperatur_fehlt")
        # Ein mitgegebener Modus gilt zuerst; ein ausgeschalteter Kreis übernimmt keine Vorgabe.
        if (modus := kwargs.get(ATTR_HVAC_MODE)) is not None:
            await self.async_set_hvac_mode(modus)
            if modus == HVACMode.OFF:
                return
        await self.async_set_vorgabe(float(temp), OVERRIDE_DURATION_MIN)

    async def async_set_vorgabe(self, temperature: float, duration: float) -> None:
        """Eine befristete Vorgabe schreiben – Temperatur und Dauer.

        Per Geräte-Probe bestätigt: Einen Sollwert setzen heißt beim Windhager
        einen befristeten Komfort-Override schreiben:
          3/4  = gewünschte Temperatur
          2/10 = Dauer in Minuten (Resthandzeit/Timer)
        Der aktive Sollwert erscheint dann in 1/1 (von dort lesen wir zurück).
        3/51 ("Heizbetrieb") ist der feste Komfortsollwert, nicht der aktive.

        **Eco und Comfort gehen denselben Weg.** Sie schreiben nicht `3/4` und
        `2/10` an der Klimaentität vorbei, sondern hier hindurch – sonst fehlte
        ihnen die Umschaltung aus einem Aus-Modus, und die Anlage setzte im
        WW-Betrieb nur den Timer statt der Temperatur.

        Hinweis: Ohne angeschlossenen Raumfühler regelt die Anlage über die
        Heizkurve; der Override verschiebt den Raum-Sollwert befristet, eine
        echte Raumtemperaturregelung ist ohne Fühler aber nicht möglich.
        """
        # Im Aus/WW-Betrieb ist der Heizkreis aus: Das Gerät setzt dann nur den
        # Timer und übernimmt die Temperatur nicht. Den Versuch abzulehnen hilft
        # niemandem, der aus dem WW-Betrieb heraus kurz heizen will – deshalb
        # wird für die Dauer der Vorgabe in ein Heizprogramm geschaltet und
        # danach zurückgesprungen.
        mode = self.raw_selected_mode()
        if mode is None:
            raise mit_text(WindhagerValueError, "betriebswahl_unbekannt")
        temp = max(MIN_TEMP, min(MAX_TEMP, float(temperature)))
        dauer = max(0, min(OVERRIDE_DURATION_MAX, round(float(duration))))
        stand = self._stand()
        # Dauer 0 beendet eine Vorgabe; dafür wird nicht in ein Heizprogramm geschaltet.
        umschalten = mode in self.OFF_MODES and dauer > 0
        if dauer:
            # Bis diese Dauer geschrieben ist, meint eine Restzeit 0 noch die Vorgabe davor.
            self._vorgabe_gesehen = False
        if umschalten:
            self._modus_davor = mode
            self._set_optimistic_mode(HEIZPROGRAMM)
            await self._schreiben(stand, ("/3/50/0", str(HEIZPROGRAMM)))

        # Sofort anzeigen, dann Override + Dauer schreiben und Refresh anstoßen. Mit Dauer 0 gilt die
        # Temperatur nicht; dann zeigt die Karte den Sollwert der Anlage.
        self._optimistic_target = temp if dauer else None
        self._optimistic_ts = time.monotonic()
        self._ablauf_planen()
        self.async_write_ha_state()
        try:
            await self._schreiben(stand, ("/3/4/0", f"{temp:.1f}"), ("/2/10/0", str(dauer)))
        except Exception:
            if umschalten:
                await self._umschaltung_zuruecknehmen(mode)
            raise

    async def _umschaltung_zuruecknehmen(self, modus: int) -> None:
        """Nach einer gescheiterten Vorgabe die Betriebswahl von davor zurückschreiben."""
        try:
            await self.client.update(f"{self._prefix}/3/50/0", str(modus))
        except Exception as err:
            # Der Merker bleibt; der Rücksprung holt das Zurückschalten beim nächsten Abruf nach.
            _LOGGER.warning("Betriebswahl %s nicht zurückgeschrieben: %s", modus, err)
            self._modus_davor, self._vorgabe_gesehen = modus, True
            self.async_write_ha_state()


class WindhagerThermostatClimate(WindhagerBaseThermostat):
    """Windhager heating-circuit climate (Heizkreis)."""

    def _isttemperatur(self) -> float | None:
        # Gemessene Raumtemperatur (0/1). Ohne Raumfühler liefert das Gerät
        # "-.-" -> None, die Karte zeigt dann korrekt keine Ist-Temperatur.
        return self.get_oid_value("/0/1/0")

    def _solltemperatur(self) -> float | None:
        # Aktiver Raum-Sollwert (1/1): im Heizprogramm der geplante Wert, in
        # Aus/WW-Betrieb der Frostwert. Direkt nach dem Setzen kurz der
        # optimistische Wert, bis das Gerät 1/1 nachzieht.
        if self._optimistic_target is not None and self._optimistisch_gueltig(self._optimistic_ts):
            return self._optimistic_target
        return self.get_oid_value("/1/1/0")

    if NATIVE_TEMPERATUREN:
        native_current_temperature = property(_isttemperatur)
        native_target_temperature = property(_solltemperatur)
    else:
        current_temperature = property(_isttemperatur)
        target_temperature = property(_solltemperatur)

    async def async_umbenennen(self, name: str) -> None:
        """Den Funktionsnamen (Objekt 4/5) schreiben, wie ihn auch das Bediengerät zeigt."""
        # Die Steuerung füllt auf genau 20 Byte auf; ein längerer Name bringt ihren Webserver aus dem Tritt.
        if len(name.encode("utf-8")) > NAME_HOECHSTENS_BYTE:
            raise mit_text(
                WindhagerValueError, "name_zu_lang", hoechstens=str(NAME_HOECHSTENS_BYTE)
            )
        oid = f"{self._prefix}/4/5/0"
        await self.client.write_object(
            oid, {"OID": oid, "typeId": 30, "subtypeId": 9, "value": name}, "name_abgelehnt"
        )
        # Manche Fassungen bestätigen auch einen abgelehnten Namen; erst das Nachlesen zeigt es.
        gelesen, status = await self.client.fetch_object(oid)
        zurueck = gelesen.get("value") if isinstance(gelesen, dict) else None
        if (
            status == 200
            and zurueck is not None
            and str(zurueck).split("\x00", 1)[0].rstrip() != name.rstrip()
        ):
            raise mit_text(WindhagerWriteError, "name_nicht_uebernommen", oid=oid)
        _LOGGER.info("Heizkreis %s heißt jetzt „%s“", oid, name)

    async def set_current_temp_compensation(self, compensation: float) -> None:
        """Set the heating-curve comfort correction (Behaglichkeit, 3/58)."""
        await self.client.update(f"{self._prefix}/3/58/0", f"{compensation:.1f}")
