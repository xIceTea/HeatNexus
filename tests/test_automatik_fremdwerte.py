"""Fremde Eingaben der Automatik: Werte, die keine Zahl sind, und ein beschädigter Zustand."""

from __future__ import annotations

import math

import pytest

from . import test_automatik_ha as ha
from .conftest import requires_ha

pytestmark = requires_ha()

anlage = ha.anlage
szenario = ha.szenario


@pytest.mark.parametrize("unsinn", ["nan", "inf", "-inf"])
async def test_aussenfuehler_ohne_endliche_zahl_zaehlt_nicht(hass, szenario, unsinn):
    """Ein eigener Außenfühler meldet „nan“; die gedämpfte Außentemperatur bleibt eine Zahl."""
    hass.states.async_set("sensor.aussen", "8.0", {"device_class": "temperature"})
    sz = await szenario(ws=False, aussen="sensor.aussen")
    await sz.takte(1)
    vorher = sz.laufzeit.stufen

    hass.states.async_set("sensor.aussen", unsinn, {"device_class": "temperature"})
    await sz.takte(1)

    assert sz.laufzeit.lage.at is None
    assert sz.laufzeit.stufen is not None
    assert all(math.isfinite(stufe) for stufe in sz.laufzeit.stufen)
    assert sz.laufzeit.stufen == vorher


async def test_zustand_ohne_lesbare_daempfung_startet_trotzdem(hass, szenario):
    """Eine gespeicherte Dämpfung ohne Zahlen hält die Automatik nicht vom Start ab."""
    sz = await szenario(ws=False)
    await sz.takte(1)
    zustand = sz.laufzeit.als_dict()

    for kaputt in ([None, None], [], ["x", 1.0], [float("nan"), 2.0]):
        laufzeit = await sz.neu_starten({**zustand, "stufen": kaputt})
        assert laufzeit is not None, kaputt
        await laufzeit.auswerten()
        assert all(math.isfinite(stufe) for stufe in laufzeit.stufen)
