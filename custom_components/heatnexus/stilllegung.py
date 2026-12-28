"""Entitäten stilllegen, die es nach der aktuellen Auswahl nicht mehr gibt.

Eine abgewählte Ebene ist eine Entscheidung: ihre Einträge fallen weg, ebenso was
HeatNexus selbst nicht mehr anbietet. Ein Datenpunkt, den die Anlage nicht mehr
liefert, wird nur abgeschaltet.
"""

from __future__ import annotations

from collections.abc import Callable
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from . import aufnehmen, geraete, kanonisch, sparbestand, verwaiste
from .client import WindhagerHttpClient
from .const import (
    ADVANCED_LEVELS,
    DOMAIN,
    FCT_ENTITY_MAP,
    LEVEL_OEM,
    SIGNAL_NEUE_ENTITAETEN,
)
from .erkennungsstand import ausstehend, laufzeitdaten
from .lon import im_grundumfang
from .speicher import ablegen

_LOGGER = logging.getLogger(__name__)


def umfang_verkleinert(alt: dict[str, dict], neu: dict[str, dict]) -> bool:
    """Prüfen, ob der Nutzer am Umfang etwas abgewählt hat.

    Nur dann werden Entitäten wirklich gelöscht. Fällt dagegen ein Datenpunkt
    weg, weil ihn die Anlage nicht mehr liefert, steckt keine Entscheidung
    dahinter – dort wird nur stillgelegt.

    Als Abwahl gilt jeder Schalter des Umfangs, der von an auf aus ging, und
    jede Liste, aus der etwas verschwand. Intervall, Zugang und Sprache sind
    weder Schalter noch Liste und entfernen auch keinen Datenpunkt.
    """
    for host, alt_umfang in alt.items():
        neu_umfang = neu.get(host)
        if neu_umfang is None:
            return True
        if _bus_abgewaehlt(alt_umfang, neu_umfang):
            return True
        for schluessel, alt_wert in alt_umfang.items():
            if schluessel == "lon":
                continue
            neu_wert = neu_umfang.get(schluessel)
            if isinstance(alt_wert, bool) and alt_wert and not neu_wert:
                return True
            # Die Differenz statt der echten Teilmenge: Wer eine Ebene abwählt
            # und gleichzeitig eine andere hinzunimmt, hat trotzdem abgewählt.
            if isinstance(alt_wert, list) and set(alt_wert) - set(neu_wert or ()):
                return True
    return False


def _bus_abgewaehlt(alt: dict, neu: dict) -> bool:
    """Ob der Nutzer den Bus auf „aus“ stellte; „automatisch“ (`None`) ist keine Abwahl."""
    return alt.get("lon", False) is not False and neu.get("lon", False) is False


def _bus_verkleinert(alt: dict, neu: dict) -> bool:
    """Ob der Bus oder sein Grundumfang abgewählt wurde."""
    return _bus_abgewaehlt(alt, neu) or (
        bool(alt.get("lon_grundumfang")) and not neu.get("lon_grundumfang")
    )


def _teil_der_abwahl(alt: dict, neu: dict) -> Callable[[dict], bool]:
    """Prüfung, ob eine alte Beschreibung zum abgewählten Teil des Umfangs gehört."""
    ebenen = set(alt.get("levels") or ()) - set(neu.get("levels") or ())
    zusatz = set(alt.get("zusatzwerte") or ()) - set(neu.get("zusatzwerte") or ())
    fach_gesperrt = bool(alt.get("writable_advanced")) and not neu.get("writable_advanced")
    bus_weg = _bus_verkleinert(alt, neu)

    def passt(beschreibung: dict) -> bool:
        kennung = beschreibung.get("id") or ""
        ebene = beschreibung.get("level")
        return (
            ebene in ebenen
            or kennung in zusatz
            or (fach_gesperrt and ebene in ADVANCED_LEVELS)
            or (bus_weg and "-nv-" in kennung)
        )

    return passt


