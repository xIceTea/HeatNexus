"""Einrichtungsdialog, Neu konfigurieren und Neu anmelden im laufenden Home Assistant.

Der Client ist die Attrappe aus `test_einrichtung.py`; geprüft wird, was die
Abläufe am Eintrag hinterlassen.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha
from .test_einrichtung import AttrappenClient

pytestmark = [
    requires_ha(),
    requires_frontend(),
    requires_moderne_ha(),
    pytest.mark.usefixtures("keine_bridge"),
]

if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from custom_components.heatnexus.const import (
        CONF_SPRACHE,
        CONF_SPRACHE_ANLAGE,
        CONF_SYSTEMS,
        DOMAIN,
        SPRACHE_WIE_HEATNEXUS,
    )
    from custom_components.heatnexus.hinweise import hinweis_kennung

ALT = "192.0.2.10"
NEU = "192.0.2.20"
KENNUNG = "0000ABCD1234"
STRUKTUR = [{"nodeId": 15, "neuronId": KENNUNG, "functions": []}]


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    """Ohne diesen Schalter legt die Testumgebung eigene Integrationen nicht vor."""
    return enable_custom_integrations


@pytest.fixture(autouse=True)
async def _aufraeumen(hass):
    """Zeitgeber ablaufen lassen und jeden geladenen Eintrag entladen."""
    yield

    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus.einlesen import MELDUNG_VERZOEGERUNG

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=MELDUNG_VERZOEGERUNG + 1))
    await hass.async_block_till_done()
    for geladen in hass.config_entries.async_entries(DOMAIN):
        if geladen.state is ConfigEntryState.LOADED:
            await hass.config_entries.async_unload(geladen.entry_id)
    await hass.async_block_till_done()


def _verbindung(struktur: list | None = None, fehler: Exception | None = None) -> AsyncMock:
    """Die Prüfung der Verbindung, ohne ins Netz zu gehen."""
    if fehler is not None:
        return AsyncMock(side_effect=fehler)
    return AsyncMock(return_value=STRUKTUR if struktur is None else struktur)


@pytest.fixture
def eintrag(hass):
    """Ein Eintrag mit einer Steuerung, wie ihn der Dialog anlegt."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Heizhaus",
        unique_id=KENNUNG,
        data={
            "name": "Heizhaus",
            CONF_SYSTEMS: [
                {"host": ALT, "password": "geheim", "label": "Heizhaus", "username": "USER"}
            ],
        },
        options={ALT: {"levels": ["info", "operate"]}, CONF_SPRACHE: "auto"},
    )
    eintrag.add_to_hass(hass)
    return eintrag


