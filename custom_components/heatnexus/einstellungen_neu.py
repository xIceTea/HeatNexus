"""Was das Panel über Neues meldet: neue Einstellungen, die Karte „Erster Start“ und das Update."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CONF_ERSTER_START
from .erkennungsstand import laufzeitdaten
from .optionsformular import koordinator

# Einstellungen aus der Zeit vor dem gelben Punkt. Eine neue gehört nicht hierher:
# Erst dadurch trägt sie im Panel „Neu“, bis der Nutzer sie gesehen hat.
BESTAND = frozenset(
    {
        "abruf",
        "aussentemperatur",
        "comfort_dauer",
        "comfort_temperatur",
        "dashboard",
        "eco_dauer",
        "eco_temperatur",
        "enable_advanced",
        "heizraum",
        "hilfe",
        "ids_anpassen",
        "kesselart",
        "kesselwert",
        "label",
        "levels",
        "lon",
        "lon_grundumfang",
        "marken",
        "marken_status",
        "meldung_einlesen",
        "modbus",
        "modbus_port",
        "modulpumpe",
        "panel",
        "sprache",
        "sprache_anlage",
        "startwerte",
        "stoerung_zuruecksetzen",
        "stromtarif",
        "stromtarif_quelle",
        "umfang",
        "update_interval",
        "vorlagen",
        "writable_advanced",
        "zeitwerte",
        "zusatzwerte",
    }
)

OFFEN = "offen"
WARTET = "wartet"
LIEST_EIN = "liest_ein"

# HACS führt je Repository eine Update-Entität; ihre Kennung ist die Nummer des Repositorys bei GitHub.
HACS = "hacs"
REPOSITORY = "1318436907"


def neue_kennzeichnen(felder: Iterable[dict[str, Any]], gesehen: frozenset[str] | None) -> None:
    """Jedes Feld nennt, ob es für diesen Benutzer neu ist.

    Ein Feld, das erst mit einer Wahl erscheint, zählt nicht: Ausgeblendet bliebe sein Punkt stehen.
    """
    bekannt = BESTAND | (gesehen or frozenset())
    for feld in felder:
        feld["neu"] = feld["kennung"] not in bekannt and not feld.get("nur_bei")


def _liest_erstmals_ein(entry: ConfigEntry, daten: dict[str, Any]) -> bool:
    """Ob gerade eine antwortende Steuerung ohne gespeicherten Stand eingelesen wird."""
    offen = daten.get("einlesen_offen", set()) & daten.get("ersteinlesen", set())
    return any(getattr(koordinator(entry, h), "last_update_success", False) for h in offen)


def einlesestand(entry: ConfigEntry) -> dict[str, int] | None:
    """Das wievielte Gerät das erste Einlesen gerade liest; bei mehreren Steuerungen `None`."""
    daten = laufzeitdaten(entry) or {}
    offen = daten.get("einlesen_offen", set()) & daten.get("ersteinlesen", set())
    if len(offen) != 1:
        return None
    client = getattr(koordinator(entry, next(iter(offen))), "client", None)
    stand = getattr(client, "einlesen_geraet", None)
    return {"n": stand[0], "gesamt": stand[1]} if stand else None


def erster_start(entry: ConfigEntry, verbunden: bool) -> str | None:
    """Ob die Karte „Erster Start“ zu zeigen ist (`offen`) oder noch auf das Einlesen wartet.

    `liest_ein` heißt: Sie wartet, und das erste Einlesen läuft gerade.
    Nach einem unvollständigen Einlesen bleibt sie aus, bis ein späteres vollständig ist.
    """
    daten = laufzeitdaten(entry) or {}
    if not (entry.options or {}).get(CONF_ERSTER_START) or daten.get("einlesen_gescheitert"):
        return None
    if verbunden:
        return OFFEN
    return LIEST_EIN if _liest_erstmals_ein(entry, daten) else WARTET


def update_entitaet(hass: HomeAssistant) -> str | None:
    """Die Update-Entität für HeatNexus; von Hand installiert gibt es keine."""
    return er.async_get(hass).async_get_entity_id("update", HACS, REPOSITORY)
