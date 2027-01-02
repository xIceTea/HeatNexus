"""Die beiden Formulare der Optionen: „Allgemein“ und eine Steuerung, vorbelegt mit dem Gespeicherten.

Der Options-Dialog zeigt sie, die Seite „Einstellungen“ im Panel liest ihre Felder daraus ab.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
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
from homeassistant.util import dt as dt_util
import voluptuous as vol

from . import (
    abruflage,
    abrufwahl,
    hybridpreis,
    lagersensor_felder,
    loeschrecht,
    pelletpreis_felder,
    strompreis,
    strompreis_stand,
)
from .befund.waermepumpelauf import ziele_von as waermepumpen
from .const import (
    CONF_AUSSENTEMPERATUR,
    CONF_DASHBOARD,
    CONF_HEIZRAUM,
    CONF_HILFE,
    CONF_HYBRIDPREIS,
    CONF_IDS_ANPASSEN,
    CONF_LABEL,
    CONF_LOESCHEN_NUTZER,
    CONF_LON,
    CONF_LON_GRUNDUMFANG,
    CONF_LON_SCHREIBEN,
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
    CONF_WP_STROMZAEHLER,
    CONF_ZUSATZWERTE,
    DOMAIN,
    MAX_UPDATE_INTERVAL,
    MIN_UPDATE_INTERVAL,
    POLL_ZIEL_SCHONGANG,
    PROFIL_SCHONGANG,
    PROFIL_STANDARD,
    SPRACHE_BESCHRIFTUNG,
    SPRACHE_WIE_HEATNEXUS,
    STARTWERTE_VORGABE,
    STARTWERTE_WAHL,
    UPDATE_INTERVAL,
)
from .dashboard.anlagen import gewaehlte_aussentemperatur
from .erkennungsstand import laufzeit_der_anlage
from .formulare import (
    UEBERSTEUERUNG,
    gruppen_ableiten,
    level_schema,
    modbus_felder,
    uebersteuerung_felder,
    uebersteuerung_gespeichert,
    zusatzgruppen_feld,
)
from .geraetetexte import SPRACHE_AUTO, SPRACHEN
from .helpers import poll_takte
from .stromtarif_lauf import praefix_der_waermepumpe
from .texte import gemeinsame_wahl

# Diese Werte gelten für alle Einträge gemeinsam.
GEMEINSAM = (
    CONF_HILFE,
    CONF_AUSSENTEMPERATUR,
    CONF_VORLAGEN,
    CONF_LOESCHEN_NUTZER,
    *(schluessel for schluessel, *_ in UEBERSTEUERUNG),
)

SPRACHWAHL = (SPRACHE_AUTO, *SPRACHEN)
ANLAGENSPRACHWAHL = (SPRACHE_WIE_HEATNEXUS, *SPRACHEN)

# Ja/Nein-Einstellungen unter „Allgemein“ mit ihrer Vorgabe, in der Reihenfolge des Dialogs.
ALLGEMEINE_SCHALTER = (
    (CONF_DASHBOARD, True),
    (CONF_PANEL, False),
    (CONF_HILFE, True),
    (CONF_MELDUNG_EINLESEN, False),
    (CONF_STOERUNG_ZURUECKSETZEN, False),
)


def koordinator(entry: ConfigEntry, host: str) -> Any:
    """Der Koordinator der Anlage, solange der Eintrag geladen ist."""
    daten = getattr(entry, "runtime_data", None) or {}
    return (daten.get("coordinators") or {}).get(host)


def zusatzkandidaten(entry: ConfigEntry, host: str) -> list[dict]:
    """Was diese Anlage an abgeleiteten Werten hergibt.

    Vor dem ersten vollständigen Einlesen ist die Liste leer; das Feld
    entfällt dann, statt eine leere Auswahl zu zeigen.
    """
    client = getattr(koordinator(entry, host), "client", None)
    return list(getattr(client, "zusatzkandidaten", []) or [])


def _sprachauswahl(werte: tuple[str, ...], schluessel: str) -> SelectSelector:
    """Eine Sprachauswahl; die deutsche Beschriftung gilt nur, wo die Übersetzung fehlt."""
    return SelectSelector(
        SelectSelectorConfig(
            options=[SelectOptionDict(value=w, label=SPRACHE_BESCHRIFTUNG[w]) for w in werte],
            mode=SelectSelectorMode.DROPDOWN,
            translation_key=schluessel,
        )
    )


def _sprachfelder(hass: HomeAssistant, options: Mapping[str, Any]) -> dict:
    """Gemeinsame Sprache und Sprache dieser Anlage, vorbelegt mit der gespeicherten Wahl."""
    eigene = options.get(CONF_SPRACHE_ANLAGE)
    return {
        vol.Required(CONF_SPRACHE, default=gemeinsame_wahl(hass)): _sprachauswahl(
            SPRACHWAHL, "sprache"
        ),
        vol.Required(
            CONF_SPRACHE_ANLAGE,
            default=eigene if eigene in ANLAGENSPRACHWAHL else SPRACHE_WIE_HEATNEXUS,
        ): _sprachauswahl(ANLAGENSPRACHWAHL, "sprache_anlage"),
    }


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


def _strompreisfelder(hass: HomeAssistant, entry: ConfigEntry, options: Mapping[str, Any]) -> dict:
    """Der Strompreis zählt nur mit Wärmepumpe oder Hybridmanager; ein eingetragener bleibt änderbar."""
    hosts = [system[CONF_HOST] for system in entry.data.get(CONF_SYSTEMS, [])]
    if not strompreis.OPTIONEN.intersection(options) and not any(
        strompreis_stand.anlage_von(koordinator(entry, host)) for host in hosts
    ):
        return {}
    return strompreis.felder(options, hass.config.currency)


def _pelletpreisfelder(entry: ConfigEntry, options: Mapping[str, Any]) -> dict:
    """Der Pelletpreis zählt nur mit einem Pelletlager; ein eingetragener bleibt änderbar."""
    hosts = [system[CONF_HOST] for system in entry.data.get(CONF_SYSTEMS, [])]
    if not pelletpreis_felder.OPTIONEN.intersection(options) and not any(
        "pellets" in lagersensor_felder.kessel_von(koordinator(entry, host)).values()
        for host in hosts
    ):
        return {}
    return pelletpreis_felder.felder(options)


def mit_gemeinsamen(hass: HomeAssistant, options: Mapping[str, Any]) -> dict[str, Any]:
    """Die Optionen mit den Werten, die bei mehreren Einträgen gelten: Der erste Eintrag mit Wahl zählt."""
    eintraege = hass.config_entries.async_entries(DOMAIN)
    if len(eintraege) < 2:
        return dict(options)
    gilt: dict[str, Any] = {}
    for eintrag in eintraege:
        eigene = eintrag.options or {}
        wahl = {s: eigene[s] for s in GEMEINSAM if s in eigene}
        gilt = wahl | uebersteuerung_gespeichert(eigene) | gilt
    if CONF_AUSSENTEMPERATUR in gilt and (aussen := gewaehlte_aussentemperatur(hass)):
        gilt[CONF_AUSSENTEMPERATUR] = aussen
    return {**options, **gilt}


def allgemein_schema(
    hass: HomeAssistant,
    entry: ConfigEntry,
    vorlagen: Mapping[str, str],
    nutzer: Mapping[str, str] | None = None,
    *,
    nur_vorgaben: bool = False,
) -> tuple[vol.Schema, int]:
    """Das Formular „Allgemein“, vorbelegt mit den geltenden Optionen, und das Intervall darin."""
    options = {} if nur_vorgaben else mit_gemeinsamen(hass, entry.options)
    # Ein alter Wert unter der Untergrenze ließe „Absenden“ ohne Änderung scheitern.
    intervall = max(MIN_UPDATE_INTERVAL, int(options.get(CONF_UPDATE_INTERVAL, UPDATE_INTERVAL)))
    schema = vol.Schema(
        {
            **{
                vol.Required(schluessel, default=bool(options.get(schluessel, vorgabe))): bool
                for schluessel, vorgabe in ALLGEMEINE_SCHALTER
            },
            **loeschrecht.felder(options, nutzer or {}),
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
            **_strompreisfelder(hass, entry, options),
            **_pelletpreisfelder(entry, options),
            **_fuehlerfelder(options),
            **uebersteuerung_felder(options),
            **_sprachfelder(hass, options),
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
    )
    return schema, intervall


def zaehlung(coordinator) -> dict[str, str]:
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


def abruffeld(entry: ConfigEntry, host: str) -> tuple[dict, dict[str, str]]:
    """Feld und Platzhalter zum Abruf; am InfoWIN Touch mit Laufzeit, Tabelle und Zählung."""
    coordinator = koordinator(entry, host)
    client = getattr(coordinator, "client", None)
    if client is None:
        return {}, {}
    intervall = abruflage.standardtakt(entry, coordinator)
    minuten = abrufwahl.minutenfelder((entry.options or {}).get(host) or {})
    schonend = (
        abrufwahl.takte_am_touch(client, intervall, laufzeit_der_anlage(entry, host))
        if client.ist_touch
        else poll_takte(intervall, POLL_ZIEL_SCHONGANG)
    )
    standard, schongang = (
        client.abrufumfang_im_profil(profil, takte)["anfragen_je_durchlauf"]
        for profil, takte in (
            (PROFIL_STANDARD, poll_takte(intervall)),
            (PROFIL_SCHONGANG, schonend),
        )
    )
    if not client.ist_touch:
        weniger = abrufwahl.ersparnis(standard, schongang)
        feld = abrufwahl.feld_der_optionen(
            False, ersparnis=bool(weniger), gezaehlt=False, zweier=False
        )
        platzhalter = abrufwahl.einstelltakt(intervall)
        profil = abrufwahl.feld_profil(abrufwahl.optionswert(client.profil_wahl, None), feld)
        return profil | minuten, (platzhalter | {"ersparnis": weniger} if weniger else platzhalter)
    laufzeit = laufzeit_der_anlage(entry, host)
    vorgabe = abrufwahl.optionswert(client.profil_wahl, laufzeit)
    gezaehlt = zaehlung(coordinator)
    feld = abrufwahl.feld_der_optionen(
        True,
        ersparnis=False,
        gezaehlt=bool(gezaehlt),
        zweier=abrufwahl.software_2x(client.geraeteinfo),
    )
    return abrufwahl.feld_touch(vorgabe, feld) | minuten, {
        "laufzeit": str(laufzeit),
        "version": abrufwahl.fassung(client.geraeteinfo),
        **abrufwahl.tabelle_touch(schongang, standard, intervall),
        **abrufwahl.zeile_individuell(entry.options.get(host) or {}, client),
        **gezaehlt,
    }


def modbusfelder(
    entry: ConfigEntry, host: str, je_anlage: Mapping[str, Any]
) -> tuple[dict, dict[str, str]]:
    """Felder und Platzhalter zu Modbus TCP, nur an einem geladenen InfoWIN Touch ab 3.1.0."""
    client = getattr(koordinator(entry, host), "client", None)
    if not getattr(client, "modbus_moeglich", False):
        return {}, {}
    zustand = client.modbus_zustand()
    return modbus_felder(je_anlage, zustand), {"port": str(zustand["port"])}


def _stromtariffelder(entry: ConfigEntry, host: str, je_anlage: Mapping[str, Any]) -> dict:
    """Schalter und Preis-Entität des lokalen Stromtarifs, nur an einer Anlage mit Wärmepumpe."""
    client = getattr(koordinator(entry, host), "client", None)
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


def _stromzaehlerfeld(entry: ConfigEntry, host: str, je_anlage: Mapping[str, Any]) -> dict:
    """Der Stromzähler der Wärmepumpe an der BioWIN Hybrid; die AeroWIN DELUXE zählt selbst.

    Bei mehreren Wärmepumpen ließe sich sein Verbrauch keiner zuordnen.
    """
    coordinator = koordinator(entry, host)
    pumpen = waermepumpen(coordinator) if coordinator else []
    gewaehlt = je_anlage.get(CONF_WP_STROMZAEHLER, "")
    if not gewaehlt and [z.fct_type for z in pumpen] != [7]:
        return {}
    return {
        vol.Optional(
            CONF_WP_STROMZAEHLER, description={"suggested_value": gewaehlt}
        ): EntitySelector(EntitySelectorConfig(domain="sensor", device_class="energy")),
    }


def _hybridpreisfeld(entry: ConfigEntry, host: str, je_anlage: Mapping[str, Any]) -> dict:
    """Der Schalter für den Tagespreis, nur an einem Hybridmanager mit Eco-Betrieb."""
    ist = bool(je_anlage.get(CONF_HYBRIDPREIS))
    coordinator = koordinator(entry, host)
    if not ist and (coordinator is None or hybridpreis.hybridmanager(coordinator) is None):
        return {}
    return {vol.Required(CONF_HYBRIDPREIS, default=ist): bool}


def system_schema(entry: ConfigEntry, host: str, abruf: dict, modbus: dict) -> vol.Schema:
    """Das Formular einer Steuerung; die Felder zu Abruf und Modbus TCP reicht der Aufrufer herein."""
    je_anlage = (entry.options or {}).get(host) or {}
    system = next((s for s in entry.data.get(CONF_SYSTEMS, []) if s[CONF_HOST] == host), {})
    label = system.get(CONF_LABEL) or host
    # Die Bezeichnung steht vor jedem Gerätenamen der Anlage; sie lässt sich hier ändern.
    schema = vol.Schema(
        {
            vol.Required(CONF_LABEL, default=label): str,
            **abruf,
            vol.Optional(CONF_IDS_ANPASSEN, default=False): bool,
        }
    ).extend(level_schema(je_anlage).schema)
    if getattr(getattr(koordinator(entry, host), "client", None), "nur_lesend", False):
        # Über die LON-Bridge kommt jeder Wert vom Bus; eine Wahl dazu hätte keine Wirkung.
        bus = (CONF_LON, CONF_LON_GRUNDUMFANG)
        schema = vol.Schema({f: art for f, art in schema.schema.items() if f not in bus})
        # Für Tester: genau ein Wert, der Korrekturwert der Heizkreise.
        schalter = bool(je_anlage.get(CONF_LON_SCHREIBEN, False))
        schema = schema.extend({vol.Optional(CONF_LON_SCHREIBEN, default=schalter): bool})
    schema = schema.extend(
        {
            # Fremde Werte gehören nicht in die selbstgebauten Karten. Je
            # Label entsteht eine eigene, abwählbar wie jede andere; wer
            # sie lieber im Systemstatus hat, wählt sie unten dazu.
            vol.Optional(CONF_MARKEN, default=list(je_anlage.get(CONF_MARKEN, []))): LabelSelector(
                LabelSelectorConfig(multiple=True)
            ),
            vol.Optional(
                CONF_MARKEN_STATUS, default=list(je_anlage.get(CONF_MARKEN_STATUS, []))
            ): LabelSelector(LabelSelectorConfig(multiple=True)),
        }
    )
    schema = schema.extend(_stromtariffelder(entry, host, je_anlage))
    schema = schema.extend(_stromzaehlerfeld(entry, host, je_anlage))
    schema = schema.extend(_hybridpreisfeld(entry, host, je_anlage))
    kessel = lagersensor_felder.kessel_von(koordinator(entry, host))
    schema = schema.extend(lagersensor_felder.felder(kessel, je_anlage))
    schema = schema.extend(modbus)
    kandidaten = zusatzkandidaten(entry, host)
    schema = schema.extend(
        zusatzgruppen_feld(
            kandidaten, gruppen_ableiten(kandidaten, list(je_anlage.get(CONF_ZUSATZWERTE, [])))
        )
    )
    return schema
