"""Brennstoff-Reichweite: Verbrauch je Tag, Vorrat, Lieferungen mit Korrektur, Datum „reicht bis“."""

from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from .conftest import load_standalone, requires_ha

HEUTE = date(2026, 11, 20)


@pytest.fixture(scope="module")
def bs():
    load_standalone("befund")
    return load_standalone("befund.brennstoff")


def tage(anzahl: int, ende: date = HEUTE, **werte) -> list[str]:
    return [(ende - timedelta(days=anzahl - i)).isoformat() for i in range(anzahl)]


def test_art_und_weise_je_baureihe(bs):
    assert bs.art_von(9, None) == "pellets"
    assert bs.art_von(25, 0) == "hackgut"
    assert bs.art_von(25, 2) == "pellets"
    assert bs.art_von(10, None) == "scheitholz"
    assert bs.weise_von(9, hat_zaehler=True) == "zaehler"
    assert bs.weise_von(9, hat_zaehler=False) == "waerme"
    assert bs.weise_von(25, hat_zaehler=False) == "waerme"
    assert bs.weise_von(10, hat_zaehler=True) == "anheizen"
    assert bs.EINHEIT == {"pellets": "t", "hackgut": "Srm", "scheitholz": "Rm"}


def test_heizwerte_nach_lwf(bs):
    assert bs.HEIZWERT == {"pellets": 4800.0, "hackgut": 745.0, "scheitholz": 1885.0}
    assert bs.fuellmenge(18.0) == 50.0
    assert bs.fuellmenge(35.6) == 64.0


def test_verbrauch_aus_waerme(bs):
    tage_k = {d: {"kwh": 120.0} for d in tage(3)}
    lager = {"art": "hackgut", "weise": "waerme"}
    verbrauch = bs.tagesverbrauch(lager, tage_k, {})
    # Ohne Angabe der Steuerung gilt der mittlere Nutzungsgrad aus Feldmessungen, 80 %.
    assert verbrauch[tage(1)[0]] == pytest.approx(120 / (0.8 * 745), abs=1e-4)


def test_verbrauch_aus_zaehler_der_steuerung(bs):
    zaehler = dict(zip(tage(4), [11.50, 11.53, 11.53, 11.58], strict=True))
    verbrauch = bs.tagesverbrauch({"art": "pellets", "weise": "zaehler"}, {}, zaehler)
    assert list(verbrauch.values()) == pytest.approx([0.03, 0.0, 0.05])


def test_verbrauch_aus_anheizvorgaengen(bs):
    zaehler = dict(zip(tage(3), [20.0, 22.0, 23.0], strict=True))
    lager = {"art": "scheitholz", "weise": "anheizen", "fuellmenge": 48.8}
    verbrauch = bs.tagesverbrauch(lager, {}, zaehler)
    assert list(verbrauch.values()) == pytest.approx([0.2, 0.1])


def test_verbrauch_ueber_eine_luecke_verteilt_sich_auf_ihre_tage(bs):
    tag = tage(4)
    zaehler = {tag[0]: 11.50, tag[1]: 11.53, tag[3]: 11.63}
    verbrauch = bs.tagesverbrauch({"art": "pellets", "weise": "zaehler"}, {}, zaehler)
    assert verbrauch == pytest.approx({tag[1]: 0.03, tag[2]: 0.05, tag[3]: 0.05})


def test_sprung_ueber_eine_luecke_zaehlt_nicht(bs):
    tag = tage(4)
    zaehler = {tag[0]: 11.50, tag[3]: 15.0}
    assert bs.tagesverbrauch({"art": "pellets", "weise": "zaehler"}, {}, zaehler) == {}


def test_zaehlersprung_zaehlt_nicht(bs):
    zaehler = dict(zip(tage(3), [11.50, 0.0, 0.02], strict=True))
    verbrauch = bs.tagesverbrauch({"art": "pellets", "weise": "zaehler"}, {}, zaehler)
    assert list(verbrauch.values()) == pytest.approx([0.02])


def test_verbrauch_aus_waerme_nur_mit_betriebsstunden(bs):
    erster, zweiter, dritter = tage(3)
    tage_k = {
        erster: {"bh": 100.0, "kwh": 120.0},
        zweiter: {"bh": 100.0, "kwh": 624.0},
        dritter: {"bh": 103.0, "kwh": 120.0},
    }
    lager = {"art": "hackgut", "weise": "waerme", "nennleistung": 40.0}
    assert set(bs.tagesverbrauch(lager, tage_k, {})) == {erster, dritter}


def test_korrektur_wirkt_auf_den_verbrauch(bs):
    tage_k = {d: {"kwh": 120.0} for d in tage(2)}
    lager = {"art": "hackgut", "weise": "waerme", "korrekturen": [1.2, 1.4]}
    verbrauch = bs.tagesverbrauch(lager, tage_k, {})
    assert next(iter(verbrauch.values())) == pytest.approx(1.3 * 120 / (0.8 * 745), abs=1e-4)


def test_anpassung_in_prozent_ersetzt_die_gelernte_korrektur(bs):
    lager = {"bestand": 10.0, "seit": "2026-11-01", "korrekturen": [1.5, 0.8]}
    mehr = bs.mit_anpassung(lager, 12)
    assert bs.korrektur(mehr) == pytest.approx(1.12)
    assert bs.korrektur(bs.mit_anpassung(mehr, -20)) == pytest.approx(0.8)
    assert bs.mit_anpassung(mehr, 0)["korrekturen"] == []


