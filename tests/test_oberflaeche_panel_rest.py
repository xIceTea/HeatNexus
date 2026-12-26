"""Spaltenwahl, Kachel „Außentemperatur“ und Abruf der Automatik, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "panel-rest.mjs"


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
    return json.loads(lauf.stdout)


@pytest.mark.parametrize(
    "fall",
    [
        "Eine Spalte steht in der Einzahl",
        "Die Spaltenwahl folgt der Sprache",
        "Der gedämpfte Wert steht neben der Außentemperatur",
        "Ohne gedämpften Wert steht kein Beisatz",
        "Erzwungene Abrufe der Automatik laufen nacheinander",
        "Nach dem letzten Abruf läuft keiner mehr",
    ],
)
def test_fall(faelle, fall):
    assert fall in faelle


@pytest.mark.parametrize("zugeklappt", [".faltkarte:not(.auf)", ".klappkarte:not([open])"])
def test_zugeklappte_karte_waechst_nicht_mit_der_zeile(zugeklappt):
    """Das Raster streckt Karten auf Zeilenhöhe; zugeklappt bliebe davon ein leerer Kasten."""
    stil = (PANEL_JS.parent / "stil" / "karten.js").read_text(encoding="utf-8")
    assert f".raster > {zugeklappt} {{ align-self: start; }}" in stil
