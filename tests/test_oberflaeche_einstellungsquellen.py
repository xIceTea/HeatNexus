"""Wärmequellen auf der Seite „Einstellungen“, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "einstellungsquellen.mjs"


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
        "Zeile: Name, Bauart und Stand",
        "Zeile: ohne Entität kein Stand",
        "Liste: nennt die Anzahl",
        "Liste: ohne Quelle steht „keine“",
        "Eine Seite: derselbe Bereich",
        "Höchstzahl: der Grund steht statt der Taste",
        "Rechte: ohne Administrator kein Bereich",
        "Hinzufügen: die Steuerung steht durch den Ort fest",
        "Hinzufügen: Felder, Vorgabe und Auswahl vom Server",
        "Fehler: steht am Feld, die Eingaben bleiben",
        "Hinzufügen: der zweite Schritt nennt die Entität",
        "Fehler: ein leeres Pflichtfeld nennt Home Assistant",
        "Fehler: im letzten Schritt bleiben die Eingaben",
        "Hinzufügen: über alle Schritte angelegt",
        "Hinzufügen: ein fertiger Ablauf wird nicht abgebrochen",
        "Neu geladen: offene Änderungen bleiben, die Quelle steht da",
        "Ändern: beginnt mit dem gespeicherten Stand",
        "Ändern: ein geleertes Feld bleibt leer",
        "Ändern: eine unlesbare Zahl löscht den Wert nicht",
        "Zustände: abgewählt heißt leer",
        "Zustände: eigene gehen mit, auch ohne „Übernehmen“",
        "Abbruch: beendet den Ablauf",
        "Neustart: der Ablauf läuft mit den Eingaben weiter",
        "Antwort bleibt aus: legt die Quelle kein zweites Mal an",
        "Neustart: lehnt Home Assistant einen früheren Schritt ab, steht er wieder da",
        "Neustart: danach geht es normal weiter",
        "Höchstzahl: lehnt Home Assistant ab, sagt es die Seite",
        "Entfernen: die Rückfrage nennt, was mitgeht",
        "Entfernen: Abbrechen entfernt nichts",
        "Entfernen: Säcke nennt nur eine Quelle mit Brennstoffbuch",
        "Entfernen: löscht den Untereintrag und wartet auf das Neuladen",
        "Entfernen: ein Fehler wird gemeldet",
    ],
)
def test_die_waermequellen_im_panel(faelle, fall):
    assert fall in faelle
