"""Verhalten des zyklischen Abrufs, wenn die Anlage nicht antwortet.

Eine Steuerung, die gerade neu startet oder unter Last steht, bekommt sonst
alle dreißig Sekunden eine volle Runde Anfragen und kommt nicht zur Ruhe.
Deshalb wird der Abstand nach jedem Fehlschlag verdoppelt – und, genauso
wichtig, nach der ersten gelungenen Antwort wieder auf den gewählten Takt
zurückgestellt. Ohne das Zurückstellen bliebe die Anlage nach einer einzigen
Störung dauerhaft im Fünf-Minuten-Takt.
"""

from __future__ import annotations

import contextlib
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

# **Vor** dem ersten Test importieren, nicht darin. Sobald die Fixture `hass`
# läuft, zeigt `custom_components` auf das Testverzeichnis der Testumgebung,
# und die eigene Integration ist von dort aus nicht mehr zu finden.
if not ha_fehlt():
    from custom_components.heatnexus.const import BACKOFF_MAX
    from custom_components.heatnexus.coordinator import WindhagerDataUpdateCoordinator


@pytest.fixture
def coordinator(hass):
    eintrag = MagicMock()
    eintrag.data = {"name": "Heizhaus"}
    eintrag.title = "Heizhaus"
    eintrag.entry_id = "abc123"
    client = MagicMock()
    client.ist_touch = False
    # Eine Attrappe liefert sonst auch für Zähler wieder eine Attrappe, und der
    # Vergleich mit einer Zahl scheitert.
    client.auth_errors = 0
    client.fetch_all = AsyncMock(return_value={"oids": {}, "devices": []})
    client.geraeteliste = []
    return WindhagerDataUpdateCoordinator(
        hass, client, eintrag, "192.0.2.1", "Heizhaus", MagicMock(), update_interval=30
    )


async def test_ohne_stoerung_bleibt_der_takt(coordinator):
    await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=30)


async def test_nach_fehlschlaegen_wird_der_abstand_groesser(coordinator):
    """Solange noch kein Wert dasteht, ist die Zeitüberschreitung ein Fehlschlag.

    Ein leeres Ergebnis als *Erfolg* abzulegen hieß, dass jeder Leser der
    Koordinatordaten eine Anlage ohne Datenpunkte sah. Der Abstand wächst
    trotzdem – darum geht es hier.
    """
    from homeassistant.helpers.update_coordinator import UpdateFailed

    coordinator.client.fetch_all.side_effect = TimeoutError("keine Antwort")

    with contextlib.suppress(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=60)

    with contextlib.suppress(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=120)


async def test_der_abstand_waechst_nicht_ins_unendliche(coordinator):
    from homeassistant.helpers.update_coordinator import UpdateFailed

    coordinator.client.fetch_all.side_effect = TimeoutError("keine Antwort")
    for _ in range(10):
        with contextlib.suppress(UpdateFailed):
            await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=BACKOFF_MAX)


async def test_die_erste_antwort_stellt_den_takt_zurueck(coordinator):
    """Der Punkt, an dem so etwas sonst hängen bleibt."""
    from homeassistant.helpers.update_coordinator import UpdateFailed

    coordinator.client.fetch_all.side_effect = TimeoutError("keine Antwort")
    with contextlib.suppress(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=60)

    coordinator.client.fetch_all.side_effect = None
    await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=30)
    assert coordinator._fehlschlaege == 0


async def test_ein_einzelner_fehler_haelt_die_werte(coordinator):
    """Ein Fehlschlag darf die Entitäten nicht stilllegen, solange Werte dastehen."""
    from homeassistant.helpers.update_coordinator import UpdateFailed

    daten = await coordinator._async_update_data()
    coordinator.data = daten

    coordinator.client.fetch_all.side_effect = OSError("Verbindung abgebrochen")
    assert await coordinator._async_update_data() == daten
    assert await coordinator._async_update_data() == daten

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_ohne_werte_bleibt_der_fehler_ein_fehler(coordinator):
    from homeassistant.helpers.update_coordinator import UpdateFailed

    coordinator.client.fetch_all.side_effect = OSError("Verbindung abgebrochen")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_ein_eigener_fehler_zaehlt_nicht_als_ausfall_der_anlage(coordinator, caplog):
    """Ein Programmfehler steht mit Traceback im Protokoll, ohne Abstand und ohne Störung."""
    from homeassistant.helpers.update_coordinator import UpdateFailed

    coordinator.data = await coordinator._async_update_data()
    coordinator.client.fetch_all.side_effect = KeyError("oids")
    coordinator._stoerung_melden = MagicMock()

    for _ in range(3):
        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()

    assert coordinator._fehlschlaege == 0
    assert coordinator.update_interval == timedelta(seconds=30)
    coordinator._stoerung_melden.assert_not_called()
    assert any(r.exc_info and r.exc_info[0] is KeyError for r in caplog.records)


