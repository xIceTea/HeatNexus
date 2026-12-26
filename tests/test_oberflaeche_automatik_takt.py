"""Der Reiter „Automatik“ fragt nach der Rückkehr derselben Oberfläche weiter nach."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "automatik-takt.mjs"


@pytest.fixture(scope="module")
def befund() -> dict:
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_der_takt_fragt_im_offenen_reiter_nach(befund):
    assert befund["vorDemAbbau"] == 1


def test_der_abbau_beendet_den_takt(befund):
    assert befund["abgebaut"] == 0


def test_nach_der_rueckkehr_laeuft_der_takt_wieder(befund):
    assert befund["nachDerRueckkehr"] == 1


def test_nach_einem_abbruch_laedt_die_automatik_nach_sekunden(befund):
    assert befund["vorDemVersuch"] == 0
    assert befund["nachDreiSekunden"] == 1
