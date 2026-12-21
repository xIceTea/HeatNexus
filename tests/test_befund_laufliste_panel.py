"""Auswertung im Panel: Laufliste im Fenster „Laufzeit je Start“, in Node gefahren."""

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
        "Je Lauf eine Zeile mit Tag und Beginn",
        "Dauer in Stunden und Minuten",
        "Die Ursache steht neben dem Lauf",
        "Zündphase und Ausbrand mit Dauer",
        "Median nur mit Wert",
        "Ein Frostschutzstart steht vorn",
        "Zähler mit Zuwachs je Woche",
        "Kesseltemperatur mit Spur, Beisatz und Erklärung",
        "Ältere Läufe stehen eingeklappt",
        "Ohne Läufe keine Liste",
        "Die Erklärung nennt die Liste nur mit Läufen",
    ],
)
def test_laufliste_im_fenster(laufliste, fall):
    assert fall in laufliste["faelle"]
