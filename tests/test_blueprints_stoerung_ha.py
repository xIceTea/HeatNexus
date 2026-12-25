"""Die Vorlage „Störung melden“ läuft in Home Assistant, mit mehreren Störungen zugleich."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
import shutil
from typing import Any

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

VORLAGEN = (
    Path(__file__).parent.parent / "custom_components" / "heatnexus" / "blueprints" / "automation"
)
SENSOR = "binary_sensor.stoerung"
KLARTEXT = "sensor.meldung"
STUNDE = 3600
ASCHE, TUER = "I519", "E346"


def _texte(*codes: str) -> list[str]:
    from custom_components.heatnexus.error_texts import parse_messages

    return [m["text"] for m in parse_messages("PUR 09" + "  ".join(codes))]


class Anlage:
    """Der Störungssensor, die Automation aus der Vorlage und eine Uhr zum Vorstellen."""

    def __init__(self, hass: Any, sensor: str) -> None:
        """Der Verlauf hält jede ausgeführte Aktion mit ihrem Text fest."""
        self.hass, self.sensor, self.versatz = hass, sensor, 0.0
        self.verlauf: list[tuple[str, str]] = []

    async def ruhe(self) -> None:
        # Der Lauf wartet auf die Entwarnung; `async_block_till_done` wartete mit.
        for _ in range(100):
            await asyncio.sleep(0)

    async def zustand(self, zustand: str, attribute: dict | None = None, **mehr: Any) -> None:
        self.hass.states.async_set(self.sensor, zustand, attribute, **mehr)
        await self.ruhe()

    async def meldet(self, *codes: str, neu_schreiben: bool = False, **attribute: Any) -> None:
        texte = _texte(*codes)
        text = " | ".join(texte)
        if self.sensor == SENSOR:
            werte = {"anzahl": len(texte), "stoerungstext": text, **attribute}
            await self.zustand("on" if codes else "off", werte, force_update=neu_schreiben)
            return
        werte = {"anzahl": len(texte), "stoerung_aktiv": bool(codes), **attribute}
        await self.zustand(text or "Keine Störung", werte, force_update=neu_schreiben)

    async def vergeht(self, sekunden: float) -> None:
        self.versatz += sekunden
        await self.ruhe()

    def art(self, art: str) -> list[str]:
        return [text for name, text in self.verlauf if name == art]


async def _einrichten(hass, monkeypatch, sensor: str, **eingaben: Any) -> Anlage:
    from homeassistant.core import callback
    from homeassistant.setup import async_setup_component

    anlage = Anlage(hass, sensor)
    uhr = hass.loop.time
    monkeypatch.setattr(hass.loop, "time", lambda: uhr() + anlage.versatz)
    ziel = hass.config.path("blueprints", "automation")
    await hass.async_add_executor_job(lambda: shutil.copytree(VORLAGEN, ziel, dirs_exist_ok=True))
    for art in ("stoerung", "erinnerung", "entwarnung"):

        @callback
        def merken(ereignis, art=art) -> None:
            anlage.verlauf.append((art, ereignis.data["text"]))

        hass.bus.async_listen(art, merken)
    await anlage.meldet()
    meldung = {"text": "{{ anzahl }}: {{ stoerungstext }}"}
    konfig = {
        "id": "stoerung",
        "alias": "stoerung",
        "use_blueprint": {
            "path": "heatnexus/stoerung_melden.yaml",
            "input": {
                "meldung": sensor,
                "aktion_stoerung": [{"event": "stoerung", "event_data": meldung}],
                "aktion_erinnerung": [{"event": "erinnerung", "event_data": meldung}],
                "aktion_entwarnung": [{"event": "entwarnung", "event_data": meldung}],
                **eingaben,
            },
        },
    }
    assert await async_setup_component(hass, "automation", {"automation": [konfig]})
    await hass.async_block_till_done()
    return anlage


async def _beenden(hass) -> None:
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "automation.stoerung"}, blocking=True
    )


@pytest.fixture(params=[SENSOR, KLARTEXT])
async def anlage(hass, monkeypatch, request) -> AsyncIterator[Anlage]:
    """Störungssensor und der Klartext-Sensor aus früher angelegten Automationen."""
    yield await _einrichten(hass, monkeypatch, request.param)
    await _beenden(hass)


def _soll(*codes: str) -> str:
    texte = _texte(*codes)
    return f"{len(texte)}: {' | '.join(texte)}"


async def test_eine_weitere_stoerung_wird_gemeldet(anlage):
    await anlage.meldet(ASCHE)
    await anlage.meldet(ASCHE, TUER)
    assert anlage.verlauf == [("stoerung", _soll(ASCHE)), ("stoerung", _soll(ASCHE, TUER))]


async def test_eine_andere_stoerung_wird_gemeldet(anlage):
    await anlage.meldet(ASCHE)
    await anlage.meldet(TUER)
    assert anlage.verlauf == [("stoerung", _soll(ASCHE)), ("stoerung", _soll(TUER))]


async def test_eine_zweite_stoerung_mit_gleichem_text_wird_gemeldet(anlage):
    """Zwei unbekannte Codes tragen denselben Text; es zählt, wie oft er dasteht."""
    await anlage.meldet("E9901")
    await anlage.meldet("E9901", "E9902")
    assert len(anlage.art("stoerung")) == 2


async def test_eine_wiederkehrende_stoerung_wird_erneut_gemeldet(anlage):
    await anlage.meldet(ASCHE)
    await anlage.meldet(ASCHE, TUER)
    await anlage.meldet(ASCHE)
    await anlage.meldet(ASCHE, TUER)
    assert anlage.art("stoerung") == [_soll(ASCHE), _soll(ASCHE, TUER), _soll(ASCHE, TUER)]


async def test_eine_verschwundene_stoerung_ist_keine_neue(anlage):
    await anlage.meldet(ASCHE, TUER)
    await anlage.meldet(ASCHE)
    assert anlage.verlauf == [("stoerung", _soll(ASCHE, TUER))]


async def test_reihenfolge_nebentext_und_neuschreiben_melden_nichts(anlage):
    await anlage.meldet(ASCHE, TUER)
    await anlage.meldet(TUER, ASCHE)
    await anlage.meldet(TUER, ASCHE, rohwert="PUR 09E346  I519", friendly_name="Störung")
    await anlage.meldet(TUER, ASCHE, neu_schreiben=True)
    assert anlage.verlauf == [("stoerung", _soll(ASCHE, TUER))]


@pytest.mark.parametrize("ausfall", ["unavailable", "unknown"])
async def test_nach_einem_ausfall_zaehlt_nur_was_neu_ist(anlage, ausfall):
    await anlage.meldet(ASCHE)
    await anlage.zustand(ausfall)
    await anlage.meldet(ASCHE)
    assert anlage.verlauf == [("stoerung", _soll(ASCHE))]

    await anlage.zustand(ausfall)
    await anlage.meldet(ASCHE, TUER)
    assert anlage.verlauf[1:] == [("stoerung", _soll(ASCHE, TUER))]


async def test_nach_einem_ausfall_folgt_die_entwarnung_einmal(anlage):
    await anlage.meldet(ASCHE)
    await anlage.zustand("unavailable")
    await anlage.meldet()
    assert anlage.verlauf == [("stoerung", _soll(ASCHE)), ("entwarnung", _soll(ASCHE))]


async def test_eine_stoerung_waehrend_des_ausfalls_wird_gemeldet(anlage):
    await anlage.zustand("unavailable")
    await anlage.meldet(TUER)
    assert anlage.verlauf == [("stoerung", _soll(TUER))]


async def test_nach_der_entwarnung_zaehlt_dieselbe_stoerung_wieder(anlage):
    await anlage.meldet(ASCHE)
    await anlage.meldet(ASCHE, TUER)
    await anlage.meldet()
    await anlage.meldet(ASCHE)
    assert [art for art, _ in anlage.verlauf] == ["stoerung", "stoerung", "entwarnung", "stoerung"]


async def test_die_erinnerung_nennt_was_noch_ansteht_und_verschiebt_sich_nicht(anlage):
    await anlage.meldet(ASCHE, TUER)
    await anlage.vergeht(20 * STUNDE)
    await anlage.meldet(ASCHE)
    await anlage.vergeht(3 * STUNDE)
    assert anlage.art("erinnerung") == []
    await anlage.vergeht(2 * STUNDE)
    assert anlage.art("erinnerung") == [_soll(ASCHE)]
    await anlage.vergeht(23 * STUNDE)
    assert len(anlage.art("erinnerung")) == 1
    await anlage.vergeht(2 * STUNDE)
    assert len(anlage.art("erinnerung")) == 2


async def test_nach_einer_weiteren_stoerung_beginnt_der_abstand_neu(anlage):
    await anlage.meldet(ASCHE)
    await anlage.vergeht(20 * STUNDE)
    await anlage.meldet(ASCHE, TUER)
    await anlage.vergeht(20 * STUNDE)
    assert anlage.art("erinnerung") == []
    await anlage.vergeht(5 * STUNDE)
    assert anlage.art("erinnerung") == [_soll(ASCHE, TUER)]


async def test_ohne_erinnern_bleiben_neue_stoerung_und_entwarnung(hass, monkeypatch):
    anlage = await _einrichten(hass, monkeypatch, SENSOR, erinnern=False, abstand="01:00:00")
    await anlage.meldet(ASCHE)
    await anlage.vergeht(5 * STUNDE)
    await anlage.meldet(ASCHE, TUER)
    await anlage.meldet()
    assert [art for art, _ in anlage.verlauf] == ["stoerung", "stoerung", "entwarnung"]


async def test_eine_stoerung_waehrend_der_aktion_geht_nicht_verloren(hass, monkeypatch):
    """Wartet die eigene Aktion noch, folgt die Meldung danach."""
    text = {"text": "{{ anzahl }}: {{ stoerungstext }}"}
    aktion = [{"event": "stoerung", "event_data": text}, {"delay": 600}]
    anlage = await _einrichten(hass, monkeypatch, SENSOR, aktion_stoerung=aktion)
    await anlage.meldet(ASCHE)
    await anlage.meldet(ASCHE, TUER)
    await anlage.vergeht(601)
    assert anlage.verlauf == [("stoerung", _soll(ASCHE)), ("stoerung", _soll(ASCHE, TUER))]
    await _beenden(hass)


async def test_von_hand_gestartet_ohne_stoerung_endet_der_lauf(anlage):
    """„Ausführen“ übergeht die Bedingungen und probiert die Aktionen durch."""
    await anlage.hass.services.async_call(
        "automation", "trigger", {"entity_id": "automation.stoerung"}
    )
    await anlage.ruhe()
    assert [art for art, _ in anlage.verlauf] == ["stoerung", "entwarnung"]
    assert anlage.hass.states.get("automation.stoerung").attributes["current"] == 0


async def test_leerraum_im_text_haelt_den_lauf_nicht_beschaeftigt(anlage):
    """Vorlagen kürzen Leerraum am Rand; der Vergleich darf daran nicht hängen."""
    await anlage.meldet(ASCHE)
    if anlage.sensor == SENSOR:
        await anlage.zustand("on", {"anzahl": 1, "stoerungstext": " Tür offen "})
    else:
        await anlage.zustand(" Tür offen ", {"anzahl": 1, "stoerung_aktiv": True})
    await anlage.vergeht(1)
    assert anlage.verlauf == [("stoerung", _soll(ASCHE)), ("stoerung", "1: Tür offen")]


async def test_eine_stoerung_waehrend_der_entwarnung_wird_sofort_gemeldet(hass, monkeypatch):
    aktion = [{"delay": 600}]
    anlage = await _einrichten(hass, monkeypatch, SENSOR, aktion_entwarnung=aktion)
    await anlage.meldet(ASCHE)
    await anlage.meldet()
    await anlage.meldet(ASCHE)
    assert len(anlage.art("stoerung")) == 2
    await _beenden(hass)
