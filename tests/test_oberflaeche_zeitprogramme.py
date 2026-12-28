"""Zeitprogramme lesen: Klartext und Farben einer Tageszeile.

Je Block steht eine Spur in den Farben der Temperaturen und darunter der Klartext.
Beides wird aus den Abschnitten gerechnet; geprüft wird diese Rechnung in Node.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

FRONTEND = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "frontend"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

GESCHUETZT = " "


@pytest.fixture(scope="module")
def ansicht(tmp_path_factory) -> dict:
    """Klartext und Farben für typische Tage in Node rechnen."""
    skript = tmp_path_factory.mktemp("ansicht") / "ansicht.mjs"
    modul = (FRONTEND / "zeitprogramm.js").resolve().as_uri()
    seite = (FRONTEND / "zeitprogrammseite.js").resolve().as_uri()
    skript.write_text(
        f"""
import {{ abschnitte, farbe, skala }} from "{modul}";
import {{ blockEinsetzen, spurteile, zeitliste }} from "{seite}";

const p = (paare) => paare.map(([zeit, wert]) => ({{ zeit, wert }}));
const tag = (paare) => abschnitte(p(paare));
const raum = (paare) => skala([{{ tage: ["Mo"], punkte: p(paare) }}], "raum");
const schalt = skala([{{ tage: ["Mo"], punkte: p([[360, 1], [450, 0]]) }}]);
const wasser = skala([{{ tage: ["Mo"], punkte: p([[300, 52], [420, 40]]) }}], "wasser");

const werktag = [[330, 21], [480, 18], [960, 21.5], [1320, 18]];
const nacht = [[360, 18], [1320, 22]];
const woche = [
  {{ tage: ["Mo", "Tu", "We", "Th", "Fr"], punkte: p([[360, 21], [1320, 16]]) }},
  {{ tage: ["Sa", "Su"], punkte: p([[450, 21]]) }},
];
const vorher = JSON.stringify(woche);
const mitSamstag = blockEinsetzen(woche, 0, {{ tage: ["Mo", "Tu", "We", "Th", "Fr", "Sa"], punkte: p([[360, 21], [1320, 16]]) }});
const ganzeWoche = blockEinsetzen(woche, 0, {{ tage: ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], punkte: p([[360, 21]]) }});
const neuerBlock = blockEinsetzen([woche[0]], -1, {{ tage: ["Sa", "Su"], punkte: p([[480, 20]]) }});
const alleTage = [{{ tage: ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], punkte: p([[360, 21], [1320, 17]]) }}];
const nurWochenende = blockEinsetzen(alleTage, 0, {{ tage: ["Sa", "Su"], punkte: p([[480, 21]]) }});
const ohneTage = blockEinsetzen(woche, 1, {{ tage: [], punkte: p([[450, 21]]) }});

