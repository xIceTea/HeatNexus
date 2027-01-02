"""WebSocket-Befehle der Seite „Einstellungen“: lesen und speichern, beide nur für Administratoren.

Gespeichert wird über denselben Weg wie im Options-Dialog. Ein Passwort steht in keiner Antwort.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.loader import async_get_integration
import voluptuous as vol

from . import abrufwahl, aufnehmen, lagersensor_felder, pelletpreis_felder
from .aenderungsfolge import ENTFERNT, SOFORT, folge
from .anordnung import (
    GESEHENLISTE,
    einstellungen_als_gesehen,
    gesehene_einstellungen,
    ignorierte_vorschlaege,
    vorschlaege_ignorieren,
)
from .befund.pelletpreislauf import grund_ohne_vergleich
from .blueprints import verfuegbare as verfuegbare_vorlagen
from .client.gemeinsam import steuerung_name
from .client.transport import netzadresse, port_von
from .const import (
    ALL_LEVELS,
    BEKANNTE_BENUTZER,
    CONF_AUFGENOMMEN,
    CONF_ENABLE_ADVANCED,
    CONF_ERSTER_START,
    CONF_LABEL,
    CONF_LEVELS,
    CONF_SPRACHE,
    CONF_ZUSATZWERTE,
    DEFAULT_USERNAME,
    DOMAIN,
    MAX_SYSTEMS,
)
from .einstellungen_felder import (
    UMFAENGE,
    UMFANG,
    Feld,
    ablauftexte_laden,
    allgemeine_felder,
    hinweis_tage,
    kurzwerte_allgemein,
    kurzwerte_steuerung,
    steuerungsfelder,
    texte_laden,
)
from .einstellungen_neu import erster_start, neue_kennzeichnen, update_entitaet
from .einstellungen_quellen import quellen_angaben, quellentexte_laden
from .einstellungen_vorschlaege import PUNKTE, merkname, vorschlaege
from .einzelwerte import BEFEHLE as EINZELWERTE_BEFEHLE
from .einzelwerte import EINZELWERTE, Haken, geladene_steuerung, haken_anwenden, haken_lesen
from .erkennungsstand import liest_ein, systems
from .exceptions import EingabeAbgelehnt
from .loeschrecht import waehlbare_nutzer
from .optionen_uebernehmen import (
    Steuerungseingabe,
    allgemein_uebernehmen,
    gemeinsames_verteilen,
    mit_einzelwerten,
    sprache_verteilen,
    steuerung_lesen,
    steuerungen_uebernehmen,
)
from .optionsformular import koordinator, mit_gemeinsamen, zusatzkandidaten
from .texte import sprache_der_oberflaeche

WERTE = {str: object}


def _zustand(entry: ConfigEntry, host: str) -> str:
    """Ob die Steuerung antwortet oder gerade eingelesen wird."""
    if liest_ein(entry, host):
        return "liest_ein"
    antwortet = getattr(koordinator(entry, host), "last_update_success", False)
    geladen = entry.state is ConfigEntryState.LOADED
    return "verbunden" if geladen and antwortet else "nicht_verbunden"


def _steuerung(hass: HomeAssistant, entry: ConfigEntry, system: Mapping, texte: Mapping) -> dict:
    """Kopfdaten, Kurzwerte und Felder einer Steuerung."""
    host = system[CONF_HOST]
    info = getattr(getattr(koordinator(entry, host), "client", None), "geraeteinfo", None) or {}
    software = abrufwahl.fassung(info)
    felder = steuerungsfelder(hass, entry, host, texte)
    benutzer = system.get(CONF_USERNAME) or DEFAULT_USERNAME
    return {
        "name": system.get(CONF_LABEL) or host,
        "adresse": host,
        "port": port_von(system),
        # Genannt wird nur ein eigener Name; die Namen ab Werk liefern dieselben Werte.
        "zugang": None if benutzer in BEKANNTE_BENUTZER else benutzer,
        "modell": steuerung_name(info) or info.get("device") or None,
        "software": None if software == "?" else software,
        "zustand": _zustand(entry, host),
        "kurz": kurzwerte_steuerung(entry, host, netzadresse(host, port_von(system)), felder),
        "felder": [feld.angaben for feld in felder.values()],
        **quellen_angaben(hass, entry, host),
    }


async def _grundlagen(hass: HomeAssistant) -> tuple[dict[str, str], dict[str, str]]:
    """Texte und Vorlagen; beide liegen als Dateien und werden vor der Auswertung gelesen."""
    texte = await texte_laden(hass, sprache_der_oberflaeche(hass))
    return texte, await hass.async_add_executor_job(verfuegbare_vorlagen)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/einstellungen"})
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_lesen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Je Eintrag die Felder für alle und je Steuerung die eigenen, dazu Fassung und Update."""
    texte, vorlagen = await _grundlagen(hass)
    nutzer = await waehlbare_nutzer(hass)
    gesehen = await gesehene_einstellungen(hass, connection.user.id)
    ignoriert = await ignorierte_vorschlaege(hass, connection.user.id)
    eintraege = []
    for entry in hass.config_entries.async_entries(DOMAIN, include_disabled=False):
        felder = allgemeine_felder(hass, entry, vorlagen, texte, nutzer)
        if preis := felder.get(pelletpreis_felder.CONF_ENTITAET):
            grund = await grund_ohne_vergleich(hass, entry.options or {})
            preis.angaben["stand"] = pelletpreis_felder.stand(hass, grund)
        alle = [feld.angaben for feld in felder.values()]
        steuerungen = [_steuerung(hass, entry, s, texte) for s in systems(entry)]
        for angaben in (alle, *(s["felder"] for s in steuerungen)):
            neue_kennzeichnen(angaben, gesehen)
        verbunden = all(s["zustand"] == "verbunden" for s in steuerungen)
        # Ohne Antwort einer Steuerung ist offen, was zur Anlage passt; vorher fragt „Erster Start“.
        punkte = verbunden and not (entry.options or {}).get(CONF_ERSTER_START)
        eintraege.append(
            {
                "entry_id": entry.entry_id,
                "titel": entry.title,
                "kurz": kurzwerte_allgemein(hass, entry, felder, vorlagen),
                "alle": alle,
                "steuerungen": steuerungen,
                "weitere_moeglich": len(steuerungen) < MAX_SYSTEMS,
                "erster_start": erster_start(entry, verbunden),
                "vorschlaege": await vorschlaege(hass, entry, felder, ignoriert) if punkte else [],
            }
        )
    connection.send_result(
        msg["id"],
        {
            "eintraege": eintraege,
            "nie_geoeffnet": gesehen is None,
            "fassung": str((await async_get_integration(hass, DOMAIN)).version),
            "update": update_entitaet(hass),
            "ablauf": {
                **await ablauftexte_laden(hass, sprache_der_oberflaeche(hass)),
                "quellen": await quellentexte_laden(hass, sprache_der_oberflaeche(hass)),
            },
        },
    )


