"""Steuerungen eines Eintrags nachträglich entfernen.

Geprüft wird, dass genau die eine Steuerung mit allem, was an ihr hängt,
verschwindet und die übrigen unberührt bleiben.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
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


async def test_entfernen_vergisst_nur_den_erkennungsstand_dieser_steuerung(hass, anlage):
    from custom_components.heatnexus import steuerungen
    from custom_components.heatnexus.const import DOMAIN

    eintrag, _ = anlage
    gemerkt = hass.data.setdefault(DOMAIN, {}).setdefault("_discovery_cache", {})
    gemerkt |= {f"{A}|u|de": {}, f"{A}|u|en": {}, f"{A}:8181|u|de": {}, f"{B}|u|de": {}}

    await steuerungen.entfernen(hass, eintrag, A)

    assert set(gemerkt) == {f"{A}:8181|u|de", f"{B}|u|de"}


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
    from custom_components.heatnexus.hinweise import hinweis_kennung, schluessel_laden

    eintrag, _ = anlage
    await schluessel_laden(hass)
    for host in (A, B):
        ir.async_create_issue(
            hass,
            DOMAIN,
            hinweis_kennung("stumme_teile", host, eintrag.entry_id),
            is_fixable=False,
            is_persistent=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key="stumme_teile",
        )
    await steuerungen.entfernen(hass, eintrag, A)
    await hass.async_block_till_done()

    register = ir.async_get(hass)
    assert (
        register.async_get_issue(DOMAIN, hinweis_kennung("stumme_teile", A, eintrag.entry_id))
        is None
    )
    assert (
        register.async_get_issue(DOMAIN, hinweis_kennung("stumme_teile", B, eintrag.entry_id))
        is not None
    )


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

    zurueck.assert_awaited_once_with(eintrag, zustand)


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


NEU = "192.0.2.30"


def _ablagen(eintrag, host: str) -> list[str]:
    """Was je Adresse gespeichert ist: Befund, Tageslisten, Antwortzeiten, Protokollzähler."""
    from custom_components.heatnexus import protokoll, verbindung_lauf

    nummer = eintrag.entry_id
    return [
        f"heatnexus.befund_{nummer}_{host.replace('.', '_')}",
        f"heatnexus.stromtarif_{nummer}_{host}",
        verbindung_lauf.store_key(nummer, host),
        protokoll.store_key(nummer, host),
    ]


def _ablegen(hass_storage, eintrag, host: str, von: str) -> None:
    for schluessel in _ablagen(eintrag, host):
        hass_storage[schluessel] = {"version": 1, "key": schluessel, "data": {"von": von}}


def _herkunft(hass_storage, eintrag, host: str) -> list[str | None]:
    """Je Ablage der Adresse, von welcher Steuerung sie stammt; `None`, wo keine liegt."""
    return [
        hass_storage[s]["data"].get("von") if s in hass_storage else None
        for s in _ablagen(eintrag, host)
    ]


async def _umstellen(hass, eintrag, alt: str, neu: str) -> None:
    """Adresse ändern, ohne dass die Steuerung danach lädt."""
    with patch("custom_components.heatnexus.async_setup_entry", return_value=False):
        ergebnis = await _adresse_aendern(hass, eintrag, alt, neu, "sna")
        await hass.async_block_till_done()
    assert ergebnis["reason"] == "reconfigure_successful"


async def test_hinzufuegen_erbt_keine_auswertung_unter_derselben_adresse(
    hass, anlage, hass_storage
):
    from custom_components.heatnexus import steuerungen

    eintrag, _ = anlage
    _ablegen(hass_storage, eintrag, NEU, "entfernt")
    _ablegen(hass_storage, eintrag, A, "a")

    await steuerungen.hinzufuegen(hass, eintrag, {"host": NEU, "kennung": "snc"})

    assert _herkunft(hass_storage, eintrag, NEU) == [None] * 4
    assert _herkunft(hass_storage, eintrag, A) == ["a"] * 4


async def test_nach_dem_adresswechsel_gelten_die_eigenen_archive(hass, anlage, hass_storage):
    """An der neuen Adresse lief früher eine andere Steuerung; ihre Reste liegen noch da."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag, _ = anlage
    fremd = MockConfigEntry(
        version=2, minor_version=2, domain="heatnexus", data={"systems": [{"host": NEU}]}
    )
    for wem, host, von in (
        (eintrag, NEU, "entfernt"),
        (eintrag, A, "a"),
        (eintrag, B, "b"),
        (fremd, NEU, "fremd"),
    ):
        _ablegen(hass_storage, wem, host, von)

    await _umstellen(hass, eintrag, A, NEU)

    assert _herkunft(hass_storage, eintrag, NEU) == ["a"] * 4
    assert _herkunft(hass_storage, eintrag, A) == [None] * 4
    assert _herkunft(hass_storage, eintrag, B) == ["b"] * 4
    assert _herkunft(hass_storage, fremd, NEU) == ["fremd"] * 4


