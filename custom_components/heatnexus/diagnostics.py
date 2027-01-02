"""Diagnosedaten für einen Konfigurationseintrag."""

from __future__ import annotations

from collections import Counter
from ipaddress import ip_address
import re
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from yarl import URL

from . import verwaiste
from .abruflage import rechnung_der_anlage
from .automatik.diagnose import auszug
from .automatik.kennzahlen import schwerster, status
from .automatik.verwaltung import DATEN_SCHLUESSEL
from .befund.laufzeit import momentaufnahmen
from .client.gemeinsam import produktkennung
from .client.lonbridge import LonBridgeClient
from .client.transport import host_trennen, netzadresse
from .const import CONF_LOESCHEN_NUTZER
from .diagnose_nachfrage import geraetezustand, moduluhren
from .diagnose_verlauf import tagesverlauf
from .diagnose_wartungsblatt import wartungsblatt
from .erkennungsstand import ausstehend, laufzeitdaten
from .hinweise import ADRESSE_IM_TEXT
from .stromtarif_lauf import Lieferung

# Zugangsdaten und eindeutige Gerätekennungen bleiben draußen.
#
# `alt_id` und `alt_device_id` sind die früheren, **adressgebundenen**
# Kennungen (`192-168-178-100-1-60-0-0-7-0`). Sie tragen die Adresse in
# Bindestrichform, und die erkennt kein Muster, das nach Punkten sucht. Zur
# Fehlersuche sind sie ohnehin wertlos: Sie existieren allein für
# `migration.py`.
ANDERS = {"time_program", "button", "refresh"}
"""Arten, die nicht über den zyklischen Abruf laufen; `im_abruf` bleibt leer."""

ZU_SCHWAERZEN = {
    "password",
    "host",
    "neuronId",
    "alt_id",
    "alt_device_id",
    # aus `info/deviceinfo`: identifiziert die Anlage eindeutig
    "serialnumber",
    "serialnr",
    "checknumber",
    # Benutzer-IDs aus Home Assistant
    CONF_LOESCHEN_NUTZER,
}

# IPv4-Adresse als ganzer Wert.
_ADRESSE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
# MAC-Adresse irgendwo im Text, durchgehend mit Doppelpunkt oder Bindestrich.
# Gemischt wäre es eine Zeitspanne wie „06:00-08:00-12:00“.
_MAC_IM_TEXT = re.compile(r"\b[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}\b")
# Zwölf Hexziffern: die Seriennummer eines Moduls, das nicht mehr oder noch nicht geladen ist.
_SERIENNUMMER_IM_TEXT = re.compile(r"(?<![0-9A-Za-z])[0-9A-Fa-f]{12}(?![0-9A-Za-z])")
# Eine Person der Abwesenheit; ihre Entität trägt meist den Vornamen.
_PERSON_IM_TEXT = re.compile(r"\bperson\.[a-z0-9_]+")


def _steuerung(info: dict) -> dict:
    """`info/deviceinfo` geschwärzt, dazu die Produktkennung: Sie wählt den Update-Kanal."""
    steuerung = async_redact_data(dict(info), ZU_SCHWAERZEN)
    if kennung := produktkennung(info):
        steuerung["produktkennung"] = kennung
    return steuerung


