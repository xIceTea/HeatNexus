"""Nachträge der Gesamtzähler: festhalten, auflisten, den neuesten zurücknehmen."""

from __future__ import annotations

from datetime import date, timedelta
import json
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

HOST = "192.0.2.10"
STUNDEN = "/1/60/0/2/81/0"
KENNUNG = "SN1-60-0-2-81-0"


class Steuerung:
    """Ein echter Client an einer Anlage mit einem Zähler, dazu Koordinator und Schreibfolge."""

    def __init__(self, hass, monkeypatch, stand: str = "1200") -> None:
        """Ein angenommener PUT setzt den Stand, den die Anlage danach meldet."""
        from custom_components.heatnexus.client import WindhagerHttpClient, transport
        from custom_components.heatnexus.schreibfolge import Schreibfolge

        monkeypatch.setattr(transport, "NACHFASS_INTERVALL", 0)
        self.stand, self.status, self.nimmt_an, self.gesendet = stand, 200, True, []
        client = self.client = WindhagerHttpClient(HOST, "x")
        client._struktur = ["60", "60/0/9"]
        client._datapoint_lesen, client._put = self._lesen, self._put
        zaehler = {
            "type": "sensor",
            "id": KENNUNG,
            "device_id": "SN1-60-0",
            "device_name": "BioWIN",
            "oid": STUNDEN,
            "name": "Betriebsstunden",
            "unit": "h",
        }
        heute = zaehler | {"type": "zaehler_heute", "id": f"{KENNUNG}-heute"}
        self.koordinator = SimpleNamespace(
            hass=hass,
            host=HOST,
            label="Anlage A",
            client=client,
            data={"devices": [heute, zaehler], "oids": {STUNDEN: stand}},
            async_add_listener=lambda _ruf: lambda: None,
            async_update_listeners=lambda: None,
            nachfassen=lambda *_a, **_k: None,
        )
        Schreibfolge(self.koordinator)

    async def _lesen(self, _oid):
        return {"value": self.stand, "writeProt": False, "maxValue": "65534"}, 200

    async def _put(self, _url, rumpf, _oid):
        wert = json.loads(rumpf)["value"]
        self.gesendet.append(wert)
        if self.nimmt_an:
            self.stand = wert
        return self.status, ""

    async def nachtragen(self, wert: str, benutzer: str | None = None) -> None:
        from homeassistant.core import Context

        from custom_components.heatnexus.client.transport import schreibkontext

        with schreibkontext(Context(user_id=benutzer)):
            await self.client.update(STUNDEN, wert)


async def _starten(hass, steuerung):
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.befund.nachtraege import async_register_nachtraege
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(
        domain=DOMAIN, state=ConfigEntryState.LOADED, data={"systems": [{"host": HOST}]}
    )
    eintrag.add_to_hass(hass)
    steuerung.koordinator.config_entry = eintrag
    eintrag.runtime_data = {"coordinators": {HOST: steuerung.koordinator}}
    er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, KENNUNG, config_entry=eintrag, suggested_object_id="stunden"
    )
    async_register_nachtraege(hass)
    verwaltung = befund_holen(hass)
    await verwaltung.eintrag_starten(eintrag)
    return verwaltung, eintrag


@pytest.fixture
async def anlage(hass, monkeypatch):
    steuerung = Steuerung(hass, monkeypatch)
    verwaltung, eintrag = await _starten(hass, steuerung)
    sammler = next(iter(verwaltung.sammler.values()))
    yield SimpleNamespace(s=steuerung, sammler=sammler, eintrag=eintrag, verwaltung=verwaltung)
    await verwaltung.eintrag_stoppen(eintrag)


async def _ruf(client, **nachricht):
    await client.send_json_auto_id(nachricht)
    return await client.receive_json()


async def _liste(client):
    antwort = await _ruf(client, type="heatnexus/nachtraege")
    return antwort["result"]["zaehler"].get("sensor.stunden", [])


async def _zurueck(client, zeit):
    return await _ruf(
        client, type="heatnexus/nachtraege/zuruecknehmen", entity_id="sensor.stunden", zeit=zeit
    )


async def test_ein_nachtrag_steht_mit_zeit_benutzer_und_beiden_staenden_da(
    hass, hass_ws_client, hass_admin_user, anlage
):
    """Eine Automation trägt keinen Benutzer; der neueste Nachtrag steht zuerst."""
    await anlage.s.nachtragen("9400", hass_admin_user.id)
    await anlage.s.nachtragen("9500")
    neu, alt = await _liste(await hass_ws_client(hass))
    assert (neu["von"], neu["auf"], neu["benutzer"]) == (9400, 9500, None)
    assert (alt["von"], alt["auf"], alt["benutzer"]) == (1200, 9400, hass_admin_user.name)
    assert alt["zeit"] < neu["zeit"]
    assert neu["zurueck"] is None


async def test_ein_nachtrag_ohne_antwort_der_anlage_wird_festgehalten(hass, anlage):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    anlage.s.status = 502
    with pytest.raises(WindhagerWriteError):
        await anlage.s.nachtragen("9400")
    assert anlage.sammler.archiv.offener_nachtrag(STUNDEN)["sprung"] == 8200


