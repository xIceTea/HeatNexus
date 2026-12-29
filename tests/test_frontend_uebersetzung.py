"""Jeder übersetzte Text der Oberfläche hat eine englische Fassung."""

from __future__ import annotations

import json
from pathlib import Path
import re

WURZEL = Path(__file__).parent.parent / "custom_components" / "heatnexus"
# Hilfetexte stehen als `hilfe: "…"` in Tabellen und gehen erst im Fenster durch `_t`.
AUFRUF = re.compile(r'(?:\bt\(|\bsatz\(|\._t\(|\._tMit\(|\bhilfe:)\s*"([^"]+)"')
# Hinweise und die beiden Texte einer „+“-Taste übersetzt erst der Baustein, der sie zeichnet.
HELFER = re.compile(r'(?:\bhinweis:|_plusTaste\()\s*"([^"]+)"(?:,\s*"([^"]+)")?')
# Texte, die auf Englisch genauso lauten.
GLEICH = {"+ Block", "Block", "HeatNexus"}


def _entschluesselt(text: str) -> str:
    """Der Text, wie JavaScript ihn liest: `\u202f` wird zum Zeichen."""
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda t: chr(int(t[1], 16)), text)


def test_jeder_uebersetzte_text_steht_in_en_json():
    englisch = json.loads((WURZEL / "sprachen" / "en.json").read_text(encoding="utf-8"))
    verwendet = {
        _entschluesselt(text)
        for datei in (WURZEL / "frontend").rglob("*.js")
        for text in [
            *AUFRUF.findall(datei.read_text(encoding="utf-8")),
            *(t for paar in HELFER.findall(datei.read_text(encoding="utf-8")) for t in paar if t),
        ]
        if re.search(r"[^\W\d_]", text)
    }

    fehlen = sorted(verwendet - set(englisch) - GLEICH)

    assert not fehlen, f"ohne englische Fassung: {fehlen}"


def test_jede_beschriftung_des_karteneditors_steht_in_jedem_woerterbuch():
    """Der Editor übersetzt `label`, `title` und seine Feldnamen erst beim Zeichnen."""
    quelle = (WURZEL / "frontend" / "heatnexus-schaubild-editor.js").read_text(encoding="utf-8")
    tabelle = re.search(r"const BESCHRIFTUNG = \{(.*?)\};", quelle, re.S).group(1)
    texte = {
        *re.findall(r'(?:label|title): "([^"]+)"', quelle),
        *re.findall(r': "([^"]+)"', tabelle),
    }
    assert len(texte) > 30
    for sprache in ("en", "nl"):
        datei = WURZEL / "sprachen" / f"{sprache}.json"
        woerterbuch = json.loads(datei.read_text(encoding="utf-8"))
        fehlen = sorted(texte - set(woerterbuch))
        assert not fehlen, f"{sprache} ohne: {fehlen}"


def test_stunden_stehen_auf_niederlaendisch_als_u():
    """Niederländisch kürzt Stunden mit „u“ ab; die Einheit geht deshalb immer durch das Wörterbuch."""
    stunden = re.compile(r"[\d}][\u202f\u00a0 ]h(?!\w)")
    niederlaendisch = json.loads((WURZEL / "sprachen" / "nl.json").read_text(encoding="utf-8"))
    assert not [text for text in niederlaendisch.values() if stunden.search(text)]

    roh = re.compile(r"`[^`]*\$\{[^`]*\}\\u202fh\b[^`]*`")
    fest = [
        f"{datei.name}: {fund}"
        for datei in (WURZEL / "frontend").rglob("*.js")
        for fund in roh.findall(datei.read_text(encoding="utf-8"))
        if not re.search(r'_tMit\("[^"]*\\u202fh', fund)
    ]
    assert not fest, f"Stunden ohne Übersetzung: {fest}"