def test_die_anpassung_nennt_den_verbrauch_ohne_korrektur(bs):
    lager = {"bestand": 10.0, "seit": "2026-11-01", "korrekturen": [1.25]}
    angaben = bs._anpassung(lager, {"2026-11-02": 5.0}, date(2026, 11, 3))
    assert angaben == {"anpassung": {"prozent": 25, "gebucht": 10.0, "verbraucht": 4.0}}
    assert bs._anpassung(lager | {"von_hand": True}, {}, date(2026, 11, 3)) == {}


def test_bestand_zieht_verbrauch_seit_lieferung_ab(bs):
    lager = {"bestand": 10.0, "seit": "2026-11-17"}
    verbrauch = {"2026-11-16": 1.0, "2026-11-18": 0.5, "2026-11-19": 0.5}
    assert bs.bestand(lager, verbrauch) == pytest.approx(9.0)
    assert bs.bestand({}, verbrauch) is None


def test_gerechneter_vorrat_faellt_nicht_unter_null(bs):
    """Ergibt die Rechnung mehr Verbrauch als Vorrat, zeigen Entität und Bestandsdialog null."""
    lager = {"art": "pellets", "bestand": 1.0, "seit": "2026-11-17"}
    verbrauch = {"2026-11-18": 0.9, "2026-11-19": 0.9}
    assert bs.bestand(lager, verbrauch) == 0.0
    assert bs.befund(lager, verbrauch, HEUTE).angaben["bestand"] == 0.0


def test_lieferung_ohne_rest_nach_leerem_vorrat_zieht_nichts_ab(bs):
    lager = {"bestand": 2.0, "seit": "2026-11-01"}
    neu = bs.geliefert(lager, 5.0, None, HEUTE, {"2026-11-05": 2.8}, aktuell=-0.8)
    assert neu["bestand"] == 5.0


def test_lieferung_mit_rest_lernt_korrektur(bs):
    lager = {"art": "hackgut", "weise": "waerme", "bestand": 10.0, "seit": "2026-11-01"}
    roh = {"2026-11-05": 2.0, "2026-11-10": 2.0}
    neu = bs.geliefert(lager, 30.0, 4.0, HEUTE, roh)
    # Tatsächlich 6 Srm verbraucht, gerechnet 4 Srm: Korrektur 1,5.
    assert neu["korrekturen"] == [1.5]
    assert neu["bestand"] == 34.0
    assert neu["seit"] == "2026-11-20"
    # Die Lieferung merkt sich ihre Korrektur; Löschen nimmt sie dann zurück.
    assert neu["lieferungen"][-1] == {
        "tag": "2026-11-20",
        "menge": 30.0,
        "rest": 4.0,
        "korrektur": 1.5,
        "id": 1,
    }
    assert lager["bestand"] == 10.0


def test_lieferung_merkt_preis_und_notiz(bs):
    lager = {"bestand": 10.0, "seit": "2026-11-01"}
    neu = bs.geliefert(lager, 3.0, None, HEUTE, {}, preis=960.0, notiz="Firma Müller")
    assert neu["lieferungen"][-1] == {
        "tag": "2026-11-20",
        "menge": 3.0,
        "rest": None,
        "preis": 960.0,
        "notiz": "Firma Müller",
        "id": 1,
    }
    # Ohne Preis und Notiz bleibt der Eintrag schlank.
    ohne = bs.geliefert(lager, 3.0, None, HEUTE, {})
    assert ohne["lieferungen"][-1] == {"tag": "2026-11-20", "menge": 3.0, "rest": None, "id": 1}


def test_kosten_je_kalenderjahr_und_je_einheit(bs):
    lieferungen = [
        {"tag": "2025-10-01", "menge": 3.0, "preis": 900.0},
        {"tag": "2026-02-01", "menge": 3.0, "preis": 960.0},
        {"tag": "2026-11-01", "menge": 2.0, "preis": 640.0},
        {"tag": "2026-11-15", "menge": 4.0, "rest": None},
    ]
    kosten = bs.kosten_je_jahr(lieferungen)
    # Neueste zuerst; die Lieferung ohne Preis zählt nicht.
    assert list(kosten) == ["2026", "2025"]
    assert kosten["2026"] == {"preis": 1600.0, "menge": 5.0, "je_einheit": 320.0}
    assert kosten["2025"] == {"preis": 900.0, "menge": 3.0, "je_einheit": 300.0}


def test_befund_zeigt_lieferungen_und_kosten(bs):
    lager = {
        "art": "pellets",
        "bestand": 5.0,
        "seit": "2026-11-18",
        "lieferungen": [
            {"tag": "2026-11-01", "menge": 3.0, "preis": 960.0, "id": 1},
            {"tag": "2026-11-10", "menge": 0.0, "rest": 1.5, "id": 2},
            {"tag": "2026-11-18", "menge": 2.0, "id": 3},
        ],
    }
    angaben = bs.befund(lager, {"2026-11-19": 0.5}, HEUTE).angaben
    # Neueste Lieferung zuerst, mit ihrer Kennung; ein eingetragener Bestand fehlt.
    assert [(x["tag"], x["id"]) for x in angaben["lieferungen"]] == [
        ("2026-11-18", 3),
        ("2026-11-01", 1),
    ]
    assert angaben["kosten"]["2026"]["je_einheit"] == 320.0


