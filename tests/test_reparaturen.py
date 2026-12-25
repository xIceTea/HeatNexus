"""Was passiert, wenn die Anlage nicht mehr antwortet oder abweist.

Zwei Fälle, die vorher still blieben:

* **Das Passwort stimmt nicht mehr.** Die Anlage wies jede Anfrage ab, die
  Entitäten standen auf „nicht verfügbar", und niemand sagte, woran es liegt.
  Jetzt fragt Home Assistant von sich aus nach.
* **Die Anlage ist weg.** Statt einer Benachrichtigung, die man wegklickt und
  die nie wiederkommt, steht das Problem in den Reparaturen – und verschwindet
  von selbst, sobald wieder Werte kommen.
"""

from __future__ import annotations

import contextlib
import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():
    from homeassistant.exceptions import ConfigEntryAuthFailed
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.helpers.update_coordinator import UpdateFailed

    from custom_components.heatnexus import coordinator as modul
    from custom_components.heatnexus.const import AUTH_FEHLER_GRENZE, DOMAIN
    from custom_components.heatnexus.coordinator import WindhagerDataUpdateCoordinator
    from custom_components.heatnexus.hinweise import hinweis_kennung


@pytest.fixture
def coordinator(hass):
    eintrag = MagicMock()
    eintrag.data = {"name": "Heizhaus"}
    eintrag.title = "Heizhaus"
    eintrag.entry_id = "abc123"
    client = MagicMock()
    client.auth_errors = 0
    client.ist_touch = False
    client.fetch_all = AsyncMock(return_value={"oids": {}, "devices": []})
    return WindhagerDataUpdateCoordinator(
        hass, client, eintrag, "192.0.2.1", "Heizhaus", MagicMock(), update_interval=30
    )


def _stoerung(hass, coordinator):
    return ir.async_get(hass).async_get_issue(
        DOMAIN,
        hinweis_kennung("nicht_erreichbar", coordinator.host, coordinator.config_entry.entry_id),
    )


async def test_ein_einzelner_abgewiesener_zugriff_zaehlt_nicht(coordinator):
    """Die Steuerung vergibt ihre Nonce nur einmal - ein 401 ist Alltag."""
    coordinator.client.auth_errors = AUTH_FEHLER_GRENZE - 1

    daten = await coordinator._async_update_data()

    assert daten == {"oids": {}, "devices": []}


async def test_mehrere_abweisungen_fragen_nach_dem_passwort(coordinator):
    coordinator.client.auth_errors = AUTH_FEHLER_GRENZE
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_eine_stumme_anlage_landet_in_den_reparaturen(hass, coordinator):
    coordinator.client.fetch_all.side_effect = TimeoutError("keine Antwort")
    for _ in range(3):
        with contextlib.suppress(UpdateFailed):
            await coordinator._async_update_data()

    eintrag = _stoerung(hass, coordinator)
    assert eintrag is not None
    assert eintrag.severity == ir.IssueSeverity.ERROR
    assert eintrag.translation_placeholders["anlage"] == "Heizhaus"


async def test_der_eintrag_verschwindet_von_selbst(hass, coordinator):
    """Der Teil, der bei Reparatureinträgen gern fehlt."""
    coordinator.client.fetch_all.side_effect = TimeoutError("keine Antwort")
    for _ in range(3):
        with contextlib.suppress(UpdateFailed):
            await coordinator._async_update_data()
    assert _stoerung(hass, coordinator) is not None

    coordinator.client.fetch_all.side_effect = None
    await coordinator._async_update_data()
    assert _stoerung(hass, coordinator) is None


def _zirkulation(hass, coordinator):
    return ir.async_get(hass).async_get_issue(
        DOMAIN,
        hinweis_kennung(
            "zirkulation_ohne_ein", coordinator.host, coordinator.config_entry.entry_id
        ),
    )


def _programm(wert):
    return {"/1/15/0/5/65/0": [{"switchPoints": [{"time": "06:00", "value": wert}]}]}


async def test_zirkulation_ohne_ein_landet_in_den_reparaturen(hass, coordinator):
    coordinator.client.fetch_all.return_value = {
        "oids": {"/1/15/0/5/6/0": "1"},
        "objects": _programm(0),
    }
    await coordinator._async_update_data()

    eintrag = _zirkulation(hass, coordinator)
    assert eintrag is not None
    assert eintrag.severity == ir.IssueSeverity.WARNING
    assert eintrag.translation_placeholders["anlage"] == "Heizhaus"


async def test_zirkulation_mit_ein_nimmt_den_eintrag_zurueck(hass, coordinator):
    coordinator.client.fetch_all.return_value = {
        "oids": {"/1/15/0/5/6/0": "1"},
        "objects": _programm(0),
    }
    await coordinator._async_update_data()
    coordinator.client.fetch_all.return_value = {
        "oids": {"/1/15/0/5/6/0": "1"},
        "objects": _programm(1),
    }
    await coordinator._async_update_data()
    assert _zirkulation(hass, coordinator) is None


# ---------------------------------------------------------------------------
# Was im Protokoll landet
# ---------------------------------------------------------------------------
def _zeilen(caplog) -> list:
    """Was mit der Vorgabe `info` zu dieser Anlage im Protokoll steht."""
    return [
        z for z in caplog.records if z.levelno >= logging.INFO and "192.0.2.1" in z.getMessage()
    ]