def _geaenderte(felder: Mapping[str, Feld], eingabe: Mapping[str, Any]) -> dict[str, Any]:
    """Die geprüften Werte, die vom Gespeicherten abweichen."""
    geaendert = {}
    for kennung, wert in eingabe.items():
        if (feld := felder.get(kennung)) is None:
            raise EingabeAbgelehnt("feld_unbekannt", kennung)
        if fehler := feld.fehler(wert):
            raise EingabeAbgelehnt(fehler, kennung)
        if feld.geaendert(wert):
            geaendert[kennung] = wert
    return geaendert


def _formular(felder: Mapping[str, Feld], geaendert: Mapping[str, Any]) -> dict[str, Any]:
    """Die Eingabe, wie der Dialog sie liefert: gespeicherte Werte, darüber die geänderten."""
    werte = {f.schluessel: geaendert.get(k, f.angaben["wert"]) for k, f in felder.items()}
    return {schluessel: wert for schluessel, wert in werte.items() if wert is not None}


def _steuerungseingabe(
    entry: ConfigEntry, system: Mapping, felder: Mapping[str, Feld], geaendert: Mapping[str, Any]
) -> Steuerungseingabe:
    """Die geänderten Felder einer Steuerung in die Eingabe des gemeinsamen Speicherwegs setzen."""
    host = system[CONF_HOST]
    je_anlage = (entry.options or {}).get(host) or {}
    formular = _formular(felder, geaendert)
    formular.pop(UMFANG)
    formular.pop(EINZELWERTE, None)
    if (umfang := geaendert.get(UMFANG)) is not None:
        if {CONF_LEVELS, CONF_ENABLE_ADVANCED} & set(geaendert):
            raise EingabeAbgelehnt("umfang_doppelt", UMFANG)
        ebenen, aktiv = UMFAENGE[umfang]
        formular[CONF_LEVELS] = [e for e in ALL_LEVELS if e in ebenen]
        formular[CONF_ENABLE_ADVANCED] = aktiv
    kandidaten = zusatzkandidaten(entry, host)
    kessel = lagersensor_felder.kessel_von(koordinator(entry, host))
    eingabe = steuerung_lesen(je_anlage, formular, kandidaten, list(kessel))
    if CONF_ZUSATZWERTE in geaendert:
        return mit_einzelwerten(eingabe, kandidaten, geaendert[CONF_ZUSATZWERTE])
    bisher = list(je_anlage.get(CONF_ZUSATZWERTE, []))
    return replace(eingabe, optionen={**eingabe.optionen, CONF_ZUSATZWERTE: bisher})


