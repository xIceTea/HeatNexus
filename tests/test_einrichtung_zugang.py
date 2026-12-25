"""Anmeldung nur mit Adresse und Passwort; der Benutzername erscheint erst nach einer Ablehnung."""

from __future__ import annotations

from contextlib import contextmanager
from unittest.mock import patch

import pytest

from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN
from custom_components.heatnexus.exceptions import CannotConnect, InvalidAuth

from . import test_einrichtungsablauf as _ablauf
from .test_einrichtungsablauf import KENNUNG, STRUKTUR, AttrappenClient

pytestmark = pytest.mark.requires_ha

A, B = "192.0.2.10", "192.0.2.20"
RICHTIG = "stimmt"

_eigene_integration = _ablauf._eigene_integration
_aufraeumen = _ablauf._aufraeumen


class Steuerung:
    """Nimmt einen Benutzernamen mit dem richtigen Passwort an und zählt die Anmeldungen."""

    def __init__(self, *namen: str, fehler: Exception | None = None) -> None:
        """Welche Namen gelten, oder welcher Fehler jede Anmeldung trifft."""
        self.namen, self.fehler = namen, fehler
        self.versuche: list[str] = []

    async def __call__(self, host, passwort, benutzer, port=80, *, geraeteinfo=None) -> list:
        self.versuche.append(benutzer)
        if self.fehler:
            raise self.fehler
        if benutzer not in self.namen or passwort != RICHTIG:
            raise InvalidAuth
        return STRUKTUR


@contextmanager
def _netz(steuerung: Steuerung):
    ziel = "custom_components.heatnexus.config_flow."

    async def nichts(*_args, **_kwargs):
        return None

    async def kein_modbus(*_args, **_kwargs):
        return None, None

    with (
        patch(ziel + "validate_connection", steuerung),
        patch(ziel + "modbus_vorschau", kein_modbus),
        patch(ziel + "wert_lesen", nichts),
        patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
    ):
        yield


def _eintrag(hass, *systeme: tuple[str, str], kennung: str = KENNUNG):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=2,
        title="Heizung",
        unique_id=kennung,
        data={
            "name": "Heizung",
            CONF_SYSTEMS: [
                {"host": h, "password": "alt", "label": f"Haus {i}", "username": name}
                for i, (h, name) in enumerate(systeme, 1)
            ],
        },
        options={h: {"levels": ["info", "operate"]} for h, _ in systeme},
    )
    eintrag.add_to_hass(hass)
    return eintrag


def _namensfeld(ablauf: dict) -> str | None:
    """Der Vorschlag im Feld „Benutzername“; None, wenn das Formular nicht danach fragt."""
    for feld in ablauf["data_schema"].schema:
        if feld == "username":
            return (feld.description or {}).get("suggested_value") or feld.default()
    return None


async def _einrichten(hass) -> dict:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})


async def _hinzufuegen(hass) -> dict:
    eintrag = _eintrag(hass, (B, "USER"), kennung="0000BBBB0000")
    menue = await hass.config_entries.options.async_init(eintrag.entry_id)
    return await hass.config_entries.options.async_configure(
        menue["flow_id"], {"next_step_id": "steuerung_neu"}
    )


async def _neu_anmelden(hass) -> dict:
    return await _eintrag(hass, (A, "USER")).start_reauth_flow(hass)


async def _neu_konfigurieren(hass) -> dict:
    return await _eintrag(hass, (A, "USER")).start_reconfigure_flow(hass)


WEGE = [
    pytest.param(_einrichten, {"host": A}, id="einrichtung"),
    pytest.param(_hinzufuegen, {"host": A}, id="hinzufuegen"),
    pytest.param(_neu_anmelden, {"host": A}, id="neu_anmelden"),
    pytest.param(_neu_konfigurieren, {"anlage": A, "host": A}, id="neu_konfigurieren"),
]


async def _weiter(hass, ablauf: dict, eingabe: dict) -> dict:
    optionen = ablauf["handler"] != DOMAIN
    verwaltung = hass.config_entries.options if optionen else hass.config_entries.flow
    ergebnis = await verwaltung.async_configure(ablauf["flow_id"], eingabe)
    await hass.async_block_till_done()
    return ergebnis


@pytest.mark.parametrize(("beginnen", "eingabe"), WEGE)
async def test_abgelehnt_folgt_ein_versuch_und_dann_das_feld(hass, beginnen, eingabe):
    """„USER“, einmal „Service“, danach das Feld; ein eingetragener Name gilt allein."""
    steuerung = Steuerung("Keller")
    with _netz(steuerung):
        ablauf = await beginnen(hass)
        assert _namensfeld(ablauf) is None

        ablauf = await _weiter(hass, ablauf, {**eingabe, "password": RICHTIG})
        assert ablauf["errors"] == {"base": "invalid_auth"}
        assert steuerung.versuche == ["USER", "Service"]
        assert _namensfeld(ablauf) == "USER"

        ablauf = await _weiter(hass, ablauf, {**eingabe, "username": "USER", "password": RICHTIG})
        assert ablauf["errors"] == {"base": "invalid_auth"}
        assert steuerung.versuche[2:] == ["USER"]

        ablauf = await _weiter(hass, ablauf, {**eingabe, "username": "Keller", "password": "x"})
        assert _namensfeld(ablauf) == "Keller"
        ablauf = await _weiter(
            hass, ablauf, {**eingabe, "username": " Keller ", "password": RICHTIG}
        )

    assert steuerung.versuche[3:] == ["Keller", "Keller"]
    assert ablauf["type"] == "abort" or ablauf["step_id"] == "fertig"


