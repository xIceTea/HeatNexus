"""Befunde zum Haus: Wärmespeicher; die Heizgrenze prüft `test_befund_heizgrenze.py`."""

from __future__ import annotations

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def haus():
    load_standalone("befund")
    return load_standalone("befund.haus")


def test_waermespeicher_rechnet_die_nacht(haus):
    modell = {
        "auskuehlzeit_h": 36.0,
        "sonne_k_h": 0.09,
        "fehler": 0.49,
        "fehler_bleibt": 0.56,
        "vergleiche": 9,
        "tage": 13,
        "status": "aktiv",
    }
    befund = haus.waermespeicher(modell, raum=21.9, aussen=6.8)
    assert befund.wert == 36.0
    assert befund.stufe == "belastbar"
    assert befund.angaben["nacht"]["nach"] == pytest.approx(18.9, abs=0.05)
    assert befund.angaben["ziel"] == pytest.approx(0.45, abs=0.005)


def test_waermespeicher_bleibt_ohne_wert_bis_das_modell_freigegeben_ist(haus):
    modell = {"auskuehlzeit_h": 8.5, "status": "beobachtet", "vergleiche": 1, "tage": 14}
    befund = haus.waermespeicher(modell, raum=21.0, aussen=5.0)
    assert (befund.status, befund.wert) == ("sammelt", None)
    assert (befund.angaben["vergleiche"], befund.angaben["tage"]) == (1, 14)


def test_waermespeicher_ohne_modell(haus):
    assert haus.waermespeicher({"status": "lernt"}, 21.0, 5.0).status == "sammelt"
    assert haus.waermespeicher(None, 21.0, 5.0).status == "braucht_daten"


def test_waermespeicher_nennt_wie_viele_vergleichstage_die_freigabe_braucht(haus):
    """Die Kachel zeigt den Fortschritt; die Schwelle ist die der Freigabe im Hausmodell."""
    hausmodell = load_standalone("automatik.hausmodell")
    modell = {"status": "beobachtet", "auskuehlzeit_h": 40.0, "vergleiche": 1, "tage": 13}
    befund = haus.waermespeicher(modell, raum=21.0, aussen=5.0)
    assert befund.status == "sammelt"
    assert befund.angaben["vergleiche"] == 1
    assert befund.angaben["noetig"] == hausmodell.FREIGABE_TAGE
