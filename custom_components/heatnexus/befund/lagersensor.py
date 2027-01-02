"""Eigener Sensor am Brennstofflager: Wechsel eines Schalters bewerten, Messwerte umrechnen und glätten."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import math
from statistics import median
from typing import Any, NamedTuple

# 488 kg Buche je Raummeter, aus dem Heizwert in `brennstoff.HEIZWERT` (LWF-Merkblatt 12).
KG_JE_RM = 488.0
OHNE_WERT = ("unavailable", "unknown")
# Je Brennstoff die Einheiten eines messenden Sensors und ihr Teiler zur Lagereinheit; dazu überall %.
EINHEITEN = {
    "pellets": {"kg": 1000.0, "t": 1.0},
    "hackgut": {"Srm": 1.0, "m³": 1.0},
    "scheitholz": {"kg": KG_JE_RM, "Rm": 1.0},
}
# Rutschende Pellets lassen den Schalter an der Kante flattern.
ANSTEHEN = timedelta(minutes=10)
TAG = timedelta(days=1)
# Manche Geräte messen nur einmal am Tag.
VERALTET_TAGE = 3
GLAETTUNG = timedelta(hours=24)
SELTENE_WERTE = 3
# In drei Tagen verbraucht der Kessel weniger, als ein Füllstandsmesser ungenau ist; danach nicht mehr.
VERGLEICHBAR = timedelta(days=VERALTET_TAGE)
# Eine Lieferung braucht den Messwert vom Tag davor, auch wenn der Wagen schon vorgestern kam.
AUFHEBEN = timedelta(hours=72)


class Wechsel(NamedTuple):
    """Ein Schalter hat umgeschaltet."""

    erreicht: bool
    # Ob der Zeitpunkt feststeht; nach mehr als einem Tag ohne Zustand lernt die Rechnung nichts.
    zeit_bekannt: bool
    # Dauer des abgelösten Zustands.
    davor: timedelta
    # Ob „erreicht“ davor schon einmal zählte; der erste bekannte Zustand zählt nicht.
    erneut: bool


def erreicht(zustand: str | None, meldet_an: bool) -> bool | None:
    """Ob der Schalter das Erreichen meldet; ein Ausfall ist kein Zustand."""
    if zustand not in ("on", "off"):
        return None
    return (zustand == "on") is meldet_an


def bewerten(
    merker: dict[str, Any] | None,
    jetzt_erreicht: bool | None,
    quelle: str,
    seit: datetime,
    jetzt: datetime,
) -> tuple[dict[str, Any] | None, Wechsel | None]:
    """Den Zustand mit dem letzten gültigen vergleichen; `seit` ist sein Beginn, frühestens der Start.

    `quelle` nennt Entität und Schaltsinn: Nach einer neuen Zuordnung wird der erste Zustand nur gemerkt.
    """
    bekannt = merker if merker and merker.get("quelle") == quelle else None
    if jetzt_erreicht is None:
        return bekannt, None
    if bekannt and bekannt["erreicht"] == jetzt_erreicht:
        return bekannt | {"gesehen": jetzt.isoformat()}, None
    # In einer Zone zieht Python die Uhrzeiten ab; die Zeitumstellung zählte sonst als Dauer.
    if jetzt.astimezone(UTC) - seit.astimezone(UTC) < ANSTEHEN:
        return bekannt, None
    neu = {
        "quelle": quelle,
        "erreicht": jetzt_erreicht,
        "seit": seit.isoformat(),
        "gesehen": jetzt.isoformat(),
    }
    if bekannt is None:
        return neu, None
    if jetzt_erreicht or bekannt.get("gemeldet"):
        neu["gemeldet"] = True
    luecke = seit - datetime.fromisoformat(bekannt["gesehen"])
    davor = seit - datetime.fromisoformat(bekannt["seit"])
    return neu, Wechsel(jetzt_erreicht, luecke <= TAG, davor, bool(bekannt.get("gemeldet")))


def gesperrt(lager: dict[str, Any], mindestens: float) -> bool:
    """„Min“ zählt einmal je Lieferung: Seit der letzten Buchung kam keine Menge dazu.

    Ein um `mindestens` höher gezählter Bestand als bei „Min“ ist auch eine Befüllung.
    """
    gezaehlt = 0.0
    for eintrag in reversed(lager.get("lieferungen") or []):
        if (eintrag.get("menge") or 0) > 0:
            return False
        if eintrag.get("gemessen") == "min":
            return gezaehlt < eintrag["rest"] + mindestens
        gezaehlt = max(gezaehlt, eintrag.get("rest") or 0.0)
    return False


def umrechnen(wert: Any, einheit: str | None, art: str, voll: float | None) -> float | None:
    """Ein Messwert in der Lagereinheit; `None` bei fremder Einheit, Unsinn oder % ohne vollen Bestand."""
    try:
        zahl = float(wert)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(zahl) or zahl < 0:
        return None
    if einheit == "%":
        return round(zahl / 100 * voll, 3) if voll and zahl <= 100 else None
    teiler = EINHEITEN[art].get(einheit or "")
    return round(zahl / teiler, 3) if teiler else None


def einheit_passt(einheit: str | None, art: str) -> bool:
    """Ob sich ein Messwert in dieser Einheit auf den Brennstoff umrechnen lässt."""
    return einheit == "%" or einheit in EINHEITEN[art]


def messen(lager: dict[str, Any], wert: float, zeit: datetime) -> dict[str, Any]:
    """Einen Messwert ins Lager legen, je Stunde den letzten; ein schon bekannter ändert nichts."""
    reihe = lager.get("gemessen") or []
    bekannt = reihe[-1][0] if reihe else lager.get("gemessen_bis")
    if bekannt and zeit <= datetime.fromisoformat(bekannt):
        return lager
    stempel = zeit.isoformat()
    neu = [
        [z, w]
        for nr, (z, w) in enumerate(reihe)
        if z[:13] != stempel[:13]
        and (zeit - datetime.fromisoformat(z) <= AUFHEBEN or nr >= len(reihe) - SELTENE_WERTE)
    ]
    return lager | {"gemessen": [*neu, [stempel, wert]]}


def messwert(reihe: list[list[Any]] | None) -> tuple[float, str] | None:
    """Der geglättete Messwert und der Zeitpunkt der letzten Messung.

    Zu wenige Werte aus vergleichbarer Zeit ergeben keinen Median; dann gilt der letzte.
    """
    if not reihe:
        return None
    letzte = datetime.fromisoformat(reihe[-1][0])

    def aus(spanne: timedelta) -> list[float]:
        return [w for z, w in reihe if letzte - datetime.fromisoformat(z) <= spanne]

    werte = aus(GLAETTUNG)
    if len(werte) < SELTENE_WERTE:
        werte = aus(VERGLEICHBAR)[-SELTENE_WERTE:]
    if len(werte) < SELTENE_WERTE:
        werte = werte[-1:]
    return round(median(werte), 3), reihe[-1][0]


def messwert_vor(lager: dict[str, Any], tag: str) -> tuple[float, str] | None:
    """Der Messwert vom Tag davor: Am Liefertag selbst kann der Sensor die Lieferung schon sehen.

    Misst der Sensor erst seit diesem Tag und ist noch nichts gebucht, gilt sein erster Wert.
    """
    reihe = lager.get("gemessen") or []
    if reihe and reihe[0][0][:10] == tag and lager.get("bestand") is None:
        return reihe[0][1], reihe[0][0]
    return messwert([m for m in reihe if m[0][:10] < tag])


def anstieg(lager: dict[str, Any], tag: str) -> float:
    """Um wie viel der Messwert vor diesem Tag zuletzt gestiegen ist."""
    reihe = [m for m in lager.get("gemessen") or [] if m[0][:10] < tag]
    anfang, ende = messwert([m for m in reihe if m[0][:10] == reihe[0][0][:10]]), messwert(reihe)
    return round(max(ende[0] - anfang[0], 0.0), 3) if anfang and ende else 0.0


def nach_buchung(lager: dict[str, Any], tag: str) -> dict[str, Any]:
    """Die Messwerte bis zum Tag einer Buchung verfallen; bis zum nächsten gilt die Rechnung."""
    if not (reihe := lager.get("gemessen")):
        return lager
    return lager | {
        "gemessen": [m for m in reihe if m[0][:10] > tag],
        "gemessen_bis": reihe[-1][0],
    }


def veraltet(zeit: str, heute: date) -> bool:
    """Ob seit mehr als drei Tagen kein neuer Messwert kam."""
    return (heute - date.fromisoformat(zeit[:10])).days > VERALTET_TAGE
