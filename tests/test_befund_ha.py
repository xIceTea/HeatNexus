"""Befund in Home Assistant: sammelt ohne Automatik, speichert je Anlage, liefert den Stand."""

from __future__ import annotations

from datetime import timedelta
import json
import time
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

PREFIX = "/1/15/0"
KESSEL = "/1/15/1"
HEIZKREIS = "SN1-2-0"


class Coordinator:
    label = "Anlage A"
    host = "192.0.2.10"
    client = SimpleNamespace(steuerung_kennung=lambda: "steuerung-SN1", ist_touch=False)

    def __init__(self) -> None:
        """Ein Heizkreis und ein Kessel mit Zählern."""
        self.data = {
            "devices": [
                {
                    "type": "climate",
                    "id": f"{HEIZKREIS}-thermostat",
                    "device_id": HEIZKREIS,
                    "prefix": PREFIX,
                    "device_name": "Heizkreis",
                },
                {
                    "type": "sensor",
                    "id": "SN1-1-0-2-80-0",
                    "device_id": "SN1-1-0",
                    "oid": f"{KESSEL}/2/80/0",
                },
            ],
            "oids": {
                f"{PREFIX}/0/0/0": "8.5",
                f"{PREFIX}/1/2/0": "45.0",
                f"{PREFIX}/0/2/0": "44.0",
                f"{PREFIX}/1/1/0": "21.0",
                f"{PREFIX}/2/10/0": "0",
                f"{PREFIX}/3/21/0": "18.0",
                f"{KESSEL}/2/80/0": "6585",
                f"{KESSEL}/2/81/0": "18201",
                f"{KESSEL}/0/9/0": "50",
                f"{KESSEL}/11/2/0": "40",
            },
        }

    def async_add_listener(self, _rueckruf):
        return lambda: None


async def _starten(hass, koordinator):
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, state=ConfigEntryState.LOADED)
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {"192.0.2.10": koordinator}}
    verwaltung = befund_holen(hass)
    await verwaltung.eintrag_starten(eintrag)
    return verwaltung, eintrag


@pytest.fixture
async def anlage(hass):
    verwaltung, eintrag = await _starten(hass, Coordinator())
    yield verwaltung, eintrag
    await verwaltung.eintrag_stoppen(eintrag)


async def test_sammelt_ohne_automatik_und_liefert_stand(hass, anlage):
    from homeassistant.util import dt as dt_util

    verwaltung, _ = anlage
    anlage_id = verwaltung.anlagen()[0]
    sammler = verwaltung.sammler[anlage_id]
    jetzt = dt_util.now().replace(minute=0, second=0, microsecond=0)
    for m in range(0, 65, 5):
        await sammler.messen(jetzt + timedelta(minutes=m))
    stunde = sammler.archiv.stunden(HEIZKREIS)[0]
    assert stunde["at"] == 8.5
    assert stunde["eingriff"] is False
    stand = verwaltung.stand(anlage_id)
    assert [a["art"] for a in stand["abschnitte"]] == ["haus", "heizkreis", "kessel"]
    kessel = stand["abschnitte"][2]["befunde"][0]
    assert kessel["angaben"]["gesamt_h_je_start"] == pytest.approx(2.76, abs=0.01)


async def test_kesselleistung_in_kw(hass, anlage):
    from homeassistant.util import dt as dt_util

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    jetzt = dt_util.now().replace(minute=0, second=0, microsecond=0)
    await sammler.messen(jetzt)
    await sammler.messen(jetzt + timedelta(hours=1))
    stunde = next(iter(sammler.archiv.stunden_k[KESSEL].values()))
    assert stunde["kwh"] == pytest.approx(20.0)


async def test_ein_ausfall_schreibt_keine_alten_werte_fort(hass, anlage):
    """Solange die Anlage nicht antwortet, hält der Bestand die letzten Werte; gemessen sind sie nicht."""
    from homeassistant.util import dt as dt_util

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    jetzt = dt_util.now().replace(minute=0, second=0, microsecond=0)
    await sammler.messen(jetzt)
    sammler.coordinator.last_update_success = False
    for stunde in (1, 2, 3):
        await sammler.messen(jetzt + timedelta(hours=stunde))
    sammler.coordinator.last_update_success = True
    await sammler.messen(jetzt + timedelta(hours=4))
    await sammler.messen(jetzt + timedelta(hours=5))

    assert len(sammler.archiv.stunden_k[KESSEL]) == 2
    assert len(sammler.archiv.stunden(HEIZKREIS)) == 2


async def test_kessel_vermerkt_den_alarmcode_je_stunde(hass, anlage):
    from homeassistant.util import dt as dt_util

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    sammler.coordinator.data["oids"][f"{KESSEL}/2/0/0"] = "320"
    jetzt = dt_util.now().replace(minute=0, second=0, microsecond=0)
    await sammler.messen(jetzt)
    sammler.coordinator.data["oids"][f"{KESSEL}/2/0/0"] = "0"
    await sammler.messen(jetzt + timedelta(hours=1))
    await sammler.messen(jetzt + timedelta(hours=2))
    stunden = list(sammler.archiv.stunden_k[KESSEL].values())
    assert [s.get("stoerung", False) for s in stunden] == [True, False]


def kessel_als(sammler, fct_type, klasse="1415"):
    """Der Kessel der Fixture-Anlage bekommt Baureihe, Geräteklasse und eine Einstellung mit Wert."""
    daten = sammler.coordinator.data
    sammler.coordinator.client.geraeteklasse = {KESSEL.split("/")[2]: klasse}
    daten["devices"][1]["fct_type"] = fct_type
    daten["devices"].append(
        {
            "type": "number",
            "id": "SN1-1-1-9-21-0",
            "device_id": "SN1-1-0",
            "oid": f"{KESSEL}/9/21/0",
            "fct_type": fct_type,
            "name": "Hysterese Brenner EIN",
            "unit": "K",
        }
    )
    daten["devices"].append({"type": "sensor", "device_id": "SN1-1-0", "oid": f"{KESSEL}/2/0/0"})
    daten["oids"][f"{KESSEL}/9/21/0"] = "8"


@pytest.mark.parametrize(
    ("fct_type", "klasse", "status"),
    [(9, "1415", "hinweis"), (9, "1403", "unauffaellig"), (25, "", "unauffaellig")],
)
async def test_taktstufe_nur_an_baureihen_mit_grenze(hass, anlage, fct_type, klasse, status):
    """Eine Grenze je Start nennt Windhager nur für die BioWIN 2; andere Kessel zeigen nur die Messung."""
    from custom_components.heatnexus.befund import kessel

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    kessel_als(sammler, fct_type, klasse)
    k = sammler._kessel(KESSEL)
    tage = [
        {
            "datum": f"2026-11-{i + 1:02d}",
            "starts": 100.0 + 10 * i,
            "bh": 50.0 + 5 * i,
            "heiztag": True,
        }
        for i in range(15)
    ]
    befund = kessel.laufzeit(tage, None, grenze_h=k.taktgrenze_h)
    assert befund.wert == pytest.approx(0.5)
    assert befund.status == status


async def test_biowin_liest_die_einstellungen_zum_takt(hass, anlage):
    from custom_components.heatnexus.befund.laufzeit import abruf

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    kessel_als(sammler, 9)
    assert {f"{KESSEL}/9/21/0", f"{KESSEL}/2/0/0"} <= abruf(sammler.coordinator)
    assert sammler._kessel(KESSEL).einstellungen == (("Hysterese Brenner EIN", 8.0, "K"),)


async def test_takt_nennt_die_minimale_laufzeit_des_kessels(hass, anlage):
    """Führt auch der Puffer `20/28`, nennt das „?“ die Einstellung am Kessel."""
    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    kessel_als(sammler, 9)
    daten = sammler.coordinator.data
    for oid, name, wert in (
        ("/1/15/0/20/28/0", "Minimale Laufzeit Pufferladung", "195"),
        (f"{KESSEL}/20/28/0", "Minimale Laufzeit", "60"),
    ):
        daten["devices"].append(
            {"type": "number", "device_id": "SN1-1-0", "oid": oid, "name": name, "unit": "min"}
        )
        daten["oids"][oid] = wert
    assert sammler._kessel(KESSEL).einstellungen[0] == ("Minimale Laufzeit", 60.0, "min")


async def test_nachrechnen_ohne_recorder_ist_leer(hass, anlage):
    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    assert await sammler.nachrechnen() == 0


def _statistik_mitschreiben(hass, sammler, monkeypatch):
    """Der Sammler sieht einen Recorder und je Adresse eine Entität; jede Abfrage wird notiert."""
    from custom_components.heatnexus.befund import laufzeit

    hass.config.components.add("recorder")
    monkeypatch.setattr(laufzeit, "_entitaet", lambda _r, d, a: f"sensor.{d}{a}")
    abfragen = []

    async def statistik(ids, arten=None):
        abfragen.append((set(ids), set(arten or ())))
        return {}

    monkeypatch.setattr(sammler, "_statistik", statistik)
    return abfragen


async def test_nachrechnen_fragt_die_statistik_einmal(hass, anlage, monkeypatch):
    """Stunden, Pflege und Abgas teilen sich eine Abfrage der Langzeitstatistik."""
    from custom_components.heatnexus.befund.laufzeit import NACHRECHNEN

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    abfragen = _statistik_mitschreiben(hass, sammler, monkeypatch)
    await sammler.nachrechnen()
    assert len(abfragen) == 1
    ids, arten = abfragen[0]
    assert "sensor.SN1-1-0/0/42/0" in ids
    assert {"mean", "min", "max"} <= arten
    assert sammler.archiv.nachgerechnet == NACHRECHNEN


async def test_nachrechnen_wartet_auf_die_eingelesene_anlage(hass, monkeypatch):
    """Mit den Grunddaten fehlt der Kessel; die Nachrechnung gälte sonst für immer als erledigt."""
    from custom_components.heatnexus.befund.laufzeit import NACHRECHNEN

    koordinator = Coordinator()
    koordinator.host = "192.0.2.10"
    koordinator.client._vollstaendig = False
    hass.config.components.add("recorder")
    verwaltung, eintrag = await _starten(hass, koordinator)
    sammler = next(iter(verwaltung.sammler.values()))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert sammler.archiv.nachgerechnet == {}

    _statistik_mitschreiben(hass, sammler, monkeypatch)
    koordinator.client._vollstaendig = True
    verwaltung.eingelesen(eintrag, "192.0.2.10")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert sammler.archiv.nachgerechnet == NACHRECHNEN
    await verwaltung.eintrag_stoppen(eintrag)


async def test_nach_dem_einlesen_steht_der_restwert_sofort_da(hass, monkeypatch):
    """Der erste Takt kommt erst nach fünf Minuten; gezählt wird bis dahin nichts."""
    koordinator = Coordinator()
    verwaltung, eintrag = await _starten(hass, koordinator)
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_zaehler(sammler)
    gezaehlt = []
    monkeypatch.setattr(sammler, "_quellen_zaehlen", lambda *_: gezaehlt.append(1))
    monkeypatch.setattr(sammler.archiv, "messen_kessel", lambda *_: gezaehlt.append(1))
    try:
        koordinator.last_update_success = False
        verwaltung.eingelesen(eintrag, "192.0.2.10")
        assert "rest" not in sammler.archiv.pflege_eintrag(KESSEL, "hauptreinigung")
        koordinator.last_update_success = True
        verwaltung.eingelesen(eintrag, "192.0.2.10")
        assert sammler.archiv.pflege_eintrag(KESSEL, "hauptreinigung")["rest"] == 140.0
        assert sammler.befund("SN1-1-0", "pflege_hauptreinigung")["grund"] != "pflege"
        assert not gezaehlt
    finally:
        await verwaltung.eintrag_stoppen(eintrag)


async def test_nachrechnen_nur_fuer_veraltete_teile(hass, anlage, monkeypatch):
    """Ist nur der Stand des Abgasteils veraltet, fragt die Statistik nur dessen Reihen ab."""
    from custom_components.heatnexus.befund.laufzeit import NACHRECHNEN

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    sammler.archiv.nachgerechnet = NACHRECHNEN | {"abgas": 0}
    abfragen = _statistik_mitschreiben(hass, sammler, monkeypatch)
    await sammler.nachrechnen()
    ids, _ = abfragen[0]
    assert ids == {f"sensor.SN1-1-0/0/{gm}/0" for gm in ("9", "11", "7", "42")}
    assert sammler.archiv.nachgerechnet == NACHRECHNEN


async def test_stoppen_speichert_und_entfernt(hass, anlage):
    verwaltung, eintrag = anlage
    await verwaltung.eintrag_stoppen(eintrag)
    assert verwaltung.anlagen() == []


async def test_websocket_liefert_anlagen(hass, hass_ws_client, anlage):
    from custom_components.heatnexus.befund.websocket import async_register_befund

    async_register_befund(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "heatnexus/befund"})
    antwort = await client.receive_json()
    assert antwort["success"]
    stand = next(iter(antwort["result"]["anlagen"].values()))
    assert {"lage", "abschnitte", "anlage", "stand"} <= set(stand)


@pytest.mark.parametrize("teil", ["heizkostenlauf", "aenderungen", "meldungszahl"])
async def test_ein_kaputter_teil_nimmt_die_auswertung_nicht_mit(
    hass, hass_ws_client, anlage, monkeypatch, teil
):
    from types import SimpleNamespace

    from custom_components.heatnexus.befund import websocket

    # Der leere Ersatz lässt jeden Zugriff auf das Modul scheitern.
    monkeypatch.setattr(websocket, teil, SimpleNamespace())
    monkeypatch.setattr(websocket.strompreis, "eingetragen", lambda _: True)
    monkeypatch.setattr(websocket.strompreis_stand, "anlage_von", lambda _: object())
    monkeypatch.setattr(websocket.strompreis_stand, "stand", lambda *_: None)
    websocket.async_register_befund(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "heatnexus/befund"})
    antwort = await client.receive_json()
    assert antwort["success"]
    assert next(iter(antwort["result"]["anlagen"].values()))["abschnitte"]


async def test_websocket_antwortet_wenn_ein_eintrag_waehrenddessen_neu_laedt(
    hass, hass_ws_client, anlage, monkeypatch
):
    from custom_components.heatnexus.befund import websocket

    verwaltung, _ = anlage

    async def neu_laden(*_):
        verwaltung.sammler.clear()

    monkeypatch.setattr(websocket, "_nacht_einsetzen", neu_laden)
    websocket.async_register_befund(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "heatnexus/befund"})
    antwort = await client.receive_json()
    assert antwort["success"]
    assert len(antwort["result"]["anlagen"]) == 1


async def test_entfernen_verwirft_das_archiv(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.befund.laufzeit import eintrag_entfernt, speicher
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, data={"systems": [{"host": "192.0.2.10"}]})
    await speicher(hass, eintrag.entry_id, "192.0.2.10").async_save({"fassung": 1})
    await eintrag_entfernt(hass, eintrag)
    assert await speicher(hass, eintrag.entry_id, "192.0.2.10").async_load() is None


async def test_sensoren_je_heizkreis_und_kessel(hass, anlage):
    from custom_components.heatnexus.befund.entitaeten import anmelden

    _, eintrag = anlage
    angelegt = []
    anmelden(hass, eintrag, angelegt.extend)
    kennungen = sorted(s.unique_id for s in angelegt)
    assert kennungen == sorted(
        [
            f"{HEIZKREIS}-befund-{art}"
            for art in ("waermespeicher", "heizgrenze", "raeume", "naechte", "vorlauf")
        ]
        + [f"SN1-1-0-befund-{art}" for art in ("laufzeit", "starts", "energie")]
    )
    for sensor in angelegt:
        sensor.hass = hass
        assert sensor.extra_state_attributes["status"] is not None, sensor.unique_id
    # „Räume am Ziel“ zählt ganze Prozent, wie an der Kachel der Auswertung.
    stellen = {s.unique_id.rsplit("-", 1)[1]: s.suggested_display_precision for s in angelegt}
    assert stellen["raeume"] == 0
    assert stellen["naechte"] == 1


