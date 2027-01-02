"""Automatik in Home Assistant: Einrichten, Beobachten, Schalten, Rechte.

Die Anlage ist eine Attrappe; geprüft wird, was an ihren Client geschrieben
wird und was nicht.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from functools import partial
import json
import logging
import math
from types import SimpleNamespace
from typing import Any

import pytest

from .conftest import felder, requires_ha

pytestmark = requires_ha()

PREFIX = "/1/15/0"
HEIZKREIS = "SN1-2-0"
ANLAGE = "Anlage A"
# 08:00 in der Zeitzone der Testumgebung; erst nach der Anmeldung setzen, sonst gilt das Token nicht.
MORGEN = "2026-09-27 15:00:00+00:00"
NACHT = "2026-09-27 09:00:00+00:00"
# Die Absenkung am Sonnentag der Attrappe und ihre Rücknahme.
ABSENKUNG = [(f"{PREFIX}/3/4/0", "19.5"), (f"{PREFIX}/2/10/0", "400")]
ENDE = (f"{PREFIX}/2/10/0", "0")


class Client:
    def __init__(self) -> None:
        """Merkt sich jeden Schreibvorgang; mit `ablehnen` scheitert jeder."""
        self.geschrieben: list[tuple[str, str]] = []
        self.ablehnen = False
        self.parameter: dict[str, str] = {}
        self.abfragen: list[list[str]] = []

    def gemeldeter_wert(self, _oid: str) -> str | None:
        return None

    async def fetch_oids(self, oids) -> dict:
        """Liefert `parameter`; unbekannte Adressen meldet die Anlage ohne Wert."""
        self.abfragen.append(list(oids))
        return {oid: self.parameter.get(oid) for oid in oids}

    async def update(self, oid: str, wert: str) -> None:
        if self.ablehnen:
            raise RuntimeError("abgelehnt")
        self.geschrieben.append((oid, wert))

    def register_poll_oid(self, oid: str, klasse: str | None = None) -> None:
        pass

    def unregister_poll_oid(self, oid: str, klasse: str | None = None) -> None:
        pass


class Coordinator:
    label = ANLAGE

    def __init__(self) -> None:
        """Ein Heizkreis mit Sollwert 21 °C in Programm 1."""
        self.client = Client()
        self.erste_antwort = asyncio.Event()
        self.erste_antwort.set()
        self.nachgefasst: list[tuple[list[str], dict]] = []
        # Antwortet die Anlage, liegt der letzte gelungene Abruf gerade zurück.
        self.antwortet = True
        self._gelesen_um: datetime | None = None
        self.data = {
            "devices": [
                {
                    "type": "climate",
                    "id": f"{HEIZKREIS}-thermostat",
                    "device_id": HEIZKREIS,
                    "prefix": PREFIX,
                    "device_name": "Heizkreis",
                    "preset_allowed": [0, 1, 2, 3, 4, 5, 6, 7],
                }
            ],
            "oids": {
                f"{PREFIX}/1/1/0": "21.0",
                f"{PREFIX}/3/50/0": "1",
                f"{PREFIX}/2/10/0": "0",
                f"{PREFIX}/0/0/0": "12.0",
                f"{PREFIX}/1/2/0": "35.0",
                f"{PREFIX}/2/9/0": "1",
                f"{PREFIX}/3/21/0": "18.0",
                f"{PREFIX}/3/2/0": "5.0",
            },
        }

    @property
    def gelesen_um(self) -> datetime | None:
        """Ende des letzten gelungenen Abrufs."""
        if self.antwortet:
            self._gelesen_um = _jetzt()
        return self._gelesen_um

    def async_add_listener(self, _rueckruf):
        return lambda: None

    async def werte_nachlesen(self, oids) -> dict:
        return {oid: self.data["oids"].get(oid) for oid in oids}

    def nachfassen(self, oids, **kwargs) -> None:
        """Merkt sich jedes gezielte Nachlesen; gelesen wird nichts."""
        self.nachgefasst.append((list(oids), kwargs))


@pytest.fixture
async def anlage(hass):
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.core import SupportsResponse
    from homeassistant.helpers import entity_registry as er
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.automatik.verwaltung import verwaltung_holen
    from custom_components.heatnexus.automatik.websocket import async_register_automatik
    from custom_components.heatnexus.const import DOMAIN

    hass.states.async_set("sensor.wohnzimmer", "21.4", {"device_class": "temperature"})
    hass.states.async_set("weather.home", "sunny")

    async def prognose(call):
        heute = dt_util.now().replace(minute=0, second=0, microsecond=0)
        if call.data["type"] == "hourly":
            stunden = [heute.replace(hour=h) for h in range(24)]
            eintraege = [{"datetime": s.isoformat(), "cloud_coverage": 10} for s in stunden]
        else:
            eintraege = [{"datetime": heute.isoformat(), "temperature": 14, "templow": 6}]
        return {"weather.home": {"forecast": eintraege}}

    hass.services.async_register(
        "weather", "get_forecasts", prognose, supports_response=SupportsResponse.ONLY
    )
    eintrag = MockConfigEntry(domain=DOMAIN, state=ConfigEntryState.LOADED)
    eintrag.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "climate", DOMAIN, f"{HEIZKREIS}-thermostat", config_entry=eintrag
    )
    coordinator = Coordinator()
    eintrag.runtime_data = {"coordinators": {"192.0.2.10": coordinator}}
    async_register_automatik(hass)
    verwaltung = verwaltung_holen(hass)
    await verwaltung.eintrag_starten(eintrag)
    yield verwaltung, coordinator
    await verwaltung.eintrag_stoppen(eintrag)


@dataclass
class Szenario:
    """Eine eingerichtete Automatik mit Zugriff auf Anlage, Panel und Laufzeit."""

    hass: Any
    verwaltung: Any
    coordinator: Coordinator
    client: Any = None

    @property
    def laufzeit(self):
        return self.verwaltung.laufzeiten[HEIZKREIS]

    @property
    def eintrag(self):
        return self.hass.config_entries.async_entries("heatnexus")[0]

    @property
    def geschrieben(self) -> list[tuple[str, str]]:
        return self.coordinator.client.geschrieben

    @property
    def oids(self) -> dict[str, str]:
        return self.coordinator.data["oids"]

    @property
    def protokoll(self):
        return self.laufzeit.steller.stand.protokoll

    async def senden(self, **nachricht) -> dict:
        return await _senden(self.client, **nachricht)

    async def einrichten(self, *, direkt: bool = False, **konfig):
        """Über das Panel, ohne Client oder mit `direkt` über die Verwaltung."""
        felder = {"heizkreis": HEIZKREIS, "raeume": ["sensor.wohnzimmer"], "wetter": "weather.home"}
        felder |= konfig
        if self.client is None or direkt:
            await self.verwaltung.einrichten(self.eintrag, felder)
        else:
            antwort = await self.senden(type="heatnexus/automatik/einrichten", **felder)
            assert antwort["success"], antwort
        return self.laufzeit

    async def einstellen(self, **felder) -> dict:
        return await self.senden(
            type="heatnexus/automatik/einstellen", heizkreis=HEIZKREIS, **felder
        )

    async def modus(self, modus: str) -> None:
        if self.client is None:
            await self.verwaltung.einstellen(HEIZKREIS, {"modus": modus})
            return
        antwort = await self.einstellen(modus=modus)
        assert antwort["success"], antwort

    async def kreis(self) -> dict:
        return await _kreis(self.client)

    async def takte(self, anzahl: int | None = None) -> None:
        await _takte(self.laufzeit, anzahl)

    async def neu_starten(self, zustand: dict):
        """Die Laufzeit wie nach einem Neustart aus dem gegebenen Zustand; `None`, wenn sie nicht startet."""
        self.verwaltung.laufzeiten.pop(HEIZKREIS).stoppen()
        self.verwaltung._daten["heizkreise"][HEIZKREIS]["zustand"] = zustand
        await self.verwaltung._nachholen(self.eintrag)
        return self.verwaltung.laufzeiten.get(HEIZKREIS)


@pytest.fixture
def szenario(request, hass, hass_ws_client, anlage):
    """Eine Automatik aus kurzer Beschreibung, etwa `modus="schalten", takte=True`.

    `ws=False` richtet ohne Panel ein, `zeit=None` lässt die Uhr laufen, `einrichten=False`
    liefert nur Anlage und Panel.
    """
    verwaltung, coordinator = anlage

    async def bauen(
        *,
        zeit: str | None = MORGEN,
        ws: bool = True,
        einrichten: bool = True,
        modus: str | None = None,
        takte: bool = False,
        **konfig,
    ) -> Szenario:
        sz = Szenario(hass, verwaltung, coordinator)
        if ws:
            sz.client = await hass_ws_client(hass)
        if zeit is not None:
            # Erst bei Bedarf: `freezer` hält auch die Uhr an, nach der `asyncio.sleep` wartet.
            request.getfixturevalue("freezer").move_to(zeit)
        if einrichten:
            await sz.einrichten(**konfig)
        if modus is not None:
            await sz.modus(modus)
        if takte:
            await sz.takte()
        return sz

    return bauen


async def _senden(client, **nachricht) -> dict:
    await client.send_json_auto_id(nachricht)
    return await client.receive_json()


async def _kreis(client) -> dict:
    antwort = await _senden(client, type="heatnexus/automatik")
    assert antwort["success"], antwort
    (kreis,) = antwort["result"]["heizkreise"]
    return kreis


async def _einrichten(client) -> dict:
    return await _senden(
        client,
        type="heatnexus/automatik/einrichten",
        heizkreis=HEIZKREIS,
        heizflaechen="gemischt",
        raeume=["sensor.wohnzimmer"],
        wetter="weather.home",
    )


async def _schalten(client) -> None:
    antwort = await _senden(
        client, type="heatnexus/automatik/einstellen", heizkreis=HEIZKREIS, modus="schalten"
    )
    assert antwort["success"], antwort


async def _takte(laufzeit, anzahl: int | None = None) -> None:
    """So viele Fünf-Minuten-Takte, wie ein Beginn braucht."""
    for _ in range(anzahl or laufzeit.werte.beginn_laeufe):
        await laufzeit.auswerten(takt=True)


async def _eingerichtet(hass, verwaltung):
    await verwaltung.einrichten(
        hass.config_entries.async_entries("heatnexus")[0],
        {"heizkreis": HEIZKREIS, "raeume": ["sensor.wohnzimmer"], "wetter": "weather.home"},
    )
    return verwaltung.laufzeiten[HEIZKREIS]


def _issue(hass, art: str):
    """Die Reparaturmeldung `art` des Heizkreises, sonst `None`."""
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.hinweise import hinweis_kennung

    return ir.async_get(hass).async_get_issue(DOMAIN, hinweis_kennung(art, HEIZKREIS))


def _jetzt() -> datetime:
    from homeassistant.util import dt as dt_util

    return dt_util.now()


def _aufzeichnung(hass, monkeypatch, zustaende: dict) -> None:
    """Der Recorder liefert auf jede Abfrage die gegebenen Zustände."""
    import homeassistant.components.recorder as recorder

    class Instanz:
        async def async_add_executor_job(self, _aufgabe):
            return zustaende

    monkeypatch.setattr(recorder, "get_instance", lambda _hass: Instanz(), raising=False)
    hass.config.components.add("recorder")


def _thermostat(hass, entity_id: str, ist: float, ziel: float, aktion: str = "idle") -> None:
    attribute = {"current_temperature": ist, "temperature": ziel, "hvac_action": aktion}
    hass.states.async_set(entity_id, "heat", attribute)


# --- Empfehlen ----------------------------------------------------------------
async def test_empfehlen_legt_eine_empfehlung_an_und_meldet_sie(hass, szenario):
    from homeassistant.core import callback

    ereignisse = []

    @callback
    def merken(ereignis) -> None:
        ereignisse.append(ereignis)

    hass.bus.async_listen("heatnexus_automatik_empfehlung", merken)
    hass.config.language = "en"
    sz = await szenario(modus="empfehlen")
    laufzeit = sz.laufzeit
    assert laufzeit.empfehlung is None
    await sz.takte()
    await hass.async_block_till_done()

    assert laufzeit.empfehlung is not None
    assert laufzeit.empfehlung["zustand"] == "sonnentag"
    assert laufzeit.als_dict()["empfehlung"] == laufzeit.empfehlung
    assert laufzeit.zustand.value == "programm"
    assert laufzeit.begruendung.startswith("Empfehlung: ")
    assert sz.geschrieben == []
    assert len(ereignisse) == 1
    daten = ereignisse[0].data
    assert (daten["heizkreis"], daten["zustand"], daten["taste"]) == (HEIZKREIS, "sonnentag", None)
    assert daten["name"] == f"{ANLAGE} · Heizkreis"
    assert daten["begruendung"] != laufzeit.empfehlung["begruendung"]
    # Ereignisdaten lesen Vorlagen; vor der Einheit steht ein normales Leerzeichen.
    assert " °C" in daten["begruendung"] and "\u202f" not in daten["begruendung"]
    assert "\u202f°C" in laufzeit.empfehlung["begruendung"]

    await sz.takte()
    await hass.async_block_till_done()
    assert len(ereignisse) == 1

    await sz.verwaltung.empfehlung_uebernehmen(HEIZKREIS)
    assert sz.geschrieben == ABSENKUNG
    assert laufzeit.empfehlung is None


async def test_empfehlung_als_sensor_und_taste(hass, szenario):
    from homeassistant.helpers import entity_registry as er
    from homeassistant.setup import async_setup_component
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    from custom_components.heatnexus.automatik.entitaeten import KLASSEN
    from custom_components.heatnexus.automatik.verwaltung import unique_id

    sz = await szenario(modus="empfehlen", takte=True)
    laufzeit = sz.laufzeit
    assert await async_setup_component(hass, "button", {})
    arten = (
        ("empfehlung", "sensor"),
        ("empfehlung_uebernehmen", "button"),
        ("empfehlung_verwerfen", "button"),
    )
    for art, domaene in arten:
        plattform = MockEntityPlatform(hass, domain=domaene, platform_name="heatnexus")
        # Ein Gerät hängt nur an einer Entität, deren Plattform einen Config-Eintrag hat.
        plattform.config_entry = sz.eintrag
        await plattform.async_add_entities([KLASSEN[art](sz.verwaltung, HEIZKREIS)])
    await hass.async_block_till_done()

    reg = er.async_get(hass)
    sensor, taste, verwerfen = (
        reg.async_get_entity_id(domaene, "heatnexus", unique_id(HEIZKREIS, art))
        for art, domaene in arten
    )
    assert hass.states.get(sensor).state == "sonnentag"
    assert hass.states.get(sensor).attributes["seit"] == laufzeit.empfehlung["seit"]
    begruendung = hass.states.get(sensor).attributes["begruendung"]
    assert " °C" in begruendung and "\u202f" not in begruendung
    zustand = KLASSEN["zustand"](sz.verwaltung, HEIZKREIS)
    zustand.hass = hass
    assert "\u202f" not in str(zustand.extra_state_attributes)
    assert hass.states.get(taste).state != "unavailable"
    assert hass.states.get(verwerfen).state != "unavailable"

    await hass.services.async_call("button", "press", {"entity_id": taste}, blocking=True)
    await hass.async_block_till_done()
    assert laufzeit.empfehlung is None
    assert hass.states.get(sensor).state == "keine"
    assert hass.states.get(taste).state == "unavailable"


async def test_entitaeten_heissen_in_der_sprache_der_anlage(
    hass, szenario, enable_custom_integrations
):
    """Wie die Datenpunkte folgt der Name der Anlage, nicht der Systemsprache."""
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    from custom_components.heatnexus.automatik.entitaeten import KLASSEN
    from custom_components.heatnexus.automatik.verwaltung import unique_id

    sz = await szenario(modus="empfehlen", takte=True)
    hass.config.language = "en"
    hass.config_entries.async_update_entry(
        sz.eintrag, options={"sprache": "en", "sprache_anlage": "de"}
    )
    plattform = MockEntityPlatform(hass, domain="sensor", platform_name="heatnexus")
    plattform.config_entry = sz.eintrag
    # Ältere Home-Assistant-Fassungen laden die Übersetzungen an der Plattform selbst.
    await getattr(plattform, "platform_data", plattform).async_load_translations()
    await plattform.async_add_entities([KLASSEN["empfehlung"](sz.verwaltung, HEIZKREIS)])
    await hass.async_block_till_done()

    eintrag = er.async_get(hass).async_get(
        er.async_get(hass).async_get_entity_id(
            "sensor", "heatnexus", unique_id(HEIZKREIS, "empfehlung")
        )
    )
    assert eintrag.original_name == "Empfehlung"
    # Die entity_id folgt wie bei Home Assistant der englischen Übersetzung.
    assert eintrag.entity_id.endswith("_recommendation"), eintrag.entity_id


@pytest.mark.parametrize("melden", [True, False])
async def test_empfehlung_steht_in_der_seitenleiste_bis_sie_erledigt_ist(hass, szenario, melden):
    from homeassistant.components.persistent_notification import (
        _async_get_or_create_notifications,
    )

    sz = await szenario()
    if not melden:
        await sz.einstellen(eigene={"melden": False})
    await sz.modus("empfehlen")
    await sz.takte()
    kennung = f"heatnexus_empfehlung_{HEIZKREIS}"
    meldungen = _async_get_or_create_notifications(hass)
    assert (kennung in meldungen) is melden
    if melden:
        assert "/heatnexus-anlage" in meldungen[kennung]["message"]
        assert meldungen[kennung]["title"].endswith(f"{ANLAGE} · Heizkreis")

    await sz.verwaltung.empfehlung_verwerfen(HEIZKREIS)
    assert kennung not in _async_get_or_create_notifications(hass)


async def test_empfehlung_bleibt_bis_sie_ueberholt_ist(szenario, freezer):
    laufzeit = (await szenario(modus="empfehlen", takte=True)).laufzeit

    freezer.tick(timedelta(minutes=5))
    await laufzeit.auswerten()
    assert laufzeit.empfehlung is not None

    freezer.tick(timedelta(hours=7))
    await laufzeit.auswerten()
    assert laufzeit.empfehlung is None


async def test_wechsel_zum_schalten_verwirft_die_empfehlung(szenario):
    sz = await szenario(modus="empfehlen", takte=True)

    await sz.modus("schalten")

    assert sz.laufzeit.empfehlung is None


async def test_vorgemerkte_eingriffe_zaehlen_das_ganze_protokoll(szenario):
    """Das Panel zeigt nur die jüngsten Einträge; die Zahl zählt alle, ohne nachgespielte."""
    sz = await szenario()
    zeit = "2026-11-18T10:00:00+00:00"
    eintrag = {"zeit": zeit, "art": "haette", "text": "Absenkung"}
    steller = sz.laufzeit.steller
    alle = (*[dict(eintrag) for _ in range(30)], {**eintrag, "nachgespielt": True})
    steller.stand = replace(steller.stand, protokoll=alle)

    kreis = await sz.kreis()

    assert kreis["vorgemerkt"] == 30
    assert len(kreis["protokoll"]) < 30


@pytest.mark.parametrize("modus", ["empfehlen", "beobachten"])
async def test_wechsel_weg_vom_schalten_beendet_den_eingriff_und_rechnet_neu(szenario, modus):
    sz = await szenario(modus="schalten", takte=True)
    assert sz.geschrieben == ABSENKUNG
    sz.geschrieben.clear()
    # Bis zum nächsten Abruf zeigt `1/1` noch den geschriebenen Wert.
    sz.oids[f"{PREFIX}/1/1/0"] = "19.5"

    antwort = await sz.einstellen(modus=modus)

    assert antwort["success"], antwort
    assert sz.geschrieben == [ENDE]
    await sz.takte()
    if modus == "empfehlen":
        assert sz.laufzeit.empfehlung["zustand"] == "sonnentag"
        assert "19,5\u202f°C" in sz.laufzeit.empfehlung["begruendung"]
    else:
        assert sz.protokoll[0]["art"] == "haette"


async def test_nach_ablauf_gilt_der_raumsoll_vor_dem_eingriff(szenario, freezer):
    sz = await szenario(modus="schalten", takte=True)
    g = sz.laufzeit.gedaechtnis
    assert g.absenkung_soll == 19.5
    freezer.move_to(g.absenkung_bis + timedelta(minutes=1))
    sz.oids[f"{PREFIX}/1/1/0"] = "19.5"
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.lage.soll == 21.0


async def test_verworfene_empfehlung_kommt_erst_am_naechsten_tag_wieder(szenario, freezer):
    sz = await szenario(modus="empfehlen", takte=True)
    laufzeit = sz.laufzeit

    antwort = await sz.senden(type="heatnexus/automatik/empfehlung_verwerfen", heizkreis=HEIZKREIS)

    assert antwort["success"], antwort
    assert laufzeit.empfehlung is None
    assert sz.protokoll[0]["art"] == "verworfen"
    await sz.takte()
    assert laufzeit.empfehlung is None
    assert laufzeit.begruendung.startswith("Verworfen: ")
    assert sz.protokoll[0]["art"] == "verworfen"
    assert laufzeit.als_dict()["verworfen"]["zustaende"] == ["sonnentag"]
    assert sz.geschrieben == []

    freezer.tick(timedelta(days=1))
    await laufzeit._prognose_holen()
    await sz.takte()
    assert laufzeit.empfehlung["zustand"] == "sonnentag"


@pytest.mark.parametrize(("empfohlen", "geschrieben"), [("sonnentag", True), ("nur_ww", False)])
async def test_bestaetigung_gilt_nur_fuer_die_angezeigte_empfehlung(
    szenario, empfohlen, geschrieben
):
    sz = await szenario(modus="empfehlen", takte=True)
    laufzeit = sz.laufzeit
    laufzeit.steller.stand = replace(laufzeit.steller.stand, eingriffe=laufzeit.werte.budget)
    laufzeit.empfehlung = {**laufzeit.empfehlung, "zustand": empfohlen}

    await sz.senden(type="heatnexus/automatik/empfehlung_uebernehmen", heizkreis=HEIZKREIS)

    assert sz.geschrieben == (ABSENKUNG if geschrieben else [])
    assert (laufzeit.empfehlung is None) is geschrieben
    if not geschrieben:
        # Die Regel will anderes als angezeigt; nach den nötigen Takten folgt die neue Empfehlung.
        await sz.takte()
        assert laufzeit.empfehlung["zustand"] == "sonnentag"


async def test_bestaetigung_waehrend_die_regel_wartet_bleibt_offen(hass, szenario):
    sz = await szenario(modus="empfehlen", takte=True)
    grenze = sz.oids.pop(f"{PREFIX}/3/21/0")
    sz.laufzeit._gestartet = sz.laufzeit.lage.jetzt

    await sz.verwaltung.empfehlung_uebernehmen(HEIZKREIS)
    await hass.async_block_till_done()
    assert sz.geschrieben == []

    sz.oids[f"{PREFIX}/3/21/0"] = grenze
    sz.laufzeit._merken()
    await hass.async_block_till_done()
    assert sz.geschrieben == ABSENKUNG


# --- Einrichten und Lesen -----------------------------------------------------
async def test_einrichten_startet_im_beobachtungsmodus(szenario):
    sz = await szenario(einrichten=False)

    antwort = await _einrichten(sz.client)

    assert antwort["success"], antwort
    assert antwort["result"]["modus"] == "beobachten"
    await sz.takte()
    assert sz.geschrieben == []
    assert sz.protokoll[0]["art"] == "haette"


async def test_lesen_zeigt_den_heizkreis(szenario):
    sz = await szenario()

    antwort = await sz.senden(type="heatnexus/automatik")

    assert antwort["success"], antwort
    assert antwort["result"]["darf_aendern"] is True
    (kreis,) = antwort["result"]["heizkreise"]
    assert (kreis["eingerichtet"], kreis["anlage"]) == (True, ANLAGE)
    kennwerte = kreis["kennwerte"]
    assert (kennwerte["raum"], kennwerte["eigene_ziele"], kennwerte["raum_bezug"]) == (
        21.4,
        False,
        21.0,
    )
    assert (kennwerte["at"], kennwerte["raeume"][0]["wert"]) == (12.0, 21.4)
    assert (kennwerte["vorrang"], kreis["konfig"]["vorrang"]) == (None, [])
    assert kennwerte["hausmodell"]["status"] == "lernt"
    assert [tag["titel"] for tag in kreis["vorschau"]] == ["Morgen", "Übermorgen"]
    assert kreis["vorschau"][0]["begruendung"]
    assert len(kreis["tag"]["stunden"]) == 24
    assert {"korrigiert", "wolken", "aktion"} <= set(kreis["tag"]["stunden"][12])
    assert kreis["tag"]["vorhersage"] == []
    korrektur = kreis["korrektur"]
    assert (korrektur["fenster"], korrektur["noetig"]) == (14, 7)
    assert korrektur["temperatur"]["versatz"] is None
    assert korrektur["sonne"]["aktiv"] is False


async def test_lesen_auf_englisch_uebersetzt_begruendung_und_protokoll(hass, szenario):
    """Begründung und Protokoll kommen in der Sprache der Oberfläche, der Store bleibt deutsch."""
    from custom_components.heatnexus.texte import Woerterbuch

    sz = await szenario(takte=True)
    laufzeit = sz.laufzeit
    hass.config.language = "en"

    kreis = await sz.kreis()

    englisch = Woerterbuch("en").satz
    deutsch = sz.protokoll[0]["text"]
    assert kreis["begruendung"] == englisch(laufzeit.begruendung)
    assert kreis["begruendung"] != laufzeit.begruendung
    assert kreis["protokoll"][0]["text"] == englisch(deutsch)
    assert kreis["protokoll"][0]["text"] != deutsch
    assert sz.protokoll[0]["text"] == deutsch


@pytest.mark.parametrize("sprache", ["en", "nl"])
async def test_lesen_folgt_der_sprache_der_anlage(hass, szenario, sprache):
    """Eine Anlage mit eigener Sprache bekommt Begründung und Protokoll in dieser Sprache."""
    from custom_components.heatnexus.texte import Woerterbuch

    sz = await szenario(takte=True)
    hass.config.language = "de"
    optionen = {"sprache": "de", "sprache_anlage": sprache}
    hass.config_entries.async_update_entry(sz.eintrag, options=optionen)

    kreis = await sz.kreis()

    satz = Woerterbuch(sprache).satz
    assert kreis["begruendung"] == satz(sz.laufzeit.begruendung) != sz.laufzeit.begruendung
    assert kreis["protokoll"][0]["text"] == satz(sz.protokoll[0]["text"])


async def test_lesen_liefert_die_offene_empfehlung_uebersetzt(hass, szenario):
    from custom_components.heatnexus.texte import Woerterbuch

    hass.config.language = "de"
    sz = await szenario(modus="empfehlen", takte=True)
    deutsch = sz.laufzeit.empfehlung["begruendung"]
    kreis = await sz.kreis()
    assert kreis["empfehlung"]["zustand"] == "sonnentag"
    assert kreis["empfehlung"]["begruendung"] == deutsch

    hass.config.language = "en"
    kreis = await sz.kreis()

    assert kreis["empfehlung"]["begruendung"] == Woerterbuch("en").satz(deutsch)
    assert kreis["empfehlung"]["begruendung"] != deutsch
    assert sz.laufzeit.empfehlung["begruendung"] == deutsch


async def test_vorschau_rechnet_die_sonnenquote_wie_der_betrieb(hass, szenario):
    einheit = {"unit_of_measurement": "kWh", "device_class": "energy"}
    hass.states.async_set("sensor.energy_production_today", "20.0", einheit)
    hass.states.async_set("sensor.energy_production_tomorrow", "5.0", einheit)
    sz = await szenario(pv="sensor.energy_production_today")
    heute = _jetzt().date()
    sz.laufzeit.pv_tage = {(heute - timedelta(days=t)).isoformat(): 20.0 for t in range(1, 8)}

    kreis = await sz.kreis()

    # Die Vortage zählen umgerechnet auf den Sonnenstand von morgen, daher knapp über 5 ÷ 20.
    assert kreis["vorschau"][0]["sonnenquote"] == pytest.approx(25.0, abs=1.0)


async def test_kennwerte_nennen_die_grenzen_der_steuerung(szenario):
    kennwerte = (await (await szenario(zeit=None, ausrichtung="eco")).kreis())["kennwerte"]

    assert {k: kennwerte[k] for k in ("grenze_steuerung", "grenze_absenk", "versatz")} == {
        "grenze_steuerung": 18.0,
        "grenze_absenk": 5.0,
        "versatz": -2.0,
    }
    assert (kennwerte["heizgrenze"], kennwerte["hysterese"]) == (16.0, 1.0)
    assert (kennwerte["sonne_schwelle"], kennwerte["stark_quote"]) == (45.0, 80.0)


async def test_eine_gesetzte_grenze_steht_vor_dem_naechsten_lauf_da(szenario):
    sz = await szenario(zeit=None)
    sz.oids[f"{PREFIX}/3/21/0"] = "17.0"

    kreis = await sz.kreis()

    assert kreis["kennwerte"]["grenze_steuerung"] == 17.0
    assert kreis["bereiche"]["hysterese"] == [0.5, 3.0]


async def test_regellauf_zeigt_den_zaehler(szenario):
    sz = await szenario(modus="schalten", takte=True)

    kreis = await sz.kreis()

    ergebnisse = [e["ergebnis"] for e in kreis["regellauf"]]
    assert ergebnisse[:3] == ["schreibt", "zaehlt", "zaehlt"]
    assert kreis["regellauf"][1]["zaehler"] == 2
    assert kreis["kern"]["anstehend"] is None
    assert {b["name"] for b in kreis["kern"]["bewertungen"]} >= {"sonne", "raeume"}


async def test_ohne_programm_misst_die_kachel_nicht_gegen_den_frostschutz(szenario):
    from custom_components.heatnexus.automatik.entitaeten import AutomatikAbweichung

    sz = await szenario()
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    sz.oids[f"{PREFIX}/1/1/0"] = "4.9"
    await sz.laufzeit.auswerten()

    kreis = await sz.kreis()
    assert (kreis["kennwerte"]["soll"], kreis["kennwerte"]["abweichung"]) == (None, None)
    assert AutomatikAbweichung._wert(None, sz.laufzeit) is None


async def test_heizkreis_aus_steht_am_sensor_und_im_panel(hass, szenario):
    """Betriebswahl Standby an der Steuerung: Zustandssensor und WebSocket melden den Kreis als aus."""
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    from custom_components.heatnexus.automatik.entitaeten import KLASSEN
    from custom_components.heatnexus.automatik.verwaltung import unique_id

    sz = await szenario(zeit=None)
    plattform = MockEntityPlatform(hass, domain="sensor", platform_name="heatnexus")
    plattform.config_entry = sz.eintrag
    zustand = KLASSEN["zustand"](sz.verwaltung, HEIZKREIS)
    await plattform.async_add_entities([zustand])
    sensor = er.async_get(hass).async_get_entity_id(
        "sensor", "heatnexus", unique_id(HEIZKREIS, "zustand")
    )

    async def melden(wahl: str) -> tuple[bool, bool]:
        sz.oids[f"{PREFIX}/3/50/0"] = wahl
        await sz.laufzeit.auswerten()
        zustand.async_write_ha_state()
        await hass.async_block_till_done()
        return hass.states.get(sensor).attributes["heizkreis_aus"], (await sz.kreis())[
            "heizkreis_aus"
        ]

    assert await melden("1") == (False, False)
    assert await melden("0") == (True, True)


async def test_lage_kennt_at_und_vorlauf_der_steuerung(szenario):
    sz = await szenario(zeit=None)
    sz.oids[f"{PREFIX}/0/0/0"] = "18.4"
    sz.oids[f"{PREFIX}/1/2/0"] = "0.0"
    await sz.laufzeit.auswerten()
    lage = sz.laufzeit.lage
    assert (lage.at_steuerung, lage.vl_soll, lage.beobachten) == (18.4, 0.0, True)


async def test_gedaempfte_at_beginnt_beim_tagesmittel(szenario):
    """Nachmittags läge der Messwert weit über dem Mittel des Tages."""
    stufen = (await szenario(zeit=None)).laufzeit.stufen

    assert stufen is not None
    assert stufen[1] == pytest.approx(10.0, abs=0.1)  # (14 + 6) / 2 aus der Tagesprognose


async def test_einrichtung_laesst_sich_nachtraeglich_aendern(hass, szenario):
    hass.states.async_set("sensor.kueche", "20.8", {"device_class": "temperature"})
    sz = await szenario(zeit=None)

    antwort = await sz.einstellen(
        raeume=["sensor.wohnzimmer", "sensor.kueche"],
        raum_art="minimum",
        heizflaechen="flaeche",
        profil="traege",
        eigene={},
    )

    assert antwort["success"], antwort
    laufzeit = sz.laufzeit
    assert laufzeit.konfig["raeume"] == ["sensor.wohnzimmer", "sensor.kueche"]
    assert laufzeit.konfig["profil"] == "traege"
    await laufzeit.auswerten()
    assert laufzeit.lage.raum == 20.8


# --- Schalten ---------------------------------------------------------------
async def test_schalten_schreibt_nach_drei_takten(szenario):
    sz = await szenario(modus="schalten")

    await sz.takte(2)
    assert sz.geschrieben == []
    await sz.takte(1)

    assert sz.geschrieben == ABSENKUNG


async def test_fremde_vorgabe_an_der_steuerung_bleibt_unberuehrt(szenario):
    """App oder Bediengerät haben `3/4` + `2/10` gesetzt; die Automatik schreibt nichts."""
    sz = await szenario(modus="schalten")
    sz.oids[f"{PREFIX}/2/9/0"] = "4"
    sz.oids[f"{PREFIX}/2/10/0"] = "120"
    sz.laufzeit._merken()

    await sz.takte()

    assert sz.geschrieben == []
    assert sz.laufzeit.zustand.value == "pausiert"
    assert sz.laufzeit.begruendung.startswith("Vorgabe 21,0\u202f°C an der Steuerung bis 10:")


async def test_moduswechsel_in_der_nacht_schreibt_keine_vorgabe(szenario):
    sz = await szenario(zeit=NACHT, modus="schalten", takte=True)

    assert sz.geschrieben == []
    assert sz.laufzeit.zustand.value == "programm"


async def test_takt_ohne_aenderung_zaehlt_weiter(szenario):
    sz = await szenario(modus="schalten")
    for _ in range(3):
        await sz.laufzeit._takt(None)
    assert sz.geschrieben[0] == ABSENKUNG[0]


async def test_nach_dem_schreiben_liest_die_automatik_gezielt_nach(szenario):
    sz = await _eigene_absenkung(szenario)

    adressen = ["/3/50/0", "/2/10/0", "/1/1/0", "/2/9/0"]
    assert sz.coordinator.nachgefasst == [
        ([f"{PREFIX}{a}" for a in adressen], {"anzahl": 1, "abstand": 180.0})
    ]


async def _eigene_absenkung(szenario) -> Szenario:
    """Scharf geschaltet, ein Abruf vor dem Schreiben, dann schreibt die Automatik ihre Absenkung."""
    sz = await szenario(modus="schalten")
    sz.laufzeit._merken()
    await sz.takte()
    assert sz.geschrieben == ABSENKUNG
    return sz


async def test_lauf_ohne_abruf_nach_dem_schreiben_pausiert_nicht(szenario, freezer):
    """Abruf alle 300 s: Fünf Minuten nach dem Schreiben zeigt der Bestand noch `2/10 = 0`."""
    sz = await _eigene_absenkung(szenario)
    laufzeit = sz.laufzeit

    freezer.tick(timedelta(minutes=5))
    await laufzeit.auswerten(takt=True)
    assert laufzeit.pausiert_bis is None

    # Der nächste Abruf zeigt die Absenkung beendet: Das war jemand von Hand.
    laufzeit._merken()
    await laufzeit.auswerten(takt=True)
    assert laufzeit.pausiert_bis is not None
    assert sz.protokoll[0]["text"].startswith("Absenkung von Hand beendet.")


async def test_geaenderter_raumsoll_der_pause_gilt_als_handeingriff(szenario, freezer):
    from custom_components.heatnexus.automatik import regel

    sz = await szenario(modus="schalten")
    sz.geschrieben.clear()
    freezer.tick(timedelta(minutes=5))
    laufzeit = sz.laufzeit
    jetzt = _jetzt()
    laufzeit.gedaechtnis = regel.Gedaechtnis(
        absenkung_art=regel.PAUSE,
        absenkung_von=jetzt - timedelta(hours=1),
        absenkung_bis=jetzt + timedelta(minutes=340),
        absenkung_soll=17.0,
    )
    sz.oids[f"{PREFIX}/2/10/0"] = "340"

    # Seit dem Start kam kein Abruf; der Bestand kann aus dem Lesespeicher stammen.
    await laufzeit.auswerten()
    assert laufzeit.pausiert_bis is None

    # Auch ein gescheiterter Abruf weckt die Automatik; gelesen hat er nichts.
    # Die ersten beiden Fehlschläge lassen auch `last_update_success` noch wahr.
    sz.coordinator.last_update_success = True
    sz.coordinator.antwortet = False
    laufzeit._merken()
    await laufzeit.auswerten()
    assert laufzeit.pausiert_bis is None

    sz.coordinator.antwortet = True
    laufzeit._merken()
    await laufzeit.auswerten()

    assert laufzeit.pausiert_bis is not None


@pytest.mark.parametrize(("at", "endet"), [("17.4", False), ("14.0", True)])
async def test_bei_kaelte_endet_die_heizpause_statt_sich_zu_verlaengern(
    szenario, freezer, at, endet
):
    """`3/21` TA Heizbetrieb 18 °C, Rückkehr unter 17 °C; der Vorlauf-Soll bleibt dabei 0."""
    sz = await szenario(modus="schalten")
    sz.oids[f"{PREFIX}/0/0/0"] = "19.5"
    await sz.takte()
    assert sz.geschrieben == [(f"{PREFIX}/3/4/0", "18.0"), (f"{PREFIX}/2/10/0", "400")]

    sz.geschrieben.clear()
    sz.oids[f"{PREFIX}/1/2/0"] = "0.0"
    sz.oids[f"{PREFIX}/0/0/0"] = at
    freezer.tick(timedelta(minutes=371))
    sz.laufzeit.stunden = [s | {"cloud_coverage": 100} for s in _stundenprognose(14.0)]
    sz.laufzeit._prognose_zeit = _jetzt()
    await sz.takte(sz.laufzeit.werte.ende_laeufe)

    if endet:
        assert sz.geschrieben == [ENDE]
        assert sz.laufzeit.zustand.value == "programm"
        assert sz.protokoll[0]["text"].startswith("Außen 14,0\u202f°C unter 17,0\u202f°C")
    else:
        assert sz.geschrieben == [(f"{PREFIX}/3/4/0", "18.0"), (f"{PREFIX}/2/10/0", "400")]
        assert sz.laufzeit.zustand.value == "heizpause"


async def _pause_dann_kalt(szenario, freezer, modus="schalten", **konfig) -> Szenario:
    """Eine Heizpause mit 18 °C, nach der Haltezeit fällt die AT auf 12 °C; die Sonne scheint weiter."""
    sz = await szenario(ws=False, modus=modus, **konfig)
    sz.oids[f"{PREFIX}/0/0/0"] = "19.5"
    await sz.takte()
    if modus == "empfehlen":
        await sz.laufzeit.empfehlung_uebernehmen()
    assert sz.geschrieben == [(f"{PREFIX}/3/4/0", "18.0"), (f"{PREFIX}/2/10/0", "400")]
    sz.geschrieben.clear()
    freezer.tick(timedelta(minutes=61))
    sz.oids.update({f"{PREFIX}/0/0/0": "12.0", f"{PREFIX}/1/2/0": "0.0"})
    return sz


@pytest.mark.parametrize("modus", ["schalten", "empfehlen"])
async def test_ohne_budget_oder_zustimmung_endet_die_pause_bei_kaelte_allein(
    szenario, freezer, modus
):
    """Der Sonnentag danach zählt gegen das Budget und braucht Zustimmung, das Ende nicht."""
    sz = await _pause_dann_kalt(szenario, freezer, modus)
    steller = sz.laufzeit.steller
    if modus == "schalten":
        steller.stand = replace(steller.stand, eingriffe=sz.laufzeit.werte.budget)

    await sz.takte(sz.laufzeit.werte.ende_laeufe)
    assert sz.geschrieben == [ENDE]
    assert sz.laufzeit.zustand.value == "programm"
    assert sz.protokoll[0]["text"] == "Außen 12,0\u202f°C unter 17,0\u202f°C – Heizpause beendet."

    freezer.tick(timedelta(minutes=61))
    await sz.takte()
    assert sz.geschrieben == [ENDE]
    if modus == "empfehlen":
        assert sz.laufzeit.empfehlung["zustand"] == "sonnentag"
    else:
        assert sz.protokoll[0]["art"] == "budget"


async def test_mit_budget_geht_die_pause_bei_kaelte_direkt_in_den_sonnentag(szenario, freezer):
    sz = await _pause_dann_kalt(szenario, freezer)
    await sz.takte()
    assert [wert for _, wert in sz.geschrieben] == ["19.5", "400"]
    assert sz.laufzeit.zustand.value == "sonnentag"


async def test_ist_niemand_da_geht_die_pause_direkt_in_die_abwesenheit(hass, szenario, freezer):
    """Dazwischen heizte das Programm sonst die Haltezeit lang ein leeres Haus."""
    hass.states.async_set("person.a", "home")
    sz = await _pause_dann_kalt(szenario, freezer, personen=["person.a"])
    hass.states.async_set("person.a", "not_home")
    sz.oids[f"{PREFIX}/0/0/0"] = "19.5"
    await sz.takte(1)
    freezer.tick(timedelta(minutes=31))
    sz.oids[f"{PREFIX}/0/0/0"] = "12.0"

    await sz.takte()

    assert sz.geschrieben == [(f"{PREFIX}/3/4/0", "18.0"), (f"{PREFIX}/2/10/0", "400")]
    assert sz.laufzeit.zustand.value == "abwesend"


async def test_laeuft_die_pause_beim_zaehlen_ab_beginnt_keine_neue(szenario, freezer):
    """Die Steuerung heizt wieder; bevor das Ende gezählt ist, läuft `2/10` Dauer ab."""
    sz = await _pause_dann_kalt(szenario, freezer)
    sz.oids.update({f"{PREFIX}/0/0/0": "19.5", f"{PREFIX}/1/2/0": "35.0"})
    freezer.tick(timedelta(minutes=335))
    sz.laufzeit._prognose_zeit = _jetzt()
    await sz.takte(1)
    assert sz.laufzeit.anstehend is not None
    assert sz.geschrieben == []

    freezer.tick(timedelta(minutes=5))
    await sz.takte()

    assert (f"{PREFIX}/3/4/0", "18.0") not in sz.geschrieben
    assert sz.laufzeit.zustand.value != "heizpause"
    assert sz.laufzeit.gedaechtnis.pause_sperre == _jetzt().date().isoformat()


# --- Ausschalten und Rücknahme ----------------------------------------------
@pytest.mark.parametrize("abgelehnt", [False, True], ids=["angenommen", "abgelehnt"])
async def test_ausschalten_nimmt_die_absenkung_zurueck(hass, szenario, abgelehnt):
    """Eine abgelehnte Rücknahme meldet sich und bleibt auch nach dem Einschalten bekannt."""
    sz = await szenario(modus="schalten", takte=True)
    sz.coordinator.client.ablehnen = abgelehnt

    await sz.einstellen(aktiv=False)

    assert (sz.geschrieben[-1] == ENDE) is not abgelehnt
    assert (_issue(hass, "automatik_ruecknahme") is not None) is abgelehnt
    assert (sz.laufzeit.gedaechtnis.absenkung_art is not None) is abgelehnt
    sz.coordinator.client.ablehnen = False
    await sz.einstellen(aktiv=True)
    assert (sz.laufzeit.gedaechtnis.absenkung_art is not None) is abgelehnt


async def test_ausschalten_nimmt_trotz_sperre_zurueck(hass, hass_ws_client, anlage, freezer):
    from dataclasses import replace
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    verwaltung, coordinator = anlage
    client = await hass_ws_client(hass)
    freezer.move_to(MORGEN)
    await _einrichten(client)
    await _schalten(client)
    laufzeit = verwaltung.laufzeiten[HEIZKREIS]
    await _takte(laufzeit)
    bis = (dt_util.now() + timedelta(hours=1)).isoformat()
    laufzeit.steller.stand = replace(laufzeit.steller.stand, gesperrt_bis=bis)

    await _senden(client, type="heatnexus/automatik/einstellen", heizkreis=HEIZKREIS, aktiv=False)

    assert coordinator.client.geschrieben[-1] == (f"{PREFIX}/2/10/0", "0")


async def test_sicherheit_meldet_sich_erst_nach_der_wiederholung(
    hass, hass_ws_client, anlage, freezer
):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.automatik import regel
    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.hinweise import hinweis_kennung

    verwaltung, coordinator = anlage
    client = await hass_ws_client(hass)
    freezer.move_to(MORGEN)
    await _einrichten(client)
    await _schalten(client)
    laufzeit = verwaltung.laufzeiten[HEIZKREIS]
    laufzeit.gedaechtnis = regel.Gedaechtnis(saison=regel.NUR_WW, saison_soll=21.0)
    coordinator.data["oids"][f"{PREFIX}/3/50/0"] = "6"
    hass.states.async_set("sensor.wohnzimmer", "15.0", {"device_class": "temperature"})
    coordinator.client.ablehnen = True

    await laufzeit.auswerten()
    await laufzeit.auswerten()

    kennung = hinweis_kennung("automatik_sicherheit", HEIZKREIS)
    assert ir.async_get(hass).async_get_issue(DOMAIN, kennung) is None


# --- Rechte -------------------------------------------------------------------
@pytest.mark.parametrize(
    "nachricht",
    [
        {
            "type": "heatnexus/automatik/einrichten",
            "heizflaechen": "gemischt",
            "raeume": ["sensor.wohnzimmer"],
            "wetter": "weather.home",
        },
        {"type": "heatnexus/automatik/heizgrenzen", "heizbetrieb": 18.0},
        {"type": "heatnexus/automatik/hausmodell_neu"},
    ],
    ids=["einrichten", "heizgrenzen", "hausmodell_neu"],
)
async def test_nur_administratoren_aendern(
    hass, hass_ws_client, hass_read_only_access_token, anlage, nachricht
):
    client = await hass_ws_client(hass, hass_read_only_access_token)

    antwort = await _senden(client, heizkreis=HEIZKREIS, **nachricht)

    assert not antwort["success"]
    assert antwort["error"]["code"] == "unauthorized"


async def test_unbekannter_heizkreis_wird_abgewiesen(szenario):
    sz = await szenario(zeit=None, einrichten=False)

    antwort = await sz.senden(
        type="heatnexus/automatik/einrichten",
        heizkreis="gibt-es-nicht",
        raeume=["sensor.wohnzimmer"],
        wetter="weather.home",
    )

    assert not antwort["success"]


# --- Entfernen und Untereintrag ------------------------------------------------
async def test_entfernen_raeumt_ab(szenario):
    sz = await szenario(zeit=None)

    antwort = await sz.senden(type="heatnexus/automatik/entfernen", heizkreis=HEIZKREIS)

    assert antwort["success"], antwort
    assert HEIZKREIS not in sz.verwaltung.laufzeiten
    assert sz.verwaltung.konfig(HEIZKREIS) is None
    assert sz.verwaltung.subeintrag(sz.eintrag) is None


async def test_entfernen_raeumt_die_reparaturmeldungen_ab(hass, szenario):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.hinweise import hinweis_kennung

    sz = await szenario(zeit=None, ws=False)
    arten = ("automatik_ruecknahme", "automatik_sicherheit", "automatik_start")
    for art in arten:
        ir.async_create_issue(
            hass,
            DOMAIN,
            hinweis_kennung(art, HEIZKREIS),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=art,
        )

    await sz.verwaltung.entfernen(HEIZKREIS)

    assert [a for a in arten if _issue(hass, a)] == []


def _automatik_geraete(hass, eintrag):
    from homeassistant.helpers import device_registry as dr

    return [
        g
        for g in dr.async_entries_for_config_entry(dr.async_get(hass), eintrag.entry_id)
        if any(k.endswith("-automatik") for _, k in g.identifiers)
    ]


async def test_die_automatik_hat_einen_eigenen_untereintrag(hass, szenario):
    from custom_components.heatnexus.const import SUBEINTRAG_AUTOMATIK
    from custom_components.heatnexus.registrierung import untereintraege

    sz = await szenario(zeit=None)
    await hass.async_block_till_done()
    eintrag = sz.eintrag
    [sub] = [s for s in eintrag.subentries.values() if s.subentry_type == SUBEINTRAG_AUTOMATIK]
    geraete = _automatik_geraete(hass, eintrag)
    assert geraete
    assert all(untereintraege(g, eintrag.entry_id) == {sub.subentry_id} for g in geraete)


async def test_geloeschter_untereintrag_entfernt_die_automatiken(hass, szenario):
    """Wer „HeatNexus Automatik“ löscht, will keine Automatik mehr; sie läuft nicht ohne Entitäten weiter."""
    from custom_components.heatnexus import _async_options_updated
    from custom_components.heatnexus.const import SUBEINTRAG_AUTOMATIK
    from custom_components.heatnexus.erkennungsstand import untereintraege_abzug

    sz = await szenario(zeit=None)
    await hass.async_block_till_done()
    eintrag = sz.eintrag
    eintrag.runtime_data |= {"optionen": {}, "untereintraege": untereintraege_abzug(eintrag)}
    [sub] = [s for s in eintrag.subentries.values() if s.subentry_type == SUBEINTRAG_AUTOMATIK]

    hass.config_entries.async_remove_subentry(eintrag, sub.subentry_id)
    await _async_options_updated(hass, eintrag)
    await hass.async_block_till_done()

    assert HEIZKREIS not in sz.verwaltung.laufzeiten
    assert sz.verwaltung.konfig(HEIZKREIS) is None
    assert sz.verwaltung.subeintrag(eintrag) is None


async def test_vorhandene_automatik_geraete_wandern_in_den_untereintrag(hass, szenario):
    """Geräte, die noch am Haupteintrag hängen, stünden sonst zweimal in der Übersicht."""
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.automatik import verwaltung as verwaltung_modul
    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.registrierung import untereintraege

    sz = await szenario(zeit=None, einrichten=False)
    eintrag = sz.eintrag
    register = dr.async_get(hass)
    for kennung in (
        verwaltung_modul.system_kennung(eintrag.entry_id),
        verwaltung_modul.geraet_kennung(HEIZKREIS),
    ):
        register.async_get_or_create(
            config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, kennung)}
        )

    await sz.einrichten()
    await hass.async_block_till_done()

    sub_id = sz.verwaltung.subeintrag(eintrag)
    geraete = _automatik_geraete(hass, eintrag)
    assert len(geraete) == 2
    assert all(untereintraege(g, eintrag.entry_id) == {sub_id} for g in geraete)


# --- Prognose -------------------------------------------------------------------
async def test_vergangene_stunden_behalten_ihre_prognose(szenario):
    laufzeit = (await szenario(zeit=None)).laufzeit
    heute = _jetzt().date()
    laufzeit.stunden = [
        e for e in laufzeit.stunden if not e["datetime"].startswith(heute.isoformat() + "T0")
    ]

    prognose = laufzeit.stundenprognose(heute)

    assert len(prognose) == 24
    assert prognose[3]["wolken"] == 10


# --- Aufzeichnung und Räume -------------------------------------------------------
async def test_heute_wird_aus_der_aufzeichnung_nachgetragen(hass, szenario, monkeypatch, freezer):
    from homeassistant.core import State
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.automatik import nachladen

    freezer.move_to(MORGEN)
    anfang = dt_util.start_of_local_day()
    wetter = {"temperature": 6.5, "cloud_coverage": 20}
    _aufzeichnung(
        hass,
        monkeypatch,
        {
            "weather.home": [
                State(
                    "weather.home",
                    "sunny",
                    wetter,
                    last_updated=anfang + timedelta(hours=2, minutes=50),
                ),
            ],
            "sensor.wohnzimmer": [
                State("sensor.wohnzimmer", "20.5", last_updated=anfang + timedelta(hours=1)),
            ],
        },
    )
    laufzeit = (await szenario(zeit=None, ws=False)).laufzeit
    await nachladen.heute_nachtragen(hass, laufzeit)

    stunden = laufzeit.verlauf["stunden"]
    assert stunden["3"]["prognose"] == 6.5
    assert stunden["3"]["wolken"] == 10  # schon aus der Prognose gemerkt; Vorhandenes bleibt
    assert stunden["2"]["raum"] == 20.5


async def test_veralteter_raumfuehler_zaehlt_nicht(hass, szenario, freezer):
    sz = await szenario(zeit=None, einrichten=False)
    hass.states.async_set("sensor.alt", "29.7", {"device_class": "temperature"})
    freezer.move_to(_jetzt() + timedelta(hours=13))
    hass.states.async_set(
        "sensor.wohnzimmer", "21.0", {"device_class": "temperature"}, force_update=True
    )
    laufzeit = await sz.einrichten(raeume=["sensor.wohnzimmer", "sensor.alt"])

    await laufzeit.auswerten()

    assert laufzeit.lage.raum == 21.0
    raeume = {r["entity_id"]: r for r in (await sz.kreis())["kennwerte"]["raeume"]}
    assert raeume["sensor.alt"]["veraltet"] is True
    assert raeume["sensor.wohnzimmer"]["veraltet"] is False


async def test_raeume_fehlen_erst_wenn_weniger_als_die_haelfte_liefert(hass, szenario):
    for name, wert in (("wohnzimmer", "21.0"), ("kueche", "20.5"), ("bad", "unavailable")):
        hass.states.async_set(f"sensor.{name}", wert, {"device_class": "temperature"})
    sz = await szenario(zeit=None, raeume=["sensor.wohnzimmer", "sensor.kueche", "sensor.bad"])
    laufzeit = sz.laufzeit

    await laufzeit.auswerten()
    assert laufzeit.lage.raeume_fehlen_seit is None

    hass.states.async_set("sensor.kueche", "unavailable", {"device_class": "temperature"})
    await laufzeit.auswerten()
    assert laufzeit.lage.raeume_fehlen_seit is not None
    assert laufzeit.lage.raum == 21.0


async def test_nachgerechnete_gedaempfte_at_ersetzt_einen_frischen_startwert(
    hass, szenario, monkeypatch, freezer
):
    from homeassistant.core import State
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.automatik import nachladen

    freezer.move_to(MORGEN)
    anfang = dt_util.start_of_local_day()
    hass.states.async_set("sensor.aussen", "8.0", {"device_class": "temperature"})
    reihe = [State("sensor.aussen", "8.0", last_updated=anfang - timedelta(minutes=10))]
    _aufzeichnung(hass, monkeypatch, {"sensor.aussen": reihe})
    laufzeit = (await szenario(zeit=None, ws=False, aussen="sensor.aussen")).laufzeit
    laufzeit.stufen = (20.4, 20.4)  # Startwert vom Nachmittag
    laufzeit.stufen_start = dt_util.now()  # eben geschätzt

    await nachladen.heute_nachtragen(hass, laufzeit)

    assert laufzeit.stufen[1] == pytest.approx(8.0, abs=0.01)
    assert laufzeit.verlauf["stunden"]["5"]["gedaempft"] == pytest.approx(8.0, abs=0.01)


async def test_eingefrorener_fuehler_wird_aus_dem_verlauf_erkannt(
    hass, szenario, monkeypatch, freezer
):
    """Ein ausgefallenes Gerät meldet weiter denselben Wert; der Verlauf verrät es."""
    from homeassistant.core import State

    from custom_components.heatnexus.automatik import nachladen

    freezer.move_to(MORGEN)
    jetzt = _jetzt()
    hass.states.async_set("sensor.alt", "29.7", {"device_class": "temperature"})

    def reihe(kennung, *werte):
        return [State(kennung, w, last_updated=jetzt - timedelta(hours=h)) for w, h in werte]

    _aufzeichnung(
        hass,
        monkeypatch,
        {
            "sensor.alt": reihe("sensor.alt", ("29.7", 30), ("29.7", 2)),
            "sensor.wohnzimmer": reihe("sensor.wohnzimmer", ("21.0", 20), ("21.4", 1)),
        },
    )
    sz = await szenario(zeit=None, ws=False, raeume=["sensor.wohnzimmer", "sensor.alt"])
    laufzeit = sz.laufzeit
    await nachladen.heute_nachtragen(hass, laufzeit)

    assert laufzeit.veraltet("sensor.alt") is True
    assert laufzeit.veraltet("sensor.wohnzimmer") is False
    await laufzeit.auswerten()
    assert laufzeit.lage.raum == 21.4


async def test_ohne_anpassen_gilt_die_rohe_prognose(szenario):
    sz = await szenario(zeit=None)
    laufzeit = sz.laufzeit
    heute = _jetzt().date()
    for tag in range(1, 8):
        datum = (heute - timedelta(days=tag)).isoformat()
        for stunde in range(24):
            laufzeit.temperatur._fehler.append((datum, stunde, -2.0))
    roh = 10.0  # (14 + 6) / 2 aus der Tagesprognose
    assert laufzeit.tagesmittel(heute) == pytest.approx(roh - 2.0)

    await sz.einstellen(eigene={"anpassen": False})

    assert laufzeit.tagesmittel(heute) == pytest.approx(roh)
    assert (await sz.kreis())["korrektur"]["an"] is False


async def test_ein_seit_zwoelf_stunden_gleicher_wert_ist_noch_nicht_eingefroren(hass):
    from custom_components.heatnexus.automatik import nachladen

    jetzt = _jetzt()
    reihen = {
        "sensor.selten": [(jetzt - timedelta(hours=14), 21.5)],
        "sensor.defekt": [(jetzt - timedelta(days=12), 29.7)],
    }

    assert set(nachladen.eingefroren(reihen, jetzt)) == {"sensor.defekt"}


# --- Thermostate --------------------------------------------------------------
async def test_thermostat_zaehlt_gegen_sein_eigenes_ziel(hass, szenario):
    _thermostat(hass, "climate.bad", 20.4, 20.5)
    sz = await szenario(zeit=None, einrichten=False)
    antwort = await sz.senden(
        type="heatnexus/automatik/einrichten",
        heizkreis=HEIZKREIS,
        raeume=["climate.bad"],
        wetter="weather.home",
    )
    assert antwort["success"], antwort
    assert antwort["result"]["eigene"] == {"sonnentag": False}

    await sz.laufzeit.auswerten()

    assert sz.laufzeit.lage.raeume == ((20.4, 20.5),)
    assert sz.laufzeit.lage.raum == 20.4
    kennwerte = (await sz.kreis())["kennwerte"]
    assert kennwerte["abweichung"] == pytest.approx(-0.1)
    assert (kennwerte["eigene_ziele"], kennwerte["raum_bezug"]) == (True, None)
    assert (kennwerte["raeume"][0]["ziel"], kennwerte["raeume"][0]["heizt"]) == (20.5, False)


async def test_raeume_gelten_erst_nach_zwei_stunden_ohne_anforderung_als_ruhig(
    hass, szenario, freezer
):
    freezer.move_to(MORGEN)
    _thermostat(hass, "climate.bad", 20.6, 20.5)
    laufzeit = (await szenario(zeit=None, ws=False, raeume=["climate.bad"])).laufzeit
    assert laufzeit.lage.ruhig is False

    freezer.tick(timedelta(hours=2, minutes=1))
    await laufzeit.auswerten()
    assert laufzeit.lage.ruhig is True

    _thermostat(hass, "climate.bad", 20.3, 20.5, "heating")
    await hass.async_block_till_done()
    _thermostat(hass, "climate.bad", 20.4, 20.5)
    freezer.tick(timedelta(minutes=30))
    await laufzeit.auswerten()
    assert laufzeit.lage.ruhig is False


@pytest.mark.parametrize("tag", [(2027, 3, 28), (2026, 10, 25)], ids=["fruehjahr", "herbst"])
def test_die_ruhe_der_raeume_zaehlt_an_der_umstellung_echte_zeit(tag):
    from zoneinfo import ZoneInfo

    from custom_components.heatnexus.automatik.laufzeit import Laufzeit

    zuletzt = datetime(*tag, 0, 30, tzinfo=UTC)
    wien = ZoneInfo("Europe/Vienna")
    lauf = SimpleNamespace(
        konfig={"raeume": ["climate.bad"]},
        werte=SimpleNamespace(ruhe_h=2.0),
        anforderung_zuletzt=zuletzt.astimezone(wien),
    )
    nach = [(zuletzt + timedelta(minutes=n)).astimezone(wien) for n in (90, 119, 120, 150)]
    assert [Laufzeit._ruhig(lauf, zeit) for zeit in nach] == [False, False, True, True]


async def test_temperaturfuehler_zaehlen_gegen_die_wunschtemperatur_ohne_anforderung(szenario):
    lage = (await szenario(zeit=None, ws=False, raum_ziel=20.0)).laufzeit.lage
    assert (lage.raeume, lage.ruhig) == (((21.4, 20.0),), None)


async def test_zur_wahl_stehen_fremde_thermostate_waermequellen_und_wetter_mit_vorhersage(
    hass, szenario
):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    sz = await szenario(zeit=None, einrichten=False)
    _thermostat(hass, "climate.bad", 20.4, 20.5)
    eigener = er.async_get(hass).async_get_entity_id("climate", DOMAIN, f"{HEIZKREIS}-thermostat")
    _thermostat(hass, eigener, 20.0, 21.0)
    quelle = _quelle(hass)
    hass.states.async_set("binary_sensor.tuer", "off", {"device_class": "door"})
    hass.states.async_set("weather.nur_jetzt", "sunny", {"supported_features": 0})
    hass.states.async_set("weather.tage", "sunny", {"supported_features": 1})

    ergebnis = (await sz.senden(type="heatnexus/automatik/kandidaten"))["result"]

    kennungen = {e["entity_id"]: e for e in ergebnis["temperatur"]}
    assert kennungen["climate.bad"]["art"] == "thermostat"
    assert eigener not in kennungen
    assert [e["entity_id"] for e in ergebnis["vorrang"]] == [quelle]
    wetter = {e["entity_id"] for e in ergebnis["wetter"]}
    assert "weather.nur_jetzt" not in wetter
    assert {"weather.tage", "weather.home"} <= wetter


async def test_als_raum_steht_von_heatnexus_nur_die_raumtemperatur_zur_wahl(hass, szenario):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    sz = await szenario(zeit=None, einrichten=False)
    temperatur = {"device_class": "temperature", "unit_of_measurement": "°C"}

    def eigen(name: str, kennung: str) -> str:
        eintrag = er.async_get(hass).async_get_or_create(
            "sensor", DOMAIN, kennung, suggested_object_id=name
        )
        hass.states.async_set(eintrag.entity_id, "50.0", temperatur)
        return eintrag.entity_id

    raum = eigen("hk_raumtemperatur_ist", "SN9-2-0-1-0")
    fremde = {
        eigen("kessel_abgastemperatur", "SN9-60-0-11-0"),
        eigen("kesseltemperatur_ist", "SN9-60-0-7-0"),
        eigen("automatik_gedaempft", "SN9-2-0-automatik-gedaempft"),
    }
    hass.states.async_set("sensor.kueche_temperatur", "20.0", temperatur)
    _thermostat(hass, "climate.zimmer", 20.4, 20.5)

    ergebnis = (await sz.senden(type="heatnexus/automatik/kandidaten"))["result"]

    kennungen = [e["entity_id"] for e in ergebnis["temperatur"]]
    assert {raum, "sensor.kueche_temperatur"} <= set(kennungen)
    assert not fremde & set(kennungen)
    assert kennungen[0] == "climate.zimmer"


async def test_eine_waermequelle_nennt_in_der_wahl_ihre_bauart(hass, szenario, monkeypatch):
    from custom_components.heatnexus import waermequelle

    sz = await szenario(zeit=None, einrichten=False)
    quelle = _quelle(hass)
    monkeypatch.setattr(waermequelle, "bauart", lambda _hass, k: "ofen" if k == quelle else None)

    ergebnis = (await sz.senden(type="heatnexus/automatik/kandidaten"))["result"]

    assert [e.get("bauart") for e in ergebnis["vorrang"]] == ["Ofen"]


async def test_eingefrorenes_thermostat_wird_aus_dem_verlauf_erkannt(
    hass, szenario, monkeypatch, freezer
):
    from homeassistant.core import State

    from custom_components.heatnexus.automatik import nachladen

    freezer.move_to(MORGEN)
    jetzt = _jetzt()
    _thermostat(hass, "climate.ess", 29.7, 21.0)
    _thermostat(hass, "climate.bad", 20.4, 20.5)
    attribute = {"current_temperature": 29.7, "temperature": 21.0}

    def bad(ist, stunden):
        werte = {"current_temperature": ist}
        return State("climate.bad", "heat", werte, last_updated=jetzt - timedelta(hours=stunden))

    _aufzeichnung(
        hass,
        monkeypatch,
        {
            "climate.ess": [
                State("climate.ess", "auto", attribute, last_updated=jetzt - timedelta(hours=30)),
                State("climate.ess", "heat", attribute, last_updated=jetzt - timedelta(hours=2)),
            ],
            "climate.bad": [bad(20.1, 20), bad(20.4, 1)],
        },
    )
    sz = await szenario(zeit=None, ws=False, raeume=["climate.bad", "climate.ess"])
    laufzeit = sz.laufzeit
    await nachladen.heute_nachtragen(hass, laufzeit)

    assert laufzeit.veraltet("climate.ess") is True
    assert laufzeit.veraltet("climate.bad") is False
    await laufzeit.auswerten()
    assert laufzeit.lage.raeume == ((20.4, 20.5),)


async def test_ausgeschaltete_thermostate_sind_raeume_ohne_bedarf(hass, szenario):
    for kennung, ist in (("climate.bad", 20.1), ("climate.kueche", 19.5)):
        hass.states.async_set(
            kennung,
            "off",
            {"current_temperature": ist, "temperature": None, "hvac_action": "off"},
        )
    sz = await szenario(zeit=None, ws=False, raeume=["climate.bad", "climate.kueche"])
    lage = sz.laufzeit.lage
    assert lage.raeume == ()
    assert lage.aus == (20.1, 19.5)
    assert lage.raum == pytest.approx(19.8)
    assert sz.laufzeit.zustand.value != "keine_daten"


async def test_kaeltester_raum_zaehlt_gegen_sein_eigenes_ziel(hass, szenario):
    """Raum A 20,5 °C bei Ziel 22, Raum B 21,0 °C bei Ziel 20: A fehlen 1,5 K."""
    _thermostat(hass, "climate.a", 20.5, 22.0)
    _thermostat(hass, "climate.b", 21.0, 20.0)
    sz = await szenario(ws=False, raeume=["climate.a", "climate.b"], raum_art="minimum")
    laufzeit = sz.laufzeit
    laufzeit.hausmodell = _modell(14)
    laufzeit.stunden = _stundenprognose(10.0)
    jetzt = _jetzt()
    laufzeit.gedaechtnis = replace(
        laufzeit.gedaechtnis,
        absenkung_art="pause",
        absenkung_von=jetzt,
        absenkung_bis=jetzt + timedelta(hours=3),
        absenkung_ziel=jetzt + timedelta(hours=10),
        absenkung_basis=21.0,
        absenkung_soll=10.5,
        absenkung_anlass="modell",
    )
    await laufzeit.auswerten()
    v = laufzeit.lage.vorhersage
    assert (v.stufe, round(v.ziel_min, 1), v.rueckkehr) == ("programm", 22.1, True)
    assert (laufzeit.lage.raum, laufzeit.gedaechtnis.absenkung_art) == (20.5, None)


# --- Vorrangquellen -----------------------------------------------------------
def _quelle(hass, zustand: str = "on") -> str:
    """Eine Wärmequelle von HeatNexus, wie sie `binary_sensor` anlegt."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = er.async_get(hass).async_get_or_create(
        "binary_sensor", DOMAIN, "SN1-waermequelle-q1", suggested_object_id="solaranlage"
    )
    hass.states.async_set(eintrag.entity_id, zustand, {"friendly_name": "Solaranlage"})
    return eintrag.entity_id


