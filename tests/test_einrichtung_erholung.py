"""Nach jedem Fehler lässt sich der Ablauf zu Ende führen; dazu selten begangene Wege.

Jeder Fall läuft im echten Home Assistant bis zum fertigen oder geänderten Eintrag.
"""

from __future__ import annotations

from ipaddress import ip_network
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from . import test_einrichtungsablauf as _ablauf
from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha
from .test_einrichtung_fertig import KENNUNG_A, KENNUNG_B, Netz, _struktur

pytestmark = [
    requires_ha(),
    requires_frontend(),
    requires_moderne_ha(),
    pytest.mark.usefixtures("keine_bridge"),
]

if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from custom_components.heatnexus.const import (
        CONF_SYSTEMS,
        CONF_ZUSATZWERTE,
        DOMAIN,
        SUBEINTRAG_QUELLE,
    )
    from custom_components.heatnexus.exceptions import CannotConnect, InvalidAuth, NameUnbekannt

_eigene_integration = _ablauf._eigene_integration
_aufraeumen = _ablauf._aufraeumen

A, B, C = "192.0.2.10", "192.0.2.20", "192.0.2.30"
RESERVIERT = "192.0.2.200"
UNBEKANNT = "heizung.invalid"
KENNUNG_C = "00002222BBBB"
MAC = "002343005ba1"


@pytest.fixture(autouse=True)
def _reserviertes_netz():
    """Ein Beispielnetz gilt als reserviert; die echten Netze prüft `test_config_flow`."""
    netze = (ip_network(f"{RESERVIERT}/32"),)
    with patch("custom_components.heatnexus.config_flow._RESERVIERTE_NETZE", netze):
        yield


