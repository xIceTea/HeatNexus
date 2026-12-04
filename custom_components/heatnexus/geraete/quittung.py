"""Quittung der Wartungsarbeiten (`39/94`, `39/100`), gleich an PuroWIN und BioWIN."""

from __future__ import annotations

# „Reinigung bestätigen" (39/94) ist am Gerät eine Auswahlliste aus vier
# Arbeiten. Je Arbeit eine eigene Taste ist eindeutig, eine Liste lädt zum
# Fehlgriff ein.
# Die Restlaufzeiten, die eine Quittung zurücksetzt: PuroWIN `39/91–93`,
# BioWIN `20/61–63`. Gelesen wird nur, was der Kessel führt.
ZAEHLER = ("39/91", "39/92", "39/93", "20/61", "20/62", "20/63")

TASTEN: list[dict] = [
    {
        "oid": "/39/94/0",
        "name": "Reinigung durchgeführt",
        "platform": "button",
        "nachlesen": ZAEHLER,
        "press_value": "1",
        "key_suffix": "reinigung",
        "category": "config",
        "icon": "mdi:broom",
    },
    {
        "oid": "/39/94/0",
        "name": "Hauptreinigung durchgeführt",
        "platform": "button",
        "nachlesen": ZAEHLER,
        "press_value": "2",
        "key_suffix": "hauptreinigung",
        "category": "config",
        "icon": "mdi:broom",
    },
    {
        "oid": "/39/94/0",
        "name": "Wartung durchgeführt",
        "platform": "button",
        "nachlesen": ZAEHLER,
        "press_value": "3",
        "key_suffix": "wartung",
        "category": "config",
        "icon": "mdi:wrench-check-outline",
    },
    {
        "oid": "/39/94/0",
        "name": "Hauptreinigung und Aschetonnen durchgeführt",
        "platform": "button",
        "nachlesen": ZAEHLER,
        "press_value": "4",
        "key_suffix": "hauptreinigung_asche",
        "category": "config",
        "icon": "mdi:delete-empty-outline",
    },
    # Wie der Touch-Dialog „Wartung“ der Serviceebene: 3 an `39/100` Wartung startet die Laufzeit
    # bis zur nächsten Wartung neu. Nur bei `40/28` Wartung Aus/Ein = Ein und mit Freigabe der Fachebene.
    {
        "oid": "/39/100/0",
        "name": "Wartung durchgeführt",
        "platform": "button",
        "ebene": "service",
        "nachlesen": ("39/93", "20/63", "40/28"),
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
