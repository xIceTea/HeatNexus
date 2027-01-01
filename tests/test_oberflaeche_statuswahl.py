"""Plätze ab Werk und Wahl der Werte im Systemstatus und an den Heizkreisen, in Node gefahren: die Logik für sich und im Panel."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

FRONTEND = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "frontend"
JS = Path(__file__).parent / "js"


@pytest.mark.parametrize(
    ("skript", "modul"),
    [
        ("statusplatz.mjs", "statusplatz.js"),
        ("statuswahl.mjs", "heatnexus-panel.js"),
        ("kreiswahl.mjs", "heatnexus-panel.js"),
    ],
)
def test_statuswahl(skript, modul):
    lauf = subprocess.run(
        ["node", str(JS / skript), str(FRONTEND / modul)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    erwartet = len(re.findall(r"^\s*pruefen\(", (JS / skript).read_text(encoding="utf-8"), re.M))
    assert len(json.loads(lauf.stdout)["faelle"]) == erwartet
