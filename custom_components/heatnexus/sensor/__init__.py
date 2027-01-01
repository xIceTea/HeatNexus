"""Sensor platform for the Windhager integration."""

from __future__ import annotations

import logging
import math
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import Unauthorized
import voluptuous as vol

from ..automatik.entitaeten import SENSOR_ARTEN
from ..automatik.entitaeten import anmelden as automatik_anmelden
from ..automatik.system import SENSOR_ARTEN as SYSTEM_SENSOREN
from ..automatik.system import anmelden as system_anmelden
from ..befund.brennstoff_entitaeten import anmelden_sensor as brennstoff_anmelden
from ..befund.entitaeten import anmelden as befund_anmelden
from ..befund.pflege_entitaeten import anmelden_sensor as pflege_anmelden
from ..client.gemeinsam import endliche_zahl, gnmn_aus_oid
from ..client.schreibsperre import NUR_AUFWAERTS
from ..const import ZUSTAND_IM_ERSTEN_BYTE, ZUSTANDSSCHLUESSEL
from ..dienste import Anmelden, an_der_plattform_anmelden
from ..entity import WindhagerEntity, async_setup_entities
from ..exceptions import WindhagerValueError, mit_text
from ..helpers import MitWaehrung, geraeteklassen, knoten, zustand_zusatz
from .ableitungen import (
    WindhagerAbleitungSensor,
    WindhagerKesselAmBusSensor,
    WindhagerLaufzeitSensor,
    WindhagerSchaltpunktAbstandSensor,
    WindhagerSchaltpunktSensor,
    WindhagerWarmwasserAbstandSensor,
)
from .anlagenzustand import anmelden as anlagenzustand_anmelden
from .befuellung import ADRESSE as FREIGABE_BEFUELLUNG
from .befuellung import BefuellungMerker
from .gemeinsam import DEVICE_CLASSES, STATE_CLASS_MAP, SensorMerkmal, anzeigezahl
from .meldungen import (
    WindhagerDeviceStatusSensor,
    WindhagerMessageListSensor,
    WindhagerMessageTextSensor,
)
from .neustart_hinweis import anmelden as neustart_hinweis_anmelden
from .preisquelle import anmelden as preisquelle_anmelden
from .stoerspeicher import anmelden as stoerspeicher_anmelden
from .uhrzeit import anmelden as uhrzeit_anmelden
from .verbindung import anmelden as verbindung_anmelden
from .zeitprogramm import BLOCK_SCHEMA, SCHALTPUNKT_SCHEMA, WOCHENTAGE, WindhagerTimeProgramSensor

_LOGGER = logging.getLogger(__name__)


# Der Coordinator holt jeden Wert gebündelt, und die Anfragen an die Anlage
# begrenzt der Client über seine eigene Warteschlange. Eine zweite Bremse in
# Home Assistant würde nur den Abruf verzögern, den es gar nicht gibt.
PARALLEL_UPDATES = 0
# Höchstwerte der Ganzzahltypen, mit denen die Steuerung „kein Wert“ meldet.
PLATZHALTER = frozenset({255, 32767, 65535, 2147483647, 4294967295})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    """Set up Windhager sensors from a config entry."""
    for art in SENSOR_ARTEN:
        automatik_anmelden(hass, entry, async_add_entities, art)
    for art in SYSTEM_SENSOREN:
        system_anmelden(hass, entry, async_add_entities, art)
    befund_anmelden(hass, entry, async_add_entities)
    pflege_anmelden(hass, entry, async_add_entities)
    brennstoff_anmelden(hass, entry, async_add_entities)

    an_der_plattform_anmelden(dienste_anmelden)
    stoerspeicher_anmelden(hass, entry, async_add_entities)
    anlagenzustand_anmelden(hass, entry, async_add_entities)
    verbindung_anmelden(hass, entry, async_add_entities)
    uhrzeit_anmelden(hass, entry, async_add_entities)
    neustart_hinweis_anmelden(hass, entry, async_add_entities)
    preisquelle_anmelden(hass, entry, async_add_entities)

    async_setup_entities(
        hass,
        entry,
        async_add_entities,
        {
            "temperature": WindhagerTemperatureSensor,
            "sensor": WindhagerGenericSensor,
            "enum_sensor": enum_sensor,
            "string_sensor": WindhagerStringSensor,
            "time_program": WindhagerTimeProgramSensor,
            "device_status": WindhagerDeviceStatusSensor,
            "message_text": WindhagerMessageTextSensor,
            "message_list": WindhagerMessageListSensor,
            "zaehler_heute": WindhagerAbleitungSensor,
            "zaehler_start": WindhagerAbleitungSensor,
            "schaltpunkt": WindhagerSchaltpunktSensor,
            "schaltpunkt_abstand": WindhagerSchaltpunktAbstandSensor,
            "ww_abstand": WindhagerWarmwasserAbstandSensor,
            "kessel_am_bus": WindhagerKesselAmBusSensor,
            "laufzeit": WindhagerLaufzeitSensor,
            "laufzeit_heute": WindhagerLaufzeitSensor,
        },
    )