def _listen_setzen(optionen: dict[str, Any], haken: Mapping[str, Haken]) -> None:
    """Die Listen der einzelnen Werte in die Optionen ihrer Steuerungen setzen."""
    for host, je_steuerung in haken.items():
        optionen[host] = {**(optionen.get(host) or {}), CONF_AUFGENOMMEN: je_steuerung.liste}


def _neuladen(folge_name: str, haken: Mapping[str, Haken]) -> dict[str, str]:
    """Wann der Eintrag allein wegen der Haken neu lädt; leer, wenn das Speichern selbst lädt oder nichts fehlt."""
    wann = aufnehmen.neuladen_zusammen(h.neuladen for h in haken.values())
    return {"neuladen": wann} if folge_name == SOFORT and wann else {}


@callback
def _haken_umsetzen(
    hass: HomeAssistant, entry: ConfigEntry, haken: Mapping[str, Haken], ergebnis: Mapping[str, Any]
) -> None:
    """Die Haken aller Steuerungen anwenden und den Eintrag höchstens einmal neu laden."""
    for je_steuerung in haken.values():
        haken_anwenden(hass, entry.entry_id, je_steuerung, ergebnis["folge"] != SOFORT)
    if ergebnis.get("neuladen") == aufnehmen.GLEICH:
        hass.config_entries.async_schedule_reload(entry.entry_id)


def _hinweistage(entry: Any, eingaben: dict[str, Steuerungseingabe]) -> dict[str, str]:
    """Je InfoWIN Touch die Tage bis zum Neustart-Hinweis mit den eingegebenen Minuten."""
    tage = {}
    for host, eingabe in eingaben.items():
        client = getattr(koordinator(entry, host), "client", None)
        if client is not None and (text := hinweis_tage(client, eingabe.optionen)):
            tage[host] = text
    return tage


def _lagersensoren_pruefen(
    hass: HomeAssistant, entry: ConfigEntry, kuenftig: dict[str, Any], hosts: Iterable[str]
) -> None:
    for host in hosts:
        kessel = lagersensor_felder.kessel_von(koordinator(entry, host))
        if gefunden := lagersensor_felder.fehler(hass, entry, kuenftig, host, kessel):
            raise EingabeAbgelehnt(*gefunden)


