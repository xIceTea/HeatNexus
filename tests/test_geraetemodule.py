"""Ein Modul je Baureihe – und was der Zusammenbau daraus macht.

Geprüft wird, dass jede Datei im Ordner mitgezählt wird, dass kein
Funktionstyp doppelt vergeben ist und dass die Angaben zueinander passen.
"""

from __future__ import annotations

from pathlib import Path
import re

import pytest

from .conftest import load_standalone

ORDNER = Path(__file__).parent.parent / "custom_components" / "heatnexus" / "geraete"

# Bauteile, die das Schaubild zeichnen kann.
ARTEN = {
    "kessel",
    "puffer",
    "heizkreis",
    "wasser",
    "solar",
    "pumpenmodul",
    "hybridmanager",
    "heizstab",
}


@pytest.fixture(scope="module")
def geraete():
    """Die Gerätemodule kommen ohne Home Assistant aus."""
    return load_standalone("geraete")


def test_jede_datei_im_ordner_wird_mitgezaehlt(geraete):
    """Ein vergessenes Modul bliebe sonst still ohne Wirkung."""
    dateien = {p.stem for p in ORDNER.glob("*.py") if p.stem != "__init__"}
    dateien -= set(geraete.HILFSMODULE)
    gezaehlt = {m.__name__.rsplit(".", 1)[-1] for m in geraete.MODULE}
    assert dateien == gezaehlt


def test_kein_funktionstyp_ist_doppelt_vergeben(geraete):
    """Zwei Module auf derselben Nummer überschreiben einander im Zusammenbau."""
    typen = [m.FCT_TYPE for m in geraete.MODULE]
    assert len(typen) == len(set(typen))


def test_jedes_modul_nennt_die_gleichen_felder(geraete):
    """Der Zusammenbau greift auf jedes Feld zu, auch bei leeren Baureihen."""
    for modul in geraete.MODULE:
        for feld in geraete.PFLICHTFELDER:
            assert hasattr(modul, feld), f"{modul.__name__} ohne {feld}"
        assert isinstance(modul.ENTITAETEN, list)


def test_das_schaubild_kennt_jede_genannte_art(geraete):
    """Eine erfundene Art zeichnete das Schaubild als Ersatzbauteil."""
    assert set(geraete.SCHAUBILD_ARTEN.values()) <= ARTEN


def test_wer_eine_tabelle_fuehrt_traegt_auch_namen_und_rang(geraete):
    """Sonst stünde die Baureihe im Dashboard ohne Überschrift hinten."""
    for fct_type in geraete.ENTITAETEN:
        assert fct_type in geraete.MODELLE
        assert fct_type in geraete.RANG
        assert fct_type in geraete.SYMBOLE


def test_keine_kennung_steht_in_einer_tabelle_zweimal(geraete):
    """Eine Adresse darf mehrfach vorkommen, ihre Kennung nicht.

    Mehrere Tasten schreiben denselben Datenpunkt; erst der Zusatz trennt sie.
    """
    for fct_type, eintraege in geraete.ENTITAETEN.items():
        kennungen = [(e["oid"], e.get("key_suffix")) for e in eintraege]
        doppelt = {k for k in kennungen if kennungen.count(k) > 1}
        assert not doppelt, f"fctType {fct_type}: {sorted(doppelt)}"


def test_zusatzadressen_stehen_ohne_fuehrenden_schraegstrich(geraete):
    """Der Client hängt sie an das Präfix an; ein Strich zu viel bricht sie."""
    for eintraege in geraete.EXTRA_OIDS.values():
        assert all(not a.startswith("/") for a in eintraege)


def test_jede_zusatzadresse_der_waermepumpe_hat_einen_namen(geraete):
    """Gruppe 52 steht in keinem Menü; ohne Namen aus der Datenbank hieße der Wert nur nach der Adresse."""
    import json
    from pathlib import Path

    db = Path(__file__).parent.parent / "custom_components" / "heatnexus" / "device_db.json"
    namen = json.loads(db.read_text(encoding="utf-8"))["names"]
    for fct_type in (7, 26):
        assert geraete.EXTRA_OIDS[fct_type]
        assert all(gnmn in namen for gnmn in geraete.EXTRA_OIDS[fct_type]), fct_type


