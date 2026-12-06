"""Wann der Neustart-Hinweis des InfoWIN Touch voraussichtlich kommt, als Sensor am Gerät „Steuerung“.

Für Automationen, etwa eine Erinnerung einige Tage vorher.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from ..abruflage import lage
from ..client.gemeinsam import ist_touch
from ..const import DOMAIN
from ..entity import steuerung_kennung
from ..texte import NameInSpracheDesEintrags


def kennung(coordinator: Any) -> str:
    """Kennung des Sensors „Neustart-Hinweis“ einer Steuerung."""
    return f"{steuerung_kennung(coordinator)}-neustart_hinweis"


def _touch(coordinator: Any) -> bool:
    if getattr(coordinator, "protokoll", None) is not None:
        return True
    return ist_touch(getattr(coordinator.client, "geraeteinfo", None))


def kennungen(coordinators: dict) -> set[str]:
    """Die Sensoren aller Steuerungen, die sich als InfoWIN Touch zu erkennen gegeben haben."""
    return {kennung(c) for c in coordinators.values() if _touch(c)}


class NeustartHinweisSensor(NameInSpracheDesEintrags, CoordinatorEntity, SensorEntity):
    """Datum, an dem das Zugriffsprotokoll beim jetzigen Abruf die Schwelle des Hinweises erreicht."""

    _attr_has_entity_name = True
    _attr_translation_key = "neustart_hinweis"
    _attr_icon = "mdi:restart-alert"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"abfragen_seit_neustart"})

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = kennung(coordinator)
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, steuerung_kennung(coordinator))})

    @property
    def _protokoll(self) -> dict[str, Any] | None:
        if self.coordinator.protokoll is None:
            return None
        return lage(self.coordinator)["protokoll"]

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.protokoll is not None

    @property
    def native_value(self) -> datetime | None:
        am = (self._protokoll or {}).get("hinweis_am")
        return dt_util.parse_datetime(am) if am else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        stand = self._protokoll
        if stand is None:
            return None
        return {
            "abfragen_seit_neustart": stand["anfragen"],
            "gezaehlt_seit": stand["seit"],
            "laufzeit_tage": self.coordinator.protokoll.laufzeit_tage,
        }


def anmelden(hass: HomeAssistant, entry: Any, async_add_entities: Any) -> None:
    """Je InfoWIN Touch einen Sensor, sobald sich die Steuerung zu erkennen gegeben hat."""
    bekannt: set[str] = set()

    @callback
    def _pruefen() -> None:
        neu = []
        for coordinator in entry.runtime_data["coordinators"].values():
            if not _touch(coordinator):
                continue
            if (eigene := kennung(coordinator)) not in bekannt:
                bekannt.add(eigene)
                neu.append(NeustartHinweisSensor(coordinator))
        if neu:
            async_add_entities(neu)

    _pruefen()
    for coordinator in entry.runtime_data["coordinators"].values():
        entry.async_on_unload(coordinator.async_add_listener(_pruefen))
