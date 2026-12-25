"""Die Übergabepumpe eines Nebengebäudes: Sie hängt am Pumpenmodul der Primärsteuerung.

`1/22` WE-Pumpe am Puffermodul sagt dort nur, dass das Modul laden möchte.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .. import geraete
from ..const import QUELLE_KESSEL
from ..geraete import erzeugerpumpe
from ..schema.werte import ist_waermepumpe_als_quelle

DREHZAHL = "0/22"


def _erzeugt_waerme(teil: dict[str, Any]) -> bool:
    """Kessel, Wärmepumpe, externer Wärmeerzeuger oder eine angelegte Quelle dieser Art."""
    return (
        geraete.schaubild_art(teil["fct_type"], teil["klasse"]) == "kessel"
        or teil["fct_type"] == erzeugerpumpe.FCT_TYPE
        or teil["art"] == QUELLE_KESSEL
        or ist_waermepumpe_als_quelle(teil)
    )


def _je_steuerung(teile: Iterable[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Die Anlagenteile eines Eintrags je Steuerung; Gruppen ohne ausgelesene Funktion entfallen."""
    gruppen: dict[str, list[dict[str, Any]]] = {}
    for teil in teile:
        gruppen.setdefault(teil["anlage_id"] or teil["id"], []).append(teil)
    return [g for g in gruppen.values() if any(t["fct_type"] is not None for t in g)]


def _nebenpuffer(
    steuerungen: list[list[dict[str, Any]]], pumpenmodul: dict[str, Any]
) -> dict[str, Any] | None:
    """Der einzige Puffer der einzigen anderen Steuerung ohne Wärmeerzeuger, sonst nichts."""
    ohne_erzeuger = [
        gruppe
        for gruppe in steuerungen
        if pumpenmodul not in gruppe and not any(_erzeugt_waerme(t) for t in gruppe)
    ]
    if len(ohne_erzeuger) != 1:
        return None
    puffer = [
        t for t in ohne_erzeuger[0] if geraete.schaubild_art(t["fct_type"], t["klasse"]) == "puffer"
    ]
    return puffer[0] if len(puffer) == 1 else None


def uebergabepumpe_zuordnen(teile: list[dict[str, Any]], pumpenmodule: frozenset[str]) -> None:
    """Dem Puffer des Nebengebäudes als `uebergabepumpe` die Drehzahl der Primärsteuerung mitgeben.

    `pumpenmodule` nennt die ZSP-Geräte mit `0/22` Pumpensteuerung Drehzahl. Lässt der
    Aufbau des Eintrags mehr als eine Zuordnung zu, gibt es keine.
    """
    module = [t for t in teile if t["kennung"] in pumpenmodule]
    if len(module) != 1:
        return
    # Abgeschaltet oder für den Benutzer gesperrt: Dann fehlt die Entität beim Teil.
    pumpe = next((e for e in module[0]["entitaeten"] if e["adresse"] == DREHZAHL), None)
    puffer = _nebenpuffer(_je_steuerung(teile), module[0])
    if pumpe and puffer:
        puffer["uebergabepumpe"] = pumpe
