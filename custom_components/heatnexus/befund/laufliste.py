"""Laufliste im Takt des Befunds: liest nur, was HeatNexus ohnehin abruft, und führt je Kessel die Läufe."""

from __future__ import annotations

from datetime import datetime
import time
from typing import Any

from .. import geraete
from ..client.gemeinsam import alarmcode_stoerung
from ..helpers import brennerphase, geraeteklassen, get_oid_raw, get_oid_value
from .archiv import Archiv
from .kessellauf import Takt, Verfolger
from .messgrundlage import abgerufen, im_abruf, zuletzt_gestellt

PHASE = "/2/1/0"
TEMPERATUR = "/0/7/0"
LEISTUNG = "/0/9/0"
ALARMCODE = "/2/0/0"
BETRIEBSZUSTAND = "/20/108/0"


def der_baureihe(coordinator: Any, prefix: str, teil: str) -> dict[str, Any]:
    """Ein Teil von `BEFUND` der Baureihe des Kessels; leer ohne Beleg für seine Geräteklasse."""
    for d in (coordinator.data or {}).get("devices") or []:
        if str(d.get("oid") or "").startswith(f"{prefix}/") and d.get("fct_type") is not None:
            regel = geraete.BEFUND.get(d["fct_type"], {}).get(teil) or {}
            klassen = regel.get("klassen")
            if klassen and geraeteklassen(coordinator).get(prefix.split("/")[2]) not in klassen:
                return {}
            return regel
    return {}


def _hoechstlaufzeit(coordinator: Any, prefix: str) -> float | None:
    """Die gelesene Höchstlaufzeit in Modulation; an der BioWIN 2 wählt `14/76` Profil Entaschung sie."""
    regel = der_baureihe(coordinator, prefix, "lauf").get("hoechstlaufzeit")
    if not regel:
        return None
    grenzen = regel["grenzen"]
    stufe = abgerufen(coordinator, prefix, regel["stufe"]) if "stufe" in regel else 0
    if stufe is None or not 0 <= int(stufe) < len(grenzen):
        return None
    return abgerufen(coordinator, prefix, grenzen[int(stufe)])


def _takt(
    coordinator: Any, prefix: str, phase: float, zeit: datetime, frisch: bool, mindest: float | None
) -> Takt:
    # Den Alarmcode meldet der Befund selbst an; im Schongang liefert ihn der Störspeicher.
    alarm = get_oid_value(coordinator, ALARMCODE, prefix)
    roh = get_oid_raw(coordinator, BETRIEBSZUSTAND, prefix)
    return Takt(
        zeit=zeit,
        phase=int(phase),
        frisch=frisch,
        temperatur=abgerufen(coordinator, prefix, TEMPERATUR),
        alarm=int(alarm) if alarm is not None and alarmcode_stoerung(alarm) else None,
        brennerphase=brennerphase(roh) if im_abruf(coordinator, prefix, BETRIEBSZUSTAND) else None,
        grenze_min=_hoechstlaufzeit(coordinator, prefix),
        gestellt_vor=zuletzt_gestellt(getattr(coordinator, "client", None), time.monotonic()),
        mindest=mindest,
        zuendet_selbst=bool(der_baureihe(coordinator, prefix, "lauf")),
    )


def zaehlernamen(coordinator: Any, prefix: str) -> tuple[tuple[str, str], ...]:
    """Die Blockade- und Abbruchzähler der Baureihe als `(Adresse, Name)`, soweit beschrieben."""
    namen = {d.get("oid"): d.get("name") for d in (coordinator.data or {}).get("devices") or []}
    adressen = der_baureihe(coordinator, prefix, "lauf").get("zaehler", ())
    return tuple((a, name) for a in adressen if (name := namen.get(f"{prefix}{a}")))


def zaehler_messen(coordinator: Any, archiv: Archiv, kessel: list[str], tag: str) -> None:
    """Je Tag den letzten Stand der Zähler festhalten, die ohnehin abgerufen werden."""
    for p in kessel:
        for adresse in der_baureihe(coordinator, p, "lauf").get("zaehler", ()):
            if (stand := abgerufen(coordinator, p, adresse)) is not None:
                archiv.kesselzaehler_setzen(p, tag, adresse, stand)


def messen(
    coordinator: Any,
    archiv: Archiv,
    verfolger: dict[str, Verfolger],
    kessel: list[str],
    zeit: datetime,
    frisch: bool,
    mindest: float | None,
) -> None:
    """Je Kessel einen Takt: aus `2/1` Betriebsphase, ohne sie wie bisher aus `0/9` Kesselleistung."""
    for p in kessel:
        if (phase := abgerufen(coordinator, p, PHASE)) is not None:
            takt = _takt(coordinator, p, phase, zeit, frisch, mindest)
            verfolger.setdefault(p, Verfolger()).takt(archiv, p, takt)
        elif not im_abruf(coordinator, p, PHASE):
            leistung = get_oid_value(coordinator, LEISTUNG, p)
            archiv.kessel_lauf(p, zeit, None if leistung is None else leistung > 0, mindest)
