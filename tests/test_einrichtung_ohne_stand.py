"""Zwei Steuerungen in einem Eintrag, eine schweigt beim Laden und ist noch nicht eingelesen.

Der Eintrag lädt mit der anderen. Bis die fehlende antwortet, verschwindet im ganzen Eintrag
nichts; danach lädt er von selbst neu.
"""

from __future__ import annotations

import asyncio
import contextlib
from datetime import timedelta
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from . import test_einrichtung_stille as _stille
from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.helpers.storage import Store
    from homeassistant.util import dt as dt_util

    import custom_components.heatnexus as heatnexus
    from custom_components.heatnexus import (
        config_flow,
        const,
        diagnostics,
        einlesen,
        einstellungen_befehle,
        energy_pilot,
        protokoll,
        repairs,
        sparbestand,
        verwaiste,
        waermequelle,
    )
    from custom_components.heatnexus.automatik.verwaltung import verwaltung_holen
    from custom_components.heatnexus.const import DISCOVERY_STORE_VERSION, DOMAIN
    from custom_components.heatnexus.dashboard import dashboard_als_yaml
    from custom_components.heatnexus.erkennungsstand import store_key
    from custom_components.heatnexus.exceptions import InvalidAuth
    from custom_components.heatnexus.hinweise import hinweis_kennung

DA, STILL, NEURON = _stille.DA, _stille.STILL, _stille.NEURON
Client = _stille.Client
_umgebung = _stille._umgebung
zwei = _stille.zwei


@pytest.fixture(autouse=True)
def _grunddaten(_umgebung, monkeypatch):
    """Wer ohne Stand schweigt, scheitert schon an den Grunddaten."""

    async def async_init_basic(self) -> None:
        self.basic_aufgerufen += 1
        art = self.stumm.get(self.host)
        if art == "abgewiesen":
            raise InvalidAuth
        if art == "fehler":
            raise OSError("Netzwerk nicht erreichbar")
        if art == "schweigt":
            await asyncio.Event().wait()

    monkeypatch.setattr(Client, "async_init_basic", async_init_basic)


async def _stand_loeschen(hass, eintrag, *hosts: str) -> None:
    hass.data[DOMAIN]["_discovery_cache"].clear()
    for host in hosts:
        await Store(hass, DISCOVERY_STORE_VERSION, store_key(eintrag, host)).async_remove()


@pytest.fixture
async def ohne(hass, zwei):
    """Der entladene Eintrag; nur zur zweiten Steuerung fehlt der gespeicherte Stand."""
    await _stand_loeschen(hass, zwei, STILL)
    return zwei


class Uhr:
    """`asyncio` für das Nachholen: merkt sich die Pausen und hält nach `runden` an."""

    def __init__(self, runden: int) -> None:
        """Nach so vielen Pausen wartet die nächste, bis der Eintrag entladen ist."""
        self.pausen: list[float] = []
        self.runden = runden
        self.steht = asyncio.Event()

    def __getattr__(self, name: str) -> Any:
        """Alles außer den Pausen kommt vom echten Modul."""
        return getattr(asyncio, name)

    async def sleep(self, dauer: float) -> None:
        if len(self.pausen) == self.runden:
            self.steht.set()
            await asyncio.Event().wait()
        self.pausen.append(dauer)
        await asyncio.sleep(0)


async def _bis(bedingung) -> None:
    for _ in range(1000):
        if bedingung():
            return
        await asyncio.sleep(0.01)
    pytest.fail("Die Bedingung trat nicht ein")


def _nachholer(eintrag) -> list[asyncio.Task]:
    return [a for a in eintrag._background_tasks if a.get_name().startswith(f"{DOMAIN}_nachholen")]


