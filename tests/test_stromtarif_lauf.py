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
# Stunde 1 Ortszeit ist die günstigste: Kategorie 0.
FRUEH = datetime(2026, 12, 1, 1, 30, tzinfo=ZONE).astimezone(UTC)


@pytest.fixture(scope="module")
def lauf():
    """Das Modul kommt ohne Home Assistant aus."""
    return load_standalone("stromtarif_lauf")


@pytest.fixture(autouse=True)
def ohne_pause(lauf, monkeypatch):
    """Das Zurücklesen wartet zwischen den Versuchen nicht."""
    monkeypatch.setattr(lauf, "RUECKLESEN_PAUSE_S", 0, raising=False)


def oid(gnmn: str) -> str:
    return f"{PRAEFIX}/{gnmn}/0"


def _gnmn(adresse: str) -> str:
    return "/".join(adresse.strip("/").split("/")[3:5])


class Schreibfehler(Exception):
    """Wie `WindhagerWriteError`: Der Grund steht im Übersetzungsschlüssel."""

    def __init__(self, schluessel: str) -> None:
        """Schlüssel wie in `translations/` unter `exceptions`."""
        super().__init__(schluessel)
        self.translation_key = schluessel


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
        self.abgelehnt = 0
        # PUT ohne Antwort der Anlage; Metadaten mit Ausnahme oder Status statt Antwort.
        self.stoeren: set[str] = set()
        self.meta_stoerung: dict[str, object] = {}
        # So viele Lesevorgänge nach einem PUT liefern noch den alten Wert.
        self.verzoegern: dict[str, int] = {}
        self.vorher: dict[str, str | None] = {}
        self.nicht_lesbar: set[str] = set()
        self.verfaelschen: dict[str, str] = {}

    async def _get(self, url: str, semaphore=None, frist=None):
        if url.endswith("/ElectricityTariff/list"):
            return self.tarifliste
        gnmn = "/".join(url.rstrip("/").split("/")[-3:-1])
        if (stoerung := self.meta_stoerung.get(gnmn)) is not None:
            if isinstance(stoerung, Exception):
                raise stoerung
            return None, stoerung
        if gnmn == "59/99":
            # Bei Energy Pilot aus kennt das Modul die Betriebswahl nicht: 404.
            wert = self.werte.get(oid(gnmn))
            return ({"value": wert}, 200) if wert is not None else (None, 404)
        self.gelesen_meta.append(gnmn)
        if gnmn not in self.meta:
            return None, 404
        return {"OID": url, "value": self.werte.get(oid(gnmn)), **self.meta[gnmn]}, 200

    async def nachlesen(self, adresse: str):
        gnmn = _gnmn(adresse)
        if gnmn in self.nicht_lesbar:
            return None
        if self.verzoegern.get(gnmn):
            self.verzoegern[gnmn] -= 1
            return self.vorher.get(adresse)
        return self.werte.get(adresse)

    async def update(self, adresse: str, wert):
        gnmn = _gnmn(adresse)
        if gnmn in self.ablehnen:
            self.abgelehnt += 1
            raise Schreibfehler("wert_abgelehnt")
        if gnmn in self.stoeren:
            raise Schreibfehler("schreiben_nicht_erreichbar")
        self.geschrieben.append((gnmn, str(wert)))
        self.vorher[adresse] = self.werte.get(adresse)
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


def neu(lauf, anlage=None, tage=None, kategorien=None):
    """`kategorien` ist die gespeicherte, von HeatNexus zuletzt geschriebene Preiskategorie."""
    anlage = anlage or Anlage()
    return anlage, lauf.Lieferung(anlage, ZONE, tage, kategorien)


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
    anlage, lieferung = neu(lauf, kategorien=[0])
    anlage.werte[oid("59/103")] = "0"
    anlage.werte[oid("59/99")] = "0"
    await lieferung.takt(quelle(lauf), JETZT, 0)
    await lieferung.takt(quelle(lauf), JETZT, 60)
    assert anlage.geschrieben == [("59/103", "1")]


@pytest.mark.parametrize("zustand", ["unavailable", "unknown", None])
async def test_quelle_ohne_zustand_gilt_im_anlauf_nicht_als_ausfall(lauf, zustand):
    anlage, lieferung = neu(lauf, kategorien=[2])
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
    assert "2026-12-01" in lieferung.tage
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