async def test_ein_spaeter_bekannter_kessel_bekommt_seine_sensoren(hass, anlage):
    from homeassistant.helpers.dispatcher import async_dispatcher_send

    from custom_components.heatnexus.befund.entitaeten import anmelden
    from custom_components.heatnexus.const import SIGNAL_NEUE_ENTITAETEN

    _, eintrag = anlage
    koordinator = eintrag.runtime_data["coordinators"]["192.0.2.10"]
    kessel = koordinator.data["devices"].pop()
    angelegt = []
    anmelden(hass, eintrag, angelegt.extend)
    assert not any("SN1-1-0-befund" in s.unique_id for s in angelegt)

    koordinator.data["devices"].append(kessel)
    async_dispatcher_send(hass, SIGNAL_NEUE_ENTITAETEN.format(eintrag.entry_id))
    assert "SN1-1-0-befund-starts" in {s.unique_id for s in angelegt}


def _plattform(hass, eintrag):
    """Legt Sensoren wie Home Assistant an; ihr Zustand steht danach in `hass.states`."""
    from homeassistant.core import callback
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    plattform = MockEntityPlatform(hass, domain="sensor", platform_name="heatnexus")
    # Ein Gerät hängt nur an einer Entität, deren Plattform einen Config-Eintrag hat.
    plattform.config_entry = eintrag

    @callback
    def anlegen(neu):
        hass.async_create_task(plattform.async_add_entities(neu))

    return anlegen


def _wert_je_ziel(monkeypatch):
    """Jeder Heizkreis und Kessel, den die Auswertung kennt, bekommt einen Befund mit Wert."""
    from custom_components.heatnexus.befund import laufzeit

    def anlage(_archiv, kontext):
        ziele = [(k.kennung, "heizgrenze") for k in kontext.heizkreise]
        ziele += [(k.kennung, "laufzeit") for k in kontext.kessel]
        abschnitte = [{"kennung": z, "befunde": [{"art": art, "wert": 3.5}]} for z, art in ziele]
        return {"lage": {}, "abschnitte": abschnitte}

    monkeypatch.setattr(laufzeit.auswertung, "anlage", anlage)


def _zustand(hass, kennung):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    return hass.states.get(er.async_get(hass).async_get_entity_id("sensor", DOMAIN, kennung)).state


async def test_spaet_bekannter_kessel_zeigt_gleich_seinen_befund(hass, monkeypatch):
    """Ist der Kessel beim Laden noch unbekannt, zeigen seine Sensoren beim Anlegen den Stand."""
    from homeassistant.helpers.dispatcher import async_dispatcher_send

    from custom_components.heatnexus.befund.entitaeten import anmelden
    from custom_components.heatnexus.const import SIGNAL_NEUE_ENTITAETEN

    _wert_je_ziel(monkeypatch)
    koordinator = Coordinator()
    daten = koordinator.data
    kessel = daten["devices"].pop()
    zaehler = {k: daten["oids"].pop(k) for k in list(daten["oids"]) if k.startswith(KESSEL)}
    verwaltung, eintrag = await _starten(hass, koordinator)
    try:
        anmelden(hass, eintrag, _plattform(hass, eintrag))
        daten["devices"].append(kessel)
        daten["oids"] |= zaehler
        async_dispatcher_send(hass, SIGNAL_NEUE_ENTITAETEN.format(eintrag.entry_id))
        await hass.async_block_till_done()
        assert _zustand(hass, f"{HEIZKREIS}-befund-heizgrenze") == "3.5"
        assert _zustand(hass, "SN1-1-0-befund-laufzeit") == "3.5"
    finally:
        await verwaltung.eintrag_stoppen(eintrag)


async def test_sensoren_finden_ihren_stand_nach_neustart_des_befunds(hass, anlage, monkeypatch):
    """Startet der Befund neu, während seine Sensoren schon angelegt sind, zeigen sie sofort den Stand."""
    from custom_components.heatnexus.befund.entitaeten import anmelden

    verwaltung, eintrag = anlage
    _wert_je_ziel(monkeypatch)
    anmelden(hass, eintrag, _plattform(hass, eintrag))
    await hass.async_block_till_done()
    await verwaltung.eintrag_stoppen(eintrag)
    await verwaltung.eintrag_starten(eintrag)
    await hass.async_block_till_done()
    assert _zustand(hass, f"{HEIZKREIS}-befund-heizgrenze") == "3.5"
    assert _zustand(hass, "SN1-1-0-befund-laufzeit") == "3.5"


async def test_befund_sensoren_gelten_nicht_als_verwaist(hass, anlage):
    from custom_components.heatnexus import verwaiste

    _, eintrag = anlage
    bekannt = verwaiste.bekannte_kennungen(eintrag, eintrag.runtime_data["coordinators"])
    assert bekannt[f"{HEIZKREIS}-befund-heizgrenze"] is True
    assert bekannt["SN1-1-0-befund-energie"] is True


async def test_hinweis_erscheint_in_der_seitenleiste_wenn_gewuenscht(hass, anlage, monkeypatch):
    from homeassistant.components import persistent_notification

    from custom_components.heatnexus.automatik.verwaltung import Verwaltung

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    hinweis = {"art": "raeume", "status": "hinweis"}
    sammler.letzter = {"abschnitte": [{"kennung": HEIZKREIS, "befunde": [hinweis]}]}
    gewuenscht = {"befund_melden": False}
    monkeypatch.setattr(Verwaltung, "konfig", lambda _self, _kreis: gewuenscht)

    sammler.melden()
    assert persistent_notification._async_get_or_create_notifications(hass) == {}
    gewuenscht["befund_melden"] = True
    sammler.melden()
    meldungen = persistent_notification._async_get_or_create_notifications(hass)
    assert list(meldungen) == [f"heatnexus_befund_{HEIZKREIS}"]
    hinweis["status"] = "unauffaellig"
    sammler.melden()
    assert persistent_notification._async_get_or_create_notifications(hass) == {}


def purowin_zaehler(sammler, rest="140"):
    """Die Fixture-Anlage bekommt am Kessel einen PuroWIN-Restzähler für die Hauptreinigung."""
    daten = sammler.coordinator.data
    daten["devices"].append(
        {
            "type": "sensor",
            "id": "SN1-1-1-39-92-0",
            "device_id": "SN1-1-0",
            "prefix": KESSEL,
            "oid": f"{KESSEL}/39/92/0",
            "fct_type": 25,
            "device_name": "PuroWIN",
        }
    )
    daten["oids"][f"{KESSEL}/39/92/0"] = rest


async def test_pflege_wird_fortgeschrieben_und_erscheint(hass, anlage):
    """Ein Restwert im Takt landet im Archiv und als Abschnitt der Auswertung."""
    from datetime import date

    from custom_components.heatnexus.befund import pflegelauf

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_zaehler(sammler)
    pflegelauf.messen(sammler.coordinator, sammler.archiv, date(2026, 11, 20))
    assert sammler.archiv.pflege_eintrag(KESSEL, "hauptreinigung")["rest"] == 140.0
    assert any(a["art"] == "pflege" for a in sammler.stand()["abschnitte"])


class HoerenderCoordinator(Coordinator):
    """Wie `Coordinator`, ruft aber seine Zuhörer wie nach einem Abruf."""

    def __init__(self) -> None:
        """Ohne Zuhörer; der Sammler meldet sich beim Start an."""
        super().__init__()
        self.zuhoerer = []

    def async_add_listener(self, rueckruf):
        self.zuhoerer.append(rueckruf)
        return lambda: self.zuhoerer.remove(rueckruf)

    def abrufen(self) -> None:
        for rueckruf in list(self.zuhoerer):
            rueckruf()


async def test_quittierte_pflege_gilt_ohne_takt_sofort(hass):
    """Springt ein Restzähler nach oben, steht die Erledigung gleich im Stand, nicht erst im Takt."""
    from datetime import date

    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import pflegelauf

    koordinator = HoerenderCoordinator()
    verwaltung, eintrag = await _starten(hass, koordinator)
    try:
        sammler = next(iter(verwaltung.sammler.values()))
        purowin_zaehler(sammler, rest="3")
        pflegelauf.messen(koordinator, sammler.archiv, date(2026, 11, 20))
        koordinator.abrufen()
        assert "zuletzt" not in sammler.archiv.pflege_eintrag(KESSEL, "hauptreinigung")
        koordinator.data["oids"][f"{KESSEL}/39/92/0"] = "500"
        koordinator.abrufen()
        heute = dt_util.now().date().isoformat()
        assert sammler.archiv.pflege_eintrag(KESSEL, "hauptreinigung")["zuletzt"] == heute
        befund = sammler.befund("SN1-1-0", "pflege_hauptreinigung")
        assert befund["angaben"]["zuletzt"] == heute
    finally:
        await verwaltung.eintrag_stoppen(eintrag)
    assert koordinator.zuhoerer == []


def purowin_betriebsart(sammler, wert):
    """Dem Kessel die Betriebsart `2/59` geben; `9` ist die Kaminkehrerfunktion."""
    daten = sammler.coordinator.data
    daten["devices"].append(
        {
            "type": "enum_sensor",
            "id": "SN1-1-1-2-59-0",
            "device_id": "SN1-1-0",
            "prefix": KESSEL,
            "oid": f"{KESSEL}/2/59/0",
            "fct_type": 25,
            "device_name": "PuroWIN",
        }
    )
    daten["oids"][f"{KESSEL}/2/59/0"] = wert


async def test_kaminkehrer_wird_je_tag_einmal_vermerkt(hass, anlage):
    """Zwei Abrufe mit der Kaminkehrerfunktion am selben Tag ergeben einen Eintrag."""
    from datetime import date

    from custom_components.heatnexus.befund import pflegelauf

    sammler = next(iter(anlage[0].sammler.values()))
    purowin_betriebsart(sammler, "9")
    pflegelauf.messen(sammler.coordinator, sammler.archiv, date(2026, 11, 20))
    pflegelauf.messen(sammler.coordinator, sammler.archiv, date(2026, 11, 20))
    eintrag = sammler.archiv.pflege_eintrag(KESSEL, "kaminkehrer")
    assert eintrag["erledigt"] == [{"tag": "2026-11-20", "quelle": "sprung"}]
    # Ohne die Kaminkehrerfunktion kommt kein weiterer Tag dazu.
    sammler.coordinator.data["oids"][f"{KESSEL}/2/59/0"] = "2"
    pflegelauf.messen(sammler.coordinator, sammler.archiv, date(2026, 11, 21))
    assert sammler.archiv.pflege_eintrag(KESSEL, "kaminkehrer")["erledigt"] == [
        {"tag": "2026-11-20", "quelle": "sprung"}
    ]


async def test_pflege_entitaeten_gelten_nicht_als_verwaist(hass, anlage):
    from custom_components.heatnexus import verwaiste

    verwaltung, eintrag = anlage
    purowin_zaehler(next(iter(verwaltung.sammler.values())))
    domaenen = verwaiste.erwartete_domaenen(eintrag, eintrag.runtime_data["coordinators"])
    assert domaenen["SN1-1-0-befund-pflege-hauptreinigung"] == "sensor"
    assert domaenen["SN1-1-0-pflege-hauptreinigung-zuletzt"] == "date"


def logwin(sammler):
    """Die Fixture-Anlage bekommt einen LogWIN (Funktionstyp 10, Geräteklasse 2009)."""
    sammler.coordinator.data["devices"].append(
        {
            "type": "sensor",
            "id": "SN1-65-0-0-11-0",
            "device_id": "SN1-65-0",
            "prefix": "/1/65/0",
            "oid": "/1/65/0/0/11/0",
            "fct_type": 10,
            "device_name": "LogWIN",
        }
    )
    sammler.coordinator.client = SimpleNamespace(
        steuerung_kennung=lambda: "steuerung-SN1", geraeteklasse={"65": "2009"}
    )


async def test_logwin_taste_traegt_heute_ein(hass, anlage):
    """Am LogWIN entstehen Termin, Datum und Taste; die Taste trägt heute ein."""
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import pflege_entitaeten as pe

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    logwin(sammler)
    tasten, daten, termine = [], [], []
    pe.anmelden_taste(hass, eintrag, tasten.extend)
    pe.anmelden_datum(hass, eintrag, daten.extend)
    pe.anmelden_sensor(hass, eintrag, termine.extend)
    assert {t.unique_id for t in tasten} == {
        "SN1-65-0-pflege-asche-erledigt",
        "SN1-65-0-pflege-jahresreinigung-erledigt",
    }
    asche = next(t for t in tasten if "asche" in t.unique_id)
    asche.hass = hass
    await asche.async_press()
    datum = next(d for d in daten if d.unique_id == "SN1-65-0-pflege-asche-zuletzt")
    datum.hass = hass
    assert datum.native_value == dt_util.now().date()
    termin = next(s for s in termine if s.unique_id == "SN1-65-0-befund-pflege-asche")
    termin.hass = hass
    assert termin.native_value is not None


