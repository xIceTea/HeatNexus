"""Wartungsblatt im Diagnoseexport: was darin steht, und dass die Schwärzung es erfasst."""

from __future__ import annotations

from datetime import timedelta
import json
from types import SimpleNamespace

import pytest

from . import anlagenkatalog as katalog
from .conftest import requires_ha

pytestmark = requires_ha()

PASSWORT = "Kennwort-des-Bediengeraets"
MAC = "00:00:5E:00:53:01"
SERIENNUMMER = "1408000012345"
AUSKUNFT = {"serialnumber": "00100900000000001", "checknumber": "PRUEF-0815-4711"}
PERSON = "person.erika"


async def _anlage(name: str, umfang: str = "alles"):
    """Eine Testanlage nach dem ersten Abruf als Koordinator; dazu das Nachspiel."""
    client, spiel, daten = await katalog.erkennen(name, umfang)
    koordinator = SimpleNamespace(
        label="Testanlage",
        host=katalog.HOST,
        client=client,
        data=daten,
        last_update_success=True,
        last_exception=None,
        update_interval=timedelta(seconds=60),
        _fehlschlaege=0,
        verbindung=SimpleNamespace(diagnose=dict),
        protokoll=None,
    )
    return koordinator, spiel


async def _export(hass, koordinator) -> dict:
    from custom_components.heatnexus import diagnostics

    eintrag = SimpleNamespace(
        entry_id="eintrag1",
        version=1,
        subentries={},
        options={katalog.HOST: {"levels": ["info"]}, "password": PASSWORT},
        runtime_data={
            "name": "HeatNexus",
            "fassung": "1",
            "coordinators": {katalog.HOST: koordinator},
        },
    )
    return await diagnostics.async_get_config_entry_diagnostics(hass, eintrag)


def _kesselzeilen(blatt: dict, praefix: str) -> dict[str, dict]:
    return {z["adresse"].removeprefix(f"{praefix}/"): z for z in blatt["kessel"][praefix]}


async def test_die_programm_id_steht_je_modul_im_export(hass):
    koordinator, _ = await _anlage("purowin-uml-puffer")
    blatt = (await _export(hass, koordinator))["anlagen"]["anlage_1"]["wartungsblatt"]
    assert blatt["module"]["60"]["programm_id"] == "0000001414000000"
    assert set(blatt["module"]) == {"14", "15", "16", "60", "90"}


async def test_die_programm_id_ueberlebt_den_zwischenspeicher():
    from custom_components.heatnexus.client import WindhagerHttpClient

    koordinator, _ = await _anlage("biowin-hybrid")
    neu = WindhagerHttpClient(katalog.HOST, "x")
    neu.restore_discovery(json.loads(json.dumps(koordinator.client.export_discovery())))
    assert neu.programm_id == koordinator.client.programm_id
    assert neu.programm_id["60"] == "0000001415000000"


async def test_eine_unbekannte_form_der_programm_id_bleibt_draussen(hass):
    koordinator, _ = await _anlage("purowin-uml-puffer")
    koordinator.client.programm_id["60"] = "9001001414-Kunde Mustermann"
    blatt = (await _export(hass, koordinator))["anlagen"]["anlage_1"]["wartungsblatt"]
    assert blatt["module"]["60"]["programm_id"] is None


async def test_das_blatt_nennt_name_adresse_und_wert_des_kessels(hass):
    koordinator, _ = await _anlage("biowin-1415-puffer")
    koordinator.data["oids"]["/1/60/0/2/81/0"] = "4711"
    koordinator.data["oids"].pop("/1/60/0/2/80/0")
    blatt = (await _export(hass, koordinator))["anlagen"]["anlage_1"]["wartungsblatt"]
    zeilen = _kesselzeilen(blatt, "/1/60/0")
    assert zeilen["2/81/0"] == {
        "name": "Betriebsstunden",
        "adresse": "/1/60/0/2/81/0",
        "wert": "4711",
    }
    # Fehlt der Wert, bleibt die Zeile stehen, mit `None` statt einer Null.
    assert zeilen["2/80/0"]["name"] == "Anzahl der Brennerstarts"
    assert zeilen["2/80/0"]["wert"] is None
    assert blatt["module"]["60"]["software"]["name"] == "Softwareversion"
    assert blatt["module"]["60"]["software"]["wert"] == "V 0.00"


