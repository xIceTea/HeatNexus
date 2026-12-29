"""Befunde zum Kessel: Starts und Laufzeit je Start, Energie je Heizgradtag."""

from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def k():
    load_standalone("befund")
    return load_standalone("befund.kessel")


def reihe(n, monat=10, kwh=95.0, at=12.0, heiztag=True):
    """Je Tag ein Start und zwei Betriebsstunden."""
    return [
        {
            "datum": f"2026-{monat:02d}-{i + 1:02d}",
            "starts": 1001.0 + i,
            "bh": 5002.0 + 2 * i,
            "kwh": kwh,
            "at": at,
            "heiztag": heiztag,
        }
        for i in range(n)
    ]


def test_laufzeit_aus_zaehlerdeltas(k):
    befund = k.laufzeit(reihe(10), zaehler=(6585.0, 18201.0))
    assert befund.wert == pytest.approx(2.0)
    assert befund.angaben["starts_tag"] == pytest.approx(1.0)
    assert befund.angaben["gesamt_h_je_start"] == pytest.approx(2.76, abs=0.01)
    assert befund.status == "unauffaellig"


def test_laufzeit_uebergeht_zaehlersprung(k):
    tage = reihe(10)
    tage[5]["starts"] = 5.0
    befund = k.laufzeit(tage, zaehler=None)
    assert befund.wert == pytest.approx(2.0)
    assert befund.angaben["starts"] == 7


def test_ein_ausfall_ueber_tage_zaehlt_nicht_als_ein_tag(k):
    """Der Kessel startet jeden Tag viermal und läuft 6 h; Home Assistant war drei Tage aus."""
    beginn, aus = date(2026, 12, 25), (8, 9, 10)
    tage = [
        {
            "datum": (beginn + timedelta(days=i)).isoformat(),
            "starts": 100.0 + 4 * i,
            "bh": 500.0 + 6 * i,
            "heiztag": True,
        }
        for i in range(20)
        if i not in aus
    ]

    angaben = k.laufzeit(tage, zaehler=None).angaben

    assert angaben["starts_tag"] == 4
    assert {h for _, h, _ in angaben["je_tag"]} == {None, 6}


def test_laufzeit_ohne_zaehler(k):
    assert k.laufzeit([], zaehler=None).status == "braucht_daten"


def test_energie_zieht_den_sockel_ab(k):
    sommer = reihe(20, monat=8, kwh=20.0, at=22.0, heiztag=False)
    winter = reihe(10, monat=11, kwh=120.0, at=10.0)
    befund = k.energie(sommer + winter, grenze=15.0, heizgrenze=17.0)
    assert befund.wert == pytest.approx(10.0)
    assert befund.einheit == "kWh/Kd"
    assert befund.angaben["sockel"] == pytest.approx(20.0)
    assert befund.stufe == "vorlaeufig"


def test_energie_ohne_sockel_sammelt(k):
    befund = k.energie(reihe(10, kwh=120.0, at=10.0), grenze=15.0, heizgrenze=17.0)
    assert befund.status == "sammelt"


def test_energie_ohne_kwh_braucht_daten(k):
    tage = [t | {"kwh": None} for t in reihe(5)]
    assert k.energie(tage, grenze=15.0, heizgrenze=None).status == "braucht_daten"


@pytest.mark.parametrize(
    ("stunden", "nenn", "erwartet"),
    [
        (24, None, ("braucht_daten", "nennleistung")),
        (0, 15.0, ("braucht_daten", "energie")),
        (9, 15.0, ("sammelt", "volltag")),
    ],
)
def test_energie_ohne_waerme_nennt_genau_was_fehlt(k, stunden, nenn, erwartet):
    tage = [t | {"kwh": None, "stunden": stunden} for t in reihe(2)]
    befund = k.energie(tage, 15.0, None, nenn)
    assert (befund.status, befund.grund) == erwartet


