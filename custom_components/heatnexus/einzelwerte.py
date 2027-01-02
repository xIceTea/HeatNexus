"""Einzelne Fach- und Herstellerparameter für die Seite „Einstellungen“: Liste, Prüfung einer Adresse, Haken.

Die Liste stammt aus der Herstellerliste und dem Entitätsregister, ohne Anfrage an die Anlage.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
import voluptuous as vol

from . import aufnehmen, ebene_auf_zeit
from .client.ebene_auf_zeit import Sitzung
from .const import (
    CONF_ENABLE_ADVANCED,
    CONF_LEVELS,
    DEFAULT_LEVELS,
    DOMAIN,
    LEVEL_OEM,
    LEVEL_SERVICE,
)
from .erkennungsstand import liest_ein, systems
from .exceptions import EingabeAbgelehnt
from .optionsformular import koordinator
from .registrierung import geraet_suchen
from .stilllegung import im_grundbestand

# Info- und Betreiberebene gehören zum Alltag und stehen nicht zur Wahl.
EBENEN = (LEVEL_SERVICE, LEVEL_OEM)
# So lange wartet ein Haken auf die Anlage; danach gilt: keine Antwort.
PRUEFEN_MAX_S = 30
# Kennung und Art des Felds auf der Seite „Einstellungen“.
EINZELWERTE = "einzelwerte"
ZIEL: dict[str | vol.Marker, Any] = {
    vol.Required("entry_id"): vol.All(str, vol.Length(min=1, max=64)),
    vol.Required("adresse"): vol.All(str, vol.Length(min=1, max=255)),
}


def geladene_steuerung(hass: HomeAssistant, entry_id: str, host: str) -> tuple[ConfigEntry, Any]:
    """Eintrag und Client einer Steuerung, die geladen und fertig eingelesen ist."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise EingabeAbgelehnt("eintrag_unbekannt", entry_id)
    if host not in {system[CONF_HOST] for system in systems(entry)}:
        raise EingabeAbgelehnt("steuerung_unbekannt", host)
    if liest_ein(entry, host):
        raise EingabeAbgelehnt("liest_ein", host)
    client = getattr(koordinator(entry, host), "client", None)
    if entry.state is not ConfigEntryState.LOADED or client is None:
        raise EingabeAbgelehnt("nicht_geladen", host)
    return entry, client


def angebot(client: Any) -> dict[str, list[dict]]:
    """Je Funktion die Service- und Werkswerte der Herstellerliste, die eine Entität bekommen können."""
    je_funktion: dict[str, list[dict]] = {}
    for praefix, funktion in client.funktionen_der_geraete().items():
        sitzung = Sitzung(client, praefix, funktion["fctType"])
        if werte := [
            wert
            for ebene in EBENEN
            for bereich in sitzung.bereiche(ebene)
            for wert in bereich["werte"]
            if sitzung.aufnehmbar(wert["oid"])
        ]:
            je_funktion[praefix] = werte
    return je_funktion


def _waehlbar(client: Any) -> set[str]:
    """Die Adressen der Liste."""
    return {wert["oid"] for werte in angebot(client).values() for wert in werte}


@dataclass(frozen=True)
class Haken:
    """Geprüfte Haken einer Steuerung samt den Tipps ihrer offenen Menüansichten.

    `liste` ist die Liste danach, `neuladen` der Zeitpunkt aus `Lage.neuladen`.
    """

    client: Any
    wahl: dict[str, bool]
    liste: list[str]
    neuladen: str | None


def haken_lesen(hass: HomeAssistant, entry_id: str, host: str, eingabe: dict[str, bool]) -> Haken:
    """Die Haken prüfen; ein Tipp der Menüansicht gilt mit, auf dieselbe Adresse gilt der Haken."""
    _entry, client = geladene_steuerung(hass, entry_id, host)
    waehlbar = _waehlbar(client)
    if fremd := next((oid for oid in eingabe if oid not in waehlbar), None):
        raise EingabeAbgelehnt("wert_unbekannt", fremd)
    wahl = ebene_auf_zeit.vormerkungen(hass, client) | eingabe
    lage = aufnehmen.Lage(hass, entry_id, client)
    danach = lage.liste_danach(wahl)
    if lage.ausgewaehlt(danach, wahl) > aufnehmen.LISTE_MAX:
        raise EingabeAbgelehnt("zu_viele_werte", EINZELWERTE)
    return Haken(client, wahl, danach, lage.neuladen(wahl))


@callback
def haken_anwenden(hass: HomeAssistant, entry_id: str, haken: Haken, laedt_neu: bool) -> None:
    """Die Haken an den Entitäten umsetzen; die Tipps der Menüansicht sind damit erledigt."""
    ebene_auf_zeit.vormerkungen_leeren(hass, haken.client)
    aufnehmen.anwenden(hass, entry_id, haken.client, haken.wahl, laedt_neu)


