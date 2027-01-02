"""Die gebaute Firmware in QEMU starten und über das Netz prüfen: Anmeldung, Webseite, Bus und Update.

Aufruf in der ESP-IDF-Umgebung: python emulator_pruefen.py <Bauordner des Emulator-Ziels>
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import contextlib
import csv
import gzip
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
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
        self.lon, self.web, self.dns = _freier_port(), _freier_port(), _freier_port()
        self.protokoll = (self.ordner / "qemu.txt").open("wb")
        (self.ordner / "ausgabe.txt").write_bytes(b"")
        weiter = f"hostfwd=tcp:127.0.0.1:{self.lon}-:7654,hostfwd=tcp:127.0.0.1:{self.web}-:80"
        weiter += f",hostfwd=udp:127.0.0.1:{self.dns}-:53"
        qemu = shutil.which("qemu-system-xtensa") or "qemu-system-xtensa"
        # Neustarts beenden QEMU, denn ein Warmstart ließe dort einen Zeitgeber anstehen.
        befehl = [qemu, "-M", "esp32", "-m", "4M", "-nographic", "-monitor", "none", "-no-reboot"]
        # QEMU gibt nur etwas aus, solange jemand am Anschluss lauscht.
        lauscher = socket.create_server(("127.0.0.1", 0))
        lauscher.settimeout(20)
        datei = (self.ordner / "ausgabe.txt").as_posix()
        anschluss = f"socket,id=usb,host=127.0.0.1,port={lauscher.getsockname()[1]}"
        befehl += ["-chardev", f"{anschluss},logfile={datei}", "-serial", "chardev:usb"]
        befehl += ["-drive", f"file={self.flash.as_posix()},if=mtd,format=raw"]
        befehl += ["-global", "driver=timer.esp32.timg,property=wdt_disable,value=true"]
        befehl += ["-nic", f"user,model=open_eth,{weiter}"]
        self.prozess = subprocess.Popen(
            befehl, stdin=subprocess.DEVNULL, stdout=self.protokoll, stderr=subprocess.STDOUT
        )
        with lauscher:
            self.usb = Usb(lauscher.accept()[0])
        self.passwort = self.warten_auf(r"Bereit, Passwort: (\w+)")

    def ausgabe(self) -> str:
        return (self.ordner / "ausgabe.txt").read_text("utf-8", "replace")

    def qemu(self) -> str:
        """Was QEMU selbst meldet, und ob es noch läuft."""
        text = (self.ordner / "qemu.txt").read_text("utf-8", "replace")
        return f"QEMU, Ende {self.prozess.poll()}: {text[-2000:]}"

    def neu_gestartet(self) -> None:
        """Ein angekündigter Neustart beendet QEMU; danach wieder einschalten."""
        self.prozess.wait(60)
        self.beenden()
        self.einschalten()

    def warten_auf(self, muster: str, frist: float = 60) -> str:
        ende = time.monotonic() + frist
        while time.monotonic() < ende:
            treffer = re.findall(muster, self.ausgabe())
            if treffer:
                return treffer[-1]
            if self.prozess.poll() is not None:
                break
            time.sleep(0.2)
        raise AssertionError(f"„{muster}“ fehlt:\n{self.ausgabe()[-3000:]}\n{self.qemu()}")

    def beenden(self) -> None:
        if sys.exc_info()[0]:
            print(self.ausgabe()[:4000], "\n[…]\n", self.ausgabe()[-4000:], "\n", self.qemu())
        self.prozess.kill()
        self.prozess.wait()
        self.usb.fd.close()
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
        kopf["Authorization"] = self.ausweis("GET" if rumpf is None else "POST", pfad, name)
        try:
            with urllib.request.urlopen(urllib.request.Request(ort, rumpf, kopf), timeout=300) as a:
                inhalt = a.read()
                if a.headers["Content-Encoding"] == "gzip":
                    inhalt = gzip.decompress(inhalt)
                return a.status, inhalt.decode()
        except urllib.error.HTTPError as fehler:
            return fehler.code, fehler.read().decode("utf-8", "replace")

    def ausweis(self, methode: str, pfad: str, name: str = "admin") -> str:
        """Die Anmeldung für einen Aufruf, mit frischem Zufallswert."""
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.web}/api/stand", timeout=60)
            raise AssertionError("ohne Anmeldung erreichbar")
        except urllib.error.HTTPError as fehler:
            fehler.read()  # sonst bräche das Schließen die Verbindung ab
            assert fehler.code == 401
            felder = dict(re.findall(r'(\w+)="([^"]*)"', fehler.headers["WWW-Authenticate"]))
        return self._digest(felder, methode, pfad, name)

    def stand(self) -> dict:
        return json.loads(self.rufen("/api/stand")[1])

    def board(self, kennung: str, erwartet: int = 200) -> None:
        antwort = self.rufen("/api/board", json.dumps({"kennung": kennung}).encode())
        assert antwort[0] == erwartet, antwort

    def warten_auf_seite(self, frist: float = 60) -> None:
        ende = time.monotonic() + frist
        while True:
            with contextlib.suppress(OSError):
                self.stand()
                return
            assert time.monotonic() < ende, "Die Webseite erholt sich nicht"

    def teil_hochladen(self, firmware: bytes, bis: int) -> http.client.HTTPConnection:
        """Ein Update beginnen und nach `bis` Bytes stehen lassen."""
        web = http.client.HTTPConnection("127.0.0.1", self.web, timeout=60)
        web.putrequest("POST", "/api/firmware")
        web.putheader("Content-Length", str(len(firmware)))
        web.putheader("X-HeatNexus", "1")
        web.putheader("Authorization", self.ausweis("POST", "/api/firmware"))
        web.endheaders(firmware[:bis])
        return web

    def stromausfall(self) -> None:
        """Ohne Vorwarnung aus und wieder an."""
        self.beenden()
        self.einschalten()

    def _digest(self, felder: dict, methode: str, pfad: str, name: str) -> str:
        def h(*teile: str) -> str:
            return hashlib.md5(":".join(teile).encode()).hexdigest()

        ha1, ha2 = h(name, felder["realm"], self.passwort), h(methode, pfad)
        antwort = h(ha1, felder["nonce"], "00000001", "abc", "auth", ha2)
        werte = {"username": name, "realm": felder["realm"], "nonce": felder["nonce"], "uri": pfad}
        werte |= {"cnonce": "abc", "response": antwort}
        return "Digest qop=auth, nc=00000001, " + ", ".join(f'{k}="{w}"' for k, w in werte.items())


class Usb:
    """Der Browser am USB-Anschluss; liest Improv-Pakete zwischen den Meldungen."""

    def __init__(self, fd: socket.socket) -> None:
        """Ab der Verbindung alles mitlesen, sonst staut sich die Ausgabe."""
        self.fd = fd
        self.rest = b""
        self.neues: queue.Queue[bytes] = queue.Queue()
        threading.Thread(target=self._mitlesen, daemon=True).start()

    def _mitlesen(self) -> None:
        with contextlib.suppress(OSError):
            while stueck := self.fd.recv(4096):
                self.neues.put(stueck)

    def senden(self, befehl: int, inhalt: bytes = b"", summe: int = 0) -> None:
        paket = b"IMPROV\x01\x03" + bytes((len(inhalt) + 2, befehl, len(inhalt))) + inhalt
        self.fd.sendall(paket + bytes(((sum(paket) + summe) & 0xFF,)) + b"\n")

    def wlan(self, ssid: str, passwort: str) -> None:
        teile = (ssid.encode(), passwort.encode())
        self.senden(1, b"".join(bytes((len(x),)) + x for x in teile))

    def paket(self) -> tuple[int, bytes]:
        """Art und Daten des nächsten Pakets; es beginnt immer am Zeilenanfang."""
        while True:
            i = self.rest.find(b"\nIMPROV\x01")
            if i >= 0 and len(self.rest) >= i + 10 and len(self.rest) >= i + 11 + self.rest[i + 9]:
                n = self.rest[i + 9]
                paket, self.rest = self.rest[i + 1 : i + 11 + n], self.rest[i + 11 + n :]
                assert sum(paket[:-1]) & 0xFF == paket[-1], paket
                return paket[7], paket[9:-1]
            self.rest += self.neues.get(timeout=20)

    def texte(self, befehl: int) -> list[str]:
        art, daten = self.paket()
        assert (art, daten[0], daten[1]) == (4, befehl, len(daten) - 2), (art, daten)
        texte, i = [], 2
        while i < len(daten):
            texte.append(daten[i + 1 : i + 1 + daten[i]].decode())
            i += 1 + daten[i]
        return texte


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

        with urllib.request.urlopen(f"http://127.0.0.1:{b.web}/", timeout=60) as a:
            seite = gzip.decompress(a.read()).decode()
        assert "LON-Bridge" in seite and b.passwort not in seite, "offen, aber ohne Geheimnis"
        assert b.rufen("/api/stand", name="fremd")[0] == 401
        frage = urllib.request.Request(
            f"http://127.0.0.1:{b.web}/api/stand", headers={"X-HeatNexus": "seite"}
        )
        try:
            urllib.request.urlopen(frage, timeout=60)
            raise AssertionError("ohne Anmeldung erreichbar")
        except urllib.error.HTTPError as fehler:
            fehler.read()
            art = fehler.headers["WWW-Authenticate"].split()[0]
            assert (fehler.code, art) == (401, "HeatNexus"), "sonst fragt der Browser selbst"
        stand = b.stand()
        assert (stand["sender"], stand["heatnexus"]) == ("aus", True), stand
        ein = b'{"ein":true}'
        assert b.rufen("/api/sender", ein, kopf={"X-Fremd": "1"})[0] == 403
        assert b.rufen("/api/sender", b"{")[0] == 400

        # Solange das Board nicht feststeht, lässt sich der Sender nicht einschalten.
        assert stand["board"] == ""
        assert [e["kennung"] for e in stand["boards"]] == ["devkit", "core2"]
        assert b.rufen("/api/sender", ein)[0] == 200
        assert zwei.fragen("SCAN") == "ERR TXOFF"
        assert (b.stand()["sender"], b.stand()["rahmen"]) == ("aus", 0)
        b.board("anderes", 400)
        b.board("devkit")
        assert b.stand()["board"] == "devkit"
        assert b.stand()["sender"] == "aus", "Einschalten bleibt ein eigener Schritt"
        assert b.rufen("/api/sender", ein)[0] == 200
        assert zwei.fragen("SCAN") == "ERR WAIT"
        assert b.stand()["wartet"] > 500

        firmware = (bau / "heatnexus-lon-emulator.bin").read_bytes()
        assert b.rufen("/api/firmware", b"\xe9" + bytes(5000))[0] == 400
        fremd = firmware.replace(b"heatnexus-lon-emulator", b"heatnexus-lon-anderes!", 1)
        assert b.rufen("/api/firmware", fremd)[0] == 400
        assert b.ausgabe().count("fremde Firmware") == 2
        assert zwei.fragen("SCAN") == "ERR WAIT", (
            "Nach einer Absage nimmt der Bus wieder Anfragen an"
        )
        halb = firmware[: len(firmware) // 2]
        zu_gross = firmware + bytes(0x1E0001 - len(firmware))
        falsche = {"halb": halb, "zu groß": zu_gross, "leer": b""}
        for name in ("bootloader/bootloader.bin", "partition_table/partition-table.bin"):
            falsche[name] = (bau / name).read_bytes()
        for name, datei in falsche.items():
            assert b.rufen("/api/firmware", datei)[0] == 400, name
        kaputt = bytearray(firmware)
        kaputt[len(kaputt) // 2] ^= 0xFF
        assert b.rufen("/api/firmware", bytes(kaputt))[0] == 400
        assert b.rufen("/api/firmware", firmware)[0] == 200
        passwort, platz = b.passwort, b.stand()["platz"]
        b.neu_gestartet()
        assert b.passwort == passwort
        assert b.stand()["board"] == "devkit"
        assert b.stand()["platz"] != platz
        assert "Loaded app from partition at offset 0x1f0000" in b.ausgabe()
        leitung, antwort = b.anmelden()
        assert (antwort, leitung.fragen("SCAN")) == ("OK", "ERR WAIT")
        assert "gut 0009" in b.rufen("/api/diagnose")[1]

        # Ein zweites Update wartet, bis das erste bestätigt ist.
        assert b.rufen("/api/firmware", firmware)[0] == 409
        assert b.stand()["probe"]
        b.board("core2", 409)
        for pfad in ("neustart", "passwort", "wiederherstellen", "zuruecksetzen"):
            assert b.rufen(f"/api/{pfad}", b'{"neu":"neuesPasswort2"}')[0] == 409, pfad

        # Wer während der Probezeit den Strom trennt, hat wieder die alte Firmware.
        b.beenden()
        b.einschalten()
        assert "Loaded app from partition at offset 0x10000" in b.ausgabe()
    finally:
        b.beenden()


def einrichten(bau: Path, ordner: Path) -> None:
    """Die Webseite von der ersten Anmeldung bis zum Ersatzgerät."""
    b = Bridge(bau, ordner)
    try:

        def senden(pfad: str, **inhalt) -> int:
            return b.rufen(f"/api/{pfad}", json.dumps(inhalt).encode())[0]

        # Im eigenen WLAN führt jede fremde Adresse zur Startseite, und jeder Name zur Bridge.
        web = http.client.HTTPConnection("127.0.0.1", b.web, timeout=10)
        web.request("GET", "/generate_204")
        antwort = web.getresponse()
        assert (antwort.status, antwort.headers["Location"]) == (302, "http://192.0.2.1/start")
        web.close()
        ort = f"http://127.0.0.1:{b.web}"
        with urllib.request.urlopen(f"{ort}/start", timeout=10) as start:
            seite = start.read().decode().split("<script>")[0]
            assert "http://192.0.2.1<" in seite, "Lesbar auch ohne Skript"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.settimeout(10)
            frage = bytes.fromhex("abcd0100000100000000000001610162000001" + "0001")
            udp.sendto(frage, ("127.0.0.1", b.dns))
            assert udp.recv(512).endswith(bytes((192, 0, 2, 1)))

        # WLAN: erst probieren, dann speichern; die Bridge startet dafür nicht neu.
        for falsch in ({}, {"ssid": "", "passwort": "richtig1"}, {"ssid": "X", "passwort": "kurz"}):
            assert senden("wlan", **falsch) == 400, falsch
        for ssid, passwort, grund in (
            ("Nirgends", "richtig1", "nichtgefunden"),
            ("Emulator", "falsch12", "passwort"),
        ):
            assert senden("wlan", ssid=ssid, passwort=passwort) == 200
            w = b.stand()["wlan"]
            assert (w["probe"], w["probeGrund"]) == ("gescheitert", grund)
            assert (w["probeName"], w["eingerichtet"]) == (ssid, False)
        assert senden("wlan", ssid="Emulator", passwort="richtig12") == 200
        w = b.stand()["wlan"]
        assert (w["probe"], w["name"], w["eingerichtet"]) == ("gelungen", "Emulator", True)
        assert b.prozess.poll() is None
        assert not b.stand()["gekoppelt"]

        # Diagnose und Sicherung ohne Haken verraten weder WLAN noch Passwort.
        diagnose = b.rufen("/api/diagnose")[1]
        for teil in ("[Betrieb]", "[WLAN]", "[Bus]", "[Mitschnitt]", "Starts: 1\n", "läuft"):
            assert teil in diagnose, diagnose
        ohne = b.rufen("/api/sichern", b'{"passwoerter":false}')[1]
        for geheim in ("richtig12", b.passwort):
            assert geheim not in diagnose
            assert geheim not in ohne
        assert "Emulator" not in diagnose
        assert json.loads(ohne)["wlan"] == {"name": "Emulator"}

        # Ein neues Passwort gilt nach dem Neustart für alles.
        for falsch in ("zukurz", "x" * 64, "mit Umlaut ä 123", None):
            assert senden("passwort", neu=falsch) == 400, falsch
        b.board("devkit")
        assert senden("sender", ein=True) == 200
        assert senden("passwort", neu="neuesPasswort2") == 200
        b.neu_gestartet()
        assert b.passwort == "neuesPasswort2"
        leitung, antwort = b.anmelden()
        assert antwort == "OK"
        leitung.fd.close()
        ganz, nochmal = (b.rufen("/api/sichern", b'{"passwoerter":true}')[1] for _ in range(2))
        inhalt = json.loads(ganz)
        umschlag = base64.b64decode(inhalt["geheim"])
        for geheim in ("neuesPasswort2", "richtig12"):
            assert geheim not in ganz
            assert geheim.encode() not in umschlag
        assert json.loads(nochmal)["geheim"] != inhalt["geheim"]
        assert inhalt["wlan"] == {"name": "Emulator"}
        assert inhalt["sender"] is True
        assert not b.stand()["gekoppelt"], "Der Sender ist noch nicht frei"

        # Zurücksetzen, dann die Sicherung einspielen: wie ein Ersatzgerät.
        danach = json.loads(b.rufen("/api/zuruecksetzen", b"")[1])
        b.stromausfall()  # Was die Antwort nennt, gilt auch, wenn jemand sofort den Stecker zieht.
        neu = b.passwort
        assert danach == {
            "wlan": "heatnexus-lon-qemu",
            "passwort": neu,
            "adresse": "http://192.0.2.1",
        }
        assert neu != "neuesPasswort2"
        stand = b.stand()
        assert (stand["sender"], stand["wlan"]["eingerichtet"]) == ("aus", False)
        for schaden in (
            {"art": "anderes"},
            {"fassung": 2},
            {"sender": "ja"},
            {"geheim": "kurz"},
            {"geheim": 5},
            {"wlan": {"name": ""}},
            {"wlan": "Emulator"},
        ):
            daten = {"sicherung": inhalt | schaden, "passwort": "neuesPasswort2"}
            assert senden("wiederherstellen", **daten) == 400, schaden
        verdreht = base64.b64encode(umschlag[:-1] + bytes((umschlag[-1] ^ 1,))).decode()
        for schaden, passwort in (
            ({}, None),
            ({}, neu),
            ({}, "neuesPasswort3"),
            ({"geheim": verdreht}, "neuesPasswort2"),
            ({"wlan": {"name": "Anderes"}}, "neuesPasswort2"),
        ):
            daten = {"sicherung": inhalt | schaden, "passwort": passwort}
            assert senden("wiederherstellen", **daten) == 403, schaden
        assert b.rufen("/api/wiederherstellen", b"kein JSON")[0] == 400
        assert b.rufen("/api/wiederherstellen", b" " * 5000)[0] == 400
        stand = b.stand()
        assert (stand["sender"], stand["wlan"]["eingerichtet"]) == ("aus", False), "Nichts halb"
        assert stand["board"] == "", "Das Ersatzgerät kann ein anderes Board sein"
        b.board("devkit")
        daten = {"sicherung": inhalt | {"kuenftig": 1}, "passwort": "neuesPasswort2"}
        assert senden("wiederherstellen", **daten) == 200
        b.neu_gestartet()
        assert b.passwort == "neuesPasswort2"
        stand = b.stand()
        assert (stand["sender"], stand["wlan"]["name"]) == ("hoert", "Emulator")
        assert stand["wartet"] > 500, "Ein Ersatzgerät hört zuerst die volle Zeit mit"

        assert b.rufen("/api/neustart", b"")[0] == 200
        b.neu_gestartet()
        assert b.stand()["sender"] == "hoert"
    finally:
        b.beenden()


def am_usb(bau: Path, ordner: Path) -> None:
    """WLAN über den USB-Anschluss einrichten, wie es der Browser nach dem Aufspielen tut."""
    stand, fehler = 1, 2
    b = Bridge(bau, ordner)
    try:
        usb = b.usb
        usb.fd.sendall(b"Unsinn\nIMPROV\x01\x03")
        time.sleep(1)  # Ein abgerissenes Paket gilt nach kurzer Stille nicht mehr.
        usb.senden(2)
        assert usb.paket() == (stand, b"\x02")
        usb.senden(3)
        name, fassung, chip, geraet = usb.texte(3)
        assert name == "HeatNexus LON-Bridge"
        assert (fassung, chip) == (b.stand()["fassung"], "ESP32")
        assert geraet == f"heatnexus-lon-qemu, Password: {b.passwort}"
        usb.senden(4)
        assert usb.texte(4) == ["Emulator", "-60", "YES"]
        assert usb.texte(4) == []
        usb.senden(7)
        assert usb.paket() == (fehler, b"\x02")
        usb.senden(2, summe=1)
        assert usb.paket() == (fehler, b"\x01")
        usb.wlan("Emulator", "kurz")
        assert usb.paket() == (fehler, b"\x03")
        for ssid, passwort in (("Nirgends", "richtig1"), ("Emulator", "falsch12")):
            usb.wlan(ssid, passwort)
            erwartet = [(fehler, b"\0"), (stand, b"\x03"), (stand, b"\x02"), (fehler, b"\x03")]
            assert [usb.paket() for _ in erwartet] == erwartet
        assert b.stand()["wlan"]["eingerichtet"] is False
        usb.wlan("Emulator", "richtig12")
        erwartet = [(fehler, b"\0"), (stand, b"\x03"), (stand, b"\x04")]
        assert [usb.paket() for _ in erwartet] == erwartet
        ort = f"http://{b.stand()['adresse']}/"
        assert usb.texte(1) == [ort]
        assert b.stand()["wlan"]["name"] == "Emulator"
        usb.senden(2)
        assert usb.paket() == (stand, b"\x04")
        assert usb.texte(2) == [ort]
        # Die Webseite stört die Antworten am Anschluss nicht.
        for _ in range(20):
            usb.senden(3)
            assert b.rufen("/api/stand")[0] == 200
            assert usb.texte(3)[3] == geraet
        # Nach dem Neustart gilt das gespeicherte WLAN sofort als eingerichtet.
        assert b.rufen("/api/neustart", b"")[0] == 200
        b.neu_gestartet()
        b.usb.senden(2)
        assert b.usb.paket() == (stand, b"\x04")
        assert b.usb.texte(2) == [ort]
    finally:
        b.beenden()


def strom_weg(bau: Path, ordner: Path) -> None:
    """Der Strom fällt mitten im Update aus: Danach läuft die alte Firmware und nimmt die neue an."""
    b = Bridge(bau, ordner)
    try:
        firmware = (bau / "heatnexus-lon-emulator.bin").read_bytes()
        passwort = b.passwort
        for anteil in (0.05, 0.6, 0.999):
            web = b.teil_hochladen(firmware, int(len(firmware) * anteil))
            time.sleep(6)
            b.stromausfall()
            web.close()
            assert "Loaded app from partition at offset 0x10000" in b.ausgabe(), anteil
            assert b.passwort == passwort
        # Bricht nur die Verbindung ab, geht es ohne Neustart weiter.
        b.teil_hochladen(firmware, len(firmware) // 3).close()
        leitung, antwort = b.anmelden()
        assert antwort == "OK"
        ende = time.monotonic() + 30
        while "Firmware abgelehnt" not in b.ausgabe():
            assert time.monotonic() < ende
            time.sleep(0.5)
        assert leitung.fragen("PING") == "OK"
        assert b.rufen("/api/firmware", firmware)[0] == 200
        # Gleich nach der Zusage, noch vor dem eigenen Neustart.
        b.stromausfall()
        assert "Loaded app from partition at offset 0x1f0000" in b.ausgabe()
    finally:
        b.beenden()


def gedraenge(bau: Path, ordner: Path) -> None:
    """Viele Verbindungen und viele Aufrufe: HeatNexus bleibt verbunden, der Speicher bleibt frei."""
    b = Bridge(bau, ordner)
    try:
        leitung, antwort = b.anmelden()
        assert antwort == "OK"
        b.stand()
        vorher = b.stand()
        for _ in range(3):
            stumme = []
            for port in (b.web, b.lon) * 12:
                with contextlib.suppress(OSError):
                    stumme.append(socket.create_connection(("127.0.0.1", port), 5))
            for _ in range(10):
                assert leitung.fragen("PING") == "OK"
            assert leitung.fragen("STAT").startswith("S sender=off ")
            for s in stumme:
                s.close()
            # Die Webseite darf kurz voll sein, muss sich aber von selbst erholen.
            b.warten_auf_seite()
        for _ in range(150):
            assert b.rufen("/api/stand")[0] == 200
        for _ in range(20):
            assert b.rufen("/api/diagnose")[0] == 200
        time.sleep(2)
        nachher = b.stand()
        print(
            "Speicher frei:",
            vorher["speicher"],
            "->",
            nachher["speicher"],
            "min",
            nachher["speicherMin"],
        )
        assert nachher["speicher"] > vorher["speicher"] - 8000
        assert nachher["speicherMin"] > 40_000
        assert nachher["laeuft"] > vorher["laeuft"]
        assert leitung.fragen("PING") == "OK"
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
    """Mit freiem Sender: suchen, lesen und mitlesen. Die Firmware davor kannte noch kein Board."""
    b = Bridge(bau, ordner, _nvs(ordner))
    try:
        assert b.passwort == PASSWORT
        leitung, _ = b.anmelden()
        assert (b.stand()["sender"], b.stand()["board"]) == ("aus", "")
        b.board("devkit")
        assert b.rufen("/api/sender", b'{"ein":true}')[0] == 200
        assert leitung.fragen("SCAN") == "ERR WAIT"
        ende = time.monotonic() + 90
        while b.stand()["sender"] != "frei":
            assert time.monotonic() < ende, b.ausgabe()[-2000:]
            time.sleep(1)
        assert not b.stand()["gekoppelt"], "Eine kurze Anmeldung richtet noch nichts ein"
        assert leitung.fragen("SCAN") == "N 60 02A4C6E8003C 9000011403000001"
        assert leitung.zeile() == "OK"
        assert leitung.fragen("Q 5 60 0B020A") == "A 5 0B010A000A"
        assert leitung.fragen("Q 6 61 0B020A") == "E 6 TIMEOUT"
        # Der einzige Schreibbefehl: `3/58` am Heizkreis 15 auf -0,5 K, danach zurücklesen.
        lesen = "0E0106210403BA0040"
        assert leitung.fragen(f"Q 7 15 {lesen}") == "A 7 0E0106210ABA010D041E00E2FF0000"
        assert leitung.fragen("Q 8 15 0E0206230603BA0040FBFF") == "A 8"
        assert leitung.fragen(f"Q 9 15 {lesen}") == "A 9 0E0106210ABA010D041E00E2FFFBFF"
        assert leitung.fragen("Q 10 15 0E0306230603BA00401F00") == "E 10 DENIED", "3,1 K"
        assert leitung.fragen("STAT").startswith("S sender=on ")
        vorher = b.stand()["speicher"]
        for nr in range(100, 200):
            assert leitung.fragen(f"Q {nr} 60 0B020A") == f"A {nr} 0B010A000A"
        assert b.stand()["speicher"] > vorher - 4000
        assert b.rufen("/api/suchen", b"")[0] == 200
        time.sleep(8)
        stand = b.stand()
        assert stand["geraete"][0]["knoten"] == 60
        assert stand["stille"] < 30
        ende = time.monotonic() + 90
        while not b.stand()["gekoppelt"]:
            assert time.monotonic() < ende, b.ausgabe()[-2000:]
            time.sleep(1)
        diagnose = b.rufen("/api/diagnose")[1]
        assert "Knoten 60: 9000011403000001" in diagnose
        assert "0B010A000A" in diagnose, "Werte der Heizung bleiben lesbar"
        assert "02A4C6E8003C" not in diagnose, "Seriennummern nicht"

        # Ein anderes Board gilt nach dem Neustart, und der Sender ist dann aus.
        b.board("core2")
        b.stromausfall()  # gleich nach der Antwort
        stand = b.stand()
        assert (stand["board"], stand["sender"], stand["gekoppelt"]) == ("core2", "aus", True)

        # Ohne Zeitabschaltung sendet das Board nach einem Neustart erst, wenn ihn jemand einschaltet.
        assert b.rufen("/api/sender", b'{"ein":true}')[0] == 200
        ende = time.monotonic() + 10
        while b.stand()["sender"] == "aus":
            assert time.monotonic() < ende, b.ausgabe()[-2000:]
            time.sleep(0.5)
        time.sleep(2)
        b.stromausfall()
        assert b.stand()["sender"] == "aus"
    finally:
        b.beenden()


def main() -> int:
    bau = Path(sys.argv[1]).resolve()
    # Ein Emulator braucht zwei Kerne; mit weniger laufen die Fristen der Firmware ab.
    zugleich = max(1, (os.cpu_count() or 2) // 2)
    with tempfile.TemporaryDirectory() as ordner, ThreadPoolExecutor(zugleich) as nebeneinander:
        laeufe = []
        for pruefung in (erster_start, einrichten, am_usb, strom_weg, gedraenge, am_bus):
            eigener = Path(ordner) / pruefung.__name__
            eigener.mkdir()
            laeufe.append((pruefung.__name__, nebeneinander.submit(pruefung, bau, eigener)))
        for name, lauf in laeufe:
            lauf.result()
            print(f"{name}: bestanden")
    return 0


if __name__ == "__main__":
    sys.exit(main())
