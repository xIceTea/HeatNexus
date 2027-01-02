"""Die Beispielanlage für die Bilder in README und Dokumentation.

Einmal beschrieben, dreifach benutzt: Standbild und Bewegtbild des Schaubilds
(`build_schaubild_beispiel.py`, `build_schaubild_animation.py`) und der
Rundgang durch die Oberfläche (`build_panel_rundgang.py`). Sonst zeigte das
README drei verschiedene Häuser.

Die Anlage entspricht einer üblichen Installation: Kessel, Puffer, Heizkreis
mit Warmwasser und Zirkulation – jeweils mit ihrer Pumpe, denn ohne Pumpe
zeichnet das Schaubild keine Förderrichtung, und dazu das, was man an einer
Anlage wirklich abliest und bedient.

**Erfundene Werte, echte Struktur.** Kein Datenpunkt hier stammt von einer
Anlage des Nutzers; die Adressen und Namen sind die der Geräte-Datenbank, die
Zahlen sind gewählt.
"""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType

WURZEL = Path(__file__).resolve().parent.parent
KOMPONENTE = WURZEL / "custom_components" / "heatnexus"

__all__ = [
    "ENGLISCH",
    "KOMPONENTE",
    "SPRACHEN",
    "STANDBILD",
    "TEILE",
    "WURZEL",
    "anlage",
    "buch",
    "karte",
    "schema_modul",
    "teil",
    "teile",
    "text_in",
    "zustaende",
]


def schema_modul() -> ModuleType:
    """Das Paket `schema` laden – es kommt ohne Home Assistant aus."""
    paket = "heatnexus_beispiel"
    if (fertig := sys.modules.get(f"{paket}.schema")) is not None:
        return fertig
    ersatz = ModuleType(paket)
    ersatz.__path__ = [str(KOMPONENTE)]
    sys.modules[paket] = ersatz
    spec = importlib.util.spec_from_file_location(
        f"{paket}.schema",
        KOMPONENTE / "schema" / "__init__.py",
        submodule_search_locations=[str(KOMPONENTE / "schema")],
    )
    modul = importlib.util.module_from_spec(spec)
    sys.modules[f"{paket}.schema"] = modul
    spec.loader.exec_module(modul)
    return modul


def _eintrag(
    entity_id: str,
    name: str,
    *,
    zustand: str | None = None,
    einheit: str | None = None,
    kategorie: str | None = None,
    state_class: str | None = None,
    wert: float | None = None,
    attribute: dict | None = None,
) -> dict:
    """Eine Entität in der Form, die `dashboard._anlagen` liefert.

    ``zustand``, ``einheit`` und ``attribute`` liest nur der Rundgang: Sie
    füllen die nachgebildete Zustandstabelle von Home Assistant. Schaubild und
    Dashboard sehen sie nicht.
    """
    return {
        "entity_id": entity_id,
        "name": name,
        "kategorie": kategorie,
        "bereich": entity_id.split(".")[0],
        "hat_wert": zustand is not None,
        "wert": wert,
        "state_class": state_class,
        "schluessel": None,
        "zustand": zustand,
        "einheit": einheit,
        "attribute": attribute or {},
    }


def teil(name: str, fct: int, kennung: str, eintraege: list[dict]) -> dict:
    """Ein Anlagenteil mit seinen Entitäten."""
    return {
        "name": name,
        "id": kennung,
        "anlage_id": "steuerung",
        "fct_type": fct,
        "rang": 0,
        "symbol": "mdi:fire",
        "entitaeten": eintraege,
    }


