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
# So viele Pixel darf die stehende Lage höher sein als eine frische, `STAPEL_WECHSEL` in ordnung.js.
WECHSEL = 120

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")


def _node(skript: str, *argumente: str) -> dict:
    ausgabe = subprocess.run(
        ["node", str(WURZEL / "tests" / "js" / skript), *argumente],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert ausgabe.returncode == 0, ausgabe.stderr
    return json.loads(ausgabe.stdout)


@pytest.fixture(scope="module")
def lauf() -> dict:
    ordnung, anordnen = FRONTEND / "ordnung.js", FRONTEND / "teile" / "anordnen.js"
    return _node("uebersicht-stapeln.mjs", ordnung.as_uri(), anordnen.as_uri())


@pytest.fixture(scope="module")
def betrieb() -> dict:
    return _node("uebersicht-stapeln-betrieb.mjs", (FRONTEND / "teile" / "anordnen.js").as_uri())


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


def test_auch_die_wartung_stapelt(lauf):
    assert lauf["wartung"] is True


def test_in_der_wartung_fuellen_zugeklappte_karten_die_luecken(lauf):
    plaetze = _je_karte(lauf["eingereiht"])
    assert plaetze["zaehler"]["spalte"] == plaetze["meldungen"]["spalte"]
    assert lauf["eingereiht"]["hoehe"] == 415


@pytest.mark.parametrize(
    "fall", ["andererReiter", "imAnordnen", "ohneWaechter", "hoeheNull", "handy"]
)
def test_sonst_bleibt_das_raster(lauf, fall):
    assert lauf[fall] is False


def test_messen_und_setzen_ergeben_keine_schleife(lauf):
    assert lauf["gebuendelt"] == 1
    assert lauf["ohneAenderung"] == 0
    assert lauf["nachWachsen"] == 1
    assert lauf["neueLage"] is True
    assert lauf["nachVerschwinden"] == 2
    assert lauf["abgemeldet"] is True


def test_nach_dem_ziehen_am_fenster_steht_die_lage_der_neuen_breite(betrieb):
    for fall in betrieb["ziehen"]:
        assert fall["steht"] <= fall["moeglich"]
        assert abs(fall["hoehe"] - fall["frisch"]) < WECHSEL
        # 40 Bilder dauern 640 ms; gerechnet wird höchstens alle 150 ms.
        assert fall["laeufe"] <= 6


def test_beim_messen_bleibt_die_hoehe_des_rasters_stehen(betrieb):
    assert betrieb["halt"] == {"ohneHalt": 0, "danach": ""}


def test_gerechnet_wird_mit_dem_inhalt_von_jetzt(betrieb):
    assert betrieb["veraltet"] == 0


def test_ein_neuaufbau_ergibt_immer_dieselbe_lage(betrieb):
    assert betrieb["nachLaden"] == 0
    assert betrieb["ladereihenfolge"] == 0


def test_eine_textzeile_mehr_stellt_nichts_um(betrieb):
    assert betrieb["zeile"] == 0


def test_alle_anlagen_haben_dieselbe_spaltenzahl(betrieb):
    assert betrieb["ungleich"] == 0


def test_beim_klappen_wechselt_keine_karte_den_platz(betrieb):
    assert betrieb["klappen"] == {"selbst": 0, "andere": 0, "danach": 0}
    assert betrieb["klappzeile"] == 0


def test_die_gemeinsame_karte_ist_zu_wenn_alle_eingebetteten_es_sind(betrieb):
    assert betrieb["gemeinsam"] == {"zu": True, "offen": False}


def test_eine_breite_karte_erfindet_keine_spalte(betrieb):
    assert betrieb["breiteKarte"] == 2


def test_mindestspalte_und_abstand_decken_sich_mit_dem_stil():
    stil = (FRONTEND / "stil" / "raster.js").read_text(encoding="utf-8")
    anordnen = (FRONTEND / "teile" / "anordnen.js").read_text(encoding="utf-8")
    assert "const RASTER_SPALTE = 320;" in anordnen
    assert "var(--raster-spalte, 320px)" in stil
    assert f"gap: {LUECKE}px;" in stil