def abgewaehlte_kennungen(
    alt: dict, neu: dict | None, beschreibungen: list[dict]
) -> dict[str, str | None]:
    """Kennung und Gerät jeder alten Beschreibung, die der Nutzer abgewählt hat.

    Das Gerät ist None, wenn die ganze Anlage wegfiel. Sonst schützt es die
    Waisen eines Geräts, das beim neuen Einlesen gar nicht antwortete.
    """
    if neu is None:
        return {d["id"]: None for d in beschreibungen if d.get("id")}
    passt = _teil_der_abwahl(alt, neu)
    return {d["id"]: d.get("device_id") or "" for d in beschreibungen if d.get("id") and passt(d)}


def ruhende_kennungen(alt: dict, neu: dict | None, beschreibungen: list[dict]) -> set[str]:
    """Die Fachparameter, die mit „sofort aktivieren“ an waren und nach der Abwahl ruhen.

    Was die Erkennung schon vorher abgeschaltet anlegte, hat der Nutzer selbst eingeschaltet; es bleibt.
    """
    if neu is None or not alt.get("enable_advanced") or neu.get("enable_advanced"):
        return set()
    return {
        d["id"]
        for d in beschreibungen
        if d.get("id") and d.get("level") in ADVANCED_LEVELS and d.get("enabled_default", True)
    }


def ruhende_aus_stand(stored, scope: dict, version: str) -> set[str]:
    """Dieselben Fachparameter, abgelesen am gespeicherten Stand; eine Aktualisierung schaltet nichts ab."""
    if not abwahl_im_stand(stored, scope) or stored.get("version") != version:
        return set()
    beschreibungen = (stored.get("data") or {}).get("devices") or []
    return ruhende_kennungen(stored["umfang"], scope, beschreibungen)


async def ruhe_festhalten(store: Store, stored, scope: dict) -> None:
    """Den Stand nachziehen, damit dieselbe Abwahl nach einem Neustart nicht noch einmal gilt."""
    umfang = stored.get("umfang") if isinstance(stored, dict) else None
    aktiv = bool(scope.get("enable_advanced"))
    if isinstance(umfang, dict) and bool(umfang.get("enable_advanced")) != aktiv:
        await ablegen(store, {**stored, "umfang": {**umfang, "enable_advanced": aktiv}})


def im_grundbestand(beschreibung: dict) -> bool:
    """Ob die Adresse in der kuratierten Tabelle steht und ohne ihre Fachebene angelegt bleibt."""
    oid = beschreibung.get("oid") or ""
    return any(
        oid.endswith(definition["oid"]) and definition.get("ebene") not in ADVANCED_LEVELS
        for definition in FCT_ENTITY_MAP.get(beschreibung.get("fct_type"), [])
    )


def entfallende_entitaeten(
    hass: HomeAssistant, entry: ConfigEntry, alt: dict, neu: dict, client: WindhagerHttpClient
) -> set[str]:
    """Die Entitäten, die das Speichern dieses Umfangs samt Namen und Bezügen löscht."""
    ebenen = set(alt.get("levels") or ()) - set(neu.get("levels") or ())
    gesperrt = bool(alt.get("writable_advanced")) and not neu.get("writable_advanced")
    aufgenommen = set(neu.get("aufgenommen") or ())
    # „Automatisch“ löst erst die Erkennung auf; bis dahin gilt, was der Client gerade liest.
    bus = neu.get("lon") if neu.get("lon") is not None else client.lon
    bus_kleiner = _bus_verkleinert(alt, neu)
    weg: set[str] = set()
    nur_eingabe: set[str] = set()
    for d in client.devices:
        kennung = d.get("id")
        if d.get("nv_name"):
            bleibt = bus or (neu.get("lon_grundumfang") and im_grundumfang(d.get("kanonisch")))
            if bus_kleiner and not bleibt:
                weg.add(kennung)
        elif d.get("level") in ebenen and kennung not in aufgenommen and not im_grundbestand(d):
            weg.add(kennung)
        elif gesperrt and d.get("level") in ADVANCED_LEVELS:
            nur_eingabe.add(kennung)
        elif d.get("level") == LEVEL_OEM and LEVEL_OEM in ebenen and kennung in aufgenommen:
            # Ohne die Werksebene ist ein aufgenommener Werkswert nur lesbar; sein Eingabefeld entfällt.
            nur_eingabe.add(kennung)
    return {
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.unique_id in weg
        or (e.unique_id in nur_eingabe and e.domain in {*SCHREIBDOMAENEN, "button"})
    }


