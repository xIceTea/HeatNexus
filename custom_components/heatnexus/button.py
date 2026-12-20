"""Button platform for the Windhager integration."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .automatik.entitaeten import TASTEN_ARTEN
from .automatik.entitaeten import anmelden as automatik_anmelden
from .befund.brennstoff_entitaeten import anmelden_taste as sack_anmelden
from .befund.brennstoff_entitaeten import dienst_anmelden_taste
from .befund.pflege_entitaeten import anmelden_taste
from .befund.waermepumpe_entitaeten import anmelden_taste as verdampfer_taste
from .dienste import an_der_plattform_anmelden
from .entity import WindhagerEntity, async_setup_entities

# Der Coordinator holt jeden Wert gebündelt, und die Anfragen an die Anlage
# begrenzt der Client über seine eigene Warteschlange. Eine zweite Bremse in
# Home Assistant würde nur den Abruf verzögern, den es gar nicht gibt.
PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    """Set up Windhager buttons from a config entry."""
    for art in TASTEN_ARTEN:
        automatik_anmelden(hass, entry, async_add_entities, art)
    async_setup_entities(
        hass,
        entry,
        async_add_entities,
        {"button": WindhagerButton, "refresh": WindhagerAbfrageTaste},
    )
    anmelden_taste(hass, entry, async_add_entities)
    verdampfer_taste(hass, entry, async_add_entities)
    sack_anmelden(hass, entry, async_add_entities)
    an_der_plattform_anmelden(dienst_anmelden_taste)


class WindhagerButton(WindhagerEntity, ButtonEntity):
    """Button that writes a fixed value to a datapoint when pressed.

    Used e.g. for "Serviceausbrand starten" (writes 6 to 9/75) and
    "Sonden zurücksetzen". For destructive actions add a confirmation in
    the dashboard:

        type: button
        entity: button.purowin_serviceausbrand_starten
        confirmation:
          text: Serviceausbrand wirklich starten? Der Vorgang dauert ca. 1 Stunde
                und kann nicht abgebrochen werden.
    """

    _require_value_for_available = False
    # Ihr Wert wird nie angezeigt; zyklisch gelesen kostet er nur eine Anfrage.
    _register_poll_oid = False

    def __init__(self, coordinator, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._press_value = device_info.get("press_value", "1")

    async def async_press(self) -> None:
        _LOGGER.debug(
            "Taste %s schreibt %s auf %s",
            self.name,
            self._press_value,
            self._oid,
        )
        await self._async_write(self._press_value)


class WindhagerAbfrageTaste(WindhagerEntity, ButtonEntity):
    """Liest die Werte eines Anlagenteils sofort, statt auf den Takt zu warten."""

    _require_value_for_available = False

    async def async_press(self) -> None:
        oids = self.coordinator.client.geraet_oids(self._descriptor.get("device_id"))
        if oids:
            await self.coordinator.werte_nachlesen(oids)
