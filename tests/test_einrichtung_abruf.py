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
        ABRUF_FELDER,
        ABRUFMINUTEN,
        AUTOMATISCH,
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
        PROFIL_INDIVIDUELL,
        PROFIL_SCHONGANG,
        PROFIL_STANDARD,
    )

HOST = "192.0.2.10"
TOUCH = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
TOUCH_3 = {"device": "mb6620-TEM/MB6621", "version": "v3.1.0"}
OHNE_TOUCH = {"device": "MB6621", "version": "0.10.8"}


async def _optionen(geraeteinfo: dict, monkeypatch):
    """Optionsdialog mit geladener Touch-Nachbildung, ohne laufendes Home Assistant."""
    from custom_components.heatnexus.config_flow import WindhagerOptionsFlow

    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = dict(geraeteinfo)
    coordinator = SimpleNamespace(client=client, takt=60, protokoll=None, data=None)
    eintrag = SimpleNamespace(options={}, runtime_data={"coordinators": {HOST: coordinator}})
    optionen = WindhagerOptionsFlow()
    optionen.hass = None
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))
    return optionen


def _feld(felder: dict, name: str):
    return next((k for k in felder if k == name), None)


def _abruffeld(felder: dict):
    """Das eine Feld zum Abruf, gleich unter welchem Namen der Lage."""
    (feld,) = [k for k in felder if str(k) in ABRUF_FELDER]
    return feld


def _werte(felder: dict, name: str) -> list[str]:
    return list(felder[_feld(felder, name)].config["options"])


async def test_am_touch_ist_automatisch_vorgewaehlt(monkeypatch):
    felder, _ = (await _optionen(TOUCH, monkeypatch))._abruf(HOST)
    assert _abruffeld(felder).default() == AUTOMATISCH


async def test_ohne_touch_ist_automatisch_vorgewaehlt(monkeypatch):
    felder, _ = (await _optionen(OHNE_TOUCH, monkeypatch))._abruf(HOST)
    assert _feld(felder, CONF_ABRUF).default() == AUTOMATISCH


async def test_die_laufzeit_gibt_es_nur_am_touch(monkeypatch):
    felder, _ = (await _optionen(OHNE_TOUCH, monkeypatch))._abruf(HOST)
    assert [str(k) for k in felder] == [CONF_ABRUF, *(s for s, *_ in ABRUFMINUTEN)]
    assert _werte(felder, CONF_ABRUF) == [
        AUTOMATISCH,
        PROFIL_STANDARD,
        PROFIL_SCHONGANG,
        PROFIL_INDIVIDUELL,
    ]


async def test_jede_zeile_am_touch_nennt_drei_angaben_zur_frische(monkeypatch):
    felder, platzhalter = (await _optionen(TOUCH, monkeypatch))._abruf(HOST)
    assert len(_werte(felder, str(_abruffeld(felder)))) == len(LAUFZEITEN_TAGE) + 3
    for tage in LAUFZEITEN_TAGE:
        for angabe in ("mess", "betrieb", "einstell", "tage"):
            assert platzhalter[f"{angabe}_{tage}"], (angabe, tage)
    assert platzhalter["standard_mess"] and platzhalter["standard_einstell"]


async def test_die_tabelle_am_touch_zaehlt_tageswerte_nicht_in_jedem_durchlauf(monkeypatch):
    """Sonst nennt der Dialog einen längeren Abstand als der Abruf und die Karte „Abruf“."""
    optionen = await _optionen(TOUCH, monkeypatch)
    client = optionen.config_entry.runtime_data["coordinators"][HOST].client
    rechnen, benutzt = client.abrufumfang_im_profil, {}
    monkeypatch.setattr(
        client,
        "abrufumfang_im_profil",
        lambda profil, takte: benutzt.update({profil: takte}) or rechnen(profil, takte),
    )
    optionen._abruf(HOST)
    assert benutzt[PROFIL_SCHONGANG]["taeglich"] > 50


@pytest.mark.parametrize("tage", [14, 120])
async def test_das_budget_haelt_die_kuerzeste_und_die_laengste_laufzeit(tage):
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = dict(TOUCH)
    anfragen = client.abrufumfang_im_profil(PROFIL_SCHONGANG, POLL_TAKTE_UNTER_BUDGET)[
        "anfragen_je_durchlauf"
    ]

    werte = rechnung(anfragen, 60, POLL_TAKTE_UNTER_BUDGET, tage)

    alter = werte["alter_s"]
    assert werte["laufzeit_gehalten"] is True
    assert werte["tage_bis_hinweis"] >= tage - 0.1
    assert alter[POLL_FAST] < alter[POLL_NORMAL] < alter[POLL_SLOW]


