"""Die Oberfläche ist aus vielen Mixins gebaut: Kein Name darf einen anderen verdecken."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "mixin-namen.mjs"


def test_kein_mixin_verdeckt_eine_methode_eines_anderen():
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    panel = json.loads(lauf.stdout)["heatnexus-panel"]
    # Weniger Stufen als Mixins im Kopf der Datei hieße, die Prüfung sieht nicht alle.
    mixins = PANEL_JS.read_text(encoding="utf-8").count("Mixin } from")
    assert panel["stufen"] >= mixins > 40
    assert panel["doppelt"] == []
