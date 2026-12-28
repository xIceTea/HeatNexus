"""Der Vollabzug: Ein gescheiterter Lauf lässt den bekannten Stand stehen."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

KERN = [{"id": "SN1-0-0-7-0", "oid": "/1/60/0/0/7/0", "type": "temperature"}]


@pytest.fixture
def client():
    from custom_components.heatnexus.client import WindhagerHttpClient

    c = WindhagerHttpClient("192.0.2.10", "geheim")
    c.devices = list(KERN)
    c.oids = {"/1/60/0/0/7/0"}
    c.poll_oids = {"/1/60/0/0/7/0"}
    return c


@pytest.mark.parametrize(
    ("antwort", "fassung"),
    [
        (({"device": "mb6620-TEM/MB6621", "version": "v3.3.0"}, 200), (3, 3, 0)),
        ((None, 503), (2, 0, 11)),
    ],
)
async def test_ein_vollabzug_liest_die_software_neu(client, monkeypatch, antwort, fassung):
    """Nach einem Update des InfoWIN Touch gilt die neue Fassung, auch für Modbus TCP."""
    client.geraeteinfo = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
    client._modbus_ziele = {}

    async def liefern(wert=None):
        return wert

    async def _get(url, *_args, **_kwargs):
        return antwort if url.endswith("/info/deviceinfo") else (None, 404)

    monkeypatch.setattr(client, "_get", _get)
    monkeypatch.setattr(client, "_struktur_lesen", lambda: liefern([]))
    monkeypatch.setattr(client, "_lese_knotendaten", liefern)
    monkeypatch.setattr(client, "_statische_adressen", lambda: liefern(set()))
    monkeypatch.setattr(client, "_lade_geraetetexte", liefern)

    await client._discover()

    assert client.modbus_fassung == fassung
    assert client.modbus_moeglich is (fassung >= (3, 1, 0))


async def test_ein_abgebrochener_lauf_stellt_den_schaltstand_wieder_her(client, monkeypatch):
    bekannt = {"praefixe": {"/1/60/0": 7}, "quellen": {}, "weg": {}}
    client._schaltstand = bekannt

    async def discover(nur_kern=False):
        client._schaltstand = {"praefixe": {}, "quellen": {}, "weg": {}}
        raise OSError("Leitung weg")

    monkeypatch.setattr(client, "_discover", discover)

    with pytest.raises(OSError):
        await client.async_init()

    assert client._schaltstand == bekannt


async def test_ein_abgebrochener_lauf_stellt_den_stand_wieder_her(client, monkeypatch):
    async def discover(nur_kern=False):
        client.devices = [{"id": "halb", "oid": "/1/60/0/2/1/0"}]
        client.oids = {"/1/60/0/2/1/0"}
        raise OSError("Leitung weg")

    monkeypatch.setattr(client, "_discover", discover)

    with pytest.raises(OSError):
        await client.async_init()

    assert client.devices == KERN
    assert client.oids == {"/1/60/0/0/7/0"}
    assert client._vollstaendig is False


@pytest.mark.parametrize("vollstaendig", [False, True])
def test_ein_uebernommener_stand_weiss_ob_er_vollstaendig_ist(client, vollstaendig):
    """Nur Grunddaten: Der Vollabzug steht noch aus, und nichts gilt bis dahin als verwaist."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client._vollstaendig = vollstaendig
    neu = WindhagerHttpClient("192.0.2.10", "geheim")
    neu.restore_discovery(client.export_discovery())
    assert neu._vollstaendig is vollstaendig
    # Vor dieser Angabe gespeicherte Stände stammen immer aus einem Vollabzug.
    alt = {k: w for k, w in client.export_discovery().items() if k != "vollstaendig"}
    neu.restore_discovery(alt)
    assert neu._vollstaendig is True


async def test_waehrend_des_laufs_liefert_der_abruf_den_bekannten_stand(client, monkeypatch):
    gesehen: list = []

    async def discover(nur_kern=False):
        client.devices = []
        gesehen.append(await client.fetch_all())

    async def nichts():
        return None

    monkeypatch.setattr(client, "_discover", discover)
    monkeypatch.setattr(client, "_apply_metadata", nichts)
    monkeypatch.setattr(client, "_fetch_oid", _wert)
    # Meldungsliste und Uhrzeit fragten sonst die Adresse wirklich an.
    monkeypatch.setattr(client, "_fetch_stoerspeicher", lambda meldungen=None: nichts())
    monkeypatch.setattr(client, "_systemzeit_lesen", nichts)

    await client.async_init()

    assert gesehen[0]["devices"] == KERN


async def test_ein_magerer_abgleich_gilt_nicht_als_vollstaendig(client, monkeypatch, ohne_pause):
    """Der alte Stand bleibt, aber er wird nicht als Ergebnis der neuen Fassung gespeichert."""
    bekannt = {f"/1/60/0/9/{n}/0" for n in range(100)}
    client.oids = set(bekannt)
    client._vollstaendig = True

    async def discover(nur_kern=False):
        client.oids = {"/1/60/0/9/0/0"}

    async def nichts():
        return None

    monkeypatch.setattr(client, "_discover", discover)
    monkeypatch.setattr(client, "_apply_metadata", nichts)

    ergebnis = await ohne_pause._einlesen_mit_wiederholung(client, "192.0.2.10", True)

    assert ergebnis != ohne_pause.EINLESEN_VOLL
    assert client.oids == bekannt
    assert client._vollstaendig is True


