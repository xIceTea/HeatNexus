"""Die Oberfläche einmal wirklich aufbauen, nicht nur laden.

**Der Anlass steht in `ordnung.js`.** Beim Schnitt der Panel-Datei in
ES-Module blieben zwei Zeitkonstanten ohne `export` zurück, während die
Oberfläche sie weiter benutzte. Laden ließ sich alles; erst beim Aufräumen
einer Rückmeldung flog ein `ReferenceError`, und „wird ausgeführt …" blieb am
Gerät für immer stehen. Ein Ladetest fängt so etwas nicht – nur ein Durchlauf.

Gefahren wird der Durchlauf in Node gegen eine schmale DOM-Attrappe
(`js/dom-attrappe.mjs`). Die Aufteilung kommt aus der echten Serverseite
(`panel/daten.py`), damit beide Seiten gegeneinander geprüft sind: Was Python
liefert, muss der Browser auch verarbeiten.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import unquote

import pytest

from .conftest import requires_ha

pytestmark = [
    requires_ha(),
    pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden"),
]

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
DURCHLAUF = Path(__file__).parent / "js" / "oberflaeche-durchlauf.mjs"


def _entitaet(entity_id: str, name: str, **rest):
    eintrag = {
        "entity_id": entity_id,
        "name": name,
        "kategorie": None,
        "bereich": entity_id.split(".")[0],
        "hat_wert": True,
        "wert": 21.5,
        "text": "21.5",
        "state_class": None,
    }
    eintrag.update(rest)
    return eintrag


def _teil(name: str, fct_type: int, entitaeten: list):
    return {
        "name": name,
        "id": f"geraet_{name}",
        "anlage_id": "steuerung",
        "fct_type": fct_type,
        "rang": 0,
        "symbol": "mdi:fire",
        "entitaeten": entitaeten,
    }


@pytest.fixture(scope="module")
def aufteilung() -> dict:
    """Eine Anlage mit allem, was die Oberfläche zeichnen kann."""
    from custom_components.heatnexus import panel as modul

    kessel = _teil(
        "PuroWIN",
        25,
        [
            _entitaet("sensor.kesseltemperatur_ist", "Kesseltemperatur Ist"),
            _entitaet("sensor.betriebsphase", "Betriebsphase"),
            _entitaet("sensor.kesselleistung", "Kesselleistung"),
            _entitaet("sensor.vorratsbehaelter", "Vorratsbehälter"),
            _entitaet("sensor.laufzeit_asche", "Laufzeit bis Ascheentleerung"),
            _entitaet("sensor.betriebsstunden", "Betriebsstunden", state_class="total_increasing"),
            _entitaet("button.serviceausbrand", "Serviceausbrand"),
            _entitaet("button.lagerraumbefuellung", "Lagerraumbefüllung anfordern"),
            _entitaet("select.gewaehlter_brennstoff", "Gewählter Brennstoff"),
            _entitaet("switch.kaminkehrer", "Kaminkehrer"),
            _entitaet("sensor.meldung_klartext", "Meldung Klartext", kategorie="diagnostic"),
        ],
    )
    # Die Karten Pflege und Brennstoff finden die Zeilen des Kessels über seine Kennung.
    kessel["kennung"] = "SN1-25-0"
    heizkreis = _teil(
        "UMLZ HEIZKREIS",
        14,
        [
            _entitaet("climate.umlz_heizkreis", "UMLZ HEIZKREIS"),
            _entitaet("sensor.aussentemperatur", "Außentemperatur"),
            _entitaet("sensor.raumtemperatur_ist", "Raumtemperatur Ist"),
            _entitaet("sensor.vorlauftemperatur_ist", "Vorlauftemperatur Ist"),
            _entitaet("sensor.warmwasser_ist", "Warmwasser Ist-Temperatur"),
            _entitaet("sensor.programm_1", "Programm 1", adresse="3/61"),
            _entitaet(
                "sensor.programm_2", "Programm 2", adresse="3/62", bezeichnung="Übergangszeit"
            ),
            _entitaet("sensor.ww_programm", "WW-Programm", adresse="5/61"),
            _entitaet(
                "select.betriebswahl",
                "Betriebswahl",
                adresse="3/50",
                optionen={0: "Standby", 1: "Programm 1", 2: "Programm 2", 3: "Programm 3"},
            ),
            _entitaet("number.behaglichkeitskorrektur", "Behaglichkeitskorrektur"),
            _entitaet("number.dauer", "Dauer"),
            _entitaet("number.temperatur", "Temperatur"),
            # Die Einschalthysterese steht als Zahlenfeld neben der Ladetaste –
            # der einzige Wert der Oberfläche, den man dort direkt verstellt.
            _entitaet("number.hysterese_ein", "Hysterese Ein", wert=5.0, text="5"),
            _entitaet("switch.ww_einmalladung", "WW Einmalladung"),
        ],
    )
    puffer = _teil(
        "B-PLMi PUFFER",
        16,
        [
            _entitaet("sensor.puffer_oben", "Puffer oben"),
            _entitaet("sensor.puffer_unten", "Puffer unten"),
            _entitaet("select.betriebswahl_puffer", "Betriebswahl"),
        ],
    )
    # Das Pumpen-/Relaismodul: Sein Leitwert ist die Wärmeanforderung, und die
    # gibt es an einer Anlage, die das Modul nur als Relais benutzt, nie.
    zsp = _teil(
        "ZSP-2",
        20,
        [
            _entitaet("sensor.analog_sollwert", "Analog-Sollwert", wert=0.0, text="0"),
            _entitaet("sensor.pumpendrehzahl", "Pumpendrehzahl"),
        ],
    )
    labelkarte = [
        {
            "id": "marke:solar",
            "titel": "Solarthermie",
            "zeilen": [
                {
                    "entity": "sensor.kollektor",
                    "titel": "Kollektor",
                    "symbol": "mdi:solar-power-variant",
                }
            ],
        }
    ]
    return {
        "anlagen": [
            modul.anlage_daten(
                {
                    "name": "Heizhaus",
                    "teile": [kessel, heizkreis, puffer, zsp],
                    "steuerung_entitaeten": [
                        _entitaet(
                            "sensor.stoerspeicher",
                            "Meldungen",
                            kategorie="diagnostic",
                            uebersetzung="stoerspeicher",
                        )
                    ],
                },
                None,
                labelkarte,
            )
        ],
        "uebersteuerung": {
            "eco": {"temperatur": 18, "dauer": 120},
            "comfort": {"temperatur": 22, "dauer": 180},
        },
        "aussentemperatur": "sensor.aussentemperatur",
    }


@pytest.fixture(scope="module")
def durchlauf(aufteilung, tmp_path_factory) -> dict:
    datei = tmp_path_factory.mktemp("oberflaeche") / "daten.json"
    datei.write_text(json.dumps(aufteilung), encoding="utf-8")
    ergebnis = subprocess.run(
        ["node", str(DURCHLAUF), str(PANEL_JS), str(datei)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert ergebnis.returncode == 0, (
        f"Die Oberfläche ist beim Aufbau gescheitert:\n{ergebnis.stderr[:2000]}"
    )
    return json.loads(ergebnis.stdout)


# ---------------------------------------------------------------------------
# Jeder Reiter muss sich aufbauen lassen
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "reiter", ["uebersicht", "steuerung", "wartung", "verlauf", "zeitprogramme"]
)
def test_jeder_reiter_baut_karten(durchlauf, reiter):
    """Ein leerer Reiter hieße: Die Aufteilung kommt im Browser nicht an."""
    assert durchlauf[reiter]["karten"] > 0, f"Reiter {reiter} bleibt leer"


def test_karten_haengen_am_zustand(durchlauf):
    """Ohne Bindungen stünden die Karten still, sobald sich ein Wert ändert."""
    assert durchlauf["uebersicht"]["bindungen"] > 0


def test_anordnen_gibt_jeder_karte_einen_griff(durchlauf):
    assert durchlauf["anordnen"]["griffe"] > 0


def test_beim_bearbeiten_steht_jeder_reiter_in_einem_rahmen(durchlauf):
    """Name, zwei Pfeile und Auge in einem Rahmen; am Rand ist der Pfeil nach außen gesperrt."""
    anordnen = durchlauf["anordnen"]
    assert anordnen["leisteBearbeiten"] is True
    assert all(anordnen["rahmen"]) and set(anordnen["inhalt"]) == {4}
    assert anordnen["gewaehlt"] == ["uebersicht"]
    assert anordnen["randGesperrt"] == [True, True, False]
    assert anordnen["trenner"] is True
    assert anordnen["fertig"] is True and anordnen["mehr"] is True


def test_ohne_waermeanforderung_steht_ein_strich(durchlauf):
    """Liegt keine Wärmeanforderung an, steht in der Zeile ein Strich.

    Bis 1.5.0-beta.9 verschwand die Zeile ganz und mit ihr das Anlagenteil aus
    der Liste; danach stand dort „keine Anforderung" – und direkt darunter
    noch einmal „Anforderung". Ein „0,0 °C" wiederum behauptete eine
    Anforderung mit null Grad.
    """
    assert durchlauf["uebersicht"]["ohneAnforderung"] > 0


def test_zeiten_und_werte_stehen_erst_aufgeklappt_in_einer_liste(durchlauf):
    """Der Balken trägt keine Zahlen; zugeklappt steht nur, was gerade gilt."""
    zeitprogramme = durchlauf["zeitprogramme"]
    assert zeitprogramme["listenzeilen"] == 0
    assert zeitprogramme["spurwerte"] == []
    assert durchlauf["heute"]["liste"] == [
        ["00:00 – 22:00", "21\xa0°C"],
        ["22:00 – 24:00", "16\xa0°C"],
    ]


def test_unter_dem_balken_fuer_heute_steht_eine_feste_achse(durchlauf):
    """Eine Achse je Gruppe; die schmalen Balken der anderen Tage tragen keine."""
    assert durchlauf["zeitprogramme"]["achsen"] == 2


def test_bearbeitet_wird_nur_ueber_die_tageszeile(durchlauf):
    """Eine zweite Taste „Öffnen“ neben der antippbaren Zeile führte zum selben Ziel."""
    assert durchlauf["zeitprogramme"]["oeffnenTasten"] == 0


def test_der_stift_aendert_nur_die_bezeichnung(durchlauf):
    stift = durchlauf["stift"]
    assert (stift["zugeklappt"], stift["vorStift"], stift["offen"]) == (0, False, True)
    assert stift["vorbelegt"] == "Übergangszeit"
    assert stift["gesendet"] == [["sensor.programm_2", "Herbst"]]
    assert stift["programmGeschrieben"] is False
    assert stift["zu"] is True


def test_eine_karte_je_anlagenteil_statt_je_programm(durchlauf):
    titel = durchlauf["zeitprogramme"]["titel"]
    assert not any(t.startswith("Programm") for t in titel), titel
    assert any("UMLZ" in t or "Heizkreis" in t.title() for t in titel), titel


def test_das_aufklappfeld_zeigt_das_geltende_programm_und_nennt_die_uebrigen(durchlauf):
    """Ein einzelnes Programm braucht keine Wahl; es gibt deshalb nur ein Feld."""
    assert durchlauf["zeitprogramme"]["programmwahlen"] == [
        {"gezeigt": "sensor.programm_1", "liste": ["Programm 1", "Programm 2 – Übergangszeit"]}
    ]


def test_je_gruppe_stehen_geltender_wert_und_sein_ende(durchlauf):
    """Montag 10:00: Beide Gruppen nennen ihren Sollwert und zeigen „jetzt“ im Balken."""
    zeilen = durchlauf["heute"]["zeilen"]
    assert [z["gruppe"] for z in zeilen] == ["heizen", "warmwasser"]
    assert [z["geltend"] for z in zeilen] == [[["21\xa0°C", "Soll bis 22:00 Uhr"]]] * 2
    assert all(z["jetztLinien"] == 1 for z in zeilen)


def test_ein_einzelnes_programm_steht_unter_dem_namen_seiner_gruppe(durchlauf):
    """Das Aufklappfeld gibt es erst ab zwei Programmen."""
    zeilen = durchlauf["heute"]["zeilen"]
    assert [(z["name"], z["wahlen"]) for z in zeilen] == [("Heizen", 1), ("Warmwasser", 0)]


def test_ein_tag_mit_einem_wert_nennt_ihn_statt_einer_spur(durchlauf):
    """Sa und So gelten durchgehend 18 °C; der leere Montag sagt, dass er kein Zeitprogramm hat."""
    heute = durchlauf["heute"]
    assert heute["ohneFenster"] == ["ganztags 18\xa0°C", "Kein Zeitprogramm"]
    assert heute["ohneFensterSpuren"] == 0


def test_im_balken_stehen_auf_wunsch_die_werte(durchlauf):
    """Wahl unter „Darstellung“; ein Tipp auf einen Abschnitt nennt Zeit und Wert."""
    in_der_spur = durchlauf["heute"]["inDerSpur"]
    assert in_der_spur["werte"] > 0, in_der_spur
    assert in_der_spur["tipps"] >= in_der_spur["werte"]


def test_die_spur_folgt_der_gewaehlten_farbskala(durchlauf):
    """Wahl unter „Darstellung“: Grau bis Orange, Wärmeskala, Blau bis Kupfer, Blau bis Rot, Akzentfarbe oder eigene Farben."""
    toene = durchlauf["heute"]["farbskala"]
    assert toene["glut"] and all("--hn-glut" in ton for ton in toene["glut"]), toene
    assert toene["kupfer"] and all("--hn-kupfer" in ton for ton in toene["kupfer"]), toene
    assert toene["waerme"] and all("--hn-waerme" in ton for ton in toene["waerme"]), toene
    assert toene["blaurot"] and all(
        any(f in ton for f in ("--hn-blau", "--hn-orange", "--hn-rot")) for ton in toene["blaurot"]
    ), toene
    assert toene["akzent"] and all("--hn-akzent" in ton for ton in toene["akzent"]), toene
    assert any("#123456" in ton for ton in toene["eigene"]), toene


def test_es_gibt_keine_heute_karte(durchlauf):
    """Die Lage steht in jeder Karte; eine eigene Karte „Heute“ wiederholte sie nur."""
    assert durchlauf["zeitprogramme"]["heuteKarten"] == 0


def test_die_liste_nennt_das_geltende_programm_sobald_ein_anderes_gezeigt_wird(durchlauf):
    """Steht das geltende im Feld, sagt es schon sein Wert; sonst nennt es die Liste in Worten."""
    heute = durchlauf["heute"]
    assert heute["wahl"][0]["liste"][0] == "Programm 1"
    assert heute["leer"]["wahl"][0] == "Programm 1 · aktiv"


def test_ein_leeres_programm_heisst_leer_und_laesst_sich_nicht_aktivieren(durchlauf):
    leer = durchlauf["heute"]["leer"]
    assert leer["wahl"][1].startswith("Programm 2") and leer["wahl"][1].endswith("· leer")
    assert leer["satz"] == ["Dieses Programm hat keine Schaltzeiten."]
    assert (leer["spuren"], leer["aktivieren"]) == (0, 0)


def test_die_reiterleiste_behaelt_ihre_position(durchlauf):
    """Ein sichtbarer Reiter wird nur hervorgehoben; die Leiste springt nicht."""
    imbild = durchlauf["reiterImBild"]
    assert imbild["gewaehlt"] == "zeitprogramme"
    assert imbild["sichtbar"] == 200


def test_ein_verdeckter_reiter_rueckt_gerade_so_weit_nach(durchlauf):
    """Rechts verdeckt: um 720 - 375 nach rechts; links verdeckt: um 50 zurück."""
    imbild = durchlauf["reiterImBild"]
    assert imbild["rechtsVerdeckt"] == 345
    assert imbild["linksVerdeckt"] == 250


def test_ein_tipp_auf_den_gewaehlten_reiter_springt_nach_oben(durchlauf):
    """Gescrollt rollt die Seite an den Anfang; oben lädt der Tipp den Reiter wie bisher neu."""
    nach_oben = durchlauf["reiterNachOben"]
    assert nach_oben["gescrollt"] == {"rollen": [0], "neu": False}
    assert nach_oben["oben"] == {"rollen": 1, "neu": True}


def test_das_zirkulationsprogramm_der_anderen_art_bleibt_klein_sichtbar(durchlauf):
    """Steht die Pumpe auf Temperatursteuerung, gilt 5/64; 5/65 lässt sich daneben aktivieren."""
    zirkulation = durchlauf["zirkulation"]
    assert zirkulation["sichtbar"] == ["sensor.zirk_zeit", "sensor.zirk_temp"]


def test_unter_alle_stehen_nur_die_karten_der_anlagen(durchlauf):
    alle = durchlauf["heute"]["alle"]
    assert alle["karten"] == 0
    assert alle["programmKarten"] >= 2


def test_der_zeitprogramm_dialog_zeigt_erst_die_spannen(durchlauf):
    """Wie im Bediengerät: „06:00 – 19:00", nicht zwei Startpunkte.

    Wer wissen will, wann geheizt wird, soll die Spanne lesen und nicht zwei
    Zeilen im Kopf zusammenrechnen.
    """
    lesen = durchlauf["zeitprogrammDialog"]["lesen"]
    assert lesen["spannen"], "Die Leseansicht zeigt keine Spannen"
    assert all(" – " in text for text in lesen["spannen"]), lesen["spannen"]
    assert lesen["editoren"] == 0, "Der Editor steht schon vor dem Bearbeiten da"
    assert lesen["tasten"] == ["Schließen", "Bearbeiten"]


def test_erst_bearbeiten_holt_die_startpunkte(durchlauf):
    """Eingestellt wird der Startpunkt – ein Punkt gilt, bis der nächste kommt.

    Ohne diese Überschrift liest man die Zeilen wie die Spannen der
    Leseansicht und verstellt die falsche Zeit.
    """
    bearbeiten = durchlauf["zeitprogrammDialog"]["bearbeiten"]
    assert bearbeiten["editoren"] == 1
    assert bearbeiten["spannen"] == 0, "Spannen und Startpunkte stehen gemischt da"
    assert bearbeiten["startpunkte"], "Die Punktetabelle sagt nicht, was sie einstellt"
    assert set(bearbeiten["startpunkte"]) == {"Startpunkt"}
    # Und die Leiste sagt, dass jetzt etwas zu übernehmen ist.
    assert bearbeiten["tasten"] == ["Verwerfen", "Übernehmen"]


def test_das_zahlenfeld_steht_zwischen_minus_und_plus(durchlauf):
    """Dieselbe Anordnung wie am Sollwert; die Pfeile des Browsers sind abgeschaltet."""
    tasten = durchlauf["steuerung"]["zahlTasten"]
    assert tasten and all(teile == ["−", "zahl-wert", "+"] for teile in tasten)


def test_die_ladeschwelle_heisst_nach_dem_was_sie_tut(durchlauf):
    """„Nachladen ab" las sich wie eine Temperatur; gemeint ist der Abstand."""
    assert "Freigabe ab Abweichung" in durchlauf["steuerung"]["zahlFelder"]


