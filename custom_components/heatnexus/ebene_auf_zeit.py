"""WebSocket-Befehle der Ebene auf Zeit: Service- und Werksebene eines Geräts öffnen, lesen, schreiben.

Nur Administratoren. Eine Sitzung je Gerät endet, wenn ihre letzte Verbindung schließt, beim Entladen
des Eintrags, nach 15 min ohne Lebenszeichen und spätestens nach 60 min; danach fragt sie die Anlage nicht mehr.
Öffnen antwortet sofort mit dem Gerüst; die Menüs liest eine Aufgabe, an die sich jede Verbindung hängt.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
import logging
import time
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later
import voluptuous as vol

from . import texte
from .client.ebene_auf_zeit import (
    AUFFRISCHEN_S,
    EBENEN,
    SPIELRAUM_S,
    Sitzung,
    SitzungFehler,
    anzeige,
)
from .client.schreibsperre import funktionen
from .const import DOMAIN
from .erkennungsstand import laufzeitdaten
from .registrierung import geraet_suchen

RUHE_S = 15 * 60
LAENGSTENS_S = 60 * 60
KENNUNG = vol.All(str, vol.Length(min=1, max=120))
OID = vol.All(str, vol.Length(min=1, max=60))
EBENE = vol.In(EBENEN)
_DATEN = f"{DOMAIN}_ebene_auf_zeit"
_LOGGER = logging.getLogger(__name__)


@dataclass
class Offen:
    """Eine offene Sitzung mit ihren Zeiten (monoton), dem Zeitgeber fürs Aufräumen und dem ersten Lesen.

    `fehler` ist der Code, mit dem das erste Lesen scheiterte, bis es neu beginnt, `gescheitert` wann.
    `betrachter` zeigen das Gerät gerade, `ende_gesehen` kennen das Ende des ersten Lesens schon.
    """

    sitzung: Sitzung
    entry_id: str
    begonnen: float = field(default_factory=time.monotonic)
    zuletzt: float = field(default_factory=time.monotonic)
    aufraeumen: Any = None
    aufgabe: asyncio.Task | None = None
    fehler: str | None = None
    gescheitert: float = 0.0
    betrachter: set[Any] = field(default_factory=set)
    ende_gesehen: set[Any] = field(default_factory=set)

    def liest(self) -> bool:
        return self.aufgabe is not None and not self.aufgabe.done()

    def endet(self) -> float:
        return min(self.zuletzt + RUHE_S, self.begonnen + LAENGSTENS_S)

    def zeiten(self) -> dict[str, Any]:
        """Wann die Sitzung ohne Lebenszeichen endet und wann spätestens; als Rest in Sekunden.

        Das Panel zählt den Rest ab Empfang herunter und braucht dafür keine Uhr des Servers.
        """
        jetzt, spaetestens = time.monotonic(), self.begonnen + LAENGSTENS_S
        return {
            "endet": _zeit(self.endet()),
            "spaetestens": _zeit(spaetestens),
            "rest_s": _rest(self.endet(), jetzt),
            "rest_spaetestens_s": _rest(spaetestens, jetzt),
        }


def _sitzungen(hass: HomeAssistant) -> dict[str, Offen]:
    return hass.data.setdefault(_DATEN, {})


def _geraet_finden(hass: HomeAssistant, kennung: str) -> tuple[ConfigEntry, Any, str, int] | None:
    """Eintrag, Client, Präfix und Funktionstyp des Geräts mit dieser Kennung."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        for koordinator in ((laufzeitdaten(entry) or {}).get("coordinators") or {}).values():
            client = koordinator.client
            for knoten, fct_id, fct_type in funktionen(client._struktur or ()):
                praefix = f"/1/{knoten}/{fct_id}"
                if client._geraetekennung(praefix) == kennung:
                    return entry, client, praefix, fct_type
    return None