def test_energie_am_ersten_tag_wartet_auf_den_vollen_tag(k):
    befund = k.energie([], 15.0, None, 15.0)
    assert (befund.status, befund.grund) == ("sammelt", "volltag")


def test_energie_gerade_je_kelvin(k):
    tage = []
    for i in range(30):
        at = 15.0 - i * 0.4
        tage.append(
            {"datum": f"2026-11-{i + 1:02d}", "at": at, "kwh": 200 - 10 * at, "heiztag": True}
        )
    punkte = k.energie(tage, grenze=15.0, heizgrenze=17.0).angaben
    assert punkte["gerade"] == pytest.approx(10.0)


def test_belegte_waerme_braucht_betriebsstunden(k):
    tage = {
        "2026-11-01": {"bh": 100.0, "kwh": 50.0},
        # Zwei Stunden Zuwachs und zwei Stunden Reserve: bis 160 kWh bei 40 kW.
        "2026-11-02": {"bh": 102.0, "kwh": 150.0},
        "2026-11-03": {"bh": 102.0, "kwh": 624.0},
        "2026-11-04": {"bh": 60.0, "kwh": 30.0},
        "2026-11-05": {"bh": None, "kwh": 40.0},
        "2026-11-06": {"bh": 63.0, "kwh": 90.0},
        "2026-11-07": {"bh": 64.0, "kwh": None},
    }
    assert k.belegte_waerme(tage, 40.0) == {
        "2026-11-01": 50.0,
        "2026-11-02": 150.0,
        "2026-11-05": 40.0,
        "2026-11-06": 90.0,
    }


def test_belegte_waerme_ohne_nennleistung_braucht_einen_brennerlauf(k):
    """Ohne Nennleistung gibt es keine Reserve: Wärme ohne Stundenzuwachs zählt nicht."""
    tage = {
        "2026-11-01": {"bh": 100.0, "kwh": 50.0},
        "2026-11-02": {"bh": 100.0, "kwh": 624.0},
        "2026-11-03": {"bh": 100.0, "kwh": 0.0},
        "2026-11-04": {"bh": 101.0, "kwh": 80.0},
    }
    assert k.belegte_waerme(tage, None) == {
        "2026-11-01": 50.0,
        "2026-11-03": 0.0,
        "2026-11-04": 80.0,
    }


def test_energie_ohne_betriebsstunden_zaehlt_nicht_zum_sockel(k):
    sommer = reihe(20, monat=8, kwh=20.0, at=22.0, heiztag=False)
    stehend = [
        t | {"starts": sommer[-1]["starts"], "bh": sommer[-1]["bh"], "kwh": 624.0, "at": 24.9}
        for t in reihe(10, monat=9, heiztag=False)
    ]
    winter = [t | {"bh": t["bh"] + 100} for t in reihe(10, monat=11, kwh=120.0, at=10.0)]
    befund = k.energie(sommer + stehend + winter, grenze=15.0, heizgrenze=17.0, nenn=40.0)
    assert befund.angaben["sockel"] == pytest.approx(20.0)
    assert befund.wert == pytest.approx(10.0)


def test_energie_unter_dem_sockel_hat_keinen_wert(k):
    sommer = reihe(20, monat=8, kwh=100.0, at=22.0, heiztag=False)
    winter = reihe(10, monat=11, kwh=80.0, at=10.0)
    befund = k.energie(sommer + winter, grenze=15.0, heizgrenze=17.0)
    assert befund.status == "sammelt"
    assert befund.wert is None


def test_energie_gerade_ohne_mehr_waerme_bei_kaelte_entfaellt(k):
    tage = []
    for i in range(30):
        at = 15.0 - i * 0.4
        tage.append(
            {"datum": f"2026-11-{i + 1:02d}", "at": at, "kwh": 50 + 10 * at, "heiztag": True}
        )
    assert k.energie(tage, grenze=15.0, heizgrenze=17.0).angaben["gerade"] is None


