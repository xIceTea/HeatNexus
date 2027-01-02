"""Einrichtung der Integration über die Oberfläche.

Ein Konfigurationseintrag bündelt eine Heizungsanlage, die aus mehreren
Steuerungen bestehen kann (z.B. Kesselhaus und Nebengebäude mit je eigener
Adresse). In Home Assistant erscheint das als ein Gerät mit Untergeräten.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import suppress
import ipaddress
import logging
import re
from typing import TYPE_CHECKING, Any, NamedTuple

from homeassistant.config_entries import (
    SOURCE_IGNORE,
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import AbortFlow, UnknownFlow, section
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from . import (
    abrufwahl,
    device_db,
    lagersensor_felder,
    steuerungen,
)
from .blueprints import verfuegbare as verfuegbare_vorlagen
from .client.lon_fehler import LON_KEINE_ANTWORT, MELDUNGEN
from .client.lon_leitung import bridge_antwortet, bridge_port
from .client.lonbridge import geraete_am_bus
from .client.transport import (
    anzeigeadresse,
    hinter_bridge,
    host_trennen,
    netzadresse,
    port_von,
)
from .const import (
    ANLEITUNG_LON_BRIDGE,
    ANLEITUNG_PASSWORT,
    CONF_DASHBOARD,
    CONF_ERSTER_START,
    CONF_KNOTEN,
    CONF_LABEL,
    CONF_LAUFZEIT,
    CONF_PANEL,
    CONF_SPRACHE,
    CONF_SPRACHE_ANLAGE,
    CONF_SYSTEMS,
    CONF_UPDATE_INTERVAL,
    CONF_VERBINDUNG,
    CONF_ZUSATZWERTE,
    DEFAULT_USERNAME,
    DOMAIN,
    GRUPPE_INDIVIDUELL,
    LAUFZEIT_VORGABE,
    LON_PORT,
    MAX_SYSTEMS,
    NUR_BUS_JE_FCT,
    SERVICE_USERNAME,
    SPRACHE_WIE_HEATNEXUS,
    STANDARD_PORT,
    SUBEINTRAG_QUELLE,
    UPDATE_INTERVAL,
    VERBINDUNG_LON,
)
from .energy_pilot import einschalten_vormerken
from .erkennungsstand import ausstehend, laufzeitdaten, stand_vergessen
from .exceptions import CannotConnect, InvalidAuth, NameUnbekannt
from .formulare import (
    ABSCHNITT_PORT,
    adresse_lesen,
    anlagenkennung,
    energy_pilot_praefix,
    modbus_vorschau,
    normalize_options,
    port_abschnitt,
    seriennummern_der_antwort,
    validate_connection,
    wert_lesen,
    zusammenfassung,
    zusatzwerte_feld,
)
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
from .optionsformular import (
    abruffeld,
    allgemein_schema,
    koordinator,
    mit_gemeinsamen,
    modbusfelder,
    system_schema,
    zusatzkandidaten,
)
from .repairs import adresshinweise_entfernen
from .texte import fuellen, gemeinsame_wahl, woerterbuch_der_einrichtung, woerterbuch_zu
from .texte import vorladen as texte_vorladen
from .waermequelle_flow import WaermequelleSubentryFlow

if TYPE_CHECKING:
    from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

_LOGGER = logging.getLogger(__name__)

# Diese Netze nutzt der Webserver der Steuerung intern; im Heimnetz stören sie die Verbindung.
_RESERVIERTE_NETZE = tuple(
    ipaddress.ip_network(n) for n in ("10.254.253.0/24", "10.8.0.0/16", "10.9.0.0/16")
)

# Die Steuerung meldet sich per mDNS als „mb6620 [00:23:43:…]“; die MAC steht in Klammern.
_MAC_IM_NAMEN = re.compile(r"\[([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})\]")


# Unter diesem Dienst meldet sich die LON-Bridge im Heimnetz.
_BRIDGE_DIENST = "_heatnexus-lon._tcp.local."


_ANDERER_ZUGANG = {DEFAULT_USERNAME: SERVICE_USERNAME, SERVICE_USERNAME: DEFAULT_USERNAME}


async def _verbindung_pruefen(
    host: str,
    passwort: str,
    benutzer: str,
    port: int = STANDARD_PORT,
    geraeteinfo: dict | None = None,
) -> tuple[list | None, str]:
    """Die Struktur der Anlage, sonst der Fehlerschlüssel für das Formular."""
    try:
        verbindung = await validate_connection(
            host, passwort, benutzer, port=port, geraeteinfo=geraeteinfo
        )
        return verbindung, ""
    except InvalidAuth:
        return None, "invalid_auth"
    except NameUnbekannt:
        return None, "name_unbekannt"
    except CannotConnect:
        return None, "reserviertes_netz" if _im_reservierten_netz(host) else "cannot_connect"
    except Exception:
        _LOGGER.exception("Unerwarteter Fehler beim Verbinden mit %s", netzadresse(host, port))
        return None, "unknown"


class Anmeldung(NamedTuple):
    """Wie die Anmeldung ausging: Struktur, Fehlerschlüssel, Benutzername, Port und Verbindungsart."""

    struktur: list | None
    fehler: str
    benutzer: str
    port: int
    verbindung: str = ""

    def merkmale(self) -> dict[str, Any]:
        """Was ein Eintrag hinter der LON-Bridge zusätzlich führt; sonst leer."""
        if not self.verbindung:
            return {}
        return {CONF_VERBINDUNG: self.verbindung, CONF_KNOTEN: self.struktur}


async def _an_bridge_anmelden(
    hass: HomeAssistant, host: str, passwort: str, port: int
) -> Anmeldung:
    """Anmeldung an der LON-Bridge und Suche nach den Geräten am Bus."""
    struktur, fehler = None, ""
    try:
        async with steuerungen.bus_freigeben(hass):
            struktur = await geraete_am_bus(host, port, passwort)
    except InvalidAuth:
        fehler = "lon_passwort"
    except NameUnbekannt:
        fehler = "name_unbekannt"
    except CannotConnect as grund:
        schluessel = grund.translation_key or ""
        fehler = schluessel if schluessel in MELDUNGEN else LON_KEINE_ANTWORT
    except Exception:
        _LOGGER.exception("Unerwarteter Fehler an der LON-Bridge %s", netzadresse(host, port))
        fehler = "unknown"
    return Anmeldung(struktur, fehler, DEFAULT_USERNAME, port, VERBINDUNG_LON)


async def _neue_anmelden(
    hass: HomeAssistant,
    host: str,
    passwort: str,
    port: int,
    eigener: str = "",
    geraeteinfo: dict | None = None,
) -> Anmeldung:
    """Eine neue Anlage anmelden; schweigt dort eine Steuerung, darf es eine LON-Bridge sein."""
    am_bus = bridge_port(port)
    # Am Port der Bridge zuerst dort fragen: HTTP versteht sie nicht.
    if port == LON_PORT and await bridge_antwortet(host, am_bus):
        return await _an_bridge_anmelden(hass, host, passwort, am_bus)
    anmeldung = await _anmelden(
        hass, host, passwort, port, eigener=eigener, geraeteinfo=geraeteinfo
    )
    schweigt = anmeldung.fehler in ("cannot_connect", "reserviertes_netz")
    if schweigt and await bridge_antwortet(host, am_bus):
        return await _an_bridge_anmelden(hass, host, passwort, am_bus)
    return anmeldung


async def _anmelden(
    hass: HomeAssistant,
    host: str,
    passwort: str,
    port: int,
    gespeichert: str = DEFAULT_USERNAME,
    eigener: str = "",
    geraeteinfo: dict | None = None,
    *,
    ueber_bus: bool = False,
) -> Anmeldung:
    """An einer Steuerung anmelden, deren Verbindungsart feststeht.

    Ein eingetragener Name gilt allein; sonst folgt auf eine Ablehnung einmal der andere ab Werk.
    """
    if ueber_bus:
        return await _an_bridge_anmelden(hass, host, passwort, port)
    benutzer = eigener or gespeichert
    struktur, fehler = await _verbindung_pruefen(host, passwort, benutzer, port, geraeteinfo)
    anderer = "" if eigener else _ANDERER_ZUGANG.get(benutzer, "")
    if fehler == "invalid_auth" and anderer:
        zweite, zweiter_fehler = await _verbindung_pruefen(
            host, passwort, anderer, port, geraeteinfo
        )
        if not zweiter_fehler:
            return Anmeldung(zweite, "", anderer, port)
    return Anmeldung(struktur, fehler, benutzer, port)


def _im_reservierten_netz(host: str) -> bool:
    """Ob die Adresse in einem Netz liegt, das die Steuerung selbst belegt."""
    try:
        adresse = ipaddress.ip_address(_host_schluessel(host))
    except ValueError:
        return False
    return any(adresse in netz for netz in _RESERVIERTE_NETZE)


def _anzeigename(system: Mapping[str, Any]) -> str:
    """Bezeichnung mit Adresse, wie im Menü; ein anderer Port als 80 steht dabei."""
    adresse = anzeigeadresse(system[CONF_HOST], port_von(system))
    return f"{system.get(CONF_LABEL) or system[CONF_HOST]} ({adresse})"


def _zugang_schema(adresse: str = "", port: int = STANDARD_PORT) -> vol.Schema:
    """Adresse, Port und Passwort einer Steuerung."""
    host = vol.Required(CONF_HOST, default=adresse) if adresse else vol.Required(CONF_HOST)
    return vol.Schema(
        {
            host: str,
            vol.Required(CONF_PASSWORD): str,
            **port_abschnitt(port),
        }
    )


def _anlagenwahl(feld: str, systeme: list[dict[str, Any]], vorwahl: str = "") -> dict:
    """Auswahl der Steuerung eines Eintrags, vorbelegt mit `vorwahl`, sonst mit der ersten."""
    hosts = [s[CONF_HOST] for s in systeme]
    return {
        vol.Required(
            feld, default=vorwahl if vorwahl in hosts else next(iter(hosts), "")
        ): SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=s[CONF_HOST], label=_anzeigename(s)) for s in systeme
                ],
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    }


def _abgewiesene_steuerung(entry: ConfigEntry) -> str:
    """Die Steuerung, die zuletzt die Anmeldung abgewiesen hat; unbekannt leer."""
    daten = laufzeitdaten(entry) or {}
    for host, coordinator in (daten.get("coordinators") or {}).items():
        if isinstance(getattr(coordinator, "last_exception", None), ConfigEntryAuthFailed):
            return host
    if abgewiesen := daten.get("abgewiesen"):
        return min(abgewiesen)
    # Beim Laden abgewiesen: Home Assistant hält den Grund samt Platzhaltern am Eintrag.
    if getattr(entry, "error_reason_translation_key", None) == "anmeldung_abgewiesen":
        return str((entry.error_reason_translation_placeholders or {}).get("anlage") or "")
    return ""


def _namensfeld(
    eingabe: Mapping[str, Any] | None, fehler: str, vorgabe: str = DEFAULT_USERNAME
) -> dict:
    """Das Feld „Benutzername“; es erscheint nach einer abgelehnten Anmeldung und bleibt dann stehen."""
    if fehler != "invalid_auth" and CONF_USERNAME not in (eingabe or {}):
        return {}
    return {vol.Required(CONF_USERNAME, default=vorgabe): str}


def _eigener_name(eingabe: Mapping[str, Any]) -> str:
    """Der eingetragene Benutzername; leer, solange das Formular nicht danach fragt."""
    return str(eingabe.get(CONF_USERNAME) or "").strip()


async def _gleiche_steuerung(
    hass: HomeAssistant, entry: ConfigEntry, host: str, struktur: list
) -> bool:
    """Ob unter der neuen Adresse die Steuerung antwortet, die der Eintrag unter `host` führt.

    Ist ihre Seriennummer unbekannt, darf die Antwort zu keiner anderen Steuerung des Eintrags
    gehören und seiner Kennung nicht widersprechen; meldet die Antwort keine, ist nichts zu prüfen.
    """
    if not (neu := seriennummern_der_antwort(struktur)):
        return True
    nummern = await steuerungen.seriennummern(hass, entry)
    if host in nummern:
        return _gehoert_dazu(entry, host, nummern[host], neu)
    teile = steuerungen.kennungsteile(entry)
    vollstaendig = len(teile) >= len(entry.data.get(CONF_SYSTEMS, []))
    return neu.isdisjoint(nummern.values()) and (not neu.isdisjoint(teile) or not vollstaendig)


def _gehoert_dazu(entry: ConfigEntry, host: str, nummer: str, antwort: set[str]) -> bool:
    """Ob die Antwort von der Steuerung unter `host` stammt, auch nach Zugang oder Tausch eines Moduls."""
    return nummer in antwort or not antwort.isdisjoint(
        steuerungen.laufende_seriennummern(entry, host)
    )


async def _dieselbe_steuerung(
    hass: HomeAssistant, entry: ConfigEntry, host: str, struktur: list
) -> bool:
    """Ob die Seriennummer der Antwort zu dieser Steuerung gehört; ohne Seriennummer gilt das nicht."""
    nummer = (await steuerungen.seriennummern(hass, entry)).get(host)
    return bool(nummer) and _gehoert_dazu(entry, host, nummer, seriennummern_der_antwort(struktur))


def _eintrag_der_steuerung(eintraege: list[ConfigEntry], nummern: set[str]) -> ConfigEntry | None:
    """Der Eintrag, der die Steuerung mit einer dieser Seriennummern schon abfragt."""
    return next(
        (
            e
            for e in eintraege
            if getattr(e, "source", None) != SOURCE_IGNORE
            and (
                not nummern.isdisjoint(steuerungen.kennungsteile(e))
                or any(s.get("kennung") in nummern for s in e.data.get(CONF_SYSTEMS, []))
                or not nummern.isdisjoint(steuerungen.laufende_seriennummern(e))
            )
        ),
        None,
    )


def _ohne_passwort(eingabe: Mapping[str, Any] | None) -> dict[str, Any]:
    """Die Eingaben zum Vorbelegen nach einem Fehler; das Passwort geht nicht zurück an die Seite."""
    return {k: v for k, v in (eingabe or {}).items() if k != CONF_PASSWORD}


def _port_im_feld(eingabe: Mapping[str, Any] | None, port: int) -> int:
    """Steht der Port in der Adresse, bleibt das Feld auf 80; aufgeklappt stünde dort ein falscher."""
    im_feld = {**(eingabe or {}), **(eingabe or {}).get(ABSCHNITT_PORT, {})}.get(CONF_PORT)
    return STANDARD_PORT if im_feld in (None, STANDARD_PORT) else port


def _adresse_zur_meldung(eingabe: Mapping[str, Any], host: str, port: int) -> str:
    """Adresse für die Fehlermeldung; eine ungültige steht so, wie sie eingegeben wurde."""
    return anzeigeadresse(host, port) if host else str(eingabe.get(CONF_HOST, "")).strip()


def _host_schluessel(host: str) -> str:
    """Host ohne Port und Klammern, klein; eine IP-Adresse in ihrer kurzen Form."""
    name = host_trennen(host.strip())[0].lower()
    try:
        return str(ipaddress.ip_address(name))
    except ValueError:
        return name


def _gleicher_host(a: str, b: str) -> bool:
    """Ob zwei Adressen denselben Host nennen; ältere Einträge führen den Port im Host."""
    return _host_schluessel(a) == _host_schluessel(b)


def _erreichbar(entry: ConfigEntry, host: str) -> bool:
    """Ob die Steuerung unter ihrer eingetragenen Adresse zuletzt geantwortet hat."""
    if entry.state is not ConfigEntryState.LOADED:
        return False
    if host in ausstehend(entry):
        return False
    coordinator = ((laufzeitdaten(entry) or {}).get("coordinators") or {}).get(host)
    return coordinator is None or bool(coordinator.last_update_success)


class _Abbrechbar:
    """Ein Ablauf, der nichts mehr speichert, wenn er während einer Prüfung geschlossen wurde."""

    _beendet = False

    @callback
    def async_remove(self) -> None:
        """Home Assistant hat den Ablauf beendet."""
        self._beendet = True

    def _noch_offen(self) -> None:
        """Vor dem Schreiben: Ein geschlossener Ablauf endet hier."""
        if self._beendet:
            raise UnknownFlow


class WindhagerConfigFlow(_Abbrechbar, ConfigFlow, domain=DOMAIN):
    """Fragt Adresse und Zugang, zeigt die Wahl aus der Erkennung und legt den Eintrag an."""

    VERSION = 2
    MINOR_VERSION = 2

    def __init__(self) -> None:
        """Zwischenstand des Dialogs."""
        # Steuerung und Benutzername, mit denen das Formular zuletzt vorbelegt war.
        self._name_vorbelegt = ("", "")
        self._systeme: list[dict[str, Any]] = []
        # Adresse einer im Netz gefundenen Steuerung, vorbelegt im ersten Formular.
        self._gefunden: str = ""
        # Ob die gefundene Adresse beim Prüfen eines Umzugs eine Anmeldung angenommen hat.
        self._umzug_geantwortet: bool = False
        # Port und Name einer im Netz gefundenen LON-Bridge; ihre Adresse steht in `_gefunden`.
        self._bridge: tuple[int, str] = (LON_PORT, "")
        # Antwort und Benutzername der zuletzt angemeldeten Steuerung.
        self._angemeldet: tuple[list, str] = ([], "")

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """Eine Steuerung oder LON-Bridge, die sich per mDNS anmeldet."""
        if discovery_info.type == _BRIDGE_DIENST:
            return await self._bridge_gefunden(discovery_info)
        treffer = _MAC_IM_NAMEN.search(discovery_info.name or "")
        # Ohne MAC im Namen bleibt der Dienstname als Kennung, damit sich der Fund ignorieren lässt.
        kennung = format_mac(treffer.group(1)) if treffer else (discovery_info.name or "").lower()
        return await self._steuerung_gefunden(str(discovery_info.ip_address), kennung)

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        """Eine Steuerung, die per DHCP eine Adresse bezieht."""
        return await self._steuerung_gefunden(
            discovery_info.ip, format_mac(discovery_info.macaddress)
        )

    async def _bridge_gefunden(self, fund: ZeroconfServiceInfo) -> ConfigFlowResult:
        """Eine LON-Bridge zum Koppeln anbieten, außer sie ist schon eingetragen."""
        name = (fund.hostname or fund.name).lower().removesuffix(".").removesuffix(".local")
        host, port = str(fund.ip_address), fund.port or LON_PORT
        await self.async_set_unique_id(name)
        self._abort_if_unique_id_configured()
        if any(
            hinter_bridge(s)
            and port_von(s) == port
            # Der Router hängt dem Namen seine eigene Endung an.
            and (
                (eigener := _host_schluessel(s[CONF_HOST])) == host
                or eigener.partition(".")[0] == name
            )
            for e in self._async_current_entries(include_ignore=False)
            for s in e.data.get(CONF_SYSTEMS, [])
        ):
            return self.async_abort(reason="already_configured")
        self._gefunden, self._bridge = host, (port, name)
        self.context["host"] = netzadresse(host, port)
        kurz = name.removeprefix("heatnexus-lon-")
        self.context["title_placeholders"] = {"name": f"LON-Bridge {kurz}"}
        return await self.async_step_bridge()

    async def async_step_bridge(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Das Passwort der gefundenen LON-Bridge erfragen und sie anmelden."""
        errors: dict[str, str] = {}
        host, (port, name) = self._gefunden, self._bridge
        platzhalter = {"adresse": anzeigeadresse(host, port), "name": name, "eintrag": ""}
        if user_input is not None:
            fehler = await self._steuerung_aufnehmen(
                user_input, host, port, platzhalter, ueber_bus=True
            )
            if not fehler:
                return await self.async_step_fertig()
            if fehler == "steuerung_bekannt" and (
                umzug := await self._fund_umstellen(
                    host, port, user_input[CONF_PASSWORD], ueber_bus=True
                )
            ):
                return umzug
            errors["base"] = fehler
        return self.async_show_form(
            step_id="bridge",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            errors=errors,
            description_placeholders=platzhalter,
        )

    async def _steuerung_gefunden(self, host: str, kennung: str) -> ConfigFlowResult:
        """Bekannte Adresse: nichts tun. Schweigt eine Steuerung, fragen, ob sie umgezogen ist.

        Sonst bietet Home Assistant die Steuerung zur Einrichtung an.
        """
        if kennung:
            await self.async_set_unique_id(kennung)
            self._abort_if_unique_id_configured()
        # Auch ein abgeschalteter Eintrag behält seine Adressen.
        alle = self._async_current_entries(include_ignore=False)
        if any(
            _gleicher_host(str(s.get(CONF_HOST) or ""), host)
            for e in alle
            for s in e.data.get(CONF_SYSTEMS, [])
        ):
            return self.async_abort(reason="already_configured")
        eintraege = self._aktive_eintraege()
        self._gefunden = host
        self.context["host"] = host
        self.context["title_placeholders"] = {"name": host}
        # Name und MAC kann jedes Gerät im Netz vorgeben. Der gespeicherte Zugang
        # geht erst an die neue Adresse, wenn der Nutzer den Umzug bestätigt.
        if any(
            not hinter_bridge(s) and not _erreichbar(e, s[CONF_HOST])
            for e in eintraege
            for s in e.data.get(CONF_SYSTEMS, [])
        ):
            return await self.async_step_umzug()
        return await self.async_step_user()

    async def async_step_umzug(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Fragen, ob die gefundene Steuerung eine umgezogene ist oder eine neue."""
        return self.async_show_menu(
            step_id="umzug",
            menu_options=["umzug_pruefen", "user"],
            description_placeholders={"host": self._gefunden},
        )

    async def async_step_umzug_pruefen(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Bestätigter Umzug: an der neuen Adresse mit dem Zugang der schweigenden Steuerung fragen."""
        if umzug := await self._umzug_nachfuehren(self._aktive_eintraege(), self._gefunden):
            return umzug
        return self.async_abort(
            reason="kein_umzug" if self._umzug_geantwortet else "umzug_nicht_geprueft",
            description_placeholders={"host": self._gefunden},
        )

    def _aktive_eintraege(self) -> list[ConfigEntry]:
        """Die eingerichteten Einträge ohne ignorierte und abgeschaltete."""
        return [e for e in self._async_current_entries(include_ignore=False) if not e.disabled_by]

    def _funde_schliessen(self, adressen: set[str]) -> None:
        """Offene Funde der eben eingerichteten Steuerungen und Bridges schließen."""
        for fund in self._async_in_progress(include_uninitialized=True):
            if fund["flow_id"] != self.flow_id and fund["context"].get("host") in adressen:
                self.hass.config_entries.flow.async_abort(fund["flow_id"])

    async def _umzug_nachfuehren(
        self, eintraege: list[ConfigEntry], host: str
    ) -> ConfigFlowResult | None:
        """Eine verstummte Steuerung, die unter `host` mit ihrer Seriennummer antwortet, zieht um.

        Gefragt wird nur mit dem Zugang einer Steuerung, die gerade nicht antwortet,
        und mit jedem Zugang nur einmal.
        """
        antworten: dict[tuple[str, str], tuple[list | None, str]] = {}
        for entry in eintraege:
            for system in entry.data.get(CONF_SYSTEMS, []):
                if hinter_bridge(system) or _erreichbar(entry, system[CONF_HOST]):
                    continue
                benutzer = system.get(CONF_USERNAME) or DEFAULT_USERNAME
                zugang = (benutzer, system.get(CONF_PASSWORD, ""))
                if zugang not in antworten:
                    antworten[zugang] = await _verbindung_pruefen(host, zugang[1], benutzer)
                struktur, fehler = antworten[zugang]
                self._umzug_geantwortet = self._umzug_geantwortet or not fehler
                self._noch_offen()
                if not fehler and await _dieselbe_steuerung(
                    self.hass, entry, system[CONF_HOST], struktur or []
                ):
                    # Gefunden wird die Steuerung selbst im Heimnetz; dort antwortet sie auf Port 80.
                    return await self._adresse_umstellen(
                        entry,
                        system[CONF_HOST],
                        host,
                        benutzer,
                        STANDARD_PORT,
                        "adresse_nachgefuehrt",
                    )
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Adresse und Zugang einer Steuerung; für jede weitere kommt der Schritt noch einmal."""
        errors: dict[str, str] = {}
        port = STANDARD_PORT
        platzhalter = {
            "adresse": "",
            "eintrag": "",
            "anleitung": ANLEITUNG_PASSWORT,
            "lon_bridge": ANLEITUNG_LON_BRIDGE,
        }
        if user_input is not None:
            host, port, fehler = adresse_lesen(user_input)
            platzhalter["adresse"] = _adresse_zur_meldung(user_input, host, port)
            fehler = fehler or await self._steuerung_aufnehmen(user_input, host, port, platzhalter)
            if not fehler:
                return await self.async_step_fertig()
            if fehler == "steuerung_bekannt" and (
                umzug := await self._fund_umstellen(host, port, user_input[CONF_PASSWORD])
            ):
                return umzug
            errors["base"] = fehler

        schema = _zugang_schema(
            "" if self._systeme else self._gefunden, _port_im_feld(user_input, port)
        ).extend(_namensfeld(user_input, errors.get("base", "")))
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, _ohne_passwort(user_input)),
            errors=errors,
            description_placeholders=platzhalter,
        )

    async def _fund_umstellen(
        self, host: str, port: int, passwort: str, *, ueber_bus: bool = False
    ) -> ConfigFlowResult | None:
        """Eine gefundene, schon eingetragene Steuerung umstellen, wenn ihre alte Adresse nicht mehr gilt."""
        if self._systeme or not _gleicher_host(host, self._gefunden):
            return None
        struktur, benutzer = self._angemeldet
        for entry in self._aktive_eintraege():
            for system in entry.data.get(CONF_SYSTEMS, []):
                alt = system[CONF_HOST]
                # Der Wechsel von der LON-Bridge auf das Netzwerk ist ein neuer Eintrag.
                if hinter_bridge(system) != ueber_bus or not await _dieselbe_steuerung(
                    self.hass, entry, alt, struktur
                ):
                    continue
                if ueber_bus:
                    gilt_noch = await bridge_antwortet(alt, port_von(system))
                else:
                    dort, fehler = await _verbindung_pruefen(
                        alt, passwort, benutzer, port_von(system)
                    )
                    gilt_noch = not fehler and await _dieselbe_steuerung(
                        self.hass, entry, alt, dort or []
                    )
                self._noch_offen()
                if gilt_noch:
                    return None
                return await self._adresse_umstellen(
                    entry, alt, host, benutzer, port, "adresse_nachgefuehrt", passwort
                )
        return None

    async def _steuerung_aufnehmen(
        self,
        eingabe: Mapping[str, Any],
        host: str,
        port: int,
        platzhalter: dict[str, str],
        *,
        ueber_bus: bool = False,
    ) -> str:
        """Die Steuerung anmelden, erkennen und in den Ablauf nehmen; sonst der Fehlerschlüssel."""
        # Koordinatoren und Optionen liegen je Adresse; ein anderer Port reicht nicht zur Unterscheidung.
        if any(_gleicher_host(s[CONF_HOST], host) for s in self._systeme):
            return "already_configured"
        passwort = eingabe[CONF_PASSWORD]
        info: dict = {}
        if ueber_bus:
            anmeldung = await _an_bridge_anmelden(self.hass, host, passwort, port)
        else:
            anmeldung = await _neue_anmelden(
                self.hass, host, passwort, port, _eigener_name(eingabe), info
            )
        if anmeldung.fehler:
            return anmeldung.fehler
        port, benutzer = anmeldung.port, anmeldung.benutzer
        await self.hass.async_add_executor_job(texte_vorladen)
        struktur = anmeldung.struktur or []
        kennung = anlagenkennung(struktur)
        self._angemeldet = (struktur, benutzer)
        if (vergeben := self._vergeben_an(seriennummern_der_antwort(struktur))) is not None:
            platzhalter["eintrag"] = vergeben
            return "steuerung_bekannt"
        merkmale = anmeldung.merkmale()
        praefix = None if merkmale else energy_pilot_praefix(struktur)
        self._systeme.append(
            {
                CONF_LABEL: self._bezeichnung(len(self._systeme) + 1),
                CONF_HOST: host,
                CONF_PORT: port,
                CONF_USERNAME: benutzer,
                CONF_PASSWORD: passwort,
                "kennung": kennung,
                "struktur": struktur,
                "geraeteinfo": info,
                "modbus": (None, None)
                if merkmale
                else await modbus_vorschau(host, passwort, benutzer, port, struktur, info),
                "energy_pilot": praefix,
                # `60/5` Energy Pilot aktivieren: nur 0 führt zum Haken, 1 zum Hinweis.
                "energy_pilot_wert": await wert_lesen(
                    host, passwort, benutzer, port, f"{praefix}/60/5/0"
                )
                if praefix
                else None,
                **merkmale,
            }
        )
        return ""

    def _bezeichnung(self, nummer: int) -> str:
        """Die Bezeichnung ohne eigene Eingabe, in der Sprache von HeatNexus wie jeder Gerätename."""
        return fuellen(woerterbuch_der_einrichtung(self.hass)("Anlage {nummer}"), nummer=nummer)

    def _vergeben_an(self, nummern: set[str]) -> str | None:
        """Titel des Eintrags oder Bezeichnung im Ablauf, die eine dieser Seriennummern schon führt."""
        if eintrag := _eintrag_der_steuerung(
            self._async_current_entries(include_ignore=False), nummern
        ):
            return eintrag.title
        return next(
            (s[CONF_LABEL] for s in self._systeme if s.get("kennung") in nummern),
            None,
        )

    async def async_step_fertig(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Zeigen, was erkannt und gewählt wurde; danach der Eintrag oder eine weitere Steuerung."""
        system = self._systeme[-1]
        vorgabe = self._bezeichnung(len(self._systeme))
        if user_input is not None:
            system[CONF_LABEL] = (user_input.get(CONF_LABEL) or "").strip() or vorgabe
            system["einschalten"] = bool(user_input.get("energy_pilot"))
            if user_input.get("weitere"):
                return await self.async_step_user()
            return await self._eintrag_anlegen()

        if not device_db.geladen():
            await self.hass.async_add_executor_job(device_db.preload)
        abschnitte, platzhalter = zusammenfassung(system, woerterbuch_der_einrichtung(self.hass))
        felder: dict[Any, Any] = {
            vol.Optional(CONF_LABEL, description={"suggested_value": vorgabe}): str,
            **{vol.Optional(name): section(vol.Schema({})) for name in abschnitte},
        }
        if system["energy_pilot_wert"] == "0":
            felder[vol.Required("energy_pilot", default=False)] = bool
        if len(self._systeme) < MAX_SYSTEMS:
            felder[vol.Required("weitere", default=False)] = bool
        return self.async_show_form(
            step_id="fertig",
            data_schema=vol.Schema(felder),
            description_placeholders={**platzhalter, "vorgabe": vorgabe},
        )

    async def _eintrag_anlegen(self) -> ConfigFlowResult:
        """Den Eintrag anlegen; ein Haken am Energy Pilot wirkt erst nach dem Laden."""
        # Bis hierher gilt nach einem Fund dessen MAC; nur mit ihr bleibt „Ignorieren“ wirksam.
        await self.async_set_unique_id(
            steuerungen.kennung_des_eintrags(self._systeme), raise_on_progress=False
        )
        self._abort_if_unique_id_configured()
        # Ein zweites Fenster kann eine der Steuerungen inzwischen eingerichtet haben.
        eintraege = self._async_current_entries(include_ignore=False)
        nummern = {s["kennung"] for s in self._systeme if s["kennung"]}
        if _eintrag_der_steuerung(eintraege, nummern):
            return self.async_abort(reason="already_configured")
        self._funde_schliessen(
            {
                netzadresse(s[CONF_HOST], s[CONF_PORT]) if hinter_bridge(s) else s[CONF_HOST]
                for s in self._systeme
            }
        )
        einschalten_vormerken(
            self.hass,
            self.unique_id or "",
            {s[CONF_HOST]: s["energy_pilot"] for s in self._systeme if s["einschalten"]},
        )
        name = woerterbuch_der_einrichtung(self.hass)("Heizung")
        zugang = (CONF_LABEL, CONF_HOST, CONF_PORT, CONF_USERNAME, CONF_PASSWORD, "kennung")
        merkmale = (CONF_VERBINDUNG, CONF_KNOTEN)
        # Mehrere Einträge unterscheidet der Name der ersten Steuerung.
        vergeben = any(e.title == name for e in eintraege)
        return self.async_create_entry(
            title=f"{name} · {self._systeme[0][CONF_LABEL]}" if vergeben else name,
            data={
                CONF_NAME: name,
                CONF_SYSTEMS: [
                    {feld: s[feld] for feld in (*zugang, *merkmale) if feld in s}
                    for s in self._systeme
                ],
            },
            options={
                CONF_UPDATE_INTERVAL: UPDATE_INTERVAL,
                # Fehlt der Schlüssel, gilt „an“; so behalten bestehende Einträge ihr Dashboard.
                CONF_DASHBOARD: False,
                CONF_PANEL: True,
                CONF_ERSTER_START: True,
                # Mit beiden Sprachfeldern gilt der Eintrag nicht als Altbestand für die Umstellung.
                CONF_SPRACHE: gemeinsame_wahl(self.hass),
                CONF_SPRACHE_ANLAGE: SPRACHE_WIE_HEATNEXUS,
                # Dieselben Schlüssel schreibt das Speichern der Optionen; sonst lüde es neu.
                **{
                    s[CONF_HOST]: {**normalize_options({}), CONF_LAUFZEIT: LAUFZEIT_VORGABE}
                    for s in self._systeme
                },
            },
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Nach abgelehnter Anmeldung ein neues Passwort erfragen."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Passwort einer Anlage erneuern."""
        entry = self._get_reauth_entry()
        systeme = entry.data.get(CONF_SYSTEMS, [])
        errors: dict[str, str] = {}
        adresse = ""
        namensfeld: dict = {}

        if user_input is not None:
            host = user_input[CONF_HOST]
            user_input = self._ohne_fremden_namen(user_input, host)
            system = next((s for s in systeme if s[CONF_HOST] == host), {})
            gespeichert = system.get(CONF_USERNAME) or DEFAULT_USERNAME
            adresse = anzeigeadresse(host, port_von(system))
            anmeldung = await _anmelden(
                self.hass,
                host,
                user_input[CONF_PASSWORD],
                port_von(system),
                gespeichert,
                _eigener_name(user_input),
                ueber_bus=hinter_bridge(system),
            )
            fehler, benutzer = anmeldung.fehler, anmeldung.benutzer
            self._noch_offen()
            if fehler:
                errors["base"] = fehler
                namensfeld = self._namensfeld_zu(host, user_input, fehler, gespeichert)
            else:
                neu = [
                    (
                        {**s, CONF_USERNAME: benutzer, CONF_PASSWORD: user_input[CONF_PASSWORD]}
                        if s[CONF_HOST] == host
                        else s
                    )
                    for s in systeme
                ]
                return self._uebernehmen_und_beenden(entry, {**entry.data, CONF_SYSTEMS: neu})

        schema = vol.Schema(
            {
                **_anlagenwahl(CONF_HOST, systeme, _abgewiesene_steuerung(entry)),
                **namensfeld,
                vol.Required(CONF_PASSWORD): str,
            }
        )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(schema, _ohne_passwort(user_input)),
            errors=errors,
            description_placeholders={"adresse": adresse},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Adresse, Port und Passwort einer Anlage ändern.

        Nötig, wenn die Anlage im Netz umzieht oder über eine Weiterleitung erreichbar wird.
        Geräte und Entitäten bleiben erhalten, weil ihre Kennungen an den Seriennummern hängen.
        """
        entry = self._get_reconfigure_entry()
        systeme = entry.data.get(CONF_SYSTEMS, [])
        errors: dict[str, str] = {}
        adresse = ""
        namensfeld: dict = {}

        if user_input is not None:
            alt = user_input["anlage"]
            user_input = self._ohne_fremden_namen(user_input, alt)
            neu_host, port, fehler = adresse_lesen(user_input)
            adresse = _adresse_zur_meldung(user_input, neu_host, port)
            system = next((s for s in systeme if s[CONF_HOST] == alt), {})
            if hinter_bridge(system):
                port = bridge_port(port)
            gespeichert = system.get(CONF_USERNAME) or DEFAULT_USERNAME
            benutzer = _eigener_name(user_input) or gespeichert
            # Ein leeres Feld lässt das gespeicherte Passwort stehen.
            zugang = {
                **system,
                CONF_PASSWORD: user_input.get(CONF_PASSWORD) or system.get(CONF_PASSWORD, ""),
            }
            if not fehler and (neu_host, port, benutzer, zugang[CONF_PASSWORD]) == (
                alt,
                port_von(system),
                gespeichert,
                system.get(CONF_PASSWORD, ""),
            ):
                return self.async_abort(reason="unveraendert")
            if not fehler:
                fehler, benutzer = await self._neue_adresse_pruefen(
                    entry, zugang, neu_host, port, _eigener_name(user_input)
                )
                self._noch_offen()
            if fehler:
                errors["base"] = fehler
                namensfeld = self._namensfeld_zu(alt, user_input, fehler, gespeichert)
            else:
                return await self._adresse_umstellen(
                    entry, alt, neu_host, benutzer, port, passwort=zugang[CONF_PASSWORD]
                )

        if user_input is None:
            port = port_von(systeme[0]) if len(systeme) == 1 else STANDARD_PORT
        # Bei mehreren steht 80 da; hat eine Steuerung einen anderen Port, muss das Feld zu sehen sein.
        anderer = any(port_von(s) != STANDARD_PORT for s in systeme)
        schema = vol.Schema(
            {
                **_anlagenwahl("anlage", systeme),
                vol.Required(CONF_HOST): str,
                **namensfeld,
                vol.Optional(CONF_PASSWORD): str,
                **port_abschnitt(
                    _port_im_feld(user_input, port) if errors else port, offen=anderer
                ),
            }
        )
        # Mit nur einer Steuerung vorbelegt, damit das Nachtragen des Ports kein Abtippen verlangt.
        # Bei mehreren passte die Vorbelegung nicht zur Auswahl.
        vorschlag = {CONF_HOST: systeme[0][CONF_HOST]} if len(systeme) == 1 else {}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                schema, _ohne_passwort(user_input) or vorschlag
            ),
            errors=errors,
            description_placeholders={"adresse": adresse},
        )

    def _namensfeld_zu(
        self, host: str, eingabe: Mapping[str, Any], fehler: str, gespeichert: str
    ) -> dict:
        """Das Feld „Benutzername“ zur gewählten Steuerung, vorbelegt mit ihrem gespeicherten Namen."""
        self._name_vorbelegt = (host, eingabe.get(CONF_USERNAME) or gespeichert)
        return _namensfeld(eingabe, fehler, gespeichert)

    def _ohne_fremden_namen(self, eingabe: dict[str, Any], host: str) -> dict[str, Any]:
        """Ein Name, der für eine andere Steuerung vorbelegt war, gilt nicht für die jetzt gewählte."""
        fuer, name = self._name_vorbelegt
        if host == fuer or eingabe.get(CONF_USERNAME) != name:
            return eingabe
        return {k: v for k, v in eingabe.items() if k != CONF_USERNAME}

    async def _neue_adresse_pruefen(
        self,
        entry: ConfigEntry,
        system: Mapping[str, Any],
        neu_host: str,
        port: int,
        eigener: str,
    ) -> tuple[str, str]:
        """Fehlerschlüssel für eine neue Adresse, leer, wenn sie passt; dazu der gültige Benutzername."""
        alt = system.get(CONF_HOST)
        gespeichert = system.get(CONF_USERNAME) or DEFAULT_USERNAME
        if neu_host != alt and any(s[CONF_HOST] == neu_host for s in entry.data[CONF_SYSTEMS]):
            return "already_configured", gespeichert
        anmeldung = await _anmelden(
            self.hass,
            neu_host,
            system.get(CONF_PASSWORD, ""),
            port,
            gespeichert,
            eigener,
            ueber_bus=hinter_bridge(system),
        )
        fehler = anmeldung.fehler
        if not fehler and not await _gleiche_steuerung(
            self.hass, entry, str(alt or ""), anmeldung.struktur or []
        ):
            fehler = "andere_steuerung"
        return fehler, anmeldung.benutzer

    async def _adresse_umstellen(
        self,
        entry: ConfigEntry,
        alt: str,
        neu_host: str,
        benutzer: str,
        port: int = STANDARD_PORT,
        grund: str = "",
        passwort: str | None = None,
    ) -> ConfigFlowResult:
        """Adresse, Port, Zugang und Optionen umschreiben; was an der alten Adresse hing, entfällt."""
        neue = {CONF_HOST: neu_host, CONF_PORT: port, CONF_USERNAME: benutzer}
        if passwort is not None:
            neue[CONF_PASSWORD] = passwort
        async with steuerungen.sperre(self.hass):
            self._noch_offen()
            systeme = entry.data.get(CONF_SYSTEMS, [])
            hosts = {s[CONF_HOST] for s in systeme}
            # Ein zweiter Ablauf kann die Steuerung während der Prüfung schon umgestellt haben.
            if alt not in hosts or neu_host in hosts - {alt}:
                return self.async_abort(reason="already_configured")
            umzuege = []
            if neu_host != alt:
                await steuerungen.reste_beiseitelegen(self.hass, entry, neu_host)
                umzuege = await steuerungen.archive_kopieren(self.hass, entry, alt, neu_host)
                # Ab hier ohne Pause bis zum Schreiben: Eine geänderte Quelle lädt schon neu.
                self._laufendes_umstellen(entry, alt, neu_host)
            # Die Optionen sind je Adresse abgelegt und ziehen mit um.
            optionen = dict(entry.options)
            if alt in optionen:
                optionen[neu_host] = optionen.pop(alt)
            neu = [s | neue if s[CONF_HOST] == alt else s for s in systeme]
            ergebnis = self._uebernehmen_und_beenden(
                entry, {**entry.data, CONF_SYSTEMS: neu}, grund, options=optionen
            )
            # Erst jetzt gilt die neue Adresse; bis hierher lag alles auch noch unter der alten.
            for umzug in umzuege:
                await umzug.abschliessen()
            if neu_host != alt:
                with suppress(OSError):
                    vorher = next(s for s in systeme if s[CONF_HOST] == alt)
                    await stand_vergessen(self.hass, entry, vorher)
            return ergebnis

    def _laufendes_umstellen(self, entry: ConfigEntry, alt: str, neu_host: str) -> None:
        """Umfang, Hinweise und Wärmequellen auf die neue Adresse umstellen."""
        # Der geladene Umfang zieht mit, sonst gilt die alte Adresse als abgewählt.
        umfang = (laufzeitdaten(entry) or {}).get("umfang")
        if isinstance(umfang, dict) and alt in umfang:
            umfang[neu_host] = umfang.pop(alt)
        adresshinweise_entfernen(self.hass, entry.entry_id, alt)
        self._quellen_umstellen(entry, alt, neu_host)

    def _quellen_umstellen(self, entry: ConfigEntry, alt: str, neu_host: str) -> None:
        """Die Wärmequellen der Anlage an die neue Adresse hängen."""
        for sub in (entry.subentries or {}).values():
            if sub.subentry_type == SUBEINTRAG_QUELLE and (sub.data or {}).get(CONF_HOST) == alt:
                self.hass.config_entries.async_update_subentry(
                    entry, sub, data={**sub.data, CONF_HOST: neu_host}
                )

    def _uebernehmen_und_beenden(
        self, entry: ConfigEntry, daten: Mapping[str, Any], grund: str = "", **optionen: Any
    ) -> ConfigFlowResult:
        """Daten und Optionen in einem Schritt schreiben und den Eintrag einmal neu laden.

        Ein geladener Eintrag lädt über seinen Update-Listener neu; nur ohne ihn lädt der Ablauf.
        """
        grund = grund or (
            "reconfigure_successful" if self.source == SOURCE_RECONFIGURE else "reauth_successful"
        )
        if not entry.update_listeners:
            return self.async_update_reload_and_abort(entry, data=daten, reason=grund, **optionen)
        if not self.hass.config_entries.async_update_entry(entry, data=daten, **optionen):
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return self.async_abort(reason=grund)

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> WindhagerOptionsFlow:
        """Optionen dieser Integration."""
        return WindhagerOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Eine Wärmequelle wird als eigenes Gerät hinzugefügt."""
        return {SUBEINTRAG_QUELLE: WaermequelleSubentryFlow}


def _steuerung_auswahl(systeme: list[dict[str, Any]]) -> vol.Schema:
    """Eine Steuerung des Eintrags, beschriftet mit Bezeichnung und Adresse."""
    optionen = [SelectOptionDict(value=s[CONF_HOST], label=_anzeigename(s)) for s in systeme]
    return vol.Schema(
        {
            vol.Required(CONF_HOST): SelectSelector(
                SelectSelectorConfig(options=optionen, mode=SelectSelectorMode.DROPDOWN)
            )
        }
    )


class WindhagerOptionsFlow(_Abbrechbar, OptionsFlow):
    """Umfang je Anlage und Abfrageintervall nachträglich ändern."""

    def __init__(self) -> None:
        """Zwischenstand."""
        self._host: str | None = None
        # Die Steuerungen in der Reihenfolge des gezeigten Menüs.
        self._menue: list[str] = []
        # Anlage und geprüfte Eingabe, während der zweite Schritt für die
        # Einzelwerte offen ist.
        self._offen: tuple[str, Steuerungseingabe] | None = None

    def _systeme(self) -> list[dict[str, Any]]:
        return self.config_entry.data.get(CONF_SYSTEMS, [])

    def _system(self, host: str) -> dict[str, Any]:
        """Die Steuerung mit dieser Adresse; ein zweites Fenster kann sie inzwischen entfernt haben."""
        system = next((s for s in self._systeme() if s[CONF_HOST] == host), None)
        if system is None:
            raise AbortFlow("steuerung_fehlt")
        return system

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Auswahl: allgemeine Einstellungen oder eine bestimmte Anlage."""
        systeme = self._systeme()
        self._menue = [s[CONF_HOST] for s in systeme]
        # Das Menü erscheint auch bei einer einzigen Anlage, sonst wären die
        # allgemeinen Einstellungen nach der Einrichtung nicht mehr erreichbar.
        # Die Beschriftungen kommen aus translations/ in der Sprache des Nutzers.
        einzeln = len(systeme) <= MAX_SYSTEMS
        anlagen = [f"anlage_{i}" for i in range(len(systeme))] if einzeln else ["steuerung_waehlen"]
        auswahl = ["allgemein", *anlagen]
        if len(systeme) < MAX_SYSTEMS:
            auswahl.append("steuerung_neu")
        # Die letzte Steuerung bleibt; eine ganze Heizung entfernt man mit dem Eintrag.
        if len(systeme) > 1:
            auswahl.append("steuerung_entfernen")
        return self.async_show_menu(
            step_id="init",
            menu_options=auswahl,
            # translations/ führt Zeilen bis MAX_SYSTEMS; ältere Einträge mit mehr Steuerungen
            # wählen sie in einem eigenen Schritt.
            description_placeholders={
                f"anlage_{i}": _anzeigename(system) for i, system in enumerate(systeme) if einzeln
            },
        )

    async def async_step_steuerung_waehlen(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Die Steuerung wählen, deren Einstellungen folgen."""
        if user_input is not None:
            self._host = user_input[CONF_HOST]
            return await self.async_step_system()
        return self.async_show_form(
            step_id="steuerung_waehlen", data_schema=_steuerung_auswahl(self._systeme())
        )

    async def async_step_steuerung_neu(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Eine weitere Steuerung an den Eintrag hängen; danach lädt er neu."""
        errors: dict[str, str] = {}
        port = STANDARD_PORT
        platzhalter = {
            "adresse": "",
            "eintrag": "",
            "anleitung": ANLEITUNG_PASSWORT,
            "lon_bridge": ANLEITUNG_LON_BRIDGE,
        }
        if user_input is not None:
            host, port, fehler = adresse_lesen(user_input)
            platzhalter["adresse"] = _adresse_zur_meldung(user_input, host, port)
            if fehler:
                errors["base"] = fehler
            elif any(s[CONF_HOST] == host for s in self._systeme()):
                errors["base"] = "already_configured"
            else:
                anmeldung = await _neue_anmelden(
                    self.hass, host, user_input[CONF_PASSWORD], port, _eigener_name(user_input)
                )
                fehler, struktur = anmeldung.fehler, anmeldung.struktur
                self._noch_offen()
                vorhanden = _eintrag_der_steuerung(
                    self.hass.config_entries.async_entries(DOMAIN),
                    seriennummern_der_antwort(struktur),
                )
                if fehler:
                    errors["base"] = fehler
                elif vorhanden is not None:
                    errors["base"] = "steuerung_eingerichtet"
                    platzhalter["eintrag"] = vorhanden.title
                else:
                    neu = {
                        CONF_LABEL: (user_input.get(CONF_LABEL) or "").strip() or host,
                        CONF_HOST: host,
                        CONF_PORT: anmeldung.port,
                        CONF_USERNAME: anmeldung.benutzer,
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        "kennung": anlagenkennung(struktur or []),
                        **anmeldung.merkmale(),
                    }
                    await steuerungen.hinzufuegen(self.hass, self.config_entry, neu)
                    return self.async_abort(reason="steuerung_hinzugefuegt")
        return self.async_show_form(
            step_id="steuerung_neu",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Optional(CONF_LABEL): str})
                .extend(_zugang_schema(port=_port_im_feld(user_input, port)).schema)
                .extend(_namensfeld(user_input, errors.get("base", ""))),
                _ohne_passwort(user_input),
            ),
            errors=errors,
            description_placeholders=platzhalter,
        )

    async def async_step_steuerung_entfernen(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Die Steuerung wählen, die mit allem, was an ihr hängt, entfernt wird."""
        systeme = self._systeme()
        if len(systeme) < 2:
            return self.async_abort(reason="letzte_steuerung")
        if user_input is not None:
            self._host = user_input[CONF_HOST]
            return await self.async_step_steuerung_entfernen_bestaetigen()
        return self.async_show_form(
            step_id="steuerung_entfernen", data_schema=_steuerung_auswahl(systeme)
        )

    async def async_step_steuerung_entfernen_bestaetigen(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Aufzählen, was mitgeht; erst der Haken entfernt die Steuerung."""
        host = self._host or ""
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("verstanden"):
                await steuerungen.entfernen(self.hass, self.config_entry, host)
                return self.async_abort(reason="steuerung_entfernt")
            errors["base"] = "bestaetigung_fehlt"
        folgen = await steuerungen.folgen(self.hass, self.config_entry, host)
        system = next((s for s in self._systeme() if s[CONF_HOST] == host), {CONF_HOST: host})
        # Mit Automatik nennt ein eigener Text die Rücknahme ihrer Eingriffe.
        return self.async_show_form(
            step_id="steuerung_entfernen_automatik"
            if folgen.automatiken
            else "steuerung_entfernen_bestaetigen",
            data_schema=vol.Schema({vol.Required("verstanden", default=False): bool}),
            errors=errors,
            description_placeholders={
                "anlage": _anzeigename(system),
                "geraete": str(folgen.geraete),
                "automatiken": ", ".join(folgen.automatiken) or "–",
                "quellen": ", ".join(folgen.quellen) or "–",
            },
        )

    async def async_step_steuerung_entfernen_automatik(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Dieselbe Bestätigung wie ohne Automatik."""
        return await self.async_step_steuerung_entfernen_bestaetigen(user_input)

    async def async_step_allgemein(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Abfrageintervall für alle Anlagen."""
        options = dict(self.config_entry.options)
        # Die Vorlagen liegen als Dateien; gelesen wird außerhalb der Ereignisschleife.
        vorlagen = await self.hass.async_add_executor_job(verfuegbare_vorlagen)
        nutzer = await waehlbare_nutzer(self.hass)
        if user_input is not None:
            options = mit_gemeinsamen(self.hass, options)
            allgemein_uebernehmen(options, user_input, vorlagen, nutzer)
            sprache_verteilen(self.hass, self.config_entry, options[CONF_SPRACHE])
            gemeinsames_verteilen(self.hass, self.config_entry, options)
            return self.async_create_entry(data=options)

        schema, intervall = allgemein_schema(self.hass, self.config_entry, vorlagen, nutzer)
        return self.async_show_form(
            step_id="allgemein",
            data_schema=schema,
            description_placeholders=abrufwahl.einstelltakt(intervall),
        )

    async def async_step_system(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Bedienebenen und Zugang einer Anlage.

        Der Zugang steht hier, weil man ihn hier sucht: Er bestimmt zusammen
        mit den Bedienebenen, welche Datenpunkte die Anlage überhaupt
        herausgibt. Über *Neu konfigurieren* ist er ebenfalls erreichbar –
        dort zusammen mit der Adresse.
        """
        options = dict(self.config_entry.options)
        host = self._host or ""
        system = self._system(host)
        je_anlage = options.get(host) or {}

        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = self._lagerfehler(host, je_anlage, options, user_input)
            if not fehler:
                return await self._system_speichern(host, je_anlage, options, user_input)

        label = system.get(CONF_LABEL) or host
        abruffeld, abruftext = self._abruf(host)
        modbusfelder, modbustext = self._modbusfelder(host, je_anlage)
        schema = system_schema(self.config_entry, host, abruffeld, modbusfelder)
        if fehler:
            schema = self.add_suggested_values_to_schema(schema, user_input)
        nur_bus = self._nur_bus(host)
        return self.async_show_form(
            # Mit Werten, die nur der Bus liefert, nennt ein eigener Text sie.
            step_id="system_bus" if nur_bus else "system",
            data_schema=schema,
            errors=fehler,
            description_placeholders={
                "anlage": f"{label} ({anzeigeadresse(host, port_von(system))})".strip(),
                **({"begriffe": nur_bus} if nur_bus else {}),
                **abruftext,
                **modbustext,
            },
        )

    async def async_step_system_bus(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Derselbe Schritt an einer Anlage mit Werten nur über den Bus."""
        return await self.async_step_system(user_input)

    def _kessel(self, host: str) -> dict[str, str]:
        """Die Kessel, für die das Formular Felder zum Lager hat."""
        return lagersensor_felder.kessel_von(koordinator(self.config_entry, host))

    def _lagerfehler(
        self, host: str, je_anlage: Mapping[str, Any], options: Mapping[str, Any], user_input: dict
    ) -> dict[str, str]:
        """Die Meldung zu einem Sensor am Lager an seinem Feld."""
        kessel = self._kessel(host)
        neu: dict[str, Any] = {}
        lagersensor_felder.uebernehmen(je_anlage, neu, user_input, list(kessel))
        kuenftig = {**options, host: neu}
        gefunden = lagersensor_felder.fehler(self.hass, self.config_entry, kuenftig, host, kessel)
        return {gefunden[1]: gefunden[0]} if gefunden else {}

    async def _system_speichern(
        self, host: str, je_anlage: Mapping[str, Any], options: dict[str, Any], user_input: dict
    ) -> ConfigFlowResult:
        """Die Eingaben des Schritts „Steuerung“ übernehmen; mit „Individuell“ folgt ein zweiter."""
        kandidaten = zusatzkandidaten(self.config_entry, host)
        eingabe = steuerung_lesen(je_anlage, user_input, kandidaten, list(self._kessel(host)))
        if GRUPPE_INDIVIDUELL in eingabe.gruppen:
            # Der zweite Schritt zeigt die Einzelwerte, vorbelegt mit dem,
            # was die Gruppen ergeben.
            self._offen = (host, eingabe)
            return await self.async_step_zusatzwerte()
        steuerungen_uebernehmen(self.hass, self.config_entry, {host: eingabe}, options)
        return self.async_create_entry(data=options)

    def _modbusfelder(self, host: str, je_anlage: Mapping[str, Any]) -> tuple[dict, dict[str, str]]:
        """Felder und Platzhalter zu Modbus TCP."""
        return modbusfelder(self.config_entry, host, je_anlage)

    def _abruf(self, host: str) -> tuple[dict, dict[str, str]]:
        """Feld und Platzhalter zum Abruf."""
        return abruffeld(self.config_entry, host)

    def _nur_bus(self, host: str) -> str:
        """Was die Baureihen dieser Anlage nur über den LON-Bus hergeben, als Aufzählung.

        Ohne die Aufzählung bliebe im Dialog eine Sammelaussage stehen, die an
        der einen Anlage zutrifft und an der nächsten nicht.
        """
        client = getattr(koordinator(self.config_entry, host), "client", None)
        # Ohne Adressraum, etwa am InfoWIN Touch, kommt über den Bus nichts.
        if not getattr(client, "mit_adressraum", True):
            return ""
        beschreibungen = getattr(client, "devices", []) or []
        typen = {d.get("fct_type") for d in beschreibungen}
        begriffe: list[str] = []
        for fct_type in sorted(t for t in typen if isinstance(t, int)):
            begriffe.extend(NUR_BUS_JE_FCT.get(fct_type, ()))
        einmalig = list(dict.fromkeys(begriffe))
        if not einmalig:
            return ""
        # Die Begriffe sind Namen von Werten und folgen der Sprache von HeatNexus.
        uebersetzt = woerterbuch_zu(self)
        return ", ".join(uebersetzt(b) for b in einmalig)

    async def async_step_zusatzwerte(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Einzelne abgeleitete Werte ankreuzen."""
        host, eingabe = self._offen
        self._system(host)
        kandidaten = zusatzkandidaten(self.config_entry, host)
        if user_input is not None:
            options = dict(self.config_entry.options)
            gewaehlt = user_input.get(CONF_ZUSATZWERTE, [])
            eingabe = mit_einzelwerten(eingabe, kandidaten, gewaehlt)
            steuerungen_uebernehmen(self.hass, self.config_entry, {host: eingabe}, options)
            return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="zusatzwerte",
            data_schema=vol.Schema(
                zusatzwerte_feld(kandidaten, eingabe.optionen[CONF_ZUSATZWERTE])
            ),
        )

    def __getattr__(self, name: str):
        """Nummerierte Schritte des Menüs bereitstellen.

        Das Menü führt eine Zeile je Anlage; feste Methoden würden deren Zahl
        begrenzen und bei einer mehr mit „unbekannter Schritt" abbrechen.
        """
        for praefix, ziel in (("async_step_anlage_", self._anlage),):
            if not name.startswith(praefix):
                continue
            rest = name.removeprefix(praefix)
            if not rest.isdigit():
                break

            async def schritt(user_input=None, _ziel=ziel, _index=int(rest)) -> ConfigFlowResult:
                return await _ziel(_index, user_input)

            return schritt
        raise AttributeError(name)

    async def _anlage(self, index: int, user_input) -> ConfigFlowResult:
        """Menüauswahl auf den gemeinsamen Schritt lenken."""
        self._host = self._menue[index] if index < len(self._menue) else None
        return await self.async_step_system(user_input)
