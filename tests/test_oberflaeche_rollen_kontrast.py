"""Rollen der Formsprache: Hauch, gewählt, gilt und aus halten ihren Kontrast in jedem Farbsatz.

Gerechnet wie in `test_oberflaeche_zeitprogramme_kontrast.py`, für jeden Satz in `PALETTEN`
und für die Vorgabe von Home Assistant hell und dunkel.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from tests.test_oberflaeche_zeitprogramme_kontrast import (
    _kontrast,
    _regeln,
    _ueber,
    _variablen,
    _wert,
)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

FRONTEND = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "frontend"
TEXT = 4.5
GRENZE = 3.0
STATUS = ("gut", "warnung", "fehler", "info", "warm", "sonne", "marke")
HAUCH_ROLLE = re.compile(r"var\(--hn-[a-z]+-hauch\)")

# Karte und Text der Vorgabe von Home Assistant (`color.globals.ts` Z. 46/344/347, neutral-05),
# Akzent `--ha-color-primary-40`; Stand `6496c9f`.
HOME_ASSISTANT = {
    "home_assistant_hell": {
        "--hn-grund": "#fafafa",
        "--hn-karte": "#ffffff",
        "--hn-text": "#141414",
    },
    "home_assistant_dunkel": {
        "--hn-grund": "#111111",
        "--hn-karte": "#1c1c1c",
        "--hn-text": "#e1e1e1",
    },
}

# Die Stellen mit einem Hauch hinter Schrift: Regel des Hintergrunds, dazu die Regel der Schrift
# oder die Schriftfarbe selbst, wenn sie geerbt ist.
HAUCH_STELLEN = {
    "Sonnentag am Heizkreis": ('.automatik-abzeichen[data-zustand="sonnentag"]', None),
    "Abweichung am Heizkreis": (".automatik-abzeichen", None),
    "Marke Sonnentag": (".automatik-marke.z-sonnentag", None),
    "Marke Heizpause": (".automatik-marke.z-heizpause", None),
    "Marke nur Warmwasser": (".automatik-marke.z-nur_ww", None),
    "Marke Programm": (".automatik-marke.z-programm", None),
    "Marke pausiert": (".automatik-marke.z-pausiert", None),
    "Marke Sicherheit": (".automatik-marke.z-sicherheit", None),
    "Marke Empfehlung": (".automatik-marke.z-empfehlung", None),
    "Empfehlung": (".automatik-hinweis.empfehlung", ".empfehlung-titel"),
    "Hinweis der Automatik": (".automatik-hinweis", "var(--hn-text)"),
    "Taste mit Umriss": (".automatik-knopf.umriss", None),
    "Neue Kachel": (".befund-kachel.plus .plus-kreis", ".befund-kachel.plus"),
    "Korrektur wirkt": (".automatik-korrekturmarke.wirkt", None),
    "Protokoll geschrieben": (".automatik-protokoll .art.geschrieben", None),
    "Protokoll schreibt": (".automatik-protokoll .art.schreibt", None),
    "Protokoll wechselt": (".automatik-protokoll .art.wechselt", None),
    "Protokoll abgelehnt": (".automatik-protokoll .art.abgelehnt", None),
    "Protokoll Budget": (".automatik-protokoll .art.budget", None),
    "Bewertung unerfüllt": (".bewertung.nein", None),
    "Anlage im Kartenkopf": (".karten-anlage", None),
    "Fragezeichen": (".fragezeichen", None),
    "Abzeichen": (".abzeichen", None),
    "Abzeichen Alarm": (".abzeichen.alarm", None),
    "Abzeichen Fehler": (".abzeichen.fehler", None),
    "Abzeichen Info": (".abzeichen.info", None),
    "Laufzeit": (".laufzeit", None),
    "Betonte Taste": (".zp-taste.betont", "var(--hn-text)"),
    "Laufende Spanne": (".zp-spanne.jetzt", "var(--hn-text)"),
}


@pytest.fixture(scope="module")
def stand(tmp_path_factory) -> dict:
    skript = tmp_path_factory.mktemp("rollen") / "rollen.mjs"

    def datei(name: str) -> str:
        return (FRONTEND / name).resolve().as_uri()

    attrappe = (Path(__file__).parent / "js" / "dom-attrappe.mjs").resolve().as_uri()
    skript.write_text(
        f"""
