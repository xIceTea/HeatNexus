"""Zwei Geräte gleicher Art: Jeder Kessel mit Lagerraum und jedes Warmwasser bekommt seine Karte."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from .anlagenkatalog import Nachspiel
from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from .test_anlagenkatalog_ha import _abbauen, _einrichten


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


class ZweiKessel(Nachspiel):
    """Die Testanlage mit einem zweiten Kessel gleicher Bauart an Knoten 61."""

    def __init__(self, name: str) -> None:
        """Knoten 60 mit allen Antworten unter der neuen Nummer wiederholen."""
        super().__init__(name)
        knoten = next(k for k in self.daten["struktur"] if k["nodeId"] == 60)
        self.daten["struktur"].append(knoten | {"nodeId": 61, "neuronId": "ZWEITERKESSEL"})
        for liste in (self.funktionen, self.einzel, self.daten["objekte"], self.daten["endpunkte"]):
            for pfad in [p for p in liste if "/1/60/" in p]:
                zweiter = json.dumps(liste[pfad]).replace("/1/60/", "/1/61/")
                liste[pfad.replace("/1/60/", "/1/61/")] = json.loads(zweiter)


async def _steuerung(hass, anlage: str, sprache: str | None = None) -> tuple[dict, dict]:
    """Die Karten des Reiters „Steuerung“ und je Entität ihr Gerät."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.panel import panel_daten

    eintrag = await _einrichten(hass, anlage, "betreiber", sprache)
    try:
        eintraege = er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
        geraet = {e.entity_id: e.device_id for e in eintraege}
        return panel_daten(hass)["anlagen"][0]["steuerung"], geraet
    finally:
        await _abbauen(hass, eintrag)


def _geraete(wert, geraet: dict) -> set[str]:
    """Die Geräte aller Entitäten, die eine Karte nennt."""
    if isinstance(wert, dict):
        return set().union(*(_geraete(v, geraet) for v in wert.values()))
    if isinstance(wert, list):
        return set().union(*(_geraete(v, geraet) for v in wert))
    return {geraet[wert]} if isinstance(wert, str) and wert in geraet else set()


async def test_jedes_warmwasser_der_herstellerliste_bekommt_seine_karte(hass):
    """Ein Heizkreis mit Speicher und zwei Warmwassermodule; das Hygienemodul lädt nicht selbst."""
    steuerung, geraet = await _steuerung(hass, "herstellerliste")

    karten = [steuerung["warmwasser"], *steuerung["warmwasser_weitere"]]
    assert [k["anlagenteil"] for k in karten] == ["Funktion 14-1", "Funktion 2-2", "Funktion 2-3"]
    assert [k["betriebswahl"] for k in karten] == [
        None,
        "select.anlage_funktion_2_2_betriebswahl",
        "select.anlage_funktion_2_3_betriebswahl",
    ]
    assert all(k["taste"] and k["laden_temperatur"] for k in karten)
    # Keine Karte liest oder schreibt am Gerät einer anderen.
    je_karte = [_geraete(k, geraet) for k in karten]
    assert all(len(g) == 1 for g in je_karte)
    assert len(set().union(*je_karte)) == 3
    assert [{k["id"]} for k in steuerung["warmwasser_weitere"]] == je_karte[1:]


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
async def test_jeder_kessel_bekommt_seine_lagerraumkarte(hass, sprache):
    with patch(f"{_einrichten.__module__}.Nachspiel", ZweiKessel):
        steuerung, geraet = await _steuerung(hass, "purowin-uml-puffer", sprache)

    karten = [steuerung["lagerraum"], *steuerung["lagerraum_weitere"]]
    # Gleich benannte Kessel unterscheidet die Nummer; der Name kommt von der Anlage.
    assert [k["anlagenteil"] for k in karten] == ["Funktion 25-0 1", "Funktion 25-0 2"]
    je_karte = [_geraete(k, geraet) for k in karten]
    assert all(len(g) == 1 for g in je_karte)
    assert je_karte[0] != je_karte[1]
    assert je_karte[1] == {karten[1]["id"]}
    assert all(k["abbrechen"] and k["zustand_an"] and len(k["zeilen"]) >= 3 for k in karten)
    # Die festen Texte beider Karten stehen in der Sprache der Anlage.
    assert karten[0]["frage"] == karten[1]["frage"]
    assert (karten[1]["titel_abbrechen"] == "Befüllung beenden") is (sprache == "de")


