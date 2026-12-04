"""Reiter „Automatik“: Wahl des Heizkreises als Chips, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "automatik-kreiswahl.mjs"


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
        "Ein Heizkreis: keine Wahl, Karten wie bisher",
        "Drei Heizkreise: nur der erste Block steht da",
        "Drei Heizkreise: Chips oben im Block",
        "Wahl: der gezeigte Kreis ist gewählt",
        "Wahl: offene Empfehlung trägt einen Punkt",
        "Wahl: Chip speichert je Nutzer und Anlage",
        "Wahl: danach steht der gewählte Block da",
        "Wahl: ein nicht eingerichteter Kreis zeigt die Einladung unter den Chips",
        "Wahl: ein verschwundener Kreis fällt auf den ersten zurück",
        "Wahl: Chips steuern den Block als tabpanel",
        "Alle: gleich benannte Kreise tragen ihre Anlage und eigene Kennungen",
        "Alle: der gleich benannte Kreis der zweiten Anlage lässt sich wählen",
        "Sprache: die Leiste spricht die Sprache des Panels",
        "Sprache: jeder Chip nennt den Kreis in der Sprache seiner Anlage",
    ],
)
def test_automatik_kreiswahl(faelle, fall):
    assert fall in faelle
