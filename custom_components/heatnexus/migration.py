"""Bestehende Einträge auf die dauerhaften Kennungen umstellen.

Bis 0.1.0-beta.18 hingen Geräte- und Entitätskennungen an der IP-Adresse der
Anlage (``192-168-178-100-1-60-0-0-7-0``). Ein Adresswechsel legte damit alles
neu an: eigene Namen, Bereichszuordnung, Verlauf und Automationen waren weg.

Seit beta.19 tragen sie die ``neuronId`` – die Seriennummer des Bausteins, die
die Anlage in ihrer Struktur mitliefert. Sie bleibt gleich, egal unter welcher
Adresse die Anlage erreichbar ist.

Dieses Modul benennt vorhandene Einträge einmalig um. Die Zuordnung ist
eindeutig, weil jede Beschreibung beide Kennungen kennt: ``alt_id`` die
frühere, ``id`` die neue. Nichts wird gelöscht und nichts neu angelegt –
alle Anpassungen des Nutzers bleiben damit erhalten.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

from .const import AUTOMATIK_GERAET_ENDUNG, DOMAIN
from .entity import steuerung_kennung
from .erkennungsstand import ausstehend
from .geraete import ENTITAETEN, OHNE_NAMEN
from .registrierung import geraet_suchen

_LOGGER = logging.getLogger(__name__)

# Kennungsendungen, deren ``entity_id`` bleibt. Ihr Anzeigename darf sich
# ändern, ihre Kennung nicht: Sie steckt in fremden Automationen und Karten.
BLEIBENDE_KENNUNGEN = ("-laufzeit", "-laufzeit-heute")
# Werte mit Zusatz an einer geteilten Adresse, etwa die Quittungstasten an `39/94`: Ihr Name
# folgt dem Eintrag, ihre Kennung `…-<gn>-<mn>-<idx>-<zusatz>` bleibt die einmal angelegte.
ZUSATZ_KENNUNG = re.compile(
    r"-\d+-\d+-\d+-(?:{})$".format(
        "|".join(
            sorted(
                {
                    re.escape(d["key_suffix"])
                    for liste in ENTITAETEN.values()
                    for d in liste
                    if d.get("key_suffix")
                }
            )
        )
    )
)

# Merker in den Entitätsoptionen: Diese ``entity_id`` ist angeglichen und bleibt.
# Ein späterer Name, etwa nach einem Sprachwechsel, ändert sie nicht mehr.
KENNUNG_FEST = "kennung_fest"

# Zähler ab dem Heizstart heißen „seit Heizstart“ statt „seit Start“. Die feste ID
# zieht einmal nach, wenn sie noch die von HeatNexus gebildete ist; der Merker hält das fest.
HEIZSTART = (
    ("seit Heizstart", "seit Start"),
    ("since heating start", "since start"),
    ("sinds start verwarming", "sinds start"),
)
HEIZSTART_NACHGEZOGEN = "heizstart_nachgezogen"


def _beschreibungen(coordinators: dict) -> list[dict[str, Any]]:
    return [
        beschreibung
        for coordinator in coordinators.values()
        for beschreibung in (coordinator.data or {}).get("devices", [])
    ]


def _geraete_umstellen(
    hass: HomeAssistant, entry_id: str, beschreibungen: list[dict[str, Any]]
) -> int:
    """Gerätekennungen von der Adresse auf die Seriennummer umstellen."""
    registry = dr.async_get(hass)
    paare = {
        b["alt_device_id"]: b["device_id"]
        for b in beschreibungen
        if b.get("alt_device_id") and b.get("device_id") and b["alt_device_id"] != b["device_id"]
    }

    umgestellt = 0
    for alt, neu in paare.items():
        geraet = geraet_suchen(registry, alt, entry_id)
        if geraet is None:
            continue
        if geraet_suchen(registry, neu, entry_id) is not None:
            # Das Ziel gibt es schon – dann ist die Umstellung gelaufen und
            # dies hier ein Überbleibsel.
            continue
        kennungen = {i for i in geraet.identifiers if i != (DOMAIN, alt)}
        kennungen.add((DOMAIN, neu))
        registry.async_update_device(geraet.id, new_identifiers=kennungen)
        umgestellt += 1
        _LOGGER.debug("Gerätekennung %s -> %s", alt, neu)
    return umgestellt


def _entitaeten_umstellen(
    hass: HomeAssistant, entry: ConfigEntry, beschreibungen: list[dict[str, Any]]
) -> int:
    """Entitätskennungen umstellen."""
    registry = er.async_get(hass)
    paare = {
        b["alt_id"]: b["id"]
        for b in beschreibungen
        if b.get("alt_id") and b.get("id") and b["alt_id"] != b["id"]
    }
    vorhanden = {
        eintrag.unique_id: eintrag
        for eintrag in er.async_entries_for_config_entry(registry, entry.entry_id)
    }

    umgestellt = 0
    for alt, neu in paare.items():
        eintrag = vorhanden.get(alt)
        if eintrag is None:
            continue
        if neu in vorhanden:
            _LOGGER.warning("Entitätskennung %s bleibt, %s ist schon vergeben", alt, neu)
            continue
        try:
            registry.async_update_entity(eintrag.entity_id, new_unique_id=neu)
        except ValueError as fehler:
            # Eine Kennung, die die Registry schon kennt, darf den Start nicht abbrechen.
            _LOGGER.warning("Entitätskennung %s bleibt, %s ist belegt: %s", alt, neu, fehler)
            continue
        vorhanden[neu] = eintrag
        umgestellt += 1
        _LOGGER.debug("Entitätskennung %s -> %s", alt, neu)
    return umgestellt


def _freie_kennung(registry: er.EntityRegistry, eintrag: Any, gewuenscht: str) -> str:
    """Eine freie ``entity_id`` vorschlagen, über die Fassungen hinweg.

    Drei Bauarten sind im Umlauf: mit eigener Kennung als Ausnahme, ohne sie,
    und unter neuem Namen. Ohne alle drei bricht die Angleichung beim Start.
    """
    aufruf = getattr(registry, "async_get_available_entity_id", None)
    if aufruf is None:
        aufruf = registry.async_generate_entity_id
    try:
        return aufruf(eintrag.domain, gewuenscht, current_entity_id=eintrag.entity_id)
    except TypeError:
        return aufruf(eintrag.domain, gewuenscht)


def _entity_ids_umstellen(hass: HomeAssistant, entry: ConfigEntry) -> int:
    """Entitäts-IDs auf das Schema „Gerät + Datenpunkt" bringen, je Entität einmal.

    Umbenannt wird nur bei freiem Zielnamen; eine vom Nutzer benannte Entität
    bleibt unangetastet, dort steckt eine Entscheidung drin.
    """
    registry = er.async_get(hass)
    geraete = dr.async_get(hass)

    umbenannt = 0
    for eintrag in list(er.async_entries_for_config_entry(registry, entry.entry_id)):
        if eintrag.name or (eintrag.options.get(DOMAIN) or {}).get(KENNUNG_FEST):
            continue
        kennung = str(eintrag.unique_id or "")
        if kennung.endswith(BLEIBENDE_KENNUNGEN) or ZUSATZ_KENNUNG.search(kennung):
            continue
        geraet = geraete.async_get(eintrag.device_id) if eintrag.device_id else None
        if geraet is None:
            continue
        geraetename = geraet.name_by_user or geraet.name or ""
        teile = [geraetename]
        if eintrag.original_name:
            teile.append(eintrag.original_name)
        # `async_generate_entity_id` ist abgekündigt und entfällt mit HA 2027.2; die neue
        # Funktion heißt anders und gibt es in älteren Fassungen noch nicht.
        # Deshalb erst die neue versuchen, dann die alte.
        gewuenscht = " ".join(t for t in teile if t)
        vorschlag = _freie_kennung(registry, eintrag, gewuenscht)
        # Weicht der Vorschlag vom Wunschnamen ab, hat HA einen Zähler angehängt:
        # Der Name ist belegt. Eine Ziffer am Ende des Namens selbst zählt nicht.
        belegt = vorschlag != f"{eintrag.domain}.{slugify(gewuenscht)}"
        if vorschlag != eintrag.entity_id and not belegt:
            registry.async_update_entity(eintrag.entity_id, new_entity_id=vorschlag)
            umbenannt += 1
            _LOGGER.debug("Entität %s -> %s", eintrag.entity_id, vorschlag)
        # Ohne Datenpunktnamen oder bei belegtem Ziel ist die Kennung noch unfertig.
        if eintrag.original_name and (vorschlag == eintrag.entity_id or not belegt):
            optionen = {**(eintrag.options.get(DOMAIN) or {}), KENNUNG_FEST: True}
            registry.async_update_entity_options(vorschlag, DOMAIN, optionen)
    return umbenannt


def _namenlose_festhalten(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """IDs festhalten, bevor ein Gerät namens „-“ oder ohne Namen nach seiner Bauart heißt."""
    registry = er.async_get(hass)
    geraete = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    namenlos = {
        kennung
        for geraet in geraete
        if (geraet.name or "").rpartition("·")[2].strip() in OHNE_NAMEN
        for _, kennung in geraet.identifiers
    }
    # Das Gerät der Automatik trägt den Namen seines Heizkreises und bekommt mit ihm einen neuen.
    namenlos |= {f"{kennung}{AUTOMATIK_GERAET_ENDUNG}" for kennung in namenlos}
    for geraet in geraete:
        if namenlos.isdisjoint(kennung for _, kennung in geraet.identifiers):
            continue
        for eintrag in er.async_entries_for_device(registry, geraet.id, True):
            optionen = eintrag.options.get(DOMAIN) or {}
            if eintrag.config_entry_id == entry.entry_id and not optionen.get(KENNUNG_FEST):
                registry.async_update_entity_options(
                    eintrag.entity_id, DOMAIN, {**optionen, KENNUNG_FEST: True}
                )


def async_kennungen_umstellen(hass: HomeAssistant, entry: ConfigEntry, coordinators: dict) -> None:
    """Die einmalige Umstellung ausführen.

    Läuft bei jedem Start, findet danach aber nichts mehr zu tun: Die alten
    Kennungen existieren dann nicht mehr.
    """
    _namenlose_festhalten(hass, entry)
    beschreibungen = _beschreibungen(coordinators)
    if not beschreibungen:
        return

    geraete = _geraete_umstellen(hass, entry.entry_id, beschreibungen)
    entitaeten = _entitaeten_umstellen(hass, entry, beschreibungen)
    if geraete or entitaeten:
        _LOGGER.info(
            "Auf dauerhafte Kennungen umgestellt: %d Geräte, %d Entitäten. "
            "Ein Wechsel der IP-Adresse legt jetzt nichts mehr neu an.",
            geraete,
            entitaeten,
        )


def entity_ids_umbenennen(
    hass: HomeAssistant, entry: ConfigEntry, alt: str, neu: str
) -> dict[str, str]:
    """IDs einer Steuerung auf ihre neue Bezeichnung umschreiben, auf Wunsch des Nutzers.

    Nur IDs, die mit der alten Bezeichnung beginnen und an einem ihrer Geräte hängen.
    """
    vorher, nachher = slugify(alt), slugify(neu)
    if not vorher or not nachher or vorher == nachher:
        return {}
    registry = er.async_get(hass)
    geraete = dr.async_get(hass)
    umbenannt: dict[str, str] = {}
    for eintrag in list(er.async_entries_for_config_entry(registry, entry.entry_id)):
        domaene, objekt = eintrag.entity_id.split(".", 1)
        if not objekt.startswith(f"{vorher}_"):
            continue
        geraet = geraete.async_get(eintrag.device_id) if eintrag.device_id else None
        name = (geraet.name or "") if geraet else ""
        if name != alt and not name.startswith(f"{alt} · "):
            continue
        ziel = f"{domaene}.{nachher}{objekt[len(vorher) :]}"
        # Eine Vorlage in YAML belegt eine ID, ohne im Register zu stehen.
        if registry.async_get(ziel) is not None or not hass.states.async_available(ziel):
            continue
        registry.async_update_entity(eintrag.entity_id, new_entity_id=ziel)
        umbenannt[eintrag.entity_id] = ziel
    return umbenannt


def _heizstart_ziel(registry: er.EntityRegistry, eintrag: Any, geraetename: str) -> str | None:
    """Die neue ID, wenn die alte noch der gebildete Name mit „seit Start“ ist und das Ziel frei."""
    name = eintrag.original_name or ""
    for neu, alt in HEIZSTART:
        if not name.endswith(neu):
            continue
        frueher = f"{eintrag.domain}.{slugify(f'{geraetename} {name[: -len(neu)]}{alt}')}"
        if eintrag.entity_id != frueher:
            return None
        gewuenscht = f"{geraetename} {name}"
        vorschlag = _freie_kennung(registry, eintrag, gewuenscht)
        return vorschlag if vorschlag == f"{eintrag.domain}.{slugify(gewuenscht)}" else ""
    return None


def _heizstart_nachziehen(hass: HomeAssistant, entry: ConfigEntry) -> int:
    """IDs der Zähler „seit Heizstart“ einmal angleichen; eine eigene Wahl des Nutzers bleibt."""
    registry = er.async_get(hass)
    geraete = dr.async_get(hass)
    umbenannt = 0
    for eintrag in list(er.async_entries_for_config_entry(registry, entry.entry_id)):
        optionen = eintrag.options.get(DOMAIN) or {}
        if eintrag.name or optionen.get(HEIZSTART_NACHGEZOGEN):
            continue
        name = eintrag.original_name or ""
        if not str(eintrag.unique_id or "").endswith("-start"):
            continue
        if not any(name.endswith(neu) for neu, _ in HEIZSTART):
            continue
        geraet = geraete.async_get(eintrag.device_id) if eintrag.device_id else None
        if geraet is None:
            continue
        ziel = _heizstart_ziel(registry, eintrag, geraet.name_by_user or geraet.name or "")
        # Leer heißt: Ziel belegt; ein späterer Start versucht es erneut.
        if ziel == "":
            continue
        kennung = eintrag.entity_id
        if ziel:
            registry.async_update_entity(kennung, new_entity_id=ziel)
            umbenannt += 1
            kennung = ziel
        optionen = {**optionen, HEIZSTART_NACHGEZOGEN: True}
        registry.async_update_entity_options(kennung, DOMAIN, optionen)
    return umbenannt


def async_entity_ids_umstellen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Die Entitäts-IDs an das Namensschema angleichen, sobald keine Steuerung mehr aussteht."""
    if ausstehend(entry):
        return
    umbenannt = _entity_ids_umstellen(hass, entry) + _heizstart_nachziehen(hass, entry)
    if umbenannt:
        _LOGGER.info(
            "%d Entitäten umbenannt – die Kennung enthält jetzt Anlage und Anlagenteil.",
            umbenannt,
        )


