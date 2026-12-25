"""Falsch geformte Antworten über mehrere Starts: Entitäten einer laufenden Anlage bleiben aktiv.

Nachgespielt wird der Weg der Einrichtung mit echtem Client, Speicher und Registry: Stand laden,
aufräumen, im Hintergrund einlesen, speichern.
"""

from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from .anlagenkatalog import HOST
from .conftest import requires_ha
from .test_kaputte_antworten import Stoerspiel, _dazu, _erster, _ohne_pausen

pytestmark = requires_ha()
__all__ = ["_ohne_pausen"]

ZWEITE = "192.0.2.11"
VERSION_ALT, VERSION_NEU, VERSION_SPAETER = "1.0.0", "2.0.0", "3.0.0"
PASSWORT = "x"


class Zweitspiel(Stoerspiel):
    """Dieselbe Testanlage unter anderer Adresse und mit anderen Seriennummern."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        for knoten in self.daten["struktur"]:
            knoten["neuronId"] = f"ZWEI{knoten['nodeId']}"

    def einsetzen(self, client) -> None:
        super().einsetzen(client)
        lesen = client._get

        async def _get(url, semaphore=None):
            return await lesen(url.replace(ZWEITE, HOST), semaphore)

        client._get = _get


class Haus:
    """Ein Eintrag mit einer oder zwei Steuerungen über mehrere Starts von Home Assistant."""

    def __init__(self, hass, hosts: tuple[str, ...]) -> None:
        from homeassistant.core import callback
        from homeassistant.helpers.dispatcher import async_dispatcher_connect
        from pytest_homeassistant_custom_component.common import MockConfigEntry

        from custom_components.heatnexus.const import DOMAIN, SIGNAL_NEUE_ENTITAETEN

        self.hass = hass
        self.spiele = {h: (Stoerspiel if h == HOST else Zweitspiel)("uml-puffer") for h in hosts}
        self.entry = MockConfigEntry(
            domain=DOMAIN,
            title="Haus",
            data={"systems": [{"host": h, "password": PASSWORT, "label": h} for h in hosts]},
            options={h: {"levels": ["info", "operate", "service"]} for h in hosts},
        )
        self.entry.add_to_hass(hass)
        self.koordinatoren: dict = {}
        self.laeufe: dict[str, int] = {}
        async_dispatcher_connect(
            hass,
            SIGNAL_NEUE_ENTITAETEN.format(self.entry.entry_id),
            callback(lambda: self._anlegen()),
        )

    def _anlegen(self) -> None:
        from homeassistant.helpers import device_registry as dr
        from homeassistant.helpers import entity_registry as er

        from custom_components.heatnexus.const import DOMAIN

        # Alles als Sensor: Hier zählt nur, ob die Entität bleibt.
        for koordinator in self.koordinatoren.values():
            dr.async_get(self.hass).async_get_or_create(
                config_entry_id=self.entry.entry_id,
                identifiers={(DOMAIN, koordinator.client.steuerung_kennung())},
            )
            for d in koordinator.data["devices"]:
                if d.get("enabled_default", True):
                    er.async_get(self.hass).async_get_or_create(
                        "sensor", DOMAIN, d["id"], config_entry=self.entry
                    )

    def _speicher(self, host: str):
        from homeassistant.helpers.storage import Store

        from custom_components.heatnexus.const import DISCOVERY_STORE_VERSION
        from custom_components.heatnexus.erkennungsstand import store_key

        return Store(self.hass, DISCOVERY_STORE_VERSION, store_key(self.entry, host))

    async def start_scheitert(self) -> None:
        """Das Laden scheitert; Home Assistant versucht es von selbst wieder."""
        from homeassistant.exceptions import ConfigEntryNotReady

        vorher = self.aktive()
        with pytest.raises(ConfigEntryNotReady):
            await self.start()
        assert self.aktive() == vorher
        assert await self.fassung() is None

    def steuerungen(self) -> set[str]:
        from homeassistant.helpers import device_registry as dr

        geraete = dr.async_entries_for_config_entry(dr.async_get(self.hass), self.entry.entry_id)
        kennungen = {wert for g in geraete for _bereich, wert in g.identifiers}
        return {k for k in kennungen if k.startswith("steuerung-")}

    async def start(self, version: str = VERSION_NEU) -> dict[str, int]:
        """Home Assistant startet neu; zurück kommen die vollen Läufe je Steuerung."""
        import custom_components.heatnexus as heatnexus
        from custom_components.heatnexus import einlesen, stilllegung
        from custom_components.heatnexus.erkennungsstand import (
            umfang_der_anlage,
            umfang_fingerprint,
        )

        hass, entry, mem = self.hass, self.entry, {}
        self.koordinatoren, self.laeufe, offen = {}, {}, []
        entry.runtime_data = {"coordinators": self.koordinatoren, "umfang": {}}
        for system in entry.data["systems"]:
            host = system["host"]
            scope = umfang_der_anlage(hass, entry, host)
            entry.runtime_data["umfang"][host] = scope
            client = heatnexus._client_bauen(system, scope)
            self.spiele[host].einsetzen(client)
            store, abdruck = self._speicher(host), umfang_fingerprint(scope)
            geladen, abgleichen = await heatnexus._erkennungsstand_laden(
                hass, entry, client, store, host, scope, abdruck, host, mem, version
            )
            if not geladen:
                await heatnexus._grunddaten_lesen(client, host)
            koordinator = self._koordinator(client, host)
            await koordinator.async_refresh()
            self.koordinatoren[host] = koordinator
            if not geladen or abgleichen:
                angaben = (koordinator, client, store, host, abdruck, host, mem, version, geladen)
                offen.append(angaben)
        self._anlegen()
        stilllegung.abgewaehlte_entitaeten_stilllegen(hass, entry, self.koordinatoren)
        for angaben in offen:
            await einlesen.vollabzug(hass, entry, *angaben)
        await hass.async_block_till_done()
        return self.laeufe

    def _koordinator(self, client, host: str):
        koordinator = SimpleNamespace(
            client=client, host=host, label=host, data=None, config_entry=self.entry
        )

        async def async_refresh():
            koordinator.data = {"devices": copy.deepcopy(client.devices), "oids": {}}

        async def gezaehlt(erzwingen: bool = False, echt=client.async_init):
            self.laeufe[host] = self.laeufe.get(host, 0) + 1
            await echt(erzwingen=erzwingen)

        koordinator.async_refresh = async_refresh
        client.async_init = gezaehlt
        return koordinator

    def aktive(self) -> set[str]:
        from homeassistant.helpers import entity_registry as er

        register = er.async_get(self.hass)
        eintraege = er.async_entries_for_config_entry(register, self.entry.entry_id)
        return {e.unique_id for e in eintraege if e.disabled_by is None}

    def geraetenamen(self) -> set[str]:
        return {d["device_name"] for d in self.koordinatoren[HOST].client.devices}

    async def neu_einlesen(self) -> None:
        """Den gespeicherten Stand löschen, wie `heatnexus.rediscover`."""
        for host in self.spiele:
            await self._speicher(host).async_remove()

    async def fassung(self, host: str = HOST) -> str | None:
        return ((await self._speicher(host).async_load()) or {}).get("version")


@pytest.fixture(autouse=True)
def _ohne_wartezeit(monkeypatch):
    from custom_components.heatnexus import einlesen

    monkeypatch.setattr(einlesen, "VOLLABZUG_PAUSEN", (0, 0))
    monkeypatch.setattr(einlesen, "_meldung_planen", lambda *_a: None)


def _zweiter_knoten_null(d, s):
    return [d[0], None, *d[2:]], s


def _funktion_null(d, s):
    return [d[0], {**d[1], "functions": [None, *d[1]["functions"][1:]]}, *d[2:]], s


def _ohne_adresse(d, s):
    """Eine Menüseite, deren erste Einträge keine lesbare Adresse führen; Buswerte haben keine."""
    return [{**e, "OID": [e["OID"]]} if "OID" in e else e for e in d[:3]] + d[3:], s


@pytest.mark.parametrize("hosts", [(HOST,), (HOST, ZWEITE)], ids=["eine", "zwei"])
async def test_ein_verdeckter_knoten_wird_ueber_mehrere_starts_nicht_stillgelegt(hass, hosts):
    """Steckt Bekanntes hinter Unlesbarem, gilt der Lauf als gescheitert, bis `/1` wieder lesbar ist."""
    haus = Haus(hass, hosts)
    await haus.start(VERSION_ALT)
    vorher = haus.aktive()
    haus.spiele[HOST].stoerung = ("struktur", _zweiter_knoten_null)

    for _start in range(3):
        laeufe = await haus.start()
        assert laeufe[HOST] == 3
        assert haus.aktive() == vorher
        assert await haus.fassung() == VERSION_ALT
    if ZWEITE in hosts:
        assert await haus.fassung(ZWEITE) == VERSION_NEU

    haus.spiele[HOST].stoerung = None
    assert (await haus.start())[HOST] == 1
    assert await haus.fassung() == VERSION_NEU
    assert haus.aktive() == vorher
    assert await haus.start() == {}


async def test_eine_verdeckte_funktion_wird_nicht_stillgelegt(hass):
    """Die Erkennung sucht sie am Knoten; der bekannte Gerätename bleibt."""
    haus = Haus(hass, (HOST,))
    await haus.start(VERSION_ALT)
    vorher, namen = haus.aktive(), haus.geraetenamen()
    haus.spiele[HOST].stoerung = ("struktur", _funktion_null)
    for _start in range(2):
        await haus.start()
        assert haus.aktive() == vorher
        assert haus.geraetenamen() == namen


@pytest.mark.parametrize("stoerung", [_zweiter_knoten_null, _funktion_null, _dazu(None)])
async def test_ohne_gespeicherten_stand_scheitert_das_laden(hass, stoerung):
    """Nach `rediscover` fehlt der Vergleich; gespeichert, stillgelegt und angelegt wird nichts."""
    haus = Haus(hass, (HOST,))
    await haus.start(VERSION_ALT)
    vorher, namen = haus.aktive(), haus.geraetenamen()
    await haus.neu_einlesen()
    haus.spiele[HOST].stoerung = ("struktur", stoerung)
    for _start in range(2):
        await haus.start_scheitert()
    haus.spiele[HOST].stoerung = None
    assert await haus.start(VERSION_SPAETER) == {HOST: 1}
    assert haus.aktive() == vorher
    assert haus.geraetenamen() == namen


async def test_abgeschaltete_entitaeten_werden_nicht_zum_loeschen_angeboten(hass):
    """Sind alle Entitäten eines Knotens abgeschaltet, verrät nur `/1` selbst, dass er fehlt."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import verwaiste

    haus = Haus(hass, (HOST,))
    await haus.start(VERSION_ALT)
    neuron = haus.spiele[HOST].daten["struktur"][1]["neuronId"]
    register = er.async_get(hass)
    for e in er.async_entries_for_config_entry(register, haus.entry.entry_id):
        if e.unique_id.startswith(neuron):
            register.async_update_entity(e.entity_id, disabled_by=er.RegistryEntryDisabler.USER)
    await haus.neu_einlesen()
    haus.spiele[HOST].stoerung = ("struktur", _zweiter_knoten_null)
    await haus.start_scheitert()
    assert not verwaiste.finden(hass, haus.entry, haus.koordinatoren)