@pytest.mark.parametrize("anlage", ["purowin-uml-puffer", "duowin", "biowin-1403"])
async def test_ein_geraet_behaelt_seine_karte_ohne_zusatz(hass, anlage):
    """Drei Heizkreise mit Auslöser, aber nur ein Speicher: Es bleibt bei einer Karte."""
    steuerung, _ = await _steuerung(hass, anlage)

    assert steuerung["warmwasser_weitere"] == steuerung["lagerraum_weitere"] == []
    for karte in (steuerung["warmwasser"], steuerung["lagerraum"]):
        assert karte is None or not {"id", "anlagenteil"} & karte.keys()


def _e(entity_id: str, name: str, adresse: str | None = None) -> dict:
    return {
        "entity_id": entity_id,
        "name": name,
        "bereich": entity_id.split(".")[0],
        "hat_wert": True,
        "adresse": adresse,
        "kategorie": None,
    }


def _modul(name: str, *, ausloeser: bool = True, soll: bool = True) -> dict:
    kurz = name.lower()
    entitaeten = [
        _e(f"sensor.{kurz}_ist", "WW-Temperatur Aktueller Wert", "0/4"),
        _e(f"select.{kurz}_wahl", "Betriebswahl", "58/38"),
    ]
    if ausloeser:
        entitaeten.append(_e(f"select.{kurz}_start", "Freigabe starten", "2/16"))
    if soll:
        entitaeten.append(_e(f"sensor.{kurz}_soll", "WW-Temperatur Sollwert", "1/4"))
    return {"id": f"geraet-{kurz}", "name": name, "fct_type": 2, "entitaeten": entitaeten}


def _karten(*teile: dict) -> list[dict]:
    from custom_components.heatnexus.panel.steuerung import steuerung

    fertig = steuerung({"teile": list(teile)})
    return [fertig["warmwasser"], *fertig["warmwasser_weitere"]]


def test_eine_karte_borgt_keinen_wert_vom_anderen_modul():
    nord, sued = _karten(_modul("Nord", soll=False), _modul("Süd"))

    assert (nord["anlagenteil"], nord["soll"]) == ("Nord", None)
    assert (sued["anlagenteil"], sued["soll"]) == ("Süd", "sensor.süd_soll")


def test_gesperrte_freigabe_laesst_die_betriebswahl_stehen():
    """Vorn steht das Modul, über das der Schnellzugriff lädt; das andere behält seine Betriebswahl."""
    sued, nord = _karten(_modul("Nord", ausloeser=False), _modul("Süd"))

    assert (sued["anlagenteil"], sued["laden"]) == ("Süd", "select.süd_start")
    assert (nord["betriebswahl"], nord["taste"]) == ("select.nord_wahl", None)


def test_ein_modul_neben_dem_heizkreis_ohne_speicher_bleibt_eine_karte():
    """Der Heizkreis führt den Auslöser, das Modul den Istwert: ein Warmwasser, eine Karte."""
    kreis = {
        "id": "hk",
        "name": "HK",
        "fct_type": 14,
        "entitaeten": [_e("switch.hk", "WW Einmalladung", "2/16")],
    }
    karten = _karten(kreis, _modul("Nord", ausloeser=False))

    assert len(karten) == 1
    assert "anlagenteil" not in karten[0]


def test_die_erklaerung_der_betriebswahl_gilt_auch_fuer_die_zweite_karte():
    from custom_components.heatnexus.panel import _ohne_hilfe
    from custom_components.heatnexus.panel.hilfe import karte_vorhanden

    karte = {"betriebswahl": "select.b", "betriebswahl_hilfe": "Text", "taste": {"hilfe": "Text"}}
    steuerung = {
        "warmwasser": {"betriebswahl": None},
        "warmwasser_weitere": [karte],
        "lagerraum": {"hilfe": "Text"},
        "lagerraum_weitere": [{"hilfe": "Text"}],
    }
    assert karte_vorhanden("Betriebswahl Warmwasser", {"steuerung": steuerung})
    assert not karte_vorhanden("Betriebswahl Warmwasser", {"steuerung": {"warmwasser": None}})

    _ohne_hilfe({"steuerung": steuerung})
    assert "hilfe" not in json.dumps(steuerung)