async def test_nach_einem_magerlauf_nennt_das_protokoll_den_magerschutz(
    client, monkeypatch, ohne_pause, caplog
):
    client.oids = {f"/1/60/0/9/{n}/0" for n in range(100)}
    client._vollstaendig = True

    async def discover(nur_kern=False):
        client.oids = {"/1/60/0/9/0/0"}

    async def nichts():
        return None

    monkeypatch.setattr(client, "_discover", discover)
    monkeypatch.setattr(client, "_apply_metadata", nichts)

    await ohne_pause._einlesen_mit_wiederholung(client, "192.0.2.10", True)

    (schluss,) = [r.getMessage() for r in caplog.records if "nicht vollständig" in r.getMessage()]
    assert "Magerschutz" in schluss
    assert "Metadaten" not in schluss


async def _wert(oid):
    return oid, "1"


# ---------------------------------------------------------------------------
# Wiederholung und Meldung
# ---------------------------------------------------------------------------
class _Client:
    def __init__(self, fehler: list):
        self.fehler = fehler
        self.laeufe = 0
        self.erkennung_unvollstaendig = False
        self.magerlauf = False
        self.stumme_teile = []

    async def async_init(self, erzwingen=False):
        self.laeufe += 1
        if self.fehler:
            raise self.fehler.pop(0)


@pytest.fixture
def ohne_pause(monkeypatch):
    from custom_components.heatnexus import einlesen

    monkeypatch.setattr(einlesen, "VOLLABZUG_PAUSEN", (0, 0))
    return einlesen


async def test_ein_gescheiterter_lauf_wird_wiederholt(ohne_pause):
    client = _Client([OSError("weg")])

    ergebnis = await ohne_pause._einlesen_mit_wiederholung(client, "192.0.2.10", False)
    assert ergebnis == ohne_pause.EINLESEN_VOLL
    assert client.laeufe == 2


async def test_nach_dem_letzten_versuch_gibt_er_auf(ohne_pause):
    client = _Client([OSError("weg")] * 5)

    ergebnis = await ohne_pause._einlesen_mit_wiederholung(client, "192.0.2.10", False)
    assert ergebnis == ohne_pause.EINLESEN_FEHLER
    assert client.laeufe == 3


async def test_ein_unvollstaendiger_lauf_wird_wiederholt(ohne_pause):
    client = _Client([])
    client.erkennung_unvollstaendig = True

    ergebnis = await ohne_pause._einlesen_mit_wiederholung(client, "192.0.2.10", False)
    assert ergebnis == ohne_pause.EINLESEN_LUECKEN
    assert client.laeufe == 3


def test_ohne_vollstaendigen_lauf_keine_fertigmeldung(ohne_pause, monkeypatch):
    erstellt: list = []
    entfernt: list = []
    monkeypatch.setattr(
        ohne_pause.persistent_notification, "async_create", lambda *a, **k: erstellt.append(a)
    )
    monkeypatch.setattr(
        ohne_pause.persistent_notification, "async_dismiss", lambda *a, **k: entfernt.append(a)
    )
    eintrag = SimpleNamespace(
        entry_id="e1",
        title="Heizhaus",
        options={"meldung_einlesen": True},
        runtime_data={"einlesen_offen": {"192.0.2.10"}},
    )

    ohne_pause._einlesen_abgeschlossen(None, eintrag, "192.0.2.10", erfolgreich=False)

    assert not erstellt
    assert entfernt


def test_ein_spaeterer_vollstaendiger_lauf_hebt_das_scheitern_auf(ohne_pause):
    daten = {"einlesen_offen": {"192.0.2.10"}}
    eintrag = SimpleNamespace(entry_id="e1", title="Haus 1", options={}, runtime_data=daten)

    ohne_pause._einlesen_abgeschlossen(None, eintrag, "192.0.2.10", erfolgreich=False)
    assert daten["einlesen_gescheitert"] == {"192.0.2.10"}

    ohne_pause._einlesen_abgeschlossen(None, eintrag, "192.0.2.10")
    assert not daten["einlesen_gescheitert"]


@pytest.mark.parametrize("vollstaendig", [False, True])
def test_die_nachrechnung_beginnt_erst_nach_einem_lueckenlosen_lauf(
    ohne_pause, monkeypatch, vollstaendig
):
    gemeldet: list = []
    befund = SimpleNamespace(eingelesen=lambda _entry, host: gemeldet.append(host))
    monkeypatch.setattr(ohne_pause, "befund_holen", lambda _hass: befund)
    monkeypatch.setattr(ohne_pause, "async_call_later", lambda _hass, _zeit, ruf: ruf(None))
    monkeypatch.setattr(ohne_pause, "async_entity_ids_umstellen", lambda *_: None)
    eintrag = SimpleNamespace(
        entry_id="e1",
        title="Haus 1",
        options={},
        runtime_data={"einlesen_offen": {"192.0.2.10"}},
        async_on_unload=lambda _ruf: None,
    )

    ohne_pause._meldung_planen(None, eintrag, "192.0.2.10", vollstaendig)

    assert gemeldet == (["192.0.2.10"] if vollstaendig else [])
