"""Die Themen im Reiter „Hilfe“: Kacheln, Einträge und der Sprung zur Karte."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
DURCHLAUF = WURZEL / "tests" / "js" / "hilfe-themen.mjs"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")


@pytest.fixture(scope="module")
def hilfe() -> dict:
    lauf = subprocess.run(
        ["node", str(DURCHLAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_nur_themen_die_die_anlage_hat(hilfe):
    assert hilfe["themen"] == ["Raumtemperatur", "Warmwasser", "Kessel", "Meldungen"]
    assert hilfe["raum"] == ["Vorübergehend ändern"]
    assert hilfe["leereAnlage"] == ["Meldungen"]


def test_nur_lesbare_anlage_hat_keine_eintraege_zum_verstellen(hilfe):
    assert hilfe["nurLesend"] == ["Kessel", "Meldungen"]
    assert hilfe["korrektur"]["themen"] == ["Raumtemperatur", "Kessel", "Meldungen"]
    assert hilfe["korrektur"]["wahl"] == ["Dauerhaft anpassen"]
    assert hilfe["nurLesendDaneben"]["karte"] == "a|heizkreis:a1"


def test_ein_eintrag_springt_zur_karte(hilfe):
    assert hilfe["sprung"] == {
        "reiter": "steuerung",
        "anlage": -1,
        "karte": "a|heizkreis:a1",
        "fenster": 0,
    }


def test_die_kartenkennung_stoert_die_diagramme_nicht(hilfe):
    assert hilfe["diagrammplaetze"] == 0


def test_betriebsphasen_oeffnet_die_erklaerung(hilfe):
    assert hilfe["phasen"]["reiter"] == "hilfe"
    assert hilfe["phasen"]["text"] == "Was der Kessel gerade tut."


def test_ein_und_ausschalten_zeigt_die_taste_und_schaltet_nicht(hilfe):
    assert hilfe["kessel"]["reiter"] == "uebersicht"
    assert hilfe["kessel"]["karte"] == "a|schnellzugriff"
    assert hilfe["kessel"]["dienste"] == 0


def test_duschen_fuehrt_zum_warmwasser(hilfe):
    assert hilfe["duschen"]["eintraege"] == [["Jetzt laden", "Warmwasser"]]
    assert hilfe["duschen"]["kacheln"] is False


def test_die_suche_findet_weiter_jeden_begriff(hilfe):
    assert hilfe["begriff"]["eintraege"] == []
    assert hilfe["begriff"]["begriffe"] == 1
    assert hilfe["nichts"]["leer"] is True
    assert hilfe["geleert"] == {"eintraege": [], "kacheln": True, "begriffe": 2, "leer": False}


def test_ein_ausgeblendetes_ziel_fuehrt_nicht_ins_leere(hilfe):
    """Ohne den Reiter „Steuerung“ bleibt die Taste an der Kachel der Übersicht; ohne Ziel fehlt das Thema."""
    assert "Raumtemperatur" not in hilfe["ohneSteuerung"]["themen"]
    assert hilfe["ohneSteuerung"]["laden"]["karte"] == "a|warmwasser"
    assert "Raumtemperatur" not in hilfe["ohneKreis"]


def test_zuruecksetzen_nur_mit_meldungsliste(hilfe):
    assert hilfe["meldungen"] == ["Meldungen ansehen", "Meldung zurücksetzen"]


@pytest.mark.parametrize("alle", ["getrennt", "zusammen"])
def test_unter_alle_waehlt_man_erst_den_heizkreis(hilfe, alle):
    stand = hilfe[f"alle_{alle}"]
    assert stand["orte"] == ["Haus · Kreis a1", "Nebenhaus · Kreis b1", "Nebenhaus · Kreis b2"]
    assert (stand["anlage"], stand["karte"]) == (1, "b|heizkreis:b2")


def test_die_wartung_erscheint_mit_der_auswertung(hilfe):
    assert "Wartung" not in hilfe["vorStand"]
    assert "Wartung" in hilfe["nachStand"]
    assert hilfe["asche"]["karte"] == "a|pflege"


def test_suchtreffer_ziehen_mit_der_auswertung_nach(hilfe):
    assert hilfe["ascheVorher"] == []
    assert hilfe["ascheNachher"] == 1


def test_der_sprung_zur_automatik_wartet_und_aendert_keine_wahl(hilfe):
    assert hilfe["automatik"] == {
        "vorher": None,
        "nachher": "a|automatik:k2",
        "stelle": "modus",
        "gespeichert": None,
    }


def test_ein_sprung_wartet_auf_nachladende_karten(hilfe):
    assert hilfe["spaeter"]["vorher"]["karte"] is None
    assert hilfe["spaeter"]["nachher"]["karte"] == "a|pflege"


def test_ein_alter_stand_laedt_erst_neu(hilfe):
    assert hilfe["alterStand"] == {
        "auswertung": [None, "a|pflege"],
        "auswertungFehler": [None, "a|pflege"],
        "automatikFehler": [None, "a|automatik:k1"],
    }


def test_ziele_gelten_fuer_die_ansicht_der_einzelnen_anlage(hilfe):
    assert hilfe["sicht"] == {"gesucht": ["a,0", "b,1"], "danach": -1}


def test_die_suche_uebersteht_einen_neuaufbau(hilfe):
    assert hilfe["neuaufbau"] == {"neu": ["Heizgrenze", 1], "danach": ""}
