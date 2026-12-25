"""Zwei Steuerungen in einem Eintrag, von denen beim Start eine schweigt.

Die erreichbare Anlage startet sofort. Die stille beginnt mit ihrem gespeicherten
Erkennungsstand, und ihre Entitäten bekommen ohne Neuladen wieder Werte.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from types import SimpleNamespace
from typing import Any, ClassVar
from unittest.mock import AsyncMock, patch

import pytest

from . import test_einrichtung as _einrichtung
from .anlagenkatalog import anlagen, erkennen
from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.util import dt as dt_util

    import custom_components.heatnexus as heatnexus
    from custom_components.heatnexus import einlesen, verwaiste
    from custom_components.heatnexus.befund import lagerraum
    from custom_components.heatnexus.const import AUTH_FEHLER_GRENZE, DOMAIN
    from custom_components.heatnexus.hinweise import hinweis_kennung

DA, STILL = "192.0.2.10", "192.0.2.11"
NEURON = {DA: "0000ABCD0010", STILL: "0000ABCD0011"}
WERT_OID = "/1/15/0/0/7/0"


def _deskriptoren(host: str) -> list[dict[str, Any]]:
    return [
        {
            **d,
            "id": d["id"].replace("0000ABCD1234", NEURON[host]),
            "device_id": d["device_id"].replace("0000ABCD1234", NEURON[host]),
        }
        for d in _einrichtung.ZUSAETZLICH
    ]


class Client(_einrichtung.AttrappenClient):
    """Je Adresse eine Anlage; `stumm` legt fest, wie eine Adresse auf den Abruf antwortet."""

    stumm: ClassVar[dict[str, str]] = {}
    clients: ClassVar[dict[str, Client]] = {}
    tor: ClassVar[asyncio.Event]
    _vollstaendig = False

    def __init__(self, **kwargs: Any) -> None:
        """Wie die Attrappe, mit eigenen Kennungen je Adresse."""
        super().__init__(**kwargs)
        self.devices = _deskriptoren(self.host)
        self.exportiert = {"devices": self.devices, "geraeteinfo": {"device": "MB66xx"}}
        self.gelesen_einzeln: list[str] = []
        self.wiederherstellt = False
        self.erster_abruf = True
        Client.clients[self.host] = self

    @property
    def geraeteliste(self) -> list[dict[str, Any]]:
        return self.devices

    def restore_discovery(self, daten: dict[str, Any]) -> None:
        super().restore_discovery(daten)
        self.geraeteinfo = dict(daten.get("geraeteinfo") or {})
        self.wiederherstellt = self._vollstaendig = daten.get("vollstaendig", True)

    def export_discovery(self) -> dict[str, Any]:
        return {**super().export_discovery(), "vollstaendig": self._vollstaendig}

    def steuerung_kennung(self) -> str:
        return NEURON[self.host]

    async def async_init(self, erzwingen: bool = False) -> None:
        self.init_aufgerufen += 1
        self._vollstaendig = True

    async def fetch_oids(self, oids: list[str]) -> dict[str, str]:
        self.gelesen_einzeln += oids
        return {}

    async def vorabstand(self, _max_alter_min: int) -> dict[str, Any] | None:
        art = self.stumm.get(self.host)
        if art == "traege":
            await self.tor.wait()
        if art not in ("traege", "vorab"):
            return None
        return {"devices": self.devices, "oids": {WERT_OID: "11.0"}, "objects": {}, "status": {}}

    async def fetch_all(self, budget: float | None = None) -> dict[str, Any]:
        art = self.stumm.get(self.host)
        if art == "vorab":
            await self.tor.wait()
            art = None
        if art == "traege":
            art = None
        if art == "haengt":
            await asyncio.Event().wait()
        if art == "passwort":
            self.auth_errors += AUTH_FEHLER_GRENZE
        if art:
            raise OSError("Anlage antwortet nicht")
        werte = {WERT_OID: "63.5", "/1/15/0/2/1/0": "1"}
        return {"devices": self.devices, "oids": werte, "objects": {}, "status": {}}


@pytest.fixture(autouse=True)
def _umgebung(enable_custom_integrations, monkeypatch):
    """Eigene Integrationen erlauben, jede Anlage erreichbar, kurze Frist für Nachzügler."""
    monkeypatch.setattr(Client, "stumm", {})
    monkeypatch.setattr(Client, "clients", {})
    monkeypatch.setattr(Client, "tor", asyncio.Event(), raising=False)
    monkeypatch.setattr(heatnexus, "NACHZUEGLER_FRIST", 0.05, raising=False)
    monkeypatch.setattr(heatnexus, "OHNE_STAND_FRIST", 0.1, raising=False)
    monkeypatch.setattr(einlesen, "MELDUNG_VERZOEGERUNG", 0)
    with patch("custom_components.heatnexus.WindhagerHttpClient", Client):
        yield


@pytest.fixture
async def zwei(hass):
    """Ein Eintrag mit zwei Steuerungen, deren Erkennungsstände gespeichert sind; entladen."""
    eintrag = _einrichtung._zwei_anlagen(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.async_block_till_done()
    yield eintrag
    await _vorstellen(hass, 1)
    # Entlädt auch die geplante Wiederholung; sie liefe sonst nach dem Test mit dem echten Client.
    await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.async_block_till_done()


async def _vorstellen(hass, sekunden: float) -> None:
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=sekunden))
    await hass.async_block_till_done()


async def _starten(hass, eintrag) -> None:
    await asyncio.wait_for(hass.config_entries.async_setup(eintrag.entry_id), timeout=20)
    await hass.async_block_till_done()


def _zustand(hass, host: str) -> str:
    kennung = f"{NEURON[host]}-0-0-7-0"
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, kennung)
    assert entity_id is not None
    return hass.states.get(entity_id).state


def _registrierung(hass, eintrag) -> dict[str, tuple[str, Any]]:
    return {
        e.entity_id: (e.unique_id, e.disabled_by)
        for e in er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
    }


def _koordinator(eintrag, host: str):
    return eintrag.runtime_data["coordinators"][host]


@pytest.mark.parametrize("art", ["fehler", "haengt"])
async def test_eine_stille_anlage_haelt_die_andere_nicht_an(hass, zwei, art):
    """Der Eintrag lädt; die Entitäten der stillen Anlage bleiben und sind nicht verfügbar."""
    vorher = _registrierung(hass, zwei)
    Client.stumm[STILL] = art
    await _starten(hass, zwei)

    assert zwei.state is ConfigEntryState.LOADED
    assert _zustand(hass, DA) == "63.5"
    assert _zustand(hass, STILL) == "unavailable"
    assert _registrierung(hass, zwei) == vorher
    assert verwaiste.finden(hass, zwei, zwei.runtime_data["coordinators"]) == []
    hinweis = verwaiste.HINWEIS.format(entry_id=zwei.entry_id)
    assert ir.async_get(hass).async_get_issue(DOMAIN, hinweis) is None
    # Je Entität eine Einzelabfrage an eine stille Anlage füllte nur deren Warteschlange.
    assert Client.clients[STILL].gelesen_einzeln == []


async def test_die_stille_anlage_kommt_ohne_neuladen_zurueck(hass, zwei):
    """Der nächste Abruf im Takt bringt die Werte; geladen wird dabei nichts neu."""
    Client.stumm[STILL] = "fehler"
    await _starten(hass, zwei)
    client = Client.clients[STILL]

    Client.stumm.clear()
    await _koordinator(zwei, STILL).async_refresh()
    await hass.async_block_till_done()

    assert _zustand(hass, STILL) == "63.5"
    assert Client.clients[STILL] is client
    assert not client.geschlossen


def _protokollzeilen(caplog) -> list[str]:
    """Ausfall und Rückkehr der stillen Anlage, ohne die Übersicht aller Anlagen."""
    return [
        z.getMessage()
        for z in caplog.records
        if z.levelno >= logging.INFO
        and z.name.startswith("custom_components.heatnexus")
        and STILL in z.getMessage()
        and "verbunden in" not in z.getMessage()
    ]


async def test_ausfall_beim_start_und_rueckkehr_stehen_je_einmal_im_protokoll(hass, zwei, caplog):
    Client.stumm[STILL] = "fehler"
    caplog.clear()
    with caplog.at_level(logging.INFO):
        await _starten(hass, zwei)
        for _ in range(4):
            await _koordinator(zwei, STILL).async_refresh()
        ausfall = _protokollzeilen(caplog)
        caplog.clear()
        Client.stumm.clear()
        await _koordinator(zwei, STILL).async_refresh()
        await hass.async_block_till_done()

    assert len(ausfall) == 1 and "startet ohne Werte" in ausfall[0]
    assert len(_protokollzeilen(caplog)) == 1


async def test_auch_ein_spaeter_vorabstand_meldet_die_rueckkehr_einmal(hass, zwei, caplog):
    Client.stumm[STILL] = "traege"
    caplog.clear()
    with caplog.at_level(logging.INFO):
        await _starten(hass, zwei)
        ausfall = _protokollzeilen(caplog)
        caplog.clear()
        Client.tor.set()
        await hass.async_block_till_done(wait_background_tasks=True)

    assert len(ausfall) == 1
    assert len(_protokollzeilen(caplog)) == 1


async def test_mit_vorabstand_steht_kein_ausfall_im_protokoll(hass, zwei, caplog):
    """Die Anlage hat Werte geliefert; nur ihr voller Abruf steht noch aus."""
    Client.stumm[STILL] = "vorab"
    caplog.clear()
    with caplog.at_level(logging.INFO):
        await _starten(hass, zwei)
        Client.tor.set()
        await hass.async_block_till_done(wait_background_tasks=True)

    assert _zustand(hass, STILL) == "63.5"
    assert not _protokollzeilen(caplog)


async def test_die_stille_anlage_wird_im_takt_weiter_gefragt(hass, zwei):
    """Nach dem gescheiterten ersten Abruf steht der nächste an, auch ohne Zutun."""
    Client.stumm[STILL] = "fehler"
    await _starten(hass, zwei)
    client = Client.clients[STILL]
    Client.stumm.clear()

    await _vorstellen(hass, 600)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert _zustand(hass, STILL) == "63.5"
    assert Client.clients[STILL] is client


async def test_ein_langer_erster_abruf_folgt_nach(hass, zwei, monkeypatch):
    """Ein Abruf, der die Frist überschreitet, läuft weiter und liefert ohne zweiten Anlauf."""
    tor = asyncio.Event()
    abrufe: list[str] = []
    echt = Client.fetch_all

    async def langsam(self, budget: float | None = None) -> dict[str, Any]:
        abrufe.append(self.host)
        if self.host == STILL:
            await tor.wait()
        return await echt(self, budget)

    monkeypatch.setattr(Client, "fetch_all", langsam)
    await _starten(hass, zwei)
    assert _zustand(hass, STILL) == "unavailable"

    tor.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _zustand(hass, STILL) == "63.5"
    assert abrufe.count(STILL) == 1


async def test_ein_traeger_vorabstand_kostet_den_ersten_abruf_nicht(hass, zwei):
    """Endet der Vorabstand erst nach der Frist, folgt der volle Abruf ohne den nächsten Takt."""
    Client.stumm[STILL] = "traege"
    await _starten(hass, zwei)
    assert _zustand(hass, STILL) == "unavailable"

    Client.tor.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _zustand(hass, STILL) == "63.5"


async def test_ein_spaeter_vorabstand_ersetzt_keinen_vollen_abruf(hass, zwei):
    Client.stumm[STILL] = "traege"
    await _starten(hass, zwei)
    await _koordinator(zwei, STILL).async_refresh()
    assert _koordinator(zwei, STILL).data["oids"][WERT_OID] == "63.5"

    Client.tor.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _koordinator(zwei, STILL).data["oids"][WERT_OID] == "63.5"


async def test_mit_vorabstand_liest_nur_der_volle_abruf(hass, zwei, monkeypatch):
    """Bis er fertig ist, stehen die Werte des Vorabstands da; nichts fragt daneben."""
    monkeypatch.setattr(heatnexus, "abgleich_noetig", lambda *_: True)
    hass.data[DOMAIN]["_discovery_cache"].clear()
    Client.stumm[STILL] = "vorab"
    await _starten(hass, zwei)
    client = Client.clients[STILL]
    assert _zustand(hass, STILL) == "11.0"
    assert (client.gelesen_einzeln, client.init_aufgerufen) == ([], 0)

    Client.tor.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _zustand(hass, STILL) == "63.5"
    assert client.init_aufgerufen == 1


async def test_die_erste_antwort_gilt_erst_mit_den_werten_im_bestand(hass, zwei, monkeypatch):
    """Zwischen Abruf und Bestand liegt noch Arbeit; wer auf die Antwort wartet, braucht die Werte."""
    Client.stumm[STILL] = "fehler"
    await _starten(hass, zwei)
    koordinator = _koordinator(zwei, STILL)
    gesehen = []

    async def nacharbeit(_vorher: int) -> None:
        gesehen.append((koordinator.erste_antwort.is_set(), koordinator.data["oids"]))

    monkeypatch.setattr(koordinator, "_protokoll_fuehren", nacharbeit)
    Client.stumm.clear()
    await koordinator.async_refresh()
    assert gesehen == [(False, {})]
    assert koordinator.erste_antwort.is_set()
    assert koordinator.data["oids"][WERT_OID] == "63.5"


async def test_entladen_wartet_nicht_auf_einen_haengenden_abruf_im_takt(hass, zwei):
    """Bis zur ersten Antwort hat jeder Abruf Minuten Zeit, nicht nur der erste."""
    Client.stumm[STILL] = "fehler"
    await _starten(hass, zwei)
    Client.stumm[STILL] = "haengt"
    abruf = hass.async_create_background_task(
        _koordinator(zwei, STILL).async_refresh(), "takt", eager_start=True
    )
    await asyncio.sleep(0.01)

    assert await asyncio.wait_for(hass.config_entries.async_unload(zwei.entry_id), timeout=5)
    await abruf
    assert Client.clients[STILL].geschlossen


async def test_entladen_vertraegt_eine_eben_abgelaufene_frist(hass, zwei, monkeypatch):
    """Räumt der Abruf nach seiner Frist noch auf, lässt sie sich nicht mehr vorziehen."""
    from custom_components.heatnexus import coordinator as modul

    Client.stumm[STILL] = "fehler"
    await _starten(hass, zwei)
    monkeypatch.setattr(modul, "ERSTABRUF_TIMEOUT", 0.01)
    raeumt_auf = asyncio.Event()

    async def haengt(self, budget: float | None = None) -> dict[str, Any]:
        try:
            await asyncio.Event().wait()
        finally:
            raeumt_auf.set()
            await asyncio.sleep(0.05)
        return {}

    monkeypatch.setattr(Client, "fetch_all", haengt)
    abruf = hass.async_create_background_task(
        _koordinator(zwei, STILL).async_refresh(), "takt", eager_start=True
    )
    await raeumt_auf.wait()

    assert await hass.config_entries.async_unload(zwei.entry_id)
    await abruf


async def test_ohne_je_gelesene_werte_bleibt_jeder_fehlschlag_einer(hass, zwei):
    """Die Geräteliste allein ist kein Stand: Kein Fehlschlag macht die Anlage „erreichbar“."""
    Client.stumm[STILL] = "fehler"
    await _starten(hass, zwei)
    koordinator = _koordinator(zwei, STILL)

    verlauf = [koordinator.last_update_success]
    for _ in range(3):
        await koordinator.async_refresh()
        verlauf.append(koordinator.last_update_success)

    assert verlauf == [False] * 4
    meldung = hinweis_kennung("nicht_erreichbar", STILL, zwei.entry_id)
    assert ir.async_get(hass).async_get_issue(DOMAIN, meldung) is not None


async def test_schweigen_alle_wird_die_einrichtung_wiederholt(hass, zwei):
    Client.stumm.update({DA: "fehler", STILL: "fehler"})
    vorher = _registrierung(hass, zwei)
    await _starten(hass, zwei)

    assert zwei.state is ConfigEntryState.SETUP_RETRY
    assert [c.geschlossen for c in Client.clients.values()] == [True, True]
    assert _registrierung(hass, zwei) == vorher


async def _anmeldungen(hass) -> list[str]:
    """Die im Dialog zum Passwort vorgewählten Adressen, je offenem Ablauf eine."""
    ablaeufe = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert {a["context"]["source"] for a in ablaeufe} <= {"reauth"}
    formulare = [await hass.config_entries.flow.async_configure(a["flow_id"]) for a in ablaeufe]
    return [
        feld.default()
        for formular in formulare
        for feld in formular["data_schema"].schema
        if feld == "host"
    ]


async def test_ein_abgewiesenes_passwort_haelt_die_andere_nicht_an(hass, zwei):
    """Der Eintrag bleibt geladen; Home Assistant fragt nach dem Passwort der einen."""
    vorher = _registrierung(hass, zwei)
    Client.stumm[STILL] = "passwort"
    await _starten(hass, zwei)

    assert zwei.state is ConfigEntryState.LOADED
    assert (_zustand(hass, DA), _zustand(hass, STILL)) == ("63.5", "unavailable")
    assert _registrierung(hass, zwei) == vorher
    assert await _anmeldungen(hass) == [STILL]


async def test_antwortet_keine_bleibt_das_passwort_der_fehler_des_eintrags(hass, zwei):
    Client.stumm.update({DA: "fehler", STILL: "passwort"})
    await _starten(hass, zwei)

    assert zwei.state is ConfigEntryState.SETUP_ERROR
    assert await _anmeldungen(hass) == [STILL]
    assert [c.geschlossen for c in Client.clients.values()] == [True, True]


async def test_ein_haengender_vorabstand_haelt_den_ersten_abruf_nicht_auf(hass, zwei, monkeypatch):
    """Der Lesespeicher ist eine Beigabe mit eigener Frist; danach folgt der volle Abruf."""
    monkeypatch.setattr(heatnexus, "VORABSTAND_FRIST", 0.02, raising=False)
    monkeypatch.setattr(heatnexus, "NACHZUEGLER_FRIST", 5)
    Client.stumm[STILL] = "traege"
    await _starten(hass, zwei)
    assert _zustand(hass, STILL) == "63.5"


async def test_eine_einzelne_stille_steuerung_wird_wiederholt(hass):
    """Ohne zweite Steuerung gibt es nichts, was der Eintrag ohne sie zeigen könnte."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    einer = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="Eine",
        data={"name": "Eine", "systems": [{"host": DA, "password": "geheim", "label": "Haus"}]},
        options={},
    )
    einer.add_to_hass(hass)
    await _starten(hass, einer)
    await hass.async_block_till_done(wait_background_tasks=True)
    await hass.config_entries.async_unload(einer.entry_id)

    Client.stumm[DA] = "fehler"
    await _starten(hass, einer)
    assert Client.clients[DA].wiederherstellt
    assert einer.state is ConfigEntryState.SETUP_RETRY
    assert Client.clients[DA].geschlossen
    await hass.config_entries.async_unload(einer.entry_id)


