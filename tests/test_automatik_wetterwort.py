"""„Sonne heute“: der Wetterzustand in der Sprache des Panels, mit den Wörtern von Home Assistant."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

WURZEL = Path(__file__).resolve().parents[1]
FRONTEND = WURZEL / "custom_components" / "heatnexus" / "frontend"
LAUF = Path(__file__).parent / "js" / "wetterwort.mjs"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")


@pytest.fixture(scope="module")
def jetzt() -> dict:
    lauf = subprocess.run(
        ["node", str(LAUF), str(FRONTEND / "heatnexus-panel.js")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


def test_die_woerter_kommen_von_home_assistant_in_der_sprache_des_panels(jetzt):
    assert jetzt["anfrage"] == {
        "type": "frontend/get_translations",
        "language": "en",
        "category": "entity_component",
        "integration": ["weather"],
    }
    # Bis die Wörter da sind, gilt der Text von Home Assistant; danach zeichnet das Panel neu.
    assert jetzt["vorDemLaden"] == "HA:partlycloudy"
    assert jetzt["neuGezeichnet"] >= 1


def test_das_wetter_steht_in_der_sprache_des_panels(jetzt):
    assert jetzt["englisch"] == "Partly cloudy"
    assert jetzt["niederlaendisch"] == "Half bewolkt"
    assert jetzt["niederlaendischWind"] == "Windy, cloudy"


def test_bei_gleicher_sprache_benennt_home_assistant_das_wetter(jetzt):
    assert jetzt["gleich"] == "HA:partlycloudy"
    assert jetzt["unbekannt"] == "HA:sonderbar"
    # Je Sprache eine Anfrage.
    assert jetzt["anfragen"] == 2
