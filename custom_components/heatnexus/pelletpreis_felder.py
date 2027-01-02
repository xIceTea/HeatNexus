"""Felder für den Pelletpreis unter „Allgemein“: Preis-Entität, Gewicht des Preises und Vorlauf."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from . import pelletpreis

CONF_ENTITAET = "pelletpreis_entitaet"
CONF_EINHEIT = "pelletpreis_einheit"
CONF_VORLAUF = "pelletpreis_vorlauf"

VORGABEN: dict[str, Any] = {
    CONF_ENTITAET: None,
    CONF_EINHEIT: None,
    CONF_VORLAUF: pelletpreis.VORLAUF_TAGE,
}
OPTIONEN = frozenset(VORGABEN)


def felder(options: Mapping[str, Any]) -> dict[Any, Any]:
    """Die Felder im Schritt „Allgemein“, vorbelegt mit der gespeicherten Wahl."""

    def wahl(feld: str) -> vol.Optional:
        return vol.Optional(feld, description={"suggested_value": options.get(feld)})

    return {
        wahl(CONF_ENTITAET): EntitySelector(
            EntitySelectorConfig(domain=["sensor", "number", "input_number"])
        ),
        wahl(CONF_EINHEIT): SelectSelector(
            SelectSelectorConfig(
                options=list(pelletpreis.JE_TONNE),
                mode=SelectSelectorMode.LIST,
                translation_key=CONF_EINHEIT,
            )
        ),
        vol.Required(CONF_VORLAUF, default=vorlauf(options)): NumberSelector(
            NumberSelectorConfig(
                min=0,
                max=pelletpreis.VORLAUF_MAX_TAGE,
                step=1,
                unit_of_measurement="d",
                mode=NumberSelectorMode.BOX,
            )
        ),
    }


def vorlauf(options: Mapping[str, Any]) -> int:
    """Tage zwischen Bestellung und Lieferung."""
    return int(options.get(CONF_VORLAUF, pelletpreis.VORLAUF_TAGE))


def stand(hass: HomeAssistant, vergleich: str | None) -> dict[str, Any]:
    """Womit das Panel den Preis schon beim Eintragen rechnet, und warum der Vergleich fehlt."""
    waehrung = hass.config.currency
    return {
        "faktoren": pelletpreis.faktoren(waehrung),
        "offen": pelletpreis.offene_einheiten(waehrung),
        "vergleich": vergleich,
    }