async def test_taste_datum_und_loeschdienst_fuehren_die_liste(hass, anlage):
    """Taste und Datum tragen mit ihrer Herkunft ein; ersetzen und löschen geht nur über die Dienste."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    from custom_components.heatnexus.befund import pflege_entitaeten as pe

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    logwin(sammler)
    tasten, daten = [], []
    pe.anmelden_taste(hass, eintrag, tasten.extend)
    pe.anmelden_datum(hass, eintrag, daten.extend)
    plattform = MockEntityPlatform(hass, domain="date", platform_name="heatnexus")
    plattform.config_entry = eintrag
    await plattform.async_add_entities(daten)
    pe.dienst_anmelden(plattform.async_register_entity_service)
    asche = next(t for t in tasten if "asche" in t.unique_id)
    asche.hass = hass
    datum = next(d for d in daten if d.unique_id == "SN1-65-0-pflege-asche-zuletzt")
    heute = dt_util.now().date()
    gestern = heute - timedelta(days=1)

    def liste():
        return sammler.archiv.pflege_eintrag("/1/65/0", "asche")["erledigt"]

    await datum.async_set_value(heute - timedelta(days=30))
    await asche.async_press()
    assert [e["quelle"] for e in liste()] == ["nachgetragen", "taste"]
    await datum.async_set_value(gestern)
    assert [e["tag"] for e in liste()][1:] == [str(gestern), str(heute)]
    assert datum.native_value == heute
    ziel = {"entity_id": datum.entity_id}
    aendern = "pflege_erledigung_aendern"
    tage = {"tag": str(heute), "neuer_tag": str(gestern)}
    await hass.services.async_call("heatnexus", aendern, tage, target=ziel, blocking=True)
    assert liste() == [
        {"tag": str(heute - timedelta(days=30)), "quelle": "nachgetragen"},
        {"tag": str(gestern), "quelle": "nachgetragen"},
    ]
    await hass.services.async_call(
        "heatnexus",
        "pflege_erledigung_loeschen",
        {"tag": str(gestern)},
        target={"entity_id": datum.entity_id},
        blocking=True,
    )
    assert [e["tag"] for e in liste()] == [str(heute - timedelta(days=30))]
    assert datum.native_value == heute - timedelta(days=30)
    # Ein Tag, der nicht in der Liste steht, ändert nichts.
    from homeassistant.exceptions import ServiceValidationError

    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(
            "heatnexus",
            "pflege_erledigung_loeschen",
            {"tag": str(heute - timedelta(days=3))},
            target={"entity_id": datum.entity_id},
            blocking=True,
        )
    assert fehler.value.translation_key == "erledigung_unbekannt"
    assert [e["tag"] for e in liste()] == [str(heute - timedelta(days=30))]
    # Ein Tag in der Zukunft wird abgelehnt, am Datum wie am Dienst.
    morgen = heute + timedelta(days=1)
    with pytest.raises(ServiceValidationError) as fehler:
        await datum.async_set_value(morgen)
    assert fehler.value.translation_key == "erledigung_zukunft"
    with pytest.raises(ServiceValidationError) as fehler:
        tage = {"tag": str(heute - timedelta(days=30)), "neuer_tag": str(morgen)}
        await hass.services.async_call("heatnexus", aendern, tage, target=ziel, blocking=True)
    assert fehler.value.translation_key == "erledigung_zukunft"
    assert [e["tag"] for e in liste()] == [str(heute - timedelta(days=30))]


async def test_das_datum_von_heute_wirkt_bei_laufzeit_wie_die_taste(hass, anlage, monkeypatch):
    """Ist die Taste abgeschaltet, trägt das Datum die Reinigung ein und der Rest beginnt neu."""
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import pflege_entitaeten as pe
    from custom_components.heatnexus.befund import quellenziele
    from custom_components.heatnexus.befund.pflegeziele import Ziel

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    ziel = Ziel("quelle:sub0", "Q1", quellenziele.REINIGUNG, 500.0)
    monkeypatch.setattr(pe.PflegeZuletzt, "_sammler", sammler)
    datum = pe.PflegeZuletzt(sammler.anlage_id, ziel)
    heute = dt_util.now().date()
    sammler.archiv.pflege_setzen("quelle:sub0", "reinigung", {"rest": 3.0, "zuletzt": str(heute)})
    await datum.async_set_value(heute)
    eintrag = sammler.archiv.pflege_eintrag("quelle:sub0", "reinigung")
    assert (eintrag["rest"], eintrag["zuletzt"]) == (500.0, str(heute))


async def test_der_rest_bis_zur_reinigung_steht_in_ganzen_stunden(hass, anlage, monkeypatch):
    """Gezählt wird auf den Takt genau; die Entität zeigt keine Nachkommastellen."""
    from custom_components.heatnexus.befund import pflege_entitaeten as pe
    from custom_components.heatnexus.befund import quellenziele
    from custom_components.heatnexus.befund.pflegeziele import Ziel

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    monkeypatch.setattr(pe.PflegeRest, "_sammler", sammler)
    zahl = pe.PflegeRest(
        sammler.anlage_id, Ziel("quelle:sub0", "Q1", quellenziele.REINIGUNG, 500.0)
    )
    sammler.archiv.pflege_setzen("quelle:sub0", "reinigung", {"rest": 165.583451})
    assert str(zahl.native_value) == "166"
    assert sammler.archiv.pflege_eintrag("quelle:sub0", "reinigung")["rest"] == 165.583451


@pytest.mark.parametrize("mit_voriger", [True, False])
async def test_eine_geloeschte_reinigung_nach_laufzeit_gibt_die_stunden_zurueck(
    hass, anlage, monkeypatch, mit_voriger
):
    """Die Taste aus Versehen: Mit dem Tag geht auch der Rest auf den Stand davor zurück."""
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import pflege, quellenziele
    from custom_components.heatnexus.befund import pflege_entitaeten as pe
    from custom_components.heatnexus.befund.pflegeziele import Ziel

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    ziel = Ziel("quelle:sub0", "Q1", quellenziele.REINIGUNG, 200.0)
    monkeypatch.setattr(pe.PflegeZuletzt, "_sammler", sammler)
    datum = pe.PflegeZuletzt(sammler.anlage_id, ziel)
    heute = dt_util.now().date()
    davor = heute - timedelta(days=20)
    stand = (
        pflege.laufzeit_erledigt({}, davor, 200.0)
        if mit_voriger
        else pflege.laufzeit_gesetzt({}, 200.0, davor, 200.0)
    )
    for tage in range(19, 0, -1):
        stand = pflege.laufzeit_abziehen(stand, 9.0, heute - timedelta(days=tage), 200.0)
    stand = pflege.laufzeit_erledigt(stand, heute, 200.0)
    sammler.archiv.pflege_setzen("quelle:sub0", "reinigung", stand)

    await datum.async_erledigung_loeschen(heute)
    eintrag = sammler.archiv.pflege_eintrag("quelle:sub0", "reinigung")
    assert eintrag["rest"] == 200.0 - 19 * 9.0
    assert eintrag.get("zuletzt") == (str(davor) if mit_voriger else None)


async def test_purowin_bekommt_keine_taste(hass, anlage):
    from custom_components.heatnexus.befund import pflege_entitaeten as pe

    verwaltung, eintrag = anlage
    purowin_zaehler(next(iter(verwaltung.sammler.values())))
    tasten = []
    pe.anmelden_taste(hass, eintrag, tasten.extend)
    assert tasten == []


def purowin_abgas(sammler, phase="8"):
    """Die Fixture-Anlage bekommt am Kessel Abgas, Phase und O2 einer PuroWIN."""
    daten = sammler.coordinator.data
    for gnmn in ("0/11", "0/42"):
        daten["devices"].append(
            {
                "type": "sensor",
                "id": f"SN1-1-1-{gnmn.replace('/', '-')}-0",
                "device_id": "SN1-1-0",
                "oid": f"{KESSEL}/{gnmn}/0",
                "fct_type": 25,
                "device_name": "PuroWIN",
            }
        )
    daten["oids"] |= {
        f"{KESSEL}/0/11/0": "120",
        f"{KESSEL}/0/7/0": "70",
        f"{KESSEL}/2/1/0": phase,
        f"{KESSEL}/0/42/0": "7",
    }


async def test_abgas_sammelt_im_ruhigen_betrieb(hass, anlage):
    """Nach 15 Minuten Modulation landet je Takt eine Messung in den Tagessummen."""
    from homeassistant.util import dt as dt_util

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    jetzt = dt_util.now().replace(minute=0, second=0, microsecond=0)
    for minute in range(0, 25, 5):
        await sammler.messen(jetzt + timedelta(minutes=minute))
    tage = sammler.archiv.abgas_tage(KESSEL)
    summe = next(iter(tage.values()))["50"]
    assert summe[1] == 2
    assert summe[0] == 100.0
    teil = next(a for a in sammler.stand()["abschnitte"] if a["art"] == "abgas")
    assert [b["art"] for b in teil["befunde"]] == ["abgas", "abgasverlust"]


async def test_abgas_sensoren_entstehen(hass, anlage):
    from custom_components.heatnexus.befund.entitaeten import anmelden

    verwaltung, eintrag = anlage
    purowin_abgas(next(iter(verwaltung.sammler.values())))
    angelegt = []
    anmelden(hass, eintrag, angelegt.extend)
    kennungen = {s.unique_id for s in angelegt}
    assert {"SN1-1-0-befund-abgas", "SN1-1-0-befund-abgasverlust"} <= kennungen


async def test_brennstoff_vorrat_lieferung_und_reichweite(hass, anlage):
    """Vorrat setzen, Lieferung mit Rest eintragen; die Reichweite folgt aus dem Verbrauch."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import brennstoff_entitaeten as be

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    heute = dt_util.now().date()
    sammler.archiv.tage_k[KESSEL] = {
        (heute - timedelta(days=i)).isoformat(): {"kwh": 120.0} for i in range(1, 14)
    }
    zahlen, sensoren = [], []
    be.anmelden_number(hass, eintrag, zahlen.extend)
    be.anmelden_sensor(hass, eintrag, sensoren.extend)
    assert {z.unique_id for z in zahlen} == {
        "SN1-1-0-brennstoffvorrat",
        "SN1-1-0-brennstoff-heizwert",
    }
    vorrat = next(z for z in zahlen if z.unique_id.endswith("vorrat"))
    vorrat.hass = hass
    await vorrat.async_set_native_value(10.0)
    assert vorrat.native_unit_of_measurement == "Srm"
    assert vorrat.native_value == 10.0
    reichweite = sensoren[0]
    reichweite.hass = hass
    assert reichweite.native_value == heute + timedelta(days=50)
    await vorrat.async_geliefert(menge=20.0, rest=5.0)
    assert vorrat.native_value == 25.0
    # Die Kennungen stehen am Sensor; ein eingetragener Bestand gehört nicht dazu.
    assert [e["id"] for e in reichweite.extra_state_attributes["lieferungen"]] == [2]
    assert reichweite.extra_state_attributes["fruehestens"] is None
    angaben = {"datum": "2026-12-21", "frueh": "2026-12-12", "spaet": "2027-01-03"}
    reichweite._befund = lambda: {"angaben": angaben}
    attribute = reichweite.extra_state_attributes
    assert (attribute["fruehestens"], attribute["spaetestens"]) == ("2026-12-12", "2027-01-03")


