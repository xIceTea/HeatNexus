"""Lage des Abrufs einer Steuerung: Profil, Alter der Werte, Abfragen je Gerät, Zugriffsprotokoll.

Eine Stelle für Optionen, Panel (Reiter „Wartung“), Diagnose und den Sensor des Neustart-Hinweises.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .client.abrufumfang import (
    ANFRAGEN_BIS_HINWEIS,
    ZEILE_BYTE,
    rechnung,
)
from .const import (
    CONF_UPDATE_INTERVAL,
    POLL_FAST,
    POLL_NORMAL,
    POLL_SLOW,
    PROFIL_INDIVIDUELL,
    UPDATE_INTERVAL,
)
from .protokoll import DRINGEND_BYTE


def hinweis_am(anfragen_bisher: int, anfragen: float, abstand_s: float) -> date | None:
    """Tag, an dem das Zugriffsprotokoll die Schwelle des Hinweises erreicht; schon erreicht: heute."""
    if anfragen <= 0 or abstand_s <= 0:
        return None
    rest = max(0, ANFRAGEN_BIS_HINWEIS - anfragen_bisher)
    return (dt_util.now() + timedelta(seconds=rest / anfragen * abstand_s)).date()


def standardtakt(entry, coordinator) -> int:
    """Das eingestellte Abfrageintervall; im Profil „Individuell“ hat der Koordinator einen eigenen Takt."""
    if coordinator.client.profil != PROFIL_INDIVIDUELL:
        return int(coordinator.takt)
    return int((entry.options or {}).get(CONF_UPDATE_INTERVAL, UPDATE_INTERVAL))


def _laufzeit(budget) -> int | None:
    """Die Laufzeit, solange das Budget den Abstand bestimmt (Schongang am Touch)."""
    return budget.laufzeit_tage if budget is not None and budget.unter_budget else None


def rechnung_der_anlage(coordinator, umfang: dict[str, Any]) -> dict[str, Any]:
    """Alter der Werte und Tage bis zum Hinweis zum Umfang; im Schongang am Touch mit Laufzeit."""
    laufzeit = _laufzeit(coordinator.protokoll)
    return rechnung(umfang["anfragen_je_durchlauf"], coordinator.takt, umfang["takte"], laufzeit)


def _protokoll(budget, anfragen: float, gerechnet: dict[str, Any]) -> dict[str, Any]:
    am = hinweis_am(budget.anfragen, anfragen, gerechnet["abstand_s"])
    return {
        "anfragen": budget.anfragen,
        "seit": budget.seit,
        "hinweis_am": am.isoformat() if am else None,
        "hinweis_erreicht": budget.hinweis_erreicht,
        "dringend": budget.dringend,
        "hinweis_ab": ANFRAGEN_BIS_HINWEIS,
        "dringend_ab": DRINGEND_BYTE // ZEILE_BYTE,
        "laufzeit_gehalten": gerechnet["laufzeit_gehalten"],
    }


def _modbus(client, umfang: dict[str, Any]) -> dict[str, Any] | None:
    """Wie viele Werte über Modbus TCP kommen, ob der Weg ausfällt und was am Touch zu tun ist.

    Ohne Modbus an dieser Anlage oder mit „Aus“ in den Optionen None.
    """
    zustand = client.modbus_zustand()
    if not zustand["an"] or not (zustand["liest"] or zustand["ausfall"] or zustand["hinweis"]):
        return None
    return {
        "werte": umfang["adressen_ueber_modbus"],
        **{feld: zustand[feld] for feld in ("ausfall", "hinweis", "port")},
    }


def protokoll_stand(coordinator) -> dict[str, Any] | None:
    """Nur der Teil zum Zugriffsprotokoll; ohne Budget None."""
    if (budget := coordinator.protokoll) is None:
        return None
    umfang = coordinator.client.abrufumfang()
    gerechnet = rechnung_der_anlage(coordinator, umfang)
    return _protokoll(budget, umfang["anfragen_je_durchlauf"], gerechnet)


def lage(coordinator) -> dict[str, Any]:
    """Alles zum Abruf einer Steuerung, ohne Text; am InfoWIN Touch mit dem Zugriffsprotokoll."""
    client = coordinator.client
    umfang = client.abrufumfang()
    budget = coordinator.protokoll
    anfragen = umfang["anfragen_je_durchlauf"]
    gerechnet = rechnung_der_anlage(coordinator, umfang)
    alter = gerechnet["alter_s"]
    return {
        "profil": client.profil,
        "touch": client.ist_touch,
        "laufzeit_tage": _laufzeit(budget),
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
        "modbus": _modbus(client, umfang),
        "protokoll": None if budget is None else _protokoll(budget, anfragen, gerechnet),
    }
