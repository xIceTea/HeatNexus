"""Karte „Im Blick“ unter „Ansicht bearbeiten“, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
BEARBEITEN = Path(__file__).parent / "js" / "imblick-bearbeiten.mjs"


@pytest.fixture(scope="module")
def bearbeiten() -> dict:
    lauf = subprocess.run(
        ["node", str(BEARBEITEN), str(PANEL_JS)],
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
        "Ohne Bearbeiten: kein „+“, kein Entfernen",
        "Ohne Bearbeiten: Kacheln wie bisher",
        "Ohne Bearbeiten: keine leere Kachel",
        "Bearbeiten: leere Kachel am Ende der Reihe",
        "Leere Kachel öffnet die Auswahl",
        "Bearbeiten: „+“ im Kopf der Karte",
        "Bearbeiten: „+“ trägt die Beschriftung „Kennwert“",
        "Bearbeiten: jede Kachel hat Entfernen",
        "„+“ öffnet die Auswahl",
        "Auswahl: gegliedert nach Gruppe",
        "Auswahl: nennt die Anlage",
        "Auswahl: jeder Kennwert der Anlage",
        "Auswahl: mit aktuellem Wert",
        "Auswahl: Häkchen an den angehefteten",
        "Antippen speichert",
        "Antippen setzt das Häkchen",
        "Erneutes Antippen heftet ab",
        "Schließen schließt die Auswahl",
        "Bearbeiten: Kacheln lassen sich ziehen",
        "Ziehen: die Karte darum zieht nicht mit",
        "Ziehen ordnet die Kacheln",
        "Tastatur: die Kachel nennt die Pfeiltasten",
        "Tastatur: Pfeil nach rechts schiebt nach hinten",
        "Tastatur: der Fokus bleibt an der Kachel",
        "Tastatur: am Rand bleibt alles, wie es ist",
        "Tastatur: Pfeil nach links schiebt nach vorn",
        "Tasten: Nach vorn und Nach hinten an jeder Kachel",
        "Tasten: am Rand gesperrt",
        "Tasten: Nach hinten tauscht mit der Nachbarin",
        "Tasten: am Rand geht der Fokus an die andere Taste",
        "Tasten: Nach vorn tauscht zurück",
        "Tasten: der Fokus bleibt an der Kachel",
        "Entfernen heftet ab",
        "Entfernen öffnet kein Fenster",
        "Leer: nur das „+“ mit Hinweis",
        "Leer: kurzer Hinweis",
        "Leer ohne Bearbeiten: wie bisher",
        "Volle Liste: nichts fällt heraus",
        "Volle Liste: Meldung nennt die Grenze",
        "Gruppen: ohne Wahl alle sichtbar",
        "Gruppen: Vorgabe nimmt den Hinweis",
        "Gruppen: ausgeblendete fehlt und zählt nicht",
        "Gruppen: Vorgabe für Im Blick ohne ausgeblendete Gruppe",
        "Gruppen: beim Bearbeiten blass mit Hinweis",
        "Gruppen: Auge im Rahmen nennt die Wirkung",
        "Gruppen: Auge blendet aus und speichert",
        "Gruppen: der Fokus bleibt am Auge",
        "Gruppen: alle ausgeblendet nennt den Weg zurück",
        "Gruppen: Reiter zurücksetzen blendet sie wieder ein",
        "Gruppen: gemeinsame Lücke steht unter „Alle Heizkreise“",
        "Gruppen: ausgeblendeter Heizkreis fehlt auch in „Alle Heizkreise“",
    ],
)
def test_im_blick_bearbeiten(bearbeiten, fall):
    assert fall in bearbeiten["faelle"]
