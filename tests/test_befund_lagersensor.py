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
            roh(nr),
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
        anlage.lager, "min", True, "binary_sensor.anderer", tag(80), tag(80.5), 1.0, roh(80)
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


def test_min_steht_nicht_in_der_lieferliste(bs, anlage):
    anlage.melden(80, "min", True, 1.4)
    assert [e["menge"] for e in bs.lieferliste(anlage.lager)] == [5.0]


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


def test_die_reihe_bleibt_kurz(bs, ls):
    a = Anlage(bs)
    for minute in range(0, 5 * 24 * 60, 10):
        messen(ls, a, 10 + minute / 1440, 3.0)
    assert len(a.lager["gemessen"]) <= 50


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


def test_ein_messwert_von_vor_der_lieferung_kommt_nicht_zurueck(bs, ls):
    a = Anlage(bs)
    messen(ls, a, 10, 1.0)
    a.liefern(10, 5.0)
    messen(ls, a, 10, 1.0)
    assert a.vorrat(10) == a.bestand(10)
    messen(ls, a, 10.2, 6.1)
    assert a.vorrat(10) == 6.1


def test_eine_spaeter_eingetragene_lieferung_laesst_neuere_messwerte_stehen(bs, ls):
    a = Anlage(bs)
    for nr, wert in ((9, 1.0), (10, 1.0), (11, 6.0)):
        messen(ls, a, nr, wert)
    a.liefern(12, 5.0, liefertag=10)
    assert a.vorrat(12) == 6.0
    assert a.bestand(12) == pytest.approx(6.0 - 3 * JE_TAG)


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
    assert stand == {"fest_bis": tag(9).date().isoformat(), "davor": 0.95}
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
