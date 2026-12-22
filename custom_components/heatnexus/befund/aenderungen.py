"""Eine Änderung an der Anlage oder in der App als lesbarer Satz, auch fürs Logbuch."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .. import texte
from ..client.ebene_auf_zeit import anzeige
from ..const import DOMAIN
from ..helpers import enum_texte
from ..registrierung import geraet_suchen
from .pflegelauf import beschreibungen, geraetename


def beschreibung(coordinator: Any, adresse: str) -> dict[str, Any]:
    """Die Beschreibung einer Adresse; leer, wenn die Anlage sie nicht mehr meldet."""
    return next((b for b in beschreibungen(coordinator) if b.get("oid") == adresse), {})


def werttext(angabe: dict[str, Any], roh: Any, woerter: texte.Woerterbuch) -> str:
    """Ein Rohwert zum Lesen: Auswahl und Schalter als Text, Zahlen mit Einheit."""
    art = angabe.get("type")
    if art == "switch" and str(roh) in ("0", "1"):
        return woerter("Ein" if str(roh) == "1" else "Aus")
    if art in ("select", "switch"):
        auswahl = [{"wert": w, "text": woerter(t)} for w, t in enum_texte(angabe).items()]
        return anzeige({"art": "auswahl", "auswahl": auswahl}, str(roh), woerter.sprache)
    if art == "number":
        zahl = {"art": "zahl", "schritt": angabe.get("step"), "einheit": angabe.get("unit")}
        return anzeige(zahl, str(roh), woerter.sprache)
    return str(roh)


@callback
def ins_logbuch(
    hass: HomeAssistant, entry: Any, coordinator: Any, adresse: str, alt: Any, neu: Any
) -> None:
    """Ein Logbucheintrag am Gerät: „Betriebswahl von … auf … geändert“, mit der Herkunft."""
    angabe = beschreibung(coordinator, adresse)
    if "logbook" not in hass.config.components or not angabe:
        return
    from homeassistant.components.logbook import async_log_entry

    woerter = texte.woerterbuch_des_eintrags(hass, entry)
    kennung = angabe.get("device_id") or ""
    geraet = geraet_suchen(dr.async_get(hass), kennung, entry.entry_id)
    satz = texte.fuellen(
        woerter("{name} an der Anlage oder in der App von {alt} auf {neu} geändert"),
        name=woerter(str(angabe.get("name") or adresse)),
        alt=werttext(angabe, alt, woerter),
        neu=werttext(angabe, neu, woerter),
    )
    name = (geraet.name_by_user or geraet.name) if geraet else None
    async_log_entry(hass, name or geraetename(coordinator, kennung), satz, DOMAIN)