def _eintrag(hass, *systeme: tuple[str, str], **felder: Any):
    """Ein Eintrag mit Steuerungen aus Adresse und Seriennummer, wie die Einrichtung ihn anlegt."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    felder.setdefault("unique_id", "-".join(sorted(k for _, k in systeme)))
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Heizung",
        data={
            "name": "Heizung",
            CONF_SYSTEMS: [
                {
                    "host": host,
                    "port": 80,
                    "username": "USER",
                    "password": "alt",
                    "label": f"Haus {nummer}",
                    "kennung": kennung,
                }
                for nummer, (host, kennung) in enumerate(systeme, 1)
            ],
        },
        options={host: {"levels": ["info", "operate"]} for host, _ in systeme},
        **felder,
    )
    eintrag.add_to_hass(hass)
    return eintrag


def _hosts(eintrag) -> list[str]:
    return [s["host"] for s in eintrag.data[CONF_SYSTEMS]]


async def _weiter(hass, ablauf: dict, eingabe: dict) -> dict:
    """Ein Schritt weiter, gleich ob in der Einrichtung oder in den Optionen."""
    optionen = ablauf["handler"] != DOMAIN
    verwaltung = hass.config_entries.options if optionen else hass.config_entries.flow
    ergebnis = await verwaltung.async_configure(ablauf["flow_id"], eingabe)
    await hass.async_block_till_done()
    return ergebnis


async def _optionen(hass, eintrag, schritt: str) -> dict:
    menue = await hass.config_entries.options.async_init(eintrag.entry_id)
    return await _weiter(hass, menue, {"next_step_id": schritt})


# ---------------------------------------------------------------------------
# Fehler und Erholung
# ---------------------------------------------------------------------------
# Fehlerschlüssel, eingegebene Adresse und Antwort der Steuerung dort.
KEINE_ANMELDUNG = [
    ("cannot_connect", B, "CannotConnect"),
    ("reserviertes_netz", RESERVIERT, "CannotConnect"),
    ("name_unbekannt", UNBEKANNT, "NameUnbekannt"),
    ("invalid_auth", B, "InvalidAuth"),
    ("unknown", B, "RuntimeError"),
]
FALSCHE_ADRESSE = [
    ("ungueltige_adresse", "[foo]", None),
    ("ungueltiger_port", f"{B}:70000", None),
]


def _antwort(name: str | None) -> dict[str, Any]:
    """Der Fehler der Attrappe zum Namen; ohne Home Assistant fehlen die Klassen beim Sammeln."""
    if name is None:
        return {}
    klassen = (CannotConnect, InvalidAuth, NameUnbekannt, RuntimeError)
    return {k.__name__: k() for k in klassen}[name]


async def _scheitern(hass, netz: Netz, ablauf: dict, fall: tuple, eingabe: dict) -> dict:
    """Die Eingabe mit dem Fehler abschicken; danach antwortet das Netz wieder richtig."""
    fehler, host, antwort = fall
    richtig = dict(netz.je_host)
    if antwort:
        netz.je_host[host] = _antwort(antwort)
    schritt = ablauf["step_id"]
    ablauf = await _weiter(hass, ablauf, {**eingabe, "host": host})
    assert (ablauf["type"], ablauf["step_id"]) == ("form", schritt)
    assert ablauf["errors"] == {"base": fehler}
    netz.je_host = richtig
    return ablauf


@pytest.mark.parametrize(
    "fall",
    [*KEINE_ANMELDUNG, *FALSCHE_ADRESSE, ("steuerung_bekannt", C, None)],
    ids=lambda fall: fall[0],
)
async def test_die_einrichtung_gelingt_nach_dem_fehler(hass, fall):
    """Unter der Adresse C antwortet die Steuerung, die schon ein anderer Eintrag führt."""
    _eintrag(hass, (A, KENNUNG_A))
    with Netz(je_host={B: _struktur(KENNUNG_B), C: _struktur(KENNUNG_A)}) as netz:
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await _scheitern(hass, netz, ablauf, fall, {"password": "geheim"})
        ablauf = await _weiter(hass, ablauf, {"host": B, "password": "geheim"})
        ergebnis = await _weiter(hass, ablauf, {"label": "Stall"})

    assert ergebnis["type"] == "create_entry"
    assert ergebnis["result"].unique_id == KENNUNG_B
    assert ergebnis["data"][CONF_SYSTEMS] == [
        {
            "label": "Stall",
            "host": B,
            "port": 80,
            "username": "USER",
            "password": "geheim",
            "kennung": KENNUNG_B,
        }
    ]


async def test_nach_einer_doppelten_adresse_kommt_die_zweite_steuerung_dazu(hass):
    with Netz(je_host={B: _struktur(KENNUNG_B)}) as netz:
        ablauf = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        ablauf = await _weiter(hass, ablauf, {"host": A, "password": "geheim"})
        ablauf = await _weiter(hass, ablauf, {"weitere": True})
        doppelt = ("already_configured", A, None)
        ablauf = await _scheitern(hass, netz, ablauf, doppelt, {"password": "geheim"})
        ablauf = await _weiter(hass, ablauf, {"host": B, "password": "geheim"})
        ergebnis = await _weiter(hass, ablauf, {})

    assert ergebnis["type"] == "create_entry"
    assert _hosts(ergebnis["result"]) == [A, B]
    assert set(ergebnis["result"].unique_id.split("-")) == {KENNUNG_A, KENNUNG_B}


@pytest.mark.parametrize(
    "fall",
    [
        *KEINE_ANMELDUNG,
        *FALSCHE_ADRESSE,
        ("already_configured", A, None),
        ("steuerung_eingerichtet", C, None),
    ],
    ids=lambda fall: fall[0],
)
async def test_das_hinzufuegen_gelingt_nach_dem_fehler(hass, fall):
    eintrag = _eintrag(hass, (A, KENNUNG_A))
    _eintrag(hass, ("192.0.2.40", KENNUNG_C))
    with Netz(je_host={B: _struktur(KENNUNG_B), C: _struktur(KENNUNG_C)}) as netz:
        ablauf = await _optionen(hass, eintrag, "steuerung_neu")
        ablauf = await _scheitern(hass, netz, ablauf, fall, {"password": "geheim"})
        ergebnis = await _weiter(hass, ablauf, {"host": B, "password": "geheim", "label": "Stall"})

    assert (ergebnis["type"], ergebnis["reason"]) == ("abort", "steuerung_hinzugefuegt")
    assert _hosts(eintrag) == [A, B]
    assert eintrag.data[CONF_SYSTEMS][1]["label"] == "Stall"
    assert set(eintrag.unique_id.split("-")) == {KENNUNG_A, KENNUNG_B}


@pytest.mark.parametrize(
    "fall",
    [
        *KEINE_ANMELDUNG,
        *FALSCHE_ADRESSE,
        ("andere_steuerung", C, None),
        ("already_configured", "192.0.2.40", None),
    ],
    ids=lambda fall: fall[0],
)
async def test_das_neu_konfigurieren_gelingt_nach_dem_fehler(hass, fall):
    eintrag = _eintrag(hass, (A, KENNUNG_A), ("192.0.2.40", KENNUNG_C))
    kennung = eintrag.unique_id
    with Netz(je_host={C: _struktur(KENNUNG_B)}) as netz:
        ablauf = await eintrag.start_reconfigure_flow(hass)
        ablauf = await _scheitern(hass, netz, ablauf, fall, {"anlage": A})
        assert _hosts(eintrag) == [A, "192.0.2.40"]
        ergebnis = await _weiter(hass, ablauf, {"anlage": A, "host": B})

    assert (ergebnis["type"], ergebnis["reason"]) == ("abort", "reconfigure_successful")
    assert _hosts(eintrag) == [B, "192.0.2.40"]
    assert (eintrag.unique_id, eintrag.data[CONF_SYSTEMS][0]["password"]) == (kennung, "alt")


@pytest.mark.parametrize("fall", KEINE_ANMELDUNG, ids=lambda fall: fall[0])
async def test_das_neu_anmelden_gelingt_nach_dem_fehler(hass, fall):
    host = fall[1]
    eintrag = _eintrag(hass, (host, KENNUNG_A))
    with Netz() as netz:
        ablauf = await eintrag.start_reauth_flow(hass)
        ablauf = await _scheitern(hass, netz, ablauf, fall, {"password": "neu"})
        assert eintrag.data[CONF_SYSTEMS][0]["password"] == "alt"
        ergebnis = await _weiter(hass, ablauf, {"host": host, "password": "neu"})

    assert (ergebnis["type"], ergebnis["reason"]) == ("abort", "reauth_successful")
    assert eintrag.data[CONF_SYSTEMS][0]["password"] == "neu"
    assert eintrag.unique_id == KENNUNG_A


async def test_das_entfernen_gelingt_nach_dem_fehlenden_haken(hass):
    eintrag = _eintrag(hass, (A, KENNUNG_A), (B, KENNUNG_B))
    with Netz():
        ablauf = await _optionen(hass, eintrag, "steuerung_entfernen")
        ablauf = await _weiter(hass, ablauf, {"host": B})
        ablauf = await _weiter(hass, ablauf, {"verstanden": False})
        assert ablauf["errors"] == {"base": "bestaetigung_fehlt"}
        assert _hosts(eintrag) == [A, B]
        ergebnis = await _weiter(hass, ablauf, {"verstanden": True})

    assert (ergebnis["type"], ergebnis["reason"]) == ("abort", "steuerung_entfernt")
    assert (_hosts(eintrag), eintrag.unique_id) == ([A], KENNUNG_A)


# ---------------------------------------------------------------------------
# Im Netz gefunden
# ---------------------------------------------------------------------------
async def _dhcp(hass, host: str = B) -> dict:
    from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

    info = DhcpServiceInfo(ip=host, hostname="mb6620-2", macaddress=MAC)
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": "dhcp"}, data=info)


async def _ohne_namen(hass) -> dict:
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "zeroconf"}, data=_ablauf._mdns(B, name="")
    )


@pytest.mark.parametrize("finden", [_dhcp, _ohne_namen])
async def test_ein_fund_wird_mit_der_seriennummer_eingerichtet(hass, finden):
    """Die Kennung des Eintrags hängt weder an der MAC noch am gemeldeten Namen."""
    with Netz():
        ablauf = await _weiter(hass, await finden(hass), {"password": "geheim"})
        ergebnis = await _weiter(hass, ablauf, {})

    assert ergebnis["type"] == "create_entry"
    assert (ergebnis["result"].unique_id, _hosts(ergebnis["result"])) == (KENNUNG_A, [B])


async def test_ein_ignorierter_fund_kommt_unter_neuer_adresse_nicht_wieder(hass):
    from homeassistant.helpers.device_registry import format_mac

    await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "ignore"}, data={"unique_id": format_mac(MAC), "title": "x"}
    )

    ergebnis = await _dhcp(hass, C)

    assert (ergebnis["type"], ergebnis["reason"]) == ("abort", "already_configured")


async def test_nach_einem_gescheiterten_umzug_gelingt_der_naechste_fund(hass):
    eintrag = _eintrag(hass, (A, KENNUNG_A))
    with Netz(je_host={B: CannotConnect()}) as netz:
        ergebnis = await _weiter(hass, await _dhcp(hass), {"next_step_id": "umzug_pruefen"})
        assert ergebnis["reason"] == "umzug_nicht_geprueft"
        netz.je_host = {}
        ergebnis = await _weiter(hass, await _dhcp(hass), {"next_step_id": "umzug_pruefen"})

    assert ergebnis["reason"] == "adresse_nachgefuehrt"
    assert (_hosts(eintrag), eintrag.unique_id) == ([B], KENNUNG_A)


async def test_eine_fremde_steuerung_laesst_sich_nach_kein_umzug_einrichten(hass):
    eintrag = _eintrag(hass, (A, KENNUNG_A))
    with Netz(je_host={B: _struktur(KENNUNG_B)}):
        ergebnis = await _weiter(hass, await _dhcp(hass), {"next_step_id": "umzug_pruefen"})
        assert ergebnis["reason"] == "kein_umzug"
        ablauf = await _weiter(hass, await _dhcp(hass), {"next_step_id": "user"})
        ablauf = await _weiter(hass, ablauf, {"password": "geheim"})
        ergebnis = await _weiter(hass, ablauf, {})

    assert ergebnis["type"] == "create_entry"
    assert (ergebnis["result"].unique_id, _hosts(eintrag)) == (KENNUNG_B, [A])


async def test_beim_umzug_geht_nur_der_zugang_der_schweigenden_steuerung_hinaus(hass):
    from homeassistant.config_entries import ConfigEntryState

    erreichbar = _eintrag(hass, (C, KENNUNG_C))
    erreichbar.mock_state(hass, ConfigEntryState.LOADED)
    schweigt = _eintrag(hass, (A, KENNUNG_A))
    systeme = [{**s, "password": "schweigt"} for s in schweigt.data[CONF_SYSTEMS]]
    hass.config_entries.async_update_entry(schweigt, data={CONF_SYSTEMS: systeme})
    gefragt: list[str] = []

    async def verbinden(_host, passwort, *_args, **_kwargs) -> list:
        gefragt.append(passwort)
        return _struktur()

    with Netz(), patch("custom_components.heatnexus.config_flow.validate_connection", verbinden):
        ergebnis = await _weiter(hass, await _dhcp(hass), {"next_step_id": "umzug_pruefen"})
    erreichbar.mock_state(hass, ConfigEntryState.NOT_LOADED)

    assert ergebnis["reason"] == "adresse_nachgefuehrt"
    assert gefragt == ["schweigt"]
    assert (_hosts(erreichbar), _hosts(schweigt)) == ([C], [B])


# ---------------------------------------------------------------------------
# Neu konfigurieren und neu anmelden
# ---------------------------------------------------------------------------
async def test_ohne_zuordnung_gilt_nur_eine_seriennummer_aus_der_kennung(hass):
    """Ältere Einträge führen die Seriennummern nur in ihrer Kennung, ohne Bezug zur Adresse."""
    eintrag = _eintrag(hass, (A, ""), (C, ""), unique_id=f"{KENNUNG_A}-{KENNUNG_B}")
    with Netz(je_host={B: _struktur(KENNUNG_C)}) as netz:
        ablauf = await eintrag.start_reconfigure_flow(hass)
        ablauf = await _weiter(hass, ablauf, {"anlage": A, "host": B})
        assert ablauf["errors"] == {"base": "andere_steuerung"}
        netz.je_host = {}
        ergebnis = await _weiter(hass, ablauf, {"anlage": A, "host": B})

    assert ergebnis["reason"] == "reconfigure_successful"
    assert _hosts(eintrag) == [B, C]


async def test_die_waermequelle_der_anderen_steuerung_bleibt_an_ihrer_adresse(hass):
    from homeassistant.config_entries import ConfigSubentry

    eintrag = _eintrag(hass, (A, KENNUNG_A), (C, KENNUNG_C))
    for host in (A, C):
        hass.config_entries.async_add_subentry(
            eintrag,
            ConfigSubentry(
                data={"host": host, "id": f"q-{host}", "art": "heizstab"},
                subentry_type=SUBEINTRAG_QUELLE,
                title="Heizstab",
                unique_id=None,
            ),
        )
    with Netz():
        ablauf = await eintrag.start_reconfigure_flow(hass)
        await _weiter(hass, ablauf, {"anlage": A, "host": B})

    assert [q.data["host"] for q in eintrag.subentries.values()] == [B, C]


async def test_dasselbe_passwort_laedt_den_geladenen_eintrag_neu(hass):
    """Die Steuerung nahm das Passwort wieder an; ohne Neuladen bliebe der Abruf abgewiesen."""
    eintrag = _eintrag(hass, (A, KENNUNG_A))
    await _ablauf._einrichten(hass, eintrag)
    aufrufe = _ablauf._neuladen_zaehlen(hass)
    with Netz():
        ablauf = await eintrag.start_reauth_flow(hass)
        ergebnis = await _weiter(hass, ablauf, {"host": A, "password": "alt"})

    assert ergebnis["reason"] == "reauth_successful"
    assert aufrufe == [eintrag.entry_id]


async def test_der_eintrag_bietet_das_hinzufuegen_einer_waermequelle_an(hass):
    eintrag = _eintrag(hass, (A, KENNUNG_A))
    assert list(eintrag.supported_subentry_types) == [SUBEINTRAG_QUELLE]

    ablauf = await hass.config_entries.subentries.async_init(
        (eintrag.entry_id, SUBEINTRAG_QUELLE), context={"source": "user"}
    )

    assert (ablauf["type"], ablauf["step_id"]) == ("form", "quelle")


# ---------------------------------------------------------------------------
# Optionen
# ---------------------------------------------------------------------------
KANDIDATEN = [
    {"id": "laufzeit_heute", "name": "Laufzeit heute", "gruppe": "laufzeit"},
    {"id": "laufzeit_woche", "name": "Laufzeit Woche", "gruppe": "laufzeit"},
    {"id": "starts_heute", "name": "Starts heute", "gruppe": "zaehler"},
]


@pytest.fixture
def ohne_abruffeld():
    """Das Feld zum Abruf rechnet am echten Client; hier zählt der Ablauf darum herum."""
    from custom_components.heatnexus.config_flow import WindhagerOptionsFlow

    with patch.object(WindhagerOptionsFlow, "_abruf", lambda _self, _host: ({}, {})):
        yield


def _mit_client(hass, **felder: Any):
    """Ein Eintrag, dessen Steuerung gelesen ist; `felder` beschreiben den Client."""
    eintrag = _eintrag(hass, (A, KENNUNG_A))
    client = SimpleNamespace(**{"devices": [], "zusatzkandidaten": [], **felder})
    eintrag.runtime_data = {"coordinators": {A: SimpleNamespace(client=client, data={})}}
    return eintrag


async def test_die_einzelauswahl_speichert_nur_die_angekreuzten_werte(hass, ohne_abruffeld):
    eintrag = _mit_client(hass, zusatzkandidaten=KANDIDATEN)
    ablauf = await _optionen(hass, eintrag, "anlage_0")
    ablauf = await _weiter(
        hass, ablauf, {"label": "Keller", "zusatzgruppen": ["laufzeit", "individuell"]}
    )
    assert (ablauf["type"], ablauf["step_id"]) == ("form", "zusatzwerte")
    vorgabe = _ablauf._vorgabe(ablauf, CONF_ZUSATZWERTE)
    assert vorgabe == ["laufzeit_heute", "laufzeit_woche"]
    assert CONF_ZUSATZWERTE not in eintrag.options[A]

    ergebnis = await _weiter(hass, ablauf, {CONF_ZUSATZWERTE: ["laufzeit_heute", "starts_heute"]})

    assert ergebnis["type"] == "create_entry"
    assert eintrag.options[A][CONF_ZUSATZWERTE] == ["laufzeit_heute", "starts_heute"]
    assert eintrag.data[CONF_SYSTEMS][0]["label"] == "Keller"


@pytest.mark.parametrize(("mit_adressraum", "schritt"), [(True, "system_bus"), (False, "system")])
async def test_die_steuerung_speichert_mit_und_ohne_hinweis_auf_den_bus(
    hass, ohne_abruffeld, mit_adressraum, schritt
):
    """Der InfoWIN Touch hat keinen Adressraum; der Hinweis auf den Bus gälte dort nicht."""
    from custom_components.heatnexus.const import NUR_BUS_JE_FCT

    eintrag = _mit_client(
        hass, devices=[{"fct_type": next(iter(NUR_BUS_JE_FCT))}], mit_adressraum=mit_adressraum
    )
    ablauf = await _optionen(hass, eintrag, "anlage_0")
    assert ablauf["step_id"] == schritt
    assert ("begriffe" in ablauf["description_placeholders"]) is mit_adressraum

    ergebnis = await _weiter(hass, ablauf, {"label": "Keller"})

    assert ergebnis["type"] == "create_entry"
    assert eintrag.data[CONF_SYSTEMS][0]["label"] == "Keller"


async def test_allgemein_speichert_das_geaenderte_intervall(hass):
    eintrag = _eintrag(hass, (A, KENNUNG_A))
    ablauf = await _optionen(hass, eintrag, "allgemein")

    ergebnis = await _weiter(hass, ablauf, {**_ablauf._vorgaben(ablauf), "update_interval": 120})

    assert ergebnis["type"] == "create_entry"
    assert eintrag.options["update_interval"] == 120
    assert A in eintrag.options


@pytest.mark.parametrize("offen", ["menue", "formular"])
async def test_eine_inzwischen_entfernte_steuerung_hinterlaesst_keine_optionen(
    hass, ohne_abruffeld, offen
):
    """Ein zweites Fenster entfernt die Steuerung, während Menü oder Formular noch offen sind."""
    eintrag = _eintrag(hass, (A, KENNUNG_A), (B, KENNUNG_B))
    ablauf = await hass.config_entries.options.async_init(eintrag.entry_id)
    if offen == "formular":
        ablauf = await _weiter(hass, ablauf, {"next_step_id": "anlage_1"})
    with Netz():
        fenster = await _optionen(hass, eintrag, "steuerung_entfernen")
        fenster = await _weiter(hass, fenster, {"host": B})
        await _weiter(hass, fenster, {"verstanden": True})
    assert (_hosts(eintrag), list(eintrag.options)) == ([A], [A])

    if offen == "menue":
        ablauf = await _weiter(hass, ablauf, {"next_step_id": "anlage_1"})
    if ablauf["type"] == "form":
        await _weiter(hass, ablauf, {"label": "Stall"})

    assert list(eintrag.options) == [A]


async def test_das_offene_menue_fuehrt_nach_dem_entfernen_zur_gezeigten_steuerung(
    hass, ohne_abruffeld
):
    """Fällt eine Zeile davor weg, zeigt dieselbe Menüzeile weiter auf ihre Steuerung."""
    eintrag = _eintrag(hass, (A, KENNUNG_A), (B, KENNUNG_B), (C, KENNUNG_C))
    ablauf = await hass.config_entries.options.async_init(eintrag.entry_id)
    with Netz():
        fenster = await _optionen(hass, eintrag, "steuerung_entfernen")
        fenster = await _weiter(hass, fenster, {"host": A})
        await _weiter(hass, fenster, {"verstanden": True})
    ablauf = await _weiter(hass, ablauf, {"next_step_id": "anlage_1"})
    assert B in ablauf["description_placeholders"]["anlage"]
