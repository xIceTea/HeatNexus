"""Was der Diagnoseexport eigens bei der Steuerung nachfragt: Gerätezustand am Bus und Uhren der Module."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def nachfrage():
    from custom_components.heatnexus import diagnose_nachfrage

    return diagnose_nachfrage


def _client(antworten: dict, oids=()):
    """Attrappe mit `_get` und `datapoint_vom_bus`; `antworten` ordnet Pfad zu (Daten, Status) oder Fehler."""
    gefragt: list[str] = []

    async def _get(url, semaphore=None, frist=None):
        pfad = url.removeprefix("http://anlage")
        gefragt.append(pfad)
        antwort = antworten.get(pfad, (None, 404))
        if isinstance(antwort, Exception):
            raise antwort
        return antwort

    async def datapoint_vom_bus(oid):
        return await _get(f"http://anlage/api/1.0/datapoint{oid}")

    return SimpleNamespace(
        basis="http://anlage",
        oids=set(oids),
        _get=_get,
        datapoint_vom_bus=datapoint_vom_bus,
        _wert_oder_none=lambda w: None if w in (None, "-.-", "-", "") else str(w),
        gefragt=gefragt,
    )


async def test_der_export_nennt_den_geraetezustand_am_bus(nachfrage):
    antwort = [{"nodeId": 60, "Connected": True, "Busy": False, "lostPackets": 3}]
    client = _client({"/api/1.0/info/devices/status": (antwort, 200)})
    assert await nachfrage.geraetezustand(client) == {"status": 200, "antwort": antwort}


@pytest.mark.parametrize(
    ("antwort", "erwartet"),
    [
        ((None, 404), {"status": 404, "antwort": None}),
        ((None, 501), {"status": 501, "antwort": None}),
        (TimeoutError("zu langsam"), {"status": None, "fehler": "TimeoutError: zu langsam"}),
    ],
)
async def test_ohne_antwort_der_route_nennt_der_export_den_grund(nachfrage, antwort, erwartet):
    client = _client({"/api/1.0/info/devices/status": antwort})
    assert await nachfrage.geraetezustand(client) == erwartet


def _uhren_client(werte, *weitere):
    antworten = {f"/api/1.0/datapoint{oid}": ({"value": wert}, 200) for oid, wert in werte.items()}
    return _client(antworten, oids={*werte, *weitere})


async def test_die_uhr_eines_moduls_weicht_in_sekunden_ab(nachfrage):
    from homeassistant.util import dt as dt_util

    zone = dt_util.get_default_time_zone()
    jetzt = datetime(2026, 12, 6, 10, 0, 30, tzinfo=zone)
    werte = {"/1/15/0/2/70/0": "06.12.2026", "/1/15/0/2/72/0": "09:58"}
    client = _uhren_client(werte, "/1/15/0/0/7/0")
    uhren = await nachfrage.moduluhren(client, jetzt)
    assert uhren == {"/1/15/0": {"datum": "06.12.2026", "uhrzeit": "09:58", "abweichung_s": -150}}


async def test_jede_moduluhr_wird_einmal_einzeln_gelesen(nachfrage):
    from homeassistant.util import dt as dt_util

    jetzt = datetime(2026, 12, 6, 10, 0, 0, tzinfo=dt_util.get_default_time_zone())
    client = _client(
        {
            "/api/1.0/datapoint/1/60/0/2/70/0": ({"value": "06.12.2026"}, 200),
            "/api/1.0/datapoint/1/60/0/2/72/0": ({"value": "10:02"}, 200),
        },
        oids={"/1/60/0/2/70/0", "/1/60/0/2/72/0"},
    )
    uhren = await nachfrage.moduluhren(client, jetzt)
    assert uhren["/1/60/0"]["abweichung_s"] == 120
    assert sorted(client.gefragt) == [
        "/api/1.0/datapoint/1/60/0/2/70/0",
        "/api/1.0/datapoint/1/60/0/2/72/0",
    ]


@pytest.mark.parametrize(("uhrzeit", "erwartet"), [("23:30", -2400), ("00:15", 300)])
async def test_ohne_datum_zaehlt_die_tageszeit(nachfrage, uhrzeit, erwartet):
    """Ein Kessel ohne `2/70` Datum führt nur die Uhrzeit; verglichen wird über Mitternacht hinweg."""
    from homeassistant.util import dt as dt_util

    jetzt = datetime(2026, 12, 6, 0, 10, 0, tzinfo=dt_util.get_default_time_zone())
    werte = {"/1/60/0/2/72/0": uhrzeit}
    client = _uhren_client(werte)
    uhren = await nachfrage.moduluhren(client, jetzt)
    assert uhren["/1/60/0"]["abweichung_s"] == erwartet


@pytest.mark.parametrize(
    ("daten", "erwartet", "gelesen"),
    [(["06.12.2026", "07.12.2026"], -2, 2), (["06.12.2026", "06.12.2026"], -86402, 2)],
)
async def test_um_mitternacht_zaehlt_das_neue_datum(nachfrage, daten, erwartet, gelesen):
    """Datum vor, Uhrzeit nach Mitternacht gelesen: kein Tag Abweichung; ein falsches Datum bleibt einer."""
    from homeassistant.util import dt as dt_util

    jetzt = datetime(2026, 12, 7, 0, 0, 2, tzinfo=dt_util.get_default_time_zone())
    client = _uhren_client({"/1/15/0/2/70/0": daten[0], "/1/15/0/2/72/0": "00:00"})
    folge, lesen = iter(daten), client.datapoint_vom_bus

    async def datapoint_vom_bus(oid):
        antwort = await lesen(oid)
        return ({"value": next(folge)}, 200) if oid.endswith("/2/70/0") else antwort

    client.datapoint_vom_bus = datapoint_vom_bus
    uhren = await nachfrage.moduluhren(client, jetzt)
    assert uhren["/1/15/0"]["abweichung_s"] == erwartet
    assert sum(pfad.endswith("/2/70/0") for pfad in client.gefragt) == gelesen


async def test_verglichen_wird_mit_dem_augenblick_des_lesens(nachfrage, freezer):
    """Antworten die Module langsam, geht das letzte nicht scheinbar vor."""
    from homeassistant.util import dt as dt_util

    zone = dt_util.get_default_time_zone()
    freezer.move_to(datetime(2026, 12, 6, 10, 0, tzinfo=zone))
    werte = {f"/1/{k}/0/2/72/0": "" for k in (15, 16, 60)}
    client = _uhren_client(werte)

    async def datapoint_vom_bus(oid):
        freezer.tick(180)
        return {"value": dt_util.now().strftime("%H:%M")}, 200

    client.datapoint_vom_bus = datapoint_vom_bus
    uhren = await nachfrage.moduluhren(client)
    assert {u["abweichung_s"] for u in uhren.values()} == {0}


async def test_eine_nicht_gestellte_uhr_hat_keine_abweichung(nachfrage):
    """`00.00.0000` ist kein Datum; dann steht keine Abweichung da."""
    werte = {"/1/15/0/2/70/0": "00.00.0000", "/1/15/0/2/72/0": "00:00"}
    client = _uhren_client(werte)
    uhren = await nachfrage.moduluhren(client)
    assert uhren["/1/15/0"]["abweichung_s"] is None


async def test_ein_lesefehler_der_moduluhr_laesst_den_export_stehen(nachfrage):
    client = _client({"/api/1.0/datapoint/1/60/0/2/70/0": TimeoutError()}, oids={"/1/60/0/2/70/0"})
    uhren = await nachfrage.moduluhren(client)
    assert uhren == {"/1/60/0": {"datum": None, "uhrzeit": None, "abweichung_s": None}}


@pytest.mark.parametrize(
    ("geraet", "absage", "erwartet", "anfragen"),
    [
        ("MB6621", 200, "21:03", 1),
        ("MB6621", 400, "20:46", 2),
        ("dhcom1bimx6ull_infowin-nand-DH/IWP05", 200, "20:46", 1),
    ],
)
async def test_die_uhr_kommt_am_zwischenspeicher_der_steuerung_vorbei(
    geraet, absage, erwartet, anfragen
):
    """Nur wo die Steuerung zwischenspeichert, geht der Zusatz mit; eine Absage kostet den Wert nicht."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.geraeteinfo = {"device": geraet}
    gefragt = []

    async def _get(url, semaphore=None, frist=None):
        gefragt.append(url)
        if url.endswith("?cacheCtl=0"):
            return ({"value": "21:03"}, 200) if absage == 200 else (None, absage)
        return {"value": "20:46"}, 200

    client._get = _get
    daten, status = await client.datapoint_vom_bus("/1/60/0/2/72/0")
    assert (daten["value"], status, len(gefragt)) == (erwartet, 200, anfragen)
