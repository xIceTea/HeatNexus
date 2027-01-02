"""Entscheidungen der Automatik als Schreibvorgänge an der Steuerung.

Kennt die Bauart des Heizkreises, das Tagesbudget und den Beobachtungsmodus.
Merkt sich, was die Automatik selbst gesetzt hat; nur das stellt sie zurück.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
import logging
from typing import Any

from .regel import (
    NUR_WW,
    PROGRAMMWAHL,
    WW_LADUNG,
    Aktion,
    Entscheidung,
    Gedaechtnis,
    absenkung_laeuft,
    dauer,
    hoechstens,
    vorgabe_begrenzen,
    vorgabe_im_bereich,
)

_LOGGER = logging.getLogger(__name__)

OID_BETRIEBSWAHL = "/3/50/0"
OID_TEMPERATUR = "/3/4/0"
OID_DAUER = "/2/10/0"
WW_BETRIEB = 6
STANDBY = 0
PROGRAMM_1 = 1
PROTOKOLL_MAX = 200
TOLERANZ_MIN = 5.0
RAUMSOLL_TOLERANZ = 0.3
# Die Steuerung zeigt einen eigenen Schreibvorgang erst mit Verzug; erst ein späterer Abruf zählt.
SCHONFRIST = timedelta(minutes=3)
# So lange nach dem letzten Versuch ohne Antwort gilt nur Warmwasser an der Steuerung als eigenes.
ANNAHME_HOECHSTENS = timedelta(minutes=30)
# Was `handeingriff` liest; nach dem eigenen Schreiben wird es gezielt nachgelesen.
GEPRUEFT = (OID_BETRIEBSWAHL, OID_DAUER, "/1/1/0", "/2/9/0")
# Nach einer Ablehnung wartet der Steller, mit jeder weiteren doppelt so lang.
SPERRE_START = timedelta(minutes=30)
SPERRE_MAX = timedelta(hours=6)
# Fehler, bei denen die Anlage nichts entschieden hat: kurze Pause statt wachsender Sperre.
OHNE_ANTWORT = ("schreiben_ohne_antwort", "schreiben_nicht_erreichbar")
# Nichts gesendet, weil das Modul schweigt: dieselbe kurze Pause, aber es steht sicher kein Wert an.
NICHT_GESENDET = ("modul_stumm",)
# Eine abgelehnte Sicherheitsaktion versucht es nach dieser festen Frist wieder, ohne Verdopplung.
SPERRE_SICHERHEIT = timedelta(minutes=15)
# Ohne Antwort hat die Steuerung nichts abgelehnt; der nächste Lauf versucht es erneut.
SPERRE_OHNE_ANTWORT = timedelta(minutes=5)
# Mehr heizen ist die sichere Richtung; das Budget begrenzt nur das Gegenteil.
RUECKKEHR = frozenset({"zurueck", "absenkung_ende"})
# Diese Eingriffe heizen weniger; im Modus „empfehlen" warten sie auf eine Bestätigung.
BESTAETIGEN = frozenset({"nur_ww", "absenken", "pause"})
# Die adaptive Heizkurve begrenzt ihre Schritte selbst; das Tagesbudget gilt den übrigen Eingriffen.
EIGENES_BUDGET = frozenset({"kurve"})

Schreiber = Callable[[str, str], Awaitable[None]]


def braucht_bestaetigung(aktionen: Iterable[Aktion]) -> bool:
    """Ob eine Entscheidung einen bestätigungspflichtigen Eingriff enthält und keinen der Sicherheit.

    Auch Verlängern und Erneuern warten; ohne Zustimmung endet der Eingriff an der Steuerung von selbst.
    """
    liste = list(aktionen)
    if any(aktion.sicherheit for aktion in liste):
        return False
    return any(aktion.art in BESTAETIGEN for aktion in liste)


def _zaehlt(aktionen: Iterable[Aktion]) -> bool:
    """Ob eine Aktion das Tagesbudget belastet; Rückkehr, Sicherheit und Erneuern tun es nicht."""
    return any(
        aktion.art not in RUECKKEHR | EIGENES_BUDGET
        and not aktion.sicherheit
        and not aktion.erneuern
        for aktion in aktionen
    )


def _ohne_antwort(fehler: Exception) -> bool:
    return getattr(fehler, "translation_key", None) in OHNE_ANTWORT


def nur_ww_wert(angeboten: Iterable[int]) -> int:
    """„Nur Warmwasser" je Bauart: WW-Betrieb, wo es ihn gibt, sonst Standby."""
    return WW_BETRIEB if WW_BETRIEB in set(angeboten) else STANDBY