def test_wochenpunkte_ueberspringen_luecken(k):
    tage = reihe(20, monat=11, kwh=120.0, at=10.0)
    del tage[8:12]
    punkte = k.energie(tage, grenze=15.0, heizgrenze=17.0).angaben["punkte"]
    assert len(punkte) == 2


def test_energie_ohne_tag_unter_der_rechengrenze_nennt_den_aussenfuehler(k):
    """Genug Heiztage, aber kein Tagesmittel unter der Rechengrenze: der Grund statt „sammelt“."""
    sommer = reihe(20, monat=8, kwh=20.0, at=22.0, heiztag=False)
    befund = k.energie(
        sommer + reihe(10, monat=11, kwh=120.0, at=18.0), grenze=15.0, heizgrenze=17.0
    )
    assert (befund.status, befund.grund) == ("braucht_daten", "aussen")
    assert befund.angaben["gradtage"] == 0
    wenige = k.energie(
        sommer + reihe(3, monat=11, kwh=120.0, at=18.0), grenze=15.0, heizgrenze=17.0
    )
    assert wenige.status == "sammelt"


def test_laeufe_je_tag_mit_anteil_unter_der_mindestlaufzeit(k):
    laeufe = {
        "2026-10-01": [["06:10", 150, 145.0], ["09:00", 60, 145.0]],
        "2026-10-02": [["07:00", 30, None]],
    }
    assert k.laeufe_je_tag(laeufe) == [
        ["2026-10-01", 2, 210, 0.5],
        ["2026-10-02", 1, 30, None],
    ]


def test_laufzeit_fuehrt_die_laeufe_je_tag(k):
    befund = k.laufzeit(reihe(3), None, {"2026-10-01": [["06:10", 150, 145.0]]})
    assert befund.angaben["laeufe"] == [["2026-10-01", 1, 150, 0.0]]


def takt(n, h_je_start, stoerung=(), starts=10):
    """Je Tag `starts` Starts und `h_je_start` Stunden je Start; `stoerung` nennt Tage mit Alarmcode."""
    return [
        {
            "datum": f"2026-11-{i + 1:02d}",
            "starts": 1000.0 + starts * i,
            "bh": 5000.0 + round(starts * h_je_start * i, 1),
            "heiztag": True,
            "stoerung": i in stoerung,
        }
        for i in range(n)
    ]


@pytest.mark.parametrize(
    ("h", "status"), [(0.9, "hinweis"), (1.0, "unauffaellig"), (1.1, "unauffaellig")]
)
def test_taktstufe_unter_einer_stunde_je_start(k, h, status):
    befund = k.laufzeit(takt(15, h), None, grenze_h=1.0)
    assert befund.wert == pytest.approx(h)
    assert befund.stufe == "belastbar"
    assert befund.status == status


def test_taktstufe_erst_ab_vorlaeufig(k):
    assert k.laufzeit(takt(7, 0.5), None, grenze_h=1.0).status == "unauffaellig"
    vorlaeufig = k.laufzeit(takt(8, 0.5), None, grenze_h=1.0)
    assert (vorlaeufig.stufe, vorlaeufig.status) == ("vorlaeufig", "hinweis")


def test_ohne_grenze_der_baureihe_kein_hinweis(k):
    assert k.laufzeit(takt(15, 0.5), None).status == "unauffaellig"


def test_tage_mit_alarmcode_fallen_aus_dem_fenster(k):
    tage = takt(15, 1.2)
    # Im Notbetrieb startet der Kessel oft und läuft kurz.
    for i in (10, 11, 12):
        tage[i]["stoerung"] = True
        for t in tage[i:]:
            t["starts"] += 30
            t["bh"] += 1
    befund = k.laufzeit(tage, None, grenze_h=1.0)
    assert befund.angaben["starts"] == 110
    assert befund.wert == pytest.approx(1.2)
    assert befund.status == "unauffaellig"


