"""Select platform for the Windhager integration (Betreiberebene)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
import logging
import time
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from . import energy_pilot, texte
from .automatik.entitaeten import anmelden as automatik_anmelden
from .client.gemeinsam import gnmn_aus_oid
from .const import (
    SIGNAL_BETRIEBSWAHL_GEWAEHLT,
    SIGNAL_BETRIEBSWAHL_UNTERWEGS,
    VORMERK_MAX_ALTER_S,
)
from .energy_pilot_lauf import AKTIVIEREN, Abbruch
from .entity import WindhagerEntity, async_setup_entities
from .exceptions import WindhagerValueError, WindhagerWriteError, mit_text
from .ferienprogramm import BETRIEBSWAHL, URLAUB_BIS, beenden
from .helpers import get_oid_raw, get_oid_value, parse_value

# Der Coordinator holt jeden Wert gebündelt, und die Anfragen an die Anlage
# begrenzt der Client über seine eigene Warteschlange. Eine zweite Bremse in
# Home Assistant würde nur den Abruf verzögern, den es gar nicht gibt.
PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)

# Restdauer einer befristeten Vorgabe am Heizkreis in Minuten.
VORGABE_DAUER = "2/10"

# `9/75` Betriebswahl des Kessels nimmt Befehle an und behält den letzten; was läuft, steht in `2/59`.
BETRIEBSWAHL_KESSEL = "9/75"
BETRIEBSART_KESSEL = "2/59"
# Betriebsart → Betriebswahl. 2 Festbrennstoff-/Pufferbetrieb sagt nicht, ob der Kessel ein ist.
WAHL_JE_BETRIEBSART = {0: 0, 1: 0, 8: 2, 9: 3, 10: 4, 13: 5, 14: 7, 15: 7}
BETRIEBSART_OFFEN = 2
WAHL_EIN = 1

UMSTELLUNG = "Wird umgestellt …"
HINWEIS_ENERGY_PILOT = "Die Wärmepumpe steht dabei bis zu 20 Minuten. Die Änderung wird nach Aus- und Einschalten wirksam."


def heute() -> date:
    """Das heutige Datum in der Zeitzone von Home Assistant."""
    return dt_util.now().date()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    """Set up Windhager selects from a config entry."""
    async_setup_entities(hass, entry, async_add_entities, {"select": _auswahl})
    automatik_anmelden(hass, entry, async_add_entities, "modus")
    automatik_anmelden(hass, entry, async_add_entities, "ausrichtung")


def _auswahl(coordinator, beschreibung: dict) -> WindhagerSelect:
    """Eine Auswahl; mit eigenem Schreibweg die passende Klasse."""
    if beschreibung.get("schreibweg") == "energy_pilot":
        return EnergyPilotSchalter(coordinator, beschreibung)
    if gnmn_aus_oid(beschreibung.get("oid")) == BETRIEBSWAHL_KESSEL:
        return BetriebswahlKessel(coordinator, beschreibung)
    return WindhagerSelect(coordinator, beschreibung)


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
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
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
        if gnmn_aus_oid(self._oid) == BETRIEBSWAHL:
            await self._betriebswahl_schreiben(str(value))
        else:
            await self._async_write(str(value))
        await self._ferienprogramm_beenden()

    async def _betriebswahl_schreiben(self, wert: str) -> None:
        """Eine neue `3/50` Betriebswahl beendet eine laufende Vorgabe, wie am Thermostat."""
        prefix = str(self._oid).rsplit("/", 3)[0]
        kreis = (self.coordinator, prefix)
        # Bis zur Antwort der Anlage hält das Thermostat seinen Rücksprung zurück.
        async_dispatcher_send(self.hass, SIGNAL_BETRIEBSWAHL_UNTERWEGS, *kreis, True)
        try:
            await self._async_write(wert)
            # Erst das Thermostat: Mit Restdauer 0 stellte es sonst die Betriebswahl vor der Vorgabe zurück.
            async_dispatcher_send(self.hass, SIGNAL_BETRIEBSWAHL_GEWAEHLT, *kreis)
        finally:
            async_dispatcher_send(self.hass, SIGNAL_BETRIEBSWAHL_UNTERWEGS, *kreis, False)
        dauer = f"{prefix}/{VORGABE_DAUER}/0"
        if (get_oid_value(self.coordinator, dauer) or 0) > 0:
            await self.coordinator.client.update(dauer, "0")

    async def _ferienprogramm_beenden(self) -> None:
        """Nach der Betriebswahl ein anstehendes Ferienprogramm beenden, wie am Touch."""
        if not (ende := self._descriptor.get("ferien_ende")):
            return
        oid = f"{str(self._oid).rsplit('/', 3)[0]}/{URLAUB_BIS}/0"
        if await beenden(self.coordinator.client, self.coordinator.data, oid, ende, heute()):
            self.coordinator.async_update_listeners()


class BetriebswahlKessel(WindhagerSelect):
    """`9/75` Betriebswahl des Kessels: schreibt dorthin und zeigt, was laut `2/59` Betriebsart läuft."""

    def __init__(self, coordinator, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._betriebsart = f"{str(self._oid).rsplit('/', 3)[0]}/{BETRIEBSART_KESSEL}/0"
        self._angemeldet = False
        self._geschrieben_um: float | None = None

    async def async_added_to_hass(self) -> None:
        """Die Betriebsart mit abrufen, sofern die Anlage sie führt."""
        await super().async_added_to_hass()
        beschreibungen = (self.coordinator.data or {}).get("devices") or []
        if any(b.get("oid") == self._betriebsart for b in beschreibungen):
            self.coordinator.client.register_poll_oid(self._betriebsart)
            self._angemeldet = True

    async def async_will_remove_from_hass(self) -> None:
        if self._angemeldet:
            self.coordinator.client.unregister_poll_oid(self._betriebsart)
        await super().async_will_remove_from_hass()

    @property
    def int_value(self) -> int | None:
        gewaehlt = super().int_value
        geschrieben = self._geschrieben_um
        # Bis die Betriebsart dem Schreiben folgt, gilt der geschriebene Wert.
        if geschrieben is not None and time.monotonic() - geschrieben < VORMERK_MAX_ALTER_S:
            return gewaehlt
        betriebsart = parse_value(get_oid_raw(self.coordinator, self._betriebsart), int)
        if betriebsart in (None, BETRIEBSART_OFFEN):
            return gewaehlt
        return WAHL_JE_BETRIEBSART.get(betriebsart, WAHL_EIN)

    async def _async_write(self, value: str | None, **zuschlag: float) -> None:
        # Eine Ablehnung ändert an der Anlage nichts; die Anzeige folgt dann weiter der Betriebsart.
        vorher, self._geschrieben_um = self._geschrieben_um, time.monotonic()
        try:
            await super()._async_write(value, **zuschlag)
        except WindhagerWriteError:
            self._geschrieben_um = vorher
            raise


class EnergyPilotSchalter(WindhagerSelect):
    """`60/5` Energy Pilot aktivieren: schaltet über den Einstellmodus, nie mit einem einzelnen PUT."""

    @property
    def _umstellung_laeuft(self) -> bool:
        return bool(getattr(self.coordinator.client, "energy_pilot_umstellung", False))

    @property
    def _text_umstellung(self) -> str:
        return texte.Woerterbuch(self._sprache)(UMSTELLUNG)

    @property
    def options(self) -> list[str]:
        if self._umstellung_laeuft:
            return [*self._attr_options, self._text_umstellung]
        return self._attr_options

    @property
    def current_option(self) -> str | None:
        if self._umstellung_laeuft:
            return self._text_umstellung
        return super().current_option

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        hinweis = texte.Woerterbuch(self._sprache)(HINWEIS_ENERGY_PILOT)
        return {**(super().extra_state_attributes or {}), "hinweis": hinweis}

    async def async_select_option(self, option: str) -> None:
        if self._umstellung_laeuft:
            raise mit_text(WindhagerWriteError, "energy_pilot_laeuft")
        value = self._label_to_value.get(option)
        if value is None:
            raise mit_text(
                WindhagerValueError, "einstellung_unbekannt", name=self.name, option=option
            )
        if not self.freigegeben:
            raise mit_text(WindhagerWriteError, "bedienung_gesperrt", oid=self._oid)
        praefix = str(self._oid).removesuffix(f"/{AKTIVIEREN}/0")
        steuerung = energy_pilot.steuerung(self.coordinator.config_entry, self.coordinator.host)
        if steuerung is None:
            raise mit_text(WindhagerWriteError, "bedienung_gesperrt", oid=self._oid)
        try:
            if not await steuerung.umstellung.vorpruefen(praefix, value):
                return
            energy_pilot.anstossen(
                self.hass, self.coordinator.config_entry, self.coordinator.host, praefix, value
            )
        except Abbruch as abbruch:
            if abbruch.grund == "laeuft":
                raise mit_text(WindhagerWriteError, "energy_pilot_laeuft") from abbruch
            if abbruch.grund == "nicht_erreichbar":
                raise mit_text(WindhagerWriteError, "energy_pilot_nicht_erreichbar") from abbruch
            raise mit_text(
                WindhagerWriteError, "energy_pilot_grundzustand", wert=abbruch.wert or "-"
            ) from abbruch
        self.async_write_ha_state()
