"""Geräte-Datenbank: Namen, Enums und Ebenen-Listen je Funktionstyp."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

# Funktionstypen, die mindestens abgedeckt sein müssen
KOMPONENTE = Path(__file__).parent.parent / "custom_components" / "heatnexus"
FCT_HEIZKREIS = 14
FCT_PUFFER = 16
FCT_PUROWIN = 25
FCT_BIOWIN = 9
FCT_ZUSATZKESSEL = 10  # LogWIN und andere Automatikkessel


def test_names_resolve(device_db):
    assert device_db.get_name("0/0") == "Aussentemperatur"


def test_unknown_name_is_none(device_db):
    assert device_db.get_name("999/999") is None


def test_enum_keys_are_ints(device_db):
    enum = device_db.get_enum("3/50")
    assert enum
    assert all(isinstance(k, int) for k in enum)


# Die dreizehn Tabellen, die bis 1.5.0 zusätzlich von Hand in `const.ENUMS`
# standen. Sie sind dort entfernt worden – die Geräte-Datenbank muss sie also
# liefern, sonst stünden Betriebsphase, Betriebswahl und Brennstoff plötzlich
# als nackte Zahlen da.
FRUEHER_KURATIERT = (
    "2/1",
    "2/9",
    "2/59",
    "3/50",
    "20/15",
    "7/12",
    "14/19",
    "38/126",
    "38/127",
    "39/94",
    "43/34",
    "9/75",
    "39/76",
)


@pytest.mark.parametrize("gnmn", FRUEHER_KURATIERT)
def test_die_frueher_kuratierten_tabellen_kommen_aus_der_datenbank(device_db, gnmn):
    """Was aus `const.ENUMS` verschwunden ist, muss hier ankommen."""
    tabelle = device_db.get_enum(gnmn)
    assert tabelle, f"{gnmn} liefert keine Auswahlwerte mehr"
    assert all(isinstance(k, int) for k in tabelle)
    assert all(v.strip() for v in tabelle.values())


def test_enum_texte_tragen_keine_leerzeichen(device_db):
    """In der Herstellerdatei hängt an einzelnen Texten ein Leerzeichen.

    `39/76` „Fehler Vorratsbehälter " ist der bekannte Fall. Als Zustand einer
    Entität wäre das sichtbar, und ein Vergleich in einer Automation ginge
    daneben, ohne dass jemand sieht warum.
    """
    for wert in device_db.get_enum("39/76").values():
        assert wert == wert.strip(), repr(wert)


def test_die_kuratierte_tabelle_wiederholt_die_erzeugte_nicht():
    """`const.ENUMS` ist für Abweichungen da, nicht für Kopien.

    Bis 1.5.0 standen dort dreizehn Tabellen, die Wort für Wort schon in der
    Geräte-Datenbank standen. Zwei Quellen für dieselbe Auskunft laufen
    auseinander; welche dann gilt, sieht man dem Code nicht an. Wer hier
    einträgt, muss also wirklich abweichen.
    """
    import json
    from pathlib import Path

    from .conftest import load_standalone

    wurzel = Path(__file__).parent.parent / "custom_components" / "heatnexus"
    const = load_standalone("const")
    erzeugt = json.loads((wurzel / "device_db.json").read_text(encoding="utf-8"))["enums"]

    doppelt = [
        schluessel
        for schluessel, tabelle in const.ENUMS.items()
        if tabelle == {int(k): str(v).strip() for k, v in (erzeugt.get(schluessel) or {}).items()}
    ]
    assert doppelt == [], f"identisch zur Geräte-Datenbank, gehört gelöscht: {doppelt}"


@pytest.mark.parametrize(
    "fct", [FCT_HEIZKREIS, FCT_PUFFER, FCT_PUROWIN, FCT_BIOWIN, FCT_ZUSATZKESSEL]
)
def test_layers_present(device_db, fct):
    layers = device_db.get_layers(fct)
    assert layers, f"Funktionstyp {fct} fehlt in der Geräte-DB"
    assert layers.get("info"), f"Funktionstyp {fct} ohne Infoebene"


def test_layer_entries_are_gn_mn(device_db):
    for gnmn in device_db.get_layers(FCT_PUROWIN)["operate"]:
        gn, _, mn = gnmn.partition("/")
        assert gn.isdigit() and mn.isdigit(), gnmn


# ---------------------------------------------------------------------------
# Erzeugte Referenz
#
# `docs/_includes/DATAPOINTS.md` und `docs/_includes/ENUMS.md` werden aus `device_db.json` erzeugt.
# Ohne diesen Test fällt niemandem auf, dass sie nach einem neuen Datenbestand
# veraltet sind – und eine veraltete Referenz ist schlimmer als keine.
# ---------------------------------------------------------------------------
def test_datenpunkt_referenz_ist_aktuell():
    import importlib.util
    import json
    from pathlib import Path

    wurzel = Path(__file__).parent.parent
    pfad = wurzel / "tools" / "build_datenpunkte_doku.py"
    spec = importlib.util.spec_from_file_location("doku", pfad)
    doku = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(doku)

    db = json.loads(doku.DB.read_text(encoding="utf-8"))
    for ziel, erzeugt in (
        (doku.ZIEL_DATENPUNKTE, doku.datenpunkte(db)),
        (doku.ZIEL_ENUMS, doku.enums(db)),
    ):
        assert ziel.exists(), f"{ziel.name} fehlt"
        assert ziel.read_text(encoding="utf-8") == erzeugt, (
            f"{ziel.name} passt nicht zur Geräte-Datenbank. "
            "Abhilfe: python tools/build_datenpunkte_doku.py"
        )


def test_jeder_funktionstyp_hat_einen_namen():
    """Ein Funktionstyp ohne Namen steht als „unbekannt" in der Referenz."""
    import importlib.util
    import json
    from pathlib import Path

    pfad = Path(__file__).parent.parent / "tools" / "build_datenpunkte_doku.py"
    spec = importlib.util.spec_from_file_location("doku", pfad)
    doku = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(doku)

    db = json.loads(doku.DB.read_text(encoding="utf-8"))
    ohne = sorted(set(db["layers"]) - set(doku.FUNKTIONEN), key=int)
    assert not ohne, f"Funktionstypen ohne Namen: {ohne}"


