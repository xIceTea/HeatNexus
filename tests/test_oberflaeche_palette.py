"""Der Farbsatz am Panel: Ein Wechsel lässt keine Rolle eines früheren Satzes stehen, Haken und Datumsfelder ziehen mit."""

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
const setzen = (satz, helligkeit = "hell", dunkel = false) => {{
  panel._farbsatz = () => satz;
  panel._helligkeit = () => helligkeit;
  panel._dunkelModus = () => dunkel;
  panel._paletteAnwenden();
  return Object.fromEntries([...panel.style].map((name) => [name, panel.style.getPropertyValue(name)]));
}};
panel.style.setProperty("--hn-alt", "red");
const heatnexus = setzen("heatnexus");
const vorgabe = setzen("home_assistant");
const schema = (...wahl) => setzen(...wahl)["color-scheme"];
const schemata = {{
  ha_dunkel: schema("home_assistant", "auto", true),
  ha_hell: schema("home_assistant", "auto", false),
  satz_dunkel: schema("heatnexus", "dunkel", false),
  satz_hell: schema("heatnexus", "hell", true),
}};
console.log(JSON.stringify({{ heatnexus, vorgabe, schemata }}));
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
    assert not [name for name in _lauf(tmp_path)["vorgabe"] if name.startswith("--hn-")]


def test_haken_und_datumsfelder_folgen_dem_panel(tmp_path):
    """Der Browser zeichnet sie selbst; ohne Angabe nähme er das Erscheinungsbild des Systems."""
    assert _lauf(tmp_path)["schemata"] == {
        "ha_dunkel": "dark",
        "ha_hell": "light",
        "satz_dunkel": "dark",
        "satz_hell": "light",
    }