@pytest.fixture
def eintrag_mit_port(hass):
    """Eine Steuerung hinter einer Portweiterleitung."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Heizhaus",
        unique_id=KENNUNG,
        data={
            "name": "Heizhaus",
            CONF_SYSTEMS: [
                {
                    "host": ALT,
                    "port": 8080,
                    "password": "geheim",
                    "label": "Heizhaus",
                    "username": "USER",
                }
            ],
        },
        options={ALT: {"levels": ["info", "operate"]}, CONF_SPRACHE: "auto"},
    )
    eintrag.add_to_hass(hass)
    return eintrag


async def _einrichten(hass, eintrag) -> None:
    with patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient):
        assert await hass.config_entries.async_setup(eintrag.entry_id) is True
        await hass.async_block_till_done()


# ---------------------------------------------------------------------------
# Neue Einrichtung
# ---------------------------------------------------------------------------
async def _neu_einrichten(hass, verbindung=None, **zusatz: Any) -> Any:
    """Den Einrichtungsdialog einmal ganz durchlaufen; `zusatz` ergänzt das Formular der Steuerung."""
    with (
        patch(
            "custom_components.heatnexus.config_flow.validate_connection",
            verbindung or _verbindung(),
        ),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"],
            {"host": ALT, "password": "geheim", **zusatz},
        )
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"], {"label": "Keller"}
        )
        await hass.async_block_till_done()
    return ablauf["result"]


@pytest.mark.parametrize("ha_sprache", ["en", "nl"])
async def test_ein_frischer_eintrag_folgt_der_sprache_von_home_assistant(hass, ha_sprache):
    """Die Umstellung alter Einträge darf einen neuen nicht auf Deutsch festlegen."""
    from custom_components.heatnexus.texte import sprache_des_eintrags

    hass.config.language = ha_sprache

    eintrag = await _neu_einrichten(hass)

    assert eintrag.options[CONF_SPRACHE_ANLAGE] == SPRACHE_WIE_HEATNEXUS
    assert sprache_des_eintrags(hass, eintrag) == ha_sprache


async def test_ein_frischer_eintrag_traegt_den_merker_fuer_den_ersten_start(hass):
    """Nur die Einrichtung setzt ihn; bestehende Einträge sehen die Karte nie."""
    eintrag = await _neu_einrichten(hass)

    assert eintrag.options["erster_start"] is True


async def _zwei_steuerungen(hass, erste: str, zweite: str) -> dict:
    """Zwei Adressen in einem Ablauf; die Bezeichnung der ersten ist ihre Adresse."""
    ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    for eingabe in (
        {"host": erste, "password": "geheim"},
        {"label": erste, "weitere": True},
        {"host": zweite, "password": "geheim"},
    ):
        ablauf = await hass.config_entries.flow.async_configure(ablauf["flow_id"], eingabe)
    return ablauf


async def test_eine_eingerichtete_steuerung_kommt_in_keinen_zweiten_eintrag(hass, eintrag):
    """Auch zusammen mit einer weiteren Steuerung gilt die Seriennummer als vergeben."""
    fremd = [{"nodeId": 15, "neuronId": "0000FFFF0001", "functions": []}]
    with patch(
        "custom_components.heatnexus.config_flow.validate_connection",
        AsyncMock(side_effect=[fremd, STRUKTUR]),
    ):
        ablauf = await _zwei_steuerungen(hass, "192.0.2.30", NEU)

    assert ablauf == {**ablauf, "type": "form", "step_id": "user"}
    assert ablauf["errors"] == {"base": "steuerung_bekannt"}
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_dieselbe_steuerung_unter_zwei_adressen_kommt_nur_einmal_in_den_ablauf(hass):
    """Per IP und per Hostname eingetragen ergäbe dieselbe Seriennummer zweimal in der Kennung."""
    with patch("custom_components.heatnexus.config_flow.validate_connection", _verbindung()):
        ablauf = await _zwei_steuerungen(hass, NEU, "heizung.example")

    assert ablauf == {**ablauf, "type": "form", "step_id": "user"}
    assert ablauf["errors"] == {"base": "steuerung_bekannt"}
    assert ablauf["description_placeholders"]["eintrag"] == NEU


def _vorbelegung(ablauf: dict) -> dict[str, Any]:
    """Die Werte, mit denen das Formular nach einem Fehler wieder erscheint."""
    werte = {
        str(feld.schema): (feld.description or {}).get("suggested_value")
        for feld in ablauf["data_schema"].schema
        if (feld.description or {}).get("suggested_value") is not None
    }
    return werte | {"port": _port_im_formular(ablauf)}


def _port_im_formular(ablauf: dict) -> int:
    """Der vorbelegte Port; nur ein anderer als 80 steht aufgeklappt da."""
    abschnitt = ablauf["data_schema"].schema["anschluss"]
    [feld] = abschnitt.schema.schema
    port = (feld.description or {}).get("suggested_value", feld.default())
    assert abschnitt.options["collapsed"] is (port == 80)
    return port


async def test_ohne_verbindung_bleiben_die_eingaben_ausser_dem_passwort(hass):
    from custom_components.heatnexus.exceptions import CannotConnect

    with patch(
        "custom_components.heatnexus.config_flow.validate_connection",
        _verbindung(fehler=CannotConnect()),
    ):
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"],
            {"host": ALT, "password": "x", "anschluss": {"port": 8080}},
        )

    assert ablauf["errors"] == {"base": "cannot_connect"}
    assert _vorbelegung(ablauf) == {
        "host": ALT,
        "port": 8080,
    }
    assert ablauf["description_placeholders"]["adresse"] == f"{ALT}:8080"


async def test_der_port_in_der_adresse_laesst_das_portfeld_zu(hass):
    """Aufgeklappt stünde dort 80, obwohl die Adresse einen anderen Port nennt."""
    from custom_components.heatnexus.exceptions import CannotConnect

    with patch(
        "custom_components.heatnexus.config_flow.validate_connection",
        _verbindung(fehler=CannotConnect()),
    ):
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"],
            {"host": f"{ALT}:8080", "password": "x", "anschluss": {"port": 80}},
        )

    assert _vorbelegung(ablauf)["host"] == f"{ALT}:8080"
    assert ablauf["data_schema"].schema["anschluss"].options["collapsed"] is True
    assert ablauf["description_placeholders"]["adresse"] == f"{ALT}:8080"


async def test_neu_konfigurieren_laesst_das_portfeld_bei_port_in_der_adresse_zu(hass, eintrag):
    from custom_components.heatnexus.exceptions import InvalidAuth

    ergebnis = await _neu_konfigurieren(
        hass, eintrag, host=f"{NEU}:8080", verbindung=AsyncMock(side_effect=InvalidAuth), port=80
    )

    assert ergebnis["errors"] == {"base": "invalid_auth"}
    assert ergebnis["data_schema"].schema["anschluss"].options["collapsed"] is True


async def test_eine_eingetragene_steuerung_nennt_ihren_eintrag(hass, eintrag):
    with patch("custom_components.heatnexus.config_flow.validate_connection", _verbindung()):
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"],
            {"host": NEU, "password": "geheim"},
        )

    assert ablauf["errors"] == {"base": "steuerung_bekannt"}
    assert ablauf["description_placeholders"]["eintrag"] == "Heizhaus"
    assert _vorbelegung(ablauf)["host"] == NEU


# ---------------------------------------------------------------------------
# Neu konfigurieren
# ---------------------------------------------------------------------------
async def _neu_konfigurieren(
    hass, eintrag, host: str = NEU, verbindung=None, **zusatz: Any
) -> dict:
    """Die Adresse der Steuerung im Dialog ändern; zurück kommt das Ergebnis des Schritts."""
    if "port" in zusatz:
        zusatz["anschluss"] = {"port": zusatz.pop("port")}
    with (
        patch(
            "custom_components.heatnexus.config_flow.validate_connection",
            verbindung or _verbindung(),
        ),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await eintrag.start_reconfigure_flow(hass)
        ergebnis = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"], {"anlage": ALT, "host": host, **zusatz}
        )
        await hass.async_block_till_done()
    return ergebnis


def _neuladen_zaehlen(hass) -> list[str]:
    """Jedes Neuladen eines Eintrags mitschreiben, ohne es zu verhindern."""
    aufrufe: list[str] = []
    original = hass.config_entries.async_reload

    async def zaehlen(entry_id: str) -> bool:
        aufrufe.append(entry_id)
        return await original(entry_id)

    hass.config_entries.async_reload = zaehlen
    return aufrufe


async def test_neu_konfigurieren_zieht_mit_adresse_und_optionen_um(hass, eintrag):
    await _einrichten(hass, eintrag)

    ergebnis = await _neu_konfigurieren(hass, eintrag)

    assert ergebnis["type"] == "abort"
    assert ergebnis["reason"] == "reconfigure_successful"
    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [NEU]
    assert NEU in eintrag.options and ALT not in eintrag.options


@pytest.mark.parametrize(
    ("eingabe", "gilt"), [({}, "geheim"), ({"password": "anderes"}, "anderes")]
)
async def test_neu_konfigurieren_prueft_und_speichert_mit_dem_passwort(
    hass, eintrag, eingabe, gilt
):
    """Ein leeres Feld lässt das gespeicherte Passwort stehen."""
    await _einrichten(hass, eintrag)
    verbindung = _verbindung()

    ergebnis = await _neu_konfigurieren(hass, eintrag, verbindung=verbindung, **eingabe)

    assert ergebnis["reason"] == "reconfigure_successful"
    assert verbindung.call_args.args[1] == gilt
    assert [(s["host"], s["password"]) for s in eintrag.data[CONF_SYSTEMS]] == [(NEU, gilt)]


async def test_ein_neues_passwort_allein_gilt_als_aenderung(hass, eintrag):
    await _einrichten(hass, eintrag)

    ergebnis = await _neu_konfigurieren(hass, eintrag, host=ALT, password="anderes")

    assert ergebnis["reason"] == "reconfigure_successful"
    assert eintrag.data[CONF_SYSTEMS][0]["password"] == "anderes"


async def test_ein_abgelehntes_passwort_bleibt_ungespeichert_und_steht_nicht_im_formular(
    hass, eintrag
):
    from custom_components.heatnexus.exceptions import InvalidAuth

    ergebnis = await _neu_konfigurieren(
        hass, eintrag, verbindung=AsyncMock(side_effect=InvalidAuth), password="anderes"
    )

    assert ergebnis["errors"] == {"base": "invalid_auth"}
    assert "password" not in _vorbelegung(ergebnis)
    assert _vorbelegung(ergebnis)["host"] == NEU
    assert eintrag.data[CONF_SYSTEMS][0]["password"] == "geheim"


async def test_neu_konfigurieren_zieht_den_zaehler_des_zugriffsprotokolls_um(
    hass, eintrag, hass_storage
):
    from homeassistant.helpers.storage import Store

    from custom_components.heatnexus import protokoll

    alt, neu = (protokoll.store_key(eintrag.entry_id, host) for host in (ALT, NEU))
    await Store(hass, protokoll.STORE_VERSION, alt).async_save({"anfragen": 777, "seit": "x"})
    await _einrichten(hass, eintrag)

    await _neu_konfigurieren(hass, eintrag)

    assert hass_storage[neu]["data"]["anfragen"] == 777
    assert alt not in hass_storage


# ---------------------------------------------------------------------------
# Port
# ---------------------------------------------------------------------------
async def test_die_einrichtung_speichert_den_port_und_fragt_dort(hass):
    verbindung = _verbindung()

    eintrag = await _neu_einrichten(hass, verbindung, anschluss={"port": 8080})

    assert eintrag.data[CONF_SYSTEMS][0]["host"] == ALT
    assert eintrag.data[CONF_SYSTEMS][0]["port"] == 8080
    assert verbindung.call_args.kwargs["port"] == 8080
    assert AttrappenClient.letzte.port == 8080


async def test_ohne_eingabe_bleibt_der_port_80(hass):
    eintrag = await _neu_einrichten(hass)

    assert eintrag.data[CONF_SYSTEMS][0]["port"] == 80


async def test_ein_eintrag_ohne_port_spricht_port_80_an(hass, eintrag):
    """Ältere Einträge kennen keinen Port; sie laufen ohne Umschreiben weiter."""
    await _einrichten(hass, eintrag)

    assert AttrappenClient.letzte.port == 80
    assert "port" not in eintrag.data[CONF_SYSTEMS][0]


async def test_neu_konfigurieren_traegt_den_port_nach(hass, eintrag):
    await _einrichten(hass, eintrag)
    verbindung = _verbindung()

    ergebnis = await _neu_konfigurieren(hass, eintrag, host=ALT, verbindung=verbindung, port=8080)

    assert ergebnis["reason"] == "reconfigure_successful"
    assert [(s["host"], s["port"]) for s in eintrag.data[CONF_SYSTEMS]] == [(ALT, 8080)]
    assert ALT in eintrag.options
    assert verbindung.call_args.kwargs["port"] == 8080


async def test_neu_konfigurieren_zeigt_adresse_und_port_der_steuerung(hass, eintrag_mit_port):
    ablauf = await eintrag_mit_port.start_reconfigure_flow(hass)

    vorschlag = {
        str(feld): feld.description["suggested_value"]
        for feld in ablauf["data_schema"].schema
        if feld.description and "suggested_value" in feld.description
    }
    assert vorschlag["host"] == ALT
    assert _port_im_formular(ablauf) == 8080


async def test_neu_konfigurieren_belegt_bei_mehreren_steuerungen_nichts_vor(hass):
    """Die Vorbelegung gälte sonst der ersten Steuerung, auch wenn die zweite gewählt ist."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Heizung",
        unique_id=KENNUNG,
        data={
            "name": "Heizung",
            CONF_SYSTEMS: [
                {"host": ALT, "port": 8080, "password": "a", "label": "Heizhaus"},
                {"host": NEU, "password": "b", "label": "Wohnhaus"},
            ],
        },
        options={ALT: {}, NEU: {}},
    )
    eintrag.add_to_hass(hass)

    ablauf = await eintrag.start_reconfigure_flow(hass)

    assert not [
        feld
        for feld in ablauf["data_schema"].schema
        if feld.description and "suggested_value" in feld.description
    ]
    # Eine der beiden hat einen anderen Port; die 80 im Feld darf deshalb nicht versteckt stehen.
    assert ablauf["data_schema"].schema["anschluss"].options["collapsed"] is False


