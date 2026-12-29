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
        client.geraeteinfo = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
        client._datapoint_lesen, client._put = self._lesen, self._put
        client.register_poll_oid(STUNDEN)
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

    def abrufen(self, sammler, stand: str) -> None:
        """Ein Durchlauf des Abrufs liest `stand`, danach hören die Zuhörer davon."""
        self.stand = stand
        self.client._gelesenes_uebernehmen([(STUNDEN, stand)])
        self.koordinator.data["oids"][STUNDEN] = stand
        sammler._abgerufen()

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


def _zaehler(hass, anlage, benutzer: str | None):
    from homeassistant.core import Context

    from custom_components.heatnexus.sensor import WindhagerGenericSensor

    beschreibung = anlage.s.koordinator.data["devices"][1]
    entity = WindhagerGenericSensor(anlage.s.koordinator, beschreibung)
    entity.hass = hass
    entity.async_set_context(Context(user_id=benutzer))
    return entity


async def test_die_entitaet_meldet_den_benutzer_des_dienstaufrufs(hass, anlage, hass_admin_user):
    await _zaehler(hass, anlage, hass_admin_user.id).async_zaehler_nachtragen(9400)
    assert anlage.sammler.archiv.offener_nachtrag(STUNDEN)["benutzer"] == hass_admin_user.id


@pytest.mark.parametrize("felder", [{"wert": 9400}, {"dazu": 8200}])
async def test_nur_ein_administrator_traegt_nach(hass, anlage, hass_read_only_user, felder):
    """Zurücknehmen darf auch nur er; ein gelöschter Benutzer zählt wie einer ohne Recht."""
    from homeassistant.exceptions import Unauthorized

    for benutzer in (hass_read_only_user.id, "geloescht"):
        with pytest.raises(Unauthorized):
            await _zaehler(hass, anlage, benutzer).async_zaehler_nachtragen(**felder)
    assert anlage.s.gesendet == []


async def test_eine_automation_traegt_ohne_benutzer_nach(hass, anlage):
    await _zaehler(hass, anlage, None).async_zaehler_nachtragen(9400)
    assert anlage.s.gesendet == ["9400"]


async def test_die_ruecknahme_behaelt_gezaehltes_und_geht_je_nachtrag_einmal(
    hass, hass_ws_client, hass_admin_user, anlage
):
    await anlage.s.nachtragen("9400")
    anlage.s.stand = "9402"
    client = await hass_ws_client(hass)
    [nachtrag] = await _liste(client)

    antwort = await _zurueck(client, nachtrag["zeit"])
    assert antwort["success"], antwort
    assert anlage.s.stand == "1202"
    [erledigt] = antwort["result"]["zaehler"]["sensor.stunden"]
    assert erledigt["zurueck"] and erledigt["zurueck_benutzer"] == hass_admin_user.name
    assert anlage.s.koordinator.data["oids"][STUNDEN] == "1202"

    # Der Zähler läuft lange weiter: Der Stand passte wieder, zurückgenommen ist er trotzdem.
    anlage.s.stand = "9900"
    antwort = await _zurueck(client, nachtrag["zeit"])
    assert antwort["error"]["translation_key"] == "nachtrag_nicht_offen"
    assert anlage.s.gesendet == ["9400", "1202"]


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
    anlage.s.stand = "1302"
    zeit = anlage.sammler.archiv.offener_nachtrag(STUNDEN)["zeit"]
    ergebnisse = await asyncio.gather(
        *(zuruecknehmen(anlage.sammler, STUNDEN, zeit, Context()) for _ in range(2)),
        return_exceptions=True,
    )
    assert anlage.s.stand == "1202"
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
    """Ohne neuen Stand bleibt die Rücknahme ungeklärt, auch nach HTTP 200; mit ihm gilt sie, auch nach 502."""
    await anlage.s.nachtragen("9400")
    anlage.s.status, anlage.s.nimmt_an = status, False
    client = await hass_ws_client(hass)
    [nachtrag] = await _liste(client)
    antwort = await _zurueck(client, nachtrag["zeit"])
    assert antwort["error"]["translation_key"] == "nachtrag_nicht_bestaetigt"
    assert (await _liste(client))[0]["zurueck"] is None
    antwort = await _zurueck(client, nachtrag["zeit"])
    assert antwort["error"]["translation_key"] == "nachtrag_ungeklaert"
    assert anlage.s.gesendet == ["9400", "1200"]
    anlage.s.abrufen(anlage.sammler, "1201")
    assert (await _liste(client))[0]["zurueck"]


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


