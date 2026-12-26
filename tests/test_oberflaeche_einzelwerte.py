"""Unterseite „Einzelne Werte“ des Panels, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

WURZEL = Path(__file__).resolve().parents[1]
QUELLE = WURZEL / "custom_components" / "heatnexus"
PANEL_JS = QUELLE / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "einzelwerte-seite.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_unterseite_einzelne_werte() -> None:
    """Der Lauf bricht beim ersten falschen Fall mit seinem Namen ab."""
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    faelle = json.loads(lauf.stdout)["faelle"]
    assert len(faelle) == len(set(faelle)) > 40


def test_die_hoechstzahl_im_text_ist_die_des_servers() -> None:
    """Der Fehlertext nennt die Grenze, die `aufnehmen.py` prüft."""
    grenze = re.search(r"^LISTE_MAX\D*(\d+)", (QUELLE / "aufnehmen.py").read_text("utf-8"), re.M)
    texte = (QUELLE / "frontend" / "teile" / "einstellungenspeichern.js").read_text("utf-8")
    assert grenze
    assert f"Höchstens {grenze[1]} einzelne Werte sind möglich." in texte
