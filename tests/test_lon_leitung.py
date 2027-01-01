"""Der Bustreiber der Bridge am PC: wann er sendet, wann er schweigt und was er empfängt.

Uhr, Anschlüsse und RMT sind nachgebildet. Pegel und Zeiten am echten Bus prüft nur der Aufbau.
"""

from __future__ import annotations

import ctypes as c
import functools
import os
from pathlib import Path
import subprocess
import tempfile

import pytest

from .lon_kern import (
    GESENDET,
    KERN,
    LEITUNG_BELEGT,
    SENDEFEHLER,
    c_uebersetzer,
    crc,
    fremder_rahmen,
    lesen,
    pulse,
)

MAIN = KERN.parent.parent / "main"
RAHMEN = bytes.fromhex("011901FF01BC54010B020A")
RAHMEN += crc(RAHMEN)
MILLI = 1000
ANDERE_RATE = 3
# Je Puls rundet die nachgebildete Uhr auf ganze Mikrosekunden.
SPIEL = 200


@functools.cache
def _bibliothek() -> c.CDLL:
    """`leitung.c` übersetzen; die Köpfe der Hersteller sind leer."""
    ordner = Path(tempfile.mkdtemp(prefix="lonleitung"))
    for zeile in (MAIN / "leitung.c").read_text("utf-8").splitlines():
        name = zeile.removeprefix('#include "').rstrip('"')
        if zeile.startswith('#include "') and not name.startswith("leitung"):
            (ordner / name).parent.mkdir(parents=True, exist_ok=True)
            (ordner / name).touch()
    aus = ordner / ("leitung.dll" if os.name == "nt" else "leitung.so")
    befehl = [
        *c_uebersetzer(),
        "-std=gnu11",
        "-O1",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-shared",
        "-UNDEBUG",
    ]
    befehl += ["-Wno-unused-parameter", "-Wno-missing-field-initializers"]
    befehl += [] if os.name == "nt" else ["-fPIC"]
    befehl += [f"-I{ordner}", f"-I{KERN}", f"-I{MAIN}"]
    befehl += [str(Path(__file__).with_name("lon_leitung.c")), str(KERN / "lon_rahmen.c")]
    befehl += [str(KERN / "board.c")]
    befehl += [str(KERN / "lon_bus.c"), "-o", str(aus)]
    subprocess.run(befehl, check=True)
    bib = c.CDLL(str(aus))
    for name, ergebnis, *felder in (
        ("l_starten", None, c.c_int, c.c_void_p),
        ("l_belegt", None, c.c_int64),
        ("l_aussetzer", None, c.c_int64, c.c_int64),
        ("l_endet_nicht", None, c.c_bool),
        ("l_warten", None, c.c_int64),
        ("l_uhr_vor", None, c.c_int64),
        ("l_uhr", c.c_int64),
        ("l_sender_ein", c.c_bool),
        ("l_marke", c.c_bool),
        ("l_senden", c.c_int, c.c_char_p, c.c_size_t),
        ("l_gesendet", c.c_size_t, c.c_void_p, c.c_void_p),
        ("l_empfang", None, c.c_void_p, c.c_size_t, c.c_int),
        ("l_unlesbar", c.c_size_t, c.c_size_t, c.c_void_p),
    ):
        getattr(bib, name).restype, getattr(bib, name).argtypes = ergebnis, felder
    return bib


class Leitung:
    """Ein frisch gestarteter Treiber."""

    def __init__(self, board: int) -> None:
        """`gemeldet` sammelt Befund, eigen und Rahmen."""
        self.b = _bibliothek()
        self.gemeldet: list[tuple[int, int, bytes]] = []
        self._ruf = c.CFUNCTYPE(None, c.c_int, c.c_int, c.c_int, c.c_void_p)(
            lambda befund, eigen, n, r: self.gemeldet.append((befund, eigen, c.string_at(r, n)))
        )
        self.b.l_starten(board, c.cast(self._ruf, c.c_void_p))

    def senden(self, rahmen: bytes = RAHMEN) -> int:
        ergebnis = self.b.l_senden(rahmen, len(rahmen))
        assert not self.b.l_sender_ein(), "Nach dem Senden ist der Sender immer aus"
        return ergebnis

    def gesendet(self) -> tuple[list[int], list[int]]:
        laengen, pegel = (c.c_uint16 * 1300)(), (c.c_uint8 * 1300)()
        n = self.b.l_gesendet(laengen, pegel)
        return laengen[:n], list(pegel[:n])

    def empfangen(self, laengen: list[int], *, anfang: int = 1) -> None:
        feld = (c.c_uint16 * len(laengen))(*laengen)
        self.b.l_empfang(feld, len(laengen), anfang)