@pytest.mark.parametrize("art", ["fehler", "schweigt", "abgewiesen"])
async def test_der_eintrag_laedt_mit_der_erreichbaren(hass, ohne, art):
    """Nichts der fehlenden Anlage verschwindet, auch nicht über Dialog oder Geräteseite."""
    vorher = _stille._registrierung(hass, ohne)
    geraete = {g.id for g in dr.async_entries_for_config_entry(dr.async_get(hass), ohne.entry_id)}
    Client.stumm[STILL] = art
    await _stille._starten(hass, ohne)
    await asyncio.wait(ohne.runtime_data["hintergrund"], timeout=5)
    await hass.async_block_till_done()

    assert ohne.state is ConfigEntryState.LOADED
    assert ohne.runtime_data["ausstehend"] == {STILL}
    assert _stille._zustand(hass, DA) == "63.5"
    assert _stille._zustand(hass, STILL) == "unavailable"
    assert _stille._registrierung(hass, ohne) == vorher
    assert Client.clients[STILL].geschlossen
    assert await _stille._anmeldungen(hass) == ([STILL] if art == "abgewiesen" else [])
    hinweis = verwaiste.HINWEIS.format(entry_id=ohne.entry_id)
    assert ir.async_get(hass).async_get_issue(DOMAIN, hinweis) is None

    register = dr.async_get(hass)
    eigene = dr.async_entries_for_config_entry(register, ohne.entry_id)
    assert {g.id for g in eigene} == geraete
    for geraet in eigene:
        assert not await heatnexus.async_remove_config_entry_device(hass, ohne, geraet)
    assert verwaiste.entfernen(hass, ohne, ohne.runtime_data["coordinators"]) == 0
    for schritt in ("confirm", "loeschen", "behalten"):
        ablauf = repairs.VerwaisteFlow(ohne.entry_id)
        ablauf.hass, ablauf.flow_id, ablauf.handler = hass, "x", DOMAIN
        ergebnis = await getattr(ablauf, f"async_step_{schritt}")()
        assert ergebnis["reason"] == "nicht_geladen"
    assert _stille._registrierung(hass, ohne) == vorher


@pytest.mark.parametrize("art", ["abruf", "haengt"])
async def test_mit_den_grunddaten_steht_die_steuerung_nicht_mehr_aus(hass, ohne, art):
    """Ihre Kennungen sind bekannt; der Koordinator fragt weiter, geladen wird nichts neu."""
    vorher = _stille._registrierung(hass, ohne)
    Client.stumm[STILL] = art
    await _stille._starten(hass, ohne)
    client = Client.clients[STILL]
    assert ohne.state is ConfigEntryState.LOADED
    assert ohne.runtime_data["ausstehend"] == set()
    assert (client.basic_aufgerufen, client.init_aufgerufen) == (1, 0)
    assert _stille._zustand(hass, STILL) == "unavailable"
    assert _stille._registrierung(hass, ohne) == vorher


async def test_nach_der_antwort_laedt_der_eintrag_einmal_neu(hass, ohne, monkeypatch):
    vorher = _stille._registrierung(hass, ohne)
    monkeypatch.setattr(einlesen, "AUSSTEHEND_PAUSE", 0.01)
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)
    alt = Client.clients[DA]

    Client.stumm.clear()
    await _bis(lambda: Client.clients[DA] is not alt)
    neu = Client.clients[DA]
    await hass.async_block_till_done(wait_background_tasks=True)

    assert ohne.state is ConfigEntryState.LOADED
    assert ohne.runtime_data["ausstehend"] == set()
    assert _stille._zustand(hass, STILL) == "63.5"
    assert _stille._registrierung(hass, ohne) == vorher
    assert Client.clients[DA] is neu
    assert _nachholer(ohne) == []


