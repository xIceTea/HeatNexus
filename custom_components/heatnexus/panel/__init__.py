"""Eigene Oberfläche für die Heizung.

Meldet einen eigenen Eintrag in der Seitenleiste an, hinter dem eine
Anlagenübersicht steht: Kennwerte, Schaubild, Heizkreise, Warmwasser,
Störungen, Verlauf und Schnellzugriff – in einer Anordnung, die sich mit
Lovelace-Karten nicht bauen lässt.

**Die Aufteilung entsteht hier, nicht im Browser.** Python sucht die
Entitäten zusammen und legt sie als fertige Struktur ab; die Datei im Browser
stellt sie nur dar und holt sich die aktuellen Werte aus ``hass.states``.
Damit bleibt die gesamte Gerätekenntnis an einer Stelle, und im Browser liegt
nichts, was bei einer neuen Anlage angepasst werden müsste.

Die Struktur wird **beim Öffnen** über ``heatnexus/panel_daten`` geholt, nicht
nur beim Einrichten mitgegeben. Beim Einrichten ist die Anlage erst zur Hälfte
eingelesen: Der Vollabzug läuft im Hintergrund weiter, und die Werte der
zuerst angelegten Entitäten stehen teils noch aus. Eine damals berechnete
Aufteilung bliebe für immer halb leer – genau daran fehlten Kennwerte,
Systemstatus, Warmwasser, Schaubild und Verlauf. Die Konfiguration des Panels
trägt keine Anlagendaten: Sie geht an jeden Benutzer, ohne Rechteprüfung.
"""

from __future__ import annotations

import contextlib
import logging
from typing import Any

from homeassistant.components import frontend, websocket_api
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
import voluptuous as vol

from .. import abruflage
from ..anordnung import async_register_anordnung
from ..auslieferung import async_dateien_ausliefern, async_fassung
from ..automatik.verwaltung import system_unique_id
from ..automatik.verwaltung import unique_id as automatik_kennung
from ..automatik.websocket import async_register_automatik
from ..befund.nachtraege import async_register_nachtraege
from ..befund.websocket import async_register_befund
from ..bezeichnung import async_register_bezeichnung
from ..const import (
    COMFORT_TEMP_STANDARD,
    CONF_COMFORT_DAUER,
    CONF_COMFORT_TEMP,
    CONF_ECO_DAUER,
    CONF_ECO_TEMP,
    CONF_HILFE,
    CONF_MARKEN,
    CONF_MARKEN_STATUS,
    CONF_SYSTEMS,
    DOMAIN,
    ECO_TEMP_STANDARD,
    PANEL_TITEL,
    PANEL_URL,
    UEBERSTEUERUNG_DAUER_STANDARD,
    panel_element,
    panel_js_pfad,
)
from ..dashboard.anlagen import (
    anlage_in_sprache,
    anlagen_lesen,
    gewaehlte_aussentemperatur,
    woerterbuch_der_anlage,
)
from ..ebene_auf_zeit import async_register_ebene_auf_zeit, oeffnungen_heute
from ..einstellungen_befehle import async_register_einstellungen
from ..entity import steuerung_kennung
from ..formulare import uebersteuerung_gespeichert
from ..loeschrecht import darf_loeschen
from ..rechte import darf_stellen
from ..registrierung import geraet_suchen
from ..sparbestand import fuer_das_panel
from ..sparbestand_befehle import async_register_sparbestand
from ..texte import uebersetze_baum, woerterbuch
from . import marken as markenmodul
from .daten import anlage_daten
from .hilfe import hilfe
from .regelung import abschliessen
from .suche import erster

# Was von außen benutzt wird. `anlage_daten` und `erster` stehen mit in der
# Liste, weil die Tests die Aufteilung direkt prüfen – sie ist der Vertrag
# zwischen Integration und Browser und gehört geprüft, nicht bloß benutzt.
__all__ = [
    "anlage_daten",
    "async_remove_panel",
    "async_setup_panel",
    "erster",
    "hilfe",
    "panel_daten",
]

_LOGGER = logging.getLogger(__name__)


