"""Karte „Erster Start“, Punkte für Neues und Zeile „HeatNexus“, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "neues.mjs"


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
        "Gelesen: die Taste steht im Kopf, solange etwas neu ist",
        "Gelesen: alle Punkte und die Taste sind weg",
        "Gelesen: der Server merkt sich alle",
        "Gelesen: ohne Neues keine Taste",
        "Vervollständigen: Kopf zählt die offenen Punkte",
        "Vervollständigen: der Balken zählt Eingerichtetes",
        "Vervollständigen: Einrichten öffnet den Bereich",
        "Vervollständigen: Ignorieren merkt sich der Server",
        "Vervollständigen: ohne offenen Punkt keine Karte",
        "Vervollständigen: die Lieferung führt in die Wartung der Anlage",
        "Vervollständigen: ein ausgeblendeter Reiter wird nicht vorgeschlagen",
        "Spalten: liste, beide Spalten sind belegt",
        "Spalten: liste, HeatNexus steht zuletzt",
        "Spalten: seite, beide Spalten sind belegt",
        "Spalten: seite, HeatNexus steht zuletzt",
        "Karte: ein bestehender Eintrag sieht sie nicht",
        "Rechte: ohne Administrator keine Karte, kein Punkt, kein Abruf",
        "Karte: während des Einlesens steht sie nicht da",
        "Karte: nach dem Einlesen erscheint sie von selbst",
        "Karte: steht nur in der Übersicht",
        "Karte: fragt nach dem Umfang",
        "Karte: fragt am Touch nach dem Abruf, auch nach dem Standard",
        "Karte: der Standard warnt am Touch, sobald er gewählt ist",
        "Karte: die Empfehlung ist gewählt",
        "Karte: ein fest gewähltes Profil steht nur einmal da",
        "Karte: ein einzelner Wert steht in der Einzahl",
        "Karte: ohne Touch Standard oder Schongang",
        "Karte: gespeicherte eigene Minuten bleiben zu sehen (Touch)",
        "Karte: gespeicherte eigene Minuten bleiben zu sehen (ohne Touch)",
        "Einlesen: die Übersicht sagt es",
        "Einlesen: fragt im vorhandenen Abstand nach",
        "Einlesen: danach steht die Karte da",
        "Einlesen: danach lädt die Auswertung einmal neu",
        "Einlesen: endet auch ohne Karte (wartet)",
        "Einlesen: endet auch ohne Karte (null)",
        "Einlesen: beim Abgleich keine Zeile",
        "Einlesen: ohne Administrator keine Zeile",
        "Nachfragen: wird nach drei Minuten seltener",
        "Nachfragen: ein Fehler beendet es nicht",
        "Nachfragen: endet mit der Karte",
        "Nachfragen: geht nach dem Wiedereinhängen weiter",
        "Nachfragen: holt die Anlagendaten auch bei offenen Einstellungen",
        "Karte: ab drei Steuerungen zugeklappt mit der Wahl im Kopf",
        "Übernehmen: ohne Änderung speichert es keine Einstellung",
        "Übernehmen: die Karte ist weg, ohne Meldung",
        "Übernehmen: gilt als gesehen",
        "Übernehmen: schickt nur geänderte Antworten",
        "Übernehmen: nennt die Folge",
        "Übernehmen: holt nach dem Neuladen die Anlagendaten",
        "Später: speichert keine Antwort und schließt die Karte",
        "Später: der gelbe Punkt bleibt",
        "Fehler: die Karte bleibt und meldet ihn",
        "Punkt: ohne Neues keiner",
        "Punkt: nach dem Update an der Taste, auch im aria-label",
        "Punkt: nach dem Update am Menüeintrag",
        "Punkt: Vorhandenes trägt kein „Neu“",
        "Punkt: das Öffnen der Seite wird gemerkt",
        "Punkt: danach ist er weg",
        "Neue Einstellung: löst den Punkt aus",
        "Neue Einstellung: der Punkt steht am Bereich",
        "Neue Einstellung: die Liste allein gilt nicht als gesehen",
        "Neue Einstellung: trägt das Wort „Neu“",
        "Neue Einstellung: gesehen, sobald sie zu sehen war",
        "Neue Einstellung: der andere Bereich behält seinen Punkt",
        "Mehrere Steuerungen: der Punkt steht an der betroffenen",
        "Mehrere Steuerungen: darunter am Bereich, ohne Zeile „HeatNexus“",
        "Mehrere Steuerungen: nach dem Ansehen ist der Punkt weg",
        "Sichtbar: außerhalb des Bilds zählt nicht",
        "Sichtbar: gemerkt, das Wort bleibt bis zum Verlassen",
        "Version: letzte Zeile ohne Update-Entität",
        "Update: grüner Punkt am Menüeintrag, nicht an den drei Punkten",
        "Update: steht im aria-label",
        "Update: die Zeile nennt beide Versionen",
        "Update: Antippen öffnet das Fenster von Home Assistant",
        "Update: Gelb geht vor",
        "Update: ohne neuere Version kein Punkt",
    ],
)
def test_was_das_panel_als_neu_zeigt(faelle, fall):
    assert fall in faelle
