"""Die selbst gewählte Anordnung der Karten.

Der Kern ist eine einzige Rechnung: Eine gespeicherte Reihenfolge trifft auf
die Karten, die es *jetzt* gibt. Sie hält die Wahl des Nutzers und sortiert neu
erkannte Anlagenteile ein, ohne dass sich alles verschiebt. Sie steht in
``frontend/ordnung.js``; die Fälle laufen gegen dieses Modul.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
import shutil
import subprocess

import pytest

ORDNUNG_JS = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "heatnexus"
    / "frontend"
    / "ordnung.js"
)


ohne_node = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")


def _rechnen(tmp_path: Path, funktion: str, *argumente: list[str]) -> list[str]:
    """Eine Funktion aus ``ordnung.js`` mit diesen Listen aufrufen."""
    skript = tmp_path / "rechnen.mjs"
    skript.write_text(
        f'import {{ {funktion} }} from "{ORDNUNG_JS.resolve().as_uri()}";\n'
        f"console.log(JSON.stringify({funktion}(...JSON.parse(process.argv[2]))));\n",
        encoding="utf-8",
    )
    ausgabe = subprocess.run(
        ["node", str(skript), json.dumps(argumente)], capture_output=True, text=True, check=True
    )
    return json.loads(ausgabe.stdout)


@ohne_node
@pytest.mark.parametrize(
    ("standard", "gespeichert", "erwartet"),
    [
        pytest.param(["a", "b", "c"], [], ["a", "b", "c"], id="nichts gespeichert"),
        pytest.param(["a", "b", "c"], ["c", "a", "b"], ["c", "a", "b"], id="Wahl des Nutzers"),
        # Ein zweiter Heizkreis gehört hinter den ersten, nicht ans Ende.
        pytest.param(
            ["heizkreis:a", "heizkreis:b", "warmwasser", "kessel"],
            ["kessel", "heizkreis:a", "warmwasser"],
            ["kessel", "heizkreis:a", "heizkreis:b", "warmwasser"],
            id="neue Karte an ihrem Standardplatz",
        ),
        pytest.param(["neu", "a", "b"], ["b", "a"], ["neu", "b", "a"], id="neue erste Karte vorn"),
        pytest.param(["a", "b"], ["weg", "b", "a"], ["b", "a"], id="verschwundene Karte fällt weg"),
        pytest.param(
            ["a", "b", "weg"], ["weg", "b", "a"], ["weg", "b", "a"], id="zurück am alten Platz"
        ),
        pytest.param([], ["a", "b"], [], id="keine Karten"),
        pytest.param(
            ["a", "b", "c", "d", "e"], ["e", "c"], ["a", "b", "e", "c", "d"], id="mehrere neue"
        ),
    ],
)
def test_gespeicherte_reihenfolge_anwenden(tmp_path, standard, gespeichert, erwartet):
    """Keine Karte geht verloren oder steht doppelt, und ein zweiter Lauf ändert nichts mehr."""
    ergebnis = _rechnen(tmp_path, "ordnungAnwenden", standard, gespeichert)

    assert ergebnis == erwartet
    assert _rechnen(tmp_path, "ordnungAnwenden", standard, ergebnis) == erwartet


@ohne_node
def test_speichern_verliert_nicht_sichtbare_karten_nicht(tmp_path):
    """Ein Reiter zeigt nur eine Anlage; Umsortieren dort behält die Karten der anderen."""
    alt = ["heizkreis:a", "heizkreis:b", "kessel", "warmwasser"]
    sichtbar = ["kessel", "heizkreis:a", "warmwasser"]

    assert _rechnen(tmp_path, "reihenfolgeMischen", sichtbar, alt) == [
        "kessel",
        "heizkreis:a",
        "heizkreis:b",
        "warmwasser",
    ]


ANORDNUNG_PY = (
    Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "anordnung.py"
)


def _liste_der_serverseite(name: str = "REITER") -> list[str]:
    """Eine Liste aus ``anordnung.py`` lesen, ohne das Modul zu laden.

    Das Modul zieht Home Assistant nach; hier geht es allein um eine Liste
    von Zeichenketten. Über den Syntaxbaum gelesen läuft die Prüfung auch
    ohne installierte Umgebung.
    """
    baum = ast.parse(ANORDNUNG_PY.read_text(encoding="utf-8"))
    for knoten in baum.body:
        if isinstance(knoten, ast.Assign) and getattr(knoten.targets[0], "id", "") == name:
            return list(ast.literal_eval(knoten.value))
    raise AssertionError(f"{name} steht nicht mehr in anordnung.py")


@ohne_node
def test_jeder_reiter_der_oberflaeche_darf_gespeichert_werden(tmp_path):
    """Ein Reiter, den nur der Browser kennt, verliert jede Einstellung.

    Die Serverseite prüft mit ``vol.In(REITER)``. Fehlt dort ein Reiter, den
    die Oberfläche anbietet, weist der Befehl die Anordnung ab: Karte
    verschieben und verbreitern geht, gespeichert wird nichts.
    """
    skript = tmp_path / "reiter.mjs"
    skript.write_text(
        f'import {{ REITER }} from "{ORDNUNG_JS.resolve().as_uri()}";\n'
        "console.log(JSON.stringify(REITER.map((r) => r.schluessel)));\n",
        encoding="utf-8",
    )
    ausgabe = subprocess.run(["node", str(skript)], capture_output=True, text=True, check=True)
    im_browser = json.loads(ausgabe.stdout)
    am_server = _liste_der_serverseite()

    assert not set(im_browser) - set(am_server), (
        "Reiter der Oberfläche ohne Gegenstück in anordnung.REITER: "
        f"{sorted(set(im_browser) - set(am_server))}"
    )


@ohne_node
def test_jede_wahl_der_darstellung_darf_gespeichert_werden(tmp_path):
    """Kopfzeile, Seitenleiste und „Alle“ bieten an, was ``anordnung.py`` per ``vol.In`` annimmt."""
    skript = tmp_path / "darstellung.mjs"
    skript.write_text(
        f'import {{ DARSTELLUNG }} from "{ORDNUNG_JS.resolve().as_uri()}";\n'
        "console.log(JSON.stringify(Object.fromEntries(Object.entries(DARSTELLUNG)"
        ".map(([k, stile]) => [k, stile.map((s) => s.schluessel)]))));\n",
        encoding="utf-8",
    )
    ausgabe = subprocess.run(["node", str(skript)], capture_output=True, text=True, check=True)
    im_browser = json.loads(ausgabe.stdout)

    assert im_browser["kopf"] == _liste_der_serverseite("KOPFSTILE")
    assert im_browser["menue"] == _liste_der_serverseite("MENUESTILE")
    assert im_browser["alle"] == _liste_der_serverseite("ALLESTILE")
    assert im_browser["einstellungen_ansicht"] == _liste_der_serverseite("EINSTELLUNGSANSICHTEN")
    assert im_browser["strang"] == _liste_der_serverseite("STRANGSTILE")
    assert im_browser["strang_groesse"] == _liste_der_serverseite("STRANGGROESSEN")
    assert im_browser["werte_groesse"] == _liste_der_serverseite("WERTEGROESSEN")
    assert im_browser["werte_lage"] == _liste_der_serverseite("WERTELAGEN")
    assert im_browser["puffer_werte"] == _liste_der_serverseite("PUFFERWERTE")
    assert im_browser["plaketten"] == _liste_der_serverseite("PLAKETTEN_ORTE")
    assert im_browser["zeitprogramme"] == _liste_der_serverseite("ZP_SCHALTZEITEN")
    assert im_browser["zp_farbskala"] == _liste_der_serverseite("ZP_FARBSKALEN")


@ohne_node
def test_module_sind_gueltiges_javascript(tmp_path):
    """Jedes Modul der Oberfläche muss sich laden lassen.

    Diese Prüfung hing bisher als Nebenwirkung am Test darüber. Sie hat zweimal
    denselben Fehler gefunden – ein Backtick in einem CSS-Kommentar beendet das
    Template-Literal, und die Datei ist kein gültiges JavaScript mehr –, und
    deshalb steht sie jetzt für sich und deckt **alle** Module ab.
    """
    ordner = ORDNUNG_JS.parent
    # **Rekursiv.** Seit 1.5.0 liegen die Abschnitte der Oberfläche unter
    # `teile/`; mit einem flachen Muster wäre die Prüfung genau in dem Augenblick
    # blind geworden, in dem es mehr zu prüfen gab.
    module = sorted(p for p in ordner.rglob("*.js"))
    assert module, "keine Module gefunden"

    # Node kennt keinen Browser. Ohne diese Attrappen scheitert das Laden an
    # `extends HTMLElement`, und der Test prüfte nur noch sich selbst. Sie
    # sind bewusst so dünn wie möglich: Geprüft wird, dass die Dateien
    # gültiges JavaScript sind und ihr Rumpf durchläuft – nicht, was sie
    # zeichnen.
    attrappen = (
        "globalThis.HTMLElement = class {};\n"
        "globalThis.customElements = { get: () => undefined, define: () => {} };\n"
        "globalThis.document = { createElement: () => ({ style: {} }) };\n"
        "globalThis.window = globalThis;\n"
    )
    zeilen = [f'await import("{p.resolve().as_uri()}");' for p in module]
    skript = tmp_path / "laden.mjs"
    skript.write_text(attrappen + "\n".join(zeilen) + '\nconsole.log("ok");\n', encoding="utf-8")

    ausgabe = subprocess.run(["node", str(skript)], capture_output=True, text=True)
    assert ausgabe.returncode == 0, (
        f"Ein Modul der Oberfläche ist kein gültiges JavaScript: {ausgabe.stderr[:800]}"
    )
