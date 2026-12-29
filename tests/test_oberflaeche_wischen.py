"""Wischen am Handy wechselt den Reiter, außer die Bewegung gehört einem Bereich darunter."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

SKRIPT = Path(__file__).parent / "js" / "wischen.mjs"
MODUL = (
    Path(__file__).parents[1]
    / "custom_components"
    / "heatnexus"
    / "frontend"
    / "teile"
    / "wischen.js"
)


@pytest.fixture(scope="module")
def reiter() -> dict:
    lauf = subprocess.run(
        ["node", str(SKRIPT), str(MODUL)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


@pytest.mark.parametrize(
    ("fall", "danach"),
    [
        ("links", "zeitprogramme"),
        ("rechts", "zeitprogramme"),
        ("anfang", "uebersicht"),
        ("ende", "wartung"),
        ("kurz", "uebersicht"),
        ("schraeg", "uebersicht"),
        ("vom_rand", "zeitprogramme"),
        ("zwei_finger", "uebersicht"),
        ("rollbereich", "uebersicht"),
        ("diagramm", "uebersicht"),
        ("verlauf", "uebersicht"),
        ("hybridkarte", "uebersicht"),
        ("feld", "uebersicht"),
        ("neu_gebaut", "uebersicht"),
        ("anordnen", "uebersicht"),
    ],
)
def test_wischen(reiter, fall, danach):
    assert reiter[fall] == danach