# Rohwerte, die die Steuerung eindeutig kennzeichnen: MAC-Adresse und Seriennummer.
# Unter `werte` sind die Schlüssel Adressen; `async_redact_data` greift dort nicht.
KENNUNGEN = {"39/112": "<mac>", "39/115": "<seriennummer>"}
# Kürzere Werte bleiben stehen, sonst ersetzte eine „0“ jede Ziffer im Export.
KENNUNG_MIN_LAENGE = 6


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Alles zusammentragen, was zur Fehlersuche nützlich ist.

    Der Export landet in Fehlerberichten – oft ungelesen weitergereicht.
    Deshalb steht hier keine Adresse und keine Seriennummer: Die Anlagen
    werden durchnummeriert, und die Seriennummer, die in jeder Kennung
    steckt, wird durch einen gleichbleibenden Platzhalter ersetzt. Wer zwei
    Anlagen vergleicht, kann sie weiterhin auseinanderhalten.
    """
    eintrag = laufzeitdaten(entry)
    if eintrag is None:
        # Ein nicht geladener Eintrag hat keine Anlagen; der Export nennt das, statt zu scheitern.
        return {
            "eintrag": {"geladen": False, "home_assistant": HA_VERSION, "version": entry.version}
        }
    anlagen = {}
    nummer_je_host: dict[str, str] = {}
    schreibweisen: dict[str, str] = {}
    for nummer, (host, coordinator) in enumerate(eintrag["coordinators"].items(), start=1):
        anlagen[f"anlage_{nummer}"] = {
            "adressart": _adressart(host),
            **_anlage(coordinator),
            **await _nachgefragt(coordinator),
            # Werte des Kessels bei den letzten Störungen, je Knoten.
            "momentaufnahmen": momentaufnahmen(hass, coordinator),
        }
        nummer_je_host[host] = f"anlage_{nummer}"
        # aiohttp nennt den Namen in Fehlern klein geschrieben oder als `xn--…`.
        url = URL(f"http://{netzadresse(host, None)}")
        schreibweisen |= {form: f"anlage_{nummer}" for form in (url.host, url.raw_host) if form}
    # Eine ausstehende Steuerung hat keinen Koordinator; genannt wird sie, und ihre Adresse fällt weg.
    for nummer, host in enumerate(sorted(ausstehend(entry)), start=len(anlagen) + 1):
        anlagen[f"anlage_{nummer}"] = {"ausstehend": True, "adressart": _adressart(host)}
        nummer_je_host[host] = f"anlage_{nummer}"

    optionen = async_redact_data(dict(entry.options), ZU_SCHWAERZEN)
    # Die Optionen sind je Anlage unter deren Adresse abgelegt. Sie bekommen
    # dieselbe Nummer wie oben – ein gemeinsamer Platzhalter ließe von zwei
    # Anlagen nur eine übrig, und Abweichungen wären nicht mehr zu sehen.
    optionen = {
        nummer_je_host.get(schluessel)
        or ("anlage" if _ist_adresse(schluessel) else schluessel): wert
        for schluessel, wert in optionen.items()
    }
    daten = {
        "eintrag": {
            "geladen": True,
            "name": eintrag["name"],
            # Die Fassung der Integration ist die erste Frage zu jedem
            # Fehlerbericht. `entry.version` ist die Fassung des
            # Eintragsschemas und beantwortet sie nicht.
            "fassung": eintrag.get("fassung"),
            "home_assistant": HA_VERSION,
            "version": entry.version,
            "optionen": optionen,
            "anlagen": len(anlagen),
        },
        "registrierung": _registrierung(hass, entry, eintrag),
        "anlagen": async_redact_data(anlagen, ZU_SCHWAERZEN),
        "automatik": automatik_auszug(hass, entry),
        "verlauf": await tagesverlauf(hass, entry, eintrag["coordinators"]),
    }
    ersatz = {**_kennungen(eintrag), **_seriennummern(eintrag), **schreibweisen, **nummer_je_host}
    return _anonymisieren(daten, ersatz)


def automatik_auszug(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Die Automatiken dieses Eintrags: Überblick und je Heizkreis der volle Stand."""
    verwaltung = hass.data.get(DATEN_SCHLUESSEL)
    laufzeiten = [
        laufzeit
        for laufzeit in (verwaltung.laufzeiten.values() if verwaltung else [])
        if laufzeit.entry_id == entry.entry_id
    ]
    return {
        "system": {
            "automatiken": len(laufzeiten),
            "status": schwerster([status(lz) for lz in laufzeiten]),
        },
        "heizkreise": [auszug(laufzeit, verwaltung.prognose_fehler) for laufzeit in laufzeiten],
    }


