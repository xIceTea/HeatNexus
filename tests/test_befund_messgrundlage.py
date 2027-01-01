"""Messgrundlage des Befunds: Zustand der Automatik, Anforderung je Raum, Umstellungen."""

from __future__ import annotations

from collections import deque
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from .conftest import load_standalone

HEUTE = date(2026, 12, 11)


@pytest.fixture(scope="module")
def m():
    load_standalone("automatik")
    load_standalone("befund")
    return load_standalone("befund.messgrundlage")


@pytest.fixture(scope="module")
def regel():
    return load_standalone("automatik.regel")


def daten(**werte):
    """Eine Anlage mit Betriebswahl, Heizgrenze, Restzeit und einem Messwert."""
    beschreibungen = [
        {"oid": "/1/15/0/3/50/0", "type": "select"},
        {"oid": "/1/15/0/3/21/0", "type": "number"},
        {"oid": "/1/15/0/2/10/0", "type": "number"},
        {"oid": "/1/15/0/0/0/0", "type": "temperature"},
    ]
    oids = {"/1/15/0/3/50/0": "1", "/1/15/0/3/21/0": "16.0", "/1/15/0/2/10/0": "120"}
    oids["/1/15/0/0/0/0"] = "8.4"
    return {"devices": beschreibungen, "oids": oids | werte}


def test_anforderung_aus_prozent_oder_aktion(m):
    assert m.anforderung("climate.a", "heat", {"heating_power": 40}) == 40.0
    assert m.anforderung("climate.a", "heat", {"hvac_action": "heating"}) == 100.0
    assert m.anforderung("climate.a", "heat", {"hvac_action": "idle"}) == 0.0
    assert m.anforderung("climate.a", "off", {}) == 0.0
    assert m.anforderung("climate.a", "unavailable", {"heating_power": 40}) is None
    assert m.anforderung("sensor.raum", "21.0", {}) is None


def test_automatik_nennt_zustand_fremdwaerme_und_absenkung(m, regel):
    jetzt = datetime(2026, 10, 1, 10, 0).astimezone()
    g = regel.Gedaechtnis(
        absenkung_art="absenken",
        absenkung_bis=jetzt + timedelta(hours=1),
        absenkung_basis=21.0,
        absenkung_soll=19.5,
    )
    laufzeit = SimpleNamespace(
        zustand=regel.Zustand.SONNENTAG,
        gedaechtnis=g,
        konfig={"vorrang": ["binary_sensor.ofen"]},
        vorrang_liefert=lambda: ["binary_sensor.ofen"],
        kurve=SimpleNamespace(verschiebung=-0.5),
        messblock="haette",
        pv_tage={"2026-10-01": 4.2},
    )
    assert m.automatik(laufzeit, jetzt) == {
        "zustand": "sonnentag",
        "zustand_vorgemerkt": None,
        "vorrang": True,
        "absenkung": 1.5,
        "kurve": -0.5,
        "block": "haette",
        "pv": 4.2,
    }
    assert m.automatik(None, jetzt) == {}
    # In einer Rechenwoche wirkt an der Steuerung das Programm; der Sonnentag ist nur vorgemerkt.
    laufzeit.beobachten = True
    rechnet = m.automatik(laufzeit, jetzt)
    assert (rechnet["zustand"], rechnet["zustand_vorgemerkt"]) == ("programm", "sonnentag")
    assert (rechnet["absenkung"], rechnet["kurve"]) == (0.0, 0.0)


def test_umstellung_an_der_anlage_wird_erkannt(m):
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    assert u.pruefen(client, daten(), 1000.0, HEUTE) == []
    gefunden = u.pruefen(client, daten(**{"/1/15/0/3/21/0": "15.0"}), 1300.0, HEUTE)
    assert gefunden == [("/1/15/0/3/21/0", "15.0", "anlage", "16.0")]