@pytest.mark.parametrize("fehler", [TimeoutError("keine Antwort"), OSError("abgebrochen")])
async def test_ausfall_und_rueckkehr_stehen_je_einmal_im_protokoll(coordinator, caplog, fehler):
    """Eine Anlage, die eine Nacht lang weg ist, füllt sonst das Protokoll."""
    coordinator.client.geraeteliste = []
    with caplog.at_level(logging.INFO):
        await coordinator.async_refresh()
        coordinator.client.fetch_all.side_effect = fehler
        for _ in range(6):
            await coordinator.async_refresh()
        ausfall = _zeilen(caplog)
        caplog.clear()
        coordinator.client.fetch_all.side_effect = None
        for _ in range(2):
            await coordinator.async_refresh()

    assert len(ausfall) == 1
    # Ältere Fassungen von Home Assistant kennen nur den Fehler.
    kennt_unerreichbar = modul.UpdateFailedUnreachable is not UpdateFailed
    assert ausfall[0].levelno == (logging.INFO if kennt_unerreichbar else logging.ERROR)
    assert [z.levelno for z in _zeilen(caplog)] == [logging.INFO]


async def test_ein_verpasster_abruf_ist_kein_ausfall(coordinator, caplog):
    """Die Werte bleiben stehen, also steht auch nichts im Protokoll."""
    coordinator.client.geraeteliste = []
    with caplog.at_level(logging.INFO):
        await coordinator.async_refresh()
        coordinator.client.fetch_all.side_effect = TimeoutError("keine Antwort")
        await coordinator.async_refresh()
        coordinator.client.fetch_all.side_effect = None
        await coordinator.async_refresh()

    assert coordinator.last_update_success
    assert not _zeilen(caplog)


@pytest.mark.parametrize(
    ("fehler", "unerreichbar"),
    [(TimeoutError("keine Antwort"), True), (OSError("weg"), True), (KeyError("oids"), False)],
)
async def test_nur_ein_ausfall_gilt_als_unerreichbar(
    coordinator, monkeypatch, fehler, unerreichbar
):
    """Ein Fehler im eigenen Code bleibt für Home Assistant ein Fehler."""

    class Unerreichbar(UpdateFailed):
        pass

    monkeypatch.setattr(modul, "UpdateFailedUnreachable", Unerreichbar)
    coordinator.client.fetch_all.side_effect = fehler
    with pytest.raises(UpdateFailed) as gefangen:
        await coordinator._async_update_data()
    assert isinstance(gefangen.value, Unerreichbar) is unerreichbar


async def test_ohne_stoerung_bleibt_das_protokoll_still(coordinator, caplog):
    with caplog.at_level("INFO"):
        await coordinator._async_update_data()
        await coordinator._async_update_data()
    assert not [satz for satz in caplog.messages if "192.0.2.1" in satz]


# ---------------------------------------------------------------------------
# Zeitfenster eines Abrufs
# ---------------------------------------------------------------------------
async def test_der_erste_abruf_bekommt_mehr_zeit(coordinator, monkeypatch):
    """Beim ersten Abruf ist jede Poll-Klasse fällig – auch die trägen.

    Auf einer Anlage mit knapp zwei Sekunden je Anfrage passte das nicht in
    dreißig Sekunden; der Abruf lief in die Zeitüberschreitung und es stand
    kein einziger Wert da.
    """
    fenster = []
    monkeypatch.setattr(modul.asyncio, "timeout", lambda s: fenster.append(s) or _offen())

    coordinator.client.erster_abruf = True
    await coordinator._async_update_data()
    coordinator.client.erster_abruf = False
    await coordinator._async_update_data()

    assert fenster == [modul.ERSTABRUF_TIMEOUT, modul.ABRUF_TIMEOUT]
    assert modul.ERSTABRUF_TIMEOUT > modul.ABRUF_TIMEOUT


def _offen():
    """Ein Zeitfenster, das nie zuschlägt – gemessen wird nur seine Größe."""
    return contextlib.nullcontext()


async def test_ohne_vorherige_werte_ist_die_zeitueberschreitung_ein_fehlschlag(coordinator):
    """Ein leeres Ergebnis darf nicht als Erfolg abgelegt werden.

    Sonst sieht jeder Leser der Koordinatordaten eine Anlage ohne Datenpunkte.
    Daran hing in 1.5.0-beta.9 die Stilllegung sämtlicher Entitäten.
    """
    coordinator.client.fetch_all.side_effect = TimeoutError("keine Antwort")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.data is None


async def test_mit_vorherigen_werten_bleiben_diese_stehen(coordinator):
    """Ein einzelner verpasster Abruf soll die Anzeige nicht leeren."""
    coordinator.data = {"oids": {"/1/15/0/0/7/0": "42"}, "devices": [{"id": "a"}]}
    coordinator.client.geraeteliste = [{"id": "a"}]
    coordinator.client.fetch_all.side_effect = TimeoutError("keine Antwort")

    assert await coordinator._async_update_data() == coordinator.data


@pytest.mark.parametrize("hinweis", ["moduluhren", "energy_pilot"])
async def test_hinweise_gehen_mit_ihrer_steuerung(hass, hinweis):
    """Der Hinweis der entfernten Adresse fällt weg, der einer anderen bleibt."""
    from custom_components.heatnexus import energy_pilot, moduluhren
    from custom_components.heatnexus.repairs import adresshinweise_entfernen

    def kennung(host: str) -> str:
        if hinweis == "moduluhren":
            return moduluhren.kennung("abc123", host)
        return energy_pilot.hinweis_kennung(MagicMock(entry_id="abc123"), host)

    for host in ("192.0.2.20", "192.0.2.21"):
        ir.async_create_issue(
            hass,
            DOMAIN,
            kennung(host),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=hinweis,
        )
    adresshinweise_entfernen(hass, "abc123", "192.0.2.20")
    register = ir.async_get(hass)
    assert register.async_get_issue(DOMAIN, kennung("192.0.2.20")) is None
    assert register.async_get_issue(DOMAIN, kennung("192.0.2.21")) is not None
