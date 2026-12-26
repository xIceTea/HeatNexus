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

from ..client.gemeinsam import gnmn_aus_oid
from ..client.schreibsperre import NUR_AUFWAERTS
from ..client.transport import OHNE_ANTWORT, schreibkontext
from ..const import DOMAIN
from ..exceptions import WindhagerWriteError, mit_text
from .laufzeit import Sammler, befund_holen
from .pflegelauf import beschreibungen
from .ruecknahme import IN_DER_FRIST


def _zaehler(hass: HomeAssistant) -> Iterator[tuple[str, Sammler, dict[str, Any]]]:
    """Je Gesamtzähler seine Entität, der Sammler der Anlage und die Beschreibung."""
    register = er.async_get(hass)
    for sammler in befund_holen(hass).sammler.values():
        for b in beschreibungen(sammler.coordinator):
            if b.get("type") not in ("sensor", "number"):
                continue
            if gnmn_aus_oid(b.get("oid")) not in NUR_AUFWAERTS:
                continue
            if entity_id := register.async_get_entity_id(b["type"], DOMAIN, b.get("id") or ""):
                yield entity_id, sammler, b


async def _antwort(hass: HomeAssistant) -> dict[str, Any]:
    """Je Entität die Nachträge, neueste zuerst, dazu Stand und Einheit der Steuerung.

    Beim Benutzer steht `None` für eine Automation, ein leerer Name für einen gelöschten.
    """
    namen: dict[str | None, str | None] = {None: None}

    async def name(kennung: str | None) -> str | None:
        if kennung not in namen:
            benutzer = await hass.auth.async_get_user(str(kennung))
            namen[kennung] = (benutzer.name or "") if benutzer else ""
        return namen[kennung]

    zaehler: dict[str, list[dict[str, Any]]] = {}
    staende: dict[str, dict[str, Any]] = {}
    for entity_id, sammler, b in list(_zaehler(hass)):
        sammler.nachtraege_ablaufen()
        c = sammler.coordinator
        staende[entity_id] = {
            "stand": ((c.data or {}).get("oids") or {}).get(b["oid"]),
            "einheit": b.get("unit") or "",
            "anlage": c.label or c.host,
            # Bis zu diesem Betrag lässt sich ein Nachtrag nicht zurücknehmen.
            "klein": IN_DER_FRIST.get(gnmn_aus_oid(b["oid"]) or ""),
        }
        if not (nachtraege := sammler.archiv.nachtraege.get(b["oid"])):
            continue
        zaehler[entity_id] = [
            {
                "zeit": n["zeit"],
                "benutzer": await name(n.get("benutzer")),
                "von": n["vorher"],
                "auf": round(n["vorher"] + n["sprung"], 6),
                "zurueck": n.get("zurueck"),
                "zurueck_benutzer": await name(n.get("zurueck_benutzer")),
                "verfallen": "verfallen" in n,
            }
            for n in reversed(nachtraege)
        ]
    return {"zaehler": zaehler, "staende": staende}


async def zuruecknehmen(sammler: Sammler, adresse: str, zeit: str, kontext: Context) -> None:
    """Den Nachtrag vom Zeitpunkt `zeit` abziehen; er gilt erst mit der Rücklesung als zurückgenommen.

    Nur der neueste offene geht; `zeit` verhindert, dass eine alte Ansicht einen anderen trifft.
    """
    archiv, begonnen = sammler.archiv, False

    def offen() -> dict[str, Any] | None:
        nachtrag = archiv.offener_nachtrag(adresse)
        return nachtrag if nachtrag and nachtrag["zeit"] == zeit else None

    def offener(stand: float) -> tuple[float, float]:
        if archiv.begonnene_ruecknahme(adresse):
            raise mit_text(WindhagerWriteError, "nachtrag_ungeklaert")
        sammler.nachtraege_ablaufen()
        if (nachtrag := offen()) is None:
            raise mit_text(WindhagerWriteError, "nachtrag_nicht_offen")
        hoechster = archiv.hoechster_stand(adresse) or 0.0
        sammler.zaehlerstand_merken(adresse, stand)
        if offen() is None and stand >= hoechster:
            raise mit_text(WindhagerWriteError, "nachtrag_nicht_offen")
        return hoechster, nachtrag["sprung"]

    async def beginnen(stand: float, ziel: float) -> None:
        nonlocal begonnen
        if not await sammler.ruecknahme_beginnen(adresse, stand, ziel, kontext.user_id):
            raise mit_text(WindhagerWriteError, "nachtrag_nicht_gesichert")
        begonnen = True

    try:
        with schreibkontext(kontext):
            await sammler.coordinator.client.nachtrag_zuruecknehmen(adresse, offener, beginnen)
    except WindhagerWriteError as fehler:
        # Ohne Antwort kann die Anlage den Stand trotzdem übernommen haben; das zeigt die Rücklesung.
        if fehler.translation_key not in OHNE_ANTWORT:
            if begonnen:
                archiv.ruecknahme_beenden(adresse)
                await sammler.sichern()
            raise
    if offen():
        raise mit_text(WindhagerWriteError, "nachtrag_nicht_bestaetigt")


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/nachtraege"})
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_nachtraege(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    connection.send_result(msg["id"], await _antwort(hass))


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
    ziel = next(((s, b["oid"]) for e, s, b in _zaehler(hass) if e == msg["entity_id"]), None)
    if ziel is None:
        raise mit_text(WindhagerWriteError, "nachtrag_nicht_offen")
    await zuruecknehmen(*ziel, msg["zeit"], connection.context(msg))
    connection.send_result(msg["id"], await _antwort(hass))


@callback
def async_register_nachtraege(hass: HomeAssistant) -> None:
    """Die Befehle anmelden, einmal je Start."""
    if hass.data.get(f"{DOMAIN}_nachtraege_ws"):
        return
    websocket_api.async_register_command(hass, _ws_nachtraege)
    websocket_api.async_register_command(hass, _ws_zuruecknehmen)
    hass.data[f"{DOMAIN}_nachtraege_ws"] = True