async def test_der_abgleich_wartet_auf_die_erste_antwort(hass, zwei, monkeypatch):
    """Nach einer Aktualisierung liest der Vollabzug erst, wenn die stille Anlage antwortet."""
    monkeypatch.setattr(heatnexus, "abgleich_noetig", lambda *_: True)
    hass.data[DOMAIN]["_discovery_cache"].clear()
    Client.stumm[STILL] = "fehler"
    await _starten(hass, zwei)
    await asyncio.sleep(0)
    assert Client.clients[DA].init_aufgerufen == 1
    assert Client.clients[STILL].init_aufgerufen == 0

    Client.stumm.clear()
    await _koordinator(zwei, STILL).async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert Client.clients[STILL].init_aufgerufen == 1


async def test_entladen_beendet_den_haengenden_ersten_abruf(hass, zwei):
    Client.stumm[STILL] = "haengt"
    await _starten(hass, zwei)

    assert await asyncio.wait_for(hass.config_entries.async_unload(zwei.entry_id), timeout=10)
    assert [c.geschlossen for c in Client.clients.values()] == [True, True]


async def test_das_warnlevel_braucht_keinen_bestand():
    """Schreiben geht auch, bevor die Anlage zum ersten Mal abgerufen ist."""
    client = SimpleNamespace(update=AsyncMock(), nachlesen=AsyncMock(return_value="5.0"))
    koordinator = SimpleNamespace(client=client, data=None, async_update_listeners=lambda: None)
    await lagerraum.warnlevel_setzen(koordinator, "/1/15/0", 5.0)
    client.update.assert_awaited_once()


