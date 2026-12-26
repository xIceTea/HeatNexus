"""Prüft, ob jeder paketinterne Import auflösbar ist und in die richtige Richtung zeigt.

`ruff` prüft Namen, nicht Importziele: `from .const import Tippfehler` fällt
erst zur Laufzeit auf. Welche Schicht welche kennt, steht in `NUR` und `NICHT`.
Aufruf: `python tools/importpruefung.py [wurzel]`
"""

from __future__ import annotations

import ast
from pathlib import Path
import sys

PAKET = Path("custom_components/heatnexus")

# Die unteren Schichten kennen nur, was hier steht. Ein neuer Eintrag ist eine Entscheidung.
NUR = {
    "geraete": set(),
    "schema": {"const", "geraete", "helpers", "symbole"},
    "client": {
        *("const", "device_db", "error_texts", "exceptions", "geraete", "geraetetexte"),
        *("helpers", "kanonisch", "lon", "protokoll", "texte", "verbindung"),
        *("automatik.zahlen", "energy_pilot_lauf", "ferienprogramm"),
    },
}
PLATTFORMEN = {
    *("binary_sensor", "button", "climate", "date", "number", "select", "sensor", "switch", "time"),
}
OBERFLAECHE = {"config_flow", "dashboard", "karte", "panel"}
# Regelung und Auswertung laufen ohne Oberfläche; Plattformen melden sich bei ihnen an.
NICHT = {
    "automatik": PLATTFORMEN | OBERFLAECHE,
    "befund": PLATTFORMEN | OBERFLAECHE,
}
# Bestand gegen die Regel; die Liste darf nur kürzer werden.
AUSNAHMEN = {("befund/zufuehrung.py", "time")}


def oeffentliche_namen(modul: Path) -> set[str] | None:
    """Was ein Modul auf oberster Ebene bereitstellt."""
    if not modul.is_file():
        return None
    baum = ast.parse(modul.read_text(encoding="utf-8"))
    namen: set[str] = set()
    for knoten in baum.body:
        if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            namen.add(knoten.name)
        elif isinstance(knoten, ast.Assign):
            namen |= {z.id for z in knoten.targets if isinstance(z, ast.Name)}
        elif isinstance(knoten, ast.AnnAssign) and isinstance(knoten.target, ast.Name):
            namen.add(knoten.target.id)
        elif isinstance(knoten, (ast.Import, ast.ImportFrom)):
            namen |= {a.asname or a.name.split(".")[0] for a in knoten.names}
    return namen


def ziel(datei: Path, knoten: ast.ImportFrom, wurzel: Path) -> Path | None:
    """Die Datei, auf die ein relativer Import zeigt."""
    ordner = datei.parent
    for _ in range(knoten.level - 1):
        ordner = ordner.parent
    if not knoten.module:
        return None
    pfad = ordner / Path(*knoten.module.split("."))
    if (pfad / "__init__.py").is_file():
        return pfad / "__init__.py"
    return pfad.with_suffix(".py")


def modulnamen(datei: Path, knoten: ast.ImportFrom, wurzel: Path) -> list[str]:
    """Die importierten Module ab dem Paket, etwa `automatik.zahlen`."""
    ordner = datei.parent
    for _ in range(knoten.level - 1):
        ordner = ordner.parent
    teile = [*ordner.relative_to(wurzel / PAKET).parts, *(knoten.module or "").split(".")]
    basis = ".".join(teil for teil in teile if teil)
    return [basis] if basis else [eintrag.name for eintrag in knoten.names]


def _gehoert_zu(modul: str, namen: set[str]) -> bool:
    return any(modul == name or modul.startswith(f"{name}.") for name in namen)


def falsche_richtung(schicht: str, modul: str) -> bool:
    """Ob `schicht` das Modul nach `NUR` und `NICHT` nicht kennen darf."""
    if schicht in NUR:
        return not _gehoert_zu(modul, NUR[schicht] | {schicht})
    return _gehoert_zu(modul, NICHT.get(schicht, set()))


def richtung(wurzel: Path, ausnahmen: set[tuple[str, str]] = AUSNAHMEN) -> list[str]:
    """Importe, die gegen die Schichten laufen; auch die innerhalb einer Funktion."""
    befunde = []
    for schicht in (*NUR, *NICHT):
        for datei in sorted((wurzel / PAKET / schicht).rglob("*.py")):
            name = datei.relative_to(wurzel / PAKET).as_posix()
            for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
                if not isinstance(knoten, ast.ImportFrom) or not knoten.level:
                    continue
                befunde += [
                    f"{datei.relative_to(wurzel).as_posix()}:{knoten.lineno} — "
                    f"{schicht} darf {modul} nicht importieren"
                    for modul in modulnamen(datei, knoten, wurzel)
                    if falsche_richtung(schicht, modul) and (name, modul) not in ausnahmen
                ]
    return befunde


def pruefe(wurzel: Path) -> list[str]:
    befunde = richtung(wurzel)
    for datei in sorted((wurzel / PAKET).rglob("*.py")):
        if "__pycache__" in datei.parts:
            continue
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        for knoten in ast.walk(baum):
            if not isinstance(knoten, ast.ImportFrom) or not knoten.level:
                continue
            quelle = ziel(datei, knoten, wurzel)
            if quelle is None:
                continue
            vorhanden = oeffentliche_namen(quelle)
            if vorhanden is None:
                befunde.append(f"{datei.relative_to(wurzel)}:{knoten.lineno} — {quelle.name} fehlt")
                continue
            for eintrag in knoten.names:
                if eintrag.name != "*" and eintrag.name not in vorhanden:
                    befunde.append(
                        f"{datei.relative_to(wurzel)}:{knoten.lineno} — "
                        f"{quelle.stem} führt kein {eintrag.name}"
                    )
    return befunde


if __name__ == "__main__":
    wurzel = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    befunde = pruefe(wurzel)
    for b in befunde:
        print(b)
    print(f"{len(befunde)} Befunde")
    raise SystemExit(1 if befunde else 0)