async def test_eine_langsame_steuerung_kostet_ein_neuladen(hass, ohne, monkeypatch):
    """Ihre Grunddaten dauern länger als die Frist; das Laden beginnt danach mit den gelesenen."""
    monkeypatch.setattr(einlesen, "AUSSTEHEND_PAUSE", 0.01)
    gebaut: list[str] = []
    gelesen: list[bool] = []

    async def langsam(self) -> None:
        gebaut.append(self.host)
        if self.host == STILL and not self.exportiert_gelesen:
            await asyncio.sleep(0.4)
            gelesen.append(True)

    echt = Client.restore_discovery

    def merken(self, daten: dict[str, Any]) -> None:
        echt(self, daten)
        self.exportiert_gelesen = True

    monkeypatch.setattr(Client, "exportiert_gelesen", False, raising=False)
    monkeypatch.setattr(Client, "restore_discovery", merken)
    monkeypatch.setattr(Client, "async_init_basic", langsam)
    await _stille._starten(hass, ohne)
    assert ohne.runtime_data["ausstehend"] == {STILL}
    alt = Client.clients[DA]

    await _bis(lambda: ohne.state is ConfigEntryState.LOADED and Client.clients[DA] is not alt)
    neu = Client.clients[DA]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ohne.runtime_data["ausstehend"] == set()
    assert _stille._zustand(hass, STILL) == "63.5"
    assert Client.clients[DA] is neu
    assert gelesen == [True]
    # Nach den Grunddaten liest der Vollabzug die Steuerung noch ganz ein.
    assert Client.clients[STILL].init_aufgerufen == 1


async def test_das_nachholen_zaehlt_seine_anfragen(hass, ohne, monkeypatch):
    """Sie stehen im Zugriffsprotokoll des InfoWIN Touch wie die der Einrichtung."""
    uhr = Uhr(runden=2)
    monkeypatch.setattr(einlesen, "asyncio", uhr)

    async def nach_sieben_anfragen(self) -> None:
        if self.host == STILL:
            self.geraeteinfo = {"device": "mb6620-TEM/MB6621"}
            self.anfragen_insgesamt += 7
            raise OSError("Netzwerk nicht erreichbar")

    monkeypatch.setattr(Client, "async_init_basic", nach_sieben_anfragen)
    await _stille._starten(hass, ohne)
    await asyncio.wait_for(uhr.steht.wait(), timeout=10)

    ablage = Store(hass, protokoll.STORE_VERSION, protokoll.store_key(ohne.entry_id, STILL))
    # Einmal beim Laden, zweimal beim Nachholen.
    assert (await ablage.async_load())["anfragen"] == 21


async def test_die_ganze_einrichtung_hat_eine_obergrenze(hass, monkeypatch):
    """Home Assistant bräche sonst selbst ab und versuchte es nicht erneut."""
    eintrag = _stille._einrichtung._zwei_anlagen(hass)
    monkeypatch.setattr(heatnexus, "EINRICHTUNG_FRIST", 0.05, raising=False)
    Client.stumm.update({DA: "schweigt", STILL: "haengt"})
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(hass.config_entries.async_setup(eintrag.entry_id), timeout=5)
    assert eintrag.state is ConfigEntryState.SETUP_RETRY
    assert [c.geschlossen for c in Client.clients.values()] == [True, True]

    # Was gelesen ist, bleibt: Der nächste Versuch beginnt mit den Grunddaten.
    Client.stumm.clear()
    monkeypatch.setattr(heatnexus, "EINRICHTUNG_FRIST", 5)
    gemerkt = hass.data[DOMAIN]["_discovery_cache"]
    assert [schluessel.split("|")[0] for schluessel in gemerkt] == [STILL]
    await _stille._vorstellen(hass, 60)
    await _bis(lambda: eintrag.state is ConfigEntryState.LOADED)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert Client.clients[STILL].init_aufgerufen == 1
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_eine_antwort_im_letzten_moment_zaehlt(hass, monkeypatch):
    """Gelingt der erste Abruf erst beim Auswerten der Frist, lädt der Eintrag."""
    abwarten = heatnexus._antworten_abwarten

    async def zu_spaet(vorbereitungen) -> bool:
        await abwarten(vorbereitungen)
        return False

    monkeypatch.setattr(heatnexus, "_antworten_abwarten", zu_spaet)
    eintrag = _stille._einrichtung._zwei_anlagen(hass)
    await _stille._starten(hass, eintrag)
    assert eintrag.state is ConfigEntryState.LOADED
    await hass.config_entries.async_unload(eintrag.entry_id)