# ---------------------------------------------------------------------------
# Eine Rücknahme zieht höchstens einmal ab
# ---------------------------------------------------------------------------
def _abgelegt(hass_storage, sammler) -> dict:
    return hass_storage[sammler._store.key]["data"]


async def _zuruecknehmen(sammler) -> str | None:
    """Den neuesten offenen Nachtrag zurücknehmen; zurück kommt der Schlüssel der Absage."""
    from homeassistant.core import Context

    from custom_components.heatnexus.befund.nachtraege import zuruecknehmen
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    zeit = sammler.archiv.nachtraege[STUNDEN][-1]["zeit"]
    try:
        await zuruecknehmen(sammler, STUNDEN, zeit, Context(user_id="abc"))
    except WindhagerWriteError as fehler:
        return fehler.translation_key
    return None


async def _neustart(hass, monkeypatch, anlage, stand: str, still: bool = False):
    """Neuer Client und neuer Sammler auf dem gespeicherten Archiv; `still` lädt ohne Werte."""
    await anlage.verwaltung.eintrag_stoppen(anlage.eintrag)
    neu = Steuerung(hass, monkeypatch, stand)
    if still:
        neu.koordinator.data["oids"] = {}
    neu.koordinator.config_entry = anlage.eintrag
    anlage.eintrag.runtime_data = {"coordinators": {HOST: neu.koordinator}}
    await anlage.verwaltung.eintrag_starten(anlage.eintrag)
    anlage.s, anlage.sammler = neu, next(iter(anlage.verwaltung.sammler.values()))


async def test_vor_dem_schreiben_steht_der_beginn_der_ruecknahme_im_speicher(
    hass, hass_storage, anlage
):
    await anlage.s.nachtragen("9400")
    put, gesehen = anlage.s.client._put, []

    async def mitlesen(*angaben):
        gesehen.append(json.loads(json.dumps(_abgelegt(hass_storage, anlage.sammler))))
        return await put(*angaben)

    anlage.s.client._put = mitlesen
    assert await _zuruecknehmen(anlage.sammler) is None
    begonnen = gesehen[0]["nachtraege"][STUNDEN][0]["begonnen"]
    assert (begonnen["stand"], begonnen["ziel"]) == (9400, 1200)
    assert "begonnen" not in anlage.sammler.archiv.nachtraege[STUNDEN][0]


async def test_ohne_gesicherten_beginn_wird_nichts_geschrieben(hass, anlage, monkeypatch):
    """Einen Schreibfehler der Platte meldet Home Assistant nur im Protokoll."""
    await anlage.s.nachtragen("9400")
    await hass.async_block_till_done()

    async def verloren(_daten):
        return None

    monkeypatch.setattr(anlage.sammler._store, "async_save", verloren)
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_nicht_gesichert"
    assert anlage.s.gesendet == ["9400"]
    assert "begonnen" not in anlage.sammler.archiv.offener_nachtrag(STUNDEN)


