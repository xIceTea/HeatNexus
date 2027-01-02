"""PuroWIN Hackgutkessel (fctType 25).

Modellname, Rang, Symbol, Schaubildteil und die kuratierte
Datenpunkttabelle dieser Baureihe.
"""

from __future__ import annotations

from . import brenner, quittung, statuszeilen

FCT_TYPE = 25
MODELL = "PuroWIN Hackgutkessel"
RANG = 10
SYMBOL = "mdi:fire"
SCHAUBILD = "kessel"
RUNDINSTRUMENTE: tuple[tuple[str, dict], ...] = (
    (
        "boiler_temperature",
        {"min": 0, "max": 95, "severity": {"green": 55, "yellow": 80, "red": 88}},
    ),
    ("boiler_power", {"min": 0, "max": 100}),
)

# Störcode, Softwarestand und die Lagerraumbefüllung stehen in keiner
# Bedienebene; das InfoWIN Touch zeigt sie trotzdem an.
EXTRA_OIDS: tuple[str, ...] = ("0/97", "2/0", "4/92", "39/107", "39/5")
STATUSZEILEN = statuszeilen.KESSEL
# Füllstand des Vorratsbehälters in Stufen; das Schaubild füllt damit den Behälter.
BEHAELTER = "39/76"
# Mit `39/59` Zuführsystem = 0 (nur Direktschnecke) hat der Kessel keinen Vorratsbehälter; `39/76` meldet dort dauernd 0.
OHNE_BEHAELTER = {"oid": "39/59", "ausser": ["0"]}

# Was diese Baureihe nur über den LON-Bus hergibt. Leer: Ihre Netzwerknamen
# tragen nichts bei, was nicht schon als Datenpunkt dasteht.
KESSELART: str | None = None

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
NAMEN: dict[str, str] = {
    # Am Touch „Zuführsystem“: 0 nur Direktschnecke, 1 Saugzuführung Hackgut, 2 Pellets.
    "39/59": "Zuführsystem",
    # „Gerätetyp" heißt auch 12/38; 39/61 meldet die Leistung in kW.
    "39/61": "Nennleistung",
    "43/103": "Wärmemengenzähler Auswahl",
    # Heißt wie `23/88` Saugzuggebläse Soll-Drehzahl; die Gruppe 39 führt die Testpunkte,
    # der Hersteller nennt diesen Aktorentest.
    "39/23": "Aktorentest Saugzuggebläse-Drehzahl",
    # Die Werksebene nennt den zweiten Zähler mit seiner Breite.
    "43/100": "Wärmemengenzähler 16 Bit",
    # Touch-Text der PuroWIN; die Anlage beantwortet die Adresse oft mit 409.
    "0/97": "Anlage Sollwert Warmwasserbetrieb",
    # Ohne Namen in der Gerätetabelle; so heißen sie in Windhagers Texten zu dieser Baureihe.
    "20/90": "NTC Reserve",
    "20/91": "Verbraucher Sollwerte Heizkreise",
    "20/92": "Verbraucher Sollwerte Warmwasser",
    "20/95": "EnergyMode",
    "20/102": "Aschetemperatur",
    "20/123": "Verbraucher Sollwerte Puffer",
    "39/13": "Ascheaustragung Motorstrom",
    "39/16": "Nachheizflächenreinigung Motorstrom",
    "39/34": "Stokerschnecke Netzspannung FU",
    "39/37": "Stokerschnecke Fehlercode FU",
    "39/38": "Stokerschnecke Motorstrom",
    "39/41": "RAS-Direktschnecke Fehlercode FU",
    "39/42": "RAS-Direktschnecke Motorstrom",
    "39/46": "RAS-Saugschnecke Motorstrom",
    "39/63": "Level-Control",
    "39/75": "Zustand Entaschung",
}

