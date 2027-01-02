"""Formulare und Prüfungen der Einrichtung: Adresse, Zugang, Bedienebenen, Zusatzwerte.

`config_flow.py` führt die Abläufe; was ein Schritt anzeigt und wie seine
Eingabe geprüft wird, steht hier.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import ipaddress
import logging
from typing import Any
from urllib.parse import urlsplit

import aiohttp
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from . import abrufwahl, geraete
from .client import WindhagerHttpClient
from .client.gemeinsam import ist_touch, steuerung_name
from .client.schreibsperre import KESSELKNOTEN
from .client.transport import anzeigeadresse, hinter_bridge
from .const import (
    ABSCHNITT_PORT,
    ALL_LEVELS,
    AUTOMATISCH,
    COMFORT_TEMP_STANDARD,
    CONF_COMFORT_DAUER,
    CONF_COMFORT_TEMP,
    CONF_ECO_DAUER,
    CONF_ECO_TEMP,
    CONF_ENABLE_ADVANCED,
    CONF_HYBRIDPREIS,
    CONF_KESSELART,
    CONF_KESSELWERT,
    CONF_LEVELS,
    CONF_LON,
    CONF_LON_GRUNDUMFANG,
    CONF_LON_SCHREIBEN,
    CONF_MARKEN,
    CONF_MARKEN_STATUS,
    CONF_MODBUS,
    CONF_MODBUS_PORT,
    CONF_MODULPUMPE,
    CONF_STROMTARIF,
    CONF_STROMTARIF_QUELLE,
    CONF_WP_STROMZAEHLER,
    CONF_WRITABLE_ADVANCED,
    CONF_ZEITWERTE,
    CONF_ZUSATZGRUPPEN,
    CONF_ZUSATZWERTE,
    DEFAULT_LEVELS,
    DEFAULT_USERNAME,
    ECO_TEMP_STANDARD,
    FCT_NV,
    GRUPPE_INDIVIDUELL,
    KESSELART_AUTO,
    KESSELART_BESCHRIFTUNG,
    KESSELARTEN,
    KESSELWERT_BESCHRIFTUNG,
    KESSELWERT_LEISTUNG,
    KESSELWERTE,
    LEVEL_BESCHRIFTUNG,
    LEVEL_INFO,
    LEVEL_OPERATE,
    LON_AN,
    LON_AUS,
    MARKEN_MAX_KARTEN,
    MODBUS_AUS,
    MODBUS_FELDER,
    STANDARD_PORT,
    UEBERSTEUERUNG_DAUER_STANDARD,
    UPDATE_INTERVAL,
    ZUSATZGRUPPEN,
)
from .exceptions import CannotConnect, InvalidAuth, NameUnbekannt
from .geraete import waermepumpe_direkt

_LOGGER = logging.getLogger(__name__)

HOECHSTER_PORT = 65535


def clean_host(raw: str) -> tuple[str, int | None, str]:
    """Aus dem Adressfeld Host und einen dort angehängten Port lesen.

    Rückgabe ``(host, port oder None, fehler)``; eine IPv6-Adresse kommt ohne
    Klammern zurück, ``fehler`` ist leer oder ein Schlüssel für das Formular.
    """
    text = raw.strip()
    if _ist_ipv6(text):
        return text, None, ""
    if "://" not in text:
        # Ohne Schema legt urlsplit Host und Port nicht in netloc ab.
        text = "//" + text
    try:
        teile = urlsplit(text)
    except ValueError:
        return "", None, "ungueltige_adresse"
    if not teile.hostname:
        return "", None, "ungueltige_adresse"
    try:
        port = teile.port
    except ValueError:
        return "", None, "ungueltiger_port"
    if port is not None and not 1 <= port <= HOECHSTER_PORT:
        return "", None, "ungueltiger_port"
    # `hostname` schreibt klein; die Eingabe behält ihre Schreibweise wie gespeicherte Einträge.
    netz = teile.netloc.rpartition("@")[2]
    anfang = netz.lower().find(teile.hostname)
    host = netz[anfang : anfang + len(teile.hostname)] if anfang >= 0 else teile.hostname
    return host, port, ""


def _ist_ipv6(text: str) -> bool:
    """Eine IPv6-Adresse ohne Klammern; ein Port ließe sich davon nicht trennen."""
    try:
        return ipaddress.ip_address(text).version == 6
    except ValueError:
        return False


def adresse_lesen(eingabe: Mapping[str, Any]) -> tuple[str, int, str]:
    """Host und Port aus dem Formular; Rückgabe ``(host, port, fehler)``.

    Ein Port im Adressfeld gilt nur, solange das Feld „Port“ auf 80 steht.
    """
    host, im_host, fehler = clean_host(str(eingabe.get(CONF_HOST, "")))
    port = int({**eingabe, **eingabe.get(ABSCHNITT_PORT, {})}.get(CONF_PORT, STANDARD_PORT))
    if fehler:
        # Den eingegebenen Port behalten: Der Fehler steckt in der Adresse.
        return "", port, fehler
    if im_host and port == STANDARD_PORT:
        port = im_host
    if not 1 <= port <= HOECHSTER_PORT:
        return "", 0, "ungueltiger_port"
    return host, port, ""


def port_abschnitt(port: int = STANDARD_PORT, *, offen: bool = False) -> dict[vol.Marker, section]:
    """Der Port in einem Abschnitt, zugeklappt, solange er auf 80 steht und nicht `offen` ist."""
    feld = vol.Schema({vol.Required(CONF_PORT, default=port): port_feld()})
    return {
        vol.Optional(ABSCHNITT_PORT): section(
            feld, {"collapsed": port == STANDARD_PORT and not offen}
        )
    }


def port_feld() -> NumberSelector:
    """Eingabe des Ports, nur ganze Zahlen von 1 bis 65535."""
    return NumberSelector(
        NumberSelectorConfig(min=1, max=HOECHSTER_PORT, step=1, mode=NumberSelectorMode.BOX)
    )


async def validate_connection(
    host: str,
    password: str,
    username: str = DEFAULT_USERNAME,
    port: int = STANDARD_PORT,
    *,
    geraeteinfo: dict | None = None,
) -> list:
    """Prüfen, ob die Anlage antwortet, und ihre Struktur zurückgeben.

    Ein übergebenes `geraeteinfo` füllt dieselbe Sitzung mit Modell und Softwarestand.
    """
    client = WindhagerHttpClient(host=host, password=password, username=username, port=port)
    try:
        data, status = await client.probe()
        if geraeteinfo is not None and status == 200 and isinstance(data, list):
            geraeteinfo.update(await _geraeteinfo(client, host))
    except aiohttp.ClientConnectorDNSError as fehler:
        raise NameUnbekannt from fehler
    except (aiohttp.ClientError, TimeoutError) as fehler:
        # Abgewiesen oder ohne Antwort, etwa bei falschem Port: keine Verbindung, kein Programmfehler.
        raise CannotConnect from fehler
    finally:
        await client.close()

    if status in (401, 403):
        raise InvalidAuth
    if status != 200 or not isinstance(data, list):
        raise CannotConnect
    return data


def energy_pilot_praefix(struktur: list | None) -> str | None:
    """Funktionspräfix der Wärmepumpe mit Energy Pilot (fctType 27) aus `/1`, sonst None."""
    for knoten in struktur or []:
        for funktion in knoten.get("functions") or []:
            if funktion.get("fctType") == waermepumpe_direkt.FCT_TYPE and not funktion.get("lock"):
                return f"/1/{knoten.get('nodeId')}/{funktion.get('fctId')}"
    return None


async def wert_lesen(host: str, password: str, username: str, port: int, oid: str) -> str | None:
    """Einen Wert einmal lesen, ohne Eintrag; ohne Antwort None."""
    client = WindhagerHttpClient(host=host, password=password, username=username, port=port)
    try:
        return await client.nachlesen(oid)
    except Exception as fehler:
        _LOGGER.debug("%s an %s nicht lesbar: %s", oid, host, fehler)
        return None
    finally:
        await client.close()


async def modbus_vorschau(
    host: str, password: str, username: str, port: int, struktur: list, geraeteinfo: Mapping
) -> tuple[str | None, int | None]:
    """Ob Modbus TCP lesen wird, mit Port; gefragt wird einmal, geschrieben nichts."""
    client = WindhagerHttpClient(host=host, password=password, username=username, port=port)
    client.geraeteinfo = dict(geraeteinfo)
    try:
        return await client.modbus_vorschau(struktur)
    except Exception as fehler:
        _LOGGER.debug("Modbus-Auskunft von %s nicht lesbar: %s", host, fehler)
        return None, None
    finally:
        await client.close()


async def _geraeteinfo(client: WindhagerHttpClient, host: str) -> dict:
    """Modell und Softwarestand; ohne Antwort leer."""
    try:
        return await client.geraeteinfo_holen()
    except Exception as fehler:
        # Ohne Geräteinfo nennt die Einrichtung keinen Abruf; das soll im Protokoll stehen.
        _LOGGER.warning("Geräteinfo von %s nicht lesbar: %s", host, fehler or type(fehler).__name__)
        return {}


def funktionstypen(struktur: list) -> list[int]:
    """Die Funktionstypen aller freigegebenen Funktionen aus `/1`."""
    return [
        funktion["fctType"]
        for knoten in struktur or []
        for funktion in knoten.get("functions") or []
        if not funktion.get("lock")
        and isinstance(funktion.get("fctType"), int)
        and funktion["fctType"] >= 0
    ]


def seriennummern_der_antwort(struktur: list | None) -> set[str]:
    """Die Seriennummern aller Knoten aus `/1`."""
    return {str(k["neuronId"]) for k in struktur or [] if k.get("neuronId")}


def anlagenkennung(struktur: list) -> str:
    """Dauerhafte Kennung einer Steuerung aus ihren Seriennummern.

    Jeder Knoten meldet eine ``neuronId``; die kleinste davon kennzeichnet die
    Steuerung. Anders als die IP-Adresse bleibt sie gleich, wenn die Anlage im
    Netz umzieht – erst dadurch erkennt Home Assistant eine bereits
    eingerichtete Anlage unter neuer Adresse wieder.
    """
    return min(seriennummern_der_antwort(struktur), default="")


def beschreibe(struktur: list, uebersetzt: Callable[[str], str] = str) -> str:
    """Kurzfassung dessen, was die Anlage meldet, Kessel zuerst; ohne Funktionen ein Strich."""
    kessel, namen = [], []
    for knoten in struktur:
        klasse = geraete.geraeteklasse(knoten.get("programId"))
        funktionen = [
            f
            for f in knoten.get("functions", [])
            if not f.get("lock") and f.get("fctType", -1) >= 0
        ]
        eigene = [geraete.funktionsname(f, klasse, uebersetzt) for f in funktionen]
        if klasse in geraete.LON_KESSEL:
            # Die meisten Kessel der LON-Zeit melden keine Funktion; ihr Name kommt aus der Klasse.
            kessel += eigene or [uebersetzt(geraete.LON_KESSEL[klasse])]
        elif knoten.get("nodeId") in KESSELKNOTEN:
            kessel += eigene
        else:
            namen += eigene
    return ", ".join(dict.fromkeys(n for n in (*kessel, *namen) if n)) or "–"


# Je Lage ein Abschnitt mit eigenem Text in translations/: So liest der Nutzer den Abschluss der
# Einrichtung in seiner Sprache, und ein Platzhalter trägt nur Namen und Zahlen.
ABSCHNITTE = (
    "verbindung",
    "verbindung_lon",
    "verbindung_bridge",
    *(feld for feld in MODBUS_FELDER if feld not in (CONF_MODBUS, f"{CONF_MODBUS}_zugang")),
    "abruf",
    "abruf_touch",
    "abruf_touch_2x",
    "energy_pilot_aktiv",
)


def zusammenfassung(
    system: Mapping[str, Any], uebersetzt: Callable[[str], str] = str
) -> tuple[list[str], dict[str, str]]:
    """Abschnitte und Platzhalter zu dem, was an einer Steuerung erkannt und gewählt wurde."""
    struktur, info = system["struktur"], system["geraeteinfo"]
    touch = ist_touch(info)
    lage, modbus_port = system["modbus"]
    ueber_bus = hinter_bridge(system)
    kopf = [anzeigeadresse(system[CONF_HOST], system[CONF_PORT])]
    if ueber_bus:
        kopf.append("LON-Bridge")
    if name := steuerung_name(info):
        kopf.append(name)
    if (version := abrufwahl.fassung(info)) != "?":
        kopf.append(f"Software {version}")
    platzhalter = {
        "steuerung": ", ".join(kopf),
        "gefunden": beschreibe(struktur, uebersetzt),
        "port": str(modbus_port or ""),
    }
    if ueber_bus:
        abschnitte = ["verbindung_bridge"]
    elif lage:
        abschnitte = [f"{CONF_MODBUS}_{lage}"]
    else:
        abschnitte = ["verbindung_lon" if _mit_adressraum(struktur) else "verbindung"]
    if touch:
        zweier = abrufwahl.software_2x(info)
        abschnitte.append("abruf_touch_2x" if zweier else "abruf_touch")
        platzhalter |= abrufwahl.vorschau_touch(funktionstypen(struktur))
    elif info:
        abschnitte.append("abruf")
        platzhalter |= abrufwahl.einstelltakt(UPDATE_INTERVAL)
    if system["energy_pilot_wert"] == "1":
        abschnitte.append("energy_pilot_aktiv")
    return abschnitte, platzhalter


def _mit_adressraum(struktur: list) -> bool:
    """Ob die Steuerung Werte vom LON-Bus anbietet."""
    return any(
        funktion.get("fctType") == FCT_NV and not funktion.get("lock")
        for knoten in struktur
        for funktion in knoten.get("functions") or []
    )


# Info- und Betreiberebene ergänzt `normalize_options` immer; zur Wahl stehen nur die übrigen.
WAEHLBAR = tuple(lvl for lvl in ALL_LEVELS if lvl not in (LEVEL_INFO, LEVEL_OPERATE))


def lon_wahl(wert: object) -> bool | None:
    """Die Wahl zum LON-Bus aus Formular oder Optionen; alles außer an und aus heißt automatisch."""
    return {True: True, False: False, LON_AN: True, LON_AUS: False}.get(wert)


def _lon_feldwert(gespeichert: object) -> str:
    """Der Wert des Felds zu einer gespeicherten Wahl."""
    return {True: LON_AN, False: LON_AUS, None: AUTOMATISCH}[lon_wahl(gespeichert)]


def modbus_felder(gespeichert: Mapping[str, Any], zustand: Mapping[str, Any]) -> dict:
    """Wahl und Port zu Modbus TCP; der Name des Wahlfelds trägt die Erklärung zum Zustand."""
    aus = gespeichert.get(CONF_MODBUS) == MODBUS_AUS
    feld = CONF_MODBUS
    if not aus:
        lage = "laeuft" if zustand["liest"] else zustand["grund"]
        feld = name if (name := f"{CONF_MODBUS}_{lage}") in MODBUS_FELDER else CONF_MODBUS
    return {
        vol.Required(feld, default=MODBUS_AUS if aus else AUTOMATISCH): SelectSelector(
            SelectSelectorConfig(
                options=[AUTOMATISCH, MODBUS_AUS],
                mode=SelectSelectorMode.DROPDOWN,
                translation_key="modbus",
            )
        ),
        vol.Optional(
            CONF_MODBUS_PORT,
            description={"suggested_value": gespeichert.get(CONF_MODBUS_PORT)},
        ): port_feld(),
    }


def modbus_lesen(gespeichert: Mapping[str, Any], eingabe: dict[str, Any]) -> None:
    """Die Wahl unter ihrem einen Schlüssel ablegen; ohne Feld bleibt, was gespeichert ist."""
    gewaehlt = [eingabe.pop(feld, None) for feld in MODBUS_FELDER]
    wahl = next((w for w in gewaehlt if w), None)
    if wahl is not None:
        eingabe[CONF_MODBUS] = wahl
        return
    for schluessel in (CONF_MODBUS, CONF_MODBUS_PORT):
        if schluessel in gespeichert:
            eingabe[schluessel] = gespeichert[schluessel]


def level_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    """Bedienebenen, LON-Bus und Zeichnung einer Steuerung."""
    felder: dict = {
        vol.Required(
            CONF_LEVELS,
            default=[lvl for lvl in defaults.get(CONF_LEVELS, DEFAULT_LEVELS) if lvl in WAEHLBAR],
        ): SelectSelector(
            SelectSelectorConfig(
                # Beschriftung *und* Übersetzungsschlüssel: Findet die
                # Oberfläche die Übersetzung, gewinnt sie; findet sie keine,
                # steht hier der deutsche Text statt der rohen Schlüssel
                # „info", „operate", „service", „oem". Im Einrichtungsdialog
                # lädt Home Assistant die Übersetzungen der Auswahlfelder
                # einer eigenen Integration nicht zuverlässig mit – ohne
                # Beschriftung blieben die Schlüssel stehen.
                options=[
                    SelectOptionDict(value=lvl, label=LEVEL_BESCHRIFTUNG[lvl]) for lvl in WAEHLBAR
                ],
                multiple=True,
                mode=SelectSelectorMode.LIST,
                translation_key="levels",
            )
        ),
        vol.Required(
            CONF_ENABLE_ADVANCED, default=bool(defaults.get(CONF_ENABLE_ADVANCED, False))
        ): bool,
        vol.Required(
            CONF_WRITABLE_ADVANCED, default=bool(defaults.get(CONF_WRITABLE_ADVANCED, False))
        ): bool,
        # Schaltzeiten, Urlaubsende, Systemuhr: Einstellwerte, die man einmal
        # anfasst. Ohne Haken werden sie deaktiviert angelegt und kosten keinen
        # Abruf; wer sie alle braucht, setzt ihn hier statt jede Entität
        # einzeln einzuschalten.
        vol.Required(CONF_ZEITWERTE, default=bool(defaults.get(CONF_ZEITWERTE, False))): bool,
        # Der LON-Adressraum. Meldet der Kessel viele Datenpunkte, ergänzt der Bus wenig;
        # meldet er wenige, ist der Bus der einzige Weg zu Gebläsedrehzahl und Pelletsvorrat.
        # „Automatisch“ entscheidet das nach der Erkennung.
        vol.Required(CONF_LON, default=_lon_feldwert(defaults.get(CONF_LON))): SelectSelector(
            SelectSelectorConfig(
                options=[AUTOMATISCH, LON_AN, LON_AUS],
                mode=SelectSelectorMode.DROPDOWN,
                translation_key="lon",
            )
        ),
        # Der Aufbau der Anlage gehört zum Grundumfang: Ob ein Modul seine
        # Pumpe als Datenpunkt führt, entscheidet die Baureihe, und ohne sie
        # fehlte im Schaubild ein Bauteil, das es gibt.
        vol.Required(
            CONF_LON_GRUNDUMFANG,
            default=bool(defaults.get(CONF_LON_GRUNDUMFANG, True)),
        ): bool,
        # Wirkt nur auf die Zeichnung im Schaubild. Steht trotzdem hier bei
        # der Anlage und nicht in den allgemeinen Einstellungen: Zwei Anlagen
        # in einem Eintrag können verschiedene Wärmeerzeuger haben.
        vol.Required(
            CONF_KESSELART, default=defaults.get(CONF_KESSELART, KESSELART_AUTO)
        ): SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=art, label=KESSELART_BESCHRIFTUNG[art])
                    for art in KESSELARTEN
                ],
                mode=SelectSelectorMode.DROPDOWN,
                translation_key="kesselart",
            )
        ),
        # Welcher zweite Wert am Kessel steht. Das Glutbett richtet sich
        # weiterhin nach der Leistung; die Wahl betrifft nur die Anzeige.
        vol.Required(
            CONF_KESSELWERT, default=defaults.get(CONF_KESSELWERT, KESSELWERT_LEISTUNG)
        ): SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=wert, label=KESSELWERT_BESCHRIFTUNG[wert])
                    for wert in KESSELWERTE
                ],
                mode=SelectSelectorMode.DROPDOWN,
                translation_key="kesselwert",
            )
        ),
        # Ein Pumpen-/Relaismodul meldet seine Drehzahl auch dann, wenn keine
        # Pumpe daran hängt. Erst der Haken bringt sie ins Schaubild; das Modul
        # selbst und seine Lampen stehen unabhängig davon im Bild.
        vol.Required(CONF_MODULPUMPE, default=bool(defaults.get(CONF_MODULPUMPE, False))): bool,
    }
    return vol.Schema(felder)


def zusatzgruppen_feld(kandidaten: list[dict], gewaehlt: list[str]) -> dict:
    """Auswahl der abgeleiteten Werte, nach Herkunft gruppiert.

    Angeboten wird nur, was diese Anlage hergibt; „Individuell" öffnet den
    zweiten Schritt mit den Einzelwerten.
    """
    vorhanden = [g for g in ZUSATZGRUPPEN if any(k.get("gruppe") == g for k in kandidaten)]
    if not vorhanden:
        return {}
    optionen = [SelectOptionDict(value=g, label=ZUSATZGRUPPEN[g]) for g in vorhanden]
    optionen.append(
        SelectOptionDict(value=GRUPPE_INDIVIDUELL, label="Individuell – weiter zur Einzelauswahl")
    )
    return {
        vol.Optional(CONF_ZUSATZGRUPPEN, default=gewaehlt): SelectSelector(
            SelectSelectorConfig(
                options=optionen,
                multiple=True,
                mode=SelectSelectorMode.LIST,
                translation_key="zusatzgruppen",
            )
        )
    }


def zusatzwerte_feld(kandidaten: list[dict], gewaehlt: list[str]) -> dict:
    """Die Einzelwerte zum Ankreuzen – der zweite Schritt hinter „Individuell"."""
    if not kandidaten:
        return {}
    bekannt = {k["id"] for k in kandidaten}
    return {
        vol.Optional(
            CONF_ZUSATZWERTE, default=[k for k in gewaehlt if k in bekannt]
        ): SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=k["id"], label=k["name"])
                    for k in sorted(kandidaten, key=lambda k: k["name"])
                ],
                multiple=True,
                mode=SelectSelectorMode.LIST,
            )
        )
    }