TEILE = [
    teil(
        "PuroWIN",
        25,
        "geraet_kessel",
        [
            _eintrag(
                "sensor.kesseltemperatur_ist",
                "Kesseltemperatur Ist",
                zustand="72.4",
                einheit="°C",
                wert=72.4,
            ),
            _eintrag("sensor.kesselleistung", "Kesselleistung", zustand="38", einheit="%", wert=38),
            _eintrag("binary_sensor.kesselpumpe", "Kesselpumpe", zustand="on", wert=1),
            _eintrag("sensor.betriebsphase", "Betriebsphase", zustand="Leistungsbrand"),
            _eintrag(
                "sensor.abgastemperatur",
                "Abgastemperatur",
                zustand="142.0",
                einheit="°C",
                wert=142.0,
            ),
            _eintrag("sensor.aktueller_brennstoff", "Aktueller Brennstoff", zustand="Hackgut"),
            _eintrag("sensor.vorratsbehaelter", "Vorratsbehälter Status", zustand="voll"),
            _eintrag(
                "sensor.brennerstarts",
                "Brennerstarts",
                zustand="4128",
                state_class="total_increasing",
                wert=4128,
            ),
            _eintrag(
                "sensor.betriebsstunden",
                "Betriebsstunden",
                zustand="11840",
                einheit="h",
                state_class="total_increasing",
                wert=11840,
            ),
            _eintrag(
                "sensor.laufzeit_ascheentleerung",
                "Laufzeit bis Ascheentleerung",
                zustand="62",
                einheit="h",
                wert=62,
            ),
            _eintrag(
                "sensor.laufzeit_hauptreinigung",
                "Laufzeit bis Hauptreinigung",
                zustand="310",
                einheit="h",
                wert=310,
            ),
            _eintrag(
                "sensor.laufzeit_wartung",
                "Laufzeit bis Wartung",
                zustand="780",
                einheit="h",
                wert=780,
            ),
            _eintrag(
                "select.gewaehlter_brennstoff",
                "Gewählter Brennstoff",
                zustand="Hackgut",
                attribute={"options": ["Hackgut", "Pellets", "Späne"]},
            ),
            _eintrag("button.reinigung_durchgefuehrt", "Reinigung durchgeführt", zustand="unknown"),
            _eintrag(
                "button.hauptreinigung_durchgefuehrt",
                "Hauptreinigung durchgeführt",
                zustand="unknown",
            ),
            _eintrag("button.wartung_durchgefuehrt", "Wartung durchgeführt", zustand="unknown"),
            _eintrag("button.serviceausbrand", "Serviceausbrand starten", zustand="unknown"),
            _eintrag(
                "sensor.meldung_klartext",
                "Meldung Klartext",
                zustand="Kein Fehler",
                kategorie="diagnostic",
                attribute={"stoerung_aktiv": False},
            ),
        ],
    ),
    teil(
        "B-PLMi PUFFER",
        16,
        "geraet_puffer",
        [
            _eintrag(
                "sensor.puffer_oben",
                "Puffer oben Temperatur (TPE)",
                zustand="68.1",
                einheit="°C",
                wert=68.1,
            ),
            _eintrag(
                "sensor.puffer_unten",
                "Puffer unten Temperatur (TPA)",
                zustand="42.7",
                einheit="°C",
                wert=42.7,
            ),
            _eintrag("binary_sensor.pufferladepumpe", "Pufferladepumpe", zustand="on", wert=1),
        ],
    ),
    teil(
        "UMLZ HEIZKREIS",
        14,
        "geraet_heizkreis",
        [
            _eintrag(
                "climate.umlz_heizkreis",
                "UMLZ HEIZKREIS",
                zustand="heat",
                attribute={
                    "current_temperature": 21.5,
                    "temperature": 21.0,
                    "min_temp": 5,
                    "max_temp": 30,
                    "hvac_modes": ["heat", "off"],
                    "preset_mode": "1",
                    "preset_modes": ["0", "1", "2", "3", "4", "5", "6", "7"],
                    "friendly_name": "UMLZ HEIZKREIS",
                },
            ),
            _eintrag(
                "sensor.aussentemperatur", "Außentemperatur", zustand="2.4", einheit="°C", wert=2.4
            ),
            _eintrag(
                "sensor.vorlauftemperatur_ist",
                "Vorlauftemperatur Ist",
                zustand="45.0",
                einheit="°C",
                wert=45.0,
            ),
            _eintrag(
                "sensor.raumtemperatur_ist",
                "Raumtemperatur Ist",
                zustand="21.5",
                einheit="°C",
                wert=21.5,
            ),
            _eintrag("binary_sensor.heizkreispumpe", "Heizkreispumpe", zustand="on", wert=1),
            _eintrag(
                "select.betriebswahl",
                "Betriebswahl",
                zustand="Programm 1",
                attribute={
                    "options": [
                        "Standby",
                        "Programm 1",
                        "Programm 2",
                        "Heizbetrieb",
                        "Absenkbetrieb",
                        "WW-Betrieb",
                    ]
                },
            ),
            _eintrag("sensor.betriebsart", "Betriebsart", zustand="Heizbetrieb"),
            _eintrag(
                "sensor.heizprogramm",
                "Heizprogramm 1",
                zustand="aktiv",
                attribute={
                    "blocks": [
                        {
                            "weekdays": ["mo", "di", "mi", "do", "fr"],
                            "switchPoints": [
                                {"time": "05:30", "value": 21.0},
                                {"time": "22:00", "value": 18.0},
                            ],
                        },
                        {
                            "weekdays": ["sa", "so"],
                            "switchPoints": [
                                {"time": "07:00", "value": 21.5},
                                {"time": "23:00", "value": 18.0},
                            ],
                        },
                    ]
                },
            ),
            _eintrag(
                "number.uebersteuerung_temperatur",
                "Temperatur",
                zustand="21.0",
                einheit="°C",
                wert=21.0,
                attribute={"min": 5, "max": 30, "step": 0.5},
            ),
            _eintrag(
                "number.uebersteuerung_dauer",
                "Dauer",
                zustand="180",
                einheit="min",
                wert=180,
                attribute={"min": 0, "max": 600, "step": 10},
            ),
            # Warmwasser und Zirkulation hängen als Datenpunkte am Heizkreis.
            _eintrag(
                "sensor.ww_temperatur",
                "WW-Temperatur Aktueller Wert",
                zustand="51.2",
                einheit="°C",
                wert=51.2,
            ),
            _eintrag(
                "number.ww_temperatur_sollwert",
                "WW-Temperatur Sollwert",
                zustand="49.5",
                einheit="°C",
                wert=49.5,
                attribute={"min": 10, "max": 65, "step": 0.5},
            ),
            _eintrag("binary_sensor.ww_ladepumpe", "WW-Ladepumpe", zustand="off", wert=0),
            _eintrag("switch.ww_einmalladung", "WW Einmalladung", zustand="off", wert=0),
            _eintrag(
                "number.ww_einmalladung_temperatur",
                "WW Einmalladung Temperatur",
                zustand="65.0",
                einheit="°C",
                wert=65.0,
                attribute={"min": 10, "max": 70, "step": 0.5},
            ),
            _eintrag(
                "sensor.ww_zirkulation_ist",
                "WW-Zirkulation Ist-Temperatur",
                zustand="38.6",
                einheit="°C",
                wert=38.6,
            ),
            _eintrag(
                "binary_sensor.ww_zirkulationspumpe", "WW-Zirkulationspumpe", zustand="on", wert=1
            ),
            _eintrag("sensor.ww_kreis", "WW-Kreis", zustand="1", wert=1),
        ],
    ),
]


