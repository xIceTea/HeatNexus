"""Eine Anlage hinter der LON-Bridge im Panel: Werte statt Regler, Ursache eines Ausfalls im Klartext."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

PANEL = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "heatnexus"
    / "frontend"
    / "heatnexus-panel.js"
)


@pytest.fixture(scope="module")
def ansicht():
    if shutil.which("node") is None:
        pytest.skip("Node fehlt")
    lauf = subprocess.run(
        ["node", str(Path(__file__).parent / "js" / "nur-lesend.mjs"), str(PANEL)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout.splitlines()[-1])


def test_die_steuerung_zeigt_werte_statt_regler(ansicht):
    lesend, bedienbar = ansicht["steuerung"]["lesend"], ansicht["steuerung"]["bedienbar"]
    assert bedienbar["bedienung"] > 0 and lesend["bedienung"] == 0
    assert lesend["ids"] == ["nur-lesend", *bedienbar["ids"]]
    for wert in ("Sollwert21,0", "BetriebswahlAbsenkbetrieb", "korrektur1", "Abweichung5"):
        assert wert in lesend["text"]


def test_mit_eingeschaltetem_schreiben_laesst_sich_nur_die_korrektur_stellen(ansicht):
    lesend, korrektur = ansicht["steuerung"]["lesend"], ansicht["korrektur"]
    assert lesend["eingaben"] == [] and korrektur["eingaben"] == ["Behaglichkeitskorrektur"]
    # Das Zahlenfeld mit seinen beiden Tasten, sonst nichts.
    assert korrektur["bedienung"] == 3
    assert korrektur["ids"] == lesend["ids"]
    assert "nur die Behaglichkeitskorrektur verstellen" in korrektur["text"]
    assert "BetriebswahlAbsenkbetrieb" in korrektur["text"] and "Abweichung5" in korrektur["text"]


def test_die_zeile_steht_immer_oben_und_laesst_sich_nicht_verschieben(ansicht):
    assert "nur-lesend" in ansicht["oben"]["klasse"] and ansicht["oben"]["griffe"] == 0


def test_das_laufende_programm_rueckt_nicht_vor_die_zeile(ansicht):
    assert ansicht["laufend"] == ["zeile", "a|zeitprogramme:Kreis", "a|zeitprogramme:Ruhend"]


def test_zeitprogramme_lassen_sich_nur_ansehen_und_benennen(ansicht):
    assert "Aktivieren" in ansicht["zeitprogramme"]["bedienbar"]["text"]
    lesend = ansicht["zeitprogramme"]["lesend"]
    assert "Aktivieren" not in lesend["text"] and "Umbenennen" in lesend["text"]


def test_die_automatik_bietet_keine_einrichtung_an(ansicht):
    assert "ist das nicht möglich" in ansicht["automatik"]["lesend"]["text"]


def test_der_ausfall_nennt_ursache_und_naechsten_schritt(ansicht):
    titel, rat = ansicht["ausfall"]["lon_sender_aus"]
    assert titel == "Sender der LON-Bridge ist aus" and "Seite der LON-Bridge" in rat
    assert "Reparaturen" in ansicht["ausfall"]["lon_abgelehnt"][1]
    assert ansicht["link"] == {
        "lon_sender_aus": True,
        "lon_abgelehnt": True,
        "lon_keine_antwort": False,
        "anmeldung": False,
    }
    hinweis = ["/config/repairs"]
    assert ansicht["wege"] == {
        "lon_sender_aus": ["http://bridge.test"],
        "lon_abgelehnt": hinweis,
        "lon_keine_antwort": hinweis,
        "anmeldung": hinweis,
    }
    assert ansicht["ausfall"]["anmeldung"][0] == "Passwort abgelehnt"
