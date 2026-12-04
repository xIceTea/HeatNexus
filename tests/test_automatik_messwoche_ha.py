"""Rechenwochen der Messung in der Laufzeit: nichts an die Steuerung, Block steht im gespeicherten Zustand."""

from __future__ import annotations

from . import test_automatik_ha as ha
from .conftest import requires_ha

pytestmark = requires_ha()

anlage = ha.anlage
szenario = ha.szenario


async def test_rechenwoche_gilt_als_beobachten_und_bleibt_nach_dem_neustart(hass, szenario):
    from custom_components.heatnexus.automatik.messwoche import HAETTE

    sz = await szenario(ws=False, modus="schalten")
    assert sz.laufzeit.beobachten is False
    sz.laufzeit.messblock = HAETTE
    assert sz.laufzeit.beobachten is True
    zustand = sz.laufzeit.als_dict()
    assert zustand["messblock"] == HAETTE
    sz.laufzeit._messwoche_laden({})
    assert sz.laufzeit.messblock is None
    sz.laufzeit._messwoche_laden(zustand)
    assert sz.laufzeit.beobachten is True
