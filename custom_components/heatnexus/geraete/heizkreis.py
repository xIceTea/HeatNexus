"""Heizkreis UML und UMLZ (fctType 14).

Trägt neben der Datenpunkttabelle den Abstand bis zum nächsten
Schaltpunkt des Warmwassers.
"""

from __future__ import annotations

FCT_TYPE = 14
MODELL = "Heizkreis (UML/UMLZ)"
# Derselbe Funktionstyp läuft auch in der AeroWIN EVO (1417) und im Infinity PLUS (2101, 2102).
MODELLE_JE_KLASSE: dict[str, str] = {
    "1417": "Heizkreis (AeroWIN EVO)",
    "2101": "Heizkreis (Infinity PLUS)",
    "2102": "Heizkreis (Infinity PLUS)",
}
RANG = 30
SYMBOL = "mdi:radiator"
SCHAUBILD = "heizkreis"

# Zeitprogramme, Warmwasser- und Zirkulationswerte sowie die gemessene
# Raumtemperatur tauchen in keiner Menü-Ebene auf.
EXTRA_OIDS: tuple[str, ...] = (
    "0/1",
    "0/4",
    "0/118",
    "1/4",
    "1/65",
    "1/118",
    "2/9",
    "4/82",
    "3/61",
    "3/62",
    "3/63",
    "5/51",
    "5/61",
    "5/64",
    "5/65",
    "5/70",
    "5/71",
    "59/90",
)

KESSELART: str | None = None

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
NAMEN: dict[str, str] = {
    # Beide stehen im Menü „Comfort Modus“; allein heißen sie nur „Ende“ und „Funktion aktivieren“.
    # Die Herstellerliste führt beide nur an der Klasse 1417, deshalb gilt der Name je Funktionstyp.
    "51/105": "Comfort Modus Ende",
    "51/106": "Comfort Modus aktivieren",
    "59/90": "Einfluss Energy Pilot",
    # Menü „Frostschutzgrenzen": Die Herstellertabelle führt die Namen ohne
    # den Menütitel, unter dem sie am Gerät stehen.
    "3/0": "Frostschutzgrenze Raumtemperatur",
    "3/23": "Frostschutzgrenze Außentemperatur",
    "7/45": "Frostschutzgrenze Vorlauftemperatur",
    "5/58": "Frostschutzgrenze WW-Speicher",
    # Heizkurve und Raumsollwerte: Allein stehend sagen „Vorlauf" oder
    # „Heizbetrieb" nicht, dass es Einstellwerte sind.
    "3/1": "Fußpunkt",
    "3/11": "Außentemperatur Fußpunkt Vorlaufkennlinie",
    "3/12": "Klimapunkt",
    "3/13": "Vorlauf Auslegung",
    "3/51": "Raumtemperatur Heizbetrieb",
    "3/53": "Raumtemperatur Absenkbetrieb",
    # Die Herstellertabelle vergibt diese Namen an derselben Funktion doppelt.
    "4/14": "Betriebswahl Verbund",
    "5/64": "WW-Zirkulationsprogramm Temperatursteuerung",
    "5/65": "WW-Zirkulationsprogramm Zeitsteuerung",
}

# Öffnet am Bediengerät einen Zugang von außen; das entscheidet man dort, nicht aus Home Assistant.
SCHREIBSPERRE: dict[str, str] = {"51/114": "immer"}

# Estrichprogramm: in der Service- und Werksebene auf Zeit nur lesbar.
NUR_LESEN_AUF_ZEIT: tuple[str, ...] = (
    "4/60",
    "4/61",
    "4/62",
    "4/63",
    "4/64",
    "4/65",
    "4/66",
    "4/67",
)

NUR_BUS: tuple[str, ...] = ()

VERBRAUCHER_ABSTAND: tuple[dict[str, object], ...] = (
    {
        "fct_type": 14,
        "ist": "0/4",
        "soll": "1/4",
        "hysterese": "5/0",
        "zustand": "1/66",
        "name": "WW-Einschaltpunkt Delta",
        "schaltpunkt_name": "WW-Einschaltpunkt",
        "schaltpunkt_anteil": -1.0,
    },
)

# Beide Zirkulationsprogramme (`5/64`, `5/65`) bleiben bei jeder Betriebsart der Pumpe:
# Unter „Zeitprogramme“ aktiviert man die andere Steuerungsart über ihr Programm.
# Das Kühlprogramm entfällt nur bei der Konfiguration „Heizen“ (`51/115` = 1).
BEDINGUNGEN: dict[str, list[dict]] = {"51/108": [{"oid": "51/115", "ausser": ["1"]}]}

