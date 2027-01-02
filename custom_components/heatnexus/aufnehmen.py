"""Werte aus der Menüansicht oder den Einstellungen in Home Assistant aufnehmen oder herausnehmen.

Aufnehmen schaltet die Entität der Adresse ein, Herausnehmen schaltet sie ab (`disabled_by` USER); gelöscht
wird nichts. Jede aufgenommene Kennung steht in der Optionsliste `aufgenommen` der Anlage: Die Erkennung legt
für sie einen Deskriptor an, auch ohne gewählte Ebene. Angewendet wird gesammelt: am Ende einer Sitzung der
Menüansicht oder beim Speichern der Einstellungen.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from . import sparbestand
from .const import CONF_AUFGENOMMEN, DOMAIN, POLL_NORMAL
from .erkennungsstand import laufzeitdaten
from .speicher import UNLESBAR, ablegen

AN = "an"
AUS = "aus"
OHNE = "ohne"
# In der Liste, die Entität entsteht erst mit der nächsten Erkennung.
WARTET = "wartet"
# Wann der Eintrag nach dem Anwenden neu lädt: gleich durch HeatNexus oder 30 s später durch Home Assistant.
GLEICH = "gleich"
SPAETER = "spaeter"
# So viele einzelne Werte lassen sich je Anlage auswählen.
LISTE_MAX = 500
# Abgewähltes bleibt in der Liste, solange seine Entität besteht; es zählt nicht zur Auswahl.
SPEICHER_MAX = 4 * LISTE_MAX
# Ändert sich nur die Liste, lädt nicht der Optionswächter, sondern `anwenden` bei Bedarf.
NUR_LISTE = frozenset({CONF_AUFGENOMMEN})
_LOGGER = logging.getLogger(__name__)


def liste(entry: ConfigEntry | None, host: str) -> list[str]:
    """Die aufgenommenen Kennungen einer Anlage."""
    je_anlage = ((entry.options or {}) if entry is not None else {}).get(host)
    roh = je_anlage.get(CONF_AUFGENOMMEN) if isinstance(je_anlage, dict) else None
    return [str(k) for k in roh][:SPEICHER_MAX] if isinstance(roh, list) else []


def behalten(alt: Mapping[str, Any], neu: dict[str, Any]) -> None:
    """Die Liste beim Speichern der übrigen Optionen einer Anlage stehen lassen."""
    if CONF_AUFGENOMMEN in alt:
        neu[CONF_AUFGENOMMEN] = [str(k) for k in alt[CONF_AUFGENOMMEN]][:SPEICHER_MAX]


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
        self.eintraege = _eintraege(hass, entry_id)
        entry = hass.config_entries.async_get_entry(entry_id)
        host = _host(entry, client) if entry is not None else None
        self._liste = dict.fromkeys(liste(entry, host) if host is not None else ())

    def zustand(self, oid: str) -> str:
        """`an`, wenn eine Entität der Adresse läuft; `aus`, wenn alle ruhen; sonst `wartet` oder `ohne`."""
        kennung = self.client._kennung(oid)
        if treffer := self.eintraege.get(kennung):
            return AN if any(e.disabled_by is None for e in treffer) else AUS
        return WARTET if kennung in self._liste else OHNE

    def von_hand_aus(self, oid: str) -> bool:
        """Ob der Nutzer den Wert abgeschaltet hat; ein größerer Umfang schaltet ihn dann nicht ein."""
        von = {e.disabled_by for e in self.eintraege.get(self.client._kennung(oid), ())}
        return None not in von and er.RegistryEntryDisabler.USER in von

    def neuladen(self, wahl: Mapping[str, bool]) -> str | None:
        """`SPAETER`, wenn die Wahl eine Entität einschaltet, `GLEICH`, wenn nur Entitäten fehlen, sonst None."""
        an = [self.eintraege.get(self.client._kennung(oid)) for oid, ja in wahl.items() if ja]
        if any(e.disabled_by is not None for eintraege in an for e in eintraege or ()):
            return SPAETER
        return GLEICH if None in an else None

    def gemerkt(self, oid: str) -> bool:
        """Ob die Kennung der Adresse in der Liste steht, gleich wie ihre Entität steht."""
        return self.client._kennung(oid) in self._liste

    def liste_danach(self, wahl: Mapping[str, bool]) -> list[str]:
        """Die Liste nach dieser Wahl je Adresse; Herausgenommenes bleibt darin, solange seine Entität besteht."""
        danach = dict(self._liste)
        for oid, an in wahl.items():
            kennung = self.client._kennung(oid)
            if an:
                danach[kennung] = None
            elif kennung not in self.eintraege:
                danach.pop(kennung, None)
        return list(danach)

    def ausgewaehlt(self, kennungen: Iterable[str], wahl: Mapping[str, bool]) -> int:
        """Wie viele der Kennungen nach dieser Wahl an sind; eine noch ohne Entität zählt mit."""
        gewaehlt = {self.client._kennung(oid): an for oid, an in wahl.items()}
        return sum(gewaehlt.get(k, not self._ruht(k)) for k in kennungen)

    def _ruht(self, kennung: str) -> bool:
        eintraege = self.eintraege.get(kennung)
        return bool(eintraege) and all(e.disabled_by is not None for e in eintraege)

    def entitaeten(self, oid: str) -> list[str]:
        """Die Entitäten der Adresse, auch abgeschaltete."""
        return [e.entity_id for e in self.eintraege.get(self.client._kennung(oid), ())]

    def angabe(self, oid: str, vorgemerkt: bool | None) -> dict[str, Any]:
        """Zustand, Vormerkung und Kosten eines Werts für die Ansicht."""
        zustand = self.zustand(oid)
        return {
            "zustand": zustand,
            "vorgemerkt": vorgemerkt,
            "kosten": None if zustand in (AN, WARTET) else kosten(self.client, oid),
        }


def neuladen_zusammen(je_steuerung: Iterable[str | None]) -> str | None:
    """Ein Neuladen für alle Steuerungen eines Eintrags; das spätere von Home Assistant deckt das sofortige mit ab."""
    wann = set(je_steuerung)
    return next((w for w in (SPAETER, GLEICH) if w in wann), None)


@callback
def anwenden(
    hass: HomeAssistant,
    entry_id: str,
    client: Any,
    wahl: Mapping[str, bool],
    laedt_neu: bool = False,
) -> str | None:
    """Die Wahl je Adresse übernehmen: ein- oder abschalten, Kennungen in die Liste oder heraus.

    Zurück kommt der Zeitpunkt aus `Lage.neuladen`; bei `GLEICH` lädt der Aufrufer den Eintrag neu.
    Mit `laedt_neu` lädt das Speichern selbst; eingeschaltet wird erst danach, sonst bräche das Einlesen ab.
    """
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or not wahl:
        return None
    host = _host(entry, client)
    registry = er.async_get(hass)
    lage = Lage(hass, entry_id, client)
    eintraege, danach, neuladen = lage.eintraege, lage.liste_danach(wahl), lage.neuladen(wahl)
    an = {client._kennung(oid) for oid, gewaehlt in wahl.items() if gewaehlt}
    aus = {client._kennung(oid) for oid in wahl} - an
    for eintrag in (e for kennung in aus for e in eintraege.get(kennung, ())):
        if eintrag.disabled_by is None:
            registry.async_update_entity(
                eintrag.entity_id, disabled_by=er.RegistryEntryDisabler.USER
            )
    if weg := aus - eintraege.keys():
        # Eine laufende Erkennung legt die herausgenommene Kennung nicht mehr an.
        client.aufgenommen = frozenset(client.aufgenommen) - weg
    if host is not None and danach != liste(entry, host):
        _liste_setzen(hass, entry, host, danach)
    offen = hass.data.setdefault(DOMAIN, {}).setdefault("_gewaehlt", {})
    vorgemerkt = an if laedt_neu else an - eintraege.keys()
    offen[entry_id] = (offen.get(entry_id, set()) - aus) | vorgemerkt
    vorhanden = [e for kennung in an for e in eintraege.get(kennung, ())]
    if laedt_neu:
        for eintrag in vorhanden:
            if eintrag.disabled_by is er.RegistryEntryDisabler.USER:
                # Übersteht einen Neustart von Home Assistant und löst selbst kein Neuladen aus.
                registry.async_update_entity(
                    eintrag.entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
                )
        return None
    koordinatoren = (laufzeitdaten(entry) or {}).get("coordinators") or {}
    im_sparbestand = sparbestand.kennungen_aus(hass, entry, koordinatoren)
    for eintrag in vorhanden:
        _einschalten(registry, eintrag, eintrag.unique_id in im_sparbestand)
    return neuladen if host is not None else None


def gewaehlte_einschalten(
    hass: HomeAssistant, entry: ConfigEntry, verwaiste_ids: set[str], im_sparbestand: set[str]
) -> int:
    """Nach dem Laden einschalten, was der Nutzer zuletzt gewählt hat; zurück kommt die Zahl der eingeschalteten.

    Ein neu entstandener Eintrag kann abgeschaltet sein: So stand er vor dem Löschen, oder der Sparbestand wählt ihn ab.
    """
    offen: set[str] = hass.data.get(DOMAIN, {}).get("_gewaehlt", {}).get(entry.entry_id, set())
    registry = er.async_get(hass)
    treffer = [
        e
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.unique_id in offen and e.entity_id not in verwaiste_ids
    ]
    # Was noch keinen Eintrag hat, bleibt für den nächsten Abgleich vorgemerkt.
    offen -= {e.unique_id for e in treffer}
    return sum(_einschalten(registry, e, e.unique_id in im_sparbestand) for e in treffer)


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
    optionen[host] = {**(optionen.get(host) or {}), CONF_AUFGENOMMEN: kennungen[:SPEICHER_MAX]}
    _LOGGER.debug("%s: %d Werte aufgenommen", host, len(kennungen))
    hass.config_entries.async_update_entry(entry, options=optionen)
