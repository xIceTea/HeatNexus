"""WebSocket-Befehle der Ebene auf Zeit: Service- und Werksebene eines Geräts öffnen, lesen, schreiben.

Nur Administratoren. Eine Sitzung je Gerät endet beim Schließen, beim Entladen des Eintrags,
nach 15 min ohne Lebenszeichen und spätestens nach 60 min; danach fragt sie die Anlage nicht mehr.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
import time
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later
import voluptuous as vol

from . import texte
from .client.ebene_auf_zeit import EBENEN, Sitzung, SitzungFehler
from .const import DOMAIN
from .registrierung import geraet_suchen

RUHE_S = 15 * 60
LAENGSTENS_S = 60 * 60
KENNUNG = vol.All(str, vol.Length(min=1, max=120))
OID = vol.All(str, vol.Length(min=1, max=60))
EBENE = vol.In(EBENEN)
_DATEN = f"{DOMAIN}_ebene_auf_zeit"


@dataclass
class Offen:
    """Eine offene Sitzung mit ihren Zeiten (monoton) und dem Zeitgeber fürs Aufräumen."""

    sitzung: Sitzung
    entry_id: str
    begonnen: float = field(default_factory=time.monotonic)
    zuletzt: float = field(default_factory=time.monotonic)
    aufraeumen: Any = None

    def endet(self) -> float:
        return min(self.zuletzt + RUHE_S, self.begonnen + LAENGSTENS_S)


def _sitzungen(hass: HomeAssistant) -> dict[str, Offen]:
    return hass.data.setdefault(_DATEN, {})


def _geraet_finden(hass: HomeAssistant, kennung: str) -> tuple[str, Any, str, int] | None:
    """Eintrag, Client, Präfix und Funktionstyp des Geräts mit dieser Kennung."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        for koordinator in (
            (getattr(entry, "runtime_data", None) or {}).get("coordinators") or {}
        ).values():
            client = koordinator.client
            for teil in client._struktur or ():
                knoten, _, rest = teil.partition("/")
                fct_id, _, fct_type = rest.partition("/")
                praefix = f"/1/{knoten}/{fct_id}"
                if fct_type and client._geraetekennung(praefix) == kennung:
                    return entry.entry_id, client, praefix, int(fct_type)
    return None


@callback
def _schliessen(hass: HomeAssistant, kennung: str) -> None:
    offen = _sitzungen(hass).pop(kennung, None)
    if offen is not None and offen.aufraeumen is not None:
        offen.aufraeumen()


@callback
def sitzungen_schliessen(hass: HomeAssistant, entry_id: str) -> None:
    """Die Sitzungen eines Eintrags schließen, der entladen wird; sie halten dessen Client."""
    for kennung in [k for k, offen in _sitzungen(hass).items() if offen.entry_id == entry_id]:
        _schliessen(hass, kennung)


@callback
def _aufraeumen_planen(hass: HomeAssistant, kennung: str) -> None:
    """Die Sitzung zum Ablauf entfernen; ein Lebenszeichen dazwischen schiebt den Ablauf hinaus."""
    if (offen := _sitzungen(hass).get(kennung)) is None:
        return  # während des Befehls geschlossen
    if offen.aufraeumen is not None:
        offen.aufraeumen()

    @callback
    def _pruefen(_jetzt: datetime) -> None:
        offen.aufraeumen = None
        if _sitzungen(hass).get(kennung) is offen:
            if time.monotonic() >= offen.endet():
                _schliessen(hass, kennung)
            else:
                _aufraeumen_planen(hass, kennung)

    offen.aufraeumen = async_call_later(hass, max(0.0, offen.endet() - time.monotonic()), _pruefen)


def _lebend(hass: HomeAssistant, kennung: str) -> Offen | None:
    """Die lebende Sitzung des Geräts oder `None`; eine abgelaufene wird dabei geschlossen."""
    offen = _sitzungen(hass).get(kennung)
    if offen is not None and time.monotonic() >= offen.endet():
        _schliessen(hass, kennung)
        return None
    return offen


def _offen(hass: HomeAssistant, kennung: str) -> Offen:
    """Die lebende Sitzung des Geräts; ohne sie `keine_sitzung`."""
    if (offen := _lebend(hass, kennung)) is None:
        raise SitzungFehler("keine_sitzung")
    return offen


async def _neu_oeffnen(hass: HomeAssistant, kennung: str) -> Offen:
    """Eine Sitzung anlegen: alle Menüs des Geräts einmal lesen."""
    if (gefunden := _geraet_finden(hass, kennung)) is None:
        raise SitzungFehler("unbekanntes_geraet")
    entry_id, client, praefix, fct_type = gefunden
    sitzung = Sitzung(client, praefix, fct_type)
    await sitzung.oeffnen()
    offen = _sitzungen(hass)[kennung] = Offen(sitzung, entry_id)
    return offen


def _zeit(monoton: float) -> str:
    return datetime.fromtimestamp(time.time() + monoton - time.monotonic(), UTC).isoformat()


def _fristen(offen: Offen) -> dict[str, str]:
    """Ende und Höchstdauer, dazu die Uhrzeit des Servers: Der Browser rechnet die Fristen ab ihr."""
    return {
        "jetzt": datetime.now(UTC).isoformat(),
        "endet": _zeit(offen.endet()),
        "spaetestens": _zeit(offen.begonnen + LAENGSTENS_S),
    }


