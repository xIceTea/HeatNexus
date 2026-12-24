"""Kennungen der Reparaturhinweise, ohne Adresse und Seriennummer.

Home Assistant hängt die Hinweise ungefiltert an jeden Diagnose-Download an.
"""

from __future__ import annotations

import hmac
import re

from homeassistant.core import HomeAssistant

# Geheim, denn private Adressen ließen sich sonst durchprobieren; ein Prozess führt genau eine Instanz.
_schluessel = b""
KURZ = re.compile(r"[0-9a-f]{10}")
# IPv4-Adresse irgendwo im Text.
ADRESSE_IM_TEXT = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


async def schluessel_laden(hass: HomeAssistant) -> None:
    """Die Kennung der Instanz als Schlüssel nehmen; vor dem ersten Hinweis nötig."""
    from homeassistant.helpers import instance_id

    global _schluessel
    _schluessel = (await instance_id.async_get(hass)).encode()


def hinweis_kennung(art: str, merkmal: str, entry_id: str = "") -> str:
    """`<art>[_<entry_id>]_<kurz>`; `kurz` steht für Adresse oder Seriennummer."""
    kurz = hmac.new(_schluessel, merkmal.encode(), "sha256").hexdigest()[:10]
    return "_".join(teil for teil in (art, entry_id, kurz) if teil)
