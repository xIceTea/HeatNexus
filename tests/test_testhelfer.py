"""Gemeinsame Testhelfer aus `conftest.py`."""

from __future__ import annotations

import sys

import pytest

from .conftest import PAKET, load_standalone


@pytest.fixture
def frisches_schema():
    """Das Paket `schema` aus dem Modulspeicher nehmen und danach zurücklegen."""
    praefix = f"{PAKET}.schema"
    alt = {n: m for n, m in sys.modules.items() if n == praefix or n.startswith(f"{praefix}.")}
    for name in alt:
        del sys.modules[name]
    yield
    for name in [n for n in sys.modules if n == praefix or n.startswith(f"{praefix}.")]:
        del sys.modules[name]
    sys.modules.update(alt)


def test_ein_vorab_geladenes_untermodul_haengt_am_paket(frisches_schema):
    """Die Reihenfolge der Testdateien entscheidet nicht über die Attribute des Pakets."""
    werte = load_standalone("schema.werte")
    schema = load_standalone("schema")
    assert schema.werte is werte