async def _nachgefragt(coordinator) -> dict[str, Any]:
    """Was nur der Export bei der Steuerung liest: Gerätezustand am Bus und Uhren der Module."""
    client = coordinator.client
    return {
        "geraetezustand": await geraetezustand(client),
        # Nur über die LON-Bridge: Firmware, Stand des Senders, Zähler und die Geräte am Bus.
        "lon_bridge": await _lon_bridge(client),
        "moduluhren": await moduluhren(client),
    }


def _registrierung(hass: HomeAssistant, entry: ConfigEntry, eintrag: dict[str, Any]) -> dict:
    """Was Home Assistant tatsächlich führt – nicht, was die Erkennung fand.

    Erst der Vergleich beider Zahlen zeigt, ob eine vermisste Entität gar nicht
    entstanden ist, abgeschaltet wurde oder als verwaiste Entität aus einer früheren
    Erkennung stammt.
    """
    entitaeten = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    bekannt = verwaiste.bekannte_kennungen(entry, eintrag.get("coordinators", {}), hass)
    je_bereich = Counter(e.entity_id.split(".")[0] for e in entitaeten)
    abgeschaltet = Counter(str(e.disabled_by) for e in entitaeten if e.disabled_by is not None)
    # Dieselbe Regel wie der Reparatureintrag, sonst weichen beide Zahlen ab:
    # Ein Datenpunkt, der die Plattform gewechselt hat, behält seine Kennung.
    ohne_datenpunkt = verwaiste.finden(hass, entry, eintrag.get("coordinators", {}))
    verwaist = sorted(e.unique_id for e in ohne_datenpunkt)
    # Verwaist und trotzdem aktiv: Diese Zeilen stehen wirklich im Weg.
    verwaist_aktiv = [e.unique_id for e in ohne_datenpunkt if e.disabled_by is None]
    alle_ohne = verwaiste.finden(hass, entry, eintrag.get("coordinators", {}), behaltene=True)
    # Ab Werk aus, aber eingeschaltet – das war jemand von Hand.
    manuell = sorted(
        e.unique_id
        for e in entitaeten
        if e.disabled_by is None and bekannt.get(e.unique_id) is False
    )
    return {
        "entitaeten": len(entitaeten),
        "abgeschaltet": sum(abgeschaltet.values()),
        "abgeschaltet_wodurch": dict(sorted(abgeschaltet.items())),
        "versteckt": sum(1 for e in entitaeten if e.hidden_by is not None),
        "nach_bereich": dict(sorted(je_bereich.items())),
        "geraete": len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)),
        # Registrierte Entitäten ohne Entsprechung im aktuellen Stand.
        "verwaist": len(verwaist),
        "verwaist_aktiv": len(verwaist_aktiv),
        "verwaiste_kennungen": verwaist[:20],
        "verwaist_behalten": len(alle_ohne) - len(verwaist),
        "manuell_eingeschaltet": len(manuell),
        "manuelle_kennungen": manuell[:20],
    }


def _ist_adresse(wert: Any) -> bool:
    """Sieht der Schlüssel nach einer IP-Adresse aus."""
    return isinstance(wert, str) and bool(_ADRESSE.match(wert))


def _adressart(host: str) -> dict[str, Any]:
    """Ob eine IP-Adresse oder ein Name eingetragen ist, ohne einen Teil davon zu nennen."""
    name = host_trennen(host)[0]
    try:
        return {"art": f"ipv{ip_address(name).version}"}
    except ValueError:
        return {
            "art": "name",
            "grossbuchstaben": name != name.lower(),
            "nicht_ascii": not name.isascii(),
        }