def dienste_anmelden(anmelden: Anmelden) -> None:
    """Die Aktionen am Sensor; jede erreicht nur Sensoren, die sie ausführen können."""
    anmelden("meldungen_loeschen", {}, "leeren", required_features=[SensorMerkmal.MELDUNGEN_LEEREN])
    # Quittieren, Zurücksetzen und Löschen im Störspeicher des Bediengeräts.
    eintrag = {vol.Required("eintrag"): vol.Coerce(int)}
    stoerspeicher = [SensorMerkmal.STOERSPEICHER]
    for name, methode in (
        ("stoerung_quittieren", "async_quittieren"),
        ("stoerung_zuruecksetzen", "async_zuruecksetzen"),
        ("stoerung_loeschen", "async_loeschen"),
    ):
        anmelden(name, eintrag, methode, required_features=stoerspeicher)

    # Service zum Schreiben eines Zeitprogramms (Heiz-/WW-Programm). Ziel ist
    # eine Zeitprogramm-Sensor-Entity. Entweder mehrere "blocks" (volle
    # Kontrolle, je Block Wochentage + Schaltpunkte) ODER vereinfacht
    # "switch_points" (+ optional "weekdays", Standard: täglich).
    anmelden(
        "set_time_program",
        {
            vol.Optional("weekdays"): WOCHENTAGE,
            vol.Optional("switch_points"): [SCHALTPUNKT_SCHEMA],
            vol.Optional("blocks"): [BLOCK_SCHEMA],
        },
        "async_set_time_program",
        required_features=[SensorMerkmal.ZEITPROGRAMM],
    )
    anmelden(
        "zaehler_nachtragen",
        {vol.Optional("wert"): vol.Coerce(float), vol.Optional("dazu"): vol.Coerce(float)},
        "async_zaehler_nachtragen",
        required_features=[SensorMerkmal.ZAEHLER_NACHTRAGEN],
    )


