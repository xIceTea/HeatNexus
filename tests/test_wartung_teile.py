"""Die Wartung nennt zu jeder Zeile ihren Anlagenteil."""

from __future__ import annotations

from .conftest import requires_ha

pytestmark = requires_ha()


def _e(entity_id: str, name: str) -> dict:
    return {
        "entity_id": entity_id,
        "name": name,
        "bereich": "sensor",
        "hat_wert": True,
        "schluessel": None,
        "kategorie": None,
    }


def test_betriebsstunden_von_kessel_und_waermepumpe_bleiben_unterscheidbar():
    from custom_components.heatnexus.panel.wartung import wartung

    anlage = {
        "teile": [
            {"name": "BioWIN", "entitaeten": [_e("sensor.k", "Betriebsstunden")]},
            {"name": "AeroWIN", "entitaeten": [_e("sensor.w", "Betriebsstunden")]},
        ]
    }
    zeilen = [z for liste in wartung(anlage).values() if isinstance(liste, list) for z in liste]
    assert {(z["entity"], z["teil"]) for z in zeilen} >= {
        ("sensor.k", "BioWIN"),
        ("sensor.w", "AeroWIN"),
    }


def test_befuellgrad_lagerraum_steht_beim_brennstoff():
    """Den Befüllgrad setzt die Steuerung nach einer Lieferung zurück; er gehört zum Lager."""
    from custom_components.heatnexus.panel.wartung import wartung

    befuellgrad = _e("sensor.b", "Befüllgrad Lagerraum") | {"adresse": "43/78"}
    anlage = {"teile": [{"name": "BioWIN", "kennung": "SN1-1-0", "entitaeten": [befuellgrad]}]}
    teile = wartung(anlage)
    assert [z["entity"] for z in teile["brennstoff"]] == ["sensor.b"]
    assert teile["weitere"] == []


def test_brennstoffverbrauch_steht_nur_beim_brennstoff():
    """Ein Zähler des Brennstoffs steht in seiner Karte, nicht noch einmal unter den Zählerständen."""
    from custom_components.heatnexus.panel.wartung import wartung

    verbrauch = _e("sensor.v", "Brennstoffverbrauch gesamt") | {"state_class": "total_increasing"}
    starts = _e("sensor.s", "Brennerstarts") | {"state_class": "total_increasing"}
    anlage = {
        "teile": [{"name": "BioWIN", "kennung": "SN1-1-0", "entitaeten": [verbrauch, starts]}]
    }
    teile = wartung(anlage)
    assert [z["entity"] for z in teile["brennstoff"]] == ["sensor.v"]
    assert [z["entity"] for z in teile["zaehler"]] == ["sensor.s"]
