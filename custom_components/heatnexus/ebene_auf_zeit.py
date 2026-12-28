"""WebSocket-Befehle der Menüansicht: die Bedienebenen eines Geräts auf Zeit öffnen, lesen, schreiben.

Info und Betreiber für alle, Service und Werk für Administratoren; stellen darf, wer die Entität steuern darf.
Eine Sitzung je Gerät endet mit ihrer letzten Verbindung, beim Entladen, nach 15 min Ruhe, spätestens nach 60 min.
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
from homeassistant.util import dt as dt_util
import voluptuous as vol

from . import aufnehmen, texte
from .client.ebene_auf_zeit import (
    AUFFRISCHEN_S,
    EBENEN,
    FREIE_EBENEN,
    SPIELRAUM_S,
    Sitzung,
    SitzungFehler,
    anzeige,
)
from .client.gemeinsam import gnmn_aus_oid
from .client.schreibsperre import NUR_AUFWAERTS, funktionen
from .client.transport import schreibkontext
from .const import DOMAIN
from .erkennungsstand import laufzeitdaten
from .rechte import darf_stellen
from .registrierung import geraet_suchen

RUHE_S = 15 * 60
# So lange nach einem „Neu lesen“ liest ein weiteres nicht, damit Dauertippen die Anlage nicht belastet.
NACHLESEN_S = 10
LAENGSTENS_S = 60 * 60
KENNUNG = vol.All(str, vol.Length(min=1, max=120))
OID = vol.All(str, vol.Length(min=1, max=60))
EBENE = vol.In(EBENEN)
_DATEN = f"{DOMAIN}_ebene_auf_zeit"
_LOGGER = logging.getLogger(__name__)


@dataclass
class Offen:
    """Eine offene Sitzung mit ihren Zeiten (monoton), dem Zeitgeber fürs Aufräumen und dem ersten Lesen.

    `fehler`/`gescheitert`: Code und Zeit, mit denen das erste Lesen scheiterte. `betrachter` zeigen das Gerät,
    `ende_gesehen` kennen das Ende des ersten Lesens. `vormerkungen`: Tipps auf „Aufnehmen“ bis zum Ende der
    Sitzung; `nachgelesen`: Zeitpunkt des letzten „Neu lesen“.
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
    vormerkungen: dict[str, bool] = field(default_factory=dict)
    nachgelesen: float = 0.0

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


def vormerkungen(hass: HomeAssistant, client: Any) -> dict[str, bool]:
    """Die Tipps auf „Aufnehmen“ aller offenen Sitzungen einer Steuerung."""
    tipps: dict[str, bool] = {}
    for offen in _sitzungen(hass).values():
        if offen.sitzung.client is client:
            tipps |= offen.vormerkungen
    return tipps


def vormerkungen_leeren(hass: HomeAssistant, client: Any) -> None:
    """Die Tipps einer Steuerung vergessen, weil das Speichern sie übernommen hat."""
    for offen in _sitzungen(hass).values():
        if offen.sitzung.client is client:
            offen.vormerkungen.clear()


@callback
def _oeffnung_zaehlen(hass: HomeAssistant, entry_id: str, host: str) -> None:
    """Jede neue Sitzung liest alle Menüs; die Karte „Abruf“ zählt sie je Steuerung und Tag."""
    heute = dt_util.now().date()
    zaehler = hass.data.setdefault(f"{_DATEN}_oeffnungen", {})
    tag, anzahl = zaehler.get((entry_id, host), (heute, 0))
    zaehler[(entry_id, host)] = (heute, (anzahl if tag == heute else 0) + 1)


