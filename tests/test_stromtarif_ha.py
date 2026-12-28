"""Lokaler Stromtarif in Home Assistant: Option ab Werk aus, Takt je Anlage, E384-Regel, Reparatur."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from .conftest import eintrag_enden_lassen, requires_ha
from .test_stromtarif_lauf import Anlage

pytestmark = requires_ha()

HOST = "192.0.2.10"


def _anlage_mit_tarif() -> Anlage:
    return Anlage()


def _steuerung(client, *, still=False):
    antwort = asyncio.Event()
    if not still:
        antwort.set()
    return SimpleNamespace(client=client, erste_antwort=antwort)


def _quellzustand(hass):
    """Preis-Entität wie EPEX Spot mit den Stunden des heutigen Ortstags; die laufende ist günstig."""
    from homeassistant.util import dt as dt_util

    anfang = dt_util.as_utc(dt_util.start_of_local_day())
    ende = dt_util.as_utc(dt_util.start_of_local_day(dt_util.now().date() + timedelta(days=1)))
    daten = []
    while anfang < ende:
        daten.append(
            {
                "start_time": dt_util.as_local(anfang).isoformat(),
                "end_time": dt_util.as_local(anfang + timedelta(hours=1)).isoformat(),
                "price_per_kwh": 0.05
                if anfang <= dt_util.utcnow() < anfang + timedelta(hours=1)
                else (10.0 + len(daten)) / 100,
            }
        )
        anfang += timedelta(hours=1)
    hass.states.async_set(
        "sensor.epex_spot_data_market_price",
        "0.1",
        {"unit_of_measurement": "€/kWh", "data": daten},
    )


def _eintrag(hass, anlage, optionen):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SYSTEMS: [{"host": HOST, "label": "Haus"}]},
        options={HOST: optionen},
    )
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {HOST: _steuerung(anlage)}}
    return eintrag


EIN = {"stromtarif": True, "stromtarif_quelle": "sensor.epex_spot_data_market_price"}


def test_ab_werk_steht_nichts_vom_stromtarif_in_den_optionen():
    from custom_components.heatnexus.formulare import normalize_options

    assert "stromtarif" not in normalize_options({})
    assert "stromtarif_quelle" not in normalize_options({"stromtarif_quelle": " "})
    optionen = normalize_options({**EIN, "stromtarif_quelle": " sensor.preis "})
    assert optionen["stromtarif"] is True
    assert optionen["stromtarif_quelle"] == "sensor.preis"


async def test_ohne_einschalten_gibt_es_keinen_takt_und_keine_schreibanfrage(hass):
    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    for optionen in ({}, {"stromtarif": True}, {"stromtarif_quelle": EIN["stromtarif_quelle"]}):
        eintrag = _eintrag(hass, anlage, optionen)
        await stromtarif_takt.eintrag_starten(hass, eintrag)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert "stromtarif" not in eintrag.runtime_data or not eintrag.runtime_data["stromtarif"]
    assert anlage.geschrieben == []


async def test_eingeschaltet_liefert_der_erste_takt_und_entladen_stellt_neutral(hass):
    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [g for g, _ in anlage.geschrieben] == ["59/102", "59/103", "59/104"]
    assert anlage.stromtarif_geliefert is not None
    anlage.geschrieben.clear()
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert anlage.geschrieben == [("59/103", "1")]
    assert anlage.stromtarif_geliefert is None


async def test_fehlgeschlagene_pruefung_meldet_eine_reparatur_bis_erneut_gespeichert(hass):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import stromtarif_takt
    from custom_components.heatnexus.const import DOMAIN

    anlage = _anlage_mit_tarif()
    anlage.meta["59/103"]["writeProt"] = True
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    kennung = stromtarif_takt.hinweis_kennung(eintrag, HOST)
    hinweis = ir.async_get(hass).async_get_issue(DOMAIN, kennung)
    assert hinweis is not None
    assert hinweis.translation_placeholders == {"anlage": "Haus", "adresse": "59/103"}
    lauf = eintrag.runtime_data["stromtarif"][HOST]
    lauf.lieferung.fehlversuche = 3
    stromtarif_takt.neu_pruefen(hass, eintrag, HOST)
    assert ir.async_get(hass).async_get_issue(DOMAIN, kennung) is None
    assert lauf.lieferung.gestoppt is None and not lauf.lieferung.geprueft
    assert lauf.lieferung.fehlversuche == 0
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)


async def test_die_tagesliste_wird_je_anlage_gespeichert(hass, hass_storage):
    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    schluessel = f"heatnexus.stromtarif_{eintrag.entry_id}_{HOST}"
    assert hass_storage[schluessel]["data"]["tage"]
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)


def test_nur_die_felder_des_stromtarifs_geaendert():
    from custom_components.heatnexus.stromtarif_takt import nur_stromtarif_geaendert

    alt = {HOST: {"levels": ["info"]}, "192.0.2.11": {"levels": ["info"]}, "sprache": "de"}
    assert nur_stromtarif_geaendert(alt, {**alt, HOST: {"levels": ["info"], **EIN}}) == {HOST}
    assert nur_stromtarif_geaendert(alt, {**alt, HOST: {"levels": ["operate"], **EIN}}) == set()
    assert nur_stromtarif_geaendert(alt, {**alt, "sprache": "en"}) == set()
    assert nur_stromtarif_geaendert(alt, alt) == set()


def _speicher(liefert: bool):
    from custom_components.heatnexus.client.stoerspeicher import StoerspeicherMixin

    speicher = StoerspeicherMixin()
    speicher._stoerspeicher_partner = {"nodeId": 90, "peerId": 60, "subnet": 1}
    speicher.stromtarif_geliefert = time.monotonic() - (10 if liefert else 200)
    return speicher


def _e384(knoten=90):
    from custom_components.heatnexus.client.stoerspeicher import eintrag_aufbereiten

    jetzt = datetime(2026, 12, 1, 12, 0)
    roh = {
        "id": 7,
        "nodeId": knoten,
        "code": 384,
        "symbol": "E",
        "active": True,
        "lastRxTime": "2026-12-01 11:59:30",
        "FE01Msg": "MB1 00E384",
    }
    return eintrag_aufbereiten(roh, {}, jetzt)


def test_e384_des_bediengeraets_liegt_nicht_an_solange_heatnexus_liefert():
    from custom_components.heatnexus.sensor.anlagenzustand import meldungsstufe

    status = {"90": "MB1 00E384", "60": "FMP 09I OK"}
    neu_status, eintraege = _speicher(True).stromtarif_ueberdecken(status, [_e384()])
    assert neu_status["90"] == "MB1"
    assert eintraege[0]["aktiv"] is False and eintraege[0]["zuruecksetzbar"] is False
    assert meldungsstufe({"status": neu_status, "stoerspeicher": eintraege}) == "ok"
    assert status["90"] == "MB1 00E384"


def test_e384_zaehlt_wieder_wenn_heatnexus_nicht_mehr_liefert():
    from custom_components.heatnexus.sensor.anlagenzustand import meldungsstufe

    status = {"90": "MB1 00E384"}
    neu_status, eintraege = _speicher(False).stromtarif_ueberdecken(status, [_e384()])
    assert neu_status == status and eintraege[0]["aktiv"] is True
    assert meldungsstufe({"status": neu_status, "stoerspeicher": eintraege}) == "fehler"


def test_e384_eines_anderen_knotens_bleibt_unberuehrt():
    status = {"60": "MB1 00E384"}
    neu_status, eintraege = _speicher(True).stromtarif_ueberdecken(status, [_e384(60)])
    assert neu_status == status and eintraege[0]["aktiv"] is True


def test_andere_meldungen_des_bediengeraets_bleiben_stehen():
    from custom_components.heatnexus.client.stoerspeicher import ohne_stromtarifmeldung

    assert ohne_stromtarifmeldung("MB1 00E384  MB1 00E101") == "MB1  MB1 00E101"
    assert ohne_stromtarifmeldung("MB1 00E3841") == "MB1 00E3841"


async def test_die_diagnose_nennt_den_stromtarif(hass):
    from custom_components.heatnexus import stromtarif_takt
    from custom_components.heatnexus.diagnostics import _stromtarif

    anlage = _anlage_mit_tarif()
    anlage.stromtarif_liefert = lambda: True
    assert _stromtarif(anlage) is None
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    diagnose = _stromtarif(anlage)
    assert diagnose["pruefung"]["ergebnis"] == "bestanden"
    assert diagnose["e384_ueberdeckt"] is True
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)


async def test_stopp_von_home_assistant_stellt_genau_einmal_neutral(hass):
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    # Wie nach dem Speichern der Optionen: Der Takt beginnt neu, ohne Neuladen.
    await stromtarif_takt.eintrag_stoppen(hass, eintrag, {HOST})
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    anlage.geschrieben.clear()
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert anlage.geschrieben == [("59/103", "1")]
    assert anlage.stromtarif_geliefert is None
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert anlage.geschrieben == [("59/103", "1")]


@pytest.mark.parametrize("hindernis", ["umstellung", "stille"])
async def test_ausgeschaltet_holt_ein_neustart_das_neutralstellen_nach(hass, freezer, hindernis):
    """Ohne Vermerk bliebe die Wärmepumpe nach dem Abschalten auf günstig oder teuer stehen."""
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    anlage.geschrieben.clear()
    if hindernis == "umstellung":
        anlage.energy_pilot_umstellung = True
    else:
        anlage.stoeren = {"59/103"}
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert anlage.geschrieben == []

    # Neustart mit ausgeschalteter Lieferung.
    hass.config_entries.async_update_entry(eintrag, options={HOST: {}})
    eintrag.runtime_data = {"coordinators": {HOST: _steuerung(anlage)}}
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert anlage.geschrieben == []
    anlage.energy_pilot_umstellung = False
    anlage.stoeren = set()
    freezer.tick(stromtarif_takt.NACHHOLEN_TAKT + timedelta(seconds=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert anlage.geschrieben == [("59/103", "1")]
    assert eintrag.runtime_data["stromtarif"] == {}
    gespeichert = await stromtarif_takt.tagesablage(hass, eintrag, HOST).async_load()
    assert gespeichert["kategorien"] == [1]
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)


def _neustart(eintrag, *anlagen):
    """Wie nach einem Neustart: Nur Optionen und Speicher bleiben."""
    from custom_components.heatnexus.erkennungsstand import systems

    eintrag.runtime_data = {
        "coordinators": {
            system["host"]: _steuerung(anlage)
            for system, anlage in zip(systems(eintrag), anlagen, strict=True)
        }
    }


async def test_nach_einem_absturz_gilt_die_gespeicherte_kategorie(hass):
    """Ohne geordnetes Beenden stellt der nächste Start neutral, was von HeatNexus stammt."""
    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    eintrag.runtime_data["stromtarif"][HOST].abmelden()
    eintrag.runtime_data["stromtarif_stopp"]()
    anlage.geschrieben.clear()
    hass.config_entries.async_update_entry(eintrag, options={HOST: {}})
    _neustart(eintrag, anlage)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert anlage.geschrieben == [("59/103", "1")]
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)


@pytest.mark.parametrize("inhalt", [{"tage": {}}, {"tage": {}, "neutral_offen": True}])
@pytest.mark.parametrize("optionen", [EIN, {}])
async def test_ein_alter_speicherstand_laedt_und_belegt_kein_eigenes_schreiben(
    hass, inhalt, optionen
):
    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    anlage.werte["/1/60/0/59/103/0"] = "0"
    eintrag = _eintrag(hass, anlage, optionen)
    await stromtarif_takt.tagesablage(hass, eintrag, HOST).async_save(inhalt)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert bool(eintrag.runtime_data["stromtarif"]) is bool(optionen)
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert anlage.geschrieben == []


async def test_ein_gescheitertes_speichern_wird_wiederholt(monkeypatch):
    from types import SimpleNamespace

    from custom_components.heatnexus import stromtarif_takt

    versuche = []

    async def ablegen(_ablage, inhalt):
        versuche.append(inhalt)
        return len(versuche) > 1

    monkeypatch.setattr(stromtarif_takt, "ablegen", ablegen)
    lauf = SimpleNamespace(
        lieferung=SimpleNamespace(tage={"2026-01-01": [1]}, kategorien=[]),
        ablage=None,
        gesichert={},
    )
    for _ in range(3):
        await stromtarif_takt._sichern(lauf)
    assert len(versuche) == 2


async def test_aufgegeben_endet_der_takt_und_der_naechste_start_holt_nach(hass, freezer):
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus import stromtarif_takt
    from custom_components.heatnexus.stromtarif_lauf import PRUEFVERSUCHE

    anlage = _anlage_mit_tarif()
    anlage.werte["/1/60/0/59/103/0"] = "0"
    anlage.nicht_lesbar = {"59/103"}
    eintrag = _eintrag(hass, anlage, {})
    ablage = stromtarif_takt.tagesablage(hass, eintrag, HOST)
    await ablage.async_save({"tage": {}, "kategorien": [0]})
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    for _ in range(PRUEFVERSUCHE - 1):
        assert eintrag.runtime_data["stromtarif"]
        freezer.tick(stromtarif_takt.NACHHOLEN_TAKT + timedelta(seconds=1))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done(wait_background_tasks=True)
    assert eintrag.runtime_data["stromtarif"] == {}
    assert (await ablage.async_load())["kategorien"] == [0]

    anlage.nicht_lesbar = set()
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    _neustart(eintrag, anlage)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert anlage.geschrieben == [("59/103", "1")]
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)


async def test_ausgeschaltet_wartet_das_neutralstellen_auf_die_stille_steuerung(hass, freezer):
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus import stromtarif_takt
    from custom_components.heatnexus.stromtarif_lauf import PRUEFVERSUCHE

    anlage = _anlage_mit_tarif()
    anlage.werte["/1/60/0/59/103/0"] = "0"
    anlage.nicht_lesbar = {"59/103"}
    eintrag = _eintrag(hass, anlage, {})
    steuerung = _steuerung(anlage, still=True)
    eintrag.runtime_data = {"coordinators": {HOST: steuerung}}
    ablage = stromtarif_takt.tagesablage(hass, eintrag, HOST)
    await ablage.async_save({"tage": {}, "kategorien": [0]})
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    for _ in range(PRUEFVERSUCHE + 1):
        freezer.tick(stromtarif_takt.NACHHOLEN_TAKT + timedelta(seconds=1))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()
    assert eintrag.runtime_data["stromtarif"]

    anlage.nicht_lesbar = set()
    steuerung.erste_antwort.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert anlage.geschrieben == [("59/103", "1")]
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)


async def test_zwei_eintraege_halten_ihre_kategorie_getrennt(hass):
    """Nur die belieferte Anlage wird zurückgestellt, auch wenn beide auf günstig stehen."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import stromtarif_takt
    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN

    zweiter = "192.0.2.11"
    beliefert, fremd = _anlage_mit_tarif(), _anlage_mit_tarif()
    fremd.werte["/1/60/0/59/103/0"] = "0"
    _quellzustand(hass)
    erster_eintrag = _eintrag(hass, beliefert, EIN)
    # Derselbe Schalter, aber die Preis-Entität gibt es nicht: Hier wird nie geliefert.
    zweiter_eintrag = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SYSTEMS: [{"host": zweiter, "label": "Hof"}]},
        options={zweiter: {**EIN, "stromtarif_quelle": "sensor.gibt_es_nicht"}},
    )
    zweiter_eintrag.add_to_hass(hass)
    _neustart(zweiter_eintrag, fremd)
    for eintrag in (erster_eintrag, zweiter_eintrag):
        await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert beliefert.werte["/1/60/0/59/103/0"] == "0"
    beliefert.geschrieben.clear()
    for eintrag in (erster_eintrag, zweiter_eintrag):
        await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert beliefert.geschrieben == [("59/103", "1")]
    assert fremd.geschrieben == []


