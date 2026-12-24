"""Eine neue Betriebswahl beendet das Ferienprogramm, wie am InfoWIN Touch."""

from __future__ import annotations

import asyncio
from datetime import date

import pytest

from .conftest import load_standalone, requires_ha
from .test_plattformen import _entitaet

HEUTE = date(2026, 12, 4)
PRAEFIX = "/1/15/0"
META = {"minValue": "01.01.2009", "maxValue": "31.12.2078", "writeProt": False}


@pytest.fixture(scope="module")
def ferien():
    return load_standalone("ferienprogramm")


def test_ende_ist_der_gemeldete_mindestwert(ferien):
    assert ferien.ende_aus_metadaten(META) == "01.01.2009"


@pytest.mark.parametrize(
    "meta",
    [None, {**META, "writeProt": True}, {**META, "minValue": "0"}, {"writeProt": False}],
)
def test_ohne_schreibbares_datum_kein_ende(ferien, meta):
    assert ferien.ende_aus_metadaten(meta) is None


@pytest.mark.parametrize(
    ("aktuell", "erwartet"),
    [
        ("04.12.2026", "01.01.2009"),
        ("24.12.2026", "01.01.2009"),
        ("03.12.2026", None),
        (None, None),
    ],
)
def test_geschrieben_wird_nur_bei_anstehendem_ferienprogramm(ferien, aktuell, erwartet):
    assert ferien.schreibwert("01.01.2009", aktuell, HEUTE) == erwartet


def test_ohne_ende_wird_nichts_geschrieben(ferien):
    assert ferien.schreibwert(None, "24.12.2026", HEUTE) is None


class _Regler:
    def __init__(self, fehler: Exception | None = None):
        self.fehler, self.geschrieben = fehler, []

    async def update(self, oid, wert):
        if self.fehler:
            raise self.fehler
        self.geschrieben.append((oid, wert))


OID = f"{PRAEFIX}/3/78/0"


def test_das_beenden_schreibt_den_neuen_wert(ferien):
    regler, daten = _Regler(), {"oids": {OID: "24.12.2026"}}
    assert asyncio.run(ferien.beenden(regler, daten, OID, "01.01.2009", HEUTE))
    # Anzeigen und Nachlesen übernimmt die Schreibfolge des Koordinators.
    assert regler.geschrieben == [(OID, "01.01.2009")]


def test_ein_gescheitertes_beenden_bleibt_eine_warnung(ferien, caplog):
    daten = {"oids": {OID: "24.12.2026"}}
    regler = _Regler(OSError("Zeitüberschreitung"))
    assert not asyncio.run(ferien.beenden(regler, daten, OID, "01.01.2009", HEUTE))
    assert daten["oids"][OID] == "24.12.2026"
    assert any(r.levelname == "WARNING" for r in caplog.records)


def test_ohne_anstehendes_ferienprogramm_schreibt_das_beenden_nichts(ferien):
    regler = _Regler()
    assert not asyncio.run(ferien.beenden(regler, {"oids": {}}, OID, "01.01.2009", HEUTE))
    assert regler.geschrieben == []


@requires_ha()
def test_die_auswahl_der_betriebswahl_beendet_das_ferienprogramm(monkeypatch):
    from custom_components.heatnexus import select as modul

    monkeypatch.setattr(modul, "heute", lambda: HEUTE)
    monkeypatch.setattr(modul, "async_dispatcher_send", lambda *_: None)
    entity, koordinator = _entitaet(
        modul.WindhagerSelect,
        {f"{PRAEFIX}/3/50/0": "1", f"{PRAEFIX}/3/78/0": "24.12.2026"},
        oid=f"{PRAEFIX}/3/50/0",
        type="select",
        enum="3/50",
        ferien_ende="01.01.2009",
    )
    benachrichtigt = []
    koordinator.async_update_listeners = lambda: benachrichtigt.append(True)
    asyncio.run(entity.async_select_option("Standby"))
    assert koordinator.client.geschrieben == [
        (f"{PRAEFIX}/3/50/0", "0"),
        (f"{PRAEFIX}/3/78/0", "01.01.2009"),
    ]
    assert koordinator.data["oids"][f"{PRAEFIX}/3/78/0"] == "01.01.2009"
    assert benachrichtigt


@requires_ha()
def test_ohne_ferienprogramm_schreibt_die_auswahl_nur_die_betriebswahl(monkeypatch):
    from custom_components.heatnexus import select as modul

    monkeypatch.setattr(modul, "heute", lambda: HEUTE)
    monkeypatch.setattr(modul, "async_dispatcher_send", lambda *_: None)
    entity, koordinator = _entitaet(
        modul.WindhagerSelect,
        {f"{PRAEFIX}/3/50/0": "1", f"{PRAEFIX}/3/78/0": "22.08.2026"},
        oid=f"{PRAEFIX}/3/50/0",
        type="select",
        enum="3/50",
        ferien_ende="01.01.2009",
    )
    asyncio.run(entity.async_select_option("Standby"))
    assert koordinator.client.geschrieben == [(f"{PRAEFIX}/3/50/0", "0")]


