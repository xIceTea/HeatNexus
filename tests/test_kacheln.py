"""Die Karten der Übersicht im Browser-Nachbau: Anmeldung, Editor, fehlende Entitäten."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

FRONTEND = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "frontend"
DURCHLAUF = Path(__file__).resolve().parent / "js" / "kacheln-durchlauf.mjs"
NAMEN = ["heatnexus-leitwert", "heatnexus-kennwerte", "heatnexus-puffer"]


@pytest.fixture(scope="module")
def bilanz() -> dict:
    if shutil.which("node") is None:
        pytest.skip("node nicht vorhanden")
    lauf = subprocess.run(
        [
            "node",
            str(DURCHLAUF),
            (FRONTEND / "heatnexus-kacheln.js").as_uri(),
            (FRONTEND / "heatnexus-schaubild-karte.js").as_uri(),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


def test_die_schaubild_datei_bringt_die_karten_mit(bilanz):
    assert bilanz["ueberSchaubildGeladen"] == NAMEN
    assert bilanz["inKartenauswahl"] == NAMEN


def test_jede_karte_hat_erstkonfiguration_und_formular(bilanz):
    assert all(bilanz["stub"].values())
    assert "werte" in bilanz["formular"]["heatnexus-kennwerte"]
    assert {"zustand", "gross", "neben"} <= set(bilanz["formular"]["heatnexus-leitwert"])
    assert {"oben", "mitte", "unten"} <= set(bilanz["formular"]["heatnexus-puffer"])


def test_die_kartenauswahl_folgt_der_sprache_des_nutzers(bilanz):
    auswahl = bilanz["auswahl"]
    assert "HeatNexus Anlagenschaubild: Die Anlage als Schaubild" in auswahl["de"][-1]
    assert auswahl["en"][-1].startswith("HeatNexus System diagram: The system")
    assert auswahl["nl-BE"][-1].startswith("HeatNexus Installatieschema: De installatie")
    assert auswahl["fr"] == auswahl["en"]
    assert bilanz["fehlerFranzoesisch"] == "Unknown colour set: bunt"


def test_jedes_feld_einer_wertzeile_ist_beschriftet_und_uebersetzt(bilanz):
    """Ohne `label` zeigt der Editor den deutschen Schlüssel, etwa „warnung_unter“."""
    felder = set(bilanz["zeilenfelder"])
    assert {"Entität", "Nachkommastellen", "Warnfarbe unter", "Text für aus"} <= felder
    for sprache in ("en", "nl"):
        datei = FRONTEND.parent / "sprachen" / f"{sprache}.json"
        assert not felder - set(json.loads(datei.read_text(encoding="utf-8")))


def test_fehlende_entitaeten_ergeben_striche_statt_fehler(bilanz):
    assert bilanz["ohneEntitaeten"] == dict.fromkeys(NAMEN, True)
    assert bilanz["leereKonfiguration"] is True


def test_der_aktive_zustand_steht_in_der_schriftfassung_des_akzents(bilanz):
    """Schrift in der reinen Akzentfarbe erreicht auf hellem Grund den Kontrast nicht."""
    assert bilanz["leitwertSchrift"] == "var(--hn-akzent-schrift)"
    assert bilanz["leitwertSchriftRolle"].startswith("color-mix(")


def test_werte_stehen_mit_einheit_und_farbe(bilanz):
    assert "Modulation" in bilanz["leitwertText"] and "71\u202f°C" in bilanz["leitwertText"]
    assert "Leistung 55\u202f%" in bilanz["leitwertText"]
    assert bilanz["leitwertAktiv"] is True
    assert bilanz["kennwerte"] == ["45,2\u202f°C", "12\u202fh", "läuft", "80\u202f%"]
    assert bilanz["warnfarbe"] is True and bilanz["ohneWarnfarbe"] is True
    assert "68,0\u202f°C" in bilanz["pufferText"] and bilanz["saeuleVerlauf"] is True


def test_der_puffer_zeigt_schaltwerte_als_wort_nicht_als_on(bilanz):
    """Harald (#58) sah „Ladepumpe on“ auf einer deutschen Oberfläche."""
    assert "Pumpe" in bilanz["pufferText"] and "läuft" in bilanz["pufferText"]
    # Ohne Angabe im Dashboard übersetzt Home Assistant den Zustand selbst.
    assert "Läuft" in bilanz["pufferText"]
    assert " on" not in bilanz["pufferText"] and "on " not in bilanz["pufferText"]


def test_ein_klick_oeffnet_den_verlauf(bilanz):
    assert bilanz["klickOeffnet"] == "sensor.vorlauf"


def test_die_werte_sind_mit_der_tastatur_erreichbar(bilanz):
    assert bilanz["tastatur"] == {
        "rolle": "button",
        "tabindex": "0",
        "Enter": "sensor.vorlauf",
        " ": "sensor.vorlauf",
        "a": None,
    }
    assert bilanz["saeuleName"] == "Oben"


def test_ein_neuer_wert_nimmt_der_tastatur_nicht_das_feld(bilanz):
    assert bilanz["fokusBleibt"] == 1
    assert bilanz["anzeige"] == "45,2\u202f°C"
    assert bilanz["anzeigeFehlt"] == "–"


def test_zahlen_folgen_der_sprache_der_beschriftung(bilanz):
    assert bilanz["anzeigeEnglisch"] == "45.2\u202f°C"
    assert bilanz["anzeigeGewaehlt"] == "45,2\u202f°C"
    assert bilanz["anzeigeOhneGruppen"] == "12345.6\u202fkWh"
    assert bilanz["kennwerteEnglisch"][0] == "45.2\u202f°C"


def test_schaltzustaende_folgen_der_sprache_der_karte(bilanz):
    assert "LadungOn" in bilanz["pufferEnglisch"] and "Läuft" not in bilanz["pufferEnglisch"]
    assert bilanz["schaltEnglisch"] == "On"
    assert bilanz["schaltNiederlaendisch"] == "Aan"
    assert bilanz["schaltDeutsch"] == "Ein"
    # Gleiche Sprache: Home Assistant benennt den Zustand selbst.
    assert bilanz["schaltGleich"] == "Läuft"


PAAR = re.compile(r'(\w+): \["([^"]+)", "([^"]+)"\]')


def _schaltworte() -> dict[str, dict[str, list[str]]]:
    quelle = (FRONTEND / "teile" / "werte.js").read_text(encoding="utf-8")
    block = re.search(r"const SCHALTWORTE = \{(.*?)\n\};", quelle, re.S).group(1)
    return {
        sprache: {klasse: [an, aus] for klasse, an, aus in PAAR.findall(inhalt)}
        for sprache, inhalt in re.findall(r"^  (\w+): \{(.*?)\},?$", block, re.M)
    }


def test_schaltworte_lauten_wie_in_home_assistant():
    """Dialog und Panel nennen Ein und Aus mit denselben Wörtern, je Sprache und Geräteklasse."""
    fund = importlib.util.find_spec("homeassistant")
    if fund is None:
        pytest.skip("Home Assistant ist nicht installiert")
    komponenten = Path(fund.origin).parent / "components"
    worte = _schaltworte()
    assert set(worte) == {"de", "en", "nl"}
    for sprache, klassen in worte.items():
        for komponente in ("binary_sensor", "switch"):
            datei = komponenten / komponente / "translations" / f"{sprache}.json"
            ha = json.loads(datei.read_text(encoding="utf-8"))["entity_component"]
            for klasse, paar in klassen.items():
                if klasse in ha and (komponente == "binary_sensor" or klasse == "_"):
                    erwartet = [ha[klasse]["state"]["on"], ha[klasse]["state"]["off"]]
                    # Ältere Fassungen von Home Assistant nennen den Zustand noch so.
                    erwartet = [w.replace("Außer Betrieb", "Nicht in Betrieb") for w in erwartet]
                    assert paar == erwartet, (sprache, komponente, klasse)


def test_das_formular_folgt_der_sprache_des_panels(bilanz):
    assert bilanz["formularEnglisch"] == ["Top sensor", "Fühler unten"]
