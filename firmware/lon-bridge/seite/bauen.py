"""Setzt die Webseite der Bridge zusammen: Vorlage, Stil, Skript und die Texte aller Sprachen."""

import gzip
import json
from pathlib import Path
import re
import sys

HIER = Path(__file__).resolve().parent
SPRACHEN = ("de", "en", "nl")


def texte() -> dict[str, dict[str, str]]:
    """Die Texte je Sprache."""
    return {s: json.loads((HIER / "texte" / f"{s}.json").read_text("utf-8")) for s in SPRACHEN}


def zusammensetzen(name: str) -> str:
    """`{{datei}}` einsetzen, `{{de:schluessel}}` als Text, `{{texte}}` oder `{{texte:anfang_}}` als JSON."""
    alle = texte()

    def ersetzen(treffer: re.Match[str]) -> str:
        was, _, teil = treffer[1].partition(":")
        if was == "texte":
            auswahl = {
                s: {k: v for k, v in t.items() if k.startswith(teil)} for s, t in alle.items()
            }
            return json.dumps(auswahl, ensure_ascii=False, separators=(",", ":")).replace(
                "</", "<\\/"
            )
        return alle[was][teil] if teil else (HIER / was).read_text("utf-8").strip()

    return re.sub(r"\{\{([\w.-]+(?::\w*)?)\}\}", ersetzen, (HIER / name).read_text("utf-8"))


def bauen(ziel: Path) -> None:
    """Die Seite gepackt, das Startfenster offen: Dort setzt die Bridge noch ihre Adresse ein."""
    # Ohne Zeitstempel, damit derselbe Quelltext dieselbe Datei ergibt.
    (ziel / "seite.html.gz").write_bytes(
        gzip.compress(zusammensetzen("seite.html").encode(), compresslevel=9, mtime=0)
    )
    (ziel / "start.html").write_text(zusammensetzen("start.html"), "utf-8", newline="\n")


if __name__ == "__main__":
    bauen(Path(sys.argv[1]))
