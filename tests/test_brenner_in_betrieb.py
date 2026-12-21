"""„Brenner in Betrieb“ und die Brennerphase je Baureihe."""

from __future__ import annotations

import pytest

from .anlagenkatalog import UMFAENGE, erkennen
from .conftest import requires_ha

pytestmark = requires_ha()

FLAMME = ("0350", "0400", "0410", "0420", "0421", "0422", "0430", "0510", "0511", "0512", "0513")
OHNE_FLAMME = ("0000", "0002", "0210", "0220", "0320", "0331", "0341", "9900", "9901")


def _sensor(fct_type: int, werte: dict[str, str]):
    from custom_components.heatnexus import geraete
    from custom_components.heatnexus.binary_sensor import WindhagerBinarySensor

    from .test_plattformen import _entitaet

    (eintrag,) = [e for e in geraete.ENTITAETEN[fct_type] if e.get("key_suffix") == "brenner"]
    entity, koordinator = _entitaet(
        WindhagerBinarySensor,
        {f"/1/60/0/{a}/0": w for a, w in werte.items()},
        type=eintrag["platform"],
        oid=f"/1/60/0{eintrag['oid']}",
        an_bei=eintrag["an_bei"],
        phase=eintrag["phase"],
        fct_type=fct_type,
    )
    return entity, koordinator


@pytest.mark.parametrize("fct_type", [9, 10, 25])
def test_der_brenner_laeuft_von_der_flammenstabilisierung_bis_zum_ausbrand(fct_type):
    for phase in FLAMME:
        assert _sensor(fct_type, {"2/1": "3", "20/108": f"1001{phase}"})[0].is_on is True, phase
    for phase in OHNE_FLAMME:
        assert _sensor(fct_type, {"2/1": "8", "20/108": f"1001{phase}"})[0].is_on is False, phase


@pytest.mark.parametrize(("fct_type", "an"), [(9, False), (25, False), (10, True)])
def test_beim_anheizen_brennt_nur_der_holzkessel(fct_type, an):
    assert _sensor(fct_type, {"2/1": "3", "20/108": "10010340"})[0].is_on is an


@pytest.mark.parametrize("zustand", [None, "0", "1001", "100104ff", "1001zzzz"])
@pytest.mark.parametrize(
    ("fct_type", "laeuft"), [(9, {7, 8, 17}), (25, {7, 8, 17}), (10, {7, 8, 15, 16, 17})]
)
def test_ohne_lesbare_brennerphase_entscheidet_die_betriebsphase(fct_type, laeuft, zustand):
    zusatz = {} if zustand is None else {"20/108": zustand}
    an = {w for w in range(18) if _sensor(fct_type, {"2/1": str(w), **zusatz})[0].is_on}
    assert an == laeuft


def test_ohne_beide_werte_bleibt_der_zustand_offen():
    assert _sensor(9, {})[0].is_on is None


def test_der_betriebszustand_wird_nur_gelesen_wo_die_anlage_ihn_fuehrt():
    entity, koordinator = _sensor(9, {"2/1": "8"})
    koordinator.client.oids = {"/1/60/0/2/1/0"}
    assert entity._zusaetzlich_im_abruf == []
    koordinator.client.oids.add("/1/60/0/20/108/0")
    assert entity._zusaetzlich_im_abruf == ["/1/60/0/20/108/0"]


@pytest.mark.parametrize("umfang", sorted(UMFAENGE))
@pytest.mark.parametrize(
    ("anlage", "kessel"),
    [("biowin-1415-puffer", 1), ("purowin-uml-puffer", 1), ("logwin-puffer", 1), ("duowin", 2)],
)
async def test_jeder_kessel_bekommt_den_sensor_neben_seiner_betriebsphase(anlage, kessel, umfang):
    client, _, _ = await erkennen(anlage, umfang)
    erg = client.devices
    brenner = [d for d in erg if str(d["id"]).endswith("-2-1-0-brenner")]
    assert [d["name"] for d in brenner] == ["Brenner in Betrieb"] * kessel
    assert all(d["type"] == "binary_sensor" and d["enabled_default"] for d in brenner)
    phasen = [d for d in erg if str(d["id"]).endswith("-2-1-0")]
    assert [d["name"] for d in phasen] == ["Betriebsphase"] * kessel


@pytest.mark.parametrize(
    ("fct_type", "phase"), [(9, "zuendphase"), (25, "zuendphase"), (10, "anheizen")]
)
def test_die_zuendphase_heisst_nur_am_holzkessel_anheizen(fct_type, phase):
    from custom_components.heatnexus.sensor import WindhagerEnumSensor

    from .test_plattformen import _entitaet

    entity, _ = _entitaet(
        WindhagerEnumSensor,
        {"/1/60/0/9/75/0": "10010340"},
        type="enum_sensor",
        enum="20/108",
        fct_type=fct_type,
    )
    assert entity.extra_state_attributes["brennerphase"] == phase
