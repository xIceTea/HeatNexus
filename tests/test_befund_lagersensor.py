"""Eigener Sensor am Brennstofflager: Schalter „Min“ und „Max“, messender Sensor, Umrechnung."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from .conftest import load_standalone

START = datetime(2026, 3, 1, 12, 0)
JE_TAG = 0.05


@pytest.fixture(scope="module")
def ls():
    load_standalone("befund")
    return load_standalone("befund.lagersensor")


@pytest.fixture(scope="module")
def bs():
    load_standalone("befund")
    return load_standalone("befund.brennstoff")


def tag(nr: float) -> datetime:
    return START + timedelta(days=nr)


def roh(bis: float) -> dict[str, float]:
    """Je Tag 0,05 t, vom Tag nach dem Start bis zum genannten."""
    return {tag(i).date().isoformat(): JE_TAG for i in range(1, int(bis) + 1)}


class Anlage:
    """Ein Lager mit Schaltern; `melden` steht für einen Zustand, der lange genug ansteht."""

    def __init__(self, bs, **lager) -> None:
        """Ohne Lieferung; `lager` sind weitere Felder."""
        self.bs = bs
        self.lager = {"art": "pellets", "weise": "zaehler", **lager}

    def verbrauch(self, nr: float) -> dict[str, float]:
        faktor = self.bs.korrektur(self.lager)
        return {t: v * faktor for t, v in roh(nr).items()}

    def liefern(self, nr: float, menge: float, rest=None, liefertag: float | None = None) -> None:
        aktuell = self.bs.bestand(self.lager, self.verbrauch(nr), klemmen=False)
        self.lager = self.bs.geliefert(
            self.lager,
            menge,
            rest,
            tag(nr).date(),
            roh(nr),
            aktuell,
            tag=None if liefertag is None else tag(liefertag).date(),
        )

    def melden(self, nr: float, art: str, erreicht: bool | None, stand: float, minuten=11) -> None:
        self.lager = self.bs.schalter_werten(
            self.lager,
            art,
            erreicht,
            "binary_sensor.lager",
            tag(nr),
            tag(nr) + timedelta(minutes=minuten),
            stand,
            lambda: roh(nr),
        )

    def bestand(self, nr: float) -> float | None:
        return self.bs.bestand(self.lager, self.verbrauch(nr))

    def vorrat(self, nr: float) -> float | None:
        return self.bs.vorrat(self.lager, self.verbrauch(nr), tag(nr).date())


@pytest.fixture
def anlage(bs):
    """5 t am Start, „Min“ nicht erreicht und bis Tag 79 beobachtet."""
    a = Anlage(bs)
    a.liefern(0, 5.0)
    a.melden(0, "min", False, 1.0)
    a.melden(79.5, "min", False, 1.0)
    return a


# Schaltsinn und Wechsel


def test_der_schaltsinn_gilt_in_beide_richtungen(ls):
    assert ls.erreicht("on", meldet_an=True) is True
    assert ls.erreicht("off", meldet_an=True) is False
    assert ls.erreicht("off", meldet_an=False) is True
    assert ls.erreicht("on", meldet_an=False) is False


@pytest.mark.parametrize("zustand", ["unavailable", "unknown", None, ""])
def test_ein_ausfall_ist_kein_zustand(ls, zustand):
    assert ls.erreicht(zustand, meldet_an=True) is None
    assert ls.erreicht(zustand, meldet_an=False) is None


def test_der_erste_zustand_wird_nur_gemerkt(bs):
    a = Anlage(bs)
    a.liefern(0, 5.0)
    a.melden(3, "min", True, 1.0)
    assert len(a.lager["lieferungen"]) == 1
    assert a.lager["schalter"]["min"]["erreicht"] is True


def test_eine_andere_entitaet_beginnt_neu(bs, anlage):
    neu = bs.schalter_werten(
        anlage.lager, "min", True, "binary_sensor.anderer", tag(80), tag(80.5), 1.0, lambda: roh(80)
    )
    assert len(neu["lieferungen"]) == 1


def test_erst_nach_zehn_minuten_zaehlt_der_wechsel(anlage):
    anlage.melden(80, "min", True, 1.0, minuten=9)
    assert anlage.bestand(80) == pytest.approx(1.0) and len(anlage.lager["lieferungen"]) == 1
    anlage.melden(80, "min", True, 1.0, minuten=10)
    assert len(anlage.lager["lieferungen"]) == 2


def test_aus_ausfall_an_zaehlt_und_an_ausfall_an_nicht(anlage):
    anlage.melden(80, "min", None, 1.5)
    anlage.melden(80.1, "min", True, 1.5)
    assert len(anlage.lager["lieferungen"]) == 2
    anlage.melden(80.2, "min", None, 1.5)
    anlage.melden(80.3, "min", True, 1.5)
    assert len(anlage.lager["lieferungen"]) == 2


# „Min“


def test_min_setzt_den_bestand_und_lernt(anlage):
    anlage.melden(80, "min", True, 1.4)
    eintrag = anlage.lager["lieferungen"][-1]
    assert eintrag["gemessen"] == "min" and eintrag["menge"] == 0 and eintrag["rest"] == 1.4
    # 3,6 t verbraucht statt der gerechneten 4,0 t.
    assert anlage.lager["korrekturen"] == [0.9]
    assert anlage.bestand(80) == 1.4


def test_min_steht_in_der_liste_und_ein_gezaehlter_bestand_nicht(bs, anlage):
    anlage.melden(80, "min", True, 1.4)
    anlage.liefern(90, 0.0, rest=1.0)
    liste = bs.lieferliste(anlage.lager)
    assert [(e["menge"], e.get("gemessen")) for e in liste] == [(0.0, "min"), (5.0, None)]


def _min_loeschen(bs, a: Anlage) -> None:
    kennung = next(e["id"] for e in a.lager["lieferungen"] if e.get("gemessen") == "min")
    assert bs.platz_der_lieferung(a.lager, kennung) is None, "ändern lässt sich „Min“ nicht"
    platz = bs.platz_der_lieferung(a.lager, kennung, auch_min=True)
    a.lager = bs.lieferung_bearbeiten(a.lager, platz, None)


@pytest.mark.parametrize("von_hand", [False, True])
def test_ein_falsches_min_laesst_sich_loeschen(bs, anlage, von_hand):
    """Nach 2,0 t gerechnetem Verbrauch meldet „Min“ 1,0 t; ohne den Eintrag gilt alles wie davor."""
    anlage.melden(39.5, "min", False, 1.0)
    vorher = dict(anlage.lager)
    anlage.melden(40, "min", True, 1.0)
    assert (anlage.lager["korrekturen"], anlage.bestand(40)) == ([2.0], 1.0)
    if von_hand:
        anlage.lager = bs.mit_anpassung(anlage.lager, 0)
    _min_loeschen(bs, anlage)
    felder = ("bestand", "seit", "seit_gezaehlt", "korrekturen", "lieferungen")
    assert {k: anlage.lager[k] for k in felder} == {k: vorher[k] for k in felder}
    assert anlage.bestand(40) == pytest.approx(3.0)
    # Das nächste „Min“ lernt aus dem ganzen Verbrauch: 4,0 t statt gerechneter 3,5 t.
    anlage.melden(41, "min", False, 1.0)
    anlage.melden(69.5, "min", False, 1.0)
    anlage.melden(70, "min", True, 1.0)
    assert anlage.lager["korrekturen"] == [pytest.approx(4.0 / 3.5, abs=0.001)]


def test_ein_falsches_min_vor_einer_lieferung_loeschen(bs, anlage):
    anlage.melden(39.5, "min", False, 1.0)
    anlage.melden(40, "min", True, 1.0)
    anlage.liefern(45, 3.0)
    _min_loeschen(bs, anlage)
    # 5 t weniger 2 t bis „Min“, danach fünf Tage mit der damals geltenden Korrektur 2,0.
    assert anlage.bestand(45) == pytest.approx(3.0 - 5 * 2 * JE_TAG + 3.0)
    assert anlage.lager["korrekturen"] == []


def test_min_loeschen_holt_max_und_einen_nachtrag_zurueck(bs, voll):
    voll.melden(80.5, "min", False, 1.0)
    voll.melden(90, "min", True, 1.0)
    ohne = Anlage(bs, **voll.lager)
    _min_loeschen(bs, ohne)
    assert ohne.bestand(90) == pytest.approx(5.5) and ohne.lager["max"]["bestand"] == 6.0
    voll.liefern(91, 0.3, liefertag=85)
    _min_loeschen(bs, voll)
    assert voll.bestand(90) == pytest.approx(5.8)


@pytest.mark.parametrize("mengen", [(2.0,), (0.2,), (2.0, 1.0), (0.2, 0.2)])
def test_min_loeschen_fuellt_das_lager_nicht_ueber_max(bs, voll, mengen):
    """Mit denselben Lieferungen, aber ohne „Min“, liegt gleich viel im Lager."""
    ohne = Anlage(bs, **voll.lager)
    voll.melden(80.5, "min", False, 5.0)
    voll.melden(90, "min", True, 5.0)
    for nr, menge in enumerate(mengen):
        voll.liefern(92 + 10 * nr, menge)
        ohne.liefern(92 + 10 * nr, menge)
    _min_loeschen(bs, voll)
    assert voll.lager["korrekturen"] == ohne.lager["korrekturen"]
    assert voll.bestand(110) == pytest.approx(ohne.bestand(110))


def test_nach_geloeschtem_min_laesst_sich_die_lieferung_noch_loeschen(bs, voll):
    """Was über „Max“ hinausging, ist mit der Lieferung wieder weg, nicht ihre ganze Menge."""
    voll.melden(80.5, "min", False, 5.0)
    voll.melden(90, "min", True, 5.0)
    voll.liefern(92, 2.0)
    _min_loeschen(bs, voll)
    voll.lager = bs.lieferung_bearbeiten(voll.lager, 1, None)
    assert voll.bestand(92) == pytest.approx(6.0 - 12 * JE_TAG)


def test_min_ohne_stand_davor_loeschen_macht_den_vorrat_unbekannt(bs):
    a = Anlage(bs)
    a.melden(0, "min", False, 1.4)
    a.melden(2, "min", True, 1.4)
    _min_loeschen(bs, a)
    assert a.bestand(3) is None and a.lager["lieferungen"] == []


def test_min_nach_langer_luecke_setzt_ohne_zu_lernen(anlage):
    anlage.melden(80.6, "min", True, 1.4)
    assert anlage.bestand(80) == 1.4
    assert anlage.lager["korrekturen"] == []


def test_min_zaehlt_einmal_je_lieferung(anlage):
    anlage.melden(80, "min", True, 1.4)
    anlage.melden(80.3, "min", False, 1.4)
    anlage.melden(81, "min", True, 1.4)
    assert len(anlage.lager["lieferungen"]) == 2


def test_zweites_min_ohne_lieferung_setzt_den_bestand_und_lernt_nichts(bs, anlage):
    anlage.melden(80, "min", True, 1.4)
    anlage.melden(80.5, "min", False, 1.4)
    anlage.melden(100, "min", False, 1.4)
    anlage.melden(100.5, "min", True, 1.4)
    assert anlage.bestand(100) == 1.4
    assert anlage.lager["korrekturen"] == [0.9]
    angaben = bs.befund(anlage.lager, anlage.verbrauch(100), tag(100).date()).angaben
    assert angaben["lieferung_fehlt"] is True


def test_eine_lieferung_loest_die_sperre(bs, anlage):
    anlage.melden(80, "min", True, 1.4)
    anlage.liefern(81, 5.0)
    anlage.melden(81.5, "min", False, 1.4)
    anlage.melden(149.5, "min", False, 1.4)
    anlage.melden(150, "min", True, 1.4)
    assert len(anlage.lager["korrekturen"]) == 2
    angaben = bs.befund(anlage.lager, anlage.verbrauch(150), tag(150).date()).angaben
    assert "lieferung_fehlt" not in angaben


def test_ein_hoeherer_gezaehlter_bestand_loest_die_sperre(bs, anlage):
    """Wer Befüllungen nur unter „Im Lager“ einträgt, lernt bei jedem „Min“ und wird nicht gefragt."""
    anlage.melden(80, "min", True, 1.4)
    anlage.liefern(81, 0.0, rest=6.0)
    anlage.melden(81.5, "min", False, 1.4)
    anlage.melden(179.5, "min", False, 1.4)
    anlage.melden(180, "min", True, 1.4)
    # 4,6 t verbraucht, gerechnet 4,95 t.
    assert anlage.lager["korrekturen"] == [0.9, pytest.approx(4.6 / 4.95, abs=0.001)]
    angaben = bs.befund(anlage.lager, anlage.verbrauch(180), tag(180).date()).angaben
    assert "lieferung_fehlt" not in angaben


def test_ein_nachgezaehlter_bestand_ist_keine_lieferung(anlage):
    """1,05 statt 1,0 t ist nur genauer gezählt; ein kurzer Abfall von „Min“ füllt das Lager nicht."""
    anlage.melden(80, "min", True, 1.0)
    anlage.liefern(81, 0.0, rest=1.05)
    anlage.melden(88, "min", False, 1.0)
    anlage.melden(88.5, "min", True, 1.0)
    assert anlage.bestand(88) == pytest.approx(1.05 - 7 * JE_TAG)


def test_min_vor_der_ersten_lieferung_setzt_nur_den_bestand(bs):
    a = Anlage(bs)
    a.melden(0, "min", False, 1.4)
    a.melden(0.5, "min", True, 1.4)
    assert a.bestand(0) == 1.4
    assert a.lager["korrekturen"] == []


def test_eine_aeltere_lieferung_loeschen_laesst_min_stehen(bs, anlage):
    anlage.melden(80, "min", True, 1.4)
    ohne = bs.lieferung_bearbeiten(anlage.lager, 0, None)
    assert bs.bestand(ohne, anlage.verbrauch(80)) == 1.4


def test_eine_vergessene_lieferung_vor_min_zaehlt_nicht_dazu(bs, anlage):
    anlage.melden(80, "min", True, 1.4)
    anlage.melden(80.5, "min", False, 1.4)
    anlage.melden(100, "min", False, 1.4)
    anlage.melden(100.5, "min", True, 1.4)
    anlage.liefern(101, 5.0, liefertag=81)
    assert anlage.bestand(100) == 1.4
    assert [e["menge"] for e in anlage.lager["lieferungen"]] == [5.0, 0.0, 5.0, 0.0]
    angaben = bs.befund(anlage.lager, anlage.verbrauch(101), tag(101).date()).angaben
    assert "lieferung_fehlt" not in angaben


def test_der_balken_misst_nach_min_gegen_den_stand_davor(bs, anlage):
    anlage.melden(80, "min", True, 1.4)
    heute, verbrauch = tag(80).date(), anlage.verbrauch(80)
    angaben = bs.befund(anlage.lager, verbrauch, heute).angaben
    assert (angaben["voll"], angaben["voll_seit"]) == (5.0, "2026-03-01")
    angaben = bs.befund(anlage.lager | {"voll": 6.0}, verbrauch, heute).angaben
    assert (angaben["voll"], angaben["voll_seit"]) == (6.0, None)


def test_nach_min_ohne_stand_davor_gibt_es_keinen_balken(bs):
    a = Anlage(bs)
    a.melden(1, "min", False, 0.5)
    a.melden(2, "min", True, 0.5)
    angaben = bs.befund(a.lager, a.verbrauch(2), tag(2).date()).angaben
    assert (angaben["bestand"], angaben["voll"]) == (0.5, None)


# „Max“


@pytest.fixture
def voll(anlage):
    """„Max“ löst am Tag 80 beim Einblasen aus; gerechnet lag noch 1 t im Lager."""
    anlage.melden(79.9, "max", False, 6.0)
    anlage.melden(80, "max", True, 6.0)
    return anlage


def test_max_heisst_voll_ohne_eintrag(voll):
    assert voll.bestand(80) == 6.0
    assert len(voll.lager["lieferungen"]) == 1


def test_max_zaehlt_nach_kurzem_abfall_nicht_noch_einmal(voll):
    voll.melden(84, "max", False, 6.0)
    voll.melden(84.1, "max", True, 6.0)
    assert voll.bestand(84) == pytest.approx(6.0 - 4 * JE_TAG)
    # Nach einem Tag ohne „voll“ kam eine neue Lieferung.
    voll.melden(85, "max", False, 6.0)
    voll.melden(86, "max", True, 6.0)
    assert voll.bestand(86) == 6.0


def test_max_beim_zuordnen_ersetzt_nicht_das_erste_gemeldete(anlage):
    """Der erste Zustand setzt keinen Bestand, also zählt „Max“ auch bald nach dem Freiwerden."""
    anlage.melden(80, "max", True, 6.0)
    anlage.melden(80.5, "max", False, 6.0)
    assert anlage.bestand(80) == pytest.approx(1.0)
    anlage.melden(81, "max", True, 6.0)
    assert anlage.bestand(81) == 6.0
    anlage.melden(84, "max", False, 6.0)
    anlage.melden(84.1, "max", True, 6.0)
    assert anlage.bestand(84) == pytest.approx(6.0 - 3 * JE_TAG)


@pytest.mark.parametrize("eingetragen", [80, 82])
def test_die_lieferung_zu_max_zaehlt_nicht_noch_einmal(bs, voll, eingetragen):
    voll.liefern(eingetragen, 5.0, liefertag=80)
    assert voll.bestand(84) == pytest.approx(6.0 - 4 * JE_TAG)
    assert len(bs.lieferliste(voll.lager)) == 2


def test_ein_rest_zur_lieferung_lernt_gegen_den_stand_vor_max(voll):
    voll.liefern(80, 5.0, rest=1.4)
    assert voll.lager["korrekturen"] == [0.9]
    assert voll.bestand(80) == 6.0


def test_max_begrenzt_eine_am_tag_danach_eingetragene_lieferung(bs, voll):
    voll.liefern(81, 5.0)
    assert voll.bestand(81) == 6.0
    ohne = bs.lieferung_bearbeiten(voll.lager, 1, None)
    assert bs.bestand(ohne, voll.verbrauch(81)) == pytest.approx(6.0 - JE_TAG)


def test_eine_spaetere_lieferung_zaehlt_nach_max_dazu(bs, voll):
    voll.liefern(80, 5.0)
    voll.liefern(180, 3.0)
    assert voll.bestand(180) == pytest.approx(4.0)
    # Was vor „Max“ geliefert wurde, ändert den Vorrat danach nicht mehr.
    ohne = bs.lieferung_bearbeiten(voll.lager, 0, None)
    assert bs.bestand(ohne, voll.verbrauch(180)) == pytest.approx(4.0)


def test_min_lernt_ab_max(voll):
    voll.liefern(80, 5.0)
    voll.melden(80.5, "min", False, 1.0)
    voll.melden(159.6, "min", False, 1.0)
    voll.melden(160, "min", True, 1.6)
    # 4,4 t seit „voll“, gerechnet 4,0 t.
    assert voll.lager["korrekturen"] == [1.1]
    assert voll.bestand(160) == 1.6


# Messender Sensor


def messen(ls, a: Anlage, nr: float, wert: float) -> None:
    a.lager = ls.messen(a.lager, wert, tag(nr))


def test_ein_messwert_genuegt_ohne_lieferung(bs, ls):
    a = Anlage(bs)
    assert a.vorrat(10) is None
    messen(ls, a, 10, 3.2)
    assert a.vorrat(10) == 3.2
    assert a.bestand(10) is None
    befund = bs.befund(a.lager, a.verbrauch(10), tag(10).date())
    assert befund.angaben["bestand"] == 3.2
    assert befund.angaben["gemessen"] == {"zeit": tag(10).isoformat(), "veraltet": False}


def test_ein_messwert_aendert_die_rechnung_nicht(bs, ls, anlage):
    vorher = anlage.bestand(40)
    messen(ls, anlage, 40, 2.0)
    assert (anlage.vorrat(40), anlage.bestand(40)) == (2.0, vorher)
    assert anlage.lager["korrekturen"] == []


def test_nach_drei_tagen_rechnet_der_vorrat_weiter(bs, ls):
    a = Anlage(bs)
    messen(ls, a, 10, 3.2)
    assert a.vorrat(13) == 3.2
    assert a.vorrat(14) == pytest.approx(3.2 - 4 * JE_TAG)
    befund = bs.befund(a.lager, a.verbrauch(14), tag(14).date())
    assert befund.angaben["gemessen"]["veraltet"] is True


def test_max_gilt_statt_eines_veralteten_messwerts(bs, ls):
    a = Anlage(bs)
    messen(ls, a, 0, 1.0)
    a.melden(0, "max", False, 6.0)
    a.melden(10, "max", True, 6.0)
    assert a.vorrat(12) == pytest.approx(6.0 - 2 * JE_TAG)
    angaben = bs.befund(a.lager, a.verbrauch(12), tag(12).date()).angaben
    assert vorrat_laut_vorschau(angaben, 0) == 5.9
    # Auch eine Lieferung danach geht vom vollen Lager aus.
    assert angaben["lieferstand"]["davor"] == pytest.approx(5.9)
    a.liefern(30, 0.5)
    assert a.bestand(30) == pytest.approx(6.0 - 20 * JE_TAG + 0.5)
    messen(ls, a, 31, 5.0)
    assert a.vorrat(31) == 5.0


def test_ein_ausreisser_aendert_den_vorrat_nicht(bs, ls):
    a = Anlage(bs)
    for stunde, wert in enumerate([3.0, 3.0, 5.5, 3.0, 2.9]):
        messen(ls, a, 10 + stunde / 24, wert)
    assert a.vorrat(10) == 3.0


def test_seltene_messung_nimmt_die_letzten_drei_werte(bs, ls):
    a = Anlage(bs)
    for nr, wert in enumerate([4.0, 3.0, 5.5, 2.9]):
        messen(ls, a, 10 + nr, wert)
    assert a.vorrat(13) == 3.0


@pytest.mark.parametrize(
    ("abstand", "werte"),
    [(30, [4.0, 3.0, 2.0]), (7, [2.55, 2.2, 1.85]), (0.1, [4.0, 2.0])],
    ids=["monatlich", "woechentlich", "zweimal"],
)
def test_wenige_werte_zeigen_den_letzten(bs, ls, abstand, werte):
    a = Anlage(bs)
    for nr, wert in enumerate(werte):
        messen(ls, a, 10 + nr * abstand, wert)
    assert a.vorrat(10 + (len(werte) - 1) * abstand) == werte[-1]


def test_die_reihe_bleibt_kurz(bs, ls):
    a = Anlage(bs)
    for minute in range(0, 5 * 24 * 60, 10):
        messen(ls, a, 10 + minute / 1440, 3.0)
    assert len(a.lager["gemessen"]) <= 74


def test_lieferung_bei_messendem_sensor_zaehlt_nach_dem_ausfall_einmal(bs, ls):
    a = Anlage(bs)
    messen(ls, a, 9, 1.0)
    # Am Liefertag sieht der Sensor die Lieferung schon, bevor sie eingetragen ist.
    messen(ls, a, 10, 6.0)
    a.liefern(10, 5.0)
    neu = 1.0 + 5.0 - JE_TAG
    # Aus `bestand()` kommt auch `43/77` Warnlevel Lagerraum.
    assert a.bestand(10) == pytest.approx(neu)
    assert a.vorrat(10) == pytest.approx(neu)
    assert a.vorrat(20) == pytest.approx(neu - 10 * JE_TAG)


def test_eine_lieferung_am_ersten_tag_des_sensors_zaehlt_zum_messwert(bs, ls):
    a = Anlage(bs)
    messen(ls, a, 10, 2.1)
    lieferstand = bs.befund(a.lager, a.verbrauch(10), tag(10).date()).angaben["lieferstand"]
    assert lieferstand["davor"] == 2.1
    a.liefern(10, 1.0)
    assert a.vorrat(10) == a.bestand(10) == pytest.approx(3.1)


def test_ein_messwert_von_vor_der_lieferung_kommt_nicht_zurueck(bs, ls):
    a = Anlage(bs)
    messen(ls, a, 10, 1.0)
    a.liefern(10, 5.0)
    messen(ls, a, 10, 1.0)
    assert a.vorrat(10) == a.bestand(10)
    messen(ls, a, 10.2, 6.1)
    assert a.vorrat(10) == 6.1


def test_eine_schon_gemessene_lieferung_mit_heutigem_datum_zaehlt_einmal(bs, ls):
    """Der Wagen kam vor zwei Tagen; aus der Rechnung kommt `43/77` Warnlevel Lagerraum."""
    a = Anlage(bs)
    for nr, wert in ((9, 1.0), (10, 5.95), (11, 5.9), (12, 5.9)):
        messen(ls, a, nr, wert)
    angaben = bs.befund(a.lager, a.verbrauch(12), tag(12).date()).angaben
    assert angaben["lieferstand"]["anstieg"] == 4.9
    a.liefern(12, 5.0)
    assert a.bestand(12) == pytest.approx(5.9 - JE_TAG)
    a.lager = bs.lieferung_bearbeiten(a.lager, 0, None)
    assert a.bestand(12) == pytest.approx(5.9 - JE_TAG)


def test_ein_gemessener_stand_steigt_hoechstens_auf_voll(bs, ls):
    a = Anlage(bs, voll=6.0)
    messen(ls, a, 11, 5.9)
    a.liefern(12, 5.0)
    assert a.bestand(12) == a.vorrat(12) == 6.0
    a.lager = bs.lieferung_bearbeiten(a.lager, 0, None)
    assert a.bestand(12) == pytest.approx(5.9 - JE_TAG)


def test_eine_spaeter_eingetragene_lieferung_laesst_neuere_messwerte_stehen(bs, ls):
    a = Anlage(bs)
    for nr, wert in ((9, 1.0), (10, 1.0), (11, 6.0)):
        messen(ls, a, nr, wert)
    a.liefern(12, 5.0, liefertag=10)
    assert a.vorrat(12) == 6.0
    # Der Messwert von Tag 11 hat die Lieferung gesehen; dazu kommt der Verbrauch eines Tages.
    assert a.bestand(12) == pytest.approx(6.0 - JE_TAG)


# Umrechnung


@pytest.mark.parametrize(
    ("wert", "einheit", "art", "ergebnis"),
    [
        ("50", "%", "pellets", 3.0),
        ("2500", "kg", "pellets", 2.5),
        (2.5, "t", "pellets", 2.5),
        (50, "%", "hackgut", 3.0),
        (12, "Srm", "hackgut", 12.0),
        (12, "m³", "hackgut", 12.0),
        (976, "kg", "scheitholz", 2.0),
        (2, "Rm", "scheitholz", 2.0),
        (0, "%", "pellets", 0.0),
        (100, "%", "pellets", 6.0),
        (900, "kg", "hackgut", None),
        (120, "cm", "pellets", None),
        (120, None, "pellets", None),
        (-1, "%", "pellets", None),
        (101, "%", "pellets", None),
        (-5, "kg", "pellets", None),
        ("unavailable", "kg", "pellets", None),
        ("nan", "kg", "pellets", None),
        (None, "kg", "pellets", None),
    ],
)
def test_umrechnung_in_die_lagereinheit(ls, wert, einheit, art, ergebnis):
    assert ls.umrechnen(wert, einheit, art, voll=6.0) == ergebnis


def test_prozent_ohne_vollen_bestand_ergibt_nichts(ls):
    assert ls.umrechnen(50, "%", "pellets", voll=None) is None
    assert ls.umrechnen(50, "%", "pellets", voll=0) is None


# Archiv


def test_das_archiv_behaelt_den_verbrauch_seit_dem_letzten_messwert(bs, ls):
    archiv = load_standalone("befund.archiv").Archiv()
    a = Anlage(bs)
    messen(ls, a, 0, 6.0)
    archiv.lager_setzen("/1/60/0", a.lager)
    archiv.zaehler_setzen("/1/60/0", "2026-03-02", 1.0)
    archiv.kuerzen(date(2027, 12, 1))
    assert "2026-03-02" in archiv.zaehler("/1/60/0")


def test_ohne_vorrat_kuerzt_das_archiv_wie_bisher():
    archiv = load_standalone("befund.archiv").Archiv()
    archiv.zaehler_setzen("/1/60/0", "2026-03-02", 1.0)
    archiv.kuerzen(date(2027, 12, 1))
    assert archiv.zaehler("/1/60/0") == {}


def test_sensorfelder_ueberstehen_speichern_und_laden(ls, voll):
    archiv_modul = load_standalone("befund.archiv")
    messen(ls, voll, 80, 5.9)
    archiv = archiv_modul.Archiv()
    archiv.lager_setzen("/1/60/0", voll.lager)
    assert archiv_modul.Archiv.aus_dict(archiv.als_dict()).lager("/1/60/0") == voll.lager


# --- Angaben für die Vorschau im Fenster „Vorrat“ ---


def vorrat_laut_vorschau(angaben: dict, prozent: float) -> float:
    a = angaben["anpassung"]
    return round(max(a["gebucht"] - a["verbraucht"] * (1 + prozent / 100), 0), 2)


@pytest.mark.parametrize(("heute", "prozent"), [(11, 50), (16, 0), (16, 50)])
def test_die_vorschau_der_anpassung_trifft_den_vorrat(bs, ls, anlage, heute, prozent):
    messen(ls, anlage, 10, 3.0)
    davor = bs.befund(anlage.lager, anlage.verbrauch(heute), tag(heute).date()).angaben
    anlage.lager = bs.mit_anpassung(anlage.lager, prozent)
    danach = bs.befund(anlage.lager, anlage.verbrauch(heute), tag(heute).date()).angaben
    assert vorrat_laut_vorschau(davor, prozent) == round(danach["bestand"], 2)


def test_die_vorschau_der_lieferung_zaehlt_ab_dem_messwert_vom_vortag(bs, ls, anlage):
    messen(ls, anlage, 9, 1.0)
    messen(ls, anlage, 10, 5.0)
    messen(ls, anlage, 10.1, 5.0)
    stand = bs.befund(anlage.lager, anlage.verbrauch(10), tag(10).date()).angaben["lieferstand"]
    grenzen = [tag(nr).date().isoformat() for nr in (8, 9, 10)]
    assert stand == {"fest_bis": grenzen[1], "davor": 0.95, "grenzen": grenzen}
    anlage.liefern(10, 4.0)
    assert anlage.vorrat(10) == 4.95


def test_eine_lieferung_vor_min_oder_bis_max_laesst_den_vorrat(bs, anlage, voll):
    angaben = bs.befund(voll.lager, voll.verbrauch(12), tag(12).date()).angaben
    assert angaben["lieferstand"]["fest_bis"] == voll.lager["max"]["seit"]
    assert angaben["lieferstand"]["hoechstens"] == voll.lager["max"]["bestand"]


def test_ohne_sensor_fehlt_der_lieferstand(bs):
    lager = Anlage(bs)
    lager.liefern(0, 4.0)
    angaben = bs.befund(lager.lager, lager.verbrauch(5), tag(5).date()).angaben
    assert not {"lieferstand", "gemessen", "einheit_fremd", "lieferung_fehlt"} & set(angaben)
    assert angaben["anpassung"] == {"prozent": 0, "gebucht": 4.0, "verbraucht": 0.25}


# Was „Min“ gelernt hat, passt zu den Eintragungen davor


def gelernt(bs, menge: float, nr: float, unten: float = 0.5) -> Anlage:
    """`menge` am Start, „Min“ am Tag `nr` mit `unten`."""
    a = Anlage(bs)
    a.liefern(0, menge)
    a.melden(0, "min", False, unten)
    a.melden(nr - 0.5, "min", False, unten)
    a.melden(nr, "min", True, unten)
    return a


def test_eine_nachgetragene_lieferung_vor_min_berichtigt_das_gelernte(bs):
    a = gelernt(bs, 3.0, 80)
    assert a.lager["korrekturen"] == [0.625]
    a.liefern(81, 3.0, liefertag=30)
    # 5,5 t verbraucht, gerechnet 4,0 t.
    assert a.lager["korrekturen"] == [1.375]
    assert a.bestand(80) == 0.5
    a.lager = bs.lieferung_bearbeiten(a.lager, 1, None)
    assert a.lager["korrekturen"] == [0.625]


def test_eine_geaenderte_oder_geloeschte_lieferung_berichtigt_das_gelernte(bs):
    a = gelernt(bs, 5.0, 60)
    assert a.lager["korrekturen"] == [1.5]
    berichtigt = bs.lieferung_bearbeiten(a.lager, 0, {"menge": 3.5})
    assert berichtigt["korrekturen"] == [1.0]
    assert bs.bestand(berichtigt, roh(60)) == 0.5
    # Ohne Lieferung ist nichts gelernt; wieder eingetragen zählt sie.
    a.lager = bs.lieferung_bearbeiten(a.lager, 0, None)
    assert a.lager["korrekturen"] == []
    a.liefern(61, 3.5, liefertag=0)
    assert a.lager["korrekturen"] == [1.0]


def test_nachgetragen_vor_einer_spaeteren_lieferung_zaehlt_nur_der_rest(bs):
    a = Anlage(bs)
    a.liefern(0, 3.0)
    a.melden(0, "min", False, 0.5)
    # Gerechnet fehlen am Tag 90 schon 1,5 t.
    a.liefern(90, 3.0)
    a.melden(129.5, "min", False, 0.5)
    a.melden(130, "min", True, 0.5)
    assert a.lager["korrekturen"] == [1.25]
    a.liefern(131, 3.0, liefertag=20)
    # Am Tag 90 lagen 1,5 t, mit der Lieferung 4,5 t; 4,0 t verbraucht statt 2,0 t.
    assert a.lager["korrekturen"] == [2.0]
    assert [e["menge"] for e in a.lager["lieferungen"]] == [3.0, 3.0, 3.0, 0.0]


def test_ein_gezaehlter_bestand_vor_min_haelt_das_gelernte(bs):
    a = Anlage(bs)
    a.liefern(0, 3.0)
    a.melden(0, "min", False, 0.5)
    a.liefern(50, 0.0, rest=3.0)
    a.melden(99.5, "min", False, 0.5)
    a.melden(100, "min", True, 0.5)
    vorher = a.lager["korrekturen"]
    a.liefern(101, 3.0, liefertag=30)
    assert a.lager["korrekturen"] == vorher == [1.0]


def test_die_fehlende_lieferung_macht_das_zweite_min_lernbar(anlage):
    anlage.melden(80, "min", True, 1.4)
    anlage.melden(80.5, "min", False, 1.4)
    anlage.melden(179.5, "min", False, 1.4)
    anlage.melden(180, "min", True, 1.4)
    assert anlage.lager["korrekturen"] == [0.9]
    anlage.liefern(181, 5.0, liefertag=81)
    assert anlage.lager["korrekturen"] == [0.9, 1.0]


@pytest.mark.parametrize("gezaehlt", [None, 1.0])
def test_ohne_das_falsche_erste_min_fehlt_keine_lieferung(bs, anlage, gezaehlt):
    anlage.melden(39.5, "min", False, 1.0)
    anlage.melden(40, "min", True, 1.0)
    if gezaehlt:
        anlage.liefern(41, 0.0, rest=gezaehlt)
    anlage.melden(41.5, "min", False, 1.0)
    anlage.melden(69.5, "min", False, 1.0)
    anlage.melden(70, "min", True, 1.0)
    assert anlage.lager["lieferungen"][-1]["lieferung_fehlt"] is True
    _min_loeschen(bs, anlage)
    angaben = bs.befund(anlage.lager, anlage.verbrauch(70), tag(70).date()).angaben
    assert "lieferung_fehlt" not in angaben and anlage.bestand(70) == 1.0
    # 4,0 t seit der Lieferung, gerechnet 3,5 t; ein gezählter Bestand dazwischen beginnt neu.
    erwartet = [] if gezaehlt else [pytest.approx(4.0 / 3.5, abs=0.001)]
    assert anlage.lager["korrekturen"] == erwartet
    if not gezaehlt:
        _min_loeschen(bs, anlage)
        assert anlage.bestand(70) == pytest.approx(1.5)


def test_steht_davor_noch_ein_min_fehlt_die_lieferung_weiter(bs, anlage):
    for nr in (40, 50, 60):
        anlage.melden(nr - 9, "min", False, 1.0)
        anlage.melden(nr - 0.5, "min", False, 1.0)
        anlage.melden(nr, "min", True, 1.0)
    anlage.lager = bs.lieferung_bearbeiten(anlage.lager, 2, None)
    assert [e.get("lieferung_fehlt") for e in anlage.lager["lieferungen"]] == [None, None, True]
    assert anlage.lager["korrekturen"] == [2.0]


def test_eine_verdraengte_korrektur_kommt_beim_loeschen_zurueck(bs):
    a = Anlage(bs)
    a.liefern(0, 5.0)
    a.melden(0, "min", False, 1.0)
    for nr, unten in ((80, 1.4), (160, 1.3), (240, 1.2)):
        a.melden(nr - 0.5, "min", False, unten)
        a.melden(nr, "min", True, unten)
        a.melden(nr + 0.5, "min", False, unten)
        if nr < 240:
            a.liefern(nr + 2, 5.0)
    # Ohne Lieferung dazwischen lernt das vierte „Min“ nichts.
    a.melden(319.5, "min", False, 1.0)
    a.melden(320, "min", True, 1.0)
    davor = a.lager["korrekturen"]
    assert len(davor) == 3 and a.lager["lieferungen"][-1]["gemessen"] == "min"
    a.liefern(321, 4.0, liefertag=241)
    danach = a.lager["korrekturen"]
    assert danach[:2] == davor[1:] and len(danach) == 3
    platz = next(nr for nr, e in enumerate(a.lager["lieferungen"]) if e["menge"] == 4.0)
    assert bs.lieferung_bearbeiten(a.lager, platz, None)["korrekturen"] == davor


def test_nach_langer_luecke_lernt_auch_der_nachtrag_nichts(bs):
    a = Anlage(bs)
    a.liefern(0, 3.0)
    a.melden(0, "min", False, 0.5)
    a.melden(80, "min", True, 0.5)
    a.liefern(81, 3.0, liefertag=30)
    assert a.lager["korrekturen"] == []


@pytest.mark.parametrize("prozent", [0, 50, 62])
def test_eine_anpassung_von_hand_bleibt_beim_nachtragen(bs, prozent):
    a = gelernt(bs, 5.0, 60)
    a.lager = bs.mit_anpassung(a.lager, prozent)
    von_hand = a.lager["korrekturen"]
    a.liefern(61, 1.0, liefertag=30)
    assert a.lager["korrekturen"] == von_hand
    for neu in ({"menge": 3.5}, None):
        assert bs.lieferung_bearbeiten(a.lager, 0, neu)["korrekturen"] == von_hand


def test_nach_der_anpassung_gelerntes_wird_berichtigt_die_anpassung_bleibt(bs):
    a = gelernt(bs, 5.0, 60)
    a.lager = bs.mit_anpassung(a.lager, 20)
    a.liefern(61, 5.0)
    a.melden(61.5, "min", False, 0.5)
    a.melden(160.5, "min", False, 0.5)
    a.melden(161, "min", True, 0.5)
    assert a.lager["korrekturen"][0] == 1.2 and len(a.lager["korrekturen"]) == 2
    a.liefern(162, 1.0, liefertag=100)
    [von_hand, neu] = a.lager["korrekturen"]
    # Gebucht waren 0,5 t minus einen Tag plus 5 t, dazu 1 t; gerechnet 5,0 t.
    assert (von_hand, neu) == (1.2, pytest.approx((5.44 + 1.0 - 0.5) / 5, abs=0.001))


def test_ein_alter_stand_bleibt_beim_nachtragen_unveraendert(bs):
    """Ohne Sensor und ohne die neuen Felder ändert ein Nachtrag nichts am Gelernten."""
    a = Anlage(bs)
    a.liefern(0, 5.0)
    a.liefern(60, 0.0, rest=0.5)
    assert a.lager["korrekturen"] == [1.5]
    for neu in ({"menge": 3.5}, None):
        assert bs.lieferung_bearbeiten(a.lager, 0, neu)["korrekturen"] == [1.5]
    a.liefern(61, 3.0, liefertag=30)
    assert a.lager["korrekturen"] == [1.5]
    assert a.bestand(61) == pytest.approx(0.5 - 1.5 * JE_TAG + 3.0)


@pytest.mark.parametrize(("liefertag", "erwartet"), [(79, [1.1]), (100, [1.85])])
def test_max_zwischen_lieferung_und_min_trennt_was_es_sah(bs, voll, liefertag, erwartet):
    voll.liefern(80, 5.0)
    voll.melden(80.5, "min", False, 1.0)
    voll.melden(159.6, "min", False, 1.0)
    voll.melden(160, "min", True, 1.6)
    assert voll.lager["korrekturen"] == [1.1]
    # Die Lieferung zu „Max“ ändern zählt nicht, der Stand war gemessen.
    assert bs.lieferung_bearbeiten(voll.lager, 1, {"menge": 4.0})["korrekturen"] == [1.1]
    voll.liefern(161, 3.0, liefertag=liefertag)
    assert voll.lager["korrekturen"] == erwartet


# Lieferung und Sensor am selben Tag, später eingetragen, wieder gelöscht


def test_ein_neuerer_messwert_ersetzt_die_rechnung_einer_spaeter_eingetragenen_lieferung(bs, ls):
    a = Anlage(bs)
    for stunde in range(48):
        messen(ls, a, 10.25 + stunde / 24, 5.5 - stunde / 24 * JE_TAG)
    a.liefern(12, 4.0, liefertag=10)
    # In der Rechnung steht, was auf `43/77` Warnlevel Lagerraum geht.
    assert a.bestand(12) == a.vorrat(12) > 5.4
    # Der Stand nach der Lieferung ist gemessen; Menge und Löschen ändern ihn nicht.
    for neu in ({"menge": 3.0}, None):
        assert bs.bestand(bs.lieferung_bearbeiten(a.lager, 0, neu), roh(12)) == a.bestand(12)


@pytest.mark.parametrize("eingetragen", [49, 48])
def test_min_vor_dem_wagen_der_eingetragenen_lieferung_bucht_nicht(bs, eingetragen):
    a = Anlage(bs)
    a.liefern(0, 3.0)
    a.melden(0, "min", False, 0.5)
    a.liefern(eingetragen, 4.0)
    a.melden(49.1, "min", True, 0.5)
    assert a.bestand(49) == pytest.approx(4.55)
    a.melden(49.3, "min", False, 0.5)
    assert a.bestand(109) == pytest.approx(1.55)
    # Beim nächsten Mal zählt „Min“ wieder und lernt.
    a.melden(128.5, "min", False, 0.5)
    a.melden(129, "min", True, 0.5)
    assert a.bestand(129) == 0.5
    assert a.lager["korrekturen"] == [pytest.approx(4.05 / 4.0, abs=0.001)]
    angaben = bs.befund(a.lager, a.verbrauch(129), tag(129).date()).angaben
    assert "lieferung_fehlt" not in angaben


@pytest.mark.parametrize("menge", [3.0, 0.5])
def test_die_einzige_lieferung_nach_max_laesst_sich_zuruecknehmen(bs, menge):
    a = Anlage(bs)
    a.melden(0, "max", False, 5.0)
    a.melden(1, "max", True, 5.0)
    # Auch beim zweiten Versuch gilt der Stand des Sensors.
    for _ in range(2):
        a.liefern(21, menge)
        assert a.bestand(21) == min(4.0 + menge, 5.0)
        a.lager = bs.lieferung_bearbeiten(a.lager, 0, None)
        assert a.bestand(21) == 4.0


def test_loeschen_holt_kein_altes_max_ueber_ein_neueres(bs):
    a = Anlage(bs)
    a.melden(0, "max", False, 6.0)
    a.melden(1, "max", True, 6.0)
    a.melden(5, "max", False, 6.0)
    a.liefern(81, 4.0)
    assert a.bestand(81) == 6.0
    a.melden(81, "max", True, 6.0)
    a.lager = bs.lieferung_bearbeiten(a.lager, 0, None)
    assert a.bestand(81) == 6.0


@pytest.mark.parametrize("nachgetragen", [90, 110])
def test_ein_nachtrag_vor_gerechnetem_voll_laesst_sich_zuruecknehmen(bs, nachgetragen):
    a = Anlage(bs)
    a.melden(0, "max", False, 6.0)
    a.melden(1, "max", True, 6.0)
    a.liefern(80, 5.0)
    assert a.lager["max"]["gerechnet"] is True
    vorher = a.bestand(nachgetragen)
    a.liefern(nachgetragen, 4.0, liefertag=70)
    assert a.bestand(nachgetragen) == vorher
    a.lager = bs.lieferung_bearbeiten(a.lager, 1, None)
    assert a.bestand(nachgetragen) == vorher


def test_max_gilt_nicht_mehr_wenn_daran_vorbei_gebucht_wurde(bs):
    a = Anlage(bs)
    a.melden(0, "max", False, 5.0)
    a.melden(1, "max", True, 5.0)
    a.liefern(2, 2.0, liefertag=1)
    assert bs.gueltig(a.lager)["max"]["bestand"] == 5.0
    # So bucht eine Fassung ohne „Max“ einen gezählten Bestand.
    alt = a.lager | {"bestand": 2.0, "seit": tag(32).date().isoformat(), "lieferung_zaehler": 2}
    assert bs.bestand(bs.gueltig(alt), roh(32)) == 2.0


@pytest.mark.parametrize(
    ("seit", "jetzt", "reicht"),
    [
        # 01:57 bis 03:02 Uhr sind fünf Minuten, 02:55 bis 02:10 Uhr eine Viertelstunde.
        ("2026-03-29T00:57+00:00", "2026-03-29T01:02+00:00", False),
        ("2026-03-29T00:57+00:00", "2026-03-29T01:07+00:00", True),
        ("2026-10-25T00:55+00:00", "2026-10-25T01:10+00:00", True),
    ],
)
def test_die_zehn_minuten_zaehlen_ueber_die_zeitumstellung(ls, seit, jetzt, reicht):
    from zoneinfo import ZoneInfo

    wien = ZoneInfo("Europe/Vienna")
    von, bis = (datetime.fromisoformat(z).astimezone(wien) for z in (seit, jetzt))
    merker, _ = ls.bewerten(None, True, "binary_sensor.lager:an", von, bis)
    assert (merker is not None) is reicht


def test_ein_bestaetigter_bestand_nimmt_die_frage_nach_der_lieferung_weg(bs, anlage):
    anlage.melden(80, "min", True, 1.4)
    anlage.melden(80.5, "min", False, 1.4)
    anlage.melden(100, "min", False, 1.4)
    anlage.melden(100.5, "min", True, 1.4)
    davor = bs.befund(anlage.lager, anlage.verbrauch(100), tag(100).date()).angaben
    # „Vorrat anpassen“ mit dem angezeigten Bestand.
    anlage.liefern(101, 0.0, rest=davor["bestand"])
    danach = bs.befund(anlage.lager, anlage.verbrauch(101), tag(101).date()).angaben
    assert davor["lieferung_fehlt"] is True and "lieferung_fehlt" not in danach
    assert (danach["bestand"], danach["korrektur"]) == (davor["bestand"], davor["korrektur"])
    assert davor["lieferstand"]["min_bis"] == tag(100).date().isoformat()
