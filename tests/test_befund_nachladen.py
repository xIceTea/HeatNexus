"""Auswertung im Panel: Sensoren der Pflege laden den Stand sofort nach, in Node gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
NACHLADEN = Path(__file__).parent / "js" / "befund-nachladen.mjs"


@pytest.fixture(scope="module")
def nachladen() -> dict:
    lauf = subprocess.run(
        ["node", str(NACHLADEN), str(PANEL_JS)],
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
        "Andere Sensoren laden nichts nach",
        "Erst nach der Pause",
        "Quittierte Pflege lädt den Stand einmal nach",
        "Vorrat lädt nichts nach, das macht der Dialog der Lieferung",
        "Nach dem Abbau des Panels wartet nichts mehr",
        "Nach einem Fehler bleibt der letzte Stand",
        "Nach einem Fehler folgt ein neuer Versuch",
        "Ohne Stand wartet der Aufbau auf den angesetzten Versuch",
        "Der Hinweis nennt den neuen Versuch",
        "Der zweite Versuch folgt nach drei Sekunden",
        "Der dritte Versuch wartet länger",
        "Steht die Verbindung wieder, lädt der Stand sofort",
        "Danach gilt wieder der gewöhnliche Hinweis",
        "Nach der Frist folgt ein neuer Versuch",
        "Der erste Fehlschlag bleibt still",
        "Ohne Verbindung meldet das Panel nichts, das tut Home Assistant",
        "Ein anhaltender Fehler wird einmal gemeldet",
        "Nach dem Wiedereinsetzen folgt der ausstehende Versuch",
        "Nach dem Speichern folgt dem laufenden Abruf ein zweiter",
        "Bis dahin bleibt der gezeigte Stand stehen",
        "Danach steht der gespeicherte Stand da",
        "Ohne geladene Anordnung wird keine gespeichert",
        "Eine gesperrte Änderung wird nicht erst gezeigt",
        "Die gespeicherte Anordnung gilt nach dem Laden wieder",
        "Danach speichert eine Änderung wieder",
        "Ohne geladene Anordnung bleibt die Wahl anderer Anlagen stehen",
        "Die gesperrte Wahl wird gemeldet und nicht gezeigt",
        "Ein einzelner Schalter wird auch ohne geladene Anordnung gespeichert",
        "Nach dem Laden ergänzt die Wahl die der anderen Anlagen",
        "Ein frischer Stand bleibt",
        "Verdeckt lädt nichts",
        "Ein alter Stand lädt auch ohne Bedienung neu",
    ],
)
def test_befund_laedt_nach(nachladen, fall):
    assert fall in nachladen["faelle"]
