"""Den Kern der Bridge-Firmware am PC übersetzen und an nachgebildeten Geräten betreiben.

Jeder Rahmen läuft als Pulsfolge durch Kodierung und Dekodierung. Die Uhr ist eine Zahl und
springt bis zur nächsten Frist, eine Minute am Bus dauert so nur Millisekunden.
"""

from __future__ import annotations

import asyncio
import contextlib
import ctypes as c
import functools
import hashlib
import hmac
import importlib.util
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile

import pytest

from .lon_nachbildung import Bus, Nachbildung

KERN = Path(__file__).parent.parent / "firmware" / "lon-bridge" / "components" / "kern"
# Je veröffentlichter Firmware ein Ordner mit ihrem Kern und `lon_kern.c`: Bridges im Feld laufen damit weiter.
VEROEFFENTLICHT = sorted((Path(__file__).parent / "daten" / "lon_firmware").glob("*.*.*"))
KEINS, ANTWORT, ZEIT_UM, BESETZT, GESPERRT, VERBOTEN, SUCHE_FERTIG = range(7)
AUS, HOERT, STILL, SCHNELL, BELEGT, STOERUNG, FREI = range(7)
GESENDET, LEITUNG_BELEGT, SENDEFEHLER = range(3)
SCHRITT_MS = 10
# So lange hält ein Gerät die letzte Transaktion eines Absenders für dieselbe.
MERKZEIT_MS = 8000


def _gefundener() -> list[str] | None:
    for name in (os.environ.get("CC"), "cc", "gcc", "clang"):
        if name and shutil.which(name):
            return [name]
    return [sys.executable, "-m", "ziglang", "cc"] if importlib.util.find_spec("ziglang") else None


def c_uebersetzer() -> list[str]:
    """Der C-Übersetzer; ohne ihn entfällt der Test, in der CI nicht."""
    befehl = _gefundener()
    if befehl is None:
        if os.environ.get("HEATNEXUS_ALLES_PRUEFEN"):
            pytest.fail("Kein C-Übersetzer gefunden")
        pytest.skip("Kein C-Übersetzer gefunden")
    return befehl


