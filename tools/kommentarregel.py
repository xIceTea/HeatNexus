"""Prüft neu hinzugekommene Kommentare und Docstrings auf ihre Länge.

Erlaubt sind höchstens drei Zeilen je Block; geprüft wird nur, was eine
Änderung hinzufügt. `--datei`, `--gestaged` und `--bereich` wählen die Quelle.
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
import io
from pathlib import Path
import re
import subprocess
import sys
import tokenize

MAX_ZEILEN = 3


@dataclass(frozen=True)
class Befund:
    """Eine Fundstelle: Datei, Zeile, Art, Anfang des Textes."""

    datei: str
    zeile: int
    art: str
    text: str

    def __str__(self) -> str:
        """Eine Zeile für Hook, CI und Kommandozeile."""
        return f"{self.datei}:{self.zeile} – {self.art}: „{self.text}“"


def kommentarbloecke(quelle: str) -> list[tuple[int, int, str]]:
    """Zusammenhängende Kommentarzeilen als (erste Zeile, Anzahl, Anfang)."""
    bloecke: list[tuple[int, int, str]] = []
    start = letzte = 0
    anfang = ""
    try:
        marken = list(tokenize.generate_tokens(io.StringIO(quelle).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return bloecke
    for marke in marken:
        # Nur Kommentare, die eine Zeile für sich haben. Was hinter Code steht,
        # gehört zu dieser Zeile und bildet keinen Block.
        if marke.type != tokenize.COMMENT or marke.line[: marke.start[1]].strip():
            continue
        zeile = marke.start[0]
        if start and zeile == letzte + 1:
            letzte = zeile
            continue
        if start:
            bloecke.append((start, letzte - start + 1, anfang))
        start = letzte = zeile
        anfang = marke.string.lstrip("# ").strip()
    if start:
        bloecke.append((start, letzte - start + 1, anfang))
    return bloecke


def docstrings(quelle: str) -> list[tuple[int, int, str]]:
    """Docstrings als (erste Zeile, Zeilen nach der Zusammenfassung, Anfang).

    Leerzeilen zählen nicht mit: Sie gliedern, sie erzählen nicht.
    """
    try:
        baum = ast.parse(quelle)
    except SyntaxError:
        return []
    gefunden: list[tuple[int, int, str]] = []
    traeger = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for knoten in ast.walk(baum):
        if not isinstance(knoten, traeger):
            continue
        text = ast.get_docstring(knoten, clean=False)
        if text is None:
            continue
        zeilen = text.splitlines()
        koerper = [z for z in zeilen[1:] if z.strip()]
        gefunden.append((knoten.body[0].lineno, len(koerper), zeilen[0].strip() or "(Docstring)"))
    return gefunden


def _kern(text: str) -> list[str]:
    """Zeilen ohne Rand und Unterstriche – ein umbenannter Name bleibt dieselbe Zeile."""
    return [z.strip().replace("_", "") for z in text.splitlines() if z.strip()]


def _verschoben(quelle: str, erste: int, laenge: int, bestand: str) -> bool:
    """Ob der Block im Kern schon in der Vergleichsfassung steht.

    Umgezogen oder um wenige Zeilen geändert zählt nicht als neu; neu ist ein
    Block erst, wenn mehr als MAX_ZEILEN seiner Zeilen dort fehlen.
    """
    zeilen = _kern("\n".join(quelle.splitlines()[erste - 1 : erste - 1 + max(laenge, 1)]))
    alt = set(_kern(bestand))
    return bool(zeilen) and sum(z not in alt for z in zeilen) <= MAX_ZEILEN


def pruefe(datei: str, quelle: str, neue_zeilen: set[int], bestand: str = "") -> list[Befund]:
    """Befunde einer Datei – nur Blöcke, die neue Zeilen enthalten.

    `bestand` ist der Python-Bestand der Vergleichsfassung. Steht ein Block
    dort wörtlich, wurde er verschoben und zählt nicht als neu.
    """
    befunde: list[Befund] = []
    for art, stellen, zugabe in (
        ("Kommentarblock", kommentarbloecke(quelle), 0),
        # Die beiden Zeilen mit den Anführungszeichen zählen zum Bereich.
        ("Docstring", docstrings(quelle), 2),
    ):
        for erste, laenge, anfang in stellen:
            bereich = set(range(erste, erste + max(laenge + zugabe, 1)))
            if laenge <= MAX_ZEILEN or not (neue_zeilen & bereich):
                continue
            if bestand and _verschoben(quelle, erste, laenge + zugabe, bestand):
                continue
            befunde.append(
                Befund(datei, erste, f"{art} mit {laenge} Zeilen (erlaubt {MAX_ZEILEN})", anfang)
            )
    return befunde


def neue_zeilen(diff: str) -> dict[str, set[int]]:
    """Aus einem Diff je Datei die Nummern der hinzugefügten Zeilen lesen."""
    je_datei: dict[str, set[int]] = {}
    datei = ""
    zeile = 0
    for text in diff.splitlines():
        if text.startswith("+++ b/"):
            datei = text[6:]
            continue
        if kopf := re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", text):
            zeile = int(kopf.group(1))
            continue
        if text.startswith("+++") or text.startswith("---"):
            continue
        if text.startswith("+"):
            je_datei.setdefault(datei, set()).add(zeile)
            zeile += 1
        elif not text.startswith("-"):
            zeile += 1
    return je_datei


def _bestand(auswahl: str, wurzel: Path) -> str:
    """Der Python-Bestand der Vergleichsfassung, als ein Text.

    Ein Block, der dort wörtlich schon steht, ist kein neuer Text – er wurde
    nur verschoben. Eine Aufteilung erkennt `git diff -M` nicht.
    """
    basis = auswahl.split("...")[0] if "..." in auswahl else "HEAD"
    dateien = _git("ls-tree", "-r", "--name-only", basis, wurzel=wurzel).splitlines()
    namen = [f"{basis}:{name}" for name in dateien if name.endswith(".py")]
    # Ein Aufruf für alle Dateien: Je Datei ein eigener kostet auf einer Netzfreigabe Minuten.
    antwort = subprocess.run(
        ["git", "cat-file", "--batch"],
        cwd=wurzel,
        input="\n".join(namen).encode(),
        capture_output=True,
    ).stdout
    teile: list[str] = []
    stelle = 0
    while (kopfende := antwort.find(b"\n", stelle)) != -1:
        kopf = antwort[stelle:kopfende].split()
        stelle = kopfende + 1
        if kopf[-1] == b"missing":
            continue
        ende = stelle + int(kopf[-1])
        teile.append(antwort[stelle:ende].decode("utf-8"))
        stelle = ende + 1
    return "\n".join(teile)


def pruefe_diff(diff: str, wurzel: Path, nur: str | None = None, bestand: str = "") -> list[Befund]:
    """Alle Python-Dateien eines Diffs prüfen, wahlweise nur eine davon."""
    befunde: list[Befund] = []
    for datei, zeilen in sorted(neue_zeilen(diff).items()):
        pfad = wurzel / datei
        if not datei.endswith(".py") or not pfad.is_file():
            continue
        if nur and datei != nur:
            continue
        befunde += pruefe(datei, pfad.read_text(encoding="utf-8"), zeilen, bestand)
    return befunde


def _git(*argumente: str, wurzel: Path) -> str:
    ergebnis = subprocess.run(
        ["git", *argumente], cwd=wurzel, capture_output=True, text=True, encoding="utf-8"
    )
    return ergebnis.stdout or ""


def main(argv: list[str] | None = None) -> int:
    """Befunde ausgeben; 1 heißt: es gibt welche."""
    zerleger = argparse.ArgumentParser(description="Kommentarlänge neuer Zeilen prüfen")
    zerleger.add_argument("--datei", help="nur diese Datei prüfen, repo-relativ")
    zerleger.add_argument("--gestaged", action="store_true", help="den vorgemerkten Stand prüfen")
    zerleger.add_argument("--bereich", help="einen Commit-Bereich prüfen, z.B. origin/main...HEAD")
    zerleger.add_argument("--wurzel", default=".", help="Wurzel des Repos")
    argumente = zerleger.parse_args(argv)

    wurzel = Path(argumente.wurzel).resolve()
    # `-M` erkennt Umbenennungen; ohne das gilt eine verschobene Datei als neu
    # und ihr ganzer Bestand schlüge an. Gefiltert wird erst danach, denn die
    # Erkennung braucht beide Seiten im Diff.
    auswahl = "--cached" if argumente.gestaged else (argumente.bereich or "HEAD")
    diff = _git("diff", auswahl, "--unified=0", "-M", "--", "*.py", wurzel=wurzel)
    nur = Path(argumente.datei).as_posix() if argumente.datei else None
    befunde = pruefe_diff(diff, wurzel, nur=nur)
    # Den ganzen Bestand lesen dauert; nötig ist er nur, um Verschobenes auszunehmen.
    if befunde:
        befunde = pruefe_diff(diff, wurzel, nur=nur, bestand=_bestand(auswahl, wurzel))
    for befund in befunde:
        print(befund)
    return 1 if befunde else 0


if __name__ == "__main__":
    sys.exit(main())