# An Anlagen mit mehreren Kesseln stellt das Bediengerät diese Werte selbst ein und hält sie gleich.
SCHREIBSPERRE: dict[str, str] = {
    "20/118": "mehrere Kessel",
    "2/72": "mehrere Kessel",
    "59/7": "mehrere Kessel",
}

# Diese Adressen liefert im Schongang der Störspeicher des Bediengeräts statt eines Abrufs.
AUS_STOERSPEICHER: tuple[str, ...] = ("2/0",)

NUR_BUS: tuple[str, ...] = ()

ENTITAETEN: list[dict] = [
    # --- Infoebene / Übersicht (read only) ---
    {"oid": "/0/7/0", "name": "Kesseltemperatur Ist", "platform": "temperature"},
    {"oid": "/1/7/0", "name": "Kesseltemperatur Soll", "platform": "temperature"},
    {
        "oid": "/0/9/0",
        "name": "Kesselleistung",
        "platform": "sensor",
        "unit": "%",
        "state_class": "measurement",
    },
    {"oid": "/0/11/0", "name": "Abgastemperatur", "platform": "temperature"},
    {"oid": "/0/45/0", "name": "Brennkammertemperatur", "platform": "temperature"},
    {
        "oid": "/0/42/0",
        "name": "O2 Signal",
        "platform": "sensor",
        "unit": "%",
        "state_class": "measurement",
    },
    {"oid": "/2/1/0", "name": "Betriebsphase", "platform": "enum_sensor", "enum": "2/1"},
    brenner.sensor(),
    {"oid": "/2/59/0", "name": "Betriebsart", "platform": "enum_sensor", "enum": "2/59"},
    {
        "oid": "/2/80/0",
        "name": "Brennerstarts",
        "platform": "sensor",
        "state_class": "total_increasing",
    },
    {
        "oid": "/2/81/0",
        "name": "Betriebsstunden",
        "platform": "sensor",
        "unit": "h",
        "state_class": "total_increasing",
    },
    # Restlaufzeiten: "measurement", damit Home Assistant sie in die Statistik
    # aufnimmt. Ohne state_class gäbe es keinen Langzeitverlauf und die
    # Auswertung "wann war zuletzt Ascheentleerung" wäre nicht möglich.
    {
        "oid": "/39/91/0",
        "name": "Laufzeit bis Ascheentleerung",
        "platform": "sensor",
        "unit": "h",
        "state_class": "measurement",
        "icon": "mdi:delete-clock-outline",
    },
    {
        "oid": "/39/92/0",
        "name": "Laufzeit bis Hauptreinigung",
        "platform": "sensor",
        "unit": "h",
        "state_class": "measurement",
        "icon": "mdi:vacuum",
    },
    {
        "oid": "/39/93/0",
        "name": "Laufzeit bis Wartung",
        "platform": "sensor",
        "unit": "h",
        "state_class": "measurement",
        "icon": "mdi:wrench-clock",
    },
    # Gepacktes Statusregister, Bedeutung der Bits unbekannt. Ohne Deutung ist
    # es kein Störungsmelder: Die Geräteklasse `problem` gehört an den Sensor
    # aus `FExxmsg`, der die Meldung im Klartext führt.
    {
        "oid": "/32/0/14",
        "name": "Statusregister",
        "platform": "binary_sensor",
        "category": "diagnostic",
    },
    # Name aus den Touch-Texten der PuroWIN.
    {
        "oid": "/0/97/0",
        "name": "Anlage Sollwert Warmwasserbetrieb",
        "platform": "sensor",
        "category": "diagnostic",
    },
    # Den Alarmcode führt `2/0` Alarmcode, wie am BioWIN.
    {
        "oid": "/2/0/0",
        "name": "Alarmcode",
        "platform": "sensor",
        # 65535 liegt über dem gemeldeten Bereich und steht für „kein Code".
        "max": 65534,
        "category": "diagnostic",
        "icon": "mdi:alert-circle-outline",
    },
    {
        "oid": "/4/92/0",
        "name": "Softwareversion",
        "platform": "string_sensor",
        "category": "diagnostic",
    },
    {
        "oid": "/39/61/0",
        "name": "Nennleistung",
        "platform": "sensor",
        "unit": "kW",
        "category": "diagnostic",
    },
    # --- Betreiberebene (operate, schreibbar) ---
    # „Reinigung bestätigen" gibt es weiter unten als einzelne Tasten je Arbeit
    # statt als Auswahlliste.
    {
        "oid": "/39/57/0",
        "name": "Aschetonne entleeren",
        "platform": "switch",
        "category": "config",
        "icon": "mdi:delete-empty",
    },
    {
        "oid": "/14/75/0",
        "name": "Korrektur Reinigungsintervall",
        "platform": "number",
        "unit": "%",
        "min": -50,
        "max": 50,
        "step": 10,
        "category": "config",
    },
    {
        "oid": "/14/19/0",
        "name": "Betriebsart Zuführung",
        "platform": "select",
        "enum": "14/19",
        "category": "config",
    },
    {
        "oid": "/14/11/0",
        "name": "Zuführung Freigabezeit Beginn",
        "platform": "time",
        "category": "config",
        "icon": "mdi:clock-start",
    },
    {
        "oid": "/14/10/0",
        "name": "Zuführung Freigabezeit Ende",
        "platform": "time",
        "category": "config",
        "icon": "mdi:clock-end",
    },
    {
        "oid": "/14/20/0",
        "name": "Zuführung Startzeit",
        "platform": "time",
        "category": "config",
        "icon": "mdi:clock-outline",
    },
    {
        "oid": "/40/69/0",
        "name": "Ascheaustragung Freigabezeit Beginn",
        "platform": "time",
        "category": "config",
        "icon": "mdi:clock-start",
    },
    {
        "oid": "/40/70/0",
        "name": "Ascheaustragung Freigabezeit Ende",
        "platform": "time",
        "category": "config",
        "icon": "mdi:clock-end",
    },
    {
        "oid": "/39/95/0",
        "name": "Brennstoffzuführung anfordern",
        "platform": "switch",
        "category": "config",
        "icon": "mdi:pine-tree-box",
    },
    {
        "oid": "/38/127/0",
        "name": "Aktueller Brennstoff",
        "platform": "enum_sensor",
        "enum": "38/127",
    },
    # Achtung: Wechsel wird erst nach Aus-/Einschalten am Hauptschalter wirksam
    {
        "oid": "/38/126/0",
        "name": "Gewählter Brennstoff",
        "platform": "select",
        "enum": "38/126",
        "category": "config",
    },
    # Die Anlage meldet hier eine Restlaufzeit in Minuten, keinen Schalter:
    # `typeId 4`, Einheit min, schreibgeschützt. 0 heißt, die Funktion steht.
    {
        "oid": "/9/90/0",
        "name": "Kaminkehrer",
        "platform": "sensor",
        "unit": "min",
        "device_class": "duration",
        "state_class": "measurement",
        "category": "diagnostic",
        "icon": "mdi:account-hard-hat",
    },
    {
        "oid": "/10/110/0",
        "name": "Kaminkehrer Leistung",
        "platform": "number",
        "unit": "%",
        "min": 30,
        "max": 100,
        "step": 1,
        "category": "config",
    },
    # Die Frist, nach der die Kaminkehrerfunktion von selbst endet; `9/90`
    # zählt von hier herunter. Grenzen und Einheit meldet die Anlage selbst,
    # den Schreibschutz ebenso.
    {
        "oid": "/37/53/0",
        "name": "Kaminkehrer Laufzeit",
        "platform": "number",
        "unit": "min",
        "device_class": "duration",
        "min": 0,
        "max": 240,
        "step": 1,
        "category": "config",
        "poll_class": "slow",
    },
    # Sondenumschaltung (nur bei Saugzuführung mit Sonden vorhanden,
    # nicht vorhandene OIDs werden bei der Discovery automatisch entfernt)
    {
        "oid": "/43/34/0",
        "name": "Sonde 1",
        "platform": "select",
        "enum": "43/34",
        "category": "config",
    },
    {
        "oid": "/43/35/0",
        "name": "Sonde 2",
        "platform": "select",
        "enum": "43/34",
        "category": "config",
    },
    {
        "oid": "/43/36/0",
        "name": "Sonde 3",
        "platform": "select",
        "enum": "43/34",
        "category": "config",
    },
    {
        "oid": "/43/37/0",
        "name": "Sonde 4",
        "platform": "select",
        "enum": "43/34",
        "category": "config",
    },
    {
        "oid": "/43/38/0",
        "name": "Sonde 5",
        "platform": "select",
        "enum": "43/34",
        "category": "config",
    },
    {
        "oid": "/43/39/0",
        "name": "Sonde 6",
        "platform": "select",
        "enum": "43/34",
        "category": "config",
    },
    {
        "oid": "/43/40/0",
        "name": "Sonde 7",
        "platform": "select",
        "enum": "43/34",
        "category": "config",
    },
    {
        "oid": "/43/41/0",
        "name": "Sonde 8",
        "platform": "select",
        "enum": "43/34",
        "category": "config",
    },
    {
        "oid": "/43/79/0",
        "name": "Sonden zurücksetzen",
        "platform": "button",
        "press_value": "1",
        "category": "config",
        "icon": "mdi:restore",
    },
    {
        "oid": "/39/76/0",
        "name": "Vorratsbehälter Status",
        "platform": "enum_sensor",
        "enum": "39/76",
    },
    # Betriebswahl 9/75 kennt mehrere Eingriffe (6 Serviceausbrand, 7
    # Lagerraum befüllen). Je Eingriff eine eigene Taste: In einer Auswahlliste
    # liegt der Serviceausbrand einen Fehlgriff vom Bunkerbefüllen entfernt.
    {
        "oid": "/9/75/0",
        "name": "Serviceausbrand starten",
        "platform": "button",
        "nachlesen": ("2/1",),
        "press_value": "6",
        "category": "config",
        "icon": "mdi:fire-alert",
    },
    # „Kessel EIN/AUS" ist am InfoWIN Touch der oberste Menüpunkt überhaupt –
    # und fehlte hier. Betriebswahl 0 ist AUS, 1 ist EIN; alles darüber sind
    # Sonderbetriebsarten, in denen der Kessel ebenfalls nicht aus ist.
    {
        "oid": "/9/75/0",
        "name": "Kessel",
        "platform": "switch",
        "key_suffix": "ein_aus",
        # `9/75` ist ein Befehlsregister. Der Zustand steht in der Betriebsart
        # `2/59`; 0 heißt ausgeschaltet, 1 Abschaltvorgang.
        "zustand": "2/59",
        "zustand_aus": (0, 1),
        "poll_class": "fast",
        "category": "config",
        "icon": "mdi:power",
    },
    # Kaminkehrer (3) und Lagerraumbefüllung (7) halten die Betriebswahl, bis
    # jemand zurückschaltet. Je Eingriff eine Taste zum Starten und eine, die
    # mit 1 in den normalen Betrieb zurückkehrt; ob er läuft, zeigt `2/59`.
    {
        "oid": "/9/75/0",
        "name": "Kaminkehrer starten",
        "platform": "button",
        "nachlesen": ("9/90", "2/1", "2/59"),
        "press_value": "3",
        # Wie am Touch nicht bei `2/59` Betriebsart = 2 Festbrennstoff-/Pufferbetrieb; Beenden geht immer.
        "freigabe": {"2/59": {"ausser": ("2",)}},
        "key_suffix": "kaminkehrer",
        "category": "config",
        "icon": "mdi:account-hard-hat",
    },
    {
        "oid": "/9/75/0",
        "name": "Kaminkehrer beenden",
        "platform": "button",
        "nachlesen": ("9/90", "2/1"),
        "press_value": "1",
        "key_suffix": "kaminkehrer_aus",
        "category": "config",
        "icon": "mdi:account-hard-hat",
    },
    {
        "oid": "/9/75/0",
        "name": "Lagerraumbefüllung anfordern",
        "platform": "button",
        "nachlesen": ("39/5", "39/107"),
        "press_value": "7",
        "key_suffix": "befuellen",
        "category": "config",
        "icon": "mdi:warehouse",
    },
    {
        "oid": "/9/75/0",
        "name": "Lagerraumbefüllung beenden",
        "platform": "button",
        "nachlesen": ("39/5", "39/107"),
        "press_value": "1",
        "key_suffix": "befuellen_aus",
        "category": "config",
        "icon": "mdi:warehouse",
    },
    *quittung.tasten(quittung.PUROWIN),
    {
        "oid": "/9/75/0",
        "name": "Betriebswahl Kessel",
        "platform": "enum_sensor",
        "enum": "9/75",
        "key_suffix": "status",
        "category": "diagnostic",
    },
]