@pytest.mark.parametrize("still", [False, True])
async def test_nach_einem_neustart_zieht_ein_zweiter_versuch_nicht_noch_einmal_ab(
    hass, anlage, monkeypatch, still
):
    await anlage.s.nachtragen("1300")
    anlage.s.abrufen(anlage.sammler, "1301")
    anlage.s.nimmt_an = False
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_nicht_bestaetigt"

    await _neustart(hass, monkeypatch, anlage, "1302", still)
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_ungeklaert"
    assert anlage.s.gesendet == []

    anlage.s.abrufen(anlage.sammler, "1202")
    nachtrag = anlage.sammler.archiv.nachtraege[STUNDEN][0]
    assert nachtrag["zurueck_benutzer"] == "abc"
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_nicht_offen"
    assert anlage.s.gesendet == []


def _eine_stunde_spaeter(monkeypatch) -> None:
    from custom_components.heatnexus.client import transport

    spaeter = transport.time.monotonic() + transport.NACHTRAG_GILT_S + 1
    monkeypatch.setattr(transport.time, "monotonic", lambda: spaeter)


@pytest.mark.parametrize("neustart", [False, True])
@pytest.mark.parametrize("stand", ["9400", "9401", "5"])
async def test_nach_einer_stunde_verfaellt_die_ungeklaerte_ruecknahme(
    hass, anlage, monkeypatch, stand, neustart
):
    """Auch beim alten Stand: Die Anlage kann sie ausgeführt und den Sprung seither gezählt haben."""
    await anlage.s.nachtragen("9400")
    anlage.s.nimmt_an = False
    await _zuruecknehmen(anlage.sammler)
    if neustart:
        await _neustart(hass, monkeypatch, anlage, "9400")
    anlage.s.abrufen(anlage.sammler, stand)
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_ungeklaert", "vor Ablauf"

    _eine_stunde_spaeter(monkeypatch)
    anlage.s.client._gelesenes_uebernehmen([(STUNDEN, None)])
    assert anlage.sammler.archiv.begonnene_ruecknahme(STUNDEN), "ohne gelesenen Wert"
    anlage.s.abrufen(anlage.sammler, stand)
    anlage.s.nimmt_an, anlage.s.gesendet = True, []
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_nicht_offen"
    assert anlage.s.gesendet == []

    await anlage.s.nachtragen("9500")
    assert await _zuruecknehmen(anlage.sammler) is None
    assert anlage.s.stand == stand


@pytest.mark.parametrize(("stand", "aelterer_offen"), [("9500", True), ("5", False)])
async def test_mit_der_ungeklaerten_ruecknahme_faellt_auch_der_neubeginn_auf(
    hass, anlage, monkeypatch, stand, aelterer_offen
):
    await anlage.s.nachtragen("9400")
    await anlage.s.nachtragen("9500")
    anlage.s.nimmt_an = False
    await _zuruecknehmen(anlage.sammler)
    _eine_stunde_spaeter(monkeypatch)
    # Ein kleinerer Stand gilt erst mit der zweiten Lesung.
    anlage.s.abrufen(anlage.sammler, stand)
    anlage.s.abrufen(anlage.sammler, stand)
    aelter, neuer = anlage.sammler.archiv.nachtraege[STUNDEN]
    assert "verfallen" in neuer and "begonnen" not in neuer
    assert ("verfallen" not in aelter) is aelterer_offen


async def test_waehrend_einer_offenen_ruecknahme_geht_kein_neuer_nachtrag(
    hass, anlage, monkeypatch
):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    await anlage.s.nachtragen("9400")
    anlage.s.nimmt_an = False
    await _zuruecknehmen(anlage.sammler)
    anlage.s.nimmt_an, anlage.s.gesendet = True, []
    with pytest.raises(WindhagerWriteError) as absage:
        await anlage.s.nachtragen("9500")
    assert absage.value.translation_key == "nachtrag_ungeklaert"
    assert anlage.s.gesendet == []

    _eine_stunde_spaeter(monkeypatch)
    await anlage.s.nachtragen("9500")
    alt, neu = anlage.sammler.archiv.nachtraege[STUNDEN]
    assert "verfallen" in alt and "verfallen" not in neu


