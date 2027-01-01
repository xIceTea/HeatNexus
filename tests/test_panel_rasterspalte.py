"""Karten mit breitem Inhalt geben dem Raster ihre Mindestspalte vor."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

FRONTEND = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "frontend"
TEILE = FRONTEND / "teile"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

STUB = """
globalThis.HTMLElement = class {};
class Knoten {
  constructor() { this.kinder = []; this.werte = {}; this.dataset = {}; this.style = { setProperty: (k, v) => { this.werte[k] = v; } };
    this.classList = { add() {}, toggle() {} }; }
  appendChild(k) { this.kinder.push(k); return k; }
  get childElementCount() { return this.kinder.length; }
}
globalThis.document = { createElement: () => new Knoten() };
"""


def _lauf(tmp_path, rumpf: str):
    skript = tmp_path / "raster.mjs"
    skript.write_text(
        STUB
        + f'const {{ AnordnenMixin }} = await import("{(TEILE / "anordnen.js").as_uri()}");\n'
        + "class Flaeche extends AnordnenMixin(class {}) {}\n"
        + "const f = new Flaeche(); f._reiter = 'zeitprogramme'; f._anordnung = {};\n"
        + "const karte = (id, spalte) => ({ id, knoten: new Knoten(), spalte });\n"
        + rumpf,
        encoding="utf-8",
    )
    ausgabe = subprocess.run(["node", str(skript)], capture_output=True, text=True, check=True)
    return json.loads(ausgabe.stdout)


def test_die_groesste_mindestspalte_gilt_fuer_das_raster(tmp_path):
    werte = _lauf(
        tmp_path,
        "const r = f._raster({ id: 'a' }, [karte('x', 460), karte('y', 0)], '');\n"
        "console.log(JSON.stringify([r.werte['--raster-spalte'] || null, r.kinder.map((k) => k.werte['--breite'])]));\n",
    )
    assert werte == ["460px", ["1", "1"]]


def test_ohne_vorgabe_bleibt_die_spalte_des_stils(tmp_path):
    werte = _lauf(
        tmp_path,
        "const r = f._raster({ id: 'a' }, [karte('x'), karte('y')], '');\n"
        "console.log(JSON.stringify(r.werte['--raster-spalte'] || null));\n",
    )
    assert werte is None


def test_zeitprogramme_zusammen_sind_einfach_breit_auf_eigener_spalte():
    quelle = (TEILE / "zeitprogramme.js").read_text(encoding="utf-8")
    stil = (FRONTEND / "stil" / "raster.js").read_text(encoding="utf-8")
    assert "spalte: ZP_SPALTE" in quelle
    assert "breite: getrennt" not in quelle
    assert "minmax(var(--raster-spalte, 320px), 1fr)" in stil
