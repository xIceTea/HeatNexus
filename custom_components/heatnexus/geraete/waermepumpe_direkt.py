"""Wärmepumpe (fctType 27).

Ohne gepflegte Datenpunkttabelle: Name, Rang, Symbol und Schaubildteil sind
belegt, die Datenpunkte kommen aus den Menü-Ebenen der Anlage, dazu die Kernwerte des
Herstellers.
"""

from __future__ import annotations

from . import statuszeilen

FCT_TYPE = 27
MODELL = "Wärmepumpe"
# Die Typenliste des Herstellers führt die Klasse 2016 als AeroWIN Deluxe.
MODELLE_JE_KLASSE: dict[str, str] = {"2016": "AeroWIN Deluxe Wärmepumpe"}
# Hinter den Kesseln: Am Hybridmanager kommt der Kessel von links, die Wärmepumpe von rechts.
RANG = 11
SYMBOL = "mdi:heat-pump"
SCHAUBILD = "kessel"

# Kernwerte aus der Modbus-Schnittstelle des Herstellers und Werte aus den Menüs der Anlage;
# nur Anzeigewerte.
EXTRA_OIDS: tuple[str, ...] = (
    "2/0",
    "50/26",
    "50/29",
    "50/70",
    "50/76",
    "52/39",
    "52/49",
    "52/50",
    "52/54",
    "52/57",
    "52/59",
    "52/63",
    "52/121",
    "54/14",
    "54/49",
    "56/29",
    "59/45",
    "59/71",
    "59/79",
    # Strompreis für den Energy Pilot, den das Bediengerät oder HeatNexus liefert.
    "59/102",
    "59/104",
    # Währung der Anlage, aus dem Werksmenü.
    "20/107",
)
STATUSZEILEN = statuszeilen.WAERMEPUMPE
KESSELART: str | None = "waermepumpe"

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
NAMEN: dict[str, str] = {
    "50/29": "Zustand Silentmode",
    # Ohne Herstellernamen; so heißen sie in der Oberfläche des Touch.
    "50/3": "Betriebsart AeroWIN DELUXE",
    "50/59": "Betriebswahl Grundzustand",
    "56/6": "Betriebsphase E-Heizung",
    "56/29": "Betriebsstunden E-Heizung",
    "59/71": "Anzahl Starts E-Heizung",
    "59/77": "Vorlauftemperatur Soll E-Heizung",
    "59/79": "PV-Überschuss",
    # Zwei Fühler: `50/76` Vorlauftemperatur an der Inneneinheit, `52/15` Vorlauftemperatur
    # am Wasseraustritt der Außeneinheit.
    "50/76": "Vorlauftemperatur Inneneinheit",
    "52/15": "Vorlauftemperatur Wärmepumpe",
    # Werksmenü der Frostschutzgrenzen; die Tabelle führt die Namen ohne den Menütitel.
    "3/23": "Frostschutzgrenze Außentemperatur",
    "7/45": "Frostschutzgrenze Vorlauftemperatur",
    # Dieselbe Gesamtmenge wie `60/18` Wärmemenge Heizen und `60/19` Energiemenge Kühlen,
    # als 16-Bit-Zähler in 0,01 MWh.
    "52/59": "Wärmemenge Heizen 16 Bit",
    "52/63": "Energiemenge Kühlen 16 Bit",
    # Das Umschaltventil einmal als Stellwert im Aktorentest, einmal als Zustand.
    "59/112": "Aktorentest Ventil Inneneinheit",
    "60/9": "Zustand Ventil Inneneinheit",
    # Heißt wie `50/68` Betriebswahl; `59/99` Betriebswahl wählt den Betrieb des Energy Pilot.
    "59/99": "Betriebswahl Energy Pilot",
    "59/102": "Marktpreis jetzt",
    "59/103": "Preiskategorie",
    "59/104": "Tagesminimum",
}

NUR_BUS: tuple[str, ...] = ()

