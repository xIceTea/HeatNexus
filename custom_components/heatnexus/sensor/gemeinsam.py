"""Was mehrere Sensormodule brauchen: Klassenzuordnung und der gespeicherte Zustand."""

from __future__ import annotations

from collections.abc import Mapping
from enum import IntFlag
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity

from ..client.gemeinsam import endliche_zahl


class SensorMerkmal(IntFlag):
    """Was ein Sensor an Aktionen ausführt; Home Assistant ruft eine Aktion nur an Sensoren mit ihrem Merkmal."""

    MELDUNGEN_LEEREN = 1
    STOERSPEICHER = 2
    ZEITPROGRAMM = 4
    ZAEHLER_NACHTRAGEN = 8


STATE_CLASS_MAP = {
    "measurement": SensorStateClass.MEASUREMENT,
    "total": SensorStateClass.TOTAL,
    "total_increasing": SensorStateClass.TOTAL_INCREASING,
}

# Geräteklassen, die aus der Einheitentabelle kommen können. Was Home Assistant
# nicht kennt, bleibt lieber ohne Klasse als mit einer falschen.
DEVICE_CLASSES = {klasse.value for klasse in SensorDeviceClass}


class StandMerker(RestoreEntity):
    """Legt den Stand auch dann für den Neustart ab, wenn die Entität gerade nicht verfügbar ist.

    Home Assistant lässt die Attribute einer nicht verfügbaren Entität weg.
    """

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        return RestoredExtraData(dict(self.extra_state_attributes or {}))

    async def _gemerkter_stand(self) -> Mapping[str, Any] | None:
        """Der abgelegte Stand; Bestände früherer Fassungen stehen nur in den Attributen."""
        if (daten := await self.async_get_last_extra_data()) is not None:
            return daten.as_dict()
        alt = await self.async_get_last_state()
        return None if alt is None else alt.attributes


def anzeigezahl(roh: str | None) -> int | float | None:
    """Wie `endliche_zahl`; ohne Dezimalpunkt bleibt es eine Ganzzahl („245", nicht „245.0")."""
    wert = endliche_zahl(roh)
    if roh is not None and wert is not None and "." not in roh and wert.is_integer():
        return int(wert)
    return wert