def test_die_fristen_liegen_unter_der_von_home_assistant():
    """300 s hat eine Einrichtung; ein voller erster Abruf nach dem Vorabstand passt hinein."""
    assert const.EINRICHTUNG_FRIST <= 240
    assert const.VORABSTAND_FRIST + const.ERSTABRUF_TIMEOUT < const.EINRICHTUNG_FRIST


async def test_eine_dauerhaft_stille_wird_gefragt_und_gemeldet(hass, ohne, monkeypatch):
    """Kein Neuladen, kein offener Client; nach drei Fehlschlägen steht der Hinweis da."""
    uhr = Uhr(runden=5)
    monkeypatch.setattr(einlesen, "asyncio", uhr)
    clients: list[Any] = []
    echt = Client.__init__

    def merken(self, **kwargs: Any) -> None:
        echt(self, **kwargs)
        clients.append(self)

    monkeypatch.setattr(Client, "__init__", merken)
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)
    await asyncio.wait_for(uhr.steht.wait(), timeout=10)

    assert uhr.pausen == [60, 120, 240, 300, 300]
    assert [c.host for c in clients].count(DA) == 1
    assert all(c.geschlossen for c in clients if c.host == STILL)
    meldung = ir.async_get(hass).async_get_issue(
        DOMAIN, hinweis_kennung("nicht_erreichbar", STILL, ohne.entry_id)
    )
    assert meldung.translation_placeholders["anlage"] == "Haus B"


async def test_entladen_beendet_das_nachholen(hass, ohne, monkeypatch):
    monkeypatch.setattr(einlesen, "AUSSTEHEND_PAUSE", 0.01)
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)
    aufgaben = _nachholer(ohne)
    assert len(aufgaben) == 1

    assert await hass.config_entries.async_unload(ohne.entry_id)
    assert aufgaben[0].done()
    Client.stumm.clear()
    await asyncio.sleep(0.05)
    await hass.async_block_till_done()
    assert ohne.state is ConfigEntryState.NOT_LOADED
    assert Client.clients[STILL].geschlossen


async def test_das_loeschen_beendet_das_nachholen_auch_nach_gescheitertem_entladen(hass, ohne):
    """Home Assistant bricht die Aufgaben des Eintrags dann nicht selbst ab."""
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)
    [aufgabe] = _nachholer(ohne)

    bleibt = AsyncMock(return_value=False)
    with patch.object(hass.config_entries, "async_unload_platforms", bleibt):
        assert not await heatnexus.async_unload_entry(hass, ohne)
    await heatnexus.async_remove_entry(hass, ohne)
    assert aufgabe.done()


@pytest.mark.parametrize("beim_laden", ["abgewiesen", "fehler"])
async def test_nach_dem_passwort_der_fehlenden_wird_einmal_gefragt(
    hass, ohne, monkeypatch, beim_laden
):
    """Beim Laden wie beim Nachholen: Der Eintrag bleibt geladen, und kein Versuch fragt erneut."""
    uhr = Uhr(runden=5)
    monkeypatch.setattr(einlesen, "asyncio", uhr)
    gefragt: list[str] = []
    echt = type(ohne).async_start_reauth

    def merken(self, *args: Any, **kwargs: Any) -> None:
        gefragt.append(self.entry_id)
        echt(self, *args, **kwargs)

    monkeypatch.setattr(type(ohne), "async_start_reauth", merken)
    Client.stumm[STILL] = beim_laden
    laden = asyncio.create_task(_stille._starten(hass, ohne))
    await _bis(lambda: STILL in Client.clients and Client.clients[STILL].basic_aufgerufen)
    Client.stumm[STILL] = "abgewiesen"
    await laden
    alt = Client.clients[DA]
    await asyncio.wait_for(uhr.steht.wait(), timeout=10)
    await hass.async_block_till_done()

    assert ohne.state is ConfigEntryState.LOADED
    assert ohne.runtime_data["ausstehend"] == {STILL}
    assert _stille._zustand(hass, DA) == "63.5"
    assert Client.clients[DA] is alt
    assert gefragt == [ohne.entry_id]
    assert await _stille._anmeldungen(hass) == [STILL]