async def test_dauerhaft_unlesbares_haelt_eine_aktualisierung_nicht_auf(hass):
    """Verdeckt der Eintrag nichts Bekanntes, gilt der dritte Versuch, und der nächste Start ist ruhig."""
    haus = Haus(hass, (HOST,))
    await haus.start(VERSION_ALT)
    vorher = haus.aktive()
    haus.spiele[HOST].stoerung = ("struktur", _dazu(None))
    for version in (VERSION_NEU, VERSION_SPAETER):
        assert await haus.start(version) == {HOST: 3}
        assert await haus.fassung() == version
        assert await haus.start(version) == {}
        assert haus.aktive() == vorher


async def test_voruebergehend_verdecktes_neues_kommt_mit_der_wiederholung(hass):
    """Eine neue Fassung liest mehr; steckt das beim ersten Versuch hinter Unlesbarem, folgt ein zweiter."""
    from homeassistant.helpers import entity_registry as er

    haus = Haus(hass, (HOST,))
    await haus.start(VERSION_ALT)
    speicher = haus._speicher(HOST)
    stand = await speicher.async_load()
    neuron = haus.spiele[HOST].daten["struktur"][1]["neuronId"]
    alle = stand["data"]["devices"]
    stand["data"]["devices"] = [d for d in alle if not d["id"].startswith(neuron)]
    assert len(stand["data"]["devices"]) < len(alle)
    await speicher.async_save(stand)
    register = er.async_get(hass)
    for e in er.async_entries_for_config_entry(register, haus.entry.entry_id):
        if e.unique_id.startswith(neuron):
            register.async_remove(e.entity_id)
    versuche = []

    def _beim_ersten_versuch(d, s):
        versuche.append(1)
        return _zweiter_knoten_null(d, s) if len(versuche) == 1 else (d, s)

    haus.spiele[HOST].stoerung = ("struktur", _beim_ersten_versuch)
    assert await haus.start() == {HOST: 2}
    gespeichert = (await haus._speicher(HOST).async_load())["data"]["devices"]
    assert {d["id"] for d in gespeichert} == {d["id"] for d in alle}