async def test_die_entitaet_meldet_den_benutzer_des_dienstaufrufs(hass, anlage):
    from homeassistant.core import Context

    from custom_components.heatnexus.sensor import WindhagerGenericSensor

    beschreibung = anlage.s.koordinator.data["devices"][1]
    entity = WindhagerGenericSensor(anlage.s.koordinator, beschreibung)
    entity.async_set_context(Context(user_id="abc"))
    await entity.async_zaehler_nachtragen(9400)
    assert anlage.sammler.archiv.offener_nachtrag(STUNDEN)["benutzer"] == "abc"


async def test_die_ruecknahme_behaelt_gezaehltes_und_geht_je_nachtrag_einmal(
    hass, hass_ws_client, hass_admin_user, anlage
):
    await anlage.s.nachtragen("9400")
    anlage.s.stand = "9457"
    client = await hass_ws_client(hass)
    [nachtrag] = await _liste(client)

    antwort = await _zurueck(client, nachtrag["zeit"])
    assert antwort["success"], antwort
    assert anlage.s.stand == "1257"
    [erledigt] = antwort["result"]["zaehler"]["sensor.stunden"]
    assert erledigt["zurueck"] and erledigt["zurueck_benutzer"] == hass_admin_user.name
    assert anlage.s.koordinator.data["oids"][STUNDEN] == "1257"

    # Der Zähler läuft lange weiter: Der Stand passte wieder, zurückgenommen ist er trotzdem.
    anlage.s.stand = "9900"
    antwort = await _zurueck(client, nachtrag["zeit"])
    assert antwort["error"]["translation_key"] == "nachtrag_nicht_offen"
    assert anlage.s.gesendet == ["9400", "1257"]


async def test_zurueckgenommen_wird_der_neueste_zuerst(hass, hass_ws_client, anlage):
    await anlage.s.nachtragen("9400")
    await anlage.s.nachtragen("9500")
    client = await hass_ws_client(hass)
    neu, alt = await _liste(client)
    antwort = await _zurueck(client, alt["zeit"])
    assert antwort["error"]["translation_key"] == "nachtrag_nicht_offen"
    assert (await _zurueck(client, neu["zeit"]))["success"]
    assert (await _zurueck(client, alt["zeit"]))["success"]
    assert anlage.s.stand == "1200"


async def test_zwei_gleichzeitige_ruecknahmen_ziehen_den_sprung_einmal_ab(hass, anlage):
    import asyncio

    from homeassistant.core import Context

    from custom_components.heatnexus.befund.nachtraege import zuruecknehmen

    await anlage.s.nachtragen("1300")
    anlage.s.stand = "1500"
    zeit = anlage.sammler.archiv.offener_nachtrag(STUNDEN)["zeit"]
    ergebnisse = await asyncio.gather(
        *(zuruecknehmen(anlage.sammler, STUNDEN, zeit, Context()) for _ in range(2)),
        return_exceptions=True,
    )
    assert anlage.s.stand == "1400"
    assert [getattr(e, "translation_key", None) for e in ergebnisse] == [
        None,
        "nachtrag_nicht_offen",
    ]


async def test_ohne_administratorrechte_geht_weder_liste_noch_ruecknahme(
    hass, hass_ws_client, hass_read_only_access_token, anlage
):
    await anlage.s.nachtragen("9400")
    zeit = anlage.sammler.archiv.offener_nachtrag(STUNDEN)["zeit"]
    client = await hass_ws_client(hass, hass_read_only_access_token)
    antwort = await _zurueck(client, zeit)
    assert antwort["error"]["code"] == "unauthorized"
    assert (await _ruf(client, type="heatnexus/nachtraege"))["error"]["code"] == "unauthorized"
    assert anlage.s.stand == "9400"


async def test_nach_einem_neubeginn_des_zaehlers_bleibt_der_nachtrag_stehen(
    hass, hass_ws_client, anlage
):
    await anlage.s.nachtragen("9400")
    anlage.s.stand = "12"
    client = await hass_ws_client(hass)
    [nachtrag] = await _liste(client)
    fehler = (await _zurueck(client, nachtrag["zeit"]))["error"]
    assert fehler["translation_key"] == "nachtrag_passt_nicht"
    assert fehler["translation_placeholders"] | {"oid": ""} == {
        "oid": "",
        "stand": "12",
        "wert": "9400",
    }
    assert (await _liste(client))[0]["zurueck"] is None


@pytest.mark.parametrize("status", [200, 502])
async def test_die_ruecklesung_entscheidet_ob_der_nachtrag_zurueckgenommen_ist(
    hass, hass_ws_client, anlage, status
):
    """Ohne neuen Stand bleibt er zurücknehmbar, auch nach HTTP 200; mit ihm gilt er, auch nach 502."""
    await anlage.s.nachtragen("9400")
    anlage.s.status, anlage.s.nimmt_an = status, False
    client = await hass_ws_client(hass)
    [nachtrag] = await _liste(client)
    antwort = await _zurueck(client, nachtrag["zeit"])
    assert antwort["error"]["translation_key"] == "nachtrag_nicht_bestaetigt"
    assert (await _liste(client))[0]["zurueck"] is None
    anlage.s.nimmt_an = True
    assert (await _zurueck(client, nachtrag["zeit"]))["success"]
    assert anlage.s.stand == "1200"