def test_lieferung_in_saecken_merkt_ihre_anzahl(bs):
    neu = bs.geliefert({}, 0.99, None, HEUTE, {}, saecke=66)
    assert neu["lieferungen"][-1]["saecke"] == 66
    assert "saecke" not in bs.geliefert({}, 0.99, None, HEUTE, {})["lieferungen"][-1]


def test_eine_neue_menge_verwirft_die_anzahl_der_saecke(bs):
    """Nach einer korrigierten Menge passt die Zahl der Säcke nicht mehr dazu."""
    lager = {
        "bestand": 0.99,
        "seit": "2026-11-18",
        "lieferungen": [{"tag": "2026-11-18", "menge": 0.99, "saecke": 66}],
    }
    assert bs.lieferung_bearbeiten(lager, 0, {"preis": 300.0})["lieferungen"][0]["saecke"] == 66
    assert "saecke" not in bs.lieferung_bearbeiten(lager, 0, {"menge": 1.2})["lieferungen"][0]


def test_lieferung_bearbeiten_aendert_preis_ohne_den_vorrat(bs):
    lager = {
        "bestand": 7.0,
        "seit": "2026-11-18",
        "lieferungen": [
            {"tag": "2026-11-01", "menge": 3.0},
            {"tag": "2026-11-18", "menge": 4.0},
        ],
    }
    neu = bs.lieferung_bearbeiten(lager, 0, {"preis": 900.0, "notiz": "Müller"})
    assert neu["lieferungen"][0] == {
        "tag": "2026-11-01",
        "menge": 3.0,
        "preis": 900.0,
        "notiz": "Müller",
    }
    assert neu["bestand"] == 7.0


def test_lieferung_loeschen_nimmt_die_letzte_vom_vorrat(bs):
    lager = {
        "bestand": 7.0,
        "seit": "2026-11-18",
        "lieferungen": [
            {"tag": "2026-11-01", "menge": 3.0},
            {"tag": "2026-11-18", "menge": 4.0},
        ],
    }
    # Die letzte Lieferung löschen: ihr Zuwachs geht vom Vorrat ab. Der Vorrat davor galt am
    # selben Tag; das Datum bleibt, sonst zählte der Verbrauch dazwischen doppelt.
    neu = bs.lieferung_bearbeiten(lager, 1, None)
    assert [x["tag"] for x in neu["lieferungen"]] == ["2026-11-01"]
    assert neu["bestand"] == 3.0
    assert neu["seit"] == "2026-11-18"
    # Auch eine frühere Lieferung steckt im Vorrat, solange danach kein Rest gezählt wurde.
    frueher = bs.lieferung_bearbeiten(lager, 0, None)
    assert [x["tag"] for x in frueher["lieferungen"]] == ["2026-11-18"]
    assert frueher["bestand"] == 4.0


def test_lieferung_loeschen_nimmt_ihre_gelernte_korrektur_zurueck(bs):
    lager = {"art": "hackgut", "weise": "waerme", "bestand": 10.0, "seit": "2026-11-01"}
    neu = bs.geliefert(lager, 30.0, 4.0, HEUTE, {"2026-11-05": 2.0, "2026-11-10": 2.0})
    assert neu["korrekturen"] == [1.5]
    ohne = bs.lieferung_bearbeiten(neu, 0, None)
    assert ohne["korrekturen"] == []
    # Der gezählte Rest bleibt als Vorrat stehen.
    assert ohne["bestand"] == 4.0


def test_ein_geleerter_preis_entfernt_ihn_ein_fehlender_nicht(bs):
    lager = {"lieferungen": [{"tag": "2026-11-01", "menge": 3.0, "preis": 900.0, "notiz": "A"}]}
    ohne_preis = bs.lieferung_bearbeiten(lager, 0, {"preis": None})
    assert ohne_preis["lieferungen"][0] == {"tag": "2026-11-01", "menge": 3.0, "notiz": "A"}
    nur_menge = bs.lieferung_bearbeiten(lager, 0, {"menge": 2.0})
    assert nur_menge["lieferungen"][0]["preis"] == 900.0


def test_ein_eingetragener_bestand_ist_keine_lieferung(bs):
    lager = {
        "lieferungen": [
            {"tag": "2026-11-01", "menge": 3.0, "id": 1},
            {"tag": "2026-11-05", "menge": 0.0, "id": 2},
        ]
    }
    assert [bs.platz_der_lieferung(lager, k) for k in (1, 2, 3)] == [0, None, None]


def test_nur_die_letzten_drei_korrekturen_zaehlen(bs):
    lager = {"bestand": 10.0, "seit": "2026-11-01", "korrekturen": [1.0, 1.1, 1.2]}
    neu = bs.geliefert(lager, 5.0, 0.0, HEUTE, {"2026-11-05": 5.0})
    assert neu["korrekturen"] == [1.1, 1.2, 2.0]


