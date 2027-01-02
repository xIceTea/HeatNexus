"""Einrichtung eines Eintrags und der Vollabzug im Hintergrund.

`async_setup_entry` und `vollabzug` waren die beiden größten ungeprüften
Abläufe der Integration – und zugleich die, an denen die schwersten Fehler
hingen: Die v0.5.0-Regression „verbunden, aber keine Daten" entstand genau
hier, weil die Erkennung im Zeitfenster des Abrufs lief.

Geprüft wird deshalb der Ablauf, nicht die Anlage: Der Client ist eine
Attrappe. Was zählt, ist die Reihenfolge – schneller Start aus den
Grunddaten, Vollabzug im Hintergrund, Erkennungsstand hinterher auf Platte.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import pytest

from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

# **Vor der ersten `hass`-Fixture importieren.** Die Testumgebung blendet
# `custom_components` aus, sobald sie eine Home-Assistant-Instanz aufgebaut hat;
# ein Import aus dem Test heraus scheitert dann mit `ModuleNotFoundError`. Beim
# Einsammeln der Datei läuft noch keine Instanz – hier geht er.
if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from custom_components.heatnexus import _zwischenspeicher_schluessel
    from custom_components.heatnexus.const import (
        CONF_KESSELART,
        CONF_LEVELS,
        CONF_MODULPUMPE,
        CONF_SYSTEMS,
        DOMAIN,
    )
    from custom_components.heatnexus.erkennungsstand import nur_anzeige_geaendert


def test_der_zwischenspeicher_trennt_steuerungen_hinter_einer_adresse():
    """Zwei Einträge hinter einem Router teilen die Adresse; ihr Erkennungsstand bleibt getrennt."""
    erste = _zwischenspeicher_schluessel({"host": "192.0.2.1", "port": 8080}, "f", "de")
    zweite = _zwischenspeicher_schluessel({"host": "192.0.2.1", "port": 8081}, "f", "de")
    ohne_port = _zwischenspeicher_schluessel({"host": "192.0.2.1"}, "f", "de")

    assert erste != zweite
    assert ohne_port == "192.0.2.1|f|de"


DESKRIPTOREN = [
    {
        "oid": "/1/15/0/0/7/0",
        "name": "Kesseltemperatur Ist",
        "type": "temperature",
        "device_id": "0000ABCD1234-0",
        "device_name": "PuroWIN",
        "id": "0000ABCD1234-0-0-7-0",
        "fct_type": 25,
        "enabled_default": True,
    }
]

# Was der Vollabzug zusätzlich findet – der Sinn des Hintergrundlaufs.
ZUSAETZLICH = [
    *DESKRIPTOREN,
    {
        "oid": "/1/15/0/2/1/0",
        "name": "Betriebsphase",
        "type": "enum_sensor",
        "device_id": "0000ABCD1234-0",
        "device_name": "PuroWIN",
        "id": "0000ABCD1234-0-2-1-0",
        "fct_type": 25,
        "enabled_default": True,
    },
]


class AttrappenClient:
    """Ein Client, der nie ins Netz geht.

    Er zählt mit, was aufgerufen wurde – daran hängt die eigentliche Frage
    dieser Tests: Läuft der Vollabzug wirklich erst *nach* der Einrichtung?
    """

    letzte: AttrappenClient | None = None
    erkennung_unvollstaendig = False
    stumme_teile: tuple[str, ...] = ()
    erster_abruf = False
    bus_fehlt = False
    geraeteinfo_gelesen = False
    anfragen_insgesamt = 0
    anfragen_im_abruf = 0

    def __init__(self, **kwargs: Any) -> None:
        """Die Anlagenangaben nimmt sie entgegen und legt sie beiseite."""
        self.host = kwargs.get("host")
        self.port = kwargs.get("port")
        self.auth_errors = 0
        self.request_count = 3
        self.devices = list(DESKRIPTOREN)
        self.basic_aufgerufen = 0
        self.init_aufgerufen = 0
        self.geschlossen = False
        self.gepollt: set[str] = set()
        self.exportiert = {"devices": DESKRIPTOREN}
        # Was die Steuerung über sich selbst sagt. Ein aus dem Zwischenspeicher
        # wiederhergestellter Stand holt beides nach; ohne die Felder liefe die
        # Einrichtung hier in einen AttributeError.
        self.geraeteinfo: dict[str, Any] = {}
        self.werksbezeichnung: dict[str, str] = {}
        self.geraeteinfo_abrufe = 0
        # Die Sprache wandert in den gespeicherten Stand; fehlt sie, scheitert
        # der Hintergrundlauf und der Eintrag lässt sich nicht mehr entladen.
        self.sprache = kwargs.get("sprache", "de")
        AttrappenClient.letzte = self

    def profil_waehlen(self, wahl: str | None) -> None:
        self.profil_wahl = wahl

    @property
    def ist_touch(self) -> bool:
        from custom_components.heatnexus.client.gemeinsam import ist_touch

        return ist_touch(self.geraeteinfo)

    @property
    def profil_vorgabe(self) -> str:
        from custom_components.heatnexus.client.gemeinsam import profil_ohne_wahl

        return profil_ohne_wahl(self.geraeteinfo)

    async def _lese_geraeteinfo(self) -> None:
        self.geraeteinfo_abrufe += 1
        self.geraeteinfo = {"device": "MB66xx", "version": "1.0"}

    async def geraeteinfo_auffrischen(self) -> bool:
        return False

    async def _lese_knotendaten(self) -> None:
        self.werksbezeichnung = {"15": "UMUMLZ"}

    async def async_init_basic(self) -> None:
        self.basic_aufgerufen += 1

    async def async_init(self, erzwingen: bool = False) -> None:
        self.init_aufgerufen += 1
        self.devices = list(ZUSAETZLICH)
        self.exportiert = {"devices": ZUSAETZLICH}

    async def fetch_all(self, budget: float | None = None) -> dict[str, Any]:
        return {
            "devices": self.devices,
            "oids": {"/1/15/0/0/7/0": "63.5"},
            "objects": {},
            "status": {},
        }

    def export_discovery(self) -> dict[str, Any]:
        return self.exportiert

    def restore_discovery(self, daten: dict[str, Any]) -> None:
        self.devices = list(daten.get("devices") or [])

    def aufgenommene_fehlen(self) -> bool:
        return False

    def steuerung_kennung(self) -> str:
        return "0000ABCD1234"

    def strukturaenderung_abholen(self) -> bool:
        return False

    def register_poll_oid(self, oid: str, klasse: str | None = None) -> None:
        self.gepollt.add(oid)

    def unregister_poll_oid(self, oid: str, klasse: str | None = None) -> None:
        self.gepollt.discard(oid)

    async def close(self) -> None:
        self.geschlossen = True


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    """Ohne diesen Schalter legt die Testumgebung eigene Integrationen nicht vor."""
    return enable_custom_integrations


@pytest.fixture(autouse=True)
async def _aufraeumen(hass):
    """Nach jedem Test die Uhr vorstellen und den Eintrag entladen.

    Zwei Zeitgeber bleiben sonst stehen und die Testumgebung schlägt Alarm:
    der Takt des Koordinators und die verzögerte Erfolgsmeldung des
    Vollabzugs. Beides gehört zum Ablauf – hier wird es nur sauber beendet.
    """
    yield

    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus.einlesen import MELDUNG_VERZOEGERUNG

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=MELDUNG_VERZOEGERUNG + 1))
    await hass.async_block_till_done()
    for geladen in hass.config_entries.async_entries(DOMAIN):
        if geladen.state is ConfigEntryState.LOADED:
            await hass.config_entries.async_unload(geladen.entry_id)
    await hass.async_block_till_done()


@pytest.fixture
def eintrag(hass):
    """Ein Konfigurationseintrag mit genau einer Anlage."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        # Der Config-Flow steht auf Fassung 2; ein Eintrag mit der Vorgabe 1
        # ginge in die Migration statt in die Einrichtung.
        version=2,
        title="Heizhaus",
        data={
            "name": "Heizhaus",
            CONF_SYSTEMS: [
                {"host": "192.0.2.10", "password": "geheim", "label": "Heizhaus"},
            ],
        },
        options={},
    )
    eintrag.add_to_hass(hass)
    return eintrag


