"""Energy Pilot in Home Assistant: Zurückstellen bei Start, Entladen und HA-Stopp; der Schalter `60/5`."""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from .conftest import eintrag_enden_lassen, requires_ha
from .test_energy_pilot_lauf import Anlage, oid
from .test_plattformen import FakeCoordinator

pytestmark = requires_ha()

HOST = "192.0.2.10"
PRAEFIX = "/1/60/0"
KENNUNG = "0000ABCD1234-0"
MERKER = {"merker": {KENNUNG: PRAEFIX}}
OFFEN = {"offen": {KENNUNG: {"host": HOST, "praefix": PRAEFIX, "ziel": 1}}}


class Client(Anlage):
    """Die AeroWIN aus dem Ablauf-Test mit dem, was eine Entität vom Client braucht."""

    def __init__(self) -> None:
        """Mit leerem Protokoll."""
        super().__init__([])

    def register_poll_oid(self, _oid: str) -> None:
        return None

    def unregister_poll_oid(self, _oid: str) -> None:
        return None


class Koordinator(FakeCoordinator):
    def __init__(self, eintrag) -> None:
        """Energy Pilot aus, am Eintrag `eintrag`."""
        super().__init__({oid("60/5"): "0"})
        self.client = Client()
        self.config_entry = eintrag

    def async_update_listeners(self) -> None:
        return None


@pytest.fixture(autouse=True)
def kurze_pausen(monkeypatch):
    """Der Einstellungsmodus wird ohne Wartezeit abgefragt."""
    from custom_components.heatnexus import energy_pilot_lauf

    monkeypatch.setattr(energy_pilot_lauf, "ABSTAND_S", 0.01)
    monkeypatch.setattr(energy_pilot_lauf, "ZURUECK_PAUSE_S", 0.01)


def _eintrag(hass, host: str = HOST):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, data={CONF_SYSTEMS: [{"host": host, "label": "Haus"}]})
    eintrag.add_to_hass(hass)
    koordinator = Koordinator(eintrag)
    eintrag.runtime_data = {"coordinators": {host: koordinator}}
    return eintrag, koordinator.client


def _ablage(hass, eintrag):
    from homeassistant.helpers.storage import Store

    return Store(hass, 1, f"heatnexus.energy_pilot_{eintrag.entry_id}")


def _ohne_zeit(daten: dict | None) -> dict | None:
    """Die Ablage ohne den Zeitpunkt des Abbruchs, der sich je Lauf ändert."""
    if not daten:
        return daten
    offen = {
        k: {f: w for f, w in v.items() if f != "seit"} for k, v in daten.get("offen", {}).items()
    }
    return {**daten, "offen": offen} if offen else daten


def _offen(alter_s: float | None) -> dict:
    """Eine abgebrochene Umstellung vor `alter_s` Sekunden; `None`: altes Format ohne Zeitpunkt."""
    eintrag = dict(OFFEN["offen"][KENNUNG])
    if alter_s is not None:
        eintrag["seit"] = time.time() - alter_s
    return {"offen": {KENNUNG: eintrag}}


def _geschrieben(client) -> list[tuple[str, str]]:
    return [
        (g, w) for art, g, w in (e for e in client.protokoll if len(e) == 3) if art == "schreiben"
    ]


async def _bis_eingestellt(client) -> None:
    for _ in range(500):
        if ("50/59", "3") in _geschrieben(client):
            return
        await asyncio.sleep(0.01)
    raise AssertionError("50/59 = 3 nie geschrieben")


async def test_ein_stehender_merker_stellt_beim_start_zurueck(hass):
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.werte[oid("50/59")] = "3"
    await _ablage(hass, eintrag).async_save(MERKER)
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == [("50/59", "1")]
    assert client.werte[oid("50/59")] == "1"
    assert await _ablage(hass, eintrag).async_load() is None
    assert client.energy_pilot_umstellung is False


