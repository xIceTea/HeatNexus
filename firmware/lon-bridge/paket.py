"""Aus fertigen Bauordnern die Dateien zum Aufspielen machen, samt Manifest für ESP Web Tools.

Aufruf: python paket.py <Zielordner> bridge=<Bauordner> core2=<Bauordner>

Vier einzelne Teile statt einer Gesamtdatei: So behält ein erneutes Aufspielen WLAN und Passwort.
Die Datei „…-firmware.bin“ ist zugleich die für das Update auf der Webseite der Bridge.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

HIER = Path(__file__).resolve().parent
GERAETE = {"bridge": "ESP32 DevKitC", "core2": "M5Stack Core2"}
PROJEKT = {"bridge": "heatnexus-lon", "core2": "heatnexus-lon-core2"}
TEILE = {0x1000: "bootloader", 0x8000: "partitionen", 0xE000: "otadata", 0x10000: "firmware"}
NVS = range(0x9000, 0xE000)
PLATZ = 0x1E0000
BESCHREIBUNG, KENNWORT = 32, 0xABCD5432


class Ungueltig(Exception):
    """Der Bau passt nicht zu dem, was ausgeliefert werden soll."""


def beschreibung(firmware: bytes) -> tuple[str, str]:
    """Projektname und Fassung aus der Firmware."""
    if len(firmware) < BESCHREIBUNG + 80 or firmware[0] != 0xE9:
        raise Ungueltig("keine Firmware für den ESP32")
    (kennwort,) = struct.unpack_from("<I", firmware, BESCHREIBUNG)
    if kennwort != KENNWORT:
        raise Ungueltig("keine Beschreibung in der Firmware")
    fassung, name = struct.unpack_from("32s32s", firmware, BESCHREIBUNG + 16)
    return name.split(b"\0")[0].decode(), fassung.split(b"\0")[0].decode()


def teile_lesen(ziel: str, bau: Path, fassung: str) -> dict[int, bytes]:
    """Die vier Teile eines Baus, geprüft auf Ort, Gerät, Fassung und Größe."""
    orte = json.loads((bau / "flasher_args.json").read_text("utf-8"))["flash_files"]
    teile = {int(ort, 16): (bau / datei).read_bytes() for ort, datei in orte.items()}
    if set(teile) != set(TEILE):
        raise Ungueltig(f"{ziel}: andere Teile als erwartet: {sorted(map(hex, teile))}")
    for ort, inhalt in teile.items():
        if ort < NVS.stop and ort + len(inhalt) > NVS.start:
            raise Ungueltig(f"{ziel}: {TEILE[ort]} überschriebe die Einstellungen")
    if beschreibung(teile[0x10000]) != (PROJEKT[ziel], fassung):
        raise Ungueltig(f"{ziel}: Bau gehört zu {beschreibung(teile[0x10000])}")
    if len(teile[0x10000]) > PLATZ:
        raise Ungueltig(f"{ziel}: Firmware zu groß")
    return teile


def packen(aus: Path, baue: dict[str, Path], fassung: str, stand: str) -> list[str]:
    """Alle Dateien schreiben; zurück kommen die Zeilen von SHA256SUMS."""
    fertig: dict[str, bytes] = {}
    for ziel, bau in baue.items():
        teile = []
        for ort, inhalt in sorted(teile_lesen(ziel, bau, fassung).items()):
            name = f"{ziel}-{fassung}-{TEILE[ort]}.bin"
            fertig[name] = inhalt
            teile.append({"path": name, "offset": ort})
        manifest = {
            "name": f"HeatNexus LON-Bridge ({GERAETE[ziel]})",
            "version": fassung,
            "new_install_prompt_erase": True,
            "new_install_improv_wait_time": 0,
            "builds": [{"chipFamily": "ESP32", "parts": teile}],
        }
        fertig[f"manifest-{ziel}.json"] = _json(manifest)
    dateien = {
        name: {"sha256": hashlib.sha256(inhalt).hexdigest(), "groesse": len(inhalt)}
        for name, inhalt in sorted(fertig.items())
    }
    fertig["fassung.json"] = _json({"version": fassung, "commit": stand, "dateien": dateien})
    summen = [f"{hashlib.sha256(inhalt).hexdigest()}  {n}" for n, inhalt in sorted(fertig.items())]
    fertig["SHA256SUMS"] = ("\n".join(summen) + "\n").encode()
    if aus.exists() and any(aus.iterdir()):
        raise Ungueltig(f"{aus} ist nicht leer")
    aus.mkdir(parents=True, exist_ok=True)
    for name, inhalt in fertig.items():
        (aus / name).write_bytes(inhalt)
    return summen


def _json(inhalt: dict) -> bytes:
    return (json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n").encode()


def _stand() -> str:
    """Der Commit des Quelltexts; ein „+“ heißt, es gab noch offene Änderungen."""
    git = ["git", "-c", "safe.directory=*", "-C", str(HIER)]
    nummer = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    offen = subprocess.run(
        [*git, "status", "--porcelain", "--", "."], capture_output=True, text=True, check=True
    )
    return nummer.stdout.strip() + ("+" if offen.stdout.strip() else "")


def main() -> int:
    """Kommandozeile."""
    lesen = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    lesen.add_argument("aus", type=Path)
    lesen.add_argument("bau", nargs="+", help="bridge=<Bauordner> oder core2=<Bauordner>")
    a = lesen.parse_args()
    baue = {ziel: Path(ordner) for ziel, _, ordner in (b.partition("=") for b in a.bau)}
    if fremde := set(baue) - set(GERAETE):
        lesen.error(f"unbekannt: {', '.join(sorted(fremde))}")
    fassung = (HIER / "version.txt").read_text("utf-8").split()[0]
    try:
        print("\n".join(packen(a.aus, baue, fassung, _stand())))
    except Ungueltig as fehler:
        print(fehler, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
