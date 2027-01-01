"""Karte „Strompreis“: Endpreis je Stunde, Einstufung, Gleichstand mit den Pellets und Tarif der Steuerung."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

HYBRID, PUMPE = "/1/60/2", "/1/60/1"
# Nachts billig, mittags mittel, abends teuer; in €/MWh wie an der Börse.
BOERSE = [50] * 8 + [100] * 8 + [200] * 8
ALLE_TAGE = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
ENTITAET = {
    "strompreis_art": "entitaet",
    "strompreis_entitaet": "sensor.boerse",
    "strompreis_zuschlag": 10.0,
    "strompreis_steuer": 20.0,
}


@pytest.fixture(autouse=True)
async def _zeitzone(hass):
    await hass.config.async_set_time_zone("Europe/Vienna")


def _um(stunde: int, minute: int = 0) -> datetime:
    from homeassistant.util import dt as dt_util

    return datetime(2026, 1, 5, stunde, minute, tzinfo=dt_util.get_default_time_zone())


def _boerse(hass, tage: int = 1, preise=BOERSE) -> None:
    daten = [
        {
            "start_time": (_um(0) + timedelta(hours=i)).isoformat(),
            "end_time": (_um(0) + timedelta(hours=i + 1)).isoformat(),
            "price_per_kwh": preis,
        }
        for i, preis in enumerate(list(preise) * tage)
    ]
    hass.states.async_set("sensor.boerse", "100", {"unit_of_measurement": "EUR/MWh", "data": daten})


def _anlage(*fct: int, bloecke=None, **werte) -> SimpleNamespace:
    prefixe = {26: HYBRID, 7: PUMPE, 27: "/1/61/1"}
    oids = {
        f"{HYBRID}/54/0/0": "400",
        f"{HYBRID}/54/1/0": "5.0",
        f"{HYBRID}/54/2/0": "80.0",
        f"{HYBRID}/54/8/0": "0.20",
        f"{HYBRID}/54/9/0": "0.30",
        f"{PUMPE}/52/87/0": "3.0",
    } | {
        f"{HYBRID if k[1:3] == '54' else PUMPE}/{k[1:].replace('_', '/')}/0": w
        for k, w in werte.items()
    }
    return SimpleNamespace(
        data={
            "devices": [{"fct_type": f, "oid": f"{prefixe[f]}/0/0/0"} for f in fct],
            "oids": oids,
            "objects": {f"{HYBRID}/54/7/0": bloecke} if bloecke else {},
        }
    )


def _stand(hass, anlage, options=None, jetzt=None, tage=None):
    from custom_components.heatnexus import strompreis_stand

    return strompreis_stand.stand(
        hass,
        ENTITAET if options is None else options,
        anlage,
        lambda _p: tage or {},
        jetzt or _um(14, 30),
    )


async def test_ohne_strompreis_oder_ohne_waermepumpe_gibt_es_keine_karte(hass):
    _boerse(hass)
    assert _stand(hass, _anlage(26, 7), options={}) is None
    assert _stand(hass, _anlage()) is None


async def test_ein_hybridmanager_ohne_eco_betrieb_vergleicht_nicht_mit_pellets(hass):
    _boerse(hass)
    anlage = _anlage(27, 26)
    wahl = {"fct_type": 26, "oid": f"{HYBRID}/50/5/0", "allowed": [0, 1]}
    anlage.data["devices"].append(wahl)
    stand = _stand(hass, anlage)
    assert stand["hybrid"] is False and stand["beste"]
    wahl["allowed"] = [0, 7]
    assert _stand(hass, anlage)["hybrid"] is True


async def test_der_endpreis_enthaelt_zuschlag_und_steuer(hass):
    _boerse(hass)
    stand = _stand(hass, _anlage(27))
    # 100 €/MWh sind 10 ct, mit Zuschlag 20 ct, mit Steuer 24 ct.
    assert stand["jetzt"] == 24.0
    assert stand["heute"][0][1] == 18.0
    assert stand["mittel"] == round((18 + 24 + 36) / 3, 2)
    endpreis = _stand(hass, _anlage(27), options=ENTITAET | {"strompreis_liefert": "endpreis"})
    assert endpreis["jetzt"] == 10.0


async def test_ein_preis_in_der_waehrung_von_home_assistant_zaehlt(hass):
    from custom_components.heatnexus import strompreis

    hass.config.currency = "GBP"
    hass.states.async_set("sensor.boerse", "0.1", {"unit_of_measurement": "GBP/kWh"})
    # 0,10 GBP sind 10 Hundertstel, mit Zuschlag 20, mit Steuer 24.
    assert strompreis.lesen(hass, ENTITAET, _um(12)).jetzt == pytest.approx(24.0)
    hass.config.currency = "PLN"
    assert strompreis.lesen(hass, ENTITAET, _um(12)).jetzt is None


async def test_die_waermepumpe_zeigt_guenstig_mittel_teuer_und_das_naechste_fenster(hass):
    _boerse(hass, tage=2)
    stand = _stand(hass, _anlage(27))
    assert [s[2] for s in stand["heute"]] == [0] * 8 + [1] * 8 + [2] * 8
    assert [i for i, s in enumerate(stand["heute"]) if s[3]] == [14]
    assert stand["guenstig"] == [["2026-01-06T00:00:00+01:00", "2026-01-06T08:00:00+01:00"]]
    assert stand["beste"] == {"zeit": "2026-01-05T00:00:00+01:00", "preis": 18.0}


async def test_ein_guenstiges_fenster_laeuft_ueber_mitternacht(hass):
    _boerse(hass, tage=2, preise=[50] * 6 + [200] * 16 + [50] * 2)
    stand = _stand(hass, _anlage(27))
    assert stand["guenstig"] == [["2026-01-05T22:00:00+01:00", "2026-01-06T06:00:00+01:00"]]


async def test_tage_nach_morgen_sind_prognose_mit_mittel_und_guenstigster_stunde(hass):
    _boerse(hass, tage=4, preise=[200] * 13 + [50] + [200] * 10)
    stand = _stand(hass, _anlage(27))
    mittel = round((23 * 36 + 18) / 24, 2)
    assert stand["prognose"] == [
        [tag, mittel, f"{tag}T13:00:00+01:00", 18.0] for tag in ("2026-01-07", "2026-01-08")
    ]
    assert stand["morgen_prognose"] is False
    # Vor der Veröffentlichung am Nachmittag ist auch morgen noch vorhergesagt.
    assert _stand(hass, _anlage(27), jetzt=_um(9))["morgen_prognose"] is True
    _boerse(hass, tage=2)
    assert _stand(hass, _anlage(27))["prognose"] == []


async def test_der_gleichstand_ist_der_waermepreis_der_pellets_mal_cop(hass):
    _boerse(hass)
    stand = _stand(hass, _anlage(26, 7))
    # 400 €/t durch 5 kWh/kg × 80 % sind 10 ct je kWh Wärme, mal COP 3.
    assert stand["gleichstand"] == 30.0
    assert stand["guenstig"] == [["2026-01-05T14:00:00+01:00", "2026-01-05T16:00:00+01:00"]]
    assert stand["fehlt"] == []


async def test_steht_die_waermepumpe_gilt_der_letzte_gueltige_tageswert(hass):
    _boerse(hass)
    tage = {"2026-01-02": {"cop": 2.5}, "2026-01-03": {"cop": 2.0}, "2026-01-04": {"cop": 0.0}}
    stand = _stand(hass, _anlage(26, 7, _52_87="0.0"), tage=tage)
    assert stand["cop"] == 2.0
    assert stand["gleichstand"] == 20.0


async def test_ohne_heizwert_gibt_es_keinen_gleichstand(hass):
    _boerse(hass)
    stand = _stand(hass, _anlage(26, 7, _54_1="0.0"))
    assert stand["gleichstand"] is None
    assert stand["fehlt"] == ["heizwert"]
    assert "guenstig" not in stand


@pytest.mark.parametrize(
    ("stunde", "nummer", "abstand"), [(14, 2, None), (5, 1, -6.0), (23, 1, -6.0)]
)
async def test_der_tarif_folgt_dem_zeitprogramm_der_steuerung(hass, stunde, nummer, abstand):
    _boerse(hass)
    punkte = [{"time": "06:00", "value": 1}, {"time": "22:00", "value": 0}]
    anlage = _anlage(26, 7, bloecke=[{"weekdays": ALLE_TAGE, "switchPoints": punkte}], _54_9="0.27")
    stand = _stand(hass, anlage, jetzt=_um(stunde))
    assert stand["tarif"]["nummer"] == nummer
    # Mittel 26 ct: 27 ct liegen noch im Rahmen, 20 ct nicht.
    assert stand["abstand"] == abstand


async def test_ein_fester_preis_hat_keine_stunden_und_vergleicht_mit_dem_tarif(hass):
    fest = {"strompreis_fest": 32.0}
    bloecke = [{"weekdays": ALLE_TAGE, "switchPoints": [{"time": "00:00", "value": 0}]}]
    stand = _stand(hass, _anlage(26, 7, bloecke=bloecke), options=fest)
    assert (stand["jetzt"], stand["heute"], stand["abstand"]) == (32.0, [], -12.0)
    # Ohne Hybridmanager gäbe es nur die Zahl aus den Einstellungen noch einmal.
    assert _stand(hass, _anlage(27), options=fest) is None


async def test_eine_entitaet_ohne_zustand_ergibt_einen_kennwert_ohne_wert(hass):
    from custom_components.heatnexus import strompreis_stand

    befund = strompreis_stand.befund(_stand(hass, _anlage(27)))
    assert (befund["wert"], befund["grund"]) == (None, "preis")
    hass.states.async_set("sensor.boerse", "unavailable", {"unit_of_measurement": "ct/kWh"})
    assert _stand(hass, _anlage(27))["jetzt"] is None


async def test_eine_entitaet_ohne_tagesliste_liefert_nur_den_preis_jetzt(hass):
    hass.states.async_set("sensor.boerse", "10", {"unit_of_measurement": "ct/kWh"})
    stand = _stand(hass, _anlage(27))
    assert (stand["jetzt"], stand["heute"], stand["mittel"]) == (24.0, [], None)


async def test_die_adressen_des_vergleichs_liest_heatnexus_nur_mit_strompreis():
    from custom_components.heatnexus import strompreis_stand

    anlage = _anlage(26, 7)
    assert strompreis_stand.abruf(anlage, {}) == set()
    adressen = strompreis_stand.abruf(anlage, {"strompreis_fest": 30})
    assert {f"{HYBRID}/54/1/0", f"{HYBRID}/54/2/0", f"{PUMPE}/52/87/0"} <= adressen
    assert strompreis_stand.abruf(_anlage(27), {"strompreis_fest": 30}) == set()


async def test_die_auswertung_liefert_den_abschnitt_strom_und_liest_den_heizwert(
    hass, hass_ws_client
):
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.befund.websocket import async_register_befund
    from custom_components.heatnexus.const import DOMAIN

    angemeldet: list[str] = []
    anlage = _anlage(26, 7)
    anlage.host, anlage.label = "192.0.2.10", "Anlage"
    anlage.async_add_listener = lambda _rueckruf: lambda: None
    anlage.client = SimpleNamespace(
        steuerung_kennung=lambda: "steuerung-SN1",
        is_touch=False,
        register_poll_oid=lambda oid, _klasse=None: angemeldet.append(oid),
        unregister_poll_oid=lambda _oid, _klasse=None: None,
    )
    eintrag = MockConfigEntry(
        domain=DOMAIN, state=ConfigEntryState.LOADED, options={"strompreis_fest": 32.0}
    )
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {"192.0.2.10": anlage}}
    verwaltung = befund_holen(hass)
    await verwaltung.eintrag_starten(eintrag)
    [sammler] = verwaltung.sammler.values()
    await sammler.messen(_um(14))
    assert {f"{HYBRID}/54/1/0", f"{HYBRID}/54/2/0"} <= set(angemeldet)

    async_register_befund(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "heatnexus/befund"})
    [stand] = (await client.receive_json())["result"]["anlagen"].values()
    [strom] = [a for a in stand["abschnitte"] if a["art"] == "strom"]
    assert strom["befunde"][0]["wert"] == 32.0
    assert strom["befunde"][0]["angaben"]["gleichstand"] == 30.0
    await verwaltung.eintrag_stoppen(eintrag)


@requires_ha()
def test_eine_uhrzeit_ohne_fuehrende_null_gilt_ab_ihrer_stunde():
    from custom_components.heatnexus.strompreis_stand import tarifnummer

    punkte = [{"time": "7:00", "value": 1}, {"time": "22:00:00", "value": 2}]
    bloecke = [{"weekdays": ["Mo"], "switchPoints": punkte}]
    assert tarifnummer(bloecke, datetime(2026, 1, 5, 12)) == 1
    assert tarifnummer(bloecke, datetime(2026, 1, 5, 22)) == 2
