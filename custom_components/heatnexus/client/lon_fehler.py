"""Fehler der LON-Bridge: was ihre Absagen heißen und welcher Text dem Nutzer den Ausfall erklärt."""

from __future__ import annotations

from ..exceptions import CannotConnect, mit_text

# Die Bridge selbst schweigt; am Bus antwortet kein Gerät.
LON_KEINE_ANTWORT = "lon_keine_antwort"
LON_KEINE_GERAETE = "lon_keine_geraete"
# Nach jedem Start hört die Bridge erst mit; danach sendet sie von selbst.
LON_SENDER_WARTET = "lon_sender_wartet"
# Die Bridge meldet sich mit einer Fassung des Protokolls, die dieses HeatNexus nicht kennt.
LON_FASSUNG_FREMD = "lon_fassung_fremd"

# Absagen, die nicht am gefragten Gerät liegen: Der Nutzer muss etwas tun oder warten.
_ABSAGEN = {
    "TXOFF": "lon_sender_aus",
    "WAIT": LON_SENDER_WARTET,
    "SILENT": "lon_bus_still",
    "RATE": "lon_bus_andere_rate",
    "TAKEN": "lon_nummer_belegt",
    "FAULT": "lon_sender_stoerung",
    "DENIED": "lon_abgelehnt",
}

# Antwortet unter der Adresse etwas anderes als eine Bridge, nennt das die Leitung.
LON_KEINE_BRIDGE = "lon_keine_bridge"

# Jede dieser Meldungen hat bei der Einrichtung einen eigenen Text.
MELDUNGEN = frozenset(
    {*_ABSAGEN.values(), LON_KEINE_ANTWORT, LON_KEINE_GERAETE, LON_KEINE_BRIDGE, LON_FASSUNG_FREMD}
)

# Das nennt die Bridge von sich aus und es vergeht nicht von selbst: Ein zweiter Versuch klärt nichts.
ENDGUELTIG = {
    "lon_sender_aus",
    "lon_bus_andere_rate",
    "lon_nummer_belegt",
    "lon_sender_stoerung",
    LON_FASSUNG_FREMD,
}

# Nach so vielen Sekunden klärt eine Nachfrage etwas; ein einzelnes stummes Gerät ruht dagegen erst.
# Nach einem Neustart hört die Bridge eine Minute mit: Erst die dritte Frage liegt danach.
NACHFRAGE_S = {LON_KEINE_ANTWORT: 15, "lon_bus_still": 15, LON_SENDER_WARTET: 35}


class KeineAntwort(TimeoutError):
    """Der Knoten am Bus antwortet nicht; der letzte Wert bleibt stehen."""


class GeraetRuht(KeineAntwort):
    """Ein stummes Gerät wird gerade nicht gefragt; jede Anfrage kostete die anderen Zeit."""


class Abgewiesen(Exception):
    """Die Bridge weist das Passwort ab."""


def nicht_gesendet(grund: str) -> bool:
    """Ob die Bridge die Frage abgelehnt hat, ohne sie an den Bus zu geben; die nächste muss nicht warten."""
    return grund in _ABSAGEN


def absage(grund: str, anlage: str) -> Exception:
    """Aus der Absage der Bridge der passende Fehler; keiner davon ist ein Anmeldefehler."""
    if text := _ABSAGEN.get(grund):
        return mit_text(CannotConnect, text, anlage=anlage)
    return KeineAntwort(grund or "invalid answer")


def ausfallgrund(fehler: BaseException | None) -> str | None:
    """Warum über die Bridge keine Werte kommen; `None` bei einer Steuerung mit Netzanschluss."""
    if isinstance(fehler, KeineAntwort):
        return LON_KEINE_GERAETE
    schluessel = getattr(fehler, "translation_key", None)
    return schluessel if str(schluessel).startswith("lon_") else None