def abwahl_aus_stand(stored, scope: dict) -> dict[str, str | None]:
    """Die abgewählten Kennungen, abgelesen am gespeicherten Stand einer Anlage."""
    if not abwahl_im_stand(stored, scope):
        return {}
    beschreibungen = (stored.get("data") or {}).get("devices") or []
    return abgewaehlte_kennungen(stored["umfang"], scope, beschreibungen)


def abwahl_im_stand(stored, scope: dict) -> bool:
    """Ob der gespeicherte Stand einen größeren Umfang nennt als der aktuelle.

    Der Vergleich im Arbeitsspeicher kennt nur den Moment der Änderung, der
    Stand auf der Platte überlebt den Neustart. Ein Stand ohne `umfang` stammt
    aus einer älteren Fassung und löst nichts aus.
    """
    if not isinstance(stored, dict):
        return False
    alt = stored.get("umfang")
    if not isinstance(alt, dict):
        return False
    return umfang_verkleinert({"anlage": alt}, {"anlage": scope})


def quelle_abgeschaltet(unique_id: str | None, umfaenge: dict[str, dict]) -> bool:
    """Ob eine Waise zu einer Quelle gehört, die der Nutzer abgeschaltet hat.

    Netzwerkvariablen tragen `-nv-` in der Kennung (`lon.kennungsteil`); bei
    abgewähltem Bus sind sie der Rest einer Entscheidung und werden gelöscht.
    „Automatisch“ löscht nichts. Für alles andere entscheidet der Umfangsvergleich.
    """
    if "-nv-" not in (unique_id or ""):
        return False
    return all(umfang.get("lon", False) is False for umfang in umfaenge.values())


# Was HeatNexus selbst aus dem Umfang genommen hat, je Domäne und Adresse. Verwaist ist das
# keine Lücke der Anlage, sondern eine Entscheidung: Es wird gelöscht, nicht stillgelegt.
# Ein Eingabefeld auf einer Adresse, die nur Anzeige ist, gehört dazu.
BEWUSST_ENTFALLEN: frozenset[tuple[str, str]] = frozenset(
    {("select", "9/75"), ("select", "39/94"), ("number", "43/45"), ("sensor", "60/5")}
    # Leere Uhrzeiten am BioWIN waren abgeschaltete Anzeigen und sind jetzt Uhrzeitfelder.
    | {("sensor", "14/72"), ("sensor", "14/73"), ("sensor", "14/79")}
    | {("number", adresse) for adressen in geraete.NUR_ANZEIGE.values() for adresse in adressen}
)

# Einzelne Entitäten, die HeatNexus durch eine andere ersetzt hat: Domäne und Kennungsende.
# Der Schalter der Automatik ging in der Auswahl „Automatik-Modus" auf, die Schalter für
# Kaminkehrer und Lagerraumbefüllung in Tasten.
ERSETZT: frozenset[tuple[str, str]] = frozenset(
    {
        ("switch", "-automatik-schalter"),
        ("switch", "-9-75-0-kaminkehrer"),
        ("switch", "-9-75-0-befuellen"),
        # Starts der Wärmepumpe ab ihrem eigenen Start zählen nichts; der Wert entfällt.
        ("sensor", "-52-56-0-start"),
        # `0/97` ist ein Sollwert und kein Alarmcode; der Fehlertext darauf entfällt.
        ("sensor", "-0-97-0-text"),
    }
)


# Plattformen, auf denen ein Fachparameter ohne Freigabe nicht mehr entsteht.
SCHREIBDOMAENEN = frozenset({"number", "select", "switch", "time", "date"})


def nur_lesende_fachparameter(coordinators: dict) -> frozenset[str]:
    """Kennungen der Service- und Werksparameter, die ohne Freigabe nur Anzeige sind."""
    return frozenset(
        d.get("id")
        for c in coordinators.values()
        if not getattr(c.client, "writable_advanced", False)
        for d in (c.data or {}).get("devices", [])
        if d.get("level") in ADVANCED_LEVELS
    )