@pytest.mark.parametrize(("grenze", "erwartet"), [("100", "100"), ("0", "150"), (None, "150")])
async def test_hoher_preis_wird_an_der_obergrenze_gekappt(lauf, grenze, erwartet):
    anlage, lieferung = neu(lauf)
    anlage.meta["59/102"] |= {"minValue": "0", "maxValue": grenze}
    await lieferung.takt(quelle(lauf, preise=[150.0] * 24), JETZT, 0)
    assert dict(anlage.geschrieben)["59/102"] == erwartet


@pytest.mark.parametrize("fehlt", ["59/102", "59/103", "59/104"])
async def test_fehlende_adresse_stoppt_vor_dem_ersten_schreiben(lauf, fehlt):
    anlage, lieferung = neu(lauf)
    del anlage.meta[fehlt]
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_GESTOPPT
    assert lieferung.reparatur_offen and fehlt in lieferung.gestoppt
    assert [g for g, _ in anlage.geschrieben if g != "59/103"] == []


async def test_schreibschutz_stoppt_und_danach_wird_nichts_geschrieben(lauf):
    anlage, lieferung = neu(lauf, kategorien=[0])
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
    ("gnmn", "gespeichert", "neutral"),
    # Eine Kategorie, die HeatNexus nicht geschrieben hat, bleibt stehen.
    [("59/102", "15.8", True), ("59/103", "2", False), ("59/104", "7", True)],
)
async def test_abweichender_gespeicherter_wert_stoppt_und_stellt_neutral(
    lauf, gnmn, gespeichert, neutral
):
    anlage, lieferung = neu(lauf)
    anlage.verfaelschen[gnmn] = gespeichert
    assert await lieferung.takt(quelle(lauf), FRUEH, 0) == lauf.GRUND_GESTOPPT
    assert (anlage.geschrieben[-1] == ("59/103", "1")) is neutral
    zahl = len(anlage.geschrieben)
    await lieferung.takt(quelle(lauf), FRUEH, 60)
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
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.ablehnen = {"59/103"}
    await lieferung.beenden()
    assert anlage.abgelehnt == 1 and lieferung.ausstehend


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


async def test_beenden_im_anlauf_stellt_eine_abweichende_kategorie_neutral(lauf):
    anlage, lieferung = neu(lauf, kategorien=[0])
    anlage.werte[oid("59/103")] = "0"
    grund = await lieferung.takt(lauf.Quelle("unavailable", None, None), JETZT, 30)
    assert grund == lauf.GRUND_ANLAUF
    await lieferung.beenden()
    await lieferung.beenden()
    assert anlage.geschrieben == [("59/103", "1")]


