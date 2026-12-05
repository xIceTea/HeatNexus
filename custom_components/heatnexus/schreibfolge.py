"""Was auf ein Schreiben folgt: den Wert sofort zeigen, ihn und seine Gruppe gezielt nachlesen.

Jeder Schreibvorgang des Clients kommt hier an, gleich wer schreibt. Gelesen wird nur, was im
Abruf steht, und nur, wenn das Schreiben an der Anlage etwas ändert.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING

from .const import DOMAIN, NACHFASS_ANZAHL, NACHFASS_INTERVALL

if TYPE_CHECKING:
    from .coordinator import WindhagerDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

# Wiederholt ein Takt binnen dieser Zeit dasselbe Schreiben, wird nicht erneut nachgelesen.
WIEDERHOLUNG_S = 300


class Schreibfolge:
    """Zeigt geschriebene Werte einer Anlage sofort und liest sie samt Gruppe nach."""

    def __init__(self, coordinator: WindhagerDataUpdateCoordinator) -> None:
        """Hängt sich an jeden Schreibvorgang des Clients."""
        self._coordinator = coordinator
        # Adresse -> geschriebener Wert und was die Anlage davor meldete.
        self._nachzulesen: dict[str, tuple[str, str | None]] = {}
        self._mitzulesen: set[str] = set()
        # Adresse -> geschriebener Wert, was die Anlage darauf meldete, und wann.
        self._beantwortet: dict[str, tuple[str, str | None, float]] = {}
        self._lauf: asyncio.Task | None = None
        coordinator.client.nach_dem_schreiben = self.geschrieben

    def geschrieben(self, oid: str, wert: str) -> None:
        """Ein Fehler hier macht aus dem gelungenen Schreiben keinen gescheiterten Auftrag."""
        try:
            self._vormerken(oid, wert)
        except Exception:
            _LOGGER.exception("Nachlesen nach dem Schreiben auf %s nicht vorbereitet", oid)

    def _vormerken(self, oid: str, wert: str) -> None:
        k = self._coordinator
        im_abruf = oid in k.client.abrufplan
        stand = k.client.gemeldeter_wert(oid)
        # Führt die Anlage den Wert schon oder wiederholt ein Takt das Schreiben, kostet es keine Lesung.
        if k.client.gemeldet(oid, wert) or (
            stand is not None and self._wiederholt(oid, wert, stand)
        ):
            self._nachzulesen.pop(oid, None)
        else:
            self._mitzulesen |= k.client.mitzulesen(oid)
            if im_abruf:
                self._nachzulesen[oid] = (wert, stand)
            else:
                self._beantwortet[oid] = (wert, stand, time.monotonic())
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
        offen = self._nachzulesen or self._mitzulesen
        if not offen or (self._lauf is not None and not self._lauf.done()):
            return
        k = self._coordinator
        self._lauf = k.config_entry.async_create_background_task(
            k.hass, self._nachlesen(), name=f"{DOMAIN}_schreibfolge_{k.host}"
        )

    async def _nachlesen(self) -> None:
        """Eben Geschriebenes lesen, bis die Anlage darauf antwortet; die Gruppe dabei einmal mit.

        Was sie nicht bestätigt, liest der nächste Durchlauf noch einmal, gleich welcher Klasse.
        """
        gelesen: set[tuple[str, tuple[str, str | None]]] = set()
        weiter = False
        try:
            for _ in range(NACHFASS_ANZAHL):
                await asyncio.sleep(NACHFASS_INTERVALL)
                eigene = self._noch_offen()
                nachbarn, self._mitzulesen = self._mitzulesen - eigene.keys(), set()
                adressen = sorted(eigene.keys() | nachbarn)
                if not adressen or await self._coordinator.werte_nachlesen(adressen) is None:
                    return
                gelesen |= set(eigene.items())
                for oid, auftrag in eigene.items():
                    if self._nachzulesen.get(oid) == auftrag:
                        self._antwort_pruefen(oid, *auftrag)
                if not self._nachzulesen and not self._mitzulesen:
                    return
            weiter = True
        finally:
            self._lauf_beenden(gelesen if weiter else None)

    def _noch_offen(self) -> dict[str, tuple[str, str | None]]:
        """Die offenen Aufträge; was ein anderer Leser schon bestätigt sah, kostet keine Lesung."""
        client = self._coordinator.client
        for oid, (wert, _) in list(self._nachzulesen.items()):
            if client.gemeldet(oid, wert):
                del self._nachzulesen[oid]
        return dict(self._nachzulesen)

    def _lauf_beenden(self, gelesen: set[tuple[str, tuple[str, str | None]]] | None) -> None:
        """Abschließen, was gelesen ist; der Rest liest der nächste Durchlauf.

        Nach allen Runden bekommt, was während der letzten geschrieben wurde, einen eigenen Lauf.
        """
        for oid, auftrag in list(self._nachzulesen.items()):
            if gelesen is None or (oid, auftrag) in gelesen:
                self._abschliessen(oid)
        if gelesen is not None and (self._nachzulesen or self._mitzulesen):
            self._lauf = None
            self._lauf_sichern()
            return
        self._coordinator.client.nachholen(self._mitzulesen)
        self._mitzulesen.clear()

    def _antwort_pruefen(self, oid: str, wert: str, vorher: str | None) -> None:
        """Erledigt ist, was die Anlage meldet oder auf ihre Weise übernommen hat."""
        client = self._coordinator.client
        if client.gemeldet(oid, wert):
            del self._nachzulesen[oid]
        elif vorher is not None and client.gemeldeter_wert(oid) != vorher:
            self._abschliessen(oid)

    def _abschliessen(self, oid: str) -> None:
        """Ohne Bestätigung beenden: die Antwort merken, der nächste Durchlauf liest noch einmal."""
        client = self._coordinator.client
        wert, _ = self._nachzulesen.pop(oid)
        self._beantwortet[oid] = (wert, client.gemeldeter_wert(oid), time.monotonic())
        client.nachholen([oid])