async def _einrichten(hass, eintrag) -> bool:
    """Den Eintrag mit der Attrappe einrichten und alles abwarten."""
    with patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient):
        erfolg = await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done()
    return erfolg


# ---------------------------------------------------------------------------
# Einrichtung
# ---------------------------------------------------------------------------
async def test_die_einrichtung_gelingt_und_legt_die_geraete_an(hass, eintrag):
    """Anlage, Steuerung und Funktion – drei Ebenen, wie die Anlage gebaut ist."""
    from homeassistant.helpers import device_registry as dr

    assert await _einrichten(hass, eintrag) is True

    registry = dr.async_get(hass)
    kennungen = {
        wert
        for geraet in dr.async_entries_for_config_entry(registry, eintrag.entry_id)
        for bereich, wert in geraet.identifiers
        if bereich == DOMAIN
    }
    # Die Heizungsanlage selbst, die Steuerung unter ihrer Seriennummer und
    # die Funktion darunter.
    assert eintrag.entry_id in kennungen
    assert "0000ABCD1234" in kennungen
    assert "0000ABCD1234-0" in kennungen


async def test_die_geraete_haengen_untereinander(hass, eintrag):
    """Die Funktion hängt an der Steuerung, die Steuerung an der Anlage."""
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.registrierung import geraet_suchen

    assert await _einrichten(hass, eintrag) is True

    registry = dr.async_get(hass)
    anlage = geraet_suchen(registry, eintrag.entry_id, eintrag.entry_id)
    steuerung = geraet_suchen(registry, "0000ABCD1234", eintrag.entry_id)
    funktion = geraet_suchen(registry, "0000ABCD1234-0", eintrag.entry_id)
    assert steuerung.via_device_id == anlage.id
    assert funktion.via_device_id == steuerung.id


async def test_jede_art_bekommt_die_domaene_ihrer_plattform(hass, eintrag):
    """Auch eine Klasse aus einem Unterpaket der Plattform trägt deren Domäne."""
    from custom_components.heatnexus import PLATFORMS
    from custom_components.heatnexus.entity import TYP_DOMAENE

    assert await _einrichten(hass, eintrag) is True

    assert set(TYP_DOMAENE.values()) <= {str(plattform) for plattform in PLATFORMS}
    assert TYP_DOMAENE["laufzeit"] == "sensor"
    assert TYP_DOMAENE["time_program"] == "sensor"


async def test_die_dienste_stehen_ohne_eintrag_bereit(hass):
    """Angemeldet werden sie in `async_setup`; eine Automation mit ihnen bleibt so gültig."""
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, DOMAIN, {})

    assert hass.services.has_service(DOMAIN, "rediscover")
    assert hass.services.has_service(DOMAIN, "dashboard_ausgeben")


@pytest.mark.parametrize("dienst", ["rediscover", "dashboard_ausgeben"])
async def test_die_dienste_verlangen_administratorrechte(hass, hass_read_only_user, dienst):
    """`rediscover` löst einen Vollabzug aus, `dashboard_ausgeben` gibt nur Admins Auskunft."""
    from homeassistant.core import Context
    from homeassistant.exceptions import Unauthorized
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, DOMAIN, {})

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            dienst,
            {},
            blocking=True,
            return_response=True,
            context=Context(user_id=hass_read_only_user.id),
        )


def _alle_dienste() -> set[str]:
    """Jeder Dienst aus `services.yaml`."""
    from pathlib import Path

    import yaml

    datei = Path(__file__).parents[1] / "custom_components" / "heatnexus" / "services.yaml"
    return set(yaml.safe_load(datei.read_text(encoding="utf-8")))


def _plattformdienst_fehlt() -> bool:
    """Ob Home Assistant Entitätsdienste nur an der Plattform anmelden kann."""
    if ha_fehlt():
        return True
    from homeassistant.helpers import service

    return not hasattr(service, "async_register_platform_entity_service")


@pytest.mark.skipif(_plattformdienst_fehlt(), reason="Fassung meldet nur an der Plattform an")
async def test_die_entitaetsdienste_stehen_ohne_eintrag_bereit(hass):
    """Mit der neuen Schnittstelle meldet `async_setup` auch jeden Entitätsdienst an."""
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, DOMAIN, {})

    assert {d for d in _alle_dienste() if not hass.services.has_service(DOMAIN, d)} == set()