def test_das_puffermodul_zeigt_drehzahl_der_ladepumpe_und_kesselsollwert(geraete):
    """Beide stehen im Menü des Moduls, die Herstellerebenen führen sie nicht."""
    assert {"22/50", "1/7", "2/9"} <= set(geraete.EXTRA_OIDS[15])
    # Der Zustand aus `2/2` heißt schon „Pufferladepumpe“.
    assert geraete.NAMEN[15]["22/50"] == "Pufferladepumpe Drehzahl"


def test_der_logwin_fragt_die_istdrehzahl_des_saugzugs_ab(geraete):
    """Die Steuerung führt `23/89` in ihrer Datenpunktliste, aber in keinem Menü."""
    assert "23/89" in geraete.EXTRA_OIDS[10]


def test_zaehler_unter_den_zusatzadressen_sind_anzeigen(geraete):
    """Die Steuerung meldet Zählerstände ohne Schreibschutz; ohne Eintrag entstünde ein Eingabefeld."""
    import json

    db = Path(__file__).parent.parent / "custom_components" / "heatnexus" / "device_db.json"
    namen = json.loads(db.read_text(encoding="utf-8"))["names"]
    woerter = ("betriebsstunden", "anzahl starts", "wärmemenge", "energiemenge")
    fehlend = [
        f"{fct_type} {gnmn}"
        for fct_type, adressen in geraete.EXTRA_OIDS.items()
        for gnmn in adressen
        if any(wort in (namen.get(gnmn) or "").lower() for wort in woerter)
        and gnmn not in geraete.NUR_ANZEIGE.get(fct_type, ())
    ]
    assert not fehlend, fehlend


def test_schaltpunkte_nennen_ihren_funktionstyp(geraete):
    """Ohne ihn fände der Client die Funktion nicht, an der er rechnet."""
    typen = {m.FCT_TYPE for m in geraete.MODULE}
    for eintrag in geraete.SCHALTPUNKTE + geraete.VERBRAUCHER_ABSTAND:
        assert eintrag["fct_type"] in typen


def test_die_kesselart_gilt_nur_fuer_waermeerzeuger(geraete):
    """Ein Puffer mit Kesselart zeichnete das falsche Bauteil."""
    for fct_type in geraete.KESSELARTEN:
        assert geraete.SCHAUBILD_ARTEN.get(fct_type) == "kessel"


def test_uebersteuerte_namen_gehoeren_zu_einer_baureihe(geraete):
    """Ohne Funktionstyp gehört ein Name in die flache Tabelle des Clients."""
    typen = {m.FCT_TYPE for m in geraete.MODULE}
    for fct_type, namen in geraete.NAMEN.items():
        assert fct_type in typen
        assert all("/" in adresse for adresse in namen)


def test_jeder_gepflegte_name_hat_eine_eigene_fassung(geraete):
    """Ohne Fassung fiele eine fremde Sprache auf den Herstellernamen zurück, der doppelt ist."""
    import json
    from pathlib import Path

    ordner = Path(__file__).parent.parent / "custom_components" / "heatnexus" / "sprachen"
    for sprache in ("en", "nl"):
        buch = json.loads((ordner / f"{sprache}.json").read_text(encoding="utf-8"))
        fehlend = sorted(
            {name for namen in geraete.NAMEN.values() for name in namen.values()} - set(buch)
        )
        assert not fehlend, (sprache, fehlend)


def test_biowin_wiederholt_keinen_herstellernamen(geraete):
    """Ein gepflegter Name gleich dem Herstellernamen wäre doppelt; Korrekturen stehen in den Herstellerdaten."""
    import json
    from pathlib import Path

    db = Path(__file__).parent.parent / "custom_components" / "heatnexus" / "device_db.json"
    hersteller = json.loads(db.read_text(encoding="utf-8"))["names"]
    doppelt = sorted(g for g, name in geraete.NAMEN[9].items() if hersteller.get(g) == name)
    assert not doppelt