async def test_neu_anmelden_fragt_am_gespeicherten_port(hass, eintrag_mit_port):
    verbindung = _verbindung()

    await _neu_anmelden(hass, eintrag_mit_port, verbindung=verbindung)

    assert verbindung.call_args.kwargs["port"] == 8080
    assert eintrag_mit_port.data[CONF_SYSTEMS][0]["port"] == 8080


async def test_neu_konfigurieren_zieht_die_waermequellen_mit(hass, eintrag):
    from homeassistant.config_entries import ConfigSubentry

    from custom_components.heatnexus.const import SUBEINTRAG_QUELLE

    await _einrichten(hass, eintrag)
    quelle = ConfigSubentry(
        data={"host": ALT, "id": "heizstab", "art": "heizstab"},
        subentry_type=SUBEINTRAG_QUELLE,
        title="Heizstab",
        unique_id=None,
    )
    # Der neue Untereintrag lädt den Eintrag neu; auch dabei bleibt die Anlage eine Attrappe.
    with patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient):
        hass.config_entries.async_add_subentry(eintrag, quelle)
        await hass.async_block_till_done()

    await _neu_konfigurieren(hass, eintrag)

    assert eintrag.subentries[quelle.subentry_id].data["host"] == NEU


async def test_neu_konfigurieren_zieht_das_befund_archiv_mit(hass, eintrag, hass_storage):
    await _einrichten(hass, eintrag)
    alt = f"{DOMAIN}.befund_{eintrag.entry_id}_{ALT.replace('.', '_')}"
    neu = f"{DOMAIN}.befund_{eintrag.entry_id}_{NEU.replace('.', '_')}"

    await _neu_konfigurieren(hass, eintrag)

    assert neu in hass_storage
    assert alt not in hass_storage


async def test_neu_konfigurieren_laedt_den_eintrag_einmal(hass, eintrag):
    """Der Update-Listener lädt neu; ein zweites Neuladen aus dem Ablauf kostet einen Abruf."""
    await _einrichten(hass, eintrag)
    aufrufe = _neuladen_zaehlen(hass)

    await _neu_konfigurieren(hass, eintrag)

    assert aufrufe == [eintrag.entry_id]


async def test_neu_konfigurieren_gilt_nicht_als_abwahl(hass, eintrag):
    """Eine neue Adresse wählt nichts ab; verwaiste Entitäten werden nur stillgelegt."""
    await _einrichten(hass, eintrag)
    abwahl: list[bool] = []

    def merken(_hass, _entry, *_kennungen) -> None:
        abwahl.append(True)

    with patch("custom_components.heatnexus.abwahl_vormerken", merken):
        await _neu_konfigurieren(hass, eintrag)

    assert not abwahl


async def test_neu_konfigurieren_lehnt_eine_andere_steuerung_ab(hass, eintrag):
    fremd = [{"nodeId": 15, "neuronId": "0000FFFF0000", "functions": []}]
    ergebnis = await _neu_konfigurieren(hass, eintrag, verbindung=_verbindung(fremd))

    assert ergebnis["type"] == "form"
    assert ergebnis["errors"] == {"base": "andere_steuerung"}
    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [ALT]


KLEINER = {"nodeId": 16, "neuronId": "00000000AAAA", "functions": []}


async def test_ein_neues_modul_mit_kleinerer_nummer_macht_keine_andere_steuerung(hass, eintrag):
    ergebnis = await _neu_konfigurieren(hass, eintrag, verbindung=_verbindung([KLEINER, *STRUKTUR]))

    assert ergebnis["reason"] == "reconfigure_successful"
    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [NEU]


async def test_eine_steuerung_mit_neuem_modul_gilt_als_eingerichtet(hass, eintrag):
    with patch(
        "custom_components.heatnexus.config_flow.validate_connection",
        _verbindung([KLEINER, *STRUKTUR]),
    ):
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"], {"host": NEU, "password": "geheim"}
        )

    assert ablauf["errors"] == {"base": "steuerung_bekannt"}


async def test_nach_dem_tausch_eines_moduls_zaehlen_die_uebrigen_nummern(hass, eintrag):
    """Die gespeicherte Nummer ist weg; der laufende Abruf kennt die anderen Module."""
    from types import SimpleNamespace

    from custom_components.heatnexus.config_flow import _gleiche_steuerung

    client = SimpleNamespace(neuron_by_node={"15": "0000FFFF0001", "16": "0000FFFF0002"})
    eintrag.runtime_data = {"coordinators": {ALT: SimpleNamespace(client=client)}}
    try:
        rest = [{"nodeId": 16, "neuronId": "0000FFFF0002", "functions": []}]
        fremd = [{"nodeId": 16, "neuronId": "0000FFFF0009", "functions": []}]
        assert await _gleiche_steuerung(hass, eintrag, ALT, rest)
        assert not await _gleiche_steuerung(hass, eintrag, ALT, fremd)
    finally:
        eintrag.runtime_data = None


