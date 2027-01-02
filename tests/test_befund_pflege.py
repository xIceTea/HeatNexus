"""Pflege: Termine aus Restzählern, Stunden seit Service oder Kalender."""

from __future__ import annotations

from datetime import date, timedelta
import json
import random

import pytest

from .conftest import load_standalone

HEUTE = date(2026, 11, 20)


@pytest.fixture(scope="module")
def p():
    load_standalone("befund")
    return load_standalone("befund.pflege")


def verlauf(start: float, je_tag: float, tage: int, ende: date = HEUTE) -> dict[str, float]:
    """Je Tag ein Restwert, der um `je_tag` sinkt, endend an `ende`."""
    return {
        (ende - timedelta(days=tage - 1 - i)).isoformat(): start - je_tag * i for i in range(tage)
    }


def zaehler(p, art="hauptreinigung"):
    return next(x for x in p.PFLEGE[25] if x.art == art)


def test_tabelle_deckt_biowin_purowin_gas_und_logwin(p):
    assert [x.adresse for x in p.PFLEGE[9]] == [
        "/20/61/0",
        "/20/62/0",
        "/20/63/0",
        "/43/95/0",
        "/2/59/0",
    ]
    assert [x.adresse for x in p.PFLEGE[25]] == ["/39/91/0", "/39/92/0", "/39/93/0", "/2/59/0"]
    assert p.PFLEGE[9][-1].weise == p.EREIGNIS
    assert p.PFLEGE[6][0].weise == p.SEIT_SERVICE
    assert {x.art for x in p.KALENDERPFLEGE[(10, "2009")]} == {"asche", "jahresreinigung"}
    assert all(x.weise == p.KALENDER for x in p.KALENDERPFLEGE[(10, "2009")])


def test_hoechst_nimmt_echtes_maximum_sonst_gesehenes(p):
    assert p.hoechst(4216, 700.0) == 4216.0
    assert p.hoechst(65534, 700.0) == 700.0
    assert p.hoechst(None, None) is None


def test_sprung_nur_ueber_zehn_prozent(p):
    assert p.sprung(10.0, 757.0, 757.0) is True
    assert p.sprung(100.0, 101.0, 757.0) is False
    assert p.sprung(None, 757.0, 757.0) is False


def test_kleiner_gelernter_hoechstwert_macht_kein_rauschen_zum_sprung(p):
    assert p.sprung(5.0, 6.0, 5.0) is False
    assert p.sprung(5.0, 757.0, 5.0) is True


def test_zuruecksetzen_seit_service(p):
    assert p.zurueckgesetzt(1500.0, 3.0) is True
    assert p.zurueckgesetzt(1500.0, 1501.0) is False


def test_abnahme_zaehlt_tage_ohne_betrieb_und_keine_spruenge(p):
    v = verlauf(504.0, 4.0, 16)
    assert p.abnahme_je_tag(v, HEUTE) == (4.0, 14)
    # Am 12.11. erledigt: der Zähler beginnt neu bei 757 und sinkt wieder um 4 h je Tag.
    neu = {d: 757.0 - 4.0 * i for i, d in enumerate(sorted(x for x in v if x >= "2026-11-12"))}
    rate, tage = p.abnahme_je_tag(v | neu, HEUTE)
    assert tage == 14
    assert rate == pytest.approx(52 / 14, abs=0.01)


def test_der_angebrochene_tag_aendert_die_abnahme_nicht(p):
    # 14 volle Tage mit 3 h je Tag; heute früh, mittags und spät ein anderer Teilstand.
    gestern = HEUTE - timedelta(days=1)
    voll = verlauf(500.0, 3.0, 15, gestern)
    rest = voll[gestern.isoformat()]
    raten = {
        teil: p.abnahme_je_tag(voll | {HEUTE.isoformat(): rest - teil}, HEUTE)
        for teil in (0.1, 1.5, 2.9)
    }
    assert set(raten.values()) == {(3.0, 14)}


def test_faelligkeit_aus_eigenem_verlauf(p):
    eintrag = {"rest": 140.0, "verlauf": verlauf(200.0, 4.0, 16)}
    b = p.befund(zaehler(p), eintrag, HEUTE)
    assert b.art == "pflege_hauptreinigung"
    assert b.wert == 35.0
    assert b.angaben["datum"] == "2026-12-25"
    assert b.status == "unauffaellig"
    assert b.stufe == "belastbar"


def test_bald_faellig_ist_hinweis(p):
    eintrag = {"rest": 20.0, "verlauf": verlauf(80.0, 4.0, 16)}
    b = p.befund(zaehler(p), eintrag, HEUTE)
    assert b.wert == 5.0
    assert b.status == "hinweis"


def test_sommer_ruht(p):
    eintrag = {"rest": 140.0, "verlauf": verlauf(143.2, 0.2, 16)}
    b = p.befund(zaehler(p), eintrag, HEUTE)
    assert b.wert is None
    assert b.angaben["ruht"] is True


def zaehler_auf_null(tage_auf_null: int, ende: date = HEUTE) -> dict[str, float]:
    """Zehn Tage Abnahme bis null, danach `tage_auf_null` Tage auf null."""
    start = ende - timedelta(days=tage_auf_null + 10)
    return {
        (start + timedelta(days=i)).isoformat(): max(40.0 - 4.0 * i, 0.0)
        for i in range(tage_auf_null + 11)
    }


@pytest.mark.parametrize("art", ["reinigung", "hauptreinigung", "asche"])
def test_zaehler_auf_null_ist_faellig_statt_ruhe(p, art):
    pflege_ = next(x for x in p.PFLEGE[9] + p.PFLEGE[25] if x.art == art)
    eintrag = {"rest": 0.0, "verlauf": zaehler_auf_null(20)}
    b = p.befund(pflege_, eintrag, HEUTE)
    assert b.status == "hinweis"
    assert b.wert == 0.0
    assert b.angaben["datum"] == HEUTE.isoformat()
    assert "ruht" not in b.angaben


def test_zaehler_auf_null_mit_kurzem_verlauf_ist_faellig(p):
    eintrag = {"rest": 0.0, "verlauf": {HEUTE.isoformat(): 0.0}}
    assert p.befund(zaehler(p), eintrag, HEUTE).status == "hinweis"


def test_zaehler_auf_null_mit_vorjahr_ist_faellig(p):
    heute = date(2027, 7, 1)
    jahr = p.jahresverlauf(kesseltage(heute, 380), heute)
    eintrag = {"rest": 0.0, "verlauf": zaehler_auf_null(20, heute)}
    b = p.befund(zaehler(p), eintrag, heute, jahr)
    assert b.status == "hinweis"
    assert b.angaben["datum"] == heute.isoformat()


def test_zu_kurzer_verlauf_sammelt(p):
    eintrag = {"rest": 140.0, "verlauf": verlauf(148.0, 4.0, 3)}
    assert p.befund(zaehler(p), eintrag, HEUTE).status == "sammelt"


def test_ohne_restwert_braucht_daten(p):
    assert p.befund(zaehler(p), {}, HEUTE).status == "braucht_daten"


def test_fortschreiben_erkennt_sprung_und_kuerzt_verlauf(p):
    alt = {"rest": 2.0, "hoechst": 757.0, "verlauf": verlauf(80.0, 2.0, 40, date(2026, 11, 19))}
    neu = p.fortschreiben(alt, 757.0, HEUTE, None, zaehler(p))
    assert neu["zuletzt"] == "2026-11-20"
    assert neu["rest"] == 757.0
    assert min(neu["verlauf"]) >= "2026-10-21"
    assert alt["rest"] == 2.0


def test_fortschreiben_rauschen_ist_kein_sprung(p):
    alt = {"rest": 100.0, "hoechst": 757.0, "zuletzt": "2026-10-01"}
    neu = p.fortschreiben(alt, 101.0, HEUTE, None, zaehler(p))
    assert neu["zuletzt"] == "2026-10-01"


def test_erledigt_seit_stand_folgt_dem_fortschreiben(p):
    zaehler_ = zaehler(p)
    assert p.erledigt_seit_stand({"rest": 2.0, "hoechst": 757.0}, 757.0, None, zaehler_) is True
    assert p.erledigt_seit_stand({"rest": 100.0, "hoechst": 757.0}, 101.0, None, zaehler_) is False
    assert p.erledigt_seit_stand({}, 757.0, None, zaehler_) is False
    service = p.PFLEGE[6][0]
    assert p.erledigt_seit_stand({"rest": 1500.0}, 3.0, None, service) is True
    assert p.erledigt_seit_stand({"rest": 1500.0}, None, None, service) is False


def test_fortschreiben_ohne_wert_aendert_nichts(p):
    alt = {"rest": 100.0}
    assert p.fortschreiben(alt, None, HEUTE, None, zaehler(p)) == alt