async def test_vorrangquelle_zaehlt_ihre_minuten(hass, szenario, freezer):
    sz = await szenario(einrichten=False)
    quelle = _quelle(hass)
    laufzeit = await sz.einrichten(vorrang=[quelle])
    assert laufzeit.lage.vorrang_laeuft is True
    assert laufzeit.lage.vorrang_name == "Solaranlage"

    freezer.tick(timedelta(minutes=30))
    hass.states.async_set(quelle, "off", {"friendly_name": "Solaranlage"})
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=30))
    await laufzeit.auswerten()

    assert laufzeit.lage.vorrang_laeuft is False
    assert laufzeit.lage.vorrang_minuten == pytest.approx(30)
    kreis = await sz.kreis()
    assert kreis["kennwerte"]["vorrang"] == {"laeuft": False, "minuten": 30, "entity": quelle}
    stunde = next(s for s in kreis["tag"]["stunden"] if s["stunde"] == 8)
    assert stunde["vorrang"] is True


async def test_lieferbeginn_einer_vorrangquelle_rechnet_sofort(hass, szenario):
    """Der Lieferbeginn rechnet sofort; ein Eingriff folgt nach den nötigen Takten."""
    sz = await szenario(ws=False, einrichten=False)
    quelle = _quelle(hass, "off")
    laufzeit = await sz.einrichten(vorrang=[quelle])
    vorher = len(sz.protokoll)

    hass.states.async_set(quelle, "on", {"friendly_name": "Solaranlage"})
    await hass.async_block_till_done()

    assert laufzeit.anstehend.zustand.value == "sonnentag"
    assert "Solaranlage liefert" in laufzeit.begruendung
    assert len(sz.protokoll) == vorher
    await sz.takte()
    assert len(sz.protokoll) == vorher + 1
    assert sz.protokoll[0]["text"].startswith("Solaranlage liefert")


