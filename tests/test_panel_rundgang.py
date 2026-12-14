"""Der Rundgang durch die Oberfläche.

**Geprüft wird, was ohne Browser prüfbar ist.** Die Aufnahme selbst hängt an
einem kopflosen Browser und am installierten Frontend-Paket; ein Vergleich auf
das fertige GIF wäre in der CI nur eine Fehlalarmquelle. Was sich prüfen lässt
und worauf es ankommt: dass der Rundgang die Reiter zeigt, die es gibt, dass
die Störung wirklich als Störung in der Zustandstabelle landet und dass die
Klartexte der Betriebsarten gefunden werden.

Der Anlass: Der Auftritt mit der Störung unterscheidet sich vom ruhigen
Betrieb nur durch ein einziges Attribut (`stoerung_aktiv`). Fällt das weg,
zeigt der Rundgang achtmal dieselbe heile Welt – und niemandem fällt es auf.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

WERKZEUG = Path(__file__).parent.parent / "tools" / "build_panel_rundgang.py"


@pytest.fixture(scope="module")
def rundgang():
    """Das Werkzeug lädt Home Assistant nach, aber keinen Browser."""
    spec = importlib.util.spec_from_file_location("panel_rundgang", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


# ---------------------------------------------------------------------------
# Der Ablauf
# ---------------------------------------------------------------------------
def test_der_rundgang_zeigt_nur_reiter_die_es_gibt(rundgang):
    """Ein Tippfehler im Reiternamen ergäbe eine leere Aufnahme."""
    quelle = (
        Path(__file__).parent.parent / "custom_components" / "heatnexus" / "frontend" / "ordnung.js"
    ).read_text(encoding="utf-8")
    for auftritt in rundgang.AUFTRITTE:
        assert f'schluessel: "{auftritt["reiter"]}"' in quelle, auftritt["reiter"]


def test_jeder_auftritt_hat_eine_dauer_und_einen_titel(rundgang):
    """Ohne Dauer stünde das Bild still, ohne Titel wüsste niemand, was läuft."""
    for auftritt in rundgang.AUFTRITTE:
        assert auftritt["titel"]
        schritte = rundgang._schritte(auftritt)
        assert schritte
        assert all(dauer > 0 for _phase, dauer in schritte), auftritt["titel"]


def test_ein_auftritt_zeigt_die_anlage_in_bewegung(rundgang):
    """Ein Rundgang aus lauter Standbildern zeigt die Strömung nicht.

    Am Schaubild laufen Pumpen, und die Bänder auf Vor- und Rücklauf zeigen
    die Förderrichtung – das sieht man nur, wenn es sich bewegt.
    """
    bewegt = [a for a in rundgang.AUFTRITTE if a.get("bilder", 0) > 1]
    assert bewegt, "kein Auftritt mit mehr als einer Aufnahme"
    for auftritt in bewegt:
        phasen = [phase for phase, _dauer in rundgang._schritte(auftritt)]
        assert phasen == sorted(phasen)
        assert len(set(phasen)) == len(phasen), "zweimal derselbe Bewegungsschritt"


def test_der_rundgang_zeigt_eine_laufende_einmalladung(rundgang):
    """Die Oberfläche erkennt sie an der Betriebsart, nicht am Auslöser.

    Der Auslöser (`2/16`) fällt zurück, sobald die Anlage den Auftrag
    angenommen hat – wer ihn als Anzeige nimmt, sieht nie eine laufende
    Ladung.
    """
    from custom_components.heatnexus.panel.muster import WARMWASSER_LAEDT

    betriebsart = rundgang.EINMALLADUNG["sensor.betriebsart"]["state"]
    assert betriebsart in WARMWASSER_LAEDT


def test_der_rundgang_zeigt_eine_befristete_vorgabe(rundgang):
    """Sonst bliebe unsichtbar, dass ein Sollwert nur auf Zeit gilt."""
    merkmale = rundgang.VORGABE["climate.umlz_heizkreis"]["attributes"]
    assert merkmale["override_aktiv"] is True
    assert merkmale["override_restzeit_min"] > 0


def test_die_zirkulation_laeuft_im_rundgang(rundgang):
    """Ein Strang soll fördern – sonst steht im Schaubild alles still."""
    from beispielanlage import zustaende

    assert zustaende()["binary_sensor.ww_zirkulationspumpe"]["state"] == "on"


def test_der_rundgang_zeigt_eine_stoerung(rundgang):
    """Was die Anlage im Ernstfall zeigt, gehört in den Rundgang."""
    mit_stoerung = [a for a in rundgang.AUFTRITTE if a.get("zustand")]
    assert mit_stoerung, "kein Auftritt mit Störung"


def test_die_stoerung_kommt_wirklich_in_der_zustandstabelle_an(rundgang):
    """Der Balken oben hängt an genau diesem Attribut."""
    from beispielanlage import zustaende

    ruhe = zustaende()
    assert ruhe["sensor.meldung_klartext"]["attributes"]["stoerung_aktiv"] is False

    laut = zustaende(rundgang.STOERUNG)
    eintrag = laut["sensor.meldung_klartext"]
    assert eintrag["attributes"]["stoerung_aktiv"] is True
    assert "Aschelade" in eintrag["state"]


def test_die_uebrigen_zustaende_bleiben_bei_einer_stoerung_stehen(rundgang):
    """Überschrieben wird ein Datenpunkt, nicht die ganze Anlage."""
    from beispielanlage import zustaende

    laut = zustaende(rundgang.STOERUNG)
    assert laut["sensor.kesseltemperatur_ist"]["state"] == "72.4"


# ---------------------------------------------------------------------------
# Was die Oberfläche zum Zeichnen braucht
# ---------------------------------------------------------------------------
def test_die_betriebsarten_haben_klartexte(rundgang):
    """Sonst stünde am Thermostat die nackte Zahl der Anlage."""
    klartexte = rundgang.presets()
    assert klartexte.get("0") == "Standby"
    assert klartexte.get("4") == "Heizbetrieb"


def test_die_symbolnamen_werden_auch_aus_der_oberflaeche_gelesen(rundgang):
    """Ein Teil der Symbole steht nicht in den Daten, sondern im Quelltext."""
    namen = rundgang._symbolnamen({"symbol": "mdi:fire"})
    assert "fire" in namen
    # Aus `bausteine.js` – nur dort, nicht in den Daten.
    assert "chevron-down" in namen
    assert all(" " not in name for name in namen)


def test_die_aufteilung_entsteht_aus_der_beispielanlage(rundgang):
    """Dieselbe Anlage wie im Schaubild – sonst zeigte das README zwei Häuser."""
    daten = rundgang.panel_daten()
    anlage = daten["anlagen"][0]
    assert anlage["name"] == "Kesselhaus"
    assert anlage["kennwerte"], "keine Kennwerte"
    assert anlage["status"], "kein Systemstatus"
    assert anlage["zeitprogramme"], "keine Zeitprogramme"
    assert anlage["steuerung"]["heizkreise"], "kein Heizkreis in der Steuerung"


def test_das_zeitprogramm_traegt_lesbare_schaltpunkte(rundgang):
    """Die Oberfläche liest `switchPoints`; `switch_points` ergäbe leere Balken."""
    from beispielanlage import zustaende

    bloecke = zustaende()["sensor.heizprogramm"]["attributes"]["blocks"]
    assert bloecke
    for block in bloecke:
        assert block["switchPoints"], block
        for punkt in block["switchPoints"]:
            assert ":" in punkt["time"]


def test_das_bild_liegt_vor(rundgang):
    """Fehlt es, zeigt die Dokumentation ein totes Bild."""
    assert rundgang.ZIEL.exists(), (
        f"{rundgang.ZIEL.name} fehlt – python tools/build_panel_rundgang.py"
    )


# ---------------------------------------------------------------------------
# Die englische Fassung für `README.en.md`
# ---------------------------------------------------------------------------
def test_jeder_deutsche_text_der_beispielanlage_hat_eine_englische_fassung(rundgang):
    """Ein fehlender Eintrag stünde als deutsches Wort im englischen Bild."""
    from beispielanlage import ENGLISCH, TEILE

    geraete = {t["name"] for t in TEILE}
    ohne_sprache = {"on", "off", "unknown", "heat"}
    texte = {rundgang.STOERUNG["sensor.meldung_klartext"]["state"]}
    texte |= {rundgang.EINMALLADUNG["sensor.betriebsart"]["state"]}
    for anlagenteil in TEILE:
        for eintrag in anlagenteil["entitaeten"]:
            texte |= {eintrag["name"], eintrag["zustand"], *eintrag["attribute"].get("options", [])}
    fehlt = {
        t
        for t in texte
        if t and t not in geraete and t not in ohne_sprache and not t.replace(".", "").isdigit()
    } - ENGLISCH.keys()
    assert not fehlt


def test_die_englische_anlage_behaelt_den_deutschen_namen_fuer_die_muster(rundgang):
    """Die Muster erkennen Datenpunkte am deutschen Namen (`mustername`)."""
    from beispielanlage import teile

    eintrag = next(
        e for t in teile("en") for e in t["entitaeten"] if e["entity_id"] == "sensor.betriebsart"
    )
    assert eintrag["name"] == "Operating mode"
    assert eintrag["name_de"] == "Betriebsart"
    assert eintrag["optionen"][18] == "DHW single charge"


def test_die_aufteilung_auf_englisch(rundgang):
    """Übersetzt wie `heatnexus/panel_daten`: Baum, Wörterbuch und Sprache."""
    daten = rundgang.panel_daten("en")
    assert daten["sprache"] == "en"
    assert daten["texte"]["Anlagenübersicht"] == "System overview"
    assert daten["anlagen"][0]["name"] == "Boiler house"
    assert rundgang.presets("en").get("4") != "Heizbetrieb"


def test_die_automatik_auf_englisch(rundgang):
    """Begründungen und Räume erscheinen in der Sprache der Bilder."""
    kreis = rundgang.automatik("en")["heizkreise"][0]
    assert kreis["begruendung"].startswith("Sun")
    assert [r["name"] for r in kreis["kennwerte"]["raeume"]] == [
        "Living room",
        "Kitchen",
        "Bathroom",
    ]


def test_die_englischen_bilder_haben_die_masse_der_deutschen(rundgang):
    """`README.en.md` zeigt sie an derselben Stelle wie das deutsche README."""
    from PIL import Image

    paare = [rundgang.ZIEL] + [
        rundgang.WURZEL / "assets" / f"reiter_{a['standbild']}.png"
        for a in rundgang.AUFTRITTE
        if "standbild" in a
    ]
    for deutsch in paare:
        englisch = rundgang.ziel(deutsch, "en")
        assert englisch.name.endswith(f"_en{deutsch.suffix}")
        assert englisch.exists(), (
            f"{englisch.name} fehlt – python tools/build_panel_rundgang.py --sprache en"
        )
        assert Image.open(englisch).size == Image.open(deutsch).size