def test_wartung_gemeldet_gibt_drei_monate_frist(p):
    wartung = zaehler(p, "wartung")
    alt = {"rest": 1.0, "hoechst": 4216.0}
    neu = p.fortschreiben(alt, 0.0, HEUTE, 4216, wartung)
    assert neu["gemeldet"] == "2026-11-20"
    b = p.befund(wartung, neu, date(2026, 12, 1))
    assert b.angaben["datum"] == "2027-02-20"
    assert b.status == "hinweis"


def test_frist_am_monatsende(p):
    assert p._monate(date(2026, 11, 30), 3) == date(2027, 2, 28)
    assert p._monate(date(2026, 10, 15), 3) == date(2027, 1, 15)


def test_seit_service_jaehrlich(p):
    gas = p.PFLEGE[6][0]
    neu = p.fortschreiben({"rest": 1800.0}, 2.0, HEUTE, None, gas)
    assert neu["zuletzt"] == "2026-11-20"
    b = p.befund(gas, neu, HEUTE)
    assert b.angaben["datum"] == "2027-11-20"
    assert b.status == "unauffaellig"


def test_kalender_ohne_zuletzt_braucht_datum(p):
    asche = next(x for x in p.KALENDERPFLEGE[(10, "2009")] if x.art == "asche")
    assert p.befund(asche, {}, HEUTE).grund == "zuletzt"


def test_kalender_woechentlich_hinweis_erst_am_tag(p):
    asche = next(x for x in p.KALENDERPFLEGE[(10, "2009")] if x.art == "asche")
    assert p.befund(asche, {"zuletzt": "2026-11-15"}, HEUTE).status == "unauffaellig"
    assert p.befund(asche, {"zuletzt": "2026-11-13"}, HEUTE).status == "hinweis"


def test_erledigungen_aus_statistik(p):
    reihe = [
        ("2026-09-01 10", 30.0),
        ("2026-09-01 11", 757.0),
        ("2026-10-02 08", 5.0),
        ("2026-10-02 09", 750.0),
        ("2026-10-03 09", 745.0),
    ]
    assert p.erledigungen(reihe, zaehler(p), None)[-1] == "2026-10-02"
    assert p.erledigungen([("2026-10-02 09", 750.0)], zaehler(p), None) == []


def test_erledigungen_nennt_jeden_sprung(p):
    """Rückwirkend zählt jeder Sprung der Stundenreihe als eigene Erledigung."""
    reihe = [
        ("2026-09-01 10", 30.0),
        ("2026-09-01 11", 757.0),
        ("2026-10-02 08", 5.0),
        ("2026-10-02 09", 750.0),
        ("2026-10-03 09", 745.0),
    ]
    assert p.erledigungen(reihe, zaehler(p), None) == ["2026-09-01", "2026-10-02"]


def test_erledigt_ergaenzen_haelt_je_tag_die_verlaesslichere_quelle(p):
    liste = p.erledigt_ergaenzen([], "2026-10-02", "sprung")
    assert liste == [{"tag": "2026-10-02", "quelle": "sprung"}]
    # Taste am selben Tag verdrängt den bloßen Sprung.
    liste = p.erledigt_ergaenzen(liste, "2026-10-02", "taste")
    assert liste == [{"tag": "2026-10-02", "quelle": "taste"}]
    # Ein späterer Sprung verdrängt die Taste nicht; kein Doppeleintrag.
    liste = p.erledigt_ergaenzen(liste, "2026-10-02", "sprung")
    assert liste == [{"tag": "2026-10-02", "quelle": "taste"}]
    # Andere Tage kommen dazu und stehen sortiert.
    liste = p.erledigt_ergaenzen(liste, "2026-09-01", "sprung")
    assert [e["tag"] for e in liste] == ["2026-09-01", "2026-10-02"]


def test_fortschreiben_traegt_den_sprung_als_erledigung_ein(p):
    alt = {"rest": 2.0, "hoechst": 757.0}
    neu = p.fortschreiben(alt, 757.0, HEUTE, None, zaehler(p))
    assert {"tag": "2026-11-20", "quelle": "sprung"} in neu["erledigt"]
    assert "erledigt" not in alt


def test_der_befund_nennt_die_erledigungen(p):
    eintrag = {
        "rest": 400.0,
        "hoechst": 757.0,
        "erledigt": [{"tag": "2026-10-02", "quelle": "taste"}],
    }
    b = p.befund(zaehler(p), eintrag, HEUTE)
    assert b.angaben["erledigt"] == [{"tag": "2026-10-02", "quelle": "taste"}]


def test_ohne_gebaute_liste_nennt_der_befund_den_letzten_tag(p):
    """Ohne Recorder entsteht die Liste nie; das bekannte Datum steht dann allein darin."""
    asche = next(x for x in p.KALENDERPFLEGE[(10, "2009")] if x.art == "asche")
    erwartet = [{"tag": "2026-09-01", "quelle": "uebernommen"}]
    eintrag = {"zuletzt": "2026-09-01"}
    assert p.befund(asche, eintrag, HEUTE).angaben["erledigt"] == erwartet
    eintrag |= {"rest": 400.0, "hoechst": 757.0}
    assert p.befund(zaehler(p), eintrag, HEUTE).angaben["erledigt"] == erwartet
    # Eine gebaute, auch leere Liste gilt, wie sie ist.
    assert p.befund(asche, eintrag | {"erledigt": []}, HEUTE).angaben["erledigt"] == []


def test_ereignis_zeigt_nur_die_erledigungen(p):
    """Eine Ereignispflege (Kaminkehrer) hat keinen Termin, nur die Liste der Tage."""
    kaminkehrer = p.Pflege(art="kaminkehrer", weise=p.EREIGNIS, adresse="/2/59/0")
    eintrag = {"erledigt": [{"tag": "2026-11-20", "quelle": "sprung"}]}
    b = p.befund(kaminkehrer, eintrag, HEUTE)
    assert b.angaben["erledigt"] == [{"tag": "2026-11-20", "quelle": "sprung"}]
    assert b.angaben.get("datum") is None
    assert b.status == "unauffaellig"
    # Ohne eine Erledigung erscheint die Karte dennoch, die Liste ist leer.
    assert p.befund(kaminkehrer, {}, HEUTE).angaben["erledigt"] == []


def test_kennung_des_terminsensors(p):
    assert p.befund_kennung("dev", "pflege_hauptreinigung") == "dev-befund-pflege-hauptreinigung"
    assert p.befund_kennung("dev", "laufzeit") is None


def kesseltage(ende: date, tage: int, winter: float = 10.0, sommer: float = 0.5) -> dict:
    """Zählerstand `bh` je Tag: Oktober bis April `winter` Stunden am Tag, sonst `sommer`."""
    stand, ergebnis = 1000.0, {}
    for i in range(tage, 0, -1):
        tag = ende - timedelta(days=i)
        stand += winter if tag.month in (10, 11, 12, 1, 2, 3, 4) else sommer
        ergebnis[tag.isoformat()] = {"bh": stand}
    return ergebnis


def test_jahresverlauf_aus_betriebsstunden(p):
    jahr = p.jahresverlauf(kesseltage(HEUTE, 380), HEUTE)
    assert jahr["01-15"] == 10.0
    assert jahr["07-15"] == 0.5
    assert len(jahr) >= 360


def test_jahresverlauf_mit_luecken_unbrauchbar(p):
    assert p.jahresverlauf(kesseltage(HEUTE, 100), HEUTE) == {}


def test_vorschau_ueberspringt_den_sommer(p):
    jahr = p.jahresverlauf(kesseltage(date(2027, 4, 1), 380), date(2027, 4, 1))
    # 400 h Rest am 01.04.: April 290 h, Sommer 76,5 h, der Rest fällt in den Oktober.
    datum = p.vorschau(400.0, date(2027, 4, 1), jahr)
    assert date(2027, 10, 1) < datum < date(2027, 10, 31)


def test_vorschau_ueber_ein_jahr(p):
    jahr = p.jahresverlauf(kesseltage(HEUTE, 380), HEUTE)
    assert p.vorschau(99999.0, HEUTE, jahr) is None


def test_befund_mit_vorjahr_statt_linear(p):
    jahr = p.jahresverlauf(kesseltage(date(2027, 4, 1), 380), date(2027, 4, 1))
    eintrag = {"rest": 400.0, "verlauf": verlauf(550.0, 10.0, 16, date(2027, 4, 1))}
    b = p.befund(zaehler(p), eintrag, date(2027, 4, 1), jahr)
    assert b.angaben["vorjahr"] is True
    assert b.angaben["datum"] > "2027-10-01"


