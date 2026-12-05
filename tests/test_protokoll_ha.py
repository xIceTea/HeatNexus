"""Zugriffsprotokoll des InfoWIN Touch: zählen, Abstand halten, zweimal melden, zurücksetzen."""

from __future__ import annotations

from datetime import timedelta
import json
import math
from pathlib import Path
import re
from unittest.mock import AsyncMock, MagicMock

import pytest

from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import protokoll as pk
    from custom_components.heatnexus.client.antwortzeit import Messreihe
    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.coordinator import WindhagerDataUpdateCoordinator
    from custom_components.heatnexus.verbindung_lauf import VerbindungLauf

HOST = "192.0.2.7"
TOUCH = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}


def speicher():
    store = MagicMock()
    store.async_save = AsyncMock()
    store.async_delay_save = MagicMock()
    return store


def budget_bauen(hass, anfragen=0):
    return pk.Protokollbudget(hass, "abc123", HOST, "Heizhaus", speicher(), anfragen=anfragen)


def hinweis(hass):
    return ir.async_get(hass).async_get_issue(DOMAIN, pk.issue_key("abc123", HOST))


def dringend(hass):
    return ir.async_get(hass).async_get_issue(DOMAIN, pk.dringend_key("abc123", HOST))


def test_nur_der_touch_ist_betroffen():
    assert pk.betroffen(TOUCH)
    assert pk.betroffen({"device": "mb6620-TEM/MB6621", "version": "3.3.0"})
    # Gateway 0.10.x und InfoWIN Plus schreiben kein Protokoll dieser Art bzw. ohne Feldbefund.
    assert not pk.betroffen({"device": "MB6621", "version": "0.10.8"})
    assert not pk.betroffen({"device": "dhcom1bimx6ull/IWP05", "version": "V 2.42"})
    assert not pk.betroffen({})
    assert not pk.betroffen(None)


def test_abstand_folgt_den_anfragen_des_abrufs(hass):
    budget = budget_bauen(hass)
    # Ein kleiner Abruf bleibt beim gewählten Takt.
    assert budget.abstand(1, 60) == 60
    # 30 Anfragen kosten 30 Anteile des Tagesbudgets an Zeit.
    assert budget.abstand(30, 60) == math.ceil(30 * 86400 / pk.ANFRAGEN_JE_TAG)
    assert budget.abstand(1, 60) == 60


def test_grosser_abruf_wird_auf_die_folgenden_umgelegt(hass):
    budget = budget_bauen(hass)
    # Ein Abstand dauert höchstens eine Stunde; der Rest bleibt als Schuld stehen.
    assert budget.abstand(5000, 60) == pk.ABSTAND_MAX_S
    assert budget.abstand(0, 60) == pk.ABSTAND_MAX_S
    tage = 0.0
    for _ in range(100):
        tage += budget.abstand(0, 60)
    assert budget.abstand(0, 60) == 60
    # Über alle Abrufe hinweg hält der Abstand das Tagesbudget ein.
    assert tage + 2 * pk.ABSTAND_MAX_S >= 5000 * 86400 / pk.ANFRAGEN_JE_TAG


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
    hass_storage[pk.store_key("abc123", HOST)] = {
        "version": pk.STORE_VERSION,
        "key": pk.store_key("abc123", HOST),
        "data": {"anfragen": 12345, "seit": "2026-11-01T00:00:00+00:00"},
    }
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


async def test_zaehler_zieht_mit_der_adresse_um(hass, hass_storage):
    neu = "192.0.2.8"
    hass_storage[pk.store_key("abc123", HOST)] = {
        "version": pk.STORE_VERSION,
        "key": pk.store_key("abc123", HOST),
        "data": {"anfragen": 777, "seit": "2026-11-01T00:00:00+00:00"},
    }
    hass.data.setdefault(pk.UMZUG, {})[("abc123", neu)] = HOST
    budget = await pk.Protokollbudget.laden(hass, "abc123", neu, "Heizhaus")
    assert budget.anfragen == 777
    assert hass_storage[pk.store_key("abc123", neu)]["data"]["anfragen"] == 777
    assert pk.store_key("abc123", HOST) not in hass_storage
    assert not hass.data[pk.UMZUG]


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

    async def fetch_all(budget=None):
        client.anfragen_insgesamt += anfragen_je_abruf
        return {"oids": {}, "devices": []}

    client.fetch_all = AsyncMock(side_effect=fetch_all)
    return client


def koordinator(hass, client, budget):
    eintrag = MagicMock()
    eintrag.entry_id = "abc123"
    lauf = VerbindungLauf(hass, "abc123", HOST, "Heizhaus", speicher(), [])
    return WindhagerDataUpdateCoordinator(
        hass, client, eintrag, HOST, "Heizhaus", lauf, 60, protokoll=budget
    )


async def test_koordinator_zaehlt_und_streckt_den_abstand(hass):
    client = client_bauen(40)
    client.anfragen_insgesamt = 500
    budget = budget_bauen(hass)
    coordinator = koordinator(hass, client, budget)
    await coordinator._async_update_data()
    assert budget.anfragen == 540
    # Alle Anfragen seit dem Start kosten Zeit, auch die beim Einrichten.
    assert coordinator.update_interval == timedelta(seconds=pk.ABSTAND_MAX_S)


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


async def test_reparatur_setzt_zurueck_ohne_geladene_anlage(hass, hass_storage):
    budget = budget_bauen(hass, anfragen=pk.DRINGEND_BYTE // pk.ZEILE_BYTE)
    budget.zaehlen(1)
    assert dringend(hass) is not None
    await pk.zuruecksetzen(hass, "abc123", HOST)
    assert hinweis(hass) is None
    assert dringend(hass) is None
    gespeichert = hass_storage[pk.store_key("abc123", HOST)]["data"]
    assert gespeichert["anfragen"] == 0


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
