"""Die kuratierte Tabelle für den BioWIN – ohne einen BioWIN.

**Hier steht ein Sonderfall.** Alle anderen kuratierten Tabellen sind an der
echten Anlage entstanden; diese nicht, denn es ist keine da. Sie stützt sich
auf zwei voneinander unabhängige Quellen:

* die `overview`-Ebene, die Windhager in `parameterLayer.json` selbst für
  `default/9` führt und die als `layers["9"]["overview"]` in
  `device_db.json` landet,
* ein öffentliches BioWIN-II-Projekt, das an einer laufenden Anlage genau
  diese Adressen abfragt.

Was diese Tests halten, ist deshalb nicht „stimmt der Wert", sondern: **weicht
die Tabelle von den Quellen ab, fällt es auf.** Ohne das wäre sie eine
Behauptung, die niemand nachprüft, bis sich der erste BioWIN-Nutzer über leere
Zeilen wundert.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from .conftest import load_standalone

KOMPONENTE = Path(__file__).parent.parent / "custom_components" / "heatnexus"
FCT_BIOWIN = "9"
WERKZEUG = Path(__file__).resolve().parents[1] / "tools" / "build_device_db.py"
# Einträge der Tabelle, die nur über eine belegte Hebung des Generators in den
# Ebenen stehen. Wächst die Liste, braucht die neue Adresse einen Messbeleg.
AUS_HEBUNG: tuple[str, ...] = ("2/0",)
# Einträge, die nur das Menü der Anlage meldet und der Touch zeigt; sie stehen in `EXTRA_OIDS`.
AUS_MENUE: tuple[str, ...] = ("43/20",)


@pytest.fixture(scope="module")
def geraete():
    """Die Gerätemodule kommen ohne Home Assistant aus."""
    return load_standalone("geraete")


@pytest.fixture(scope="module")
def db():
    return json.loads((KOMPONENTE / "device_db.json").read_text(encoding="utf-8"))


def _adressen(eintraege) -> list[str]:
    """`/gn/mn/idx` -> `gn/mn`, die Form der Geräte-Datenbank."""
    adressen = []
    for eintrag in eintraege:
        teile = eintrag["oid"].strip("/").split("/")
        adressen.append(f"{teile[0]}/{teile[1]}")
    return adressen


def test_der_biowin_hat_ueberhaupt_eine_tabelle(geraete):
    """Ohne sie fiele der Kessel auf die reine Menü-Erkennung zurück."""
    assert geraete.ENTITAETEN.get(int(FCT_BIOWIN)), "fctType 9 ohne kuratierte Tabelle"


def test_jede_adresse_steht_in_der_geraete_datenbank(geraete, db):
    """Eine erfundene Adresse fiele hier auf, nicht erst an der Anlage."""
    adressen = set(_adressen(geraete.biowin.ENTITAETEN)) - set(AUS_MENUE)
    fehlend = sorted(a for a in adressen if a not in db["names"])
    assert fehlend == [], f"nicht in device_db.json: {fehlend}"


def test_die_tabelle_deckt_die_uebersicht_des_herstellers_ab(geraete, db):
    """Was Windhager selbst auf die Titelseite legt, muss vorkommen.

    Die `overview`-Ebene ist die Herstellerantwort auf „was gehört auf die
    Übersicht". Fehlt daraus etwas, ist die Tabelle unvollständig – und zwar
    nachweisbar, nicht nach Gefühl.
    """
    uebersicht = set(db["layers"][FCT_BIOWIN]["overview"])
    vorhanden = set(_adressen(geraete.biowin.ENTITAETEN))
    fehlend = sorted(uebersicht - vorhanden)
    assert fehlend == [], f"aus der Übersichtsebene nicht abgedeckt: {fehlend}"


def _hebungen_des_generators() -> set[str]:
    """Adressen, die der Generator selbst in die Ebenen des BioWIN hebt."""
    spec = importlib.util.spec_from_file_location("heatnexus_ebenenbau", WERKZEUG)
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    return {a for adressen in generator.UEBERSTEUERUNG[FCT_BIOWIN].values() for a in adressen}


def test_nichts_steht_darin_das_der_hersteller_nicht_nennt(geraete, db):
    """Die Gegenrichtung: keine Adresse ohne Beleg.

    Die Herstellerlisten sind um die Hebungen des Generators bereinigt, denn
    sonst läge deren Inhalt schon in `device_db.json`. Eine Adresse, die nur
    durch eine Hebung dazukam, muss dort mit Messbeleg stehen.
    """
    ebenen = db["layers"][FCT_BIOWIN]
    hebungen = _hebungen_des_generators()
    hersteller = set(ebenen["overview"]) | set(ebenen["info"]) | set(ebenen["operate"])
    hersteller -= hebungen
    # Was ausdrücklich auf der Serviceebene steht, belegt deren Herstellerliste.
    service = [e for e in geraete.biowin.ENTITAETEN if e.get("ebene") == "service"]
    hersteller |= set(_adressen(service)) & set(ebenen["service"])
    ueberzaehlig = set(_adressen(geraete.biowin.ENTITAETEN)) - hersteller - set(AUS_MENUE)
    assert sorted(ueberzaehlig - hebungen) == [], "weder Herstellerliste noch Hebung"
    assert sorted(ueberzaehlig) == sorted(AUS_HEBUNG), "Hebung ohne Eintrag in AUS_HEBUNG"


def test_die_wartungszaehler_sind_die_des_biowin(geraete):
    """Der häufigste Fehlgriff: die PuroWIN-Adressen übernehmen.

    BioWIN zählt unter `20/61..20/63`, PuroWIN unter `39/91..39/93`. Beide
    heißen „Laufzeit bis …". Wer sie verwechselt, bekommt an der einen Anlage
    leere Zeilen und an der anderen keine Wartungsansicht.
    """
    adressen = set(_adressen(geraete.biowin.ENTITAETEN))
    assert {"20/61", "20/62", "20/63"} <= adressen
    assert not adressen & {"39/91", "39/92", "39/93"}


def test_der_purowin_behaelt_seine_eigenen_zaehler(geraete):
    """Gegenprobe – die Trennung muss in beide Richtungen halten."""
    adressen = set(_adressen(geraete.purowin.ENTITAETEN))
    assert {"39/91", "39/92", "39/93"} <= adressen
    assert not adressen & {"20/61", "20/62", "20/63"}


def test_jeder_eintrag_nennt_eine_plattform(geraete):
    """Ohne Plattform legt der Client keine Entität an."""
    for eintrag in geraete.biowin.ENTITAETEN:
        assert eintrag.get("platform"), eintrag
        assert eintrag.get("name"), eintrag


def test_die_genannten_auswahltabellen_gibt_es(geraete, db):
    """`enum` zeigt auf eine Tabelle – zeigt sie ins Leere, bleibt die Zahl."""
    for eintrag in geraete.biowin.ENTITAETEN:
        if schluessel := eintrag.get("enum"):
            assert schluessel in db["enums"], f"{schluessel} fehlt in der Geräte-Datenbank"


def test_reinigung_bestaetigen_ist_je_arbeit_eine_taste(geraete):
    """`39/94` ruht auf 0, das die Anlage nicht als Wahl anbietet; eine Auswahl bliebe leer."""
    tasten = [e for e in geraete.biowin.ENTITAETEN if e["oid"] == "/39/94/0"]
    assert {e["platform"] for e in tasten} == {"button"}
    assert {e["press_value"] for e in tasten} == {"1", "2", "3", "4"}
    andere = [e for e in geraete.purowin.ENTITAETEN if e["oid"] == "/39/94/0"]

    def ohne_zaehler(eintraege):
        return [{k: v for k, v in e.items() if k != "nachlesen"} for e in eintraege]

    assert ohne_zaehler(tasten) == ohne_zaehler(andere)


def test_vorratsbehaelter_befuellt_ist_eine_taste(geraete):
    """`43/45` quittiert die Befüllung: schreibt 1, liest Befüllgrad und Zähler nach."""
    tasten = [e for e in geraete.biowin.ENTITAETEN if e["oid"] == "/43/45/0"]
    assert len(tasten) == 1, "genau eine Taste je Vorratsbehälter"
    taste = tasten[0]
    assert taste["platform"] == "button"
    assert taste["press_value"] == "1"
    assert taste["category"] == "config"
    assert set(taste["nachlesen"]) == {"23/100", "43/42"}
    # Bedienbar nur mit Tages- (1) oder Wochenbehälter (2), nicht mit Saugturbine (10–13).
    assert taste["freigabe"] == {"42/18": ("1", "2")}
    # Der Vorratsbehälter ist eine BioWIN-Eigenheit; der PuroWIN führt ihn nicht.
    assert not [e for e in geraete.purowin.ENTITAETEN if e["oid"] == "/43/45/0"]


def test_die_freigabe_des_vorratsbehaelters_folgt_dem_zufuehrsystem():
    freigabe = load_standalone("freigabe")
    regel, praefix = {"42/18": ("1", "2")}, "/1/60/0"
    for wert, erwartet in (("1", True), ("2", True), ("11", False), (None, False)):
        werte = {} if wert is None else {f"{praefix}/42/18/0": wert}
        assert freigabe.freigegeben(regel, praefix, werte) is erwartet, wert


def test_keine_adresse_steht_zweimal(geraete):
    """Zwei Entitäten auf derselben Adresse brauchten einen Namenszusatz."""
    adressen = _adressen(e for e in geraete.biowin.ENTITAETEN if not e.get("key_suffix"))
    doppelt = sorted({a for a in adressen if adressen.count(a) > 1})
    assert doppelt == [], f"doppelt: {doppelt}"


@pytest.fixture(scope="module")
def anlagen():
    """Metadaten zweier BioWIN-Anlagen, je Geräteklasse."""
    pfad = Path(__file__).parent / "daten" / "biowin_metadaten.json"
    return json.loads(pfad.read_text(encoding="utf-8"))["klassen"]


def _schreibbar(anlagen, adresse: str) -> bool:
    return any(klasse.get(adresse, {}).get("writeProt") is False for klasse in anlagen.values())


def test_jede_auswahl_nennt_ihre_texte(geraete, db):
    """Ohne `enum` zeigt die Entität die nackte Zahl."""
    for eintrag, adresse in zip(
        geraete.biowin.ENTITAETEN, _adressen(geraete.biowin.ENTITAETEN), strict=True
    ):
        if eintrag["platform"] in ("select", "enum_sensor") and adresse in db["enums"]:
            assert eintrag.get("enum") == adresse, adresse


def test_eine_auswahl_folgt_dem_schreibrecht_der_anlage(geraete, anlagen):
    """Was die Anlage verstellen lässt, ist eine Auswahl, sonst eine Anzeige."""
    for eintrag, adresse in zip(
        geraete.biowin.ENTITAETEN, _adressen(geraete.biowin.ENTITAETEN), strict=True
    ):
        if eintrag["platform"] not in ("select", "enum_sensor"):
            continue
        erwartet = "select" if _schreibbar(anlagen, adresse) else "enum_sensor"
        assert eintrag["platform"] == erwartet, adresse


def test_ein_zaehler_bleibt_anzeige_auch_wenn_er_schreibbar_ist(geraete, anlagen):
    """Ohne Tabelle entstünde aus einem schreibbaren Zähler ein Eingabefeld."""
    zaehler = {"2/80", "2/81", "20/63", "23/100", "23/103"}
    assert all(_schreibbar(anlagen, a) for a in zaehler)
    plattform = {
        adresse: eintrag["platform"]
        for eintrag, adresse in zip(
            geraete.biowin.ENTITAETEN, _adressen(geraete.biowin.ENTITAETEN), strict=True
        )
    }
    assert {plattform[a] for a in zaehler} == {"sensor"}


def _katalog_adressen() -> set[str]:
    """Adressen, die eine BioWIN-Funktion einer Testanlage im Katalog meldet."""
    adressen = set()
    for datei in (Path(__file__).parent / "daten" / "anlagen").glob("*.json"):
        for funktion in json.loads(datei.read_text(encoding="utf-8"))["funktionen"].values():
            if funktion.get("fct_type") == int(FCT_BIOWIN):
                adressen |= {
                    "/".join(oid.strip("/").split("/")[3:5]) for oid in funktion["datapoints"]
                }
    return adressen


def test_jede_adresse_meldet_eine_anlage_ausser_der_pumpe(geraete, anlagen):
    """`0/22` stammt nur aus der Übersicht von `default/9`; keine Anlage meldet sie.

    `43/45` meldet nur ein Kessel mit Tages- oder Wochenbehälter, im Katalog die BioWIN Hybrid.
    """
    gemeldet = set().union(*(set(klasse) for klasse in anlagen.values())) | _katalog_adressen()
    fehlend = sorted(set(_adressen(geraete.biowin.ENTITAETEN)) - gemeldet)
    assert fehlend == ["0/22"]


def test_der_alarmcode_steht_unter_diagnose(geraete):
    """Als Messwert stünde der Code in der Übersicht, ohne Text."""
    eintrag = next(e for e in geraete.biowin.ENTITAETEN if e["oid"] == "/2/0/0")
    assert eintrag["category"] == "diagnostic"


@pytest.mark.parametrize("adresse", ["58/12", "58/115"])
def test_kesselpumpe_und_mischer_stehen_auf_der_infoebene(db, adresse):
    """Das Schaubild braucht beide Werte; auf der Serviceebene würden sie nicht gelesen."""
    folge = load_standalone("client.gemeinsam").EBENENFOLGE
    ebenen = db["layers"][FCT_BIOWIN]
    assert next(ziel for liste, ziel in folge if adresse in ebenen.get(liste, [])) == "info"


def test_der_kesselmischer_heisst_nicht_wie_der_des_heizkreises(geraete):
    """Die Erklärung zum Mischer gilt dem Heizkreis; am Kessel regelt er etwas anderes."""
    assert geraete.NAMEN[int(FCT_BIOWIN)]["58/115"] == "Mischer Wärmeerzeuger"


def test_die_vorratsbehaelter_taste_hat_einen_gepflegten_namen(geraete):
    """Ohne ihn hieße die Taste auf Englisch und Niederländisch wie die Frage am Bediengerät."""
    assert geraete.NAMEN[int(FCT_BIOWIN)]["43/45"] == "Vorratsbehälter befüllt"


def test_menueadressen_werden_ergaenzt_abgefragt(geraete):
    """Ohne Eintrag in `EXTRA_OIDS` entstünde die Entität nicht; keine Herstellerebene führt sie."""
    assert set(AUS_MENUE) <= set(geraete.biowin.EXTRA_OIDS)
