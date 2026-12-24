"""Zwei Steuerungen in einem Eintrag, eine schweigt beim Laden und ist noch nicht eingelesen.

Der Eintrag lädt mit der anderen. Bis die fehlende antwortet, verschwindet im ganzen Eintrag
nichts; danach lädt er von selbst neu.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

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
        diagnostics,
        einlesen,
        einstellungen_befehle,
        energy_pilot,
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


async def test_der_eintrag_laedt_mit_der_erreichbaren(hass, ohne):
    """Nichts der fehlenden Anlage verschwindet, auch nicht über Dialog oder Geräteseite."""
    vorher = _stille._registrierung(hass, ohne)
    geraete = {g.id for g in dr.async_entries_for_config_entry(dr.async_get(hass), ohne.entry_id)}
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, ohne)
    await asyncio.wait(ohne.runtime_data["hintergrund"], timeout=5)
    await hass.async_block_till_done()

    assert ohne.state is ConfigEntryState.LOADED
    assert ohne.runtime_data["ausstehend"] == {STILL}
    assert _stille._zustand(hass, DA) == "63.5"
    assert _stille._zustand(hass, STILL) == "unavailable"
    assert _stille._registrierung(hass, ohne) == vorher
    assert Client.clients[STILL].geschlossen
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


async def test_ein_erster_abruf_ohne_antwort_haelt_die_andere_nicht_an(hass, ohne):
    """Grunddaten gelesen, dann Stille: Koordinator und Verbindung bleiben nicht übrig."""
    Client.stumm[STILL] = "abruf"
    await _stille._starten(hass, ohne)

    assert ohne.runtime_data["ausstehend"] == {STILL}
    assert Client.clients[STILL].basic_aufgerufen == 1
    assert Client.clients[STILL].geschlossen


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
    assert hass.data[DOMAIN]["_nachgeholt"] == {}


async def test_eine_wackelnde_steuerung_laedt_immer_seltener_neu(hass, ohne, monkeypatch):
    """Antwortet sie dazwischen und beim Laden nicht, wächst die Pause über das Neuladen hinweg."""
    uhr = Uhr(runden=8)
    monkeypatch.setattr(einlesen, "asyncio", uhr)

    async def fetch_all(self, budget: float | None = None) -> dict[str, Any]:
        if self.host == STILL and ohne.state is ConfigEntryState.SETUP_IN_PROGRESS:
            raise OSError("Anlage antwortet nicht")
        return {"devices": self.devices, "oids": {}, "objects": {}, "status": {}}

    monkeypatch.setattr(Client, "fetch_all", fetch_all)
    await _stille._starten(hass, ohne)
    await asyncio.wait_for(uhr.steht.wait(), timeout=10)

    assert uhr.pausen == [60, 120, 240, 480, 960, 1920, 3600, 3600]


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
        DOMAIN, f"nicht_erreichbar_{ohne.entry_id}_{STILL}"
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


@pytest.mark.parametrize("beim_laden", [True, False])
async def test_ein_abgewiesenes_passwort_bleibt_ein_fehler_des_eintrags(
    hass, ohne, monkeypatch, beim_laden
):
    """Auch wenn die Steuerung erst später antwortet und dann ablehnt."""
    monkeypatch.setattr(einlesen, "AUSSTEHEND_PAUSE", 0.01)
    Client.stumm[STILL] = "abgewiesen" if beim_laden else "fehler"
    await _stille._starten(hass, ohne)
    Client.stumm[STILL] = "abgewiesen"
    await _bis(lambda: ohne.state is ConfigEntryState.SETUP_ERROR)
    await hass.async_block_till_done()

    ablaeufe = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [a["context"]["source"] for a in ablaeufe] == ["reauth"]
    assert _nachholer(ohne) == []


@pytest.mark.parametrize("mit_stand", [True, False])
async def test_schweigen_alle_wird_die_einrichtung_wiederholt(hass, ohne, mit_stand):
    if not mit_stand:
        await _stand_loeschen(hass, ohne, DA)
    Client.stumm.update({DA: "fehler", STILL: "fehler"})
    await _stille._starten(hass, ohne)

    assert ohne.state is ConfigEntryState.SETUP_RETRY
    assert [c.geschlossen for c in Client.clients.values()] == [True, True]


async def test_ein_alter_stand_reicht_zum_start(hass, zwei, hass_storage):
    """Über 30 Tage alt: Die Anlage startet daraus und gleicht nach der ersten Antwort ab."""
    schluessel = store_key(zwei, STILL)
    hass.data[DOMAIN]["_discovery_cache"].clear()
    alt = dt_util.utcnow() - timedelta(days=90)
    hass_storage[schluessel]["data"]["saved"] = alt.isoformat()
    vorher = _stille._registrierung(hass, zwei)
    Client.stumm[STILL] = "fehler"
    await _stille._starten(hass, zwei)
    client = Client.clients[STILL]
    assert zwei.runtime_data["ausstehend"] == set()
    assert (client.wiederherstellt, client.init_aufgerufen) == (True, 0)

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
    assert export["anlagen"]["anlage_2"] == {"ausstehend": True}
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
