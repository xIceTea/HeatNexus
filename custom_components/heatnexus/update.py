"""Firmware der LON-Bridge: eingebaute Fassung gegen die, mit der diese HeatNexus-Fassung geprüft ist."""

from __future__ import annotations

from typing import Any

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .entity import bridge_fassung, steuerung_kennung

PARALLEL_UPDATES = 0

# Solange keine Firmware veröffentlicht ist, `None`: Dann gibt es nichts anzubieten und keine Entität.
FIRMWARE_LON_BRIDGE: str | None = None


def kennung(coordinator: Any) -> str:
    """Kennung der Update-Entität einer LON-Bridge."""
    return f"{steuerung_kennung(coordinator)}-firmware"


def kennungen(coordinators: dict) -> set[str]:
    """Die Update-Entitäten aller LON-Bridges; an einer Steuerung mit Netzwerk gibt es keine."""
    if FIRMWARE_LON_BRIDGE is None:
        return set()
    return {
        kennung(c) for c in coordinators.values() if getattr(c.client, "bridge", None) is not None
    }


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: Any
) -> None:
    """Je LON-Bridge eine Entität, sobald die Bridge ihre Fassung genannt hat."""
    bekannt: set[str] = set()
    coordinators = entry.runtime_data["coordinators"]

    @callback
    def _pruefen() -> None:
        neu = []
        for coordinator in coordinators.values():
            eigene = kennung(coordinator)
            if bridge_fassung(coordinator) and eigene not in bekannt:
                bekannt.add(eigene)
                neu.append(BridgeFirmware(coordinator))
        if neu:
            async_add_entities(neu)

    if FIRMWARE_LON_BRIDGE is None:
        return
    _pruefen()
    for coordinator in coordinators.values():
        entry.async_on_unload(coordinator.async_add_listener(_pruefen))


class BridgeFirmware(CoordinatorEntity, UpdateEntity):
    """Meldet eine neuere Firmware; aufgespielt wird sie über die Seite der Bridge."""

    _attr_has_entity_name = True
    # Den Namen „Firmware“ liefert Home Assistant zu dieser Art in jeder Sprache.
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_title = "HeatNexus LON-Bridge"

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = kennung(coordinator)
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, steuerung_kennung(coordinator))})

    @property
    def installed_version(self) -> str | None:
        return bridge_fassung(self.coordinator)

    @property
    def latest_version(self) -> str | None:
        return FIRMWARE_LON_BRIDGE
