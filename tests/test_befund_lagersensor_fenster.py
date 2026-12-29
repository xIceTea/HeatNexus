"""Eigener Sensor am Lager im Fenster „Vorrat“, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "lagersensor-fenster.mjs"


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
        "Ohne Sensor: Fenster und Kachel wie bisher",
        "Gemessen: Zeile mit Zeitpunkt, kein Hinweis",
        "Veraltet: Hinweis im Fenster und an der Kachel",
        "Fremde Einheit: Hinweis nennt die möglichen, auch ohne Vorrat",
        "Korrektur: aus Messung vom",
        "Balken: gegen den vollen Bestand, der Rest ist frei",
        "Lieferung nicht eingetragen: der Tag ist leer und liegt vor dem Sensorstand",
        "Vorschau der Lieferung: ab dem Stand vor der Messung",
        "Vor „Min“ nachgetragen: kein Satz zum Warnlevel",
        "Liefertag über „Min“ hinweg: der Satz zum Warnlevel erscheint",
        "„Min“ steht in der Liste und lässt sich nur löschen",
        "Lieferung löschen: ein messender Sensor bestimmt den Vorrat weiter",
        "Restlaufzeit: Tausender wie in den übrigen Zahlen",
        "Vorschau der Lieferung: „Max“ begrenzt",
        "Vorschau der Lieferung: schon gemessen oder über „voll“",
    ],
)
def test_lagersensor_im_fenster_vorrat(faelle, fall):
    assert fall in faelle