# ---------------------------------------------------------------------------
# Bedienen: übertragen, bestätigen, aufräumen
# ---------------------------------------------------------------------------
def test_der_dienst_wird_wirklich_gerufen(durchlauf):
    assert "climate.set_temperature" in durchlauf["bedienen"]["dienste"]


def test_die_rueckmeldung_durchlaeuft_ihre_drei_stufen(durchlauf):
    """Und räumt am Ende auf.

    Der letzte Schritt ist der, der am Gerät gefehlt hat: Ohne ihn bleibt
    „übernommen ✓" stehen, und die Karte zeigt nie wieder ihren Zustand.
    """
    bedienen = durchlauf["bedienen"]
    assert bedienen["waehrend"] == "wird ausgeführt …"
    assert bedienen["bestaetigt"] == "übernommen ✓"
    assert bedienen["aufgeraeumt"] == ""


def test_ein_gemeldeter_wert_ausserhalb_der_liste_steht_im_feld(durchlauf):
    """Der Wert der Steuerung steht gesperrt an erster Stelle, ohne Wert der Strich."""
    gemeldet = durchlauf["gemeldet"]
    assert gemeldet["klartext"] == {
        "erste": "Gemeldet: Standby (nicht in der Liste)",
        "gesperrt": True,
        "gewaehlt": True,
        "optionen": 3,
        "fragezeichen": True,
    }
    assert gemeldet["zahl"]["erste"] == "Gemeldet: 7 (nicht in der Liste)"
    assert gemeldet["ohne"] == {
        "erste": "–",
        "gesperrt": True,
        "gewaehlt": True,
        "optionen": 3,
        "fragezeichen": False,
    }


def test_das_fragezeichen_erklaert_den_gemeldeten_wert(durchlauf):
    assert (
        durchlauf["gemeldet"]["erklaert"]
        == ["Die Steuerung meldet einen Wert, den diese Liste nicht anbietet."] * 2
    )


def test_nach_der_betriebswahl_werden_die_verwandten_werte_gelesen(durchlauf):
    """Die Anlage setzt mit der Betriebswahl auch den Sollwert neu.

    Ohne Nachfassen stünde er bis zum nächsten Abruf auf dem alten Stand.
    """
    aufrufe = durchlauf["betriebswahl"]["aufrufe"]
    assert aufrufe and aufrufe[0]["dienst"] == "select.select_option"
    nachgefasst = [a for a in aufrufe if a["dienst"] == "homeassistant.update_entity"]
    assert nachgefasst, "Nach der Auswahl wird nichts nachgelesen"
    assert "climate.heizkreis" in nachgefasst[0]["entitaeten"]


def test_nur_das_aktive_zeitprogramm_nennt_seinen_wert_gross(durchlauf):
    """Gleich aussehende Programme sagen sonst nicht, welches gerade gilt."""
    aktiv = durchlauf["zeitprogramme"]["aktiveProgramme"]
    # Betriebswahl „Programm 1": das Heizprogramm gilt, Warmwasser gilt immer
    # außer auf Standby, Programm 2 gilt nicht.
    assert aktiv == ["sensor.programm_1", "sensor.ww_programm"], aktiv


def test_ausserhalb_der_zeitprogramme_hebt_sich_keine_karte_ab(durchlauf):
    """Die Hervorhebung gilt dem Programm, nicht jeder Karte mit einem Hinweis."""
    assert durchlauf["uebersicht"]["aktiveKarten"] == []


def test_das_nachfassen_reicht_ueber_eine_minute(durchlauf):
    """Die Steuerung rechnet den Sollwert auch mal erst nach über zwölf Sekunden."""
    assert durchlauf["betriebswahl"]["geplant"] >= 7


def test_das_nachfassen_endet_sobald_der_wert_nachgezogen_ist(durchlauf):
    """Sonst kostete jede Bedienung acht Runden Anfragen an die Anlage."""
    nachgefasst = [
        a
        for a in durchlauf["betriebswahl"]["aufrufe"]
        if a["dienst"] == "homeassistant.update_entity"
    ]
    assert len(nachgefasst) == 1


def test_nach_der_betriebswahl_laedt_der_sollwert(durchlauf):
    """Der alte Sollwert stünde sonst neben „übernommen ✓", bis die Steuerung nachrechnet."""
    sollwert = durchlauf["betriebswahl"]["sollwert"]
    assert sollwert["wartet"] == "lädt …"
    assert sollwert["nachgezogen"] == "21,5\u202f°C"
    assert sollwert["danach"] == "20,0\u202f°C"


def test_der_sollwert_im_regler_oeffnet_den_heizkreis(durchlauf):
    """Ohne Raumfühler ist der Sollwert die einzige große Zahl der Karte."""
    assert durchlauf["betriebswahl"]["sollwertOeffnet"] == ["climate.heizkreis"]


def test_eine_abgelehnte_betriebswahl_laesst_den_sollwert_stehen(durchlauf):
    """Nach einer Ablehnung kommt kein neuer Sollwert, auf den zu warten wäre."""
    assert durchlauf["betriebswahl"]["sollwert"]["abgelehnt"] == "20,0\u202f°C"


def test_die_eigene_auswahl_beendet_das_nachfassen_nicht(durchlauf):
    """Ihre Anzeige kann nach dem Aufruf eintreffen; der Sollwert steht dann noch."""
    assert durchlauf["betriebswahl"]["spaeteAnzeige"] > 1


# ---------------------------------------------------------------------------
# Farbsatz des Schaubilds
# ---------------------------------------------------------------------------
def test_das_schaubild_folgt_dem_erscheinungsbild(durchlauf, aufteilung):
    """Hell und Dunkel kommen beide mit, gewählt wird im Browser.

    Serverseitig ist beim Zeichnen nicht bekannt, welches Erscheinungsbild
    gilt, und beim Umschalten berechnet niemand die Aufteilung neu – deshalb
    hängt die Auswahl an einer Bindung und nicht am Aufbau.
    """
    anlage = aufteilung["anlagen"][0]
    schaubild = durchlauf["schaubild"]
    assert schaubild["dunkel"] != schaubild["hell"]
    # Ein Wert, den der helle Satz wirklich austauscht. Vor- und Rücklauf
    # stehen in jedem Satz gleich und taugen dafür nicht.
    tabelle = anlage["schema_farben"]["heatnexus_hell"]
    dunkler_wert = next(alt for alt, neu in tabelle.items() if alt != neu)
    assert unquote(schaubild["dunkel"]).count(dunkler_wert) > 0
    assert unquote(schaubild["hell"]).count(dunkler_wert) == 0


def test_die_werkzeuge_liegen_hinter_einem_knopf(durchlauf):
    """Einzelne Symbole wachsen mit jedem Werkzeug in die Kopfzeile hinein."""
    assert durchlauf["werkzeugmenueDa"] is True
    assert durchlauf["werkzeugeZu"] is True
    assert durchlauf["werkzeugeOffen"] is True
    assert durchlauf["werkzeuge"] == ["Anordnung", "Darstellung", "Einstellungen"]
    assert durchlauf["werkzeugeNachKlickZu"] is True


def test_die_dashboard_vorlage_steht_zum_kopieren_bereit(durchlauf):
    """Das mitgelieferte Dashboard ist nicht zu bearbeiten – sein Text schon."""
    assert durchlauf["yamlImFenster"] is True


def test_die_dashboard_vorlage_nennt_die_feste_adresse(durchlauf):
    """Links und Zurück-Pfeile der Kopie führen weiter ins mitgelieferte Dashboard."""
    assert "/heatnexus/" in durchlauf["yamlHinweis"]


def test_ohne_administratorrechte_keine_einstellungen_im_menue(durchlauf):
    """Der Server lehnt Lesen und Speichern der Einstellungen ohne diese Rechte ab."""
    assert durchlauf["werkzeugeOhneRecht"] == ["Anordnung", "Darstellung"]


def test_ein_misslungenes_speichern_wird_gemeldet(durchlauf):
    """Sonst bleibt der Fehlschlag in der Entwicklerkonsole stehen."""
    assert durchlauf["meldungBeimSpeichern"] == ["Die Darstellung konnte nicht gespeichert werden."]


def test_der_farbsatz_faerbt_auch_die_oberflaeche(durchlauf):
    """Nicht nur das Bild: Die Karten, Reiter und Linien folgen mit.

    Gesetzt werden die Variablen am Wirtselement; „Automatisch" räumt sie ab
    und überlässt das Feld wieder Home Assistant.
    """
    assert durchlauf["palette"]["terrakotta"] == "#d98e46"
    assert durchlauf["palette"]["auto"] == ""


def test_der_farbsatz_steht_vor_den_einstellungen_bereit(durchlauf):
    """Sonst zeigt der erste Aufbau den Standardanstrich und springt dann um."""
    assert durchlauf["gemerkt"]["gesetzt"] == "petrol"
    assert durchlauf["gemerkt"]["beimAufbau"] == "petrol"


def test_die_kopfzeile_folgt_der_gewaehlten_darstellung(durchlauf):
    """Standard und Farbig zeigen den Hersteller darunter, die schlichten Stile nicht; die Wahl wird gemerkt."""
    kopf = durchlauf["kopf"]
    assert kopf["vorher"] == {"klasse": "markenblock", "unterzeile": True}
    assert kopf["schlicht"] == {"klasse": "markenblock kurz", "unterzeile": False}
    assert kopf["farbig"] == {"klasse": "markenblock farbig", "unterzeile": True}
    assert kopf["kurz"] == {"klasse": "markenblock farbig kurz", "unterzeile": False}
    assert kopf["beimAufbau"] == "farbig_schlicht"


def test_das_zeichen_oeffnet_die_seitenleiste_oder_eine_taste_davor(durchlauf):
    """Ohne Wahl ist das Zeichen die Menütaste; mit „Eigene Menütaste“ steht eine Taste davor."""
    menue = durchlauf["menue"]
    assert menue["zeichen"] == ["menue-taste zeichen-taste", "menue-taste"]
    assert menue["mitTaste"] == ["menue-taste seitenleiste-taste", "menue-taste"]
    assert menue["gesendet"] == ["hass-toggle-menu", "hass-toggle-menu"]


def test_das_fenster_darstellung_zeigt_und_setzt_die_wahl(durchlauf):
    """Ein Klick zeigt die Wahl als Vorschau: „Übernehmen“ speichert sie, „Verwerfen“ stellt die alte zurück."""
    darstellung = durchlauf["darstellung"]
    assert darstellung["kacheln"] == [6, 3, 4, 2, 2, 3, 3, 3, 2, 2, 2, 2, 2, 2, 2, 6]
    assert darstellung["anfangs"][1:] == [
        ["dunkel"],
        ["standard"],
        ["zeichen"],
        ["umbrechen"],
        ["mittel"],
        ["automatisch"],
        ["mittel"],
        ["zwei"],
        ["status"],
        ["immer"],
        ["an"],
        ["neutral"],
        ["tabelle"],
        ["zusammen"],
        ["glut"],
    ]
    assert darstellung["nachKlick"][1:] == [
        ["dunkel"],
        ["farbig"],
        ["zeichen"],
        ["umbrechen"],
        ["mittel"],
        ["automatisch"],
        ["mittel"],
        ["zwei"],
        ["status"],
        ["immer"],
        ["an"],
        ["neutral"],
        ["tabelle"],
        ["zusammen"],
        ["glut"],
    ]
    assert darstellung["kopfNachKlick"] == "farbig"
    assert darstellung["leisteNachKlick"] == {"text": "Verwerfen", "rot": True, "uebernehmen": True}
    assert darstellung["kopfNachUebernehmen"] == "farbig"
    assert darstellung["leisteAnfangs"] == {"text": "Schließen"}
    assert darstellung["kopfInDerVorschau"] == "schlicht"
    assert darstellung["kopfNachVerwerfen"] == "farbig"
    assert darstellung["zu"] is True


def test_alle_getrennt_zeigt_jede_anlage_fuer_sich(durchlauf):
    assert durchlauf["alleZusammen"]["getrennt"] == {"raster": 2, "marken": 0}


def test_alle_zusammen_verschmilzt_gleiche_karten_zu_einer(durchlauf):
    """Ein Raster ohne Trenner; gleiche Karten stehen in einem Rahmen, ein Abschnitt je Anlage."""
    zusammen = durchlauf["alleZusammen"]["zusammen"]
    assert zusammen["raster"] == 1
    assert zusammen["trenner"] == 0
    karten = zusammen["karten"]
    feste = [
        "Anlagenübersicht",
        "Systemstatus",
        "Heizkreise und Warmwasser",
        "Schnellzugriff",
        "Meldungen",
    ]
    for titel in feste:
        treffer = [k for k in karten if k["titel"] == titel]
        assert len(treffer) == 1, titel
        assert treffer[0]["verschmolzen"] is True
        assert treffer[0]["anlagen"] == ["Anlage A", "Anlage B"]


def test_alle_zusammen_bettet_klappkarten_je_anlage_ein(durchlauf):
    """Der Verlauf bleibt je Anlage aufklappbar, auch im gemeinsamen Rahmen."""
    karten = durchlauf["alleZusammen"]["zusammen"]["karten"]
    verlauf = [k for k in karten if k["titel"].startswith("Verlauf")]
    assert len(verlauf) == 1
    assert verlauf[0]["klappen"] == 2


def test_jeder_zusammenfassende_reiter_nennt_an_jeder_karte_die_anlage(durchlauf):
    """Neue Karten brauchen keine Vorbereitung: Name und Verschmelzen kommen aus der Kartenliste."""
    for reiter, stand in durchlauf["alleZusammen"]["jeReiter"].items():
        assert stand["ohneAnlage"] == [], reiter


def test_im_anordnen_schiebt_der_pfeil_die_ganze_karte(durchlauf):
    anordnen = durchlauf["alleZusammen"]["anordnen"]
    assert anordnen["linksGesperrt"] is True
    assert anordnen["rechtsGesperrt"] is False
    assert anordnen["nachSchritt"][1] == "alle|schaubild"


def test_alle_zusammen_verschiebt_die_verschmolzene_karte(durchlauf):
    gespeichert = durchlauf["alleZusammen"]["gespeichert"]
    assert gespeichert[0]["titel"] == "Meldungen"
    assert gespeichert[0]["anlagen"] == ["Anlage A", "Anlage B"]


def test_alle_zusammen_gilt_auch_in_der_steuerung(durchlauf):
    """Auch hier ein Raster, und jede Karte nennt ihre Anlagen."""
    karten = durchlauf["alleZusammen"]["steuerung"]
    assert {a for k in karten for a in k["anlagen"]} == {"Anlage A", "Anlage B"}
    assert all(k["anlagen"] for k in karten)


def test_hilfe_unter_alle_nennt_jede_erklaerung_einmal(durchlauf):
    hilfe = durchlauf["alleZusammen"]["hilfe"]
    assert hilfe["raster"] == 1
    assert sorted(hilfe["eintraege"]) == ["Heizgrenze", "Kessel", "Puffer, Pufferspeicher"]


def test_die_hilfe_steht_zugeklappt(durchlauf):
    """Die Liste zeigt nur Überschriften; ein Tipp klappt den Text auf."""
    assert durchlauf["alleZusammen"]["hilfe"]["offen"] == 0


def test_schliessen_im_menue_der_anordnung_schliesst_das_fenster(durchlauf):
    """Die Taste muss die Schließfunktion des geöffneten Fensters aufrufen."""
    assert durchlauf["anordnenMenue"] == {"offen": 1, "danach": 0}


def test_der_abzug_der_anmeldung_ueberschreibt_nichts_frisches(durchlauf):
    """Nach einem Verbindungsabriss käme sonst der Stand der Einrichtung zurück."""
    assert durchlauf["wiederverbunden"]["name"] == "frisch"


def test_die_eigene_wahl_schlaegt_das_erscheinungsbild(durchlauf, aufteilung):
    """Wer einen Farbsatz wählt, bekommt ihn – auch gegen das helle Thema."""
    anlage = aufteilung["anlagen"][0]
    schaubild = durchlauf["schaubild"]
    # Trotz hellem Erscheinungsbild: der gewählte Satz gilt.
    assert schaubild["terrakotta"] not in (schaubild["hell"], schaubild["dunkel"])
    assert schaubild["wahlDunkel"] == schaubild["dunkel"]
    terrakotta = anlage["schema_farben"]["terrakotta_dunkel"]
    assert unquote(schaubild["terrakotta"]).count(next(iter(terrakotta.values()))) > 0