@pytest.mark.parametrize("gespeichert", [True, False])
async def test_eine_unlesbare_adresse_im_menue_legt_nichts_still(hass, gespeichert):
    """Mit Stand liest die Erkennung die Datenpunkte einzeln nach; ohne ihn wird nichts gespeichert."""
    haus = Haus(hass, (HOST,))
    await haus.start(VERSION_ALT)
    vorher = haus.aktive()
    if not gespeichert:
        await haus.neu_einlesen()
    haus.spiele[HOST].stoerung = ("menueseite", _ohne_adresse)
    assert await haus.start() == {HOST: 3}
    assert haus.aktive() == vorher
    assert await haus.fassung() == (VERSION_NEU if gespeichert else None)


async def test_eine_neue_steuerung_entsteht_nur_einmal(hass):
    """Die kleinste Seriennummer gibt ihr die Kennung; ohne deren Knoten scheitert das Laden."""
    haus = Haus(hass, (HOST,))
    haus.spiele[HOST].daten["struktur"].sort(key=lambda k: k["neuronId"])
    haus.spiele[HOST].stoerung = ("struktur", _erster(None))
    await haus.start_scheitert()
    assert not haus.steuerungen()
    haus.spiele[HOST].stoerung = None
    await haus.start()
    assert len(haus.steuerungen()) == 1


async def test_eine_leere_struktur_laesst_den_gespeicherten_stand_stehen(hass):
    """Nach dem Einschalten nennt `/1` kurz keinen Knoten; das ist kein Umbau der Anlage."""
    haus = Haus(hass, (HOST,))
    await haus.start(VERSION_ALT)
    vorher = haus.aktive()
    haus.spiele[HOST].stoerung = ("struktur", lambda _d, s: ([], s))
    await haus.start()
    assert await haus.fassung() == VERSION_ALT
    assert haus.aktive() == vorher
    assert haus.koordinatoren[HOST].client.devices