async def test_ein_abbruch_beim_sichern_laesst_die_ruecknahme_offen(
    hass, hass_storage, anlage, monkeypatch
):
    import asyncio

    await anlage.s.nachtragen("9400")
    await hass.async_block_till_done()
    haengt = asyncio.Event()

    async def warten(_daten):
        haengt.set()
        await asyncio.Event().wait()

    with monkeypatch.context() as m:
        m.setattr(anlage.sammler._store, "async_save", warten)
        aufgabe = asyncio.ensure_future(_zuruecknehmen(anlage.sammler))
        await haengt.wait()
        aufgabe.cancel()
        with pytest.raises(asyncio.CancelledError):
            await aufgabe
    assert "begonnen" not in anlage.sammler.archiv.offener_nachtrag(STUNDEN)
    assert anlage.s.gesendet == ["9400"]
    assert await _zuruecknehmen(anlage.sammler) is None
    assert anlage.s.stand == "1200"


async def test_der_erste_abruf_nach_dem_neustart_gilt_nicht_als_neubeginn(
    hass, anlage, monkeypatch
):
    """Die Anlage hat die Rücknahme ausgeführt, Home Assistant startet vor dem Verbuchen neu."""
    from custom_components.heatnexus.befund.laufzeit import ruecknahmen_vormerken
    from custom_components.heatnexus.sensor import WindhagerAbleitungSensor

    await anlage.s.nachtragen("9400")
    anlage.s.nimmt_an = False
    await _zuruecknehmen(anlage.sammler)
    await anlage.verwaltung.eintrag_stoppen(anlage.eintrag)

    neu = Steuerung(hass, monkeypatch, "1200")
    neu.koordinator.config_entry = anlage.eintrag
    await ruecknahmen_vormerken(hass, anlage.eintrag.entry_id, HOST, neu.client)
    werte = neu.koordinator.data["oids"]
    entity = WindhagerAbleitungSensor(neu.koordinator, neu.koordinator.data["devices"][0])
    monkeypatch.setattr(entity, "async_write_ha_state", lambda: None)

    def abrufen() -> None:
        neu.client._gelesenes_uebernehmen([(STUNDEN, neu.stand)])
        werte[STUNDEN] = neu.client._letzte_werte.get(STUNDEN)
        entity._handle_coordinator_update()

    abrufen()
    assert werte[STUNDEN] is None and STUNDEN in neu.client._rest
    entity._basis, entity._marke = 9390.0, entity._bezugsmarke
    nachgetragen = neu.client.nach_dem_nachtrag

    def melden(oid, sprung, *angaben):
        entity.zaehler_nachgetragen(neu.koordinator, oid, sprung)
        nachgetragen(oid, sprung, *angaben)

    neu.client.nach_dem_nachtrag = melden
    anlage.eintrag.runtime_data = {"coordinators": {HOST: neu.koordinator}}
    await anlage.verwaltung.eintrag_starten(anlage.eintrag)
    abrufen()
    assert (werte[STUNDEN], entity.native_value) == ("1200", 10)
    sammler = next(iter(anlage.verwaltung.sammler.values()))
    assert "zurueck" in sammler.archiv.nachtraege[STUNDEN][0]


async def test_nach_einer_absage_der_anlage_ist_der_nachtrag_wieder_offen(
    hass, hass_storage, anlage
):
    await anlage.s.nachtragen("9400")
    anlage.s.status, anlage.s.nimmt_an = 409, False
    assert await _zuruecknehmen(anlage.sammler) == "wert_abgelehnt"
    assert "begonnen" not in _abgelegt(hass_storage, anlage.sammler)["nachtraege"][STUNDEN][0]
    anlage.s.status, anlage.s.nimmt_an = 200, True
    assert await _zuruecknehmen(anlage.sammler) is None
    assert anlage.s.stand == "1200"


