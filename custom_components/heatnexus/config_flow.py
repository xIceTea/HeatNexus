"""Einrichtung der Integration über die Oberfläche.

Ein Konfigurationseintrag bündelt eine Heizungsanlage, die aus mehreren
Steuerungen bestehen kann (z.B. Kesselhaus und Nebengebäude mit je eigener
Adresse). In Home Assistant erscheint das als ein Gerät mit Untergeräten.
"""

from __future__ import annotations

from collections.abc import Mapping
import ipaddress
import logging
import re
from typing import TYPE_CHECKING, Any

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
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    LabelSelector,
    LabelSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
import voluptuous as vol

from . import (
    abruflage,
    abrufwahl,
    aufnehmen,
    device_db,
    protokoll,
    sparbestand,
    steuerungen,
    stromtarif_takt,
)
from .blueprints import verfuegbare as verfuegbare_vorlagen
from .client.abrufumfang import schaetzung
from .client.gemeinsam import ist_touch, profil_ohne_wahl
from .client.transport import host_trennen, netzadresse, port_von
from .const import (
    ABRUF_FELDER,
    BEFUND_UMZUG,
    CONF_ABRUF,
    CONF_AUSSENTEMPERATUR,
    CONF_COUNT,
    CONF_DASHBOARD,
    CONF_HEIZRAUM,
    CONF_HILFE,
    CONF_IDS_ANPASSEN,
    CONF_LABEL,
    CONF_MARKEN,
    CONF_MARKEN_STATUS,
    CONF_MELDUNG_EINLESEN,
    CONF_PANEL,
    CONF_SPRACHE,
    CONF_SPRACHE_ANLAGE,
    CONF_STARTWERTE,
    CONF_STOERUNG_ZURUECKSETZEN,
    CONF_STROMTARIF,
    CONF_STROMTARIF_QUELLE,
    CONF_SYSTEMS,
    CONF_UPDATE_INTERVAL,
    CONF_VORLAGEN,
    CONF_ZUSATZGRUPPEN,
    CONF_ZUSATZWERTE,
    DEFAULT_USERNAME,
    DISCOVERY_STORE_VERSION,
    DOMAIN,
    GRUPPE_INDIVIDUELL,
    LAUFZEIT_VORGABE,
    MAX_SYSTEMS,
    MAX_UPDATE_INTERVAL,
    MIN_UPDATE_INTERVAL,
    NUR_BUS_JE_FCT,
    POLL_TAKTE_UNTER_BUDGET,
    PROFIL_SCHONGANG,
    PROFIL_STANDARD,
    SPRACHE_BESCHRIFTUNG,
    SPRACHE_WIE_HEATNEXUS,
    STANDARD_PORT,
    STARTWERTE_VORGABE,
    STARTWERTE_WAHL,
    SUBEINTRAG_QUELLE,
    UPDATE_INTERVAL,
)
from .energy_pilot import einschalten_vormerken
from .erkennungsstand import laufzeit_der_anlage, laufzeitdaten, store_key
from .exceptions import CannotConnect, InvalidAuth, NameUnbekannt
from .formulare import (
    UEBERSTEUERUNG,
    adresse_lesen,
    anlagenkennung,
    benutzer_auswahl,
    beschreibe,
    energy_pilot_praefix,
    funktionstypen,
    gruppen_ableiten,
    gruppen_aufloesen,
    level_schema,
    modbus_felder,
    modbus_lesen,
    normalize_options,
    port_feld,
    uebersteuerung_felder,
    uebersteuerung_gespeichert,
    validate_connection,
    wert_lesen,
    zusatzgruppen_feld,
    zusatzwerte_feld,
)
from .geraetetexte import SPRACHE_AUTO, SPRACHEN
from .helpers import poll_takte
from .migration import entity_ids_umbenennen
from .repairs import adresshinweise_entfernen
from .stromtarif_lauf import praefix_der_waermepumpe
from .texte import fuellen, gemeinsame_wahl, woerterbuch_zu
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


def _im_reservierten_netz(host: str) -> bool:
    """Ob die Adresse in einem Netz liegt, das die Steuerung selbst belegt."""
    try:
        adresse = ipaddress.ip_address(_host_schluessel(host))
    except ValueError:
        return False
    return any(adresse in netz for netz in _RESERVIERTE_NETZE)


def _anzeigename(system: Mapping[str, Any]) -> str:
    """Bezeichnung mit Adresse, wie im Menü; ein anderer Port als 80 steht dabei."""
    adresse = netzadresse(system[CONF_HOST], port_von(system))
    return f"{system.get(CONF_LABEL) or system[CONF_HOST]} ({adresse})"