@pytest.mark.parametrize("rest", [0.0, 9.9, 12.0])
def test_ein_berichtigter_bestand_ist_keine_korrektur(bs, rest):
    """Mehr als doppelt oder weniger als halb so viel wie gerechnet: der alte Vorrat stimmte nicht."""
    lager = {"bestand": 10.0, "seit": "2026-11-01", "korrekturen": [1.1]}
    neu = bs.geliefert(lager, 0.0, rest, HEUTE, {"2026-11-05": 1.0})
    assert neu["korrekturen"] == [1.1]
    assert neu["bestand"] == rest


def test_lieferung_ohne_rest_rechnet_weiter(bs):
    lager = {"bestand": 10.0, "seit": "2026-11-01", "korrekturen": [1.2]}
    neu = bs.geliefert(lager, 5.0, None, HEUTE, {"2026-11-05": 2.0}, aktuell=8.0)
    assert neu["bestand"] == 13.0
    assert neu["korrekturen"] == [1.2]


def test_reicht_bis_aus_mittel_der_letzten_tage(bs):
    lager = {"art": "hackgut", "weise": "waerme", "bestand": 10.0, "seit": "2026-11-01"}
    je_tag = 120 / (0.9 * 745)
    # Unter 14 Tagen gibt es keine Kennlinie, dann gilt allein das Mittel.
    verbrauch = {d: je_tag for d in tage(13)}
    b = bs.befund(lager | {"bestand": 10.0 + 13 * je_tag}, verbrauch, HEUTE)
    assert b.art == "brennstoff"
    assert b.wert == 56.0
    assert b.angaben["datum"] == (HEUTE + timedelta(days=56)).isoformat()
    assert b.angaben["einheit"] == "Srm"
    assert b.stufe == "vorlaeufig"


def test_ohne_vorrat_braucht_daten(bs):
    assert bs.befund({"art": "pellets"}, {}, HEUTE).grund == "vorrat"


def test_bald_leer_ist_hinweis(bs):
    lager = {"art": "pellets", "weise": "zaehler", "bestand": 0.3, "seit": HEUTE.isoformat()}
    verbrauch = {d: 0.05 for d in tage(14)}
    b = bs.befund(lager, verbrauch, HEUTE)
    assert b.wert == 6.0
    assert b.status == "hinweis"
    assert b.stufe == "belastbar"


def test_ohne_verbrauch_ruht(bs):
    lager = {"art": "pellets", "weise": "zaehler", "bestand": 3.0, "seit": HEUTE.isoformat()}
    b = bs.befund(lager, {d: 0.0 for d in tage(14)}, HEUTE)
    assert b.wert is None
    assert b.angaben["ruht"] is True


def test_vorjahr_ueberspringt_den_sommer(bs):
    heute = date(2027, 4, 1)
    verbrauch = {}
    for i in range(380, 0, -1):
        tag = heute - timedelta(days=i)
        verbrauch[tag.isoformat()] = 0.05 if tag.month in (10, 11, 12, 1, 2, 3, 4) else 0.002
    lager = {"art": "pellets", "weise": "zaehler", "bestand": 2.0, "seit": "2026-01-01"}
    b = bs.befund(
        lager | {"bestand": 2.0 + sum(v for d, v in verbrauch.items() if d > "2026-01-01")},
        verbrauch,
        heute,
    )
    assert b.angaben["vorjahr"] is True
    jahr = {tag[5:]: wert for tag, wert in verbrauch.items() if tag >= "2026-04-01"}
    assert load_standalone("befund.pflege").vorschau(2.0, heute, jahr) > date(2027, 10, 1)
    # Die Kennlinie ist vorsichtiger als das Vorjahr, sieht den Sommer aber auch: linear wäre es Mai.
    assert b.angaben["datum"] > "2027-07-01"


def _lager_mit(*lieferungen, bestand, **mehr):
    return {
        "bestand": bestand,
        "seit": lieferungen[-1]["tag"],
        "lieferungen": list(lieferungen),
    } | mehr


def test_eine_korrigierte_aeltere_lieferung_wirkt_bis_zum_naechsten_rest(bs):
    """A 30 statt 3, danach B ohne Rest: der Fehler steckt noch im Vorrat und geht heraus."""
    a = {"tag": "2026-11-01", "menge": 30.0, "rest": None}
    b = {"tag": "2026-11-18", "menge": 2.0, "rest": None}
    lager = _lager_mit(a, b, bestand=31.2)
    assert bs.lieferung_bearbeiten(lager, 0, {"menge": 3.0})["bestand"] == pytest.approx(4.2)
    assert bs.lieferung_bearbeiten(lager, 0, None)["bestand"] == pytest.approx(1.2)


def test_eine_aeltere_lieferung_folgt_der_klemme_auf_null(bs):
    """A 3 t, danach 5 t Verbrauch, also leer; B 2 t. Der Überhang zählt weder beim Ändern noch beim Löschen."""
    lager = bs.geliefert({}, 3.0, None, date(2026, 11, 1), {})
    verbrauch = {"2026-11-05": 5.0}
    aktuell = bs.bestand(lager, verbrauch, klemmen=False)
    assert aktuell == pytest.approx(-2.0)
    lager = bs.geliefert(lager, 2.0, None, date(2026, 11, 10), verbrauch, aktuell)
    assert lager["bestand"] == 2.0
    assert bs.lieferung_bearbeiten(lager, 0, {"menge": 6.0})["bestand"] == pytest.approx(3.0)
    assert bs.lieferung_bearbeiten(lager, 0, None)["bestand"] == pytest.approx(2.0)
    # Zurück auf die alte Menge stellt den alten Stand wieder her.
    mehr = bs.lieferung_bearbeiten(lager, 0, {"menge": 6.0})
    assert bs.lieferung_bearbeiten(mehr, 0, {"menge": 3.0})["bestand"] == pytest.approx(2.0)


