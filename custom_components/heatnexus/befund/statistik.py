"""Langzeitstatistik von Home Assistant, gelesen über den Rekorder."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Literal

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from homeassistant.components.recorder.statistics import StatisticsRow


async def lesen(
    hass: HomeAssistant,
    ids: set[str],
    arten: set[str],
    tage: int,
    schritt: Literal["hour", "day"] = "hour",
) -> dict[str, list[StatisticsRow]]:
    """Je Entität die Zeilen der letzten `tage` Tage bis gestern."""
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period

    ende = dt_util.start_of_local_day()
    return await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        ende - timedelta(days=tage),
        ende,
        ids,
        schritt,
        None,
        arten,
    )


async def einheit(hass: HomeAssistant, entity_id: str) -> str | None:
    """Die Einheit, in der die Statistik der Entität geführt wird; ohne Statistik `None`."""
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import get_metadata

    angaben = await get_instance(hass).async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={entity_id})
    )
    return angaben[entity_id][1]["unit_of_measurement"] if entity_id in angaben else None