@pytest.mark.parametrize("fehler", [TimeoutError("keine Antwort"), OSError("abgebrochen")])
async def test_ein_fehlschlag_liefert_die_aktuelle_geraeteliste(coordinator, fehler):
    """Nach dem Einlesen gilt die volle Liste, auch wenn der Abruf danach scheitert.

    Sonst gleicht das Stilllegen gegen die Teilliste von davor ab.
    """
    teil = [{"id": "a"}]
    voll = [{"id": "a"}, {"id": "b"}]
    coordinator.data = {"oids": {"/1/60/0/0/7/0": "61.5"}, "devices": teil}
    coordinator.client.geraeteliste = voll
    coordinator.client.fetch_all.side_effect = fehler

    daten = await coordinator._async_update_data()

    assert daten["devices"] == voll
    assert daten["oids"] == {"/1/60/0/0/7/0": "61.5"}


async def test_nur_ein_gelungener_abruf_gilt_als_gelesen(coordinator):
    """Die ersten Fehlschläge liefern den alten Stand; frisch ist er damit nicht."""
    assert coordinator.gelesen_um is None
    await coordinator._async_update_data()
    gelesen = coordinator.gelesen_um
    assert gelesen is not None

    coordinator.data = {"oids": {}, "devices": []}
    coordinator.client.fetch_all.side_effect = OSError("abgebrochen")
    await coordinator._async_update_data()
    assert coordinator.gelesen_um == gelesen


async def test_nach_einem_fehler_nicht_oefter_als_im_gewaehlten_takt(coordinator):
    """Wer den Abruf auf zehn Minuten stellt, bekommt bei einem Ausfall keinen kürzeren Abstand."""
    from homeassistant.helpers.update_coordinator import UpdateFailed

    coordinator._takt = 2 * BACKOFF_MAX
    coordinator.client.fetch_all.side_effect = TimeoutError("keine Antwort")
    with contextlib.suppress(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=2 * BACKOFF_MAX)


async def test_ein_bleibender_fehler_steht_einmal_im_protokoll(coordinator, caplog):
    from homeassistant.helpers.update_coordinator import UpdateFailed

    coordinator.client.fetch_all.side_effect = KeyError("intern")
    for _ in range(3):
        with contextlib.suppress(UpdateFailed):
            await coordinator._async_update_data()
    zeilen = [r for r in caplog.records if "Unerwarteter Fehler" in r.message]
    assert [r.levelname for r in zeilen if r.levelname == "ERROR"] == ["ERROR"]


async def test_wechselnder_fehlertext_fuellt_das_protokoll_nicht(coordinator, caplog):
    """Nach einer Erholung meldet sich derselbe Fehler wieder."""
    from homeassistant.helpers.update_coordinator import UpdateFailed

    async def scheitern(*_a, **_k):
        raise RuntimeError(f"Zustand {object()!r} {len(caplog.records)}")

    gut = coordinator.client.fetch_all

    async def abrufen(quelle):
        coordinator.client.fetch_all = quelle
        with contextlib.suppress(UpdateFailed):
            await coordinator._async_update_data()

    def fehler() -> int:
        return sum(
            r.levelname == "ERROR" and "Unerwarteter Fehler" in r.message for r in caplog.records
        )

    for _ in range(3):
        await abrufen(scheitern)
    assert fehler() == 1
    await abrufen(gut)
    await abrufen(scheitern)
    assert fehler() == 2
