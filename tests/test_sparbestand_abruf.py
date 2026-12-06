"""Rechnung des Sparbestands an der Testanlage mit InfoWIN Touch 2: Anfragen je Durchlauf je Wahl.

Die Rechnung für die gespeicherte Wahl trifft den Umfang, den der Abruf selbst ausweist.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .anlagenkatalog import HOST, erkennen
from .conftest import requires_ha

pytestmark = requires_ha()

TOUCH_2 = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
TAKT = 300


@pytest.fixture
async def anlage(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.befund.laufzeit import abruf_je_teil
    from custom_components.heatnexus.const import DOMAIN, POLL_BEFUND, PROFIL_STANDARD

    client, _, daten = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = dict(TOUCH_2)
    client.update_interval = TAKT
    client.profil_waehlen(PROFIL_STANDARD)
    koordinator = SimpleNamespace(client=client, data=daten, takt=TAKT, label="Heizhaus")
    # Wie der Befund beim Start: alle Teile melden ihre Adressen an.
    for adressen in abruf_je_teil(koordinator).values():
        for oid in adressen:
            client.register_poll_oid(oid, POLL_BEFUND)
    eintrag = MockConfigEntry(domain=DOMAIN, data={}, options={})
    eintrag.add_to_hass(hass)
    return SimpleNamespace(client=client, koordinator=koordinator, eintrag=eintrag)


def _rechnung(hass, anlage, aus):
    from custom_components.heatnexus import sparbestand

    return sparbestand.rechnung(hass, anlage.eintrag, HOST, anlage.koordinator, aus)


def test_die_rechnung_ohne_abwahl_trifft_den_abruf(hass, anlage):
    gerechnet = _rechnung(hass, anlage, ())
    assert (
        gerechnet["standard"]["anfragen_je_durchlauf"]
        == (anlage.client.abrufumfang()["anfragen_je_durchlauf"])
    )
    assert gerechnet["aus"] == []


THERMOSTAT_RUHT = pytest.mark.xfail(
    strict=True, reason="Klima-Adressen ruhen erst mit dem abgeschalteten Thermostat im Abruf"
)


@pytest.mark.parametrize(
    "funktion", [pytest.param("thermostat", marks=THERMOSTAT_RUHT), "befund", "brennstoff"]
)
def test_jede_abwahl_spart(hass, anlage, funktion):
    heute = _rechnung(hass, anlage, ())["schongang"]["anfragen_je_durchlauf"]
    wahl = _rechnung(hass, anlage, [funktion])["schongang"]["anfragen_je_durchlauf"]
    assert wahl < heute


def test_alle_zusammen_sparen_am_meisten(hass, anlage):
    je = [
        _rechnung(hass, anlage, [f])["schongang"]["anfragen_je_durchlauf"]
        for f in ("thermostat", "befund", "brennstoff")
    ]
    alle = _rechnung(hass, anlage, ["thermostat", "automatik", "befund", "brennstoff"])
    assert alle["schongang"]["anfragen_je_durchlauf"] < min(je)
    assert alle["aus"] == ["thermostat", "automatik", "befund", "brennstoff"]


def test_der_abstand_im_schongang_folgt_den_anfragen(hass, anlage):
    heute = _rechnung(hass, anlage, ())
    alle = _rechnung(hass, anlage, ["thermostat", "befund", "brennstoff"])
    assert alle["schongang"]["abstand_s"] <= heute["schongang"]["abstand_s"]
    assert alle["standard"]["tage_bis_hinweis"] > heute["standard"]["tage_bis_hinweis"]
    assert alle["schongang"]["laufzeit_tage"] == 60


def test_die_rechnung_aendert_den_abruf_nicht(hass, anlage):
    vorher = (set(anlage.client.abrufplan), dict(anlage.client._dynamic_klassen))
    _rechnung(hass, anlage, ["thermostat", "befund", "brennstoff"])
    assert (set(anlage.client.abrufplan), dict(anlage.client._dynamic_klassen)) == vorher
    assert anlage.client.abgeschaltet == set()