@pytest.mark.parametrize("gnmn", ["2/80", "2/81", "20/112", "23/103"])
def test_ein_weiterlaufender_gesamtzaehler_ist_keine_umstellung(m, gnmn):
    """An manchen Kesseln sind Betriebsstunden und Anheizvorgänge ein Zahlenfeld."""
    oid = f"/1/60/0/{gnmn}/0"
    stand = lambda wert: {"devices": [{"type": "number", "oid": oid}], "oids": {oid: wert}}  # noqa: E731
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    u.pruefen(client, stand("1200"), 1000.0, HEUTE)
    assert u.pruefen(client, stand("1201"), 1300.0, HEUTE) == []


def test_restzeit_und_messwerte_sind_keine_umstellung(m):
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    u.pruefen(client, daten(), 1000.0, HEUTE)
    neu = daten(**{"/1/15/0/2/10/0": "115", "/1/15/0/0/0/0": "7.9"})
    assert u.pruefen(client, neu, 1300.0, HEUTE) == []


@pytest.mark.parametrize(
    ("gnmn", "vorher", "nachher", "umgestellt"),
    [
        ("3/78", "10.12.2026", "11.12.2026", False),
        ("3/78", "24.12.2026", "01.01.1900", False),
        ("3/78", "11.12.2026", "24.12.2026", True),
        ("5/60", "1", "0", False),
        ("5/60", "0", "1", True),
    ],
)
def test_was_die_steuerung_selbst_zurueckstellt_ist_keine_umstellung(
    m, gnmn, vorher, nachher, umgestellt
):
    """`3/78` Urlaubsprogramm bis Datum läuft täglich mit, `5/60` fällt nach der Ladung zurück."""
    adresse = f"/1/15/0/{gnmn}/0"
    beschreibungen = [{"oid": adresse, "type": "date" if gnmn == "3/78" else "switch"}]
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    u.pruefen(client, {"devices": beschreibungen, "oids": {adresse: vorher}}, 1000.0, HEUTE)
    neu = {"devices": beschreibungen, "oids": {adresse: nachher}}
    erwartet = [(adresse, nachher, "anlage", vorher)] if umgestellt else []
    assert u.pruefen(client, neu, 1300.0, HEUTE) == erwartet


def test_schreiben_ueber_heatnexus_ausser_der_automatik(m):
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    u.pruefen(client, daten(), 1000.0, HEUTE)
    client.schreibvorgaenge.append((1, 1100.0, "/1/15/0/3/50/0", "6", None))
    client.schreibvorgaenge.append((2, 1150.0, "/1/15/0/3/4/0", "19.5", "automatik"))
    gefunden = u.pruefen(client, daten(**{"/1/15/0/3/50/0": "6"}), 1300.0, HEUTE)
    # Der Wert im Abruf folgt dem eigenen Schreiben und zählt nicht ein zweites Mal.
    assert gefunden == [("/1/15/0/3/50/0", "6", "heatnexus", "1")]
    assert u.pruefen(client, daten(**{"/1/15/0/3/50/0": "6"}), 1600.0, HEUTE) == []


def test_stromtarif_und_energy_pilot_sind_keine_umstellung(m):
    """Sie schreiben von selbst; minütlich gezählt füllten sie die Tagesgrenze des Archivs."""
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    u.pruefen(client, daten(), 1000.0, HEUTE)
    client.schreibvorgaenge.append((1, 1100.0, "/1/60/0/59/103/0", "2", "stromtarif"))
    client.schreibvorgaenge.append((2, 1150.0, "/1/60/0/50/59/0", "3", "energy_pilot"))
    assert u.pruefen(client, daten(), 1300.0, HEUTE) == []
    assert u.automatik == []


