"""Karte „Im Blick“ in der Anordnung, in Node gegen die DOM-Attrappe gefahren."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
BEARBEITEN = Path(__file__).parent / "js" / "imblick-bearbeiten.mjs"


@pytest.fixture(scope="module")
def bearbeiten() -> dict:
    lauf = subprocess.run(
        ["node", str(BEARBEITEN), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


@pytest.mark.parametrize(
    "fall",
    [
        "Ohne Bearbeiten: kein „+“, kein Entfernen",
        "Ohne Bearbeiten: Kacheln wie bisher",
        "Ohne Bearbeiten: keine leere Kachel",
        "Bearbeiten: leere Kachel am Ende der Reihe",
        "Leere Kachel öffnet die Auswahl",
        "Bearbeiten: „+“ im Kopf der Karte",
        "Bearbeiten: „+“ trägt die Beschriftung „Wert“",
        "Bearbeiten: jede Kachel hat Entfernen",
        "Bearbeiten: ein Rahmen umschließt Kachel und Leiste",
        "Bearbeiten: Leiste wie am Reiter mit Pfeilen, Trenner und Entfernen",
        "„+“ öffnet die Auswahl",
        "Auswahl: Passendes oben, Weiteres darunter",
        "Auswahl: nennt die Anlage",
        "Auswahl: jeder Kennwert der Anlage",
        "Auswahl: mit aktuellem Wert",
        "Auswahl: Häkchen an den angehefteten",
        "Antippen speichert",
        "Antippen setzt das Häkchen",
        "Erneutes Antippen heftet ab",
        "Auswahl: „Standard wiederherstellen“ bei eigener Wahl",
        "„Standard wiederherstellen“ verwirft die eigene Wahl",
        "Schließen schließt die Auswahl",
        "Bearbeiten: Kacheln lassen sich ziehen",
        "Ziehen: die Karte darum zieht nicht mit",
        "Ziehen ordnet die Kacheln",
        "Tastatur: die Kachel nennt die Pfeiltasten",
        "Tastatur: Pfeil nach rechts schiebt nach hinten",
        "Tastatur: der Fokus bleibt an der Kachel",
        "Tastatur: am Rand bleibt alles, wie es ist",
        "Tastatur: Pfeil nach links schiebt nach vorn",
        "Tasten: Nach vorn und Nach hinten an jeder Kachel",
        "Tasten: am Rand gesperrt",
        "Tasten: Entfernen ist am Rand nicht gesperrt",
        "Tasten: Nach hinten tauscht mit der Nachbarin",
        "Tasten: am Rand geht der Fokus an die andere Taste",
        "Tasten: Nach vorn tauscht zurück",
        "Tasten: der Fokus bleibt an der Kachel",
        "Entfernen heftet ab",
        "Entfernen öffnet kein Fenster",
        "Leer: nur das „+“ mit Hinweis",
        "Leer: kurzer Hinweis",
        "Leer ohne Bearbeiten: wie bisher",
        "Volle Liste: nichts fällt heraus",
        "Volle Liste: Meldung nennt die Grenze",
        "Gruppen: ohne Wahl alle sichtbar",
        "Gruppen: Vorgabe nimmt den Hinweis",
        "Gruppen: ausgeblendete fehlt und zählt nicht",
        "Gruppen: Vorgabe für Im Blick ohne ausgeblendete Gruppe",
        "Gruppen: beim Bearbeiten blass mit Hinweis",
        "Gruppen: Auge im Rahmen nennt die Wirkung",
        "Gruppen: Auge blendet aus und speichert",
        "Gruppen: der Fokus bleibt am Auge",
        "Gruppen: alle ausgeblendet nennt den Weg zurück",
        "Gruppen: Reiter zurücksetzen blendet sie wieder ein",
        "Gruppen: gemeinsame Lücke steht unter „Alle Heizkreise“",
        "Gruppen: ausgeblendeter Heizkreis fehlt auch in „Alle Heizkreise“",
    ],
)
def test_im_blick_bearbeiten(bearbeiten, fall):
    assert fall in bearbeiten["faelle"]


STIL = "".join(
    datei.read_text(encoding="utf-8") for datei in sorted((PANEL_JS.parent / "stil").glob("*.js"))
)
HANDY = "".join(re.findall(r"@media \(max-width: 700px\) \{(.*?)\n  \}", STIL, re.S))
RADIEN = dict(re.findall(r"(--hn-radius-[a-z]+):\s*(\d+px);", STIL))


def _angaben(auswahl: str, css: str = STIL) -> dict[str, str]:
    """Die Angaben einer Regel; Radien aus Rollen stehen in Pixeln, damit Rolle und Zahl vergleichbar sind."""
    treffer = re.search(r"(?m)^\s*" + re.escape(auswahl) + r"\s*\{([^}]*)\}", css)
    assert treffer, f"Regel {auswahl} fehlt"
    angaben = {}
    for angabe in filter(str.strip, treffer.group(1).split(";")):
        name, wert = (teil.strip() for teil in angabe.split(":", 1))
        wert = re.sub(r"var\((--hn-radius-[a-z]+)\)", lambda t: RADIEN[t[1]], wert)
        angaben[name] = re.sub(
            r"calc\((\d+)px - (\d+)px\)", lambda t: f"{int(t[1]) - int(t[2])}px", wert
        )
    return angaben


@pytest.mark.parametrize(
    ("reiter", "leiste", "handy"),
    [
        (".reiter .rahmen .reiter-griff", ".schiebeleiste .reiter-griff", False),
        (".reiter .rahmen .reiter-griff:hover", ".schiebeleiste .reiter-griff:hover", False),
        (".reiter .rahmen .reiter-griff:disabled", ".schiebeleiste .reiter-griff:disabled", False),
        (".reiter .rahmen .reiter-griff ha-icon", ".schiebeleiste .reiter-griff ha-icon", False),
        (".reiter .rahmen .trenner", ".schiebeleiste .trenner", False),
        (".reiter .rahmen .reiter-griff", ".schiebeleiste .reiter-griff", True),
    ],
)
def test_die_leiste_unter_der_kachel_gleicht_dem_rahmen_der_reiter(reiter, leiste, handy):
    """Pfeile, Trenner und Entfernen sehen aus wie am Reiter; so sieht man, wozu sie gehören."""
    css = HANDY if handy else STIL
    assert _angaben(reiter, css).items() <= _angaben(leiste, css).items()


def test_der_rahmen_um_kachel_und_leiste_gleicht_dem_rahmen_der_reiter():
    vorbild, rahmen = _angaben(".reiter .rahmen"), _angaben(".schieberahmen")
    for name in ("gap", "padding", "border", "border-radius", "background"):
        assert rahmen.get(name) == vorbild[name], name