def _seriennummern(eintrag: dict[str, Any]) -> dict[str, str]:
    """Seriennummer -> Platzhalter, je Anlage durchnummeriert."""
    ersatz: dict[str, str] = {}
    for nummer, coordinator in enumerate(eintrag.get("coordinators", {}).values(), start=1):
        for lfd, seriennummer in enumerate(
            sorted(getattr(coordinator.client, "neuron_by_node", {}).values()), start=1
        ):
            # In beiden Schreibweisen, denn nicht jede Route schreibt sie gleich.
            for form in {str(seriennummer), str(seriennummer).lower(), str(seriennummer).upper()}:
                ersatz.setdefault(form, f"SN{nummer}-{lfd}")
    return ersatz


def _kennungen(eintrag: dict[str, Any]) -> dict[str, str]:
    """MAC-Adresse und Seriennummer aus den Rohwerten -> Platzhalter, überall im Export.

    Die MAC auch ohne Trennzeichen, so wie sie in Hostnamen steht.
    """
    ersatz: dict[str, str] = {}
    for coordinator in eintrag.get("coordinators", {}).values():
        for oid, wert in ((coordinator.data or {}).get("oids") or {}).items():
            teile = str(oid).strip("/").split("/")
            platzhalter = KENNUNGEN.get("/".join(teile[3:5]))
            text = str(wert or "").strip()
            if platzhalter is None or len(text) < KENNUNG_MIN_LAENGE:
                continue
            for form in {text, text.upper(), text.lower()}:
                ersatz[form] = platzhalter
                ersatz[form.replace(":", "").replace("-", "")] = platzhalter
    return ersatz


def _anonymisieren(wert: Any, ersatz: dict[str, str]) -> Any:
    """Seriennummern, bekannte Hosts, Adressen, MACs und Personen in allen Zeichenketten ersetzen.

    Auch in zusammengesetzten Kennungen wie ``12345678-0-7-0``.
    """
    # Längere zuerst: Ein Hostname kann eine kürzere Kennung enthalten. Einmal sortiert,
    # denn der Tagesverlauf bringt Zehntausende Zeichenketten mit.
    reihenfolge = [(bekannt, ersatz[bekannt]) for bekannt in sorted(ersatz, key=len, reverse=True)]
    return _ersetzen(wert, reihenfolge)


def _ersetzen(wert: Any, reihenfolge: list[tuple[str, str]]) -> Any:
    if isinstance(wert, dict):
        return {
            _ersetzen(schluessel, reihenfolge): _ersetzen(inhalt, reihenfolge)
            for schluessel, inhalt in wert.items()
        }
    if isinstance(wert, list | tuple | set | frozenset):
        return [_ersetzen(eintrag, reihenfolge) for eintrag in wert]
    if isinstance(wert, str):
        for bekannt, platzhalter in reihenfolge:
            if bekannt in wert:
                wert = wert.replace(bekannt, platzhalter)
        wert = _PERSON_IM_TEXT.sub("person.<name>", wert)
        wert = _SERIENNUMMER_IM_TEXT.sub("<seriennummer>", wert)
        return _MAC_IM_TEXT.sub("<mac>", ADRESSE_IM_TEXT.sub("<adresse>", wert))
    return wert