UNBEKANNT, DEVKIT, CORE2 = range(3)


@pytest.fixture(params=[DEVKIT, CORE2], ids=["devkit", "core2"])
def leitung(request) -> Leitung:
    return Leitung(request.param)


def _am_bus(rahmen: bytes) -> list[int]:
    """Pulse, wie sie der Empfänger liefert: Die letzte Länge geht in der Ruhe unter."""
    return [*pulse(rahmen)[:-1], 0]


def test_nach_dem_start_ist_der_sender_aus(leitung):
    assert not leitung.b.l_sender_ein()
    assert leitung.b.l_einschaltungen() == 0


@pytest.mark.parametrize("n", range(8, 25))
def test_gesendet_wird_der_rahmen_mit_wechselndem_pegel(leitung, n):
    nutz = bytes(range(n))
    assert leitung.senden(nutz + crc(nutz)) == GESENDET
    laengen, pegel = leitung.gesendet()
    assert 0 not in laengen, "Eine Länge 0 beendete das Senden vorzeitig"
    assert pegel == [1, 0] * (len(pegel) // 2)
    # Der geteilte letzte Puls fügt höchstens eine Flanke nach dem letzten Bit an.
    assert lesen([*laengen, 900]) == (0, nutz + crc(nutz)) or lesen(laengen) == (
        0,
        nutz + crc(nutz),
    )
    assert leitung.b.l_einschaltungen() == 1
    assert not leitung.b.l_marke()


def test_am_belegten_bus_schaltet_der_sender_nie_ein(leitung):
    leitung.b.l_belegt(10_000 * MILLI)
    beginn = leitung.b.l_uhr()
    assert leitung.senden() == LEITUNG_BELEGT
    assert leitung.b.l_einschaltungen() == 0
    assert 200 * MILLI <= leitung.b.l_uhr() - beginn < 201 * MILLI


@pytest.mark.parametrize("pegel", [0, 1])
@pytest.mark.parametrize("zufall", [0, 15])
def test_gesendet_wird_erst_nach_der_ruhe(leitung, pegel, zufall):
    """Der Ruhepegel ist bei vertauschten Adern umgekehrt und spielt keine Rolle."""
    leitung.b.l_ruhepegel(pegel)
    leitung.b.l_zufall(zufall)
    leitung.b.l_belegt(50 * MILLI)
    beginn = leitung.b.l_uhr()
    assert leitung.senden() == GESENDET
    dauer = sum(leitung.gesendet()[0]) // 10
    gewartet = leitung.b.l_uhr() - beginn - dauer
    ruhe = 50 * MILLI + 3000 + zufall * 400
    assert abs(gewartet - ruhe) < SPIEL


def test_ein_aussetzer_der_aufgabe_gilt_als_belegt(leitung):
    """Wer selbst stillstand, weiß nicht, ob inzwischen ein Gerät sendet."""
    leitung.b.l_aussetzer(2000, 5000)
    beginn = leitung.b.l_uhr()
    assert leitung.senden() == GESENDET
    dauer = sum(leitung.gesendet()[0]) // 10
    assert leitung.b.l_uhr() - beginn - dauer > 2000 + 5000 + 3000 - SPIEL


def test_kein_einschalten_ohne_frischen_blick_auf_die_leitung(leitung):
    """Ein Aussetzer genau zwischen der freien Leitung und dem Einschalten."""
    ergebnisse = set()
    for nach in range(2980, 3030):
        leitung.b.l_warten(1_000_000)
        leitung.b.l_aussetzer(nach, 5000)
        ergebnisse.add(leitung.senden())
        assert leitung.b.l_blind() <= 100
        assert not leitung.b.l_marke()
    assert ergebnisse == {GESENDET, LEITUNG_BELEGT}


def test_ein_senden_ohne_ende_schaltet_ab_und_bleibt_vermerkt(leitung):
    leitung.b.l_endet_nicht(True)
    assert leitung.senden() == SENDEFEHLER
    assert leitung.b.l_marke(), "Die Marke bleibt, bis die Sperre gespeichert ist"


def test_der_elfte_rahmen_einer_sekunde_bleibt_aus(leitung):
    kurz = fremder_rahmen()
    assert [leitung.senden(kurz) for _ in range(10)] == [GESENDET] * 10
    assert leitung.senden(kurz) == SENDEFEHLER
    assert leitung.b.l_einschaltungen() == 10


def test_auch_nach_49_tagen_bremst_die_sendegrenze(leitung):
    """Eine Uhr mit 32 Bit liefe hier über und hielte zehn alte Rahmen für frische oder umgekehrt."""
    kurz = fremder_rahmen()
    for umlauf in (1, 2):
        leitung.b.l_uhr_vor((umlauf * 2**32 - 50) * MILLI)
        assert [leitung.senden(kurz) for _ in range(10)] == [GESENDET] * 10
        assert leitung.b.l_uhr() > umlauf * 2**32 * MILLI
        assert leitung.senden(kurz) == SENDEFEHLER
        leitung.b.l_warten(2**32 * MILLI // 2)
        assert leitung.senden(kurz) == GESENDET


@pytest.mark.parametrize("anfang", [0, 1], ids=["richtig", "vertauscht"])
def test_vertauschte_adern_stoeren_das_lesen_nicht(leitung, anfang):
    leitung.empfangen(_am_bus(RAHMEN), anfang=anfang)
    leitung.b.l_verarbeiten()
    assert leitung.gemeldet == [(0, 0, RAHMEN)]


def test_ein_stoss_von_rahmen_verliert_nur_die_juengsten(leitung):
    """Drei Empfänge warten, der vierte Puffer nimmt auf; der Rest geht verloren, ohne zu verfälschen."""
    rahmen = [fremder_rahmen(quelle) for quelle in range(1, 8)]
    for r in rahmen:
        leitung.empfangen(_am_bus(r))
    leitung.b.l_verarbeiten()
    assert leitung.gemeldet == [(0, 0, r) for r in rahmen[:3]]
    leitung.empfangen(_am_bus(RAHMEN))
    leitung.b.l_verarbeiten()
    assert leitung.gemeldet[3:] == [(0, 0, RAHMEN)]


def test_einzelne_flanken_sind_kein_empfang(leitung):
    leitung.empfangen([200, 30, 200, 0])
    leitung.b.l_verarbeiten()
    assert leitung.gemeldet == []


def test_unlesbares_und_78_kbit_stehen_im_mitschnitt(leitung):
    leitung.empfangen([p // 2 for p in _am_bus(RAHMEN)])
    leitung.empfangen([300, 90] * 40 + [0])
    leitung.b.l_verarbeiten()
    assert leitung.gemeldet[0] == (ANDERE_RATE, 0, RAHMEN)
    assert leitung.gemeldet[1][0] == 1
    feld = (c.c_uint16 * 900)()
    assert feld[: leitung.b.l_unlesbar(0, feld)] == [300, 90] * 40


def test_ein_ueberlanger_empfang_sprengt_keinen_puffer(leitung):
    """Dauerstörung: Der Speicher des Empfängers ist voll, kein Ende in Sicht."""
    for _ in range(20):
        leitung.empfangen([20, 30] * 448)
        leitung.b.l_verarbeiten()
    assert {befund for befund, *_ in leitung.gemeldet} == {1}
    feld = (c.c_uint16 * 900)()
    assert leitung.b.l_unlesbar(3, feld) == 896


def test_ohne_board_bleibt_jeder_anschluss_unberuehrt():
    """Was an einem Anschluss hängt, ist dann unbekannt; ein falscher Pegel hielte den Bus fest."""
    leitung = Leitung(UNBEKANNT)
    assert leitung.b.l_senden(RAHMEN, len(RAHMEN)) == SENDEFEHLER
    assert leitung.b.l_unlesbar(0, (c.c_uint16 * 900)()) == 0, "Die Diagnose geht auch ohne Board"
    assert leitung.b.l_beruehrt() == 0


@pytest.mark.parametrize(
    ("board", "schalter", "aus", "pullup"), [(DEVKIT, 26, 0, 0), (CORE2, 14, 1, 13)]
)
def test_nach_dem_start_ist_der_sender_des_boards_aus(board, schalter, aus, pullup):
    b = Leitung(board).b
    assert (b.l_schalter(), b.l_pegel(), b.l_pullup()) == (schalter, aus, pullup)
