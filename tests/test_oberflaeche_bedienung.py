"""Bedienen in der Übersicht: Rückfragen, Grenzen, Sperren und Vorlesenamen."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

ORDNER = Path(__file__).parent
PANEL_JS = ORDNER.parent / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="braucht Node")


@pytest.fixture(scope="module")
def lauf() -> dict:
    ablauf = subprocess.run(
        ["node", str(ORDNER / "js" / "uebersicht-bedienung.mjs"), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert ablauf.returncode == 0, ablauf.stderr or ablauf.stdout
    return json.loads(ablauf.stdout)


def test_ein_auswahlfeld_mit_frage_schreibt_erst_nach_bestaetigung(lauf):
    ab, ja = lauf["auswahl"]["abgebrochen"], lauf["auswahl"]["bestaetigt"]
    assert (ab["gerufen"], ab["wert"], ab["text"]) == (0, "Holz", "Holz")
    assert (ja["vorher"], ja["gerufen"], ja["text"]) == (0, 1, "Hackgut feucht")
    assert lauf["auswahl"]["dienst"][2]["option"] == "Hackgut feucht"


def test_eine_zahl_ausserhalb_der_grenzen_bleibt_im_fenster(lauf):
    grenze = "Ladetemperatur: Bitte einen Wert von 10 bis 75\u202f°C eingeben."
    hoch, leer = lauf["grenze"]["zuHoch"], lauf["grenze"]["leer"]
    assert (hoch["hinweise"], hoch["wert"], hoch["gerufen"]) == ([grenze], "999", 0)
    assert (leer["nachEingabe"], leer["hinweise"], leer["gerufen"]) == (0, [grenze], 0)


def test_eine_ladetemperatur_unter_dem_istwert_startet_nichts(lauf):
    kalt, gut = lauf["grenze"]["zuKalt"], lauf["grenze"]["gut"]
    assert kalt["hinweise"] == ["schon 63\u202f°C, lädt erst unter 35\u202f°C"]
    assert kalt["gerufen"] == 0
    assert gut["gerufen"] >= 2


def test_die_sperre_der_taste_endet_ohne_neuen_zustand(lauf):
    """Ein eigener Zeitgeber zeichnet die Taste neu, sobald die Sperre um ist."""
    assert lauf["sperre"] == {"wartet": True, "neuGezeichnet": True}


def test_eine_laufende_einmalladung_hebt_die_sperre_auf(lauf):
    assert lauf["sperrzeile"] == {"ruht": "Warmwasser gesperrt", "laedt": "Lädt jetzt"}


def test_ein_wartender_sollwert_ueberdauert_die_seite(lauf):
    verlassen = lauf["verlassen"]
    assert verlassen["vorher"] == 0 and verlassen["gerufen"] == []
    assert verlassen["anfragen"] == [
        {
            "pfad": "/api/services/climate/set_temperature",
            "keepalive": True,
            "body": {"entity_id": "climate.hk", "temperature": 21.5},
        }
    ]


def test_die_ordnungstasten_nennen_ihren_eintrag(lauf):
    assert lauf["namen"] == [
        "Nach vorn: Vorlauf",
        "Nach hinten: Vorlauf",
        "Entfernen: Vorlauf",
        "Wert hinzufügen: Im Blick",
    ]


def test_weitere_werte_stehen_offen_wenn_sonst_nichts_da_ist(lauf):
    assert lauf["weitere"] == {"allein": True, "daneben": False}


def test_das_eingabefenster_nennt_das_fehlerhafte_feld(lauf):
    eingabe = lauf["eingabe"]
    assert eingabe["gemeldet"] == "„Menge“ fehlt oder ist ungültig."
    assert eingabe["danach"] is True and eingabe["gerufen"] == 0


def test_grosse_mengen_tragen_tausenderpunkte(lauf):
    assert (lauf["eingabe"]["menge"], lauf["eingabe"]["klein"]) == (
        "1.234.567\u202ft",
        "3,50\u202ft",
    )