@dataclass(frozen=True)
class Unbestaetigt:
    """Ein Eingriff, auf den die Steuerung nicht geantwortet hat; ob er gilt, zeigt ein Abruf."""

    zeit: datetime
    entscheidung: Entscheidung
    betriebswahl: int | None
    paare: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Hindernis:
    """Warum die letzte Entscheidung nicht an der Steuerung steht, und ab wann der Steller es wieder versucht."""

    grund: str
    ab: datetime | None = None


@dataclass(frozen=True)
class Stand:
    """Was der Steller über seine eigenen Eingriffe weiß; liegt im Store."""

    tag: str = ""
    eingriffe: int = 0
    betriebswahl_vorher: int | None = None
    erwartet: int | None = None
    zuletzt: str | None = None
    ablehnungen: int = 0
    gesperrt_bis: str | None = None
    protokoll: tuple[dict[str, Any], ...] = ()

    def als_dict(self) -> dict[str, Any]:
        daten = asdict(self)
        daten["protokoll"] = list(self.protokoll)
        return daten

    @classmethod
    def aus_dict(cls, roh: Any) -> Stand:
        """Aus dem Store; Unlesbares ergibt einen leeren Stand."""
        if not isinstance(roh, Mapping):
            return cls()
        try:
            return cls(
                tag=str(roh.get("tag") or ""),
                eingriffe=int(roh.get("eingriffe") or 0),
                betriebswahl_vorher=_ganzzahl(roh.get("betriebswahl_vorher")),
                erwartet=_ganzzahl(roh.get("erwartet")),
                zuletzt=_zeitpunkt(roh.get("zuletzt")),
                ablehnungen=int(roh.get("ablehnungen") or 0),
                gesperrt_bis=_zeitpunkt(roh.get("gesperrt_bis")),
                protokoll=tuple(e for e in roh.get("protokoll") or () if _lesbar(e))[
                    :PROTOKOLL_MAX
                ],
            )
        except (TypeError, ValueError):
            return cls()


def _ganzzahl(wert: Any) -> int | None:
    return None if wert is None else int(wert)


def gealtert(rest_min: float | None, gelesen: datetime | None, jetzt: datetime) -> float | None:
    """Die Restzeit auf `jetzt` fortgeschrieben; sie stammt aus dem letzten Abruf."""
    if rest_min is None or gelesen is None or rest_min <= 0:
        return rest_min
    alter = max(dauer(gelesen, jetzt).total_seconds() / 60, 0.0)
    return max(rest_min - alter, 0.0)


def _absenkung_von_hand(
    g: Gedaechtnis, jetzt: datetime, rest_min: float | None, raumsoll: float | None
) -> str | None:
    if rest_min is not None and g.absenkung_bis is not None:
        soll_rest = dauer(jetzt, g.absenkung_bis).total_seconds() / 60
        if rest_min <= 0 and soll_rest > TOLERANZ_MIN:
            return "Absenkung von Hand beendet."
        if rest_min > soll_rest + TOLERANZ_MIN:
            return "Absenkung von Hand geändert."
    # Während der eigenen Absenkung zeigt `1/1` den geschriebenen Raumsoll.
    if (
        raumsoll is not None
        and g.absenkung_soll is not None
        and abs(raumsoll - g.absenkung_soll) > RAUMSOLL_TOLERANZ
    ):
        return "Absenkung von Hand geändert."
    return None


def passt(g: Gedaechtnis, jetzt: datetime, rest_min: float, raumsoll: float | None) -> bool:
    """Ob Restzeit und Raumsoll der Steuerung genau die Absenkung im Gedächtnis zeigen."""
    if not absenkung_laeuft(g, jetzt):
        return rest_min <= 0
    if raumsoll is None or g.absenkung_soll is None or g.absenkung_bis is None or rest_min <= 0:
        return False
    soll_rest = dauer(jetzt, g.absenkung_bis).total_seconds() / 60
    return (
        abs(rest_min - soll_rest) <= TOLERANZ_MIN
        and abs(raumsoll - g.absenkung_soll) <= RAUMSOLL_TOLERANZ
    )


