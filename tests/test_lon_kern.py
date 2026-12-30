"""Der Kern der Bridge-Firmware: Kodierung, Ablauf am Bus und Zeilenprotokoll."""

from __future__ import annotations

import ctypes as c
import hashlib
import hmac
import itertools
import random

import pytest

from .lon_kern import (
    ANTWORT,
    AUS,
    BELEGT,
    BESETZT,
    FREI,
    GESENDET,
    GESPERRT,
    HOERT,
    KEINS,
    LEITUNG_BELEGT,
    MERKZEIT_MS,
    SENDEFEHLER,
    STILL,
    STOERUNG,
    SUCHE_FERTIG,
    ZEIT_UM,
    Digest,
    Geraete,
    Kern,
    crc,
    fremder_rahmen,
    lesen,
    pulse,
)
from .lon_nachbildung import Bus, pruefanlage

# Rahmen mit bekannter Prüfsumme.
RAHMEN = [
    bytes.fromhex(r)
    for r in (
        "001901BC01DA54220B010AC89448",
        "0109018101010054020E0006210402C60040",
    )
]
RAHMEN[1] += crc(RAHMEN[1])
KESSEL, MODUL = 60, 15
ANDERE_RATE = 3
LEISTUNG = bytes.fromhex("0B020A")
PASSWORT = "prüfwort"
ZUFALL = bytes(range(16))


@pytest.fixture
def geraete() -> Geraete:
    return Geraete(Bus(pruefanlage("biowin-1403")))


@pytest.fixture
def k(geraete) -> Kern:
    return Kern(geraete, PASSWORT)


# --- Kodierung ---------------------------------------------------------------------------------


@pytest.mark.parametrize("rahmen", RAHMEN, ids=["antwort", "anfrage"])
def test_ein_rahmen_kommt_unveraendert_zurueck(rahmen):
    assert lesen(pulse(rahmen)) == (0, rahmen)


def test_die_pulse_folgen_der_norm():
    """Zwanzig Einsen, ein Nullbit, dann der Rahmen; jede Flanke liegt auf einem halben Bit."""
    laengen = pulse(RAHMEN[0])
    assert laengen[:20] == [256] * 20
    assert laengen[20:22] == [128, 128]
    bits = 20 + 1 + len(RAHMEN[0]) * 8
    # Am Ende steht der Pegel mindestens zweieinhalb Bit.
    assert sum(laengen) == bits * 256 + 6 * 128
    assert laengen[-1] >= 5 * 128


@pytest.mark.parametrize("ende", [0, 1])
def test_das_letzte_bit_ohne_schlussflanke(ende):
    """Ein Empfänger sieht nur noch Ruhe; ob Null oder Eins, sagt die Flanke in der Bitmitte."""
    nutz = next(
        n for n in (RAHMEN[0][:-3] + bytes((i,)) for i in range(256)) if crc(n)[1] & 1 == ende
    )
    laengen = pulse(nutz + crc(nutz))
    assert lesen([*laengen[:-1], 0]) == (0, nutz + crc(nutz))


@pytest.mark.parametrize("rahmen", RAHMEN, ids=["antwort", "anfrage"])
def test_ein_ende_mit_schlussflanke(rahmen):
    """Wer das letzte Bit ganz sendet und danach noch einmal umschaltet, wird ebenso gelesen."""
    laengen = pulse(rahmen)
    laengen[-1] -= 6 * 128
    assert lesen([*laengen, 900]) == (0, rahmen)


def test_verschobene_flanken():
    """Jede Flanke liegt bis zu drei Mikrosekunden daneben."""
    zufall = random.Random(11)
    for _ in range(300):
        flanken = [0]
        for p in pulse(RAHMEN[0]):
            flanken.append(flanken[-1] + p)
        flanken = [f + zufall.randint(-30, 30) for f in flanken]
        assert lesen([b - a for a, b in itertools.pairwise(flanken)]) == (0, RAHMEN[0])