async def test_ohne_eingeschalteten_stromtarif_hoert_niemand_auf_den_stopp(hass):
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    from custom_components.heatnexus import stromtarif_takt

    vorher = hass.bus.async_listeners().get(EVENT_HOMEASSISTANT_STOP, 0)
    eintrag = _eintrag(hass, _anlage_mit_tarif(), {})
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    assert hass.bus.async_listeners().get(EVENT_HOMEASSISTANT_STOP, 0) == vorher


async def test_entladen_meldet_den_hoerer_auf_den_stopp_ab(hass):
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    from custom_components.heatnexus import stromtarif_takt

    vorher = hass.bus.async_listeners().get(EVENT_HOMEASSISTANT_STOP, 0)
    _quellzustand(hass)
    eintrag = _eintrag(hass, _anlage_mit_tarif(), EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.bus.async_listeners().get(EVENT_HOMEASSISTANT_STOP, 0) == vorher + 1
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert hass.bus.async_listeners().get(EVENT_HOMEASSISTANT_STOP, 0) == vorher


def _zwei_anlagen(hass, erste, zweite):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN

    zweiter = "192.0.2.11"
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SYSTEMS: [{"host": HOST, "label": "Haus"}, {"host": zweiter, "label": "Hof"}]},
        options={HOST: EIN, zweiter: EIN},
    )
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {
        "coordinators": {
            HOST: _steuerung(erste),
            zweiter: _steuerung(zweite),
        }
    }
    return eintrag


