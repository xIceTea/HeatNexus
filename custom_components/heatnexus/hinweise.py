"""Kennungen der Reparaturhinweise, ohne Adresse und Seriennummer.

Home Assistant hängt die Hinweise ungefiltert an jeden Diagnose-Download an.
"""

from __future__ import annotations

import hmac
import inspect
import re
import secrets
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .speicher import ablegen, laden_oder_leer

# Geheim, denn private Adressen ließen sich sonst durchprobieren; ein Prozess führt genau eine Instanz.
_schluessel = b""
# Ab Home Assistant 2026.11 gehört ein Hinweis zu einem Eintrag.
_MIT_EINTRAGSBEZUG = "config_entry_id" in inspect.signature(ir.async_create_issue).parameters
# IPv4-Adresse irgendwo im Text.
ADRESSE_IM_TEXT = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


async def schluessel_laden(hass: HomeAssistant) -> None:
    """Den Schlüssel laden oder einmalig erzeugen; vor dem ersten Hinweis nötig."""
    global _schluessel
    if _schluessel:
        return
    ablage: Store[dict[str, str]] = Store(hass, 1, f"{DOMAIN}_hinweise", private=True)
    if not (daten := await laden_oder_leer(hass, ablage)):
        daten = {"schluessel": secrets.token_hex(16)}
        await ablegen(ablage, daten)
    _schluessel = daten["schluessel"].encode()


def hinweis_kennung(art: str, merkmal: str, entry_id: str = "") -> str:
    """`<art>[_<entry_id>]_<kurz>`; `kurz` steht für Adresse oder Seriennummer."""
    kurz = hmac.new(_schluessel, merkmal.encode(), "sha256").hexdigest()[:10]
    return "_".join(teil for teil in (art, entry_id, kurz) if teil)


def eintragsbezug(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Die Angabe, mit der Home Assistant den Hinweis eines deaktivierten Eintrags ausblendet.

    Hinweise auf einen Eingriff, der noch an der Steuerung steht, bekommen sie nicht:
    Er gilt auch ohne den Eintrag weiter.
    """
    if not _MIT_EINTRAGSBEZUG or hass.config_entries.async_get_entry(entry_id) is None:
        return {}
    return {"config_entry_id": entry_id}
