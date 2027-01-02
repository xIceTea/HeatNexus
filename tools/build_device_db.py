#!/usr/bin/env python3
"""Geräte-Datenbank aus den offiziellen Windhager-Parameterdateien erzeugen.

Die Dateien liegen öffentlich bereit und werden bei Bedarf geladen:

    de-parameters.json      Datenpunktnamen, Enum-Texte, Störungstexte
    de-oem-parameters.json  Datenpunktnamen der Werksebene
    en-parameters.json      englische Namen, Enum- und Störungstexte als Rückfall
    parameterLayer.json     Zuordnung der Datenpunkte zu den Bedienebenen

Fehlt dem Hersteller ein fremdsprachiger Name, füllt `tools/datenpunktnamen.json`
die Lücke. Dort steht je Adresse der deutsche Name, auf den sich die Übersetzung
bezieht; ändert der Hersteller ihn, bleibt die Übersetzung draußen.
`tools/herstellerdaten_korrekturen.json` ersetzt fremdsprachige Herstellertexte mit
Tippfehlern oder englischen Resten; je Eintrag Herstellertext und eigene Fassung.

Dazu kommt mit `--abhilfe` eine JSON-Datei mit den Abhilfetexten der
Störungstabellen aus Windhagers Bedienungsanleitungen. Sie füllt das Feld
`behebung` der deutschen Störungstexte; `info` bleibt der Herstellertext. Die
Fassungen der Fremdsprachen stehen in `tools/abhilfe_sprachen.json` unter dem
deutschen Text; ändert er sich, bleibt die Übersetzung draußen.

Ergebnis sind diese Dateien der Integration:

    custom_components/heatnexus/device_db.json
    custom_components/heatnexus/error_texts_de.json
    custom_components/heatnexus/error_texts_en.json

Aufruf:

    python tools/build_device_db.py               # Dateien laden und erzeugen
    python tools/build_device_db.py --quelle ORDNER  # aus vorhandenen Dateien

**`--geraetetexte` nicht vergessen.** Gut die Hälfte der Datenpunktnamen steht
nicht in den Parameterdateien, sondern in `VarIdentTexte_de.xml` der Anlage –
ohne die Datei schrumpft die Datenbank von 2875 auf 1351 Namen, und der Rest
heißt dann nur noch „20-127". Die XML liegt auf jeder Anlage unter
`http://<IP>/res/xml/` und ist ohne Anmeldung lesbar; sie ist firmwareweit
gleich, ein Abzug von irgendeiner Anlage genügt also.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

BASIS = "https://connect-api.windhager.com/config"
DATEIEN = ("de-parameters.json", "de-oem-parameters.json", "parameterLayer.json")
# Fremdsprachen für Steuerungen, die ihr Textwerk nicht ausliefern.
FREMDSPRACHEN = ("en", "nl")
EBENEN = ("overview", "info", "operate", "service", "oem")
REPO = Path(__file__).resolve().parent.parent
ZIEL = REPO / "custom_components" / "heatnexus"
EIGENE_NAMEN = Path(__file__).resolve().parent / "datenpunktnamen.json"
KORREKTUREN = Path(__file__).resolve().parent / "herstellerdaten_korrekturen.json"
# Fehler in den Anleitungen: je Code Paare aus deren Wortlaut und eigener Fassung.
ABHILFE_KORREKTUREN = Path(__file__).resolve().parent / "abhilfe_korrekturen.json"
ABHILFE_SPRACHEN = Path(__file__).resolve().parent / "abhilfe_sprachen.json"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def lade(name: str, quelle: Path | None) -> dict:
    """Eine Parameterdatei aus dem Ordner oder von Windhager laden."""
    if quelle:
        pfad = quelle / name
        print(f"  lese {pfad}")
        return json.loads(pfad.read_text(encoding="utf-8"))
    url = f"{BASIS}/{name}"
    print(f"  lade {url}")
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def sammle_namen(parameter: dict, oem: dict, geraetetexte: Path | None = None) -> dict[str, str]:
    """Datenpunktnamen aus allen verfügbaren Listen zusammenführen.

    Reihenfolge nach Verlässlichkeit: die Bezeichnungen aus der Gerätedatei
    (falls vorhanden) füllen Lücken, die Werksliste ergänzt die Fachparameter,
    die reguläre Liste hat Vorrang – dort stehen die Namen, die auch am
    Bedienteil erscheinen.
    """
    namen: dict[str, str] = {}
    if geraetetexte and geraetetexte.exists():
        _uebernehmen(namen, lade_geraetetexte(geraetetexte))
    _uebernehmen(namen, oem.get("oids_oem", {}))
    _uebernehmen(namen, parameter.get("oids", {}))
    return namen


def _uebernehmen(namen: dict[str, str], quelle: dict) -> None:
    """Namen einer Liste übernehmen; leere Einträge übergehen.

    Die verlässlichere Liste hat Vorrang, aber nur dort, wo sie etwas sagt.
    Einige Adressen führt sie ohne Namen, während eine nachrangige Liste einen
    brauchbaren trägt.
    """
    for adresse, text in quelle.items():
        if isinstance(text, str) and text.strip():
            namen[adresse] = text.strip()


# Werte, die Geräte melden, die keine Tabelle des Herstellers nennt. `9/75` Betriebswahl = 8 schreibt
# der Touch nach dem Dialog „Einstellungen“; der Text kommt von `2/59` Betriebsart = 16 Grundeinstellungen.
ENUM_ERGAENZUNG: dict[str, dict[str, tuple[str, str]]] = {"9/75": {"8": ("2/59", "16")}}


# Werte, die die Tabelle mit dem Text eines anderen Werts benennt. `2/9 = 8` ist der Stillstand
# an der Heizgrenze: Text des Herstellers `EmStrId_STANDBY_HEATING_LIMIT`, nl ausgeschrieben.
ENUM_PRAEZISIERUNG: dict[str, dict[str, dict[str, str]]] = {
    "2/9": {
        "8": {
            "de": "Standby Heizgrenze",
            "en": "Stand-by heating limit",
            "nl": "Standby verwarmingsgrens",
        }
    },
    # Der Hersteller nummeriert nur. Die Nummern sind die Betriebszustände des SG-Ready-Labels.
    "54/49": {
        "1": {"de": "Sperre", "en": "Blocked", "nl": "Blokkering"},
        "2": {"de": "Normalbetrieb", "en": "Normal operation", "nl": "Normaal bedrijf"},
        "3": {
            "de": "Einschaltempfehlung",
            "en": "Switch-on recommendation",
            "nl": "Inschakeladvies",
        },
        "4": {"de": "Einschaltbefehl", "en": "Switch-on command", "nl": "Inschakelcommando"},
    },
    # Der Hersteller nummeriert nur. Die Texte stehen in der Anleitung der Infinity PLUS, Abschnitt Solar.
    "58/86": {
        "1": {"de": "Pufferbeladung", "en": "Buffer charging", "nl": "Bufferlading"},
        "2": {"de": "Warmwasserbeladung", "en": "DHW charging", "nl": "Warmwaterlading"},
        "3": {
            "de": "Pufferbeladung mit Umschaltung für Pufferschnellladung",
            "en": "Buffer charging with switching for fast buffer charging",
            "nl": "Bufferlading met omschakeling voor snelle bufferlading",
        },
        "4": {
            "de": "Pufferbeladung mit Umschaltung für Warmwasserbeladung",
            "en": "Buffer charging with switching for DHW charging",
            "nl": "Bufferlading met omschakeling voor warmwaterlading",
        },
        "5": {
            "de": "Pufferbeladung mit Umschaltungen für Pufferschnellladung und Warmwasserbeladung",
            "en": "Buffer charging with switching for fast buffer charging and DHW charging",
            "nl": "Bufferlading met omschakeling voor snelle bufferlading en warmwaterlading",
        },
    },
    # Die Werksliste nennt die Bedeutung im Namen: „Einstellung WA 0-10V (0 Temperatur, 1 Leistung, 2 Aus)“.
    "20/106": {
        "0": {"de": "Temperatur", "en": "Temperature", "nl": "Temperatuur"},
        "1": {"de": "Leistung", "en": "Power", "nl": "Vermogen"},
        "2": {"de": "Aus", "en": "Off", "nl": "Uit"},
    },
}


# Auswahltexte für Adressen, zu denen der Hersteller keine Tabelle führt. Ohne Tabelle
# legt die Erkennung einen Zahlensensor an.
EIGENE_ENUMS: dict[str, dict[str, dict[str, str]]] = {
    "54/21": {
        "0": {"de": "Keiner", "en": "None", "nl": "Geen"},
        "1": {
            "de": "Wechsel zur Wärmepumpe",
            "en": "Switching to heat pump",
            "nl": "Wisselen naar warmtepomp",
        },
        "2": {"de": "Nur Wärmepumpe", "en": "Heat pump only", "nl": "Alleen warmtepomp"},
        "3": {"de": "Beide", "en": "Both", "nl": "Beide"},
        "4": {
            "de": "Nur BioWIN oder E-Heizung",
            "en": "BioWIN or e-heater only",
            "nl": "Alleen BioWIN of E-verwarming",
        },
    },
}


def sammle_enums(parameter: dict, sprache: str = "de") -> dict[str, dict]:
    """Enum-Tabellen der Datei samt `ENUM_ERGAENZUNG`, `ENUM_PRAEZISIERUNG` und `EIGENE_ENUMS`."""
    enums = {
        k: {w: t.strip() if isinstance(t, str) else t for w, t in v.items()}
        for k, v in parameter.get("enums", {}).items()
        if isinstance(v, dict)
    }
    for adresse, werte in ENUM_ERGAENZUNG.items():
        for wert, (quelle, quellwert) in werte.items():
            text = (enums.get(quelle) or {}).get(quellwert)
            if adresse in enums and wert not in enums[adresse] and text:
                enums[adresse][wert] = text
    for adresse, werte in ENUM_PRAEZISIERUNG.items():
        for wert, texte in werte.items():
            if wert in enums.get(adresse, {}) and sprache in texte:
                enums[adresse][wert] = texte[sprache]
    for adresse, werte in EIGENE_ENUMS.items():
        if adresse not in enums:
            enums[adresse] = {wert: texte[sprache] for wert, texte in werte.items()}
    return enums


def sammle_sprache(parameter: dict, geraetetexte: dict[str, str], sprache: str) -> dict[str, dict]:
    """Namen und Enum-Texte einer Fremdsprache, nach derselben Regel wie Deutsch."""
    namen: dict[str, str] = {}
    _uebernehmen(namen, geraetetexte)
    _uebernehmen(namen, parameter.get("oids", {}))
    return {"names": namen, "enums": sammle_enums(parameter, sprache)}


def ergaenze_eigene_namen(
    namen: dict[str, str], sprachen: dict[str, dict], eigene: dict[str, dict[str, str]]
) -> tuple[dict[str, int], list[str]]:
    """Lücken der Fremdsprachen mit der eigenen Übersetzung füllen.

    Der Herstellertext geht vor. Passt der deutsche Bezug nicht mehr, gilt der Eintrag als veraltet.
    """
    ergaenzt = dict.fromkeys(sprachen, 0)
    veraltet = []
    for adresse, fassungen in eigene.items():
        if namen.get(adresse) != fassungen.get("de"):
            veraltet.append(adresse)
            continue
        for sprache, inhalt in sprachen.items():
            if (text := fassungen.get(sprache)) and adresse not in inhalt["names"]:
                inhalt["names"][adresse] = text
                ergaenzt[sprache] += 1
    return ergaenzt, veraltet


def _korrigieren(
    tabelle: dict, schluessel: str, paar: list[str], beschreibung: str, ergebnis
) -> None:
    hersteller, eigen = paar
    if str(tabelle.get(schluessel, "")).strip() != hersteller:
        ergebnis[1].append(beschreibung)
        return
    tabelle[schluessel] = eigen
    ergebnis[0] += 1


def korrigiere_herstellertexte(
    sprachen: dict[str, dict], korrekturen: dict[str, dict]
) -> tuple[dict[str, int], list[str]]:
    """Fehlerhafte Herstellertexte einer Fremdsprache durch die eigene Fassung ersetzen.

    Ersetzt wird nur, solange der Hersteller noch den genannten Text liefert; sonst gilt die Korrektur als veraltet.
    """
    geaendert: dict[str, int] = {}
    veraltet: list[str] = []
    for sprache, art in korrekturen.items():
        inhalt = sprachen.get(sprache, {"names": {}, "enums": {}})
        ergebnis = [0, veraltet]
        for adresse, paar in art.get("names", {}).items():
            _korrigieren(inhalt["names"], adresse, paar, f"{sprache} {adresse}", ergebnis)
        for adresse, werte in art.get("enums", {}).items():
            tabelle = inhalt["enums"].setdefault(adresse, {})
            for wert, paar in werte.items():
                _korrigieren(tabelle, wert, paar, f"{sprache} {adresse}={wert}", ergebnis)
        geaendert[sprache] = ergebnis[0]
    return geaendert, veraltet


def geraetetexte_fuer(deutsch: Path | None, sprache: str) -> Path | None:
    """Die Gerätedatei einer Sprache neben der deutschen, sofern vorhanden."""
    if deutsch is None or not deutsch.name.endswith("_de.xml"):
        return None
    pfad = deutsch.with_name(deutsch.name[: -len("_de.xml")] + f"_{sprache}.xml")
    return pfad if pfad.exists() else None


def lade_geraetetexte(pfad: Path) -> dict[str, str]:
    """Namen aus einer Gerätedatei (VarIdentTexte) einlesen.

    Die Steuerungen führen die Klartextnamen aller Datenpunkte als XML mit
    sich. Sie deckt auch Adressen ab, die in den Parameterlisten fehlen.
    """
    wurzel = ET.parse(pfad).getroot()
    namen: dict[str, str] = {}
    for gruppe in wurzel:
        for eintrag in gruppe:
            text = (eintrag.text or "").strip()
            if text:
                namen[f"{gruppe.get('id')}/{eintrag.get('id')}"] = text
    return namen


def _adressen(eintraege) -> list[str]:
    """Datenpunktadressen einer Ebene einsammeln.

    Eine Ebene enthält entweder einzelne Datenpunkte oder Gruppen mit einem
    Namen und den enthaltenen Datenpunkten.
    """
    return [eintrag["oid"] for eintrag in _eintraege(eintraege)]


def _bedingungen(eintraege) -> dict[str, list[dict]]:
    """Sichtbarkeitsbedingungen einsammeln: Adresse -> Bedingungen.

    Die Herstellerdatei vermerkt an einzelnen Datenpunkten, von welcher
    Einstellung sie abhängen. Ein Pumpenmodul ohne Pumpensteuerung führt seine
    Drehzahl zwar, meldet aber dauerhaft null.
    """
    ergebnis: dict[str, list[dict]] = {}
    for eintrag in eintraege or []:
        if not isinstance(eintrag, dict):
            continue
        adresse, bedingung = eintrag.get("oid"), eintrag.get("condition")
        if adresse and isinstance(bedingung, dict):
            for satz in _bedingungssaetze(bedingung):
                if satz not in ergebnis.setdefault(adresse, []):
                    ergebnis[adresse].append(satz)
        for adr, saetze in _bedingungen(eintrag.get("parameters")).items():
            for satz in saetze:
                if satz not in ergebnis.setdefault(adr, []):
                    ergebnis[adr].append(satz)
    return ergebnis


def _bedingungssaetze(bedingung: dict) -> list[dict]:
    """Eine Bedingung in Paare aus Adresse und erlaubten Werten auflösen.

    Zwei Formen kommen vor: eine einzelne Bedingung und `or-condition` mit
    einer Liste von Paaren. Die Oder-Form wird zu mehreren Sätzen, von denen
    einer zutreffen muss.
    """
    if bedingung.get("type") == "or-condition":
        saetze = []
        for teil in bedingung.get("conditions") or []:
            if isinstance(teil, list) and len(teil) == 2:
                saetze.append({"oid": teil[0], "values": [str(v) for v in teil[1]]})
            elif isinstance(teil, dict) and teil.get("oid"):
                saetze.append(
                    {"oid": teil["oid"], "values": [str(v) for v in teil.get("values") or []]}
                )
        return saetze
    if bedingung.get("oid"):
        return [
            {"oid": bedingung["oid"], "values": [str(v) for v in bedingung.get("values") or []]}
        ]
    return []


def _eintraege(eintraege):
    """Jeden Datenpunkt-Eintrag einer Ebene liefern, auch aus Gruppen."""
    for eintrag in eintraege or []:
        if not isinstance(eintrag, dict):
            continue
        if eintrag.get("oid"):
            yield eintrag
        yield from _eintraege(eintrag.get("parameters"))


def _merkmale(eintraege, ziel: dict) -> None:
    """Objekt-Endpunkt, Rücksetzwert und Neustart je Adresse übernehmen."""
    for eintrag in _eintraege(eintraege):
        adresse = eintrag["oid"]
        if eintrag.get("endpoint") == "object" and adresse not in ziel.get("objekte", []):
            ziel.setdefault("objekte", []).append(adresse)
        if eintrag.get("type") == "reset" and eintrag.get("reset") is not None:
            ziel.setdefault("ruecksetzen", {})[adresse] = str(eintrag["reset"])
        if eintrag.get("restart") and adresse not in ziel.get("neustart", []):
            ziel.setdefault("neustart", []).append(adresse)


# Gruppen, die die Herstellerliste mit einem Schlüssel statt einer Text-ID führt,
# zugeordnet zur Text-ID gleichen Inhalts aus denselben Dateien. Ein Schlüssel
# ohne Text-ID ergibt keine Gruppe, sonst erschiene er als Name einer Entität.
GRUPPEN_TEXT_ID = {
    "boiler_temperatures": "EmStrId_BOILER_TEMPERATURE",
    "hot_water_load": "EmStrId_DHW_LOAD",
    "lon_system_data": "EmStrId_LON_SYSTEM_DATA",
    "module_functions": "EmStrId_MODULE_FUNCTIONS",
    "puffer_loading_pump": "EmStrId_BUFFER_LOADING_PUMP",
    "puffer_temperatures": "EmStrId_BUFFER_TEMPERATURES",
    "pump_supplementary_boiler": "EmStrId_PUMP_FOR_ZSK",
    "stratified_charge": "EmStrId_STRATIFIED_LOADING",
    "supplementary_boiler": "EmStrId_PEAK_LOAD_BOILER_ZSK",
    "switch_valve": "EmStrId_SWITCHING_VALVE",
    "switches_puffer_temperatures": "EmStrId_SWITCH_BUFFER_TEMP",
    "system_configuration": "EmStrId_SYSTEM_CONFIGURATION",
}


def _gruppentext(schluessel: str, texte: dict) -> str | None:
    """Klartext einer Gruppe, oder None, wenn der Hersteller keinen führt."""
    return texte.get(GRUPPEN_TEXT_ID.get(schluessel, schluessel))


def _gruppen(eintraege, texte: dict) -> dict[str, list[str]]:
    """Benannte Gruppen einer Ebene: Klartext -> Datenpunkte."""
    ergebnis: dict[str, list[str]] = {}
    for eintrag in eintraege or []:
        if not isinstance(eintrag, dict) or not eintrag.get("group_name"):
            continue
        name = _gruppentext(eintrag["group_name"], texte)
        if name is None:
            continue
        adressen = _adressen(eintrag.get("parameters"))
        if adressen:
            ergebnis.setdefault(name, []).extend(
                a for a in adressen if a not in ergebnis.get(name, [])
            )
    return ergebnis


# Datenpunkte, die die Anlagen liefern, die aber in **keiner** Ebenenliste des
# Herstellers stehen. Ohne Eintrag zählen sie als Werksebene und sind damit
# unsichtbar, solange die niemand einschaltet – auch dann, wenn es sich um
# gewöhnliche Messwerte handelt.
#
# Jede Zeile ist an einer Anlage gemessen, nicht geraten. Beleg ist der
# vollständige Abzug beider Anlagen (`tools/heatnexus_probe.py`, PuroWIN mit
# 518 Datenpunkten); wo die Bedienungsanleitung denselben Parameter nennt,
# steht ihr Wertebereich daneben und stimmt mit dem der Anlage überein.
#
# Für Baureihen ohne eigenen Abzug gilt derselbe Maßstab: Beleg ist ein
# Datenpunktkatalog, der an einer laufenden Anlage dieser Baureihe erhoben
# wurde. Aus einer Anleitung abgeleitete oder aus einer anderen Baureihe
# übertragene Adressen zählen nicht.
#
# Neue Zeilen nur mit Messbeleg. Der Rest gehört auf die Werksebene.
UEBERSTEUERUNG: dict[str, dict[str, list[str]]] = {
    # Kaskade: Sollwerte und Schaltzustände des Zusatzkessels
    "4": {
        "info": ["1/7", "1/22", "1/100", "22/65"],
        "service": ["10/31"],
    },
    # Automatik-/Zusatzkessel (LogWIN)
    "10": {
        # `9/75` bleibt auf der Werksebene: Der Hersteller führt sie für diesen
        # Funktionstyp in keiner Ebene.
        # Der Alarmcode gehört zur Diagnose und steht ebenfalls in keiner Ebene.
        # Kesselpumpe und Kesselmischer braucht das Schaubild; auf der
        # Serviceebene würden sie nicht gelesen.
        "info": ["2/0", "58/12", "58/115"],
    },
    # Pelletskessel (BioWIN). Belegt durch einen Vollabzug einer laufenden
    # Anlage dieser Baureihe; sie meldet 64 Datenpunkte, die Ebenenlisten des
    # Herstellers erfassen davon siebzehn nicht.
    "9": {
        # `9/75` bleibt auf der Werksebene: Der Hersteller führt sie für diesen
        # Funktionstyp in keiner Ebene.
        # Ablesbares: Alarmcode, Restlaufzeit der Kaminkehrerfunktion und die
        # Aufforderung, die Aschetonne zu entleeren. Dazu Kesselpumpe und
        # Kesselmischer für das Schaubild.
        "info": ["2/0", "9/90", "39/57", "58/12", "58/115"],
        # Einstellbares der Serviceebene: Kaminkehrerleistung, Brennstoffmenge
        # und die Soll-Drehzahl des Saugzuggebläses.
        "service": ["10/110", "23/99", "39/23"],
    },
    # Heizkreis (UML / UMLZ)
    "14": {
        # `0/15`, `0/16`, `0/17` und `23/87` bleiben auf der Werksebene: Sie wiederholen das Puffermodul.
        # Frostschutzgrenzen – am Gerät die Ebene 119 „Frostschutzgrenzen".
        # Die Werte der Anlage (5 °C Raum, 2 °C außen, 10 °C Vorlauf,
        # 5 °C WW-Speicher) sind genau die der Anleitung.
        "service": ["3/0", "3/23", "7/45", "5/58"],
        # Warmwasser-Fachparameter. Anleitung: Hysterese EIN 1–20 K,
        # WW-Überhöhung 5–30 K, Mischerlaufzeit 60–300 s. Die Anlage meldet
        # 1…20, 5…30 und 1…6 min – dieselben Bereiche.
        "service_ww": ["5/0", "5/1", "7/13", "7/3", "5/3", "5/80"],
    },
    # Umschaltung (WVF+, WFBPK)
    "15": {
        "info": ["0/8", "1/8", "1/102", "22/75", "22/76", "43/101"],
        "service": ["20/124", "43/106"],
    },
    # Puffer (B-PLMi)
    "16": {
        # Zustände, die ins Schaubild gehören: Drehzahl der Wärmeerzeuger-
        # pumpe, Brenner an/aus, Transferpumpe an/aus, Sollwert des Puffers.
        "info": ["1/7", "1/15", "1/22", "1/100", "22/75", "43/101"],
        "service": ["9/0", "5/1", "43/106"],
    },
    # Kessel (PuroWIN)
    "25": {
        # „Kesseltype" der Infoebene – die Anlage meldet „PW 400". Sie kommt
        # über den object-Endpunkt als Text, nicht über lookup.
        "info": ["12/38"],
        # Messwerte und Parameter der Serviceebene laut Anleitung.
        "service": ["39/23", "39/100", "20/96"],
    },
}


# Beleg je Hebung: Funktionstyp -> Quelle -> Adressen. Jede neue Zeile in
# UEBERSTEUERUNG braucht hier einen Eintrag; `tests/test_herstellerebenen.py`
# führt die Hebungen ohne Beleg als eingefrorene Ausnahmeliste.
BELEGE: dict[str, dict[str, list[str]]] = {
    "4": {
        "Menüebenen des Kaskadenmoduls": ["1/7", "1/22", "1/100", "22/65"],
        "Serviceebene des Kaskadenmoduls": ["10/31"],
    },
    "9": {
        "Vollabzug einer laufenden BioWIN-Anlage": [
            "2/0",
            "9/90",
            "39/57",
            "58/12",
            "58/115",
            "10/110",
            "23/99",
            "39/23",
        ],
    },
    "14": {
        "Anlagenabzug, Wertebereich laut Bedienungsanleitung": [
            "3/0",
            "3/23",
            "7/45",
            "5/58",
            "5/0",
            "5/1",
            "7/13",
            "7/3",
            "5/3",
            "5/80",
        ],
    },
    "15": {
        "Anlagenabzug mit WFBPK": ["22/75", "22/76", "43/101"],
        "Menüebenen 109 und 114 des Moduls": ["0/8", "1/8", "1/102"],
        "Serviceebene des Moduls": ["20/124", "43/106"],
    },
    "16": {
        "Menüebenen 114 und 115 des Moduls": ["43/101", "43/106"],
    },
    "25": {
        "Anlagenabzug PuroWIN, Typ als Text über den object-Endpunkt": ["12/38"],
        "Bedienungsanleitung PuroWIN, Serviceebene": ["39/23", "39/100", "20/96"],
    },
}


def uebersteuern(ebenen: dict[str, dict]) -> int:
    """Gemessene Datenpunkte in die Ebene heben, in die sie gehören."""
    ergaenzt = 0
    for fct, je_ebene in UEBERSTEUERUNG.items():
        ziel = ebenen.setdefault(fct, {})
        for ebene, adressen in je_ebene.items():
            # Schlüssel wie „service_ww" sind nur zur Gliederung da.
            stufe = ebene.split("_")[0]
            vorhanden = ziel.setdefault(stufe, [])
            for adresse in adressen:
                if adresse not in vorhanden:
                    vorhanden.append(adresse)
                    ergaenzt += 1
    return ergaenzt


def sammle_ebenen(layer: dict, texte: dict) -> dict[str, dict]:
    """Ebenenlisten und Gruppennamen je Funktionstyp aufbauen."""
    ebenen: dict[str, dict] = {}
    for schluessel, inhalt in layer.items():
        geraet, _, fct = schluessel.partition("/")
        if not fct.isdigit():
            continue
        ziel = ebenen.setdefault(fct, {})
        for ebene in EBENEN:
            adressen = _adressen(inhalt.get(ebene))
            if adressen:
                vorhanden = ziel.setdefault(ebene, [])
                vorhanden.extend(a for a in adressen if a not in vorhanden)
            gruppen = _gruppen(inhalt.get(ebene), texte)
            if gruppen:
                ziel.setdefault("groups", {}).update(gruppen)
            for adresse, saetze in _bedingungen(inhalt.get(ebene)).items():
                vorhandene = ziel.setdefault("conditions", {}).setdefault(adresse, [])
                vorhandene.extend(s for s in saetze if s not in vorhandene)
            _merkmale(inhalt.get(ebene), ziel)
        if geraet != "default":
            geraete = ziel.setdefault("devices", [])
            if geraet not in geraete:
                geraete.append(geraet)
    return ebenen


STOERUNG = re.compile(r"^EmStrId_(FE|AL|IN)(\d+)_(INFO_)?TEXT$")


def sammle_stoerungen(texte: dict) -> dict[str, dict[str, str]]:
    """Störungstexte nach Art und Code ordnen.

    Je Code gibt es zwei Einträge: die Kurzmeldung (…_TEXT) und die
    Handlungsempfehlung (…_INFO_TEXT).
    """
    ergebnis: dict[str, dict[str, str]] = {}
    for schluessel, text in texte.items():
        treffer = STOERUNG.match(schluessel)
        if not treffer or not isinstance(text, str) or not text.strip():
            continue
        art, code, ist_info = treffer.group(1), int(treffer.group(2)), bool(treffer.group(3))
        eintrag = ergebnis.setdefault(f"{art}{code}", {})
        eintrag["info" if ist_info else "text"] = text.strip()
    return ergebnis


# Störungen, die die Bedienungsanleitung nennt und die in den Herstellertexten
# fehlen. Die Texte sind eigenständig formuliert; ein Herstellertext hat Vorrang.
ERGAENZTE_STOERUNGEN: dict[str, dict[str, dict[str, str]]] = {
    # Bedienungsanleitung InfoWIN Touch PuroWIN, Störungstabelle „Fehler 242".
    "FE242": {
        "de": {
            "text": "Relais Saugturbine defekt",
            "info": "Hauptschalter ausschalten und gegen Wiedereinschalten sichern. "
            "Kundendienst oder Heizungsfachmann verständigen.",
        },
        "en": {
            "text": "Suction turbine relay faulty",
            "info": "Switch off the main switch and secure it against being switched on again. "
            "Contact customer service or a heating specialist.",
        },
        "nl": {
            "text": "Relais zuigturbine defect",
            "info": "Hoofdschakelaar uitschakelen en tegen opnieuw inschakelen beveiligen. "
            "Klantenservice of verwarmingsinstallateur waarschuwen.",
        },
    },
    # Gleicher Wortlaut wie FE330; die Fremdsprachen übernehmen dessen Text.
    "FE333": {
        "de": {"text": "Brennraumtemperatur zu gering"},
        "en": {"text": "Combustion chamber temperature too low"},
        "nl": {"text": "Branderkamertemperatuur te laag"},
    },
    # Der Hersteller nennt ihn nur auf Deutsch; die Fremdsprachen sind eigene Fassungen.
    "IN604": {
        "de": {"text": "Fataler Fehler WE Status = 3"},
        "en": {"text": "Fatal error heat generator status = 3"},
        "nl": {"text": "Fatale fout warmteopwekker status = 3"},
    },
    # Bedienungsanleitung HMX, Tabellen „FE - Meldungen“ und „I - Meldungen“.
    "FE201": {
        "de": {
            "text": "Primärluftklappe: Laufzeiten weichen ab",
            "info": "Der Stellmotor braucht zum Öffnen und Schließen unterschiedlich lang. Meldung "
            "zurücksetzen. Kommt sie wieder, Kundendienst oder Heizungsfachmann verständigen.",
        },
        "en": {
            "text": "Primary airflap: running times differ",
            "info": "The actuator takes different times to open and close. Reset the message. "
            "If it returns, contact customer service or a heating specialist.",
        },
        "nl": {
            "text": "Primaire luchtschuif: looptijden wijken af",
            "info": "De stelmotor heeft voor openen en sluiten verschillend lang nodig. Melding "
            "resetten. Komt ze terug, klantenservice of verwarmingsinstallateur waarschuwen.",
        },
    },
    "FE203": {
        "de": {
            "text": "Sekundärluftklappe: Laufzeiten weichen ab",
            "info": "Der Stellmotor braucht zum Öffnen und Schließen unterschiedlich lang. Meldung "
            "zurücksetzen. Kommt sie wieder, Kundendienst oder Heizungsfachmann verständigen.",
        },
        "en": {
            "text": "Secondary airflap: running times differ",
            "info": "The actuator takes different times to open and close. Reset the message. "
            "If it returns, contact customer service or a heating specialist.",
        },
        "nl": {
            "text": "Secundaire luchtschuif: looptijden wijken af",
            "info": "De stelmotor heeft voor openen en sluiten verschillend lang nodig. Melding "
            "resetten. Komt ze terug, klantenservice of verwarmingsinstallateur waarschuwen.",
        },
    },
    "IN485": {
        "de": {
            "text": "Kesselschaltfeld zu warm",
            "info": "Der Kessel heizt weiter. Das Schaltfeld ist im Mittel über 15 Minuten wärmer "
            "als 60 °C. Kundendienst oder Heizungsfachmann verständigen.",
        },
        "en": {
            "text": "Boiler control panel too warm",
            "info": "The boiler keeps heating. The panel averages more than 60 °C over 15 minutes. "
            "Contact customer service or a heating specialist.",
        },
        "nl": {
            "text": "Schakelpaneel van de ketel te warm",
            "info": "De ketel blijft verwarmen. Het paneel is gemiddeld over 15 minuten warmer dan "
            "60 °C. Klantenservice of verwarmingsinstallateur waarschuwen.",
        },
    },
    # Bedienungsanleitung Digitalregler RAM 850, Störungstabelle.
    "FE192": {
        "de": {
            "text": "Verbindung zum BUML-TTL oder zur MultiWIN gestört",
            "info": "Kabel und Stecker vom InfoWIN Plus zum BUML-TTL oder zur MultiWIN prüfen. "
            "Kundendienst oder Heizungsfachmann verständigen.",
        },
        "en": {
            "text": "Connection to BUML-TTL or MultiWIN disturbed",
            "info": "Check cable and plugs from the InfoWIN Plus to the BUML-TTL or the MultiWIN. "
            "Contact customer service or a heating specialist.",
        },
        "nl": {
            "text": "Verbinding met BUML-TTL of MultiWIN gestoord",
            "info": "Kabel en stekkers van de InfoWIN Plus naar de BUML-TTL of de MultiWIN "
            "controleren. Klantenservice of verwarmingsinstallateur waarschuwen.",
        },
    },
}


def ergaenze_stoerungen(tabelle: dict[str, dict[str, str]], sprache: str) -> None:
    """Fehlende Störungscodes aus ERGAENZTE_STOERUNGEN in die Tabelle übernehmen."""
    for code, je_sprache in ERGAENZTE_STOERUNGEN.items():
        if code not in tabelle and sprache in je_sprache:
            tabelle[code] = dict(je_sprache[sprache])


# Die Texttabelle des Herstellers vertauscht hier Hinweise; am Bediengerät steht der von FE321.
HINWEIS_WIE = {"FE323": "FE321", "FE330": "FE321"}
# In der deutschen Tabelle englisch geblieben oder verschrieben.
BERICHTIGT_DE = {
    "AL13": {"text": "Stokerschnecke blockiert"},
    "AL188": {"text": "Interner Fehler", "info": "Interner Fehler"},
}


def berichtige_stoerungen(tabelle: dict[str, dict[str, str]], sprache: str) -> None:
    """Falsche Herstellertexte ersetzen."""
    for code, vorbild in HINWEIS_WIE.items():
        if code in tabelle and vorbild in tabelle:
            tabelle[code]["info"] = tabelle[vorbild]["info"]
    for code, texte in BERICHTIGT_DE.items() if sprache == "de" else ():
        if code in tabelle:
            tabelle[code].update(texte)


# Codes, denen die Texttabelle des Touch-Bediengeräts (PW_ErrorTexte) denselben
# Wortlaut gibt wie einem bekannten Code. Sie übernehmen dessen Eintrag.
GLEICHE_STOERUNGEN = {"AL107": "AL17"}


def ergaenze_gleiche(tabelle: dict[str, dict[str, str]]) -> None:
    """Fehlende Codes aus GLEICHE_STOERUNGEN mit dem Eintrag ihres Gegenstücks füllen."""
    for code, vorbild in GLEICHE_STOERUNGEN.items():
        if code not in tabelle and vorbild in tabelle:
            tabelle[code] = dict(tabelle[vorbild])


# Codes, die nur die Nummer eines älteren abgelöst haben. Die Anleitungen führen die Abhilfe
# noch unter der alten Nummer.
GLEICHE_BEHEBUNG = {"AL68": "FE268", "AL81": "FE281"}


def ergaenze_gleiche_behebung(tabelle: dict[str, dict[str, str]]) -> None:
    """Fehlende `behebung` aus GLEICHE_BEHEBUNG vom abgelösten Code übernehmen."""
    for code, vorbild in GLEICHE_BEHEBUNG.items():
        behebung = tabelle.get(vorbild, {}).get("behebung")
        if behebung and code in tabelle:
            tabelle[code].setdefault("behebung", behebung)


def ergaenze_behebung(tabelle: dict[str, dict[str, str]], abhilfe: dict) -> int:
    """Abhilfetexte aus den Bedienungsanleitungen als `behebung` übernehmen.

    Weichen die Anleitungen je Baureihe ab, gilt die erste Fassung. Codes, die
    die Tabelle nicht kennt, bleiben außen vor. Zurück kommt die Zahl der Einträge.
    """
    anzahl = 0
    for code, fassungen in abhilfe.get("codes", {}).items():
        if (eintrag := tabelle.get(code)) is not None and fassungen:
            eintrag["behebung"] = fassungen[0]["behebung"]
            anzahl += 1
    return anzahl


def berichtige_behebung(
    tabelle: dict[str, dict[str, str]], korrekturen: dict[str, list[list[str]]]
) -> list[str]:
    """Fehler der Anleitungen in `behebung` ersetzen; zurück kommen Codes mit geändertem Wortlaut."""
    veraltet = set()
    for code, paare in korrekturen.items():
        if (behebung := tabelle.get(code, {}).get("behebung")) is None:
            continue
        for wortlaut, eigene in paare:
            if wortlaut not in behebung:
                veraltet.add(code)
            behebung = behebung.replace(wortlaut, eigene)
        tabelle[code]["behebung"] = behebung
    return sorted(veraltet)


def uebersetze_behebung(
    stoerungen: dict[str, dict[str, dict[str, str]]], fassungen: dict[str, dict[str, str]]
) -> list[str]:
    """Jede deutsche `behebung` in die Fremdsprachen übernehmen; zurück kommen Codes ohne Fassung."""
    ohne = set()
    for code, eintrag in stoerungen["de"].items():
        if (behebung := eintrag.get("behebung")) is None:
            continue
        for sprache, tabelle in stoerungen.items():
            if sprache == "de":
                continue
            fassung = fassungen.get(behebung, {}).get(sprache)
            if fassung and code in tabelle:
                tabelle[code]["behebung"] = fassung
            else:
                ohne.add(code)
    return sorted(ohne)


def main() -> int:
    """Kommandozeile."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--quelle", type=Path, help="Ordner mit den Parameterdateien")
    parser.add_argument(
        "--geraetetexte",
        type=Path,
        help="XML einer Steuerung mit Datenpunktnamen (VarIdentTexte)",
    )
    parser.add_argument(
        "--abhilfe",
        type=Path,
        help="JSON mit den Abhilfetexten der Bedienungsanleitungen (Feld behebung)",
    )
    parser.add_argument("--nur-anzeigen", action="store_true", help="nichts schreiben")
    args = parser.parse_args()

    print("Parameterdateien:")
    parameter, oem, layer = (lade(name, args.quelle) for name in DATEIEN)

    texte = parameter.get("emStrIds", {})
    namen = sammle_namen(parameter, oem, args.geraetetexte)
    enums = sammle_enums(parameter)
    ebenen = sammle_ebenen(layer, texte)
    ergaenzt = uebersteuern(ebenen)
    stoerungen = {"de": sammle_stoerungen(texte)}
    ergaenze_stoerungen(stoerungen["de"], "de")
    berichtige_stoerungen(stoerungen["de"], "de")
    abhilfe = json.loads(args.abhilfe.read_text(encoding="utf-8")) if args.abhilfe else {}
    behebungen = ergaenze_behebung(stoerungen["de"], abhilfe)
    abhilfe_korrekturen = json.loads(ABHILFE_KORREKTUREN.read_text(encoding="utf-8"))
    abhilfe_veraltet = berichtige_behebung(stoerungen["de"], abhilfe_korrekturen)
    ergaenze_gleiche_behebung(stoerungen["de"])
    ergaenze_gleiche(stoerungen["de"])
    sprachen = {}
    for sprache in FREMDSPRACHEN:
        xml = geraetetexte_fuer(args.geraetetexte, sprache)
        fremd = lade(f"{sprache}-parameters.json", args.quelle)
        sprachen[sprache] = sammle_sprache(fremd, lade_geraetetexte(xml) if xml else {}, sprache)
        stoerungen[sprache] = sammle_stoerungen(fremd.get("emStrIds", {}))
        ergaenze_stoerungen(stoerungen[sprache], sprache)
        berichtige_stoerungen(stoerungen[sprache], sprache)
        ergaenze_gleiche(stoerungen[sprache])
    abhilfe_sprachen = json.loads(ABHILFE_SPRACHEN.read_text(encoding="utf-8"))
    ohne_fassung = uebersetze_behebung(stoerungen, abhilfe_sprachen)
    eigene = json.loads(EIGENE_NAMEN.read_text(encoding="utf-8"))
    eigen_ergaenzt, veraltet = ergaenze_eigene_namen(namen, sprachen, eigene)
    korrekturen = json.loads(KORREKTUREN.read_text(encoding="utf-8"))
    korrigiert, korrektur_veraltet = korrigiere_herstellertexte(sprachen, korrekturen)

    print(f"\nDatenpunktnamen : {len(namen)}")
    print(f"davon ergänzt   : {ergaenzt} (an der Anlage gemessen, siehe UEBERSTEUERUNG)")
    print(f"Enum-Tabellen   : {len(enums)}")
    print(f"Funktionstypen  : {len(ebenen)}")
    print(f"Störungstexte   : {len(stoerungen['de'])}")
    print(f"davon Behebung  : {behebungen}" + ("" if args.abhilfe else " (ohne --abhilfe)"))
    if abhilfe_veraltet:
        print(f"Behebung alt    : {', '.join(abhilfe_veraltet)} (tools/abhilfe_korrekturen.json)")
    if ohne_fassung:
        print(f"Behebung fehlt  : {', '.join(ohne_fassung)} (tools/abhilfe_sprachen.json)")
    for sprache, inhalt in sprachen.items():
        print(f"Namen {sprache:<10}: {len(inhalt['names'])}, Enum-Tabellen {len(inhalt['enums'])}")
        print(f"Störungen {sprache:<6}: {len(stoerungen[sprache])}")
        print(f"eigene {sprache:<9}: {eigen_ergaenzt[sprache]} (tools/datenpunktnamen.json)")
        print(
            f"korrigiert {sprache:<5}: {korrigiert.get(sprache, 0)} (tools/herstellerdaten_korrekturen.json)"
        )
    if korrektur_veraltet:
        print(f"Korrektur alt   : {', '.join(korrektur_veraltet)} (Herstellertext geändert)")
    if veraltet:
        print(f"veraltet        : {', '.join(veraltet)} (deutscher Name geändert)")
    for fct in sorted(ebenen, key=int):
        zaehler = {e: len(ebenen[fct].get(e, [])) for e in EBENEN if ebenen[fct].get(e)}
        gruppen = len(ebenen[fct].get("groups", {}))
        zeile = ", ".join(f"{e} {n}" for e, n in zaehler.items())
        print(f"   fctType {fct:>3}: {zeile}" + (f", Gruppen {gruppen}" if gruppen else ""))

    if args.nur_anzeigen:
        return 0

    db = {"names": namen, "enums": enums, "layers": ebenen, "sprachen": sprachen}
    # LF auch unter Windows: Sonst weicht die Arbeitskopie nach jedem Lauf vom Stand ab.
    (ZIEL / "device_db.json").write_text(
        json.dumps(db, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"\ngeschrieben: {ZIEL / 'device_db.json'}")
    for sprache, tabelle in stoerungen.items():
        ziel = ZIEL / f"error_texts_{sprache}.json"
        ziel.write_text(
            json.dumps(tabelle, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"geschrieben: {ziel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
