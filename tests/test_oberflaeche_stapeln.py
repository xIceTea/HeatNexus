"""Die Übersicht stapelt kurze Karten; Reihenfolge und gespeicherte Anordnung bleiben."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

WURZEL = Path(__file__).resolve().parents[1]
FRONTEND = WURZEL / "custom_components" / "heatnexus" / "frontend"
LUECKE = 16

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")


@pytest.fixture(scope="module")
def lauf() -> dict:
    ausgabe = subprocess.run(
        [
            "node",
            str(WURZEL / "tests" / "js" / "uebersicht-stapeln.mjs"),
            (FRONTEND / "ordnung.js").as_uri(),
            (FRONTEND / "teile" / "anordnen.js").as_uri(),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert ausgabe.returncode == 0, ausgabe.stderr
    return json.loads(ausgabe.stdout)


def _je_karte(lage: dict) -> dict:
    return {platz["id"]: platz for platz in lage["plaetze"]}


def test_kurze_karten_stehen_uebereinander(lauf):
    plaetze = _je_karte(lauf["stapel"])
    assert plaetze["blick"]["spalte"] == plaetze["kreise"]["spalte"] == 3
    assert plaetze["blick"]["oben"] == 0
    assert plaetze["kreise"]["oben"] == plaetze["blick"]["hoehe"] + LUECKE


def test_die_unterkante_einer_reihe_ist_gerade(lauf):
    plaetze = _je_karte(lauf["stapel"])
    unten = {k: plaetze[k]["oben"] + plaetze[k]["hoehe"] for k in ("bild", "status", "kreise")}
    assert set(unten.values()) == {500}


def test_zugeklappte_karten_am_ende_bilden_die_letzte_reihe(lauf):
    meldung = _je_karte(lauf["stapel"])["meldung"]
    assert meldung == {"id": "meldung", "spalte": 0, "breite": 4, "oben": 500 + LUECKE, "hoehe": 50}
    assert lauf["stapel"]["hoehe"] == 500 + LUECKE + 50


@pytest.mark.parametrize("fall", ["voll", "mindestbreite", "stapel", "breitenabhaengig"])
def test_jede_reihe_fuellt_die_volle_breite(lauf, fall):
    spalten = 4 if fall == "stapel" else 3
    oben = [platz for platz in lauf[fall]["plaetze"] if platz["oben"] == 0]
    assert sum(platz["breite"] for platz in oben) == spalten


def test_die_gespeicherte_breite_ist_mindestbreite(lauf):
    plaetze = _je_karte(lauf["mindestbreite"])
    assert [plaetze[k]["breite"] for k in "abc"] == [2, 1, 3]
    assert _je_karte(lauf["zuBreit"])["a"]["breite"] == 2


def test_die_hoehe_gilt_fuer_die_endgueltige_breite(lauf):
    plaetze = _je_karte(lauf["breitenabhaengig"])
    assert plaetze["a"]["breite"] == 2
    assert lauf["breitenabhaengig"]["hoehe"] == 200


def test_spaltenzahl_frei_und_gewaehlt(lauf):
    assert lauf["wahlFrei"] in range(3, 6)
    assert lauf["wahlFest"] == 4
    assert lauf["leer"] == {"plaetze": [], "hoehe": 0, "leer": 0}


def test_eine_lange_karte_steht_unter_der_kurzen_statt_in_einer_leeren_reihe(lauf):
    assert lauf["ueberhang"]["hoehe"] == 100 + LUECKE + 700


def test_reihenfolge_im_dokument_ist_die_gespeicherte(lauf):
    assert lauf["gestapelt"] is True
    assert lauf["dom"] == ["kreise", "bild", "status", "blick"]
    assert lauf["breiten"] == ["1", "2", "2", "1"]


@pytest.mark.parametrize(
    "fall", ["nurUebersicht", "imAnordnen", "ohneWaechter", "hoeheNull", "handy"]
)
def test_sonst_bleibt_das_raster(lauf, fall):
    assert lauf[fall] is False


def test_messen_und_setzen_ergeben_keine_schleife(lauf):
    assert lauf["gebuendelt"] == 1
    assert lauf["ohneAenderung"] == 0
    assert lauf["nachWachsen"] == 1
    assert lauf["neueLage"] is True
    assert lauf["nachVerschwinden"] == 2
    assert lauf["gebremst"] <= 6
    assert lauf["abgemeldet"] is True
