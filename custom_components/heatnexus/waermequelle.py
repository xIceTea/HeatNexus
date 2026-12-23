"""Wärmequellen, die nicht an der Windhager-Steuerung hängen.

Sie stehen in den Optionen, nicht im Abzug der Anlage: Ein Heizstab meldet
der Steuerung nichts. Je Quelle entsteht ein eigenes Gerät; wann sie Wärme
liefert, entscheidet `bedingung`.
"""

from __future__ import annotations

from collections.abc import Mapping
import re
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo

from . import bedingung, texte
from .const import DOMAIN, QUELLEN_ARTEN, QUELLEN_MAX, QUELLEN_TEMPERATUREN, SUBEINTRAG_QUELLE
from .entity import steuerung_kennung, steuerung_verweis
from .registrierung import untereintraege

TYP = SUBEINTRAG_QUELLE
# Brennstoffbuch und Reinigung an Kessel und Ofen; leer heißt aus.
BUCH_FELDER = ("saecke", "reinigung_h")


def quelle_id(vorhandene: list[dict[str, Any]]) -> str:
    """Eine Kennung, die es noch nie gab: die Uhrzeit des Anlegens.

    Sie hängt an der Entität und am Brennstoffbuch; eine wiederholte erbte beides von der
    entfernten Quelle.
    """
    genommen = {str(q.get("id") or "") for q in vorhandene}
    nummer = int(time.time())
    while f"q{nummer}" in genommen:
        nummer += 1
    return f"q{nummer}"


def quellen_pruefen(roh: Any) -> list[dict[str, Any]]:
    """Gespeicherte Wärmequellen auf ihre Form bringen.

    Eine Quelle ohne Kennung, Namen oder auswertbare Bedingung fällt weg —
    sonst entstünde eine Entität, die nie etwas anderes als Nein sagen kann.
    """
    ergebnis: list[dict[str, Any]] = []
    for eintrag in roh if isinstance(roh, list) else []:
        if not isinstance(eintrag, Mapping):
            continue
        kennung = str(eintrag.get("id") or "").strip()
        name = str(eintrag.get("name") or "").strip()
        art = eintrag.get("art")
        regel = eintrag.get("bedingung")
        if not kennung or not name or art not in QUELLEN_ARTEN:
            continue
        if not isinstance(regel, Mapping) or not bedingung.vollstaendig(dict(regel)):
            continue
        ergebnis.append(
            {
                "id": kennung,
                "name": name,
                "art": art,
                "pumpe": bool(eintrag.get("pumpe")),
                "bedingung": bedingung_pruefen(regel),
            }
        )
    return ergebnis[:QUELLEN_MAX]


def bedingung_pruefen(roh: Mapping[str, Any]) -> dict[str, Any]:
    """Nur die Felder übernehmen, die zu dieser Bedingungsart gehören.

    Ein Wechsel der Art lässt sonst die Grenzen der vorigen stehen, und die
    Auswertung liest sie weiter.
    """
    regel: dict[str, Any] = {"art": roh["art"], "quelle": str(roh["quelle"])}
    if regel["art"] == bedingung.ART_ZUSTAND:
        if zustaende := roh.get("zustaende"):
            regel["zustaende"] = [str(z) for z in zustaende]
        return regel
    if regel["art"] == bedingung.ART_DIFFERENZ and (gegen := roh.get("gegen")):
        regel["gegen"] = str(gegen)
    for grenze in ("ein", "aus"):
        try:
            regel[grenze] = float(roh[grenze])
        except (KeyError, TypeError, ValueError):
            continue
    return regel


def subeintraege(entry: ConfigEntry) -> list[Any]:
    """Die Subeinträge, die eine Wärmequelle beschreiben."""
    return [s for s in (entry.subentries or {}).values() if s.subentry_type == TYP]


def der_anlage(entry: ConfigEntry, host: str) -> list[dict[str, Any]]:
    """Die Wärmequellen einer Anlage aus ihren Subeinträgen."""
    quellen = []
    for sub in subeintraege(entry):
        daten = sub.data or {}
        if daten.get("host") != host or daten.get("art") not in QUELLEN_ARTEN:
            continue
        if not daten.get("id"):
            continue
        quellen.append(
            {
                "id": daten["id"],
                "name": sub.title,
                "art": daten["art"],
                "pumpe": bool(daten.get("pumpe")),
                **{feld: daten.get(feld) or None for feld in QUELLEN_TEMPERATUREN},
                **{feld: daten.get(feld) or None for feld in BUCH_FELDER},
                "bedingung": dict(daten.get("bedingung") or {}),
                "subentry_id": sub.subentry_id,
            }
        )
    return quellen


def der_anlage_von(coordinator: Any) -> list[dict[str, Any]]:
    """Die Wärmequellen an der Steuerung eines Koordinators; ohne Eintrag oder Adresse keine."""
    entry, host = getattr(coordinator, "config_entry", None), getattr(coordinator, "host", None)
    if entry is None or not isinstance(host, str):
        return []
    return der_anlage(entry, host)


def bauart(hass: Any, entity_id: str) -> str | None:
    """Bauart der Quelle hinter ihrer Wärmelieferung; eine fremde Entität hat keine."""
    eintrag = er.async_get(hass).async_get(entity_id)
    sub_id = getattr(eintrag, "config_subentry_id", None)
    if eintrag is None or eintrag.platform != DOMAIN or sub_id is None:
        return None
    entry = hass.config_entries.async_get_entry(eintrag.config_entry_id)
    sub = (entry.subentries or {}).get(sub_id) if entry is not None else None
    if sub is None or sub.subentry_type != TYP:
        return None
    return (sub.data or {}).get("art")


