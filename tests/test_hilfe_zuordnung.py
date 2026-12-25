"""Welcher Erklärtext an welchem Feld steht und welche Karten der Hilfe-Reiter nennt.

Derselbe Name meint an verschiedenen Funktionen Verschiedenes: „Betriebswahl“
gibt es am Heizkreis, am Puffer, am Kessel und an der Wärmepumpe, jeweils mit
eigenen Werten. Ein Text gilt deshalb nur an der Adresse, für die er geschrieben ist.
"""

from __future__ import annotations

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def panel():
    from custom_components.heatnexus import panel as modul

    return modul


def entitaet(entity_id: str, name: str, adresse: str | None = None, **rest) -> dict:
    """Ein Registry-Eintrag in der Form, die `dashboard.anlagen_lesen` liefert."""
    return {
        "entity_id": entity_id,
        "name": name,
        "adresse": adresse,
        "kategorie": None,
        "bereich": entity_id.split(".")[0],
        "hat_wert": True,
        "wert": None,
        "state_class": None,
        **rest,
    }


def teil(name: str, fct_type: int, entitaeten: list) -> dict:
    return {
        "name": name,
        "id": f"geraet_{name}",
        "kennung": f"kennung_{name}",
        "anlage_id": "steuerung",
        "fct_type": fct_type,
        "rang": 0,
        "symbol": "mdi:fire",
        "entitaeten": entitaeten,
    }


def _daten(panel, *teile) -> dict:
    return panel.anlage_daten({"name": "Anlage", "teile": list(teile)})


def _text_zu(daten: dict, name: str) -> str:
    """Der Text, den der Hilfe-Reiter einem Feld gibt; leer, wenn er es nicht nennt."""
    return next((e["hilfe"] for e in daten["hilfe_liste"] if e["titel"] == name), "")


HEIZKREIS_BETRIEBSWAHL = entitaet("select.betriebswahl_hk", "Betriebswahl", "3/50")


def test_die_betriebswahl_des_puffers_bekommt_nicht_die_liste_des_heizkreises(panel):
    puffer = teil("Puffer", 16, [entitaet("select.betriebswahl_puffer", "Betriebswahl", "20/15")])

    daten = _daten(panel, puffer)

    taste = next(e for e in daten["schnellzugriff"] if e["entity"] == "select.betriebswahl_puffer")
    assert "Puffermodul" in taste["hilfe"]
    assert "Programm 1 bis 3" not in taste["hilfe"]
    assert not _text_zu(daten, "Betriebswahl")


def test_die_betriebswahl_des_heizkreises_behaelt_ihren_text(panel):
    heizkreis = teil(
        "Heizkreis",
        14,
        [entitaet("climate.heizkreis", "Heizkreis"), HEIZKREIS_BETRIEBSWAHL],
    )

    daten = _daten(panel, heizkreis)

    assert "Programm 1 bis 3" in daten["steuerung"]["heizkreise"][0]["betriebswahl_hilfe"]
    assert "Programm 1 bis 3" in _text_zu(daten, "Betriebswahl")


@pytest.mark.parametrize("bereich", ["number", "sensor"])
def test_behaglichkeitskorrektur_nur_mit_einsteller(panel, bereich):
    """Lehnt die Anlage das Schreiben ab, ist `3/58` ein Sensor, und die Zeile entfällt."""
    kennung = f"{bereich}.behaglichkeit"
    heizkreis = teil(
        "Heizkreis",
        14,
        [entitaet("climate.hk", "Heizkreis"), entitaet(kennung, "Behaglichkeitskorrektur", "3/58")],
    )

    kreis = _daten(panel, heizkreis)["steuerung"]["heizkreise"][0]

    assert kreis["dauerhaft"] == (kennung if bereich == "number" else None)
    # Die Hilfe nennt, welches Vorzeichen wärmt.
    assert ("Plus heizt den Heizkreis" in kreis["dauerhaft_hilfe"]) is (bereich == "number")


def test_die_betriebsphase_erklaert_nur_den_kessel(panel):
    kessel = teil("Kessel", 25, [entitaet("sensor.phase_kessel", "Betriebsphase", "2/1")])
    waermepumpe = teil(
        "Wärmepumpe",
        27,
        [
            entitaet("sensor.phase_wp", "Betriebsphase E-Heizung", "56/6"),
            entitaet("sensor.zustand", "Betriebszustand", "20/108"),
        ],
    )

    daten = _daten(panel, kessel, waermepumpe)

    assert "Vorspülen" in _text_zu(daten, "Betriebsphase")
    assert "„Brenner gesperrt“" in _text_zu(daten, "Betriebsphase")
    assert not _text_zu(daten, "Betriebsphase E-Heizung")
    assert not _text_zu(daten, "Betriebszustand")


