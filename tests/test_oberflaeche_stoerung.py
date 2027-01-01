"""Stille Steuerung, nicht geschriebener Eingriff und fehlender Fühler: was die Oberfläche dann zeigt."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "stoerung-anzeige.mjs"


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
        "Automatik: bei Antwort Zustand ohne Hinweis",
        "Automatik: bei Ausfall wartet sie und nennt die Uhrzeit",
        "Automatik: ein Ausfall seit gestern steht mit Datum",
        "Automatik: ohne Zeitpunkt kein „seit“",
        "Nicht geschrieben: Marke statt Zustand",
        "Nicht geschrieben: Grund und nächster Versuch",
        "Nicht geschrieben: Ablehnung",
        "Nicht geschrieben: Tagesbudget",
        "Nicht geschrieben: kein „Sonnentag seit“",
        "Nicht geschrieben: ein Ausfall geht vor",
        "Nicht geschrieben: die Marke zeigt den laufenden Eingriff",
        "Nicht geschrieben: der Grund steht unter dem laufenden Eingriff",
        "Automatik: bei Ausfall gilt nichts und „seit“ entfällt",
        "Passwort abgelehnt: Automatik nennt den Weg",
        "Passwort abgelehnt: ohne Zeitpunkt",
        "Passwort abgelehnt: „Meldungen“ sagt es",
        "Passwort abgelehnt: „Zu tun“ nennt es",
        "Übersicht: der laufende Eingriff statt des geplanten",
        "Heizkreis und Schaubild: der laufende Eingriff",
        "Wartung: der Leertext richtet sich nach sichtbaren Karten",
        "Wartung: unter „Alle“ bleibt kein leerer Rahmen",
        "Wartung: neben einer festen Karte kein Leertext",
        "Übersicht: Automatik und Heizkreise bei Antwort",
        "Übersicht: bei Ausfall wartet die Automatik",
        "Übersicht: eine Störung der Automatik steht nicht in Grün",
        "Übersicht: nicht geschrieben steht am Heizkreis",
        "Heizkreis: Abzeichen nur bei Antwort",
        "Heizkreis: Abzeichen ohne den Zustand des geplanten Eingriffs",
        "Schaubild: bei Ausfall keine Automatik",
        "Schaubild: nicht geschriebene Rückkehr steht da",
        "Plakette: Ausfall in der Farbe eines Fehlers",
        "Meldungen: Beginn und Abhilfe beim Ausfall",
        "Meldungen: ohne Meldungsliste öffnet der Rat die ausführliche Abhilfe",
        "Meldungen: ohne ausführliche Abhilfe öffnet der Rat nichts",
        "Meldungen: keine Entwarnung beim Ausfall",
        "Meldungen: der Kurzhinweis statt des allgemeinen Satzes",
        "Meldungen: zwei Hinweise mit ihrem Klartext",
        "Meldungen: ohne Hinweis der allgemeine Satz",
        "Zu tun: der Ausfall steht dringend da",
        "Zu tun: der Weg zum Hinweis nur für Administratoren",
        "Zu tun: bei Antwort nichts",
        "Zu tun: ein späterer Ausfall erscheint ohne Neuaufbau",
        "Schnellzugriff: ohne Antwort gesperrt",
        "Schnellzugriff: Auswahlfeld zeigt den Strich",
        "Räume: ein Raum mit Wert bleibt ohne Liste",
        "Räume: fehlt der einzige Fühler, steht er mit Namen da",
        "Räume: ein hängender Fühler mit Abhilfe",
        "Räume: am Rand der Skala bleibt der Wert in der Karte",
    ],
)
def test_fall(faelle: list[str], fall: str) -> None:
    assert fall in faelle
