"""Der Strompreis des Hauses: fest oder aus einer Preis-Entität, einmal für alle Anlagen des Eintrags.

Er dient der Anzeige und den Kosten. Der Energy Pilot behält seine eigene Preis-Entität je Anlage.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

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

CONF_ART = "strompreis_art"
CONF_FEST = "strompreis_fest"
CONF_ENTITAET = "strompreis_entitaet"
CONF_LIEFERT = "strompreis_liefert"
CONF_ZUSCHLAG = "strompreis_zuschlag"
CONF_STEUER = "strompreis_steuer"

FEST, ENTITAET = "fest", "entitaet"
MARKTPREIS, ENDPREIS = "marktpreis", "endpreis"

# Je Option ihre Vorgabe; ohne festen Preis und ohne Entität ist kein Strompreis eingetragen.
VORGABEN: dict[str, Any] = {
    CONF_ART: FEST,
    CONF_FEST: None,
    CONF_ENTITAET: None,
    CONF_LIEFERT: MARKTPREIS,
    CONF_ZUSCHLAG: 0.0,
    CONF_STEUER: 0.0,
}
OPTIONEN = frozenset(VORGABEN)

# Ein Endpreis enthält Zuschlag und Steuer schon; beide zählten sonst doppelt.
NUR_BEI: dict[str, dict[str, str]] = {
    CONF_FEST: {CONF_ART: FEST},
    CONF_ENTITAET: {CONF_ART: ENTITAET},
    CONF_LIEFERT: {CONF_ART: ENTITAET},
    CONF_ZUSCHLAG: {CONF_ART: ENTITAET, CONF_LIEFERT: MARKTPREIS},
    CONF_STEUER: {CONF_ART: ENTITAET, CONF_LIEFERT: MARKTPREIS},
}


def _wahl(werte: tuple[str, ...], schluessel: str) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=list(werte), mode=SelectSelectorMode.LIST, translation_key=schluessel
        )
    )


def _zahl(kleinste: float, groesste: float, einheit: str) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=kleinste,
            max=groesste,
            step=0.01,
            unit_of_measurement=einheit,
            mode=NumberSelectorMode.BOX,
        )
    )


def felder(options: Mapping[str, Any]) -> dict[Any, Any]:
    """Die Felder im Schritt „Allgemein“, vorbelegt mit der gespeicherten Wahl."""
    arten: dict[str, Any] = {
        CONF_ART: _wahl((FEST, ENTITAET), CONF_ART),
        CONF_FEST: _zahl(0.01, 500, "ct/kWh"),
        CONF_ENTITAET: EntitySelector(EntitySelectorConfig(domain="sensor")),
        CONF_LIEFERT: _wahl((MARKTPREIS, ENDPREIS), CONF_LIEFERT),
        CONF_ZUSCHLAG: _zahl(0, 200, "ct/kWh"),
        CONF_STEUER: _zahl(0, 100, "%"),
    }
    schema = {}
    for schluessel, pruefer in arten.items():
        vorgabe = VORGABEN[schluessel]
        wert = options.get(schluessel, vorgabe)
        if vorgabe is None:
            marke = vol.Optional(schluessel, description={"suggested_value": wert})
        else:
            marke = vol.Required(schluessel, default=wert)
        schema[marke] = pruefer
    return schema


def uebernehmen(options: dict[str, Any], eingabe: Mapping[str, Any]) -> None:
    """Die Eingaben speichern; ein leeres Feld und eine unveränderte Vorgabe stehen nicht in den Optionen."""
    for schluessel, vorgabe in VORGABEN.items():
        wert = eingabe.get(schluessel, vorgabe)
        if wert in (None, "", vorgabe):
            options.pop(schluessel, None)
        else:
            options[schluessel] = wert
