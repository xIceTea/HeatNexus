"""Zustandstexte eigener Entitäten in der Sprache des Panels.

Home Assistant beschriftet Zustände in der Sprache des angemeldeten Nutzers. Das
Panel folgt der Sprache von HeatNexus und bringt die Texte deshalb selbst mit.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

from .conftest import load_standalone, requires_ha

WURZEL = Path(__file__).resolve().parents[1]
UEBERSETZUNGEN = WURZEL / "custom_components" / "heatnexus" / "translations"
WERTE = WURZEL / "custom_components" / "heatnexus" / "frontend" / "teile" / "werte.js"
PRUEFUNG = Path(__file__).parent / "js" / "zustandstext-test.mjs"


@pytest.fixture(scope="module")
def texte():
    return load_standalone("texte")


def _mit_zustaenden(sprache: str) -> set[str]:
    inhalt = json.loads((UEBERSETZUNGEN / f"{sprache}.json").read_text(encoding="utf-8"))
    return {k for art in inhalt["entity"].values() for k, e in art.items() if "state" in e}


@pytest.mark.parametrize(("sprache", "text"), [("de", "Aktiv"), ("en", "Active"), ("nl", "Actief")])
def test_der_status_der_automatik_steht_in_der_sprache_des_panels(texte, sprache, text):
    assert texte.Woerterbuch(sprache).zustaende["automatik_system_status"]["bereit"] == text


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_jede_entitaet_mit_zustandstexten_reist_mit(texte, sprache):
    assert set(texte.Woerterbuch(sprache).zustaende) == _mit_zustaenden("de")


def test_eine_unbekannte_sprache_nimmt_die_englischen_zustandstexte(texte):
    assert texte.Woerterbuch("fr").zustaende == texte.Woerterbuch("en").zustaende


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_das_panel_beschriftet_eigene_zustaende_selbst():
    lauf = subprocess.run(
        ["node", str(PRUEFUNG), str(WERTE)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.strip() == "ok"


@requires_ha()
def test_eine_anlage_mit_eigener_sprache_bringt_ihre_zustandstexte_mit():
    from custom_components.heatnexus.dashboard.anlagen import anlage_in_sprache
    from custom_components.heatnexus.texte import Woerterbuch

    gemeinsam = Woerterbuch("de")
    eigen = anlage_in_sprache({"name": "B"}, Woerterbuch("en"), gemeinsam)
    gleich = anlage_in_sprache({"name": "A"}, gemeinsam, gemeinsam)
    assert eigen["zustaende"]["automatik_system_status"]["bereit"] == "Active"
    assert "zustaende" not in gleich


KARTE = WERTE.parents[1] / "heatnexus-schaubild-karte.js"


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_die_karte_beschriftet_eigene_zustaende_wie_das_panel():
    lauf = subprocess.run(
        ["node", str(Path(__file__).parent / "js" / "karte-zustaende.mjs"), str(KARTE)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.strip() == "ok"


@requires_ha()
@pytest.mark.parametrize(
    ("sprache", "text"), [("de", "Teilgefüllt"), ("en", "Partly filled"), ("nl", "Deels gevuld")]
)
def test_der_vorratsbehaelter_nennt_seinen_namen_nicht_doppelt(sprache, text):
    from custom_components.heatnexus.texte import Woerterbuch

    assert Woerterbuch(sprache).zustaende["vorratsbehaelter"]["teilgefuellt"] == text


@requires_ha()
def test_die_karte_holt_die_zustandstexte_der_gemeinsamen_sprache():
    from unittest.mock import MagicMock, patch

    from custom_components.heatnexus import karte
    from custom_components.heatnexus.texte import Woerterbuch

    verbindung = MagicMock()
    with patch.object(karte, "woerterbuch", return_value=Woerterbuch("en")):
        karte._ws_zustaende(None, verbindung, {"id": 7})
    verbindung.send_result.assert_called_once_with(7, Woerterbuch("en").zustaende)


@requires_ha()
def test_die_karte_holt_texte_mit_der_gemeinsamen_sprache():
    from unittest.mock import MagicMock, patch

    from custom_components.heatnexus import karte
    from custom_components.heatnexus.texte import Woerterbuch

    verbindung = MagicMock()
    with patch.object(karte, "woerterbuch", return_value=Woerterbuch("en")):
        karte._ws_texte(None, verbindung, {"id": 7, "mit_sprache": True})
        karte._ws_texte(None, verbindung, {"id": 8})
    buch = Woerterbuch("en").fuer_frontend
    assert verbindung.send_result.call_args_list[0].args == (7, {"texte": buch, "sprache": "en"})
    assert verbindung.send_result.call_args_list[1].args == (8, buch)
