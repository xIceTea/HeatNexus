"""Auswertung: breite Kacheln und das Band mit den Hinweisen, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "auswertung-band.mjs"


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
        "Breite: ohne Bearbeiten keine Tasten",
        "Breite: schmal ohne Zeitraum",
        "Breite: jede Kachel trägt die Taste",
        "Breite: „Alle breiter“ im Kartenkopf",
        "Breite: Taste an der Ecke macht breit und speichert",
        "Breite: breit zeigt den Zeitraum unter der Spur",
        "Breite: „Alle breiter“ macht jede Kachel breit",
        "Breite: danach heißt die Taste „Alle schmal“",
        "Breite: „Alle schmal“ nimmt alle zurück",
    ],
)
def test_auswertung_band(faelle, fall):
    assert fall in faelle