def _uebersteuerung(hass: HomeAssistant) -> dict[str, dict[str, float]]:
    """Die eingestellten Werte für Eco und Comfort.

    Sie gelten für alle Heizkreise: Die Anlage kennt je Kreis nur *einen*
    Übersteuerungswert, zwei getrennte Vorgaben je Kreis hätten dort nichts,
    worin sie stehen könnten.
    """
    optionen: dict[str, Any] = {}
    for eigene in _optionen(hass):
        optionen = {**uebersteuerung_gespeichert(eigene), **optionen}
    return {
        "eco": {
            "temperatur": float(optionen.get(CONF_ECO_TEMP, ECO_TEMP_STANDARD)),
            "dauer": float(optionen.get(CONF_ECO_DAUER, UEBERSTEUERUNG_DAUER_STANDARD)),
        },
        "comfort": {
            "temperatur": float(optionen.get(CONF_COMFORT_TEMP, COMFORT_TEMP_STANDARD)),
            "dauer": float(optionen.get(CONF_COMFORT_DAUER, UEBERSTEUERUNG_DAUER_STANDARD)),
        },
    }


def _optionen(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Die Optionen jedes Eintrags dieser Integration, in ihrer Reihenfolge."""
    return [dict(eintrag.options or {}) for eintrag in hass.config_entries.async_entries(DOMAIN)]


def _hilfe_gewuenscht(hass: HomeAssistant) -> bool:
    """Ob die Erklärungen angezeigt werden sollen (Standard: ja)."""
    for optionen in _optionen(hass):
        if CONF_HILFE in optionen:
            return bool(optionen[CONF_HILFE])
    return True


def _marken_je_anlage(
    hass: HomeAssistant, benutzer: Any = None
) -> dict[str, tuple[list[dict], list[dict]]]:
    """Karten und Statuszeilen aus den Labels, je Anlage.

    Die Auswahl steht in den Optionen der Anlage; ein Label, das dem
    Systemstatus zugeordnet ist, wird keine eigene Karte.
    """
    geraete = dr.async_get(hass)
    je_anlage: dict[str, tuple[list[dict], list[dict]]] = {}
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        daten = getattr(eintrag, "runtime_data", None) or {}
        for host, coordinator in (daten.get("coordinators") or {}).items():
            optionen = (eintrag.options or {}).get(host) or {}
            gewaehlt = optionen.get(CONF_MARKEN) or []
            if not gewaehlt:
                continue
            geraet = geraet_suchen(geraete, steuerung_kennung(coordinator), eintrag.entry_id)
            if geraet is None:
                continue
            im_status = set(optionen.get(CONF_MARKEN_STATUS) or [])
            je_anlage[geraet.id] = (
                markenmodul.karten(hass, [k for k in gewaehlt if k not in im_status], benutzer),
                markenmodul.zeilen(hass, [k for k in gewaehlt if k in im_status], benutzer),
            )
    return je_anlage


def _abruf_je_anlage(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Lage des Abrufs je Steuerung, für den Reiter „Wartung“; dazu Eintrag und Anlage im Optionsmenü."""
    geraete = dr.async_get(hass)
    je_anlage: dict[str, dict[str, Any]] = {}
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        daten = getattr(eintrag, "runtime_data", None) or {}
        hosts = [s.get(CONF_HOST) for s in (eintrag.data or {}).get(CONF_SYSTEMS, [])]
        for host, coordinator in (daten.get("coordinators") or {}).items():
            geraet = geraet_suchen(geraete, steuerung_kennung(coordinator), eintrag.entry_id)
            if geraet is None or host not in hosts:
                continue
            lage = abruflage.lage(coordinator)
            schritt = f"anlage_{hosts.index(host)}"
            lage["optionen"] = {"eintrag": eintrag.entry_id, "schritt": schritt}
            # Die Wahl rechnet `heatnexus/sparbestand` nach dieser Geräte-ID durch.
            lage["geraet"] = geraet.id
            lage["sparbestand"] = fuer_das_panel(eintrag, host, coordinator.client.geraeteinfo)
            lage["menueansicht_heute"] = oeffnungen_heute(
                hass, eintrag.entry_id, coordinator.client.host
            )
            lage["nur_lesend"] = getattr(coordinator.client, "nur_lesend", False)
            lage["korrektur_stellbar"] = getattr(coordinator.client, "schreiben_erlaubt", False)
            lage["bridge_seite"] = geraet.configuration_url if lage["nur_lesend"] else None
            lage["liest_ein"] = host in (daten.get("einlesen_offen") or ()) and host in (
                daten.get("ersteinlesen") or ()
            )
            je_anlage[geraet.id] = lage
    return je_anlage


def _abruf_zuordnen(lage: dict[str, Any] | None, anlage: dict[str, Any]) -> dict[str, Any] | None:
    """Jedem Gerät der Abfragen seinen Namen aus der Anlage geben; Nebenanfragen ohne Gerät."""
    if lage is None:
        return None
    namen = {teil.get("kennung"): teil["name"] for teil in anlage["teile"]}
    for zeile in lage["je_geraet"]:
        zeile["name"] = namen.get(zeile["geraet"])
    return lage


def _ohne_hilfe(anlage: dict[str, Any]) -> None:
    """Die Erklärungen aus den Nutzdaten einer Anlage nehmen."""
    anlage["hilfe"] = {}
    for bereich in ("schnellzugriff", "zeitprogramme"):
        for eintrag in anlage.get(bereich) or []:
            eintrag.pop("hilfe", None)
    steuerung = anlage.get("steuerung") or {}
    for eintrag in steuerung.get("kessel") or []:
        eintrag.pop("hilfe", None)
    for kreis in steuerung.get("heizkreise") or []:
        kreis.pop("betriebswahl_hilfe", None)
        kreis.pop("dauerhaft_hilfe", None)
    for puffer in steuerung.get("puffer") or []:
        puffer.pop("betriebswahl_hilfe", None)
    for pumpe in steuerung.get("waermepumpen") or []:
        pumpe.pop("silentmode_hilfe", None)
    for lagerraum in (steuerung.get("lagerraum"), *(steuerung.get("lagerraum_weitere") or [])):
        (lagerraum or {}).pop("hilfe", None)
    for wasser in (steuerung.get("warmwasser"), *(steuerung.get("warmwasser_weitere") or [])):
        if wasser:
            wasser.pop("betriebswahl_hilfe", None)
            (wasser.get("taste") or {}).pop("hilfe", None)


def _eingeschaltet(register: er.EntityRegistry, domaene: str, kennung: str) -> str | None:
    """Die Entität zur Kennung; abgeschaltet hat sie keinen Zustand, und die Zeile zeigte einen falschen."""
    entity_id = register.async_get_entity_id(domaene, DOMAIN, kennung)
    eintrag = register.async_get(entity_id) if entity_id else None
    return entity_id if eintrag and eintrag.disabled_by is None else None


def _automatik_kennung(hass: HomeAssistant, geraet_id: str, art: str, domaene: str) -> str | None:
    """Die Entität der Automatik eines Heizkreises; sie hängt an seiner HeatNexus-Kennung, nicht an der Geräte-ID."""
    geraet = dr.async_get(hass).async_get(geraet_id)
    register = er.async_get(hass)
    for bereich, wert in geraet.identifiers if geraet else ():
        if bereich == DOMAIN and (
            entity_id := _eingeschaltet(register, domaene, automatik_kennung(wert, art))
        ):
            return entity_id
    return None


def _automatik_zuordnen(
    hass: HomeAssistant, anlage: dict[str, Any], nutzdaten: dict[str, Any]
) -> None:
    """Heizkreise und Regelung erfahren Zustand, Empfehlung und Tasten der Automatik, falls eingerichtet."""
    kreise = nutzdaten.get("heizkreise") or []
    for kreis in kreise:
        geraet = kreis.pop("geraet")
        kreis["automatik"] = _automatik_kennung(hass, geraet, "zustand", "sensor")
        kreis["automatik_empfehlung"] = _automatik_kennung(hass, geraet, "empfehlung", "sensor")
        kreis["automatik_tasten"] = {
            art: _automatik_kennung(hass, geraet, f"empfehlung_{art}", "button")
            for art in ("uebernehmen", "verwerfen")
        }
    # Die Automatik gilt je Eintrag; eine Steuerung ohne Kreis unter Automatik zeigt sie nicht.
    eintrag = anlage.get("eintrag")
    automatik = (
        eintrag
        and any(kreis["automatik"] for kreis in kreise)
        and _eingeschaltet(er.async_get(hass), "sensor", system_unique_id(eintrag, "status"))
    )
    nutzdaten["regelung"] = abschliessen(nutzdaten.get("regelung"), automatik or None)


def _nur_lesen_eintragen(nutzdaten: dict[str, Any], lage: dict[str, Any] | None) -> None:
    """Hinter einer LON-Bridge lässt sich höchstens der Korrekturwert stellen; was nur dem Verstellen dient, entfällt."""
    nutzdaten["nur_lesend"] = bool(lage and lage["nur_lesend"])
    if nutzdaten["nur_lesend"]:
        nutzdaten["bridge_seite"] = lage["bridge_seite"]
        nutzdaten["korrektur_stellbar"] = lage["korrektur_stellbar"]
        nutzdaten["schnellzugriff"] = nutzdaten["schnellzugriff_ruhend"] = []
        steuerung = nutzdaten["steuerung"]
        steuerung |= {"lagerraum": None, "lagerraum_weitere": []}
        steuerung["kessel"] = [k for k in steuerung["kessel"] if k["schluessel"] == "fuel_selected"]
        nutzdaten["wartung"]["tasten"] = []
        for zeilen in nutzdaten["wartung"].values():
            for zeile in zeilen if isinstance(zeilen, list) else ():
                zeile.pop("nachtrag", None)
        for programm in nutzdaten["zeitprogramme"]:
            programm["nur_lesend"] = True


def _rechte_eintragen(benutzer: Any, nutzdaten: dict[str, Any]) -> None:
    """Bedienungen der Übersicht sperren, die dieser Benutzer nicht steuern darf."""
    if benutzer is None:
        return
    steuerung = nutzdaten.get("steuerung") or {}
    speicher = (steuerung.get("warmwasser"), *(steuerung.get("warmwasser_weitere") or ()))
    tasten = [s["taste"] for s in speicher if s and s.get("taste")]
    for eintrag in [*(nutzdaten.get("heizkreise") or ()), *tasten]:
        if not darf_stellen(benutzer, [eintrag["entity"]]):
            eintrag["gesperrt"] = True


def panel_daten(hass: HomeAssistant, benutzer: Any = None) -> dict[str, Any]:
    """Die vollständige Struktur für die Oberfläche.

    `benutzer` ist der Anfragende; seine Rechte entscheiden über die Zeilen
    der Markenkarten. Ohne ihn gilt keine Einschränkung.
    """
    aussen = gewaehlte_aussentemperatur(hass)
    marken = _marken_je_anlage(hass, benutzer)
    mit_hilfe = _hilfe_gewuenscht(hass)
    # Übersetzt wird hier, damit die Daten und die Anzeige übereinstimmen –
    # die Hilfesuche durchsucht die Titel der Nutzlast. Was der Browser
    # selbst beschriftet, steht nicht im Baum und braucht das Wörterbuch.
    gemeinsam = woerterbuch(hass)
    abruf = _abruf_je_anlage(hass)
    anlagen = []
    for anlage in anlagen_lesen(hass, benutzer):
        buch = woerterbuch_der_anlage(hass, anlage)
        nutzdaten = anlage_daten(anlage, aussen, *marken.get(anlage.get("id"), ((), ())), buch=buch)
        nutzdaten["wartung"]["abruf"] = _abruf_zuordnen(abruf.get(anlage.get("id")), anlage)
        _automatik_zuordnen(hass, anlage, nutzdaten)
        _nur_lesen_eintragen(nutzdaten, abruf.get(anlage.get("id")))
        nutzdaten["liest_ein"] = (abruf.get(anlage.get("id")) or {}).get("liest_ein", False)
        _rechte_eintragen(benutzer, nutzdaten)
        if not darf_loeschen(hass, benutzer):
            nutzdaten["loeschen_gesperrt"] = True
        if not mit_hilfe:
            # Abgewählt: Die Texte gar nicht erst mitschicken.
            _ohne_hilfe(nutzdaten)
        anlagen.append(anlage_in_sprache(nutzdaten, buch, gemeinsam))
    gemeinsame_daten = {
        # Eco und Comfort gelten für alle Anlagen gemeinsam.
        "uebersteuerung": _uebersteuerung(hass),
        # Die Außentemperatur der Ansicht „Alle". Dort steht keine einzelne
        # Anlage im Vordergrund, also gilt die gewählte Entität – und nur dort.
        "aussentemperatur": aussen,
    }
    return {
        "anlagen": anlagen,
        **uebersetze_baum(gemeinsame_daten, gemeinsam),
        "texte": gemeinsam.fuer_frontend,
        "zustaende": gemeinsam.zustaende,
        "sprache": gemeinsam.sprache,
    }


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/panel_daten"})
@callback
def _ws_panel_daten(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Aufteilung frisch berechnen, so wie sie gerade gilt."""
    connection.send_result(msg["id"], panel_daten(hass, connection.user))


async def async_setup_panel(hass: HomeAssistant, version: str = "") -> None:
    """Die Oberfläche in der Seitenleiste anmelden.

    Fehler bleiben folgenlos – das Dashboard und die Entitäten funktionieren
    auch ohne sie.
    """
    try:
        await _async_setup_panel(hass, version)
    except Exception as err:
        _LOGGER.warning("Oberfläche konnte nicht angemeldet werden: %s", err)


async def _async_setup_panel(hass: HomeAssistant, version: str = "") -> None:
    """Eigentliche Anmeldung.

    Die Fassungsnummer steckt im *Pfad* der Oberflächendatei, nicht als
    Fragezeichen-Anhang dahinter. Home Assistant legt seine Oberfläche über
    einen Service-Worker im Browser ab, und der vergleicht Adressen ohne
    Suchteil – ein Anhang wie ``?v=1.1.0`` wird dabei schlicht übergangen und
    die alte Datei weiter ausgeliefert. Ein neuer Pfad ist für den
    Zwischenspeicher dagegen eine neue Datei; die Oberfläche erscheint nach
    einer Aktualisierung von selbst, ohne dass jemand neu laden muss.
    """
    # **Der Ordner, nicht die Datei.** Die Oberfläche besteht aus mehreren
    # ES-Modulen, die einander relativ laden (`./stil.js`); ein einzeln
    # angemeldeter Pfad ließe die Nachbardateien ins Leere laufen.
    version = await async_fassung(hass, version)
    await async_dateien_ausliefern(hass, version)
    if not hass.data.get(f"{DOMAIN}_panel_datei"):
        websocket_api.async_register_command(hass, _ws_panel_daten)
        hass.data[f"{DOMAIN}_panel_datei"] = True
    # Die selbst gewählte Anordnung hängt am Panel, nicht an einer Anlage.
    async_register_anordnung(hass)
    async_register_bezeichnung(hass)
    async_register_automatik(hass)
    async_register_befund(hass)
    async_register_nachtraege(hass)
    async_register_ebene_auf_zeit(hass)
    async_register_sparbestand(hass)
    async_register_einstellungen(hass)

    if not anlagen_lesen(hass):
        return

    # update=True ersetzt eine bestehende Anmeldung – nötig, weil sich mit dem
    # Umfang auch die Aufteilung ändert.
    frontend.async_register_built_in_panel(
        hass,
        component_name="custom",
        sidebar_title=PANEL_TITEL,
        sidebar_icon="mdi:radiator",
        frontend_url_path=PANEL_URL,
        config={
            "_panel_custom": {
                "name": panel_element(version),
                "module_url": panel_js_pfad(version),
                "embed_iframe": False,
                "trust_external": False,
            },
        },
        require_admin=False,
        # Das Zahnrad am Eintrag öffnet damit das Panel; ohne Panel bleibt es beim Dialog.
        config_panel_domain=DOMAIN,
        update=True,
    )
    hass.data[f"{DOMAIN}_panel"] = True
    _LOGGER.info("Oberfläche %s in der Seitenleiste angemeldet", PANEL_TITEL)


async def async_remove_panel(hass: HomeAssistant) -> None:
    """Die Oberfläche wieder aus der Seitenleiste nehmen."""
    if not hass.data.pop(f"{DOMAIN}_panel", None):
        return
    with contextlib.suppress(Exception):
        frontend.async_remove_panel(hass, PANEL_URL)
    _LOGGER.info("Oberfläche %s entfernt", PANEL_TITEL)