async def test_neu_konfigurieren_lehnt_eine_vergebene_adresse_ab(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    zwei = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Zwei",
        unique_id=f"{KENNUNG}-0000BBBB0000",
        data={
            "name": "Zwei",
            CONF_SYSTEMS: [
                {"host": ALT, "password": "geheim", "label": "Haus A"},
                {"host": NEU, "password": "geheim", "label": "Haus B"},
            ],
        },
        options={},
    )
    zwei.add_to_hass(hass)

    ergebnis = await _neu_konfigurieren(hass, zwei)

    assert ergebnis["errors"] == {"base": "already_configured"}
    assert [s["host"] for s in zwei.data[CONF_SYSTEMS]] == [ALT, NEU]


async def test_neu_konfigurieren_ohne_verbindung_nennt_die_adresse(hass, eintrag):
    from custom_components.heatnexus.exceptions import CannotConnect

    ergebnis = await _neu_konfigurieren(
        hass, eintrag, verbindung=_verbindung(fehler=CannotConnect()), port=8080
    )

    assert ergebnis["errors"] == {"base": "cannot_connect"}
    assert ergebnis["description_placeholders"]["adresse"] == f"{NEU}:8080"
    assert _vorbelegung(ergebnis)["host"] == NEU
    assert _vorbelegung(ergebnis)["port"] == 8080


async def test_neu_konfigurieren_raeumt_hinweise_und_erkennungsstand_der_alten_adresse_ab(
    hass, eintrag
):
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.helpers.storage import Store

    from custom_components.heatnexus.const import DISCOVERY_STORE_VERSION
    from custom_components.heatnexus.erkennungsstand import store_key

    await _einrichten(hass, eintrag)
    for praefix in ("nicht_erreichbar", "sprache_neustart"):
        ir.async_create_issue(
            hass,
            DOMAIN,
            hinweis_kennung(praefix, ALT, eintrag.entry_id),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=praefix,
        )
    alter_stand = Store(hass, DISCOVERY_STORE_VERSION, store_key(eintrag, ALT))
    await alter_stand.async_save({"data": {}})
    gemerkt = hass.data[DOMAIN]["_discovery_cache"]
    assert [s for s in gemerkt if s.startswith(f"{ALT}|")]
    gemerkt[f"{ALT}:8181|u|de"] = {}

    await _neu_konfigurieren(hass, eintrag)

    offen = [k for (domaene, k) in ir.async_get(hass).issues if domaene == DOMAIN]
    alt = {
        hinweis_kennung(a, ALT, eintrag.entry_id) for a in ("nicht_erreichbar", "sprache_neustart")
    }
    assert not alt & set(offen)
    assert await alter_stand.async_load() is None
    assert [s for s in gemerkt if s.startswith(ALT)] == [f"{ALT}:8181|u|de"]


# ---------------------------------------------------------------------------
# Neu anmelden
# ---------------------------------------------------------------------------
async def _neu_anmelden(hass, eintrag, verbindung=None) -> dict:
    with (
        patch(
            "custom_components.heatnexus.config_flow.validate_connection",
            verbindung or _verbindung(),
        ),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await eintrag.start_reauth_flow(hass)
        ergebnis = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"], {"host": ALT, "password": "neu"}
        )
        await hass.async_block_till_done()
    return ergebnis


async def test_neu_anmelden_laedt_den_eintrag_einmal(hass, eintrag):
    await _einrichten(hass, eintrag)
    aufrufe = _neuladen_zaehlen(hass)

    ergebnis = await _neu_anmelden(hass, eintrag)

    assert ergebnis["reason"] == "reauth_successful"
    assert eintrag.data[CONF_SYSTEMS][0]["password"] == "neu"
    assert aufrufe == [eintrag.entry_id]


async def test_neu_anmelden_laedt_einen_nicht_geladenen_eintrag(hass, eintrag):
    """Ohne geladenen Eintrag gibt es keinen Update-Listener; der Ablauf lädt selbst."""
    aufrufe = _neuladen_zaehlen(hass)

    await _neu_anmelden(hass, eintrag)

    assert aufrufe == [eintrag.entry_id]


async def test_neu_anmelden_ohne_verbindung_nennt_die_adresse(hass, eintrag_mit_port):
    from custom_components.heatnexus.exceptions import CannotConnect

    ergebnis = await _neu_anmelden(
        hass, eintrag_mit_port, verbindung=_verbindung(fehler=CannotConnect())
    )

    assert ergebnis["errors"] == {"base": "cannot_connect"}
    assert ergebnis["description_placeholders"]["adresse"] == f"{ALT}:8080"


# ---------------------------------------------------------------------------
# Im Netz gefunden
# ---------------------------------------------------------------------------
MAC = "00:23:43:00:5b:a1"


def _mdns(host: str = NEU, name: str = f"mb6620-2 [{MAC}]._workstation._tcp.local."):
    from ipaddress import ip_address

    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

    return ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        port=None,
        hostname="mb6620-2.local.",
        type="_workstation._tcp.local.",
        name=name,
        properties={},
    )


async def _gefunden(hass, info, verbindung=None) -> tuple[dict, AsyncMock]:
    """Einen Fund melden; zurück kommen das Ergebnis und die Attrappe der Verbindung."""
    verbindung = verbindung or _verbindung()
    with (
        patch("custom_components.heatnexus.config_flow.validate_connection", verbindung),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        quelle = "dhcp" if type(info).__name__ == "DhcpServiceInfo" else "zeroconf"
        ergebnis = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": quelle}, data=info
        )
        await hass.async_block_till_done()
    return ergebnis, verbindung


async def test_eine_eingetragene_adresse_wird_nicht_angeboten(hass, eintrag):
    ergebnis, verbindung = await _gefunden(hass, _mdns(ALT))

    assert ergebnis["reason"] == "already_configured"
    verbindung.assert_not_called()


@pytest.mark.parametrize("gespeichert", [f"{ALT}:8080", f"{ALT}:80"])
async def test_eine_eingetragene_adresse_mit_port_im_host_wird_nicht_angeboten(hass, gespeichert):
    """Ältere Einträge führen den Port im Host; der Fund vergleicht nur den Host."""
    _eintrag_mit(hass, gespeichert)

    ergebnis, verbindung = await _gefunden(hass, _mdns(ALT))

    assert ergebnis["reason"] == "already_configured"
    verbindung.assert_not_called()


async def test_dhcp_erkennt_eine_eingetragene_adresse(hass, eintrag):
    from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

    info = DhcpServiceInfo(ip=ALT, hostname="mb6620-2", macaddress="002343005ba1")
    ergebnis, _ = await _gefunden(hass, info)

    assert ergebnis["reason"] == "already_configured"


