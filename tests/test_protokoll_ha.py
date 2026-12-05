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
    from custom_components.heatnexus.client.antwortzeit import Messreihe
    from custom_components.heatnexus.client.transport import TransportMixin
    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.coordinator import WindhagerDataUpdateCoordinator
    from custom_components.heatnexus.verbindung_lauf import VerbindungLauf

HOST = "192.0.2.7"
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


def budget_bauen(hass, anfragen=0, uhr=None):
    return pk.Protokollbudget(
        hass, "abc123", HOST, "Heizhaus", speicher(), anfragen=anfragen, uhr=uhr or Uhr()
    )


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


def test_nur_der_touch_ist_betroffen():
    assert pk.betroffen(TOUCH)
    assert pk.betroffen({"device": "mb6620-TEM/MB6621", "version": "3.3.0"})
    # Nur das InfoWIN Touch zählt; Gateway und InfoWIN Plus bleiben beim gewählten Takt.
    assert not pk.betroffen({"device": "MB6621", "version": "0.10.8"})
    assert not pk.betroffen({"device": "dhcom1bimx6ull/IWP05", "version": "V 2.42"})
    assert not pk.betroffen({})
    assert not pk.betroffen(None)


def test_abstand_folgt_den_anfragen_des_abrufs(hass):
    uhr = Uhr()
    budget = budget_bauen(hass, uhr=uhr)
    # Ein kleiner Abruf bleibt beim gewählten Takt.
    assert budget.abstand(1, 60) == 60
    uhr.vor(60)
    # 30 Anfragen kosten 30 Anteile des Tagesbudgets an Zeit.
    assert budget.abstand(30, 60) == math.ceil(30 * pk.KOSTEN_S)
    uhr.vor(budget.abstand_s)
    assert budget.abstand(1, 60) == 60


def test_ein_frueher_abruf_traegt_die_offene_schuld_weiter(hass):
    uhr = Uhr()
    budget = budget_bauen(hass, uhr=uhr)
    budget.abstand(30, 60)
    # Kommt der nächste Abruf vor dem geplanten Abstand, zählt nur die vergangene Zeit.
    uhr.vor(10)
    assert budget.abstand(30, 60) == math.ceil(2 * 30 * pk.KOSTEN_S - 10)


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
    assert stand["schuld_s"] == round(30 * pk.KOSTEN_S)
    assert stand["horizont_gehalten"] is True
    uhr.vor(600)
    assert budget.diagnose()["schuld_s"] == round(30 * pk.KOSTEN_S - 600)
    # Kostet ein Durchlauf mehr als der längste Abstand, wächst das Protokoll schneller als geplant.
    budget.abstand(int(pk.ABSTAND_MAX_S / pk.KOSTEN_S) + 1, 60)
    assert budget.diagnose()["horizont_gehalten"] is False


def test_tagesbudget_reicht_bis_zum_hinweis_ueber_den_horizont():
    tage = pk.HINWEIS_BYTE / pk.ZEILE_BYTE / pk.ANFRAGEN_JE_TAG
    assert tage == pytest.approx(pk.HORIZONT_TAGE, rel=0.01)
    assert pk.HINWEIS_BYTE < pk.DRINGEND_BYTE


