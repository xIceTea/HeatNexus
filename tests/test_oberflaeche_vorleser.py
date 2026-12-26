"""Namen für Vorleser und die Spalten des Rasters, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

INTEGRATION = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus"
PANEL_JS = INTEGRATION / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "vorleser-namen.mjs"


@pytest.fixture(scope="module")
def faelle() -> list[str]:
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS), str(INTEGRATION / "sprachen")],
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
        "Automatik: die große Zahl nennt ihre Kachel",
        "Automatik: auch ohne Wert",
        "Automatik: ohne Entität bleibt es Text",
        "Karten: jede ist eine Gruppe mit ihrer Überschrift",
        "Wartung: ab zwei Erzeugern nennt eine Karte den Kessel",
        "Schnellzugriff: Auswahlfelder nennen ihr Anlagenteil",
        "Schnellzugriff: das „?“ am Auswahlfeld ebenso",
        "Schnellzugriff: das „?“ liegt neben der Taste",
        "Schnellzugriff: ohne Erklärung nur die Taste",
        "Lieferungen: die Tasten nennen Datum und Menge",
        "Erledigungen: die Taste nennt das Datum",
        "Anordnung: die Tasten am Griff nennen ihre Karte",
        "Anordnung: en",
        "Anordnung: nl",
        "Systemstatus: der Rahmen nennt seinen Eintrag",
        "Systemstatus: die Pfeile ebenso",
        "Schnellzugriff: Pfeile und „Entfernen“ nennen die Bedienung",
        "Im Blick: Pfeile und „Entfernen“ nennen den Kennwert",
        "Im Blick: ein Wert der Steuerung nennt ebenso seinen Namen",
        "Automatik: der Feldtitel heißt anders als sein Feld",
        "Kopfleiste: die Außentemperatur nennt ihren Namen",
        "Farbsatz: Auswahllisten folgen dem festen Satz, sonst Home Assistant",
        "Zeileneditor: Felder nennen Nummer und Uhrzeit",
        "Zeileneditor: Minus und Plus nennen die Uhrzeit",
        "Zeileneditor: Entfernen nennt die Uhrzeit",
        "Zeileneditor: eine geänderte Uhrzeit steht in den Namen",
        "Dialog: Felder wie im Zeileneditor",
        "Dialog: jeder Block ist eine benannte Gruppe",
        "Schaltprogramm: das Auswahlfeld nennt die Uhrzeit",
        "Zeileneditor: auf Englisch",
        "Anlagenwahl: ohne Namen steht die Nummer",
        "Anlagenwahl: der Ersatzname ist englisch, der eigene bleibt",
        "Anlagenwahl: der Ersatzname ist niederländisch",
        "Überschrift je Anlage: ohne Namen „Anlage“",
        "Überschrift je Anlage: der Ersatzname ist übersetzt",
        "Raster: die Karte wird höchstens so breit wie die Spalten, die passen",
    ],
)
def test_fall(faelle, fall):
    assert fall in faelle


def test_das_raster_begrenzt_die_breite_auf_die_passenden_spalten():
    """Eine breitere Karte legte sonst eine zusätzliche Spalte an, in der die nächste Karte verschwindet."""
    stil = (PANEL_JS.parent / "stil" / "raster.js").read_text(encoding="utf-8")
    assert "grid-column: span min(var(--breite, 1), var(--raster-passt, 4));" in stil