# ---------------------------------------------------------------------------
# Warmwasserladung abbrechen
#
# Der Fehler, den es hier zu halten gilt: Bis 1.5.0 hing der Abbruchzweig
# zusätzlich an der Betriebswahl und ihrem Rückkehrmuster. Fehlte eines von
# beiden, fiel der Druck durch bis zum Auslöser und startete die Ladung noch
# einmal. Am Gerät sah das aus, als passierte gar nichts – „lädt gerade" stand
# sofort wieder da, ohne Meldung.
# ---------------------------------------------------------------------------
ABBRUCH = Path(__file__).parent / "js" / "ladung-abbrechen.mjs"


@pytest.fixture(scope="module")
def abbruch() -> dict:
    """Den Tastendruck in Node fahren – ohne Browser, ohne Anlage."""
    lauf = subprocess.run(
        ["node", str(ABBRUCH), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    # Eine Warnung auf der Fehlerausgabe wäre hier ein Produktfehler: Der
    # Durchlauf meldet dort, wenn eine Bestätigung nicht prüfbar war.
    assert not lauf.stderr.strip(), lauf.stderr
    return json.loads(lauf.stdout)


def test_eine_laufende_ladung_wird_beendet_statt_neu_gestartet(abbruch):
    """Derselbe Druck, entgegengesetzte Wirkung – daran hing der Fehler."""
    assert "laufende Ladung: zurück auf den Zustand von vorher" in abbruch["faelle"]


def test_ohne_rueckkehrpunkt_bleibt_der_ausloeser_nicht_stehen(abbruch):
    """Kein zweiter Start – aber auch kein stummes Nichts.

    Ein stummer Neustart ist das Schlimmste: Er sieht aus wie eine kaputte
    Oberfläche und heizt trotzdem weiter. Gar nichts zu tun war die zweite
    Stufe desselben Fehlers.
    """
    assert "ohne Betriebswahl: Auslöser zurück, kein zweiter Start" in abbruch["faelle"]
    assert "Betriebswahl ohne Zustand: nur der Auslöser, kein zweiter Start" in abbruch["faelle"]


def test_eine_vorgabe_auf_zeit_verdeckt_die_ladung_nicht(abbruch):
    """Die Betriebsart zeigt „Eco / Comfort“; die Freigabe belegt die Ladung."""
    assert "Freigabe auf Ja bei Eco / Comfort: Taste bricht ab" in abbruch["faelle"]
    assert "nachlaufende Pumpe ohne Freigabe: keine Ladung" in abbruch["faelle"]


def test_eine_auswahl_nein_ja_startet_und_beendet_die_ladung(abbruch):
    assert "Auswahl Nein/Ja: Ja startet, Nein beendet" in abbruch["faelle"]


def test_der_grund_einer_ablehnung_ist_uebersetzt(abbruch):
    assert "Ablehnung: Grund übersetzt" in abbruch["faelle"]


def test_ohne_laufende_ladung_loest_die_taste_aus(abbruch):
    """Die Gegenprobe – sonst ließe sich gar nicht mehr laden."""
    assert "ruhende Anlage: Ladung wird ausgelöst" in abbruch["faelle"]


def test_der_zweite_druck_raet_kein_programm(abbruch):
    """Der zweite gemeldete Fehler – und der gefährlichere.

    Nach dem ersten Abbruch ist der gemerkte Zustand verbraucht, die Ladung
    aber bis zum nächsten Abruf noch als laufend gemeldet. Wer dann noch
    einmal drückt, bekam die Anlage kommentarlos auf „Heizprogramm 1"
    gestellt – ein Programm, das nie jemand gewählt hatte.
    """
    assert "zweiter Druck: kein geratenes Programm" in abbruch["faelle"]


def test_der_erste_druck_wirkt_auch_ohne_gemerkten_zustand(abbruch):
    """Der gemeldete Fehler „geht erst beim zweiten Klick".

    Ist der Zustand von vor der Ladung unbekannt – Seite neu geladen oder am
    Gerät gestartet –, schrieb der Abbruch die Betriebswahl auf den Wert, der
    dort schon stand. Ein Schreibvorgang ohne Wirkung: Die Ladung lief weiter,
    „wird ausgeführt …" blieb daneben stehen.
    """
    assert "unbekannter Rückkehrpunkt: Auslöser zurückgenommen" in abbruch["faelle"]


def test_der_druck_wirkt_sofort_und_sperrt_die_taste(abbruch):
    """Die Anlage wird alle 30 s abgefragt – so lange sah es aus wie nichts.

    Bis dahin stand unverändert „läuft" und dieselbe Beschriftung da. Also
    drückte man noch einmal, und der zweite Druck traf auf den alten Zustand.
    """
    assert "Druck wirkt sofort, zweiter Druck ist gesperrt" in abbruch["faelle"]


def test_die_bestaetigung_gibt_die_taste_wieder_frei(abbruch):
    """Sonst bliebe sie nach jeder Bedienung eine dreiviertel Minute tot."""
    assert "bestaetigte Bedienung gibt die Taste sofort wieder frei" in abbruch["faelle"]


def test_die_nachlaufende_ladepumpe_ist_keine_ladung(abbruch):
    """`5/5` „Modus Ladepumpennachlauf" – die Pumpe dreht nach dem Auftrag weiter.

    Stand sie vor der Betriebsart, meldete die Taste nach einem Abbruch wieder
    „läuft" und bot ein zweites Mal Abbrechen an – für eine Ladung, die es
    nicht mehr gab. Genau so war es gemeldet.
    """
    assert "nachlaufende Pumpe gilt nicht als laufende Ladung" in abbruch["faelle"]


def test_ohne_betriebsart_entscheidet_der_ausloeser(abbruch):
    """Ohne Betriebsart meldet ein Schalter die Einmalladung; die Pumpe zählt nur bei einer Taste."""
    assert "Schalter aus, Pumpe an: keine Einmalladung" in abbruch["faelle"]
    assert "Taste ohne Zustand: die Pumpe bleibt der Beleg" in abbruch["faelle"]
    assert "Auswahl ohne Betriebsart: die Pumpe bleibt der Beleg" in abbruch["faelle"]


def test_eine_ladung_nach_programm_ist_keine_einmalladung(abbruch):
    """Während einer Ladung nach Programm bleibt die Einmalladung startbar."""
    assert "Ladung nach Programm: Einmalladung bleibt startbar" in abbruch["faelle"]


def test_die_labelkarte_steht_in_der_uebersicht(durchlauf):
    """Sie hängt an der Anlage; global geführt erschiene sie an jeder."""
    assert "Solarthermie" in durchlauf["uebersicht"]["titel"]


# Der Rückfragedialog mit mehreren Zahlenfeldern: Leistung und Laufzeit gelten
# beide für die ganze Abgasmessung.
DIALOG = Path(__file__).parent / "js" / "kaminkehrer-dialog.mjs"


@pytest.fixture(scope="module")
def dialog() -> dict:
    """Den Dialog in Node fahren – ohne Browser, ohne Anlage."""
    lauf = subprocess.run(
        ["node", str(DIALOG), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_beide_werte_werden_vor_dem_ausloesen_geschrieben(dialog):
    """Ein Feld allein hieße: messen mit einer Vorgabe, die nicht gilt."""
    assert "zwei Felder: beide Werte geschrieben, dann ausgelöst" in dialog["faelle"]


def test_die_ruhende_befuellung_nennt_ihren_letzten_beginn(dialog):
    assert "letzte Befüllung" in dialog["faelle"]


def test_ein_leeres_feld_schreibt_keine_null(dialog):
    assert "leeres Feld: nichts geschrieben, Fenster offen" in dialog["faelle"]


def test_rot_bestaetigt_nur_verlust_oder_stillstand(dialog):
    assert "Farbe der Bestätigung: rot nur bei Verlust oder Stillstand" in dialog["faelle"]


def test_ein_abgebrochener_dialog_schreibt_nichts(dialog):
    assert "Abbruch: kein Schreibvorgang" in dialog["faelle"]


def test_ohne_schreibbare_laufzeit_bleibt_ein_feld(dialog):
    """Meldet die Anlage Schreibschutz, fehlt das zweite Feld."""
    assert "ohne Laufzeit: nur die Leistung" in dialog["faelle"]


def test_ein_laufender_kaminkehrer_endet_ueber_die_gegentaste(dialog):
    """Die Kachel liest den Zustand aus der Betriebswahl und drückt zum Beenden die zweite Taste."""
    assert "läuft: Beenden drückt die Gegentaste" in dialog["faelle"]


# Service- und Werksebene auf Zeit: Die WebSocket-Befehle beantwortet eine Attrappe.
EBENE = Path(__file__).parent / "js" / "ebene-auf-zeit.mjs"


@pytest.fixture(scope="module")
def ebene(aufteilung, tmp_path_factory) -> dict:
    """Einstieg, Sitzung und Schreiben in Node fahren – ohne Browser, ohne Anlage."""
    datei = tmp_path_factory.mktemp("ebene") / "daten.json"
    datei.write_text(json.dumps(aufteilung), encoding="utf-8")
    lauf = subprocess.run(
        ["node", str(EBENE), str(PANEL_JS), str(datei)],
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
        "Wartung: Karte mit Gerät, Reiter mit langem Druck",
        "ohne Administrator: Info und Betreiber stellbar, kein langer Druck",
        "Neu lesen: gezeigter Bereich, Sperre, auch ohne Administrator",
        "Service und Werk: Warnung vor dem Wechsel, Abbruch bleibt",
        "Aufnehmen: Kosten, Vormerkung an der Taste, Zahl beim Schließen",
        "Öffnen: Befehl mit Gerät, Reiter Service, Werte gelesen",
        "Lesen: nur im Reiter Service, sonst Restzeit am Reiter",
        "Schreiben: Rückfrage, Befehl mit Zahl, Meldung und neuer Wert",
        "Ablehnung: Grund, Status und geltender Wert",
        "Zähler: Grund der Abweisung mit neuem Wert und Stand",
        "unbestätigt: geschrieben, noch nicht bestätigt, kein Fehler",
        "unbestätigt: die Zeile zeigt den gelesenen Wert als nicht bestätigt",
        "Auswahl: Liste, Zahl geschrieben, Text gemeldet",
        "Bereich: außerhalb keine Rückfrage, kein Schreiben",
        "Schließen: Befehl an den Server, zurück in die Wartung",
        "abgelaufen: Reiter weg, Sitzung zu",
        "Fristen: Rest ab Empfang, Ablauf schließt",
        "Abbau: Sitzung geschlossen",
        "langer Druck: Rückfrage, Loslassen lässt sie stehen",
        "kurzer Druck: keine Rückfrage, kein Ring, Reiter wechselt",
        "abgebrochener langer Druck (Loslassen nach 1,5 s): Reiter bleibt",
        "abgebrochener langer Druck (Wegziehen): Reiter bleibt",
        "Verschieben beim Halten: keine Rückfrage",
        "Neuaufbau beim Halten: keine Rückfrage",
        "langer Druck auf anderem Reiter: Loslassen wechselt nicht",
        "verborgene Seite: kein Lesen",
        "Takte: Neuaufbau liest nicht, Wechsel in den Reiter liest nach",
        "Abbruch beim Öffnen: Sitzung wieder geschlossen",
        "Abbruch bei offener Sitzung: Sitzung bleibt",
        "Verlängern: Antwort einer alten Sitzung lässt die neue offen",
        "Lesefehler: Text in der Sprache der Anlage",
        "Menüliste: Pfeil hoch und runter",
        "nur lesbar: Grund an der Zeile, gemeinsamer Grund einmal",
        "Auswahl außerhalb der Liste: Hinweis, keine Rückfrage",
        "Wert außerhalb des Bereichs: Hinweis in der Eingabe",
        "Lesen: ohne Änderung bleibt die Karte, neue Werte an Ort und Stelle",
        "Eingabe: Bereich und Schritt vom Server",
        "Rundung: Schritte ab dem Minimum wie am Server",
        "erstes Lesen: Gerüst sofort, Fortschritt, Takt von einer Sekunde",
        "Verbindung weg: eigener Text, nächste Antwort nimmt ihn weg",
        "Zeitgrenze: Text in der Ansicht",
        "Gerätewechsel: alte Sitzung zu, Ebene und Bereich bleiben",
        "Gerätewechsel: Markierung erst nach gelungenem Wechsel",
        "ein Gerät: keine Wahl in der Ansicht",
    ],
)
def test_service_und_werksebene_im_panel(ebene, fall):
    """Das Panel öffnet die Ebene nur auf Zeit und liest nur, solange ihre Ansicht offen ist."""
    assert fall in ebene["faelle"]


# Karte „Abruf“ im Reiter „Wartung“: Die Lage vom Server steht als Attrappe in den Daten.
ABRUF = Path(__file__).parent / "js" / "abruf-wartung.mjs"


@pytest.fixture(scope="module")
def abruf(aufteilung, tmp_path_factory) -> dict:
    """Die Karte in jedem Zustand in Node zeichnen – ohne Browser, ohne Anlage."""
    datei = tmp_path_factory.mktemp("abruf") / "daten.json"
    datei.write_text(json.dumps(aufteilung), encoding="utf-8")
    lauf = subprocess.run(
        ["node", str(ABRUF), str(PANEL_JS), str(datei), str(WOERTERBUCH)],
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
        "Schongang am Touch: Laufzeit, Abstände, Zähler, Datum, Tabelle",
        "Standard ohne Touch: kein Protokoll, Abstände in Minuten",
        "Menüansicht: Öffnungen heute am Touch und an anderen Steuerungen",
        "Modbus TCP: Zahl der Werte, Ausfall, Hinweis je Grund, sonst keine Zeile",
        "Hinweis erreicht: Abzeichen, Meldung mit Weg, Punkt am Reiter",
        "dringend: Abzeichen, Meldung, Balken voll",
        "Standard am Touch: Meldung nennt den Schongang",
        "Ändern: führt zum Bereich „Abruf“ der Steuerung",
        "Zum Hinweis: Weg zu den Reparaturen ohne Neuladen",
        "ohne Administrator: Meldung ohne Wege",
        "ohne Lage: keine Karte",
        "Englisch: Texte, Zahlen und Datum der Anlage",
        "Sparbestand: Abschnitt am Touch 2.x, alle Häkchen an, Rechnung vom Server",
        "Sparbestand: Rechnung folgt jedem Häkchen, Automatik fällt mit dem Thermostat",
        "Sparbestand: Übernehmen sendet die Wahl und nennt das Neuladen",
        "Sparbestand: nach dem Übernehmen „Wird übernommen …“ bis zur neuen Lage",
        "Sparbestand: ohne Administrator nur ansehen",
        "Sparbestand: ohne Angebot nur wieder anwählen, sonst kein Abschnitt",
        "Sparbestand: Auswertung abgewählt, der Reiter nennt den Weg zurück",
        "Sparbestand: Englisch",
    ],
)
def test_karte_abruf_im_reiter_wartung(abruf, fall):
    """Die Karte zeigt Profil, Abstände, Protokoll und Abfragen je Gerät, wie der Server sie liefert."""
    assert fall in abruf["faelle"]


# Eingaben der Auswertung: Befüllung, Bestand und Datum der letzten Pflege.
EINGABE = Path(__file__).parent / "js" / "befund-eingabe.mjs"


@pytest.fixture(scope="module")
def eingabe() -> dict:
    """Die Eingabedialoge in Node fahren – ohne Browser, ohne Anlage."""
    lauf = subprocess.run(
        ["node", str(EINGABE), str(PANEL_JS)],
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
        "Vorrat anpassen: Umschalter und Vorrat danach",
        "Zähler zurücksetzen: ein Druck auf die Taste der Steuerung",
        "Zähler zurücksetzen: Abbruch schreibt nichts",
        "Zähler zurücksetzen: Taste zeigt das Holen des neuen Stands",
        "Zähler zurücksetzen: Übertragung und Ablehnung sichtbar",
        "Zähler zurücksetzen: Steuerung weg, kein Aufruf",
        "Ohne Taste der Steuerung: nur das Datum",
        "HeatNexus zählt: Erledigt und Reststunden",
        "Fuß der Kachel: Anpassen, Erledigt oder nichts",
        "Ohne Ergebnis: Fortschritt oder kurzer Grund",
        "Lieferliste: Säcke mit Anzahl, Tonnen mit zwei Stellen",
        "Vorschau: leiser Satz unter der Tabelle",
        "Kosten: Jahre neueste zuerst",
        "Vorrat ohne Einheit: kein Leerzeichen am Ende",
        "Pflege: „Zuletzt erledigt“ trägt die Liste, Herkunft automatisch oder von Hand",
        "Befüllung ohne Rest: nur die Menge",
        "Lagerraum: Satz nennt das Warnlevel, über 30 t den Höchstwert",
        "Lagerraum: ohne Warnlevel an der Steuerung kein Satz",
        "Früher eingetragene Lieferung: Ändern ohne Warnlevel, Löschen nennt es unverändert",
        "Lagerraum: Schreibfehler meldet die gespeicherte Lieferung",
        "Befüllung mit Rest: Menge und Rest",
        "Befüllung ohne Menge: kein Aufruf, Hinweis",
        "Befüllung in Säcken: Anzahl mal Gewicht ergibt die Menge in Tonnen",
        "Befüllung in Raummeter: keine Säcke",
        "Befüllung in Säcken zu 12,5 kg",
        "Befüllung in Säcken mit eigenem Gewicht",
        "Befüllung mit Preis und Notiz",
        "Lieferliste: ein Sack in der Einzahl",
        "Lieferung bearbeiten: Kennung und neue Werte",
        "Lieferung bearbeiten: geleerter Preis entfernt ihn",
        "Lieferung bearbeiten: unlesbarer Preis entfernt ihn nicht",
        "Lieferung bearbeiten: Liefertag änderbar",
        "Befüllung mit älterem Liefertag",
        "Befüllung mit älterem Liefertag: Rest gesperrt",
        "Rest gesperrt: Platzhalter nennt den Grund",
        "Lieferung mit Rest: Liefertag fest",
        "Lange Liste: fünf offen, ältere eingeklappt",
        "Ohne Ergebnis, aber mit Liste: das Fenster trägt Grund und Liste",
        "Ascheaustragung in kg ohne Frist, Wartung nach Kalender",
        "Im Blick: Vorrat erst, wenn einer eingetragen ist",
        "Erste Befüllung: Säcke ohne bekannten Vorrat",
        "Erledigung löschen: Rückfrage, dann Tag an das Pflegedatum",
        "Lieferung löschen: erst Rückfrage, dann Kennung",
        "Kaminkehrer: Kachel mit dem letzten Einsatz, ohne Einsatz gestrichelt",
        "Bestand: Vorgabe gerechnet, Zahl auf den Vorrat",
        "Datum: ein weiterer Tag lässt den eingetragenen stehen",
        "Datum: der richtige Tag ersetzt den eingetragenen",
        "Datum: ohne Eintrag und am Verdampfer auf die Datumsentität",
        "Erledigt ohne Taste: heute geht an das Datum",
        "Datum in der Zukunft: kein Aufruf",
        "Abbruch: kein Aufruf",
        "ohne Eingabe: keine Tasten",
        "Vorschau: Satz nur mit Vorschau",
        "Leeres Lager: Hinweis „Lager leer?“",
        "Lieferliste: gleich viele Nachkommastellen",
        "Lagerraum: Satz über den Tasten",
        "Lieferung ändern: Satz nennt das neue Warnlevel",
        "Lieferung ändern: Überhang späterer Lieferungen",
        "Lieferung löschen: Rückfrage nennt das Warnlevel",
        "Lieferung löschen: Schreibfehler meldet die gespeicherte Änderung",
        "Karte Brennstoff: Kopf nennt fehlenden Vorrat und leeres Lager",
    ],
)
def test_eingaben_der_auswertung(eingabe, fall):
    assert fall in eingabe["faelle"]


# Fenster „Zählerstand nachtragen“ in den Sondereinstellungen.
ZAEHLER = Path(__file__).parent / "js" / "zaehler-nachtragen.mjs"
ZAEHLER_JS = PANEL_JS.parent / "teile" / "zaehler.js"


def test_das_fenster_kennt_jeden_grund_einer_abgewiesenen_zaehleraenderung():
    """Ohne Eintrag stünde statt des übersetzten Grundes der Text des Servers samt Adresse da."""
    client = (PANEL_JS.parents[1] / "client" / "transport.py").read_text(encoding="utf-8")
    gruende = set(re.findall(r'"((?:zaehler|nachtrag)_[a-z_]+)"', client))
    assert "zaehler_zu_langsam" in gruende
    bekannt = set(re.findall(r"^  (\w+): t\(", ZAEHLER_JS.read_text(encoding="utf-8"), re.M))
    assert gruende <= bekannt, sorted(gruende - bekannt)


@pytest.fixture(scope="module")
def zaehler() -> dict:
    """Das Fenster in Node fahren: Rechnen, Rotschaltung, Dienstaufruf."""
    lauf = subprocess.run(
        ["node", str(ZAEHLER), str(PANEL_JS), str(ZAEHLER_JS)],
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
        "Rechnen: Endstand, Zuschlag in Schritten des Stands, jeder Grund",
        "Sondereinstellungen: Warnung, Zeile je Zähler, Wartung ohne Taste",
        "Endstand: Ist → neu live, Dienst mit wert",
        "Zuschlag: Umschalter, Stellen des Stands, Dienst mit dazu",
        "Rot: Grund, gesperrte Taste, kein Aufruf",
        "Schreibgeschützt: rot beim Öffnen",
        "Abweisung: Text des Servers ohne Datenpunkt",
        "Farbe: Zähler und Zustand in Textfarbe",
        "Übertragung: Zeile bis zur Antwort",
        "Übertragung: Zeile weg nach Abweisung",
        "Nachträge: Zeit, Benutzer, Stände, Taste am neuesten offenen",
        "Rücknahme: Rückfrage, Aufruf, neue Liste",
        "Rücknahme: Abweisung im Fenster, gesperrt bei neu begonnenem Zähler",
        "Einheit: Stand und Einheit der Steuerung in Fenster und Liste",
        "Fenster: zwei Klicks öffnen eines",
        "Verfallen: Hinweis statt Taste",
        "Ladefehler: Zeile in der Karte, Meldung statt Fenster",
        "Zahlenfeld: Name der Anlage",
        "Trennzeichen: eindeutig gelesen oder abgewiesen",
        "Tausenderpunkt: gelesen wie angezeigt, Mehrdeutiges gesperrt",
        "Kleiner Betrag: Hinweis vor dem Bestätigen",
    ],
)
def test_zaehlerstand_nachtragen(zaehler, fall):
    assert fall in zaehler["faelle"]