@functools.cache
def kern(quelle: Path = KERN) -> c.CDLL:
    """Die Bibliothek mit dem Kern aus `quelle`, in der Vorgabe dem jetzigen."""
    befehl = c_uebersetzer()
    ziel = Path(tempfile.mkdtemp(prefix="lonkern")) / ("kern.dll" if os.name == "nt" else "kern.so")
    quellen = [*map(str, sorted(quelle.glob("*.c")))]
    if quelle == KERN:
        quellen.append(str(Path(__file__).with_name("lon_kern.c")))
    schalter = ["-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-shared", f"-I{quelle}"]
    schalter += [] if os.name == "nt" else ["-fPIC"]
    subprocess.run([*befehl, *schalter, *quellen, "-o", str(ziel)], check=True)
    bib = c.CDLL(str(ziel))
    zeiger, u32, laenge, text = c.c_void_p, c.c_uint32, c.c_size_t, c.c_char_p
    for name, ergebnis, *felder in (
        ("t_neu", zeiger, zeiger, zeiger, zeiger),
        ("t_frei", None, zeiger),
        ("t_beginnen", None, zeiger, u32, c.c_bool, c.c_bool, c.c_bool, c.c_bool),
        ("t_schalten", None, zeiger, u32, c.c_bool),
        ("t_uebernehmen", None, zeiger, u32, c.c_bool),
        ("t_halten", None, zeiger, c.c_bool),
        ("t_ruht", c.c_bool, zeiger),
        ("t_drossel", zeiger),
        ("t_zu_oft", c.c_bool, zeiger, c.c_uint64),
        ("t_sender", c.c_int, zeiger, u32),
        ("t_fragen", c.c_int, zeiger, u32, c.c_uint8, text, laenge),
        ("t_suchen", c.c_int, zeiger, u32),
        ("t_faellig", laenge, zeiger, u32, zeiger),
        ("t_gesendet", c.c_int, zeiger, u32, c.c_int),
        ("t_empfangen", c.c_int, zeiger, u32, text, laenge, c.c_bool),
        ("t_takt", c.c_int, zeiger, u32),
        ("t_antwort", laenge, zeiger, zeiger),
        ("t_geraete", laenge, zeiger),
        ("t_geraet", c.c_int, zeiger, laenge),
        ("t_gestoert", c.c_uint, zeiger),
        ("t_offen", None, zeiger, c.c_int, u32, text),
        ("t_leitungen", None, zeiger, u32),
        ("t_merker", zeiger),
        ("t_ausgeben", None, zeiger, text),
        ("t_digest", c.c_int, zeiger, zeiger, *(text,) * 6),
        ("t_zu", None, zeiger, c.c_int),
        ("t_daten", None, zeiger, c.c_int, u32, text, laenge),
        ("t_ergebnis", None, zeiger, u32, c.c_int),
        ("t_hoert_sich_nicht", None, zeiger),
        ("t_unlesbar", None, zeiger, u32, c.c_int, laenge, c.c_bool),
        ("t_netz", zeiger, u32, c.c_bool),
        ("t_netz_frei", None, zeiger),
        ("t_netz_adresse", None, zeiger),
        ("t_netz_ohne", None, zeiger, u32),
        ("t_netz_getrennt", None, zeiger, u32, c.c_int),
        ("t_netz_angemeldet", None, zeiger),
        ("t_netz_gueltig", c.c_bool, text, text),
        ("t_netz_probieren", c.c_bool, zeiger, u32),
        ("t_netz_probe", c.c_int, zeiger),
        ("t_netz_probe_grund", c.c_int, zeiger),
        ("t_netz_warum", c.c_int, zeiger),
        ("t_netz_abbrueche", c.c_uint, zeiger),
        ("t_schwaerzung", zeiger),
        ("t_schwaerzen", None, zeiger, zeiger, laenge),
        ("t_dns", laenge, text, laenge, text, zeiger),
        ("t_improv", zeiger),
        ("t_improv_lesen", c.c_int, zeiger, c.c_uint8, zeiger),
        ("t_improv_pause", None, zeiger),
        ("t_improv_paket", laenge, zeiger, c.c_int, text, laenge),
        ("t_improv_ergebnis", laenge, zeiger, c.c_uint8, zeiger, laenge),
        ("t_board_erkennen", c.c_int, c.c_int, c.c_bool),
        ("t_board_moeglich", c.c_bool, c.c_int, c.c_int),
        ("t_board_suchen", c.c_int, text),
        ("t_board_sendet_wieder", c.c_bool, c.c_int, c.c_bool),
        ("t_board_name", text, c.c_int),
        ("t_leuchte", zeiger),
        ("t_leuchte_takt", c.c_bool, zeiger, u32, c.c_bool, c.c_bool, c.c_bool),
        ("t_freigeben", None, zeiger),
        ("t_netz_takt", c.c_int, zeiger, u32, c.c_bool),
        ("t_mitlesen", None, zeiger, u32, text, laenge),
        ("t_kodieren", laenge, text, laenge, zeiger, laenge),
        ("t_dekodieren", c.c_int, zeiger, laenge, zeiger, zeiger),
    ):
        if quelle != KERN and not hasattr(bib, name):
            continue
        funktion = getattr(bib, name)
        funktion.restype, funktion.argtypes = ergebnis, felder
    return bib


def crc(daten: bytes) -> bytes:
    """Prüfsumme des Rahmens, unabhängig vom Kern gerechnet."""
    wert = 0xFFFF
    for byte in daten:
        wert ^= byte << 8
        for _ in range(8):
            wert = (wert << 1 ^ (0x1021 if wert & 0x8000 else 0)) & 0xFFFF
    return (wert ^ 0xFFFF).to_bytes(2, "big")