async def test_brennstoffenergie_zaehlt_ueber_einen_neustart_weiter(hass, anlage, monkeypatch):
    """Der wiederhergestellte Stand zählt weiter; Verbrauch aus der Zeit ohne Home Assistant kommt dazu."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import brennstoff_entitaeten as be

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    heute = dt_util.now().date()
    gestern = (heute - timedelta(days=1)).isoformat()
    sammler.archiv.tage_k[KESSEL] = {gestern: {"kwh": 0.0}}

    def zaehler():
        sensoren = []
        be.anmelden_sensor(hass, eintrag, sensoren.extend)
        sensor = next(s for s in sensoren if s.unique_id == "SN1-1-0-brennstoff-energie")
        sensor.hass = hass
        sensor.entity_id = "sensor.brennstoffenergie"
        monkeypatch.setattr(sensor, "async_write_ha_state", lambda: None)
        return sensor

    erster = zaehler()
    gespeichert = {"kwh": 500.0, "ab": gestern, "gebucht": {gestern: 0.0}}
    monkeypatch.setattr(erster, "async_get_last_extra_data", _antwort(None))
    await erster.async_added_to_hass()
    assert erster.native_value == 0.0

    zweiter = zaehler()
    monkeypatch.setattr(
        zweiter, "async_get_last_extra_data", _antwort(be.RestoredExtraData(gespeichert))
    )
    await zweiter.async_added_to_hass()
    assert zweiter.native_value == 500.0
    sammler.archiv.tage_k[KESSEL] = {gestern: {"kwh": 80.0}}
    sammler.aktualisieren()
    await hass.async_block_till_done()
    assert zweiter.native_value == pytest.approx(600.0, abs=1.0)
    assert zweiter.extra_restore_state_data.as_dict()["kwh"] == zweiter.native_value


async def test_brennstoffenergie_zaehlt_ohne_kesselwerte_mit_den_letzten(hass, anlage, monkeypatch):
    """Ohne Brennstoff gälte Hackgut mit 745 kWh, ohne Nennleistung ein Tag, den kein Kessel trägt."""
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import brennstoff_entitaeten as be

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    sammler.coordinator.data["oids"] |= {f"{KESSEL}/38/127/0": "2", f"{KESSEL}/39/61/0": "15"}
    heute = dt_util.now().date()
    vorgestern, gestern = ((heute - timedelta(days=n)).isoformat() for n in (2, 1))
    sammler.archiv.tage_k[KESSEL] = {vorgestern: {"kwh": 0.0, "bh": 100.0}}
    sensoren = []
    be.anmelden_sensor(hass, eintrag, sensoren.extend)
    sensor = next(s for s in sensoren if s.unique_id == "SN1-1-0-brennstoff-energie")
    sensor.hass = hass
    sensor._stand = {"kwh": 0.0, "ab": vorgestern, "gebucht": {}}
    sensor._buchen()
    gemerkt = sensor.extra_restore_state_data.as_dict()["kessel"]
    assert (gemerkt["/38/127/0"], gemerkt["/39/61/0"]) == (2.0, 15.0)

    sammler.coordinator.data["oids"] |= dict.fromkeys((f"{KESSEL}/38/127/0", f"{KESSEL}/39/61/0"))
    sammler.archiv.tage_k[KESSEL][gestern] = {"kwh": 400.0, "bh": 102.0}
    benutzt = []
    echt = be.brennstoff.energie_buchen
    monkeypatch.setattr(
        be.brennstoff,
        "energie_buchen",
        lambda stand, lager, *rest: benutzt.append(lager["art"]) or echt(stand, lager, *rest),
    )
    sensor._buchen()
    assert (benutzt, sensor.native_value) == (["pellets"], 0.0)


def _antwort(wert):
    async def geben():
        return wert

    return geben


def test_lieferung_speichert_nur_eigene_werte():
    """Werte der Anlage bleiben Vorgabe; nur eingetragene Werte stehen im Lager."""
    from datetime import date

    from custom_components.heatnexus.befund.archiv import Archiv
    from custom_components.heatnexus.befund.brennstofflauf import liefern

    archiv = Archiv()
    archiv.lager_setzen(KESSEL, {"fuellmenge": 55.0})
    vorgabe = {"art": "pellets", "weise": "waerme", "heizwert": 4800.0, "wirkungsgrad": 0.9}
    liefern(archiv, KESSEL, vorgabe | {"fuellmenge": 50.0}, 5.0, None, date(2026, 11, 20))
    lager = archiv.lager(KESSEL)
    assert lager["bestand"] == 5.0
    assert lager["fuellmenge"] == 55.0
    assert not {"art", "weise", "heizwert", "wirkungsgrad"} & set(lager)


@pytest.fixture
async def brennstoffzahlen(hass, anlage):
    """Vorrat und Heizwert auf einer Zahlenplattform von HeatNexus, der Dienst angemeldet."""
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    from custom_components.heatnexus.befund import brennstoff_entitaeten as be

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    zahlen = []
    be.anmelden_number(hass, eintrag, zahlen.extend)
    plattform = MockEntityPlatform(hass, domain="number", platform_name="heatnexus")
    plattform.config_entry = eintrag
    await plattform.async_add_entities(zahlen)
    be.dienst_anmelden(plattform.async_register_entity_service)
    vorrat = next(z for z in zahlen if z.unique_id.endswith("vorrat"))
    heizwert = next(z for z in zahlen if z.unique_id.endswith("heizwert"))
    return sammler, vorrat, heizwert


async def _liefern(hass, ziel: str, **daten) -> None:
    await hass.services.async_call(
        "heatnexus", "brennstoff_geliefert", daten, target={"entity_id": ziel}, blocking=True
    )


async def test_nur_der_vorrat_traegt_das_merkmal_lieferung(hass, brennstoffzahlen):
    from custom_components.heatnexus.befund.brennstoff_entitaeten import VorratMerkmal

    _, vorrat, heizwert = brennstoffzahlen
    assert vorrat.supported_features & VorratMerkmal.LIEFERUNG
    assert not (heizwert.supported_features or 0) & VorratMerkmal.LIEFERUNG
    assert hass.states.get(vorrat.entity_id).attributes["supported_features"] == 1


async def test_dienst_traegt_die_lieferung_in_den_vorrat_ein(hass, brennstoffzahlen):
    sammler, vorrat, _ = brennstoffzahlen
    await _liefern(hass, vorrat.entity_id, menge=20.0, rest=5.0)
    assert sammler.archiv.lager(KESSEL)["bestand"] == 25.0


async def test_dienst_merkt_die_anzahl_der_saecke(hass, brennstoffzahlen):
    sammler, vorrat, _ = brennstoffzahlen
    await _liefern(hass, vorrat.entity_id, menge=0.99, saecke=66)
    assert sammler.archiv.lager(KESSEL)["lieferungen"][-1]["saecke"] == 66


async def test_dienst_merkt_preis_und_notiz(hass, brennstoffzahlen):
    sammler, vorrat, _ = brennstoffzahlen
    await _liefern(hass, vorrat.entity_id, menge=3.0, preis=960.0, notiz="Firma A")
    lieferung = sammler.archiv.lager(KESSEL)["lieferungen"][-1]
    assert (lieferung["preis"], lieferung["notiz"]) == (960.0, "Firma A")


async def test_lieferung_aendern_und_loeschen_per_dienst(hass, brennstoffzahlen):
    """Bearbeiten ändert nur die genannte Lieferung; Löschen der letzten nimmt ihre Menge zurück."""
    sammler, vorrat, _ = brennstoffzahlen
    await _liefern(hass, vorrat.entity_id, menge=3.0, rest=0.0)
    await _liefern(hass, vorrat.entity_id, menge=4.0)
    ziel = {"entity_id": vorrat.entity_id}
    await hass.services.async_call(
        "heatnexus",
        "brennstoff_lieferung_aendern",
        {"lieferung": 1, "preis": 900.0},
        target=ziel,
        blocking=True,
    )
    lager = sammler.archiv.lager(KESSEL)
    assert lager["lieferungen"][0]["preis"] == 900.0
    bestand = lager["bestand"]
    await hass.services.async_call(
        "heatnexus", "brennstoff_lieferung_loeschen", {"lieferung": 2}, target=ziel, blocking=True
    )
    lager = sammler.archiv.lager(KESSEL)
    assert len(lager["lieferungen"]) == 1
    assert lager["bestand"] == pytest.approx(bestand - 4.0)


async def test_verbrauch_anpassen_per_dienst(hass, brennstoffzahlen):
    """Der Dienst setzt nur die Rechnung; außerhalb der Grenzen und bei gezählten Säcken lehnt er ab."""
    from homeassistant.exceptions import ServiceValidationError
    import voluptuous as vol

    sammler, vorrat, _ = brennstoffzahlen
    await _liefern(hass, vorrat.entity_id, menge=3.0)

    async def anpassen(prozent):
        await hass.services.async_call(
            "heatnexus",
            "brennstoff_verbrauch_anpassen",
            {"prozent": prozent},
            target={"entity_id": vorrat.entity_id},
            blocking=True,
        )

    await anpassen(12)
    assert sammler.archiv.lager(KESSEL)["korrekturen"] == [1.12]
    assert sammler.archiv.lager(KESSEL)["bestand"] == pytest.approx(3.0)
    with pytest.raises(vol.Invalid):
        await anpassen(101)
    sammler.archiv.lager_setzen(KESSEL, sammler.archiv.lager(KESSEL) | {"von_hand": True})
    with pytest.raises(ServiceValidationError):
        await anpassen(5)
    assert sammler.archiv.lager(KESSEL)["korrekturen"] == [1.12]


async def test_lieferung_per_dienst_nur_fuer_echte_lieferungen(hass, brennstoffzahlen):
    """Eine unbekannte Kennung und ein eingetragener Bestand werden mit Meldung abgewiesen."""
    from homeassistant.exceptions import ServiceValidationError

    sammler, vorrat, _ = brennstoffzahlen
    await _liefern(hass, vorrat.entity_id, menge=3.0, preis=900.0)
    await vorrat.async_set_native_value(2.0)
    ziel = {"entity_id": vorrat.entity_id}
    for kennung in (2, 7):
        with pytest.raises(ServiceValidationError) as fehler:
            await hass.services.async_call(
                "heatnexus",
                "brennstoff_lieferung_loeschen",
                {"lieferung": kennung},
                target=ziel,
                blocking=True,
            )
        assert fehler.value.translation_key == "lieferung_unbekannt"
    await hass.services.async_call(
        "heatnexus",
        "brennstoff_lieferung_aendern",
        {"lieferung": 1, "preis": None},
        target=ziel,
        blocking=True,
    )
    assert "preis" not in sammler.archiv.lager(KESSEL)["lieferungen"][0]


async def test_lieferdatum_per_dienst_waehlbar_aber_nicht_in_der_zukunft(hass, brennstoffzahlen):
    from datetime import timedelta

    from homeassistant.exceptions import ServiceValidationError
    from homeassistant.util import dt as dt_util

    sammler, vorrat, _ = brennstoffzahlen
    heute = dt_util.now().date()
    await _liefern(hass, vorrat.entity_id, menge=3.0, tag=str(heute - timedelta(days=3)))
    assert sammler.archiv.lager(KESSEL)["lieferungen"][-1]["tag"] == str(heute - timedelta(days=3))
    await hass.services.async_call(
        "heatnexus",
        "brennstoff_lieferung_aendern",
        {"lieferung": 1, "tag": str(heute - timedelta(days=5))},
        target={"entity_id": vorrat.entity_id},
        blocking=True,
    )
    assert sammler.archiv.lager(KESSEL)["lieferungen"][-1]["tag"] == str(heute - timedelta(days=5))
    with pytest.raises(ServiceValidationError) as fehler:
        await _liefern(hass, vorrat.entity_id, menge=1.0, tag=str(heute + timedelta(days=1)))
    assert fehler.value.translation_key == "lieferdatum_zukunft"


async def test_ein_rest_gilt_nur_fuer_eine_lieferung_von_heute(hass, brennstoffzahlen):
    """Ein Rest ist ein Stand von heute; mit älterem Liefertag verfälschte er Vorrat und Korrektur."""
    from datetime import timedelta

    from homeassistant.exceptions import ServiceValidationError
    from homeassistant.util import dt as dt_util

    sammler, vorrat, _ = brennstoffzahlen
    gestern = str(dt_util.now().date() - timedelta(days=1))
    with pytest.raises(ServiceValidationError) as fehler:
        await _liefern(hass, vorrat.entity_id, menge=5.0, rest=1.0, tag=gestern)
    assert fehler.value.translation_key == "rest_nur_heute"
    assert sammler.archiv.lager(KESSEL) == {}
    await _liefern(hass, vorrat.entity_id, menge=5.0, rest=1.0)
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(
            "heatnexus",
            "brennstoff_lieferung_aendern",
            {"lieferung": 1, "tag": gestern},
            target={"entity_id": vorrat.entity_id},
            blocking=True,
        )
    assert fehler.value.translation_key == "rest_nur_heute"


@pytest.mark.parametrize(
    "daten",
    [
        {"menge": float("inf")},
        {"menge": "nan"},
        {"menge": 1.0, "rest": float("inf")},
        {"menge": 1.0, "preis": float("inf")},
        {"menge": 100000.5},
    ],
)
async def test_dienst_lehnt_unsinnige_zahlen_ab(hass, brennstoffzahlen, daten):
    """Unendlich, keine Zahl, über dem Eingabefeld oder ein halber Sack: nichts wird eingetragen."""
    import voluptuous as vol

    sammler, vorrat, _ = brennstoffzahlen
    with pytest.raises(vol.Invalid):
        await _liefern(hass, vorrat.entity_id, **daten)
    assert sammler.archiv.lager(KESSEL) == {}


@pytest.mark.parametrize(
    ("dienst", "daten", "schluessel"),
    [
        ("brennstoff_geliefert", {"menge": 1.0, "saecke": 2.5}, "saecke_keine_ganze_zahl"),
        ("brennstoff_geliefert", {"menge": 1.0, "saecke": float("inf")}, "saecke_keine_ganze_zahl"),
        ("brennstoff_lieferung_aendern", {"lieferung": float("inf")}, "lieferung_unbekannt"),
        ("brennstoff_lieferung_loeschen", {"lieferung": float("inf")}, "lieferung_unbekannt"),
        ("brennstoff_lieferung_loeschen", {"lieferung": 1.5}, "lieferung_unbekannt"),
    ],
)
async def test_gezaehlte_werte_ohne_ganze_zahl_als_uebersetzter_fehler(
    hass, brennstoffzahlen, dienst, daten, schluessel
):
    """Ein halber Sack oder eine unendliche Kennung: Hinweis in der Sprache des Nutzers, nichts geändert."""
    from homeassistant.exceptions import ServiceValidationError

    sammler, vorrat, _ = brennstoffzahlen
    await _liefern(hass, vorrat.entity_id, menge=3.0, rest=0.0)
    vorher = sammler.archiv.lager(KESSEL)
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(
            "heatnexus", dienst, daten, target={"entity_id": vorrat.entity_id}, blocking=True
        )
    assert fehler.value.translation_key == schluessel
    assert sammler.archiv.lager(KESSEL) == vorher


@pytest.mark.parametrize("daten", [{"menge": float("inf")}, {"preis": float("inf")}])
async def test_lieferung_aendern_lehnt_unendlich_ab(hass, brennstoffzahlen, daten):
    import voluptuous as vol

    sammler, vorrat, _ = brennstoffzahlen
    await _liefern(hass, vorrat.entity_id, menge=3.0, rest=0.0)
    lieferung = sammler.archiv.lager(KESSEL)["lieferungen"][-1]
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            "heatnexus",
            "brennstoff_lieferung_aendern",
            {"lieferung": lieferung["id"], **daten},
            target={"entity_id": vorrat.entity_id},
            blocking=True,
        )
    assert sammler.archiv.lager(KESSEL)["lieferungen"][-1] == lieferung


async def test_dienst_lehnt_eine_andere_zahl_ab(hass, brennstoffzahlen):
    """Eine ausdrücklich genannte Zahl ohne Merkmal bricht ab, ohne etwas einzutragen."""
    from homeassistant.exceptions import ServiceNotSupported

    sammler, _, heizwert = brennstoffzahlen
    with pytest.raises(ServiceNotSupported):
        await _liefern(hass, heizwert.entity_id, menge=5.0)
    assert sammler.archiv.lager(KESSEL) == {}


async def test_dienst_an_alle_trifft_nur_den_vorrat(hass, brennstoffzahlen):
    """Ein breites Ziel überspringt Zahlen ohne Merkmal, statt abzubrechen."""
    sammler, _, _ = brennstoffzahlen
    await _liefern(hass, "all", menge=10.0, rest=0.0)
    assert sammler.archiv.lager(KESSEL)["bestand"] == 10.0


async def test_gezaehlter_bestand_korrigiert_die_rechnung(hass, anlage):
    """Ein gezählter Stand wirkt wie eine Befüllung ohne Menge: Der Rest lernt die Korrektur."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import brennstoff_entitaeten as be

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    heute = dt_util.now().date()
    sammler.archiv.tage_k[KESSEL] = {
        (heute - timedelta(days=i)).isoformat(): {"kwh": 120.0} for i in range(1, 15)
    }
    seit = (heute - timedelta(days=14)).isoformat()
    sammler.archiv.lager_setzen(KESSEL, {"bestand": 20.0, "seit": seit})
    zahlen = []
    be.anmelden_number(hass, eintrag, zahlen.extend)
    vorrat = next(z for z in zahlen if z.unique_id.endswith("vorrat"))
    vorrat.hass = hass

    await vorrat.async_set_native_value(16.0)

    lager = sammler.archiv.lager(KESSEL)
    assert lager["bestand"] == 16.0
    assert lager["seit"] == heute.isoformat()
    assert lager["korrekturen"] == [pytest.approx(1.528, abs=0.01)]


WARNLEVEL = f"{KESSEL}/43/77/0"
BEFUELLGRAD = f"{KESSEL}/43/78/0"


class _Lagerclient:
    """Schreibt und liest das Warnlevel; `gelesen` ersetzt den Wert, den die Anlage meldet."""

    def __init__(self, gelesen: str | None = None, fehler: Exception | None = None) -> None:
        self.geschrieben: list[tuple[str, str]] = []
        self.gelesen = gelesen
        self.fehler = fehler

    def steuerung_kennung(self) -> str:
        return "steuerung-SN1"

    async def update(self, oid: str, wert: str) -> None:
        if self.fehler:
            raise self.fehler
        self.geschrieben.append((oid, wert))

    async def nachlesen(self, oid: str) -> str | None:
        if self.gelesen is not None:
            return self.gelesen
        return self.geschrieben[-1][1] if self.geschrieben else None


def biowin_lager(sammler, client: _Lagerclient, warnlevel: str | None = "1.7") -> None:
    """Die Fixture-Anlage wird zur BioWIN; mit `warnlevel` führt sie das Warnlevel Lagerraum."""
    koordinator = sammler.coordinator
    koordinator.client = client
    koordinator.nachgefasst = []
    koordinator.nachfassen = lambda oids, **_: koordinator.nachgefasst.extend(oids)
    koordinator.async_update_listeners = lambda: None
    daten = koordinator.data
    daten["devices"].append(
        {
            "type": "sensor",
            "id": "SN1-1-1-0-11-0",
            "device_id": "SN1-1-0",
            "oid": f"{KESSEL}/0/11/0",
            "fct_type": 9,
            "device_name": "BioWIN",
        }
    )
    daten["oids"][f"{KESSEL}/0/11/0"] = "120"
    if warnlevel is None:
        return
    daten["devices"].append(
        {
            "type": "number",
            "id": "SN1-1-1-43-77-0",
            "device_id": "SN1-1-0",
            "oid": WARNLEVEL,
            "fct_type": 9,
        }
    )
    daten["oids"] |= {WARNLEVEL: warnlevel, BEFUELLGRAD: "12"}


async def _biowin_vorrat(hass, anlage, client: _Lagerclient, warnlevel: str | None = "1.7"):
    from custom_components.heatnexus.befund import brennstoff_entitaeten as be

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    biowin_lager(sammler, client, warnlevel)
    zahlen = []
    be.anmelden_number(hass, eintrag, zahlen.extend)
    vorrat = next(z for z in zahlen if z.unique_id.endswith("vorrat"))
    vorrat.hass = hass
    return sammler, vorrat


async def test_lieferung_setzt_das_warnlevel_lagerraum(hass, anlage):
    """Rest und Lieferung gehen als Warnlevel an die Steuerung."""
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client)

    await vorrat.async_geliefert(menge=5.5, rest=1.2)

    assert client.geschrieben == [(WARNLEVEL, "6.7")]
    assert sammler.coordinator.data["oids"][WARNLEVEL] == "6.7"
    # Den Befüllgrad liest die Schreibfolge des Koordinators als Folgewert, nicht der Befund.
    assert BEFUELLGRAD not in sammler.coordinator.nachgefasst


async def test_ein_fehler_beim_anzeigen_wird_protokolliert(hass, anlage, caplog):
    """Das Warnlevel steht an der Steuerung; ein Fehler der Anzeige bricht den Dienst nicht ab."""
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client)

    def scheitert():
        raise RuntimeError("Anzeige kaputt")

    sammler.coordinator.async_update_listeners = scheitert

    await vorrat.async_geliefert(menge=5.5, rest=1.2)

    assert sammler.coordinator.data["oids"][WARNLEVEL] == "6.7"
    assert "Anzeige kaputt" in caplog.text


async def test_ohne_rest_gilt_der_gerechnete_vorrat(hass, anlage):
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client)
    sammler.archiv.lager_setzen(KESSEL, {"bestand": 2.04, "seit": "2026-11-30"})

    await vorrat.async_geliefert(menge=3.0)

    assert client.geschrieben == [(WARNLEVEL, "5.0")]