def gruppen_aufloesen(kandidaten: list[dict], gruppen: list[str]) -> list[str]:
    """Welche Einzelwerte die angekreuzten Gruppen ergeben."""
    return [k["id"] for k in kandidaten if k.get("gruppe") in gruppen]


def gruppen_ableiten(kandidaten: list[dict], gewaehlt: list[str]) -> list[str]:
    """Welche Gruppen zu einer gespeicherten Auswahl passen.

    Eine Gruppe erscheint, sobald **einer** ihrer Werte gewählt ist. Nur die
    vollständig gewählten sind damit erledigt; bleibt etwas übrig, steht
    zusätzlich „Individuell".
    """
    aktiv = set(gewaehlt)
    gruppen = []
    abgedeckt: set[str] = set()
    for gruppe in ZUSATZGRUPPEN:
        kennungen = {k["id"] for k in kandidaten if k.get("gruppe") == gruppe}
        if not kennungen or not kennungen & aktiv:
            continue
        # Auch bei einer Teilauswahl vorangekreuzt: Bliebe die Gruppe leer,
        # schriebe das nächste Bestätigen ihren Inhalt weg.
        gruppen.append(gruppe)
        if kennungen <= aktiv:
            abgedeckt |= kennungen
    if aktiv - abgedeckt:
        gruppen.append(GRUPPE_INDIVIDUELL)
    return gruppen


