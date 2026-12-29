"""Werte aus der Menüansicht in Home Assistant aufnehmen oder herausnehmen.

Aufnehmen schaltet die Entität der Adresse ein, Herausnehmen schaltet sie ab (`disabled_by` USER); gelöscht
wird nichts. Jede aufgenommene Kennung steht in der Optionsliste `aufgenommen` der Anlage: Die Erkennung legt
für sie einen Deskriptor an, auch ohne gewählte Ebene. Angewendet wird gesammelt am Ende einer Sitzung.
"""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from . import sparbestand
from .const import CONF_AUFGENOMMEN, POLL_NORMAL
from .erkennungsstand import laufzeitdaten
from .speicher import UNLESBAR, ablegen

AN = "an"
AUS = "aus"
OHNE = "ohne"
# In der Liste, die Entität entsteht erst mit der nächsten Erkennung.
WARTET = "wartet"
# So viele Kennungen fasst die Liste je Anlage.
LISTE_MAX = 500
# Ändert sich nur die Liste, lädt nicht der Optionswächter, sondern `anwenden` bei Bedarf.
NUR_LISTE = frozenset({CONF_AUFGENOMMEN})
_LOGGER = logging.getLogger(__name__)


def liste(entry: ConfigEntry | None, host: str) -> list[str]:
    """Die aufgenommenen Kennungen einer Anlage."""
    je_anlage = ((entry.options or {}) if entry is not None else {}).get(host)
    roh = je_anlage.get(CONF_AUFGENOMMEN) if isinstance(je_anlage, dict) else None
    return [str(k) for k in roh][:LISTE_MAX] if isinstance(roh, list) else []


def behalten(alt: Mapping[str, Any], neu: dict[str, Any]) -> None:
    """Die Liste beim Speichern der übrigen Optionen einer Anlage stehen lassen."""
    if CONF_AUFGENOMMEN in alt:
        neu[CONF_AUFGENOMMEN] = [str(k) for k in alt[CONF_AUFGENOMMEN]][:LISTE_MAX]


def _eintraege(hass: HomeAssistant, entry_id: str) -> dict[str, list[er.RegistryEntry]]:
    """Die Entitäten des Eintrags je Kennung; eine Adresse kann mehrere Plattformen tragen."""
    je_kennung: dict[str, list[er.RegistryEntry]] = {}
    for eintrag in er.async_entries_for_config_entry(er.async_get(hass), entry_id):
        je_kennung.setdefault(eintrag.unique_id, []).append(eintrag)
    return je_kennung


def _host(entry: ConfigEntry, client: Any) -> str | None:
    koordinatoren = (laufzeitdaten(entry) or {}).get("coordinators") or {}
    return next((h for h, k in koordinatoren.items() if k.client is client), None)


def kosten(client: Any, oid: str) -> float:
    """Zusätzliche Anfragen je Durchlauf, wenn eine Entität die Adresse liest; schon gelesen kostet nichts."""
    if oid in client.abrufplan:
        return 0.0
    beschreibung = next((d for d in client.devices if d.get("oid") == oid), None)
    klasse = client._klasse_im_profil(beschreibung, client.profil) if beschreibung else POLL_NORMAL
    return round(1 / client._takte().get(klasse, 1), 3)


class Lage:
    """Der Zustand der Entitäten eines Geräts für die Ansicht, einmal je Antwort aus dem Register gelesen."""

    def __init__(self, hass: HomeAssistant, entry_id: str, client: Any) -> None:
        self.client = client
        self._eintraege = _eintraege(hass, entry_id)
        entry = hass.config_entries.async_get_entry(entry_id)
        host = _host(entry, client) if entry is not None else None
        self._liste = set(liste(entry, host)) if host is not None else set()

    def zustand(self, oid: str) -> str:
        """`an`, wenn eine Entität der Adresse läuft; `aus`, wenn alle ruhen; sonst `wartet` oder `ohne`."""
        kennung = self.client._kennung(oid)
        if treffer := self._eintraege.get(kennung):
            return AN if any(e.disabled_by is None for e in treffer) else AUS
        return WARTET if kennung in self._liste else OHNE

    def entitaeten(self, oid: str) -> list[str]:
        """Die Entitäten der Adresse, auch abgeschaltete."""
        return [e.entity_id for e in self._eintraege.get(self.client._kennung(oid), ())]

    def angabe(self, oid: str, vorgemerkt: bool | None) -> dict[str, Any]:
        """Zustand, Vormerkung und Kosten eines Werts für die Ansicht."""
        zustand = self.zustand(oid)
        return {
            "zustand": zustand,
            "vorgemerkt": vorgemerkt,
            "kosten": None if zustand in (AN, WARTET) else kosten(self.client, oid),
        }


