"""Archiv des Befunds: 5-Minuten-Werte zu Stunden, Stunden zu Tagen, Kürzen und Nachtragen."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def a():
    load_standalone("befund")
    return load_standalone("befund.archiv")


def werte(at=10.0, vl=45.0, vi=44.0, raum=21.0, ziel=21.0, eingriff=False):
    return {
        "at": at,
        "vl": vl,
        "vi": vi,
        "soll": 21.0,
        "eingriff": eingriff,
        "raeume": {"climate.a": [raum, ziel]},
    }


def test_stunde_entsteht_mit_der_naechsten(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 10, 0)
    for m in range(0, 60, 5):
        archiv.messen("hk", t + timedelta(minutes=m), werte(at=10.0 + m / 60))
    assert archiv.stunden("hk") == []
    archiv.messen("hk", t + timedelta(hours=1), werte(eingriff=True))
    stunde = archiv.stunden("hk")[0]
    assert stunde["zeit"] == "2026-10-01 10"
    assert stunde["at"] == pytest.approx(10.46, abs=0.01)
    assert stunde["raeume"]["climate.a"] == [21.0, 21.0]
    assert stunde["eingriff"] is False


def test_tag_entsteht_mit_dem_naechsten(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        heizt = 6 <= h < 22
        vi = 40.0 if h in (6, 7, 8, 12) else 45.0
        archiv.messen("hk", t + timedelta(hours=h), werte(vl=45.0 if heizt else 0.0, vi=vi))
    tag = archiv.tage_heizkreis("hk")[0]
    assert tag["datum"] == "2026-10-01"
    assert tag["heizh"] == 16
    assert tag["unter"] == 4
    assert tag["folge"] == 3


def test_frostschutz_soll_ist_keine_heizstunde(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        vl = 45.0 if 6 <= h < 22 else 5.0
        archiv.messen("hk", t + timedelta(hours=h), werte(vl=vl, vi=20.0 if vl > 5 else 0.5))
    tag = archiv.tage_heizkreis("hk")[0]
    assert tag["heizh"] == 16
    assert tag["unter"] == 16


def test_aelteres_archiv_zaehlt_gespeicherte_tage_neu(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        archiv.messen("hk", t + timedelta(hours=h), werte(vl=45.0 if 6 <= h < 22 else 5.0))
    roh = archiv.als_dict() | {"fassung": 2}
    roh["tage_hk"]["hk"]["2026-10-01"]["heizh"] = 24
    assert a.Archiv.aus_dict(roh).tage_heizkreis("hk")[0]["heizh"] == 16
    assert a.Archiv.aus_dict(roh | {"fassung": a.FASSUNG}).tage_heizkreis("hk")[0]["heizh"] == 24


def test_kessel_zaehler_und_energie(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        kw = 20.0 if 12 <= h < 14 else 0.0
        archiv.messen_kessel(
            "k", t + timedelta(hours=h), {"starts": 100.0 + (h >= 12), "bh": 50.0, "kw": kw}
        )
    tag = archiv.tage_kessel("k", {"2026-10-01": 11.0})[0]
    assert tag["starts"] == 101.0
    assert tag["kwh"] == pytest.approx(40.0)
    assert tag["at"] == 11.0


def test_kesseltag_mit_alarmcode_traegt_die_stoerung(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(49):
        werte_k = {"starts": 100.0, "bh": 50.0, "kw": 0.0, "stoerung": h == 5}
        archiv.messen_kessel("k", t + timedelta(hours=h), werte_k)
    tage = archiv.tage_kessel("k", {})
    assert [tag.get("stoerung", False) for tag in tage] == [True, False]


def test_speichern_und_laden(a):
    archiv = a.Archiv()
    archiv.messen("hk", datetime(2026, 10, 1, 10, 0), werte())
    archiv.messen("hk", datetime(2026, 10, 1, 11, 0), werte())
    archiv.nachgerechnet = {"stunden": 2, "abgas": 1}
    wieder = a.Archiv.aus_dict(archiv.als_dict())
    assert wieder.stunden("hk") == archiv.stunden("hk")
    assert wieder.nachgerechnet == {"stunden": 2, "abgas": 1}


def test_ein_gemeinsamer_nachrechenstand_gilt_fuer_jeden_teil(a):
    archiv = a.Archiv.aus_dict({"nachgerechnet": 5})
    assert archiv.nachgerechnet == {teil: 5 for teil in a.NACHRECHNEN_TEILE}


def test_kuerzen_behaelt_tage(a):
    archiv = a.Archiv()
    t = datetime(2026, 1, 1, 0, 0)
    for h in range(25):
        archiv.messen("hk", t + timedelta(hours=h), werte())
    archiv.kuerzen(date(2026, 6, 1))
    assert archiv.stunden("hk") == []
    assert len(archiv.tage_heizkreis("hk")) == 1


def test_nachtragen_ueberschreibt_nicht(a):
    archiv = a.Archiv()
    archiv.messen("hk", datetime(2026, 10, 1, 10, 0), werte(at=5.0))
    archiv.messen("hk", datetime(2026, 10, 1, 11, 0), werte(at=5.0))
    neu = archiv.nachtragen("hk", {"2026-10-01 10": {"at": 9.0}, "2026-10-01 09": {"at": 8.0}})
    assert neu == 1
    assert [s["at"] for s in archiv.stunden("hk")] == [8.0, 5.0]


def test_nachtragen_bildet_vergangene_tage(a):
    archiv = a.Archiv()
    stunden = {f"2026-09-30 {h:02d}": {"at": 12.0, "vl": 40.0 if h > 5 else 0.0} for h in range(24)}
    archiv.nachtragen("hk", stunden)
    assert archiv.tage_heizkreis("hk")[0]["heizh"] == 18


@pytest.mark.parametrize("roh", [None, "x", {"stunden_hk": "x"}, {"stunden_hk": {"hk": [1]}}])
def test_kaputter_speicher_ergibt_leeres_archiv(a, roh):
    archiv = a.Archiv.aus_dict(roh)
    assert archiv.stunden("hk") == []
    assert archiv.nachgerechnet == {}


def test_vortag_entsteht_auch_nach_neustart_ueber_mitternacht(a):
    archiv = a.Archiv()
    archiv.messen("hk", datetime(2026, 10, 1, 22, 0), werte())
    archiv.messen("hk", datetime(2026, 10, 1, 23, 0), werte())
    neu = a.Archiv.aus_dict(archiv.als_dict())
    assert neu.tage_heizkreis("hk") == []
    neu.messen("hk", datetime(2026, 10, 2, 0, 10), werte())
    assert list(neu.tage_hk["hk"]) == ["2026-10-01"]


def test_ein_tag_zaehlt_erst_ab_21_stundenwerten(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in [*range(20), 24, *range(25, 46), 48]:
        archiv.messen("hk", t + timedelta(hours=h), werte())
        archiv.messen_kessel("k", t + timedelta(hours=h), {"starts": 100.0, "bh": 50.0, "kw": 5.0})
    assert [t["datum"] for t in archiv.tage_heizkreis("hk")] == ["2026-10-02"]
    kessel = archiv.tage_kessel("k", {})
    assert [(t["datum"], t["kwh"], t["bh"]) for t in kessel] == [
        ("2026-10-01", None, 50.0),
        ("2026-10-02", 110.0, 50.0),
    ]


def test_letzte_umstellung_einer_adresse(a):
    archiv = a.Archiv()
    archiv.umstellen(datetime(2026, 10, 3, 9, 0), "/1/60/0/3/21/0", "18", "anlage")
    archiv.umstellen(datetime(2026, 10, 9, 9, 0), "/1/60/0/3/2/0", "5", "anlage")
    archiv.umstellen(datetime(2026, 10, 5, 9, 0), "/1/60/0/3/21/0", "17", "heatnexus")
    assert archiv.zuletzt_umgestellt("/1/60/0/3/21/0") == "2026-10-05"
    assert archiv.zuletzt_umgestellt("/1/61/0/3/21/0") is None


def test_messen_meldet_abgeschlossene_stunde(a):
    archiv = a.Archiv()
    assert archiv.messen("hk", datetime(2026, 10, 1, 10, 0), werte()) is False
    assert archiv.messen("hk", datetime(2026, 10, 1, 10, 5), werte()) is False
    assert archiv.messen("hk", datetime(2026, 10, 1, 11, 0), werte()) is True


def test_tag_zaehlt_die_stunden_mit_eingriff_der_automatik(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        archiv.messen("hk", t + timedelta(hours=h), werte() | {"automatik": 9 <= h < 13})
    assert archiv.tage_heizkreis("hk")[0]["automatik_h"] == 4


def test_tag_ohne_angabe_zur_automatik_bleibt_offen(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        archiv.messen("hk", t + timedelta(hours=h), werte())
    assert archiv.tage_heizkreis("hk")[0]["automatik_h"] is None


def test_pflege_bleibt_beim_speichern(a):
    archiv = a.Archiv()
    archiv.pflege_setzen("/1/60/0", "wartung", {"rest": 1730.0, "zuletzt": "2026-09-01"})
    wieder = a.Archiv.aus_dict(archiv.als_dict())
    assert wieder.pflege_eintrag("/1/60/0", "wartung") == {"rest": 1730.0, "zuletzt": "2026-09-01"}
    assert archiv.als_dict()["fassung"] == a.FASSUNG


def test_altes_archiv_ohne_pflege_laedt(a):
    alt = {"fassung": 1, "stunden_hk": {}, "tage_k": {}}
    assert a.Archiv.aus_dict(alt).pflege_eintrag("/1/60/0", "wartung") == {}


def test_pflege_eintrag_ist_eine_kopie(a):
    archiv = a.Archiv()
    archiv.pflege_setzen("/1/60/0", "asche", {"rest": 5.0})
    archiv.pflege_eintrag("/1/60/0", "asche")["rest"] = 99.0
    assert archiv.pflege_eintrag("/1/60/0", "asche")["rest"] == 5.0


def test_abgas_tage_bleiben_und_werden_gekuerzt(a):
    archiv = a.Archiv()
    archiv.abgas_setzen("/1/60/0", {"2025-01-01": {"50": [1.0, 1, 0.0, 0, 1.0]}, "2026-11-01": {}})
    wieder = a.Archiv.aus_dict(archiv.als_dict())
    assert set(wieder.abgas_tage("/1/60/0")) == {"2025-01-01", "2026-11-01"}
    wieder.kuerzen(date(2026, 11, 20))
    assert set(wieder.abgas_tage("/1/60/0")) == {"2026-11-01"}


def test_brennstoff_lager_und_zaehler(a):
    archiv = a.Archiv()
    archiv.lager_setzen("/1/60/0", {"bestand": 5.0, "seit": "2026-11-01"})
    archiv.zaehler_setzen("/1/60/0", "2024-01-01", 1.0)
    archiv.zaehler_setzen("/1/60/0", "2026-11-19", 11.5)
    wieder = a.Archiv.aus_dict(archiv.als_dict())
    assert wieder.lager("/1/60/0") == {"bestand": 5.0, "seit": "2026-11-01"}
    wieder.kuerzen(date(2026, 11, 20))
    assert wieder.zaehler("/1/60/0") == {"2026-11-19": 11.5}
    assert wieder.lager("/1/61/0") == {}


@pytest.mark.parametrize("weise", ["zaehler", "waerme"])
def test_der_vorrat_sinkt_auch_nach_mehr_als_400_tagen(a, weise):
    """Der Verbrauch seit der letzten Lieferung zählt ganz, wie lange sie auch zurückliegt."""
    brennstoff = load_standalone("befund.brennstoff")
    archiv, geliefert = a.Archiv(), date(2025, 9, 1)
    lager = {"weise": weise, "bestand": 6.0, "seit": geliefert.isoformat()}
    archiv.lager_setzen("/1/60/0", lager | {"heizwert": 5000.0, "wirkungsgrad": 0.9})
    tage = [geliefert + timedelta(days=n) for n in range(-100, 431)]
    for n, tag in enumerate(tage):
        archiv.zaehler_setzen("/1/60/0", tag.isoformat(), 100 + n * 0.01)
        archiv.tage_k.setdefault("/1/60/0", {})[tag.isoformat()] = {"kwh": 45.0, "bh": n * 5.0}
    archiv.kuerzen(tage[-1])
    verbrauch = brennstoff.tagesverbrauch(
        archiv.lager("/1/60/0"), archiv.tage_k["/1/60/0"], archiv.zaehler("/1/60/0")
    )
    assert brennstoff.bestand(archiv.lager("/1/60/0"), verbrauch) == pytest.approx(6.0 - 4.30)
    assert min(archiv.zaehler("/1/60/0")) == geliefert.isoformat()


def test_stunde_fuehrt_zustand_absenkung_und_anforderung(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 10, 0)
    for m in range(0, 60, 5):
        archiv.messen(
            "hk",
            t + timedelta(minutes=m),
            werte()
            | {
                "zustand": "nur_ww" if m < 30 else "programm",
                "vorrang": m >= 30,
                "absenkung": 0.0,
                "kurve": -0.5,
                "anforderung": {"climate.a": 100.0 if m < 15 else 0.0},
            },
        )
    archiv.messen("hk", t + timedelta(hours=1), werte())
    stunde = archiv.stunden("hk")[0]
    assert stunde["zustand"] == {"nur_ww": 0.5, "programm": 0.5, "vorrang": 0.5}
    assert stunde["absenkung"] == 0.0
    assert stunde["kurve"] == -0.5
    assert stunde["anforderung"] == {"climate.a": 25.0}


def test_stunde_ohne_angabe_zur_automatik_bleibt_offen(a):
    archiv = a.Archiv()
    archiv.messen("hk", datetime(2026, 10, 1, 10, 0), werte())
    archiv.messen("hk", datetime(2026, 10, 1, 11, 0), werte())
    stunde = archiv.stunden("hk")[0]
    assert stunde["zustand"] is None
    assert stunde["absenkung"] is None
    assert stunde["anforderung"] == {}


def test_tag_zaehlt_stunden_je_zustand_und_kelvinstunden(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        zustand = "heizpause" if h < 4 else "programm"
        archiv.messen(
            "hk", t + timedelta(hours=h), werte() | {"zustand": zustand, "absenkung": 2.0 * (h < 4)}
        )
    tag = archiv.tage_heizkreis("hk")[0]
    assert tag["zustand_h"] == {"heizpause": 4.0, "programm": 20.0}
    assert tag["absenkung_kh"] == 8.0


def test_tag_traegt_block_der_messung_komfort_und_pv(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        # Vier Stunden 1,2 K unter dem Ziel: abzüglich 0,2 K Totband 4 K·h.
        raum = 19.8 if 6 <= h < 10 else 21.0
        archiv.messen(
            "hk", t + timedelta(hours=h), werte(raum=raum) | {"block": "haette", "pv": h / 4}
        )
    tag = archiv.tage_heizkreis("hk")[0]
    assert tag["block"] == "haette"
    assert tag["komfort_kh"] == pytest.approx(4.0)
    assert tag["pv_kwh"] == pytest.approx(5.75)


def test_tag_zaehlt_eingriffe_der_automatik_nur_mit_angabe(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        archiv.messen("hk", t + timedelta(hours=h), werte() | {"eingriffe": int(h in (6, 7, 18))})
    assert archiv.stunden("hk")[6]["eingriffe"] == 1
    assert archiv.tage_heizkreis("hk")[0]["eingriffe"] == 3
    alt = a.Archiv()
    for h in range(25):
        alt.messen("hk", t + timedelta(hours=h), werte())
    assert alt.tage_heizkreis("hk")[0]["eingriffe"] is None


def test_rechenwoche_fuehrt_vorgemerktes_getrennt(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        vorgemerkt = "sonnentag" if 10 <= h < 13 else "programm"
        archiv.messen(
            "hk",
            t + timedelta(hours=h),
            werte() | {"zustand": "programm", "zustand_vorgemerkt": vorgemerkt},
        )
    tag = archiv.tage_heizkreis("hk")[0]
    assert tag["zustand_h"] == {"programm": 24.0}
    assert tag["vorgemerkt_h"] == {"programm": 21.0, "sonnentag": 3.0}


def test_tag_mit_wechsel_der_woche_hat_keinen_block(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        block = "schreibt" if h < 12 else "haette"
        archiv.messen("hk", t + timedelta(hours=h), werte() | {"block": block})
    assert archiv.tage_heizkreis("hk")[0]["block"] is None


def test_archiv_der_fassung_2_laedt_ohne_messgrundlage(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        archiv.messen("hk", t + timedelta(hours=h), werte())
    roh = archiv.als_dict() | {"fassung": 2}
    for stunde in roh["stunden_hk"]["hk"].values():
        for feld in ("zustand", "absenkung", "kurve", "anforderung", "block", "pv", "eingriffe"):
            stunde.pop(feld, None)
    for feld in ("kessellauf", "laeufe_offen", "umstellungen"):
        roh.pop(feld)
    alt = a.Archiv.aus_dict(roh)
    tag = alt.tage_heizkreis("hk")[0]
    assert (tag["zustand_h"], tag["block"], tag["eingriffe"], tag["komfort_kh"]) == (
        None,
        None,
        None,
        0.0,
    )
    assert alt.laeufe("k") == {} and alt.umstellungen == {}


def test_archiv_der_fassung_3_laedt_ohne_zustand(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 0, 0)
    for h in range(25):
        archiv.messen("hk", t + timedelta(hours=h), werte())
    roh = archiv.als_dict() | {"fassung": 3}
    for stunde in roh["stunden_hk"]["hk"].values():
        for feld in ("zustand", "absenkung", "kurve", "anforderung"):
            stunde.pop(feld)
    for feld in ("kessellauf", "laeufe_offen", "umstellungen"):
        roh.pop(feld)
    alt = a.Archiv.aus_dict(roh)
    assert alt.stunden("hk")[0].get("zustand") is None
    assert alt.tage_heizkreis("hk")[0]["zustand_h"] is None
    assert alt.laeufe("k") == {}
    assert alt.umstellungen == {}


def test_kessellauf_je_tag_mit_mindestlaufzeit(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 6, 0)
    leistung = [False] * 2 + [True] * 30 + [False] * 4 + [True] * 12 + [False] * 2
    for i, laeuft in enumerate(leistung):
        archiv.kessel_lauf("k", t + timedelta(minutes=5 * i), laeuft, 145.0)
    assert archiv.laeufe("k") == {"2026-10-01": [["06:10", 150, 145.0], ["09:00", 60, 145.0]]}


def test_kessellauf_uebersteht_einen_neustart(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 6, 0)
    for i in range(6):
        archiv.kessel_lauf("k", t + timedelta(minutes=5 * i), True)
    wieder = a.Archiv.aus_dict(archiv.als_dict())
    wieder.kessel_lauf("k", t + timedelta(minutes=35), True)
    wieder.kessel_lauf("k", t + timedelta(minutes=40), False)
    assert wieder.laeufe("k") == {"2026-10-01": [["06:00", 40, None]]}


def test_kessellauf_endet_nach_einer_luecke_beim_letzten_takt(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 6, 0)
    archiv.kessel_lauf("k", t, True)
    archiv.kessel_lauf("k", t + timedelta(minutes=10), True)
    archiv.kessel_lauf("k", t + timedelta(hours=2), True)
    archiv.kessel_lauf("k", t + timedelta(hours=2, minutes=10), None)
    archiv.kessel_lauf("k", t + timedelta(hours=2, minutes=15), False)
    assert archiv.laeufe("k") == {"2026-10-01": [["06:00", 10, None], ["08:00", 15, None]]}


def test_umstellungen_einer_aelteren_fassung(a):
    """Ohne alten Wert bleiben sie lesbar; ein nur mitgelaufenes Urlaubsdatum fällt weg."""
    roh = {
        "2026-12-05": [["00:04", "/1/15/0/3/78/0", "05.12.2026", "anlage"]],
        "2026-12-06": [
            ["00:02", "/1/15/0/3/78/0", "06.12.2026", "anlage"],
            ["09:00", "/1/15/0/3/78/0", "24.12.2026", "anlage"],
            ["10:00", "/1/60/0/9/75/0", "1", "anlage"],
        ],
    }
    assert a.Archiv.aus_dict({"umstellungen": roh}).umstellungen == {
        "2026-12-06": [
            ["09:00", "/1/15/0/3/78/0", "24.12.2026", "anlage", None],
            ["10:00", "/1/60/0/9/75/0", "1", "anlage", None],
        ]
    }


def test_umstellungen_je_tag_bleiben_und_werden_gekuerzt(a):
    archiv = a.Archiv()
    archiv.umstellen(datetime(2026, 1, 1, 8, 15), "/1/15/0/3/21/0", "16.0", "anlage")
    archiv.umstellen(datetime(2026, 10, 1, 9, 30), "/1/15/0/3/50/0", "6", "heatnexus", "1")
    wieder = a.Archiv.aus_dict(archiv.als_dict())
    erwartet = [["09:30", "/1/15/0/3/50/0", "6", "heatnexus", "1"]]
    assert wieder.umstellungen["2026-10-01"] == erwartet
    wieder.kuerzen(date(2027, 2, 15))
    assert list(wieder.umstellungen) == ["2026-10-01"]
