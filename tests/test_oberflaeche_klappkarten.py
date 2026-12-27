"""Klappkarten und Verdampferreinigung im Reiter „Wartung“, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "wartung-klappkarten.mjs"


@pytest.fixture(scope="module")
def faelle() -> list[str]:
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)["faelle"]


@pytest.mark.parametrize(
    "fall",
    [
        "Klappkarten: Zählerstände offen, die übrigen zu, je mit Stand im Kopf und Taste",
        "Klappkarten: der Zustand bleibt über neue Daten und Seitenwechsel",
        "Zählerstände: mehrere Wärmeerzeuger nennen die Zahl der Zähler",
        "Abruf: der Kopf nennt Ausfall und Grund beim Namen",
        "Abruf: ein fälliger Neustart öffnet die Karte einmal je Stufe",
        "Zählerstände: anfangs offen, zugeklappt bleiben sie zu",
        "AeroWIN: Pflege zeigt die letzte Verdampferreinigung mit Taste",
        "LogWIN: ohne Datum meldet der Kopf der Pflege es",
        "Alle zusammen: jede Anlage klappt für sich",
        "Alle zusammen: „Meldungen“ erklärt die Zählung",
    ],
)
def test_klappkarten_im_reiter_wartung(faelle, fall):
    """Zugeklappte Karten nennen ihren Stand und bleiben, wie der Nutzer sie gestellt hat."""
    assert fall in faelle
