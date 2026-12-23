"""Kennungen der Pflege- und Brennstoff-Entitäten; eingefroren, deshalb nur hier gebildet."""

from __future__ import annotations

from collections.abc import Iterable

from .pflege import KALENDER, LAUFZEIT, SELBST, befund_kennung


def befund(device_id: str, art: str) -> str:
    """Kennung eines Befund-Sensors am Gerät des Heizkreises, Kessels oder der Quelle."""
    return f"{device_id}-befund-{art}"


def pflege_teil(device_id: str, art: str, teil: str) -> str:
    """Kennung von Datum (`zuletzt`), Taste (`erledigt`) oder Rest (`rest`) einer Pflege."""
    return f"{device_id}-pflege-{art}-{teil}"


def pflege(device_id: str, art: str, weise: str) -> dict[str, str]:
    """Kennung → Domäne der Entitäten einer Pflege; Taste und Rest je nach ihrer Weise."""
    gefunden = {befund_kennung(device_id, f"pflege_{art}") or "": "sensor"}
    if weise != SELBST:
        gefunden[pflege_teil(device_id, art, "zuletzt")] = "date"
    if weise in (KALENDER, LAUFZEIT):
        gefunden[pflege_teil(device_id, art, "erledigt")] = "button"
    if weise == LAUFZEIT:
        gefunden[pflege_teil(device_id, art, "rest")] = "number"
    return gefunden


def vorrat(device_id: str) -> str:
    """Kennung des Vorrats im Lager."""
    return f"{device_id}-brennstoffvorrat"


def einstellung(device_id: str, art: str) -> str:
    """Kennung der Einstellung `fuellmenge` oder `heizwert` der Brennstoffrechnung."""
    return f"{device_id}-brennstoff-{art}"


def energie(device_id: str) -> str:
    """Kennung des Energiezählers für den Brennstoff."""
    return f"{device_id}-brennstoff-energie"


def sack(device_id: str, kg: float) -> str:
    """Kennung der Taste je Sackgröße; in Gramm, damit kein Dezimalzeichen darin steht."""
    return f"{device_id}-brennstoff-sack-{round(kg * 1000)}"


def saecke(device_id: str, kgs: Iterable[float]) -> dict[str, str]:
    """Kennung → Domäne der Tasten je Sackgröße."""
    return {sack(device_id, kg): "button" for kg in kgs}


def brennstoff(device_id: str, art: str | None = None) -> dict[str, str]:
    """Kennung → Domäne von Befund, Vorrat und Energie, dazu der Einstellung, wenn die Rechnung eine braucht."""
    gefunden = {
        befund(device_id, "brennstoff"): "sensor",
        energie(device_id): "sensor",
        vorrat(device_id): "number",
    }
    if art:
        gefunden[einstellung(device_id, art)] = "number"
    return gefunden
