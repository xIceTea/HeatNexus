"""Der Farbsatz am Panel: Ein Wechsel lässt keine Rolle eines früheren Satzes stehen."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

PANEL_JS = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "heatnexus"
    / "frontend"
    / "heatnexus-panel.js"
)
ATTRAPPE = Path(__file__).resolve().parent / "js" / "dom-attrappe.mjs"


def _lauf(tmp_path: Path) -> dict:
    skript = tmp_path / "palette.mjs"
    skript.write_text(
        f"""
import {{ browserAttrappe }} from "{ATTRAPPE.as_uri()}";
browserAttrappe();
console.warn = () => {{}};
await import("{PANEL_JS.as_uri()}");
const [klasse] = [...globalThis.customElements._klassen.values()];
const panel = new klasse();
const setzen = (satz) => {{
  panel._farbsatz = () => satz;
  panel._helligkeit = () => "hell";
  panel._dunkelModus = () => false;
  panel._paletteAnwenden();
  return Object.fromEntries([...panel.style].map((name) => [name, panel.style.getPropertyValue(name)]));
}};
panel.style.setProperty("--hn-alt", "red");
const heatnexus = setzen("heatnexus");
const vorgabe = setzen("home_assistant");
console.log(JSON.stringify({{ heatnexus, vorgabe }}));
""",
        encoding="utf-8",
    )
    lauf = subprocess.run(
        ["node", str(skript)], capture_output=True, text=True, encoding="utf-8", check=True
    )
    return json.loads(lauf.stdout)


def test_ein_satz_setzt_nur_seine_rollen(tmp_path):
    stand = _lauf(tmp_path)
    assert "--hn-alt" not in stand["heatnexus"]
    assert stand["heatnexus"].get("--hn-grund")


def test_die_vorgabe_von_home_assistant_laesst_keine_rolle_stehen(tmp_path):
    assert _lauf(tmp_path)["vorgabe"] == {}