def _steuerung_schema(adresse: str = "") -> vol.Schema:
    """Bezeichnung (darf leer bleiben), Adresse, Port, Zugang und Passwort einer Steuerung."""
    host = vol.Required(CONF_HOST, default=adresse) if adresse else vol.Required(CONF_HOST)
    return vol.Schema(
        {
            vol.Optional(CONF_LABEL): str,
            host: str,
            vol.Required(CONF_PORT, default=STANDARD_PORT): port_feld(),
            vol.Required(CONF_USERNAME, default=DEFAULT_USERNAME): benutzer_auswahl(),
            vol.Required(CONF_PASSWORD): str,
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
    for host, coordinator in ((laufzeitdaten(entry) or {}).get("coordinators") or {}).items():
        if isinstance(getattr(coordinator, "last_exception", None), ConfigEntryAuthFailed):
            return host
    # Beim Laden abgewiesen: Home Assistant hält den Grund samt Platzhaltern am Eintrag.
    if getattr(entry, "error_reason_translation_key", None) == "anmeldung_abgewiesen":
        return str((entry.error_reason_translation_placeholders or {}).get("anlage") or "")
    return ""


def _zugangsfeld(systeme: list[dict[str, Any]]) -> dict:
    """Der Zugang; bei mehreren Steuerungen leer, dann gilt der bisherige der gewählten.

    Eine feste Vorbelegung gehörte zu einer Steuerung und passte nach einem Wechsel der Auswahl nicht.
    """
    if len(systeme) > 1:
        return {vol.Optional(CONF_USERNAME): benutzer_auswahl()}
    vorgabe = (systeme[0].get(CONF_USERNAME) if systeme else None) or DEFAULT_USERNAME
    return {vol.Required(CONF_USERNAME, default=vorgabe): benutzer_auswahl()}


def _seriennummern(entry: ConfigEntry, system: Mapping[str, Any]) -> set[str]:
    """Die Seriennummer der Steuerung, sonst die Kennungen aus dem Eintrag."""
    if system.get("kennung"):
        return {system["kennung"]}
    return set(str(entry.unique_id or "").split("-")) - {""}


def _gleiche_steuerung(entry: ConfigEntry, system: Mapping[str, Any], struktur: list) -> bool:
    """Ob unter der neuen Adresse die Steuerung antwortet, die der Eintrag kennt.

    Verglichen wird die Seriennummer; fehlt sie auf einer Seite, lässt sich nichts prüfen.
    """
    neu = anlagenkennung(struktur)
    bekannt = _seriennummern(entry, system)
    if not neu or not bekannt or system.get(CONF_HOST) in bekannt:
        return True
    return neu in bekannt


def _dieselbe_steuerung(entry: ConfigEntry, system: Mapping[str, Any], struktur: list) -> bool:
    """Ob die Seriennummer der Antwort zu dieser Steuerung gehört; ohne Seriennummer gilt das nicht."""
    neu = anlagenkennung(struktur)
    return bool(neu) and neu in _seriennummern(entry, system)


def _eintrag_der_steuerung(eintraege: list[ConfigEntry], kennung: str) -> ConfigEntry | None:
    """Der Eintrag, der die Steuerung mit dieser Seriennummer schon abfragt."""
    if not kennung:
        return None
    return next(
        (
            e
            for e in eintraege
            if getattr(e, "source", None) != SOURCE_IGNORE
            and (
                kennung in _seriennummern(e, {})
                or any(s.get("kennung") == kennung for s in e.data.get(CONF_SYSTEMS, []))
            )
        ),
        None,
    )


def _ohne_passwort(eingabe: Mapping[str, Any] | None) -> dict[str, Any]:
    """Die Eingaben zum Vorbelegen nach einem Fehler; das Passwort geht nicht zurück an die Seite."""
    return {k: v for k, v in (eingabe or {}).items() if k != CONF_PASSWORD}


def _adresse_zur_meldung(eingabe: Mapping[str, Any], host: str, port: int) -> str:
    """Adresse für die Fehlermeldung; eine ungültige steht so, wie sie eingegeben wurde."""
    return netzadresse(host, port) if host else str(eingabe.get(CONF_HOST, "")).strip()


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
    coordinator = ((laufzeitdaten(entry) or {}).get("coordinators") or {}).get(host)
    return coordinator is None or bool(coordinator.last_update_success)


SPRACHWAHL = (SPRACHE_AUTO, *SPRACHEN)
ANLAGENSPRACHWAHL = (SPRACHE_WIE_HEATNEXUS, *SPRACHEN)


def _sprachauswahl(werte: tuple[str, ...], schluessel: str) -> SelectSelector:
    """Eine Sprachauswahl; die deutsche Beschriftung gilt nur, wo die Übersetzung fehlt."""
    return SelectSelector(
        SelectSelectorConfig(
            options=[SelectOptionDict(value=w, label=SPRACHE_BESCHRIFTUNG[w]) for w in werte],
            mode=SelectSelectorMode.DROPDOWN,
            translation_key=schluessel,
        )
    )


class WindhagerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Führt durch Name, Anzahl der Anlagen, deren Adressen und den Umfang."""

    VERSION = 2
    MINOR_VERSION = 2

    def __init__(self) -> None:
        """Zwischenstand des Dialogs."""
        self._name: str = "Heizung"
        self._anzahl: int = 1
        self._systeme: list[dict[str, Any]] = []
        # Adresse einer im Netz gefundenen Steuerung, vorbelegt im ersten Formular.
        self._gefunden: str = ""
        # Ob die gefundene Adresse beim Prüfen eines Umzugs eine Anmeldung angenommen hat.
        self._umzug_geantwortet: bool = False
        # Optionen des neuen Eintrags; Steuerungen, deren Energy Pilot noch zu fragen ist, und die Antworten.
        self._optionen: dict[str, Any] = {}
        self._energy_pilot_offen: list[tuple[dict[str, Any], str]] = []
        self._energy_pilot_ja: dict[str, str] = {}

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """Eine Steuerung, die sich per mDNS anmeldet."""
        treffer = _MAC_IM_NAMEN.search(discovery_info.name or "")
        # Ohne MAC im Namen bleibt der Dienstname als Kennung, damit sich der Fund ignorieren lässt.
        kennung = format_mac(treffer.group(1)) if treffer else (discovery_info.name or "").lower()
        return await self._steuerung_gefunden(str(discovery_info.ip_address), kennung)

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        """Eine Steuerung, die per DHCP eine Adresse bezieht."""
        return await self._steuerung_gefunden(
            discovery_info.ip, format_mac(discovery_info.macaddress)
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
            not _erreichbar(e, s[CONF_HOST])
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
        """Offene Funde der eben eingerichteten Steuerungen schließen; ihre Kennung ist die MAC."""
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
                if _erreichbar(entry, system[CONF_HOST]):
                    continue
                benutzer = system.get(CONF_USERNAME) or DEFAULT_USERNAME
                zugang = (benutzer, system.get(CONF_PASSWORD, ""))
                if zugang not in antworten:
                    antworten[zugang] = await _verbindung_pruefen(host, zugang[1], benutzer)
                struktur, fehler = antworten[zugang]
                self._umzug_geantwortet = self._umzug_geantwortet or not fehler
                if not fehler and _dieselbe_steuerung(entry, system, struktur or []):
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
        """Name der Heizungsanlage und Anzahl der Steuerungen."""
        if user_input is not None:
            # Ohne Eingabe gilt der Name in der Sprache von HeatNexus, wie bei jedem Gerätenamen.
            self._name = (user_input.get(CONF_NAME) or "").strip() or woerterbuch_zu(self)(
                "Heizung"
            )
            self._anzahl = int(user_input[CONF_COUNT])
            self._systeme = []
            return await self.async_step_system()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_NAME): str,
                    vol.Required(CONF_COUNT, default=1): NumberSelector(
                        NumberSelectorConfig(
                            min=1, max=MAX_SYSTEMS, step=1, mode=NumberSelectorMode.BOX
                        )
                    ),
                }
            ),
            # Der Erklärtext nennt den Namen, den ein leeres Feld wirklich ergibt.
            description_placeholders={"vorgabe": woerterbuch_zu(self)("Heizung")},
        )

    async def async_step_system(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Bezeichnung, Adresse und Passwort je Steuerung."""
        nummer = len(self._systeme) + 1
        errors: dict[str, str] = {}
        vorgabe = fuellen(woerterbuch_zu(self)("Anlage {nummer}"), nummer=nummer)
        platzhalter = {
            "nummer": str(nummer),
            "anzahl": str(self._anzahl),
            "adresse": "",
            "eintrag": "",
            "vorgabe": vorgabe,
        }

        if user_input is not None:
            host, port, fehler = adresse_lesen(user_input)
            platzhalter["adresse"] = _adresse_zur_meldung(user_input, host, port)
            if fehler:
                errors["base"] = fehler
            elif any(
                _gleicher_host(s[CONF_HOST], host) and s[CONF_PORT] == port for s in self._systeme
            ):
                errors["base"] = "already_configured"
            else:
                benutzer = (user_input.get(CONF_USERNAME) or DEFAULT_USERNAME).strip()
                info: dict = {}
                struktur, fehler = await _verbindung_pruefen(
                    host, user_input[CONF_PASSWORD], benutzer, port, geraeteinfo=info
                )
                kennung = anlagenkennung(struktur) if not fehler else ""
                if fehler:
                    errors["base"] = fehler
                elif (vergeben := self._vergeben_an(kennung)) is not None:
                    errors["base"] = "steuerung_bekannt"
                    platzhalter["eintrag"] = vergeben
                else:
                    bezeichnung = (user_input.get(CONF_LABEL) or "").strip()
                    self._systeme.append(
                        {
                            CONF_LABEL: bezeichnung or vorgabe,
                            CONF_HOST: host,
                            CONF_PORT: port,
                            CONF_USERNAME: benutzer,
                            CONF_PASSWORD: user_input[CONF_PASSWORD],
                            "gefunden": beschreibe(struktur),
                            "kennung": kennung,
                            "energy_pilot": energy_pilot_praefix(struktur),
                            "geraeteinfo": info,
                            "funktionstypen": funktionstypen(struktur),
                        }
                    )
                    if ist_touch(info):
                        return await self.async_step_abruf()
                    return await self._naechste_steuerung()

        schema = _steuerung_schema(self._gefunden if nummer == 1 else "")
        return self.async_show_form(
            step_id="system",
            data_schema=self.add_suggested_values_to_schema(schema, _ohne_passwort(user_input)),
            errors=errors,
            description_placeholders=platzhalter,
        )

    async def _naechste_steuerung(self) -> ConfigFlowResult:
        """Zur nächsten Steuerung, nach der letzten zum Umfang."""
        if len(self._systeme) < self._anzahl:
            return await self.async_step_system()
        return await self.async_step_scope()

    async def async_step_abruf(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Am InfoWIN Touch: Profil und Laufzeit bis zum Neustart-Hinweis, mit geschätzter Rechnung."""
        system = self._systeme[-1]
        if user_input is not None:
            system["abruf"] = user_input.get(CONF_ABRUF)
            return await self._naechste_steuerung()
        fct = system.get("funktionstypen") or []
        if not device_db.geladen():
            await self.hass.async_add_executor_job(device_db.preload)
        schongang = schaetzung(fct, POLL_TAKTE_UNTER_BUDGET, schongang=True)
        standard = schaetzung(fct, poll_takte(UPDATE_INTERVAL), schongang=False)
        vorgabe = abrufwahl.wahl_wert(PROFIL_SCHONGANG, LAUFZEIT_VORGABE)
        zweier = abrufwahl.software_2x(system.get("geraeteinfo"))
        return self.async_show_form(
            # Der Text zu Software 2.x steht nur im eigenen Schritt, in der Sprache des Nutzers.
            step_id="abruf_2x" if zweier else "abruf",
            data_schema=vol.Schema(abrufwahl.feld_touch(vorgabe)),
            description_placeholders={
                "anlage": system[CONF_LABEL],
                "version": abrufwahl.fassung(system.get("geraeteinfo")),
                "schongang": str(round(schongang)),
                "standard": str(round(standard)),
                **abrufwahl.tabelle_touch(schongang, standard, UPDATE_INTERVAL),
            },
        )

    async def async_step_abruf_2x(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Derselbe Schritt an Software 2.x."""
        return await self.async_step_abruf(user_input)

    def _vergeben_an(self, kennung: str) -> str | None:
        """Titel des Eintrags oder Bezeichnung im Ablauf, die diese Seriennummer schon führt."""
        if eintrag := _eintrag_der_steuerung(
            self._async_current_entries(include_ignore=False), kennung
        ):
            return eintrag.title
        return next(
            (s[CONF_LABEL] for s in self._systeme if kennung and s.get("kennung") == kennung),
            None,
        )

    async def async_step_scope(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Bedienebenen und Abfrageintervall festlegen."""
        if user_input is not None:
            gemeinsam = normalize_options(user_input)
            intervall = gemeinsam.pop(CONF_UPDATE_INTERVAL, UPDATE_INTERVAL)
            dashboard = gemeinsam.pop(CONF_DASHBOARD, True)
            oberflaeche = gemeinsam.pop(CONF_PANEL, True)
            options: dict[str, Any] = {
                CONF_UPDATE_INTERVAL: intervall,
                CONF_DASHBOARD: dashboard,
                CONF_PANEL: oberflaeche,
                # Mit beiden Sprachfeldern gilt der Eintrag nicht als Altbestand für die Umstellung.
                CONF_SPRACHE: gemeinsame_wahl(self.hass),
                CONF_SPRACHE_ANLAGE: SPRACHE_WIE_HEATNEXUS,
            }
            # Die Auswahl gilt zunächst für alle Anlagen; sie lässt sich
            # später je Anlage getrennt ändern.
            for system in self._systeme:
                je_anlage = dict(gemeinsam)
                abrufwahl.in_der_einrichtung(
                    je_anlage, system.get("abruf"), profil_ohne_wahl(system.get("geraeteinfo"))
                )
                options[system[CONF_HOST]] = je_anlage

            # Kennung aus den Seriennummern; nur wenn eine Anlage keine
            # meldet, bleibt ihre Adresse als Rückfall.
            kennungen = sorted(s.get("kennung") or s[CONF_HOST] for s in self._systeme)
            await self.async_set_unique_id("-".join(kennungen))
            self._abort_if_unique_id_configured()
            self._funde_schliessen({s[CONF_HOST] for s in self._systeme})
            self._optionen = options
            await self._energy_pilot_lesen()
            return await self.async_step_energy_pilot()

        uebersicht = "\n".join(
            f"- **{s[CONF_LABEL]}** ({netzadresse(s[CONF_HOST], s[CONF_PORT])}): {s['gefunden']}"
            for s in self._systeme
        )
        return self.async_show_form(
            step_id="scope",
            data_schema=level_schema({}),
            description_placeholders={
                "gefunden": uebersicht,
                **abrufwahl.einstelltakt(UPDATE_INTERVAL),
            },
        )

    async def _energy_pilot_lesen(self) -> None:
        """`60/5` jeder Wärmepumpe mit Energy Pilot lesen; nur 0 und 1 führen zu einem Schritt."""
        self._energy_pilot_offen, self._energy_pilot_ja = [], {}
        for s in self._systeme:
            if not (praefix := s.get("energy_pilot")):
                continue
            wert = await wert_lesen(
                s[CONF_HOST], s[CONF_PASSWORD], s[CONF_USERNAME], s[CONF_PORT], f"{praefix}/60/5/0"
            )
            if wert in ("0", "1"):
                self._energy_pilot_offen.append((s, wert))

    async def async_step_energy_pilot(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Je Wärmepumpe: bei `60/5` = 0 die Frage, bei 1 nur der Hinweis; geschrieben wird hier nichts."""
        if user_input is not None and self._energy_pilot_offen:
            system, _wert = self._energy_pilot_offen.pop(0)
            if user_input.get("einschalten"):
                self._energy_pilot_ja[system[CONF_HOST]] = system["energy_pilot"]
        if not self._energy_pilot_offen:
            return self._eintrag_anlegen()
        system, wert = self._energy_pilot_offen[0]
        felder = {} if wert == "1" else {vol.Required("einschalten", default=False): bool}
        return self.async_show_form(
            step_id="energy_pilot_aktiv" if wert == "1" else "energy_pilot",
            data_schema=vol.Schema(felder),
            description_placeholders={"anlage": system[CONF_LABEL]},
        )

    async def async_step_energy_pilot_aktiv(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Der Hinweis „bereits aktiv“ führt zum selben Ablauf weiter."""
        return await self.async_step_energy_pilot(user_input)

    def _eintrag_anlegen(self) -> ConfigFlowResult:
        """Den Eintrag anlegen; ein „Ja“ zum Energy Pilot wirkt erst nach dem Laden."""
        einschalten_vormerken(self.hass, self.unique_id or "", self._energy_pilot_ja)
        return self.async_create_entry(
            title=self._name,
            data={
                CONF_NAME: self._name,
                CONF_SYSTEMS: [
                    {
                        CONF_LABEL: s[CONF_LABEL],
                        CONF_HOST: s[CONF_HOST],
                        CONF_PORT: s[CONF_PORT],
                        CONF_USERNAME: s[CONF_USERNAME],
                        CONF_PASSWORD: s[CONF_PASSWORD],
                    }
                    for s in self._systeme
                ],
            },
            options=self._optionen,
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

        if user_input is not None:
            host = user_input[CONF_HOST]
            system = next((s for s in systeme if s[CONF_HOST] == host), {})
            benutzer = (
                user_input.get(CONF_USERNAME) or system.get(CONF_USERNAME) or DEFAULT_USERNAME
            ).strip()
            adresse = netzadresse(host, port_von(system))
            _, fehler = await _verbindung_pruefen(
                host, user_input[CONF_PASSWORD], benutzer, port_von(system)
            )
            if fehler:
                errors["base"] = fehler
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
                **_zugangsfeld(systeme),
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
        """Adresse und Port einer Anlage ändern.

        Nötig, wenn die Anlage im Netz umzieht oder über eine Weiterleitung erreichbar wird.
        Geräte und Entitäten bleiben erhalten, weil ihre Kennungen an den Seriennummern hängen.
        """
        entry = self._get_reconfigure_entry()
        systeme = entry.data.get(CONF_SYSTEMS, [])
        errors: dict[str, str] = {}
        adresse = ""

        if user_input is not None:
            alt = user_input["anlage"]
            neu_host, port, fehler = adresse_lesen(user_input)
            adresse = _adresse_zur_meldung(user_input, neu_host, port)
            system = next((s for s in systeme if s[CONF_HOST] == alt), {})
            # Der Zugang lässt sich hier mitändern. „Service" sieht
            # Datenpunkte, die „USER" gar nicht erst geliefert bekommt.
            benutzer = (
                user_input.get(CONF_USERNAME) or system.get(CONF_USERNAME) or DEFAULT_USERNAME
            ).strip()
            if not fehler and (neu_host, port, benutzer) == (
                alt,
                port_von(system),
                system.get(CONF_USERNAME) or DEFAULT_USERNAME,
            ):
                return self.async_abort(reason="unveraendert")
            if not fehler:
                fehler = await self._neue_adresse_pruefen(entry, system, neu_host, port, benutzer)
            if fehler:
                errors["base"] = fehler
            else:
                return await self._adresse_umstellen(entry, alt, neu_host, benutzer, port)

        schema = vol.Schema(
            {
                **_anlagenwahl("anlage", systeme),
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=STANDARD_PORT): port_feld(),
                **_zugangsfeld(systeme),
            }
        )
        # Mit nur einer Steuerung vorbelegt, damit das Nachtragen des Ports kein Abtippen verlangt.
        # Bei mehreren passte die Vorbelegung nicht zur Auswahl.
        vorschlag = (
            {CONF_HOST: systeme[0][CONF_HOST], CONF_PORT: port_von(systeme[0])}
            if len(systeme) == 1
            else {}
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or vorschlag),
            errors=errors,
            description_placeholders={"adresse": adresse},
        )

    async def _neue_adresse_pruefen(
        self,
        entry: ConfigEntry,
        system: Mapping[str, Any],
        neu_host: str,
        port: int,
        benutzer: str,
    ) -> str:
        """Den Fehlerschlüssel für eine neue Adresse; leer, wenn sie passt."""
        alt = system.get(CONF_HOST)
        if neu_host != alt and any(s[CONF_HOST] == neu_host for s in entry.data[CONF_SYSTEMS]):
            return "already_configured"
        struktur, fehler = await _verbindung_pruefen(
            neu_host, system.get(CONF_PASSWORD, ""), benutzer, port
        )
        if fehler:
            return fehler
        return "" if _gleiche_steuerung(entry, system, struktur or []) else "andere_steuerung"

    async def _adresse_umstellen(
        self,
        entry: ConfigEntry,
        alt: str,
        neu_host: str,
        benutzer: str,
        port: int = STANDARD_PORT,
        grund: str = "",
    ) -> ConfigFlowResult:
        """Adresse, Port, Zugang und Optionen umschreiben; was an der alten Adresse hing, entfällt."""
        systeme = entry.data.get(CONF_SYSTEMS, [])
        neu = [
            (
                {**s, CONF_HOST: neu_host, CONF_PORT: port, CONF_USERNAME: benutzer}
                if s[CONF_HOST] == alt
                else s
            )
            for s in systeme
        ]
        # Die Optionen sind je Adresse abgelegt und ziehen mit um.
        optionen = dict(entry.options)
        if alt in optionen:
            optionen[neu_host] = optionen.pop(alt)
        if neu_host != alt:
            # Der geladene Umfang zieht mit, sonst gilt die alte Adresse als abgewählt.
            umfang = (laufzeitdaten(entry) or {}).get("umfang")
            if isinstance(umfang, dict) and alt in umfang:
                umfang[neu_host] = umfang.pop(alt)
            # Erst umziehen: Sonst legt ein Durchlauf den Hinweis der alten Adresse neu an.
            await protokoll.umziehen(self.hass, entry.entry_id, alt, neu_host)
            adresshinweise_entfernen(self.hass, entry.entry_id, alt)
            await Store(self.hass, DISCOVERY_STORE_VERSION, store_key(entry, alt)).async_remove()
            self._quellen_umstellen(entry, alt, neu_host)
            # Das Archiv zieht erst beim Neuladen um, nachdem der alte Sammler gespeichert hat.
            self.hass.data.setdefault(BEFUND_UMZUG, {})[(entry.entry_id, neu_host)] = alt
        return self._uebernehmen_und_beenden(
            entry, {**entry.data, CONF_SYSTEMS: neu}, grund, options=optionen
        )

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


# Ja/Nein-Einstellungen unter „Allgemein“ mit ihrer Vorgabe, in der Reihenfolge des Dialogs.
ALLGEMEINE_SCHALTER = (
    (CONF_DASHBOARD, True),
    (CONF_PANEL, False),
    (CONF_HILFE, True),
    (CONF_MELDUNG_EINLESEN, False),
    (CONF_STOERUNG_ZURUECKSETZEN, False),
)


def _fuehlerfelder(options: dict[str, Any]) -> dict[Any, Any]:
    """Außentemperatur der Kopfzeile und Fühler Heizraum; leer bleibt die Wahl der Anlage."""
    return {
        vol.Optional(
            CONF_AUSSENTEMPERATUR,
            description={"suggested_value": options.get(CONF_AUSSENTEMPERATUR, "")},
        ): EntitySelector(EntitySelectorConfig(domain="sensor")),
        vol.Optional(
            CONF_HEIZRAUM,
            description={"suggested_value": options.get(CONF_HEIZRAUM, "")},
        ): EntitySelector(EntitySelectorConfig(domain="sensor", device_class="temperature")),
    }


def _setzen(options: dict[str, Any], schluessel: str, wert: Any, vorgabe: Any) -> None:
    """Einen Wert übernehmen; die unveränderte Vorgabe eines fehlenden Schlüssels bleibt weg.

    Sonst gälte das erste Speichern nach der Einrichtung als Änderung und lüde den Eintrag neu.
    """
    if schluessel in options or wert != vorgabe:
        options[schluessel] = wert


def _allgemein_uebernehmen(
    options: dict[str, Any], user_input: Mapping[str, Any], vorlagen: Mapping[str, str]
) -> None:
    """Intervall, Schalter, Eco und Comfort, Startwerte und Vorlagen aus „Allgemein“."""
    uebersteuerung = uebersteuerung_gespeichert(options)
    options[CONF_UPDATE_INTERVAL] = int(user_input[CONF_UPDATE_INTERVAL])
    startwerte = int(user_input.get(CONF_STARTWERTE, STARTWERTE_VORGABE))
    _setzen(options, CONF_STARTWERTE, startwerte, STARTWERTE_VORGABE)
    # .get statt [] – ein fehlendes Feld darf den Dialog nicht mit
    # „Unknown error occurred“ abbrechen lassen.
    for schluessel, vorgabe in ALLGEMEINE_SCHALTER:
        _setzen(options, schluessel, bool(user_input.get(schluessel, vorgabe)), vorgabe)
    for schluessel, vorgabe, *_ in UEBERSTEUERUNG:
        wert = float(user_input.get(schluessel, vorgabe))
        _setzen(options, schluessel, wert, uebersteuerung.get(schluessel, vorgabe))
    # Ohne gespeicherte Auswahl gelten alle Vorlagen, auch künftige; „alle“ bleibt deshalb ungespeichert.
    gewaehlt = [v for v in user_input.get(CONF_VORLAGEN, []) if v in vorlagen]
    if CONF_VORLAGEN in options or set(gewaehlt) != set(vorlagen):
        options[CONF_VORLAGEN] = gewaehlt


def _fuehler_uebernehmen(options: dict[str, Any], user_input: dict[str, Any]) -> None:
    for feld in (CONF_AUSSENTEMPERATUR, CONF_HEIZRAUM):
        if gewaehlt := (user_input.get(feld) or "").strip():
            options[feld] = gewaehlt
        else:
            options.pop(feld, None)


def _zaehlung(coordinator) -> dict[str, str]:
    """Gezählte Abfragen, Beginn der Zählung und Tag des Hinweises als ISO-Datum; sonst leer."""
    stand = abruflage.protokoll_stand(coordinator) or {}
    seit = dt_util.parse_datetime(stand.get("seit") or "")
    if seit is None or not stand.get("hinweis_am"):
        return {}
    return {
        "anzahl": str(stand["anfragen"]),
        "seit": dt_util.as_local(seit).date().isoformat(),
        "am": stand["hinweis_am"],
    }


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


class WindhagerOptionsFlow(OptionsFlow):
    """Umfang je Anlage und Abfrageintervall nachträglich ändern."""

    def __init__(self) -> None:
        """Zwischenstand."""
        self._host: str | None = None
        # Anlage, Zugang und schon geprüfte Optionen, während der zweite
        # Schritt für die Einzelwerte offen ist.
        self._offen: tuple[str, str, dict[str, Any]] | None = None
        # Die neue Bezeichnung der Anlage, bis der Dialog abschließt.
        self._bezeichnung: str = ""
        self._ids_anpassen = False

    def _systeme(self) -> list[dict[str, Any]]:
        return self.config_entry.data.get(CONF_SYSTEMS, [])

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Auswahl: allgemeine Einstellungen oder eine bestimmte Anlage."""
        systeme = self._systeme()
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
        platzhalter = {"adresse": "", "eintrag": ""}
        if user_input is not None:
            host, port, fehler = adresse_lesen(user_input)
            platzhalter["adresse"] = _adresse_zur_meldung(user_input, host, port)
            benutzer = (user_input.get(CONF_USERNAME) or DEFAULT_USERNAME).strip()
            if fehler:
                errors["base"] = fehler
            elif any(s[CONF_HOST] == host for s in self._systeme()):
                errors["base"] = "already_configured"
            else:
                struktur, fehler = await _verbindung_pruefen(
                    host, user_input[CONF_PASSWORD], benutzer, port
                )
                vorhanden = _eintrag_der_steuerung(
                    self.hass.config_entries.async_entries(DOMAIN), anlagenkennung(struktur or [])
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
                        CONF_PORT: port,
                        CONF_USERNAME: benutzer,
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        "kennung": anlagenkennung(struktur or []),
                    }
                    steuerungen.hinzufuegen(self.hass, self.config_entry, neu)
                    return self.async_abort(reason="steuerung_hinzugefuegt")
        return self.async_show_form(
            step_id="steuerung_neu",
            data_schema=self.add_suggested_values_to_schema(
                _steuerung_schema(), _ohne_passwort(user_input)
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
        folgen = steuerungen.folgen(self.hass, self.config_entry, host)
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

    def _sprachfelder(self, options: Mapping[str, Any]) -> dict:
        """Gemeinsame Sprache und Sprache dieser Anlage, vorbelegt mit der gespeicherten Wahl."""
        eigene = options.get(CONF_SPRACHE_ANLAGE)
        return {
            vol.Required(CONF_SPRACHE, default=gemeinsame_wahl(self.hass)): _sprachauswahl(
                SPRACHWAHL, "sprache"
            ),
            vol.Required(
                CONF_SPRACHE_ANLAGE,
                default=eigene if eigene in ANLAGENSPRACHWAHL else SPRACHE_WIE_HEATNEXUS,
            ): _sprachauswahl(ANLAGENSPRACHWAHL, "sprache_anlage"),
        }

    def _sprache_uebernehmen(self, options: dict[str, Any], user_input: Mapping[str, Any]) -> None:
        """Die eigene Wahl gilt nur hier; die gemeinsame geht an jeden anderen Eintrag."""
        wahl = user_input.get(CONF_SPRACHE, SPRACHE_AUTO)
        options[CONF_SPRACHE] = wahl
        options[CONF_SPRACHE_ANLAGE] = user_input.get(CONF_SPRACHE_ANLAGE, SPRACHE_WIE_HEATNEXUS)
        for eintrag in self.hass.config_entries.async_entries(DOMAIN):
            if eintrag.entry_id == self.config_entry.entry_id:
                continue
            if (eintrag.options or {}).get(CONF_SPRACHE) != wahl:
                self.hass.config_entries.async_update_entry(
                    eintrag, options={**eintrag.options, CONF_SPRACHE: wahl}
                )

    async def async_step_allgemein(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Abfrageintervall für alle Anlagen."""
        options = dict(self.config_entry.options)
        # Die Vorlagen liegen als Dateien; gelesen wird außerhalb der Ereignisschleife.
        vorlagen = await self.hass.async_add_executor_job(verfuegbare_vorlagen)
        if user_input is not None:
            _allgemein_uebernehmen(options, user_input, vorlagen)
            self._sprache_uebernehmen(options, user_input)
            _fuehler_uebernehmen(options, user_input)
            return self.async_create_entry(data=options)

        # Ein alter Wert unter der Untergrenze ließe „Absenden“ ohne Änderung scheitern.
        intervall = max(
            MIN_UPDATE_INTERVAL, int(options.get(CONF_UPDATE_INTERVAL, UPDATE_INTERVAL))
        )
        return self.async_show_form(
            step_id="allgemein",
            data_schema=vol.Schema(
                {
                    **{
                        vol.Required(
                            schluessel, default=bool(options.get(schluessel, vorgabe))
                        ): bool
                        for schluessel, vorgabe in ALLGEMEINE_SCHALTER
                    },
                    # Vorlagen erscheinen unter Einstellungen → Automationen.
                    # Ohne gespeicherte Auswahl gelten alle als gewählt, damit
                    # eine Aktualisierung keine wegnimmt.
                    vol.Optional(
                        CONF_VORLAGEN,
                        default=list(options.get(CONF_VORLAGEN, vorlagen)),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=kennung, label=name)
                                for kennung, name in vorlagen.items()
                            ],
                            multiple=True,
                            mode=SelectSelectorMode.LIST,
                            translation_key="vorlagen",
                        )
                    ),
                    **_fuehlerfelder(options),
                    **uebersteuerung_felder(options),
                    **self._sprachfelder(options),
                    vol.Required(CONF_UPDATE_INTERVAL, default=intervall): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_UPDATE_INTERVAL,
                            max=MAX_UPDATE_INTERVAL,
                            step=5,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                    # Startwerte aus dem Lesespeicher der Anlage: wie alt ein
                    # Wert höchstens sein darf, um beim Start zu gelten.
                    vol.Required(
                        CONF_STARTWERTE,
                        default=str(options.get(CONF_STARTWERTE, STARTWERTE_VORGABE)),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=list(STARTWERTE_WAHL),
                            mode=SelectSelectorMode.DROPDOWN,
                            translation_key="startwerte",
                        )
                    ),
                }
            ),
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
        je_anlage = options.get(host) or {}
        systeme = self._systeme()
        system = next((s for s in systeme if s[CONF_HOST] == host), {})

        if user_input is not None:
            return await self._system_speichern(host, je_anlage, options, user_input)

        label = system.get(CONF_LABEL) or host
        abruffeld, abruftext = self._abruf(host)
        # Die Bezeichnung steht vor jedem Gerätenamen der Anlage; sie lässt sich hier ändern.
        schema = vol.Schema(
            {
                vol.Required(CONF_LABEL, default=label): str,
                **abruffeld,
                vol.Optional(CONF_IDS_ANPASSEN, default=False): bool,
            }
        ).extend(level_schema(je_anlage, mit_intervall=False).schema)
        schema = schema.extend(
            {
                vol.Required(
                    CONF_USERNAME, default=system.get(CONF_USERNAME) or DEFAULT_USERNAME
                ): benutzer_auswahl()
            }
        )
        schema = schema.extend(
            {
                # Fremde Werte gehören nicht in die selbstgebauten Karten. Je
                # Label entsteht eine eigene, abwählbar wie jede andere; wer
                # sie lieber im Systemstatus hat, wählt sie unten dazu.
                vol.Optional(
                    CONF_MARKEN, default=list(je_anlage.get(CONF_MARKEN, []))
                ): LabelSelector(LabelSelectorConfig(multiple=True)),
                vol.Optional(
                    CONF_MARKEN_STATUS, default=list(je_anlage.get(CONF_MARKEN_STATUS, []))
                ): LabelSelector(LabelSelectorConfig(multiple=True)),
            }
        )
        schema = schema.extend(self._stromtariffelder(host, je_anlage))
        modbusfelder, modbustext = self._modbusfelder(host, je_anlage)
        schema = schema.extend(modbusfelder)
        kandidaten = self._zusatzkandidaten(host)
        schema = schema.extend(
            zusatzgruppen_feld(
                kandidaten, gruppen_ableiten(kandidaten, list(je_anlage.get(CONF_ZUSATZWERTE, [])))
            )
        )
        nur_bus = self._nur_bus(host)
        return self.async_show_form(
            # Mit Werten, die nur der Bus liefert, nennt ein eigener Text sie.
            step_id="system_bus" if nur_bus else "system",
            data_schema=schema,
            description_placeholders={
                "anlage": f"{label} ({netzadresse(host, port_von(system))})".strip(),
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

    async def _system_speichern(
        self, host: str, je_anlage: Mapping[str, Any], options: dict[str, Any], user_input: dict
    ) -> ConfigFlowResult:
        """Die Eingaben des Schritts „Steuerung“ übernehmen; mit „Individuell“ folgt ein zweiter."""
        gewaehlt = [user_input.pop(feld, None) for feld in ABRUF_FELDER]
        wahl = next((w for w in gewaehlt if w), None)
        benutzer = (user_input.pop(CONF_USERNAME, None) or DEFAULT_USERNAME).strip()
        self._bezeichnung = (user_input.pop(CONF_LABEL, None) or "").strip()
        self._ids_anpassen = bool(user_input.pop(CONF_IDS_ANPASSEN, False))
        gruppen = user_input.pop(CONF_ZUSATZGRUPPEN, [])
        modbus_lesen(je_anlage, user_input)
        kandidaten = self._zusatzkandidaten(host)
        # Ohne Kandidaten stand das Feld nicht im Formular. Die gespeicherte
        # Auswahl bleibt dann stehen, statt beim Bestätigen wegzufallen.
        if kandidaten:
            user_input[CONF_ZUSATZWERTE] = gruppen_aufloesen(kandidaten, gruppen)
        else:
            user_input[CONF_ZUSATZWERTE] = list(je_anlage.get(CONF_ZUSATZWERTE, []))
        neu = normalize_options(user_input)
        neu.update({s: je_anlage[s] for s, *_ in UEBERSTEUERUNG if s in je_anlage})
        abrufwahl.uebernehmen(je_anlage, neu, wahl)
        sparbestand.behalten(je_anlage, neu)
        aufnehmen.behalten(je_anlage, neu)
        if GRUPPE_INDIVIDUELL in gruppen:
            # Der zweite Schritt zeigt die Einzelwerte, vorbelegt mit dem,
            # was die Gruppen ergeben.
            self._offen = (host, benutzer, neu)
            return await self.async_step_zusatzwerte()
        options[host] = neu
        self._zugang_uebernehmen(host, benutzer, options)
        self._stromtarif_neu_pruefen(host, options[host])
        return self.async_create_entry(data=options)

    def _coordinator(self, host: str):
        """Der Koordinator der Anlage, solange der Eintrag geladen ist."""
        daten = getattr(self.config_entry, "runtime_data", None) or {}
        return (daten.get("coordinators") or {}).get(host)

    def _modbusfelder(self, host: str, je_anlage: Mapping[str, Any]) -> tuple[dict, dict[str, str]]:
        """Felder und Platzhalter zu Modbus TCP, nur an einem geladenen InfoWIN Touch ab 3.1.0."""
        client = getattr(self._coordinator(host), "client", None)
        if not getattr(client, "modbus_moeglich", False):
            return {}, {}
        zustand = client.modbus_zustand()
        return modbus_felder(je_anlage, zustand), {"port": str(zustand["port"])}

    def _abruf(self, host: str) -> tuple[dict, dict[str, str]]:
        """Feld und Platzhalter zum Abruf; am InfoWIN Touch mit Laufzeit, Tabelle und Zählung."""
        coordinator = self._coordinator(host)
        client = getattr(coordinator, "client", None)
        if client is None:
            return {}, {}
        intervall = coordinator.takt
        standard = client.abrufumfang_im_profil(PROFIL_STANDARD)["anfragen_je_durchlauf"]
        schongang = client.abrufumfang_im_profil(PROFIL_SCHONGANG)["anfragen_je_durchlauf"]
        if not client.ist_touch:
            weniger = abrufwahl.ersparnis(standard, schongang)
            feld = abrufwahl.feld_der_optionen(
                False, ersparnis=bool(weniger), gezaehlt=False, zweier=False
            )
            platzhalter = abrufwahl.einstelltakt(intervall)
            return abrufwahl.feld_profil(abrufwahl.optionswert(client.profil_wahl, None), feld), (
                platzhalter | {"ersparnis": weniger} if weniger else platzhalter
            )
        laufzeit = laufzeit_der_anlage(self.config_entry, host)
        vorgabe = abrufwahl.optionswert(client.profil_wahl, laufzeit)
        zaehlung = _zaehlung(coordinator)
        feld = abrufwahl.feld_der_optionen(
            True,
            ersparnis=False,
            gezaehlt=bool(zaehlung),
            zweier=abrufwahl.software_2x(client.geraeteinfo),
        )
        return abrufwahl.feld_touch(vorgabe, feld, automatisch=True), {
            "laufzeit": str(laufzeit),
            "version": abrufwahl.fassung(client.geraeteinfo),
            **abrufwahl.tabelle_touch(schongang, standard, intervall),
            **zaehlung,
        }

    def _stromtariffelder(self, host: str, je_anlage: Mapping[str, Any]) -> dict:
        """Schalter und Preis-Entität des lokalen Stromtarifs, nur an einer Anlage mit Wärmepumpe."""
        client = getattr(self._coordinator(host), "client", None)
        beschreibungen = getattr(client, "devices", []) or []
        if praefix_der_waermepumpe(beschreibungen) is None and not je_anlage.get(CONF_STROMTARIF):
            return {}
        return {
            vol.Required(CONF_STROMTARIF, default=bool(je_anlage.get(CONF_STROMTARIF))): bool,
            vol.Optional(
                CONF_STROMTARIF_QUELLE,
                description={"suggested_value": je_anlage.get(CONF_STROMTARIF_QUELLE, "")},
            ): EntitySelector(EntitySelectorConfig(domain="sensor")),
        }

    def _stromtarif_neu_pruefen(self, host: str, je_anlage: Mapping[str, Any]) -> None:
        """Erneutes Speichern hebt einen Stopp nach fehlgeschlagener Selbstprüfung auf."""
        if je_anlage.get(CONF_STROMTARIF):
            stromtarif_takt.neu_pruefen(self.hass, self.config_entry, host)

    def _nur_bus(self, host: str) -> str:
        """Was die Baureihen dieser Anlage nur über den LON-Bus hergeben, als Aufzählung.

        Ohne die Aufzählung bliebe im Dialog eine Sammelaussage stehen, die an
        der einen Anlage zutrifft und an der nächsten nicht.
        """
        client = getattr(self._coordinator(host), "client", None)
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

    def _zugang_uebernehmen(self, host: str, benutzer: str, options: dict[str, Any]) -> None:
        """Zugang und Bezeichnung in die Anlagendaten schreiben.

        Sie gehören zur Anmeldung, nicht zu den Optionen. Ein anderer Zugang
        ändert den Umfang und lässt die Anlage neu einlesen.
        """
        systeme = self._systeme()
        vorher = next((s for s in systeme if s[CONF_HOST] == host), {})
        neu = dict(vorher)
        if benutzer != (vorher.get(CONF_USERNAME) or DEFAULT_USERNAME):
            neu[CONF_USERNAME] = benutzer
        # Die Vorgabe ohne gespeicherte Bezeichnung ist die Adresse; sie schreibt nichts fest.
        if self._bezeichnung and self._bezeichnung != (vorher.get(CONF_LABEL) or host):
            neu[CONF_LABEL] = self._bezeichnung
        if self._ids_anpassen and self._bezeichnung:
            alt = vorher.get(CONF_LABEL) or host
            umbenannt = entity_ids_umbenennen(self.hass, self.config_entry, alt, self._bezeichnung)
            # Die gewählte Außentemperatur zieht mit, sonst zeigt sie ins Leere.
            for feld in (CONF_AUSSENTEMPERATUR, CONF_HEIZRAUM):
                if (gewaehlt := options.get(feld)) in umbenannt:
                    options[feld] = umbenannt[gewaehlt]
        if neu == vorher:
            return
        neue = [neu if s[CONF_HOST] == host else s for s in systeme]
        self.hass.config_entries.async_update_entry(
            self.config_entry, data={**self.config_entry.data, CONF_SYSTEMS: neue}
        )

    async def async_step_zusatzwerte(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Einzelne abgeleitete Werte ankreuzen."""
        host, benutzer, vorgemerkt = self._offen
        kandidaten = self._zusatzkandidaten(host)
        if user_input is not None:
            options = dict(self.config_entry.options)
            options[host] = {
                **vorgemerkt,
                CONF_ZUSATZWERTE: [
                    k
                    for k in user_input.get(CONF_ZUSATZWERTE, [])
                    if k in {c["id"] for c in kandidaten}
                ],
            }
            self._zugang_uebernehmen(host, benutzer, options)
            self._stromtarif_neu_pruefen(host, options[host])
            return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="zusatzwerte",
            data_schema=vol.Schema(
                zusatzwerte_feld(kandidaten, list(vorgemerkt.get(CONF_ZUSATZWERTE, [])))
            ),
        )

    def _zusatzkandidaten(self, host: str) -> list[dict]:
        """Was diese Anlage an abgeleiteten Werten hergibt.

        Vor dem ersten vollständigen Einlesen ist die Liste leer; das Feld
        entfällt dann, statt eine leere Auswahl zu zeigen.
        """
        client = getattr(self._coordinator(host), "client", None)
        return list(getattr(client, "zusatzkandidaten", []) or [])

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
        systeme = self._systeme()
        if index < len(systeme):
            self._host = systeme[index][CONF_HOST]
        return await self.async_step_system(user_input)
