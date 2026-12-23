"""Wärmequellen auf der Seite „Einstellungen“: der Stand je Steuerung und die Texte ihres Ablaufs."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations

from . import waermequelle
from .const import DOMAIN, QUELLEN_ARTEN, QUELLEN_MAX


def quellen_angaben(hass: HomeAssistant, entry: ConfigEntry, host: str) -> dict[str, Any]:
    """Name, Bauart und Entität der Wärmelieferung je Quelle; ändern darf sie nur ihr Ablauf."""
    lieferungen = {
        e.config_subentry_id: e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.domain == "binary_sensor" and e.config_subentry_id and not e.disabled
    }
    quellen = [
        {
            "id": q["subentry_id"],
            "name": q["name"],
            "art": QUELLEN_ARTEN[q["art"]],
            "lieferung": lieferungen.get(q["subentry_id"]),
            "buch": any(q[feld] for feld in waermequelle.BUCH_FELDER),
        }
        for q in waermequelle.der_anlage(entry, host)
    ]
    return {"quellen": quellen, "quellen_voll": len(quellen) >= QUELLEN_MAX}


async def quellentexte_laden(hass: HomeAssistant, sprache: str) -> dict[str, str]:
    """Schritte, Meldungen und Auswahltexte des Ablaufs, etwa `step.quelle.data.name`."""
    ergebnis: dict[str, str] = {}
    for bereich, anfang in (("config_subentries", f"{waermequelle.TYP}."), ("selector", "")):
        stelle = f"component.{DOMAIN}.{bereich}.{anfang}"
        texte = await async_get_translations(hass, sprache, bereich, [DOMAIN])
        ergebnis |= {
            schluessel.removeprefix(stelle): text
            for schluessel, text in texte.items()
            if schluessel.startswith(stelle)
        }
    return ergebnis
