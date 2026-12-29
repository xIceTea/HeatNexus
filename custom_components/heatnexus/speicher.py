"""Dateien von HeatNexus lesen und schreiben, ohne dass ein Fehler die Einrichtung aufhält."""

from __future__ import annotations

import logging
from pathlib import Path
import shutil
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.file import WriteError
from homeassistant.util.json import SerializationError

_LOGGER = logging.getLogger(__name__)

# Eine neuere Fassung der Datei, ein Lesefehler oder ein fehlender Umstieg von einer alten Fassung.
UNLESBAR = (HomeAssistantError, OSError, NotImplementedError)


async def ablegen(ablage: Store, daten: Any) -> bool:
    """Sofort speichern, ob es gelang; ein Schreibfehler steht nur im Protokoll.

    Ab HA 2027.1 wirft `async_save` ihn, eine volle Platte bräche sonst Einrichtung und Entladen ab.
    """
    try:
        await ablage.async_save(daten)
    except (SerializationError, WriteError) as fehler:
        _LOGGER.error("%s nicht gespeichert: %s", ablage.key, fehler)
        return False
    return True


async def sicher_ablegen(ablage: Store, daten: Any) -> bool:
    """Speichern und zurücklesen, ob der Stand wirklich abgelegt ist.

    Bis HA 2026.12 steht ein Schreibfehler nur im Protokoll, und `async_save` kehrt normal zurück.
    """
    if not await ablegen(ablage, daten):
        return False
    try:
        return bool(await ablage.async_load() == daten)
    except UNLESBAR:
        return False


def datei_sichern(pfad: str) -> None:
    """Eine unlesbare Datei neben sich kopieren, bevor der nächste Schreibvorgang sie ersetzt."""
    datei = Path(pfad)
    if not datei.exists():
        return
    stand = datei.stat().st_mtime
    if not any(k.stat().st_mtime == stand for k in datei.parent.glob(f"{datei.name}.kaputt-*")):
        shutil.copy2(datei, datei.with_name(f"{datei.name}.kaputt-{dt_util.now():%Y%m%d%H%M%S}"))


async def laden_oder_leer(hass: HomeAssistant, ablage: Store) -> Any:
    """Der Inhalt; eine unlesbare Datei zählt als leer und bleibt als Kopie liegen.

    Nur für Daten, die HeatNexus neu bilden kann.
    """
    try:
        return await ablage.async_load()
    except UNLESBAR as fehler:
        _LOGGER.warning("%s nicht lesbar, beginne leer: %s", ablage.key, fehler)
    try:
        await hass.async_add_executor_job(datei_sichern, ablage.path)
    except OSError as fehler:
        _LOGGER.error("%s nicht gesichert: %s", ablage.key, fehler)
    return None
