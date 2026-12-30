"""Die gebaute Firmware in QEMU starten und über das Netz prüfen: Anmeldung, Webseite, Bus und Update.

Aufruf in der ESP-IDF-Umgebung: python emulator_pruefen.py <Bauordner des Emulator-Ziels>
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

FLASH = 4 * 1024 * 1024
NVS_ORT, NVS_GROESSE = 0x9000, 0x5000
PASSWORT = "abcdefghjkmn"


class Bridge:
    """Eine Bridge in QEMU, mit Weiterleitung ihrer beiden Ports auf diesen Rechner."""

    def __init__(self, bau: Path, ordner: Path, nvs: bytes = b"") -> None:
        """Flash-Abbild zusammensetzen und starten."""
        self.ordner = ordner
        inhalt = bytearray(b"\xff" * FLASH)
        teile = json.loads((bau / "flasher_args.json").read_text())["flash_files"]
        for ort, datei in teile.items():
            roh = (bau / datei).read_bytes()
            inhalt[int(ort, 16) : int(ort, 16) + len(roh)] = roh
        inhalt[NVS_ORT : NVS_ORT + len(nvs)] = nvs
        flash = ordner / "flash.bin"
        flash.write_bytes(inhalt)
        self.flash = flash
        self.einschalten()

    def einschalten(self) -> None:
        self.lon, self.web = _freier_port(), _freier_port()
        self.protokoll = (self.ordner / "ausgabe.txt").open("wb")
        weiter = f"hostfwd=tcp:127.0.0.1:{self.lon}-:7654,hostfwd=tcp:127.0.0.1:{self.web}-:80"
        qemu = shutil.which("qemu-system-xtensa") or "qemu-system-xtensa"
        # Neustarts beenden QEMU, denn ein Warmstart ließe dort einen Zeitgeber anstehen.
        befehl = [qemu, "-M", "esp32", "-m", "4M", "-nographic", "-monitor", "none", "-no-reboot"]
        befehl += ["-serial", "stdio"]
        befehl += ["-drive", f"file={self.flash.as_posix()},if=mtd,format=raw"]
        befehl += ["-global", "driver=timer.esp32.timg,property=wdt_disable,value=true"]
        befehl += ["-nic", f"user,model=open_eth,{weiter}"]
        self.prozess = subprocess.Popen(
            befehl, stdin=subprocess.DEVNULL, stdout=self.protokoll, stderr=subprocess.STDOUT
        )
        self.passwort = self.warten_auf(r"Bereit, Passwort: (\w+)")

    def ausgabe(self) -> str:
        return (self.ordner / "ausgabe.txt").read_text("utf-8", "replace")

    def warten_auf(self, muster: str, frist: float = 60) -> str:
        ende = time.monotonic() + frist
        while time.monotonic() < ende:
            treffer = re.findall(muster, self.ausgabe())
            if treffer:
                return treffer[-1]
            if self.prozess.poll() is not None:
                break
            time.sleep(0.2)
        raise AssertionError(f"„{muster}“ fehlt:\n{self.ausgabe()[-3000:]}")

    def beenden(self) -> None:
        if sys.exc_info()[0]:
            print(self.ausgabe()[:4000], "\n[…]\n", self.ausgabe()[-4000:])
        self.prozess.kill()
        self.prozess.wait()
        self.protokoll.close()

    def anmelden(self, passwort: str | None = None) -> tuple[Leitung, str]:
        leitung = Leitung(self.lon)
        gruss = leitung.zeile().split()
        assert gruss[:2] == ["HNLON", "1"], gruss
        schluessel = (passwort or self.passwort).encode()
        ausweis = hmac.new(schluessel, bytes.fromhex(gruss[3]), hashlib.sha256).hexdigest()
        return leitung, leitung.fragen(f"AUTH {ausweis}")

    def rufen(self, pfad: str, rumpf: bytes | None = None, kopf: dict | None = None, name="admin"):
        """Ein Aufruf der Webseite; zurück kommen Status und Text."""
        ort = f"http://127.0.0.1:{self.web}{pfad}"
        kopf = {"X-HeatNexus": "1"} if kopf is None and rumpf is not None else kopf or {}
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.web}/", timeout=10)
            raise AssertionError("ohne Anmeldung erreichbar")
        except urllib.error.HTTPError as fehler:
            assert fehler.code == 401
            felder = dict(re.findall(r'(\w+)="([^"]*)"', fehler.headers["WWW-Authenticate"]))
        kopf["Authorization"] = self._digest(felder, "GET" if rumpf is None else "POST", pfad, name)
        try:
            with urllib.request.urlopen(urllib.request.Request(ort, rumpf, kopf), timeout=300) as a:
                return a.status, a.read().decode()
        except urllib.error.HTTPError as fehler:
            return fehler.code, fehler.read().decode("utf-8", "replace")

    def _digest(self, felder: dict, methode: str, pfad: str, name: str) -> str:
        def h(*teile: str) -> str:
            return hashlib.md5(":".join(teile).encode()).hexdigest()

        ha1, ha2 = h(name, felder["realm"], self.passwort), h(methode, pfad)
        antwort = h(ha1, felder["nonce"], "00000001", "abc", "auth", ha2)
        werte = {"username": name, "realm": felder["realm"], "nonce": felder["nonce"], "uri": pfad}
        werte |= {"cnonce": "abc", "response": antwort}
        return "Digest qop=auth, nc=00000001, " + ", ".join(f'{k}="{w}"' for k, w in werte.items())


class Leitung:
    """Eine Verbindung zum Zeilenprotokoll."""

    def __init__(self, port: int) -> None:
        """Verbinden; QEMU nimmt auch an, bevor die Firmware lauscht."""
        self.fd = socket.create_connection(("127.0.0.1", port), 10)
        self.fd.settimeout(35)
        self.datei = self.fd.makefile("rwb")

    def zeile(self) -> str:
        return self.datei.readline().decode("ascii").strip()

    def fragen(self, text: str) -> str:
        self.datei.write(f"{text}\n".encode())
        self.datei.flush()
        return self.zeile()


def _freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def erster_start(bau: Path, ordner: Path) -> None:
    """Fabrikneu: Passwort, Anmeldung, Webseite, Sperre und Update."""
    b = Bridge(bau, ordner)
    try:
        assert re.fullmatch(r"[a-km-np-z2-9]{12}", b.passwort), b.passwort
        for _ in range(6):
            assert b.anmelden("falsch")[1] == "ERR AUTH"
        stumme = [Leitung(b.lon) for _ in range(6)]
        assert all(s.zeile().startswith("HNLON ") for s in stumme)
        eins, antwort = b.anmelden()
        assert antwort == "OK"
        assert eins.fragen("SCAN") == "ERR TXOFF"
        assert eins.fragen("Q 1 60 0B030A") == "E 1 DENIED"
        zwei, antwort = b.anmelden()
        assert antwort == "OK"
        assert eins.zeile() == "", "Die neue Anmeldung löst die alte ab"

        assert b.rufen("/", name="fremd")[0] == 401
        assert "LON-Bridge" in b.rufen("/")[1]
        stand = json.loads(b.rufen("/api/stand")[1])
        assert (stand["sender"], stand["heatnexus"]) == ("aus", True), stand
        ein = b'{"ein":true}'
        assert b.rufen("/api/sender", ein, kopf={"X-Fremd": "1"})[0] == 403
        assert b.rufen("/api/sender", b"{")[0] == 400
        assert b.rufen("/api/sender", ein)[0] == 200
        assert zwei.fragen("SCAN") == "ERR WAIT"
        assert json.loads(b.rufen("/api/stand")[1])["wartet"] > 500

        firmware = (bau / "heatnexus-lon-emulator.bin").read_bytes()
        assert b.rufen("/api/firmware", b"\xe9" + bytes(5000))[0] == 400
        fremd = firmware.replace(b"heatnexus-lon-emulator", b"heatnexus-lon-anderes!", 1)
        assert b.rufen("/api/firmware", fremd)[0] == 400
        assert b.ausgabe().count("fremde Firmware") == 2
        kaputt = bytearray(firmware)
        kaputt[len(kaputt) // 2] ^= 0xFF
        assert b.rufen("/api/firmware", bytes(kaputt))[0] == 400
        assert b.rufen("/api/firmware", firmware)[0] == 200
        passwort = b.passwort
        b.prozess.wait(60)
        b.beenden()
        b.einschalten()
        assert b.passwort == passwort
        assert "Loaded app from partition at offset 0x1f0000" in b.ausgabe()
        leitung, antwort = b.anmelden()
        assert (antwort, leitung.fragen("SCAN")) == ("OK", "ERR WAIT")
        assert "gut 0009" in b.rufen("/api/mitschnitt")[1]

        # Wer während der Probezeit neu startet, hat wieder die alte Firmware.
        b.beenden()
        b.einschalten()
        assert "Loaded app from partition at offset 0x10000" in b.ausgabe()
    finally:
        b.beenden()


def _nvs(ordner: Path) -> bytes:
    """Ein Speicher, in dem der Sender schon einmal frei war; dann reicht eine Minute Mithören."""
    with (ordner / "nvs.csv").open("w", newline="") as datei:
        csv.writer(datei).writerows(
            [
                ("key", "type", "encoding", "value"),
                ("bridge", "namespace", "", ""),
                ("passwort", "data", "string", PASSWORT),
                ("sender", "data", "u8", 3),
            ]
        )
    werkzeug = "components/nvs_flash/nvs_partition_generator/nvs_partition_gen.py"
    befehl = [sys.executable, str(Path(os.environ["IDF_PATH"]) / werkzeug), "generate"]
    befehl += [str(ordner / "nvs.csv"), str(ordner / "nvs.bin"), hex(NVS_GROESSE)]
    subprocess.run(befehl, check=True, stdout=subprocess.DEVNULL)
    return (ordner / "nvs.bin").read_bytes()


def am_bus(bau: Path, ordner: Path) -> None:
    """Mit freiem Sender: suchen, lesen und mitlesen."""
    b = Bridge(bau, ordner, _nvs(ordner))
    try:
        assert b.passwort == PASSWORT
        leitung, _ = b.anmelden()
        assert leitung.fragen("SCAN") == "ERR WAIT"
        ende = time.monotonic() + 90
        while json.loads(b.rufen("/api/stand")[1])["sender"] != "frei":
            assert time.monotonic() < ende, b.ausgabe()[-2000:]
            time.sleep(1)
        assert leitung.fragen("SCAN") == "N 60 02A4C6E8003C 9000011403000001"
        assert leitung.zeile() == "OK"
        assert leitung.fragen("Q 5 60 0B020A") == "A 5 0B010A000A"
        assert leitung.fragen("Q 6 61 0B020A") == "E 6 TIMEOUT"
        assert leitung.fragen("STAT").startswith("S sender=on ")
        assert b.rufen("/api/suchen", b"")[0] == 200
        time.sleep(8)
        assert json.loads(b.rufen("/api/stand")[1])["geraete"][0]["knoten"] == 60
    finally:
        b.beenden()


def main() -> int:
    bau = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as ordner, ThreadPoolExecutor() as nebeneinander:
        laeufe = []
        for pruefung in (erster_start, am_bus):
            eigener = Path(ordner) / pruefung.__name__
            eigener.mkdir()
            laeufe.append((pruefung.__name__, nebeneinander.submit(pruefung, bau, eigener)))
        for name, lauf in laeufe:
            lauf.result()
            print(f"{name}: bestanden")
    return 0


if __name__ == "__main__":
    sys.exit(main())
