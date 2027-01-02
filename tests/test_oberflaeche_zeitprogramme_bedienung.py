"""Zeitprogramme bedienen: Programmwahl, Zeilen, Tipp, Editor, Tastatur und Vorleser.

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


def test_die_programmwahl_laesst_den_gemeinsamen_anfang_weg(befund):
    wahl = _abschnitt(befund, "wahl")
    assert wahl["zirkulation"] == ["Temperatursteuerung", "Zeitsteuerung"]
    assert wahl["bezeichnung"] == ["1 – Winter", "2 – Übergangszeit"]


def test_der_gemeinsame_anfang_endet_an_einer_wortgrenze(befund):
    assert _abschnitt(befund, "wahl")["englisch"] == ["Temperature control", "Time control"]


def test_ohne_eigenen_rest_bleiben_die_namen_ganz(befund):
    """Auch eine Nummer allein sagt nicht, welches Programm gemeint ist."""
    wahl = _abschnitt(befund, "wahl")
    assert wahl["heizen"] == ["Heizprogramm 1", "Heizprogramm 2"]
    assert wahl["gleich"] == ["Programm", "Programm"]
    assert wahl["teil"] == ["Programm", "Programm 2"]
    assert wahl["ohne"] == ["Heizprogramm 1", "Warmwasserprogramm"]
    assert wahl["nummer"] == ["Heizprogramm 1", "Heizprogramm 2 – Übergangszeit"]


def test_ein_anderes_programm_ansehen_nennt_das_geltende(befund):
    wahl = _abschnitt(befund, "wahl")
    assert wahl["gezeigt"] == "sensor.heizprogramm_2"
    assert wahl["anderes"] == ["Heizprogramm 1 · aktiv", "Heizprogramm 2"]
    assert wahl["ruht"] == "Nicht aktiv"
    assert wahl["fokus"] is True


def test_ein_programm_steht_als_wert_mit_dem_was_gerade_gilt(befund):
    """In einer Zeile hat die ganze Woche keinen Platz."""
    werte = _abschnitt(befund, "alsWert")
    assert werte["heute"] == "21\u202f°C bis 22:00 Uhr"
    assert werte["morgen"] == "Aus bis morgen 06:00 Uhr"
    assert "bis" not in werte["ohneWechsel"] and "→" not in werte["ohneWechsel"]


def test_gleiche_nachbartage_stehen_in_einer_zeile(befund):
    assert _abschnitt(befund, "zusammen")["werktage"] == ["Mo–Fr", "Sa, So"]


def test_gleiche_tage_ohne_gemeinsame_grenze_bleiben_getrennt(befund):
    assert _abschnitt(befund, "zusammen")["getrennt"] == ["Mi", "Mo", "Di", "Do–So"]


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
    assert ansicht["tage"] == ["Di–Fr", "Mo", "Sa", "So"]
    assert "je nach Vortag" not in ansicht["text"]


@pytest.mark.parametrize("stil", ["tabelle", "spur"])
def test_unter_einer_geteilten_zeile_steht_ihr_wert_vom_vortag(befund, stil):
    vortag = [zeile.replace(" ", " ") for zeile in _abschnitt(befund, "vortag")[stil]["vortag"]]
    assert vortag == [
        "beginnt mit 16 °C vom Vortag",
        "beginnt mit 19 °C vom Vortag",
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
    """Enter klappt auf, „Bearbeiten“ öffnet den Editor, die Leertaste klappt wieder zu."""
    editor = _abschnitt(befund, "editor")
    assert editor["nachEnter"] == {"lage": "zeile true", "offen": False}
    assert editor["nachBearbeiten"] == {"lage": "zeile true", "offen": True}
    assert editor["nachLeertaste"] == "zeile false"


def test_im_editor_bleibt_der_fokus_an_seiner_taste(befund):
    editor = _abschnitt(befund, "editor")
    assert (editor["nachMehr"], editor["nachTag"]) == ("mehr", "tag:Sa")


def test_nach_dem_entfernen_rueckt_der_fokus_zur_vorigen_schaltzeit(befund):
    assert _abschnitt(befund, "editor")["nachWeg"] == "weg:1"


def test_escape_schliesst_den_editor_und_kehrt_zur_zeile_zurueck(befund):
    editor = _abschnitt(befund, "editor")
    assert editor["nachEscape"] == {"lage": "zeile true", "offen": False}
    assert editor["nachAbbrechen"] == {"lage": "zeile true", "offen": False}


def test_die_uhrzeit_rastet_erst_nach_dem_tippen(befund):
    assert _abschnitt(befund, "tippen") == {
        "waehrend": ["07:03", "07:38"],
        "leer": "",
        "danach": "07:45",
    }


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
        ("de", ["Heizen: Programm", "Heizprogramm 1 · aktiv", "Heizprogramm 2"]),
        ("en", ["Heating: Program", "Heating program 1 · active", "Heating program 2"]),
        (
            "nl",
            ["Verwarming: Programma", "Verwarmingsprogramma 1 · actief", "Verwarmingsprogramma 2"],
        ),
    ],
)
def test_die_programmwahl_nennt_gruppe_und_geltendes_programm(befund, sprache, erwartet):
    assert _abschnitt(befund, "vorleser")[sprache] == erwartet


def test_stift_und_aktivieren_nennen_ihr_programm(befund):
    assert _abschnitt(befund, "benennen")["namen"] == [
        "Umbenennen: Heizprogramm 1",
        "Aktivieren: Heizprogramm 1",
    ]


def test_der_stift_fuehrt_ins_namensfeld_und_zurueck(befund):
    teil = _abschnitt(befund, "benennen")
    assert teil["vorher"] == "false"
    assert teil["geoeffnet"] == {"offen": "true", "feld": True, "stift": False}
    assert teil["geschlossen"] == {"offen": "false", "feld": False, "stift": True}


def test_der_getippte_name_uebersteht_einen_reiterwechsel(befund):
    getippt, verworfen = _abschnitt(befund, "benennen")["entwurf"]
    assert getippt == "Ferien"
    assert verworfen != "Ferien"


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


def _folge(stand: list[dict]) -> list[tuple[str, bool]]:
    return [(karte["titel"], karte["aktiv"]) for karte in stand]


def test_karten_mit_laufendem_programm_stehen_vorn_und_tragen_aktiv(befund):
    """Ein Programm läuft, wenn seine Auswahl darauf steht; Karten ohne bekannte Auswahl zählen nicht."""
    aktiv = _abschnitt(befund, "aktivVorn")
    assert _folge(aktiv["anfang"]) == [
        ("Heizkreis", True),
        ("Puffer", False),
        ("Wärmepumpe", False),
    ]


def test_beim_anordnen_bleibt_die_folge_der_ansicht(befund):
    """„Anordnung“ zeigt die Karten in derselben Folge wie die Ansicht."""
    aktiv = _abschnitt(befund, "aktivVorn")
    assert aktiv["anordnen"] == [karte[0] for karte in _folge(aktiv["anfang"])]


def test_ohne_laufendes_programm_bleibt_die_bisherige_folge(befund):
    aktiv = _abschnitt(befund, "aktivVorn")
    assert _folge(aktiv["puffer"]) == [
        ("Puffer", True),
        ("Wärmepumpe", False),
        ("Heizkreis", False),
    ]
    assert _folge(aktiv["keines"]) == [
        ("Puffer", False),
        ("Wärmepumpe", False),
        ("Heizkreis", False),
    ]
    assert aktiv["rasterKinder"] == 3


def test_aktivieren_steht_neben_dem_was_gilt(befund):
    """Lange Programme schieben die Taste sonst weit nach unten."""
    ort = _abschnitt(befund, "tastenOrt")
    assert ort["je"] == {"heizen": [1, 1], "zirkulation": [1, 1], "puffer": [1, 1], "": [0, 0]}


def test_nach_einem_reiterwechsel_zeigt_die_gruppe_wieder_das_laufende_programm(befund):
    """Die Programmwahl ist nur eine Ansicht; wer den Reiter verlässt, findet das laufende wieder."""
    wahl = _abschnitt(befund, "wahlZurueck")
    assert wahl["geklickt"][0] == "sensor.heizprogramm_2"
    assert wahl["zurueck"] == wahl["vorher"]


def test_das_ende_des_geltenden_werts_steht_in_jeder_sprache(befund):
    aktiv = _abschnitt(befund, "aktivVorn")
    assert aktiv["de"] == "Soll bis 22:00 Uhr"
    assert aktiv["de12"] == "Soll bis 22:00 Uhr"
    assert aktiv["en"].replace("\u202f", " ") == "Setpoint until 10:00 PM"
    assert aktiv["en24"] == "Setpoint until 22:00"
    assert aktiv["nl"] == "Instelwaarde tot 22:00"


def test_eine_zeile_nennt_ein_programm_ohne_passende_betriebswahl_nicht_aktiv(befund):
    """In Steuerung und Übersicht gilt dieselbe Regel wie im Reiter Zeitprogramme."""
    zeile = _abschnitt(befund, "alsZeile")
    assert zeile["aus"] == "Nicht aktiv"
    assert zeile["an"].endswith("bis 22:00 Uhr")
    assert zeile["ohneWahl"].endswith("bis 22:00 Uhr")


def test_getrennt_steht_je_gruppe_eine_karte_mit_eigenem_zustand(befund):
    getrennt = _abschnitt(befund, "getrennt")
    assert [(k["titel"], k["aktiv"], k["gruppen"]) for k in getrennt["anfang"]] == [
        ("Heizkreis · Heizen", True, ["heizen"]),
        ("Heizkreis · Zirkulation", True, ["zirkulation"]),
        ("Puffer", False, ["puffer"]),
        ("Wärmepumpe", False, [""]),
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
    assert set(getrennt["breiten"]) == {"1@340"}
    assert getrennt["englisch"][:2] == ["Heizkreis · Heating", "Heizkreis · Circulation"]


def test_die_warnung_ohne_ein_gilt_nur_fuer_die_gewaehlte_steuerung(befund):
    """Steht die Pumpe auf Temperatursteuerung, ist eine Zeitsteuerung ohne Ein keine Warnung wert."""
    ohne_ein = _abschnitt(befund, "ohneEin")
    assert ohne_ein == {"temperatur": 0, "zeit": 1}


def _grad(zahl: str) -> str:
    return f"{zahl}\xa0°C"


@pytest.mark.parametrize(
    ("fall", "erwartet"),
    [
        ("tags", [_grad("21"), "Soll bis 22:00 Uhr"]),
        ("abends", [_grad("16"), "Soll bis morgen 06:00 Uhr"]),
        ("wochenende", [_grad("21"), "Soll bis Sa 08:00 Uhr"]),
        ("ohneWechsel", [_grad("20"), "Soll, durchgehend"]),
        ("gleicheNachbarn", [_grad("21"), "Soll bis 22:00 Uhr"]),
        ("schalt", ["Ein", "bis 08:00 Uhr"]),
        ("schaltImmer", ["Aus", "durchgehend"]),
        ("tarif", ["Tarif 1", "bis 22:00 Uhr"]),
        ("leer", ["Kein Zeitprogramm", ""]),
    ],
)
def test_der_geltende_wert_nennt_sein_ende(befund, fall, erwartet):
    assert _abschnitt(befund, "geltend")[fall] == erwartet


def test_die_naechste_minute_laesst_den_offenen_editor_stehen(befund):
    """Wert und hervorgehobene Zeile rücken vor; Editor, Eingabe und Fokus bleiben."""
    minute = _abschnitt(befund, "minute")
    assert minute["vorher"] == [_grad("21"), ["06:00 – 22:00"]]
    assert minute["nachher"] == [_grad("16"), ["22:00 – 24:00"]]
    assert (minute["derselbe"], minute["eingabe"], minute["fokus"]) == (True, "19", True)


def test_gleiche_nachbarwerte_sind_nur_in_der_ansicht_eins(befund):
    """Der Editor zeigt und schreibt jeden Schaltpunkt der Steuerung, auch einen ohne Wirkung."""
    nachbarn = _abschnitt(befund, "nachbarn")
    assert nachbarn["zeiten"] == ["00:00 – 06:00", "06:00 – 22:00", "22:00 – 24:00"]
    assert nachbarn["punkteImEditor"] == ["21", "21", "16"]
    assert nachbarn["unveraendert"] == []
    ((block,),) = nachbarn["geschrieben"]
    assert block["switch_points"] == [
        {"time": "06:00", "value": 21},
        {"time": "12:00", "value": 21},
        {"time": "22:00", "value": 17},
    ]


def test_die_gespeicherte_darstellung_gilt_weiter(befund):
    stile = _abschnitt(befund, "stile")
    assert stile["tabelle"] == {"schmal": True, "werte": [], "liste": 3}
    assert stile["vorgabe"] == stile["tabelle"]
    assert stile["spur"] == {"schmal": False, "werte": ["16°", "21°", "16°"], "liste": 3}


def test_der_fokusrahmen_erscheint_erst_mit_der_tastatur(befund):
    assert _abschnitt(befund, "rahmen") == {"maus": True, "danach": False, "taste": False}


def test_das_warmwasserprogramm_gilt_nicht_bei_einer_sperrenden_wahl(befund):
    """Standby und Absenkbetrieb laden kein Warmwasser, die Programme und „WW-Betrieb“ schon."""
    assert _abschnitt(befund, "ww_gilt") == [False, False, True, True]


def test_die_laufzeit_der_zirkulationspumpe_steht_beim_programm(befund):
    """Ohne Freigabe der Serviceebene sind die Zeiten Sensoren und stehen nur als Wert da."""
    zeiten = _abschnitt(befund, "laufzeiten")
    assert zeiten["zu"]["text"] == "Pumpenlaufzeit5\u202fmin ein, 30\u202fmin aus"
    assert (zeiten["zu"]["offen"], zeiten["zu"]["verborgen"]) == ("false", True)
    assert zeiten["auf"] == {"offen": "true", "verborgen": False}
    assert zeiten["werte"] == ["5", "30"]
    assert zeiten["aufrufe"] == [
        {"dienst": "number.set_value", "angaben": {"entity_id": "number.aus", "value": 20}}
    ]
    assert zeiten["heizen"] == 0
    assert zeiten["lesend"] == ["5\u202fmin", "30\u202fmin"]
    assert zeiten["felder"] == 0
