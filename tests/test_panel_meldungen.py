"""Meldungen des Panels in der eingestellten Sprache, auch wenn etwas scheitert."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "panel-meldungen.mjs"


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
        "Meldung: deutscher Text wird übersetzt",
        "Meldung: schon übersetzter Text bleibt",
        "Schaubild: abgelehnte Taste meldet den Fehler",
        "Leerer Reiter: nennt die stille Steuerung",
        "Leerer Reiter: ohne Meldungen, aber mit Antwort",
        "Plakette: ohne Meldungsstand in Warnfarbe",
        "Leerer Reiter: eigener Text bei Antwort",
        "Heizkreise: ohne Stand ein Strich",
        "Meldungsliste: ohne Löschrecht keine Taste",
    ],
)
def test_meldung(faelle: list[str], fall: str) -> None:
    assert fall in faelle
