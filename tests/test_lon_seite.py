"""Die Webseite der Bridge: gleiche Texte in allen Sprachen, alle benutzt, und beim Bau dieselbe Datei."""

from __future__ import annotations

import gzip
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

SEITE = Path(__file__).parent.parent / "firmware" / "lon-bridge" / "seite"
_spec = importlib.util.spec_from_file_location("lon_seite", SEITE / "bauen.py")
bauen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bauen)

TEXTE = bauen.texte()
# Das Skript setzt diese Schlüssel aus einem Wert der Firmware zusammen.
ZUSAMMENGESETZT = ("w_", "z_", "s_", "wlan_gut", "wlan_mittel", "wlan_schwach", "firmware_4")


@pytest.mark.parametrize("sprache", [s for s in bauen.SPRACHEN if s != "de"])
def test_sprachen_haben_dieselben_schluessel_und_platzhalter(sprache: str) -> None:
    assert list(TEXTE[sprache]) == list(TEXTE["de"])
    for schluessel, text in TEXTE["de"].items():
        fremd = TEXTE[sprache][schluessel]
        assert fremd.strip(), schluessel
        assert sorted(re.findall(r"\{\w\}", fremd)) == sorted(re.findall(r"\{\w\}", text)), (
            schluessel
        )


def test_jeder_text_wird_benutzt_und_jeder_benutzte_ist_da() -> None:
    quelle = "".join(
        (SEITE / n).read_text("utf-8") for n in ("seite.html", "start.html", "seite.js")
    )
    benutzt = set(re.findall(r'data-t="(\w+)"|\{\{de:(\w+)\}\}|\bt\.(\w+)', quelle))
    benutzt = {next(filter(None, treffer)) for treffer in benutzt}
    assert benutzt <= set(TEXTE["de"])
    offen = {
        k for k in TEXTE["de"] if k not in benutzt and not re.search(rf'["\']{k}["\']', quelle)
    }
    # Im zweiten Schritt der Einrichtung hat jeder Zustand Überschrift und Text.
    lagen = set(re.findall(r'"(leer|bereit|gestoert|stumm)"', quelle))
    zusammen = {f"heizung_{a}{b}" for a in lagen for b in ("", "_titel")} | {"heizung_hoert"}
    assert zusammen <= set(TEXTE["de"])
    assert not {k for k in offen - zusammen if not k.startswith(ZUSAMMENGESETZT)}


def _werte(datei: str, stelle: str) -> set[str]:
    block = re.search(stelle, (SEITE.parent / "main" / datei).read_text("utf-8"), re.DOTALL)
    assert block
    werte = set(re.findall(r'"(\w+)"', block[1]))
    assert werte
    return werte


def test_alle_werte_der_firmware_haben_genau_einen_text() -> None:
    """Zu viel wäre ein toter Text, zu wenig zeigte „undefined“."""
    sender = _werte("zustand.c", r"SENDER\[\] = \{(.*?)\};") - {"frei"}
    # „frei“ teilt sich in diese Zustände auf; „weg“ und „heimnetz“ haben einen anderen zweiten Satz.
    sender = {a + b for a in sender | {"gut", "getrennt", "strom"} for b in ("", "_text")}
    wlan = _werte("zustand.c", r"GRUND\[\] = \{(.*?)\};")
    wlan |= _werte("zustand.c", r"PROBE\[\] = \{(.*?)\};") - {"gescheitert"}
    start = _werte("diagnose.c", r"diagnose_neustart\(void\)\n\{(.*?)\n\}")
    for anfang, werte in (
        ("z_", sender | {"heimnetz", "weg_text"}),
        ("w_", wlan | {"keins", "verbunden"}),
        ("s_", start),
    ):
        da = {k.removeprefix(anfang) for k in TEXTE["de"] if k.startswith(anfang)}
        assert da == werte, anfang


