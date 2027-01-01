"""Karte „LON-Bridge“ in den Einstellungen, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "lonmenue.mjs"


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
        "Ohne Bridge: nur die Zeile mit dem Schalter",
        "Ausgeschaltet: keine Anfrage ins Internet",
        "Einschalten wird gespeichert",
        "Einschalten: das Menü erscheint und fragt je Board einmal",
        "Ohne Firmware: Hinweis statt Verweis",
        "Neuaufbau: keine zweite Anfrage",
        "Mit Firmware: Installationsseite und je Board eine Datei",
        "Mit Firmware: die Version steht wörtlich da",
        "Andere Sprachen: öffnen die englischen Seiten",
        "Nur ein Board: beim anderen steht der Hinweis",
        "Manifest mit fremder Adresse: kein Verweis",
        "Mit Bridge: das Menü ist offen und führt zu ihrer Seite",
        "Ohne Internet: eigener Hinweis",
        "Internet wieder da: der nächste Neuaufbau fragt erneut",
        "Mit Bridge: lässt sich trotzdem ausschalten",
    ],
)
def test_lonmenue(faelle, fall):
    assert fall in faelle