def _bleibt(angaben: dict, beschreibung: dict | None) -> bool:
    """Ob der Wert ohne „sofort aktivieren“ an bleibt, solange seine Ebene gelesen wird (`ruhende_kennungen`).

    Entfällt die Ebene, bleiben nur Gemerktes und der Grundbestand (`entfallende_entitaeten`).
    """
    if angaben["zustand"] != aufnehmen.AN:
        return angaben["zustand"] == aufnehmen.WARTET
    if angaben["gemerkt"] or angaben["grundbestand"]:
        return True
    # Ab Werk aus und doch an: von Hand eingeschaltet.
    return not (beschreibung or {}).get("enabled_default", False)


def _angaben(client: Any, lage: aufnehmen.Lage, wert: dict, fct_type: int | None, je: dict) -> dict:
    """Eine Zeile der Liste; `je` nennt die Beschreibungen der Erkennung je Kennung."""
    oid = wert["oid"]
    kennung = client._kennung(oid)
    aufnahme = lage.angabe(oid, None)
    vorhanden = True if kennung in je else None
    if vorhanden is None and kennung in client.aufgenommen_geprueft:
        vorhanden = False
    angaben = {
        "oid": oid,
        "name": wert["name"],
        "bereich": wert["bereich"],
        "ebene": wert["ebene"],
        "zustand": aufnahme["zustand"],
        "von_hand_aus": lage.von_hand_aus(oid),
        "gemerkt": lage.gemerkt(oid),
        "grundbestand": im_grundbestand({"oid": oid, "fct_type": fct_type}),
        "vorhanden": vorhanden,
        "kosten": aufnahme["kosten"],
    }
    return {**angaben, "bleibt": _bleibt(angaben, je.get(kennung))}


@callback
def werteliste(hass: HomeAssistant, entry: ConfigEntry, client: Any) -> dict[str, Any]:
    """Die Geräte der Steuerung mit ihren wählbaren Werten, in der Reihenfolge der Herstellerliste."""
    register = dr.async_get(hass)
    lage = aufnehmen.Lage(hass, entry.entry_id, client)
    je_kennung = {d["id"]: d for d in client.devices if d.get("id")}
    funktionen = client.funktionen_der_geraete()
    geraete = []
    for praefix, werte in angebot(client).items():
        funktion = funktionen[praefix]
        geraet = geraet_suchen(register, client._geraetekennung(praefix), entry.entry_id)
        name = (geraet.name_by_user or geraet.name) if geraet is not None else None
        zeilen = [_angaben(client, lage, w, funktion["fctType"], je_kennung) for w in werte]
        geraete.append({"name": name or funktion["name"], "werte": zeilen})
    return {"touch": client.ist_touch, "geraete": geraete}


def ausgesucht(
    hass: HomeAssistant, entry: ConfigEntry, client: Any, je_anlage: Mapping[str, Any]
) -> int | None:
    """Wie viele Werte über den gespeicherten Umfang hinaus an sind oder warten; None ohne wählbare Werte."""
    je_funktion = angebot(client)
    if not je_funktion:
        return None
    lage = aufnehmen.Lage(hass, entry.entry_id, client)
    funktionen = client.funktionen_der_geraete()
    ebenen = (
        je_anlage.get(CONF_LEVELS, DEFAULT_LEVELS) if je_anlage.get(CONF_ENABLE_ADVANCED) else ()
    )

    def zaehlt(wert: dict, fct_type: int | None) -> bool:
        zustand = lage.zustand(wert["oid"])
        return zustand == aufnehmen.WARTET or (
            zustand == aufnehmen.AN
            and wert["ebene"] not in ebenen
            and not im_grundbestand({"oid": wert["oid"], "fct_type": fct_type})
        )

    return sum(
        zaehlt(wert, funktionen[praefix]["fctType"])
        for praefix, werte in je_funktion.items()
        for wert in werte
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/einstellungen/werte", **ZIEL},
)
@websocket_api.require_admin
@callback
def _ws_werte(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die wählbaren Fach- und Herstellerparameter einer Steuerung."""
    try:
        entry, client = geladene_steuerung(hass, msg["entry_id"], msg["adresse"])
    except EingabeAbgelehnt as fehler:
        connection.send_error(msg["id"], fehler.schluessel, fehler.stelle)
        return
    connection.send_result(msg["id"], werteliste(hass, entry, client))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/einstellungen/werte/pruefen",
        **ZIEL,
        vol.Required("oid"): vol.All(str, vol.Length(min=1, max=64)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_pruefen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Ob die Anlage einen Wert der Liste führt; `None` heißt: keine Antwort."""
    oid = msg["oid"]
    try:
        _entry, client = geladene_steuerung(hass, msg["entry_id"], msg["adresse"])
        if oid not in _waehlbar(client):
            raise EingabeAbgelehnt("wert_unbekannt", oid)
    except EingabeAbgelehnt as fehler:
        connection.send_error(msg["id"], fehler.schluessel, fehler.stelle)
        return
    try:
        async with asyncio.timeout(PRUEFEN_MAX_S):
            vorhanden = await client.adresse_pruefen(oid)
    except TimeoutError:
        vorhanden = None
    connection.send_result(msg["id"], {"vorhanden": vorhanden})


BEFEHLE = (_ws_werte, _ws_pruefen)