def test_kein_modul_fuehrt_ein_unbekanntes_feld(geraete):
    """Ein Tippfehler im Feldnamen bliebe sonst ohne Wirkung und ohne Meldung."""
    erlaubt = set(geraete.PFLICHTFELDER) | set(geraete.KANNFELDER)
    for modul in geraete.MODULE:
        eigene = {n for n in vars(modul) if n.isupper()}
        assert eigene <= erlaubt, f"{modul.__name__}: {sorted(eigene - erlaubt)}"


def test_eingriffe_in_die_betriebswahl_sind_tasten(geraete):
    """Kaminkehrer (3) und Lagerraumbefüllung (7) starten per Taste; je eine Taste schreibt 1 zurück."""
    tasten = {
        e["key_suffix"]: e
        for e in geraete.ENTITAETEN[25]
        if e.get("oid") == "/9/75/0" and e.get("platform") == "button" and e.get("key_suffix")
    }
    assert {k: e["press_value"] for k, e in tasten.items()} == {
        "kaminkehrer": "3",
        "kaminkehrer_aus": "1",
        "befuellen": "7",
        "befuellen_aus": "1",
    }
    schalter = {
        e.get("key_suffix")
        for e in geraete.ENTITAETEN[25]
        if e.get("oid") == "/9/75/0" and e.get("platform") == "switch"
    }
    assert schalter == {"ein_aus"}


def test_rundinstrumente_nennen_nur_bekannte_schluessel(geraete):
    """Ein Tippfehler im Schlüssel ließe den Wert still aus dem Dashboard fallen."""
    kanonisch = load_standalone("kanonisch")
    bekannt = set(kanonisch.KANONISCH.values())
    for fct, zeilen in geraete.RUNDINSTRUMENTE.items():
        assert {s for s, _ in zeilen} <= bekannt, fct
        assert all(skala["min"] < skala["max"] for _, skala in zeilen), fct


def test_kessel_und_puffer_haben_zeigerinstrumente(geraete):
    assert [s for s, _ in geraete.RUNDINSTRUMENTE[25]] == ["boiler_temperature", "boiler_power"]
    assert [s for s, _ in geraete.RUNDINSTRUMENTE[16]] == ["buffer_top", "buffer_bottom"]


def test_hybridmanager_nennt_waermepreis_und_grenz_cop():
    """Interne Rechenwerte ohne Namen in Datenbank, App und Display; benannt nach Nachrechnung."""
    from custom_components.heatnexus.client.erkennung import name_override

    assert name_override(26, "54/3") == "Wärmepreis Pellets (ct/kWh)"
    assert name_override(26, "54/4") == "Grenz-COP"


def test_aerowin_evo_namen_nach_der_groesse_im_regler():
    """Herstellernamen, die die Größe falsch oder doppelt nennen, tragen einen eigenen Namen."""
    from custom_components.heatnexus.client.erkennung import name_override

    assert name_override(7, "52/0") == "Wärmeleistung"
    assert name_override(7, "52/5") == "Umwälzpumpe Stellwert"
    assert name_override(2, "51/104") == "WW-Normaltemperatur"
    assert name_override(14, "51/105") == "Comfort Modus Ende"
    assert name_override(14, "51/106") == "Comfort Modus aktivieren"


def test_namen_aus_der_touch_oberflaeche_fuer_gemeldete_punkte():
    """Die Anlagen melden diese Punkte; der Hersteller führt sie ohne Namen."""
    from custom_components.heatnexus.client.erkennung import name_override

    assert name_override(26, "54/44") == "SGR-Anforderung Einmalladung"
    assert name_override(27, "50/3") == "Betriebsart AeroWIN DELUXE"
    assert name_override(27, "50/59") == "Betriebswahl Grundzustand"


