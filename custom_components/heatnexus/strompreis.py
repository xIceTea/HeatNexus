"""Der Strompreis des Hauses: fest oder aus einer Preis-Entität, einmal für alle Anlagen des Eintrags.

Er dient der Anzeige und den Kosten. Der Energy Pilot behält seine eigene Preis-Entität je Anlage.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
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

from . import stromtarif
from .preisabruf import tagespreise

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


def felder(options: Mapping[str, Any], waehrung: str | None = None) -> dict[Any, Any]:
    """Die Felder im Schritt „Allgemein“, vorbelegt mit der gespeicherten Wahl."""
    einheit = stromtarif.preiseinheit(waehrung)
    arten: dict[str, Any] = {
        CONF_ART: _wahl((FEST, ENTITAET), CONF_ART),
        CONF_FEST: _zahl(0.01, 500, einheit),
        CONF_ENTITAET: EntitySelector(EntitySelectorConfig(domain="sensor")),
        CONF_LIEFERT: _wahl((MARKTPREIS, ENDPREIS), CONF_LIEFERT),
        CONF_ZUSCHLAG: _zahl(0, 200, einheit),
        CONF_STEUER: _zahl(0, 100, "%"),
    }
    schema = {}
    for schluessel, pruefer in arten.items():
        vorgabe = VORGABEN[schluessel]
        wert = options.get(schluessel, vorgabe)
        if vorgabe is None:
            marke: vol.Marker = vol.Optional(schluessel, description={"suggested_value": wert})
        else:
            marke = vol.Required(schluessel, default=wert)
        schema[marke] = pruefer
    return schema


def uebernehmen(
    options: dict[str, Any],
    eingabe: Mapping[str, Any],
    vorgaben: Mapping[str, Any] = MappingProxyType(VORGABEN),
) -> None:
    """Die Eingaben speichern; ein leeres Feld und eine unveränderte Vorgabe stehen nicht in den Optionen."""
    for schluessel, vorgabe in vorgaben.items():
        wert = eingabe.get(schluessel, vorgabe)
        if wert in (None, "", vorgabe):
            options.pop(schluessel, None)
        else:
            options[schluessel] = wert


@dataclass(frozen=True)
class Preise:
    """Der Endpreis in ct/kWh jetzt und, soweit die Quelle sie liefert, je Stunde."""

    fest: bool
    jetzt: float | None
    stunden: list[stromtarif.Stunde]


def eingetragen(options: Mapping[str, Any]) -> bool:
    """Ob ein fester Preis oder eine Entität eingetragen ist."""
    art = options.get(CONF_ART, FEST)
    return bool(options.get(CONF_FEST if art == FEST else CONF_ENTITAET))


def endpreis(options: Mapping[str, Any], preis: float) -> float:
    """Zum Marktpreis kommen Zuschlag und Steuer; ein Endpreis enthält beide schon."""
    if options.get(CONF_LIEFERT, MARKTPREIS) == ENDPREIS:
        return preis
    zuschlag, steuer = options.get(CONF_ZUSCHLAG) or 0, options.get(CONF_STEUER) or 0
    return (preis + zuschlag) * (1 + steuer / 100)


def lesen(hass: HomeAssistant, options: Mapping[str, Any], jetzt: datetime) -> Preise | None:
    """Der Strompreis des Hauses; `None`, solange keiner eingetragen ist."""
    if not eingetragen(options):
        return None
    if options.get(CONF_ART, FEST) == FEST:
        return Preise(True, float(options[CONF_FEST]), [])
    zustand = hass.states.get(options[CONF_ENTITAET])
    if zustand is None:
        return Preise(False, None, [])
    einheit = zustand.attributes.get("unit_of_measurement")
    if (faktor := stromtarif.faktor(einheit, hass.config.currency)) is None:
        return Preise(False, None, [])
    marktpreise = stromtarif.stundenmittel(
        stromtarif.eintraege_lesen(tagespreise(hass, options[CONF_ENTITAET]), faktor)
    )
    stunden = [stromtarif.Stunde(s.beginn, endpreis(options, s.preis)) for s in marktpreise]
    laufend = (s.preis for s in stunden if s.beginn <= jetzt < s.beginn + stromtarif.STUNDE)
    if (preis := next(laufend, None)) is None and (
        zahl := stromtarif.preis_lesen(zustand.state, faktor)
    ) is not None:
        preis = endpreis(options, zahl)
    return Preise(False, preis, stunden)
