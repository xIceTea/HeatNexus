"""Erste Antwort auf eine neue Idee: Sprache des Beitrags und genannte Baureihe."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_PFAD = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "empfang_idee.py"
_spec = importlib.util.spec_from_file_location("empfang_idee", _PFAD)
empfang = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(empfang)


def _beitrag(wunsch: str, anlage: str = "BioWIN 2 Touch mit MB6621") -> str:
    """Ein Beitrag in der Form, die die Vorlage `ideas.yml` erzeugt."""
    return (
        f"### Was fehlt dir?\n\n{wunsch}\n\n"
        f"### Welche Anlage hast du?\n\n{anlage}\n\n"
        "### Weißt du, welcher Wert dahintersteckt?\n\n_No response_\n\n"
        "### Kurz nachgesehen\n\n- [X] Ich habe geschaut, ob es das im Panel schon gibt."
    )


def test_englischer_beitrag_bekommt_englische_antwort_mit_baureihe():
    text = _beitrag(
        "FireWin connected to an MES Infinity and InfoWIN Touch is not shown as a source "
        "in HeatNexus.",
        "FireWIN with MES Infinity and InfoWIN Touch",
    )
    antwort = empfang.antwort("[Wunsch]  Adding FireWIN as additonal device", text)
    assert antwort.startswith("Thanks for the suggestion.")
    assert "detects your FireWIN correctly" in antwort
    assert "Download diagnostics" in antwort


def test_deutscher_beitrag_ohne_baureihe_bekommt_allgemeine_antwort():
    text = _beitrag("Ich hätte gern den Pelletsverbrauch pro Tag als eigenen Wert im Panel.")
    antwort = empfang.antwort("[Wunsch] Pelletsverbrauch je Tag", text)
    assert antwort.startswith("Danke für den Vorschlag. Ich schaue ihn mir an")
    assert "Diagnose herunterladen" in antwort


def test_baureihe_im_feld_anlage_zaehlt_nicht_als_wunsch():
    antwort = empfang.antwort("[Wunsch] Zeitprogramme", _beitrag("Mehr Zeitfenster je Tag."))
    assert "BioWIN" not in antwort


def test_niederlaendischer_beitrag_bekommt_niederlaendische_antwort():
    text = _beitrag("Ik zou graag de buffertemperatuur van mijn LogWIN en de AeroWIN zien.")
    antwort = empfang.antwort("[Wunsch] Buffer", text)
    assert antwort.startswith("Bedankt voor het voorstel.")
    assert "LogWIN en AeroWIN" in antwort


def test_beitrag_ohne_erkennbare_woerter_bekommt_englisch():
    assert empfang.sprache("FireWIN 1407 MES") == "en"
