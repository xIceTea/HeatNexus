"""Seite „Einstellungen“ des Panels, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "einstellungen-seite.mjs"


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
        "Liste: je Steuerung eine Zeile, dazu zwei für alle",
        "Zwei Steuerungen: stehen zusammen in einer Karte",
        "Steuerung: zeigt ihre vier Bereiche",
        "Zurück: vom Bereich zu seiner Steuerung",
        "Zusatzwerte: die offene Änderung übersteht das Einlesen",
        "Zusatzwerte: nach dem Einlesen steht die Änderung noch da",
        "Zusatzwerte: ohne Feld entfällt die Änderung",
        "Liste: Kurzwert steht rechts",
        "Beide Ansichten zeigen dieselben Felder",
        "Umschalter: die Ansicht wird gespeichert",
        "Eine Seite: „Erweitert“ ist zugeklappt",
        "Unbekannte Art: steht zum Lesen da",
        "Unbekannter Bereich: steht unter „Erweitert“",
        "Eine Steuerung: fünf Bereiche ohne Gruppentitel",
        "Ziel: öffnet den Bereich der Steuerung und nennt sie",
        "Abruf: Automatisch nennt sein Profil",
        "Abruf: vier Spalten",
        "Abruf: die Warnung steht erst bei der Wahl da",
        "Abruf: Standard warnt vor dem Ausfall der Anzeige",
        "Umfang: steht im Bereich zuerst",
        "Umfang: nennt die Zahlen aus dem Stand",
        "Mehrfachwahl: nach Gruppe gegliedert",
        "Speicherleiste: ohne Änderung nicht da",
        "Speicherleiste: zurückgestellt gilt nicht als Änderung",
        "Folge: wird vor dem Speichern abgefragt",
        "Speichern: nur geänderte Felder gehen an den Server",
        "Speichern: liest danach neu",
        "Bestätigung: 41 Entitäten entfernen?",
        "Bestätigung: Eingabetaste bricht ab (41)",
        "Bestätigung: Abbrechen behält die Änderung (41)",
        "Bestätigung: danach mit bestaetigt (41)",
        "Bestätigung: Entitäten entfernen?",
        "Bestätigung: Eingabetaste bricht ab (null)",
        "Bestätigung: Abbrechen behält die Änderung (null)",
        "Bestätigung: danach mit bestaetigt (null)",
        "Fehler: steht am Feld",
        "Fehler: Speichern ist gesperrt",
        "Fehler: der Grund steht nur an der Änderung desselben Kessels",
        "Fehler: ein fehlendes Feld sperrt das Speichern",
        "Neuladen: die Seite zeigt das Warten",
        "Neuladen: eine stille Steuerung ist kein Fehler",
        "Neuladen: danach steht der neue Stand da",
        "Verlassen: zurück zur Liste ohne Frage",
        "Verlassen: fragt bei offenen Änderungen nach",
        "Verlassen: Weiter bearbeiten bleibt auf der Seite",
        "Verlassen: ein Seitenwechsel behält die Änderung",
        "Verlassen: die offene Rückfrage behält die Änderung",
        "Label: höchstens so viele wie erlaubt",
        "Entität: nur passende Vorschläge",
        "Entität: halb Getipptes zählt nicht",
        "Speichern: jede Art mit ihrem Typ",
        "Menü: Einstellungen stehen ganz unten",
        "Menü: ohne Administratorrechte keine Einstellungen",
        "Rechte: ohne Administrator keine Seite und kein Abruf",
        "Dashboard-Vorlage: eigene Karte, liste",
        "Dashboard-Vorlage: eigene Karte, seite",
        "Dashboard-Vorlage: die Taste öffnet sie, liste",
        "Dashboard-Vorlage: die Taste öffnet sie, seite",
        "Dashboard-Vorlage: nicht mehr unter „Oberfläche“",
        "Zahnrad: öffnet die Einstellungen und räumt die Adresse auf",
        "Zahnrad: behält offene Änderungen",
        "Zahnrad: ohne Administratorrechte keine Seite",
        "Zahnrad: ohne Zusatz bleibt die Übersicht",
        "Panel aus: nennt den Rückweg und speichert erst nach dem Ja",
        "Panel aus: führt danach zu Home Assistant",
        "Panel aus: fragt nicht, solange ein anderer Eintrag es will",
        "Strompreis: der Kurzwert nennt den festen Preis",
        "Strompreis: „Fest“ zeigt nur den Preis",
        "Strompreis: „Entität“ zeigt ihre Felder",
        "Strompreis: Zuschlag und Steuer zählen auf den Marktpreis",
        "Strompreis: ein Endpreis bleibt, wie er ist",
        "Strompreis: eine Entität ohne Preis je kWh nennt den Grund",
        "Energy Pilot: übernimmt die Entität des Hauses auf Druck",
        "Speichern: Panel und Auswertung laden neu",
        "Öffnen: ein Abruf der geschlossenen Seite sperrt die neue nicht",
        "Speichern: ausgeblendete Felder bleiben außen vor",
        "Individuell: die Minuten erscheinen nur bei dieser Wahl",
        "Individuell: wenige Tage bis zum Hinweis warnen",
        "Individuell: die Zeile zeigt Minuten und Tage",
        "Individuell: die Zeile folgt der Eingabe",
        "Individuell: die Tage folgen der Eingabe",
        "Individuell: die Karte „Abruf“ nennt das Profil",
        "Prüfung: eine späte Ablehnung gilt der neuen Eingabe nicht",
        "Verwerfen: eine späte Ablehnung meldet nichts",
        "Warten: geprüft wird erst, wenn die Steuerung wieder da ist",
        "Warten: danach folgt die Prüfung",
        "Teilfehler: keine Erfolgsmeldung nach dem Fehler",
        "Teilweise abgelehnt: keine Erfolgsmeldung",
        "Entität: halb Getipptes übersteht das Neuzeichnen",
        "Entität: halb Getipptes gilt beim Neuzeichnen noch nicht",
        "Entität: beim Verlassen des Felds gilt der Text",
        "Zahl: Unlesbares geht nicht als geleertes Feld an den Server",
        "Zahl: ein geleertes Feld entfernt den Wert",
        "Nachtragen: der Fokus bleibt an der Taste",
        "Rücknahme: der Fokus geht zum nächsten offenen Nachtrag des Zählers",
        "Rücknahme: ohne offenen Nachtrag geht der Fokus auf die neueste Zeile",
    ],
)
def test_die_seite_einstellungen(faelle, fall):
    assert fall in faelle
