"""Brennt der Kessel ohne Puffer? Dann wartet, was den Heizkreis abschaltet, das Ende des Brands ab.

Zugeordnet wird je Steuerung: Ihr Puffer gilt für alle ihre Heizkreise, ein Kessel oder Puffer an
einer anderen Steuerung zählt nicht.
"""

from __future__ import annotations

from collections.abc import Iterator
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


def _beschreibungen(coordinator: Any) -> list[dict[str, Any]]:
    return (coordinator.data or {}).get("devices") or []


def hat_puffer(coordinator: Any) -> bool:
    """Ob die Steuerung einen Puffer führt; im Zweifel ja, dann gilt keine Wartezeit."""
    return any(str(b.get("oid") or "").endswith(PUFFER) for b in _beschreibungen(coordinator))


def _frisch(coordinator: Any, prefix: str, adresse: str, jetzt: datetime) -> bool:
    """Ob die Adresse abgerufen wird und ihr Wert nicht aus der Zeit vor einem Ausfall stammt."""
    if not im_abruf(coordinator, prefix, adresse):
        return False
    client, oid = coordinator.client, f"{prefix}{adresse}"
    zeit = client.gelesen.get(oid)
    return zeit is not None and jetzt - zeit <= lauf_luecke(client.leseabstand(oid))


def _flammen(coordinator: Any, jetzt: datetime) -> Iterator[bool | None]:
    """Je Kessel, was „Brenner in Betrieb“ zeigt; ohne frischen Wert `None`."""
    for b in _beschreibungen(coordinator):
        oid = str(b.get("oid") or "")
        if b.get("zusatz") != brenner.KENNUNG or not oid.endswith(brenner.PHASE):
            continue
        prefix, zustand = oid[: -len(brenner.PHASE)], f"/{b['phase']['adresse']}/0"
        phase = wert = None
        if _frisch(coordinator, prefix, zustand, jetzt):
            phase = brennerphase(get_oid_raw(coordinator, zustand, prefix))
        if _frisch(coordinator, prefix, brenner.PHASE, jetzt):
            wert = get_oid_value(coordinator, brenner.PHASE, prefix)
        yield brenner.brennt(b, phase, wert)


def brennt(coordinator: Any, jetzt: datetime) -> bool | None:
    """Ob ein Kessel der Steuerung brennt; ohne Kessel oder ohne frischen Wert `None`."""
    flammen = [f for f in _flammen(coordinator, jetzt) if f is not None]
    return any(flammen) if flammen else None


def seit(coordinator: Any, bisher: datetime | None, jetzt: datetime) -> datetime | None:
    """Seit wann der Kessel ohne Puffer brennt; mit Puffer, ohne Brand oder ungelesen `None`."""
    if hat_puffer(coordinator) or not brennt(coordinator, jetzt):
        return None
    return bisher or jetzt


class BrandMixin:
    """Verfolgt den Brand für die Lage; erwartet Laufzeit mit `coordinator`, `prefix` und `_wert`."""

    coordinator: Any
    prefix: str
    _brand_seit: datetime | None = None
    _brand_kompensation: bool = False

    def _brand_lage(self, jetzt: datetime) -> dict[str, Any]:
        """Die Felder der Lage; `3/7` Kompensation wird erst mit einem Brand ohne Puffer mitgelesen."""
        self._brand_seit = seit(self.coordinator, self._brand_seit, jetzt)
        if self._brand_seit is None:
            return {}
        raumfuehler = self._wert(RAUMFUEHLER) is not None
        if raumfuehler and not self._brand_kompensation:
            self.coordinator.client.register_poll_oid(f"{self.prefix}{KOMPENSATION}")
            self._brand_kompensation = True
        return {
            "brand_seit": self._brand_seit,
            "raumeinfluss": raumfuehler and (self._wert(KOMPENSATION) or 0) > 0,
        }

    def _brand_abmelden(self) -> None:
        if self._brand_kompensation:
            self.coordinator.client.unregister_poll_oid(f"{self.prefix}{KOMPENSATION}")
            self._brand_kompensation = False
