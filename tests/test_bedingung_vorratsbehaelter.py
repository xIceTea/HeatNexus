"""PuroWIN mit reiner Direktschnecke: Sie hat keinen Vorratsbehälter, ihr Status meldet trotzdem „Fehler“."""

from __future__ import annotations

import json

import pytest

from . import test_anlagenkatalog_ha as _einrichtung
from .anlagenkatalog import FEHLT, Nachspiel, erkennen
from .conftest import requires_frontend, requires_ha, requires_moderne_ha

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

ANLAGE = "purowin-uml-puffer"
ZUFUEHRUNG = "/1/60/0/39/59/0"
STATUS = "/1/60/0/39/76/0"
OHNE_ANTWORT = (None, 0)
ZUFUEHRUNG_META = Nachspiel(ANLAGE).einzel[ZUFUEHRUNG][0]


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return


def _stellen(spiel, antwort) -> None:
    """Das Zuführsystem der Nachbildung auf einen Wert oder eine andere Antwort stellen."""
    if isinstance(antwort, str):
        antwort = ({**ZUFUEHRUNG_META, "value": antwort}, 200)
    spiel.einzel[ZUFUEHRUNG] = antwort


def _zufuehrung(monkeypatch, antwort) -> None:
    """Jede neue Nachbildung mit diesem Zuführsystem beginnen lassen."""
    laden = Nachspiel.__init__

    def init(self, name):
        laden(self, name)
        _stellen(self, antwort)

    monkeypatch.setattr(Nachspiel, "__init__", init)


@pytest.mark.parametrize(
    ("antwort", "ohne"),
    [
        ("0", True),
        ("1", False),
        ("2", False),
        ("-", False),
        ("", False),
        (FEHLT, False),
        (OHNE_ANTWORT, False),
    ],
)
async def test_nur_die_belegte_direktschnecke_zaehlt(monkeypatch, antwort, ohne):
    _zufuehrung(monkeypatch, antwort)
    client, spiel, _daten = await erkennen(ANLAGE, "betreiber")
    assert client.ohne_behaelter == (frozenset({STATUS}) if ohne else frozenset())
    # Eine Einstellung ändert sich nicht im Betrieb; sie gehört nicht in den Abruf.
    assert ZUFUEHRUNG not in client.poll_oids
    vorher = len(spiel.anfragen)
    await client.fetch_all()
    assert not [url for url, _status in spiel.anfragen[vorher:] if url.endswith(ZUFUEHRUNG)]


async def test_mit_der_werksebene_kostet_die_einstellung_keine_eigene_anfrage():
    client, spiel, _daten = await erkennen(ANLAGE, "alles")
    assert client.ohne_behaelter == {STATUS}
    assert not [url for url, _status in spiel.anfragen if url == f"/api/1.0/lookup{ZUFUEHRUNG}"]


async def test_andere_baureihen_lesen_das_zufuehrsystem_nicht():
    client, spiel, _daten = await erkennen("biowin-1415-puffer", "betreiber")
    assert client.ohne_behaelter == frozenset()
    assert not [url for url, _status in spiel.anfragen if "/39/59/" in url]


async def test_ohne_antwort_gilt_das_letzte_ergebnis(monkeypatch):
    _zufuehrung(monkeypatch, "0")
    client, spiel, _daten = await erkennen(ANLAGE, "betreiber")
    _stellen(spiel, OHNE_ANTWORT)
    await client.async_init(erzwingen=True)
    assert client.ohne_behaelter == {STATUS}
    # Ein nachgerüstetes Saugsystem gilt nach dem nächsten Einlesen.
    _stellen(spiel, "1")
    await client.async_init(erzwingen=True)
    assert client.ohne_behaelter == frozenset()


async def test_ohne_antwort_beim_ersten_einlesen_folgt_ein_neuer_versuch(monkeypatch):
    _zufuehrung(monkeypatch, OHNE_ANTWORT)
    client, spiel, _daten = await erkennen(ANLAGE, "betreiber")
    assert client.erkennung_unvollstaendig
    _stellen(spiel, "0")
    await client.async_init(erzwingen=True)
    assert client.ohne_behaelter == {STATUS}
    assert not client.erkennung_unvollstaendig


async def test_das_ergebnis_uebersteht_den_neustart(monkeypatch):
    _zufuehrung(monkeypatch, "0")
    client, _spiel, _daten = await erkennen(ANLAGE, "betreiber")
    stand = json.loads(json.dumps(client.export_discovery()))
    client.restore_discovery({**stand, "ohne_behaelter": None})
    assert client.ohne_behaelter == frozenset()
    client.restore_discovery(stand)
    assert client.ohne_behaelter == {STATUS}


@pytest.mark.parametrize(("antwort", "ohne"), [("0", True), ("1", False), (FEHLT, False)])
async def test_oberflaeche_und_zustand(hass, monkeypatch, antwort, ohne):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.dashboard import dashboard_konfiguration
    from custom_components.heatnexus.dashboard.anlagen import anlagen_lesen
    from custom_components.heatnexus.panel import panel_daten
    from custom_components.heatnexus.schema.karte import anlagenschema

    _zufuehrung(monkeypatch, antwort)
    eintrag = await _einrichtung._einrichten(hass, ANLAGE, "betreiber")
    try:
        [status] = [
            e
            for e in er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
            if e.unique_id.endswith("-39-76-0")
        ]
        assert status.disabled_by is None
        assert hass.states.get(status.entity_id).state == ("unknown" if ohne else "fehler")

        [anlage] = anlagen_lesen(hass)
        bild = anlagenschema(anlage["teile"])
        assert ('display="none"' in bild["svg"]) is ohne
        assert (status.entity_id not in [e["entity"] for e in bild["vorrat"]]) is ohne
        seiten = json.dumps(dashboard_konfiguration(hass, als_karte=True), default=str)
        assert (status.entity_id not in seiten) is ohne
        panel = json.dumps(panel_daten(hass), default=str)
        assert (status.entity_id not in panel) is ohne
    finally:
        await _einrichtung._abbauen(hass, eintrag)