def test_ein_spaeterer_rest_haelt_den_vorrat_fest(bs):
    """Nach einem gezählten Rest gilt der Vorrat; eine ältere Korrektur ändert ihn nicht."""
    a = {"tag": "2026-11-01", "menge": 30.0, "rest": None}
    b = {"tag": "2026-11-18", "menge": 2.0, "rest": 1.0}
    lager = _lager_mit(a, b, bestand=3.0)
    assert bs.lieferung_bearbeiten(lager, 0, {"menge": 3.0})["bestand"] == 3.0
    assert bs.lieferung_bearbeiten(lager, 0, None)["bestand"] == 3.0


def test_die_menge_der_letzten_lieferung_aendert_den_vorrat(bs):
    lager = _lager_mit({"tag": "2026-11-18", "menge": 4.0, "rest": None}, bestand=7.0)
    assert bs.lieferung_bearbeiten(lager, 0, {"menge": 5.0})["bestand"] == 8.0


def test_ohne_jede_eintragung_fehlt_der_vorrat_wieder(bs):
    lager = _lager_mit({"tag": "2026-11-18", "menge": 4.0, "rest": None}, bestand=4.0)
    ohne = bs.lieferung_bearbeiten(lager, 0, None)
    assert ohne["lieferungen"] == []
    assert "bestand" not in ohne and "seit" not in ohne
    assert bs.befund(ohne, {}, HEUTE).status == "braucht_daten"


def test_loeschen_holt_eine_verdraengte_korrektur_zurueck(bs):
    """Gelernt werden nur drei Korrekturen; nach dem Löschen rückt die ältere wieder nach."""
    eintraege = [
        {"tag": f"2026-1{i}-01", "menge": 1.0, "rest": 0.5, "korrektur": k}
        for i, k in enumerate((1.1, 1.2, 1.3, 1.4))
    ]
    lager = _lager_mit(*eintraege, bestand=1.5, korrekturen=[1.2, 1.3, 1.4])
    assert bs.lieferung_bearbeiten(lager, 3, None)["korrekturen"] == [1.1, 1.2, 1.3]


def test_jede_lieferung_bekommt_eine_feste_kennung(bs):
    """Die Kennung zählt je Lager hoch und wird nach dem Löschen nicht neu vergeben."""
    lager = bs.geliefert({}, 3.0, None, HEUTE, {})
    lager = bs.geliefert(lager, 2.0, None, HEUTE, {})
    assert [x["id"] for x in lager["lieferungen"]] == [1, 2]
    lager = bs.lieferung_bearbeiten(lager, 1, None)
    lager = bs.geliefert(lager, 4.0, None, HEUTE, {})
    assert [x["id"] for x in lager["lieferungen"]] == [1, 3]
    assert [x["id"] for x in bs.lieferliste(lager)] == [3, 1]
    assert bs.platz_der_lieferung(lager, 3) == 1
    assert bs.platz_der_lieferung(lager, 2) is None


def test_alte_lieferungen_bekommen_beim_laden_eine_kennung():
    archiv_modul = load_standalone("befund.archiv")
    roh = {
        "brennstoff": {"/1/60/0": {"lager": {"lieferungen": [{"tag": "2026-10-01", "menge": 3.0}]}}}
    }
    lager = archiv_modul.Archiv.aus_dict(roh).lager("/1/60/0")
    assert lager["lieferungen"][0]["id"] == 1
    assert lager["lieferung_zaehler"] == 1


def test_ein_kaputter_listeneintrag_leert_das_archiv_nicht():
    archiv_modul = load_standalone("befund.archiv")
    roh = {
        "brennstoff": {
            "/1/60/0": {"lager": {"lieferungen": ["kaputt", {"tag": "2026-10-01", "menge": 3.0}]}}
        }
    }
    lager = archiv_modul.Archiv.aus_dict(roh).lager("/1/60/0")
    assert lager["lieferungen"][1]["id"] == 1


def test_ohne_vorrat_nennt_der_befund_die_lagereinheit(bs):
    """Die erste Befüllung braucht die Einheit, damit sie sich in Säcken eintragen lässt."""
    b = bs.befund({"art": "pellets"}, {}, HEUTE)
    assert b.status == "braucht_daten"
    assert b.angaben == {"einheit": "t"}