def normalize_options(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Eingaben zu den Bedienebenen prüfen und vereinheitlichen."""
    levels = [lvl for lvl in raw.get(CONF_LEVELS, DEFAULT_LEVELS) if lvl in ALL_LEVELS]
    # Ohne Info- und Betreiberebene bliebe die Anlage stumm bzw. unbedienbar.
    for pflicht in (LEVEL_INFO, LEVEL_OPERATE):
        if pflicht not in levels:
            levels.append(pflicht)
    kesselart = raw.get(CONF_KESSELART, KESSELART_AUTO)
    kesselwert = raw.get(CONF_KESSELWERT, KESSELWERT_LEISTUNG)
    # Labels gelten je Anlage; in den Systemstatus kommt nur, was die
    # Kartenauswahl auch zeigt.
    marken = [str(k) for k in raw.get(CONF_MARKEN, [])][:MARKEN_MAX_KARTEN]
    im_status = {str(k) for k in raw.get(CONF_MARKEN_STATUS, [])}
    ergebnis: dict[str, Any] = {
        CONF_LEVELS: [lvl for lvl in ALL_LEVELS if lvl in levels],
        CONF_ENABLE_ADVANCED: bool(raw.get(CONF_ENABLE_ADVANCED, False)),
        CONF_WRITABLE_ADVANCED: bool(raw.get(CONF_WRITABLE_ADVANCED, False)),
        CONF_ZEITWERTE: bool(raw.get(CONF_ZEITWERTE, False)),
        CONF_LON_GRUNDUMFANG: bool(raw.get(CONF_LON_GRUNDUMFANG, True)),
        CONF_LON_SCHREIBEN: bool(raw.get(CONF_LON_SCHREIBEN, False)),
        # Kennungen der abgeleiteten Werte, die eingeschaltet sein sollen.
        CONF_ZUSATZWERTE: [str(k) for k in raw.get(CONF_ZUSATZWERTE, [])][:200],
        CONF_KESSELART: kesselart if kesselart in KESSELARTEN else KESSELART_AUTO,
        CONF_KESSELWERT: (kesselwert if kesselwert in KESSELWERTE else KESSELWERT_LEISTUNG),
        CONF_MODULPUMPE: bool(raw.get(CONF_MODULPUMPE, False)),
        CONF_MARKEN: marken,
        CONF_MARKEN_STATUS: [k for k in marken if k in im_status],
    }
    # „Automatisch“ hat keinen Schlüssel; gespeichert wird nur eine Abweichung.
    if (lon := lon_wahl(raw.get(CONF_LON))) is not None:
        ergebnis[CONF_LON] = lon
    if raw.get(CONF_MODBUS) == MODBUS_AUS:
        ergebnis[CONF_MODBUS] = MODBUS_AUS
    if port := raw.get(CONF_MODBUS_PORT):
        ergebnis[CONF_MODBUS_PORT] = int(port)
    # Lokaler Stromtarif: nur gespeichert, wenn gewählt; ab Werk steht nichts davon in den Optionen.
    if raw.get(CONF_STROMTARIF):
        ergebnis[CONF_STROMTARIF] = True
    if quelle := str(raw.get(CONF_STROMTARIF_QUELLE) or "").strip():
        ergebnis[CONF_STROMTARIF_QUELLE] = quelle
    if zaehler := str(raw.get(CONF_WP_STROMZAEHLER) or "").strip():
        ergebnis[CONF_WP_STROMZAEHLER] = zaehler
    if raw.get(CONF_HYBRIDPREIS):
        ergebnis[CONF_HYBRIDPREIS] = True
    return ergebnis


# Eco und Comfort: die befristete Übersteuerung, die auch das Bediengerät schreibt. Sie gilt für
# alle Heizkreise, weil die Anlage je Kreis nur einen Übersteuerungswert kennt.
UEBERSTEUERUNG = (
    (CONF_ECO_TEMP, ECO_TEMP_STANDARD, "°C", 6, 30),
    (CONF_ECO_DAUER, UEBERSTEUERUNG_DAUER_STANDARD, "min", 0, 400),
    (CONF_COMFORT_TEMP, COMFORT_TEMP_STANDARD, "°C", 6, 30),
    (CONF_COMFORT_DAUER, UEBERSTEUERUNG_DAUER_STANDARD, "min", 0, 400),
)


def uebersteuerung_gespeichert(optionen: Mapping[str, Any]) -> dict[str, float]:
    """Eco- und Comfort-Werte des Eintrags; ältere Einrichtungen legten sie je Steuerung ab."""
    werte: dict[str, float] = {}
    for schluessel, *_ in UEBERSTEUERUNG:
        je_steuerung = (
            o[schluessel] for o in optionen.values() if isinstance(o, Mapping) and schluessel in o
        )
        if (wert := optionen.get(schluessel, next(je_steuerung, None))) is not None:
            werte[schluessel] = float(wert)
    return werte


def uebersteuerung_felder(optionen: Mapping[str, Any]) -> dict:
    """Eingaben für Eco und Comfort, vorbelegt mit dem gespeicherten Wert."""
    gespeichert = uebersteuerung_gespeichert(optionen)
    return {
        vol.Required(schluessel, default=gespeichert.get(schluessel, float(vorgabe))): (
            NumberSelector(
                NumberSelectorConfig(
                    min=kleinst,
                    max=groesst,
                    step=0.5 if einheit == "°C" else 5,
                    unit_of_measurement=einheit,
                    mode=NumberSelectorMode.BOX,
                )
            )
        )
        for schluessel, vorgabe, einheit, kleinst, groesst in UEBERSTEUERUNG
    }