# Die Sprachen, in denen die Bilder entstehen; Deutsch ist die Quelle.
SPRACHEN = ("de", "en")

# Namen und Zustände der Beispielanlage auf Englisch. Wo die Geräte-Datenbank
# den Datenpunkt führt, steht ihr englischer Text, sonst der aus `sprachen/en.json`.
ENGLISCH = {
    "Kesselhaus": "Boiler house",
    "Kesseltemperatur Ist": "Boiler temp. current value",
    "Kesselleistung": "Boiler output",
    "Kesselpumpe": "Boiler pump",
    "Betriebsphase": "Operating phase",
    "Leistungsbrand": "Modulation mode",
    "Abgastemperatur": "Flue gas temperature",
    "Aktueller Brennstoff": "Current fuel",
    "Hackgut": "Wood chips normal",
    "Pellets": "Pellets",
    "Späne": "Wood chips dry",
    "Vorratsbehälter Status": "Status fuel hopper",
    "voll": "Fuel hopper full",
    "Brennerstarts": "Burner starts",
    "Betriebsstunden": "Operating hours",
    "Laufzeit bis Ascheentleerung": "Operating time until Remove ash",
    "Laufzeit bis Hauptreinigung": "Operating time until Main cleaning",
    "Laufzeit bis Wartung": "Operating time until Maintenance",
    "Gewählter Brennstoff": "Selected fuel",
    "Reinigung durchgeführt": "Cleaning done",
    "Hauptreinigung durchgeführt": "Main cleaning done",
    "Wartung durchgeführt": "Maintenance done",
    "Serviceausbrand starten": "Start service burn-off",
    "Meldung Klartext": "Message text",
    "Kein Fehler": "No fault",
    "Aschelade voll. Aschelade entleeren.": "Ash pan full. Empty the ash pan.",
    "Puffer oben Temperatur (TPE)": "Temperature accumulator sensor top",
    "Puffer unten Temperatur (TPA)": "Temperature accumulator sensor bottom",
    "Pufferladepumpe": "Accumulator tank charging pump",
    "Außentemperatur": "Outside temperature",
    "Vorlauftemperatur Ist": "Flow temperature Current value",
    "Raumtemperatur Ist": "Room temperature Current value",
    "Heizkreispumpe": "Heating circuit pump",
    "Betriebswahl": "Select mode",
    "Standby": "Stand-by",
    "Programm 1": "Program 1",
    "Programm 2": "Program 2",
    "Heizbetrieb": "Heating mode",
    "Absenkbetrieb": "Setback mode",
    "WW-Betrieb": "DHW operation",
    "Betriebsart": "Operating mode",
    "Warmwasser Einmalladung": "DHW single charge",
    "Heizprogramm 1": "Heating program 1",
    "aktiv": "active",
    "Temperatur": "Temperature",
    "Dauer": "Duration",
    "WW-Temperatur Aktueller Wert": "DHW temperature Current value",
    "WW-Temperatur Sollwert": "DHW temperature Setpoint",
    "WW-Ladepumpe": "DHW pump",
    "WW Einmalladung": "DHW single charge",
    "WW Einmalladung Temperatur": "DHW single charge temperature",
    "WW-Zirkulation Ist-Temperatur": "Temperature of DHW circulation Current value",
    "WW-Zirkulationspumpe": "DHW circulation pump",
    "WW-Kreis": "DHW circuit",
    # Räume der Automatik (`beispielautomatik.py`).
    "Wohnzimmer": "Living room",
    "Küche": "Kitchen",
    "Bad": "Bathroom",
}
# Dieselben Texte auf Niederländisch, für die Bilder der Projektseite.
NIEDERLAENDISCH = {
    "Kesselhaus": "Stookruimte",
    "Kesseltemperatur Ist": "Keteltemperatuur actueel",
    "Kesselleistung": "Ketelvermogen",
    "Kesselpumpe": "Ketelpomp",
    "Betriebsphase": "Bedrijfsfase",
    "Leistungsbrand": "Moduleren",
    "Abgastemperatur": "Rookgastemperatuur",
    "Aktueller Brennstoff": "Actuele brandstofsoort",
    "Hackgut": "Houtsnippers normaal",
    "Pellets": "Pellets",
    "Späne": "Houtsnippers droog",
    "Vorratsbehälter Status": "Status brandstofreservoir",
    "voll": "Reservoir vol",
    "Brennerstarts": "Branderstarts",
    "Betriebsstunden": "Bedrijfsuren",
    "Laufzeit bis Ascheentleerung": "Looptijd tot As verwijderen",
    "Laufzeit bis Hauptreinigung": "Looptijd tot Hoofdreiniging",
    "Laufzeit bis Wartung": "Looptijd tot Onderhoud",
    "Gewählter Brennstoff": "Gekozen brandstof",
    "Reinigung durchgeführt": "Reiniging uitgevoerd",
    "Hauptreinigung durchgeführt": "Hoofdreiniging uitgevoerd",
    "Wartung durchgeführt": "Onderhoud uitgevoerd",
    "Serviceausbrand starten": "Service-uitbranden starten",
    "Meldung Klartext": "Meldingstekst",
    "Kein Fehler": "Geen storing",
    "Aschelade voll. Aschelade entleeren.": "Aslade vol. Leeg de aslade.",
    "Puffer oben Temperatur (TPE)": "Buffertemperatuur boven",
    "Puffer unten Temperatur (TPA)": "Buffertemperatuur onder",
    "Pufferladepumpe": "Bufferlaadpomp",
    "Außentemperatur": "Buitentemperatuur",
    "Vorlauftemperatur Ist": "Aanvoer-temperatuur Actuele waarde",
    "Raumtemperatur Ist": "Kamerthermostaat Actuele waarde",
    "Heizkreispumpe": "CV groepspomp",
    "Betriebswahl": "Bedrijfskeuze",
    "Standby": "Standby",
    "Programm 1": "Programma 1",
    "Programm 2": "Programma 2",
    "Heizbetrieb": "Verwarmingsbedrijf",
    "Absenkbetrieb": "Nachtverlaging",
    "WW-Betrieb": "Boiler bedrijf",
    "Betriebsart": "Bedrijfsmodus",
    "Warmwasser Einmalladung": "Warm water eenmalige lading",
    "Heizprogramm 1": "Verwarmingsprogramma 1",
    "aktiv": "actief",
    "Temperatur": "Temperatuur",
    "Dauer": "Duur",
    "WW-Temperatur Aktueller Wert": "Boilertemperatuur Actuele waarde",
    "WW-Temperatur Sollwert": "Boilertemperatuur Gewenste waarde",
    "WW-Ladepumpe": "Boiler pomp",
    "WW Einmalladung": "WW eenmalige lading",
    "WW Einmalladung Temperatur": "WW eenmalige lading temperatuur",
    "WW-Zirkulation Ist-Temperatur": "Boiler circulatietemperatuur Actuele waarde",
    "WW-Zirkulationspumpe": "Boiler circulatiepomp",
    "WW-Kreis": "Boilercircuit",
    "Wohnzimmer": "Woonkamer",
    "Küche": "Keuken",
    "Bad": "Badkamer",
}
UEBERSETZUNG = {"en": ENGLISCH, "nl": NIEDERLAENDISCH}