def test_eine_lieferung_traegt_ihren_liefertag(bs):
    """Der Liefertag ordnet Liste und Kostenjahr; gebucht wird der Vorrat beim Eintragen."""
    lager = bs.geliefert({}, 3.0, None, HEUTE, {}, preis=900.0, tag=date(2025, 12, 30))
    lager = bs.geliefert(lager, 2.0, None, HEUTE, {}, preis=600.0)
    assert [x["tag"] for x in lager["lieferungen"]] == ["2025-12-30", "2026-11-20"]
    assert lager["seit"] == "2026-11-20"
    assert list(bs.kosten_je_jahr(bs.lieferliste(lager))) == ["2026", "2025"]
    # Ein geänderter Tag schiebt die Lieferung in ihr Jahr und an ihren Platz in der Liste.
    lager = bs.lieferung_bearbeiten(lager, 1, {"tag": "2025-12-01"})
    assert [x["tag"] for x in bs.lieferliste(lager)] == ["2025-12-30", "2025-12-01"]
    assert list(bs.kosten_je_jahr(bs.lieferliste(lager))) == ["2025"]


@pytest.mark.parametrize(
    "verbrauch",
    [{}, {d: 0.0 for d in tage(14)}, {d: 1.0 for d in tage(14)}],
    ids=["ohne_tage", "ruht", "aufgebraucht"],
)
def test_leerer_vorrat_ist_immer_ein_hinweis(bs, verbrauch):
    """Vorrat null: „Lager leer?“ steht an, ob schon Tage gesammelt sind oder nicht."""
    lager = {"art": "hackgut", "weise": "waerme", "bestand": 0.0, "seit": "2026-11-01"}
    b = bs.befund(lager, verbrauch, HEUTE)
    assert b.status == "hinweis"
    assert b.angaben["leer"] is True
    assert b.wert == 0.0
    assert b.angaben["datum"] == HEUTE.isoformat()


def test_der_verbrauch_zehrt_den_vorrat_auf_und_loeschen_stellt_null_wieder_her(bs):
    """Ist der gerechnete Vorrat aufgebraucht, bringt das Löschen einer neuen Lieferung null zurück.

    Der Stand davor liegt dann unter null; das Löschen setzt nichts Neues, es stellt ihn wieder her.
    """
    frueher = [{"tag": "2026-11-01", "menge": 10.0, "rest": 5.0, "id": 3}]
    lager = {"art": "hackgut", "bestand": 15.0, "seit": "2026-11-01", "lieferungen": frueher}
    verbrauch = {(date(2026, 11, 1) + timedelta(days=i)).isoformat(): 1.0 for i in range(1, 19)}
    aktuell = bs.bestand(lager, verbrauch, klemmen=False)
    assert aktuell == -3.0
    neu = bs.geliefert(lager, 2.0, None, HEUTE, verbrauch, aktuell)
    assert bs.bestand(neu, verbrauch) == 2.0
    ohne = bs.lieferung_bearbeiten(neu, len(neu["lieferungen"]) - 1, None)
    assert bs.bestand(ohne, verbrauch) == 0.0
    # Mit Vorrat davor kehrt genau dieser zurück.
    neu = bs.geliefert(lager, 2.0, None, HEUTE, {}, 15.0)
    assert bs.bestand(bs.lieferung_bearbeiten(neu, 1, None), {}) == 15.0


def test_lieferliste_nennt_die_wirkung_auf_den_vorrat(bs):
    """Mit Lagerraum trägt jede Lieferung, was Löschen und eine neue Menge am Vorrat ändern."""
    gestern = HEUTE - timedelta(days=1)
    gezaehlt = [{"tag": "2026-11-01", "menge": 0.0, "rest": 6.7, "id": 1}]
    lager = {"art": "pellets", "lagerraum": {"hoechst": 30.0}, "bestand": 6.7, "seit": "2026-11-01"}
    lager = bs.geliefert(
        lager | {"lieferungen": gezaehlt, "lieferung_zaehler": 1}, 2.0, None, gestern, {}, 6.7
    )
    verbrauch = {HEUTE.isoformat(): 0.2}
    angaben = bs.befund(lager, verbrauch, HEUTE).angaben
    assert angaben["lagerraum"] == {"hoechst": 30.0, "gebucht": 8.7, "verbraucht": 0.2}
    [eintrag] = angaben["lieferungen"]
    assert eintrag["ohne"] == 6.5
    assert eintrag["danach"] == []
    # Ein späterer Rest hält den Vorrat fest: Ändern und Löschen wirken nicht mehr.
    lager = bs.geliefert(lager, 1.0, 8.0, HEUTE, {}, 8.5)
    eintraege = {e["id"]: e for e in bs.befund(lager, verbrauch, HEUTE).angaben["lieferungen"]}
    assert eintraege[2]["danach"] is None
    assert "ohne" not in eintraege[2]
    assert eintraege[3]["danach"] == []


def test_lieferliste_reicht_die_aenderung_ueber_spaetere_lieferungen(bs):
    """Spätere Lieferungen ohne Rest geben ihren Stand davor mit; der Dialog rechnet damit nach."""
    lager = {"art": "pellets", "lagerraum": {"hoechst": 30.0}, "bestand": 1.0, "seit": "2026-11-01"}
    lager = bs.geliefert(lager, 2.0, None, HEUTE, {}, 1.0)
    lager = bs.geliefert(lager, 3.0, None, HEUTE, {}, -0.5)
    eintraege = {e["id"]: e for e in bs.befund(lager, {}, HEUTE).angaben["lieferungen"]}
    assert eintraege[1]["danach"] == [-0.5]
    assert eintraege[2]["danach"] == []


