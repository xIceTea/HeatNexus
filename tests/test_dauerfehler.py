"""Dauerhafte Fehlantworten über mehrere Starts: gespeicherter Stand, Aktualisierung, Heilung.

Nachgespielt wird der Weg der Einrichtung mit echtem Client, Speicher und Registry: Stand laden,
aufräumen, im Hintergrund einlesen, speichern.
"""

from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from .anlagenkatalog import HOST
from .conftest import requires_ha
from .test_kaputte_antworten import OHNE_AUSKUNFT, Stoerspiel, _erster, _ohne_pausen

pytestmark = requires_ha()
__all__ = ["_ohne_pausen"]

ZWEITE = "192.0.2.11"
VERSION_ALT, VERSION_NEU = "1.0.0", "2.0.0"
PASSWORT = "x"
# Diese bekannten Adressen nennt das Menü nicht; ihre Metadaten liest die Erkennung einzeln.
KURATIERT, AUS_DER_EBENE = "/1/15/0/3/58/0", "/1/15/0/3/78/0"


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

    def __init__(self, hass, spiele: dict) -> None:
        from homeassistant.core import callback
        from homeassistant.helpers.dispatcher import async_dispatcher_connect
        from pytest_homeassistant_custom_component.common import MockConfigEntry

        from custom_components.heatnexus.const import DOMAIN, SIGNAL_NEUE_ENTITAETEN

        self.hass, self.spiele = hass, spiele
        self.entry = MockConfigEntry(
            domain=DOMAIN,
            title="Haus",
            data={"systems": [{"host": h, "password": PASSWORT, "label": h} for h in spiele]},
            options={h: {"levels": ["info", "operate", "service"]} for h in spiele},
        )
        self.entry.add_to_hass(hass)
        self.koordinatoren: dict = {}
        self.laeufe: dict[str, int] = {}
        async_dispatcher_connect(
            hass,
            SIGNAL_NEUE_ENTITAETEN.format(self.entry.entry_id),
            callback(lambda: self._anlegen()),
        )

    def ebenen(self, host: str, ebenen: list[str]) -> None:
        optionen = {**self.entry.options, host: {"levels": ebenen}}
        self.hass.config_entries.async_update_entry(self.entry, options=optionen)

    def _anlegen(self) -> None:
        from homeassistant.helpers import entity_registry as er

        from custom_components.heatnexus.const import DOMAIN

        # Alles als Sensor: Hier zählt nur, ob die Entität bleibt.
        for koordinator in self.koordinatoren.values():
            for d in koordinator.data["devices"]:
                if d.get("enabled_default", True):
                    er.async_get(self.hass).async_get_or_create(
                        "sensor", DOMAIN, d["id"], config_entry=self.entry
                    )

    async def start(self, version: str = VERSION_NEU) -> dict[str, int]:
        """Home Assistant startet neu; zurück kommen die vollen Läufe je Steuerung."""
        from homeassistant.helpers.storage import Store

        import custom_components.heatnexus as heatnexus
        from custom_components.heatnexus import einlesen, stilllegung
        from custom_components.heatnexus.const import DISCOVERY_STORE_VERSION
        from custom_components.heatnexus.erkennungsstand import (
            store_key,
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
            store = Store(hass, DISCOVERY_STORE_VERSION, store_key(entry, host))
            abdruck = umfang_fingerprint(scope)
            geladen, abgleichen = await heatnexus._erkennungsstand_laden(
                hass, entry, client, store, host, scope, abdruck, host, mem, version
            )
            if not geladen:
                await client.async_init_basic()
            koordinator = self._koordinator(client, host)
            await koordinator.async_refresh()
            self.koordinatoren[host] = koordinator
            if not geladen or abgleichen:
                offen.append((koordinator, client, store, host, abdruck, host, mem, version))
                offen[-1] += (geladen,)
        self._anlegen()
        stilllegung.abgewaehlte_entitaeten_stilllegen(hass, entry, self.koordinatoren)
        self.gleich_nach_dem_start = self.abgeschaltet()
        for angaben in offen:
            await einlesen.vollabzug(hass, entry, *angaben)
        await hass.async_block_till_done()
        return self.laeufe

    def _koordinator(self, client, host: str):
        koordinator = SimpleNamespace(client=client, host=host, label=host, data=None)

        async def async_refresh():
            koordinator.data = {"devices": copy.deepcopy(client.devices), "oids": {}}

        async def gezaehlt(erzwingen: bool = False, echt=client.async_init):
            self.laeufe[host] = self.laeufe.get(host, 0) + 1
            await echt(erzwingen=erzwingen)

        koordinator.async_refresh = async_refresh
        client.async_init = gezaehlt
        return koordinator

    def eintraege(self) -> dict[str, str]:
        from homeassistant.helpers import entity_registry as er

        register = er.async_get(self.hass)
        eigene = er.async_entries_for_config_entry(register, self.entry.entry_id)
        return {e.unique_id: e for e in eigene}

    def abgeschaltet(self) -> set[str]:
        return {k for k, e in self.eintraege().items() if e.disabled_by is not None}

    async def alter_stand(self, host: str, ohne: str) -> None:
        """Der Stand einer früheren Fassung: ohne die Felder dieser Fassung und ohne `ohne`."""
        from homeassistant.helpers.storage import Store

        from custom_components.heatnexus.const import DISCOVERY_STORE_VERSION
        from custom_components.heatnexus.erkennungsstand import store_key

        store = Store(self.hass, DISCOVERY_STORE_VERSION, store_key(self.entry, host))
        stand = await store.async_load()
        for feld in ("luecken", "luecken_bestaetigt"):
            stand["data"].pop(feld, None)
        stand["data"]["devices"] = [d for d in stand["data"]["devices"] if d["id"] != ohne]
        await store.async_save({**stand, "version": VERSION_ALT})


@pytest.fixture
def _ohne_wartezeit(monkeypatch):
    from custom_components.heatnexus import einlesen

    monkeypatch.setattr(einlesen, "VOLLABZUG_PAUSEN", (0, 0))
    monkeypatch.setattr(einlesen, "_meldung_planen", lambda *_a: None)


async def _bewohnt(hass, *hosts: str) -> tuple[Haus, str]:
    """Ein Haus, das unter der vorigen Fassung lief; dazu eine Kennung, die erst die neue kennt."""
    from homeassistant.helpers import entity_registry as er

    bauen = {HOST: Stoerspiel, ZWEITE: Zweitspiel}
    haus = Haus(hass, {h: bauen[h]("uml-puffer") for h in hosts})
    for spiel in haus.spiele.values():
        for oid in (KURATIERT, AUS_DER_EBENE):
            spiel.daten["funktionen"]["/1/15/0"]["datapoints"][oid]["_menu"] = None
    await haus.start(VERSION_ALT)
    client = haus.koordinatoren[HOST].client
    assert {client._kennung(KURATIERT), client._kennung(AUS_DER_EBENE)} <= set(haus.eintraege())
    neu = next(k for k in haus.eintraege() if k.startswith("KAT02N014-0-") and k.count("-") == 4)
    await haus.alter_stand(HOST, neu)
    er.async_get(hass).async_remove(haus.eintraege()[neu].entity_id)
    return haus, neu


STRUKTUR = {
    "fremder Eintrag null": lambda d, s: ([*d, None], s),
    "bekannter Knoten null": _erster(None),
    "bekannte Funktion unlesbar": lambda d, s: (
        [{**d[0], "functions": [None, *d[0]["functions"][1:]]}, *d[1:]],
        s,
    ),
}
METADATEN = ["401", "403", "500", "502", "409 ohne Kennungsgrund", "Zeitüberschreitung"]


@pytest.mark.parametrize("fehler", [*METADATEN, *STRUKTUR])
@pytest.mark.parametrize("hosts", [(HOST,), (HOST, ZWEITE)], ids=["eine", "zwei"])
async def test_aktualisierung_mit_dauerfehler(hass, _ohne_wartezeit, fehler, hosts):
    """Kein Verlust, keine Stilllegung, ein gespeicherter Stand und höchstens ein weiterer Lauf."""
    haus, neu = await _bewohnt(hass, *hosts)
    vorher = set(haus.eintraege())
    spiel = haus.spiele[HOST]
    if fehler in STRUKTUR:
        spiel.stoerung = ("struktur", STRUKTUR[fehler], None)
        erwartet = set() if neu.startswith("KAT02N014") and "bekannt" in fehler else {neu}
    else:
        spiel.stoerung = ("metadaten", OHNE_AUSKUNFT[fehler], AUS_DER_EBENE.removeprefix("/1/"))
        erwartet = {neu}

    laeufe = await haus.start()
    assert laeufe[HOST] <= 3
    assert laeufe.get(ZWEITE, 1) == 1
    assert set(haus.eintraege()) == vorher | erwartet
    assert not haus.abgeschaltet()

    laeufe = await haus.start()
    assert not haus.gleich_nach_dem_start
    assert not haus.abgeschaltet()
    assert laeufe.get(HOST, 0) <= 1
    assert await haus.start() == {}

    spiel.stoerung = None
    assert (await haus.start("3.0.0"))[HOST] == 1
    assert set(haus.eintraege()) == vorher | {neu}
    assert not haus.abgeschaltet()
    assert not haus.koordinatoren[HOST].client.luecken
    assert await haus.start("3.0.0") == {}


async def test_entferntes_und_abgewaehltes_wird_trotz_dauerfehler_aufgeraeumt(
    hass, _ohne_wartezeit
):
    haus, _neu = await _bewohnt(hass, HOST, ZWEITE)
    luecke = KURATIERT.removeprefix("/1/")
    haus.spiele[HOST].stoerung = ("metadaten", OHNE_AUSKUNFT["502"], luecke)
    struktur = haus.spiele[ZWEITE].daten["struktur"]
    entfernt = next(k for k in struktur if str(k["nodeId"]) == "16")
    struktur.remove(entfernt)
    weg = {k for k in haus.eintraege() if k.startswith("ZWEI16-")}
    bedienung = {
        d["id"]
        for d in haus.koordinatoren[HOST].client.devices
        if d.get("level") == "operate" and d["id"] in haus.eintraege()
    }
    assert weg
    assert bedienung
    haus.ebenen(HOST, ["info"])

    await haus.start()

    assert weg <= haus.abgeschaltet()
    geblieben = bedienung & set(haus.eintraege())
    jetzt = {d["id"] for d in haus.koordinatoren[HOST].client.devices}
    assert geblieben <= jetzt
    assert geblieben != bedienung
    assert not (haus.abgeschaltet() - weg)


async def test_ohne_vorstand_bleibt_die_entitaet_zur_luecke(hass, _ohne_wartezeit):
    """Nach „neu einlesen“ fehlt die Beschreibung; Entität, Hinweis und Gerät bleiben unberührt."""
    from homeassistant.helpers.storage import Store

    from custom_components.heatnexus import verwaiste
    from custom_components.heatnexus.const import DISCOVERY_STORE_VERSION, DOMAIN
    from custom_components.heatnexus.erkennungsstand import store_key

    haus, _neu = await _bewohnt(hass, HOST)
    vorher = set(haus.eintraege())
    haus.spiele[HOST].stoerung = ("metadaten", OHNE_AUSKUNFT["502"], None)
    await Store(hass, DISCOVERY_STORE_VERSION, store_key(haus.entry, HOST)).async_remove()

    await haus.start()

    client = haus.koordinatoren[HOST].client
    fehlend = vorher - {d["id"] for d in client.devices}
    assert fehlend
    assert not haus.abgeschaltet()
    assert verwaiste.finden(hass, haus.entry, haus.koordinatoren) == []
    geraet = SimpleNamespace(id="g", identifiers={(DOMAIN, sorted(fehlend)[0])})
    assert not verwaiste.geraet_entfernbar(hass, haus.entry, haus.koordinatoren, geraet)

    haus.spiele[HOST].stoerung = None
    await haus.start()
    beschrieben = {d["id"] for d in haus.koordinatoren[HOST].client.devices}
    assert vorher - beschrieben == set()
    assert not haus.abgeschaltet() & vorher
