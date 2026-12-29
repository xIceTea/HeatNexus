"""Kennungen der Reparaturhinweise, ohne Adresse und Seriennummer.

Home Assistant hängt die Hinweise ungefiltert an jeden Diagnose-Download an.
"""

from __future__ import annotations

import hmac
import re
import secrets

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .speicher import ablegen, laden_oder_leer

# Geheim, denn private Adressen ließen sich sonst durchprobieren; ein Prozess führt genau eine Instanz.
_schluessel = b""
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
