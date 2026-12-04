"""„Sonne heute“: der Wetterzustand in der Sprache des Panels, mit den Wörtern von Home Assistant."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

WURZEL = Path(__file__).resolve().parents[1]
FRONTEND = WURZEL / "custom_components" / "heatnexus" / "frontend"
LAUF = Path(__file__).parent / "js" / "wetterwort.mjs"


@pytest.fixture(scope="module")
def jetzt() -> dict:
    if shutil.which("node") is None:
        pytest.skip("node nicht vorhanden")
    lauf = subprocess.run(
        ["node", str(LAUF), str(FRONTEND / "heatnexus-panel.js")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


def test_das_wetter_steht_in_der_sprache_des_panels(jetzt):
    assert jetzt["englisch"] == "Partly cloudy"
    assert jetzt["niederlaendisch"] == "Gedeeltelijk bewolkt"


def test_ohne_wort_in_der_sprache_gilt_englisch_wie_in_home_assistant(jetzt):
    assert jetzt["ohneNiederlaendisch"] == "Windy, cloudy"


def test_bei_gleicher_sprache_benennt_home_assistant_das_wetter(jetzt):
    assert jetzt["gleich"] == "HA:partlycloudy"
    assert jetzt["unbekannt"] == "HA:sonderbar"


def test_wetterworte_lauten_wie_in_home_assistant():
    fund = importlib.util.find_spec("homeassistant")
    if fund is None:
        pytest.skip("Home Assistant ist nicht installiert")
    quelle = (FRONTEND / "teile" / "werte.js").read_text(encoding="utf-8")
    block = re.search(r"const WETTERWORTE = \{\n(.*?)\n\};", quelle, re.S).group(1)
    worte = {
        s: json.loads(inhalt) for s, inhalt in re.findall(r"^  (\w+): (\{.*\}),$", block, re.M)
    }
    assert set(worte) == {"de", "en", "nl"}
    uebersetzungen = Path(fund.origin).parent / "components" / "weather" / "translations"
    for sprache, tabelle in worte.items():
        ha = json.loads((uebersetzungen / f"{sprache}.json").read_text(encoding="utf-8"))
        # Neuere Fassungen ergänzen Wörter; was beide kennen, muss gleich lauten.
        zustaende = ha["entity_component"]["_"]["state"]
        gemeinsam = set(tabelle) & set(zustaende)
        assert len(gemeinsam) >= 14, sprache
        assert {k: tabelle[k] for k in gemeinsam} == {k: zustaende[k] for k in gemeinsam}, sprache
