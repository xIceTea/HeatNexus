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
    SCHNELL,
    SENDEFEHLER,
    STILL,
    STOERUNG,
    SUCHE_FERTIG,
    VERBOTEN,
    ZEIT_UM,
    Digest,
    Geraete,
    Kern,
    crc,
    fremder_rahmen,
    kern,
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
    """Der Rahmen kommt mit, damit ein Mitschnitt zeigt, was auf so einem Bus geschieht."""
    halb = [p // 2 for p in pulse(RAHMEN[0])]
    assert lesen(halb) == (ANDERE_RATE, RAHMEN[0])
    assert lesen([*halb[:-1], 0]) == (ANDERE_RATE, RAHMEN[0])
    halb[100:102] = halb[100:102][::-1] if halb[100] != halb[101] else [128, 64]
    assert lesen(halb) == (ANDERE_RATE, b"")
    assert lesen([128] * 100 + [0])[0] != ANDERE_RATE
    assert lesen([64] * 6 + [0])[0] != ANDERE_RATE


def test_verschobene_flanken_bei_doppelter_bitrate():
    zufall = random.Random(13)
    for _ in range(300):
        flanken = [0]
        for p in pulse(RAHMEN[0]):
            flanken.append(flanken[-1] + p // 2)
        flanken = [f + zufall.randint(-15, 15) for f in flanken]
        assert lesen([b - a for a, b in itertools.pairwise(flanken)]) == (ANDERE_RATE, RAHMEN[0])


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
    assert k.sender() == HOERT


@pytest.mark.parametrize(("bewaehrt", "wartezeit"), [(False, 600_000), (True, 60_000)])
def test_das_mithoeren_zaehlt_ab_dem_ersten_empfang(geraete, bewaehrt, wartezeit):
    """War die Heizung lange aus, fiele eine doppelte Busadresse sonst erst beim Senden auf."""
    k = Kern(geraete, frei=False)
    k.b.t_beginnen(k.p, 0, True, bewaehrt, False, False)
    k.zeit = 3_600_000
    assert k.sender() == STILL
    k.empfangen(fremder_rahmen())
    k.zeit += wartezeit - 1
    k.empfangen(fremder_rahmen())
    assert k.sender() == HOERT
    k.zeit += 1
    assert k.sender() == FREI


def _schneller_rahmen(k, *, geprueft: bool = True) -> None:
    k.b.t_unlesbar(k.p, k.zeit, ANDERE_RATE, 20 if geprueft else 0, False)


@pytest.mark.parametrize("geprueft", [True, False])
def test_an_einem_bus_mit_78_kbit_sendet_sie_nie(geraete, geprueft):
    k = Kern(geraete, PASSWORT, frei=False)
    k.b.t_schalten(k.p, 0, True)
    for _ in range(3):
        assert k.sender() == HOERT
        _schneller_rahmen(k, geprueft=geprueft)
    for k.zeit in (1, 600_000, 86_400_000):
        assert k.sender() == SCHNELL
        assert k.suchen() == k.fragen(KESSEL, LEISTUNG) == GESPERRT
    _anmelden(k)
    k.daten(0, "SCAN\nQ 1 60 0B020A\nSTAT\n")
    assert k.gesagt[0][-3:-1] == ["ERR RATE", "E 1 RATE"]
    assert k.gesagt[0][-1].startswith("S sender=rate ")
    assert k.geraete.rahmen == []


def test_eine_umgestellte_bitrate_haelt_den_sender_an(k):
    """Sonst sendete die Bridge mit 39 kbit/s in einen Bus, der inzwischen mit 78 kbit/s läuft."""
    k.geraete.taub = {KESSEL}
    k.fragen(KESSEL, LEISTUNG)
    for _ in range(3):
        assert k.sender() == FREI
        _schneller_rahmen(k)
    assert k.sender() == SCHNELL
    assert k.warten(100) == GESPERRT
    k.empfangen(fremder_rahmen())
    assert k.sender() == HOERT, "Ein einzelner Rahmen beweist noch nicht, dass zurückgestellt ist"
    k.zeit += 60_000
    k.empfangen(fremder_rahmen())
    assert k.sender() == FREI, "Zurückgestellt: Die Bridge sendet ohne Zutun wieder"


def test_ausschalten_waehrend_der_suche_gilt_auch_nach_einem_bitratenwechsel(k):
    assert k.suchen() == KEINS
    k.warten(300)
    k.b.t_schalten(k.p, k.zeit, False)
    for _ in range(3):
        _schneller_rahmen(k)
    assert k.warten(2000) == GESPERRT
    k.zeit += 600_000
    k.empfangen(fremder_rahmen())
    assert k.sender() == AUS


def test_alte_schnelle_rahmen_zaehlen_nach_dem_einschalten_nicht(geraete):
    """Ausgeschaltet am falschen Bus gelauscht, dann umgesteckt: Die Anzeige beginnt von vorn."""
    k = Kern(geraete, frei=False)
    for _ in range(5):
        _schneller_rahmen(k)
    assert k.sender() == AUS
    k.b.t_schalten(k.p, k.zeit, True)
    assert k.sender() == HOERT


def test_einzelne_falsch_gelesene_rahmen_halten_den_sender_nicht_an(k):
    for _ in range(10):
        _schneller_rahmen(k)
        _schneller_rahmen(k)
        _schneller_rahmen(k, geprueft=False)
        k.empfangen(fremder_rahmen())
        assert k.sender() == FREI


def test_zwei_bridges_am_bus_nur_eine_bleibt(geraete):
    """Beide waren nach einem Stromausfall gleich lang still und senden mit derselben Nummer."""
    eine, andere = Kern(geraete), Kern(geraete)
    geraete.taub = {KESSEL}
    assert eine.fragen(KESSEL, LEISTUNG) == andere.fragen(KESSEL, LEISTUNG) == KEINS
    eine.schritt()
    assert andere.empfangen(geraete.rahmen[-1]) == GESPERRT
    assert andere.sender() == BELEGT
    gesendet = len(geraete.rahmen)
    assert andere.warten(5000) == KEINS
    assert len(geraete.rahmen) == gesendet
    assert eine.warten() == ZEIT_UM
    assert eine.sender() == FREI


def test_eine_zweite_bridge_kommt_neben_der_ersten_nicht_zum_senden(geraete):
    erste = Kern(geraete)
    zweite = Kern(geraete, frei=False)
    zweite.b.t_schalten(zweite.p, 0, True)
    erste.fragen(KESSEL, LEISTUNG)
    assert erste.warten() == ANTWORT
    zweite.empfangen(geraete.rahmen[-1])
    zweite.zeit = 3_600_000
    assert zweite.sender() == BELEGT


def test_zwei_monate_ohne_neustart(k):
    """Die Uhr läuft nach 49,7 Tagen über; auch lange Pausen dürfen nichts sperren."""
    zufall, tage = random.Random(17), 0.0

    def stellen(zeit: int) -> None:
        k.ueberlaeufe += zeit // 2**32
        k.zeit = zeit % 2**32

    while tage < 120:
        pause = zufall.choice((0, 500, 30_000, 3_600_000, 86_400_000, 2**31 + 7))
        tage += pause / 86_400_000
        stellen(k.zeit + pause)
        assert k.sender() == FREI
        if k.zeit > 2**31:
            k.zeit = 2**32 - 300  # Anfragen über den Nullpunkt der Uhr hinweg
        for _ in range(4):
            assert k.fragen(KESSEL, LEISTUNG) == KEINS
            ergebnis = KEINS
            while ergebnis == KEINS:
                ergebnis = k.schritt()
                stellen(k.zeit)
            assert ergebnis == ANTWORT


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


@pytest.mark.parametrize(("belegt", "stoerung"), [(True, False), (False, True)])
def test_eine_sicherung_hebt_keine_sperre_auf(k, belegt, stoerung):
    k.b.t_beginnen(k.p, k.zeit, False, False, belegt, stoerung)
    gesperrt = k.sender()
    assert gesperrt == (BELEGT if belegt else STOERUNG)
    k.b.t_uebernehmen(k.p, k.zeit, True)
    assert k.sender() == gesperrt


def test_eine_sicherung_schaltet_den_sender_nur_bei_abweichung(k):
    k.b.t_beginnen(k.p, k.zeit, False, False, False, False)
    k.b.t_uebernehmen(k.p, k.zeit, True)
    assert k.sender() == HOERT
    k.b.t_uebernehmen(k.p, k.zeit, False)
    assert k.sender() == AUS


def test_hoechstens_zehn_rahmen_je_sekunde(k):
    drossel = k.b.t_drossel()
    beginn = 2**32 - 500
    zeiten = [beginn + i * 50 for i in range(10)]
    assert not any(k.b.t_zu_oft(drossel, zeit) for zeit in zeiten)
    assert k.b.t_zu_oft(drossel, beginn + 999)
    assert not k.b.t_zu_oft(drossel, beginn + 2000)
    # Genau einen Umlauf der 32-Bit-Uhr später sind die alten Zeiten nicht wieder frisch.
    for i in range(10):
        assert not k.b.t_zu_oft(drossel, beginn + 2000 + 2**32 + i * 50)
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
            k.b.t_unlesbar(k.p, k.zeit, 1, 0, True)
        assert ergebnis == ZEIT_UM
    assert k.sender() == FREI


def _senden_bis(k, anzahl: int) -> None:
    """Fragen, bis so viele Rahmen gesendet sind oder der Sender sich sperrt."""
    while len(k.geraete.rahmen) < anzahl and k.sender() == FREI:
        k.fragen(KESSEL, LEISTUNG)
        k.schritt()


def test_dauerhaft_beschaedigtes_senden_sperrt(k):
    """Schneidet die Schaltung jeden Rahmen ab, stören weitere nur noch den Bus."""
    k.echo = "kaputt"
    k.geraete.taub = {KESSEL}
    _senden_bis(k, 50)
    assert len(k.geraete.rahmen) == 10
    assert k.sender() == STOERUNG


def test_ein_sauberes_echo_beginnt_die_zaehlung_neu(k):
    k.geraete.taub = {KESSEL}
    for bis, echo in [(9, "kaputt"), (10, True), (19, "kaputt"), (20, True)]:
        k.echo = echo
        _senden_bis(k, bis)
    assert len(k.geraete.rahmen) == 20
    assert k.sender() == FREI


def test_eine_antwort_zeigt_dass_der_sender_in_ordnung_ist(k):
    k.echo = "kaputt"
    for _ in range(15):
        k.fragen(KESSEL, LEISTUNG)
        assert k.warten() == ANTWORT
    assert k.sender() == FREI


@pytest.mark.parametrize("echo", [False, "kaputt"])
def test_nach_einer_sperre_beginnt_die_zaehlung_neu(k, echo):
    """Sonst sperrte sich der Sender nach dem Einschalten, bevor er einmal gesendet hat."""
    k.echo = echo
    k.geraete.taub = {KESSEL}
    _senden_bis(k, 50)
    assert k.sender() == STOERUNG
    k.b.t_schalten(k.p, k.zeit, True)
    k.empfangen(fremder_rahmen())
    k.zeit += 600_000
    assert k.sender() == FREI
    k.geraete.taub, k.echo = set(), True
    k.fragen(KESSEL, LEISTUNG)
    assert k.warten() == ANTWORT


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
    assert k.fragen(KESSEL, bytes.fromhex(apdu)) == VERBOTEN
    k.warten(3000)
    assert k.geraete.rahmen == []


@pytest.mark.parametrize("knoten", [0, 127, 200])
def test_unzulaessige_knoten(k, knoten):
    assert k.fragen(knoten, LEISTUNG) == VERBOTEN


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


def test_hundert_stumme_verbindungen_vertreiben_heatnexus_nicht(k):
    _anmelden(k, 0)
    offen: list[int] = []
    for _ in range(100):
        k.zeit += 20
        leitung = next(i for i in (1, 2, 3) if i not in offen)
        offen.append(leitung)
        k.b.t_offen(k.p, leitung, k.zeit, ZUFALL)
        k.daten(leitung, "GET /")
        for zu in k.getrennt:
            offen.remove(zu)
        k.getrennt.clear()
        assert len(offen) < 3, "Ein Platz bleibt immer frei"
    k.daten(0, "Q 1 60 0B020A\n")
    k.b.t_ergebnis(k.p, k.zeit, k.warten())
    assert k.gesagt[0][-1].startswith("A 1 0B010A")


def test_zufaellige_zeilen_bringen_das_protokoll_nicht_aus_dem_tritt(k):
    zufall = random.Random(23)
    _anmelden(k, 0)
    teile = [
        "Q ",
        "AUTH ",
        "SCAN",
        "LISTEN 1",
        "PING",
        "STAT",
        " ",
        "60",
        "0B020A",
        "\r",
        "\n",
        "\n",
    ]
    for _ in range(3000):
        leitung = zufall.choice((1, 2))
        k.b.t_offen(k.p, leitung, k.zeit, ZUFALL)
        k.daten(leitung, "".join(zufall.choices(teile, k=zufall.randint(1, 40))))
        k.b.t_zu(k.p, leitung)
    assert k.geraete.rahmen == []
    k.daten(0, "PING\n")
    assert k.gesagt[0][-1] == "OK"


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


# `3/58` Behaglichkeit Korrekturwert am Heizkreis des Moduls 15, Funktion 0
KORREKTUR = "0E0106230603BA0040"


def test_der_einzige_schreibbefehl_geht_als_bestaetigter_dienst(k):
    _anmelden(k)
    k.daten(0, f"Q 7 {MODUL} {KORREKTUR}FBFF\n")
    k.b.t_ergebnis(k.p, k.zeit, k.warten())
    assert k.gesagt[0][-1] == "A 7"
    assert k.geraete.rahmen[-1][1] == 0x09
    assert k.geraete.bus.saetze[f"/1/{MODUL}/0/3/58/0"]["value"] == "-0.5"


@pytest.mark.parametrize(
    "apdu",
    [
        f"{KORREKTUR}1F00",  # 3,1 K
        f"{KORREKTUR}E1FF",  # -3,1 K
        "0E0106230603B30040FBFF",  # 3/51 Heizbetrieb
        "0E0106230603BA0140FBFF",  # Block 1
        "0E0106230603BA1040FBFF",  # Index 1
        "0E0106230603BA0000FBFF",  # Art 0, Platz einer Ebene
        "0E0106230503BA0040FB",  # ein Byte Wert
        "0E0106230703BA0040FBFF00",  # drei Byte Wert
    ],
)
def test_jeder_andere_schreibbefehl_bleibt_abgelehnt(k, apdu):
    _anmelden(k)
    k.daten(0, f"Q 7 {MODUL} {apdu}\n")
    assert k.gesagt[0][-1] == "E 7 DENIED"
    assert not k.geraete.rahmen


def test_ohne_quittung_geht_derselbe_schreibbefehl_noch_einmal_hinaus(k):
    """Dieselbe Nummer wie beim ersten Mal: So erkennt das Gerät die Wiederholung."""
    _anmelden(k)
    k.geraete.taub = {MODUL}
    k.daten(0, f"Q 7 {MODUL} {KORREKTUR}FBFF\n")
    k.b.t_ergebnis(k.p, k.zeit, k.warten())
    assert k.gesagt[0][-1] == "E 7 TIMEOUT"
    erster, zweiter = k.geraete.rahmen
    assert erster == zweiter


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


# --- WLAN --------------------------------------------------------------------------------------

NICHTS, ANMELDEN, OEFFNEN, SCHLIESSEN, TRENNEN, WECHSELN, SICHERN, ZURUECK = range(8)
_, SELBST, NICHT_GEFUNDEN, PASSWORT_FALSCH, KEINE_ADRESSE, ABGELEHNT, SPEICHER = range(7)
_, PROBIERT, GELUNGEN, GESCHEITERT = range(4)
MINUTE = 60_000


class Netz:
    """Der Ablauf im WLAN; `taten` sammelt, was die Bridge wann tat."""

    def __init__(self, *, eingerichtet: bool = True, beginn: int = 0) -> None:
        """Die Uhr darf kurz vor dem Überlauf stehen."""
        self.b, self.zeit = kern(), beginn
        self.n = self.b.t_netz(beginn, eingerichtet)
        self.gelingt = True
        self.taten: list[int] = []

    def __del__(self) -> None:
        """Den Speicher freigeben."""
        self.b.t_netz_frei(self.n)

    def laufen(self, ms: int) -> list[int]:
        self.taten.clear()
        for _ in range(ms // 500):
            self.zeit = (self.zeit + 500) % 2**32
            if tat := self.b.t_netz_takt(self.n, self.zeit, self.gelingt):
                self.taten.append(tat)
        return self.taten

    def probe(self) -> tuple[int, int]:
        """Ergebnis der letzten Probe und warum sie scheiterte."""
        return self.b.t_netz_probe(self.n), self.b.t_netz_probe_grund(self.n)

    def verbunden(self) -> Netz:
        self.laufen(1000)
        self.b.t_netz_adresse(self.n)
        return self

    def scheitern(self, ms: int, grund: int = ABGELEHNT) -> list[int]:
        """Jede Anmeldung scheitert nach zwei Sekunden."""
        taten: list[int] = []
        for _ in range(ms // 2000):
            neu = list(self.laufen(2000))
            taten += neu
            if ANMELDEN in neu:
                self.b.t_netz_getrennt(self.n, self.zeit, grund)
        return taten


def test_ohne_wlan_daten_oeffnet_sie_sofort_ihr_eigenes_netz():
    assert Netz(eingerichtet=False).laufen(10 * MINUTE) == [OEFFNEN]


@pytest.mark.parametrize("beginn", [0, 2**32 - 20_000])
def test_ein_wlan_abriss_heilt_von_selbst(beginn):
    n = Netz(beginn=beginn)
    assert n.laufen(1000) == [ANMELDEN]
    n.b.t_netz_adresse(n.n)
    assert n.laufen(60 * MINUTE) == []
    n.b.t_netz_getrennt(n.n, n.zeit, ABGELEHNT)
    taten = n.scheitern(2 * MINUTE)
    assert set(taten) == {ANMELDEN}, "In den ersten drei Minuten nur neue Versuche"
    assert len(taten) > 10
    taten = n.scheitern(10 * MINUTE)
    assert taten.count(OEFFNEN) == 1
    assert 8 <= len(taten[taten.index(OEFFNEN) :]) <= 11, "Danach ein Versuch je Minute"
    n.b.t_netz_adresse(n.n)
    assert n.laufen(MINUTE) == [SCHLIESSEN]


def test_eine_abgelehnte_anmeldung_wird_wiederholt():
    """Läuft gerade eine Netzsuche, lehnt der Treiber ab und meldet danach nichts mehr."""
    n = Netz()
    n.gelingt = False
    assert n.laufen(30_000) == [ANMELDEN] * 6
    n.gelingt = True
    assert n.laufen(6_000) == [ANMELDEN]
    assert n.laufen(50_000) == [], "Eine laufende Anmeldung stört niemand"


def test_eine_haengende_anmeldung_endet_nach_einer_minute():
    """Bliebe die Meldung des Treibers aus, versuchte die Bridge es sonst nie wieder."""
    n = Netz()
    assert n.laufen(1000) == [ANMELDEN]
    assert n.laufen(70_000) == [TRENNEN, ANMELDEN]


def test_ohne_adresse_vom_router_geht_das_eigene_netz_auf():
    """Angemeldet, aber ohne Adresse: Der Treiber meldet dann keine Trennung."""
    n = Netz()
    n.laufen(1000)
    n.b.t_netz_angemeldet(n.n)
    assert n.b.t_netz_warum(n.n) == KEINE_ADRESSE
    assert OEFFNEN in n.laufen(4 * MINUTE)
    n.b.t_netz_adresse(n.n)
    assert n.laufen(1000) == [SCHLIESSEN]
    n.b.t_netz_ohne(n.n, n.zeit)
    assert n.b.t_netz_warum(n.n) == KEINE_ADRESSE
    assert n.laufen(55_000) == [], "Der Treiber ist noch angemeldet und bekommt meist wieder eine"
    assert n.laufen(65_000)[:2] == [TRENNEN, ANMELDEN]
    assert OEFFNEN in n.laufen(2 * MINUTE)


def test_schaltet_der_router_ab_meldet_sie_sich_wieder_an():
    """Ein Router, der sauber abmeldet, sieht für den Treiber aus wie eine eigene Trennung."""
    n = Netz().verbunden()
    n.b.t_netz_getrennt(n.n, n.zeit, SELBST)
    assert n.b.t_netz_abbrueche(n.n) == 1
    assert ANMELDEN in n.laufen(6_000)


# Neue WLAN-Daten: erst probieren, dann speichern.


@pytest.mark.parametrize("vorher", ["fabrikneu", "verbunden"])
def test_gute_wlan_daten_werden_erst_nach_der_verbindung_gespeichert(vorher):
    n = Netz(eingerichtet=vorher == "verbunden")
    n.laufen(1000)
    if vorher == "verbunden":
        n.b.t_netz_adresse(n.n)
    assert n.b.t_netz_probieren(n.n, n.zeit)
    assert not n.b.t_netz_probieren(n.n, n.zeit), "Eine Probe zur Zeit"
    taten = n.laufen(4000)
    assert taten[:1] == [WECHSELN]
    assert taten[-1] == ANMELDEN
    assert SICHERN not in taten
    assert n.probe()[0] == PROBIERT
    n.b.t_netz_angemeldet(n.n)
    n.b.t_netz_adresse(n.n)
    assert n.laufen(1000) == [SICHERN]
    assert n.probe() == (GELUNGEN, 0)
    offen = n.laufen(4 * MINUTE)
    assert SCHLIESSEN not in offen, "Das Handy soll die neue Adresse noch lesen können"
    assert n.laufen(2 * MINUTE) == ([SCHLIESSEN] if vorher == "fabrikneu" else [])


@pytest.mark.parametrize("grund", [NICHT_GEFUNDEN, PASSWORT_FALSCH, ABGELEHNT])
@pytest.mark.parametrize("vorher", ["fabrikneu", "verbunden"])
def test_falsche_wlan_daten_lassen_die_alten_gelten(vorher, grund):
    n = Netz(eingerichtet=vorher == "verbunden")
    n.laufen(1000)
    if vorher == "verbunden":
        n.b.t_netz_adresse(n.n)
    n.b.t_netz_probieren(n.n, n.zeit)
    taten = n.scheitern(20_000, grund)
    assert taten.count(ZURUECK) == 1
    assert SICHERN not in taten
    assert taten[: taten.index(ZURUECK)].count(ANMELDEN) == 2
    assert n.probe() == (GESCHEITERT, grund)
    danach = taten[taten.index(ZURUECK) + 1 :]
    assert (ANMELDEN in danach) == (vorher == "verbunden"), (
        "Zurück ins alte WLAN, wenn es eines gab"
    )
    assert n.b.t_netz_probieren(n.n, n.zeit), "Der nächste Versuch geht sofort"


def test_eine_probe_ohne_adresse_endet_nach_einer_halben_minute():
    n = Netz(eingerichtet=False)
    n.laufen(1000)
    n.b.t_netz_probieren(n.n, n.zeit)
    n.laufen(3000)
    n.b.t_netz_angemeldet(n.n)
    assert ZURUECK in n.laufen(30_000)
    assert n.probe() == (GESCHEITERT, KEINE_ADRESSE)


def test_eine_spaete_meldung_des_alten_wlans_entscheidet_keine_probe():
    n = Netz().verbunden()
    n.b.t_netz_probieren(n.n, n.zeit)
    assert n.laufen(1000) == [WECHSELN]
    n.b.t_netz_getrennt(n.n, n.zeit, SELBST)
    n.b.t_netz_getrennt(n.n, n.zeit, ABGELEHNT)
    n.b.t_netz_adresse(n.n)
    assert SICHERN not in n.laufen(1000)
    assert n.probe()[0] == PROBIERT


def test_nimmt_das_wlan_die_daten_nicht_an_gelten_wieder_die_alten():
    """Sonst bliebe die Bridge ohne Netz, und auch ein neuer Versuch ginge nicht."""
    n = Netz().verbunden()
    n.b.t_netz_probieren(n.n, n.zeit)
    n.gelingt = False
    assert ZURUECK in n.laufen(31_000)
    n.gelingt = True
    assert ZURUECK in n.laufen(1000)
    assert n.probe() == (GESCHEITERT, ABGELEHNT)
    assert n.b.t_netz_probieren(n.n, n.zeit)


@pytest.mark.parametrize(
    ("ssid", "passwort", "gut"),
    [
        (b"Haus", b"", True),
        (b"Haus", b"1234567", False),
        (b"Haus", b"12345678", True),
        (b"Haus", b"z" * 63, True),
        (b"Haus", b"z" * 64, False),
        (b"Haus", b"aF09" * 16, True),
        (b"Haus", b"0" * 65, False),
        (b"Haus", None, False),
        (b"", b"12345678", False),
        (None, b"12345678", False),
        (b"n" * 32, b"12345678", True),
        (b"n" * 33, b"12345678", False),
    ],
)
def test_welche_wlan_daten_probiert_werden(ssid, passwort, gut):
    """64 Zeichen kennt das WLAN nur als Schlüssel in Hex."""
    assert kern().t_netz_gueltig(ssid, passwort) == gut


def test_ohne_platz_zum_speichern_gilt_die_probe_als_gescheitert():
    n = Netz(eingerichtet=False)
    n.laufen(1000)
    n.b.t_netz_probieren(n.n, n.zeit)
    n.laufen(3000)
    n.b.t_netz_adresse(n.n)
    n.gelingt = False
    assert n.laufen(1000) == [SICHERN, ZURUECK]
    n.gelingt = True
    assert n.laufen(500) == [ZURUECK]
    assert n.probe() == (GESCHEITERT, SPEICHER)


# --- Anmeldefenster und Leuchte ----------------------------------------------------------------


def _dns(frage: bytes) -> bytes:
    aus = c.create_string_buffer(512)
    n = kern().t_dns(frage, len(frage), bytes((192, 0, 2, 1)), aus)
    return aus.raw[:n]


def _frage(name: str = "captive.example.com", art: int = 1, kopf: str = "abcd01000001000000000000"):
    teile = b"".join(bytes((len(t),)) + t.encode() for t in name.split("."))
    return bytes.fromhex(kopf) + teile + b"\0" + art.to_bytes(2, "big") + b"\0\1"


def test_jeder_name_fuehrt_zur_bridge():
    frage = _frage()
    antwort = _dns(frage)
    assert antwort[:4] == bytes.fromhex("abcd8580")
    assert antwort[4:12] == bytes.fromhex("0001000100000000")
    assert antwort[12 : len(frage)] == frage[12:]
    assert antwort[len(frage) :] == bytes.fromhex("c00c000100010000000a0004c0000201")


def test_nach_ipv6_gefragt_gibt_es_keine_adresse():
    """Eine leere Antwort lässt das Handy gleich nach IPv4 fragen; ein Fehler gälte für den ganzen Namen."""
    antwort = _dns(_frage(art=28))
    assert antwort[3] & 0xF == 0
    assert antwort[6:8] == b"\0\0"


def test_dns_mit_zusatz_des_handys():
    """Viele Anfragen hängen einen Zusatz an; die Antwort lässt ihn weg."""
    zusatz = bytes.fromhex("0000291000000000000000")
    antwort = _dns(_frage(kopf="abcd01000001000000000001") + zusatz)
    assert antwort == _dns(_frage())


def test_unsinn_am_namensdienst_bleibt_ohne_antwort():
    frage = _frage()
    assert all(_dns(frage[:n]) == b"" for n in range(len(frage)))
    assert _dns(_frage(kopf="abcd81000001000000000000")) == b"", "Antworten sind keine Fragen"
    assert _dns(_frage(kopf="abcd01000002000000000000")) == b""
    assert _dns(frage[:12] + b"\xc0\x0c" + frage[14:]) == b""
    wuerfel = random.Random(1)
    for _ in range(20_000):
        _dns(wuerfel.randbytes(wuerfel.randrange(512)))


def test_die_leuchte_zeigt_was_los_ist():
    b = kern()
    leuchte = b.t_leuchte()

    def wechsel(ab: int, *stand: bool) -> tuple[int, int]:
        """Wie oft sie in zwei Sekunden umschaltet und wie viel sie davon leuchtet, in Hundertstel."""
        bild = [b.t_leuchte_takt(leuchte, ab + ms, *stand) for ms in range(0, 2000, 50)]
        return sum(x != y for x, y in itertools.pairwise(bild)), round(100 * sum(bild) / len(bild))

    assert wechsel(0, False, False, False) == (0, 0)
    assert wechsel(10_000, False, True, False) == (3, 50), "Einrichten: einmal je Sekunde"
    assert wechsel(20_000, True, True, False) == (0, 100), "Gerade verbunden"
    assert wechsel(26_000, True, False, False) == (0, 0), "Im Betrieb dunkel"
    assert wechsel(30_000, True, False, True) == (19, 50), "Störung am Bus: fünfmal je Sekunde"
    b.t_freigeben(leuchte)


# --- WLAN über USB (Improv Serial) ---------------------------------------------------------------


class _Auftrag(c.Structure):
    _fields_ = (("befehl", c.c_uint8), ("ssid", c.c_char * 33), ("passwort", c.c_char * 65))


NICHTS, AUFTRAG, KAPUTT = range(3)


def _improv(art: int, daten: bytes) -> bytes:
    paket = b"IMPROV\x01" + bytes((art, len(daten))) + daten
    return paket + bytes((sum(paket) & 0xFF,))


def _wlan(ssid: bytes, passwort: bytes) -> bytes:
    inhalt = bytes((len(ssid),)) + ssid + bytes((len(passwort),)) + passwort
    return _improv(3, bytes((1, len(inhalt))) + inhalt)


def _improv_lesen(strom: bytes) -> list[tuple]:
    b, a = kern(), _Auftrag()
    i, aus = b.t_improv(), []
    for byte in strom:
        befund = b.t_improv_lesen(i, byte, c.byref(a))
        if befund == AUFTRAG:
            aus.append((a.befehl, a.ssid, a.passwort))
        elif befund == KAPUTT:
            aus.append(("kaputt",))
    b.t_freigeben(i)
    return aus


def test_wlan_ueber_usb():
    assert _improv_lesen(_wlan(b"MyWirelessAP", b"mysecurepassword")) == [
        (1, b"MyWirelessAP", b"mysecurepassword")
    ]
    assert _improv_lesen(_wlan("Küche".encode(), b"")) == [(1, "Küche".encode(), b"")]
    assert _improv_lesen(_wlan(b"s" * 32, b"p" * 64)) == [(1, b"s" * 32, b"p" * 64)]
    frage = _improv(3, b"\x02\x00")
    assert _improv_lesen(b"Text IMPIMPROV" + frage + b"\n" + frage) == [(2, b"", b"")] * 2


@pytest.mark.parametrize(
    "paket",
    [
        _wlan(b"s" * 33, b"12345678"),
        _wlan(b"s", b"p" * 65),
        _wlan(b"a\0b", b"12345678"),
        _improv(3, b"\x01\x03\x05ab"),
        _improv(3, b"\x01\x00"),
        _improv(3, b"\x01\x04\x01a\x00x"),
        _improv(3, b"\x02\x01"),
        _improv(3, b""),
        _improv(4, b"\x02\x00"),
        _improv(3, b"\x02\x00")[:-1] + b"\x00",
    ],
)
def test_ungueltiges_paket_am_usb(paket):
    assert _improv_lesen(paket + _improv(3, b"\x03\x00")) == [("kaputt",), (3, b"", b"")]


def test_abgerissenes_paket_am_usb():
    b, a = kern(), _Auftrag()
    i, frage = b.t_improv(), _improv(3, b"\x02\x00")
    for byte in frage[:8]:
        assert b.t_improv_lesen(i, byte, c.byref(a)) == NICHTS
    b.t_improv_pause(i)
    assert [b.t_improv_lesen(i, byte, c.byref(a)) for byte in frage][-1] == AUFTRAG
    b.t_freigeben(i)


def test_unsinn_am_usb():
    wuerfel = random.Random(2)
    for _ in range(3000):
        _improv_lesen(b"IMPROV\x01\x03" + wuerfel.randbytes(wuerfel.randrange(300)))


def test_antworten_am_usb():
    b, aus = kern(), c.create_string_buffer(267)

    def ergebnis(*texte: bytes) -> bytes:
        feld = (c.c_char_p * max(1, len(texte)))(*texte)
        n = b.t_improv_ergebnis(aus, 4, feld, len(texte))
        return aus.raw[:n]

    n = b.t_improv_paket(aus, 1, b"\x02", 1)
    assert aus.raw[:n] == b"\n" + _improv(1, b"\x02") + b"\n"
    assert ergebnis() == b"\n" + _improv(4, b"\x04\x00") + b"\n"
    assert ergebnis(b"Haus", b"-60") == b"\n" + _improv(4, b"\x04\x09\x04Haus\x03-60") + b"\n"
    assert ergebnis(b"x" * 252) == b"\n" + _improv(4, b"\x04\xfd\xfc" + b"x" * 252) + b"\n"
    assert ergebnis(b"kurz", b"x" * 252) == b"\n" + _improv(4, b"\x04\x05\x04kurz") + b"\n"


# --- Diagnose ----------------------------------------------------------------------------------

GEHEIM = bytes.fromhex("A1B2C3D4E5F6")


def _geschwaerzt(
    *apdus: tuple[bool, bytes] | tuple[bool, bytes, int], form: int = 0x19
) -> list[bytes]:
    """Anfragen an Knoten 60 (wahr) und seine Antworten (falsch); zurück kommen die Nutzdaten."""
    b = kern()
    s, aus = b.t_schwaerzung(), []
    for frage, apdu, *wer in apdus:
        frager = 0x80 | (wer[0] if wer else 127)
        von, an = (frager, 0xBC) if frage else (0xBC, frager)
        ziel = bytes((1, an)) if form == 0x19 else b"\1" + GEHEIM
        r = bytes((1, form, 1, von)) + ziel + bytes((1, 0x01 if frage else 0x21)) + apdu
        feld = c.create_string_buffer(r + crc(r), len(r) + 2)
        b.t_schwaerzen(s, feld, len(r) + 2)
        assert GEHEIM not in feld.raw
        assert feld.raw[:4] == r[:4]
        aus.append(feld.raw[len(r) - len(apdu) : -2])
    b.t_freigeben(s)
    return aus


def test_seriennummern_verlassen_die_bridge_nicht():
    programm = bytes.fromhex("9000011403000001")
    assert _geschwaerzt((False, b"\x21" + GEHEIM + programm)) == [b"\x21" + bytes(6) + programm]
    assert _geschwaerzt((False, b"\x7f" + GEHEIM + programm)) == [b"\x7f" + bytes(6) + programm]
    assert _geschwaerzt((True, b"\x62\x00"), form=0x1D) == [b"\x62\x00"]
    assert _geschwaerzt((False, b"\x6d" + GEHEIM)) == [b"\x6d" + bytes(6)]


def test_werte_der_heizung_bleiben_lesbar():
    for apdu in (bytes.fromhex("0B010A01E8"), b"\x22", bytes.fromhex("80123456")):
        assert _geschwaerzt((False, apdu)) == [apdu]


@pytest.mark.parametrize("mitglied", [112, 115, 116], ids=["MAC", "Seriennummer", "Geraet"])
def test_die_seriennummer_im_ebus_wert_wird_leer(mitglied):
    frage = bytes((0x0E, 5, 6, 0x22, 4, 39, mitglied, 0, 0))
    antwort = bytes((0x0E, 5, 6, 0x22, 6)) + GEHEIM
    assert _geschwaerzt((True, frage), (False, antwort)) == [frage, antwort[:5] + bytes(6)]


def test_ein_gewoehnlicher_ebus_wert_bleibt_wenn_die_frage_bekannt_ist():
    frage = bytes((0x0E, 5, 6, 0x22, 4, 0, 7, 0, 0))
    antwort = bytes.fromhex("0E0506220401020304")
    assert _geschwaerzt((True, frage), (False, antwort)) == [frage, antwort]
    assert _geschwaerzt((False, antwort)) == [antwort[:5] + bytes(4)], "Ohne Frage lieber leer"
    andere = bytes((0x0E, 6)) + frage[2:]
    assert _geschwaerzt((True, andere), (False, antwort))[1] == antwort[:5] + bytes(4)


def test_gleiche_laufnummer_zweier_frager_verraet_keine_seriennummer():
    geheim = bytes((0x0E, 5, 6, 0x22, 4, 39, 115, 0, 0))
    harmlos = bytes((0x0E, 5, 6, 0x22, 4, 0, 7, 0, 0))
    antwort = bytes((0x0E, 5, 6, 0x22, 6)) + GEHEIM
    aus = _geschwaerzt((True, geheim, 126), (True, harmlos, 127), (False, antwort, 126))
    assert aus[-1] == antwort[:5] + bytes(6)


def test_schwaerzen_bleibt_im_rahmen():
    """Beliebige Rahmen: nie über das Ende hinaus, Kopf und Länge bleiben."""
    b, wuerfel = kern(), random.Random(2)
    s = b.t_schwaerzung()
    for _ in range(50_000):
        n = wuerfel.randrange(41)
        roh = wuerfel.randbytes(n)
        feld = c.create_string_buffer(roh + b"\xa5" * 16, n + 16)
        b.t_schwaerzen(s, feld, n)
        assert feld.raw[n:] == b"\xa5" * 16
        assert feld.raw[:4] == (roh + b"\xa5" * 16)[:4]
    b.t_freigeben(s)


def test_ein_gescheitertes_oeffnen_wird_wiederholt():
    n = Netz(eingerichtet=False)
    n.gelingt = False
    assert n.laufen(2000) == [OEFFNEN] * 4
    n.gelingt = True
    assert n.laufen(2000) == [OEFFNEN]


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


UNBEKANNT, DEVKIT, CORE2 = range(3)


@pytest.mark.parametrize(
    ("baustein", "touch", "erkannt", "moeglich"),
    [
        (0x03, True, CORE2, {CORE2}),
        (0x4A, True, CORE2, {CORE2}),
        (-1, False, UNBEKANNT, {DEVKIT, CORE2}),
        (0x03, False, UNBEKANNT, {CORE2}),
        (0x77, True, UNBEKANNT, {DEVKIT, CORE2}),
        (-1, True, UNBEKANNT, {DEVKIT, CORE2}),
    ],
    ids=["core2", "core2-v1.1", "nichts", "ohne-touch", "fremder-baustein", "nur-touch"],
)
def test_nur_ein_sicher_erkanntes_board_gilt_ohne_frage(baustein, touch, erkannt, moeglich):
    """Ein DevKitC hat kein Merkmal; mit dem Strombaustein eines M5Stack ist es ausgeschlossen."""
    b = kern()
    assert b.t_board_erkennen(baustein, touch) == erkannt
    assert {n for n in range(-1, 5) if b.t_board_moeglich(n, baustein)} == moeglich


@pytest.mark.parametrize(("board", "wieder"), [(DEVKIT, True), (CORE2, False), (UNBEKANNT, False)])
def test_ohne_zeitabschaltung_bleibt_der_sender_nach_einem_neustart_aus(board, wieder):
    """Dort nimmt nichts einen hängenden Sender vom Bus, deshalb schaltet ihn jemand ein."""
    assert kern().t_board_sendet_wieder(board, True) == wieder
    assert not kern().t_board_sendet_wieder(board, False)


def test_boards_haben_kennung_und_name():
    b = kern()
    assert [b.t_board_suchen(k) for k in (b"devkit", b"core2")] == [DEVKIT, CORE2]
    assert [b.t_board_suchen(k) for k in (b"", b"fremd", None)] == [UNBEKANNT] * 3
    assert b.t_board_name(UNBEKANNT) is None
    assert b.t_board_name(CORE2) == b"M5Stack Core2"