console.log(JSON.stringify({{
  werktag: zeitliste(tag(werktag), raum(werktag), {{ sprache: "de" }}),
  werktag_englisch: zeitliste(tag(werktag), raum(werktag), {{ sprache: "en" }}),
  ganztags: zeitliste(tag([[0, 20]]), raum([[0, 20]]), {{ sprache: "de" }}),
  ueber_mitternacht: zeitliste(tag(nacht), raum(nacht), {{ sprache: "de" }}),
  zirkulation: zeitliste(tag([[360, 1], [450, 0], [1080, 1], [1140, 0]]), schalt, {{ sprache: "de" }}),
  nie_an: zeitliste(tag([[360, 0]]), schalt, {{ sprache: "de" }}),
  leer: zeitliste([], raum(werktag), {{ sprache: "de" }}),
  kalt: farbe(14, raum(werktag)),
  warm: farbe(25, raum(werktag)),
  mitte: farbe(18, raum(werktag)),
  wasser_kalt: farbe(40, wasser),
  wasser_warm: farbe(65, wasser),
  spur_ohne: spurteile(tag(werktag), raum(werktag), {{ sprache: "de" }}),
  spur_mit: spurteile(tag(werktag), raum(werktag), {{ beschriften: true, sprache: "de" }}),
  spur_schalt: spurteile(tag([[360, 1], [450, 0], [1080, 1], [1260, 0]]), schalt, {{ beschriften: true, sprache: "de" }}),
  farben_werktag: spurteile(tag(werktag), raum(werktag)).map((teil) => teil.farbe),
  farben_erwartet: [18, 21, 18, 21.5, 18].map((wert) => farbe(wert, raum(werktag))),
  farben_schalt: spurteile(tag([[360, 1], [450, 0]]), schalt).map((teil) => teil.farbe),
  ein_farbe: farbe(1, schalt),
  mit_samstag: mitSamstag.map((b) => b.tage),
  ganze_woche: ganzeWoche.map((b) => b.tage),
  neuer_block: neuerBlock.map((b) => [b.tage, b.punkte]),
  nur_wochenende: nurWochenende.map((b) => [b.tage, b.punkte.length]),
  ohne_tage: ohneTage.map((b) => b.tage),
  unveraendert: JSON.stringify(woche) === vorher,
}}));
""",
        encoding="utf-8",
    )
    ausgabe = subprocess.run(
        ["node", str(skript)], capture_output=True, text=True, encoding="utf-8", check=True
    )
    return json.loads(ausgabe.stdout)


def _zeilen(liste):
    return [(z["zeit"], z["wert"]) for z in liste]


def test_die_liste_nennt_den_tag_der_reihe_nach(ansicht):
    assert _zeilen(ansicht["werktag"]) == [
        ("00:00 – 05:30", f"18{GESCHUETZT}°C"),
        ("05:30 – 08:00", f"21{GESCHUETZT}°C"),
        ("08:00 – 16:00", f"18{GESCHUETZT}°C"),
        ("16:00 – 22:00", f"21,5{GESCHUETZT}°C"),
        ("22:00 – 24:00", f"18{GESCHUETZT}°C"),
    ]


def test_die_liste_folgt_dem_zahlformat(ansicht):
    assert _zeilen(ansicht["werktag_englisch"])[3] == ("16:00 – 22:00", f"21.5{GESCHUETZT}°C")


def test_ein_einziger_wert_gilt_ganztags(ansicht):
    assert _zeilen(ansicht["ganztags"]) == [("00:00 – 24:00", f"20{GESCHUETZT}°C")]


def test_ein_wert_ueber_mitternacht_steht_am_anfang_und_am_ende_des_tages(ansicht):
    assert _zeilen(ansicht["ueber_mitternacht"]) == [
        ("00:00 – 06:00", f"22{GESCHUETZT}°C"),
        ("06:00 – 22:00", f"18{GESCHUETZT}°C"),
        ("22:00 – 24:00", f"22{GESCHUETZT}°C"),
    ]


def test_schaltprogramm_nennt_ein_und_aus(ansicht):
    assert [wert for _, wert in _zeilen(ansicht["zirkulation"])] == [
        "Aus",
        "Ein",
        "Aus",
        "Ein",
        "Aus",
    ]
    assert _zeilen(ansicht["zirkulation"])[1::2] == [
        ("06:00 – 07:30", "Ein"),
        ("18:00 – 19:00", "Ein"),
    ]
    assert _zeilen(ansicht["nie_an"]) == [("00:00 – 24:00", "Aus")]


def test_ein_tag_ohne_abschnitte_hat_keine_schaltzeiten(ansicht):
    assert ansicht["leer"] == []


def test_die_balken_reichen_von_grau_bis_orange(ansicht):
    """Ohne Wahl gilt „Grau bis Orange“: ein Ton, dessen Stärke der Temperatur folgt."""
    assert ansicht["kalt"] == "color-mix(in oklab, var(--hn-glut) 0%, var(--hn-skala-ruhe))"
    assert ansicht["warm"] == "color-mix(in oklab, var(--hn-glut) 100%, var(--hn-skala-ruhe))"
    assert ansicht["mitte"].startswith("color-mix(in oklab,")
    assert "rgb(" not in ansicht["mitte"]


def test_warmwasser_nutzt_dieselbe_farbfamilie_auf_eigener_spanne(ansicht):
    assert (ansicht["wasser_kalt"], ansicht["wasser_warm"]) == (
        "color-mix(in oklab, var(--hn-glut) 0%, var(--hn-skala-ruhe))",
        "color-mix(in oklab, var(--hn-glut) 100%, var(--hn-skala-ruhe))",
    )


def test_die_spur_traegt_ohne_wunsch_keine_zahlen(ansicht):
    assert [teil["text"] for teil in ansicht["spur_ohne"]] == ["", "", "", "", ""]
    assert [teil["ruhe"] for teil in ansicht["spur_ohne"]] == [True, False, True, False, True]


def test_abschnitte_ab_zwei_stunden_tragen_ihren_wert(ansicht):
    texte = [teil["text"] for teil in ansicht["spur_mit"]]
    assert texte == ["18°", "21°", "18°", "21,5°", "18°"]
    assert ansicht["spur_mit"][1]["tipp"] == f"05:30–08:00 · 21{GESCHUETZT}°C"


def test_ein_schaltprogramm_beschriftet_nur_breite_ein_fenster(ansicht):
    """06:00–07:30 ist zu schmal für eine Beschriftung; der Tipp nennt es."""
    teile = ansicht["spur_schalt"]
    assert [teil["text"] for teil in teile] == ["", "", "", "Ein", ""]
    assert [teil["farbe"] is None for teil in teile] == [True, False, True, False, True]
    assert teile[1]["tipp"] == "06:00–07:30 · Ein"


def test_jeder_abschnitt_traegt_die_farbe_seiner_temperatur(ansicht):
    """Auch die übrige Zeit ist eingefärbt, auf der festen Skala des Programms."""
    assert ansicht["farben_werktag"] == ansicht["farben_erwartet"]
    assert len(set(ansicht["farben_werktag"])) == 3


def test_ein_schaltprogramm_faerbt_nur_ein(ansicht):
    assert ansicht["farben_schalt"] == [None, ansicht["ein_farbe"], None]


def test_die_liste_nennt_die_farbe_jeder_zeile(ansicht):
    assert [zeile["farbe"] for zeile in ansicht["werktag"]] == ansicht["farben_erwartet"]
    assert ansicht["zirkulation"][0]["farbe"] is None


def test_ein_tag_wandert_aus_dem_anderen_block(ansicht):
    assert ansicht["mit_samstag"] == [["Mo", "Tu", "We", "Th", "Fr", "Sa"], ["Su"]]


def test_abgewaehlte_tage_behalten_ihre_schaltzeiten(ansicht):
    """„täglich“ öffnen und nur das Wochenende ändern: Montag bis Freitag bleiben, wie sie waren."""
    assert ansicht["nur_wochenende"] == [[["Mo", "Tu", "We", "Th", "Fr"], 2], [["Sa", "Su"], 1]]


def test_ein_block_ohne_tage_aendert_nichts(ansicht):
    assert ansicht["ganze_woche"] == [["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]]
    assert ansicht["ohne_tage"] == [["Mo", "Tu", "We", "Th", "Fr"], ["Sa", "Su"]]


def test_tage_ohne_block_bekommen_einen_neuen(ansicht):
    assert ansicht["neuer_block"] == [
        [["Mo", "Tu", "We", "Th", "Fr"], [{"zeit": 360, "wert": 21}, {"zeit": 1320, "wert": 16}]],
        [["Sa", "Su"], [{"zeit": 480, "wert": 20}]],
    ]


def test_das_programm_der_anlage_bleibt_unberuehrt(ansicht):
    assert ansicht["unveraendert"] is True


# ---------------------------------------------------------------------------
# Stromtarifprogramm `54/7`: Werte 0–4 heißen Tarif 1–5, es lässt sich nur ansehen
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def tarif(tmp_path_factory) -> dict:
    """Skala, Klartext und Farben des Tarifprogramms in Node rechnen."""
    skript = tmp_path_factory.mktemp("tarif") / "tarif.mjs"
    modul = (FRONTEND / "zeitprogramm.js").resolve().as_uri()
    seite = (FRONTEND / "zeitprogrammseite.js").resolve().as_uri()
    skript.write_text(
        f"""
