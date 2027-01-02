"""BioWIN Pelletskessel (fctType 9).

Jeder Datenpunkt ist aus zwei unabhängigen Quellen belegt. Plattform und
Schreibrecht folgen den Metadaten, die BioWIN-Anlagen tatsächlich melden.
"""

from __future__ import annotations

from . import brenner, quittung, statuszeilen

FCT_TYPE = 9
MODELL = "BioWIN Pelletskessel"
# Geräteklasse aus der `programId`. Die Klasse 1415 ist der BioWIN 2.
MODELLE_JE_KLASSE: dict[str, str] = {"1415": "BioWIN 2 Pelletskessel"}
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

STATUSZEILEN = statuszeilen.KESSEL
# Befüllgrad des Vorratsbehälters am Kessel in Prozent; das Schaubild füllt ihn danach.
FUELLGRAD = "43/42"
# Die Restzeit bis zur Kaminkehrermessung und die Währung der Anlage stehen in ihren Menüs,
# in keiner Herstellerebene.
EXTRA_OIDS: tuple[str, ...] = ("43/20", "20/107")

# Was diese Baureihe nur über den LON-Bus hergibt. Die Brennkammertemperatur
# steht in der Serviceebene des Herstellers, wird als Datenpunkt aber nicht
# von jeder Anlage angeboten.
KESSELART: str | None = None

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
NAMEN: dict[str, str] = {
    "20/108": "Betriebszustand",
    # Ohne Herstellernamen; so trägt auch die Übersetzung den Namen des Touch.
    "43/20": "Restlaufzeit bis Messung Kaminkehrer",
    # Die Tabelle nennt hier nur den Messgrößenteil; wozu er gehört, sagt erst
    # die Einheit und der Bereich, den die Anlage meldet.
    "9/90": "Kaminkehrer Restlaufzeit",
    "12/98": "Saugzuggebläse Drehzahl Minimum",
    "12/99": "Saugzuggebläse Drehzahl Maximum",
    "12/100": "Fördermenge Bereich",
    "12/101": "Fördermenge Istwert",
    "12/104": "Fördermenge Korrektur",
    "14/79": "Heizflächenreinigung Beginn Sperrzeit",
    "14/80": "Heizflächenreinigung Dauer",
    # In der Tabelle heißt er wie der Heizkreismischer.
    "58/115": "Mischer Wärmeerzeuger",
    # „Gerätetyp" heißt auch 12/38; 39/61 meldet die Leistung in kW.
    "39/61": "Nennleistung",
    "43/103": "Wärmemengenzähler Auswahl",
    # Die Steuerung fragt „Vorratsbehälter befüllt?“; als Taste gilt die Aussage.
    "43/45": "Vorratsbehälter befüllt",
    # Heißt wie `23/88` Saugzuggebläse Soll-Drehzahl; die Gruppe 39 führt die Testpunkte,
    # der Hersteller nennt diesen Aktorentest.
    "39/23": "Aktorentest Saugzuggebläse-Drehzahl",
    # Die Werksebene nennt den zweiten Zähler mit seiner Breite.
    "43/100": "Wärmemengenzähler 16 Bit",
    # Die Brennstoffmenge gibt es je Wochenbehälter.
    "42/31": "Brennstoffmenge nach IN 581 Wochenbehälter 1",
    "42/32": "Brennstoffmenge nach IN 581 Wochenbehälter 2",
    # Ohne Namen in der Gerätetabelle; so heißen sie in Windhagers Texten zu dieser Baureihe.
    "20/90": "NTC Reserve",
    "20/91": "Verbraucher Sollwerte Heizkreise",
    "20/92": "Verbraucher Sollwerte Warmwasser",
    "20/95": "EnergyMode",
    "20/102": "Thermoelement Reserve",
    "20/123": "Verbraucher Sollwerte Puffer",
    "39/13": "Ascheaustragung Motorstrom",
    "39/16": "Nachheizflächenreinigung Motorstrom",
    "39/75": "Zustand Entaschung",
    "43/0": "Förderschnecke Motorstrom",
    "43/3": "Primärzündung 2 Zündstrom",
    "43/21": "Modulation Grenztemperatur",
    "43/23": "Modulation Laufzeit bis Entaschung",
    "43/26": "Solltemperatur Brennkammer",
    "50/8": "WEZ Verfügbar",
    "50/9": "WEZ Freigabe",
    # Ohne Namen in der Gerätetabelle. „Brennkammertemperatur“ heißt schon der Messwert, den das
    # Schaubild am Namen erkennt; der um die Kesseltemperatur bereinigte Wert `43/12` heißt deshalb anders.
    "20/100": "EnergyHold Heizkreis",
    "20/101": "EnergyHold Warmwasser",
    "20/117": "EnergyHold Kaskadenstatus",
    "39/60": "Solltemperatur Kesselregler",
    "39/77": "Zustand Saugzuführung",
    "39/99": "Kaskade Kessel-Solltemperatur",
    "39/102": "Kaskade Wärmeanforderung",
    "39/111": "Spannung Analogeingang",
    "43/2": "Brennstoffmenge bis Hauptreinigung",
    "43/6": "Brennraum-Unterdruck bei Fehler",
    "43/8": "Soll-Brennstoffmenge",
    "43/9": "PWM Förderschnecke",
    "43/12": "Temperatur Brennkammer kompensiert",
    "43/13": "Fördermenge berechnet Minimum",
    "43/14": "Fördermenge berechnet Maximum",
    "43/15": "Brennstoffmenge Reinigung berechnet",
    "43/16": "Brennstoffmenge seit letzter Reinigung",
    "43/17": "Brennstoffmenge bis Reinigung",
    "43/33": "Anzahl Sonden",
    # Kein reiner Erfolgszähler: Auch eine fehlgeschlagene Befüllung erhöht ihn.
    "43/52": "Anzahl Befüllungen Sonde 1",
    "43/53": "Anzahl Befüllungen Sonde 2",
    "43/54": "Anzahl Befüllungen Sonde 3",
    "43/55": "Anzahl Befüllungen Sonde 4",
    "43/56": "Anzahl Befüllungen Sonde 5",
    "43/57": "Anzahl Befüllungen Sonde 6",
    "43/58": "Anzahl Befüllungen Sonde 7",
    "43/59": "Anzahl Befüllungen Sonde 8",
    "43/68": "Fehlgeschlagene Befüllungen Sonde 1",
    "43/69": "Fehlgeschlagene Befüllungen Sonde 2",
    "43/70": "Fehlgeschlagene Befüllungen Sonde 3",
    "43/71": "Fehlgeschlagene Befüllungen Sonde 4",
    "43/72": "Fehlgeschlagene Befüllungen Sonde 5",
    "43/73": "Fehlgeschlagene Befüllungen Sonde 6",
    "43/74": "Fehlgeschlagene Befüllungen Sonde 7",
    "43/75": "Fehlgeschlagene Befüllungen Sonde 8",
    "43/93": "Netzfrequenz",
}