def abgeschaltete_kennungen(hass: HomeAssistant, entry: ConfigEntry) -> set[str]:
    """Kennungen der Entitäten dieses Eintrags, die in HA abgeschaltet sind."""
    registry = er.async_get(hass)
    return {
        eintrag.unique_id
        for eintrag in er.async_entries_for_config_entry(registry, entry.entry_id)
        if eintrag.disabled_by is not None
    }


def messwerte(coordinators: dict) -> frozenset[str]:
    """Kennungen, die HeatNexus ausdrücklich als Messwert einstuft, nicht als Zähler."""
    return frozenset(
        d["id"]
        for c in coordinators.values()
        for d in (c.data or {}).get("devices", [])
        if d.get("id") and d.get("state_class") == "measurement"
    )


def zuwachs_ohne_zaehler(eintrag: er.RegistryEntry, messwert: frozenset[str]) -> bool:
    """Ob „heute“ oder „seit Start“ zu einem Wert gehört, der kein Zähler mehr ist."""
    return eintrag.domain == "sensor" and verwaiste.zuwachs_quelle(eintrag.unique_id) in messwert


def endgueltig_weg(
    eintrag: er.RegistryEntry,
    umfaenge: dict[str, dict],
    nur_lesend: frozenset[str] = frozenset(),
    messwert: frozenset[str] = frozenset(),
) -> bool:
    """Ob eine Waise gelöscht wird statt stillgelegt, ohne dass der Nutzer etwas abwählte."""
    if (eintrag.domain, kanonisch.gnmn(eintrag.unique_id)) in BEWUSST_ENTFALLEN:
        return True
    # Das alte Eingabefeld eines Fachparameters: Die Anzeige trägt dieselbe Kennung.
    if eintrag.domain in SCHREIBDOMAENEN and eintrag.unique_id in nur_lesend:
        return True
    kennung = eintrag.unique_id or ""
    if any(eintrag.domain == d and kennung.endswith(ende) for d, ende in ERSETZT):
        return True
    if zuwachs_ohne_zaehler(eintrag, messwert):
        return True
    return quelle_abgeschaltet(eintrag.unique_id, umfaenge)


def abwahl_vormerken(
    hass: HomeAssistant, entry: ConfigEntry, kennungen: dict[str, str | None]
) -> None:
    """Merken, welche Kennungen der nächste Ladevorgang nach einer Abwahl löschen darf."""
    offen = hass.data.setdefault(DOMAIN, {}).setdefault("_abwahl", {})
    offen[entry.entry_id] = {**offen.get(entry.entry_id, {}), **kennungen}


def abwahl_abholen(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, str | None]:
    """Die Vormerkung einlösen – sie gilt genau einmal."""
    offen = hass.data.get(DOMAIN, {}).get("_abwahl")
    if not isinstance(offen, dict):
        return {}
    return offen.pop(entry.entry_id, {})


def ruhe_vormerken(hass: HomeAssistant, entry: ConfigEntry, kennungen: set[str]) -> None:
    """Merken, welche Fachparameter der nächste Ladevorgang abschaltet; gelöscht wird keiner."""
    offen = hass.data.setdefault(DOMAIN, {}).setdefault("_ruhe", {})
    offen[entry.entry_id] = offen.get(entry.entry_id, set()) | kennungen


def ruhe_abholen(hass: HomeAssistant, entry: ConfigEntry) -> set[str]:
    """Die Vormerkung einlösen – sie gilt genau einmal."""
    return hass.data.get(DOMAIN, {}).get("_ruhe", {}).pop(entry.entry_id, set())


def _abgewaehlt(unique_id: str | None, abgewaehlt: dict[str, str | None], geantwortet: set) -> bool:
    """Ob eine Waise zum abgewählten Teil gehört und ihr Gerät beim Einlesen antwortete."""
    if unique_id not in abgewaehlt:
        return False
    geraet = abgewaehlt[unique_id]
    # Ein Gerät ohne jeden Datenpunkt hat nicht geantwortet; seine Entitäten bleiben.
    return geraet is None or geraet in geantwortet


