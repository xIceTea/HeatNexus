"""Auswertung im Panel: Kachel und Fenster „Brennerläufe“, in Node gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUFLISTE = Path(__file__).parent / "js" / "befund-laufliste.mjs"


@pytest.fixture(scope="module")
def laufliste() -> dict:
    lauf = subprocess.run(
        ["node", str(LAUFLISTE), str(PANEL_JS)],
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
        "Je Lauf eine Zeile mit Beginn",
        "Dauer in Stunden und Minuten",
        "Die Ursache steht unter dem Lauf",
        "Je Tag die Summe aller Läufe",
        "Der laufende Lauf steht vorn und gilt nicht als kurz",
        "Kurz ist ein Lauf nur unter der belegten Grenze und ohne Ursache",
        "Ohne belegte Grenze ist kein Lauf gelb",
        "Die Spur zeigt die Läufe, links den ältesten",
        "Das Fenster zeigt die Betriebsstunden je Tag",
        "Die Läufe klappen darunter auf",
        "Die breite Kachel nennt die Läufe seit gestern",
        "Ohne Ergebnis zeigt die Kachel die Läufe schon",
        "Zündphase, Ausbrand und Kesseltemperatur je Lauf",
        "Übliche Dauer nur mit Wert",
        "Ein Frostschutzstart steht vorn",
        "Fordert ein Verbraucher an, steht er statt des Frostschutzes",
        "Zähler mit Zuwachs je Woche",
        "Kesseltemperatur mit Spur, Beisatz und Erklärung",
        "Ein Kessel nahe der Mindesttemperatur nennt Dauer, Tag und Einstellung",
        "Der Lauf nennt die Zeit nahe der Mindesttemperatur",
        "Ältere Läufe stehen eingeklappt",
        "Ohne Läufe keine Liste",
        "Die Erklärung nennt die Liste nur mit Läufen",
        "„Wirkung der Automatik“ behält die eigene Erklärung",
    ],
)
def test_laufliste_im_fenster(laufliste, fall):
    assert fall in laufliste["faelle"]
