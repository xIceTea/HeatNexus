"""Number platform for the Windhager integration (Betreiberebene)."""

from __future__ import annotations

import math

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from .befund.brennstoff_entitaeten import anmelden_number, dienst_anmelden
from .befund.pflege_entitaeten import anmelden_zahl as pflege_rest_anmelden
from .dienste import an_der_plattform_anmelden
from .entity import WindhagerEntity, async_setup_entities
from .exceptions import mit_text
from .helpers import MitWaehrung, nachkommastellen

# Der Coordinator holt jeden Wert gebündelt, und die Anfragen an die Anlage
# begrenzt der Client über seine eigene Warteschlange. Eine zweite Bremse in
# Home Assistant würde nur den Abruf verzögern, den es gar nicht gibt.
PARALLEL_UPDATES = 0

# Die Einheitentabelle liefert Geräteklassen für alle Plattformen; das
# Zahlenfeld kennt davon weniger als der Sensor (keine Dauer, keine Energie).
DEVICE_CLASSES = {klasse.value for klasse in NumberDeviceClass}
# Ohne gemeldete Grenze entscheidet die Anlage über den Wert; Home Assistant braucht trotzdem eine.
OHNE_GRENZE = 1_000_000.0


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    """Set up Windhager numbers from a config entry."""
    async_setup_entities(hass, entry, async_add_entities, {"number": WindhagerNumber})
    anmelden_number(hass, entry, async_add_entities)
    pflege_rest_anmelden(hass, entry, async_add_entities)
    an_der_plattform_anmelden(dienst_anmelden)


class WindhagerNumber(MitWaehrung, WindhagerEntity, NumberEntity):
    """Writable number with enforced min/max/step from the Betreiberebene."""

    _require_value_for_available = False

    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._unten = _grenze(device_info.get("min"))
        self._oben = _grenze(device_info.get("max"))
        self._attr_native_min_value = -OHNE_GRENZE if self._unten is None else self._unten
        self._attr_native_max_value = OHNE_GRENZE if self._oben is None else self._oben
        self._attr_native_step = _grenze(device_info.get("step")) or 1
        self._stellen = nachkommastellen(device_info.get("step"))
        self._attr_native_unit_of_measurement = device_info.get("unit")
        device_class = device_info.get("device_class")
        if device_class in DEVICE_CLASSES:
            self._attr_device_class = NumberDeviceClass(device_class)

    @property
    def native_value(self) -> float | None:
        return self.float_value

    async def async_set_native_value(self, value: float) -> None:
        # Ein Dienstaufruf hält die Schrittweite nicht ein: erst auf den Schritt, dann kappen,
        # aber nur an Grenzen, die die Anlage meldet.
        if not math.isfinite(value):
            raise mit_text(
                ServiceValidationError,
                "wert_ausserhalb",
                wert=value,
                min=self.native_min_value,
                max=self.native_max_value,
            )
        basis, schritt = self._unten or 0.0, self._attr_native_step
        value = round(basis + round((value - basis) / schritt) * schritt, 9)
        if self._unten is not None:
            value = max(self._unten, value)
        if self._oben is not None:
            value = min(self._oben, value)
        if self._stellen:
            payload = f"{value:.{self._stellen}f}"
        elif float(value).is_integer():
            payload = str(int(value))
        else:
            payload = f"{value:.1f}"
        await self._async_write(payload)


def _grenze(wert) -> float | None:
    """Grenze der Anlage als Zahl; ohne lesbare Angabe `None`.

    Eine Grenze von 0 ist eine echte Grenze: Bereiche wie -20 bis 0 enden dort.
    """
    if wert is None or wert == "":
        return None
    try:
        return float(wert)
    except (TypeError, ValueError):
        return None
