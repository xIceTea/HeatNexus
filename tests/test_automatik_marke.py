"""Marke der Automatik und Systemstatus bei einem an der Steuerung abgeschalteten Heizkreis."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "automatik-marke.mjs"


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
        "Marke: im Programm „Heizen nach Programm“",
        "Marke: an der Steuerung aus „Heizkreis aus“",
        "Marke: ein Eingriff der Automatik bleibt stehen",
        "Systemstatus: alle im Programm",
        "Systemstatus: ein abgeschalteter Kreis steht mit Namen",
        "Systemstatus: je Kreis eine Zeile",
        "Systemstatus: abgeschaltet auch ohne Automatik",
        "Systemstatus: heizt ohne Automatik nach Programm",
    ],
)
def test_fall(faelle: list[str], fall: str) -> None:
    assert fall in faelle
