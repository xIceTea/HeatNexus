"""Hausmodell in der Laufzeit: Lerndaten aus dem Verlauf, Modellpflege, Vorhersage."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import partial
import logging
from typing import Any, NamedTuple

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .. import waermequelle
from ..const import DOMAIN, QUELLE_IM_RAUM
from . import (
    eingaben,
    hausmodell,
    lernablage,
    nachladen,
    regel,
    tagesansicht,
    vorhersage,
    zeitprogramm,
)

_LOGGER = logging.getLogger(__name__)
LERNTAGE = 14
# Der Verlauf des Vortags liegt nach Mitternacht vollständig vor.
LERNZEIT = {"hour": 0, "minute": 20, "second": 0}
Reihe = list[tuple[datetime, float | None]]
# Betriebswahl `3/50` → Zeitprogramm des Heizkreises.
ZEITPROGRAMME = {1: "/3/61/0", 2: "/3/62/0", 3: "/3/63/0"}
_STUFE_JE_ART = {regel.PAUSE: vorhersage.PAUSE, regel.SONNE: vorhersage.ABSENKUNG}
# Warum noch kein Modell besteht; der Reiter Automatik zeigt es unter „lernt noch“.
GRUND_DATEN = "daten"
GRUND_UNPASSEND = "unpassend"


class Reihen(NamedTuple):
    """Die Zeitreihen, aus denen die Lernstunden entstehen."""

    raeume: list[Reihe]
    at: Reihe
    heizen: Reihe
    wolken: Reihe
    # Schaltreihen der Fremdwärme, die am Vorlauf vorbei in den Raum geht.
    fremd: tuple[Reihe, ...] = ()


def _schaltreihe(zustaende: list[Any]) -> Reihe:
    """Zeitreihe eines Schalters: ein 1, aus 0, sonst eine Lücke."""
    return [
        (dt_util.as_local(z.last_updated), {"on": 1.0, "off": 0.0}.get(z.state)) for z in zustaende
    ]


class _Stundenreihen(NamedTuple):
    """`Reihen` für viele Stundenabfragen vorbereitet."""

    raeume: list[eingaben.Stundenreihe]
    at: eingaben.Stundenreihe
    heizen: eingaben.Stundenreihe
    wolken: eingaben.Stundenreihe
    fremd: list[eingaben.Stundenreihe]

    @classmethod
    def aus(cls, reihen: Reihen) -> _Stundenreihen:
        r = eingaben.Stundenreihe
        return cls(
            [r(raum) for raum in reihen.raeume],
            *map(r, reihen[1:4]),
            [r(fremd) for fremd in reihen.fremd],
        )


def _liefert_fremd(fremd: list[eingaben.Stundenreihe], zeit: datetime) -> bool:
    """Ob eine Fremdwärme im Raum in dieser Stunde lieferte."""
    return any((reihe.mittel(zeit) or 0.0) > 0.0 for reihe in fremd)


def fremd_tage(reihen: Reihen, zeiten: list[datetime]) -> frozenset[date]:
    """Die Tage, denen Stunden mit Fremdwärme im Raum fehlen."""
    fremd = [eingaben.Stundenreihe(reihe) for reihe in reihen.fremd]
    return frozenset(z.date() for z in zeiten if fremd and _liefert_fremd(fremd, z))


def _lernstunde(
    reihen: _Stundenreihen,
    art: str,
    raum: float | None,
    zeit: datetime,
    bogen: tuple[float, float] | None,
) -> hausmodell.Stunde | None:
    """Eine Stunde mit allen Werten; fehlt einer oder liefert ein Ofen, entfällt sie."""
    if _liefert_fremd(reihen.fremd, zeit):
        return None
    # Stundenmittel statt Augenblickswert: Raumfühler springen, die Pumpe zählt als Anteil der Stunde.
    at = reihen.at.mittel(zeit)
    quelle = reihen.heizen.mittel(zeit)
    if raum is None or at is None or quelle is None:
        return None
    wolken = reihen.wolken.zur_stunde(zeit)
    sonne = 0.0 if bogen is None else tagesansicht.sonnenanteil(zeit.hour, *bogen, wolken)
    heizen = quelle if art == "pumpe" else max(0.0, quelle - raum)
    return hausmodell.Stunde(raum, None, at, sonne, heizen)


def lernstunden(
    reihen: Reihen,
    art: str,
    raum_art: str,
    zeiten: list[datetime],
    boegen: dict[date, tuple[float, float]],
) -> dict[date, list[hausmodell.Stunde]]:
    """Lernstunden je Tag; eine Stunde ohne Folgestunde bekommt kein `raum_danach`."""
    stunden = _Stundenreihen.aus(reihen)
    raum = [eingaben.raumwert([r.mittel(z) for r in stunden.raeume], raum_art) for z in zeiten]
    ganz = [
        _lernstunde(stunden, art, r, z, boegen.get(z.date()))
        for z, r in zip(zeiten, raum, strict=True)
    ]
    ergebnis: dict[date, list[hausmodell.Stunde]] = {}
    for i, stunde in enumerate(ganz[:-1]):
        if stunde is not None:
            danach = raum[i + 1] if ganz[i + 1] is not None else None
            ergebnis.setdefault(zeiten[i].date(), []).append(replace(stunde, raum_danach=danach))
    return ergebnis


def _kurvenwert(kurve: tuple[tuple[str, float], ...], jetzt: datetime) -> float | None:
    """Der erwartete Raumwert zur laufenden Stunde: der letzte Punkt der Kurve bis jetzt."""
    werte = [wert for zeit, wert in kurve if datetime.fromisoformat(zeit) <= jetzt]
    return werte[-1] if werte else None


def _lernzeiten(heute: date) -> list[datetime]:
    """Die vollen Stunden der Lerntage bis heute 00:00, diese Stunde als letzte."""
    anfang = dt_util.as_utc(dt_util.start_of_local_day(heute - timedelta(days=LERNTAGE)))
    ende = dt_util.as_utc(dt_util.start_of_local_day(heute))
    stunden = int((ende - anfang).total_seconds() // 3600)
    return [dt_util.as_local(anfang + timedelta(hours=i)) for i in range(stunden + 1)]


class _Lesung(NamedTuple):
    """Eine laufende Abfrage des Verlaufs und was sie liest."""

    anfang: datetime
    mit_attributen: frozenset[str]
    alle: frozenset[str]
    aufgabe: Any

    def deckt(self, anfang: datetime, mit_attributen: list[str], einfach: list[str]) -> bool:
        return (
            anfang == self.anfang
            and self.mit_attributen.issuperset(mit_attributen)
            and self.alle.issuperset(einfach)
        )


class VorausschauMixin:
    """Teil der `Laufzeit`: Hausmodell lernen, laden, verwerfen."""

    hausmodell: hausmodell.Modell | None

    def _hausmodell_laden(self, z: dict[str, Any]) -> None:
        self.hausmodell = hausmodell.aus_dict(z.get("hausmodell"))
        tag = z.get("hausmodell_tag")
        self._fehler_tag: str | None = tag if isinstance(tag, str) else None
        gelernt = z.get("hausmodell_gelernt")
        self._modell_gelernt: str | None = gelernt if isinstance(gelernt, str) else None
        self._ablage_weg: Any = None
        self._lernaufgabe: Any = None
        self.lern_grund: str | None = None
        self._vorhersage_zuletzt: vorhersage.Vorhersage | None = None
        # Die Vorhersage, mit der die laufende Stufe des Modells begann; an ihr misst sich die Rückkehr.
        self._vorhersage_bezug: vorhersage.Vorhersage | None = None
        self._lesung: _Lesung | None = None
        self._verlauf_gewarnt = False

    @property
    def vorhersage_zuletzt(self) -> vorhersage.Vorhersage | None:
        """Die letzte Vorhersage, auch ohne Freigabe; für Anzeige und Diagnose."""
        return self._vorhersage_zuletzt

    def hausmodell_neu(self, sofort: bool = False) -> None:
        """Von vorn lernen, etwa nach geänderten Räumen; `sofort` startet den Lauf gleich."""
        self.hausmodell = None
        self._fehler_tag = None
        self._modell_gelernt = None
        self._vorhersage_zuletzt = None
        self._vorhersage_bezug = None
        self._ablage_weg = self._eintragsaufgabe(
            lernablage.entfernen(self.hass, self.device_id), f"heatnexus_ablage_{self.device_id}"
        )
        self._speichern()
        if sofort:
            self._lernen_anstossen()

    def heute_gelernt(self, heute: date) -> bool:
        """Ob ein Modell von heute vorliegt; ein Neustart lernt dann nicht noch einmal."""
        return self.hausmodell is not None and self._modell_gelernt == heute.isoformat()

    def _lernen_starten(self) -> None:
        """Einmal jetzt und danach täglich lernen."""
        self._lernen_beenden()
        self._lernen_anstossen()
        self._abmelden.append(async_track_time_change(self.hass, self._hausmodell_takt, **LERNZEIT))

    def _lernen_anstossen(self) -> None:
        """Als Aufgabe lernen, damit `stoppen` sie abbrechen kann; ein laufender Lauf genügt."""
        if self._lernaufgabe is not None and not self._lernaufgabe.done():
            return
        self._lernaufgabe = self._eintragsaufgabe(
            self.hausmodell_lernen(), f"heatnexus_hausmodell_{self.device_id}", hintergrund=True
        )

    def _lernen_beenden(self) -> None:
        if self._lernaufgabe is not None and not self._lernaufgabe.done():
            self._lernaufgabe.cancel()
        self._lernaufgabe = None

    async def _hausmodell_takt(self, _jetzt: datetime) -> None:
        self._lernen_anstossen()

    def _entitaet(self, adresse: str, plattform: str = "sensor") -> str | None:
        kennung = f"{self.device_id}-{adresse.strip('/').replace('/', '-')}"
        return er.async_get(self.hass).async_get_entity_id(plattform, DOMAIN, kennung)

    def _heizquellen(self) -> list[tuple[str, str]]:
        """Was die Heizleistung zeigt, in der Reihenfolge der Wahl: Vorlauf, dann Pumpe."""
        quellen = [
            ("vorlauf", self._entitaet("/0/2/0")),
            ("pumpe", self._entitaet("/1/20/0", "binary_sensor")),
        ]
        return [(art, entitaet) for art, entitaet in quellen if entitaet]

    async def _verlauf_lesen(
        self, mit_attributen: list[str], einfach: list[str], bis: datetime
    ) -> dict[str, list[Any]] | None:
        """Der Verlauf der Lerntage bis vor `bis`; ohne Aufzeichnung oder bei Fehler nichts.

        Eine laufende Abfrage, die alles Verlangte enthält, wird geteilt statt wiederholt.
        """
        if "recorder" not in self.hass.config.components:
            return None
        anfang = dt_util.start_of_local_day(bis.date() - timedelta(days=LERNTAGE))
        lesung = self._lesung
        if (
            lesung is None
            or lesung.aufgabe.done()
            or not lesung.deckt(anfang, mit_attributen, einfach)
        ):
            lesung = self._lesung_starten(anfang, mit_attributen, einfach)
        zustaende = await asyncio.shield(lesung.aufgabe)
        if zustaende is None:
            return None
        return {k: [z for z in liste if z.last_updated < bis] for k, liste in zustaende.items()}

    def _lesung_starten(self, anfang: datetime, mit: list[str], einfach: list[str]) -> _Lesung:
        """Eine Abfrage bis jetzt; sie endet mit sich selbst."""
        alle_mit = list(dict.fromkeys(mit))
        alle = [k for k in dict.fromkeys(einfach) if k not in alle_mit]
        aufgabe = self._eintragsaufgabe(
            self._verlauf_abfragen(anfang, alle_mit, alle),
            f"heatnexus_verlauf_{self.device_id}",
            hintergrund=True,
        )
        lesung = _Lesung(anfang, frozenset(alle_mit), frozenset([*alle_mit, *alle]), aufgabe)
        self._lesung = lesung

        def freigeben(_aufgabe: Any) -> None:
            if self._lesung is lesung:
                self._lesung = None

        aufgabe.add_done_callback(freigeben)
        return lesung

    async def _verlauf_abfragen(
        self, anfang: datetime, mit_attributen: list[str], einfach: list[str]
    ) -> dict[str, list[Any]] | None:
        from homeassistant.components.recorder import get_instance, history

        jetzt = dt_util.now()

        def abfrage() -> dict[str, list[Any]]:
            zustaende: dict[str, list[Any]] = {}
            # Attribute nur dort lesen, wo sie gebraucht werden; sonst kostet der Join ohne Nutzen.
            for kennungen, ohne_attribute in ((mit_attributen, False), (einfach, True)):
                if kennungen:
                    zustaende |= history.get_significant_states(
                        self.hass,
                        anfang,
                        jetzt,
                        kennungen,
                        significant_changes_only=False,
                        no_attributes=ohne_attribute,
                    )
            return zustaende

        try:
            zustaende = await get_instance(self.hass).async_add_executor_job(abfrage)
        except Exception as fehler:  # die Aufzeichnung ist eine Zugabe, kein Muss
            # Der erste Fehler erscheint als Warnung, Wiederholungen nur im Debug-Protokoll.
            melden = _LOGGER.debug if self._verlauf_gewarnt else _LOGGER.warning
            self._verlauf_gewarnt = True
            melden("Automatik %s: Verlauf nicht lesbar: %s", self.name, fehler)
            return None
        self._verlauf_gewarnt = False
        return zustaende

    def _sonnenboegen(self, tage: set[date]) -> dict[date, tuple[float, float]]:
        boegen = {}
        for tag in tage:
            aufgang, untergang = self.sonne(tag)
            if aufgang and untergang:
                boegen[tag] = (
                    aufgang.hour + aufgang.minute / 60,
                    untergang.hour + untergang.minute / 60,
                )
        return boegen

    def _je_tag(
        self, reihen: Reihen, art: str, zeiten: list[datetime]
    ) -> dict[date, list[hausmodell.Stunde]]:
        """Lernstunden je Tag aus den Reihen, mit dem Sonnenbogen jedes Tages."""
        boegen = self._sonnenboegen({z.date() for z in zeiten})
        return lernstunden(reihen, art, self.konfig["raum_art"], zeiten, boegen)

    def _fremdwaerme_im_raum(self) -> list[str]:
        """Die gewählten Fremdwärme-Quellen, deren Wärme der Vorlauf nicht zeigt."""
        return [
            kennung
            for kennung in self.konfig["vorrang"]
            if waermequelle.bauart(self.hass, kennung) in QUELLE_IM_RAUM
        ]

    def _reihen(
        self, zustaende: dict[str, list[Any]], art: str, heizer: str, fremd: list[str]
    ) -> Reihen:
        k, aussen = self.konfig, self.aussen_entitaet()
        wetter = zustaende.get(k["wetter"], [])
        heizen = zustaende.get(heizer, [])
        return Reihen(
            [nachladen.raumreihe(zustaende, r, luecken=True) for r in k["raeume"]],
            nachladen.zeitreihe(
                zustaende.get(aussen, []), luecken=True, bereich=eingaben.AUSSEN_BEREICH
            )
            if aussen
            else [],
            _schaltreihe(heizen) if art == "pumpe" else nachladen.zeitreihe(heizen, luecken=True),
            nachladen.zeitreihe(wetter, "cloud_coverage", luecken=True),
            tuple(_schaltreihe(zustaende.get(kennung, [])) for kennung in fremd),
        )

    async def _lerndaten(
        self,
    ) -> tuple[str, dict[date, list[hausmodell.Stunde]], frozenset[date]] | None:
        """Heizart, Stunden der letzten 14 Tage je Tag und die Tage mit Fremdwärme im Raum."""
        quellen = self._heizquellen()
        if not quellen:
            return None
        k, aussen = self.konfig, self.aussen_entitaet()
        thermostate = [r for r in k["raeume"] if eingaben.ist_thermostat(r)]
        einfach = [r for r in k["raeume"] if r not in thermostate]
        fremd = self._fremdwaerme_im_raum()
        einfach += [entitaet for _, entitaet in quellen] + ([aussen] if aussen else []) + fremd
        jetzt = dt_util.now()
        zustaende = await self._verlauf_lesen([k["wetter"], *thermostate], einfach, jetzt)
        if not zustaende:
            return None
        # Hat der Vorlauf keinen Verlauf, zählt die Pumpe.
        for art, heizer in quellen:
            reihen = self._reihen(zustaende, art, heizer, fremd)
            if any(wert is not None for _, wert in reihen.heizen):
                zeiten = _lernzeiten(jetzt.date())
                return art, self._je_tag(reihen, art, zeiten), fremd_tage(reihen, zeiten)
        return None

    def _mit_fehlern(
        self, neu: hausmodell.Modell, tag: date, stunden: list[hausmodell.Stunde]
    ) -> hausmodell.Modell:
        """Das neue Modell mit den Fehlern bis zum Vortag; beide Reihen nur gemeinsam länger."""
        alt = self.hausmodell
        fehler = list(alt.fehler) if alt else []
        bleibt = list(alt.fehler_bleibt) if alt else []
        gestern = hausmodell.tagesfehler(neu, stunden)
        ohne = hausmodell.tagesfehler_bleibt(stunden, neu.heiz_art)
        # Der Vortag zählt einmal, und nie ein Tag vor dem zuletzt gezählten.
        if (
            gestern is not None
            and ohne is not None
            and (self._fehler_tag is None or tag.isoformat() > self._fehler_tag)
        ):
            fehler.append(round(gestern, 3))
            bleibt.append(round(ohne, 3))
            self._fehler_tag = tag.isoformat()
        n = hausmodell.FEHLER_TAGE
        return replace(neu, fehler=tuple(fehler[-n:]), fehler_bleibt=tuple(bleibt[-n:]))

    async def hausmodell_lernen(self) -> None:
        """Die letzten 14 Tage lesen, lernen, den Fehler des Vortags fortschreiben.

        Ohne bisheriges Modell rechnet es die vergangenen Tage nach, statt 14 Tage zu sammeln.
        """
        daten = await self._lerndaten()
        if daten is None:
            self.lern_grund = GRUND_DATEN
            return
        heiz_art, stunden_je_tag = daten[0], await self._mit_ablage(*daten)
        if not stunden_je_tag:
            self.lern_grund = GRUND_DATEN
            return
        tage = sorted(stunden_je_tag)
        alle = [s for tag in tage[:-1] for s in stunden_je_tag[tag]]
        ausfuehren = self.hass.async_add_executor_job
        vorher = self.hausmodell
        neu = await ausfuehren(
            partial(
                hausmodell.lernen,
                alle,
                heiz_art,
                len(tage) - 1,
                bisher=vorher.auskuehlzeit_h if vorher else None,
                sonne_bisher=vorher.sonne_k_h if vorher else 0.0,
            )
        )
        if neu is None:
            self.lern_grund = GRUND_UNPASSEND
            return
        self.lern_grund = None
        self._modell_gelernt = dt_util.now().date().isoformat()
        if self.hausmodell is None:
            reihen = [stunden_je_tag[tag] for tag in tage]
            fehler, bleibt = await ausfuehren(hausmodell.nachrechnen, reihen, heiz_art)
            self.hausmodell = replace(neu, fehler=tuple(fehler), fehler_bleibt=tuple(bleibt))
            self._fehler_tag = tage[-1].isoformat()
        else:
            self.hausmodell = self._mit_fehlern(neu, tage[-1], stunden_je_tag[tage[-1]])
        self._speichern()

    async def _mit_ablage(
        self,
        heiz_art: str,
        aus_verlauf: dict[date, list[hausmodell.Stunde]],
        fremd: frozenset[date] = frozenset(),
    ) -> dict[date, list[hausmodell.Stunde]]:
        """Der Verlauf, ergänzt um abgelegte Tage; danach abgelegt.

        Je Tag gilt die Fassung mit mehr Stunden, bei Gleichstand die Aufzeichnung. An Tagen mit
        Fremdwärme im Raum gilt nur die Aufzeichnung: Nur sie kennt die Stunden, die wegfallen.
        """
        if (weg := self._ablage_weg) is not None:
            # Geschützt: Ein Abbruch dieses Laufs bricht das Löschen nicht mit ab.
            try:
                await asyncio.shield(weg)
            except asyncio.CancelledError:
                if not weg.cancelled():
                    raise
            except Exception:
                _LOGGER.warning(
                    "Lernablage %s ließ sich nicht löschen", self.device_id, exc_info=True
                )
            finally:
                if weg.done() and self._ablage_weg is weg:
                    self._ablage_weg = None
        heute = dt_util.now().date()
        erster = heute - timedelta(days=LERNTAGE)
        abgelegt = await lernablage.laden(self.hass, self.device_id, heiz_art)
        tage = {t: s for t, s in abgelegt.items() if erster <= t < heute and t not in fremd}
        for tag, stunden in aus_verlauf.items():
            if len(stunden) >= len(tage.get(tag, [])):
                tage[tag] = stunden
        if tage:
            await lernablage.sichern(self.hass, self.device_id, heiz_art, tage)
        return tage

    # --- Vorhersage ----------------------------------------------------------
    def _zeitprogramm(self, betriebswahl: int | None) -> Any:
        """Die Blöcke des aktiven Zeitprogramms; ohne Programm 1–3 oder ungelesen `None`."""
        if (adresse := ZEITPROGRAMME.get(betriebswahl)) is None:
            return None
        daten = self.coordinator.data or {}
        name = f"Programm {betriebswahl}"
        for d in daten.get("devices") or []:
            oid = str(d.get("oid") or "")
            if d.get("type") != "time_program" or not oid.startswith(f"{self.prefix}/"):
                continue
            if oid == f"{self.prefix}{adresse}" or d.get("name") == name:
                return (daten.get("objects") or {}).get(oid)
        return None

    def _tagessoll(self, betriebswahl: int | None, jetzt: datetime) -> float | None:
        """Der höchste Raumsoll des Zeitprogramms heute und morgen, wie ihn `1/1` dann zeigt."""
        soll = zeitprogramm.hoechster_soll(self._zeitprogramm(betriebswahl), jetzt)
        return None if soll is None else soll + self._behaglichkeit()

    def _ziel(self, lage: regel.Lage, bloecke: Any, zeit: datetime) -> float | None:
        """Ziel einer Stunde, passend zum Raumwert: Raum minus Abweichung, wie die Regel sie rechnet.

        Ohne eigene Raumziele folgt es dem Zeitprogramm samt der Behaglichkeit, die `1/1` verschiebt;
        eigene Ziele bleiben über die Stunden gleich.
        """
        soll = regel.soll_bezug(lage, self.gedaechtnis)
        if soll is None or lage.raum is None:
            return None
        jetzt = lage.raum - regel.abweichung(lage, soll)
        eigene = any(ziel is not None for _, ziel in lage.raeume)
        programm = None if eigene else zeitprogramm.soll_um(bloecke, zeit)
        if programm is None:
            return jetzt
        return jetzt - soll + programm + self._behaglichkeit()

    def _eingaenge(
        self, lage: regel.Lage, bloecke: Any, jetzt: datetime, bis: datetime
    ) -> list[vorhersage.Stundeneingang] | None:
        """Die Stunden ab der nächsten vollen bis vor den Horizont; fehlt eine AT, keine."""
        prognose = self.stundenprognose(jetzt.date())
        sonne = tagesansicht.sonne(self, jetzt.date())
        eingaenge = []
        zeit = jetzt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        while zeit < bis:
            stunde = prognose.get(zeit.hour) or {}
            at, ziel = stunde.get("korrigiert"), self._ziel(lage, bloecke, zeit)
            if at is None or ziel is None:
                return None
            anteil = sonne[zeit.hour] if zeit.hour < len(sonne) else 0.0
            eingaenge.append(vorhersage.Stundeneingang(zeit, at, anteil, ziel))
            zeit += timedelta(hours=1)
        return eingaenge or None

    def _rueckkehr(
        self, v: vorhersage.Vorhersage, lage: regel.Lage, bloecke: Any, jetzt: datetime
    ) -> bool:
        """Ob eine laufende Stufe des Modells enden muss; ohne laufende Stufe nie."""
        g = self.gedaechtnis
        eigen = g.absenkung_anlass == regel.ANLASS_MODELL and regel.absenkung_laeuft(g, jetzt)
        stufe = _STUFE_JE_ART.get(g.absenkung_art) if eigen else None
        bezug = self._vorhersage_bezug
        erwartet = None
        if stufe is None or bezug is None or bezug.stufe != stufe:
            self._vorhersage_bezug = v
        else:
            erwartet = _kurvenwert(bezug.kurve, jetzt)
        if stufe is None or lage.raum is None:
            return False
        if (ziel := self._ziel(lage, bloecke, jetzt)) is None:
            return False
        return vorhersage.rueckkehr_noetig(
            lage.raum, erwartet, ziel, self.werte.spielraum_k, v.fehler
        )

    def modell_steuert(self) -> bool:
        """Ob das Hausmodell die Stufen wählt; ohne stündliche Vorhersage bleibt es bei der bisherigen Regel."""
        return hausmodell.freigegeben(self.hausmodell) and self.stundenweise()

    def sonne_gelernt(self) -> bool:
        """Ob das Hausmodell einen Sonnengewinn kennt; aus heizfreien Nächten lernt es keinen."""
        return self.hausmodell is None or self.hausmodell.sonne_k_h > 0

    def _tagesziel_offen(self, lage: regel.Lage, bloecke: Any, jetzt: datetime) -> bool:
        """Ob nachts nur das Nachtziel bekannt ist: bei eigenen Raumzielen oder ohne Zeitprogramm.

        Bis in den Abend gerechnet, begänne damit nachts eine Pause, die am Morgen endet und den Tag sperrt.
        """
        if regel.absenkung_laeuft(self.gedaechtnis, jetzt):
            return False
        ab = lage.fruehester_beginn or lage.sonnenaufgang
        eigene = any(ziel is not None for _, ziel in lage.raeume)
        return (eigene or bloecke is None) and ab is not None and jetzt < ab

    def vorhersage_fuer(self, jetzt: datetime, lage: regel.Lage) -> vorhersage.Vorhersage | None:
        """Die Vorhersage bis zum Horizont; steuern darf sie erst mit freigegebenem Hausmodell.

        Ohne Freigabe wird sie nur gemerkt, damit Anzeige und Diagnose sie beobachten.
        """
        self._vorhersage_zuletzt = None
        if self.hausmodell is None or lage.raum is None:
            return None
        bloecke = self._zeitprogramm(lage.betriebswahl)
        if self._tagesziel_offen(lage, bloecke, jetzt):
            return None
        bis = zeitprogramm.horizont(bloecke, jetzt)
        if (eingaenge := self._eingaenge(lage, bloecke, jetzt, bis)) is None:
            return None
        w = self.werte
        v = vorhersage.waehlen(
            self.hausmodell,
            lage.raum,
            self._wert("/0/2/0"),
            eingaenge,
            w.absenkung_k,
            w.spielraum_k,
            bis,
        )
        v = replace(v, rueckkehr=self._rueckkehr(v, lage, bloecke, jetzt))
        self._vorhersage_zuletzt = v
        return v if hausmodell.freigegeben(self.hausmodell) else None
