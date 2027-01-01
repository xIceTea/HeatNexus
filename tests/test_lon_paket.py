"""Die Dateien zum Aufspielen der Bridge: Manifest, Prüfsummen und was nicht hinausdarf."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import sys

import pytest

ORT = Path(__file__).parent.parent / "firmware" / "lon-bridge" / "paket.py"
_spec = importlib.util.spec_from_file_location("lon_paket", ORT)
paket = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(paket)

USB = (ORT.parent / "main" / "usb.c").read_text("utf-8")
ORTE = {"0x1000": "b.bin", "0x8000": "p.bin", "0xe000": "o.bin", "0x10000": "f.bin"}


def _firmware(name: str, fassung: str = "0.1.0", groesse: int = 5000) -> bytes:
    felder = struct.pack("<I12s32s32s", 0xABCD5432, b"", fassung.encode(), name.encode())
    kopf = b"\xe9" + bytes(31) + felder
    return kopf + bytes(groesse - len(kopf))


def _bau(
    ordner: Path, firmware: bytes, orte: dict[str, str] = ORTE, bootloader: int = 20000
) -> Path:
    ordner.mkdir()
    (ordner / "flasher_args.json").write_text(json.dumps({"flash_files": orte}), "utf-8")
    (ordner / "b.bin").write_bytes(bytes(bootloader))
    (ordner / "p.bin").write_bytes(bytes(3072))
    (ordner / "o.bin").write_bytes(b"\xff" * 8192)
    (ordner / "f.bin").write_bytes(firmware)
    return ordner


@pytest.fixture
def baue(tmp_path) -> dict[str, Path]:
    return {
        "bridge": _bau(tmp_path / "a", _firmware("heatnexus-lon")),
        "core2": _bau(tmp_path / "b", _firmware("heatnexus-lon-core2")),
    }


def test_manifest_und_pruefsummen(tmp_path, baue):
    aus = tmp_path / "aus"
    paket.packen(aus, baue, "0.1.0", "abc")
    for ziel in baue:
        manifest = json.loads((aus / f"manifest-{ziel}.json").read_text("utf-8"))
        assert (manifest["version"], manifest["new_install_prompt_erase"]) == ("0.1.0", True)
        assert manifest["new_install_improv_wait_time"] > 0
        assert f'"{manifest["name"]}"' in USB, "Die Firmware meldet sich unter demselben Namen"
        (bau,) = manifest["builds"]
        assert bau["chipFamily"] == "ESP32"
        assert [t["offset"] for t in bau["parts"]] == [0x1000, 0x8000, 0xE000, 0x10000]
        assert all((aus / t["path"]).is_file() for t in bau["parts"])
    zeilen = (aus / "SHA256SUMS").read_text("utf-8").splitlines()
    genannt = {name: summe for summe, name in (z.split("  ") for z in zeilen)}
    assert set(genannt) == {d.name for d in aus.iterdir()} - {"SHA256SUMS"}
    for name, summe in genannt.items():
        assert hashlib.sha256((aus / name).read_bytes()).hexdigest() == summe
    fassung = json.loads((aus / "fassung.json").read_text("utf-8"))
    assert fassung["commit"] == "abc"
    assert fassung["dateien"]["core2-0.1.0-firmware.bin"]["groesse"] == 5000


def test_gleicher_bau_gleiche_dateien(tmp_path, baue):
    erste, zweite = (paket.packen(tmp_path / n, baue, "0.1.0", "abc") for n in ("eins", "zwei"))
    assert erste == zweite


@pytest.mark.parametrize(
    "firmware",
    [
        _firmware("heatnexus-lon-pruefkessel"),
        _firmware("heatnexus-lon-core2"),
        _firmware("heatnexus-lon", fassung="0.0.9"),
        _firmware("heatnexus-lon", groesse=0x1E0001),
        b"\xff" * 5000,
        b"\xe9",
    ],
    ids=["pruefkessel", "anderes-geraet", "alte-fassung", "zu-gross", "keine-firmware", "leer"],
)
def test_ein_falscher_bau_geht_nicht_hinaus(tmp_path, firmware):
    bau = {"bridge": _bau(tmp_path / "x", firmware)}
    with pytest.raises(paket.Ungueltig):
        paket.packen(tmp_path / "aus", bau, "0.1.0", "abc")
    assert not (tmp_path / "aus").exists()


def test_kein_teil_ueberschreibt_die_einstellungen(tmp_path):
    """Sonst wären nach jedem Aufspielen WLAN und Passwort weg."""
    gut = _firmware("heatnexus-lon")
    gross = _bau(tmp_path / "x", gut, bootloader=0x9000)
    gesamt = _bau(tmp_path / "y", gut, orte={"0x0": "f.bin"})
    for bau in (gross, gesamt):
        with pytest.raises(paket.Ungueltig):
            paket.packen(tmp_path / "aus", {"bridge": bau}, "0.1.0", "abc")


def test_ein_bau_von_altem_quelltext_geht_nicht_hinaus(tmp_path, baue):
    """Sonst nennte fassung.json einen Commit, aus dem die Firmware nicht entstand."""
    os.utime(baue["bridge"] / "f.bin", (1, 1))
    with pytest.raises(paket.Ungueltig, match="neuer als der Bau"):
        paket.packen(tmp_path / "aus", baue, "0.1.0", "abc")


@pytest.mark.parametrize("angabe", ["bridge=nirgends", "bridge", "bridge=", "fremd=x"])
def test_falsche_angaben_geben_eine_klare_meldung(tmp_path, monkeypatch, capsys, angabe):
    monkeypatch.setattr(sys, "argv", ["paket.py", str(tmp_path / "aus"), angabe])
    try:
        assert paket.main() == 1
    except SystemExit as ende:
        assert ende.code == 2
    gesagt = capsys.readouterr().err
    assert any(wort in gesagt for wort in ("fehlt", "unbekannt", "Bauordner"))
