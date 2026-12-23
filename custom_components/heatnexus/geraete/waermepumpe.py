"""Wärmepumpe (fctType 7).

Ohne gepflegte Datenpunkttabelle: Die Datenpunkte kommen aus den Menü-Ebenen
der Anlage, dazu Leistung und Betriebsphase sowie Wärmemengen, Betriebsstunden, Starts
und COP aus Gruppe 52.
"""

from __future__ import annotations

from . import statuszeilen

FCT_TYPE = 7
MODELL = "Wärmepumpe"
# Die Klasse 1417 ist die AeroWIN EVO; ihre Ebenen führen die EVO-Zähler `51/125`, `51/126`.
# Die Klasse 1416 führt die Typenliste des Herstellers als AeroWIN.
MODELLE_JE_KLASSE: dict[str, str] = {
    "1416": "AeroWIN Wärmepumpe",
    "1417": "AeroWIN EVO Wärmepumpe",
}
# Hinter den Kesseln: Am Hybridmanager kommt der Kessel von links, die Wärmepumpe von rechts.
RANG = 11
SYMBOL = "mdi:heat-pump"
SCHAUBILD = "kessel"

# Abgeglichen mit der App an einer BioWIN Hybrid; Gruppe 52 steht in keinem Menü der Steuerung.
EXTRA_OIDS: tuple[str, ...] = (
    "50/6",
    "50/26",
    "52/50",
    "52/51",
    "52/52",
    "52/53",
    "52/56",
    "52/59",
    "52/60",
    "52/61",
    "52/62",
    "52/87",
    "52/89",
)
STATUSZEILEN = statuszeilen.WAERMEPUMPE
KESSELART: str | None = "waermepumpe"

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
NAMEN: dict[str, str] = {
    # Heißt wie `50/5` Betriebswahl; `51/100` Betriebswahl wählt den Betrieb der ganzen Anlage.
    "51/100": "Anlagenbetriebswahl",
    # Die Herstellernamen von `52/0` und `52/5` passen nicht zur Größe, die der Regler dort führt.
    "52/0": "Wärmeleistung",
    "52/5": "Umwälzpumpe Stellwert",
    # Ohne Namen in der Gerätetabelle; so heißen sie in Windhagers Texten zu dieser Baureihe.
    "20/91": "Verbraucher Sollwerte Heizkreise",
    "20/92": "Verbraucher Sollwerte Warmwasser",
    "20/95": "EnergyMode",
    "20/123": "Verbraucher Sollwerte Puffer",
    "50/0": "WE Sperre",
    "50/8": "WEZ Verfügbar",
    "50/9": "WEZ Freigabe",
    "50/10": "Vorgabe WE Betriebsart",
    "51/10": "Aktuelle WE Betriebsart",
    "51/15": "Abtaubedarfsankündigung",
    "51/20": "Aktuelle thermische Senkenleistung",
    "51/55": "Begrenzung der Verdichterdrehzahl",
    "52/58": "Starts Abtauen",
    "52/71": "Expansionsventilöffnungsgrad ZE",
    "52/73": "WE Frostschutztemperatur",
}

# Wählbare Werte, wie der Touch sie anbietet: 10 Aktorentest gehört auf die Aktortestseite.
WAEHLBAR: dict[str, tuple[int, ...]] = {"50/5": (1, 2, 3, 4, 5)}

# Öffnet am Bediengerät einen Zugang von außen; das entscheidet man dort, nicht aus Home Assistant.
SCHREIBSPERRE: dict[str, str] = {"51/114": "immer"}

NUR_BUS: tuple[str, ...] = ()

# Zählerstände, die die Steuerung ohne Schreibschutz meldet: Betriebsstunden,
# Starts und Wärmemengen, je gesamt und heute. Als Eingabefeld ließen sie sich
# aus Home Assistant überschreiben und fehlten in der Langzeitstatistik.
NUR_ANZEIGE: tuple[str, ...] = (
    "52/50",  # Betriebsstunden Heizen
    "52/51",  # Betriebsstunden Heizen heute
    "52/52",  # Betriebsstunden Warmwasser
    "52/53",  # Betriebsstunden Warmwasser heute
    "52/56",  # Anzahl Starts
    "52/59",  # Wärmemenge Heizen
    "52/60",  # Wärmemenge Heizen heute
    "52/61",  # Wärmemenge Warmwasser
    "52/62",  # Wärmemenge Warmwasser heute
)
ENTITAETEN: list[dict] = []

# Was der Befund für den Gütegrad liest; Phase 4 und 7 sind Heizbetrieb. Es gibt Tageszähler und
# den COP des Tages. Die Wärmemenge Warmwasser heute steigt in 0,1 kWh, also in jedem Takt.
BEFUND = {
    # Was bei einer Störung festgehalten wird, siehe `befund/momentaufnahme.py`.
    "momentaufnahme": (
        "/50/6/0",
        "/50/26/0",
        "/52/15/0",
        "/52/16/0",
        "/52/12/0",
        "/52/13/0",
        "/52/14/0",
        "/52/72/0",
        "/51/37/0",
        "/52/50/0",
        "/52/56/0",
    ),
    "waermepumpe": {
        "vorlauf": "/52/15/0",
        "phase": "/50/6/0",
        "phasen_heizen": (4, 7),
        "luft": "/52/12/0",
        "leistung": "/50/26/0",
        "tageszaehler": {"q": "/52/60/0", "cop": "/52/87/0", "bh": "/52/51/0"},
        "ww_heute": "/52/62/0",
        # Dauerbetrieb: Starts, Volumenstrom gegen das aktuelle Minimum; mehr Starts je Stunde gibt Hinweis.
        "starts": ("/52/56/0",),
        "volumenstrom": "/52/72/0",
        "volumenstrom_min": "/51/37/0",
        "starts_je_stunde": 3,
    },
}
