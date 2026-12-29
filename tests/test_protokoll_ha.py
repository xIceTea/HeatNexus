"""Zugriffsprotokoll des InfoWIN Touch: zählen, Abstand halten, zweimal melden, zurücksetzen."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import json
import math
from pathlib import Path
import re
from types import MethodType
from unittest.mock import AsyncMock, MagicMock

import pytest

from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import protokoll as pk
    from custom_components.heatnexus.client import abrufumfang as au
    from custom_components.heatnexus.client.gemeinsam import ist_touch
    from custom_components.heatnexus.client.transport import TransportMixin
    from custom_components.heatnexus.const import (
        CONF_LAUFZEIT,
        CONF_SYSTEMS,
        DOMAIN,
        PROFIL_SCHONGANG,
        PROFIL_STANDARD,
    )

HOST = "192.0.2.7"


def kosten(laufzeit=60):
    return au.kosten_s(laufzeit)


TOUCH = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}


def speicher():
    store = MagicMock()
    store.async_save = AsyncMock()
    store.async_delay_save = MagicMock()
    return store


class Uhr:
    """Stellbare Uhr; die Schuld des Budgets sinkt nur mit der Zeit, die hier vergeht."""

    jetzt = 1000.0

    def __call__(self):
        return self.jetzt

    def vor(self, sekunden):
        self.jetzt += sekunden


class Anlage:
    """Zähler und Profil eines Clients, wie das Budget sie liest."""

    def __init__(self, profil=None):
        """Ohne Wahl im Schongang, wie am Touch voreingestellt."""
        self.anfragen_insgesamt = 0
        self.profil = profil or PROFIL_SCHONGANG


def budget_bauen(hass, anfragen=0, uhr=None, anlage=None):
    return pk.Protokollbudget(
        hass,
        "abc123",
        HOST,
        "Heizhaus",
        speicher(),
        anlage or Anlage(),
        anfragen=anfragen,
        uhr=uhr or Uhr(),
    )


def zaehlen(budget, anzahl):
    """Der Client stellt `anzahl` Anfragen; danach führt der Coordinator das Budget nach."""
    budget._anlage.anfragen_insgesamt += anzahl
    budget.nachfuehren()


def gespeichert(hass_storage, host, anfragen):
    hass_storage[pk.store_key("abc123", host)] = {
        "version": pk.STORE_VERSION,
        "key": pk.store_key("abc123", host),
        "data": {"anfragen": anfragen, "seit": "2026-11-01T00:00:00+00:00"},
    }


def hinweis(hass):
    return ir.async_get(hass).async_get_issue(DOMAIN, pk.issue_key("abc123", HOST))


def dringend(hass):
    return ir.async_get(hass).async_get_issue(DOMAIN, pk.dringend_key("abc123", HOST))


def unbekannt(hass, host=HOST):
    return ir.async_get(hass).async_get_issue(DOMAIN, pk.unbekannt_key("abc123", host))


async def laden(hass, host=HOST):
    return await pk.Protokollbudget.laden(hass, "abc123", host, "Heizhaus", Anlage())


def test_nur_der_touch_ist_betroffen():
    assert ist_touch(TOUCH)
    assert ist_touch({"device": "mb6620-TEM/MB6621", "version": "3.3.0"})
    # Nur das InfoWIN Touch zählt; Gateway und InfoWIN Plus bleiben beim gewählten Takt.
    assert not ist_touch({"device": "MB6621", "version": "0.10.8"})
    assert not ist_touch({"device": "dhcom1bimx6ull/IWP05", "version": "V 2.42"})
    assert not ist_touch({})
    assert not ist_touch(None)


def test_abstand_folgt_den_anfragen_des_abrufs(hass):
    uhr = Uhr()
    budget = budget_bauen(hass, uhr=uhr)
    # Ein kleiner Abruf bleibt beim gewählten Takt.
    assert budget.abstand(1, 60) == 60
    uhr.vor(60)
    # 30 Anfragen kosten 30 Anteile des Tagesbudgets an Zeit.
    assert budget.abstand(30, 60) == math.ceil(30 * kosten())
    uhr.vor(budget.abstand_s)
    assert budget.abstand(1, 60) == 60


def test_ein_frueher_abruf_traegt_die_offene_schuld_weiter(hass):
    uhr = Uhr()
    budget = budget_bauen(hass, uhr=uhr)
    budget.abstand(30, 60)
    # Kommt der nächste Abruf vor dem geplanten Abstand, zählt nur die vergangene Zeit.
    uhr.vor(10)
    assert budget.abstand(30, 60) == math.ceil(2 * 30 * kosten() - 10)


def test_die_schuld_ist_begrenzt(hass):
    uhr = Uhr()
    budget = budget_bauen(hass, uhr=uhr)
    # Ein Abstand dauert höchstens eine Stunde; darüber hinaus bleibt nur begrenzt Schuld stehen.
    assert budget.abstand(5000, 60) == pk.ABSTAND_MAX_S
    assert pk.SCHULD_MAX_S >= pk.ABSTAND_MAX_S
    uhr.vor(pk.SCHULD_MAX_S)
    # Nach einer Entlastung gilt wieder der gewählte Takt, sobald die Obergrenze abgetragen ist.
    assert budget.abstand(1, 60) == 60


def test_diagnose_nennt_schuld_und_ob_der_horizont_haelt(hass):
    uhr = Uhr()
    budget = budget_bauen(hass, uhr=uhr)
    assert budget.diagnose()["horizont_gehalten"] is None
    budget.abstand(30, 60)
    stand = budget.diagnose()
    assert stand["schuld_s"] == round(30 * kosten())
    assert stand["horizont_gehalten"] is True
    uhr.vor(600)
    assert budget.diagnose()["schuld_s"] == round(30 * kosten() - 600)
    # Kostet ein Durchlauf mehr als der längste Abstand, wächst das Protokoll schneller als geplant.
    budget.abstand(int(pk.ABSTAND_MAX_S / kosten()) + 1, 60)
    assert budget.diagnose()["horizont_gehalten"] is False


@pytest.mark.parametrize("laufzeit", [7, 14, 30, 60, 120])
def test_tagesbudget_reicht_bis_zum_hinweis_ueber_die_gewaehlte_laufzeit(laufzeit):
    tage = pk.HINWEIS_BYTE / pk.ZEILE_BYTE / au.anfragen_je_tag(laufzeit)
    assert tage == pytest.approx(laufzeit, rel=0.01)
    assert pk.HINWEIS_BYTE < pk.DRINGEND_BYTE


def test_die_gewaehlte_laufzeit_bestimmt_den_abstand(hass):
    budget = budget_bauen(hass)
    budget.laufzeit_tage = 14
    assert budget.abstand(30, 60) == math.ceil(30 * kosten(14))
    assert budget.diagnose()["laufzeit_tage"] == 14
    assert budget.diagnose()["anfragen_je_tag_budget"] == au.anfragen_je_tag(14)


@pytest.mark.parametrize(("profil", "erwartet"), [("schongang", True), ("standard", False)])
def test_das_budget_gilt_nur_im_schongang(hass, profil, erwartet):
    assert budget_bauen(hass, anlage=Anlage(profil)).unter_budget is erwartet


async def test_das_budget_liest_die_laufzeit_aus_den_optionen(hass, hass_storage):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    MockConfigEntry(
        domain=DOMAIN,
        entry_id="abc123",
        data={CONF_SYSTEMS: [{"host": HOST}]},
        options={HOST: {CONF_LAUFZEIT: 14}},
    ).add_to_hass(hass)
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus", Anlage())
    assert budget.laufzeit_tage == 14


async def test_neue_laufzeit_gilt_ohne_neuladen_im_naechsten_durchlauf(hass):
    from types import SimpleNamespace
    from unittest.mock import patch

    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import _async_options_updated

    eintrag = MockConfigEntry(
        domain=DOMAIN, data={CONF_SYSTEMS: [{"host": HOST}]}, options={HOST: {CONF_LAUFZEIT: 14}}
    )
    eintrag.add_to_hass(hass)
    budget = budget_bauen(hass)
    eintrag.runtime_data = {
        "optionen": {HOST: {CONF_LAUFZEIT: 60}},
        "umfang": {HOST: {"laufzeit_tage": 60}},
        "coordinators": {
            HOST: SimpleNamespace(
                protokoll=budget, client=SimpleNamespace(profil_vorgabe="schongang")
            )
        },
    }
    with patch.object(hass.config_entries, "async_reload", AsyncMock()) as neu_laden:
        await _async_options_updated(hass, eintrag)
    neu_laden.assert_not_called()
    assert budget.abstand(30, 60) == math.ceil(30 * kosten(14))
    assert eintrag.runtime_data["umfang"][HOST]["laufzeit_tage"] == 14


async def test_erster_hinweis_ab_der_grenze_und_ein_dringender_danach(hass):
    budget = budget_bauen(hass)
    grenze = -(-pk.HINWEIS_BYTE // pk.ZEILE_BYTE)
    zaehlen(budget, grenze - 1)
    assert hinweis(hass) is None
    zaehlen(budget, 1)
    eintrag = hinweis(hass)
    assert eintrag is not None
    assert eintrag.translation_key == "protokoll_voll"
    assert eintrag.severity is ir.IssueSeverity.WARNING
    assert eintrag.is_fixable
    assert dringend(hass) is None
    zaehlen(budget, pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    zweiter = dringend(hass)
    assert zweiter is not None
    assert zweiter.translation_key == "protokoll_dringend"
    assert zweiter.severity is ir.IssueSeverity.ERROR
    assert zweiter.is_fixable
    # Der dringende Hinweis löst den ersten ab; zwei Einträge zur selben Sache stünden doppelt.
    assert hinweis(hass) is None
    budget._store.async_delay_save.assert_called()


async def test_ein_uebergangener_erster_hinweis_verdeckt_den_dringenden_nicht(hass):
    budget = budget_bauen(hass, anfragen=-(-pk.HINWEIS_BYTE // pk.ZEILE_BYTE))
    zaehlen(budget, 1)
    ir.async_ignore_issue(hass, DOMAIN, pk.issue_key("abc123", HOST), True)
    assert hinweis(hass).dismissed_version is not None
    zaehlen(budget, pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    zweiter = dringend(hass)
    assert zweiter is not None
    assert zweiter.dismissed_version is None


async def test_zuruecksetzen_leert_zaehler_und_beide_hinweise(hass):
    budget = budget_bauen(hass, anfragen=pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    zaehlen(budget, 1)
    assert dringend(hass) is not None
    await budget.zuruecksetzen()
    assert budget.anfragen == 0
    assert hinweis(hass) is None
    assert dringend(hass) is None
    budget._store.async_save.assert_awaited()


def test_diagnose_nennt_beide_schwellen_und_kein_anhalten(hass):
    budget = budget_bauen(hass, anfragen=pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    stand = budget.diagnose()
    assert stand["hinweis_ab_mb"] < stand["dringend_ab_mb"]
    assert stand["dringend"] is True


async def test_zaehler_ueberlebt_den_neustart(hass, hass_storage):
    gespeichert(hass_storage, HOST, 12345)
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus", Anlage())
    assert budget.anfragen == 12345
    assert budget.seit == "2026-11-01T00:00:00+00:00"


@pytest.mark.parametrize("daten", [{"anfragen": "viele"}, ["kein", "dict"]])
async def test_unlesbarer_speicher_beginnt_bei_null(hass, hass_storage, daten):
    hass_storage[pk.store_key("abc123", HOST)] = {
        "version": pk.STORE_VERSION,
        "key": pk.store_key("abc123", HOST),
        "data": daten,
    }
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus", Anlage())
    assert budget.anfragen == 0


@pytest.mark.parametrize("daten", [None, {"anfragen": "viele"}, ["kein", "dict"]])
async def test_ohne_brauchbaren_stand_bittet_ein_hinweis_um_den_neustart(hass, hass_storage, daten):
    if daten is not None:
        gespeichert(hass_storage, HOST, 0)
        hass_storage[pk.store_key("abc123", HOST)]["data"] = daten
    budget = await laden(hass)
    assert budget.diagnose()["stand_unbekannt"] is True
    eintrag = unbekannt(hass)
    assert eintrag.translation_key == "protokoll_unbekannt"
    assert eintrag.severity is ir.IssueSeverity.WARNING
    assert eintrag.is_fixable
    assert hinweis(hass) is None and dringend(hass) is None


async def test_ein_gespeicherter_stand_ohne_merkmal_gilt_als_bekannt(hass, hass_storage):
    gespeichert(hass_storage, HOST, 0)
    budget = await laden(hass)
    zaehlen(budget, 5)
    assert budget.diagnose()["stand_unbekannt"] is False
    assert unbekannt(hass) is None
    await budget.async_entladen()
    assert hass_storage[pk.store_key("abc123", HOST)]["data"] == {
        "anfragen": 5,
        "seit": "2026-11-01T00:00:00+00:00",
    }


async def test_der_unbekannte_stand_bleibt_bis_zur_bestaetigung(hass, hass_storage):
    budget = await laden(hass)
    zaehlen(budget, 5)
    await budget.async_entladen()
    # Der eigene Zähler sagt nichts über die Zeilen davor, auch nicht nach einem Neustart.
    budget = await laden(hass)
    assert budget.anfragen == 5
    assert unbekannt(hass) is not None
    await budget.zuruecksetzen()
    assert unbekannt(hass) is None
    await laden(hass)
    assert unbekannt(hass) is None


async def test_die_schwelle_loest_den_hinweis_zum_unbekannten_stand_ab(hass, hass_storage):
    budget = await laden(hass)
    ir.async_ignore_issue(hass, DOMAIN, pk.unbekannt_key("abc123", HOST), True)
    zaehlen(budget, -(-pk.HINWEIS_BYTE // pk.ZEILE_BYTE))
    assert unbekannt(hass) is None
    assert hinweis(hass).dismissed_version is None


async def umziehen(umzug) -> None:
    umzug.umhaengen(umzug.neu)
    await umzug.kopieren()
    await umzug.abschliessen()


async def test_der_unbekannte_stand_zieht_mit_der_adresse_um(hass, hass_storage):
    budget = await laden(hass)
    await umziehen(budget.umzug(NEU))
    assert unbekannt(hass, NEU).data["host"] == NEU
    await laden(hass, NEU)
    assert unbekannt(hass, NEU) is not None


async def test_bestaetigen_ohne_geladene_anlage_macht_den_stand_bekannt(hass, hass_storage):
    eintrag_anlegen(hass)
    await laden(hass)
    await pk.zuruecksetzen(hass, "abc123", HOST)
    assert unbekannt(hass) is None
    await laden(hass)
    assert unbekannt(hass) is None


NEU = "192.0.2.8"


async def test_zaehler_zieht_sofort_mit_der_adresse_um(hass, hass_storage):
    gespeichert(hass_storage, HOST, 777)
    await umziehen(pk.umzug(hass, "abc123", HOST, NEU))
    assert hass_storage[pk.store_key("abc123", NEU)]["data"]["anfragen"] == 777
    assert pk.store_key("abc123", HOST) not in hass_storage
    budget = await pk.Protokollbudget.laden(hass, "abc123", NEU, "Heizhaus", Anlage())
    assert budget.anfragen == 777


async def test_umzug_ohne_zaehler_legt_keinen_an(hass, hass_storage):
    await umziehen(pk.umzug(hass, "abc123", HOST, NEU))
    assert pk.store_key("abc123", NEU) not in hass_storage


async def test_laufendes_budget_zaehlt_unter_der_neuen_adresse_weiter(hass, hass_storage):
    gespeichert(hass_storage, HOST, 777)
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus", Anlage())
    await umziehen(budget.umzug(NEU))
    zaehlen(budget, 3)
    await budget.async_entladen()
    assert hass_storage[pk.store_key("abc123", NEU)]["data"]["anfragen"] == 780
    assert pk.store_key("abc123", HOST) not in hass_storage


async def test_umzug_zeigt_den_hinweis_unter_der_neuen_adresse(hass, hass_storage):
    gespeichert(hass_storage, HOST, pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus", Anlage())
    assert dringend(hass) is not None
    await umziehen(budget.umzug(NEU))
    neu = ir.async_get(hass).async_get_issue(DOMAIN, pk.dringend_key("abc123", NEU))
    assert neu is not None
    assert neu.data["host"] == NEU


async def test_entferntes_budget_schreibt_nichts_mehr(hass, hass_storage):
    gespeichert(hass_storage, HOST, 777)
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus", Anlage())
    await budget.async_entfernen()
    assert pk.store_key("abc123", HOST) not in hass_storage
    # Das Entladen nach dem Entfernen der Steuerung legt Speicher und Hinweis nicht wieder an.
    zaehlen(budget, pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    await budget.async_entladen()
    assert pk.store_key("abc123", HOST) not in hass_storage
    assert hinweis(hass) is None and dringend(hass) is None


async def test_entfernen_ohne_geladene_anlage_loescht_den_speicher(hass, hass_storage):
    gespeichert(hass_storage, HOST, 777)
    await pk.entfernen(hass, "abc123", HOST)
    assert pk.store_key("abc123", HOST) not in hass_storage


async def test_entladen_speichert_sofort(hass):
    budget = budget_bauen(hass)
    zaehlen(budget, 5)
    await budget.async_entladen()
    budget._store.async_save.assert_awaited_once_with({"anfragen": 5, "seit": budget.seit})


TAKT = 30


def koordinator(hass, budget):
    """Der Koordinator der Verbindungstests; jeder Abruf stellt 40 Anfragen."""
    from .test_verbindung_ha import Uhr as Messuhr
    from .test_verbindung_ha import ablauf_koordinator

    coordinator, _ = ablauf_koordinator(hass, Messuhr())
    client = coordinator.client
    client.anfragen_insgesamt = client.anfragen_im_abruf = 0
    client.anfrage_zaehlen = MethodType(TransportMixin.anfrage_zaehlen, client)
    client.geraeteinfo = {}
    client.ist_touch = False
    client.profil = PROFIL_SCHONGANG
    client.zugriffsprotokoll = None
    client.close = AsyncMock()

    async def fetch_all(budget=None):
        for _ in range(40):
            client.anfrage_zaehlen()
        return {"oids": {}, "devices": []}

    client.fetch_all.side_effect = fetch_all
    if budget is not None:
        # Das Budget liest den Zähler des Clients, an dem es hängt.
        budget._anlage = client
    coordinator.protokoll = budget
    return coordinator


async def test_koordinator_zaehlt_alles_und_streckt_nur_um_den_durchlauf(hass):
    uhr = Uhr()
    budget = budget_bauen(hass, uhr=uhr)
    coordinator = koordinator(hass, budget)
    client = coordinator.client
    # Anfragen vor dem ersten Durchlauf, etwa vom Einlesen.
    client.anfragen_insgesamt = 500
    await coordinator._async_update_data()
    assert budget.anfragen == 540
    durchlauf = timedelta(seconds=math.ceil(40 * kosten()))
    assert coordinator.update_interval == durchlauf
    # Auch zwischen zwei Durchläufen zählt jede Anfrage, streckt den Abstand aber nicht.
    client.anfragen_insgesamt += 500
    uhr.vor(budget.abstand_s)
    await coordinator._async_update_data()
    assert budget.anfragen == 1080
    assert coordinator.update_interval == durchlauf


async def test_gleichzeitige_anfragen_zaehlen_strecken_den_abstand_aber_nicht(hass):
    budget = budget_bauen(hass)
    coordinator = koordinator(hass, budget)
    client = coordinator.client
    begonnen, fertig = asyncio.Event(), asyncio.Event()
    abrufen = client.fetch_all.side_effect

    async def fetch_all(budget=None):
        begonnen.set()
        await fertig.wait()
        return await abrufen(budget)

    client.fetch_all.side_effect = fetch_all

    async def einlesen():
        # Läuft neben dem Durchlauf, etwa das vollständige Einlesen nach einem Update.
        await begonnen.wait()
        for _ in range(2000):
            client.anfrage_zaehlen()
        fertig.set()

    nebenher = asyncio.create_task(einlesen())
    await coordinator._async_update_data()
    await nebenher
    assert budget.anfragen == 2040
    assert coordinator.update_interval == timedelta(seconds=math.ceil(40 * kosten()))


async def test_ein_fehler_beim_zaehlen_verdeckt_das_ergebnis_nicht(hass, caplog):
    budget = budget_bauen(hass)
    budget.abstand = MagicMock(side_effect=RuntimeError("kaputt"))
    coordinator = koordinator(hass, budget)
    assert await coordinator._async_update_data() == {"oids": {}, "devices": []}
    assert "Zugriffsprotokoll" in caplog.text


async def test_ein_fehler_beim_zaehlen_verdeckt_die_abgewiesene_anmeldung_nicht(hass):
    from homeassistant.exceptions import ConfigEntryAuthFailed

    budget = budget_bauen(hass)
    budget.abstand = MagicMock(side_effect=RuntimeError("kaputt"))
    coordinator = koordinator(hass, budget)
    coordinator.client.auth_errors = 99
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_nach_einem_ausfall_erfahren_die_zuhoerer_vom_abgelehnten_passwort(hass):
    from homeassistant.exceptions import ConfigEntryAuthFailed
    from homeassistant.helpers.update_coordinator import UpdateFailed

    coordinator = koordinator(hass, budget_bauen(hass))
    coordinator.last_update_success, coordinator.last_exception = False, UpdateFailed("weg")
    coordinator.client.auth_errors = 99
    gesehen = []
    abmelden = coordinator.async_add_listener(lambda: gesehen.append(coordinator.last_exception))
    for _ in range(2):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    abmelden()
    assert [type(fehler) for fehler in gesehen] == [ConfigEntryAuthFailed]


def test_diagnose_export_nennt_das_zugriffsprotokoll(hass):
    from custom_components.heatnexus import diagnostics

    from .test_diagnostics import _coordinator

    koordinator_ohne = _coordinator()
    assert diagnostics._anlage(koordinator_ohne)["zugriffsprotokoll"] is None
    mit_touch = _coordinator()
    mit_touch.protokoll = budget_bauen(hass, anfragen=1000)
    mit_touch.protokoll.laufzeit_tage = 14
    mit_touch.takt = 60
    assert diagnostics._anlage(mit_touch)["zugriffsprotokoll"] == mit_touch.protokoll.diagnose()


async def test_entfernen_des_eintrags_loescht_den_zaehler(hass, hass_storage, monkeypatch):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    import custom_components.heatnexus as modul

    eintrag = MockConfigEntry(
        domain=DOMAIN, entry_id="abc123", data={CONF_SYSTEMS: [{"host": HOST, "password": "x"}]}
    )
    eintrag.add_to_hass(hass)
    gespeichert(hass_storage, HOST, 777)
    monkeypatch.setattr(modul, "befund_entfernen", AsyncMock())
    monkeypatch.setattr(modul.stromtarif_takt, "entfernen", AsyncMock())
    monkeypatch.setattr(modul.energy_pilot, "entfernen", AsyncMock())
    monkeypatch.setattr(
        modul, "verwaltung_holen", lambda _h: MagicMock(eintrag_entfernt=AsyncMock())
    )
    await modul.async_remove_entry(hass, eintrag)
    assert pk.store_key("abc123", HOST) not in hass_storage


async def test_budget_entsteht_sobald_das_touch_bekannt_ist(hass, hass_storage):
    coordinator = koordinator(hass, None)
    await coordinator._async_update_data()
    assert coordinator.protokoll is None
    coordinator.client.geraeteinfo = dict(TOUCH)
    coordinator.client.ist_touch = True
    await coordinator._async_update_data()
    # Die Anfragen seit dem Start zählen mit.
    assert coordinator.protokoll.anfragen == 80
    await coordinator.async_shutdown()
    assert hass_storage[pk.store_key("abc123", coordinator.host)]["data"]["anfragen"] == 80


async def test_entladen_zaehlt_den_offenen_rest(hass):
    from custom_components.heatnexus import _anlage_schliessen

    budget = budget_bauen(hass)
    coordinator = koordinator(hass, budget)
    await coordinator._async_update_data()
    coordinator.client.anfragen_insgesamt += 7
    await _anlage_schliessen(coordinator)
    assert budget.anfragen == 47
    budget._store.async_save.assert_awaited_with({"anfragen": 47, "seit": budget.seit})


async def test_im_standard_zaehlt_das_touch_mit_ohne_den_abstand_zu_strecken(hass):
    budget = budget_bauen(hass)
    coordinator = koordinator(hass, budget)
    coordinator.client.profil = PROFIL_STANDARD
    await coordinator._async_update_data()
    assert budget.anfragen == 40
    assert coordinator.update_interval == timedelta(seconds=TAKT)


async def test_koordinator_ohne_touch_bleibt_beim_takt(hass):
    coordinator = koordinator(hass, None)
    await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=TAKT)


async def test_ueber_der_zweiten_schwelle_laeuft_der_abruf_weiter(hass):
    budget = budget_bauen(hass, anfragen=pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    coordinator = koordinator(hass, budget)
    coordinator.data = {"oids": {}, "devices": []}
    for _ in range(3):
        await coordinator._async_update_data()
    assert coordinator.client.fetch_all.await_count == 3
    assert budget.anfragen == pk.DRINGEND_BYTE // pk.ZEILE_BYTE + 120
    assert dringend(hass) is not None


def eintrag_anlegen(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    MockConfigEntry(
        domain=DOMAIN, entry_id="abc123", data={CONF_SYSTEMS: [{"host": HOST, "password": "x"}]}
    ).add_to_hass(hass)


async def test_reparatur_setzt_zurueck_ohne_geladene_anlage(hass, hass_storage):
    eintrag_anlegen(hass)
    budget = budget_bauen(hass, anfragen=pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    zaehlen(budget, 1)
    assert dringend(hass) is not None
    await pk.zuruecksetzen(hass, "abc123", HOST)
    assert hinweis(hass) is None
    assert dringend(hass) is None
    assert hass_storage[pk.store_key("abc123", HOST)]["data"]["anfragen"] == 0


@pytest.mark.parametrize("veraltet", [NEU, ""])
async def test_reparatur_mit_veralteten_daten_raeumt_nur_den_hinweis_ab(
    hass, hass_storage, veraltet
):
    eintrag_anlegen(hass)
    budget = pk.Protokollbudget(
        hass,
        "abc123",
        veraltet,
        "Heizhaus",
        speicher(),
        Anlage(),
        anfragen=pk.DRINGEND_BYTE // pk.ZEILE_BYTE,
    )
    zaehlen(budget, 1)
    schluessel = pk.dringend_key("abc123", veraltet)
    assert ir.async_get(hass).async_get_issue(DOMAIN, schluessel) is not None
    await pk.zuruecksetzen(hass, "abc123", veraltet)
    assert ir.async_get(hass).async_get_issue(DOMAIN, schluessel) is None
    assert pk.store_key("abc123", veraltet) not in hass_storage


async def reparaturablauf(hass, kennung):
    from custom_components.heatnexus import repairs

    ablauf = await repairs.async_create_fix_flow(
        hass, kennung, {"entry_id": "abc123", "host": HOST, "anlage": "Heizhaus"}
    )
    ablauf.hass = hass
    return ablauf


async def test_reparaturablauf_bestaetigt_den_neustart(hass, monkeypatch):
    aufgerufen = []

    async def zuruecksetzen(_hass, entry_id, host):
        aufgerufen.append((entry_id, host))

    monkeypatch.setattr(pk, "zuruecksetzen", zuruecksetzen)
    ablauf = await reparaturablauf(hass, pk.issue_key("abc123", HOST))
    ergebnis = await ablauf.async_step_init()
    assert ergebnis["step_id"] == "confirm"
    ergebnis = await ablauf.async_step_confirm({})
    assert ergebnis["type"] == "create_entry"
    assert aufgerufen == [("abc123", HOST)]


@pytest.mark.parametrize("art", ["dringend", "unbekannt"])
async def test_reparaturablauf_gilt_auch_fuer_die_weiteren_hinweise(hass, art):
    from custom_components.heatnexus import repairs

    ablauf = await reparaturablauf(hass, getattr(pk, f"{art}_key")("abc123", HOST))
    ergebnis = await ablauf.async_step_init()
    assert ergebnis["step_id"] == "confirm"
    assert set(ergebnis["description_placeholders"]) == {"anlage", "hinweis_mb", "dringend_mb"}
    assert f"protokoll_{art}" in repairs.ADRESSHINWEISE


TEXTE = Path(__file__).resolve().parent.parent / "custom_components" / "heatnexus"
SPRACHDATEIEN = (
    "translations/de.json",
    "translations/en.json",
    "translations/nl.json",
    "strings.json",
)
HINWEISE = ("protokoll_voll", "protokoll_dringend", "protokoll_unbekannt")
# Wörter, mit denen ein Text ein Anhalten des Abrufs nennen würde, je Sprache.
ANHALTEN = re.compile(r"anh[aä]lt|angehalten|hält[^.]* an\b|paus|stop|gestopt|pauz", re.IGNORECASE)


@pytest.mark.parametrize("datei", SPRACHDATEIEN)
def test_kein_text_nennt_ein_anhalten(datei):
    texte = json.loads((TEXTE / datei).read_text(encoding="utf-8"))
    for kennung in HINWEISE:
        eintrag = texte["issues"][kennung]
        schritt = eintrag["fix_flow"]["step"]["confirm"]
        for text in (eintrag["title"], schritt["title"], schritt["description"]):
            assert not ANHALTEN.search(text), text
    assert (
        "{dringend_mb}"
        in texte["issues"]["protokoll_dringend"]["fix_flow"]["step"]["confirm"]["description"]
    )


@pytest.mark.parametrize("datei", SPRACHDATEIEN)
def test_die_hinweise_trennen_absaetze_mit_leerzeile_und_sprechen_unpersoenlich(datei):
    texte = json.loads((TEXTE / datei).read_text(encoding="utf-8"))
    for kennung in HINWEISE:
        text = texte["issues"][kennung]["fix_flow"]["step"]["confirm"]["description"]
        absaetze = text.split("\n\n")
        assert len(absaetze) == 4, kennung
        assert not [absatz for absatz in absaetze if "\n" in absatz], kennung
        if datei.endswith("de.json"):
            assert not re.search(r"\bSie\b", text), kennung
