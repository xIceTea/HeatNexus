"""In jeder Anzeige steht zwischen Zahl und °C ein schmales geschütztes Leerzeichen (U+202F).

Normales und geschütztes Leerzeichen trennen sichtbar breit oder brechen am Zeilenende um.
Zustände, Attribute und Ereignisdaten sind Daten und behalten das normale Leerzeichen.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import subprocess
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


# Eine Einheit aus einer Variablen kann °C sein; davor steht deshalb immer das schmale Leerzeichen.
BREIT_VOR_VARIABLER_EINHEIT = re.compile(r"\}[ \u00a0]\$\{[^}]*[eE]inheit")


@pytest.mark.parametrize("datei", DATEIEN, ids=lambda datei: datei.name)
def test_vor_einer_variablen_einheit_steht_das_schmale_leerzeichen(datei):
    funde = [
        f"{datei.name}:{nummer}"
        for nummer, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1)
        if BREIT_VOR_VARIABLER_EINHEIT.search(zeile)
    ]
    assert not funde, funde


# Ein Platzhalter steht für eine Zahl; das schmale Leerzeichen gilt dann vor jeder Einheit.
BREIT_NACH_PLATZHALTER = re.compile(r"\}[ \u00a0](K|%|h|kWh|kW|€|min|t)(?!\w)")


@pytest.mark.parametrize("datei", DATEIEN, ids=lambda datei: datei.name)
def test_nach_einem_platzhalter_steht_vor_jeder_einheit_das_schmale_leerzeichen(datei):
    funde = [
        f"{datei.name}:{nummer}"
        for nummer, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1)
        if BREIT_NACH_PLATZHALTER.search(zeile)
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


# Texte, die als Zustand, Attribut oder Ereignis bei Home Assistant ankommen. Vorlagen und
# Automationen vergleichen sie; dort steht vor der Einheit das normale Leerzeichen.
DATEN_MIT_NORMALEM_LEERZEICHEN = {
    "sensor/zeitprogramm.py: _grad": "Zustand des Zeitprogramm-Sensors",
    "texte.py: als_daten": "Gründe der Automatik als Attribut und im Ereignis",
}


def test_der_zustand_des_zeitprogramms_trennt_mit_normalem_leerzeichen():
    from custom_components.heatnexus.sensor.zeitprogramm import _grad

    assert _grad(21, "de") == "21 °C"
    assert _grad(27.5, "en") == "27.5 °C"


def test_gruende_der_automatik_werden_an_der_datengrenze_zu_normalem_leerzeichen():
    from custom_components.heatnexus.texte import als_daten

    assert als_daten("21,0" + chr(0x202F) + "°C über Soll") == "21,0 °C über Soll"
    assert als_daten("") == ""
    assert als_daten(None) is None


def test_die_ausnahmen_nennen_ihren_grund():
    for stelle, grund in DATEN_MIT_NORMALEM_LEERZEICHEN.items():
        datei, name = stelle.split(": ")
        assert grund, stelle
        assert f"def {name}(" in (KOMPONENTE / datei).read_text(encoding="utf-8"), stelle


# Messwerte im Panel formatiert `werte.js` (geprüft in `js/zahlenformat-test.mjs`);
# die Einheit im Rückfragedialog setzt `bedienen.js`.
def test_der_rueckfragedialog_hat_zahlenfelder_mit_tasten():
    wurzel = Path(__file__).resolve().parents[1]
    lauf = subprocess.run(
        [
            "node",
            str(wurzel / "tests" / "js" / "kaminkehrer-dialog.mjs"),
            str(KOMPONENTE / "frontend" / "heatnexus-panel.js"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    assert (
        "Zahlenfeld: Einheit am Wert, Plus zählt einen Schritt weiter"
        in json.loads(lauf.stdout)["faelle"]
    )


# Auch eine feste Zahl im Text bekommt vor der Einheit das schmale Leerzeichen; Kommentare zählen nicht.
BREIT_NACH_ZAHL = re.compile(
    r"(?<![\w.,])[0-9]+(?:,[0-9]+)?(?:–[0-9]+)?[ \u00a0](K|%|h|kWh|kW|min)(?!\w)"
)
KOMMENTAR = re.compile(r"^\s*(//|\*|/\*)")
TEXT = re.compile(r'"(?:[^"\\]|\\.)*"|`(?:[^`\\]|\\.)*`')


@pytest.mark.parametrize("datei", DATEIEN, ids=lambda datei: datei.name)
def test_nach_einer_festen_zahl_steht_vor_jeder_einheit_das_schmale_leerzeichen(datei):
    funde = [
        f"{datei.name}:{nummer}"
        for nummer, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1)
        if not KOMMENTAR.match(zeile)
        and any(BREIT_NACH_ZAHL.search(t) for t in TEXT.findall(zeile))
    ]
    assert not funde, funde