def test_die_doppelte_bitrate_wird_erkannt():
    assert lesen([p // 2 for p in pulse(RAHMEN[0])])[0] == ANDERE_RATE
    assert lesen([128] * 100 + [0])[0] != ANDERE_RATE
    assert lesen([64] * 6 + [0])[0] != ANDERE_RATE


def test_schwankende_pulse_werden_gelesen():
    zufall = random.Random(7)
    for _ in range(200):
        n = zufall.randbytes(zufall.randint(8, 50))
        rahmen = n + crc(n)
        # Der Baustein verlängert den einen Pegel und verkürzt den anderen.
        schief = zufall.randint(-20, 20)
        laengen = [
            int(p * zufall.uniform(0.97, 1.03)) + (schief if i % 2 else -schief)
            for i, p in enumerate(pulse(rahmen))
        ]
        assert lesen(laengen) == (0, rahmen)


@pytest.mark.parametrize("versatz", range(1, 14))
def test_spaeter_einstieg_im_vorlauf(versatz):
    assert lesen(pulse(RAHMEN[0])[versatz:]) == (0, RAHMEN[0])
    assert lesen([128, *pulse(RAHMEN[0])[versatz:]]) == (0, RAHMEN[0])


def test_eine_stoerung_wird_nie_zu_einem_anderen_rahmen():
    zufall = random.Random(3)
    laengen = pulse(RAHMEN[0])
    for _ in range(3000):
        kaputt = list(laengen)
        for _ in range(zufall.randint(1, 3)):
            kaputt[zufall.randrange(21, len(kaputt))] = zufall.choice((30, 128, 256, 400, 0))
        befund, rahmen = lesen(kaputt)
        assert befund != 0 or rahmen == RAHMEN[0]


def test_zufall_und_ueberlaenge_brechen_nichts():
    zufall = random.Random(5)
    for _ in range(2000):
        lesen([zufall.choice((0, 5, 128, 256, 300, 65535)) for _ in range(zufall.randint(1, 900))])
    assert lesen([256] * 20 + [128, 128] + [256] * 700 + [0])[0] != 0
    assert lesen([0])[0] != 0


# --- Sendeerlaubnis ----------------------------------------------------------------------------


def test_ab_werk_sendet_die_bridge_nicht(geraete):
    k = Kern(geraete, frei=False)
    k.empfangen(fremder_rahmen())
    k.zeit = 3_600_000
    assert k.sender() == AUS
    assert k.fragen(KESSEL, LEISTUNG) == GESPERRT
    assert k.suchen() == GESPERRT


def test_vor_dem_ersten_senden_hoert_sie_zehn_minuten(geraete):
    k = Kern(geraete, frei=False)
    k.b.t_schalten(k.p, 0, True)
    k.empfangen(fremder_rahmen())
    k.zeit = 599_000
    assert k.sender() == HOERT
    k.zeit = 600_000
    assert k.sender() == FREI


def test_nach_einem_neustart_reicht_eine_minute(geraete):
    k = Kern(geraete, frei=False)
    k.b.t_beginnen(k.p, 0, True, True, False, False)
    k.empfangen(fremder_rahmen())
    k.zeit = 59_000
    assert k.sender() == HOERT
    k.zeit = 60_000
    assert k.sender() == FREI


def test_ohne_gelesenen_rahmen_bleibt_der_sender_aus(geraete):
    """Falsch angeschlossen oder falsche Bitrate: Die Bridge versteht nichts und stört nicht."""
    k = Kern(geraete, frei=False)
    k.b.t_schalten(k.p, 0, True)
    for minute in (11, 60, 70_000, 71_583, 80_000):
        k.zeit = minute * 60_000 % 2**32
        assert k.sender() == STILL
    k.empfangen(fremder_rahmen())
    assert k.sender() == FREI


def test_eine_belegte_nummer_sperrt_bis_zum_wiedereinschalten(k):
    assert k.fragen(KESSEL, LEISTUNG) == KEINS
    k.zeit += 200
    assert k.empfangen(fremder_rahmen(127)) == GESPERRT
    assert k.sender() == BELEGT
    k.b.t_beginnen(k.p, k.zeit, False, True, True, False)
    assert k.sender() == BELEGT
    k.b.t_schalten(k.p, k.zeit, True)
    k.empfangen(fremder_rahmen())
    k.zeit += 60_000
    # Nach einer Sperre gilt wieder die lange Wartezeit.
    assert k.sender() == HOERT


def test_nach_einem_absturz_beim_senden_hilft_wiedereinschalten(k):
    """Beim Start stehen Schalter und Störung zugleich im Speicher."""
    k.b.t_beginnen(k.p, k.zeit, True, True, False, True)
    assert k.sender() == STOERUNG
    k.b.t_schalten(k.p, k.zeit, True)
    assert k.sender() == HOERT
    k.empfangen(fremder_rahmen())
    k.zeit += 600_000
    assert k.sender() == FREI


def test_hoechstens_zehn_rahmen_je_sekunde(k):
    drossel = k.b.t_drossel()
    beginn = 2**32 - 500
    zeiten = [(beginn + i * 50) % 2**32 for i in range(10)]
    assert not any(k.b.t_zu_oft(drossel, zeit) for zeit in zeiten)
    assert k.b.t_zu_oft(drossel, (beginn + 999) % 2**32)
    assert not k.b.t_zu_oft(drossel, (beginn + 2000) % 2**32)
    k.b.t_frei(drossel)


def test_ein_haengendes_senden_sperrt(k):
    k.ausgang = SENDEFEHLER
    k.fragen(KESSEL, LEISTUNG)
    assert k.warten() == GESPERRT
    assert k.sender() == STOERUNG
    assert k.fragen(KESSEL, LEISTUNG) == GESPERRT


def test_das_eigene_echo_ist_kein_fremdes_geraet(k):
    k.geraete.taub = {KESSEL}
    k.fragen(KESSEL, LEISTUNG)
    while not k.geraete.rahmen:
        k.schritt()
    # Auch wenn die Rückmeldung des Sendens schon da war.
    k.zeit += 5
    assert k.empfangen(k.geraete.rahmen[0]) == KEINS
    assert k.sender() == FREI
    # Dasselbe eine Sekunde später kommt von einem anderen Gerät.
    k.zeit += 500
    k.empfangen(k.geraete.rahmen[0])
    assert k.sender() == BELEGT


def test_ohne_echo_sperrt_nach_dem_dritten_mal(k):
    """Der Baustein sendet nicht: Das sieht sonst aus wie ein Gerät, das nicht antwortet."""
    k.echo = False
    ergebnisse = []
    for _ in range(2):
        k.fragen(KESSEL, LEISTUNG)
        k.geraete.taub = {KESSEL}
        ergebnisse.append(k.warten())
    assert ergebnisse == [ZEIT_UM, GESPERRT]
    assert k.sender() == STOERUNG


def test_ein_baustein_ohne_mithoeren_braucht_kein_echo(k):
    k.b.t_hoert_sich_nicht(k.p)
    k.echo = False
    k.geraete.taub = {KESSEL}
    for _ in range(4):
        k.fragen(KESSEL, LEISTUNG)
        assert k.warten() == ZEIT_UM
    assert k.sender() == FREI


def test_ein_unlesbares_echo_ist_auch_eines(k):
    k.echo = False
    k.geraete.taub = {KESSEL}
    for _ in range(4):
        k.fragen(KESSEL, LEISTUNG)
        while not (ergebnis := k.schritt()):
            k.b.t_unlesbar(k.p, 1, True)
        assert ergebnis == ZEIT_UM
    assert k.sender() == FREI


def test_ein_veraendertes_echo_zaehlt_als_stoerung(k):
    k.fragen(KESSEL, LEISTUNG)
    vorher = k.b.t_gestoert(k.p)
    k.empfangen(fremder_rahmen(), eigen=True)
    assert k.b.t_gestoert(k.p) == vorher + 1
    assert k.sender() == FREI


def test_ausschalten_beendet_die_laufende_anfrage(k):
    k.geraete.taub = {KESSEL}
    k.fragen(KESSEL, LEISTUNG)
    k.schritt()
    k.b.t_schalten(k.p, k.zeit, False)
    assert k.warten(100) == GESPERRT


# --- Anfragen ----------------------------------------------------------------------------------


def test_eine_anfrage_und_ihre_antwort(k):
    assert k.fragen(KESSEL, LEISTUNG) == KEINS
    assert k.warten() == ANTWORT
    assert k.antwort()[:3] == bytes.fromhex("0B010A")
    rahmen = k.geraete.rahmen[0]
    assert rahmen[:7] == bytes((1, 0x19, 1, 0xFF, 1, 0x80 | KESSEL, 0x54))


@pytest.mark.parametrize(
    "apdu",
    ["", "0B", "0B02", "0B030A", "0B020A00", "0B010A", "0E00062104", "0E000621050000000000",
     "0E00062304C6004000", "0E0006200400000000", "0E00072104C6004000", "6201", "6101", "6200",
     "7000", "6301", "500000", "0E000621040200000000"],
)  # fmt: skip
def test_nur_leseanfragen_gehen_hinaus(k, apdu):
    assert k.fragen(KESSEL, bytes.fromhex(apdu)) == GESPERRT
    k.warten(3000)
    assert k.geraete.rahmen == []


@pytest.mark.parametrize("knoten", [0, 127, 200])
def test_unzulaessige_knoten(k, knoten):
    assert k.fragen(knoten, LEISTUNG) == GESPERRT


def test_ohne_antwort_zwei_versuche_mit_derselben_nummer(k):
    k.geraete.taub = {KESSEL}
    beginn = k.zeit
    k.fragen(KESSEL, LEISTUNG)
    assert k.warten() == ZEIT_UM
    assert len(k.geraete.rahmen) == 2
    assert k.geraete.rahmen[0] == k.geraete.rahmen[1]
    assert 2000 <= k.zeit - beginn <= 2600


def test_kein_geraet_bekommt_eine_nummer_zweimal_hintereinander(k):
    """Sonst hält es die neue Frage für eine Wiederholung und schickt die alte Antwort."""
    nummern = [bytes((0x0B, 2, n)) for n in (10, 11)]
    for runde in range(40):
        assert k.fragen(KESSEL, nummern[runde % 2]) == KEINS
        assert k.warten() == ANTWORT
        assert k.antwort()[2] == nummern[runde % 2][2]
        # 14 Anfragen an ein anderes Gerät: Ein gemeinsamer Zähler stünde wieder auf derselben Nummer.
        for lauf in range(14):
            k.fragen(MODUL, bytes((0x0E, lauf, 6, 0x20, 2, 0, 0)))
            assert k.warten() == ANTWORT
    zuletzt: dict[int, tuple[int, int]] = {}
    for i, r in enumerate(k.geraete.rahmen):
        assert r[7] or i == 0
        assert zuletzt.get(r[5], (None,))[0] != r[7]
        zuletzt[r[5]] = (r[7], i)
    assert MERKZEIT_MS > 15 * 260


def test_zwischen_zwei_rahmen_liegt_der_abstand(k):
    zeiten = []
    for _ in range(5):
        k.fragen(KESSEL, LEISTUNG)
        assert k.warten() == ANTWORT
        zeiten.append(k.zeit)
    assert min(b - a for a, b in itertools.pairwise(zeiten)) >= 250


def test_eine_anfrage_zur_zeit(k):
    k.fragen(KESSEL, LEISTUNG)
    assert k.fragen(MODUL, LEISTUNG) == BESETZT
    assert k.suchen() == BESETZT


def test_belegte_leitung(k):
    k.ausgang = LEITUNG_BELEGT
    k.fragen(KESSEL, LEISTUNG)
    assert k.warten() == BESETZT
    k.ausgang = GESENDET
    k.fragen(KESSEL, LEISTUNG)
    assert k.warten() == ANTWORT


@pytest.mark.parametrize(
    "aendern",
    [{3: 0x80 | 61}, {5: 0x80 | 126}, {6: 0x55}, {7: 0x2F}, {8: 0x0C}, {10: 0x0B}, {9: 0x05}],
    ids=["quelle", "ziel", "domain", "nummer", "dienst", "wert", "art"],
)
def test_fremde_antworten_zaehlen_nicht(k, aendern):
    k.geraete.taub = {KESSEL}
    k.fragen(KESSEL, LEISTUNG)
    while not k.geraete.rahmen:
        k.schritt()
    gut = bytearray((0, 0x19, 1, 0x80 | KESSEL, 1, 0xFF, 0x54, 0x20, 0x0B, 1, 10, 0xC8))
    falsch = bytearray(gut)
    for stelle, wert in aendern.items():
        falsch[stelle] = wert
    assert k.empfangen(bytes(falsch) + crc(falsch)) == KEINS
    assert k.empfangen(bytes(gut) + crc(gut)) == ANTWORT


# --- Knotensuche -------------------------------------------------------------------------------


def test_die_suche_findet_alle_trotz_gleichzeitiger_antworten(k):
    beginn = k.zeit
    assert k.suchen() == KEINS
    assert k.warten() == SUCHE_FERTIG
    assert sorted(k.knoten()) == sorted(k.geraete.neuron)
    assert k.zeit - beginn < 26_000
    # Kein Gerät bleibt im Suchzustand zurück, auch keines, dessen Antwort nie ankam.
    assert k.geraete.sucht == set()
    assert k.geraete.rahmen[-1][1] == 0x11
    assert k.geraete.rahmen[-1][7:9] == b"\x62\x00"


def test_die_suche_an_leerem_bus_endet(k):
    k.geraete.taub = set(k.geraete.neuron)
    k.suchen()
    assert k.warten() == SUCHE_FERTIG
    assert k.knoten() == []


def test_stumme_geraete_verlaengern_die_suche_nicht_ueber_die_frist(k, monkeypatch):
    """HeatNexus wartet 30 Sekunden; auch wenn kein Gerät bestätigt, ist die Suche vorher fertig."""
    echt = k.geraete._antwort
    monkeypatch.setattr(
        k.geraete, "_antwort", lambda knoten, apdu: None if apdu[0] == 0x62 else echt(knoten, apdu)
    )
    k.geraete.sucht = set(k.geraete.neuron)
    beginn = k.zeit
    k.suchen()
    assert k.warten() == SUCHE_FERTIG
    assert k.zeit - beginn < 28_000
    assert k.geraete.rahmen[-1][7:9] == b"\x62\x00"


def test_ein_rundruf_kuendigt_viele_antworten_an(k):
    k.suchen()
    k.warten()
    assert {(r[1] == 0x11, r[0]) for r in k.geraete.rahmen} == {(True, 15), (False, 1)}


def _mitten_in_der_suche(k):
    assert k.suchen() == KEINS
    while not k.geraete.sucht:
        k.schritt()


def test_ausschalten_holt_die_geraete_erst_aus_dem_suchzustand(k):
    _mitten_in_der_suche(k)
    k.b.t_schalten(k.p, k.zeit, False)
    assert k.warten(2000) == GESPERRT
    assert k.geraete.sucht == set()
    assert k.sender() == AUS


def test_vor_einem_neustart_endet_die_suche_und_nichts_beginnt_neu(k):
    _mitten_in_der_suche(k)
    k.b.t_halten(k.p, True)
    assert not k.b.t_ruht(k.p)
    assert k.warten(2000) == BESETZT
    assert k.b.t_ruht(k.p)
    assert k.geraete.sucht == set()
    assert k.fragen(KESSEL, LEISTUNG) == k.suchen() == BESETZT
    k.b.t_halten(k.p, False)
    assert k.fragen(KESSEL, LEISTUNG) == KEINS


def test_das_ende_der_suche_wird_bei_belegter_leitung_wiederholt(k):
    _mitten_in_der_suche(k)
    k.b.t_halten(k.p, True)
    k.ausgang = LEITUNG_BELEGT
    while k.b.t_faellig(k.p, k.zeit, c.create_string_buffer(80)) == 0:
        k.zeit += 10
    assert k.b.t_gesendet(k.p, k.zeit, LEITUNG_BELEGT) == KEINS
    k.ausgang = GESENDET
    assert k.warten(2000) == BESETZT
    assert k.geraete.sucht == set()


def test_nach_der_suche_geht_die_naechste_anfrage(k):
    k.suchen()
    k.warten()
    k.fragen(KESSEL, LEISTUNG)
    assert k.warten() == ANTWORT


# --- Zeilenprotokoll ---------------------------------------------------------------------------


def _anmelden(k: Kern, leitung: int = 0, passwort: str = PASSWORT) -> str:
    k.b.t_offen(k.p, leitung, k.zeit, ZUFALL)
    assert k.gesagt[leitung][-1] == f"HNLON 1 0.1.0 {ZUFALL.hex().upper()}"
    ausweis = hmac.new(passwort.encode(), ZUFALL, hashlib.sha256).hexdigest()
    k.daten(leitung, f"AUTH {ausweis}\r\n")
    return k.gesagt[leitung][-1]


@pytest.mark.parametrize("zeile", ["SCAN", "Q 1 60 0B020A", "STAT", "LISTEN 1", "GET / HTTP/1.1"])
def test_ohne_anmeldung_geht_nichts(k, zeile):
    k.b.t_offen(k.p, 0, k.zeit, ZUFALL)
    k.daten(0, f"{zeile}\n")
    assert k.gesagt[0][-1] == "ERR AUTH"
    assert k.getrennt == [0]
    k.warten(3000)
    assert k.geraete.rahmen == []


def test_falsche_passwoerter_sperren_das_richtige_nicht_aus(k):
    for _ in range(20):
        assert _anmelden(k, passwort="falsch") == "ERR AUTH"
    assert _anmelden(k) == "OK"


@pytest.mark.parametrize("text", ["", "00", "zz" * 32, "00" * 33, "00" * 32])
def test_ungueltige_anmeldung(k, text):
    k.b.t_offen(k.p, 0, k.zeit, ZUFALL)
    k.daten(0, f"AUTH {text}\n")
    assert k.gesagt[0][-1] == "ERR AUTH"


def test_ohne_anmeldung_endet_die_leitung_nach_zehn_sekunden(k):
    _anmelden(k, 0)
    k.b.t_offen(k.p, 1, k.zeit, ZUFALL)
    k.b.t_leitungen(k.p, k.zeit + 9_000)
    assert k.getrennt == []
    k.b.t_leitungen(k.p, k.zeit + 10_000)
    assert k.getrennt == [1]


def test_stumme_leitungen_belegen_nie_alle_plaetze(k):
    _anmelden(k, 0)
    for leitung in (2, 1, 3):
        k.zeit += 100
        k.b.t_offen(k.p, leitung, k.zeit, ZUFALL)
    assert k.getrennt == [2], "Die älteste ohne Anmeldung macht Platz"


def test_eine_neue_anmeldung_loest_die_alte_ab(k):
    assert _anmelden(k, 0) == "OK"
    assert _anmelden(k, 1) == "OK"
    assert k.getrennt == [0]


def test_fragen_ueber_die_leitung(k):
    _anmelden(k)
    k.daten(0, "LISTEN 1\nQ 7 60 0B02")
    k.daten(0, "0A\r\n")
    k.b.t_ergebnis(k.p, k.zeit, k.warten())
    assert k.gesagt[0][-3] == "OK"
    assert k.gesagt[0][-2].startswith("F ")
    assert k.gesagt[0][-1].startswith("A 7 0B010A")


@pytest.mark.parametrize(
    ("zeile", "antwort"),
    [
        ("Q 7 60 0B030A", "E 7 DENIED"),
        ("Q 7 127 0B020A", "E 7 DENIED"),
        ("Q 7 -1 0B020A", "E 7 DENIED"),
        ("Q 7 60", "E 7 DENIED"),
        ("Q 7", "E 7 DENIED"),
        ("Q", "ERR DENIED"),
        ("Q x 60 0B020A", "ERR DENIED"),
        ("Q 123456789012 60 0B020A", "ERR DENIED"),
        ("WRITE 1", "ERR DENIED"),
        ("", "ERR DENIED"),
        ("PING", "OK"),
    ],
)
def test_zeilen_und_absagen(k, zeile, antwort):
    _anmelden(k)
    k.daten(0, f"{zeile}\n")
    assert k.gesagt[0][-1] == antwort


def test_eine_endlose_zeile_trennt(k):
    _anmelden(k)
    k.daten(0, "Q" * 5000)
    assert k.getrennt == [0]


def test_die_antwort_eines_getrennten_geht_an_niemanden(k):
    _anmelden(k, 0)
    k.daten(0, "Q 7 60 0B020A\n")
    k.b.t_zu(k.p, 0)
    _anmelden(k, 1)
    vorher, alte = len(k.gesagt[1]), len(k.gesagt[0])
    k.daten(1, "Q 1 60 0B020A\n")
    k.b.t_ergebnis(k.p, k.zeit, k.warten())
    assert k.gesagt[1][vorher:] == ["E 1 BUSY"]
    assert len(k.gesagt[0]) == alte


@pytest.mark.parametrize(
    ("stand", "zeit", "wort", "name"),
    [
        ((False, False, False, False), 0, "TXOFF", "off"),
        ((True, False, False, False), 0, "WAIT", "listening"),
        ((True, False, False, False), 600_000, "SILENT", "silent"),
        ((False, True, True, False), 0, "TAKEN", "taken"),
        ((False, True, False, True), 0, "FAULT", "fault"),
    ],
)
def test_die_bridge_nennt_warum_sie_nicht_sendet(k, stand, zeit, wort, name):
    k.b.t_beginnen(k.p, 0, *stand)
    k.zeit = zeit
    _anmelden(k)
    k.daten(0, "SCAN\nQ 1 60 0B020A\nSTAT\n")
    assert k.gesagt[0][-3:-1] == [f"ERR {wort}", f"E 1 {wort}"]
    assert k.gesagt[0][-1].startswith(f"S sender={name} ")


def test_eine_sperre_waehrend_der_anfrage_wird_genannt(k):
    _anmelden(k)
    k.daten(0, "Q 1 60 0B020A\n")
    k.b.t_ergebnis(k.p, k.zeit, k.empfangen(fremder_rahmen(127)))
    assert k.gesagt[0][-1] == "E 1 TAKEN"


# --- Anmeldung der Webseite --------------------------------------------------------------------

# Das Beispiel aus RFC 2617, Abschnitt 3.5.
RFC_ZUFALL = "dcd98b7102dd2f0e8b11d0f600bfb0c093"
RFC_KOPF = (
    'Digest username="Mufasa", realm="testrealm@host.com", nonce="{zufall}", uri="/dir/index.html", '
    'qop=auth, nc={nc}, cnonce="0a4f113b", response="{antwort}", opaque="5ccc069c403ebaf9f0171e9517f40e41"'
)
GUT, FALSCH, ALT = range(3)


def _rfc(d: Digest, nc: str = "00000001", passwort: str = "Circle Of Life", **anders) -> int:
    def h(text: str) -> str:
        return hashlib.md5(text.encode()).hexdigest()

    zufall = anders.get("zufall", RFC_ZUFALL)
    ha1, ha2 = h(f"Mufasa:testrealm@host.com:{passwort}"), h("GET:/dir/index.html")
    antwort = h(f"{ha1}:{zufall}:{nc}:0a4f113b:auth:{ha2}")
    kopf = RFC_KOPF.format(zufall=zufall, nc=nc, antwort=anders.get("antwort", antwort))
    return d.pruefen(
        kopf, anders.get("methode", "GET"), anders.get("uri", "/dir/index.html"), "Mufasa"
    )


@pytest.fixture
def digest() -> Digest:
    d = Digest("testrealm@host.com", "Circle Of Life")
    d.ausgeben(RFC_ZUFALL)
    return d


def test_das_beispiel_der_norm(digest):
    assert _rfc(digest, antwort="6629fae49393a05397450978507c4ef1") == GUT


def test_eine_mitgehoerte_anmeldung_gilt_nicht_noch_einmal(digest):
    assert _rfc(digest) == GUT
    assert _rfc(digest) == ALT
    assert _rfc(digest, nc="00000003") == GUT
    assert _rfc(digest, nc="00000002") == ALT


def test_ein_fremder_oder_verfallener_zufallswert(digest):
    assert _rfc(digest, zufall="0" * 32) == ALT
    for i in range(8):
        digest.ausgeben(f"{i:032d}")
    assert _rfc(digest) == ALT


@pytest.mark.parametrize(
    "anders",
    [
        {"passwort": "falsch"},
        {"methode": "POST"},
        {"uri": "/api/firmware"},
        {"antwort": "0" * 32},
        {"antwort": ""},
    ],
)
def test_falsche_anmeldung(digest, anders):
    assert _rfc(digest, **anders) == FALSCH


@pytest.mark.parametrize(
    "kopf", ["", "Digest ", "Basic YTpi", "Digest nc=" + "0" * 500, 'Digest username="']
)
def test_unbrauchbarer_kopf(digest, kopf):
    assert digest.pruefen(kopf, "GET", "/dir/index.html", "Mufasa") == FALSCH


def test_ein_feld_im_wert_eines_anderen_zaehlt_nicht(digest):
    kopf = 'Digest cnonce="a, username=Mufasa, qop=auth", nonce="x"'
    assert digest.pruefen(kopf, "GET", "/dir/index.html", "Mufasa") == FALSCH
