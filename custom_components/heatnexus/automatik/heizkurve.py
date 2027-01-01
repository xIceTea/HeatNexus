"""Adaptive Heizkurve: verschiebt den Raumsoll des Heizkreises nach dem Bedarf der Raumthermostate.

Reine Rechnung ohne Home Assistant. Je Takt eine Probe je Raum; die Regel senkt in kleinen Schritten,
solange alle Räume ihr Ziel halten, und hebt, sobald ein Raum voll anfordert und kalt bleibt.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
import math
from typing import Any

MINUS = "−"
SPIELRAUM_K = -2.0
# Mit nur einem Thermostat oder Räumen ohne Thermostat sieht die Regel nicht jeden Raum am Kreis.
SPIELRAUM_KLEIN_K = -1.0
HAETTE_TAGE = 7
# Bis zum ersten Schreiben und eine Woche danach gilt der kleine Spielraum.
ERSTE_WOCHE_TAGE = 7
# Ein Thermostatwert, der so lange nicht erneuert wurde, gilt als nicht erreichbar.
VERALTET = timedelta(minutes=30)
KENNZAHL_TAGE = 30
# So lange merkt sich die Regel, welcher Raum geführt hat; fehlt er, senkt sie nicht.
FUEHRER_MERKEN = timedelta(hours=24)
KALT_OHNE_ANFORDERUNG = timedelta(hours=6)
# Ein Kachelofen wärmt nach dem Abschalten weiter; so lange gilt sein Raum höchstens noch als Ofenraum.
NACHWAERME = timedelta(hours=12)
# Ein voller Tag gilt, wenn der Raum in drei Vierteln der Takte gezählt war.
TAG_ABDECKUNG = 0.75
STOERUNG_ANTEIL = 0.75
# Ein 24-h-Block des Nachspiels zählt, wenn in drei Vierteln seiner Takte die Hälfte der Räume zählte.
VORLAUF_ABDECKUNG = 0.75
TAG = timedelta(days=1)


def haette_von(seit: datetime) -> datetime:
    """Beginn der Woche „hätte“ vor dem Einschalten zu `seit`."""
    return seit - timedelta(days=HAETTE_TAGE)


@dataclass(frozen=True)
class Schwellen:
    """Schwellen der Regel; `takt` rechnet ohne Angabe mit diesen Vorgaben."""

    senken_unter: float = 60.0
    heben_ab: float = 90.0
    unter_ziel_k: float = 0.3
    schritt_k: float = 0.5
    mittel: timedelta = timedelta(hours=2)
    abstand: timedelta = timedelta(hours=2)
    erholung: timedelta = timedelta(hours=2)
    # Nach dem Absenkbetrieb: solange ein Raum noch unter Ziel anfordert, höchstens so lange.
    aufheizen_max: timedelta = timedelta(hours=4)
    senken_je_tag: int = 2
    waechter_k: float = 0.5
    waechter_dauer: timedelta = timedelta(minutes=30)
    # Gedächtnis gegen Pendeln: Nach Heben oder Wächter gilt ein Boden; er sinkt je Tag ohne neuen Anlass um einen Schritt.
    boden_dauer: timedelta = timedelta(hours=48)
    boden_at_k: float = 2.0
    takt: timedelta = timedelta(minutes=5)
    abdeckung: float = 0.75


@dataclass(frozen=True)
class Probe:
    """Ein Raum zu einem Takt; `anforderung` in Prozent, ohne Prozentwert 0 oder 100 nach `hvac_action`.

    `fremdwaerme`: Ein Ofen im Raum liefert gerade; der Raum begründet dann kein Senken.
    `aus`: Das Thermostat ist ausgeschaltet; ein Raum ohne Wert ist dagegen ausgefallen.
    """

    ist: float | None
    ziel: float | None
    anforderung: float | None
    gueltig: bool = True
    fenster: bool = False
    fremdwaerme: bool = False
    aus: bool = False

    @property
    def zaehlt(self) -> bool:
        return (
            self.gueltig
            and not self.fenster
            and None not in (self.ist, self.ziel, self.anforderung)
        )

    @property
    def abweichung(self) -> float | None:
        return None if self.ist is None or self.ziel is None else self.ist - self.ziel


@dataclass(frozen=True)
class Spur:
    """Was die Regel je Raum im Speicher führt; nach einem Neustart beginnt sie leer."""

    # Zeit, Anforderung und Abweichung je Takt; `None`, wenn der Raum nicht zählte; zuletzt ob er aufheizte.
    proben: tuple[tuple[datetime, float | None, float | None, bool], ...] = ()
    ziel: float | None = None
    fenster: bool = False
    erholt_bis: datetime | None = None
    kalt_seit: datetime | None = None
    leer_seit: datetime | None = None
    # Bis dahin wirkt ein Ofen nach; fordert der Raum wieder Wärme an, endet es früher.
    ofen_bis: datetime | None = None


@dataclass(frozen=True)
class Spuren:
    """Alle Räume samt der Zeit, seit der die Mehrheit fehlt."""

    raeume: Mapping[str, Spur] = field(default_factory=dict)
    fehlt_seit: datetime | None = None
    # Letzter Takt im Absenkbetrieb, bis das Aufheizen danach vorbei ist.
    aufheizen_seit: datetime | None = None


@dataclass(frozen=True)
class Tag:
    """Zähler des laufenden Tages für Kennzahlen und den Hinweis „fordert an, wird nicht warm“."""

    datum: str = ""
    takte: int = 0
    summe_k: float = 0.0
    senken: int = 0
    heben: int = 0
    takte_unter: int = 0
    schreibt: bool = False
    # Je Raum: gezählte Takte, Summe Anforderung, Summe Abweichung.
    raeume: tuple[tuple[str, int, float, float], ...] = ()


@dataclass(frozen=True)
class Stand:
    """Was im Store bleibt."""

    verschiebung: float = 0.0
    letzter_schritt: datetime | None = None
    boden: float | None = None
    boden_seit: datetime | None = None
    boden_at: float | None = None
    senk_tag: str = ""
    senk_schritte: int = 0
    gesperrt_tag: str = ""
    fuehrer: tuple[tuple[str, datetime], ...] = ()
    heute: Tag = field(default_factory=Tag)
    tage: tuple[Mapping[str, Any], ...] = ()
    nicht_warm: tuple[str, ...] = ()
    erstes_schreiben: datetime | None = None


@dataclass(frozen=True)
class Umfeld:
    """Was außerhalb der Räume gilt."""

    jetzt: datetime
    grenze_k: float = SPIELRAUM_K
    at_gedaempft: float | None = None
    # Warum die Regel keinen Schritt macht, etwa Absenkbetrieb; die Verschiebung bleibt.
    warten: str | None = None
    absenkbetrieb: bool = False
    # Ein anderer Eingriff ersetzt die Heizkurve; danach beginnt sie bei null.
    zuruecksetzen: str | None = None
    # Der Heizkreis blieb unter der Vorgabe aus; die Stufe darüber gilt dann als Boden.
    kreis_aus: bool = False
    raum_fehlt: timedelta = timedelta(minutes=15)
    schreibt: bool = False
    namen: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Ergebnis:
    """Neuer Stand, Spuren und was die Anzeige braucht."""

    stand: Stand
    spuren: Spuren
    begruendung: str
    schritt: str | None = None
    fuehrend: str | None = None
    fuehrend_anteil: float | None = None
    hinweise: tuple[tuple[str, str], ...] = ()

    @property
    def verschiebung(self) -> float:
        return self.stand.verschiebung

    @property
    def heizt_auf(self) -> bool:
        """Im und kurz nach dem Absenkbetrieb bleibt die Verschiebung gemerkt, aber ungeschrieben."""
        return self.spuren.aufheizen_seit is not None


@dataclass(frozen=True)
class _Bild:
    """Die Räume eines Takts, ausgewertet."""

    gezaehlt: tuple[str, ...]
    erholend: tuple[str, ...]
    mittel: Mapping[str, float | None]
    fuehrend: str | None
    fehlende: tuple[str, ...]
    ausgefallen: frozenset[str]


def kelvin(wert: float) -> str:
    """Eine Verschiebung mit Vorzeichen, einer Stelle und Komma."""
    v = round(wert, 1)
    zeichen = "+" if v > 0 else MINUS if v < 0 else "±"
    return f"{zeichen}{abs(v):.1f} K".replace(".", ",")


def _prozent(wert: float | None) -> str:
    return "–" if wert is None else f"{wert:.0f} %"


def spielraum(
    raeume: int, alle_mit_thermostat: bool, erstes: datetime | None, jetzt: datetime
) -> float:
    """Tiefste Verschiebung: klein mit einem Thermostat, mit Räumen ohne Thermostat und in der ersten Woche."""
    klein = raeume < 2 or not alle_mit_thermostat
    erste_woche = erstes is None or jetzt < erstes + timedelta(days=ERSTE_WOCHE_TAGE)
    return SPIELRAUM_KLEIN_K if klein or erste_woche else SPIELRAUM_K


def schreibt_ab(seit: datetime | None, tage: int = 0) -> datetime | None:
    """Ab wann die Heizkurve schreibt; davor rechnet sie nur. Nachgespielte Tage zählen mit."""
    if seit is None:
        return None
    return seit + timedelta(days=HAETTE_TAGE - max(0, min(tage, HAETTE_TAGE)))


def wirksam(
    verschiebung: float, bezug: float, at_steuerung: float | None, schritt: float = 0.5
) -> float:
    """Die Verschiebung, die geschrieben wird: Der neue Raumsoll bleibt 2 K über der AT der Steuerung.

    Die Steuerung schaltet den Heizkreis ab, sobald ihre AT über Raumsoll + 1 K liegt.
    """
    if at_steuerung is None or verschiebung >= 0:
        return min(verschiebung, 0.0)
    unten = at_steuerung + 2.0 - bezug
    if unten <= verschiebung:
        return verschiebung
    return min(0.0, math.ceil(unten / schritt) * schritt)


# --- Spuren -----------------------------------------------------------------


def _ofen_bis(spur: Spur, probe: Probe, jetzt: datetime) -> datetime | None:
    """Liefert der Ofen, wirkt er bis `NACHWAERME` danach; eine Anforderung des Raums beendet das."""
    if probe.fremdwaerme:
        return jetzt + NACHWAERME
    if spur.ofen_bis is None or jetzt >= spur.ofen_bis or (probe.anforderung or 0.0) > 0:
        return None
    return spur.ofen_bis


def _aufheizen_seit(
    seit: datetime | None, proben: Mapping[str, Probe], u: Umfeld, s: Schwellen
) -> datetime | None:
    """Beginnt mit dem Ende des Absenkbetriebs und dauert, bis die Räume am Ziel sind."""
    if u.absenkbetrieb:
        return u.jetzt
    if seit is None or u.jetzt - seit < s.erholung:
        return seit
    kuehl = any(
        p.zaehlt and (p.anforderung or 0.0) > 0 and (p.abweichung or 0.0) < -s.unter_ziel_k
        for p in proben.values()
    )
    return seit if kuehl and u.jetzt - seit < s.aufheizen_max else None


def _spur_fortschreiben(
    spur: Spur, probe: Probe, jetzt: datetime, s: Schwellen, heizt_auf: bool
) -> Spur:
    """Erholung nach einer Zielerhöhung oder nach „Fenster zu“, dann die Probe anhängen."""
    erholt_bis = spur.erholt_bis
    hoeher = spur.ziel is not None and probe.ziel is not None and probe.ziel > spur.ziel + 0.05
    if hoeher or (spur.fenster and not probe.fenster):
        erholt_bis = jetzt + s.erholung
    erholt = heizt_auf or (erholt_bis is not None and jetzt < erholt_bis)
    zaehlt = probe.zaehlt
    eintrag = (
        jetzt,
        probe.anforderung if zaehlt else None,
        probe.abweichung if zaehlt else None,
        erholt,
    )
    behalten = jetzt - s.mittel - s.takt
    proben = (*(p for p in spur.proben if p[0] > behalten), eintrag)
    abw = probe.abweichung
    kalt = zaehlt and not erholt and abw is not None and abw < -s.waechter_k
    kalt = kalt and (probe.anforderung or 0.0) > 0
    leer = zaehlt and abw is not None and abw < -s.unter_ziel_k and probe.anforderung == 0
    return Spur(
        proben=proben,
        ziel=probe.ziel if probe.ziel is not None else spur.ziel,
        fenster=probe.fenster,
        erholt_bis=erholt_bis,
        kalt_seit=(spur.kalt_seit or jetzt) if kalt else None,
        leer_seit=(spur.leer_seit or jetzt) if leer else None,
        ofen_bis=_ofen_bis(spur, probe, jetzt),
    )


def spuren_fortschreiben(
    spuren: Spuren, proben: Mapping[str, Probe], u: Umfeld, s: Schwellen
) -> Spuren:
    """Jede Spur um die Probe des Takts verlängern; Räume außerhalb der Liste entfallen."""
    seit = _aufheizen_seit(spuren.aufheizen_seit, proben, u, s)
    raeume = {
        kennung: _spur_fortschreiben(
            spuren.raeume.get(kennung, Spur()), probe, u.jetzt, s, seit is not None
        )
        for kennung, probe in proben.items()
    }
    gueltig = sum(1 for p in proben.values() if p.gueltig)
    fehlt = bool(proben) and 2 * gueltig < len(proben)
    return Spuren(raeume, (spuren.fehlt_seit or u.jetzt) if fehlt else None, seit)


def _mittel(spur: Spur, jetzt: datetime, s: Schwellen) -> float | None:
    """Mittlere Anforderung über das Fenster, ohne Takte in der Erholung; zu wenig Takte ergeben nichts."""
    ab = jetzt - s.mittel
    werte = [a for zeit, a, _, erholt in spur.proben if zeit > ab and a is not None and not erholt]
    noetig = s.abdeckung * (s.mittel / s.takt)
    return sum(werte) / len(werte) if werte and len(werte) >= noetig else None


def _am_ziel(spur: Spur, jetzt: datetime, s: Schwellen) -> bool:
    """Ob der Raum im Mittel des Fensters und jetzt höchstens die Schwelle unter Ziel liegt."""
    ab = jetzt - s.mittel
    werte = [d for zeit, _, d, _ in spur.proben if zeit > ab and d is not None]
    return bool(werte) and min(sum(werte) / len(werte), werte[-1]) >= -s.unter_ziel_k


def _bild(spuren: Spuren, proben: Mapping[str, Probe], jetzt: datetime, s: Schwellen) -> _Bild:
    gezaehlt = tuple(k for k, p in proben.items() if p.zaehlt)
    erholend = tuple(
        k for k in gezaehlt if (b := spuren.raeume[k].erholt_bis) is not None and jetzt < b
    )
    mittel = {k: _mittel(spuren.raeume[k], jetzt, s) for k in gezaehlt}
    werte = {k: m for k, m in mittel.items() if m is not None}
    fuehrend = max(werte, key=werte.__getitem__) if werte else None
    return _Bild(
        gezaehlt=gezaehlt,
        erholend=erholend,
        mittel=mittel,
        fuehrend=fuehrend,
        fehlende=tuple(k for k in proben if k not in gezaehlt),
        ausgefallen=frozenset(k for k, p in proben.items() if not (p.zaehlt or p.fenster or p.aus)),
    )


# --- Tag und Kennzahlen -----------------------------------------------------


def _nicht_warm(tag: Tag, s: Schwellen) -> tuple[str, ...]:
    """Räume, die den ganzen Tag im Mittel voll anforderten und ihr Ziel nicht hielten."""
    voll = TAG_ABDECKUNG * timedelta(days=1) / s.takt
    return tuple(
        kennung
        for kennung, takte, anforderung, abweichung in tag.raeume
        if takte >= voll
        and anforderung / takte >= s.heben_ab
        and abweichung / takte <= -s.unter_ziel_k
    )


def _tag_wechseln(stand: Stand, jetzt: datetime, s: Schwellen) -> Stand:
    heute = jetzt.date().isoformat()
    tag = stand.heute
    if tag.datum == heute:
        return stand
    if not tag.datum:
        return replace(stand, heute=Tag(datum=heute))
    zusammen = {
        "datum": tag.datum,
        "mittel_k": round(tag.summe_k / tag.takte, 2) if tag.takte else None,
        "senken": tag.senken,
        "heben": tag.heben,
        "minuten_unter": round(tag.takte_unter * s.takt.total_seconds() / 60),
        "schreibt": tag.schreibt,
    }
    return replace(
        stand,
        heute=Tag(datum=heute),
        tage=(*stand.tage, zusammen)[-KENNZAHL_TAGE:],
        nicht_warm=_nicht_warm(tag, s),
    )


def _zaehlen(
    stand: Stand, proben: Mapping[str, Probe], bild: _Bild, u: Umfeld, s: Schwellen
) -> Stand:
    tag = stand.heute
    alt = {k: (t, a, d) for k, t, a, d in tag.raeume}
    for kennung in bild.gezaehlt:
        p = proben[kennung]
        t, a, d = alt.get(kennung, (0, 0.0, 0.0))
        alt[kennung] = (t + 1, a + (p.anforderung or 0.0), d + (p.abweichung or 0.0))
    unter = any((proben[k].abweichung or 0.0) < -s.unter_ziel_k for k in bild.gezaehlt)
    neu = replace(
        tag,
        takte=tag.takte + 1,
        summe_k=tag.summe_k + stand.verschiebung,
        takte_unter=tag.takte_unter + (1 if unter else 0),
        schreibt=tag.schreibt or u.schreibt,
        raeume=tuple((k, *werte) for k, werte in alt.items()),
    )
    return replace(stand, heute=neu)


def _fuehrer_merken(stand: Stand, bild: _Bild, jetzt: datetime) -> Stand:
    """Ein ausgefallener Raum bleibt gemerkt, bis sein Thermostat wieder einen Wert liefert."""
    behalten = {
        k: t for k, t in stand.fuehrer if jetzt - t < FUEHRER_MERKEN or k in bild.ausgefallen
    }
    if bild.fuehrend is not None:
        behalten[bild.fuehrend] = jetzt
    return replace(stand, fuehrer=tuple(sorted(behalten.items())))


# --- Regel ------------------------------------------------------------------


@dataclass(frozen=True)
class _Takt:
    """Was ein Takt über alle Schritte hinweg braucht."""

    spuren: Spuren
    bild: _Bild
    proben: Mapping[str, Probe]
    u: Umfeld
    s: Schwellen

    def name(self, kennung: str | None) -> str:
        return "–" if kennung is None else self.u.namen.get(kennung, kennung)


_Schritt = tuple[Stand, str, str | None]


def _null(stand: Stand, text: str) -> _Schritt:
    """Zurück auf das Programm; ohne Verschiebung bleibt es ein Halten."""
    schritt = "zurueck" if stand.verschiebung < 0 else None
    return replace(stand, verschiebung=0.0), text, schritt


def _boden_setzen(stand: Stand, wert: float, u: Umfeld) -> Stand:
    """Der Boden steigt auf `wert`; ein höherer bleibt."""
    boden = wert if stand.boden is None else max(stand.boden, wert)
    return replace(stand, boden=min(boden, 0.0), boden_seit=u.jetzt, boden_at=u.at_gedaempft)


def _stufe_heben(stand: Stand, u: Umfeld, s: Schwellen) -> Stand:
    """Eine Stufe weniger Absenkung; die neue Stufe gilt als Boden."""
    neu = min(0.0, stand.verschiebung + s.schritt_k)
    return replace(
        _boden_setzen(stand, neu, u),
        verschiebung=neu,
        letzter_schritt=u.jetzt,
        heute=replace(stand.heute, heben=stand.heute.heben + 1),
    )


def waermer_gestellt(stand: Stand, u: Umfeld) -> Stand:
    """Stellt jemand eine laufende Vorgabe von Hand wärmer, war die Absenkung zu tief."""
    return _stufe_heben(stand, u, Schwellen()) if stand.verschiebung < 0 else stand


def _boden(stand: Stand, u: Umfeld, s: Schwellen) -> Stand:
    """Je volle Dauer ohne neuen Anlass sinkt der Boden um einen Schritt; steigt die AT, entfällt er."""
    ohne = replace(stand, boden=None, boden_seit=None, boden_at=None)
    if stand.boden is None or stand.boden_seit is None or stand.boden <= u.grenze_k:
        return ohne
    at, at_boden = u.at_gedaempft, stand.boden_at
    if at is not None and at_boden is not None and at - at_boden >= s.boden_at_k:
        return ohne
    if u.jetzt - stand.boden_seit >= s.boden_dauer:
        return replace(stand, boden=stand.boden - s.schritt_k, boden_seit=u.jetzt)
    return stand


def _waechter(stand: Stand, t: _Takt) -> _Schritt | None:
    """Ein Raum, der anfordert und seit einer halben Stunde deutlich unter Ziel liegt, beendet sie."""
    if stand.verschiebung >= 0:
        return None
    for kennung, spur in t.spuren.raeume.items():
        if spur.kalt_seit is None or t.u.jetzt - spur.kalt_seit < t.s.waechter_dauer:
            continue
        gesperrt = _boden_setzen(stand, stand.verschiebung + t.s.schritt_k, t.u)
        gesperrt = replace(gesperrt, gesperrt_tag=t.u.jetzt.date().isoformat())
        minuten = f"{t.s.waechter_dauer.total_seconds() / 60:.0f}"
        text = (
            f"{t.name(kennung)} seit {minuten} min mehr als {kelvin(t.s.waechter_k)[1:]} "
            "unter Ziel – Heizkurve bis morgen ohne Absenkung."
        )
        return _null(gesperrt, text)
    return None


def _vorab(stand: Stand, t: _Takt) -> _Schritt | None:
    """Was vor jedem Schritt gilt: anderer Eingriff, Wächter, Sperre, fehlende Räume, Warten."""
    u = t.u
    if u.zuruecksetzen is not None:
        text = f"{u.zuruecksetzen} – Heizkurve beginnt danach neu."
        if u.kreis_aus and stand.verschiebung < 0:
            stand = _boden_setzen(stand, stand.verschiebung + t.s.schritt_k, u)
        return _null(replace(stand, letzter_schritt=None), text)
    if (waechter := _waechter(stand, t)) is not None:
        return waechter
    if stand.gesperrt_tag == u.jetzt.date().isoformat():
        return _null(stand, "Heizkurve bis morgen gesperrt.")
    if t.spuren.fehlt_seit is not None and u.jetzt - t.spuren.fehlt_seit >= u.raum_fehlt:
        return _null(stand, "Raumwerte fehlen – Heizkurve wieder ohne Absenkung.")
    if u.warten is not None:
        return stand, f"{u.warten} – Heizkurve hält {kelvin(stand.verschiebung)}.", None
    if t.spuren.aufheizen_seit is not None:
        text = f"Aufheizen nach dem Absenkbetrieb – Heizkurve hält {kelvin(stand.verschiebung)}."
        return stand, text, None
    return None


def _heben(stand: Stand, t: _Takt) -> _Schritt | None:
    """Ein Raum, der über das Fenster voll anfordert und unter Ziel liegt, hebt um einen Schritt."""
    if stand.verschiebung >= 0:
        return None
    for kennung in t.bild.gezaehlt:
        mittel, abw = t.bild.mittel.get(kennung), t.proben[kennung].abweichung
        if kennung in t.bild.erholend or mittel is None or abw is None:
            continue
        if mittel < t.s.heben_ab or abw > -t.s.unter_ziel_k:
            continue
        stand = _stufe_heben(stand, t.u, t.s)
        text = (
            f"{t.name(kennung)} ist zu kühl ({kelvin(abw)}) und fordert {_prozent(mittel)} "
            f"– Heizkurve jetzt {kelvin(stand.verschiebung)}."
        )
        return stand, text, "heben"
    return None


def _fremdwaerme_sperrt(stand: Stand, t: _Takt) -> str | None:
    """Ein Ofen wärmt seinen Raum, die übrigen Räume am Kreis brauchen deshalb nicht weniger.

    Führte ein Ofenraum in den letzten 24 h oder zählt ohne die Ofenräume nicht die Hälfte, senkt sie nicht.
    """
    fremd = [k for k in t.bild.gezaehlt if t.spuren.raeume[k].ofen_bis is not None]
    if not fremd:
        return None
    gefuehrt = [k for k in fremd if k in {f for f, _ in stand.fuehrer}]
    if not gefuehrt and 2 * (len(t.bild.gezaehlt) - len(fremd)) >= len(t.proben):
        return None
    kennung = (gefuehrt or fremd)[0]
    if t.proben[kennung].fremdwaerme:
        return f"Fremdwärme in {t.name(kennung)}"
    return f"Nachwärme in {t.name(kennung)}"


def _senken_gesperrt(stand: Stand, t: _Takt) -> str | None:
    """Der erste Grund, der ein Senken verhindert; `None`, wenn es erlaubt ist."""
    bild, s, u = t.bild, t.s, t.u
    tiefer = stand.verschiebung - s.schritt_k
    fehlt = sorted({k for k, _ in stand.fuehrer} & set(bild.fehlende))
    if tiefer < u.grenze_k - 1e-6:
        return f"Heizkurve {kelvin(stand.verschiebung)} – mehr Absenkung ist nicht erlaubt."
    if bild.erholend:
        return f"{t.name(bild.erholend[0])} heizt auf"
    if 2 * len(bild.gezaehlt) < len(t.proben):
        return "Zu wenige Räume gezählt"
    if (fremd := _fremdwaerme_sperrt(stand, t)) is not None:
        return fremd
    if fehlt:
        return f"{t.name(fehlt[0])} fehlt"
    if any(m is None for m in bild.mittel.values()):
        return "Noch zu wenige Werte"
    if not all(_am_ziel(t.spuren.raeume[k], u.jetzt, s) for k in bild.gezaehlt):
        return "Nicht alle Räume am Ziel"
    if stand.senk_tag == u.jetzt.date().isoformat() and stand.senk_schritte >= s.senken_je_tag:
        return "Heute schon zweimal gesenkt"
    if stand.boden is not None and tiefer < stand.boden - 1e-6:
        return f"Zuletzt zu kalt, nicht tiefer als {kelvin(stand.boden)}"
    einziger = t.proben[bild.gezaehlt[0]].abweichung if len(t.proben) == 1 else None
    if einziger is not None and einziger > s.unter_ziel_k:
        return "Einziger Raum über Ziel, womöglich durch Sonne oder Ofen"
    return None


def _senken(stand: Stand, t: _Takt) -> _Schritt:
    """Fordert auch der führende Raum wenig an und halten alle ihr Ziel, senkt sie um einen Schritt."""
    fuehrend = t.bild.mittel.get(t.bild.fuehrend) if t.bild.fuehrend else None
    jetzt_k = kelvin(stand.verschiebung)
    if fuehrend is None:
        return stand, f"Noch zu wenige Werte – Heizkurve hält {jetzt_k}.", None
    if fuehrend >= t.s.senken_unter:
        name = t.name(t.bild.fuehrend)
        return stand, f"Heizkurve {jetzt_k} – {name} fordert {_prozent(fuehrend)}.", None
    if (grund := _senken_gesperrt(stand, t)) is not None:
        return stand, grund if grund.endswith(".") else f"{grund} – Heizkurve hält {jetzt_k}.", None
    heute = t.u.jetzt.date().isoformat()
    neu = stand.verschiebung - t.s.schritt_k
    stand = replace(
        stand,
        verschiebung=neu,
        letzter_schritt=t.u.jetzt,
        senk_tag=heute,
        senk_schritte=stand.senk_schritte + 1 if stand.senk_tag == heute else 1,
        heute=replace(stand.heute, senken=stand.heute.senken + 1),
    )
    text = (
        f"Alle Räume am Ziel, {t.name(t.bild.fuehrend)} fordert {_prozent(fuehrend)} "
        f"– Heizkurve {kelvin(neu)}."
    )
    return stand, text, "senken"


def _schritt(stand: Stand, t: _Takt) -> _Schritt:
    if stand.verschiebung < t.u.grenze_k - 1e-6:
        # Mit weniger Thermostaten sinkt der Spielraum; die laufende Verschiebung folgt ihm sofort.
        stand = replace(stand, verschiebung=t.u.grenze_k, letzter_schritt=t.u.jetzt)
        text = f"Heizkurve {kelvin(stand.verschiebung)} – mehr Absenkung ist nicht erlaubt."
        return stand, text, "heben"
    if stand.letzter_schritt is not None and t.u.jetzt - stand.letzter_schritt < t.s.abstand:
        bis = (stand.letzter_schritt + t.s.abstand).strftime("%H:%M")
        return stand, f"Heizkurve {kelvin(stand.verschiebung)} – nächster Schritt ab {bis}.", None
    if (gehoben := _heben(stand, t)) is not None:
        return gehoben
    return _senken(stand, t)


def _hinweise(stand: Stand, t: _Takt) -> tuple[tuple[str, str], ...]:
    """Was die Anzeige je Raum meldet; ein Eingriff folgt daraus nicht."""
    hinweise = [("nicht_warm", k) for k in stand.nicht_warm if k in t.proben]
    hinweise += [
        ("kalt_ohne_anforderung", k)
        for k, spur in t.spuren.raeume.items()
        if spur.leer_seit is not None and t.u.jetzt - spur.leer_seit >= KALT_OHNE_ANFORDERUNG
    ]
    voll = [
        k
        for k in t.bild.gezaehlt
        if (t.proben[k].anforderung or 0.0) >= t.s.heben_ab
        and (seit := t.spuren.raeume[k].kalt_seit) is not None
        and t.u.jetzt - seit >= t.s.waechter_dauer
    ]
    if len(t.bild.gezaehlt) >= 2 and len(voll) >= STOERUNG_ANTEIL * len(t.bild.gezaehlt):
        hinweise.append(("stoerung", ""))
    return tuple(hinweise)


def takt(
    stand: Stand,
    spuren: Spuren,
    proben: Mapping[str, Probe],
    u: Umfeld,
    s: Schwellen | None = None,
) -> Ergebnis:
    """Ein Takt: Spuren fortschreiben, Kennzahlen zählen, dann halten, senken oder heben."""
    s = s or Schwellen()
    # Mit fester Verschiebung ergeben Differenzen echte Zeit, auch über die Zeitumstellung.
    u = replace(u, jetzt=u.jetzt.astimezone(timezone(u.jetzt.utcoffset() or timedelta())))
    stand = _tag_wechseln(stand, u.jetzt, s)
    spuren = spuren_fortschreiben(spuren, proben, u, s)
    bild = _bild(spuren, proben, u.jetzt, s)
    stand = _zaehlen(stand, proben, bild, u, s)
    stand = _boden(_fuehrer_merken(stand, bild, u.jetzt), u, s)
    t = _Takt(spuren, bild, proben, u, s)
    stand, text, schritt = _vorab(stand, t) or _schritt(stand, t)
    return Ergebnis(
        stand=stand,
        spuren=spuren,
        begruendung=text,
        schritt=schritt,
        fuehrend=bild.fuehrend,
        fuehrend_anteil=bild.mittel.get(bild.fuehrend) if bild.fuehrend else None,
        hinweise=_hinweise(stand, t),
    )


# --- Nachspiel --------------------------------------------------------------


def _haelfte_zaehlt(proben: Mapping[str, Probe]) -> bool:
    """Wie beim Senken: Mindestens die Hälfte der Räume zählt."""
    return bool(proben) and 2 * sum(1 for p in proben.values() if p.zaehlt) >= len(proben)


def nachspielen(
    seit: datetime,
    proben_je_takt: Sequence[Mapping[str, Probe]],
    umfeld_je_takt: Sequence[Umfeld],
    stand: Stand | None = None,
    s: Schwellen | None = None,
) -> tuple[Stand, tuple[tuple[datetime, str, float], ...], int]:
    """Die Takte vor `seit` durch dieselbe Regel: Stand, Schritte (Zeit, Begründung, Verschiebung), Tage.

    Gezählt werden die 24-h-Blöcke rückwärts ab `seit`, die `VORLAUF_ABDECKUNG` erreichen.
    """
    s = s or Schwellen()
    stand, spuren = stand or Stand(), Spuren()
    schritte: list[tuple[datetime, str, float]] = []
    gezaehlt = [0] * HAETTE_TAGE
    for proben, u in zip(proben_je_takt, umfeld_je_takt, strict=True):
        ergebnis = takt(stand, spuren, proben, u, s)
        stand, spuren = ergebnis.stand, ergebnis.spuren
        if ergebnis.schritt:
            schritte.append((u.jetzt, ergebnis.begruendung, stand.verschiebung))
        block = (seit - u.jetzt - timedelta(microseconds=1)) // TAG
        if 0 <= block < HAETTE_TAGE and _haelfte_zaehlt(proben):
            gezaehlt[block] += 1
    noetig = VORLAUF_ABDECKUNG * (TAG / s.takt)
    return stand, tuple(schritte), sum(1 for n in gezaehlt if n >= noetig)


# --- Store ------------------------------------------------------------------


def _zeit(wert: Any) -> datetime | None:
    try:
        zeit = datetime.fromisoformat(str(wert)) if wert else None
    except ValueError:
        return None
    return zeit if zeit is not None and zeit.tzinfo is not None else None


def _kommazahl(wert: Any, rueckfall: float | None = None) -> float | None:
    if isinstance(wert, bool) or not isinstance(wert, int | float) or not math.isfinite(wert):
        return rueckfall
    return float(wert)


def stand_als_dict(stand: Stand) -> dict[str, Any]:
    """Für den Store: Zeiten als ISO-Text."""
    tag = stand.heute
    return {
        "verschiebung": stand.verschiebung,
        "letzter_schritt": stand.letzter_schritt.isoformat() if stand.letzter_schritt else None,
        "boden": stand.boden,
        "boden_seit": stand.boden_seit.isoformat() if stand.boden_seit else None,
        "boden_at": stand.boden_at,
        "senk_tag": stand.senk_tag,
        "senk_schritte": stand.senk_schritte,
        "gesperrt_tag": stand.gesperrt_tag,
        "fuehrer": [[k, t.isoformat()] for k, t in stand.fuehrer],
        "heute": {
            "datum": tag.datum,
            "takte": tag.takte,
            "summe_k": tag.summe_k,
            "senken": tag.senken,
            "heben": tag.heben,
            "takte_unter": tag.takte_unter,
            "schreibt": tag.schreibt,
            "raeume": [list(r) for r in tag.raeume],
        },
        "tage": list(stand.tage),
        "nicht_warm": list(stand.nicht_warm),
        "erstes_schreiben": stand.erstes_schreiben.isoformat() if stand.erstes_schreiben else None,
    }


def _tag_aus_dict(roh: Any) -> Tag:
    if not isinstance(roh, Mapping):
        return Tag()
    raeume = []
    for eintrag in roh.get("raeume") or ():
        if isinstance(eintrag, list | tuple) and len(eintrag) == 4 and isinstance(eintrag[0], str):
            t, a, d = (_kommazahl(x, 0.0) for x in eintrag[1:])
            raeume.append((eintrag[0], int(t or 0), a or 0.0, d or 0.0))
    return Tag(
        datum=str(roh.get("datum") or ""),
        takte=int(_kommazahl(roh.get("takte"), 0.0) or 0),
        summe_k=_kommazahl(roh.get("summe_k"), 0.0) or 0.0,
        senken=int(_kommazahl(roh.get("senken"), 0.0) or 0),
        heben=int(_kommazahl(roh.get("heben"), 0.0) or 0),
        takte_unter=int(_kommazahl(roh.get("takte_unter"), 0.0) or 0),
        schreibt=bool(roh.get("schreibt")),
        raeume=tuple(raeume),
    )


def stand_aus_dict(roh: Any) -> Stand:
    """Aus dem Store; Unlesbares ergibt einen leeren Stand, eine positive Verschiebung null."""
    if not isinstance(roh, Mapping):
        return Stand()
    fuehrer = tuple(
        (str(e[0]), zeit)
        for e in roh.get("fuehrer") or ()
        if isinstance(e, list | tuple) and len(e) == 2 and (zeit := _zeit(e[1])) is not None
    )
    return Stand(
        verschiebung=min(0.0, _kommazahl(roh.get("verschiebung"), 0.0) or 0.0),
        letzter_schritt=_zeit(roh.get("letzter_schritt")),
        boden=_kommazahl(roh.get("boden")),
        boden_seit=_zeit(roh.get("boden_seit")),
        boden_at=_kommazahl(roh.get("boden_at")),
        senk_tag=str(roh.get("senk_tag") or ""),
        senk_schritte=int(_kommazahl(roh.get("senk_schritte"), 0.0) or 0),
        gesperrt_tag=str(roh.get("gesperrt_tag") or ""),
        fuehrer=fuehrer,
        heute=_tag_aus_dict(roh.get("heute")),
        tage=tuple(t for t in roh.get("tage") or () if isinstance(t, Mapping))[-KENNZAHL_TAGE:],
        nicht_warm=tuple(str(k) for k in roh.get("nicht_warm") or () if isinstance(k, str)),
        erstes_schreiben=_zeit(roh.get("erstes_schreiben")),
    )