# An Anlagen mit mehreren Kesseln stellt das Bediengerät diese Werte selbst ein und hält sie gleich.
SCHREIBSPERRE: dict[str, str] = {
    "20/118": "mehrere Kessel",
    "2/72": "mehrere Kessel",
    "59/7": "mehrere Kessel",
}

# Texte des Touch, die nur an dieser Baureihe gelten. Bei 6 zeigt er an der Hybridanlage
# einen anderen Text als neben einem Holzkessel; der Wert behält deshalb seine Nummer.
AUSWAHLTEXTE: dict[str, dict[int, str]] = {
    "59/7": {
        0: "Auto",
        1: "Auto + Puffer",
        2: "Auto + Umschaltung + Puffer",
        3: "Auto + Puffer + Zusatzkessel",
        4: "Auto + Umschaltung + Puffer + Zusatzkessel",
        5: "Auto + Umschaltung + Zusatzkessel",
        7: "Manuell + Puffer + Umschaltung + Auto",
    },
}

# Diese Adressen liefert im Schongang der Störspeicher des Bediengeräts statt eines Abrufs.
AUS_STOERSPEICHER: tuple[str, ...] = ("2/0",)

NUR_BUS: tuple[str, ...] = ("Brennkammertemperatur", "Gebläsedrehzahl", "Pelletsvorrat")

