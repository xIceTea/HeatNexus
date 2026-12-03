"""Takt des lokalen Stromtarifs: Bedingungen, Tarifdienst des Bediengeräts, Selbstprüfung, Neutralstellen."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
import logging
from zoneinfo import ZoneInfo

import pytest

from .conftest import load_standalone

ZONE = ZoneInfo("Europe/Vienna")
PRAEFIX = "/1/60/0"
TAG = date(2026, 12, 1)
# Mittag Ortszeit; die Preise steigen mit der Stunde, Stunde 12 liegt im mittleren Drittel.
JETZT = datetime(2026, 12, 1, 12, 30, tzinfo=ZONE).astimezone(UTC)
PREISE = [5.0 + i for i in range(24)]


@pytest.fixture(scope="module")
def lauf():
    """Das Modul kommt ohne Home Assistant aus."""
    return load_standalone("stromtarif_lauf")


def oid(gnmn: str) -> str:
    return f"{PRAEFIX}/{gnmn}/0"


class Anlage:
    """Nachbildung der Wärmepumpe mit Energy Pilot und des Bediengeräts, wie der Client sie sieht."""

    basis = "http://192.0.2.10"

    def __init__(self) -> None:
        """Energy Pilot aktiv auf variablen Tarifen, Tarifdienst ohne Tarif."""
        self.devices = [
            {"oid": oid("59/99"), "fct_type": 27},
            {"oid": "/1/15/0/1/1/0", "fct_type": 1},
        ]
        self.werte = {
            oid("60/5"): "1",
            oid("59/99"): "2",
            oid("59/102"): "0",
            oid("59/103"): "1",
            oid("59/104"): "0",
        }
        self.meta = {
            g: {"writeProt": False, "step": "0.1", "minValue": "-50", "maxValue": "100"}
            for g in ("59/102", "59/104")
        } | {"59/103": {"writeProt": False, "step": "1", "minValue": "0", "maxValue": "2"}}
        self.tarifliste: tuple[object, int] = ({"data": []}, 200)
        self.geschrieben: list[tuple[str, str]] = []
        self.gelesen_meta: list[str] = []
        self.ablehnen: set[str] = set()
        self.verfaelschen: dict[str, str] = {}

    async def _get(self, url: str, semaphore=None):
        if url.endswith("/ElectricityTariff/list"):
            return self.tarifliste
        gnmn = "/".join(url.rstrip("/").split("/")[-3:-1])
        self.gelesen_meta.append(gnmn)
        if gnmn not in self.meta:
            return None, 404
        return {"OID": url, "value": self.werte.get(oid(gnmn)), **self.meta[gnmn]}, 200

    async def nachlesen(self, adresse: str):
        return self.werte.get(adresse)

    async def update(self, adresse: str, wert):
        gnmn = "/".join(adresse.strip("/").split("/")[3:5])
        if gnmn in self.ablehnen:
            raise RuntimeError("HTTP 400")
        self.geschrieben.append((gnmn, str(wert)))
        self.werte[adresse] = self.verfaelschen.get(gnmn, str(wert))


def quelle(lauf, preise=PREISE, tag=TAG, zustand="0.17", einheit="€/kWh"):
    anfang = datetime(tag.year, tag.month, tag.day, tzinfo=ZONE).astimezone(UTC)
    daten = [
        {
            "start_time": (anfang + timedelta(hours=i)).astimezone(ZONE).isoformat(),
            "end_time": (anfang + timedelta(hours=i + 1)).astimezone(ZONE).isoformat(),
            "price_per_kwh": p / 100,
        }
        for i, p in enumerate(preise)
    ]
    return lauf.Quelle(zustand, einheit, daten)


def neu(lauf, anlage=None, tage=None):
    anlage = anlage or Anlage()
    return anlage, lauf.Lieferung(anlage, ZONE, tage)


async def test_liefert_marktpreis_kategorie_und_tagesminimum(lauf):
    anlage, lieferung = neu(lauf)
    grund = await lieferung.takt(quelle(lauf), JETZT, 0)
    assert grund == lauf.LIEFERT
    assert anlage.geschrieben == [("59/102", "17"), ("59/103", "1"), ("59/104", "5")]
    assert lieferung.geprueft and lieferung.geliefert_um is not None
    assert lieferung.pruefung["ergebnis"] == "bestanden"


async def test_die_metadaten_werden_nur_vor_dem_ersten_schreiben_gelesen(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT, 0)
    await lieferung.takt(quelle(lauf), JETZT + timedelta(hours=8), 60)
    assert anlage.gelesen_meta == ["59/102", "59/103", "59/104"]
    assert anlage.geschrieben[-3:] == [("59/102", "25"), ("59/103", "2"), ("59/104", "5")]


@pytest.mark.parametrize(
    ("liste", "grund"),
    [
        (({"data": [{"price_category": 0}]}, 200), "bediengeraet_versorgt"),
        ((None, 404), "bediengeraet_ohne_tarifdienst"),
        ((None, 401), "tarifliste_nicht_lesbar"),
        ((None, 503), "tarifliste_nicht_lesbar"),
        (({"daten": []}, 200), "tarifliste_nicht_lesbar"),
    ],
)
async def test_ohne_leere_tarifliste_des_bediengeraets_wird_nicht_geschrieben(lauf, liste, grund):
    anlage, lieferung = neu(lauf)
    anlage.tarifliste = liste
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == grund
    assert anlage.geschrieben == []


@pytest.mark.parametrize(("pilot", "betrieb"), [("0", "2"), ("1", "0"), ("1", "1")])
async def test_ohne_energy_pilot_auf_variablen_tarifen_wird_nicht_geliefert(lauf, pilot, betrieb):
    anlage, lieferung = neu(lauf)
    anlage.werte[oid("60/5")], anlage.werte[oid("59/99")] = pilot, betrieb
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_BEDINGUNG
    # Seit dem Start unbekannt, ob die Werte von hier stammen: `59/103` steht schon auf 1.
    assert anlage.geschrieben == []


async def test_betriebswahl_3_liefert_ebenfalls(lauf):
    anlage, lieferung = neu(lauf)
    anlage.werte[oid("59/99")] = "3"
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.LIEFERT


async def test_wechsel_der_betriebswahl_stellt_einmal_neutral(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    anlage.werte[oid("59/99")] = "0"
    await lieferung.takt(quelle(lauf), JETZT, 60)
    await lieferung.takt(quelle(lauf), JETZT, 120)
    assert anlage.geschrieben == [("59/103", "1")]


async def test_energy_pilot_aus_stellt_neutral(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    anlage.werte[oid("60/5")] = "0"
    await lieferung.takt(quelle(lauf), JETZT, 60)
    assert anlage.geschrieben == [("59/103", "1")]


async def test_nach_dem_start_wird_neutral_gestellt_wenn_die_kategorie_abweicht(lauf):
    anlage, lieferung = neu(lauf)
    anlage.werte[oid("59/103")] = "0"
    anlage.werte[oid("59/99")] = "0"
    await lieferung.takt(quelle(lauf), JETZT, 0)
    await lieferung.takt(quelle(lauf), JETZT, 60)
    assert anlage.geschrieben == [("59/103", "1")]


@pytest.mark.parametrize("zustand", ["unavailable", "unknown", None])
async def test_quelle_ohne_zustand_gilt_im_anlauf_nicht_als_ausfall(lauf, zustand):
    anlage, lieferung = neu(lauf)
    anlage.werte[oid("59/103")] = "2"
    grund = await lieferung.takt(lauf.Quelle(zustand, None, None), JETZT, 30)
    assert grund == lauf.GRUND_ANLAUF
    assert anlage.geschrieben == []
    grund = await lieferung.takt(lauf.Quelle(zustand, None, None), JETZT, lauf.ANLAUF_S + 1)
    assert grund == lauf.GRUND_QUELLE
    assert anlage.geschrieben == [("59/103", "1")]


async def test_ausfall_der_quelle_nach_lieferung_stellt_einmal_neutral(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    for sekunden in (60, 120):
        assert (
            await lieferung.takt(lauf.Quelle("unavailable", None, None), JETZT, sekunden)
            == lauf.GRUND_QUELLE
        )
    assert anlage.geschrieben == [("59/103", "1")]
    assert lieferung.geliefert_um is None


async def test_unvollstaendiger_tag_und_fehlende_stunde_gelten_als_ausfall(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    morgen = JETZT + timedelta(days=1)
    assert await lieferung.takt(quelle(lauf), morgen, 60) == lauf.GRUND_QUELLE
    assert anlage.geschrieben == [("59/103", "1")]


async def test_unbekannte_einheit_gilt_als_ausfall(lauf):
    _, lieferung = neu(lauf)
    assert (
        await lieferung.takt(quelle(lauf, einheit="kWh"), JETZT, lauf.ANLAUF_S + 1)
        == lauf.GRUND_QUELLE
    )


async def test_der_gemerkte_tag_gilt_wenn_vergangene_stunden_fehlen(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    assert lieferung.tage_geaendert and "2026-12-01" in lieferung.tage
    rest = quelle(lauf)
    gekuerzt = lauf.Quelle(rest.zustand, rest.einheit, rest.daten[10:])
    assert await lieferung.takt(gekuerzt, JETZT, 60) == lauf.LIEFERT
    assert anlage.geschrieben[-1] == ("59/104", "5")


async def test_der_gespeicherte_tag_traegt_ueber_einen_neustart(lauf):
    _, erste = neu(lauf)
    await erste.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage, zweite = neu(lauf, tage=erste.tage)
    rest = quelle(lauf)
    assert await zweite.takt(lauf.Quelle("0.2", "€/kWh", rest.daten[12:]), JETZT, 0) == lauf.LIEFERT
    assert anlage.geschrieben[-1] == ("59/104", "5")


async def test_alte_tage_werden_vergessen(lauf):
    _, lieferung = neu(lauf, tage={"2026-11-28": [["2026-11-27T23:00:00+00:00", 1.0]]})
    await lieferung.takt(quelle(lauf), JETZT, 0)
    assert "2026-11-28" not in lieferung.tage


async def test_negativer_preis_wird_an_der_untergrenze_gekappt(lauf):
    anlage, lieferung = neu(lauf)
    anlage.meta["59/102"]["minValue"] = "0"
    anlage.meta["59/104"]["minValue"] = None
    preise = [-3.0 + i for i in range(24)]
    await lieferung.takt(quelle(lauf, preise=preise), datetime(2026, 12, 1, 1, 30, tzinfo=ZONE), 0)
    assert anlage.geschrieben == [("59/102", "0"), ("59/103", "0"), ("59/104", "0")]


@pytest.mark.parametrize("fehlt", ["59/102", "59/103", "59/104"])
async def test_fehlende_adresse_stoppt_vor_dem_ersten_schreiben(lauf, fehlt):
    anlage, lieferung = neu(lauf)
    del anlage.meta[fehlt]
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_GESTOPPT
    assert lieferung.reparatur_offen and fehlt in lieferung.gestoppt
    assert [g for g, _ in anlage.geschrieben if g != "59/103"] == []


async def test_schreibschutz_stoppt_und_danach_wird_nichts_geschrieben(lauf):
    anlage, lieferung = neu(lauf)
    anlage.meta["59/103"]["writeProt"] = True
    anlage.werte[oid("59/103")] = "0"
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_GESTOPPT
    assert anlage.geschrieben == [("59/103", "1")]
    assert await lieferung.takt(quelle(lauf), JETZT, 60) == lauf.GRUND_GESTOPPT
    assert anlage.geschrieben == [("59/103", "1")]


async def test_abgelehnter_schreibzugriff_im_ersten_takt_stoppt(lauf):
    anlage, lieferung = neu(lauf)
    anlage.ablehnen = {"59/104"}
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_GESTOPPT
    assert anlage.geschrieben[-1] == ("59/103", "1")
    assert lieferung.pruefung["ergebnis"] == "59/104: abgelehnt"


@pytest.mark.parametrize(
    ("gnmn", "gespeichert"), [("59/102", "15.8"), ("59/103", "0"), ("59/104", "abc")]
)
async def test_abweichender_gespeicherter_wert_stoppt_und_stellt_neutral(lauf, gnmn, gespeichert):
    anlage, lieferung = neu(lauf)
    anlage.verfaelschen[gnmn] = gespeichert
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_GESTOPPT
    assert anlage.geschrieben[-1] == ("59/103", "1")
    zahl = len(anlage.geschrieben)
    await lieferung.takt(quelle(lauf), JETZT, 60)
    assert len(anlage.geschrieben) == zahl


async def test_abweichung_innerhalb_der_aufloesung_besteht(lauf):
    anlage, lieferung = neu(lauf)
    anlage.meta["59/102"]["step"] = "1"
    anlage.verfaelschen["59/102"] = "17.0"
    preise = [p + 0.4 for p in PREISE]
    assert await lieferung.takt(quelle(lauf, preise=preise), JETZT, 0) == lauf.LIEFERT


async def test_ohne_step_gilt_ein_cent_als_toleranz(lauf):
    anlage, lieferung = neu(lauf)
    anlage.meta["59/102"]["step"] = None
    anlage.verfaelschen["59/102"] = "18.2"
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_GESTOPPT


async def test_beenden_stellt_nach_lieferung_genau_einmal_neutral(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    await lieferung.beenden()
    await lieferung.beenden()
    assert anlage.geschrieben == [("59/103", "1")]


async def test_beenden_ohne_lieferung_schreibt_nichts(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.beenden()
    assert anlage.geschrieben == []


async def test_beenden_versucht_es_nur_einmal(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT, 0)
    anlage.ablehnen = {"59/103"}
    await lieferung.beenden()
    assert lieferung.zuletzt_geliefert is False


async def test_fehlgeschlagenes_neutralstellen_wird_im_naechsten_takt_wiederholt(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    anlage.werte[oid("59/99")] = "0"
    anlage.ablehnen = {"59/103"}
    await lieferung.takt(quelle(lauf), JETZT, 60)
    anlage.ablehnen = set()
    await lieferung.takt(quelle(lauf), JETZT, 120)
    await lieferung.takt(quelle(lauf), JETZT, 180)
    assert anlage.geschrieben == [("59/103", "1")]


async def test_ein_takt_startet_nicht_solange_der_vorige_laeuft(lauf):
    anlage, lieferung = neu(lauf)
    sperre = asyncio.Event()
    original = anlage.nachlesen

    async def langsam(adresse):
        await sperre.wait()
        return await original(adresse)

    anlage.nachlesen = langsam
    erster = asyncio.create_task(lieferung.takt(quelle(lauf), JETZT, 0))
    await asyncio.sleep(0)
    assert await lieferung.takt(quelle(lauf), JETZT, 1) == lauf.GRUND_LAEUFT
    sperre.set()
    assert await erster == lauf.LIEFERT


async def test_schreibfehler_wird_einmal_je_aenderung_protokolliert(lauf, caplog):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT, 0)
    anlage.ablehnen = {"59/102"}
    with caplog.at_level(logging.WARNING):
        for sekunden in (60, 120, 180):
            assert await lieferung.takt(quelle(lauf), JETZT, sekunden) == lauf.GRUND_SCHREIBEN
    assert sum("schreibfehler" in r.getMessage() for r in caplog.records) == 1


async def test_ohne_waermepumpe_wird_nichts_gelesen(lauf):
    anlage = Anlage()
    anlage.devices = [{"oid": "/1/15/0/1/1/0", "fct_type": 1}]
    _, lieferung = neu(lauf, anlage)
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_KEINE_WAERMEPUMPE
    assert anlage.geschrieben == [] and anlage.gelesen_meta == []


def test_der_praefix_kommt_aus_der_funktion_der_waermepumpe(lauf):
    assert lauf.praefix_der_waermepumpe([{"oid": "/1/60/0/59/99/0", "fct_type": 27}]) == "/1/60/0"
    assert lauf.praefix_der_waermepumpe([{"oid": "/1/15/0/1/1/0", "fct_type": 1}]) is None


async def test_diagnose_nennt_tage_mit_kategorie_und_pruefung(lauf):
    _, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT, 0)
    diagnose = lieferung.diagnose()
    assert diagnose["tage"]["2026-12-01"][0][2] == 0
    assert diagnose["pruefung"]["ergebnis"] == "bestanden"
    assert diagnose["letzter_takt"]["grund"] == lauf.LIEFERT