@pytest.mark.skipif(_plattformdienst_fehlt(), reason="Fassung meldet nur an der Plattform an")
@pytest.mark.parametrize(
    ("domaene", "dienst", "daten", "methode"),
    [
        ("climate", "set_vorgabe", {"temperature": 21}, "async_set_vorgabe"),
        ("sensor", "meldungen_loeschen", {}, "leeren"),
        ("number", "brennstoff_lieferung_loeschen", {"lieferung": 1}, "async_lieferung_loeschen"),
        ("date", "pflege_erledigung_loeschen", {"tag": "2026-11-30"}, "async_erledigung_loeschen"),
        (
            "date",
            "pflege_erledigung_aendern",
            {"tag": "2026-11-30", "neuer_tag": "2026-11-20"},
            "async_erledigung_aendern",
        ),
    ],
)
async def test_ein_entitaetsdienst_erreicht_die_entitaet_seiner_plattform(
    hass, domaene, dienst, daten, methode
):
    """Der in `async_setup` angemeldete Dienst findet die Entität seiner Plattform."""
    from homeassistant.helpers.entity import Entity
    from homeassistant.setup import async_setup_component
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    assert await async_setup_component(hass, DOMAIN, {})
    aufrufe: list[dict[str, Any]] = []

    async def aufgerufen(self, **felder) -> None:
        aufrufe.append(felder)

    attrappe = type(
        "Ziel",
        (Entity,),
        {methode: aufgerufen, "_attr_name": "Ziel", "_attr_supported_features": 0xFF},
    )()
    plattform = MockEntityPlatform(hass, domain=domaene, platform_name=DOMAIN)
    await plattform.async_add_entities([attrappe])

    await hass.services.async_call(
        DOMAIN, dienst, daten, target={"entity_id": attrappe.entity_id}, blocking=True
    )

    assert len(aufrufe) == 1


async def test_ohne_neue_schnittstelle_meldet_async_setup_keine_entitaetsdienste_an(
    hass, monkeypatch
):
    """Ohne die neue Schnittstelle meldet `async_setup` nur die Dienste der Integration an."""
    from homeassistant.setup import async_setup_component

    from custom_components.heatnexus import dienste

    monkeypatch.setattr(dienste, "PLATTFORMDIENST", None)
    assert await async_setup_component(hass, DOMAIN, {})

    assert {d for d in _alle_dienste() if hass.services.has_service(DOMAIN, d)} == {
        "rediscover",
        "dashboard_ausgeben",
    }


async def test_ohne_neue_schnittstelle_melden_die_plattformen_die_dienste_an(
    hass, eintrag, monkeypatch
):
    """Ohne die neue Schnittstelle meldet jede Plattform ihre Entitätsdienste beim Einrichten an."""
    from custom_components.heatnexus import dienste

    monkeypatch.setattr(dienste, "PLATTFORMDIENST", None)
    assert await _einrichten(hass, eintrag) is True

    assert {d for d in _alle_dienste() if not hass.services.has_service(DOMAIN, d)} == set()


async def test_ohne_anlage_im_eintrag_wird_nicht_eingerichtet(hass):
    """Ein Eintrag ohne Anlage ist kein Grund, halb zu starten."""
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    leer = MockConfigEntry(domain=DOMAIN, version=2, title="Leer", data={}, options={})
    leer.add_to_hass(hass)

    await hass.config_entries.async_setup(leer.entry_id)
    await hass.async_block_till_done()

    assert leer.state is ConfigEntryState.SETUP_RETRY


async def test_eine_unerreichbare_anlage_meldet_nicht_bereit(hass, eintrag):
    """`ConfigEntryNotReady` statt eines halb eingerichteten Eintrags.

    Und die Verbindung wird dabei geschlossen – sonst bliebe bei jedem
    Wiederholungsversuch eine Sitzung liegen.
    """
    from homeassistant.config_entries import ConfigEntryState

    class Unerreichbar(AttrappenClient):
        async def async_init_basic(self) -> None:
            raise OSError("Netzwerk nicht erreichbar")

    with patch("custom_components.heatnexus.WindhagerHttpClient", Unerreichbar):
        await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done()

    assert eintrag.state is ConfigEntryState.SETUP_RETRY
    assert AttrappenClient.letzte.geschlossen is True


async def test_ein_gescheiterter_erstabruf_schliesst_die_verbindung(hass, eintrag):
    """Der Erstabruf wirft `ConfigEntryNotReady`; die Sitzung bleibt dabei nicht liegen."""
    from homeassistant.config_entries import ConfigEntryState

    class OhneWerte(AttrappenClient):
        async def fetch_all(self, budget: float | None = None) -> dict[str, Any]:
            raise OSError("Anlage antwortet nicht")

    with patch("custom_components.heatnexus.WindhagerHttpClient", OhneWerte):
        await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done()

    assert eintrag.state is ConfigEntryState.SETUP_RETRY
    assert AttrappenClient.letzte.geschlossen is True


async def test_scheitert_die_einrichtung_schliesst_sie_jede_anlage(hass):
    """Eine schon verbundene Anlage hält ihre Verbindung sonst bis zum Neustart."""
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.exceptions import InvalidAuth

    zwei = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="Zwei",
        data={
            "name": "Zwei",
            CONF_SYSTEMS: [
                {"host": "192.0.2.10", "password": "geheim", "label": "Haus A"},
                {"host": "192.0.2.11", "password": "geheim", "label": "Haus B"},
            ],
        },
        options={},
    )
    zwei.add_to_hass(hass)
    clients: list[AttrappenClient] = []

    class EineFehlt(AttrappenClient):
        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            clients.append(self)

        async def async_init_basic(self) -> None:
            if self.host == "192.0.2.11":
                raise InvalidAuth

        async def fetch_all(self, budget: float | None = None) -> dict[str, Any]:
            raise OSError("Anlage antwortet nicht")

    with patch("custom_components.heatnexus.WindhagerHttpClient", EineFehlt):
        await hass.config_entries.async_setup(zwei.entry_id)
        await hass.async_block_till_done()

    assert zwei.state is ConfigEntryState.SETUP_ERROR
    assert [c.geschlossen for c in clients] == [True, True]
    await hass.config_entries.async_unload(zwei.entry_id)


class Touch(AttrappenClient):
    """Meldet sich als InfoWIN Touch und hat schon Anfragen gestellt."""

    def __init__(self, **kwargs: Any) -> None:
        """Wie die Attrappe, mit den Anfragen bis zum Erstabruf."""
        super().__init__(**kwargs)
        self.anfragen_insgesamt = 25

    async def async_init_basic(self) -> None:
        self.basic_aufgerufen += 1
        self.geraeteinfo = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}


