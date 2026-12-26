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


async def test_rechenwoche_nimmt_nur_ww_zurueck_und_schreibt_danach_nichts(
    hass, szenario, monkeypatch
):
    """Zu Beginn der Rechenwoche geht nur die Rücknahme an die Steuerung, danach nichts mehr."""
    from custom_components.heatnexus.automatik import messwoche

    from . import test_automatik_ruecknahme as ruecknahme

    sz = await szenario(ws=False, modus="schalten")
    await sz.verwaltung.einstellen(ha.HEIZKREIS, {"messung": True})
    monkeypatch.setattr(messwoche, "block", lambda tag: messwoche.SCHREIBT)
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.messblock == messwoche.SCHREIBT
    ruecknahme._nur_ww(sz.laufzeit)
    sz.oids[ruecknahme.BETRIEBSWAHL] = "6"
    sz.geschrieben.clear()

    monkeypatch.setattr(messwoche, "block", lambda tag: messwoche.HAETTE)
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [(ruecknahme.BETRIEBSWAHL, "2")]
    assert sz.laufzeit.messblock == messwoche.HAETTE

    sz.oids[ruecknahme.BETRIEBSWAHL] = "2"
    sz.geschrieben.clear()
    await sz.takte(3)
    assert sz.geschrieben == []
    assert sz.laufzeit.beobachten is True


async def test_rechenwoche_laesst_eine_vorgabe_von_hand_stehen(szenario, freezer, monkeypatch):
    from custom_components.heatnexus.automatik import messwoche

    from . import test_automatik_ruecknahme as ruecknahme

    monkeypatch.setattr(messwoche, "block", lambda tag: messwoche.SCHREIBT)
    sz = await ruecknahme._eigene_absenkung(szenario, freezer)
    await sz.verwaltung.einstellen(ha.HEIZKREIS, {"messung": True})
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.messblock == messwoche.SCHREIBT
    sz.geschrieben.clear()
    ruecknahme._antwort_mit(sz, **{"1_1": "22.0"})

    monkeypatch.setattr(messwoche, "block", lambda tag: messwoche.HAETTE)
    await sz.laufzeit.auswerten()

    assert sz.geschrieben == []
    assert sz.laufzeit.messblock == messwoche.HAETTE


async def test_ausgeschaltet_gibt_es_keinen_block(hass, szenario, monkeypatch):
    from custom_components.heatnexus.automatik import messwoche

    sz = await szenario(ws=False, modus="schalten")
    await sz.verwaltung.einstellen(ha.HEIZKREIS, {"messung": True})
    monkeypatch.setattr(messwoche, "block", lambda tag: messwoche.HAETTE)
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.messblock == messwoche.HAETTE
    await sz.verwaltung.einstellen(ha.HEIZKREIS, {"aktiv": False})
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.messblock is None
