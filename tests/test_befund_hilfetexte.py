"""Hilfetexte und Schwellen der Auswertung im Panel stimmen mit Rechnung und Herstellerangaben überein."""

from __future__ import annotations

from pathlib import Path
import re

import pytest

from .conftest import load_standalone

TEILE = Path(__file__).parents[1] / "custom_components" / "heatnexus" / "frontend" / "teile"


@pytest.fixture(scope="module")
def befund_js() -> str:
    return (TEILE / "befund.js").read_text(encoding="utf-8")


def _hilfe(text: str, art: str) -> str:
    hilfe = text[text.index("const HILFE = {") :]
    treffer = re.search(rf"\n  {art}:\s*\n?\s*\"([^\"]+)\"", hilfe)
    assert treffer, art
    return treffer.group(1)


def test_nachtschwelle_der_kachel_gleich_der_des_servers():
    load_standalone("befund")
    heizkreis = load_standalone("befund.heizkreis")
    kachel = (TEILE / "befundkachel.js").read_text(encoding="utf-8")
    wert = re.search(r"export const NACHT_HINWEIS_K = ([\d.]+);", kachel)
    assert wert and float(wert.group(1)) == heizkreis.NACHT_HINWEIS_K
    assert "Math.abs(wert) > 0.5" not in kachel


def test_laufzeit_nennt_die_minimale_laufzeit_des_herstellers(befund_js):
    """`20/28` Minimale Laufzeit, ab Werk 60 min: eine Herstellerangabe gibt es."""
    text = _hilfe(befund_js, "laufzeit")
    assert "Herstellerangabe" not in text
    assert "Minimale Laufzeit" in text and "60 Minuten" in text


def test_hilfetexte_bleiben_kurz(befund_js):
    """Der Rechenweg steht in der Doku; hinter dem Fragezeichen höchstens 45 Wörter."""
    hilfen = re.findall(r"HILFE_\w+ =\s*\"([^\"]+)\"", befund_js)
    hilfen += re.findall(
        r"\n  \w+:\s*\n?\s*\"([^\"]+)\"", befund_js[befund_js.index("const HILFE = {") :]
    )
    assert len(hilfen) > 10
    assert [h[:50] for h in hilfen if len(h.replace("\\u202f", " ").split()) > 45] == []


def test_waermespeicher_ist_eine_gemessene_auskuehlzeit(befund_js):
    text = _hilfe(befund_js, "waermespeicher")
    assert text.startswith("Die Zahl ist die gemessene Auskühlzeit")


def test_brennstoff_nennt_beide_fuellraeume_des_logwin(befund_js):
    """Die Steuerung unterscheidet LogWIN Klassik und Premium nicht; der Text gilt für beide."""
    text = re.search(r"const HILFE_BRENNSTOFF =\s*\"([^\"]+)\"", befund_js).group(1)
    assert "LogWIN Klassik fasst 37\\u202fkg" in text
    doku = Path(__file__).parents[1] / "docs" / "_includes" / "OBERFLAECHE.md"
    assert "80 % Wirkungsgrad" in " ".join(doku.read_text(encoding="utf-8").split())
