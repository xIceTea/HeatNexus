"""Energy Pilot in Home Assistant: Merker im Speicher, Ablauf im Hintergrund, Zurückstellen bei Start und Stopp."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .energy_pilot_lauf import AKTIVIEREN, Abbruch, Umstellung, adresse
from .erkennungsstand import laufzeitdaten, systems

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
_DATEN = "energy_pilot"
_STOPP = "energy_pilot_stopp"
# Die Einrichtung merkt hier vor, wo der Energy Pilot nach dem Laden einzuschalten ist.
EINSCHALTEN = "_energy_pilot_einschalten"
# Beim Entladen und beim HA-Stopp so lange versuchen; der Merker hält den Rest bis zum Start.
STOPP_FRIST_S = 20.0


class SpeicherMerker:
    """Merker im Speicher von Home Assistant, je Eintrag und Anlage."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, host: str) -> None:
        self._ablage: Store[dict[str, Any]] = Store(
            hass, STORE_VERSION, f"{DOMAIN}.energy_pilot_{entry.entry_id}_{host}"
        )

    async def setzen(self, praefix: str) -> None:
        await self._ablage.async_save({"praefix": praefix})

    async def loeschen(self) -> None:
        await self._ablage.async_remove()

    async def lesen(self) -> str | None:
        daten = await self._ablage.async_load()
        praefix = (daten or {}).get("praefix") if isinstance(daten, dict) else None
        return str(praefix) if praefix else None


@dataclass
class Steuerung:
    """Ablauf einer Anlage und die Aufgabe, die ihn gerade ausführt."""

    umstellung: Umstellung
    coordinator: Any
    aufgabe: asyncio.Task | None = None
    praefix: str | None = None


def steuerung(entry: ConfigEntry | None, host: str) -> Steuerung | None:
    """Der Ablauf einer Anlage, solange der Eintrag geladen ist."""
    daten = laufzeitdaten(entry) if entry is not None else None
    return ((daten or {}).get(_DATEN) or {}).get(host)


def einschalten_vormerken(hass: HomeAssistant, kennung: str, je_anlage: dict[str, str]) -> None:
    """Aus der Einrichtung: nach dem Laden des Eintrags `60/5` = 1, je Anlage mit Funktionspräfix."""
    if je_anlage:
        hass.data.setdefault(DOMAIN, {}).setdefault(EINSCHALTEN, {})[kennung] = dict(je_anlage)


async def eintrag_starten(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Je Anlage den Ablauf anlegen; ein stehender Merker stellt `50/59` sofort zurück."""
    daten = laufzeitdaten(entry)
    if not daten:
        return
    je_anlage: dict[str, Steuerung] = daten.setdefault(_DATEN, {})
    for host, coordinator in (daten.get("coordinators") or {}).items():
        if host in je_anlage:
            continue
        merker = SpeicherMerker(hass, entry, host)
        je_anlage[host] = Steuerung(
            Umstellung(coordinator.client, merker, coordinator.async_update_listeners),
            coordinator,
        )
        if praefix := await merker.lesen():
            _LOGGER.info(
                "Grundzustand an %s wird nach einer offenen Umstellung zurückgestellt", host
            )
            _aufgabe(hass, entry, host, praefix, None)
    vorgemerkt = (hass.data.get(DOMAIN) or {}).get(EINSCHALTEN) or {}
    for host, praefix in (vorgemerkt.pop(entry.unique_id or "", None) or {}).items():
        if host in je_anlage:
            anstossen(hass, entry, host, praefix, 1)
    if je_anlage and _STOPP not in daten:

        async def beim_stopp(_event: Event) -> None:
            daten.pop(_STOPP, None)
            await eintrag_stoppen(hass, entry)

        daten[_STOPP] = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, beim_stopp)


def anstossen(hass: HomeAssistant, entry: ConfigEntry, host: str, praefix: str, ziel: int) -> None:
    """Den Ablauf im Hintergrund starten; läuft schon einer, `Abbruch("laeuft")`."""
    st = steuerung(entry, host)
    if st is None:
        return
    if st.umstellung.laeuft or (st.aufgabe is not None and not st.aufgabe.done()):
        raise Abbruch("laeuft")
    _aufgabe(hass, entry, host, praefix, ziel)


def _aufgabe(
    hass: HomeAssistant, entry: ConfigEntry, host: str, praefix: str, ziel: int | None
) -> None:
    st = steuerung(entry, host)
    if st is None:
        return
    st.praefix = praefix

    async def lauf() -> None:
        try:
            if ziel is None:
                await st.umstellung.zurueckstellen(praefix)
            else:
                await st.umstellung.ausfuehren(praefix, ziel)
        except Abbruch as abbruch:
            _LOGGER.warning("Energy Pilot an %s nicht umgestellt: %s", host, abbruch)
        finally:
            # Den neuen Wert sofort lesen; der Takt käme sonst erst später.
            with contextlib.suppress(Exception):
                st.coordinator.nachfassen([adresse(praefix, AKTIVIEREN)], anzahl=1, abstand=0)

    st.aufgabe = entry.async_create_background_task(hass, lauf(), f"{DOMAIN} Energy Pilot {host}")


async def eintrag_stoppen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Laufende Abläufe beenden und `50/59` zurückstellen, solange die Verbindung noch offen ist."""
    daten = laufzeitdaten(entry) or {}
    if abmelden := daten.pop(_STOPP, None):
        abmelden()
    je_anlage: dict[str, Steuerung] = daten.get(_DATEN) or {}
    await asyncio.gather(*(_anhalten(st) for st in je_anlage.values()))


async def _anhalten(st: Steuerung) -> None:
    if st.aufgabe is not None and not st.aufgabe.done():
        st.aufgabe.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await st.aufgabe
    gemerkt = await st.umstellung.merker.lesen()
    if (praefix := gemerkt or st.praefix) and (gemerkt or st.umstellung.laeuft):
        await st.umstellung.zurueckstellen(praefix, STOPP_FRIST_S)


async def entfernen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Die Merker eines gelöschten Eintrags; ohne Eintrag stellt niemand mehr zurück."""
    for system in systems(entry):
        await SpeicherMerker(hass, entry, system[CONF_HOST]).loeschen()
