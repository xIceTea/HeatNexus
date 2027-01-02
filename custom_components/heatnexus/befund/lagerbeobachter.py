"""Zugeordnete Sensoren am Lager beobachten und ins Archiv rechnen; an die Steuerung geht hier nichts."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from homeassistant.core import Event, EventStateChangedData, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from . import brennstoff, brennstofflauf, lagersensor
from .lagerzuordnung import AUS, MESSWERT, MIN, SCHALTER, VOLL, je_kessel, sinn

# Quelle und letzter Rohwert des messenden Sensors; daran fällt ein wiederhergestellter Wert auf.
MERKER = "messquelle"
# Steht im Lager, solange der messende Sensor in einer Einheit meldet, die nicht zum Brennstoff passt.
FREMD = "einheit_fremd"
# Ebenso, solange er in Prozent meldet und der volle Bestand fehlt.
OHNE_VOLL = "voll_fehlt"


def _abdruck(lager: dict[str, Any]) -> tuple[Any, ...]:
    """Woran sich eine neue Auswertung lohnt; Messwerte zählen je Stunde einmal."""
    schalter = {art: m and m["erreicht"] for art, m in (lager.get("schalter") or {}).items()}
    stunden = [zeit[:13] for zeit, _ in lager.get("gemessen") or []]
    eintragungen = len(lager.get("lieferungen") or [])
    hinweis = lager.get(FREMD), lager.get(OHNE_VOLL)
    return schalter, stunden, lager.get("max"), eintragungen, lager.get(VOLL), hinweis


def ohne_entfernte(lager: dict[str, Any], zuordnung: dict[str, Any]) -> dict[str, Any]:
    """Was ein nicht mehr zugeordneter Sensor oder ein überholtes „Max“ hinterließ, streichen."""
    neu = dict(brennstoff.gueltig(lager))
    if not zuordnung.get(MESSWERT):
        for feld in ("gemessen", "gemessen_bis", MERKER, FREMD, OHNE_VOLL):
            neu.pop(feld, None)
    schalter = {a: m for a, m in (neu.pop("schalter", None) or {}).items() if zuordnung.get(a)}
    if schalter:
        neu["schalter"] = schalter
    neu.pop(VOLL, None)
    if zuordnung.get(VOLL):
        neu[VOLL] = zuordnung[VOLL]
    return neu


class Lagerbeobachter:
    """Die Sensoren einer Steuerung; `sammler` gibt Archiv, Optionen und Speicherweg."""

    def __init__(self, sammler: Any) -> None:
        self._sammler = sammler
        self._hass = sammler.hass
        self._start = dt_util.now()
        self._ende: Callable[[], None] | None = None
        # Je messender Entität, ab wann ihre Meldungen zählen; `None` heißt ab sofort.
        self._ab: dict[str, datetime | None] = {}

    def _zuordnungen(self) -> dict[str, dict[str, Any]]:
        return je_kessel(getattr(self._sammler.entry, "options", None), self._sammler.host)

    def starten(self) -> None:
        """Den messenden Sensoren zuhören, auch nach einer neuen Zuordnung; Schalter liest der Takt."""
        self.beenden()
        messend = [z[MESSWERT] for z in self._zuordnungen().values() if z.get(MESSWERT)]
        if messend:
            self._ende = async_track_state_change_event(self._hass, messend, self._gemeldet)
        self.auswerten()

    def beenden(self) -> None:
        if self._ende is not None:
            self._ende()
            self._ende = None

    @callback
    def _gemeldet(self, ereignis: Event[EventStateChangedData]) -> None:
        if ereignis.data["new_state"] is None:
            self._ab.pop(ereignis.data["entity_id"], None)
        elif self.auswerten():
            self._sammler.speichern()
            self._sammler.aktualisieren()

    def auswerten(self) -> bool:
        """Jeden Sensor in sein Lager rechnen; ob sich eine neue Auswertung lohnt."""
        archiv, coordinator = self._sammler.archiv, self._sammler.coordinator
        zuordnungen, lohnt = self._zuordnungen(), False
        for ziel in brennstofflauf.kesselziele(coordinator):
            eigen, zuordnung = archiv.lager(ziel.prefix), zuordnungen.get(ziel.prefix) or {}
            if not zuordnung and ohne_entfernte(eigen, {}) == eigen:
                continue
            if brennstofflauf.brennstoff_unbekannt(coordinator, archiv, ziel):
                # Ohne Brennstoff steht die Lagereinheit nicht fest.
                continue
            vorgabe = brennstofflauf.vorgabe_mit_stand(coordinator, archiv, ziel)
            lager = ohne_entfernte(vorgabe | eigen, zuordnung)
            if zuordnung.get(MESSWERT):
                lager = self._messen(lager, zuordnung)
            for art in SCHALTER:
                if zuordnung.get(art):
                    lager = self._schalten(lager, zuordnung, art, ziel.prefix)
            brennstofflauf.ablegen(archiv, ziel.prefix, vorgabe, lager)
            lohnt |= _abdruck(vorgabe | eigen) != _abdruck(lager)
        return lohnt

    def _kennung(self, entitaet: str) -> str:
        """Die Kennung im Register; sie bleibt, wenn der Nutzer die Entität umbenennt."""
        eintrag = er.async_get(self._hass).async_get(entitaet)
        return eintrag.id if eintrag else entitaet

    def _schalten(
        self, lager: dict[str, Any], zuordnung: dict[str, Any], art: str, prefix: str
    ) -> dict[str, Any]:
        entitaet, richtung = zuordnung[art], zuordnung.get(sinn(art))
        stand = zuordnung.get("min_bestand" if art == MIN else VOLL)
        zustand = self._hass.states.get(entitaet)
        erreicht = lagersensor.erreicht(zustand.state if zustand else None, richtung != AUS)
        if zustand is None or erreicht is None or stand is None:
            return lager
        return brennstoff.schalter_werten(
            lager,
            art,
            erreicht,
            f"{self._kennung(entitaet)}:{richtung}",
            dt_util.as_local(max(zustand.last_changed, self._start)),
            dt_util.now(),
            stand,
            lambda: brennstofflauf.verbrauch_roh(
                self._sammler.archiv, prefix, lager, dt_util.now().date()
            ),
        )

    def _messen(self, lager: dict[str, Any], zuordnung: dict[str, Any]) -> dict[str, Any]:
        entitaet, voll = zuordnung[MESSWERT], zuordnung.get(VOLL)
        zustand = self._hass.states.get(entitaet)
        if zustand is None or zustand.state in lagersensor.OHNE_WERT:
            return lager
        einheit = zustand.attributes.get("unit_of_measurement")
        lager = {k: v for k, v in lager.items() if k not in (FREMD, OHNE_VOLL)}
        if not lagersensor.einheit_passt(einheit, lager["art"]):
            return lager | {FREMD: True}
        if einheit == "%" and not voll:
            return lager | {OHNE_VOLL: True}
        quelle = {"entitaet": self._kennung(entitaet), "voll": voll}
        merker = lager.get(MERKER) or {}
        if bekannt := {k: merker.get(k) for k in quelle} == quelle:
            if not self._zaehlt(entitaet, zustand, merker["wert"]):
                return lager
        else:
            # Werte eines anderen Sensors oder zu einem anderen vollen Bestand passen nicht in die Reihe.
            lager = {k: v for k, v in lager.items() if k != "gemessen"}
        wert = lagersensor.umrechnen(zustand.state, einheit, lager["art"], voll)
        if wert is None:
            return lager
        if not bekannt:
            self._ab[entitaet] = None
        zeit = dt_util.as_local(zustand.last_reported)
        return lagersensor.messen(lager, wert, zeit) | {MERKER: quelle | {"wert": zustand.state}}

    def _zaehlt(self, entitaet: str, zustand: State, letzter: str) -> bool:
        """Ob die Meldung eine Messung ist: Nach einem Neustart stellt Home Assistant alte Werte neu her.

        Der erste Wert zählt nicht, wenn er dem letzten bekannten gleicht; die nächste Meldung zählt.
        """
        if entitaet not in self._ab:
            self._ab[entitaet] = zustand.last_reported if zustand.state == letzter else None
        ab = self._ab[entitaet]
        return ab is None or zustand.last_reported > ab