@callback
def _schliessen(hass: HomeAssistant, kennung: str) -> None:
    """Die Sitzung des Geräts für alle Verbindungen schließen."""
    offen = _sitzungen(hass).pop(kennung, None)
    if offen is None:
        return
    if offen.aufraeumen is not None:
        offen.aufraeumen()
    if offen.aufgabe is not None:
        offen.aufgabe.cancel()
    for verbindung in offen.betrachter:
        verbindung.subscriptions.pop((_DATEN, kennung), None)
    offen.betrachter.clear()


@callback
def _betrachten(kennung: str, offen: Offen, verbindung) -> None:
    """Die Verbindung zeigt das Gerät; reißt sie ab, zählt sie nicht mehr, die Sitzung bleibt."""
    if verbindung in offen.betrachter:
        return
    offen.betrachter.add(verbindung)
    verbindung.subscriptions[(_DATEN, kennung)] = lambda: offen.betrachter.discard(verbindung)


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


@callback
def _lebenszeichen(hass: HomeAssistant, kennung: str, offen: Offen, verbindung) -> None:
    """Ein Befehl an die Sitzung: Die Ruhezeit beginnt neu, die Verbindung zählt als Betrachter."""
    offen.zuletzt = time.monotonic()
    _betrachten(kennung, offen, verbindung)
    _aufraeumen_planen(hass, kennung)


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


@callback
def _neu_oeffnen(hass: HomeAssistant, kennung: str) -> Offen:
    """Eine Sitzung mit ihrem Gerüst anlegen und ihre Menüs lesen lassen; sie endet mit dem Eintrag."""
    if (gefunden := _geraet_finden(hass, kennung)) is None:
        raise SitzungFehler("unbekanntes_geraet")
    entry, client, praefix, fct_type = gefunden
    offen = _sitzungen(hass)[kennung] = Offen(Sitzung(client, praefix, fct_type), entry.entry_id)
    _beim_entladen_schliessen(hass, entry)
    _lesen_starten(hass, kennung, offen, entry)
    return offen


@callback
def _lesen_starten(hass: HomeAssistant, kennung: str, offen: Offen, entry: ConfigEntry) -> None:
    """Das erste Lesen beginnen oder nach einem Fehler fortsetzen; Gelesenes bleibt stehen."""
    offen.fehler = None
    offen.ende_gesehen.clear()
    offen.aufgabe = entry.async_create_background_task(
        hass, _erstes_lesen(offen), f"{DOMAIN}_ebene_auf_zeit_{kennung}"
    )


@callback
def _nach_fehler_weiterlesen(hass: HomeAssistant, kennung: str, offen: Offen, sofort: bool) -> None:
    """Ist das erste Lesen gescheitert, liest Öffnen die fehlenden Menüs sofort nach, Auffrischen im Takt.

    So steht die Meldung bis zur nächsten Auffrischung in der Ansicht.
    """
    if offen.fehler is None or offen.liest():
        return
    if not sofort and time.monotonic() - offen.gescheitert < AUFFRISCHEN_S - SPIELRAUM_S:
        return
    if (entry := hass.config_entries.async_get_entry(offen.entry_id)) is not None:
        _lesen_starten(hass, kennung, offen, entry)


