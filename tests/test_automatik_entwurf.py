"""Offene Eingaben im Reiter „Automatik“, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "automatik-entwurf.mjs"


@pytest.fixture(scope="module")
def faelle() -> dict[str, bool | str]:
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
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
        "Modus: die Anzeige folgt trotz offener Eingabe",
        "Modus: die offene Eingabe bleibt",
        "Modus: zurück auf „Beobachten“ geht",
        "Stil: gespeichert wird nur das geänderte Feld neben den eigenen Werten",
        "Speichern: ein geleertes Feld folgt wieder dem Profil",
        "Speichern: eine unlesbare Zahl wird nicht gesendet, sondern gemeldet",
        "Takt: eine fremde Änderung baut bei offener Eingabe nicht neu",
        "Speichern: eine fremde Änderung bleibt erhalten",
        "Speichern: die Taste ist so lange gesperrt",
        "Speichern: ein Doppelklick sendet einmal",
        "Speichern: währenddessen Getipptes bleibt offen",
        "Speichern: das Eingabefeld behält den Fokus",
        "Neuaufbau: das ersetzte Feld ändert den Entwurf nicht",
        "Speichern: währenddessen Zurückgestelltes bleibt offen",
        "Ablehnung: die Eingabe bleibt und lässt sich erneut speichern",
        "Ablehnung: Gespeichertes geht nicht noch einmal hinaus",
        "Heizgrenze: leer wird nicht gesendet, sondern gemeldet",
        "Heizgrenze: außerhalb des Bereichs nennt die Meldung ihn",
        "Speichern: ein Wert über dem Bereich wird gemeldet statt gekappt",
        "Heizgrenze: „18.0“ statt „18“ ist keine Änderung",
        "Heizgrenze: unlesbar wird auch ohne bekannten Wert gemeldet",
        "„Prognose anpassen“ während des Speicherns behält die neuen Werte",
        "Heizgrenze: nur die geänderte geht an die Steuerung",
        "Entfernen: die Automatik verschwindet trotz offener Eingabe",
        "Entfernen: das Nachladen ist frei",
        "Zuklappen: danach steht der gespeicherte Wert da",
        "Zuklappen: danach Getipptes übersteht den Takt",
        "Profil: nach einer Ablehnung steht das gespeicherte da",
        "Profil: nach einer Ablehnung bleibt die Eingabe",
        "Dialog: eine Wunschtemperatur außerhalb des Bereichs wird gemeldet",
        "Dialog: eine unlesbare Wunschtemperatur wird gemeldet",
        "Dialog: „Einrichten“ ist gesperrt, solange es läuft",
        "Dialog: schließt danach",
    ],
)
def test_fall(faelle: dict[str, bool | str], fall: str) -> None:
    assert faelle.get(fall) is True, faelle.get(fall)
