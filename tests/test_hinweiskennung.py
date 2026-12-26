"""Reparaturhinweise tragen weder Adresse noch Seriennummer; ignorierte bleiben ignoriert."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re

import pytest

from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

if not ha_fehlt():
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import (
        energy_pilot,
        hinweise,
        hybridpreis,
        repairs,
        sparbestand,
        stromtarif_takt,
    )
    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.coordinator import stoerung_melden
    from custom_components.heatnexus.erkennungsstand import anlagenname

HOST = "192.0.2.10"
SERIE = "0702aa000001-0"
PAKET = Path(__file__).parent.parent / "custom_components" / "heatnexus"


def _anlegen(hass, kennung: str, art: str, ignoriert: bool = False, **angaben) -> None:
    ir.async_create_issue(
        hass,
        DOMAIN,
        kennung,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=art,
        **angaben,
    )
    if ignoriert:
        ir.async_ignore_issue(hass, DOMAIN, kennung, True)


def _export(hass) -> str:
    """Die Hinweise, wie Home Assistant sie an den Diagnose-Download hängt."""
    return json.dumps([h.to_json() for h in ir.async_get(hass).issues.values()], default=str)


@pytest.fixture
def eintrag(hass):
    from homeassistant.config_entries import ConfigEntryDisabler
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    # Deaktiviert, denn die Einrichtung der Anlage nähme einzelne Hinweise selbst zurück.
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SYSTEMS: [{"host": HOST, "label": HOST, "password": "x"}]},
        disabled_by=ConfigEntryDisabler.USER,
    )
    eintrag.add_to_hass(hass)
    return eintrag


async def test_beim_laden_verschwinden_adresse_und_seriennummer(
    hass, eintrag, enable_custom_integrations
):
    """Jede Art zieht um; was ignoriert war, bleibt es, und nur das."""
    from homeassistant.setup import async_setup_component

    alt = {
        art: f"{art}_{eintrag.entry_id}_{SERIE if art.startswith('hybridpreis') else HOST}"
        for art in repairs.MIT_EINTRAG
    } | {art: f"{art}_{SERIE}" for art in repairs.OHNE_EINTRAG}
    ignoriert = set(list(alt)[::2])
    for art, kennung in alt.items():
        _anlegen(hass, kennung, art, art in ignoriert)
    fremd = f"verwaiste_entitaeten_{eintrag.entry_id}"
    _anlegen(hass, fremd, "verwaiste_entitaeten")

    assert await async_setup_component(hass, DOMAIN, {})

    register = ir.async_get(hass)
    assert HOST not in _export(hass) and SERIE not in _export(hass)
    assert len(register.issues) == len(alt) + 1
    assert register.async_get_issue(DOMAIN, fremd) is not None
    for art in alt:
        merkmal = SERIE if art.startswith(("hybridpreis", *repairs.OHNE_EINTRAG)) else HOST
        entry_id = eintrag.entry_id if art in repairs.MIT_EINTRAG else ""
        hinweis = register.async_get_issue(DOMAIN, hinweise.hinweis_kennung(art, merkmal, entry_id))
        assert hinweis.issue_id != alt[art] and hinweis.translation_key == art
        assert bool(hinweis.dismissed_version) is (art in ignoriert)


async def test_die_umstellung_ueberlebt_einen_neustart(hass, eintrag, hass_storage):
    """Im Speicher steht nur noch die neue Kennung, samt der Entscheidung des Nutzers."""
    from pytest_homeassistant_custom_component.common import flush_store

    _anlegen(hass, f"moduluhren_{eintrag.entry_id}_{HOST}", "moduluhren", True)
    await repairs.kennungen_umstellen(hass)
    await repairs.kennungen_umstellen(hass)
    register = ir.async_get(hass)
    await flush_store(register._store)
    [gespeichert] = hass_storage[ir.STORAGE_KEY]["data"]["issues"]
    kennung = hinweise.hinweis_kennung("moduluhren", HOST, eintrag.entry_id)
    assert gespeichert["issue_id"] == kennung and gespeichert["dismissed_version"]


async def test_eine_alte_wahl_gilt_auch_neben_der_neuen_kennung(hass, eintrag):
    await hinweise.schluessel_laden(hass)
    neu = hinweise.hinweis_kennung("moduluhren", HOST, eintrag.entry_id)
    _anlegen(hass, neu, "moduluhren")
    _anlegen(hass, f"moduluhren_{eintrag.entry_id}_{HOST}", "moduluhren", True)
    await repairs.kennungen_umstellen(hass)
    [hinweis] = ir.async_get(hass).issues.values()
    assert hinweis.issue_id == neu and hinweis.dismissed_version


async def test_eine_neue_kennung_gilt_nicht_als_alte(hass, eintrag):
    """„protokoll_dringend“ beginnt mit „protokoll“; die Umstellung lässt die neue Kennung trotzdem stehen."""
    await hinweise.schluessel_laden(hass)
    neu = {hinweise.hinweis_kennung(art, HOST, eintrag.entry_id) for art in repairs.MIT_EINTRAG}
    neu |= {hinweise.hinweis_kennung(art, SERIE) for art in repairs.OHNE_EINTRAG}
    for kennung in neu:
        _anlegen(hass, kennung, "moduluhren", True)
    await repairs.kennungen_umstellen(hass)
    register = ir.async_get(hass)
    assert {kennung for _, kennung in register.issues} == neu
    assert all(hinweis.dismissed_version for hinweis in register.issues.values())


async def test_der_text_bleibender_hinweise_nennt_die_adresse_nicht(hass, eintrag):
    """Eine Steuerung ohne eigene Bezeichnung heißt nach ihrer Adresse."""
    _anlegen(
        hass,
        f"stumme_teile_{eintrag.entry_id}_{HOST}",
        "stumme_teile",
        is_persistent=True,
        translation_placeholders={"anlage": HOST, "teile": "BioWIN"},
    )
    await repairs.kennungen_umstellen(hass)
    [hinweis] = ir.async_get(hass).issues.values()
    name = anlagenname(hass, eintrag, HOST)
    assert hinweis.translation_placeholders == {"anlage": name, "teile": "BioWIN"}
    assert HOST not in _export(hass) and name.endswith("1")


async def test_ein_geheimer_schluessel_steckt_in_der_kennung(hass, monkeypatch, hass_storage):
    """Ohne ihn ließen sich private Adressen durchprobieren; nach einem Neustart ist er derselbe."""
    monkeypatch.setattr(hinweise, "_schluessel", b"")
    ohne = hinweise.hinweis_kennung("moduluhren", HOST, "e1")
    await hinweise.schluessel_laden(hass)
    mit = hinweise.hinweis_kennung("moduluhren", HOST, "e1")
    assert mit != ohne
    monkeypatch.setattr(hinweise, "_schluessel", b"")
    await hinweise.schluessel_laden(hass)
    assert hinweise.hinweis_kennung("moduluhren", HOST, "e1") == mit


async def test_ein_nie_geladener_eintrag_nimmt_seine_alten_hinweise_mit(hass, eintrag):
    """Ist jeder Eintrag deaktiviert, zieht erst das Löschen die alten Kennungen um."""
    from custom_components.heatnexus import async_remove_entry
    from custom_components.heatnexus.automatik.verwaltung import verwaltung_holen

    verwaltung = verwaltung_holen(hass)
    await verwaltung.laden()
    konfig = {"entry_id": eintrag.entry_id}
    verwaltung._daten["heizkreise"][SERIE] = {"konfig": konfig, "zustand": {}}
    _anlegen(hass, f"moduluhren_{eintrag.entry_id}_{HOST}", "moduluhren")
    _anlegen(hass, f"automatik_ruecknahme_{SERIE}", "automatik_ruecknahme", is_persistent=True)
    await async_remove_entry(hass, eintrag)
    assert not ir.async_get(hass).issues


async def test_der_hinweis_zum_alten_tarif_nennt_die_anlage(hass, eintrag):
    """Seine Kennung trägt die Seriennummer, der Text die Adresse, auch als Hostname."""
    daten = {CONF_SYSTEMS: [{"host": "kessel.lan", "label": "kessel.lan", "password": "x"}]}
    hass.config_entries.async_update_entry(eintrag, data=daten)
    _anlegen(
        hass,
        f"hybridpreis_alter_tarif_{eintrag.entry_id}_{SERIE}",
        "hybridpreis_alter_tarif",
        is_persistent=True,
        translation_placeholders={"anlage": "kessel.lan", "tarif": "1", "preis": "0.35"},
    )
    await repairs.kennungen_umstellen(hass)
    [hinweis] = ir.async_get(hass).issues.values()
    assert hinweis.translation_placeholders["anlage"] == anlagenname(hass, eintrag, "kessel.lan")
    assert "kessel.lan" not in _export(hass)


def test_jede_art_steht_in_der_umstellung():
    """Eine neue Art braucht einen Platz in den Listen, sonst räumt niemand sie auf."""
    arten = {
        art
        for datei in PAKET.rglob("*.py")
        for art in re.findall(r'hinweis_kennung\(\s*"(\w+)"', datei.read_text(encoding="utf-8"))
    }
    assert len(arten) > 10
    arten |= {energy_pilot.HINWEIS, hybridpreis.HINWEIS, stromtarif_takt.HINWEIS}
    arten |= {sparbestand.HINWEIS_ANGEBOT, sparbestand.HINWEIS_OHNE_TOUCH}
    assert arten <= {*repairs.MIT_EINTRAG, *repairs.OHNE_EINTRAG}


# Der Eingriff steht noch an der Steuerung, auch wenn der Eintrag deaktiviert oder gelöscht ist.
BLEIBEN_SICHTBAR = {
    "automatik/laufzeit.py",
    "automatik/verwaltung.py:automatik_ruecknahme",
    "automatik/verwaltung.py:automatik_start",
    "climate.py:ruecksprung_gescheitert",
    "hybridpreis.py:HINWEIS",
}


def _hinweise_ohne_bezug() -> set[str]:
    """Alle Aufrufe von `async_create_issue`, die den Eintrag nicht nennen."""
    gefunden = set()
    for datei in PAKET.rglob("*.py"):
        for aufruf in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if not isinstance(aufruf, ast.Call) or "async_create_issue" not in ast.unparse(
                aufruf.func
            ):
                continue
            angaben = {a.arg: ast.unparse(a.value) for a in aufruf.keywords if a.arg}
            if any("eintragsbezug(" in ast.unparse(a.value) for a in aufruf.keywords if not a.arg):
                continue
            stelle = datei.relative_to(PAKET).as_posix()
            text = angaben["translation_key"].strip("'")
            gefunden.add(stelle if text == "schluessel" else f"{stelle}:{text}")
    return gefunden


def test_jeder_hinweis_nennt_seinen_eintrag():
    assert _hinweise_ohne_bezug() == BLEIBEN_SICHTBAR


async def test_der_bezug_nennt_nur_einen_vorhandenen_eintrag(hass, eintrag, monkeypatch):
    """Ein Hinweis zu einem unbekannten Eintrag wäre für Home Assistant ein Fehler."""
    monkeypatch.setattr(hinweise, "_MIT_EINTRAGSBEZUG", True)
    assert hinweise.eintragsbezug(hass, eintrag.entry_id) == {"config_entry_id": eintrag.entry_id}
    assert hinweise.eintragsbezug(hass, "unbekannt") == {}
    monkeypatch.setattr(hinweise, "_MIT_EINTRAGSBEZUG", False)
    assert hinweise.eintragsbezug(hass, eintrag.entry_id) == {}


async def test_ein_deaktivierter_eintrag_blendet_seine_meldung_aus(hass, eintrag):
    register = ir.async_get(hass)
    if not hasattr(register, "async_is_hidden"):
        pytest.skip("Erst ab Home Assistant 2026.11")
    stoerung_melden(hass, eintrag, HOST, "Anlage", "keine Antwort")
    kennung = hinweise.hinweis_kennung("nicht_erreichbar", HOST, eintrag.entry_id)
    assert register.async_is_hidden(register.async_get_issue(DOMAIN, kennung))
