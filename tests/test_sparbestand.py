"""Sparbestand: Funktionen je Anlage abwählen; ihre Entitäten werden abgeschaltet, nie gelöscht.

Geprüft über den Abgleich beim Laden, den Weg, den jeder Start und jedes Neuladen nimmt.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

TOUCH_2 = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
TOUCH_3 = {"device": "mb6620-TEM/MB6621", "version": "v3.3.0"}
MB6621 = {"device": "MB6621", "version": "0.10.9"}
HOST, ZWEITE = "192.0.2.10", "192.0.2.11"
KLIMA = "SN1-2-0-thermostat"
LAGER = "SN1-0-43-78-0"
KESSEL = "SN1-0-0-7-0"
ABLEITUNG = "SN1-0-23-100-0-heute"


def _koordinator(geraeteinfo=None, praefix="SN1"):
    """Ein eingelesener Koordinator: Heizkreis mit Thermostat, Kessel mit Lagerraum und Ableitung."""
    devices = [
        {"type": "climate", "id": f"{praefix}-2-0-thermostat", "device_id": f"{praefix}-2-0",
         "prefix": "/1/60/2", "enabled_default": True},
        {"type": "temperature", "id": f"{praefix}-0-0-7-0", "oid": "/1/60/0/0/7/0",
         "fct_type": 9, "device_id": f"{praefix}-0", "enabled_default": True},
        {"type": "percent", "id": f"{praefix}-0-43-78-0", "oid": "/1/60/0/43/78/0",
         "fct_type": 9, "device_id": f"{praefix}-0", "enabled_default": True},
        {"type": "zaehler_heute", "id": f"{praefix}-0-23-100-0-heute", "oid": "/1/60/0/23/100/0",
         "fct_type": 9, "device_id": f"{praefix}-0", "enabled_default": True},
    ]  # fmt: skip
    client = SimpleNamespace(
        steuerung_kennung=lambda: f"steuerung-{praefix}",
        _vollstaendig=True,
        ist_touch=False,
        geraeteinfo=dict(TOUCH_2 if geraeteinfo is None else geraeteinfo),
        abgeschaltet=set(),
    )
    return SimpleNamespace(data={"devices": devices, "oids": {}}, client=client, label="Heizhaus")


def _eintrag(hass, optionen=None):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, title="HeatNexus", data={}, options=optionen or {})
    eintrag.add_to_hass(hass)
    return eintrag


def _entitaet(hass, eintrag, kennung, domaene="sensor", disabled_by=None):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    return (
        er.async_get(hass)
        .async_get_or_create(
            domaene, DOMAIN, kennung, config_entry=eintrag, disabled_by=disabled_by
        )
        .entity_id
    )


def _abgleich(hass, eintrag, koordinatoren) -> None:
    from custom_components.heatnexus import stilllegung

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, koordinatoren)


def _zustand(hass, entity_id):
    from homeassistant.helpers import entity_registry as er

    eintrag = er.async_get(hass).async_get(entity_id)
    return None if eintrag is None else eintrag.disabled_by


def _wahl(hass, eintrag, aus, host=HOST):
    optionen = dict(eintrag.options)
    optionen[host] = {**optionen.get(host, {}), "funktionen_aus": aus}
    hass.config_entries.async_update_entry(eintrag, options=optionen)


def test_ohne_thermostat_faellt_die_automatik_mit():
    from custom_components.heatnexus import sparbestand

    assert sparbestand.wirksam(["thermostat"]) == {"thermostat", "automatik"}
    assert sparbestand.wirksam(["befund", "unbekannt"]) == {"befund"}
    assert sparbestand.wahl(["brennstoff", "thermostat", "x"]) == ["thermostat", "brennstoff"]


@pytest.mark.parametrize(
    ("info", "erwartet"),
    [(TOUCH_2, True), (TOUCH_3, False), (MB6621, False), ({}, False), (None, False)],
)
def test_angeboten_nur_am_touch_mit_software_2(info, erwartet):
    from custom_components.heatnexus import sparbestand

    assert sparbestand.angebot(info) is erwartet


def test_das_panel_bekommt_angebot_und_wirksame_wahl():
    from custom_components.heatnexus import sparbestand

    gewaehlt = SimpleNamespace(options={HOST: {"funktionen_aus": ["thermostat"]}})
    assert sparbestand.fuer_das_panel(gewaehlt, HOST, TOUCH_2) == {
        "angebot": True,
        "aus": ["thermostat", "automatik"],
        "gespeichert": ["thermostat"],
    }
    ohne = SimpleNamespace(options={})
    assert sparbestand.fuer_das_panel(ohne, HOST, MB6621) == {
        "angebot": False,
        "aus": [],
        "gespeichert": None,
    }


def test_die_wahl_bleibt_beim_speichern_der_uebrigen_optionen():
    from custom_components.heatnexus import sparbestand

    neu = {"levels": ["info"]}
    sparbestand.behalten({"funktionen_aus": ["befund"], "levels": ["info", "operate"]}, neu)
    assert neu["funktionen_aus"] == ["befund"]
    unberuehrt = {"levels": ["info"]}
    sparbestand.behalten({}, unberuehrt)
    assert "funktionen_aus" not in unberuehrt


def test_gleiche_wirkung_braucht_kein_neuladen():
    from custom_components.heatnexus import sparbestand

    leer = {HOST: {"levels": ["info"]}}
    assert sparbestand.gleich_wirksam(leer, {HOST: {"funktionen_aus": []}})
    assert sparbestand.gleich_wirksam(
        {HOST: {"funktionen_aus": ["thermostat"]}},
        {HOST: {"funktionen_aus": ["thermostat", "automatik"]}},
    )
    assert not sparbestand.gleich_wirksam(leer, {HOST: {"funktionen_aus": ["befund"]}})


def test_abgewaehlte_funktion_wird_abgeschaltet_nicht_geloescht(hass):
    from homeassistant.helpers import entity_registry as er

    eintrag = _eintrag(hass, {HOST: {"funktionen_aus": ["thermostat", "brennstoff"]}})
    klima = _entitaet(hass, eintrag, KLIMA, "climate")
    lager = _entitaet(hass, eintrag, LAGER)
    kessel = _entitaet(hass, eintrag, KESSEL)
    ableitung = _entitaet(hass, eintrag, ABLEITUNG)

    _abgleich(hass, eintrag, {HOST: _koordinator()})

    integration = er.RegistryEntryDisabler.INTEGRATION
    assert _zustand(hass, klima) is integration
    assert _zustand(hass, lager) is integration
    # Kern und gewählter Zusatzwert bleiben, wie sie sind.
    assert _zustand(hass, kessel) is None
    assert _zustand(hass, ableitung) is None


def test_ein_neustart_schaltet_nichts_wieder_ein(hass):
    """C1: Der Abgleich nimmt Abgeschaltetes sonst zurück, weil der Thermostat ab Werk an ist."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import verwaiste

    eintrag = _eintrag(hass, {HOST: {"funktionen_aus": ["thermostat"]}})
    klima = _entitaet(hass, eintrag, KLIMA, "climate")
    koordinatoren = {HOST: _koordinator()}

    _abgleich(hass, eintrag, koordinatoren)
    _abgleich(hass, eintrag, koordinatoren)

    assert _zustand(hass, klima) is er.RegistryEntryDisabler.INTEGRATION
    assert verwaiste.bekannte_kennungen(eintrag, koordinatoren, hass)[KLIMA] is False
    assert verwaiste.finden(hass, eintrag, koordinatoren) == []


