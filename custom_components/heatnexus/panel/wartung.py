"""Der Reiter „Wartung": Restlaufzeiten, Brennstoff, Zählerstände und die Taste am Brennstoff."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..dashboard.anlagen import trifft
from ..dashboard.muster import (
    WARTUNG_RESTLAUFZEIT,
    WARTUNG_RESTLAUFZEIT_SCHLUESSEL,
    WARTUNG_WEITERE,
    WARTUNG_WEITERE_SCHLUESSEL,
)
from .muster import (
    WARTUNG_BRENNSTOFF,
    WARTUNG_BRENNSTOFF_SCHLUESSEL,
)

# `43/45` Vorratsbehälter befüllt: die Taste der BioWIN mit Tages- oder Wochenbehälter.
BEHAELTER_BEFUELLT = "43/45"
# `43/78` Befüllgrad Lagerraum: Die Steuerung setzt ihn nach einer Lieferung auf 100 %.
BEFUELLGRAD_LAGERRAUM = "43/78"
ZAEHLERKLASSEN = ("total_increasing", "total")


def _titel(e: dict[str, Any]) -> str:
    """Der Name der Entität; „Vorratsbehälter Status“ heißt wie in der Übersicht, solange ihn niemand umbenennt."""
    if e.get("schluessel") == "fuel_storage_status" and not e.get("umbenannt"):
        return "Vorratsbehälter"
    return e["name"]


def wartung(anlage: dict[str, Any]) -> dict[str, Any]:
    """Der Reiter „Wartung": Restlaufzeiten, Brennstoff, Zählerstände und die Taste am Brennstoff."""
    # Jede Zeile trägt ihren Anlagenteil: An einer Anlage mit Kessel und
    # Wärmepumpe hieße „Betriebsstunden“ sonst zweierlei. Die Kennung des Geräts
    # ordnet sie den Karten zu, die die Auswertung je Kessel füllt.
    alle = [(teil, e) for teil in anlage["teile"] for e in teil["entitaeten"]]

    def zeilen(bedingung: Callable[[dict[str, Any]], bool]) -> list[dict[str, Any]]:
        return [
            {
                "entity": e["entity_id"],
                "titel": _titel(e),
                "teil": teil["name"],
                "geraet": teil.get("kennung"),
                "adresse": e.get("adresse"),
                **({"nachtrag": e["nachtrag"]} if e.get("nachtrag") else {}),
                **({"zaehler": True} if e.get("state_class") in ZAEHLERKLASSEN else {}),
            }
            for teil, e in alle
            if e["kategorie"] is None and bedingung(e)
        ]

    def brennstoff(e: dict[str, Any]) -> bool:
        if e.get("adresse") == BEFUELLGRAD_LAGERRAUM:
            return True
        return trifft(e, WARTUNG_BRENNSTOFF, *WARTUNG_BRENNSTOFF_SCHLUESSEL) and not trifft(
            e, WARTUNG_RESTLAUFZEIT, *WARTUNG_RESTLAUFZEIT_SCHLUESSEL
        )

    return {
        "restlaufzeiten": zeilen(
            lambda e: (
                e["bereich"] == "sensor"
                and trifft(e, WARTUNG_RESTLAUFZEIT, *WARTUNG_RESTLAUFZEIT_SCHLUESSEL)
            )
        ),
        "brennstoff": zeilen(brennstoff),
        # Zählerstände erkennt man an der Statistikklasse, nicht am Namen.
        # `total` gehört dazu: Ein Tageswert ist ein Zählerstand, er beginnt
        # nur jeden Tag neu. Was beim Brennstoff steht, steht dort allein.
        "zaehler": zeilen(lambda e: e.get("state_class") in ZAEHLERKLASSEN and not brennstoff(e)),
        "weitere": zeilen(
            lambda e: (
                trifft(e, WARTUNG_WEITERE, *WARTUNG_WEITERE_SCHLUESSEL)
                and not trifft(e, WARTUNG_RESTLAUFZEIT, *WARTUNG_RESTLAUFZEIT_SCHLUESSEL)
                and not brennstoff(e)
                and e.get("state_class") not in ZAEHLERKLASSEN
            )
        ),
        "tasten": [
            {"entity": e["entity_id"], "titel": e["name"], "geraet": teil.get("kennung")}
            for teil, e in alle
            if e.get("bereich") == "button" and e.get("adresse") == BEHAELTER_BEFUELLT
        ],
        # Je Sackgröße einer Wärmequelle eine Taste; ein Druck bucht einen Sack.
        "saecke": [
            {"entity": e["entity_id"], "titel": e["name"], "geraet": teil.get("kennung")}
            for teil, e in alle
            if e.get("bereich") == "button" and e.get("uebersetzung") == "brennstoff_sack"
        ],
    }
