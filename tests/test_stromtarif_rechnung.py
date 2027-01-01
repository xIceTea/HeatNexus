"""Rechnung des lokalen Stromtarifs: Stunden, Vollständigkeit, Kategorie, Tagesminimum, Einheiten.

Die Beispieltage stammen aus der Börse; die erwartete Kategorie ist die der Tarifquelle des Herstellers.
"""

from __future__ import annotations

import csv
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from .conftest import load_standalone

TAGE = Path(__file__).parent / "daten" / "stromtarif_tage.tsv"


@pytest.fixture(scope="module")
def st():
    """Das Modul kommt ohne Home Assistant aus."""
    return load_standalone("stromtarif")


def _tage() -> dict[tuple[str, str], list[tuple[float, int]]]:
    tage: dict[tuple[str, str], list[tuple[float, int]]] = {}
    with TAGE.open(encoding="utf-8") as datei:
        for zeile in csv.DictReader(datei, delimiter="\t"):
            schluessel = (zeile["zeitzone"], zeile["tag"])
            tage.setdefault(schluessel, []).append(
                (float(zeile["preis_ct_kwh"]), int(zeile["kategorie"]))
            )
    return tage


TAGESLISTE = sorted(_tage().items())


def _eintraege(st, zone: str, tag: str, preise: list[float], teile: int = 1, faktor=1.0):
    """Einträge wie im Attribut `data` einer Preis-Entität, mit Ortszeit und Versatz."""
    zz = ZoneInfo(zone)
    anfang, _ = st.tagesgrenzen(date.fromisoformat(tag), zz)
    laenge = timedelta(hours=1) / teile
    daten = []
    for i, preis in enumerate(preise):
        for teil in range(teile):
            beginn = anfang + timedelta(hours=i) + teil * laenge
            # Gleiche Mittel bei Viertelstunden: Abweichungen heben sich auf.
            abweichung = (teil - (teile - 1) / 2) * 0.8 if teile > 1 else 0.0
            daten.append(
                {
                    "start_time": beginn.astimezone(zz).isoformat(),
                    "end_time": (beginn + laenge).astimezone(zz).isoformat(),
                    "price_per_kwh": (preis + abweichung) * faktor,
                }
            )
    return daten


def _tag_rechnen(st, zone: str, tag: str, daten: list[dict], einheit: str):
    stunden = st.stundenmittel(st.eintraege_lesen(daten, st.faktor(einheit)))
    return st.tag_vollstaendig(stunden, date.fromisoformat(tag), ZoneInfo(zone))


@pytest.mark.parametrize(
    ("schluessel", "stunden"), TAGESLISTE, ids=[f"{z}-{t}" for (z, t), _ in TAGESLISTE]
)
def test_jede_stunde_der_beispieltage_hat_die_kategorie_der_tarifquelle(st, schluessel, stunden):
    zone, tag = schluessel
    preise = [p for p, _ in stunden]
    liste = _tag_rechnen(st, zone, tag, _eintraege(st, zone, tag, preise), "ct/kWh")
    assert liste is not None and len(liste) == len(stunden)
    for stunde, (preis, erwartet) in zip(liste, stunden, strict=True):
        werte = st.werte_jetzt(liste, stunde.beginn + timedelta(minutes=30))
        assert werte.marktpreis == pytest.approx(preis)
        assert werte.kategorie == erwartet
        assert werte.tagesminimum == pytest.approx(min(preise))


def test_die_beispieltage_decken_23_und_25_stunden_und_gleichstand_ab():
    laengen = {len(s) for _, s in TAGESLISTE}
    assert {23, 24, 25} <= laengen
    gleichstand = [t for (_, t), s in TAGESLISTE if len({p for p, _ in s}) < len(s)]
    assert len(gleichstand) >= 2


@pytest.mark.parametrize(
    ("schluessel", "stunden"), TAGESLISTE[:3], ids=[t for (_, t), _ in TAGESLISTE[:3]]
)
def test_viertelstunden_ergeben_dieselben_stundenmittel(st, schluessel, stunden):
    zone, tag = schluessel
    preise = [p for p, _ in stunden]
    liste = _tag_rechnen(st, zone, tag, _eintraege(st, zone, tag, preise, teile=4), "ct/kWh")
    assert [s.preis for s in liste] == pytest.approx(preise)
    assert [st.kategorie(s.preis, preise) for s in liste] == [k for _, k in stunden]


@pytest.mark.parametrize(
    ("einheit", "faktor"),
    [("ct/kWh", 1.0), ("€/kWh", 0.01), ("EUR/kWh", 0.01), ("€/MWh", 10.0), ("EUR/MWh", 10.0)],
)
def test_jede_einheit_ergibt_dieselben_werte(st, einheit, faktor):
    (zone, tag), stunden = TAGESLISTE[0]
    preise = [p for p, _ in stunden]
    liste = _tag_rechnen(st, zone, tag, _eintraege(st, zone, tag, preise, faktor=faktor), einheit)
    assert [s.preis for s in liste] == pytest.approx(preise)


