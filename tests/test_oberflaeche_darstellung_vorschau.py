"""Vorschau im Fenster „Darstellung“, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
FRONTEND = WURZEL / "custom_components" / "heatnexus" / "frontend"
PANEL_JS = FRONTEND / "heatnexus-panel.js"
VORSCHAU = Path(__file__).parent / "js" / "darstellung-vorschau.mjs"


@pytest.fixture(scope="module")
def vorschau() -> dict:
    lauf = subprocess.run(
        ["node", str(VORSCHAU), str(PANEL_JS)],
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
        "Spalte und Streifen stehen im Fenster",
        "Die Spalte steht neben der Auswahl",
        "Der Streifen steht über der Auswahl",
        "Der Schleier misst den Platz des Fensters",
        "Die Vorschau bleibt für Vorleser verborgen",
        "Die Spalte heißt Vorschau",
        "Der Streifen heißt Vorschau",
        "Kopfzeile, Reiter, Zeitprogramm, Kachel und Tasten",
        "In der Vorschau lässt sich nichts bedienen",
        "Die Kachel zeigt die Mengenfarbe",
        "Kopfzeile wirkt sofort",
        "Farbskala wirkt sofort",
        "Die Tabelle folgt der Farbskala",
        "Werte im Balken wirken sofort",
        "Die Menütaste steht vor dem Zeichen",
        "Die Oberfläche dahinter zeigt die Wahl weiter",
        "Offen: die Taste nennt das Einklappen",
        "Die Taste klappt ein",
        "Zu: die Taste nennt das Ausklappen",
        "Eingeklappt wird je Benutzer gespeichert",
        "Das Einklappen speichert keine Wahl aus dem Entwurf",
        "Das nächste Fenster beginnt eingeklappt",
        "Ausklappen wird gespeichert",
        "Die Liste bleibt nach einer Wahl an ihrer Stelle",
        "Die Liste bleibt auch im nächsten Bild an ihrer Stelle",
        "Ohne eigene Farben bleiben die Farbfelder weg",
        "Eigene Farben zeigen drei Farbfelder",
        "Die Kachel zeigt die gewählte Farbe",
        "Eigene Farben wirken in der Vorschau",
        "Eigene Farben werden gespeichert",
    ],
)
def test_vorschau(vorschau, fall):
    assert fall in vorschau["faelle"]


def test_schmal_steht_der_streifen_statt_der_spalte():
    """Am Handy deckt das Fenster das Panel; der Streifen steht oben, darunter blättert nur die Auswahl."""
    stil = (FRONTEND / "stil" / "darstellung.js").read_text(encoding="utf-8")
    streifen = re.search(r"\n  \.dv-streifen \{([^}]*)\}", stil)[1]
    # Im blätternden Teil läge der Streifen über der Bildlaufleiste.
    assert "display: none" in streifen and "sticky" not in streifen
    # Der Umbruch folgt dem Platz, den das Fenster im Schleier hat, nicht dem ganzen Bildschirm.
    assert ".schleier.mit-vorschau { container: dv-platz / inline-size; }" in stil
    assert "@media" not in stil[stil.index("/* Vorschau") :]
    schmal = stil[stil.index("@container dv-platz (width < 868px)") :]
    assert ".dialog.mit-vorschau > .dv { display: none; }" in schmal
    assert ".dv-streifen { display: block; }" in schmal
    assert "display: flex; flex-direction: column; overflow: hidden;" in schmal
    assert (
        ".dialog.mit-vorschau > .d-inhalt { flex: 1 1 auto; min-height: 0; overflow-y: auto;"
        in schmal
    )


def test_fenster_halten_statusleiste_und_home_balken_frei():
    """In der App reicht die Seite unter die Statusleiste; Schleier und Höhe rechnen den sicheren Rand ein."""
    stil = (FRONTEND / "stil" / "dialog.js").read_text(encoding="utf-8")
    assert "--hn-rand-oben: max(16px, env(safe-area-inset-top, 0px));" in stil
    assert "--hn-rand-unten: max(16px, env(safe-area-inset-bottom, 0px));" in stil
    assert (
        "max-height: calc(100dvh - var(--hn-rand-oben, 16px) - var(--hn-rand-unten, 16px));" in stil
    )


def test_die_leiste_klebt_auch_neben_der_vorschau():
    """Schließen und Übernehmen bleiben unten sichtbar, auch wenn die Auswahl in einer Spalte steht."""
    stil = (FRONTEND / "stil" / "dialog.js").read_text(encoding="utf-8")
    assert ".dialog > .d-inhalt > .dialog-leiste {" in stil


def test_die_tasten_der_vorschau_reagieren_nicht_auf_den_zeiger():
    """Die Tasten sind ein Bild; ein Hover wie bei echten Tasten lädt zum Klicken ein."""
    stil = (FRONTEND / "stil" / "darstellung.js").read_text(encoding="utf-8")
    assert ".dv-tasten .zp-taste:hover { background: var(--hn-flaeche); }" in stil
    assert (
        ".dv-tasten .zp-taste.zp-aktivieren:hover { background: var(--hn-haupttaste); filter: none; }"
        in stil
    )
