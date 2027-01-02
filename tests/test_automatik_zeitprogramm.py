"""Zeitprogramme der Heizkreise lesen: Sollwert zur Zeit und Ende der Komfortzeit."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from .conftest import load_standalone

TZ = timezone(timedelta(hours=2))
P1 = [
    {
        "weekdays": ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"],
        "switchPoints": [
            {"time": "02:00", "value": 21},
            {"time": "05:00", "value": 22},
            {"time": "23:30", "value": 20.5},
        ],
    }
]
P3 = [
    {
        "weekdays": ["Mo", "Tu", "We", "Th", "Fr"],
        "switchPoints": [
            {"time": "06:00", "value": 20},
            {"time": "10:00", "value": 18},
            {"time": "19:00", "value": 20},
            {"time": "22:00", "value": 18},
        ],
    }
]


@pytest.fixture(scope="module")
def z():
    load_standalone("automatik")
    return load_standalone("automatik.zeitprogramm")


def test_sollwert_zur_zeit(z):
    donnerstag = datetime(2026, 10, 8, 3, 0, tzinfo=TZ)
    assert z.soll_um(P1, donnerstag) == 21
    assert z.soll_um(P1, donnerstag.replace(hour=1)) == 20.5  # Vortag gilt weiter
    assert z.soll_um(P1, donnerstag.replace(hour=12)) == 22


def test_hoechster_soll_gilt_fuer_heute_und_morgen(z):
    donnerstag = datetime(2026, 10, 8, 3, 0, tzinfo=TZ)
    assert z.hoechster_soll(P1, donnerstag) == 22
    assert z.hoechster_soll(P3, donnerstag) == 20
    # Am Samstag und Sonntag schaltet nichts, der Wert vom Freitagabend bleibt.
    assert z.hoechster_soll(P3, datetime(2026, 10, 10, 3, 0, tzinfo=TZ)) == 18
    assert z.hoechster_soll(P3, datetime(2026, 10, 11, 3, 0, tzinfo=TZ)) == 20
    assert z.hoechster_soll(None, donnerstag) is None


def test_horizont_ist_der_naechste_abfall(z):
    d = datetime(2026, 10, 8, 8, 0, tzinfo=TZ)
    assert z.horizont(P1, d) == d.replace(hour=23, minute=30)
    assert z.horizont(P3, d) == d.replace(hour=10, minute=0)


def test_ohne_programm_gilt_der_rueckfall(z):
    d = datetime(2026, 10, 8, 8, 0, tzinfo=TZ)
    assert z.horizont(None, d) == d.replace(hour=22, minute=0)
    assert z.horizont([{"weekdays": ["Sa"], "switchPoints": []}], d) == d.replace(hour=22)


def test_ein_schaltpunkt_ohne_felder_wird_uebersprungen(z):
    """Eine fremde Antwort darf nicht jeden Lauf scheitern lassen; der Rest des Programms gilt."""
    seltsam = [{**P1[0], "switchPoints": ["06:00", *P1[0]["switchPoints"], 7]}]
    donnerstag = datetime(2026, 10, 8, 3, 0, tzinfo=TZ)
    assert z.soll_um(seltsam, donnerstag) == 21


def test_ein_tag_ohne_block_behaelt_den_letzten_wert_davor(z):
    """Ein Wert gilt bis zum nächsten Schaltpunkt, auch über Tage ohne Block hinweg."""
    samstag = datetime(2026, 10, 10, 10, 0, tzinfo=TZ)
    sonntag = samstag + timedelta(days=1)
    montag = samstag + timedelta(days=2)
    assert z.soll_um(P3, samstag) == 18
    assert z.soll_um(P3, sonntag) == 18
    assert z.soll_um(P3, montag.replace(hour=3)) == 18


def test_der_morgen_nach_einem_tag_ohne_block_folgt_dem_letzten_wert_davor(z):
    programm = [
        {
            "weekdays": ["Mo"],
            "switchPoints": [{"time": "06:00", "value": 20}, {"time": "22:00", "value": 14}],
        },
        {"weekdays": ["Sa"], "switchPoints": [{"time": "22:00", "value": 18}]},
    ]
    montag = datetime(2026, 10, 12, 2, 0, tzinfo=TZ)
    assert z.soll_um(programm, montag) == 18
    assert z.soll_um(programm, montag + timedelta(days=2)) == 14


@pytest.mark.parametrize(
    ("jetzt", "erwartet"),
    [
        (datetime(2026, 12, 2, 12, 0, tzinfo=TZ), datetime(2026, 12, 2, 23, 30, tzinfo=TZ)),
        (datetime(2026, 12, 2, 23, 45, tzinfo=TZ), datetime(2026, 12, 3, 2, 0, tzinfo=TZ)),
        (datetime(2026, 12, 2, 3, 0, tzinfo=TZ), datetime(2026, 12, 2, 5, 0, tzinfo=TZ)),
    ],
)
def test_der_naechste_schaltpunkt_mit_anderem_sollwert(z, jetzt, erwartet):
    assert z.naechster_wechsel(P1, jetzt) == erwartet


def test_ohne_programm_oder_ohne_wechsel_kein_schaltpunkt(z):
    gleich = [{"weekdays": list(z.TAGE), "switchPoints": [{"time": "06:00", "value": 21}]}]
    jetzt = datetime(2026, 12, 2, 12, 0, tzinfo=TZ)
    assert z.naechster_wechsel(None, jetzt) is None
    assert z.naechster_wechsel(gleich, jetzt) is None
