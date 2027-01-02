"""Entscheidungsregel der Automatik je Heizkreis.

Aus einer Momentaufnahme (`Lage`) und dem Gedächtnis des letzten Laufs wird
eine `Entscheidung` mit Begründung. Reine Funktionen, ohne Home Assistant.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields, replace
from datetime import datetime, timedelta
from enum import StrEnum
import math
from typing import Any

from .eingaben import nach_minuten, raumwert
from .profile import Werte
from .vorhersage import ABSENKUNG as V_ABSENKUNG
from .vorhersage import PAUSE as V_PAUSE
from .vorhersage import PROGRAMM as PROGRAMM_STUFE
from .vorhersage import Vorhersage
from .zahlen import kelvin

AT_FROST = 3.0
RAUM_MIN = 16.0
OHNE_DATEN_MAX = timedelta(hours=2)
# So lange hält ein offener Fensterkontakt die Rückkehr aus nur Warmwasser zurück.
FENSTER_MAX = timedelta(minutes=30)
FENSTER_TEXT = "Fenster offen – Entscheidungen ausgesetzt."
SAISON_RAUM_K = 0.5
ZU_KALT_K = 1.0
SONNE_RAUM_K = 0.3
# Kleinste Absenkung am Sonnentag; in diesen Schritten nimmt die Steuerung den Sollwert an.
ABSENKUNG_SCHRITT = 0.5
STARK_QUOTE = 80.0
ABWESEND_K = 3.0
MAX_MINUTEN = 400
MIN_MINUTEN = 60
VORLAUF_UNTERGANG = timedelta(hours=2)
VERLAENGERN_REST = timedelta(minutes=5)
# So lange nach Beginn der Absenkung muss eine Quelle mit Vorrang Wärme geliefert haben.
VORRANG_PRUEFEN_NACH = timedelta(hours=4)
VORRANG_MIN_MINUTEN = 15.0
# Heizpause: Bis `3/53` Absenkbetrieb gilt `3/2` TA Absenkbetrieb, die Steuerung schaltet den Kreis ab. Bei
# Kälte holt sie ihn nicht verlässlich zurück, deshalb hat die Pause ein eigenes Ende (`_pause_kalt_ab`).
PAUSE = "pause"
PAUSE_ABSTAND = 1.5
# So weit unter der höchsten AT seit ihrem Beginn endet die Pause, spätestens an der Rückkehrgrenze.
PAUSE_ABFALL_K = 2.5
# Ohne `3/53`: Begann die Pause unter dem üblichen Einstieg, endet sie so weit unter dem Raumsoll.
PAUSE_ENDE_K = 1.0
# Am UML kann statt `3/53` Absenkbetrieb ein fester Wert gelten; die Pause bleibt unter beiden.
ABSENK_FEST = 18.0
# So weit über einer TA-Grenze schaltet die Steuerung den Kreis ab.
TA_ABSTAND_K = 1.0
# Bereich und Raster der Raumtemperatur-Vorgabe `3/4`, wie alle Steuerungen ihn melden.
VORGABE_MIN = 6.0
VORGABE_MAX = 30.0
PAUSE_EINSTIEG_K = 1.5
# Bis so weit unter der Rückkehrgrenze trägt eine milde AT die Pause, wenn die Räume deutlich zu warm sind.
PAUSE_MILD_K = 4.0
PAUSE_ERNEUERN_REST = timedelta(minutes=30)
# So viele Vorgaben schreibt eine Pause; eine zu kalte Prognose kostete sonst laufend Schreibgänge.
PAUSE_VORGABEN = 3
PAUSE_NACHRUECKEN_K = 1.0
# Der Vorlauf-Soll steht nach dem Abschalten noch für den Pumpennachlauf.
PAUSE_NACHLAUF = timedelta(minutes=15)
PAUSE_SONNE_PLUS = 20.0
VORRANG_PAUSE_MINUTEN = 60.0
VORRANG_TAGE_MILD = 2
# Ohne Puffer wartet ein Beginn das Ende des Brands ab. Brennt der Kessel schon so lange, ist der Lauf
# nicht mehr kurz; ein Dauerbrand hielte den Eingriff sonst den ganzen Tag auf.
BRAND_HOECHSTENS = timedelta(hours=3)
# Eine so tiefe Absenkung senkt die Anforderung so weit, dass der Kessel ausbrennt wie beim Abschalten.
ABSENKUNG_WIE_AUS_K = 4.5
PROGRAMMWAHL = frozenset({1, 2, 3, 4, 5})
# Betriebswahl Heizkreis `3/50`, in der der Kreis nicht heizt: 0 Standby und 6 WW-Betrieb.
WAHL_OHNE_HEIZEN = frozenset({0, 6})
# Betriebsarten (`2/9`), in denen die Anlage die Betriebswahl selbst umstellt.
WW_LADUNG = frozenset({3, 17, 18})
# `2/9` im Absenkbetrieb des Zeitprogramms; `1/1` zeigt dann den Absenksoll.
ABSENKBETRIEB = 2
# `2/9`, wenn die Steuerung den Heizkreis über einer Heizgrenze oder unter Vorlauf min. abschaltet.
STANDBY_HEIZGRENZE = 8
# `2/9`, in denen der Kreis nicht am Tag heizt: Absenkbetrieb und Standby, den die Steuerung über der
# Heizgrenze am Tag wie in der Nacht zeigt. `1/1` kann dann der Absenksoll sein.
KREIS_RUHT = frozenset({0, ABSENKBETRIEB, STANDBY_HEIZGRENZE, 21})
# Eine Warmwasserladung verdeckt, ob gerade Tag oder Nacht gilt.
OHNE_TAGESSOLL = KREIS_RUHT | WW_LADUNG
# Ohne lesbare Heizgrenze der Steuerung (`3/21`) gilt dieser Wert; außerhalb des Bereichs ebenso.
HEIZGRENZE_RUECKFALL = 17.0
HEIZGRENZE_BEREICH = (0.0, 30.0)
# Betriebsarten (`2/9`), in denen die Steuerung ein eigenes Programm fährt; `3/50` bleibt dabei.
SONDERBETRIEB = {
    5: "Urlaubsprogramm",
    6: "Estrich",
    9: "Handbetrieb",
    10: "Testbetrieb",
    11: "Kaminkehrer",
}
# `2/9` während einer befristeten Vorgabe (`3/4` + `2/10`), gleich wer sie gesetzt hat.
VORGABE = 4
# So lange muss der Heizkreis während der Absenkung aus sein, bis sie endet; ein Abruf genügt nicht.
KREIS_AUS_WARTEN = timedelta(minutes=30)
KREIS_AUS = "Heizkreis während der Absenkung aus"
KREIS_WAR_AUS = "Heizkreis heute während einer Absenkung aus – keine neue Absenkung."
# So weit darf die Restzeit an der Steuerung über der eigenen liegen; die Steuerung zählt in ganzen Minuten.
VORGABE_TOLERANZ_MIN = 5.0

HEIZEN = "heizen"
NUR_WW = "nur_ww"
SONNE = "sonne"
ABWESEND = "abwesend"
# Vorgabe der adaptiven Heizkurve: unterste Stufe, jeder andere Eingriff ersetzt sie.
KURVE = "heizkurve"
# Woher eine Absenkung kommt: Sonnenquote, Vorrangquelle oder Hausmodell.
ANLASS_QUOTE = "quote"
ANLASS_VORRANG = "vorrang"
ANLASS_MODELL = "modell"


class Zustand(StrEnum):
    """Was die Automatik gerade tut; zugleich die Zustände des Sensors."""

    PROGRAMM = "programm"
    SONNENTAG = "sonnentag"
    NUR_WW = "nur_ww"
    HEIZPAUSE = "heizpause"
    ABWESEND = "abwesend"
    HEIZKURVE = "heizkurve"
    PAUSIERT = "pausiert"
    FENSTER = "fenster"
    KEINE_DATEN = "keine_daten"
    SICHERHEIT = "sicherheit"
    AUS = "aus"


@dataclass(frozen=True)
class Lage:
    """Momentaufnahme aller Eingänge."""

    jetzt: datetime
    at: float | None = None
    at_gedaempft: float | None = None
    # AT der vorigen Stunde; zwei Werte unter der Grenze gelten als anhaltend kalt.
    at_vor_einer_stunde: float | None = None
    soll: float | None = None
    # Höchster Raumsoll des Zeitprogramms heute und morgen; `None` ohne lesbares Programm.
    tagessoll: float | None = None
    # Je Raum Ist und eigenes Ziel; ohne Ziel gilt der Sollwert des Heizkreises.
    raeume: tuple[tuple[float, float | None], ...] = ()
    # Ausgeschaltete Räume: nur ihr Ist-Wert, für Sicherheit und Anzeige.
    aus: tuple[float, ...] = ()
    raum_art: str = "mittel"
    # Ob seit zwei Stunden kein Raum Wärme anfordert; `None` ohne Thermostate.
    ruhig: bool | None = None
    sonnenquote: float | None = None
    mittel_heute: float | None = None
    mittel_morgen: float | None = None
    # Tiefster Prognosewert bis zum nächsten Morgen; fällt er unter die Einschaltschwelle, kein nur Warmwasser.
    minimum_bis_morgen: float | None = None
    sonnenuntergang: datetime | None = None
    betriebswahl: int | None = None
    betriebsart: int | None = None
    # Restzeit `2/10` in Minuten, auf `jetzt` fortgeschrieben; `None` ohne lesbaren Wert.
    restzeit: float | None = None
    grenze_steuerung: float | None = None
    daten_ok: bool = True
    # Ob eine Wettervorhersage vorliegt, die jünger als sechs Stunden ist.
    prognose_ok: bool = True
    daten_fehlen_seit: datetime | None = None
    # Seit wann weniger als die Hälfte der eingerichteten Räume einen Wert liefert.
    raeume_fehlen_seit: datetime | None = None
    fenster_offen: bool = False
    # Seit wann ein Fensterkontakt offen meldet; `None` beim erkannten Temperatursturz.
    fenster_seit: datetime | None = None
    fenster_namen: tuple[str, ...] = ()
    # `None`: Die eigene Absenkung läuft, und der Stand einer Person fehlt.
    abwesend: bool | None = False
    pausiert_bis: datetime | None = None
    sonnenaufgang: datetime | None = None
    # Ab hier gilt die Sonne als Anlass; `None` heißt ohne Sperre.
    fruehester_beginn: datetime | None = None
    absenkung_moeglich: bool = True
    # Wärmequellen mit Vorrang vor dem Kessel: welche liefert gerade, wie lange heute schon.
    vorrang_laeuft: bool | None = None
    vorrang_minuten: float | None = None
    vorrang_name: str | None = None
    # AT und Vorlauf-Soll der Steuerung selbst; nach ihnen schaltet sie den Heizkreis.
    at_steuerung: float | None = None
    vl_soll: float | None = None
    # Korrigierte AT der nächsten zwei vollen Stunden laut Prognose; leer ohne Prognose.
    at_prognose: tuple[float, ...] = ()
    # Korrigierte AT je voller Stunde, ab der laufenden und so weit eine Vorgabe höchstens reicht.
    at_stunden: tuple[tuple[datetime, float], ...] = ()
    # Behaglichkeit Korrekturwert (`3/58`); ob er auch zu einer Vorgabe zählt, ist nicht belegt.
    behaglichkeit: float = 0.0
    # TA Absenkbetrieb der Steuerung (`3/2`).
    grenze_absenk: float | None = None
    # Raumsoll Absenkbetrieb (`3/53`); `None` an einer Steuerung ohne ihn.
    absenkbetrieb: float | None = None
    # Heizkreis der Infinity und Infinity Plus: Dort gilt `3/53` allein, sonst höchstens `ABSENK_FEST`.
    infinity: bool = False
    # Räume außerhalb des Ofenbereichs, solange dessen Wärme zählt; leer, wenn der Bereich unbekannt ist.
    raeume_ohne_ofen: tuple[tuple[float, float | None], ...] | None = None
    # An wie vielen der letzten drei Tage die Vorrangquelle nennenswert geliefert hat.
    vorrang_tage: int | None = None
    # Im Beobachten schreibt die Automatik nichts; der Vorlauf-Soll sagt dann nichts über die Pause.
    beobachten: bool = False
    # Die Werte der Steuerung sind alt: Laufendes geht weiter und endet, Neues beginnt nicht.
    stumm: bool = False
    # Das Ende der laufenden Heizpause steht an und wird noch über mehrere Takte gezählt.
    pausenende_zaehlt: bool = False
    # Nur mit freigegebenem Hausmodell gesetzt; dann wählt die Vorausschau die Stufe.
    vorhersage: Vorhersage | None = None
    # Mit freigegebenem Hausmodell beginnt die bisherige Regel nichts, auch wenn eine Vorhersage fehlt.
    modell_freigegeben: bool = False
    # Ob das Hausmodell einen Sonnengewinn kennt; ohne ihn sagt es nichts über einen Sonnentag.
    sonne_gelernt: bool = True
    # Seit wann der Kessel ohne Puffer brennt; mit Puffer, ohne Brand oder ungelesen `None`.
    brand_seit: datetime | None = None
    # Raumfühler mit `3/7` Kompensation über 0 oder ungelesen: Sie verstärkt jede Absenkung am Vorlauf.
    raumeinfluss: bool = False
    # Seit wann der Vorlauf-Soll außerhalb einer Warmwasserladung 0 ist.
    kreis_aus_seit: datetime | None = None

    @property
    def modell_steuert(self) -> bool:
        """Ob das Hausmodell statt der bisherigen Regel Stufen beginnt."""
        return self.modell_freigegeben or self.vorhersage is not None

    @property
    def raum(self) -> float | None:
        """Raumwert für Sicherheit und Anzeige: Mittel oder kältester Raum."""
        return raumwert([*(ist for ist, _ in self.raeume), *self.aus], self.raum_art)


@dataclass(frozen=True)
class Gedaechtnis:
    """Was vom letzten Lauf bleibt; liegt im Store."""

    saison: str = HEIZEN
    saison_seit: datetime | None = None
    saison_soll: float | None = None
    saison_grund: str | None = None
    stark_bis: datetime | None = None
    absenkung_art: str | None = None
    absenkung_von: datetime | None = None
    absenkung_bis: datetime | None = None
    absenkung_ziel: datetime | None = None
    absenkung_basis: float | None = None
    absenkung_soll: float | None = None
    # Behaglichkeit Korrekturwert beim Schreiben; `1/1` kann um ihn neben `absenkung_soll` liegen.
    absenkung_korrektur: float = 0.0
    # Woher die laufende Absenkung kommt: quote, vorrang oder modell.
    absenkung_anlass: str | None = None
    # Ob eine Heizpause nachts begonnen haben kann; `absenkung_basis` ist dann womöglich der Absenksoll.
    absenkung_nachts: bool = False
    # Höchste AT der Steuerung seit Beginn der Heizpause; ein älterer Stand kennt sie nicht.
    pause_at_max: float | None = None
    # Vorgaben, die diese Heizpause schon geschrieben hat.
    pause_vorgaben: int = 0
    verlaengert: bool = False
    # Tag, an dem keine neue Heizpause beginnt: Eine endete an ihm, oder sie begann an ihm und lief ab.
    pause_sperre: str | None = None
    # Tag, an dem der Heizkreis während einer Absenkung aus war; am selben Tag beginnt keine neue.
    sonne_sperre: str | None = None


@dataclass(frozen=True)
class Aktion:
    """Ein Eingriff: nur_ww, zurueck, absenken, pause, kurve oder absenkung_ende."""

    art: str
    soll: float | None = None
    minuten: int | None = None
    sicherheit: bool = False
    # Eine laufende Pause neu schreiben; zählt nicht gegen das Budget.
    erneuern: bool = False


@dataclass(frozen=True)
class Entscheidung:
    """Ergebnis eines Laufs."""

    zustand: Zustand
    aktionen: tuple[Aktion, ...]
    begruendung: str
    gedaechtnis: Gedaechtnis
    # Der Eingriff, der erst nach dem laufenden Brand beginnt; Rückkehr und Verlängern stehen daneben.
    wartet: Zustand | None = None
    # Folgt auf eine Heizpause direkt ein Eingriff: ihr Ende allein, falls er nicht geschrieben werden darf.
    ende: Entscheidung | None = None


def dauer(von: datetime, bis: datetime) -> timedelta:
    """Echte Zeit von `von` bis `bis`; der Timer `2/10` der Steuerung zählt ebenso."""
    return timedelta(seconds=bis.timestamp() - von.timestamp())


def haelt(bis: datetime | None, jetzt: datetime) -> bool:
    """Ob eine Frist gesetzt und noch nicht abgelaufen ist."""
    return bis is not None and dauer(jetzt, bis) > timedelta()


def hoechstens[Zeit: datetime | None](zeit: Zeit, grenze: datetime) -> Zeit | datetime:
    """`zeit`, aber nicht nach `grenze`; eine spätere stammt von einer vorgehenden Uhr."""
    return grenze if haelt(zeit, grenze) else zeit


def _ganze_minuten(von: datetime, bis: datetime) -> int:
    return int(dauer(von, bis).total_seconds() // 60)


def _zahl(wert: float | None) -> str:
    return "–" if wert is None else f"{wert:.1f}".replace(".", ",")


def _uhr(zeit: datetime) -> str:
    return zeit.strftime("%H:%M")


_KURZ_MIT_SOLL = {
    Zustand.SONNENTAG: "Sonnentag",
    Zustand.ABWESEND: "Abwesend",
    Zustand.HEIZPAUSE: "Heizpause",
    Zustand.HEIZKURVE: "Heizkurve",
}
_KURZ = {
    Zustand.NUR_WW: "Nur Warmwasser",
    Zustand.PAUSIERT: "Pausiert",
    Zustand.FENSTER: "Fenster offen",
    Zustand.KEINE_DATEN: "Keine Daten",
    Zustand.SICHERHEIT: "Sicherheit",
}


def kurz(zustand: Zustand, g: Gedaechtnis, pausiert_bis: datetime | None = None) -> str | None:
    """Der Zustand in wenigen Worten, für eine Badge; im Programm nichts."""
    if name := _KURZ_MIT_SOLL.get(zustand):
        return name if g.absenkung_soll is None else f"{name} · {_zahl(g.absenkung_soll)}\u202f°C"
    if zustand is Zustand.PAUSIERT and pausiert_bis is not None:
        return f"Pausiert bis {_uhr(pausiert_bis)}"
    return _KURZ.get(zustand)


def ohne_absenkung(g: Gedaechtnis) -> Gedaechtnis:
    """Das Gedächtnis ohne laufende Absenkung."""
    return replace(
        g,
        absenkung_art=None,
        absenkung_von=None,
        absenkung_bis=None,
        absenkung_ziel=None,
        absenkung_basis=None,
        absenkung_soll=None,
        absenkung_korrektur=0.0,
        absenkung_anlass=None,
        absenkung_nachts=False,
        pause_at_max=None,
        pause_vorgaben=0,
        verlaengert=False,
    )


def _nur_sperren(g: Gedaechtnis) -> Gedaechtnis:
    """Ein neues Gedächtnis, das nur die Sperren des Tages behält."""
    return Gedaechtnis(pause_sperre=g.pause_sperre, sonne_sperre=g.sonne_sperre)


def nach_teilerfolg(g: Gedaechtnis, erledigt: tuple[Aktion, ...], jetzt: datetime) -> Gedaechtnis:
    """Das Gedächtnis, wenn nur die ersten Aktionen einer Entscheidung angenommen wurden."""
    for aktion in erledigt:
        if aktion.art == "absenkung_ende":
            g = ohne_absenkung(g)
        elif aktion.art == "zurueck":
            g = replace(
                g,
                saison=HEIZEN,
                saison_seit=jetzt,
                saison_soll=None,
                saison_grund=None,
                stark_bis=None,
            )
    return g


def absenkung_laeuft(g: Gedaechtnis, jetzt: datetime) -> bool:
    """Ob eine eigene Absenkung an der Steuerung noch aktiv sein muss."""
    return (
        g.absenkung_art is not None
        and g.absenkung_bis is not None
        and dauer(jetzt, g.absenkung_bis) > timedelta(0)
    )


def absenkung_schaltet_ab(lage: Lage, g: Gedaechtnis) -> bool:
    """Ob der Kreis während der eigenen Vorgabe aus ist, obwohl die Heizgrenze ihn heizen ließe.

    Gewollte Abschaltungen und warme Räume zählen nicht; ohne einen der Werte gilt nein.
    """
    seit, von = lage.kreis_aus_seit, g.absenkung_von
    if None in (seit, von, lage.at_steuerung, lage.grenze_steuerung):
        return False
    return (
        g.absenkung_art in (SONNE, KURVE)
        and absenkung_laeuft(g, lage.jetzt)
        and lage.betriebswahl in PROGRAMMWAHL
        and lage.betriebsart in (VORGABE, ABSENKBETRIEB, STANDBY_HEIZGRENZE)
        and bool(lage.restzeit)
        and min(dauer(seit, lage.jetzt), dauer(von, lage.jetzt)) >= KREIS_AUS_WARTEN
        and lage.at_steuerung < lage.grenze_steuerung - 1.0
        and not _warm_ohne_heizkreis(lage, g)
    )


def _warm_ohne_heizkreis(lage: Lage, g: Gedaechtnis) -> bool:
    """Ob Ofen oder Sonne reichen: Räume über dem Ziel, und kein Thermostat fordert Wärme an."""
    if not lage.ruhig or g.absenkung_basis is None:
        return False
    return _abweichung_sonnentag(lage, g.absenkung_basis) > 0


def _eigene_vorgabe(lage: Lage, g: Gedaechtnis) -> bool:
    """Ob die Vorgabe an der Steuerung zur eigenen Absenkung im Gedächtnis passt."""
    if g.absenkung_art is None or g.absenkung_bis is None:
        return False
    if lage.restzeit is None:
        return True
    rest = max(dauer(lage.jetzt, g.absenkung_bis).total_seconds() / 60, 0.0)
    return lage.restzeit <= rest + VORGABE_TOLERANZ_MIN


def fremde_vorgabe(lage: Lage, g: Gedaechtnis) -> bool:
    """Ob an der Steuerung eine befristete Vorgabe läuft, die nicht von der Automatik stammt.

    Ohne lesbare Restzeit zählt die Betriebsart; was nicht zum Gedächtnis passt, gilt als fremd.
    """
    laeuft = lage.restzeit > 0 if lage.restzeit is not None else lage.betriebsart == VORGABE
    return laeuft and not _eigene_vorgabe(lage, g)


ZUSTAND_JE_ART = {
    SONNE: Zustand.SONNENTAG,
    ABWESEND: Zustand.ABWESEND,
    PAUSE: Zustand.HEIZPAUSE,
    KURVE: Zustand.HEIZKURVE,
}


def zustand_aus(g: Gedaechtnis, jetzt: datetime) -> Zustand:
    """Was an der Steuerung gerade gilt, nur aus dem Gedächtnis."""
    if g.saison == NUR_WW:
        return Zustand.NUR_WW
    if absenkung_laeuft(g, jetzt):
        return ZUSTAND_JE_ART.get(g.absenkung_art, Zustand.PROGRAMM)
    return Zustand.PROGRAMM


def _gemerkter_soll(g: Gedaechtnis) -> float | None:
    """Der Raumsoll vor dem eigenen Eingriff; währenddessen zeigt `1/1` den gesetzten Wert."""
    if g.saison == NUR_WW and g.saison_soll is not None:
        return g.saison_soll
    if g.absenkung_art is not None and g.absenkung_basis is not None:
        return g.absenkung_basis
    return None


# Die Absenkung merkt sich, woher sie kommt; als Name der Bewertung, die sie trägt.
_ANLASS_BEWERTUNG = {ANLASS_QUOTE: "sonne", ANLASS_VORRANG: "vorrang", ANLASS_MODELL: "hausmodell"}


def anlass(g: Gedaechtnis) -> str | None:
    """Welche Bewertung den Eingriff im Gedächtnis trägt; ohne Eingriff oder Vermerk `None`."""
    if g.saison == NUR_WW:
        if g.stark_bis is not None:
            return "sonne"
        return {"gedaempft": "at_gedaempft", "prognose": "tagesmittel"}.get(g.saison_grund or "")
    if g.absenkung_art == ABWESEND:
        return "abwesend"
    if g.absenkung_art is None or g.absenkung_anlass is None:
        return None
    return _ANLASS_BEWERTUNG.get(g.absenkung_anlass, g.absenkung_anlass)


def soll_bezug(lage: Lage, g: Gedaechtnis) -> float | None:
    """Raumsoll des Programms; während eigener Eingriffe der gemerkte."""
    gemerkt = _gemerkter_soll(g)
    return lage.soll if gemerkt is None else gemerkt


def raeume_zum_ziel(lage: Lage | None, g: Gedaechtnis) -> tuple[float | None, float | None]:
    """Bezug und Abstand der Räume zu ihrem Ziel, für Anzeige und Sensor.

    Ohne Programm in der Betriebswahl meldet `1/1` nur den Frostschutz; dann gilt kein Bezug.
    """
    bezug = _gemerkter_soll(g)
    if bezug is None and lage is not None and lage.betriebswahl in PROGRAMMWAHL:
        bezug = lage.soll
    if lage is None or not lage.raeume:
        return bezug, None
    eigene = all(ziel is not None for _, ziel in lage.raeume)
    if bezug is None and not eigene:
        return None, None
    return bezug, abweichung(lage, bezug if bezug is not None else 0.0)


def _raeumen(lage: Lage, g: Gedaechtnis, w: Werte) -> Gedaechtnis:
    if g.absenkung_art is None or g.absenkung_bis is None or absenkung_laeuft(g, lage.jetzt):
        return g
    verlaengerbar = (
        g.absenkung_art == SONNE
        and not g.verlaengert
        and g.absenkung_ziel is not None
        and dauer(lage.jetzt, g.absenkung_ziel) >= timedelta(minutes=MIN_MINUTEN)
    )
    weiter_weg = g.absenkung_art == ABWESEND and lage.abwesend
    if verlaengerbar or weiter_weg:
        return g
    neu = ohne_absenkung(g)
    if g.absenkung_art != PAUSE:
        return neu
    # Läuft die Vorgabe ab, bevor ihr Ende fertig gezählt ist, gilt der Tag wie nach diesem Ende.
    if lage.pausenende_zaehlt or _pause_zu_kalt(lage, g, w) or _pause_ausgereizt(lage, g):
        tag = g.absenkung_bis
    elif _ablauf_sperrt(lage, g):
        # Über Mitternacht abgelaufen, lässt sie dem neuen Tag seine eigene Pause.
        tag = g.absenkung_von or g.absenkung_bis
    else:
        return neu
    return replace(neu, pause_sperre=tag.date().isoformat())


def _ablauf_sperrt(lage: Lage, g: Gedaechtnis) -> bool:
    """Ob eine abgelaufene Pause den Tag sperrt; eine neue am selben Tag zählte ihre Vorgaben von vorn."""
    if lage.absenkbetrieb is None or g.absenkung_anlass == ANLASS_MODELL:
        return False
    # Nach dem Start fehlen womöglich noch alle Räume; dann ist offen, ob einer am Absenksoll maß.
    return not (_pause_laeuft_aus(lage, g) or (g.absenkung_nachts and not lage.raeume))


def _at_max_merken(lage: Lage, g: Gedaechtnis) -> Gedaechtnis:
    """Die höchste AT der laufenden Heizpause fortschreiben; ohne Startwert bleibt sie leer."""
    if g.absenkung_art != PAUSE or g.pause_at_max is None or lage.at_steuerung is None:
        return g
    if lage.at_steuerung <= g.pause_at_max:
        return g
    return replace(g, pause_at_max=lage.at_steuerung)


def abweichung(lage: Lage, soll: float) -> float:
    """Raum minus Ziel, zusammengefasst wie eingestellt; ohne eigenes Ziel gilt `soll`."""
    werte = [ist - (soll if ziel is None else ziel) for ist, ziel in lage.raeume]
    return raumwert(werte, lage.raum_art) or 0.0


def _abweichung_sonnentag(lage: Lage, soll: float) -> float:
    """Raum minus Ziel ohne den Ofenraum: Er ist warm und verdeckt sonst kalte Räume."""
    if lage.raeume_ohne_ofen is None:
        return abweichung(lage, soll)
    if lage.raeume_ohne_ofen:
        return abweichung(replace(lage, raeume=lage.raeume_ohne_ofen), soll)
    return abweichung(replace(lage, raum_art="minimum"), soll)


def _modell_schweigt_zu(lage: Lage, g: Gedaechtnis) -> bool:
    """Ob die bisherige Regel trotz Hausmodell beginnt: Es kennt weder Ofenwärme noch ungelernte Sonne."""
    if g.pause_sperre == lage.jetzt.date().isoformat():
        return False
    return bool(lage.vorrang_laeuft) or not lage.sonne_gelernt


def _ohne_eigenes_ziel(lage: Lage) -> bool:
    """Ob ein Raum am Raumsoll der Steuerung gemessen wird."""
    return any(ziel is None for _, ziel in lage.raeume)


def grenze(lage: Lage, w: Werte) -> float:
    """Die Heizgrenze der Steuerung, verschoben um die Ausrichtung."""
    steuerung = lage.grenze_steuerung
    gueltig = steuerung is not None and HEIZGRENZE_BEREICH[0] <= steuerung <= HEIZGRENZE_BEREICH[1]
    return (steuerung if gueltig else HEIZGRENZE_RUECKFALL) + w.grenze_versatz


def tagesmittel_mild(lage: Lage, w: Werte) -> tuple[float | None, float]:
    """Das kleinere Tagesmittel aus heute und morgen und die Grenze, ab der es als mild gilt."""
    heute, morgen = lage.mittel_heute, lage.mittel_morgen
    tiefer = min(heute, morgen) if heute is not None and morgen is not None else None
    # Liefert die Vorrangquelle an mehreren Tagen, reicht ein Tagesmittel knapp unter der Grenze.
    vorrang = (lage.vorrang_tage or 0) >= VORRANG_TAGE_MILD
    return tiefer, grenze(lage, w) - (1.0 if vorrang else 0.0)


def sonne_im_fenster(lage: Lage) -> bool:
    """Ob die Sonne als Anlass gilt: ab dem frühesten Beginn bis Untergang − 2 h."""
    if lage.sonnenuntergang is None or lage.jetzt >= lage.sonnenuntergang - VORLAUF_UNTERGANG:
        return False
    return lage.fruehester_beginn is None or lage.jetzt >= lage.fruehester_beginn


def sonne_absenkung(lage: Lage, w: Werte) -> float:
    """Absenkung am Sonnentag: voll ab `sonne_voll_at`, darunter kleiner bis zur Frostgrenze."""
    at = lage.at_gedaempft if lage.at_gedaempft is not None else lage.at
    spanne = w.sonne_voll_at - w.sonne_frost_at
    if at is None or spanne <= 0 or at >= w.sonne_voll_at:
        return w.absenkung_k
    anteil = max(0.0, (at - w.sonne_frost_at) / spanne)
    stufen = math.floor(w.absenkung_k * anteil / ABSENKUNG_SCHRITT + 0.5)
    return min(w.absenkung_k, max(ABSENKUNG_SCHRITT, stufen * ABSENKUNG_SCHRITT))


def _kaelte_text(lage: Lage, k: float, tiefe: float, w: Werte) -> str:
    """Zusatz zur Begründung, wenn die Kälte die Absenkung verkleinert; `tiefe` ist die geschriebene."""
    if k >= w.absenkung_k:
        return ""
    at = lage.at_gedaempft if lage.at_gedaempft is not None else lage.at
    return f" Gedämpfte AT {_zahl(at)}\u202f°C – Absenkung nur {_zahl(tiefe)} K."


def vorgabe_im_bereich(wert: float) -> float:
    """Ein Raumsoll für `3/4` im Bereich der Steuerung, ohne Raster."""
    return min(VORGABE_MAX, max(VORGABE_MIN, wert))


def vorgabe_begrenzen(wert: float) -> float:
    """Ein Raumsoll für `3/4`: abgerundet auf 0,5 K, im Bereich der Steuerung."""
    # Erst auf Millionstel runden, sonst fällt 20,6 − 0,1 = 20,4999… eine Stufe zu tief.
    return vorgabe_im_bereich(math.floor(round(wert * 2, 6)) / 2)


def _aufschlag(lage: Lage) -> float:
    """Um so viel kann ein positiver Behaglichkeit Korrekturwert den geschriebenen Raumsoll anheben."""
    return max(lage.behaglichkeit, 0.0)


def pause_soll(lage: Lage, w: Werte) -> float | None:
    """Raumsoll der Heizpause: unter der AT der Steuerung und höchstens `3/53` Absenkbetrieb."""
    if lage.at_steuerung is None:
        return None
    werte = [grenze(lage, w) - w.hysterese + 1.0, lage.at_steuerung - PAUSE_ABSTAND]
    if lage.absenkbetrieb is not None:
        werte.append(lage.absenkbetrieb)
        if not lage.infinity:
            werte.append(ABSENK_FEST)
        return vorgabe_begrenzen(min(werte) - _aufschlag(lage))
    return vorgabe_begrenzen(min(werte))


def absenkgrenze(lage: Lage) -> float | None:
    """AT, über der die Steuerung bei einer Heizpause abschaltet; `None`, wenn sie es bei keiner tut."""
    if lage.absenkbetrieb is None:
        return -math.inf
    # Tiefer als `VORGABE_MIN` nimmt `3/4` nichts an; der Raumsoll läge über `3/53` Absenkbetrieb.
    if lage.absenkbetrieb - _aufschlag(lage) < VORGABE_MIN:
        return None
    return -math.inf if lage.grenze_absenk is None else lage.grenze_absenk + TA_ABSTAND_K


def pause_schaltet_ab(lage: Lage) -> bool:
    """Ob die Steuerung den Kreis bei einer Heizpause abschaltet; ohne ihre Werte gilt es als erfüllt."""
    if (ab := absenkgrenze(lage)) is None:
        return False
    return lage.at_steuerung is None or lage.at_steuerung > ab


def _bereit(g: Gedaechtnis, jetzt: datetime, w: Werte) -> bool:
    return g.saison_seit is None or dauer(g.saison_seit, jetzt) >= timedelta(hours=w.mindestdauer_h)


def _zurueck(lage: Lage, g: Gedaechtnis, grund: str) -> Entscheidung:
    return Entscheidung(
        Zustand.PROGRAMM,
        (Aktion("zurueck"),),
        grund,
        replace(_nur_sperren(g), saison_seit=lage.jetzt),
    )


def _waerme_moeglich(lage: Lage, w: Werte) -> bool:
    """Ob der Heizkreis nach der Außentemperatur gebraucht werden kann; ohne Messwert ja."""
    ab = grenze(lage, w) + w.hysterese
    return any(at is None or at <= ab for at in (lage.at, lage.at_gedaempft))


def _sicherheit(lage: Lage, g: Gedaechtnis, soll: float | None, w: Werte) -> Entscheidung | None:
    # Frost zählt nur bei abgeschaltetem Heizkreis; kalte klare Tage bringen die meiste Sonne.
    # Der kältere Fühler gilt: Ein eigener Außenfühler kann stehen geblieben sein.
    at = min((x for x in (lage.at, lage.at_steuerung) if x is not None), default=None)
    # Fehlen nur einzelne Räume, eilt die Rückkehr nicht, solange es über der Heizgrenze warm ist.
    raeume_fehlen = lage.raeume_fehlen_seit if _waerme_moeglich(lage, w) else None
    fehlen = [x for x in (lage.daten_fehlen_seit, raeume_fehlen) if x is not None]
    if g.saison == NUR_WW and at is not None and at < AT_FROST:
        anlass = f"Außen {_zahl(at)}\u202f°C"
    elif lage.raum is not None and lage.raum < RAUM_MIN:
        anlass = f"Raum {_zahl(lage.raum)}\u202f°C"
    elif g.saison == NUR_WW and fehlen and dauer(min(fehlen), lage.jetzt) >= OHNE_DATEN_MAX:
        anlass = "Seit zwei Stunden ohne Messwerte"
    else:
        return None
    aktionen: list[Aktion] = []
    if g.saison == NUR_WW:
        aktionen.append(Aktion("zurueck", sicherheit=True))
    if absenkung_laeuft(g, lage.jetzt) and not fremde_vorgabe(lage, g):
        aktionen.append(Aktion("absenkung_ende", sicherheit=True))
    folge = "zurück ins Programm." if aktionen else "die Automatik greift nicht ein."
    seit = lage.jetzt if g.saison == NUR_WW else g.saison_seit
    sperre = lage.jetzt.date().isoformat() if g.absenkung_art == PAUSE else g.pause_sperre
    return Entscheidung(
        Zustand.SICHERHEIT,
        tuple(aktionen),
        f"{anlass} – {folge}",
        replace(_nur_sperren(g), saison_seit=seit, pause_sperre=sperre),
    )


def _pause(lage: Lage, g: Gedaechtnis, soll: float | None, w: Werte) -> Entscheidung | None:
    if lage.pausiert_bis is None or lage.jetzt >= lage.pausiert_bis:
        return None
    return Entscheidung(
        Zustand.PAUSIERT, (), f"Handeingriff – pausiert bis {_uhr(lage.pausiert_bis)}.", g
    )


def _sonderbetrieb(lage: Lage, g: Gedaechtnis, soll: float | None, w: Werte) -> Entscheidung | None:
    if (name := SONDERBETRIEB.get(lage.betriebsart)) is None:
        return None
    return Entscheidung(Zustand.PAUSIERT, (), f"{name} an der Steuerung – keine Eingriffe.", g)


def _fremde_vorgabe(
    lage: Lage, g: Gedaechtnis, soll: float | None, w: Werte
) -> Entscheidung | None:
    """Eine fremde Vorgabe läuft ab, ohne dass die Automatik sie ändert; nur Warmwasser endet in `_saison`."""
    if g.saison == NUR_WW or not fremde_vorgabe(lage, g):
        return None
    if lage.restzeit and lage.soll is not None:
        bis = _uhr(nach_minuten(lage.jetzt, lage.restzeit))
        text = f"Vorgabe {_zahl(lage.soll)}\u202f°C an der Steuerung bis {bis} – keine Eingriffe."
    else:
        text = "Vorgabe an der Steuerung – keine Eingriffe."
    return Entscheidung(Zustand.PAUSIERT, (), text, g)


def _fenster_text(lage: Lage) -> str:
    """Welche Kontakte seit wann offen melden; ein nur am Temperatursturz erkanntes Fenster hat keinen Namen."""
    if not lage.fenster_namen or lage.fenster_seit is None:
        return FENSTER_TEXT
    beginn = lage.fenster_seit.astimezone(lage.jetzt.tzinfo)
    seit = _uhr(beginn) if beginn.date() == lage.jetzt.date() else f"{beginn:%d.%m. %H:%M}"
    ende = "es geschlossen ist" if len(lage.fenster_namen) == 1 else "alle geschlossen sind"
    namen = ", ".join(lage.fenster_namen)
    return f"Fenster offen: {namen}, seit {seit}. Die Automatik entscheidet weiter, sobald {ende}."


def _fenster(lage: Lage, g: Gedaechtnis, soll: float | None, w: Werte) -> Entscheidung | None:
    if not lage.fenster_offen:
        return None
    # Nur Warmwasser läuft an der Steuerung nie ab; ein hängender Kontakt darf die Rückkehr nicht sperren.
    ruht = Entscheidung(Zustand.FENSTER, (), _fenster_text(lage), g)
    lange = lage.fenster_seit and dauer(lage.fenster_seit, lage.jetzt) >= FENSTER_MAX
    raeume_da = lage.raum is not None and lage.raeume_fehlen_seit is None
    if lange and g.saison == NUR_WW and soll is not None and raeume_da:
        return _rueckkehr_ohne_prognose(lage, g, soll, w) or ruht
    return ruht


def _kreis_aus(lage: Lage, g: Gedaechtnis, soll: float | None, w: Werte) -> Entscheidung | None:
    """Bleibt der Heizkreis während der Absenkung aus, endet sie; heute beginnt keine neue."""
    if g.absenkung_art != SONNE or not absenkung_schaltet_ab(lage, g):
        return None
    heute = lage.jetzt.date().isoformat()
    neu = replace(ohne_absenkung(g), sonne_sperre=heute)
    if g.absenkung_anlass == ANLASS_MODELL:
        neu = replace(neu, pause_sperre=heute)
    text = f"{KREIS_AUS} – Absenkung beendet."
    return Entscheidung(Zustand.PROGRAMM, (Aktion("absenkung_ende"),), text, neu)


def _rueckkehr_ohne_prognose(
    lage: Lage, g: Gedaechtnis, soll: float, w: Werte
) -> Entscheidung | None:
    """Das Ende eines laufenden Eingriffs braucht nur Messwerte; es wartet nicht auf die Vorhersage."""
    if g.saison == NUR_WW:
        entscheidung = _saison_nur_ww(lage, g, soll, w)
        return entscheidung if entscheidung.aktionen else None
    if not absenkung_laeuft(g, lage.jetzt):
        return None
    if g.absenkung_art == PAUSE:
        grund = _pause_ende(lage, g, soll, w)
        return None if grund is None else _pause_beendet(lage, g, grund)
    if g.absenkung_art == SONNE and (abstand := abweichung(lage, soll)) < -w.rueckkehr_k:
        text = f"Räume {kelvin(abstand)} unter Ziel – Absenkung beendet."
        return Entscheidung(Zustand.PROGRAMM, (Aktion("absenkung_ende"),), text, ohne_absenkung(g))
    if g.absenkung_art == ABWESEND and lage.abwesend is False:
        return _abwesenheit(lage, g, soll, w)
    return None


def _daten(lage: Lage, g: Gedaechtnis, soll: float | None, w: Werte) -> Entscheidung | None:
    fehlen = lage.raeume_fehlen_seit or (lage.jetzt if lage.raum is None else None)
    if lage.daten_ok and fehlen is None and soll is not None:
        return None
    # Ohne Raumwerte merkt die Automatik nicht, wenn die Räume auskühlen; nach der Wartezeit endet eine Absenkung.
    if (
        fehlen is not None
        and absenkung_laeuft(g, lage.jetzt)
        and dauer(fehlen, lage.jetzt) >= timedelta(minutes=w.raum_fehlt_min)
    ):
        return Entscheidung(
            Zustand.KEINE_DATEN,
            (Aktion("absenkung_ende", sicherheit=True),),
            "Raumwerte fehlen – Absenkung beendet.",
            ohne_absenkung(g),
        )
    rueckkehr = None if fehlen or soll is None else _rueckkehr_ohne_prognose(lage, g, soll, w)
    if rueckkehr is not None:
        return rueckkehr
    teile = [
        name
        for name, fehlt in (
            ("Raumtemperatur", fehlen is not None),
            ("Außentemperatur", lage.at is None),
            ("Wettervorhersage", not lage.prognose_ok),
            ("Raumsollwert", soll is None),
        )
        if fehlt
    ]
    return Entscheidung(Zustand.KEINE_DATEN, (), _was_fehlt(teile), g)


def _was_fehlt(teile: list[str]) -> str:
    """„X fehlt“, „X und Y fehlen“, „X, Y und Z fehlen“; ohne Angabe der allgemeine Satz."""
    if not teile:
        return "Messwerte oder Prognose fehlen – keine neue Entscheidung."
    if len(teile) == 1:
        return f"{teile[0]} fehlt – keine neue Entscheidung."
    return f"{', '.join(teile[:-1])} und {teile[-1]} fehlen – keine neue Entscheidung."


def _saison_nur_ww(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung:
    if g.stark_bis is not None:
        if (
            lage.jetzt >= g.stark_bis
            or abweichung(lage, soll) < -SAISON_RAUM_K
            or lage.ruhig is False
        ):
            return _zurueck(lage, g, "Sonnentag vorbei – zurück ins Programm.")
        return Entscheidung(
            Zustand.NUR_WW, (), f"Sehr sonnig – nur Warmwasser bis {_uhr(g.stark_bis)}.", g
        )
    abstand = abweichung(lage, soll)
    if abstand < -ZU_KALT_K:
        return _zurueck(lage, g, f"Räume {kelvin(abstand)} – zurück ins Programm.")
    unten = grenze(lage, w) - w.hysterese
    # Unter ihrer Einschaltschwelle heizt die Steuerung; fordern die Thermostate Wärme an, gilt das sofort.
    if lage.at is not None and lage.at < unten and lage.ruhig is False and abstand < 0:
        return _zurueck(
            lage,
            g,
            f"Außen {_zahl(lage.at)}\u202f°C unter {_zahl(unten)}\u202f°C, Thermostate fordern Wärme "
            "an – zurück ins Programm.",
        )
    kalt = [x for x in (lage.at, lage.at_vor_einer_stunde) if x is not None]
    if len(kalt) == 2 and max(kalt) < unten:
        return _zurueck(
            lage, g, f"Außen seit einer Stunde unter {_zahl(unten)}\u202f°C – zurück ins Programm."
        )
    kuehl = lage.at_gedaempft is not None and lage.at_gedaempft < unten
    if kuehl and _bereit(g, lage.jetzt, w) and abstand < -SAISON_RAUM_K:
        return _zurueck(
            lage,
            g,
            f"Gedämpfte AT {_zahl(lage.at_gedaempft)}\u202f°C unter "
            f"{_zahl(unten)}\u202f°C – zurück ins Programm.",
        )
    mittel = [x for x in (lage.mittel_heute, lage.mittel_morgen) if x is not None]
    if g.saison_grund == "prognose" and mittel:
        text = f"Übergangszeit – nur Warmwasser nach Prognose, Tagesmittel ab {_zahl(min(mittel))}\u202f°C."
    else:
        text = f"Übergangszeit – nur Warmwasser, gedämpfte AT {_zahl(lage.at_gedaempft)}\u202f°C."
    return Entscheidung(Zustand.NUR_WW, (), text, g)


def _gleitend(lage: Lage, e: Entscheidung, soll: float, w: Werte) -> Entscheidung:
    """Der Ausstieg aus nur Warmwasser geht in die Heizpause, wenn sie heute noch passt."""
    if [a.art for a in e.aktionen] != ["zurueck"] or any(a.sicherheit for a in e.aktionen):
        return e
    if lage.stumm or lage.modell_steuert or fremde_vorgabe(lage, e.gedaechtnis):
        return e
    # Nach dem Zurückschalten steht die Betriebswahl wieder auf dem Programm.
    nachher = replace(lage, betriebswahl=min(PROGRAMMWAHL))
    if not _pause_erlaubt(nachher, e.gedaechtnis, soll, w):
        return e
    if (anlass := _pause_anlass(lage, soll, w)) is None or (ziel := pause_soll(lage, w)) is None:
        return e
    text = f"{e.begruendung} Danach Heizpause,"
    pause = _pause_schreiben(lage, e.gedaechtnis, soll, ziel, w, text, anlass=anlass[0])
    return replace(pause, aktionen=(*e.aktionen, *pause.aktionen))


def _ziel_am_tag(lage: Lage, g: Gedaechtnis, soll: float) -> float | None:
    """Der Raumsoll, an dem nur Warmwasser die Räume auch am Tag misst; `None`, solange er fehlt."""
    if lage.raeume and not _ohne_eigenes_ziel(lage):
        return soll
    # `1/1` zeigt hier den Absenksoll; als Ziel gemerkt, bliebe der Kreis auch am Tag aus.
    if lage.betriebsart == ABSENKBETRIEB:
        return None
    eigener = _gemerkter_soll(g) is not None
    if not (g.absenkung_nachts if eigener else lage.betriebsart in OHNE_TAGESSOLL):
        return soll
    if lage.absenkbetrieb is None:
        return lage.tagessoll
    # Bis `3/53` Absenkbetrieb gilt ein Raumsoll als Absenkung, an der Steuerung wie im Zeitprogramm.
    ziel = soll if lage.tagessoll is None else lage.tagessoll
    return ziel if ziel > lage.absenkbetrieb + _aufschlag(lage) else None


def _saison(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung | None:
    if g.saison == NUR_WW:
        return _gleitend(lage, _saison_nur_ww(lage, g, soll, w), soll, w)
    if lage.betriebswahl not in PROGRAMMWAHL or not _bereit(g, lage.jetzt, w):
        return None
    if (ziel := _ziel_am_tag(lage, g, soll)) is None or abweichung(lage, ziel) < -SAISON_RAUM_K:
        return None
    schwelle = grenze(lage, w)
    # Wo die Steuerung jetzt oder in der Nacht wieder heizen will, hielte nur Warmwasser nicht bis morgen.
    unten = schwelle - w.hysterese
    if any(wert is not None and wert < unten for wert in (lage.at, lage.minimum_bis_morgen)):
        return None
    # Sonst holte der Frostschutz den Heizkreis im nächsten Lauf zurück.
    if lage.at_steuerung is not None and lage.at_steuerung < AT_FROST:
        return None
    warm = lage.at_gedaempft is not None and lage.at_gedaempft > schwelle + w.hysterese
    tiefer, mild_ab = tagesmittel_mild(lage, w)
    mild = tiefer is not None and tiefer >= mild_ab
    # Fordert ein Thermostat noch Wärme an, braucht der Heizkreis sie auch.
    if not (warm or mild) or lage.ruhig is False:
        return None
    if warm:
        grund = (
            f"Gedämpfte AT {_zahl(lage.at_gedaempft)}\u202f°C über "
            f"{_zahl(schwelle + w.hysterese)}\u202f°C – nur Warmwasser."
        )
    else:
        grund = f"Prognose heute und morgen im Mittel ab {_zahl(mild_ab)}\u202f°C – nur Warmwasser."
    neu = replace(
        _nur_sperren(g),
        saison=NUR_WW,
        saison_seit=lage.jetzt,
        saison_soll=ziel,
        saison_grund="gedaempft" if warm else "prognose",
    )
    # Das neue Gedächtnis kennt die Absenkung nicht mehr; an der Steuerung liefe sie weiter.
    ende = (Aktion("absenkung_ende"),) if absenkung_laeuft(g, lage.jetzt) else ()
    return Entscheidung(Zustand.NUR_WW, (*ende, Aktion("nur_ww")), grund, neu)


def _abwesenheit(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung | None:
    laeuft = g.absenkung_art == ABWESEND and absenkung_laeuft(g, lage.jetzt)
    if not lage.abwesend:
        if not laeuft:
            return None
        if lage.abwesend is None:
            # Weder beenden noch verlängern; die Vorgabe läuft an der Steuerung von selbst ab.
            text = f"Anwesenheit unbekannt – abgesenkt bis {_uhr(g.absenkung_bis)}."
            return Entscheidung(Zustand.ABWESEND, (), text, g)
        return Entscheidung(
            Zustand.PROGRAMM,
            (Aktion("absenkung_ende"),),
            "Wieder jemand zu Hause – Absenkung beendet.",
            ohne_absenkung(g),
        )
    if lage.betriebswahl not in PROGRAMMWAHL or not lage.absenkung_moeglich:
        return None
    # Der Absenksoll als Bezug hielte die Absenkung auch am Tag zu tief; sie beginnt, sobald der Kreis heizt.
    if g.absenkung_art != ABWESEND and lage.betriebsart in OHNE_TAGESSOLL:
        return None
    if laeuft and dauer(lage.jetzt, g.absenkung_bis) > VERLAENGERN_REST:
        return Entscheidung(
            Zustand.ABWESEND, (), f"Niemand zu Hause – abgesenkt bis {_uhr(g.absenkung_bis)}.", g
        )
    ziel = vorgabe_begrenzen(soll - ABWESEND_K)
    bis = nach_minuten(lage.jetzt, MAX_MINUTEN)
    neu = replace(
        ohne_absenkung(g),
        absenkung_art=ABWESEND,
        absenkung_von=lage.jetzt,
        absenkung_bis=bis,
        absenkung_basis=soll,
        absenkung_soll=ziel,
    )
    return Entscheidung(
        Zustand.ABWESEND,
        (Aktion("absenken", soll=ziel, minuten=MAX_MINUTEN),),
        f"Niemand zu Hause – {_zahl(ziel)}\u202f°C bis {_uhr(bis)}.",
        neu,
    )


def _wahl_aus(lage: Lage) -> bool:
    """Eine Betriebswahl ohne Heizen; während der Warmwasserladung stellt die Steuerung `3/50` selbst um."""
    return lage.betriebswahl in WAHL_OHNE_HEIZEN and lage.betriebsart not in WW_LADUNG


def heizkreis_aus(lage: Lage | None) -> bool:
    """Ob die Steuerung den Kreis abgeschaltet hat: Betriebswahl ohne Heizen oder kein Vorlauf-Soll."""
    if lage is None:
        return False
    return _wahl_aus(lage) or (lage.vl_soll is not None and lage.vl_soll <= 0)


def raum_zu_kalt(lage: Lage | None) -> float | None:
    """Der Raumwert, wenn er ungewollt unter `RAUM_MIN` liegt.

    Ausgeschaltete Räume, offene Fenster und ein erreichtes niedriges Ziel zählen nicht.
    """
    if lage is None or lage.fenster_offen:
        return None
    raum = raumwert([ist for ist, _ in lage.raeume], lage.raum_art)
    if raum is None or raum >= RAUM_MIN:
        return None
    ziele = [(ist, lage.soll if ziel is None else ziel) for ist, ziel in lage.raeume]
    unter_ziel = any(ist < RAUM_MIN and (ziel is None or ist < ziel) for ist, ziel in ziele)
    return raum if unter_ziel or _wahl_aus(lage) else None


def raum_ohne_urteil(lage: Lage | None) -> bool:
    """Ob offen ist, wie warm die Räume sind: kein Raumwert oder ein offenes Fenster."""
    if lage is None or lage.fenster_offen:
        return True
    return raumwert([ist for ist, _ in lage.raeume], lage.raum_art) is None


def ohne_eingriff(lage: Lage, g: Gedaechtnis) -> Entscheidung:
    """Das Programm läuft; die Begründung nennt, ob der Heizkreis überhaupt heizt."""
    # Aus heißt: Betriebswahl ohne Heizen oder ohne Vorlauf-Soll über der Heizgrenze.
    if heizkreis_aus(lage):
        at = lage.at_steuerung if lage.at_steuerung is not None else lage.at
        text = f"Kein Eingriff – der Heizkreis ist an der Steuerung aus, AT {_zahl(at)}\u202f°C."
    else:
        text = (
            f"Heizt nach Programm – gedämpfte AT {_zahl(lage.at_gedaempft)}\u202f°C, "
            f"Raum {_zahl(lage.raum)}\u202f°C."
        )
    if lage.ruhig is False:
        text += " Die Räume fordern Wärme an."
    return Entscheidung(Zustand.PROGRAMM, (), text, g)


def _sonnentag_laeuft(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung:
    if not w.sonnentag:
        return Entscheidung(
            Zustand.PROGRAMM,
            (Aktion("absenkung_ende"),),
            "Sonnentag ausgeschaltet – Absenkung beendet.",
            ohne_absenkung(g),
        )
    if (abstand := _abweichung_sonnentag(lage, soll)) < -w.rueckkehr_k:
        return Entscheidung(
            Zustand.PROGRAMM,
            (Aktion("absenkung_ende"),),
            f"Räume {kelvin(abstand)} unter Ziel – Absenkung beendet.",
            ohne_absenkung(g),
        )
    if (
        lage.vorrang_minuten is not None
        and lage.vorrang_minuten < VORRANG_MIN_MINUTEN
        and g.absenkung_anlass == ANLASS_VORRANG
        and g.absenkung_von is not None
        and dauer(g.absenkung_von, lage.jetzt) >= VORRANG_PRUEFEN_NACH
    ):
        return Entscheidung(
            Zustand.PROGRAMM,
            (Aktion("absenkung_ende"),),
            f"Keine Fremdwärme seit {_uhr(g.absenkung_von)} – Absenkung beendet.",
            ohne_absenkung(g),
        )
    k = sonne_absenkung(lage, w)
    ziel_soll = vorgabe_begrenzen(soll - k)
    abgelaufen = g.absenkung_bis is not None and not absenkung_laeuft(g, lage.jetzt)
    if abgelaufen and g.absenkung_ziel:
        minuten = min(MAX_MINUTEN, _ganze_minuten(lage.jetzt, g.absenkung_ziel))
        bis = nach_minuten(lage.jetzt, minuten)
        return Entscheidung(
            Zustand.SONNENTAG,
            (Aktion("absenken", soll=ziel_soll, minuten=minuten),),
            f"Sonnentag verlängert – {_zahl(ziel_soll)}\u202f°C bis {_uhr(bis)}."
            + _kaelte_text(lage, k, soll - ziel_soll, w),
            replace(g, absenkung_bis=bis, absenkung_soll=ziel_soll, verlaengert=True),
        )
    ende = g.absenkung_ziel or g.absenkung_bis
    # Die Steuerung hält den geschriebenen Wert, auch wenn sich die Einstellung seither geändert hat.
    aktiv = ziel_soll if g.absenkung_soll is None else g.absenkung_soll
    return Entscheidung(
        Zustand.SONNENTAG, (), f"Sonnentag – {_zahl(aktiv)}\u202f°C bis {_uhr(ende)}.", g
    )


def _sonne_reicht_nicht(lage: Lage, g: Gedaechtnis, quote: float, w: Werte) -> Entscheidung | None:
    """Zu wenig Sonne, oder Frost ohne Hausmodell: kein Sonnentag."""
    if quote < w.sonnenquote:
        text = f"Sonnenquote {math.floor(quote)} % unter {w.sonnenquote:.0f} % – keine Absenkung."
    # Bei Frost deckt die Sonne den Verlust selten; ohne Hausmodell fehlt der Beleg, dass sie wärmt.
    elif lage.at_gedaempft is not None and lage.at_gedaempft < w.sonne_frost_at:
        text = (
            f"Gedämpfte AT {_zahl(lage.at_gedaempft)}\u202f°C unter {_zahl(w.sonne_frost_at)}\u202f°C "
            "– ohne Hausmodell keine Absenkung."
        )
    else:
        return None
    return Entscheidung(Zustand.PROGRAMM, (), text, g)


def _sonnentag(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung:
    if g.absenkung_art == SONNE:
        return _sonnentag_laeuft(lage, g, soll, w)
    moeglich = (
        w.sonnentag
        and (not lage.modell_steuert or _modell_schweigt_zu(lage, g))
        and (bool(lage.vorrang_laeuft) or sonne_im_fenster(lage))
        and lage.betriebswahl in PROGRAMMWAHL
        and lage.absenkung_moeglich
        and lage.betriebsart not in (OHNE_TAGESSOLL if lage.abwesend else KREIS_RUHT)
        and (lage.sonnenquote is not None or bool(lage.vorrang_laeuft))
        and lage.sonnenuntergang is not None
    )
    if not moeglich:
        return ohne_eingriff(lage, g)
    quote = lage.sonnenquote or 0.0
    # Liefert eine Quelle mit Vorrang, soll ihre Wärme den Heizkreis decken, nicht der Kessel.
    if lage.vorrang_laeuft:
        quote = max(quote, w.sonnenquote)
    if (gegen := _sonne_reicht_nicht(lage, g, quote, w)) is not None:
        return gegen
    if (abstand := _abweichung_sonnentag(lage, soll)) < -SONNE_RAUM_K:
        return Entscheidung(
            Zustand.PROGRAMM, (), f"Räume {kelvin(abstand)} unter Ziel – keine Absenkung.", g
        )
    ziel = lage.sonnenuntergang - VORLAUF_UNTERGANG
    rest = _ganze_minuten(lage.jetzt, ziel)
    if rest < MIN_MINUTEN:
        text = "Zu spät am Tag für eine Absenkung."
        if lage.vorrang_laeuft:
            text = (
                f"{lage.vorrang_name or 'Fremdwärmequelle'} liefert – "
                "eine Absenkung beginnt nur bis drei Stunden vor Sonnenuntergang."
            )
        return Entscheidung(Zustand.PROGRAMM, (), text, g)
    mild = lage.at is not None and lage.at >= grenze(lage, w) - w.hysterese
    if (
        w.stark
        and not lage.modell_steuert
        and abstand >= w.stark_k
        and quote >= STARK_QUOTE
        and lage.ruhig is not False
        and mild
    ):
        neu = replace(
            ohne_absenkung(g), saison=NUR_WW, saison_soll=soll, stark_bis=lage.sonnenuntergang
        )
        # Wie beim Wechsel der Saison: Eine laufende Vorgabe endet, sonst gälte sie danach als fremde.
        ende = (Aktion("absenkung_ende"),) if absenkung_laeuft(g, lage.jetzt) else ()
        return Entscheidung(
            Zustand.NUR_WW,
            (*ende, Aktion("nur_ww")),
            f"Sonnenquote {quote:.0f} %, Raum über Soll – nur Warmwasser bis "
            f"{_uhr(lage.sonnenuntergang)}.",
            neu,
        )
    if g.sonne_sperre == lage.jetzt.date().isoformat():
        return Entscheidung(Zustand.PROGRAMM, (), KREIS_WAR_AUS, g)
    minuten = min(MAX_MINUTEN, rest)
    k = sonne_absenkung(lage, w)
    ziel_soll = vorgabe_begrenzen(soll - k)
    neu = replace(
        g,
        absenkung_art=SONNE,
        absenkung_von=lage.jetzt,
        absenkung_bis=nach_minuten(lage.jetzt, minuten),
        absenkung_ziel=ziel,
        absenkung_basis=soll,
        absenkung_soll=ziel_soll,
        absenkung_anlass=ANLASS_VORRANG if lage.vorrang_laeuft else ANLASS_QUOTE,
        verlaengert=False,
    )
    return Entscheidung(
        Zustand.SONNENTAG,
        (Aktion("absenken", soll=ziel_soll, minuten=minuten),),
        f"{f'{lage.vorrang_name or "Fremdwärmequelle"} liefert' if lage.vorrang_laeuft else f'Sonnenquote {quote:.0f} %'} – "
        f"{_zahl(ziel_soll)}\u202f°C bis {_uhr(ziel)}."
        + _kaelte_text(lage, k, soll - ziel_soll, w),
        neu,
    )


def bald_aus(lage: Lage, w: Werte) -> str | None:
    """Die Steuerung schaltet laut Prognose in den nächsten zwei Stunden selbst ab."""
    # Nachts ist der Kreis bei milder AT ohnehin aus; die Pause hielte ihn nur am Morgen aus.
    if len(lage.at_prognose) < 2 or lage.betriebsart in OHNE_TAGESSOLL:
        return None
    schwelle = grenze(lage, w) + w.hysterese
    if min(lage.at_prognose) < schwelle:
        return None
    return f"AT laut Prognose über {_zahl(schwelle)}\u202f°C"


def _pause_anlass(lage: Lage, soll: float, w: Werte) -> tuple[str, str] | None:
    """Was eine Heizpause trägt: Name der Bewertung und Text der Begründung."""
    schwelle = grenze(lage, w)
    if (bald := bald_aus(lage, w)) is not None:
        return "at_prognose", bald
    if lage.at_steuerung is None:
        return None
    if lage.at_steuerung < schwelle - w.hysterese + PAUSE_EINSTIEG_K:
        return _pause_anlass_mild(lage, soll, w)
    if lage.at_gedaempft is not None and lage.at_gedaempft > schwelle + w.hysterese:
        oben = _zahl(schwelle + w.hysterese)
        return (
            "at_gedaempft",
            f"Gedämpfte AT {_zahl(lage.at_gedaempft)}\u202f°C über {oben}\u202f°C",
        )
    if lage.mittel_heute is not None and lage.mittel_heute >= schwelle:
        return "tagesmittel", f"Tagesmittel heute {_zahl(lage.mittel_heute)}\u202f°C"
    sonne_scheint = sonne_im_fenster(lage)
    if (
        sonne_scheint
        and lage.sonnenquote is not None
        and lage.sonnenquote >= w.sonnenquote + PAUSE_SONNE_PLUS
    ):
        return "sonne", f"Sonnenquote {lage.sonnenquote:.0f} %"
    if lage.vorrang_laeuft and (lage.vorrang_minuten or 0.0) >= VORRANG_PAUSE_MINUTEN:
        return "vorrang", f"{lage.vorrang_name or 'Fremdwärmequelle'} liefert"
    return _pause_anlass_mild(lage, soll, w)


def _pause_anlass_mild(lage: Lage, soll: float, w: Werte) -> tuple[str, str] | None:
    """Milde AT ohne Sonne: Nur Räume deutlich über Ziel, deren Thermostate nichts wollen, tragen die Pause."""
    if lage.ruhig is not True or (ueber := abweichung(lage, soll)) < w.stark_k:
        return None
    return "raeume", f"Räume {kelvin(ueber)} über Ziel"


def _pause_erlaubt(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> bool:
    unten = grenze(lage, w) - w.hysterese
    return (
        g.saison == HEIZEN
        and g.pause_sperre != lage.jetzt.date().isoformat()
        and lage.absenkung_moeglich
        and lage.betriebswahl in PROGRAMMWAHL
        and lage.at_steuerung is not None
        and lage.at_steuerung >= unten - PAUSE_MILD_K
        and pause_schaltet_ab(lage)
        and lage.ruhig is not False
        and abweichung(lage, soll) >= -SAISON_RAUM_K
    )


def pause_haengt_am_abschalten(lage: Lage, g: Gedaechtnis, w: Werte) -> bool:
    """Ob eine Heizpause ohne Hausmodell nur ausbleibt, weil die Steuerung dafür nicht abschaltet."""
    soll = soll_bezug(lage, g)
    if soll is None or lage.modell_steuert or g.absenkung_art == PAUSE or pause_schaltet_ab(lage):
        return False
    abschaltbar = replace(lage, absenkbetrieb=None)
    return _pause_erlaubt(abschaltbar, g, soll, w) and _pause_anlass(lage, soll, w) is not None


def _prognose_ab_jetzt(lage: Lage) -> tuple[tuple[datetime, float], ...]:
    """Die AT der kommenden Stunden, um ihren jetzigen Fehler gegen die AT der Steuerung verschoben."""
    if len(lage.at_stunden) < 2 or lage.at_steuerung is None:
        return ()
    (von, vorher), (bis, nachher) = lage.at_stunden[:2]
    # Bei der Umstellung auf Sommerzeit kann der Wetterdienst denselben Augenblick zweimal liefern.
    if dauer(von, bis) <= timedelta(0):
        return ()
    anteil = dauer(von, lage.jetzt) / dauer(von, bis)
    versatz = lage.at_steuerung - (vorher + (nachher - vorher) * anteil)
    return tuple((zeit, at + versatz) for zeit, at in lage.at_stunden[1:])


def _pause_laeuft_aus(lage: Lage, g: Gedaechtnis) -> bool:
    """Ob die Pause nicht verlängert wird: Ihr Bezug kann der Absenksoll sein, danach gilt wieder das Programm."""
    return g.absenkung_nachts and _ohne_eigenes_ziel(lage)


def _pause_minuten(lage: Lage, g: Gedaechtnis, w: Werte) -> int:
    """Bis zur Prognosestunde unter dem Pausenende; fällt Home Assistant aus, endet die Pause dort."""
    # Ohne Verlängern begänne nach einer zu kalten Prognose stündlich eine neue Pause.
    if lage.absenkbetrieb is None or _pause_laeuft_aus(lage, g):
        return MAX_MINUTEN
    for zeit, at in _prognose_ab_jetzt(lage):
        # Steigt die AT bis dahin noch, rückt das Pausenende mit ihr nach oben.
        if g.pause_at_max is not None:
            g = replace(g, pause_at_max=max(g.pause_at_max, at))
        if at < _pause_kalt_ab(lage, g, w):
            # Mit der Reserve zum Erneuern; stimmt die Prognose, endet die Pause vor dem nächsten Schreiben.
            bis = _ganze_minuten(lage.jetzt, zeit + PAUSE_ERNEUERN_REST)
            return max(MIN_MINUTEN, min(MAX_MINUTEN, bis))
    return MAX_MINUTEN


def _pause_ausgereizt(lage: Lage, g: Gedaechtnis) -> bool:
    """Ob die Pause ihre letzte Vorgabe geschrieben hat; ohne `3/53` kürzt keine Prognose, dort zählt sie nicht."""
    return lage.absenkbetrieb is not None and g.pause_vorgaben >= PAUSE_VORGABEN


def _pause_schreiben(
    lage: Lage,
    g: Gedaechtnis,
    soll: float,
    ziel: float,
    w: Werte,
    text: str,
    *,
    anlass: str,
) -> Entscheidung:
    """Eine Heizpause beginnen; `anlass` ist der Name der Bewertung, die sie trägt."""
    neu = replace(
        ohne_absenkung(g),
        absenkung_art=PAUSE,
        absenkung_von=lage.jetzt,
        absenkung_basis=soll,
        absenkung_anlass=anlass,
        absenkung_nachts=lage.betriebsart in OHNE_TAGESSOLL,
        pause_at_max=lage.at_steuerung,
    )
    return _pause_vorgabe(lage, neu, ziel, w, text, erneuern=False)


def _pause_vorgabe(
    lage: Lage, g: Gedaechtnis, ziel: float, w: Werte, text: str, *, erneuern: bool
) -> Entscheidung:
    neu = replace(g, absenkung_soll=ziel)
    minuten = _pause_minuten(lage, neu, w)
    bis = nach_minuten(lage.jetzt, minuten)
    return Entscheidung(
        Zustand.HEIZPAUSE,
        (Aktion("pause", soll=ziel, minuten=minuten, erneuern=erneuern),),
        f"{text} {_zahl(ziel)}\u202f°C bis {_uhr(bis)}.",
        replace(neu, absenkung_bis=bis, pause_vorgaben=g.pause_vorgaben + 1),
    )


def _pause_kalt_ab(lage: Lage, g: Gedaechtnis, w: Werte) -> float:
    """AT der Steuerung, unter der die Pause endet: die Rückkehrgrenze, nach mildem Beginn weniger."""
    unten = grenze(lage, w) - w.hysterese
    if lage.absenkbetrieb is not None:
        return unten if g.pause_at_max is None else min(unten, g.pause_at_max - PAUSE_ABFALL_K)
    geschrieben = g.absenkung_soll
    # Am unteren Anschlag von `3/4` Temperatur sagt der Raumsoll nichts über die AT beim Beginn.
    if geschrieben is not None and geschrieben <= VORGABE_MIN:
        return unten - PAUSE_MILD_K - PAUSE_ENDE_K
    # Üblich beginnt sie 1,5 K über der Rückkehrgrenze. Ein tieferer Raumsoll zeigt einen Beginn darunter;
    # an der Rückkehrgrenze wäre die Pause dann gleich wieder zu Ende.
    if geschrieben is None or geschrieben >= vorgabe_begrenzen(unten):
        return unten
    return geschrieben - PAUSE_ENDE_K


def _pause_ende(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> str | None:
    if (abstand := abweichung(lage, soll)) < -w.rueckkehr_k:
        return f"Räume {kelvin(abstand)} unter Ziel"
    if lage.ruhig is False:
        return "Thermostate fordern Wärme an"
    nachlauf_vorbei = (
        g.absenkung_von is not None and dauer(g.absenkung_von, lage.jetzt) >= PAUSE_NACHLAUF
    )
    heizt = lage.vl_soll is not None and lage.vl_soll > 0
    if nachlauf_vorbei and heizt and not lage.beobachten:
        return "Die Steuerung heizt wieder"
    return _pause_zu_kalt(lage, g, w)


def _pause_zu_kalt(lage: Lage, g: Gedaechtnis, w: Werte) -> str | None:
    # Das Hausmodell rechnet die fallende AT schon ein; seine Pause endet spätestens am Horizont.
    if g.absenkung_anlass == ANLASS_MODELL or lage.at_steuerung is None:
        return None
    if lage.at_steuerung < (kalt := _pause_kalt_ab(lage, g, w)):
        return f"Außen {_zahl(lage.at_steuerung)}\u202f°C unter {_zahl(kalt)}\u202f°C"
    return None


def _pause_beendet(lage: Lage, g: Gedaechtnis, grund: str) -> Entscheidung:
    neu = replace(ohne_absenkung(g), pause_sperre=lage.jetzt.date().isoformat())
    text = f"{grund} – Heizpause beendet."
    return Entscheidung(Zustand.PROGRAMM, (Aktion("absenkung_ende"),), text, neu)


def _nach_der_pause(
    lage: Lage, g: Gedaechtnis, soll: float, w: Werte, ende: Entscheidung
) -> Entscheidung:
    """Statt ins Programm direkt in Abwesenheit oder Sonnentag, wenn einer jetzt passt."""
    # Der Absenksoll der Nacht ist kein Bezug für den Tag; ohne Bezug geht es erst ins Programm.
    if g.absenkung_nachts or lage.stumm:
        return ende
    neu = ende.gedaechtnis
    # Der Bezug stammt vom Tag; `2/9` zeigt hier nur, dass die Pause den Kreis abgeschaltet hat.
    lage = replace(lage, betriebsart=None)
    folge = _abwesenheit(lage, neu, soll, w) or _sonnentag(lage, neu, soll, w)
    if folge.zustand not in (Zustand.ABWESEND, Zustand.SONNENTAG) or not folge.aktionen:
        return ende
    return replace(folge, begruendung=f"{ende.begruendung} {folge.begruendung}", ende=ende)


def _heizpause_laeuft(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung:
    if (grund := _pause_ende(lage, g, soll, w)) is not None:
        return _nach_der_pause(lage, g, soll, w, _pause_beendet(lage, g, grund))
    ziel = pause_soll(lage, w)
    alt = g.absenkung_soll if g.absenkung_soll is not None else ziel
    knapp = g.absenkung_bis is None or dauer(lage.jetzt, g.absenkung_bis) < PAUSE_ERNEUERN_REST
    erneuern = knapp and not _pause_ausgereizt(lage, g)
    # Ohne `3/53` hängt das Ende am geschriebenen Raumsoll: Er rückt mit der AT nach oben, nie nach unten.
    if lage.absenkbetrieb is None and ziel is not None:
        erneuern = erneuern or ziel >= alt + PAUSE_NACHRUECKEN_K
        ziel = max(ziel, alt)
    if erneuern and ziel is not None and not _pause_laeuft_aus(lage, g):
        return _pause_vorgabe(lage, g, ziel, w, "Heizpause verlängert –", erneuern=True)
    return Entscheidung(
        Zustand.HEIZPAUSE, (), f"Heizpause – {_zahl(alt)}\u202f°C bis {_uhr(g.absenkung_bis)}.", g
    )


def _abwesend_tiefer(lage: Lage, g: Gedaechtnis, soll: float, ziel: float) -> bool:
    # Eine Pause mit höherem Raumsoll ersetzte die tiefere Abwesenheit und heizte mehr.
    laeuft = g.absenkung_art == ABWESEND and g.absenkung_soll is not None
    return (laeuft and ziel >= g.absenkung_soll) or (
        lage.abwesend and ziel >= vorgabe_begrenzen(soll - ABWESEND_K)
    )


def _heizpause(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung | None:
    if g.absenkung_art == PAUSE:
        if g.absenkung_bis is not None:
            return _heizpause_laeuft(lage, g, soll, w)
        # Ohne Ende ist das Gedächtnis beschädigt; die Regel rechnet ohne die Pause weiter.
        g = ohne_absenkung(g)
    if lage.modell_steuert or not _pause_erlaubt(lage, g, soll, w):
        return None
    if (anlass := _pause_anlass(lage, soll, w)) is None:
        return None
    if (ziel := pause_soll(lage, w)) is None or _abwesend_tiefer(lage, g, soll, ziel):
        return None
    name, grund = anlass
    return _pause_schreiben(lage, g, soll, ziel, w, f"{grund}: Heizpause,", anlass=name)


def _text_stufe(v: Vorhersage) -> str:
    if v.stufe == V_PAUSE:
        return f"Räume halten laut Prognose bis {_uhr(v.bis)} über {_zahl(v.tiefst)}\u202f°C – Heizpause."
    return f"Mit Absenkung halten die Räume bis {_uhr(v.bis)} über {_zahl(v.tiefst)}\u202f°C – Absenkung."


def _vorausschau_ende(lage: Lage, g: Gedaechtnis, v: Vorhersage, eigen: bool) -> Entscheidung:
    """Keine Stufe: Eine Stufe des Modells endet, sonst bleibt das Programm."""
    # Wie nach einer beendeten Heizpause: heute beginnt keine neue Stufe, sonst pendelt es.
    neu = replace(ohne_absenkung(g), pause_sperre=lage.jetzt.date().isoformat())
    if v.rueckkehr and eigen:
        text = (
            f"Raum {_zahl(lage.raum)}\u202f°C weicht von der Vorhersage ab – zurück ins Programm."
        )
        return Entscheidung(Zustand.PROGRAMM, (Aktion("absenkung_ende"),), text, neu)
    folge = "zurück ins Programm" if eigen else "kein Eingriff"
    if v.stufe == PROGRAMM_STUFE:
        text = f"Laut Prognose fielen die Räume ohne Programm unter {_zahl(v.ziel_min)}\u202f°C – {folge}."
    else:
        text = f"Bis {_uhr(v.bis)} bleibt weniger als eine Stunde – {folge}."
    if not eigen:
        return Entscheidung(Zustand.PROGRAMM, (), text, g)
    return Entscheidung(Zustand.PROGRAMM, (Aktion("absenkung_ende"),), text, neu)


def _modell_komfort(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> str | None:
    """Ohne Vorhersage prüft die Stufe die Räume wie die bisherige Regel: Pause und Sonnentag."""
    if g.absenkung_art == PAUSE:
        grund = _pause_ende(lage, g, soll, w)
        return None if grund is None else f"{grund} – Heizpause beendet."
    if (abstand := abweichung(lage, soll)) < -w.rueckkehr_k:
        return f"Räume {kelvin(abstand)} unter Ziel – Absenkung beendet."
    return None


def _modell_ohne_vorausschau(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung:
    """Eine Stufe des Modells ohne gültige Vorhersage: nicht verlängern, vor dem Horizont enden."""
    # Die Abwesenheit übernimmt nur, wenn ihr Sollwert nicht über dem der Stufe liegt.
    tiefer = g.absenkung_soll is None or _abwesend_tiefer(lage, g, soll, g.absenkung_soll)
    if lage.abwesend and tiefer and (abwesend := _abwesenheit(lage, g, soll, w)) is not None:
        return abwesend
    gesperrt = replace(ohne_absenkung(g), pause_sperre=lage.jetzt.date().isoformat())
    if not absenkung_laeuft(g, lage.jetzt):
        return ohne_eingriff(lage, gesperrt)
    if (text := _modell_komfort(lage, g, soll, w)) is not None:
        return Entscheidung(Zustand.PROGRAMM, (Aktion("absenkung_ende"),), text, gesperrt)
    ende = g.absenkung_ziel or g.absenkung_bis
    if dauer(lage.jetzt, ende) < timedelta(minutes=MIN_MINUTEN):
        text = f"Bis {_uhr(ende)} bleibt weniger als eine Stunde – zurück ins Programm."
        return Entscheidung(Zustand.PROGRAMM, (Aktion("absenkung_ende"),), text, gesperrt)
    name = "Heizpause" if g.absenkung_art == PAUSE else "Sonnentag"
    text = f"{name} – {_zahl(g.absenkung_soll)}\u202f°C bis {_uhr(g.absenkung_bis)}."
    return Entscheidung(ZUSTAND_JE_ART.get(g.absenkung_art, Zustand.PROGRAMM), (), text, g)


def _absenkung_verboten(
    lage: Lage, g: Gedaechtnis, w: Werte, v: Vorhersage, eigen: bool, ersatz: bool
) -> Entscheidung | None:
    """Wie beim Sonnentag: Absenkung nur eingeschaltet und nur mit dem Raumsoll des Tages als Bezug."""
    heute = lage.jetzt.date().isoformat()
    war_aus = g.sonne_sperre == heute
    # Das Modell nimmt die Absenkung nur, wenn die tiefere Heizpause nicht bis zum Horizont hält.
    haelt_nicht = f"Die Heizpause hält laut Prognose nicht bis {_uhr(v.bis)}"
    if eigen and g.absenkung_art == SONNE:
        if w.sonnentag:
            return None
        text = "Sonnentag ausgeschaltet – Absenkung beendet."
        return Entscheidung(Zustand.PROGRAMM, (Aktion("absenkung_ende"),), text, ohne_absenkung(g))
    if eigen:
        # Hier zeigt `2/9` auch den abgeschalteten Kreis; der Bezug stammt vom Beginn der Pause.
        ohne_bezug = g.absenkung_nachts or lage.betriebsart == ABSENKBETRIEB
        if w.sonnentag and not war_aus and not ohne_bezug:
            return None
        # Wie nach jedem Ende einer Stufe des Modells: heute beginnt keine neue.
        neu = replace(ohne_absenkung(g), pause_sperre=heute)
        text = f"{haelt_nicht} – zurück ins Programm."
        return Entscheidung(Zustand.PROGRAMM, (Aktion("absenkung_ende"),), text, neu)
    if war_aus:
        return Entscheidung(Zustand.PROGRAMM, (), KREIS_WAR_AUS, g)
    if w.sonnentag and lage.betriebsart not in OHNE_TAGESSOLL:
        return None
    if ersatz:
        text = "Die Steuerung schaltet den Heizkreis für eine Heizpause nicht ab – kein Eingriff."
    elif w.sonnentag:
        text = "Der Raumsollwert für den Tag ist noch nicht bekannt – kein Eingriff."
    else:
        text = f"{haelt_nicht} – kein Eingriff."
    return Entscheidung(Zustand.PROGRAMM, (), text, g)


def _vorausschau_stufe(
    lage: Lage, g: Gedaechtnis, soll: float, w: Werte, v: Vorhersage, eigen: bool
) -> Entscheidung | None:
    """Heizpause oder Absenkung bis zum Horizont; eine laufende gleiche Stufe nur kurz vor Ablauf neu."""
    art = PAUSE if v.stufe == V_PAUSE else SONNE
    zustand = Zustand.HEIZPAUSE if art == PAUSE else Zustand.SONNENTAG
    gleich = eigen and g.absenkung_art == art
    knapp = g.absenkung_bis is None or dauer(lage.jetzt, g.absenkung_bis) < PAUSE_ERNEUERN_REST
    if gleich and not knapp:
        return Entscheidung(zustand, (), _text_stufe(v), g)
    ziel = pause_soll(lage, w) if art == PAUSE else vorgabe_begrenzen(soll - w.absenkung_k)
    if ziel is None:
        return _modell_ohne_vorausschau(lage, g, soll, w) if eigen else None
    minuten = max(MIN_MINUTEN, min(MAX_MINUTEN, _ganze_minuten(lage.jetzt, v.bis)))
    aktion = Aktion(
        "pause" if art == PAUSE else "absenken", soll=ziel, minuten=minuten, erneuern=gleich
    )
    neu = replace(
        g if gleich else ohne_absenkung(g),
        absenkung_art=art,
        absenkung_anlass=ANLASS_MODELL,
        absenkung_von=g.absenkung_von if gleich else lage.jetzt,
        absenkung_bis=nach_minuten(lage.jetzt, minuten),
        absenkung_ziel=v.bis,
        absenkung_basis=g.absenkung_basis if gleich else soll,
        absenkung_nachts=g.absenkung_nachts if eigen else lage.betriebsart in OHNE_TAGESSOLL,
        absenkung_soll=ziel,
        verlaengert=False,
    )
    return Entscheidung(zustand, (aktion,), _text_stufe(v), neu)


def _vorausschau(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung | None:
    """Mit freigegebenem Hausmodell: die gewählte Stufe bis zum Horizont."""
    v = lage.vorhersage
    eigen = g.absenkung_anlass == ANLASS_MODELL and g.absenkung_bis is not None
    gesperrt = lage.abwesend or not lage.absenkung_moeglich or lage.betriebswahl not in PROGRAMMWAHL
    if v is None or gesperrt:
        return _modell_ohne_vorausschau(lage, g, soll, w) if eigen else None
    # Eine Absenkung der bisherigen Regel läuft nach ihren eigenen Bedingungen zu Ende; die Heizkurve weicht.
    if g.absenkung_art not in (None, KURVE) and not eigen:
        return None
    if not eigen and v.stufe == PROGRAMM_STUFE and _modell_schweigt_zu(lage, g):
        return None
    zu_nah = dauer(lage.jetzt, v.bis) < timedelta(minutes=MIN_MINUTEN)
    if (v.rueckkehr and eigen) or v.stufe == PROGRAMM_STUFE or zu_nah:
        return _vorausschau_ende(lage, g, v, eigen)
    if not eigen and g.pause_sperre == lage.jetzt.date().isoformat():
        return None
    # Schaltet die Steuerung für die Pause nicht ab, halten die Räume auch mit der milderen Absenkung.
    ersatz = v.stufe == V_PAUSE and g.absenkung_art != PAUSE and not pause_schaltet_ab(lage)
    if ersatz:
        v = replace(v, stufe=V_ABSENKUNG)
    if v.stufe != V_PAUSE and (verboten := _absenkung_verboten(lage, g, w, v, eigen, ersatz)):
        return verboten
    return _vorausschau_stufe(lage, g, soll, w, v, eigen)


_NACH_DEM_BRAND = {
    Zustand.NUR_WW: "Der Kessel brennt ohne Puffer – nur Warmwasser kommt erst nach dem Brennerlauf in Frage.",
    Zustand.HEIZPAUSE: "Der Kessel brennt ohne Puffer – Heizpause kommt erst nach dem Brennerlauf in Frage.",
    Zustand.SONNENTAG: "Der Kessel brennt ohne Puffer – Absenkung kommt erst nach dem Brennerlauf in Frage.",
}


def _kuerzt_brand(lage: Lage, g: Gedaechtnis, e: Entscheidung) -> bool:
    """Ob dieser Beginn dem brennenden Kessel ohne Puffer die Wärmeanforderung nähme."""
    if lage.brand_seit is None or dauer(lage.brand_seit, lage.jetzt) >= BRAND_HOECHSTENS:
        return False
    # Ein Kreis, der schon aus ist, fordert nichts an.
    if g.saison == NUR_WW or g.absenkung_art == PAUSE or heizkreis_aus(lage):
        return False
    for aktion in e.aktionen:
        if aktion.art == "nur_ww" or (aktion.art == "pause" and not aktion.erneuern):
            return True
        if aktion.art == "absenken" and e.zustand is Zustand.SONNENTAG and g.absenkung_art != SONNE:
            tiefe = round(e.gedaechtnis.absenkung_basis - aktion.soll, 2)
            return lage.raumeinfluss or tiefe >= ABSENKUNG_WIE_AUS_K
    return False


def _beginnt(g: Gedaechtnis, e: Entscheidung) -> bool:
    """Ob ein neuer Eingriff begänne; Rückkehr, Verlängern und Erneuern gehören zum laufenden."""
    laufend = ZUSTAND_JE_ART.get(g.absenkung_art)
    return bool(e.aktionen) and e.zustand not in (Zustand.PROGRAMM, laufend)


def _eingriffe(lage: Lage, g: Gedaechtnis, soll: float, w: Werte) -> Entscheidung:
    """Der erste passende Eingriff; wartet einer auf das Ende des Brands, beginnt kein anderer."""
    wartet = None
    for pruefung in (_saison, _vorausschau, _heizpause, _abwesenheit, _sonnentag):
        ergebnis = pruefung(lage, g, soll, w)
        if ergebnis is None or (lage.stumm and _beginnt(g, ergebnis)):
            continue
        if _kuerzt_brand(lage, g, ergebnis):
            wartet = wartet or ergebnis.zustand
        elif wartet is None or not _beginnt(g, ergebnis):
            break
    else:
        ergebnis = ohne_eingriff(lage, g)
    if wartet is None:
        return ergebnis
    text = ergebnis.begruendung if ergebnis.aktionen else _NACH_DEM_BRAND[wartet]
    return replace(ergebnis, begruendung=text, wartet=wartet)


def nur_ww_in_reichweite(lage: Lage, g: Gedaechtnis, werte: Werte) -> bool:
    """Ob nur Warmwasser beginnen könnte, sobald die Thermostate ruhig sind; die Heizkurve weicht dann."""
    soll = soll_bezug(lage, g)
    if soll is None or g.saison == NUR_WW:
        return False
    return _saison(replace(lage, ruhig=True), g, soll, werte) is not None


def entscheiden(lage: Lage, alt: Gedaechtnis, werte: Werte) -> Entscheidung:
    """Nach Vorrang: Sicherheit, Pause, Sonderbetrieb, fremde Vorgabe, Fenster, Daten, dann die Eingriffe."""
    g = _at_max_merken(lage, _raeumen(lage, alt, werte))
    soll = soll_bezug(lage, g)
    for pruefung in (
        _sicherheit,
        _pause,
        _sonderbetrieb,
        _fremde_vorgabe,
        _fenster,
        _kreis_aus,
        _daten,
    ):
        if (ergebnis := pruefung(lage, g, soll, werte)) is not None:
            return ergebnis
    return _eingriffe(lage, g, soll, werte)


_ZEITEN = ("saison_seit", "stark_bis", "absenkung_von", "absenkung_bis", "absenkung_ziel")


def gedaechtnis_als_dict(g: Gedaechtnis) -> dict[str, Any]:
    """Für den Store: Zeiten als ISO-Text."""
    daten = asdict(g)
    for name in _ZEITEN:
        daten[name] = daten[name].isoformat() if daten[name] else None
    return daten


def gedaechtnis_aus_dict(roh: Any) -> Gedaechtnis:
    """Aus dem Store; Unlesbares ergibt ein leeres Gedächtnis."""
    if not isinstance(roh, Mapping):
        return Gedaechtnis()
    bekannt = {feld.name for feld in fields(Gedaechtnis)}
    werte: dict[str, Any] = {}
    for name, wert in roh.items():
        if name not in bekannt:
            continue
        if name in _ZEITEN and wert is not None:
            try:
                wert = datetime.fromisoformat(str(wert))
            except ValueError:
                return Gedaechtnis()
        werte[name] = wert
    # Ein älterer Stand sagt nicht, ob die Pause nachts begann; der Weg über das Programm passt immer.
    if werte.get("absenkung_art") == PAUSE:
        werte.setdefault("absenkung_nachts", True)
        # Er zählt auch die Vorgaben nicht; mindestens eine hat die laufende Pause geschrieben.
        werte.setdefault("pause_vorgaben", 1)
    return Gedaechtnis(**werte)