async def test_nachtrag_und_ruecknahme_stehen_sofort_im_speicher(hass, hass_storage, anlage):
    await anlage.s.nachtragen("9400")
    await hass.async_block_till_done()
    assert _abgelegt(hass_storage, anlage.sammler)["nachtraege"][STUNDEN][0]["sprung"] == 8200
    assert await _zuruecknehmen(anlage.sammler) is None
    await hass.async_block_till_done()
    assert "zurueck" in _abgelegt(hass_storage, anlage.sammler)["nachtraege"][STUNDEN][0]


# ---------------------------------------------------------------------------
# Neubeginn des Zählers und unsichere Nachträge
# ---------------------------------------------------------------------------
async def test_faellt_der_stand_verfallen_die_offenen_nachtraege(hass, hass_ws_client, anlage):
    """Der neue Zähler läuft später wieder über den nachgetragenen Stand."""
    await anlage.s.nachtragen("1300")
    anlage.s.abrufen(anlage.sammler, "1302")
    anlage.s.abrufen(anlage.sammler, "1301")
    anlage.s.abrufen(anlage.sammler, "1301")
    anlage.s.abrufen(anlage.sammler, "1302")
    [nachtrag] = await _liste(await hass_ws_client(hass))
    assert nachtrag["verfallen"] and nachtrag["zurueck"] is None
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_nicht_offen"
    assert anlage.s.gesendet == ["1300"]


async def test_auch_ohne_abruf_faellt_der_neubeginn_bei_der_ruecknahme_auf(hass, anlage):
    await anlage.s.nachtragen("1300")
    anlage.s.abrufen(anlage.sammler, "1302")
    anlage.s.stand = "1301"
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_passt_nicht"
    anlage.s.stand = "1302"
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_nicht_offen"
    assert anlage.s.gesendet == ["1300"]


async def test_auch_nach_einem_neustart_laesst_sich_ein_nachtrag_abziehen(
    hass, hass_ws_client, anlage, monkeypatch
):
    await anlage.s.nachtragen("9400")
    await _neustart(hass, monkeypatch, anlage, "9402")
    [nachtrag] = await _liste(await hass_ws_client(hass))
    assert not nachtrag["verfallen"]
    assert await _zuruecknehmen(anlage.sammler) is None
    assert anlage.s.stand == "1202"


async def test_eine_alte_speicherdatei_zieht_nicht_noch_einmal_ab(
    hass, hass_storage, anlage, monkeypatch
):
    """Aus einer Sicherung gilt der Nachtrag wieder als offen; der kleinere Stand verrät die Rücknahme."""
    await anlage.s.nachtragen("9400")
    await anlage.verwaltung.eintrag_stoppen(anlage.eintrag)
    alt = json.loads(json.dumps(_abgelegt(hass_storage, anlage.sammler)["nachtraege"]))
    await anlage.verwaltung.eintrag_starten(anlage.eintrag)
    await _neustart(hass, monkeypatch, anlage, "9400")
    assert await _zuruecknehmen(anlage.sammler) is None
    await anlage.verwaltung.eintrag_stoppen(anlage.eintrag)
    _abgelegt(hass_storage, anlage.sammler)["nachtraege"] = alt
    await anlage.verwaltung.eintrag_starten(anlage.eintrag)
    await _neustart(hass, monkeypatch, anlage, "1210")
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_passt_nicht"
    assert anlage.s.gesendet == []


async def test_ein_nachtrag_nach_dem_neubeginn_oeffnet_den_aelteren_nicht(hass, anlage):
    await anlage.s.nachtragen("9400")
    anlage.s.stand = "3"
    await anlage.s.nachtragen("9500")
    alt, neu = anlage.sammler.archiv.nachtraege[STUNDEN]
    assert "verfallen" in alt and "verfallen" not in neu


async def test_eine_andere_geraetekennung_laesst_den_nachtrag_verfallen(hass, anlage, monkeypatch):
    await anlage.s.nachtragen("1300")
    monkeypatch.setitem(anlage.s.koordinator.data["devices"][1], "id", "SN2-60-0-2-81-0")
    anlage.s.abrufen(anlage.sammler, "9000")
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_nicht_offen"
    assert anlage.s.gesendet == ["1300"]


