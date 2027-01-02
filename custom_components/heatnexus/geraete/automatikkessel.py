"""Automatik- und Zusatzkessel (fctType 10).

Ohne kuratierte Tabelle: Alles kommt aus den Menü-Ebenen der Anlage. Die
Übersichtsebene des Herstellers hebt Kesseltemperatur und Betriebsart auf info.
"""

from __future__ import annotations

from . import brenner, statuszeilen

FCT_TYPE = 10
MODELL = "Automatik-/Zusatzkessel"
# Geräteklasse aus der `programId`. Die Klasse 2009 ist der LogWIN, 1409 sein Vorgänger.
MODELLE_JE_KLASSE: dict[str, str] = {
    "1409": "LogWIN Holzvergaserkessel",
    "2009": "LogWIN Holzvergaserkessel",
}
RANG = 14
SYMBOL = "mdi:fire"
SCHAUBILD = "kessel"

STATUSZEILEN = statuszeilen.KESSEL
# Die Istdrehzahl des Saugzugs steht in der Datenpunktliste der Steuerung, in keinem Menü;
# Restzeit bis zur Kaminkehrermessung, Kesseltür und Währung im Menü, in keiner Herstellerebene.
EXTRA_OIDS: tuple[str, ...] = ("23/89", "43/20", "46/65", "20/107")
KESSELART: str | None = None

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
# Der Kesselmischer heißt in der Tabelle wie der Heizkreismischer.
NAMEN: dict[str, str] = {
    "20/108": "Betriebszustand",
    # Ohne Herstellernamen; so trägt auch die Übersetzung den Namen des Touch.
    "43/20": "Restlaufzeit bis Messung Kaminkehrer",
    "0/7": "Kesseltemperatur Ist",
    "58/115": "Mischer Wärmeerzeuger",
    # „Gerätetyp" heißt auch 12/38; 39/61 meldet die Leistung in kW.
    "39/61": "Nennleistung",
    "43/103": "Wärmemengenzähler Auswahl",
    "12/105": "Elektrische Zündung",
    "46/103": "Zündzeit Vorgabe",
    "46/104": "Zündmodus",
    # `46/65` Kesseltür = 1: Tür offen bei heißem Kessel; der Touch zeigt dann „Türen schließen“.
    "46/65": "Türen schließen",
    # Heißt wie `23/88` Saugzuggebläse Soll-Drehzahl; die Gruppe 39 führt die Testpunkte,
    # der Hersteller nennt diesen Aktorentest.
    "39/23": "Aktorentest Saugzuggebläse-Drehzahl",
    # Die Werksebene nennt den zweiten Zähler mit seiner Breite.
    "43/100": "Wärmemengenzähler 16 Bit",
    # Ohne Namen in der Gerätetabelle; so heißen sie in Windhagers Texten zu dieser Baureihe.
    "20/90": "NTC Reserve",
    "20/102": "Thermoelement Reserve",
}

# Abweichend benannte Brennerphase aus `20/108`: Bei zu heißem Kessel steht das Gebläse des LogWIN.
BRENNERPHASEN_JE_KLASSE: dict[str, dict[int, str]] = {
    "1409": {0x0220: "geblaese_aus"},
    "2009": {0x0220: "geblaese_aus"},
}

TABELLEN: dict[str, dict[int, str]] = {
    "46/104": {
        0: "Keine Zündung",
        1: "Sofort",
        2: "Automatisch",
        3: "Sperrzeit",
        4: "Zünden per App",
    },
}

# An Anlagen mit mehreren Kesseln stellt das Bediengerät diese Werte selbst ein und hält sie gleich.
SCHREIBSPERRE: dict[str, str] = {
    "20/118": "mehrere Kessel",
    "2/72": "mehrere Kessel",
    "59/7": "mehrere Kessel",
}

# Texte des Touch, die nur an dieser Baureihe gelten.
AUSWAHLTEXTE: dict[str, dict[int, str]] = {
    "59/7": {
        1: "Manuell + Puffer",
        3: "Manuell + Puffer + Zusatzkessel",
        4: "Manuell + Puffer + Umschaltung + Zusatzkessel",
        6: "Manuell + Puffer + Auto",
        7: "Manuell + Puffer + Umschaltung + Auto",
        8: "WP + Puffer + Manuell",
    },
}

