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


def test_der_vorratsbehaelter_heisst_wie_in_der_uebersicht():
    from custom_components.heatnexus.panel.wartung import wartung

    behaelter = _e("sensor.v", "Vorratsbehälter Status") | {"schluessel": "fuel_storage_status"}
    eigen = _e("sensor.w", "Silo") | {"schluessel": "fuel_storage_status", "umbenannt": True}
    anlage = {"teile": [{"name": "PuroWIN", "entitaeten": [behaelter, eigen]}]}
    assert [z["titel"] for z in wartung(anlage)["brennstoff"]] == ["Vorratsbehälter", "Silo"]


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
    assert [(z["entity"], z.get("zaehler")) for z in teile["brennstoff"]] == [("sensor.v", True)]
    assert [z["entity"] for z in teile["zaehler"]] == ["sensor.s"]


def test_ein_gesamtzaehler_bringt_hoechstwert_und_schreibschutz_mit():
    """Das Fenster „Zählerstand nachtragen“ prüft mit diesen Angaben schon vor dem Dienst."""
    from custom_components.heatnexus.dashboard.anlagen import _nachtrag
    from custom_components.heatnexus.panel.wartung import wartung

    beschreibungen = [
        {
            "id": "S-2-81-0",
            "oid": "/1/60/0/2/81/0",
            "type": "sensor",
            "max": 65534.0,
            "write_prot": False,
        },
        {
            "id": "S-2-80-0",
            "oid": "/1/60/0/2/80/0",
            "type": "sensor",
            "max": None,
            "write_prot": True,
        },
        {"id": "S-23-100-0", "oid": "/1/60/0/23/100/0", "type": "sensor", "write_prot": False},
        {"id": "L-2-81-0", "oid": "/1/65/0/2/81/0", "type": "number", "write_prot": False},
    ]
    assert _nachtrag(beschreibungen) == {
        "S-2-81-0": {"hoechst": 58980, "beschreibbar": True},
        "S-2-80-0": {"hoechst": None, "beschreibbar": False},
    }
    stunden = _e("sensor.h", "Betriebsstunden") | {
        "state_class": "total_increasing",
        "nachtrag": {"hoechst": 65534.0, "beschreibbar": True},
    }
    starts = _e("sensor.s", "Brennerstarts") | {"state_class": "total_increasing", "nachtrag": None}
    teile = wartung({"teile": [{"name": "BioWIN", "entitaeten": [stunden, starts]}]})
    assert [z.get("nachtrag") for z in teile["zaehler"]] == [
        {"hoechst": 65534.0, "beschreibbar": True},
        None,
    ]


def test_sacktasten_einer_quelle_stehen_beim_brennstoff():
    """Die Sacktasten erkennt die Wartung am Übersetzungsschlüssel, nicht am Namen."""
    from custom_components.heatnexus.panel.wartung import wartung

    sack = _e("button.s", "Sack 15 kg eingefüllt") | {
        "bereich": "button",
        "uebersetzung": "brennstoff_sack",
    }
    anlage = {"teile": [{"name": "FireWIN", "kennung": "Q-waermequelle-q1", "entitaeten": [sack]}]}
    teile = wartung(anlage)
    assert teile["saecke"] == [
        {"entity": "button.s", "titel": "Sack 15 kg eingefüllt", "geraet": "Q-waermequelle-q1"}
    ]
    assert teile["tasten"] == []


def test_eingaben_der_auswertung_melden_einen_fehler_nur_einmal():
    """Die Eingaben melden einen Fehler selbst; Home Assistant soll ihn nicht zusätzlich anzeigen."""
    from pathlib import Path
    import re

    quelle = (
        Path(__file__).parents[1] / "custom_components/heatnexus/frontend/teile/befundeingabe.js"
    )
    aufrufe = re.findall(r"callService\(.*\)", quelle.read_text(encoding="utf-8"))
    assert aufrufe
    assert all(aufruf.endswith("false)") for aufruf in aufrufe), aufrufe