@pytest.mark.parametrize("status", [200, 502])
async def test_ein_spaet_gemeldeter_nachtrag_ist_nicht_zuruecknehmbar(hass, anlage, status):
    """Eine Stunde mehr kann auch die Anlage selbst gezählt haben."""
    import contextlib

    from custom_components.heatnexus.exceptions import WindhagerWriteError

    anlage.s.status, anlage.s.nimmt_an = status, False
    with contextlib.suppress(WindhagerWriteError):
        await anlage.s.nachtragen("1201")
    anlage.s.abrufen(anlage.sammler, "1201")
    [nachtrag] = anlage.sammler.archiv.nachtraege[STUNDEN]
    assert nachtrag["sprung"] == 1 and nachtrag["verfallen"]
    anlage.s.nimmt_an = True
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_nicht_offen"
    assert anlage.s.stand == "1201"


def test_je_zaehler_bleiben_die_neuesten_hundert_nachtraege():
    from custom_components.heatnexus.befund.archiv import Archiv

    archiv = Archiv()
    for n in range(103):
        archiv.nachtrag_merken(STUNDEN, {"zeit": str(n), "vorher": n, "sprung": 1})
    liste = archiv.nachtraege[STUNDEN]
    assert (len(liste), liste[0]["zeit"], liste[-1]["zeit"]) == (100, "3", "102")


async def test_stand_und_einheit_kommen_von_der_steuerung(hass, hass_ws_client, anlage):
    """Die Entität kann in Tagen anzeigen; geschrieben wird immer in der Einheit der Steuerung."""
    hass.states.async_set("sensor.stunden", "50", {"unit_of_measurement": "d"})
    antwort = await _ruf(await hass_ws_client(hass), type="heatnexus/nachtraege")
    assert antwort["result"] == {
        "zaehler": {},
        "staende": {
            "sensor.stunden": {"stand": "1200", "einheit": "h", "anlage": "Anlage A", "klein": 2}
        },
    }


async def test_ein_unbekannter_nachtrag_obenauf_sperrt_die_ruecknahme(hass, anlage, monkeypatch):
    """Alte Datei, schon zurückgenommen, danach neu nachgetragen: Der höhere Stand verdeckt die Rücknahme."""
    await anlage.s.nachtragen("1300")
    await _neustart(hass, monkeypatch, anlage, "9400")
    assert await _zuruecknehmen(anlage.sammler) == "nachtrag_nicht_offen"
    assert anlage.s.gesendet == []


async def test_ein_eigener_kleiner_nachtrag_obenauf_sperrt_die_ruecknahme_nicht(hass, anlage):
    await anlage.s.nachtragen("9400")
    for stand in ("9402", "9404", "9406"):
        await anlage.s.nachtragen(stand)
    anlage.s.abrufen(anlage.sammler, "9407")
    assert anlage.sammler.archiv.offener_nachtrag(STUNDEN)["sprung"] == 8200


def test_ein_nachtrag_ohne_zeitzone_zaehlt_nicht():
    from custom_components.heatnexus.befund.archiv import Archiv

    n = {"zeit": "2026-12-01T10:00:00", "vorher": 1200, "sprung": 8200}
    assert Archiv.aus_dict({"nachtraege": {STUNDEN: [n]}}).offener_nachtrag(STUNDEN) is None