ENTITAETEN: list[dict] = [
    # --- Infoebene Heizkreis / Warmwasser (read only) ---
    {"oid": "/0/0/0", "name": "Außentemperatur", "platform": "temperature"},
    {"oid": "/0/1/0", "name": "Raumtemperatur Ist", "platform": "temperature"},
    {"oid": "/1/1/0", "name": "Raumtemperatur Soll", "platform": "temperature"},
    {"oid": "/0/2/0", "name": "Vorlauftemperatur Ist", "platform": "temperature"},
    {"oid": "/1/2/0", "name": "Vorlauftemperatur Soll", "platform": "temperature"},
    {"oid": "/0/7/0", "name": "Kesseltemperatur Ist", "platform": "temperature"},
    {"oid": "/1/7/0", "name": "Kesseltemperatur Soll", "platform": "temperature"},
    {"oid": "/0/4/0", "name": "Warmwasser Ist-Temperatur", "platform": "temperature"},
    {"oid": "/1/4/0", "name": "Warmwasser Soll-Temperatur", "platform": "temperature"},
    {"oid": "/0/118/0", "name": "WW-Zirkulation Ist-Temperatur", "platform": "temperature"},
    {"oid": "/1/118/0", "name": "WW-Zirkulation Soll-Temperatur", "platform": "temperature"},
    {
        "oid": "/1/20/0",
        "name": "Heizkreispumpe",
        "platform": "binary_sensor",
        "device_class": "running",
    },
    {
        "oid": "/1/21/0",
        "name": "Mischer Stellwert",
        "platform": "sensor",
        "unit": "%",
        "state_class": "measurement",
    },
    {
        "oid": "/1/65/0",
        "name": "WW-Zirkulationspumpe",
        "platform": "binary_sensor",
        "device_class": "running",
    },
    # Der Modus der Zirkulationspumpe gehört zur Bedienung, obwohl der
    # Hersteller `5/6` auf der Serviceebene führt. Er entscheidet, welches der
    # beiden gleichnamigen Zirkulationsprogramme wirkt.
    {
        "oid": "/5/6/0",
        "name": "WW-Zirkulationspumpe Modus",
        "platform": "select",
        "ebene": "operate",
        "enum": "5/6",
        "category": "config",
        "icon": "mdi:reload",
    },
    # Wie weit das Warmwasser unter den Sollwert fallen darf, bevor die Anlage
    # nachlädt (Werk 5 K, 1 bis 20 K), bei jeder Ladung. Bedienbar wie `5/6`,
    # obwohl der Hersteller beide auf der Serviceebene führt.
    {
        "oid": "/5/0/0",
        "name": "Hysterese Ein",
        "platform": "number",
        "ebene": "operate",
        "unit": "K",
        "min": 1,
        "max": 20,
        "step": 0.5,
        "category": "config",
        "icon": "mdi:arrow-expand-vertical",
    },
    {
        "oid": "/1/66/0",
        "name": "WW-Ladepumpe",
        "platform": "binary_sensor",
        "device_class": "running",
    },
    {"oid": "/2/9/0", "name": "Betriebsart", "platform": "enum_sensor", "enum": "2/9"},
    # --- Betreiberebene (operate, schreibbar) ---
    {
        "oid": "/3/50/0",
        "name": "Betriebswahl",
        "platform": "select",
        "enum": "3/50",
        "category": "config",
    },
    {
        "oid": "/3/58/0",
        "name": "Behaglichkeitskorrektur",
        "platform": "number",
        "unit": "K",
        "min": -3.0,
        "max": 3.0,
        "step": 0.1,
        "category": "config",
    },
    {
        "oid": "/3/51/0",
        "name": "Raumtemperatur Heizbetrieb",
        "platform": "number",
        "unit": "°C",
        "min": 10,
        "max": 30,
        "step": 0.5,
        "category": "config",
        "device_class": "temperature",
    },
    {
        "oid": "/3/53/0",
        "name": "Raumtemperatur Absenkbetrieb",
        "platform": "number",
        "unit": "°C",
        "min": 10,
        "max": 30,
        "step": 0.5,
        "category": "config",
        "device_class": "temperature",
    },
    {
        "oid": "/5/51/0",
        "name": "WW Einmalladung Temperatur",
        "platform": "number",
        "unit": "°C",
        "min": 10,
        "max": 75,
        "step": 0.5,
        "category": "config",
        "device_class": "temperature",
    },
    {
        "oid": "/2/16/0",
        "name": "WW Einmalladung",
        "platform": "switch",
        "category": "config",
        "icon": "mdi:water-boiler",
    },
]
