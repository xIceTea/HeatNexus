"""Wer die Wärme eines Brennerlaufs anforderte: Puffer, Warmwasser, Heizkreis, Kaminkehrer oder Handbetrieb."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ..automatik.regel import WW_LADUNG

HANDBETRIEB = 8
KAMINKEHRER = 9
# `2/9` Betriebsart am Puffermodul: Brenner EIN.
BRENNER_EIN = 13
# `37/10` min. Wärmeanforderung ab Werk; darunter zählt die Steuerung einen Sollwert als „kein Bedarf“.
BEDARF_C = 10.0
# Größter Wert von `5/0` Hysterese Ein; er gilt, solange die Hysterese nicht gelesen ist.
HYSTERESE_MAX_K = 20.0


@dataclass(frozen=True)
class Puffer:
    """Ein Puffermodul; `None` heißt: nicht frisch gelesen."""

    # `1/100` Brenner, der Anforderungsausgang des Moduls.
    brenner: float | None = None
    betriebsart: float | None = None


@dataclass(frozen=True)
class Verbraucher:
    """Ein Heizkreis oder Warmwassermodul; `None` heißt: nicht frisch gelesen."""

    vorlauf_soll: float | None = None
    betriebsart: float | None = None
    ladepumpe: float | None = None
    ww_ist: float | None = None
    ww_soll: float | None = None
    ww_hysterese: float | None = None
    # Ob der Abruf des Moduls überhaupt ein Signal zum Warmwasser führt.
    ww_signal: bool = True


def _puffer_fordert(p: Puffer) -> bool | None:
    if p.brenner is not None:
        return p.brenner > 0
    return None if p.betriebsart is None else int(p.betriebsart) == BRENNER_EIN


def _laedt_warmwasser(v: Verbraucher) -> bool | None:
    if v.betriebsart is not None:
        return int(v.betriebsart) in WW_LADUNG
    if v.ladepumpe is not None:
        return v.ladepumpe > 0
    if v.ww_ist is None or v.ww_soll is None:
        return None
    if v.ww_ist >= v.ww_soll:
        return False
    # Zwischen Einschaltpunkt und Sollwert lädt die Anlage oder das Wasser kühlt nur ab.
    band = HYSTERESE_MAX_K if v.ww_hysterese is None else v.ww_hysterese
    return True if v.ww_ist < v.ww_soll - band else None


def anlass(
    betriebsart: float | None,
    kessel_soll: float | None,
    puffer: Iterable[Puffer],
    verbraucher: Iterable[Verbraucher],
) -> tuple[str, ...]:
    """Alle Verbraucher, die gerade Wärme anfordern; leer, sobald ein Beleg fehlt.

    `1/7` Kesseltemperatur Soll eines Heizkreises zählt nie: Er folgt auch fremden Anforderungen.
    """
    if betriebsart is not None and int(betriebsart) == KAMINKEHRER:
        return ("kaminkehrer",)
    if betriebsart is not None and int(betriebsart) == HANDBETRIEB:
        return ("handbetrieb",)
    if kessel_soll is not None and kessel_soll < BEDARF_C:
        return ()
    speicher = [_puffer_fordert(p) for p in puffer]
    if None in speicher:
        return ()
    kreise = list(verbraucher)
    wasser = [_laedt_warmwasser(v) for v in kreise]
    # Ohne Beleg zum Warmwasser hieße jede Ladung im Winter „Heizkreis“; das gilt für jeden Kreis mit Signal.
    offen = any(w is None and v.ww_signal for v, w in zip(kreise, wasser, strict=True))
    belegt = any(w is not None for w in wasser) and not offen
    heizt = belegt and any((v.vorlauf_soll or 0) >= BEDARF_C for v in kreise)
    gefunden = {"puffer": any(speicher), "warmwasser": any(wasser), "heizkreis": heizt}
    return tuple(name for name, fordert in gefunden.items() if fordert)