async def test_beenden_im_anlauf_laesst_eine_neutrale_kategorie_stehen(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(lauf.Quelle("unavailable", None, None), JETZT, 30)
    await lieferung.beenden()
    assert anlage.geschrieben == []


async def test_beenden_ohne_tarifdienst_des_bediengeraets_schreibt_nichts(lauf):
    anlage, lieferung = neu(lauf)
    anlage.tarifliste = (None, 404)
    anlage.werte[oid("59/103")] = "0"
    await lieferung.takt(quelle(lauf), JETZT, 0)
    await lieferung.beenden()
    assert anlage.geschrieben == []


async def test_beenden_wartet_auf_den_laufenden_takt(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    sperre = asyncio.Event()
    original = anlage.update

    async def langsam(adresse, wert):
        await sperre.wait()
        await original(adresse, wert)

    anlage.update = langsam
    takt = asyncio.create_task(lieferung.takt(quelle(lauf), FRUEH, 0))
    for _ in range(20):
        await asyncio.sleep(0)
    ende = asyncio.create_task(lieferung.beenden())
    await asyncio.sleep(0)
    sperre.set()
    await asyncio.gather(takt, ende)
    assert anlage.werte[oid("59/103")] == "1"
    assert anlage.geschrieben[-1] == ("59/103", "1")


async def test_nach_dem_beenden_schreibt_kein_takt_mehr(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.beenden()
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_BEENDET
    assert anlage.geschrieben == []


async def test_spaet_uebernommener_wert_besteht_beim_naechsten_zuruecklesen(lauf):
    anlage, lieferung = neu(lauf)
    anlage.verzoegern = {"59/104": 1, "59/102": 2}
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.LIEFERT
    assert lieferung.pruefung["ergebnis"] == "bestanden"


async def test_bleibt_der_alte_wert_stehen_stoppt_die_pruefung(lauf):
    anlage, lieferung = neu(lauf)
    anlage.verzoegern = {"59/104": 99}
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_GESTOPPT
    assert lieferung.gestoppt.startswith("59/104")


@pytest.mark.parametrize("stoerung", [TimeoutError("zeit"), 503, 401])
async def test_voruebergehender_fehler_der_metadaten_stoppt_nicht(lauf, stoerung):
    anlage, lieferung = neu(lauf)
    anlage.meta_stoerung["59/103"] = stoerung
    grund = await lieferung.takt(quelle(lauf), JETZT, 0)
    assert grund == lauf.GRUND_PRUEFUNG_WIEDERHOLT
    assert lieferung.gestoppt is None and not lieferung.reparatur_offen
    assert anlage.geschrieben == []
    anlage.meta_stoerung.clear()
    assert await lieferung.takt(quelle(lauf), JETZT, 60) == lauf.LIEFERT


async def test_anhaltender_fehler_der_metadaten_stoppt_nach_den_versuchen(lauf):
    anlage, lieferung = neu(lauf)
    anlage.meta_stoerung["59/102"] = 503
    for versuch in range(lauf.PRUEFVERSUCHE - 1):
        grund = await lieferung.takt(quelle(lauf), JETZT, 60 * versuch)
        assert grund == lauf.GRUND_PRUEFUNG_WIEDERHOLT
    assert await lieferung.takt(quelle(lauf), JETZT, 600) == lauf.GRUND_GESTOPPT
    assert lieferung.reparatur_offen and lieferung.gestoppt.startswith("59/102")


async def test_unerreichbarer_schreibzugriff_im_ersten_takt_stoppt_nicht(lauf):
    anlage, lieferung = neu(lauf)
    anlage.stoeren = {"59/104"}
    grund = await lieferung.takt(quelle(lauf), JETZT, 0)
    assert grund == lauf.GRUND_PRUEFUNG_WIEDERHOLT
    assert lieferung.gestoppt is None and not lieferung.geprueft
    anlage.stoeren = set()
    assert await lieferung.takt(quelle(lauf), JETZT, 60) == lauf.LIEFERT
    assert lieferung.geprueft


async def test_nicht_lesbarer_wert_beim_zuruecklesen_stoppt_nicht(lauf):
    anlage, lieferung = neu(lauf)
    anlage.nicht_lesbar = {"59/102"}
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_PRUEFUNG_WIEDERHOLT
    assert lieferung.gestoppt is None
    anlage.nicht_lesbar = set()
    assert await lieferung.takt(quelle(lauf), JETZT, 60) == lauf.LIEFERT


async def test_stopp_vor_den_metadaten_der_kategorie_stellt_neutral(lauf):
    anlage, lieferung = neu(lauf, kategorien=[0])
    anlage.werte[oid("59/103")] = "0"
    del anlage.meta["59/102"]
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_GESTOPPT
    assert anlage.geschrieben == [("59/103", "1")]


async def test_gescheitertes_neutralstellen_nach_dem_stopp_wird_wiederholt(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.geschrieben.clear()
    lieferung.geprueft = False
    anlage.meta["59/102"]["writeProt"] = True
    anlage.ablehnen = {"59/103"}
    assert await lieferung.takt(quelle(lauf), FRUEH, 60) == lauf.GRUND_GESTOPPT
    anlage.ablehnen = set()
    for sekunden in (120, 180):
        assert await lieferung.takt(quelle(lauf), FRUEH, sekunden) == lauf.GRUND_GESTOPPT
    assert anlage.geschrieben == [("59/103", "1")]


async def test_platzhalter_statt_zahl_gilt_als_nicht_lesbar(lauf):
    anlage, lieferung = neu(lauf)
    anlage.verfaelschen["59/103"] = "---"
    assert await lieferung.takt(quelle(lauf), JETZT, 0) == lauf.GRUND_PRUEFUNG_WIEDERHOLT
    assert lieferung.gestoppt is None and "nicht_lesbar" in lieferung.pruefung["ergebnis"]


async def test_haengender_takt_wird_beim_beenden_abgebrochen(lauf, monkeypatch):
    monkeypatch.setattr(lauf, "BEENDEN_WARTEN_S", 0.05)
    anlage, lieferung = neu(lauf, kategorien=[0])
    anlage.werte[oid("59/103")] = "0"
    sperre = asyncio.Event()
    original = anlage.update

    async def haengt(adresse, wert):
        if _gnmn(adresse) == "59/102":
            await sperre.wait()
        await original(adresse, wert)

    anlage.update = haengt
    takt = asyncio.create_task(lieferung.takt(quelle(lauf), FRUEH, 0))
    for _ in range(20):
        await asyncio.sleep(0)
    await lieferung.beenden()
    assert takt.done()
    sperre.set()
    for _ in range(20):
        await asyncio.sleep(0)
    assert anlage.geschrieben == [("59/103", "1")]
    assert not lieferung.ausstehend


async def test_ein_takt_der_nach_dem_beenden_endet_liefert_nicht(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.geschrieben.clear()
    original = anlage.update
    ende: list[asyncio.Task] = []

    async def beenden_beim_letzten(adresse, wert):
        await original(adresse, wert)
        if _gnmn(adresse) == "59/104" and not ende:
            ende.append(asyncio.create_task(lieferung.beenden()))
            await asyncio.sleep(0)

    anlage.update = beenden_beim_letzten
    assert await lieferung.takt(quelle(lauf), FRUEH, 60) == lauf.GRUND_BEENDET
    await ende[0]
    assert lieferung.geliefert_um is None
    assert anlage.geschrieben[-1] == ("59/103", "1")


async def test_unbekannte_betriebswahl_heisst_energy_pilot_aus(lauf, caplog):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.geschrieben.clear()
    del anlage.werte[oid("59/99")]
    with caplog.at_level(logging.WARNING):
        for sekunden in (60, 120):
            assert await lieferung.takt(quelle(lauf), FRUEH, sekunden) == lauf.GRUND_BEDINGUNG
    assert anlage.geschrieben == [("59/103", "1")]
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert not lieferung.reparatur_offen


async def test_andere_lesefehler_der_betriebswahl_bleiben_voruebergehend(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.geschrieben.clear()
    anlage.meta_stoerung["59/99"] = 503
    assert await lieferung.takt(quelle(lauf), FRUEH, 60) == lauf.GRUND_LESEN
    assert anlage.geschrieben == []


async def test_waehrend_der_umstellung_des_energy_pilot_ruht_der_takt(lauf):
    """Auch das Neutralstellen wartet, bis `50/59` wieder im Grundzustand steht."""
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    anlage.energy_pilot_umstellung = True
    assert await lieferung.takt(quelle(lauf), JETZT, 60) == lauf.GRUND_UMSTELLUNG
    anlage.werte[oid("60/5")] = "0"
    assert await lieferung.takt(quelle(lauf), JETZT, 120) == lauf.GRUND_UMSTELLUNG
    assert anlage.geschrieben == []
    anlage.energy_pilot_umstellung = False
    await lieferung.takt(quelle(lauf), JETZT, 180)
    assert anlage.geschrieben == [("59/103", "1")]


async def test_vor_dem_ausschalten_steht_die_kategorie_genau_einmal_neutral(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    begonnen: list[bool] = []
    await lieferung.vor_der_umstellung(True, lambda: begonnen.append(True))
    assert begonnen == [True]
    anlage.werte[oid("60/5")] = "0"
    await lieferung.takt(quelle(lauf), JETZT, 60)
    assert anlage.geschrieben == [("59/103", "1")]
    assert lieferung.beendet is False


async def test_vor_dem_ausschalten_ohne_lieferung_schreibt_nichts(lauf):
    anlage, lieferung = neu(lauf)
    anlage.tarifliste = ({"data": [{"tarif": 1}]}, 200)
    await lieferung.takt(quelle(lauf), JETZT, 0)
    await lieferung.vor_der_umstellung(True, lambda: None)
    assert anlage.geschrieben == []


async def test_vor_dem_einschalten_wird_nichts_geschrieben(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    await lieferung.vor_der_umstellung(False, lambda: None)
    assert anlage.geschrieben == []


async def test_die_umstellung_beginnt_erst_nach_dem_laufenden_takt(lauf):
    """Kein PUT des Takts darf in die Umstellung fallen."""
    anlage, lieferung = neu(lauf)
    sperre = asyncio.Event()
    original = anlage.update
    folge: list[str] = []

    async def langsam(adresse, wert):
        await sperre.wait()
        folge.append(_gnmn(adresse))
        await original(adresse, wert)

    anlage.update = langsam
    takt = asyncio.create_task(lieferung.takt(quelle(lauf), JETZT, 0))
    for _ in range(20):
        await asyncio.sleep(0)
    umstellung = asyncio.create_task(
        lieferung.vor_der_umstellung(False, lambda: folge.append("beginn"))
    )
    await asyncio.sleep(0)
    sperre.set()
    await asyncio.gather(takt, umstellung)
    assert folge[-1] == "beginn"
    assert folge[:3] == ["59/102", "59/103", "59/104"]


async def test_ein_haengender_takt_wird_vor_der_umstellung_abgebrochen(lauf, monkeypatch):
    monkeypatch.setattr(lauf, "BEENDEN_WARTEN_S", 0.05)
    anlage, lieferung = neu(lauf)
    sperre = asyncio.Event()
    original = anlage.update

    async def haengt(adresse, wert):
        if _gnmn(adresse) == "59/102":
            await sperre.wait()
        await original(adresse, wert)

    anlage.update = haengt
    takt = asyncio.create_task(lieferung.takt(quelle(lauf), FRUEH, 0))
    for _ in range(20):
        await asyncio.sleep(0)
    begonnen: list[bool] = []
    await lieferung.vor_der_umstellung(False, lambda: begonnen.append(True))
    assert takt.done()
    assert begonnen == [True]
    assert not lieferung._sperre.locked()


async def test_gescheitertes_neutralstellen_vor_der_umstellung_steht_als_warnung(lauf, caplog):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.ablehnen = {"59/103"}
    caplog.set_level(logging.WARNING)
    await lieferung.vor_der_umstellung(True, lambda: None)
    assert any("nicht neutral" in r.getMessage() for r in caplog.records)


async def test_das_ende_der_umstellung_holt_das_neutralstellen_nach(lauf):
    """Auch wenn der Tarif inzwischen abgeschaltet ist; danach steht die Kategorie neutral."""
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    anlage.energy_pilot_umstellung = True
    await lieferung.beenden()
    anlage.energy_pilot_umstellung = False
    await lieferung.nach_der_umstellung()
    await lieferung.nach_der_umstellung()
    assert anlage.geschrieben == [("59/103", "1")]


async def test_beenden_waehrend_der_umstellung_schreibt_nicht(lauf):
    """Steht `50/59` auf Einstellen, nimmt die Wärmepumpe `59/103` nicht an."""
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.geschrieben.clear()
    anlage.energy_pilot_umstellung = True
    await lieferung.beenden()
    assert anlage.geschrieben == []


async def test_ein_offenes_neutralstellen_bleibt_vermerkt_bis_es_gelingt(lauf):
    """Sonst stünde `59/103` Preiskategorie nach dem Abschalten dauerhaft auf günstig oder teuer."""
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT - timedelta(hours=10), 0)
    anlage.energy_pilot_umstellung = True
    await lieferung.beenden()
    assert lieferung.ausstehend
    anlage.energy_pilot_umstellung = False
    await lieferung.nach_der_umstellung()
    assert not lieferung.ausstehend


def nachholen(lauf, anlage, kategorien=(0,)):
    """Lieferung ausgeschaltet; offen ist nur noch das Neutralstellen aus dem Speicher."""
    return lauf.Lieferung(anlage, ZONE, None, list(kategorien), nur_neutral=True)


@pytest.mark.parametrize(
    ("aufbau", "geschrieben", "offen"),
    [
        ({}, [("59/103", "1")], False),
        ({"kategorie": "1"}, [], False),
        ({"kategorie": "2"}, [], False),
        ({"liste": ({"data": [1]}, 200)}, [], False),
        ({"liste": (None, 404)}, [], True),
        ({"liste": (None, 500)}, [], True),
        ({"nicht_lesbar": {"59/103"}}, [], True),
    ],
)
async def test_nachholen_schreibt_nur_ueber_den_eigenen_wert(lauf, aufbau, geschrieben, offen):
    anlage = Anlage()
    anlage.werte[oid("59/103")] = aufbau.get("kategorie", "0")
    anlage.tarifliste = aufbau.get("liste", ({"data": []}, 200))
    anlage.nicht_lesbar = aufbau.get("nicht_lesbar", set())
    lieferung = nachholen(lauf, anlage)
    await lieferung.takt(None, JETZT, 0)
    assert anlage.geschrieben == geschrieben
    assert lieferung.ausstehend is offen


@pytest.mark.parametrize(
    ("weg", "vermerk"),
    [
        ("abgelehnt", False),
        ("ohne_antwort", True),
        ("nicht_lesbar", True),
        ("liste_404", False),
        ("liste_503", True),
        ("ohne_waermepumpe", True),
    ],
)
async def test_nachholen_endet_nach_wenigen_fehlschlaegen(lauf, weg, vermerk):
    """Eine klare Absage löscht den Vermerk; ohne Auskunft bleibt er für den nächsten Start."""
    anlage = Anlage()
    anlage.werte[oid("59/103")] = "0"
    if weg == "abgelehnt":
        anlage.ablehnen = {"59/103"}
    elif weg == "ohne_antwort":
        anlage.stoeren = {"59/103"}
    elif weg == "nicht_lesbar":
        anlage.nicht_lesbar = {"59/103"}
    elif weg == "ohne_waermepumpe":
        anlage.devices = []
    else:
        anlage.tarifliste = (None, int(weg.removeprefix("liste_")))
    lieferung = nachholen(lauf, anlage)
    for _ in range(lauf.PRUEFVERSUCHE):
        assert lieferung.ausstehend and not lieferung.aufgegeben
        await lieferung.takt(None, JETZT, 0)
    assert lieferung.aufgegeben
    assert lieferung.ausstehend is vermerk
    assert anlage.geschrieben == []


def _unlesbar(anlage, was: str) -> None:
    if was == "tarifliste":
        anlage.tarifliste = (None, 503)
    else:
        anlage.nicht_lesbar = {"60/5"}


@pytest.mark.parametrize("was", ["tarifliste", "energy_pilot"])
async def test_ohne_lesbare_bedingungen_bleibt_die_kategorie_hoechstens_eine_stunde(lauf, was):
    """Die Kategorie gilt für ihre Stunde; danach steht sie neutral, bis wieder geliefert wird."""
    anlage, lieferung = neu(lauf)
    abends = JETZT + timedelta(hours=8)
    await lieferung.takt(quelle(lauf), abends, 60)
    assert anlage.werte[oid("59/103")] == "2"
    _unlesbar(anlage, was)
    anlage.geschrieben.clear()
    for minuten in (1, 30, 60):
        await lieferung.takt(quelle(lauf), abends + timedelta(minutes=minuten), 60)
    assert anlage.geschrieben == []
    for minuten in (61, 62):
        await lieferung.takt(quelle(lauf), abends + timedelta(minutes=minuten), 60)
    assert anlage.geschrieben == [("59/103", "1")]
    anlage.tarifliste, anlage.nicht_lesbar = ({"data": []}, 200), set()
    assert await lieferung.takt(quelle(lauf), abends, 60) == lauf.LIEFERT
    assert anlage.werte[oid("59/103")] == "2"


async def test_eine_stumme_steuerung_verbraucht_keine_versuche_zum_neutralstellen(lauf):
    anlage, lieferung = neu(lauf)
    abends = JETZT + timedelta(hours=8)
    await lieferung.takt(quelle(lauf), abends, 60)
    _unlesbar(anlage, "tarifliste")
    anlage.nicht_lesbar = {"59/103"}
    for minuten in range(1, 90):
        await lieferung.takt(quelle(lauf), abends + timedelta(minutes=minuten), 60)
    assert lieferung.ausstehend and not lieferung.aufgegeben


@pytest.mark.parametrize("gestoppt", [None, "metadaten"])
@pytest.mark.parametrize("fehler", ["stoeren", "ablehnen"])
async def test_nach_den_lesefehlern_beginnt_das_neutralstellen_neu(lauf, fehler, gestoppt):
    """Fünf Versuche ohne lesbare Bedingungen, danach wieder fünf wie ohne die Störung."""
    anlage, lieferung = neu(lauf, kategorien=[2])
    anlage.werte[oid("59/103")] = "2"
    lieferung.zustaendig, lieferung.gestoppt = True, gestoppt
    _unlesbar(anlage, "tarifliste")
    setattr(anlage, fehler, {"59/103"})
    versuche, schreiben = [], anlage.update

    async def gezaehlt(adresse, wert):
        versuche.append(wert)
        await schreiben(adresse, wert)

    anlage.update = gezaehlt
    for minuten in range(90):
        await lieferung.takt(None, JETZT + timedelta(minutes=minuten), 9999)
    assert versuche == ["1"] * lauf.PRUEFVERSUCHE
    assert lieferung.ausstehend and not lieferung.aufgegeben

    anlage.tarifliste = ({"data": []}, 200)
    setattr(anlage, fehler, set())
    await lieferung.takt(None, JETZT + timedelta(minutes=90), 9999)
    assert anlage.werte[oid("59/103")] == "1"


async def test_ohne_lesbare_liste_bleibt_der_tarif_des_bediengeraets_stehen(lauf):
    anlage, lieferung = neu(lauf, kategorien=[0])
    anlage.werte[oid("59/103")] = "0"
    _unlesbar(anlage, "tarifliste")
    for minuten in (0, 90):
        await lieferung.takt(quelle(lauf), JETZT + timedelta(minutes=minuten), 60)
    assert anlage.geschrieben == []


async def test_ohne_eigene_lieferung_entsteht_kein_vermerk(lauf):
    """Nicht lesbar und nie geliefert: Der Wert in der Anlage gehört nicht HeatNexus."""
    anlage, lieferung = neu(lauf)
    anlage.werte[oid("59/103")] = "0"
    anlage.nicht_lesbar = {"59/103"}
    await lieferung.takt(lauf.Quelle("unavailable", None, None), JETZT, 0)
    await lieferung.beenden()
    assert not lieferung.ausstehend and lieferung.kategorien == []
    anlage.nicht_lesbar = set()
    await lieferung.nach_der_umstellung()
    assert anlage.geschrieben == []


async def test_nie_geliefert_wird_auf_keinem_weg_geschrieben(lauf):
    for weg in ("quelle", "energy_pilot", "stopp", "umstellung", "beenden"):
        anlage, lieferung = neu(lauf)
        anlage.werte[oid("59/103")] = "0"
        stand = quelle(lauf)
        if weg == "energy_pilot":
            anlage.werte[oid("60/5")] = "0"
        elif weg == "stopp":
            anlage.meta["59/102"]["writeProt"] = True
        else:
            stand = lauf.Quelle("unavailable", None, None)
        for minute in range(3):
            await lieferung.takt(stand, JETZT, lauf.ANLAUF_S + 60 * minute + 1)
        if weg == "umstellung":
            await lieferung.vor_der_umstellung(True, lambda: None)
        await lieferung.beenden()
        assert anlage.geschrieben == [], weg


@pytest.mark.parametrize("weg", ["quelle", "umstellung", "beenden"])
async def test_ein_fremd_veraenderter_wert_bleibt_stehen(lauf, weg):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.geschrieben.clear()
    anlage.werte[oid("59/103")] = "2"
    if weg == "quelle":
        await lieferung.takt(lauf.Quelle("unavailable", None, None), FRUEH, 60)
    elif weg == "umstellung":
        await lieferung.vor_der_umstellung(True, lambda: None)
    else:
        await lieferung.beenden()
    assert anlage.geschrieben == []
    assert not lieferung.ausstehend


async def test_ein_spaet_uebernommener_wert_gilt_nicht_als_fremd(lauf):
    """Kurz nach dem Schreiben meldet die Anlage noch den alten Wert."""
    anlage, lieferung = neu(lauf)
    anlage.werte[oid("59/103")] = "2"
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.geschrieben.clear()
    anlage.verzoegern = {"59/103": 2}
    await lieferung.beenden()
    assert anlage.geschrieben == [("59/103", "1")]


@pytest.mark.parametrize("steht", ["0", "2"])
async def test_nach_einem_schreiben_ohne_antwort_gelten_beide_werte_als_eigene(lauf, steht):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.stoeren = {"59/103"}
    await lieferung.takt(quelle(lauf), JETZT + timedelta(hours=8), 60)
    assert lieferung.kategorien == [0, 2]
    anlage.stoeren = set()
    anlage.geschrieben.clear()
    anlage.werte[oid("59/103")] = steht
    await lieferung.beenden()
    assert anlage.geschrieben == [("59/103", "1")]


async def test_auch_das_erste_schreiben_ohne_antwort_wird_zurueckgestellt(lauf):
    anlage, lieferung = neu(lauf)
    anlage.stoeren = {"59/103"}
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    assert lieferung.kategorien == [0]
    anlage.stoeren = set()
    anlage.geschrieben.clear()
    anlage.werte[oid("59/103")] = "0"
    await lieferung.beenden()
    assert anlage.geschrieben == [("59/103", "1")]


@pytest.mark.parametrize("grund", ["anmeldung_abgewiesen", "energy_pilot_schreibsperre"])
async def test_nie_gesendete_kategorie_gilt_nicht_als_eigene(lauf, monkeypatch, grund):
    anlage, lieferung = neu(lauf)

    async def update(adresse, wert):
        raise Schreibfehler(grund)

    monkeypatch.setattr(anlage, "update", update)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    assert lieferung.kategorien == []


async def test_abgelehnte_kategorie_gilt_nicht_als_eigene(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.ablehnen = {"59/103"}
    await lieferung.takt(quelle(lauf), JETZT + timedelta(hours=8), 60)
    assert lieferung.kategorien == [0]


async def test_nach_gescheitertem_neutral_vor_dem_ausschalten_endet_der_versuch(lauf):
    """Sonst ginge an eine Wärmepumpe ohne Energy Pilot jede Minute ein Schreiben hinaus."""
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.ablehnen = {"59/103"}
    await lieferung.vor_der_umstellung(True, lambda: None)
    anlage.werte[oid("60/5")] = "0"
    del anlage.werte[oid("59/99")]
    for minute in range(20):
        await lieferung.takt(quelle(lauf), FRUEH, 60 * minute)
    assert anlage.abgelehnt == lauf.PRUEFVERSUCHE
    assert not lieferung.ausstehend


async def test_der_stopp_schreibt_nicht_ueber_den_tarif_des_bediengeraets(lauf):
    anlage, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), FRUEH, 0)
    anlage.stoeren = {"59/103"}
    lieferung.geprueft = False
    anlage.meta["59/102"]["writeProt"] = True
    assert await lieferung.takt(quelle(lauf), FRUEH, 60) == lauf.GRUND_GESTOPPT
    anlage.stoeren = set()
    anlage.geschrieben.clear()
    anlage.tarifliste = ({"data": [{"price_category": 0}]}, 200)
    assert await lieferung.takt(quelle(lauf), FRUEH, 120) == lauf.GRUND_GESTOPPT
    assert anlage.geschrieben == [] and not lieferung.ausstehend


@pytest.mark.parametrize("roh", [None, "0", {"0": 1}, [7], ["0"], [True]])
def test_unlesbare_kategorien_im_speicher_belegen_nichts(lauf, roh):
    assert lauf.kategorien_lesen(roh) == []
    assert lauf.kategorien_lesen([2, 0, 0]) == [0, 2]


async def test_preisquelle_home_assistant_nach_einer_lieferung(lauf):
    _, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT, 0)
    assert lauf.preisquelle(lieferung) == lauf.QUELLE_HA


async def test_preisquelle_bediengeraet_bei_eigenem_tarif(lauf):
    anlage, lieferung = neu(lauf)
    anlage.tarifliste = ({"data": [{"price_category": 0}]}, 200)
    await lieferung.takt(quelle(lauf), JETZT, 0)
    assert lauf.preisquelle(lieferung) == lauf.QUELLE_BEDIENGERAET


async def test_preisquelle_keine_wenn_der_energy_pilot_keinen_tarif_nimmt(lauf):
    anlage, lieferung = neu(lauf)
    anlage.werte[oid("60/5")] = "0"
    await lieferung.takt(quelle(lauf), JETZT, 0)
    assert lauf.preisquelle(lieferung) == lauf.QUELLE_KEINE


def test_preisquelle_aus_ohne_lieferung_und_offen_vor_dem_ersten_takt(lauf):
    assert lauf.preisquelle(None) == lauf.QUELLE_AUS
    assert lauf.preisquelle(neu(lauf)[1]) is None


async def test_preisquelle_aus_nach_dem_beenden(lauf):
    _, lieferung = neu(lauf)
    await lieferung.takt(quelle(lauf), JETZT, 0)
    await lieferung.beenden()
    assert lauf.preisquelle(lieferung) == lauf.QUELLE_AUS
