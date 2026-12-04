"""Zwischen Zahl und °C steht ein schmales geschütztes Leerzeichen (U+202F).

Die Automatik prüft `automatik-test.mjs` am Ergebnis; hier die Vergleichswerte der Auswertung.
"""

from __future__ import annotations

from pathlib import Path
import re

BEFUND_JS = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "heatnexus"
    / "frontend"
    / "teile"
    / "befund.js"
)


def test_die_vergleichswerte_der_auswertung_trennen_nicht_vor_grad():
    quelle = BEFUND_JS.read_text(encoding="utf-8")
    zeile = re.search(r"const grad = \(wert\) => `\$\{this\._befundZahl\(wert\)\}(.*?)°C`;", quelle)
    assert zeile, "Formel für °C in _befundVergleichszeilen nicht gefunden"
    # Im Quelltext als Escape geschrieben, damit es nicht wie ein Leerzeichen aussieht.
    assert zeile[1] in ("\\u202f", chr(0x202F)), repr(zeile[1])
