"""Hinweis in den Reparaturen, wenn die Uhr eines Moduls falsch geht."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

KESSEL, HEIZKREIS = "/1/60/0", "/1/15/0"
JETZT = datetime(2026, 12, 13, 21, 3)


@pytest.fixture(scope="module")
def moduluhren():
    from custom_components.heatnexus import moduluhren

    return moduluhren


@pytest.fixture
def hinweise(moduluhren, monkeypatch):
    """Angelegte Hinweise mit Schlüssel und Platzhaltern; gelöschte als Kennung."""
    protokoll = {"angelegt": [], "geloescht": []}
    monkeypatch.setattr(
        moduluhren.ir,
        "async_create_issue",
        lambda hass, bereich, kennung, **rest: protokoll["angelegt"].append((kennung, rest)),
    )
    monkeypatch.setattr(
        moduluhren.ir,
        "async_delete_issue",
        lambda hass, bereich, kennung: protokoll["geloescht"].append(kennung),
    )
    return protokoll


def _zeit():
    from homeassistant.util import dt as dt_util

    return JETZT.replace(tzinfo=dt_util.get_default_time_zone())


def _client(uhren: dict[str, str], touch=False, intervall=(None, 404)):
    """Attrappe, die je Modul Datum und Uhrzeit liefert und jede Anfrage zählt."""
    werte = {}
    for praefix, uhrzeit in uhren.items():
        werte[f"{praefix}/2/70/0"] = "13.12.2026"
        werte[f"{praefix}/2/72/0"] = uhrzeit
    gefragt: list[str] = []

    async def datapoint_vom_bus(oid):
        gefragt.append(oid)
        return {"value": werte[oid]}, 200

    async def _get(url, semaphore=None, frist=None):
        gefragt.append(url)
        return intervall

    return SimpleNamespace(
        basis="http://anlage",
        oids=set(werte),
        ist_touch=touch,
        _get=_get,
        datapoint_vom_bus=datapoint_vom_bus,
        _wert_oder_none=lambda w: None if w in (None, "-.-", "") else str(w),
        gefragt=gefragt,
    )


def _daten():
    return {
        "oids": {},
        "devices": [
            {"oid": f"{KESSEL}/1/7/0", "device_name": "Heizhaus · Kessel"},
            {"oid": f"{HEIZKREIS}/1/1/0", "device_name": "Heizhaus · Heizkreis 1"},
        ],
    }


async def _pruefen(moduluhren, pruefung, client, daten=None, takt=0.0):
    await pruefung.pruefen(
        MagicMock(),
        "eintrag1",
        "anlage",
        "Heizhaus",
        client,
        daten or _daten(),
        jetzt=_zeit(),
        takt=takt,
    )


async def test_mehr_als_fuenf_minuten_ergeben_den_hinweis(moduluhren, hinweise):
    from custom_components.heatnexus.hinweise import hinweis_kennung

    pruefung = moduluhren.Uhrenpruefung()
    await _pruefen(moduluhren, pruefung, _client({KESSEL: "08:59", HEIZKREIS: "21:09"}))

    ((kennung, rest),) = hinweise["angelegt"]
    assert kennung == hinweis_kennung("moduluhren", "anlage", "eintrag1")
    assert rest["translation_key"] == "moduluhren"
    assert rest["translation_placeholders"] == {
        "anlage": "Heizhaus",
        "module": "Heizkreis 1 (+6 min), Kessel (-12 h 04 min)",
    }


def test_ohne_geraet_der_funktion_gilt_der_name_am_knoten(moduluhren):
    """Funktion 0 trägt die Uhr, die Entitäten hängen an einer anderen Funktion desselben Moduls."""
    uhren = {"/1/60/0": {"abweichung_s": -600}}
    devices = [{"oid": "/1/60/1/1/7/0", "device_name": "Boiler room · BioWIN"}]
    assert moduluhren.abweichende(uhren, devices) == ["BioWIN (-10 min)"]


async def test_bis_fuenf_minuten_stimmt_die_uhr(moduluhren, hinweise):
    from custom_components.heatnexus.hinweise import hinweis_kennung

    pruefung = moduluhren.Uhrenpruefung()
    await _pruefen(moduluhren, pruefung, _client({KESSEL: "21:07", HEIZKREIS: "20:59"}))

    assert hinweise["angelegt"] == []
    assert hinweise["geloescht"] == [hinweis_kennung("moduluhren", "anlage", "eintrag1")]


async def test_am_touch_nennt_der_hinweis_das_sendeintervall(moduluhren, hinweise):
    pruefung = moduluhren.Uhrenpruefung()
    await _pruefen(moduluhren, pruefung, _client({KESSEL: "22:30"}, touch=True))

    ((_, rest),) = hinweise["angelegt"]
    assert rest["translation_key"] == "moduluhren_touch"
    assert rest["translation_placeholders"]["module"] == "Kessel (+1 h 27 min)"


async def test_tage_stehen_vor_den_stunden(moduluhren, hinweise):
    client = _client({KESSEL: "21:03"})
    client_werte = {f"{KESSEL}/2/70/0": "01.10.2026", f"{KESSEL}/2/72/0": "23:03"}

    async def datapoint_vom_bus(oid):
        return {"value": client_werte[oid]}, 200

    client.datapoint_vom_bus = datapoint_vom_bus
    await _pruefen(moduluhren, moduluhren.Uhrenpruefung(), client)

    ((_, rest),) = hinweise["angelegt"]
    assert rest["translation_placeholders"]["module"] == "Kessel (-72 d 22 h)"


async def test_gelesen_wird_erst_wieder_nach_dem_takt(moduluhren, hinweise):
    """Am Touch kostet jede Anfrage eine Protokollzeile."""
    pruefung = moduluhren.Uhrenpruefung()
    client = _client({KESSEL: "21:03"})

    await _pruefen(moduluhren, pruefung, client, takt=1000.0)
    await _pruefen(moduluhren, pruefung, client, takt=1000.0 + moduluhren.TAKT_S - 1)
    assert len(client.gefragt) == 2

    await _pruefen(moduluhren, pruefung, client, takt=1000.0 + moduluhren.TAKT_S)
    assert len(client.gefragt) == 4


async def test_ein_alter_wert_aus_dem_abruf_gilt_nicht_als_falsche_uhr(moduluhren, hinweise):
    """Der Abruf liest die Uhrzeit selten; geprüft wird deshalb die frisch gelesene."""
    client = _client({KESSEL: "21:03"})
    daten = _daten()
    daten["oids"] = {f"{KESSEL}/2/70/0": "13.12.2026", f"{KESSEL}/2/72/0": "20:46"}

    await _pruefen(moduluhren, moduluhren.Uhrenpruefung(), client, daten)
    assert hinweise["angelegt"] == []
    assert len(hinweise["geloescht"]) == 1


async def test_ohne_lesbare_uhr_bleibt_der_hinweis_wie_er_ist(moduluhren, hinweise):
    """Eine Uhr auf 00.00.0000 ist nicht gestellt, kein Beleg für eine richtige Zeit."""
    client = _client({KESSEL: "00:00"})

    async def datapoint_vom_bus(oid):
        return {"value": "00.00.0000" if oid.endswith("2/70/0") else "00:00"}, 200

    client.datapoint_vom_bus = datapoint_vom_bus
    await _pruefen(moduluhren, moduluhren.Uhrenpruefung(), client)

    assert hinweise == {"angelegt": [], "geloescht": []}


async def test_ein_lesefehler_haelt_den_abruf_nicht_auf(moduluhren, hinweise):
    client = _client({KESSEL: "21:03"})

    async def datapoint_vom_bus(oid):
        raise OSError("weg")

    client.datapoint_vom_bus = datapoint_vom_bus
    await _pruefen(moduluhren, moduluhren.Uhrenpruefung(), client)

    assert hinweise == {"angelegt": [], "geloescht": []}


INTERVALL = "http://anlage/WsAdmin/api/1.0/settings/systemtime/interval"


@pytest.mark.parametrize(
    ("antwort", "schluessel"),
    [
        (({"key": "systemtime/interval", "value": "0"}, 200), "moduluhren_touch"),
        ((None, 404), "moduluhren_touch"),
        (({"key": "systemtime/interval", "value": "10"}, 200), "moduluhren"),
    ],
)
async def test_das_sendeintervall_ist_nur_bei_0_die_ursache(
    moduluhren, hinweise, antwort, schluessel
):
    """Sendet der Touch die Uhrzeit, liegt es nicht an der Einstellung; ohne Antwort bleibt sie der Rat."""
    client = _client({KESSEL: "22:30"}, touch=True, intervall=antwort)
    await _pruefen(moduluhren, moduluhren.Uhrenpruefung(), client)

    ((_, rest),) = hinweise["angelegt"]
    assert rest["translation_key"] == schluessel
    assert client.gefragt.count(INTERVALL) == 1


async def test_bei_richtigen_uhren_fragt_niemand_nach_dem_intervall(moduluhren, hinweise):
    client = _client({KESSEL: "21:03"}, touch=True)
    await _pruefen(moduluhren, moduluhren.Uhrenpruefung(), client)
    assert INTERVALL not in client.gefragt


async def test_waehrend_des_einlesens_wartet_die_pruefung(moduluhren, hinweise):
    """Die Geräteliste ist dann nicht die fertige; geprüft wird beim nächsten Abruf danach."""
    pruefung = moduluhren.Uhrenpruefung()
    client = _client({KESSEL: "08:59"})
    client.einlesen_laeuft = True
    await _pruefen(moduluhren, pruefung, client, takt=1000.0)
    assert client.gefragt == []
    assert hinweise["angelegt"] == []

    client.einlesen_laeuft = False
    await _pruefen(moduluhren, pruefung, client, takt=1001.0)
    assert len(hinweise["angelegt"]) == 1
