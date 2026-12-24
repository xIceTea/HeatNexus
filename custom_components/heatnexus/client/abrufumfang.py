"""Was der Abruf einer Anlage kostet: Anfragen je Durchlauf, und am InfoWIN Touch Abstand und Laufzeit.

Reine Rechnung ohne Home Assistant; das Budget in `protokoll.py` und der Diagnose-Export nutzen sie.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping
import math
from typing import Any

from .. import device_db
from ..const import (
    ABRUFMINUTEN,
    BETRIEBSWERTE,
    GERAETEINFO_ADRESSEN,
    LAUFZEIT_VORGABE,
    LAUFZEITEN_TAGE,
    POLL_BEFUND,
    POLL_FAST,
    POLL_NORMAL,
    POLL_SLOW,
    POLL_TAEGLICH,
    POLL_TAKTE_UNTER_BUDGET,
    POLL_ZIEL_SCHONGANG,
    POLL_ZIEL_SEKUNDEN,
    PROFIL_INDIVIDUELL,
    PROFIL_SCHONGANG,
)

# Eine Protokollzeile je Anfrage, ohne Kennung des Absenders.
ZEILE_BYTE = 150
# Ab hier der erste Hinweis auf das volle Zugriffsprotokoll.
HINWEIS_BYTE = 20_000_000
# Längster Abstand zwischen zwei Abrufen; was darüber hinausgeht, tragen die folgenden ab.
ABSTAND_MAX_S = 3600
TAG_S = 86400
# So viele Anfragen fasst das Zugriffsprotokoll bis zum ersten Hinweis.
ANFRAGEN_BIS_HINWEIS = HINWEIS_BYTE // ZEILE_BYTE
# Vor dem Einlesen: Anteil der Adressen aus `device_db.json`, die eine Anlage im Mittel abruft.
ANTEIL_IM_ABRUF = 0.6
# Meldungen und Störspeicher, je Durchlauf.
NEBENHER_GESCHAETZT = 2.0


def laufzeit_gueltig(wahl: object) -> int:
    """Die gewählte Laufzeit bis zum Hinweis, auch als Text; ohne gültige Wahl die Vorgabe."""
    try:
        zahl = float(str(wahl))
    except ValueError:
        return LAUFZEIT_VORGABE
    return int(zahl) if zahl in LAUFZEITEN_TAGE else LAUFZEIT_VORGABE


def abrufminuten(je_anlage: Mapping[str, Any]) -> tuple[int, ...]:
    """Minuten für Mess-, Betriebs- und Einstellwerte in den Grenzen; keiner ist kürzer als der davor."""
    minuten: list[int] = []
    for schluessel, vorgabe, hoechstens in ABRUFMINUTEN:
        wert = je_anlage.get(schluessel)
        zahl = int(wert) if isinstance(wert, int | float) else vorgabe
        minuten.append(max(1, min(hoechstens, zahl), *minuten[-1:]))
    return tuple(minuten)


def grundtakt_s(minuten: tuple[int, ...]) -> int:
    """Der längste Durchlauf, der alle Minuten und den Takt der Auswertung genau trifft."""
    return 60 * math.gcd(*minuten, POLL_ZIEL_SEKUNDEN[POLL_BEFUND] // 60)


def ziele_im_profil(profil: str, touch: bool, minuten: tuple[int, ...]) -> Mapping[str, int]:
    """Angestrebter Abstand je Klasse; am Touch setzt im Schongang das Budget die Takte."""
    if profil == PROFIL_INDIVIDUELL:
        mess, betrieb, einstell = (60 * m for m in minuten)
        return {**POLL_ZIEL_SEKUNDEN, POLL_FAST: mess, POLL_NORMAL: betrieb, POLL_SLOW: einstell}
    return POLL_ZIEL_SCHONGANG if profil == PROFIL_SCHONGANG and not touch else POLL_ZIEL_SEKUNDEN


def takte_im_budget(abstand: float) -> dict[str, int]:
    """Takte am InfoWIN Touch im Schongang; die Tagesklasse folgt dem Abstand wie im Abruf."""
    return {**POLL_TAKTE_UNTER_BUDGET, POLL_TAEGLICH: max(1, round(TAG_S / abstand))}


def anfragen_je_tag(laufzeit_tage: int) -> int:
    """So viele Anfragen am Tag erreichen den Hinweis erst nach `laufzeit_tage`."""
    return ANFRAGEN_BIS_HINWEIS // max(1, laufzeit_tage)


def kosten_s(laufzeit_tage: int) -> float:
    """Zeit, die eine Anfrage vom Tagesbudget beansprucht."""
    return TAG_S / anfragen_je_tag(laufzeit_tage)


def abstand_s(bedarf_s: float, takt_s: int) -> int:
    """Abstand, der `bedarf_s` abträgt: mindestens der Takt, höchstens `ABSTAND_MAX_S`."""
    return min(ABSTAND_MAX_S, max(takt_s, math.ceil(bedarf_s)))


def laufzeit_gehalten(bedarf_s: float) -> bool:
    """Ob der längste Abstand `bedarf_s` noch abträgt; sonst reicht die Laufzeit nicht."""
    return abstand_s(bedarf_s, 0) >= bedarf_s


def tage_bis_hinweis(anfragen: float, abstand: float) -> float | None:
    """Tage bis zum Hinweis, wenn je `abstand` Sekunden ein Durchlauf mit `anfragen` läuft."""
    if anfragen <= 0 or abstand <= 0:
        return None
    return ANFRAGEN_BIS_HINWEIS / (anfragen * TAG_S / abstand)


def rechnung(
    anfragen: float, takt_s: int, takte: Mapping[str, int], laufzeit_tage: int | None = None
) -> dict[str, Any]:
    """Abstand, Alter der Werte je Klasse und Tage bis zum Hinweis.

    Mit `laufzeit_tage` rechnet das Budget den Abstand, ohne gilt der Takt. Kostet ein Durchlauf
    mehr Zeit, als der längste Abstand abträgt, reicht die Laufzeit nur so weit.
    """
    bedarf = 0.0 if laufzeit_tage is None else anfragen * kosten_s(laufzeit_tage)
    abstand = abstand_s(bedarf, takt_s)
    tage = tage_bis_hinweis(anfragen, abstand)
    return {
        "abstand_s": abstand,
        "alter_s": {klasse: abstand * takt for klasse, takt in takte.items()},
        "laufzeit_gehalten": None if laufzeit_tage is None else laufzeit_gehalten(bedarf),
        "tage_bis_hinweis": None if tage is None else round(tage, 1),
    }


def umfang(
    adressen: Mapping[str, tuple[str, str | None]],
    takte: Mapping[str, int],
    nebenher: float,
    ueber_modbus: Collection[str] = (),
) -> dict[str, Any]:
    """Anfragen je Durchlauf aus dem Abrufplan, je Klasse und je Gerät.

    `adressen` ordnet jeder Adresse Klasse und Gerät zu; `nebenher` sind Meldungen, Störspeicher und
    Objekte im Mittel je Durchlauf. Was `ueber_modbus` kommt, kostet keine HTTP-Anfrage.
    """
    kosten = {
        oid: 0.0 if oid in ueber_modbus else 1 / takte.get(klasse, 1)
        for oid, (klasse, _) in adressen.items()
    }
    je_geraet: dict[str, float] = {}
    for oid, (_, geraet) in adressen.items():
        schluessel = geraet or "anlage"
        je_geraet[schluessel] = je_geraet.get(schluessel, 0.0) + kosten[oid]
    # Genau gerundet, damit die Reihenfolge des Plans die gerundete Summe nicht verschiebt.
    werte = math.fsum(kosten.values())
    return {
        "adressen": len(adressen),
        "adressen_ueber_modbus": len(ueber_modbus),
        "adressen_je_klasse": dict(sorted(Counter(k for k, _ in adressen.values()).items())),
        "takte": dict(takte),
        "nebenher_je_durchlauf": round(nebenher, 2),
        "anfragen_je_durchlauf": round(werte + nebenher, 1),
        "je_geraet": [
            {"geraet": geraet, "anfragen_je_durchlauf": round(anzahl, 2)}
            for geraet, anzahl in sorted(je_geraet.items(), key=lambda e: -e[1])
        ],
    }


def schaetzung(funktionstypen: list[int], takte: Mapping[str, int], schongang: bool) -> float:
    """Anfragen je Durchlauf vor dem ersten Einlesen, aus den Funktionstypen der Steuerung.

    Infowerte zählen schnell, Einstellwerte im Schongang träge außer den Betriebswerten;
    Geräteinfo läuft einmal am Tag und zählt nicht.
    """
    gewicht = 0.0
    for fct_type in funktionstypen:
        ebenen = device_db.get_layers(fct_type) or {}
        objekte = set(ebenen.get("objekte") or ()) | GERAETEINFO_ADRESSEN
        for gnmn in ebenen.get("info") or ():
            gewicht += 0 if gnmn in objekte else 1 / takte.get(POLL_FAST, 1)
        for gnmn in ebenen.get("operate") or ():
            if gnmn in objekte:
                continue
            traege = schongang and gnmn not in BETRIEBSWERTE
            gewicht += 1 / takte.get(POLL_SLOW if traege else POLL_NORMAL, 1)
    return round(gewicht * ANTEIL_IM_ABRUF + NEBENHER_GESCHAETZT, 1)
