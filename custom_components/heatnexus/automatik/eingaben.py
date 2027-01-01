"""Eingänge der Automatik aufbereiten: gedämpfte AT, Raum, Sonne, Fenster.

Reine Rechnungen ohne Home Assistant; Zeiten kommen als `datetime` mit Zone.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
import math
from typing import Any, NamedTuple

# Unter so vielen Vergleichstagen sagt der PV-Ertrag nichts über die Sonne.
PV_MIN_TAGE = 7
# Ein Thermostat in diesen Zuständen liefert nichts; er zählt dann nicht.
NICHT_ERREICHBAR = frozenset({"unavailable", "unknown"})

HALBE_STUNDE_S = 1800


def daempfen(
    stufen: tuple[float, float] | None, messwert: float, dt_s: float, tau_h: float
) -> tuple[float, float]:
    """Zwei Filter erster Ordnung hintereinander, wie die gedämpfte AT bei Siemens."""
    if stufen is None:
        return (messwert, messwert)
    alpha = 1.0 - math.exp(-max(dt_s, 0.0) / (tau_h * 3600.0))
    eins = stufen[0] + alpha * (messwert - stufen[0])
    zwei = stufen[1] + alpha * (eins - stufen[1])
    return (eins, zwei)


def raumwert(werte: list[float | None], art: str) -> float | None:
    """Mittel der Fühler oder der kälteste Raum; ohne gültigen Wert nichts."""
    gueltig = [wert for wert in werte if wert is not None]
    if not gueltig:
        return None
    return min(gueltig) if art == "minimum" else sum(gueltig) / len(gueltig)


# Was ein Raumfühler und ein Außenfühler messen können; 85 und −127 °C sind Fehlerwerte üblicher Fühler.
RAUM_BEREICH = (-30.0, 50.0)
AUSSEN_BEREICH = (-50.0, 60.0)


class Messung(NamedTuple):
    """Ein Raum: Ist, eigenes Ziel und ob er Wärme anfordert."""

    ist: float
    ziel: float | None
    heizt: bool | None
    # Von Hand oder per Automation ausgeschaltet: kein Bedarf, kein Ziel, gemessen wird weiter.
    aus: bool = False


def zahl(wert: Any) -> float | None:
    """Endliche Zahl oder nichts; Wahrheitswerte zählen nicht als Zahl."""
    if wert is None or isinstance(wert, bool):
        return None
    try:
        zahl = float(wert)
    except (TypeError, ValueError):
        return None
    return zahl if math.isfinite(zahl) else None


def temperatur(wert: Any, bereich: tuple[float, float]) -> float | None:
    """Eine Temperatur innerhalb dessen, was der Fühler messen kann; sonst nichts."""
    grad = zahl(wert)
    return grad if grad is not None and bereich[0] <= grad <= bereich[1] else None


def ist_thermostat(entity_id: str) -> bool:
    """Ob ein Raum eine Klima-Entität ist, die Ist, Ziel und Anforderung kennt."""
    return entity_id.startswith("climate.")


def hat_thermostat(raeume: Iterable[str]) -> bool:
    """Ob unter den Räumen ein Thermostat ist."""
    return any(map(ist_thermostat, raeume))


def eigene_ziele(konfig: Mapping[str, Any]) -> bool:
    """Ob die Räume eigene Ziele haben (Thermostate oder Wunschtemperatur); sonst gilt `1/1`."""
    return hat_thermostat(konfig["raeume"]) or konfig.get("raum_ziel") is not None


def waermeanforderung(attribute: Mapping[str, Any]) -> float | None:
    """Anforderung eines Thermostats in Prozent; ohne Prozentwert 0 oder 100 nach `hvac_action`.

    tado meldet unter `heating_power` Prozent, Better Thermostat die Aufheizrate in °C je Minute,
    immer über 0 und unter 1. Ein solcher Wert sagt nichts über die Anforderung.
    """
    prozent = zahl(attribute.get("heating_power"))
    if prozent is not None and not 0 < prozent < 1:
        return prozent
    aktion = attribute.get("hvac_action")
    return None if aktion is None else (100.0 if aktion == "heating" else 0.0)


def messmerkmal(entity_id: str) -> str | None:
    """Wo der Messwert eines Raums steht: im Zustand, beim Thermostat in einem Attribut."""
    return "current_temperature" if ist_thermostat(entity_id) else None


def raum_messung(entity_id: str, zustand: str, attribute: Mapping[str, Any]) -> Messung | None:
    """Ist, eigenes Ziel und Wärmeanforderung eines Raums; ein Sensor kennt nur den Ist-Wert."""
    if (merkmal := messmerkmal(entity_id)) is None:
        return (
            None if (ist := temperatur(zustand, RAUM_BEREICH)) is None else Messung(ist, None, None)
        )
    if (
        zustand in NICHT_ERREICHBAR
        or (ist := temperatur(attribute.get(merkmal), RAUM_BEREICH)) is None
    ):
        return None
    if zustand == "off":
        return Messung(ist, None, False, aus=True)
    return Messung(
        ist, zahl(attribute.get("temperature")), attribute.get("hvac_action") == "heating"
    )


@dataclass(frozen=True)
class Lauf:
    """Wie lange eine Quelle heute geliefert hat; `seit` ist gesetzt, solange sie läuft."""

    datum: str = ""
    minuten: float = 0.0
    seit: datetime | None = None


def lauf_fortschreiben(lauf: Lauf, jetzt: datetime, laeuft: bool) -> Lauf:
    """Den Stand zu `jetzt` bilden; ein neuer Tag beginnt bei null, ein Lauf ab Mitternacht."""
    heute = jetzt.date().isoformat()
    if lauf.datum != heute:
        mitternacht = jetzt.replace(hour=0, minute=0, second=0, microsecond=0)
        lauf = Lauf(datum=heute, seit=mitternacht if lauf.seit is not None else None)
    if laeuft and lauf.seit is None:
        return replace(lauf, seit=jetzt)
    if not laeuft and lauf.seit is not None:
        return replace(lauf, minuten=lauf_minuten(lauf, jetzt), seit=None)
    return lauf


def lauf_minuten(lauf: Lauf, jetzt: datetime) -> float:
    """Minuten des Tages bis `jetzt`, der laufende Abschnitt eingerechnet."""
    # Über Zeitstempel: Bei gleicher Zone rechnet Python mit der Wanduhr, falsch zur Umstellung.
    offen = (jetzt.timestamp() - lauf.seit.timestamp()) / 60 if lauf.seit is not None else 0.0
    return lauf.minuten + max(offen, 0.0)


def lauf_als_dict(lauf: Lauf) -> dict[str, Any]:
    """Für den Store."""
    return {
        "datum": lauf.datum,
        "minuten": lauf.minuten,
        "seit": lauf.seit.isoformat() if lauf.seit else None,
    }


def lauf_aus_dict(roh: Any) -> Lauf:
    """Aus dem Store; Unlesbares ergibt einen leeren Stand."""
    if not isinstance(roh, Mapping):
        return Lauf()
    try:
        seit = datetime.fromisoformat(roh["seit"]) if roh.get("seit") else None
        return Lauf(str(roh.get("datum") or ""), float(roh.get("minuten") or 0.0), seit)
    except (TypeError, ValueError):
        return Lauf()


def vorrang_tage(minuten_je_tag: Mapping[str, float], heute: date, schwelle: float) -> int:
    """An wie vielen der drei Tage vor `heute` die Vorrangquelle mindestens `schwelle` Minuten lieferte."""
    tage = {(heute - timedelta(days=n)).isoformat() for n in (1, 2, 3)}
    return sum(1 for tag, minuten in minuten_je_tag.items() if tag in tage and minuten >= schwelle)


def sonnenquote_aus_bewoelkung(
    stunden: list[tuple[datetime, float | None]],
    aufgang: datetime,
    untergang: datetime,
    ab: datetime | None = None,
) -> float | None:
    """100 minus mittlere Bewölkung der hellen Stunden; mit `ab` nur der Rest des Tages."""
    if ab is not None:
        aufgang = max(aufgang, ab.replace(minute=0, second=0, microsecond=0))
    werte = [
        wolken for zeit, wolken in stunden if wolken is not None and aufgang <= zeit < untergang
    ]
    if not werte:
        return None
    return max(0.0, min(100.0, 100.0 - sum(werte) / len(werte)))


def sonnenquote_aus_pv(heute_kwh: float | None, bisher: list[float]) -> float | None:
    """Erwarteter PV-Ertrag heute im Verhältnis zum besten Tag der letzten Wochen."""
    if heute_kwh is None or len(bisher) < PV_MIN_TAGE:
        return None
    bester = max([heute_kwh, *bisher])
    if bester <= 0:
        return None
    return max(0.0, min(100.0, 100.0 * heute_kwh / bester))


def tagesmittel(tage: list[tuple[date, float | None, float | None]], tag: date) -> float | None:
    """Mittel aus Höchst- und Tiefstwert der Tagesprognose; ohne Tiefstwert der Höchstwert."""
    for datum, hoch, tief in tage:
        if datum != tag or hoch is None:
            continue
        return hoch if tief is None else (hoch + tief) / 2
    return None


# Bis zu dieser Stunde reicht die Nacht, die ein Wechsel auf nur Warmwasser überstehen muss.
MORGEN_STUNDE = 9


def minimum_bis_morgen(
    stunden: Iterable[tuple[datetime, float | None]], jetzt: datetime
) -> float | None:
    """Tiefster Prognosewert von der laufenden Stunde bis zum nächsten Morgen."""
    tag = jetzt.date() + timedelta(days=1 if jetzt.hour >= MORGEN_STUNDE else 0)
    ende = datetime.combine(tag, time(MORGEN_STUNDE), jetzt.tzinfo)
    beginn = jetzt.replace(minute=0, second=0, microsecond=0)
    werte = [wert for zeit, wert in stunden if wert is not None and beginn <= zeit <= ende]
    return min(werte) if werte else None


# Manche Wetterdienste liefern nur jede dritte Stunde; eine längere Lücke sagt nichts über die Zeit dazwischen.
LUECKE_HOECHSTENS = timedelta(hours=3)


def nach_minuten(zeit: datetime, minuten: float) -> datetime:
    """`minuten` echte Minuten nach `zeit`; über UTC, so zählt eine Zeitumstellung nicht mit."""
    return (zeit.astimezone(UTC) + timedelta(minutes=minuten)).astimezone(zeit.tzinfo)


def stunden_ueberbruecken(
    stunden: Iterable[tuple[datetime, float | None]],
) -> list[tuple[datetime, float]]:
    """Die Stundenwerte nach der Zeit; Lücken bis drei Stunden füllt die Gerade zwischen den Nachbarn."""
    bekannt = sorted((zeit.timestamp(), zeit, wert) for zeit, wert in stunden if wert is not None)
    voll: list[tuple[datetime, float]] = []
    for i, (stempel, zeit, wert) in enumerate(bekannt):
        voll.append((zeit, float(wert)))
        if i + 1 == len(bekannt):
            break
        spanne = timedelta(seconds=bekannt[i + 1][0] - stempel)
        if spanne > LUECKE_HOECHSTENS:
            continue
        for schritt in range(1, math.ceil(spanne / timedelta(hours=1))):
            dazwischen = nach_minuten(zeit, 60 * schritt)
            anteil = timedelta(hours=schritt) / spanne
            voll.append((dazwischen, wert + (bekannt[i + 1][2] - wert) * anteil))
    return voll


# Der größte übliche Schritt eines Fühlers; so viel fällt die Anzeige auch ohne offenes Fenster.
STURZ_MINDESTENS_K = 0.5


def temperatursturz(
    verlauf: list[tuple[float, float]], schwelle_k_je_h: float, fenster_s: float = 600.0
) -> bool:
    """Ob der Raum im Zeitfenster schneller fällt als die Schwelle; `verlauf` aufsteigend.

    Ein einzelner Schritt eines groben Fühlers zählt nicht: Der Abfall muss größer sein als 0,5 K.
    """
    if len(verlauf) < 2:
        return False
    ende_zeit, ende_wert = verlauf[-1]
    for zeit, wert in verlauf:
        dauer = ende_zeit - zeit
        if dauer > fenster_s:
            continue
        if dauer < 60:
            return False
        abfall = round(wert - ende_wert, 3)
        return abfall > STURZ_MINDESTENS_K and abfall / dauer * 3600.0 >= schwelle_k_je_h
    return False


def heizgrenze_halten(
    at: float | None, grenze: float | None, vorher: bool | None, hysterese: float = 1.0
) -> bool | None:
    """Über der Heizgrenze der Steuerung: an über Grenze + Hysterese, aus darunter; dazwischen hält.

    Ohne Vorzustand entscheidet im Band die Seite der Grenze.
    """
    if at is None or grenze is None:
        return None
    if at > grenze + hysterese:
        return True
    if at < grenze - hysterese:
        return False
    return vorher if vorher is not None else at > grenze


def mittel_der_stunde(
    reihe: Sequence[tuple[datetime, float | None]], stunde: datetime
) -> float | None:
    """Zeitgewichtetes Mittel über die Stunde; deckt kein Wert eine halbe Stunde, `None`."""
    ende = stunde + timedelta(hours=1)
    summe, dauer = 0.0, 0.0
    wert, seit = None, stunde
    for zeit, neu in reihe:
        if zeit >= ende:
            break
        if zeit > stunde and wert is not None:
            summe += wert * (zeit - seit).total_seconds()
            dauer += (zeit - seit).total_seconds()
        wert, seit = neu, max(zeit, stunde)
    if wert is not None:
        summe += wert * (ende - seit).total_seconds()
        dauer += (ende - seit).total_seconds()
    return summe / dauer if dauer >= HALBE_STUNDE_S else None


def wert_zur_stunde(
    reihe: Sequence[tuple[datetime, float | None]], stunde: datetime
) -> float | None:
    """Der Wert, der zur vollen Stunde galt; davor der erste innerhalb der Stunde."""
    geltend = None
    for zeit, wert in reihe:
        if zeit <= stunde:
            geltend = wert
        elif geltend is None and zeit < stunde + timedelta(hours=1):
            return wert
        else:
            break
    return geltend


class Stundenreihe:
    """Eine aufsteigende Reihe für viele Stunden: jede Abfrage sucht ihren Ausschnitt per Bisektion.

    Das Ergebnis gleicht `mittel_der_stunde` und `wert_zur_stunde` auf der ganzen Reihe.
    """

    def __init__(self, reihe: Sequence[tuple[datetime, float | None]]) -> None:
        self._reihe = reihe
        self._zeiten = [zeit for zeit, _ in reihe]

    def _ausschnitt(self, stunde: datetime) -> Sequence[tuple[datetime, float | None]]:
        """Der zur Stunde geltende Eintrag und alle bis vor ihr Ende."""
        beginn = bisect_right(self._zeiten, stunde)
        ende = bisect_left(self._zeiten, stunde + timedelta(hours=1))
        return self._reihe[max(beginn - 1, 0) : ende]

    def mittel(self, stunde: datetime) -> float | None:
        return mittel_der_stunde(self._ausschnitt(stunde), stunde)

    def zur_stunde(self, stunde: datetime) -> float | None:
        return wert_zur_stunde(self._ausschnitt(stunde), stunde)
