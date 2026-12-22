"""Freigabezeit der Saugzuführung gegen die Zeit, die eine Vollbefüllung bei Nennleistung reicht."""

from __future__ import annotations

from datetime import time
from typing import Any

from ..helpers import get_oid_raw, get_oid_value
from ..time import parse_time
from .abgaslauf import ziele_von
from .laufliste import der_baureihe
from .pflegelauf import beschrieben

BETRIEBSART = "/14/19/0"
BEGINN = "/14/11/0"
ENDE = "/14/10/0"
NENNLEISTUNG = "/39/61/0"
MIT_FREIGABEZEIT = 2
TAG_MIN = 24 * 60


def gesperrt_h(beginn: time, ende: time) -> float | None:
    """Stunden am Tag ohne Zuführung; bei gleichen Zeiten ist offen, ob ganz oder gar nicht gesperrt ist."""
    if beginn == ende:
        return None
    return ((beginn.hour - ende.hour) * 60 + beginn.minute - ende.minute) % TAG_MIN / 60


def hinweis(
    art: float | None,
    beginn: time | None,
    ende: time | None,
    nennleistung: float | None,
    brenndauer: dict[int, int],
) -> dict[str, Any] | None:
    """Sperrzeit und Reichweite, wenn der Kessel in der Sperrzeit leer brennen kann."""
    reicht = brenndauer.get(nennleistung) if nennleistung is not None else None
    if art != MIT_FREIGABEZEIT or beginn is None or ende is None or reicht is None:
        return None
    gesperrt = gesperrt_h(beginn, ende)
    if gesperrt is None or gesperrt <= reicht:
        return None
    return {"von": ende.strftime("%H:%M"), "bis": beginn.strftime("%H:%M"), "reicht_h": reicht}


def _kessel(coordinator: Any) -> list[tuple[Any, dict[int, int]]]:
    """Die Kessel, für die der Hersteller eine Brenndauer je Größe nennt."""
    return [
        (z, regel["brenndauer_h"])
        for z in ziele_von(coordinator)
        if (regel := der_baureihe(coordinator, z.prefix, "zufuehrung"))
    ]


def abruf(coordinator: Any) -> set[str]:
    """Was der Hinweis liest; Zeiten und Nennleistung nur, solange die Freigabezeit gilt.

    `39/61` Nennleistung führt die Erkennung an der BioWIN 2 nicht; die Steuerung liefert sie trotzdem.
    """
    adressen: set[str] = set()
    for z, _ in _kessel(coordinator):
        if not beschrieben(coordinator, f"{z.prefix}{BETRIEBSART}"):
            continue
        adressen.add(f"{z.prefix}{BETRIEBSART}")
        if get_oid_value(coordinator, BETRIEBSART, z.prefix) == MIT_FREIGABEZEIT:
            adressen |= {f"{z.prefix}{a}" for a in (BEGINN, ENDE, NENNLEISTUNG)}
    return adressen


def hinweise(coordinator: Any) -> list[dict[str, Any]]:
    """Je Kessel mit zu langer Sperrzeit ein Hinweis mit seiner Gerätekennung."""
    gefunden = []
    for z, brenndauer in _kessel(coordinator):
        beginn, ende = (parse_time(get_oid_raw(coordinator, a, z.prefix)) for a in (BEGINN, ENDE))
        nenn = get_oid_value(coordinator, NENNLEISTUNG, z.prefix)
        art = get_oid_value(coordinator, BETRIEBSART, z.prefix)
        if treffer := hinweis(art, beginn, ende, nenn, brenndauer):
            gefunden.append(treffer | {"geraet": z.device_id})
    return gefunden