def test_bau_ergibt_dieselbe_vollstaendige_seite(tmp_path: Path) -> None:
    for ordner in ("a", "b"):
        (tmp_path / ordner).mkdir()
        bauen.bauen(tmp_path / ordner)
    for name in ("seite.html.gz", "start.html"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    seite = gzip.decompress((tmp_path / "a" / "seite.html.gz").read_bytes()).decode()
    start = (tmp_path / "a" / "start.html").read_text("utf-8")
    assert "{{" not in seite + start
    assert start.count("{ort}") == 1, "Dort setzt die Firmware ihre Adresse ein"
    assert "http://" not in re.sub(r"http://(www\.w3\.org|\{ort\})|\"http://\"", "", seite + start)


def test_seite_erkennt_die_sicherung_der_firmware() -> None:
    sicherung = (SEITE.parent / "main" / "sicherung.c").read_text("utf-8")
    art = re.search(r'#define ART "([\w-]+)"', sicherung)
    assert art
    assert f'ART="{art[1]}"' in (SEITE / "seite.js").read_text("utf-8")


def test_seite_rechnet_mit_dem_bereich_der_firmware() -> None:
    """Der Bereich geht in den Schlüssel ein: Wiche er ab, wäre jedes Passwort falsch."""
    anmeldung = (SEITE.parent / "main" / "anmeldung.c").read_text("utf-8")
    bereich = re.search(r'#define BEREICH "([^"]+)"', anmeldung)
    assert bereich
    assert f'BEREICH="{bereich[1]}"' in (SEITE / "seite.js").read_text("utf-8")


# Führt nur die Schritte der Einrichtung aus; jedes Element merkt sich Klassen und Text.
SCHRITTE = r"""
const [quelle, stand, gesuchtVorher] = JSON.parse(require("fs").readFileSync(0, "utf8"));
const elemente = {};
const element = () => {
  const kinder = {}, klassen = {};
  return {klassen, kinder, style: {}, textContent: "",
    classList: {toggle: (k, an) => { klassen[k] = !!an; }},
    querySelector: w => kinder[w] ||= element()};
};
const $ = id => elemente[id] ||= element();
const t = new Proxy({}, {get: (_, k) => String(k)});
const mit = text => text, zeit = () => "", boardname = () => "";
const setzen = (e, text) => { e.textContent = text; };
const TON = {}, zu = false, gesucht = gesuchtVorher;
const geraete = s => s.geraete.map(name => ({name, rang: 0}));
const verstummt = () => false, falschesBoard = () => false, suchtaste = () => {};
eval(quelle + ";einrichten(stand)");
console.log(JSON.stringify(Object.fromEntries(["s-wlan", "s-heizung", "s-heatnexus"].map(id =>
  [id, [elemente[id].klassen, elemente[id].kinder[".stand"].textContent]]))));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
@pytest.mark.parametrize(
    ("gesucht", "sucht", "geraete", "schritt", "text"),
    [
        (False, False, [], "s-heizung", "geraete_sucht"),
        (True, True, [], "s-heizung", "geraete_sucht"),
        (True, False, [], "s-heizung", ""),
        (True, False, ["BioWIN"], "s-heatnexus", "BioWIN"),
    ],
    ids=["vor-der-suche", "waehrend", "nichts-gefunden", "gefunden"],
)
def test_erst_ein_gefundenes_geraet_fuehrt_zu_home_assistant(
    gesucht: bool, sucht: bool, geraete: list[str], schritt: str, text: str
) -> None:
    js = (SEITE / "seite.js").read_text("utf-8")
    quelle = js[js.index("function schritt(") : js.index("/* Nicht `disabled`")]
    stand = {
        "wlan": {"eingerichtet": True, "verbunden": True, "name": "WLAN"},
        "sender": "frei",
        "board": "devkit",
        "boards": [],
        "rahmen": 9,
        "sucht": sucht,
        "geraete": geraete,
        "heatnexus": False,
    }
    ergebnis = subprocess.run(
        ["node", "-e", SCHRITTE],
        input=json.dumps(["var warLeer=false;" + quelle, stand, gesucht]),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    lage = json.loads(ergebnis.stdout)
    assert [s for s, (klassen, _) in lage.items() if klassen["jetzt"]] == [schritt]
    assert lage["s-heizung"][1] == text
