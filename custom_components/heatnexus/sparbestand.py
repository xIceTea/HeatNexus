"""Sparbestand: Funktionen je Anlage abwählen, damit das InfoWIN Touch weniger Anfragen bekommt.

Der Kern (Schaubild, Anlagenzustand, Störspeicher, Laufzeiten, Wartung) bleibt immer. Eine abgewählte
Funktion meldet keine Adressen an; ihre Entitäten schaltet der Abgleich ab, gelöscht wird nichts.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from . import geraete
from .client.abrufumfang import TAG_S
from .client.abrufumfang import rechnung as abrufrechnung
from .client.gemeinsam import gnmn_aus_oid, ist_touch
from .const import (
    AUTOMATIK_ABRUF,
    DOMAIN,
    POLL_BEFUND,
    POLL_TAEGLICH,
    POLL_TAKTE_UNTER_BUDGET,
    PROFIL_SCHONGANG,
    PROFIL_STANDARD,
)
from .helpers import geraeteklassen, knoten, poll_takte

# Abgewählte Funktionen je Anlage; ohne Eintrag sind alle an, auch eine später neue.
CONF_FUNKTIONEN_AUS = "funktionen_aus"
# Ändert sich nur die Wahl und wirkt sie gleich, wird nicht neu geladen.
NUR_WAHL = frozenset({CONF_FUNKTIONEN_AUS})
THERMOSTAT = "thermostat"
AUTOMATIK = "automatik"
BEFUND = "befund"
BRENNSTOFF = "brennstoff"
FUNKTIONEN = (THERMOSTAT, AUTOMATIK, BEFUND, BRENNSTOFF)
# Die Automatik liest Betriebswahl, Sollwert und Dauer über die Adressen des Thermostats.
BRAUCHT: dict[str, tuple[str, ...]] = {AUTOMATIK: (THERMOSTAT,)}
# Brennstoffkarte und Lagerraum am Wärmeerzeuger; `43/42` Befüllgrad Vorratsbehälter zeigt das Schaubild.
BRENNSTOFF_ADRESSEN = frozenset({"43/78", "43/77", "43/45", "39/5", "39/107", "23/100", "23/103"})
# Merkmal in den Entitätsoptionen: True, wenn der Sparbestand die Entität abgeschaltet hat;
# NUTZER, wenn der Nutzer sie danach wieder eingeschaltet hat. Dann bleibt sie an.
MERKMAL = "sparbestand"
NUTZER = "nutzer"
HINWEIS_ANGEBOT = "sparbestand_angebot"
HINWEIS_OHNE_TOUCH = "sparbestand_ohne_touch"


def wahl(roh: object) -> list[str]:
    """Die gültigen Funktionen einer Wahl, in fester Reihenfolge."""
    gewaehlt = set(roh) if isinstance(roh, list | tuple | set | frozenset) else set()
    return [f for f in FUNKTIONEN if f in gewaehlt]


def wirksam(aus: Iterable[str]) -> frozenset[str]:
    """Was tatsächlich aus ist: Eine Funktion fällt mit der, die sie braucht."""
    aus = frozenset(wahl(list(aus)))
    return aus | {f for f, noetig in BRAUCHT.items() if aus & set(noetig)}


def gespeichert(entry: ConfigEntry, host: str) -> list[str] | None:
    """Die gespeicherte Wahl einer Anlage; None, solange niemand gewählt hat."""
    je_anlage = (entry.options or {}).get(host)
    if not isinstance(je_anlage, dict) or CONF_FUNKTIONEN_AUS not in je_anlage:
        return None
    return wahl(je_anlage[CONF_FUNKTIONEN_AUS])


def aus_der_anlage(entry: ConfigEntry | None, host: str) -> frozenset[str]:
    """Die abgewählten Funktionen einer Anlage, samt denen, die mit ihnen fallen."""
    return wirksam(gespeichert(entry, host) or ()) if entry is not None else frozenset()


def gleich_wirksam(alt: Mapping[str, Any], neu: Mapping[str, Any]) -> bool:
    """Ob zwei Stände der Optionen an jeder Anlage dieselben Funktionen abwählen."""

    def aus(optionen: Mapping[str, Any], host: str) -> frozenset[str]:
        je_anlage = optionen.get(host)
        return (
            wirksam(je_anlage.get(CONF_FUNKTIONEN_AUS) or ())
            if isinstance(je_anlage, dict)
            else frozenset()
        )

    return all(aus(alt, host) == aus(neu, host) for host in set(alt) | set(neu))


def behalten(alt: Mapping[str, Any], neu: dict[str, Any]) -> None:
    """Die Wahl beim Speichern der übrigen Optionen einer Anlage stehen lassen."""
    if CONF_FUNKTIONEN_AUS in alt:
        neu[CONF_FUNKTIONEN_AUS] = wahl(alt[CONF_FUNKTIONEN_AUS])


def angebot(geraeteinfo: object) -> bool:
    """Angeboten wird der Sparbestand nur am InfoWIN Touch mit Software 2.x."""
    version = str((geraeteinfo or {}).get("version") or "") if isinstance(geraeteinfo, dict) else ""
    return ist_touch(geraeteinfo) and version.lstrip("vV").startswith("2.")


def fuer_das_panel(entry: ConfigEntry, host: str, geraeteinfo: object) -> dict[str, Any]:
    """Was die Karte „Abruf“ zur Wahl braucht; abgewählt heißt hier: wirksam aus."""
    aus = aus_der_anlage(entry, host)
    return {
        "angebot": angebot(geraeteinfo),
        "aus": [f for f in FUNKTIONEN if f in aus],
        "gespeichert": gespeichert(entry, host),
    }


# --- Tabelle der Verbraucher ----------------------------------------------------


def ist_waermeerzeuger(coordinator: Any, beschreibung: dict) -> bool:
    """Ob die Beschreibung zu einem Kessel gehört; ein LON-Kessel nach der Klasse seines Knotens."""
    klassen = geraeteklassen(coordinator)
    klasse = klassen.get(knoten(beschreibung) or "")
    return geraete.schaubild_art(beschreibung.get("fct_type"), klasse) == "kessel"


def _beschreibungen(coordinator: Any) -> list[dict]:
    return list((coordinator.data or {}).get("devices") or [])


def beschreibungen_der_funktion(coordinator: Any, funktion: str) -> list[dict]:
    """Die Beschreibungen, deren Entitäten zu einer Funktion gehören; Zusatzwerte nie."""
    if funktion == THERMOSTAT:
        return [d for d in _beschreibungen(coordinator) if d.get("type") == "climate"]
    if funktion != BRENNSTOFF:
        return []
    from .client import WindhagerHttpClient

    return [
        d
        for d in _beschreibungen(coordinator)
        if ist_waermeerzeuger(coordinator, d)
        and d.get("type") not in WindhagerHttpClient.ZUSATZTYPEN
        and gnmn_aus_oid(d.get("oid")) in BRENNSTOFF_ADRESSEN
    ]


def _automatik_kennungen(hass: HomeAssistant, entry: ConfigEntry, coordinator: Any) -> set[str]:
    from .automatik.verwaltung import AUTOMATIK_MARKE, verwaltung_holen

    kreise = tuple(f"{d['device_id']}{AUTOMATIK_MARKE}" for d in _kreise(coordinator))
    alle = verwaltung_holen(hass).kennungen(entry.entry_id)
    return {k for k in alle if kreise and k.startswith(kreise)}


def _mit_system(hass: HomeAssistant, entry: ConfigEntry, gefunden: set[str]) -> set[str]:
    """Sind die Automatiken aller Kreise des Eintrags dabei, gehen seine System-Entitäten mit."""
    from .automatik.verwaltung import system_unique_id, verwaltung_holen

    alle = set(verwaltung_holen(hass).kennungen(entry.entry_id))
    system = {k for k in alle if k.startswith(system_unique_id(entry.entry_id, ""))}
    kreise = alle - system
    return gefunden | system if kreise and kreise <= gefunden else gefunden


def _kreise(coordinator: Any) -> list[dict]:
    return [
        d for d in _beschreibungen(coordinator) if d.get("type") == "climate" and d.get("device_id")
    ]


def _befund_teile(hass: HomeAssistant, coordinator: Any) -> dict[str, set[str]]:
    from .befund.laufzeit import befund_holen, teilkennungen

    sammler = befund_holen(hass).sammler.values()
    archiv = next((s.archiv for s in sammler if s.coordinator is coordinator), None)
    return teilkennungen(coordinator, archiv)


def kennungen(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: Any, funktionen: Iterable[str]
) -> set[str]:
    """Die Kennungen der Entitäten, die zu den Funktionen einer Anlage gehören."""
    gefunden: set[str] = set()
    funktionen = set(funktionen)
    for funktion in funktionen & {THERMOSTAT, BRENNSTOFF}:
        gefunden |= {
            d["id"] for d in beschreibungen_der_funktion(coordinator, funktion) if d.get("id")
        }
    if AUTOMATIK in funktionen:
        gefunden |= _automatik_kennungen(hass, entry, coordinator)
    if funktionen & {BEFUND, BRENNSTOFF}:
        teile = _befund_teile(hass, coordinator)
        for funktion in funktionen & {BEFUND, BRENNSTOFF}:
            gefunden |= teile[funktion]
    return gefunden


def kennungen_aus(
    hass: HomeAssistant, entry: ConfigEntry, coordinators: Mapping[str, Any]
) -> set[str]:
    """Die Kennungen aller Entitäten, deren Funktion an ihrer Anlage abgewählt ist."""
    gefunden: set[str] = set()
    for host, coordinator in coordinators.items():
        if aus := aus_der_anlage(entry, host):
            gefunden |= kennungen(hass, entry, coordinator, aus)
    return _mit_system(hass, entry, gefunden) if gefunden else gefunden


# --- Abschalten und wieder einschalten ------------------------------------------


def _merkmal_von(eintrag: er.RegistryEntry) -> object:
    return eintrag.options.get(DOMAIN, {}).get(MERKMAL)


def vom_sparbestand(eintrag: er.RegistryEntry) -> bool:
    """Ob der Sparbestand diese Entität abgeschaltet hat."""
    return _merkmal_von(eintrag) is True


def vom_nutzer_behalten(eintrag: er.RegistryEntry) -> bool:
    """Ob der Nutzer diese Entität trotz Wahl wieder eingeschaltet hat."""
    return _merkmal_von(eintrag) == NUTZER


def vom_nutzer_eingeschaltet(registry: er.EntityRegistry, eintrag: er.RegistryEntry) -> None:
    """Der Nutzer hat die Entität eingeschaltet; der Abgleich schaltet sie für die Wahl nicht wieder ab."""
    _merkmal(registry, eintrag, NUTZER)


def _merkmal(registry: er.EntityRegistry, eintrag: er.RegistryEntry, wert: object) -> None:
    optionen = {k: v for k, v in eintrag.options.get(DOMAIN, {}).items() if k != MERKMAL}
    if wert is not None:
        optionen[MERKMAL] = wert
    registry.async_update_entity_options(eintrag.entity_id, DOMAIN, optionen or None)


def abgleichen(registry: er.EntityRegistry, eintrag: er.RegistryEntry, aus: set[str]) -> int | None:
    """Eine Entität der Wahl folgen lassen: -1 abgeschaltet, 1 wieder an, 0 nichts; None, wenn sie nicht betroffen ist.

    Eine Abschaltung durch den Nutzer bleibt in beide Richtungen unberührt, ebenso sein Einschalten.
    """
    integration = er.RegistryEntryDisabler.INTEGRATION
    merkmal = _merkmal_von(eintrag)
    if eintrag.unique_id in aus:
        if eintrag.disabled_by is not None or merkmal == NUTZER:
            return 0
        if merkmal is True:
            # Abgeschaltet hatte sie der Sparbestand, eingeschaltet hat sie der Nutzer.
            _merkmal(registry, eintrag, NUTZER)
            return 0
        registry.async_update_entity(eintrag.entity_id, disabled_by=integration)
        _merkmal(registry, registry.async_get(eintrag.entity_id), True)
        return -1
    if not merkmal:
        return None
    if merkmal is True and eintrag.disabled_by is integration:
        registry.async_update_entity(eintrag.entity_id, disabled_by=None)
        _merkmal(registry, registry.async_get(eintrag.entity_id), None)
        return 1
    _merkmal(registry, eintrag, None)
    return 0


# --- Rechnung -------------------------------------------------------------------


def anmeldungen(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: Any, aus: Iterable[str]
) -> dict[str, str | None]:
    """Was Befund, Brennstoff, Pflege und Automatik bei dieser Wahl selbst zum Abruf anmelden, mit Klasse."""
    from .automatik.verwaltung import verwaltung_holen
    from .befund.laufzeit import abruf_je_teil

    aus = set(aus)
    teile = abruf_je_teil(coordinator)
    ergebnis: dict[str, str | None] = {}
    for teil, adressen in teile.items():
        if teil not in aus:
            ergebnis |= dict.fromkeys(adressen, POLL_BEFUND)
    if AUTOMATIK not in aus:
        verwaltung = verwaltung_holen(hass)
        for kreis in _kreise(coordinator):
            if (verwaltung.konfig(kreis["device_id"]) or {}).get("entry_id") == entry.entry_id:
                for gnmn in AUTOMATIK_ABRUF:
                    ergebnis.setdefault(f"{kreis.get('prefix', '')}/{gnmn}/0", None)
    return ergebnis


def _abgeschaltet_wenn(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: Any, aus: frozenset[str]
) -> set[str]:
    """Die abgeschalteten Beschreibungen bei dieser Wahl; vom Nutzer Ab- oder Eingeschaltetes bleibt."""
    eintraege = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    zurueck = {e.unique_id for e in eintraege if vom_sparbestand(e)}
    behalten = {e.unique_id for e in eintraege if vom_nutzer_behalten(e)}
    betroffen = {
        d["id"]
        for funktion in (THERMOSTAT, BRENNSTOFF)
        if funktion in aus
        for d in beschreibungen_der_funktion(coordinator, funktion)
    } - behalten
    return (set(coordinator.client.abgeschaltet) - zurueck) | betroffen


def _umfang(hass, entry, coordinator, aus: frozenset[str], profil: str, takte: dict) -> float:
    alle = anmeldungen(hass, entry, coordinator, ())
    return coordinator.client.abrufumfang_wenn(
        profil,
        takte,
        _abgeschaltet_wenn(hass, entry, coordinator, aus),
        anmeldungen(hass, entry, coordinator, aus),
        set(alle),
    )["anfragen_je_durchlauf"]


def _takte_schongang(abstand_s: float) -> dict[str, int]:
    """Takte unter dem Budget; die Tagesklasse folgt dem Abstand wie im Abruf."""
    return {**POLL_TAKTE_UNTER_BUDGET, POLL_TAEGLICH: max(1, round(TAG_S / abstand_s))}


def _abstand_im_abruf(coordinator: Any) -> int | None:
    """Der Abstand, nach dem der Abruf im Schongang die Tagesklasse rechnet; sonst None."""
    protokoll = getattr(coordinator.client, "zugriffsprotokoll", None)
    return protokoll.abstand_s if protokoll is not None and protokoll.unter_budget else None


def _koordinatoren(entry: ConfigEntry) -> Mapping[str, Any]:
    from .erkennungsstand import laufzeitdaten

    return (laufzeitdaten(entry) or {}).get("coordinators") or {}


def rechnung(
    hass: HomeAssistant, entry: ConfigEntry, host: str, coordinator: Any, aus: Iterable[str]
) -> dict[str, Any]:
    """Anfragen je Durchlauf in beiden Profilen, Abstand im Schongang, Tage bis zum Hinweis im Standard."""
    from .abruflage import standardtakt
    from .erkennungsstand import laufzeit_der_anlage

    aus = wirksam(aus)
    takt = standardtakt(entry, coordinator)
    laufzeit = laufzeit_der_anlage(entry, host)
    # Die Tagesklasse hängt am Abstand: der des Abrufs, sonst ein erster Durchgang ohne sie.
    if not (abstand := _abstand_im_abruf(coordinator)):
        vorab = _umfang(hass, entry, coordinator, aus, PROFIL_SCHONGANG, _takte_schongang(TAG_S))
        abstand = abrufrechnung(vorab, takt, POLL_TAKTE_UNTER_BUDGET, laufzeit)["abstand_s"]
    takte = _takte_schongang(abstand)
    schongang = _umfang(hass, entry, coordinator, aus, PROFIL_SCHONGANG, takte)
    standard = _umfang(hass, entry, coordinator, aus, PROFIL_STANDARD, poll_takte(takt))
    gerechnet = abrufrechnung(schongang, takt, takte, laufzeit)
    registry = er.async_get(hass)
    andere = kennungen_aus(
        hass, entry, {h: c for h, c in _koordinatoren(entry).items() if h != host}
    )
    betroffen = _mit_system(hass, entry, kennungen(hass, entry, coordinator, aus) | andere) - andere
    return {
        "aus": [f for f in FUNKTIONEN if f in aus],
        "schongang": {
            "anfragen_je_durchlauf": schongang,
            "abstand_s": gerechnet["abstand_s"],
            "laufzeit_tage": laufzeit,
        },
        "standard": {
            "anfragen_je_durchlauf": standard,
            "tage_bis_hinweis": abrufrechnung(standard, takt, poll_takte(takt))["tage_bis_hinweis"],
        },
        "abgeschaltet": sum(
            1
            for e in er.async_entries_for_config_entry(registry, entry.entry_id)
            if e.unique_id in betroffen
            and not vom_nutzer_behalten(e)
            and (e.disabled_by is None or vom_sparbestand(e))
        ),
    }


# --- Hinweise -------------------------------------------------------------------


def _kennung(praefix: str, entry: ConfigEntry, host: str) -> str:
    return f"{praefix}_{entry.entry_id}_{host}"


@callback
def hinweise_pflegen(
    hass: HomeAssistant, entry: ConfigEntry, coordinators: Mapping[str, Any]
) -> None:
    """Angebot an Touch 2.x ohne Wahl; Hinweis, wenn der Sparbestand an einer anderen Steuerung gilt."""
    for host, coordinator in coordinators.items():
        client = coordinator.client
        anlage = getattr(coordinator, "label", "") or host
        zeigen = {
            HINWEIS_ANGEBOT: angebot(client.geraeteinfo) and gespeichert(entry, host) is None,
            HINWEIS_OHNE_TOUCH: bool(client.geraeteinfo)
            and not ist_touch(client.geraeteinfo)
            and bool(aus_der_anlage(entry, host)),
        }
        for praefix, an in zeigen.items():
            kennung = _kennung(praefix, entry, host)
            if not an:
                ir.async_delete_issue(hass, DOMAIN, kennung)
                continue
            ir.async_create_issue(
                hass,
                DOMAIN,
                kennung,
                is_fixable=False,
                is_persistent=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=praefix,
                translation_placeholders={"anlage": anlage},
            )
