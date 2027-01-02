"""Aus dem fertigen Bauordner die Dateien zum Aufspielen machen, samt Manifest für ESP Web Tools.

Aufruf: python paket.py <Zielordner> <Bauordner>

Vier einzelne Teile statt einer Gesamtdatei: So behält ein erneutes Aufspielen WLAN und Passwort.
Die Datei „…-firmware.bin“ ist zugleich die für das Update auf der Webseite der Bridge.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lizenzen import Fehlt, lizenzen

HIER = Path(__file__).resolve().parent
PROJEKT = "heatnexus-lon"
NAME = "HeatNexus LON-Bridge"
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


def teile_lesen(bau: Path, fassung: str) -> dict[int, bytes]:
    """Die vier Teile eines Baus, geprüft auf Ort, Gerät, Fassung und Größe."""
    liste = bau / "flasher_args.json"
    if not liste.is_file():
        raise Ungueltig(f"{bau} ist kein fertiger Bauordner")
    orte = json.loads(liste.read_text("utf-8"))["flash_files"]
    dateien = {int(ort, 16): datei for ort, datei in orte.items()}
    teile = {ort: (bau / datei).read_bytes() for ort, datei in dateien.items()}
    if set(teile) != set(TEILE):
        raise Ungueltig(f"andere Teile als erwartet: {sorted(map(hex, teile))}")
    for ort, inhalt in teile.items():
        if ort < NVS.stop and ort + len(inhalt) > NVS.start:
            raise Ungueltig(f"{TEILE[ort]} überschriebe die Einstellungen")
    if beschreibung(teile[0x10000]) != (PROJEKT, fassung):
        raise Ungueltig(f"Bau gehört zu {beschreibung(teile[0x10000])}")
    if (bau / dateien[0x10000]).stat().st_mtime < _juengste_quelle():
        raise Ungueltig("Der Quelltext ist neuer als der Bau, nach „idf.py fullclean“ neu bauen")
    if len(teile[0x10000]) > PLATZ:
        raise Ungueltig("Firmware zu groß")
    return teile


def boards() -> list[dict[str, str]]:
    """Kennung und Name jedes Boards aus der Tabelle, mit der auch die Firmware gebaut ist."""
    tabelle = (HIER / "components" / "kern" / "boards.def").read_text("utf-8")
    zeilen = re.findall(r'^BOARD\(\w+,\s*"(\w+)",\s*"([^"]+)"', tabelle, re.MULTILINE)
    if not zeilen:
        raise Ungueltig("boards.def nennt kein Board")
    return [{"kennung": kennung, "name": name} for kennung, name in zeilen]


def packen(aus: Path, bau: Path, fassung: str, stand: str) -> list[str]:
    """Alle Dateien schreiben; zurück kommen die Zeilen von SHA256SUMS."""
    fertig: dict[str, bytes] = {}
    teile = []
    for ort, inhalt in sorted(teile_lesen(bau, fassung).items()):
        name = f"{PROJEKT}-{fassung}-{TEILE[ort]}.bin"
        fertig[name] = inhalt
        teile.append({"path": name, "offset": ort})
    fertig["manifest.json"] = _json(
        {
            "name": NAME,
            "version": fassung,
            "new_install_prompt_erase": True,
            "new_install_improv_wait_time": 15,
            "builds": [{"chipFamily": "ESP32", "parts": teile}],
        }
    )
    try:
        fertig["LIZENZEN.txt"] = lizenzen(bau).encode()
    except Fehlt as fehler:
        raise Ungueltig(f"Lizenzen: {fehler}") from fehler
    dateien = {
        name: {"sha256": hashlib.sha256(inhalt).hexdigest(), "groesse": len(inhalt)}
        for name, inhalt in sorted(fertig.items())
    }
    fertig["fassung.json"] = _json(
        {"version": fassung, "commit": stand, "boards": boards(), "dateien": dateien}
    )
    summen = [f"{hashlib.sha256(inhalt).hexdigest()}  {n}" for n, inhalt in sorted(fertig.items())]
    fertig["SHA256SUMS"] = ("\n".join(summen) + "\n").encode()
    if aus.exists() and any(aus.iterdir()):
        raise Ungueltig(f"{aus} ist nicht leer")
    aus.mkdir(parents=True, exist_ok=True)
    for name, inhalt in fertig.items():
        (aus / name).write_bytes(inhalt)
    return summen


def _juengste_quelle() -> float:
    """Zeit der letzten Änderung am Quelltext; ein älterer Bau gehörte nicht zum genannten Commit."""
    quellen = [
        *HIER.glob("main/*"),
        *(q for q in HIER.glob("seite/**/*") if q.suffix != ".pyc"),
        *HIER.glob("components/**/*"),
        *HIER.glob("sdkconfig.*"),
    ]
    quellen += [
        HIER / name
        for name in ("CMakeLists.txt", "partitions.csv", "version.txt", "dependencies.lock")
    ]
    return max(q.stat().st_mtime for q in quellen if q.is_file())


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
    lesen.add_argument("bau", type=Path)
    a = lesen.parse_args()
    fassung = (HIER / "version.txt").read_text("utf-8").split()[0]
    try:
        print("\n".join(packen(a.aus, a.bau, fassung, _stand())))
    except Ungueltig as fehler:
        print(fehler, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
