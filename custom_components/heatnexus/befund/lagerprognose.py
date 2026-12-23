"""Lagerprognose: Verbrauch aus der Außentemperatur, kommende Tage aus dem Jahresgang."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
import math

from .gradtage import GRENZE

# Monatsmittel der Lufttemperatur in Deutschland 1991 bis 2020, Januar bis Dezember.
# Quelle: Deutscher Wetterdienst, regional_averages_tm, CC BY 4.0.
JAHRESGANG = (0.9, 1.5, 4.6, 9.0, 13.1, 16.4, 18.3, 18.0, 13.8, 9.4, 4.8, 1.8)
HORIZONT_TAGE = 365
MIN_TAGE = 14
# Jüngere Tage zählen stärker: nach so vielen Tagen noch halb.
HALBWERT_TAGE = 90
# Zehn gedachte Tage stützen den Sockel, solange der Verlauf kurz ist: Er entspricht 2 K Zuwachs.
VORWISSEN_TAGE = 10
SOCKEL_K = 2.0
# Dämpft die Abweichung vom Jahresgang: Ein milder Herbst verspricht keinen milden Winter.
VERSATZ_TAGE = 60
STREUUNG_K = 3.5
# Liegt der Fühler über Wochen so weit über dem Jahresgang, hängt er im Warmen.
FUEHLER_TAGE = 30
FUEHLER_K = 6.0
# Zu früh leer ist der teure Fehler, deshalb reicht die Spanne zur kalten Seite weiter.
KAELTER_K = 5.0
MILDER_K = 3.0
HEIZTAGE_MIN = 14
OHNE_SPANNE = frozenset({5, 6, 7, 8})
# Im Sommer kennt das Vorjahr den Verbrauch besser als eine im Winter gelernte Kennlinie.
VORJAHR_ALLEIN = frozenset({6, 7, 8})


@dataclass(frozen=True)
class Prognose:
    """Tage, bis der Vorrat leer ist, im üblichen, kalten und milden Verlauf; `None` über ein Jahr."""

    tage: int | None
    kalt: int | None
    mild: int | None
    heiztage: int
    # Kein brauchbarer Außenwert: Auch gelernt wurde mit dem Jahresgang.
    nur_jahresgang: bool


def jahresgang(tag: date) -> float:
    """Übliches Tagesmittel, zwischen den Monatsmitten linear."""
    mitte = tag.replace(day=15)
    if tag < mitte:
        mitte = (mitte - timedelta(days=31)).replace(day=15)
    naechste = (mitte + timedelta(days=31)).replace(day=15)
    anteil = (tag - mitte).days / (naechste - mitte).days
    return JAHRESGANG[mitte.month - 1] * (1 - anteil) + JAHRESGANG[naechste.month - 1] * anteil


def kennlinie(tage: list[tuple[int, float, float]]) -> tuple[float, float] | None:
    """Sockel und Zuwachs je Kelvin aus (Alter, Verbrauch, Außenmittel); `None` ohne Zuwachs."""
    summe, sx, sxx = VORWISSEN_TAGE, -VORWISSEN_TAGE * SOCKEL_K, VORWISSEN_TAGE * SOCKEL_K**2
    sy = sxy = 0.0
    for alter, verbrauch, at in tage:
        gewicht = 0.5 ** (alter / HALBWERT_TAGE)
        kelvin = max(0.0, GRENZE - at)
        summe += gewicht
        sx += gewicht * kelvin
        sxx += gewicht * kelvin**2
        sy += gewicht * verbrauch
        sxy += gewicht * kelvin * verbrauch
    nenner = summe * sxx - sx**2
    if nenner <= 0:
        return None
    sockel, zuwachs = (sy * sxx - sxy * sx) / nenner, (summe * sxy - sx * sy) / nenner
    if sockel < 0:
        sockel, zuwachs = 0.0, sxy / sxx
    return (sockel, zuwachs) if zuwachs > 0 else None


def _heizkelvin(abstand: float) -> float:
    """Erwartete Kelvin unter der Grenze, wenn das Tagesmittel um den Jahresgang streut."""
    z = abstand / STREUUNG_K
    glocke = math.exp(-z * z / 2) / math.sqrt(2 * math.pi)
    return abstand * 0.5 * (1 + math.erf(z / math.sqrt(2))) + STREUUNG_K * glocke


def _bis_leer(rest: float, heute: date, bedarf: Callable[[date], float]) -> int | None:
    for i in range(HORIZONT_TAGE):
        rest -= bedarf(heute + timedelta(days=i))
        if rest <= 0:
            return i + 1
    return None


def prognose(
    rest: float, verbrauch: dict[str, float], at_je_tag: dict[str, float], heute: date
) -> Prognose | None:
    """Wie lange der Rest nach der Kennlinie reicht; `None`, wenn keine herauskommt."""
    tage = {date.fromisoformat(t): v for t, v in verbrauch.items() if t < heute.isoformat()}
    if len(tage) < MIN_TAGE:
        return None
    aussen = {t: at for t in tage if (at := at_je_tag.get(t.isoformat())) is not None}
    abweichung = sum(at - jahresgang(t) for t, at in aussen.items())
    if len(aussen) >= FUEHLER_TAGE and abweichung / len(aussen) > FUEHLER_K:
        aussen, abweichung = {}, 0.0
    gerade = kennlinie(
        [((heute - t).days - 1, v, aussen.get(t, jahresgang(t))) for t, v in tage.items()]
    )
    if gerade is None:
        return None
    sockel, zuwachs = gerade
    versatz = abweichung / (len(aussen) + VERSATZ_TAGE)

    def leer(verschub: float) -> int | None:
        return _bis_leer(
            rest,
            heute,
            lambda t: sockel + zuwachs * _heizkelvin(GRENZE - jahresgang(t) - versatz - verschub),
        )

    heiztage = sum(aussen.get(t, jahresgang(t)) < GRENZE for t in tage)
    return Prognose(leer(0.0), leer(-KAELTER_K), leer(MILDER_K), heiztage, not aussen)


def spanne_gilt(p: Prognose, tage: int, heute: date) -> bool:
    """Ob eine Spanne etwas sagt: genug Heiztage gelernt, und bis zum Datum wird meist geheizt."""
    if p.heiztage < HEIZTAGE_MIN or heute.month in OHNE_SPANNE:
        return False
    kalt = sum(jahresgang(heute + timedelta(days=i)) < GRENZE for i in range(tage))
    return 2 * kalt >= tage