def test_wieder_angewaehlt_kommt_nur_das_eigene_zurueck(hass):
    """C15: INTEGRATION des Sparbestands wieder an, eine Abschaltung des Nutzers bleibt."""
    from homeassistant.helpers import entity_registry as er

    integration, nutzer = er.RegistryEntryDisabler.INTEGRATION, er.RegistryEntryDisabler.USER
    eintrag = _eintrag(hass, {HOST: {"funktionen_aus": ["thermostat", "brennstoff"]}})
    klima = _entitaet(hass, eintrag, KLIMA, "climate")
    lager = _entitaet(hass, eintrag, LAGER, disabled_by=nutzer)
    koordinatoren = {HOST: _koordinator()}
    _abgleich(hass, eintrag, koordinatoren)
    assert _zustand(hass, lager) is nutzer

    _wahl(hass, eintrag, [])
    _abgleich(hass, eintrag, koordinatoren)

    assert _zustand(hass, klima) is None
    assert _zustand(hass, lager) is nutzer
    assert not er.async_get(hass).async_get(klima).options.get("heatnexus")
    assert _zustand(hass, klima) is not integration


def test_ab_werk_aus_bleibt_aus_ein_von_hand_eingeschaltetes_kommt_zurueck(hass):
    """Ein ab Werk abgeschalteter Lagerwert, den der Nutzer eingeschaltet hatte, folgt dem Merkmal."""
    from homeassistant.helpers import entity_registry as er

    eintrag = _eintrag(hass, {HOST: {"funktionen_aus": ["brennstoff"]}})
    koordinator = _koordinator()
    koordinator.data["devices"][2]["enabled_default"] = False
    von_hand = _entitaet(hass, eintrag, LAGER)
    koordinatoren = {HOST: koordinator}
    _abgleich(hass, eintrag, koordinatoren)
    assert _zustand(hass, von_hand) is er.RegistryEntryDisabler.INTEGRATION

    _wahl(hass, eintrag, [])
    _abgleich(hass, eintrag, koordinatoren)

    assert _zustand(hass, von_hand) is None


