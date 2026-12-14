"""Die Lovelace-Karte mit dem Anlagenschaubild.

Serverseite: ein WebSocket-Befehl, der je Anlage die Zeichnung und die
Farbtabellen liefert. Gezeichnet wird im Browser – aus denselben Teilen wie
die eigene Oberfläche.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
import voluptuous as vol

from .auslieferung import (
    async_dateien_ausliefern,
    async_fassung,
    karte_als_ressource,
    karte_anmelden,
)
from .const import DOMAIN, KARTE_VERTRAG, karte_js_pfad, panel_fassung
from .dashboard.anlagen import anlage_in_sprache, anlagen_lesen, woerterbuch_der_anlage
from .schema import schaubild_daten
from .texte import woerterbuch

_LOGGER = logging.getLogger(__name__)


def kartendaten(
    hass: HomeAssistant,
    auswahl: dict[str, list[str]] | None = None,
    teile_aus: list[str] | None = None,
    zeichnungen: dict[str, str] | None = None,
    mischer: bool = True,
    benutzer: Any = None,
) -> list[dict[str, Any]]:
    """Alle Anlagen mit ihrem Schaubild, frisch aus der Registrierung, jede in ihrer Sprache."""
    anlagen = anlagen_lesen(hass, benutzer)
    gemeinsam = woerterbuch(hass)
    buecher = [woerterbuch_der_anlage(hass, anlage) for anlage in anlagen]
    daten = schaubild_daten(anlagen, auswahl, teile_aus or [], zeichnungen, mischer, buecher)
    return [
        anlage_in_sprache(eintrag, buch, gemeinsam)
        for buch, eintrag in zip(buecher, daten, strict=True)
    ]


# Obergrenzen, damit eine fehlerhafte Gegenstelle den Aufbau nicht sprengt.
AUSWAHL_MAX = 60
WERTE_MAX = 30


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/schaubild",
        vol.Optional("auswahl"): vol.All(
            {str: vol.All([str], vol.Length(max=WERTE_MAX))}, vol.Length(max=AUSWAHL_MAX)
        ),
        vol.Optional("teile_aus"): vol.All([str], vol.Length(max=AUSWAHL_MAX)),
        vol.Optional("zeichnungen"): vol.All({str: str}, vol.Length(max=AUSWAHL_MAX)),
        vol.Optional("mischer"): bool,
    }
)
@callback
def _ws_schaubild(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Schaubilder aller Anlagen zurückgeben, nach eigener Auswahl."""
    connection.send_result(
        msg["id"],
        kartendaten(
            hass,
            msg.get("auswahl"),
            msg.get("teile_aus"),
            msg.get("zeichnungen"),
            msg.get("mischer", True),
            connection.user,
        ),
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/texte", vol.Optional("mit_sprache"): bool}
)
@callback
def _ws_texte(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Das Wörterbuch für die Texte, die der Browser selbst setzt.

    Die Oberfläche bekommt es in ihrer Nutzlast mit; Karte und Karteneditor
    holen es hierüber, weil sie ohne die Oberfläche laufen. `mit_sprache`
    legt die gemeinsame Sprache bei, nach der die Karte Zahlen schreibt.
    """
    buch = woerterbuch(hass)
    if msg.get("mit_sprache"):
        connection.send_result(msg["id"], {"texte": buch.fuer_frontend, "sprache": buch.sprache})
        return
    connection.send_result(msg["id"], buch.fuer_frontend)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/zustaende"})
@callback
def _ws_zustaende(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Zustandstexte eigener Entitäten in der gemeinsamen Sprache, wie sie das Panel mitbekommt."""
    connection.send_result(msg["id"], woerterbuch(hass).zustaende)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/fassung"})
@callback
def _ws_fassung(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die laufende Fassung und die Adresse ihres Kartenmoduls.

    Eine Seite, die über ein Update hinweg offen bleibt, lädt damit die neue
    Fassung der Karten nach. Die Texte gelten dem Hinweis, falls das scheitert.
    """
    version = hass.data.get(f"{DOMAIN}_karte_fassung", "")
    uebersetzt = woerterbuch(hass)
    connection.send_result(
        msg["id"],
        {
            "fassung": panel_fassung(version),
            "karte": karte_js_pfad(version),
            "vertrag": KARTE_VERTRAG,
            "hinweis": uebersetzt("HeatNexus wurde aktualisiert."),
            "neu_laden": uebersetzt("Neu laden"),
        },
    )


async def async_setup_karte(hass: HomeAssistant, version: str = "") -> None:
    """Karte bereitstellen.

    Schlägt das fehl, bleibt alles andere nutzbar – die Karte ist Beiwerk.
    """
    try:
        version = await async_fassung(hass, version)
        hass.data[f"{DOMAIN}_karte_fassung"] = version
        await async_dateien_ausliefern(hass, version)
        if not hass.data.get(f"{DOMAIN}_karte_ws"):
            websocket_api.async_register_command(hass, _ws_schaubild)
            websocket_api.async_register_command(hass, _ws_texte)
            websocket_api.async_register_command(hass, _ws_zustaende)
            websocket_api.async_register_command(hass, _ws_fassung)
            hass.data[f"{DOMAIN}_karte_ws"] = True
        karte_anmelden(hass, version)
        await karte_als_ressource(hass, version)
    except Exception as err:
        _LOGGER.warning("Kartenmodul konnte nicht angemeldet werden: %s", err)
