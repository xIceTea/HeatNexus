"""Farbsatz und Helligkeit als zwei Wahlen: Übersetzung alter Werte, Fassungen, Palette je Kombination."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

KOMPONENTE = Path(__file__).parents[1] / "custom_components" / "heatnexus"
ORDNUNG_JS = KOMPONENTE / "frontend" / "ordnung.js"

# Alte Werte bis 1.15 und was aus ihnen wird.
ALTE_WERTE = {
    "auto": ("home_assistant", "auto"),
    "dunkel": ("heatnexus", "dunkel"),
    "hell": ("heatnexus", "hell"),
    "terrakotta": ("terrakotta", "dunkel"),
    "petrol": ("petrol", "dunkel"),
    "pflaume": ("pflaume", "dunkel"),
    "windhager": ("windhager", "hell"),
    "windhager_dunkel": ("windhager", "dunkel"),
}


@pytest.fixture(scope="module")
def farben():
    pfad = KOMPONENTE / "schema" / "farben.py"
    spec = importlib.util.spec_from_file_location("hn_farben_farbwahl", pfad)
    modul = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modul
    spec.loader.exec_module(modul)
    return modul


def _im_browser(tmp_path, rumpf: str):
    skript = tmp_path / "farbwahl.mjs"
    skript.write_text(
        f'import * as o from "{ORDNUNG_JS.resolve().as_uri()}";\n{rumpf}\n', encoding="utf-8"
    )
    ausgabe = subprocess.run(
        ["node", str(skript)], capture_output=True, text=True, encoding="utf-8", check=True
    )
    return json.loads(ausgabe.stdout)


def test_der_server_uebersetzt_jeden_alten_wert(farben):
    for alt, (satz, helligkeit) in ALTE_WERTE.items():
        neu = farben.farbwahl_uebersetzen({"farbsatz": alt, "kopf": "farbig"})
        assert neu == {"farbsatz": satz, "helligkeit": helligkeit, "kopf": "farbig"}, alt


def test_eine_gesetzte_helligkeit_bleibt_stehen(farben):
    """Wer beides gespeichert hat, wählte im neuen Fenster; dort gibt es nichts zu übersetzen."""
    einstellungen = {"farbsatz": "terrakotta", "helligkeit": "auto"}
    assert farben.farbwahl_uebersetzen(einstellungen) == einstellungen
    assert farben.farbwahl_uebersetzen({"kopf": "farbig"}) == {"kopf": "farbig"}


def test_jeder_satz_nennt_seine_fassungen(farben):
    assert farben.FARBSAETZE[0] == "home_assistant"
    assert set(farben.FASSUNGEN) == set(farben.FARBSAETZE) - {"home_assistant"}
    for satz, fassungen in farben.FASSUNGEN.items():
        assert fassungen and set(fassungen) <= {"hell", "dunkel"}, satz


def test_jeder_satz_gibt_es_hell_und_dunkel(farben):
    for satz, fassungen in farben.FASSUNGEN.items():
        assert fassungen == ("hell", "dunkel"), satz


def test_jede_fassung_hat_ihre_schaubildtabelle(farben):
    """Nur die Grundzeichnung, HeatNexus dunkel, braucht keine."""
    erwartet = {
        f"{satz}_{fassung}" for satz, fassungen in farben.FASSUNGEN.items() for fassung in fassungen
    } - {"heatnexus_dunkel"}
    assert set(farben.FARBABBILDUNGEN) == erwartet


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_oberflaeche_und_server_kennen_dieselben_saetze(farben, tmp_path):
    im_browser = _im_browser(
        tmp_path,
        "console.log(JSON.stringify({saetze: o.FARBSAETZE.map((s) => [s.schluessel, s.fassungen]),"
        " helligkeiten: o.HELLIGKEITEN.map((h) => h.schluessel)}));",
    )
    assert [satz for satz, _ in im_browser["saetze"]] == list(farben.FARBSAETZE)
    for satz, fassungen in im_browser["saetze"]:
        assert fassungen == list(farben.FASSUNGEN.get(satz, ())), satz
    assert im_browser["helligkeiten"] == list(farben.HELLIGKEITEN)


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_der_browser_uebersetzt_jeden_alten_wert(tmp_path):
    alt = list(ALTE_WERTE)
    ergebnis = _im_browser(
        tmp_path,
        f"console.log(JSON.stringify({json.dumps(alt)}.map((w) => o.farbwahl(w, ''))));",
    )
    assert [(e["farbsatz"], e["helligkeit"]) for e in ergebnis] == list(ALTE_WERTE.values())


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_unbekanntes_faellt_auf_den_standard(tmp_path):
    ergebnis = _im_browser(
        tmp_path,
        "console.log(JSON.stringify([o.farbwahl('gibtsnicht', 'grell'), o.farbwahl('', '')]));",
    )
    assert ergebnis == [{"farbsatz": "home_assistant", "helligkeit": "auto"}] * 2


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_satz_und_helligkeit_ergeben_die_palette(tmp_path):
    """„Automatisch“ folgt Home Assistant; die gewählte Fassung gilt, wo der Satz sie hat."""
    faelle = [
        ["heatnexus", "auto", True],
        ["heatnexus", "auto", False],
        ["heatnexus", "hell", True],
        ["windhager", "dunkel", False],
        ["terrakotta", "hell", False],
        ["home_assistant", "hell", False],
    ]
    ergebnis = _im_browser(
        tmp_path,
        f"console.log(JSON.stringify({json.dumps(faelle)}.map(([s, h, d]) =>"
        " [o.paletteSchluessel(s, h, d), o.schaubildSchluessel(s, h, d)])));",
    )
    assert ergebnis == [
        ["heatnexus_dunkel", "heatnexus_dunkel"],
        ["heatnexus_hell", "heatnexus_hell"],
        ["heatnexus_hell", "heatnexus_hell"],
        ["windhager_dunkel", "windhager_dunkel"],
        ["terrakotta_hell", "terrakotta_hell"],
        [None, "heatnexus_hell"],
    ]


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")
def test_jede_fassung_hat_eine_palette(farben, tmp_path):
    paletten = _im_browser(tmp_path, "console.log(JSON.stringify(o.PALETTEN));")
    erwartet = {
        f"{satz}_{fassung}" for satz, fassungen in farben.FASSUNGEN.items() for fassung in fassungen
    }
    assert set(paletten) == erwartet


def _leuchtdichte(hexfarbe: str) -> float:
    kanaele = [int(hexfarbe[stelle : stelle + 2], 16) / 255 for stelle in (1, 3, 5)]
    linear = [k / 12.92 if k <= 0.04045 else ((k + 0.055) / 1.055) ** 2.4 for k in kanaele]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _kontrast(a: str, b: str) -> float:
    hell, dunkel = sorted((_leuchtdichte(a), _leuchtdichte(b)), reverse=True)
    return (hell + 0.05) / (dunkel + 0.05)


def _mischen(a: str, b: str, anteil: float) -> str:
    """`color-mix(in srgb, a anteil, b)` als Hexwert."""
    kanaele = [
        round(int(a[i : i + 2], 16) * anteil + int(b[i : i + 2], 16) * (1 - anteil))
        for i in (1, 3, 5)
    ]
    return "#" + "".join(f"{k:02x}" for k in kanaele)


def _aufgeloest(palette: dict, name: str) -> str:
    """Ein Wert der Palette; `var(--x)` zeigt auf einen anderen Wert, `color-mix` mischt zwei."""
    wert = palette[name]
    while wert.startswith("var("):
        wert = palette[wert[4:-1]]
    mix = re.fullmatch(r"color-mix\(in srgb, var\((--[\w-]+)\) (\d+)%, var\((--[\w-]+)\)\)", wert)
    if mix:
        a, b = _aufgeloest(palette, mix[1]), _aufgeloest(palette, mix[3])
        return _mischen(a, b, int(mix[2]) / 100)
    return wert


@pytest.fixture(scope="module")
def paletten(tmp_path_factory):
    if shutil.which("node") is None:
        pytest.skip("node nicht vorhanden")
    return _im_browser(
        tmp_path_factory.mktemp("paletten"), "console.log(JSON.stringify(o.PALETTEN));"
    )


def test_windhager_dunkel_ist_anthrazit_ohne_blaustich(paletten):
    satz = paletten["windhager_dunkel"]
    for name in ("--hn-grund", "--hn-karte", "--hn-linie", "--hn-flaeche", "--hn-gedaempft"):
        r, g, b = (int(satz[name][stelle : stelle + 2], 16) for stelle in (1, 3, 5))
        assert max(r, g, b) - min(r, g, b) <= 4, name
    assert _kontrast(satz["--hn-karte"], satz["--hn-grund"]) >= 1.15


@pytest.mark.parametrize("fassung", ["windhager_hell", "windhager_dunkel"])
def test_windhager_schrift_haelt_den_kontrast(paletten, fassung):
    satz = paletten[fassung]
    for flaeche in ("--hn-karte", "--hn-grund"):
        for schrift in ("--hn-text", "--hn-gedaempft", "--hn-akzent"):
            wert = _kontrast(_aufgeloest(satz, schrift), _aufgeloest(satz, flaeche))
            assert wert >= 4.5, (schrift, flaeche, round(wert, 2))
    haupttaste = _kontrast(
        _aufgeloest(satz, "--hn-haupttaste-text"), _aufgeloest(satz, "--hn-haupttaste")
    )
    assert haupttaste >= 4.5


@pytest.mark.parametrize("fassung", ["windhager_hell", "windhager_dunkel"])
def test_windhager_faerbt_nur_auswahl_und_haupttaste_rot(paletten, fassung):
    """Verwerfen steht neutral; das Rot bleibt Auswahl, Reiter und „Übernehmen“."""
    satz = paletten[fassung]
    assert satz["--hn-verwerfen-text"] == "var(--hn-text)"
    assert _aufgeloest(satz, "--hn-haupttaste-text") == "#ffffff"


def test_werte_und_marken_setzt_kein_satz(paletten):
    """Werte stehen in Textfarbe, Marken gedämpft, in jedem Satz; die Rollen stehen nur in `grund.js`."""
    grund = (KOMPONENTE / "frontend" / "stil" / "grund.js").read_text(encoding="utf-8")
    assert "--hn-wert: var(--hn-text);" in grund
    assert "--hn-marke: var(--hn-gedaempft);" in grund
    gesetzt = [
        f"{name} {rolle}"
        for name, satz in paletten.items()
        for rolle in ("--hn-wert", "--hn-marke")
        if rolle in satz
    ]
    assert not gesetzt, gesetzt


@pytest.mark.parametrize("deckung", [0.12, 0.15, 0.18])
def test_schrift_im_akzent_haelt_auf_getoenter_flaeche(paletten, deckung):
    """Chips, „?“ und Linien tragen Akzentschrift auf einem Hauch Akzent; das hält 4,5:1 auf jedem Grund.

    Marken stehen gedämpft; ihren Hauch prüft `test_oberflaeche_rollen_kontrast.py` je Stelle.
    """
    for name, satz in paletten.items():
        for schrift, ton in (("--hn-akzent-schrift", "--hn-akzent"),):
            farbe = _aufgeloest(satz, schrift)
            for flaeche in ("--hn-karte", "--hn-grund", "--hn-flaeche"):
                unter = _aufgeloest(satz, flaeche)
                if flaeche == "--hn-flaeche" and deckung > 0.12:
                    continue
                getoent = _mischen(_aufgeloest(satz, ton), unter, deckung)
                wert = _kontrast(farbe, getoent)
                assert wert >= 4.5, (name, schrift, flaeche, deckung, round(wert, 2))


def _fehler_auf_karte(karte: str) -> str:
    """`--hn-fehler` aus `stil/grund.js`: Auf heller Karte dunkelt der Ton im linearen sRGB auf 0,34 ab."""
    faktor = 0.34 if _leuchtdichte(karte) > 0.18 else 1

    def kanal(wert: int) -> int:
        k = wert / 255
        lin = (k / 12.92 if k <= 0.04045 else ((k + 0.055) / 1.055) ** 2.4) * faktor
        return round(255 * (lin * 12.92 if lin <= 0.0031308 else 1.055 * lin ** (1 / 2.4) - 0.055))

    return "#" + "".join(f"{kanal(int('ff8a80'[i : i + 2], 16)):02x}" for i in (0, 2, 4))


def test_loeschen_haelt_auf_seinem_roten_hauch(paletten):
    """„Löschen“ steht in `--hn-fehler-schrift` auf 20 % Rot; das hält 4,5:1 in jedem Satz."""
    grund = (KOMPONENTE / "frontend" / "stil" / "grund.js").read_text(encoding="utf-8")
    anteil = re.search(
        r"--hn-fehler-schrift: color-mix\(in srgb, var\(--hn-fehler\) (\d+)%, var\(--hn-text\)\)",
        grund,
    )
    assert anteil
    for name, satz in paletten.items():
        karte, text = _aufgeloest(satz, "--hn-karte"), _aufgeloest(satz, "--hn-text")
        schrift = _mischen(_fehler_auf_karte(karte), text, int(anteil[1]) / 100)
        wert = _kontrast(schrift, _mischen("#e53935", karte, 0.2))
        assert wert >= 4.5, (name, round(wert, 2))


def test_werte_marken_und_dialogtasten_folgen_ihren_rollen():
    stil = KOMPONENTE / "frontend" / "stil"
    zeilen = (stil / "zeilen.js").read_text(encoding="utf-8")
    karten = (stil / "karten.js").read_text(encoding="utf-8")
    dialog = (stil / "dialog.js").read_text(encoding="utf-8")
    grund = (stil / "grund.js").read_text(encoding="utf-8")
    assert re.search(r"\.status-zeile \.wert \{[^}]*color: var\(--hn-wert\)", zeilen)
    assert re.search(r"\.karten-anlage \{[^}]*color: var\(--hn-marke\)", karten)
    assert re.search(r"\.fragezeichen \{[^}]*color: var\(--hn-marke\)", karten)
    assert re.search(r"\.dialog-taste\.akzent \{[^}]*background: var\(--hn-haupttaste\)", dialog)
    assert re.search(
        r"\.dialog-taste\.verwerfen[^{}]*\{[^}]*color: var\(--hn-verwerfen-text\)", dialog
    )
    assert ":hover:not(" not in dialog, "schlägt sonst die Farbe der Haupttaste"
    assert re.search(r"\.dialog-taste\.betont \{[^}]*color: var\(--hn-verwerfen-text\)", dialog)
    darstellung = (stil / "darstellung.js").read_text(encoding="utf-8")
    assert re.search(
        r"\.dv-tasten \.zp-taste\.zp-aktivieren \{[^}]*background: var\(--hn-haupttaste\)",
        darstellung,
    ), "die Vorschau zeigt die Haupttaste in ihrer Farbe"
    for rolle in ("--hn-wert", "--hn-marke", "--hn-haupttaste", "--hn-verwerfen-text"):
        assert f"{rolle}:" in grund, rolle


def test_schaubild_windhager_dunkel_ohne_blaustich(farben):
    for name in ("korpus", "korpus_hell", "korpus_dunkel", "rahmen", "text"):
        farbe = farben.FARBEN_WINDHAGER_DUNKEL[name]
        r, g, b = (int(farbe[stelle : stelle + 2], 16) for stelle in (1, 3, 5))
        assert max(r, g, b) - min(r, g, b) <= 4, name


def test_die_haupttaste_ist_in_jedem_satz_gefuellt_und_lesbar(paletten):
    """„Übernehmen“ und „Aktivieren“ sind die eine Handlung ihrer Fläche; gefüllt gehen sie auf dunkel nicht unter."""
    for name, satz in paletten.items():
        assert _aufgeloest(satz, "--hn-haupttaste").startswith("#"), name
        wert = _kontrast(
            _aufgeloest(satz, "--hn-haupttaste-text"), _aufgeloest(satz, "--hn-haupttaste")
        )
        assert wert >= 4.5, (name, round(wert, 2))


@pytest.mark.parametrize("satz", ["heatnexus", "terrakotta", "petrol", "pflaume"])
def test_dunkle_karten_heben_sich_vom_grund_ab(paletten, farben, satz):
    """Karte und Grund liegen in dunklen Sätzen sichtbar auseinander; Schrift bleibt auf beiden lesbar."""
    farbe = paletten[f"{satz}_dunkel"]
    assert _kontrast(farbe["--hn-karte"], farbe["--hn-grund"]) >= 1.19
    for flaeche in ("--hn-karte", "--hn-grund"):
        for schrift in ("--hn-text", "--hn-gedaempft", "--hn-akzent"):
            wert = _kontrast(_aufgeloest(farbe, schrift), _aufgeloest(farbe, flaeche))
            assert wert >= 4.5, (schrift, flaeche, round(wert, 2))
    if satz != "heatnexus":
        schaubild = getattr(farben, f"FARBEN_{satz.upper()}")
        assert schaubild["korpus"] == farbe["--hn-karte"]
        assert schaubild["korpus_dunkel"] == farbe["--hn-grund"]