def test_laufzeit_nennt_den_anteil_kurzer_laeufe_im_fenster(k):
    laeufe = {
        "2026-11-01": [["06:10", 150, 60.0], ["09:00", 40, 60.0]],
        "2026-11-02": [["07:00", 30, 60.0], ["12:00", 90, None]],
    }
    befund = k.laufzeit(takt(3, 1.2), None, laeufe)
    assert befund.angaben["anteil_kurz"] == pytest.approx(0.67, abs=0.01)


def staende(werte, ab=1):
    return {f"2026-10-{ab + i:02d}": float(w) for i, w in enumerate(werte)}


@pytest.mark.parametrize(
    ("werte", "tag", "erwartet"),
    [
        ([5, 5, 6, 6, 6, 8, 8, 9], 8, 4),
        ([5] * 8, 8, 0),
        ([5, 6, 7, 0, 1, 1, 1, 2], 8, 4),
        ([5, 5, 6, 6], 4, None),
        ([5], 8, None),
        ([], 8, None),
    ],
    ids=["zuwachs", "ruhig", "ruecksprung", "zu_kurz", "nur_ein_stand", "ohne"],
)
def test_zuwachs_eines_zaehlers_je_woche(k, werte, tag, erwartet):
    from datetime import date

    assert k.zuwachs(staende(werte), date(2026, 10, tag)) == erwartet


def test_zuwachs_ohne_stand_vom_beginn_der_woche_bleibt_offen(k):
    """Nach einer langen Pause gehört der Zuwachs nicht allein in diese Woche."""
    from datetime import date

    alt = {"2026-09-01": 5.0, "2026-10-08": 40.0}
    assert k.zuwachs(alt, date(2026, 10, 8)) is None


def test_zuwachs_ohne_neuen_stand_bleibt_offen(k):
    """Kamen seit Tagen keine Stände, ist die Woche nicht gezählt, auch nicht mit 0."""
    from datetime import date

    alt = {"2026-10-01": 5.0, "2026-10-02": 5.0, "2026-10-04": 6.0}
    assert k.zuwachs(alt, date(2026, 10, 8)) is None
    assert k.zuwachs(alt | {"2026-10-06": 6.0}, date(2026, 10, 8)) == 1


def test_zaehlerwochen_nennen_beide_wochen_und_uebergehen_fehlende(k):
    from datetime import date

    werte = [1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3, 7]
    tage = {d: {"/40/44/0": w} for d, w in staende(werte).items()}
    namen = (("/40/44/0", "Blockade Stokerschnecke"), ("/40/53/0", "Blockade Entaschung"))
    assert k.zaehlerwochen(tage, namen, date(2026, 10, 15)) == [["Blockade Stokerschnecke", 4, 2]]


def heizwoche(temperaturen):
    """Je Heiztag ein Lauf; `None` ist ein Lauf ohne gemessene Kesseltemperatur."""
    tage = [{"datum": f"2026-10-{i:02d}", "heiztag": True} for i in range(1, len(temperaturen) + 1)]
    laeufe = {
        t["datum"]: [["05:00", 90, None] + ([{"tk_max": w}] if w is not None else [])]
        for t, w in zip(tage, temperaturen, strict=True)
    }
    return tage, laeufe


@pytest.mark.parametrize(
    ("temperaturen", "mindest", "status", "wert"),
    [
        ([55.0] * 7, 60.0, "hinweis", 55.0),
        ([55.0] * 6 + [60.0], 60.0, "unauffaellig", 60.0),
        ([55.0] * 6, 60.0, "sammelt", 55.0),
        ([55.0] * 6 + [None], 60.0, "sammelt", 55.0),
        ([55.0] * 7, None, "unauffaellig", 55.0),
    ],
    ids=["alle_darunter", "einer_erreicht", "zu_wenige_tage", "ohne_temperatur", "nur_messung"],
)
def test_kessel_unter_60_grad(k, temperaturen, mindest, status, wert):
    b = k.kesseltemperatur(*heizwoche(temperaturen), mindest)
    assert (b.status, b.wert) == (status, wert)


