"""Der Strich in den Spuren der Auswertung, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
STRICH = Path(__file__).parent / "js" / "befund-strich.mjs"


@pytest.fixture(scope="module")
def strich() -> dict:
    lauf = subprocess.run(
        ["node", str(STRICH), str(PANEL_JS)],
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
        "Kachel: Strich angelegt, aber verborgen",
        "Maus: Strich steht an der Maus",
        "Segmente: Blase nennt das Segment unter dem Strich",
        "Maus: Strich bleibt in der Spur",
        "Maus: Verlassen blendet aus",
        "Kachel: Spur bleibt für Vorleser verborgen",
        "Finger: Halten zeigt den Strich",
        "Finger: Ziehen bewegt den Strich",
        "Finger: Loslassen blendet aus",
        "Finger: nach dem Ziehen kein Klick auf die Kachel",
        "Finger: Fläche trägt die Klasse für touch-action",
        "Tastatur: erster Pfeil nach rechts zeigt das erste Teil",
        "Tastatur: Pfeil setzt den Strich auf die Mitte des nächsten Teils",
        "Tastatur: Ende springt ans letzte Teil",
        "Tastatur: Fokus weg blendet aus",
        "Fenster: Spur ist fokussierbar",
        "Fenster: Spur trägt den Namen des Kennwerts",
        "Fenster: kein verzögerter Titel am Stück",
        "Zeitspur: Blase nennt Datum und Wert",
        "Fenster: Pfeil nach links ab der Maus, Wert für Vorleser",
        "Fenster: Escape blendet aus",
        "Tagesbalken: Blase nennt den Tag unter dem Strich",
        "Tagesbalken: der Tag unter dem Strich ist hervorgehoben",
        "Tagesbalken: fokussierbar mit Beschriftung",
        "Punktspur: nächster Punkt zum Strich",
        "Räume: jeder Balken hat seine Spur",
        "Räume: Strich nur im überfahrenen Balken",
        "Kachel: Spur ohne Anteile",
        "Fenster: große Spur nennt ihre Anteile",
        "Räume: jeder Balken nennt seine Anteile",
        "Läufe: Liste offen, ältere eingeklappt",
        "Läufe: beide Klappen behalten ihren Stand",
        "Läufe: jede Klappe hat eine Kennung",
    ],
)
def test_strich_in_der_spur(strich, fall):
    assert fall in strich["faelle"]
