"""Karte „Systemstatus“: Standardfolge, in Node gegen die DOM-Attrappe gefahren."""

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
    ],
)
def test_systemstatus_anordnung(anordnung, fall):
    assert fall in anordnung["faelle"]