def test_die_einheit_am_eingabefeld_geht_durch_das_woerterbuch():
    """Am Zahlenfeld und im Eingabefenster steht die Einheit für sich; auf Niederländisch heißt „h“ dort „u“."""
    niederlaendisch = json.loads((WURZEL / "sprachen" / "nl.json").read_text(encoding="utf-8"))
    assert niederlaendisch["h"] == "u"
    teile = WURZEL / "frontend" / "teile"
    assert "zeichen.textContent = t(einheit)" in (teile / "zahlfeld.js").read_text(encoding="utf-8")
    assert "this._t(einheit)" in (teile / "befundeingabe.js").read_text(encoding="utf-8")


def _betriebsarten() -> dict[str, str]:
    quelle = (WURZEL / "frontend" / "ordnung.js").read_text(encoding="utf-8")
    block = re.search(r"BETRIEBSARTEN = \{(.*?)\};", quelle, re.S).group(1)
    return dict(re.findall(r'(\d+): "([^"]+)"', block))


def test_betriebsarten_gleichen_den_voreinstellungen_des_thermostats():
    deutsch = json.loads((WURZEL / "translations" / "de.json").read_text(encoding="utf-8"))
    klima = deutsch["entity"]["climate"]["heatnexus_climate"]
    assert _betriebsarten() == klima["state_attributes"]["preset_mode"]["state"]


def test_jede_betriebsart_steht_in_jedem_woerterbuch():
    for sprache in ("en", "nl"):
        datei = WURZEL / "sprachen" / f"{sprache}.json"
        woerterbuch = json.loads(datei.read_text(encoding="utf-8"))
        fehlen = sorted(set(_betriebsarten().values()) - set(woerterbuch))
        assert not fehlen, f"{sprache} ohne: {fehlen}"


def test_jeder_grund_ohne_nachspiel_steht_in_jedem_woerterbuch():
    quelle = (WURZEL / "frontend" / "teile" / "kennwerte.js").read_text(encoding="utf-8")
    block = re.search(r"KURVE_GRUENDE = \{(.*?)\};", quelle, re.S).group(1)
    gruende = dict(re.findall(r'(\w+): "([^"]+)"', block))
    assert set(gruende) == {"rekorder", "betriebsart", "frist", "fehler", "keine_werte"}
    for sprache in ("en", "nl"):
        datei = WURZEL / "sprachen" / f"{sprache}.json"
        woerterbuch = json.loads(datei.read_text(encoding="utf-8"))
        fehlen = sorted({_entschluesselt(t) for t in gruende.values()} - set(woerterbuch))
        assert not fehlen, f"{sprache} ohne: {fehlen}"


def test_die_seite_holt_keine_texte_aus_der_sprache_von_home_assistant():
    """Home Assistant übersetzt in die Sprache des Nutzers, die Seite folgt der Option."""
    treffer = [
        datei.name
        for datei in (WURZEL / "frontend").rglob("*.js")
        if re.search(r"formatEntityAttribute(Value|Name)", datei.read_text(encoding="utf-8"))
    ]
    assert not treffer


# Merkmale, die ein fester Text erreicht, ohne durch `_t` zu gehen.
FEST = re.compile(
    r'(?:\.(?:title|placeholder) = |setAttribute\("(?:title|aria-label|placeholder)", )"([^"]+)"'
    r'|(?:title|aria-label|placeholder)="([^"$]+)"'
)


def test_kein_merkmal_traegt_festen_deutschen_text():
    treffer = [
        f"{datei.name}: {text[0] or text[1]}"
        for datei in (WURZEL / "frontend").rglob("*.js")
        for text in FEST.findall(datei.read_text(encoding="utf-8"))
    ]
    assert not treffer, f"ohne _t: {treffer}"


def test_jeder_reitername_geht_durch_das_woerterbuch():
    """Reiterleiste und Griffe beim Anordnen beschriften ihre Reiter nicht erst im Übersetzungsdurchlauf."""
    quelltext = (WURZEL / "frontend" / "heatnexus-panel.js").read_text(encoding="utf-8")
    roh = re.findall(r"(?<!_t\()reiter\.titel\b", quelltext)
    assert not roh, f"{len(roh)} Reitername(n) ohne _t"