async def test_eine_neue_steuerung_wird_mit_ihrer_adresse_angeboten(hass):
    ergebnis, _ = await _gefunden(hass, _mdns())
    assert ergebnis["step_id"] == "user"

    with (
        patch("custom_components.heatnexus.config_flow.validate_connection", _verbindung()),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await hass.config_entries.flow.async_configure(
            ergebnis["flow_id"], {"password": "geheim"}
        )
        ablauf = await hass.config_entries.flow.async_configure(ablauf["flow_id"], {})
        await hass.async_block_till_done()

    assert [s["host"] for s in ablauf["result"].data[CONF_SYSTEMS]] == [NEU]


async def test_eine_manuelle_einrichtung_schliesst_den_fund(hass):
    await _gefunden(hass, _mdns())

    with (
        patch("custom_components.heatnexus.config_flow.validate_connection", _verbindung()),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"],
            {"host": NEU, "password": "geheim"},
        )
        ablauf = await hass.config_entries.flow.async_configure(ablauf["flow_id"], {})
        await hass.async_block_till_done()

    assert ablauf["type"] == "create_entry"
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []


async def test_ein_fund_ohne_mac_laesst_sich_ignorieren(hass):
    ergebnis, _ = await _gefunden(hass, _mdns(name="mb6620-2._workstation._tcp.local."))

    fund = hass.config_entries.flow.async_get(ergebnis["flow_id"])
    assert fund["context"]["unique_id"] == "mb6620-2._workstation._tcp.local."


async def test_derselbe_fund_laeuft_nur_einmal(hass):
    await _gefunden(hass, _mdns())

    ergebnis, _ = await _gefunden(hass, _mdns())

    assert ergebnis["reason"] == "already_in_progress"


def _eintrag_mit(hass, host: str, **weitere):
    """Ein Eintrag mit einer Steuerung unter `host`; `weitere` gehen an den Eintrag."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Anlage",
        unique_id=KENNUNG,
        data={
            "name": "Anlage",
            CONF_SYSTEMS: [
                {"host": host, "password": "geheim", "label": "Anlage", "username": "USER"}
            ],
        },
        options={host: {"levels": ["info", "operate"]}, CONF_SPRACHE: "auto"},
        **weitere,
    )
    eintrag.add_to_hass(hass)
    return eintrag


async def test_eine_adresse_eines_abgeschalteten_eintrags_wird_nicht_angeboten(hass):
    from homeassistant.config_entries import ConfigEntryDisabler

    _eintrag_mit(hass, ALT, disabled_by=ConfigEntryDisabler.USER)

    ergebnis, verbindung = await _gefunden(hass, _mdns(ALT))

    assert ergebnis["reason"] == "already_configured"
    verbindung.assert_not_called()


async def test_das_laden_eines_eintrags_schliesst_offene_funde_seiner_adressen(hass):
    await _gefunden(hass, _mdns(NEU))
    eintrag = _eintrag_mit(hass, NEU)

    await _einrichten(hass, eintrag)

    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []


async def _umzug_bestaetigen(hass, ergebnis: dict, verbindung=None) -> tuple[dict, AsyncMock]:
    """Im Menü des Fundes „Adresse nachführen“ wählen."""
    verbindung = verbindung or _verbindung()
    with (
        patch("custom_components.heatnexus.config_flow.validate_connection", verbindung),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await hass.config_entries.flow.async_configure(
            ergebnis["flow_id"], {"next_step_id": "umzug_pruefen"}
        )
        await hass.async_block_till_done()
    return ablauf, verbindung


async def test_ein_fund_sendet_den_gespeicherten_zugang_nicht_von_selbst(hass, eintrag):
    """Name und MAC kann jedes Gerät im Netz vorgeben; ohne Bestätigung geht keine Anmeldung hinaus."""
    ergebnis, verbindung = await _gefunden(hass, _mdns())

    assert ergebnis["type"] == "menu"
    assert ergebnis["step_id"] == "umzug"
    verbindung.assert_not_called()
    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [ALT]


async def test_eine_verstummte_steuerung_zieht_nach_bestaetigung_um(hass, eintrag):
    """Nicht geladen heißt: Sie antwortet unter der alten Adresse nicht."""
    ergebnis, _ = await _gefunden(hass, _mdns())

    ablauf, verbindung = await _umzug_bestaetigen(hass, ergebnis)

    assert ablauf["reason"] == "adresse_nachgefuehrt"
    verbindung.assert_called_once()
    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [NEU]
    assert NEU in eintrag.options and ALT not in eintrag.options


@pytest.mark.parametrize("alte_antwortet", [False, True])
async def test_ein_fund_stellt_um_wenn_die_alte_adresse_nicht_mehr_gilt(
    hass, eintrag, alte_antwortet
):
    """Nach dem Adresswechsel gilt die Steuerung noch einige Abrufe lang als erreichbar."""
    from custom_components.heatnexus.exceptions import CannotConnect

    async def antworten(host, *_args, **_kwargs):
        if host == ALT and not alte_antwortet:
            raise CannotConnect
        return STRUKTUR

    with patch("custom_components.heatnexus.config_flow._erreichbar", return_value=True):
        ergebnis, _ = await _gefunden(hass, _mdns())
    assert ergebnis["step_id"] == "user"
    with (
        patch("custom_components.heatnexus.config_flow.validate_connection", antworten),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await hass.config_entries.flow.async_configure(
            ergebnis["flow_id"], {"host": NEU, "password": "geheim"}
        )
        await hass.async_block_till_done()

    if alte_antwortet:
        assert ablauf["errors"] == {"base": "steuerung_bekannt"}
    else:
        assert ablauf["reason"] == "adresse_nachgefuehrt"
    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [ALT if alte_antwortet else NEU]


async def test_ein_umzug_im_heimnetz_setzt_den_port_auf_80(hass, eintrag_mit_port):
    """Gefunden wird die Steuerung selbst; sie antwortet im Heimnetz auf Port 80."""
    ergebnis, _ = await _gefunden(hass, _mdns())

    ablauf, verbindung = await _umzug_bestaetigen(hass, ergebnis)

    assert ablauf["reason"] == "adresse_nachgefuehrt"
    assert verbindung.call_args.kwargs["port"] == 80
    assert [(s["host"], s["port"]) for s in eintrag_mit_port.data[CONF_SYSTEMS]] == [(NEU, 80)]


async def test_eine_fremde_seriennummer_zieht_nicht_um(hass, eintrag):
    fremd = [{"nodeId": 15, "neuronId": "0000FFFF0000", "functions": []}]
    ergebnis, _ = await _gefunden(hass, _mdns())

    ablauf, _ = await _umzug_bestaetigen(hass, ergebnis, _verbindung(fremd))

    assert ablauf["reason"] == "kein_umzug"
    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [ALT]


async def test_ein_umzug_trifft_die_steuerung_mit_dieser_seriennummer(hass):
    """Beide Steuerungen eines Eintrags schweigen; gefunden ist die zweite."""
    from homeassistant.helpers.storage import Store
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.erkennungsstand import store_key

    haus_2, fund = "192.0.2.30", "0000BBBB0000"
    zwei = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Zwei",
        unique_id=f"{KENNUNG}-{fund}",
        data={
            CONF_SYSTEMS: [
                {"host": ALT, "password": "geheim", "label": "Haus 1"},
                {"host": haus_2, "password": "geheim", "label": "Haus 2"},
            ],
        },
    )
    zwei.add_to_hass(hass)
    await Store(hass, 1, store_key(zwei, ALT)).async_save(
        {"data": {"neuron_by_node": {"15": KENNUNG}}}
    )
    ergebnis, _ = await _gefunden(hass, _mdns())

    struktur = [{"nodeId": 15, "neuronId": fund, "functions": []}]
    ablauf, _ = await _umzug_bestaetigen(hass, ergebnis, _verbindung(struktur))

    assert ablauf["reason"] == "adresse_nachgefuehrt"
    assert [s["host"] for s in zwei.data[CONF_SYSTEMS]] == [ALT, NEU]


async def test_eine_gescheiterte_anmeldung_nennt_keine_fremde_steuerung(hass, eintrag):
    from custom_components.heatnexus.exceptions import InvalidAuth

    ergebnis, _ = await _gefunden(hass, _mdns())

    ablauf, _ = await _umzug_bestaetigen(hass, ergebnis, _verbindung(fehler=InvalidAuth()))

    assert ablauf["reason"] == "umzug_nicht_geprueft"
    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [ALT]


async def test_ein_fund_laesst_sich_als_neue_steuerung_einrichten(hass, eintrag):
    ergebnis, verbindung = await _gefunden(hass, _mdns())

    ablauf = await hass.config_entries.flow.async_configure(
        ergebnis["flow_id"], {"next_step_id": "user"}
    )

    assert ablauf["step_id"] == "user"
    verbindung.assert_not_called()


async def test_eine_erreichbare_steuerung_wird_nicht_befragt(hass, eintrag):
    """Ihr Zugang geht nur an eine fremde Adresse, wenn sie selbst schweigt."""
    await _einrichten(hass, eintrag)

    ergebnis, verbindung = await _gefunden(hass, _mdns())

    assert ergebnis["step_id"] == "user"
    verbindung.assert_not_called()
    assert [s["host"] for s in eintrag.data[CONF_SYSTEMS]] == [ALT]


# ---------------------------------------------------------------------------
# Entfernen
# ---------------------------------------------------------------------------
async def test_entfernen_raeumt_die_hinweise_des_eintrags_ab(hass, eintrag):
    from homeassistant.helpers import issue_registry as ir

    await _einrichten(hass, eintrag)
    for kennung in (
        hinweis_kennung("nicht_erreichbar", ALT, eintrag.entry_id),
        hinweis_kennung("sprache_neustart", ALT, eintrag.entry_id),
        # Eine Adresse, die der Eintrag nicht mehr führt.
        hinweis_kennung("nicht_erreichbar", "192.0.2.99", eintrag.entry_id),
    ):
        ir.async_create_issue(
            hass,
            DOMAIN,
            kennung,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="nicht_erreichbar",
        )

    await hass.config_entries.async_remove(eintrag.entry_id)
    await hass.async_block_till_done()

    offen = [k for (domaene, k) in ir.async_get(hass).issues if domaene == DOMAIN]
    assert not [k for k in offen if eintrag.entry_id in k]


# ---------------------------------------------------------------------------
# Abruf in der Einrichtung
# ---------------------------------------------------------------------------
TOUCH = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}


# Kessel und Heizkreis, wie `/1` sie meldet.
STRUKTUR_TOUCH = [
    {
        "nodeId": 60,
        "neuronId": KENNUNG,
        "functions": [{"fctType": 9, "lock": False}, {"fctType": 20, "lock": False}],
    }
]


async def _bis_nach_der_steuerung(hass, info: dict) -> dict:
    async def verbinden(*_args, geraeteinfo: dict | None = None, **_kwargs) -> list:
        if geraeteinfo is not None:
            geraeteinfo.update(info)
        return STRUKTUR_TOUCH

    with patch("custom_components.heatnexus.config_flow.validate_connection", verbinden):
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        return await hass.config_entries.flow.async_configure(
            ablauf["flow_id"],
            {"host": ALT, "password": "geheim"},
        )


async def _abschliessen(hass, ablauf: dict, *eingaben: dict) -> Any:
    with patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient):
        for eingabe in eingaben:
            ablauf = await hass.config_entries.flow.async_configure(ablauf["flow_id"], eingabe)
        await hass.async_block_till_done()
    return ablauf["result"]


def _vorgabe(ablauf: dict, feld: str):
    return next(k for k in ablauf["data_schema"].schema if k == feld).default()


@pytest.mark.parametrize("info", [TOUCH, {"device": "MB6621", "version": "0.10.8"}])
async def test_die_einrichtung_speichert_laufzeit_aber_kein_profil(hass, info):
    """Das Profil wählt der Client bei jedem Start aus der Erkennung."""
    from custom_components.heatnexus.const import CONF_LAUFZEIT, CONF_PROFIL, LAUFZEIT_VORGABE

    eintrag = await _abschliessen(hass, await _bis_nach_der_steuerung(hass, info), {})

    assert CONF_PROFIL not in eintrag.options[ALT]
    assert eintrag.options[ALT][CONF_LAUFZEIT] == LAUFZEIT_VORGABE


async def test_eine_reine_laufzeitaenderung_am_alten_eintrag_laedt_nicht_neu(hass, eintrag):
    # Der alte Eintrag führt nur die Bedienebenen; das Speichern schreibt alle Schlüssel.
    from custom_components.heatnexus.const import CONF_LAUFZEIT
    from custom_components.heatnexus.formulare import normalize_options

    await _einrichten(hass, eintrag)
    aufrufe = _neuladen_zaehlen(hass)
    je_anlage = {**normalize_options(eintrag.options[ALT]), CONF_LAUFZEIT: 30}

    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, ALT: je_anlage})
    await hass.async_block_till_done()

    assert aufrufe == []


async def test_ausgeschriebene_vorgaben_mit_neuer_laufzeit_laden_nicht_neu(hass, eintrag):
    # Das Speichern schreibt die Laufzeit immer; der alte Eintrag führt sie nicht.
    from custom_components.heatnexus.const import CONF_LAUFZEIT, LAUFZEIT_VORGABE
    from custom_components.heatnexus.formulare import normalize_options

    await _einrichten(hass, eintrag)
    aufrufe = _neuladen_zaehlen(hass)
    je_anlage = {**normalize_options(eintrag.options[ALT]), CONF_LAUFZEIT: LAUFZEIT_VORGABE}

    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, ALT: je_anlage})
    await hass.async_block_till_done()
    je_anlage = {**je_anlage, CONF_LAUFZEIT: 30}
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, ALT: je_anlage})
    await hass.async_block_till_done()

    assert aufrufe == []


async def test_eine_unveraenderte_bezeichnung_schreibt_die_anlagendaten_nicht(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.optionen_uebernehmen import (
        bezeichnung_uebernehmen,
        steuerung_lesen,
    )

    daten = {"name": "Heizhaus", CONF_SYSTEMS: [{"host": ALT, "password": "geheim"}]}
    alt = MockConfigEntry(domain=DOMAIN, version=2, minor_version=2, data=daten, options={})
    alt.add_to_hass(hass)
    # Ohne gespeicherte Bezeichnung zeigt das Formular die Adresse.
    eingabe = steuerung_lesen({}, {"label": ALT}, [])

    bezeichnung_uebernehmen(hass, alt, ALT, eingabe, {})

    assert alt.data == daten


async def test_ein_kleines_intervall_steht_nach_dem_laden_als_60_sekunden_da(hass, eintrag):
    from custom_components.heatnexus.const import CONF_UPDATE_INTERVAL

    hass.config_entries.async_update_entry(
        eintrag, options={**eintrag.options, CONF_UPDATE_INTERVAL: 30}
    )
    aufrufe = _neuladen_zaehlen(hass)

    await _einrichten(hass, eintrag)

    assert eintrag.options[CONF_UPDATE_INTERVAL] == 60
    # Das Anheben läuft vor dem Update-Listener und lädt deshalb nicht neu.
    assert aufrufe == []


# ---------------------------------------------------------------------------
# Panel und Dashboard gehören allen Einträgen gemeinsam
# ---------------------------------------------------------------------------
def _eintrag_mit_wahl(hass, host: str, kennung: str, wahl: dict[str, bool]):
    """Ein Eintrag mit eigener Steuerung und eigener Wahl für Panel und Dashboard."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title=host,
        unique_id=kennung,
        data={
            "name": host,
            CONF_SYSTEMS: [{"host": host, "password": "geheim", "label": host, "username": "USER"}],
        },
        options={host: {"levels": ["info", "operate"]}, CONF_SPRACHE: "auto", **wahl},
    )
    eintrag.add_to_hass(hass)
    return eintrag