def test_ohne_vorjahr_ueber_ein_jahr_kein_datum(p):
    eintrag = {"rest": 1741.0, "verlauf": verlauf(1793.5, 3.5, 16)}
    b = p.befund(zaehler(p, "wartung"), eintrag, HEUTE)
    assert b.wert is None
    assert b.angaben["ueber_jahr"] is True


def test_sommer_mit_vorjahr_zeigt_datum_statt_ruhe(p):
    heute = date(2027, 7, 1)
    jahr = p.jahresverlauf(kesseltage(heute, 380), heute)
    eintrag = {"rest": 140.0, "verlauf": verlauf(143.2, 0.2, 16, heute)}
    b = p.befund(zaehler(p), eintrag, heute, jahr)
    assert b.angaben["datum"] > "2027-10-01"


@pytest.fixture(scope="module")
def lauf():
    load_standalone("befund")
    return load_standalone("befund.pflegelauf")


def _bestandsanlage(lauf):
    """BioWIN mit Hauptreinigung und Betriebsart, LogWIN mit Kalenderpflege; Stand ohne Liste."""
    from types import SimpleNamespace

    archiv = load_standalone("befund.archiv").Archiv()
    beschreibungen = [
        {"oid": "/1/60/0/20/62/0", "fct_type": 9, "device_id": "bio"},
        {"oid": "/1/60/0/2/59/0", "fct_type": 9, "device_id": "bio"},
        {"oid": "/1/65/0/0/11/0", "fct_type": 10, "device_id": "log"},
    ]
    coordinator = SimpleNamespace(
        data={"devices": beschreibungen}, client=SimpleNamespace(geraeteklasse={"65": "2009"})
    )
    archiv.pflege_setzen("/1/60/0", "hauptreinigung", {"rest": 700.0, "zuletzt": "2026-08-01"})
    archiv.pflege_setzen("/1/65/0", "asche", {"zuletzt": "2026-09-01"})
    return coordinator, archiv


def test_eine_bestandsanlage_bekommt_ihre_liste_einmal_nachgerechnet(lauf):
    """Mit `zuletzt`, aber ohne Liste: Sprünge aus dem Verlauf, der bisherige Tag ohne Herkunft."""
    coordinator, archiv = _bestandsanlage(lauf)
    ziele = [
        paar
        for paar in lauf.offen(
            coordinator, archiv, lambda geraet, adresse: f"sensor.{geraet}_{adresse}"
        )
        if paar[0].pflege.art != "kaminkehrer"
    ]
    assert sorted(z.pflege.art for z, _ in ziele) == ["asche", "hauptreinigung", "jahresreinigung"]
    assert dict((z.pflege.art, e) for z, e in ziele)["asche"] is None
    zaehler = next(e for z, e in ziele if z.pflege.art == "hauptreinigung")
    statistik = {
        zaehler: [
            {"stunde": "2026-10-02 08", "mean": 5.0},
            {"stunde": "2026-10-02 09", "mean": 750.0},
        ]
    }
    assert lauf.eintragen(ziele, archiv, statistik, lambda zeile: zeile["stunde"]) == 1
    haupt = archiv.pflege_eintrag("/1/60/0", "hauptreinigung")
    assert haupt["zuletzt"] == "2026-10-02"
    assert haupt["erledigt"] == [
        {"tag": "2026-08-01", "quelle": "uebernommen"},
        {"tag": "2026-10-02", "quelle": "statistik"},
    ]
    asche = archiv.pflege_eintrag("/1/65/0", "asche")
    assert asche["erledigt"] == [{"tag": "2026-09-01", "quelle": "uebernommen"}]
    # Eine Pflege ohne bekannten Tag bleibt ohne Liste; ein zweiter Lauf findet nichts mehr offen.
    assert "erledigt" not in archiv.pflege_eintrag("/1/65/0", "jahresreinigung")
    assert [z.pflege.art for z, _ in lauf.offen(coordinator, archiv, lambda *_: None)] == [
        "jahresreinigung"
    ]


def test_fruehere_kaminkehrer_einsaetze_kommen_aus_der_restlaufzeit(lauf):
    """Jeder Tag mit laufender Restlaufzeit gilt; ein live vermerkter Tag bleibt, wie er ist."""
    coordinator, archiv = _bestandsanlage(lauf)
    live = {"tag": "2026-12-01", "quelle": "sprung"}
    archiv.pflege_setzen("/1/60/0", "kaminkehrer", {"erledigt": [live]})
    ziele = [
        paar
        for paar in lauf.offen(coordinator, archiv, lambda geraet, adresse: f"{geraet}{adresse}")
        if paar[0].pflege.art == "kaminkehrer"
    ]
    assert [entitaet for _, entitaet in ziele] == ["bio/9/90/0"]
    reihe = [
        ("2026-08-25 18", 60.0),
        ("2026-08-25 19", 0.0),
        ("2026-11-13 13", 70.0),
        ("2026-11-13 14", 45.0),
        ("2026-11-14 08", None),
        ("2026-12-01 09", 30.0),
    ]
    statistik = {"bio/9/90/0": [{"stunde": s, "mean": w} for s, w in reihe]}
    lauf.eintragen(ziele, archiv, statistik, lambda zeile: zeile["stunde"])
    assert archiv.pflege_eintrag("/1/60/0", "kaminkehrer")["erledigt"] == [
        {"tag": "2026-08-25", "quelle": "statistik"},
        {"tag": "2026-11-13", "quelle": "statistik"},
        live,
    ]


def test_ohne_restlaufzeit_bleibt_der_kaminkehrer_unberuehrt(lauf):
    coordinator, archiv = _bestandsanlage(lauf)
    ziele = lauf.offen(coordinator, archiv, lambda *_: None)
    assert "kaminkehrer" not in {z.pflege.art for z, _ in ziele}


@pytest.mark.parametrize("tag", ["2025-12-10", "2026-12-18", "2026-12-24"])
def test_ein_eingetragener_tag_ersetzt_keinen_anderen(p, tag):
    """Ein weiterer Tag wird einsortiert, auch dicht neben dem letzten; `zuletzt` bleibt der jüngste."""
    eintrag = {"zuletzt": "2026-12-20", "erledigt": [{"tag": "2026-12-20", "quelle": "taste"}]}
    neu = p.zuletzt_gesetzt(eintrag, tag, "nachgetragen")
    assert [e["tag"] for e in neu["erledigt"]] == sorted(["2026-12-20", tag])
    assert neu["zuletzt"] == max("2026-12-20", tag)


def test_ein_eingetragener_tag_laesst_ein_datum_ohne_liste_stehen(p):
    """Solange die Liste nie gebaut wurde, steht der letzte Tag nur in `zuletzt`."""
    neu = p.zuletzt_gesetzt({"zuletzt": "2026-12-20"}, "2025-12-10", "nachgetragen")
    assert neu["zuletzt"] == "2026-12-20"
    assert [e["tag"] for e in neu["erledigt"]] == ["2025-12-10", "2026-12-20"]


@pytest.mark.parametrize("richtig", ["2026-08-20", "2026-10-31", "2026-11-02", "2026-11-20"])
@pytest.mark.parametrize("mit_liste", [True, False])
def test_eine_berichtigung_ersetzt_den_falschen_tag(p, richtig, mit_liste):
    """Der Abstand spielt keine Rolle: Der falsche Tag geht, der richtige kommt."""
    eintrag = {"zuletzt": "2026-11-01"}
    if mit_liste:
        eintrag["erledigt"] = [{"tag": "2026-11-01", "quelle": "nachgetragen"}]
    neu = p.erledigung_geaendert(eintrag, "2026-11-01", richtig)
    assert neu["erledigt"] == [{"tag": richtig, "quelle": "nachgetragen"}]
    assert neu["zuletzt"] == richtig


def test_eine_berichtigung_laesst_die_uebrigen_tage_stehen(p):
    tage = ["2026-06-01", "2026-09-02", "2026-11-01"]
    eintrag = {"zuletzt": tage[-1], "erledigt": [{"tag": t, "quelle": "sprung"} for t in tage]}
    neu = p.erledigung_geaendert(eintrag, "2026-09-02", "2026-08-20")
    assert [e["tag"] for e in neu["erledigt"]] == ["2026-06-01", "2026-08-20", "2026-11-01"]
    assert neu["zuletzt"] == "2026-11-01"
    assert p.erledigung_geaendert(eintrag, "2026-11-01", "2026-11-01") == eintrag