def pulse(rahmen: bytes) -> list[int]:
    feld = (c.c_uint16 * 1100)()
    return feld[: kern().t_kodieren(rahmen, len(rahmen), feld, len(feld))]


def lesen(laengen: list[int]) -> tuple[int, bytes]:
    """Befund und Rahmen einer Pulsfolge; 0 heißt gut."""
    feld, aus, n = (c.c_uint16 * len(laengen))(*laengen), c.create_string_buffer(80), c.c_size_t()
    befund = kern().t_dekodieren(feld, len(laengen), aus, c.byref(n))
    return befund, aus.raw[: n.value]


@c.CFUNCTYPE(None, c.c_char_p, c.c_void_p)
def _md5(text: bytes, aus: int) -> None:
    c.memmove(aus, hashlib.md5(text).hexdigest().encode() + b"\0", 33)


class Digest:
    """Die Anmeldung der Webseite mit einem ausgegebenen Zufallswert."""

    def __init__(self, bereich: str, passwort: str) -> None:
        """Benutzer ist je Prüfung frei, Bereich und Passwort gehören der Bridge."""
        self.bereich, self.passwort = bereich.encode(), passwort.encode()
        self.merker = kern().t_merker()

    def ausgeben(self, zufall: str) -> None:
        kern().t_ausgeben(self.merker, zufall.encode())

    def pruefen(self, kopf: str, methode: str, uri: str, name: str) -> int:
        texte = (t.encode() for t in (kopf, methode, uri, name))
        return kern().t_digest(self.merker, _md5, *texte, self.bereich, self.passwort)


class Geraete:
    """Die Geräte am Bus auf Rahmenebene, mit dem Gedächtnis für Wiederholungen."""

    def __init__(self, bus: Bus) -> None:
        """Jedes Gerät der Prüfanlage bekommt einen eigenen Zustand für die Knotensuche."""
        self.bus = bus
        self.sucht: set[int] = set()
        self.neuron = {k["nodeId"]: bytes.fromhex(k["neuronId"]) for k in bus.daten["struktur"]}
        self.programm = {k["nodeId"]: bytes.fromhex(k["programId"]) for k in bus.daten["struktur"]}
        self.letzte: dict[tuple[int, int], tuple[int, int, bytes | None]] = {}
        self.rahmen: list[bytes] = []
        self.taub: set[int] = set()
        self.runde = 0

    def antworten(self, jetzt: int, rahmen: bytes) -> list[bytes]:
        """Die Rahmen, die heil auf dem Bus ankommen; gleichzeitige Antworten stören sich."""
        assert crc(rahmen[:-2]) == rahmen[-2:]
        self.rahmen.append(rahmen)
        form, kopf = rahmen[1], {0x11: 5, 0x19: 6, 0x1D: 11, 0x09: 6}[rahmen[1]]
        assert rahmen[2:4] == b"\x01\xff" and rahmen[kopf] == 0x54 and rahmen[kopf + 1] >> 4 == 0
        nummer, apdu = rahmen[kopf + 1] & 0xF, rahmen[kopf + 2 : -2]
        ziele = [
            k
            for k in self.neuron
            if k not in self.taub
            and (
                form == 0x11
                or (form in (0x09, 0x19) and rahmen[5] == 0x80 | k)
                or (form == 0x1D and rahmen[5:11] == self.neuron[k])
            )
        ]
        fertig = []
        for knoten in ziele:
            antwort = self._einmal(jetzt, knoten, form, nummer, apdu)
            if antwort is not None:
                # Einen bestätigten Dienst (0x09) beantwortet die Quittung, eine Anfrage die Antwort.
                kopfteil = bytes(
                    (
                        0,
                        form if form == 0x09 else 0x19,
                        1,
                        0x80 | knoten,
                        1,
                        0xFF,
                        0x54,
                        0x20 | nummer,
                    )
                )
                fertig.append(kopfteil + antwort + crc(kopfteil + antwort))
        if len(fertig) > 1:
            # Von gleichzeitigen Antworten kommt immer nur die des nächsten Geräts durch, manchmal keine.
            self.runde += 1
            fertig = fertig[:1] if self.runde % 3 else []
        return fertig

    def _einmal(self, jetzt: int, knoten: int, form: int, nummer: int, apdu: bytes) -> bytes | None:
        """Gleiche Nummer kurz nacheinander: Das Gerät wiederholt seine alte Antwort."""
        alt = self.letzte.get((knoten, form))
        if alt and alt[0] == nummer and jetzt - alt[1] < MERKZEIT_MS:
            return alt[2]
        antwort = self._antwort(knoten, apdu)
        self.letzte[knoten, form] = (nummer, jetzt, antwort)
        return antwort

    def _antwort(self, knoten: int, apdu: bytes) -> bytes | None:
        if apdu[0] == 0x62:
            (self.sucht.add if apdu[1] else self.sucht.discard)(knoten)
            return b"\x22"
        if apdu == b"\x61\x01":
            daten = self.neuron[knoten] + self.programm[knoten]
            return b"\x21" + daten if knoten in self.sucht else None
        return self.bus.antwort(knoten, apdu)