# --- Tagesansicht -------------------------------------------------------------
async def test_stundenraster_zeigt_was_je_stunde_galt(szenario, freezer):
    """Vergangene Stunden behalten ihre Aktion; kommende zeigen den Plan."""
    from custom_components.heatnexus.automatik import regel, tagesansicht

    laufzeit = (await szenario(ws=False, takte=True)).laufzeit
    assert laufzeit.zustand == regel.Zustand.SONNENTAG

    freezer.tick(timedelta(hours=3))
    laufzeit.gedaechtnis = regel.Gedaechtnis(
        saison=regel.NUR_WW, saison_seit=_jetzt(), saison_soll=21.0
    )
    await laufzeit.auswerten()

    aktionen = {s["stunde"]: s["aktion"] for s in tagesansicht.heute(laufzeit, _jetzt())["stunden"]}
    assert (aktionen[8], aktionen[11], aktionen[15], aktionen[5]) == (
        "absenkung",
        "nur_ww",
        "nur_ww",
        "programm",
    )


async def test_tagesansicht_nennt_auf_und_untergang(szenario):
    """Das Raster entscheidet Tag oder Nacht nach der Sonne, nicht nach der Bewölkung."""
    from custom_components.heatnexus.automatik import tagesansicht

    laufzeit = (await szenario(ws=False)).laufzeit
    await laufzeit.auswerten()

    tag = tagesansicht.heute(laufzeit, _jetzt())
    assert 0 < tag["aufgang"] < 12 < tag["untergang"] < 24
    vorschau = tagesansicht.vorschau(laufzeit, _jetzt())
    assert all(0 < t["tag"]["aufgang"] < t["tag"]["untergang"] < 24 for t in vorschau)


async def test_die_volle_stunde_vermerkt_den_modus(hass, szenario, freezer):
    """Der Stundentakt trägt Aktion und Modus-Laufzeiten nach, auch ohne Ereignis."""
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    # MORGEN liegt nicht an der Tagesgrenze, damit +1 h nicht in den nächsten Tag rutscht.
    laufzeit = (await szenario()).laufzeit
    naechste = (_jetzt() + timedelta(hours=1)).replace(minute=0, second=5, microsecond=0)
    freezer.move_to(naechste)
    async_fire_time_changed(hass, naechste)
    await hass.async_block_till_done()
    assert laufzeit.verlauf["stunden"][str(naechste.hour)]["aktion"] == "programm"
    assert set(laufzeit.als_dict()["modus_lauf"]) == {"absenkung", "nur_ww", "heizpause"}


# --- Entitäten ---------------------------------------------------------------
async def test_ausrichtung_ist_eine_auswahl_entitaet(szenario):
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN
    from custom_components.heatnexus.automatik.verwaltung import DOMAENE_JE_ART

    sz = await szenario(zeit=None, ws=False)
    auswahl = KLASSEN["ausrichtung"](sz.verwaltung, HEIZKREIS)
    assert DOMAENE_JE_ART["ausrichtung"] == "select"
    assert auswahl.options == ["eco", "ausgewogen", "komfort"]
    assert auswahl.current_option == "ausgewogen"

    await auswahl.async_select_option("eco")

    assert sz.verwaltung.konfig(HEIZKREIS)["ausrichtung"] == "eco"
    assert auswahl.current_option == "eco"


async def test_automatik_bekommt_ein_eigenes_geraet(hass, szenario):
    # Die Namen und Meldungen werden hier auf Deutsch geprüft; Englisch prüft test_texte.
    hass.config.language = "de"
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN
    from custom_components.heatnexus.const import DOMAIN

    sz = await szenario(zeit=None, ws=False)
    for art in ("modus", "zustand", "gedaempft"):
        geraet = felder(KLASSEN[art](sz.verwaltung, HEIZKREIS).device_info)
        assert geraet["identifiers"] == {(DOMAIN, f"{HEIZKREIS}-automatik")}
        assert geraet["name"] == f"{ANLAGE} · Automatik Heizkreis"
        assert geraet["model"] == "Automatik"


async def test_auswahl_fuehrt_aus_und_die_modi(szenario):
    """„Aus" setzt `aktiv` zurück; der Modus bleibt im Store und kehrt beim Einschalten zurück."""
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN

    sz = await szenario(zeit=None, ws=False, modus="empfehlen")
    auswahl = KLASSEN["modus"](sz.verwaltung, HEIZKREIS)
    assert auswahl.options == ["aus", "beobachten", "empfehlen", "schalten"]
    assert "schalter" not in KLASSEN

    await auswahl.async_select_option("aus")
    konfig = sz.laufzeit.konfig
    assert (konfig["aktiv"], konfig["modus"]) == (False, "empfehlen")
    assert KLASSEN["modus"](sz.verwaltung, HEIZKREIS).current_option == "aus"

    await auswahl.async_select_option("schalten")
    neu = KLASSEN["modus"](sz.verwaltung, HEIZKREIS)
    assert sz.laufzeit.konfig["aktiv"] is True
    assert neu.current_option == "schalten"


async def test_gespeicherte_abgeschaltete_automatik_zeigt_aus(szenario):
    """Ein Store mit `aktiv` = False aus der Zeit des Schalters erscheint in der Auswahl als „Aus"."""
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN

    sz = await szenario(zeit=None, ws=False)
    await sz.verwaltung.einstellen(HEIZKREIS, {"aktiv": False, "modus": "beobachten"})

    assert KLASSEN["modus"](sz.verwaltung, HEIZKREIS).current_option == "aus"


async def test_sensoren_der_automatik(szenario):
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN

    sz = await szenario(ws=False, modus="schalten", takte=True)
    laufzeit = sz.laufzeit

    def wert(art):
        return KLASSEN[art](sz.verwaltung, HEIZKREIS).native_value

    assert wert("gedaempft") == round(laufzeit.lage.at_gedaempft, 1)
    assert laufzeit.lage.grenze_steuerung == 18.0
    assert wert("heizgrenze") == 18.0
    assert wert("abweichung") == pytest.approx(0.4)
    assert wert("sonnenquote") == round(laufzeit.lage.sonnenquote)
    assert wert("eingriffe") == 1
    assert wert("letzter_eingriff") == datetime.fromisoformat(sz.protokoll[0]["zeit"])
    # Der früheste Beginn heute ist vorbei; es gilt der Sonnenaufgang morgen.
    morgen = (_jetzt() + timedelta(days=1)).date()
    assert wert("naechste_entscheidung") == laufzeit.sonne(morgen)[0]


async def test_auskuehlzeit_erscheint_erst_mit_dem_freigegebenen_hausmodell(szenario):
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN

    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    laufzeit.hausmodell = None
    sensor = KLASSEN["auskuehlzeit"](sz.verwaltung, HEIZKREIS)
    assert (sensor.native_value, sensor.native_unit_of_measurement) == (None, "h")
    laufzeit.hausmodell = SimpleNamespace(
        auskuehlzeit_h=42.37, sonne_k_h=0.0, fehler=[0.35], fehler_bleibt=[0.42]
    )
    assert sensor.native_value is None
    assert sensor.extra_state_attributes["freigegeben"] is False
    laufzeit.hausmodell = SimpleNamespace(
        auskuehlzeit_h=42.37, sonne_k_h=0.0, fehler=[0.2] * 14, fehler_bleibt=[0.5] * 14
    )
    assert sensor.native_value == 42.4
    # Das Speichern erwartet ein echtes Modell.
    laufzeit.hausmodell = None


