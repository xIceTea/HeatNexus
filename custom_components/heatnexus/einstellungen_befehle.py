"""WebSocket-Befehle der Seite „Einstellungen“: lesen und speichern, beide nur für Administratoren.

Gespeichert wird über denselben Weg wie im Options-Dialog. Ein Passwort steht in keiner Antwort.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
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
from .client.lon_fehler import LON_FASSUNG_FREMD
from .client.lonbridge import Abgewiesen, Bridge
from .client.transport import anzeigeadresse, hinter_bridge, port_von
from .const import (
    ALL_LEVELS,
    BEKANNTE_BENUTZER,
    CONF_AUFGENOMMEN,
    CONF_COMFORT_DAUER,
    CONF_COMFORT_TEMP,
    CONF_ECO_DAUER,
    CONF_ECO_TEMP,
    CONF_ENABLE_ADVANCED,
    CONF_ERSTER_START,
    CONF_LABEL,
    CONF_LEVELS,
    CONF_SPRACHE,
    CONF_STOERUNG_ZURUECKSETZEN,
    CONF_WRITABLE_ADVANCED,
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
from .einstellungen_neu import einlesestand, erster_start, neue_kennzeichnen, update_entitaet
from .einstellungen_quellen import quellen_angaben, quellentexte_laden
from .einstellungen_vorschlaege import PUNKTE, merkname, vorschlaege
from .einzelwerte import BEFEHLE as EINZELWERTE_BEFEHLE
from .einzelwerte import EINZELWERTE, Haken, geladene_steuerung, haken_anwenden, haken_lesen
from .entity import steuerung_kennung
from .erkennungsstand import laufzeitdaten, liest_ein, systems
from .exceptions import CannotConnect, EingabeAbgelehnt
from .hinweise import hinweis_kennung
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

# So beginnt der Name, unter dem sich jede LON-Bridge im Heimnetz meldet.
NAME_LON_BRIDGE = "heatnexus-lon-"
# So lange wartet die Karte auf eine Bridge: länger als der Aufbau der Verbindung, kürzer als eine Gerätesuche.
LON_WARTEN_S = 15
LON_ABFRAGE = f"{DOMAIN}_lon_stand"
# Welchen Zustand des Senders der Reparaturhinweis zu einer stummen Bridge nennt.
SENDER_JE_HINWEIS = {
    "lon_sender_aus": "off",
    "lon_sender_wartet": "listening",
    "lon_bus_still": "silent",
    "lon_bus_andere_rate": "rate",
    "lon_nummer_belegt": "taken",
    "lon_sender_stoerung": "fault",
    "lon_keine_geraete": "no_devices",
    LON_FASSUNG_FREMD: "version",
}
# Diese Felder betreffen das Verstellen; über die LON-Bridge liest HeatNexus nur.
VERSTELLEN_JE_EINTRAG = {CONF_WRITABLE_ADVANCED, CONF_STOERUNG_ZURUECKSETZEN}
# Eco und Comfort gelten für alle Einträge gemeinsam.
VERSTELLEN_GEMEINSAM = {CONF_ECO_TEMP, CONF_ECO_DAUER, CONF_COMFORT_TEMP, CONF_COMFORT_DAUER}


def _nur_lesbar(entry: ConfigEntry) -> bool:
    """Ob HeatNexus an keiner Steuerung des Eintrags etwas verstellen kann."""
    return all(hinter_bridge(system) for system in systems(entry))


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
        "lon_bridge": hinter_bridge(system),
        "kurz": kurzwerte_steuerung(entry, host, anzeigeadresse(host, port_von(system)), felder),
        "felder": [
            feld.angaben
            for kennung, feld in felder.items()
            if not (hinter_bridge(system) and kennung in VERSTELLEN_JE_EINTRAG)
        ],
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
    vorhandene = hass.config_entries.async_entries(DOMAIN, include_disabled=False)
    gemeinsam_ohne = VERSTELLEN_GEMEINSAM if all(map(_nur_lesbar, vorhandene)) else set()
    for entry in vorhandene:
        felder = allgemeine_felder(hass, entry, vorlagen, texte, nutzer)
        if preis := felder.get(pelletpreis_felder.CONF_ENTITAET):
            grund = await grund_ohne_vergleich(hass, entry.options or {})
            preis.angaben["stand"] = pelletpreis_felder.stand(hass, grund)
        ohne = gemeinsam_ohne | (VERSTELLEN_JE_EINTRAG if _nur_lesbar(entry) else set())
        alle = [feld.angaben for kennung, feld in felder.items() if kennung not in ohne]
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
                "einlesen": einlesestand(entry),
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


async def _sender_lesen(bridge: Bridge) -> dict:
    """Was die Bridge selbst sagt; hält eine Gerätesuche die Leitung besetzt, bleibt der Sender offen."""
    sender = None
    try:
        async with asyncio.timeout(LON_WARTEN_S):
            sender = (await bridge.zustand()).get("sender")
    except Abgewiesen:
        sender = "password"
    except TimeoutError:
        if bridge.fassung is None:
            return {"erreichbar": False}
    except CannotConnect as fehler:
        if fehler.translation_key != LON_FASSUNG_FREMD:
            return {"erreichbar": False}
        sender = "version"
    return {"erreichbar": True, "firmware": bridge.fassung, "sender": sender}


def _leitung(hass: HomeAssistant, entry: ConfigEntry, host: str) -> str | None:
    """Wer mit der Bridge spricht: der geladene Eintrag, niemand oder (`None`) gerade ein anderer.

    Eine neue Anmeldung verdrängt dort die alte. Die Bitte um ein neues Passwort bleibt offen,
    bis jemand antwortet, und spricht bis dahin nicht.
    """
    geladen = entry.state is ConfigEntryState.LOADED
    if geladen and (steuerung := koordinator(entry, host)):
        return "eintrag" if getattr(steuerung.client, "bridge", None) else None
    ablauf = any(
        a["context"].get("entry_id") == entry.entry_id and a["context"]["source"] != SOURCE_REAUTH
        for a in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    )
    ruht = entry.state in (ConfigEntryState.SETUP_RETRY, ConfigEntryState.SETUP_ERROR)
    return "frei" if ruht and not ablauf else None


def _hinweis(hass: HomeAssistant, entry: ConfigEntry, host: str) -> str | None:
    """Der Text des offenen Reparaturhinweises „nicht erreichbar“ dieser Steuerung."""
    kennung = hinweis_kennung("nicht_erreichbar", host, entry.entry_id)
    meldung = ir.async_get(hass).async_get_issue(DOMAIN, kennung)
    return meldung.translation_key if meldung else None


def _stand_ohne_frage(hass: HomeAssistant, entry: ConfigEntry, host: str) -> dict:
    """Was über eine Bridge bekannt ist, mit der gerade ein anderer spricht.

    Lädt ein Eintrag ohne diese Steuerung, fragt er sie im Hintergrund weiter. Das Menü
    verdrängte solche Versuche und nennt deshalb den Grund, den sie hinterlassen haben.
    """
    if entry.state is ConfigEntryState.LOADED and koordinator(entry, host) is None:
        da = {"erreichbar": True, "zustand": "nicht_verbunden"}
        if host in ((laufzeitdaten(entry) or {}).get("abgewiesen") or ()):
            return {**da, "sender": "password"}
        if hinweis := _hinweis(hass, entry, host):
            sender = SENDER_JE_HINWEIS.get(hinweis)
            return {**da, "sender": sender} if sender else {"erreichbar": False}
    # Beim Laden, Entladen und Einrichten dauert es nicht lange.
    return {"erreichbar": True, "zustand": "liest_ein"}


async def _bridge_stand(hass: HomeAssistant, entry: ConfigEntry, system: Mapping) -> dict:
    """Stand einer LON-Bridge, auch solange die Anlage dahinter nicht geladen ist."""
    host = system[CONF_HOST]
    leitung = _leitung(hass, entry, host)
    if leitung == "eintrag":
        stand = await _sender_lesen(koordinator(entry, host).client.bridge)
    elif leitung == "frei":
        bridge = Bridge(host, port_von(system), system.get(CONF_PASSWORD) or "")
        try:
            stand = await _sender_lesen(bridge)
        finally:
            await bridge.schliessen()
    else:
        return _stand_ohne_frage(hass, entry, host)
    if _leitung(hass, entry, host) != leitung:
        return _stand_ohne_frage(hass, entry, host)
    if not stand["erreichbar"]:
        return stand
    stand["zustand"] = _zustand(entry, host)
    if stand["sender"] == "on" and _hinweis(hass, entry, host) == "lon_keine_geraete":
        stand["sender"] = "no_devices"
    if leitung == "eintrag":
        stand["neu"] = _neue_firmware(hass, steuerung_kennung(koordinator(entry, host)))
    return stand


def _neue_firmware(hass: HomeAssistant, kennung: str) -> str | None:
    """Die Fassung, die die Update-Entität der Bridge anbietet."""
    entitaet = er.async_get(hass).async_get_entity_id("update", DOMAIN, f"{kennung}-firmware")
    update = hass.states.get(entitaet) if entitaet else None
    return update.attributes.get("latest_version") if update and update.state == "on" else None


async def _lon_bridges(hass: HomeAssistant) -> dict[str, dict]:
    """Je gekoppelter LON-Bridge ihr Stand."""
    fragen = {
        system[CONF_HOST]: _bridge_stand(hass, entry, system)
        for entry in hass.config_entries.async_entries(DOMAIN, include_disabled=False)
        for system in systems(entry)
        if hinter_bridge(system)
    }
    return dict(zip(fragen, await asyncio.gather(*fragen.values()), strict=True))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/lon_stand"})
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_lon_stand(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Der Stand jeder LON-Bridge und die Namen der gefundenen, die noch niemand gekoppelt hat."""
    funde = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    namen = {str(fund["context"].get("unique_id") or "") for fund in funde}
    # Zwei offene Menüs fragen gemeinsam, sonst verdrängten sie einander.
    abfrage = hass.data.get(LON_ABFRAGE)
    if abfrage is None or abfrage.done():
        abfrage = hass.data[LON_ABFRAGE] = hass.async_create_background_task(
            _lon_bridges(hass), LON_ABFRAGE
        )
    connection.send_result(
        msg["id"],
        {
            "bridges": await asyncio.shield(abfrage),
            "gefunden": sorted(name for name in namen if name.startswith(NAME_LON_BRIDGE)),
        },
    )


@callback
def async_register_einstellungen(hass: HomeAssistant) -> None:
    """Die Befehle anmelden, einmal je Start."""
    if hass.data.get(f"{DOMAIN}_einstellungen_ws"):
        return
    befehle = (_ws_lesen, _ws_speichern, _ws_gesehen, _ws_ignorieren, _ws_lon_stand)
    for befehl in (*befehle, *EINZELWERTE_BEFEHLE):
        websocket_api.async_register_command(hass, befehl)
    hass.data[f"{DOMAIN}_einstellungen_ws"] = True
