"""Erste Antwort auf eine neue Idee in den Diskussionen.

Die Antwort folgt der Sprache des Beitrags und nennt die Baureihe, um die es geht.
Titel und Text kommen aus den Umgebungsvariablen TITEL und TEXT.
"""

from __future__ import annotations

import os
import re
import sys

# Wörter, die nur in einer der drei Sprachen häufig sind.
SIGNALWOERTER: dict[str, frozenset[str]] = {
    "de": frozenset(
        [
            "der",
            "die",
            "das",
            "und",
            "ist",
            "nicht",
            "ich",
            "mit",
            "für",
            "ein",
            "eine",
            "auf",
            "es",
            "zu",
            "wird",
            "wenn",
            "auch",
            "dass",
            "bei",
            "von",
            "im",
            "den",
            "dem",
            "sich",
            "kann",
            "wäre",
            "gibt",
            "über",
            "noch",
            "nur",
            "mein",
            "meine",
            "angezeigt",
        ]
    ),
    "en": frozenset(
        [
            "the",
            "and",
            "not",
            "with",
            "for",
            "to",
            "of",
            "it",
            "this",
            "that",
            "are",
            "be",
            "can",
            "would",
            "on",
            "as",
            "at",
            "my",
            "from",
            "have",
            "when",
            "there",
            "shown",
            "does",
            "doesn't",
            "should",
            "please",
        ]
    ),
    "nl": frozenset(
        [
            "de",
            "het",
            "een",
            "en",
            "niet",
            "met",
            "voor",
            "van",
            "dat",
            "op",
            "te",
            "zijn",
            "ik",
            "wordt",
            "kan",
            "bij",
            "ook",
            "naar",
            "mijn",
            "als",
            "er",
            "geen",
            "wel",
            "wordt",
            "graag",
        ]
    ),
}

BAUREIHE = re.compile(
    r"\b(puro|bio|log|vario|duo|aero|fire|silva|mino|multi|pellets)\s?win\b", re.IGNORECASE
)

TEXTE: dict[str, dict[str, str]] = {
    "de": {
        "geraet": "Danke für den Vorschlag. Ob HeatNexus deine {geraet} richtig erkennt, sehe ich "
        "am schnellsten am Diagnose-Export deiner Anlage.",
        "allgemein": "Danke für den Vorschlag. Ich schaue ihn mir an und antworte hier. "
        "Dabei hilft mir der Diagnose-Export deiner Anlage, weil ich daran sehe, ob deine "
        "Steuerung den nötigen Wert liefert.",
        "export": "Du findest ihn in Home Assistant unter Einstellungen → Geräte & Dienste → "
        "HeatNexus → ⋮ → Diagnose herunterladen. IP-Adresse, Passwort und Seriennummer sind "
        "darin geschwärzt, deshalb kannst du die Datei hier anhängen.",
        "und": "und",
    },
    "en": {
        "geraet": "Thanks for the suggestion. The quickest way for me to see whether "
        "HeatNexus detects your {geraet} correctly is the diagnostics export of your system.",
        "allgemein": "Thanks for the suggestion. I'll look into it and reply here. The "
        "diagnostics export of your system helps me with that, because it shows whether "
        "your controller provides the value needed.",
        "export": "In Home Assistant you find it under Settings → Devices & services → "
        "HeatNexus → ⋮ → Download diagnostics. IP address, password and serial number are "
        "redacted in it, so you can attach the file here.",
        "und": "and",
    },
    "nl": {
        "geraet": "Bedankt voor het voorstel. Of HeatNexus je {geraet} goed herkent, zie ik het "
        "snelst aan de diagnose-export van je installatie.",
        "allgemein": "Bedankt voor het voorstel. Ik bekijk het en antwoord hier. De "
        "diagnose-export van je installatie helpt me daarbij, omdat ik daarin zie of je "
        "regeling de benodigde waarde levert.",
        "export": "Je vindt die in Home Assistant onder Instellingen → Apparaten & diensten → "
        "HeatNexus → ⋮ → diagnose downloaden. IP-adres, wachtwoord en serienummer zijn daarin "
        "afgeschermd, dus je kunt het bestand hier toevoegen.",
        "und": "en",
    },
}


def _abschnitte(text: str) -> list[str]:
    """Die Antworten auf die Felder der Vorlage, ohne Überschriften, Haken und Leerfelder."""
    teile = re.split(r"^###\s.*$", text, flags=re.MULTILINE)
    abschnitte = []
    for teil in teile:
        zeilen = [
            z
            for z in teil.splitlines()
            if not re.match(r"\s*- \[[ xX]\]", z) and z.strip() != "_No response_"
        ]
        if inhalt := "\n".join(zeilen).strip():
            abschnitte.append(inhalt)
    return abschnitte


def sprache(text: str) -> str:
    """Die Sprache des Beitrags; ohne erkennbare Wörter Englisch."""
    woerter = re.findall(r"[a-zäöüß']+", text.lower())
    punkte = {s: sum(w in signal for w in woerter) for s, signal in SIGNALWOERTER.items()}
    punkte["de"] += sum(1 for w in woerter if re.search(r"[äöüß]", w))
    beste = max(punkte, key=punkte.get)
    return beste if punkte[beste] else "en"


def baureihen(text: str) -> list[str]:
    """Die genannten Baureihen in der Schreibweise des Herstellers, ohne Dopplung."""
    namen = [f"{m.group(1).capitalize()}WIN" for m in BAUREIHE.finditer(text)]
    return list(dict.fromkeys(namen))


def antwort(titel: str, text: str) -> str:
    """Die Antwort auf eine neue Idee aus Titel und Beitrag."""
    abschnitte = _abschnitte(text)
    eigenes = "\n".join(abschnitte)
    texte = TEXTE[sprache(f"{titel}\n{eigenes}")]
    # Nur der Wunsch selbst zählt; das Feld zur Anlage nennt fast immer eine Baureihe.
    wunsch = f"{titel}\n{abschnitte[0] if abschnitte else ''}"
    if namen := baureihen(wunsch):
        geraet = (
            namen[0] if len(namen) == 1 else f"{', '.join(namen[:-1])} {texte['und']} {namen[-1]}"
        )
        einleitung = texte["geraet"].format(geraet=geraet)
    else:
        einleitung = texte["allgemein"]
    return f"{einleitung}\n\n{texte['export']}\n"


if __name__ == "__main__":
    text = antwort(os.environ.get("TITEL", ""), os.environ.get("TEXT", ""))
    sys.stdout.buffer.write(text.encode("utf-8"))
