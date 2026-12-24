"""Wann der Neustart-Hinweis des InfoWIN Touch voraussichtlich kommt, als Sensor am Gerät „Steuerung“.

Für Automationen, etwa eine Erinnerung einige Tage vorher.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ..abruflage import protokoll_stand
from ..const import DOMAIN
from ..entity import steuerung_kennung
from ..texte import NameInSpracheDesEintrags


def kennung(coordinator: Any) -> str:
    """Kennung des Sensors „Neustart-Hinweis“ einer Steuerung."""
    return f"{steuerung_kennung(coordinator)}-neustart_hinweis"


def kennungen(coordinators: dict) -> set[str]:
    """Die Sensoren aller InfoWIN Touch; ohne Auskunft über das Modell gilt der Sensor weiter."""
    return {
        kennung(c)
        for c in coordinators.values()
        if c.client.ist_touch or not getattr(c.client, "geraeteinfo", None)
    }


class NeustartHinweisSensor(NameInSpracheDesEintrags, CoordinatorEntity, SensorEntity):
    """Tag, an dem das Zugriffsprotokoll beim jetzigen Abruf die Schwelle des Hinweises erreicht."""

    _attr_has_entity_name = True
    _attr_translation_key = "neustart_hinweis"
    _attr_icon = "mdi:restart-alert"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = kennung(coordinator)
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, steuerung_kennung(coordinator))})

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.protokoll is not None

    @property
    def native_value(self) -> date | None:
        """Der Tag des Hinweises; der Zustand wechselt erst, wenn er sich verschiebt."""
        am = (protokoll_stand(self.coordinator) or {}).get("hinweis_am")
        return date.fromisoformat(am) if am else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        # Ohne Zähler: Jede Änderung eines Attributs schriebe eine Zeile in den Rekorder.
        if (protokoll := self.coordinator.protokoll) is None:
            return None
        return {"gezaehlt_seit": protokoll.seit, "laufzeit_tage": protokoll.laufzeit_tage}


def anmelden(hass: HomeAssistant, entry: Any, async_add_entities: Any) -> None:
    """Je InfoWIN Touch einen Sensor, sobald sich die Steuerung zu erkennen gegeben hat."""
    bekannt: set[str] = set()

    @callback
    def _pruefen() -> None:
        neu = []
        for coordinator in entry.runtime_data["coordinators"].values():
            if not coordinator.client.ist_touch:
                continue
            if (eigene := kennung(coordinator)) not in bekannt:
                bekannt.add(eigene)
                neu.append(NeustartHinweisSensor(coordinator))
        if neu:
            async_add_entities(neu)

    _pruefen()
    for coordinator in entry.runtime_data["coordinators"].values():
        entry.async_on_unload(coordinator.async_add_listener(_pruefen))
