"""Zwischen Zahl und °C steht ein schmales geschütztes Leerzeichen (U+202F), im ganzen Frontend.

Normales und geschütztes Leerzeichen trennen sichtbar breit oder brechen am Zeilenende um.
"""

from __future__ import annotations

from pathlib import Path
import re

import pytest

KOMPONENTE = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus"
DATEIEN = sorted((KOMPONENTE / "frontend").rglob("*.js"))
# Eine Zahl oder ein Platzhalter, dann ein breites Leerzeichen vor °C.
BREIT = re.compile("[0-9}][ \u00a0]°C")


@pytest.mark.parametrize("datei", DATEIEN, ids=lambda datei: datei.name)
def test_vor_grad_steht_das_schmale_leerzeichen(datei):
    funde = [
        f"{datei.name}:{nummer}"
        for nummer, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1)
        if BREIT.search(zeile)
    ]
    assert not funde, funde


def test_die_vergleichswerte_der_auswertung_trennen_nicht_vor_grad():
    quelle = (KOMPONENTE / "frontend" / "teile" / "befund.js").read_text(encoding="utf-8")
    zeile = re.search(r"const grad = \(wert\) => `\$\{this\._befundZahl\(wert\)\}(.*?)°C`;", quelle)
    assert zeile, "Formel für °C in _befundVergleichszeilen nicht gefunden"
    # Im Quelltext als Escape geschrieben, damit es nicht wie ein Leerzeichen aussieht.
    assert zeile[1] in ("\\u202f", chr(0x202F)), repr(zeile[1])
