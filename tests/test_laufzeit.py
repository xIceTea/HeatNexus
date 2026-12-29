"""Laufzeit: wie lange das Aggregat läuft, gemessen an der Betriebsphase.

Der Stundenzähler der Anlage steht in ganzen Stunden und wird träge gelesen –
für einen Brand von vierzig Minuten taugt er nicht. Gemessen wird deshalb an
der Phase, und verglichen werden ihre Zahlencodes.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest

from .conftest import requires_ha
from .test_plattformen import _entitaet

pytestmark = requires_ha()

PHASE = "/1/60/0/2/1/0"
# 8 = Modulation (Lauf), 3 = Standby (Ruhe).
LAUF = "8"
RUHE = "3"


@pytest.fixture(autouse=True)
def _mittags(freezer):
    """Zurückdatierte Brände reichen sonst kurz nach Mitternacht in den Vortag."""
    freezer.move_to("2026-06-15 12:00:00")


@pytest.fixture(scope="module")
def sensoren():
    from custom_components.heatnexus import sensor

    return sensor


def _laufzeit(sensoren, wert, typ="laufzeit"):
    entity, koordinator = _entitaet(
        sensoren.WindhagerLaufzeitSensor,
        {PHASE: wert},
        oid=PHASE,
        type=typ,
        name="Laufzeit",
        laufphasen=[5, 6, 7, 8, 15, 16, 17],
    )
    return entity, koordinator


def _phase(entity, koordinator, wert):
    koordinator.data["oids"][PHASE] = wert
    entity._fortschreiben()


def _vorspulen(entity, minuten):
    """Den Beginn zurückdatieren – schneller als zu warten."""
    entity._beginn = entity._beginn - timedelta(minutes=minuten)


def test_ohne_phase_gibt_es_keine_dauer(sensoren):
    entity, _ = _laufzeit(sensoren, None)
    entity._fortschreiben()
    assert entity.native_value is None


def test_im_stillstand_beginnt_nichts(sensoren):
    entity, _ = _laufzeit(sensoren, RUHE)
    entity._fortschreiben()
    assert entity.native_value == 0
    assert entity.extra_state_attributes["laeuft"] is False


def test_der_lauf_beginnt_beim_verlassen_der_ruhe(sensoren):
    entity, koordinator = _laufzeit(sensoren, RUHE)
    entity._fortschreiben()
    _phase(entity, koordinator, LAUF)
    _vorspulen(entity, 40)
    assert entity.native_value == pytest.approx(40, abs=0.2)
    assert entity.extra_state_attributes["laeuft"] is True


def test_nach_dem_abschalten_steht_der_letzte_lauf(sensoren):
    """Ein Wert für beides: laufend steigt er, danach bleibt er stehen."""
    entity, koordinator = _laufzeit(sensoren, RUHE)
    entity._fortschreiben()
    _phase(entity, koordinator, LAUF)
    _vorspulen(entity, 40)
    assert entity.native_value == pytest.approx(40, abs=0.2)
    _phase(entity, koordinator, RUHE)
    assert entity.native_value == pytest.approx(40, abs=0.2)
    assert entity.extra_state_attributes["laeuft"] is False


def test_ausbrand_zaehlt_noch_zum_brand(sensoren):
    """17 ist Ausbrand – die Anlage arbeitet, also läuft die Uhr weiter."""
    entity, koordinator = _laufzeit(sensoren, LAUF)
    entity._fortschreiben()
    beginn = entity._beginn
    _phase(entity, koordinator, "17")
    assert entity._beginn == beginn


def test_der_tageswert_summiert_die_braende(sensoren):
    entity, koordinator = _laufzeit(sensoren, RUHE, typ="laufzeit_heute")
    entity._fortschreiben()
    for minuten in (40, 20):
        _phase(entity, koordinator, LAUF)
        _vorspulen(entity, minuten)
        _phase(entity, koordinator, RUHE)
    assert entity.native_value == pytest.approx(60, abs=0.4)


def test_der_laufende_brand_zaehlt_im_tageswert_mit(sensoren):
    entity, koordinator = _laufzeit(sensoren, RUHE, typ="laufzeit_heute")
    entity._fortschreiben()
    _phase(entity, koordinator, LAUF)
    _vorspulen(entity, 15)
    _phase(entity, koordinator, RUHE)
    _phase(entity, koordinator, LAUF)
    _vorspulen(entity, 5)
    assert entity.native_value == pytest.approx(20, abs=0.3)


@pytest.mark.parametrize(("danach", "laufend"), [(RUHE, 40), (LAUF, 0)])
def test_ein_ausfall_zaehlt_nicht_als_laufzeit(sensoren, freezer, danach, laufend):
    """Ohne Abruf ist unbekannt, wann der Brand endete; er gilt bis zum letzten gelesenen Takt."""
    entity, koordinator = _laufzeit(sensoren, LAUF)
    heute, _ = _laufzeit(sensoren, LAUF, typ="laufzeit_heute")
    heute.coordinator = koordinator
    for _ in range(5):
        entity._fortschreiben()
        heute._fortschreiben()
        freezer.tick(timedelta(minutes=10))
    freezer.tick(timedelta(hours=5))
    koordinator.data["oids"][PHASE] = danach
    entity._fortschreiben()
    heute._fortschreiben()
    assert entity.native_value == pytest.approx(laufend, abs=0.2)
    assert entity.extra_state_attributes["letzte_dauer"] == pytest.approx(40, abs=0.2)
    assert heute.native_value == pytest.approx(40, abs=0.2)


def test_ein_neuer_tag_beginnt_bei_null(sensoren):
    entity, koordinator = _laufzeit(sensoren, RUHE, typ="laufzeit_heute")
    entity._fortschreiben()
    _phase(entity, koordinator, LAUF)
    _vorspulen(entity, 40)
    _phase(entity, koordinator, RUHE)
    entity._tag = "2020-01-01"
    _phase(entity, koordinator, RUHE)
    assert entity.native_value == 0


def test_der_tageswert_traegt_den_tagesbeginn_als_ruecksetzpunkt(sensoren):
    """Ohne `last_reset` summiert die Langzeitstatistik über die Tage falsch."""
    from homeassistant.util import dt as dt_util

    entity, _ = _laufzeit(sensoren, RUHE, typ="laufzeit_heute")
    entity._fortschreiben()
    assert entity.last_reset == dt_util.start_of_local_day()


def test_der_zykluswert_hat_keinen_ruecksetzpunkt(sensoren):
    entity, _ = _laufzeit(sensoren, RUHE)
    entity._fortschreiben()
    assert entity.last_reset is None


def test_ein_brand_ueber_mitternacht_zaehlt_heute_erst_ab_mitternacht(sensoren):
    from homeassistant.util import dt as dt_util

    entity, koordinator = _laufzeit(sensoren, LAUF, typ="laufzeit_heute")
    entity._fortschreiben()
    seit_mitternacht = (dt_util.utcnow() - dt_util.start_of_local_day()).total_seconds() / 60
    entity._beginn = dt_util.start_of_local_day() - timedelta(minutes=30)
    assert entity.native_value == pytest.approx(seit_mitternacht, abs=0.3)
    _phase(entity, koordinator, RUHE)
    assert entity.native_value == pytest.approx(seit_mitternacht, abs=0.3)
    assert entity.extra_state_attributes["letzte_dauer"] == pytest.approx(
        seit_mitternacht + 30, abs=0.3
    )


@pytest.mark.parametrize(("gelesen", "danach"), [(False, 40), (True, 0.5)])
def test_ein_gemerkter_abruf_beginnt_keinen_lauf(sensoren, freezer, monkeypatch, gelesen, danach):
    """Nach einem Neustart steht die Phase noch auf Lauf, der Brand ist aber längst vorbei."""
    from homeassistant.util import dt as dt_util

    entity, koordinator = _laufzeit(sensoren, LAUF)
    koordinator.erste_antwort = asyncio.Event()
    if gelesen:
        koordinator.erste_antwort.set()
    jetzt = dt_util.utcnow()

    async def _stand():
        return {
            "beginn": (jetzt - timedelta(hours=2)).isoformat(),
            "zuletzt": (jetzt - timedelta(minutes=80)).isoformat(),
        }

    async def _nichts(_self):
        return None

    monkeypatch.setattr(entity, "_gemerkter_stand", _stand)
    monkeypatch.setattr(
        "homeassistant.helpers.update_coordinator.CoordinatorEntity.async_added_to_hass", _nichts
    )
    asyncio.run(entity.async_added_to_hass())
    freezer.tick(timedelta(seconds=30))
    _phase(entity, koordinator, RUHE)
    assert entity.native_value == pytest.approx(danach, abs=0.1)


def test_der_stand_steht_im_zustand(sensoren):
    """Nur so übersteht ein angefangener Brand den Neustart."""
    entity, koordinator = _laufzeit(sensoren, RUHE)
    entity._fortschreiben()
    _phase(entity, koordinator, LAUF)
    attribute = entity.extra_state_attributes
    assert attribute["beginn"]
    assert attribute["tag"]


# ---------------------------------------------------------------------------
# Was der Client daraus anlegt
# ---------------------------------------------------------------------------
@pytest.fixture
def client():
    from custom_components.heatnexus import client as modul

    c = modul.WindhagerHttpClient("192.0.2.10", "geheim")
    c.devices = [
        {
            "id": "SN1-phase",
            "oid": PHASE,
            "name": "Betriebsphase",
            "enum": "2/1",
            "type": "enum_sensor",
            "device_id": "SN1-3-0",
        },
        {"id": "SN1-kessel", "oid": "/1/60/0/0/7/0", "name": "Kesseltemperatur", "unit": "°C"},
    ]
    return c


def test_die_betriebsphase_bekommt_zwei_laufzeiten(client):
    client._laufzeit()
    neue = {d["id"]: d for d in client.devices if str(d.get("type", "")).startswith("laufzeit")}
    assert set(neue) == {"SN1-phase-laufzeit", "SN1-phase-laufzeit-heute"}
    assert neue["SN1-phase-laufzeit"]["name"] == "Laufzeit Zyklus"
    assert neue["SN1-phase-laufzeit"]["laufphasen"] == [5, 6, 7, 8, 15, 16, 17]
    assert all(d["enabled_default"] is False for d in neue.values())


def test_die_laufzeit_uebernimmt_keinen_fremden_deutschen_namen(client):
    """Sie heißt nach sich selbst, nicht nach der Betriebsphase."""
    client.devices[0] = {**client.devices[0], "name": "Operating phase", "name_de": "Betriebsphase"}
    client._laufzeit()
    zyklus = next(d for d in client.devices if d["id"] == "SN1-phase-laufzeit")
    assert zyklus["name"] == "Laufzeit Zyklus"
    assert "name_de" not in zyklus


def test_ohne_bekannte_laufphasen_entsteht_nichts(client):
    """Eine unbekannte Tabelle wird nicht geraten."""
    client.devices[0]["enum"] = "99/99"
    client._laufzeit()
    assert not any(str(d.get("type", "")).startswith("laufzeit") for d in client.devices)


def test_auch_die_waermepumpe_bekommt_ihre_dauer(client):
    """Ihre Zustandstabelle ist `50/6`: Heizen, Kühlen, Abtauen, Silentmode."""
    client.devices[0]["enum"] = "50/6"
    client._laufzeit()
    neue = [d for d in client.devices if str(d.get("type", "")).startswith("laufzeit")]
    assert len(neue) == 2
    assert neue[0]["laufphasen"] == [4, 5, 6, 7, 8, 9]


# Home Assistant schreibt Attribute nur, solange eine Entität verfügbar ist.
# Ohne Wert entfernt und neu angelegt, fehlten `heute` und `tag` – die
# Tagessumme begänne bei null.
def test_die_laufzeit_ohne_phase_bleibt_verfuegbar(sensoren):
    """Sonst verliert die Tagessumme ihren Stand."""
    entity, koordinator = _laufzeit(sensoren, LAUF, typ="laufzeit_heute")
    _phase(entity, koordinator, RUHE)

    koordinator.data["oids"][PHASE] = None
    koordinator.last_update_success = True

    assert entity.available, "Ohne Verfügbarkeit gehen heute und tag verloren"
    assert entity.extra_state_attributes["tag"] is not None


def test_der_gemeldete_ausfall_beginnt_keinen_neuen_lauf(sensoren, freezer):
    """Der dritte Fehlschlag weckt mit der alten Phase; danach stand der letzte Lauf auf 0."""
    entity, koordinator = _laufzeit(sensoren, LAUF)
    entity.async_write_ha_state = lambda: None
    koordinator.last_update_success = True
    for _ in range(5):
        entity._handle_coordinator_update()
        freezer.tick(timedelta(minutes=10))
    freezer.tick(timedelta(minutes=10))
    koordinator.last_update_success = False
    entity._handle_coordinator_update()
    koordinator.last_update_success = True
    koordinator.data["oids"][PHASE] = RUHE
    entity._handle_coordinator_update()
    assert entity.native_value == pytest.approx(40, abs=0.2)