async def test_beim_stopp_enden_die_anlagen_gleichzeitig(hass, monkeypatch):
    import asyncio

    from custom_components.heatnexus import stromtarif_takt

    monkeypatch.setattr(stromtarif_takt, "STOPP_GRENZE_S", 2.0, raising=False)
    erste, zweite = _anlage_mit_tarif(), _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _zwei_anlagen(hass, erste, zweite)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    # Jede Anlage schreibt erst, wenn auch die andere so weit ist.
    beide = asyncio.Barrier(2)
    for anlage in (erste, zweite):
        anlage.geschrieben.clear()

        async def wartet(adresse, wert, _original=anlage.update):
            async with asyncio.timeout(1):
                await beide.wait()
            await _original(adresse, wert)

        anlage.update = wartet
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert erste.geschrieben == [("59/103", "1")]
    assert zweite.geschrieben == [("59/103", "1")]


async def test_das_beenden_hat_eine_gesamtgrenze(hass, monkeypatch):
    import asyncio

    from custom_components.heatnexus import stromtarif_takt

    monkeypatch.setattr(stromtarif_takt, "STOPP_GRENZE_S", 0.2, raising=False)
    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)

    async def haengt(adresse, wert):
        await asyncio.sleep(3600)

    anlage.update = haengt
    async with asyncio.timeout(5):
        await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert anlage.stromtarif_geliefert is None