# Errechnete Werte, die die Steuerung ohne Schreibschutz meldet. Der Befüllgrad
# kehrt auf 100 % zurück, wenn der Warnlevel `43/77` gesetzt wird.
NUR_ANZEIGE: tuple[str, ...] = ("43/42", "43/78")

# Jeder Eintrag ist doppelt belegt: über die `overview`-Ebene des Herstellers
# und über ein öffentliches BioWIN-II-Projekt an einer laufenden Anlage. Die
# Wartungszähler liegen anders als beim PuroWIN (20/61..63 statt 39/91..93).
ENTITAETEN: list[dict] = [
    # --- Titelbild / Infoebene (read only) ---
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
    {
        "oid": "/0/22/0",
        "name": "Pumpensteuerung Drehzahl",
        "platform": "sensor",
        "unit": "%",
        "state_class": "measurement",
    },
    # Restlaufzeiten: "measurement" wie beim PuroWIN – nur so entsteht ein
    # Langzeitverlauf, aus dem sich ablesen lässt, wann zuletzt gereinigt
    # wurde. Die Adressen sind die des BioWIN, nicht die des PuroWIN.
    {
        "oid": "/20/61/0",
        "name": "Laufzeit bis Reinigung",
        "platform": "sensor",
        "unit": "h",
        "state_class": "measurement",
        "icon": "mdi:broom",
    },
    {
        "oid": "/20/62/0",
        "name": "Laufzeit bis Hauptreinigung",
        "platform": "sensor",
        "unit": "h",
        "state_class": "measurement",
        "icon": "mdi:vacuum",
    },
    {
        "oid": "/20/63/0",
        "name": "Laufzeit bis Wartung",
        "platform": "sensor",
        "unit": "h",
        "state_class": "measurement",
        "icon": "mdi:wrench-clock",
    },
    {
        "oid": "/23/100/0",
        "name": "Brennstoffverbrauch seit Befüllung",
        "platform": "sensor",
        "icon": "mdi:sack",
    },
    {
        "oid": "/23/103/0",
        "name": "Brennstoffverbrauch gesamt",
        "platform": "sensor",
        "icon": "mdi:sack",
    },
    # Der Code gehört zur Diagnose; Text und Abhilfe liefert der Meldungs-Klartext.
    {
        "oid": "/2/0/0",
        "name": "Alarmcode",
        "platform": "sensor",
        # 65535 liegt über dem gemeldeten Bereich und steht für „kein Code".
        "max": 65534,
        "category": "diagnostic",
        "icon": "mdi:alert-circle-outline",
    },
    # Restzeit bis zur Abgasmessung im Kaminkehrerbetrieb, wie im Kaminkehrerdialog des Touch;
    # 0 heißt bereit. Über 15 meldet die Anlage nur die Platzhaltermarke.
    {
        "oid": "/43/20/0",
        "name": "Restlaufzeit bis Messung Kaminkehrer",
        "platform": "sensor",
        "unit": "min",
        "max": 15,
        "device_class": "duration",
        "state_class": "measurement",
        "category": "diagnostic",
        "icon": "mdi:account-hard-hat",
    },
    # Betreiberebene beider BioWIN-Geräteklassen, an der Anlage schreibbar.
    # Meldet die Steuerung Schreibschutz, entsteht daraus die Anzeige.
    {
        "oid": "/14/19/0",
        "name": "Betriebsart Zuführung",
        "platform": "select",
        "enum": "14/19",
        "category": "config",
        "icon": "mdi:transfer",
    },
    # Quittiert die Befüllung des Vorratsbehälters wie das Menü am Gerät. Laut Anleitung
    # gibt es das Menü nur bei Tages- oder Wochenbehälter (`42/18` = 1 oder 2); bei einer
    # Saugturbine bleibt die Taste deshalb gesperrt.
    {
        "oid": "/43/45/0",
        "name": "Vorratsbehälter befüllt",
        "platform": "button",
        "nachlesen": ("23/100", "43/42"),
        "press_value": "1",
        "freigabe": {"42/18": ("1", "2")},
        "category": "config",
        "icon": "mdi:silo",
    },
    *quittung.tasten(quittung.BIOWIN),
]

