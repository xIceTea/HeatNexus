"""Was mehrere Sensormodule brauchen: Klassenzuordnung und der gespeicherte Zustand."""

from __future__ import annotations

from enum import IntFlag

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass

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


def anzeigezahl(roh: str | None) -> int | float | None:
    """Wie `endliche_zahl`; ohne Dezimalpunkt bleibt es eine Ganzzahl („245", nicht „245.0")."""
    wert = endliche_zahl(roh)
    if roh is not None and wert is not None and "." not in roh and wert.is_integer():
        return int(wert)
    return wert