class Kern:
    """Ein Kern samt Bus, Uhr und Leitungen."""

    def __init__(
        self, geraete: Geraete, passwort: str = "", *, frei: bool = True, quelle: Path = KERN
    ) -> None:
        """`frei` überspringt das Mithören, der Sender ist dann bereit."""
        self.b, self.geraete, self.passwort = kern(quelle), geraete, passwort
        self.zeit = self.ueberlaeufe = 0
        self.gesagt: dict[int, list[str]] = {}
        self.getrennt: list[int] = []
        self.ausgang = GESENDET
        self.echo: bool | str = True  # oder „kaputt“
        self.erlaubt = [
            c.CFUNCTYPE(None, c.c_void_p, c.c_int, c.c_char_p)(self._schreiben),
            c.CFUNCTYPE(None, c.c_void_p, c.c_int)(
                lambda _, leitung: self.getrennt.append(leitung)
            ),
            c.CFUNCTYPE(None, c.c_void_p, c.c_void_p, c.c_void_p)(self._ausweis),
        ]
        self.drossel = self.b.t_drossel()
        self.p = self.b.t_neu(*(c.cast(f, c.c_void_p) for f in self.erlaubt))
        self.b.t_beginnen(self.p, 0, frei, frei, False, False)
        if frei:
            self.empfangen(fremder_rahmen())
            self.zeit = 60_000
            assert self.sender() == FREI

    def __del__(self) -> None:
        """Den Speicher des Kerns freigeben."""
        self.b.t_frei(self.drossel)
        self.b.t_frei(self.p)

    def _schreiben(self, _, leitung: int, zeile: bytes) -> None:
        assert zeile.endswith(b"\r\n")
        self.gesagt.setdefault(leitung, []).extend(zeile.decode("ascii").splitlines())

    def _ausweis(self, _, zufall: int, aus: int) -> None:
        ist = hmac.new(self.passwort.encode(), c.string_at(zufall, 16), hashlib.sha256).digest()
        c.memmove(aus, ist, 32)

    def sender(self) -> int:
        return self.b.t_sender(self.p, self.zeit)

    def empfangen(self, rahmen: bytes, *, eigen: bool = False) -> int:
        return self.b.t_empfangen(self.p, self.zeit, rahmen, len(rahmen), eigen)

    def fragen(self, knoten: int, apdu: bytes) -> int:
        return self.b.t_fragen(self.p, self.zeit, knoten, apdu, len(apdu))

    def suchen(self) -> int:
        return self.b.t_suchen(self.p, self.zeit)

    def antwort(self) -> bytes:
        aus = c.create_string_buffer(80)
        n = self.b.t_antwort(self.p, aus)
        return aus.raw[:n]

    def knoten(self) -> list[int]:
        return [self.b.t_geraet(self.p, i) for i in range(self.b.t_geraete(self.p))]

    def daten(self, leitung: int, text: str) -> None:
        roh = text.encode("ascii")
        self.b.t_daten(self.p, leitung, self.zeit, roh, len(roh))

    def schritt(self) -> int:
        """Zehn Millisekunden am Bus."""
        self.zeit += SCHRITT_MS
        aus = c.create_string_buffer(80)
        n = self.b.t_faellig(self.p, self.zeit, aus)
        if not n:
            return self.b.t_takt(self.p, self.zeit)
        befund, rahmen = lesen(pulse(aus.raw[:n]))
        assert (befund, rahmen) == (0, aus.raw[:n])
        assert not self.b.t_zu_oft(self.drossel, self.ueberlaeufe * 2**32 + self.zeit), (
            "mehr als zehn Rahmen je Sekunde"
        )
        if self.echo == "kaputt":
            self.b.t_unlesbar(self.p, self.zeit, 1, 0, True)
        elif self.echo:
            self.empfangen(rahmen, eigen=True)
        ergebnis = self.b.t_gesendet(self.p, self.zeit, self.ausgang)
        if ergebnis != KEINS or self.ausgang != GESENDET:
            return ergebnis
        for antwort in self.geraete.antworten(self.zeit, rahmen):
            befund, gelesen = lesen(pulse(antwort))
            assert befund == 0
            self.b.t_mitlesen(self.p, self.zeit, gelesen, len(gelesen))
            ergebnis = self.empfangen(gelesen) or ergebnis
        return ergebnis

    def warten(self, hoechstens_ms: int = 40_000) -> int:
        """Bis zum Ergebnis laufen; die Dauer steht danach in der Uhr."""
        for _ in range(hoechstens_ms // SCHRITT_MS):
            if ergebnis := self.schritt():
                return ergebnis
        return KEINS


def fremder_rahmen(quelle: int = 60) -> bytes:
    """Ein Rahmen, den ein Gerät von sich aus sendet."""
    kopf = bytes((0, 0x09, 1, 0x80 | quelle, 1, 0x80 | 15, 0x54, 0x80, 0x12, 0x34))
    return kopf + crc(kopf)


class KernBridge(Nachbildung):
    """Derselbe TCP-Server, aber Anmeldung, Zeilen und Bus kommen aus dem Kern der Firmware."""

    def __init__(self, bus: Bus, passwort: str, *, quelle: Path = KERN) -> None:
        """Vier Leitungen wie in der Firmware."""
        super().__init__(bus, passwort)
        self.kern = Kern(Geraete(bus), passwort, quelle=quelle)
        self._leitungen: dict[int, asyncio.StreamWriter] = {}

    async def _bedienen(self, leser: asyncio.StreamReader, schreiber: asyncio.StreamWriter) -> None:
        k = self.kern
        leitung = next(i for i in range(4) if i not in self._leitungen)
        self._leitungen[leitung] = schreiber
        self._offen.add(schreiber)
        k.b.t_offen(k.p, leitung, k.zeit, secrets.token_bytes(16))
        self._ausgeben()
        with contextlib.suppress(ConnectionError):
            while leitung in self._leitungen and (stueck := await leser.read(500)):
                k.b.t_daten(k.p, leitung, k.zeit, stueck, len(stueck))
                if ergebnis := k.warten():
                    k.b.t_ergebnis(k.p, k.zeit, ergebnis)
                self._ausgeben()
        if self._leitungen.pop(leitung, None):
            k.b.t_zu(k.p, leitung)
        self._offen.discard(schreiber)
        schreiber.close()

    def _ausgeben(self) -> None:
        for leitung, zeilen in self.kern.gesagt.items():
            if schreiber := self._leitungen.get(leitung):
                self._schreiben(schreiber, *zeilen)
        self.kern.gesagt.clear()
        for leitung in self.kern.getrennt:
            if schreiber := self._leitungen.pop(leitung, None):
                schreiber.close()
        self.kern.getrennt.clear()
