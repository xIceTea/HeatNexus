"""Selbst gewählte Anordnung der Karten in der Oberfläche.

Die Oberfläche baut ihre Karten aus dem, was die Anlage meldet. Welche
Reihenfolge, welche Spaltenzahl und welche Breite dem Nutzer davon gefällt,
steht hier – **je Benutzer und je Reiter**, gespeichert über den ``Store`` von
Home Assistant.

**Neue Anlagenteile dürfen die Anordnung nicht zerreißen.** Deshalb wird nicht
die Reihenfolge als solche gespeichert, sondern die Reihenfolge *bekannter
Kennungen*. Beim Anzeigen mischt ``ordnungAnwenden`` in ``frontend/ordnung.js`` beides: Was der
Nutzer sortiert hat, behält seinen Platz; was neu dazukommt, rutscht an die
Stelle, an der es von Haus aus stünde – hinter seinen Vorgänger aus der
Standardreihenfolge. Kennungen, die es nicht mehr gibt, fallen still weg,
bleiben aber gespeichert: Ein zeitweise fehlendes Anlagenteil soll seinen
Platz nicht dadurch verlieren, dass es einmal nicht geantwortet hat.

Die Kennung einer Karte ist deshalb nie eine laufende Nummer, sondern ihre
Art (``kessel``, ``status``, ``verlauf``) bzw. bei Karten, die es je
Anlagenteil gibt, die Gerätekennung (``heizkreis:<device_id>``). Beides
überlebt eine erneute Erkennung.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
import voluptuous as vol

from .const import DOMAIN
from .schema import ALTE_FARBSAETZE, FARBSAETZE, HELLIGKEITEN, farbwahl_uebersetzen
from .speicher import ablegen

# Fassung des Speicherformats. Fassung 2 teilt den alten Farbsatz in Satz und
# Helligkeit, Unterfassung 2 kennzeichnet Nutzer mit eigener Reihenfolge im Systemstatus.
# Eine Unterfassung hält die Datei für ältere Stände der Integration lesbar.
ANORDNUNG_STORE_VERSION = 2
ANORDNUNG_STORE_UNTERFASSUNG = 2
ANORDNUNG_STORE_KEY = f"{DOMAIN}.anordnung"

# Reiter, die eine eigene Anordnung haben.
#
# **Muss zu `frontend/ordnung.js` passen.** Die Liste ist nicht nur Aufzählung,
# sondern Prüfung: `vol.In(REITER)` weist eine Anordnung für einen unbekannten
# Reiter ab. Steht dort einer, den die Oberfläche anbietet, der hier aber
# fehlt, lässt sich seine Karte zwar verschieben und verbreitern – gespeichert
# wird nichts, und beim nächsten Öffnen steht wieder der Standard.
REITER = (
    "uebersicht",
    "steuerung",
    "automatik",
    "befund",
    "wartung",
    "verlauf",
    "zeitprogramme",
    "hilfe",
)

# Neben den Reitern steht je Benutzer ein Satz Einstellungen, die für die
# ganze Oberfläche gelten. Der Schlüssel darf keinem Reiter gleichen.
EINSTELLUNGEN = "einstellungen"

# 0 heißt „automatisch": so viele Spalten, wie nebeneinander passen.
SPALTEN_AUTO = 0
SPALTEN_MAX = 4

# Wie breit eine Karte höchstens werden darf, in Spalten.
BREITE_MAX = 4

# Obergrenzen. Der Speicher gehört Home Assistant, nicht der Oberfläche: Eine
# fehlerhafte oder böswillige Gegenstelle soll ihn nicht vollschreiben können.
KENNUNG_MAX_LAENGE = 160
KARTEN_MAX = 300


def _kennung(wert: Any) -> str:
    """Eine Kartenkennung prüfen."""
    text = str(wert)
    if not text or len(text) > KENNUNG_MAX_LAENGE:
        raise vol.Invalid("Kartenkennung fehlt oder ist zu lang")
    return text


REITER_SCHEMA = vol.Schema(
    {
        vol.Optional("spalten"): vol.All(int, vol.Range(min=SPALTEN_AUTO, max=SPALTEN_MAX)),
        vol.Optional("ordnung"): vol.All([_kennung], vol.Length(max=KARTEN_MAX)),
        vol.Optional("versteckt"): vol.All([_kennung], vol.Length(max=KARTEN_MAX)),
        vol.Optional("breite"): vol.All(
            {_kennung: vol.All(int, vol.Range(min=1, max=BREITE_MAX))},
            vol.Length(max=KARTEN_MAX),
        ),
    }
)


REITERLISTE = vol.All([vol.In(REITER)], vol.Length(max=len(REITER)))

# Marke in der Kopfzeile und Weg zur Seitenleiste. Muss zu `KOPFSTILE` und
# `MENUESTILE` in `frontend/ordnung.js` passen.
KOPFSTILE = ("standard", "schlicht", "farbig", "farbig_schlicht")
MENUESTILE = ("zeichen", "taste")
# Ob „Alle“ jede Anlage für sich zeigt oder Karten gleicher Art zusammenstellt.
# Muss zu `ALLESTILE` in `frontend/ordnung.js` passen.
ALLESTILE = ("getrennt", "zusammen")
# Muss zu `EINSTELLUNGSANSICHTEN` in `frontend/ordnung.js` passen.
EINSTELLUNGSANSICHTEN = ("liste", "seite")
# Strang im Schaubild und Größe je Anlagenteil. Muss zu `STRANGSTILE` und
# `STRANGGROESSEN` in `frontend/ordnung.js` passen.
STRANGSTILE = ("umbrechen", "verkleinern")
STRANGGROESSEN = ("klein", "mittel", "gross")
# Größe und Lage der Werte im Schaubild. Muss zu `WERTEGROESSEN` und
# `WERTELAGEN` in `frontend/ordnung.js` passen.
WERTEGROESSEN = ("klein", "mittel", "gross")
WERTELAGEN = ("automatisch", "bild", "unter")
# Muss zu `PUFFERWERTE` in `frontend/ordnung.js` passen.
PUFFERWERTE = ("zwei", "drei")
# Muss zu `VERBINDUNGSANZEIGEN` in `frontend/ordnung.js` passen.
VERBINDUNGSANZEIGEN = ("probleme", "immer")
# Muss zu `VERBINDUNG_MS` in `frontend/ordnung.js` passen.
VERBINDUNG_MS = ("an", "aus")
# Muss zu `PLAKETTEN_ORTE` in `frontend/ordnung.js` passen.
PLAKETTEN_ORTE = ("status", "schaubild")
# Muss zu `ZP_SCHALTZEITEN` in `frontend/ordnung.js` passen.
ZP_SCHALTZEITEN = ("tabelle", "spur")
# Muss zu `ZP_KARTEN` in `frontend/ordnung.js` passen.
ZP_KARTEN = ("zusammen", "getrennt")
# Farbskala der Spuren in den Zeitprogrammen. Muss zu `ZP_FARBSKALEN` in `frontend/ordnung.js` passen.
ZP_FARBSKALEN = ("glut", "akzent", "kupfer", "waerme", "blaurot", "eigene")
# Frei gewählte Farben. Die Schlüssel müssen zu `FREIE_FARBEN` in `frontend/ordnung.js`
# passen; die Deckkraft der Beschriftung steht in Prozent.
FARBE = vol.Match(r"^#[0-9a-fA-F]{6}$")
DECKKRAFT = vol.Match(r"^(100|[1-9]?[0-9])$")

# Offen oder zu je Erzeuger im Systemstatus, als „anlage:<id>“ oder „alle:<id>“.
# Muss zu `ERZEUGER_MAX` in `frontend/ordnung.js` passen.
ERZEUGER_MAX = 64
ERZEUGERWAHL = vol.All(
    {vol.Match(r"^(anlage|alle):[0-9a-zA-Z_-]{1,64}$"): bool}, vol.Length(max=ERZEUGER_MAX)
)

# Kennwerte der Auswertung, die die Übersicht in „Im Blick“ zeigt: je Anlage eine Liste aus
# „<anlagenteil>|<art>“. Muss zu `IM_BLICK_MAX` und `IM_BLICK_ANLAGEN` in `frontend/ordnung.js` passen.
IM_BLICK_MAX = 24
IM_BLICK_ANLAGEN = 32
IM_BLICK = vol.All(
    {_kennung: vol.All([_kennung], vol.Length(max=IM_BLICK_MAX))},
    vol.Length(max=IM_BLICK_ANLAGEN),
)

# Tasten, die die Übersicht im Schnellzugriff zeigt: je Anlage eine Liste aus „<teil-kennung>|<art>“.
# Muss zu `SCHNELLZUGRIFF_WAHL_MAX` und `SCHNELLZUGRIFF_WAHL_ANLAGEN` in `frontend/ordnung.js` passen.
SCHNELLZUGRIFF_WAHL_MAX = 12
SCHNELLZUGRIFF_WAHL_ANLAGEN = 32


def _ohne_doppelte(kennungen: list[str]) -> list[str]:
    """Eine Taste steht einmal in der Wahl, an der Stelle ihrer ersten Nennung."""
    return list(dict.fromkeys(kennungen))


SCHNELLZUGRIFF_WAHL = vol.All(
    {_kennung: vol.All([_kennung], _ohne_doppelte, vol.Length(max=SCHNELLZUGRIFF_WAHL_MAX))},
    vol.Length(max=SCHNELLZUGRIFF_WAHL_ANLAGEN),
)

# Reihenfolge der Einträge im Systemstatus je Anlage, als „status:…“, „erzeuger:…“, „leitwert:…“ oder
# „regelung“. Muss zu `STATUS_ORDNUNG_MAX` und `STATUS_ORDNUNG_ANLAGEN` in `frontend/ordnung.js` passen.
STATUS_ORDNUNG_MAX = 64
STATUS_ORDNUNG_ANLAGEN = 32
STATUS_ORDNUNG = vol.All(
    {_kennung: vol.All([_kennung], _ohne_doppelte, vol.Length(max=STATUS_ORDNUNG_MAX))},
    vol.Length(max=STATUS_ORDNUNG_ANLAGEN),
)

# Eigene Auswahl der Zeilen im Systemstatus je Anlage; ohne Eintrag gilt die Vorgabe, eine leere
# Liste zeigt keine. Mehr Platz als die Reihenfolge, weil auch Zeilen im Block eines Erzeugers zählen.
STATUS_WAHL_MAX = 256
STATUS_WAHL = vol.All(
    {_kennung: vol.All([_kennung], _ohne_doppelte, vol.Length(max=STATUS_WAHL_MAX))},
    vol.Length(max=STATUS_ORDNUNG_ANLAGEN),
)
# True bei Nutzern, die den Systemstatus schon vor den Rollen der Zeilen geordnet haben: Sie
# behalten alle Zeilen. False hält fest, dass die Reihenfolge erst danach entstand.
STATUS_BESTAND = "status_bestand"

# Farbe der Heizkreiskacheln: ohne oder nach dem Istwert.
KREISFARBEN = ("neutral", "temperatur")

# Ausgeblendete Gruppen der Auswertung, je „<anlage>|<art>|<gerät>“. Muss zu `GRUPPEN_MAX` in `frontend/ordnung.js` passen.
GRUPPEN_MAX = 128
GRUPPENLISTE = vol.All([_kennung], vol.Length(max=GRUPPEN_MAX))

# Breite Kacheln der Auswertung, je „<anlage>|<anlagenteil>|<art>“. Muss zu `KACHELN_BREIT_MAX` in `frontend/ordnung.js` passen.
KACHELN_BREIT_MAX = 256
KACHELLISTE = vol.All([_kennung], vol.Length(max=KACHELN_BREIT_MAX))

# Ausgeblendete Hinweise der Auswertung, je „<anlage>|<anlagenteil>|<art>“. Muss zu `HINWEISE_MAX` in `frontend/ordnung.js` passen.
HINWEISE_MAX = 128
HINWEISLISTE = vol.All([_kennung], vol.Length(max=HINWEISE_MAX))

# Der gewählte Heizkreis der Automatik je Anlage, „*alle“ für alle Anlagen zusammen.
# Muss zu `HEIZKREISWAHL_MAX` in `frontend/ordnung.js` passen.
HEIZKREISWAHL_MAX = 32
HEIZKREISWAHL = vol.All({_kennung: _kennung}, vol.Length(max=HEIZKREISWAHL_MAX))
# Einstellungen, die „Zurücksetzen“ eines Reiters mit dessen Anordnung löscht; muss zu
# `MIT_DEM_REITER` in `frontend/ordnung.js` passen.
MIT_DEM_REITER = {
    "uebersicht": (
        "im_blick",
        "schnellzugriff",
        "status_ordnung",
        "status_wahl",
        STATUS_BESTAND,
        "kreis_wahl",
    ),
    "befund": ("gruppen_versteckt", "kacheln_breit", "kacheln_schmal", "kennwerte_offen"),
}

# Jede Einstellung gilt für die ganze Oberfläche; `im_blick`, `schnellzugriff`, `status_ordnung`,
# `status_wahl` und `kreis_wahl` tragen die Anlage selbst.
EINSTELLUNGEN_SCHEMA = vol.Schema(
    {
        # Alte Werte schickt ein Browser mit dem Stand vor dem Update; sie werden übersetzt.
        vol.Optional("farbsatz"): vol.In((*FARBSAETZE, *ALTE_FARBSAETZE)),
        vol.Optional("helligkeit"): vol.In(HELLIGKEITEN),
        vol.Optional("kopf"): vol.In(KOPFSTILE),
        vol.Optional("menue"): vol.In(MENUESTILE),
        vol.Optional("alle"): vol.In(ALLESTILE),
        vol.Optional("einstellungen_ansicht"): vol.In(EINSTELLUNGSANSICHTEN),
        vol.Optional("strang"): vol.In(STRANGSTILE),
        vol.Optional("strang_groesse"): vol.In(STRANGGROESSEN),
        vol.Optional("werte_groesse"): vol.In(WERTEGROESSEN),
        vol.Optional("werte_lage"): vol.In(WERTELAGEN),
        vol.Optional("puffer_werte"): vol.In(PUFFERWERTE),
        vol.Optional("verbindung"): vol.In(VERBINDUNGSANZEIGEN),
        vol.Optional("verbindung_ms"): vol.In(VERBINDUNG_MS),
        vol.Optional("plaketten"): vol.In(PLAKETTEN_ORTE),
        vol.Optional("zeitprogramme"): vol.In(ZP_SCHALTZEITEN),
        vol.Optional("zp_karten"): vol.In(ZP_KARTEN),
        vol.Optional("zp_farbskala"): vol.In(ZP_FARBSKALEN),
        vol.Optional("zp_farbe_kuehl"): FARBE,
        vol.Optional("zp_farbe_normal"): FARBE,
        vol.Optional("zp_farbe_warm"): FARBE,
        vol.Optional("beschriftung_grund"): FARBE,
        vol.Optional("beschriftung_deckkraft"): DECKKRAFT,
        vol.Optional("beschriftung_schrift"): FARBE,
        vol.Optional("reiter"): REITERLISTE,
        vol.Optional("reiter_versteckt"): REITERLISTE,
        vol.Optional("erzeuger"): ERZEUGERWAHL,
        vol.Optional("im_blick"): IM_BLICK,
        vol.Optional("schnellzugriff"): SCHNELLZUGRIFF_WAHL,
        vol.Optional("status_ordnung"): STATUS_ORDNUNG,
        vol.Optional("status_wahl"): STATUS_WAHL,
        vol.Optional(STATUS_BESTAND): bool,
        # Karte „Heizkreise und Warmwasser“: Abweichungen vom Standard, aufgebaut wie `status_wahl`.
        vol.Optional("kreis_wahl"): STATUS_WAHL,
        vol.Optional("kreisfarbe"): vol.In(KREISFARBEN),
        # Ob die Auswertung ihre Kennwerte ohne Ergebnis aufgeklappt zeigt.
        vol.Optional("kennwerte_offen"): bool,
        # Ob die Vorschau im Fenster „Darstellung“ eingeklappt ist.
        vol.Optional("vorschau_zu"): bool,
        # Ob die Einstellungen das Menü zur LON-Bridge zeigen.
        vol.Optional("lon_bridge"): bool,
        vol.Optional("gruppen_versteckt"): GRUPPENLISTE,
        vol.Optional("kacheln_breit"): KACHELLISTE,
        # Ab Werk breite Kacheln, die der Nutzer schmal gestellt hat.
        vol.Optional("kacheln_schmal"): KACHELLISTE,
        vol.Optional("hinweise_versteckt"): HINWEISLISTE,
        vol.Optional("heizkreis_wahl"): HEIZKREISWAHL,
    }
)

# Kennungen der Einstellungen, die der Benutzer schon gesehen hat. Sie wachsen nur, deshalb steht
# der Schlüssel nicht im Schema oben: Zwei Geräte überschrieben sich sonst die Liste.
GESEHEN = "einstellungen_gesehen"
GESEHEN_MAX = 512
GESEHENLISTE = vol.All([_kennung], vol.Length(max=GESEHEN_MAX))
# Ignorierte Punkte der Karte „HeatNexus vervollständigen“, je „<eintrag>|<punkt>“; auch sie wachsen nur.
IGNORIERT = "vorschlaege_ignoriert"


class _AnordnungStore(Store):
    """Der Speicher der Anordnung; er übersetzt ältere Fassungen beim Laden."""

    async def _async_migrate_func(
        self, alte_fassung: int, alte_unterfassung: int, daten: dict[str, Any]
    ) -> dict[str, Any]:
        benutzer = {
            kennung: _farbwahl_im_eintrag(eintrag)
            for kennung, eintrag in (daten.get("benutzer") or {}).items()
        }
        if (alte_fassung, alte_unterfassung) < (2, 2):
            benutzer = {k: _bestand_kennzeichnen(eintrag) for k, eintrag in benutzer.items()}
        return {**daten, "benutzer": benutzer}


def _farbwahl_im_eintrag(eintrag: dict[str, Any]) -> dict[str, Any]:
    """Die Einstellungen eines Benutzers mit Satz und Helligkeit statt des alten Farbsatzes."""
    einstellungen = eintrag.get(EINSTELLUNGEN)
    if not einstellungen:
        return eintrag
    return {**eintrag, EINSTELLUNGEN: farbwahl_uebersetzen(einstellungen)}


def _bestand_kennzeichnen(eintrag: dict[str, Any]) -> dict[str, Any]:
    """Den Bestand kennzeichnen; was dazu schon gespeichert ist, gilt auch nach einem Rückweg weiter."""
    einstellungen = eintrag.get(EINSTELLUNGEN) or {}
    if STATUS_BESTAND in einstellungen or not any(
        (einstellungen.get("status_ordnung") or {}).values()
    ):
        return eintrag
    return {**eintrag, EINSTELLUNGEN: {**einstellungen, STATUS_BESTAND: True}}


def _store(hass: HomeAssistant) -> Store:
    """Der Speicher – einer für die ganze Integration, Benutzer darin getrennt."""
    speicher = hass.data.get(f"{DOMAIN}_anordnung_store")
    if speicher is None:
        speicher = _AnordnungStore(
            hass,
            ANORDNUNG_STORE_VERSION,
            ANORDNUNG_STORE_KEY,
            minor_version=ANORDNUNG_STORE_UNTERFASSUNG,
        )
        hass.data[f"{DOMAIN}_anordnung_store"] = speicher
    return speicher


async def _laden(hass: HomeAssistant) -> dict[str, Any]:
    """Der gesamte gespeicherte Stand, nach Benutzern getrennt."""
    zwischenspeicher = hass.data.get(f"{DOMAIN}_anordnung")
    if zwischenspeicher is None:
        gespeichert = await _store(hass).async_load() or {}
        # Zwei erste Zugriffe warten auf dasselbe Laden; der spätere behält den Stand des früheren.
        zwischenspeicher = hass.data.setdefault(
            f"{DOMAIN}_anordnung", gespeichert.get("benutzer") or {}
        )
    return zwischenspeicher


async def _sichern(hass: HomeAssistant, benutzer: dict[str, Any]) -> None:
    """Den Stand auf die Platte schreiben."""
    hass.data[f"{DOMAIN}_anordnung"] = benutzer
    await ablegen(_store(hass), {"benutzer": benutzer})


async def anordnung_lesen(hass: HomeAssistant, benutzer_id: str) -> dict[str, Any]:
    """Die Anordnung eines Benutzers – leer, solange er nichts verstellt hat."""
    return dict((await _laden(hass)).get(benutzer_id) or {})


async def anordnung_setzen(
    hass: HomeAssistant, benutzer_id: str, reiter: str, anordnung: dict[str, Any]
) -> None:
    """Die Anordnung eines Reiters für einen Benutzer festhalten."""
    alle = dict(await _laden(hass))
    eigene = dict(alle.get(benutzer_id) or {})
    eigene[reiter] = anordnung
    alle[benutzer_id] = eigene
    await _sichern(hass, alle)


async def einstellungen_setzen(
    hass: HomeAssistant, benutzer_id: str, einstellungen: dict[str, Any]
) -> None:
    """Die Einstellungen eines Benutzers ergänzen – Reiter bleiben unberührt."""
    alle = dict(await _laden(hass))
    eigene = dict(alle.get(benutzer_id) or {})
    bisher = eigene.get(EINSTELLUNGEN) or {}
    neu = farbwahl_uebersetzen(einstellungen)
    if "status_ordnung" in neu:
        neu = {STATUS_BESTAND: bisher.get(STATUS_BESTAND, False), **neu}
    eigene[EINSTELLUNGEN] = {**bisher, **neu}
    alle[benutzer_id] = eigene
    await _sichern(hass, alle)


async def _gemerkte(hass: HomeAssistant, benutzer_id: str, liste: str) -> frozenset[str] | None:
    """Eine wachsende Liste des Benutzers; `None`, solange nichts darin steht."""
    eigene = (await _laden(hass)).get(benutzer_id) or {}
    gemerkt = (eigene.get(EINSTELLUNGEN) or {}).get(liste)
    return None if gemerkt is None else frozenset(gemerkt)


async def _dazu_merken(
    hass: HomeAssistant, benutzer_id: str, liste: str, kennungen: list[str]
) -> None:
    bisher = await _gemerkte(hass, benutzer_id, liste)
    neu = frozenset(kennungen) | (bisher or frozenset())
    if neu != bisher and len(neu) <= GESEHEN_MAX:
        await einstellungen_setzen(hass, benutzer_id, {liste: sorted(neu)})


async def gesehene_einstellungen(hass: HomeAssistant, benutzer_id: str) -> frozenset[str] | None:
    """Die gesehenen Einstellungen; `None`, solange der Benutzer die Seite nie geöffnet hat."""
    return await _gemerkte(hass, benutzer_id, GESEHEN)


async def einstellungen_als_gesehen(
    hass: HomeAssistant, benutzer_id: str, kennungen: list[str]
) -> None:
    """Kennungen zu den gesehenen legen; auch eine leere Liste hält fest, dass die Seite offen war."""
    await _dazu_merken(hass, benutzer_id, GESEHEN, kennungen)


async def ignorierte_vorschlaege(hass: HomeAssistant, benutzer_id: str) -> frozenset[str]:
    """Die Punkte, die der Benutzer nicht mehr vorgeschlagen haben will."""
    return await _gemerkte(hass, benutzer_id, IGNORIERT) or frozenset()


async def vorschlaege_ignorieren(
    hass: HomeAssistant, benutzer_id: str, kennungen: list[str]
) -> None:
    """Punkte zu den ignorierten legen."""
    await _dazu_merken(hass, benutzer_id, IGNORIERT, kennungen)


async def anordnung_zuruecksetzen(
    hass: HomeAssistant, benutzer_id: str, reiter: str | None = None
) -> None:
    """Auf die Standardanordnung zurückgehen – ein Reiter oder alle; die Darstellung bleibt."""
    alle = dict(await _laden(hass))
    eigene = dict(alle.get(benutzer_id) or {})
    reiterliste = REITER if reiter is None else (reiter,)
    mit_reiter = {k for r in reiterliste for k in MIT_DEM_REITER.get(r, ())}
    for r in reiterliste:
        eigene.pop(r, None)
    if any(k in (eigene.get(EINSTELLUNGEN) or {}) for k in mit_reiter):
        eigene[EINSTELLUNGEN] = {
            k: v for k, v in eigene[EINSTELLUNGEN].items() if k not in mit_reiter
        }
    if eigene:
        alle[benutzer_id] = eigene
    else:
        alle.pop(benutzer_id, None)
    await _sichern(hass, alle)


# ---------------------------------------------------------------------------
# WebSocket
# ---------------------------------------------------------------------------
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/anordnung"})
@websocket_api.async_response
async def _ws_lesen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Die Anordnung des angemeldeten Benutzers zurückgeben."""
    connection.send_result(msg["id"], await anordnung_lesen(hass, connection.user.id))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/anordnung/setzen",
        vol.Required("reiter"): vol.In(REITER),
        vol.Required("anordnung"): REITER_SCHEMA,
    }
)
@websocket_api.async_response
async def _ws_setzen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Eine geänderte Anordnung übernehmen."""
    await anordnung_setzen(hass, connection.user.id, msg["reiter"], msg["anordnung"])
    connection.send_result(msg["id"], {"gespeichert": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/anordnung/einstellungen",
        vol.Required("einstellungen"): EINSTELLUNGEN_SCHEMA,
    }
)
@websocket_api.async_response
async def _ws_einstellungen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Eine Einstellung der Oberfläche übernehmen."""
    await einstellungen_setzen(hass, connection.user.id, msg["einstellungen"])
    connection.send_result(msg["id"], {"gespeichert": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/anordnung/zuruecksetzen",
        vol.Optional("reiter"): vol.In(REITER),
    }
)
@websocket_api.async_response
async def _ws_zuruecksetzen(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Auf die Standardanordnung zurückgehen."""
    await anordnung_zuruecksetzen(hass, connection.user.id, msg.get("reiter"))
    connection.send_result(msg["id"], {"zurueckgesetzt": True})


@callback
def async_register_anordnung(hass: HomeAssistant) -> None:
    """Die Befehle anmelden – einmal je Start."""
    if hass.data.get(f"{DOMAIN}_anordnung_ws"):
        return
    websocket_api.async_register_command(hass, _ws_lesen)
    websocket_api.async_register_command(hass, _ws_setzen)
    websocket_api.async_register_command(hass, _ws_einstellungen)
    websocket_api.async_register_command(hass, _ws_zuruecksetzen)
    hass.data[f"{DOMAIN}_anordnung_ws"] = True
