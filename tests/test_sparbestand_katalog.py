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


@pytest.mark.parametrize("name", anlagen())
@pytest.mark.parametrize("abstand_s", [300, 3600])
async def test_die_tagesklasse_folgt_dem_abstand_des_abrufs(hass, name, abstand_s):
    """Rechnung „heute“ im Schongang und Karte „Abruf“ nehmen denselben Abstand."""
    from custom_components.heatnexus.const import PROFIL_SCHONGANG

    anlage = await _anlage(hass, name, [], PROFIL_SCHONGANG, abstand_s=abstand_s)
    gerechnet = _rechnung(hass, anlage, [])["schongang"]["anfragen_je_durchlauf"]
    assert gerechnet == anlage.client.abrufumfang()["anfragen_je_durchlauf"]