# Auswahltexte, die eine englische Anlage mitliefert (`optionen`), aus der Geräte-Datenbank.
AUSWAHL_OID = {"sensor.betriebsart": "2/9", "select.betriebswahl": "3/50"}


def _auswahltexte(sprache: str) -> dict[str, dict[int, str]]:
    """Die Auswahltexte der Datenpunkte in `AUSWAHL_OID` in dieser Sprache."""
    datenbank = json.loads((KOMPONENTE / "device_db.json").read_text(encoding="utf-8"))
    tabellen = datenbank["sprachen"][sprache]["enums"]
    return {
        kennung: {int(wert): text for wert, text in tabellen[oid].items()}
        for kennung, oid in AUSWAHL_OID.items()
    }


def text_in(sprache: str, text: str | None) -> str | None:
    """Ein Name oder Zustand in der Sprache; Zahlen und `on`/`off` bleiben."""
    if sprache == "de" or text is None:
        return text
    return UEBERSETZUNG[sprache].get(text, text)


def teile(sprache: str = "de") -> list[dict]:
    """Die Anlagenteile in einer Sprache, so wie eine Anlage dieser Sprache sie meldet.

    Der deutsche Name bleibt als `name_de` stehen: Daran erkennen die Muster einen Datenpunkt.
    """
    if sprache == "de":
        return TEILE
    auswahl = _auswahltexte(sprache)
    fertig = copy.deepcopy(TEILE)
    for anlagenteil in fertig:
        for eintrag in anlagenteil["entitaeten"]:
            eintrag["name_de"] = eintrag["name"]
            eintrag["name"] = text_in(sprache, eintrag["name"])
            eintrag["zustand"] = text_in(sprache, eintrag["zustand"])
            if optionen := eintrag["attribute"].get("options"):
                eintrag["attribute"]["options"] = [text_in(sprache, o) for o in optionen]
            if eintrag["entity_id"] in auswahl:
                eintrag["optionen"] = auswahl[eintrag["entity_id"]]
    return fertig