def test_eine_nicht_gehaltene_laufzeit_steht_mit_den_gerechneten_tagen_da(monkeypatch):
    viele = 5000
    tage = {t: rechnung(viele, 60, POLL_TAKTE_UNTER_BUDGET, t) for t in LAUFZEITEN_TAGE}
    laengste = max(LAUFZEITEN_TAGE)
    assert tage[laengste]["laufzeit_gehalten"] is False

    werte = abrufwahl.tabelle_touch(viele, viele, 60)
    assert werte[f"tage_{laengste}"] == abrufwahl.tage_text(tage[laengste]["tage_bis_hinweis"])
    assert werte[f"tage_{laengste}"] != str(laengste)
    assert abrufwahl.tabelle_touch(5, 5, 60)[f"tage_{laengste}"] == str(laengste)

    monkeypatch.setattr(abrufwahl, "schaetzung", lambda *_, **__: viele)
    erwartet = abrufwahl.tage_text(tage[LAUFZEIT_VORGABE]["tage_bis_hinweis"])
    assert abrufwahl.vorschau_touch([])["tage"] == erwartet != str(LAUFZEIT_VORGABE)


def test_profil_und_laufzeit_stehen_nach_dem_speichern_immer_da():
    neu: dict = {}
    abrufwahl.uebernehmen({}, neu, "schongang_60", {})
    assert neu == {CONF_PROFIL: PROFIL_SCHONGANG, CONF_LAUFZEIT: LAUFZEIT_VORGABE}
    # Ohne Laufzeit in der Wahl bleibt die gespeicherte.
    neu = {}
    abrufwahl.uebernehmen({CONF_LAUFZEIT: 30}, neu, PROFIL_STANDARD, {})
    assert neu == {CONF_PROFIL: PROFIL_STANDARD, CONF_LAUFZEIT: 30}
    # Ohne gültige Wahl bleibt beides, wie es war.
    neu = {}
    abrufwahl.uebernehmen({CONF_PROFIL: PROFIL_SCHONGANG, CONF_LAUFZEIT: 14}, neu, None, {})
    assert neu == {CONF_PROFIL: PROFIL_SCHONGANG, CONF_LAUFZEIT: 14}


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
        "modbus",
        "protokoll",
    }
    # Ohne Register sagt die Karte nichts zu Modbus.
    assert daten["modbus"] is None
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
    # Blieb die Frage nach dem Modell unbeantwortet, gilt ein vorhandener Sensor nicht als verwaist.
    client.geraeteinfo = {}
    assert neustart_hinweis.kennungen({HOST: ohne}) == {neustart_hinweis.kennung(ohne)}


def test_die_dauer_traegt_ein_einheitenzeichen_jeder_sprache():
    assert abrufwahl.dauer(60) == "60 s"
    assert abrufwahl.dauer(900) == "15 min"
    assert abrufwahl.dauer(4 * 3600) == "4 h"
    assert abrufwahl.dauer(5 * 86400) == "120 h"


@pytest.mark.parametrize(("intervall", "standard"), [(60, "2 min"), (300, "5 min")])
def test_der_takt_der_einstellwerte_folgt_dem_intervall(intervall, standard):
    assert abrufwahl.einstelltakt(intervall)["einstell_standard"] == standard


async def test_allgemein_nimmt_kein_intervall_unter_60_sekunden(hass, monkeypatch):
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    import voluptuous as vol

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
    with pytest.raises(vol.Invalid):
        schema[CONF_UPDATE_INTERVAL](30)
    assert schema[CONF_UPDATE_INTERVAL](60) == 60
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

    async def get(self, url, semaphore=None, frist=None):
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
    ablauf.hass, ablauf.flow_id = hass, "fertig"
    ablauf._systeme = [
        {
            "host": HOST,
            "port": 80,
            "struktur": [{"functions": [{"fctType": 9}, {"fctType": 20}]}],
            "geraeteinfo": TOUCH_3,
            "modbus": (None, None),
            "energy_pilot_wert": None,
        }
    ]

    formular = await ablauf.async_step_fertig()

    assert formular["step_id"] == "fertig"
    assert geladen_in and geladen_in[0] != threading.get_ident()


# Zahlen mit Einheitenzeichen, ein Strich, ein Softwarestand oder ein ISO-Datum lesen sich in
# jeder Sprache gleich; ein Wort darin käme in der Sprache von HeatNexus statt der des Nutzers.
NEUTRAL = r"(< )?\d+( (s|min|h))?|–|\?|\d+(\.\d+)+|\d{4}-\d{2}-\d{2}"


def _uebersetzungen() -> dict[str, dict]:
    import json
    from pathlib import Path

    ordner = Path(abrufwahl.__file__).parent / "translations"
    return {d.stem: json.loads(d.read_text(encoding="utf-8")) for d in ordner.glob("*.json")}


def _platzhalter(text: str) -> set[str]:
    import re

    return set(re.findall(r"\{(\w+)\}", text))


def _neutral(platzhalter: dict[str, str]) -> list[tuple[str, str]]:
    import re

    return [(k, v) for k, v in platzhalter.items() if not re.fullmatch(NEUTRAL, v)]


