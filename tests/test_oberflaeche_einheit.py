"""Zwischen Zahl und °C steht ein schmales geschütztes Leerzeichen (U+202F), in Frontend und Backend.

Normales und geschütztes Leerzeichen trennen sichtbar breit oder brechen am Zeilenende um.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re
from types import SimpleNamespace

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


def _texte_im_code(baum: ast.AST):
    """Zeichenketten eines Moduls ohne Docstrings; ein f-String mit {} an Stelle der Werte."""
    kommentare = {
        id(knoten.value)
        for knoten in ast.walk(baum)
        if isinstance(knoten, ast.Expr) and isinstance(knoten.value, ast.Constant)
    }
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.JoinedStr):
            yield (
                knoten.lineno,
                "".join(
                    teil.value if isinstance(teil, ast.Constant) else "{}" for teil in knoten.values
                ),
            )
        elif (
            isinstance(knoten, ast.Constant)
            and isinstance(knoten.value, str)
            and id(knoten) not in kommentare
        ):
            yield knoten.lineno, knoten.value


def test_texte_aus_dem_backend_trennen_nicht_vor_grad():
    funde = [
        f"{datei.relative_to(KOMPONENTE)}:{zeile}"
        for datei in sorted(KOMPONENTE.rglob("*.py"))
        for zeile, text in _texte_im_code(ast.parse(datei.read_text(encoding="utf-8")))
        if BREIT.search(text)
    ]
    assert not funde, funde


def _alle_texte(daten):
    if isinstance(daten, dict):
        for schluessel, wert in daten.items():
            yield schluessel
            yield from _alle_texte(wert)
    elif isinstance(daten, list):
        for wert in daten:
            yield from _alle_texte(wert)
    elif isinstance(daten, str):
        yield daten


# Das Wörterbuch trägt den deutschen Text als Schlüssel, also gilt die Regel auch dort.
WOERTERBUECHER = sorted(
    [
        KOMPONENTE / "strings.json",
        *(KOMPONENTE / "translations").glob("*.json"),
        *(KOMPONENTE / "sprachen").glob("*.json"),
    ]
)


@pytest.mark.parametrize(
    "datei", WOERTERBUECHER, ids=lambda datei: f"{datei.parent.name}/{datei.name}"
)
def test_uebersetzungen_trennen_nicht_vor_grad(datei):
    texte = _alle_texte(json.loads(datei.read_text(encoding="utf-8")))
    funde = [text for text in texte if BREIT.search(text)]
    assert not funde, funde


# Blueprints und Dienste zeigt Home Assistant als Text; Kommentarzeilen sieht niemand.
YAML_TEXTE = sorted([KOMPONENTE / "services.yaml", *(KOMPONENTE / "blueprints").rglob("*.yaml")])


@pytest.mark.parametrize("datei", YAML_TEXTE, ids=lambda datei: datei.name)
def test_yaml_texte_trennen_nicht_vor_grad(datei):
    funde = [
        f"{datei.name}:{nummer}"
        for nummer, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1)
        if not zeile.lstrip().startswith("#") and BREIT.search(zeile)
    ]
    assert not funde, funde


def test_messwerte_der_automatik_trennen_nicht_vor_der_einheit():
    from custom_components.heatnexus.automatik.websocket import _anzeigewert

    zustand = SimpleNamespace(state="21.5", attributes={"unit_of_measurement": "°C"})
    assert _anzeigewert(zustand, "sensor") == "21.5" + chr(0x202F) + "°C"
    ohne_einheit = SimpleNamespace(state="an", attributes={})
    assert _anzeigewert(ohne_einheit, "sensor") == "an"


def test_die_vergleichswerte_der_auswertung_trennen_nicht_vor_grad():
    quelle = (KOMPONENTE / "frontend" / "teile" / "befund.js").read_text(encoding="utf-8")
    zeile = re.search(r"const grad = \(wert\) => `\$\{this\._befundZahl\(wert\)\}(.*?)°C`;", quelle)
    assert zeile, "Formel für °C in _befundVergleichszeilen nicht gefunden"
    # Im Quelltext als Escape geschrieben, damit es nicht wie ein Leerzeichen aussieht.
    assert zeile[1] in ("\\u202f", chr(0x202F)), repr(zeile[1])