# Zählerstände ohne Schreibschutz der Steuerung: als Anzeige, damit sie in die Langzeitstatistik gehen.
NUR_ANZEIGE: tuple[str, ...] = (
    "52/49",  # Anzahl Starts Heizen
    "52/50",  # Betriebsstunden Heizen
    "52/54",  # Betriebsstunden Kühlen
    "52/57",  # Anzahl Starts Kühlen
    "52/59",  # Wärmemenge Heizen 16 Bit
    "52/63",  # Energiemenge Kühlen 16 Bit
    "56/29",  # Betriebsstunden E-Heizung
    "59/71",  # Anzahl Starts E-Heizung
    "60/18",  # Wärmemenge Heizen
    "60/19",  # Energiemenge Kühlen
    "59/102",  # Marktpreis jetzt
    "59/103",  # Preiskategorie
    "59/104",  # Tagesminimum
)
# Die Anlage meldet „¤/kWh“; Bediengerät und HeatNexus liefern die Preise in ct/kWh.
EINHEITEN: dict[str, str] = {"59/102": "ct/kWh", "59/104": "ct/kWh"}
# Die Einstellungen des Energy Pilot gelten nur, wenn er aktiviert ist.
BEDINGUNGEN: dict[str, list[dict]] = {
    a: [{"oid": "60/5", "ausser": ["0"]}]
    for a in ("59/92", "59/93", "59/95", "59/99", "59/111", "52/82", "52/83")
}
# Wie am Touch (Symbol E-Heizung): in Betrieb bei `56/6` Betriebsphase E-Heizung = 4.
ENTITAETEN: list[dict] = [
    {
        "oid": "/56/6/0",
        "name": "E-Heizung",
        "platform": "binary_sensor",
        "an_bei": (4,),
        "key_suffix": "e_heizung_laeuft",
        "device_class": "running",
    },
    # Die Phase selbst ohne Zusatz, damit ihre Kennung aus den Menüs erhalten bleibt.
    {
        "oid": "/56/6/0",
        "name": "Betriebsphase E-Heizung",
        "platform": "enum_sensor",
        "enum": "56/6",
    },
    {
        "oid": "/59/103/0",
        "name": "Preiskategorie",
        "platform": "enum_sensor",
        "enum": "59/103",
    },
    # Bedienbar ohne Freigabe der Serviceebene; die Wärmepumpe nimmt den Wert nur im Einstellmodus an.
    {
        "oid": "/60/5/0",
        "name": "Energy Pilot aktivieren",
        "platform": "select",
        "ebene": "operate",
        "enum": "60/5",
        "category": "config",
        "schreibweg": "energy_pilot",
    },
    # Steht in keinem Menü und gehört zur Betreiberebene; bei `60/5` = 0 kennt die Wärmepumpe sie nicht.
    {
        "oid": "/59/99/0",
        "name": "Betriebswahl Energy Pilot",
        "platform": "select",
        "ebene": "operate",
        "enum": "59/99",
        "category": "config",
    },
]
# Preiskategorie des Energy Pilot; 1 lässt die Raumsollwerte unverändert.
TABELLEN: dict[str, dict[int, str]] = {"59/103": {0: "Niedrig", 1: "Mittel", 2: "Hoch"}}
# Fehlt beim Einlesen, solange das Modul den Energy Pilot nicht kennt; erscheint ohne `rediscover`.
NACHSUCHEN: tuple[str, ...] = ("59/99",)

# Auswahltexte nur dieser Baureihe; an BioWIN und LogWIN trägt `59/7` andere Schemata.
AUSWAHLTEXTE: dict[str, dict[int, str]] = {
    "59/7": {
        10: "WP",
        11: "WP + Lastausgleich",
        12: "WP + Wärme-Puffer",
        13: "WP + Wärme-Puffer + Kälte-Puffer",
        14: "WP + Wärme-Puffer + Auto",
        15: "WP + Kälte-Puffer + Wärme-Puffer + Auto",
        16: "WP + Wärme-Puffer + Manuell",
        17: "WP + Kälte-Puffer + Wärme-Puffer + Manuell",
        18: "WP + Wärme-Puffer + auto. Zusatzkessel",
        19: "WP + Kälte-Puffer + Wärme-Puffer + auto. Zusatzkessel",
        20: "WP + Wärme-Puffer + man. Zusatzkessel",
        21: "WP + Kälte-Puffer + Wärme-Puffer + man. Zusatzkessel",
    },
}

# Was der Befund für den Gütegrad liest; Phase 4 ist Heizbetrieb. Abtauen (6) zeigt das Display
# als Heizen, es zählt aber nicht: Dabei entzieht die Wärmepumpe dem Heizwasser Wärme.
# Es gibt nur Gesamtzähler; je Größe gilt die erste gemeldete Adresse.
BEFUND = {
    # Was bei einer Störung festgehalten wird, siehe `befund/momentaufnahme.py`.
    "momentaufnahme": (
        "/50/70/0",
        "/50/26/0",
        "/50/76/0",
        "/52/15/0",
        "/52/16/0",
        "/52/12/0",
        "/52/14/0",
        "/52/72/0",
        "/51/27/0",
        "/56/5/0",
        "/56/6/0",
        "/52/50/0",
    ),
    "waermepumpe": {
        "vorlauf": "/50/76/0",
        "phase": "/50/70/0",
        "phasen_heizen": (4,),
        "luft": "/52/12/0",
        "leistung": "/50/26/0",
        "eheizung": "/56/5/0",
        # Steht keine Stufe im Abruf, zeigt `56/6` Betriebsphase E-Heizung = 4 den Lauf, wie am Touch.
        "eheizung_phase": ("/56/6/0", 4),
        "waerme": ("/60/18/0", "/52/59/0"),
        "strom": ("/52/81/0", "/52/120/0"),
        "kuehlen": ("/60/19/0", "/52/63/0"),
        "bh": "/52/50/0",
        # Dauerbetrieb: Starts Heizen und Kühlen, Volumenstrom gegen das aktuelle Minimum `51/27`.
        "starts": ("/52/49/0", "/52/57/0"),
        "volumenstrom": "/52/72/0",
        "volumenstrom_min": "/51/27/0",
    },
}
