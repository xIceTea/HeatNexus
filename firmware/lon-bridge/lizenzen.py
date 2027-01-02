"""Die Lizenzen der fremden Bausteine, die in einem fertigen Bau wirklich enthalten sind.

Was enthalten ist, steht in den Karten des Linkers für Firmware und Bootloader. Den Text liefert der
Quelltext jedes Bausteins; fehlt er, ist das ein Fehler und kein leerer Eintrag.
"""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import re

TEXTE = Path(__file__).resolve().parent / "lizenztexte"
NAME = re.compile(r"(LICEN[SC]E|COPYING)", re.IGNORECASE)
KOPF = 8000
VOLLTEXT = re.compile(
    r"Redistribution and use|Permission is hereby granted|Permission to use, copy"
)
# Fertige Bibliotheken, deren Text nicht neben ihnen liegt: Datei ab ESP-IDF und Abschnitt darin.
WOANDERS = {"libxt_hal.a": ("docs/en/COPYRIGHT.rst", "Xtensa libhal MIT License")}
GCC = ("libgcc.a", "libstdc++.a")


class Fehlt(Exception):
    """Zu einem enthaltenen Baustein gibt es keinen Lizenztext."""


def lizenzen(bau: Path) -> str:
    """Alle Texte eines Baus, gleiche nur einmal, jeweils mit den Bausteinen, für die sie gelten."""
    texte: dict[str, set[str]] = defaultdict(set)
    gleich: dict[str, str] = {}
    # Der Bau nennt seinen Ort selbst: Er kann aus einer Kopie des Projekts stammen.
    projekt = json.loads((bau / "project_description.json").read_text("utf-8"))["project_path"]
    for ordner, karte in ((bau, None), (bau / "bootloader", "bootloader.map")):
        angaben = json.loads((ordner / "project_description.json").read_text("utf-8"))
        karte = karte or f"{angaben['project_name']}.map"
        for baustein, text in _bausteine(ordner, ordner / karte, angaben, Path(projekt)):
            # Dieselben Worte mit anderem Umbruch sind derselbe Text.
            texte[gleich.setdefault(" ".join(text.split()), text.strip())].add(baustein)
    teile = [
        "Die Firmware der HeatNexus LON-Bridge steht unter der GNU General Public License, Version 3,\n"
        "mit einer zusätzlichen Erlaubnis. Lizenz und Quelltext stehen im Ordner firmware/lon-bridge\n"
        "unter https://github.com/xIceTea/HeatNexus, den genauen Stand nennt „commit“ in fassung.json.\n"
        "The HeatNexus LON-Bridge firmware is licensed under the GNU General Public License, version 3,\n"
        "with an additional permission. License and source code are in the folder firmware/lon-bridge\n"
        "at https://github.com/xIceTea/HeatNexus; “commit” in fassung.json names the exact revision.",
        "Fremde Bausteine in der Firmware der HeatNexus LON-Bridge und ihre Lizenzen.\n"
        "Third-party components in the HeatNexus LON-Bridge firmware and their licenses.",
    ]
    for text, namen in sorted(texte.items(), key=lambda t: sorted(t[1])):
        teile.append("\n".join(["=" * 78, ", ".join(sorted(namen)), "=" * 78, "", text]))
    return "\n\n".join(teile) + "\n"


def _bausteine(ordner: Path, karte: Path, angaben: dict, eigen: Path):
    """Je enthaltenem Objekt Name und Lizenztext."""
    idf = Path(angaben["idf_path"])
    quellen = _quellen(ordner)
    for archiv, objekt in sorted(_enthalten(karte.read_text("utf-8", "replace"))):
        if not archiv.startswith("esp-idf/"):
            yield _fertige(Path(archiv), idf, Path(angaben["c_compiler"]))
            continue
        bereich = archiv.rsplit("/", 1)[0] + "/"
        treffer = [q for ort, q in quellen[objekt] if ort.startswith(bereich)]
        if not treffer:
            raise Fehlt(f"{archiv}({objekt}): Quelltext nicht gefunden")
        for quelle in treffer:
            fremd = quelle.is_relative_to(eigen / "managed_components")
            if quelle.is_relative_to(ordner) or (quelle.is_relative_to(eigen) and not fremd):
                continue
            wurzel = eigen / "managed_components" if fremd else idf
            name = quelle.relative_to(wurzel).parts[0 if fremd else 1].replace("espressif__", "")
            for text in _texte(quelle, wurzel):
                yield name, text


