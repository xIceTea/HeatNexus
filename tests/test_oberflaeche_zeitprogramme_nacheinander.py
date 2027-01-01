"""Zwei Zeilen eines Zeitprogramms kurz nacheinander speichern, in Node gegen die DOM-Attrappe."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

KOMPONENTE = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus"
LAUF = Path(__file__).parent / "js" / "zeitprogramme-nacheinander.mjs"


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


def test_waehrend_des_schreibens_geht_kein_zweites_programm_hinaus(befund):
    assert befund["aufrufeWaehrendDesSchreibens"] == 1
    assert befund["werktagZuletzt"] == 22


def test_ohne_ruecklesen_wartet_das_naechste_speichern(befund):
    assert befund["unbestaetigt"] is True


def test_der_schutz_ueberlebt_einen_neuaufbau(befund):
    assert befund["nachNeuaufbau"] is True


def test_der_entwurf_bleibt_mit_einer_meldung_offen(befund):
    assert befund["editorBleibtOffen"] is True
    assert befund["entwurfBleibt"] == "23"
    assert "wird noch übertragen" in befund["meldung"]


def test_nach_der_antwort_traegt_das_zweite_speichern_beide_aenderungen(befund):
    assert befund["aufrufeDanach"] == 2
    assert befund["danach"] == [22, 23]


def test_eingaben_an_anderen_tagen_ueberstehen_das_eigene_speichern(befund):
    assert befund["entwurfNachEigenem"] == "23"


def test_nach_einer_ablehnung_steht_der_editor_mit_den_eingaben_wieder_da(befund):
    assert befund["geschlossenBisZurAntwort"] is True
    assert befund["nachAblehnung"] == "23"
    assert befund["ablehnung"] == "Die Steuerung hat die Eingabe nicht angenommen."


def test_ohne_antwort_steht_der_dialog_des_ganzen_programms_wieder_mit_den_eingaben_da(befund):
    assert befund["dialogZuBisZurAntwort"] is True
    assert befund["dialogWieder"] == "24"
    assert befund["dialogHinweis"].startswith("Die Steuerung hat nicht geantwortet.")


def test_ein_gescheitertes_speichern_oeffnet_auf_einer_anderen_seite_kein_fenster(befund):
    assert befund["dialogNachVerlassen"] is False
