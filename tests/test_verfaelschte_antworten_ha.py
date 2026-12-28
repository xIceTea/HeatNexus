"""Eine eingerichtete Anlage übersteht unbrauchbare Antworten und zeigt danach wieder echte Werte."""

from __future__ import annotations

import json
import logging
import random

import pytest

from .anlagenkatalog import Nachspiel
from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from .test_anlagenkatalog_ha import _abbauen, _einrichten

# Je eine Steuerungs- und Kesselart; alle Anlagen dauerten in der CI zu lange.
BAUREIHEN = ("biowin-1403", "purowin-uml-puffer", "aerowin-deluxe", "logwin-puffer")
UNSINN = (
    *("nan", "inf", "-inf", "1e999", "", " ", "-", "-.-", "abc", "12,5", "-32768", "99999999999"),
    *("0x1F", "25:61", "<html></html>", "ü" * 400, None, True, 12.5, -7, {}, [], {"a": 1}, ["1"]),
)
KOERPER = (None, [], "text", 5, True, {}, {"value": None}, [None], {"OID": 3})


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


class Stoerung:
    """Schaltet die Antworten aller Nachspiele zwischen echt und verfälscht um."""

    def __init__(self, monkeypatch, saat: int) -> None:
        """Die Saat hält die Verfälschung von Lauf zu Lauf gleich."""
        self.art: str | None = None
        self.wuerfel = random.Random(saat)
        echt = Nachspiel.antwort

        def antwort(spiel, url):
            daten, status = echt(spiel, url)
            if self.art is None or status != 200:
                return daten, status
            if self.art == "koerper":
                return self.wuerfel.choice(KOERPER), 200
            return self._werte(daten), status

        monkeypatch.setattr(Nachspiel, "antwort", antwort)

    def _werte(self, daten):
        if isinstance(daten, list):
            return [self._werte(d) for d in daten]
        if isinstance(daten, dict) and "value" in daten:
            return daten | {"value": self.wuerfel.choice(UNSINN)}
        return daten


def _bild(hass) -> dict[str, str]:
    """Was die Anlage meldet; Zähler je Tag und Uhrzeiten hängen am Ablauf des Tests."""
    from homeassistant.helpers import entity_registry as er

    # Nach dem Einlesen bekommen Entitäten ihre endgültige ID; die Kennung bleibt.
    register = er.async_get(hass)
    return {
        e.unique_id if (e := register.async_get(z.entity_id)) else z.entity_id: z.state
        for z in hass.states.async_all()
        if z.domain in ("climate", "number", "select", "switch", "sensor", "binary_sensor")
    }


@pytest.mark.parametrize("anlage", BAUREIHEN)
async def test_unbrauchbare_antworten(hass, caplog, monkeypatch, anlage):
    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.dashboard import dashboard_konfiguration
    from custom_components.heatnexus.diagnostics import async_get_config_entry_diagnostics
    from custom_components.heatnexus.erkennungsstand import laufzeitdaten
    from custom_components.heatnexus.panel import panel_daten

    stoerung = Stoerung(monkeypatch, saat=1)
    eintrag = await _einrichten(hass, anlage, "alles")
    try:
        koordinatoren = list(laufzeitdaten(eintrag)["coordinators"].values())
        assert koordinatoren
        # Mit gemessenen Restwerten fällt auch auf, wenn eine Störung sie verfälscht.
        for sammler in befund_holen(hass).sammler.values():
            sammler.pflege_messen()
        await hass.async_block_till_done()
        vorher = _bild(hass)
        caplog.clear()
        caplog.set_level(logging.WARNING)
        unendlich: set[str] = set()
        for stoerung.art in ("werte", "koerper", "werte"):
            for k in koordinatoren:
                await k.async_refresh()
            await hass.async_block_till_done()
            for z in hass.states.async_all():
                if z.domain in ("sensor", "number") and z.state.lower() in ("nan", "inf", "-inf"):
                    unendlich.add(z.entity_id)
                try:
                    json.dumps(dict(z.attributes), default=str, allow_nan=False)
                except ValueError:
                    unendlich.add(f"{z.entity_id} (Attribut)")
        json.dumps(panel_daten(hass), default=str, allow_nan=False)
        assert dashboard_konfiguration(hass).get("views")
        json.dumps(
            await async_get_config_entry_diagnostics(hass, eintrag),
            default=str,
            allow_nan=False,
        )
        assert not unendlich, sorted(unendlich)
        # Der Grund steht im Ausnahmetext, nicht in der Meldung von Home Assistant.
        fehler = {
            f"{r.getMessage()[:200]}: {logging.Formatter().formatException(r.exc_info)[-500:]}"
            if r.exc_info
            else r.getMessage()[:300]
            for r in caplog.records
            if r.exc_info or r.levelno >= logging.ERROR
        }
        assert not fehler, "\n".join(sorted(fehler))

        stoerung.art = None
        for k in koordinatoren:
            k.client.nachholen(k.client.abrufplan)
            await k.async_refresh()
            await k.async_refresh()
        await hass.async_block_till_done()
        nachher = _bild(hass)
        abweichend = {k: (v, nachher.get(k)) for k, v in vorher.items() if nachher.get(k) != v}
        assert not abweichend
    finally:
        await _abbauen(hass, eintrag)