import {{ browserAttrappe }} from "{attrappe}";
browserAttrappe();
const {{ PALETTEN }} = await import("{datei("ordnung.js")}");
const {{ GRUND }} = await import("{datei("stil/grund.js")}");
const {{ STIL }} = await import("{datei("stil.js")}");
console.log(JSON.stringify({{ paletten: PALETTEN, grund: GRUND, stil: STIL }}));
""",
        encoding="utf-8",
    )
    lauf = subprocess.run(
        ["node", str(skript)], capture_output=True, text=True, encoding="utf-8", check=True
    )
    return json.loads(lauf.stdout)


def _umgebungen(stand: dict) -> dict[str, dict[str, str]]:
    """Je Satz alle Variablen: Rollen aus `grund.js`, darüber der Satz."""
    grund = _variablen(_regeln(stand["grund"])[":host"])
    saetze = {name: dict(werte) for name, werte in stand["paletten"].items()}
    for name, werte in HOME_ASSISTANT.items():
        saetze[name] = {**werte, "--primary-color": "#009ac7"}
    return {name: {**grund, **satz} for name, satz in saetze.items()}


def _deckend(umgebung: dict, farbe: str, unter):
    return _ueber(_wert(farbe, umgebung), unter)


def _knapp(paare: list[tuple[str, float]], mindestens: float) -> list[str]:
    return [f"{name}: {wert:.2f}" for name, wert in paare if wert < mindestens]


def _unterlagen(umgebung: dict) -> tuple[tuple[str, object], ...]:
    """Ein Hauch liegt auf der Karte oder auf einer Zeile mit Fläche."""
    karte = _wert("var(--hn-karte)", umgebung)
    return (("Karte", karte), ("Fläche", _deckend(umgebung, "var(--hn-flaeche)", karte)))


def _auf_hauch(stand: dict, hauch: str, schrift: str) -> list[tuple[str, float]]:
    paare = []
    for name, umgebung in _umgebungen(stand).items():
        for wo, unter in _unterlagen(umgebung):
            grund = _deckend(umgebung, hauch, unter)
            farbe = _deckend(umgebung, schrift, grund)
            paare.append((f"{name} {wo}", _kontrast(farbe, grund)))
    return paare


@pytest.mark.parametrize("status", STATUS)
def test_statusschrift_haelt_auf_ihrem_hauch(stand, status):
    paare = _auf_hauch(stand, f"var(--hn-{status}-hauch)", f"var(--hn-{status})")
    assert not _knapp(paare, TEXT), _knapp(paare, TEXT)


def test_akzentschrift_haelt_auf_dem_akzenthauch(stand):
    paare = _auf_hauch(stand, "var(--hn-akzent-hauch)", "var(--hn-akzent-schrift)")
    assert not _knapp(paare, TEXT), _knapp(paare, TEXT)


@pytest.mark.parametrize("flaeche", ["--hn-gewaehlt-hauch", "--hn-gilt-flaeche"])
def test_text_haelt_auf_gewaehlt_und_gilt(stand, flaeche):
    paare = []
    for name, umgebung in _umgebungen(stand).items():
        grund = _deckend(umgebung, f"var({flaeche})", _wert("var(--hn-karte)", umgebung))
        schrift = _deckend(umgebung, "var(--hn-text)", grund)
        paare.append((name, _kontrast(schrift, grund)))
    assert not _knapp(paare, TEXT), _knapp(paare, TEXT)


def test_aus_haelt_auf_karte_grund_und_flaeche(stand):
    paare = []
    for name, umgebung in _umgebungen(stand).items():
        karte = _wert("var(--hn-karte)", umgebung)
        for wo, unter in (
            ("Karte", karte),
            ("Grund", _wert("var(--hn-grund)", umgebung)),
            ("Fläche", _deckend(umgebung, "var(--hn-flaeche)", karte)),
        ):
            schrift = _deckend(umgebung, "var(--hn-aus)", unter)
            paare.append((f"{name} {wo}", _kontrast(schrift, unter)))
    assert not _knapp(paare, TEXT), _knapp(paare, TEXT)


@pytest.mark.parametrize("teil", [".t", ".raum"])
def test_die_vorhersage_im_tagesverlauf_bleibt_lesbar(stand, teil):
    regeln = _regeln(stand["grund"] + stand["stil"])
    stunde = {
        **regeln[f".automatik-stunde {teil}"],
        **regeln.get(f".automatik-stunde.plan {teil}", {}),
    }
    assert "opacity" not in stunde, "Deckkraft senkt den Kontrast unter den der Rolle"
    paare = []
    for name, umgebung in _umgebungen(stand).items():
        for wo, unter in _unterlagen(umgebung):
            schrift = _deckend(umgebung, stunde["color"], unter)
            paare.append((f"{name} {wo}", _kontrast(schrift, unter)))
    assert not _knapp(paare, TEXT), _knapp(paare, TEXT)


def test_eine_vorlaeufige_korrektur_bleibt_lesbar(stand):
    marke = _regeln(stand["grund"] + stand["stil"])[".automatik-korrekturmarke"]
    assert "opacity" not in marke, "Deckkraft senkt den Kontrast unter den der Rolle"
    paare = []
    for name, umgebung in _umgebungen(stand).items():
        unter = _deckend(umgebung, marke["background"], _wert("var(--hn-karte)", umgebung))
        paare.append((name, _kontrast(_deckend(umgebung, marke["color"], unter), unter)))
    assert not _knapp(paare, TEXT), _knapp(paare, TEXT)


def test_der_rand_von_gewaehlt_hebt_sich_von_jeder_nachbarflaeche_ab(stand):
    """WCAG 1.4.11: Der Zustand „gewählt“ hält 3:1 gegen Karte, Grund, Fläche, den eigenen Hauch und „gilt“."""
    paare = []
    for name, umgebung in _umgebungen(stand).items():
        karte = _wert("var(--hn-karte)", umgebung)
        rand = _deckend(umgebung, "var(--hn-gewaehlt-rand)", karte)
        for wo, nachbar in (
            ("Karte", _deckend(umgebung, "var(--hn-gewaehlt-flaeche)", karte)),
            ("Grund", _wert("var(--hn-grund)", umgebung)),
            ("Fläche", _deckend(umgebung, "var(--hn-flaeche)", karte)),
            ("Hauch", _deckend(umgebung, "var(--hn-gewaehlt-hauch)", karte)),
            ("Gilt", _deckend(umgebung, "var(--hn-gilt-flaeche)", karte)),
        ):
            paare.append((f"{name} {wo}", _kontrast(rand, nachbar)))
    assert not _knapp(paare, GRENZE), _knapp(paare, GRENZE)


@pytest.mark.parametrize("stelle", list(HAUCH_STELLEN))
def test_schrift_auf_dem_hauch_einer_stelle_haelt(stand, stelle):
    regeln = _regeln(stand["grund"] + stand["stil"])
    flaeche, schriftregel = HAUCH_STELLEN[stelle]
    hintergrund = regeln[flaeche]["background"]
    assert HAUCH_ROLLE.fullmatch(hintergrund), f"{flaeche} nimmt keine Hauch-Rolle: {hintergrund}"
    schrift = schriftregel if (schriftregel or "").startswith("var(") else None
    paare = _auf_hauch(stand, hintergrund, schrift or regeln[schriftregel or flaeche]["color"])
    assert not _knapp(paare, TEXT), _knapp(paare, TEXT)


@pytest.mark.parametrize("klasse", ["unter", "am", "leicht", "ueber"])
def test_der_anteil_im_balken_eines_raums_bleibt_lesbar(stand, klasse):
    regeln = _regeln(stand["stil"])
    schrift = regeln[f".befund-stapel > .{klasse}"]["color"]
    grund = regeln[f".befund-stapel .{klasse}"]["background"]
    paare = []
    for name, umgebung in _umgebungen(stand).items():
        umgebung = {**_variablen(_regeln(stand["stil"])[":host"]), **umgebung}
        paare.append((name, _kontrast(_wert(schrift, umgebung), _wert(grund, umgebung))))
    assert not _knapp(paare, TEXT), _knapp(paare, TEXT)


@pytest.mark.parametrize(("zustand", "rolle"), [("heizpause", "at"), ("nur_ww", "ww")])
def test_zustandsmarken_faerben_nur_den_punkt(stand, zustand, rolle):
    """Schrift in at oder ww erreicht auf hellem Hauch keine 4,5:1; wie HA-Chips trägt nur der Punkt die Farbe."""
    regeln = _regeln(stand["grund"] + stand["stil"])
    assert regeln[f".automatik-marke.z-{zustand}"]["color"] == "var(--hn-text)"
    assert regeln[f".automatik-marke.z-{zustand}::before"]["background"] == f"var(--hn-{rolle})"


@pytest.mark.parametrize("schrift", ["var(--hn-text)", "var(--hn-gedaempft)"])
def test_die_schrift_der_kachel_haelt_ihren_kontrast_auf_der_flaeche(stand, schrift):
    paare = []
    for name, umgebung in _umgebungen(stand).items():
        grund = _deckend(umgebung, "var(--hn-flaeche)", _wert("var(--hn-karte)", umgebung))
        paare.append((name, _kontrast(_deckend(umgebung, schrift, grund), grund)))
    assert not _knapp(paare, TEXT)


def test_der_fuss_der_kachel_haelt_seinen_kontrast(stand):
    farbe = _regeln(stand["stil"])[".kachel-fuss"]["color"]
    paare = []
    for name, umgebung in _umgebungen(stand).items():
        for wo in ("var(--hn-karte)", "color-mix(in srgb, var(--hn-text) 5%, var(--hn-karte))"):
            grund = _wert(wo, umgebung)
            paare.append((f"{name} {wo}", _kontrast(_deckend(umgebung, farbe, grund), grund)))
    assert not _knapp(paare, TEXT)


FORMROLLEN = {
    "--hn-radius-karte": "16px",
    "--hn-radius-zeile": "12px",
    "--hn-radius-taste": "10px",
    "--hn-radius-feld": "8px",
    "--hn-radius-pille": "999px",
    "--hn-radius-kreis": "50%",
    "--hn-abstand-karte-y": "14px",
    "--hn-abstand-karte-x": "16px",
    "--hn-abstand-karte": "var(--hn-abstand-karte-y) var(--hn-abstand-karte-x)",
    "--hn-gesperrt": "0.38",
    "--hn-aus": "var(--hn-gedaempft)",
    "--hn-gilt": "var(--hn-akzent)",
    "--hn-gewaehlt-flaeche": "var(--hn-karte)",
    "--hn-hauch-anteil": "12%",
    # HA `semantic.globals.ts` Z. 10/12 (`6496c9f`); der Rückfall gilt nur außerhalb von HA.
    "--hn-schatten-angehoben": "var(--ha-box-shadow-s, 0 1px 2px 0 rgba(0, 0, 0, 0.08), 0 1px 3px 0 rgba(0, 0, 0, 0.12))",
    "--hn-schatten-schwebend": "var(--ha-box-shadow-l, 0 6px 12px -3px rgba(0, 0, 0, 0.12), 0 16px 32px -6px rgba(0, 0, 0, 0.2))",
}


def test_die_formrollen_stehen_in_grund(stand):
    host = _variablen(_regeln(stand["grund"])[":host"])
    falsch = {name: host.get(name) for name, wert in FORMROLLEN.items() if host.get(name) != wert}
    assert not falsch, falsch


@pytest.mark.parametrize(
    "stufe",
    [
        "schrift-11",
        "schrift-12",
        "schrift-13",
        "schrift-14",
        "schrift-17",
        "zahl-20",
        "zahl-30",
        "zahl-32",
        "zahl-44",
    ],
)
def test_schriftstufen_wachsen_mit_home_assistant(stand, stufe):
    host = _variablen(_regeln(stand["grund"])[":host"])
    groesse = re.search(r"\d+$", stufe)[0]
    assert host.get(f"--hn-{stufe}") == f"calc({groesse}px * var(--ha-font-size-scale, 1))"


def test_kein_satz_setzt_die_neuen_rollen(stand):
    """Die Rollen leiten sich aus Akzent, Status und Karte ab; ein Satz färbt sie über diese."""
    neu = [
        n
        for n in _variablen(_regeln(stand["grund"])[":host"])
        if "hauch" in n or "gewaehlt" in n or "gilt" in n
    ]
    assert neu
    gesetzt = [
        f"{satz} {n}" for satz, werte in stand["paletten"].items() for n in neu if n in werte
    ]
    assert not gesetzt, gesetzt
