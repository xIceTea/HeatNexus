"""Dekodierung der Windhager-Störungen aus dem FE01msg-Feld.

Die Geräte-Discovery liefert je Gerät ein FE01msg, z.B. "PUR 09  OK" (kein
Fehler) oder "PUR 09E346" (Fehler 346). Mehrere Störungen reihen sich als
weitere E<code>-Einträge an. Die Codes werden über error_texts_<sprache>.json
(generiert aus den offiziellen Windhager-emStrIds) in Klartext + Handlungs-
empfehlung übersetzt. Dazu kommt `behebung`, die ausführliche Abhilfe aus den
Störungstabellen der Bedienungsanleitungen, für en und nl eigens übersetzt.
"""

from __future__ import annotations

from functools import lru_cache
import json
import os
import re
from typing import Any

# Code-Muster im FE01msg: E=Fehler, A=Alarm, I=Info, gefolgt von der Nummer.
_CODE_RE = re.compile(r"([EAI])(\d{2,4})")
KATEGORIE = {"E": "FE", "A": "AL", "I": "IN"}
# Sprachen mit mitgelieferter Tabelle; die übrigen fallen auf Deutsch zurück.
SPRACHEN = ("de", "en", "nl")
_ART = {
    "de": {"E": "Fehler", "A": "Alarm", "I": "Info"},
    "en": {"E": "Error", "A": "Alarm", "I": "Info"},
    "nl": {"E": "Fout", "A": "Alarm", "I": "Info"},
}
_UNBEKANNT = {"de": "Unbekannter Code", "en": "Unknown code", "nl": "Onbekende code"}
_KEINE = {"de": "Keine Störung", "en": "No fault", "nl": "Geen storing"}


def textsprache(sprache: str | None) -> str:
    """Die Sprache, in der Meldungstexte erscheinen."""
    return sprache if sprache in SPRACHEN else "de"


def keine_stoerung(sprache: str | None = "de") -> str:
    """Der Zustand, wenn nichts ansteht."""
    return _KEINE[textsprache(sprache)]


def unbekannt(code: int, sprache: str | None = "de") -> str:
    """Der Zustand für einen Code, den keine Tabelle kennt."""
    return f"{_UNBEKANNT[textsprache(sprache)]} {code}"


def ist_alarm(code: int) -> bool:
    """Ob die Steuerung den Code als Alarm meldet, nicht als Fehler oder Info."""
    return f"AL{code}" in _table("de")


def art_des_codes(code: int) -> str:
    """Kennbuchstabe (E, A, I) zu einem Code ohne Angabe der Art; ein unbekannter gilt als Fehler."""
    if ist_alarm(code):
        return "A"
    return "I" if f"IN{code}" in _table("de") else "E"


@lru_cache(maxsize=len(SPRACHEN))
def _table(sprache: str = "de") -> dict:
    if sprache not in SPRACHEN:
        return {}
    path = os.path.join(os.path.dirname(__file__), f"error_texts_{sprache}.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def texte_des_knotens(client: Any, knoten: int) -> tuple[dict | None, str]:
    """Störungstexte und Sprache des Geräts, von dem eine Meldung stammt."""
    for beschreibung in getattr(client, "devices", None) or []:
        if str(beschreibung.get("node_id")) == str(knoten) and beschreibung.get("stoerungstexte"):
            return beschreibung["stoerungstexte"], beschreibung.get("sprache") or client.sprache
    return None, getattr(client, "sprache", None) or "de"


def meldungscodes(raw: str | None) -> list[tuple[str, int]]:
    """Kennbuchstabe (E, A, I) und Code jeder Meldung in einem FE01msg, ohne Texte."""
    return [(buchstabe, int(code)) for buchstabe, code in _CODE_RE.findall(raw or "")]


def busausfall_gemeldet(daten: dict) -> bool:
    """Ob die Steuerung den Ausfall eines Moduls selbst meldet: AL 186 „Keine Kommunikation mit MES Modul“."""
    if any(("A", 186) in meldungscodes(roh) for roh in (daten.get("status") or {}).values()):
        return True
    return any(
        e.get("aktiv") and e.get("symbol") == "A" and str(e.get("code")).lstrip("0") == "186"
        for e in daten.get("stoerspeicher") or []
    )


def artname(buchstabe: str, sprache: str = "de") -> str:
    """„Fehler“, „Alarm“ oder „Info“ in der Sprache; eine unbekannte Art gilt als Fehler."""
    return _ART[sprache].get(buchstabe, _ART[sprache]["E"])


def _lookup(cat: str, code: int, sprache: str = "de") -> dict:
    """Eintrag zu Kategorie+Code, mit Fallback über alle Kategorien und auf Deutsch."""
    for table in (_table(sprache), _table("de")):
        for c in (cat, "FE", "AL", "IN"):
            entry = table.get(f"{c}{code}")
            if entry:
                return entry
    return {}


def parse_messages(raw: str | None, zusatz: dict | None = None, sprache: str = "de") -> list[dict]:
    """Aktive Störungen aus einem FE01msg-String extrahieren.

    'PUR 09E346' -> [{'code': 346, 'kind': 'Fehler',
                      'text': 'Verkleidungstür offen',
                      'info': 'Verkleidungstür schließen, ...',
                      'behebung': 'Kessel geht in den Ausbrand. ...'}]
    'PUR 09  OK' -> []

    ``zusatz`` sind die Störungstexte, die die Anlage selbst mitführt. Sie
    gelten vor der mitgelieferten Tabelle, weil sie zur Fassung der Steuerung
    und zur eingestellten Sprache passen. Eine Handlungsempfehlung führt die
    Steuerung nicht mit; die bleibt aus der Tabelle der ``sprache``.
    ``behebung`` ist None, wo die Anleitungen zum Code nichts sagen.
    """
    treffer = _CODE_RE.findall(raw or "")
    if not treffer:
        return []
    out: list[dict] = []
    seen: set[tuple[str, int]] = set()
    # Nach dem Ablegen als JSON sind die Schlüssel Text statt Zahl. Die Tabelle
    # der Anlage umfasst alle Codes ihrer Baureihe; sie erst hier umzuschreiben
    # hält den Normalfall – keine Störung – frei von dieser Arbeit.
    vom_geraet = {int(code): text for code, text in (zusatz or {}).items()}
    sprache = textsprache(sprache)
    for letter, num in treffer:
        code = int(num)
        if (letter, code) in seen:
            continue
        seen.add((letter, code))
        entry = _lookup(KATEGORIE.get(letter, "FE"), code, sprache)
        out.append(
            {
                "code": code,
                "symbol": letter,
                "kind": artname(letter, sprache),
                "text": vom_geraet.get(code) or entry.get("text", _UNBEKANNT[sprache]),
                "info": entry.get("info"),
                "behebung": entry.get("behebung"),
            }
        )
    return out


def preload() -> None:
    """Störungstexte einlesen (siehe device_db.preload)."""
    for sprache in SPRACHEN:
        _table(sprache)