# Was der Befund auswertet; die PuroWIN zählt keinen Brennstoff.
BEFUND = {
    # Was bei einer Störung festgehalten wird, siehe `befund/momentaufnahme.py`.
    "momentaufnahme": (
        "/2/1/0",
        "/2/59/0",
        "/0/7/0",
        "/1/7/0",
        "/0/9/0",
        "/0/11/0",
        "/0/45/0",
        "/0/42/0",
        "/23/88/0",
        "/23/89/0",
        "/2/80/0",
        "/2/81/0",
    ),
    "pflege": (
        # `41/51` Streikbetrieb: Bleibt die Reinigung liegen, geht der Kessel in den Notbetrieb.
        {
            "art": "asche",
            "weise": "zaehler",
            "adresse": "/39/91/0",
            "streik": "/41/51/0",
        },
        # Läuft die Zeit bis zur Asche ab und bleiben hier unter 90 % ihres Intervalls, meldet der Kessel
        # beides zugleich. `39/57` Aschetonne entleeren gibt es nur mit Aschetonne; dann gilt das nicht.
        {
            "art": "hauptreinigung",
            "weise": "zaehler",
            "adresse": "/39/92/0",
            "streik": "/41/51/0",
            "zugleich": {
                "mit": "asche",
                "anteil": 0.9,
                "korrektur": "/14/75/0",
                "ausser": "/39/57/0",
            },
        },
        # `40/28` Wartung Aus/Ein stellt die Meldung ab.
        {
            "art": "wartung",
            "weise": "zaehler",
            "adresse": "/39/93/0",
            "frist_monate": 3,
            "schalter": "/40/28/0",
        },
        # `9/90` Kaminkehrer Restlaufzeit hat eine Langzeitstatistik, `2/59` Betriebsart nicht.
        {
            "art": "kaminkehrer",
            "weise": "ereignis",
            "adresse": "/2/59/0",
            "restlaufzeit": "/9/90/0",
        },
    ),
    "abgas": {"bezug": "hauptreinigung"},
    # `38/81` Maximale Laufzeit im Modulationsbetrieb.
    "lauf": {
        "hoechstlaufzeit": {"grenzen": ("/38/81/0",)},
        # `37/46` Sollwert für Error 3980 und `37/20` Kesselminimaltemperatur wird nicht erreicht.
        "mindesttemperatur": {"grenze": "/37/46/0", "dauer": "/37/20/0"},
        # Blockaden von Stokerschnecke, Direktschnecke, Entaschung, Ascheaustragung und
        # Heizflächenreinigung, dazu Flammenabriss im Modulationsbetrieb.
        "zaehler": ("/40/44/0", "/40/45/0", "/40/53/0", "/40/60/0", "/40/61/0", "/37/8/0"),
    },
}
