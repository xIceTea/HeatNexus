"""Der Stand einer Anlage: gespeicherte Erkennung und Laufzeitdaten.

Der Erkennungsstand liegt je Anlage im `Store`; sein Umfang (Ebenen,
Freigaben, Intervall, Zugang) entscheidet, ob er noch gilt.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import suppress
from copy import deepcopy
from dataclasses import dataclass
import logging
import os
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import pelletpreis_felder, strompreis
from .client.abrufumfang import abrufminuten, grundtakt_s, laufzeit_gueltig
from .client.transport import netzadresse, port_von
from .const import (
    CONF_AUFGENOMMEN,
    CONF_ENABLE_ADVANCED,
    CONF_ERSTER_START,
    CONF_HILFE,
    CONF_KESSELART,
    CONF_KESSELWERT,
    CONF_LABEL,
    CONF_LAUFZEIT,
    CONF_LEVELS,
    CONF_LOESCHEN_NUTZER,
    CONF_LON,
    CONF_LON_GRUNDUMFANG,
    CONF_LON_SCHREIBEN,
    CONF_MODBUS,
    CONF_MODBUS_PORT,
    CONF_MODULPUMPE,
    CONF_PROFIL,
    CONF_SYSTEMS,
    CONF_UPDATE_INTERVAL,
    CONF_WP_STROMZAEHLER,
    CONF_WRITABLE_ADVANCED,
    CONF_ZEITWERTE,
    CONF_ZUSATZWERTE,
    DEFAULT_LEVELS,
    DEFAULT_USERNAME,
    DISCOVERY_MAX_AGE_DAYS,
    DISCOVERY_STORE_VERSION,
    DOMAIN,
    MODBUS_AUS,
    PROFIL_INDIVIDUELL,
    SUBEINTRAG_AUTOMATIK,
    UPDATE_INTERVAL,
)
from .formulare import UEBERSTEUERUNG, lon_wahl, normalize_options
from .hinweise import ADRESSE_IM_TEXT, eintragsbezug, hinweis_kennung
from .speicher import ablegen
from .texte import fuellen, sprache_des_eintrags, woerterbuch_des_eintrags

_LOGGER = logging.getLogger(__name__)


def store_key(entry: ConfigEntry, host: str) -> str:
    """Ablageort des Erkennungsstands einer Anlage."""
    return f"{DOMAIN}_discovery_{entry.entry_id}_{host.replace('.', '_')}"


async def stand_vergessen(hass: HomeAssistant, entry: ConfigEntry, system: dict) -> None:
    """Den Stand einer Steuerung aus Arbeitsspeicher und Datei löschen; andere behalten ihren."""
    anfang = f"{netzadresse(system[CONF_HOST], port_von(system))}|"
    gemerkt = hass.data.get(DOMAIN, {}).get("_discovery_cache", {})
    for schluessel in [s for s in gemerkt if s.startswith(anfang)]:
        del gemerkt[schluessel]
    await Store(hass, DISCOVERY_STORE_VERSION, store_key(entry, system[CONF_HOST])).async_remove()


async def beiseitelegen(store: Store) -> bool:
    """Die Datei umbenennen, auch eine unlesbare; `False`, wenn sie liegen bleibt."""
    ziel = f"{store.path}.beiseite-{dt_util.now():%Y%m%d%H%M%S%f}"
    try:
        with suppress(FileNotFoundError):
            await store.hass.async_add_executor_job(os.replace, store.path, ziel)
        await store.async_remove()
    except OSError as fehler:
        _LOGGER.warning("Speicher %s lässt sich nicht beiseitelegen: %s", store.key, fehler)
        return False
    return True


@dataclass
class Umzug:
    """Eine Ablage auf dem Weg zur neuen Adresse; bis zum Abschluss bleibt die alte Datei liegen.

    `daten` liefert den Stand des laufenden Teils, `umhaengen` gibt ihm den Speicher zum Schreiben.
    """

    alt: Store
    neu: Store
    daten: Callable[[], Any] | None = None
    umhaengen: Callable[[Store], None] = lambda _store: None
    kopiert: bool = False

    async def kopieren(self) -> None:
        """Unter der neuen Adresse ablegen; bricht den Ablauf ab, wenn dort danach nichts steht."""
        if self.alt.key == self.neu.key:
            return
        try:
            inhalt = self.daten() if self.daten else await self.alt.async_load()
        except Exception as fehler:
            # Eine unlesbare Datei hält den Adresswechsel nicht auf.
            _LOGGER.warning("Speicher %s nicht lesbar: %s", self.alt.key, fehler)
            await beiseitelegen(self.alt)
            return
        if inhalt is None:
            return
        await ablegen(self.neu, inhalt)
        # Einen Schreibfehler meldet `ablegen` nur im Protokoll; ein eigener Store liest die Datei.
        pruefung: Store = Store(self.neu.hass, self.neu.version, self.neu.key)
        if await pruefung.async_load() is None:
            raise AbortFlow("ablage_gesperrt")
        self.kopiert = True

    async def abschliessen(self) -> None:
        """Die alte Datei löschen, wenn ihr Inhalt an der neuen Adresse liegt."""
        if self.kopiert:
            with suppress(OSError):
                await self.alt.async_remove()


def systems(entry: ConfigEntry) -> list[dict]:
    """Anlagen dieses Eintrags."""
    return list(entry.data.get(CONF_SYSTEMS, []))


# Optionen, die allein Schaubild und Heizkosten betreffen: Sie ändern keine Entität und
# keinen Abruf, also braucht ihre Änderung kein Neuladen.
NUR_ANZEIGE_OPTIONEN = frozenset(
    {CONF_KESSELART, CONF_KESSELWERT, CONF_MODULPUMPE, CONF_WP_STROMZAEHLER}
)
# Die Laufzeit des Zugriffsprotokolls ändert nur den Abstand; das Budget übernimmt sie im Lauf.
NUR_LAUFZEIT_OPTIONEN = frozenset({CONF_LAUFZEIT})
# Eco, Comfort, Strompreis, Pelletpreis und die Erklärungen liest die eigene Oberfläche bei jedem Aufruf neu.
NUR_OBERFLAECHE_OPTIONEN = frozenset(
    {
        CONF_HILFE,
        CONF_LOESCHEN_NUTZER,
        *(s for s, *_ in UEBERSTEUERUNG),
        *strompreis.OPTIONEN,
        *pelletpreis_felder.OPTIONEN,
    }
)


def laufzeit_der_anlage(entry: ConfigEntry, host: str) -> int:
    """Gewählte Laufzeit bis zum Hinweis auf das Zugriffsprotokoll, geprüft."""
    return laufzeit_gueltig(((entry.options or {}).get(host) or {}).get(CONF_LAUFZEIT))


def umfang_der_anlage(
    hass: HomeAssistant, entry: ConfigEntry, host: str, options: Mapping[str, Any] | None = None
) -> dict:
    """Umfang einer Anlage (Ebenen, Freigaben, Intervall, Zugang), auf Wunsch zu anderen Optionen."""
    options = (entry.options if options is None else options) or {}
    je_anlage = options.get(host) or {}
    minuten = abrufminuten(je_anlage)
    individuell = je_anlage.get(CONF_PROFIL) == PROFIL_INDIVIDUELL
    system = next((s for s in systems(entry) if s.get(CONF_HOST) == host), {})
    return {
        "levels": list(je_anlage.get(CONF_LEVELS, DEFAULT_LEVELS)),
        "enable_advanced": bool(je_anlage.get(CONF_ENABLE_ADVANCED, False)),
        "writable_advanced": bool(je_anlage.get(CONF_WRITABLE_ADVANCED, False)),
        "zeitwerte": bool(je_anlage.get(CONF_ZEITWERTE, False)),
        "zusatzwerte": list(je_anlage.get(CONF_ZUSATZWERTE, [])),
        "aufgenommen": list(je_anlage.get(CONF_AUFGENOMMEN, [])),
        # `None` heißt automatisch: Der Client entscheidet nach der Erkennung.
        "lon": lon_wahl(je_anlage.get(CONF_LON)),
        "lon_grundumfang": bool(je_anlage.get(CONF_LON_GRUNDUMFANG, True)),
        "lon_schreiben": bool(je_anlage.get(CONF_LON_SCHREIBEN, False)),
        "modbus": je_anlage.get(CONF_MODBUS) != MODBUS_AUS,
        "modbus_port": je_anlage.get(CONF_MODBUS_PORT),
        "update_interval": grundtakt_s(minuten)
        if individuell
        else int(options.get(CONF_UPDATE_INTERVAL, UPDATE_INTERVAL)),
        "abrufminuten": minuten,
        "username": system.get(CONF_USERNAME) or DEFAULT_USERNAME,
        # Aufgelöst, nicht „auto": Sonst läse die Wahl von „auto" auf die
        # gleiche Sprache neu ein, obwohl sich nichts ändert.
        "sprache": sprache_des_eintrags(hass, entry),
        "profil": je_anlage.get(CONF_PROFIL),
        "laufzeit_tage": laufzeit_der_anlage(entry, host),
    }


def umfang_fingerprint(scope: dict) -> str:
    """Kennung des Umfangs – ändert er sich, ist der Erkennungsstand ungültig.

    Der Zugang gehört dazu. An der geprüften Baureihe liefern „USER" und
    „Service" zwar dasselbe, für andere ist das nicht belegt – ein Wechsel
    liest deshalb neu ein, statt sich auf eine ungeprüfte Annahme zu stützen.

    Die Sprache gehört nicht dazu. Sie ändert die Bezeichnungen, nicht den
    Bestand an Datenpunkten. Ein Wechsel löst deshalb den Abgleich im
    Hintergrund aus (siehe `abgleich_noetig`) und kein Neueinlesen.
    """
    return (
        ",".join(scope["levels"])
        + f"|{int(scope['enable_advanced'])}{int(scope['writable_advanced'])}"
        + f"{int(scope.get('zeitwerte', False))}{int(bool(scope.get('lon')))}"
        + f"|{scope.get('username', DEFAULT_USERNAME)}"
        # Nur die Abwahl steht drin. Angehakt ist der Normalfall; stünde er
        # ebenfalls hier, verlöre jede vorhandene Anlage beim Aktualisieren
        # ihren Erkennungsstand und läse minutenlang neu ein.
        + ("" if scope.get("lon_grundumfang", True) else "|ohne-grundumfang")
    )


def discovery_cache_valid(stored, host: str, fingerprint: str, auch_alt: bool = False) -> bool:
    """Gespeicherten Erkennungsstand auf Gültigkeit prüfen, mit `auch_alt` ohne Rücksicht auf sein Alter.

    Die Version der Integration steht bewusst **nicht** in dieser Prüfung:
    Sonst läse HeatNexus nach jeder Aktualisierung die ganze Anlage neu ein –
    30 bis 120 Sekunden, in denen kaum etwas dasteht, obwohl sich an der
    Anlage nichts geändert hat. Ein Versionswechsel löst stattdessen einen
    Abgleich im Hintergrund aus (siehe `abgleich_noetig`): Die bekannten Werte
    sind sofort da, Neues kommt nach. Dasselbe gilt für einen Sprachwechsel –
    er ändert Bezeichnungen, nicht den Bestand.

    Was den Stand weiterhin verwirft: eine andere Anlage, ein geänderter
    Umfang (Ebenen, Freigaben, Zugang), zu hohes Alter – und der Dienst
    `heatnexus.rediscover`.
    """
    if not isinstance(stored, dict) or "data" not in stored:
        return False
    if stored.get("host") != host:
        return False
    if stored.get("scope") != fingerprint:
        return False
    saved = dt_util.parse_datetime(stored.get("saved") or "")
    if saved is None:
        return False
    return auch_alt or (dt_util.utcnow() - saved).days <= DISCOVERY_MAX_AGE_DAYS


def bus_abgewaehlt(daten: Mapping[str, Any], scope: Mapping[str, Any]) -> bool:
    """Ob ein Stand Werte vom Bus trägt, die der Nutzer inzwischen abgewählt hat.

    „Automatisch“ und „aus“ teilen sich den Fingerabdruck; deshalb steht es im Stand selbst.
    """
    return scope.get("lon") is False and bool(daten.get("lon"))


def abgleich_noetig(stored, version: str, sprache: str) -> bool:
    """Prüfen, ob der Stand im Hintergrund gegen die Anlage abzugleichen ist.

    Eine andere Fassung oder Sprache ändert nur, was in den Deskriptoren steht, nicht,
    welche Datenpunkte es gibt. Der Stand bleibt gültig und ist sofort da; Geändertes kommt nach.
    """
    if not isinstance(stored, dict):
        return False
    return stored.get("version") != version or stored.get("sprache", "de") != sprache


def neustart_hinweis(hass: HomeAssistant, entry: ConfigEntry, host: str, faellig: bool) -> None:
    """Reparatureintrag: Die Sprache wurde gewechselt, ein Neustart fehlt noch.

    Ein Entitätsname entsteht bei der Erzeugung. Der Abgleich im Hintergrund
    schreibt die neuen Bezeichnungen in den Erkennungsstand; sichtbar werden
    sie erst, wenn die Entitäten das nächste Mal entstehen. Der Eintrag löst
    sich beim nächsten Start von selbst auf.
    """
    kennung = hinweis_kennung("sprache_neustart", host, entry.entry_id)
    if not faellig:
        ir.async_delete_issue(hass, DOMAIN, kennung)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        kennung,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="sprache_neustart",
        **eintragsbezug(hass, entry.entry_id),
    )


def anlagenname(hass: HomeAssistant, entry: ConfigEntry, host: str) -> str:
    """Name einer Anlage für bleibende Hinweise: Ihr Text steht im Diagnose-Download, nie die Adresse."""
    for nummer, system in enumerate(systems(entry), 1):
        if system.get(CONF_HOST) == host:
            name = str(system.get(CONF_LABEL) or host)
            if name != host and not ADRESSE_IM_TEXT.search(name):
                return name
            return fuellen(woerterbuch_des_eintrags(hass, entry)("Anlage {nummer}"), nummer=nummer)
    return "HeatNexus"


def stumme_teile_melden(
    hass: HomeAssistant, entry: ConfigEntry, host: str, teile: list[str]
) -> None:
    """Reparatureintrag für Teile, die die Steuerung meldet, die aber keine Werte liefern.

    Er bleibt über Neustarts stehen, denn der Erkennungsstand liest die Teile dann nicht neu.
    Erst ein Lauf, in dem alle Teile antworten, löst ihn auf.
    """
    kennung = hinweis_kennung("stumme_teile", host, entry.entry_id)
    if not teile:
        ir.async_delete_issue(hass, DOMAIN, kennung)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        kennung,
        is_fixable=False,
        is_persistent=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="stumme_teile",
        translation_placeholders={
            "anlage": anlagenname(hass, entry, host),
            "teile": ", ".join(teile),
        },
        **eintragsbezug(hass, entry.entry_id),
    )


def laufzeitdaten(entry: ConfigEntry | None) -> dict | None:
    """Die Laufzeitdaten eines Konfigurationseintrags, falls er geladen ist.

    `runtime_data` gibt es erst, wenn `async_setup_entry` durchgelaufen ist –
    ein direkter Zugriff scheitert vorher mit `AttributeError`. Aufgerufen wird
    das auch aus Pfaden, die während des Ladens laufen (Dashboard, Panel,
    Meldung nach dem Einlesen).
    """
    daten = getattr(entry, "runtime_data", None)
    return daten if isinstance(daten, dict) else None


def liest_ein(entry: ConfigEntry, host: str) -> bool:
    """Ob die Steuerung gerade eingelesen wird."""
    offen = (laufzeitdaten(entry) or {}).get("einlesen_offen") or ()
    return entry.state is ConfigEntryState.SETUP_IN_PROGRESS or host in offen


def ausstehend(entry: ConfigEntry) -> set[str]:
    """Adressen der Steuerungen, die beim Laden ohne brauchbaren Stand schwiegen oder ablehnten.

    Ihre Kennungen kennt niemand; bis sie antworten, gilt im ganzen Eintrag nichts als verwaist.
    """
    return set((laufzeitdaten(entry) or {}).get("ausstehend") or ())


def laufzeitdaten_anlegen(
    hass: HomeAssistant,
    entry: ConfigEntry,
    name: str,
    fassung: str,
    coordinators: dict,
    hintergrund: list,
    einlesen_offen: set[str],
    ausstehend: set[str],
    ersteinlesen: set[str],
) -> dict:
    """Die Laufzeitdaten eines frisch eingerichteten Eintrags zusammenstellen."""
    return {
        "name": name,
        # Die Fassung, mit der dieser Eintrag geladen wurde. Die Diagnose
        # nennt sie; ohne sie ist bei einem Fehlerbericht offen, welcher
        # Stand antwortet.
        "fassung": fassung,
        "coordinators": coordinators,
        "hintergrund": hintergrund,
        # Der Umfang, mit dem dieser Eintrag geladen wurde. Ändert der Nutzer
        # ihn, lässt sich daran erkennen, ob er etwas abgewählt hat.
        "umfang": {
            system[CONF_HOST]: umfang_der_anlage(hass, entry, system[CONF_HOST])
            for system in systems(entry)
        },
        # Die Optionen, mit denen geladen wurde. Daran hängt die Entscheidung,
        # ob eine Änderung ein Neuladen wert ist.
        "optionen": deepcopy(dict(entry.options or {})),
        # Ebenso die Untereinträge: Der Behälter der Automatik ist kein Grund zum Neuladen.
        "untereintraege": untereintraege_abzug(entry),
        # Anlagen, deren Vollabzug noch läuft – für die Meldung an den Nutzer.
        "einlesen_offen": einlesen_offen,
        # Davon die ohne gespeicherten Stand; nach einem Neustart mit Stand ist es nur ein Abgleich.
        "ersteinlesen": ersteinlesen,
        # Adressen ohne Koordinator: Sie schwiegen oder lehnten ab und haben keinen gespeicherten Stand.
        "ausstehend": ausstehend,
        # Adressen, für die dieses Laden schon nach dem Passwort gefragt hat.
        "abgewiesen": set(),
    }


def untereintraege_abzug(entry: ConfigEntry) -> dict[str, tuple]:
    """Art, Titel und Daten jedes Untereintrags, zum Vergleich nach einer Änderung."""
    return {
        kennung: (sub.subentry_type, sub.title, dict(sub.data or {}))
        for kennung, sub in (entry.subentries or {}).items()
    }


def nur_automatik_untereintrag_geaendert(alt: dict, neu: dict) -> bool:
    """Ob sich unter den Untereinträgen allein der Behälter der Automatik geändert hat.

    Er bündelt nur Geräte; ein Neuladen dafür risse jede Entität kurz auf „nicht verfügbar".
    """
    geaendert = {k for k in set(alt) | set(neu) if alt.get(k) != neu.get(k)}
    return bool(geaendert) and all(
        (alt.get(k) or neu.get(k))[0] == SUBEINTRAG_AUTOMATIK for k in geaendert
    )


def nur_anzeige_geaendert(alt: dict, neu: dict) -> bool:
    """Ob sich ausschließlich Optionen des Schaubilds geändert haben.

    Sie ändern kein Entität und keinen Abruf – nur die Zeichnung. Ein
    Neuladen dafür risse jeden Verlauf für einen Takt auf „nicht verfügbar".
    """
    return nur_geaendert(alt, neu, NUR_ANZEIGE_OPTIONEN)


def nur_oberflaeche_geaendert(alt: dict, neu: dict) -> bool:
    """Ob sich ausschließlich Eco, Comfort, Strompreis, Pelletpreis oder die Erklärungen geändert haben, oben oder je Anlage."""
    if not alt or alt == neu:
        return False
    oben = {
        k
        for k in set(alt) | set(neu)
        if alt.get(k) != neu.get(k) and not isinstance(neu.get(k, alt.get(k)), dict)
    }
    if oben - NUR_OBERFLAECHE_OPTIONEN:
        return False
    rest_alt = {k: v for k, v in alt.items() if k not in oben}
    rest_neu = {k: v for k, v in neu.items() if k not in oben}
    return rest_alt == rest_neu or nur_geaendert(rest_alt, rest_neu, NUR_OBERFLAECHE_OPTIONEN)


def nur_geaendert(alt: dict, neu: dict, erlaubt: frozenset[str]) -> bool:
    """Ob sich je Anlage ausschließlich Optionen aus `erlaubt` geändert haben, normalisiert verglichen.

    Bleibt nach dem Normalisieren nichts übrig, hat das Speichern nur Vorgaben ausgeschrieben.
    """
    if not alt or alt == neu or set(alt) != set(neu):
        return False
    for schluessel, wert in neu.items():
        vorher = alt.get(schluessel)
        if wert == vorher:
            continue
        if not isinstance(wert, dict) or not isinstance(vorher, dict):
            return False
        # Vorgaben, die jedes Speichern schreibt, zählen nicht als Änderung.
        wert, vorher = _mit_vorgaben(wert), _mit_vorgaben(vorher)
        geaendert = {k for k in set(wert) | set(vorher) if wert.get(k) != vorher.get(k)}
        if geaendert - erlaubt:
            return False
    return True


def abrufvorgaben_ergaenzen(optionen: dict, coordinators: Mapping[str, Any]) -> dict:
    """Die Optionen zum Vergleich zweier Stände: mit der Laufzeit, wie das Speichern sie schreibt.

    Weder ein älterer Eintrag ohne die Laufzeit noch die erledigte Karte „Erster Start“ gilt als Änderung.
    """
    ergaenzt = {k: v for k, v in optionen.items() if k != CONF_ERSTER_START}
    for host in coordinators:
        if isinstance(je_anlage := optionen.get(host), dict):
            ergaenzt[host] = {
                **je_anlage,
                CONF_LAUFZEIT: laufzeit_gueltig(je_anlage.get(CONF_LAUFZEIT)),
            }
    return ergaenzt


def _mit_vorgaben(je_anlage: dict) -> dict:
    """Die Optionen einer Anlage, ergänzt um das, was `normalize_options` beim Speichern schreibt."""
    return {**je_anlage, **normalize_options(je_anlage)}