async def test_ein_gescheiterter_umzug_laesst_sich_zuruecknehmen(hass, anlage, hass_storage):
    """An der neuen Adresse lädt die Steuerung nicht; auf dem Rückweg geht nichts verloren."""
    eintrag, _ = anlage
    _ablegen(hass_storage, eintrag, A, "a")

    await _umstellen(hass, eintrag, A, NEU)
    await _umstellen(hass, eintrag, NEU, "192.0.2.40")
    await _umstellen(hass, eintrag, "192.0.2.40", A)

    assert _herkunft(hass_storage, eintrag, A) == ["a"] * 4


async def test_laufende_archive_speichern_nach_dem_umzug_an_der_neuen_adresse(
    hass, anlage, hass_storage
):
    """Beim Entladen schreiben Befund, Antwortzeiten und Tarif noch einmal."""
    from custom_components.heatnexus import steuerungen, stromtarif_takt
    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.verbindung_lauf import VerbindungLauf

    eintrag, _ = anlage
    _ablegen(hass_storage, eintrag, NEU, "entfernt")
    koordinator = eintrag.runtime_data["coordinators"][A]
    koordinator.data, koordinator.config_entry = {"devices": [], "oids": {}}, eintrag
    koordinator.async_add_listener = lambda _rueckruf: lambda: None
    koordinator.verbindung = await VerbindungLauf.laden(hass, eintrag.entry_id, A, "Kesselhaus")
    tage = {"2026-12-01": [[0, 1.0]]}
    lauf = stromtarif_takt.Lauf(
        SimpleNamespace(tage=tage), "", stromtarif_takt.tagesablage(hass, eintrag, A)
    )
    eintrag.runtime_data["coordinators"] = {A: koordinator}
    eintrag.runtime_data["stromtarif"] = {A: lauf}
    befund = befund_holen(hass)
    await befund.eintrag_starten(eintrag)
    next(iter(befund.sammler.values())).archiv.software["von"] = "a"

    await steuerungen.reste_beiseitelegen(hass, eintrag, NEU)
    umzuege = await steuerungen.archive_kopieren(hass, eintrag, A, NEU)
    tage["2026-12-02"] = [[0, 2.0]]
    for umzug in umzuege:
        await umzug.abschliessen()
    await befund.eintrag_stoppen(eintrag)
    await koordinator.verbindung.async_entladen()
    await lauf.ablage.async_save({"tage": lauf.lieferung.tage})

    archive = _ablagen(eintrag, NEU)[:3]
    assert hass_storage[archive[0]]["data"]["software"] == {"von": "a"}
    assert hass_storage[archive[1]]["data"] == {"tage": tage}
    assert "stunden" in hass_storage[archive[2]]["data"]
    assert not set(_ablagen(eintrag, A)) & set(hass_storage)


async def test_reste_einer_eingerichteten_steuerung_bleiben(hass, anlage, hass_storage):
    from custom_components.heatnexus import steuerungen

    eintrag, _ = anlage
    _ablegen(hass_storage, eintrag, A, "a")

    await steuerungen.reste_beiseitelegen(hass, eintrag, A)

    assert _herkunft(hass_storage, eintrag, A) == ["a"] * 4


def _schreiben_scheitert(teil: str, host: str):
    """Der Store dieser Adresse meldet eine volle Platte; `async_save` schreibt das nur ins Protokoll."""
    from homeassistant.helpers.storage import Store
    from homeassistant.util.file import WriteError

    schreiben = Store._async_write_data

    # Ältere Fassungen von Home Assistant übergeben zusätzlich den Pfad.
    async def scheitern(self, *angaben):
        if teil in self.key and self.key.replace("_", ".").endswith(host):
            raise WriteError("Platte voll")
        await schreiben(self, *angaben)

    return patch.object(Store, "_async_write_data", scheitern)


def _lesen_scheitert(teil: str, host: str):
    from homeassistant.helpers.storage import Store

    laden = Store.async_load

    async def scheitern(self):
        if teil in self.key and self.key.replace("_", ".").endswith(host):
            raise PermissionError("gesperrt")
        return await laden(self)

    return patch.object(Store, "async_load", scheitern)


