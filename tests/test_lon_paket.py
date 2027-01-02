"""Die Dateien zum Aufspielen der Bridge: Manifest, Prüfsummen und was nicht hinausdarf."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import sys

import pytest

WURZEL = Path(__file__).parent.parent
ORT = WURZEL / "firmware" / "lon-bridge" / "paket.py"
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
def bau(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(paket, "lizenzen", lambda bau: "Lizenztexte")
    return _bau(tmp_path / "a", _firmware("heatnexus-lon"))


def test_manifest_und_pruefsummen(tmp_path, bau):
    aus = tmp_path / "aus"
    paket.packen(aus, bau, "0.1.0", "abc")
    manifest = json.loads((aus / "manifest.json").read_text("utf-8"))
    assert (manifest["version"], manifest["new_install_prompt_erase"]) == ("0.1.0", True)
    assert manifest["new_install_improv_wait_time"] > 0
    assert f'"{manifest["name"]}"' in USB, "Die Firmware meldet sich unter demselben Namen"
    (teil,) = manifest["builds"]
    assert teil["chipFamily"] == "ESP32"
    assert [t["offset"] for t in teil["parts"]] == [0x1000, 0x8000, 0xE000, 0x10000]
    assert all((aus / t["path"]).is_file() for t in teil["parts"])
    zeilen = (aus / "SHA256SUMS").read_text("utf-8").splitlines()
    genannt = {name: summe for summe, name in (z.split("  ") for z in zeilen)}
    assert set(genannt) == {d.name for d in aus.iterdir()} - {"SHA256SUMS"}
    for name, summe in genannt.items():
        assert hashlib.sha256((aus / name).read_bytes()).hexdigest() == summe
    fassung = json.loads((aus / "fassung.json").read_text("utf-8"))
    assert fassung["commit"] == "abc"
    assert fassung["dateien"]["heatnexus-lon-0.1.0-firmware.bin"]["groesse"] == 5000
    assert (aus / "LIZENZEN.txt").read_text("utf-8") == "Lizenztexte"


def test_die_liste_der_boards_kommt_aus_der_tabelle_der_firmware(tmp_path, bau):
    """Jede Zeile der Tabelle steht in der Liste; sonst fehlte ein Board auf der Installationsseite."""
    paket.packen(tmp_path / "aus", bau, "0.1.0", "abc")
    genannt = json.loads((tmp_path / "aus" / "fassung.json").read_text("utf-8"))["boards"]
    tabelle = (ORT.parent / "components" / "kern" / "boards.def").read_text("utf-8")
    assert len(genannt) == sum(z.startswith("BOARD(") for z in tabelle.splitlines())
    assert {"kennung": "core2", "name": "M5Stack Core2"} in genannt


def test_ohne_lizenztext_entsteht_kein_paket(tmp_path, bau, monkeypatch):
    def fehlt(bau):
        raise paket.Fehlt("libneu.a: kein Lizenztext")

    monkeypatch.setattr(paket, "lizenzen", fehlt)
    with pytest.raises(paket.Ungueltig, match=r"libneu\.a: kein Lizenztext"):
        paket.packen(tmp_path / "aus", bau, "0.1.0", "abc")
    assert not (tmp_path / "aus").exists()


def test_gleicher_bau_gleiche_dateien(tmp_path, bau):
    erste, zweite = (paket.packen(tmp_path / n, bau, "0.1.0", "abc") for n in ("eins", "zwei"))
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
    bau = _bau(tmp_path / "x", firmware)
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
            paket.packen(tmp_path / "aus", bau, "0.1.0", "abc")


def test_ein_bau_von_altem_quelltext_geht_nicht_hinaus(tmp_path, bau):
    """Sonst nennte fassung.json einen Commit, aus dem die Firmware nicht entstand."""
    os.utime(bau / "f.bin", (1, 1))
    with pytest.raises(paket.Ungueltig, match="neuer als der Bau"):
        paket.packen(tmp_path / "aus", bau, "0.1.0", "abc")


@pytest.mark.parametrize("angabe", ["nirgends", ""])
def test_falsche_angaben_geben_eine_klare_meldung(tmp_path, monkeypatch, capsys, angabe):
    monkeypatch.setattr(sys, "argv", ["paket.py", str(tmp_path / "aus"), angabe])
    try:
        assert paket.main() == 1
    except SystemExit as ende:
        assert ende.code == 2
    gesagt = capsys.readouterr().err
    assert any(wort in gesagt for wort in ("fehlt", "unbekannt", "Bauordner"))


def test_veroeffentlichte_firmware_liegt_zum_pruefen_bereit() -> None:
    """Ohne den Kern dieser Fassung prüfte niemand mehr, ob HeatNexus noch mit ihr auskommt."""
    update = (WURZEL / "custom_components" / "heatnexus" / "update.py").read_text("utf-8")
    fassung = re.search(r"^FIRMWARE_LON_BRIDGE: str \| None = (.+)$", update, re.MULTILINE)
    assert fassung
    if fassung[1] == "None":
        return
    ablage = Path(__file__).parent / "daten" / "lon_firmware" / fassung[1].strip('"')
    firmware = WURZEL / "firmware" / "lon-bridge"
    dateien = [*firmware.glob("components/kern/*.[ch]"), *firmware.glob("components/kern/*.def")]
    dateien.append(Path(__file__).with_name("lon_kern.c"))
    gleich = (firmware / "version.txt").read_text("utf-8").strip() == ablage.name
    for datei in dateien if gleich else []:
        kopie = ablage / datei.name
        assert kopie.is_file(), f"{datei.name} nach {ablage} kopieren"
        assert kopie.read_text("utf-8") == datei.read_text("utf-8"), (
            f"{datei.name}: version.txt erhöhen"
        )
    assert any(ablage.glob("*.c")), f"Kern der Firmware nach {ablage} kopieren"
