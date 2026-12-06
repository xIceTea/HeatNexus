"""Automatik im Sparbestand: abgewählt startet sie nicht, und ihr Nur-Warmwasser bleibt nicht stehen."""

from __future__ import annotations

import pytest

from . import test_automatik_ha as ha
from . import test_automatik_ruecknahme as ruecknahme
from .conftest import requires_ha

pytestmark = requires_ha()

anlage = ha.anlage
szenario = ha.szenario
HOST = "192.0.2.10"


def _abwaehlen(hass, eintrag, aus: list[str]) -> None:
    hass.config_entries.async_update_entry(eintrag, options={HOST: {"funktionen_aus": aus}})


@pytest.mark.parametrize("aus", [["automatik"], ["thermostat"]])
async def test_abgewaehlt_startet_die_automatik_nicht(hass, szenario, aus):
    sz = await szenario(ws=False)
    zustand = sz.laufzeit.als_dict()
    _abwaehlen(hass, sz.eintrag, aus)

    assert await sz.neu_starten(zustand) is None


async def test_gewaehlt_startet_sie_wie_bisher(hass, szenario):
    sz = await szenario(ws=False)
    zustand = sz.laufzeit.als_dict()
    _abwaehlen(hass, sz.eintrag, ["befund"])

    assert await sz.neu_starten(zustand) is not None


async def test_beim_abwaehlen_kommt_die_betriebswahl_zurueck(hass, szenario):
    """Das Neuladen nach der Wahl stoppt die Automatik; `3/50` = 6 liefe sonst nie ab."""
    sz = await szenario(ws=False, modus="schalten")
    ruecknahme._nur_ww(sz.laufzeit)
    sz.oids[ruecknahme.BETRIEBSWAHL] = "6"
    sz.geschrieben.clear()
    _abwaehlen(hass, sz.eintrag, ["automatik"])

    await sz.verwaltung.eintrag_stoppen(sz.eintrag)

    assert sz.geschrieben == [(ruecknahme.BETRIEBSWAHL, "2")]


@pytest.mark.parametrize("aus", [["automatik"], ["thermostat"]])
async def test_abgewaehlt_laesst_sie_sich_nicht_anlegen(hass, szenario, aus):
    """Die Abwahl gilt, bis der Nutzer sie im Sparbestand zurücknimmt."""
    sz = await szenario(einrichten=False)
    _abwaehlen(hass, sz.eintrag, aus)

    antwort = await sz.senden(
        type="heatnexus/automatik/einrichten",
        heizkreis=ha.HEIZKREIS,
        raeume=["sensor.wohnzimmer"],
        wetter="weather.home",
    )

    assert antwort["error"]["code"] == "ungueltig"
    assert "reduced set" in antwort["error"]["message"]
    assert ha.HEIZKREIS not in sz.verwaltung.laufzeiten
    assert ha.HEIZKREIS not in sz.verwaltung._daten["heizkreise"]