@callback
def _speichern(
    hass: HomeAssistant, msg: dict[str, Any], texte: dict, vorlagen: dict, nutzer: dict
) -> dict:
    """Erst alles prüfen und die Folge bestimmen, dann alles zusammen speichern."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        raise EingabeAbgelehnt("eintrag_unbekannt", msg["entry_id"])
    optionen = dict(entry.options or {})
    if msg["erster_start_erledigt"]:
        optionen.pop(CONF_ERSTER_START, None)
    felder = allgemeine_felder(hass, entry, vorlagen, texte, nutzer)
    alle = _geaenderte(felder, msg["alle"])
    if alle:
        optionen = mit_gemeinsamen(hass, optionen)
        allgemein_uebernehmen(optionen, _formular(felder, alle), vorlagen, nutzer)
    systeme = {system[CONF_HOST]: system for system in systems(entry)}
    eingaben: dict[str, Steuerungseingabe] = {}
    haken: dict[str, Haken] = {}
    daten_neu = False
    for host, eingabe in msg["steuerungen"].items():
        if (system := systeme.get(host)) is None:
            raise EingabeAbgelehnt("steuerung_unbekannt", host)
        if EINZELWERTE in eingabe:
            geladene_steuerung(hass, entry.entry_id, host)
        felder = steuerungsfelder(hass, entry, host, texte)
        geaendert = _geaenderte(felder, eingabe)
        if werte := geaendert.pop(EINZELWERTE, None):
            haken[host] = haken_lesen(hass, entry.entry_id, host, werte)
        if geaendert:
            eingaben[host] = _steuerungseingabe(entry, system, felder, geaendert)
            daten_neu |= CONF_LABEL in geaendert
    if not alle and not eingaben and not haken:
        if not msg["nur_pruefen"]:
            hass.config_entries.async_update_entry(entry, options=optionen)
        return {"folge": SOFORT, "anzahl": 0}
    kuenftig = {**optionen, **{host: e.optionen for host, e in eingaben.items()}}
    _lagersensoren_pruefen(hass, entry, kuenftig, eingaben)
    _listen_setzen(kuenftig, haken)
    ergebnis = folge(hass, entry, kuenftig, daten_neu=daten_neu)
    ergebnis |= _neuladen(ergebnis["folge"], haken)
    if msg["nur_pruefen"]:
        return ergebnis | {"hinweis_tage": _hinweistage(entry, eingaben)}
    if ergebnis["folge"] == ENTFERNT and not msg["bestaetigt"]:
        return ergebnis
    if alle:
        sprache_verteilen(hass, entry, optionen[CONF_SPRACHE])
        gemeinsames_verteilen(hass, entry, optionen)
    steuerungen_uebernehmen(hass, entry, eingaben, optionen)
    _listen_setzen(optionen, haken)
    hass.config_entries.async_update_entry(entry, options=optionen)
    _haken_umsetzen(hass, entry, haken, ergebnis)
    return ergebnis


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/einstellungen/speichern",
        vol.Required("entry_id"): str,
        vol.Optional("alle", default=dict): WERTE,
        vol.Optional("steuerungen", default=dict): {str: WERTE},
        vol.Optional("nur_pruefen", default=False): bool,
        vol.Optional("bestaetigt", default=False): bool,
        vol.Optional("erster_start_erledigt", default=False): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_speichern(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Geänderte Felder prüfen und speichern; ohne Bestätigung löscht das Speichern nichts."""
    texte, vorlagen = await _grundlagen(hass)
    try:
        ergebnis = _speichern(hass, msg, texte, vorlagen, await waehlbare_nutzer(hass))
    except EingabeAbgelehnt as fehler:
        connection.send_error(msg["id"], fehler.schluessel, fehler.stelle)
        return
    connection.send_result(msg["id"], ergebnis)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/einstellungen/gesehen",
        vol.Required("kennungen"): GESEHENLISTE,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_gesehen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Festhalten, welche Einstellungen dieser Benutzer gesehen hat."""
    await einstellungen_als_gesehen(hass, connection.user.id, msg["kennungen"])
    connection.send_result(msg["id"], {"gespeichert": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/einstellungen/ignorieren",
        vol.Required("entry_id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("punkte"): [vol.In(PUNKTE)],
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_ignorieren(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Festhalten, welche Punkte die Karte „HeatNexus vervollständigen“ diesem Benutzer nicht mehr zeigt."""
    kennungen = [merkname(msg["entry_id"], punkt) for punkt in msg["punkte"]]
    await vorschlaege_ignorieren(hass, connection.user.id, kennungen)
    connection.send_result(msg["id"], {"gespeichert": True})


@callback
def async_register_einstellungen(hass: HomeAssistant) -> None:
    """Die Befehle anmelden, einmal je Start."""
    if hass.data.get(f"{DOMAIN}_einstellungen_ws"):
        return
    for befehl in (_ws_lesen, _ws_speichern, _ws_gesehen, _ws_ignorieren, *EINZELWERTE_BEFEHLE):
        websocket_api.async_register_command(hass, befehl)
    hass.data[f"{DOMAIN}_einstellungen_ws"] = True
