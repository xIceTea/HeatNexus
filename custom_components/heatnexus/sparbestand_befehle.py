"""WebSocket-Befehle des Sparbestands: eine Wahl durchrechnen und, nur für Administratoren, übernehmen.

Die Steuerung heißt wie in der Karte „Abruf“ nach ihrem Gerät in der Geräteregistrierung.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
import voluptuous as vol

from .client.gemeinsam import ist_touch
from .const import DOMAIN
from .entity import steuerung_kennung
from .erkennungsstand import laufzeitdaten
from .registrierung import geraet_suchen
from .sparbestand import (
    BRAUCHT,
    CONF_FUNKTIONEN_AUS,
    FUNKTIONEN,
    angebot,
    aus_der_anlage,
    gespeichert,
    rechnung,
    wahl,
    wirksam,
)

GERAET = vol.All(str, vol.Length(min=1, max=120))
WAHL = vol.All([vol.In(FUNKTIONEN)], vol.Length(max=len(FUNKTIONEN)))


def _anlage(hass: HomeAssistant, geraet: str) -> tuple[Any, str, Any] | None:
    """Eintrag, Adresse und Koordinator der Steuerung mit dieser Geräte-ID."""
    register = dr.async_get(hass)
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        for host, coordinator in ((laufzeitdaten(entry) or {}).get("coordinators") or {}).items():
            treffer = geraet_suchen(register, steuerung_kennung(coordinator), entry.entry_id)
            if treffer is not None and treffer.id == geraet:
                return entry, host, coordinator
    return None


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/sparbestand",
        vol.Required("geraet"): GERAET,
        vol.Optional("aus"): WAHL,
    }
)
@callback
def _ws_rechnen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die gespeicherte Wahl und die gefragte, je mit Anfragen, Abstand und Tagen bis zum Hinweis."""
    if (gefunden := _anlage(hass, msg["geraet"])) is None:
        connection.send_error(msg["id"], "nicht_gefunden", "nicht_gefunden")
        return
    entry, host, coordinator = gefunden
    bisher = gespeichert(entry, host)
    info = coordinator.client.geraeteinfo
    connection.send_result(
        msg["id"],
        {
            "funktionen": list(FUNKTIONEN),
            "braucht": {funktion: list(noetig) for funktion, noetig in BRAUCHT.items()},
            "angebot": angebot(info),
            "touch": ist_touch(info),
            "gespeichert": bisher,
            "heute": rechnung(hass, entry, host, coordinator, bisher or ()),
            "wahl": rechnung(hass, entry, host, coordinator, msg.get("aus", bisher or ())),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/sparbestand/uebernehmen",
        vol.Required("geraet"): GERAET,
        vol.Required("aus"): WAHL,
    }
)
@websocket_api.require_admin
@callback
def _ws_uebernehmen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Wahl in die Optionen der Anlage schreiben; wirkt sie anders, lädt der Eintrag neu."""
    if (gefunden := _anlage(hass, msg["geraet"])) is None:
        connection.send_error(msg["id"], "nicht_gefunden", "nicht_gefunden")
        return
    entry, host, coordinator = gefunden
    neu = wahl(msg["aus"])
    bisher = aus_der_anlage(entry, host)
    # Neu abwählen nur, wo der Sparbestand angeboten wird; wieder anwählen geht überall.
    if not wirksam(neu) <= bisher and not angebot(coordinator.client.geraeteinfo):
        connection.send_error(msg["id"], "kein_angebot", "kein_angebot")
        return
    neuladen = bisher != wirksam(neu)
    optionen = dict(entry.options or {})
    optionen[host] = {**(optionen.get(host) or {}), CONF_FUNKTIONEN_AUS: neu}
    hass.config_entries.async_update_entry(entry, options=optionen)
    connection.send_result(msg["id"], {"aus": neu, "neuladen": neuladen})


@callback
def async_register_sparbestand(hass: HomeAssistant) -> None:
    """Die Befehle anmelden, einmal je Start."""
    if hass.data.get(f"{DOMAIN}_sparbestand_ws"):
        return
    for befehl in (_ws_rechnen, _ws_uebernehmen):
        websocket_api.async_register_command(hass, befehl)
    hass.data[f"{DOMAIN}_sparbestand_ws"] = True