def oeffnungen_heute(hass: HomeAssistant, entry_id: str, host: str) -> int:
    """Wie oft die Menüansicht an dieser Steuerung heute eine Sitzung geöffnet hat."""
    tag, anzahl = hass.data.get(f"{_DATEN}_oeffnungen", {}).get((entry_id, host), (None, 0))
    return anzahl if tag == dt_util.now().date() else 0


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
def _schliessen(hass: HomeAssistant, kennung: str, anwenden: bool = True) -> None:
    """Die Sitzung des Geräts für alle Verbindungen schließen; außer beim Entladen gelten ihre Tipps."""
    offen = _sitzungen(hass).pop(kennung, None)
    if offen is None:
        return
    if anwenden and offen.vormerkungen:
        client, wahl = offen.sitzung.client, offen.vormerkungen
        if aufnehmen.anwenden(hass, offen.entry_id, client, wahl) == aufnehmen.GLEICH:
            hass.config_entries.async_schedule_reload(offen.entry_id)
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
    _oeffnung_zaehlen(hass, entry.entry_id, client.host)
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
                _schliessen(hass, kennung, anwenden=False)

    entry.async_on_unload(_entladen)


async def _erstes_lesen(offen: Offen) -> None:
    """Die noch fehlenden Menüs lesen; scheitert es, steht der Code an der Sitzung und geht mit jeder Antwort mit."""
    try:
        await offen.sitzung.oeffnen()
    except SitzungFehler as fehler:
        offen.fehler = fehler.code
    except Exception:
        _LOGGER.exception("Menüansicht: Lesen der Menüs gescheitert")
        offen.fehler = "nicht_lesbar"
    if offen.fehler is not None:
        offen.gescheitert = time.monotonic()


def _zeit(monoton: float) -> str:
    return datetime.fromtimestamp(time.time() + monoton - time.monotonic(), UTC).isoformat()


def _rest(bis: float, jetzt: float) -> float:
    return max(0.0, round(bis - jetzt, 1))


def _antwort(kennung: str, offen: Offen, ebene: str, connection) -> dict[str, Any]:
    sitzung, stand = offen.sitzung, offen.sitzung.stand(ebene)
    gelesen, menues = sitzung.fortschritt
    return {
        "geraet": kennung,
        **offen.zeiten(),
        "ebene": ebene,
        "liest": offen.liest(),
        "fortschritt": {"gelesen": gelesen, "menues": menues},
        "fehler": offen.fehler,
        "vorgemerkt": len(offen.vormerkungen),
        "anzahl": {e: sitzung.anzahl(e) for e in EBENEN if _darf(connection, e)},
        "stand": _zeit(stand) if stand is not None else None,
        "bereiche": _bereiche(sitzung.bereiche(ebene), offen, connection),
    }


def _bereiche(bereiche: list[dict], offen: Offen, connection) -> list[dict]:
    """Für Administratoren trägt jeder Wert, ob er aufgenommen ist; für alle anderen, ob sie ihn stellen dürfen."""
    lage = aufnehmen.Lage(connection.hass, offen.entry_id, offen.sitzung.client)
    if not connection.user.is_admin:
        return [
            {**bereich, "werte": [_nach_recht(w, lage, connection.user) for w in bereich["werte"]]}
            for bereich in bereiche
        ]
    return [
        {
            **bereich,
            "werte": [
                {**w, "aufnahme": lage.angabe(w["oid"], offen.vormerkungen.get(w["oid"]))}
                if _anbieten(offen, lage, w["oid"])
                else w
                for w in bereich["werte"]
            ],
        }
        for bereich in bereiche
    ]


def _nach_recht(wert: dict, lage: aufnehmen.Lage, benutzer: Any) -> dict:
    """Ohne Recht zum Stellen erscheint ein Wert nur lesbar, auch bevor er gelesen ist."""
    if wert["nur_lesen"] or darf_stellen(benutzer, lage.entitaeten(wert["oid"])):
        return wert
    return {**wert, "schreibbar": False, "nur_lesen": "kein_recht"}


