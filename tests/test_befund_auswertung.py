"""Auswertung des Befunds: Abschnitte je Anlage, Zählung der Lage, fehlende Daten mit Grund."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def m():
    load_standalone("befund")
    return load_standalone("befund.auswertung"), load_standalone("befund.archiv")


def kontext(aus, raeume=("climate.a",), kessel=True):
    kreis = aus.Kreis("hk", "UMLZ", list(raeume), ta_heiz=18.0, ta_absenk=5.0)
    liste = [aus.Kessel("k", "PuroWIN", 40.0, (6585.0, 18201.0))] if kessel else []
    return aus.Kontext("DE", [kreis], liste, waermequelle_extern=not kessel)


def gefuellt(arch):
    """Dreißig Tage, die von 22 auf 7 °C abkühlen; geheizt wird unter 17 °C von 6 bis 22 Uhr."""
    archiv = arch.Archiv()
    t = datetime(2026, 9, 1, 0, 0)
    for h in range(24 * 30):
        zeit = t + timedelta(hours=h)
        at = 22.0 - h / 48
        heizt = at < 17 and 6 <= zeit.hour < 22
        archiv.messen(
            "hk",
            zeit,
            {
                "at": at,
                "vl": 45.0 if heizt else 0.0,
                "vi": 45.0,
                "soll": 21.0,
                "eingriff": False,
                "raeume": {"climate.a": [21.1, 21.0]},
            },
        )
        archiv.messen_kessel("k", zeit, {"starts": 100 + h // 24, "bh": 300 + h // 12, "kw": 4.0})
    return archiv


def test_abschnitte_mit_kessel(m):
    aus, arch = m
    ergebnis = aus.anlage(gefuellt(arch), kontext(aus))
    assert [a["art"] for a in ergebnis["abschnitte"]] == ["haus", "heizkreis", "kessel"]
    assert ergebnis["abschnitte"][0]["kennung"] == "hk"
    assert ergebnis["lage"]["befunde"] == 8
    assert ergebnis["lage"]["seit"] == "2026-09-01"


def test_heizgrenze_mit_vergleich(m):
    aus, arch = m
    haus = aus.anlage(gefuellt(arch), kontext(aus))["abschnitte"][0]
    grenze = next(b for b in haus["befunde"] if b["art"] == "heizgrenze")
    assert grenze["vergleich"] == {"eingestellt": 18.0}
    kessel = aus.anlage(gefuellt(arch), kontext(aus))["abschnitte"][-1]
    energie = next(b for b in kessel["befunde"] if b["art"] == "energie")
    assert energie["vergleich"]["rechengrenze"] == 15.0


def test_heizgrenze_beginnt_nach_der_letzten_aenderung_von_ta_heizbetrieb(m):
    aus, arch = m
    kreis = aus.Kreis("hk", "UMLZ", ["climate.a"], ta_heiz=18.0, ta_heiz_seit="2026-09-20")
    haus = aus.anlage(gefuellt(arch), aus.Kontext("DE", [kreis]))["abschnitte"][0]
    grenze = next(b for b in haus["befunde"] if b["art"] == "heizgrenze")
    assert grenze["angaben"]["seit"] == "2026-09-20"
    alle = next(
        b
        for b in aus.anlage(gefuellt(arch), kontext(aus))["abschnitte"][0]["befunde"]
        if b["art"] == "heizgrenze"
    )
    assert 0 < grenze["angaben"]["n_heizt"] < alle["angaben"]["n_heizt"]


def test_abnehmer_bekommen_die_gemessene_grenze_vor_der_einstellung(m, monkeypatch):
    """Solange gesammelt wird, gilt `3/21` TA Heizbetrieb; ein gemessener Wert geht vor."""
    aus, arch = m
    gemessen = {"hk2": 16.5}
    form = load_standalone("befund.form")

    def heizgrenze(tage, eingestellt, seit):
        wert = gemessen.get(tage[0]["kreis"]) if tage else None
        return form.Befund("heizgrenze", form.SAMMELT if wert is None else form.UNAUFFAELLIG, wert)

    archiv = arch.Archiv()
    for kennung in ("hk1", "hk2"):
        archiv.tage_hk[kennung] = {"2026-10-01": {"kreis": kennung, "stunden": 24}}
    monkeypatch.setattr(aus.haus, "heizgrenze", heizgrenze)
    an_kessel, an_raeume = [], []
    monkeypatch.setattr(
        aus.kessel,
        "energie",
        lambda t, g, hg, n=None: an_kessel.append(hg) or form.fehlt("energie", "energie"),
    )
    monkeypatch.setattr(
        aus.heizkreis,
        "raeume",
        lambda s, hg, r: an_raeume.append(hg) or form.fehlt("raeume", "raeume"),
    )
    kreise = [
        aus.Kreis(k, k, ["climate.a"], ta_heiz=18.0 + i) for i, k in enumerate(("hk1", "hk2"))
    ]
    aus.anlage(archiv, aus.Kontext("DE", kreise, [aus.Kessel("k", "PuroWIN", 40.0)]))
    assert an_raeume == [18.0, 16.5]
    assert an_kessel == [16.5]


def test_energie_prueft_die_waerme_an_der_nennleistung_des_kessels(m):
    aus, arch = m
    archiv = gefuellt(arch)
    # 96 kWh am Tag bei zwei Betriebsstunden: mit 40 kW möglich, mit 10 kW nicht.
    klein = aus.Kontext("DE", kontext(aus).heizkreise, [aus.Kessel("k", "PuroWIN", 10.0)])

    def punkte(k):
        befunde = aus.anlage(archiv, k)["abschnitte"][-1]["befunde"]
        return next(b for b in befunde if b["art"] == "energie")["angaben"].get("punkte")

    assert punkte(kontext(aus))
    assert not punkte(klein)


def test_ohne_kessel_verweis_auf_waermeerzeuger(m):
    aus, arch = m
    ergebnis = aus.anlage(gefuellt(arch), kontext(aus, kessel=False))
    assert ergebnis["abschnitte"][-1]["art"] == "waermeerzeuger"


def test_ohne_raeume_brauchen_raumbefunde_daten(m):
    aus, arch = m
    ergebnis = aus.anlage(gefuellt(arch), kontext(aus, raeume=()))
    heizkreis = next(a for a in ergebnis["abschnitte"] if a["art"] == "heizkreis")
    status = {b["art"]: b["status"] for b in heizkreis["befunde"]}
    assert status["raeume"] == "braucht_daten"
    assert status["naechte"] == "braucht_daten"
    assert ergebnis["lage"]["braucht_daten"] == 3


def test_leeres_archiv(m):
    aus, arch = m
    ergebnis = aus.anlage(arch.Archiv(), kontext(aus))
    assert ergebnis["lage"]["seit"] is None
    assert ergebnis["lage"]["befunde"] == 8


def test_waermespeicher_ohne_laufende_automatik_nennt_den_grund(m):
    aus, arch = m
    haus = aus.anlage(gefuellt(arch), kontext(aus))["abschnitte"][0]
    speicher = haus["befunde"][0]
    assert speicher["status"] == "braucht_daten"
    assert speicher["grund"] == "automatik"


def test_versorgte_heiztage_zaehlen_beim_kessel(m):
    aus, arch = m
    archiv = gefuellt(arch)
    kreis = aus.Kreis("leer", "Heizhaus", [])
    kessel = aus.Kessel("k", "PuroWIN", 40.0, (6585.0, 18201.0))
    ohne = aus.anlage(archiv, aus.Kontext("DE", [kreis], [kessel]))
    versorgt = aus.heiztage(archiv, ["hk"])
    mit = aus.anlage(archiv, aus.Kontext("DE", [kreis], [kessel], versorgte_heiztage=versorgt))
    lauf = {
        name: next(b for b in e["abschnitte"][-1]["befunde"] if b["art"] == "laufzeit")
        for name, e in (("ohne", ohne), ("mit", mit))
    }
    assert lauf["ohne"]["angaben"]["starts"] == 0
    assert lauf["mit"]["angaben"]["starts"] > 0


def test_kessel_vergleicht_starts_mit_und_ohne_automatik(m):
    aus, arch = m
    archiv = gefuellt(arch)
    befunde = aus.anlage(archiv, kontext(aus))["abschnitte"][-1]["befunde"]
    assert [b["art"] for b in befunde] == ["laufzeit", "starts", "energie"]


def test_wirkungstage_ohne_messung_tragen_keinen_block(m):
    aus, arch = m
    tage = aus.wirkungstage(gefuellt(arch), ["hk"])
    assert tage and {t["block"] for t in tage.values()} == {None}
    starts = next(
        b
        for b in aus.anlage(gefuellt(arch), kontext(aus))["abschnitte"][-1]["befunde"]
        if b["art"] == "starts"
    )
    assert (starts["status"], starts["grund"]) == ("sammelt", "messung")


def test_pflege_abschnitt_je_geraet(m):
    from datetime import date

    aus, arch = m
    pfl = load_standalone("befund.pflege")
    ziele = load_standalone("befund.pflegeziele")
    archiv = arch.Archiv()
    archiv.pflege_setzen("/1/60/0", "hauptreinigung", {"rest": 140.0})
    ziel = ziele.Ziel("/1/60/0", "dev", pfl.PFLEGE[25][1])
    k = aus.Kontext(
        "AT", pflege=[aus.Pflegegeraet("dev", "PuroWIN", [ziel])], heute=date(2026, 11, 20)
    )
    abschnitte = aus.anlage(archiv, k)["abschnitte"]
    teil = next(x for x in abschnitte if x["art"] == "pflege")
    assert teil["kennung"] == "dev"
    assert teil["befunde"][0]["art"] == "pflege_hauptreinigung"
    assert teil["befunde"][0]["status"] == "sammelt"


def test_ohne_pflegegeraet_kein_abschnitt(m):
    aus, arch = m
    abschnitte = aus.anlage(arch.Archiv(), kontext(aus))["abschnitte"]
    assert not any(x["art"] == "pflege" for x in abschnitte)


def test_abgas_abschnitt_mit_und_ohne_o2(m):
    from datetime import date

    aus, arch = m
    archiv = arch.Archiv()
    geraete = [
        aus.Abgasgeraet("puro", "PuroWIN", "/1/60/0", False, "hackgut", None, True),
        aus.Abgasgeraet("bio", "BioWIN", "/1/61/0", False, "pellets", None, False),
    ]
    k = aus.Kontext("AT", abgas=geraete, heute=date(2026, 11, 20))
    teile = [x for x in aus.anlage(archiv, k)["abschnitte"] if x["art"] == "abgas"]
    assert [x["kennung"] for x in teile] == ["puro", "bio"]
    assert [b["art"] for b in teile[0]["befunde"]] == ["abgas", "abgasverlust"]
    assert [b["art"] for b in teile[1]["befunde"]] == ["abgas"]
    assert teile[0]["befunde"][0]["status"] == "sammelt"


def test_pflege_nutzt_das_vorjahr_des_kessels(m):
    from datetime import date, timedelta

    aus, arch = m
    pfl = load_standalone("befund.pflege")
    ziele = load_standalone("befund.pflegeziele")
    heute = date(2026, 11, 20)
    archiv = arch.Archiv()
    archiv.tage_k["/1/60/0"] = {
        (heute - timedelta(days=i)).isoformat(): {"bh": 5000.0 - 8 * i} for i in range(1, 380)
    }
    archiv.pflege_setzen("/1/60/0", "wartung", {"rest": 1741.0})
    ziel = ziele.Ziel("/1/60/0", "dev", pfl.PFLEGE[25][2])
    k = aus.Kontext("AT", pflege=[aus.Pflegegeraet("dev", "PuroWIN", [ziel])], heute=heute)
    befund = next(x for x in aus.anlage(archiv, k)["abschnitte"] if x["art"] == "pflege")[
        "befunde"
    ][0]
    assert befund["angaben"]["vorjahr"] is True
    assert befund["wert"] == 218.0


def test_brennstoff_abschnitt_aus_lager_und_waerme(m):
    from datetime import date, timedelta

    aus, arch = m
    heute = date(2026, 11, 20)
    archiv = arch.Archiv()
    archiv.tage_k["/1/60/0"] = {
        (heute - timedelta(days=i)).isoformat(): {"kwh": 120.0} for i in range(1, 14)
    }
    archiv.lager_setzen("/1/60/0", {"bestand": 10.0, "seit": heute.isoformat()})
    vorgabe = {"art": "hackgut", "weise": "waerme"}
    k = aus.Kontext(
        "AT", brennstoff=[aus.Brennstoffgeraet("puro", "PuroWIN", "/1/60/0", vorgabe)], heute=heute
    )
    teil = next(x for x in aus.anlage(archiv, k)["abschnitte"] if x["art"] == "brennstoff")
    # 120 kWh je Tag bei 80 % Wirkungsgrad und 745 kWh/Srm: 10 Srm reichen 50 Tage.
    assert teil["befunde"][0]["wert"] == 50.0
    assert teil["befunde"][0]["angaben"]["einheit"] == "Srm"


def test_im_verbund_gilt_je_tag_das_kaeltere_tagesmittel(m):
    """Ein Fühler im Warmen misst zu hoch; die mitversorgte Anlage liefert dann das Tagesmittel."""
    aus, arch = m
    archiv = gefuellt(arch)
    eigene = aus.aussentage(archiv, ["hk"])
    tag = sorted(eigene)[0]
    kreis = aus.Kreis("hk", "Heizkreis", [])
    kaelter = {tag: eigene[tag] - 9.0, "2026-01-01": 3.0}
    at, _ = aus._anlagentage(archiv, aus.Kontext("DE", [kreis], [], versorgte_at=kaelter))
    assert at[tag] == eigene[tag] - 9.0
    assert at["2026-01-01"] == 3.0
    waermer = aus.Kontext("DE", [kreis], [], versorgte_at={tag: eigene[tag] + 9.0})
    assert aus._anlagentage(archiv, waermer)[0][tag] == eigene[tag]


def test_puffer_mit_schwelle_bekommt_einen_abschnitt(m):
    aus, arch = m
    lage = load_standalone("befund.pufferlage")
    werte = lage.Werte(soll=59.5, hysterese=16.0, tpe=55.0)
    mit = aus.Puffergeraet("pu", "Puffer", werte, lage.Verlauf(), modulfunktion=3)
    ohne = aus.Puffergeraet("pu2", "Puffer 2", werte, lage.Verlauf(), modulfunktion=0)
    k = kontext(aus)
    k = aus.Kontext(k.land, k.heizkreise, k.kessel, puffer=[mit, ohne])
    abschnitte = aus.anlage(gefuellt(arch), k)["abschnitte"]
    puffer = [a for a in abschnitte if a["art"] == "puffer"]
    assert [a["kennung"] for a in puffer] == ["pu"]
    assert puffer[0]["befunde"][0]["wert"] == pytest.approx(3.5)


def test_waermepumpe_zeigt_den_dauerbetrieb(m):
    """Neben dem Gütegrad stehen die gemessenen Teile des Dauerbetriebs, ohne Messung keiner."""
    aus, arch = m
    archiv = arch.Archiv()
    heute = datetime(2026, 12, 11).date()
    archiv.wp_setzen("/1/61/0", {"2026-12-10": {"starts_h": 5, "eh_h": 2.0}})
    wp = aus.Waermepumpengeraet("SN1-61-0", "AeroWIN", "/1/61/0", 7, starts_je_stunde=3)
    abschnitt = aus._waermepumpe(archiv, wp, heute)
    arten = {b["art"]: b["status"] for b in abschnitt["befunde"]}
    assert arten == {
        "arbeitszahl": "sammelt",
        "wp_starts": "hinweis",
        "wp_eheizung": "unauffaellig",
    }
