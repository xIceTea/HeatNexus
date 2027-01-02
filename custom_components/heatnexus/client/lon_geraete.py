"""Geräte am LON-Bus suchen und ihre Funktionen lesen; daraus entsteht die Antwort auf `/1`."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
import logging

from ..exceptions import CannotConnect, mit_text
from ..geraete import geraeteklasse
from . import lon_apdu
from .lon_fehler import LON_KEINE_GERAETE, KeineAntwort
from .lon_leitung import Bridge, Knoten

_LOGGER = logging.getLogger(__name__)

_FUNKTIONSLISTE = "4/1"
_FUNKTIONSNAME = "4/5"
# Funktionstypen, die auch die Steuerung nennt; die übrigen Kessel erkennt HeatNexus an den Datenpunkten.
_FCT_JE_KLASSE = {"1409": 10}


class LonGeraeteMixin:
    """Der Gerätebestand hinter der Bridge; was er vom Client braucht, steht darunter."""

    host: str
    bridge: Bridge
    knoten: list[dict]
    _ebenen_je_funktion: dict[str, dict[int, int]]
    _decode: Callable[[bytes], str]
    _bloecke_lesen: Callable[..., Awaitable[bytes]]

    async def _struktur_holen(self) -> list[dict]:
        if not self.knoten:
            await self.neu_suchen()
        return self.knoten

    async def neu_suchen(self) -> list[dict]:
        """Geräte am Bus suchen und ihre Funktionen lesen; ein bekanntes, stummes Gerät bleibt."""
        gefunden = await self.bridge.suchen()
        neu = [await self._knoten_lesen(knoten) for knoten in gefunden]
        self.knoten = knoten_vereinen(self.knoten, neu)
        if not self.knoten:
            raise mit_text(CannotConnect, LON_KEINE_GERAETE, anlage=self.host)
        self._ebenen_je_funktion.clear()
        return self.knoten

    async def _knoten_lesen(self, knoten: Knoten) -> dict:
        klasse = geraeteklasse(knoten.programm_id)
        if lon_apdu.ist_dap_klasse(klasse):
            typ = _FCT_JE_KLASSE.get(klasse or "")
            funktionen = [] if typ is None else [{"fctId": 0, "fctType": typ, "lock": False}]
        else:
            funktionen = await self._funktionen_lesen(knoten.nummer)
        return {
            "nodeId": knoten.nummer,
            "neuronId": knoten.neuron_id,
            "programId": knoten.programm_id,
            "name": "",
            "functions": funktionen,
        }

    async def _funktionen_lesen(self, knoten: int) -> list[dict]:
        """Funktionen eines Moduls samt Namen; schweigt es auch beim zweiten Mal, hat es keine."""
        for _ in range(2):
            try:
                roh = await self._bloecke_lesen(knoten, 0, _FUNKTIONSLISTE, lon_apdu.FUNKTIONSLISTE)
                break
            except lon_apdu.NichtVorhanden:
                return []
            except (KeineAntwort, lon_apdu.LonFehler) as fehler:
                _LOGGER.debug("Funktionen von Knoten %s nicht lesbar: %s", knoten, fehler)
        else:
            return []
        funktionen = lon_apdu.funktionen_aus(roh)
        for funktion in funktionen:
            if not funktion["lock"]:
                name = await self._funktionsname(knoten, funktion["fctId"])
                # Ohne Antwort fehlt der Name, und `knoten_vereinen` nimmt den bekannten.
                funktion |= {} if name is None else {"name": name}
        return funktionen

    async def _funktionsname(self, knoten: int, fct: int) -> str | None:
        try:
            return lon_apdu.text_aus(
                await self._bloecke_lesen(knoten, fct, _FUNKTIONSNAME, lon_apdu.TEXT), self._decode
            )
        except (KeineAntwort, lon_apdu.LonFehler) as fehler:
            _LOGGER.debug("Name der Funktion %s/%s nicht lesbar: %s", knoten, fct, fehler)
            return None

    def _klasse(self, knoten: int) -> str | None:
        eintrag = next((k for k in self.knoten if k["nodeId"] == knoten), None)
        return geraeteklasse(eintrag["programId"]) if eintrag else None

    def _kesselklasse(self, knoten: int) -> str | None:
        """Die Geräteklasse, wenn der Knoten ein Kessel mit Datenpunktnummern ist."""
        klasse = self._klasse(knoten)
        return klasse if lon_apdu.ist_dap_klasse(klasse) else None

    def _funktion_vorhanden(self, knoten: int, fct: int) -> bool:
        if self._kesselklasse(knoten):
            return fct == 0
        return any(
            f["fctId"] == fct for k in self.knoten if k["nodeId"] == knoten for f in k["functions"]
        )


def knoten_vereinen(bekannt: Iterable[dict], gefunden: Iterable[dict]) -> list[dict]:
    """Neue Suche über den alten Stand legen; ein bekanntes Gerät ohne Antwort bleibt stehen."""
    je_neuron = {k["neuronId"]: k for k in bekannt}
    neu = {k["neuronId"]: k for k in gefunden}
    belegt = {k["nodeId"] for k in neu.values()}
    # Sitzt inzwischen ein anderes Gerät auf der Adresse, wurde das alte getauscht.
    alt = {n: k for n, k in je_neuron.items() if n not in neu and k["nodeId"] not in belegt}
    for neuron, knoten in neu.items():
        vorher = je_neuron.get(neuron, {}).get("functions", [])
        namen = {f["fctId"]: f["name"] for f in vorher}
        knoten["functions"] = [
            {"name": namen.get(f["fctId"], ""), **f} for f in knoten["functions"] or vorher
        ]
    return sorted([*alt.values(), *neu.values()], key=lambda k: k["nodeId"])
