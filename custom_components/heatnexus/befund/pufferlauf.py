"""Pufferlage im Takt des Befunds: Werte lesen, Verlauf fortschreiben, Geräte für die Auswertung."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..geraete import pufferspeicher, umschaltung
from ..helpers import get_oid_value
from . import pufferlage
from .auswertung import Puffergeraet
from .pflegelauf import beschreibungen, geraetename


def puffer(coordinator: Any) -> list[tuple[str, str]]:
    """Je Puffer `(Präfix, Gerät)`: ein Modul des Funktionstyps 16 mit `1/15` Puffertemperatur Sollwert."""
    gefunden: dict[str, str] = {}
    for b in beschreibungen(coordinator):
        oid = str(b.get("oid") or "")
        if b.get("fct_type") == pufferlage.FCT_PUFFER and oid.endswith(pufferlage.SOLL):
            gefunden.setdefault(oid[: -len(pufferlage.SOLL)], b.get("device_id") or "")
    return sorted(gefunden.items())


def ohne_ausgang(coordinator: Any) -> bool:
    """Ob ein Puffer ohne lesbaren Anforderungsausgang da ist: Typ 21, oder 15 ohne ein Modul des Typs 16."""
    module: dict[Any, set[str]] = {}
    for b in beschreibungen(coordinator):
        module.setdefault(b.get("fct_type"), set()).add("/".join(str(b.get("oid")).split("/")[:3]))
    mit_ausgang = module.get(pufferlage.FCT_PUFFER, set())
    return pufferspeicher.FCT_TYPE in module or bool(
        module.get(umschaltung.FCT_TYPE, set()) - mit_ausgang
    )


def abruf(coordinator: Any) -> set[str]:
    """Die Adressen der Lage, soweit die Anlage sie beschreibt; die Hysterese liegt auf der Serviceebene."""
    vorhanden = {str(b.get("oid") or "") for b in beschreibungen(coordinator)}
    return {
        f"{p}{a}"
        for p, _ in puffer(coordinator)
        for a in pufferlage.ADRESSEN
        if f"{p}{a}" in vorhanden
    }


def werte(coordinator: Any, prefix: str) -> pufferlage.Werte:
    """Die gelesenen Werte eines Puffers; `1/100` Brenner ist sein Anforderungsausgang."""

    def wert(adresse: str) -> float | None:
        return get_oid_value(coordinator, adresse, prefix)

    anforderung = wert(pufferlage.ANFORDERUNG)
    return pufferlage.Werte(
        soll=wert(pufferlage.SOLL),
        hysterese=wert(pufferlage.HYSTERESE),
        extern=wert(pufferlage.EXTERN),
        tpe=wert(pufferlage.TPE),
        anforderung=None if anforderung is None else anforderung > 0,
    )


def modulfunktion(coordinator: Any, prefix: str) -> int | None:
    """`20/4` Modulfunktionen, wie die Erkennung ihn für die Sichtbarkeitsregeln gelesen hat."""
    stand = getattr(getattr(coordinator, "client", None), "_schaltstand", None) or {}
    quelle = (stand.get("quellen") or {}).get(f"{prefix}{pufferlage.MODULFUNKTION}") or {}
    try:
        return int(float(quelle.get("value")))
    except (TypeError, ValueError, OverflowError):
        return None


def messen(
    coordinator: Any,
    verlaeufe: dict[str, pufferlage.Verlauf],
    zeit: datetime,
    liefernd: bool,
) -> dict[str, pufferlage.Verlauf]:
    """Je Puffer einen Takt fortschreiben; liefert die neuen Verläufe."""
    return {
        p: pufferlage.fortschreiben(
            verlaeufe.get(p) or pufferlage.Verlauf(), zeit, werte(coordinator, p), liefernd
        )
        for p, _ in puffer(coordinator)
    }


def geraete(
    coordinator: Any, verlaeufe: dict[str, pufferlage.Verlauf], liefernd: bool
) -> list[Puffergeraet]:
    """Je Puffer, was die Auswertung braucht."""
    return [
        Puffergeraet(
            kennung=device_id,
            name=geraetename(coordinator, device_id),
            werte=werte(coordinator, p),
            verlauf=verlaeufe.get(p) or pufferlage.Verlauf(),
            liefernd=liefernd,
            modulfunktion=modulfunktion(coordinator, p),
        )
        for p, device_id in puffer(coordinator)
    ]
