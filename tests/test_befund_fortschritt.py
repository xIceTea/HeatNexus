"""Stand und Ziel je Kennwert ohne Ergebnis, dazu Balken, Gründe und die gemerkte Klappzeile."""

from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from .conftest import load_standalone

HEUTE = date(2026, 11, 20)
WURZEL = Path(__file__).resolve().parents[1]
PANEL_JS = WURZEL / "custom_components" / "heatnexus" / "frontend" / "heatnexus-panel.js"
LAUF = Path(__file__).parent / "js" / "befund-fortschritt.mjs"


@pytest.fixture(scope="module")
def modul():
    load_standalone("befund")
    return lambda name: load_standalone(f"befund.{name}")


def tage(*teile):
    """Je Teil Zahl der Tage, Monat, Wärme, Außentemperatur und Heiztag; die Zähler laufen durch."""
    reihe = [
        {"datum": f"2026-{monat:02d}-{i + 1:02d}", "kwh": kwh, "at": at, "heiztag": heiztag}
        for n, monat, kwh, at, heiztag in teile
        for i in range(n)
    ]
    return [t | {"starts": 1001.0 + i, "bh": 5002.0 + 2 * i} for i, t in enumerate(reihe)]


def stand(n, ziel, art):
    return {"stand": n, "ziel": ziel, "art": art}


@pytest.mark.parametrize(
    ("sommertage", "heiztage", "erwartet"),
    [
        (0, 10, stand(0, 14, "sommertage")),
        (5, 10, stand(5, 14, "sommertage")),
        (13, 10, stand(13, 14, "sommertage")),
        (14, 0, stand(0, 7, "heiztage")),
        (14, 6, stand(6, 7, "heiztage")),
        (14, 7, None),
    ],
)
def test_energie_zaehlt_erst_sommertage_dann_heiztage(modul, sommertage, heiztage, erwartet):
    """Die Heiztage liegen hier über der Rechengrenze; darunter steht ab dem ersten eine Zahl."""
    reihe = tage((sommertage, 8, 20.0, 22.0, False), (heiztage, 11, 120.0, 17.0, True))
    befund = modul("kessel").energie(reihe, grenze=15.0, heizgrenze=17.0)
    assert befund.wert is None
    assert befund.fortschritt == erwartet


def test_energie_mit_zahl_traegt_keinen_fortschritt(modul):
    reihe = tage((14, 8, 20.0, 22.0, False), (1, 11, 120.0, 10.0, True))
    befund = modul("kessel").energie(reihe, grenze=15.0, heizgrenze=17.0)
    assert befund.wert is not None
    assert befund.fortschritt is None


def test_energie_ohne_waerme_ueber_dem_sockel_nennt_den_grund_ohne_balken(modul):
    reihe = tage((20, 8, 100.0, 22.0, False), (10, 11, 80.0, 10.0, True))
    befund = modul("kessel").energie(reihe, grenze=15.0, heizgrenze=17.0)
    assert (befund.status, befund.grund, befund.fortschritt) == ("sammelt", "sockel", None)


@pytest.mark.parametrize(
    ("vergleiche", "fortschritt", "grund"),
    [
        (0, stand(0, 14, "vergleichstage"), None),
        (13, stand(13, 14, "vergleichstage"), None),
        (14, None, "ungenau"),
        (None, None, None),
    ],
)
def test_waermespeicher_zaehlt_vergleichstage(modul, vergleiche, fortschritt, grund):
    modell = {"status": "beobachtet", "auskuehlzeit_h": 40.0, "vergleiche": vergleiche}
    befund = modul("haus").waermespeicher(modell, raum=21.0, aussen=5.0)
    assert (befund.status, befund.fortschritt, befund.grund) == ("sammelt", fortschritt, grund)


@pytest.mark.parametrize(
    ("frueher", "zuletzt", "erwartet"),
    [(0, 0, 0), (0, 5, 5), (0, 20, 7), (6, 7, 13), (9, 3, 10), (7, 7, None)],
)
def test_arbeitszahl_zaehlt_im_weitesten_luftband(modul, frueher, zuletzt, erwartet):
    """Sieben Tage je Seite: Überzählige einer Seite ersetzen keine der anderen."""
    wp = modul("waermepumpe")
    reihe = {
        (HEUTE - timedelta(days=versatz + i)).isoformat(): wp.Tag(80.0, 20.0, 35.0, 2.0)
        for versatz, n in ((40, frueher), (1, zuletzt))
        for i in range(n)
    }
    # Ein einzelner Tag in einem anderen Luftband zählt nicht dazu.
    reihe[(HEUTE - timedelta(days=60)).isoformat()] = wp.Tag(80.0, 20.0, 35.0, -8.0)
    befund = wp.vergleich(reihe, (HEUTE - timedelta(days=70)).isoformat(), HEUTE)
    if erwartet is None:
        assert befund.wert is not None
        assert befund.fortschritt is None
    else:
        assert befund.fortschritt == stand(max(erwartet, 1), 14, "vergleichstage")


