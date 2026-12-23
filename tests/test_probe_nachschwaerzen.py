"""Ein vorhandener Abzug lässt sich nachträglich schwärzen, ohne die Anlage zu fragen."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

WERKZEUG = Path(__file__).parent.parent / "tools" / "heatnexus_probe.py"

STRUKTUR = [{"nodeId": 15, "neuronId": "0702bb00a1b2", "functions": []}]
MENUS = {
    "host": "192.0.2.10",
    "structure": STRUKTUR,
    "functions": [
        {
            "prefix": "/1/15/0",
            "datapoints": {
                "/1/15/0/39/112/0": {"value": "00:11:22:AA:BB:CC"},
                "/1/15/0/39/115/0": {"value": "W123456789"},
            },
        }
    ],
}
KENNUNGEN = ("0702bb00a1b2", "aa:bb:cc", "aabbcc", "w123456789")


@pytest.fixture(scope="module")
def probe_modul():
    spec = importlib.util.spec_from_file_location("heatnexus_probe", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _abzug(ordner: Path, mit_struktur: bool = True) -> list[Path]:
    dateien = [ordner / "192.0.2.10_menus.json", ordner / "192.0.2.10_bericht.md"]
    dateien[0].write_text(json.dumps(MENUS), encoding="utf-8")
    dateien[1].write_text("Knoten 0702BB00A1B2, MAC 001122aabbcc, SN W123456789\n", "utf-8")
    if mit_struktur:
        struktur = ordner / "192.0.2.10_structure.json"
        struktur.write_text(json.dumps(STRUKTUR), encoding="utf-8")
        dateien.append(struktur)
    return dateien


def _sauber(datei: Path) -> bool:
    text = datei.read_text(encoding="utf-8").lower()
    return not any(k in text for k in KENNUNGEN)


def test_alle_dateien_einer_anlage_werden_geschwaerzt(probe_modul, tmp_path):
    dateien = _abzug(tmp_path)

    geschwaerzt = probe_modul.schwaerzen_ordner(tmp_path)

    assert sorted(d.name for d in geschwaerzt) == sorted(
        d.name.replace("192.0.2.10", "anlage1") for d in dateien
    )
    assert all(_sauber(d) for d in geschwaerzt)


def test_knoten_kommen_auch_aus_den_menues(probe_modul, tmp_path):
    _abzug(tmp_path, mit_struktur=False)

    probe_modul.schwaerzen_ordner(tmp_path)

    assert all(_sauber(d) for d in tmp_path.iterdir())


def test_zweiter_durchlauf_aendert_nichts_mehr(probe_modul, tmp_path):
    _abzug(tmp_path)
    probe_modul.schwaerzen_ordner(tmp_path)

    assert probe_modul.schwaerzen_ordner(tmp_path) == []


def test_ordner_ohne_abzug_meldet_nichts(probe_modul, tmp_path):
    (tmp_path / "hosts.txt").write_text("192.0.2.10\n", encoding="utf-8")

    assert probe_modul.schwaerzen_ordner(tmp_path) == []


def test_dateinamen_nennen_weder_adresse_noch_seriennummer(probe_modul, tmp_path):
    _abzug(tmp_path)
    (tmp_path / "W123456789_notiz.txt").write_text("frei", encoding="utf-8")
    (tmp_path / "W123456789_menus.json").write_text(json.dumps(MENUS), encoding="utf-8")

    probe_modul.schwaerzen_ordner(tmp_path)

    namen = sorted(d.name for d in tmp_path.iterdir())
    assert not [n for n in namen if "192.0.2.10" in n or "W123456789" in n]
    assert "anlage1_menus.json" in namen and "anlage2_notiz.txt" in namen


def test_modbus_abzug_wird_umbenannt_und_geschwaerzt(probe_modul, tmp_path):
    (tmp_path / "192.0.2.20_modbus.json").write_text('{"basen_belegt": [1000]}', "utf-8")
    (tmp_path / "192.0.2.20_modbus-uebersicht.md").write_text("Anlage 192.0.2.20\n", "utf-8")
    (tmp_path / "sonde.log").write_text("Anlage 192.0.2.20 über Modbus TCP\n", "utf-8")

    probe_modul.schwaerzen_ordner(tmp_path)

    namen = sorted(d.name for d in tmp_path.iterdir())
    assert namen == ["anlage1_modbus-uebersicht.md", "anlage1_modbus.json", "sonde.log"]
    assert all("192.0.2.20" not in d.read_text(encoding="utf-8") for d in tmp_path.iterdir())


@pytest.mark.parametrize(
    ("host", "stamm"), [("heizung", "heizung"), ("heizung:5020", "heizung_5020")]
)
def test_modbus_abzug_mit_hostname_wird_geschwaerzt(probe_modul, tmp_path, host, stamm):
    """Ein Hostname ohne Punkt ist genauso eine Adresse wie eine IP."""
    (tmp_path / f"{stamm}_modbus.json").write_text('{"basen_belegt": [1000]}', "utf-8")
    (tmp_path / "sonde.log").write_text(f"Anlage {host} über Modbus TCP\n", "utf-8")

    probe_modul.schwaerzen_ordner(tmp_path)
    probe_modul.schwaerzen_ordner(tmp_path)

    assert sorted(d.name for d in tmp_path.iterdir()) == ["anlage1_modbus.json", "sonde.log"]
    assert "heizung" not in (tmp_path / "sonde.log").read_text(encoding="utf-8")


def test_modbus_abzug_neben_rest_abzug_bekommt_eigene_nummer(probe_modul, tmp_path):
    _abzug(tmp_path)
    (tmp_path / "192.0.2.20_modbus.json").write_text('{"basen_belegt": []}', "utf-8")

    probe_modul.schwaerzen_ordner(tmp_path)

    namen = {d.name for d in tmp_path.iterdir()}
    assert {"anlage1_menus.json", "anlage2_modbus.json"} <= namen


def test_befehl_nimmt_reinen_modbus_abzug_an(probe_modul, tmp_path):
    (tmp_path / "192.0.2.20_modbus.json").write_text('{"basen_belegt": []}', "utf-8")

    assert probe_modul.schwaerzen_befehl(tmp_path) == 0
    assert (tmp_path / "anlage1_modbus.json").is_file()


def test_hosts_datei_nennt_keine_adresse_mehr(probe_modul, tmp_path):
    host = "heizung.example"
    (tmp_path / f"{host}_menus.json").write_text(json.dumps({**MENUS, "host": host}), "utf-8")
    (tmp_path / "hosts.txt").write_text(f"{host}\n192.0.2.10:8080\n", "utf-8")
    (tmp_path / "sonde.log").write_text(f"Anlage {host}\n", "utf-8")

    probe_modul.schwaerzen_ordner(tmp_path)

    assert (tmp_path / "hosts.txt").read_text("utf-8") == "<ip>\n<ip>\n"
    assert (tmp_path / "sonde.log").read_text("utf-8") == "Anlage <ip>\n"


def test_geschwaerzte_adressen_werden_nicht_als_letzte_anlage_angeboten(
    probe_modul, tmp_path, monkeypatch
):
    (tmp_path / "hosts.txt").write_text("<ip>\n", "utf-8")
    eingaben = iter(["", "192.0.2.10"])
    monkeypatch.setattr("builtins.input", lambda *_: next(eingaben))
    monkeypatch.setattr(probe_modul, "reachable", lambda _host: True)

    assert probe_modul._anlagen_erfragen(tmp_path) == ["192.0.2.10"]


def test_dateiname_wird_ersetzt_auch_wenn_der_inhalt_schon_geschwaerzt_ist(probe_modul, tmp_path):
    host = "heizung.example"
    inhalt = {"host": "<ip>", "structure": [], "functions": []}
    (tmp_path / f"{host}_menus.json").write_text(json.dumps(inhalt), "utf-8")
    (tmp_path / "sonde.log").write_text(f"Anlage {host}\n", "utf-8")

    probe_modul.schwaerzen_ordner(tmp_path)

    assert sorted(d.name for d in tmp_path.iterdir()) == ["anlage1_menus.json", "sonde.log"]
    assert host not in (tmp_path / "sonde.log").read_text("utf-8")


def test_ordner_nur_mit_einzelabfragen_wird_geschwaerzt(probe_modul, tmp_path):
    oid = "/1/60/0/39/115/0"
    abfrage = {"oid": oid, "status": 200, "data": {"value": "0123456789012345678"}}
    datei = tmp_path / "192.0.2.10_objekt_1-60-0-39-115-0.json"
    datei.write_text(json.dumps(abfrage), "utf-8")

    assert probe_modul.schwaerzen_befehl(tmp_path) == 0

    neu = tmp_path / "anlage1_objekt_1-60-0-39-115-0.json"
    assert json.loads(neu.read_text("utf-8"))["data"]["value"] == "<seriennummer>"


def test_zehn_und_mehr_regler_behalten_ihre_nummer(probe_modul, tmp_path):
    struktur = [{"nodeId": n, "neuronId": f"0702bb00{n:04x}"} for n in range(15, 27)]
    (tmp_path / "192.0.2.10_menus.json").write_text(
        json.dumps({"host": "192.0.2.10", "structure": struktur, "functions": []}), "utf-8"
    )

    probe_modul.schwaerzen_ordner(tmp_path)
    assert probe_modul.schwaerzen_ordner(tmp_path) == []

    menus = json.loads((tmp_path / "anlage1_menus.json").read_text("utf-8"))
    assert [k["neuronId"] for k in menus["structure"]] == [f"SN1-{n}" for n in range(1, 13)]


def test_anlage_mit_gesperrter_datei_bleibt_unveraendert(probe_modul, tmp_path, capsys):
    """Halb geschwärzt ließe sich die Kennung für die übrige Datei nicht mehr finden."""
    dateien = _abzug(tmp_path)
    vorher = {d: d.read_bytes() for d in dateien}
    dateien[1].chmod(0o444)

    try:
        assert probe_modul.schwaerzen_befehl(tmp_path) == 1
    finally:
        dateien[1].chmod(0o644)

    assert {d: d.read_bytes() for d in dateien} == vorher
    assert dateien[1].name in capsys.readouterr().out