async def test_ueber_30_t_wird_das_warnlevel_begrenzt(hass, anlage):
    client = _Lagerclient()
    _, vorrat = await _biowin_vorrat(hass, anlage, client)

    await vorrat.async_geliefert(menge=28.0, rest=4.0)

    assert client.geschrieben == [(WARNLEVEL, "30.0")]
    assert vorrat.native_value == 32.0


async def test_ohne_warnlevel_an_der_anlage_wird_nichts_geschrieben(hass, anlage):
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client, warnlevel=None)

    await vorrat.async_geliefert(menge=5.0, rest=1.0)

    assert client.geschrieben == []
    assert sammler.archiv.lager(KESSEL)["bestand"] == 6.0


async def test_gezaehlter_vorrat_schreibt_kein_warnlevel(hass, anlage):
    """Nur eine Befüllung setzt den Befüllgrad zurück; ein gezählter Stand ist keine."""
    client = _Lagerclient()
    _, vorrat = await _biowin_vorrat(hass, anlage, client)

    await vorrat.async_set_native_value(3.0)

    assert client.geschrieben == []


@pytest.mark.parametrize(
    "client",
    [
        _Lagerclient(gelesen="1.7"),
        _Lagerclient(gelesen=None, fehler=RuntimeError("abgelehnt")),
    ],
    ids=["anlage_meldet_alten_wert", "schreiben_scheitert"],
)
async def test_schreibfehler_wird_gemeldet_und_der_vorrat_bleibt(hass, anlage, monkeypatch, client):
    from homeassistant.exceptions import HomeAssistantError

    from custom_components.heatnexus.befund import lagerraum
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    monkeypatch.setattr(lagerraum, "NACHLESE_PAUSE_S", 0)
    if client.fehler:
        client.fehler = WindhagerWriteError("abgelehnt")
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client)

    with pytest.raises(HomeAssistantError) as fehler:
        await vorrat.async_geliefert(menge=5.0, rest=1.0)

    assert fehler.value.translation_key == "warnlevel_nicht_geschrieben"
    assert fehler.value.translation_placeholders == {"wert": "6.0"}
    assert sammler.archiv.lager(KESSEL)["bestand"] == 6.0


async def test_loeschen_setzt_das_warnlevel_auf_den_vorrat_davor(hass, anlage):
    """6,7 t, Lieferung 2 t, gelöscht: Das Warnlevel folgt dem Vorrat zurück auf 6,7 t."""
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client)
    await vorrat.async_set_native_value(6.7)
    await vorrat.async_geliefert(menge=2.0)
    kennung = sammler.archiv.lager(KESSEL)["lieferung_zaehler"]

    await vorrat.async_lieferung_loeschen(kennung)

    assert client.geschrieben == [(WARNLEVEL, "8.7"), (WARNLEVEL, "6.7")]
    assert vorrat.native_value == 6.7


async def test_eine_neue_menge_setzt_das_warnlevel_neu(hass, anlage):
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client)
    await vorrat.async_geliefert(menge=5.5, rest=1.2)
    kennung = sammler.archiv.lager(KESSEL)["lieferung_zaehler"]

    await vorrat.async_lieferung_aendern(kennung, menge=3.5)

    assert client.geschrieben == [(WARNLEVEL, "6.7"), (WARNLEVEL, "4.7")]


async def test_ohne_neuen_vorrat_bleibt_das_warnlevel(hass, anlage):
    """Preis allein oder eine Lieferung hinter einem späteren Rest ändern den Vorrat nicht."""
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client)
    await vorrat.async_geliefert(menge=5.0, rest=1.0)
    erste = sammler.archiv.lager(KESSEL)["lieferung_zaehler"]
    await vorrat.async_geliefert(menge=2.0, rest=4.0)
    client.geschrieben.clear()

    await vorrat.async_lieferung_aendern(erste, preis=900.0)
    await vorrat.async_lieferung_aendern(erste, menge=3.0)
    await vorrat.async_lieferung_loeschen(erste)

    assert client.geschrieben == []
    assert vorrat.native_value == 6.0


async def test_eine_aeltere_lieferung_setzt_das_warnlevel_nicht(hass, anlage):
    """Das Warnlevel gilt der letzten Befüllung; es setzt den Befüllgrad Lagerraum auf 100 %."""
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client)
    await vorrat.async_geliefert(menge=5.0, rest=1.0)
    erste = sammler.archiv.lager(KESSEL)["lieferung_zaehler"]
    await vorrat.async_geliefert(menge=2.0)
    client.geschrieben.clear()

    await vorrat.async_lieferung_aendern(erste, menge=3.0)
    await vorrat.async_lieferung_loeschen(erste)

    assert client.geschrieben == []
    assert vorrat.native_value == 3.0


async def test_ohne_vorrat_nach_dem_loeschen_bleibt_das_warnlevel(hass, anlage):
    """Die einzige Lieferung ohne Rest gelöscht: Der Vorrat ist unbekannt, das Warnlevel bleibt."""
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client)
    await vorrat.async_geliefert(menge=2.0)
    kennung = sammler.archiv.lager(KESSEL)["lieferung_zaehler"]
    client.geschrieben.clear()

    await vorrat.async_lieferung_loeschen(kennung)

    assert client.geschrieben == []


async def test_korrektur_ohne_warnlevel_an_der_anlage_schreibt_nichts(hass, anlage):
    client = _Lagerclient()
    sammler, vorrat = await _biowin_vorrat(hass, anlage, client, warnlevel=None)
    await vorrat.async_geliefert(menge=5.0, rest=1.0)
    kennung = sammler.archiv.lager(KESSEL)["lieferung_zaehler"]

    await vorrat.async_lieferung_aendern(kennung, menge=3.0)
    await vorrat.async_lieferung_loeschen(kennung)

    assert client.geschrieben == []


def test_vorgabe_nennt_den_lagerraum_nur_mit_warnlevel(hass):
    from custom_components.heatnexus.befund.abgasziele import AbgasZiel
    from custom_components.heatnexus.befund.brennstofflauf import vorgabe

    koordinator = Coordinator()
    biowin_lager(SimpleNamespace(coordinator=koordinator), _Lagerclient())
    ziel = AbgasZiel(KESSEL, "SN1-1-0", 9, False, "hauptreinigung")
    assert vorgabe(koordinator, ziel)["lagerraum"] == {"hoechst": 30.0}

    ohne = Coordinator()
    biowin_lager(SimpleNamespace(coordinator=ohne), _Lagerclient(), warnlevel=None)
    assert "lagerraum" not in vorgabe(ohne, ziel)


def test_befund_traegt_den_lagerraum_in_die_angaben():
    from datetime import date

    from custom_components.heatnexus.befund import brennstoff

    lager = {"art": "pellets", "lagerraum": {"hoechst": 30.0}}
    assert brennstoff.befund(lager, {}, date(2026, 12, 1)).angaben["lagerraum"] == {"hoechst": 30.0}
    lager |= {"bestand": 3.0, "seit": "2026-12-01"}
    angaben = brennstoff.befund(lager, {}, date(2026, 12, 1)).angaben
    assert angaben["lagerraum"] == {"hoechst": 30.0, "gebucht": 3.0, "verbraucht": 0.0}


async def test_karten_tragen_ihre_eingabe(hass, anlage):
    """Pflege, Abgas und Wärmepumpe zeigen auf ihr Datum, der Brennstoff auf den Vorrat."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.befund.websocket import _eingabe
    from custom_components.heatnexus.const import DOMAIN

    register = er.async_get(hass)
    for domaene, kennung in (
        ("number", "G1-brennstoffvorrat"),
        ("date", "G1-pflege-hauptreinigung-zuletzt"),
        ("date", "G2-pflege-jahresreinigung-zuletzt"),
        ("date", "G3-verdampfer-zuletzt"),
    ):
        register.async_get_or_create(domaene, DOMAIN, kennung)
    eid = lambda d, k: register.async_get_entity_id(d, DOMAIN, k)  # noqa: E731

    assert _eingabe(register, "G1", "brennstoff") == {
        "art": "vorrat",
        "entity": eid("number", "G1-brennstoffvorrat"),
    }
    assert _eingabe(register, "G1", "pflege_hauptreinigung")["pflege"] == "hauptreinigung"
    assert _eingabe(register, "G1", "abgas")["entity"] == eid(
        "date", "G1-pflege-hauptreinigung-zuletzt"
    )
    assert _eingabe(register, "G2", "abgas")["pflege"] == "jahresreinigung"
    assert _eingabe(register, "G3", "arbeitszahl")["entity"] == eid("date", "G3-verdampfer-zuletzt")
    assert _eingabe(register, "G1", "abgasverlust") is None
    assert _eingabe(register, "G9", "pflege_wartung") is None


async def test_die_reinigung_nach_laufzeit_traegt_rest_und_erledigt(hass, anlage):
    """Nur eine Pflege mit eigener Restzahl bekommt die Felder zum Setzen und Zurücksetzen."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.befund.websocket import _eingabe
    from custom_components.heatnexus.const import DOMAIN

    register = er.async_get(hass)
    for domaene, kennung in (
        ("date", "Q1-pflege-reinigung-zuletzt"),
        ("number", "Q1-pflege-reinigung-rest"),
        ("button", "Q1-pflege-reinigung-erledigt"),
        ("date", "G1-pflege-reinigung-zuletzt"),
    ):
        register.async_get_or_create(domaene, DOMAIN, kennung)
    eid = lambda d, k: register.async_get_entity_id(d, DOMAIN, k)  # noqa: E731

    quelle = _eingabe(register, "Q1", "pflege_reinigung")
    assert quelle["rest"] == eid("number", "Q1-pflege-reinigung-rest")
    assert quelle["erledigt"] == eid("button", "Q1-pflege-reinigung-erledigt")
    assert "rest" not in _eingabe(register, "G1", "pflege_reinigung")
    # Der Druck auf eine abgeschaltete Taste ginge verloren; die Karte nimmt dann das Datum.
    register.async_update_entity(quelle["erledigt"], disabled_by=er.RegistryEntryDisabler.USER)
    assert _eingabe(register, "Q1", "pflege_reinigung")["erledigt"] is None


async def test_nur_belegte_pflegen_setzen_den_zaehler_am_kessel_zurueck(hass, anlage):
    """Asche entleeren nimmt die Taste der Reinigung; die Wartung hat keine, eine abgeschaltete zählt nicht."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.befund.websocket import _eingabe
    from custom_components.heatnexus.const import DOMAIN

    register = er.async_get(hass)
    for art in ("reinigung", "hauptreinigung", "wartung", "asche"):
        register.async_get_or_create("date", DOMAIN, f"G1-pflege-{art}-zuletzt")
    assert "zuruecksetzen" not in _eingabe(register, "G1", "pflege_reinigung")
    tasten = {
        zusatz: register.async_get_or_create("button", DOMAIN, f"G1-39-94-0-{zusatz}").entity_id
        for zusatz in ("reinigung", "hauptreinigung", "wartung", "hauptreinigung_asche")
    }
    for art in ("reinigung", "hauptreinigung"):
        assert _eingabe(register, "G1", f"pflege_{art}")["zuruecksetzen"] == tasten[art]
    assert _eingabe(register, "G1", "pflege_asche")["zuruecksetzen"] == tasten["reinigung"]
    assert "zuruecksetzen" not in _eingabe(register, "G1", "pflege_wartung")
    # Mit Aschetonne lässt die Taste der Reinigung den Zähler der Asche stehen.
    register.async_get_or_create("switch", DOMAIN, "G1-39-57-0")
    assert "zuruecksetzen" not in _eingabe(register, "G1", "pflege_asche")
    assert _eingabe(register, "G1", "pflege_reinigung")["zuruecksetzen"] == tasten["reinigung"]
    register.async_update_entity(
        tasten["reinigung"], disabled_by=er.RegistryEntryDisabler.INTEGRATION
    )
    assert "zuruecksetzen" not in _eingabe(register, "G1", "pflege_reinigung")
    # Ältere BioWIN bestätigen über `14/74` Reinigung bestätigen; die Hauptreinigung kennen sie dort nicht.
    auswahl = register.async_get_or_create("select", DOMAIN, "G1-14-74-0").entity_id
    assert _eingabe(register, "G1", "pflege_reinigung")["zuruecksetzen"] == auswahl
    assert _eingabe(register, "G1", "pflege_hauptreinigung")["zuruecksetzen"] != auswahl
    # Am Abgas hängt dasselbe Datum, aber keine Pflege zum Abhaken.
    assert "zuruecksetzen" not in _eingabe(register, "G1", "abgas")


async def test_der_brennstoff_einer_quelle_zeigt_auf_ihren_vorrat(hass, anlage, monkeypatch):
    """Eine Wärmequelle steht in keiner Geräteliste der Steuerung; ihre Kennung ist das Gerät."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.befund import quellenziele
    from custom_components.heatnexus.befund.websocket import _entitaeten_einsetzen
    from custom_components.heatnexus.const import DOMAIN

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    kennung = "SN1-waermequelle-q1"
    ziel = quellenziele.QuellenZiel("quelle:x", kennung, "FireWIN", "x", (15.0,))
    monkeypatch.setattr(quellenziele, "quellen", lambda _koordinator: [ziel])
    register = er.async_get(hass)
    vorrat = register.async_get_or_create("number", DOMAIN, f"{kennung}-brennstoffvorrat")
    stand = {
        "abschnitte": [
            {
                "art": "brennstoff",
                "kennung": kennung,
                "titel": "FireWIN",
                "befunde": [{"art": "brennstoff"}],
            }
        ]
    }

    _entitaeten_einsetzen(hass, sammler, stand)

    assert stand["abschnitte"][0]["befunde"][0]["eingabe"] == {
        "art": "vorrat",
        "entity": vorrat.entity_id,
    }


