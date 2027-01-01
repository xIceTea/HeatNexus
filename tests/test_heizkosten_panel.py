"""Auswertung im Panel: Karte „Heizkosten“ mit Kachel und Fenster, in Node gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
KARTE = Path(__file__).parent / "js" / "heizkosten-karte.mjs"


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
        "Oben stehen Summe und Preis je kWh von heute",
        "Gerechneter Strom ist gekennzeichnet",
        "Der Kessel nennt Wärme und Preis",
        "Ein voller Zeitraum nennt keinen Beginn",
        "Der Umschalter zeigt den Monat",
        "Ein angebrochener Zeitraum nennt den ersten Tag",
        "Auch große Summen nennen die Cent",
        "Die Balken vergleichen die Kosten",
        "Mit Kühlen heißt die Zeile anders und nennt keinen Preis je kWh",
        "Fehlende und abweichende Preise stehen als Hinweis",
        "Ohne Preisverlauf heißt die Karte „Heizkosten“",
        "Strompreis und Heizkosten stehen in einer Karte",
        "Die Kachel nennt die Kosten von heute",
        "Mit Kronen steht nirgends Euro oder Cent",
        "Eine Währung ohne eigenen Namen steht mit ihrem Code",
    ],
)
def test_karte_heizkosten(karte, fall):
    assert fall in karte["faelle"]