@callback
def anwenden(
    hass: HomeAssistant, entry_id: str, client: Any, vormerkungen: dict[str, bool]
) -> None:
    """Die vorgemerkten Tipps übernehmen: ein- oder abschalten, Kennungen in die Liste oder heraus.

    Ein Einschalten lädt Home Assistant nach 30 s neu; bleibt es aus, lädt eine neue Kennung den Eintrag.
    """
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or not vormerkungen:
        return
    host = _host(entry, client)
    registry = er.async_get(hass)
    eintraege = _eintraege(hass, entry_id)
    koordinatoren = (laufzeitdaten(entry) or {}).get("coordinators") or {}
    im_sparbestand = sparbestand.kennungen_aus(hass, entry, koordinatoren)
    bisher = liste(entry, host) if host is not None else []
    neu: list[str] = []
    # Ohne Entität herausgenommen: Die Kennung verlässt die Liste, sonst entstünde sie doch.
    weg: set[str] = set()
    eingeschaltet = False
    for oid, an in vormerkungen.items():
        kennung = client._kennung(oid)
        for eintrag in eintraege.get(kennung, []):
            if an:
                eingeschaltet |= _einschalten(registry, eintrag, kennung in im_sparbestand)
            elif eintrag.disabled_by is None:
                registry.async_update_entity(
                    eintrag.entity_id, disabled_by=er.RegistryEntryDisabler.USER
                )
        if an and kennung not in bisher and kennung not in neu:
            neu.append(kennung)
        elif not an and kennung not in eintraege:
            weg.add(kennung)
    if host is not None and (neu or weg.intersection(bisher)):
        _liste_setzen(hass, entry, host, [k for k in bisher if k not in weg] + neu)
        if weg:
            # Eine laufende Erkennung legt die herausgenommene Kennung nicht mehr an.
            client.aufgenommen = frozenset(client.aufgenommen) - weg
        if neu and not eingeschaltet and any(k not in eintraege for k in neu):
            hass.config_entries.async_schedule_reload(entry_id)


def _einschalten(registry: er.EntityRegistry, eintrag: er.RegistryEntry, gespart: bool) -> bool:
    """Eine Entität einschalten; was der Sparbestand abwählt, behält das Merkmal des Nutzers."""
    if gespart or sparbestand.vom_sparbestand(eintrag):
        sparbestand.vom_nutzer_eingeschaltet(registry, eintrag)
    if eintrag.disabled_by is None:
        return False
    registry.async_update_entity(eintrag.entity_id, disabled_by=None)
    return True


async def nachlegen(client: Any, store: Any, cache_key: str, mem_cache: dict) -> bool:
    """Aufgenommenes ohne Entität gezielt anlegen und den Erkennungsstand mitschreiben.

    Am Touch kostet eine volle Erkennung jedes Menü; hier fragt jede Adresse einzeln.
    False heißt: Nur die volle Erkennung findet die Funktion einer Adresse.
    """
    if not client.aufgenommene_fehlen():
        return True
    try:
        alle = await client.aufgenommene_nachlegen()
    except Exception as fehler:
        _LOGGER.debug("Aufgenommene Werte nicht angelegt: %s", fehler)
        return True
    data = client.export_discovery()
    mem_cache[cache_key] = data
    try:
        gespeichert = await store.async_load()
    except UNLESBAR as fehler:
        _LOGGER.warning("Erkennungsstand nicht ergänzt, Datei nicht lesbar: %s", fehler)
        return alle
    if isinstance(gespeichert, dict):
        await ablegen(store, {**gespeichert, "data": data})
    return alle


def _liste_setzen(hass: HomeAssistant, entry: ConfigEntry, host: str, kennungen: list[str]) -> None:
    optionen = dict(entry.options or {})
    optionen[host] = {**(optionen.get(host) or {}), CONF_AUFGENOMMEN: kennungen[:LISTE_MAX]}
    _LOGGER.debug("%s: %d Werte aufgenommen", host, len(kennungen))
    hass.config_entries.async_update_entry(entry, options=optionen)
