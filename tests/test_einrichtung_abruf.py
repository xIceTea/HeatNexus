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
    from custom_components.heatnexus.client.abrufumfang import rechnung
    from custom_components.heatnexus.const import (
        CONF_ABRUF,
        CONF_LAUFZEIT,
        CONF_PROFIL,
        CONF_UPDATE_INTERVAL,
        LAUFZEIT_VORGABE,
        LAUFZEITEN_TAGE,
        POLL_FAST,
        POLL_NORMAL,
        POLL_SLOW,
        POLL_TAKTE_UNTER_BUDGET,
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
    coordinator = SimpleNamespace(client=client, takt=60, protokoll=None)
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
    assert _feld(felder, CONF_ABRUF).default() == PROFIL_STANDARD


async def test_die_laufzeit_gibt_es_nur_am_touch(monkeypatch):
    felder = (await _optionen(OHNE_TOUCH, monkeypatch))._abruffeld(HOST)
    assert [str(k) for k in felder] == [CONF_ABRUF]
    assert not any("Tage" in text for text in _beschriftungen(felder, CONF_ABRUF))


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

    werte = rechnung(anfragen, 60, POLL_TAKTE_UNTER_BUDGET, tage)

    alter = werte["alter_s"]
    assert werte["laufzeit_gehalten"] is True
    assert werte["tage_bis_hinweis"] >= tage - 0.1
    assert alter[POLL_FAST] < alter[POLL_NORMAL] < alter[POLL_SLOW]


def test_profil_und_laufzeit_stehen_nach_dem_speichern_immer_da():
    neu: dict = {}
    abrufwahl.uebernehmen({}, neu, "schongang_60")
    assert neu == {CONF_PROFIL: PROFIL_SCHONGANG, CONF_LAUFZEIT: LAUFZEIT_VORGABE}
    # Ohne Laufzeit in der Wahl bleibt die gespeicherte.
    neu = {}
    abrufwahl.uebernehmen({CONF_LAUFZEIT: 30}, neu, PROFIL_STANDARD)
    assert neu == {CONF_PROFIL: PROFIL_STANDARD, CONF_LAUFZEIT: 30}
    # Ohne gültige Wahl bleibt beides, wie es war.
    neu = {}
    abrufwahl.uebernehmen({CONF_PROFIL: PROFIL_SCHONGANG, CONF_LAUFZEIT: 14}, neu, None)
    assert neu == {CONF_PROFIL: PROFIL_SCHONGANG, CONF_LAUFZEIT: 14}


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


def _budget(laufzeit_tage: int, anfragen: int) -> SimpleNamespace:
    return SimpleNamespace(
        laufzeit_tage=laufzeit_tage,
        unter_budget=True,
        anfragen=anfragen,
        seit="2026-12-01T00:00:00+00:00",
        dringend=False,
        hinweis_erreicht=False,
    )


async def test_die_lage_fuer_den_reiter_wartung():
    from custom_components.heatnexus.abruflage import lage

    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = dict(TOUCH)
    budget = _budget(laufzeit_tage=30, anfragen=1000)
    daten = lage(SimpleNamespace(client=client, takt=60, protokoll=budget))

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
    # Nur das Datum: Mit Uhrzeit wichen die Panel-Daten bei jedem Abruf ab.
    assert date.fromisoformat(daten["protokoll"]["hinweis_am"])
    assert len(daten["protokoll"]["hinweis_am"]) == len("2026-12-06")
    assert daten["touch"] is True
    # Die Schwellen in Abfragen: Der Balken im Panel rechnet nicht mit eigenen Zahlen.
    assert daten["protokoll"]["hinweis_ab"] == 20_000_000 // 150
    assert daten["protokoll"]["dringend_ab"] == 30_000_000 // 150
    # Ob es ein Touch ist, sagt die Geräteinfo, nicht das Budget.
    assert lage(SimpleNamespace(client=client, takt=60, protokoll=None))["touch"] is True
    client.geraeteinfo = dict(OHNE_TOUCH)
    ohne = lage(SimpleNamespace(client=client, takt=60, protokoll=None))
    assert ohne["protokoll"] is None and ohne["touch"] is False


async def test_der_sensor_nennt_das_datum_des_hinweises(monkeypatch):
    from datetime import UTC, datetime, timedelta

    from custom_components.heatnexus import abruflage
    from custom_components.heatnexus.sensor import neustart_hinweis

    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = dict(TOUCH)
    budget = _budget(laufzeit_tage=60, anfragen=5)
    coordinator = SimpleNamespace(
        client=client, takt=60, protokoll=budget, last_update_success=True
    )
    sensor = neustart_hinweis.NeustartHinweisSensor.__new__(neustart_hinweis.NeustartHinweisSensor)
    sensor.coordinator = coordinator
    # Die Uhr so stellen, dass der Zeitpunkt des Hinweises mittags liegt; sonst kippt das Datum um Mitternacht.
    dauer: list[float] = []
    monkeypatch.setattr(
        abruflage, "timedelta", lambda seconds: dauer.append(seconds) or timedelta(seconds=seconds)
    )
    uhr = SimpleNamespace(now=lambda: datetime(2027, 1, 1, 12, tzinfo=UTC))
    monkeypatch.setattr(abruflage, "dt_util", uhr)
    assert sensor.native_value is not None
    uhr.now = lambda: datetime(2027, 1, 1, 12, tzinfo=UTC) - timedelta(seconds=dauer[-1])
    erster, attribute = sensor.native_value, sensor.extra_state_attributes

    # Ein zweiter Durchlauf am selben Tag schreibt weder Zustand noch Attribute neu.
    budget.anfragen += 40
    assert type(erster) is date
    assert sensor.native_value == erster
    assert sensor.extra_state_attributes == attribute

    assert sensor.available is True
    assert attribute == {"gezaehlt_seit": "2026-12-01T00:00:00+00:00", "laufzeit_tage": 60}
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


STRUKTUR = [{"neuronId": "k", "functions": []}]


def _anfragen_zaehlen(monkeypatch, deviceinfo) -> tuple[list[str], list[object]]:
    """Jede Anfrage und jeden Client der Prüfung festhalten, ohne ins Netz zu gehen."""
    from custom_components.heatnexus import formulare

    gefragt: list[str] = []
    clients: list[object] = []
    anlegen = formulare.WindhagerHttpClient.__init__

    def init(self, *args, **kwargs):
        clients.append(self)
        anlegen(self, *args, **kwargs)

    async def get(self, url, semaphore=None):
        gefragt.append(url)
        if url.endswith("/lookup/1"):
            return STRUKTUR, 200
        if isinstance(deviceinfo, Exception):
            raise deviceinfo
        return dict(deviceinfo), 200

    monkeypatch.setattr(formulare.WindhagerHttpClient, "__init__", init)
    monkeypatch.setattr(formulare.WindhagerHttpClient, "_get", get)
    return gefragt, clients


async def test_die_pruefung_liest_die_geraeteinfo_in_derselben_sitzung(monkeypatch):
    # Am Touch kostet jede Anfrage samt 401 eine Protokollzeile; die LON-Fassung braucht hier niemand.
    from custom_components.heatnexus import formulare

    gefragt, clients = _anfragen_zaehlen(monkeypatch, TOUCH)
    info: dict = {}

    struktur = await formulare.validate_connection(HOST, "geheim", "USER", 80, geraeteinfo=info)

    assert struktur == STRUKTUR
    assert info == TOUCH
    assert len(clients) == 1
    assert gefragt == [
        f"http://{HOST}/api/1.0/lookup/1",
        f"http://{HOST}/api/1.0/info/deviceinfo",
    ]


async def test_eine_fehlende_geraeteinfo_steht_als_warnung_mit_grund_im_protokoll(
    monkeypatch, caplog
):
    import logging

    from custom_components.heatnexus import formulare

    _anfragen_zaehlen(monkeypatch, TimeoutError("keine Antwort"))
    info: dict = {}
    with caplog.at_level(logging.WARNING, logger=formulare.__name__):
        struktur = await formulare.validate_connection(HOST, "geheim", "USER", 80, geraeteinfo=info)

    assert struktur == STRUKTUR and info == {}
    warnungen = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnungen) == 1 and "keine Antwort" in warnungen[0].getMessage()


async def test_die_schaetzung_laedt_die_datenbank_ausserhalb_der_ereignisschleife(
    hass, monkeypatch
):
    import threading

    from custom_components.heatnexus import device_db
    from custom_components.heatnexus.config_flow import WindhagerConfigFlow

    geladen_in: list[int] = []
    laden = device_db.preload

    def preload() -> None:
        geladen_in.append(threading.get_ident())
        laden()

    monkeypatch.setattr(device_db, "preload", preload)
    device_db._db.cache_clear()
    ablauf = WindhagerConfigFlow()
    ablauf.hass, ablauf.flow_id = hass, "abruf"
    ablauf._systeme = [{"label": "Heizhaus", "geraeteinfo": TOUCH, "funktionstypen": [9, 20]}]

    formular = await ablauf.async_step_abruf()

    assert formular["step_id"] == "abruf"
    assert geladen_in and geladen_in[0] != threading.get_ident()