async def test_jeder_kessel_bekommt_die_zeilen_seiner_bauart():
    from custom_components.heatnexus.diagnose_wartungsblatt import wartungsblatt

    koordinator, _ = await _anlage("duowin")
    blatt = wartungsblatt(koordinator)
    assert set(blatt["kessel"]) == {"/1/60/0", "/1/65/0"}
    assert "23/103/0" in _kesselzeilen(blatt, "/1/60/0")
    holz = _kesselzeilen(blatt, "/1/65/0")
    assert "20/112/0" in holz
    assert "23/103/0" not in holz


@pytest.mark.parametrize(
    ("anlage", "namen"),
    [
        ("biowin-1415-puffer", {"20/62/0": "Laufzeit bis Hauptreinigung"}),
        (
            "purowin-uml-puffer",
            {"39/91/0": "Laufzeit bis Asche entleeren", "39/92/0": "Laufzeit bis Hauptreinigung"},
        ),
    ],
)
async def test_die_restlaufzeiten_stehen_nur_im_blatt_wenn_die_anlage_sie_fuehrt(anlage, namen):
    from custom_components.heatnexus.diagnose_wartungsblatt import wartungsblatt

    koordinator, _ = await _anlage(anlage)
    zeilen = _kesselzeilen(wartungsblatt(koordinator), "/1/60/0")
    assert {a: z["name"] for a, z in zeilen.items() if a in namen} == namen
    assert all(zeilen[a]["wert"] is not None for a in namen)

    daten = koordinator.data
    ohne = {f"/1/60/0/{a}" for a in namen}
    koordinator.data = daten | {
        "devices": [d for d in daten["devices"] if d.get("oid") not in ohne]
    }
    assert not namen.keys() & _kesselzeilen(wartungsblatt(koordinator), "/1/60/0").keys()


@pytest.mark.parametrize("name", katalog.anlagen())
async def test_das_blatt_fragt_nichts_nach(name):
    from custom_components.heatnexus.diagnose_wartungsblatt import wartungsblatt

    koordinator, spiel = await _anlage(name, "betreiber")
    vorher, gezaehlt = len(spiel.anfragen), koordinator.client.request_count
    blatt = wartungsblatt(koordinator)
    assert len(spiel.anfragen) == vorher
    assert koordinator.client.request_count == gezaehlt
    zeilen = [z for kessel in blatt["kessel"].values() for z in kessel]
    zeilen += [m["software"] for m in blatt["module"].values() if m["software"]]
    assert all(z["name"] and z["adresse"].startswith("/1/") for z in zeilen)


@pytest.mark.parametrize("name", katalog.anlagen())
async def test_der_export_jeder_testanlage_bleibt_geschwaerzt(hass, name):
    """Jede Zeile des Blatts trägt probehalber alles, was der Export sonst schwärzt."""
    from custom_components.heatnexus.diagnose_wartungsblatt import wartungsblatt

    koordinator, _ = await _anlage(name)
    client, werte = koordinator.client, koordinator.data["oids"]
    client.geraeteinfo.update(AUSKUNFT)
    neuron = sorted(client.neuron_by_node.values())
    assert neuron
    knoten = next(iter(client.neuron_by_node))
    werte[f"/1/{knoten}/0/39/112/0"] = MAC
    werte[f"/1/{knoten}/0/39/115/0"] = SERIENNUMMER
    geheim = [katalog.HOST, MAC, SERIENNUMMER, PERSON, *neuron]
    blatt = wartungsblatt(koordinator)
    zeilen = [z for kessel in blatt["kessel"].values() for z in kessel]
    zeilen += [m["software"] for m in blatt["module"].values() if m["software"]]
    for zeile in zeilen:
        werte[zeile["adresse"]] = " ".join(geheim)

    daten = await _export(hass, koordinator)
    geschwaerzt = daten["anlagen"]["anlage_1"]["wartungsblatt"]
    assert set(geschwaerzt["module"]) == set(blatt["module"])
    text = json.dumps(daten, ensure_ascii=False)
    for wert in (*geheim, *AUSKUNFT.values(), PASSWORT):
        for form in {wert, wert.lower(), wert.replace(":", "")}:
            assert form not in text, form
    if zeilen:
        assert "<seriennummer>" in json.dumps(geschwaerzt, ensure_ascii=False)