@pytest.mark.parametrize("teil", ["befund", "stromtarif", "antwortzeit", "protokoll"])
async def test_scheitert_eine_kopie_bleibt_die_alte_adresse(hass, anlage, hass_storage, teil):
    eintrag, _ = anlage
    _ablegen(hass_storage, eintrag, A, "a")

    with _schreiben_scheitert(teil, NEU):
        ergebnis = await _adresse_aendern(hass, eintrag, A, NEU, "sna")

    assert ergebnis["reason"] == "ablage_gesperrt"
    assert _hosts(eintrag) == [A, B] and A in eintrag.options
    assert _herkunft(hass_storage, eintrag, A) == ["a"] * 4

    # Danach geht es hin und zurück ohne Verlust.
    await _umstellen(hass, eintrag, A, NEU)
    await _umstellen(hass, eintrag, NEU, A)
    assert _herkunft(hass_storage, eintrag, A) == ["a"] * 4


async def test_nach_einem_abbruch_gelingt_der_zweite_versuch(hass, anlage, hass_storage):
    """Der Befund liegt schon unter der neuen Adresse, der Eintrag noch unter der alten."""
    from custom_components.heatnexus.erkennungsstand import Umzug

    eintrag, _ = anlage
    _ablegen(hass_storage, eintrag, A, "a")
    kopieren = Umzug.kopieren

    async def abbrechen(self) -> None:
        if "antwortzeit" in self.neu.key:
            raise RuntimeError("Abbruch")
        await kopieren(self)

    with patch.object(Umzug, "kopieren", abbrechen), pytest.raises(RuntimeError):
        await _adresse_aendern(hass, eintrag, A, NEU, "sna")
    assert _hosts(eintrag) == [A, B]
    assert _herkunft(hass_storage, eintrag, A) == ["a"] * 4

    await _umstellen(hass, eintrag, A, NEU)
    assert _herkunft(hass_storage, eintrag, NEU) == ["a"] * 4


@pytest.fixture
def echte_dateien(hass, tmp_path):
    """Speicherordner auf der Platte, damit umbenannte Dateien sichtbar bleiben."""
    ordner = tmp_path / ".storage"
    ordner.mkdir()
    with patch.object(hass.config, "config_dir", str(tmp_path)):
        yield ordner


async def _auf_platte(ablage, daten: dict) -> str:
    """Speichern und dieselbe Datei anlegen; der Store schreibt in Tests nur in den Speicher."""
    await ablage.async_save(daten)
    return _datei_anlegen(ablage.path, json.dumps(daten))


def _datei_anlegen(pfad: str, inhalt: str) -> str:
    Path(pfad).write_text(inhalt, encoding="utf-8")
    return inhalt


def _datei_lesen(pfad: str) -> str:
    return Path(pfad).read_text(encoding="utf-8")


def _gesperrt(quelle: str, _ziel: str) -> None:
    raise PermissionError if Path(quelle).exists() else FileNotFoundError


async def test_eine_unlesbare_datei_haelt_den_umzug_nicht_auf(hass, anlage, echte_dateien):
    from custom_components.heatnexus.befund.laufzeit import speicher

    eintrag, _ = anlage
    ablage = speicher(hass, eintrag.entry_id, A)
    inhalt = await _auf_platte(ablage, {"von": "a"})

    with _lesen_scheitert("befund", A):
        await _umstellen(hass, eintrag, A, NEU)
    await _umstellen(hass, eintrag, NEU, A)

    kopien = list(echte_dateien.glob(f"{ablage.key}.beiseite-*"))
    assert [k.read_text(encoding="utf-8") for k in kopien] == [inhalt]


async def test_laesst_sich_eine_datei_nicht_beiseitelegen_bleibt_sie(hass, anlage, echte_dateien):
    """Weder der Hinweg noch der Rückweg überschreibt das einzige Archiv."""
    from custom_components.heatnexus.befund.laufzeit import speicher

    eintrag, _ = anlage
    inhalt = await _auf_platte(speicher(hass, eintrag.entry_id, A), {"von": "a"})

    with (
        _lesen_scheitert("befund", A),
        patch("custom_components.heatnexus.erkennungsstand.os.replace", _gesperrt),
    ):
        await _umstellen(hass, eintrag, A, NEU)
        ergebnis = await _adresse_aendern(hass, eintrag, NEU, A, "sna")

    assert ergebnis["reason"] == "ablage_gesperrt" and _hosts(eintrag) == [NEU, B]
    assert _datei_lesen(speicher(hass, eintrag.entry_id, A).path) == inhalt


async def test_reste_liegen_nach_dem_umzug_beiseite(hass, anlage, echte_dateien):
    from custom_components.heatnexus.befund.laufzeit import speicher

    eintrag, _ = anlage
    await speicher(hass, eintrag.entry_id, A).async_save({"von": "a"})
    rest = speicher(hass, eintrag.entry_id, NEU)
    inhalt = await _auf_platte(rest, {"von": "entfernt"})

    await _umstellen(hass, eintrag, A, NEU)

    assert await speicher(hass, eintrag.entry_id, NEU).async_load() == {"von": "a"}
    (kopie,) = echte_dateien.glob(f"{rest.key}.beiseite-*")
    assert kopie.read_text(encoding="utf-8") == inhalt


