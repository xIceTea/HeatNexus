"""Rechnungen und Schreibweisen des Panels gegen Werte, die der Test selbst festlegt."""

from pathlib import Path
import shutil
import subprocess

import pytest

WURZEL = Path(__file__).resolve().parent.parent
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "rechnung-anzeige.mjs"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


@pytest.mark.parametrize(
    "fall",
    [
        "tausender",
        "minus_null",
        "minusgrade",
        "abrufdauer",
        "zu_warm",
        "editorbalken",
        "tag_ohne_wert",
        "lager_je_tag",
        "uhrzeit",
        "restzeit",
        "sollwert_fehlt",
        "gleiche_kreise",
        "auswertung_saetze",
        "auswertung_spuren",
        "automatik_marken",
        "automatik_pause",
        "pelletpreis_null",
    ],
)
def test_anzeige(fall):
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS), fall],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
