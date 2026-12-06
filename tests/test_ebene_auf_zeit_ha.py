"""Ebene auf Zeit über WebSocket: Sitzung öffnen, auffrischen, schreiben, schließen, ablaufen lassen."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .anlagenkatalog import erkennen
from .conftest import requires_ha
from .test_ebene_auf_zeit import ANLAGE, HYSTERESE, KESSEL, _datapoint_wirft, _put_nachbilden

pytestmark = requires_ha()


@pytest.fixture
async def anlage(hass):
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.ebene_auf_zeit import async_register_ebene_auf_zeit

    client, spiel, _ = await erkennen(ANLAGE, "betreiber")
    eintrag = MockConfigEntry(domain=DOMAIN, data={})
    eintrag.add_to_hass(hass)
    eintrag.mock_state(hass, ConfigEntryState.LOADED)
    eintrag.runtime_data = {"coordinators": {"anlage": SimpleNamespace(client=client)}}
    async_register_ebene_auf_zeit(hass)
    spiel.anfragen.clear()
    return SimpleNamespace(
        client=client, spiel=spiel, kennung=client._geraetekennung(KESSEL), eintrag=eintrag
    )


async def _senden(ws, **nachricht) -> dict:
    await ws.send_json_auto_id(nachricht)
    return await ws.receive_json()


async def test_oeffnen_auffrischen_und_nach_dem_schliessen_keine_anfrage(
    hass, hass_ws_client, anlage, monkeypatch
):
    from custom_components.heatnexus.client import ebene_auf_zeit

    ws = await hass_ws_client(hass)
    offen = await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung)
    assert offen["success"], offen
    assert offen["result"]["anzahl"]["service"] and offen["result"]["bereiche"]
    assert offen["result"]["endet"] and offen["result"]["stand"] and offen["result"]["jetzt"]

    anlage.spiel.anfragen.clear()
    monkeypatch.setattr(ebene_auf_zeit, "AUFFRISCHEN_S", 0)
    gelesen = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert gelesen["success"], gelesen
    sitzung = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].sitzung
    service = [m for m, e in sitzung._ebenen_je_menue.items() if "service" in e]
    assert len(anlage.spiel.anfragen) == len(service)

    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]
    anlage.spiel.anfragen.clear()
    danach = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert not danach["success"] and danach["error"]["code"] == "keine_sitzung"
    assert not anlage.spiel.anfragen


async def test_sitzung_endet_nach_der_ruhezeit(hass, hass_ws_client, anlage):
    from custom_components.heatnexus.ebene_auf_zeit import RUHE_S

    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].zuletzt -= RUHE_S + 1
    anlage.spiel.anfragen.clear()
    antwort = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert antwort["error"]["code"] == "keine_sitzung"
    assert not anlage.spiel.anfragen
    assert anlage.kennung not in hass.data["heatnexus_ebene_auf_zeit"]


async def test_schreiben_ueber_websocket_liest_zurueck(hass, hass_ws_client, anlage):
    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    _put_nachbilden(anlage.client, anlage.spiel)
    antwort = await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=HYSTERESE, wert=-6
    )
    assert antwort["success"], antwort
    assert antwort["result"]["geschrieben"] and antwort["result"]["bestaetigt"]
    assert HYSTERESE not in anlage.client._vorgemerkt
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_nur_administratoren_oeffnen(
    hass, hass_ws_client, hass_read_only_access_token, anlage
):
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    antwort = await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung)
    assert not antwort["success"] and antwort["error"]["code"] == "unauthorized"
    assert not anlage.spiel.anfragen


async def test_schreiben_steht_im_logbuch(hass, hass_ws_client, anlage, monkeypatch):
    import homeassistant.components.logbook as logbook

    eintraege = []
    monkeypatch.setattr(logbook, "async_log_entry", lambda *a, **k: eintraege.append(a))
    hass.config.components.add("logbook")
    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    _put_nachbilden(anlage.client, anlage.spiel)
    await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=HYSTERESE, wert=-6
    )
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]
    assert len(eintraege) == 1
    assert eintraege[0][2].endswith("from 0 K to -6 K")


async def test_angenommener_wert_ohne_ruecklesung_steht_im_logbuch(
    hass, hass_ws_client, anlage, monkeypatch
):
    import homeassistant.components.logbook as logbook

    from custom_components.heatnexus.client import ebene_auf_zeit

    eintraege = []
    monkeypatch.setattr(logbook, "async_log_entry", lambda *a, **k: eintraege.append(a))
    hass.config.components.add("logbook")
    monkeypatch.setattr(ebene_auf_zeit, "NACHFASS_INTERVALL", 0)
    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    _put_nachbilden(anlage.client, anlage.spiel)
    _datapoint_wirft(anlage.client, 100)
    antwort = await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=HYSTERESE, wert=-6
    )
    assert antwort["success"], antwort
    assert antwort["result"]["geschrieben"] is True and antwort["result"]["bestaetigt"] is False
    assert len(eintraege) == 1
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_schliessen_waehrend_des_schreibens_liefert_das_ergebnis(
    hass, hass_ws_client, anlage
):
    import asyncio

    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    _put_nachbilden(anlage.client, anlage.spiel)
    nachgebildet, begonnen, weiter = anlage.client._put, asyncio.Event(), asyncio.Event()

    async def _put(*argumente):
        begonnen.set()
        await weiter.wait()
        return await nachgebildet(*argumente)

    anlage.client._put = _put
    await ws.send_json_auto_id(
        {
            "type": "heatnexus/service/schreiben",
            "geraet": anlage.kennung,
            "oid": HYSTERESE,
            "wert": -6,
        }
    )
    await begonnen.wait()
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]
    weiter.set()
    antwort = await ws.receive_json()
    assert antwort["success"], antwort
    assert antwort["result"]["geschrieben"] is True


async def test_entladen_schliesst_die_sitzungen_des_eintrags(
    hass, hass_ws_client, anlage, monkeypatch
):
    import custom_components.heatnexus as integration

    class Ohne:
        async def eintrag_stoppen(self, *_argumente):
            return None

    async def nichts(*_argumente):
        return None

    async def entladen(*_argumente):
        return True

    monkeypatch.setattr(integration.energy_pilot, "eintrag_stoppen", nichts)
    monkeypatch.setattr(integration.stromtarif_takt, "eintrag_stoppen", nichts)
    monkeypatch.setattr(integration, "verwaltung_holen", lambda _hass: Ohne())
    monkeypatch.setattr(integration, "befund_holen", lambda _hass: Ohne())
    monkeypatch.setattr(integration, "_anlage_schliessen", nichts)
    monkeypatch.setattr(hass.config_entries, "async_unload_platforms", entladen)

    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    assert await integration.async_unload_entry(hass, anlage.eintrag)
    anlage.spiel.anfragen.clear()
    antwort = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert antwort["error"]["code"] == "keine_sitzung"
    assert not anlage.spiel.anfragen


async def test_oeffnen_nach_dem_ablauf_oeffnet_neu(hass, hass_ws_client, anlage):
    from custom_components.heatnexus.ebene_auf_zeit import RUHE_S

    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    alt = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    alt.zuletzt -= RUHE_S + 1
    antwort = await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung)
    assert antwort["success"], antwort
    assert hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung] is not alt
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_hoechstdauer_und_verlaengern(hass, hass_ws_client, anlage):
    import time

    from custom_components.heatnexus.ebene_auf_zeit import LAENGSTENS_S

    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    offen = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    offen.begonnen -= LAENGSTENS_S - 60
    verlaengert = await _senden(ws, type="heatnexus/service/verlaengern", geraet=anlage.kennung)
    assert verlaengert["success"], verlaengert
    assert offen.begonnen > time.monotonic() - 5
    # Mit der Serverzeit rechnet der Browser die Fristen, auch wenn seine Uhr abweicht.
    assert set(verlaengert["result"]) == {"jetzt", "endet", "spaetestens"}

    offen.begonnen -= LAENGSTENS_S + 1
    offen.zuletzt = time.monotonic()
    antwort = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert antwort["error"]["code"] == "keine_sitzung"
    assert anlage.kennung not in hass.data["heatnexus_ebene_auf_zeit"]


async def test_werksebene_schreiben_ueber_websocket_ist_nur_lesbar(hass, hass_ws_client, anlage):
    ws = await hass_ws_client(hass)
    offen = await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung)
    assert offen["result"]["anzahl"]["oem"]
    sitzung = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].sitzung
    werk = next(w for b in sitzung.bereiche("oem") for w in b["werte"])
    geschrieben = _put_nachbilden(anlage.client, anlage.spiel)
    antwort = await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=werk["oid"], wert=1
    )
    assert antwort["error"]["code"] == "nur_lesbar"
    assert not geschrieben
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


def test_logbuch_zeigt_unendlich_als_text():
    from custom_components.heatnexus.ebene_auf_zeit import _anzeige

    auswahl = {"art": "auswahl", "auswahl": [{"wert": 0, "text": "Aus"}]}
    assert _anzeige(auswahl, "inf", "de") == "inf"
    assert _anzeige(auswahl, "nan", "de") == "nan"