def _abgleich_moeglich(hass: HomeAssistant, entry: ConfigEntry, coordinators: dict) -> bool:
    """Ob der Bestand der Anlage für den Abgleich taugt."""
    if ausstehend(entry):
        # Die Kennungen der fehlenden Steuerung sind unbekannt; ein früherer Hinweis zählte ohne sie.
        verwaiste.hinweis_pflegen(hass, entry, 0)
        return False
    if not all(getattr(c.client, "_vollstaendig", False) for c in coordinators.values()):
        # Vor dem Vollabzug ist die Liste noch unvollständig – nichts anfassen.
        return False
    # Keine Daten heißen nicht: keine Datenpunkte. Ein Erkennungsstand aus dem
    # Zwischenspeicher gilt sofort als vollständig, der erste Abruf kann aber
    # in die Zeitüberschreitung laufen. Dann gälte jede Entität als abgewählt.
    if any(not (coordinator.data or {}).get("devices") for coordinator in coordinators.values()):
        _LOGGER.debug("Abruf noch ohne Daten – es wird nichts stillgelegt")
        # Ein früherer Hinweis nennt eine Zahl, die hier niemand nachrechnen kann.
        verwaiste.hinweis_pflegen(hass, entry, 0)
        return False
    return True


def _zusatzwert_nachziehen(
    registry: er.EntityRegistry, eintrag: er.RegistryEntry, standardmaessig_an: bool
) -> int:
    """Einen Zusatzwert der Auswahl in den Optionen folgen lassen; 1, wenn er wieder an ist.

    Das Häkchen ist die Entscheidung, auch wenn jemand den Wert von Hand
    eingeschaltet hat. Sonst ließe es sich nie zurücknehmen.
    """
    gewuenscht = None if standardmaessig_an else er.RegistryEntryDisabler.INTEGRATION
    if eintrag.disabled_by is gewuenscht:
        return 0
    registry.async_update_entity(eintrag.entity_id, disabled_by=gewuenscht)
    return int(gewuenscht is None)


def _soll_ruhen(eintrag: er.RegistryEntry, ruhende: set[str], ab_werk: dict[str, bool]) -> bool:
    """Ob ein aktiver Fachparameter nach der Abwahl ruht; was auch im Alltag an wäre, bleibt."""
    kennung = eintrag.unique_id
    return kennung in ruhende and eintrag.disabled_by is None and not ab_werk.get(kennung, True)


def _verwaiste_behandeln(
    registry: er.EntityRegistry, eintrag: er.RegistryEntry, entfernen: bool
) -> bool:
    """Eine Waise löschen oder stilllegen; True, wenn sie stehen bleibt."""
    if entfernen:
        registry.async_remove(eintrag.entity_id)
        return False
    if eintrag.disabled_by is None:
        _LOGGER.debug("Lege abgewählte Entität %s still", eintrag.entity_id)
        registry.async_update_entity(
            eintrag.entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
        )
    return True


def _zusatzwerte(coordinators: dict) -> set:
    """Die selbst gebildeten Werte: Nur bei ihnen schlägt die Auswahl eine Einschaltung von Hand."""
    return {
        beschreibung.get("id")
        for coordinator in coordinators.values()
        for beschreibung in (coordinator.data or {}).get("devices", [])
        if beschreibung.get("type") in WindhagerHttpClient.ZUSATZTYPEN
    }


def _antwortende_geraete(coordinators: dict) -> set:
    """Die Geräte, von denen beim Einlesen mindestens ein Datenpunkt kam."""
    return {
        beschreibung.get("device_id")
        for coordinator in coordinators.values()
        for beschreibung in (coordinator.data or {}).get("devices", [])
    }