async def test_stoerung_meldet_eine_gesperrte_steuerung(szenario):
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN

    sz = await szenario(ws=False)
    stoerung = KLASSEN["stoerung"](sz.verwaltung, HEIZKREIS)
    assert stoerung.is_on is False

    bis = (_jetzt() + timedelta(hours=1)).isoformat()
    sz.laufzeit.steller.stand = replace(sz.laufzeit.steller.stand, gesperrt_bis=bis)
    assert stoerung.is_on is True


@pytest.mark.parametrize(
    ("modus", "erwartet"), [("schalten", "stoerung"), ("beobachten", "beobachten")]
)
async def test_im_beobachten_ist_die_sicherheitsregel_keine_stoerung(szenario, modus, erwartet):
    from custom_components.heatnexus.automatik import kennzahlen
    from custom_components.heatnexus.automatik.regel import Zustand

    sz = await szenario(ws=False)
    await sz.modus(modus)
    sz.laufzeit.zustand = Zustand.SICHERHEIT
    assert kennzahlen.status(sz.laufzeit) == erwartet
    assert kennzahlen.gestoert(sz.laufzeit) is (modus == "schalten")


async def test_heizgrenzen_der_steuerung_lassen_sich_setzen(szenario):
    """Eine Handeinstellung: geschrieben an die Steuerung, ohne Budget der Automatik."""
    sz = await szenario(zeit=None)

    antwort = await sz.senden(
        type="heatnexus/automatik/heizgrenzen",
        heizkreis=HEIZKREIS,
        heizbetrieb=17.5,
        absenkbetrieb=4.0,
    )

    assert antwort["success"], antwort
    assert sz.geschrieben == [(f"{PREFIX}/3/21/0", "17.5"), (f"{PREFIX}/3/2/0", "4.0")]
    assert sz.protokoll[0]["art"] == "einstellung"
    assert sz.laufzeit.steller.stand.eingriffe == 0


@pytest.mark.parametrize("felder", [{"heizbetrieb": 35.0}, {"absenkbetrieb": -12.0}, {}])
async def test_heizgrenzen_ausserhalb_des_bereichs_werden_abgewiesen(szenario, felder):
    sz = await szenario(zeit=None)
    antwort = await sz.senden(type="heatnexus/automatik/heizgrenzen", heizkreis=HEIZKREIS, **felder)
    assert not antwort["success"]
    assert sz.geschrieben == []


async def test_teilweise_gesetzte_heizgrenzen_stehen_im_protokoll(hass, szenario):
    """Lehnt die Steuerung den zweiten Wert ab, bleibt der erste nachvollziehbar."""
    # Die Namen und Meldungen werden hier auf Deutsch geprüft; Englisch prüft test_texte.
    hass.config.language = "de"
    sz = await szenario(zeit=None)
    geschrieben = []

    async def update(oid: str, wert: str) -> None:
        if oid.endswith("/3/2/0"):
            raise RuntimeError("abgelehnt")
        geschrieben.append((oid, wert))

    sz.coordinator.client.update = update
    antwort = await sz.senden(
        type="heatnexus/automatik/heizgrenzen",
        heizkreis=HEIZKREIS,
        heizbetrieb=17.5,
        absenkbetrieb=4.0,
    )

    assert not antwort["success"]
    assert "Absenkbetrieb" in antwort["error"]["message"]
    assert geschrieben == [(f"{PREFIX}/3/21/0", "17.5")]
    assert sz.protokoll[0]["art"] == "einstellung"
    assert "Heizbetrieb 17,5\u202f°C" in sz.protokoll[0]["text"]


# --- System-Gerät -------------------------------------------------------------
async def test_system_geraet_buendelt_die_automatiken(hass, szenario):
    # Die Namen und Meldungen werden hier auf Deutsch geprüft; Englisch prüft test_texte.
    hass.config.language = "de"
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.automatik import system
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN
    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.registrierung import geraet_suchen

    sz = await szenario(ws=False)
    entry = sz.eintrag
    kennung = system.system_kennung(entry.entry_id)

    geraet = geraet_suchen(dr.async_get(hass), kennung, entry.entry_id)
    assert geraet is not None
    assert geraet.name == "HeatNexus Automatik"
    kreis = felder(KLASSEN["modus"](sz.verwaltung, HEIZKREIS).device_info)
    assert kreis.get("via_device_id") == geraet.id or kreis.get("via_device") == (DOMAIN, kennung)

    def wert(art):
        entitaet = system.KLASSEN[art](sz.verwaltung, entry.entry_id)
        return entitaet.is_on if art in system.BINAER_ARTEN else entitaet.native_value

    assert (wert("status"), wert("automatiken"), wert("stoerung")) == ("beobachten", 1, False)
    assert wert("prognose") is True

    await sz.modus("schalten")
    await sz.takte()
    assert (wert("status"), wert("eingriffe")) == ("eingriff", 1)
    assert wert("letzter_eingriff") is not None
    assert wert("naechste_entscheidung") is not None

    await sz.verwaltung.entfernen(HEIZKREIS)
    assert geraet_suchen(dr.async_get(hass), kennung, entry.entry_id) is None


async def test_sonnentag_aktiv_bleibt_waehrend_der_heizpause_aus(szenario):
    from custom_components.heatnexus.automatik import regel, system

    sz = await szenario(ws=False, modus="schalten")
    sensor = system.KLASSEN["sonnentag_aktiv"](sz.verwaltung, sz.eintrag.entry_id)
    jetzt = _jetzt()
    laufend = {
        "absenkung_von": jetzt,
        "absenkung_bis": jetzt + timedelta(hours=3),
        "absenkung_soll": 17.0,
    }

    sz.laufzeit.gedaechtnis = regel.Gedaechtnis(absenkung_art=regel.PAUSE, **laufend)
    assert sensor.is_on is False
    sz.laufzeit.gedaechtnis = regel.Gedaechtnis(absenkung_art=regel.SONNE, **laufend)
    assert sensor.is_on is True


async def _heizgrenze_nach_neustart(hass, szenario, gespeichert, at=18.4, ohne_lage=False):
    """Der Sensor „über Heizgrenze“ bei AT 18,4 °C, Grenze 18 °C, nach einem Neustart."""
    from homeassistant.core import State
    from pytest_homeassistant_custom_component.common import mock_restore_cache_with_extra_data

    from custom_components.heatnexus.automatik import system

    sz = await szenario(ws=False, takte=True)
    sz.laufzeit.lage = None if ohne_lage else replace(sz.laufzeit.lage, at=at)
    entity_id = "binary_sensor.automatik_ueber_heizgrenze"
    vorher = [(State(entity_id, "off"), {"heizkreise": gespeichert})] if gespeichert else []
    mock_restore_cache_with_extra_data(hass, vorher)
    sensor = system.KLASSEN["ueber_heizgrenze"](sz.verwaltung, sz.eintrag.entry_id)
    sensor.hass, sensor.entity_id = hass, entity_id
    await sensor.async_added_to_hass()
    return sensor


async def test_heizgrenze_haelt_im_band_den_zustand_vor_dem_neustart(hass, szenario):
    sensor = await _heizgrenze_nach_neustart(hass, szenario, {HEIZKREIS: False})
    assert sensor.is_on is False
    assert sensor.extra_restore_state_data.as_dict() == {"heizkreise": {HEIZKREIS: False}}


async def test_heizgrenze_ohne_gespeicherten_zustand_entscheidet_die_seite_der_grenze(
    hass, szenario
):
    sensor = await _heizgrenze_nach_neustart(hass, szenario, None)
    assert sensor.is_on is True


@pytest.mark.parametrize("ohne_lage", [False, True])
async def test_heizgrenze_zeigt_vor_dem_ersten_lauf_den_gespeicherten_zustand(
    hass, szenario, ohne_lage
):
    sensor = await _heizgrenze_nach_neustart(
        hass, szenario, {HEIZKREIS: True}, at=None, ohne_lage=ohne_lage
    )
    assert sensor.is_on is True


async def test_system_kennungen_gelten_als_bekannt(szenario):
    from custom_components.heatnexus.automatik import system

    sz = await szenario(zeit=None, ws=False)
    kennungen = sz.verwaltung.kennungen(sz.eintrag.entry_id)
    assert system.system_unique_id(sz.eintrag.entry_id, "status") in kennungen


class _Aufnahme:
    """Steht für `async_add_entities` und merkt sich Entitäten und Untereintrag."""

    def __init__(self) -> None:
        self.entitaeten: list = []
        self.untereintraege: list = []

    def __call__(self, neue, *, config_subentry_id=None) -> None:
        self.entitaeten.extend(neue)
        self.untereintraege.append(config_subentry_id)


async def test_entitaeten_der_automatik_gehoeren_dem_untereintrag(hass, szenario):
    """`anmelden` legt je Art eine Entität an; die des Systems tragen die Systemkennung."""
    from custom_components.heatnexus.automatik import entitaeten, system

    sz = await szenario(zeit=None)
    await hass.async_block_till_done()
    sub_id = sz.verwaltung.subeintrag(sz.eintrag)
    assert sub_id is not None
    neue = ("sonnentag_heute", "nur_ww_heute", "modus_seit", "prognose_mittel", "ueber_heizgrenze")
    for modul, art in [*((system, art) for art in neue), (entitaeten, "modus")]:
        aufnahme = _Aufnahme()
        modul.anmelden(hass, sz.eintrag, aufnahme, art)
        assert aufnahme.entitaeten, art
        assert aufnahme.untereintraege == [sub_id]
        if modul is system:
            assert aufnahme.entitaeten[0].unique_id.endswith(f"-automatik-system-{art}")


def test_gleichnamige_heizkreise_bleiben_im_attribut_getrennt():
    from custom_components.heatnexus.automatik.system import SystemAutomatiken

    def kreis(kennung: str, anlage: str) -> SimpleNamespace:
        coordinator = SimpleNamespace(label=anlage)
        return SimpleNamespace(
            device_id=kennung, entry_id="e", name="UMLZ HEIZKREIS", coordinator=coordinator
        )

    kreise = [
        kreis("SN1-2-0", "Anlage A"),
        kreis("SN2-2-0", "Anlage B"),
        kreis("SN3-2-0", "Anlage B"),
    ]
    verwaltung = SimpleNamespace(laufzeiten={k.device_id: k for k in kreise})

    sensor = SystemAutomatiken(verwaltung, "e")

    assert sensor.extra_state_attributes == {
        "heizkreise": [
            "Anlage A · UMLZ HEIZKREIS",
            "Anlage B · UMLZ HEIZKREIS (SN2-2-0)",
            "Anlage B · UMLZ HEIZKREIS (SN3-2-0)",
        ]
    }


# --- Diagnose -----------------------------------------------------------------
async def test_diagnose_enthaelt_die_automatik(hass, szenario):
    """Ohne den Stand der Automatik lässt sich ein gemeldeter Eingriff nicht nachvollziehen."""
    from custom_components.heatnexus import diagnostics

    sz = await szenario(ws=False, takte=True)

    automatik = diagnostics.automatik_auszug(hass, sz.eintrag)
    assert automatik["system"] == {"automatiken": 1, "status": "beobachten"}
    (auszug,) = automatik["heizkreise"]
    assert auszug["zustand"] == "sonnentag"
    assert auszug["lage"]["grenze_steuerung"] == 18.0
    assert auszug["grenze"] == 18.0
    assert auszug["werte"]["grenze_versatz"] == 0.0
    assert auszug["protokoll"][0]["art"] == "haette"
    for schluessel in ("konfig", "gedaechtnis", "steller", "vorrang", "verlauf", "korrektur"):
        assert schluessel in auszug
    assert (auszug["hausmodell"], auszug["vorhersage"]) == (None, None)


# --- Start und Neustart --------------------------------------------------------
async def test_regel_wartet_auf_die_werte_der_steuerung(hass, szenario, anlage, freezer):
    _, coordinator = anlage
    grenze = coordinator.data["oids"].pop(f"{PREFIX}/3/21/0")
    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    assert laufzeit._wartet is True

    sz.oids[f"{PREFIX}/3/21/0"] = grenze
    laufzeit._merken()
    await hass.async_block_till_done()
    assert laufzeit._wartet is False
    assert laufzeit.lage.grenze_steuerung == 18.0

    del sz.oids[f"{PREFIX}/3/21/0"]
    freezer.tick(timedelta(minutes=11))
    await laufzeit.auswerten()
    assert laufzeit._wartet is False
    # Eine Einstellung der Steuerung bleibt gültig, bis ein neuer Wert gelesen ist.
    assert laufzeit.lage.grenze_steuerung == 18.0


async def _neustart_waehrend_der_abwesenheit(hass, szenario, freezer, person: str | None):
    """Zehn Minuten nach Beginn der Absenkung startet HA neu; `person` ist ihr Stand danach."""
    hass.states.async_set("person.a", "not_home")
    sz = await szenario(ws=False, modus="schalten", personen=["person.a"])
    freezer.tick(timedelta(minutes=31))
    await sz.takte()
    assert sz.geschrieben == [(f"{PREFIX}/3/4/0", "18.0"), (f"{PREFIX}/2/10/0", "400")]
    assert sz.laufzeit.zustand.value == "abwesend"

    sz.geschrieben.clear()
    zustand = json.loads(json.dumps(sz.laufzeit.als_dict()))
    freezer.tick(timedelta(minutes=10))
    if person is None:
        hass.states.async_remove("person.a")
    else:
        hass.states.async_set("person.a", person)
    await sz.neu_starten(zustand)
    await sz.takte(1)
    return sz


async def test_neustart_haelt_die_absenkung_bei_abwesenheit(hass, szenario, freezer):
    sz = await _neustart_waehrend_der_abwesenheit(hass, szenario, freezer, "not_home")
    freezer.tick(timedelta(minutes=35))
    await sz.takte()

    assert sz.geschrieben == []
    assert sz.laufzeit.zustand.value == "abwesend"
    assert sz.laufzeit.begruendung.startswith("Niemand zu Hause – abgesenkt bis ")


async def test_neustart_beendet_die_absenkung_wenn_wieder_jemand_da_ist(hass, szenario, freezer):
    sz = await _neustart_waehrend_der_abwesenheit(hass, szenario, freezer, "home")

    assert sz.geschrieben == [ENDE]
    assert sz.protokoll[0]["text"].startswith("Wieder jemand zu Hause")


@pytest.mark.parametrize("person", [None, "unknown", "unavailable"])
@pytest.mark.parametrize(("danach", "geschrieben"), [("not_home", []), ("home", [ENDE])])
async def test_nach_dem_neustart_wartet_die_absenkung_auf_den_stand_der_personen(
    hass, szenario, freezer, person, danach, geschrieben
):
    sz = await _neustart_waehrend_der_abwesenheit(hass, szenario, freezer, person)
    assert sz.geschrieben == []
    assert sz.laufzeit.begruendung.startswith("Anwesenheit unbekannt")

    hass.states.async_set("person.a", danach)
    await sz.takte(1)

    assert sz.geschrieben == geschrieben


@pytest.mark.parametrize("neustart", [False, True])
async def test_fehlt_kurz_der_stand_einer_person_bleibt_die_absenkung(
    hass, szenario, freezer, neustart
):
    """Nach dem Start steht eine Person kurz auf `not_home`, `unknown`, `not_home`."""
    if neustart:
        sz = await _neustart_waehrend_der_abwesenheit(hass, szenario, freezer, "not_home")
    else:
        hass.states.async_set("person.a", "not_home")
        sz = await szenario(ws=False, modus="schalten", personen=["person.a"])
        freezer.tick(timedelta(minutes=31))
        await sz.takte()
        sz.geschrieben.clear()
    vorher = sz.laufzeit.gedaechtnis

    for person in ("unknown", "not_home", "unavailable", "not_home"):
        hass.states.async_set("person.a", person)
        freezer.tick(timedelta(minutes=5))
        await sz.takte(2)
        assert sz.geschrieben == [], person
        assert sz.laufzeit.zustand.value == "abwesend"
    assert sz.laufzeit.gedaechtnis == vorher

    hass.states.async_set("person.a", "home")
    await sz.takte(1)
    assert sz.geschrieben == [ENDE]


async def test_eine_im_stillstand_abgelaufene_absenkung_belegt_keine_abwesenheit(
    hass, szenario, freezer
):
    hass.states.async_set("person.a", "not_home")
    sz = await szenario(ws=False, zeit=NACHT, modus="schalten", personen=["person.a"])
    freezer.tick(timedelta(minutes=31))
    await sz.takte()
    assert sz.laufzeit.zustand.value == "abwesend"

    zustand = json.loads(json.dumps(sz.laufzeit.als_dict()))
    sz.geschrieben.clear()
    freezer.tick(timedelta(hours=48))
    await sz.neu_starten(zustand)
    await sz.takte(1)
    assert sz.laufzeit.lage.abwesend is False
    assert sz.geschrieben == []


async def test_ohne_absenkung_zaehlt_die_abwesenheit_nach_dem_start_neu(hass, szenario, freezer):
    hass.states.async_set("person.a", "not_home")
    sz = await szenario(ws=False, zeit=NACHT, modus="schalten", personen=["person.a"])
    await sz.neu_starten(json.loads(json.dumps(sz.laufzeit.als_dict())))
    freezer.tick(timedelta(minutes=29))
    await sz.takte(1)
    assert sz.laufzeit.lage.abwesend is False

    freezer.tick(timedelta(minutes=2))
    await sz.takte(1)
    assert sz.laufzeit.lage.abwesend is True


@pytest.mark.parametrize("adresse", ["3/58", "3/53"])
async def test_die_regel_wartet_auf_werte_die_nicht_jede_steuerung_fuehrt(
    szenario, anlage, adresse
):
    """`3/58` Behaglichkeit Korrekturwert, `3/53` Absenkbetrieb: Ungelesen rechnete die Regel falsch."""
    _, coordinator = anlage
    adresse = f"{PREFIX}/{adresse}/0"
    coordinator.client.oids = {adresse}
    sz = await szenario(ws=False)
    await sz.laufzeit.auswerten()
    assert sz.laufzeit._wartet is True

    coordinator.data["oids"][adresse] = "1.0"
    await sz.laufzeit.auswerten()
    assert sz.laufzeit._wartet is False


async def test_ohne_erste_antwort_der_steuerung_wartet_die_regel_ohne_frist(
    hass, szenario, anlage, freezer
):
    """Eine beim Start stille Steuerung liefert auch nach der Frist keine Werte zum Rechnen."""
    _, coordinator = anlage
    werte = dict(coordinator.data["oids"])
    coordinator.data["oids"].clear()
    coordinator.erste_antwort.clear()
    sz = await szenario(ws=False)
    freezer.tick(timedelta(hours=2))
    await sz.laufzeit.auswerten()
    assert sz.laufzeit._wartet is True

    # Fehlt nach der Antwort noch ein Wert, beginnt die Frist dafür erst jetzt.
    grenze = werte.pop(f"{PREFIX}/3/21/0")
    coordinator.data["oids"].update(werte)
    coordinator.erste_antwort.set()
    await sz.laufzeit.auswerten()
    assert sz.laufzeit._wartet is True

    coordinator.data["oids"][f"{PREFIX}/3/21/0"] = grenze
    sz.laufzeit._merken()
    await hass.async_block_till_done()
    assert sz.laufzeit._wartet is False


async def test_waehrend_die_regel_wartet_rechnen_auch_die_summensensoren(hass, szenario):
    """Nach dem Start fehlt ein Wert der Steuerung; die Sensoren am System-Gerät zeigen trotzdem gleich ihren Stand."""
    from homeassistant.helpers.dispatcher import async_dispatcher_connect

    from custom_components.heatnexus.automatik.laufzeit import SIGNAL_SYSTEM

    sz = await szenario(ws=False, einrichten=False)
    gemeldet = []
    async_dispatcher_connect(
        hass, SIGNAL_SYSTEM.format(sz.eintrag.entry_id), lambda: gemeldet.append(1)
    )
    del sz.oids[f"{PREFIX}/2/9/0"]

    laufzeit = await sz.einrichten()
    await hass.async_block_till_done()

    assert laufzeit._wartet is True
    assert gemeldet


async def test_nach_dem_start_gelten_die_zuletzt_gelesenen_heizgrenzen(szenario):
    """Der erste Abruf nach dem Start trägt `3/21` und `3/2` noch nicht; ein Rückfallwert wäre falsch."""
    sz = await szenario(ws=False)
    await sz.laufzeit.auswerten()
    zustand = sz.laufzeit.als_dict()
    assert (zustand["grenze_steuerung"], zustand["grenze_absenk"]) == (18.0, 5.0)

    for adresse in ("3/21", "3/2"):
        del sz.oids[f"{PREFIX}/{adresse}/0"]
    neu = await sz.neu_starten(zustand)
    assert neu.grenze_absenk() == 5.0
    await neu.auswerten()

    assert (neu.lage.grenze_steuerung, neu.lage.grenze_absenk) == (18.0, 5.0)


async def test_nach_dem_start_gilt_der_zuletzt_gelesene_absenkbetrieb(szenario):
    """Fehlte `3/53` Absenkbetrieb bis zum Abruf, rechnete die laufende Heizpause wie ohne ihn."""
    sz = await szenario(ws=False)
    await sz.laufzeit.auswerten()
    assert (sz.laufzeit.lage.absenkbetrieb, sz.laufzeit.lage.infinity) == (None, False)
    sz.oids[f"{PREFIX}/3/53/0"] = "14.0"
    await sz.laufzeit.auswerten()
    zustand = sz.laufzeit.als_dict()
    del sz.oids[f"{PREFIX}/3/53/0"]
    neu = await sz.neu_starten(zustand)
    await neu.auswerten()
    assert neu.lage.absenkbetrieb == 14.0


async def test_das_ziel_des_tages_kommt_aus_dem_zeitprogramm(szenario, anlage):
    """Samt `3/58` Behaglichkeit Korrekturwert, den auch `1/1` Raumtemperatur Sollwert zeigt."""
    _, coordinator = anlage
    sz = await szenario(ws=False)
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.lage.tagessoll is None
    programm = f"{PREFIX}/3/61/0"
    coordinator.data["devices"].append({"oid": programm, "type": "time_program"})
    punkte = [{"time": "06:00", "value": 21}, {"time": "22:00", "value": 16}]
    tage = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
    coordinator.data["objects"] = {programm: [{"weekdays": tage, "switchPoints": punkte}]}
    sz.oids.update({f"{PREFIX}/3/50/0": "1", f"{PREFIX}/3/58/0": "0.5"})
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.lage.tagessoll == 21.5


async def test_der_typ_des_heizkreises_kommt_aus_der_beschreibung(szenario, anlage):
    _, coordinator = anlage
    coordinator.data["devices"][0]["fct_type"] = 1
    sz = await szenario(ws=False)
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.lage.infinity is True


async def test_eine_waermere_stunde_schreibt_die_heizpause_nicht_neu(szenario, freezer):
    """`3/53` Absenkbetrieb 14 °C; die Pause endet 2,5 K unter der höchsten AT."""
    sz = await szenario(ws=False, modus="schalten")
    sz.oids.update({f"{PREFIX}/3/53/0": "14.0", f"{PREFIX}/0/0/0": "18.6"})
    sz.laufzeit.stunden = _stundenprognose(19.5)
    await sz.takte()
    assert sz.geschrieben == [(f"{PREFIX}/3/4/0", "14.0"), (f"{PREFIX}/2/10/0", "400")]
    sz.geschrieben.clear()
    sz.laufzeit.stunden = _stundenprognose(12.0)
    for at in ("20.5", "17.1"):
        freezer.tick(timedelta(minutes=61))
        sz.oids.update({f"{PREFIX}/0/0/0": at, f"{PREFIX}/1/2/0": "0.0"})
        await sz.takte()
        assert (sz.geschrieben, sz.laufzeit.zustand.value) == ([], "heizpause")
    assert sz.laufzeit.als_dict()["gedaechtnis"]["pause_at_max"] == 20.5


@pytest.mark.parametrize(
    ("schritt", "erster", "ende"),
    [
        (1, 0, (17, 30)),
        # Dreistündlich: 15 Uhr 19,5 °C, 18 Uhr 12 °C; dazwischen fällt es um 17 Uhr unter das Pausenende.
        (3, 0, (17, 30)),
        # Um 16 Uhr 19,5 °C, um 19 Uhr 12 °C.
        (3, 1, (18, 30)),
        # Alle vier Stunden sagt zu wenig: Die Vorgabe läuft die vollen 400 Minuten.
        (4, 0, (19, 40)),
    ],
)
async def test_die_heizpause_reicht_nur_bis_zur_vorhergesagten_kaelte(
    szenario, freezer, schritt, erster, ende
):
    sz = await szenario(ws=False, modus="schalten")
    freezer.move_to(_jetzt().replace(hour=13, minute=0, second=0, microsecond=0))
    sz.oids.update({f"{PREFIX}/3/53/0": "14.0", f"{PREFIX}/0/0/0": "19.5"})
    sz.laufzeit.stunden = [
        {**stunde, "temperature": 19.5 if h < 17 else 12.0}
        for h, stunde in enumerate(_stundenprognose(19.5))
        if h % schritt == erster
    ]
    await sz.takte()
    dauer = next(int(wert) for oid, wert in sz.geschrieben if oid.endswith("/2/10/0"))
    bis = _jetzt() + timedelta(minutes=dauer)
    assert (bis.hour, bis.minute) == ende