def test_aerowin_deluxe_zeigt_alarmcode_pv_eingang_cop_und_silentmode(geraete):
    """Die Anlage meldet alle vier in ihren Menüs; keine Herstellerebene führt sie."""
    assert {"2/0", "54/14", "52/39", "50/29"} <= set(geraete.EXTRA_OIDS[27])
    assert geraete.NAMEN[27]["50/29"] == "Zustand Silentmode"


def test_aerowin_deluxe_fuehrt_waerme_und_kuehlmenge_als_anzeige(geraete):
    """Beide Zähler kommen ohne Schreibschutz; als Zahlenfeld fehlten sie in der Statistik."""
    assert {"60/18", "60/19"} <= set(geraete.NUR_ANZEIGE[27])


def test_aerowin_deluxe_benennt_die_werte_der_e_heizung_eindeutig(geraete):
    """Die Herstellernamen gleichen den Werten der Wärmepumpe selbst."""
    namen = geraete.NAMEN[27]
    assert namen["56/6"] == "Betriebsphase E-Heizung"
    assert namen["59/77"] == "Vorlauftemperatur Soll E-Heizung"
    assert namen["56/29"] == "Betriebsstunden E-Heizung"
    assert namen["59/71"] == "Anzahl Starts E-Heizung"


def test_aerowin_deluxe_zeigt_die_strompreise_des_energy_pilot_nur_an(geraete):
    """Marktpreis, Kategorie und Tagesminimum schreibt nur der Stromtarif, keine Entität."""
    for adresse in ("59/102", "59/103", "59/104"):
        assert adresse in geraete.NUR_ANZEIGE[27]
        assert geraete.NAMEN[27][adresse]
    assert {"59/102", "59/104"} <= set(geraete.EXTRA_OIDS[27])
    assert geraete.TABELLEN["59/103"] == {0: "Niedrig", 1: "Mittel", 2: "Hoch"}
    kategorie = [e for e in geraete.ENTITAETEN[27] if e["oid"] == "/59/103/0"]
    assert kategorie == [
        {"oid": "/59/103/0", "name": "Preiskategorie", "platform": "enum_sensor", "enum": "59/103"}
    ]


def test_aerowin_deluxe_zeigt_energy_pilot_nur_wenn_er_aktiv_ist(geraete):
    """Ohne `60/5` entfallen die Einstellungen des Energy Pilot."""
    gruppe = ("59/92", "59/93", "59/95", "59/99", "59/111", "52/82", "52/83")
    for adresse in gruppe:
        assert geraete.BEDINGUNGEN[27][adresse] == [{"oid": "60/5", "ausser": ["0"]}]


@pytest.mark.parametrize("fct_type", [9, 10, 27])
def test_kessel_und_waermepumpe_lesen_die_waehrung_der_anlage(geraete, fct_type):
    """`20/107` Währung steht nur im Werksmenü der Anlage, in keiner Herstellerebene."""
    assert "20/107" in geraete.EXTRA_OIDS[fct_type]


@pytest.mark.parametrize("modul", ["biowin", "automatikkessel"])
def test_restlaufzeit_bis_messung_kaminkehrer(geraete, modul):
    """Der Touch zeigt `43/20` am Kaminkehrerdialog; keine Herstellerebene führt die Adresse."""
    baureihe = getattr(geraete, modul)
    assert "43/20" in baureihe.EXTRA_OIDS
    eintrag = next(e for e in baureihe.ENTITAETEN if e["oid"] == "/43/20/0")
    assert eintrag["name"] == "Restlaufzeit bis Messung Kaminkehrer"
    assert (eintrag["platform"], eintrag["unit"], eintrag["max"]) == ("sensor", "min", 15)


def test_purowin_liest_den_alarmcode_wie_der_biowin(geraete):
    """`2/0` Alarmcode meldet die Anlage im Menü, mit dem Namen des Herstellers."""
    assert "2/0" in geraete.purowin.EXTRA_OIDS
    eintrag = next(e for e in geraete.purowin.ENTITAETEN if e["oid"] == "/2/0/0")
    assert (eintrag["name"], eintrag["platform"], eintrag["max"]) == ("Alarmcode", "sensor", 65534)
    assert eintrag["category"] == "diagnostic"