def test_nur_die_zuletzt_eingetragen_traegt_das_warnlevel(bs):
    """Der Dialog nennt das Warnlevel nur bei der letzten Befüllung; nur sie schreibt es."""
    lager = {"art": "pellets", "lagerraum": {"hoechst": 30.0}, "bestand": 1.0, "seit": "2026-11-01"}
    lager = bs.geliefert(lager, 2.0, None, HEUTE, {}, 1.0)
    lager = bs.geliefert(lager, 3.0, None, HEUTE - timedelta(days=3), {}, 3.0)
    assert bs.zuletzt_eingetragen(lager) == 2
    eintraege = {e["id"]: e for e in bs.befund(lager, {}, HEUTE).angaben["lieferungen"]}
    assert eintraege[2]["zuletzt_eingetragen"] is True
    assert "zuletzt_eingetragen" not in eintraege[1]


def test_ohne_lagerraum_bleibt_die_lieferliste_schlank(bs):
    lager = bs.geliefert(
        {"art": "pellets", "bestand": 1.0, "seit": "2026-11-01"}, 2.0, None, HEUTE, {}, 1.0
    )
    [eintrag] = bs.befund(lager, {}, HEUTE).angaben["lieferungen"]
    assert "danach" not in eintrag and "ohne" not in eintrag


def _energie(bs, lager, *laeufe):
    """Den Energiezähler über mehrere Läufe führen; jeder Lauf ist (Tag, Verbrauch je Tag)."""
    stand = {}
    for heute, roh in laeufe:
        stand = bs.energie_buchen(stand, lager, roh, heute)
    return stand["kwh"]


PELLETS = {"art": "pellets", "weise": "zaehler"}
GESTERN, VORGESTERN = HEUTE - timedelta(days=1), HEUTE - timedelta(days=2)
TAG, TAG_1, TAG_2 = HEUTE.isoformat(), GESTERN.isoformat(), VORGESTERN.isoformat()


def test_energie_zaehlt_erst_ab_dem_ersten_lauf(bs):
    assert _energie(bs, PELLETS, (GESTERN, {TAG_2: 0.05, TAG_1: 0.01})) == 0.0


def test_energie_waechst_um_den_neuen_verbrauch(bs):
    laeufe = [(GESTERN, {TAG_1: 0.01}), (GESTERN, {TAG_1: 0.03}), (GESTERN, {TAG_1: 0.03})]
    assert _energie(bs, PELLETS, *laeufe) == pytest.approx(0.02 * 4800)
    laeufe.append((HEUTE, {TAG_1: 0.04, TAG: 0.01}))
    assert _energie(bs, PELLETS, *laeufe) == pytest.approx(0.04 * 4800)


def test_energie_holt_tage_ohne_zaehlerstand_nach(bs):
    laeufe = [(VORGESTERN, {TAG_2: 0.0}), (HEUTE, {}), (HEUTE, {TAG_1: 0.02, TAG: 0.02})]
    assert _energie(bs, PELLETS, *laeufe) == pytest.approx(0.04 * 4800)


def test_energie_faellt_nie(bs):
    """Ein kleinerer Heizwert und ein zurückgenommener Sack ändern nur, was danach kommt."""
    stand = bs.energie_buchen({}, PELLETS, {TAG: 0.0}, HEUTE)
    stand = bs.energie_buchen(stand, PELLETS, {TAG: 0.03}, HEUTE)
    vorher = stand["kwh"]
    for lager, menge in ((PELLETS | {"heizwert": 4000.0}, 0.03), (PELLETS, 0.015), (PELLETS, 0.03)):
        stand = bs.energie_buchen(stand, lager, {TAG: menge}, HEUTE)
        assert stand["kwh"] == vorher


def test_eine_andere_rechenweise_bucht_die_energie_nicht_noch_einmal(bs):
    stand = bs.energie_buchen({}, PELLETS, {TAG: 0.0}, HEUTE)
    stand = bs.energie_buchen(stand, PELLETS, {TAG: 0.02}, HEUTE)
    waerme = {"art": "pellets", "weise": "waerme"}
    for lager, menge in ((waerme, 0.02), (PELLETS, 0.02)):
        stand = bs.energie_buchen(stand, lager, {TAG: menge}, HEUTE)
        assert stand["kwh"] == pytest.approx(96)
    stand = bs.energie_buchen(stand, PELLETS, {TAG: 0.03}, HEUTE)
    assert stand["kwh"] == pytest.approx(144)


