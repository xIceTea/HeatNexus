"""Puffermodul: Karte mit Betriebswahl in der Steuerung."""

from __future__ import annotations

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


def _e(
    entity_id: str, name: str, adresse: str | None = None, schluessel: str | None = None
) -> dict:
    return {
        "entity_id": entity_id,
        "name": name,
        "bereich": entity_id.split(".")[0],
        "hat_wert": True,
        "adresse": adresse,
        "schluessel": schluessel,
        "kategorie": None,
    }


WAHL = _e("select.wahl", "Betriebswahl", "20/15", "buffer_mode_selection")


def _teil(fct: int, *entitaeten: dict, name: str = "Puffer") -> dict:
    return {"id": f"geraet-{fct}", "name": name, "fct_type": fct, "entitaeten": list(entitaeten)}


def _karten(*teile: dict) -> list[dict]:
    from custom_components.heatnexus.panel.steuerung import steuerung

    return steuerung({"teile": list(teile)})["puffer"]


@pytest.mark.parametrize("fct", [15, 16, 21])
def test_puffermodul_mit_betriebswahl_bekommt_eine_karte(fct):
    karten = _karten(_teil(fct, WAHL))

    assert [k["id"] for k in karten] == [f"geraet-{fct}"]
    assert karten[0]["titel"] == "Puffer"
    assert karten[0]["betriebswahl"] == "select.wahl"


def test_ohne_betriebswahl_keine_karte():
    oben = _e("sensor.oben", "Puffertemperatur oben", "0/15", "buffer_top")
    # Ohne Schreibrecht ist die Betriebswahl nur ein Sensor und keine Bedienung.
    als_sensor = _e("sensor.wahl", "Betriebswahl", "20/15", "buffer_mode_selection")

    assert _karten(_teil(16, oben), _teil(15, als_sensor)) == []


def test_kaskade_bekommt_keine_pufferkarte():
    assert _karten(_teil(4, WAHL, name="Kaskade")) == []


def test_karte_nimmt_die_werte_des_moduls():
    karte = _karten(
        _teil(
            15,
            WAHL,
            _e("sensor.art", "Betriebsart", "2/9", "operating_mode"),
            _e("binary_sensor.ladung", "Pufferladung", "2/9", "buffer_charging"),
            _e("sensor.oben", "Puffertemperatur oben", "0/15", "buffer_top"),
            _e("sensor.mitte", "Puffertemperatur mitte", "0/17", "buffer_middle"),
            _e("sensor.unten", "Puffertemperatur unten", "0/16", "buffer_bottom"),
            _e("sensor.grad", "Puffer-Beladegrad", "23/87", "buffer_charge_level"),
            _e("sensor.anforderung", "Anforderung an den Kessel", "1/7"),
            _e("sensor.pumpe", "Pufferladepumpe Drehzahl", "22/50"),
        )
    )[0]

    assert karte["betriebsart"] == "sensor.art"
    assert karte["laedt"] == "binary_sensor.ladung"
    assert karte["oben"] == "sensor.oben"
    assert karte["beladegrad"] == "sensor.grad"
    assert karte["zeilen"] == [
        {"entity": "sensor.mitte", "titel": "Puffer mitte"},
        {"entity": "sensor.unten", "titel": "Puffer unten"},
        {"entity": "sensor.anforderung", "titel": "Anforderung an den Kessel"},
        {"entity": "sensor.pumpe", "titel": "Pufferladepumpe Drehzahl"},
    ]


def test_fehlende_werte_fallen_weg():
    karte = _karten(
        _teil(
            16,
            WAHL,
            _e("sensor.oben", "Puffer oben Temperatur (TPE)", "21/65", "buffer_top"),
            _e("sensor.programm", "Zeitprogramm", "4/82"),
            _e("sensor.pumpe", "Pufferladepumpe Drehzahl", "1/22", "buffer_charge_pump"),
            _e("sensor.soll", "Kesseltemperatur Soll", "1/7"),
        )
    )[0]

    assert karte["betriebsart"] is None
    assert karte["laedt"] is None
    assert karte["beladegrad"] is None
    # `1/7` behält den Namen, den die Baureihe ihm gibt.
    assert karte["zeilen"] == [
        {"entity": "sensor.soll", "titel": "Kesseltemperatur Soll"},
        {"entity": "sensor.programm", "titel": "Zeitprogramm"},
        {"entity": "sensor.pumpe", "titel": "Pufferladepumpe Drehzahl"},
    ]


def test_betriebswahl_hat_eine_erklaerung_jeder_betriebsart():
    from custom_components.heatnexus.helpers import enum_texte

    hilfe = _karten(_teil(16, WAHL))[0]["betriebswahl_hilfe"]

    for text in enum_texte({"enum": "20/15"}).values():
        assert f"• {text} — " in hilfe


def test_die_erklaerung_steht_im_hilfe_reiter_nur_mit_pufferkarte():
    from custom_components.heatnexus.panel.hilfe import karte_vorhanden

    mit = {"steuerung": {"puffer": _karten(_teil(16, WAHL))}}
    ohne = {"steuerung": {"puffer": _karten(_teil(4, WAHL, name="Kaskade"))}}

    assert karte_vorhanden("Betriebswahl Puffer", mit)
    assert not karte_vorhanden("Betriebswahl Puffer", ohne)