@pytest.mark.parametrize("name", anlagen())
async def test_die_geraeteliste_allein_kennt_jede_kennung(name):
    """Ohne Werte darf keine Kennung fehlen: Sie gälte sonst als verwaist und würde stillgelegt."""
    client, _, daten = await erkennen(name, "alles")
    eintrag = SimpleNamespace(entry_id="abc", options={}, data={}, subentries={})
    koordinator = SimpleNamespace(
        client=client, data=daten, host=STILL, label="Haus", config_entry=eintrag, hass=None
    )
    eintrag.runtime_data = {"coordinators": {STILL: koordinator}}
    mit_werten = verwaiste.bekannte_kennungen(eintrag, {STILL: koordinator})
    # Ob die Steuerung Störspeicher und Uhr führt, weiß ein frisch gestarteter Client noch nicht.
    client.stoerspeicher_vorhanden = client.systemzeit_vorhanden = None
    koordinator.data = {"devices": client.geraeteliste, "oids": {}, "objects": {}, "status": {}}
    ohne_werte = verwaiste.bekannte_kennungen(eintrag, {STILL: koordinator})

    assert set(mit_werten) - set(ohne_werte) == set()


async def test_eine_begonnene_ruecknahme_haelt_den_zaehler_beim_ersten_abruf_zurueck(
    hass, hass_storage, zwei, monkeypatch
):
    """Bis der Befund zuhört; danach liest der Abruf ihn wieder."""
    from custom_components.heatnexus.befund.laufzeit import speicher

    zaehler, beim_abruf, uebernommen = "/1/60/0/2/81/0", {}, []
    begonnen = {"zeit": dt_util.utcnow().isoformat(), "stand": 9400, "ziel": 1200}
    nachtrag = {"zeit": begonnen["zeit"], "vorher": 1200, "sprung": 8200, "begonnen": begonnen}
    ablage = speicher(hass, zwei.entry_id, DA)
    hass_storage[ablage.key] = {
        "version": 1,
        "key": ablage.key,
        "data": {"nachtraege": {zaehler: [nachtrag]}},
    }
    abruf = Client.fetch_all

    async def mitlesen(self, budget=None):
        beim_abruf.setdefault(self.host, set(self.zurueckgehalten))
        return await abruf(self, budget)

    monkeypatch.setattr(Client, "fetch_all", mitlesen)
    monkeypatch.setattr(
        Client,
        "ruecknahme_uebernehmen",
        lambda self, oid, *_: uebernommen.append((self.host, oid)),
        raising=False,
    )
    await _starten(hass, zwei)
    assert beim_abruf == {DA: {zaehler}, STILL: set()}
    assert uebernommen == [(DA, zaehler)]
    assert Client.clients[DA].zurueckgehalten == set()
