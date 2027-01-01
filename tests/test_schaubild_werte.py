"""Werte im Schaubild: Lage und Größe aus der Darstellung, Wertleiste je Reihe, Füllstand im Bild."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

PANEL_JS = (
    Path(__file__).parent.parent
    / "custom_components"
    / "heatnexus"
    / "frontend"
    / "heatnexus-panel.js"
)
SKRIPT = Path(__file__).parent / "js" / "schaubild-werte.mjs"


@pytest.fixture(scope="module")
def werte() -> dict:
    lauf = subprocess.run(
        ["node", str(SKRIPT), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_unter_dem_bild_steht_jede_zahl_in_der_spalte_ihres_anlagenteils(werte):
    """Zwei Reihen zu 4 und 3 Teilen; jede Zahl trägt ihren Namen."""
    assert werte["unter_leisten"] == [
        [["Vorratsbehälter63\u202f%"], [], [], ["Kessel71.5\u202f°C"]],
        [[], [], ["COP3.6"]],
    ]
    assert werte["unter_marken"] == []


def test_mit_wertleiste_waechst_das_fenster(werte):
    assert werte["unter_hoehe"] == ["", ""]


def test_im_bild_gibt_es_keine_wertleiste(werte):
    assert werte["bild_leisten"] == [None, None]
    assert "COP 3.6" in werte["bild_marken"]
    # Am Behälter steht im Bild nur die Zahl, ohne das Wort „Vorratsbehälter“.
    assert "63\u202f%" in werte["bild_marken"]
    assert not any("Vorratsbehälter" in marke for marke in werte["bild_marken"])


def test_im_bild_steht_jede_zahl_nur_in_ihrer_reihe(werte):
    """Die Zahlen liegen ungeschnitten über der Zeichnung und zeigen sich nur einmal."""
    assert werte["bild_je_reihe"] == [["71.5\u202f°C", "63\u202f%"], ["COP 3.6"]]


def test_automatisch_folgt_der_tatsaechlichen_breite(werte):
    """Beim Verkleinern zählt die Breite eines Teils, nicht die gewählte Größe."""
    assert werte["auto_schmal"] == 1
    assert werte["auto_schmal_leiste"] is True
    assert werte["auto_breit_leiste"] is False


def test_der_befuellgrad_bleibt_bei_null_prozent_weg(werte):
    assert werte["lager_null"] == ["71.5\u202f°C", "COP 3.6"]


def test_der_behaelter_zeigt_seine_stufe_mit_koernung_und_umriss(werte):
    assert werte["behaelter"] == ["voll", False, ["koerner", "umriss"]]


def test_die_groesse_der_werte_setzt_das_schriftmass(werte):
    """„Mittel“ ist das bisherige Maß und gilt ohne Wahl."""
    assert werte["schrift"] == [1, 1.25, 1.5, 1.25]


def test_der_befuellgrad_fuellt_den_behaelter_sonst_gilt_die_feste_hoehe(werte):
    assert werte["lagerfuellung"] == [
        ["anteil", False, "37%"],
        ["anteil", False, "33.85%"],
        ["anteil", False, "33.85%"],
    ]


def test_der_luefter_laeuft_an_der_leistung_oder_an_der_waermelieferung(werte):
    """Eine fremde Wärmepumpe meldet keine Leistung; ihr Lüfter folgt der Wärmelieferung."""
    assert werte["luefter"] == [[True, True], [False, False]]


def test_der_puffer_zeigt_ohne_wahl_zwei_zahlen(werte):
    assert werte["puffer_zwei"]["marken"] == ["60.5\u202f°C", "46.6\u202f°C"]
    assert werte["puffer_zwei"]["wort"] == "50%"


def test_mit_drei_pufferwerten_rueckt_das_wort_nach_oben(werte):
    assert werte["puffer_drei"]["marken"] == ["60.5\u202f°C", "46.6\u202f°C", "50.7\u202f°C"]
    assert werte["puffer_drei"]["wort"] == "30%"


def test_der_tooltip_nennt_mitte_und_beladegrad(werte):
    assert werte["puffer_zwei"]["titel"] == (
        "Puffer: oben 60.5\u202f°C, Mitte 50.7\u202f°C, unten 46.6\u202f°C, Beladegrad 38\u202f%"
    )


def test_ohne_beladegrad_bleibt_der_tooltip_bei_den_fuehlern(werte):
    assert werte["puffer_ohne_beladegrad"]["titel"] == (
        "Puffer: oben 60.5\u202f°C, Mitte 50.7\u202f°C, unten 46.6\u202f°C"
    )


def test_eine_flaeche_ueber_dem_bild_traegt_den_tooltip(werte):
    ziel = werte["puffer_zwei"]["ziel"]
    assert ziel["titel"] == werte["puffer_zwei"]["titel"]
    assert ziel["nachBild"] is True


def test_ein_klick_auf_den_puffer_oeffnet_den_beladegrad(werte):
    assert werte["puffer_zwei"]["ziel"]["klickbar"] is True
    assert werte["puffer_zwei"]["ziel"]["geoeffnet"] == "sensor.bg"


def test_an_einer_quelle_traegt_die_temperatur_vorlauf_und_ruecklauf_im_tooltip(werte):
    """Am Handy bleibt nur die erste Marke sichtbar; ihr Tooltip nennt alle Werte der Quelle."""
    haupt, vorlauf, ruecklauf = werte["quelle"]
    assert haupt["klassen"] == ["quelle-haupt"]
    assert haupt["titel"] == "Kollektor 6.0\u202f°C, Vorlauf 35.7\u202f°C, Rücklauf 30.5\u202f°C"
    assert [vorlauf["klassen"], ruecklauf["klassen"]] == [["quelle-neben"], ["quelle-neben"]]
    assert [vorlauf["titel"], ruecklauf["titel"]] == ["", ""]


def test_fehlt_der_ersten_marke_der_wert_zeigt_die_quelle_die_naechste(werte):
    """Am Handy steht sonst an der Quelle gar keine Zahl."""
    temperatur, vorlauf, ruecklauf = werte["quelle_ohne_temperatur"]
    assert temperatur["klassen"] == ["quelle-neben"]
    assert vorlauf["klassen"] == ["quelle-haupt"]
    assert vorlauf["titel"] == "Vorlauf 35.7\u202f°C, Rücklauf 30.5\u202f°C"
    assert [ruecklauf["klassen"], ruecklauf["titel"]] == [["quelle-neben"], ""]


def test_marken_ohne_quelle_bleiben_ohne_tooltip(werte):
    assert werte["puffer_zwei"]["marken"] == ["60.5\u202f°C", "46.6\u202f°C"]
    assert "quelle" not in json.dumps(werte["bild_marken"])


def test_die_raumtemperatur_kommt_vom_thermostat(werte):
    """Ohne Entität für `0/1` zeigt das Schaubild das Attribut des Thermostats, ohne Fühler nichts."""
    assert werte["raum_bild"] == ["Raum 21.5\u202f°C"]
    assert werte["raum_leiste"] == [[[], ["Raum21.5\u202f°C"]]]
    assert werte["raum_ohne_fuehler"] == []


def test_die_raumtemperatur_steht_wie_ein_fuehler(werte):
    """Einheit des Systems, Stellen wie der Thermostat, Zahlenformat der Panelsprache."""
    assert werte["raum_von_ha"] == ["Raum 21.0\u202f°C"]
    assert werte["raum_fahrenheit"] == ["Raum 70\u202f°F"]
    assert werte["raum_panelsprache"] == ["Raum 21,5\u202f°C"]


def test_jeder_vorratsbehaelter_hat_eine_eigene_kennung(werte):
    """Jede Beschneidung verweist auf die Kennung im eigenen Bild."""
    (koerner, verweis), (umriss, verweis_umriss) = werte["vorrat_kennungen"]
    assert koerner == verweis
    assert umriss == verweis_umriss
    assert koerner != umriss


def test_ein_vorleser_erfaehrt_wozu_eine_zahl_gehoert(werte):
    assert werte["bild_marken"][0] == "71.5\u202f°C"
    assert werte["bild_namen"][0] == "Kessel 71.5\u202f°C"
    assert "Vorratsbehälter 63\u202f%" in werte["bild_namen"]
    assert len(werte["bild_namen"]) == len(werte["bild_marken"])


def test_zeichnungen_ohne_aussage_bleiben_dem_vorleser_verborgen(werte):
    assert werte["behaelter_verborgen"] == ["true", "true"]
    assert werte["laufrad_verborgen"] == "true"


def test_die_uebergabe_folgt_der_drehzahl_und_die_lampe_der_anforderung(werte):
    """Steht die Pumpe, gibt das Modul keine Wärme ab, auch wenn es sie anfordert."""
    uebergabe = werte["uebergabe"]
    assert uebergabe["foerdert"]["mit"] == [True, "ZSP – gibt Wärme ab, 55\u202f°C"]
    assert uebergabe["steht"]["mit"] == [False, "ZSP – keine Übergabe"]
    assert uebergabe["nachlauf"]["mit"] == [True, "ZSP – Pumpe läuft"]
    assert uebergabe["ohne_wert"]["mit"] == [False, "ZSP – kein Wert"]
    assert [uebergabe[lage]["lampe"] for lage in ("foerdert", "steht", "nachlauf")] == [
        True,
        True,
        False,
    ]


def test_ohne_drehzahl_folgt_die_uebergabe_der_anforderung(werte):
    assert werte["uebergabe"]["steht"]["ohne"] == [True, "ZSP – gibt Wärme ab, 55\u202f°C"]
    assert werte["uebergabe"]["nachlauf"]["ohne"] == [False, "ZSP – keine Übergabe"]


def test_eine_pumpe_ohne_wert_steht_ohne_es_zu_behaupten(werte):
    assert werte["ladung"] == {
        "an": [True, "Puffer – Pumpe läuft", "lädt", "Puffer – lädt"],
        "aus": [False, "Puffer – Pumpe steht", "", "Puffer – keine Förderung"],
        "ohne_wert": [False, "Puffer – kein Wert", "", "Puffer – kein Wert"],
    }