@pytest.mark.parametrize("zuerst", ["will_es", "will_es_nicht"])
@pytest.mark.parametrize("schluessel", ["panel", "dashboard"])
async def test_die_oberflaeche_bleibt_solange_ein_eintrag_sie_will(hass, zuerst, schluessel):
    """Ein Eintrag mit „aus“ meldet die gemeinsame Oberfläche nicht ab, gleich in welcher Folge."""
    from homeassistant.components.frontend import DATA_PANELS

    from custom_components.heatnexus.const import DASHBOARD_URL, PANEL_URL

    url = {"panel": PANEL_URL, "dashboard": DASHBOARD_URL}[schluessel]
    folge = [(ALT, KENNUNG, True), (NEU, "0000BBBB0000", False)]
    if zuerst == "will_es_nicht":
        folge.reverse()
    for host, kennung, gewuenscht in folge:
        await _einrichten(hass, _eintrag_mit_wahl(hass, host, kennung, {schluessel: gewuenscht}))

    assert url in hass.data.get(DATA_PANELS, {})


async def test_das_zahnrad_oeffnet_das_panel(hass):
    """Home Assistant führt vom Eintrag zu dem Panel, das seine Domain nennt."""
    from homeassistant.components.frontend import DATA_PANELS

    from custom_components.heatnexus.const import DOMAIN, PANEL_URL

    await _einrichten(hass, _eintrag_mit_wahl(hass, ALT, KENNUNG, {"panel": True}))

    assert hass.data[DATA_PANELS][PANEL_URL].config_panel_domain == DOMAIN


