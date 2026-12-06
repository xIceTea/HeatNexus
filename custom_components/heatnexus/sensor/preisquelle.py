"""Woher die Wärmepumpe ihre Strompreise hat, als Sensor am Gerät der Wärmepumpe.

Das Bediengerät liefert eigene Preise, wenn es einen Tarif hat; sonst liefert HeatNexus die Preise aus
Home Assistant, sofern die Option dafür eingeschaltet ist.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ..const import DOMAIN
from ..stromtarif_lauf import (
    FCT_TYPE,
    QUELLE_AUS,
    QUELLE_BEDIENGERAET,
    QUELLE_HA,
    QUELLE_KEINE,
    preisquelle,
)
from ..stromtarif_takt import signal
from ..texte import NameInSpracheDesEintrags


def _waermepumpe(coordinator: Any) -> str | None:
    """Gerätekennung der Wärmepumpe mit Energy Pilot."""
    return next(
        (
            d["device_id"]
            for d in getattr(coordinator.client, "devices", None) or ()
            if d.get("fct_type") == FCT_TYPE and d.get("device_id")
        ),
        None,
    )


def kennung(geraet: str) -> str:
    """Kennung des Sensors „Preisquelle“ an einer Wärmepumpe."""
    return f"{geraet}-preisquelle"


def kennungen(coordinators: dict) -> set[str]:
    """Die Sensoren aller Anlagen mit erkannter Wärmepumpe."""
    return {kennung(g) for c in coordinators.values() if (g := _waermepumpe(c)) is not None}


class PreisquelleSensor(NameInSpracheDesEintrags, CoordinatorEntity, SensorEntity):
    """Bediengerät, Home Assistant, keine Preise oder Lieferung aus HeatNexus abgeschaltet."""

    _attr_has_entity_name = True
    _attr_translation_key = "preisquelle"
    _attr_icon = "mdi:cash-sync"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [QUELLE_HA, QUELLE_BEDIENGERAET, QUELLE_KEINE, QUELLE_AUS]

    def __init__(self, coordinator: Any, entry_id: str, host: str, geraet: str) -> None:
        super().__init__(coordinator)
        self._signal = signal(entry_id, host)
        self._attr_unique_id = kennung(geraet)
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, geraet)})

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self._signal, self.async_write_ha_state)
        )

    @property
    def native_value(self) -> str | None:
        return preisquelle(getattr(self.coordinator.client, "stromtarif", None))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        lieferung = getattr(self.coordinator.client, "stromtarif", None)
        if lieferung is None or lieferung.beendet or lieferung.grund is None:
            return None
        return {"grund": lieferung.grund}


def anmelden(hass: HomeAssistant, entry: Any, async_add_entities: Any) -> None:
    """Je Anlage mit Wärmepumpe ein Sensor, sobald die Wärmepumpe erkannt ist."""
    bekannt: set[str] = set()

    @callback
    def _pruefen() -> None:
        neu = []
        for host, coordinator in entry.runtime_data["coordinators"].items():
            if (geraet := _waermepumpe(coordinator)) is None or geraet in bekannt:
                continue
            bekannt.add(geraet)
            neu.append(PreisquelleSensor(coordinator, entry.entry_id, host, geraet))
        if neu:
            async_add_entities(neu)

    _pruefen()
    for coordinator in entry.runtime_data["coordinators"].values():
        entry.async_on_unload(coordinator.async_add_listener(_pruefen))
