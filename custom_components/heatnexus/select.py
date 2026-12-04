"""Select platform for the Windhager integration (Betreiberebene)."""

from __future__ import annotations

from datetime import date
import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .automatik.entitaeten import anmelden as automatik_anmelden
from .entity import WindhagerEntity, async_setup_entities
from .exceptions import WindhagerValueError, mit_text
from .ferienprogramm import URLAUB_BIS, schreibwert

# Der Coordinator holt jeden Wert gebündelt, und die Anfragen an die Anlage
# begrenzt der Client über seine eigene Warteschlange. Eine zweite Bremse in
# Home Assistant würde nur den Abruf verzögern, den es gar nicht gibt.
PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)


def heute() -> date:
    """Das heutige Datum in der Zeitzone von Home Assistant."""
    return dt_util.now().date()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    """Set up Windhager selects from a config entry."""
    async_setup_entities(hass, entry, async_add_entities, {"select": WindhagerSelect})
    automatik_anmelden(hass, entry, async_add_entities, "modus")
    automatik_anmelden(hass, entry, async_add_entities, "ausrichtung")


class WindhagerSelect(WindhagerEntity, SelectEntity):
    """Writable select mapped onto a Windhager enum datapoint.

    Enums can have gaps (e.g. Betriebswahl Puffer 20/15 has no value 5),
    therefore the mapping is dict based, never list-index based.
    """

    _require_value_for_available = False
    # Benennt nur das Attribut `rohwert`; der Name bleibt der des Datenpunkts.
    _attr_translation_key = "heatnexus_select"

    def __init__(self, coordinator, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        # value -> label and label -> value lookups
        self._value_to_label = dict(self.enum_map)
        allowed = device_info.get("allowed")
        if allowed:
            # restrict to values the device actually supports; unknown values
            # get a generic label so they are still selectable
            self._value_to_label = {
                v: self.enum_map[v] if v in self.enum_map else self._ersatztext("Wert {wert}", v)
                for v in allowed
            }
        self._label_to_value: dict[str, int] = {}
        for value, label in sorted(self._value_to_label.items()):
            # Doppelte Beschriftungen bekommen den Wert dazu, damit jede Option wählbar bleibt.
            if label in self._label_to_value:
                label = f"{label} ({value})"
                self._value_to_label[value] = label
            self._label_to_value[label] = value
        self._attr_options = [self._value_to_label[v] for v in sorted(self._value_to_label)]
        self._unbekannt_gemeldet: set[int] = set()

    @property
    def _nicht_angeboten(self) -> int | None:
        """Der gemeldete Wert, wenn er nicht unter den Optionen steht; sonst `None`."""
        raw = self.int_value
        return None if raw is None or raw in self._value_to_label else raw

    @property
    def current_option(self) -> str | None:
        # Home Assistant lässt als Zustand nur angebotene Optionen zu; der Rest bleibt unbekannt.
        fremd = self._nicht_angeboten
        if fremd is not None and fremd not in self._unbekannt_gemeldet:
            self._unbekannt_gemeldet.add(fremd)
            _LOGGER.info(
                "Wert %s steht nicht in der Auswahl für %s (%s)", fremd, self.name, self._oid
            )
        raw = self.int_value
        return None if raw is None else self._value_to_label.get(raw)

    @property
    def extra_state_attributes(self) -> dict | None:
        attribute = super().extra_state_attributes
        fremd = self._nicht_angeboten
        if fremd is None:
            return attribute
        # Kennt die Gerätedatenbank den Wert, zeigt das Panel seinen Text statt der Zahl.
        text = self.enum_map.get(fremd)
        return {**(attribute or {}), "rohwert": fremd, **({"rohwert_text": text} if text else {})}

    async def async_select_option(self, option: str) -> None:
        value = self._label_to_value.get(option)
        if value is None:
            # Stillschweigend zurückspringen sähe aus wie ein verschluckter
            # Klick; als Hinweis steht die Ablehnung an der Entität.
            raise mit_text(
                WindhagerValueError, "einstellung_unbekannt", name=self.name, option=option
            )
        await self._async_write(str(value))
        await self._ferienprogramm_beenden()

    async def _ferienprogramm_beenden(self) -> None:
        """Nach der Betriebswahl ein anstehendes Ferienprogramm beenden, wie am Touch."""
        if not (ende := self._descriptor.get("ferien_ende")):
            return
        praefix = self._oid.rsplit("/", 3)[0]
        oid = f"{praefix}/{URLAUB_BIS}/0"
        aktuell = ((self.coordinator.data or {}).get("oids") or {}).get(oid)
        if wert := schreibwert(ende, aktuell, heute()):
            await self.coordinator.client.update(oid, wert)
            if self.coordinator.data is not None:
                self.coordinator.data.setdefault("oids", {})[oid] = wert