async def test_wird_die_einzige_abgewiesen_scheitert_der_eintrag(hass, ohne):
    await _stand_loeschen(hass, ohne, DA)
    Client.stumm.update({DA: "abgewiesen", STILL: "abgewiesen"})
    await _stille._starten(hass, ohne)

    assert ohne.state is ConfigEntryState.SETUP_ERROR
    assert len(await _stille._anmeldungen(hass)) == 1


@pytest.mark.parametrize("mit_stand", [True, False])
async def test_schweigen_alle_wird_die_einrichtung_wiederholt(hass, ohne, mit_stand):
    if not mit_stand:
        await _stand_loeschen(hass, ohne, DA)
    Client.stumm.update({DA: "fehler", STILL: "fehler"})
    await _stille._starten(hass, ohne)

    assert ohne.state is ConfigEntryState.SETUP_RETRY
    assert [c.geschlossen for c in Client.clients.values()] == [True, True]


def _altern(hass, hass_storage, eintrag, *hosts: str) -> Any:
    hass.data[DOMAIN]["_discovery_cache"].clear()
    alt = dt_util.utcnow() - timedelta(days=90)
    for host in hosts:
        hass_storage[store_key(eintrag, host)]["data"]["saved"] = alt.isoformat()
    return alt


async def test_ein_alter_stand_wird_beim_start_neu_gelesen(hass, zwei, hass_storage):
    """Über 30 Tage alt: Antwortet die Steuerung, zählt nur, was sie jetzt meldet."""
    _altern(hass, hass_storage, zwei, DA, STILL)
    await _stille._starten(hass, zwei)
    await hass.async_block_till_done(wait_background_tasks=True)
    for client in Client.clients.values():
        assert not client.wiederherstellt
        assert (client.basic_aufgerufen, client.init_aufgerufen) == (1, 1)


async def test_der_ersatzstand_kommt_ohne_anfrage_aus(hass, zwei, monkeypatch):
    """Das Nachlegen aufgenommener Werte wartete sonst ohne Obergrenze auf die stille Steuerung."""
    gefragt = []

    async def nachlegen(client, *_: Any) -> bool:
        if client.host == STILL:
            gefragt.append(client.host)
            await asyncio.Event().wait()
        return True

    monkeypatch.setattr(heatnexus.aufnehmen, "nachlegen", nachlegen)
    await _stille._starten(hass, zwei)
    assert zwei.state is ConfigEntryState.LOADED
    assert gefragt == [STILL]
    assert Client.clients[STILL].wiederherstellt


async def test_geraeteangaben_machen_einen_alten_stand_nicht_frisch(hass, zwei, hass_storage):
    _altern(hass, hass_storage, zwei, STILL)
    hass_storage[store_key(zwei, STILL)]["data"]["data"].pop("geraeteinfo")
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, zwei)
    assert Client.clients[STILL].wiederherstellt
    assert not [s for s in hass.data[DOMAIN]["_discovery_cache"] if s.startswith(STILL)]


def test_nach_dem_entladen_fragt_niemand_nach_dem_passwort():
    eintrag = SimpleNamespace(runtime_data=None)
    einlesen.neu_anmelden(None, eintrag, STILL)


async def test_schweigen_alle_hilft_auch_ein_alter_stand_nicht(hass, zwei, hass_storage):
    _altern(hass, hass_storage, zwei, DA, STILL)
    Client.stumm.update({DA: "fehler", STILL: "fehler"})
    await _stille._starten(hass, zwei)
    assert zwei.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.parametrize("art", ["fehler", "schweigt"])
