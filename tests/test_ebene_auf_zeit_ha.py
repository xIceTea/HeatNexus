"""Ebene auf Zeit über WebSocket: Sitzung öffnen, auffrischen, schreiben, schließen, ablaufen lassen."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

from homeassistant.util import dt as dt_util
import pytest

from .anlagenkatalog import erkennen
from .conftest import requires_ha
from .test_ebene_auf_zeit import (
    ANLAGE,
    BETREIBER,
    HYSTERESE,
    KESSEL,
    _datapoint_wirft,
    _ohne_wartezeit,  # noqa: F401  (autouse)
    _put_nachbilden,
)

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
    uebernommen: list[tuple[str, str | None]] = []
    koordinator = SimpleNamespace(
        client=client, wert_uebernehmen=lambda oid, wert: uebernommen.append((oid, wert))
    )
    eintrag.runtime_data = {"coordinators": {"anlage": koordinator}}
    async_register_ebene_auf_zeit(hass)
    spiel.anfragen.clear()
    return SimpleNamespace(
        client=client,
        spiel=spiel,
        kennung=client._geraetekennung(KESSEL),
        eintrag=eintrag,
        uebernommen=uebernommen,
    )


async def _senden(ws, **nachricht) -> dict:
    await ws.send_json_auto_id(nachricht)
    return await ws.receive_json()


async def _oeffnen(hass, ws, kennung: str) -> dict:
    """Öffnen und das erste Lesen abwarten, das nach der Antwort weiterläuft."""
    antwort = await _senden(ws, type="heatnexus/service/oeffnen", geraet=kennung)
    await hass.data["heatnexus_ebene_auf_zeit"][kennung].aufgabe
    return antwort


def _anhalten(client):
    """Jede Menüanfrage wartet, bis der Test das Ereignis setzt."""
    import asyncio

    frei, abruf = asyncio.Event(), client._menue_abruf

    async def _haelt(url):
        await frei.wait()
        return await abruf(url)

    client._menue_abruf = _haelt
    return frei


async def test_oeffnen_auffrischen_und_nach_dem_schliessen_keine_anfrage(
    hass, hass_ws_client, anlage, monkeypatch
):
    from custom_components.heatnexus.client import ebene_auf_zeit

    ws = await hass_ws_client(hass)
    offen = await _oeffnen(hass, ws, anlage.kennung)
    assert offen["success"], offen
    assert offen["result"]["anzahl"]["service"] and offen["result"]["bereiche"]
    assert datetime.fromisoformat(offen["result"]["endet"]) > dt_util.utcnow()

    monkeypatch.setattr(ebene_auf_zeit, "AUFFRISCHEN_S", 0)
    ende = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert ende["success"] and ende["result"]["liest"] is False, "erst das Ende des Öffnens"
    anlage.spiel.anfragen.clear()
    gelesen = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert gelesen["success"], gelesen
    assert gelesen["result"]["stand"] and gelesen["result"]["liest"] is False
    sitzung = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].sitzung
    service = [n for n, m in sitzung._menues.items() if "service" in m.ebenen]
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
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].zuletzt -= RUHE_S + 1
    anlage.spiel.anfragen.clear()
    antwort = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert antwort["error"]["code"] == "keine_sitzung"
    assert not anlage.spiel.anfragen
    assert anlage.kennung not in hass.data["heatnexus_ebene_auf_zeit"]


async def test_schreiben_ueber_websocket_liest_zurueck(hass, hass_ws_client, anlage):
    ws = await hass_ws_client(hass)
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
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


async def test_service_und_werksebene_nur_fuer_administratoren(
    hass, hass_ws_client, hass_read_only_access_token, anlage
):
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    for ebene in ("service", "oem"):
        antwort = await _senden(
            ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung, ebene=ebene
        )
        assert not antwort["success"] and antwort["error"]["code"] == "unauthorized"
    assert not anlage.spiel.anfragen


async def _anmelden(hass, richtlinie=None) -> str:
    """Ein Zugang ohne Administratorrecht: ein gewöhnlicher Nutzer oder einer mit eigener Richtlinie."""
    from homeassistant.auth.const import GROUP_ID_USER
    from homeassistant.auth.models import Group
    from pytest_homeassistant_custom_component.common import CLIENT_ID, MockUser

    gruppe = await hass.auth.async_get_group(GROUP_ID_USER)
    if richtlinie is not None:
        gruppe = Group(name="Eigene", policy=richtlinie)
    nutzer = MockUser(groups=[gruppe]).add_to_hass(hass)
    token = await hass.auth.async_create_refresh_token(nutzer, CLIENT_ID)
    return hass.auth.async_create_access_token(token)


async def _betreiberwert(ws, kennung: str) -> dict:
    antwort = await _senden(ws, type="heatnexus/service/lesen", geraet=kennung, ebene="operate")
    werte = [w for b in antwort["result"]["bereiche"] for w in b["werte"]]
    return next(w for w in werte if w["oid"] == BETREIBER)


async def test_nur_leserecht_sieht_die_betreiberebene_und_stellt_nichts(
    hass, hass_ws_client, hass_read_only_access_token, anlage
):
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    geruest = await _senden(
        ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung, ebene="operate"
    )
    werte = [w for b in geruest["result"]["bereiche"] for w in b["werte"]]
    ungelesen = next(w for w in werte if w["oid"] == BETREIBER)
    assert (ungelesen["gelesen"], ungelesen["nur_lesen"]) == (False, "kein_recht")
    await hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].aufgabe
    wert = await _betreiberwert(ws, anlage.kennung)
    assert wert["wert"] is not None
    assert (wert["schreibbar"], wert["nur_lesen"]) == (False, "kein_recht")

    geschrieben = _put_nachbilden(anlage.client, anlage.spiel)
    antwort = await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=BETREIBER, wert=3
    )
    assert antwort["error"]["code"] == "kein_recht"
    assert not geschrieben and not anlage.uebernommen
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)


@pytest.mark.parametrize("steuern", [True, False])
async def test_eigene_richtlinie_zaehlt_je_entitaet(hass, hass_ws_client, anlage, steuern):
    """Hat die Adresse eine Entität, entscheidet deren Recht, nicht das für alle Entitäten."""
    from homeassistant.helpers import entity_registry as er

    entity_id = (
        er.async_get(hass)
        .async_get_or_create(
            "number", "heatnexus", anlage.client._kennung(BETREIBER), config_entry=anlage.eintrag
        )
        .entity_id
    )
    frei = entity_id if steuern else "number.andere"
    richtlinie = {
        "entities": {
            "entity_ids": {frei: {"read": True, "control": True}},
            "all": {"read": True},
        }
    }
    ws = await hass_ws_client(hass, await _anmelden(hass, richtlinie))
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    assert (await _betreiberwert(ws, anlage.kennung))["schreibbar"] is steuern

    _put_nachbilden(anlage.client, anlage.spiel)
    antwort = await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=BETREIBER, wert=3
    )
    assert antwort["success"] is steuern, antwort
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)


async def test_ohne_administrator_info_und_betreiber_lesen_und_stellen(
    hass, hass_ws_client, anlage
):
    """Wie am Bediengerät frei; Service, Werk und Aufnehmen bleiben gesperrt, auch in der offenen Sitzung."""
    ws = await hass_ws_client(hass, await _anmelden(hass))
    offen = await _oeffnen(hass, ws, anlage.kennung)
    assert offen["success"], offen
    assert set(offen["result"]["anzahl"]) == {"info", "operate"}
    betreiber = await _senden(
        ws, type="heatnexus/service/lesen", geraet=anlage.kennung, ebene="operate"
    )
    werte = [w for b in betreiber["result"]["bereiche"] for w in b["werte"]]
    assert werte and not any("aufnahme" in w for w in werte), "Aufnehmen sieht nur ein Admin"

    _put_nachbilden(anlage.client, anlage.spiel)
    gestellt = await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=BETREIBER, wert=3
    )
    assert gestellt["success"], gestellt
    assert gestellt["result"]["geschrieben"] and gestellt["result"]["bestaetigt"]
    assert anlage.uebernommen == [(BETREIBER, "3")], "die Entität zieht nach"

    for art, felder in (
        ("lesen", {"ebene": "service"}),
        ("schreiben", {"oid": HYSTERESE, "wert": -6}),
        ("aufnehmen", {"oid": BETREIBER, "an": True}),
    ):
        antwort = await _senden(
            ws, type=f"heatnexus/service/{art}", geraet=anlage.kennung, **felder
        )
        assert antwort["error"]["code"] == "unauthorized", art
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_schreiben_steht_im_logbuch(hass, hass_ws_client, anlage, monkeypatch):
    import homeassistant.components.logbook as logbook

    eintraege = []
    monkeypatch.setattr(logbook, "async_log_entry", lambda *a, **k: eintraege.append(a))
    hass.config.components.add("logbook")
    ws = await hass_ws_client(hass)
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    _put_nachbilden(anlage.client, anlage.spiel)
    await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=HYSTERESE, wert=-6
    )
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]
    assert len(eintraege) == 1
    assert eintraege[0][2].endswith("from 0 K to \u22126 K")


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
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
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


async def test_ohne_ruecklesung_zieht_die_entitaet_nicht_nach(hass, hass_ws_client, anlage):
    """N3: Scheitern alle Rücklesungen, bleibt der Bestand des Koordinators unberührt."""
    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    _put_nachbilden(anlage.client, anlage.spiel)
    _datapoint_wirft(anlage.client, 100)
    antwort = await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=HYSTERESE, wert=-6
    )
    assert antwort["result"]["bestaetigt"] is False
    assert antwort["result"]["wert"]["unbestaetigt"] is True
    assert anlage.uebernommen == []
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)


async def test_schliessen_waehrend_des_schreibens_liefert_das_ergebnis(
    hass, hass_ws_client, anlage
):
    import asyncio

    ws = await hass_ws_client(hass)
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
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
    hass, hass_ws_client, anlage, monkeypatch, enable_custom_integrations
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
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    assert await hass.config_entries.async_unload(anlage.eintrag.entry_id)
    anlage.spiel.anfragen.clear()
    antwort = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert antwort["error"]["code"] == "keine_sitzung"
    assert not anlage.spiel.anfragen


async def test_oeffnen_nach_dem_ablauf_oeffnet_neu(hass, hass_ws_client, anlage):
    from custom_components.heatnexus.ebene_auf_zeit import RUHE_S

    ws = await hass_ws_client(hass)
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    alt = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    alt.zuletzt -= RUHE_S + 1
    antwort = await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung)
    assert antwort["success"], antwort
    assert hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung] is not alt
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_jede_neue_sitzung_zaehlt_als_oeffnung_des_tages(hass, hass_ws_client, anlage):
    """Nur eine neue Sitzung liest alle Menüs; ein zweites Öffnen hängt sich an die laufende."""
    from datetime import timedelta

    from custom_components.heatnexus.ebene_auf_zeit import oeffnungen_heute

    def heute() -> int:
        return oeffnungen_heute(hass, anlage.eintrag.entry_id, anlage.client.host)

    ws = await hass_ws_client(hass)
    assert heute() == 0
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    assert heute() == 1
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    assert heute() == 2
    zaehler = hass.data["heatnexus_ebene_auf_zeit_oeffnungen"]
    schluessel = (anlage.eintrag.entry_id, anlage.client.host)
    zaehler[schluessel] = (dt_util.now().date() - timedelta(days=1), 5)
    assert heute() == 0, "der Zähler von gestern gilt heute nicht"
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)


async def test_hoechstdauer_und_verlaengern(hass, hass_ws_client, anlage):
    import time

    from custom_components.heatnexus.ebene_auf_zeit import LAENGSTENS_S

    ws = await hass_ws_client(hass)
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    offen = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    offen.begonnen -= LAENGSTENS_S - 60
    verlaengert = await _senden(ws, type="heatnexus/service/verlaengern", geraet=anlage.kennung)
    assert verlaengert["success"], verlaengert
    assert offen.begonnen > time.monotonic() - 5

    offen.begonnen -= LAENGSTENS_S + 1
    offen.zuletzt = time.monotonic()
    antwort = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert antwort["error"]["code"] == "keine_sitzung"
    assert anlage.kennung not in hass.data["heatnexus_ebene_auf_zeit"]


async def test_antworten_nennen_den_rest_in_sekunden_statt_der_uhrzeit(
    hass, hass_ws_client, anlage
):
    from custom_components.heatnexus.ebene_auf_zeit import LAENGSTENS_S, RUHE_S

    ws = await hass_ws_client(hass)
    offen = (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["result"]
    assert "jetzt" not in offen
    assert RUHE_S - 5 < offen["rest_s"] <= RUHE_S
    assert LAENGSTENS_S - 5 < offen["rest_spaetestens_s"] <= LAENGSTENS_S

    hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].begonnen -= LAENGSTENS_S - 600
    gelesen = (await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung))["result"]
    assert 595 < gelesen["rest_spaetestens_s"] <= 600
    assert gelesen["rest_s"] == gelesen["rest_spaetestens_s"], "die Höchstdauer begrenzt die Ruhe"

    verlaengert = await _senden(ws, type="heatnexus/service/verlaengern", geraet=anlage.kennung)
    assert LAENGSTENS_S - 5 < verlaengert["result"]["rest_spaetestens_s"] <= LAENGSTENS_S
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_werksebene_schreiben_ueber_websocket_ist_nur_lesbar(hass, hass_ws_client, anlage):
    ws = await hass_ws_client(hass)
    offen = await _oeffnen(hass, ws, anlage.kennung)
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


async def test_oeffnen_antwortet_vor_dem_lesen_mit_dem_geruest(hass, hass_ws_client, anlage):
    frei = _anhalten(anlage.client)
    ws = await hass_ws_client(hass)
    offen = await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung)
    assert offen["success"], offen
    ergebnis = offen["result"]
    assert ergebnis["liest"] is True and ergebnis["fehler"] is None
    assert ergebnis["fortschritt"] == {"gelesen": 0, "menues": None}
    werte = [w for b in ergebnis["bereiche"] for w in b["werte"]]
    assert werte and all(w["wert"] is None and not w["schreibbar"] for w in werte)
    assert not anlage.spiel.anfragen

    zwischen = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert zwischen["success"] and zwischen["result"]["liest"] is True
    frei.set()
    await hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].aufgabe
    fertig = (
        await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung, ebene="service")
    )["result"]
    menues = len(anlage.spiel.funktionen[KESSEL]["menus"])
    assert fertig["liest"] is False
    assert fertig["fortschritt"] == {"gelesen": menues, "menues": menues}
    assert any(w["schreibbar"] for b in fertig["bereiche"] for w in b["werte"])
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_oeffnen_antwortet_mit_der_gewaehlten_ebene(hass, hass_ws_client, anlage):
    """Beim Wechsel des Geräts bleibt die Ebene stehen; die erste Antwort bringt schon ihr Gerüst."""
    ws = await hass_ws_client(hass)
    offen = await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung, ebene="oem")
    assert offen["success"], offen
    ergebnis = offen["result"]
    assert ergebnis["ebene"] == "oem"
    werte = [w for b in ergebnis["bereiche"] for w in b["werte"]]
    assert werte and {w["ebene"] for w in werte} == {"oem"}
    await hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].aufgabe
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_schliessen_waehrend_des_lesens_beendet_die_anfragen(hass, hass_ws_client, anlage):
    import asyncio
    import contextlib

    frei = _anhalten(anlage.client)
    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    offen = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]
    with contextlib.suppress(asyncio.CancelledError):
        await offen.aufgabe
    assert offen.aufgabe.cancelled()
    frei.set()
    await hass.async_block_till_done()
    assert not anlage.spiel.anfragen


async def test_neue_verbindung_haengt_sich_an_das_laufende_lesen(hass, hass_ws_client, anlage):
    frei = _anhalten(anlage.client)
    erste = await hass_ws_client(hass)
    assert (await _senden(erste, type="heatnexus/service/oeffnen", geraet=anlage.kennung))[
        "success"
    ]
    offen = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    await erste.close()
    await hass.async_block_till_done()
    assert offen.liest(), "der Abbruch der Verbindung beendet das Lesen nicht"

    zweite = await hass_ws_client(hass)
    antwort = await _senden(zweite, type="heatnexus/service/oeffnen", geraet=anlage.kennung)
    assert antwort["success"] and antwort["result"]["liest"] is True
    assert hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung] is offen
    frei.set()
    await offen.aufgabe
    wurzel = [url for url, _ in anlage.spiel.anfragen if url == f"/api/1.0/lookup{KESSEL}"]
    assert len(wurzel) == 1, "die zweite Verbindung beginnt nicht von vorn"
    assert (await _senden(zweite, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


@pytest.mark.parametrize(
    ("antwort", "code"), [((None, 404), "ohne_menues"), (RuntimeError("kaputt"), "nicht_lesbar")]
)
async def test_gescheitertes_lesen_steht_in_jeder_antwort(
    hass, hass_ws_client, anlage, antwort, code
):
    async def _menue_abruf(_url):
        if isinstance(antwort, Exception):
            raise antwort
        return antwort

    anlage.client._menue_abruf = _menue_abruf
    ws = await hass_ws_client(hass)
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    gelesen = await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert gelesen["success"], gelesen
    assert gelesen["result"]["fehler"] == code and gelesen["result"]["liest"] is False
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


def _letztes_menue_weg(anlage) -> tuple[str, dict]:
    """Das letzte Menü scheitert, bis der Test `kaputt["an"]` löscht."""
    import aiohttp

    letztes = max(anlage.spiel.funktionen[KESSEL]["menus"], key=int)
    abruf, kaputt = anlage.client._menue_abruf, {"an": True}

    async def _menue_abruf(url):
        if kaputt["an"] and url.partition("?")[0].endswith(f"{KESSEL}/{letztes}"):
            raise aiohttp.ClientError("weg")
        return await abruf(url)

    anlage.client._menue_abruf = _menue_abruf
    return letztes, kaputt


@pytest.mark.parametrize("befehl", ["lesen", "oeffnen"])
async def test_gescheitertes_lesen_liest_die_fehlenden_menues_nach(
    hass, hass_ws_client, anlage, befehl
):
    from custom_components.heatnexus.client.ebene_auf_zeit import AUFFRISCHEN_S

    letztes, kaputt = _letztes_menue_weg(anlage)
    menues = len(anlage.spiel.funktionen[KESSEL]["menus"])
    ws = await hass_ws_client(hass)
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    offen = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    stand = (await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung))["result"]
    assert stand["fehler"] == "nicht_erreichbar" and stand["liest"] is False, "die Meldung steht"

    kaputt["an"] = False
    anlage.spiel.anfragen.clear()
    if befehl == "lesen":
        offen.gescheitert -= AUFFRISCHEN_S  # die nächste Auffrischung ist fällig
    antwort = (await _senden(ws, type=f"heatnexus/service/{befehl}", geraet=anlage.kennung))[
        "result"
    ]
    assert antwort["liest"] is True and antwort["fehler"] is None
    await offen.aufgabe
    fertig = (await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung))["result"]
    assert fertig["fehler"] is None
    assert fertig["fortschritt"] == {"gelesen": menues, "menues": menues}
    assert {url.partition("?")[0] for url, _ in anlage.spiel.anfragen} == {
        f"/api/1.0/lookup{KESSEL}/{letztes}"
    }
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_zeitgrenze_ueber_websocket_steht_in_der_antwort(
    hass, hass_ws_client, anlage, monkeypatch
):
    import asyncio

    from custom_components.heatnexus.client import ebene_auf_zeit

    monkeypatch.setattr(ebene_auf_zeit, "LESEN_MAX_S", 0.05)
    _anhalten(anlage.client)  # keine Menüanfrage kommt je zurück
    ws = await hass_ws_client(hass)
    assert (await _senden(ws, type="heatnexus/service/oeffnen", geraet=anlage.kennung))["success"]
    offen = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    await asyncio.wait_for(asyncio.shield(offen.aufgabe), 5)
    antwort = (await _senden(ws, type="heatnexus/service/lesen", geraet=anlage.kennung))["result"]
    assert antwort["fehler"] == "zeitueberschreitung" and antwort["liest"] is False
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


@pytest.mark.parametrize("scheitert", [False, True])
async def test_ende_des_ersten_lesens_wartet_nicht_aufs_auffrischen(
    hass, hass_ws_client, anlage, monkeypatch, scheitert
):
    import asyncio

    from custom_components.heatnexus.client import ebene_auf_zeit

    if scheitert:
        _letztes_menue_weg(anlage)
    ws = await hass_ws_client(hass)
    assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
    monkeypatch.setattr(ebene_auf_zeit, "AUFFRISCHEN_S", 0)  # jedes gelesene Menü ist fällig
    frei = _anhalten(anlage.client)
    lesen = {"type": "heatnexus/service/lesen", "geraet": anlage.kennung}
    ende = (await asyncio.wait_for(_senden(ws, **lesen), 2))["result"]
    assert ende["liest"] is False
    assert ende["fehler"] == ("nicht_erreichbar" if scheitert else None)

    anlage.spiel.anfragen.clear()
    frei.set()
    assert (await _senden(ws, **lesen))["success"]
    sitzung = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung].sitzung
    service = [n for n, m in sitzung._menues.items() if "service" in m.ebenen]
    assert len(anlage.spiel.anfragen) == len(service), "die nächste Anfrage frischt auf"
    assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]


async def test_schliessen_beendet_nur_die_eigene_ansicht(hass, hass_ws_client, anlage):
    erste, zweite = await hass_ws_client(hass), await hass_ws_client(hass)
    assert (await _oeffnen(hass, erste, anlage.kennung))["success"]
    assert (await _senden(zweite, type="heatnexus/service/oeffnen", geraet=anlage.kennung))[
        "success"
    ]
    offen = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    assert (await _senden(erste, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]
    assert hass.data["heatnexus_ebene_auf_zeit"].get(anlage.kennung) is offen
    gelesen = await _senden(zweite, type="heatnexus/service/lesen", geraet=anlage.kennung)
    assert gelesen["success"], gelesen

    dritte = await hass_ws_client(hass)
    assert (await _senden(dritte, type="heatnexus/service/lesen", geraet=anlage.kennung))["success"]
    await dritte.close()
    await hass.async_block_till_done()
    assert hass.data["heatnexus_ebene_auf_zeit"].get(anlage.kennung) is offen, (
        "Abriss schließt nicht"
    )
    assert (await _senden(zweite, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
        "success"
    ]
    assert anlage.kennung not in hass.data["heatnexus_ebene_auf_zeit"], (
        "die letzte Ansicht schließt"
    )


async def test_entladen_haengt_einen_haken_je_eintrag_an(hass, hass_ws_client, anlage):
    ws = await hass_ws_client(hass)
    vorher = len(anlage.eintrag._on_unload or [])
    for _ in range(3):
        assert (await _oeffnen(hass, ws, anlage.kennung))["success"]
        assert (await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung))[
            "success"
        ]
    assert len(anlage.eintrag._on_unload or []) == vorher + 1


def test_logbuch_zeigt_unendlich_als_text():
    from custom_components.heatnexus.client.ebene_auf_zeit import anzeige

    auswahl = {"art": "auswahl", "auswahl": [{"wert": 0, "text": "Aus"}]}
    assert anzeige(auswahl, "inf", "de") == "inf"
    assert anzeige(auswahl, "nan", "de") == "nan"
    assert anzeige(auswahl, "0", "de") == "Aus"


def test_logbuch_schreibt_zahlen_mit_echtem_minus_und_schritt():
    from custom_components.heatnexus.client.ebene_auf_zeit import anzeige

    zahl = {"art": "zahl", "schritt": 0.5, "einheit": "K"}
    assert anzeige(zahl, "-2.5", "de") == "\u22122,5 K"
    assert anzeige(zahl, "-0", "en") == "0.0 K"
    assert anzeige({**zahl, "schritt": 1.0}, "21", "en") == "21 K"


async def test_neu_lesen_liest_nur_die_menues_des_bereichs_und_sperrt_kurz(
    hass, hass_ws_client, hass_read_only_access_token, anlage
):
    """„Neu lesen“ auch ohne Administrator auf der Infoebene; ein zweiter Druck fragt die Anlage nicht."""
    from custom_components.heatnexus.ebene_auf_zeit import NACHLESEN_S

    ws = await hass_ws_client(hass, hass_read_only_access_token)
    offen = await _oeffnen(hass, ws, anlage.kennung)
    bereich = offen["result"]["bereiche"][0]
    sitzung = hass.data["heatnexus_ebene_auf_zeit"][anlage.kennung]
    menues = {
        n
        for n, m in sitzung.sitzung._menues.items()
        if m.oids & {w["oid"] for w in bereich["werte"]}
    }
    assert menues and len(menues) < len(sitzung.sitzung._menues)

    anlage.spiel.anfragen.clear()
    antwort = await _senden(
        ws,
        type="heatnexus/service/lesen",
        geraet=anlage.kennung,
        ebene="info",
        bereich=bereich["name"] or "",
    )
    assert antwort["success"], antwort
    assert antwort["result"]["nachgelesen"] is not None
    gelesen = {pfad.split("?")[0].rsplit("/", 1)[-1] for pfad, _ in anlage.spiel.anfragen}
    assert gelesen == menues, "nur die Menüs des gezeigten Bereichs"

    anlage.spiel.anfragen.clear()
    await _senden(
        ws, type="heatnexus/service/lesen", geraet=anlage.kennung, ebene="info", bereich=""
    )
    assert not anlage.spiel.anfragen, f"innerhalb von {NACHLESEN_S} s fragt es die Anlage nicht"
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)


async def test_ohne_ruecklesung_liest_der_naechste_durchlauf_die_adresse(
    hass, hass_ws_client, anlage
):
    """Ein angenommener, unbestätigter Wert wartet nicht auf den Takt seiner Entität."""
    client = anlage.client
    client.register_poll_oid(HYSTERESE)
    client._rest.discard(HYSTERESE)
    ws = await hass_ws_client(hass)
    await _oeffnen(hass, ws, anlage.kennung)
    _put_nachbilden(client, anlage.spiel)
    _datapoint_wirft(client, 100)
    antwort = await _senden(
        ws, type="heatnexus/service/schreiben", geraet=anlage.kennung, oid=HYSTERESE, wert=-6
    )
    assert antwort["result"]["geschrieben"] is True and antwort["result"]["bestaetigt"] is False
    assert HYSTERESE in client._rest
    await _senden(ws, type="heatnexus/service/schliessen", geraet=anlage.kennung)