async def test_ein_takt_nach_dem_beenden_meldet_nichts(hass):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import stromtarif_takt
    from custom_components.heatnexus.const import DOMAIN

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    lauf = eintrag.runtime_data["stromtarif"][HOST]
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    lieferung = lauf.lieferung
    lieferung.geliefert_um, lieferung.reparatur_offen = 123.0, True
    lieferung.gestoppt = "59/102: schreibgeschuetzt"
    await stromtarif_takt._takt(hass, eintrag, HOST, lauf)
    assert anlage.stromtarif_geliefert is None
    kennung = stromtarif_takt.hinweis_kennung(eintrag, HOST)
    assert ir.async_get(hass).async_get_issue(DOMAIN, kennung) is None


async def test_abgeschaltet_verschwindet_die_reparaturmeldung(hass):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import stromtarif_takt
    from custom_components.heatnexus.const import DOMAIN

    anlage = _anlage_mit_tarif()
    anlage.meta["59/103"]["writeProt"] = True
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    kennung = stromtarif_takt.hinweis_kennung(eintrag, HOST)
    assert ir.async_get(hass).async_get_issue(DOMAIN, kennung) is not None
    hass.config_entries.async_update_entry(eintrag, options={HOST: {}})
    await stromtarif_takt.eintrag_stoppen(hass, eintrag, {HOST})
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    assert ir.async_get(hass).async_get_issue(DOMAIN, kennung) is None