async def _pause_mit_behaglichkeit(szenario, freezer, zaehlt: bool, korrektur: str = "0.5"):
    """Eine Heizpause mit 13,5 °C; `1/1` zeigt sie nach dem Abruf mit oder ohne `3/58`."""
    sz = await szenario(ws=False, modus="schalten")
    sz.oids.update(
        {
            f"{PREFIX}/3/53/0": "14.0",
            f"{PREFIX}/0/0/0": "18.6",
            f"{PREFIX}/3/58/0": korrektur,
        }
    )
    sz.laufzeit.stunden = _stundenprognose(19.5)
    await sz.takte()
    soll = float(dict(sz.geschrieben)[f"{PREFIX}/3/4/0"])
    sz.geschrieben.clear()
    freezer.tick(timedelta(minutes=30))
    gezeigt = soll + (float(korrektur) if zaehlt else 0.0)
    sz.oids.update(
        {
            f"{PREFIX}/3/4/0": f"{soll:.1f}",
            f"{PREFIX}/1/1/0": f"{gezeigt:.1f}",
            f"{PREFIX}/2/10/0": "370",
            f"{PREFIX}/2/9/0": "4",
            f"{PREFIX}/1/2/0": "0.0",
        }
    )
    sz.laufzeit._merken()
    return sz


def _nachlesen_zaehlen(sz) -> list[list[str]]:
    gelesen, echt = [], sz.coordinator.werte_nachlesen

    async def nachlesen(oids):
        gelesen.append(list(oids))
        return await echt(oids)

    sz.coordinator.werte_nachlesen = nachlesen
    return gelesen


@pytest.mark.parametrize("korrektur", ["0.5", "-0.5", "2.0"])
@pytest.mark.parametrize("zaehlt", [True, False])
async def test_die_behaglichkeit_an_der_vorgabe_ist_kein_handeingriff(
    szenario, freezer, zaehlt, korrektur
):
    """Ob die Steuerung `3/58` zur Vorgabe zählt, klärt `3/4` mit einer einzigen Anfrage."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, zaehlt, korrektur)
    gelesen = _nachlesen_zaehlen(sz)
    await sz.takte(3)
    assert (sz.laufzeit.pausiert_bis, sz.laufzeit.zustand.value) == (None, "heizpause")
    assert gelesen == ([[f"{PREFIX}/3/4/0", f"{PREFIX}/1/1/0"]] if zaehlt else [])


@pytest.mark.parametrize("zaehlt", [True, False])
@pytest.mark.parametrize("vorgabe", [14.0, 13.0, 21.0])
async def test_eine_andere_vorgabe_bleibt_mit_behaglichkeit_ein_handeingriff(
    szenario, freezer, zaehlt, vorgabe
):
    """14,0 °C von Hand zeigen dasselbe `1/1` wie die eigenen 13,5 °C mit Korrekturwert."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, zaehlt)
    await sz.laufzeit.auswerten()
    sz.oids[f"{PREFIX}/3/4/0"] = str(vorgabe)
    sz.oids[f"{PREFIX}/1/1/0"] = str(vorgabe + (0.5 if zaehlt else 0.0))
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.pausiert_bis is not None
    assert sz.geschrieben == []


async def test_eine_verstellte_behaglichkeit_bleibt_ein_handeingriff(szenario, freezer):
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    await sz.laufzeit.auswerten()
    sz.oids.update({f"{PREFIX}/3/58/0": "1.5", f"{PREFIX}/1/1/0": "15.0"})
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.pausiert_bis is not None


def _nachlesen_ohne_antwort(sz, antwort=None):
    """Einzelne Anfragen bleiben ohne Antwort; gibt das Zurückstellen."""
    echt = sz.coordinator.werte_nachlesen

    async def nachlesen(_oids):
        return antwort

    def wieder_lesbar():
        sz.coordinator.werte_nachlesen = echt

    sz.coordinator.werte_nachlesen = nachlesen
    return wieder_lesbar


@pytest.mark.parametrize("neustart", [False, True])
@pytest.mark.parametrize("antwort", [None, {}])
async def test_eine_fehlende_antwort_macht_die_eigene_vorgabe_nicht_zum_handeingriff(
    szenario, freezer, antwort, neustart
):
    """Ob `1/1` nur um `3/58` daneben liegt, zeigt `3/4`; ohne Antwort wartet der Lauf."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    wieder_lesbar = _nachlesen_ohne_antwort(sz, antwort)
    if neustart:
        await sz.neu_starten(sz.laufzeit.als_dict())
        sz.laufzeit._merken()
    await sz.takte(3)
    assert (sz.laufzeit.pausiert_bis, sz.geschrieben) == (None, [])
    assert sz.laufzeit.gedaechtnis.absenkung_art == "pause"

    wieder_lesbar()
    await sz.takte(1)
    assert (sz.laufzeit.pausiert_bis, sz.laufzeit.zustand.value) == (None, "heizpause")


async def test_nach_dem_naechsten_abruf_gilt_die_abweichung_als_handeingriff(szenario, freezer):
    """14,0 °C von Hand zeigen dasselbe `1/1`; länger als bis zum Abruf bleibt das nicht offen."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    del sz.oids[f"{PREFIX}/3/4/0"]
    await sz.takte(3)
    assert sz.laufzeit.pausiert_bis is None

    freezer.tick(timedelta(minutes=5))
    # Der Abruf weckt den wartenden Lauf, ohne dass ein Takt nötig ist.
    sz.laufzeit._merken()
    await sz.hass.async_block_till_done()
    assert (sz.laufzeit.pausiert_bis is not None, sz.geschrieben) == (True, [])


@pytest.mark.parametrize("wert", [("2/10", "0"), ("3/50", "2")])
async def test_ein_klarer_handeingriff_wartet_nicht_auf_die_vorgabe(szenario, freezer, wert):
    """Beendete Vorgabe `2/10` und umgestellte Betriebswahl `3/50` sind auch ohne `3/4` eindeutig."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    _nachlesen_ohne_antwort(sz)
    sz.oids[f"{PREFIX}/{wert[0]}/0"] = wert[1]
    sz.laufzeit._merken()
    await sz.laufzeit.auswerten()
    assert (sz.laufzeit.pausiert_bis is not None, sz.geschrieben) == (True, [])


async def test_die_offene_ruecknahme_wartet_auf_die_vorgabe(szenario, freezer):
    """Ohne Antwort auf `3/4` liefe die eigene Vorgabe sonst nach dem Wechsel weiter."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    echt = sz.coordinator.werte_nachlesen

    async def ohne_vorgabe(oids):
        gelesen = await echt(oids)
        return {**gelesen, f"{PREFIX}/3/4/0": None} if f"{PREFIX}/3/4/0" in gelesen else gelesen

    sz.coordinator.werte_nachlesen = ohne_vorgabe
    sz.coordinator.client.ablehnen = True
    await sz.modus("beobachten")
    sz.coordinator.client.ablehnen = False
    await sz.takte(3)
    assert (sz.laufzeit.ruecknahme_offen, sz.geschrieben) == (True, [])
    assert sz.laufzeit.gedaechtnis.absenkung_art == "pause"

    sz.coordinator.werte_nachlesen = echt
    await sz.takte(1)
    assert (sz.laufzeit.ruecknahme_offen, sz.geschrieben) == (False, [ENDE])


async def test_nach_der_stille_des_moduls_zaehlt_was_es_frueher_meldete(szenario, freezer):
    """Seine Werte sind dann leer; fehlt die Vorgabe im Nachlesen, ist es trotzdem unvollständig."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    dauer, wahl = f"{PREFIX}/2/10/0", f"{PREFIX}/3/50/0"
    sz.coordinator.client.gemeldeter_wert = lambda oid: "90" if oid == dauer else None
    for oid in list(sz.oids):
        sz.oids[oid] = None

    async def nur_betriebswahl(oids):
        return {wahl: "1"}

    sz.coordinator.werte_nachlesen = nur_betriebswahl
    assert await sz.laufzeit._frisch_gelesen() is False


async def test_nach_dem_neustart_gilt_die_vorgabe_mit_behaglichkeit_als_eigene(szenario, freezer):
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    await sz.laufzeit.auswerten()
    neu = await sz.neu_starten(sz.laufzeit.als_dict())
    await neu.auswerten()
    assert (neu.pausiert_bis, neu.zustand.value) == (None, "heizpause")


async def test_nach_umgestellter_betriebswahl_endet_auch_die_vorgabe_mit_behaglichkeit(
    szenario, freezer
):
    """Vor dem Beenden vergleicht die Automatik `1/1`; der Korrekturwert ist kein fremder Raumsoll."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    sz.oids[f"{PREFIX}/3/50/0"] = "2"
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [ENDE]
    assert sz.laufzeit.pausiert_bis is not None


async def test_die_offene_eigene_vorgabe_steht_auch_ohne_antwort_auf_den_raumsoll_da(
    szenario, freezer
):
    """Fehlt nur `3/4` Raumsoll, läuft die eigene Vorgabe weiter; die Anzeige nennt den Grund."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    echt = sz.coordinator.werte_nachlesen

    async def ohne_vorgabe(oids):
        gelesen = await echt(oids)
        return {**gelesen, f"{PREFIX}/3/4/0": None} if f"{PREFIX}/3/4/0" in gelesen else gelesen

    sz.coordinator.werte_nachlesen = ohne_vorgabe
    sz.oids[f"{PREFIX}/3/50/0"] = "2"
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []
    assert sz.laufzeit.vorhaben.hindernis.grund == "ohne_antwort"


async def test_nach_der_pause_gilt_der_programmwert_nicht_der_mit_behaglichkeit(szenario, freezer):
    """Bis zum nächsten Abruf zeigt `1/1` noch die beendete Vorgabe samt Korrekturwert."""
    sz = await _pause_mit_behaglichkeit(szenario, freezer, True)
    await sz.laufzeit.auswerten()
    basis = sz.laufzeit.gedaechtnis.absenkung_basis
    await sz.laufzeit._zuruecknehmen()
    assert sz.laufzeit._soll(_jetzt()) == basis


async def test_laufzeiten_ohne_speicherstand_kommen_aus_dem_protokoll(hass, freezer):
    from custom_components.heatnexus.automatik.laufzeit import Laufzeit

    # Zeiten in der Zone der Testumgebung, damit der Tag dort um Mitternacht beginnt.
    freezer.move_to("2026-09-28 20:50:00-07:00")
    protokoll = [
        {
            "zeit": "2026-09-28T11:32:00-07:00",
            "art": "geschrieben",
            "text": "",
            "werte": [["/2/10/0", "0"], ["/3/50/0", "6"]],
        },
        {
            "zeit": "2026-09-28T07:30:00-07:00",
            "art": "geschrieben",
            "text": "",
            "werte": [["/3/4/0", "21.0"], ["/2/10/0", "400"]],
        },
    ]
    beschreibung = {"device_id": HEIZKREIS, "prefix": PREFIX, "preset_allowed": [0, 1, 6]}
    zustand = {
        "stand": {"protokoll": protokoll},
        "empfehlung": {"zustand": "sonnentag", "begruendung": "g", "seit": "gestern"},
    }

    laufzeit = Laufzeit(
        hass, Coordinator(), beschreibung, {}, zustand, lambda: None, "e", _keine_prognose
    )

    assert round(laufzeit.modus_lauf["absenkung"].minuten) == 242
    assert round(laufzeit.modus_lauf["nur_ww"].minuten) == 558
    assert laufzeit.empfehlung is None


def _nach_dem_stillstand(hass, zustand):
    """Eine Laufzeit aus dem Store, wie sie nach dem Neustart entsteht."""
    from custom_components.heatnexus.automatik.laufzeit import Laufzeit

    beschreibung = {"device_id": HEIZKREIS, "prefix": PREFIX, "preset_allowed": [0, 1, 6]}
    konfig = {"vorrang": ["binary_sensor.ofen"]}
    return Laufzeit(
        hass, Coordinator(), beschreibung, konfig, zustand, lambda: None, "e", _keine_prognose
    )


@pytest.mark.parametrize("danach", ["on", "off", None])
async def test_fremdwaerme_zaehlt_den_stillstand_nicht_mit(hass, freezer, danach):
    """Was die Quelle lieferte, während Home Assistant aus war, hat niemand gesehen."""
    start = _jetzt().replace(hour=10, minute=0, second=0, microsecond=0)
    tag = start.date().isoformat()
    zustand = {
        "vorrang": {"datum": tag, "minuten": 2.0, "seit": start.isoformat()},
        "vorrang_verlauf": {tag: 7.0},
    }
    freezer.move_to(start + timedelta(hours=6))
    laufzeit = _nach_dem_stillstand(hass, zustand)
    if danach is not None:
        hass.states.async_set("binary_sensor.ofen", danach)
    laufzeit._vorrang_fortschreiben(_jetzt())
    assert laufzeit.vorrang_verlauf[tag] == 7
    freezer.move_to(start + timedelta(hours=6, minutes=30))
    laufzeit._vorrang_fortschreiben(_jetzt())
    assert laufzeit.vorrang_verlauf[tag] == (37 if danach == "on" else 7)


@pytest.mark.parametrize(("beginn", "minuten"), [(10, 125), (-2, 120)], ids=["heute", "gestern"])
async def test_eine_abgelaufene_absenkung_zaehlt_nur_bis_zu_ihrem_ende(
    hass, freezer, beginn, minuten
):
    """Die Steuerung beendet sie selbst, auch während Home Assistant aus ist."""
    mitternacht = _jetzt().replace(hour=0, minute=0, second=0, microsecond=0)
    seit = mitternacht + timedelta(hours=beginn)
    bis = max(seit, mitternacht) + timedelta(hours=2)
    lauf = {"datum": seit.date().isoformat(), "minuten": 5.0, "seit": seit.isoformat()}
    zustand = {
        "gedaechtnis": {
            "absenkung_art": "sonne",
            "absenkung_von": seit.isoformat(),
            "absenkung_bis": bis.isoformat(),
            "absenkung_soll": 19.0,
        },
        "modus_lauf": {"absenkung": lauf},
    }
    freezer.move_to(mitternacht + timedelta(hours=18))
    laufzeit = _nach_dem_stillstand(hass, zustand)
    laufzeit._modus_fortschreiben(_jetzt())
    assert laufzeit.modus_lauf["absenkung"].minuten == minuten


async def _keine_prognose(_art, _quelle):
    return None


async def test_der_heizkreis_heisst_wie_in_der_geraeteliste(hass):
    """Die Steuerung kann Umlaute als Ersatzzeichen melden; das Gerät trägt den richtigen Namen."""
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.automatik.laufzeit import Laufzeit
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, entry_id="e")
    eintrag.add_to_hass(hass)
    dr.async_get(hass).async_get_or_create(
        config_entry_id="e", identifiers={(DOMAIN, HEIZKREIS)}, name=f"{ANLAGE} · Hebebühne"
    )
    beschreibung = {"device_id": HEIZKREIS, "device_name": "Hebeb�hne", "prefix": PREFIX}

    laufzeit = Laufzeit(
        hass, Coordinator(), beschreibung, {}, {}, lambda: None, "e", _keine_prognose
    )

    assert laufzeit.name == "Hebebühne"


async def test_umbenannter_raumfuehler_bleibt_in_der_automatik(hass, szenario):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.verweise import verweise_verfolgen

    sz = await szenario(zeit=None, ws=False, einrichten=False)
    verweise_verfolgen(hass)
    register = er.async_get(hass)
    fuehler = register.async_get_or_create("sensor", "test", "flur", suggested_object_id="flur")
    hass.states.async_set(fuehler.entity_id, "20.5", {"device_class": "temperature"})
    await sz.einrichten(raeume=[fuehler.entity_id])

    register.async_update_entity(fuehler.entity_id, new_entity_id="sensor.stube")
    await hass.async_block_till_done()

    assert sz.laufzeit.konfig["raeume"] == ["sensor.stube"]
    assert sz.verwaltung.konfig(HEIZKREIS)["raeume"] == ["sensor.stube"]


# --- Hausmodell ---------------------------------------------------------------
def _modell(paare: int, tage: int = 14):
    from custom_components.heatnexus.automatik import hausmodell

    return hausmodell.Modell(40.0, 0.6, 0.03, "vorlauf", tage, (0.3,) * paare, (0.5,) * paare)


async def test_hausmodell_wird_gespeichert_und_geladen(szenario):
    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    modell = _modell(1, tage=6)
    laufzeit.hausmodell = modell
    laufzeit._fehler_tag = "2026-09-26"
    zustand = laufzeit.als_dict()
    assert zustand["hausmodell"]["auskuehlzeit_h"] == 40.0
    assert zustand["hausmodell_tag"] == "2026-09-26"

    geladen = await sz.neu_starten(zustand)
    assert geladen is not laufzeit
    assert geladen.hausmodell == modell
    assert geladen._fehler_tag == "2026-09-26"

    geladen.hausmodell_neu()
    assert geladen.als_dict()["hausmodell"] is None
    assert geladen.als_dict()["hausmodell_tag"] is None


def _lernstunden(tage: int):
    """Stunden eines Hauses mit bekannten Werten, je Tag bis gestern."""
    from custom_components.heatnexus.automatik import hausmodell

    heute = _jetzt().date()
    ergebnis: dict = {}
    raum = 21.0
    for tag in range(tage):
        stunden = []
        for stunde in range(24):
            at = 10 + 6 * math.sin((stunde - 9) / 24 * 2 * math.pi)
            sonne = max(0.0, math.sin((stunde - 7) / 12 * math.pi)) if 7 < stunde < 19 else 0.0
            heizen = max(0.0, (40.0 if raum < 21.0 else 0.0) - raum)
            danach = raum - (raum - at) / 40.0 + 0.6 * sonne + 0.03 * heizen
            stunden.append(hausmodell.Stunde(raum, danach, at, sonne, heizen))
            raum = danach
        ergebnis[heute - timedelta(days=tage - tag)] = stunden
    return ergebnis


def _lerndaten_festlegen(monkeypatch, laufzeit, art: str, tage) -> None:
    async def lerndaten():
        return art, tage

    monkeypatch.setattr(laufzeit, "_lerndaten", lerndaten)


async def test_hausmodell_lernt_und_schreibt_den_fehler_paarweise_fort(szenario, monkeypatch):
    laufzeit = (await szenario()).laufzeit
    _lerndaten_festlegen(monkeypatch, laufzeit, "vorlauf", _lernstunden(7))

    await laufzeit.hausmodell_lernen()
    modell = laufzeit.hausmodell
    assert (modell.tage, modell.heiz_art) == (6, "vorlauf")
    # Ohne bisheriges Modell rechnet der erste Lauf die vergangenen Tage nach.
    nachgerechnet = len(modell.fehler)
    assert nachgerechnet >= 3
    assert len(modell.fehler_bleibt) == nachgerechnet
    assert laufzeit.lern_grund is None

    await laufzeit.hausmodell_lernen()
    assert len(laufzeit.hausmodell.fehler) == nachgerechnet
    assert len(laufzeit.hausmodell.fehler_bleibt) == nachgerechnet
    assert laufzeit.als_dict()["hausmodell"]["tage"] == 6

    # Ein Tag vor dem zuletzt gezählten wird nie nachgetragen.
    laufzeit._fehler_tag = "2999-01-01"
    await laufzeit.hausmodell_lernen()
    assert len(laufzeit.hausmodell.fehler) == nachgerechnet

    laufzeit.hausmodell_neu()
    await laufzeit.hausmodell_lernen()
    assert len(laufzeit.hausmodell.fehler) == nachgerechnet


async def test_neustart_lernt_nur_ohne_modell_vom_selben_tag(hass, szenario, monkeypatch):
    from custom_components.heatnexus.automatik.laufzeit import Laufzeit

    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    await hass.async_block_till_done()
    laeufe = []

    async def lernen(selbst):
        laeufe.append(selbst)

    monkeypatch.setattr(Laufzeit, "hausmodell_lernen", lernen)
    heute = _jetzt().date()
    for gelernt, erwartet in ((heute, 0), (heute - timedelta(days=1), 1)):
        laufzeit.hausmodell = _modell(0, tage=6)
        laufzeit._modell_gelernt = gelernt.isoformat()
        zustand = laufzeit.als_dict()
        assert zustand["hausmodell_gelernt"] == gelernt.isoformat()
        laeufe.clear()
        laufzeit = await sz.neu_starten(zustand)
        await hass.async_block_till_done()
        assert len(laeufe) == erwartet


async def test_ablage_mit_windwert_wird_weiter_gelesen_und_gleich_geschrieben(hass, hass_storage):
    from custom_components.heatnexus.automatik import hausmodell, lernablage

    schluessel = f"heatnexus.hausmodell_{HEIZKREIS}"
    zeile = [20.0, 20.1, 5.0, 0.3, 3.0, 12.0]
    roh = {"heiz_art": "vorlauf", "tage": {"2026-11-01": [zeile]}}
    hass_storage[schluessel] = {"version": 1, "key": schluessel, "data": roh}

    tage = await lernablage.laden(hass, HEIZKREIS, "vorlauf")
    assert tage == {date(2026, 11, 1): [hausmodell.Stunde(20.0, 20.1, 5.0, 0.3, 12.0)]}

    await lernablage.sichern(hass, HEIZKREIS, "vorlauf", tage)
    gesichert = hass_storage[schluessel]["data"]["tage"]["2026-11-01"]
    assert gesichert == [[20.0, 20.1, 5.0, 0.3, None, 12.0]]


async def test_ablage_haelt_tage_die_die_aufzeichnung_nicht_mehr_hat(
    hass, hass_storage, szenario, monkeypatch
):
    from custom_components.heatnexus.automatik import hausmodell

    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    await hass.async_block_till_done()
    gelernt = []
    echt = hausmodell.lernen

    def lernen(stunden, art, tage, *weiter, **benannt):
        gelernt.append(tage)
        return echt(stunden, art, tage, *weiter, **benannt)

    monkeypatch.setattr(hausmodell, "lernen", lernen)
    alle = _lernstunden(7)
    zuletzt = dict(sorted(alle.items())[-3:])
    lieferung = {"art": "vorlauf", "tage": alle}

    async def lerndaten():
        return lieferung["art"], lieferung["tage"]

    monkeypatch.setattr(laufzeit, "_lerndaten", lerndaten)
    await laufzeit.hausmodell_lernen()
    schluessel = f"heatnexus.hausmodell_{HEIZKREIS}"
    assert len(hass_storage[schluessel]["data"]["tage"]) == 7
    assert laufzeit.als_dict()["hausmodell_gelernt"] == _jetzt().date().isoformat()

    # Der älteste gelieferte Tag ist angeschnitten; die Ablage hat ihn vollständig.
    aeltester = min(zuletzt)
    zuletzt[aeltester] = zuletzt[aeltester][5:]
    lieferung["tage"] = zuletzt
    await laufzeit.hausmodell_lernen()
    assert gelernt[-1] == 6
    assert len(hass_storage[schluessel]["data"]["tage"][aeltester.isoformat()]) == 24

    # Gespeicherte Stunden einer anderen Heizart zählen nicht.
    lieferung["art"] = "pumpe"
    await laufzeit.hausmodell_lernen()
    assert gelernt[-1] == 2

    laufzeit.hausmodell_neu()
    await hass.async_block_till_done()
    assert schluessel not in hass_storage
    assert laufzeit.als_dict()["hausmodell_gelernt"] is None

    lieferung["art"] = "vorlauf"
    await laufzeit.hausmodell_lernen()
    assert schluessel in hass_storage
    await sz.verwaltung.entfernen(HEIZKREIS)
    await hass.async_block_till_done()
    assert schluessel not in hass_storage


async def test_hausmodell_nennt_den_grund_ohne_modell(szenario, monkeypatch):
    from custom_components.heatnexus.automatik import hausmodell

    sz = await szenario()
    laufzeit = sz.laufzeit
    # Raum gleich Außenluft und kein Heizen: keine Auskühlzeit passt besser als eine andere.
    unpassend = {
        tag: [hausmodell.Stunde(21.0, 21.0, 21.0, 0.0, 0.0)] * 24 for tag in _lernstunden(7)
    }

    async def ohne_daten():
        return None

    monkeypatch.setattr(laufzeit, "_lerndaten", ohne_daten)
    await laufzeit.hausmodell_lernen()
    assert laufzeit.lern_grund == "daten"
    _lerndaten_festlegen(monkeypatch, laufzeit, "vorlauf", unpassend)
    await laufzeit.hausmodell_lernen()
    assert laufzeit.lern_grund == "unpassend"
    assert (await sz.kreis())["kennwerte"]["hausmodell"] == {
        "status": "lernt",
        "grund": "unpassend",
    }


async def test_pumpe_lernt_als_pumpe_und_die_art_bleibt_im_modell(szenario, monkeypatch):
    laufzeit = (await szenario()).laufzeit
    _lerndaten_festlegen(monkeypatch, laufzeit, "pumpe", _lernstunden(7))

    await laufzeit.hausmodell_lernen()

    assert laufzeit.hausmodell.heiz_art == "pumpe"


# --- Lerndaten aus dem Verlauf --------------------------------------------------
def _verlauf_bereit(hass, monkeypatch, zustaende):
    """Ein Verlauf aus den Zuständen; der Recorder liefert, was die Abfrage verlangt."""
    from homeassistant.components import recorder
    from homeassistant.components.recorder import history

    class Instanz:
        async def async_add_executor_job(self, aufgabe):
            return aufgabe()

    def verlauf(_hass, _anfang, _ende, kennungen, **_):
        return {k: zustaende[k] for k in kennungen if k in zustaende}

    monkeypatch.setattr(recorder, "get_instance", lambda _hass: Instanz(), raising=False)
    monkeypatch.setattr(history, "get_significant_states", verlauf)
    hass.config.components.add("recorder")


def _entitaeten(hass, plattformen):
    """Die Entitäten des Heizkreises, die das Lernen sucht, im Registry angelegt."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = hass.config_entries.async_entries("heatnexus")[0]
    register = er.async_get(hass)
    return [
        register.async_get_or_create(
            plattform, DOMAIN, f"{HEIZKREIS}-{adresse}", config_entry=eintrag
        ).entity_id
        for plattform, adresse in plattformen
    ]


