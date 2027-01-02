"""WebSocket-Befehl des Reiters „Befund“: der Stand je Anlage, die der Benutzer sehen darf."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
import logging
from statistics import mean
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .. import hybridpreis, strompreis, strompreis_stand
from ..automatik.verwaltung import verwaltung_holen
from ..const import DOMAIN
from ..geraete.quittung import aschetonne, pflegeauswahl, pflegetaste
from ..rechte import darf_lesen
from ..registrierung import geraetename
from . import (
    aenderungen,
    entitaetskennung,
    haus,
    heizkostenlauf,
    meldungszahl,
    pelletpreislauf,
    pflege,
    pflegelauf,
    quellenziele,
    waermepumpelauf,
    zufuehrung,
)
from .laufzeit import QUELLE, Sammler, befund_holen, quelle_entitaet, unique_id

_LOGGER = logging.getLogger(__name__)

NACHT_EINTRAEGE = 8
# Abschnitte, die ein Gerät der Geräteliste beschreiben; der Kessel heißt wie die Anlage.
GERAETEABSCHNITTE = ("haus", "heizkreis", "pflege", "abgas", "brennstoff", "waermepumpe")


async def _aussen_nacht(hass: HomeAssistant, wetter: str | None) -> float | None:
    """Mittel der Vorhersage über die nächsten acht Stunden; ohne Wetter nichts."""
    if not wetter:
        return None
    vorhersage = await verwaltung_holen(hass).prognose(wetter, "hourly") or []
    werte = [
        e["temperature"] for e in vorhersage[:NACHT_EINTRAEGE] if e.get("temperature") is not None
    ]
    return round(mean(werte), 1) if werte else None


def _darf(hass: HomeAssistant, user: Any, sammler: Sammler) -> bool:
    """Wer die Klima-Entität eines Heizkreises der Anlage lesen darf, sieht ihren Befund."""
    if user is None or user.is_admin:
        return True
    register = er.async_get(hass)
    for b in sammler.kreise():
        klima = register.async_get_entity_id("climate", DOMAIN, b.get("id", ""))
        if klima and darf_lesen(user, klima):
            return True
    return False


async def _nacht_einsetzen(
    hass: HomeAssistant, stand: dict[str, Any], vorhersagen: dict[str | None, float | None]
) -> None:
    """Die Nacht ohne Heizung braucht die Wettervorhersage; je Wetter-Entität einmal gelesen."""
    for abschnitt in stand["abschnitte"]:
        if abschnitt["art"] != "haus":
            continue
        wetter = (verwaltung_holen(hass).konfig(abschnitt["kennung"]) or {}).get("wetter")
        if wetter not in vorhersagen:
            vorhersagen[wetter] = await _aussen_nacht(hass, wetter)
        aussen = vorhersagen[wetter]
        for befund in abschnitt["befunde"]:
            if befund["art"] == "waermespeicher" and befund["wert"]:
                raum = befund["angaben"].get("raum")
                befund["angaben"]["nacht"] = haus.nacht(befund["wert"], raum, aussen)


def _taste(register: er.EntityRegistry, kennung: str | None, bereich: str = "button") -> str | None:
    """Die Taste zu einer Kennung; eine abgeschaltete zählt nicht, ihr Druck ginge verloren."""
    entity_id = register.async_get_entity_id(bereich, DOMAIN, kennung) if kennung else None
    eintrag = register.async_get(entity_id) if entity_id else None
    return entity_id if eintrag and eintrag.disabled_by is None else None


def _zaehlertaste(register: er.EntityRegistry, device_id: str, pflege_art: str) -> str | None:
    """Womit sich der Zähler dieser Pflege am Kessel zurücksetzen lässt."""
    tonne = register.async_get_entity_id("switch", DOMAIN, aschetonne(device_id))
    if pflege_art == "asche" and tonne:
        return None
    return _taste(register, pflegetaste(device_id, pflege_art)) or _taste(
        register, pflegeauswahl(device_id, pflege_art), "select"
    )


def _eingabe(register: er.EntityRegistry, device_id: str, art: str) -> dict[str, str | None] | None:
    """Was die Karte nachtragen lässt: Datum der letzten Pflege oder den Vorrat im Lager."""
    if art == "brennstoff":
        vorrat = register.async_get_entity_id("number", DOMAIN, entitaetskennung.vorrat(device_id))
        return {"art": "vorrat", "entity": vorrat} if vorrat else None
    if art.startswith("pflege_"):
        pflegen = [art.removeprefix("pflege_")]
    elif art == "abgas":
        pflegen = ["hauptreinigung", "jahresreinigung"]
    elif art == "arbeitszahl":
        pflegen = ["verdampfer"]
    else:
        return None
    for pflege_art in pflegen:
        kennung = (
            f"{device_id}-verdampfer-zuletzt"
            if pflege_art == "verdampfer"
            else entitaetskennung.pflege_teil(device_id, pflege_art, "zuletzt")
        )
        if datum := register.async_get_entity_id("date", DOMAIN, kennung):
            eingabe: dict[str, str | None] = {"art": "datum", "entity": datum, "pflege": pflege_art}
            # Nach gezählter Laufzeit setzt die Karte auch den Rest und bucht die Erledigung.
            basis = kennung.removesuffix("-zuletzt")
            erledigt = _taste(register, f"{basis}-erledigt")
            if rest := register.async_get_entity_id("number", DOMAIN, f"{basis}-rest"):
                eingabe |= {"rest": rest, "erledigt": erledigt}
            elif art.startswith("pflege_") and erledigt:
                eingabe["erledigt"] = erledigt
            elif art.startswith("pflege_") and (
                taste := _zaehlertaste(register, device_id, pflege_art)
            ):
                eingabe["zuruecksetzen"] = taste
            return eingabe
    return None


def _entitaeten_einsetzen(hass: HomeAssistant, sammler: Sammler, stand: dict[str, Any]) -> None:
    """Je Befund die Entität des Sensors; die Seite öffnet darüber den Verlauf."""
    register = er.async_get(hass)
    geraete = {kennung: device_id for kennung, device_id, _ in sammler.geraete()}
    coordinator = getattr(sammler, "coordinator", None)
    quellen = {z.device_id for z in quellenziele.quellen(coordinator)}
    nur_lesend = getattr(getattr(coordinator, "client", None), "nur_lesend", False) is True
    for abschnitt in stand["abschnitte"]:
        # Pflege und Wärmequellen tragen das Gerät selbst als Kennung.
        eigen = abschnitt["art"] == "pflege" or abschnitt["kennung"] in quellen
        device_id = abschnitt["kennung"] if eigen else geraete.get(abschnitt["kennung"])
        # Abschnitte je Gerät heißen wie das Gerät in Home Assistant, auch nach dem Umbenennen.
        if device_id and abschnitt["art"] in GERAETEABSCHNITTE:
            abschnitt["titel"] = geraetename(
                hass, device_id, sammler.entry.entry_id, abschnitt["titel"]
            )
        for befund in abschnitt["befunde"]:
            kennung = (
                pflege.befund_kennung(device_id, befund["art"])
                or unique_id(device_id, befund["art"])
                if device_id
                else ""
            )
            befund["entity"] = register.async_get_entity_id("sensor", DOMAIN, kennung)
            eingabe = _eingabe(register, device_id, befund["art"]) if device_id else None
            if eingabe and nur_lesend:
                # Die Taste schreibt an den Kessel; Datum und „Erledigt“ bleiben in Home Assistant.
                eingabe.pop("zuruecksetzen", None)
            befund["eingabe"] = eingabe
            adresse = QUELLE.get(befund["art"])
            befund["quelle"] = (
                quelle_entitaet(register, device_id, adresse) if adresse and device_id else None
            )


def _aenderungen_einsetzen(hass: HomeAssistant, sammler: Sammler, stand: dict[str, Any]) -> None:
    """Die Liste „An der Anlage geändert“ und je Kessel die Tage eines Softwarewechsels."""
    archiv = sammler.archiv
    stand["aenderungen"] = aenderungen.liste(
        hass, sammler.entry, sammler.coordinator, archiv, dt_util.now().date()
    )
    for abschnitt in stand["abschnitte"]:
        for befund in abschnitt["befunde"]:
            if befund["art"] == "laufzeit":
                tage = aenderungen.softwaretage(archiv, abschnitt["kennung"])
                befund["angaben"] = (befund.get("angaben") or {}) | {"software": tage}


def _wartung_einsetzen(hass: HomeAssistant, sammler: Sammler, stand: dict[str, Any]) -> None:
    """Für den Reiter „Wartung“: die Zahl der Störungen und eine zu lange Sperrzeit der Zuführung."""
    c, entry_id = sammler.coordinator, sammler.entry.entry_id
    stand["meldungen"] = meldungszahl.liste(c, sammler.archiv, dt_util.now().date())
    stand["zufuehrung"] = zufuehrung.hinweise(c)
    for hinweis in stand["zufuehrung"]:
        geraet = hinweis["geraet"]
        rueckfall = pflegelauf.geraetename(c, geraet)
        hinweis["geraet"] = geraetename(hass, geraet, entry_id, rueckfall)


def _strom_einsetzen(hass: HomeAssistant, sammler: Sammler, stand: dict[str, Any]) -> None:
    """Der Abschnitt „Strom“ mit Preis und Heizkosten; ohne eingetragenen Strompreis fehlt er."""
    optionen: Mapping[str, Any] = sammler.entry.options or {}
    c = sammler.coordinator
    if not strompreis.eingetragen(optionen) or strompreis_stand.anlage_von(c) is None:
        return
    preis = strompreis_stand.stand(hass, optionen, c, sammler.archiv.wp_tage, dt_util.utcnow())
    if preis is not None:
        preis["uebergabe"] = hybridpreis.stand(sammler.entry, getattr(c, "host", ""))
    mit_zaehler = sammler.stromzaehler() is not None
    kosten = heizkostenlauf.befund(c, sammler.archiv, mit_zaehler, dt_util.now().date())
    befunde = [strompreis_stand.befund(preis)] if preis is not None else []
    if befunde := befunde + ([kosten] if kosten is not None else []):
        stand["abschnitte"].append(strompreis_stand.abschnitt(befunde))


def _pflege_einsetzen(hass: HomeAssistant, sammler: Sammler, stand: dict[str, Any]) -> None:
    """Die Wartung der Wärmepumpe."""
    stand["abschnitte"] += waermepumpelauf.pflegeabschnitte(sammler.coordinator, sammler.archiv)


_TEILE = (
    _pflege_einsetzen,
    _strom_einsetzen,
    _entitaeten_einsetzen,
    _aenderungen_einsetzen,
    _wartung_einsetzen,
)


@contextmanager
def _einzeln(sammler: Sammler, teil: str) -> Iterator[None]:
    """Ein gescheiterter Teil fehlt in der Antwort; die übrigen kommen trotzdem an."""
    try:
        yield
    except Exception:
        _LOGGER.exception("Auswertung von %s: %s gescheitert", sammler.entry.title, teil)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/befund"})
@websocket_api.async_response
async def _ws_befund(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    anlagen = {}
    vorhersagen: dict[str | None, float | None] = {}
    for anlage_id, sammler in list(befund_holen(hass).sammler.items()):
        if not _darf(hass, connection.user, sammler):
            continue
        try:
            stand = sammler.stand()
        except Exception:
            _LOGGER.exception("Auswertung von %s nicht lesbar", sammler.entry.title)
            continue
        for teil in _TEILE:
            with _einzeln(sammler, teil.__name__):
                teil(hass, sammler, stand)
        with _einzeln(sammler, "_nacht_einsetzen"):
            await _nacht_einsetzen(hass, stand, vorhersagen)
        with _einzeln(sammler, "pelletpreis"):
            await pelletpreislauf.einsetzen(hass, sammler, stand)
        anlagen[anlage_id] = stand
    connection.send_result(msg["id"], {"anlagen": anlagen})


@callback
def async_register_befund(hass: HomeAssistant) -> None:
    """Den Befehl anmelden – einmal je Start."""
    if hass.data.get(f"{DOMAIN}_befund_ws"):
        return
    websocket_api.async_register_command(hass, _ws_befund)
    hass.data[f"{DOMAIN}_befund_ws"] = True
