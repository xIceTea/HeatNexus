"""Karte „Zu tun“ im Reiter „Wartung“, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "wartung-zutun.mjs"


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
        "Pflege: nur Fälliges steht da",
        "Pflege: Gerät und Rest darunter",
        "Pflege: Stunden bis zum Notbetrieb",
        "Pflege: Notbetrieb ohne bekannte Stunden",
        "Pflege: ohne Rest der Tag der letzten",
        "Pflege: Frist in Worten",
        "Kopf: zählt die Punkte",
        "Leer: nennt die nächste Pflege",
        "Leer: nennt neben dem nächsten Termin das fehlende Datum",
        "Leer: ohne Termin der Rest",
        "Leer: am Tag davor „morgen“",
        "Leer: ohne Datum kein Grün",
        "Ohne Pflege, Vorrat und Anlass keine Karte",
        "Tasten: je nach Punkt",
        "Tasten: öffnen die vorhandenen Fenster",
        "Vorrat: Reichweite im Titel",
        "Vorrat: aufgebraucht",
        "Meldung: steht statt „Nichts zu tun“",
        "Meldung: Taste führt zur Übersicht",
        "Meldung: ohne sichtbare Übersicht öffnet die Taste die Liste",
        "Meldung: das Fenster der Anlage",
        "Meldung: verschwindet, sobald sie behoben ist",
        "Unverändert: die Zeile bleibt stehen",
        "Abruf: dringender Neustart zuerst, Ausfall von Modbus dabei",
        "Abruf: Dringendes färbt den Kopf",
        "Abruf: Weg zu den Reparaturen",
        "Abruf: ohne Administrator kein Weg",
        "Zuführung: zu lange Sperrzeit",
        "Meldungen: Zahl je Störung",
        "Meldungen: Verbindung mit eigenem Namen",
        "Meldungen: ohne Störung eine Zeile",
        "Meldungen: ohne Zählung und Liste keine Karte",
        "Meldungen: ohne Zählung der Weg zur Liste",
    ],
)
def test_wartung_zu_tun(faelle, fall):
    assert fall in faelle
