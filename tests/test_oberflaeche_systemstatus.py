"""Karte „Systemstatus“: Standardfolge und Umsortieren in der Anordnung, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
ANORDNUNG = Path(__file__).parent / "js" / "systemstatus-anordnung.mjs"


@pytest.fixture(scope="module")
def anordnung() -> dict:
    lauf = subprocess.run(
        ["node", str(ANORDNUNG), str(PANEL_JS)],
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
        "Standard: Statuszeilen, Erzeuger, Leitwerte, zuletzt die Regelung",
        "Ohne Anordnung: kein Rahmen",
        "Eigene Reihenfolge gilt",
        "Neue Einträge an ihrem Standardplatz, unbekannte fallen weg",
        "Anordnung: Plaketten oben, je Eintrag ein Rahmen",
        "Anordnung: Pfeile nach oben und unten, am Rand gesperrt, Entfernen nur an Werten",
        "Anordnung: Inhalt gesperrt",
        "Anordnung: die Regelung zieht als Ganzes",
        "Nach unten tauscht mit der Nachbarin",
        "Pfeil speichert",
        "Tastatur: der Rahmen nennt die Pfeiltasten",
        "Tastatur: Pfeil nach oben am Rahmen schiebt",
        "Ziehen: jeder Rahmen lässt sich ziehen",
        "Ziehen: obere Hälfte legt davor ab",
        "Ziehen: ein Eintrag einer anderen Anlage wird nicht angenommen",
        "Schaubild: Wert fehlt im Systemstatus",
        "Schaubild: verborgener Eintrag bleibt in der gespeicherten Folge",
        "Übersicht zurücksetzen: die Reihenfolge geht mit",
    ],
)
def test_systemstatus_anordnung(anordnung, fall):
    assert fall in anordnung["faelle"]
