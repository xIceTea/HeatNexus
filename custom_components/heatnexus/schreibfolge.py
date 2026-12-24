"""Was auf ein Schreiben folgt: den Wert sofort zeigen, ihn und seine Folgewerte gezielt nachlesen.

Jeder Schreibvorgang des Clients kommt hier an, gleich wer schreibt. Gelesen wird nur, was im
Abruf steht, und nur, wenn das Schreiben an der Anlage etwas ändert.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING, Any

from homeassistant.helpers.dispatcher import async_dispatcher_send

from .client.gemeinsam import gnmn_aus_oid
from .const import (
    BEFEHLSADRESSEN,
    DOMAIN,
    NACHFASS_ANZAHL,
    NACHFASS_INTERVALL,
    SIGNAL_ZAEHLER_NACHGETRAGEN,
)

if TYPE_CHECKING:
    from .coordinator import WindhagerDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

# Wiederholt ein Takt binnen dieser Zeit dasselbe Schreiben, wird nicht erneut nachgelesen.
WIEDERHOLUNG_S = 300


class Schreibfolge:
    """Zeigt geschriebene Werte einer Anlage sofort und liest sie samt Folgewerten nach."""

    def __init__(self, coordinator: WindhagerDataUpdateCoordinator) -> None:
        """Hängt sich an jeden Schreibvorgang des Clients."""
        self._coordinator = coordinator
        # Adresse -> geschriebener Wert (None bei Folgewert und Gruppe), Stand davor, schon gelesen.
        self._nachzulesen: dict[str, tuple[str | None, str | None, bool]] = {}
        # Adresse -> geschriebener Wert, was die Anlage darauf meldete, und wann.
        self._beantwortet: dict[str, tuple[str, str | None, float]] = {}
        self._lauf: asyncio.Task | None = None
        coordinator.client.nach_dem_schreiben = self.geschrieben
        coordinator.client.nach_dem_nachtrag = self.nachgetragen

    def nachgetragen(self, oid: str, sprung: float, wert: str, kontext: Any, spaet: bool) -> None:
        """Wer Stände des Zählers speichert, verschiebt sie um den Sprung; der Nachtrag gilt trotzdem.

        Danach zeigt die Anzeige den neuen Stand, sonst gälte der alte als Neubeginn des Zählers.
        """
        try:
            k = self._coordinator
            async_dispatcher_send(
                k.hass, SIGNAL_ZAEHLER_NACHGETRAGEN, k, oid, sprung, wert, kontext, spaet
            )
            werte = (k.data or {}).get("oids")
            if werte is not None and oid in werte and werte[oid] != wert:
                werte[oid] = wert
                k.async_update_listeners()
        except Exception:
            _LOGGER.exception("Gespeicherte Stände zu %s nicht verschoben", oid)

    def geschrieben(self, oid: str, wert: str) -> None:
        """Ein Fehler hier macht aus dem gelungenen Schreiben keinen gescheiterten Auftrag."""
        try:
            self._vormerken(oid, wert)
        except Exception:
            _LOGGER.exception("Nachlesen nach dem Schreiben auf %s nicht vorbereitet", oid)

    def _vormerken(self, oid: str, wert: str) -> None:
        k, client = self._coordinator, self._coordinator.client
        im_abruf = oid in client.abrufplan
        stand = client.gemeldeter_wert(oid)
        # Führt die Anlage den Wert schon oder wiederholt ein Takt das Schreiben, kostet es keine Lesung.
        gilt_schon = client.gemeldet(oid, wert) and gnmn_aus_oid(oid) not in BEFEHLSADRESSEN
        if gilt_schon or (stand is not None and self._wiederholt(oid, wert, stand)):
            self._nachzulesen.pop(oid, None)
        else:
            gruppe, folgen = client.mitzulesen(oid, wert)
            # Ein Folgewert ist beantwortet, sobald er sich bewegt; die Gruppe mit der ersten Lesung.
            for folge in folgen:
                self._nachzulesen.setdefault(folge, (None, client.gemeldeter_wert(folge), False))
            for nachbar in gruppe:
                self._nachzulesen.setdefault(nachbar, (None, None, False))
            if im_abruf:
                self._nachzulesen[oid] = (wert, stand, False)
            self._lauf_sichern()
        werte = k.data.setdefault("oids", {}) if im_abruf and k.data is not None else None
        # Die Zuhörer erfahren nur einen Wert, den die Anzeige noch nicht zeigt.
        if werte is not None and werte.get(oid) != wert:
            werte[oid] = wert
            k.async_update_listeners()

    def _wiederholt(self, oid: str, wert: str, stand: str | None) -> bool:
        """Ob dasselbe Schreiben eben schon beantwortet ist; jede Wiederholung hält das frisch."""
        bekannt, jetzt = self._beantwortet.get(oid), time.monotonic()
        if not bekannt or bekannt[:2] != (wert, stand) or jetzt - bekannt[2] > WIEDERHOLUNG_S:
            return False
        self._beantwortet[oid] = (wert, stand, jetzt)
        return True

    def _lauf_sichern(self) -> None:
        """Eine Aufgabe des Eintrags liest nach; beim Entladen bricht Home Assistant sie ab."""
        if not self._nachzulesen or (self._lauf is not None and not self._lauf.done()):
            return
        k = self._coordinator
        self._lauf = k.config_entry.async_create_background_task(
            k.hass, self._nachlesen(), name=f"{DOMAIN}_schreibfolge_{k.host}"
        )

    async def _nachlesen(self) -> None:
        """Lesen, bis die Anlage auf jedes Schreiben antwortet; den Rest liest der nächste Durchlauf."""
        alle_runden = False
        try:
            for _ in range(NACHFASS_ANZAHL):
                await asyncio.sleep(NACHFASS_INTERVALL)
                self._antworten_pruefen()
                offen = dict(self._nachzulesen)
                if not offen or await self._coordinator.werte_nachlesen(sorted(offen)) is None:
                    return
                for oid, (wert, vorher, _) in offen.items():
                    if self._nachzulesen.get(oid) == offen[oid]:
                        self._nachzulesen[oid] = (wert, vorher, True)
            self._antworten_pruefen()
            alle_runden = True
        finally:
            self._lauf_beenden(alle_runden)

    def _antworten_pruefen(self) -> None:
        """Erledigt ist, was die Anlage meldet oder sichtbar übernommen hat, gleich wer es las."""
        client = self._coordinator.client
        for oid, (wert, vorher, gelesen) in list(self._nachzulesen.items()):
            if wert is not None and client.gemeldet(oid, wert):
                del self._nachzulesen[oid]
            elif (vorher is None and gelesen and wert is None) or (
                vorher is not None and client.gemeldeter_wert(oid) != vorher
            ):
                self._abschliessen(oid, nachholen=False)

    def _lauf_beenden(self, alle_runden: bool) -> None:
        """Abschließen, was gelesen ist; was während der letzten Runde dazukam, bekommt einen Lauf.

        Ein abgebrochener Lauf gibt alles Offene dem nächsten Durchlauf.
        """
        for oid, (wert, _, gelesen) in list(self._nachzulesen.items()):
            if not alle_runden or gelesen:
                self._abschliessen(oid, nachholen=wert is not None or not gelesen)
        if self._nachzulesen:
            self._lauf = None
            self._lauf_sichern()

    def _abschliessen(self, oid: str, nachholen: bool) -> None:
        """Den Eintrag beenden; die Antwort auf ein Schreiben bleibt für Wiederholungen gemerkt."""
        client = self._coordinator.client
        wert, _, _ = self._nachzulesen.pop(oid)
        if wert is not None:
            self._beantwortet[oid] = (wert, client.gemeldeter_wert(oid), time.monotonic())
        if nachholen:
            client.nachholen([oid])