def test_unter_der_stoerung_steht_die_abhilfe(durchlauf):
    """Der Text sagt, was ansteht; die Abhilfe, was zu tun ist."""
    assert durchlauf["uebersicht"]["abhilfe"] == ["schließen"]


# ---------------------------------------------------------------------------
# Zeitprogramm aktivieren
# ---------------------------------------------------------------------------
def test_die_bezeichnung_steht_am_programmnamen(durchlauf):
    assert "Programm 2 – Übergangszeit" in durchlauf["zeitprogramme"]["programmNamen"]


def test_aktivieren_steht_nur_an_programmen_die_nicht_gelten(durchlauf):
    """Programm 1 gilt schon; nur Programm 2 bietet die Taste an."""
    assert durchlauf["aktivieren"]["vorher"] == 1
    assert durchlauf["aktivieren"]["tasten"] == ["Aktivieren: Programm 2 – Übergangszeit"]


def test_waehrend_der_umstellung_ist_keine_taste_zu_sehen(durchlauf):
    assert durchlauf["aktivieren"]["waehrendUmstellung"] == 0


def test_aktivieren_steht_erst_am_gewaehlten_programm(durchlauf):
    """Vor der Wahl zeigt die Karte das geltende Programm; dort gibt es nichts zu aktivieren."""
    assert durchlauf["aktivieren"]["vorWahl"] == 0


def test_die_programmwahl_blaettert_nur(durchlauf):
    """Das Aufklappfeld stellt nichts um; an die Anlage geht erst „Aktivieren“."""
    assert durchlauf["aktivieren"]["beimBlaettern"] == 0


def test_nach_der_umstellung_verschwindet_die_taste(durchlauf):
    """Das gezeigte Programm gilt jetzt; die Taste steht nur an einem, das nicht gilt."""
    assert durchlauf["aktivieren"]["danach"] == []


def test_nach_der_umstellung_gilt_das_neue_programm(durchlauf):
    assert durchlauf["aktivieren"]["giltDanach"] == ["sensor.programm_2", "sensor.ww_programm"]


def test_ohne_verfuegbare_auswahl_fehlt_die_taste(durchlauf):
    assert durchlauf["aktivieren"]["nichtVerfuegbar"] == []


def test_aktivieren_fragt_vorher_nach(durchlauf):
    aktivieren = durchlauf["aktivieren"]
    assert aktivieren["frage"] == (
        "Betriebswahl von „Programm 1“ auf „Programm 2 – Übergangszeit“ umstellen?"
    )
    assert aktivieren["nachNein"] == 0


def test_aktivieren_stellt_die_betriebswahl_um(durchlauf):
    assert durchlauf["aktivieren"]["gesetzt"] == "Programm 2"


# ---------------------------------------------------------------------------
# Bezeichnung
# ---------------------------------------------------------------------------
def test_der_dialog_traegt_die_bezeichnung_im_titel(durchlauf):
    assert durchlauf["bezeichnung"]["titel"] == "Programm 2 – Übergangszeit"


def test_das_bezeichnungsfeld_erscheint_erst_beim_bearbeiten(durchlauf):
    bezeichnung = durchlauf["bezeichnung"]
    assert bezeichnung["imLesen"] == 0
    assert bezeichnung["vorbelegt"] == "Übergangszeit"


def test_eine_geaenderte_bezeichnung_schreibt_nur_die_bezeichnung(durchlauf):
    """Die Zeiten sind unverändert; das Programm der Anlage bleibt unberührt."""
    bezeichnung = durchlauf["bezeichnung"]
    assert [a["bezeichnung"] for a in bezeichnung["gesendet"]] == ["Winter"]
    assert bezeichnung["gesendet"][0]["entity_id"] == "sensor.programm_2"
    assert not bezeichnung["programmGeschrieben"]
    assert bezeichnung["neuGeholt"]
    assert bezeichnung["dialogZu"]


def test_uebernehmen_ist_waehrend_des_speicherns_gesperrt(durchlauf):
    assert durchlauf["bezeichnung"]["gesperrt"]


def test_bezeichnung_und_zeiten_zugleich_behalten_die_rueckmeldung(durchlauf):
    """Der Neuaufbau ersetzt die Karte; die Rückmeldung steht an der neuen."""
    fall = durchlauf["bezeichnungUndZeiten"]
    assert fall["geschrieben"]
    assert fall["waehrend"] == ["wird ausgeführt …"]
    assert fall["bestaetigt"] == ["übernommen ✓"]
    assert any("Programm 2 – Sommer" in t for t in fall["titel"])


def test_die_betriebswahl_zeigt_die_bezeichnung(durchlauf):
    optionen = {o["wert"]: o["text"] for o in durchlauf["optionen"]}
    assert optionen["Programm 2"] == "Programm 2 – Übergangszeit"
    assert optionen["Programm 1"] == "Programm 1"
    assert durchlauf["auswahlName"] == "Betriebswahl"


def test_der_dialog_hebt_die_spanne_von_jetzt_hervor(durchlauf):
    """Montag 10:00 liegt im Abschnitt 06:00 – 22:00 des Wochentagsblocks."""
    assert durchlauf["zeitprogrammDialog"]["lesen"]["jetzt"] == ["06:00 – 22:00"]


def test_die_marke_jetzt_steht_vor_dem_wert(durchlauf):
    """Der Wert bleibt am rechten Rand, damit die Werte untereinander stehen."""
    assert durchlauf["zeitprogrammDialog"]["lesen"]["jetztFolge"] == [
        ["zp-spannezeit", "zp-jetzt", "zp-spannewert"]
    ]


def test_der_reiter_automatik_folgt_dem_entwurf(durchlauf):
    """Eingerichtet: Karte mit Marke, Feldern und Protokoll; sonst die Einladung."""
    automatik = durchlauf["automatik"]
    assert automatik["marken"] == ["Sonnentag · beobachtet"]
    assert (
        automatik["felder"] == 30
    )  # Profil, zwei Heizgrenzen, fünfundzwanzig Werte, die Auswertung und die Messung
    assert automatik["geaendert"] == 1
    assert automatik["protokoll"] == 1
    # Zwei Heizkreise: nur der gewählte steht da, der zweite lädt nach seiner Wahl zum Einrichten ein.
    assert automatik["einladungen"] == 0
    assert automatik["kreiswahl"] == [["Heizkreis", "true"], ["Heizkreis 2", "false"]]
    assert (automatik["einladungNachWahl"], automatik["protokollNachWahl"]) == (1, 0)
    assert automatik["tagesleiste"] == 1
    assert "Einrichtung bearbeiten" in automatik["knoepfe"]
    assert "Automatik entfernen" in automatik["knoepfe"]
    assert automatik["kacheln"] == ["aussentemperatur", "sonne", "raum"]
    assert automatik["skalen"] == 3
    assert "1 von 4 Eingriffen heute" in automatik["meta"]
    assert "Gemischt" in automatik["meta"]
    assert f"Frühester Beginn {automatik['beginnUhrzeit']}" in automatik["meta"]
    assert (automatik["alteEingriffe"], automatik["alteProfilzeile"]) == (0, 0)
    assert automatik["raumZonen"] == 4
    # Innerhalb von ±2 K steht der Wert nur in der Kachel, nicht noch einmal am Punkt.
    assert automatik["raumWert"] == ""
    assert automatik["grenzenEingaben"] == 2
    assert automatik["gruppen"] == [
        "Heizgrenze",
        "Sonnentag",
        "Zeitplan",
        "Schutz und Prognose",
        "Benachrichtigungen",
        "Wirkung",
    ]
    assert automatik["ausrichtung"] == [
        ["Eco", "false"],
        ["Ausgewogen", "true"],
        ["Komfort", "false"],
    ]
    (hinweis,) = automatik["hinweise"]
    assert "Nichts davon ging an die Steuerung" in hinweis


def test_reiter_lassen_sich_umordnen_und_ausblenden(durchlauf):
    reiter = durchlauf["reiter"]
    standard = [
        "uebersicht",
        "steuerung",
        "automatik",
        "befund",
        "wartung",
        "verlauf",
        "zeitprogramme",
    ]
    assert reiter["ohneHilfe"] == standard
    umgestellt = [
        "uebersicht",
        "zeitprogramme",
        "steuerung",
        "automatik",
        "befund",
        "wartung",
        "verlauf",
    ]
    assert reiter["verschoben"] == umgestellt
    assert reiter["ausgeblendet"] == [r for r in umgestellt if r != "verlauf"]
    assert reiter["gesendet"] == {
        "reiter": [*umgestellt, "hilfe"],
        "reiter_versteckt": ["verlauf", "hilfe"],
    }


def test_die_werte_der_automatik_oeffnen_ihre_entitaet(durchlauf):
    """Zustand, Eingriffe, nächste Prüfung und die Kachelwerte öffnen den Mehr-Info-Dialog."""
    # Die Außentemperatur öffnet ihren Fühler, die gedämpfte den Sensor der Automatik.
    assert sorted(durchlauf["automatik"]["klickbar"]) == sorted(
        ["automatik-marke", "klickbar", "klickbar", "neben", "zahl", "zahl", "zahl"]
    )


def test_nach_der_einrichtung_zeigt_die_seite_den_neuen_stand(durchlauf):
    assert durchlauf["automatik"]["nachDemDialog"] == [0, True]


def test_ja_nein_felder_der_einstellungen_sind_schalter(durchlauf):
    automatik = durchlauf["automatik"]
    assert automatik["jaNein"] == [
        ["Sonnentag absenken", "false"],
        ["Sehr sonnig: nur Warmwasser", "false"],
        ["Prognose an Standort anpassen", "false"],
        ["Empfehlung in der Seitenleiste melden", "false"],
        ["Hinweise der Auswertung in der Seitenleiste melden", "false"],
        ["Wirkung messen", "false"],
    ]
    # Ein Klick schaltet um und gilt als Änderung; zurückgeschaltet ist Speichern wieder grau.
    assert automatik["jaNeinKlick"] == ["false", "true", "true", False]
    assert automatik["jaNeinZurueck"] == ["false", True]
    assert automatik["textVorn"] is True


def test_laeufe_der_regel_stehen_aufklappbar_zwischen_den_eintraegen(durchlauf):
    laeufe = durchlauf["automatikLaeufe"]
    assert laeufe["folge"] == ["laeufe", "eintrag", "laeufe"]
    assert laeufe["texte"] == [
        "2 Prüfungen · jetzt Heizen nach Programm · Zähler bis 2/3",
        "1 Prüfung · jetzt Heizen nach Programm",
    ]
    assert laeufe["zeilen"] == [2, 1]
    assert laeufe["zeilenText"] == [
        ["Sonnentag endet", "Steuerung kehrt zum Programm zurück", "Thermostate fordern Wärme"],
        ["Sonnentag läuft"],
        ["Sonnentag geschrieben", "Sonne 78\u202f% (ab 60\u202f%)"],
    ]
    assert laeufe["offen"] == [True, False]
    assert laeufe["regellaufKarte"] == 0
    assert laeufe["breite"] == ["3", "2"]


def test_feste_uhrzeit_ist_nur_beim_beginn_nach_uhrzeit_bedienbar(durchlauf):
    # [gesperrt, Eingabe aus] vorher, nach „Feste Uhrzeit“, nach „Sonnenaufgang“.
    assert durchlauf["automatik"]["uhrzeitGesperrt"] == [[True, True], [False, False], [True, True]]


def test_prognose_anpassen_zeigt_seine_wirkung(durchlauf):
    """Neben dem Schalter steht, um wie viel die Anpassung die Prognose verschiebt."""
    automatik = durchlauf["automatik"]
    assert automatik["korrekturSchalter"] == ["true"]
    assert automatik["korrektur"] == [["Außen −1,4\u202fK", True], ["Sonne +12\u202f%", True]]


def test_eine_offene_eingabe_uebersteht_den_neuaufbau(durchlauf):
    """Ein Klick im Tagesverlauf baut neu; die Heizgrenze 19 bleibt eingetragen und speicherbar."""
    assert durchlauf["automatik"]["entwurfNachAufbau"] == ["19", False, True]


