"""Karte „LON-Bridge“ in den Einstellungen, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "lonmenue.mjs"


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
        "Ohne Bridge: nur die Zeile mit dem Schalter",
        "Einschalten wird gespeichert",
        "Ohne Bridge: genau ein Weg, die Anleitung",
        "Andere Sprachen: die englische Anleitung",
        "Gefundene Bridge: Hinzufügen steht vorn",
        "Mit Bridge: kein Schalter, der Weg zu ihrer Seite",
        "Läuft: Zustand und Firmware",
        "Läuft: dazu nur Sicherung und Fehlersuche",
        "Läuft: das Passwort lässt sich gleich ändern",
        "Neuaufbau: keine zweite Anfrage",
        "Zurück von der Bridge-Seite: der Stand ist neu",
        "Ohne Antwort: der Zustand der Steuerung gilt",
        "Neue Firmware: Datei zum Herunterladen",
        "Sender aus: die Taste zur Bridge ist hervorgehoben",
        "Hört mit: nichts zu tun",
        "Bus still: zur Fehlersuche",
        "78 kbit/s: nichts zu beheben",
        "Störung: zur Fehlersuche",
        "Nicht erreichbar: kein Weg zur toten Seite",
        "Nicht erreichbar: Strom und WLAN prüfen",
        "Kein Gerät: suchen lassen",
        "Sender läuft, Anlage noch nicht geladen",
        "Gleiche Namen: die Adresse steht dabei",
        "Adresse doppelt: eine von zwei Bridges abziehen",
        "Passwort abgelehnt: nicht Strom und WLAN prüfen",
        "Passwort abgelehnt: die Taste öffnet das Fenster dafür",
        "Streifen: steht da, bevor die Werte ausbleiben",
        "Neuladen: die neue Seite zeichnet nur sich selbst",
        "Passwort abgelehnt: das Fenster fragt nach der Bridge",
        "Nachfragen: was sich ändert, fragt nach 30 s wieder",
        "Nachfragen: eine halbe Antwort zählt nicht als Ruhe",
        "Nachfragen: endet, sobald alles läuft",
        "Neue Adresse: wird gleich gefragt",
        "Ohne Bridge: eine neu gefundene erscheint von selbst",
        "Zwei Bridges: jede mit ihrem Zustand",
        "Zwei Bridges: der Fokus bleibt bei seiner",
        "Neuaufbau: der Fokus bleibt auf dem Verweis",
        "Nach dem Speichern: die Karte folgt dem Zustand weiter",
        "Seitenwechsel: der alte Stand bleibt zu sehen und wird neu geholt",
        "Nicht erreichbar: die neue Adresse lässt sich gleich eintragen",
        "Vorlesen: jeder Verweis nennt seine Bridge",
        "Passwort abgelehnt: der Port der Bridge bleibt eingeklappt",
        "Gleicher Stand: die Zeilen bleiben stehen, der Fokus auch",
        "Streifen nennt denselben Grund wie die Karte",
        "Einlesen läuft: nicht als Fehler zeigen",
    ],
)
def test_lonmenue(faelle, fall):
    assert fall in faelle
