"""Karte „Schnellzugriff“ mit eigener Wahl und in der Anordnung, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
BEARBEITEN = Path(__file__).parent / "js" / "schnellzugriff-bearbeiten.mjs"


@pytest.fixture(scope="module")
def bearbeiten() -> dict:
    lauf = subprocess.run(
        ["node", str(BEARBEITEN), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


@pytest.mark.parametrize(
    "fall",
    [
        "Ohne eigene Wahl: die Vorgabe",
        "Ohne Bearbeiten: kein „+“, kein Rahmen",
        "Vorgabe ohne Platz für alle: die Karte nennt die übrigen",
        "Eigene Wahl: genau die gewählten in ihrer Folge",
        "Eigene Wahl: kein Hinweis auf weitere Tasten",
        "Gleiche Tasten an zwei Teilen getrennt wählbar",
        "Umbenanntes Anlagenteil behält die Wahl",
        "Fehlende Taste wird nicht gezeigt",
        "Leer ohne Bearbeiten: Hinweis statt Karte zu verlieren",
        "Ohne Tasten an der Anlage: keine Karte",
        "Bearbeiten: „+ Taste“ im Kopf der Karte",
        "Bearbeiten: Rahmen mit Pfeilen, Trenner und Entfernen",
        "Bearbeiten: Tasten und Auswahlfelder sind gesperrt",
        "Bearbeiten: keine Taste löst aus, kein Auswahlfeld schreibt",
        "„+ Taste“ öffnet die Auswahl",
        "Auswahl: nach Anlagenteil gegliedert",
        "Auswahl: nennt die Anlage",
        "Auswahl: jede Taste, Häkchen an den gezeigten",
        "Auswahl: ohne eigene Wahl ist „Standard wiederherstellen“ gesperrt",
        "Erste Wahl übernimmt die Vorgabe",
        "Antippen speichert",
        "Antippen setzt das Häkchen",
        "Antippen nimmt auch eine Taste der Vorgabe heraus",
        "Auswahl: mit eigener Wahl ist „Standard wiederherstellen“ bedienbar",
        "„Standard wiederherstellen“ zeigt wieder die Vorgabe",
        "„Standard wiederherstellen“ speichert",
        "Schließen schließt die Auswahl",
        "Pfeile: am Rand gesperrt",
        "Nach hinten tauscht mit der Nachbarin; Fehlendes fällt beim Speichern weg",
        "Tastatur: der Rahmen nennt die Pfeiltasten",
        "Tastatur: Pfeil am Rahmen schiebt",
        "Ziehen: jeder Rahmen lässt sich ziehen",
        "Ziehen ordnet die Tasten, die Karte darum zieht nicht mit",
        "Entfernen nimmt die Taste heraus",
        "Leer: Hinweis mit „+“",
        "Volle Liste: nichts fällt heraus",
        "Volle Liste: Meldung nennt die Grenze",
        "„+ Taste“ je Anlage: Auswahl der eigenen Anlage",
        "„+ Taste“ je Anlage: speichert nur dort",
        "„Standard wiederherstellen“ je Anlage: die andere behält ihre Wahl",
        "Abgeschaltet: nicht gezeigt",
        "Abgeschaltet: im Bearbeiten gezeigt",
        "Abgeschaltet: ausgegraut mit Hinweis und Anlagenteil",
        "Abgeschaltet: bleibt beim Speichern, Gelöschtes fällt weg",
        "Abgeschaltet: lässt sich entfernen",
        "Abgeschaltet: Karte bleibt im Bearbeiten, auch ohne angebotene Taste",
        "Abgeschaltet: ohne angebotene Taste keine Karte",
        "Abgeschaltet: zählt zur Grenze und bleibt",
        "Übersicht zurücksetzen: Schnellzugriff und „Im Blick“ gehen mit",
        "Übersicht zurücksetzen: fragt den Server",
        "Alle Reiter zurücksetzen: die Darstellung bleibt",
    ],
)
def test_schnellzugriff_bearbeiten(bearbeiten, fall):
    assert fall in bearbeiten["faelle"]