class WindhagerTemperatureSensor(WindhagerEntity, SensorEntity):
    """Temperature sensor."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1
    _wiederherstellbar = True

    @property
    def native_value(self) -> float | None:
        wert = self.float_value
        return wert if wert is not None else endliche_zahl(self.letzter_zustand)


class WindhagerGenericSensor(MitWaehrung, WindhagerEntity, SensorEntity):
    """Generic numeric sensor.

    Einheit, Geräteklasse, Statistikklasse und Anzeigegenauigkeit stehen im
    Deskriptor – der Client leitet sie aus der Einheitentabelle ab. Ohne
    Statistikklasse führt Home Assistant keinen Langzeitverlauf; ohne
    Geräteklasse fehlt dem Wert Symbol und Umrechnung.
    """

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._attr_native_unit_of_measurement = device_info.get("unit")
        state_class = device_info.get("state_class")
        if state_class in STATE_CLASS_MAP:
            self._attr_state_class = STATE_CLASS_MAP[state_class]
        device_class = device_info.get("device_class")
        if device_class in DEVICE_CLASSES:
            self._attr_device_class = SensorDeviceClass(device_class)
        if (stellen := device_info.get("precision")) is not None:
            self._attr_suggested_display_precision = stellen
        # Über dem Höchstwert steht oft die Platzhaltermarke der Anlage; Zähler mit zu engem
        # Bereich (0 bis 1) zählen trotzdem weiter, deshalb gelten nur die Marken als unbekannt.
        self._hoechstwert = endliche_zahl(device_info.get("max"))
        if gnmn_aus_oid(self._oid) in NUR_AUFWAERTS:
            self._attr_supported_features = SensorMerkmal.ZAEHLER_NACHTRAGEN

    @property
    def native_value(self) -> int | float | None:
        wert = anzeigezahl(self.raw_value)
        if wert is None:
            return anzeigezahl(self.letzter_zustand)
        if self._hoechstwert is not None and wert > self._hoechstwert and wert in PLATZHALTER:
            return None
        return wert

    async def _administrator_verlangen(self) -> None:
        """Ein Aufruf mit Benutzer braucht Administratorrechte; Automationen tragen keinen."""
        if self._context is None or self._context.user_id is None:
            return
        benutzer = await self.hass.auth.async_get_user(self._context.user_id)
        if benutzer is None or not benutzer.is_admin:
            raise Unauthorized(context=self._context, entity_id=self.entity_id)

    async def async_zaehler_nachtragen(
        self, wert: float | None = None, dazu: float | None = None
    ) -> None:
        """Einen verlorenen Gesamtzähler nachtragen; der Client nimmt nur Werte über dem Stand an.

        `dazu` rechnet der Client unter der Sperre des Zählers auf den frisch gelesenen Stand.
        """
        await self._administrator_verlangen()
        if wert is not None and dazu is None:
            await self._async_write(str(int(wert)) if float(wert).is_integer() else str(wert))
            return
        if wert is not None or dazu is None:
            raise mit_text(WindhagerValueError, "zaehler_wert_oder_dazu")
        if not (math.isfinite(dazu) and dazu > 0):
            raise mit_text(WindhagerValueError, "zaehler_dazu_positiv")
        await self._async_write(None, dazu=dazu)


class WindhagerEnumSensor(WindhagerEntity, SensorEntity):
    """Read-only sensor that maps a numeric value to its German enum text.

    The device reports the actually possible values in its metadata
    ("enum": "[0,1,...]"); unknown values get a generic label so the
    ENUM device class contract (value in options) always holds.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _wiederherstellbar = True

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        # Angezeigt wird aus der vollen Tabelle, nicht aus der Auswahl in "enum";
        # die Anzeige meldet auch nicht wählbare Werte. Ein Wert ohne Text kommt
        # erst als aktueller Zustand in `options`.
        self._labels = dict(sorted(self.enum_map.items()))
        if schluessel := ZUSTANDSSCHLUESSEL.get(self._descriptor.get("enum") or ""):
            self._attr_translation_key = schluessel[0]

    def _ersatzname(self, raw: int) -> str:
        return self._ersatztext("Unbekannt ({wert})", raw)

    @property
    def options(self) -> list[str]:
        """Mögliche Zustände.

        Die Geräteklasse ENUM verlangt, dass der aktuelle Zustand in dieser
        Liste steht – auch ein unbekannter Wert muss also aufgenommen werden,
        sonst verwirft Home Assistant den Zustand mit einer Fehlermeldung.
        """
        namen = set(self._labels.values())
        if (aktuell := self.native_value) is not None:
            namen.add(aktuell)
        return sorted(namen)

    def _zustandstext(self) -> str | None:
        """Der achtstellige Hexadezimaltext eines Zustandsbytes, sonst None."""
        roh = self.raw_value
        zustand = (self._descriptor.get("enum") or "") in ZUSTAND_IM_ERSTEN_BYTE
        return roh if zustand and isinstance(roh, str) and len(roh) == 8 else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Bei einem Zustandsbyte dazu Betriebsweise, Brennstoffzuführung und Brennerphase."""
        attribute = dict(super().extra_state_attributes or {})
        if (roh := self._zustandstext()) is not None:
            klasse = geraeteklassen(self.coordinator).get(knoten(self._descriptor) or "")
            attribute.update(zustand_zusatz(roh, klasse))
        return attribute or None

    @property
    def int_value(self) -> int | None:
        """Der Zahlenwert; bei einem Zustandsbyte das erste Byte des Hexadezimaltexts."""
        if (roh := self._zustandstext()) is not None:
            try:
                return int(roh[:2], 16)
            except ValueError:
                return None
        return super().int_value

    @property
    def native_value(self) -> str | None:
        # Ohne Vorratsbehälter gibt es keinen Stand; auch der gespeicherte Zustand gilt dann nicht.
        if self._oid in getattr(getattr(self.coordinator, "client", None), "ohne_behaelter", ()):
            return None
        raw = self.int_value
        if raw is None:
            return self.letzter_zustand
        label = self._labels.get(raw)
        if label is None:
            _LOGGER.debug(
                "Enum-Wert %s nicht in der Tabelle für %s (%s)", raw, self.name, self._oid
            )
            return self._ersatzname(raw)
        return label


class WindhagerBefuellungSensor(BefuellungMerker, WindhagerEnumSensor):
    """`39/107` Lagerraum befüllen: Freigabe samt Beginn der letzten Befüllung."""


def enum_sensor(coordinator: Any, device_info: dict) -> WindhagerEnumSensor:
    """Der Auswahlsensor eines Datenpunkts; die Freigabe der Befüllung merkt sich dazu ihren Beginn."""
    if gnmn_aus_oid(device_info.get("oid")) == FREIGABE_BEFUELLUNG:
        return WindhagerBefuellungSensor(coordinator, device_info)
    return WindhagerEnumSensor(coordinator, device_info)


class WindhagerStringSensor(WindhagerEntity, SensorEntity):
    """Sensor that exposes the raw string value (e.g. times, versions)."""

    _wiederherstellbar = True

    @property
    def native_value(self) -> str | None:
        wert = self.raw_value if self.raw_value is not None else self.letzter_zustand
        # Home Assistant lehnt Zustände über 255 Zeichen ab und protokolliert einen Fehler.
        return wert if wert is None or len(str(wert)) <= 255 else str(wert)[:254] + "…"