# Diese Kessel zählen den Brennstoff bis zur Pflege und zeigen ihn als Stunden bei fester Leistung.
# Wo eine Software doch Betriebsstunden zählt, ist das gelernte Verhältnis 1.
_nach_menge = ("1403", "1407", "140a", "140b", "140c", "1415")

# Was der Befund auswertet. Die Intervalle der Restzähler hängen von Kesselgröße und Ausführung
# ab; nach der Meldung „Wartung“ nennen die Windhager-Anleitungen drei Monate Frist.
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
        "/23/88/0",
        "/23/89/0",
        "/23/103/0",
        "/2/80/0",
        "/2/81/0",
    ),
    "pflege": (
        # `41/51` Streikbetrieb: Bleibt die Reinigung liegen, geht der Kessel in den Notbetrieb.
        {
            "art": "reinigung",
            "weise": "zaehler",
            "adresse": "/20/61/0",
            "streik": "/41/51/0",
            "streik_klassen": ("1415",),
            "notbetrieb_nach_h": 100.0,
            "nach_menge": _nach_menge,
        },
        {
            "art": "hauptreinigung",
            "weise": "zaehler",
            "adresse": "/20/62/0",
            "streik": "/41/51/0",
            "streik_klassen": ("1415",),
            "notbetrieb_nach_h": 100.0,
            "nach_menge": _nach_menge,
        },
        # `40/28` Wartung Aus/Ein stellt die Meldung ab.
        {
            "art": "wartung",
            "weise": "zaehler",
            "adresse": "/20/63/0",
            "frist_monate": 3,
            "schalter": "/40/28/0",
            "nach_menge": _nach_menge,
        },
        # `43/95` Brennstoffmenge bis Ascheaustragung zählt in kg herunter.
        {"art": "ascheaustragung", "weise": "selbst", "adresse": "/43/95/0"},
        # `9/90` Kaminkehrer Restlaufzeit hat eine Langzeitstatistik, `2/59` Betriebsart nicht.
        {
            "art": "kaminkehrer",
            "weise": "ereignis",
            "adresse": "/2/59/0",
            "restlaufzeit": "/9/90/0",
        },
    ),
    "abgas": {"bezug": "hauptreinigung"},
    # Ab Werk führt die BioWIN den Brennstoffverbrauch gesamt in Tonnen.
    "brennstoff": {"zaehler": "/23/103/0", "weise": "zaehler"},
    # Die Anleitung der BioWIN 2 führt `20/28` Minimale Laufzeit als Kesseleinstellung, ab Werk
    # 60 Minuten; darunter je Start meldet der Befund einen Hinweis. Die Einstellungen nennt das „?“.
    "takt": {
        "grenze_h": 1.0,
        "klassen": ("1415",),
        "einstellungen": ("/9/21/0", "/12/39/0", "/37/11/0"),
    },
    # Stunden, die eine Vollbefüllung bei Nennleistung reicht, je Größe in kW laut Anleitung der BioWIN 2.
    "zufuehrung": {"klassen": ("1415",), "brenndauer_h": {10: 19, 15: 14, 21: 10, 26: 8}},
    # Die Höchstlaufzeit in Modulation hängt an `14/76` Profil Entaschung; `41/79` bis `41/82` führen sie.
    "lauf": {
        "klassen": ("1415",),
        "hoechstlaufzeit": {
            "stufe": "/14/76/0",
            "grenzen": ("/41/79/0", "/41/80/0", "/41/81/0", "/41/82/0"),
        },
        # Ohne einen Lauf bis zu dieser Kesseltemperatur gibt der Befund einen Hinweis.
        "kessel_mindest_c": 60.0,
        # `37/46` Sollwert für Error 3980 und `37/20` Kesselminimaltemperatur wird nicht erreicht.
        "mindesttemperatur": {"grenze": "/37/46/0", "dauer": "/37/20/0"},
        # Blockaden von Stokerschnecke, Entaschung, Ascheaustragung und Heizflächenreinigung,
        # dazu Grenztemperatur und Grenzdruck in Modulation unterschritten.
        "zaehler": ("/40/44/0", "/40/53/0", "/40/60/0", "/40/61/0", "/43/31/0", "/43/32/0"),
    },
}