def _basis_zustaende(zeiten, aussen, raum_ausfall=range(0)):
    from homeassistant.core import State

    raum = []
    for i, zeit in enumerate(zeiten):
        if i in raum_ausfall:
            if i == raum_ausfall[0]:
                raum.append(State("sensor.wohnzimmer", "unavailable", {}, last_updated=zeit))
            continue
        raum.append(State("sensor.wohnzimmer", f"{20 + i % 5 / 10}", {}, last_updated=zeit))
    wetter = {"cloud_coverage": 50, "wind_speed": 3.0}
    return {
        "sensor.wohnzimmer": raum,
        aussen: [State(aussen, "5.0", {}, last_updated=zeiten[0])],
        "weather.home": [State("weather.home", "sunny", wetter, last_updated=zeiten[0])],
    }


VORLAUF = [("sensor", "0-0-0"), ("sensor", "0-2-0")]
PUMPE = [("sensor", "0-0-0"), ("binary_sensor", "1-20-0")]


async def _lernverlauf(hass, szenario, monkeypatch, plattformen, heizung, raum_ausfall=range(0)):
    """Vierzehn Tage Verlauf: Raum, Außenfühler und je Heizentität `heizung(zeiten)`.

    Zurück kommen Laufzeit und Zeiten; `zustaende` lässt sich vor dem Lesen noch ändern.
    """
    from homeassistant.core import State
    from homeassistant.util import dt as dt_util

    sz = await szenario(einrichten=False)
    aussen, *weitere = _entitaeten(hass, plattformen)
    laufzeit = await sz.einrichten()
    anfang = dt_util.start_of_local_day(_jetzt().date() - timedelta(days=14))
    zeiten = [anfang + timedelta(hours=i) for i in range(14 * 24 + 1)]
    zustaende = _basis_zustaende(zeiten, aussen, raum_ausfall)
    for kennung, werte in zip(weitere, heizung, strict=True):
        if werte:
            zustaende[kennung] = [State(kennung, w, {}, last_updated=zeiten[i]) for i, w in werte]
    _verlauf_bereit(hass, monkeypatch, zustaende)
    return laufzeit, zeiten, zustaende


async def test_lerndaten_kommen_stundenweise_aus_dem_verlauf(hass, szenario, monkeypatch):
    laufzeit, _, _ = await _lernverlauf(hass, szenario, monkeypatch, VORLAUF, [[(0, "40.0")]])

    art, je_tag, _ = await laufzeit._lerndaten()

    assert art == "vorlauf"
    assert len(je_tag) == 14
    tage = sorted(je_tag)
    assert all(len(je_tag[tag]) == 24 for tag in tage)
    erste = je_tag[tage[0]]
    assert erste[0].raum_danach == erste[1].raum
    assert erste[23].raum_danach == je_tag[tage[1]][0].raum
    assert erste[3].heizen == pytest.approx(40.0 - erste[3].raum)
    assert (erste[3].at, erste[3].sonne) == (5.0, 0.0)
    assert erste[12].sonne > 0.0


async def test_angeschnittener_tag_bleibt_mit_seinen_stunden(hass, szenario, monkeypatch):
    from homeassistant.core import State

    laufzeit, zeiten, zustaende = await _lernverlauf(
        hass, szenario, monkeypatch, VORLAUF, [[(0, "40.0")]]
    )
    # Die Aufzeichnung des Raums beginnt erst 04:12; davor hat sie der Recorder gelöscht.
    zustaende["sensor.wohnzimmer"] = [
        State("sensor.wohnzimmer", "20.0", {}, last_updated=zeiten[4] + timedelta(minutes=12)),
        *zustaende["sensor.wohnzimmer"][5:],
    ]

    _, je_tag, _ = await laufzeit._lerndaten()

    assert len(je_tag) == 14
    assert 0 < len(je_tag[zeiten[0].date()]) < 24


async def test_ausfall_wird_nicht_mit_dem_letzten_wert_ueberbrueckt(hass, szenario, monkeypatch):
    # Die Stunden 100 bis 130 haben keinen Raumwert: Tag 5 ab 04:00 bis Tag 6 um 10:00.
    laufzeit, _, _ = await _lernverlauf(
        hass, szenario, monkeypatch, VORLAUF, [[(0, "40.0")]], range(100, 131)
    )

    _, je_tag, _ = await laufzeit._lerndaten()

    tage = sorted(je_tag)
    assert sum(len(je_tag[tag]) for tag in tage) == 336 - 31
    vor_der_luecke = je_tag[tage[4]]
    assert len(vor_der_luecke) == 4
    assert vor_der_luecke[-1].raum_danach is None
    nach_der_luecke = je_tag[tage[5]]
    assert len(nach_der_luecke) == 13
    assert nach_der_luecke[0].raum == pytest.approx(20.1)


@pytest.mark.parametrize(
    ("plattformen", "vorlauf"),
    [(PUMPE, []), ([*VORLAUF, PUMPE[1]], [[]])],
    ids=["pumpe", "vorlauf_ohne_verlauf"],
)
async def test_pumpe_liefert_die_heizart_aus_dem_verlauf(
    hass, szenario, monkeypatch, plattformen, vorlauf
):
    pumpe = [(0, "on"), (10, "off")]
    laufzeit, _, _ = await _lernverlauf(hass, szenario, monkeypatch, plattformen, [*vorlauf, pumpe])

    art, je_tag, _ = await laufzeit._lerndaten()

    assert art == "pumpe"
    erster = je_tag[sorted(je_tag)[0]]
    assert (erster[3].heizen, erster[12].heizen) == (1.0, 0.0)


async def _ofenverlauf(hass, szenario, monkeypatch, bauart: str, ofen):
    """Vierzehn Tage Verlauf mit einer Fremdwärme `bauart`, die nach `ofen` schaltet."""
    from homeassistant.core import State
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus import waermequelle

    sz = await szenario(einrichten=False)
    aussen, vorlauf = _entitaeten(hass, VORLAUF)
    quelle = _quelle(hass, "off")
    monkeypatch.setattr(waermequelle, "bauart", lambda _hass, k: bauart if k == quelle else None)
    laufzeit = await sz.einrichten(vorrang=[quelle])
    anfang = dt_util.start_of_local_day(_jetzt().date() - timedelta(days=14))
    zeiten = [anfang + timedelta(hours=i) for i in range(14 * 24 + 1)]
    zustaende = _basis_zustaende(zeiten, aussen)
    zustaende[vorlauf] = [State(vorlauf, "40.0", {}, last_updated=zeiten[0])]
    zustaende[quelle] = [State(quelle, z, {}, last_updated=zeiten[i]) for i, z in ofen]
    _verlauf_bereit(hass, monkeypatch, zustaende)
    return laufzeit, zeiten


@pytest.mark.parametrize(("bauart", "stunden"), [("ofen", 336 - 3), ("solar", 336)])
async def test_stunden_mit_liefernder_fremdwaerme_im_raum_lernt_es_nicht(
    hass, szenario, monkeypatch, bauart, stunden
):
    """Ein Ofen wärmt den Raum am Vorlauf vorbei; eine Quelle am Puffer zeigt der Vorlauf."""
    # Der Ofen liefert in den Stunden 50 bis 52.
    ofen = ((0, "off"), (50, "on"), (53, "off"))
    laufzeit, _ = await _ofenverlauf(hass, szenario, monkeypatch, bauart, ofen)

    _, je_tag, _ = await laufzeit._lerndaten()

    assert sum(len(s) for s in je_tag.values()) == stunden


async def test_an_tagen_mit_ofen_gilt_die_aufzeichnung_vor_der_ablage(hass, szenario, monkeypatch):
    """Die Ablage kennt die Ofenstunden ungefiltert; mehr Stunden gewinnen an diesen Tagen nicht."""
    from custom_components.heatnexus.automatik import hausmodell, lernablage

    # Stunden 50 bis 52 und der ganze dritte Tag (72 bis 95) mit Ofen.
    ofen = ((0, "off"), (50, "on"), (53, "off"), (72, "on"), (96, "off"))
    laufzeit, zeiten = await _ofenverlauf(hass, szenario, monkeypatch, "ofen", ofen)
    stunde = hausmodell.Stunde(20.0, 20.1, 5.0, 0.0, 20.0)
    teils, ganz, ohne = zeiten[48].date(), zeiten[72].date(), zeiten[24].date()
    abgelegt = {tag: [stunde] * 24 for tag in (teils, ganz, ohne)}
    await lernablage.sichern(hass, HEIZKREIS, "vorlauf", abgelegt)

    tage = await laufzeit._mit_ablage(*await laufzeit._lerndaten())

    assert len(tage[teils]) == 21
    assert tage[teils][0] != stunde
    assert ganz not in tage
    assert len(tage[ohne]) == 24
    assert ganz not in await lernablage.laden(hass, HEIZKREIS, "vorlauf")


# --- Vorhersage mit Hausmodell ----------------------------------------------------
def _stundenprognose(at: float) -> list[dict]:
    """Heute jede Stunde dieselbe AT, sonnig wie die Prognose der Attrappe."""
    heute = _jetzt().replace(minute=0, second=0, microsecond=0)
    return [
        {
            "datetime": heute.replace(hour=h).isoformat(),
            "temperature": at,
            "cloud_coverage": 10,
            "wind_speed": 3.0,
        }
        for h in range(24)
    ]


async def _mit_modell(szenario, paare: int, **kwargs) -> Szenario:
    """Raum 21,4 °C, Sollwert 21 °C, sonnig bei 10 °C; Horizont 22:00 ohne Zeitprogramm."""
    sz = await szenario(**kwargs)
    sz.laufzeit.hausmodell = _modell(paare)
    sz.laufzeit.stunden = _stundenprognose(10.0)
    await sz.takte()
    return sz


async def test_freigegebenes_hausmodell_waehlt_die_heizpause(szenario):
    laufzeit = (await _mit_modell(szenario, 14, ws=False)).laufzeit
    assert laufzeit.lage.modell_freigegeben is True
    v = laufzeit.lage.vorhersage
    # Ohne Heizen bleibt der Raum bis 21:00 über 21,0 − 0,2 + 0,3 K Modellfehler.
    assert (v.stufe, v.ziel_min, f"{v.bis:%H:%M}") == ("pause", 21.1, "22:00")
    assert round(v.tiefst, 1) == 21.4
    g = laufzeit.gedaechtnis
    assert (g.absenkung_art, g.absenkung_anlass, g.absenkung_soll) == ("pause", "modell", 10.5)
    assert laufzeit.zustand.value == "heizpause"


async def test_ohne_freigabe_wird_die_vorhersage_nur_beobachtet(szenario):
    laufzeit = (await _mit_modell(szenario, 13, ws=False)).laufzeit
    assert laufzeit.lage.vorhersage is None
    assert laufzeit.lage.modell_freigegeben is False
    assert laufzeit._vorhersage_zuletzt is not None
    assert laufzeit._vorhersage_zuletzt.stufe == "pause"
    assert laufzeit.gedaechtnis.absenkung_anlass != "modell"


@pytest.mark.parametrize(("raum", "zurueck"), [("21.2", False), ("20.9", True)])
async def test_raum_unter_der_kurve_beendet_die_heizpause_des_modells(
    hass, szenario, freezer, raum, zurueck
):
    """Die Kurve vom Beginn der Pause erwartet um 10:00 21,55 °C; 0,6 K darunter ist zu kalt."""
    from homeassistant.util import dt as dt_util

    laufzeit = (await _mit_modell(szenario, 14, ws=False)).laufzeit
    freezer.move_to(dt_util.parse_datetime(MORGEN) + timedelta(hours=2, minutes=30))
    hass.states.async_set("sensor.wohnzimmer", raum, {"device_class": "temperature"})
    await laufzeit.auswerten()
    assert (laufzeit.gedaechtnis.absenkung_art is None) is zurueck


async def test_kennwerte_zeigen_das_freigegebene_hausmodell(szenario):
    sz = await _mit_modell(szenario, 14)
    laufzeit = sz.laufzeit
    laufzeit.hausmodell = replace(laufzeit.hausmodell, tage=6)

    kreis = await sz.kreis()

    assert kreis["kennwerte"]["hausmodell"] == {
        "auskuehlzeit_h": 40.0,
        "sonne_k_h": 0.6,
        "heizwirkung": 0.03,
        "fehler": 0.3,
        "fehler_bleibt": 0.5,
        "vergleiche": 14,
        "tage": 6,
        "status": "aktiv",
    }
    kurve = laufzeit._vorhersage_zuletzt.kurve
    assert len(kreis["tag"]["vorhersage"]) == len(kurve) > 0
    assert kreis["tag"]["vorhersage"][0] == [9.0, kurve[0][1]]


async def test_ohne_freigabe_ist_das_hausmodell_beobachtet(szenario):
    kreis = await (await _mit_modell(szenario, 3)).kreis()

    modell = kreis["kennwerte"]["hausmodell"]
    assert (modell["status"], modell["vergleiche"]) == ("beobachtet", 3)
    assert (modell["fehler"], modell["fehler_bleibt"]) == (0.3, 0.5)
    assert kreis["tag"]["vorhersage"]


async def test_neu_lernen_verwirft_das_hausmodell(szenario):
    sz = await _mit_modell(szenario, 14)
    laufzeit = sz.laufzeit
    assert laufzeit.hausmodell is not None

    antwort = await sz.senden(type="heatnexus/automatik/hausmodell_neu", heizkreis=HEIZKREIS)

    assert antwort["success"], antwort
    assert laufzeit.hausmodell is None
    assert laufzeit._vorhersage_zuletzt is None
    assert (await sz.kreis())["kennwerte"]["hausmodell"]["status"] == "lernt"


async def test_diagnose_enthaelt_hausmodell_und_vorhersage(hass, szenario):
    from custom_components.heatnexus import diagnostics

    sz = await _mit_modell(szenario, 14, ws=False)

    (auszug,) = diagnostics.automatik_auszug(hass, sz.eintrag)["heizkreise"]

    assert auszug["hausmodell"]["auskuehlzeit_h"] == 40.0
    assert auszug["hausmodell"]["fehler_bleibt"] == [0.5] * 14
    assert not any(schluessel.startswith("wind") for schluessel in auszug["hausmodell"])
    v = sz.laufzeit._vorhersage_zuletzt
    assert auszug["vorhersage"] == {
        "stufe": "pause",
        "bis": v.bis.isoformat(),
        "tiefst": v.tiefst,
        "ziel_min": v.ziel_min,
        "fehler": v.fehler,
    }
    json.dumps(auszug)


async def test_vorschau_folgt_dem_freigegebenen_modell(hass, szenario):
    """Mit freigegebenem Modell beginnt die alte Regel keine Heizpause und keinen Sonnentag mehr."""
    einheit = {"unit_of_measurement": "kWh", "device_class": "energy"}
    for tag in ("today", "tomorrow", "day_3"):
        hass.states.async_set(f"sensor.energy_production_{tag}", "20.0", einheit)
    sz = await szenario(pv="sensor.energy_production_today", direkt=True)
    heute = _jetzt().date()
    sz.laufzeit.pv_tage = {(heute - timedelta(days=t)).isoformat(): 20.0 for t in range(1, 8)}
    ohne = [t["zustand"] for t in (await sz.kreis())["vorschau"]]
    assert ohne == ["sonnentag", "sonnentag"]

    sz.laufzeit.hausmodell = _modell(14)

    mit = [t["zustand"] for t in (await sz.kreis())["vorschau"]]
    assert mit == ["programm", "programm"]


# --- Wettervorhersage -------------------------------------------------------
def _vorhersage_dienst(hass, antwort) -> None:
    from homeassistant.core import SupportsResponse

    hass.services.async_register(
        "weather", "get_forecasts", antwort, supports_response=SupportsResponse.ONLY
    )


def _ohne_vorhersage(hass):
    """`get_forecasts` lehnt jede Anfrage ab, wie eine Entität ohne Vorhersage."""
    from homeassistant.exceptions import ServiceValidationError

    aufrufe = []

    async def ablehnen(call):
        aufrufe.append(call.data["type"])
        raise ServiceValidationError("Weather entity does not support forecast")

    _vorhersage_dienst(hass, ablehnen)
    return aufrufe


FEHLER_BEIDE = [("weather.home", "daily"), ("weather.home", "hourly")]


async def test_fehlende_vorhersage_haelt_die_regel_an_und_warnt_einmal(hass, szenario, caplog):
    _ohne_vorhersage(hass)
    caplog.set_level(logging.DEBUG, logger="custom_components.heatnexus")

    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    await laufzeit._prognose_holen()
    await laufzeit.auswerten()

    assert laufzeit.zustand.value == "keine_daten"
    lage = laufzeit.lage
    assert (lage.prognose_ok, lage.raum, lage.at, lage.soll) == (False, 21.4, 12.0, 21.0)
    assert sorted(sz.verwaltung.prognose_fehler) == FEHLER_BEIDE
    warnungen = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnungen) == 2
    assert all("weather.home" in r.getMessage() for r in warnungen)


async def test_fehlt_die_vorhersage_drei_stunden_erscheint_eine_reparaturmeldung(
    hass, szenario, freezer
):
    from homeassistant.helpers import issue_registry as ir

    _ohne_vorhersage(hass)
    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit

    freezer.tick(timedelta(hours=2, minutes=59))
    await laufzeit._prognose_holen()
    assert _issue(hass, "automatik_prognose") is None

    freezer.tick(timedelta(minutes=1))
    await laufzeit._prognose_holen()
    meldung = _issue(hass, "automatik_prognose")
    assert meldung is not None
    assert meldung.severity == ir.IssueSeverity.WARNING
    assert meldung.translation_placeholders["wetter"] == "weather.home"

    await sz.verwaltung.entfernen(HEIZKREIS)
    assert _issue(hass, "automatik_prognose") is None


async def test_reparaturmeldung_verschwindet_wenn_die_vorhersage_wieder_kommt(
    hass, szenario, freezer
):
    _ohne_vorhersage(hass)
    sz = await szenario(ws=False)
    freezer.tick(timedelta(hours=3))
    await sz.laufzeit._prognose_holen()
    assert _issue(hass, "automatik_prognose") is not None

    async def liefern(call):
        return {"weather.home": {"forecast": [{"datetime": _jetzt().isoformat()}]}}

    _vorhersage_dienst(hass, liefern)
    await sz.laufzeit._prognose_holen()

    assert _issue(hass, "automatik_prognose") is None
    assert sz.verwaltung.prognose_fehler == {}


async def _neu_gestartet(hass, verwaltung, laufzeit):
    """Eine zweite Verwaltung liest die Ablage; die Laufzeit beginnt ohne Vorhersage."""
    from custom_components.heatnexus.automatik.verwaltung import Verwaltung

    await verwaltung._prognose_store.async_save(verwaltung._prognosen_abzug())
    neu = Verwaltung(hass)
    await neu.laden()
    laufzeit._prognose_quelle = neu.prognose
    laufzeit._prognose_gesichert = neu.prognose_gesichert
    laufzeit.stunden = []
    laufzeit._prognose_zeit = None
    return neu


@pytest.mark.parametrize(("stunden", "frisch"), [(2, True), (7, False)])
async def test_eine_gesicherte_vorhersage_uebersteht_einen_neustart_und_altert(
    hass, szenario, freezer, stunden, frisch
):
    """Ohne Wetterdienst gilt nach dem Neustart die gesicherte Vorhersage, bis sie veraltet."""
    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    await laufzeit._prognose_holen()
    stand = _jetzt()
    _ohne_vorhersage(hass)

    freezer.tick(timedelta(hours=stunden))
    neu = await _neu_gestartet(hass, sz.verwaltung, laufzeit)
    await laufzeit._anlaufen()

    assert laufzeit.prognose_frisch is frisch
    assert (laufzeit.zustand.value == "keine_daten") is not frisch
    if frisch:
        assert laufzeit.stunden
        assert laufzeit._prognose_zeit == stand
        assert sorted(neu.prognose_fehler) == FEHLER_BEIDE


async def test_eine_neue_vorhersage_ersetzt_die_gesicherte(hass, szenario, freezer):
    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    await laufzeit._prognose_holen()

    freezer.tick(timedelta(hours=2))
    await _neu_gestartet(hass, sz.verwaltung, laufzeit)
    await laufzeit._anlaufen()

    assert laufzeit._prognose_zeit == _jetzt()


async def test_zweimal_taeglich_ersetzt_die_tagesvorhersage(hass, szenario):
    hass.states.async_set("weather.home", "sunny", {"supported_features": 4})
    aufrufe = []

    async def halbtage(call):
        aufrufe.append(call.data["type"])
        mittag = _jetzt().replace(hour=12, minute=0)
        eintraege = [
            {"datetime": mittag.isoformat(), "temperature": 16, "templow": 9},
            {"datetime": (mittag + timedelta(hours=10)).isoformat(), "temperature": 7},
        ]
        return {"weather.home": {"forecast": eintraege}}

    _vorhersage_dienst(hass, halbtage)
    laufzeit = (await szenario(ws=False)).laufzeit
    await laufzeit._prognose_holen()

    assert set(aufrufe) == {"twice_daily"}
    assert laufzeit.prognose_frisch
    assert laufzeit.tagesmittel(_jetzt().date()) == pytest.approx(11.5, abs=3.0)
    assert laufzeit._tage[0][1:] == (16, 7)


async def test_diagnose_nennt_die_wetter_entitaet_und_ihre_fehler(hass, szenario):
    from custom_components.heatnexus import diagnostics

    hass.states.async_set("weather.home", "sunny", {"supported_features": 3})
    _ohne_vorhersage(hass)
    sz = await szenario(ws=False)
    await sz.laufzeit._prognose_holen()

    (auszug,) = diagnostics.automatik_auszug(hass, sz.eintrag)["heizkreise"]

    wetter = auszug["wetter"]
    assert (wetter["entitaet"], wetter["zustand"], wetter["arten"]) == (
        "weather.home",
        "sunny",
        ["daily", "hourly"],
    )
    assert [f["art"] for f in wetter["fehler"]] == ["daily", "hourly"]
    assert "does not support" in wetter["fehler"][0]["text"]
    json.dumps(auszug)


async def test_ausgeschaltete_automatik_meldet_keine_fehlende_vorhersage(hass, szenario, freezer):
    _ohne_vorhersage(hass)
    laufzeit = (await szenario(ws=False)).laufzeit
    laufzeit.konfig["aktiv"] = False

    freezer.tick(timedelta(hours=4))
    await laufzeit._prognose_holen()

    assert _issue(hass, "automatik_prognose") is None


async def test_entitaet_ohne_vorhersageart_wird_trotzdem_gefragt(hass, szenario, caplog):
    hass.states.async_set("weather.home", "sunny", {"supported_features": 0})
    aufrufe = _ohne_vorhersage(hass)
    caplog.set_level(logging.WARNING, logger="custom_components.heatnexus")

    sz = await szenario(ws=False)

    assert set(aufrufe) == {"hourly", "daily"}
    assert sorted(sz.verwaltung.prognose_fehler) == FEHLER_BEIDE
    assert any("weather.home" in r.getMessage() for r in caplog.records)


async def test_ohne_vorhersage_fragt_die_automatik_bald_wieder(hass, szenario, freezer):
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    aufrufe = _ohne_vorhersage(hass)
    laufzeit = (await szenario(ws=False)).laufzeit
    await hass.async_block_till_done()
    anfangs = len(aufrufe)

    async def weiter():
        freezer.tick(timedelta(seconds=121))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    for _ in range(3):
        await weiter()
    assert len(aufrufe) >= anfangs + 6

    async def liefern(call):
        return {"weather.home": {"forecast": [{"datetime": "2026-01-01T00:00:00+00:00"}]}}

    _vorhersage_dienst(hass, liefern)
    await weiter()

    assert laufzeit.prognose_frisch is True
    assert laufzeit._prognose_versuch is None


async def test_angehaltene_automatik_fragt_die_prognose_nicht_weiter(hass, szenario):
    """Der Abruf kann erst nach dem Anhalten scheitern; danach wiederholt ihn niemand."""
    _ohne_vorhersage(hass)
    laufzeit = (await szenario(ws=False)).laufzeit
    await hass.async_block_till_done()
    laufzeit.stoppen()

    await laufzeit._prognose_takt(_jetzt())

    assert laufzeit._prognose_versuch is None


async def test_leere_vorhersage_beim_start_holt_der_zweite_versuch_nach(hass, szenario, freezer):
    """Template-Wetter liefert vor dem Start von Home Assistant `[]`; das gilt nicht als Vorhersage."""
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    async def leer(call):
        return {"weather.home": {"forecast": []}}

    _vorhersage_dienst(hass, leer)
    laufzeit = (await szenario(ws=False)).laufzeit
    await hass.async_block_till_done()
    heute = _jetzt().date()
    assert laufzeit.tagesmittel(heute) is None
    assert laufzeit._prognose_versuch is not None

    async def liefern(call):
        eintraege = [{"datetime": _jetzt().isoformat(), "temperature": 14, "templow": 6}]
        return {"weather.home": {"forecast": eintraege}}

    _vorhersage_dienst(hass, liefern)
    freezer.tick(timedelta(seconds=121))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert laufzeit.tagesmittel(heute) is not None
    assert laufzeit._prognose_versuch is None


async def test_eine_leere_gesicherte_vorhersage_gilt_nicht_als_treffer(hass, szenario):
    sz = await szenario(ws=False)
    sz.verwaltung._prognosen[("weather.home", "daily")] = (_jetzt(), [])

    daten = await sz.verwaltung.prognose("weather.home", "daily")

    assert daten