def _anbieten(offen: Offen, lage: aufnehmen.Lage, oid: str) -> bool:
    """Herausnehmen geht immer; Aufnehmen nur, wo die Erkennung eine Entität anlegen kann."""
    return lage.zustand(oid) in (aufnehmen.AN, aufnehmen.WARTET) or offen.sitzung.aufnehmbar(oid)


def _fehler(connection, msg: dict[str, Any], fehler: SitzungFehler) -> None:
    connection.send_error(msg["id"], fehler.code, fehler.code)


def _darf(connection, ebene: str | None) -> bool:
    """Info- und Betreiberebene für alle, Service- und Werksebene nur für Administratoren."""
    return ebene in FREIE_EBENEN or connection.user.is_admin


def _zugang(connection, ebene: str | None) -> None:
    if not _darf(connection, ebene):
        raise SitzungFehler(websocket_api.ERR_UNAUTHORIZED)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/service/oeffnen",
        vol.Required("geraet"): KENNUNG,
        vol.Optional("ebene", default=EBENEN[0]): EBENE,
    }
)
@callback
def _ws_oeffnen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Sitzung öffnen oder sich an die lebende hängen; Antwort sofort, die Werte folgen über `lesen`."""
    kennung = msg["geraet"]
    try:
        _zugang(connection, msg["ebene"])
        offen = _lebend(hass, kennung) or _neu_oeffnen(hass, kennung)
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    _nach_fehler_weiterlesen(hass, kennung, offen, sofort=True)
    _lebenszeichen(hass, kennung, offen, connection)
    connection.send_result(msg["id"], _antwort(kennung, offen, msg["ebene"], connection))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/service/lesen",
        vol.Required("geraet"): KENNUNG,
        vol.Optional("ebene", default=EBENEN[0]): EBENE,
        # „Neu lesen“: die Menüs dieses Bereichs sofort; leer steht für die Werte ohne Bereich.
        vol.Optional("bereich"): vol.All(str, vol.Length(max=120)),
    }
)
@websocket_api.async_response
async def _ws_lesen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Menüs einer Ebene auffrischen, während des ersten Lesens nur dessen Stand; ein Lebenszeichen."""
    try:
        _zugang(connection, msg["ebene"])
        offen = _offen(hass, msg["geraet"])
        _lebenszeichen(hass, msg["geraet"], offen, connection)
        _nach_fehler_weiterlesen(hass, msg["geraet"], offen, sofort=False)
        if "bereich" in msg:
            await _nachlesen(offen, msg["ebene"], msg["bereich"] or None)
        elif not offen.liest():
            # Erst das Ende des ersten Lesens melden, ab der nächsten Anfrage auffrischen:
            # Sonst wartet die Meldung auf eine ganze Runde über die zuerst gelesenen Menüs.
            if connection in offen.ende_gesehen:
                await offen.sitzung.lesen(msg["ebene"])
            offen.ende_gesehen.add(connection)
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    antwort = _antwort(msg["geraet"], offen, msg["ebene"], connection)
    antwort["nachgelesen"] = _zeit(offen.nachgelesen) if offen.nachgelesen else None
    connection.send_result(msg["id"], antwort)