def abgewaehlte_entitaeten_stilllegen(
    hass: HomeAssistant, entry: ConfigEntry, coordinators: dict
) -> None:
    """Entitäten aufräumen, die es nach der aktuellen Auswahl nicht mehr gibt.

    Was mit ihnen geschieht, hängt davon ab, **warum** sie weg sind:

    * Der Nutzer hat eine Bedienebene **abgewählt** – eine bewusste
      Entscheidung. Dann werden ihre Einträge gelöscht, sonst stünden sie
      dauerhaft als abgeschaltete Zeilen in der Integrationsübersicht.
    * Die Anlage liefert den Datenpunkt nicht mehr (Umbau, andere Firmware).
      Dann werden sie nur **stillgelegt**: Kommt er zurück, sind eigene Namen,
      Symbole, Bereichszuordnung und Verlauf noch da.
    """
    if not _abgleich_moeglich(hass, entry, coordinators):
        return

    abgewaehlt = abwahl_abholen(hass, entry)
    ruhende = ruhe_abholen(hass, entry)
    geantwortet = _antwortende_geraete(coordinators)
    # Entitäten der Serviceebene sind absichtlich deaktiviert angelegt; sie
    # dürfen beim Wiederdazuwählen nicht versehentlich eingeschaltet werden.
    standardmaessig_an = verwaiste.bekannte_kennungen(entry, coordinators, hass)
    zusatzwerte = _zusatzwerte(coordinators)
    umfaenge = (laufzeitdaten(entry) or {}).get("umfang") or {}
    registry = er.async_get(hass)
    entfernt = ohne_datenpunkt = wieder_an = 0
    # Dieselbe Regel wie der Reparatureintrag: Kennung **und** Domäne. Sonst
    # gilt eine Zeile hier als vorhanden, die dort verwaist heißt.
    # Behaltene zählen hier mit: Eine Abwahl löscht auch sie.
    verwaiste_ids = {
        e.entity_id for e in verwaiste.finden(hass, entry, coordinators, behaltene=True)
    }
    verwaiste.merkliste_aufraeumen(hass, entry, verwaiste_ids)
    nur_lesend = nur_lesende_fachparameter(coordinators)
    messwert = messwerte(coordinators)
    von_integration = er.RegistryEntryDisabler.INTEGRATION
    # Was der Sparbestand abwählt, wird abgeschaltet, nie gelöscht; Zusatzwerte folgen ihrem Häkchen.
    im_sparbestand = sparbestand.kennungen_aus(hass, entry, coordinators) - zusatzwerte
    wieder_an += aufnehmen.gewaehlte_einschalten(hass, entry, verwaiste_ids, im_sparbestand)
    for eintrag in list(er.async_entries_for_config_entry(registry, entry.entry_id)):
        if eintrag.entity_id in verwaiste_ids:
            entfernen = endgueltig_weg(eintrag, umfaenge, nur_lesend, messwert) or _abgewaehlt(
                eintrag.unique_id, abgewaehlt, geantwortet
            )
            if _verwaiste_behandeln(registry, eintrag, entfernen):
                ohne_datenpunkt += not verwaiste.ohne_hinweis(eintrag, standardmaessig_an)
            else:
                entfernt += 1
        elif (folge := sparbestand.abgleichen(registry, eintrag, im_sparbestand)) is not None:
            wieder_an += folge > 0
        elif eintrag.unique_id in zusatzwerte and eintrag.disabled_by in (None, von_integration):
            wieder_an += _zusatzwert_nachziehen(
                registry, eintrag, standardmaessig_an[eintrag.unique_id]
            )
        elif _soll_ruhen(eintrag, ruhende, standardmaessig_an):
            registry.async_update_entity(eintrag.entity_id, disabled_by=von_integration)
        # Was an keinem Datenpunkt hängt (Anlagenzustand), bleibt, wie es ist.
        elif standardmaessig_an.get(eintrag.unique_id) and eintrag.disabled_by is von_integration:
            # Wieder dazugewählt – die eigene Stilllegung wird aufgehoben.
            # Eine Abschaltung durch den Nutzer (disabled_by USER) bleibt.
            _LOGGER.debug("Nehme %s wieder in Betrieb", eintrag.entity_id)
            registry.async_update_entity(eintrag.entity_id, disabled_by=None)
            wieder_an += 1

    if entfernt:
        _LOGGER.info(
            "%d Entitäten entfernt, weil sie abgewählt wurden oder nicht mehr vorgesehen sind",
            entfernt,
        )
    # Die Plattformen stehen zu diesem Zeitpunkt schon; eine gerade
    # eingeschaltete Entität entstünde sonst erst beim nächsten Laden.
    if wieder_an:
        async_dispatcher_send(hass, SIGNAL_NEUE_ENTITAETEN.format(entry.entry_id))
    # Stillgelegte ohne Datenpunkt bleiben stehen. Ob sie verschwinden, ist
    # eine Entscheidung des Nutzers – der Reparatureintrag holt sie ein.
    verwaiste.hinweis_pflegen(hass, entry, ohne_datenpunkt)