def _antwort(kennung: str, offen: Offen, ebene: str) -> dict[str, Any]:
    sitzung, stand = offen.sitzung, offen.sitzung.stand(ebene)
    return {
        "geraet": kennung,
        **_fristen(offen),
        "ebene": ebene,
        "anzahl": {e: sitzung.anzahl(e) for e in EBENEN},
        "stand": datetime.fromtimestamp(stand, UTC).isoformat() if stand else None,
        "bereiche": sitzung.bereiche(ebene),
    }


def _fehler(connection, msg: dict[str, Any], fehler: SitzungFehler) -> None:
    connection.send_error(msg["id"], fehler.code, fehler.code)


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/service/oeffnen", vol.Required("geraet"): KENNUNG}
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_oeffnen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Sitzung öffnen: alle Menüs des Geräts einmal lesen; eine lebende Sitzung lebt weiter."""
    kennung = msg["geraet"]
    try:
        offen = _lebend(hass, kennung) or await _neu_oeffnen(hass, kennung)
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    offen.zuletzt = time.monotonic()
    _aufraeumen_planen(hass, kennung)
    connection.send_result(msg["id"], _antwort(kennung, offen, EBENEN[0]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/service/lesen",
        vol.Required("geraet"): KENNUNG,
        vol.Optional("ebene", default=EBENEN[0]): EBENE,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_lesen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Menüs einer Ebene auffrischen; zählt als Lebenszeichen."""
    try:
        offen = _offen(hass, msg["geraet"])
        offen.zuletzt = time.monotonic()
        await offen.sitzung.lesen(msg["ebene"])
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    _aufraeumen_planen(hass, msg["geraet"])
    connection.send_result(msg["id"], _antwort(msg["geraet"], offen, msg["ebene"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/service/schreiben",
        vol.Required("geraet"): KENNUNG,
        vol.Required("oid"): OID,
        vol.Required("wert"): vol.Any(int, float, vol.All(str, vol.Length(max=20))),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_schreiben(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Einen Einstellwert der Serviceebene schreiben und zurücklesen; eine Ablehnung ist ein Ergebnis."""
    kennung = msg["geraet"]
    try:
        offen = _offen(hass, kennung)
        offen.zuletzt = time.monotonic()
        ergebnis = await offen.sitzung.schreiben(msg["oid"], msg["wert"])
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    if ergebnis["geschrieben"]:
        _logbuch(hass, connection, msg, offen, ergebnis)
    _aufraeumen_planen(hass, kennung)
    connection.send_result(msg["id"], ergebnis)


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/service/verlaengern", vol.Required("geraet"): KENNUNG}
)
@websocket_api.require_admin
@callback
def _ws_verlaengern(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Sitzung um volle 60 min verlängern."""
    try:
        offen = _offen(hass, msg["geraet"])
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    offen.begonnen = offen.zuletzt = time.monotonic()
    _aufraeumen_planen(hass, msg["geraet"])
    connection.send_result(msg["id"], _fristen(offen))


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/service/schliessen", vol.Required("geraet"): KENNUNG}
)
@websocket_api.require_admin
@callback
def _ws_schliessen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Sitzung schließen; danach fragt sie die Anlage nicht mehr."""
    _schliessen(hass, msg["geraet"])
    connection.send_result(msg["id"], {"ok": True})


def _anzeige(eintrag: dict, roh: str | None, sprache: str) -> str:
    """Ein Wert für das Logbuch: Auswahl als Text, Zahl mit Einheit."""
    if eintrag["art"] == "auswahl":
        texte_je_wert = {str(a["wert"]): a["text"] for a in eintrag["auswahl"]}
        try:
            return texte_je_wert.get(str(int(float(roh or ""))), roh or "")
        except (ValueError, OverflowError):
            return roh or ""
    zahl = roh or ""
    with contextlib.suppress(ValueError):
        zahl = f"{float(zahl) + 0.0:g}"  # ohne „-0“
    if sprache != "en":
        zahl = zahl.replace(".", ",")
    return f"{zahl} {eintrag['einheit']}" if eintrag.get("einheit") else zahl


@callback
def _logbuch(hass: HomeAssistant, connection, msg: dict, offen: Offen, ergebnis: dict) -> None:
    """Jeder Schreibvorgang der Sitzung steht im Logbuch, mit Gerät, Wert, alt und neu."""
    if "logbook" not in hass.config.components:
        return
    from homeassistant.components.logbook import async_log_entry

    eintrag = hass.config_entries.async_get_entry(offen.entry_id)
    geraet = geraet_suchen(dr.async_get(hass), msg["geraet"], offen.entry_id)
    sprache = texte.sprache_des_eintrags(hass, eintrag)
    wert = ergebnis["wert"]
    satz = texte.fuellen(
        texte.Woerterbuch(sprache)("{name} von {alt} auf {neu} geändert"),
        name=wert["name"],
        alt=_anzeige(wert, ergebnis["alt"], sprache),
        neu=_anzeige(wert, wert["wert"], sprache),
    )
    name = (geraet.name_by_user or geraet.name) if geraet is not None else "HeatNexus"
    async_log_entry(hass, name, satz, DOMAIN, context=connection.context(msg))


@callback
def async_register_ebene_auf_zeit(hass: HomeAssistant) -> None:
    """Die Befehle anmelden, einmal je Start."""
    if hass.data.get(f"{DOMAIN}_ebene_auf_zeit_ws"):
        return
    for befehl in (_ws_oeffnen, _ws_lesen, _ws_schreiben, _ws_verlaengern, _ws_schliessen):
        websocket_api.async_register_command(hass, befehl)
    hass.data[f"{DOMAIN}_ebene_auf_zeit_ws"] = True