def test_die_einmalladung_erklaert_keine_schwelle_fuer_pv_ueberschuss(panel):
    heizkreis = teil(
        "Heizkreis",
        14,
        [
            entitaet("switch.ww_einmalladung", "WW Einmalladung", "2/16"),
            entitaet("number.pv_ueberschuss", "PV-Überschuss für WW-Ladung", "59/111"),
        ],
    )

    daten = _daten(panel, heizkreis)

    assert "einmalig" in _text_zu(daten, "WW Einmalladung")
    assert not _text_zu(daten, "PV-Überschuss für WW-Ladung")


def test_die_eco_comfort_erklaerung_steht_an_der_befristeten_vorgabe(panel):
    heizkreis = teil(
        "Heizkreis",
        14,
        [
            entitaet("sensor.raum_ist", "Raumtemperatur Aktueller Wert", "0/1"),
            entitaet("number.raum_heiz", "Raumtemperatur Heizbetrieb", "3/51"),
            entitaet("number.eco_temperatur", "Eco/Comfort Temperatur", "3/4"),
            entitaet("number.eco_dauer", "Eco/Comfort Dauer", "2/10"),
        ],
    )

    daten = _daten(panel, heizkreis)

    assert "400 Minuten" in _text_zu(daten, "Eco/Comfort Temperatur")
    assert "400 Minuten" in _text_zu(daten, "Eco/Comfort Dauer")
    assert not _text_zu(daten, "Raumtemperatur Aktueller Wert")
    assert not _text_zu(daten, "Raumtemperatur Heizbetrieb")


def test_der_mischertext_gilt_nur_fuer_den_heizkreismischer(panel):
    heizkreis = teil("Heizkreis", 14, [entitaet("sensor.mischer", "Mischer", "1/21")])
    puffer = teil("Puffer", 16, [entitaet("sensor.rlhh", "Rücklaufhochhaltung Stellwert", "1/102")])

    daten = _daten(panel, heizkreis, puffer)

    assert "Vorlauftemperatur" in _text_zu(daten, "Mischer")
    assert not _text_zu(daten, "Rücklaufhochhaltung Stellwert")


def test_die_ladefreigabe_am_warmwasser_erklaert_die_einmalladung(panel):
    freigabe = entitaet(
        "select.ww_ladefreigabe", "WW-Ladefreigabe starten", "2/16", optionen={0: "Aus", 1: "Ein"}
    )
    ist = entitaet("sensor.ww_ist", "WW-Temperatur Aktueller Wert", "0/4")
    daten = _daten(panel, teil("Warmwasser", 2, [ist, freigabe]))

    taste = next(e for e in daten["schnellzugriff"] if e["entity"] == "select.ww_ladefreigabe")
    assert "einmalig" in taste["hilfe"]
    assert "einmalig" in _text_zu(daten, "WW-Ladefreigabe starten")


@pytest.mark.parametrize(
    ("speicher", "gezeigt"),
    [
        ({"betriebswahl": "select.ww"}, False),
        ({"ist": "sensor.ww"}, True),
        ({"taste": {"entity": "switch.ww"}}, True),
    ],
)
def test_die_warmwasserkarte_steht_nur_mit_kachel_oder_zeile_in_der_hilfe(panel, speicher, gezeigt):
    from custom_components.heatnexus.panel.hilfe import karte_vorhanden

    assert karte_vorhanden("Warmwasser", {"steuerung": {"warmwasser": speicher}}) is gezeigt
    weitere = {"steuerung": {"warmwasser": None, "warmwasser_weitere": [speicher]}}
    assert karte_vorhanden("Warmwasser", weitere) is gezeigt
    assert karte_vorhanden("Warmwasser", {"warmwasser": [{"entity": "sensor.soll"}]}) is True


def test_die_heizkurve_steht_nur_an_der_gemessenen_aussentemperatur(panel):
    heizkreis = teil(
        "Heizkreis",
        14,
        [
            entitaet("sensor.aussen", "Außentemperatur", "0/0"),
            entitaet("number.frostschutz", "Frostschutzgrenze Außentemperatur", "3/23"),
            entitaet("number.kuehlgrenze", "Kühlgrenze Aussentemperatur", "3/36"),
        ],
    )
    waermepumpe = teil(
        "AeroWIN",
        27,
        [
            entitaet("number.min_heizen", "Minimale Außentemperatur Heizen", "51/47"),
            entitaet("sensor.aussen_regelung", "Aussentemperatur Regelung", "52/10"),
        ],
    )

    daten = _daten(panel, heizkreis, waermepumpe)

    assert "Heizkurve" in _text_zu(daten, "Außentemperatur")
    for name in (
        "Frostschutzgrenze Außentemperatur",
        "Kühlgrenze Aussentemperatur",
        "Minimale Außentemperatur Heizen",
        "Aussentemperatur Regelung",
    ):
        assert not _text_zu(daten, name), name