def geraete_entflechten(registry: Any, entry: ConfigEntry) -> int:
    """Geräte der Quellen vom Haupteintrag lösen.

    Eine Quelle gehört ihrem Subeintrag. Hängt ihr Gerät zusätzlich am
    Haupteintrag, steht es zweimal in der Übersicht der Integration.
    """
    kennungen = {sub.subentry_id for sub in subeintraege(entry)}
    geloest = 0
    for geraet in dr.async_entries_for_config_entry(registry, entry.entry_id):
        zuordnung = untereintraege(geraet, entry.entry_id)
        if None not in zuordnung:
            continue
        if zuordnung & kennungen:
            registry.async_update_device(
                geraet.id,
                remove_config_entry_id=entry.entry_id,
                remove_config_subentry_id=None,
            )
            geloest += 1
        elif _ist_quellengeraet(geraet):
            # Eine entfernte Quelle lässt ihr Gerät zurück, solange es am
            # Haupteintrag hängt. Ohne Entitäten stünde es leer da.
            registry.async_remove_device(geraet.id)
            geloest += 1
    return geloest


def _ist_quellengeraet(geraet: Any) -> bool:
    """Ob das Gerät zu einer Wärmequelle gehört – seine Kennung sagt es."""
    return any(
        bereich == DOMAIN and f"-{TYP}-" in str(wert) for bereich, wert in geraet.identifiers
    )


def kennung(coordinator: Any, quelle: dict[str, Any]) -> str:
    """Entitätskennung einer Quelle.

    Sie hängt an der Steuerung, nicht an der Adresse, und übersteht damit
    einen Wechsel der IP-Adresse.
    """
    return f"{steuerung_kennung(coordinator)}-{TYP}-{quelle['id']}"


def geraet_info(coordinator: Any, beschreibung: dict[str, Any]) -> DeviceInfo:
    """Gerätezuordnung: die Quelle als Teil unter ihrer Steuerung."""
    steuerung = (getattr(coordinator, "label", "") or "").strip()
    art = beschreibung.get("art")
    uebersetzt = texte.woerterbuch_des_koordinators(coordinator)
    name = beschreibung.get("name") or uebersetzt(QUELLEN_ARTEN.get(art, TYP))
    return DeviceInfo(
        identifiers={(DOMAIN, beschreibung["id"])},
        name=f"{steuerung} · {name}" if steuerung else name,
        model=uebersetzt(QUELLEN_ARTEN.get(art, art)),
        **steuerung_verweis(coordinator),
    )


def beschreibungen(entry: ConfigEntry, coordinator: Any) -> list[dict[str, Any]]:
    """Was aus den Quellen einer Anlage an Entitäten entsteht."""
    return [
        {
            "id": kennung(coordinator, q),
            "type": TYP,
            "name": q.get("name"),
            "art": q["art"],
            "pumpe": bool(q.get("pumpe")),
            **{feld: q.get(feld) for feld in QUELLEN_TEMPERATUREN},
            **{feld: q.get(feld) for feld in BUCH_FELDER},
            "bedingung": dict(q.get("bedingung") or {}),
            "subentry_id": q.get("subentry_id"),
        }
        for q in der_anlage(entry, getattr(coordinator, "host", "") or "")
    ]


def kennungen(entry: ConfigEntry, coordinators: dict) -> set[str]:
    """Alle Entitätskennungen, die aus Quellen entstehen."""
    return {
        b["id"] for coordinator in coordinators.values() for b in beschreibungen(entry, coordinator)
    }


def abgewaehlte_entfernen(hass: Any, entry: ConfigEntry, subentry_id: str, daten: dict) -> int:
    """Entitäten einer Quelle löschen, deren Feld der Nutzer geleert hat; ohne Reparaturhinweis.

    Er hat sie selbst abgewählt; der Hinweis auf verwaiste Entitäten fragte nur nach.
    """
    from .befund.quellenziele import kennungen as buchkennungen

    registry = er.async_get(hass)
    eigene = [
        e
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.config_subentry_id == subentry_id
    ]
    lieferung = next((e.unique_id for e in eigene if re.search(r"-q\d+$", e.unique_id)), None)
    if lieferung is None:
        return 0
    saecke = tuple(daten.get("saecke") or ())
    bleiben = {lieferung} | buchkennungen(lieferung, saecke, daten.get("reinigung_h"))
    weg = [e for e in eigene if e.unique_id not in bleiben]
    for e in weg:
        registry.async_remove(e.entity_id)
    return len(weg)


def kessel_am_bus(
    hass: Any, entry: ConfigEntry, host: str, feld: str = "kesseltemperatur"
) -> str | None:
    """Ein Wert, den ein Modul dieser Anlage vom gebundenen Kessel empfängt; ab Werk die Temperatur."""
    from .erkennungsstand import laufzeitdaten

    coordinator = ((laufzeitdaten(entry) or {}).get("coordinators") or {}).get(host)
    beschreibungen = (getattr(coordinator, "data", None) or {}).get("devices") or []
    registry = er.async_get(hass)
    for beschreibung in beschreibungen:
        if beschreibung.get("type") != "kessel_am_bus" or beschreibung.get("feld") != feld:
            continue
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, beschreibung["id"])
        if entity_id and not registry.async_get(entity_id).disabled:
            return entity_id
    return None
