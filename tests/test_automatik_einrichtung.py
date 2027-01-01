"""Dialog „Automatik einrichten“: Listenwerte, Bauart, Haupttaste und Abschnitt Fremdwärme."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "automatik-einrichtung.mjs"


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
        "Liste: Thermostat in de mit Komma",
        "Liste: Thermostat in der Einheit von Home Assistant",
        "Liste: Ofen mit Bauart und Zustand in de",
        "Liste: Thermostat in en mit Punkt",
        "Liste: Ofen mit Bauart und Zustand in en",
        "Dialog: „Übernehmen“ ist die gefüllte Haupttaste",
        "Dialog: jedes Feld nennt seinen Namen",
        "Dialog: Fremdwärme in kurzen Absätzen",
        "Dialog: Fremdwärme nennt, wo der Bereich des Ofens steht",
        "Liste: kurze Liste ohne Suchfeld",
        "Liste: lange Liste mit Suchfeld",
        "Liste: gewählte Einträge stehen oben",
        "Liste: Suche findet über den Bereich",
        "Liste: ausgeblendeter Haken bleibt gewählt",
        "Liste: ohne Treffer steht ein Hinweis",
        "Liste: gespeicherte Wahl außerhalb der Vorschläge mit Name und Wert",
        "Liste: gespeicherte Wahl ohne Entität bleibt sichtbar",
        "Liste: gespeicherte Wahl bleibt gewählt",
    ],
)
def test_fall(faelle: list[str], fall: str) -> None:
    assert fall in faelle