def test_purowin_0_97_heisst_wie_am_touch(geraete):
    """Die Touch-Texte der PuroWIN nennen `0/97` „Anlage Sollwert Warmwasserbetrieb“."""
    eintrag = next(
        e for e in geraete.purowin.ENTITAETEN if e["oid"] == "/0/97/0" and "key_suffix" not in e
    )
    assert eintrag["name"] == geraete.purowin.NAMEN["0/97"] == "Anlage Sollwert Warmwasserbetrieb"
    # Die Adresse bleibt, damit vorhandene Entitäten nicht verwaisen.
    assert "0/97" in geraete.purowin.EXTRA_OIDS


def test_purowin_liest_0_97_nicht_als_alarmcode(geraete):
    """`0/97` ist ein Sollwert; kein Fehlertext liest die Adresse als Alarmcode."""
    assert not [
        e
        for e in geraete.purowin.ENTITAETEN
        if e["oid"] == "/0/97/0" and e["platform"] == "error_sensor"
    ]


def test_der_logwin_meldet_offene_tueren(geraete):
    """`46/65` Kesseltür = 1 heißt am Touch „Türen schließen“: Tür offen bei heißem Kessel."""
    assert "46/65" in geraete.EXTRA_OIDS[10]
    assert geraete.NAMEN[10]["46/65"] == "Türen schließen"
    # Der Kessel hat Brennraum- und Aschetür; „voordeur“ hieße Haustür.
    texte = load_standalone("texte")
    assert texte.eigene_fassung("nl", "Türen schließen") == "Deuren sluiten"


@pytest.mark.parametrize(("modul", "zaehler"), [("purowin", "39/93"), ("biowin", "20/63")])
def test_wartung_bestaetigen_wie_der_touch(geraete, modul, zaehler):
    """Der Touch-Dialog „Wartung“ der Serviceebene schreibt 3 an `39/100` Wartung."""
    taste = next(e for e in getattr(geraete, modul).ENTITAETEN if e["oid"] == "/39/100/0")
    assert (taste["platform"], taste["press_value"], taste["ebene"]) == ("button", "3", "service")
    assert taste["name"] == "Wartungsintervall neu starten"
    # Nur bei `40/28` Wartung Aus/Ein = Ein; danach beginnt die Laufzeit bis Wartung neu.
    assert taste["freigabe"] == {"40/28": ("1",)}
    assert zaehler in taste["nachlesen"]


@pytest.mark.parametrize(("modul", "fremd"), [("purowin", "20/"), ("biowin", "39/")])
def test_quittungen_lesen_nur_die_zaehler_der_baureihe(geraete, modul, fremd):
    """Die PuroWIN führt `39/91–93`, die BioWIN `20/61–63`; die anderen gibt es dort nicht."""
    eintraege = getattr(geraete, modul).ENTITAETEN
    tasten = [e for e in eintraege if e["oid"] in ("/39/94/0", "/39/100/0") and "nachlesen" in e]
    assert len(tasten) == 5
    for taste in tasten:
        assert not [a for a in taste.get("nachlesen", ()) if a.startswith(fremd)], taste["name"]


@pytest.mark.parametrize("modul", ["automatikkessel", "waermepumpe_direkt"])
def test_logwin_und_aerowin_haben_keine_wartungstaste(geraete, modul):
    assert not [e for e in getattr(geraete, modul).ENTITAETEN if e["oid"] == "/39/100/0"]


@pytest.mark.parametrize("fct_type", [9, 10])
def test_restlaufzeit_bis_messung_hat_einen_gepflegten_namen(geraete, fct_type):
    """Ohne Herstellernamen fiele eine fremde Sprache auf den deutschen Namen zurück."""
    assert geraete.NAMEN[fct_type]["43/20"] == "Restlaufzeit bis Messung Kaminkehrer"


