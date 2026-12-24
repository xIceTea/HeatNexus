"""WebSocket-Befehle zu nachgetragenen Gesamtzählern: auflisten und den neuesten Nachtrag zurücknehmen.

Beide nur für Administratoren. Kleiner wird ein Gesamtzähler allein über die Rücknahme.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
import voluptuous as vol

from ..client.transport import OHNE_ANTWORT, schreibkontext
from ..const import DOMAIN
from ..exceptions import WindhagerWriteError, mit_text
from .aenderungen import zaehlerbeschreibung
from .laufzeit import Sammler, befund_holen


def _zaehler(hass: HomeAssistant) -> Iterator[tuple[str, Sammler, str]]:
    """Je Gesamtzähler mit Nachträgen seine Entität, der Sammler der Anlage und die Adresse."""
    register = er.async_get(hass)
    for sammler in befund_holen(hass).sammler.values():
        for adresse in sammler.archiv.nachtraege:
            b = zaehlerbeschreibung(sammler.coordinator, adresse)
            entity_id = b and register.async_get_entity_id(b["type"], DOMAIN, b.get("id") or "")
            if entity_id:
                yield entity_id, sammler, adresse


async def _liste(hass: HomeAssistant) -> dict[str, list[dict[str, Any]]]:
    """Die Nachträge je Entität, neueste zuerst, mit den heutigen Namen der Benutzer.

    `None` steht für eine Automation, ein leerer Name für einen gelöschten Benutzer.
    """
    namen: dict[str | None, str | None] = {None: None}

    async def name(kennung: str | None) -> str | None:
        if kennung not in namen:
            benutzer = await hass.auth.async_get_user(str(kennung))
            namen[kennung] = (benutzer.name or "") if benutzer else ""
        return namen[kennung]

    zaehler: dict[str, list[dict[str, Any]]] = {}
    for entity_id, sammler, adresse in list(_zaehler(hass)):
        zaehler[entity_id] = [
            {
                "zeit": n["zeit"],
                "benutzer": await name(n.get("benutzer")),
                "von": n["vorher"],
                "auf": round(n["vorher"] + n["sprung"], 6),
                "zurueck": n.get("zurueck"),
                "zurueck_benutzer": await name(n.get("zurueck_benutzer")),
            }
            for n in reversed(sammler.archiv.nachtraege[adresse])
        ]
    return zaehler


async def zuruecknehmen(sammler: Sammler, adresse: str, zeit: str, kontext: Context) -> None:
    """Den Nachtrag vom Zeitpunkt `zeit` abziehen; er gilt erst mit der Rücklesung als zurückgenommen.

    Nur der neueste offene geht; `zeit` verhindert, dass eine alte Ansicht einen anderen trifft.
    """

    def offen() -> dict[str, Any] | None:
        nachtrag = sammler.archiv.offener_nachtrag(adresse)
        return nachtrag if nachtrag and nachtrag["zeit"] == zeit else None

    def offener() -> tuple[float, float]:
        if (nachtrag := offen()) is None:
            raise mit_text(WindhagerWriteError, "nachtrag_nicht_offen")
        return nachtrag["vorher"], nachtrag["sprung"]

    try:
        with schreibkontext(kontext):
            await sammler.coordinator.client.nachtrag_zuruecknehmen(adresse, offener)
    except WindhagerWriteError as fehler:
        # Ohne Antwort kann die Anlage den Stand trotzdem übernommen haben; das zeigt die Rücklesung.
        if fehler.translation_key not in OHNE_ANTWORT:
            raise
    if offen():
        raise mit_text(WindhagerWriteError, "nachtrag_nicht_bestaetigt")


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/nachtraege"})
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_nachtraege(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    connection.send_result(msg["id"], {"zaehler": await _liste(hass)})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/nachtraege/zuruecknehmen",
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("zeit"): vol.All(str, vol.Length(max=40)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_zuruecknehmen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    ziel = next(((s, a) for e, s, a in _zaehler(hass) if e == msg["entity_id"]), None)
    if ziel is None:
        raise mit_text(WindhagerWriteError, "nachtrag_nicht_offen")
    await zuruecknehmen(*ziel, msg["zeit"], connection.context(msg))
    connection.send_result(msg["id"], {"zaehler": await _liste(hass)})


@callback
def async_register_nachtraege(hass: HomeAssistant) -> None:
    """Die Befehle anmelden, einmal je Start."""
    if hass.data.get(f"{DOMAIN}_nachtraege_ws"):
        return
    websocket_api.async_register_command(hass, _ws_nachtraege)
    websocket_api.async_register_command(hass, _ws_zuruecknehmen)
    hass.data[f"{DOMAIN}_nachtraege_ws"] = True