def test_heizgrenze_und_eigener_wert_laden_einmal_nach(durchlauf):
    """Beide Aufrufe gehen nacheinander hinaus, danach folgt genau ein Abruf; der Entwurf ist weg."""
    automatik = durchlauf["automatik"]
    assert automatik["gemeinsamGespeichert"] == [
        "heatnexus/automatik/heizgrenzen",
        "heatnexus/automatik/einstellen",
        "heatnexus/automatik",
    ]
    assert automatik["entwurfNachSpeichern"] is False


def test_speichern_ist_nur_mit_einer_abweichung_aktiv(durchlauf):
    """Grau ohne Änderung, aktiv nach einer Eingabe, grau nach der Rückkehr zum gespeicherten Wert."""
    automatik = durchlauf["automatik"]
    assert automatik["speichernGrau"] is True
    assert automatik["speichernFolge"] == [False, True]


def test_der_reiter_automatik_laedt_nach_ohne_zu_stoeren(durchlauf):
    """Ein offener Dialog bleibt; die Sperre fürs Nachladen hält nicht über den Aufbau hinaus."""
    automatik = durchlauf["automatik"]
    assert automatik["dialogBleibt"] is True
    assert automatik["sperreNachAufbau"] is False
    assert automatik["sperreNachZuklappen"] is False
    assert automatik["erweitertBleibtOffen"] is True
    assert automatik["gespeichert"] == ["übernommen ✓"]
    # Die Metazeile steht als eigene Zeile unter dem Kopf, nicht mehr darin.
    assert automatik["kopf"] == [
        "h2",
        "automatik-marke",
        "automatik-knopf",
        "fragezeichen",
    ]
    assert automatik["dialogKopf"] is True
    assert automatik["kreuzSchliesst"] is True
    assert automatik["raumliste"] == [["Bad", "20,8 → 21,0\u202f°C · heizt"]]
    assert automatik["raumSkalaMitListe"] == 4
    assert automatik["raumKachel"] == ["−0,2\u202fK", "Ø 21,4\u202f°C"]
    assert automatik["vorrangWahl"] is True
    assert automatik["wetterOptionen"] == ["weather.alt – ohne Vorhersage"]
    assert automatik["vorrangZeile"] == ["Fremdwärme 1,5\u202fh"]
    assert automatik["modusStunden"] > 0
    assert automatik["stundenLegende"] == 1
    # Die Erklärung der Farben ist auch am Handy erreichbar, nicht nur als Tooltip.
    assert automatik["legendeHilfe"] == [1]
    assert automatik["stundenKasten"] == ["10:00 Uhr"]
    assert automatik["stundeOffen"] == 1
    # Die Auswahl gehört dem Kreis, in dem geklickt wurde, nicht dem ganzen Reiter.
    assert automatik["stundeJeKreis"] == [["SN1-2-0", 10]]


def test_neu_lernen_steht_in_den_einstellungen_und_fragt_nach(durchlauf):
    haus = durchlauf["automatikHaus"]
    assert haus["frage"] == ["Hausmodell neu lernen?"]
    assert ["heatnexus/automatik/hausmodell_neu", "SN1-2-0"] in haus["neuLernen"]


def test_die_kachel_der_heizkurve_nennt_was_das_schreiben_aufhaelt(durchlauf):
    kurve = durchlauf["automatikKurve"]
    assert {fall["neben"] for fall in kurve.values()} == {"Verschiebung des Raumsollwerts"}
    assert (
        kurve["beobachten"]["fuss"][-1]
        == "Nur berechnet. Erst im Modus „Automatisch“ stellt die Automatik die Heizkurve selbst."
    )
    assert kurve["messung"]["fuss"][-1] == "Rechnet nur in dieser Woche der Messung."
    assert kurve["nachgespielt"]["fuss"][-1].startswith("Aus dem Verlauf vorberechnet, greift ab ")
    assert kurve["abgelaufen"]["fuss"][-1].startswith("Rechnet noch, greift ab ")
    assert kurve["schreibt"]["fuss"] == []


@pytest.mark.parametrize(
    ("fall", "grund"),
    [
        ("ohneVerlauf", "Nicht vorberechnet: kein Rekorder."),
        ("ohneBetriebsart", "Nicht vorberechnet: Betriebsart des Heizkreises fehlt im Verlauf."),
        ("frist", "Nicht vorberechnet: Verlauf nicht innerhalb von 60\u202fs gelesen."),
        ("fehler", "Nicht vorberechnet: Verlauf nicht lesbar."),
        ("keineWerte", "Nicht vorberechnet: zu wenige Werte der Räume im Rekorder."),
    ],
)
def test_ohne_gezaehlte_tage_nennt_die_kachel_den_grund(durchlauf, fall, grund):
    fuss = durchlauf["automatikKurve"][fall]["fuss"]
    assert fuss[-2].startswith("Rechnet noch, greift ab ")
    assert fuss[-1] == grund


def test_ein_nachgespielter_eintrag_traegt_den_zusatz(durchlauf):
    assert durchlauf["automatikKurve"]["schreibt"]["arten"] == [
        "Einstellung",
        "hätte geschrieben · vorberechnet",
    ]


def test_die_kurve_des_modells_erscheint_nur_mit_vorhersage(durchlauf):
    haus = durchlauf["automatikHaus"]
    assert haus["aktiv"]["kurve"] == 1
    assert "Raum laut Vorhersage" in haus["aktiv"]["legende"]
    assert haus["lernt"]["kurve"] == 0
    assert "Raum laut Vorhersage" not in haus["lernt"]["legende"]


def test_eine_offene_empfehlung_hat_einen_uebernehmen_knopf(durchlauf):
    """Im Modus „Manuell mit Empfehlung“ zeigt der Hinweis die Begründung und übernimmt per Knopf."""
    empfehlung = durchlauf["automatikEmpfehlung"]
    assert empfehlung["modus"] == [
        ["Aus", "false"],
        ["Beobachten", "false"],
        ["Manuell mit Empfehlung", "true"],
        ["Automatisch", "false"],
    ]
    assert empfehlung["ausGesendet"] == [{"aktiv": False}]
    (hinweis,) = empfehlung["hinweise"]
    assert "Heizpause empfohlen: 22 °C Außentemperatur." in hinweis
    assert empfehlung["knopf"] == "Übernehmen"
    assert empfehlung["knoepfe"] == ["Übernehmen", "Verwerfen"]
    # Der Kasten hebt sich als Empfehlung ab, nicht nur durch seine Knöpfe.
    assert empfehlung["markiert"] is True
    assert empfehlung["titel"] == ["Empfehlung"]
    assert empfehlung["aufrufe"][0] == ["heatnexus/automatik/empfehlung_uebernehmen", "SN1-2-0"]
    assert empfehlung["punkt"] == [True, False]


def test_die_automatik_steht_bei_allen_anlagen_in_einem_raster(durchlauf):
    """Eingerichtete Kreise zuerst, über Anlagen hinweg; die Anlage steht im Titel und am Chip."""
    alle = durchlauf["automatikAlle"]
    assert alle["raster"] == 1
    assert alle["trenner"] == 0
    assert alle["titel"][0] == "Anlage B · Heizkreis"
    assert alle["chips"] == ["Anlage B · Heizkreis", "Anlage A · Heizkreis 2"]


ENGLISCH = Path(__file__).parent / "js" / "englisch-durchlauf.mjs"
WOERTERBUCH = WURZEL / "custom_components" / "heatnexus" / "sprachen" / "en.json"


