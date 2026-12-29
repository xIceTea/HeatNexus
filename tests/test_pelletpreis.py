"""Pelletpreis: Felder der Einstellungen, Folge des Speicherns und die Gruppe im Fenster des Vorrats."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

from .conftest import requires_ha
from .test_einstellungen_befehle import (
    PLUS,
    _dialog,
    _eintrag,
    _je_kennung,
    _lesen,
    _speichern,
)

WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "pelletpreis.mjs"
PREIS = "input_number.pelletpreis"
FELDER = ["pelletpreis_entitaet", "pelletpreis_einheit", "pelletpreis_vorlauf"]


@pytest.fixture
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


@pytest.fixture
def pelletlager(monkeypatch):
    """Der Brennstoff des ersten Kessels, wie ihn die Steuerung meldet."""
    from custom_components.heatnexus import lagersensor_felder

    kessel = {"/1/60/0": "pellets"}
    monkeypatch.setattr(lagersensor_felder, "kessel_von", lambda _c: dict(kessel))
    return kessel


@requires_ha()
@pytest.mark.usefixtures("_eigene_integration")
async def test_die_felder_stehen_im_eigenen_bereich(hass, hass_ws_client, pelletlager):
    await _eintrag(hass, PLUS)
    felder = _je_kennung((await _lesen(hass, hass_ws_client))["alle"])
    assert all(felder[k]["erklaerung"] for k in FELDER)
    preis = {k: f for k, f in felder.items() if f["bereich"] == "pelletpreis"}
    assert list(preis) == FELDER
    entitaet, einheit, vorlauf = preis.values()
    assert entitaet["grenzen"]["domain"] == ["sensor", "number", "input_number"]
    assert entitaet["stand"] == {
        "faktoren": {"eur/t": 1.0, "eur/kg": 1000.0, "€/t": 1.0, "€/kg": 1000.0},
        "offen": ["", "eur", "€"],
        "vergleich": None,
    }
    assert [a["wert"] for a in einheit["auswahl"]] == ["t", "kg"]
    assert (vorlauf["wert"], vorlauf["grenzen"]["min"], vorlauf["grenzen"]["max"]) == (14, 0, 90)


@requires_ha()
@pytest.mark.usefixtures("_eigene_integration")
@pytest.mark.parametrize("eingetragen", [False, True])
async def test_ohne_pelletlager_fehlen_sie_solange_nichts_eingetragen_ist(
    hass, hass_ws_client, pelletlager, eingetragen
):
    pelletlager["/1/60/0"] = "hackgut"
    eintrag = await _eintrag(hass, PLUS)
    if eingetragen:
        hass.config_entries.async_update_entry(
            eintrag, options={**eintrag.options, "pelletpreis_entitaet": PREIS}
        )
    felder = _je_kennung((await _lesen(hass, hass_ws_client))["alle"])
    assert set(FELDER).issubset(felder) is eingetragen


@requires_ha()
@pytest.mark.usefixtures("_eigene_integration")
async def test_speichern_gilt_sofort_und_laesst_vorgaben_weg(hass, hass_ws_client, pelletlager):
    eintrag = await _eintrag(hass, PLUS)
    # Das erste Speichern schreibt Intervall und Sprache aus und lädt deshalb einmal neu.
    await _speichern(hass, hass_ws_client, eintrag, alle={"hilfe": False})
    werte = {"pelletpreis_entitaet": PREIS, "pelletpreis_einheit": "t", "pelletpreis_vorlauf": 21}
    antwort = await _speichern(hass, hass_ws_client, eintrag, alle=werte)
    assert antwort["result"]["folge"] == "sofort"
    assert {k: eintrag.options.get(k) for k in FELDER} == werte

    leer = {"pelletpreis_entitaet": None, "pelletpreis_einheit": None, "pelletpreis_vorlauf": 14}
    await _speichern(hass, hass_ws_client, eintrag, alle=leer)
    assert not set(FELDER) & set(eintrag.options)


@requires_ha()
@pytest.mark.usefixtures("_eigene_integration")
async def test_der_dialog_speichert_dasselbe(hass, pelletlager):
    eintrag = await _eintrag(hass, PLUS)
    eingabe = {"update_interval": 60, "pelletpreis_entitaet": PREIS, "pelletpreis_vorlauf": 30}
    await _dialog(hass, eintrag, "allgemein", eingabe)
    assert eintrag.options["pelletpreis_entitaet"] == PREIS
    assert eintrag.options["pelletpreis_vorlauf"] == 30


@requires_ha()
async def test_der_waechter_der_optionen_rechnet_den_bestelltag_neu(hass, monkeypatch):
    """Der Sensor schreibt seinen Zustand nur mit einem neuen Stand; neu geladen wird dafür nichts."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    import custom_components.heatnexus as hn
    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, options={"sprache": "de", "pelletpreis_vorlauf": 30})
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"optionen": {"sprache": "de"}, "coordinators": {}}
    gerechnet = []
    monkeypatch.setattr(befund_holen(hass), "neu_rechnen", gerechnet.append)
    await hn._async_options_updated(hass, eintrag)
    assert gerechnet == [eintrag]


@pytest.fixture(scope="module")
def faelle() -> list[str]:
    if shutil.which("node") is None:
        pytest.skip("node nicht vorhanden")
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)["faelle"]


@pytest.mark.parametrize(
    "fall",
    [
        "Fenster: vier Zeilen mit Abstand, Spanne, Kosten und Bestelltag",
        "Fenster: günstiger, gleich und ohne Lieferung mit Preis",
        "Fenster: vergangener Bestelltag steht als vorbei da",
        "Fenster: ohne Werte keine Gruppe",
        "Fenster: andere Währung",
        "Einstellungen: erkannte Einheit braucht keine Wahl",
        "Einstellungen: nur „€“ verlangt die Wahl",
        "Einstellungen: fremde Einheit nennt den Grund",
        "Einstellungen: warum der Vergleich fehlt",
    ],
)
def test_pelletpreis_im_panel(faelle, fall):
    assert fall in faelle
