"""Gemessene Heizgrenze: Stunden mit und ohne Heizen gegen `3/21` TA Heizbetrieb ± 1 K."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def a():
    load_standalone("befund")
    return load_standalone("befund.archiv")


@pytest.fixture(scope="module")
def haus():
    load_standalone("befund")
    return load_standalone("befund.haus")


def stunde(at, heizt, soll=22.0, **mehr):
    """Eine Stunde wie aus der Langzeitstatistik: Mittel und Spanne von `1/2` und `1/1`."""
    vl = 35.0 if heizt else 0.0
    return {
        "at": at,
        "vl": vl,
        "vl_min": vl,
        "vl_max": vl,
        "soll": soll,
        "soll_min": soll,
        "soll_max": soll,
        "eingriff": False,
        "raeume": {},
    } | mehr


def uebergangstag(datum, ein=17.0, aus=19.0):
    """24 Stunden: AT steigt bis 15 Uhr auf 21 °C und fällt bis Mitternacht auf 13 °C.

    Der Kreis folgt der Schaltregel: aus beim Steigen über `aus`, ein beim Fallen unter `ein`.
    """
    stunden, heizt = {}, True
    for h in range(24):
        at = 13.0 + 8.0 * h / 15 if h <= 15 else 21.0 - 8.0 * (h - 15) / 8
        if heizt and at > aus:
            heizt = False
        elif not heizt and at < ein:
            heizt = True
        stunden[f"{datum} {h:02d}"] = stunde(round(at, 1), heizt)
    return stunden


def archiv_mit(a, *tage_stunden):
    archiv = a.Archiv()
    alle = {}
    for s in tage_stunden:
        alle |= s
    archiv.nachtragen("hk", alle)
    return archiv


def befund(a, haus, archiv, eingestellt=18.0, seit=None):
    return haus.heizgrenze(archiv.tage_heizkreis("hk", alle=True), eingestellt, seit)


# --- Stunden ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("vl", "tief", "hoch", "erwartet"),
    [
        (35.0, 35.0, 35.0, True),
        (0.0, 0.0, 0.0, False),
        (5.0, 5.0, 5.0, False),  # Standby mit Frostschutz-Soll oder WW-Ladung ohne Heizen
        (30.0, 5.0, 36.0, True),  # WW-Ladung mitten im Heizen
        (24.0, 0.0, 36.0, True),  # zwei Drittel geheizt
        (12.0, 0.0, 36.0, False),  # ein Drittel geheizt
        (12.0, None, None, True),  # ältere Stunde ohne Spanne
    ],
)
def test_schaltzustand_aus_dem_vorlauf_soll(a, vl, tief, hoch, erwartet):
    assert a.schaltzustand({"vl": vl, "vl_min": tief, "vl_max": hoch}) is erwartet


def test_tag_haelt_die_waermsten_heizstunden_und_die_kaeltesten_ohne(a):
    tag = archiv_mit(a, uebergangstag("2026-09-26")).tage_heizkreis("hk")[0]
    assert tag["schalt"]["heizt"][0] == [18.9, 22.0]
    assert tag["schalt"]["ruht"][0] == 17.0
    assert len(tag["schalt"]["heizt"]) == len(tag["schalt"]["ruht"]) == 3


def test_betriebswahl_ohne_heizen_zaehlt_nicht(a):
    """`3/50` Standby setzt `1/1` auf 5 °C; solche Tage zeigen nicht die Heizgrenze."""
    sommer = {f"2026-08-01 {h:02d}": stunde(15.0 + h / 10, False, soll=5.0) for h in range(24)}
    tag = archiv_mit(a, sommer).tage_heizkreis("hk")[0]
    assert tag["schalt"] == {"heizt": [], "ruht": [], "n": [0, 0]}


def test_umstellung_von_raumsoll_sperrt_ihre_und_die_folgende_stunde(a):
    stunden = {f"2026-10-01 {h:02d}": stunde(12.0, True) for h in range(24)}
    stunden["2026-10-01 06"] = stunde(12.0, False, soll=22.0, soll_min=20.0)
    stunden["2026-10-01 07"] = stunde(12.0, False)
    tag = archiv_mit(a, stunden).tage_heizkreis("hk")[0]
    assert tag["schalt"]["ruht"] == []
    assert tag["schalt"]["n"] == [22, 0]


def test_umstellung_an_der_stundengrenze_sperrt_die_folgende_stunde(a):
    stunden = {f"2026-10-01 {h:02d}": stunde(12.0, True, soll=21.0) for h in range(6)}
    stunden |= {f"2026-10-01 {h:02d}": stunde(12.0, h > 7) for h in range(6, 24)}
    tag = archiv_mit(a, stunden).tage_heizkreis("hk")[0]
    assert tag["schalt"]["ruht"] == []


def test_absenkzeit_zaehlt_nicht(a):
    """Ein niedrigeres Soll als sonst am Tag ist eine Absenkzeit; dort gilt `3/2` TA Absenkbetrieb."""
    stunden = {f"2026-10-01 {h:02d}": stunde(12.0, True) for h in range(6, 22)}
    stunden |= {f"2026-10-01 {h:02d}": stunde(12.0, False, soll=18.0) for h in range(6)}
    stunden |= {f"2026-10-01 {h:02d}": stunde(12.0, False, soll=18.0) for h in range(22, 24)}
    tag = archiv_mit(a, stunden).tage_heizkreis("hk")[0]
    assert tag["schalt"]["ruht"] == []


@pytest.mark.parametrize(
    "mehr", [{"eingriff": True}, {"automatik": True}, {"bw": 0.0}, {"bw": "gemischt"}]
)
def test_eingriff_automatik_und_betriebswahl_zaehlen_nicht(a, mehr):
    stunden = {f"2026-10-01 {h:02d}": stunde(12.0, True, bw=4.0) for h in range(24)}
    stunden["2026-10-01 12"] = stunde(12.0, False, bw=4.0) | mehr
    tag = archiv_mit(a, stunden).tage_heizkreis("hk")[0]
    assert tag["schalt"]["ruht"] == []


def test_wechsel_der_betriebswahl_sperrt_die_folgende_stunde(a):
    stunden = {f"2026-10-01 {h:02d}": stunde(12.0, True, bw=4.0) for h in range(12)}
    stunden |= {f"2026-10-01 {h:02d}": stunde(12.0, h > 12, bw=1.0) for h in range(12, 24)}
    tag = archiv_mit(a, stunden).tage_heizkreis("hk")[0]
    assert tag["schalt"]["ruht"] == []


def test_sprung_zu_beginn_der_sommerzeit_sperrt_die_folgende_stunde(a):
    """Am 29.03.2026 folgt in Europe/Vienna 03 auf 01; die Stunde nach dem Wechsel zählt nicht."""
    stunden = {f"2026-03-29 {h:02d}": stunde(12.0, True, bw=4.0) for h in range(2)}
    stunden |= {f"2026-03-29 {h:02d}": stunde(12.0, h > 3, bw=1.0) for h in range(3, 24)}
    tag = archiv_mit(a, stunden).tage_heizkreis("hk")[0]
    assert tag["schalt"]["ruht"] == []


def test_eingriff_mit_hoeherem_raumsoll_laesst_die_uebrigen_stunden_zaehlen(a):
    """Ein Eingriff über `2/10` hebt `1/1` für drei Stunden; das ist keine Absenkzeit der übrigen."""
    stunden = {f"2026-10-01 {h:02d}": stunde(12.0, True) for h in range(24)}
    for h in (10, 11, 12):
        stunden[f"2026-10-01 {h:02d}"] = stunde(12.0, True, soll=23.5, eingriff=True)
    stunden["2026-10-01 18"] = stunde(17.0, False)
    tag = archiv_mit(a, stunden).tage_heizkreis("hk")[0]
    assert tag["schalt"]["ruht"] == [17.0]
    assert tag["schalt"]["n"] == [18, 1]


def test_takte_ergeben_spanne_und_betriebswahl_der_stunde(a):
    archiv = a.Archiv()
    t = datetime(2026, 10, 1, 10, 0)
    for m in range(0, 60, 5):
        vl = 5.0 if 20 <= m < 40 else 35.0  # WW-Ladung
        archiv.messen(
            "hk", t + timedelta(minutes=m), {"at": 12.0, "vl": vl, "soll": 22.0, "bw": 4.0}
        )
    archiv.messen("hk", t + timedelta(hours=1), {"at": 12.0, "vl": 35.0, "soll": 22.0, "bw": 4.0})
    s = archiv.stunden("hk")[0]
    assert (s["vl_min"], s["vl_max"], s["soll_min"], s["soll_max"]) == (5.0, 35.0, 22.0, 22.0)
    assert s["bw"] == 4.0
    assert a.schaltzustand(s) is True


def test_nachtragen_ergaenzt_die_spanne_und_behaelt_die_automatik(a):
    archiv = a.Archiv()
    alt = {
        k: {kk: v for kk, v in s.items() if not kk.endswith(("_min", "_max"))} | {"automatik": True}
        for k, s in uebergangstag("2026-09-26").items()
    }
    archiv.nachtragen("hk", alt)
    assert archiv.tage_heizkreis("hk")[0]["automatik_h"] == 24
    archiv.nachtragen("hk", uebergangstag("2026-09-26"))
    stunde_ = archiv.stunden("hk")[0]
    assert stunde_["automatik"] is True and stunde_["vl_max"] == 35.0


def test_tag_aus_der_statistik_behaelt_die_automatik_des_alten_tags(a):
    archiv = a.Archiv()
    archiv.tage_hk["hk"] = {"2026-09-26": {"stunden": 24, "automatik_h": 5}}
    archiv.nachtragen("hk", uebergangstag("2026-09-26"))
    tag = archiv.tage_heizkreis("hk")[0]
    assert tag["automatik_h"] == 5
    assert tag["schalt"]["heizt"]


# --- Befund -------------------------------------------------------------------


def test_heizgrenze_aus_den_schaltpunkten(a, haus):
    archiv = archiv_mit(a, uebergangstag("2026-09-26"), uebergangstag("2026-09-27"))
    b = befund(a, haus, archiv)
    assert b.status == "unauffaellig"
    assert b.wert == pytest.approx(18.0, abs=0.2)
    assert b.angaben["ein"] == pytest.approx(17.0, abs=0.2)
    assert b.angaben["aus"] == pytest.approx(19.0, abs=0.2)


def test_sommer_mit_betriebswahl_standby_ergibt_keine_heizgrenze(a, haus):
    """Tage mit Betriebswahl Standby (`1/1` = 5 °C) gehen nicht in die Heizgrenze ein."""
    sommer = {}
    for d in range(42):
        datum = f"2026-08-{d + 1:02d}" if d < 31 else f"2026-09-{d - 30:02d}"
        sommer |= {f"{datum} {h:02d}": stunde(15.0 + d % 3, False, soll=5.0) for h in range(24)}
    herbst = {}
    for d in range(12, 30):
        herbst |= {f"2026-09-{d:02d} {h:02d}": stunde(10.0 + d % 8, True) for h in range(24)}
    b = befund(a, haus, archiv_mit(a, sommer, herbst))
    assert b.wert is None
    assert b.status == "sammelt"


def test_heizgrenze_sammelt_mit_nur_einer_stunde_je_seite(a, haus):
    stunden = {f"2026-10-01 {h:02d}": stunde(12.0, True) for h in range(23)}
    stunden["2026-10-01 23"] = stunde(17.5, False)
    assert befund(a, haus, archiv_mit(a, stunden)).status == "sammelt"


def test_heizgrenze_sammelt_ohne_gesehenen_uebergang(a, haus):
    """Heizen bis 15 °C, Ruhe ab 20 °C: wo dazwischen geschaltet wird, zeigen die Stunden nicht."""
    winter = {f"2026-10-01 {h:02d}": stunde(10.0 + h / 5, True) for h in range(24)}
    sommer = {f"2026-08-01 {h:02d}": stunde(20.0 + h / 5, False) for h in range(24)}
    assert befund(a, haus, archiv_mit(a, winter, sommer)).status == "sammelt"


def test_hinweis_wenn_der_kreis_zu_frueh_ausschaltet(a, haus):
    tage = [uebergangstag(f"2026-09-{d}", ein=17.0, aus=17.5) for d in (26, 27)]
    b = befund(a, haus, archiv_mit(a, *tage))
    assert b.status == "hinweis"
    assert b.angaben["seite"] == "aus"
    assert b.angaben["seiten"]["aus"] < -1.0
    assert b.angaben["ursache"] == "unbekannt"


def test_ursache_raumsoll(a, haus):
    """Bei `1/1` = 16,5 °C schaltet die Steuerung schon bei 17,5 °C ab, unter TA + 1 K."""
    tage = []
    for d in (26, 27):
        tag = uebergangstag(f"2026-09-{d}", ein=17.0, aus=17.5)
        tage.append(
            {k: s | {"soll": 16.5, "soll_min": 16.5, "soll_max": 16.5} for k, s in tag.items()}
        )
    b = befund(a, haus, archiv_mit(a, *tage))
    assert b.status == "hinweis"
    assert b.angaben["ursache"] == "raumsoll"


def test_raumsoll_nur_bei_zu_fruehem_ausschalten(haus):
    """Auffällig ist der Einschaltpunkt; ein Ausschaltpunkt nahe TA + 1 K ist kein Raumsoll."""
    tag = {
        "datum": "2026-10-01",
        "schalt": {"heizt": [[18.5, 16.9]] * 3, "ruht": [15.5] * 3, "n": [3, 3]},
    }
    b = haus.heizgrenze([tag], 18.0)
    assert b.angaben["seite"] == "ein"
    assert b.angaben["ursache"] == "unbekannt"


def test_beide_seiten_nach_aussen_ergeben_einen_hinweis(a, haus):
    """Mitte passt, aber ein- und ausgeschaltet wird je 2 K außerhalb."""
    tage = [uebergangstag(f"2026-09-{d}", ein=15.0, aus=21.0 - 0.1) for d in (26, 27)]
    b = befund(a, haus, archiv_mit(a, *tage))
    assert b.status == "hinweis"
    assert abs(b.angaben["abweichung"]) < 1.0


def test_tage_vor_der_aenderung_und_automatik_tage_zaehlen_nicht(a, haus):
    alt = uebergangstag("2026-09-20", ein=14.0, aus=15.0)
    archiv = archiv_mit(a, alt, uebergangstag("2026-09-26"), uebergangstag("2026-09-27"))
    assert befund(a, haus, archiv, seit="2026-09-21").status == "unauffaellig"
    assert befund(a, haus, archiv).status == "hinweis"
    tage = archiv.tage_heizkreis("hk", alle=True)
    tage[0]["automatik_h"] = 3
    assert haus.heizgrenze(tage, 18.0).status == "unauffaellig"
