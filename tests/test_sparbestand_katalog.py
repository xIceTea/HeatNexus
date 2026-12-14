"""Sparbestand an jeder Testanlage: Die Wahl angewandt wie nach dem Neuladen, gegen die Rechnung.

Der Kern (Anlagenzustand, Geräteinfo, Wartung, jede Entität außerhalb der vier Funktionen) bleibt im
Plan; was nur Thermostat oder Befund lasen, geht. Die Rechnung trifft den Umfang, den der Abruf ausweist.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .anlagenkatalog import HOST, anlagen, erkennen
from .conftest import requires_ha

pytestmark = requires_ha()

TOUCH_2 = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
TAKT = 300
ALLE = ["thermostat", "automatik", "befund", "brennstoff"]


async def _anlage(hass, name: str, aus: list[str], profil: str, abstand_s: int | None = None):
    """Eine Testanlage, wie sie nach dem Laden mit dieser Wahl abruft."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import INTERNE_LESER, sparbestand
    from custom_components.heatnexus.const import DOMAIN, PROFIL_SCHONGANG

    client, _, daten = await erkennen(name, "betreiber")
    client.interne_leser = INTERNE_LESER
    client.geraeteinfo = dict(TOUCH_2)
    client.update_interval = TAKT
    client.profil_waehlen(profil)
    client.zugriffsprotokoll = SimpleNamespace(
        unter_budget=profil == PROFIL_SCHONGANG, abstand_s=abstand_s
    )
    koordinator = SimpleNamespace(client=client, data=daten, takt=TAKT, label="Heizhaus")
    eintrag = MockConfigEntry(domain=DOMAIN, data={}, options={HOST: {"funktionen_aus": aus}})
    eintrag.add_to_hass(hass)
    # Wie nach dem Neuladen: Der Abgleich hat abgeschaltet, Befund und Pflege melden ihre Teile an.
    beschreibungen = {d.get("id") for d in client.geraeteliste}
    for kennung in sparbestand.kennungen(hass, eintrag, koordinator, sparbestand.wirksam(aus)):
        if kennung in beschreibungen:
            client.entitaet_abgeschaltet(kennung)
    for oid, klasse in sparbestand.anmeldungen(
        hass, eintrag, koordinator, sparbestand.wirksam(aus)
    ).items():
        client.register_poll_oid(oid, klasse)
    return SimpleNamespace(client=client, koordinator=koordinator, eintrag=eintrag, daten=daten)


def _rechnung(hass, anlage, aus):
    from custom_components.heatnexus import sparbestand

    return sparbestand.rechnung(hass, anlage.eintrag, HOST, anlage.koordinator, aus)


def _kern(anlage, ohne: set[str]) -> set[str]:
    """Was der Kern liest: interne Leser, Wartung und jede eingeschaltete Entität außerhalb der Wahl."""
    from custom_components.heatnexus.befund.laufzeit import abruf_je_teil

    client = anlage.client
    entitaeten = {
        d["oid"]
        for d in client.geraeteliste
        if d.get("oid")
        and d.get("enabled_default", True)
        and d.get("id") not in ohne
        and client._liest_lookup(d)
    }
    return entitaeten | client._intern_gelesen() | abruf_je_teil(anlage.koordinator)["pflege"]


@pytest.mark.parametrize("name", anlagen())
async def test_kernadressen_bleiben_im_plan(hass, name):
    from custom_components.heatnexus import sparbestand
    from custom_components.heatnexus.befund.laufzeit import abruf_je_teil
    from custom_components.heatnexus.const import PROFIL_STANDARD
    from custom_components.heatnexus.sensor.anlagenzustand import adressen

    heute = await _anlage(hass, name, [], PROFIL_STANDARD)
    wahl = await _anlage(hass, name, ALLE, PROFIL_STANDARD)
    vorher, nachher = set(heute.client.abrufplan), set(wahl.client.abrufplan)
    abgewaehlt = sparbestand.kennungen(hass, wahl.eintrag, wahl.koordinator, ALLE)

    kern = _kern(wahl, abgewaehlt) & vorher
    assert kern <= nachher, sorted(kern - nachher)
    assert nachher <= vorher, sorted(nachher - vorher)
    # Der Anlagenzustand liest seine Kesselwerte selbst, das Schaubild die Zustände der Entitäten.
    assert set(adressen(wahl.client.devices)) & vorher <= nachher
    # Was nur Befund, Brennstoff oder Thermostat lasen, fällt weg.
    teile = abruf_je_teil(wahl.koordinator)
    nur_funktionen = (teile["befund"] | teile["brennstoff"]) - kern
    for kreis in (d for d in wahl.client.geraeteliste if d.get("type") == "climate"):
        nur_funktionen |= set(wahl.client.climate_oids(kreis.get("prefix", ""))) - kern
    assert not nur_funktionen & nachher, sorted(nur_funktionen & nachher)


@pytest.mark.parametrize("name", anlagen())
@pytest.mark.parametrize("profil", ["standard", "schongang"])
async def test_die_rechnung_trifft_den_abruf_mit_der_wahl(hass, name, profil):
    """Die Rechnung für eine Wahl ergibt, was der Abruf nach dem Neuladen selbst ausweist."""
    wahl = await _anlage(hass, name, ALLE, profil, abstand_s=1278)
    gerechnet = _rechnung(hass, wahl, ALLE)[profil]["anfragen_je_durchlauf"]
    assert gerechnet == pytest.approx(wahl.client.abrufumfang()["anfragen_je_durchlauf"], abs=0.05)


async def test_schongang_wie_am_pruefstand(hass):
    """`biowin-1415-touch2` am Prüfstand, Abstand 1278 s: 20,6 heute, 17,3 ohne Thermostat, Befund, Brennstoff.

    Die Nachbildung liegt in beiden Fällen um 0,9 höher; die Ersparnis stimmt genau.
    """
    from custom_components.heatnexus.const import PROFIL_SCHONGANG

    wahl = ["thermostat", "befund", "brennstoff"]
    anlage = await _anlage(hass, "biowin-1415-touch2", [], PROFIL_SCHONGANG, abstand_s=1278)
    heute = _rechnung(hass, anlage, [])["schongang"]["anfragen_je_durchlauf"]
    gewaehlt = _rechnung(hass, anlage, wahl)["schongang"]["anfragen_je_durchlauf"]
    assert heute == pytest.approx(20.6, abs=1.0)
    assert gewaehlt == pytest.approx(17.3, abs=1.0)
    assert heute - gewaehlt == pytest.approx(20.6 - 17.3, abs=0.2)


@pytest.mark.parametrize("name", anlagen())
@pytest.mark.parametrize("abstand_s", [300, 3600])
async def test_die_tagesklasse_folgt_dem_abstand_des_abrufs(hass, name, abstand_s):
    """Rechnung „heute“ im Schongang und Karte „Abruf“ nehmen denselben Abstand."""
    from custom_components.heatnexus.const import PROFIL_SCHONGANG

    anlage = await _anlage(hass, name, [], PROFIL_SCHONGANG, abstand_s=abstand_s)
    gerechnet = _rechnung(hass, anlage, [])["schongang"]["anfragen_je_durchlauf"]
    assert gerechnet == anlage.client.abrufumfang()["anfragen_je_durchlauf"]