async def test_ein_gescheiterter_erstabruf_speichert_den_zaehler_des_touch(
    hass, eintrag, hass_storage
):
    """Sofort gespeichert: Ein späterer Schreibauftrag überschriebe sonst den nächsten Versuch."""
    from homeassistant.config_entries import ConfigEntryState

    from custom_components.heatnexus import protokoll

    class OhneWerte(Touch):
        async def fetch_all(self, budget: float | None = None) -> dict[str, Any]:
            raise OSError("Anlage antwortet nicht")

    with patch("custom_components.heatnexus.WindhagerHttpClient", OhneWerte):
        await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done()

    assert eintrag.state is ConfigEntryState.SETUP_RETRY
    schluessel = protokoll.store_key(eintrag.entry_id, "192.0.2.10")
    assert hass_storage[schluessel]["data"]["anfragen"] == 25
    await hass.config_entries.async_unload(eintrag.entry_id)


@pytest.mark.parametrize(
    ("auskunft", "vorher", "erwartet"),
    [
        # Neues Touch: gezählt, aber der Stand davor bleibt unbekannt.
        ("mb6620-TEM/MB6621", None, {"anfragen": 10, "unbekannt": True}),
        ("mb6620-TEM/MB6621", {"anfragen": 100, "seit": "x"}, {"anfragen": 110, "seit": "x"}),
        # Scheitert schon die erste Anfrage, zeigt der gespeicherte Zähler, dass es ein Touch ist.
        (None, {"anfragen": 100, "seit": "x"}, {"anfragen": 110, "seit": "x"}),
        ("MB6621", None, None),
        (None, None, None),
    ],
)
async def test_eine_gescheiterte_einrichtung_zaehlt_ihre_abfragen_am_touch(
    hass, eintrag, hass_storage, auskunft, vorher, erwartet
):
    from homeassistant.config_entries import ConfigEntryState

    from custom_components.heatnexus import protokoll
    from custom_components.heatnexus.exceptions import CannotConnect

    schluessel = protokoll.store_key(eintrag.entry_id, "192.0.2.10")
    if vorher is not None:
        hass_storage[schluessel] = {
            "version": protokoll.STORE_VERSION,
            "key": schluessel,
            "data": vorher,
        }

    class Abgebrochen(AttrappenClient):
        async def async_init_basic(self) -> None:
            self.anfragen_insgesamt = 5
            if auskunft:
                self.geraeteinfo = {"device": auskunft}
            raise CannotConnect

    with patch("custom_components.heatnexus.WindhagerHttpClient", Abgebrochen):
        await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.config_entries.async_reload(eintrag.entry_id)
        await hass.async_block_till_done()

    assert eintrag.state is ConfigEntryState.SETUP_RETRY
    if erwartet is None:
        assert schluessel not in hass_storage
    else:
        daten = hass_storage[schluessel]["data"]
        assert daten == {"seit": daten["seit"], **erwartet}
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_scheitert_eine_anlage_speichert_die_andere_ihren_zaehler(hass, hass_storage):
    from homeassistant.config_entries import ConfigEntryState

    from custom_components.heatnexus import protokoll, verbindung_lauf

    zwei = _zwei_anlagen(hass)

    class EineFehlt(Touch):
        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self.anfragen_insgesamt = 0

        async def async_init_basic(self) -> None:
            await super().async_init_basic()
            self.anfragen_insgesamt = 25
            if self.host == "192.0.2.11":
                await asyncio.sleep(0.05)
                raise OSError("Anlage antwortet nicht")

    with patch("custom_components.heatnexus.WindhagerHttpClient", EineFehlt):
        await hass.config_entries.async_setup(zwei.entry_id)
        await hass.async_block_till_done()
        assert zwei.state is ConfigEntryState.LOADED
        # Weitere Anfragen an die fehlende zählen dazu; das Entladen schreibt nicht den alten Stand.
        await protokoll.nachzaehlen(hass, zwei.entry_id, "192.0.2.11", Touch())
        assert await hass.config_entries.async_unload(zwei.entry_id)

    for host, anfragen in (("192.0.2.10", 25), ("192.0.2.11", 50)):
        daten = hass_storage[protokoll.store_key(zwei.entry_id, host)]["data"]
        assert daten["anfragen"] == anfragen
    # Die Antwortzeiten der gelungenen Anlage gehen dabei nicht verloren.
    assert verbindung_lauf.store_key(zwei.entry_id, "192.0.2.10") in hass_storage


