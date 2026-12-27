"""Kacheln der Karte „Heizkreise und Warmwasser“: Anzeige, Sollwert, Ladung, Farbe und Rechte."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

FRONTEND = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "frontend"
PRUEFUNG = Path(__file__).parent / "js" / "kreiskacheln.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node fehlt")
def test_kacheln_der_heizkreise_und_des_warmwassers():
    pfade = [FRONTEND / "heatnexus-panel.js", FRONTEND / "teile" / "kreiskacheln.js"]
    lauf = subprocess.run(
        ["node", str(PRUEFUNG), *map(str, pfade)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    assert len(json.loads(lauf.stdout.splitlines()[-1])) >= 25


def test_ohne_recht_sind_sollwert_und_ladung_gesperrt():
    requires_ha()
    from custom_components.heatnexus.panel import _rechte_eintragen

    def daten():
        return {
            "heizkreise": [{"entity": "climate.a"}, {"entity": "climate.b"}],
            "steuerung": {"warmwasser": {"taste": {"entity": "switch.laden"}}},
        }

    rechte = SimpleNamespace(check_entity=lambda entity, _art: entity == "climate.a")
    gesperrt = daten()
    _rechte_eintragen(SimpleNamespace(permissions=rechte), gesperrt)
    assert "gesperrt" not in gesperrt["heizkreise"][0]
    assert gesperrt["heizkreise"][1]["gesperrt"] is True
    assert gesperrt["steuerung"]["warmwasser"]["taste"]["gesperrt"] is True

    ohne_benutzer = daten()
    _rechte_eintragen(None, ohne_benutzer)
    assert ohne_benutzer == daten()


def test_reinigung_und_hauptreinigung_tragen_verschiedene_symbole():
    requires_ha()
    from custom_components.heatnexus.panel.muster import SCHNELLZUGRIFF

    symbole = {art: SCHNELLZUGRIFF[art][2] for art in ("reinigung", "hauptreinigung")}
    assert symbole == {"reinigung": "mdi:broom", "hauptreinigung": "mdi:vacuum"}