async def test_die_meldung_einer_entfernten_anlage_verschwindet(hass):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import stromtarif_takt
    from custom_components.heatnexus.const import DOMAIN

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    entfernt = stromtarif_takt.hinweis_kennung(eintrag, "192.0.2.99")
    ir.async_create_issue(
        hass,
        DOMAIN,
        entfernt,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=stromtarif_takt.HINWEIS,
    )
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ir.async_get(hass).async_get_issue(DOMAIN, entfernt) is None
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)


async def test_der_takt_schreibt_mit_eigener_herkunft(hass):
    """Der Befund zählt die Werte des Stromtarifs nicht als Umstellung von Hand."""
    from custom_components.heatnexus import stromtarif_takt
    from custom_components.heatnexus.client.transport import SCHREIBHERKUNFT

    anlage = _anlage_mit_tarif()
    herkunft: list[str | None] = []
    schreiben = anlage.update

    async def merken(adresse, wert):
        herkunft.append(SCHREIBHERKUNFT.get())
        await schreiben(adresse, wert)

    anlage.update = merken
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert herkunft == ["stromtarif"] * 4


@requires_ha()
@pytest.mark.parametrize(
    "danach", [{**EIN, "stromtarif": False}, {**EIN, "stromtarif_quelle": "sensor.anderer_preis"}]
)
async def test_zweite_aenderung_waehrend_des_ladens_laesst_keinen_alten_takt(
    hass, monkeypatch, danach
):
    import custom_components.heatnexus as heatnexus
    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, {})
    eintrag.runtime_data["optionen"] = {HOST: {}}
    laden, weiter = stromtarif_takt.Store.async_load, asyncio.Event()
    starten, offen = stromtarif_takt.async_track_time_interval, []

    async def langsam(self):
        await weiter.wait()
        return await laden(self)

    def gezaehlt(*argumente):
        ende = starten(*argumente)
        offen.append(ende)

        def abmelden():
            offen.remove(ende)
            ende()

        return abmelden

    monkeypatch.setattr(stromtarif_takt.Store, "async_load", langsam)
    monkeypatch.setattr(stromtarif_takt, "async_track_time_interval", gezaehlt)
    eintrag.add_update_listener(heatnexus._async_options_updated)
    for neu in (EIN, danach):
        hass.config_entries.async_update_entry(eintrag, options={HOST: neu})
        for _ in range(10):
            await asyncio.sleep(0)
    weiter.set()
    await hass.async_block_till_done(wait_background_tasks=True)

    laeufe = eintrag.runtime_data["stromtarif"]
    assert [lauf.quelle for lauf in laeufe.values()] == (
        [danach["stromtarif_quelle"]] if danach["stromtarif"] else []
    )
    if not danach["stromtarif"]:
        assert not anlage.geschrieben
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    assert not offen