async def test_ein_neuer_eintrag_bringt_das_panel_mit(hass):
    """Hilfetexte und Reparaturen verweisen auf den Reiter „Wartung“ im Panel."""
    from custom_components.heatnexus.const import CONF_PANEL

    eintrag = await _neu_einrichten(hass)

    assert eintrag.options[CONF_PANEL] is True


# ---------------------------------------------------------------------------
# Erstes Speichern der Optionen nach der Einrichtung
# ---------------------------------------------------------------------------
def _vorgaben(ablauf: dict) -> dict[str, Any]:
    """Was das Formular ohne Eingabe abschickt: Vorgaben und vorgeschlagene Werte."""
    werte: dict[str, Any] = {}
    for feld in ablauf["data_schema"].schema:
        vorschlag = (feld.description or {}).get("suggested_value")
        if vorschlag not in (None, ""):
            werte[str(feld)] = vorschlag
        elif callable(getattr(feld, "default", None)) and feld.default() is not None:
            werte[str(feld)] = feld.default()
    return werte


async def _optionen_unveraendert_speichern(hass, eintrag, schritt: str) -> dict:
    from custom_components.heatnexus.config_flow import WindhagerOptionsFlow

    with (
        patch.object(WindhagerOptionsFlow, "_abruf", lambda _self, _host: ({}, {})),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await hass.config_entries.options.async_init(eintrag.entry_id)
        ablauf = await hass.config_entries.options.async_configure(
            ablauf["flow_id"], {"next_step_id": schritt}
        )
        ergebnis = await hass.config_entries.options.async_configure(
            ablauf["flow_id"], _vorgaben(ablauf)
        )
        await hass.async_block_till_done()
    return ergebnis


async def test_unveraendertes_speichern_nach_der_einrichtung_laedt_nicht_neu(hass):
    eintrag = await _neu_einrichten(hass)
    aufrufe = _neuladen_zaehlen(hass)

    for schritt in ("allgemein", "anlage_0"):
        ergebnis = await _optionen_unveraendert_speichern(hass, eintrag, schritt)
        assert ergebnis["type"] == "create_entry"

    assert aufrufe == []


# ---------------------------------------------------------------------------
# Eco und Comfort stehen unter „Allgemein“
# ---------------------------------------------------------------------------
async def test_die_einrichtung_fragt_nicht_nach_eco_und_comfort(hass):
    from custom_components.heatnexus.const import CONF_COMFORT_TEMP, CONF_ECO_TEMP

    eintrag = await _neu_einrichten(hass)

    assert not {CONF_ECO_TEMP, CONF_COMFORT_TEMP} & set(eintrag.options)
    assert not {CONF_ECO_TEMP, CONF_COMFORT_TEMP} & set(eintrag.options[ALT])


async def test_allgemein_zeigt_eco_aus_den_optionen_der_steuerung(hass, eintrag):
    """Ältere Einrichtungen legten Eco und Comfort je Steuerung ab; der Wert geht nicht verloren."""
    from custom_components.heatnexus.const import CONF_ECO_DAUER, CONF_ECO_TEMP

    hass.config_entries.async_update_entry(
        eintrag, options={**eintrag.options, ALT: {**eintrag.options[ALT], CONF_ECO_TEMP: 12.5}}
    )
    await _einrichten(hass, eintrag)
    with patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient):
        ablauf = await hass.config_entries.options.async_init(eintrag.entry_id)
        ablauf = await hass.config_entries.options.async_configure(
            ablauf["flow_id"], {"next_step_id": "allgemein"}
        )

    assert _vorgabe(ablauf, CONF_ECO_TEMP) == 12.5
    assert _vorgabe(ablauf, CONF_ECO_DAUER) == 180

    ergebnis = await _optionen_unveraendert_speichern(hass, eintrag, "allgemein")
    assert ergebnis["type"] == "create_entry"
    assert _uebersteuerung(hass)["eco"]["temperatur"] == 12.5


async def test_das_panel_nimmt_eco_aus_allgemein_vor_dem_wert_der_steuerung(hass, eintrag):
    from custom_components.heatnexus.const import CONF_ECO_TEMP

    hass.config_entries.async_update_entry(
        eintrag,
        options={
            **eintrag.options,
            CONF_ECO_TEMP: 14.0,
            ALT: {**eintrag.options[ALT], CONF_ECO_TEMP: 12.5},
        },
    )

    assert _uebersteuerung(hass)["eco"]["temperatur"] == 14.0


def _uebersteuerung(hass) -> dict:
    from custom_components.heatnexus.panel import _uebersteuerung as lesen

    return lesen(hass)


async def test_speichern_der_steuerung_behaelt_ihre_eco_werte(hass, eintrag):
    from custom_components.heatnexus.const import CONF_ECO_TEMP

    hass.config_entries.async_update_entry(
        eintrag, options={**eintrag.options, ALT: {**eintrag.options[ALT], CONF_ECO_TEMP: 12.5}}
    )
    await _einrichten(hass, eintrag)

    await _optionen_unveraendert_speichern(hass, eintrag, "anlage_0")

    assert eintrag.options[ALT][CONF_ECO_TEMP] == 12.5


# ---------------------------------------------------------------------------
# Neu konfigurieren ohne Änderung, Neu anmelden an der abgewiesenen Steuerung
# ---------------------------------------------------------------------------
async def test_neu_konfigurieren_ohne_aenderung_laedt_nicht_neu(hass, eintrag):
    await _einrichten(hass, eintrag)
    aufrufe = _neuladen_zaehlen(hass)
    verbindung = _verbindung()

    ergebnis = await _neu_konfigurieren(hass, eintrag, host=ALT, verbindung=verbindung)

    assert ergebnis["reason"] == "unveraendert"
    assert aufrufe == []
    verbindung.assert_not_called()


