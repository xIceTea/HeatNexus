"""Was die Regel geprüft hat, als Liste von Bewertungen für Anzeige und Regellauf.

Reine Funktionen, ohne Home Assistant; der Server liefert Struktur, das Panel den Text.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import datetime
from typing import Any

from .profile import Werte
from .regel import (
    KREIS_RUHT,
    PAUSE_SONNE_PLUS,
    PROGRAMMWAHL,
    SAISON_RAUM_K,
    SONDERBETRIEB,
    SONNE_RAUM_K,
    VORLAUF_UNTERGANG,
    Gedaechtnis,
    Lage,
    Zustand,
    absenkgrenze,
    grenze,
    pause_haengt_am_abschalten,
    raeume_zum_ziel,
    sonne_im_fenster,
    tagesmittel_mild,
)

# Bei einem Eingriff: die Anlässe, von denen einer ihn auslöst, und die Bedingungen, die ihn zulassen.
TRAGEND: dict[Zustand, tuple[tuple[str, ...], tuple[str, ...]]] = {
    Zustand.SONNENTAG: (
        ("sonne", "vorrang", "hausmodell"),
        ("beginn", "raeume", "programmwahl", "betriebsart"),
    ),
    Zustand.HEIZPAUSE: (
        ("at_prognose", "at_gedaempft", "tagesmittel", "sonne", "vorrang", "raeume", "hausmodell"),
        ("raeume", "thermostate"),
    ),
    Zustand.NUR_WW: (("at_gedaempft", "tagesmittel", "sonne"), ("raeume", "thermostate")),
    Zustand.ABWESEND: (("abwesend",), ()),
}
# Sonst entscheidet die erste Bedingung dieser Reihe, die nicht erfüllt ist.
REIHE = (
    "brand",
    "daten",
    "prognose",
    "fenster",
    "programmwahl",
    "absenkgrenze",
    "betriebsart",
    "beginn",
    "raeume",
    "thermostate",
    "sonne",
)


@dataclass(frozen=True)
class Bewertung:
    """Eine geprüfte Bedingung: Wert, Schwelle, Einheit und ob sie erfüllt ist."""

    name: str
    erfuellt: bool
    wert: float | str | None = None
    schwelle: float | str | None = None
    einheit: str = ""
    entscheidend: bool = False
    quelle: str | None = None


def _rund(wert: float | None) -> float | None:
    return None if wert is None else round(wert, 1)


def _uhr(zeit: datetime | None) -> str | None:
    return None if zeit is None else zeit.strftime("%H:%M")


def _beginn_schwelle(lage: Lage) -> str | None:
    """Vor dem Fenster sein Beginn, ab dem Beginn sein Ende (Untergang − 2 h)."""
    vor_beginn = lage.fruehester_beginn is not None and lage.jetzt < lage.fruehester_beginn
    if lage.sonnenuntergang is not None and not vor_beginn:
        return _uhr(lage.sonnenuntergang - VORLAUF_UNTERGANG)
    return _uhr(lage.fruehester_beginn)


def _ueber(wert: float | None, schwelle: float, gleich: bool = False) -> bool:
    if wert is None:
        return False
    return wert >= schwelle if gleich else wert > schwelle


def _temperaturen(lage: Lage, w: Werte, zustand: Zustand) -> list[Bewertung]:
    heizgrenze = grenze(lage, w)
    oben = heizgrenze + w.hysterese
    prognose = min(lage.at_prognose) if lage.at_prognose else None
    # Nur Warmwasser misst heute und morgen, die Heizpause den heutigen Tag.
    mittel, mild_ab = (
        tagesmittel_mild(lage, w) if zustand is Zustand.NUR_WW else (lage.mittel_heute, heizgrenze)
    )
    return [
        Bewertung(
            "at_gedaempft",
            _ueber(lage.at_gedaempft, oben),
            _rund(lage.at_gedaempft),
            _rund(oben),
            "°C",
        ),
        Bewertung(
            "tagesmittel",
            _ueber(mittel, mild_ab, gleich=True),
            _rund(mittel),
            _rund(mild_ab),
            "°C",
        ),
        # Ruht der Kreis, beginnt trotzdem keine Pause daraus; das sagt „betriebsart“.
        Bewertung(
            "at_prognose",
            _ueber(prognose, oben, gleich=True),
            _rund(prognose),
            _rund(oben),
            "°C",
        ),
    ]


def _schwellen(zustand: Zustand, w: Werte) -> tuple[float, float]:
    """Sonnenquote und Raumabstand, die die Regel für diesen Zustand verlangt."""
    if zustand is Zustand.HEIZPAUSE:
        return w.sonnenquote + PAUSE_SONNE_PLUS, -SAISON_RAUM_K
    if zustand is Zustand.NUR_WW:
        return w.sonnenquote, -SAISON_RAUM_K
    return w.sonnenquote, -SONNE_RAUM_K


def _absenkgrenze(lage: Lage, g: Gedaechtnis, w: Werte) -> list[Bewertung]:
    """Nur wenn eine Heizpause allein daran scheitert, dass die Steuerung den Kreis nicht abschaltet."""
    if not pause_haengt_am_abschalten(lage, g, w):
        return []
    if (ab := absenkgrenze(lage)) is None:
        return [Bewertung("absenkgrenze", False)]
    return [Bewertung("absenkgrenze", False, _rund(lage.at_steuerung), _rund(ab), "°C")]


def _messen(
    lage: Lage, g: Gedaechtnis, w: Werte, zustand: Zustand, wartet: bool
) -> list[Bewertung]:
    _, abstand = raeume_zum_ziel(lage, g)
    # Sind alle Thermostate aus, rechnet die Regel mit „am Ziel“; kein Raum hält den Eingriff auf.
    alle_aus = not lage.raeume and lage.raum is not None
    quote = lage.sonnenquote
    sonne_ab, raum_ab = _schwellen(zustand, w)
    return [
        Bewertung("daten", lage.daten_ok and lage.raum is not None),
        Bewertung("prognose", lage.prognose_ok),
        Bewertung("fenster", not lage.fenster_offen),
        Bewertung(
            "beginn", sonne_im_fenster(lage), _uhr(lage.jetzt), _beginn_schwelle(lage), "uhr"
        ),
        Bewertung("sonne", _ueber(quote, sonne_ab, gleich=True), _rund(quote), sonne_ab, "%"),
        Bewertung(
            "vorrang",
            bool(lage.vorrang_laeuft),
            _rund(lage.vorrang_minuten),
            None,
            "min",
            quelle=lage.vorrang_name,
        ),
        Bewertung(
            "raeume",
            alle_aus or _ueber(abstand, raum_ab, gleich=True),
            _rund(abstand),
            raum_ab,
            "K",
        ),
        Bewertung("thermostate", lage.ruhig is not False),
        *_temperaturen(lage, w, zustand),
        Bewertung("programmwahl", lage.betriebswahl in PROGRAMMWAHL, lage.betriebswahl),
        Bewertung(
            "betriebsart",
            lage.betriebsart not in KREIS_RUHT and lage.betriebsart not in SONDERBETRIEB,
            lage.betriebsart,
        ),
        # `None`: Die Absenkung läuft weiter, obwohl der Stand einer Person fehlt.
        Bewertung("abwesend", lage.abwesend is not False),
        Bewertung("hausmodell", lage.modell_freigegeben),
        Bewertung("sperre", g.pause_sperre != lage.jetzt.date().isoformat()),
        *_absenkgrenze(lage, g, w),
        *([] if lage.brand_seit is None else [Bewertung("brand", not wartet)]),
    ]


def _traegt(
    b: Bewertung, anlaesse: tuple[str, ...], bedingungen: tuple[str, ...], anlass: str | None
) -> bool:
    if b.name == anlass:
        return True
    # Ohne bekannten Anlass, etwa bei einem älteren Gedächtnis, gilt jeder erfüllte als tragend.
    offen = anlass is None or anlass not in anlaesse
    return b.erfuellt and (b.name in bedingungen or (offen and b.name in anlaesse))


def bewerten(
    lage: Lage,
    g: Gedaechtnis,
    w: Werte,
    zustand: Zustand,
    anlass: str | None = None,
    wartet: bool = False,
) -> tuple[Bewertung, ...]:
    """Alle Bewertungen eines Laufs; `entscheidend` markiert, was den Zustand trägt oder verhindert.

    `anlass` ist der Name, den die Regel im Gedächtnis des Kandidaten vermerkt (`regel.anlass`); `wartet`
    sagt, ob ein Eingriff auf das Ende des Brands wartet. „brand“ steht nur bei einem Brand ohne Puffer.
    """
    liste = _messen(lage, g, w, zustand, wartet)
    if (tragend := TRAGEND.get(zustand)) is not None:
        anlaesse, bedingungen = tragend
        return tuple(
            replace(b, entscheidend=_traegt(b, anlaesse, bedingungen, anlass)) for b in liste
        )
    offen = {b.name for b in liste if not b.erfuellt}
    if zustand is Zustand.PAUSIERT:
        offen = set()  # Der Handeingriff entscheidet, keine der Bedingungen.
    elif not w.sonnentag:
        offen -= {"beginn", "sonne"}
    erste = next((name for name in REIHE if name in offen), None)
    return tuple(replace(b, entscheidend=b.name == erste) for b in liste)


def kern(bewertungen: tuple[Bewertung, ...]) -> list[dict[str, Any]]:
    """Nur die entscheidenden Bewertungen, für Kachel und Empfehlung."""
    return [asdict(b) for b in bewertungen if b.entscheidend]