def anlage(sprache: str = "de") -> dict:
    """Die Beispielanlage als Ganzes, wie `dashboard._anlagen` sie liefert."""
    return {
        "id": "anlage_kesselhaus",
        "name": text_in(sprache, "Kesselhaus"),
        "kesselwert": "leistung",
        "teile": teile(sprache),
    }


def buch(sprache: str = "de"):
    """Das Wörterbuch der Oberfläche als Aufruf, wie `texte.Woerterbuch` es für `en` liefert."""
    if sprache == "de":
        return None
    eintraege = json.loads(
        (KOMPONENTE / "sprachen" / f"{sprache}.json").read_text(encoding="utf-8")
    )
    return lambda text: eintraege.get(text, text)


def zustaende(ueberschreiben: dict[str, dict] | None = None, sprache: str = "de") -> dict:
    """Die Zustandstabelle von Home Assistant, nachgebildet.

    ``ueberschreiben`` setzt einzelne Zustände für ein einzelnes Bild – so
    entsteht aus derselben Anlage einmal der ruhige Betrieb und einmal die
    anliegende Störung.
    """
    tabelle: dict[str, dict] = {}
    for anlagenteil in teile(sprache):
        for eintrag in anlagenteil["entitaeten"]:
            attribute = {"friendly_name": eintrag["name"], **eintrag["attribute"]}
            if eintrag["einheit"]:
                attribute["unit_of_measurement"] = eintrag["einheit"]
            tabelle[eintrag["entity_id"]] = {
                "entity_id": eintrag["entity_id"],
                "state": eintrag["zustand"] if eintrag["zustand"] is not None else "unknown",
                "attributes": attribute,
            }
    for kennung, geaendert in (ueberschreiben or {}).items():
        eintrag = tabelle.setdefault(
            kennung, {"entity_id": kennung, "state": "unknown", "attributes": {}}
        )
        eintrag["state"] = text_in(sprache, geaendert.get("state", eintrag["state"]))
        eintrag["attributes"] = {**eintrag["attributes"], **geaendert.get("attributes", {})}
    return tabelle


# Werte für das Standbild des Schaubilds.
STANDBILD = {
    "sensor.kesseltemperatur_ist": "72,4 °C",
    "sensor.kesselleistung": "38 %",
    "sensor.puffer_oben": "68,1 °C",
    "sensor.puffer_unten": "42,7 °C",
    "sensor.vorlauftemperatur_ist": "45,0 °C",
    "sensor.raumtemperatur_ist": "21,5 °C",
    "sensor.ww_temperatur": "51,2 °C",
    "sensor.ww_zirkulation_ist": "38,6 °C",
}


def karte(sprache: str = "de") -> dict:
    """Das Schaubild der Beispielanlage, so wie es die Anlage bekäme."""
    ergebnis = schema_modul().anlagenschema(teile(sprache), buch=buch(sprache))
    if not ergebnis:
        raise SystemExit("Die Beispielanlage ergibt kein Schaubild.")
    return ergebnis
