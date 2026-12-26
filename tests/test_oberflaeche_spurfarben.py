"""Spuren der Auswertung: Menge in einer Farbe, Bewertung in Grün, Gelb, Blau und Orange, kein Rot.

In Node gegen die DOM-Attrappe gefahren; die Kontraste der Rollen misst
`test_oberflaeche_zeitprogramme_kontrast.py`.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
FRONTEND = WURZEL / "custom_components" / "heatnexus" / "frontend"
PANEL_JS = FRONTEND / "heatnexus-panel.js"
SPURFARBEN = Path(__file__).parent / "js" / "befund-spurfarben.mjs"

AUS = "var(--zp-aus)"
BEWERTUNG = {"var(--bk-gut)", "var(--bk-hinweis)", "var(--bk-kalt)", "var(--bk-warm)", AUS}
MENGEN = ("heizgrenze", "energie", "starts", "vorlauf", "laufzeit", "abgas", "arbeitszahl")
BEWERTUNGEN = ("raeume", "naechte", "pflege_offen", "pflege_knapp", "vorrat")


@pytest.fixture(scope="module")
def farben() -> dict:
    lauf = subprocess.run(
        ["node", str(SPURFARBEN), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def _menge(ton: str) -> bool:
    return ton == AUS or re.fullmatch(
        r"color-mix\(in oklab, var\(--hn-menge\) \d+%, var\(--hn-karte\)\)", ton
    )


@pytest.mark.parametrize("kennwert", MENGEN)
def test_eine_menge_steht_in_der_mengenfarbe(farben, kennwert):
    toene = farben["spuren"][kennwert]
    assert toene and all(_menge(ton) for ton in toene), toene


@pytest.mark.parametrize("kennwert", BEWERTUNGEN)
def test_eine_bewertung_steht_in_den_bewertungsfarben(farben, kennwert):
    toene = farben["spuren"][kennwert]
    assert toene and set(toene) <= BEWERTUNG, toene


def test_zu_kalt_ist_blau_zu_warm_orange(farben):
    """Unter Ziel blau, am Ziel grün, leicht darüber gelb, weit darüber orange; Rot bleibt Störungen."""
    assert farben["spuren"]["raeume"] == [
        "var(--bk-kalt)",
        "var(--bk-gut)",
        "var(--bk-hinweis)",
        "var(--bk-warm)",
    ]
    assert farben["spuren"]["naechte"] == [
        "var(--bk-gut)",
        "var(--bk-warm)",
        "var(--bk-kalt)",
    ]


def test_mehr_ist_kraeftiger(farben):
    anteile = [int(re.search(r"(\d+)%", ton)[1]) for ton in farben["spuren"]["laufzeit"]]
    assert anteile == sorted(anteile) and anteile[-1] == 100, anteile


@pytest.mark.parametrize("kennwert", ["vorlauf", "laufzeit", "abgas", "arbeitszahl", "energie"])
def test_balken_und_punkte_im_fenster_folgen_der_mengenfarbe(farben, kennwert):
    klassen = farben["fenster"][kennwert]
    assert klassen and all(k.split()[-1] == "menge" for k in klassen), klassen


def test_der_stil_der_auswertung_kennt_kein_rot_und_keine_waermeskala():
    """Spuren, Balken und Stapel nehmen nur die Rollen; die Wärmeskala gehört den Zeitprogrammen."""
    stil = (FRONTEND / "stil" / "befund.js").read_text(encoding="utf-8")
    kachel = (FRONTEND / "teile" / "befundkachel.js").read_text(encoding="utf-8")
    for quelle in (stil, kachel):
        assert not re.search(r"--zp-(w\d|rot|orange|blau)", quelle)
    for regel in re.findall(r"\.befund-(?:feld \.balken|stapel)[^{]*\{[^}]*\}", stil):
        assert "--hn-gut" not in regel and "--hn-sonne" not in regel, regel


def test_naechte_im_fenster_zeigen_die_richtung(farben):
    """Eine Nacht über dem Absenkziel ist orange, eine darunter blau, eine im Band grün."""
    assert farben["fenster"]["naechte"][:3] == ["punkt an", "punkt warm", "punkt kalt"]


def test_fenster_stehen_mittig_ueber_dem_panel():
    """Neben der Seitenleiste von Home Assistant, nicht über ihr."""
    stil = (FRONTEND / "stil" / "dialog.js").read_text(encoding="utf-8")
    assert "padding-left: calc(16px + var(--ha-sidebar-width, 0px));" in stil


def test_preis_kosten_und_raeume_haben_ein_breites_fenster():
    """Ein Kennwert ist Zahl, Satz und Bild; Balken von Preis, Kosten und Räumen brauchen mehr Platz."""
    stil = (FRONTEND / "stil" / "befund.js").read_text(encoding="utf-8")
    assert ".dialog.befund-fenster { max-width: 520px; }" in stil
    breit = ".dialog.befund-fenster:is(.breit, .imblick-auswahl) { max-width: clamp(720px, 70vw, 1200px); }"
    assert breit in stil
    fenster = (FRONTEND / "teile" / "befundfenster.js").read_text(encoding="utf-8")
    assert 'const BREIT = [...GELD, "raeume"];' in fenster


def test_nur_mit_gemessenem_strom_heisst_es_arbeitszahl(farben):
    """Der COP der Anlage ist eine Momentanzahl; sein Mittel ist keine Arbeitszahl."""
    assert farben["leistungszahl"] == [
        "Arbeitszahl der letzten 28 Tage",
        "Mittlerer COP der letzten 28 Tage",
    ]
