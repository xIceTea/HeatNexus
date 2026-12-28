"""Quittung der Wartungsarbeiten (`39/94` Reinigung bestätigen, `39/100` Wartung), an PuroWIN und BioWIN."""

from __future__ import annotations

# `39/94` Reinigung bestätigen ist am Gerät eine Auswahlliste aus vier
# Arbeiten. Je Arbeit eine eigene Taste ist eindeutig, eine Liste lädt zum
# Fehlgriff ein.
# Die Restlaufzeiten, die eine Quittung zurücksetzt, je Baureihe; die letzte ist
# `39/93` bzw. `20/63` Laufzeit bis Wartung.
PUROWIN = ("39/91", "39/92", "39/93")
BIOWIN = ("20/61", "20/62", "20/63")

# Welche Taste an `39/94` Reinigung bestätigen den Restzähler einer Pflege neu startet. Bei der PuroWIN ist
# „Reinigung“ das Entleeren der Aschebox. Die Wartung quittiert `39/100` Wartung.
PFLEGETASTEN = {"reinigung": "reinigung", "asche": "reinigung", "hauptreinigung": "hauptreinigung"}


def pflegetaste(device_id: str, pflege: str) -> str | None:
    """Kennung der Taste, die den Zähler dieser Pflege am Kessel zurücksetzt."""
    zusatz = PFLEGETASTEN.get(pflege)
    return f"{device_id}-39-94-0-{zusatz}" if zusatz else None


def aschetonne(device_id: str) -> str:
    """Kennung von `39/57` Aschetonne entleeren; nur dieser Schalter setzt dort den Zähler der Asche zurück."""
    return f"{device_id}-39-57-0"


def pflegeauswahl(device_id: str, pflege: str) -> str | None:
    """Kennung der Auswahl Nein/Ja an `14/74` Reinigung bestätigen, die ältere BioWIN statt der Taste führen."""
    return f"{device_id}-14-74-0" if pflege == "reinigung" else None


def tasten(zaehler: tuple[str, str, str]) -> list[dict]:
    """Die Quittungstasten einer Baureihe; nachgelesen werden nur ihre eigenen Zähler."""
    return [
        {
            "oid": "/39/94/0",
            "name": "Reinigung durchgeführt",
            "platform": "button",
            "nachlesen": zaehler,
            "press_value": "1",
            "key_suffix": "reinigung",
            "category": "config",
            "icon": "mdi:broom",
        },
        {
            "oid": "/39/94/0",
            "name": "Hauptreinigung durchgeführt",
            "platform": "button",
            "nachlesen": zaehler,
            "press_value": "2",
            "key_suffix": "hauptreinigung",
            "category": "config",
            "icon": "mdi:vacuum",
        },
        {
            "oid": "/39/94/0",
            "name": "Wartung durchgeführt",
            "platform": "button",
            "nachlesen": zaehler,
            "press_value": "3",
            "key_suffix": "wartung",
            "category": "config",
            "icon": "mdi:wrench-check-outline",
        },
        {
            "oid": "/39/94/0",
            "name": "Hauptreinigung und Aschetonnen durchgeführt",
            "platform": "button",
            "nachlesen": zaehler,
            "press_value": "4",
            "key_suffix": "hauptreinigung_asche",
            "category": "config",
            "icon": "mdi:delete-empty-outline",
        },
        # Wie der Touch-Dialog „Wartung“ der Serviceebene: 3 an `39/100` Wartung startet die Laufzeit
        # bis zur nächsten Wartung neu. Nur bei `40/28` Wartung Aus/Ein = Ein und mit Freigabe der Fachebene.
        {
            "oid": "/39/100/0",
            "name": "Wartungsintervall neu starten",
            "platform": "button",
            "ebene": "service",
            "nachlesen": (zaehler[-1], "40/28"),
            "press_value": "3",
            "freigabe": {"40/28": ("1",)},
            "key_suffix": "wartung_bestaetigt",
            "category": "config",
            "icon": "mdi:wrench-check-outline",
        },
        # Die Auswahl selbst ohne Zusatz, damit ihre Kennung aus den Menüs erhalten bleibt.
        {
            "oid": "/39/100/0",
            "name": "Wartung",
            "platform": "auto",
            "enum": "39/100",
            "ebene": "service",
            "category": "config",
        },
    ]