def test_eine_nachgetragene_reinigung_rechnet_die_laufzeit_seither_ab(p):
    """Der Rest ist das Intervall ohne die seit dem Tag gezählten Stunden; unbekannte Tage ändern ihn nicht."""
    heute = date(2026, 11, 10)
    verlauf = {"2026-11-05": 100.0, "2026-11-07": 80.0, "2026-11-09": 60.0}
    eintrag = {"rest": 55.0, "verlauf": verlauf, "zuletzt": "2026-06-01"}
    assert p.laufzeit_nachgetragen(eintrag, date(2026, 11, 7), heute, 500.0)["rest"] == 475.0
    assert p.laufzeit_nachgetragen(eintrag, date(2026, 11, 1), heute, 500.0)["rest"] == 55.0
    spaeter = eintrag | {"zuletzt": "2026-11-08"}
    assert p.laufzeit_nachgetragen(spaeter, date(2026, 11, 7), heute, 500.0)["rest"] == 55.0


def _gelaufen(p, rest: float, tage: int, heute: date) -> dict:
    """Ein Reinigungsrest nach `tage` Tagen mit je zehn Stunden Laufzeit, bis heute."""
    eintrag = {"rest": rest, "zuletzt": "2026-06-01"}
    for n in range(tage - 1, -1, -1):
        eintrag = p.laufzeit_abziehen(eintrag, 10.0, heute - timedelta(days=n), 500.0)
    return eintrag


def test_die_laufzeit_zaehlt_ueber_das_intervall_hinaus(p):
    """Der Rest steht seit Tagen auf null; die Laufzeit nach der Reinigung fehlt trotzdem nicht."""
    heute = date(2026, 11, 20)
    eintrag = _gelaufen(p, 60.0, 16, heute)
    assert eintrag["rest"] == 0.0
    neu = p.laufzeit_nachgetragen(eintrag, heute - timedelta(days=8), heute, 500.0)
    assert neu["rest"] == 420.0
    # Die nachgetragene Reinigung sieht nicht wie Laufzeit aus.
    assert p.abnahme_je_tag(neu["verlauf"], heute)[0] == 10.0
    assert p.laufzeit_abziehen(neu, 10.0, heute + timedelta(days=1), 500.0)["rest"] == 410.0


def test_eine_angehaltene_zaehlung_gilt_als_unbekannt(p):
    """Steht der gespeicherte Verlauf auf null, bleibt der Rest; ab dem ersten Tag danach zählt es wieder."""
    heute = date(2026, 11, 20)
    verlauf = {"2026-11-10": 20.0, "2026-11-11": 0.0, "2026-11-12": 0.0}
    alt = {"rest": 0.0, "zuletzt": "2026-06-01", "verlauf": verlauf}
    assert p.laufzeit_bekannt_ab(verlauf) is None
    assert p.laufzeit_nachgetragen(alt, date(2026, 11, 10), heute, 500.0)["rest"] == 0.0
    weiter = p.laufzeit_abziehen(alt, 10.0, date(2026, 11, 13), 500.0)
    weiter = p.laufzeit_abziehen(weiter, 10.0, date(2026, 11, 14), 500.0)
    pflege = p.Pflege("reinigung", p.LAUFZEIT)
    angaben = p.befund(pflege, weiter, heute).angaben
    assert (angaben["rest_h"], angaben["verlauf_ab"]) == (0.0, "2026-11-13")
    assert p.laufzeit_nachgetragen(weiter, date(2026, 11, 12), heute, 500.0)["rest"] == 0.0
    assert p.laufzeit_nachgetragen(weiter, date(2026, 11, 13), heute, 500.0)["rest"] == 490.0


def test_eine_reinigung_heute_wirkt_wie_die_taste(p):
    """Auch ein zweites Mal am selben Tag und ohne Verlauf steht der Rest danach auf dem Intervall."""
    heute = date(2026, 11, 20)
    for eintrag in ({"rest": 3.0, "zuletzt": heute.isoformat()}, {}):
        nachgetragen = p.laufzeit_nachgetragen(eintrag, heute, heute, 500.0)
        assert nachgetragen == p.laufzeit_erledigt(eintrag, heute, 500.0)
        assert nachgetragen["rest"] == 500.0


@pytest.mark.parametrize(("richtig", "rest"), [(12, 380.0), (5, 450.0)])
def test_eine_berichtigte_reinigung_rechnet_den_rest_neu(p, richtig, rest):
    heute = date(2026, 11, 20)
    eintrag = _gelaufen(p, 400.0, 20, heute)
    falsch = heute - timedelta(days=8)
    eintrag = p.laufzeit_nachgetragen(eintrag, falsch, heute, 500.0)
    tag = (heute - timedelta(days=richtig)).isoformat()
    neu = p.laufzeit_geaendert(eintrag, falsch.isoformat(), date.fromisoformat(tag), heute, 500.0)
    assert (neu["zuletzt"], neu["rest"]) == (tag, rest)
    assert p.abnahme_je_tag(neu["verlauf"], heute)[0] == 10.0


def _ohne_erledigung(p, heute: date) -> dict:
    """Ein von Hand eingetragener Rest ohne jede Erledigung; heute lief die Quelle schon zehn Stunden."""
    eintrag = _gelaufen(p, 100.0, 8, heute)
    del eintrag["zuletzt"]
    return eintrag


@pytest.mark.parametrize("tage", [0, 5, 45])
@pytest.mark.parametrize("vor_tagen", [0, 3], ids=["taste", "nachgetragen"])
def test_eine_geloeschte_reinigung_laesst_den_rest_wie_ohne_sie(p, tage, vor_tagen):
    """Auch ohne Erledigung davor und länger, als der Verlauf reicht."""
    heute = date(2026, 11, 20)
    ohne = _ohne_erledigung(p, heute)
    tag = heute - timedelta(days=vor_tagen)
    mit = p.laufzeit_nachgetragen(ohne, tag, heute, 500.0)
    assert mit["rest"] > 400.0
    for n in range(1, tage + 1):
        spaeter = heute + timedelta(days=n)
        ohne = p.laufzeit_abziehen(ohne, 6.0, spaeter, 500.0)
        mit = p.laufzeit_abziehen(mit, 6.0, spaeter, 500.0)
    bis = heute + timedelta(days=tage)
    neu = p.laufzeit_geloescht(json.loads(json.dumps(mit)), tag.isoformat(), bis, 500.0)
    assert "zuletzt" not in neu
    assert {k: neu[k] for k in ("rest", "ueber", "verlauf")} == {
        k: ohne[k] for k in ("rest", "ueber", "verlauf")
    }


@pytest.mark.parametrize("folge", [(0, 1), (1, 0)])
def test_zwei_reinigungen_lassen_sich_in_jeder_folge_loeschen(p, folge):
    heute = date(2026, 11, 20)
    eintrag = ohne = _ohne_erledigung(p, heute)
    tage = [heute, heute + timedelta(days=4)]
    for tag in tage:
        eintrag = p.laufzeit_erledigt(eintrag, tag, 500.0)
        # Ein zweiter Druck am selben Tag ändert daran nichts.
        eintrag = p.laufzeit_erledigt(eintrag, tag, 500.0)
        eintrag = p.laufzeit_abziehen(eintrag, 7.0, tag + timedelta(days=1), 500.0)
        ohne = p.laufzeit_abziehen(ohne, 7.0, tag + timedelta(days=1), 500.0)
    bis = tage[-1] + timedelta(days=1)
    for i in folge:
        eintrag = p.laufzeit_geloescht(eintrag, tage[i].isoformat(), bis, 500.0)
    assert (eintrag["rest"], eintrag["erledigt"]) == (ohne["rest"], [])


def test_eine_dazwischen_eingetragene_reinigung_zaehlt_nach_dem_loeschen(p):
    """Bei bekannter Laufzeit rechnet der Rest ab ihr, sonst bleibt er wie vor der Taste."""
    heute = date(2026, 11, 20)
    ohne = _ohne_erledigung(p, heute)
    mit = p.laufzeit_erledigt(ohne, heute, 500.0)
    for vor_tagen, rest in ((5, 450.0), (200, ohne["rest"])):
        stand = p.laufzeit_nachgetragen(mit, heute - timedelta(days=vor_tagen), heute, 500.0)
        assert stand["rest"] == 500.0
        assert p.laufzeit_geloescht(stand, heute.isoformat(), heute, 500.0)["rest"] == rest


def test_ein_von_hand_gesetzter_rest_uebersteht_das_loeschen(p):
    heute = date(2026, 11, 20)
    eintrag = p.laufzeit_erledigt(_gelaufen(p, 100.0, 8, heute), heute, 500.0)
    eintrag = p.laufzeit_gesetzt(eintrag, 42.0, heute, 500.0)
    assert p.laufzeit_geloescht(eintrag, heute.isoformat(), heute, 500.0)["rest"] == 42.0