def test_nach_der_wahl_eingeschaltet_bleibt_an(hass):
    """Abgewählte Entitäten bleiben einzeln zuschaltbar: Das Einschalten hält über jedes Neuladen."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import sparbestand

    eintrag = _eintrag(hass, {HOST: {"funktionen_aus": ["thermostat"]}})
    klima = _entitaet(hass, eintrag, KLIMA, "climate")
    koordinatoren = {HOST: _koordinator()}
    _abgleich(hass, eintrag, koordinatoren)
    registry = er.async_get(hass)
    registry.async_update_entity(klima, disabled_by=None)

    _abgleich(hass, eintrag, koordinatoren)
    _abgleich(hass, eintrag, koordinatoren)

    assert _zustand(hass, klima) is None
    assert registry.async_get(klima).options["heatnexus"] == {"sparbestand": "nutzer"}
    assert sparbestand.vom_nutzer_behalten(registry.async_get(klima))
    assert not sparbestand.vom_sparbestand(registry.async_get(klima))

    # Ohne Wahl geht das Merkmal, die Entität bleibt an; eine neue Wahl schaltet wieder ab.
    _wahl(hass, eintrag, [])
    _abgleich(hass, eintrag, koordinatoren)
    assert _zustand(hass, klima) is None
    assert not registry.async_get(klima).options.get("heatnexus")
    _wahl(hass, eintrag, ["thermostat"])
    _abgleich(hass, eintrag, koordinatoren)
    assert _zustand(hass, klima) is er.RegistryEntryDisabler.INTEGRATION


def test_rediscover_wiederkehrendes_bleibt_im_sparbestand_aus(hass):
    """C14: Eine wieder dazugewählte Ebene oder eine zurückkehrende Waise steht auf INTEGRATION.

    Gehört sie zu einer abgewählten Funktion, bleibt sie aus, bis die Wahl zurückgenommen ist.
    """
    from homeassistant.helpers import entity_registry as er

    integration = er.RegistryEntryDisabler.INTEGRATION
    eintrag = _eintrag(hass, {HOST: {"funktionen_aus": ["brennstoff"]}})
    lager = _entitaet(hass, eintrag, LAGER, disabled_by=integration)
    kessel = _entitaet(hass, eintrag, KESSEL, disabled_by=integration)
    koordinatoren = {HOST: _koordinator()}

    _abgleich(hass, eintrag, koordinatoren)
    assert _zustand(hass, lager) is integration
    assert _zustand(hass, kessel) is None

    _wahl(hass, eintrag, [])
    _abgleich(hass, eintrag, koordinatoren)
    assert _zustand(hass, lager) is None


@pytest.mark.parametrize(("aus", "erwartet"), [(["thermostat"], "integration"), (["befund"], None)])
def test_rediscover_neue_module_folgen_der_wahl(hass, aus, erwartet):
    """C14: Ein neuer Heizkreis nach `rediscover` folgt der Wahl wie die vorhandenen."""
    eintrag = _eintrag(hass, {HOST: {"funktionen_aus": aus}})
    koordinator = _koordinator()
    koordinator.data["devices"].append(
        {"type": "climate", "id": "SN1-3-0-thermostat", "device_id": "SN1-3-0",
         "prefix": "/1/60/3", "enabled_default": True}
    )  # fmt: skip
    neu = _entitaet(hass, eintrag, "SN1-3-0-thermostat", "climate")

    _abgleich(hass, eintrag, {HOST: koordinator})

    assert _zustand(hass, neu) == erwartet


def _automatik_an(hass, eintrag, *kreise: str) -> None:
    from custom_components.heatnexus.automatik.verwaltung import verwaltung_holen

    for kreis in kreise:
        verwaltung_holen(hass)._daten["heizkreise"][kreis] = {
            "konfig": {"entry_id": eintrag.entry_id}
        }


def test_ohne_automatik_an_allen_kreisen_gehen_die_systemwerte_mit(hass):
    """Die System-Entitäten der Automatik gehen erst, wenn sie an keinem Kreis mehr gewählt ist."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.automatik.verwaltung import system_unique_id, unique_id

    eintrag = _eintrag(hass, {HOST: {"funktionen_aus": ["automatik"]}})
    _automatik_an(hass, eintrag, "SN1-2-0", "SN2-2-0")
    status = _entitaet(hass, eintrag, system_unique_id(eintrag.entry_id, "status"))
    hier = _entitaet(hass, eintrag, unique_id("SN1-2-0", "zustand"))
    zwei = {HOST: _koordinator(), ZWEITE: _koordinator(praefix="SN2")}
    integration = er.RegistryEntryDisabler.INTEGRATION

    _abgleich(hass, eintrag, zwei)
    assert _zustand(hass, hier) is integration
    assert _zustand(hass, status) is None

    _wahl(hass, eintrag, ["automatik"], host=ZWEITE)
    _abgleich(hass, eintrag, zwei)
    assert _zustand(hass, status) is integration

    _wahl(hass, eintrag, [], host=ZWEITE)
    _abgleich(hass, eintrag, zwei)
    assert _zustand(hass, status) is None
    assert _zustand(hass, hier) is integration