def _zwei_anlagen(hass):
    """Ein Eintrag mit zwei Steuerungen."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    zwei = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="Zwei",
        data={
            "name": "Zwei",
            CONF_SYSTEMS: [
                {"host": "192.0.2.10", "password": "geheim", "label": "Haus A"},
                {"host": "192.0.2.11", "password": "geheim", "label": "Haus B"},
            ],
        },
        options={},
    )
    zwei.add_to_hass(hass)
    return zwei


async def test_eine_haengende_anlage_endet_an_der_frist_der_einrichtung(hass, monkeypatch):
    """Sie wird abgebrochen und geschlossen; das abgewiesene Passwort bleibt der Grund."""
    from homeassistant.config_entries import ConfigEntryState

    import custom_components.heatnexus as modul
    from custom_components.heatnexus.exceptions import InvalidAuth

    monkeypatch.setattr(modul, "EINRICHTUNG_FRIST", 0.05)
    zwei = _zwei_anlagen(hass)
    clients: list[AttrappenClient] = []

    class EineHaengt(AttrappenClient):
        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            clients.append(self)

        async def async_init_basic(self) -> None:
            if self.host == "192.0.2.10":
                await asyncio.Event().wait()
            raise InvalidAuth

    with patch("custom_components.heatnexus.WindhagerHttpClient", EineHaengt):
        await asyncio.wait_for(hass.config_entries.async_setup(zwei.entry_id), timeout=10)
        await hass.async_block_till_done()

    assert zwei.state is ConfigEntryState.SETUP_ERROR
    assert [c.geschlossen for c in clients] == [True, True]
    await hass.config_entries.async_unload(zwei.entry_id)


async def test_ein_fehler_nach_dem_verbinden_schliesst_die_verbindung(hass, eintrag):
    """Nach einem gescheiterten Setup ruft Home Assistant kein Entladen auf."""
    import custom_components.heatnexus as modul

    async def kaputt(*_argumente) -> None:
        raise RuntimeError("Plattform kaputt")

    with (
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
        patch.object(modul, "_entitaeten_einrichten", kaputt),
    ):
        await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done()

    assert AttrappenClient.letzte.geschlossen is True
    assert modul.laufzeitdaten(eintrag) is None


async def test_ein_spaeter_fehler_haelt_befund_und_plattformen_an(hass, eintrag):
    """Scheitert das Setup nach den Plattformen, läuft danach weder Sammler noch Entität weiter."""
    from homeassistant.helpers import entity_registry as er

    import custom_components.heatnexus as modul
    from custom_components.heatnexus.befund.laufzeit import befund_holen

    async def kaputt(*_argumente) -> None:
        raise RuntimeError("Oberfläche kaputt")

    with (
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
        patch.object(modul, "_oberflaechen_einrichten", kaputt),
    ):
        await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done()

    befund = befund_holen(hass)
    assert [s for s in befund.sammler.values() if s.entry.entry_id == eintrag.entry_id] == []
    assert eintrag.entry_id not in befund._abmelden
    entitaeten = er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
    assert entitaeten
    # Entladen lässt registrierte Entitäten als „unavailable“ mit `restored` stehen.
    zustaende = [hass.states.get(e.entity_id) for e in entitaeten]
    assert [z.entity_id for z in zustaende if z and not z.attributes.get("restored")] == []


async def test_eine_zeitueberschreitung_beim_verbinden_gilt_als_nicht_bereit(hass, eintrag):
    """Der Erstabruf hat ein eigenes, großzügiges Zeitfenster – reißt es, ist Schluss."""
    from homeassistant.config_entries import ConfigEntryState

    class Langsam(AttrappenClient):
        async def async_init_basic(self) -> None:
            raise TimeoutError

    with patch("custom_components.heatnexus.WindhagerHttpClient", Langsam):
        await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done()

    assert eintrag.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.parametrize(("zustand", "geplant"), [("running", 1), ("stopping", 0)])
async def test_beim_herunterfahren_wird_kein_laden_nachgeholt(hass, eintrag, zustand, geplant):
    """Home Assistant bricht dabei selbst ab; der Zeitgeber überlebte sonst das Ende."""
    from homeassistant.core import CoreState

    import custom_components.heatnexus as modul

    with (
        patch.object(hass, "state", CoreState[zustand]),
        patch.object(modul, "async_call_later") as spaeter,
    ):
        modul._nach_abbruch_laden(hass, eintrag)

    assert spaeter.call_count == geplant


async def test_der_eintrag_laesst_sich_wieder_entladen(hass, eintrag):
    """Entladen muss gehen, sonst braucht jede Änderung einen Neustart."""
    from homeassistant.config_entries import ConfigEntryState

    assert await _einrichten(hass, eintrag) is True

    assert await hass.config_entries.async_unload(eintrag.entry_id) is True
    await hass.async_block_till_done()

    assert eintrag.state is ConfigEntryState.NOT_LOADED


async def test_nach_dem_entladen_heisst_das_panel_wie_vorher(hass):
    """Mit einem anderen Namen lädt die offene Oberfläche neu und verlässt dabei die Einstellungen."""
    from homeassistant.loader import async_get_integration

    import custom_components.heatnexus as modul

    fassungen = []

    async def merken(_hass, _gewuenscht, version="") -> None:
        fassungen.append(version)

    with (
        patch.object(modul, "_gemeinsam_gewuenscht", return_value=True),
        patch.object(modul, "async_setup_dashboard"),
        patch.object(modul, "_oberflaeche_anwenden", merken),
    ):
        await modul._oberflaechen_einrichten(hass, None)

    assert fassungen == [str((await async_get_integration(hass, modul.DOMAIN)).version)]


async def test_scheitert_das_entladen_laeuft_der_befund_weiter(hass, eintrag):
    """Bleibt der Eintrag geladen, steht auch nichts still, was zu ihm gehört."""
    from custom_components.heatnexus.befund.laufzeit import befund_holen

    assert await _einrichten(hass, eintrag) is True

    async def bleibt(*_argumente) -> bool:
        return False

    with patch.object(hass.config_entries, "async_unload_platforms", bleibt):
        assert await hass.config_entries.async_unload(eintrag.entry_id) is False
    await hass.async_block_till_done()

    befund = befund_holen(hass)
    assert eintrag.entry_id in befund._abmelden
    assert [s for s in befund.sammler.values() if s.entry.entry_id == eintrag.entry_id]

    import custom_components.heatnexus as modul

    # Aufräumen: Der Eintrag steht in FAILED_UNLOAD, Home Assistant entlädt ihn nicht mehr selbst.
    koordinatoren = list(modul.laufzeitdaten(eintrag)["coordinators"].values())
    assert await modul.async_unload_entry(hass, eintrag) is True
    for koordinator in koordinatoren:
        await koordinator.async_shutdown()


async def test_beim_entladen_bleiben_keine_laufzeitdaten_stehen(hass, eintrag):
    """Ein entladener Eintrag darf nirgends mehr mitgezählt werden.

    An den Laufzeitdaten hängen der Zeitgeber der Einlese-Meldung und die
    Geräteliste des Dashboards. Bleiben sie stehen, meldet HeatNexus eine
    Anlage als bereit, die es nicht mehr gibt.
    """
    import custom_components.heatnexus as modul

    assert await _einrichten(hass, eintrag) is True
    assert modul.laufzeitdaten(eintrag) is not None

    assert await hass.config_entries.async_unload(eintrag.entry_id) is True
    await hass.async_block_till_done()

    assert modul.laufzeitdaten(eintrag) is None


async def test_das_entladen_wartet_den_laufenden_abruf_ab(hass, eintrag, caplog):
    """Die Verbindung schließt erst, wenn der laufende Abruf beendet ist."""
    import logging

    import custom_components.heatnexus as modul

    ablauf: list[str] = []
    laeuft, freigabe = asyncio.Event(), asyncio.Event()

    class Haengt(AttrappenClient):
        anhalten = False

        async def fetch_all(self, budget: float | None = None) -> dict[str, Any]:
            if self.anhalten:
                ablauf.append("abruf")
                laeuft.set()
                await freigabe.wait()
                ablauf.append("abruf fertig")
            return await super().fetch_all(budget)

        async def close(self) -> None:
            ablauf.append("schließen")
            await super().close()

    with patch("custom_components.heatnexus.WindhagerHttpClient", Haengt):
        assert await hass.config_entries.async_setup(eintrag.entry_id) is True
        await hass.async_block_till_done()
    (koordinator,) = modul.laufzeitdaten(eintrag)["coordinators"].values()
    koordinator.client.anhalten = True
    abruf = asyncio.create_task(koordinator.async_refresh())
    await laeuft.wait()
    caplog.clear()

    entladen = asyncio.create_task(hass.config_entries.async_unload(eintrag.entry_id))
    await asyncio.wait({entladen}, timeout=0.2)
    freigabe.set()
    assert await entladen is True
    await abruf

    assert ablauf == ["abruf", "abruf fertig", "schließen"]
    warnungen = [z for z in caplog.records if z.levelno >= logging.WARNING]
    assert not [z for z in warnungen if z.name.startswith("custom_components.heatnexus")]


# ---------------------------------------------------------------------------
# Vollabzug
# ---------------------------------------------------------------------------
async def test_der_vollabzug_laeuft_nach_der_einrichtung(hass, eintrag):
    """Die Reihenfolge, an der v0.5.0 scheiterte.

    Eingerichtet wird aus den Grunddaten; der vollständige Lauf kommt
    hinterher als Hintergrundaufgabe. Liefe er davor, stünde er im
    Zeitfenster des Abrufs und die Einrichtung fiele in die
    Zeitüberschreitung.
    """
    assert await _einrichten(hass, eintrag) is True

    client = AttrappenClient.letzte
    assert client.basic_aufgerufen == 1
    assert client.init_aufgerufen == 1
    # Und er hat wirklich etwas dazugefunden.
    assert len(client.devices) == len(ZUSAETZLICH)


async def test_der_vollabzug_legt_den_erkennungsstand_ab(hass, eintrag):
    """Sonst müsste die Anlage nach jedem Neustart 30 bis 120 s neu gelesen werden."""
    assert await _einrichten(hass, eintrag) is True

    gespeichert = hass.data[DOMAIN]["_discovery_cache"]
    assert gespeichert, "kein Erkennungsstand im Arbeitsspeicher"
    stand = next(iter(gespeichert.values()))
    assert len(stand["devices"]) == len(ZUSAETZLICH)


async def test_ein_entfernter_eintrag_hinterlaesst_keinen_erkennungsstand(hass, eintrag):
    """Sonst zeigte eine andere Steuerung unter derselben Adresse die Werte der alten."""
    assert await _einrichten(hass, eintrag) is True
    assert hass.data[DOMAIN]["_discovery_cache"]

    await hass.config_entries.async_remove(eintrag.entry_id)

    assert not hass.data[DOMAIN]["_discovery_cache"]


def _einlese_meldung(hass, eintrag):
    from homeassistant.components import persistent_notification

    from custom_components.heatnexus.einlesen import meldungs_id

    meldungen = persistent_notification._async_get_or_create_notifications(hass)
    return meldungen.get(meldungs_id(eintrag))


async def test_nach_dem_vollabzug_erscheint_die_erfolgsmeldung(hass, eintrag):
    """Die Erfolgsmeldung ersetzt die Ankündigung, sobald die Verzögerung abgelaufen ist."""
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus.einlesen import MELDUNG_VERZOEGERUNG

    hass.config_entries.async_update_entry(eintrag, options={"meldung_einlesen": True})
    assert await _einrichten(hass, eintrag) is True
    assert _einlese_meldung(hass, eintrag)["title"] == "HeatNexus is reading the system"

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=MELDUNG_VERZOEGERUNG + 1))
    await hass.async_block_till_done()

    meldung = _einlese_meldung(hass, eintrag)
    assert meldung["title"] == "HeatNexus is ready"
    assert eintrag.runtime_data["einlesen_offen"] == set()


async def test_eine_eigene_id_vor_dem_ersten_neustart_bleibt(hass, eintrag):
    """Auch nachgemeldete Entitäten gelten nach dem Vollabzug als fertig benannt."""
    from homeassistant.helpers import entity_registry as er
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus.einlesen import MELDUNG_VERZOEGERUNG

    assert await _einrichten(hass, eintrag) is True
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=MELDUNG_VERZOEGERUNG + 1))
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    kennungen = [b["id"] for b in ZUSAETZLICH]
    eigene = {}
    for nummer, e in enumerate(er.async_entries_for_config_entry(registry, eintrag.entry_id)):
        if e.unique_id in kennungen:
            eigene[e.unique_id] = f"{e.domain}.meine_{nummer}"
            registry.async_update_entity(e.entity_id, new_entity_id=eigene[e.unique_id])
    assert eigene

    assert await hass.config_entries.async_unload(eintrag.entry_id)
    assert await _einrichten(hass, eintrag) is True

    stand = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(registry, eintrag.entry_id)
    }
    assert {k: stand[k] for k in eigene} == eigene


async def test_nach_dem_entladen_erscheint_keine_erfolgsmeldung(hass, eintrag, monkeypatch):
    """Der Zeitgeber der Erfolgsmeldung endet mit dem Eintrag."""
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus import einlesen

    aufrufe: list = []
    monkeypatch.setattr(einlesen, "_einlesen_abgeschlossen", lambda *a, **k: aufrufe.append(a))
    assert await _einrichten(hass, eintrag) is True
    assert await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.async_block_till_done()

    verzoegerung = timedelta(seconds=einlesen.MELDUNG_VERZOEGERUNG + 1)
    async_fire_time_changed(hass, dt_util.utcnow() + verzoegerung)
    await hass.async_block_till_done()

    assert not aufrufe


async def test_ein_gescheiterter_vollabzug_laesst_die_anlage_laufen(hass, eintrag):
    """Was schon eingelesen ist, bleibt nutzbar.

    Der Hintergrundlauf ist eine Ergänzung, keine Voraussetzung. Fällt er aus,
    darf er nicht den eingerichteten Eintrag mitnehmen.
    """
    from homeassistant.config_entries import ConfigEntryState

    class HalbKaputt(AttrappenClient):
        async def async_init(self, erzwingen: bool = False) -> None:
            self.init_aufgerufen += 1
            raise OSError("Verbindung abgebrochen")

    with patch("custom_components.heatnexus.WindhagerHttpClient", HalbKaputt):
        assert await hass.config_entries.async_setup(eintrag.entry_id) is True
        await hass.async_block_till_done()

    assert eintrag.state is ConfigEntryState.LOADED
    assert AttrappenClient.letzte.init_aufgerufen == 1


async def test_ein_abgebrochener_vollabzug_wird_nicht_als_fehler_gemeldet(hass, eintrag):
    """Beim Entladen wird die Hintergrundaufgabe abgebrochen – das ist normal."""

    class Abgebrochen(AttrappenClient):
        async def async_init(self, erzwingen: bool = False) -> None:
            self.init_aufgerufen += 1
            raise asyncio.CancelledError

    with patch("custom_components.heatnexus.WindhagerHttpClient", Abgebrochen):
        assert await hass.config_entries.async_setup(eintrag.entry_id) is True
        await hass.async_block_till_done()

    assert AttrappenClient.letzte.init_aufgerufen == 1


async def test_ein_bekannter_erkennungsstand_spart_das_neue_einlesen(hass, eintrag):
    """Zweite Einrichtung aus dem Arbeitsspeicher: kein Grundabruf, kein Vollabzug.

    Genau dafür gibt es den Zwischenspeicher – das Aktivieren einer einzelnen
    abgeschalteten Entität lädt den Eintrag neu, und das darf die Anlage nicht
    jedes Mal 30 bis 120 Sekunden lang beschäftigen.
    """
    assert await _einrichten(hass, eintrag) is True
    assert await hass.config_entries.async_unload(eintrag.entry_id) is True
    await hass.async_block_till_done()

    assert await _einrichten(hass, eintrag) is True

    zweiter = AttrappenClient.letzte
    assert zweiter.basic_aufgerufen == 0
    assert zweiter.init_aufgerufen == 0
    # Die Entitäten stehen trotzdem sofort bereit.
    assert len(zweiter.devices) == len(ZUSAETZLICH)


async def test_neue_software_der_steuerung_gilt_ohne_neues_einlesen(hass, eintrag, hass_storage):
    """Je Laden eine Anfrage; Geräteseite und gespeicherter Stand folgen, sein Datum bleibt."""
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.client import WindhagerHttpClient
    from custom_components.heatnexus.erkennungsstand import store_key

    class MitAuskunft(AttrappenClient):
        meldet = "0.10.1"
        geraeteinfo_gelesen = False
        geraeteinfo_auffrischen = WindhagerHttpClient.geraeteinfo_auffrischen

        async def _lese_geraeteinfo(self) -> None:
            self.geraeteinfo_abrufe += 1
            self.geraeteinfo = {"device": "MB6621", "version": self.meldet}

        async def async_init(self, erzwingen: bool = False) -> None:
            await super().async_init(erzwingen)
            await self._lese_geraeteinfo()
            self.exportiert = {"devices": ZUSAETZLICH, "geraeteinfo": self.geraeteinfo}

        def restore_discovery(self, daten: dict[str, Any]) -> None:
            super().restore_discovery(daten)
            self.geraeteinfo = dict(daten["geraeteinfo"])

    async def laden(fassung: str) -> MitAuskunft:
        MitAuskunft.meldet = fassung
        with patch("custom_components.heatnexus.WindhagerHttpClient", MitAuskunft):
            assert await hass.config_entries.async_setup(eintrag.entry_id) is True
            await hass.async_block_till_done(wait_background_tasks=True)
        return AttrappenClient.letzte

    def fassung_am_geraet() -> str | None:
        geraete = dr.async_entries_for_config_entry(dr.async_get(hass), eintrag.entry_id)
        return next(g.sw_version for g in geraete if (DOMAIN, "0000ABCD1234") in g.identifiers)

    await laden("0.10.1")
    schluessel = store_key(eintrag, "192.0.2.10")
    erster = hass_storage[schluessel]["data"]
    assert await hass.config_entries.async_unload(eintrag.entry_id) is True

    zweiter = await laden("0.10.2")

    assert (zweiter.init_aufgerufen, zweiter.geraeteinfo_abrufe) == (0, 1)
    assert fassung_am_geraet() == "0.10.2"
    danach = hass_storage[schluessel]["data"]
    assert danach["data"]["geraeteinfo"]["version"] == "0.10.2"
    assert danach["saved"] == erster["saved"]

    assert await hass.config_entries.async_unload(eintrag.entry_id) is True
    dritter = await laden("0.10.2")
    assert (dritter.init_aufgerufen, dritter.geraeteinfo_abrufe) == (0, 1)


async def test_eine_fehlende_geraeteinfo_steht_im_protokoll(hass, eintrag, caplog):
    """Das Nachlesen ist eine Beigabe; scheitert es, bleibt die Einrichtung stehen, aber nicht stumm."""
    import logging

    class OhneGeraeteinfo(AttrappenClient):
        async def _lese_geraeteinfo(self) -> None:
            raise OSError("Anlage antwortet nicht")

    assert await _einrichten(hass, eintrag) is True
    assert await hass.config_entries.async_unload(eintrag.entry_id) is True
    await hass.async_block_till_done()

    caplog.set_level(logging.DEBUG, logger="custom_components.heatnexus")
    with patch("custom_components.heatnexus.WindhagerHttpClient", OhneGeraeteinfo):
        assert await hass.config_entries.async_setup(eintrag.entry_id) is True
        await hass.async_block_till_done()

    assert "Anlage antwortet nicht" in caplog.text


class Vollstaendig(AttrappenClient):
    """Meldet nach dem Vollabzug, dass die Anlage ganz eingelesen ist."""

    _vollstaendig = False

    async def async_init(self, erzwingen: bool = False) -> None:
        await super().async_init(erzwingen)
        self._vollstaendig = True


async def _neu_erkennen(hass) -> dict:
    with patch("custom_components.heatnexus.WindhagerHttpClient", Vollstaendig):
        antwort = await hass.services.async_call(
            DOMAIN, "rediscover", {}, blocking=True, return_response=True
        )
        await hass.async_block_till_done()
    return antwort


async def test_neu_erkennen_meldet_den_stand_nach_dem_vollabzug(hass, eintrag):
    """Die Rückgabe nennt, was der Vollabzug fand, nicht den Stand der Grunddaten."""
    assert await _einrichten(hass, eintrag) is True

    antwort = await _neu_erkennen(hass)

    (anlage,) = antwort["anlagen"]
    assert anlage["entitaeten"] == len(ZUSAETZLICH)
    assert anlage["vollstaendig"] is True


async def test_neu_erkennen_kennzeichnet_einen_unfertigen_vollabzug(hass, eintrag, monkeypatch):
    from custom_components.heatnexus import dienste

    class Langsam(Vollstaendig):
        async def async_init(self, erzwingen: bool = False) -> None:
            await asyncio.Event().wait()

    monkeypatch.setattr(dienste, "WARTEZEIT_VOLLABZUG", 0.05)
    assert await _einrichten(hass, eintrag) is True

    with patch("custom_components.heatnexus.WindhagerHttpClient", Langsam):
        antwort = await hass.services.async_call(
            DOMAIN, "rediscover", {}, blocking=True, return_response=True
        )

    (anlage,) = antwort["anlagen"]
    assert anlage["vollstaendig"] is False


async def test_neu_erkennen_liest_nach_einer_absage_die_uebrigen_eintraege_ein(hass, eintrag):
    from homeassistant.config_entries import OperationNotAllowed
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    MockConfigEntry(domain=DOMAIN, version=2, title="Zweite Anlage", data={}).add_to_hass(hass)
    assert await _einrichten(hass, eintrag) is True
    gerufen = []

    async def neu_laden(entry_id):
        gerufen.append(entry_id)
        if len(gerufen) == 1:
            raise OperationNotAllowed("Eintrag lädt gerade")
        return True

    with (
        patch.object(hass.config_entries, "async_reload", neu_laden),
        pytest.raises(OperationNotAllowed, match="Eintrag lädt gerade"),
    ):
        await hass.services.async_call(DOMAIN, "rediscover", {}, blocking=True)

    assert len(gerufen) == 2


async def _untereintrag_hinzufuegen(hass, eintrag, art: str) -> bool:
    """Einen Untereintrag anlegen; zurück kommt, ob der Eintrag neu laden wollte."""
    from types import MappingProxyType
    from unittest.mock import AsyncMock

    from homeassistant.config_entries import ConfigSubentry

    with patch.object(hass.config_entries, "async_reload", AsyncMock()) as neu_laden:
        hass.config_entries.async_add_subentry(
            eintrag,
            ConfigSubentry(data=MappingProxyType({}), subentry_type=art, title=art, unique_id=art),
        )
        await hass.async_block_till_done()
    return neu_laden.called


async def test_der_untereintrag_der_automatik_laedt_nicht_neu(hass, eintrag):
    """Die Automatik legt ihren Untereintrag im laufenden Betrieb an."""
    from custom_components.heatnexus.const import SUBEINTRAG_AUTOMATIK

    assert await _einrichten(hass, eintrag) is True

    assert await _untereintrag_hinzufuegen(hass, eintrag, SUBEINTRAG_AUTOMATIK) is False


async def test_ein_anderer_untereintrag_laedt_weiter_neu(hass, eintrag):
    from custom_components.heatnexus.const import SUBEINTRAG_QUELLE

    assert await _einrichten(hass, eintrag) is True

    assert await _untereintrag_hinzufuegen(hass, eintrag, SUBEINTRAG_QUELLE) is True


def test_eine_schaubildoption_allein_laedt_nicht_neu():
    """Ein Neuladen risse jeden Verlauf für einen Takt auf „nicht verfügbar"."""
    alt = {"192.0.2.10": {CONF_LEVELS: ["info"], CONF_MODULPUMPE: False}}
    neu = {"192.0.2.10": {CONF_LEVELS: ["info"], CONF_MODULPUMPE: True}}
    assert nur_anzeige_geaendert(alt, neu) is True


