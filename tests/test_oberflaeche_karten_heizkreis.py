"""Heizkreiskarte, Warmwasserkarte und Betriebsphase, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "karten-heizkreis-warmwasser.mjs"


@pytest.fixture(scope="module")
def faelle() -> list[str]:
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)["faelle"]


@pytest.mark.parametrize(
    "fall",
    [
        "Heizkreis: kein Satz unter dem Sollwert",
        "Heizkreis: Karte mit „?“",
        "Heizkreis: abgewählte Hilfe ohne „?“",
        "Heizkreis: Zeile folgt dem gewählten Programm",
        "Heizkreis: ohne gewähltes Programm das erste",
        "Kessel: gleicher Titel nennt den Kessel",
        "Warmwasser: gleicher Titel nennt den Heizkreis",
        "Warmwasser: eindeutiger Titel bleibt allein",
        "Behaglichkeitskorrektur: Feld mit Wert und Grenzen der Anlage",
        "Behaglichkeitskorrektur: Zeile mit „?“",
        "Behaglichkeitskorrektur: ohne Einsteller keine Zeile",
        "Behaglichkeitskorrektur: Zwischenwert wird gerundet gesendet und bestätigt",
        "Warmwasser gesperrt: steht am Heizkreis der Übersicht",
        "Warmwasser gesperrt: die Karte nennt die Betriebswahl",
        "Warmwasser gesperrt: Urlaubsprogramm trotz Programm 1",
        "Warmwasser frei: Nachtabsenkung im Programm, laufende Ladung, ohne Speicher",
        "Warmwasser: eigene Betriebswahl nur am eigenen Modul",
        "Betriebsphase: gesperrt in der Farbe der Plakette",
        "Betriebsphase: im Betrieb grün",
        "Betriebsphase: nur an der Phase des Kessels",
        "Zweites Gerät: das erste behält seine Kennung",
        "Zweites Gerät: die Karte nennt ihr Gerät",
        "Zweites Gerät: auch beim Anordnen übersetzt und benannt",
        "Zweites Gerät: die Taste nennt ihr Gerät",
        "Zweites Gerät: gespeicherte Folge gilt weiter",
        "Zweites Gerät: gespeicherte Breite gilt weiter",
        "Ein Gerät: Karten und Kennungen wie bisher",
        "Leerer Reiter: Karte trägt seinen Namen",
        "Fahrenheit: Ist und Soll in der Einheit von Home Assistant",
        "Fahrenheit: Comfort nennt °F und erkennt ihren Stand",
        "Fahrenheit: ein anderer Sollwert ist nicht Comfort",
    ],
)
def test_fall(faelle: list[str], fall: str) -> None:
    assert fall in faelle
