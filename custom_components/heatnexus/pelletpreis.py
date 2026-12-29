"""Pelletpreis am Lager: Einheit, Vergleich mit zwölf Monaten und der letzten Lieferung, Bestelltag.

Reine Rechnung ohne Home Assistant. Preise werden je Tonne geführt.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Any

from .befund.heizkosten import lieferpreis

TONNE, KILOGRAMM = "t", "kg"
JE_TONNE = {TONNE: 1.0, KILOGRAMM: 1000.0}
VERGLEICH_TAGE = 365
VERGLEICH_MIN_TAGE = 90
VORLAUF_TAGE = 14
VORLAUF_MAX_TAGE = 90

# Warum der Vergleich mit den letzten zwölf Monaten fehlt.
OHNE_MITTEL, ANDERE_EINHEIT, ZU_KURZ = "ohne_mittel", "andere_einheit", "zu_kurz"


def _waehrungen(waehrung: str | None) -> tuple[str, ...]:
    return ("eur", "€") if (waehrung or "EUR") == "EUR" else (str(waehrung).lower(),)


def schreibweise(einheit: str | None) -> str:
    """Die Einheit ohne Leerzeichen und klein, wie die Entität und ihre Statistik sie melden."""
    return "".join(str(einheit or "").split()).lower()


def gleiche_einheit(eine: str | None, andere: str | None) -> bool:
    """Ob beide Einheiten dasselbe heißen; „EUR/t“ und „€/t“ sind gleich."""
    eine, andere = (schreibweise(e).replace("eur", "€") for e in (eine, andere))
    return eine == andere


def faktoren(waehrung: str | None) -> dict[str, float]:
    """Je erkannter Einheit der Faktor auf den Preis je Tonne, nur für die Währung von Home Assistant."""
    return {f"{w}/{m}": f for w in _waehrungen(waehrung) for m, f in JE_TONNE.items()}


def offene_einheiten(waehrung: str | None) -> list[str]:
    """Einheiten ohne Gewicht; mit ihnen sagt erst die Wahl des Nutzers, wofür der Preis gilt."""
    return ["", *_waehrungen(waehrung)]


def faktor(einheit: str | None, waehrung: str | None, wahl: str | None) -> float | None:
    """Faktor von der Einheit der Entität auf den Preis je Tonne; `None`, wenn sie nicht passt."""
    name = schreibweise(einheit)
    if name in offene_einheiten(waehrung):
        return JE_TONNE.get(wahl or "")
    return faktoren(waehrung).get(name)


def vergleich(tagesmittel: Sequence[float]) -> dict[str, float] | None:
    """Tief, Mittel und Hoch der Tagesmittel; `None` unter 90 Tagen. Ein Preis von 0 ist ein Ausfall."""
    tagesmittel = [wert for wert in tagesmittel if wert > 0]
    if len(tagesmittel) < VERGLEICH_MIN_TAGE:
        return None
    return {
        "tief": min(tagesmittel),
        "mittel": sum(tagesmittel) / len(tagesmittel),
        "hoch": max(tagesmittel),
    }


def lieferungen(liste: Sequence[Mapping[str, Any]], je_t: float) -> dict[str, Any]:
    """Abstand zur letzten Lieferung mit Preis und die Kosten der zuletzt gelieferten Menge.

    `liste` ist die Lieferliste, neueste zuerst; „Min“ steht darin ohne Menge und zählt nicht.
    """
    ergebnis: dict[str, Any] = {}
    mit_preis = ((e["tag"], preis) for e in liste if (preis := lieferpreis([e])))
    if letzte := next(mit_preis, None):
        tag, preis = letzte
        ergebnis["lieferung"] = {"tag": tag, "abstand": round((je_t / preis - 1) * 100, 1)}
    if menge := next((e["menge"] for e in liste if e.get("menge")), None):
        ergebnis["kosten"] = {"menge": menge, "preis": round(menge * je_t, 2)}
    return ergebnis


def bestellen_bis(angaben: Mapping[str, Any], vorlauf: int) -> date | None:
    """Der letzte Tag für die Bestellung: leer im kalten Verlauf, sonst laut Vorschau, minus Vorlauf.

    Ist das Lager schon leer, gibt es keinen; er rückte sonst jeden Tag weiter.
    """
    if angaben.get("leer"):
        return None
    leer = angaben.get("kalt") or angaben.get("datum")
    return date.fromisoformat(leer) - timedelta(days=vorlauf) if leer else None