def _auswahl_uebersetzt(auswahl: dict, sprache: dict) -> bool:
    """Werte ohne Beschriftung; jeder steht unter dem Übersetzungsschlüssel der Auswahl."""
    optionen = auswahl["options"]
    texte = sprache["selector"][auswahl["translation_key"]]["options"]
    return all(isinstance(o, str) for o in optionen) and set(optionen) == set(texte)


@pytest.mark.parametrize(
    ("info", "gezaehlt", "feld"),
    [
        (TOUCH, False, "abruf_touch_ohne_zaehlung_2x"),
        (TOUCH, True, "abruf_touch_2x"),
        (TOUCH_3, False, "abruf_touch_ohne_zaehlung"),
        (TOUCH_3, True, "abruf_touch"),
        (OHNE_TOUCH, False, "abruf"),
    ],
)
async def test_der_abruf_der_optionen_steht_in_der_sprache_des_nutzers(
    info, gezaehlt, feld, monkeypatch
):
    optionen = await _optionen(info, monkeypatch)
    if gezaehlt:
        optionen.config_entry.runtime_data["coordinators"][HOST].protokoll = _budget(60, 1000)
    felder, platzhalter = optionen._abruf(HOST)

    auswahl = felder[_feld(felder, feld)].config
    assert _neutral(platzhalter) == []
    for sprache, daten in _uebersetzungen().items():
        erklaerung = daten["options"]["step"]["system"]["data_description"][feld]
        assert _platzhalter(erklaerung) <= set(platzhalter), sprache
        assert ("{anzahl}" in erklaerung) is gezaehlt is ("anzahl" in platzhalter), sprache
        assert _auswahl_uebersetzt(auswahl, daten), sprache
        # Der Absatz zu Software 2.x steht nur an 2.x.
        assert ("2.x" in erklaerung) is feld.endswith("_2x"), sprache


async def test_ohne_ersparnis_nennt_die_erklaerung_keinen_anteil(monkeypatch):
    optionen = await _optionen(OHNE_TOUCH, monkeypatch)
    client = optionen.config_entry.runtime_data["coordinators"][HOST].client
    monkeypatch.setattr(
        type(client),
        "abrufumfang_im_profil",
        lambda _self, _profil, _takte: {"anfragen_je_durchlauf": 40},
    )

    felder, platzhalter = optionen._abruf(HOST)

    assert str(_abruffeld(felder)) == "abruf_ohne_ersparnis"
    assert "ersparnis" not in platzhalter
    for sprache, daten in _uebersetzungen().items():
        erklaerung = daten["options"]["step"]["system"]["data_description"]["abruf_ohne_ersparnis"]
        assert "%" not in erklaerung and _platzhalter(erklaerung) <= set(platzhalter), sprache


def test_reicht_die_laufzeit_nicht_nennt_die_tabelle_die_tage_bis_zum_hinweis():
    # Bei so vielen Anfragen kommt der Hinweis nach weniger als einem Tag, auch bei 7 Tagen Laufzeit.
    werte = abrufwahl.tabelle_touch(200_000, 200_000, 60)

    assert {werte[f"tage_{tage}"] for tage in LAUFZEITEN_TAGE} == {"< 1"}


async def test_die_laufzeit_aus_den_optionen_steht_als_profil_und_tage_da(monkeypatch):
    """Gespeichert werden Profil und Laufzeit, nie das Feld der Auswahl selbst."""
    optionen = await _optionen(TOUCH, monkeypatch)
    eintrag = optionen.config_entry
    eintrag.data = {"systems": [{"host": HOST, "username": "USER"}]}
    optionen._host = HOST
    monkeypatch.setattr(type(optionen), "async_create_entry", lambda _self, data: data)
    felder, _ = optionen._abruf(HOST)

    gespeichert = await optionen.async_step_system(
        {str(_abruffeld(felder)): "schongang_30", "levels": ["info", "operate"]}
    )

    assert gespeichert[HOST][CONF_PROFIL] == PROFIL_SCHONGANG
    assert gespeichert[HOST][CONF_LAUFZEIT] == 30
    assert not set(gespeichert[HOST]) & set(ABRUF_FELDER)


async def test_allgemein_steht_in_der_sprache_des_nutzers(hass, monkeypatch):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.config_flow import WindhagerOptionsFlow
    from custom_components.heatnexus.const import CONF_VORLAGEN, DOMAIN

    hass.config.language = "de"
    eintrag = MockConfigEntry(domain=DOMAIN, options={})
    eintrag.add_to_hass(hass)
    optionen = WindhagerOptionsFlow()
    optionen.hass = hass
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))

    formular = await optionen.async_step_allgemein()

    vorlagen = formular["data_schema"].schema[CONF_VORLAGEN].config
    assert _neutral(formular["description_placeholders"]) == []
    assert vorlagen["translation_key"] == "vorlagen"