async def test_ein_alter_stand_ersetzt_die_stille_neben_einer_anderen(
    hass, zwei, hass_storage, art
):
    """Ihre Entitäten bleiben bekannt; mit der ersten Antwort liest sie sich frisch ein."""
    schluessel = store_key(zwei, STILL)
    alt = _altern(hass, hass_storage, zwei, STILL)
    vorher = _stille._registrierung(hass, zwei)
    Client.stumm[STILL] = art
    await _stille._starten(hass, zwei)
    client = Client.clients[STILL]
    assert zwei.runtime_data["ausstehend"] == set()
    assert (client.wiederherstellt, client.init_aufgerufen) == (True, 0)
    # Ein Neuladen in diesem Lauf nähme den alten Stand sonst für einen frischen.
    assert not [s for s in hass.data[DOMAIN]["_discovery_cache"] if s.startswith(STILL)]

    Client.stumm.clear()
    await _stille._koordinator(zwei, STILL).async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.init_aufgerufen == 1
    assert dt_util.parse_datetime(hass_storage[schluessel]["data"]["saved"]) > alt
    assert _stille._registrierung(hass, zwei) == vorher


async def test_alte_kennungen_der_geladenen_ziehen_trotzdem_um(hass, ohne, monkeypatch):
    """Ohne die Umstellung entstünde neben der alten Entität eine zweite unter neuer Kennung."""
    neu, alt = f"{NEURON[DA]}-0-0-7-0", "192-0-2-10-1-15-0-0-7-0"
    echt = _stille._deskriptoren
    monkeypatch.setattr(
        _stille,
        "_deskriptoren",
        lambda host: [d | ({"alt_id": alt} if d["id"] == neu else {}) for d in echt(host)],
    )
    hass.data[DOMAIN]["_discovery_cache"].clear()
    await _stand_loeschen(hass, ohne, DA)
    register = er.async_get(hass)
    entity_id = register.async_get_entity_id("sensor", DOMAIN, neu)
    register.async_update_entity(entity_id, new_unique_id=alt)
    anzahl = len(_stille._registrierung(hass, ohne))
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)

    assert register.async_get(entity_id).unique_id == neu
    assert len(_stille._registrierung(hass, ohne)) == anzahl


async def test_vorhandene_ids_und_quellengeraete_bleiben_stehen(hass, ohne):
    """Umbenennen und Entflechten warten, bis der Eintrag vollständig ist."""
    register = dr.async_get(hass)
    geraet = register.async_get_or_create(
        config_entry_id=ohne.entry_id,
        identifiers={(DOMAIN, f"steuerung-{NEURON[STILL]}-{waermequelle.TYP}-q1")},
        name="Kamin",
    )
    entitaeten = er.async_get(hass)
    kennung = f"{NEURON[STILL]}-0-0-7-0"
    entity_id = entitaeten.async_get_entity_id("sensor", DOMAIN, kennung)
    entitaeten.async_update_entity_options(entity_id, DOMAIN, None)
    entitaeten.async_update_entity(entity_id, new_entity_id="sensor.eigene_wahl")
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)

    assert register.async_get(geraet.id) is not None
    assert entitaeten.async_get("sensor.eigene_wahl") is not None


async def test_was_an_der_fehlenden_eingestellt_ist_bleibt_stehen(hass, ohne):
    """Die Merkmale des Sparbestands und des Nutzers zählen erst, wenn ihre Kennungen bekannt sind."""
    register = er.async_get(hass)
    gespart, behalten = (
        register.async_get_entity_id("sensor", DOMAIN, f"{NEURON[STILL]}-0-{teil}")
        for teil in ("0-7-0", "2-1-0")
    )
    register.async_update_entity(gespart, disabled_by=er.RegistryEntryDisabler.INTEGRATION)
    register.async_update_entity_options(gespart, DOMAIN, {sparbestand.MERKMAL: True})
    register.async_update_entity_options(behalten, DOMAIN, {verwaiste.BEHALTEN: True})
    hass.data[DOMAIN]["_abwahl"] = {ohne.entry_id: {"abgewählt": None}}
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)

    assert register.async_get(gespart).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert register.async_get(gespart).options[DOMAIN] == {sparbestand.MERKMAL: True}
    assert verwaiste.behalten(register.async_get(behalten))
    # Eine Abwahl gilt genau einmal; sie wartet auf das Laden mit allen Steuerungen.
    assert hass.data[DOMAIN]["_abwahl"] == {ohne.entry_id: {"abgewählt": None}}