async def test_erster_hinweis_ab_der_grenze_und_ein_dringender_danach(hass):
    budget = budget_bauen(hass)
    grenze = -(-pk.HINWEIS_BYTE // pk.ZEILE_BYTE)
    budget.zaehlen(grenze - 1)
    assert hinweis(hass) is None
    budget.zaehlen(1)
    eintrag = hinweis(hass)
    assert eintrag is not None
    assert eintrag.translation_key == "protokoll_voll"
    assert eintrag.severity is ir.IssueSeverity.WARNING
    assert eintrag.is_fixable
    assert dringend(hass) is None
    budget.zaehlen(pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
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
    budget.zaehlen(1)
    ir.async_ignore_issue(hass, DOMAIN, pk.issue_key("abc123", HOST), True)
    assert hinweis(hass).dismissed_version is not None
    budget.zaehlen(pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    zweiter = dringend(hass)
    assert zweiter is not None
    assert zweiter.dismissed_version is None


async def test_zuruecksetzen_leert_zaehler_und_beide_hinweise(hass):
    budget = budget_bauen(hass, anfragen=pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    budget.zaehlen(1)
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
    assert not [feld for feld in stand if "paus" in feld]


async def test_zaehler_ueberlebt_den_neustart(hass, hass_storage):
    gespeichert(hass_storage, HOST, 12345)
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus")
    assert budget.anfragen == 12345
    assert budget.seit == "2026-11-01T00:00:00+00:00"


async def test_unlesbarer_speicher_beginnt_bei_null(hass, hass_storage):
    hass_storage[pk.store_key("abc123", HOST)] = {
        "version": pk.STORE_VERSION,
        "key": pk.store_key("abc123", HOST),
        "data": {"anfragen": "viele"},
    }
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus")
    assert budget.anfragen == 0


async def test_speicher_ohne_dict_beginnt_bei_null(hass, hass_storage):
    hass_storage[pk.store_key("abc123", HOST)] = {
        "version": pk.STORE_VERSION,
        "key": pk.store_key("abc123", HOST),
        "data": ["kein", "dict"],
    }
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus")
    assert budget.anfragen == 0


NEU = "192.0.2.8"


async def test_zaehler_zieht_sofort_mit_der_adresse_um(hass, hass_storage):
    gespeichert(hass_storage, HOST, 777)
    await pk.umziehen(hass, "abc123", HOST, NEU)
    assert hass_storage[pk.store_key("abc123", NEU)]["data"]["anfragen"] == 777
    assert pk.store_key("abc123", HOST) not in hass_storage
    budget = await pk.Protokollbudget.laden(hass, "abc123", NEU, "Heizhaus")
    assert budget.anfragen == 777


async def test_umzug_ohne_zaehler_legt_keinen_an(hass, hass_storage):
    await pk.umziehen(hass, "abc123", HOST, NEU)
    assert pk.store_key("abc123", NEU) not in hass_storage


async def test_laufendes_budget_zaehlt_unter_der_neuen_adresse_weiter(hass, hass_storage):
    gespeichert(hass_storage, HOST, 777)
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus")
    await budget.async_umziehen(NEU)
    budget.zaehlen(3)
    await budget.async_entladen()
    assert hass_storage[pk.store_key("abc123", NEU)]["data"]["anfragen"] == 780
    assert pk.store_key("abc123", HOST) not in hass_storage


async def test_umzug_zeigt_den_hinweis_unter_der_neuen_adresse(hass, hass_storage):
    gespeichert(hass_storage, HOST, pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus")
    assert dringend(hass) is not None
    await budget.async_umziehen(NEU)
    neu = ir.async_get(hass).async_get_issue(DOMAIN, pk.dringend_key("abc123", NEU))
    assert neu is not None
    assert neu.data["host"] == NEU


async def test_entferntes_budget_schreibt_nichts_mehr(hass, hass_storage):
    gespeichert(hass_storage, HOST, 777)
    budget = await pk.Protokollbudget.laden(hass, "abc123", HOST, "Heizhaus")
    await budget.async_entfernen()
    assert pk.store_key("abc123", HOST) not in hass_storage
    # Das Entladen nach dem Entfernen der Steuerung legt Speicher und Hinweis nicht wieder an.
    budget.zaehlen(pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    await budget.async_entladen()
    assert pk.store_key("abc123", HOST) not in hass_storage
    assert hinweis(hass) is None and dringend(hass) is None


async def test_entfernen_ohne_geladene_anlage_loescht_den_speicher(hass, hass_storage):
    gespeichert(hass_storage, HOST, 777)
    await pk.entfernen(hass, "abc123", HOST)
    assert pk.store_key("abc123", HOST) not in hass_storage


async def test_entladen_speichert_sofort(hass):
    budget = budget_bauen(hass)
    budget.zaehlen(5)
    await budget.async_entladen()
    budget._store.async_save.assert_awaited_once_with({"anfragen": 5, "seit": budget.seit})


def client_bauen(anfragen_je_abruf):
    client = MagicMock()
    client.auth_errors = 0
    client.erster_abruf = False
    client.noch_offen = 0
    client.messreihe = Messreihe()
    client.anfragen_insgesamt = 0
    client.anfragen_im_abruf = 0
    client.anfrage_zaehlen = MethodType(TransportMixin.anfrage_zaehlen, client)
    client.geraeteinfo = {}
    client.close = AsyncMock()

    async def fetch_all(budget=None):
        for _ in range(anfragen_je_abruf):
            client.anfrage_zaehlen()
        return {"oids": {}, "devices": []}

    client.fetch_all = AsyncMock(side_effect=fetch_all)
    return client


def koordinator(hass, client, budget):
    eintrag = MagicMock()
    eintrag.entry_id = "abc123"
    lauf = VerbindungLauf(hass, "abc123", HOST, "Heizhaus", speicher(), [])
    coordinator = WindhagerDataUpdateCoordinator(hass, client, eintrag, HOST, "Heizhaus", lauf, 60)
    coordinator.protokoll = budget
    return coordinator


async def test_koordinator_zaehlt_alles_und_streckt_nur_um_den_durchlauf(hass):
    client = client_bauen(40)
    # Anfragen vor dem ersten Durchlauf, etwa vom Einlesen.
    client.anfragen_insgesamt = 500
    uhr = Uhr()
    budget = budget_bauen(hass, uhr=uhr)
    coordinator = koordinator(hass, client, budget)
    await coordinator._async_update_data()
    assert budget.anfragen == 540
    durchlauf = timedelta(seconds=math.ceil(40 * pk.KOSTEN_S))
    assert coordinator.update_interval == durchlauf
    # Auch zwischen zwei Durchläufen zählt jede Anfrage, streckt den Abstand aber nicht.
    client.anfragen_insgesamt += 500
    uhr.vor(budget.abstand_s)
    await coordinator._async_update_data()
    assert budget.anfragen == 1080
    assert coordinator.update_interval == durchlauf


async def test_gleichzeitige_anfragen_zaehlen_strecken_den_abstand_aber_nicht(hass):
    client = client_bauen(40)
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
    budget = budget_bauen(hass)
    coordinator = koordinator(hass, client, budget)
    await coordinator._async_update_data()
    await nebenher
    assert budget.anfragen == 2040
    assert coordinator.update_interval == timedelta(seconds=math.ceil(40 * pk.KOSTEN_S))


async def test_ein_fehler_beim_zaehlen_verdeckt_das_ergebnis_nicht(hass, caplog):
    client = client_bauen(40)
    budget = budget_bauen(hass)
    budget.abstand = MagicMock(side_effect=RuntimeError("kaputt"))
    coordinator = koordinator(hass, client, budget)
    assert await coordinator._async_update_data() == {"oids": {}, "devices": []}
    assert "Zugriffsprotokoll" in caplog.text


async def test_ein_fehler_beim_zaehlen_verdeckt_die_abgewiesene_anmeldung_nicht(hass):
    from homeassistant.exceptions import ConfigEntryAuthFailed

    client = client_bauen(40)
    client.auth_errors = 99
    budget = budget_bauen(hass)
    budget.abstand = MagicMock(side_effect=RuntimeError("kaputt"))
    coordinator = koordinator(hass, client, budget)
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


def test_diagnose_export_nennt_das_zugriffsprotokoll(hass):
    from custom_components.heatnexus import diagnostics

    from .test_diagnostics import _coordinator

    koordinator_ohne = _coordinator()
    assert diagnostics._anlage(koordinator_ohne)["zugriffsprotokoll"] is None
    mit_touch = _coordinator()
    mit_touch.protokoll = budget_bauen(hass, anfragen=1000)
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
    client = client_bauen(40)
    coordinator = koordinator(hass, client, None)
    await coordinator._async_update_data()
    assert coordinator.protokoll is None
    client.geraeteinfo = dict(TOUCH)
    await coordinator._async_update_data()
    # Die Anfragen seit dem Start zählen mit.
    assert coordinator.protokoll.anfragen == 80
    await coordinator.protokoll_abschliessen()
    assert hass_storage[pk.store_key("abc123", HOST)]["data"]["anfragen"] == 80


async def test_entladen_zaehlt_den_offenen_rest(hass):
    from custom_components.heatnexus import _anlage_schliessen

    client = client_bauen(40)
    budget = budget_bauen(hass)
    coordinator = koordinator(hass, client, budget)
    await coordinator._async_update_data()
    client.anfragen_insgesamt += 7
    await _anlage_schliessen(coordinator)
    assert budget.anfragen == 47
    budget._store.async_save.assert_awaited_with({"anfragen": 47, "seit": budget.seit})


async def test_koordinator_ohne_touch_bleibt_beim_takt(hass):
    client = client_bauen(40)
    coordinator = koordinator(hass, client, None)
    await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=60)


async def test_ueber_der_zweiten_schwelle_laeuft_der_abruf_weiter(hass):
    client = client_bauen(40)
    budget = budget_bauen(hass, anfragen=pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    coordinator = koordinator(hass, client, budget)
    coordinator.data = {"oids": {}, "devices": []}
    for _ in range(3):
        await coordinator._async_update_data()
    assert client.fetch_all.await_count == 3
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
    budget.zaehlen(1)
    assert dringend(hass) is not None
    await pk.zuruecksetzen(hass, "abc123", HOST)
    assert hinweis(hass) is None
    assert dringend(hass) is None
    gespeichert = hass_storage[pk.store_key("abc123", HOST)]["data"]
    assert gespeichert["anfragen"] == 0


@pytest.mark.parametrize("veraltet", [NEU, ""])
async def test_reparatur_mit_veralteten_daten_raeumt_nur_den_hinweis_ab(
    hass, hass_storage, veraltet
):
    eintrag_anlegen(hass)
    pk.Protokollbudget(
        hass, "abc123", veraltet, "Heizhaus", speicher(), anfragen=pk.DRINGEND_BYTE // pk.ZEILE_BYTE
    ).zaehlen(1)
    schluessel = pk.dringend_key("abc123", veraltet)
    assert ir.async_get(hass).async_get_issue(DOMAIN, schluessel) is not None
    await pk.zuruecksetzen(hass, "abc123", veraltet)
    assert ir.async_get(hass).async_get_issue(DOMAIN, schluessel) is None
    assert pk.store_key("abc123", veraltet) not in hass_storage


async def test_reparaturablauf_bestaetigt_den_neustart(hass, monkeypatch):
    from custom_components.heatnexus import repairs

    aufgerufen = []

    async def zuruecksetzen(_hass, entry_id, host):
        aufgerufen.append((entry_id, host))

    monkeypatch.setattr(pk, "zuruecksetzen", zuruecksetzen)
    ablauf = await repairs.async_create_fix_flow(
        hass,
        pk.issue_key("abc123", HOST),
        {"entry_id": "abc123", "host": HOST, "anlage": "Heizhaus"},
    )
    ablauf.hass = hass
    ergebnis = await ablauf.async_step_init()
    assert ergebnis["step_id"] == "confirm"
    ergebnis = await ablauf.async_step_confirm({})
    assert ergebnis["type"] == "create_entry"
    assert aufgerufen == [("abc123", HOST)]


async def test_reparaturablauf_gilt_auch_fuer_den_dringenden_hinweis(hass):
    from custom_components.heatnexus import repairs

    ablauf = await repairs.async_create_fix_flow(
        hass,
        pk.dringend_key("abc123", HOST),
        {"entry_id": "abc123", "host": HOST, "anlage": "Heizhaus"},
    )
    ablauf.hass = hass
    ergebnis = await ablauf.async_step_init()
    assert ergebnis["step_id"] == "confirm"
    assert set(ergebnis["description_placeholders"]) == {"anlage", "hinweis_mb", "dringend_mb"}
    assert "protokoll_dringend" in repairs.ADRESSHINWEISE


TEXTE = Path(__file__).resolve().parent.parent / "custom_components" / "heatnexus"
SPRACHDATEIEN = (
    "translations/de.json",
    "translations/en.json",
    "translations/nl.json",
    "strings.json",
)
# Wörter, mit denen ein Text ein Anhalten des Abrufs nennen würde, je Sprache.
ANHALTEN = re.compile(r"anh[aä]lt|angehalten|hält[^.]* an\b|paus|stop|gestopt|pauz", re.IGNORECASE)


def _schluessel(baum, pfad=()):
    for name, wert in baum.items():
        yield (*pfad, name)
        if isinstance(wert, dict):
            yield from _schluessel(wert, (*pfad, name))


@pytest.mark.parametrize("datei", SPRACHDATEIEN)
def test_kein_text_und_kein_schluessel_nennt_ein_anhalten(datei):
    texte = json.loads((TEXTE / datei).read_text(encoding="utf-8"))
    verwaist = [
        pfad
        for bereich in ("issues", "exceptions")
        for pfad in _schluessel(texte[bereich], (bereich,))
        if "protokoll_pause" in pfad
    ]
    assert not verwaist
    for kennung in ("protokoll_voll", "protokoll_dringend"):
        eintrag = texte["issues"][kennung]
        schritt = eintrag["fix_flow"]["step"]["confirm"]
        for text in (eintrag["title"], schritt["title"], schritt["description"]):
            assert not ANHALTEN.search(text), text
        assert "{pause_mb}" not in schritt["description"]
    assert (
        "{dringend_mb}"
        in texte["issues"]["protokoll_dringend"]["fix_flow"]["step"]["confirm"]["description"]
    )


@pytest.mark.parametrize("datei", SPRACHDATEIEN)
def test_beide_hinweise_trennen_absaetze_mit_leerzeile_und_sprechen_unpersoenlich(datei):
    texte = json.loads((TEXTE / datei).read_text(encoding="utf-8"))
    for kennung in ("protokoll_voll", "protokoll_dringend"):
        text = texte["issues"][kennung]["fix_flow"]["step"]["confirm"]["description"]
        absaetze = text.split("\n\n")
        assert len(absaetze) == 4, kennung
        assert not [absatz for absatz in absaetze if "\n" in absatz], kennung
        if datei.endswith("de.json"):
            assert not re.search(r"\bSie\b", text), kennung