def test_keine_zwei_tasten_eines_geraets_heissen_gleich(geraete):
    """`39/94` = 3 und `39/100` = 3 quittieren Verschiedenes; gleich benannt wären sie nicht zu trennen."""
    for modul in geraete.MODULE:
        namen = [e["name"] for e in modul.ENTITAETEN if e.get("platform") == "button"]
        assert len(namen) == len(set(namen)), modul.__name__


@pytest.mark.parametrize(
    ("fct_type", "adresse", "name"),
    [
        (9, "20/102", "Thermoelement Reserve"),
        (25, "20/102", "Aschetemperatur"),
        (9, "43/26", "Solltemperatur Brennkammer"),
        (9, "20/100", "EnergyHold Heizkreis"),
        (9, "20/101", "EnergyHold Warmwasser"),
        (9, "20/117", "EnergyHold Kaskadenstatus"),
        (9, "39/60", "Solltemperatur Kesselregler"),
        (9, "39/99", "Kaskade Kessel-Solltemperatur"),
        (9, "39/102", "Kaskade Wärmeanforderung"),
        (9, "39/111", "Spannung Analogeingang"),
        (9, "43/2", "Brennstoffmenge bis Hauptreinigung"),
        (9, "43/6", "Brennraum-Unterdruck bei Fehler"),
        (9, "39/77", "Zustand Saugzuführung"),
        (9, "43/8", "Soll-Brennstoffmenge"),
        (9, "43/9", "PWM Förderschnecke"),
        (9, "43/12", "Temperatur Brennkammer kompensiert"),
        (9, "43/13", "Fördermenge berechnet Minimum"),
        (9, "43/14", "Fördermenge berechnet Maximum"),
        (9, "43/15", "Brennstoffmenge Reinigung berechnet"),
        (9, "43/16", "Brennstoffmenge seit letzter Reinigung"),
        (9, "43/17", "Brennstoffmenge bis Reinigung"),
        (9, "43/33", "Anzahl Sonden"),
        (9, "43/52", "Anzahl Befüllungen Sonde 1"),
        (9, "43/59", "Anzahl Befüllungen Sonde 8"),
        (9, "43/68", "Fehlgeschlagene Befüllungen Sonde 1"),
        (9, "43/75", "Fehlgeschlagene Befüllungen Sonde 8"),
        (9, "43/93", "Netzfrequenz"),
        (10, "20/90", "NTC Reserve"),
        (10, "20/102", "Thermoelement Reserve"),
        (25, "43/100", "Wärmemengenzähler 16 Bit"),
        (25, "39/38", "Stokerschnecke Motorstrom"),
        (7, "51/15", "Abtaubedarfsankündigung"),
        (26, "54/42", "Stellgrad Pumpe"),
        (16, "20/123", "Verbraucher Sollwerte Puffer"),
    ],
)
def test_werte_ohne_herstellernamen_heissen_wie_in_windhagers_texten(
    geraete, fct_type, adresse, name
):
    """Die Gerätetabelle führt diese Adressen nicht; ohne Eintrag hießen sie nach ihrer Adresse."""
    assert geraete.NAMEN[fct_type][adresse] == name


def test_die_kompensierte_brennkammertemperatur_gilt_nicht_als_messwert(geraete):
    """Das Schaubild findet die Brennkammertemperatur am Namen; der bereinigte Wert gehört nicht dorthin."""
    from custom_components.heatnexus.schema.werte import BRENNKAMMER_IST

    assert not re.search(BRENNKAMMER_IST, geraete.NAMEN[9]["43/12"], re.IGNORECASE)


def test_der_zustand_der_bivalenz_hat_auswahltexte():
    """Die Herstellerdatei führt für `54/21` keine Tabelle; ohne eine wird es ein Zahlensensor."""
    from custom_components.heatnexus.device_db import get_enum

    assert get_enum("54/21")[2] == "Nur Wärmepumpe"
    assert get_enum("54/21", "en")[2] == "Heat pump only"
    assert len(get_enum("54/21", "nl")) == 5