# --- Eigene Werte -------------------------------------------------------------
async def test_alle_eigenen_werte_lassen_sich_zugleich_speichern(szenario):
    """Weicht jedes Feld unter „Erweitert“ vom Profil ab, nimmt das Speichern trotzdem alle an."""
    from custom_components.heatnexus.automatik.konfig import EIGENE_FELDER

    sz = await szenario(zeit=None)
    eigene = {
        "grenze_versatz": 0,
        "hysterese": 1,
        "tau_h": 5,
        "mindestdauer_h": 12,
        "beginn_art": "aufgang",
        "beginn_uhrzeit": "07:00",
        "beginn_laeufe": 2,
        "ende_laeufe": 4,
        "halten_min": 30,
        "absenkung_k": 1,
        "rueckkehr_k": 0.5,
        "sonne_frost_at": 0,
        "sonne_voll_at": 10,
        "raum_fehlt_min": 15,
        "spielraum_k": 0.2,
        "sonnenquote": 55,
        "sonnentag": True,
        "stark": True,
        "stark_k": 1,
        "ruhe_h": 2,
        "budget": 4,
        "fenster_k_je_h": 3,
        "anpassen": True,
        "melden": True,
        "lernfenster": 14,
    }
    assert set(eigene) == EIGENE_FELDER

    antwort = await sz.einstellen(eigene=eigene)

    assert antwort["success"], antwort


async def test_eigene_werte_ueberstehen_den_wechsel_von_ausrichtung_und_profil(szenario):
    sz = await szenario(zeit=None, ws=False)
    await sz.verwaltung.einstellen(HEIZKREIS, {"eigene": {"stark": True}})

    for aenderung in ({"ausrichtung": "eco"}, {"ausrichtung": "ausgewogen"}, {"profil": "traege"}):
        await sz.verwaltung.einstellen(HEIZKREIS, aenderung)
        assert sz.laufzeit.konfig["eigene"] == {"stark": True}
    assert sz.laufzeit.werte.stark is True


async def test_das_laden_behaelt_eigene_werte_gleich_der_vorgabe(hass, szenario):
    from custom_components.heatnexus.automatik.verwaltung import Verwaltung

    sz = await szenario(zeit=None, ws=False)
    await sz.verwaltung.einstellen(HEIZKREIS, {"eigene": {"stark": True}})
    await sz.verwaltung.einstellen(HEIZKREIS, {"ausrichtung": "eco"})
    await sz.verwaltung._store.async_save(sz.verwaltung._daten)

    neu = Verwaltung(hass)
    await neu.laden()

    assert neu._daten["heizkreise"][HEIZKREIS]["konfig"]["eigene"] == {"stark": True}


class _OhneAntwort(Exception):
    translation_key = "schreiben_ohne_antwort"


async def test_nicht_geschriebener_eingriff_gilt_nur_als_geplant(hass, szenario, freezer):
    """Der Zustand der Entität bleibt; Panel und Attribute sagen, dass er nicht an der Steuerung steht."""
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN

    hass.config.language = "de"
    sz = await szenario(modus="schalten")
    entitaet = KLASSEN["zustand"](sz.verwaltung, HEIZKREIS)
    entitaet.hass = hass
    echt = sz.laufzeit.steller._schreiben

    async def schreiben(_oid, _wert):
        raise _OhneAntwort("keine Antwort")

    sz.laufzeit.steller._schreiben = schreiben
    await sz.takte()
    kreis = await sz.kreis()
    attribute = entitaet.extra_state_attributes
    assert kreis["zustand"] == entitaet.native_value == "sonnentag"
    assert kreis["nicht_geschrieben"]["grund"] == "ohne_antwort"
    assert datetime.fromisoformat(kreis["nicht_geschrieben"]["ab"]) > _jetzt()
    assert kreis["begruendung"].startswith("Geplant: ")
    assert attribute["begruendung"].startswith("Geplant: ")
    assert attribute["kurz"] == "Nicht geschrieben"
    assert attribute["nicht_geschrieben"] == "ohne_antwort"

    sz.laufzeit.steller._schreiben = echt
    freezer.tick(timedelta(minutes=6))
    await sz.takte()
    kreis = await sz.kreis()
    assert (kreis["zustand"], kreis["nicht_geschrieben"]) == ("sonnentag", None)
    assert not kreis["begruendung"].startswith("Geplant: ")


async def _keine_antwort(_oid, _wert):
    raise _OhneAntwort("keine Antwort")


def _attribute(hass, sz) -> dict:
    from custom_components.heatnexus.automatik.entitaeten import KLASSEN

    entitaet = KLASSEN["zustand"](sz.verwaltung, HEIZKREIS)
    entitaet.hass = hass
    return entitaet.extra_state_attributes


async def _ohne_antwort_geplant(hass, szenario, **konfig) -> Szenario:
    """Der Sonnentag ist entschieden, die Steuerung hat auf das Schreiben nicht geantwortet."""
    hass.config.language = "de"
    sz = await szenario(modus="schalten", **konfig)
    sz.laufzeit.steller._schreiben = _keine_antwort
    await sz.takte()
    assert sz.laufzeit.steller.hindernis.grund == "ohne_antwort"
    return sz


async def test_nicht_geschriebenes_bleibt_stehen_waehrend_die_regel_neu_zaehlt(
    hass, szenario, freezer
):
    """Der nächste Takt zählt erst wieder; Grund und nächster Versuch bleiben bis dahin sichtbar."""
    sz = await _ohne_antwort_geplant(hass, szenario)
    for _ in range(2 * sz.laufzeit.werte.beginn_laeufe):
        freezer.tick(timedelta(minutes=5))
        await sz.takte(1)
        kreis = await sz.kreis()
        assert kreis["nicht_geschrieben"]["grund"] == "ohne_antwort"
        assert datetime.fromisoformat(kreis["nicht_geschrieben"]["ab"]) > _jetzt()
        assert kreis["begruendung"].startswith("Geplant: Sonnenquote ")
        assert "Prüfungen)" not in kreis["begruendung"]


async def test_will_die_regel_den_eingriff_nicht_mehr_verschwindet_der_grund(
    hass, szenario, freezer
):
    """Solange nur gezählt wird, bleibt er stehen; das offene Fenster geht der Regel vor."""
    kontakt = "binary_sensor.fenster"
    hass.states.async_set(kontakt, "off")
    sz = await _ohne_antwort_geplant(hass, szenario, fenster=[kontakt])
    freezer.tick(timedelta(minutes=5))
    await sz.takte(1)
    assert (await sz.kreis())["nicht_geschrieben"] is not None

    hass.states.async_set(kontakt, "on")
    freezer.tick(timedelta(minutes=5))
    await sz.takte(1)

    kreis = await sz.kreis()
    assert (kreis["zustand"], kreis["nicht_geschrieben"]) == ("fenster", None)
    assert not kreis["begruendung"].startswith("Geplant: ")


@pytest.mark.parametrize("alt", [False, True], ids=["neues_format", "altes_format"])
async def test_nach_dem_neustart_bleibt_nicht_geschriebenes_geplant(hass, szenario, alt):
    """Schweigt die Steuerung weiter, läuft die Regel nicht; der geladene Stand muss es selbst sagen."""
    sz = await _ohne_antwort_geplant(hass, szenario)
    zustand = json.loads(json.dumps(sz.laufzeit.als_dict()))
    if alt:
        zustand.pop("vorhaben", None)

    sz.coordinator.erste_antwort.clear()
    laufzeit = await sz.neu_starten(zustand)

    assert laufzeit.zustand.value == "sonnentag"
    kreis = await sz.kreis()
    assert (kreis["nicht_geschrieben"] is None) is alt
    assert kreis["begruendung"].startswith("Geplant: ") is not alt


@pytest.mark.parametrize(
    "roh",
    [None, "x", {}, {"grund": "neu"}, {"grund": "budget", "text": 1, "zustand": "x", "arten": []}],
)
def test_unlesbares_vorhaben_im_store_ergibt_keines(roh):
    from custom_components.heatnexus.automatik.vorhaben import aus_dict

    assert aus_dict(roh) is None


async def test_beim_ausfall_wartet_der_kurztext_auf_die_steuerung(hass, szenario):
    """Der Zustandswert bleibt; Beginn und Ende des Ausfalls melden sich sofort."""
    from homeassistant.helpers.dispatcher import async_dispatcher_connect

    from custom_components.heatnexus.automatik.laufzeit import SIGNAL_AKTUALISIERT

    hass.config.language = "de"
    sz = await szenario(modus="schalten", takte=True)
    gemeldet = []
    ab = async_dispatcher_connect(
        hass, SIGNAL_AKTUALISIERT.format(HEIZKREIS), lambda: gemeldet.append(1)
    )
    kurz = _attribute(hass, sz)["kurz"]
    for antwortet, erwartet in ((False, "Wartet auf die Steuerung"), (True, kurz)):
        sz.coordinator.last_update_success = antwortet
        gemeldet.clear()
        sz.laufzeit._merken()
        sz.laufzeit._merken()
        await hass.async_block_till_done()
        assert gemeldet == [1]
        assert _attribute(hass, sz)["kurz"] == erwartet
        assert sz.laufzeit.zustand.value == "sonnentag"
    ab()


async def test_laeuft_noch_ein_eigener_eingriff_nennt_ihn_die_anzeige(hass, szenario, freezer):
    """Der Wechsel zum Sonnentag scheiterte; an der Steuerung läuft weiter die Heizpause."""
    from homeassistant.util import dt as dt_util

    hass.config.language = "de"
    sz = await _wechsel_ohne_antwort(szenario, freezer)

    attribute = _attribute(hass, sz)
    bis = dt_util.as_local(sz.laufzeit.gedaechtnis.absenkung_bis)
    satz = f"An der Steuerung gilt weiter: Heizpause, 18,0 °C bis {bis:%H:%M}. Geplant: "
    assert attribute["begruendung"].startswith(satz)
    assert (attribute["nicht_geschrieben"], attribute["gilt"]) == ("ohne_antwort", "heizpause")
    assert attribute["kurz"] == "Heizpause · 18,0 °C"

    hass.config.language = "en"
    text = _attribute(hass, sz)["begruendung"]
    assert text.startswith("Still active at the controller: heating pause, 18.0 °C until ")
    assert " Planned: " in text
    assert not any(wort in text for wort in ("Steuerung", "Geplant", "Sonne"))


async def test_scheitert_das_ende_der_eigenen_vorgabe_bleibt_es_sichtbar(hass, szenario, freezer):
    """Nach dem Handeingriff läuft die eigene Vorgabe weiter, solange die Steuerung nicht antwortet."""
    hass.config.language = "de"
    sz = await _pause_dann_kalt(szenario, freezer)
    vorgabe = {"/3/50/0": "2", "/2/10/0": "340", "/1/1/0": "18.0", "/2/9/0": "4"}
    sz.oids.update({f"{PREFIX}{oid}": wert for oid, wert in vorgabe.items()})
    echt = sz.laufzeit.steller._schreiben
    sz.laufzeit.steller._schreiben = _keine_antwort
    sz.laufzeit._merken()
    await sz.laufzeit.auswerten()
    # Der zweite Lauf fällt in die Sperre und schreibt nicht; sichtbar bleibt es trotzdem.
    for _ in range(2):
        attribute = _attribute(hass, sz)
        assert (attribute["nicht_geschrieben"], attribute["gilt"]) == ("ohne_antwort", "pausiert")
        assert attribute["kurz"].startswith("Pausiert bis ")
        text = attribute["begruendung"]
        assert text.startswith("Handeingriff – pausiert bis ")
        assert "An der Steuerung gilt weiter: Heizpause, " in text
        assert text.endswith("Geplant: Eigene Vorgabe beenden.")
        freezer.tick(timedelta(minutes=5))
        await sz.takte(1)

    sz.laufzeit.steller._schreiben = echt
    freezer.tick(timedelta(minutes=15))
    sz.oids[f"{PREFIX}/2/10/0"] = "315"
    await sz.takte(1)
    assert sz.geschrieben == [ENDE]
    attribute = _attribute(hass, sz)
    assert attribute["nicht_geschrieben"] is None
    assert "Geplant" not in attribute["begruendung"]


async def test_eigene_namen_bleiben_in_jeder_sprache_stehen(hass, szenario):
    """„Heizung“ steht auch im Wörterbuch; als Name eines Kontakts wird es nicht übersetzt."""
    hass.config.language = "en"
    hass.states.async_set("binary_sensor.fenster", "on", {"friendly_name": "Heizung"})
    sz = await szenario(fenster=["binary_sensor.fenster"], modus="schalten", takte=True)
    kreis = await sz.kreis()
    assert kreis["begruendung"].startswith("Window open: Heizung, since ")


async def test_offener_kontakt_steht_mit_namen_in_der_begruendung(hass, szenario):
    hass.config.language = "de"
    hass.states.async_set("binary_sensor.fenster", "on", {"friendly_name": "Küche"})
    sz = await szenario(fenster=["binary_sensor.fenster"], modus="schalten", takte=True)
    kreis = await sz.kreis()
    assert kreis["zustand"] == "fenster"
    assert kreis["begruendung"].startswith("Fenster offen: Küche, seit ")


async def _wechsel_ohne_antwort(szenario, freezer) -> Szenario:
    """Die Pause geht in den Sonnentag über; `2/10` Dauer kommt an, die Antwort fehlt."""
    sz = await _pause_dann_kalt(szenario, freezer)
    steller = sz.laufzeit.steller
    echt = steller._schreiben

    async def schreiben(oid, wert):
        await echt(oid, wert)
        if oid.endswith("/2/10/0"):
            raise _OhneAntwort("keine Antwort")

    steller._schreiben = schreiben
    await sz.takte()
    assert [wert for _, wert in sz.geschrieben] == ["19.5", "400", "18.0"]
    steller._schreiben = echt
    sz.geschrieben.clear()
    freezer.tick(timedelta(minutes=5))
    return sz


@pytest.mark.parametrize(
    ("rest", "raumsoll", "hand"),
    [("395", "18.0", False), ("120", "22.5", True), ("395", "22.5", True), ("0", "21.0", True)],
)
async def test_angenommen_ohne_antwort_ist_kein_handeingriff(
    szenario, freezer, rest, raumsoll, hand
):
    sz = await _wechsel_ohne_antwort(szenario, freezer)
    sz.oids.update({f"{PREFIX}/2/10/0": rest, f"{PREFIX}/1/1/0": raumsoll, f"{PREFIX}/2/9/0": "4"})
    sz.laufzeit._merken()

    await sz.laufzeit.auswerten()

    assert (sz.laufzeit.pausiert_bis is not None) is hand
    assert sz.geschrieben == []
    if not hand:
        g = sz.laufzeit.gedaechtnis
        assert g.absenkung_art == "pause"
        assert g.absenkung_bis == _jetzt() + timedelta(minutes=395)
        await sz.takte()
        assert [wert for _, wert in sz.geschrieben] == ["19.5", "400"]


@pytest.mark.parametrize(
    ("rest", "raumsoll", "erwartet"),
    [("340", "18.0", [ENDE]), ("120", "22.5", []), ("0", "21.0", [])],
)
async def test_umgestellte_betriebswahl_beendet_nur_die_eigene_vorgabe(
    szenario, freezer, rest, raumsoll, erwartet
):
    """`3/50` Betriebswahl Heizkreis bleibt, wie sie von Hand steht; eine fremde Vorgabe auch."""
    sz = await _pause_dann_kalt(szenario, freezer)
    sz.oids.update(
        {
            f"{PREFIX}/3/50/0": "2",
            f"{PREFIX}/2/10/0": rest,
            f"{PREFIX}/1/1/0": raumsoll,
            f"{PREFIX}/2/9/0": "4",
        }
    )
    sz.laufzeit._merken()

    await sz.laufzeit.auswerten()
    await sz.laufzeit.auswerten()

    assert sz.geschrieben == erwartet
    assert sz.laufzeit.pausiert_bis is not None
    assert sz.laufzeit.gedaechtnis.absenkung_art is None


async def test_vor_dem_beenden_wird_nachgelesen(szenario, freezer):
    """Nach dem Abruf stellt jemand noch 22,5 °C für drei Stunden ein; das bleibt stehen."""
    sz = await _pause_dann_kalt(szenario, freezer)
    alt = {"/3/50/0": "2", "/2/10/0": "340", "/1/1/0": "18.0", "/2/9/0": "4"}
    sz.oids.update({f"{PREFIX}{oid}": wert for oid, wert in alt.items()})
    neu = {f"{PREFIX}/2/10/0": "180", f"{PREFIX}/1/1/0": "22.5"}

    async def nachlesen(oids):
        sz.oids.update(neu)
        return {oid: sz.oids.get(oid) for oid in oids}

    sz.coordinator.werte_nachlesen = nachlesen
    sz.laufzeit._merken()

    await sz.laufzeit.auswerten()
    await sz.laufzeit.auswerten()

    assert sz.geschrieben == []
    assert sz.laufzeit.pausiert_bis is not None
    assert sz.laufzeit.gedaechtnis.absenkung_art is None


async def test_ohne_nachlesen_geht_kein_ende_hinaus(szenario, freezer):
    sz = await _pause_dann_kalt(szenario, freezer)
    neu = {"/3/50/0": "2", "/2/10/0": "340", "/1/1/0": "18.0", "/2/9/0": "4"}
    sz.oids.update({f"{PREFIX}{oid}": wert for oid, wert in neu.items()})
    echt = sz.coordinator.werte_nachlesen

    async def ohne_antwort(_oids):
        return None

    sz.coordinator.werte_nachlesen = ohne_antwort
    sz.laufzeit._merken()
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []
    assert sz.laufzeit.pausiert_bis is not None

    sz.coordinator.werte_nachlesen = echt
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [ENDE]


@pytest.mark.parametrize("neustart", [False, True])
async def test_die_pause_gilt_auch_wenn_die_antwort_auf_das_ende_fehlt(szenario, freezer, neustart):
    """Ohne vollen Abruf dazwischen vergäße die Automatik sonst die umgestellte Betriebswahl."""
    sz = await _pause_dann_kalt(szenario, freezer)
    neu = {"/3/50/0": "2", "/2/10/0": "340", "/1/1/0": "18.0", "/2/9/0": "4"}
    sz.oids.update({f"{PREFIX}{oid}": wert for oid, wert in neu.items()})
    steller = sz.laufzeit.steller
    echt = steller._schreiben

    async def schreiben(oid, wert):
        await echt(oid, wert)
        raise _OhneAntwort("keine Antwort")

    steller._schreiben = schreiben
    sz.laufzeit._merken()
    sz.coordinator.antwortet = False
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [ENDE]
    bis = sz.laufzeit.pausiert_bis
    assert bis is not None
    if neustart:
        zustand = json.loads(json.dumps(sz.laufzeit.als_dict()))
        sz.coordinator.antwortet = True
        await sz.neu_starten(zustand)
    else:
        steller._schreiben = echt

    # Die Steuerung hat das Ende angenommen; nachgelesen sind nur die geprüften Adressen.
    sz.oids.update({f"{PREFIX}/2/10/0": "0", f"{PREFIX}/1/1/0": "21.0", f"{PREFIX}/2/9/0": "1"})
    for _ in range(6):
        freezer.tick(timedelta(minutes=5))
        sz.laufzeit._merken()
        await sz.laufzeit.auswerten(takt=True)

    assert sz.laufzeit.pausiert_bis == bis
    assert sz.laufzeit.zustand.value == "pausiert"
    assert sz.laufzeit.gedaechtnis.absenkung_art is None
    assert sz.geschrieben == [ENDE]


async def test_der_erste_versuch_gilt_auch_wenn_der_zweite_verloren_geht(szenario, freezer):
    sz = await _wechsel_ohne_antwort(szenario, freezer)
    steller = sz.laufzeit.steller
    echt = steller._schreiben

    async def verloren(_oid, _wert):
        raise _OhneAntwort("keine Antwort")

    # Das Netz fehlt eine Weile: Kein Abruf kommt durch, ein zweiter Versuch geht verloren.
    steller._schreiben = verloren
    sz.coordinator.antwortet = False
    freezer.tick(timedelta(minutes=10))
    await sz.takte()
    assert len(steller.unbestaetigt) == 2
    steller._schreiben = echt
    sz.coordinator.antwortet = True
    freezer.tick(timedelta(minutes=5))
    neu = {"/2/10/0": "380", "/1/1/0": "18.0", "/2/9/0": "4"}
    sz.oids.update({f"{PREFIX}{oid}": wert for oid, wert in neu.items()})
    sz.laufzeit._merken()

    await sz.laufzeit.auswerten()

    assert sz.laufzeit.pausiert_bis is None
    assert sz.laufzeit.gedaechtnis.absenkung_bis == _jetzt() + timedelta(minutes=380)
    assert steller.unbestaetigt == ()


async def _nur_ww_ohne_antwort(szenario) -> Szenario:
    """Nur Warmwasser geht hinaus und kommt an, die Antwort fehlt."""
    sz = await szenario(ws=False, modus="schalten")
    sz.geschrieben.clear()
    sz.laufzeit.stufen = (21.0, 21.0)
    sz.oids[f"{PREFIX}/0/0/0"] = "20.5"
    steller = sz.laufzeit.steller
    echt = steller._schreiben

    async def schreiben(oid, wert):
        await echt(oid, wert)
        raise _OhneAntwort("keine Antwort")

    steller._schreiben = schreiben
    await sz.takte()
    assert sz.geschrieben == [(f"{PREFIX}/3/50/0", "6")]
    steller._schreiben = echt
    sz.geschrieben.clear()
    sz.oids.update({f"{PREFIX}/3/50/0": "6", f"{PREFIX}/2/9/0": "0", f"{PREFIX}/1/2/0": "0.0"})
    return sz


async def test_nur_warmwasser_steht_gleich_im_speicher(hass, szenario, hass_storage):
    """`3/50` Betriebswahl Heizkreis = 6 läuft nie ab; nach einem Absturz muss HeatNexus davon wissen."""
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus.automatik.verwaltung import STORE_KEY

    sz = await szenario(ws=False, modus="schalten")
    sz.laufzeit.stufen = (21.0, 21.0)
    sz.oids[f"{PREFIX}/0/0/0"] = "20.5"
    await sz.takte()
    assert (f"{PREFIX}/3/50/0", "6") in sz.geschrieben
    sz.verwaltung.speichern()

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=1))
    await hass.async_block_till_done(wait_background_tasks=True)

    stand = hass_storage[STORE_KEY]["data"]["heizkreise"][HEIZKREIS]["zustand"]
    assert stand["gedaechtnis"]["saison"] == "nur_ww"
    assert stand["stand"]["betriebswahl_vorher"] == 1


async def test_haengender_fensterkontakt_haelt_nur_warmwasser_nicht_fest(hass, szenario, freezer):
    hass.states.async_set("binary_sensor.fenster", "off")
    sz = await szenario(ws=False, fenster=["binary_sensor.fenster"], modus="schalten")
    sz.laufzeit.stufen = (21.0, 21.0)
    sz.oids[f"{PREFIX}/0/0/0"] = "20.5"
    await sz.takte()
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    sz.geschrieben.clear()

    hass.states.async_set("binary_sensor.fenster", "on")
    hass.states.async_set("sensor.wohnzimmer", "19.0", {"device_class": "temperature"})
    freezer.tick(timedelta(minutes=10))
    await sz.takte()
    assert sz.geschrieben == []

    freezer.tick(timedelta(minutes=25))
    await sz.takte()
    assert sz.geschrieben == [(f"{PREFIX}/3/50/0", "1")]


async def test_defekter_aussenfuehler_der_anlage_haelt_nur_warmwasser_nicht_auf(hass, szenario):
    """`0/0` Aussentemperatur meldet bei einem Defekt −51 °C; der eigene Fühler misst weiter."""
    hass.states.async_set("sensor.aussen", "20.5", {"device_class": "temperature"})
    sz = await szenario(ws=False, aussen="sensor.aussen", modus="schalten")
    sz.laufzeit.stufen = (21.0, 21.0)
    sz.oids[f"{PREFIX}/0/0/0"] = "-51.0"
    await sz.takte()
    assert sz.laufzeit.zustand.value == "nur_ww"


async def test_nur_warmwasser_ohne_antwort_steht_gleich_im_speicher(hass, szenario):
    sofort = []
    sz = await szenario(ws=False, modus="schalten")
    sz.laufzeit._speichern_sofort = lambda: sofort.append(1)
    sz.laufzeit.stufen = (21.0, 21.0)
    sz.oids[f"{PREFIX}/0/0/0"] = "20.5"
    echt = sz.laufzeit.steller._schreiben

    async def schreiben(oid, wert):
        await echt(oid, wert)
        raise _OhneAntwort("keine Antwort")

    sz.laufzeit.steller._schreiben = schreiben
    await sz.takte()
    assert sofort


def _fenster_seit(laufzeit):
    return laufzeit._lage(_jetzt()).fenster_seit


async def test_kurzer_aussetzer_des_kontakts_beginnt_nicht_von_vorn(hass, szenario, freezer):
    laufzeit = (await szenario(ws=False, fenster=["binary_sensor.fenster"])).laufzeit
    hass.states.async_set("binary_sensor.fenster", "on")
    beginn = _fenster_seit(laufzeit)
    freezer.tick(timedelta(minutes=20))
    hass.states.async_set("binary_sensor.fenster", "unavailable")
    assert _fenster_seit(laufzeit) is None
    hass.states.async_set("binary_sensor.fenster", "on")
    assert _fenster_seit(laufzeit) == beginn
    hass.states.async_set("binary_sensor.fenster", "off")
    assert _fenster_seit(laufzeit) is None
    freezer.tick(timedelta(minutes=5))
    hass.states.async_set("binary_sensor.fenster", "on")
    assert _fenster_seit(laufzeit) > beginn


