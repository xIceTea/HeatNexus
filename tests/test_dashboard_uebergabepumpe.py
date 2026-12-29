"""Die Übergabepumpe eines Nebengebäudes: Der Puffer zeigt die Pumpe der Primärsteuerung.

Steuerungen aus Abzug und Registrierung, wie `anlagen_lesen` sie liest; geprüft wird,
welche Entität Laufrad, „lädt“ und Dashboard-Kachel bekommen.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from .anlagenkatalog import HOST, Nachspiel
from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import WindhagerHttpClient
    from custom_components.heatnexus.const import (
        CONF_PANEL,
        CONF_QUELLEN,
        CONF_SYSTEMS,
        DOMAIN,
    )
    from custom_components.heatnexus.registrierung import uebergeordnet

HOST_2 = "192.0.2.77"

# Je Modul der Funktionstyp und seine Datenpunkte mit Wert.
KESSEL = (25, {"0/7": "70"})
PTS = (20, {"0/22": "45", "0/95": "55"})
PWA = (20, {"0/95": "55"})
PUFFER = (16, {"21/65": "60", "21/66": "40", "1/22": "30"})
HEIZKREIS = (14, {"1/20": "30", "0/1": "21"})
ERZEUGERPUMPE = (24, {"58/12": "1"})

KESSELHAUS = [PTS, PUFFER, KESSEL]
NEBENGEBAEUDE = [PWA, HEIZKREIS, PUFFER]


def _entity_id(kennung: str) -> str:
    return "sensor." + kennung.replace("-", "_").lower()


def _kennung(steuerung: int, platz: int, adresse: str) -> str:
    return f"S{steuerung}M{platz}-0-{adresse.replace('/', '-')}-0"


def _eintrag(hass, *steuerungen, quellen=None, erste: int = 1, ausstehend=()):
    """Ein Config-Eintrag mit seinen Steuerungen in Registrierung, Abzug und Zuständen."""
    hosts = [f"192.0.2.{erste + n}" for n in range(len(steuerungen))]
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={CONF_SYSTEMS: [{"host": h, "label": h} for h in hosts]},
        options={hosts[-1]: {CONF_QUELLEN: quellen or []}},
    )
    eintrag.add_to_hass(hass)
    geraete, register = dr.async_get(hass), er.async_get(hass)
    koordinatoren = {}
    for nummer, (host, module) in enumerate(zip(hosts, steuerungen, strict=True), erste):
        geraete.async_get_or_create(
            config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, f"S{nummer}")}, name=host
        )
        beschreibungen = []
        for platz, (fct, werte) in enumerate(module):
            geraet = geraete.async_get_or_create(
                config_entry_id=eintrag.entry_id,
                identifiers={(DOMAIN, f"S{nummer}M{platz}-0")},
                **uebergeordnet(hass, f"S{nummer}", eintrag.entry_id),
                name=f"Modul {platz}",
            )
            for adresse, wert in werte.items():
                kennung = _kennung(nummer, platz, adresse)
                register.async_get_or_create(
                    "sensor",
                    DOMAIN,
                    kennung,
                    config_entry=eintrag,
                    device_id=geraet.id,
                    suggested_object_id=_entity_id(kennung).split(".")[1],
                    original_name=adresse,
                )
                hass.states.async_set(_entity_id(kennung), wert)
                beschreibungen.append(
                    {
                        "id": kennung,
                        "device_id": f"S{nummer}M{platz}-0",
                        "fct_type": fct,
                        "oid": f"/1/{platz + 14}/0/{adresse}/0",
                        "type": "sensor",
                    }
                )
        koordinatoren[host] = SimpleNamespace(
            host=host,
            label=host,
            client=SimpleNamespace(steuerung_kennung=lambda n=nummer: f"S{n}", geraeteklasse={}),
            data={"devices": beschreibungen},
        )
    eintrag.runtime_data = {"coordinators": koordinatoren, "ausstehend": set(ausstehend)}
    return eintrag


def _anzeige(hass, steuerung: int, platz: int, benutzer=None) -> dict[str, str | None]:
    """Welche Entität Laufrad, „lädt“ und Kachel des Puffers auf diesem Platz tragen."""
    from custom_components.heatnexus.dashboard.anlagen import anlagen_lesen
    from custom_components.heatnexus.dashboard.kacheln import teilkarten
    from custom_components.heatnexus.schema import schaubild_nutzdaten

    puffer = f"S{steuerung}M{platz}-0"
    for anlage in anlagen_lesen(hass, benutzer):
        for teil in anlage["teile"]:
            if teil["kennung"] != puffer:
                continue
            bild = schaubild_nutzdaten({**anlage, "teile": [teil]})
            [karte] = teilkarten(teil)
            return {
                "rad": bild["schema_pumpen"][0]["entity"],
                "laedt": bild["schema_speicher"][0]["laden"],
                "kachel": next(
                    (z["entity"] for z in karte["neben"] if z["name"] == "Ladepumpe"), None
                ),
            }
    raise AssertionError(puffer)


def _alle(kennung: str) -> dict[str, str]:
    return dict.fromkeys(("rad", "laedt", "kachel"), _entity_id(kennung))


DREHZAHL = "S1M0-0-0-22-0"
EIGENE = "S2M2-0-1-22-0"


async def test_der_puffer_im_nebengebaeude_zeigt_die_pumpe_der_primaersteuerung(hass):
    """Nicht `1/22` WE-Pumpe: Die sagt nur, dass das Modul laden möchte."""
    _eintrag(hass, KESSELHAUS, NEBENGEBAEUDE)
    assert _anzeige(hass, 2, 2) == _alle(DREHZAHL)


async def test_der_puffer_der_primaersteuerung_behaelt_seine_ladepumpe(hass):
    _eintrag(hass, KESSELHAUS, NEBENGEBAEUDE)
    assert _anzeige(hass, 1, 1) == _alle("S1M1-0-1-22-0")


async def test_ohne_wert_der_primaersteuerung_springt_nichts_auf_die_eigene_pumpe(hass):
    """Die Kachel lässt die Zeile weg wie jeden Nebenwert ohne Wert."""
    _eintrag(hass, KESSELHAUS, NEBENGEBAEUDE)
    hass.states.async_set(_entity_id(DREHZAHL), "unavailable")
    assert _anzeige(hass, 2, 2) == {**_alle(DREHZAHL), "kachel": None}


# ---------------------------------------------------------------------------
# Trifft eine Bedingung nicht zu, bleibt der Wert des eigenen Moduls.
# ---------------------------------------------------------------------------
async def test_eine_steuerung_allein_bleibt_bei_ihrer_pumpe(hass):
    _eintrag(hass, KESSELHAUS)
    assert _anzeige(hass, 1, 1) == _alle("S1M1-0-1-22-0")


async def test_das_nebengebaeude_allein_bleibt_bei_seiner_pumpe(hass):
    _eintrag(hass, NEBENGEBAEUDE)
    assert _anzeige(hass, 1, 2) == _alle("S1M2-0-1-22-0")


@pytest.mark.parametrize("abgeschaltet", [False, True])
async def test_bei_zwei_pumpenmodulen_wird_nicht_geraten(hass, abgeschaltet):
    """Auch ein abgeschaltetes Modul zählt: Die Pumpe könnte an ihm hängen."""
    _eintrag(hass, [*KESSELHAUS, PTS], NEBENGEBAEUDE)
    if abgeschaltet:
        _abschalten(hass, "S1M3-0-0-22-0")
    assert _anzeige(hass, 2, 2) == _alle(EIGENE)


@pytest.mark.parametrize("weitere", [NEBENGEBAEUDE, [HEIZKREIS]])
async def test_bei_zwei_steuerungen_ohne_kessel_wird_nicht_geraten(hass, weitere):
    _eintrag(hass, KESSELHAUS, NEBENGEBAEUDE, weitere)
    assert _anzeige(hass, 2, 2) == _alle(EIGENE)


@pytest.mark.parametrize("erzeuger", [KESSEL, (27, {"50/70": "1"}), ERZEUGERPUMPE])
async def test_ein_eigener_waermeerzeuger_laedt_selbst(hass, erzeuger):
    _eintrag(hass, KESSELHAUS, [*NEBENGEBAEUDE, erzeuger])
    assert _anzeige(hass, 2, 2) == _alle(EIGENE)


@pytest.mark.parametrize("art", ["kessel", "waermepumpe"])
async def test_ein_angelegter_waermeerzeuger_laedt_selbst(hass, art):
    from custom_components.heatnexus import async_migrate_entry

    quelle = {
        "id": "q1",
        "name": "Eigener Erzeuger",
        "art": art,
        "bedingung": {"art": "zustand", "quelle": "binary_sensor.ofen"},
    }
    eintrag = _eintrag(hass, KESSELHAUS, NEBENGEBAEUDE, quellen=[quelle])
    await async_migrate_entry(hass, eintrag)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "S2-waermequelle-q1")},
        **uebergeordnet(hass, "S2", eintrag.entry_id),
        name="Eigener Erzeuger",
    )
    assert geraet.via_device_id
    assert _anzeige(hass, 2, 2) == _alle(EIGENE)


async def test_zwei_getrennte_eintraege_bleiben_getrennt(hass):
    _eintrag(hass, KESSELHAUS)
    _eintrag(hass, NEBENGEBAEUDE, erste=2)
    assert _anzeige(hass, 2, 2) == _alle(EIGENE)


def _abschalten(hass, kennung: str) -> None:
    er.async_get(hass).async_update_entity(
        _entity_id(kennung), disabled_by=er.RegistryEntryDisabler.USER
    )


async def test_eine_abgeschaltete_drehzahl_zaehlt_nicht(hass):
    _eintrag(hass, KESSELHAUS, NEBENGEBAEUDE)
    _abschalten(hass, DREHZAHL)
    assert _anzeige(hass, 2, 2) == _alle(EIGENE)


async def test_eine_gesperrte_drehzahl_erscheint_nicht(hass):
    """Wer die Entität nicht lesen darf, bekommt sie auch hier nicht genannt."""
    _eintrag(hass, KESSELHAUS, NEBENGEBAEUDE)
    benutzer = SimpleNamespace(
        is_admin=False,
        permissions=SimpleNamespace(
            check_entity=lambda entity_id, _recht: entity_id != _entity_id(DREHZAHL)
        ),
    )
    assert _anzeige(hass, 2, 2, benutzer) == _alle(EIGENE)
    assert _anzeige(hass, 2, 2) == _alle(DREHZAHL)


async def test_fehlt_noch_eine_steuerung_wird_nicht_geraten(hass):
    _eintrag(hass, KESSELHAUS, NEBENGEBAEUDE, ausstehend={"192.0.2.9"})
    assert _anzeige(hass, 2, 2) == _alle(EIGENE)


async def test_ein_zweiter_puffer_im_nebengebaeude_laesst_die_zuordnung_offen(hass):
    _eintrag(hass, KESSELHAUS, [*NEBENGEBAEUDE, PUFFER])
    assert _anzeige(hass, 2, 2) == _alle(EIGENE)


# ---------------------------------------------------------------------------
# Zwei Testanlagen in einem Eintrag, durch die volle Einrichtung.
# ---------------------------------------------------------------------------
def _client(host, *args, **kwargs):
    """Der Client einer Testanlage; das Nachspiel kennt nur `HOST`."""
    client = WindhagerHttpClient(host, *args, **kwargs)
    Nachspiel("uml-puffer" if host == HOST_2 else "purowin-uml-puffer").einsetzen(client)
    lesen = client._get
    client._get = lambda url, semaphore=None, **_: lesen(url.replace(HOST_2, HOST), semaphore)
    return client


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_panel_und_karte_zeigen_dieselbe_pumpe(hass):
    from custom_components.heatnexus.karte import kartendaten
    from custom_components.heatnexus.panel import panel_daten

    from .test_anlagenkatalog_ha import _abbauen

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={
            "name": "Verbund",
            CONF_SYSTEMS: [
                {"host": HOST, "password": "x", "label": "Kesselhaus"},
                {"host": HOST_2, "password": "x", "label": "Nebengebäude"},
            ],
        },
        options={CONF_PANEL: True},
    )
    eintrag.add_to_hass(hass)
    with patch("custom_components.heatnexus.WindhagerHttpClient", _client):
        assert await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    try:
        register = er.async_get(hass)
        drehzahl = register.async_get_entity_id("sensor", DOMAIN, "KAT01N014-0-0-22-0")
        panel = {a["name"]: a for a in panel_daten(hass)["anlagen"]}
        karte = {a["name"]: a for a in kartendaten(hass)}
        assert [s["laden"] for s in panel["Nebengebäude"]["schema_speicher"]] == [drehzahl]
        assert drehzahl in [p["entity"] for p in panel["Nebengebäude"]["schema_pumpen"]]
        assert [u["entity"] for u in panel["Kesselhaus"]["schema_uebergabe"]] == [drehzahl]
        for name, anlage in panel.items():
            for feld in ("schema_pumpen", "schema_speicher", "schema_uebergabe", "schema_lampen"):
                assert karte[name][feld] == anlage[feld], (name, feld)
    finally:
        await _abbauen(hass, eintrag)
