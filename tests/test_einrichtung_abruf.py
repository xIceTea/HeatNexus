"""Abruf in den Optionen: Profil, am InfoWIN Touch mit Laufzeit, Untergrenze des Intervalls."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from .anlagenkatalog import erkennen
from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():
    from custom_components.heatnexus import abrufwahl
    from custom_components.heatnexus.client.abrufumfang import frische
    from custom_components.heatnexus.const import (
        CONF_ABRUF,
        CONF_LAUFZEIT,
        CONF_PROFIL,
        CONF_UPDATE_INTERVAL,
        LAUFZEITEN_TAGE,
        PROFIL_SCHONGANG,
        PROFIL_STANDARD,
    )

HOST = "192.0.2.10"
TOUCH = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
OHNE_TOUCH = {"device": "MB6621", "version": "0.10.8"}


async def _optionen(geraeteinfo: dict, monkeypatch):
    """Optionsdialog mit geladener Touch-Nachbildung, ohne laufendes Home Assistant."""
    from custom_components.heatnexus.config_flow import WindhagerOptionsFlow

    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = dict(geraeteinfo)
    coordinator = SimpleNamespace(client=client, _takt=60, protokoll=None)
    eintrag = SimpleNamespace(options={}, runtime_data={"coordinators": {HOST: coordinator}})
    optionen = WindhagerOptionsFlow()
    optionen.hass = None
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))
    return optionen


def _feld(felder: dict, name: str):
    return next((k for k in felder if k == name), None)


def _beschriftungen(felder: dict, name: str) -> list[str]:
    return [o["label"] for o in felder[_feld(felder, name)].config["options"]]


async def test_am_touch_ist_der_schongang_vorgewaehlt(monkeypatch):
    felder = (await _optionen(TOUCH, monkeypatch))._abruffeld(HOST)
    assert _feld(felder, CONF_ABRUF).default() == "schongang_60"


async def test_ohne_touch_ist_der_standard_vorgewaehlt(monkeypatch):
    felder = (await _optionen(OHNE_TOUCH, monkeypatch))._abruffeld(HOST)
    assert _feld(felder, CONF_PROFIL).default() == PROFIL_STANDARD


async def test_die_laufzeit_gibt_es_nur_am_touch(monkeypatch):
    felder = (await _optionen(OHNE_TOUCH, monkeypatch))._abruffeld(HOST)
    assert [str(k) for k in felder] == [CONF_PROFIL]
    assert not any("Tage" in text for text in _beschriftungen(felder, CONF_PROFIL))

    neu: dict = {}
    abrufwahl.uebernehmen({}, neu, PROFIL_SCHONGANG, PROFIL_STANDARD)
    assert neu == {CONF_PROFIL: PROFIL_SCHONGANG}


async def test_jede_zeile_am_touch_nennt_drei_angaben_zur_frische(monkeypatch):
    felder = (await _optionen(TOUCH, monkeypatch))._abruffeld(HOST)
    zeilen = _beschriftungen(felder, CONF_ABRUF)
    assert len(zeilen) == len(LAUFZEITEN_TAGE) + 1
    for zeile in zeilen[:-1]:
        for angabe in ("Messwerte", "Betriebswerte", "Einstellwerte"):
            assert angabe in zeile, zeile
    assert "Messwerte" in zeilen[-1] and "Einstellwerte" in zeilen[-1]


@pytest.mark.parametrize("tage", [14, 120])
async def test_das_budget_haelt_die_kuerzeste_und_die_laengste_laufzeit(tage):
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = dict(TOUCH)
    anfragen = client.abrufumfang_im_profil(PROFIL_SCHONGANG)["anfragen_je_durchlauf"]

    werte = frische(anfragen, tage, 60)

    assert werte["laufzeit_gehalten"] is True
    assert werte["tage_bis_hinweis"] >= tage - 0.1
    assert werte["messwerte_s"] < werte["betriebswerte_s"] < werte["einstellwerte_s"]


def test_eine_unveraenderte_wahl_schreibt_die_vorgabe_nicht_fest():
    # Nur so übernimmt eine neue Laufzeit ohne Neuladen des Eintrags.
    neu: dict = {}
    abrufwahl.uebernehmen({}, neu, "schongang_60", PROFIL_SCHONGANG)
    assert neu == {}
    abrufwahl.uebernehmen({}, neu, "schongang_30", PROFIL_SCHONGANG)
    assert neu == {CONF_LAUFZEIT: 30}


def test_ein_intervall_unter_60_sekunden_wird_abgelehnt():
    import voluptuous as vol

    from custom_components.heatnexus.formulare import level_schema

    schema = level_schema({}).schema
    feld = schema[next(k for k in schema if k == CONF_UPDATE_INTERVAL)]
    with pytest.raises(vol.Invalid):
        feld(30)
    assert feld(60) == 60


@pytest.mark.parametrize(("gespeichert", "erwartet"), [(30, 60), (59.5, 60), (120, 120)])
async def test_ein_gespeichertes_kleines_intervall_steht_danach_als_60_sekunden_da(
    hass, gespeichert, erwartet
):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import _intervall_anheben
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, options={CONF_UPDATE_INTERVAL: gespeichert})
    eintrag.add_to_hass(hass)

    _intervall_anheben(hass, eintrag)

    assert eintrag.options[CONF_UPDATE_INTERVAL] == erwartet


async def test_die_lage_fuer_den_reiter_wartung():
    from custom_components.heatnexus.abruflage import lage

    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    budget = SimpleNamespace(
        laufzeit_tage=30,
        unter_budget=True,
        anfragen=1000,
        seit="2026-12-01T00:00:00+00:00",
        dringend=False,
    )
    daten = lage(SimpleNamespace(client=client, _takt=60, protokoll=budget))

    assert set(daten) == {
        "profil",
        "touch",
        "laufzeit_tage",
        "alter_s",
        "anfragen_je_durchlauf",
        "nebenher_je_durchlauf",
        "je_geraet",
        "protokoll",
    }
    assert set(daten["alter_s"]) == {"messwerte", "betriebswerte", "einstellwerte"}
    assert daten["laufzeit_tage"] == 30
    assert daten["protokoll"]["anfragen"] == 1000
    assert daten["protokoll"]["laufzeit_gehalten"] is True
    assert daten["protokoll"]["hinweis_am"]
    ohne = lage(SimpleNamespace(client=client, _takt=60, protokoll=None))
    assert ohne["protokoll"] is None and ohne["touch"] is False


async def test_der_sensor_nennt_das_datum_des_hinweises(monkeypatch):
    from custom_components.heatnexus.sensor import neustart_hinweis

    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    budget = SimpleNamespace(
        laufzeit_tage=60,
        unter_budget=True,
        anfragen=5,
        seit="2026-12-01T00:00:00+00:00",
        dringend=False,
    )
    coordinator = SimpleNamespace(
        client=client, _takt=60, protokoll=budget, last_update_success=True
    )
    monkey = neustart_hinweis.NeustartHinweisSensor.__new__(neustart_hinweis.NeustartHinweisSensor)
    monkey.coordinator = coordinator
    monkey.async_write_ha_state = lambda: None
    aufrufe: list[int] = []
    rechnen = neustart_hinweis.lage

    def lage_zaehlen(c):
        aufrufe.append(1)
        return rechnen(c)

    monkeypatch.setattr(neustart_hinweis, "lage", lage_zaehlen)
    monkey._handle_coordinator_update()
    erster = monkey.native_value
    attribute = monkey.extra_state_attributes
    assert len(aufrufe) == 1
    # Ein zweiter Durchlauf am selben Tag ändert den Zustand nicht.
    budget.anfragen += 40
    monkey._handle_coordinator_update()
    assert type(erster) is date
    assert monkey.native_value == erster

    assert monkey.available is True
    assert attribute == {
        "abfragen_seit_neustart": 5,
        "gezaehlt_seit": "2026-12-01T00:00:00+00:00",
        "laufzeit_tage": 60,
    }
    # Ohne InfoWIN Touch entsteht kein Sensor.
    client.geraeteinfo = dict(OHNE_TOUCH)
    ohne = SimpleNamespace(client=client, protokoll=None)
    assert neustart_hinweis.kennungen({HOST: ohne}) == set()


def _deutsch(text: str) -> str:
    return text


def test_die_dauer_nennt_die_einheit_als_wort():
    assert abrufwahl.dauer(60, _deutsch) == "60 Sekunden"
    assert abrufwahl.dauer(900, _deutsch) == "15 Minuten"
    assert abrufwahl.dauer(4 * 3600, _deutsch) == "4 Stunden"
    assert abrufwahl.dauer(5 * 86400, _deutsch) == "5 Tage"


@pytest.mark.parametrize(("intervall", "standard"), [(60, "2 Minuten"), (300, "5 Minuten")])
def test_der_takt_der_einstellwerte_folgt_dem_intervall(intervall, standard):
    assert abrufwahl.einstelltakt(_deutsch, intervall)["einstell_standard"] == standard


async def test_jede_zeile_mit_schaetzung_sagt_rund(monkeypatch):
    felder = (await _optionen(TOUCH, monkeypatch))._abruffeld(HOST)
    for zeile in _beschriftungen(felder, CONF_ABRUF):
        assert "rund" in zeile, zeile


async def test_allgemein_zeigt_hoechstens_die_untergrenze_als_vorgabe(hass, monkeypatch):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.config_flow import WindhagerOptionsFlow
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, options={CONF_UPDATE_INTERVAL: 30})
    eintrag.add_to_hass(hass)
    optionen = WindhagerOptionsFlow()
    optionen.hass = hass
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))

    formular = await optionen.async_step_allgemein()

    schema = formular["data_schema"].schema
    assert next(k for k in schema if k == CONF_UPDATE_INTERVAL).default() == 60
    assert formular["description_placeholders"]["intervall"]


async def test_eine_fehlende_geraeteinfo_steht_als_warnung_mit_grund_im_protokoll(
    monkeypatch, caplog
):
    import logging

    from custom_components.heatnexus import formulare

    class OhneAntwort:
        def __init__(self, **_angaben) -> None:
            pass

        async def geraeteinfo_holen(self) -> dict:
            raise TimeoutError("keine Antwort")

        async def close(self) -> None:
            pass

    monkeypatch.setattr(formulare, "WindhagerHttpClient", OhneAntwort)
    with caplog.at_level(logging.WARNING, logger=formulare.__name__):
        assert await formulare.geraeteinfo_lesen(HOST, "geheim", "USER", 80) == {}

    warnungen = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnungen) == 1 and "keine Antwort" in warnungen[0].getMessage()
