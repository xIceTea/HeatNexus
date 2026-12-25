"""Strompreise eines Tages für den Energy Pilot der Wärmepumpe: Stunden, Kategorie, Tagesminimum.

Reine Rechnung ohne Home Assistant. Preise werden in ct/kWh geführt, Stunden nach ihrem Beginn in UTC.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
import math

# Teiler der Einheit auf ct/kWh; maßgeblich ist `unit_of_measurement` der Preis-Entität.
FAKTOREN = {
    "ct/kwh": 1.0,
    "cent/kwh": 1.0,
    "c/kwh": 1.0,
    "€/kwh": 100.0,
    "eur/kwh": 100.0,
    "€/mwh": 0.1,
    "eur/mwh": 0.1,
}
# Andere Währungen rechnen gleich: Hundertstel je kWh, etwa Öre oder Rappen.
HUNDERTSTEL = {"SEK": "öre", "NOK": "øre", "DKK": "øre", "CHF": "Rp."}
for _waehrung, _hundertstel in HUNDERTSTEL.items():
    FAKTOREN |= {
        f"{_hundertstel}/kwh".lower(): 1.0,
        f"{_hundertstel}/kwh".lower().replace(".", ""): 1.0,
        f"{_waehrung}/kwh".lower(): 100.0,
        f"{_waehrung}/mwh".lower(): 0.1,
    }
STUNDE = timedelta(hours=1)
# Preiskategorie: 1 lässt die Raumsollwerte unverändert.
GUENSTIG, MITTEL, TEUER = 0, 1, 2


@dataclass(frozen=True)
class Stunde:
    """Eine Stunde mit ihrem Beginn in UTC und dem Preis in ct/kWh."""

    beginn: datetime
    preis: float


def preiseinheit(waehrung: str | None) -> str:
    """Hundertstel je kWh in der Währung von Home Assistant; ohne eigenen Namen Code und „-ct“."""
    if waehrung in (None, "", "EUR"):
        return "ct/kWh"
    return f"{HUNDERTSTEL.get(waehrung, f'{waehrung}-ct')}/kWh"


def faktoren(waehrung: str | None) -> dict[str, float]:
    """Alle Einheiten für den Strompreis des Hauses; auch die Währung von Home Assistant zählt dazu."""
    code = waehrung or "EUR"
    eigene = {preiseinheit(code): 1.0, f"{code}/kWh": 100.0, f"{code}/MWh": 0.1}
    return FAKTOREN | {einheit.lower(): teiler for einheit, teiler in eigene.items()}


def faktor(einheit: str | None, waehrung: str | None = None) -> float | None:
    """Faktor von der Einheit der Quelle auf ct/kWh; `None` bei unbekannter Einheit."""
    schluessel = "".join(str(einheit or "").split()).lower()
    return faktoren(waehrung).get(schluessel)


def _zeitpunkt(roh) -> datetime | None:
    if isinstance(roh, datetime):
        wert = roh
    else:
        try:
            wert = datetime.fromisoformat(str(roh))
        except (TypeError, ValueError):
            return None
    return wert.astimezone(UTC) if wert.tzinfo else None


def preis_lesen(roh, umrechnung: float) -> float | None:
    """Eine Zahl der Quelle in ct/kWh; `None`, wenn sie keine ist."""
    try:
        wert = float(roh) * umrechnung
    except (TypeError, ValueError):
        return None
    return wert if math.isfinite(wert) else None


def eintraege_lesen(
    daten: Iterable, umrechnung: float, preisfeld: str = "price_per_kwh"
) -> list[tuple[datetime, datetime, float]]:
    """Beginn, Ende (UTC) und Preis in ct/kWh je Eintrag; unlesbare Einträge entfallen."""
    ergebnis = []
    for eintrag in daten or ():
        if not isinstance(eintrag, Mapping):
            continue
        beginn, ende = _zeitpunkt(eintrag.get("start_time")), _zeitpunkt(eintrag.get("end_time"))
        preis = preis_lesen(eintrag.get(preisfeld), umrechnung)
        if beginn is None or preis is None:
            continue
        if ende is None or ende <= beginn:
            ende = beginn + STUNDE
        ergebnis.append((beginn, ende, preis))
    return ergebnis


def stundenmittel(eintraege: Iterable[tuple[datetime, datetime, float]]) -> list[Stunde]:
    """Viertelstunden und andere Teile einer Stunde zum zeitgewichteten Mittel zusammenfassen."""
    summen: dict[datetime, list[float]] = {}
    for beginn, ende, preis in eintraege:
        stunde = beginn.replace(minute=0, second=0, microsecond=0)
        dauer = (min(ende, stunde + STUNDE) - beginn).total_seconds()
        if dauer <= 0:
            continue
        summe = summen.setdefault(stunde, [0.0, 0.0])
        summe[0] += preis * dauer
        summe[1] += dauer
    return [Stunde(s, summe / dauer) for s, (summe, dauer) in sorted(summen.items()) if dauer > 0]


def tagesgrenzen(tag: date, zone: tzinfo) -> tuple[datetime, datetime]:
    """Beginn des Tages und des Folgetags in UTC; dazwischen liegen 23, 24 oder 25 Stunden."""
    anfang = datetime.combine(tag, time(0), tzinfo=zone).astimezone(UTC)
    ende = datetime.combine(tag + timedelta(days=1), time(0), tzinfo=zone).astimezone(UTC)
    return anfang, ende


def tag_vollstaendig(stunden: Iterable[Stunde], tag: date, zone: tzinfo) -> list[Stunde] | None:
    """Die Stunden des Ortstags, wenn jede von 0 bis 24 Uhr vorliegt; sonst `None`."""
    anfang, ende = tagesgrenzen(tag, zone)
    anzahl = round((ende - anfang) / STUNDE)
    je_beginn = {s.beginn: s for s in stunden if anfang <= s.beginn < ende}
    erwartet = [anfang + i * STUNDE for i in range(anzahl)]
    if any(b not in je_beginn for b in erwartet):
        return None
    return [je_beginn[b] for b in erwartet]


def kategorie(preis: float, tagespreise: Iterable[float]) -> int:
    """Günstig, mittel oder teuer nach dem Rang im Tag: unteres und oberes Drittel."""
    sortiert = sorted(tagespreise)
    anzahl = len(sortiert)
    # Kosten alle Stunden gleich viel, ist keine günstig oder teuer.
    if not anzahl or sortiert[0] == sortiert[-1]:
        return MITTEL
    drittel = round(anzahl / 3)
    if drittel and preis < sortiert[drittel]:
        return GUENSTIG
    if drittel and preis >= sortiert[anzahl - drittel]:
        return TEUER
    return MITTEL


def kappen(preis: float, untergrenze: float | None, obergrenze: float | None = None) -> float:
    """Einen Preis an den Grenzen des Datenpunkts abschneiden; ohne Untergrenze bei 0."""
    unten = 0.0 if untergrenze is None else untergrenze
    # Manche Datenpunkte melden 0 bis 0, wenn sie keine Grenze kennen.
    if obergrenze is not None and obergrenze > unten:
        preis = min(preis, obergrenze)
    return max(preis, unten)


def als_text(preis: float) -> str:
    """Dezimalzahl mit Punkt und höchstens drei Nachkommastellen."""
    text = f"{round(preis, 3):.3f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


@dataclass(frozen=True)
class Werte:
    """Was für die laufende Stunde an die Wärmepumpe geht."""

    marktpreis: float
    kategorie: int
    tagesminimum: float


def werte_jetzt(tag: list[Stunde], jetzt: datetime) -> Werte | None:
    """Preis und Kategorie der laufenden Stunde und das Tagesminimum; `None` ohne laufende Stunde."""
    beginn = jetzt.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    aktuell = next((s for s in tag if s.beginn == beginn), None)
    if aktuell is None:
        return None
    preise = [s.preis for s in tag]
    return Werte(aktuell.preis, kategorie(aktuell.preis, preise), min(preise))
