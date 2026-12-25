"""Uhren der Module gegen Home Assistant: ein Reparaturhinweis, solange eine falsch geht.

Zeitprogramme, Freigabezeiten und Absenkung laufen nach der Uhr des Moduls, nicht nach der des Displays.
"""

from __future__ import annotations

from datetime import datetime
import logging
import time
from typing import Any

from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .diagnose_nachfrage import moduluhren
from .hinweise import eintragsbezug, hinweis_kennung
from .registrierung import kurzname

_LOGGER = logging.getLogger(__name__)

# Die Uhr kommt minutengenau; darüber ist sie falsch gestellt, nicht gerundet.
SCHWELLE_S = 5 * 60
# Am Touch kostet jede Anfrage eine Protokollzeile; eine falsche Uhr wirkt über Stunden.
TAKT_S = 6 * 3600
# Am Touch: alle so viele Minuten sendet er den Modulen seine Uhrzeit; 0 heißt nie.
SENDEINTERVALL = "/WsAdmin/api/1.0/settings/systemtime/interval"


def kennung(entry_id: str, host: str) -> str:
    """Kennung des Hinweises einer Anlage."""
    return hinweis_kennung("moduluhren", host, entry_id)


def abweichung_text(sekunden: int) -> str:
    """`+6 min`, `-12 h 04 min`, `-72 d 22 h`: die zwei größten Einheiten."""
    zeichen = "-" if sekunden < 0 else "+"
    minuten = round(abs(sekunden) / 60)
    tage, rest = divmod(minuten, 24 * 60)
    stunden, minuten = divmod(rest, 60)
    if tage:
        return f"{zeichen}{tage} d {stunden} h"
    if stunden:
        return f"{zeichen}{stunden} h {minuten:02d} min"
    return f"{zeichen}{minuten} min"


def _name(devices: list[dict], praefix: str) -> str:
    """Gerätename des Moduls ohne Anlagenkürzel; ohne Gerät der Funktion eins desselben Knotens."""
    knoten = praefix.rsplit("/", 1)[0] + "/"
    for anfang in (f"{praefix}/", knoten):
        for d in devices:
            if str(d.get("oid", "")).startswith(anfang) and d.get("device_name"):
                return kurzname(d["device_name"])
    return praefix


async def sendeintervall(client: Any) -> int | None:
    """Sendeintervall Uhrzeit/Datum des Touch in Minuten; `None`, wenn er es nicht nennt."""
    try:
        daten, status = await client._get(f"{client.basis}{SENDEINTERVALL}")
        return int(daten["value"]) if status == 200 else None
    except Exception as fehler:
        _LOGGER.debug("%s: Sendeintervall nicht lesbar: %s", client.host, fehler)
        return None


async def _schluessel(client: Any) -> str:
    """Am Touch der Rat zum Sendeintervall, solange er nicht nachweislich sendet."""
    if not getattr(client, "ist_touch", False):
        return "moduluhren"
    return "moduluhren" if (await sendeintervall(client) or 0) > 0 else "moduluhren_touch"


def abweichende(uhren: dict[str, dict], devices: list[dict]) -> list[str] | None:
    """Die Module über der Schwelle als `Name (Abweichung)`; `None`, wenn keine Uhr lesbar war."""
    lesbar = {p: u["abweichung_s"] for p, u in uhren.items() if u.get("abweichung_s") is not None}
    if not lesbar:
        return None
    return [
        f"{_name(devices, p)} ({abweichung_text(s)})"
        for p, s in sorted(
            lesbar.items(), key=lambda e: [int(t) for t in e[0].strip("/").split("/")]
        )
        if abs(s) > SCHWELLE_S
    ]


class Uhrenpruefung:
    """Liest die Moduluhren höchstens einmal je Takt und führt den Hinweis nach."""

    def __init__(self) -> None:
        self._naechste: float | None = None

    async def pruefen(
        self,
        hass: Any,
        entry_id: str,
        host: str,
        anlage: str,
        client: Any,
        daten: dict,
        *,
        jetzt: datetime | None = None,
        takt: float | None = None,
    ) -> None:
        """Hinweis anlegen, wenn ein Modul über der Schwelle liegt, sonst löschen."""
        if getattr(client, "einlesen_laeuft", False):
            return
        takt = time.monotonic() if takt is None else takt
        if self._naechste is not None and takt < self._naechste:
            return
        self._naechste = takt + TAKT_S
        uhren = await moduluhren(client, daten.get("oids") or {}, jetzt or dt_util.now())
        module = abweichende(uhren, daten.get("devices") or [])
        if module is None:
            return
        if not module:
            ir.async_delete_issue(hass, DOMAIN, kennung(entry_id, host))
            return
        ir.async_create_issue(
            hass,
            DOMAIN,
            kennung(entry_id, host),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=await _schluessel(client),
            translation_placeholders={"anlage": anlage, "module": ", ".join(module)},
            **eintragsbezug(hass, entry_id),
        )