async def test_neu_anmelden_waehlt_die_abgewiesene_steuerung_vor(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import AUTH_FEHLER_GRENZE

    zwei = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Zwei",
        unique_id=f"{KENNUNG}-0000BBBB0000",
        data={
            "name": "Zwei",
            CONF_SYSTEMS: [
                {"host": ALT, "password": "geheim", "label": "Haus A", "username": "USER"},
                {"host": NEU, "password": "geheim", "label": "Haus B", "username": "USER"},
            ],
        },
        options={ALT: {"levels": ["info", "operate"]}, NEU: {"levels": ["info", "operate"]}},
    )
    zwei.add_to_hass(hass)
    await _einrichten(hass, zwei)
    koordinator = zwei.runtime_data["coordinators"][NEU]
    koordinator.client.auth_errors = AUTH_FEHLER_GRENZE

    with patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient):
        await koordinator.async_refresh()
        await hass.async_block_till_done()
        neu_anmelden = [
            f
            for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
            if f["context"]["source"] == "reauth"
        ]
        assert len(neu_anmelden) == 1
        formular = await hass.config_entries.flow.async_configure(neu_anmelden[0]["flow_id"])

    assert _vorgabe(formular, "host") == NEU


# ---------------------------------------------------------------------------
# Panel folgt Entladen, Auffrischen und nicht erreichbaren Steuerungen
# ---------------------------------------------------------------------------
async def test_das_panel_folgt_dem_deaktivieren_und_aktivieren(hass):
    from homeassistant.components.frontend import DATA_PANELS
    from homeassistant.config_entries import ConfigEntryDisabler

    from custom_components.heatnexus.const import PANEL_URL

    eintrag = _eintrag_mit_wahl(hass, ALT, KENNUNG, {"panel": True})
    await _einrichten(hass, eintrag)

    with patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient):
        await hass.config_entries.async_set_disabled_by(eintrag.entry_id, ConfigEntryDisabler.USER)
        await hass.async_block_till_done()
        weg = PANEL_URL not in hass.data.get(DATA_PANELS, {})
        await hass.config_entries.async_set_disabled_by(eintrag.entry_id, None)
        await hass.async_block_till_done()

    assert weg
    assert PANEL_URL in hass.data.get(DATA_PANELS, {})


async def test_eine_schaubildoption_frischt_das_panel_eines_anderen_eintrags_auf(hass):
    import custom_components.heatnexus as modul
    from custom_components.heatnexus.const import CONF_KESSELART

    await _einrichten(hass, _eintrag_mit_wahl(hass, ALT, KENNUNG, {"panel": True}))
    ohne = _eintrag_mit_wahl(hass, NEU, "0000BBBB0000", {})
    await _einrichten(hass, ohne)
    aufrufe = _neuladen_zaehlen(hass)

    with patch.object(modul, "_oberflaeche_anwenden", AsyncMock()) as anwenden:
        hass.config_entries.async_update_entry(
            ohne, options={**ohne.options, NEU: {**ohne.options[NEU], CONF_KESSELART: "hackgut"}}
        )
        await hass.async_block_till_done()

    assert aufrufe == []
    anwenden.assert_awaited_once()
    assert anwenden.await_args.args[1] is True


async def test_eine_nicht_erreichbare_steuerung_behaelt_ihr_panel(hass):
    from homeassistant.config_entries import ConfigEntryState

    from custom_components.heatnexus import _gemeinsam_gewuenscht

    wartet = _eintrag_mit_wahl(hass, ALT, KENNUNG, {"panel": True})
    wartet.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    ohne = _eintrag_mit_wahl(hass, NEU, "0000BBBB0000", {})

    assert _gemeinsam_gewuenscht(hass, ohne, "panel", False) is True


# ---------------------------------------------------------------------------
# Eco, Comfort und Erklärungen ändern ohne Neuladen
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "aenderung", [{"eco_temperatur": 15.0}, {"comfort_dauer": 60}, {"hilfe": False}]
)
async def test_eco_comfort_und_hilfe_laden_nicht_neu(hass, eintrag, aenderung):
    await _einrichten(hass, eintrag)
    aufrufe = _neuladen_zaehlen(hass)

    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, **aenderung})
    await hass.async_block_till_done()

    assert aufrufe == []
    assert eintrag.runtime_data["optionen"] == dict(eintrag.options)


def test_eco_mit_einem_anderen_umfang_laedt_neu():
    from custom_components.heatnexus.erkennungsstand import nur_oberflaeche_geaendert

    alt = {ALT: {"levels": ["info"]}}
    assert nur_oberflaeche_geaendert(alt, {**alt, "eco_temperatur": 15.0}) is True
    assert nur_oberflaeche_geaendert(alt, {ALT: {"levels": ["info"], "eco_temperatur": 15.0}})
    assert not nur_oberflaeche_geaendert(
        alt, {ALT: {"levels": ["info", "service"]}, "eco_temperatur": 15.0}
    )
    assert not nur_oberflaeche_geaendert(alt, {**alt, "sprache": "en"})


# ---------------------------------------------------------------------------
# Zugang bei mehreren Steuerungen
# ---------------------------------------------------------------------------
@pytest.fixture
def zwei_zugaenge(hass):
    """Zwei Steuerungen mit verschiedenem Zugang; die zweite meldet sich als „Service“ an."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    zwei = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Zwei",
        unique_id=f"{KENNUNG}-0000BBBB0000",
        data={
            "name": "Zwei",
            CONF_SYSTEMS: [
                {"host": ALT, "password": "geheim", "label": "Haus A", "username": "USER"},
                {"host": NEU, "password": "geheim", "label": "Haus B", "username": "Service"},
            ],
        },
        options={ALT: {"levels": ["info", "operate"]}, NEU: {"levels": ["info", "operate"]}},
    )
    zwei.add_to_hass(hass)
    return zwei


async def test_neu_konfigurieren_der_zweiten_steuerung_behaelt_ihren_zugang(hass, zwei_zugaenge):
    verbindung = _verbindung()
    with patch("custom_components.heatnexus.config_flow.validate_connection", verbindung):
        ablauf = await zwei_zugaenge.start_reconfigure_flow(hass)
        ergebnis = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"], {"anlage": NEU, "host": NEU}
        )

    assert ergebnis["reason"] == "unveraendert"
    verbindung.assert_not_called()


async def test_neu_anmelden_der_zweiten_steuerung_behaelt_ihren_zugang(hass, zwei_zugaenge):
    with (
        patch("custom_components.heatnexus.config_flow.validate_connection", _verbindung()),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        ablauf = await zwei_zugaenge.start_reauth_flow(hass)
        ergebnis = await hass.config_entries.flow.async_configure(
            ablauf["flow_id"], {"host": NEU, "password": "neu"}
        )
        await hass.async_block_till_done()

    assert ergebnis["reason"] == "reauth_successful"
    systeme = {s["host"]: s for s in zwei_zugaenge.data[CONF_SYSTEMS]}
    assert systeme[NEU]["username"] == "Service"
    assert systeme[NEU]["password"] == "neu"
    assert systeme[ALT]["username"] == "USER"