@callback
def _beim_entladen_schliessen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Ein Haken je geladenem Eintrag schließt beim Entladen dessen Sitzungen; er hält keine davon fest."""
    haken = hass.data.setdefault(f"{_DATEN}_entladen", set())
    if entry.entry_id in haken:
        return
    haken.add(entry.entry_id)

    @callback
    def _entladen() -> None:
        haken.discard(entry.entry_id)
        for kennung, offen in list(_sitzungen(hass).items()):
            if offen.entry_id == entry.entry_id:
                _schliessen(hass, kennung)

    entry.async_on_unload(_entladen)


async def _erstes_lesen(offen: Offen) -> None:
    """Die noch fehlenden Menüs lesen; scheitert es, steht der Code an der Sitzung und geht mit jeder Antwort mit."""
    try:
        await offen.sitzung.oeffnen()
    except SitzungFehler as fehler:
        offen.fehler = fehler.code
    except Exception:
        _LOGGER.exception("Service- und Werksebene: Lesen der Menüs gescheitert")
        offen.fehler = "nicht_lesbar"
    if offen.fehler is not None:
        offen.gescheitert = time.monotonic()


def _zeit(monoton: float) -> str:
    return datetime.fromtimestamp(time.time() + monoton - time.monotonic(), UTC).isoformat()


def _rest(bis: float, jetzt: float) -> float:
    return max(0.0, round(bis - jetzt, 1))


def _antwort(kennung: str, offen: Offen, ebene: str) -> dict[str, Any]:
    sitzung, stand = offen.sitzung, offen.sitzung.stand(ebene)
    gelesen, menues = sitzung.fortschritt
    return {
        "geraet": kennung,
        **offen.zeiten(),
        "ebene": ebene,
        "liest": offen.liest(),
        "fortschritt": {"gelesen": gelesen, "menues": menues},
        "fehler": offen.fehler,
        "anzahl": {e: sitzung.anzahl(e) for e in EBENEN},
        "stand": _zeit(stand) if stand is not None else None,
        "bereiche": sitzung.bereiche(ebene),
    }


def _fehler(connection, msg: dict[str, Any], fehler: SitzungFehler) -> None:
    connection.send_error(msg["id"], fehler.code, fehler.code)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/service/oeffnen",
        vol.Required("geraet"): KENNUNG,
        vol.Optional("ebene", default=EBENEN[0]): EBENE,
    }
)
@websocket_api.require_admin
@callback
def _ws_oeffnen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Sitzung öffnen oder sich an die lebende hängen; Antwort sofort, die Werte folgen über `lesen`."""
    kennung = msg["geraet"]
    try:
        offen = _lebend(hass, kennung) or _neu_oeffnen(hass, kennung)
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    _nach_fehler_weiterlesen(hass, kennung, offen, sofort=True)
    _lebenszeichen(hass, kennung, offen, connection)
    connection.send_result(msg["id"], _antwort(kennung, offen, msg["ebene"]))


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
    """Die Menüs einer Ebene auffrischen, während des ersten Lesens nur dessen Stand; ein Lebenszeichen."""
    try:
        offen = _offen(hass, msg["geraet"])
        _lebenszeichen(hass, msg["geraet"], offen, connection)
        _nach_fehler_weiterlesen(hass, msg["geraet"], offen, sofort=False)
        if not offen.liest():
            # Erst das Ende des ersten Lesens melden, ab der nächsten Anfrage auffrischen:
            # Sonst wartet die Meldung auf eine ganze Runde über die zuerst gelesenen Menüs.
            if connection in offen.ende_gesehen:
                await offen.sitzung.lesen(msg["ebene"])
            offen.ende_gesehen.add(connection)
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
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
        _lebenszeichen(hass, kennung, offen, connection)
        ergebnis = await offen.sitzung.schreiben(msg["oid"], msg["wert"])
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    if ergebnis["geschrieben"]:
        _logbuch(hass, connection, msg, offen, ergebnis)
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
    offen.begonnen = time.monotonic()
    _lebenszeichen(hass, msg["geraet"], offen, connection)
    connection.send_result(msg["id"], offen.zeiten())


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/service/schliessen", vol.Required("geraet"): KENNUNG}
)
@websocket_api.require_admin
@callback
def _ws_schliessen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Ansicht dieser Verbindung schließen; geht die letzte, fragt die Sitzung die Anlage nicht mehr."""
    kennung = msg["geraet"]
    if (offen := _sitzungen(hass).get(kennung)) is not None:
        offen.betrachter.discard(connection)
        connection.subscriptions.pop((_DATEN, kennung), None)
        if not offen.betrachter:
            _schliessen(hass, kennung)
    connection.send_result(msg["id"], {"ok": True})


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
        alt=anzeige(wert, ergebnis["alt"], sprache),
        neu=anzeige(wert, wert["wert"], sprache),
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
