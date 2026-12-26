"""Auswertung im Panel: Karte „Strompreis“ mit Kachel und Fenster, in Node gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
KARTE = Path(__file__).parent / "js" / "strompreis-karte.mjs"


@pytest.fixture(scope="module")
def karte() -> dict:
    lauf = subprocess.run(
        ["node", str(KARTE), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


@pytest.mark.parametrize(
    "fall",
    [
        "Die Übergabe nennt den Preis oder den Grund",
        "Ohne Gleichstand nennt die Kachel keine Einstufung",
        "Weitere Tage stehen als Prognose darunter",
        "Der Preis jetzt trägt seine Einstufung",
        "Das Fenster über Mitternacht nennt beide Tage",
        "Vergangene Stunden sind blass, die laufende trägt den Pfeil",
        "Schmal beginnt mit heute",
        "Der Umschalter zeigt morgen",
        "Ein laufendes Fenster nennt nur sein Ende",
        "Ohne Preise für morgen gibt es keinen Umschalter",
        "Über dem Gleichstand sind die Pellets günstiger",
        "Die Linie steht nur heute",
        "Morgen bleibt ohne Vergleich",
        "Zeilen am Hybridmanager",
        "Der Hinweis nennt den Abstand des Tarifs",
        "Die Taste führt zum Tarif in der Steuerung",
        "Bei ausgeblendeter Steuerung fehlt die Taste zum Tarif",
        "Ohne Heizwert gibt es weder Linie noch Farben",
        "Ein fester Preis kommt ohne Balken",
        "Ohne Preis steht der Grund",
        "Ein negativer Preis hängt unter der Nulllinie",
        "Eine Karte je Anlage mit Strompreis",
        "„Im Blick“ kann den Strompreis anheften",
        "Die Kachel zeigt Preis, Einstufung und den Tag",
        "Das Fenster zeigt dasselbe Bild",
        "Mit norwegischen Kronen steht der Preis in Øre",
    ],
)
def test_karte_strompreis(karte, fall):
    assert fall in karte["faelle"]