def test_unveraenderte_optionen_sind_keine_anzeigeaenderung():
    """Ein neuer Untereintrag ändert keine Option und muss trotzdem neu laden."""
    optionen = {"192.0.2.10": {CONF_LEVELS: ["info"], CONF_MODULPUMPE: False}, "sprache": "auto"}
    assert nur_anzeige_geaendert(optionen, dict(optionen)) is False


def test_ein_geaenderter_umfang_laedt_neu():
    alt = {"192.0.2.10": {CONF_LEVELS: ["info"], CONF_KESSELART: "auto"}}
    neu = {"192.0.2.10": {CONF_LEVELS: ["info", "service"], CONF_KESSELART: "hackgut"}}
    assert nur_anzeige_geaendert(alt, neu) is False


def test_ohne_bekannten_vorzustand_wird_neu_geladen():
    assert nur_anzeige_geaendert({}, {"192.0.2.10": {CONF_MODULPUMPE: True}}) is False


def test_eine_neue_anlage_laedt_neu():
    alt = {"192.0.2.10": {CONF_MODULPUMPE: True}}
    neu = dict(alt, **{"192.0.2.11": {CONF_MODULPUMPE: True}})
    assert nur_anzeige_geaendert(alt, neu) is False


async def test_ein_abbruch_beim_aufraeumen_geht_weiter(hass):
    """Wird das Aufräumen selbst abgebrochen, schluckt es den Abbruch nicht."""
    import custom_components.heatnexus as modul

    async def stur() -> None:
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            await asyncio.sleep(0.2)

    hintergrund = asyncio.create_task(stur())
    await asyncio.sleep(0)
    aufraeumen = asyncio.create_task(modul._aufgaben_beenden([hintergrund]))
    await asyncio.sleep(0.01)
    aufraeumen.cancel()

    with pytest.raises(asyncio.CancelledError):
        await aufraeumen
    await asyncio.gather(hintergrund, return_exceptions=True)