def _enthalten(karte: str) -> set[tuple[str, str]]:
    """Archiv und Objekt aus dem ersten Abschnitt der Karte."""
    anfang = "Archive member included to satisfy reference by file (symbol)"
    if anfang not in karte:
        raise Fehlt("Die Karte des Linkers nennt keine Bausteine")
    liste = re.split(
        r"^(?:Allocating common|Discarded input)", karte.split(anfang, 1)[1], flags=re.M
    )
    return set(re.findall(r"^(\S.*?\.a)\((\S+?)\)", liste[0].replace("\\", "/"), re.M))


def _quellen(ordner: Path) -> dict[str, list[tuple[str, Path]]]:
    """Zum Namen jedes Objekts sein Ort im Bau und sein Quelltext."""
    quellen = defaultdict(list)
    for e in json.loads((ordner / "compile_commands.json").read_text("utf-8")):
        ort = (e.get("output") or re.search(r" -o (\S+)", e["command"])[1]).replace("\\", "/")
        ort = ort.removeprefix(ordner.as_posix() + "/")
        quellen[ort.rsplit("/", 1)[1]].append((ort, Path(e["file"].replace("\\", "/"))))
    return quellen


def _texte(quelle: Path, wurzel: Path) -> list[str]:
    """Der nächste Lizenztext über der Datei und, was ihr Kopf davon abweichend nennt."""
    kopf = quelle.read_text("utf-8", "replace")[:KOPF]
    datei = _naechste(quelle.parent, wurzel)
    kommentare = re.findall(r"/\*.*?\*/", kopf, re.DOTALL)
    eigene = [_glatt(k) for k in kommentare if VOLLTEXT.search(k)]
    kennung = re.search(r"SPDX-License-Identifier:\s*([^\s*]+)", kopf)
    allgemein = datei is None or datei.parent == wurzel
    if not eigene and allgemein and kennung and kennung[1] != "Apache-2.0":
        text = TEXTE / f"{kennung[1]}.txt"
        if not text.is_file():
            raise Fehlt(f"{quelle.name}: kein Text zur Lizenz {kennung[1]}")
        inhaber = re.findall(r"SPDX-FileCopyrightText:\s*(.+)", kopf)
        eigene = ["\n".join([*(f"Copyright (C) {i.strip()}" for i in inhaber), "", _lesen(text)])]
    if datei is None and not eigene:
        raise Fehlt(f"{quelle}: kein Lizenztext")
    return [*([_lesen(datei)] if datei else []), *eigene]


def _fertige(archiv: Path, idf: Path, gcc: Path) -> tuple[str, str]:
    """Bibliotheken, die nur fertig übersetzt beiliegen."""
    werkzeug = gcc.parent.parent
    if archiv.name in GCC:
        ordner = werkzeug / "share" / "licenses" / "gcc"
        return "libgcc, libstdc++", "\n\n".join(
            _lesen(ordner / n) for n in ("COPYING.RUNTIME", "COPYING3")
        )
    if archiv.name == "libc.a":
        return "newlib", _lesen(idf / "components" / "newlib" / "COPYING.NEWLIB")
    if archiv.name in WOANDERS:
        datei, titel = WOANDERS[archiv.name]
        return archiv.stem, _abschnitt(_lesen(idf / datei), titel)
    if archiv.is_relative_to(idf):
        teil = idf / "components" / archiv.relative_to(idf).parts[1]
        if datei := _naechste(archiv.parent, teil):
            return archiv.stem, _lesen(datei)
    raise Fehlt(f"{archiv.name}: kein Lizenztext")


def _naechste(ordner: Path, wurzel: Path) -> Path | None:
    """Die erste Lizenzdatei von `ordner` hinauf bis `wurzel`."""
    while ordner.is_relative_to(wurzel):
        if gefunden := sorted(d for d in ordner.iterdir() if d.is_file() and NAME.match(d.name)):
            return gefunden[0]
        ordner = ordner.parent
    return None


def _abschnitt(text: str, titel: str) -> str:
    """Ein Abschnitt einer rst-Datei ohne seine Überschrift."""
    treffer = re.search(rf"^{re.escape(titel)}\n=+\n(.*?)(?=^[^\n]+\n=+\n|\Z)", text, re.M | re.S)
    if not treffer or not treffer[1].strip():
        raise Fehlt(f"{titel}: Abschnitt nicht gefunden")
    return treffer[1]


def _glatt(kommentar: str) -> str:
    """Ein Kommentar ohne seine Sternchen."""
    zeilen = (re.sub(r"^\s*/?\*+/?|\*/\s*$", "", z).rstrip() for z in kommentar.splitlines())
    return "\n".join(z.removeprefix(" ") for z in zeilen).strip()


def _lesen(datei: Path) -> str:
    if not datei.is_file():
        raise Fehlt(f"{datei.name}: kein Lizenztext")
    return datei.read_text("utf-8", "replace").replace("\r\n", "\n")