@pytest.mark.parametrize("name", ["USER", "Service"])
async def test_die_einrichtung_speichert_den_angenommenen_namen(hass, name):
    steuerung = Steuerung(name)
    with _netz(steuerung):
        ablauf = await _weiter(hass, await _einrichten(hass), {"host": A, "password": RICHTIG})
        ergebnis = await _weiter(hass, ablauf, {"label": "Haus 1"})

    assert ergebnis["type"] == "create_entry"
    assert ergebnis["data"][CONF_SYSTEMS][0]["username"] == name
    assert steuerung.versuche == (["USER"] if name == "USER" else ["USER", "Service"])


@pytest.mark.parametrize(("beginnen", "eingabe"), WEGE)
async def test_ein_anderer_fehler_loest_keine_zweite_anmeldung_aus(hass, beginnen, eingabe):
    steuerung = Steuerung(fehler=CannotConnect())
    with _netz(steuerung):
        ablauf = await _weiter(hass, await beginnen(hass), {**eingabe, "password": RICHTIG})

    assert ablauf["errors"] == {"base": "cannot_connect"}
    assert steuerung.versuche == ["USER"]
    assert _namensfeld(ablauf) is None


@pytest.mark.parametrize("weg", ["reauth", "reconfigure"])
@pytest.mark.parametrize(
    ("gespeichert", "kennt", "versuche", "danach"),
    [
        ("Service", ("USER", "Service"), ["Service"], "Service"),
        ("Keller", ("Keller",), ["Keller"], "Keller"),
        ("USER", ("Service",), ["USER", "Service"], "Service"),
        ("Service", ("USER",), ["Service", "USER"], "USER"),
        ("Keller", ("USER", "Service"), ["Keller"], None),
    ],
)
async def test_der_gespeicherte_name_kommt_zuerst(hass, weg, gespeichert, kennt, versuche, danach):
    eintrag = _eintrag(hass, (A, gespeichert))
    steuerung = Steuerung(*kennt)
    eingabe = {"host": A} if weg == "reauth" else {"anlage": A, "host": A}
    with _netz(steuerung):
        ablauf = await getattr(eintrag, f"start_{weg}_flow")(hass)
        ergebnis = await _weiter(hass, ablauf, {**eingabe, "password": RICHTIG})

    assert steuerung.versuche == versuche
    if danach is None:
        assert _namensfeld(ergebnis) == gespeichert
    else:
        assert ergebnis["type"] == "abort"
    assert eintrag.data[CONF_SYSTEMS][0]["username"] == (danach or gespeichert)


async def test_die_vorbelegung_einer_anderen_steuerung_gilt_nicht(hass):
    """Der Name im Feld gehört zur ersten Auswahl; für die zweite Steuerung gilt ihr eigener."""
    eintrag = _eintrag(hass, (A, "Keller"), (B, "Service"))
    steuerung = Steuerung("Service")
    with _netz(steuerung):
        ablauf = await eintrag.start_reauth_flow(hass)
        ablauf = await _weiter(hass, ablauf, {"host": A, "password": "x"})
        assert _namensfeld(ablauf) == "Keller"
        await _weiter(hass, ablauf, {"host": B, "username": "Keller", "password": RICHTIG})

    assert steuerung.versuche == ["Keller", "Service"]
    assert [s["username"] for s in eintrag.data[CONF_SYSTEMS]] == ["Keller", "Service"]


async def test_ein_unlesbarer_knoten_haelt_nur_die_einrichtung_auf(hass):
    """Beim neuen Passwort zählt allein die Anmeldung, und die ist gelungen."""
    from custom_components.heatnexus.exceptions import AufbauUnlesbar

    with _netz(Steuerung(fehler=AufbauUnlesbar())):
        ablauf = await _weiter(hass, await _einrichten(hass), {"host": B, "password": RICHTIG})
        assert ablauf["errors"] == {"base": "aufbau_unlesbar"}
        eintrag = _eintrag(hass, (A, "USER"))
        ablauf = await eintrag.start_reauth_flow(hass)
        ergebnis = await _weiter(hass, ablauf, {"host": A, "password": RICHTIG})
    assert ergebnis["type"] == "abort"
    assert eintrag.data[CONF_SYSTEMS][0]["password"] == RICHTIG


async def test_die_optionen_lassen_den_namen_stehen(hass):
    from custom_components.heatnexus.optionen_uebernehmen import (
        steuerung_lesen,
        steuerungen_uebernehmen,
    )

    eintrag = _eintrag(hass, (A, "Keller"))
    eingabe = steuerung_lesen({}, {"label": "Haus 9"}, [])
    steuerungen_uebernehmen(hass, eintrag, {A: eingabe}, {})

    system = eintrag.data[CONF_SYSTEMS][0]
    assert (system["username"], system["label"]) == ("Keller", "Haus 9")
