"""Lagerraum der BioWIN mit Saugzuführung: nach einer Lieferung das Warnlevel an die Steuerung geben.

Nach dem Befüllen erwartet die Steuerung die Pelletsmenge im Lagerraum (`43/77` Warnlevel Lagerraum).
Sie setzt dann `43/78` Befüllgrad Lagerraum auf 100 % und startet die Laufzeit bis Info 446 neu.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.exceptions import HomeAssistantError

from ..exceptions import mit_text
from .pflegelauf import beschreibungen

_LOGGER = logging.getLogger(__name__)

WARNLEVEL = "/43/77/0"
BEFUELLGRAD = "/43/78/0"
# Grenzen des Eingabefelds an der Steuerung: 0,0 bis 30,0 t in Schritten von 0,1 t.
HOECHST_T = 30.0
NACHLESEVERSUCHE = 3
NACHLESE_PAUSE_S = 1.0


def angaben(coordinator: Any, prefix: str) -> dict[str, Any] | None:
    """Was Auswertung und Dialog vom Lagerraum wissen; ohne schreibbares Warnlevel nichts."""
    oid = f"{prefix}{WARNLEVEL}"
    if not any(
        b.get("oid") == oid and b.get("type") == "number" for b in beschreibungen(coordinator)
    ):
        return None
    return {"hoechst": HOECHST_T}


def zielwert(bestand: float) -> float:
    """Der Vorrat als Warnlevel: auf 0,1 t gerundet, mehr als 30 t gilt als 30 t."""
    return min(HOECHST_T, max(0.0, round(bestand, 1)))


def _gleich(gelesen: str | None, wert: float) -> bool:
    try:
        return gelesen is not None and abs(float(gelesen) - wert) < 0.05
    except ValueError:
        return False


async def warnlevel_setzen(coordinator: Any, prefix: str, bestand: float) -> None:
    """Das Warnlevel schreiben und nachlesen; bleibt die Anlage beim alten Wert, ist das ein Fehler."""
    oid, wert = f"{prefix}{WARNLEVEL}", zielwert(bestand)
    text = f"{wert:.1f}"
    fehler = mit_text(HomeAssistantError, "warnlevel_nicht_geschrieben", wert=text)
    try:
        await coordinator.client.update(oid, text)
        for versuch in range(NACHLESEVERSUCHE):
            if versuch:
                await asyncio.sleep(NACHLESE_PAUSE_S)
            if _gleich(gelesen := await coordinator.client.nachlesen(oid), wert):
                break
        else:
            raise fehler
    except HomeAssistantError as ursache:
        if ursache is fehler:
            raise
        raise fehler from ursache
    coordinator.data.setdefault("oids", {})[oid] = gelesen
    try:
        coordinator.async_update_listeners()
    except Exception:
        # Das Warnlevel steht schon an der Steuerung; ein Fehler der Anzeige ist kein Schreibfehler.
        _LOGGER.exception("Anzeige nach dem Warnlevel Lagerraum nicht aktualisiert")
    # Den Befüllgrad setzt die Steuerung selbst auf 100 %; die Karte soll das gleich zeigen.
    coordinator.nachfassen([f"{prefix}{BEFUELLGRAD}"])
