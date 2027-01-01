"""Lebenszyklus der Oberfläche in Node: Neuaufbau, Hörer, Zeitgeber, Dialoge, Tastatur."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "panel-lebenszyklus.mjs"


@pytest.fixture(scope="module")
def befund() -> dict:
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_der_neuaufbau_haeuft_keine_klickhoerer_an(befund):
    assert befund["klickhoererNachFuenfAufbauten"] <= 1


def test_gleiche_daten_loesen_keinen_neuaufbau_aus(befund):
    assert befund["neuaufbauBeiGleichenDaten"] is False


def test_fremde_entitaeten_loesen_keine_aktualisierung_aus(befund):
    assert befund["durchlaeufeBeiFremderEntitaet"] == 0


def test_gelesene_entitaeten_werden_je_bild_einmal_aktualisiert(befund):
    assert befund["durchlaeufeBeiGelesenerEntitaet"] == 1


def test_der_abbau_beendet_zeitgeber(befund):
    assert befund["zeitgeberNachAbbau"] == 0


def test_der_abbau_schreibt_die_wartende_anordnung(befund):
    assert befund["gespeichertBeimAbbau"] == 1


def test_zwei_reiter_kurz_nacheinander_werden_beide_gespeichert(befund):
    assert befund["zweiReiter"] == ["setzen uebersicht", "setzen wartung"]
    assert befund["gleicherReiter"] == ["setzen uebersicht"]


def test_zuruecksetzen_verwirft_nur_die_eigene_anordnung(befund):
    assert befund["andererZurueckgesetzt"] == ["setzen uebersicht", "zuruecksetzen wartung"]
    assert befund["selbstZurueckgesetzt"] == ["zuruecksetzen uebersicht"]


def test_das_stylesheet_wird_geteilt_und_nicht_neu_angelegt(befund):
    assert befund["stilknoten"] == 0
    assert befund["geteilteBoegen"] == 1
    assert befund["bogenGeteilt"] is True


def test_die_uebersicht_stapelt_erst_mit_eingetragenen_werten(befund):
    assert befund["stapelfolge"] == ["werte", "stapeln", "werte"]


def test_ein_fenster_hat_rolle_und_beschriftung(befund):
    assert befund["fensterRolle"] == ["dialog", "true"]
    assert befund["fensterBeschriftet"] is True


def test_ein_offenes_fenster_uebersteht_den_neuaufbau(befund):
    assert befund["fensterNachNeuaufbau"] == 1


def test_escape_schliesst_das_fenster_und_loest_den_hoerer(befund):
    assert befund["fensterNachEscape"] == 0
    assert befund["tastenhoerer"] == 0
    assert befund["fokusZurueck"] is True


def test_nach_einem_ha_dialog_wird_die_flaeche_einmal_neu_gezeichnet(befund):
    ergebnis = befund["nachDialog"]
    assert ergebnis["gleichDanach"] == "translateZ(0)"
    assert ergebnis["zweiBilderSpaeter"] == ""


def test_ein_eigenes_offenes_fenster_verhindert_das_neuzeichnen(befund):
    assert befund["nachDialog"]["beiEigenemFenster"] == ""


def test_der_abbau_meldet_den_dialoghoerer_ab(befund):
    assert befund["nachDialog"]["hoererNachAbbau"] == 1


def test_der_abbau_schliesst_offene_fenster(befund):
    assert befund["fensterNachAbbau"] == 0
    assert befund["tastenhoererNachAbbau"] == 0


def test_reiter_haben_roving_tabindex_und_flaeche(befund):
    assert befund["reiterTabindex"].count("0") == 1
    assert befund["reiterSteuernFlaeche"] is True
    assert befund["flaecheBeschriftet"] >= 1


def test_pfeiltaste_bewegt_den_fokus_im_reiter(befund):
    assert befund["pfeilFokus"] is True


def test_werkzeugmenue_oeffnet_und_schliesst_per_tastatur(befund):
    assert befund["menueOffen"] is True
    assert befund["menueFokus"] is True
    assert befund["menueNachEscape"] == [True, True]


def test_menutaste_steht_bei_jeder_seitenleiste_da(befund):
    """Am PC öffnet sie die eingeklappte Seitenleiste, am Handy die verdeckte."""
    assert befund["menuetaste"] == {"breit": "", "schmal": "", "versteckteLeiste": ""}


def test_anlagennamen_bleiben_wie_sie_sind(befund):
    assert befund["anlagenNamen"][1:] == ["Heizhaus", "Wohnhaus"]


def test_ein_neues_element_beginnt_auf_reiter_und_anlage_von_vorher(befund):
    assert befund["lageNachSeitenwechsel"] == {"reiter": "befund", "anlage": 1}


def test_nach_dem_aufbau_wird_die_flaeche_einmal_neu_gezeichnet(befund):
    assert befund["nachErstemAufbau"] == {
        "gleichNachAufbau": "",
        "erstesBild": "translateZ(0)",
        "danach": "",
    }


def test_ein_gesperrter_sitzungsspeicher_stoert_den_aufbau_nicht(befund):
    assert befund["gesperrterSpeicher"] == {"reiter": "uebersicht", "gebaut": True}


def test_nach_der_rueckkehr_der_app_wird_die_flaeche_neu_gezeichnet(befund):
    ergebnis = befund["nachRueckkehr"]
    assert ergebnis["beimVerstecken"] == ""
    assert ergebnis["beimZeigen"] == "translateZ(0)"
    assert ergebnis["zweiBilderSpaeter"] == ""
    assert ergebnis["nachPageshow"] == "translateZ(0)"
    assert ergebnis["hoererNachAbbau"] == 1


def test_ein_weiterer_aufbau_hebt_die_flaeche_nicht_an(befund):
    assert befund["zweiterAufbauHebtAn"] == ""


def test_eine_gemerkte_anlage_ausserhalb_der_liste_gilt_als_alle(befund):
    assert befund["anlageNachZuGrosserLage"] == -1


def test_die_reiterleiste_richtet_sich_ein_bild_spaeter_noch_einmal_aus(befund):
    assert befund["reiterAusrichtungen"] == 2


def test_beim_oeffnen_entsteht_die_oberflaeche_einmal(befund):
    """Anordnung und Linienwahl kommen kurz nach den Anlagendaten und lösen keinen zweiten Aufbau aus."""
    assert befund["oeffnen"]["beideDa"] == [1, 1, True]


def test_ohne_antwort_auf_die_anordnung_erscheint_die_oberflaeche_nach_kurzer_frist(befund):
    assert befund["oeffnen"]["haengt"] == [0, 1, 2, 1]
    assert befund["oeffnen"]["fehler"] == 1


def test_wer_beim_warten_geht_findet_die_oberflaeche_bei_der_rueckkehr(befund):
    assert befund["oeffnen"]["rueckkehr"] == [0, 1]


def test_eine_spaete_antwort_baut_ein_verlassenes_panel_nicht_neu_auf(befund):
    assert befund["hoererNachSpaeterAntwort"] == 0


def test_eine_nach_dem_verlassen_geoeffnete_ebene_wird_gleich_geschlossen(befund):
    ergebnis = befund["ebeneNachVerlassen"]
    assert ergebnis == {"offen": False, "gerufen": ["heatnexus/service/schliessen"]}


def test_nach_dem_neuaufbau_steht_der_fokus_an_derselben_stelle(befund):
    fokus = befund["fokusHalten"]
    assert fokus["gleicheStelle"] == "Vorlauf 41,0 °C"
    assert fokus["spaeterText"] == "Betriebswahl Eco", "Gesucht wird erst mit eingesetzten Werten"
    assert fokus["weg"] is True, "Ohne das Bedienelement gehört der Fokus auf den gewählten Reiter"
    assert fokus["maus"] is True, "Nach einem Mausklick springt kein Fokus"


def test_beim_anordnen_folgt_der_fokus_der_karte(befund):
    fokus = befund["fokusAnordnen"]
    assert fokus["vorn"] == ["Nach vorn: Heizkreis 2", "Nach hinten: Heizkreis 2"]
    assert fokus["hinten"] == ["Nach hinten: Heizkreis 2", "Nach vorn: Heizkreis 2"]
    assert fokus["breiter"][0] == "Breiter: Puffer"
    assert fokus["breiter"][-1] == "Schmaler: Puffer", "Am Rand geht der Fokus zur Gegenrichtung"
    assert fokus["schmaler"][-1] == "Breiter: Puffer"
    assert fokus["auge"] == ["Wieder einblenden: Heizkreis 1", "Ausblenden: Heizkreis 1"]
    assert fokus["maus"] is None, "Nach einem Mausklick springt kein Fokus"


def test_beim_anordnen_folgt_der_fokus_dem_reiter(befund):
    fokus = befund["fokusReiter"]
    assert fokus["links"] == ["Nach rechts: Steuerung", "Nach rechts: Steuerung"]
    assert fokus["auge"] == ["Einblenden: Verlauf", "Ausblenden: Verlauf"]


def test_beim_anordnen_kommt_die_verschobene_stelle_ins_bild(befund):
    """Ohne Animation, damit „Bewegung reduzieren“ gilt; die Maus rollt nichts."""
    assert befund["insBild"] == {
        "mitte": ["a|Heizkreis 2|nearest|auto", "vor|nearest|auto"],
        "rand": ["a|Heizkreis 2|nearest|auto", "nach|nearest|auto"],
        "reiter": ["reiter-verlauf|nearest|auto", "auge|nearest|auto"],
        "maus": 0,
    }


def test_ein_fenster_gibt_den_fokus_auch_nach_einem_neuaufbau_zurueck(befund):
    fokus = befund["fokusHalten"]
    assert fokus["nachFenster"] == "Vorlauf 32,0 °C"
    assert fokus["darstellungOffen"] == 1
    assert fokus["nachMenue"] is True


def test_die_rueckfrage_nennt_ihre_frage_und_nimmt_kein_gehaltenes_enter(befund):
    assert befund["rueckfrage"] == {"frageVerbunden": True, "enter": 0, "enterGehalten": 1}


def test_der_fokus_haelt_unter_der_klebenden_leiste(befund):
    assert befund["leistenhoehe"] == "180px"
    stil = (PANEL_JS.parent / "stil" / "allgemein.js").read_text(encoding="utf-8")
    assert "scroll-margin-top: var(--hn-leiste, 0px)" in stil
    seite = (PANEL_JS.parent / "stil" / "einstellungen.js").read_text(encoding="utf-8")
    assert ".es-seite { --hn-leiste: 76px;" in seite, "Auch der Kopf der Einstellungen klebt"
