"""Der Dienst „Heizkreis umbenennen“: Objekt 4/5, Untertyp 9, höchstens 20 Byte."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


def _klima(nachgelesen: str | None = "Wohnhaus"):
    from custom_components.heatnexus.climate import WindhagerThermostatClimate

    from .test_plattformen import FakeCoordinator

    koordinator = FakeCoordinator({})
    koordinator.client.write_object = AsyncMock()
    # Die Steuerung füllt den Namen mit Leerzeichen auf 20 Byte auf.
    gelesen = {"value": nachgelesen.ljust(20) if nachgelesen is not None else None}
    koordinator.client.fetch_object = AsyncMock(return_value=(gelesen, 200))
    return WindhagerThermostatClimate(
        koordinator, {"id": "SN1-15-0", "name": "Heizkreis", "prefix": "/1/15/0"}
    )


async def test_der_name_geht_als_textobjekt_an_die_steuerung(hass):
    klima = _klima()
    klima.hass = hass

    await klima.async_umbenennen("Wohnhaus")

    oid, rumpf, schluessel = klima.coordinator.client.write_object.call_args.args
    assert oid == "/1/15/0/4/5/0"
    assert rumpf == {"OID": oid, "typeId": 30, "subtypeId": 9, "value": "Wohnhaus"}
    assert schluessel == "name_abgelehnt"


async def test_ein_name_ueber_20_byte_wird_abgelehnt(hass):
    """Umlaute zählen doppelt: 19 Zeichen mit zwei Umlauten sind 21 Byte."""
    from custom_components.heatnexus.exceptions import WindhagerValueError

    klima = _klima()
    klima.hass = hass

    with pytest.raises(WindhagerValueError):
        await klima.async_umbenennen("Fußbodenheizung Süd")

    klima.coordinator.client.write_object.assert_not_awaited()


async def test_reste_hinter_dem_nul_zaehlen_nicht(hass):
    """Ein kürzerer Name endet mit NUL; dahinter kann der alte Name stehen."""
    klima = _klima("Haus\x00nhaus")
    klima.hass = hass

    await klima.async_umbenennen("Haus")

    klima.coordinator.client.write_object.assert_awaited_once()
    assert klima.coordinator.client.write_object.call_args.args[1]["value"] == "Haus"


async def test_ein_bestaetigter_aber_nicht_uebernommener_name_wird_gemeldet(hass):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    klima = _klima(nachgelesen="Heizkreis 1")
    klima.hass = hass

    with pytest.raises(WindhagerWriteError) as fehler:
        await klima.async_umbenennen("Wohnhaus")

    assert fehler.value.translation_key == "name_nicht_uebernommen"


async def test_ein_name_ohne_wert_beim_nachlesen_gilt_nicht_als_abgelehnt(hass):
    """Liefert die Steuerung beim Nachlesen keinen Wert, ist nichts zu prüfen."""
    klima = _klima(nachgelesen=None)
    klima.hass = hass

    await klima.async_umbenennen("Wohnhaus")

    klima.coordinator.client.write_object.assert_awaited_once()
