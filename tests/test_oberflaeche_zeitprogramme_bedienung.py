"""Zeitprogramme bedienen: Reiter, Zeilen, Tipp, Editor, Tastatur und Vorleser.

Gefahren wird der Reiter in Node gegen die DOM-Attrappe (`js/dom-attrappe.mjs`).
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

KOMPONENTE = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus"
LAUF = Path(__file__).parent / "js" / "zeitprogramme-bedienung.mjs"


@pytest.fixture(scope="module")
def befund() -> dict:
    lauf = subprocess.run(
        ["node", str(LAUF), str(KOMPONENTE / "frontend"), str(KOMPONENTE / "sprachen")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def _abschnitt(befund: dict, name: str) -> dict:
    teil = befund[name]
    assert "fehler" not in teil, teil.get("fehler")
    return teil


def test_reiter_lassen_den_gemeinsamen_anfang_weg(befund):
    reiter = _abschnitt(befund, "reiter")
    assert reiter["zirkulation"] == {
        "vorsatz": "WW-Zirkulationsprogramm",
        "namen": ["Temperatursteuerung", "Zeitsteuerung"],
    }
    assert reiter["heizen"] == {"vorsatz": "Heizprogramm", "namen": ["1", "2"]}


def test_der_vorsatz_endet_an_einer_wortgrenze(befund):
    assert _abschnitt(befund, "reiter")["englisch"] == {
        "vorsatz": "DHW circulation program",
        "namen": ["Temperature control", "Time control"],
    }


def test_ohne_eigenen_rest_bleiben_die_namen_ganz(befund):
    reiter = _abschnitt(befund, "reiter")
    assert reiter["gleich"] == {"vorsatz": "", "namen": ["Programm", "Programm"]}
    assert reiter["teil"] == {"vorsatz": "", "namen": ["Programm", "Programm 2"]}
    assert reiter["ohne"] == {"vorsatz": "", "namen": ["Heizprogramm 1", "Warmwasserprogramm"]}
    assert reiter["bezeichnung"] == {
        "vorsatz": "Heizprogramm",
        "namen": ["1", "2 – Übergangszeit"],
    }


def test_gleiche_nachbartage_stehen_in_einer_zeile(befund):
    assert _abschnitt(befund, "zusammen")["werktage"] == ["Mo–Fr", "Sa, So"]


def test_gleiche_tage_ohne_gemeinsame_grenze_bleiben_getrennt(befund):
    assert _abschnitt(befund, "zusammen")["getrennt"] == ["Mo", "Di", "Mi", "Do–So"]


def test_eine_unveraenderte_sammelzeile_schreibt_nichts(befund):
    assert _abschnitt(befund, "zusammen")["unveraendert"] == []


def test_eine_geaenderte_sammelzeile_schreibt_einen_block_fuer_alle_ihre_tage(befund):
    (bloecke,) = _abschnitt(befund, "zusammen")["geaendert"]
    assert bloecke == [
        {
            "weekdays": ["Mo", "Tu", "We", "Th", "Fr"],
            "switch_points": [{"time": "06:00", "value": 22}, {"time": "22:00", "value": 16}],
        },
        {
            "weekdays": ["Sa"],
            "switch_points": [{"time": "07:30", "value": 21}, {"time": "23:00", "value": 16}],
        },
        {
            "weekdays": ["Su"],
            "switch_points": [{"time": "07:30", "value": 21}, {"time": "23:00", "value": 16}],
        },
    ]


@pytest.mark.parametrize("stil", ["tabelle", "spur"])
def test_eine_sammelzeile_mit_verschiedenem_vortag_wird_geteilt(befund, stil):
    ansicht = _abschnitt(befund, "vortag")[stil]
    assert ansicht["tage"] == ["Mo", "Di–Fr", "Sa", "So"]
    assert "je nach Vortag" not in ansicht["text"]


@pytest.mark.parametrize("stil", ["tabelle", "spur"])
def test_unter_einer_geteilten_zeile_steht_ihr_wert_vom_vortag(befund, stil):
    vortag = [zeile.replace(" ", " ") for zeile in _abschnitt(befund, "vortag")[stil]["vortag"]]
    assert vortag == [
        "beginnt mit 19 °C vom Vortag",
        "beginnt mit 16 °C vom Vortag",
        "beginnt mit 16 °C vom Vortag",
        "beginnt mit 19 °C vom Vortag",
    ]


def test_eine_ganze_zeile_nennt_keinen_vortag(befund):
    assert _abschnitt(befund, "zusammen")["ohneVortag"] == 0


def test_der_editor_einer_geteilten_zeile_nennt_den_block(befund):
    assert _abschnitt(befund, "vortag")["loesen"] == "Speichern löst Mo aus dem Block Mo–Fr heraus."


def test_eine_geteilte_zeile_schreibt_nur_ihre_tage(befund):
    (bloecke,) = _abschnitt(befund, "vortag")["geschrieben"]
    assert bloecke == [
        {
            "weekdays": ["Tu", "We", "Th", "Fr"],
            "switch_points": [{"time": "05:30", "value": 21}, {"time": "23:00", "value": 16}],
        },
        {"weekdays": ["Sa", "Su"], "switch_points": [{"time": "21:00", "value": 19}]},
        {
            "weekdays": ["Mo"],
            "switch_points": [{"time": "05:30", "value": 22}, {"time": "23:00", "value": 16}],
        },
    ]


def test_der_tipp_bleibt_innerhalb_der_spur(befund):
    """Die Spur ist 330 px breit, der Tipp 120 px; am Rand rückt er nach innen."""
    assert _abschnitt(befund, "tipp")["lagen"] == [60, 159, 270]


def test_der_tipp_schliesst_mit_escape_und_antippen_daneben(befund):
    tipp = _abschnitt(befund, "tipp")
    assert (tipp["offen"], tipp["nachTaste"], tipp["nachEscape"]) == (True, True, False)
    assert tipp["nachKlick"] is False


def test_es_ist_hoechstens_ein_tipp_offen(befund):
    assert _abschnitt(befund, "tipp")["zweiOffen"] == 1


def test_nach_enter_bleibt_der_fokus_auf_der_geoeffneten_zeile(befund):
    assert _abschnitt(befund, "editor")["nachEnter"] == {"lage": "zeile true", "offen": True}


def test_im_editor_bleibt_der_fokus_an_seiner_taste(befund):
    editor = _abschnitt(befund, "editor")
    assert (editor["nachMehr"], editor["nachTag"]) == ("mehr", "tag:Sa")


def test_nach_dem_entfernen_rueckt_der_fokus_zur_vorigen_schaltzeit(befund):
    assert _abschnitt(befund, "editor")["nachWeg"] == "weg:1"


def test_escape_schliesst_den_editor_und_kehrt_zur_zeile_zurueck(befund):
    editor = _abschnitt(befund, "editor")
    assert editor["nachEscape"] == {"lage": "zeile false", "offen": False}
    assert editor["nachAbbrechen"] == {"lage": "zeile false", "offen": False}


TEMPERATUR = "WW-Zirkulationsprogramm Temperatursteuerung"
ZEIT = "WW-Zirkulationsprogramm Zeitsteuerung, gilt"


def test_nur_der_gewaehlte_reiter_ist_tabulatorziel(befund):
    tabulator = dict(_abschnitt(befund, "pfeile")["tabulator"])
    assert sorted(tabulator.values()) == ["-1", "0"]


def test_pfeiltasten_wandern_durch_die_reiter(befund):
    pfeile = _abschnitt(befund, "pfeile")
    assert [pfeile[k] for k in ("rechts", "nochmal", "ende", "anfang")] == [
        TEMPERATUR,
        ZEIT,
        ZEIT,
        TEMPERATUR,
    ]


def test_ein_gewaehlter_reiter_behaelt_den_fokus(befund):
    gewaehlt = _abschnitt(befund, "pfeile")["gewaehlt"]
    assert gewaehlt["name"].startswith(TEMPERATUR)
    assert gewaehlt["ausgewaehlt"] == "true"


def test_pfeiltasten_wandern_durch_die_zeilen(befund):
    assert _abschnitt(befund, "pfeile")["zeilen"] == [
        "Sa, So",
        "Mo–Fr",
        "Sa, So",
        "Mo–Fr",
        "Sa, So",
    ]


def test_vorleser_ueberspringen_die_achse(befund):
    achsen = _abschnitt(befund, "vorleser")["achsen"]
    assert achsen
    assert set(achsen) == {"true"}


@pytest.mark.parametrize(
    ("sprache", "erwartet"),
    [
        ("de", ["Heizprogramm 1, gilt", "Heizprogramm 2"]),
        ("en", ["Heating program 1, in effect", "Heating program 2"]),
        ("nl", ["Verwarmingsprogramma 1, actief", "Verwarmingsprogramma 2"]),
    ],
)
def test_der_geltende_reiter_nennt_gilt_als_eigenes_wort(befund, sprache, erwartet):
    assert _abschnitt(befund, "vorleser")[sprache] == erwartet


def test_stift_und_aktivieren_nennen_ihr_programm(befund):
    assert _abschnitt(befund, "benennen")["namen"] == [
        "Bezeichnung ändern: Heizprogramm 1",
        "Aktivieren: Heizprogramm 1",
    ]


def test_der_stift_fuehrt_ins_namensfeld_und_zurueck(befund):
    teil = _abschnitt(befund, "benennen")
    assert teil["vorher"] == "false"
    assert teil["geoeffnet"] == {"offen": "true", "feld": True, "stift": False}
    assert teil["geschlossen"] == {"offen": "false", "feld": False, "stift": True}


def test_im_balken_sagt_ein_satz_dass_antippen_details_zeigt(befund):
    hinweis = _abschnitt(befund, "hinweis")
    assert hinweis["spur"] == ["Antippen zeigt Zeit und Wert."]
    assert hinweis["en"] == ["Tap to show time and value."]
    assert hinweis["nl"] == ["Tik om tijd en waarde te tonen."]


def test_unter_der_tabelle_braucht_es_keinen_hinweis(befund):
    assert _abschnitt(befund, "hinweis")["tabelle"] == []


def test_mit_maus_bleibt_der_hinweis_verborgen():
    """Wer überfahren kann, sieht Zeit und Wert schon im Titel des Abschnitts."""
    stil = (KOMPONENTE / "frontend" / "stil" / "zeitprogramme.js").read_text(encoding="utf-8")
    regel = re.search(r"@media \(hover: hover\) \{([^}]*)\}", stil)
    assert regel and ".zp-tipphinweis" in regel.group(1) and "display: none" in regel.group(1)


def _folge(stand: list[dict]) -> list[tuple[str, bool, str]]:
    return [(karte["titel"], karte["aktiv"], karte["status"]) for karte in stand]


def test_karten_mit_laufendem_programm_stehen_vorn_und_tragen_aktiv(befund):
    """Ein Programm läuft, wenn seine Auswahl darauf steht; Karten ohne bekannte Auswahl zählen nicht."""
    aktiv = _abschnitt(befund, "aktivVorn")
    assert _folge(aktiv["anfang"]) == [
        ("Heizkreis", True, "Läuft · Heizprogramm 1, WW-Zirkulationsprogramm Zeitsteuerung"),
        ("Puffer", False, ""),
        ("Wärmepumpe", False, ""),
    ]


def test_beim_anordnen_bleibt_die_folge_der_ansicht(befund):
    """„Anordnung“ zeigt die Karten in derselben Folge wie die Ansicht."""
    aktiv = _abschnitt(befund, "aktivVorn")
    assert aktiv["anordnen"] == [karte[0] for karte in _folge(aktiv["anfang"])]


def test_ohne_laufendes_programm_bleibt_die_bisherige_folge(befund):
    aktiv = _abschnitt(befund, "aktivVorn")
    assert _folge(aktiv["puffer"]) == [
        ("Puffer", True, "Läuft · Zeitprogramm"),
        ("Wärmepumpe", False, ""),
        ("Heizkreis", False, ""),
    ]
    assert _folge(aktiv["keines"]) == [
        ("Puffer", False, ""),
        ("Wärmepumpe", False, ""),
        ("Heizkreis", False, ""),
    ]
    assert aktiv["rasterKinder"] == 3


def test_aktivieren_steht_bei_mehreren_programmen_unter_den_reitern(befund):
    """Lange Programme schieben die Taste sonst weit nach unten; ein einzelnes Programm behält sie unten."""
    ort = _abschnitt(befund, "tastenOrt")
    for gruppe, stand in ort["je"].items():
        if stand["reiter"] > 1:
            assert (stand["oben"], stand["unten"]) == (True, False), gruppe
        elif stand["oben"] or stand["unten"]:
            assert (stand["oben"], stand["unten"]) == (False, True), gruppe
    assert any(stand["reiter"] > 1 for stand in ort["je"].values())
    assert ort["kopfbereich"]


def test_nach_einem_reiterwechsel_zeigt_die_gruppe_wieder_das_laufende_programm(befund):
    """Die Wahl eines Programmreiters ist nur eine Ansicht; wer den Reiter verlässt, findet das laufende wieder."""
    wahl = _abschnitt(befund, "wahlZurueck")
    assert wahl["anderer"] in wahl["geklickt"]
    assert wahl["zurueck"] == wahl["vorher"]


def test_laufen_traegt_die_akzentfarbe_des_farbsatzes():
    """Kopf, Kreis um das Symbol und der Reiter des laufenden Programms folgen dem Akzent des Farbsatzes."""
    stil = (KOMPONENTE / "frontend" / "stil" / "zeitprogramme.js").read_text(encoding="utf-8")
    assert "var(--hn-gilt-flaeche)" in stil and "var(--hn-gilt)" in stil
    kopf = re.search(r"\.zp-karte\.aktiv \.zp-kopfbereich \{([^}]*)\}", stil)
    assert kopf and "var(--hn-akzent)" in kopf.group(1) and "border-bottom" in kopf.group(1)
    kreis = re.search(r"\.zp-karte\.aktiv \.zp-kartensymbol \{([^}]*)\}", stil)
    assert kreis and "var(--hn-akzent)" in kreis.group(1)
    nummer = re.search(r"\.zp-reiter button\.gilt \.zp-programmname[^{]*\{([^}]*)\}", stil)
    assert nummer and "var(--hn-text)" in nummer.group(1)
    reiter = re.search(r"\.zp-reiter button\.gilt \{([^}]*)\}", stil)
    assert reiter and "var(--hn-gilt-flaeche)" in reiter.group(1)
    assert "box-shadow" not in reiter.group(1)
    gewaehlt = re.search(r"\.zp-reiter button\[aria-selected=\"true\"\] \{([^}]*)\}", stil)
    assert gewaehlt and "inset 0 0 0 1.5px var(--hn-gewaehlt-rand)" in gewaehlt.group(1)


def test_die_statuszeile_steht_in_jeder_sprache(befund):
    aktiv = _abschnitt(befund, "aktivVorn")
    assert aktiv["en"] == "Running · Heizprogramm 1, WW-Zirkulationsprogramm Zeitsteuerung"
    assert aktiv["nl"] == "Actief · Heizprogramm 1, WW-Zirkulationsprogramm Zeitsteuerung"


def test_getrennt_steht_je_gruppe_eine_karte_mit_eigenem_zustand(befund):
    getrennt = _abschnitt(befund, "getrennt")
    assert [(k["titel"], k["aktiv"], k["status"], k["gruppen"]) for k in getrennt["anfang"]] == [
        ("Heizkreis · Heizen", True, "Läuft · Heizprogramm 1", ["heizen"]),
        (
            "Heizkreis · Zirkulation",
            True,
            "Läuft · WW-Zirkulationsprogramm Zeitsteuerung",
            ["zirkulation"],
        ),
        ("Puffer", False, "", ["puffer"]),
        ("Wärmepumpe", False, "", [""]),
    ]


def test_getrennt_sortiert_je_karte(befund):
    """Steht der Kreis auf Standby, ruht nur die Karte Heizen; die Zirkulation läuft weiter vorn."""
    titel = [(k["titel"], k["aktiv"]) for k in _abschnitt(befund, "getrennt")["ohneHeizen"]]
    assert titel == [
        ("Heizkreis · Zirkulation", True),
        ("Puffer", False),
        ("Wärmepumpe", False),
        ("Heizkreis · Heizen", False),
    ]


def test_getrennte_karten_sind_eine_spalte_breit_und_uebersetzt(befund):
    getrennt = _abschnitt(befund, "getrennt")
    assert set(getrennt["breiten"]) == {"1"}
    assert getrennt["englisch"][:2] == ["Heizkreis · Heating", "Heizkreis · Circulation"]


def test_die_warnung_ohne_ein_gilt_nur_fuer_die_gewaehlte_steuerung(befund):
    """Steht die Pumpe auf Temperatursteuerung, ist eine Zeitsteuerung ohne Ein keine Warnung wert."""
    ohne_ein = _abschnitt(befund, "ohneEin")
    assert ohne_ein == {"temperatur": 0, "zeit": 1}