def test_ein_gesetzter_rest_gilt_vor_einer_frueheren_reinigung_auch_ohne_lauf_dazwischen(p):
    """Letzter Lauf am 5.12., Rest am 20.12. gesetzt: Beide Stände sind gleich, der Tag entscheidet."""
    heute = date(2026, 12, 20)
    eintrag = _gelaufen(p, 100.0, 4, date(2026, 12, 5))
    eintrag = p.laufzeit_gesetzt(eintrag, 50.0, heute, 500.0)
    eintrag = p.laufzeit_nachgetragen(eintrag, date(2026, 12, 12), heute, 500.0)
    assert eintrag["rest"] == 50.0
    assert p.laufzeit_erledigt(eintrag, heute, 500.0)["rest"] == 500.0


class _Nachrechnung:
    """Die Laufzeitpflege als Liste aller Läufe; der Rest ist jedes Mal neu zusammengezählt."""

    VOLL = 500.0

    def __init__(self, tag: date) -> None:
        self.beginn = self.heute = tag
        self.laeufe: list[tuple[date, float]] = []
        self.hand = (0, 200.0)
        self.hand_tag = tag
        # Je Reinigung die Zahl der Läufe davor; None, wenn sie keinen Rest bestimmt.
        self.reinigungen: dict[date, int | None] = {}

    def eintragen(self, tag: date, bisher: int | None = None) -> None:
        if tag == self.heute:
            self.reinigungen[tag] = len(self.laeufe)
        elif tag < max(self.beginn, self.heute - timedelta(days=30)):
            bleibt = self.reinigungen.pop(tag, None)
            juengste = tag > max(self.reinigungen, default=date.min)
            self.reinigungen[tag] = bisher if juengste and bisher is not None else bleibt
        elif tag not in self.reinigungen:
            self.reinigungen[tag] = sum(d <= tag for d, _ in self.laeufe)

    def aendern(self, tag: date, neuer: date) -> None:
        if tag != neuer:
            self.eintragen(neuer, self.reinigungen.pop(tag))

    def setzen(self, rest: float) -> None:
        self.hand = (len(self.laeufe), rest)
        self.hand_tag = self.heute
        self.reinigungen = dict.fromkeys(self.reinigungen)

    def rest(self) -> float:
        ab, voll = self.hand
        gueltig = [t for t, n in self.reinigungen.items() if n is not None]
        # Bei gleich vielen Läufen gilt, was am späteren Tag geschah.
        if gueltig and (self.reinigungen[max(gueltig)], max(gueltig)) >= (ab, self.hand_tag):
            ab, voll = self.reinigungen[max(gueltig)], self.VOLL
        return voll - sum(h for _, h in self.laeufe[ab:])


@pytest.mark.parametrize("saat", range(150))
def test_jede_folge_ergibt_den_nachgerechneten_rest(p, saat):
    """Taste, Nachtrag, Ändern, Löschen, Rest von Hand und Laufzeit in beliebiger Folge."""
    zufall = random.Random(saat)
    soll = _Nachrechnung(date(2026, 11, 1))
    eintrag = p.laufzeit_gesetzt({}, 200.0, soll.heute, soll.VOLL)
    for _ in range(40):
        tag = soll.heute - timedelta(days=zufall.choice([0, 1, 2, 3, 5, 8, 13, 40]))
        vorhanden = zufall.choice(sorted(soll.reinigungen)) if soll.reinigungen else None
        schritt = zufall.choice(["lauf"] * 5 + ["eintragen"] * 2 + ["loeschen", "aendern", "hand"])
        if schritt == "lauf":
            stunden = zufall.choice([0.0, 2.5, 7.0])
            soll.heute += timedelta(days=zufall.choice([0, 1, 1, 4]))
            soll.laeufe += [(soll.heute, stunden)] if stunden else []
            eintrag = p.laufzeit_abziehen(eintrag, stunden, soll.heute, soll.VOLL)
        elif schritt == "eintragen":
            soll.eintragen(tag)
            eintrag = p.laufzeit_nachgetragen(eintrag, tag, soll.heute, soll.VOLL)
        elif schritt == "hand":
            soll.setzen(zufall.choice([0.0, 42.0, 300.0]))
            eintrag = p.laufzeit_gesetzt(eintrag, soll.hand[1], soll.heute, soll.VOLL)
        elif vorhanden and schritt == "loeschen":
            del soll.reinigungen[vorhanden]
            eintrag = p.laufzeit_geloescht(eintrag, str(vorhanden), soll.heute, soll.VOLL)
        elif vorhanden:
            soll.aendern(vorhanden, tag)
            eintrag = p.laufzeit_geaendert(eintrag, str(vorhanden), tag, soll.heute, soll.VOLL)
        eintrag = json.loads(json.dumps(eintrag))
        assert p.laufzeit_rest(eintrag) == pytest.approx(soll.rest()), schritt
        assert [e["tag"] for e in eintrag.get("erledigt", [])] == sorted(map(str, soll.reinigungen))
        # Im Verlauf steht nur Laufzeit, kein Sprung aus Eintragen oder Löschen.
        staende = sorted(eintrag["verlauf"].items())
        gelaufen = sum(h for d, h in soll.laeufe if str(d) > staende[0][0])
        assert staende[0][1] - staende[-1][1] == pytest.approx(gelaufen)
        assert staende == sorted(staende, key=lambda s: -s[1])


def test_ein_stand_von_main_behaelt_den_rest_vor_der_taste(p):
    """Der Verlauf älterer Fassungen springt an der Taste; davor steht der alte Rest."""
    tage = [date(2026, 11, 1) + timedelta(days=n) for n in range(6)]
    werte = [150.0, 145.0, 500.0, 495.0, 500.0, 490.0]
    alt = {
        "rest": 490.0,
        "zuletzt": str(tage[4]),
        "erledigt": [{"tag": str(tage[n]), "quelle": "taste"} for n in (2, 4)],
        "verlauf": {str(d): w for d, w in zip(tage, werte, strict=True)},
    }
    neu = p.laufzeit_geloescht(alt, str(tage[4]), tage[5], 500.0)
    assert neu["rest"] == 485.0
    assert p.laufzeit_geloescht(neu, str(tage[2]), tage[5], 500.0)["rest"] == 130.0


def test_nach_einer_aelteren_fassung_gilt_deren_rest(p):
    """Sie ändert Rest und Verlauf und lässt Setzpunkte und gezählte Stunden stehen."""
    heute = date(2026, 11, 20)
    eintrag = p.laufzeit_erledigt(_gelaufen(p, 100.0, 8, heute), heute, 500.0)
    morgen = heute + timedelta(days=1)
    verlauf = eintrag["verlauf"] | {str(morgen): 470.0}
    eintrag |= {"rest": 470.0, "verlauf": verlauf}
    neu = p.laufzeit_abziehen(eintrag, 5.0, morgen, 500.0)
    assert (neu["rest"], neu["verlauf"][str(heute)]) == (465.0, 500.0)


def test_eintraege_ohne_setzpunkt_rechnen_aus_dem_verlauf(p):
    """So stehen Reinigungen aus älteren Fassungen in der Datei."""
    heute = date(2026, 11, 20)
    davor = heute - timedelta(days=6)
    eintrag = p.laufzeit_erledigt(_gelaufen(p, 100.0, 8, davor), davor, 500.0)
    eintrag = p.laufzeit_abziehen(eintrag, 30.0, davor + timedelta(days=1), 500.0)
    eintrag = p.laufzeit_erledigt(eintrag, heute, 500.0)
    alt = eintrag | {
        "erledigt": [{k: e[k] for k in ("tag", "quelle")} for e in eintrag["erledigt"]]
    }
    neu = p.laufzeit_geloescht(alt, heute.isoformat(), heute, 500.0)
    assert (neu["rest"], neu["zuletzt"]) == (470.0, davor.isoformat())


@pytest.mark.parametrize(("tag", "gemeldet"), [("2026-06-10", "2026-11-01"), ("2026-11-05", None)])
def test_nur_eine_wartung_nach_der_meldung_beendet_die_frist(p, tag, gemeldet):
    """Ein nachgetragenes früheres Datum lässt die laufende Frist stehen."""
    eintrag = {"rest": 0.0, "gemeldet": "2026-11-01"}
    assert p.zuletzt_gesetzt(eintrag, tag, "nachgetragen")["gemeldet"] == gemeldet


def _gemeldete_wartung(p):
    """Eine am 01.11. gemeldete Wartung; davor war die letzte im Sommer."""
    eintrag = {
        "rest": 1.0,
        "hoechst": 4216.0,
        "zuletzt": "2026-06-10",
        "erledigt": [{"tag": "2026-06-10", "quelle": "nachgetragen"}],
    }
    return p.fortschreiben(eintrag, 0.0, date(2026, 11, 1), 4216, zaehler(p, "wartung"))


