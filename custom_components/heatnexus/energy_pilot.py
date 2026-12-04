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
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from . import texte
from .client.transport import schreibherkunft
from .const import CONF_LABEL, DOMAIN
from .energy_pilot_lauf import AKTIVIEREN, Abbruch, Umstellung, adresse
from .erkennungsstand import laufzeitdaten, systems

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
_DATEN = "energy_pilot"
_STOPP = "energy_pilot_stopp"
HINWEIS = "energy_pilot_gescheitert"
# Herkunft der Schreibvorgänge im Befund; sie zählen dort nicht als Umstellung.
HERKUNFT = "energy_pilot"
# Die Einrichtung merkt hier vor, wo der Energy Pilot nach dem Laden einzuschalten ist.
EINSCHALTEN = "_energy_pilot_einschalten"
# Beim Entladen und beim HA-Stopp so lange versuchen; der Merker hält den Rest bis zum Start.
STOPP_FRIST_S = 20.0
# Text der Reparaturmeldung je Grund eines Abbruchs.
GRUENDE = {
    "grundzustand": "Die Wärmepumpe stand nicht im Grundzustand.",
    "nicht_erreichbar": "Die Wärmepumpe hat nicht geantwortet.",
    "zeitueberschreitung": (
        "Die Wärmepumpe hat den Einstellmodus nicht innerhalb von 25 Minuten erreicht."
    ),
    "nicht_uebernommen": "Die Wärmepumpe hat den neuen Wert nicht übernommen.",
    "fehler": "Die Wärmepumpe hat einen Schreibvorgang abgelehnt.",
}


class EintragsMerker:
    """Alle Merker eines Eintrags in einer Ablage: Kennung der Funktion → Funktionspräfix."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._ablage: Store[dict[str, Any]] = Store(
            hass, STORE_VERSION, f"{DOMAIN}.energy_pilot_{entry.entry_id}"
        )
        self._sperre = asyncio.Lock()

    async def alle(self) -> dict[str, str]:
        daten = await self._ablage.async_load()
        merker = (daten or {}).get("merker") if isinstance(daten, dict) else None
        return {str(k): str(v) for k, v in (merker or {}).items() if v}

    async def aendern(self, kennung: str, praefix: str | None) -> None:
        async with self._sperre:
            merker = await self.alle()
            if praefix:
                merker[kennung] = praefix
            else:
                merker.pop(kennung, None)
            if merker:
                await self._ablage.async_save({"merker": merker})
            else:
                await self._ablage.async_remove()

    async def entfernen(self) -> None:
        await self._ablage.async_remove()


class SpeicherMerker:
    """Merker einer Anlage; die Kennung hängt an der Seriennummer, nicht an der Adresse."""

    def __init__(self, ablage: EintragsMerker, client: Any) -> None:
        self._ablage = ablage
        self._client = client

    def kennung(self, praefix: str) -> str:
        """`<neuronId>-<fctId>` der Funktion, wie in den Kennungen der Entitäten."""
        return self._client._geraetekennung(praefix)

    async def _eigene(self) -> dict[str, str]:
        return {k: p for k, p in (await self._ablage.alle()).items() if self.kennung(p) == k}

    async def setzen(self, praefix: str) -> None:
        await self._ablage.aendern(self.kennung(praefix), praefix)

    async def loeschen(self) -> None:
        for kennung in await self._eigene():
            await self._ablage.aendern(kennung, None)

    async def lesen(self) -> str | None:
        return next(iter((await self._eigene()).values()), None)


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


def hinweis_kennung(entry: ConfigEntry, host: str) -> str:
    """Kennung der Reparaturmeldung einer Anlage."""
    return f"{HINWEIS}_{entry.entry_id}_{host}"


def einschalten_vormerken(hass: HomeAssistant, kennung: str, je_anlage: dict[str, str]) -> None:
    """Aus der Einrichtung: nach dem Laden des Eintrags `60/5` = 1, je Anlage mit Funktionspräfix."""
    if je_anlage:
        hass.data.setdefault(DOMAIN, {}).setdefault(EINSCHALTEN, {})[kennung] = dict(je_anlage)


async def eintrag_starten(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Je Anlage den Ablauf anlegen; jeder Merker des Eintrags stellt `50/59` sofort zurück."""
    daten = laufzeitdaten(entry)
    if not daten:
        return
    ablage = EintragsMerker(hass, entry)
    je_anlage: dict[str, Steuerung] = daten.setdefault(_DATEN, {})
    for host, coordinator in (daten.get("coordinators") or {}).items():
        if host not in je_anlage:
            merker = SpeicherMerker(ablage, coordinator.client)
            umstellung = Umstellung(coordinator.client, merker, coordinator.async_update_listeners)
            je_anlage[host] = Steuerung(umstellung, coordinator)
    await _merker_auswerten(hass, entry, ablage, je_anlage)
    _vormerkung_einloesen(hass, entry, je_anlage)
    if je_anlage and _STOPP not in daten:

        async def beim_stopp(_event: Event) -> None:
            daten.pop(_STOPP, None)
            await eintrag_stoppen(hass, entry)

        daten[_STOPP] = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, beim_stopp)


