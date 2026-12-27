"""Ruhe in der Automatik: Ein Wechsel kommt erst, wenn er mehrere Takte hält.

Die Regel liefert, was sie jetzt wollte. Hier entscheidet sich, ob das schon gilt.
Reine Funktionen, ohne Home Assistant.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

from .profile import Werte
from .regel import (
    ANLASS_MODELL,
    SAISON_RAUM_K,
    ZUSTAND_JE_ART,
    Entscheidung,
    Gedaechtnis,
    Lage,
    Zustand,
    absenkung_laeuft,
    abweichung,
    dauer,
    nach_minuten,
    soll_bezug,
    zustand_aus,
)

EINGRIFFE = frozenset({Zustand.SONNENTAG, Zustand.NUR_WW, Zustand.HEIZPAUSE, Zustand.ABWESEND})
# Diese Zustände schützen oder halten an; sie warten auf keinen Takt.
SOFORT = frozenset({Zustand.SICHERHEIT, Zustand.PAUSIERT, Zustand.FENSTER, Zustand.KEINE_DATEN})
_IN_SICHT = {
    Zustand.SONNENTAG: "Bald Sonnentag ({n} von {noetig} Prüfungen): {grund}",
    Zustand.NUR_WW: "Bald nur Warmwasser ({n} von {noetig} Prüfungen): {grund}",
    Zustand.HEIZPAUSE: "Bald Heizpause ({n} von {noetig} Prüfungen): {grund}",
    Zustand.ABWESEND: "Bald Absenkung wegen Abwesenheit ({n} von {noetig} Prüfungen): {grund}",
}
_RUECKKEHR = "Bald zurück ins Programm ({n} von {noetig} Prüfungen): {grund}"
_HAELT = "Hält bis {zeit}, dann neu prüfen: {grund}"


@dataclass(frozen=True)
class Verlauf:
    """Welcher Wechsel gerade gezählt wird und bis wann der letzte hält; lebt im Speicher."""

    kandidat: Zustand | None = None
    zaehler: int = 0
    halten_bis: datetime | None = None


@dataclass(frozen=True)
class Anstehend:
    """Ein Wechsel, den die Regel will, der aber noch nicht gilt."""

    zustand: Zustand
    zaehler: int
    noetig: int
    halten_bis: datetime | None = None
    # Ob damit eine Heizpause endet, die beim Zählen noch lief.
    pausenende: bool = False


@dataclass(frozen=True)
class Ergebnis:
    """Was gilt, was weiter gezählt wird und was ansteht."""

    entscheidung: Entscheidung
    verlauf: Verlauf
    anstehend: Anstehend | None = None


def fruehester_beginn(w: Werte, jetzt: datetime, aufgang: datetime | None) -> datetime | None:
    """Ab wann am Tag von `jetzt` die Sonne als Anlass gilt; `None` heißt ohne Sperre."""
    if w.beginn_art == "aus":
        return None
    if w.beginn_art == "aufgang" and aufgang is not None:
        return aufgang
    stunde, minute = (int(teil) for teil in w.beginn_uhrzeit.split(":"))
    return jetzt.replace(hour=stunde, minute=minute, second=0, microsecond=0)


def laufend(g: Gedaechtnis, jetzt: datetime) -> Zustand:
    """Was an der Steuerung gilt; eine abgelaufene Absenkung zählt bis zum Aufräumen mit."""
    zustand = zustand_aus(g, jetzt)
    if zustand is Zustand.PROGRAMM and g.absenkung_art in ZUSTAND_JE_ART:
        return ZUSTAND_JE_ART[g.absenkung_art]
    return zustand


def _dringend(
    kandidat: Entscheidung, vorher: Zustand, lage: Lage, alt: Gedaechtnis, w: Werte
) -> bool:
    """Was schützt oder Wärme zurückholt, wartet nicht."""
    if kandidat.zustand in SOFORT or any(a.sicherheit for a in kandidat.aktionen):
        return True
    # Folgt auf eine Heizpause direkt ein Eingriff, ist ihr Ende so dringend wie ohne ihn.
    if vorher not in EINGRIFFE or (kandidat.zustand in EINGRIFFE and kandidat.ende is None):
        return False
    soll = soll_bezug(lage, alt)
    # Nur Warmwasser endet in der Regel schon ab −SAISON_RAUM_K unter Ziel; das gilt hier ebenso sofort.
    grenze_k = min(w.rueckkehr_k, SAISON_RAUM_K) if vorher is Zustand.NUR_WW else w.rueckkehr_k
    kalt = soll is not None and bool(lage.raeume) and abweichung(lage, soll) < -grenze_k
    heimgekehrt = vorher is Zustand.ABWESEND and not lage.abwesend
    abgeschaltet = vorher is Zustand.SONNENTAG and not w.sonnentag
    # Die Vorausschau des Hausmodells hält ihre Stufen selbst; ihr Ende gilt sofort.
    modell = alt.absenkung_anlass == ANLASS_MODELL
    return kalt or lage.ruhig is False or heimgekehrt or abgeschaltet or modell


def _gilt(kandidat: Entscheidung, jetzt: datetime, w: Werte) -> Ergebnis:
    return Ergebnis(kandidat, Verlauf(halten_bis=nach_minuten(jetzt, w.halten_min)))


def _haelt(bis: datetime | None, jetzt: datetime) -> bool:
    return bis is not None and dauer(jetzt, bis).total_seconds() > 0


def _bleiben(
    kandidat: Entscheidung,
    alt: Gedaechtnis,
    vorher: Zustand,
    a: Anstehend,
    verlauf: Verlauf,
    lage: Lage,
) -> Ergebnis:
    # Läuft die Pause beim Zählen ab, bleibt der Vermerk über `lage` bestehen, bis der Wechsel gilt.
    lief = lage.pausenende_zaehlt or absenkung_laeuft(alt, lage.jetzt)
    if vorher is Zustand.HEIZPAUSE and kandidat.zustand is not Zustand.NUR_WW and lief:
        a = replace(a, pausenende=True)
    if a.halten_bis is not None:
        text = _HAELT.format(zeit=a.halten_bis.strftime("%H:%M"), grund=kandidat.begruendung)
    else:
        muster = _IN_SICHT.get(kandidat.zustand, _RUECKKEHR)
        text = muster.format(n=a.zaehler, noetig=a.noetig, grund=kandidat.begruendung)
    return Ergebnis(Entscheidung(vorher, (), text, alt), verlauf, a)


def _zaehlt_als(kandidat: Entscheidung, vorher: Zustand) -> Zustand:
    """Das Ende einer Heizpause zählt gleich, ob danach das Programm oder ein Eingriff gilt."""
    if vorher is Zustand.HEIZPAUSE and kandidat.zustand in (Zustand.SONNENTAG, Zustand.ABWESEND):
        return Zustand.PROGRAMM
    return kandidat.zustand


def _wartend(kandidat: Entscheidung, verlauf: Verlauf, jetzt: datetime, w: Werte) -> Verlauf:
    """Im Brand zählen die Takte weiter; zwischen zwei kurzen Läufen reichten sie sonst nie."""
    if _haelt(verlauf.halten_bis, jetzt):
        return Verlauf(halten_bis=verlauf.halten_bis)
    zaehler = verlauf.zaehler if verlauf.kandidat is kandidat.wartet else 0
    return Verlauf(kandidat.wartet, min(zaehler + 1, w.beginn_laeufe), verlauf.halten_bis)


def stabilisieren(
    kandidat: Entscheidung,
    alt: Gedaechtnis,
    verlauf: Verlauf,
    lage: Lage,
    w: Werte,
    *,
    takt: bool,
    erzwingen: bool = False,
) -> Ergebnis:
    """Den Kandidaten der Regel gelten lassen oder den laufenden Zustand halten."""
    jetzt, halten = lage.jetzt, verlauf.halten_bis
    vorher = laufend(alt, jetzt)
    if not kandidat.aktionen or kandidat.zustand is vorher:
        if takt and kandidat.wartet is not None:
            return Ergebnis(kandidat, _wartend(kandidat, verlauf, jetzt, w))
        return Ergebnis(kandidat, Verlauf(halten_bis=halten) if takt else verlauf)
    # Neben einem wartenden Eingriff gilt ein Ende sofort; mit jedem Brennerlauf zählte es sonst neu.
    if erzwingen or kandidat.wartet is not None or _dringend(kandidat, vorher, lage, alt, w):
        return _gilt(kandidat, jetzt, w)
    noetig = w.beginn_laeufe if kandidat.zustand in EINGRIFFE else w.ende_laeufe
    if _haelt(halten, jetzt):
        a = Anstehend(kandidat.zustand, 0, noetig, halten)
        return _bleiben(kandidat, alt, vorher, a, Verlauf(halten_bis=halten), lage)
    ziel = _zaehlt_als(kandidat, vorher)
    zaehler = verlauf.zaehler if verlauf.kandidat is ziel else 0
    if not takt:
        a = Anstehend(kandidat.zustand, zaehler, noetig)
        return _bleiben(kandidat, alt, vorher, a, verlauf, lage)
    zaehler += 1
    if zaehler >= noetig:
        return _gilt(kandidat, jetzt, w)
    a = Anstehend(kandidat.zustand, zaehler, noetig)
    return _bleiben(kandidat, alt, vorher, a, Verlauf(ziel, zaehler, halten), lage)
