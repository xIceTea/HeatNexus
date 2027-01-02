"""Pelletpreis in Home Assistant: Preis-Entität lesen, einmal am Tag vergleichen, je Kessel einsetzen."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import date
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .. import pelletpreis, stromtarif
from ..const import DOMAIN
from ..pelletpreis_felder import CONF_EINHEIT, CONF_ENTITAET, vorlauf
from . import statistik
from .brennstofflauf import pelletkessel

_LOGGER = logging.getLogger(__name__)
_SCHLUESSEL = f"{DOMAIN}_pelletpreis"


class Preisverlauf:
    """Tagesmittel der Preis-Entitäten; gelesen höchstens einmal am Tag je Entität und Einheit."""

    def __init__(self) -> None:
        self._schloss = asyncio.Lock()
        self._gelesen: dict[tuple[str, str], tuple[date, list[float]]] = {}
        self.gewarnt: date | None = None

    async def tagesmittel(self, hass: HomeAssistant, entity_id: str) -> list[float] | str:
        """Die Tagesmittel in der Einheit der Entität oder der Grund, warum es keine gibt."""
        zustand = hass.states.get(entity_id)
        attribute = zustand.attributes if zustand else {}
        if (
            attribute.get("state_class") != "measurement"
            or "recorder" not in hass.config.components
        ):
            return pelletpreis.OHNE_MITTEL
        einheit = pelletpreis.schreibweise(attribute.get("unit_of_measurement"))
        heute, stelle = dt_util.now().date(), (entity_id, einheit)
        async with self._schloss:
            if (gelesen := self._gelesen.get(stelle)) and gelesen[0] == heute:
                return gelesen[1]
            werte = await _lesen(hass, entity_id, einheit)
            # Ein Grund wird nicht gemerkt; der Nutzer kann ihn jederzeit beheben.
            if not isinstance(werte, str):
                self._gelesen[stelle] = (heute, werte)
        return werte


async def _lesen(hass: HomeAssistant, entity_id: str, einheit: str) -> list[float] | str:
    zeilen = await statistik.lesen(
        hass, {entity_id}, {"mean"}, pelletpreis.VERGLEICH_TAGE, schritt="day"
    )
    werte = [m for z in zeilen.get(entity_id, []) if (m := z.get("mean")) is not None]
    if werte and not pelletpreis.gleiche_einheit(await statistik.einheit(hass, entity_id), einheit):
        return pelletpreis.ANDERE_EINHEIT
    return werte


async def _vergleich(
    hass: HomeAssistant, options: Mapping[str, Any]
) -> tuple[dict[str, float] | None, str | None]:
    """Tief, Mittel und Hoch in der Einheit der Entität; ohne sie der Grund."""
    verlauf: Preisverlauf = hass.data.setdefault(_SCHLUESSEL, Preisverlauf())
    try:
        werte = await verlauf.tagesmittel(hass, options[CONF_ENTITAET])
    except Exception:  # Preis und Bestelltag stehen auch ohne lesbaren Rekorder da
        if verlauf.gewarnt != (heute := dt_util.now().date()):
            verlauf.gewarnt = heute
            _LOGGER.warning("Statistik des Pelletpreises nicht lesbar", exc_info=True)
        return None, None
    if isinstance(werte, str):
        return None, werte
    ergebnis = pelletpreis.vergleich(werte)
    return ergebnis, None if ergebnis else pelletpreis.ZU_KURZ


async def grund_ohne_vergleich(hass: HomeAssistant, options: Mapping[str, Any]) -> str | None:
    """Warum der Vergleich mit den letzten zwölf Monaten fehlt; `None`, wenn er da ist."""
    if hass.states.get(options.get(CONF_ENTITAET) or "") is None:
        return None
    return (await _vergleich(hass, options))[1]


async def _marktpreis(hass: HomeAssistant, options: Mapping[str, Any]) -> dict[str, Any]:
    """Preis je Tonne jetzt und in den letzten zwölf Monaten, soweit die Entität beides hergibt."""
    if (zustand := hass.states.get(options[CONF_ENTITAET])) is None:
        return {}
    faktor = pelletpreis.faktor(
        zustand.attributes.get("unit_of_measurement"),
        hass.config.currency,
        options.get(CONF_EINHEIT),
    )
    if faktor is None:
        return {}
    ergebnis: dict[str, Any] = {}
    jetzt = stromtarif.preis_lesen(zustand.state, faktor)
    if jetzt is not None and jetzt > 0:
        ergebnis["jetzt"] = jetzt
    jahr, _ = await _vergleich(hass, options)
    if jahr:
        ergebnis["jahr"] = {name: wert * faktor for name, wert in jahr.items()}
    return ergebnis


async def einsetzen(hass: HomeAssistant, sammler: Any, stand: dict[str, Any]) -> None:
    """Der Pelletpreis im Befund „Brennstoff“ jedes Pelletkessels; ohne gewählte Entität fehlt er."""
    options = sammler.entry.options or {}
    if not options.get(CONF_ENTITAET):
        return
    if not (kessel := pelletkessel(sammler.coordinator, sammler.archiv)):
        return
    preis = await _marktpreis(hass, options)
    heute = dt_util.now().date()
    for abschnitt in stand["abschnitte"]:
        if abschnitt["art"] != "brennstoff" or abschnitt["kennung"] not in kessel:
            continue
        for befund in abschnitt["befunde"]:
            angaben = befund.get("angaben") or {}
            eigen = dict(preis)
            if "jetzt" in preis:
                eigen |= pelletpreis.lieferungen(angaben.get("lieferungen") or [], preis["jetzt"])
            if bis := pelletpreis.bestellen_bis(angaben, vorlauf(options)):
                eigen |= {"bestellen_bis": bis.isoformat(), "vorbei": bis < heute}
            befund["angaben"] = angaben | {"pelletpreis": eigen}