@pytest.mark.parametrize("fct", [FCT_BIOWIN, FCT_ZUSATZKESSEL])
def test_die_betriebswahl_des_kessels_bleibt_auf_der_werksebene(device_db, fct):
    """Der Hersteller bietet `9/75` an BioWIN und LogWIN nicht an; ihre Werte folgen dort nicht der Tabelle."""
    ebenen = device_db.get_layers(fct)

    assert all("9/75" not in adressen for adressen in ebenen.values())
    assert "2/0" in ebenen["info"]


@pytest.mark.parametrize(
    ("sprache", "text"),
    [("de", "Grundeinstellungen"), ("en", "Basic settings"), ("nl", "Basisinstellingen")],
)
def test_betriebswahl_8_heisst_grundeinstellungen(device_db, sprache, text):
    """Der Touch schreibt `9/75` = 8 nach dem Dialog „Einstellungen“ für geschultes Servicepersonal."""
    assert device_db.get_enum("9/75", sprache)[8] == text


def test_die_erzeugte_datei_fuehrt_keine_leerzeichen_am_rand():
    """Die Herstellerdateien hängen an manche Auswahltexte Leerzeichen; der Generator nimmt sie ab."""
    db = json.loads((KOMPONENTE / "device_db.json").read_text(encoding="utf-8"))
    tabellen = [db["enums"], *(inhalt["enums"] for inhalt in db["sprachen"].values())]
    mit_rand = [
        v for t in tabellen for werte in t.values() for v in werte.values() if v != v.strip()
    ]
    assert mit_rand == []


def test_objekt_datenpunkte_je_funktionstyp(device_db):
    """Der Hersteller nennt die Programme 1–3 des Infinity-Heizkreises als Objekte."""
    objekte = device_db.get_objekte(1)
    assert {"3/61", "3/62", "3/63"} <= objekte


def test_das_invertierte_steuersignal_steht_in_eigener_gruppe(device_db):
    """Der Hersteller führt `63/2` am Infinity-Heizkreis in einem eigenen Bereich."""
    gruppen = device_db.get_layers(1)["groups"]
    assert gruppen["Steuersignal invertiert"] == ["63/2"]
    assert "63/2" not in gruppen["Modulfunktionen"]


def test_ruecksetzwert_des_brennstoffzaehlers(device_db):
    assert device_db.get_ruecksetzwerte(FCT_BIOWIN) == {"23/100": "0.00"}
    assert device_db.get_ruecksetzwerte(FCT_PUROWIN) == {}


def test_neustart_merkmal_je_funktionstyp(device_db):
    assert "42/18" in device_db.get_neustart(FCT_BIOWIN)
    assert device_db.get_neustart(FCT_PUFFER) == frozenset()


def test_englische_namen_aus_der_herstellerdatei(device_db):
    assert device_db.get_name("0/0", "en") == "Outside temperature"
    assert device_db.get_name("0/0", "de") == device_db.get_name("0/0")


def test_englische_auswahltexte_aus_der_herstellerdatei(device_db):
    enum = device_db.get_enum("9/75", "en")
    assert enum and enum[1] == "On"


def test_sprache_ohne_tabelle_liefert_nichts(device_db):
    assert device_db.get_name("0/0", "fr") is None
    assert device_db.get_enum("9/75", "fr") is None


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_jeder_name_und_auswahltext_hat_eine_fassung_in_der_sprache(device_db, sprache):
    """Fehlt der Herstellertext, füllt `tools/datenpunktnamen.json` die Lücke."""
    db = device_db._db()
    namen = sorted(g for g in db["names"] if not device_db.get_name(g, sprache))
    auswahl = sorted(
        f"{g}={wert}"
        for g, tabelle in db["enums"].items()
        for wert in tabelle
        if wert not in (db["sprachen"][sprache]["enums"].get(g) or {})
    )
    assert (namen, auswahl) == ([], [])


def test_vorratsbehaelter_heisst_auf_niederlaendisch_nach_dem_brennstoff(device_db):
    """Die Herstellertabelle nennt den Pelletbehälter wie das Wasserreservoir der Notkühlung."""
    assert device_db.get_name("43/42", "nl") == "Vulniveau brandstofreservoir"
    assert device_db.get_name("43/45", "nl") == "Brandstofreservoir gevuld?"