async def test_ein_geladenes_unlesbares_archiv_geht_nicht_verloren(hass, anlage, echte_dateien):
    """Befund und Antwortzeiten laufen nach einem Lesefehler leer weiter."""
    from custom_components.heatnexus import steuerungen, verbindung_lauf
    from custom_components.heatnexus.befund.laufzeit import befund_holen, speicher

    eintrag, _ = anlage
    ablagen = [
        speicher(hass, eintrag.entry_id, A),
        verbindung_lauf.speicher(hass, eintrag.entry_id, A),
    ]
    for ablage in ablagen:
        await _auf_platte(ablage, {"von": "a"})
    koordinator = eintrag.runtime_data["coordinators"][A]
    koordinator.data, koordinator.config_entry = {"devices": [], "oids": {}}, eintrag
    koordinator.async_add_listener = lambda _rueckruf: lambda: None
    eintrag.runtime_data["coordinators"] = {A: koordinator}
    befund = befund_holen(hass)

    # Auch die Sicherung des Befunds scheitert; er läuft dann nur im Speicher.
    with (
        _lesen_scheitert("", A),
        patch("custom_components.heatnexus.befund.laufzeit.datei_sichern", side_effect=OSError),
    ):
        koordinator.verbindung = await verbindung_lauf.VerbindungLauf.laden(
            hass, eintrag.entry_id, A, "Kesselhaus"
        )
        await befund.eintrag_starten(eintrag)
        for umzug in await steuerungen.archive_kopieren(hass, eintrag, A, NEU):
            await umzug.abschliessen()
    await befund.eintrag_stoppen(eintrag)
    await koordinator.verbindung.async_entladen()

    for ablage in ablagen:
        (kopie,) = echte_dateien.glob(f"{ablage.key}.beiseite-*")
        assert '"von": "a"' in kopie.read_text(encoding="utf-8")


async def test_ein_geplantes_speichern_gilt_nicht_als_geschrieben(hass, hass_storage):
    """Der Speicher hält vorgemerkte Daten; auf der Platte steht nichts."""
    from homeassistant.data_entry_flow import AbortFlow
    from homeassistant.helpers.storage import Store
    from homeassistant.util.file import WriteError

    from custom_components.heatnexus.erkennungsstand import Umzug

    hass_storage["x.alt"] = {"version": 1, "key": "x.alt", "data": {"v": 1}}
    umzug = Umzug(Store(hass, 1, "x.alt"), Store(hass, 1, "x.neu"))

    async def scheitern(self, *_angaben):
        umzug.neu.async_delay_save(lambda: {"v": 2}, 60)
        raise WriteError("Platte voll")

    with patch.object(Store, "_async_write_data", scheitern), pytest.raises(AbortFlow):
        await umzug.kopieren()
    await umzug.abschliessen()
    await umzug.neu.async_remove()

    assert "x.alt" in hass_storage


async def test_dieselbe_adresse_kommt_nicht_zweimal_dazu(hass, anlage):
    from homeassistant.data_entry_flow import AbortFlow

    from custom_components.heatnexus import steuerungen

    eintrag, _ = anlage
    ergebnisse = await asyncio.gather(
        *(
            steuerungen.hinzufuegen(hass, eintrag, {"host": NEU, "kennung": "snc"})
            for _ in range(2)
        ),
        return_exceptions=True,
    )

    assert _hosts(eintrag) == [A, B, NEU]
    assert [e.reason for e in ergebnisse if isinstance(e, AbortFlow)] == ["already_configured"]


async def test_derselbe_umzug_zweimal_bricht_beim_zweiten_ab(hass, anlage, hass_storage):
    """Zwei Fenster stellen dieselbe Steuerung um; das zweite löscht nichts."""
    eintrag, _ = anlage
    _ablegen(hass_storage, eintrag, A, "a")
    ablaeufe = [await eintrag.start_reconfigure_flow(hass) for _ in range(2)]
    beide = asyncio.Barrier(2)

    async def gleiche(*_args) -> bool:
        await beide.wait()
        return True

    with (
        patch(PRUEFUNG, _antwort("sna")),
        patch("custom_components.heatnexus.config_flow._gleiche_steuerung", gleiche),
        patch("custom_components.heatnexus.async_setup_entry", return_value=False),
    ):
        ergebnisse = await asyncio.gather(
            *(
                hass.config_entries.flow.async_configure(a["flow_id"], {"anlage": A, "host": NEU})
                for a in ablaeufe
            )
        )
        await hass.async_block_till_done()

    assert {e["reason"] for e in ergebnisse} == {"reconfigure_successful", "already_configured"}
    assert _herkunft(hass_storage, eintrag, NEU) == ["a"] * 4
