"""Wer Einträge der Meldungsliste löschen darf: ohne Auswahl jeder, Administratoren immer."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from .const import CONF_LOESCHEN_NUTZER, DOMAIN
from .exceptions import WindhagerValueError, mit_text


async def waehlbare_nutzer(hass: HomeAssistant) -> dict[str, str]:
    """Die Benutzer ohne Administratorrechte, nach ID; interne und abgeschaltete fehlen."""
    return {
        nutzer.id: nutzer.name or nutzer.id
        for nutzer in await hass.auth.async_get_users()
        if nutzer.is_active and not nutzer.system_generated and not nutzer.is_admin
    }


def _angehakt(options: Mapping[str, Any], nutzer: Mapping[str, str]) -> list[str]:
    """Die wählbaren Benutzer, die zurzeit löschen dürfen."""
    return [n for n in options.get(CONF_LOESCHEN_NUTZER, nutzer) if n in nutzer]


def felder(options: Mapping[str, Any], nutzer: Mapping[str, str]) -> dict:
    """Die Auswahl der Benutzer; gibt es nur Administratoren, entfällt sie."""
    if not nutzer:
        return {}
    return {
        vol.Optional(CONF_LOESCHEN_NUTZER, default=_angehakt(options, nutzer)): SelectSelector(
            SelectSelectorConfig(
                options=[SelectOptionDict(value=n, label=name) for n, name in nutzer.items()],
                multiple=True,
                mode=SelectSelectorMode.LIST,
            )
        )
    }


def uebernehmen(
    options: dict[str, Any], user_input: Mapping[str, Any], nutzer: Mapping[str, str]
) -> None:
    """Eine geänderte Auswahl speichern; „alle“ bleibt ungespeichert und gilt so auch für spätere Benutzer.

    Wer gerade abgeschaltet oder Administrator ist, steht nicht zur Wahl und behält sein Recht.
    """
    if not nutzer or CONF_LOESCHEN_NUTZER not in user_input:
        return
    gewaehlt = [n for n in user_input[CONF_LOESCHEN_NUTZER] if n in nutzer]
    if set(gewaehlt) == set(_angehakt(options, nutzer)):
        return
    if set(gewaehlt) == set(nutzer):
        options.pop(CONF_LOESCHEN_NUTZER, None)
    else:
        andere = [n for n in options.get(CONF_LOESCHEN_NUTZER, ()) if n not in nutzer]
        options[CONF_LOESCHEN_NUTZER] = gewaehlt + andere


def darf_loeschen(hass: HomeAssistant, nutzer: Any) -> bool:
    """Ob dieser Benutzer löschen darf; ohne Benutzer ruft eine Automation.

    Die Auswahl gilt für jede Steuerung, auch für eine später hinzugefügte ohne eigenen Eintrag dazu.
    """
    if nutzer is None or nutzer.is_admin:
        return True
    eintraege = [e.options for e in hass.config_entries.async_entries(DOMAIN)]
    auswahl = [o[CONF_LOESCHEN_NUTZER] for o in eintraege if CONF_LOESCHEN_NUTZER in o]
    return all(nutzer.id in gewaehlt for gewaehlt in auswahl)


async def loeschen_verlangen(entitaet: Any) -> None:
    """Den Aufruf abweisen, wenn sein Benutzer nicht löschen darf."""
    kontext = getattr(entitaet, "_context", None)
    if kontext is None or kontext.user_id is None:
        return
    nutzer = await entitaet.hass.auth.async_get_user(kontext.user_id)
    if nutzer is None or not darf_loeschen(entitaet.hass, nutzer):
        raise mit_text(WindhagerValueError, "loeschen_nicht_erlaubt")