@requires_ha()
async def test_waehrend_des_neuladens_beginnt_kein_neuer_takt(hass):
    """Das Setup liest die Optionen nach dem Entladen; ein hier gestarteter Lauf bliebe übrig."""
    import custom_components.heatnexus as heatnexus

    eintrag = _eintrag(hass, _anlage_mit_tarif(), EIN)
    eintrag.runtime_data["optionen"] = {HOST: {**EIN, "stromtarif": False}}
    eintrag.runtime_data["neuladen"] = True
    with patch.object(heatnexus.stromtarif_takt, "eintrag_starten") as starten:
        await heatnexus._async_options_updated(hass, eintrag)
    starten.assert_not_called()


@requires_ha()
async def test_entladen_waehrend_des_ladens_hinterlaesst_keinen_takt(hass, monkeypatch):
    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    laden, weiter = stromtarif_takt.Store.async_load, asyncio.Event()

    async def langsam(self):
        await weiter.wait()
        return await laden(self)

    monkeypatch.setattr(stromtarif_takt.Store, "async_load", langsam)
    start = hass.async_create_task(stromtarif_takt.eintrag_starten(hass, eintrag))
    await asyncio.sleep(0)
    daten = eintrag.runtime_data
    await stromtarif_takt.eintrag_stoppen(hass, eintrag)
    eintrag.runtime_data = None
    weiter.set()
    await start
    await hass.async_block_till_done(wait_background_tasks=True)

    laeufe = daten.get("stromtarif") or {}
    for lauf in laeufe.values():
        lauf.abmelden()
    assert not laeufe
    assert not anlage.geschrieben


@pytest.mark.parametrize("weg", ["geloescht", "deaktiviert"])
async def test_nach_gescheitertem_entladen_liefert_der_takt_nicht_mehr(
    hass, monkeypatch, freezer, weg
):
    """Sonst bekäme die Wärmepumpe Preise von einem Eintrag, den es nicht mehr gibt."""
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus import stromtarif_takt

    anlage = _anlage_mit_tarif()
    _quellzustand(hass)
    eintrag = _eintrag(hass, anlage, EIN)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert anlage.geschrieben
    anlage.geschrieben.clear()

    await eintrag_enden_lassen(hass, monkeypatch, eintrag, weg)
    assert anlage.geschrieben == [("59/103", "1")]
    freezer.tick(timedelta(days=1))
    _quellzustand(hass)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert anlage.geschrieben == [("59/103", "1")]
