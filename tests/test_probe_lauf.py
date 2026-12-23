"""Ein voller Lauf der Sonde gegen eine Steuerung im Speicher: ZIP, Abbruch, gesperrte Dateien."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import zipfile

import pytest

WERKZEUG = Path(__file__).parent.parent / "tools" / "heatnexus_probe.py"
SERIE = "0123456789012345678"
KNOTEN = "0702bb00a1b2"
STRUKTUR = [
    {
        "nodeId": 60,
        "neuronId": KNOTEN,
        "name": "Kessel",
        "functions": [{"fctId": 0, "fctType": 9, "name": "Kessel", "lock": False}],
    }
]
ANTWORTEN = {
    "/api/1.0/lookup/1": STRUKTUR,
    "/api/1.0/lookup/1/60/0": [{"id": 0, "count": 1}],
    "/api/1.0/lookup/1/60/0/0": [{"OID": "/1/60/0/39/115/0", "value": SERIE}],
}


@pytest.fixture
def probe_modul(monkeypatch):
    spec = importlib.util.spec_from_file_location("heatnexus_probe", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    monkeypatch.setattr(modul, "SPRACHE", "de")
    monkeypatch.setattr(modul, "reachable", lambda *_a, **_k: True)
    monkeypatch.setattr(modul, "_im_explorer_zeigen", lambda _datei: None)
    return modul


@pytest.fixture
def antworten(probe_modul, monkeypatch) -> dict:
    """Antworten je Pfad; eine Ausnahme als Antwort wird geworfen."""
    vorrat = dict(ANTWORTEN)

    def get(probe, url):
        antwort = vorrat.get(url.removeprefix(probe.base))
        if isinstance(antwort, BaseException):
            raise antwort
        return (antwort, 200) if antwort is not None else ({"code": 404}, 404)

    monkeypatch.setattr(probe_modul.Probe, "get", get)
    monkeypatch.setattr(probe_modul.Probe, "ressource", lambda *_: (None, 404))
    monkeypatch.setattr(probe_modul, "run_texte", lambda *_: [])
    return vorrat


def _archiv(ordner: Path) -> dict[str, str]:
    (datei,) = ordner.glob("heatnexus-abzug-*.zip")
    with zipfile.ZipFile(datei) as archiv:
        return {n: archiv.read(n).decode("utf-8") for n in archiv.namelist()}


def _aufruf(probe_modul, monkeypatch, *argumente: str) -> int:
    monkeypatch.setenv("HEATNEXUS_PW", "erfunden")
    monkeypatch.setattr(sys, "argv", ["heatnexus_probe.py", *argumente, "--de"])
    return probe_modul.main()


def _gefuehrt(probe_modul, monkeypatch, ziel: Path, hosts: str) -> int:
    eingaben = iter([hosts, "2", "j"])
    monkeypatch.setenv("HEATNEXUS_PW", "erfunden")
    monkeypatch.setattr("builtins.input", lambda *_: next(eingaben))
    return probe_modul.interactive(str(ziel))


def test_all_auf_der_kommandozeile_packt_eine_geschwaerzte_zip(
    probe_modul, antworten, monkeypatch, tmp_path
):
    ziel = tmp_path / "probe"

    assert _aufruf(probe_modul, monkeypatch, "all", "192.0.2.10", "-o", str(ziel)) == 0

    archiv = _archiv(tmp_path)
    assert {"probe/anlage1_menus.json", "probe/anlage1_bericht.md", "probe/sonde.log"} <= set(
        archiv
    )
    for name, inhalt in archiv.items():
        for kennung in (SERIE, KNOTEN, "192.0.2.10", str(tmp_path)):
            assert kennung not in name + inhalt, (name, kennung)


@pytest.mark.parametrize("ausnahme", [KeyboardInterrupt(), RuntimeError("kaputt")])
def test_ein_abbruch_laesst_nichts_ungeschwaerztes_zurueck(
    probe_modul, antworten, monkeypatch, tmp_path, ausnahme
):
    def scheitern(*_):
        print(f"Knoten {KNOTEN}, Seriennummer {SERIE}")
        raise ausnahme

    monkeypatch.setattr(probe_modul, "compare", scheitern)
    monkeypatch.setattr(probe_modul, "write_report", scheitern)
    if not isinstance(ausnahme, KeyboardInterrupt):
        monkeypatch.setattr(probe_modul, "write_csv", scheitern)
    ziel = tmp_path / "probe"

    with pytest.raises(type(ausnahme)):
        _gefuehrt(probe_modul, monkeypatch, ziel, "192.0.2.10")

    assert (ziel / "192.0.2.10_menus.json").is_file()
    for datei in ziel.iterdir():
        inhalt = datei.read_text(encoding="utf-8")
        assert SERIE not in inhalt and KNOTEN not in inhalt, datei.name


def test_eine_gesperrte_datei_verwirft_keine_anlage(
    probe_modul, antworten, monkeypatch, tmp_path, capsys
):
    schreiben = probe_modul.write_csv

    def write_csv(pfad, menus):
        if menus["host"] == "192.0.2.11":
            raise PermissionError(13, "Permission denied", str(pfad))
        schreiben(pfad, menus)

    monkeypatch.setattr(probe_modul, "write_csv", write_csv)

    assert _gefuehrt(probe_modul, monkeypatch, tmp_path / "probe", "192.0.2.10 192.0.2.11") == 0

    namen = set(_archiv(tmp_path))
    assert {"probe/anlage1_datenpunkte.csv", "probe/anlage2_menus.json"} <= namen
    assert "probe/anlage2_datenpunkte.csv" not in namen
    assert "192.0.2.11_datenpunkte.csv ist in einem anderen Programm geöffnet" in (
        capsys.readouterr().out
    )


def test_die_zip_ist_geschwaerzt_auch_wenn_die_datei_auf_der_platte_gesperrt_ist(
    probe_modul, tmp_path, monkeypatch
):
    ziel = tmp_path / "probe"
    ziel.mkdir()
    menus = ziel / "192.0.2.10_menus.json"
    menus.write_text(json.dumps({"structure": STRUKTUR, "pfad": str(menus)}), encoding="utf-8")
    ergebnis = {
        "host": "192.0.2.10",
        "ok": True,
        "datapoints": 1,
        "seconds": 1.0,
        "files": [str(menus)],
        "ersatz": probe_modul._ersatzpaare([], STRUKTUR, None),
    }

    log = ziel / "sonde.log"
    log.write_text("x", encoding="utf-8")
    probe_modul._abschluss([ergebnis], ziel, log)

    inhalt = _archiv(tmp_path)["probe/anlage1_menus.json"]
    assert KNOTEN not in inhalt
    assert tmp_path.name not in inhalt


@pytest.mark.parametrize(("sprache", "satz"), [("de", "Heizkreise"), ("en", "heating circuits")])
def test_der_abschluss_nennt_die_namen_der_heizkreise(
    probe_modul, tmp_path, monkeypatch, capsys, sprache, satz
):
    monkeypatch.setattr(probe_modul, "SPRACHE", sprache)
    ziel = tmp_path / "probe"
    ziel.mkdir()
    log = ziel / "sonde.log"
    log.write_text("x", encoding="utf-8")
    gut = {"host": "192.0.2.10", "ok": True, "datapoints": 1, "seconds": 1.0, "files": []}

    probe_modul._abschluss([gut], ziel, log)

    assert satz in capsys.readouterr().out


def test_eine_verstummte_steuerung_beendet_den_lauf_mit_dem_gelesenen(
    probe_modul, antworten, monkeypatch, tmp_path, capsys
):
    lesen = probe_modul.fetch_menus

    def fetch_menus(probe, structure):
        menus = lesen(probe, structure)
        probe.stumm = True
        return menus

    monkeypatch.setattr(probe_modul, "fetch_menus", fetch_menus)

    assert _gefuehrt(probe_modul, monkeypatch, tmp_path / "probe", "192.0.2.10") == 0

    archiv = _archiv(tmp_path)
    assert "/1/60/0/39/115/0" in archiv["probe/anlage1_menus.json"]
    assert "probe/anlage1_einzeln.json" not in archiv
    assert "antwortet nicht mehr" in archiv["probe/anlage1_bericht.md"]
    assert "antwortet nicht mehr" in capsys.readouterr().out


def test_eine_luecke_in_der_struktur_beendet_den_lauf_nicht(
    probe_modul, antworten, monkeypatch, tmp_path
):
    """Die Datei hält fest, was die Steuerung wirklich geschickt hat."""
    antworten["/api/1.0/lookup/1"] = [*STRUKTUR, {"nodeId": None, "functions": None}, 1]

    assert _gefuehrt(probe_modul, monkeypatch, tmp_path / "probe", "192.0.2.10") == 0

    struktur = json.loads(_archiv(tmp_path)["probe/anlage1_structure.json"])
    assert struktur[1:] == [{"nodeId": None, "functions": None}, 1]
