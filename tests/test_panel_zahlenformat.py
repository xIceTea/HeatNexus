"""Zahlen im Panel und die Linie über einer Abschnittskopfzeile im Systemstatus."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess

import pytest

WURZEL = Path(__file__).resolve().parents[1]
FRONTEND = WURZEL / "custom_components" / "heatnexus" / "frontend"
WERTE = FRONTEND / "teile" / "werte.js"
ZEILEN = FRONTEND / "stil" / "zeilen.js"
PRUEFUNG = Path(__file__).parent / "js" / "zahlenformat-test.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_messwerte_folgen_dem_zahlenformat_des_panels():
    lauf = subprocess.run(
        ["node", str(PRUEFUNG), str(WERTE)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.strip() == "ok"


def test_ueber_einer_abschnittskopfzeile_steht_nur_eine_linie():
    stil = ZEILEN.read_text(encoding="utf-8")
    assert re.search(r"\.status-abschnitt\s*\{[^}]*border-top:", stil)
    regel = re.search(r"\.status-zeile:has\(\+ \.status-abschnitt\)\s*\{([^}]*)\}", stil)
    assert regel, "die Zeile vor der Kopfzeile zieht ihre eigene Linie"
    assert "border-bottom-color: transparent" in regel.group(1)


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_datum_und_uhrzeit_folgen_der_sprache_des_panels():
    lauf = subprocess.run(
        [
            "node",
            str(Path(__file__).parent / "js" / "zeitformat-test.mjs"),
            str(FRONTEND / "teile" / "zeit.js"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.strip() == "ok"


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_diagramme_von_home_assistant_bekommen_die_sprache_der_anlage():
    lauf = subprocess.run(
        [
            "node",
            str(Path(__file__).parent / "js" / "verlauf-sprache.mjs"),
            str(FRONTEND / "teile" / "verlauf.js"),
            str(WERTE),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.strip() == "ok"


def test_kein_datum_wird_von_hand_zusammengesetzt():
    """„01.08.“ läse man auf Englisch als 8. Januar; `zeit.js` kennt Sprache und Profil."""
    muster = re.compile(r'reverse\(\)\.join\("\."\)|slice\(8, 10\)\}\.')
    treffer = [
        datei.name
        for datei in FRONTEND.rglob("*.js")
        if muster.search(datei.read_text(encoding="utf-8"))
    ]
    assert treffer == []
