"""Antworten vom LON-Bus für kurze Zeit behalten: Der erste Abruf fragt nicht erneut, was das Einlesen holte."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
import time

from .lon_apdu import ohne_laufnummer

# So lange übernimmt der nächste Abruf eine Antwort aus dem Einlesen.
HALTBAR_S = 180
# Wer gerade liest. Ein Knopfdruck daneben gehört zu keinem Durchgang und bekommt nur frische Werte.
_EINLESEN, _ABRUF = "einlesen", "abruf"
_DURCHGANG: ContextVar[str | None] = ContextVar("heatnexus_lon_durchgang", default=None)


@contextmanager
def _durchgang(art: str) -> Iterator[None]:
    marke = _DURCHGANG.set(art)
    try:
        yield
    finally:
        _DURCHGANG.reset(marke)


class Antwortspeicher:
    """Geprüfte Nutzdaten je Knoten und Anfrage; `None` heißt, das Gerät kennt den Punkt nicht."""

    def __init__(self) -> None:
        self._antworten: dict[tuple[int, bytes], tuple[float, bytes | None]] = {}
        self._genommen: set[tuple[int, bytes]] = set()
        # Im laufenden Abruf übernommene Antworten.
        self.uebernommen = 0

    @contextmanager
    def einlesen(self) -> Iterator[None]:
        """Ein Einlesen beginnt ohne alte Antworten."""
        self._antworten.clear()
        with _durchgang(_EINLESEN):
            yield

    @contextmanager
    def abruf(self) -> Iterator[None]:
        """Ein Abruf vergisst am Ende, wonach er gefragt hat; der nächste liest neu."""
        self.uebernommen = 0
        try:
            with _durchgang(_ABRUF):
                yield
        finally:
            for schluessel in self._genommen:
                self._antworten.pop(schluessel, None)
            self._genommen.clear()

    def holen(self, knoten: int, anfrage: bytes, *, frisch: bool = False) -> bytes | None:
        """Die gemerkte Antwort; ohne eine gültige `LookupError`, und der alte Stand ist verworfen."""
        schluessel = (knoten, ohne_laufnummer(anfrage))
        durchgang = _DURCHGANG.get()
        if durchgang == _ABRUF:
            self._genommen.add(schluessel)
        gelesen, daten = self._antworten.get(schluessel, (float("-inf"), None))
        if frisch or not durchgang or time.monotonic() - gelesen > HALTBAR_S:
            self._antworten.pop(schluessel, None)
            raise LookupError(knoten)
        self.uebernommen += durchgang == _ABRUF
        return daten

    def merken(self, knoten: int, anfrage: bytes, daten: bytes | None) -> None:
        """Nur Antworten aus einem Durchgang; alles andere liest ohnehin neu."""
        if _DURCHGANG.get():
            self._antworten[knoten, ohne_laufnummer(anfrage)] = (time.monotonic(), daten)
