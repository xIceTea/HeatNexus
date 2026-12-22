"""Karte „An der Anlage geändert“, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "befund-aenderungen.mjs"


def test_aenderungen_stehen_je_tag_mit_altem_und_neuem_wert():
    """Zugeklappt mit Zahl im Kopf, ältere Tage eingeklappt, ohne Änderung keine Karte."""
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