def _silentmode(panel, optionen: dict) -> str:
    modus = entitaet("select.silent", "Silentmode", "50/11", optionen=optionen)
    daten = _daten(panel, teil("AeroWIN", 27, [modus]))
    assert daten["steuerung"]["waermepumpen"][0]["silentmode_hilfe"] == _text_zu(
        daten, "Silentmode"
    )
    return _text_zu(daten, "Silentmode")


def test_der_silentmode_nennt_nur_die_angebotenen_stufen(panel):
    zwei = _silentmode(panel, {0: "Aus", 1: "Mode 1"})
    drei = _silentmode(panel, {0: "Off", 1: "Mode 1", 2: "Mode 2"})

    assert "• Mode 1 — " in zwei
    assert "Mode 2" not in zwei
    assert "• Mode 2 — " in drei


def test_jede_kuerzung_des_silentmode_steht_im_woerterbuch():
    import json
    from pathlib import Path

    from custom_components.heatnexus.panel.hilfe import hilfe_zu

    sprachen = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "sprachen"
    texte = {
        hilfe_zu({"name": "Silentmode", "adresse": "50/11", "optionen": optionen})
        for optionen in ({0: "Aus", 1: "Mode 1"}, {0: "Aus", 2: "Mode 2"}, {0: "Aus", 1: "", 2: ""})
    }
    assert len(texte) == 3
    for sprache in ("en", "nl"):
        woerterbuch = json.loads((sprachen / f"{sprache}.json").read_text(encoding="utf-8"))
        assert all(text in woerterbuch for text in texte), sprache


# ---------------------------------------------------------------------------
# Karten im Hilfe-Reiter
# ---------------------------------------------------------------------------
def test_die_hilfe_einer_waermepumpe_nennt_keine_kesselkarten(panel):
    waermepumpe = teil(
        "AeroWIN",
        27,
        [entitaet("sensor.strom", "Stromverbrauch", "60/1", state_class="total_increasing")],
    )

    titel = {e["titel"] for e in _daten(panel, waermepumpe)["hilfe_liste"]}

    assert "Zählerstände" in titel
    for karte in ("Brennstoff", "Pflege", "Restlaufzeiten", "Kessel", "Wartung"):
        assert karte not in titel, karte


def test_die_hilfe_nennt_die_karte_lagerraum_wo_es_sie_gibt(panel):
    kessel = teil(
        "BioWIN",
        9,
        [entitaet("switch.befuellung", "Lagerraumbefüllung anfordern", "43/1")],
    )

    daten = _daten(panel, kessel)

    assert daten["steuerung"]["lagerraum"]
    assert "Lagerraum befüllen" in {e["titel"] for e in daten["hilfe_liste"]}


def test_brenner_sperren_nennt_den_frost(panel):
    """Die Sperre hält auch den Frostschutz des Kessels auf."""
    sperre = entitaet("select.brenner_sperren", "Brenner sperren", "39/90")
    assert "Frost" in _text_zu(_daten(panel, teil("BioWIN", 9, [sperre])), "Brenner sperren")


def test_der_handbetrieb_nennt_die_fussbodenheizung(panel):
    wahl = entitaet("select.betriebswahl", "Betriebswahl", "3/50")
    assert "Fußbodenheizung" in _text_zu(
        _daten(panel, teil("Heizkreis", 14, [wahl])), "Betriebswahl"
    )


@pytest.mark.parametrize(("adresse", "gezeigt"), [("58/38", True), ("3/50", False)])
def test_warmwasserkarte_zeigt_nur_die_eigene_betriebswahl(panel, adresse, gezeigt):
    """Die Auswahl des Heizkreises (`3/50`) bleibt auf dessen Karte."""
    from custom_components.heatnexus.panel.hilfe import karte_vorhanden

    daten = _daten(
        panel,
        teil(
            "Warmwasser",
            2,
            [
                entitaet("sensor.ww", "Warmwasser Ist-Temperatur", "0/4"),
                entitaet("button.laden", "Freigabe starten", "2/16"),
                entitaet("select.wahl", "Betriebswahl", adresse),
            ],
        ),
    )
    karte = daten["steuerung"]["warmwasser"]

    assert karte["betriebswahl"] == ("select.wahl" if gezeigt else None)
    assert ("geht auch in Standby" in karte["betriebswahl_hilfe"]) is gezeigt
    assert karte_vorhanden("Betriebswahl Warmwasser", daten) is gezeigt