async def test_ein_wieder_aufgenommener_kontakt_beginnt_von_vorn(hass, szenario, freezer):
    """Während er fehlte, war das Fenster zu; der verbliebene Kontakt behält seinen Beginn."""
    kontakte = ["binary_sensor.bad", "binary_sensor.flur"]
    laufzeit = (await szenario(ws=False, fenster=kontakte)).laufzeit
    hass.states.async_set("binary_sensor.bad", "on")
    hass.states.async_set("binary_sensor.flur", "on")
    beginn = _fenster_seit(laufzeit)
    await laufzeit.neu_starten({**laufzeit.konfig, "fenster": kontakte[1:]})
    assert _fenster_seit(laufzeit) == beginn

    freezer.tick(timedelta(hours=1))
    hass.states.async_set("binary_sensor.flur", "off")
    hass.states.async_set("binary_sensor.bad", "off")
    freezer.tick(timedelta(hours=1))
    hass.states.async_set("binary_sensor.bad", "on")
    await laufzeit.neu_starten({**laufzeit.konfig, "fenster": kontakte})
    assert _fenster_seit(laufzeit) > beginn


async def test_ein_stummer_kontakt_haelt_den_beginn_eines_anderen_nicht_fest(
    hass, szenario, freezer
):
    """Eine leere Batterie am zweiten Kontakt; beide tragen denselben Namen."""
    name = {"friendly_name": "Fenster"}
    hass.states.async_set("binary_sensor.bad", "off", name)
    hass.states.async_set("binary_sensor.flur", "unavailable", name)
    kontakte = ["binary_sensor.bad", "binary_sensor.flur"]
    sz = await szenario(ws=False, fenster=kontakte, modus="schalten")
    sz.laufzeit.stufen = (21.0, 21.0)
    sz.oids[f"{PREFIX}/0/0/0"] = "20.5"
    await sz.takte()
    assert sz.laufzeit.zustand.value == "nur_ww"
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    sz.geschrieben.clear()
    hass.states.async_set("binary_sensor.bad", "on", name)
    beginn = _fenster_seit(sz.laufzeit)
    freezer.tick(timedelta(minutes=5))
    hass.states.async_set("binary_sensor.bad", "off", name)
    assert _fenster_seit(sz.laufzeit) is None

    freezer.tick(timedelta(hours=1))
    hass.states.async_set("binary_sensor.bad", "on", name)
    hass.states.async_set("sensor.wohnzimmer", "19.0", {"device_class": "temperature"})
    freezer.tick(timedelta(minutes=1))
    await sz.takte()
    assert _fenster_seit(sz.laufzeit) > beginn
    assert sz.geschrieben == []

    hass.states.async_set("binary_sensor.flur", "on", name)
    lage = sz.laufzeit._lage(_jetzt())
    assert lage.fenster_namen == ("Fenster", "Fenster")
    hass.states.async_set("binary_sensor.bad", "off", name)
    assert _fenster_seit(sz.laufzeit) > lage.fenster_seit


async def test_fehlerwert_am_eigenen_aussenfuehler_zaehlt_nicht(hass, szenario):
    hass.states.async_set("sensor.aussen", "85", {"device_class": "temperature"})
    laufzeit = (await szenario(ws=False, aussen="sensor.aussen")).laufzeit
    assert laufzeit._aussen() is None


async def test_nur_warmwasser_ohne_antwort_kommt_ins_programm_zurueck(hass, szenario, freezer):
    """`3/50` Betriebswahl Heizkreis = 6 WW-Betrieb gälte sonst als Wahl von Hand, ohne Rückweg."""
    sz = await _nur_ww_ohne_antwort(szenario)
    freezer.tick(timedelta(minutes=5))
    sz.laufzeit._merken()
    await sz.laufzeit.auswerten(takt=True)
    assert sz.laufzeit.zustand.value == "nur_ww"
    assert sz.laufzeit.steller.stand.betriebswahl_vorher == 1
    assert _issue(hass, "automatik_nur_ww") is None

    hass.states.async_set("sensor.wohnzimmer", "19.0", {"device_class": "temperature"})
    freezer.tick(timedelta(minutes=5))
    await sz.takte()
    assert sz.geschrieben == [(f"{PREFIX}/3/50/0", "1")]


@pytest.mark.parametrize("fall", ["neustart", "spaet"])
async def test_ungeklaertes_nur_warmwasser_bleibt_stehen_und_wird_gemeldet(
    hass, szenario, freezer, fall
):
    """Kam der Wert von der Automatik oder von Hand? Er bleibt, aber der Kreis ist nicht still aus."""
    sz = await _nur_ww_ohne_antwort(szenario)
    if fall == "neustart":
        await sz.neu_starten(json.loads(json.dumps(sz.laufzeit.als_dict())))
        freezer.tick(timedelta(minutes=5))
    else:
        freezer.tick(timedelta(minutes=45))
    sz.laufzeit._merken()
    await sz.laufzeit.auswerten(takt=True)

    assert sz.geschrieben == []
    assert sz.laufzeit.gedaechtnis.saison == "heizen"
    assert _issue(hass, "automatik_nur_ww") is not None

    sz.oids[f"{PREFIX}/3/50/0"] = "1"
    sz.laufzeit._merken()
    await sz.laufzeit.auswerten()
    assert _issue(hass, "automatik_nur_ww") is None
    # Widerlegt: Stellt später jemand selbst auf nur Warmwasser, meldet die Automatik nichts.
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    sz.laufzeit.stufen = (12.0, 12.0)
    await sz.laufzeit.auswerten()
    assert _issue(hass, "automatik_nur_ww") is None


async def test_eine_ignorierte_meldung_bleibt_ueber_eine_warmwasserladung_ignoriert(
    hass, szenario, freezer
):
    """Während der Ladung ist die Betriebswahl nicht zu beurteilen; die Meldung bleibt, wie sie ist."""
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.automatik.regel import WW_LADUNG
    from custom_components.heatnexus.const import DOMAIN

    sz = await _nur_ww_ohne_antwort(szenario)
    freezer.tick(timedelta(minutes=45))
    sz.laufzeit._merken()
    await sz.laufzeit.auswerten(takt=True)
    meldung = _issue(hass, "automatik_nur_ww")
    ir.async_ignore_issue(hass, DOMAIN, meldung.issue_id, True)

    for betriebsart in (str(min(WW_LADUNG)), "0"):
        sz.oids[f"{PREFIX}/2/9/0"] = betriebsart
        sz.laufzeit._merken()
        await sz.laufzeit.auswerten()
        assert _issue(hass, "automatik_nur_ww").dismissed_version is not None


async def test_selbst_gewaehltes_nur_warmwasser_meldet_nichts(hass, szenario):
    sz = await szenario(ws=False, modus="schalten")
    sz.geschrieben.clear()
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    await sz.takte()
    assert sz.geschrieben == []
    assert _issue(hass, "automatik_nur_ww") is None


async def _kalt(hass, sz, freezer, *werte: float) -> None:
    """Je Wert eine halbe Stunde, zuletzt ausgewertet."""
    for wert in werte:
        hass.states.async_set("sensor.wohnzimmer", str(wert), {"device_class": "temperature"})
        await sz.laufzeit.auswerten()
        freezer.tick(timedelta(minutes=30))


async def test_bleiben_die_raeume_kalt_erscheint_ein_hinweis(hass, szenario, freezer):
    """Der Kreis ist aus, ohne dass die Automatik ihn abgeschaltet hat; sie schreibt auch jetzt nichts."""
    sz = await szenario(ws=False, modus="schalten")
    sz.geschrieben.clear()
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    await _kalt(hass, sz, freezer, 15.0, 14.9)
    assert _issue(hass, "automatik_kalt") is None

    await _kalt(hass, sz, freezer, 14.8)
    assert _issue(hass, "automatik_kalt") is not None
    assert sz.geschrieben == []

    await sz.neu_starten(json.loads(json.dumps(sz.laufzeit.als_dict())))
    await _kalt(hass, sz, freezer, 16.5)
    assert _issue(hass, "automatik_kalt") is None


async def test_eine_zurueckgestellte_uhr_haelt_den_hinweis_nicht_auf(hass, szenario, freezer):
    sz = await szenario(ws=False, modus="schalten")
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    await _kalt(hass, sz, freezer, 15.0)
    freezer.tick(timedelta(hours=-5))
    await _kalt(hass, sz, freezer, 15.0, 15.0)
    assert _issue(hass, "automatik_kalt") is None

    await _kalt(hass, sz, freezer, 15.0)
    assert _issue(hass, "automatik_kalt") is not None


async def test_die_sommerzeit_verkuerzt_die_frist_fuer_kalte_raeume_nicht(hass, szenario, freezer):
    """Um 02:00 springt die Uhr auf 03:00; vergangen ist nur eine halbe Stunde."""
    sz = await szenario(ws=False, modus="schalten")
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    await hass.config.async_set_time_zone("Europe/Vienna")
    freezer.move_to("2027-03-28T01:45:00+01:00")
    await _kalt(hass, sz, freezer, 15.0, 15.0)
    assert _issue(hass, "automatik_kalt") is None


async def test_ohne_raumwert_bleibt_der_hinweis_auf_kalte_raeume(hass, szenario, freezer):
    """Mit dem Hinweis verschwände auch „Ignorieren“."""
    sz = await szenario(ws=False, modus="schalten")
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    await _kalt(hass, sz, freezer, 15.0, 15.0, 15.0)
    hass.states.async_set("sensor.wohnzimmer", "unavailable")
    await sz.laufzeit.auswerten()
    assert _issue(hass, "automatik_kalt") is not None


async def test_raeume_die_sich_erholen_melden_keine_kaelte(hass, szenario, freezer):
    """Verglichen wird mit dem tiefsten Wert, nicht mit dem zu Beginn."""
    sz = await szenario(ws=False, modus="schalten")
    sz.oids[f"{PREFIX}/3/50/0"] = "6"
    await _kalt(hass, sz, freezer, 15.8, 15.2, 15.5)
    assert _issue(hass, "automatik_kalt") is None


async def test_ein_haus_das_aufheizt_meldet_keine_kalten_raeume(hass, szenario, freezer):
    sz = await szenario(ws=False, modus="schalten")
    await _kalt(hass, sz, freezer, 13.0, 13.3, 13.6, 13.9, 14.2)
    assert _issue(hass, "automatik_kalt") is None


@pytest.mark.parametrize("schritt", [3, None], ids=["alle_drei_stunden", "nur_tage"])
async def test_ohne_stuendliche_vorhersage_entscheidet_die_bisherige_regel(szenario, schritt):
    """Das freigegebene Modell kann dann nicht rechnen; sonst begänne nie wieder ein Eingriff."""
    from custom_components.heatnexus.automatik import tagesansicht

    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    laufzeit.hausmodell = _modell(14)
    laufzeit.stunden = _stundenprognose(10.0)[::schritt] if schritt else []
    await sz.takte()
    assert laufzeit.lage.modell_freigegeben is False
    assert laufzeit.zustand.value == "sonnentag"
    assert tagesansicht.hausmodell_stand(laufzeit)["status"] == "beobachtet"


async def test_mit_nachtziel_am_thermostat_beginnt_nachts_keine_modellpause(hass, szenario):
    """Bis 06:00 gilt 17 °C, danach 21 °C; die Pause endete am Morgen und sperrte den Tag."""
    sz = await szenario(ws=False, zeit=NACHT)
    laufzeit = sz.laufzeit
    laufzeit.konfig["raeume"] = ["climate.wohnen"]
    hass.states.async_set(
        "climate.wohnen",
        "heat",
        {"current_temperature": 20.0, "temperature": 17.0, "hvac_action": "idle"},
    )
    laufzeit.hausmodell = _modell(14)
    laufzeit.stunden = _stundenprognose(12.0)
    await sz.takte()
    assert laufzeit.lage.modell_freigegeben is True
    assert laufzeit.gedaechtnis.absenkung_art is None


def _tageslage(laufzeit, monkeypatch, mittel: float, nachts: float) -> None:
    monkeypatch.setattr(laufzeit, "tagesmittel", lambda *_: mittel)
    stunden = {h: {"korrigiert": nachts if h < 6 else mittel, "wolken": 100} for h in range(24)}
    monkeypatch.setattr(laufzeit, "stundenprognose", lambda *_: stunden)


async def test_die_vorschau_beachtet_kaelte(szenario, monkeypatch):
    from custom_components.heatnexus.automatik import regel, tagesansicht

    laufzeit = (await szenario(ws=False)).laufzeit
    await laufzeit.auswerten()
    # Mild am Tag, nachts unter der Einschaltschwelle: „Nur Warmwasser“ beginnt nicht.
    _tageslage(laufzeit, monkeypatch, 17.5, 9.0)
    assert {t["zustand"] for t in tagesansicht.vorschau(laufzeit, _jetzt())} == {"programm"}
    # Läuft es schon, endet es an einem kalten Tag.
    laufzeit.gedaechtnis = regel.Gedaechtnis(saison=regel.NUR_WW, saison_soll=21.0)
    _tageslage(laufzeit, monkeypatch, 5.0, 3.5)
    assert {t["zustand"] for t in tagesansicht.vorschau(laufzeit, _jetzt())} == {"programm"}


async def test_die_vorschau_nennt_von_hand_abgeschaltet_statt_fehlender_fuehler(szenario):
    from custom_components.heatnexus.automatik import tagesansicht

    sz = await szenario(ws=False)
    sz.coordinator.data["oids"][f"{PREFIX}/3/50/0"] = "6"
    await sz.laufzeit.auswerten()
    for tag in tagesansicht.vorschau(sz.laufzeit, _jetzt()):
        assert "fehl" not in tag["begruendung"]
        assert "an der Steuerung aus" in tag["begruendung"]


async def test_eine_vorgabe_am_thermostat_stellt_nur_warmwasser_nicht_wieder_her(
    hass, szenario, freezer, monkeypatch
):
    """Die Automatik hat ihr nur Warmwasser vergessen; danach blieb der Kreis auch bei Frost aus."""
    from homeassistant.helpers.dispatcher import async_dispatcher_connect

    from custom_components.heatnexus import climate as m
    from custom_components.heatnexus.const import SIGNAL_BETRIEBSWAHL_GEWAEHLT

    from .test_plattformen import _entitaet

    sz = await szenario(ws=False, modus="schalten")
    sz.laufzeit.stufen = (21.0, 21.0)
    sz.oids[f"{PREFIX}/0/0/0"] = "20.5"
    await sz.takte()
    assert sz.laufzeit.zustand.value == "nur_ww"
    sz.oids.update(
        {
            f"{PREFIX}/3/50/0": "6",
            f"{PREFIX}/2/9/0": "0",
            f"{PREFIX}/1/2/0": "0.0",
            f"{PREFIX}/2/10/0": "0",
        }
    )
    monkeypatch.setattr(m, "async_call_later", lambda *_a: lambda: None)
    thermostat, _ = _entitaet(m.WindhagerThermostatClimate, {}, prefix=PREFIX, id="x")
    thermostat.coordinator = sz.laufzeit.coordinator
    thermostat.hass = hass
    thermostat.async_write_ha_state = lambda: None
    monkeypatch.setattr(m.CoordinatorEntity, "_handle_coordinator_update", lambda _self: None)
    ruecksprung: list[str] = []

    def aufzeichnen(coro, name):
        ruecksprung.append(name)
        coro.close()

    thermostat._im_hintergrund = aufzeichnen
    ab = async_dispatcher_connect(
        hass, SIGNAL_BETRIEBSWAHL_GEWAEHLT, thermostat._betriebswahl_gewaehlt
    )
    freezer.tick(timedelta(minutes=30))
    # So steht es nach einer Vorgabe von 22 °C für drei Stunden aus dem WW-Betrieb.
    thermostat._modus_davor = 6
    sz.oids.update({f"{PREFIX}/3/50/0": "1", f"{PREFIX}/2/10/0": "180", f"{PREFIX}/1/1/0": "22.0"})
    thermostat._handle_coordinator_update()
    for _ in range(4):
        freezer.tick(timedelta(minutes=5))
        sz.laufzeit._merken()
        await sz.takte(1)
    assert sz.laufzeit.pausiert_bis is not None
    freezer.tick(timedelta(hours=3))
    sz.oids[f"{PREFIX}/2/10/0"] = "0"
    thermostat._handle_coordinator_update()
    ab()
    assert ruecksprung == []


async def test_nach_einer_vorgehenden_uhr_gilt_die_umstellung_von_hand(szenario, freezer):
    """Die Uhr ging beim Eingriff 30 Tage vor und stimmt nach dem Neustart wieder."""
    sz = await szenario(ws=False, modus="schalten")
    jetzt = sz.laufzeit.als_dict()
    voraus = (datetime.fromisoformat(MORGEN) + timedelta(days=30)).isoformat()
    jetzt["gedaechtnis"] |= {"saison": "nur_ww", "saison_seit": voraus}
    jetzt["stand"] |= {"zuletzt": voraus, "erwartet": 6, "betriebswahl_vorher": 1}
    laufzeit = await sz.neu_starten(json.loads(json.dumps(jetzt)))
    sz.oids[f"{PREFIX}/3/50/0"] = "1"

    freezer.tick(timedelta(minutes=1))
    await laufzeit.auswerten()
    assert laufzeit.gedaechtnis.saison_seit <= laufzeit.lage.jetzt
    freezer.tick(timedelta(minutes=10))
    laufzeit._merken()
    await laufzeit.auswerten()

    assert laufzeit.pausiert_bis is not None


async def _vorgabe_mit_falscher_uhr(szenario, art="pause", versatz=timedelta(hours=3), **felder):
    """Eine Vorgabe über 300 min, vor 20 min geschrieben; die Uhr ging dabei um `versatz` vor."""
    sz = await szenario(ws=False, modus="schalten")
    beginn = _jetzt() - timedelta(minutes=20)
    zustand = sz.laufzeit.als_dict()
    zustand["gedaechtnis"] |= {
        "absenkung_art": art,
        "absenkung_von": (beginn + versatz).isoformat(),
        "absenkung_bis": (beginn + versatz + timedelta(minutes=300)).isoformat(),
        "absenkung_basis": 21.0,
        "absenkung_soll": 10.0,
    } | felder
    zustand["stand"] |= {"zuletzt": (beginn + versatz).isoformat(), "erwartet": 1}
    sz.oids.update({f"{PREFIX}/1/1/0": "10.0", f"{PREFIX}/2/9/0": "4", f"{PREFIX}/1/2/0": "0"})
    laufzeit = await sz.neu_starten(json.loads(json.dumps(zustand)))
    return sz, laufzeit, beginn


async def _abruf(sz, laufzeit, freezer, beginn, minuten: int) -> None:
    """`minuten` später: Die Steuerung hat weitergezählt und wird gelesen."""
    freezer.tick(timedelta(minutes=minuten))
    rest = 300 - (_jetzt() - beginn) / timedelta(minutes=1)
    sz.oids[f"{PREFIX}/2/10/0"] = str(max(int(rest), 0))
    laufzeit._merken()
    await laufzeit.auswerten(takt=True)


async def test_nach_einer_vorgehenden_uhr_stimmt_die_laufende_vorgabe(szenario, freezer):
    sz, laufzeit, beginn = await _vorgabe_mit_falscher_uhr(szenario)
    await _abruf(sz, laufzeit, freezer, beginn, 1)
    await _abruf(sz, laufzeit, freezer, beginn, 5)

    g, minute = laufzeit.gedaechtnis, timedelta(minutes=1)
    assert abs(g.absenkung_von - beginn) <= minute
    assert abs(g.absenkung_bis - beginn - timedelta(minutes=300)) <= minute


async def test_nach_einer_vorgehenden_uhr_endet_die_vorgabe_beim_umstellen(szenario, freezer):
    """Wer `3/50` Betriebswahl umstellt, bekommt den Heizkreis zurück; die Vorgabe liefe sonst weiter."""
    sz, laufzeit, beginn = await _vorgabe_mit_falscher_uhr(szenario)
    await _abruf(sz, laufzeit, freezer, beginn, 1)
    sz.oids[f"{PREFIX}/3/50/0"] = "2"
    await _abruf(sz, laufzeit, freezer, beginn, 10)

    assert laufzeit.pausiert_bis is not None
    assert ENDE in sz.geschrieben


async def test_nach_einer_vorgehenden_uhr_gilt_der_ablauf_nicht_als_eingriff(szenario, freezer):
    sz, laufzeit, beginn = await _vorgabe_mit_falscher_uhr(szenario)
    for minuten in (1, 10, 200, 75):
        await _abruf(sz, laufzeit, freezer, beginn, minuten)

    assert sz.oids[f"{PREFIX}/2/10/0"] == "0"
    assert laufzeit.pausiert_bis is None
    assert not any("von Hand" in (e.get("text") or "") for e in sz.protokoll)


async def test_nach_einer_vorgehenden_uhr_zaehlt_der_abgeschaltete_heizkreis(szenario, freezer):
    """Schaltet eine Absenkung den Heizkreis ab, endet sie auch nach dem Stellen der Uhr."""
    sz, laufzeit, beginn = await _vorgabe_mit_falscher_uhr(
        szenario, art="sonne", absenkung_soll=19.5
    )
    sz.oids[f"{PREFIX}/1/1/0"] = "19.5"
    for minuten in (1, *[5] * 12):
        await _abruf(sz, laufzeit, freezer, beginn, minuten)

    assert ENDE in sz.geschrieben
    assert laufzeit.gedaechtnis.sonne_sperre is not None


async def test_nach_einer_vorgehenden_uhr_endet_die_pause_am_naechsten_morgen(szenario, freezer):
    sz = await szenario(ws=False, modus="schalten")
    laufzeit, start = sz.laufzeit, _jetzt()
    laufzeit.pausiert_bis = start + timedelta(days=30)
    laufzeit.anforderung_zuletzt = start + timedelta(days=30)
    await laufzeit.auswerten()
    freezer.tick(timedelta(minutes=5))
    await laufzeit.auswerten()

    assert laufzeit.pausiert_bis - start <= timedelta(days=1)
    assert laufzeit.anforderung_zuletzt <= _jetzt()


async def test_nach_einer_vorgehenden_uhr_rechnet_die_heizkurve_weiter(szenario, freezer):
    """Sonst käme der nächste Schritt erst, wenn die falsche Zeit eingeholt ist."""
    sz = await szenario(ws=False, modus="schalten")
    voraus = _jetzt() + timedelta(days=30)
    kurve = replace(
        sz.laufzeit.kurve,
        verschiebung=-1.0,
        letzter_schritt=voraus,
        boden=-0.5,
        boden_seit=voraus,
        erstes_schreiben=voraus,
    )
    sz.laufzeit.kurve = kurve
    sz.laufzeit._uhr_abgleichen(_jetzt())
    assert sz.laufzeit.kurve == kurve, "erst nach der Schonfrist"
    freezer.tick(timedelta(minutes=5))
    sz.laufzeit._uhr_abgleichen(_jetzt())

    k = sz.laufzeit.kurve
    assert (k.letzter_schritt, k.boden_seit, k.erstes_schreiben) == (_jetzt(),) * 3
    assert (k.verschiebung, k.boden) == (-1.0, -0.5)


async def test_eine_nachgehende_uhr_aendert_gespeicherte_zeiten_nicht(szenario, freezer):
    """Nach dem Start geht die Uhr einen Tag nach und springt vor dem Abgleich auf die richtige Zeit."""
    sz, laufzeit, _ = await _vorgabe_mit_falscher_uhr(szenario, versatz=timedelta(0))
    g = laufzeit.gedaechtnis
    richtig = _jetzt()
    laufzeit.pausiert_bis = pause = richtig + timedelta(hours=12)
    laufzeit.anforderung_zuletzt = anforderung = richtig - timedelta(minutes=30)
    sz.oids[f"{PREFIX}/2/10/0"] = "280"
    freezer.move_to(richtig - timedelta(days=1))
    laufzeit._uhr_abgleichen(_jetzt())
    freezer.move_to(richtig + timedelta(minutes=5))
    laufzeit._merken()
    laufzeit._uhr_abgleichen(_jetzt())

    assert laufzeit.pausiert_bis == pause
    assert laufzeit.anforderung_zuletzt == anforderung
    assert laufzeit.gedaechtnis.absenkung_von == g.absenkung_von
    assert laufzeit.gedaechtnis.absenkung_bis == g.absenkung_bis


async def test_ging_die_uhr_nach_bleibt_die_vorgabe_wie_gespeichert(szenario, freezer):
    sz, laufzeit, _ = await _vorgabe_mit_falscher_uhr(szenario, versatz=-timedelta(hours=1))
    g = laufzeit.gedaechtnis
    freezer.tick(timedelta(minutes=5))
    sz.oids[f"{PREFIX}/2/10/0"] = "275"
    laufzeit._merken()
    laufzeit._uhr_abgleichen(_jetzt())
    assert (laufzeit.gedaechtnis, laufzeit._uhr_offen) == (g, None)


def test_die_stunde_der_zeitumstellung_gilt_nicht_als_vorgehende_uhr():
    """02:05 Uhr Winterzeit liegt nach 02:50 Uhr Sommerzeit."""
    from zoneinfo import ZoneInfo

    from custom_components.heatnexus.automatik import heizkurve, regel
    from custom_components.heatnexus.automatik import laufzeit as lz

    berlin = ZoneInfo("Europe/Berlin")
    seit = datetime(2026, 10, 25, 2, 50, tzinfo=berlin)
    kurve = heizkurve.Stand(letzter_schritt=seit)
    stand = regel.Gedaechtnis(saison=regel.NUR_WW, saison_seit=seit)
    attrappe = SimpleNamespace(
        steller=SimpleNamespace(uhr_abgleichen=lambda _jetzt: None),
        gedaechtnis=stand,
        kurve=kurve,
        anforderung_zuletzt=seit,
        pausiert_bis=None,
        _abgerufen=seit,
        _kreis_aus_seit=seit,
        _uhr_offen=None,
    )
    attrappe._kurve_uhr_abgleichen = partial(lz.Laufzeit._kurve_uhr_abgleichen, attrappe)
    lz.Laufzeit._uhr_abgleichen(attrappe, datetime(2026, 10, 25, 2, 5, tzinfo=berlin, fold=1))
    assert (attrappe.gedaechtnis, attrappe.kurve) == (stand, kurve)
    assert (attrappe._abgerufen, attrappe._uhr_offen) == (seit, None)
