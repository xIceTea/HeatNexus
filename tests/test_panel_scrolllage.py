"""Ein Neuaufbau des Panels hält die Scrolllage, gleich aus welchem Abschnitt er kommt."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

TEILE = (
    Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "frontend" / "teile"
)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")


def test_neuaufbau_an_ort_steht_in_den_bausteinen(tmp_path):
    # Die Darstellung braucht den Neuaufbau ohne Sprung; die Automatik darf dafür nicht nötig sein.
    skript = tmp_path / "scrolllage.mjs"
    skript.write_text(
        "globalThis.HTMLElement = class {};\n"
        f'const {{ BausteineMixin }} = await import("{(TEILE / "bausteine.js").as_uri()}");\n'
        "class Flaeche extends BausteineMixin(class {}) {\n"
        "  constructor() { super(); this.scrollTop = 120; this.parentElement = null; }\n"
        "  _zeichnen() { this.gezeichnet = true; this.scrollTop = 0; }\n"
        "}\n"
        "const flaeche = new Flaeche();\n"
        "flaeche._zeichnenAnOrt();\n"
        "console.log(JSON.stringify([flaeche.gezeichnet, flaeche.scrollTop]));\n",
        encoding="utf-8",
    )
    ausgabe = subprocess.run(["node", str(skript)], capture_output=True, text=True, check=True)
    assert json.loads(ausgabe.stdout) == [True, 120]


def test_anordnen_haelt_die_scrolllage(tmp_path):
    # „Ansicht bearbeiten“, Breite, Spalten und Ausblenden bauen neu; die Seite bleibt, wo sie stand.
    skript = tmp_path / "anordnen.mjs"
    skript.write_text(
        "globalThis.HTMLElement = class {};\n"
        f'const {{ BausteineMixin }} = await import("{(TEILE / "bausteine.js").as_uri()}");\n'
        f'const {{ AnordnenMixin }} = await import("{(TEILE / "anordnen.js").as_uri()}");\n'
        "class Flaeche extends AnordnenMixin(BausteineMixin(class {})) {\n"
        "  constructor() { super(); this.scrollTop = 120; this.parentElement = null; this._reiter = 'zeitprogramme'; }\n"
        "  _zeichnen() { this.scrollTop = 0; }\n"
        "  _anordnungSichern() {}\n"
        "}\n"
        "const flaeche = new Flaeche();\n"
        "const lagen = [];\n"
        "for (const schritt of [\n"
        "  () => flaeche._anordnenUmschalten(),\n"
        "  () => flaeche._breiteAendern('a|zeitprogramme:x', 2),\n"
        "  () => flaeche._spaltenSetzen(3),\n"
        "  () => flaeche._sichtbarkeitUmschalten('a|zeitprogramme:x'),\n"
        "]) { flaeche.scrollTop = 120; schritt(); lagen.push(flaeche.scrollTop); }\n"
        "console.log(JSON.stringify(lagen));\n",
        encoding="utf-8",
    )
    ausgabe = subprocess.run(["node", str(skript)], capture_output=True, text=True, check=True)
    assert json.loads(ausgabe.stdout) == [120, 120, 120, 120]