async def _nachlesen(offen: Offen, ebene: str, bereich: str | None) -> None:
    """„Neu lesen“: Während des ersten Lesens und kurz nach dem letzten Mal fragt es die Anlage nicht."""
    if offen.liest() or time.monotonic() - offen.nachgelesen < NACHLESEN_S:
        return
    offen.nachgelesen = time.monotonic()
    menues = await offen.sitzung.nachlesen(ebene, bereich)
    offen.nachgelesen = time.monotonic()
    _LOGGER.debug("Menüansicht: %d Menüs neu gelesen", menues)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/service/schreiben",
        vol.Required("geraet"): KENNUNG,
        vol.Required("oid"): OID,
        vol.Required("wert"): vol.Any(int, float, vol.All(str, vol.Length(max=20))),
    }
)
@websocket_api.async_response
async def _ws_schreiben(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Einen Einstellwert schreiben und zurücklesen; eine Ablehnung ist ein Ergebnis.

    Den bestätigten Wert übernimmt die Entität derselben Adresse ohne eigene Anfrage.
    """
    kennung = msg["geraet"]
    try:
        offen = _offen(hass, kennung)
        _zugang(connection, offen.sitzung.ebene(msg["oid"]))
        lage = aufnehmen.Lage(hass, offen.entry_id, offen.sitzung.client)
        if not darf_stellen(connection.user, lage.entitaeten(msg["oid"])):
            raise SitzungFehler("kein_recht")
        _lebenszeichen(hass, kennung, offen, connection)
        with schreibkontext(connection.context(msg)):
            ergebnis = await offen.sitzung.schreiben(msg["oid"], msg["wert"])
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    # Der Nachtrag eines Gesamtzählers steht schon im Logbuch, sobald die Anlage ihn meldet.
    if ergebnis["geschrieben"] and gnmn_aus_oid(msg["oid"]) not in NUR_AUFWAERTS:
        _logbuch(hass, connection, msg, offen, ergebnis)
    if ergebnis.get("bestaetigt"):
        _entitaet_nachziehen(hass, offen, ergebnis["wert"])
    elif ergebnis["geschrieben"]:
        # Unbestätigt zeigte die Entität bis zu ihrem Takt den alten Wert; der nächste Durchlauf liest.
        offen.sitzung.client.nachholen([msg["oid"]])
    connection.send_result(msg["id"], ergebnis)


@callback
def _entitaet_nachziehen(hass: HomeAssistant, offen: Offen, eintrag: dict) -> None:
    """Den zurückgelesenen Wert in den Bestand legen, damit die Entität ihn gleich zeigt."""
    entry = hass.config_entries.async_get_entry(offen.entry_id)
    for koordinator in ((laufzeitdaten(entry) or {}).get("coordinators") or {}).values():
        if koordinator.client is offen.sitzung.client:
            koordinator.wert_uebernehmen(eintrag["oid"], eintrag["wert"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/service/verlaengern", vol.Required("geraet"): KENNUNG}
)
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


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/service/aufnehmen",
        vol.Required("geraet"): KENNUNG,
        vol.Required("oid"): OID,
        vol.Required("an"): bool,
    }
)
@websocket_api.require_admin
@callback
def _ws_aufnehmen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Einen Tipp auf „Aufnehmen“ oder „Herausnehmen“ vormerken; ein zweiter Tipp nimmt ihn zurück."""
    kennung, oid = msg["geraet"], msg["oid"]
    try:
        offen = _offen(hass, kennung)
        if offen.sitzung.ebene(oid) is None:
            raise SitzungFehler("unbekannter_wert")
    except SitzungFehler as fehler:
        _fehler(connection, msg, fehler)
        return
    _lebenszeichen(hass, kennung, offen, connection)
    lage = aufnehmen.Lage(hass, offen.entry_id, offen.sitzung.client)
    if msg["an"] and not _anbieten(offen, lage, oid):
        _fehler(connection, msg, SitzungFehler("nicht_aufnehmbar"))
        return
    if (lage.zustand(oid) in (aufnehmen.AN, aufnehmen.WARTET)) == msg["an"]:
        offen.vormerkungen.pop(oid, None)
    else:
        offen.vormerkungen[oid] = msg["an"]
    angabe = lage.angabe(oid, offen.vormerkungen.get(oid))
    connection.send_result(
        msg["id"], {"oid": oid, "aufnahme": angabe, "vorgemerkt": len(offen.vormerkungen)}
    )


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
    for befehl in (
        _ws_oeffnen,
        _ws_lesen,
        _ws_schreiben,
        _ws_verlaengern,
        _ws_schliessen,
        _ws_aufnehmen,
    ):
        websocket_api.async_register_command(hass, befehl)
    hass.data[f"{DOMAIN}_ebene_auf_zeit_ws"] = True
