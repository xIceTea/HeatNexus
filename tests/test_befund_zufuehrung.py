"""Freigabezeit der Saugzuführung gegen die Reichweite einer Vollbefüllung."""

from __future__ import annotations

from datetime import time
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

KESSEL = "/1/60/0"
GROESSEN = {10: 19, 15: 14, 21: 10, 26: 8}


def _anlage(klasse: str = "1415", **werte: str) -> SimpleNamespace:
    """Eine BioWIN 2 mit 21 kW, die von 20:00 bis 06:30 Uhr nicht zuführt."""
    gelesen = {"14/19": "2", "14/11": "06:30", "14/10": "20:00", "39/61": "21.0"}
    gelesen |= {k.replace("_", "/"): v for k, v in werte.items()}
    # `39/61` Nennleistung meldet die Steuerung, ohne dass die Erkennung sie beschreibt.
    adressen = [*(a for a in gelesen if a != "39/61"), "0/11", "2/80"]
    return SimpleNamespace(
        client=SimpleNamespace(geraeteklasse={"60": klasse}),
        data={
            "devices": [
                {"oid": f"{KESSEL}/{a}/0", "fct_type": 9, "device_id": "SN1-60-0"} for a in adressen
            ],
            "oids": {f"{KESSEL}/{a}/0": w for a, w in gelesen.items()},
        },
    )


@pytest.mark.parametrize(("nenn", "reicht"), GROESSEN.items())
def test_der_hinweis_kommt_erst_ueber_der_reichweite(nenn, reicht):
    from custom_components.heatnexus.befund.zufuehrung import hinweis
    from custom_components.heatnexus.geraete.biowin import BEFUND

    tabelle = BEFUND["zufuehrung"]["brenndauer_h"]
    ende = time(12, 0)
    genau = (12 + reicht) % 24
    assert hinweis(2.0, time(genau, 0), ende, float(nenn), tabelle) is None
    assert hinweis(2.0, time(genau, 1), ende, float(nenn), tabelle) == {
        "von": "12:00",
        "bis": f"{genau:02d}:01",
        "reicht_h": reicht,
    }


@pytest.mark.parametrize(
    ("beginn", "ende", "stunden"),
    [
        (time(7, 0), time(20, 0), 11.0),
        (time(20, 0), time(7, 0), 13.0),
        (time(0, 0), time(23, 30), 0.5),
        (time(7, 0), time(7, 0), None),
    ],
)
def test_die_sperrzeit_rechnet_ueber_mitternacht(beginn, ende, stunden):
    from custom_components.heatnexus.befund.zufuehrung import gesperrt_h

    assert gesperrt_h(beginn, ende) == stunden


def test_die_anlage_meldet_den_hinweis():
    from custom_components.heatnexus.befund.zufuehrung import abruf, hinweise

    anlage = _anlage()
    assert hinweise(anlage) == [
        {"von": "20:00", "bis": "06:30", "reicht_h": 10, "geraet": "SN1-60-0"}
    ]
    assert abruf(anlage) == {f"{KESSEL}/{a}/0" for a in ("14/19", "14/11", "14/10", "39/61")}


def test_ohne_freigabezeit_wird_nur_die_betriebsart_gelesen():
    from custom_components.heatnexus.befund.zufuehrung import abruf

    assert abruf(_anlage(**{"14_19": "1"})) == {f"{KESSEL}/14/19/0"}


@pytest.mark.parametrize(
    "abweichung",
    [
        {"14_19": "1"},
        {"14_19": "3"},
        {"39_61": "12.0"},
        {"14_11": ""},
        {"klasse": "2009"},
    ],
)
def test_ohne_freigabezeit_oder_bekannte_groesse_bleibt_der_hinweis_aus(abweichung):
    from custom_components.heatnexus.befund.zufuehrung import hinweise

    assert hinweise(_anlage(**abweichung)) == []