def test_das_umschalten_des_energy_pilot_zaehlt_einmal(m):
    """Die Schritte an `50/59` Grundzustand zählen nicht, die Änderung von `60/5` schon."""
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    u.pruefen(client, daten(), 1000.0, HEUTE)
    for nummer, (gnmn, wert) in enumerate((("50/59", "3"), ("60/5", "1"), ("50/59", "1")), 1):
        client.schreibvorgaenge.append(
            (nummer, 1100.0 + nummer, f"/1/60/0/{gnmn}/0", wert, "energy_pilot")
        )
    assert u.pruefen(client, daten(), 1300.0, HEUTE) == [("/1/60/0/60/5/0", "1", "heatnexus", None)]


def test_geschriebener_wert_in_anderer_schreibweise(m):
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    u.pruefen(client, daten(), 1000.0, HEUTE)
    client.schreibvorgaenge.append((1, 1100.0, "/1/15/0/3/21/0", "15", "automatik"))
    assert u.pruefen(client, daten(**{"/1/15/0/3/21/0": "15.0"}), 1300.0, HEUTE) == []


def test_schreiben_der_automatik_zaehlt_je_heizkreis_einmal(m):
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    u.pruefen(client, daten(), 1000.0, HEUTE)
    client.schreibvorgaenge.append((1, 1100.0, "/1/15/0/3/4/0", "19.5", "automatik"))
    client.schreibvorgaenge.append((2, 1101.0, "/1/15/0/2/10/0", "120", "automatik"))
    u.pruefen(client, daten(), 1300.0, HEUTE)
    assert m.eingriffe(u.automatik, "/1/15/0") == 1
    assert m.eingriffe(u.automatik, "/1/15/1") == 0
    u.pruefen(client, daten(), 1600.0, HEUTE)
    assert m.eingriffe(u.automatik, "/1/15/0") == 0


def test_betriebswahl_waehrend_der_warmwasserladung_ist_keine_umstellung(m):
    u = m.Umstellungen()
    client = SimpleNamespace(schreibvorgaenge=deque())
    u.pruefen(client, daten(**{"/1/15/0/2/9/0": "1"}), 1000.0, HEUTE)
    laedt = daten(**{"/1/15/0/3/50/0": "6", "/1/15/0/2/9/0": "3"})
    assert u.pruefen(client, laedt, 1300.0, HEUTE) == []
    # Nach der Ladung stellt die Steuerung zurück; auch das zählt nicht.
    assert u.pruefen(client, daten(**{"/1/15/0/2/9/0": "1"}), 1600.0, HEUTE) == []
    # Später von Hand umgestellt zählt wieder.
    gefunden = u.pruefen(
        client, daten(**{"/1/15/0/3/50/0": "2", "/1/15/0/2/9/0": "1"}), 1900.0, HEUTE
    )
    assert gefunden == [("/1/15/0/3/50/0", "2", "anlage", "1")]


@pytest.mark.parametrize(
    ("adresse", "herkunft", "zaehlt"),
    [
        ("/1/60/0/39/90/0", "", True),
        ("/1/60/0/9/75/0", "", True),
        ("/1/60/0/39/95/0", "", True),
        ("/1/15/0/3/50/0", "", True),
        ("/1/16/1/20/15/0", "", True),
        ("/1/15/0/3/4/0", "", False),
        ("/1/15/0/3/51/0", "", False),
        ("/1/60/0/14/75/0", "", False),
        ("/1/61/0/39/90/0", "", False),
        ("/1/15/0/3/50/0", "automatik", False),
    ],
)
def test_nur_was_den_kessel_abstellt_zaehlt_als_umstellung(m, adresse, herkunft, zaehlt):
    """Ein Raumsollwert aus einer Automation des Nutzers beendet keinen Brennerlauf."""
    client = SimpleNamespace(schreibvorgaenge=[(1, 100.0, adresse, "1", herkunft)])
    erwartet = timedelta(seconds=20) if zaehlt else None
    assert m.zuletzt_gestellt(client, "/1/60/0", 120.0) == erwartet


def test_die_aufheizrate_von_better_thermostat_ist_keine_anforderung(m):
    attribute = {"heating_power": 0.03, "hvac_action": "heating"}
    assert m.anforderung("climate.a", "heat", attribute) == 100.0
