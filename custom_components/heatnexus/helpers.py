"""Helper functions for Windhager integration.

Dieses Modul kommt bewusst ohne aiohttp und ohne Home Assistant aus: Was hier
steht, lässt sich lokal prüfen, auch wenn keine der beiden Umgebungen
installiert ist. Deshalb liegen die reinen Umrechnungen hier und nicht im
Client.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from .const import (
    BETRIEBSWEISE,
    BRENNERPHASEN,
    BRENNERPHASEN_JE_FCT,
    BRENNSTOFFZUFUEHRUNG,
    DIFFERENZ_WOERTER,
    EINHEITEN,
    ENUMS,
    MESSWERT_OHNE_EINHEIT,
    OID_HARDWAREVERSION,
    OID_SOFTWAREVERSION,
    OID_WAEHRUNG,
    POLL_ZIEL_SEKUNDEN,
    UPDATE_INTERVAL,
    ZAEHLER_AUSNAHMEN,
    ZAEHLER_EINHEITEN,
    ZAEHLER_WOERTER,
    ZUSTANDSSCHLUESSEL,
)
from .device_db import get_enum
from .geraete import TABELLEN

_LOGGER = logging.getLogger(__name__)


def mustername(eintrag: dict[str, Any]) -> str:
    """Der Name, an dem Wortlisten und Muster einen Datenpunkt erkennen.

    Sie sind deutsch; bei fremder Sprache trägt `name_de` den deutschen Namen.
    """
    return eintrag.get("name_de") or eintrag.get("name") or ""


def knoten(beschreibung: dict[str, Any]) -> str | None:
    """Die Knotennummer einer Beschreibung, aus `prefix` oder sonst aus `oid`."""
    quelle = beschreibung.get("prefix") or beschreibung.get("oid") or ""
    teile = str(quelle).strip("/").split("/")
    return teile[1] if len(teile) >= 2 else None


def geraeteklassen(coordinator: Any) -> dict[str, str]:
    """Die Geräteklasse je Knoten aus der Erkennung."""
    return getattr(getattr(coordinator, "client", None), "geraeteklasse", None) or {}


def enum_texte(beschreibung: dict[str, Any]) -> dict[int, str]:
    """Auswahltexte eines Datenpunkts: zuerst die der Anlage, sonst die Tabellen.

    Schlüssel werden zu `int`, weil der gespeicherte Erkennungsstand sie als Text führt.
    """
    schluessel = beschreibung.get("enum") or ""
    if schluessel in ZUSTANDSSCHLUESSEL:
        return dict(ZUSTANDSSCHLUESSEL[schluessel][1])
    if geraet := beschreibung.get("enum_texte"):
        return {int(wert): text for wert, text in geraet.items()}
    return ENUMS.get(schluessel) or TABELLEN.get(schluessel) or get_enum(schluessel) or {}


def brennerphase(roh: Any) -> int | None:
    """Die Brennerphase aus dem achtstelligen Hexadezimaltext von `20/108`; sonst None."""
    if not isinstance(roh, str) or len(roh) != 8:
        return None
    try:
        phase = int(roh[4:], 16)
    except ValueError:
        return None
    return phase if phase in BRENNERPHASEN else None


def zustand_zusatz(roh: str, fct_type: int | None = None) -> dict[str, Any]:
    """Was `20/108` hinter dem ersten Byte meldet: Betriebsweise, Brennstoffzuführung, Brennerphase."""
    try:
        byte1 = int(roh[2:4], 16)
    except ValueError:
        return {}
    texte = BRENNERPHASEN | BRENNERPHASEN_JE_FCT.get(fct_type or 0, {})
    return {
        "betriebsweise": BETRIEBSWEISE.get(byte1 & 0x0F),
        "brennstoffzufuehrung": bool(byte1 & BRENNSTOFFZUFUEHRUNG),
        "brennerphase": texte.get(brennerphase(roh)),
    }


def reihenfolge_mischen(basis: list[str], rest: list[str]) -> list[str]:
    """Zwei Reihenfolgen zusammenführen: ``basis`` gilt, ``rest`` füllt auf.

    Was in ``basis`` steht, behält seinen Platz. Alles, was nur in ``rest``
    steht, wird dort eingefügt, wo es nach ``rest`` hingehört: direkt hinter
    dem nächsten Vorgänger, der bereits einen Platz hat. Hat es keinen, kommt
    es nach vorn.
    """
    ergebnis = list(basis)
    for stelle, eintrag in enumerate(rest):
        if eintrag in ergebnis:
            continue
        ziel = 0
        for vorheriger in reversed(rest[:stelle]):
            if vorheriger in ergebnis:
                ziel = ergebnis.index(vorheriger) + 1
                break
        ergebnis.insert(ziel, eintrag)
    return ergebnis


def ordnung_anwenden(standard: list[str], gespeichert: list[str]) -> list[str]:
    """Eine gespeicherte Reihenfolge auf das anwenden, was es wirklich gibt.

    Gebraucht wird das für die selbst gewählte Anordnung der Karten in der
    Oberfläche. **Ein neu erkanntes Anlagenteil darf sie nicht zerreißen:**
    Gespeichert ist nur die Reihenfolge bekannter Kennungen; was neu
    dazukommt, landet an der Stelle, an der es von Haus aus stünde, und nicht
    am Ende. Kennungen, die es nicht mehr gibt, fallen still weg.

    Dieselbe Rechnung steht als ``ordnungAnwenden`` in
    ``frontend/heatnexus-panel.js``; ``tests/test_anordnung.py`` hält beide
    Fassungen gegeneinander.
    """
    vorhanden = set(standard)
    return reihenfolge_mischen([e for e in gespeichert if e in vorhanden], standard)


def parse_value(value: Any, as_type: type = float, oid: str | None = None) -> Any | None:
    """Safely parse a value with error handling."""
    if value is None:
        return None
    try:
        if as_type is int:
            return int(float(value))
        return as_type(value)
    except (ValueError, TypeError):
        _LOGGER.debug("Wert %r von %s nicht lesbar", value, oid)
        return None


# Schreibschutz macht aus einer bedienbaren Entität ihre nur-lesende
# Entsprechung.
READONLY_FALLBACK = {
    "number": "sensor",
    "select": "enum_sensor",
    "switch": "binary_sensor",
    "time": "string_sensor",
}


def lesetyp(typ: str, einheit: str | None) -> str:
    """Nur-lesende Entsprechung einer bedienbaren Entität.

    Eine Temperatur bleibt dabei eine Temperatur: Fiele sie auf den
    allgemeinen Zahlensensor zurück, verlöre sie Geräteklasse, Statistik und
    Anzeigegenauigkeit. Bei einer Anlage, die fast jeden Wert als schreibbaren
    Zahlenbereich meldet, trifft das die halbe Liste – auf der Testanlage 57
    °C-Werte, sobald die Serviceebene nicht bedienbar ist (Standard).
    """
    if typ == "number" and (einheit or "").strip() == "°C":
        return "temperature"
    # Ein „Schalter" mit Einheit (z.B. Kaminkehrer 9/90 in min) ist in
    # Wahrheit ein Zähler -> normaler Sensor.
    if typ == "switch" and einheit:
        return "sensor"
    return READONLY_FALLBACK[typ]


def poll_takte(intervall: int | None) -> dict[str, int]:
    """Wie viele Durchläufe eine Poll-Klasse aussetzt.

    Der Takt hängt am eingestellten Abfrageintervall: „alle 15 Minuten" muss
    bei 30 s jeden 30. Durchlauf bedeuten, bei 300 s jeden dritten. Eine feste
    Vielfache stimmte nur bei der Voreinstellung – bei 300 s wären daraus
    zweieinhalb Stunden geworden.
    """
    takt = max(1, int(intervall or UPDATE_INTERVAL))
    return {klasse: max(1, round(ziel / takt)) for klasse, ziel in POLL_ZIEL_SEKUNDEN.items()}


def mit_waehrung(einheit: str | None, coordinator: Any) -> str | None:
    """Die Währung statt des Platzhalters „¤“ der Anlage („¤/kWh“ → „EUR/kWh“).

    Es gilt die Währung der Anlage (`20/107`), ohne Angabe die von Home Assistant.
    """
    if not einheit or "¤" not in einheit:
        return einheit
    return einheit.replace(
        "¤", _waehrung_der_anlage(coordinator) or coordinator.hass.config.currency
    )


class MitWaehrung:
    """Einheit mit Währung, bei jedem Zustand neu: `20/107` kommt oft erst nach dem Anlegen."""

    @property
    def native_unit_of_measurement(self) -> str | None:
        return mit_waehrung(self._attr_native_unit_of_measurement, self.coordinator)


def _waehrung_der_anlage(coordinator: Any) -> str | None:
    """Der Code aus `20/107` Währung; der Wert 0 („¤“) nennt keine."""
    oids = (getattr(coordinator, "data", None) or {}).get("oids") or {}
    texte = get_enum(OID_WAEHRUNG) or {}
    for oid, wert in oids.items():
        if oid.endswith(f"/{OID_WAEHRUNG}/0") and str(wert).isdigit() and int(wert):
            return texte.get(int(wert))
    return None


def nachkommastellen(schritt: Any) -> int | None:
    """Wie viele Stellen die Schrittweite der Anlage verlangt."""
    try:
        wert = float(schritt)
    except (TypeError, ValueError):
        return None
    if not 0 < wert < 1:
        return None
    return len(str(schritt).rstrip("0").partition(".")[2]) or None


def ist_zaehler(beschreibung: dict[str, Any], einheit: str | None) -> bool:
    """Ob der Name einen Zählerstand nennt, der nur nach oben läuft."""
    if einheit is not None and einheit not in ZAEHLER_EINHEITEN:
        return False
    name = f" {mustername(beschreibung).lower()} "
    if any(wort in name for wort in ZAEHLER_AUSNAHMEN):
        return False
    return any(wort in name for wort in ZAEHLER_WOERTER)


def _ist_messwert_ohne_einheit(beschreibung: dict[str, Any]) -> bool:
    """Ob ein Anzeigewert ohne Einheit trotzdem eine Messgröße ist."""
    return (
        beschreibung.get("type") == "sensor"
        and beschreibung.get("state_class") is None
        and re.search(MESSWERT_OHNE_EINHEIT, mustername(beschreibung).lower()) is not None
    )


def _ist_differenz(beschreibung: dict[str, Any]) -> bool:
    """Ob der Name eine Temperaturdifferenz nennt, die in Kelvin gehört."""
    name = mustername(beschreibung).lower()
    return any(wort in name for wort in DIFFERENZ_WOERTER)


def messgroesse(beschreibung: dict[str, Any]) -> dict[str, Any]:
    """Einheit, Geräteklasse, Statistikklasse und Genauigkeit festlegen.

    Die Anlage meldet ihre Einheiten in Displayschreibweise („U/min",
    „m^3/h"); Home Assistant erwartet eigene. Und ohne Statistikklasse führt
    der Rekorder keinen Langzeitverlauf – bis hierher galt das für alles außer
    den °C-Werten.

    Kuratierte Angaben aus `const.py` haben Vorrang: Dort steht, was die
    Tabelle nicht wissen kann, etwa dass eine Restlaufzeit in Stunden ein
    Messwert ist und kein Zählerstand.
    """
    if beschreibung.get("type") not in ("sensor", "temperature", "number"):
        return beschreibung
    roh = (beschreibung.get("unit") or "").strip()
    if not roh:
        # Ein Zählerstand braucht keine Einheit, um einer zu sein: Brennerstarts
        # zählt Vorgänge. Ohne Statistikklasse führt der Rekorder für ihn keinen
        # Langzeitverlauf.
        if (
            beschreibung.get("type") == "sensor"
            and beschreibung.get("state_class") is None
            and ist_zaehler(beschreibung, None)
        ):
            beschreibung["state_class"] = "total_increasing"
        elif _ist_messwert_ohne_einheit(beschreibung):
            beschreibung["state_class"] = "measurement"
            beschreibung.setdefault("precision", 1)
        return beschreibung
    # „20" und „21" meldet die Anlage als Einheit von Datum und Uhrzeit – das
    # sind Formatkennungen, keine Maßeinheiten.
    if roh.isdigit():
        beschreibung["unit"] = None
        return beschreibung

    if roh == "°C" and _ist_differenz(beschreibung):
        roh = "K"
    eintrag = EINHEITEN.get(roh)
    if eintrag is None:
        return beschreibung
    einheit, geraeteklasse, statistik, stellen = eintrag
    beschreibung["unit"] = einheit
    if beschreibung.get("device_class") is None:
        beschreibung["device_class"] = geraeteklasse
    if beschreibung["type"] == "number":
        # Zahlenfelder kennen weder Statistik noch Anzeigegenauigkeit.
        return beschreibung
    if beschreibung.get("state_class") is None:
        if ist_zaehler(beschreibung, einheit):
            statistik = "total_increasing"
        beschreibung["state_class"] = statistik
    if beschreibung.get("precision") is None:
        genauer = nachkommastellen(beschreibung.get("step"))
        beschreibung["precision"] = max(stellen, genauer) if genauer else stellen
    return beschreibung


def modul_adressen(beschreibungen: list[dict[str, Any]]) -> list[str]:
    """Software- und Hardwarestand je Modul; die Geräteinfo liest sie beim Anlegen."""
    endungen = (f"/{OID_SOFTWAREVERSION}/0", f"/{OID_HARDWAREVERSION}/0")
    return [d["oid"] for d in beschreibungen if str(d.get("oid") or "").endswith(endungen)]


def get_oid_raw(coordinator: Any, oid: str, prefix: str = "") -> str | None:
    """Get the raw string value for an OID (or None)."""
    if not coordinator.data:
        return None
    return coordinator.data.get("oids", {}).get(f"{prefix}{oid}")


def get_oid_value(
    coordinator: Any, oid: str, prefix: str = "", default: Any = None
) -> float | None:
    """Get OID value as float with error handling.

    NOTE: default is None on purpose. The old default of "0" masked missing
    values as 0.0, which made frozen/broken datapoints look like real data.
    """
    full_path = f"{prefix}{oid}"
    value = get_oid_raw(coordinator, oid, prefix)
    if value is None:
        value = default
    return parse_value(value, float, full_path)
