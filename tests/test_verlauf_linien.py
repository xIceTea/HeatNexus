"""Die Linienwahl der Verlaufskarte: Chips, Suche, Standard, gemerkt über das Neuladen.

Gefahren wird in Node gegen die DOM-Attrappe (`js/verlauf-linien.mjs`); jedes
neue Element steht dort für eine frisch geladene Seite.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LINIEN = Path(__file__).parent / "js" / "verlauf-linien.mjs"

SPEICHER = "heatnexus.verlauf_linien"
VORAUSWAHL = ["sensor.kessel", "sensor.puffer_oben"]


@pytest.fixture(scope="module")
def linien() -> dict:
    lauf = subprocess.run(
        ["node", str(LINIEN), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_die_legende_bekommt_die_kurzen_titel(linien):
    """Der volle Name beginnt mit Anlage und Gerät; am Handy blieb vom Wert nur „…“."""
    assert linien["namen"]["sensor.puffer_oben"] == "Puffer oben"


def test_ohne_gemerkte_wahl_gilt_die_vorauswahl(linien):
    assert linien["ohneWahl"] == {
        "linien": VORAUSWAHL,
        "chips": VORAUSWAHL,
        "standardVersteckt": True,
    }


def test_die_suche_trifft_titel_und_kennung_ohne_gewaehltes(linien):
    assert linien["suche"] == {
        "puffer": ["sensor.puffer_mitte"],
        "kennung": ["sensor.aussen"],
        "nichts": ["leer"],
    }


def test_ohne_suchbegriff_klappt_die_liste_alle_freien_linien_auf(linien):
    frei = ["sensor.puffer_mitte", "sensor.aussen"]
    assert linien["aufklappen"] == {
        "zuBeginn": False,
        "perKlick": frei,
        "zweiterDruck": False,
        "perTaste": frei,
        "perPfeil": frei,
    }


def test_escape_schliesst_die_vorschlaege(linien):
    assert linien["escape"] == {"vorher": True, "nachher": True}


def test_pfeil_und_enter_fuegen_den_markierten_vorschlag_hinzu(linien):
    enter = linien["enter"]
    assert enter["treffer"] == ["sensor.puffer_mitte", "sensor.aussen"]
    assert enter["chips"] == enter["linien"] == [*VORAUSWAHL, "sensor.aussen"]
    assert enter["feldLeer"] and enter["listeZu"]
    assert enter["standardVersteckt"] is False
    assert enter["geschrieben"] == {
        "key": SPEICHER,
        "value": {"Anlage A|48": [*VORAUSWAHL, "sensor.aussen"]},
    }


def test_das_kreuz_entfernt_eine_linie(linien):
    gewaehlt = ["sensor.puffer_oben", "sensor.aussen"]
    assert linien["entfernt"] == {
        "chips": gewaehlt,
        "geschrieben": {"key": SPEICHER, "value": {"Anlage A|48": gewaehlt}},
    }


def test_standard_stellt_die_vorauswahl_her_und_vergisst_die_wahl(linien):
    assert linien["standard"] == {
        "chips": VORAUSWAHL,
        "versteckt": True,
        "geschrieben": {"key": SPEICHER, "value": {}},
    }


def test_die_gemerkte_wahl_kommt_ohne_verschwundene_entitaeten_zurueck(linien):
    assert linien["gemerkt"] == ["sensor.kessel", "sensor.puffer_mitte"]


def test_die_wahl_gilt_nur_fuer_ihren_zeitraum(linien):
    assert linien["andererZeitraum"] == VORAUSWAHL


def test_ohne_verbliebene_linie_gilt_wieder_die_vorauswahl(linien):
    assert linien["verwaist"] == VORAUSWAHL


def test_eine_leere_wahl_bleibt_leer(linien):
    assert linien["abgewaehlt"] == {"linien": [], "hinweis": True}


def test_ohne_nutzerdaten_haelt_der_browser_die_wahl(linien):
    assert linien["imBrowser"] == {"Anlage A|48": ["sensor.puffer_mitte"]}
    assert linien["ausBrowser"] == ["sensor.puffer_mitte"]


def test_ein_vorleser_erfaehrt_den_markierten_vorschlag(linien):
    vorleser = linien["vorleser"]
    assert vorleser["steuertListe"] and vorleser["listeBenannt"]
    assert vorleser["eigeneKennung"], "Zwei Verlaufskarten auf einer Seite teilen sich eine Kennung"
    zeile = {"rolle": "option", "gewaehlt": "true"}
    assert vorleser["beimOeffnen"] == {"eintrag": "sensor.puffer_mitte", **zeile}
    assert vorleser["nachPfeil"] == {"eintrag": "sensor.aussen", **zeile}
    assert vorleser["ohneTreffer"] == {"eintrag": "leer", "rolle": "option", "gewaehlt": "false"}
    assert vorleser["geschlossen"] is None


def test_der_markierte_vorschlag_rollt_ins_bild(linien):
    assert linien["vorleser"]["gerollt"] == ["sensor.aussen"]


def test_nach_dem_entfernen_mit_der_tastatur_bleibt_der_fokus_in_der_karte(linien):
    assert linien["fokus"] == {
        "erstes": "sensor.puffer_oben",
        "letztes": "suche",
        "standard": "suche",
        "maus": None,
    }


def test_gleiche_titel_nennen_den_anlagenteil(linien):
    assert linien["anlagenteil"] == {
        "chip": "Vorlauftemperatur Ist · Bad",
        "entfernen": "Vorlauftemperatur Ist · Bad entfernen",
        "suche": ["sensor.vorlauf_2"],
    }
