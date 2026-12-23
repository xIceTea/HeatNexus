"""Folge einer Änderung der Optionen und der Rückweg der Fachparameter in den Alltag."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .anlagenkatalog import HOST, UMFAENGE, erkennen
from .conftest import requires_ha

pytestmark = requires_ha()

EBENEN = ["info", "operate", "service", "oem"]
ALLES = {"levels": EBENEN, "enable_advanced": True, "writable_advanced": True}
# Gilt, solange kein anderer Test die Plattformen geladen und `TYP_DOMAENE` gefüllt hat.
PLATTFORM = {
    "number": "number",
    "select": "select",
    "switch": "switch",
    "time": "time",
    "date": "date",
}
PLUS = "biowin-1415-puffer"
TOUCH = "biowin-1415-touch2"


async def _geladen(hass, name: str, optionen: dict):
    """Ein geladener Eintrag, dessen Entitäten so im Register stehen, wie die Plattformen sie anlegen."""
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.entity import TYP_DOMAENE
    from custom_components.heatnexus.erkennungsstand import umfang_der_anlage

    client, _, daten = await erkennen(name, "alles")
    koordinator = SimpleNamespace(client=client, data=daten, takt=60, label="Haus", host=HOST)
    eintrag = MockConfigEntry(
        domain=DOMAIN, data={"systems": [{"host": HOST, "label": "Haus"}]}, options=optionen
    )
    eintrag.add_to_hass(hass)
    eintrag.mock_state(hass, ConfigEntryState.LOADED)
    eintrag.runtime_data = {
        "coordinators": {HOST: koordinator},
        "optionen": dict(eintrag.options),
        "umfang": {HOST: umfang_der_anlage(hass, eintrag, HOST)},
    }
    registry = er.async_get(hass)
    for d in client.devices:
        registry.async_get_or_create(
            TYP_DOMAENE.get(d["type"]) or PLATTFORM.get(d["type"], "sensor"),
            DOMAIN,
            d["id"],
            config_entry=eintrag,
            disabled_by=None
            if d.get("enabled_default", True)
            else er.RegistryEntryDisabler.INTEGRATION,
        )
    return eintrag, client


def _je_anlage(**anders) -> dict:
    return {HOST: {**ALLES, **anders}}


@pytest.mark.parametrize("name", [PLUS, TOUCH])
@pytest.mark.parametrize(
    ("optionen", "erwartet"),
    [
        (_je_anlage(), "sofort"),
        (_je_anlage(kesselart="pellets"), "sofort"),
        (_je_anlage(laufzeit_tage=30), "sofort"),
        ({**_je_anlage(), "hilfe": False}, "sofort"),
        # Zwei Gruppen zusammen laden neu, jede für sich nicht.
        ({**_je_anlage(kesselart="pellets"), "hilfe": False}, "laedt_neu"),
        (_je_anlage(profil="schongang"), "laedt_neu"),
        (_je_anlage(enable_advanced=False), "liest_neu_ein"),
        (_je_anlage(zeitwerte=True), "liest_neu_ein"),
        (_je_anlage(levels=["info", "operate", "service"]), "entfernt_entitaeten"),
        (_je_anlage(writable_advanced=False), "entfernt_entitaeten"),
    ],
)
async def test_die_folge_je_gruppe_und_gemischt(hass, name, optionen, erwartet):
    from custom_components.heatnexus.aenderungsfolge import folge

    eintrag, _ = await _geladen(hass, name, _je_anlage())
    ergebnis = folge(hass, eintrag, optionen, daten_neu=False)

    assert ergebnis["folge"] == erwartet
    assert bool(ergebnis["anzahl"]) is (erwartet == "entfernt_entitaeten")


async def test_ein_neuer_name_laedt_neu(hass):
    from custom_components.heatnexus.aenderungsfolge import folge

    eintrag, _ = await _geladen(hass, PLUS, _je_anlage())
    assert folge(hass, eintrag, eintrag.options, daten_neu=True)["folge"] == "laedt_neu"


@pytest.mark.parametrize("name", [PLUS, TOUCH])
async def test_die_anzahl_nennt_was_nach_der_erkennung_fehlt(hass, name):
    """Vorhergesagt aus den geladenen Beschreibungen, verglichen mit einer Erkennung ohne Fachebenen."""
    from custom_components.heatnexus.aenderungsfolge import folge

    eintrag, client = await _geladen(hass, name, _je_anlage())
    ohne, _, _ = await erkennen(name, "betreiber")
    bleibt = {d["id"] for d in ohne.devices}
    # Abgeleitete Werte ohne eigene Ebene legt der Abgleich still, statt sie zu löschen.
    fehlt = [d for d in client.devices if d["id"] not in bleibt and d.get("level")]
    neu = _je_anlage(levels=["info", "operate"])

    assert folge(hass, eintrag, neu, daten_neu=False)["anzahl"] == len(fehlt)


class _Ablage:
    """Der gespeicherte Erkennungsstand, ohne Platte."""

    def __init__(self, stand: dict) -> None:
        self.stand = stand

    async def async_load(self) -> dict:
        return self.stand

    async def async_save(self, stand: dict) -> None:
        self.stand = stand


@pytest.mark.parametrize("im_speicher", [False, True])
@pytest.mark.parametrize(("fassung", "ruhen"), [("1", True), ("0", False)])
async def test_ein_rueckweg_ruht_nur_einmal(hass, im_speicher, fassung, ruhen):
    """Nach dem ersten Laden nennt der Stand die Abwahl nicht mehr; einer anderen Fassung folgt keine."""
    from custom_components.heatnexus import _erkennungsstand_laden, stilllegung
    from custom_components.heatnexus.erkennungsstand import umfang_der_anlage, umfang_fingerprint

    eintrag, client = await _geladen(hass, PLUS, _je_anlage())
    alt = umfang_der_anlage(hass, eintrag, HOST)
    daten = client.export_discovery()
    ablage = _Ablage({"version": fassung, "host": HOST, "umfang": alt, "data": daten, "scope": ""})
    hass.config_entries.async_update_entry(eintrag, options=_je_anlage(enable_advanced=False))
    neu = umfang_der_anlage(hass, eintrag, HOST)

    async def laden(speicher: dict) -> set[str]:
        kennung = umfang_fingerprint(neu)
        await _erkennungsstand_laden(
            hass, eintrag, client, ablage, HOST, neu, kennung, "k", speicher, "1"
        )
        return stilllegung.ruhe_abholen(hass, eintrag)

    erste = await laden({"k": daten} if im_speicher else {})
    # Aus dem Arbeitsspeicher lädt nur eine laufende Änderung; sie hat die Ruhe schon vorgemerkt.
    assert bool(erste) is (ruhen and not im_speicher)
    assert await laden({}) == set()


@pytest.mark.parametrize("laufend", ["einlesen_offen", "einlesen_gescheitert"])
async def test_ohne_fertiges_einlesen_bleibt_die_anzahl_offen(hass, laufend):
    """Eine halbe Liste sagt nicht, was die Abwahl löscht; gefragt wird trotzdem."""
    from custom_components.heatnexus.aenderungsfolge import folge

    eintrag, client = await _geladen(hass, PLUS, _je_anlage())
    client.devices = client.devices[:3]
    eintrag.runtime_data[laufend] = {HOST}

    weniger = _je_anlage(levels=["info", "operate", "service"])
    assert folge(hass, eintrag, weniger, daten_neu=False) == {
        "folge": "entfernt_entitaeten",
        "anzahl": None,
    }
    assert folge(hass, eintrag, _je_anlage(kesselart="pellets"), daten_neu=False)["anzahl"] == 0


@pytest.mark.parametrize("ueber_neustart", [False, True])
async def test_zurueck_in_den_alltag_ruhen_die_fachparameter(hass, monkeypatch, ueber_neustart):
    """Fachparameter ruhen, behalten aber Name und Kennung; alles andere bleibt, wie es war."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import _abwahl_vor_dem_neuladen, stilllegung
    from custom_components.heatnexus.const import ADVANCED_LEVELS
    from custom_components.heatnexus.erkennungsstand import umfang_der_anlage

    monkeypatch.setitem(UMFAENGE, "ruhend", {**UMFAENGE["alles"], "enable_advanced": False})
    eintrag, client = await _geladen(hass, PLUS, _je_anlage())
    registry = er.async_get(hass)
    je_id = {e.unique_id: e for e in er.async_entries_for_config_entry(registry, eintrag.entry_id)}
    fach = [d for d in client.devices if d.get("level") in ADVANCED_LEVELS]
    an = next(
        d["id"] for d in fach if d.get("enabled_default", True) and d["type"] != "time_program"
    )
    registry.async_update_entity(je_id[an].entity_id, name="Mein Name")

    alt = umfang_der_anlage(hass, eintrag, HOST)
    hass.config_entries.async_update_entry(eintrag, options=_je_anlage(enable_advanced=False))
    neu = umfang_der_anlage(hass, eintrag, HOST)
    if ueber_neustart:
        stand = {"version": "1", "umfang": alt, "data": {"devices": client.devices}}
        stilllegung.ruhe_vormerken(hass, eintrag, stilllegung.ruhende_aus_stand(stand, neu, "1"))
    else:
        _abwahl_vor_dem_neuladen(hass, eintrag, eintrag.runtime_data, {HOST: alt}, {HOST: neu})
    danach, _, daten = await erkennen(PLUS, "ruhend")
    koordinator = SimpleNamespace(client=danach, data=daten, takt=60, label="Haus", host=HOST)
    eintrag.runtime_data = {"coordinators": {HOST: koordinator}, "umfang": {HOST: neu}}
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {HOST: koordinator})

    ab_werk = {d["id"]: d.get("enabled_default", True) for d in danach.devices}
    nachher = {
        e.unique_id: e for e in er.async_entries_for_config_entry(registry, eintrag.entry_id)
    }
    assert set(nachher) == set(je_id)
    assert nachher[an].name == "Mein Name"
    assert nachher[an].disabled_by is er.RegistryEntryDisabler.INTEGRATION
    for kennung, vorher in je_id.items():
        if vorher.disabled_by is None:
            assert (nachher[kennung].disabled_by is None) is ab_werk[kennung], kennung

    # Wer danach einen einzeln einschaltet, behält ihn über das nächste Laden.
    registry.async_update_entity(nachher[an].entity_id, disabled_by=None)
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {HOST: koordinator})
    assert registry.async_get(nachher[an].entity_id).disabled_by is None
