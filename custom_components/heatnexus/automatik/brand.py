"""Brennt der Kessel ohne Puffer? Dann wartet, was den Heizkreis abschaltet, das Ende des Brands ab.

Zugeordnet wird je Steuerung: Ihr Puffer gilt für alle ihre Heizkreise, ein Kessel oder Puffer an
einer anderen Steuerung zählt nicht.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..befund.kessellauf import lauf_luecke
from ..befund.messgrundlage import im_abruf
from ..geraete import brenner
from ..helpers import brennerphase, get_oid_raw, get_oid_value
from .kurvenlauf import KOMPENSATION, RAUMFUEHLER

# Puffertemperatur oben und unten: `0/15`, `0/16` am Kessel oder Umschaltmodul, `21/65` (TPE), `21/66` (TPA)
# am Pufferlademodul.
PUFFER = ("/0/15/0", "/0/16/0", "/21/65/0", "/21/66/0")


@dataclass(frozen=True)
class Brand:
    """Ein laufender Brand ohne Puffer; ungelesene Werte beenden ihn erst nach `frist`."""

    seit: datetime
    frist: datetime


def _beschreibungen(coordinator: Any) -> list[dict[str, Any]]:
    return (coordinator.data or {}).get("devices") or []


def hat_puffer(coordinator: Any) -> bool:
    """Ob die Steuerung einen Puffer führt; im Zweifel ja, dann gilt keine Wartezeit."""
    return any(str(b.get("oid") or "").endswith(PUFFER) for b in _beschreibungen(coordinator))


def _frist(coordinator: Any, prefix: str, adresse: str, jetzt: datetime) -> datetime | None:
    """Bis wann der gelesene Wert gilt; ohne Abruf oder nach einem Ausfall `None`."""
    if not im_abruf(coordinator, prefix, adresse):
        return None
    client, oid = coordinator.client, f"{prefix}{adresse}"
    if (zeit := client.gelesen.get(oid)) is None:
        return None
    frist = zeit + lauf_luecke(client.leseabstand(oid))
    return frist if jetzt <= frist else None


def _flammen(
    coordinator: Any, jetzt: datetime
) -> Iterator[tuple[bool, datetime] | tuple[None, None]]:
    """Je Kessel, was „Brenner in Betrieb“ zeigt und bis wann es gilt; ohne frischen Wert `None`."""
    for b in _beschreibungen(coordinator):
        oid = str(b.get("oid") or "")
        if b.get("zusatz") != brenner.KENNUNG or not oid.endswith(brenner.PHASE):
            continue
        prefix, zustand = oid[: -len(brenner.PHASE)], f"/{b['phase']['adresse']}/0"
        phase = wert = None
        if frist := _frist(coordinator, prefix, zustand, jetzt):
            phase = brennerphase(get_oid_raw(coordinator, zustand, prefix))
        if phase is None and (frist := _frist(coordinator, prefix, brenner.PHASE, jetzt)):
            wert = get_oid_value(coordinator, brenner.PHASE, prefix)
        flamme = brenner.brennt(b, phase, wert)
        yield (None, None) if flamme is None or frist is None else (flamme, frist)


def verfolgen(coordinator: Any, bisher: Brand | None, jetzt: datetime) -> Brand | None:
    """Der Brand ohne Puffer nach diesem Lauf; ein ungelesener Wert ist noch kein Ende."""
    if hat_puffer(coordinator):
        return None
    flammen = list(_flammen(coordinator, jetzt))
    if fristen := [frist for flamme, frist in flammen if flamme and frist]:
        return Brand(bisher.seit if bisher else jetzt, max(fristen))
    ungelesen = any(flamme is None for flamme, _ in flammen)
    return bisher if bisher and ungelesen and jetzt <= bisher.frist else None


class BrandMixin:
    """Verfolgt den Brand für die Lage; erwartet Laufzeit mit `_wert` und `_raumeinfluss`."""

    coordinator: Any
    prefix: str
    _brand: Brand | None = None
    _brand_kompensation: bool = False

    def _brand_lage(self, jetzt: datetime) -> dict[str, Any]:
        """Die Felder der Lage; `3/7` Kompensation wird erst mit einem Brand ohne Puffer mitgelesen."""
        self._brand = verfolgen(self.coordinator, self._brand, jetzt)
        if self._brand is None:
            return {}
        if self._wert(RAUMFUEHLER) is not None and not self._brand_kompensation:
            self.coordinator.client.register_poll_oid(f"{self.prefix}{KOMPENSATION}")
            self._brand_kompensation = True
        return {"brand_seit": self._brand.seit, "raumeinfluss": self._raumeinfluss()}

    def _brand_abmelden(self) -> None:
        if self._brand_kompensation:
            self.coordinator.client.unregister_poll_oid(f"{self.prefix}{KOMPENSATION}")
            self._brand_kompensation = False
