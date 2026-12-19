"""Heizkreis Infinity PLUS (fctType 1).

Ohne gepflegte Datenpunkttabelle: Name, Rang, Symbol und Schaubildteil sind
belegt, die Datenpunkte kommen aus den Menü-Ebenen der Anlage, dazu die Kernwerte des
Herstellers.
"""

from __future__ import annotations

FCT_TYPE = 1
MODELL = "Heizkreis (Infinity PLUS)"
RANG = 30
SYMBOL = "mdi:radiator"
SCHAUBILD = "heizkreis"

# Kernwerte, die der Hersteller über seine Modbus-Schnittstelle ausgibt; nur Anzeigewerte.
EXTRA_OIDS: tuple[str, ...] = (
    "0/1",
    "0/2",
    "1/2",
    "1/101",
    "2/9",
    "58/46",
    "59/90",
)
KESSELART: str | None = None

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
NAMEN: dict[str, str] = {
    "58/46": "Aktorentest freigegeben",
    "59/90": "Einfluss Energy Pilot",
    # Die Herstellertabelle nennt Programme und Sollwerte für Raum- und
    # Vorlauftemperatur gleich. Die Vorlaufwerte tragen deshalb ihre Größe im Namen.
    "58/78": "Programm 1 Vorlauftemperatur",
    "58/79": "Programm 2 Vorlauftemperatur",
    "58/80": "Programm 3 Vorlauftemperatur",
    "58/81": "Vorlauftemperatur Heizbetrieb",
    "58/82": "Vorlauftemperatur Absenkbetrieb",
    "3/1": "Fußpunkt",
    "3/12": "Klimapunkt",
    "3/13": "Vorlauf Auslegung",
    "3/51": "Raumtemperatur Heizbetrieb",
    "3/53": "Raumtemperatur Absenkbetrieb",
    # Pumpe und Mischer gibt es als Zustand und als Prozentwert; der Wert trägt den Zusatz.
    "58/48": "Heizkreispumpe Drehzahl",
    "58/49": "Mischer Stellwert",
    "63/2": "Mischer vorhanden",
}

NUR_BUS: tuple[str, ...] = ()

TABELLEN: dict[str, dict[int, str]] = {"58/46": {0: "Nein", 1: "Ja"}}

# Mischermotor und Mischerlaufzeit führt die Herstellerdatei als nicht änderbar.
# „Mischventil vorhanden“ ändert das Bediengerät nur mit einem Neustart des Moduls.
NUR_ANZEIGE: tuple[str, ...] = ("58/83", "58/84", "60/26")

# Heizprogramme gehören zur Raumregelung (1, 2), Vorlaufprogramme zur Vorlaufregelung (4).
# Weg fällt nur der Satz der Gegenseite; Pumpenkreis, Fan Coil und Unbekanntes behalten beide.
BEDINGUNGEN: dict[str, list[dict]] = {
    **{a: [{"oid": "7/76", "ausser": ["4"]}] for a in ("3/61", "3/62", "3/63")},
    **{a: [{"oid": "7/76", "ausser": ["1", "2"]}] for a in ("58/78", "58/79", "58/80")},
    # Das Kühlprogramm gilt nur mit Kühlen am Kreis.
    "59/48": [{"oid": "58/102", "ausser": ["0"]}],
}
ENTITAETEN: list[dict] = []