@pytest.mark.parametrize("nur_lesend", [False, True])
async def test_hinter_der_bridge_fehlt_das_zuruecksetzen_am_kessel(
    hass, anlage, monkeypatch, nur_lesend
):
    """Das Datum der Pflege bleibt, denn es steht in Home Assistant."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.befund.websocket import _entitaeten_einsetzen
    from custom_components.heatnexus.const import DOMAIN

    sammler = next(iter(anlage[0].sammler.values()))
    monkeypatch.setattr(sammler.coordinator.client, "nur_lesend", nur_lesend, raising=False)
    register = er.async_get(hass)
    register.async_get_or_create("date", DOMAIN, "G1-pflege-reinigung-zuletzt")
    register.async_get_or_create("button", DOMAIN, "G1-39-94-0-reinigung")
    befund = {"art": "pflege_reinigung"}
    abschnitt = {"art": "pflege", "kennung": "G1", "titel": "Kessel", "befunde": [befund]}

    _entitaeten_einsetzen(hass, sammler, {"abschnitte": [abschnitt]})

    assert befund["eingabe"]["art"] == "datum"
    assert ("zuruecksetzen" in befund["eingabe"]) is not nur_lesend


async def test_brennstoff_entitaeten_gelten_nicht_als_verwaist(hass, anlage):
    from custom_components.heatnexus import verwaiste

    verwaltung, eintrag = anlage
    purowin_abgas(next(iter(verwaltung.sammler.values())))
    domaenen = verwaiste.erwartete_domaenen(eintrag, eintrag.runtime_data["coordinators"])
    assert domaenen["SN1-1-0-brennstoffvorrat"] == "number"
    assert domaenen["SN1-1-0-befund-brennstoff"] == "sensor"


AEROWIN = "/1/60/1"


def aerowin(sammler, phase="4"):
    """Die Fixture-Anlage bekommt eine AeroWIN (fctType 7) mit Tageszählern und Temperaturen.

    Die Außentemperatur `52/12` liegt nur auf der Serviceebene und hat deshalb keine Entität.
    """
    daten = sammler.coordinator.data
    for gnmn in ("52/15", "52/60", "52/87", "52/51", "52/62", "50/26", "50/6"):
        daten["devices"].append(
            {
                "type": "sensor",
                "id": f"SN1-60-1-{gnmn.replace('/', '-')}-0",
                "device_id": "SN1-60-1",
                "oid": f"{AEROWIN}/{gnmn}/0",
                "fct_type": 7,
                "device_name": "AeroWIN",
            }
        )
    daten["oids"] |= {
        f"{AEROWIN}/52/12/0": "2.0",
        f"{AEROWIN}/52/15/0": "35.0",
        f"{AEROWIN}/52/60/0": "40.0",
        f"{AEROWIN}/52/87/0": "4.0",
        f"{AEROWIN}/52/51/0": "6.0",
        f"{AEROWIN}/52/62/0": "0.5",
        f"{AEROWIN}/50/26/0": "60",
        f"{AEROWIN}/50/6/0": phase,
    }


async def test_waermepumpe_sammelt_im_heizbetrieb(hass, anlage):
    """Im Heizbetrieb landen Temperaturen und Tageszähler im Archiv, der Abschnitt erscheint."""
    from homeassistant.util import dt as dt_util

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    aerowin(sammler)
    jetzt = dt_util.now().replace(hour=12, minute=0, second=0, microsecond=0)
    for minute in range(0, 15, 5):
        await sammler.messen(jetzt + timedelta(minutes=minute))
    tag = sammler.archiv.wp_tage(AEROWIN)[jetzt.date().isoformat()]
    assert tag["n"] == 3
    assert tag["luft"] == 6.0
    assert tag["vl"] == 105.0
    assert tag["q"] == 40.0
    teil = next(a for a in sammler.stand()["abschnitte"] if a["art"] == "waermepumpe")
    assert teil["befunde"][0]["art"] == "arbeitszahl"
    assert teil["befunde"][0]["status"] == "sammelt"


async def test_waermepumpe_meldet_ihre_adressen_zum_abruf(hass, anlage):
    """Luft und Vorlauf werden gelesen, auch wenn ihre Entität fehlt oder deaktiviert ist."""
    from homeassistant.util import dt as dt_util

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    aerowin(sammler)
    angemeldet: list[str] = []
    abgemeldet: list[str] = []
    klassen: set[str] = set()

    def anmelden(oid, klasse=None):
        angemeldet.append(oid)
        klassen.add(klasse)

    def abmelden(oid, klasse=None):
        abgemeldet.append(oid)
        klassen.add(klasse)

    sammler.coordinator.client = SimpleNamespace(
        steuerung_kennung=lambda: "steuerung-SN1",
        register_poll_oid=anmelden,
        unregister_poll_oid=abmelden,
    )
    jetzt = dt_util.now().replace(hour=12, minute=0, second=0, microsecond=0)
    await sammler.messen(jetzt)
    await sammler.messen(jetzt + timedelta(minutes=5))
    temperaturen = ("/52/12/0", "/52/15/0", "/50/6/0", "/50/26/0", "/52/62/0")
    zaehler = ("/52/60/0", "/52/87/0", "/52/51/0")
    erwartet = {f"{AEROWIN}{a}" for a in temperaturen + zaehler}
    assert erwartet == {o for o in angemeldet if o.startswith(AEROWIN)}
    assert len(angemeldet) == len(set(angemeldet))
    assert klassen == {"befund"}
    await sammler.beenden()
    assert sorted(abgemeldet) == sorted(angemeldet)
    assert klassen == {"befund"}


async def test_waermepumpe_abtauen_zaehlt_nicht(hass, anlage):
    from homeassistant.util import dt as dt_util

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    aerowin(sammler, phase="6")
    jetzt = dt_util.now().replace(hour=12, minute=0, second=0, microsecond=0)
    await sammler.messen(jetzt)
    assert sammler.archiv.wp_tage(AEROWIN)[jetzt.date().isoformat()]["n"] == 0


async def test_waermepumpe_entitaeten(hass, anlage):
    """Sensor, Datum und Taste entstehen; die Taste setzt den Bezug auf heute."""
    from homeassistant.exceptions import ServiceValidationError
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus import verwaiste
    from custom_components.heatnexus.befund import waermepumpe_entitaeten as we
    from custom_components.heatnexus.befund.entitaeten import anmelden

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    aerowin(sammler)
    sensoren, daten, tasten = [], [], []
    anmelden(hass, eintrag, sensoren.extend)
    we.anmelden_datum(hass, eintrag, daten.extend)
    we.anmelden_taste(hass, eintrag, tasten.extend)
    assert "SN1-60-1-befund-arbeitszahl" in {s.unique_id for s in sensoren}
    assert [d.unique_id for d in daten] == ["SN1-60-1-verdampfer-zuletzt"]
    taste = tasten[0]
    taste.hass = hass
    await taste.async_press()
    datum = daten[0]
    datum.hass = hass
    assert datum.native_value == dt_util.now().date()
    with pytest.raises(ServiceValidationError):
        await datum.async_set_value(dt_util.now().date() + timedelta(days=1))
    domaenen = verwaiste.erwartete_domaenen(eintrag, eintrag.runtime_data["coordinators"])
    assert domaenen["SN1-60-1-verdampfer-erledigt"] == "button"
    assert domaenen["SN1-60-1-befund-arbeitszahl"] == "sensor"


async def test_verdampferreinigung_steht_als_pflege_im_stand(hass, hass_ws_client, anlage):
    """Der Reiter „Wartung“ bekommt Tag und Taste aus derselben Quelle wie der Kennwert der Wärmepumpe."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.befund.waermepumpelauf import PFLEGE_ART
    from custom_components.heatnexus.befund.websocket import async_register_befund
    from custom_components.heatnexus.const import DOMAIN

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    aerowin(sammler)
    register = er.async_get(hass)
    datum, taste = (
        register.async_get_or_create(domaene, DOMAIN, f"SN1-60-1-verdampfer-{teil}").entity_id
        for domaene, teil in (("date", "zuletzt"), ("button", "erledigt"))
    )
    async_register_befund(hass)
    client = await hass_ws_client(hass)

    async def reinigung(nummer: int) -> dict:
        await client.send_json({"id": nummer, "type": "heatnexus/befund"})
        stand = next(iter((await client.receive_json())["result"]["anlagen"].values()))
        (abschnitt,) = [
            a for a in stand["abschnitte"] if a["art"] == "pflege" and a["kennung"] == "SN1-60-1"
        ]
        (befund,) = abschnitt["befunde"]
        assert befund["art"] == "pflege_verdampfer"
        return befund

    ohne = await reinigung(1)
    assert ohne["grund"] == "zuletzt"
    assert ohne["entity"] is None
    assert ohne["eingabe"] == {
        "art": "datum",
        "entity": datum,
        "pflege": "verdampfer",
        "erledigt": taste,
    }
    sammler.archiv.pflege_setzen(AEROWIN, PFLEGE_ART, {"zuletzt": "2026-04-18"})
    mit = await reinigung(2)
    assert mit["angaben"] == {"gereinigt_am": "2026-04-18"}
    assert mit["status"] == "unauffaellig"


async def test_heizraum_fuehler_geht_in_den_abgaswaechter(hass, anlage):
    """Mit gewähltem Fühler Heizraum trägt jeder gültige Takt die Raumluft ein."""
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.const import CONF_HEIZRAUM

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    hass.config_entries.async_update_entry(
        eintrag, options={**eintrag.options, CONF_HEIZRAUM: "sensor.heizraum"}
    )
    hass.states.async_set("sensor.heizraum", "14.5", {"unit_of_measurement": "°C"})
    assert sammler._heizraum() == 14.5
    jetzt = dt_util.now().replace(minute=0, second=0, microsecond=0)
    for minute in range(0, 25, 5):
        await sammler.messen(jetzt + timedelta(minutes=minute))
    summe = next(iter(sammler.archiv.abgas_tage(KESSEL).values()))["50"]
    assert summe[5:] == [29.0, 2]
    hass.states.async_set("sensor.heizraum", "59", {"unit_of_measurement": "°F"})
    assert sammler._heizraum() == pytest.approx(15.0)


def _tag_vor(tage: int) -> str:
    from homeassistant.util import dt as dt_util

    return (dt_util.now().date() - timedelta(days=tage)).isoformat()


def _stunde_vor(tage: int, stunde: int):
    """Beginn einer Stunde vor `tage` Tagen in Ortszeit, wie ihn die Langzeitstatistik liefert."""
    from datetime import date, datetime, time

    from homeassistant.util import dt as dt_util

    tag = date.fromisoformat(_tag_vor(tage))
    return datetime.combine(tag, time(stunde), dt_util.get_default_time_zone())


async def _abgas_nachrechnen(hass, sammler, monkeypatch, namen, statistik) -> int:
    """Der Sammler rechnet nur den Abgasteil nach, aus dieser Statistik je Adresse."""
    from custom_components.heatnexus.befund import laufzeit

    hass.config.components.add("recorder")
    monkeypatch.setattr(laufzeit, "_entitaet", lambda _r, _d, adresse: namen.get(adresse))

    async def holen(ids, arten=None):
        return {e: statistik[e] for e in ids if e in statistik}

    monkeypatch.setattr(sammler, "_statistik", holen)
    sammler.archiv.nachgerechnet = laufzeit.NACHRECHNEN | {"abgas": 0}
    return await sammler.nachrechnen()


async def test_abgas_aus_langzeitstatistik_nachgerechnet(hass, anlage, monkeypatch):
    """Stunden mit durchgehender Modulation werden zu Abgastagen; ein vorhandener Tag bleibt."""
    from custom_components.heatnexus.befund import abgaslauf

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    sammler.archiv.abgas_setzen(KESSEL, {_tag_vor(2): {"50": [10.0, 1, 0.0, 0, 80.0]}})

    def zeile(stunde, mean, lo=None, hi=None):
        return {"start": stunde, "mean": mean, "min": lo, "max": hi}

    stunden = [_stunde_vor(3, 10), _stunde_vor(3, 11), _stunde_vor(2, 10)]
    statistik = {
        "e.leistung": [zeile(s, 55.0, 50.0, 58.0) for s in stunden],
        "e.abgas": [zeile(s, 120.0) for s in stunden],
        "e.kessel": [zeile(s, 70.0) for s in stunden],
        "e.o2": [zeile(s, 7.0, 6.5, 7.5) for s in stunden],
    }

    namen = {"/0/9/0": "e.leistung", "/0/11/0": "e.abgas", "/0/7/0": "e.kessel", "/0/42/0": "e.o2"}
    neu = await _abgas_nachrechnen(hass, sammler, monkeypatch, namen, statistik)
    tage = sammler.archiv.abgas_tage(KESSEL)
    assert neu == 2
    assert tage[_tag_vor(3)]["50"][:2] == [1200.0, 24]
    assert tage[_tag_vor(2)]["50"][:2] == [10.0, 1]
    assert sammler.archiv.pflege_eintrag(KESSEL, abgaslauf.NACHGERECHNET) == {"bis": _tag_vor(3)}


async def test_nachgerechnete_abgastage_entstehen_neu(hass, anlage, monkeypatch):
    """Ein früher nachgerechneter Tag wird verworfen und aus der Statistik neu gebildet."""
    from custom_components.heatnexus.befund import abgaslauf

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    sammler.archiv.abgas_setzen(
        KESSEL,
        {
            _tag_vor(10): {"90": [5.0, 12, 0.0, 0, 70.0]},
            _tag_vor(6): {"50": [40.0, 1, 0.0, 0, 110.0]},
        },
    )
    sammler.archiv.pflege_setzen(KESSEL, abgaslauf.NACHGERECHNET, {"bis": _tag_vor(10)})
    beginn = _stunde_vor(10, 10)
    statistik = {
        "e.leistung": [{"start": beginn, "mean": 55.0, "min": 50.0, "max": 58.0}],
        "e.abgas": [{"start": beginn, "mean": 120.0}],
        "e.kessel": [{"start": beginn, "mean": 70.0}],
        "e.o2": [{"start": beginn, "mean": 7.0, "max": 7.5}],
    }

    namen = {"/0/9/0": "e.leistung", "/0/11/0": "e.abgas", "/0/7/0": "e.kessel", "/0/42/0": "e.o2"}
    await _abgas_nachrechnen(hass, sammler, monkeypatch, namen, statistik)
    tage = sammler.archiv.abgas_tage(KESSEL)
    assert set(tage[_tag_vor(10)]) == {"50"}
    assert tage[_tag_vor(10)]["50"][:2] == [600.0, 12]
    assert tage[_tag_vor(6)]["50"][:2] == [40.0, 1]


def test_waermepumpe_27_waehlt_zaehler_der_ebenen():
    """Bei fctType 27 gehen Wärme `60/18`, Strom `52/81` und Kühlen `60/19` vor Modbus."""
    from custom_components.heatnexus.befund import waermepumpelauf

    def d(gnmn: str, unit: str | None = None) -> dict:
        return {
            "type": "sensor",
            "oid": f"/1/61/0/{gnmn}/0",
            "device_id": "SN1-61-0",
            "fct_type": 27,
            "unit": unit,
        }

    adressen = [("60/18", "MWh"), ("52/59", "MWh"), ("52/81", "kWh"), ("52/50", "h")]
    adressen += [("60/19", "MWh"), ("52/63", "MWh"), ("50/76", "°C"), ("50/70", None)]
    koordinator = SimpleNamespace(data={"devices": [d(*a) for a in adressen], "oids": {}})
    (ziel,) = waermepumpelauf.ziele_von(koordinator)
    assert (ziel.waerme, ziel.strom, ziel.kuehlen) == ("/60/18/0", "/52/81/0", "/60/19/0")
    assert ziel.einheit == {"/60/18/0": "MWh", "/52/81/0": "kWh", "/60/19/0": "MWh"}
    assert "/1/61/0/56/5/0" in waermepumpelauf.abruf(koordinator)


@pytest.mark.parametrize(
    ("werte", "eheiz"),
    [
        ({"56/6": "4"}, True),
        ({"56/6": "3"}, False),
        ({"56/5": "0", "56/6": "4"}, False),
        ({"56/5": "2"}, True),
    ],
    ids=["phase_4", "phase_3", "stufe_gilt_vor_phase", "nur_stufe"],
)
def test_e_heizungstag_faellt_auf_die_phase_zurueck(werte, eheiz):
    """Ohne `56/5` Aktuelle Stufe E-Heizung zählt der Tag, an dem `56/6` Betriebsphase 4 meldet."""
    from datetime import datetime

    from custom_components.heatnexus.befund import waermepumpelauf
    from custom_components.heatnexus.befund.archiv import Archiv

    def d(gnmn: str, unit: str | None = None) -> dict:
        return {
            "type": "sensor",
            "oid": f"/1/61/0/{gnmn}/0",
            "device_id": "SN1-61-0",
            "fct_type": 27,
            "unit": unit,
        }

    adressen = [("60/18", "MWh"), ("52/81", "kWh"), ("52/50", "h"), ("50/70", None)]
    oids = {f"/1/61/0/{gnmn}/0": wert for gnmn, wert in werte.items()}
    koordinator = SimpleNamespace(data={"devices": [d(*a) for a in adressen], "oids": oids})
    archiv = Archiv()
    waermepumpelauf.messen(koordinator, archiv, {}, datetime(2026, 12, 1, 12))
    assert archiv.wp_tage("/1/61/0")["2026-12-01"].get("eheiz", False) is eheiz
    assert "/1/61/0/56/6/0" in waermepumpelauf.abruf(koordinator)