async def _merker_auswerten(
    hass: HomeAssistant, entry: ConfigEntry, ablage: EintragsMerker, je_anlage: dict
) -> None:
    """Jeder Merker gehört zu genau einer Anlage; deren Ablauf stellt `50/59` zurück."""
    for kennung, praefix in (await ablage.alle()).items():
        host = next(
            (h for h, st in je_anlage.items() if st.umstellung.merker.kennung(praefix) == kennung),
            None,
        )
        if host is None:
            _LOGGER.warning("Offene Umstellung des Energy Pilot ohne geladene Anlage: %s", kennung)
            continue
        st = je_anlage[host]
        if st.aufgabe is not None and not st.aufgabe.done():
            continue
        _LOGGER.info("Grundzustand an %s wird nach einer offenen Umstellung zurückgestellt", host)
        _aufgabe(hass, entry, host, praefix, None)


def _vormerkung_einloesen(hass: HomeAssistant, entry: ConfigEntry, je_anlage: dict) -> None:
    """Ein „Ja“ aus der Einrichtung; die Vormerkung fällt erst nach dem Anstoß."""
    vorgemerkt = (hass.data.get(DOMAIN) or {}).get(EINSCHALTEN) or {}
    offen = vorgemerkt.get(entry.unique_id or "") or {}
    for host, praefix in list(offen.items()):
        if host not in je_anlage:
            continue
        try:
            anstossen(hass, entry, host, praefix, 1)
        except Abbruch as abbruch:
            _LOGGER.warning("Energy Pilot an %s nicht eingeschaltet: %s", host, abbruch)
            continue
        offen.pop(host)
    if not offen:
        vorgemerkt.pop(entry.unique_id or "", None)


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
            with schreibherkunft(HERKUNFT):
                if ziel is None:
                    await st.umstellung.zurueckstellen(praefix)
                else:
                    await st.umstellung.ausfuehren(praefix, ziel)
                    ir.async_delete_issue(hass, DOMAIN, hinweis_kennung(entry, host))
        except Abbruch as abbruch:
            _LOGGER.warning("Energy Pilot an %s nicht umgestellt: %s", host, abbruch)
            _hinweis_setzen(hass, entry, host, abbruch)
        finally:
            # Den neuen Wert sofort lesen; der Takt käme sonst erst später.
            with contextlib.suppress(Exception):
                st.coordinator.nachfassen([adresse(praefix, AKTIVIEREN)], anzahl=1, abstand=0)

    st.aufgabe = entry.async_create_background_task(hass, lauf(), f"{DOMAIN} Energy Pilot {host}")


def _hinweis_setzen(hass: HomeAssistant, entry: ConfigEntry, host: str, abbruch: Abbruch) -> None:
    system = next((s for s in systems(entry) if s.get(CONF_HOST) == host), {})
    woerterbuch = texte.woerterbuch_des_eintrags(hass, entry)
    ir.async_create_issue(
        hass,
        DOMAIN,
        hinweis_kennung(entry, host),
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=HINWEIS,
        translation_placeholders={
            "anlage": str(system.get(CONF_LABEL) or host),
            "grund": woerterbuch(GRUENDE.get(abbruch.grund, GRUENDE["fehler"])),
        },
    )


async def eintrag_stoppen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Laufende Abläufe beenden und `50/59` zurückstellen, solange die Verbindung noch offen ist.

    Danach gibt es keinen Ablauf mehr; ein neuer Start legt ihn an und wertet die Merker neu aus.
    """
    daten = laufzeitdaten(entry) or {}
    if abmelden := daten.pop(_STOPP, None):
        abmelden()
    je_anlage: dict[str, Steuerung] = daten.pop(_DATEN, None) or {}
    await asyncio.gather(*(_anhalten(st) for st in je_anlage.values()))


async def _anhalten(st: Steuerung) -> None:
    if st.aufgabe is not None and not st.aufgabe.done():
        st.aufgabe.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await st.aufgabe
    gemerkt = await st.umstellung.merker.lesen()
    if (praefix := gemerkt or st.praefix) and (gemerkt or st.umstellung.laeuft):
        with schreibherkunft(HERKUNFT):
            await st.umstellung.zurueckstellen(praefix, STOPP_FRIST_S)


async def entfernen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Die Merker und Meldungen eines gelöschten Eintrags; ohne Eintrag stellt niemand mehr zurück."""
    await EintragsMerker(hass, entry).entfernen()
    for system in systems(entry):
        ir.async_delete_issue(hass, DOMAIN, hinweis_kennung(entry, system[CONF_HOST]))
