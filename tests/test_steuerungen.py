"""Steuerungen eines Eintrags nachträglich entfernen.

Geprüft wird, dass genau die eine Steuerung mit allem, was an ihr hängt,
verschwindet und die übrigen unberührt bleiben.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

A, B = "192.0.2.10", "192.0.2.20"


def _koordinator(hass, eintrag, host: str, kennung: str):
    return SimpleNamespace(
        host=host,
        entry=eintrag,
        hass=hass,
        client=SimpleNamespace(steuerung_kennung=lambda: kennung),
    )


@pytest.fixture
async def anlage(hass):
    from homeassistant.config_entries import ConfigSubentry
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers.storage import Store
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.automatik.verwaltung import verwaltung_holen
    from custom_components.heatnexus.const import CONF_LABEL, CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.erkennungsstand import store_key
    from custom_components.heatnexus.registrierung import uebergeordnet

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        unique_id="sna-snb",
        data={
            CONF_SYSTEMS: [
                {"host": A, CONF_LABEL: "Kesselhaus", "kennung": "sna"},
                {"host": B, CONF_LABEL: "Nebengebäude", "kennung": "snb"},
            ]
        },
        options={A: {"levels": ["info"]}, B: {"levels": ["info", "operate"]}, "sprache": "de"},
    )
    eintrag.add_to_hass(hass)
    hass.config_entries.async_add_subentry(
        eintrag,
        ConfigSubentry(
            data={"host": A, "id": "q1", "art": "solar"},
            subentry_type="waermequelle",
            title="Solaranlage",
            unique_id="q1",
        ),
    )
    geraete, entitaeten = dr.async_get(hass), er.async_get(hass)
    for kennung, name in (("steuerung-sna", "Kesselhaus"), ("steuerung-snb", "Nebengebäude")):
        geraete.async_get_or_create(
            config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, kennung)}, name=name
        )
    for kreis, steuerung in (("hk-a", "steuerung-sna"), ("hk-b", "steuerung-snb")):
        geraet = geraete.async_get_or_create(
            config_entry_id=eintrag.entry_id,
            identifiers={(DOMAIN, kreis)},
            name=f"Heizkreis {kreis[-1].upper()}",
            **uebergeordnet(hass, steuerung, eintrag.entry_id),
        )
        entitaeten.async_get_or_create(
            "sensor", DOMAIN, f"{kreis}-vorlauf", config_entry=eintrag, device_id=geraet.id
        )
    eintrag.runtime_data = {
        "coordinators": {
            A: _koordinator(hass, eintrag, A, "steuerung-sna"),
            B: _koordinator(hass, eintrag, B, "steuerung-snb"),
        }
    }
    verwaltung = verwaltung_holen(hass)
    await verwaltung.laden()
    for kreis in ("hk-a", "hk-b"):
        verwaltung._daten["heizkreise"][kreis] = {
            "konfig": {"entry_id": eintrag.entry_id, "heizkreis": kreis}
        }
    await Store(hass, 1, store_key(eintrag, A)).async_save({"devices": []})
    return eintrag, verwaltung


async def test_folgen_nennen_automatik_und_waermequelle(hass, anlage):
    from custom_components.heatnexus import steuerungen

    eintrag, _ = anlage
    folgen = await steuerungen.folgen(hass, eintrag, A)

    assert folgen.geraete == 2
    assert folgen.automatiken == ["Heizkreis A"]
    assert folgen.quellen == ["Solaranlage"]


async def test_entfernen_raeumt_nur_die_eine_steuerung_ab(hass, anlage):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers.storage import Store

    from custom_components.heatnexus import steuerungen
    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.erkennungsstand import store_key
    from custom_components.heatnexus.registrierung import geraet_suchen

    eintrag, verwaltung = anlage
    await steuerungen.entfernen(hass, eintrag, A)
    await hass.async_block_till_done()

    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [B]
    assert A not in eintrag.options and B in eintrag.options
    assert eintrag.options["sprache"] == "de"
    assert eintrag.unique_id == "snb"
    geraete, eid = dr.async_get(hass), eintrag.entry_id
    assert geraet_suchen(geraete, "steuerung-sna", eid) is None
    assert geraet_suchen(geraete, "hk-a", eid) is None
    assert geraet_suchen(geraete, "hk-b", eid) is not None
    entitaeten = er.async_get(hass)
    assert entitaeten.async_get_entity_id("sensor", DOMAIN, "hk-a-vorlauf") is None
    assert entitaeten.async_get_entity_id("sensor", DOMAIN, "hk-b-vorlauf") is not None
    assert verwaltung.konfig("hk-a") is None and verwaltung.konfig("hk-b") is not None
    assert not [s for s in eintrag.subentries.values() if s.subentry_type == "waermequelle"]
    assert await Store(hass, 1, store_key(eintrag, A)).async_load() is None


async def test_entfernen_loescht_den_zaehler_des_zugriffsprotokolls(hass, anlage, hass_storage):
    from homeassistant.helpers.storage import Store

    from custom_components.heatnexus import protokoll, steuerungen

    eintrag, _ = anlage
    for host in (A, B):
        await Store(
            hass, protokoll.STORE_VERSION, protokoll.store_key(eintrag.entry_id, host)
        ).async_save({"anfragen": 5, "seit": "2026-11-01T00:00:00+00:00"})
    await steuerungen.entfernen(hass, eintrag, A)
    await hass.async_block_till_done()

    assert protokoll.store_key(eintrag.entry_id, A) not in hass_storage
    assert protokoll.store_key(eintrag.entry_id, B) in hass_storage


async def test_entfernen_nimmt_die_hinweise_der_adresse_mit(hass, anlage):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import steuerungen
    from custom_components.heatnexus.const import DOMAIN

    eintrag, _ = anlage
    for host in (A, B):
        ir.async_create_issue(
            hass,
            DOMAIN,
            f"stumme_teile_{eintrag.entry_id}_{host}",
            is_fixable=False,
            is_persistent=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key="stumme_teile",
        )
    await steuerungen.entfernen(hass, eintrag, A)
    await hass.async_block_till_done()

    register = ir.async_get(hass)
    assert register.async_get_issue(DOMAIN, f"stumme_teile_{eintrag.entry_id}_{A}") is None
    assert register.async_get_issue(DOMAIN, f"stumme_teile_{eintrag.entry_id}_{B}") is not None


def test_kennung_des_eintrags_folgt_den_steuerungen():
    from custom_components.heatnexus import steuerungen

    assert (
        steuerungen.kennung_des_eintrags(
            [
                {"host": B, "kennung": "snb"},
                {"host": "192.0.2.30"},
                {"host": A, "kennung": "a"},
            ]
        )
        == "192.0.2.30-a-snb"
    )


# ---------------------------------------------------------------------------
# Nicht geladener Eintrag, ältere Einträge ohne gespeicherte Seriennummer
# ---------------------------------------------------------------------------
PRUEFUNG = "custom_components.heatnexus.config_flow.validate_connection"


def _antwort(kennung: str) -> AsyncMock:
    return AsyncMock(return_value=[{"nodeId": 1, "neuronId": kennung, "functions": []}])


def _hosts(eintrag) -> list[str]:
    from custom_components.heatnexus.const import CONF_SYSTEMS

    return [s["host"] for s in eintrag.data[CONF_SYSTEMS]]


def _ohne_kennung(hass, eintrag, **felder) -> None:
    """Der Eintrag, wie ihn die Einrichtung früher anlegte: ohne Seriennummer je Steuerung."""
    from custom_components.heatnexus.const import CONF_SYSTEMS

    systeme = [
        {**{k: v for k, v in s.items() if k != "kennung"}, "password": "geheim"}
        for s in eintrag.data[CONF_SYSTEMS]
    ]
    hass.config_entries.async_update_entry(eintrag, data={CONF_SYSTEMS: systeme}, **felder)


async def _stand_speichern(hass, eintrag, host: str, kennung: str) -> None:
    from homeassistant.helpers.storage import Store

    from custom_components.heatnexus.erkennungsstand import store_key

    await Store(hass, 1, store_key(eintrag, host)).async_save(
        {"data": {"neuron_by_node": {"1": kennung, "2": f"{kennung}-zweiter"}}}
    )


async def _adresse_aendern(hass, eintrag, alt: str, neu: str, kennung: str) -> dict:
    ablauf = await eintrag.start_reconfigure_flow(hass)
    with patch(PRUEFUNG, _antwort(kennung)):
        return await hass.config_entries.flow.async_configure(
            ablauf["flow_id"], {"anlage": alt, "host": neu}
        )


async def _entfernen_fragen(hass, eintrag, host: str) -> dict:
    optionen = hass.config_entries.options
    ablauf = await optionen.async_init(eintrag.entry_id)
    await optionen.async_configure(ablauf["flow_id"], {"next_step_id": "steuerung_entfernen"})
    return await optionen.async_configure(ablauf["flow_id"], {"host": host})


async def _bestaetigen(hass, frage: dict) -> dict:
    return await hass.config_entries.options.async_configure(frage["flow_id"], {"verstanden": True})


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


@pytest.mark.parametrize("quelle", ["eintrag", "abruf", "stand", "stand_der_anderen"])
async def test_adresse_aendern_lehnt_die_andere_steuerung_des_eintrags_ab(hass, anlage, quelle):
    eintrag, _ = anlage
    if quelle != "eintrag":
        _ohne_kennung(hass, eintrag)
    if quelle == "abruf":
        for host, kennung in ((A, "sna"), (B, "snb")):
            client = eintrag.runtime_data["coordinators"][host].client
            client.neuron_by_node = {"1": kennung}
    else:
        eintrag.runtime_data = None
    if quelle == "stand":
        await _stand_speichern(hass, eintrag, A, "sna")
    if quelle == "stand_der_anderen":
        await _stand_speichern(hass, eintrag, B, "snb")

    ergebnis = await _adresse_aendern(hass, eintrag, A, "192.0.2.30", "snb")

    assert ergebnis["errors"] == {"base": "andere_steuerung"}
    assert _hosts(eintrag) == [A, B]


async def test_adresse_aendern_nimmt_die_eigene_steuerung_aus_dem_erkennungsstand(hass, anlage):
    eintrag, _ = anlage
    _ohne_kennung(hass, eintrag)
    eintrag.runtime_data = None
    await _stand_speichern(hass, eintrag, A, "sna")

    with patch("custom_components.heatnexus.async_setup_entry", return_value=True):
        ergebnis = await _adresse_aendern(hass, eintrag, A, "192.0.2.30", "sna")
        await hass.async_block_till_done()

    assert ergebnis["reason"] == "reconfigure_successful"
    assert _hosts(eintrag) == ["192.0.2.30", B]


@pytest.mark.parametrize("quelle", ["eintrag", "stand", "adresse"])
async def test_entfernen_raeumt_auch_ohne_geladenen_eintrag_auf(hass, anlage, quelle):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.registrierung import geraet_suchen

    eintrag, verwaltung = anlage
    eintrag.runtime_data = None
    geraete, eid = dr.async_get(hass), eintrag.entry_id
    if quelle != "eintrag":
        _ohne_kennung(hass, eintrag)
    if quelle == "stand":
        await _stand_speichern(hass, eintrag, A, "sna")
    if quelle == "adresse":
        # Ohne Seriennummern trägt das Gerät der Steuerung ihre Adresse.
        geraet = geraet_suchen(geraete, "steuerung-sna", eid)
        geraete.async_update_device(geraet.id, new_identifiers={(DOMAIN, f"{eid}_{A}")})
        hass.config_entries.async_update_entry(eintrag, unique_id=f"{A}-snb")

    frage = await _entfernen_fragen(hass, eintrag, A)
    ergebnis = await _bestaetigen(hass, frage)
    await hass.async_block_till_done()

    assert frage["description_placeholders"]["geraete"] == "2"
    assert frage["description_placeholders"]["automatiken"] == "Heizkreis A"
    assert ergebnis["reason"] == "steuerung_entfernt"
    assert _hosts(eintrag) == [B]
    assert geraet_suchen(geraete, "hk-a", eid) is None
    assert len(dr.async_entries_for_config_entry(geraete, eid)) == 2
    assert er.async_get(hass).async_get_entity_id("sensor", DOMAIN, "hk-a-vorlauf") is None
    assert verwaltung.konfig("hk-a") is None and verwaltung.konfig("hk-b") is not None


async def test_entfernen_ohne_sichere_zuordnung_wird_abgelehnt(hass, anlage):
    from homeassistant.helpers import device_registry as dr

    eintrag, verwaltung = anlage
    _ohne_kennung(hass, eintrag)
    eintrag.runtime_data = None

    ergebnis = await _entfernen_fragen(hass, eintrag, A)

    assert ergebnis["type"] == "abort"
    assert ergebnis["reason"] == "steuerung_nicht_zuzuordnen"
    assert _hosts(eintrag) == [A, B] and verwaltung.konfig("hk-a") is not None
    assert len(dr.async_entries_for_config_entry(dr.async_get(hass), eintrag.entry_id)) == 4


async def test_entfernen_ohne_laufende_automatik_stellt_nur_warmwasser_zurueck(hass, anlage):
    from custom_components.heatnexus import steuerungen

    eintrag, verwaltung = anlage
    eintrag.runtime_data = None
    zustand = {"host": A, "prefix": "/1/15/0", "gedaechtnis": {"saison": "nur_ww"}}
    verwaltung._daten["heizkreise"]["hk-a"]["zustand"] = zustand
    zurueck = AsyncMock()

    with patch(
        "custom_components.heatnexus.automatik.verwaltung.ruecknahme.nach_dem_entfernen", zurueck
    ):
        await steuerungen.entfernen(hass, eintrag, A)

    zurueck.assert_awaited_once_with(eintrag, [zustand])


async def test_ohne_seriennummer_bleibt_die_kennung_des_eintrags(hass, anlage):
    """Die Adresse der verbliebenen Steuerung wird nie zur Kennung."""
    from custom_components.heatnexus import steuerungen

    eintrag, _ = anlage
    _ohne_kennung(hass, eintrag, unique_id="snalt")
    neu = {"host": "192.0.2.30", "label": "Haus 3", "kennung": "snc"}
    await steuerungen.hinzufuegen(hass, eintrag, neu)
    assert eintrag.unique_id == "snalt"

    await steuerungen.entfernen(hass, eintrag, A)
    assert eintrag.unique_id == "snalt"


async def test_eine_entfernte_steuerung_verschwindet_aus_der_kennung(hass, anlage):
    """Sonst gälte sie als eingerichtet und ließe sich nicht wieder hinzufügen."""
    from custom_components.heatnexus import steuerungen
    from custom_components.heatnexus.const import CONF_SYSTEMS

    eintrag, _ = anlage
    systeme = [{"host": A, "label": "Haus 1"}, {"host": B, "label": "Haus 2", "kennung": "snb"}]
    hass.config_entries.async_update_entry(
        eintrag, data={CONF_SYSTEMS: systeme}, unique_id=f"{A}-snb"
    )
    await steuerungen.entfernen(hass, eintrag, B)

    assert eintrag.unique_id == A


async def test_zwei_bestaetigungen_lassen_die_letzte_steuerung_stehen(hass, anlage):
    eintrag, _ = anlage
    fragen = [await _entfernen_fragen(hass, eintrag, host) for host in (A, B)]

    enden = await asyncio.gather(*(_bestaetigen(hass, frage) for frage in fragen))
    await hass.async_block_till_done()

    assert [e["reason"] for e in enden] == ["steuerung_entfernt", "letzte_steuerung"]
    assert _hosts(eintrag) == [B] and eintrag.unique_id == "snb"


async def test_nach_einem_umzug_meldet_das_entfernen_die_fehlende_steuerung(hass, anlage):
    from custom_components.heatnexus.const import CONF_SYSTEMS

    eintrag, verwaltung = anlage
    frage = await _entfernen_fragen(hass, eintrag, A)
    erste, zweite = eintrag.data[CONF_SYSTEMS]
    hass.config_entries.async_update_entry(
        eintrag, data={CONF_SYSTEMS: [{**erste, "host": "192.0.2.30"}, zweite]}
    )

    ergebnis = await _bestaetigen(hass, frage)

    assert ergebnis["reason"] == "steuerung_fehlt"
    assert _hosts(eintrag) == ["192.0.2.30", B] and verwaltung.konfig("hk-a") is not None


@pytest.mark.parametrize("schritt", ["reconfigure", "reauth", "steuerung_neu"])
async def test_ein_beendeter_ablauf_speichert_nicht(hass, anlage, schritt):
    """Abbrechen, während die Steuerung noch geprüft wird."""
    from homeassistant.data_entry_flow import UnknownFlow

    eintrag, _ = anlage
    _ohne_kennung(hass, eintrag)
    vorher = dict(eintrag.data)
    ablaeufe, eingabe = hass.config_entries.flow, {"host": "192.0.2.30", "password": "neu"}
    if schritt == "reconfigure":
        ablauf = await eintrag.start_reconfigure_flow(hass)
        eingabe["anlage"] = A
    elif schritt == "reauth":
        ablauf = await eintrag.start_reauth_flow(hass)
        eingabe["host"] = A
    else:
        ablaeufe = hass.config_entries.options
        ablauf = await ablaeufe.async_init(eintrag.entry_id)
        await ablaeufe.async_configure(ablauf["flow_id"], {"next_step_id": schritt})

    async def abbrechen(*_args, **_angaben):
        ablaeufe.async_abort(ablauf["flow_id"])
        return [{"nodeId": 1, "neuronId": "snc" if schritt == "steuerung_neu" else ""}]

    with patch(PRUEFUNG, abbrechen), pytest.raises(UnknownFlow):
        await ablaeufe.async_configure(ablauf["flow_id"], eingabe)

    assert dict(eintrag.data) == vorher


async def test_ein_gescheiterter_eintrag_laedt_nach_dem_entfernen_neu(hass, anlage):
    from homeassistant.config_entries import ConfigEntryState

    from custom_components.heatnexus import steuerungen

    eintrag, _ = anlage
    eintrag.runtime_data = None
    eintrag.mock_state(hass, ConfigEntryState.SETUP_ERROR)
    with patch.object(hass.config_entries, "async_schedule_reload") as laden:
        await steuerungen.entfernen(hass, eintrag, A)

    laden.assert_called_once_with(eintrag.entry_id)


async def test_hinzufuegen_erbt_keine_auswertung_unter_derselben_adresse(
    hass, anlage, hass_storage
):
    from custom_components.heatnexus import steuerungen, verbindung_lauf

    eintrag, _ = anlage
    neu = "192.0.2.30"

    def ablagen(host: str) -> list[str]:
        nummer = eintrag.entry_id
        return [
            f"heatnexus.befund_{nummer}_{host.replace('.', '_')}",
            f"heatnexus.stromtarif_{nummer}_{host}",
            verbindung_lauf.store_key(nummer, host),
        ]

    for schluessel in [*ablagen(neu), *ablagen(A)]:
        hass_storage[schluessel] = {"version": 1, "key": schluessel, "data": {}}

    await steuerungen.hinzufuegen(hass, eintrag, {"host": neu, "kennung": "snc"})

    assert not set(ablagen(neu)) & set(hass_storage)
    assert set(ablagen(A)) <= set(hass_storage)