@requires_ha()
def test_ein_ungelesener_wirkungsgrad_kostet_die_energie_keinen_tag(monkeypatch):
    """Nach einem Neustart über Mitternacht kommen Wirkungsgrad und abgeschlossener Vortag zusammen."""
    from custom_components.heatnexus.befund import brennstoff_entitaeten as be

    tage_k: dict[str, dict] = {}
    archiv = SimpleNamespace(
        tage_k={"/1/60/0": tage_k}, zaehler=lambda _: {}, lager=lambda _: {"weise": "waerme"}
    )
    daten: dict[str, dict] = {"oids": {}}
    sammler = SimpleNamespace(archiv=archiv, coordinator=SimpleNamespace(data=daten))
    monkeypatch.setattr(be.BrennstoffEnergie, "_sammler", property(lambda _: sammler))
    kessel = SimpleNamespace(prefix="/1/60/0", device_id="bio", fct_type=9, ohne_leistung=False)
    energie = be.BrennstoffEnergie("a", kessel)

    def buchen(tag: date, grad: str | None) -> None:
        monkeypatch.setattr(
            be, "dt_util", SimpleNamespace(now=lambda: SimpleNamespace(date=lambda: tag))
        )
        daten["oids"]["/1/61/1/54/2/0"] = grad
        energie._buchen()

    buchen(GESTERN, "87")
    buchen(HEUTE, None)
    tage_k[TAG_1] = {"kwh": 120.0}
    buchen(HEUTE, "87")

    assert energie.native_value == pytest.approx(120 / 0.87, abs=0.6)


def test_energie_aus_waerme_haengt_nicht_am_heizwert(bs):
    lager = {"art": "pellets", "weise": "waerme", "wirkungsgrad": 0.8}
    stand = {}
    for kwh, heizwert in ((0.0, 4800.0), (80.0, 4800.0), (80.0, 5000.0)):
        mit = lager | {"heizwert": heizwert}
        roh = bs.tagesverbrauch(mit, {TAG: {"kwh": kwh}}, {}, mit_korrektur=False)
        stand = bs.energie_buchen(stand, mit, roh, HEUTE)
    assert stand["kwh"] == pytest.approx(100.0, abs=0.6)


def test_eine_berichtigung_kurz_nach_dem_zaehlen_lernt_nichts(bs):
    """20 kg Unterschied bei 12 kg Verbrauch sind Rundung, kein Mehrverbrauch."""
    lager = {"bestand": 3.0, "seit": "2026-11-04", "korrekturen": []}
    neu = bs.geliefert(lager, 0.0, 2.98, HEUTE, {"2026-11-05": 0.012})
    assert neu["korrekturen"] == []
    neu = bs.geliefert(lager, 0.0, 2.4, HEUTE, {"2026-11-05": 0.5})
    assert neu["korrekturen"] == [1.2]


def test_ein_stand_ohne_fuellmenge_bucht_nach_dem_update_weiter(bs):
    lager = {"art": "scheitholz", "weise": "anheizen", "fuellmenge": 50.0}

    def roh(stand):
        zaehler = {GESTERN.isoformat(): 100.0, TAG: stand}
        return bs.tagesverbrauch(lager, {}, zaehler, mit_korrektur=False)

    alt = bs.energie_buchen({}, lager, roh(100.0), HEUTE) | {"grundlage": ["anheizen", None]}
    neu = bs.energie_buchen(alt, lager, roh(101.0), HEUTE)
    assert neu["kwh"] == pytest.approx(50 / 488 * bs.HEIZWERT["scheitholz"], abs=0.5)
    assert neu["grundlage"] == ["anheizen", 50.0]


def test_eine_neue_fuellmenge_bucht_keine_energie_nach(bs):
    alt = {"art": "scheitholz", "weise": "anheizen", "fuellmenge": 50.0}
    neu = alt | {"fuellmenge": 64.0}
    zaehler = {GESTERN.isoformat(): 100.0, TAG: 102.0}

    def roh(lager, stand):
        return bs.tagesverbrauch(lager, {}, zaehler | {TAG: stand}, mit_korrektur=False)

    stand = bs.energie_buchen({}, alt, roh(alt, 100.0), HEUTE)
    stand = bs.energie_buchen(stand, alt, roh(alt, 102.0), HEUTE)
    vorher = stand["kwh"]
    stand = bs.energie_buchen(stand, neu, roh(neu, 102.0), HEUTE)
    assert stand["kwh"] == vorher
    stand = bs.energie_buchen(stand, neu, roh(neu, 103.0), HEUTE)
    assert stand["kwh"] == pytest.approx(vorher + 64 / 488 * bs.HEIZWERT["scheitholz"], abs=0.5)


@requires_ha()
def test_die_purowin_rechnet_mit_dem_zuletzt_gelesenen_brennstoff():
    """Fehlt `38/127` nach einem Start, gälte sonst Hackgut, und der Vorrat stünde auf leer."""
    from custom_components.heatnexus.befund import brennstofflauf
    from custom_components.heatnexus.befund.archiv import Archiv

    kessel = SimpleNamespace(prefix="/1/60/0", fct_type=25, ohne_leistung=False)
    adresse = "/1/60/0/38/127/0"
    beschreibung = {"oid": adresse, "prefix": "/1/60/0", "type": "sensor"}
    anlage = SimpleNamespace(data={"devices": [beschreibung], "oids": {adresse: None}})
    archiv = Archiv()
    assert brennstofflauf.brennstoff_unbekannt(anlage, archiv, kessel)

    anlage.data["oids"][adresse] = "2"
    archiv.kesselwerte_setzen("/1/60/0", brennstofflauf.kesselwerte(anlage, kessel, {}))
    anlage.data["oids"][adresse] = None
    archiv = Archiv.aus_dict(archiv.als_dict())
    assert brennstofflauf.vorgabe_mit_stand(anlage, archiv, kessel)["art"] == "pellets"
    assert not brennstofflauf.brennstoff_unbekannt(anlage, archiv, kessel)
