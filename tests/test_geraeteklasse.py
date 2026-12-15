"""Modellbezeichnung je Geräteklasse.

Die Geräteklasse steht in der `programId` eines Knotens (Stellen 6 bis 10).
Unter demselben Funktionstyp melden sich verschiedene Kessel; die Klasse
trennt sie, wo der Funktionstyp allein das Gerät nicht benennt.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from .conftest import load_standalone

KOMPONENTE = Path(__file__).parent.parent / "custom_components" / "heatnexus"


@pytest.fixture(scope="module")
def geraete():
    return load_standalone("geraete")


@pytest.mark.parametrize(
    ("program_id", "klasse"),
    [
        ("90010020090a0501", "2009"),
        ("9001001D010A0506", "1d01"),
        (None, None),
        ("", None),
        ("900100", None),
        ("9001xyz9090a0501", None),
    ],
)
def test_die_klasse_steht_in_der_program_id(geraete, program_id, klasse):
    assert geraete.geraeteklasse(program_id) == klasse


def test_der_logwin_heisst_nach_seiner_klasse(geraete):
    assert geraete.modell(10, "2009") == "LogWIN Holzvergaserkessel"


@pytest.mark.parametrize(
    ("fct_type", "klasse", "modell"),
    [
        (9, "1415", "BioWIN 2 Pelletskessel"),
        (7, "1416", "AeroWIN Wärmepumpe"),
        (7, "1417", "AeroWIN EVO Wärmepumpe"),
        (27, "2016", "AeroWIN Deluxe Wärmepumpe"),
        (10, "1409", "LogWIN Holzvergaserkessel"),
        (14, "1417", "Heizkreis (AeroWIN EVO)"),
        (2, "1417", "Warmwasser (AeroWIN EVO)"),
        (14, "2101", "Heizkreis (Infinity PLUS)"),
        (14, "2102", "Heizkreis (Infinity PLUS)"),
    ],
)
def test_baureihen_heissen_nach_ihrer_klasse(geraete, fct_type, klasse, modell):
    assert geraete.modell(fct_type, klasse) == modell


@pytest.mark.parametrize(
    ("klasse", "modell"),
    [
        ("1403", "BioWIN Pelletskessel"),
        ("1404", "SilvaWIN Holzvergaserkessel"),
        ("1407", "FireWIN Pelletskessel"),
        ("140a", "VarioWIN Pelletskessel"),
        ("140b", "BioWIN XL Pelletskessel"),
        ("140c", "BioWIN 2 Pelletskessel"),
        ("1203", "JetWIN Ölkessel"),
        ("1409", "LogWIN Holzvergaserkessel"),
    ],
)
def test_ein_kessel_mit_nur_netzwerkvariablen_heisst_nach_seiner_klasse(geraete, klasse, modell):
    """Kessel der LON-Zeit melden keinen Funktionstyp, nur ihren LON-Adressraum."""
    assert geraete.modell(-1, klasse) == modell
    assert geraete.KESSELART_JE_KLASSE[klasse] in ("pellets", "scheitholz", "gas_oel")


@pytest.mark.parametrize(
    ("klasse", "modell"),
    [
        ("1404", "SilvaWIN Holzvergaserkessel"),
        ("1407", "FireWIN Pelletskessel"),
        ("1203", "JetWIN Ölkessel"),
    ],
)
def test_ein_lon_kessel_aus_dem_fingerabdruck_heisst_nach_seiner_klasse(geraete, klasse, modell):
    """Der Fingerabdruck gibt jedem LON-Kessel den Funktionstyp des BioWIN."""
    assert geraete.modell(9, klasse) == modell


def test_eine_fremde_funktion_am_lon_kessel_behaelt_ihr_modell(geraete):
    assert geraete.modell(7, "1403") == "Wärmepumpe"
    assert geraete.modell(2, "1407") == "Warmwasser"


def test_der_externe_waermeerzeuger_heisst_wie_beim_hersteller(geraete):
    assert geraete.modell(24) == "Externer Wärmeerzeuger"


@pytest.mark.parametrize(
    ("fct_type", "klasse", "erwartet"),
    [
        (-1, "1403", 9),
        (-1, "1404", 10),
        (-1, "1203", 6),
        (-1, "1d01", -1),
        (9, "1404", 9),
        (None, None, None),
    ],
)
def test_ein_lon_kessel_ordnet_sich_nach_seiner_brennstoffart_ein(
    geraete, fct_type, klasse, erwartet
):
    assert geraete.einordnung(fct_type, klasse) == erwartet


def test_jeder_lon_kessel_hat_eine_brennstoffart_mit_funktion(geraete):
    for klasse in geraete.LON_KESSEL:
        assert geraete.einordnung(-1, klasse) in geraete.STATUSZEILEN, klasse


def test_eine_waermepumpe_im_biowin_2_bleibt_waermepumpe(geraete):
    assert geraete.modell(7, "1415") == "Wärmepumpe"


@pytest.mark.parametrize("klasse", [None, "", "1415"])
def test_ohne_eigene_klasse_bleibt_das_modell_des_funktionstyps(geraete, klasse):
    assert geraete.modell(10, klasse) == "Automatik-/Zusatzkessel"


def test_ein_unbekannter_funktionstyp_hat_kein_modell(geraete):
    assert geraete.modell(99, "2009") is None


def test_die_klasse_gilt_nur_fuer_ihren_funktionstyp(geraete):
    assert geraete.modell(9, "2009") == geraete.MODELLE[9]


def test_jede_kesselart_je_klasse_hat_eine_zeichnung(geraete):
    """Klassen klein geschrieben wie `geraeteklasse`, Arten aus der Auswahl am Gerät."""
    const = load_standalone("const")
    for klasse, art in geraete.KESSELART_JE_KLASSE.items():
        assert geraete.geraeteklasse(f"900100{klasse}0a0501") == klasse
        assert art in const.KESSELARTEN, (klasse, art)


# Geräteklassen, die Typenliste oder Schnittstellenbeschreibung des Herstellers einer Baureihe zuordnen.
TYPENLISTE = {"1409", "1416", "2016", "1403", "1404", "1407", "140a", "140b", "140c", "1203"}


def test_jede_klasse_mit_eigenem_modell_ist_beim_hersteller_belegt(geraete):
    """Belegt durch eine Ebenenliste des Herstellers oder seine Typenliste."""
    db = json.loads((KOMPONENTE / "device_db.json").read_text(encoding="utf-8"))
    for (fct_type, klasse), _modell in geraete.MODELLE_JE_KLASSE.items():
        ebenen = db["layers"].get(str(fct_type), {}).get("devices", [])
        assert klasse in ebenen or klasse in TYPENLISTE, (fct_type, klasse)