async def test_mit_unlesbarer_datei_laesst_sich_der_eintrag_entladen(hass, monkeypatch, caplog):
    from homeassistant.exceptions import HomeAssistantError

    from custom_components.heatnexus import energy_pilot

    async def unlesbar(_self):
        raise HomeAssistantError("kein Recht")

    eintrag, client = _eintrag(hass)
    monkeypatch.setattr(energy_pilot.EintragsMerker, "_laden", unlesbar)
    await energy_pilot.eintrag_starten(hass, eintrag)
    await energy_pilot.eintrag_stoppen(hass, eintrag)
    assert "Merker nicht lesbar" in caplog.text
    assert not _geschrieben(client)


async def test_ohne_merker_schreibt_der_start_nichts(hass):
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.protokoll == []


async def test_der_ablauf_im_hintergrund_schaltet_ein_und_loescht_den_merker(hass):
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == [("50/59", "3"), ("60/5", "1"), ("50/59", "1")]
    assert await _ablage(hass, eintrag).async_load() is None


@pytest.mark.parametrize("weg", ["entladen", "ha_stopp"])
async def test_entladen_und_ha_stopp_mitten_im_ablauf_stellen_zurueck(hass, weg):
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await _bis_eingestellt(client)
    steuerung = energy_pilot.steuerung(eintrag, HOST)
    if weg == "entladen":
        await energy_pilot.eintrag_stoppen(hass, eintrag)
    else:
        hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
        await hass.async_block_till_done()
    assert _geschrieben(client) == [("50/59", "3"), ("50/59", "1")]
    assert client.werte[oid("60/5")] == "0"
    # Der Merker ist erledigt; das Ziel wartet auf den nächsten Start.
    gespeichert = await _ablage(hass, eintrag).async_load()
    assert _ohne_zeit(gespeichert) == OFFEN
    assert time.time() - gespeichert["offen"][KENNUNG]["seit"] < 60
    assert steuerung.aufgabe.done()


async def test_scheitert_das_zurueckstellen_beim_stopp_bleibt_der_merker(hass):
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await _bis_eingestellt(client)
    client.fehler_bei["50/59"] = 10**6
    energy_pilot.STOPP_FRIST_S, alt = 0.05, energy_pilot.STOPP_FRIST_S
    try:
        await energy_pilot.eintrag_stoppen(hass, eintrag)
    finally:
        energy_pilot.STOPP_FRIST_S = alt
    assert _ohne_zeit(await _ablage(hass, eintrag).async_load()) == MERKER | OFFEN


async def test_ein_zweiter_anstoss_waehrend_des_ablaufs_wird_abgelehnt(hass):
    from custom_components.heatnexus import energy_pilot
    from custom_components.heatnexus.energy_pilot_lauf import Abbruch

    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await _bis_eingestellt(client)
    with pytest.raises(Abbruch):
        energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 0)
    await energy_pilot.eintrag_stoppen(hass, eintrag)


async def test_der_entladevorgang_stellt_vor_allem_anderen_zurueck(hass, monkeypatch):
    import custom_components.heatnexus as integration

    folge: list[str] = []

    async def stoppen(_hass, _eintrag):
        folge.append("energy_pilot")

    class Verwaltung:
        async def eintrag_stoppen(self, _eintrag):
            folge.append("verwaltung")

        async def eintrag_starten(self, _eintrag):
            return None

    monkeypatch.setattr(integration.energy_pilot, "eintrag_stoppen", stoppen)
    monkeypatch.setattr(integration, "verwaltung_holen", lambda _hass: Verwaltung())
    monkeypatch.setattr(integration, "befund_holen", lambda _hass: Verwaltung())

    async def entladen(_eintrag, _plattformen):
        return False

    monkeypatch.setattr(hass.config_entries, "async_unload_platforms", entladen)
    eintrag, _client = _eintrag(hass)
    await integration.async_unload_entry(hass, eintrag)
    assert folge[0] == "energy_pilot"


