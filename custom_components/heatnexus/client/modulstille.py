"""Module am Bus, die nicht mehr antworten, während die Steuerung selbst erreichbar ist."""

from __future__ import annotations

from collections.abc import Iterable
import time

# Erst so viele Durchläufe ohne jede Antwort und so viele Sekunden seit der ersten erfolglosen Lesung.
STILLE_LAEUFE = 3
STILLE_FRIST_S = 15 * 60

# Modul und Leseweg: Über Modbus kann es antworten, während HTTP keinen Wert bekommt.
type Weg = tuple[str, bool]


def knoten_aus_oid(oid: str) -> str:
    """Die Knotennummer aus `/1/<Knoten>/…`."""
    teile = str(oid).split("/")
    return teile[2] if len(teile) > 2 else ""


class Modulstille:
    """Führt je Modul und Leseweg die erste erfolglose Lesung und die Zahl der Durchläufe seitdem."""

    def __init__(self) -> None:
        self._still: dict[Weg, tuple[float, int]] = {}
        self._beantwortet: set[Weg] = set()

    def antwort(self, weg: Weg) -> None:
        """Eine Antwort beendet die Stille."""
        self._still.pop(weg, None)
        self._beantwortet.add(weg)

    def durchlauf(self, erfolglos: Iterable[Weg]) -> None:
        """Einen Durchlauf zählen; wer seit dem letzten geantwortet hat, ist nicht still."""
        jetzt = time.monotonic()
        offen, self._beantwortet = set(erfolglos) - self._beantwortet, set()
        for weg in offen:
            seit, laeufe = self._still.get(weg, (jetzt, 0))
            self._still[weg] = (seit, laeufe + 1)

    def nur_diese(self, wege: set[Weg]) -> None:
        """Vergessen, was der Abrufplan nicht mehr liest; wechselt nur der Leseweg, zieht der Stand mit um."""
        still = {weg: stand for weg, stand in self._still.items() if weg in wege}
        for (knoten, modbus), stand in self._still.items():
            neu = (knoten, not modbus)
            if (knoten, modbus) not in wege and neu in wege - self._beantwortet:
                still.setdefault(neu, stand)
        self._still = still

    def offen(self, weg: Weg) -> bool:
        """Ob seit der letzten Antwort eine Lesung scheiterte; stumm ist das Modul damit noch nicht."""
        return weg in self._still

    def stumm(self, weg: Weg) -> bool:
        """Ob das Modul auf diesem Weg als stumm gilt."""
        if (stand := self._still.get(weg)) is None:
            return False
        seit, laeufe = stand
        return laeufe >= STILLE_LAEUFE and time.monotonic() - seit >= STILLE_FRIST_S

    def stumme_knoten(self) -> set[str]:
        """Die Knotennummern mit mindestens einem stummen Weg."""
        return {weg[0] for weg in self._still if self.stumm(weg)}

    def offene_knoten(self) -> set[str]:
        """Die Knotennummern, von denen zuletzt nichts kam."""
        return {knoten for knoten, _ in self._still}

    def probe(self, weg: Weg, adressen: list[str]) -> str:
        """Eine Adresse, mit der ein schweigendes Modul je Durchlauf gefragt wird, reihum gewählt."""
        return adressen[self._still[weg][1] % len(adressen)]
