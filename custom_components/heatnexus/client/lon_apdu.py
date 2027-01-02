"""Anfragen an den LON-Bus bauen und Antworten in den Datensatz der REST-Schnittstelle wandeln.

Reine Funktionen ohne Netz. Kessel antworten über Datenpunktnummern (DAP, höchstes Byte zuerst),
Module über eBus-Rahmen mit der ganzen Adresse (niedrigstes Byte zuerst).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
import json
import math
from pathlib import Path
import struct
from typing import Any, NamedTuple

_ORDNER = Path(__file__).parent.parent
_DAP = json.loads((_ORDNER / "lon_dap.json").read_text("utf-8"))
_GRENZEN = json.loads((_ORDNER / "lon_grenzen.json").read_text("utf-8"))

DAP, EBUS = 0x0B, 0x0E
DAP_LESEN, DAP_ANTWORT, DAP_FEHLT = 0x02, (0x01, 0x02), 0x04
EBENEN, BESCHREIBUNG, WERT, SCHREIBEN = 0x20, 0x21, 0x22, 0x23
# Der einzige Wert, den die Bridge schreibt: `3/58` Behaglichkeit Korrekturwert, in Zehntel Kelvin.
KORREKTUR, KORREKTUR_MAX = (3, 58), 30
# Je Bereich acht Ebenen: 12 bis 19 sind die Ebenen 96 bis 159.
EBENENBEREICHE = range(12, 20)
JE_BEREICH = 8
BLOCK_BYTES = 10

EINHEITEN = {
    1: "°C", 2: "K", 3: "V", 4: "%", 5: "h", 6: "min", 7: "s", 8: "kW", 9: "kWh", 10: "U/min",
    11: "Pa", 12: "bar", 13: "°", 14: "K/min", 15: "K/s", 16: "ppm", 17: "CODE", 18: "Imp/l", 19: "d", 20: "20",
    21: "21", 22: "l", 23: "ms", 24: "dl", 25: "uA", 26: "l/min", 27: "kJ/kg K", 28: "K/d", 29: "dB m", 30: "MWh",
    31: "l/Imp", 32: "%/K", 33: "°F", 34: "Imp/kWh", 35: "kg/m³", 36: "K² min", 37: "°F/d", 38: "°F/min", 39: "m", 40: "m²", 41: "W/m²",
    42: "m³", 43: "l/h", 44: "min/K", 45: "kg", 46: "t", 47: "mA", 48: "A", 49: "m³/h", 50: "Hz",
    51: "g", 52: "¤/kWh", 53: "¤/t",
}  # fmt: skip
DATUM, UHRZEIT = 20, 21
NACHKOMMA = {7: 3, 13: 1, 14: 2, 15: 1, 16: 2, 17: 3, 18: 1, 19: 2, 20: 3, 21: 4, 22: 6, 23: 1}
NACHKOMMA |= {24: 2, 25: 3, 26: 4, 27: 6}
SCHRITTE = {0: 1, 1: 5, 2: 10, 3: 100, 4: 2, 5: 15}
AUSWAHL, FREIE_AUSWAHL, KURZSTRUKTUR, LANGSTRUKTUR, EIGENE_STRUKTUR = 9, 10, 29, 30, 31
KOMMAZAHL, DEZIMALZIFFERN = 7, 8
EIN_BYTE = frozenset({0, 1, 2, 8})
# Diese Typen nennt die Beschreibung ohne Wert; ihn liefert erst die Wertanfrage.
VIER_BYTE = frozenset({5, 6, 7, *range(18, 29)})
MIT_VORZEICHEN = frozenset({1, 3, 5, 11, 12, 13, 14, 18, 19, 20, 21, 22})
KEIN_WERT = {0: 255, 1: -128, 2: 255, 3: -32768, 4: 65535, 5: -(2**31), 6: 2**32 - 1, 8: 255}
KEIN_WERT |= {9: 255, 10: 65535, 11: -32768, 12: -32768, 13: -32768, 14: -32768}
STRUKTURBYTES = {7: 42, 8: 8, 9: 20, 10: 10, 11: 31, 14: 91, 15: 14}
TEXT, FUNKTIONSLISTE, ZEITPROGRAMM = 9, 10, 14
# Bit 7 ist Montag, Bit 1 Sonntag.
WOCHENTAGE = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")

_PHASEN = {
    "pellet": "0000 9900 0100 0110 0120 0210 0220 0320 0340 0350 042x 0510|0 0 1 1 2 3 4 5 6 7 8 17",
    "holz": "0000 9900 0100 0110 0120 0210 0211 0230 0240 0241 0310 0330 0340 0341 0342 0350 0410 042x "
    "0430 0510|9 9 1 1 2 3 11 12 13 13 14 6 15 15 15 7 16 8 8 17",
    "oel": "0000 9900 0100 0110 0120 0210 0220|0 0 1 1 2 3 17",
}
PHASEN = {
    art: dict(zip(*(teil.split() for teil in zeile.split("|")), strict=True))
    for art, zeile in _PHASEN.items()
}
UNBEKANNT = 255


class LonFehler(Exception):
    """Eine Antwort, die nicht zur Anfrage passt."""


class NichtVorhanden(LonFehler):
    """Das Gerät führt den Datenpunkt nicht."""


class Punkt(NamedTuple):
    """Ein Datenpunkt eines Kessels: woher er kommt und wie er zu lesen ist."""

    umrechnung: str
    type_id: int
    unit_id: int
    quellen: tuple[int, ...]
    kanal: int | None = None
    gegenkanal: int | None = None
    drehzahl: int | None = None


# --- Anfragen ---------------------------------------------------------------------------------


def dap_anfrage(nummer: int) -> bytes:
    """Eine Datenpunktnummer des Kessels lesen."""
    return bytes((DAP, DAP_LESEN, nummer))


def _ebus(lauf: int, befehl: int, *daten: int) -> bytes:
    return bytes((EBUS, lauf & 0xFF, 0x06, befehl, len(daten), *daten))


def _auswahl(fct: int, idx: int, art: int, block: int = 0) -> tuple[int, int]:
    return (block & 0xF) | (idx & 0xF) << 4, (idx >> 4) & 1 | (fct & 0x1F) << 1 | art << 6


def ebenen_anfrage(lauf: int, bereich: int, fct: int) -> bytes:
    """Wie viele Datenpunkte die acht Ebenen eines Bereichs führen."""
    return _ebus(lauf, EBENEN, bereich, fct)


def eintrag_anfrage(lauf: int, ebene: int, platz: int, fct: int) -> bytes:
    """Den Datenpunkt auf einem Platz einer Ebene lesen; die Antwort nennt seine Adresse."""
    return _ebus(lauf, BESCHREIBUNG, ebene, 0x80 | platz, *_auswahl(fct, 0, 0))


def punkt_anfrage(lauf: int, gn: int, mn: int, fct: int, idx: int = 0) -> bytes:
    """Beschreibung und Wert eines Datenpunkts lesen."""
    return _ebus(lauf, BESCHREIBUNG, gn, 0x80 | mn, *_auswahl(fct, idx, 1))


def wert_anfrage(lauf: int, gn: int, mn: int, fct: int, idx: int = 0, block: int = 0) -> bytes:
    """Einen Wert zu vier Byte oder einen Block einer Struktur lesen."""
    return _ebus(lauf, WERT, gn, 0x80 | mn, *_auswahl(fct, idx, 1, block))


def korrektur_anfrage(lauf: int, fct: int, zehntel: int) -> bytes:
    """`3/58` Behaglichkeit Korrekturwert eines Heizkreises schreiben, Wert in Zehntel Kelvin."""
    if not -KORREKTUR_MAX <= zehntel <= KORREKTUR_MAX:
        raise ValueError(f"correction out of range: {zehntel}")
    gn, mn = KORREKTUR
    return _ebus(lauf, SCHREIBEN, gn, 0x80 | mn, *_auswahl(fct, 0, 1), *struct.pack("<h", zehntel))


def schreibt(apdu: bytes) -> bool:
    """Ob ein Rahmen der einzige erlaubte Schreibbefehl ist; dieselbe Regel gilt in der Bridge."""
    if len(apdu) != 11 or apdu[0] != EBUS or apdu[2:5] != bytes((0x06, SCHREIBEN, 6)):
        return False
    gn, mn = KORREKTUR
    zehntel = struct.unpack("<h", apdu[9:])[0]
    return (
        apdu[5:7] == bytes((gn, 0x80 | mn))
        and apdu[7] == 0
        and apdu[8] & 0xC1 == 0x40
        and abs(zehntel) <= KORREKTUR_MAX
    )


def ohne_laufnummer(apdu: bytes) -> bytes:
    """Ein Rahmen ohne die Zählnummer der Modulanfragen; Kesselrahmen tragen keine."""
    return apdu[:1] + apdu[2:] if apdu[:1] == bytes((EBUS,)) else apdu


def nur_lesend(apdu: bytes) -> bool:
    """Ob ein Rahmen zu den erlaubten Leseanfragen gehört; alles andere geht nie hinaus."""
    if apdu[:2] == bytes((DAP, DAP_LESEN)):
        return len(apdu) == 3
    if len(apdu) < 5 or apdu[0] != EBUS or apdu[2] != 0x06 or len(apdu) != 5 + apdu[4]:
        return False
    return apdu[4] == {EBENEN: 2, BESCHREIBUNG: 4, WERT: 4}.get(apdu[3])


# --- Antworten --------------------------------------------------------------------------------


def dap_nutzdaten(apdu: bytes, nummer: int) -> bytes:
    """Die Nutzdaten einer Kesselantwort; eine fremde Antwort ist ein Fehler."""
    if len(apdu) < 2 or apdu[0] != DAP:
        raise LonFehler("no DAP answer")
    if len(apdu) < 3 or apdu[1] not in (DAP_FEHLT, *DAP_ANTWORT) or apdu[2] != nummer:
        raise LonFehler("answer to another DAP request")
    if apdu[1] == DAP_FEHLT:
        raise NichtVorhanden(f"DAP {nummer}")
    return apdu[3:]


def ebus_nutzdaten(apdu: bytes, anfrage: bytes) -> bytes:
    """Die Nutzdaten einer Modulantwort; Laufnummer und Befehl müssen zur Anfrage passen."""
    if len(apdu) < 5 or apdu[:4] != anfrage[:4]:
        raise LonFehler("answer to another eBus request")
    daten = apdu[5 : 5 + apdu[4]]
    if len(daten) != apdu[4]:
        raise LonFehler("truncated eBus answer")
    if anfrage[3] == BESCHREIBUNG and daten[:2] == b"\xff\x1f":
        raise NichtVorhanden("eBus 63/127")
    return daten


def ebenen(daten: bytes, bereich: int) -> dict[int, int]:
    """Ebene → Anzahl ihrer Datenpunkte aus der Antwort auf einen Bereich."""
    return {bereich * JE_BEREICH + i: n for i, n in enumerate(daten[:JE_BEREICH]) if n}


# --- Gemeinsame Darstellung -------------------------------------------------------------------


def _leer(type_id: int) -> str:
    return "-.-" if type_id in NACHKOMMA else "-"


def _als_text(zahl: Decimal | int | None, type_id: int, unit_id: int) -> str:
    """Einen umgerechneten Wert schreiben wie die Steuerung; Datum und Uhrzeit aus Tagen und Minuten."""
    leer = "-" if unit_id in (DATUM, UHRZEIT) else _leer(type_id)
    if zahl is None or not Decimal(zahl).is_finite():
        return leer
    try:
        return _zahl_als_text(Decimal(zahl), type_id, unit_id)
    except (ArithmeticError, ValueError):
        # Weit außerhalb jedes sinnvollen Bereichs, etwa die Grenze einer Kommazahl.
        return leer


def _zahl_als_text(zahl: Decimal, type_id: int, unit_id: int) -> str:
    if unit_id == DATUM:
        # Der 29.02.1900 zählt mit, obwohl es ihn nicht gab.
        tag = dt.date(1900, 1, 1) + dt.timedelta(int(zahl) - (zahl > 58))
        return tag.strftime("%d.%m.%Y")
    if unit_id == UHRZEIT:
        return f"{int(zahl) // 60:02d}:{int(zahl) % 60:02d}"
    stelle = Decimal(1).scaleb(-NACHKOMMA.get(type_id, 0))
    return str(zahl.quantize(stelle, ROUND_HALF_UP) + 0)


def _satz(oid: str, type_id: int, unit_id: int, step_id: int, geschuetzt: bool) -> dict[str, Any]:
    """Der Teil eines Datensatzes, den jeder Datenpunkt hat."""
    gn, mn = (int(t) for t in oid.split("/")[4:6])
    satz: dict[str, Any] = {
        "OID": oid,
        "name": f"{gn:02d}-{mn:03d}",
        "groupNr": gn,
        "memberNr": mn,
        "typeId": type_id,
        "subtypeId": -1,
        "unitId": unit_id,
        "stepId": step_id,
        "writeProt": geschuetzt,
    }
    if unit_id in EINHEITEN:
        satz["unit"] = EINHEITEN[unit_id]
    ohne_schritt = type_id in (AUSWAHL, FREIE_AUSWAHL, KURZSTRUKTUR, LANGSTRUKTUR)
    if not ohne_schritt and unit_id not in (DATUM, UHRZEIT):
        weite = Decimal(SCHRITTE.get(step_id, 1)).scaleb(-NACHKOMMA.get(type_id, 0))
        satz["step"] = f"{weite:f}"
    return satz


def _liste(werte: list[int]) -> str:
    return json.dumps(werte, separators=(",", ":"))


# --- Kessel -----------------------------------------------------------------------------------


def ist_dap_klasse(klasse: str | None) -> bool:
    """Ob Geräte dieser Klasse über Datenpunktnummern antworten."""
    return klasse in _DAP["klassen"]


def dap_ebenen(klasse: str) -> dict[int, list[str]]:
    """Ebene → `gn/mn` der Datenpunkte; Ebene 0 steht in keinem Menü."""
    ebenen = _DAP["klassen"][klasse]["ebenen"]
    return {int(ebene): list(punkte) for ebene, punkte in ebenen.items() if ebene != "0"}


def dap_punkt(klasse: str, gnmn: str) -> Punkt | None:
    """Der Datenpunkt einer Geräteklasse; `None`, wenn sie ihn nicht führt."""
    for punkte in _DAP["klassen"][klasse]["ebenen"].values():
        if schluessel := punkte.get(gnmn):
            umrechnung, type_id, unit_id, quellen, *rest = _DAP["punkte"][schluessel]
            return Punkt(umrechnung, type_id, unit_id, tuple(quellen), *rest)
    return None


def _ganz(roh: bytes, *, vorzeichen: bool = False) -> int:
    return int.from_bytes(roh, "big", signed=vorzeichen)


# Umrechnung → Bytes, Vorzeichen, Leermarken, Versatz, Teiler.
_ZAHLEN: dict[str, tuple[int, bool, tuple[int, ...], int, int]] = {
    "temp_p": (2, True, (32767,), 0, 100),
    "temp": (2, False, (65535, 32767), -2740, 10),
    "lev_cont": (1, False, (255,), 0, 2),
    "lev_percent": (2, True, (32767,), 0, 200),
    "zahl": (2, False, (65535,), 0, 1),
    "zehntel": (2, False, (65535,), 0, 10),
    "zehntel_vz": (2, True, (32767,), 0, 10),
    "hundertstel": (2, False, (65535,), 0, 100),
    "byte": (1, False, (255,), 0, 1),
    "byte_vz": (1, True, (127,), 0, 1),
    "zaehler": (4, False, (4294967295,), 0, 10),
}


def _zahl(umrechnung: str, roh: bytes) -> Decimal | None:
    breite, vorzeichen, leer, versatz, teiler = _ZAHLEN[umrechnung]
    if len(roh) < breite:
        return None
    wert = _ganz(roh[:breite], vorzeichen=vorzeichen)
    return None if wert in leer else Decimal(wert + versatz) / teiler


def _uhrzeit(roh: bytes) -> str | None:
    if len(roh) < 2 or roh[0] > 23 or roh[1] > 59:
        return None
    return f"{roh[0]:02d}:{roh[1]:02d}"


def _zeitstempel(roh: bytes, unit_id: int) -> str | None:
    """Datum oder Uhrzeit aus Jahr, Monat, Tag, Stunde, Minute, Sekunde."""
    if len(roh) < 7 or _ganz(roh[:2]) == 0xFFFF:
        return None
    if unit_id == UHRZEIT:
        return _uhrzeit(roh[4:6])
    try:
        return dt.date(_ganz(roh[:2]), roh[2], roh[3]).strftime("%d.%m.%Y")
    except ValueError:
        return None


def _phase(klasse: str, roh: bytes) -> int | None:
    if len(roh) < 2:
        return None
    tabelle, code = PHASEN[_DAP["klassen"][klasse]["phasen"]], roh[:2].hex()
    return int(tabelle.get(code) or tabelle.get(f"{code[:3]}x") or UNBEKANNT)


def _betriebsart(roh: bytes) -> int:
    """Die Betriebsart aus Zustand und Phase; Handbetrieb und Test unterscheiden erst beide."""
    fest = {0x00: 0, 0x01: 1, 0x30: 9, 0x40: 10, 0x90: 11}
    if roh[0] in fest:
        return fest[roh[0]]
    if roh[0] not in (0x10, 0x20):
        return UNBEKANNT
    if roh[0] == 0x10 and roh[1] == 6:
        return 2
    erste = 3 if roh[0] == 0x10 else 6
    if roh[1] & 0xF0 == 0x10:
        return erste + {b"\x00\x00": 0, b"\x05\x10": 1}.get(roh[2:4], 2)
    return erste + 2


def _aktor(punkt: Punkt, roh: bytes) -> int:
    """1, wenn der Test diesen Ausgang schaltet, -1 für die Gegenrichtung, sonst 0."""
    if roh[0] != 0x40 or roh[2:4] != b"\x00\x10":
        return 0
    kanal = roh[1] - 32
    if kanal == punkt.kanal:
        return 1
    return -1 if punkt.gegenkanal is not None and kanal == punkt.gegenkanal else 0


def _fassung(roh: bytes) -> str | None:
    return f"{roh[0]}.{roh[1]}" if len(roh) >= 2 else None


def _zeichen(roh: bytes) -> str | None:
    return roh[:10].decode("ascii", "ignore").strip("\x00 ") or None


def _hex(punkt: Punkt, roh: bytes) -> str | None:
    return roh.hex().upper() if len(roh) >= 2 * len(punkt.quellen) else None


def _ausgang(punkt: Punkt, roh: bytes, drehzahl: bytes) -> Decimal | int | None:
    """Der Zustand eines Ausgangs; ein laufendes Gebläse meldet statt 1 seine Drehzahl."""
    if len(roh) < 4:
        return None
    laeuft = _aktor(punkt, roh)
    return _zahl("zahl", drehzahl) if laeuft and punkt.umrechnung == "drehzahl" else laeuft


# Umrechnungen, die keine bloße Zahl ergeben; alle übrigen stehen in `_ZAHLEN` oder sind Ausgänge.
_UMRECHNUNGEN: dict[str, Callable[[str, Punkt, bytes], Decimal | int | str | None]] = {
    "zaehler_kurz": lambda _, __, roh: _zahl("zehntel", roh[2:4]),
    "phase": lambda klasse, _, roh: _phase(klasse, roh),
    "uhrzeit": lambda _, __, roh: _uhrzeit(roh),
    "zeitstempel": lambda _, punkt, roh: _zeitstempel(roh, punkt.unit_id),
    "fassung": lambda _, __, roh: _fassung(roh),
    "text": lambda _, __, roh: _zeichen(roh),
    "hex": lambda _, punkt, roh: _hex(punkt, roh),
    "betriebsart": lambda _, __, roh: _betriebsart(roh) if len(roh) >= 4 else None,
}


def _dap_wert(klasse: str, punkt: Punkt, roh: bytes, drehzahl: bytes) -> Decimal | int | str | None:
    """Der Wert aus den aneinandergehängten Antworten; zu kurz oder Leermarke ist `None`."""
    if punkt.umrechnung in _ZAHLEN:
        return _zahl(punkt.umrechnung, roh)
    if umrechnen := _UMRECHNUNGEN.get(punkt.umrechnung):
        return umrechnen(klasse, punkt, roh)
    return _ausgang(punkt, roh, drehzahl)


def dap_quellen(punkt: Punkt, gelesen: Mapping[int, bytes]) -> tuple[int, ...]:
    """Die Busnummern, die noch zu lesen sind; die Drehzahl nur bei laufendem Test."""
    offen = tuple(q for q in punkt.quellen if q not in gelesen)
    if offen or punkt.drehzahl is None or punkt.drehzahl in gelesen:
        return offen
    roh = b"".join(gelesen[q][:2] for q in punkt.quellen)
    return (punkt.drehzahl,) if len(roh) == 4 and _aktor(punkt, roh) else ()


def _rohdaten(punkt: Punkt, gelesen: Mapping[int, bytes]) -> bytes:
    """Die Antworten der Quellen; berechnete Werte nehmen von jeder zwei Byte."""
    if len(punkt.quellen) == 1:
        return gelesen[punkt.quellen[0]]
    teile = [gelesen[q][:2] for q in punkt.quellen]
    return b"".join(teile) if all(len(t) == 2 for t in teile) else b""


def dap_satz(oid: str, klasse: str, punkt: Punkt, gelesen: Mapping[int, bytes]) -> dict[str, Any]:
    """Der Datensatz eines Kesselpunkts aus den Nutzdaten seiner Quellen."""
    gnmn = "/".join(oid.split("/")[4:6])
    type_id, step_id, unten, oben, auswahl, geschuetzt = _GRENZEN[klasse][gnmn]
    unit_id = punkt.unit_id
    satz = _satz(oid, type_id, unit_id, step_id, geschuetzt)
    roh = _rohdaten(punkt, gelesen)
    wert: Decimal | int | str | None
    if punkt.umrechnung.endswith("_grenzen"):
        art = punkt.umrechnung.removesuffix("_grenzen")
        breite = _ZAHLEN[art][0]
        wert, kleinste, groesste = (_zahl(art, roh[i * breite :]) for i in range(3))
        if kleinste is not None and groesste is not None:
            unten, oben = (_als_text(w, type_id, unit_id) for w in (kleinste, groesste))
    else:
        wert = _dap_wert(klasse, punkt, roh, gelesen.get(punkt.drehzahl or -1, b""))
    if type_id == LANGSTRUKTUR:
        satz["subtypeId"] = TEXT
    elif type_id == KURZSTRUKTUR:
        satz["subtypeId"] = 15
    if unten is not None and oben is not None:
        satz |= {"minValue": unten, "maxValue": oben}
    if auswahl is not None:
        satz["enum"] = _liste(auswahl)
    satz["value"] = wert if isinstance(wert, str) else _als_text(wert, type_id, unit_id)
    return satz


# --- Module -----------------------------------------------------------------------------------


class Beschreibung(NamedTuple):
    """Der Kopf einer Beschreibung: Adresse, Schreibschutz, Typ, Schritt und Einheit."""

    gn: int
    mn: int
    geschuetzt: bool
    type_id: int
    step_id: int
    unit_id: int
    # Sicherheitsrelevant und „Schreiben prüfen“; beide schließen das Schreiben über die Bridge aus.
    sicherheit: bool = False
    pruefen: bool = False


def beschreibung(daten: bytes) -> Beschreibung:
    """Den Kopf einer Beschreibung zerlegen."""
    if len(daten) < 4:
        raise LonFehler("truncated description")
    d0, d1, d2, d3 = daten[:4]
    return Beschreibung(
        gn=d0 >> 7 | (d1 & 0x1F) << 1,
        mn=d0 & 0x7F,
        geschuetzt=bool(d1 & 0x80),
        type_id=d2 & 0x1F,
        step_id=d2 >> 6 | (d3 & 1) << 2,
        unit_id=d3 >> 1 & 0x3F,
        sicherheit=bool(d1 & 0x20),
        pruefen=bool(d1 & 0x40),
    )


def _ebus_zahl(roh: bytes, type_id: int, grenze: bool = False) -> Decimal | None:
    """Eine Zahl umrechnen; als Grenze ist der größte Wert eine Zahl, als Wert heißt er „leer“."""
    if type_id == KOMMAZAHL:
        zahl = struct.unpack("<f", roh)[0]
        return Decimal(zahl) if math.isfinite(zahl) else None
    if type_id == DEZIMALZIFFERN:
        ziffern = roh.hex()
        return Decimal(ziffern) if ziffern.isdecimal() else None
    wert = int.from_bytes(roh, "little", signed=type_id in MIT_VORZEICHEN)
    if not grenze and wert == KEIN_WERT.get(type_id):
        return None
    if type_id in (11, 12):
        return Decimal(wert) / (256 if type_id == 11 else 16)
    return Decimal(wert).scaleb(-NACHKOMMA.get(type_id, 0))


def _ebus_auswahl(satz: dict[str, Any], b: Beschreibung, daten: bytes) -> None:
    """Angebotene Werte und Wert einer Auswahl; frei benannte stehen einzeln in der Antwort."""
    if b.type_id == AUSWAHL:
        maske = int.from_bytes(daten[4:8], "little")
        werte = [i for i in range(32) if maske >> i & 1]
    else:
        werte = [w for w in daten[4:8] if w != 0xFF]
    wert = int.from_bytes(daten[8:10], "little")
    satz["enum"] = _liste(werte)
    satz["value"] = "-" if wert in (0xFF, 0xFFFF) else str(wert)


def ebus_satz(oid: str, daten: bytes, wert: bytes | None = None) -> dict[str, Any]:
    """Der Datensatz eines Modulpunkts aus Beschreibung und, bei vier Byte, der Wertantwort."""
    b = beschreibung(daten)
    satz = _satz(oid, b.type_id, b.unit_id, b.step_id, b.geschuetzt)
    if b.type_id == LANGSTRUKTUR:
        if len(daten) < 6:
            raise LonFehler("truncated structure")
        # Den Inhalt liefert erst das Objekt.
        return satz | {"subtypeId": int.from_bytes(daten[4:6], "little")}
    if b.type_id in VIER_BYTE:
        if wert is None or len(wert) < 12:
            return satz | {"value": _leer(b.type_id)}
        stellen, breite = (0, 4, 8), 4
        daten = wert
    elif len(daten) < 10 or b.type_id == EIGENE_STRUKTUR:
        return satz | {"value": _leer(b.type_id)}
    elif b.type_id == KURZSTRUKTUR:
        satz["subtypeId"] = int.from_bytes(daten[4:6], "little")
        return satz | {"value": daten[6:10].hex().upper()}
    elif b.type_id in (AUSWAHL, FREIE_AUSWAHL):
        _ebus_auswahl(satz, b, daten)
        return satz
    else:
        stellen, breite = (8, 4, 6), 1 if b.type_id in EIN_BYTE else 2
    jetzt, oben, unten = (
        _ebus_zahl(daten[s : s + breite], b.type_id, grenze=s != stellen[0]) for s in stellen
    )
    satz["value"] = _als_text(jetzt, b.type_id, b.unit_id)
    satz["minValue"] = _als_text(unten, b.type_id, b.unit_id)
    satz["maxValue"] = _als_text(oben, b.type_id, b.unit_id)
    return satz


# --- Strukturen -------------------------------------------------------------------------------


def strukturbloecke(subtype_id: int) -> int:
    """Wie viele Blöcke eine Struktur hat; 0 heißt unbekannt."""
    return -(-STRUKTURBYTES.get(subtype_id, 0) // BLOCK_BYTES)


def text_aus(roh: bytes, entziffern: Callable[[bytes], str] = bytes.decode) -> str:
    """Ein Text bis zur ersten Null."""
    text = entziffern(roh.split(b"\x00", 1)[0])
    return "".join(z for z in text if z.isprintable()).strip()


def funktionen_aus(roh: bytes) -> list[dict[str, Any]]:
    """Die Funktionen eines Moduls: Nummer, Typ und Sperre; unbelegte Plätze fehlen."""
    return [
        {"fctId": platz, "fctType": byte & 0x7F, "lock": bool(byte & 0x80)}
        for platz, byte in enumerate(roh[: STRUKTURBYTES[FUNKTIONSLISTE]])
        if byte & 0x7F != 0x7F
    ]


def zeitprogramm_aus(roh: bytes) -> list[dict[str, Any]]:
    """Ein Zeitprogramm in der Form der REST-Schnittstelle: sieben Blöcke zu sechs Schaltpunkten."""
    if len(roh) < STRUKTURBYTES[ZEITPROGRAMM]:
        raise LonFehler("truncated time program")
    bloecke = []
    for anfang in range(0, STRUKTURBYTES[ZEITPROGRAMM], 13):
        tage, punkte = roh[anfang], roh[anfang + 1 : anfang + 13]
        paare = list(zip(punkte[::2], punkte[1::2], strict=True))
        schaltpunkte = [_schaltpunkt(viertel, wert) for viertel, wert in paare if viertel < 96]
        if tage and schaltpunkte:
            namen = [tag for i, tag in enumerate(WOCHENTAGE) if tage >> (7 - i) & 1]
            bloecke.append({"switchPoints": schaltpunkte, "weekdays": namen})
    # Ein leeres Programm gilt die ganze Woche mit dem Normalwert.
    return bloecke or [{"switchPoints": [_schaltpunkt(0, 20)], "weekdays": list(WOCHENTAGE)}]


def _schaltpunkt(viertel: int, roh: int) -> dict[str, Any]:
    wert = roh / 2
    return {
        "time": f"{viertel // 4:02d}:{viertel % 4 * 15:02d}",
        "value": int(wert) if wert.is_integer() else wert,
    }