import {{ abschnitte, farbe, skala, wertText }} from "{modul}";
import {{ nurLesen, spurteile, zeitliste }} from "{seite}";

const p = (paare) => paare.map(([zeit, wert]) => ({{ zeit, wert }}));
const paare = [[360, 0], [1320, 1]];
const grenzen = skala([{{ tage: ["Mo"], punkte: p(paare) }}], "tarif");
const englisch = (text) => ({{ Tarif: "Tariff" }})[text] || text;

console.log(JSON.stringify({{
  grenzen,
  tabelle: zeitliste(abschnitte(p(paare)), grenzen, {{ sprache: "de" }}),
  englisch: zeitliste(abschnitte(p(paare)), grenzen, {{ sprache: "en", t: englisch }}),
  spur: spurteile(abschnitte(p(paare)), grenzen, {{ beschriften: true, sprache: "de" }}),
  schmal: [[120, 21], [120, 20.5], [150, 20.5]].map(([bis, wert]) =>
    spurteile([{{ von: 0, bis, wert }}, {{ von: bis, bis: 1440, wert: 24 }}], {{ min: 14, max: 24, art: "raum" }}, {{ beschriften: true, sprache: "de" }})[0].text),
  wert: wertText(4, grenzen),
  farben: [0, 1, 2, 3, 4].map((wert) => farbe(wert, grenzen)),
  schalt_leer: skala([{{ tage: ["Mo"], punkte: [] }}], "schalt"),
  wasser_null: skala([{{ tage: ["Mo"], punkte: p([[360, 0]]) }}], "wasser"),
  wasser_null_text: zeitliste(abschnitte(p([[360, 0]])), skala([{{ tage: ["Mo"], punkte: p([[360, 0]]) }}], "wasser"), {{ sprache: "de" }}),
  ohne_art_null: skala([{{ tage: ["Mo"], punkte: p([[360, 0]]) }}]),
  nur_lesen: nurLesen({{ art: "tarif" }}),
  raum_bearbeitbar: nurLesen({{ art: "raum" }}),
}}));
""",
        encoding="utf-8",
    )
    ausgabe = subprocess.run(
        ["node", str(skript)], capture_output=True, text=True, encoding="utf-8", check=True
    )
    return json.loads(ausgabe.stdout)


def test_das_tarifprogramm_ist_kein_schaltprogramm(tarif):
    """Nur aus 0 und 1 sieht es aus wie Aus und Ein; die Art „tarif“ entscheidet."""
    assert tarif["grenzen"]["schalt"] is False
    assert tarif["grenzen"]["art"] == "tarif"


def test_das_tarifprogramm_nennt_tarife_ohne_grad(tarif):
    assert _zeilen(tarif["tabelle"]) == [
        ("00:00 – 06:00", "Tarif 2"),
        ("06:00 – 22:00", "Tarif 1"),
        ("22:00 – 24:00", "Tarif 2"),
    ]
    assert _zeilen(tarif["englisch"])[1] == ("06:00 – 22:00", "Tariff 1")
    assert tarif["wert"] == "Tarif 5"
    assert all("°" not in teil["text"] and "°" not in teil["tipp"] for teil in tarif["spur"])
    assert [teil["text"] for teil in tarif["spur"]] == ["Tarif 2", "Tarif 1", ""]


def test_ein_zu_schmaler_abschnitt_bleibt_ohne_text(tarif):
    """Zwei Stunden tragen „21°“; „20,5°“ stand dort angeschnitten, auch „Tarif 2“ passt nicht hinein."""
    assert tarif["schmal"] == ["21°", "", "20,5°"]


def test_jeder_tarif_hat_seine_farbe(tarif):
    assert len(set(tarif["farben"])) == 5


def test_nur_das_tarifprogramm_ist_nur_lesbar(tarif):
    assert tarif["nur_lesen"] is True
    assert tarif["raum_bearbeitbar"] is False


@pytest.fixture(scope="module")
def tarifzeilen() -> dict:
    """Die Tageszeilen eines Tarif- und eines Raumprogramms im Panel aufbauen und antippen."""
    skript = Path(__file__).parent / "js" / "zeitprogramm-tarif.mjs"
    ausgabe = subprocess.run(
        ["node", str(skript), str(FRONTEND / "heatnexus-panel.js")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(ausgabe.stdout)


def test_die_zeile_des_tarifprogramms_oeffnet_keinen_editor(tarifzeilen):
    """Aufklappen zeigt die Zeiten; „Bearbeiten“ gibt es dort nicht."""
    tarif = tarifzeilen["tarif"]
    assert tarif["zeilen"] == 1
    assert tarif["rollen"] == ["button"]
    assert tarif["taste"] is False
    assert tarif["editor"] is False
    assert "Tarif 5" in tarif["text"]
    assert all("°" not in wert for wert in tarif["text"])


def test_die_zeile_eines_raumprogramms_bleibt_bedienbar(tarifzeilen):
    raum = tarifzeilen["raum"]
    assert raum["rollen"] == ["button"]
    assert raum["taste"] is True
    assert raum["editor"] is True


def test_die_art_vom_server_geht_vor_den_werten(tarif):
    """Ein Schaltprogramm ohne Schaltzeit bleibt eines; ein Wasserprogramm mit 0 zeigt 0 °C."""
    assert tarif["schalt_leer"]["schalt"] is True
    assert tarif["wasser_null"]["schalt"] is False
    assert _zeilen(tarif["wasser_null_text"]) == [("00:00 – 24:00", f"0{GESCHUETZT}°C")]


def test_ohne_art_entscheiden_weiter_die_werte(tarif):
    assert tarif["ohne_art_null"]["schalt"] is True


def test_jede_exportierte_bauteilfunktion_hat_einen_aufrufer():
    """Eine exportierte Funktion, die Knoten baut, wird in einer anderen Datei des Frontends genutzt."""
    dateien = {datei: datei.read_text(encoding="utf-8") for datei in FRONTEND.rglob("*.js")}
    ohne = [
        f"{datei.name}: {name}"
        for datei, text in dateien.items()
        for name in re.findall(r"export function (\w+Knoten)\b", text)
        if not any(re.search(rf"\b{name}\b", rest) for d, rest in dateien.items() if d != datei)
    ]
    assert ohne == []


def test_die_felder_der_editoren_entstehen_an_einer_stelle():
    """Zeit-, Wert- und Ein/Aus-Feld baut nur zeileneditor.js; der Dialog nutzt dieselben Felder."""
    dateien = {datei.name: datei.read_text(encoding="utf-8") for datei in FRONTEND.rglob("*.js")}
    for merkmal in ("ZEITRASTER * 60", "String(WERTRASTER)", '["0", "Aus"]'):
        fundorte = [name for name, text in dateien.items() for _ in range(text.count(merkmal))]
        assert fundorte == ["zeileneditor.js"], merkmal