@pytest.mark.parametrize("weg", ["geloescht", "geaendert"])
@pytest.mark.parametrize("takt_dazwischen", [True, False])
def test_eine_versehentliche_wartung_verschiebt_die_frist_nicht(p, weg, takt_dazwischen):
    wartung, heute = zaehler(p, "wartung"), date(2026, 12, 20)
    eintrag = p.zuletzt_gesetzt(_gemeldete_wartung(p), heute.isoformat(), "taste")
    if takt_dazwischen:
        eintrag = p.fortschreiben(eintrag, 0.0, heute, 4216, wartung)
    if weg == "geloescht":
        eintrag = p.erledigung_entfernt(eintrag, heute.isoformat())
    else:
        eintrag = p.erledigung_geaendert(eintrag, heute.isoformat(), "2026-06-11")
    eintrag = p.fortschreiben(eintrag, 0.0, heute, 4216, wartung)

    assert eintrag["gemeldet"] == "2026-11-01"
    assert p.befund(wartung, eintrag, heute).angaben["datum"] == "2027-02-01"


def test_eine_eingetragene_wartung_kommt_erst_nach_dem_ruecksetzen_neu(p):
    """Steht der Zähler am Kessel noch auf null, gibt es keinen Termin; danach zählt null als neue Meldung."""
    wartung, heute = zaehler(p, "wartung"), date(2026, 12, 20)
    eintrag = p.zuletzt_gesetzt(_gemeldete_wartung(p), heute.isoformat(), "taste")
    for tag in (heute, date(2026, 12, 21)):
        eintrag = p.fortschreiben(eintrag, 0.0, tag, 4216, wartung)
        b = p.befund(wartung, eintrag, tag)
        assert not eintrag["gemeldet"] and "gemeldet" not in b.angaben
        assert (b.status, b.wert) == ("unauffaellig", None)

    eintrag = p.fortschreiben(eintrag, 4216.0, date(2026, 12, 22), 4216, wartung)
    eintrag = p.erledigung_entfernt(eintrag, "2026-12-22")
    assert not eintrag["gemeldet"]
    eintrag = p.fortschreiben(eintrag, 0.0, date(2028, 1, 10), 4216, wartung)
    assert eintrag["gemeldet"] == "2028-01-10"


def test_eine_erledigung_laesst_sich_loeschen(p):
    eintrag = {
        "zuletzt": "2026-11-20",
        "erledigt": [
            {"tag": "2026-10-01", "quelle": "sprung"},
            {"tag": "2026-11-20", "quelle": "taste"},
        ],
    }
    ohne = p.erledigung_entfernt(eintrag, "2026-11-20")
    assert ohne["erledigt"] == [{"tag": "2026-10-01", "quelle": "sprung"}]
    assert ohne["zuletzt"] == "2026-10-01"
    leer = p.erledigung_entfernt(ohne, "2026-10-01")
    assert leer["erledigt"] == [] and "zuletzt" not in leer


def test_ein_ruecksetzen_ueber_mitternacht_ist_eine_erledigung(p):
    """Das Stundenmittel der Rücksetzstunde liegt zwischen alt und neu; es bleibt ein Sprung."""
    reihe = [("2026-10-01 22", 5.0), ("2026-10-01 23", 380.0), ("2026-10-02 00", 757.0)]
    assert p.erledigungen(reihe, zaehler(p), None) == ["2026-10-01"]


def test_seit_service_traegt_den_service_in_die_liste(p):
    gas = p.PFLEGE[6][0]
    neu = p.fortschreiben({"rest": 1800.0}, 2.0, HEUTE, None, gas)
    assert neu["erledigt"] == [{"tag": "2026-11-20", "quelle": "sprung"}]


def test_die_pflege_meldet_ihre_adressen_zum_abruf(lauf):
    """Den Kaminkehrer erkennt der Abruf auch, wenn die Entität der Betriebsart abgeschaltet ist.

    Die Restzähler behalten ihren Takt; schnell gelesen wird nur die Betriebsart.
    """
    coordinator, _ = _bestandsanlage(lauf)
    assert lauf.abruf(coordinator) == {"/1/60/0/2/59/0"}


def wartung(p, **stand):
    """Der Befund der Wartung bei 400 h Rest und 4 h je Tag: nach dem Zähler fällig am 28.02.2027."""
    eintrag = {"rest": 400.0, "verlauf": verlauf(460.0, 4.0, 16)} | stand
    return p.befund(zaehler(p, "wartung"), eintrag, HEUTE)


@pytest.mark.parametrize("zuletzt", [None, "2023-01-01", "2026-10-01"])
def test_die_wartung_richtet_sich_nur_nach_dem_zaehler(p, zuletzt):
    """Wie lange die letzte Wartung her ist, macht sie nicht fällig."""
    b = wartung(p, zuletzt=zuletzt)
    assert (b.angaben["datum"], b.status) == ("2027-02-28", "unauffaellig")
    assert b.angaben["zuletzt"] == zuletzt


def test_ohne_restzaehler_gibt_es_keinen_wartungstermin(p):
    assert wartung(p, rest=None, zuletzt="2025-01-01").grund == "pflege"


def test_nach_der_meldung_gelten_drei_monate(p):
    b = wartung(p, rest=0.0, zuletzt="2025-01-01", gemeldet="2026-11-01")
    assert b.angaben["datum"] == "2027-02-01"


def test_bei_abgestellter_meldung_gibt_es_keinen_termin(p):
    b = wartung(p, abgestellt=True, zuletzt="2023-10-01", rest=0.0)
    assert (b.wert, b.status) == (None, "unauffaellig")
    assert b.angaben["abgestellt"] is True and "datum" not in b.angaben
    assert b.angaben["zuletzt"] == "2023-10-01"


def test_eine_eingetragene_wartung_wartet_auf_den_zaehler_am_kessel(p):
    b = wartung(p, rest=0.0, zuletzt="2026-11-01", quittiert="2026-10-20")
    assert (b.wert, b.status) == (None, "unauffaellig")
    assert b.angaben["quittiert"] is True


def austragung(p):
    return next(x for x in p.PFLEGE[9] if x.art == "ascheaustragung")


def ausgetragen(p, tage: int, je_tag: float = 20.0, voll: float = 60.0):
    """Stündliche Messung über `tage` Tage; der Rest springt bei null auf `voll`."""
    eintrag, rest = {}, 30.0
    for tag in range(tage):
        for _ in range(24):
            rest -= je_tag / 24
            rest += voll if rest < 0 else 0.0
            heute = HEUTE - timedelta(days=tage - 1 - tag)
            eintrag = p.fortschreiben(eintrag, round(rest, 3), heute, 65535, austragung(p))
    return eintrag


def test_der_verbrauch_zaehlt_ueber_die_austragung_hinweg(p):
    eintrag = ausgetragen(p, 16)
    b = p.befund(austragung(p), eintrag, HEUTE)
    assert b.angaben["kg_je_tag"] == pytest.approx(20.0, abs=0.5)
    assert b.angaben["rest_kg"] == eintrag["rest"]
    assert 0 <= b.wert <= 3
    # Niemand muss etwas tun: kein Hinweis, keine Liste der Erledigungen.
    assert b.status == "unauffaellig"
    assert "erledigt" not in eintrag and eintrag["zuletzt"] <= HEUTE.isoformat()


def test_eine_kleiner_gestellte_menge_zaehlt_nicht_als_verbrauch(p):
    """Sonst käme nach jeder Austragung der Unterschied zur alten Menge als Verbrauch dazu."""
    eintrag, rest = {}, 100.0
    for tag in range(16):
        voll = 100.0 if tag < 8 else 40.0
        for _ in range(24):
            rest -= 20.0 / 24
            rest += voll if rest < 0 else 0.0
            heute = HEUTE - timedelta(days=15 - tag)
            eintrag = p.fortschreiben(eintrag, round(rest, 3), heute, 65535, austragung(p))
    b = p.befund(austragung(p), eintrag, HEUTE)
    assert b.angaben["kg_je_tag"] == pytest.approx(20.0, abs=0.5)


def test_eine_austragung_waehrend_heatnexus_aus_war_gilt_nicht_als_kleinere_menge(p):
    """Von 30 über die Austragung auf 60 bei 100 voll sind 70 kg verbraucht."""
    eintrag = p.fortschreiben({}, 100.0, HEUTE - timedelta(days=5), 65535, austragung(p))
    eintrag = p.fortschreiben(eintrag, 30.0, HEUTE - timedelta(days=4), 65535, austragung(p))
    eintrag = p.fortschreiben(eintrag, 60.0, HEUTE, 65535, austragung(p))
    assert eintrag["verbraucht"] == 140.0
    assert eintrag["hoechst"] == 100.0
    # Die nächste Austragung wurde gesehen; die Menge ist unverändert.
    eintrag = p.fortschreiben(eintrag, 0.0, HEUTE, 65535, austragung(p))
    eintrag = p.fortschreiben(eintrag, 100.0, HEUTE, 65535, austragung(p))
    assert (eintrag["verbraucht"], eintrag["hoechst"], eintrag["kleiner"]) == (200.0, 100.0, None)


