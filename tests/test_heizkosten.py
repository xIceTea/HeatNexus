"""Heizkosten: Verbrauch zum Preis seiner Zeit buchen, je Zeitraum summieren, als Karte ausgeben."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

HEUTE = date(2026, 1, 5)
TAG = "2026-01-05"
HYBRID, PUMPE, KESSEL, AEROWIN = "/1/60/2", "/1/60/1", "/1/60/0", "/1/61/1"
OHNE_WERTE = SimpleNamespace(data={"devices": [], "oids": {}})


def _hk():
    from custom_components.heatnexus.befund import heizkosten

    return heizkosten


def _buchen(schritte, **fest):
    hk = _hk()
    tage, stand = {}, {}
    for heute, preis, werte in schritte:
        m = hk.Messung(
            {n: werte[n] for n in ("heizen", "ww") if n in werte},
            strom=werte.get("strom"),
            kuehlen=werte.get("kuehlen"),
            cop=werte.get("cop"),
            zeit=werte.get("zeit"),
            **({"zaehler": werte["zaehler"]} if "zaehler" in werte else {}),
            **fest,
        )
        tage, stand = hk.pumpe_buchen(tage, stand, m, preis, heute)
    return tage


def test_jede_kwh_zaehlt_zum_preis_ihrer_zeit():
    tage = _buchen(
        [
            (HEUTE, 20, {"heizen": 100, "strom": 50}),
            (HEUTE, 20, {"heizen": 106, "strom": 52}),
            (HEUTE, 40, {"heizen": 109, "strom": 53}),
        ]
    )
    # 2 kWh zu 20 ct und 1 kWh zu 40 ct; der Stand vor dem ersten Lauf zählt nicht.
    assert tage[TAG]["ct"] == 80
    assert tage[TAG]["kwh"] == 9


def test_ohne_stromzaehler_rechnet_der_cop_und_mitternacht_setzt_den_tageszaehler_zurueck():
    morgen = date(2026, 1, 6)
    tage = _buchen(
        [
            (HEUTE, 30, {"heizen": 10, "ww": 2, "cop": 3}),
            (HEUTE, 30, {"heizen": 12, "ww": 3, "cop": 3}),
            (morgen, 30, {"heizen": 1.5, "ww": 0, "cop": 3}),
        ],
        taeglich=True,
    )
    assert tage[TAG] == {"kwh": 3, "ct": 30, "kuehlen": 0, "geschaetzt": 1}
    assert tage["2026-01-06"]["kwh"] == 1.5


def test_ohne_preis_wartet_der_verbrauch_auf_den_naechsten():
    tage = _buchen(
        [
            (HEUTE, 20, {"heizen": 0, "strom": 0}),
            (HEUTE, None, {"heizen": 4, "strom": 1}),
            (HEUTE, 20, {"heizen": 8, "strom": 2}),
        ]
    )
    assert tage[TAG]["ct"] == 40


@pytest.mark.parametrize(
    "letzter",
    [{"strom": 102, "zaehler": "strom a"}, {"strom": 450, "zaehler": "strom b"}],
    ids=["ausfall", "wechsel"],
)
def test_nach_ausfall_oder_wechsel_des_stromzaehlers_zaehlt_kein_strom_doppelt(letzter):
    tage = _buchen(
        [
            (HEUTE, 30, {"heizen": 3, "strom": 100, "zaehler": "strom a", "cop": 3}),
            (HEUTE, 30, {"heizen": 6, "zaehler": "strom a", "cop": 3}),
            (HEUTE, 30, {"heizen": 9, "cop": 3} | letzter),
        ],
        taeglich=True,
    )
    # Zweimal 3 kWh Wärme mit COP 3 sind 2 kWh Strom.
    assert tage[TAG] == {"kwh": 6, "ct": 60, "kuehlen": 0, "geschaetzt": 1}


def test_kehrt_der_stromzaehler_ohne_cop_zurueck_zaehlt_keine_waerme_ohne_kosten():
    tage = _buchen(
        [
            (HEUTE, 30, {"heizen": 0, "strom": 100, "cop": 3}),
            (HEUTE, 30, {"heizen": 3, "cop": 3}),
            (HEUTE, 30, {"heizen": 9, "strom": 104}),
            (HEUTE, 30, {"heizen": 12, "strom": 105}),
        ],
        taeglich=True,
    )
    # 3 kWh Wärme gerechnet, 3 kWh gemessen; dazwischen ist der Strom unbekannt.
    assert (tage[TAG]["kwh"], tage[TAG]["ct"]) == (6, 60)


def test_ein_anderer_stromzaehler_beginnt_ohne_seinen_alten_stand():
    tage = _buchen(
        [
            (HEUTE, 30, {"heizen": 3, "strom": 100, "zaehler": "strom a", "cop": 3}),
            (HEUTE, 30, {"heizen": 6, "strom": 450, "zaehler": "strom b", "cop": 3}),
        ],
        taeglich=True,
    )
    assert tage[TAG]["ct"] == 30


@pytest.mark.parametrize(("stunde", "waerme"), [(0, 5), (12, 15)])
def test_nach_einer_nacht_ohne_messung_zaehlt_der_tageszaehler_ab_null(stunde, waerme):
    morgen = date(2026, 1, 6)
    tage = _buchen(
        [
            (HEUTE, 30, {"heizen": 10, "cop": 3, "zeit": datetime(2026, 1, 5, 23, 55, tzinfo=UTC)}),
            (
                morgen,
                30,
                {"heizen": 15, "cop": 3, "zeit": datetime(2026, 1, 6, stunde, 1, tzinfo=UTC)},
            ),
        ],
        taeglich=True,
    )
    assert tage["2026-01-06"]["kwh"] == waerme


def test_der_strom_einer_langen_luecke_zaehlt_nicht_zur_waerme_eines_tages():
    morgen = date(2026, 1, 8)
    abend = datetime(2026, 1, 5, 18, tzinfo=UTC)
    tage = _buchen(
        [
            (HEUTE, 30, {"heizen": 70, "strom": 500, "cop": 4, "zeit": abend}),
            # Drei Tage Pause: Der Stromzähler lief durch, der Tageszähler nennt nur heute.
            (
                morgen,
                30,
                {"heizen": 40, "strom": 580, "cop": 4, "zeit": abend.replace(day=8, hour=9)},
            ),
            (
                morgen,
                30,
                {"heizen": 44, "strom": 581, "cop": 4, "zeit": abend.replace(day=8, hour=10)},
            ),
        ],
        taeglich=True,
    )
    assert tage["2026-01-08"] == {"kwh": 44, "ct": 330, "kuehlen": 0, "geschaetzt": 1}


def test_nach_tagen_ohne_messung_steht_der_verbrauch_an_seinen_tagen():
    berlin = ZoneInfo("Europe/Berlin")
    # Sieben Tage mit der Umstellung am 29.03.: 167 Stunden, je Stunde 4 kWh Wärme und 1 kWh Strom.
    abend = datetime(2026, 3, 25, 18, tzinfo=berlin)
    zurueck = datetime(2026, 4, 1, 18, tzinfo=berlin)
    tage = _buchen(
        [
            (abend.date(), 30, {"heizen": 9000, "strom": 3000, "zeit": abend}),
            (zurueck.date(), 30, {"heizen": 9668, "strom": 3167, "zeit": zurueck}),
        ]
    )
    stunden = {25: 6, 26: 24, 27: 24, 28: 24, 29: 23, 30: 24, 31: 24}
    soll = {f"2026-03-{tag}": h for tag, h in stunden.items()} | {"2026-04-01": 18}
    assert {t: e["kwh"] / 4 for t, e in tage.items()} == pytest.approx(soll, abs=1e-3)
    assert {t: e["ct"] / 30 for t, e in tage.items()} == pytest.approx(soll, abs=1e-3)


def _nach_pause(beginn, ende, waerme, strom):
    return _buchen(
        [
            (beginn.date(), 30, {"heizen": 9000, "strom": 3000, "zeit": beginn}),
            (ende.date(), 30, {"heizen": 9000 + waerme, "strom": 3000 + strom, "zeit": ende}),
        ]
    )


def test_eine_lange_pause_ueber_den_jahreswechsel_verliert_nichts():
    tage = _nach_pause(
        datetime(2025, 12, 12, tzinfo=UTC), datetime(2026, 1, 21, tzinfo=UTC), 9600, 3200
    )
    raum = _hk().zeitraeume([({}, tage)], date(2026, 1, 21))
    # 40 Tage mit je 240 kWh, davon 20 im neuen Jahr.
    assert sum(e["kwh"] for e in tage.values()) == pytest.approx(9600)
    assert raum["jahr"]["erzeuger"][0]["kwh"] == pytest.approx(4800)
    assert raum["jahr"]["kosten"] == pytest.approx(480)


@pytest.mark.parametrize(
    ("waerme", "strom"),
    [
        pytest.param(990, 330, id="Sprung kurz über Mitternacht"),
        pytest.param(-8000, 90, id="nur die Wärme fällt"),
        pytest.param(300, -2900, id="nur der Strom fällt"),
    ],
)
def test_ein_sprung_nach_kurzer_pause_wird_nicht_gebucht(waerme, strom):
    tage = _nach_pause(
        datetime(2026, 1, 5, 23, tzinfo=UTC), datetime(2026, 1, 6, 1, 1, tzinfo=UTC), waerme, strom
    )
    assert {(e["kwh"], e["ct"]) for e in tage.values()} == {(0, 0)}


def test_ein_kurzer_abstand_ueber_mitternacht_zaehlt_zum_neuen_tag():
    tage = _buchen(
        [
            (
                HEUTE,
                30,
                {"heizen": 1, "strom": 1, "zeit": datetime(2026, 1, 5, 23, 59, tzinfo=UTC)},
            ),
            (
                date(2026, 1, 6),
                30,
                {"heizen": 4, "strom": 2, "zeit": datetime(2026, 1, 6, 0, 1, tzinfo=UTC)},
            ),
        ]
    )
    assert (tage[TAG]["kwh"], tage["2026-01-06"]["kwh"]) == (0, 3)


def test_springt_ein_zaehler_zaehlt_der_ganze_schritt_nicht():
    tage = _buchen(
        [(HEUTE, 30, {"heizen": 0, "strom": 0}), (HEUTE, 30, {"heizen": 640, "strom": 200})]
    )
    assert (tage[TAG]["kwh"], tage[TAG]["ct"]) == (0, 0)


def test_nach_pause_oder_neuer_rechenweise_wird_kein_alter_verbrauch_gebucht():
    hk = _hk()
    vorher = {TAG: {"kwh": 10, "ct": 100, "menge": 0.01}}
    pause = hk.brennstoff_buchen(vorher, {TAG: 0.05}, 3840, 40000, HEUTE, neu_ansetzen=True)
    assert pause == {TAG: {"kwh": 10, "ct": 100, "menge": 0.05}}
    waerme = hk.brennstoff_buchen(vorher, {TAG: 80}, 1, 10, HEUTE, "waerme")
    assert waerme == {TAG: {"kwh": 10, "ct": 100, "waerme": 80}}
    assert hk.brennstoff_buchen(waerme, {TAG: 90}, 1, 10, HEUTE, "waerme")[TAG]["ct"] == 200


def test_ein_neuer_heizwert_aendert_keine_gebuchten_tage(monkeypatch):
    from custom_components.heatnexus.befund import heizkostenlauf

    lager = {"art": "pellets", "weise": "waerme", "heizwert": 4800, "wirkungsgrad": 0.8}
    archiv = SimpleNamespace(
        kosten={},
        kosten_stand={},
        tage_k={},
        kosten_tage=lambda p: dict(archiv.kosten.get(p, {})),
    )
    waerme = 80.0
    monkeypatch.setattr(heizkostenlauf.waermepumpelauf, "ziele_von", lambda _c: [])
    monkeypatch.setattr(
        heizkostenlauf.brennstofflauf, "ziele_von", lambda _c: [SimpleNamespace(prefix=KESSEL)]
    )
    monkeypatch.setattr(heizkostenlauf, "_lager", lambda *_: lager)
    monkeypatch.setattr(heizkostenlauf, "_preise", lambda *_: (400, None))
    monkeypatch.setattr(
        heizkostenlauf.brennstofflauf,
        "verbrauch_roh",
        lambda _a, _p, lager, _heute: {TAG: waerme / (lager["heizwert"] * lager["wirkungsgrad"])},
    )
    zeit = datetime(2026, 1, 5, 12, tzinfo=UTC)
    heizkostenlauf.messen(OHNE_WERTE, archiv, 30, None, zeit)
    waerme = 118.4
    heizkostenlauf.messen(OHNE_WERTE, archiv, 30, None, zeit)
    # 38,4 kWh Wärme sind 10 kg zu 400 €/t.
    assert (archiv.kosten[KESSEL][TAG]["kwh"], archiv.kosten[KESSEL][TAG]["ct"]) == (38.4, 400)
    lager["heizwert"] = 4200
    heizkostenlauf.messen(OHNE_WERTE, archiv, 30, None, zeit)
    assert round(archiv.kosten[KESSEL][TAG]["ct"], 2) == 400


def test_ein_kessel_ohne_zaehler_zaehlt_schon_heute_und_seine_waerme_bleibt(monkeypatch):
    """Der Tag schließt erst um Mitternacht; bis dahin stand unter „Heute“ 0 €."""
    from custom_components.heatnexus.befund import heizkostenlauf
    from custom_components.heatnexus.befund.archiv import Archiv

    lager = {"art": "pellets", "weise": "waerme", "heizwert": 4800, "wirkungsgrad": 0.8}
    archiv = Archiv()
    monkeypatch.setattr(heizkostenlauf.waermepumpelauf, "ziele_von", lambda _c: [])
    monkeypatch.setattr(
        heizkostenlauf.brennstofflauf, "ziele_von", lambda _c: [SimpleNamespace(prefix=KESSEL)]
    )
    # Die Lieferungen zeigen den doppelten Verbrauch: Er kostet mehr, die Wärme bleibt.
    monkeypatch.setattr(heizkostenlauf, "_lager", lambda *_: lager | {"korrekturen": [2.0]})
    monkeypatch.setattr(heizkostenlauf, "_preise", lambda *_: (400, None))
    for stunde in range(8, 11):
        zeit = datetime(2026, 1, 5, stunde, tzinfo=UTC)
        archiv.messen_kessel(KESSEL, zeit, {"kw": 19.2, "bh": 100 + stunde, "starts": 5})
        heizkostenlauf.messen(OHNE_WERTE, archiv, 30, None, zeit)
    # Der erste Lauf setzt nur an; danach zwei volle Stunden mit zusammen 10 kg zu 400 €/t.
    tag = archiv.kosten_tage(KESSEL)[TAG]
    assert (tag["kwh"], tag["ct"]) == (38.4, 800)


def test_ein_takt_ohne_kesselwerte_bucht_mit_den_letzten(monkeypatch):
    """Ohne Brennstoff gälte Hackgut zum Pelletpreis, ohne Nennleistung ein verworfener Tag."""
    from custom_components.heatnexus.befund import heizkostenlauf
    from custom_components.heatnexus.befund.archiv import Archiv

    gelesen = {f"{KESSEL}/38/127/0": "2", f"{KESSEL}/39/61/0": "25", f"{HYBRID}/54/2/0": "80"}
    kessel = SimpleNamespace(prefix=KESSEL, fct_type=25, ohne_leistung=False)
    monkeypatch.setattr(heizkostenlauf.waermepumpelauf, "ziele_von", lambda _c: [])
    monkeypatch.setattr(heizkostenlauf.brennstofflauf, "ziele_von", lambda _c: [kessel])
    monkeypatch.setattr(heizkostenlauf, "_preise", lambda *_: (None, 400))
    archiv = Archiv()
    vortag = "2026-01-04"
    archiv.kosten[KESSEL] = {"2026-01-03": {"kwh": 0.0, "ct": 0.0, "waerme": 0.0}}
    # 460 kWh in einer Betriebsstunde trägt kein Kessel mit 25 kW.
    archiv.tage_k[KESSEL] = {
        "2026-01-03": {"kwh": 0.0, "bh": 99},
        vortag: {"kwh": 460.0, "bh": 100},
    }
    for stunde in range(8, 12):
        zeit = datetime(2026, 1, 5, stunde, tzinfo=UTC)
        archiv.messen_kessel(KESSEL, zeit, {"kw": 19.2, "bh": 100 + stunde, "starts": 5})
        oids = dict.fromkeys(gelesen) if stunde == 10 else gelesen
        anlage = SimpleNamespace(data={"devices": [], "oids": oids})
        heizkostenlauf.messen(anlage, archiv, 30, None, zeit)
    # Die gemerkten Werte überstehen auch einen Neustart.
    assert Archiv.aus_dict(archiv.als_dict()).kosten_stand == archiv.kosten_stand
    tage = archiv.kosten_tage(KESSEL)
    assert tage.get(vortag, {"ct": 0})["ct"] == 0
    # Drei volle Stunden sind 57,6 kWh aus 15 kg zu 400 €/t.
    assert (tage[TAG]["kwh"], round(tage[TAG]["ct"], 1)) == (57.6, 600)


def test_die_waerme_eines_kessels_gilt_als_geschaetzt(monkeypatch):
    """Die Wärme je Einheit Brennstoff folgt aus dem Wirkungsgrad, gemessen wird sie nicht."""
    from custom_components.heatnexus.befund import heizkostenlauf

    kessel = SimpleNamespace(prefix=KESSEL, device_id="k", fct_type=9)
    archiv = SimpleNamespace(
        kosten_tage=lambda _: {TAG: {"kwh": 20.0, "ct": 200.0}}, kosten_stand={}
    )
    monkeypatch.setattr(heizkostenlauf.waermepumpelauf, "ziele_von", lambda _: [])
    monkeypatch.setattr(heizkostenlauf.brennstofflauf, "ziele_von", lambda _: [kessel])
    monkeypatch.setattr(heizkostenlauf, "_lager", lambda *_: {"art": "pellets"})
    monkeypatch.setattr(heizkostenlauf, "_preise", lambda *_: (400.0, None))
    b = heizkostenlauf.befund(OHNE_WERTE, archiv, False, HEUTE)
    [zeile] = b["angaben"]["zeitraeume"]["heute"]["erzeuger"]
    assert (zeile["art"], zeile["geschaetzt"]) == ("pellets", True)


def test_ein_sprung_oder_ruecksprung_im_zaehler_ist_kein_verbrauch():
    tage = _buchen(
        [
            (HEUTE, 20, {"heizen": 1000, "strom": 500}),
            (HEUTE, 20, {"heizen": 5, "strom": 2}),
            (HEUTE, 20, {"heizen": 9000, "strom": 4000}),
        ]
    )
    assert tage[TAG]["kwh"] == 0 and tage[TAG]["ct"] == 0


def test_der_kessel_bucht_neuen_verbrauch_und_alter_bleibt_beim_alten_preis():
    hk = _hk()
    tage = hk.brennstoff_buchen({}, {"2026-01-04": 0.05, TAG: 0.01}, 3840, 40000, HEUTE)
    tage = hk.brennstoff_buchen(tage, {"2026-01-04": 0.05, TAG: 0.02}, 3840, 40000, HEUTE)
    tage = hk.brennstoff_buchen(tage, {TAG: 0.03}, 3840, 50000, HEUTE)
    # 10 kg zu 400 €/t und 10 kg zu 500 €/t; der Vortag und die ersten 10 kg lagen vor dem Beginn.
    assert tage == {TAG: {"kwh": 76.8, "ct": 900, "menge": 0.03}}
    assert hk.brennstoff_buchen({}, {TAG: 0.02}, 3840, None, HEUTE) == {}


def test_ein_zurueckgenommener_sack_kostet_nichts():
    hk = _hk()
    tage = hk.brennstoff_buchen({}, {TAG: 0.0}, 3840, 40000, HEUTE, ruecknahme=True)
    gebucht = hk.brennstoff_buchen(tage, {TAG: 0.015}, 3840, 40000, HEUTE, ruecknahme=True)
    assert gebucht[TAG]["ct"] == 600
    zurueck = hk.brennstoff_buchen(gebucht, {TAG: 0.0}, 3840, 40000, HEUTE, ruecknahme=True)
    assert zurueck == {TAG: {"kwh": 0, "ct": 0, "menge": 0.0}}
    # Seit dem Buchen wurde der Sack billiger oder teurer, oder die Rechnung hat pausiert.
    for preis, neu in ((30000, False), (50000, False), (40000, True)):
        zwei = hk.brennstoff_buchen(tage, {TAG: 0.03}, 3840, 40000, HEUTE)
        einer = hk.brennstoff_buchen(
            zwei, {TAG: 0.015}, 3840, preis, HEUTE, neu_ansetzen=neu, ruecknahme=True
        )
        assert einer[TAG] == gebucht[TAG]
    # Ein Zähler am Kessel läuft nicht zurück; ein kleinerer Stand ändert dort nichts.
    assert hk.brennstoff_buchen(gebucht, {TAG: 0.0}, 3840, 40000, HEUTE) == gebucht


def test_zeitraeume_summieren_heute_monat_und_jahr():
    tage = {
        "2025-12-31": {"kwh": 100, "ct": 1000},
        "2026-01-01": {"kwh": 40, "ct": 400},
        TAG: {"kwh": 10, "ct": 150, "kuehlen": 0},
        "2026-02-02": {"kwh": 5, "ct": 100, "kuehlen": 3},
    }
    raeume = _hk().zeitraeume([({"art": "waermepumpe"}, tage)], date(2026, 2, 2))
    assert raeume["jahr"]["kosten"] == 6.5
    assert raeume["jahr"]["seit"] is None
    [pumpe] = raeume["jahr"]["erzeuger"]
    # Der Tag mit Kühlen zählt zu den Kosten, nicht zum Preis je kWh Wärme.
    assert (pumpe["kwh"], pumpe["je_kwh"], pumpe["kuehlt"]) == (55, 11, True)
    [heute] = raeume["heute"]["erzeuger"]
    assert heute["je_kwh"] is None
    neu = _hk().zeitraeume([({}, {TAG: {"kwh": 1, "ct": 1}})], date(2026, 1, 9))
    assert neu["monat"]["seit"] == TAG and neu["heute"]["seit"] is None
    erster = _hk().zeitraeume([({}, {TAG: {"kwh": 1, "ct": 1}})], HEUTE)
    assert erster["heute"]["seit"] == TAG


def test_die_pelletpreise_erscheinen_nur_bei_deutlichem_abstand():
    hk = _hk()
    assert hk.preise_abweichend(400, 420) is None
    assert hk.preise_abweichend(None, 420) is None
    assert hk.preise_abweichend(400, 480) == {"steuerung": 400, "lieferung": 480}
    lieferungen = [{"menge": 2}, {"menge": 4, "preis": 1600}, {"menge": 1, "preis": 100}]
    assert hk.lieferpreis(lieferungen) == 400


def _beschreibung(prefix, fct, adresse, **mehr):
    geraet = {"fct_type": fct, "device_id": f"g{fct}", "device_name": f"Gerät {fct}"}
    return {"oid": f"{prefix}{adresse}", "prefix": prefix, "type": "sensor", **geraet, **mehr}


def _anlage(oids, *beschreibungen):
    return SimpleNamespace(
        data={"devices": list(beschreibungen), "oids": oids, "objects": {}},
        host="192.0.2.10",
        label="Anlage",
        last_update_success=True,
        async_add_listener=lambda _r: lambda: None,
        client=SimpleNamespace(
            steuerung_kennung=lambda: "steuerung-SN1",
            is_touch=False,
            devices=list(beschreibungen),
            register_poll_oid=lambda oid, _klasse=None: None,
            unregister_poll_oid=lambda oid, _klasse=None: None,
        ),
    )


def _hybrid():
    return _anlage(
        {
            f"{HYBRID}/54/0/0": "400",
            f"{PUMPE}/52/60/0": "10.0",
            f"{PUMPE}/52/62/0": "2.0",
            f"{PUMPE}/52/87/0": "3.0",
        },
        _beschreibung(HYBRID, 26, "/50/7/0"),
        *(_beschreibung(PUMPE, 7, a) for a in ("/52/60/0", "/52/87/0", "/52/51/0", "/52/62/0")),
    )


async def _eintrag(hass, anlage, **optionen):
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, state=ConfigEntryState.LOADED, options=optionen)
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {"192.0.2.10": anlage}}
    verwaltung = befund_holen(hass)
    await verwaltung.eintrag_starten(eintrag)
    [sammler] = verwaltung.sammler.values()
    return verwaltung, eintrag, sammler


async def _strom(hass, hass_ws_client):
    from custom_components.heatnexus.befund.websocket import async_register_befund

    async_register_befund(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "heatnexus/befund"})
    [stand] = (await client.receive_json())["result"]["anlagen"].values()
    abschnitte = [a for a in stand["abschnitte"] if a["art"] == "strom"]
    return {b["art"]: b for a in abschnitte for b in a["befunde"]}


@pytest.mark.parametrize(
    ("zaehler", "kosten", "geschaetzt"), [(None, 0.6, True), ("sensor.zaehler", 0.3, False)]
)
async def test_die_karte_der_biowin_hybrid(hass, hass_ws_client, zaehler, kosten, geschaetzt):
    from homeassistant.util import dt as dt_util

    anlage = _hybrid()
    optionen = {"strompreis_fest": 30.0}
    if zaehler:
        optionen["192.0.2.10"] = {"wp_stromzaehler": zaehler}
    hass.states.async_set("sensor.zaehler", "5000", {"unit_of_measurement": "Wh"})
    verwaltung, eintrag, sammler = await _eintrag(hass, anlage, **optionen)
    await sammler.messen(dt_util.now())
    anlage.data["oids"][f"{PUMPE}/52/60/0"] = "16.0"
    hass.states.async_set("sensor.zaehler", "6000", {"unit_of_measurement": "Wh"})
    await sammler.messen(dt_util.now())

    b = (await _strom(hass, hass_ws_client))["heizkosten"]
    assert b["wert"] == kosten
    [pumpe] = b["angaben"]["zeitraeume"]["heute"]["erzeuger"]
    assert (pumpe["art"], pumpe["kwh"], pumpe["geschaetzt"]) == ("waermepumpe", 6, geschaetzt)

    # Der gespeicherte Stand trägt Tage und Zählerstand über einen Neustart.
    from custom_components.heatnexus.befund.archiv import Archiv

    neu = Archiv.aus_dict(sammler.archiv.als_dict())
    assert neu.kosten == sammler.archiv.kosten
    assert neu.kosten_stand == sammler.archiv.kosten_stand
    await verwaltung.eintrag_stoppen(eintrag)


@pytest.mark.parametrize(("weitere", "angeboten"), [([], True), ([AEROWIN], False)])
def test_den_stromzaehler_gibt_es_nur_bei_einer_waermepumpe(monkeypatch, weitere, angeboten):
    from types import SimpleNamespace

    from custom_components.heatnexus import optionsformular

    pumpen = [SimpleNamespace(prefix=p, fct_type=7) for p in [PUMPE, *weitere]]
    monkeypatch.setattr(optionsformular, "koordinator", lambda *_: object())
    monkeypatch.setattr(optionsformular, "waermepumpen", lambda _: pumpen)
    assert bool(optionsformular._stromzaehlerfeld(None, "192.0.2.10", {})) is angeboten


async def test_ohne_strompreis_zaehlt_nichts_und_der_alte_stand_verfaellt(hass, hass_ws_client):
    from homeassistant.util import dt as dt_util

    verwaltung, eintrag, sammler = await _eintrag(hass, _hybrid())
    sammler.archiv.kosten_stand = {PUMPE: {"heizen": 1.0}}
    await sammler.messen(dt_util.now())
    assert sammler.archiv.kosten == {} and sammler.archiv.kosten_stand == {}
    assert await _strom(hass, hass_ws_client) == {}
    await verwaltung.eintrag_stoppen(eintrag)


def test_der_stromzaehler_folgt_einer_umbenennung_und_laedt_nicht_neu():
    from custom_components.heatnexus.erkennungsstand import NUR_ANZEIGE_OPTIONEN
    from custom_components.heatnexus.formulare import normalize_options
    from custom_components.heatnexus.verweise import anlagenoptionen_umschreiben

    optionen = {"192.0.2.10": {"wp_stromzaehler": "sensor.a", "stromtarif_quelle": "sensor.b"}}
    assert anlagenoptionen_umschreiben(optionen, "sensor.a", "sensor.c") == {
        "192.0.2.10": {"wp_stromzaehler": "sensor.c", "stromtarif_quelle": "sensor.b"}
    }
    assert "wp_stromzaehler" in NUR_ANZEIGE_OPTIONEN
    assert normalize_options({"wp_stromzaehler": " sensor.a "})["wp_stromzaehler"] == "sensor.a"
    assert "wp_stromzaehler" not in normalize_options({})


def test_eine_neue_fuellmenge_am_logwin_bucht_keine_kosten_nach(monkeypatch):
    from custom_components.heatnexus.befund import heizkostenlauf
    from custom_components.heatnexus.befund.archiv import Archiv

    lager = {"art": "scheitholz", "weise": "anheizen", "fuellmenge": 50.0}
    archiv = Archiv()
    kessel = SimpleNamespace(prefix=KESSEL, fct_type=10, ohne_leistung=True)
    monkeypatch.setattr(heizkostenlauf.waermepumpelauf, "ziele_von", lambda _c: [])
    monkeypatch.setattr(heizkostenlauf.brennstofflauf, "ziele_von", lambda _c: [kessel])
    monkeypatch.setattr(heizkostenlauf, "_lager", lambda *_: lager)
    monkeypatch.setattr(heizkostenlauf, "_preise", lambda *_: (None, 90))
    archiv.zaehler_setzen(KESSEL, "2026-01-04", 100.0)

    def takt(stand):
        archiv.zaehler_setzen(KESSEL, TAG, stand)
        zeit = datetime(2026, 1, 5, 12, tzinfo=UTC)
        heizkostenlauf.messen(OHNE_WERTE, archiv, 30, None, zeit)
        return archiv.kosten[KESSEL][TAG]["ct"]

    takt(100.0)
    vorher = takt(102.0)
    assert vorher > 0
    lager["fuellmenge"] = 64.0
    assert takt(102.0) == vorher
    assert takt(103.0) == pytest.approx(vorher + 64 / 488 * 9000, abs=1)