# Diese Adressen liefert im Schongang der Störspeicher des Bediengeräts statt eines Abrufs.
AUS_STOERSPEICHER: tuple[str, ...] = ("2/0",)

NUR_BUS: tuple[str, ...] = ()

# Zündung des LogWIN 2025 über die Zündoption `46/100`. Bedienbar nur bei
# eingeschalteter elektrischer Zündung (`12/105`) und in Standby, Zündphase oder
# „Zündung bereit" (`2/1` = 3, 6, 13); ein brennender Kessel wird nicht gezündet.
_zuendbereit = {"12/105": ("1",), "2/1": ("3", "6", "13")}
# Abbrechen geht nur, solange ein Zündauftrag läuft (`46/104` Zündmodus ≠ 0 Keine Zündung), wie am Touch.
_zuendung_laeuft = {**_zuendbereit, "46/104": ("1", "2", "3", "4")}
_nachlesen = ("46/104", "2/1")


def _zuendtaste(name: str, wert: str, endung: str, icon: str, freigabe: dict) -> dict:
    return {
        "oid": "/46/100/0",
        "name": name,
        "platform": "button",
        "press_value": wert,
        "key_suffix": endung,
        "klassen": ("2009",),
        "freigabe": freigabe,
        "nachlesen": _nachlesen,
        "category": "config",
        "icon": icon,
    }


ENTITAETEN: list[dict] = [
    brenner.sensor(festbrennstoff=True, klassen=("1409", "2009")),
    # Die Betriebsphase selbst ohne Zusatz, damit ihre Kennung aus den Menüs erhalten bleibt.
    {
        "oid": "/2/1/0",
        "name": "Betriebsphase",
        "platform": "auto",
        "enum": "2/1",
        "klassen": ("1409", "2009"),
    },
    _zuendtaste("Sofort zünden", "2", "zuenden_sofort", "mdi:fire", _zuendbereit),
    _zuendtaste("Automatisch zünden", "4", "zuenden_automatisch", "mdi:fire-circle", _zuendbereit),
    # Sperren bis zu Datum und Uhrzeit, die vorher an `46/102` und `46/101` stehen.
    _zuendtaste("Zündung sperren bis", "3", "zuendung_sperren", "mdi:fire-off", _zuendbereit),
    _zuendtaste(
        "Zündung abbrechen", "0", "zuendung_abbrechen", "mdi:close-circle", _zuendung_laeuft
    ),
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
    {
        "oid": "/46/101/0",
        "name": "Zündung um",
        "platform": "time",
        "klassen": ("2009",),
        "freigabe": {"12/105": ("1",)},
        "category": "config",
        "icon": "mdi:clock-outline",
    },
    {
        "oid": "/46/102/0",
        "name": "Zündung am",
        "platform": "date",
        "klassen": ("2009",),
        "freigabe": {"12/105": ("1",)},
        "category": "config",
        "icon": "mdi:calendar",
    },
]

# Was der Befund je Geräteklasse auswertet. Der LogWIN zählt keine Pflege; seine Anleitung
# nennt wöchentlich und jährlich. Er wertet keine Leistung aus und zählt Anheizvorgänge.
BEFUND = {
    # Was bei einer Störung festgehalten wird, siehe `befund/momentaufnahme.py`.
    "momentaufnahme": (
        "/2/1/0",
        "/2/59/0",
        "/0/7/0",
        "/1/7/0",
        "/0/11/0",
        "/0/45/0",
        "/0/42/0",
        "/23/88/0",
        "/23/89/0",
        "/46/65/0",
        "/20/112/0",
        "/2/81/0",
    ),
    "kalenderpflege": {
        "2009": (
            {"art": "asche", "weise": "kalender", "intervall_tage": 7},
            {"art": "jahresreinigung", "weise": "kalender", "intervall_tage": 365},
        ),
    },
    "abgas": {"bezug": "jahresreinigung", "klassen": ("2009",), "ohne_leistung": True},
    "brennstoff": {"zaehler": "/20/112/0", "weise": "anheizen"},
}