def _zeitpunkt(wert: Any) -> str | None:
    # Ein unlesbarer Zeitpunkt oder einer ohne Zone ließe später jeden Vergleich mit `jetzt` scheitern.
    try:
        zeit = datetime.fromisoformat(wert) if wert else None
    except (TypeError, ValueError):
        return None
    return zeit.isoformat() if zeit is not None and zeit.tzinfo is not None else None


def _lesbar(eintrag: Any) -> bool:
    """Ein Protokolleintrag mit lesbarer Zeit; nur solche vergleicht der Steller mit `jetzt`."""
    return isinstance(eintrag, dict) and _zeitpunkt(eintrag.get("zeit")) is not None


class Steller:
    """Schreibt Entscheidungen eines Heizkreises an die Steuerung."""

    def __init__(
        self,
        prefix: str,
        angeboten: Iterable[int],
        schreiben: Schreiber,
        stand: Stand | None = None,
    ) -> None:
        self._prefix = prefix
        self._angeboten = tuple(angeboten)
        self.auswahl_fehlt = False
        self._schreiben = schreiben
        self.stand = stand or Stand()
        # Die Aktionen des letzten Schreibversuchs, die vollständig angenommen wurden.
        self.erledigt: tuple[Aktion, ...] = ()
        # Ob der letzte Lauf eine Empfehlung statt eines Schreibvorgangs ergab.
        self.empfohlen = False
        # Was den letzten Lauf am Schreiben hinderte; ohne Aktionen oder nach Erfolg nichts.
        self.hindernis: Hindernis | None = None
        # Raumsoll, der nach dem letzten Lauf ohne neue Dauer an der Steuerung steht.
        self.halb_soll: float | None = None
        # Alle Versuche seit dem letzten Abruf; schon der erste kann gelten, auch wenn spätere verloren gingen.
        self.unbestaetigt: tuple[Unbestaetigt, ...] = ()

    @property
    def angeboten(self) -> tuple[int, ...]:
        """Die Betriebswahlen, die der Heizkreis anbietet."""
        return self._angeboten

    def vermerken(
        self,
        jetzt: datetime,
        art: str,
        text: str,
        werte: Iterable[tuple[str, str]] = (),
        aktionen: Iterable[Aktion] = (),
    ) -> None:
        """Einen Eintrag vorne ins Protokoll legen."""
        eintrag = {
            "zeit": jetzt.isoformat(),
            "art": art,
            "text": text,
            "werte": [[oid, wert] for oid, wert in werte],
        }
        if arten := [aktion.art for aktion in aktionen]:
            eintrag["aktionen"] = arten
        protokoll = (eintrag, *self.stand.protokoll)[:PROTOKOLL_MAX]
        self.stand = replace(self.stand, protokoll=protokoll)

    def einsortieren(self, eintraege: Iterable[dict[str, Any]]) -> None:
        """Einträge mit eigener, früherer Zeit nach Zeit einsortieren; das Älteste fällt zuerst weg."""
        alle = sorted(
            (*self.stand.protokoll, *eintraege),
            key=lambda e: datetime.fromisoformat(e["zeit"]),
            reverse=True,
        )
        self.stand = replace(self.stand, protokoll=tuple(alle[:PROTOKOLL_MAX]))

    def schreibvorgaenge(self, aktion: Aktion) -> list[tuple[str, str]]:
        """Adressen und Werte einer Aktion, relativ zum Heizkreis."""
        if aktion.art == "nur_ww":
            return [(OID_BETRIEBSWAHL, str(nur_ww_wert(self._angeboten)))]
        if aktion.art == "zurueck":
            vorher = self.stand.betriebswahl_vorher
            return [(OID_BETRIEBSWAHL, str(PROGRAMM_1 if vorher is None else vorher))]
        if aktion.art in ("absenken", "pause", "kurve") and aktion.soll is not None:
            # Die Heizkurve verschiebt in Zehnteln; alle halten den Bereich, Absenkung und Pause das Raster.
            if aktion.art == "kurve":
                soll = vorgabe_im_bereich(aktion.soll)
            else:
                soll = vorgabe_begrenzen(aktion.soll)
            return [(OID_TEMPERATUR, f"{soll:.1f}"), (OID_DAUER, str(aktion.minuten))]
        if aktion.art == "absenkung_ende":
            return [(OID_DAUER, "0")]
        raise ValueError(f"Unbekannte Aktion: {aktion.art}")

    def zulaessig(
        self,
        entscheidung: Entscheidung,
        *,
        jetzt: datetime,
        budget: int,
        beobachten: bool,
        empfehlen: bool,
    ) -> bool:
        """Ob `ausfuehren` die Aktionen schriebe oder sie auf Zustimmung oder den nächsten Tag warten."""
        self._tag_wechseln(jetzt)
        if beobachten:
            return True
        if empfehlen and braucht_bestaetigung(entscheidung.aktionen):
            return False
        return not _zaehlt(entscheidung.aktionen) or self.stand.eingriffe < budget

    def _ohne_auswahl(self, entscheidung: Entscheidung) -> bool:
        return not self._angeboten and any(a.art == "nur_ww" for a in entscheidung.aktionen)

    def hindernis_fuer(
        self,
        entscheidung: Entscheidung,
        *,
        jetzt: datetime,
        budget: int,
        erzwingen: bool = False,
    ) -> Hindernis | None:
        """Was das Schreiben gerade verhindert, ohne es zu versuchen."""
        if self._ohne_auswahl(entscheidung):
            return Hindernis("auswahl")
        sicherheit = any(aktion.sicherheit for aktion in entscheidung.aktionen)
        if not erzwingen and self.gesperrt(jetzt, sicherheit):
            return self.sperre(sicherheit)
        if _zaehlt(entscheidung.aktionen) and self.stand.eingriffe >= budget:
            return Hindernis("budget")
        return None

    async def ausfuehren(
        self,
        entscheidung: Entscheidung,
        *,
        jetzt: datetime,
        betriebswahl: int | None,
        budget: int,
        beobachten: bool,
        erzwingen: bool = False,
        empfehlen: bool = False,
        soll_vorher: float | None = None,
    ) -> bool:
        """Schreibt die Aktionen; `True`, wenn alles angenommen oder nur beobachtet wurde.

        `soll_vorher` ist der Raumsoll einer laufenden eigenen Absenkung, sonst `None`.
        """
        self.erledigt = ()
        self.empfohlen = False
        self.hindernis = None
        self.halb_soll = None
        self._tag_wechseln(jetzt)
        if not entscheidung.aktionen:
            return True
        if self._ohne_auswahl(entscheidung):
            self._ohne_auswahl_vermerken(jetzt)
            # Im Beobachten ginge ohnehin nichts hinaus.
            self.hindernis = None if beobachten else Hindernis("auswahl")
            return False
        paare = [p for aktion in entscheidung.aktionen for p in self.schreibvorgaenge(aktion)]
        if beobachten:
            self.vermerken(jetzt, "haette", entscheidung.begruendung, paare, entscheidung.aktionen)
            return True
        if empfehlen and braucht_bestaetigung(entscheidung.aktionen):
            self.empfohlen = True
            self._empfehlung_vermerken(jetzt, entscheidung, paare)
            return False
        sicherheit = any(aktion.sicherheit for aktion in entscheidung.aktionen)
        self.hindernis = self.hindernis_fuer(
            entscheidung, jetzt=jetzt, budget=budget, erzwingen=erzwingen
        )
        if self.hindernis is not None:
            if self.hindernis.grund == "budget":
                self._budget_vermerken(jetzt, budget, paare)
            return False
        zaehlt = _zaehlt(entscheidung.aktionen)
        if (fehler := await self._alle_schreiben(entscheidung.aktionen, soll_vorher)) is not None:
            if _ohne_antwort(fehler):
                self._offen_merken(jetzt, entscheidung, betriebswahl)
            # Was schon angenommen ist, gilt; sonst sähe es beim nächsten Lauf nach einem Handeingriff aus.
            if self.erledigt:
                self._merken(self.erledigt, betriebswahl, jetzt, False)
            self._abgelehnt(jetzt, fehler, paare, sicherheit)
            self.hindernis = self.sperre(sicherheit)
            return False
        self.unbestaetigt = ()
        self.stand = replace(self.stand, ablehnungen=0, gesperrt_bis=None)
        self._merken(entscheidung.aktionen, betriebswahl, jetzt, zaehlt)
        self.vermerken(jetzt, "geschrieben", entscheidung.begruendung, paare, entscheidung.aktionen)
        return True

    def _offen_merken(
        self, jetzt: datetime, entscheidung: Entscheidung, betriebswahl: int | None
    ) -> None:
        """Den Schritt ohne Antwort merken, wenn mit ihm die ganze Entscheidung gälte."""
        rest = entscheidung.aktionen[len(self.erledigt) :]
        # Bei mehreren offenen Schritten bleibt unklar, welcher gilt; das entscheidet `handeingriff`.
        einzeln = len(entscheidung.aktionen) == 1 and rest[0].art != "zurueck"
        if einzeln or [aktion.art for aktion in rest] == ["nur_ww"]:
            paare = tuple(p for aktion in rest for p in self.schreibvorgaenge(aktion))
            offen = Unbestaetigt(jetzt, replace(entscheidung, aktionen=rest), betriebswahl, paare)
            self.unbestaetigt = (*self.unbestaetigt, offen)

    async def _alle_schreiben(
        self, aktionen: tuple[Aktion, ...], soll_vorher: float | None
    ) -> Exception | None:
        """Die Aktionen der Reihe nach schreiben; die erste Ablehnung beendet den Vorgang."""
        for aktion in aktionen:
            geschrieben: list[tuple[str, str]] = []
            try:
                for oid, wert in self.schreibvorgaenge(aktion):
                    await self._schreiben(f"{self._prefix}{oid}", wert)
                    geschrieben.append((oid, wert))
            except Exception as fehler:  # jede Ablehnung gehört ins Protokoll
                if geschrieben:
                    await self._halb_aufraeumen(dict(geschrieben), soll_vorher, fehler)
                return fehler
            self.erledigt = (*self.erledigt, aktion)
        return None

    async def _halb_aufraeumen(
        self, geschrieben: dict[str, str], soll_vorher: float | None, fehler: Exception
    ) -> None:
        """Steht `3/4` ohne `2/10`, wirkt er nur in einer laufenden Absenkung; dort zurückstellen.

        Scheitert auch das, gilt der neue Raumsoll mit der alten Dauer (`halb_soll`).
        """
        if (neu := geschrieben.get(OID_TEMPERATUR)) is None:
            return
        _LOGGER.warning(
            "Automatik %s: Raumsoll %s ohne Dauer geschrieben: %s", self._prefix, neu, fehler
        )
        if soll_vorher is None:
            return
        try:
            await self._schreiben(f"{self._prefix}{OID_TEMPERATUR}", f"{soll_vorher:.1f}")
        except Exception as zweiter:  # dann gilt der neue Wert
            _LOGGER.warning(
                "Automatik %s: Raumsoll nicht zurückgestellt: %s", self._prefix, zweiter
            )
            self.halb_soll = float(neu)

    def gesperrt(self, jetzt: datetime, sicherheit: bool = False) -> bool:
        """Nach einer Ablehnung gesperrt; eine Sicherheitsaktion nur nach ihrer eigenen, und kurz."""
        bis = self._gesperrt_bis(sicherheit)
        return bis is not None and jetzt < bis

    def _gesperrt_bis(self, sicherheit: bool) -> datetime | None:
        if not sicherheit:
            bis = self.stand.gesperrt_bis
            return datetime.fromisoformat(bis) if bis is not None else None
        letzte = next((e for e in self.stand.protokoll if e.get("art") == "abgelehnt"), None)
        if not letzte or not letzte.get("sicherheit"):
            return None
        return datetime.fromisoformat(letzte["zeit"]) + SPERRE_SICHERHEIT

    def sperre(self, sicherheit: bool) -> Hindernis:
        """Die laufende Sperre mit ihrem Anlass; der steht im Protokoll und gilt über einen Neustart."""
        versuche = (e for e in self.stand.protokoll if "sicherheit" in e)
        stumm = next(versuche, {}).get("ohne_antwort", False)
        grund = "ohne_antwort" if stumm else "abgelehnt"
        return Hindernis(grund, self._gesperrt_bis(sicherheit))

    def _ohne_auswahl_vermerken(self, jetzt: datetime) -> None:
        """Ohne gelesene Auswahl könnte Standby auch das Warmwasser abschalten."""
        text = (
            "HeatNexus konnte die Betriebswahl nicht lesen und stellt deshalb nicht auf "
            "„Nur Warmwasser“. Bitte lade HeatNexus neu."
        )
        # Keine Sperre: Sie hielte auch die Rückkehr ins Programm auf.
        self.auswahl_fehlt = True
        if self.stand.protokoll and self.stand.protokoll[0].get("text") == text:
            return
        self.vermerken(jetzt, "abgelehnt", text)

    def _budget_vermerken(self, jetzt: datetime, budget: int, paare: list[tuple[str, str]]) -> None:
        letzter = self.stand.protokoll[0] if self.stand.protokoll else {}
        if letzter.get("art") == "budget" and letzter.get("zeit", "")[:10] == self.stand.tag:
            return
        text = f"Tagesbudget von {budget} Eingriffen erreicht – nicht geschrieben."
        self.vermerken(jetzt, "budget", text, paare)

    def _empfehlung_vermerken(
        self, jetzt: datetime, entscheidung: Entscheidung, paare: list[tuple[str, str]]
    ) -> None:
        letzter = self.stand.protokoll[0] if self.stand.protokoll else {}
        werte = [[oid, wert] for oid, wert in paare]
        if letzter.get("art") == "empfohlen" and letzter.get("werte") == werte:
            return
        self.vermerken(jetzt, "empfohlen", entscheidung.begruendung, paare, entscheidung.aktionen)

    def _abgelehnt(
        self, jetzt: datetime, fehler: Exception, paare: list[tuple[str, str]], sicherheit: bool
    ) -> None:
        anzahl = self.stand.ablehnungen + 1
        ohne_antwort = _ohne_antwort(fehler)
        nicht_gesendet = getattr(fehler, "translation_key", None) in NICHT_GESENDET
        if ohne_antwort or nicht_gesendet:
            anzahl, sperre = self.stand.ablehnungen, SPERRE_OHNE_ANTWORT
        elif sicherheit:
            sperre = SPERRE_SICHERHEIT
        else:
            # Der Exponent ist gedeckelt; ungedeckelt läuft die Rechnung nach vielen Ablehnungen über.
            sperre = min(SPERRE_START * 2 ** min(anzahl - 1, 10), SPERRE_MAX)
        bis = jetzt + sperre
        self.stand = replace(self.stand, ablehnungen=anzahl, gesperrt_bis=bis.isoformat())
        # Der volle Fehler nennt Adressen und steht nur im Protokoll von Home Assistant.
        versuch = jetzt + SPERRE_SICHERHEIT if sicherheit else bis
        if ohne_antwort:
            text = f"Die Steuerung hat nicht geantwortet. Nächster Versuch ab {versuch:%H:%M}."
        elif nicht_gesendet:
            text = (
                f"Das Modul des Heizkreises antwortet nicht. Nächster Versuch ab {versuch:%H:%M}."
            )
        else:
            text = f"Die Steuerung hat den Eingriff abgelehnt. Nächster Versuch ab {versuch:%H:%M}."
        merkmale = {"sicherheit": sicherheit, "ohne_antwort": ohne_antwort or nicht_gesendet}
        werte = [[oid, wert] for oid, wert in paare]
        letzter = self.stand.protokoll[0] if self.stand.protokoll else {}
        # Dieselbe Ablehnung noch einmal: Eintrag auffrischen statt das Protokoll zu füllen.
        if letzter.get("art") == "abgelehnt" and letzter.get("werte") == werte:
            _LOGGER.debug("Automatik %s: Eingriff erneut abgelehnt: %s", self._prefix, fehler)
            neu = {**letzter, "zeit": jetzt.isoformat(), "text": text, **merkmale}
            self.stand = replace(self.stand, protokoll=(neu, *self.stand.protokoll[1:]))
            self._ungeklaert_merken(ohne_antwort)
            return
        _LOGGER.warning("Automatik %s: Eingriff abgelehnt: %s", self._prefix, fehler)
        self.vermerken(jetzt, "abgelehnt", text, paare)
        self.stand = replace(
            self.stand,
            protokoll=({**self.stand.protokoll[0], **merkmale}, *self.stand.protokoll[1:]),
        )
        self._ungeklaert_merken(ohne_antwort)

    def _ungeklaert_merken(self, ohne_antwort: bool) -> None:
        """Im Protokoll vermerken, dass nur Warmwasser ohne Antwort blieb; das gilt über einen Neustart."""
        if not ohne_antwort or not self.unbestaetigt:
            return
        letzter = self.unbestaetigt[-1]
        if letzter.entscheidung.gedaechtnis.saison == NUR_WW:
            neu = {**self.stand.protokoll[0], "ungeklaert": True}
            self.stand = replace(self.stand, protokoll=(neu, *self.stand.protokoll[1:]))

    def nur_ww_ungeklaert(
        self, betriebswahl: int | None, betriebsart: int | None, abgerufen: datetime | None
    ) -> bool | None:
        """Ob nur Warmwasser an der Steuerung vom eigenen Versuch ohne Antwort oder von Hand stammen kann.

        `None`: gerade nicht zu sehen. Zeigt ein Abruf etwas anderes, entfällt der Vermerk.
        """
        protokoll = self.stand.protokoll
        stellen = (i for i, e in enumerate(protokoll) if self._schrieb_wahl(e))
        if (stelle := next(stellen, None)) is None or not protokoll[stelle].get("ungeklaert"):
            return False
        if abgerufen is None or betriebswahl is None or betriebsart in WW_LADUNG:
            return None
        eintrag = protokoll[stelle]
        if dauer(datetime.fromisoformat(eintrag["zeit"]), abgerufen) < SCHONFRIST:
            return False
        if betriebswahl == nur_ww_wert(self._angeboten):
            return True
        ohne = {name: wert for name, wert in eintrag.items() if name != "ungeklaert"}
        neu = (*protokoll[:stelle], ohne, *protokoll[stelle + 1 :])
        self.stand = replace(self.stand, protokoll=neu)
        return False

    @staticmethod
    def _schrieb_wahl(eintrag: Mapping[str, Any]) -> bool:
        if eintrag.get("art") not in ("geschrieben", "abgelehnt"):
            return False
        return any(paar[0] == OID_BETRIEBSWAHL for paar in eintrag.get("werte") or ())

    def nachgelesen(
        self,
        g: Gedaechtnis,
        *,
        jetzt: datetime,
        rest_min: float | None,
        raumsoll: float | None,
        abgerufen: datetime | None,
        betriebswahl: int | None = None,
        betriebsart: int | None = None,
    ) -> Gedaechtnis:
        """Das Gedächtnis nach dem Abruf; ein Eingriff ohne Antwort kann trotzdem gelten.

        Ohne genaue Übereinstimmung bleibt es, wie es ist; dann entscheidet `handeingriff`.
        """
        if not (offene := self.unbestaetigt):
            return g
        # Nur der erste Abruf nach der Schonfrist zählt; später kann der Wert von Hand kommen.
        if abgerufen is not None:
            self.unbestaetigt = tuple(
                offen for offen in offene if dauer(offen.zeit, abgerufen) < SCHONFRIST
            )
        nur_ww = [o for o in offene if o.entscheidung.gedaechtnis.saison == NUR_WW]
        gilt = betriebsart not in WW_LADUNG and betriebswahl == nur_ww_wert(self._angeboten)
        if nur_ww and gilt:
            # Liegt der letzte Versuch lange zurück, kann auch jemand von Hand umgestellt haben.
            if dauer(nur_ww[-1].zeit, jetzt) <= ANNAHME_HOECHSTENS:
                return self._angenommen(nur_ww[-1], jetzt)
            return g
        if rest_min is None or passt(g, jetzt, rest_min, raumsoll):
            return g
        absenkungen = [o for o in offene if o not in nur_ww]
        for offen in absenkungen:
            if passt(offen.entscheidung.gedaechtnis, jetzt, rest_min, raumsoll):
                return self._angenommen(offen, jetzt)
        # Raumsoll oder Dauer allein angenommen: Die alte Absenkung läuft mit dem neuen Wert weiter.
        for neu in (offen.entscheidung.gedaechtnis for offen in absenkungen):
            if not (absenkung_laeuft(g, jetzt) and absenkung_laeuft(neu, jetzt)):
                continue
            for halb in (
                replace(g, absenkung_bis=neu.absenkung_bis),
                replace(g, absenkung_soll=neu.absenkung_soll),
            ):
                if passt(halb, jetzt, rest_min, raumsoll):
                    return halb
        return g

    def _angenommen(self, offen: Unbestaetigt, jetzt: datetime) -> Gedaechtnis:
        """Ein Versuch ohne Antwort steht an der Steuerung; ab jetzt gilt er wie ein beantworteter."""
        self.unbestaetigt = ()
        aktionen, text = offen.entscheidung.aktionen, offen.entscheidung.begruendung
        self._merken(aktionen, offen.betriebswahl, offen.zeit, _zaehlt(aktionen))
        self.vermerken(jetzt, "geschrieben", text, offen.paare, aktionen)
        return offen.entscheidung.gedaechtnis

    def handeingriff(
        self,
        g: Gedaechtnis,
        *,
        jetzt: datetime,
        betriebswahl: int | None,
        rest_min: float | None,
        betriebsart: int | None,
        abgerufen: datetime | None,
        raumsoll: float | None = None,
        gelesen: datetime | None = None,
    ) -> str | None:
        """Beschreibt einen Eingriff von Hand gegen eine laufende eigene Aktion.

        `abgerufen` ist der letzte Abruf; ohne einen nach dem eigenen Schreiben gilt nichts.
        """
        if betriebsart is not None and betriebsart in WW_LADUNG:
            return None
        if not self.nach_eigenem_schreiben(abgerufen):
            return None
        erwartet = self.stand.erwartet
        if erwartet is not None and betriebswahl is not None and betriebswahl != erwartet:
            return f"Betriebswahl von Hand auf {betriebswahl} gestellt."
        if absenkung_laeuft(g, jetzt):
            return _absenkung_von_hand(g, jetzt, gealtert(rest_min, gelesen, jetzt), raumsoll)
        return None

    def nach_eigenem_schreiben(self, abgerufen: datetime | None) -> bool:
        """Ob der Abruf frühestens eine Schonfrist nach dem eigenen letzten Schreiben lag."""
        if abgerufen is None:
            return False
        zuletzt = self.stand.zuletzt
        return zuletzt is None or dauer(datetime.fromisoformat(zuletzt), abgerufen) >= SCHONFRIST

    def abgleichen(self, g: Gedaechtnis, jetzt: datetime) -> None:
        """Ohne eigenen Eingriff gibt es nichts zu überwachen."""
        if g.saison != NUR_WW and not absenkung_laeuft(g, jetzt):
            self.freigeben()

    def freigeben(self) -> None:
        """Erwartung und gemerkte Betriebswahl vergessen."""
        self.stand = replace(self.stand, erwartet=None, betriebswahl_vorher=None)

    def uhr_abgleichen(self, jetzt: datetime) -> None:
        """Zeiten aus der Zukunft stammen von einer vorgehenden Uhr und gelten ab jetzt."""

        def hoechstens_jetzt(zeit: str) -> str:
            return hoechstens(datetime.fromisoformat(zeit), jetzt).isoformat()

        s = self.stand
        bis = s.gesperrt_bis
        if bis is not None and datetime.fromisoformat(bis) > jetzt + SPERRE_MAX:
            bis = None
        self.stand = replace(
            s,
            zuletzt=s.zuletzt and hoechstens_jetzt(s.zuletzt),
            gesperrt_bis=bis,
            protokoll=tuple({**e, "zeit": hoechstens_jetzt(e["zeit"])} for e in s.protokoll),
        )

    def _tag_wechseln(self, jetzt: datetime) -> None:
        tag = jetzt.date().isoformat()
        if tag != self.stand.tag:
            self.stand = replace(self.stand, tag=tag, eingriffe=0)

    def _merken(
        self,
        aktionen: tuple[Aktion, ...],
        betriebswahl: int | None,
        jetzt: datetime,
        zaehlt: bool,
    ) -> None:
        eingriffe = self.stand.eingriffe + (1 if zaehlt else 0)
        stand = replace(self.stand, eingriffe=eingriffe, zuletzt=jetzt.isoformat())
        # Die Betriebswahl, die nach der jeweils letzten Aktion an der Steuerung steht.
        wirksam = betriebswahl
        for aktion in aktionen:
            if aktion.art == "nur_ww":
                vorher = betriebswahl if betriebswahl in PROGRAMMWAHL else stand.betriebswahl_vorher
                wirksam = nur_ww_wert(self._angeboten)
                stand = replace(stand, betriebswahl_vorher=vorher, erwartet=wirksam)
            elif aktion.art == "zurueck":
                wirksam = int(self.schreibvorgaenge(aktion)[0][1])
                stand = replace(stand, betriebswahl_vorher=None, erwartet=None)
            elif aktion.art in ("absenken", "pause", "kurve") and stand.erwartet is None:
                stand = replace(stand, erwartet=wirksam)
        self.stand = stand
