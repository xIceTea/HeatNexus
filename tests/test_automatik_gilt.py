"""Modus- und Stilwahl der Automatik zeigen „gewählt“ und „gilt“ getrennt."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "automatik-gilt.mjs"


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
        "Gilt: ohne Messung gilt der gewählte Modus",
        "Gilt: der gewählte Stil gilt",
        "Gilt: in einer Rechenwoche gilt „Beobachten“",
        "Gilt: in einer Rechenwoche gilt der Stil weiter",
        "Gilt: in einer Schreibwoche gilt der gewählte Modus",
        "Gilt: pausiert gilt kein Modus",
        "Gilt: pausiert gilt kein Stil",
        "Gilt: offenes Fenster gilt kein Modus",
        "Gilt: offenes Fenster gilt kein Stil",
        "Gilt: bei einer Störung gilt kein Modus",
        "Gilt: bei einer Störung gilt kein Stil",
        "Gilt: nicht geschrieben gilt kein Modus",
        "Gilt: nicht geschrieben gilt kein Stil",
        "Gilt: ausgeschaltet und pausiert gilt „Aus“",
        "Gilt: ausgeschaltet und pausiert gilt kein Stil",
        "Gilt: ausgeschaltet gilt „Aus“",
        "Gilt: ausgeschaltet gilt kein Stil",
    ],
)
def test_fall(faelle: list[str], fall: str) -> None:
    assert fall in faelle
