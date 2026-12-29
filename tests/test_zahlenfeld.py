"""Das Zahlenfeld der Steuerung, in Node ohne Browser und ohne Anlage gefahren."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest

WURZEL = Path(__file__).resolve().parent.parent
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "zahlenfeld.mjs"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


@pytest.fixture(scope="module")
def feld() -> dict:
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_ein_leeres_feld_sendet_nichts(feld):
    """`Number("")` ist 0; ein geleertes Feld darf den Wert der Anlage nicht verstellen."""
    assert feld["leer_gesendet"] == []


def test_ein_leer_verlassenes_feld_zeigt_wieder_den_wert_der_anlage(feld):
    assert feld["leer_verlassen"] == [0, "1.5"]


def test_nach_einer_ablehnung_steht_der_wert_der_anlage_da(feld):
    assert feld["abgelehnt"] == [[90], "55"]


def test_die_eingabe_bleibt_beim_tippen_und_bis_zur_bestaetigung_stehen(feld):
    assert feld["beim_tippen"] == "60"
    assert feld["angenommen"] == [[60], "60"]


def test_die_tasten_zaehlen_im_leeren_feld_vom_wert_der_anlage_weiter(feld):
    assert (feld["leer_erhoeht"], feld["leer_erhoeht_gesendet"]) == ("56", [56])


def test_ohne_wert_der_anlage_senden_die_tasten_nichts(feld):
    assert feld["ohne_wert"][0] == []


def test_plus_an_einer_ungelesenen_heizgrenze_laesst_das_feld_leer(feld):
    """Sonst schriebe das Speichern den kleinsten zulässigen Wert an die Anlage."""
    assert feld["grenze_ohne_wert"] == ""


def test_eine_gesendete_eingabe_geht_beim_verlassen_des_felds_nicht_noch_einmal(feld):
    assert feld["einmal_gesendet"] == [15]


def test_eine_wartende_eingabe_geht_beim_verlassen_des_panels_noch_hinaus(feld):
    assert feld["beim_verlassen"] == [11]


def test_ein_ueberholter_auftrag_wartet_nicht_auf_seine_bestaetigung(feld):
    assert feld["ueberholt_wartend"] == 1


def test_die_rueckmeldung_eines_zweiten_befehls_bleibt_stehen(feld):
    assert feld["zweiter_befehl"] == "wird ausgeführt …"
