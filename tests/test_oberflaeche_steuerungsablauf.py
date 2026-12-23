"""Fenster für Adresse, Hinzufügen und Entfernen einer Steuerung, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "steuerungsablauf.mjs"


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
        "Adresse: vorbelegt mit dem Stand, ohne einen Ablauf zu beginnen",
        "Passwort: verdeckt und nie vorbelegt",
        "Adresse: beginnt „Neu konfigurieren“ am Eintrag",
        "Passwort: ein leeres Feld wird nicht mitgeschickt",
        "Falsche Adresse: der Fehler steht am Feld",
        "Fremde Steuerung: abgelehnt, derselbe Ablauf läuft weiter",
        "Anderes Passwort: geht mit, die Ablehnung steht am Passwort",
        "Port: eine Ablehnung des Formulars steht am Port",
        "Port: bei 80 eingeklappt",
        "Port: die Ablehnung klappt ihn auf",
        "Passwort: nach dem Abschluss verworfen",
        "Adresse: die Seite wartet auf den Eintrag",
        "Adresse: offene Änderungen ziehen mit um",
        "Abbruch: ohne begonnenen Ablauf kein Aufruf",
        "Abbruch: beendet den begonnenen Ablauf",
        "Abbruch: ein Ablauf, der erst danach beginnt, endet sofort",
        "Abbruch: war schon gespeichert, sagt es die Seite",
        "Unverändert: das Fenster bleibt offen und sagt es",
        "Neustart: ein vergessener Ablauf beginnt neu",
        "Hinzufügen: steht bei einer Steuerung(en) in deren Karte",
        "Hinzufügen: geht über die Optionen, mit Namen (einer)",
        "Hinzufügen: danach fragt das Panel nach (einer)",
        "Hinzufügen: steht bei zwei Steuerung(en) in deren Karte",
        "Hinzufügen: geht über die Optionen, mit Namen (zwei)",
        "Hinzufügen: danach fragt das Panel nach (zwei)",
        "Hinzufügen: fehlt, wenn keine weitere passt",
        "Benutzername: das Fenster fragt zuerst nur nach dem Passwort",
        "Benutzername: das Feld erscheint mit der Meldung am Passwort",
        "Benutzername: ein eigener Name geht nur an ein Formular, das danach fragt",
        "Benutzername: der eigene Name bleibt nach einem Neustart stehen",
        "Benutzername: der eigene Name wird angenommen",
        "Benutzername: die Seite nennt nur einen eigenen",
        "Entfernen: die Rückfrage nennt, was mitgeht",
        "Entfernen: Abbrechen entfernt nichts",
        "Entfernen: erst die Zustimmung entfernt",
        "Entfernen: danach steht die Liste da",
        "Letzte Steuerung: keine Zeile zum Entfernen",
        "Letzte Steuerung: lehnt Home Assistant ab, sagt es die Seite",
        "Entfernen: nennt die Rücknahme an der Heizung nur mit Automatik",
        "Entfernen: nach einem Neustart wird nichts entfernt, und die Seite sagt es",
        "Neues Passwort: gleiche Adresse ist kein Umzug",
        "Entfernen: die offenen Änderungen der Steuerung verfallen sofort",
        "Entfernen: die offenen Änderungen der anderen bleiben an ihr",
        "Rechte: ohne Administrator kein Ablauf",
    ],
)
def test_der_ablauf_im_panel(faelle, fall):
    assert fall in faelle
