"""Lage des Abrufs einer Steuerung: Profil, Alter der Werte, Abfragen je Gerät, Zugriffsprotokoll.

Eine Stelle für Optionen, Panel (Reiter „Wartung“) und den Sensor des Neustart-Hinweises.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from .client.abrufumfang import ANFRAGEN_BIS_HINWEIS, rechnung
from .const import POLL_FAST, POLL_NORMAL, POLL_SLOW


def hinweis_am(anfragen_bisher: int, anfragen: float, abstand_s: float) -> datetime | None:
    """Wann das Zugriffsprotokoll die Schwelle des Hinweises erreicht; schon erreicht: jetzt."""
    if anfragen <= 0 or abstand_s <= 0:
        return None
    rest = max(0, ANFRAGEN_BIS_HINWEIS - anfragen_bisher)
    sekunden = rest / anfragen * abstand_s
    return datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=sekunden)


def lage(coordinator) -> dict[str, Any]:
    """Alles zum Abruf einer Steuerung, ohne Text; am InfoWIN Touch mit dem Zugriffsprotokoll."""
    client = coordinator.client
    umfang = client.abrufumfang()
    budget = coordinator.protokoll
    laufzeit = budget.laufzeit_tage if budget is not None and budget.unter_budget else None
    anfragen = umfang["anfragen_je_durchlauf"]
    gerechnet = rechnung(anfragen, int(coordinator._takt), umfang["takte"], laufzeit)
    alter = gerechnet["alter_s"]
    ergebnis: dict[str, Any] = {
        "profil": client.profil,
        "touch": budget is not None,
        "laufzeit_tage": laufzeit,
        "alter_s": {
            "messwerte": alter.get(POLL_FAST),
            "betriebswerte": alter.get(POLL_NORMAL),
            "einstellwerte": alter.get(POLL_SLOW),
        },
        "anfragen_je_durchlauf": anfragen,
        "nebenher_je_durchlauf": umfang["nebenher_je_durchlauf"],
        "je_geraet": [
            {"geraet": z["geraet"], "anfragen_je_durchlauf": z["anfragen_je_durchlauf"]}
            for z in umfang["je_geraet"]
        ],
        "protokoll": None,
    }
    if budget is not None:
        am = hinweis_am(budget.anfragen, anfragen, gerechnet["abstand_s"])
        ergebnis["protokoll"] = {
            "anfragen": budget.anfragen,
            "seit": budget.seit,
            "hinweis_am": am.isoformat() if am else None,
            "hinweis_erreicht": budget.anfragen >= ANFRAGEN_BIS_HINWEIS,
            "dringend": budget.dringend,
            "laufzeit_gehalten": gerechnet["laufzeit_gehalten"],
        }
    return ergebnis