def steuerung_umstellen(registry, entry_id: str, alt: str, neu: str) -> None:
    """Die Kennung des Steuerungs-Geräts auf die Seriennummer umschreiben."""
    geraet = geraet_suchen(registry, alt, entry_id)
    if geraet is None or geraet_suchen(registry, neu, entry_id) is not None:
        return
    kennungen = {i for i in geraet.identifiers if i != (DOMAIN, alt)}
    kennungen.add((DOMAIN, neu))
    registry.async_update_device(geraet.id, new_identifiers=kennungen)
    _LOGGER.debug("Kennung der Steuerung %s -> %s", alt, neu)


def geraetenamen_angleichen(registry, entry: ConfigEntry, coordinators: dict) -> None:
    """Namen bestehender Geräte an das aktuelle Schema angleichen.

    Home Assistant übernimmt geänderte Gerätenamen nicht immer von selbst.
    Eine eigene Umbenennung durch den Nutzer bleibt unangetastet.
    """
    for coordinator in coordinators.values():
        steuerung = geraet_suchen(registry, steuerung_kennung(coordinator), entry.entry_id)
        for beschreibung in (coordinator.data or {}).get("devices", []):
            kennung = beschreibung.get("device_id")
            funktion = (beschreibung.get("device_name") or "").strip()
            if not kennung or not funktion:
                continue
            geraet = geraet_suchen(registry, kennung, entry.entry_id)
            if geraet is None:
                continue
            gewuenscht = f"{coordinator.label} · {funktion}"
            if (
                coordinator.label
                and coordinator.label != funktion
                and geraet.name != gewuenscht
                and steuerung is not None
            ):
                registry.async_update_device(geraet.id, name=gewuenscht, via_device_id=steuerung.id)
