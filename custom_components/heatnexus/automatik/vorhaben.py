"""Ein Eingriff, den die Steuerung nicht angenommen hat.

Was geplant ist, warum es nicht an der Steuerung steht und welcher eigene Eingriff dort weiter gilt.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from ..texte import Woerterbuch, fuellen
from .quellen import ortszeit
from .regel import Entscheidung, Gedaechtnis, Zustand, kurz, zustand_aus
from .steller import Hindernis

GRUENDE = ("auswahl", "budget", "ohne_antwort", "abgelehnt")
_VERSUCHT = ("ohne_antwort", "abgelehnt")
_GILT = {
    Zustand.SONNENTAG: "An der Steuerung gilt weiter: Sonnentag, {soll}\u202f°C bis {zeit}.",
    Zustand.HEIZPAUSE: "An der Steuerung gilt weiter: Heizpause, {soll}\u202f°C bis {zeit}.",
    Zustand.ABWESEND: "An der Steuerung gilt weiter: Abwesend, {soll}\u202f°C bis {zeit}.",
    Zustand.HEIZKURVE: "An der Steuerung gilt weiter: Heizkurve, {soll}\u202f°C bis {zeit}.",
    Zustand.NUR_WW: "An der Steuerung gilt weiter: Nur Warmwasser.",
}
BEENDEN = "Eigene Vorgabe beenden."


@dataclass(frozen=True)
class Vorhaben:
    """Eine Entscheidung mit dem Grund, aus dem sie nicht an der Steuerung steht."""

    hindernis: Hindernis
    text: str
    zustand: str
    arten: tuple[str, ...] = ()

    @classmethod
    def aus(cls, e: Entscheidung, hindernis: Hindernis) -> Vorhaben:
        return cls(hindernis, e.begruendung, e.zustand.value, _arten(e))

    def gleicht(self, e: Entscheidung) -> bool:
        """Ob die Regel noch denselben Eingriff will; Sollwert und Dauer dürfen sich ändern."""
        return self.zustand == e.zustand.value and self.arten == _arten(e)

    def weiter(
        self, e: Entscheidung, hindernis: Hindernis | None, naechster: datetime
    ) -> Vorhaben | None:
        """Dasselbe Vorhaben, während die Regel neu zählt; `naechster` ist der Lauf, der wieder schreibt."""
        if hindernis is None:
            # Ein Versuch steht noch aus; Budget und Betriebswahl halten ihn nicht mehr auf.
            if self.hindernis.grund not in _VERSUCHT:
                return None
            hindernis = self.hindernis
        if hindernis.grund in _VERSUCHT:
            ab = naechster if hindernis.ab is None else max(hindernis.ab, naechster)
            hindernis = Hindernis(hindernis.grund, ab)
        return Vorhaben.aus(e, hindernis)

    def als_dict(self) -> dict[str, Any]:
        ab = self.hindernis.ab
        return {
            "grund": self.hindernis.grund,
            "ab": ab.isoformat() if ab else None,
            "text": self.text,
            "zustand": self.zustand,
            "arten": list(self.arten),
        }


def _arten(e: Entscheidung) -> tuple[str, ...]:
    return tuple(aktion.art for aktion in e.aktionen)


def aus_dict(roh: Any) -> Vorhaben | None:
    """Aus dem Store; ein älterer Stand ohne Eintrag und Unlesbares ergeben keines."""
    if not isinstance(roh, Mapping) or roh.get("grund") not in GRUENDE:
        return None
    text, zustand, arten = roh.get("text"), roh.get("zustand"), roh.get("arten")
    if not isinstance(text, str) or not isinstance(zustand, str) or not isinstance(arten, list):
        return None
    hindernis = Hindernis(roh["grund"], ortszeit(roh.get("ab")))
    return Vorhaben(hindernis, text, zustand, tuple(map(str, arten)))


def gilt(laufzeit: Any) -> Zustand | None:
    """Der eigene Eingriff, der neben einem gescheiterten Vorhaben noch an der Steuerung läuft."""
    if laufzeit.vorhaben is None:
        return None
    zustand = zustand_aus(laufzeit.gedaechtnis, dt_util.now())
    return zustand if zustand in _GILT else None


def _geltend(laufzeit: Any) -> Zustand | None:
    """Der Zustand für die Marke; eine Pause bleibt eine Pause, auch wenn die eigene Vorgabe noch läuft."""
    return Zustand.PAUSIERT if laufzeit.zustand is Zustand.PAUSIERT else gilt(laufzeit)


def _gilt_text(zustand: Zustand, g: Gedaechtnis) -> str:
    soll = "–" if g.absenkung_soll is None else f"{g.absenkung_soll:.1f}".replace(".", ",")
    zeit = "" if g.absenkung_bis is None else f"{dt_util.as_local(g.absenkung_bis):%H:%M}"
    return fuellen(_GILT[zustand], soll=soll, zeit=zeit)


def begruendung(laufzeit: Any, t: Woerterbuch) -> str:
    """Die Begründung für die Anzeige: was gilt, dann das Geplante, das nicht an der Steuerung steht."""
    if (vorhaben := laufzeit.vorhaben) is None:
        return t.satz(laufzeit.begruendung)
    # Eine Pause gilt auch dann, wenn das Ende der eigenen Vorgabe scheitert.
    teile = [laufzeit.begruendung] if laufzeit.zustand is Zustand.PAUSIERT else []
    if (zustand := gilt(laufzeit)) is not None:
        teile.append(_gilt_text(zustand, laufzeit.gedaechtnis))
    geplant = fuellen(t("Geplant: {grund}"), grund=t.satz(vorhaben.text))
    return " ".join([*map(t.satz, teile), geplant])


def kurztext(laufzeit: Any) -> str | None:
    """Der Zustand in wenigen Worten; Ausfall und nicht geschriebener Eingriff gehen dem Zustand vor."""
    if laufzeit.aktiv and laufzeit.stumm:
        return "Wartet auf die Steuerung"
    if laufzeit.vorhaben is None:
        return kurz(laufzeit.zustand, laufzeit.gedaechtnis, laufzeit.pausiert_bis)
    if (zustand := _geltend(laufzeit)) is None:
        return "Nicht geschrieben"
    return kurz(zustand, laufzeit.gedaechtnis, laufzeit.pausiert_bis)


def fuer_panel(laufzeit: Any) -> dict[str, Any] | None:
    """Grund und nächster Versuch für das Panel, dazu der Eingriff, der so lange weiter gilt."""
    if (vorhaben := laufzeit.vorhaben) is None:
        return None
    ab, zustand = vorhaben.hindernis.ab, _geltend(laufzeit)
    return {
        "grund": vorhaben.hindernis.grund,
        "ab": ab.isoformat() if ab else None,
        "gilt": zustand.value if zustand else None,
    }