async def test_nachtrag_und_ruecknahme_stehen_mit_benutzer_im_logbuch(
    hass, hass_ws_client, hass_admin_user, anlage, monkeypatch
):
    import homeassistant.components.logbook as logbook

    zeilen = []
    monkeypatch.setattr(
        logbook,
        "async_log_entry",
        lambda _hass, name, satz, _domain, context: zeilen.append((name, satz, context.user_id)),
    )
    hass.config.components.add("logbook")
    hass.config.language = "de"
    await anlage.s.nachtragen("9400", hass_admin_user.id)
    client = await hass_ws_client(hass)
    [nachtrag] = await _liste(client)
    await _zurueck(client, nachtrag["zeit"])
    assert zeilen == [
        ("BioWIN", "Betriebsstunden von 1200 h auf 9400 h nachgetragen", hass_admin_user.id),
        (
            "BioWIN",
            "Nachtrag bei Betriebsstunden rückgängig gemacht: von 9400 h auf 1200 h",
            hass_admin_user.id,
        ),
    ]


async def test_die_ruecknahme_aendert_die_laufzeit_je_tag_nicht(hass, anlage):
    """Tagesstände ziehen mit hinunter; einer, den der Nachtrag nie gehoben hat, bleibt stehen."""
    from homeassistant.core import Context
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import kessel
    from custom_components.heatnexus.befund.nachtraege import zuruecknehmen

    heute = dt_util.now().date()
    tage = [(heute - timedelta(days=n)).isoformat() for n in (3, 2, 1)]
    archiv = anlage.sammler.archiv
    archiv.tage_k["/1/60/0"] = {tage[1]: {"bh": 1180}, tage[2]: {"bh": 1195}}
    await anlage.s.nachtragen("9400")
    archiv.tage_k["/1/60/0"] |= {tage[0]: {"bh": 1170}, heute.isoformat(): {"bh": 9408}}
    await zuruecknehmen(
        anlage.sammler, STUNDEN, archiv.offener_nachtrag(STUNDEN)["zeit"], Context()
    )
    assert kessel.deltas(archiv.tage_kessel("/1/60/0", {}), "bh") == [None, 10, 15, 13]


async def test_nachtraege_ueberstehen_neustart_und_verfallen_nicht(hass, anlage):
    from custom_components.heatnexus.befund.archiv import Archiv

    await anlage.s.nachtragen("9400", "abc")
    archiv = Archiv.aus_dict(json.loads(json.dumps(anlage.sammler.archiv.als_dict())))
    archiv.kuerzen(date(2099, 1, 1))
    assert archiv.offener_nachtrag(STUNDEN) == anlage.sammler.archiv.offener_nachtrag(STUNDEN)
    kaputt = {"nachtraege": {STUNDEN: [{"zeit": "x", "vorher": 1, "sprung": -5}, None], "b": 3}}
    assert Archiv.aus_dict(kaputt).offener_nachtrag(STUNDEN) is None


async def test_mit_dem_eintrag_verschwinden_seine_nachtraege(hass, anlage):
    from custom_components.heatnexus.befund.laufzeit import eintrag_entfernt, speicher

    await anlage.s.nachtragen("9400")
    await anlage.verwaltung.eintrag_stoppen(anlage.eintrag)
    ablage = speicher(hass, anlage.eintrag.entry_id, HOST)
    assert STUNDEN in (await ablage.async_load())["nachtraege"]
    await eintrag_entfernt(hass, anlage.eintrag)
    assert await speicher(hass, anlage.eintrag.entry_id, HOST).async_load() is None


async def test_nachtraege_ziehen_mit_der_adresse_der_steuerung_um(hass, anlage):
    from custom_components.heatnexus.befund.laufzeit import speicher

    await anlage.s.nachtragen("9400")
    umzug = anlage.verwaltung.umzug(anlage.eintrag, HOST, "192.0.2.77")
    await umzug.kopieren()
    neu = await speicher(hass, anlage.eintrag.entry_id, "192.0.2.77").async_load()
    assert neu["nachtraege"][STUNDEN][0]["sprung"] == 8200


async def test_der_diagnose_export_nennt_keinen_benutzer(hass, anlage, hass_admin_user):
    from custom_components.heatnexus import diagnostics

    from .test_diagnostics import _coordinator

    await anlage.s.nachtragen("9400", hass_admin_user.id)
    koordinator = _coordinator()
    anlage.eintrag.runtime_data = {"name": "HeatNexus", "coordinators": {HOST: koordinator}}
    anlage.sammler.coordinator = koordinator
    export = await diagnostics.async_get_config_entry_diagnostics(hass, anlage.eintrag)
    text = json.dumps(export, default=str, ensure_ascii=False)
    assert hass_admin_user.id not in text
    assert hass_admin_user.name not in text