def test_die_austragung_sammelt_zuerst(p):
    assert p.befund(austragung(p), ausgetragen(p, 4), HEUTE).status == "sammelt"


def test_im_notbetrieb_gibt_es_kein_datum(p):
    b = p.befund(austragung(p), ausgetragen(p, 16) | {"gesperrt": True}, HEUTE)
    assert b.wert is None and b.angaben["gesperrt"] is True


def _biowin(lauf, werte):
    from types import SimpleNamespace

    beschreibungen = [
        {"oid": f"/1/60/0{a}", "fct_type": 9, "device_id": "bio"}
        for a in ("/20/63/0", "/43/95/0", "/43/95/0", "/40/28/0", "/2/0/0")
    ]
    daten = {"devices": beschreibungen, "oids": {f"/1/60/0{a}": w for a, w in werte.items()}}
    return SimpleNamespace(data=daten, client=SimpleNamespace(geraeteklasse={}))


@pytest.mark.parametrize(("alarm", "schalter"), [("320", "0"), ("324", "1"), ("0", "1")])
def test_messen_liest_notbetrieb_und_schalter(lauf, alarm, schalter):
    archiv = load_standalone("befund.archiv").Archiv()
    c = _biowin(lauf, {"/20/63/0": "900", "/43/95/0": "12", "/40/28/0": schalter, "/2/0/0": alarm})
    lauf.messen(c, archiv, HEUTE)
    assert archiv.pflege_eintrag("/1/60/0", "ascheaustragung")["gesperrt"] is (alarm == "320")
    assert archiv.pflege_eintrag("/1/60/0", "wartung")["abgestellt"] is (schalter == "0")


def test_ein_ungelesener_schalter_laesst_den_stand_stehen(lauf):
    """Nach dem Start fehlt der Wert im ersten Takt; der gemerkte Zustand gilt weiter."""
    archiv = load_standalone("befund.archiv").Archiv()
    werte = {"/20/63/0": "900", "/43/95/0": "12"}
    lauf.messen(_biowin(lauf, werte | {"/40/28/0": "0", "/2/0/0": "320"}), archiv, HEUTE)
    lauf.messen(_biowin(lauf, werte), archiv, HEUTE)
    assert archiv.pflege_eintrag("/1/60/0", "wartung")["abgestellt"] is True
    assert archiv.pflege_eintrag("/1/60/0", "ascheaustragung")["gesperrt"] is True


def test_die_frist_beginnt_erst_mit_eingeschalteter_meldung(lauf):
    archiv = load_standalone("befund.archiv").Archiv()
    lauf.messen(_biowin(lauf, {"/20/63/0": "0", "/40/28/0": "0"}), archiv, date(2026, 8, 1))
    assert archiv.pflege_eintrag("/1/60/0", "wartung")["gemeldet"] is None
    lauf.messen(_biowin(lauf, {"/20/63/0": "0", "/40/28/0": "1"}), archiv, HEUTE)
    assert archiv.pflege_eintrag("/1/60/0", "wartung")["gemeldet"] == HEUTE.isoformat()


def test_austragung_schalter_und_alarmcode_werden_gelesen(lauf):
    assert lauf.abruf(_biowin(lauf, {})) == {
        "/1/60/0/43/95/0",
        "/1/60/0/40/28/0",
        "/1/60/0/2/0/0",
    }


def test_die_austragung_traegt_nur_den_termin(lauf):
    c = _biowin(lauf, {})
    assert [z.pflege.art for z in lauf.ziele_mit_entitaet(c)].count("ascheaustragung") == 1
    eigene = {k: d for k, d in lauf.kennungen(c).items() if "ascheaustragung" in k}
    assert eigene == {"bio-befund-pflege-ascheaustragung": "sensor"}


def _kessel(lauf, werte, fct=9, klasse="1415"):
    from types import SimpleNamespace

    arten = {9: ("/20/61/0", "/20/62/0"), 25: ("/39/91/0", "/39/92/0")}[fct]
    beschreibungen = [{"oid": f"/1/60/0{a}", "fct_type": fct, "device_id": "kessel"} for a in arten]
    daten = {"devices": beschreibungen, "oids": {f"/1/60/0{a}": w for a, w in werte.items()}}
    return SimpleNamespace(data=daten, client=SimpleNamespace(geraeteklasse={"60": klasse}))


def _bis_notbetrieb(p, lauf, staende, adresse="/20/61/0", art="reinigung", **kessel):
    """Die Stände `(Rest, Betriebsstunden, Streikbetrieb)` messen; danach Notbetrieb und Stunden."""
    archiv = load_standalone("befund.archiv").Archiv()
    for rest, bh, streik in staende:
        werte = {adresse: rest, "/2/81/0": bh, "/41/51/0": streik}
        c = _kessel(lauf, {a: w for a, w in werte.items() if w is not None}, **kessel)
        lauf.messen(c, archiv, HEUTE)
    pflege = next(z.pflege for z in lauf.pflegeziele_von(c) if z.pflege.art == art)
    angaben = p.befund(pflege, archiv.pflege_eintrag("/1/60/0", art), HEUTE).angaben
    return angaben.get("notbetrieb", False), angaben.get("notbetrieb_in_h")


@pytest.mark.parametrize(
    ("staende", "stunden"),
    [
        ([("5", "1000", None), ("0", "1009", "1")], (True, 96)),
        # Nach dem Ablauf zählen nur noch die Betriebsstunden, auch über eine Pause hinweg.
        ([("5", "1000", None), ("0", "1009", "1"), ("0", "1104", None)], (True, 1)),
        # Läuft der Zähler in einer Pause ab, steht der Zeitpunkt nicht fest.
        ([("60", "1000", None), ("0", "1120", "1")], (True, None)),
        ([("60", "1000", None), ("0", "1120", "1"), ("0", "1121", "1")], (True, None)),
        # Spätestens mit dem ersten Abruf ohne Rest ist er abgelaufen.
        ([("5", "1000", None), ("0", "1002", "1"), ("0", "1012", None)], (True, 90)),
        # Sind die Stunden um, steht keine Zahl mehr da.
        ([("5", "1000", None), ("0", "1005", "1"), ("0", "1105", "1")], (True, None)),
        ([("5", "1000", None), ("0", "1004", "0")], (False, None)),
        # Solange der Schalter nicht gelesen ist, steht nichts da.
        ([("5", "1000", None), ("0", "1004", None)], (False, None)),
        # Wann der Zähler ablief, hat niemand gesehen.
        ([("0", "1004", "1")], (True, None)),
        ([("5", "1000", "1"), ("0", "1050", "1"), ("300", "1060", "1")], (False, None)),
        # Ein getauschter Automat beginnt die Betriebsstunden von vorn.
        ([("5", "1000", "1"), ("0", "3", "1")], (True, None)),
        ([("5", "1000", "1"), ("0", "3", "1"), ("0", "1010", "1")], (True, None)),
    ],
)
def test_streikbetrieb_kuendigt_den_notbetrieb_an(p, lauf, staende, stunden):
    assert _bis_notbetrieb(p, lauf, staende) == stunden


def test_der_notbetrieb_nennt_stunden_nur_wo_sie_belegt_sind(p, lauf):
    staende = [("5", "1000", None), ("0", "1010", "1")]
    purowin = {"adresse": "/39/91/0", "art": "asche", "fct": 25, "klasse": "1414"}
    assert _bis_notbetrieb(p, lauf, staende, **purowin) == (True, None)
    assert _bis_notbetrieb(p, lauf, staende, klasse="1403") == (False, None)


@pytest.mark.parametrize(
    ("rest", "klasse", "gelesen"), [("0", "1415", True), ("5", "1415", False), ("0", "1403", False)]
)
def test_den_streikbetrieb_liest_erst_eine_ueberfaellige_pflege(lauf, rest, klasse, gelesen):
    c = _kessel(lauf, {"/20/61/0": rest, "/20/62/0": "400"}, klasse=klasse)
    assert ("/1/60/0/41/51/0" in lauf.abruf(c)) is gelesen


KESSEL = "/1/60/0"


