"""Was mehrere Sensormodule brauchen: Klassenzuordnung und der gespeicherte Zustand."""

from __future__ import annotations

from enum import IntFlag

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass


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


def zahl_aus_zustand(zustand: str | None) -> float | None:
    """Einen gespeicherten Zustand als Zahl lesen (oder gar nicht)."""
    if zustand is None:
        return None
    try:
        return float(zustand)
    except (TypeError, ValueError):
        return None


def anzeigezahl(roh: str | None) -> int | float | None:
    """Wie `zahl_aus_zustand`; ohne Dezimalpunkt bleibt es eine Ganzzahl („245", nicht „245.0")."""
    wert = zahl_aus_zustand(roh)
    if roh is not None and wert is not None and "." not in roh and wert.is_integer():
        return int(wert)
    return wert
