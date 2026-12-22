"""Auswertung: breite Kacheln und das Band mit den Hinweisen, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "auswertung-band.mjs"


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
        "Breite: ohne Bearbeiten keine Tasten",
        "Breite: schmal ohne Zeitraum",
        "Breite: „Brennerläufe“ ist ab Werk breit",
        "Kopf: nennt die Kennwerte mit Ergebnis",
        "Breite: eine ab Werk breite Kachel lässt sich schmal stellen",
        "Breite: zurück zur Vorgabe speichert nichts",
        "Breite: jede Kachel trägt die Taste",
        "Breite: „Alle breiter“ im Kartenkopf",
        "Breite: Taste an der Ecke macht breit und speichert",
        "Breite: breit zeigt den Zeitraum unter der Spur",
        "Breite: „Alle breiter“ macht jede Kachel breit",
        "Breite: danach heißt die Taste „Alle schmal“",
        "Breite: „Alle schmal“ nimmt alle zurück",
        "Breite: Reiter zurücksetzen macht Kacheln schmal, Hinweise bleiben aus",
        "Band: drei Hinweise stehen alle da, belastbare zuerst",
        "Band: Zeile nennt Ort und Kurzgrund",
        "Kachel: ohne Messung „Messung ist aus“",
        "Kachel: mit Messung „Sammelt noch Wochen“",
        "Fenster: nennt den Ort des Schalters",
        "Fenster: ohne Messung springt eine Taste zur Automatik",
        "Band: ein kalter Raum steht mit Namen und Anteil",
        "Band: „vorläufig“ steht nur am vorläufigen Hinweis",
        "Band: Tipp springt zur Kachel",
        "Band: Kopfzahl zählt jeden Hinweis",
        "Ausblenden: speichert den Hinweis je Nutzer",
        "Ausblenden: der Hinweis fehlt im Band",
        "Ausblenden: zählt nicht in der Kopfzahl",
        "Ausblenden: zählt nicht für die Vorgabe von „Im Blick“",
        "Ausblenden: das Band nennt die Zahl der ausgeblendeten",
        "Ausblenden: Liste „ausgeblendet“ mit „Wieder zeigen“",
        "Wieder zeigen: der Hinweis steht wieder im Band",
        "Ausblenden: Einträge ohne Hinweis fallen weg",
        "Band: bei vier Hinweisen zwei Zeilen und „Alle 4 Hinweise“",
        "Band: „Alle“ klappt die volle Liste auf",
        "Band: zählt nur sichtbare Gruppen",
        "Band: ohne Hinweis kein Band",
        "Fokus: die Breite-Taste behält den Fokus",
        "Fokus: „Alle breiter“ behält den Fokus",
        "Fokus: Ausblenden führt zum nächsten Auge im Band",
        "Fokus: „Wieder zeigen“ führt zum Auge der Zeile, wenn nichts mehr ausgeblendet ist",
        "Fokus: Ausblenden am letzten Auge führt zu „ausgeblendet“",
        "Fokus: „Wieder zeigen“ führt zu „ausgeblendet“, solange weitere ausgeblendet sind",
        "Ausblenden: ohne anstehenden Hinweis fällt der Eintrag beim Zeichnen weg",
        "Ausblenden: kehrt der Hinweis zurück, steht er wie neu im Band",
    ],
)
def test_auswertung_band(faelle, fall):
    assert fall in faelle
