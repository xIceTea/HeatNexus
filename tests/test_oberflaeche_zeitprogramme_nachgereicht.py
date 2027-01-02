"""Schaltzeiten, die erst nach dem Öffnen des Reiters eintreffen, in Node gegen die DOM-Attrappe."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

KOMPONENTE = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus"
LAUF = Path(__file__).parent / "js" / "zeitprogramme-nachgereicht.mjs"


@pytest.fixture(scope="module")
def befund() -> dict:
    lauf = subprocess.run(
        ["node", str(LAUF), str(KOMPONENTE / "frontend")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_ohne_schaltzeiten_steht_dass_sie_noch_fehlen(befund):
    assert befund["ohne"] == {"karten": 0, "leer": True, "keine": False, "bauten": 0}


def test_die_karten_erscheinen_sobald_die_schaltzeiten_da_sind(befund):
    assert (befund["eines"]["karten"], befund["eines"]["leer"]) == (1, False)
    assert befund["beide"]["karten"] == 2


def test_der_reiter_entsteht_je_ankunft_nur_einmal_neu(befund):
    assert [befund[lage]["bauten"] for lage in ("eines", "beide", "danach")] == [1, 2, 2]
