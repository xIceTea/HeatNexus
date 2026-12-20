"""Brennstoffbuch und Reinigung an Wärmequellen ohne Werte der Steuerung: Kessel und Ofen."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .. import waermequelle
from ..const import QUELLE_KESSEL, QUELLE_OFEN
from .pflege import LAUFZEIT, Pflege
from .pflegeziele import Ziel

# Brennstoffbuch und Reinigung gibt es nur an Quellen, die Brennstoff verfeuern.
MIT_BUCH = frozenset({QUELLE_KESSEL, QUELLE_OFEN})
# Archivschlüssel je Subeintrag: Eine neue Quelle erbt keine Daten einer gelöschten mit gleicher Nummer.
PRAEFIX = "quelle:"
REINIGUNG = Pflege("reinigung", LAUFZEIT)
# Säcke zählt der Nutzer selbst; eine gelernte Korrektur machte aus einem Sack mehr oder weniger.
VORGABE: dict[str, Any] = {"art": "pellets", "weise": "zaehler", "von_hand": True}


@dataclass(frozen=True)
class QuellenZiel:
    """Eine Quelle mit Brennstoffbuch; `saecke` sind die Sackgrößen in kg."""

    prefix: str
    device_id: str
    name: str
    subentry_id: str
    saecke: tuple[float, ...] = ()
    reinigung_h: float | None = None
    ohne_leistung: bool = False


def quellen(coordinator: Any) -> list[QuellenZiel]:
    """Die Quellen Kessel und Ofen einer Anlage, aus ihren Subeinträgen."""
    entry, host = getattr(coordinator, "config_entry", None), getattr(coordinator, "host", None)
    if entry is None or not isinstance(host, str):
        return []
    return [
        QuellenZiel(
            prefix=f"{PRAEFIX}{q['subentry_id']}",
            device_id=waermequelle.kennung(coordinator, q),
            name=str(q.get("name") or ""),
            subentry_id=q["subentry_id"],
            saecke=tuple(q.get("saecke") or ()),
            reinigung_h=q.get("reinigung_h"),
        )
        for q in waermequelle.der_anlage(entry, host)
        if q["art"] in MIT_BUCH and q.get("subentry_id")
    ]


def brennstoff(coordinator: Any) -> list[QuellenZiel]:
    """Quellen, an denen der Nutzer Säcke zählt."""
    return [z for z in quellen(coordinator) if z.saecke]


def pflege(coordinator: Any) -> list[Ziel]:
    """Je Quelle mit Intervall ein Reinigungsziel; `max_feld` ist das Intervall in Stunden."""
    return [
        Ziel(z.prefix, z.device_id, REINIGUNG, z.reinigung_h, z.subentry_id)
        for z in quellen(coordinator)
        if z.reinigung_h
    ]


def name_von(coordinator: Any, device_id: str) -> str | None:
    """Der Name einer Quelle zu ihrer Kennung."""
    return next((z.name for z in quellen(coordinator) if z.device_id == device_id), None)


def sack_kennung(device_id: str, kg: float) -> str:
    """Kennung der Taste je Sackgröße; in Gramm, damit kein Dezimalzeichen darin steht."""
    return f"{device_id}-brennstoff-sack-{round(kg * 1000)}"


def kennungen(device_id: str, saecke: tuple[float, ...], reinigung_h: float | None) -> set[str]:
    """Die Kennungen, die eine Quelle mit diesen Feldern trägt; ohne ihre Wärmelieferung."""
    gefunden = set()
    if saecke:
        gefunden |= {sack_kennung(device_id, kg) for kg in saecke}
        gefunden |= {f"{device_id}-brennstoffvorrat", f"{device_id}-befund-brennstoff"}
    if reinigung_h:
        basis = f"{device_id}-pflege-reinigung"
        gefunden |= {f"{device_id}-befund-pflege-reinigung", f"{basis}-zuletzt"}
        gefunden |= {f"{basis}-erledigt", f"{basis}-rest"}
    return gefunden