def test_ohne_gemessene_kesseltemperatur_keine_kachel(k):
    assert k.kesseltemperatur(*heizwoche([None] * 8), 60.0) is None


def test_laeufe_ausserhalb_der_heiztage_zaehlen_nicht(k):
    tage, laeufe = heizwoche([55.0] * 7 + [75.0])
    tage[-1]["heiztag"] = False
    assert k.kesseltemperatur(tage, laeufe, 60.0).status == "hinweis"


@pytest.mark.parametrize(
    ("tag", "status"), [(3, "hinweis"), (1, "sammelt")], ids=["letzte_woche", "aelter"]
)
def test_nahe_der_mindesttemperatur_meldet_auch_waehrend_des_sammelns(k, tag, status):
    from datetime import date

    tage, laeufe = heizwoche([65.0] * 3)
    laeufe[f"2026-10-{tag:02d}"][0][3]["kalt_min"] = 90
    b = k.kesseltemperatur(tage, laeufe, None, date(2026, 10, 9))
    assert b.status == status
    assert b.angaben["kalt"] == ([f"2026-10-{tag:02d}", 90] if status == "hinweis" else None)


def test_viele_kurze_laeufe_verdraengen_den_hinweis_nicht(k):
    """Ein taktender Kessel hat in sieben Tagen mehr Läufe, als die Laufliste zeigt."""
    from datetime import date

    laeufe = {"2026-10-04": [["05:00", 200, None, {"tk_max": 51.0, "kalt_min": 90}]]}
    laeufe |= {
        f"2026-10-0{tag}": [[f"{stunde:02d}:00", 20, None, {"tk_max": 65.0}] for stunde in range(8)]
        for tag in range(5, 10)
    }
    b = k.kesseltemperatur([], laeufe, None, date(2026, 10, 9))
    assert (b.status, b.angaben["kalt"]) == ("hinweis", ["2026-10-04", 90])


def test_der_laufende_lauf_nahe_der_mindesttemperatur_meldet_sofort(k):
    from datetime import date

    lauf = ["2026-10-09", "05:00", 75, {"tk_max": 51.0, "kalt_min": 70}]
    b = k.kesseltemperatur([], {}, None, date(2026, 10, 9), lauf)
    assert (b.status, b.wert, b.angaben["kalt"]) == ("hinweis", 51.0, ["2026-10-09", 70])


def test_die_grenze_fuer_kurze_laeufe_steht_nur_mit_beleg_dabei(k):
    assert k.laufzeit(takt(15, 2), None, grenze_h=1.0).angaben["kurz_min"] == 60
    assert k.laufzeit(takt(15, 2), None).angaben["kurz_min"] is None


def test_der_laufende_lauf_steht_in_den_angaben(k):
    lauf = ["2026-11-15", "14:05", 20, {}]
    assert k.laufzeit(takt(15, 2), None, laeuft=lauf).angaben["laeuft"] == lauf


@pytest.mark.parametrize(
    ("sprache", "name"),
    [
        ("de", "Auswertung Laufzeit je Start"),
        ("en", "Analysis run time per start"),
        ("nl", "Analyse looptijd per start"),
    ],
)
def test_der_sensor_heisst_nach_seinem_wert(sprache, name):
    """Der Sensor liefert Stunden je Start, die Liste der Läufe steht nur im Panel."""
    ordner = Path(__file__).parents[1] / "custom_components" / "heatnexus" / "translations"
    texte = json.loads((ordner / f"{sprache}.json").read_text(encoding="utf-8"))
    assert texte["entity"]["sensor"]["befund_laufzeit"]["name"] == name