def _schalter(hass, eintrag):
    from custom_components.heatnexus.select import EnergyPilotSchalter

    koordinator = eintrag.runtime_data["coordinators"][HOST]
    schalter = EnergyPilotSchalter(
        koordinator,
        {
            "id": "SN1-27-60-5-0",
            "oid": oid("60/5"),
            "name": "Energy Pilot aktivieren",
            "type": "select",
            "enum": "60/5",
            "level": "operate",
            "schreibweg": "energy_pilot",
            "device_id": "SN1-27",
            "device_name": "Wärmepumpe",
        },
    )
    schalter.hass = hass
    schalter.async_write_ha_state = lambda: None
    return schalter


async def test_die_auswahl_wird_zum_schalter_mit_eigenem_schreibweg(hass):
    from custom_components.heatnexus.select import EnergyPilotSchalter, _auswahl

    eintrag, _client = _eintrag(hass)
    koordinator = eintrag.runtime_data["coordinators"][HOST]
    beschreibung = {"id": "SN1-27-60-5-0", "oid": oid("60/5"), "name": "x", "enum": "60/5"}
    assert type(_auswahl(koordinator, beschreibung)).__name__ == "WindhagerSelect"
    assert isinstance(
        _auswahl(koordinator, {**beschreibung, "schreibweg": "energy_pilot"}), EnergyPilotSchalter
    )


async def test_der_schalter_startet_den_ablauf_statt_direkt_zu_schreiben(hass):
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    await energy_pilot.eintrag_starten(hass, eintrag)
    schalter = _schalter(hass, eintrag)
    assert schalter.options == ["Nein", "Ja"]
    assert schalter.extra_state_attributes["hinweis"].startswith("Die Wärmepumpe steht dabei")
    await schalter.async_select_option("Ja")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == [("50/59", "3"), ("60/5", "1"), ("50/59", "1")]


async def test_waehrend_der_umstellung_zeigt_der_schalter_sie_an(hass):
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    schalter = _schalter(hass, eintrag)
    await schalter.async_select_option("Ja")
    await _bis_eingestellt(client)
    assert schalter.current_option == "Wird umgestellt …"
    assert schalter.options == ["Nein", "Ja", "Wird umgestellt …"]
    with pytest.raises(Exception) as fehler:
        await schalter.async_select_option("Nein")
    assert fehler.value.translation_key == "energy_pilot_laeuft"
    await energy_pilot.eintrag_stoppen(hass, eintrag)
    assert schalter.current_option == "Nein"


async def test_ohne_grundzustand_1_lehnt_der_schalter_ab_und_schreibt_nichts(hass):
    from homeassistant.exceptions import HomeAssistantError

    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.werte[oid("50/59")] = "3"
    await energy_pilot.eintrag_starten(hass, eintrag)
    schalter = _schalter(hass, eintrag)
    with pytest.raises(HomeAssistantError) as fehler:
        await schalter.async_select_option("Ja")
    assert fehler.value.translation_key == "energy_pilot_grundzustand"
    assert fehler.value.translation_placeholders == {"wert": "3"}
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.protokoll == []


async def test_der_merker_haengt_an_der_seriennummer_nicht_an_der_adresse(hass):
    """Nach einem Adresswechsel stellt die Anlage mit derselben Seriennummer zurück."""
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass, "192.0.2.99")
    client.werte[oid("50/59")] = "3"
    await _ablage(hass, eintrag).async_save(MERKER)
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == [("50/59", "1")]
    assert await _ablage(hass, eintrag).async_load() is None


async def test_ein_fremder_merker_bleibt_stehen(hass, caplog):
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    fremd = {"merker": {"FFFF0000-0": PRAEFIX}}
    await _ablage(hass, eintrag).async_save(fremd)
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.protokoll == []
    assert await _ablage(hass, eintrag).async_load() == fremd
    assert "ohne geladene Anlage" in caplog.text