def test_nur_die_anlage_mit_der_wahl_ist_betroffen(hass):
    """C15: Ein Eintrag mit Touch und MB6621 – die Option gilt je Anlage."""
    from homeassistant.helpers import entity_registry as er

    eintrag = _eintrag(hass, {HOST: {"funktionen_aus": ["thermostat"]}})
    hier = _entitaet(hass, eintrag, KLIMA, "climate")
    dort = _entitaet(hass, eintrag, "SN2-2-0-thermostat", "climate")

    _abgleich(hass, eintrag, {HOST: _koordinator(), ZWEITE: _koordinator(MB6621, praefix="SN2")})

    assert _zustand(hass, hier) is er.RegistryEntryDisabler.INTEGRATION
    assert _zustand(hass, dort) is None


def _hinweise(hass, eintrag) -> set[str]:
    """Die Hinweise des Sparbestands, ohne Eintrag und Adresse in der Kennung."""
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.hinweise import hinweis_kennung

    arten = ("sparbestand_angebot", "sparbestand_ohne_touch")
    offen = {k for d, k in ir.async_get(hass).issues if d == "heatnexus"}
    bekannt = {hinweis_kennung(art, HOST, eintrag.entry_id): art for art in arten}
    return {bekannt[k] for k in offen}


@pytest.mark.parametrize(
    ("info", "optionen", "erwartet"),
    [
        (TOUCH_2, {}, {"sparbestand_angebot"}),
        (TOUCH_2, {HOST: {"funktionen_aus": []}}, set()),
        (TOUCH_2, {HOST: {"funktionen_aus": ["befund"]}}, set()),
        (TOUCH_3, {}, set()),
        (MB6621, {}, set()),
        # Hinter einem Router ohne Auskunft: kein Angebot.
        ({}, {}, set()),
        # Getauscht gegen MB6621: Die Wahl bleibt und wirkt, der Hinweis sagt, dass sie dort nichts bringt.
        (MB6621, {HOST: {"funktionen_aus": ["befund"]}}, {"sparbestand_ohne_touch"}),
        ({}, {HOST: {"funktionen_aus": ["befund"]}}, set()),
    ],
)
def test_hinweise(hass, info, optionen, erwartet):
    from custom_components.heatnexus import sparbestand

    eintrag = _eintrag(hass, optionen)
    sparbestand.hinweise_pflegen(hass, eintrag, {HOST: _koordinator(info)})
    assert _hinweise(hass, eintrag) == erwartet


def test_das_angebot_geht_mit_der_wahl(hass):
    from custom_components.heatnexus import sparbestand

    eintrag = _eintrag(hass)
    koordinatoren = {HOST: _koordinator()}
    sparbestand.hinweise_pflegen(hass, eintrag, koordinatoren)
    assert _hinweise(hass, eintrag) == {"sparbestand_angebot"}
    _wahl(hass, eintrag, [])
    sparbestand.hinweise_pflegen(hass, eintrag, koordinatoren)
    assert _hinweise(hass, eintrag) == set()


def test_die_befund_entitaeten_gehen_mit_dem_befund(hass):
    """Der Kessel mit Startzähler trägt Befund-Sensoren; die Pflege gehört zum Kern."""
    from custom_components.heatnexus import sparbestand

    koordinator = _koordinator()
    koordinator.data["devices"].append(
        {"type": "counter", "id": "SN1-0-2-80-0", "oid": "/1/60/0/2/80/0", "fct_type": 9,
         "device_id": "SN1-0", "enabled_default": True}
    )  # fmt: skip
    eintrag = _eintrag(hass)
    befund = sparbestand.kennungen(hass, eintrag, koordinator, ["befund"])
    assert "SN1-0-befund-laufzeit" in befund
    assert not any("pflege" in k for k in befund)
    assert KLIMA not in befund
