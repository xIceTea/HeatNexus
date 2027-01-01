"""Wann der Lagerraum zuletzt befüllt wurde, als Attribut an `39/107` Lagerraum befüllen.

Die Taste in Home Assistant weiß nur von eigenen Anforderungen. Die Freigabe der Steuerung zählt auch,
was am Bediengerät angefordert wurde.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from functools import partial
import logging
from typing import Any

from homeassistant.core import State
from homeassistant.helpers.restore_state import RestoredExtraData
from homeassistant.util import dt as dt_util

from .gemeinsam import StandMerker

_LOGGER = logging.getLogger(__name__)

ADRESSE = "39/107"
FREIGEGEBEN = 1
ATTRIBUT = "letzte_befuellung"
OHNE_WERT = ("unknown", "unavailable", "")


def letzter_beginn(zustaende: Iterable[State], freigegeben: str) -> datetime | None:
    """Beginn der letzten Freigabe im Verlauf; ein Ausfall mittendrin beginnt keine neue."""
    beginn = vorher = None
    for zustand in zustaende:
        if zustand.state in OHNE_WERT:
            continue
        if zustand.state == freigegeben and vorher != freigegeben:
            beginn = zustand.last_changed
        vorher = zustand.state
    return beginn


class BefuellungMerker(StandMerker):
    """Merkt sich den Beginn der letzten Freigabe über Neustarts hinweg."""

    _beginn: datetime | None = None
    _war_frei: bool | None = None
    # Start mit laufender Freigabe nach einem Ausfall: Den Beginn kennt nur die Aufzeichnung.
    _ungewiss: datetime | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        verlauf = "recorder" in self.hass.config.components
        ausfall = False
        stand = await self._gemerkter_stand() or {}
        self._beginn = dt_util.parse_datetime(str(stand.get(ATTRIBUT) or ""))
        if isinstance(frei := stand.get("freigegeben"), bool):
            self._war_frei = frei
        elif (alt := await self.async_get_last_state()) is not None:
            if alt.state not in OHNE_WERT:
                self._war_frei = alt.state == self._labels.get(FREIGEGEBEN)
            else:
                ausfall = verlauf
        if ausfall and self.int_value == FREIGEGEBEN:
            self._ungewiss, self._war_frei = dt_util.utcnow(), True
        self._freigabe_merken()
        if self._beginn is None and verlauf:
            self.hass.async_create_background_task(
                self._aus_verlauf(), f"heatnexus_befuellung_{self.entity_id}"
            )

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        beginn = self._beginn.isoformat() if self._beginn is not None else None
        return RestoredExtraData({ATTRIBUT: beginn, "freigegeben": self._war_frei})

    async def _aus_verlauf(self) -> None:
        """Einmalig den Beginn aus der Aufzeichnung holen, solange keiner gemerkt ist."""
        from homeassistant.components.recorder import get_instance, history

        abfrage = partial(
            history.state_changes_during_period,
            self.hass,
            dt_util.utc_from_timestamp(0),
            entity_id=self.entity_id,
            no_attributes=True,
        )
        try:
            verlauf = await get_instance(self.hass).async_add_executor_job(abfrage)
        except Exception as fehler:  # die Aufzeichnung ist eine Zugabe, kein Muss
            _LOGGER.debug("Verlauf von %s nicht lesbar: %s", self.entity_id, fehler)
            verlauf = {}
        frei = self._labels.get(FREIGEGEBEN, "")
        bekannt = [z for z in verlauf.get(self.entity_id, []) if z.state not in OHNE_WERT]
        beginn = letzter_beginn(bekannt, frei)
        # Begann die Freigabe erst während des Ausfalls, gilt der Start als Beginn.
        if self._ungewiss is not None and not (bekannt and bekannt[-1].state == frei):
            beginn = self._ungewiss
        if beginn is not None and self._beginn is None:
            self._beginn = beginn
            self.async_write_ha_state()

    def _freigabe_merken(self) -> None:
        if (wert := self.int_value) is None:
            return
        frei = wert == FREIGEGEBEN
        if frei and not self._war_frei:
            self._beginn = dt_util.utcnow()
        self._war_frei = frei

    def _handle_coordinator_update(self) -> None:
        self._freigabe_merken()
        super()._handle_coordinator_update()

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        attribute = dict(super().extra_state_attributes or {})
        if self._beginn is not None:
            attribute[ATTRIBUT] = self._beginn.isoformat()
        return attribute or None
