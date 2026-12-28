"""Adaptive Heizkurve: wann sie senkt, hält, hebt und wann sie zurückgeht.

Geprüft wird vor allem das Gegenteil eines Schritts: Eine zu tiefe Kurve macht Räume kalt,
ein Pendeln schreibt ständig an die Steuerung.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
import random
import re
from zoneinfo import ZoneInfo

import pytest

from .conftest import load_standalone

TZ = timezone(timedelta(hours=1))
START = datetime(2026, 12, 2, 6, 0, tzinfo=TZ)
TAKT = timedelta(minutes=5)


@pytest.fixture(scope="module")
def m():
    load_standalone("automatik")
    return load_standalone("automatik.heizkurve")


def probe(m, ist=21.0, ziel=21.0, anf=20.0, **felder):
    return m.Probe(ist, ziel, anf, **felder)


def laufen(m, proben, dauer, stand=None, spuren=None, ab=START, **umfeld):
    """Takte über `dauer`; `proben` ist ein Wörterbuch oder eine Funktion der Zeit."""
    stand = stand or m.Stand()
    spuren = spuren or m.Spuren()
    schritte, ergebnis = [], None
    zeit = ab
    while zeit <= ab + dauer:
        aktuell = proben(zeit) if callable(proben) else proben
        ergebnis = m.takt(stand, spuren, aktuell, m.Umfeld(jetzt=zeit, **umfeld))
        stand, spuren = ergebnis.stand, ergebnis.spuren
        if ergebnis.schritt:
            schritte.append((zeit, ergebnis.schritt, stand.verschiebung))
        zeit += TAKT
    return ergebnis, schritte


def ruhig(m):
    return {"bad": probe(m, anf=30.0), "kueche": probe(m, anf=10.0)}


def test_ruhige_raeume_am_ziel_senken_nach_zwei_stunden_um_einen_schritt(m):
    ergebnis, schritte = laufen(m, ruhig(m), timedelta(hours=2))
    assert [s[1] for s in schritte] == ["senken"]
    assert ergebnis.verschiebung == -0.5
    assert ergebnis.fuehrend == "bad"


@pytest.mark.parametrize("tag", [(2027, 3, 28), (2026, 10, 25)], ids=["fruehjahr", "herbst"])
def test_der_waechter_misst_an_der_umstellung_echte_minuten(m, tag):
    """Die halbe Stunde zählt nach der echten Zeit, nicht nach der Wanduhr."""
    kalt_ab = datetime(*tag, 0, 45, tzinfo=UTC)
    stand, spuren = m.Stand(verschiebung=-1.0), m.Spuren()
    proben = {"bad": probe(m, ist=20.0, anf=100.0), "kueche": probe(m, anf=10.0)}
    minuten = 0
    while stand.verschiebung < 0:
        jetzt = (kalt_ab + timedelta(minutes=minuten)).astimezone(ZoneInfo("Europe/Vienna"))
        ergebnis = m.takt(stand, spuren, proben, m.Umfeld(jetzt=jetzt))
        stand, spuren = ergebnis.stand, ergebnis.spuren
        minuten += 5
    assert minuten - 5 == 30
    assert stand.gesperrt_tag == datetime(*tag).date().isoformat()


def test_ohne_fuehrenden_raum_nennt_die_begruendung_zu_wenige_werte(m):
    ergebnis, _ = laufen(m, ruhig(m), timedelta(0))
    assert ergebnis.fuehrend is None
    assert ergebnis.begruendung == "Noch zu wenige Werte – Heizkurve hält ±0,0 K."


def test_vor_zwei_stunden_werten_senkt_sie_nicht(m):
    _, schritte = laufen(m, ruhig(m), timedelta(minutes=80))
    assert schritte == []


def test_ein_raum_mit_hoher_anforderung_haelt_die_kurve(m):
    proben = {"bad": probe(m, anf=75.0), "kueche": probe(m, anf=10.0)}
    ergebnis, schritte = laufen(m, proben, timedelta(hours=6))
    assert schritte == []
    assert ergebnis.verschiebung == 0.0
    assert "fordert 75 %" in ergebnis.begruendung


def test_ein_raum_unter_ziel_haelt_auch_bei_wenig_anforderung(m):
    proben = {"bad": probe(m, ist=20.6, anf=30.0), "kueche": probe(m, anf=10.0)}
    ergebnis, schritte = laufen(m, proben, timedelta(hours=4))
    assert schritte == []
    assert ergebnis.begruendung.startswith("Nicht alle Räume am Ziel")


def test_zwischen_zwei_schritten_liegen_zwei_stunden_und_hoechstens_zwei_senkschritte_je_tag(m):
    _, schritte = laufen(m, ruhig(m), timedelta(hours=12))
    zeiten = [s[0] for s in schritte]
    assert len(zeiten) == 2
    assert zeiten[1] - zeiten[0] >= timedelta(hours=2)


def test_nicht_tiefer_als_der_spielraum(m):
    stand = m.Stand(verschiebung=-1.0)
    ergebnis, schritte = laufen(m, ruhig(m), timedelta(hours=4), stand=stand, grenze_k=-1.0)
    assert schritte == []
    assert "mehr Absenkung ist nicht erlaubt" in ergebnis.begruendung


def test_ein_kleinerer_spielraum_holt_eine_tiefere_verschiebung_zurueck(m):
    """Bleibt nur ein Thermostat übrig, gilt dessen Grenze auch für die laufende Verschiebung."""
    stand = m.Stand(verschiebung=-2.0)
    ergebnis, schritte = laufen(m, ruhig(m), timedelta(minutes=10), stand=stand, grenze_k=-1.0)
    assert ergebnis.verschiebung == -1.0
    assert [s[1] for s in schritte] == ["heben"]


def test_ein_voll_anfordernder_kalter_raum_hebt_und_setzt_einen_boden(m):
    stand = m.Stand(verschiebung=-1.5)
    proben = {"bad": probe(m, ist=20.6, anf=95.0), "kueche": probe(m, anf=10.0)}
    ergebnis, schritte = laufen(m, proben, timedelta(hours=2), stand=stand)
    assert [s[1] for s in schritte] == ["heben"]
    assert ergebnis.verschiebung == -1.0
    assert ergebnis.stand.boden == -1.0


def test_ohne_verschiebung_hebt_sie_nie_ueber_das_programm(m):
    proben = {"bad": probe(m, ist=20.0, anf=100.0)}
    ergebnis, schritte = laufen(m, proben, timedelta(hours=4))
    assert schritte == []
    assert ergebnis.verschiebung == 0.0


def test_der_boden_verhindert_das_senken_bis_er_nach_zwei_tagen_sinkt(m):
    stand = m.Stand(verschiebung=-1.0, boden=-1.0, boden_seit=START, boden_at=3.0)
    _, schritte = laufen(m, ruhig(m), timedelta(hours=30), stand=stand, at_gedaempft=3.0)
    assert schritte == []
    ergebnis, schritte = laufen(
        m,
        ruhig(m),
        timedelta(hours=4),
        stand=stand,
        ab=START + timedelta(hours=48),
        at_gedaempft=3.0,
    )
    assert [s[1] for s in schritte] == ["senken"]
    assert ergebnis.verschiebung == -1.5


def test_steigt_die_gedaempfte_at_um_zwei_kelvin_faellt_der_boden(m):
    stand = m.Stand(verschiebung=-1.0, boden=-1.0, boden_seit=START, boden_at=3.0)
    ergebnis, schritte = laufen(m, ruhig(m), timedelta(hours=2), stand=stand, at_gedaempft=5.0)
    assert [s[1] for s in schritte] == ["senken"]
    assert ergebnis.stand.boden is None


def test_eine_zielerhoehung_sperrt_das_senken_zwei_stunden(m):
    erhoeht = START + timedelta(hours=1)

    def proben(zeit):
        hoch = zeit >= erhoeht
        return {
            "bad": probe(m, ziel=21.5 if hoch else 21.0, ist=21.5 if hoch else 21.0),
            "kueche": probe(m, anf=10.0),
        }

    _, schritte = laufen(m, proben, timedelta(hours=5))
    assert schritte
    assert schritte[0][0] >= erhoeht + timedelta(hours=2)


def test_ein_aufheizender_raum_hebt_nicht(m):
    stand = m.Stand(verschiebung=-1.0)

    def proben(zeit):
        return {"bad": probe(m, ziel=22.0 if zeit > START else 21.0, ist=21.0, anf=100.0)}

    _, schritte = laufen(m, proben, timedelta(minutes=115), stand=stand)
    assert schritte == []


def test_nach_fenster_zu_zaehlt_der_raum_zwei_stunden_als_erholend(m):
    def proben(zeit):
        offen = START + timedelta(hours=1) <= zeit < START + timedelta(hours=1, minutes=20)
        return {"bad": probe(m, fenster=offen), "kueche": probe(m, anf=10.0)}

    ergebnis, schritte = laufen(m, proben, timedelta(hours=3))
    assert schritte == []
    assert "heizt auf" in ergebnis.begruendung


def test_der_waechter_setzt_auf_null_und_sperrt_bis_morgen(m):
    stand = m.Stand(verschiebung=-1.5)

    def proben(zeit):
        kalt = zeit >= START + timedelta(minutes=30)
        return {"bad": probe(m, ist=20.3 if kalt else 21.0, anf=60.0), "kueche": probe(m)}

    ergebnis, schritte = laufen(m, proben, timedelta(hours=1, minutes=5), stand=stand)
    assert [s[1] for s in schritte] == ["zurueck"]
    assert ergebnis.verschiebung == 0.0
    assert ergebnis.stand.gesperrt_tag == START.date().isoformat()
    assert ergebnis.stand.boden == -1.0
    ergebnis, schritte = laufen(
        m, ruhig(m), timedelta(hours=8), stand=ergebnis.stand, ab=START + timedelta(hours=4)
    )
    assert schritte == []
    assert "gesperrt" in ergebnis.begruendung


def test_ein_kalter_raum_ohne_anforderung_loest_den_waechter_nicht_aus(m):
    stand = m.Stand(verschiebung=-1.0)
    proben = {"kind": probe(m, ist=19.0, anf=0.0), "bad": probe(m, anf=10.0)}
    _, schritte = laufen(m, proben, timedelta(hours=1), stand=stand)
    assert "zurueck" not in [s[1] for s in schritte]


def test_mit_zu_wenigen_gezaehlten_raeumen_senkt_sie_nicht(m):
    proben = {
        "bad": probe(m, anf=10.0),
        "a": probe(m, gueltig=False),
        "b": probe(m, gueltig=False),
        "c": probe(m, fenster=True),
    }
    ergebnis, schritte = laufen(m, proben, timedelta(hours=3), raum_fehlt=timedelta(days=1))
    assert schritte == []
    assert "Zu wenige Räume" in ergebnis.begruendung


def test_fehlt_die_mehrheit_zu_lange_geht_die_kurve_auf_null(m):
    stand = m.Stand(verschiebung=-1.0)
    proben = {"bad": probe(m), "a": probe(m, gueltig=False), "b": probe(m, gueltig=False)}
    ergebnis, schritte = laufen(m, proben, timedelta(minutes=20), stand=stand)
    assert [s[1] for s in schritte] == ["zurueck"]
    assert ergebnis.begruendung.startswith("Raumwerte fehlen")


def test_fehlt_der_raum_der_zuletzt_fuehrte_senkt_sie_nicht(m):
    stand = m.Stand(fuehrer=(("bad", START - timedelta(hours=3)),))
    proben = {
        "bad": probe(m, gueltig=False),
        "kueche": probe(m, anf=10.0),
        "flur": probe(m, anf=5.0),
    }
    ergebnis, schritte = laufen(m, proben, timedelta(hours=3), stand=stand)
    assert schritte == []
    assert "fehlt" in ergebnis.begruendung


def test_ein_anderer_eingriff_setzt_auf_null_und_sie_beginnt_neu(m):
    stand = m.Stand(verschiebung=-1.0, letzter_schritt=START)
    ergebnis, schritte = laufen(m, ruhig(m), timedelta(0), stand=stand, zuruecksetzen="Heizpause")
    assert schritte[0][1] == "zurueck"
    assert ergebnis.stand.letzter_schritt is None


def test_warten_haelt_die_verschiebung(m):
    stand = m.Stand(verschiebung=-1.0)
    ergebnis, schritte = laufen(
        m, ruhig(m), timedelta(hours=3), stand=stand, warten="Absenkbetrieb"
    )
    assert schritte == []
    assert ergebnis.verschiebung == -1.0
    assert ergebnis.begruendung == "Absenkbetrieb – Heizkurve hält −1,0 K."


def test_ein_einziger_raum_ueber_ziel_senkt_nicht(m):
    proben = {"wohnen": probe(m, ist=21.6, anf=0.0)}
    ergebnis, schritte = laufen(m, proben, timedelta(hours=3))
    assert schritte == []
    assert "Sonne oder Ofen" in ergebnis.begruendung


def test_fuehrt_ein_raum_mit_fremdwaerme_senkt_sie_nicht(m):
    proben = {"wohnen": probe(m, anf=40.0, fremdwaerme=True), "kueche": probe(m, anf=10.0)}
    ergebnis, schritte = laufen(m, proben, timedelta(hours=3))
    assert schritte == []
    assert ergebnis.begruendung == "Fremdwärme in wohnen – Heizkurve hält ±0,0 K."


def test_fremdwaerme_im_raum_ohne_fuehrung_haelt_das_senken_nicht_auf(m):
    proben = {"wohnen": probe(m, ist=22.0, anf=0.0, fremdwaerme=True), "kueche": probe(m, anf=30.0)}
    _, schritte = laufen(m, proben, timedelta(hours=2))
    assert [s[1] for s in schritte] == ["senken"]


def test_mit_fremdwaerme_in_der_haelfte_der_raeume_senkt_sie_nicht(m):
    proben = {
        "wohnen": probe(m, ist=22.0, anf=0.0, fremdwaerme=True),
        "essen": probe(m, ist=22.0, anf=0.0, fremdwaerme=True),
        "kueche": probe(m, anf=30.0),
    }
    ergebnis, schritte = laufen(m, proben, timedelta(hours=3))
    assert schritte == []
    assert ergebnis.begruendung.startswith("Fremdwärme in wohnen")


def test_einziger_raum_mit_fremdwaerme_senkt_nicht(m):
    proben = {"wohnen": probe(m, ist=21.2, anf=10.0, fremdwaerme=True)}
    ergebnis, schritte = laufen(m, proben, timedelta(hours=3))
    assert schritte == []
    assert ergebnis.begruendung.startswith("Fremdwärme in wohnen")


def test_fremdwaerme_haelt_das_heben_nicht_auf(m):
    proben = {
        "wohnen": probe(m, ist=20.5, anf=95.0, fremdwaerme=True),
        "kueche": probe(m, anf=10.0),
    }
    _, schritte = laufen(m, proben, timedelta(hours=2), stand=m.Stand(verschiebung=-1.0))
    assert [s[1] for s in schritte] == ["heben"]


def _ofen_aus(m, aus_ab, wohnen_danach):
    """Wohnen führt mit Ofen bis `aus_ab`, danach ohne Ofen mit der Probe `wohnen_danach`."""

    def proben(zeit):
        wohnen = probe(m, anf=40.0, fremdwaerme=True) if zeit < aus_ab else wohnen_danach
        return {"wohnen": wohnen, "kueche": probe(m, anf=10.0)}

    return proben


def test_nach_dem_ofen_haelt_die_nachwaerme_das_senken_auf(m):
    aus = START + timedelta(hours=2)
    ergebnis, schritte = laufen(
        m, _ofen_aus(m, aus, probe(m, ist=21.5, anf=0.0)), timedelta(hours=8)
    )
    assert schritte == []
    assert ergebnis.begruendung == "Nachwärme in wohnen – Heizkurve hält ±0,0 K."


def test_die_nachwaerme_endet_sobald_der_raum_wieder_anfordert(m):
    aus = START + timedelta(hours=2)
    _, schritte = laufen(m, _ofen_aus(m, aus, probe(m, anf=20.0)), timedelta(hours=3))
    assert [(s[0], s[1]) for s in schritte] == [(aus, "senken")]


def test_die_nachwaerme_endet_nach_zwoelf_stunden(m):
    aus = START + timedelta(hours=2)
    _, schritte = laufen(m, _ofen_aus(m, aus, probe(m, ist=21.5, anf=0.0)), timedelta(hours=15))
    assert schritte[0][1] == "senken"
    # Die letzte Ofenstunde endet einen Takt vor `aus`; ab dort zählen die zwölf Stunden.
    assert schritte[0][0] == aus - TAKT + timedelta(hours=12)


def test_offene_fenster_heissen_nicht_fremdwaerme(m):
    proben = {
        "wohnen": probe(m, ist=22.0, anf=0.0, fremdwaerme=True),
        "bad": probe(m, fenster=True),
        "kueche": probe(m, fenster=True),
    }
    ergebnis, _ = laufen(m, proben, timedelta(hours=3))
    assert ergebnis.begruendung.startswith("Zu wenige Räume gezählt")


@pytest.mark.parametrize(
    ("raeume", "alle", "tage", "erwartet"),
    [
        (4, True, 20, -2.0),
        (4, True, 8, -2.0),
        (1, True, 20, -1.0),
        (4, False, 20, -1.0),
        (4, True, 6, -1.0),
        (4, True, None, -1.0),
    ],
)
def test_der_spielraum_ist_mit_wenig_sicht_und_in_der_ersten_schreibwoche_klein(
    m, raeume, alle, tage, erwartet
):
    """`tage` zählt ab dem ersten Schreiben; ohne Schreiben gilt die erste Woche noch."""
    erstes = None if tage is None else START - timedelta(days=tage)
    assert m.spielraum(raeume, alle, erstes, START) == erwartet


def test_die_ersten_sieben_tage_schreibt_sie_nicht(m):
    assert m.schreibt_ab(START) == START + timedelta(days=7)


# --- Nachspiel aus dem Verlauf ----------------------------------------------

SEIT = datetime(2026, 12, 9, 12, 0, tzinfo=TZ)


def nachspiel(m, proben, tage=7, umfeld=None):
    """Die Takte der `tage` 24-h-Blöcke vor `SEIT`; `proben` und `umfeld` auch als Funktion der Zeit."""
    umfeld = umfeld or {}
    zeiten = []
    zeit = SEIT - timedelta(days=tage)
    while zeit < SEIT:
        zeiten.append(zeit)
        zeit += TAKT
    je_takt = [proben(z) if callable(proben) else proben for z in zeiten]
    umfelder = [
        m.Umfeld(jetzt=z, grenze_k=-1.0, **(umfeld(z) if callable(umfeld) else umfeld))
        for z in zeiten
    ]
    return m.nachspielen(SEIT, je_takt, umfelder), je_takt, umfelder


def test_sieben_volle_bloecke_schreiben_ab_dem_einschalten(m):
    (_, _, tage), _, _ = nachspiel(m, ruhig(m))
    assert tage == 7
    assert m.schreibt_ab(SEIT, tage) == SEIT


def test_drei_volle_bloecke_schreiben_vier_tage_spaeter(m):
    (_, _, tage), _, _ = nachspiel(m, ruhig(m), tage=3)
    assert tage == 3
    assert m.schreibt_ab(SEIT, tage) == SEIT + timedelta(days=4)


def test_ein_block_unter_drei_vierteln_zaehlt_nicht(m):
    """Im jüngsten Block fehlen sieben Stunden, im ältesten sechs: genau drei Viertel zählen noch."""
    weg = {"bad": probe(m, gueltig=False), "kueche": probe(m, gueltig=False)}

    def proben(zeit):
        alter = SEIT - zeit
        if alter <= timedelta(hours=7) or timedelta(days=6, hours=18) < alter:
            return weg
        return ruhig(m)

    (_, _, tage), _, _ = nachspiel(m, proben)
    assert tage == 6
    assert m.VORLAUF_ABDECKUNG == 0.75


def test_die_haelfte_der_raeume_genuegt_fuer_einen_takt(m):
    proben = {"bad": probe(m, anf=30.0), "kueche": probe(m, gueltig=False)}
    (_, _, tage), _, _ = nachspiel(m, proben, tage=1)
    assert tage == 1


def test_das_nachspiel_rechnet_wie_der_betrieb_takt_fuer_takt(m):
    (stand, schritte, _), je_takt, umfelder = nachspiel(m, ruhig(m), tage=2)
    betrieb, spuren, gesehen = m.Stand(), m.Spuren(), []
    for proben, u in zip(je_takt, umfelder, strict=True):
        ergebnis = m.takt(betrieb, spuren, proben, u)
        betrieb, spuren = ergebnis.stand, ergebnis.spuren
        if ergebnis.schritt:
            gesehen.append((u.jetzt, ergebnis.begruendung, betrieb.verschiebung))
    assert stand == betrieb
    assert list(schritte) == gesehen
    assert stand.verschiebung == -1.0
    assert [t["datum"] for t in stand.tage] == ["2026-12-07", "2026-12-08"]


@pytest.mark.parametrize("umfeld", [{"warten": "Absenkbetrieb"}, {"warten": "Automatik pausiert"}])
def test_im_absenkbetrieb_und_beim_warten_macht_das_nachspiel_keinen_schritt(m, umfeld):
    (stand, schritte, tage), _, _ = nachspiel(m, ruhig(m), umfeld=umfeld)
    assert schritte == ()
    assert stand.verschiebung == 0.0
    assert tage == 7


def test_ein_anderer_eingriff_setzt_das_nachspiel_auf_null(m):
    def umfeld(zeit):
        return {"zuruecksetzen": "Heizpause"} if SEIT - zeit <= timedelta(hours=1) else {}

    (stand, schritte, _), _, _ = nachspiel(m, ruhig(m), tage=2, umfeld=umfeld)
    assert schritte[-1][1] == "Heizpause – Heizkurve beginnt danach neu."
    assert stand.verschiebung == 0.0


@pytest.mark.parametrize(
    ("verschiebung", "bezug", "at", "erwartet"),
    [
        (-2.0, 22.0, 5.0, -2.0),
        (-2.0, 20.0, 17.0, -1.0),
        (-2.0, 20.0, 18.5, 0.0),
        (-1.0, 22.0, None, -1.0),
    ],
)
def test_der_geschriebene_raumsoll_bleibt_zwei_kelvin_ueber_der_at(
    m, verschiebung, bezug, at, erwartet
):
    assert m.wirksam(verschiebung, bezug, at) == erwartet


def test_kennzahlen_und_hinweis_fordert_an_wird_nicht_warm_am_tageswechsel(m):
    proben = {"wohnen": probe(m, ist=21.6, ziel=22.5, anf=100.0), "bad": probe(m, anf=10.0)}
    ab = datetime(2026, 12, 2, 0, 0, tzinfo=TZ)
    ergebnis, _ = laufen(m, proben, timedelta(hours=24, minutes=5), ab=ab)
    tag = ergebnis.stand.tage[-1]
    assert tag["datum"] == "2026-12-02"
    assert tag["minuten_unter"] >= 24 * 60 - 5
    assert ergebnis.stand.nicht_warm == ("wohnen",)
    assert ("nicht_warm", "wohnen") in ergebnis.hinweise


def test_hinweis_kalt_ohne_anforderung_nach_sechs_stunden(m):
    proben = {"kind": probe(m, ist=20.0, anf=0.0), "bad": probe(m, anf=10.0)}
    ergebnis, _ = laufen(m, proben, timedelta(hours=6))
    assert ("kalt_ohne_anforderung", "kind") in ergebnis.hinweise


def test_hinweis_heizkreis_pruefen_wenn_alle_raeume_voll_fordern_und_kalt_sind(m):
    proben = {k: probe(m, ist=20.0, anf=95.0) for k in ("a", "b", "c")}
    ergebnis, _ = laufen(m, proben, timedelta(minutes=30))
    assert ("stoerung", "") in ergebnis.hinweise


def test_der_hinweis_heizkreis_pruefen_nennt_den_anteil_der_regel(m):
    """Der Text der Anzeige nennt denselben Anteil, ab dem die Regel den Hinweis gibt."""
    assert m.STOERUNG_ANTEIL == 0.75
    js = Path(__file__).parents[1] / "custom_components/heatnexus/frontend/teile/kennwerte.js"
    text = re.search(r'stoerung: "([^"]+)"', js.read_text(encoding="utf-8")).group(1)
    assert text.startswith("Mindestens drei Viertel der Räume"), text


def test_der_stand_uebersteht_den_store(m):
    ergebnis, _ = laufen(m, ruhig(m), timedelta(hours=26))
    roh = m.stand_als_dict(ergebnis.stand)
    assert m.stand_aus_dict(roh) == ergebnis.stand


def test_das_erste_schreiben_uebersteht_den_store(m):
    stand = m.Stand(verschiebung=-0.5, erstes_schreiben=START)
    assert m.stand_aus_dict(m.stand_als_dict(stand)) == stand


def test_unlesbares_aus_dem_store_ergibt_einen_leeren_stand(m):
    assert m.stand_aus_dict({"verschiebung": 3.0, "letzter_schritt": "gestern"}) == m.Stand()
    assert m.stand_aus_dict(None) == m.Stand()


DEUTSCH = re.compile(
    r"[äöüÄÖÜß]|\b(und|der|die|das|nicht|bis|von|mit|keine|seit|oder|zum|Ziel|Räume|Raum|"
    r"Heizkurve|fordert|hält|gesperrt|zurück|fehlt|heizt|Programm|Spielraum)\b"
)


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_jede_begruendung_kommt_uebersetzt_an(m, sprache):
    """Ein festes Zufallsraster über Räume und Umfeld; kein Satz bleibt deutsch."""
    woerterbuch = load_standalone("texte").Woerterbuch(sprache)
    zufall = random.Random(11)
    reste = set()
    for _ in range(300):
        stand = m.Stand(
            verschiebung=zufall.choice([0.0, -0.5, -1.5, -2.0]),
            boden=zufall.choice([None, -0.5]),
            boden_seit=START,
            gesperrt_tag=zufall.choice(["", START.date().isoformat()]),
            letzter_schritt=zufall.choice([None, START + timedelta(hours=1)]),
        )

        z = zufall.random()
        proben = {
            "Bad": probe(m, ist=21.0 - (z > 0.7) * 0.6, anf=100.0 * z, gueltig=z > 0.1),
            "Küche": probe(m, anf=40.0 * z, fenster=z > 0.9),
        }

        umfeld = zufall.choice(
            [{}, {"warten": "Absenkbetrieb"}, {"zuruecksetzen": "Heizpause"}, {"grenze_k": -0.5}]
        )
        ergebnis, _ = laufen(
            m, proben, timedelta(hours=zufall.choice([0, 2, 3])), stand=stand, **umfeld
        )
        uebersetzt = woerterbuch.satz(ergebnis.begruendung).replace("Küche", "").replace("Bad", "")
        if DEUTSCH.search(uebersetzt):
            reste.add(ergebnis.begruendung)
    assert not reste, sorted(reste)


# --- Nachspiel: Zeilen des Rekorders --------------------------------------------


@pytest.fixture(scope="module")
def na(m):
    return load_standalone("automatik.kurvenachspiel")


def zeile(zustand, **attribute):
    from types import SimpleNamespace

    return SimpleNamespace(
        state=zustand, attributes=attribute, last_updated=SEIT - timedelta(days=9)
    )


def eingaben(na, **felder):
    werte = {
        "seit": SEIT,
        "zone": TZ,
        "raeume": ("climate.bad",),
        "fenster": {},
        "gemeinsam": (),
        "oefen": {},
        "aussen": None,
        "betriebsart": "sensor.betriebsart",
        "absenkbetrieb": frozenset({"Absenkbetrieb", "Setback mode"}),
        "zustand": None,
        "warten_je_zustand": {},
        "andere_je_zustand": {},
        "warten_heute": None,
        "grenze_k": -1.0,
        "raum_fehlt": timedelta(minutes=15),
        "tau_h": 12.0,
    }
    return na.Eingaben(**(werte | felder))


RUHIG = zeile("heat", current_temperature=21.0, temperature=21.0, heating_power=20.0)


@pytest.mark.parametrize("beginn_h", [0, 60])
def test_ein_defekter_aussenfuehler_verschiebt_die_gedaempfte_temperatur_nicht(na, beginn_h):
    """Auch am ersten Tag, aus dem der Anfangswert kommt."""
    e = eingaben(na)
    beginn = e.von + timedelta(hours=beginn_h)
    zeilen = [zeile("5.0"), zeile("-127.0"), zeile("5.0")]
    zeilen[1].last_updated, zeilen[2].last_updated = beginn, beginn + timedelta(hours=1)

    assert set(na._gedaempft(e, na.Reihe(zeilen))) == {5.0}


def test_ein_ruhiges_thermostat_ohne_neue_zeile_zaehlt_alle_tage(na):
    zeilen = {"climate.bad": [RUHIG], "sensor.betriebsart": [zeile("Heizbetrieb")]}
    stand, schritte, tage = na.rechnen(eingaben(na), zeilen)
    assert tage == 7
    assert schritte and stand.verschiebung == -1.0


def test_im_absenkbetrieb_laut_verlauf_spielt_sie_keinen_schritt(na):
    zeilen = {"climate.bad": [RUHIG], "sensor.betriebsart": [zeile("Absenkbetrieb")]}
    _, schritte, tage = na.rechnen(eingaben(na), zeilen)
    assert (schritte, tage) == ((), 7)


def test_ohne_betriebsart_im_verlauf_zaehlt_kein_tag(na):
    assert na.rechnen(eingaben(na), {"climate.bad": [RUHIG]}) == na.BETRIEBSART
    assert na.rechnen(eingaben(na, betriebsart=None), {"climate.bad": [RUHIG]}) == na.BETRIEBSART


def test_unavailable_beendet_den_wert_des_thermostats(na):
    weg = zeile("unavailable")
    weg.last_updated = SEIT - timedelta(days=4)
    zeilen = {"climate.bad": [RUHIG, weg], "sensor.betriebsart": [zeile("Heizbetrieb")]}
    _, _, tage = na.rechnen(eingaben(na), zeilen)
    assert tage == 3


def test_der_absenkbetrieb_gilt_auch_in_der_sprache_der_anlage(na):
    zeilen = {"climate.bad": [RUHIG], "sensor.betriebsart": [zeile("Setback mode")]}
    _, schritte, tage = na.rechnen(eingaben(na), zeilen)
    assert (schritte, tage) == ((), 7)


def test_ein_sonnentag_im_absenkbetrieb_setzt_wie_im_betrieb_zurueck(na):
    zeilen = {
        "climate.bad": [RUHIG],
        "sensor.betriebsart": [zeile("Absenkbetrieb")],
        "sensor.zustand": [zeile("sonnentag")],
    }
    e = eingaben(
        na,
        zustand="sensor.zustand",
        andere_je_zustand={"sonnentag": "Sonnentag geht vor"},
        stand=na.heizkurve.Stand(verschiebung=-1.0),
    )
    stand, schritte, _ = na.rechnen(e, zeilen)
    assert schritte[0][1] == "Sonnentag geht vor – Heizkurve beginnt danach neu."
    assert stand.verschiebung == 0.0


def test_takte_mit_ausgeschalteter_automatik_zaehlen_nicht(na):
    aus = zeile("aus")
    aus.last_updated = SEIT - timedelta(days=2)
    zeilen = {
        "climate.bad": [RUHIG],
        "sensor.betriebsart": [zeile("Heizbetrieb")],
        "sensor.zustand": [zeile("programm"), aus],
    }
    _, _, tage = na.rechnen(eingaben(na, zustand="sensor.zustand"), zeilen)
    assert tage == 5


def test_die_frist_steht_mit_schmalem_leerzeichen(na):
    text = na.zusammenfassung({"tage": 0, "grund": na.FRIST}, SEIT, SEIT, SEIT, SEIT)
    assert text.startswith("Verlauf nicht innerhalb von 60\u202fs gelesen.")


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_jede_zusammenfassung_des_nachspiels_kommt_uebersetzt_an(na, sprache):
    woerterbuch = load_standalone("texte").Woerterbuch(sprache)
    von, bis = SEIT - timedelta(days=7), SEIT
    faelle = [({"tage": 7}, SEIT), ({"tage": 3}, SEIT + timedelta(days=4))]
    faelle += [
        ({"tage": 0, "grund": grund}, SEIT + timedelta(days=7))
        for grund in (na.REKORDER, na.FRIST, na.FEHLER, na.BETRIEBSART, na.KEINE_WERTE)
    ]
    reste = []
    for vorlauf, ab in faelle:
        text = na.zusammenfassung(vorlauf, von, bis, ab, SEIT)
        if DEUTSCH.search(woerterbuch.satz(text)):
            reste.append(text)
    assert not reste, reste


def test_morgendliches_aufheizen_ist_keine_stoerung(m):
    """Nach einem Zielsprung fordern alle Räume voll an und sind noch kalt."""

    def proben(zeit):
        if zeit < START + timedelta(hours=1):
            return {k: probe(m, ist=18.0, ziel=18.0, anf=20.0) for k in ("a", "b")}
        return {k: probe(m, ist=18.5, ziel=21.0, anf=100.0) for k in ("a", "b")}

    ergebnis, _ = laufen(m, proben, timedelta(hours=2))
    assert ("stoerung", "") not in ergebnis.hinweise


# --- Aufheizen, ausgefallener Raum, Eingriff von Hand ---------------------------


def _nach_der_nacht(m, proben, dauer):
    """Eine Stunde Absenkbetrieb bis `START`, danach `dauer` Heizbetrieb mit −2 K."""
    stand = m.Stand(verschiebung=-2.0, erstes_schreiben=START - timedelta(days=20))
    nacht, _ = laufen(
        m,
        proben,
        timedelta(minutes=60),
        stand=stand,
        ab=START - timedelta(minutes=60),
        warten="Absenkbetrieb",
        absenkbetrieb=True,
    )
    return laufen(m, proben, dauer, stand=nacht.stand, spuren=nacht.spuren, ab=START + TAKT)


def test_im_absenkbetrieb_ruht_der_waechter(m):
    kalt = {"bad": probe(m, ist=20.2, anf=100.0), "kueche": probe(m)}
    stand = m.Stand(verschiebung=-1.0)
    ergebnis, schritte = laufen(
        m, kalt, timedelta(minutes=45), stand=stand, warten="Absenkbetrieb", absenkbetrieb=True
    )
    assert schritte == []
    assert ergebnis.verschiebung == -1.0


@pytest.mark.parametrize(("minuten", "heizt_auf"), [(110, True), (120, False)])
def test_nach_dem_absenkbetrieb_heizt_sie_zwei_stunden_ohne_verschiebung(m, minuten, heizt_auf):
    ergebnis, schritte = _nach_der_nacht(m, ruhig(m), timedelta(minutes=minuten))
    assert ergebnis.heizt_auf is heizt_auf
    assert schritte == []
    if heizt_auf:
        assert ergebnis.begruendung == ("Aufheizen nach dem Absenkbetrieb – Heizkurve hält −2,0 K.")


@pytest.mark.parametrize(("stunden", "heizt_auf"), [(3, True), (4, False)])
def test_ein_kuehler_raum_verlaengert_das_aufheizen_auf_hoechstens_vier_stunden(
    m, stunden, heizt_auf
):
    kalt = {"bad": probe(m, ist=20.2, anf=100.0), "kueche": probe(m)}
    ergebnis, schritte = _nach_der_nacht(m, kalt, timedelta(hours=stunden))
    assert ergebnis.heizt_auf is heizt_auf
    assert schritte == []


@pytest.mark.parametrize(("felder", "senkt"), [({}, False), ({"aus": True}, True)])
def test_ein_ausgefallener_fuehrender_raum_sperrt_auch_nach_einem_tag(m, felder, senkt):
    """Ein ausgeschaltetes Thermostat ist Absicht und sperrt nur einen Tag."""
    stand = m.Stand(fuehrer=(("bad", START - timedelta(hours=1)),))
    proben = {
        "bad": probe(m, gueltig=False, **felder),
        "kueche": probe(m, anf=10.0),
        "flur": probe(m, anf=5.0),
    }
    ergebnis, schritte = laufen(m, proben, timedelta(hours=30), stand=stand)
    assert bool(schritte) is senkt
    if not senkt:
        assert ergebnis.begruendung.startswith("bad fehlt")


def test_von_hand_waermer_gestellt_hebt_eine_stufe_und_setzt_den_boden(m):
    stand = m.waermer_gestellt(m.Stand(verschiebung=-2.0), m.Umfeld(jetzt=START, at_gedaempft=3.0))
    assert (stand.verschiebung, stand.boden, stand.boden_at) == (-1.5, -1.5, 3.0)
    assert stand.letzter_schritt == START
    assert m.waermer_gestellt(m.Stand(), m.Umfeld(jetzt=START)) == m.Stand()


def test_das_nachspiel_kennt_den_absenkbetrieb_und_ausgeschaltete_thermostate(na):
    from types import SimpleNamespace

    aus = SimpleNamespace(state="off", attributes={})
    assert na.probe_aus(aus, True, False, False).aus is True
    assert na.probe_aus(None, True, False, False).aus is False