def _geraete(beschreibungen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Die Anlagenteile einer Anlage, jedes einmal, mit Zahl der Datenpunkte."""
    je_geraet: dict[str, dict[str, Any]] = {}
    for beschreibung in beschreibungen:
        kennung = beschreibung.get("device_id")
        if not kennung:
            continue
        eintrag = je_geraet.setdefault(
            kennung,
            {
                "praefix": kennung,
                "name": beschreibung.get("device_name"),
                "fct_type": beschreibung.get("fct_type"),
                "entitaeten": 0,
            },
        )
        eintrag["entitaeten"] += 1
    return list(je_geraet.values())


def _abrufzustand(coordinator) -> dict[str, Any]:
    """Wie es dem Abruf gerade geht: letzter Erfolg, letzter Fehler, Takt, Absagen."""
    client = coordinator.client
    takt = coordinator.update_interval
    fehler = coordinator.last_exception
    return {
        "letzter_abruf_erfolgreich": coordinator.last_update_success,
        "letzter_fehler": f"{type(fehler).__name__}: {fehler}" if fehler else None,
        "takt_s": takt.total_seconds() if takt else None,
        "fehlschlaege_in_folge": coordinator._fehlschlaege,
        "abgewiesene_anmeldungen": client.auth_errors,
        "abgemeldet": sorted(client._abgemeldet),
        "metadaten_ohne_antwort": len(client._metadaten_luecken),
        "sprache": client.sprache,
    }


def _abfragemenge(coordinator) -> dict[str, Any]:
    """Anfragen je Durchlauf je Klasse und Gerät; am Touch dazu Abstand und Tage bis zum Hinweis.

    Im Schongang rechnet das Budget den Abstand, im Standard gilt der eingestellte Takt.
    """
    umfang = coordinator.client.abrufumfang()
    if coordinator.protokoll is None:
        return umfang
    return {**umfang, "rechnung": rechnung_der_anlage(coordinator, umfang)}


def _modbus(client) -> dict[str, Any] | None:
    """Zustand des Modbus-Wegs; ohne Modbus im Client `None`."""
    zustand = getattr(client, "modbus_zustand", None)
    return zustand() if callable(zustand) else None


async def _lon_bridge(client) -> dict[str, Any] | None:
    """Zustand der LON-Bridge und der Geräte am Bus; an einer Steuerung mit Netzwerk `None`."""
    return await client.diagnose() if isinstance(client, LonBridgeClient) else None


def _stromtarif(client) -> dict[str, Any] | None:
    """Lokaler Stromtarif: Tageslisten, Selbstprüfung, letzter Takt, Zustand der E384-Regel."""
    lieferung = getattr(client, "stromtarif", None)
    if not isinstance(lieferung, Lieferung):
        return None
    return {**lieferung.diagnose(), "e384_ueberdeckt": client.stromtarif_liefert()}


def _umfang(client, entitaeten: int) -> dict[str, Any]:
    """Was die Erkennung fand und was der Abruf davon liest."""
    nach_klasse: dict[str, int] = {}
    for oid in client.abrufplan:
        klasse = client.abrufklasse(oid) or "unbekannt"
        nach_klasse[klasse] = nach_klasse.get(klasse, 0) + 1
    return {
        "vollstaendig_eingelesen": getattr(client, "_vollstaendig", None),
        "datenpunkte": len(client.oids or []),
        "entitaeten": entitaeten,
        "zyklisch_abgefragt": len(client.poll_oids),
        "zusaetzlich_angemeldet": len(client._dynamic_oids),
        # Adressen abgeschalteter Entitäten, die kein interner Leser braucht.
        "ruhend": len(getattr(client, "_ruhend", ())),
        # Das geltende Profil des Abrufs und die Wahl; ohne Wahl entscheidet die Art der Steuerung.
        "profil": getattr(client, "profil", None),
        "profil_gewaehlt": getattr(client, "profil_wahl", None),
        "abrufklassen": dict(sorted(nach_klasse.items())),
        "zeitprogramme": len(client.time_programs),
        "objekt_endpunkt": client._objects_supported,
        # Logische Anfragen seit dem letzten Einlesen; Sendeversuche stehen im Abrufverhalten.
        "logische_anfragen_seit_einlesen": client.request_count,
        "bedienebenen": client.levels,
        "fachparameter_aktiv": client.enable_advanced,
        "fachparameter_bedienbar": client.writable_advanced,
    }


def _anlage(coordinator) -> dict[str, Any]:
    """Kennzahlen und Daten einer einzelnen Anlage."""
    client = coordinator.client
    daten = coordinator.data or {}

    # Klasse und Abrufplan gehören an den Deskriptor: Ob eine Adresse
    # tatsächlich gelesen wird und in welchem Takt, steht in ihm selbst nicht –
    # und genau daran hängt die Frage, warum ein Wert fehlt.
    plan = client.abrufplan
    beschreibungen = [
        {
            **b,
            "poll_klasse": client.abrufklasse(b["oid"]) if b.get("oid") else None,
            # `None` heißt „gehört nicht in den Abrufplan": Zeitprogramme
            # kommen über den object-Endpunkt, eine Taste zeigt nichts an.
            "im_abruf": (
                (b.get("oid") in plan) if b.get("oid") and b.get("type") not in ANDERS else None
            ),
        }
        for b in daten.get("devices", [])
    ]
    nach_typ: dict[str, int] = {}
    nach_ebene: dict[str, int] = {}
    for beschreibung in beschreibungen:
        typ = beschreibung.get("type", "unbekannt")
        nach_typ[typ] = nach_typ.get(typ, 0) + 1
        # Ohne Ebene: aus einer kuratierten Tabelle. Der Deskriptor führt das
        # Feld seit der gemeinsamen Vorgabe immer, dann eben mit `None`.
        ebene = beschreibung.get("level") or "kuratiert"
        nach_ebene[ebene] = nach_ebene.get(ebene, 0) + 1

    return {
        "bezeichnung": coordinator.label,
        # Modell und Firmwarestand der Steuerung: Ohne sie ist bei einem
        # Fehlerbericht offen, welche Baureihe überhaupt antwortet.
        "steuerung": _steuerung(getattr(client, "geraeteinfo", {}) or {}),
        # Was diese Steuerung anbietet; Bediengeräte unterscheiden sich darin je Fassung.
        "faehigkeiten": {
            "stoerspeicher": getattr(client, "stoerspeicher_vorhanden", None),
            "stoerspeicher_eintraege": len(daten.get("stoerspeicher") or []),
            "kopplung": getattr(client, "_stoerspeicher_partner", None),
        },
        "anlage": _umfang(client, len(beschreibungen)),
        # Ohne diese Zahlen ist jede Aussage über das Abrufverhalten geschätzt.
        "abrufverhalten": client.statistik() if hasattr(client, "statistik") else {},
        "abruf": _abrufzustand(coordinator),
        "abfragemenge": _abfragemenge(coordinator),
        "verbindung": coordinator.verbindung.diagnose(),
        # Nur am InfoWIN Touch: ob Werte über Modbus TCP kommen, Zuordnung der Module und Zähler je Weg.
        "modbus": _modbus(client),
        # Nur am InfoWIN Touch: geschätzter Anteil am Zugriffsprotokoll und Abstand der Abrufe.
        "zugriffsprotokoll": (coordinator.protokoll.diagnose() if coordinator.protokoll else None),
        "entitaeten_nach_typ": dict(sorted(nach_typ.items())),
        "entitaeten_nach_ebene": dict(sorted(nach_ebene.items())),
        # Je Gerät eine Zeile, nicht je Datenpunkt: Sonst füllen die
        # Beschreibungen eines einzigen Geräts die ganze Liste, und die übrigen
        # Anlagenteile stehen gar nicht darin.
        "geraete": async_redact_data(_geraete(beschreibungen), ZU_SCHWAERZEN),
        "meldungen": daten.get("status", {}),
        "stromtarif": _stromtarif(client),
        "wartungsblatt": wartungsblatt(coordinator),
        # Was die Sichtbarkeitsregeln beim Einlesen wegnahmen, je Adresse mit Regel und Schaltwert.
        "wegnahmebericht": getattr(client, "wegnahmebericht", lambda: None)(),
        "beschreibungen": async_redact_data(beschreibungen, ZU_SCHWAERZEN),
        "werte": daten.get("oids", {}),
    }
