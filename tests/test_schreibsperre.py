"""Datenpunkte, die angezeigt, aber nicht geschrieben werden."""

from __future__ import annotations

import asyncio

import pytest

from .conftest import requires_ha
from .test_plattformen import _entitaet

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def sperre():
    from custom_components.heatnexus import schreibsperre

    return schreibsperre


def _kessel(knoten: int, gnmn: str = "0/7") -> dict:
    return {"oid": f"/1/{knoten}/0/{gnmn}/0", "fct_type": 9}


def test_fernzugriff_wird_nie_geschrieben(sperre):
    for fct_type in (7, 14):
        beschreibung = {"oid": "/1/60/4/51/114/0", "fct_type": fct_type}
        assert sperre.grund(beschreibung, []) == "schreiben_fernzugriff"


def test_an_zwei_kesseln_bleiben_kombikessel_uhrzeit_und_konfiguration_beim_bediengeraet(sperre):
    alle = [_kessel(60), _kessel(65)]
    for gnmn in ("20/118", "2/72", "59/7"):
        assert sperre.grund(_kessel(65, gnmn), alle) == "schreiben_zwei_kessel"


def test_an_einem_kessel_bleibt_alles_schreibbar(sperre):
    alle = [_kessel(60), _kessel(60, "2/1")]
    assert sperre.grund(_kessel(60, "59/7"), alle) is None
    assert sperre.grund(_kessel(60, "3/50"), [_kessel(60), _kessel(65)]) is None


def test_die_entitaet_weist_den_schreibversuch_ab():
    from custom_components.heatnexus.exceptions import WindhagerWriteError
    from custom_components.heatnexus.select import WindhagerSelect

    entity, koordinator = _entitaet(
        WindhagerSelect,
        {"/1/60/4/51/114/0": "0"},
        oid="/1/60/4/51/114/0",
        type="select",
        fct_type=7,
        enum_texte={"0": "Aus", "1": "Ein"},
    )
    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(entity.async_select_option("Ein"))
    assert fehler.value.translation_key == "schreiben_fernzugriff"
    assert koordinator.client.geschrieben == []