async def test_ha_stopp_nach_abgebrochener_hintergrundaufgabe_stellt_zurueck(hass):
    """Home Assistant bricht sie vor dem Stoppereignis ab; das Ziel gilt nach dem nächsten Start."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await _bis_eingestellt(client)
    aufgabe = energy_pilot.steuerung(eintrag, HOST).aufgabe
    aufgabe.cancel()
    await asyncio.sleep(0)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert _geschrieben(client) == [("50/59", "3"), ("50/59", "1")]
    assert _ohne_zeit(await _ablage(hass, eintrag).async_load()) == OFFEN
    assert client.energy_pilot_umstellung is False

    client.einstieg_nach = 0
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.werte[oid("60/5")] == "1"
    assert await _ablage(hass, eintrag).async_load() is None


async def test_nach_gescheitertem_entladen_wertet_der_neustart_den_merker_aus(hass):
    """Bleibt der Eintrag geladen, darf „wird umgestellt“ nicht ohne Ende stehen bleiben."""
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await _bis_eingestellt(client)
    client.fehler_bei["50/59"] = 10**6
    energy_pilot.STOPP_FRIST_S, alt = 0.05, energy_pilot.STOPP_FRIST_S
    try:
        await energy_pilot.eintrag_stoppen(hass, eintrag)
    finally:
        energy_pilot.STOPP_FRIST_S = alt
    assert client.energy_pilot_umstellung is True
    client.fehler_bei.clear()
    client.einstieg_nach = 0
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.werte[oid("50/59")] == "1"
    # Erst zurückgestellt, dann die abgebrochene Umstellung im selben Ablauf.
    assert client.werte[oid("60/5")] == "1"
    assert client.energy_pilot_umstellung is False
    assert await _ablage(hass, eintrag).async_load() is None


async def test_ein_abgelehnter_anstoss_aus_der_einrichtung_bleibt_vorgemerkt(hass, caplog):
    from custom_components.heatnexus import energy_pilot
    from custom_components.heatnexus.const import DOMAIN

    eintrag, client = _eintrag(hass)
    client.werte[oid("50/59")] = "3"
    client.fehler_bei["50/59"] = 10**6
    await _ablage(hass, eintrag).async_save(MERKER)
    energy_pilot.einschalten_vormerken(hass, eintrag.unique_id or "", {HOST: PRAEFIX})
    await energy_pilot.eintrag_starten(hass, eintrag)
    assert "nicht eingeschaltet" in caplog.text
    assert hass.data[DOMAIN][energy_pilot.EINSCHALTEN] == {eintrag.unique_id or "": {HOST: PRAEFIX}}
    client.fehler_bei.clear()
    await energy_pilot.eintrag_stoppen(hass, eintrag)


async def test_ein_gescheiterter_ablauf_meldet_sich_als_reparatur_bis_zum_naechsten_erfolg(
    hass, monkeypatch
):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import energy_pilot, energy_pilot_lauf

    monkeypatch.setattr(energy_pilot_lauf, "WARTEN_S", 0.05)
    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await hass.async_block_till_done(wait_background_tasks=True)
    kennung = energy_pilot.hinweis_kennung(eintrag, HOST)
    meldung = ir.async_get(hass).async_get_issue("heatnexus", kennung)
    assert meldung is not None
    assert meldung.translation_placeholders == {
        "anlage": "Haus",
        "grund": "The heat pump did not reach setting mode within 25 minutes.",
    }
    client.einstieg_nach = 0
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.werte[oid("60/5")] == "1"
    assert ir.async_get(hass).async_get_issue("heatnexus", kennung) is None


async def test_ohne_antwort_meldet_der_schalter_nicht_erreichbar(hass):
    from homeassistant.exceptions import HomeAssistantError

    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.werte[oid("50/59")] = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    schalter = _schalter(hass, eintrag)
    with pytest.raises(HomeAssistantError) as fehler:
        await schalter.async_select_option("Ja")
    assert fehler.value.translation_key == "energy_pilot_nicht_erreichbar"


async def test_eine_durch_neuladen_abgebrochene_umstellung_laeuft_nach_dem_start_weiter(hass):
    """Ein „Ja“ aus der Einrichtung geht beim Neuladen nicht verloren."""
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await _bis_eingestellt(client)
    await energy_pilot.eintrag_stoppen(hass, eintrag)
    assert client.werte[oid("60/5")] == "0"
    client.einstieg_nach = 0
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.werte[oid("60/5")] == "1"
    assert client.werte[oid("50/59")] == "1"
    assert await _ablage(hass, eintrag).async_load() is None


async def test_ohne_ihre_anlage_meldet_sich_die_abgebrochene_umstellung_als_reparatur(hass):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    fremd = {"host": "192.0.2.99", "praefix": PRAEFIX, "ziel": 1, "seit": time.time()}
    await _ablage(hass, eintrag).async_save({"offen": {"0000FFFF0000-0": fremd}})
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    meldung = ir.async_get(hass).async_get_issue(
        "heatnexus", energy_pilot.hinweis_kennung(eintrag, "192.0.2.99")
    )
    assert meldung is not None
    assert meldung.translation_placeholders["grund"] == (
        "The switch was interrupted when the integration was reloaded or Home Assistant restarted."
    )
    assert _geschrieben(client) == []
    assert await _ablage(hass, eintrag).async_load() is None


async def test_der_ablauf_schreibt_mit_eigener_herkunft(hass):
    """Der Befund zählt die Schritte des Energy Pilot nicht als Umstellung von Hand."""
    from custom_components.heatnexus import energy_pilot
    from custom_components.heatnexus.client.transport import SCHREIBHERKUNFT

    eintrag, client = _eintrag(hass)
    herkunft: list[str | None] = []
    schreiben = client.update

    async def merken(adresse: str, wert: str) -> None:
        herkunft.append(SCHREIBHERKUNFT.get())
        await schreiben(adresse, wert)

    client.update = merken
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert herkunft == ["energy_pilot"] * 3


@pytest.mark.parametrize(
    ("alter_s", "merker"),
    [(2 * 3600.0, False), (None, False), (2 * 3600.0, True)],
    ids=["zu_alt", "altes_format", "zu_alt_mit_merker"],
)
async def test_eine_zu_alte_abgebrochene_umstellung_wird_verworfen(hass, alter_s, merker):
    """Nach mehr als einer Stunde schreibt der Start `60/5` nicht mehr; ein Merker stellt nur zurück."""
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    if merker:
        client.werte[oid("50/59")] = "3"
    await _ablage(hass, eintrag).async_save(_offen(alter_s) | (MERKER if merker else {}))
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == ([("50/59", "1")] if merker else [])
    assert client.werte[oid("60/5")] == "0"
    assert await _ablage(hass, eintrag).async_load() is None
    meldung = ir.async_get(hass).async_get_issue(
        "heatnexus", energy_pilot.hinweis_kennung(eintrag, HOST)
    )
    assert meldung.translation_placeholders["grund"] == (
        "The switch was interrupted more than an hour ago and was therefore not resumed."
    )


async def test_eine_junge_abgebrochene_umstellung_laeuft_weiter(hass):
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    await _ablage(hass, eintrag).async_save(_offen(30 * 60.0))
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == [("50/59", "3"), ("60/5", "1"), ("50/59", "1")]
    assert await _ablage(hass, eintrag).async_load() is None


async def test_ein_unerwarteter_fehler_raeumt_die_fortsetzung_und_meldet_sich(
    hass, monkeypatch, caplog
):
    """Scheitert der Merker, versucht nicht jeder Start dieselbe Umstellung ohne Meldung neu."""
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import energy_pilot

    async def scheitert(_self, _praefix):
        raise RuntimeError("Ablage nicht beschreibbar")

    monkeypatch.setattr(energy_pilot.SpeicherMerker, "setzen", scheitert)
    eintrag, client = _eintrag(hass)
    await _ablage(hass, eintrag).async_save(_offen(60.0))
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == []
    assert await _ablage(hass, eintrag).async_load() is None
    meldung = ir.async_get(hass).async_get_issue(
        "heatnexus", energy_pilot.hinweis_kennung(eintrag, HOST)
    )
    assert meldung.translation_placeholders["grund"] == "The heat pump rejected a write."
    assert "Ablage nicht beschreibbar" in caplog.text


@pytest.mark.parametrize("geworfen", [True, False])
async def test_ohne_gespeicherten_merker_geht_nichts_an_die_anlage(hass, monkeypatch, geworfen):
    """Bis HA 2026.12 steht der Schreibfehler nur im Protokoll, danach wirft ihn `async_save`."""
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.helpers.storage import Store
    from homeassistant.util.file import WriteError

    from custom_components.heatnexus import energy_pilot

    async def scheitern(_ablage, _daten):
        if geworfen:
            raise WriteError("Platte voll")

    eintrag, client = _eintrag(hass)
    await _ablage(hass, eintrag).async_save(_offen(60.0))
    monkeypatch.setattr(Store, "async_save", scheitern)
    await energy_pilot.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == []
    meldung = ir.async_get(hass).async_get_issue(
        "heatnexus", energy_pilot.hinweis_kennung(eintrag, HOST)
    )
    assert "could not save" in meldung.translation_placeholders["grund"]


async def test_eine_nicht_vorgemerkte_umstellung_wird_gemeldet(hass, monkeypatch):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import energy_pilot

    async def scheitern(_ablage, _daten):
        return False

    monkeypatch.setattr(energy_pilot, "sicher_ablegen", scheitern)
    eintrag, _client = _eintrag(hass)
    st = SimpleNamespace(
        praefix=PRAEFIX,
        ziel=1,
        ablage=energy_pilot.EintragsMerker(hass, eintrag),
        umstellung=SimpleNamespace(merker=SimpleNamespace(kennung=lambda praefix: praefix)),
    )
    await energy_pilot._offen_merken(hass, eintrag, HOST, st)
    assert ir.async_get(hass).async_get_issue(
        "heatnexus", energy_pilot.hinweis_kennung(eintrag, HOST)
    )


async def test_waehrend_einer_fortsetzung_faellt_die_vormerkung_der_einrichtung(hass):
    """Die Vormerkung käme sonst beim nächsten Start mit einem veralteten Ziel."""
    from custom_components.heatnexus import energy_pilot
    from custom_components.heatnexus.const import DOMAIN

    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await _ablage(hass, eintrag).async_save(_offen(60.0))
    energy_pilot.einschalten_vormerken(hass, eintrag.unique_id or "", {HOST: PRAEFIX})
    await energy_pilot.eintrag_starten(hass, eintrag)
    assert hass.data[DOMAIN][energy_pilot.EINSCHALTEN] == {}
    await energy_pilot.eintrag_stoppen(hass, eintrag)


async def test_der_stopp_haelt_seine_grenze_auch_beim_nachholen_des_stromtarifs(hass, monkeypatch):
    """Sperre und Schreiben des Stromtarifs nach dem Zurückstellen zählen zur Grenze des Stopps."""
    from custom_components.heatnexus import energy_pilot

    async def vorher(_neutral, beginnen):
        beginnen()

    async def haengt():
        await asyncio.Event().wait()

    eintrag, client = _eintrag(hass)
    client.stromtarif = SimpleNamespace(vor_der_umstellung=vorher, nach_der_umstellung=haengt)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await _bis_eingestellt(client)
    monkeypatch.setattr(energy_pilot, "STOPP_GRENZE_S", 0.2)
    await asyncio.wait_for(energy_pilot.eintrag_stoppen(hass, eintrag), 5)
    assert client.werte[oid("50/59")] == "1"


@pytest.mark.parametrize(("spaeter_s", "fortgesetzt"), [(60, True), (4000, False)])
async def test_an_einer_stillen_anlage_wartet_die_fortsetzung(
    hass, monkeypatch, spaeter_s, fortgesetzt
):
    """Vor der ersten Antwort geht nichts hinaus; danach gilt die Frist seit dem Abbruch."""
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    antwort = eintrag.runtime_data["coordinators"][HOST].erste_antwort
    antwort.clear()
    await _ablage(hass, eintrag).async_save(_offen(10))
    await energy_pilot.eintrag_starten(hass, eintrag)
    await asyncio.sleep(0.05)
    assert client.protokoll == []
    with pytest.raises(energy_pilot.Abbruch):
        energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)

    jetzt = time.time() + spaeter_s
    monkeypatch.setattr(energy_pilot.time, "time", lambda: jetzt)
    antwort.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (("50/59", "3") in _geschrieben(client)) is fortgesetzt
    assert await _ablage(hass, eintrag).async_load() is None


async def test_neuladen_beim_warten_verlaengert_die_frist_nicht(hass):
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    eintrag.runtime_data["coordinators"][HOST].erste_antwort.clear()
    offen = _offen(600)
    await _ablage(hass, eintrag).async_save(offen)
    await energy_pilot.eintrag_starten(hass, eintrag)
    await asyncio.sleep(0.05)
    await energy_pilot.eintrag_stoppen(hass, eintrag)
    assert client.protokoll == []
    assert await _ablage(hass, eintrag).async_load() == offen


async def test_bis_zum_zurueckstellen_an_einer_stillen_anlage_ruht_der_stromtarif(hass):
    """`50/59` steht noch auf Einstellen; der Merker übersteht auch ein Neuladen."""
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    antwort = eintrag.runtime_data["coordinators"][HOST].erste_antwort
    antwort.clear()
    client.werte[oid("50/59")] = "3"
    await _ablage(hass, eintrag).async_save(MERKER)
    await energy_pilot.eintrag_starten(hass, eintrag)
    await asyncio.sleep(0.05)
    assert client.energy_pilot_umstellung is True
    await energy_pilot.eintrag_stoppen(hass, eintrag)
    assert client.protokoll == []
    assert await _ablage(hass, eintrag).async_load() == MERKER

    await energy_pilot.eintrag_starten(hass, eintrag)
    antwort.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == [("50/59", "1")]
    assert client.energy_pilot_umstellung is False


@pytest.mark.parametrize(("weg", "ablage"), [("geloescht", None), ("deaktiviert", OFFEN)])
async def test_nach_gescheitertem_entladen_laeuft_keine_umstellung_weiter(
    hass, monkeypatch, weg, ablage
):
    """`50/59` steht wieder im Grundzustand; nur ein deaktivierter Eintrag merkt sich das Ziel."""
    from custom_components.heatnexus import energy_pilot

    eintrag, client = _eintrag(hass)
    client.einstieg_nach = None
    await energy_pilot.eintrag_starten(hass, eintrag)
    energy_pilot.anstossen(hass, eintrag, HOST, PRAEFIX, 1)
    await _bis_eingestellt(client)

    client.einstieg_nach = 0
    await eintrag_enden_lassen(hass, monkeypatch, eintrag, weg)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _geschrieben(client) == [("50/59", "3"), ("50/59", "1")]
    assert client.werte[oid("60/5")] == "0"
    assert _ohne_zeit(await _ablage(hass, eintrag).async_load()) == ablage


async def test_das_ja_der_einrichtung_wartet_auf_eine_langsame_anlage(hass):
    """Der Eintrag lädt ohne sie; das „Ja“ gilt bis zu ihrer ersten Antwort, auch über ein Neuladen."""
    from custom_components.heatnexus import energy_pilot
    from custom_components.heatnexus.const import DOMAIN

    eintrag, client = _eintrag(hass)
    antwort = eintrag.runtime_data["coordinators"][HOST].erste_antwort
    antwort.clear()
    kennung = eintrag.unique_id or ""
    energy_pilot.einschalten_vormerken(hass, kennung, {HOST: PRAEFIX})
    for _ in range(2):
        await energy_pilot.eintrag_starten(hass, eintrag)
        await asyncio.sleep(0.05)
        assert client.protokoll == []
        assert hass.data[DOMAIN][energy_pilot.EINSCHALTEN] == {kennung: {HOST: PRAEFIX}}
        await energy_pilot.eintrag_stoppen(hass, eintrag)

    await energy_pilot.eintrag_starten(hass, eintrag)
    antwort.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ("60/5", "1") in _geschrieben(client)
    assert hass.data[DOMAIN][energy_pilot.EINSCHALTEN] == {}