def test_auf_englisch_bleibt_kein_uebersetzbarer_text_deutsch(aufteilung, tmp_path):
    """Jeder angezeigte Text mit englischer Fassung erscheint auch englisch.

    Geprüft wird nach Aufbau und Aktualisierung: Texte, die eine Bindung später
    setzt, laufen nicht durch den Übersetzungsdurchlauf und brauchen `_t`.
    """
    from custom_components.heatnexus.texte import Woerterbuch, uebersetze_baum

    englisch = json.loads(WOERTERBUCH.read_text(encoding="utf-8"))
    nutzlast = uebersetze_baum(aufteilung, Woerterbuch("en"))
    datei = tmp_path / "daten.json"
    datei.write_text(json.dumps({**nutzlast, "texte": englisch}), encoding="utf-8")
    ergebnis = subprocess.run(
        ["node", str(ENGLISCH), str(PANEL_JS), str(datei)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert ergebnis.returncode == 0, ergebnis.stderr[:2000]

    reste = sorted(
        {
            teil
            for text in json.loads(ergebnis.stdout)
            for teil in [text, *text.split(" – ")]
            if englisch.get(teil, teil) != teil
        }
    )

    assert not reste, f"auf Englisch noch deutsch: {reste}"


# Merkmale deutscher Sätze: Umlaute und häufige kurze Wörter.
DEUTSCH = re.compile(
    r"[äöüÄÖÜß]|\b(und|der|die|das|nicht|bis|von|mit|keine|seit|oder|für|zum|zur|Uhr|heute|Wert)\b"
)


# Felder mit eigenen Sätzen, nie Namen: Ein deutscher Rest dort ist ein Fehler.
SAETZE = frozenset({"hilfe", "hinweis", "frage", "frage_abbrechen", "betriebswahl_hilfe"})


def _texte_der_nutzlast(wert) -> set[str]:
    """Namen aus den Daten: Sie dürfen deutsch sein, die Oberfläche übersetzt sie nicht."""
    if isinstance(wert, dict):
        return set().union(*(_texte_der_nutzlast(v) for k, v in wert.items() if k not in SAETZE))
    if isinstance(wert, list):
        return set().union(*(_texte_der_nutzlast(v) for v in wert)) if wert else set()
    return {wert} if isinstance(wert, str) and len(wert) > 2 else set()


def test_auf_englisch_bleibt_kein_deutscher_text_ohne_eintrag(aufteilung, tmp_path):
    """Findet auch Texte, die ganz ohne Eintrag im Wörterbuch stehen, etwa zusammengesetzte Titel."""
    from custom_components.heatnexus.texte import Woerterbuch, uebersetze_baum

    englisch = json.loads(WOERTERBUCH.read_text(encoding="utf-8"))
    nutzlast = uebersetze_baum(aufteilung, Woerterbuch("en"))
    datei = tmp_path / "daten.json"
    datei.write_text(json.dumps({**nutzlast, "texte": englisch}), encoding="utf-8")
    ergebnis = subprocess.run(
        ["node", str(ENGLISCH), str(PANEL_JS), str(datei)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert ergebnis.returncode == 0, ergebnis.stderr[:2000]
    namen = sorted(_texte_der_nutzlast(nutzlast), key=len, reverse=True)

    def ohne_namen(text: str) -> str:
        for name in namen:
            text = text.replace(name, "")
        return text

    reste = sorted(t for t in json.loads(ergebnis.stdout) if DEUTSCH.search(ohne_namen(t)))
    assert not reste, f"auf Englisch noch deutsch: {reste}"


SPRACHEN = Path(__file__).parent / "js" / "sprachen-durchlauf.mjs"
# „die“ ist auch niederländisch und zählt dort nicht als deutsches Merkmal.
DEUTSCH_NEBEN_NL = re.compile(DEUTSCH.pattern.replace("|die|", "|"))


def _in_sprachen(aufteilung, eigene: str, gemeinsame: str = "de") -> dict:
    """Dieselbe Anlage zweimal: A in der gemeinsamen Sprache, B in einer eigenen."""
    from custom_components.heatnexus.dashboard.anlagen import anlage_in_sprache
    from custom_components.heatnexus.texte import Woerterbuch

    gemeinsam = Woerterbuch(gemeinsame)
    [anlage] = aufteilung["anlagen"]
    a = anlage_in_sprache({**anlage, "id": "a", "name": "Anlage A"}, gemeinsam, gemeinsam)
    b = anlage_in_sprache({**anlage, "id": "b", "name": "Anlage B"}, Woerterbuch(eigene), gemeinsam)
    return {**aufteilung, "anlagen": [a, b], "texte": gemeinsam.fuer_frontend}


def _sprachen_durchlauf(nutzlast: dict, tmp_path_factory) -> dict:
    datei = tmp_path_factory.mktemp("sprachen") / "daten.json"
    datei.write_text(json.dumps(nutzlast), encoding="utf-8")
    ergebnis = subprocess.run(
        ["node", str(SPRACHEN), str(PANEL_JS), str(datei)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert ergebnis.returncode == 0, ergebnis.stderr[:2000]
    return json.loads(ergebnis.stdout)


@pytest.fixture(scope="module")
def zwei_sprachen(aufteilung, tmp_path_factory) -> tuple[dict, dict]:
    nutzlast = _in_sprachen(aufteilung, "nl")
    return nutzlast, _sprachen_durchlauf(nutzlast, tmp_path_factory)


def test_nur_eine_abweichende_anlage_bringt_ihr_woerterbuch_mit(aufteilung):
    nutzlast = _in_sprachen(aufteilung, "nl")
    a, b = nutzlast["anlagen"]
    assert (a["sprache"], b["sprache"]) == ("de", "nl")
    assert "texte" not in a
    assert b["texte"]["Schließen"] == "Sluiten"
    assert nutzlast["texte"] == {}


def test_deutsch_als_eigene_sprache_bringt_ein_leeres_woerterbuch_mit(aufteilung):
    """Sonst übersetzte der Browser die deutsche Anlage mit dem gemeinsamen Englisch."""
    _, b = _in_sprachen(aufteilung, "de", gemeinsame="en")["anlagen"]
    assert b["texte"] == {}


def _ohne_namen(anlage: dict):
    namen = sorted(_texte_der_nutzlast({k: v for k, v in anlage.items() if k != "texte"}), key=len)

    def bereinigt(text: str) -> str:
        for name in reversed(namen):
            text = text.replace(name, "")
        return text

    return bereinigt


def test_die_seite_einer_anlage_steht_in_ihrer_sprache(zwei_sprachen):
    nutzlast, ergebnis = zwei_sprachen
    ohne_namen = _ohne_namen(nutzlast["anlagen"][1])
    texte = ergebnis["seite"]["anlage"] + ergebnis["seite"]["fenster"]
    reste = sorted(t for t in texte if DEUTSCH_NEBEN_NL.search(ohne_namen(t)))
    assert ergebnis["lang"] == "nl"
    assert "Sluiten" in ergebnis["seite"]["fenster"]
    assert not reste, f"auf der niederländischen Seite noch deutsch: {reste}"


def test_der_rahmen_bleibt_in_der_gemeinsamen_sprache(zwei_sprachen):
    _, ergebnis = zwei_sprachen
    rahmen = ergebnis["seite"]["rahmen"]
    assert {"Übersicht", "Steuerung", "Alle"} <= set(rahmen)
    assert not {"Overzicht", "Bediening"} & set(rahmen)


def test_unter_alle_steht_jede_anlage_in_ihrer_sprache(zwei_sprachen):
    nutzlast, ergebnis = zwei_sprachen
    ohne_namen = _ohne_namen(nutzlast["anlagen"][1])
    reste = sorted(t for t in ergebnis["alle"]["anlage"] if DEUTSCH_NEBEN_NL.search(ohne_namen(t)))
    assert not reste, f"Anlage B unter „Alle“ noch deutsch: {reste}"
    assert any(DEUTSCH.search(t) for t in ergebnis["alle"]["rahmen"])


def test_im_gemeinsamen_raster_spricht_jede_karte_ihre_sprache(zwei_sprachen):
    nutzlast, ergebnis = zwei_sprachen
    ohne_namen = _ohne_namen(nutzlast["anlagen"][1])
    reste = sorted(
        t for t in ergebnis["zusammen"]["anlage"] if DEUTSCH_NEBEN_NL.search(ohne_namen(t))
    )
    assert not reste, f"Karten von Anlage B im gemeinsamen Raster noch deutsch: {reste}"
    assert ergebnis["zusammen"]["anlage"]


def test_die_verschmolzene_karte_erklaert_in_der_sprache_der_oberflaeche(zwei_sprachen):
    nutzlast, ergebnis = zwei_sprachen
    erklaerung = ergebnis["erklaerung"]
    assert erklaerung, "keine verschmolzene Karte mit „?“"
    assert erklaerung["text"] == nutzlast["anlagen"][0]["hilfe"][erklaerung["titel"]]


def test_spaete_texte_folgen_der_sprache_der_anlage(zwei_sprachen):
    """Klick, Rückfrage und Rückmeldung entstehen nach dem Aufbau und halten die Anlage fest."""
    _, ergebnis = zwei_sprachen
    assert ergebnis["geoeffnet"]
    assert ergebnis["rueckmeldung"] == "overgenomen ✓"


def test_die_auswertung_ist_eine_karte_mit_einer_kachel_je_kennwert(durchlauf):
    befund = durchlauf["befund"]
    assert befund["karten"] == 1
    assert befund["titel"] == ["Auswertung"]
    assert befund["voll"] is True
    assert befund["kacheln"] == ["Vorlauf unter Soll", "Wärmespeicher des Hauses", "Nachtabsenkung"]


def test_haus_und_heizkreis_bilden_eine_gruppe(durchlauf):
    """Der Name trägt das Wort „Heizkreis“ schon; die Art steht dann nicht davor."""
    assert durchlauf["befund"]["gruppen"] == ["Heizkreis", "Heizkreis"]


def test_die_kachel_zeigt_zahl_stufe_und_spur(durchlauf):
    befund = durchlauf["befund"]
    assert befund["zahl"] == "3,5"
    # Wie verlässlich der Wert ist, steht im Fenster unter „Details“.
    assert befund["stufe"] == ""
    assert befund["stuecke"] == 2


def test_ein_kennwert_ohne_ergebnis_ist_eine_gestrichelte_kachel_mit_grund(durchlauf):
    befund = durchlauf["befund"]
    assert befund["leer"] == ["Wärmespeicher des Hauses", "Nachtabsenkung"]
    assert befund["gruende"] == ["Braucht Räume", "Sammelt noch Tage"]


def test_kennwerte_ohne_ergebnis_stehen_eingeklappt_am_ende(durchlauf):
    assert durchlauf["befund"]["eingeklappt"] == ["2 Kennwerte noch ohne Ergebnis", False]


def test_der_kopf_der_karte_nennt_den_beginn(durchlauf):
    befund = durchlauf["befund"]
    assert befund["kopfzahl"] == ""
    assert befund["seit"] == "Daten seit 01.08.2026"


def test_ein_tipp_auf_die_kachel_oeffnet_das_fenster(durchlauf):
    fenster = durchlauf["befund"]["fenster"]
    assert fenster["titel"] == "Vorlauf unter Soll"
    assert fenster["ort"] == "Heizkreis"
    assert fenster["zahl"] == "3,5"
    assert fenster["beisatz"] == "der Heizstunden mehr als 3\u202fK unter Soll"
    assert fenster["tipps"] == ["01.10.: 0\u202fh unter Soll", "02.10.: 4\u202fh unter Soll"]
    assert fenster["achse"] == ["01.10.", "Stunden unter Soll", "02.10."]
    assert fenster["tabelle"] == ["Verlässlichkeit", "vorläufig"]
    assert fenster["tasten"] == ["Schließen", "In Übersicht zeigen", "Verlauf", "Erklärung"]
    assert fenster["klappen"] == ["details"]
    assert fenster["zu"] is True


def test_das_offene_fenster_zeigt_nach_dem_laden_den_neuen_stand(durchlauf):
    assert durchlauf["befund"]["fenster"]["nachLaden"] == "7"
    assert durchlauf["befund"]["fenster"]["anfangsOffen"] is True
    assert durchlauf["befund"]["fenster"]["zuGeblieben"] is True


def test_ohne_ergebnis_nennt_das_fenster_den_grund_und_fuehrt_zur_automatik(durchlauf):
    ohne = durchlauf["befund"]["ohne"]
    assert ohne["grund"] == "Braucht Räume. Die Räume werden in der Automatik gewählt."
    assert ohne["tasten"] == ["Schließen", "Zur Automatik", "In Übersicht zeigen", "Erklärung"]
    assert ohne["reiter"] == "automatik"
    assert ohne["zu"] is True


def test_die_heizgrenze_steht_als_skala_mit_marke(durchlauf):
    grenze = durchlauf["befund"]["heizgrenze"]
    assert grenze["wert"] == "16,9\u202f°C"
    assert grenze["urteil"] == "Ausschaltpunkt 7,1\u202fK unter der Einstellung"
    assert grenze["urteilEin"] == "Einschaltpunkt 1,5\u202fK über der Einstellung"
    assert grenze["marke"] == 88
    assert grenze["achse"] == ["10\u202f°C", "eingestellt 24\u202f°C"]


def test_eine_abweichende_heizgrenze_nennt_was_die_anleitung_prueft(durchlauf):
    grenze = durchlauf["befund"]["heizgrenze"]
    satz = "Laut Windhager-Anleitung hilft: Fühlerwerte, Betriebswahl und eingestellte Heizgrenzen prüfen."
    assert satz in grenze["fenster"]
    assert satz not in grenze["fensterPasst"]
    assert "Einschalten gemessen bei" in grenze["fenster"]
    assert "17,9\u202f°C" in grenze["fenster"]


def test_die_heizgrenze_nennt_den_raumsollwert_als_ursache(durchlauf):
    fenster = durchlauf["befund"]["heizgrenze"]["fensterRaumsoll"]
    assert "Der Heizkreis schaltet schon bei 17,9\u202f°C aus." in fenster
    assert "Laut Windhager-Anleitung" not in fenster


def test_der_satz_zur_heizgrenze_nennt_auf_englisch_operating_mode():
    """Im Satz ist die Betriebswahl des Heizkreises gemeint, nicht die Auswahl eines Modus."""
    satz = (
        "Der Heizkreis heizt bei anderen Außentemperaturen als eingestellt. Laut Windhager-Anleitung "
        "hilft: Fühlerwerte, Betriebswahl und eingestellte Heizgrenzen prüfen."
    )
    assert "operating mode" in json.loads(WOERTERBUCH.read_text(encoding="utf-8"))[satz]


def test_eine_lange_reihe_fasst_die_spur_zusammen_und_das_fenster_zeigt_jeden_tag(durchlauf):
    lang = durchlauf["befund"]["lang"]
    assert lang["stuecke"] == 10
    assert lang["ersterTipp"] == "01.10.–03.10.: 3\u202fh unter Soll"
    assert lang["balken"] == 30
    assert lang["abgelesen"] == ["02.10.: 1\u202fh unter Soll"]


def test_was_an_allen_heizkreisen_gleich_fehlt_steht_einmal(durchlauf):
    """Nur der Kennwert mit demselben Grund an beiden Heizkreisen wandert in die gemeinsame Gruppe."""
    mehrere = durchlauf["befund"]["mehrere"]
    kreise = ["Heizkreis A", "Heizkreis B"]
    assert mehrere["gruppen"] == [*kreise, *kreise, "Alle Heizkreise"]
    assert mehrere["jeGruppe"] == [
        ["Vorlauf unter Soll"],
        ["Vorlauf unter Soll"],
        ["Nachtabsenkung"],
        ["Nachtabsenkung"],
        ["Wärmespeicher des Hauses"],
    ]


def test_alle_anlagen_stehen_in_einer_auswertung(durchlauf):
    alle = durchlauf["befundAlle"]
    assert alle["raster"] == 1
    assert alle["karten"] == 1
    assert alle["trenner"] == 0
    assert alle["kopfzahl"] == "1 Hinweis"
    assert alle["seit"] == "Daten seit 15.07.2026"
    assert alle["verweise"] == 0


def test_unter_alle_nennt_jede_gruppe_ihre_anlage(durchlauf):
    """Ein einzelner Abgaswächter steht beim Kessel und gibt der Gruppe den Namen des Geräts."""
    assert durchlauf["befundAlle"]["gruppen"] == [
        "Anlage A Heizkreis",
        "Anlage B Heizkreis 2",
        "Anlage B Kessel PuroWIN",
        "Anlage A Heizkreis",
    ]


def test_ohne_kessel_steht_der_verweis_als_gestrichelte_zeile(durchlauf):
    [verweis] = durchlauf["befundAlle"]["verweisOhneKessel"]
    assert verweis.startswith("Wärmeerzeuger")
    assert "keinen eigenen Kessel" in verweis


def test_die_automatik_zeigt_die_kacheln_ihres_heizkreises(durchlauf):
    kompakt = durchlauf["befund"]["automatik"]
    assert kompakt["kacheln"] == 1
    assert kompakt["optimierung"] == 0
    assert kompakt["fenster"] == "Vorlauf unter Soll"
    assert kompakt["nachKlick"] == "befund"


def test_pflege_und_brennstoff_stehen_nicht_mehr_in_der_auswertung(durchlauf):
    wartung = durchlauf["wartungKacheln"]
    assert wartung["auswertung"] == ["Vorlauf unter Soll"]


def test_die_wartung_zeigt_pflege_und_brennstoff_als_kacheln(durchlauf):
    """Die Liste der Restlaufzeiten entfällt, sobald die Auswertung die Pflege des Kessels kennt."""
    wartung = durchlauf["wartungKacheln"]
    assert wartung["titel"] == [
        "Zu tun",
        "Pflege",
        "Brennstoff",
        "Meldungen",
        "Weiteres",
        "Zählerstände",
        "Menüansicht",
    ]
    assert wartung["pflege"] == ["Asche", "Kaminkehrer"]
    assert wartung["pflegeZahl"] == "1 Hinweis"


def test_der_kaminkehrer_ohne_einsatz_ist_eine_gestrichelte_kachel(durchlauf):
    assert durchlauf["wartungKacheln"]["pflegeLeer"] == ["Kaminkehrer"]


def test_die_karte_brennstoff_traegt_ihre_tasten_auch_ohne_vorrat(durchlauf):
    """Neben dem Vorrat stehen die Werte der Steuerung; der Fuß am Vorrat öffnet das Fenster."""
    wartung = durchlauf["wartungKacheln"]
    assert wartung["brennstoff"] == ["Vorrat", "Vorratsbehälter", "Gewählter Brennstoff"]
    assert wartung["brennstoffKacheln"] == ["Vorrat"]
    assert wartung["wert"] == "21.5\u202f°C"
    assert wartung["tasten"] == ["Lieferung eintragen"]
    assert wartung["dialog"] == "Lieferung eintragen"


def test_die_taste_des_vorratsbehaelters_fragt_nach_und_drueckt_dann(durchlauf):
    behaelter = durchlauf["wartungKacheln"]["behaelter"]
    assert behaelter["tasten"] == ["Lieferung eintragen", "Vorratsbehälter befüllt"]
    assert behaelter["frage"].startswith("Den Vorratsbehälter als befüllt bestätigen?")
    assert behaelter["aufruf"] == [
        {"dienst": "button.press", "angaben": {"entity_id": "button.vorratsbehaelter_befuellt"}}
    ]


def test_eine_waermequelle_traegt_je_sackgroesse_eine_taste_mit_ruecknahme(durchlauf):
    """Die größte Sackgröße zuerst; Buchen drückt die Taste, die Rücknahme ruft den Dienst an ihr."""
    quelle = durchlauf["wartungKacheln"]["quelle"]
    assert quelle["saecke"] == ["Sack 15 kg eingefüllt", "Sack 12,5 kg eingefüllt"]
    assert quelle["zurueck"] == [
        "Einen Sack mit 15\u202fkg zurücknehmen",
        "Einen Sack mit 12,5\u202fkg zurücknehmen",
    ]
    assert quelle["aufrufe"] == [
        {"dienst": "button.press", "angaben": {"entity_id": "button.sack_15000"}},
        {
            "dienst": "heatnexus.brennstoff_sack_zuruecknehmen",
            "angaben": {},
            "ziel": {"entity_id": "button.sack_15000"},
        },
    ]
    assert quelle["meldungen"] == [
        "Sack mit 15\u202fkg gebucht.",
        "Sack mit 15\u202fkg zurückgenommen.",
    ]
    assert quelle["fuss"] == ["Lieferung eintragen"]


def test_die_reinigung_einer_quelle_fuehrt_ohne_rest_zum_eintragen(durchlauf):
    """Ohne gesetzten Rest ist die Kachel gestrichelt; das Fenster nennt den Weg und trägt die Taste."""
    quelle = durchlauf["wartungKacheln"]["quelle"]
    assert quelle["pflegeLeer"] is True
    assert quelle["pflegeGrund"] == "Rest fehlt"
    ohne = quelle["fensterOhneRest"]
    assert ohne["grund"].startswith("Dafür fehlen die Betriebsstunden bis zur Reinigung.")
    assert ohne["tasten"] == ["Erledigt"]


def test_die_reinigung_einer_quelle_nennt_die_gezaehlte_laufzeit(durchlauf):
    """Der Rest beruht auf gezählter Laufzeit, nicht auf der Steuerung; „erledigt“ fragt erst nach."""
    mit = durchlauf["wartungKacheln"]["quelle"]["fensterMitRest"]
    assert "Rest nach gezählter Laufzeit" in mit["zeilen"]
    assert "Rest laut Steuerung" not in mit["zeilen"]
    assert mit["zeilen"][mit["zeilen"].index("Reinigung alle") + 1] == "1.000\u202fh"
    assert mit["erledigtFrage"] == "Der Zähler startet dann neu."
    assert mit["erledigtAufruf"] == [
        {"dienst": "button.press", "angaben": {"entity_id": "button.quelle_reinigung_erledigt"}}
    ]


KACHELN_BRENNSTOFF = ["Vorrat", "Vorratsbehälter", "Gewählter Brennstoff"]


def test_der_befuellgrad_lagerraum_weicht_dem_bekannten_vorrat(durchlauf):
    """Ohne Vorrat ist er die einzige Angabe zum Lager; mit Vorrat steht er im Fenster der Kachel."""
    wartung = durchlauf["wartungKacheln"]
    assert wartung["ohneVorrat"] == [*KACHELN_BRENNSTOFF, "Befüllgrad Lagerraum"]
    assert wartung["mitVorrat"]["kacheln"] == KACHELN_BRENNSTOFF
    assert wartung["mitVorrat"]["fenster"] is True


def test_der_brennstoffverbrauch_steht_bei_den_zaehlerstaenden(durchlauf):
    """Wer die Zählerstände ausgeblendet hat, behält den Verbrauch samt Stift beim Brennstoff."""
    wartung = durchlauf["wartungKacheln"]
    assert wartung["mitVorrat"]["beiZaehlern"] is True
    assert "Brennstoffverbrauch gesamt" in wartung["zaehlerVersteckt"]
    assert "Brennstoffverbrauch gesamt" in wartung["gemeinsamVersteckt"]


def test_die_ascheaustragung_steht_als_zeile_unter_der_pflege(durchlauf):
    """Sie läuft ohne Zutun: keine Kachel, kein Punkt; ein Tipp öffnet das Fenster."""
    mit = durchlauf["wartungKacheln"]["mitVorrat"]
    assert mit["pflege"] == ["Asche", "Kaminkehrer"]
    assert mit["pflegeRest"] == ""
    assert mit["selbst"][0] == "Läuft von selbst: Ascheaustragung"
    assert mit["selbst"][1].startswith("etwa am ")
    assert mit["selbstFenster"] == "Ascheaustragung"
    assert durchlauf["wartungKacheln"]["selbstOhneWert"] == 0


def test_ohne_auswertung_bleiben_in_der_wartung_die_listen(durchlauf):
    """„Zu tun“ steht hier nur wegen der anliegenden Meldung."""
    ohne = durchlauf["wartungKacheln"]["ohneAuswertung"]
    assert ohne["titel"] == [
        "Zu tun",
        "Restlaufzeiten",
        "Brennstoff",
        "Meldungen",
        "Weiteres",
        "Zählerstände",
        "Menüansicht",
    ]
    assert ohne["kacheln"] == 0


def test_im_blick_zeigt_ohne_eigene_wahl_vorrat_naechste_pflege_und_hinweise(durchlauf):
    """Die Karte steht hinter Schaubild und Systemstatus; die nächste Pflege hat die kürzeste Frist."""
    blick = durchlauf["imBlick"]
    assert blick["folge"] == ["Anlagenübersicht", "Systemstatus", "Im Blick"]
    assert blick["vorgabe"] == ["Vorrat", "Asche", "Räume am Ziel"]


def test_die_kachel_in_der_uebersicht_oeffnet_dasselbe_fenster(durchlauf):
    fenster = durchlauf["imBlick"]["fenster"]
    assert fenster == {"titel": "Vorrat", "taste": "In Übersicht zeigen", "an": "true"}


def test_der_schalter_der_uebersicht_zeigt_seinen_zustand(durchlauf):
    assert durchlauf["imBlick"]["fensterSchalter"] is True
    assert durchlauf["imBlick"]["abgewaehlt"]["schalter"] is False


def test_der_erste_klick_macht_aus_der_vorgabe_die_eigene_wahl(durchlauf):
    """Der abgewählte Eintrag fehlt, die übrigen der Vorgabe bleiben; gespeichert wird je Anlage."""
    ab = durchlauf["imBlick"]["abgewaehlt"]
    assert ab["taste"] == "In Übersicht zeigen"
    assert ab["an"] == "false"
    assert ab["kacheln"] == ["Asche", "Räume am Ziel"]
    assert ab["gesendet"]["type"] == "heatnexus/anordnung/einstellungen"
    [eigene] = ab["gesendet"]["einstellungen"]["im_blick"].values()
    assert [k.split("|")[1] for k in eigene] == ["pflege_asche", "raeume"]


def test_in_uebersicht_anzeigen_legt_einen_kennwert_dazu(durchlauf):
    gewaehlt = durchlauf["imBlick"]["gewaehlt"]
    assert gewaehlt["kacheln"] == ["Asche", "Räume am Ziel", "Vorlauf unter Soll"]
    assert gewaehlt["eigene"][-1] == "hk|vorlauf"


def test_im_blick_ohne_wahl_nennt_den_weg_und_fehlt_ohne_auswertung(durchlauf):
    blick = durchlauf["imBlick"]
    assert "In Übersicht zeigen" in blick["leer"]
    assert blick["ohneAuswertung"] is True
    assert blick["laedt"] == {"verborgen": False, "text": "Die Auswertung lädt …"}


def test_die_gruppen_der_auswertung_sind_felder_eines_rasters(durchlauf):
    """Je Gruppe ein Feld aus Name und Kacheln; der Verweis nimmt die ganze Zeile. Der Umlaut bleibt."""
    raster = durchlauf["befundGruende"]["raster"]
    assert [feld["teile"] for feld in raster] == [
        ["befund-gruppenname", "befund-kacheln"],
        ["zp-ohne-fenster"],
    ]
    assert [feld["ganz"] for feld in raster] == [False, True]
    assert durchlauf["befundGruende"]["name"] == "Hebebühne"


def test_ohne_tag_unter_der_rechengrenze_nennt_die_kachel_den_aussenfuehler(durchlauf):
    kurz, lang = durchlauf["befundGruende"]["aussen"]
    assert kurz == "Außenfühler misst zu warm"
    assert lang.startswith("Laut Außenfühler war es an keinem Heiztag kalt genug")


def test_der_waermespeicher_nennt_wie_viele_vergleichstage_noch_fehlen(durchlauf):
    gruende = durchlauf["befundGruende"]
    assert (
        gruende["speicher"] == "Das Hausmodell gilt erst nach 14 Vergleichstagen. Stand: 1 von 14."
    )
    assert gruende["ungenau"].startswith("Das Hausmodell weicht noch zu weit von der Messung ab.")


def test_am_abgas_zeigen_zahl_und_spur_denselben_abstand_zum_bezug(durchlauf):
    """Zahl und Spur der Kachel nennen den Anstieg gegen den Bezug nach der Reinigung."""
    abgas = durchlauf["befundGruende"]["abgas"]
    assert abgas["wert"] == "+5,2\u202fK"
    assert abgas["beisatz"] == "mehr als nach der Reinigung"
    assert abgas["tipp"] == "02.11.: +5,2\u202fK gegenüber dem Bezug"
    assert abgas["achse"] == "Abgas über dem Bezug nach der Reinigung, in K"


def test_ohne_reinigungsdatum_nennt_die_achse_die_ersten_tage(durchlauf):
    """Ohne eingetragene Reinigung bilden die ersten Tage den Bezug; die Achse sagt das."""
    assert (
        durchlauf["befundGruende"]["abgas"]["achseOhneDatum"]
        == "Abgas über dem Bezug der ersten Tage, in K"
    )


def test_das_bild_am_abgas_traegt_einheit_und_bezugslinie(durchlauf):
    """Im Fenster stehen die Messwerte je Tag; die Achse nennt die Einheit, die Linie den Bezug."""
    assert durchlauf["befundGruende"]["abgas"]["bild"] == ["73\u202fK", "Bezug 57,3\u202fK"]


# ---------------------------------------------------------------------------
# Störspeicher: die ganze Liste in der Übersicht und im Fenster der Wartung
# ---------------------------------------------------------------------------
def test_die_meldungsliste_steht_im_fenster_der_wartung(durchlauf):
    """Der erledigte Eintrag steht im Verlauf und trägt den Papierkorb; das Fenster zieht nach."""
    assert durchlauf["stoerspeicher"]["fensterKacheln"] == 1
    assert durchlauf["stoerspeicher"]["zeilen"] == 1
    assert durchlauf["stoerspeicher"]["muell"] == 1
    assert durchlauf["stoerspeicher"]["zeilenNachher"] == 0


def test_die_uebersicht_zeigt_die_ganze_meldungsliste(durchlauf):
    """Anliegendes und Erledigtes stehen in der Karte; ein neuer Stand kommt dort an."""
    uebersicht = durchlauf["stoerspeicher"]["uebersicht"]
    assert len(uebersicht["kacheln"]) == 1
    assert uebersicht["zeilen"] == 1
    assert uebersicht["zeilenNachher"] == 0


def test_eine_taste_loescht_alle_erledigten_eintraege(durchlauf):
    """Die Taste steht über dem Verlauf und ruft den Dienst am Sensor Störspeicher."""
    assert durchlauf["stoerspeicher"]["leeren"] == ["Erledigte löschen"]
    assert durchlauf["stoerspeicher"]["leerenAufruf"] == {
        "dienst": "heatnexus.meldungen_loeschen",
        "angaben": {"entity_id": "sensor.stoerspeicher"},
    }


def test_ein_anliegender_eintrag_wird_kachel_in_der_farbe_seiner_art(durchlauf):
    uebersicht = durchlauf["stoerspeicher"]["uebersicht"]
    assert uebersicht["kacheln"] == ["stoerspeicher-kachel fehler"]
    assert uebersicht["kachelTasten"] == ["Meldung zurücksetzen"]


def test_ein_anliegender_eintrag_im_stoerspeicher_ist_eine_stoerung(durchlauf):
    assert durchlauf["stoerspeicher"]["stoerungImKopf"] == "fehler"


def test_ohne_verbindung_steht_nicht_keine_stoerung(durchlauf):
    """Fehlt jeder Gerätezeile der Stand, weiß die Karte nicht, ob eine Störung ansteht."""
    assert durchlauf["stoerspeicher"]["meldungsstand"] == {
        "getrennt": "unbekannt",
        "teils": "ok",
        "ohneZeilen": "ok",
    }


def test_die_schwerste_anliegende_meldungsart_bestimmt_die_stufe(durchlauf):
    assert durchlauf["stoerspeicher"]["stufen"] == {
        "leer": "ok",
        "info": "info",
        "fehler": "fehler",
        "alarm": "alarm",
        "erledigt": "ok",
        "zeileOhneEintrag": "fehler",
        "zeileImSpeicher": "info",
        "infoOhneSpeicher": "info",
    }


def test_das_detail_zeigt_nur_die_erlaubten_tasten(durchlauf):
    """Ohne Erlaubnis kein Reset am Kessel; der neue Eintrag lässt sich zurücksetzen."""
    assert durchlauf["stoerspeicher"]["tasten"] == ["Schließen", "Meldung zurücksetzen"]


def test_das_detail_zeigt_hoechstens_eine_aktionstaste(durchlauf):
    """Mit Erlaubnis nur der Reset am Kessel; er schließt die Meldung mit. Sonst Zurücksetzen, dann Löschen."""
    varianten = durchlauf["stoerspeicher"]["tastenVarianten"]
    assert varianten["kessel"] == ["Schließen", "Störung am Kessel zurücksetzen"]
    assert varianten["beides"] == ["Schließen", "Meldung zurücksetzen"]
    assert varianten["erledigt"] == ["Schließen", "Löschen"]


def test_quittieren_ruft_den_dienst_mit_dem_eintrag(durchlauf):
    assert durchlauf["stoerspeicher"]["aufruf"] == {
        "dienst": "heatnexus.stoerung_quittieren",
        "angaben": {"entity_id": "sensor.stoerspeicher", "eintrag": 155},
    }


def test_wirkung_zeigt_eingriffe_komfort_und_spanne(durchlauf):
    text = durchlauf["befund"]["starts"]
    assert "Heizpause 14\u202fh · 3 Eingriffe" in text
    # Ohne Zähler im Archiv steht keine Zahl, auch keine 0.
    assert "kein Eingriff" in text
    assert "0 Eingriffe" not in text
    assert "3,5\u202fK·h je Woche" in text
    assert "−40 bis −24\u202f%" in text
    assert "bereinigt um den Ertrag der PV-Anlage" in text
    # Die Laufzeit liegt im Rauschen und erscheint nicht.
    assert "Laufzeit je Gradtag" not in text


def test_wirkung_ohne_belastbaren_wert_nennt_keinen_vergleich(durchlauf):
    text = durchlauf["befund"]["startsOhneWert"]
    assert "Noch kein Ergebnis" in text
    assert "4 Wochen, in denen die Automatik eingreift" in text
    assert "Starts je Gradtag" not in text
    assert "bis 5\u202f%" not in text
    assert "PV-Anlage" not in text


def test_zu_warme_raeume_nennen_die_abhilfe(durchlauf):
    assert "mehr als 1\u202fK über dem Ziel" in durchlauf["befund"]["zuWarm"]


def test_bei_einer_kalendergrenze_nennt_der_satz_keine_reststunden(durchlauf):
    """Gilt der Termin nach zwölf Monaten, widerspräche „noch 900 Stunden“ der Zahl „überfällig“."""
    assert "Stunden" not in durchlauf["befund"]["kalendergrenze"]
    assert "05.01.2026" in durchlauf["befund"]["kalendergrenze"]


def test_mehrere_raeume_stehen_gemittelt_in_der_legende_und_einzeln_im_bild(durchlauf):
    """Die Anteile mitteln die Räume wie der Kennwert; das Bild je Raum bleibt bei mehr als einem Raum."""
    text = durchlauf["befund"]["zuWarm"]
    assert "unter Ziel 5\u202f%" in text
    assert "Heizstunden300\u202fh" in text
    assert "sensor.a" in text and "sensor.b" in text


def test_das_automatik_abzeichen_zeigt_nur_abweichungen(durchlauf):
    """Im Programm bleibt der Heizkreis ohne Abzeichen; Sonnentag erscheint mit Kurzfassung und führt zur Automatik."""
    abzeichen = durchlauf["automatikAbzeichen"]
    assert abzeichen["imProgramm"] is True
    assert abzeichen["sonnentag"] == {
        "verborgen": False,
        "text": "Sonnentag · 19\u202f°C",
        "zustand": "sonnentag",
    }
    assert abzeichen["reiter"] == "automatik"
    assert abzeichen["ohne"] is True


def test_die_marke_am_heizkoerper_nimmt_klicks_an():
    """Keine Regel mit dem Klassennamen der Marke darf Klicks abschalten."""
    stil = (PANEL_JS.parent / "stil" / "automatik.js").read_text(encoding="utf-8")
    regeln = re.findall(r"([^{}]+)\{([^{}]*)\}", stil)
    marke = [(kopf.strip(), inhalt) for kopf, inhalt in regeln if "automatik-bildmarke" in kopf]
    assert [kopf for kopf, inhalt in marke if "pointer-events: none" in inhalt] == []
    # Eine eigene Anzeigeart dort hebt `[hidden]` bei gleicher Spezifität auf.
    eigene = [
        (kopf, inhalt) for kopf, inhalt in marke if "ha-icon" not in kopf and "[hidden]" not in kopf
    ]
    assert [kopf for kopf, inhalt in eigene if "display:" in inhalt] == []
    assert any(":hover" in kopf and "background-color" in inhalt for kopf, inhalt in marke)


def test_das_zeichen_der_marke_teilt_den_kasten_der_scheibe():
    """Gleicher Kasten und gerade Maße: Sonst runden Scheibe und Zeichen verschieden."""
    stil = (PANEL_JS.parent / "stil" / "automatik.js").read_text(encoding="utf-8")
    assert re.search(r"automatik-bildmarke ha-icon \{[^}]*inset: 0;[^}]*transform: scale\(", stil)
    assert "width: round(var(--bild-groesse), 2px)" in stil
    assert "@supports (width: round(1%, 2px))" in stil


def test_das_schaubild_zeigt_den_zustand_der_automatik(durchlauf):
    """Pille hinter dem Titel, Begründung darunter, Marke nur bei Eingriff oder Empfehlung.

    Im Programm greift die Automatik nicht ein; dann bleibt der Block ganz weg.
    """
    bild = durchlauf["automatikImBild"]
    assert bild["nachTitel"] is True
    assert bild["markeOeffnet"] is True
    # Ab zwei Kreisen bleibt die Titelzeile frei; jeder Kreis steht in einer eigenen Zeile.
    assert bild["zwei"] == {"imKopf": 0, "zeilen": 2}
    assert bild["pillen"] == 1
    assert bild["programm"]["pille"] is None
    assert bild["programm"]["grund"] is None
    assert bild["programm"]["marke"] is None
    assert bild["programm"]["block"] is False
    assert bild["sonnentag"]["pille"] == "Sonnentag · 19,5\u202f°C"
    assert bild["sonnentag"]["marke"] == "sonnentag"
    assert bild["sonnentag"]["tasten"] is False
    assert bild["empfehlung"] == {
        "pille": "Empfehlung · Sonnentag",
        "zustand": "empfehlung",
        "grund": "Sonnenquote 72 % – Absenkung vorgeschlagen.",
        "tasten": True,
        "marke": "empfehlung",
    }
    assert bild["gedrueckt"] == [
        {"dienst": "button.press", "angaben": {"entity_id": "button.hk_uebernehmen"}}
    ]
    assert bild["aus"]["pille"] is None and bild["aus"]["marke"] is None
    assert bild["reiter"] == "automatik"


def test_die_farben_der_beschriftung_stehen_als_felder_im_fenster(durchlauf):
    """Vorgegebene Felder wirken in jedem Browser; das eigene Farbfeld bleibt dazu erhalten."""
    assert durchlauf["beschriftungFarben"] == {
        "eigenesFeld": {
            "symbol": "mdi:eyedropper",
            "gewaehltVorher": False,
            "gewaehltDanach": True,
            "farbe": "#123456",
            "titel": "Eigene Farbe",
        },
        "knopf": "Zurücksetzen",
        "warnung": {"anfangsLesbar": True, "gleich": False, "dunkelAufHell": True},
        "name": {"titel": "Gelb", "aria": "Schriftfarbe: Gelb"},
        # Zwei für die Beschriftung, drei für die eigene Farbskala.
        "leisten": 5,
        "eigene": [1, 1, 1, 1, 1],
        "anfangs": ["#ffffff"],
        "nachKlick": ["#ffd166"],
        "vorschau": "#ffd166",
    }


def test_die_beschriftung_folgt_der_darstellung(durchlauf):
    """Eigene Farben färben Marken und Namen; ohne Wahl bleibt das Schaubild wie ausgeliefert."""
    farben = durchlauf["beschriftung"]
    assert farben["ausgeliefert"] == {"farben": {}, "grund": ""}
    assert farben["grund"] == "color-mix(in srgb, #ffffff 40%, transparent)"
    assert farben["schrift"] == "#ff69b4"
    assert farben["namePink"] is True
    assert farben["andererTextBleibt"] is True
    assert farben["nurSchrift"] == {"schrift": "#ff69b4"}


def test_der_kesselzustand_ersetzt_im_kopf_die_meldung_in_ordnung(durchlauf):
    """Kaminkehrer aktiv: Das Sonderabzeichen erscheint, „Anlage in Ordnung“ entfällt."""
    kopf = durchlauf["kesselzustandKopf"]
    assert kopf["kaminkehrer"]["ok"]["anzeige"] == "none"
    assert kopf["kaminkehrer"]["sonder"] == {
        "anzeige": "",
        "text": "Kaminkehrer aktiv",
        "symbol": "mdi:account-hard-hat",
    }


@pytest.mark.parametrize("fall", ["imBetrieb", "ohneBeschreibung"])
def test_ohne_besonderen_kesselzustand_bleibt_anlage_in_ordnung(durchlauf, fall):
    """Im Normalbetrieb und ohne Beschreibung vom Server bleibt nur das übliche Abzeichen."""
    kopf = durchlauf["kesselzustandKopf"][fall]
    assert kopf["ok"] == {"anzeige": "", "text": "Anlage in Ordnung"}
    assert kopf["sonder"]["anzeige"] == "none"


def test_meldung_und_kesselzustand_stehen_gemeinsam_im_kopf(durchlauf):
    """Liegt eine Meldung an, bleibt sie neben dem Kesselzustand sichtbar."""
    kopf = durchlauf["kesselzustandKopf"]["mitMeldung"]
    assert kopf["ok"] == {"anzeige": "", "text": "Fehler-Meldung anliegend"}
    assert kopf["sonder"]["anzeige"] == ""
    assert kopf["sonder"]["text"] == "Kaminkehrer aktiv"


def test_das_fenster_darstellung_beginnt_oben(durchlauf):
    """Der Fokus liegt auf „Schließen“ ganz unten; das Fenster darf dafür nicht nach unten scrollen."""
    assert durchlauf["darstellung"]["beimOeffnen"] == {"fokusOhneScrollen": True, "oben": True}


def test_die_helligkeit_ist_nur_bei_home_assistant_blass(durchlauf):
    assert durchlauf["darstellung"]["helligkeit"] == {
        "anfangs": {"aus": False, "grund": ""},
        "homeAssistant": {"aus": True, "grund": "Folgt dem Erscheinungsbild von Home Assistant"},
        "terrakotta": {"aus": False, "grund": ""},
        "windhager": {"aus": False, "grund": ""},
    }


def test_ein_gewaehlter_satz_geht_mit_seiner_helligkeit_zum_server(durchlauf):
    """Ein Satz allein gälte am Server als alter Wert und würde übersetzt.

    Gespeichert war Petrol aus der Zeit vor der Helligkeit, also dunkel; die Helligkeit bleibt dabei stehen.
    """
    assert durchlauf["darstellung"]["gesendet"] == [
        {"farbsatz": "heatnexus", "helligkeit": "dunkel"}
    ]


def test_das_mausrad_scrollt_nicht_die_seite_hinter_dem_fenster(durchlauf):
    """Am Ende der Liste und neben dem Fenster bleibt die Seite stehen; zurück scrollt das Fenster selbst."""
    assert durchlauf["darstellung"]["scrollen"] == {
        "amEndeWeiter": True,
        "amEndeZurueck": False,
        "daneben": True,
    }


def test_ein_fenster_reicht_den_schwung_nicht_weiter():
    """Auch Wischen am Handy scrollt am Ende der Liste nicht die Seite dahinter."""
    stil = (PANEL_JS.parent / "stil" / "dialog.js").read_text(encoding="utf-8")
    regel = stil[stil.index("  .dialog { max-height") :].split("}")[0]
    assert "overscroll-behavior: contain" in regel


def test_die_leiste_eines_fensters_bleibt_sichtbar():
    """Ein langes Fenster scrollt in sich; Schließen und Übernehmen kleben unten."""
    stil = (PANEL_JS.parent / "stil" / "dialog.js").read_text(encoding="utf-8")
    regel = stil[stil.index(".dialog:not(.automatik-dialog) > .dialog-leiste") :]
    regel = regel[: regel.index("}")]
    assert "position: sticky" in regel
    assert "bottom: -22px" in regel
    assert "overflow-y: auto" in stil[stil.index("  .dialog { max-height") :].split("}")[0]


def test_ohne_betriebswahl_gilt_von_mehreren_heizprogrammen_keines(durchlauf):
    """Sonst stünde das erste groß und im Heute-Streifen, ohne dass es belegt gilt."""
    assert durchlauf["ohneWahl"] == {"aktiv": None, "einzelnAktiv": True}


def test_der_vorlauf_hat_eine_eigene_rueckmeldung(durchlauf):
    assert durchlauf["vorlaufRueckmeldung"] == "sensor.vorlauf_1"


def test_der_minutentakt_bewegt_wert_und_jetzt_linie(durchlauf):
    """Montag 22:30: Das Programm bleibt derselbe Knoten, nur Text und Linie rücken."""
    uhr = durchlauf["uhr"]
    assert uhr["vorher"] == ["21\xa0°C", "Soll bis 22:00 Uhr"]
    assert uhr["nachher"] == ["16\xa0°C", "Soll bis morgen 06:00 Uhr"]
    assert uhr["gleicherKnoten"] is True
    assert uhr["linie"] == "93.75%"


def test_ohne_geltendes_programm_steht_die_betriebswahl(durchlauf):
    """Betriebswahl „Standby“: weder ein Heizprogramm noch das WW-Programm ist aktiv."""
    assert durchlauf["ohneProgramm"] == [
        ["Kein Programm aktiv", "Betriebswahl: Standby"],
        ["Nicht aktiv", "Betriebswahl: Standby"],
    ]


def test_ein_neuaufbau_behaelt_den_tastaturfokus(durchlauf):
    assert durchlauf["fokus"] == {"neuGezeichnet": True, "behalten": True}


# Der Systemstatus ab zwei Erzeugern: Kopfzeile je Erzeuger, auf- und zuklappbar.
ERZEUGER = Path(__file__).parent / "js" / "systemstatus-erzeuger.mjs"


@pytest.fixture(scope="module")
def erzeuger() -> dict:
    lauf = subprocess.run(
        ["node", str(ERZEUGER), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_die_kopfzeile_reiht_die_kopfwerte_mit_vorsatz(erzeuger):
    """Ein Wert ohne Zustand fällt weg, statt als „unavailable“ im Kopf zu stehen."""
    assert erzeuger["namen"] == ["AeroWIN", "BioWIN"]
    assert erzeuger["kopf_aero"] == "Heizen · 62\u202f% · COP 3.6"
    assert erzeuger["kopf_bio"] == "Standby"


def test_der_name_des_erzeugers_wird_nicht_uebersetzt(erzeuger):
    """Ein Gerätename wie „Wärmepumpe“ steht im Wörterbuch, gehört aber der Anlage."""
    assert erzeuger["namen_roh"] == [True, True]


def test_die_kopfwerte_stehen_nicht_noch_einmal_darunter(erzeuger):
    assert erzeuger["zeilen_aero"] == ["Starts"]
    assert erzeuger["oben"] == ["Außentemperatur"]


def test_die_regelung_steht_unter_den_erzeugern(erzeuger):
    """Heizkreise, Hybridmanager, SG Ready und zuletzt die Automatik."""
    assert erzeuger["regelung_nach_erzeugern"] is True
    assert erzeuger["regelung"] == [
        "Regelung",
        ["Heizkreise", "Heizen nach Programm"],
        ["Hybridmanager", "Eco-Betrieb · AeroWIN heizt"],
        ["SG Ready", "Normalbetrieb"],
        ["Automatik", "beobachten"],
    ]


def test_heizkreise_nennen_nur_abweichende_kreise(erzeuger):
    assert erzeuger["kreise_abweichend"] == "Kreis 2: sonnentag"


def test_ein_klick_auf_die_automatik_oeffnet_ihren_reiter(erzeuger):
    assert erzeuger["klick_automatik"] == ["automatik", True]


def test_ohne_regelung_kein_abschnitt(erzeuger):
    assert erzeuger["ohne_regelung"] == 0


def test_je_anlage_offen_unter_alle_zu(erzeuger):
    assert erzeuger["offen_je_anlage"] == [True, True]
    assert erzeuger["offen_unter_alle"] == [False, False]


def test_die_gemerkte_wahl_gilt_vor_der_vorgabe(erzeuger):
    assert erzeuger["gemerkt"] == [True, False]


def test_nur_ein_klick_wird_gespeichert(erzeuger):
    """Auch das Setzen beim Aufbau meldet „toggle“; das darf nichts schreiben."""
    assert erzeuger["ohne_klick_gespeichert"] == 0
    assert erzeuger["nach_klick"] == [{"erzeuger": {"anlage:aero": False}}]


def test_ein_wechsel_von_profil_oder_heizflaechen_behaelt_eigene_werte():
    quelle = (PANEL_JS.parent / "teile" / "einrichtung.js").read_text(encoding="utf-8")
    assert "{ profil: wahl.value }" in quelle
    assert "nachricht.eigene" not in quelle


KARTENHELFER = Path(__file__).parent / "js" / "verlauf-kartenhelfer.mjs"


def test_verlauf_laedt_die_kartenhelfer_ohne_vorher_geoeffnetes_dashboard():
    """Startet Home Assistant nicht in einem Dashboard, fehlen die Kartenhelfer zunächst; Diagramme laden in Sichtnähe."""
    lauf = subprocess.run(
        ["node", str(KARTENHELFER), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    assert len(json.loads(lauf.stdout)["faelle"]) == 9


@pytest.mark.parametrize("fall", ["stabil", "sammelt", "ohneSensor"])
def test_die_verbindung_zeigt_bei_gutem_zustand_keine_plakette(durchlauf, fall):
    assert durchlauf["verbindungPlakette"][fall]["anzeige"] == "none"


@pytest.mark.parametrize(
    ("fall", "text", "stufe"),
    [
        ("traege", "Verbindung: Träge · 430 ms", ["info"]),
        ("ueberlastet", "Verbindung: Überlastet · 430 ms", ["fehler"]),
        ("gestoert", "Verbindung: Gestört · 430 ms", ["fehler"]),
    ],
)
def test_die_verbindung_zeigt_eine_plakette_bei_problemen(durchlauf, fall, text, stufe):
    plakette = durchlauf["verbindungPlakette"][fall]
    assert plakette["anzeige"] == ""
    assert plakette["text"] == text
    assert plakette["stufe"] == stufe


@pytest.mark.parametrize(
    ("fall", "text", "stufe"),
    [
        ("stabil", "Verbindung: Stabil · 430 ms", []),
        ("sammelt", "Verbindung: Sammelt Daten · 430 ms", ["info"]),
        ("gestoert", "Verbindung: Gestört · 430 ms", ["fehler"]),
    ],
)
def test_auf_wunsch_steht_die_verbindung_immer_da(durchlauf, fall, text, stufe):
    plakette = durchlauf["verbindungImmer"][fall]
    assert plakette["anzeige"] == ""
    assert plakette["text"] == text
    assert plakette["stufe"] == stufe


def test_die_verbindung_steht_standardmaessig_immer_da(durchlauf):
    assert durchlauf["verbindungStandard"] == "immer"


def test_die_antwortzeit_laesst_sich_ausblenden(durchlauf):
    plakette = durchlauf["verbindungOhneZeit"]
    assert plakette["anzeige"] == ""
    assert plakette["text"] == "Verbindung: Stabil"


def test_das_fenster_darstellung_ordnet_die_wahlen_in_gruppen(durchlauf):
    darstellung = durchlauf["darstellung"]
    assert darstellung["ueberschriften"] == ["Aussehen", "Schaubild", "Übersicht", "Zeitprogramme"]
    assert darstellung["zeilen"][:8] == [
        "Farbsatz",
        "Kopfzeile",
        "Seitenleiste",
        "Bei wenig Platz",
        "Werte",
        "Beschriftung",
        "Meldungen und Verbindung",
        "Verbindung",
    ]


# ---------------------------------------------------------------------------
# Editor unter der Zeile
# ---------------------------------------------------------------------------
def test_die_zeile_oeffnet_den_editor_darunter(durchlauf):
    editor = durchlauf["zeileneditor"]
    assert (editor["vorher"], editor["offen"], editor["bleibt"]) == (False, True, True)


def test_speichern_schreibt_das_ganze_programm_mit_den_neuen_tagen(durchlauf):
    """Die Zeile Mo nimmt Samstag auf; Di–Fr und Sonntag behalten ihre Blöcke."""
    editor = durchlauf["zeileneditor"]
    arbeit = [{"time": "06:00", "value": 21}, {"time": "22:00", "value": 16}]
    assert editor["geschrieben"] == {
        "entity_id": "sensor.programm_1",
        "blocks": [
            {"weekdays": ["Tu", "We", "Th", "Fr"], "switch_points": arbeit},
            {"weekdays": ["Su"], "switch_points": [{"time": "07:30", "value": 21}]},
            {"weekdays": ["Mo", "Sa"], "switch_points": arbeit},
        ],
    }
    assert editor["zu"] is True


def test_die_automatik_einer_anlage_steht_in_ihrer_sprache(zwei_sprachen):
    """Der Reiter Automatik folgt der Anlage wie jeder andere Reiter."""
    nutzlast, ergebnis = zwei_sprachen
    ohne_namen = _ohne_namen(nutzlast["anlagen"][1])
    texte = [t for bereich in ergebnis["automatik"].values() for t in bereich]
    reste = sorted(t for t in texte if DEUTSCH_NEBEN_NL.search(ohne_namen(t)))
    assert texte
    assert not reste, f"Automatik der niederländischen Anlage noch deutsch: {reste}"


def test_unter_alle_steht_jeder_automatik_kreis_in_der_sprache_seiner_anlage(zwei_sprachen):
    nutzlast, ergebnis = zwei_sprachen
    ohne_namen = _ohne_namen(nutzlast["anlagen"][1])
    texte = ergebnis["automatikAlle"]["anlage"]
    reste = sorted(t for t in texte if DEUTSCH_NEBEN_NL.search(ohne_namen(t)))
    assert texte, "kein Heizkreis der niederländischen Anlage in ihrer Sprache"
    assert not reste, f"Automatik von Anlage B unter „Alle“ noch deutsch: {reste[:5]}"
    assert any(DEUTSCH.search(t) for t in ergebnis["automatikAlle"]["rahmen"])
    # Die Chip-Leiste bedient das Panel und spricht dessen Sprache.
    assert "Heizkreis wählen" in ergebnis["automatikAlle"]["rahmen"]


@pytest.mark.parametrize("reiter", ["uebersicht", "steuerung"])
def test_zahlen_vor_einer_einheit_stehen_mit_komma(durchlauf, reiter):
    """Ist- und Sollwert des Heizkreises kommen roh aus den Attributen der Klima-Entität."""
    # Die übrigen Zahlen formatiert Home Assistant; die Attrappe gibt sie roh zurück.
    # In der Kachel trennt der Stil Zahl und Einheit, in der Zeile ein schmales Leerzeichen.
    zahlen = [zahl.replace("\u202f", "") for zahl in durchlauf[reiter]["zahlen"]]
    assert "20,8°C" in zahlen
    assert "20.8°C" not in zahlen


def test_die_zahl_steht_mit_dem_dezimalzeichen_der_anlage(
    zwei_sprachen, aufteilung, tmp_path_factory
):
    """Niederländisch schreibt ein Komma, Englisch einen Punkt."""
    _, ergebnis = zwei_sprachen
    assert "20,8\u202f°C" in ergebnis["seite"]["anlage"]
    englisch = _sprachen_durchlauf(_in_sprachen(aufteilung, "en"), tmp_path_factory)
    assert "20.8\u202f°C" in englisch["seite"]["anlage"]
    assert "20,8\u202f°C" not in englisch["seite"]["anlage"]


def test_die_automatik_schreibt_zahlen_mit_dem_dezimalzeichen_der_anlage(
    zwei_sprachen, aufteilung, tmp_path_factory
):
    """Kennwerte, Tagesbild und Marken der Automatik folgen derselben Regel wie der Server."""
    _, ergebnis = zwei_sprachen
    komma = re.compile(r"\d,\d")
    niederlaendisch = [t for bereich in ergebnis["automatik"].values() for t in bereich]
    assert any(komma.search(t) for t in niederlaendisch)
    englisch = _sprachen_durchlauf(_in_sprachen(aufteilung, "en"), tmp_path_factory)
    texte = [t for bereich in englisch["automatik"].values() for t in bereich]
    # Gezeichnete Kurven stehen als SVG-Text da; ihre Koordinaten sind keine Zahlen zum Lesen.
    reste = sorted(t for t in texte if komma.search(t) and not t.startswith("<"))
    assert texte
    assert not reste, f"Dezimalkomma in der englischen Automatik: {reste}"


def test_die_uebersicht_beginnt_mit_dem_schaubild_ohne_heizungsuebersicht(durchlauf):
    """Am Handy steht das Schaubild oben; die Karte „Heizungsübersicht“ gibt es nicht mehr."""
    seite = durchlauf["uebersichtSeite"]
    assert seite["sichtbar"]["folge"][:2] == ["Anlagenübersicht", "Systemstatus"]
    assert "Heizungsübersicht" not in seite["sichtbar"]["folge"]
    assert seite["ohneBild"]["folge"][0] == "status"


def test_die_plaketten_stehen_ab_werk_im_systemstatus(durchlauf):
    sichtbar = durchlauf["uebersichtSeite"]["sichtbar"]
    assert (sichtbar["plakettenImBild"], sichtbar["plakettenImStatus"]) == (0, 1)


def test_nach_wahl_stehen_die_plaketten_ueber_dem_schaubild(durchlauf):
    gewaehlt = durchlauf["uebersichtSeite"]["ueberDemBild"]
    assert (gewaehlt["plakettenImBild"], gewaehlt["plakettenImStatus"]) == (1, 0)


def test_ohne_systemstatus_stehen_die_plaketten_ueber_dem_schaubild(durchlauf):
    seite = durchlauf["uebersichtSeite"]["ohneStatus"]
    assert (seite["plakettenImBild"], seite["plakettenImStatus"]) == (1, None)


def test_ohne_sichtbares_schaubild_stehen_die_plaketten_im_systemstatus(durchlauf):
    seite = durchlauf["uebersichtSeite"]
    assert seite["ausgeblendet"]["plakettenImBild"] is None
    assert seite["ausgeblendet"]["plakettenImStatus"] == 1
    assert seite["ohneBild"]["plakettenImStatus"] == 1


@pytest.mark.parametrize("fall", ["sichtbar", "ausgeblendet"])
def test_kein_wert_steht_doppelt_auf_der_seite(durchlauf, fall):
    """Schaubild, Systemstatus, Warmwasser und Heizkreise teilen sich die Werte; jeder steht genau einmal.

    Ausnahme: Die Kacheln zeigen Ist neben Soll und den Speicher, auch wenn das Schaubild denselben Fühler zeigt.
    """
    seite = durchlauf["uebersichtSeite"]
    kreise = seite[fall]["heizkreise"]
    assert kreise, "die Karte „Heizkreise“ fehlt im Durchlauf"
    assert all(kreis.startswith("climate.") for kreis in kreise), kreise
    bild = seite[fall]["bild"]
    speicher = [wert for wert in seite[fall]["speicher"] if wert not in bild]
    werte = bild + seite[fall]["status"] + seite[fall]["wasser"] + speicher + kreise
    assert len(werte) == len(set(werte)), sorted(w for w in werte if werte.count(w) > 1)
    assert all(werte.count(kennwert) == 1 for kennwert in seite["kennwerte"]), seite[fall]
    if fall == "sichtbar":
        assert seite[fall]["bild"], "das Schaubild zeigt keine Werte"


def test_ohne_schaubild_und_systemstatus_tragen_die_erste_karte_die_plaketten(durchlauf):
    seite = durchlauf["uebersichtSeite"]["ohneBildUndStatus"]
    assert seite["plakettenIn"] == [seite["folge"][0]], seite


def test_der_systemstatus_meldet_nichts_fehlendes_wenn_das_schaubild_alles_zeigt(durchlauf):
    seite = durchlauf["uebersichtSeite"]
    assert seite["statusAllesImBild"] is None
    assert "Keine Statuswerte gefunden." in seite["statusLeer"]


def test_der_schnellzugriff_zeigt_nur_die_vorgabe(durchlauf):
    """Ohne eigene Wahl zeigt der Schnellzugriff die Vorgabe, auch Tasten der Kesselkarte."""
    seite = durchlauf["uebersichtSeite"]
    assert seite["nurVorgabe"] == 1
    assert seite["ohneVorgabe"] is None
    assert "Serviceausbrand" in seite["sichtbar"]["schnell"]


def test_der_anlagenteil_im_schnellzugriff_steht_als_name_der_steuerung(durchlauf):
    """Der Titel wird übersetzt; der Name des Anlagenteils kommt von der Steuerung und bleibt roh."""
    teile = durchlauf["schnellzugriffTeil"]
    assert [t["roh"] for t in teile] == [["Heizkreis (1)"], ["Kessel 2"]]
    assert teile[0]["text"].startswith("Betriebswahl · Heizkreis (1)")


def test_der_rueckkehrpunkt_gilt_nur_fuer_seine_ladung(abbruch):
    """Ein alter Rückkehrpunkt stellte den Heizkreis sonst auf Standby."""
    assert "spätere Ladung: alter Rückkehrpunkt gilt nicht mehr" in abbruch["faelle"]
    assert "während der Ladung umgestellt: Betriebswahl bleibt" in abbruch["faelle"]
    assert "gescheiterter Abbruch: der nächste stellt zurück" in abbruch["faelle"]
    assert "Betriebswahl scheitert einmal: noch einmal gestellt" in abbruch["faelle"]
    assert "Antwort des Abschaltens verloren: Betriebswahl trotzdem zurück" in abbruch["faelle"]