@requires_ha()
@pytest.mark.parametrize("aufruf", ["preset", "hvac"])
def test_die_betriebswahl_am_thermostat_beendet_das_ferienprogramm(monkeypatch, aufruf):
    from custom_components.heatnexus import climate as modul

    monkeypatch.setattr(modul, "heute", lambda: HEUTE)
    monkeypatch.setattr(modul, "async_call_later", lambda *_a: lambda: None)
    entity, koordinator = _entitaet(
        modul.WindhagerThermostatClimate,
        {f"{PRAEFIX}/3/50/0": "4", f"{PRAEFIX}/2/10/0": "0", f"{PRAEFIX}/3/78/0": "24.12.2026"},
        prefix=PRAEFIX,
        id="SN1-15-0-1-1-0",
        ferien_ende="01.01.2009",
    )
    benachrichtigt = []
    koordinator.async_update_listeners = lambda: benachrichtigt.append(True)
    entity.hass = None
    entity.async_write_ha_state = lambda: None
    if aufruf == "preset":
        asyncio.run(entity.async_set_preset_mode("0"))
    else:
        asyncio.run(entity.async_set_hvac_mode("off"))
    assert koordinator.client.geschrieben == [
        (f"{PRAEFIX}/3/50/0", "0"),
        (f"{PRAEFIX}/3/78/0", "01.01.2009"),
    ]
    assert benachrichtigt


@requires_ha()
def test_scheitert_das_ende_bleibt_die_betriebswahl_stehen(monkeypatch):
    from custom_components.heatnexus import climate as modul

    monkeypatch.setattr(modul, "heute", lambda: HEUTE)
    monkeypatch.setattr(modul, "async_call_later", lambda *_a: lambda: None)
    entity, koordinator = _entitaet(
        modul.WindhagerThermostatClimate,
        {f"{PRAEFIX}/3/50/0": "4", f"{PRAEFIX}/2/10/0": "0", OID: "24.12.2026"},
        prefix=PRAEFIX,
        id="SN1-15-0-1-1-0",
        ferien_ende="01.01.2009",
    )
    geschrieben = koordinator.client.geschrieben

    async def update(oid, wert):
        if oid == OID:
            raise OSError("Zeitüberschreitung")
        geschrieben.append((oid, wert))

    koordinator.client.update = update
    benachrichtigt = []
    koordinator.async_update_listeners = lambda: benachrichtigt.append(True)
    entity.hass = None
    entity.async_write_ha_state = lambda: None
    asyncio.run(entity.async_set_preset_mode("0"))
    assert geschrieben == [(f"{PRAEFIX}/3/50/0", "0")]
    assert entity._optimistic_mode == 0
    assert not benachrichtigt


@requires_ha()
@pytest.mark.parametrize(
    "beschreibung",
    [
        {"type": "select", "oid": f"{PRAEFIX}/3/50/0"},
        {"type": "climate", "prefix": PRAEFIX},
    ],
)
def test_die_erkennung_merkt_das_ende_an_der_betriebswahl(beschreibung):
    from custom_components.heatnexus.client import WindhagerHttpClient

    meta = {f"{PRAEFIX}/3/78/0": META}
    WindhagerHttpClient._ferienende_merken(beschreibung, meta)
    assert beschreibung["ferien_ende"] == "01.01.2009"


@requires_ha()
def test_andere_auswahlen_beenden_kein_ferienprogramm():
    from custom_components.heatnexus.client import WindhagerHttpClient

    beschreibung = {"type": "select", "oid": f"{PRAEFIX}/3/58/0"}
    WindhagerHttpClient._ferienende_merken(beschreibung, {f"{PRAEFIX}/3/78/0": META})
    assert "ferien_ende" not in beschreibung


@requires_ha()
@pytest.mark.parametrize(
    ("dauer", "erwartet"),
    [("120", [("3/50", "0"), ("2/10", "0")]), ("0", [("3/50", "0")]), (None, [("3/50", "0")])],
)
def test_die_auswahl_der_betriebswahl_beendet_eine_laufende_vorgabe(monkeypatch, dauer, erwartet):
    from custom_components.heatnexus import select as modul

    monkeypatch.setattr(modul, "async_dispatcher_send", lambda *_: None)
    entity, koordinator = _entitaet(
        modul.WindhagerSelect,
        {f"{PRAEFIX}/3/50/0": "1", f"{PRAEFIX}/2/10/0": dauer},
        oid=f"{PRAEFIX}/3/50/0",
        type="select",
        enum="3/50",
    )
    asyncio.run(entity.async_select_option("Standby"))
    assert koordinator.client.geschrieben == [(f"{PRAEFIX}/{a}/0", w) for a, w in erwartet]