@pytest.mark.parametrize("uhr", ["laufzeit", "wanduhr"])
@pytest.mark.parametrize(("stunden", "offen"), [(49, True), (51, False)])
async def test_ein_nachtrag_bleibt_offen_bis_die_anlage_den_betrag_selbst_zaehlen_kann(
    hass, hass_ws_client, anlage, monkeypatch, uhr, stunden, offen
):
    """Eine angehaltene Instanz holt nur die Wanduhr ein, eine verstellte Wanduhr nur die Laufzeit."""
    from custom_components.heatnexus.befund import ruecknahme

    await anlage.s.nachtragen("1300")
    if uhr == "laufzeit":
        spaeter = ruecknahme.time.monotonic() + stunden * 3600
        monkeypatch.setattr(ruecknahme.time, "monotonic", lambda: spaeter)
    else:
        spaeter = ruecknahme.dt_util.utcnow() + timedelta(hours=stunden)
        monkeypatch.setattr(ruecknahme.dt_util, "utcnow", lambda: spaeter)
    [nachtrag] = await _liste(await hass_ws_client(hass))
    assert nachtrag["verfallen"] is not offen
    assert await _zuruecknehmen(anlage.sammler) == (None if offen else "nachtrag_nicht_offen")
    assert anlage.s.stand == ("1200" if offen else "1300")


@pytest.mark.parametrize(
    ("adresse", "zeit"),
    [(STUNDEN, "2099-01-01T00:00:00+00:00"), (STUNDEN, "gestern"), ("/1/60/0/9/9/0", None)],
    ids=["zukunft", "unlesbar", "kein_zaehler"],
)
def test_ohne_verlaessliche_zeit_ist_ein_nachtrag_abgelaufen(adresse, zeit):
    from custom_components.heatnexus.befund import ruecknahme

    nachtrag = {"zeit": zeit or ruecknahme.dt_util.utcnow().isoformat(), "sprung": 9000}
    assert ruecknahme.abgelaufen(adresse, nachtrag, None)


@pytest.mark.parametrize(("sprung", "offen"), [(2, False), (3, True)])
async def test_was_die_anlage_in_der_frist_selbst_zaehlt_ist_nicht_zuruecknehmbar(
    hass, anlage, sprung, offen
):
    """Zwei Installationen buchen denselben Sprung; die zweite Rücknahme zöge sonst echte Stunden ab."""
    await anlage.s.nachtragen(str(1200 + sprung))
    assert bool(anlage.sammler.archiv.offener_nachtrag(STUNDEN)) is offen


async def test_ohne_bestaetigten_put_ist_ein_nachtrag_nicht_zuruecknehmbar(hass, anlage):
    """Der Stand kann auch durch eigenes Zählen erreicht sein; festgehalten wird er trotzdem."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    anlage.s.status = 502
    with pytest.raises(WindhagerWriteError):
        await anlage.s.nachtragen("9400")
    [nachtrag] = anlage.sammler.archiv.nachtraege[STUNDEN]
    assert nachtrag["sprung"] == 8200 and nachtrag["verfallen"]


async def test_ein_abruf_vor_der_antwort_belegt_den_nachtrag_nicht(hass, anlage):
    put = anlage.s.client._put

    async def mit_abruf(*angaben):
        antwort = await put(*angaben)
        anlage.s.client._gelesenes_uebernehmen([(STUNDEN, anlage.s.stand)])
        return antwort

    anlage.s.client._put = mit_abruf
    await anlage.s.nachtragen("9400")
    [nachtrag] = anlage.sammler.archiv.nachtraege[STUNDEN]
    assert nachtrag["verfallen"]


async def test_spaete_ruecknahme_gilt_mit_der_ersten_lesung(hass, anlage):
    """Sonst sähe die Auswertung noch den höheren Stand und ließe den älteren Nachtrag verfallen."""
    s = anlage.s
    await s.nachtragen("9400")
    await s.nachtragen("9500")
    s.nimmt_an = False
    await _zuruecknehmen(anlage.sammler)
    s.client._gelesenes_uebernehmen([(STUNDEN, "9400")])
    s.koordinator.data["oids"][STUNDEN] = s.client._letzte_werte[STUNDEN]
    anlage.sammler._abgerufen()
    assert s.client._letzte_werte[STUNDEN] == "9400"
    assert not any(n.get("verfallen") for n in anlage.sammler.archiv.nachtraege[STUNDEN])