def test_ein_abgewiesenes_passwort_geht_vor():
    """Scheitern zwei Steuerungen zugleich, fragt Home Assistant trotzdem nach dem Passwort."""
    from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

    import custom_components.heatnexus as modul

    nicht_bereit, passwort = ConfigEntryNotReady("weg"), ConfigEntryAuthFailed("falsch")
    assert modul._wichtigster_fehler((nicht_bereit, passwort)) is passwort
    assert modul._wichtigster_fehler((nicht_bereit,)) is nicht_bereit


def test_das_passwortfeld_heisst_passwort_gleich_welcher_zugang():
    """Das Passwort gehört zum gewählten Zugang, auch zu „USER“; das Feld nennt keinen Zugang."""
    import json
    from pathlib import Path

    wurzel = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus"
    erwartet = {"de.json": "Passwort", "en.json": "Password", "nl.json": "Wachtwoord"}
    for datei in (wurzel / "strings.json", *sorted((wurzel / "translations").glob("*.json"))):
        texte = json.loads(datei.read_text(encoding="utf-8"))
        name = "en.json" if datei.name == "strings.json" else datei.name
        for bereich in ("config", "options"):
            for schritt in texte[bereich]["step"].values():
                if "password" in schritt.get("data", {}):
                    assert schritt["data"]["password"] == erwartet[name], datei.name
        fehler = json.dumps([texte[b]["error"] for b in ("config", "options")], ensure_ascii=False)
        assert "ervice" not in fehler.replace("Service-/", ""), datei.name