@pytest.mark.parametrize(
    ("im_abruf", "felder"),
    [
        ((), set()),
        (("52/49", "52/57"), {"starts_h"}),
        (("52/49", "52/57", "52/72", "51/27"), {"starts_h", "vs_min"}),
    ],
    ids=["nichts_im_abruf", "starts", "starts_und_volumenstrom"],
)
def test_dauerbetrieb_nur_aus_abgerufenen_werten(im_abruf, felder):
    """Starts und Volumenstrom zählen nur, wenn der Abruf sie ohnehin liest; die E-Heizung immer."""
    from datetime import datetime

    from custom_components.heatnexus.befund import waermepumpelauf
    from custom_components.heatnexus.befund.archiv import Archiv

    def d(gnmn: str) -> dict:
        return {
            "type": "sensor",
            "oid": f"/1/61/0/{gnmn}/0",
            "device_id": "SN1-61-0",
            "fct_type": 27,
        }

    werte = {
        "52/49": "40",
        "52/57": "2",
        "52/72": "0.2",
        "51/27": "0.5",
        "50/26": "60",
        "56/6": "3",
    }
    oids = {f"/1/61/0/{gnmn}/0": wert for gnmn, wert in werte.items()}
    koordinator = SimpleNamespace(
        data={"devices": [d(a) for a in ("60/18", "52/81", "52/50", "50/70")], "oids": oids},
        client=SimpleNamespace(
            abrufplan={f"/1/61/0/{a}/0" for a in im_abruf},
            leseabstand=lambda _oid: timedelta(minutes=1),
        ),
    )
    archiv = Archiv()
    waermepumpelauf.messen(koordinator, archiv, {}, datetime(2026, 12, 1, 12))
    tag = archiv.wp_tage("/1/61/0")["2026-12-01"]
    assert {f for f in ("starts_h", "vs_min") if f in tag} == felder
    assert tag["eh_h"] == 0
    assert "/1/61/0/52/72/0" not in waermepumpelauf.abruf(koordinator)


async def test_abgas_o2_ohne_entitaet_wird_gelesen(hass, anlage):
    """O2 liegt nur auf der Serviceebene; der Wächter meldet sie zum Abruf an und rechnet mit ihr."""
    from custom_components.heatnexus.befund import abgaslauf

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    daten = sammler.coordinator.data
    daten["devices"] = [b for b in daten["devices"] if b.get("oid") != f"{KESSEL}/0/42/0"]
    assert f"{KESSEL}/0/42/0" in abgaslauf.abruf(sammler.coordinator)
    assert abgaslauf.mit_o2(sammler.coordinator, KESSEL)
    del daten["oids"][f"{KESSEL}/0/42/0"]
    assert not abgaslauf.mit_o2(sammler.coordinator, KESSEL)


async def test_abgas_o2_ohne_entitaet_bleibt_nach_neustart_bekannt(hass, anlage):
    """Vor dem ersten Abruf fehlt der O2-Wert; der Mehrverlust gilt aus dem Archiv als bekannt."""
    from homeassistant.helpers import entity_registry as er
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus import stilllegung
    from custom_components.heatnexus.befund.archiv import Archiv
    from custom_components.heatnexus.befund.entitaeten import anmelden
    from custom_components.heatnexus.const import DOMAIN

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    daten = sammler.coordinator.data
    daten["devices"] = [b for b in daten["devices"] if b.get("oid") != f"{KESSEL}/0/42/0"]
    await sammler.messen(dt_util.now())
    # Neustart: Das Archiv kommt aus dem Speicher, der O2-Wert ist noch nicht gelesen.
    sammler.archiv = Archiv.aus_dict(sammler.archiv.als_dict())
    del daten["oids"][f"{KESSEL}/0/42/0"]
    sammler.coordinator.client = SimpleNamespace(
        steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
    )
    registry = er.async_get(hass)
    verlust = registry.async_get_or_create(
        "sensor", DOMAIN, "SN1-1-0-befund-abgasverlust", config_entry=eintrag
    )

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": sammler.coordinator})

    assert registry.async_get(verlust.entity_id).disabled_by is None
    angelegt = []
    anmelden(hass, eintrag, angelegt.extend)
    assert "SN1-1-0-befund-abgasverlust" in {s.unique_id for s in angelegt}


async def test_abgas_ohne_o2_statistik_wird_nicht_nachgerechnet(hass, anlage, monkeypatch):
    """Ohne O2 trennt die Statistik Anheizen nicht von Modulation; der Bezug entsteht im Takt."""
    from custom_components.heatnexus.befund import abgaslauf

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    purowin_abgas(sammler)
    stunden = [_stunde_vor(3, 10), _stunde_vor(3, 11)]
    statistik = {
        "e.leistung": [{"start": s, "mean": 100.0, "min": 100.0, "max": 100.0} for s in stunden],
        "e.abgas": [{"start": s, "mean": 60.0} for s in stunden],
        "e.kessel": [{"start": s, "mean": 62.0} for s in stunden],
    }

    namen = {"/0/9/0": "e.leistung", "/0/11/0": "e.abgas", "/0/7/0": "e.kessel"}
    neu = await _abgas_nachrechnen(hass, sammler, monkeypatch, namen, statistik)
    assert neu == 0
    assert sammler.archiv.abgas_tage(KESSEL) == {}
    assert sammler.archiv.pflege_eintrag(KESSEL, abgaslauf.NACHGERECHNET) == {}


async def test_ein_fehler_bei_den_kennungen_haelt_den_stand_nicht_auf(hass, anlage, monkeypatch):
    """Auch wenn sich die Befund-Entitäten nicht ermitteln lassen, entsteht der Stand."""
    from custom_components.heatnexus.befund import laufzeit

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))

    def kaputt(*_args):
        raise ValueError("Beschreibung unlesbar")

    monkeypatch.setattr(laufzeit, "_kennungen_der_anlage", kaputt)
    sammler.letzter = None
    sammler.aktualisieren()
    assert sammler.letzter is not None
    sammler.nachziehen()


def _datei_anlegen(pfad: str) -> None:
    from pathlib import Path

    datei = Path(pfad)
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text('{"version": 9}', encoding="utf-8")


def _gesichert(pfad: str) -> list[str]:
    from pathlib import Path

    datei = Path(pfad)
    return [g.read_text(encoding="utf-8") for g in datei.parent.glob(f"{datei.name}.kaputt-*")]


def _unlesbarer_speicher(monkeypatch, tmp_path) -> None:
    """Jedes Archiv scheitert beim Lesen; die Datei liegt im Testordner, nicht in der Konfiguration."""
    from custom_components.heatnexus.befund import laufzeit

    original = laufzeit.speicher

    def speicher(hass, entry_id, host):
        store = original(hass, entry_id, host)

        async def laden():
            raise RuntimeError("Fassung unbekannt")

        store.async_load = laden
        store.__dict__["path"] = str(tmp_path / ".storage" / store.key)
        return store

    monkeypatch.setattr(laufzeit, "speicher", speicher)


async def _starten_als(hass, entry_id: str):
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, entry_id=entry_id, state=ConfigEntryState.LOADED)
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {"192.0.2.10": Coordinator()}}
    verwaltung = befund_holen(hass)
    await verwaltung.eintrag_starten(eintrag)
    return verwaltung, eintrag


async def test_ein_unlesbares_archiv_bleibt_als_kopie(hass, monkeypatch, tmp_path):
    _unlesbarer_speicher(monkeypatch, tmp_path)
    pfad = str(tmp_path / ".storage" / "heatnexus.befund_e1_192_0_2_10")
    await hass.async_add_executor_job(_datei_anlegen, pfad)

    verwaltung, eintrag = await _starten_als(hass, "e1")
    await verwaltung.eintrag_stoppen(eintrag)

    assert await hass.async_add_executor_job(_gesichert, pfad) == ['{"version": 9}']


async def test_ohne_kopie_wird_das_archiv_nicht_ueberschrieben(
    hass, hass_storage, monkeypatch, tmp_path
):
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import laufzeit

    _unlesbarer_speicher(monkeypatch, tmp_path)

    def kopie_misslingt(_pfad):
        raise OSError("Datenträger voll")

    monkeypatch.setattr(laufzeit, "datei_sichern", kopie_misslingt)
    verwaltung, eintrag = await _starten_als(hass, "e2")
    sammler = next(iter(verwaltung.sammler.values()))
    jetzt = dt_util.now().replace(minute=0, second=0, microsecond=0)
    await sammler.messen(jetzt)
    await sammler.messen(jetzt + timedelta(hours=1))
    await verwaltung.eintrag_stoppen(eintrag)

    assert "heatnexus.befund_e2_192_0_2_10" not in hass_storage


async def test_ein_fehler_im_befundschritt_haelt_die_stunde_nicht_auf(
    hass, anlage, monkeypatch, caplog
):
    import logging

    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import pflegelauf

    def kaputt(*_args):
        raise ValueError("Pflegestand unlesbar")

    monkeypatch.setattr(pflegelauf, "messen", kaputt)
    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    gespeichert: list[int] = []
    monkeypatch.setattr(sammler, "speichern", lambda: gespeichert.append(1))
    jetzt = dt_util.now().replace(minute=0, second=0, microsecond=0)
    for minute in (0, 5, 60, 65):
        await sammler.messen(jetzt + timedelta(minutes=minute))

    assert gespeichert
    warnungen = [
        r for r in caplog.records if r.levelno == logging.WARNING and "pflege" in r.getMessage()
    ]
    assert len(warnungen) == 1


async def test_der_heizkreis_heisst_in_der_auswertung_wie_in_der_geraeteliste(
    hass, anlage, monkeypatch
):
    """Ein von Hand berichtigter Name mit Umlaut schlägt den Namen, den die Steuerung meldet."""
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.befund.websocket import _entitaeten_einsetzen
    from custom_components.heatnexus.const import DOMAIN

    verwaltung, eintrag = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    register = dr.async_get(hass)
    geraet = register.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN9-14-0")},
        name="Heizhaus · Hebeb\ufffdhne",
    )
    register.async_update_device(geraet.id, name_by_user="Heizhaus · Hebebühne")
    monkeypatch.setattr(sammler, "geraete", lambda: [("SN9-14-0", "SN9-14-0", ())])
    stand = {
        "abschnitte": [
            {"art": art, "kennung": "SN9-14-0", "titel": "Hebeb\ufffdhne", "befunde": []}
            for art in ("haus", "heizkreis")
        ]
    }

    _entitaeten_einsetzen(hass, sammler, stand)

    assert [a["titel"] for a in stand["abschnitte"]] == ["Hebebühne", "Hebebühne"]


def test_die_brennstoffvorgabe_meldet_ihre_adressen_zum_abruf(monkeypatch):
    """Heizwert, Nennleistung und Wirkungsgrad bleiben gelesen, auch wenn ihre Entität aus ist."""
    from custom_components.heatnexus.befund import brennstofflauf

    ziel = SimpleNamespace(prefix="/1/60/0", fct_type=9)
    monkeypatch.setattr(brennstofflauf, "kesselziele", lambda _c: [ziel])
    beschrieben = ["/1/60/0/43/104/0", "/1/60/0/39/61/0", "/1/30/0/54/2/0"]
    coordinator = SimpleNamespace(data={"devices": [{"oid": o} for o in beschrieben]})
    assert brennstofflauf.abruf(coordinator) == set(beschrieben)