def _pflege_nach_takt(lauf, archiv, klasse, fct, werte, heute, asche_max=168):
    """Einen Takt messen und die Pflege des Kessels auswerten; `werte` je Adresse `gn/mn`."""
    from types import SimpleNamespace

    oids = {f"{KESSEL}/{gnmn}/0": wert for gnmn, wert in werte.items()}
    beschreibungen = [
        {
            "oid": oid,
            "fct_type": fct,
            "device_id": "kessel",
            "max": asche_max if "/39/91/" in oid else None,
        }
        for oid in oids
    ]
    coordinator = SimpleNamespace(
        data={"devices": beschreibungen, "oids": oids},
        client=SimpleNamespace(geraeteklasse={"60": klasse}),
    )
    lauf.messen(coordinator, archiv, heute)
    auswertung = load_standalone("befund.auswertung")
    kontext = auswertung.Kontext("AT", pflege=lauf.geraete(coordinator), heute=heute)
    (abschnitt,) = auswertung.anlage(archiv, kontext)["abschnitte"]
    return {b["art"].removeprefix("pflege_"): b for b in abschnitt["befunde"]}


def _pelletskessel(je_stunde, tage=16, stunden=5.0, rest=195.0, heute=HEUTE):
    """Ein Archiv mit Vorjahr und einem Restzähler, der je Betriebsstunde um `je_stunde` sinkt."""
    archiv = load_standalone("befund.archiv").Archiv()
    archiv.tage_k[KESSEL] = {
        (heute - timedelta(days=i)).isoformat(): {"bh": 9000.0 - stunden * i} for i in range(1, 380)
    }
    reste = verlauf(rest + je_stunde * stunden * tage, je_stunde * stunden, tage + 1, heute)
    archiv.pflege_setzen(KESSEL, "reinigung", {"rest": rest, "verlauf": reste})
    return archiv


@pytest.mark.parametrize("klasse", ["1403", "1407", "140a", "140b", "140c", "1415"])
def test_reinigung_nach_brennstoff_rechnet_nicht_mit_betriebsstunden(lauf, klasse):
    """Bei 5 h am Tag und wenig Last reichen 195 h Rest länger als 39 Tage."""
    archiv = _pelletskessel(je_stunde=0.6)
    b = _pflege_nach_takt(lauf, archiv, klasse, 9, {"20/61": "195"}, HEUTE)["reinigung"]
    assert b["wert"] == 65.0
    assert b["angaben"]["vorjahr"] is True


def test_ein_zaehler_nach_betriebsstunden_behaelt_seinen_termin(lauf):
    """Sinkt der Zähler um eine Stunde je Betriebsstunde, ändert die Gewichtung nichts."""
    b = _pflege_nach_takt(lauf, _pelletskessel(1.0), "1415", 9, {"20/61": "195"}, HEUTE)
    assert b["reinigung"]["wert"] == 39.0


def test_unbekannte_geraeteklasse_rechnet_weiter_mit_betriebsstunden(lauf):
    b = _pflege_nach_takt(lauf, _pelletskessel(0.6), "2015", 9, {"20/61": "195"}, HEUTE)
    assert b["reinigung"]["wert"] == 39.0


def test_ohne_genug_betriebsstunden_gilt_die_abnahme_des_zaehlers(lauf):
    archiv = _pelletskessel(je_stunde=0.6, stunden=1.0, rest=60.0)
    b = _pflege_nach_takt(lauf, archiv, "1415", 9, {"20/61": "60"}, HEUTE)["reinigung"]
    assert b["angaben"]["vorjahr"] is False
    assert b["wert"] == 100.0


def test_im_sommer_gilt_das_zuletzt_gelernte_verhaeltnis(lauf):
    archiv = _pelletskessel(je_stunde=0.6, stunden=1.0, rest=60.0)
    eintrag = archiv.pflege_eintrag(KESSEL, "reinigung")
    archiv.pflege_setzen(KESSEL, "reinigung", eintrag | {"je_stunde": 0.5})
    b = _pflege_nach_takt(lauf, archiv, "1415", 9, {"20/61": "60"}, HEUTE)["reinigung"]
    assert (b["angaben"]["vorjahr"], b["wert"]) == (True, 120.0)


def test_quittung_und_stillstand_zaehlen_nicht_zum_verhaeltnis(p):
    """Ein Sprung nach oben, ein verstelltes Intervall und ein Zähler auf null fallen heraus."""
    tage = {(HEUTE - timedelta(days=i)).isoformat(): {"bh": 900.0 - 10 * i} for i in range(1, 12)}
    reste = [40, 34, 28, 650, 644, 638, 300, 294, 288, 0, 0]
    lauf_ = {(HEUTE - timedelta(days=11 - i)).isoformat(): r for i, r in enumerate(reste)}
    assert p.je_betriebsstunde({k: float(r) for k, r in lauf_.items()}, tage, HEUTE) == 0.6
    assert p.je_betriebsstunde(lauf_, {}, HEUTE) is None


def _purowin(lauf, asche, haupt, korrektur="-40", **mehr):
    """PuroWIN mit 168 h Intervall bis zur Asche, die 6 h am Tag läuft."""
    archiv = load_standalone("befund.archiv").Archiv()
    for art, rest in (("asche", asche), ("hauptreinigung", haupt)):
        stand = {"rest": float(rest), "verlauf": verlauf(rest + 96.0, 6.0, 17)}
        archiv.pflege_setzen(KESSEL, art, stand)
    werte = {"39/91": str(asche), "39/92": str(haupt), **mehr}
    if korrektur is not None:
        werte["14/75"] = korrektur
    return _pflege_nach_takt(lauf, archiv, "1414", 25, werte, HEUTE)


def test_purowin_meldet_die_hauptreinigung_mit_der_asche(lauf):
    """Bleiben beim Ablauf der Asche unter 90 % ihres Intervalls, gilt ihr Termin für beide."""
    b = _purowin(lauf, 85, 130)
    asche, haupt = b["asche"], b["hauptreinigung"]
    assert haupt["wert"] == asche["wert"] == 15.0
    assert haupt["angaben"]["datum"] == asche["angaben"]["datum"]
    assert haupt["angaben"]["zugleich"] is True
    # Der Rest bleibt, wie ihn die Steuerung meldet.
    assert haupt["angaben"]["rest_h"] == 130.0


def test_mit_aschetonne_bleibt_die_hauptreinigung_bei_ihrem_zaehler(lauf):
    haupt = _purowin(lauf, 85, 130, **{"39/57": "0"})["hauptreinigung"]
    assert haupt["wert"] == 22.0
    assert "zugleich" not in haupt["angaben"]


@pytest.mark.parametrize(
    ("asche", "haupt", "korrektur", "zugleich"),
    [
        (85, 236, "-40", True),  # 151 h unter 151,2 h
        (85, 237, "-40", False),  # 152 h
        (85, 210, "20", True),  # 125 h unter 90 % von 140 h
        (85, 212, "20", False),  # 127 h
        (85, 80, "-40", False),  # die Hauptreinigung läuft zuerst ab
        (0, 45, "-40", True),
        (85, 130, None, False),  # ohne gelesene Betreiberebene
    ],
)
def test_zusammengelegt_wird_nur_unter_der_schwelle(lauf, asche, haupt, korrektur, zugleich):
    befund = _purowin(lauf, asche, haupt, korrektur)["hauptreinigung"]
    assert befund["angaben"].get("zugleich", False) is zugleich


@pytest.mark.parametrize(
    ("davor", "danach", "haupt", "zugleich"),
    [
        ("50", "0", 285, False),  # 200 h sind mehr als 90 % von 168 h
        ("50", "0", 235, True),  # 150 h
        ("-20", "-20", 235, False),  # eine Verkürzung bleibt beim kleineren Wert
        ("0", "50", 285, False),
    ],
)
def test_eine_neue_korrektur_gilt_ab_der_naechsten_entleerung(lauf, davor, danach, haupt, zugleich):
    """Der höchste Rest aus der Zeit einer größeren Korrektur bestimmt das Intervall nicht mehr."""
    archiv = load_standalone("befund.archiv").Archiv()
    takte = []
    # Zwei Zyklen zu 6 h am Tag; der zweite steht zuletzt bei 85 h.
    for korrektur, bis in ((davor, 0), (danach, 85)):
        voll = round(168 * (1 + int(korrektur) / 100))
        takte += [(rest, korrektur) for rest in range(voll, bis - 1, -6)]
    takte[-1] = (85, danach)
    for vor, (asche, korrektur) in zip(range(len(takte) - 1, -1, -1), takte, strict=True):
        werte = {"39/91": str(asche), "39/92": str(haupt + 6 * vor), "14/75": korrektur}
        befunde = _pflege_nach_takt(
            lauf, archiv, "1414", 25, werte, HEUTE - timedelta(days=vor), asche_max=None
        )
    assert befunde["hauptreinigung"]["angaben"].get("zugleich", False) is zugleich