async def test_energy_pilot_und_automatik_der_fehlenden_warten(hass, ohne, monkeypatch):
    """Vorgemerktes gehört zur fehlenden Steuerung; die andere bekommt nichts geschrieben."""
    monkeypatch.setattr(
        Client, "_geraetekennung", lambda self, _praefix: f"{NEURON[self.host]}-0", raising=False
    )
    ablage = energy_pilot.EintragsMerker(hass, ohne)
    offen = {"host": STILL, "praefix": "/1/15/0", "ziel": 1, "seit": time.time()}
    await ablage.offen_aendern(f"{NEURON[STILL]}-0", offen)
    verwaltung = verwaltung_holen(hass)
    await verwaltung.laden()
    kreis = f"{NEURON[STILL]}-1"
    konfig = {"entry_id": ohne.entry_id, "heizkreis": kreis}
    verwaltung._daten["heizkreise"][kreis] = {"konfig": konfig, "zustand": {}}
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)

    assert ohne.state is ConfigEntryState.LOADED
    assert await ablage.offene() == {f"{NEURON[STILL]}-0": offen}
    assert verwaltung.eingerichtet(ohne.entry_id) == [kreis]
    assert verwaltung.laufzeiten == {}
    kennungen = [kennung for bereich, kennung in ir.async_get(hass).issues if bereich == DOMAIN]
    assert kennungen == []


async def test_oberflaechen_und_dienste_kommen_ohne_die_fehlende_aus(hass, ohne, monkeypatch):
    # Den Auszug der geladenen Anlage prüft `test_diagnostics`; die Attrappe kennt ihren Abruf nicht.
    monkeypatch.setattr(diagnostics, "_anlage", lambda _coordinator: {})
    monkeypatch.setattr(diagnostics, "_nachgefragt", AsyncMock(return_value={}))
    hass.config_entries.async_update_entry(
        ohne, options={**ohne.options, DA: {}, STILL: {"laufzeit_tage": 100}}
    )
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)

    texte, _ = await einstellungen_befehle._grundlagen(hass)
    fehlende = einstellungen_befehle._steuerung(hass, ohne, ohne.data["systems"][1], texte)
    assert fehlende["zustand"] == "nicht_verbunden"
    assert "Haus A" in dashboard_als_yaml(hass)
    assert waermequelle.kessel_am_bus(hass, ohne, STILL) is None
    # Zieht sie auf eine neue Adresse um, führt der Eintrag sie nach.
    assert not config_flow._erreichbar(ohne, STILL)
    assert config_flow._erreichbar(ohne, DA)

    export = await diagnostics.async_get_config_entry_diagnostics(hass, ohne)
    assert export["anlagen"]["anlage_2"] == {
        "ausstehend": True,
        "adressart": {"art": "ipv4"},
    }
    assert set(export["eintrag"]["optionen"]) >= {"anlage_1", "anlage_2"}
    assert STILL not in str(export)

    # Der Dienst wartet auf das Einlesen, nicht auf eine Steuerung, die weiter schweigt.
    antwort = await asyncio.wait_for(
        hass.services.async_call(DOMAIN, "rediscover", {}, blocking=True, return_response=True),
        timeout=20,
    )
    assert [a["anlage"] for a in antwort["anlagen"]] == ["Haus A"]


def test_die_fertigmeldung_verschweigt_die_fehlende_nicht(monkeypatch):
    """„Vollständig eingelesen“ stimmt nicht, solange eine Steuerung aussteht."""
    geschlossen: list[str] = []
    monkeypatch.setattr(
        einlesen.persistent_notification,
        "async_dismiss",
        lambda _h, kennung: geschlossen.append(kennung),
    )
    eintrag = SimpleNamespace(
        entry_id="abc",
        options={einlesen.CONF_MELDUNG_EINLESEN: True},
        runtime_data={"einlesen_offen": {DA}, "ausstehend": {STILL}},
    )
    einlesen._einlesen_abgeschlossen(None, eintrag, DA)
    assert geschlossen == [einlesen.meldungs_id(eintrag)]