def _plan_ohne_entitaeten(beschreibungen: list[dict], leser) -> set[str]:
    """Der Befund meldet seine Adressen an, dann schaltet der Nutzer jede Entität ab."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.devices = beschreibungen
    client._compute_poll_oids()
    koordinator = SimpleNamespace(data={"devices": beschreibungen, "oids": {}}, client=client)
    for oid in leser(koordinator):
        client.register_poll_oid(oid, "befund")
    for d in beschreibungen:
        if d.get("id"):
            client.entitaet_abgeschaltet(d["id"])
    return client.abrufplan


def _sensoren(prefix: str, adressen: tuple[str, ...], **zusatz) -> list[dict]:
    return [
        {
            "type": "sensor",
            "id": f"{prefix}{a}",
            "oid": f"{prefix}{a}",
            "device_id": prefix,
            **zusatz,
        }
        for a in adressen
    ]


def test_heizkreis_und_kessel_bleiben_ohne_entitaet_im_plan():
    """Außentemperatur, Vorlauf, Starts, Leistung und Mindestlaufzeit liest der Befund selbst."""
    from custom_components.heatnexus.befund import laufzeit

    kreis = ("/0/0/0", "/1/2/0", "/0/2/0", "/1/1/0", "/2/10/0", "/2/9/0")
    kessel = ("/2/80/0", "/2/81/0", "/0/9/0", "/11/2/0")
    beschreibungen = [{"type": "climate", "id": "kreis", "prefix": PREFIX, "device_id": "kreis"}]
    beschreibungen += _sensoren(PREFIX, kreis) + _sensoren(KESSEL, kessel)
    beschreibungen += _sensoren("/1/15/2", ("/20/28/0",))
    plan = _plan_ohne_entitaeten(beschreibungen, laufzeit.abruf)
    erwartet = {f"{PREFIX}{a}" for a in kreis} | {f"{KESSEL}{a}" for a in kessel}
    assert erwartet | {"/1/15/2/20/28/0"} <= plan
    # Nur beschriebene Adressen: `39/61` führt dieser Kessel nicht.
    assert f"{KESSEL}/39/61/0" not in plan


def test_die_zaehler_der_waermepumpe_bleiben_ohne_entitaet_im_plan():
    from custom_components.heatnexus.befund import waermepumpelauf

    adressen = ("/52/15/0", "/52/60/0", "/52/87/0", "/52/51/0", "/52/62/0", "/50/26/0", "/50/6/0")
    beschreibungen = _sensoren(AEROWIN, adressen, fct_type=7)
    plan = _plan_ohne_entitaeten(beschreibungen, waermepumpelauf.abruf)
    assert {f"{AEROWIN}{a}" for a in ("/52/60/0", "/52/87/0", "/52/51/0")} <= plan


def test_die_zaehler_der_waermepumpe_27_bleiben_ohne_entitaet_im_plan():
    """Bei fctType 27 liest der Befund Wärme, Strom, Kühlen und Betriebsstunden selbst."""
    from custom_components.heatnexus.befund import waermepumpelauf

    prefix = "/1/61/0"
    zaehler = ("/60/18/0", "/52/81/0", "/60/19/0", "/52/50/0")
    beschreibungen = _sensoren(prefix, (*zaehler, "/50/76/0", "/50/70/0"), fct_type=27)
    plan = _plan_ohne_entitaeten(beschreibungen, waermepumpelauf.abruf)
    assert {f"{prefix}{a}" for a in zaehler} <= plan


def _logwin_koordinator() -> SimpleNamespace:
    """Heizkreis und LogWIN aus der Testanlage `logwin-puffer`; der LogWIN führt keinen Startzähler."""
    import json
    from pathlib import Path

    pfad = Path(__file__).parent / "daten" / "anlagen" / "logwin-puffer.json"
    funktionen = json.loads(pfad.read_text(encoding="utf-8"))["funktionen"]
    beschreibungen = [{"type": "climate", "device_id": "kreis", "prefix": "/1/16/0"}]
    beschreibungen += [
        {"type": "sensor", "oid": oid, "fct_type": f["fct_type"], "device_id": praefix}
        for praefix, f in funktionen.items()
        for oid in f["datapoints"]
    ]
    return SimpleNamespace(data={"devices": beschreibungen, "oids": {}})


def test_ein_logwin_ohne_startzaehler_ist_ein_kessel():
    from custom_components.heatnexus.befund import laufzeit

    koordinator = _logwin_koordinator()
    assert not any(d["oid"].endswith("/2/80/0") for d in koordinator.data["devices"][1:])
    assert laufzeit.hat_kessel(koordinator)
    assert laufzeit.kessel_mit_startzaehler(koordinator) == []


def test_ein_logwin_ohne_startzaehler_zaehlt_seine_stoerungen():
    """Sonst hieße es „Keine Störung“, während eine anliegt."""
    from datetime import datetime

    from custom_components.heatnexus.befund import laufzeit, meldungszahl
    from custom_components.heatnexus.befund.archiv import Archiv

    koordinator = _logwin_koordinator()
    koordinator.client = SimpleNamespace(stoerspeicher_vorhanden=False)
    (kessel,) = laufzeit.kessel_mit_alarmcode(koordinator)
    koordinator.data["oids"] = {f"{kessel}/2/0/0": "18"}
    archiv = Archiv()
    assert meldungszahl.messen(koordinator, archiv, [kessel], datetime(2027, 1, 2, 8))
    assert [e[2] for tag in archiv.meldungen.values() for e in tag] == [18]


def test_der_alarmcode_des_logwin_steht_auch_ohne_entitaet_im_abruf():
    """Nur ohne Störspeicher; sonst kommt die Störung von dort."""
    from custom_components.heatnexus.befund import laufzeit

    koordinator = _logwin_koordinator()
    koordinator.client = SimpleNamespace(stoerspeicher_vorhanden=False)
    (kessel,) = laufzeit.kessel_mit_alarmcode(koordinator)
    assert f"{kessel}/2/0/0" in laufzeit.abruf(koordinator)
    koordinator.client.stoerspeicher_vorhanden = True
    assert f"{kessel}/2/0/0" not in laufzeit.abruf(koordinator)


def test_eine_stoerung_an_kessel_und_waermepumpe_zaehlt_einmal():
    """Beide hängen am selben Knoten; ihre Codes kommen nicht immer im selben Abruf."""
    from datetime import datetime

    from custom_components.heatnexus.befund import meldungszahl
    from custom_components.heatnexus.befund.archiv import Archiv

    koordinator = SimpleNamespace(client=SimpleNamespace(stoerspeicher_vorhanden=False), data={})
    teile = ["/1/60/0", "/1/60/1", "/1/61/0"]
    archiv = Archiv()
    folge = (
        {0: "18"},
        {0: "18", 1: "18"},
        {0: "18", 1: "18", 2: "18"},
        {0: "0", 1: "0"},
        {1: "18"},
    )
    for minute, codes in enumerate(folge):
        koordinator.data["oids"] = {f"{teile[i]}/2/0/0": code for i, code in codes.items()}
        meldungszahl.messen(koordinator, archiv, teile, datetime(2027, 1, 2, 8, minute))
    gezaehlt = [(e[0], e[3]) for tag in archiv.meldungen.values() for e in tag]
    assert len(gezaehlt) == 3, gezaehlt


def test_ohne_waermeerzeuger_kein_kessel_mit_zaehler_bleibt_kessel():
    from custom_components.heatnexus.befund import laufzeit

    koordinator = _logwin_koordinator()
    koordinator.data["devices"] = [
        d for d in koordinator.data["devices"] if d.get("fct_type") != 10
    ]
    assert not laufzeit.hat_kessel(koordinator)
    assert laufzeit.hat_kessel(Coordinator())
    assert laufzeit.kessel_mit_startzaehler(Coordinator()) == [KESSEL]


def test_ein_lon_kessel_ohne_funktion_ist_ein_kessel():
    """Ohne Antwort auf die Funktion nennt nur die Geräteklasse des Knotens den Kessel."""
    from custom_components.heatnexus.befund import laufzeit

    nv = {"type": "sensor", "oid": "/1/60/0/301/12/0", "fct_type": -1, "device_id": "nv"}
    koordinator = SimpleNamespace(
        data={"devices": [nv], "oids": {}}, client=SimpleNamespace(geraeteklasse={"60": "1404"})
    )
    assert laufzeit.hat_kessel(koordinator)
    koordinator.client.geraeteklasse = {"60": "1d01"}
    assert not laufzeit.hat_kessel(koordinator)


def test_eine_angelegte_waermepumpe_ist_ein_eigener_waermeerzeuger():
    """Wärmepumpe, Kessel und Fernwärme ersetzen den Kessel; Solar, Heizstab und Ofen nicht."""
    from custom_components.heatnexus.befund import laufzeit

    def mit_quelle(art: str, host: str = "1.2.3.4") -> SimpleNamespace:
        sub = SimpleNamespace(
            subentry_type="waermequelle",
            subentry_id="s1",
            title="Quelle",
            data={"host": host, "art": art, "id": "q1"},
        )
        entry = SimpleNamespace(subentries={"s1": sub})
        kreis = {"type": "climate", "device_id": "kreis", "prefix": "/1/16/0"}
        return SimpleNamespace(
            data={"devices": [kreis], "oids": {}}, config_entry=entry, host="1.2.3.4"
        )

    for art in ("waermepumpe", "kessel", "fremdquelle"):
        assert laufzeit.hat_kessel(mit_quelle(art)), art
    for art in ("solar", "heizstab", "ofen"):
        assert not laufzeit.hat_kessel(mit_quelle(art)), art
    assert not laufzeit.hat_kessel(mit_quelle("waermepumpe", host="5.6.7.8"))


async def test_logwin_bekommt_keinen_verweis_auf_fremde_waerme(hass):
    verwaltung, eintrag = await _starten(hass, _logwin_koordinator())
    try:
        stand = verwaltung.stand(verwaltung.anlagen()[0])
        assert "waermeerzeuger" not in [a["art"] for a in stand["abschnitte"]]
    finally:
        await verwaltung.eintrag_stoppen(eintrag)


async def test_ein_nachtrag_aendert_die_laufzeit_je_start_nicht(hass, anlage):
    """Betriebsstunden nachgetragen: Tagesstände ziehen mit, jeder Tageszuwachs bleibt."""
    from homeassistant.helpers.dispatcher import async_dispatcher_send
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import kessel
    from custom_components.heatnexus.const import SIGNAL_ZAEHLER_NACHGETRAGEN

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    jetzt = dt_util.now().replace(hour=10, minute=0, second=0, microsecond=0)
    tag = [(jetzt.date() - timedelta(days=n)).isoformat() for n in (2, 1)]
    sammler.archiv.tage_k[KESSEL] = {
        tag[0]: {"starts": 6570, "bh": 18180},
        tag[1]: {"starts": 6580, "bh": 18190},
    }
    await sammler.messen(jetzt)
    bh = f"{KESSEL}/2/81/0"
    async_dispatcher_send(hass, SIGNAL_ZAEHLER_NACHGETRAGEN, Coordinator(), bh, 1, "2", None, False)
    async_dispatcher_send(
        hass, SIGNAL_ZAEHLER_NACHGETRAGEN, sammler.coordinator, bh, 8200, "26401", None, False
    )
    sammler.coordinator.data["oids"][f"{KESSEL}/2/81/0"] = "26405"
    await sammler.messen(jetzt + timedelta(hours=1))
    await sammler.messen(jetzt + timedelta(days=1))
    tage = [t | {"heiztag": True} for t in sammler.archiv.tage_kessel(KESSEL, {})]
    assert kessel.deltas(tage, "bh") == [None, 10, 15]
    angaben = kessel.laufzeit(tage, None).angaben
    assert (angaben["starts"], angaben["stunden"]) == (15, 25)


@pytest.mark.parametrize(
    ("adresse", "lager", "staende", "sprung", "heute", "erwartet"),
    [
        (
            "/20/112/0",
            {"art": "scheitholz", "weise": "anheizen", "fuellmenge": 48.8},
            [20.0, 22.0],
            500,
            524.0,
            [0.2, 0.2],
        ),
        (
            "/23/103/0",
            {"art": "pellets", "weise": "zaehler"},
            [11.50, 11.53],
            12,
            23.58,
            [0.03, 0.05],
        ),
    ],
)
async def test_ein_nachtrag_aendert_das_brennstoffbuch_nicht(
    hass, anlage, adresse, lager, staende, sprung, heute, erwartet
):
    """Anheizvorgänge am LogWIN, Verbrauch am BioWIN: der Tag des Nachtrags zählt nur, was verbrannte."""
    from homeassistant.helpers.dispatcher import async_dispatcher_send
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import brennstoff
    from custom_components.heatnexus.const import SIGNAL_ZAEHLER_NACHGETRAGEN

    verwaltung, _ = anlage
    sammler = next(iter(verwaltung.sammler.values()))
    datum = dt_util.now().date()
    for n, stand in zip((2, 1), staende, strict=True):
        sammler.archiv.zaehler_setzen(KESSEL, (datum - timedelta(days=n)).isoformat(), stand)
    oid, c = f"{KESSEL}{adresse}", sammler.coordinator
    async_dispatcher_send(
        hass, SIGNAL_ZAEHLER_NACHGETRAGEN, c, oid, sprung, str(heute), None, False
    )
    sammler.archiv.zaehler_setzen(KESSEL, datum.isoformat(), heute)
    verbrauch = brennstoff.tagesverbrauch(lager, {}, sammler.archiv.zaehler(KESSEL))
    assert list(verbrauch.values()) == pytest.approx(erwartet)


async def test_eine_aenderung_an_der_anlage_steht_einmal_im_logbuch(hass, anlage, monkeypatch):
    """Mit altem und neuem Wert; was über HeatNexus geschrieben wurde, steht nicht ein zweites Mal da."""
    import homeassistant.components.logbook as logbook
    from homeassistant.util import dt as dt_util

    eintraege = []
    monkeypatch.setattr(logbook, "async_log_entry", lambda *a, **k: eintraege.append(a))
    hass.config.components.add("logbook")
    verwaltung, _ = anlage
    sammler = verwaltung.sammler[verwaltung.anlagen()[0]]
    daten = sammler.coordinator.data
    grenze, wahl = f"{PREFIX}/3/21/0", f"{PREFIX}/3/50/0"
    gemeinsam = {"device_id": HEIZKREIS, "device_name": "Heizkreis"}
    daten["devices"] += [
        gemeinsam
        | {"type": "number", "oid": grenze, "name": "Heizgrenze", "unit": "°C", "step": "0.5"},
        gemeinsam
        | {
            "type": "select",
            "oid": wahl,
            "name": "Betriebswahl",
            "enum_texte": {"1": "Heizprogramm 1", "2": "Heizprogramm 2"},
        },
    ]
    daten["oids"][wahl] = "1"
    jetzt = dt_util.now()
    await sammler.messen(jetzt)
    daten["oids"] |= {grenze: "16.5", wahl: "2"}
    await sammler.messen(jetzt + timedelta(minutes=5))
    await sammler.messen(jetzt + timedelta(minutes=10))
    assert [e[1] for e in eintraege] == ["Heizkreis", "Heizkreis"]
    saetze = [e[2] for e in eintraege]
    assert "18.0" in saetze[0] and "16.5 °C" in saetze[0]
    assert "Heizprogramm 1" in saetze[1] or "program 1" in saetze[1]
    (tag,) = sammler.archiv.umstellungen.values()
    assert [e[1:] for e in tag] == [[grenze, "16.5", "anlage", "18.0"], [wahl, "2", "anlage", "1"]]

    eintraege.clear()
    schreiben = (1, time.monotonic(), grenze, "17.0", None)
    monkeypatch.setattr(sammler.coordinator.client, "schreibvorgaenge", [schreiben], raising=False)
    daten["oids"][grenze] = "17.0"
    await sammler.messen(jetzt + timedelta(minutes=15))
    assert eintraege == []


async def test_die_liste_zeigt_aenderungen_an_der_anlage(hass, anlage, hass_ws_client):
    """Mit altem und neuem Wert, neueste zuerst; über HeatNexus Geschriebenes und Älteres fehlt."""
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund.websocket import async_register_befund

    verwaltung, _ = anlage
    kennung = verwaltung.anlagen()[0]
    sammler = verwaltung.sammler[kennung]
    grenze = f"{PREFIX}/3/21/0"
    sammler.coordinator.data["devices"].append(
        {"device_id": HEIZKREIS, "device_name": "Heizkreis", "type": "number"}
        | {"oid": grenze, "name": "Heizgrenze", "unit": "°C", "step": "0.5"}
    )
    jetzt = dt_util.now().replace(tzinfo=None, hour=12, minute=0)
    archiv = sammler.archiv
    archiv.umstellen(jetzt - timedelta(days=20), grenze, "15.0", "anlage", "14.0")
    archiv.umstellen(jetzt - timedelta(days=1), grenze, "16.0", "anlage", None)
    archiv.umstellen(jetzt, grenze, "17.0", "heatnexus", "16.0")
    archiv.umstellen(jetzt, grenze, "18.0", "anlage", "17.0")
    async_register_befund(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "heatnexus/befund"})
    zeilen = (await client.receive_json())["result"]["anlagen"][kennung]["aenderungen"]
    assert [z["neu"][:4].replace(",", ".") for z in zeilen] == ["18.0", "16.0"]
    assert zeilen[0]["alt"].endswith("°C") and zeilen[1]["alt"] is None


async def test_neue_software_steht_einmal_im_logbuch(hass, anlage, monkeypatch):
    """Auch über einen Neustart; eine fehlende Fassung und ein zweites Mal derselbe Stand sind kein Wechsel."""
    import homeassistant.components.logbook as logbook
    from homeassistant.util import dt as dt_util

    eintraege = []
    monkeypatch.setattr(logbook, "async_log_entry", lambda *a, **k: eintraege.append(a))
    hass.config.components.add("logbook")
    verwaltung, _ = anlage
    sammler = verwaltung.sammler[verwaltung.anlagen()[0]]
    oids = sammler.coordinator.data["oids"]
    modul = PREFIX.rsplit("/", 1)[0]
    adressen = [f"{modul}/{fkt}/4/92/0" for fkt in (0, 1)]
    gespeichert = []
    monkeypatch.setattr(sammler, "speichern", lambda: gespeichert.append(1))
    jetzt = dt_util.now().replace(minute=2)
    for schritt, fassung in enumerate(("V 3.40", None, "-.-", "V 3.40")):
        oids |= dict.fromkeys(adressen, fassung)
        await sammler.messen(jetzt + timedelta(minutes=5 * schritt))
    assert eintraege == []
    assert len(gespeichert) == 1, (
        "der erste Stand muss einen Neustart vor der vollen Stunde überstehen"
    )

    sammler.archiv = type(sammler.archiv).aus_dict(
        json.loads(json.dumps(sammler.archiv.als_dict()))
    )
    # Die zweite Funktion des Moduls kommt erst einen Takt später dran.
    oids[adressen[0]] = "V 3.43"
    await sammler.messen(jetzt + timedelta(minutes=30))
    assert len(gespeichert) == 2
    oids[adressen[1]] = "V 3.43"
    await sammler.messen(jetzt + timedelta(minutes=35))
    (eintrag,) = eintraege
    assert "V 3.40" in eintrag[2] and "V 3.43" in eintrag[2]
    from custom_components.heatnexus.befund import aenderungen

    ((_, fassung),) = aenderungen.softwaretage(sammler.archiv, PREFIX)
    assert fassung == "V 3.43"