@pytest.mark.parametrize("art", ["hauptreinigung", "ascheaustragung"])
@pytest.mark.parametrize(
    ("n", "erwartet"), [(0, stand(0, 7, "tage")), (6, stand(5, 7, "tage")), (8, None)]
)
def test_pflege_nach_zaehler_zaehlt_die_tage_ihres_verlaufs(modul, art, n, erwartet):
    aus, arch, pflege = modul("auswertung"), modul("archiv"), modul("pflege")
    verlauf = {(HEUTE - timedelta(days=i)).isoformat(): 100.0 + 2 * i for i in range(1, n + 1)}
    archiv = arch.Archiv()
    archiv.pflege_setzen("/1/60/0", art, {"rest": 100.0, "verlauf": verlauf})
    arbeit = next(p for liste in pflege.PFLEGE.values() for p in liste if p.art == art)
    ziel = modul("pflegeziele").Ziel("/1/60/0", "dev", arbeit)
    geraet = aus.Pflegegeraet("dev", "PuroWIN", [ziel])
    teil = aus.anlage(archiv, aus.Kontext("AT", pflege=[geraet], heute=HEUTE))["abschnitte"][0]
    befund = teil["befunde"][0]
    assert befund["fortschritt"] == erwartet
    assert (befund["status"] == "sammelt") is (erwartet is not None)


def test_kennwerte_mit_zahl_ab_dem_ersten_tag_nennen_nur_den_grund(modul):
    """Ein Balken stünde bei ihnen immer auf null."""
    hk, kessel = modul("heizkreis"), modul("kessel")
    befunde = [hk.raeume([], 17.0), hk.naechte([]), hk.vorlauf([])]
    befunde.append(kessel.laufzeit(tage((5, 8, 20.0, 22.0, False)), zaehler=None))
    assert [(b.art, b.status, b.grund) for b in befunde] == [
        ("raeume", "sammelt", None),
        ("naechte", "sammelt", "naechte"),
        ("vorlauf", "sammelt", "heiztage"),
        ("laufzeit", "sammelt", "heiztage"),
    ]
    assert all(b.fortschritt is None for b in befunde)


def test_kennwerte_ohne_tagesziel_nennen_den_grund(modul):
    heizgrenze = modul("haus").heizgrenze([])
    vorrat = modul("brennstoff").befund({"bestand": 3.0, "seit": HEUTE.isoformat()}, {}, HEUTE)
    abgas = modul("abgas").vergleich({}, None, HEUTE, False, "pellets")
    befunde = [heizgrenze, vorrat, *abgas]
    assert [(b.art, b.status, b.grund) for b in befunde] == [
        ("heizgrenze", "sammelt", "schaltpunkte"),
        ("brennstoff", "sammelt", "verbrauch"),
        ("abgas", "sammelt", "messungen"),
        ("abgasverlust", "sammelt", "messungen"),
    ]
    assert all(b.fortschritt is None for b in befunde)


@pytest.fixture(scope="module")
def flaeche() -> dict:
    if shutil.which("node") is None:
        pytest.skip("node nicht vorhanden")
    lauf = subprocess.run(
        ["node", str(LAUF), str(PANEL_JS)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lauf.returncode == 0, lauf.stderr or lauf.stdout
    return json.loads(lauf.stdout)


def test_der_balken_zeigt_stand_und_ziel_und_ist_als_text_lesbar(flaeche):
    assert flaeche["knoten"] == {
        "tage": ["5 von 7 Tagen", "71%", "true"],
        "heiztage": ["5 von 7 Heiztagen", "71%", "true"],
        "sommertage": ["Braucht Sommertage: 0 von 14", "0%", "true"],
        "vergleichstage": ["13 von 14 Vergleichstagen", "93%", "true"],
    }
    assert flaeche["ohne"] == [None, None]
    assert flaeche["uebersetzt"] == "5 of 7 heating days"


def test_das_fenster_nennt_stand_oder_grund(flaeche):
    gruende = flaeche["fenster"]
    assert gruende["speicher"].endswith("erst nach 14 Vergleichstagen. Stand: 1 von 14.")
    assert "Stand: 5 von 14. Im Winter gibt es solche Tage nicht." in gruende["energie"]
    assert gruende["pflege"].endswith("Stand: 3 von 7.")
    assert gruende["sockel"].startswith("Zuletzt hat die Anlage nicht mehr Wärme erzeugt")


def test_jeder_grund_des_servers_hat_kurzen_und_langen_text(flaeche):
    """Ein Grund ohne Text fiele auf „Sammelt noch Tage“ zurück."""
    gruende = ["heiztage", "naechte", "schaltpunkte", "verbrauch", "messungen", "sockel", "ungenau"]
    gruende += ["volltag", "nennleistung"]
    assert sorted(flaeche["kurz"]) == sorted(gruende)
    assert "Sammelt noch Tage." not in flaeche["lang"]


def test_die_klappzeile_merkt_sich_je_nutzer_ob_sie_offen_ist(flaeche):
    klappe = flaeche["klappe"]
    assert klappe["ohneWahl"] is False
    assert klappe["ohneErgebnis"] is True
    assert klappe["gesendet"] == [{"kennwerte_offen": True}, {"kennwerte_offen": False}]
    assert klappe["nachher"] == [True, False]
    assert klappe["zuTrotzLeer"] is False