@pytest.mark.parametrize(
    ("einheit", "faktor"),
    [
        ("SEK/kWh", 100.0),
        ("NOK/kWh", 100.0),
        ("DKK/kWh", 100.0),
        ("CHF/kWh", 100.0),
        ("SEK/MWh", 0.1),
        ("öre/kWh", 1.0),
        ("Øre/kWh", 1.0),
        ("Rp/kWh", 1.0),
    ],
)
def test_andere_waehrungen_rechnen_in_hundertstel_je_kwh(st, einheit, faktor):
    assert st.faktor(einheit) == faktor


@pytest.mark.parametrize("waehrung", ["EUR", "SEK", "CHF", "GBP", "PLN", "HUF"])
def test_jede_im_hinweis_genannte_einheit_wird_angenommen(st, waehrung):
    einheiten = (st.preiseinheit(waehrung), f"{waehrung}/kWh", f"{waehrung}/MWh")
    assert [st.faktor(einheit, waehrung) for einheit in einheiten] == [1.0, 100.0, 0.1]
    assert st.faktoren(waehrung).keys() >= {einheit.lower() for einheit in einheiten}


def test_eine_unbekannte_fremde_waehrung_wird_nicht_umgerechnet(st):
    assert st.faktor("GBP/kWh", "EUR") is None
    assert st.faktor("GBP/kWh", "PLN") is None
    assert st.faktor("GBP/kWh") is None


@pytest.mark.parametrize(
    ("einheit", "waehrung"),
    [
        ("öre/kWh", "EUR"),
        ("SEK/kWh", "EUR"),
        ("EUR/kWh", "SEK"),
        ("€/MWh", "CHF"),
        ("ct/kWh", "DKK"),
    ],
)
def test_eine_bekannte_fremde_waehrung_zaehlt_nicht_als_eigene(st, einheit, waehrung):
    assert st.faktor(einheit, waehrung) is None
    assert "".join(einheit.split()).lower() not in st.faktoren(waehrung)
    assert st.faktor(einheit) is not None


def test_unbekannte_einheit_liefert_keinen_faktor(st):
    assert st.faktor("kWh") is None
    assert st.faktor(None) is None


def test_ein_unvollstaendiger_tag_gilt_nicht(st):
    (zone, tag), stunden = TAGESLISTE[0]
    preise = [p for p, _ in stunden]
    daten = _eintraege(st, zone, tag, preise)
    assert _tag_rechnen(st, zone, tag, daten[1:], "ct/kWh") is None
    assert _tag_rechnen(st, zone, tag, daten[:-1], "ct/kWh") is None
    assert _tag_rechnen(st, zone, tag, daten[:5] + daten[6:], "ct/kWh") is None


def test_ohne_laufende_stunde_gibt_es_keine_werte(st):
    (zone, tag), stunden = TAGESLISTE[0]
    liste = _tag_rechnen(
        st, zone, tag, _eintraege(st, zone, tag, [p for p, _ in stunden]), "ct/kWh"
    )
    assert st.werte_jetzt(liste, liste[-1].beginn + timedelta(hours=2)) is None


def test_die_doppelte_stunde_im_oktober_bleibt_getrennt(st):
    tag, stunden = next((t, s) for (z, t), s in TAGESLISTE if len(s) == 25)
    preise = [p for p, _ in stunden]
    liste = _tag_rechnen(
        st, "Europe/Vienna", tag, _eintraege(st, "Europe/Vienna", tag, preise), "ct/kWh"
    )
    assert len({s.beginn for s in liste}) == 25
    assert liste[2].beginn - liste[1].beginn == timedelta(hours=1)


@pytest.mark.parametrize(
    ("preis", "untergrenze", "erwartet"), [(-1.5, None, 0.0), (-1.5, -0.5, -0.5), (3.2, 0.0, 3.2)]
)
def test_ein_negativer_preis_wird_an_der_untergrenze_gekappt(st, preis, untergrenze, erwartet):
    assert st.kappen(preis, untergrenze) == erwartet


def test_ein_tag_mit_gleichen_preisen_bleibt_neutral(st):
    """Ohne Unterschied gibt es keine teure Stunde; sonst senkte die Wärmepumpe den ganzen Tag ab."""
    assert st.kategorie(25.0, [25.0] * 24) == st.MITTEL


def test_die_kategorie_rechnet_mit_dem_negativen_preis(st):
    preise = [-2.0, -1.0, 0.5, 1.0, 2.0, 3.0]
    assert st.kategorie(-2.0, preise) == st.GUENSTIG
    assert st.kategorie(3.0, preise) == st.TEUER


@pytest.mark.parametrize(
    ("preis", "text"),
    [(10.442, "10.442"), (10.44251, "10.443"), (7.0, "7"), (0.5, "0.5"), (-0.0001, "0")],
)
def test_der_schreibwert_ist_eine_dezimalzahl_mit_punkt(st, preis, text):
    assert st.als_text(preis) == text


def test_zeitstempel_ohne_zeitzone_entfallen(st):
    daten = [
        {
            "start_time": "2026-12-01T00:00:00",
            "end_time": "2026-12-01T01:00:00",
            "price_per_kwh": 0.1,
        }
    ]
    assert st.eintraege_lesen(daten, 100.0) == []
    mit = [{"start_time": datetime(2026, 12, 1, tzinfo=UTC).isoformat(), "price_per_kwh": "x"}]
    assert st.eintraege_lesen(mit, 100.0) == []
