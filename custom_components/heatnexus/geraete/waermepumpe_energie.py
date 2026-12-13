"""Hybridmanager (fctType 26).

Ohne gepflegte Datenpunkttabelle: Die Datenpunkte kommen aus den Menü-Ebenen
der Anlage, dazu die Außentemperatur der Regelung und der SG-Ready-Zustand.
"""

from __future__ import annotations

FCT_TYPE = 26
# Name wie in den AeroWIN-Anleitungen („Hybridmanager → Betreiberebene“).
MODELL = "Hybridmanager"
RANG = 16
SYMBOL = "mdi:valve"
# Er erzeugt keine Wärme und speichert keine, sondern schaltet zwischen BioWIN
# und AeroWIN um – im Schaubild als Ventilgruppe mit Pumpe im Rücklauf.
SCHAUBILD = "hybridmanager"

# Keiner steht in einer Bedienebene der Datenbank; abgeglichen mit der App an einer
# BioWIN Hybrid. 50/54 ist der Stellwert des Aktortests der Kessel-/Bypasspumpe und
# ohne Test 0; ein Istwert der Pumpe ist nicht benannt, das Schaubild dreht nach dem Stellwert.
EXTRA_OIDS: tuple[str, ...] = ("52/10", "54/49", "50/54")
KESSELART: str | None = None

# Interne Rechenwerte: Datenbank, App und Display führen sie nicht. Benannt
# nach Nachrechnung: Pelletpreis ÷ (Heizwert × Wirkungsgrad) und Strompreis ÷
# Wärmepreis. Danach wählt der Hybridmanager zwischen Kessel und Wärmepumpe.
NAMEN: dict[str, str] = {
    "54/3": "Wärmepreis Pellets (ct/kWh)",
    "54/4": "Grenz-COP",
    # Ohne Herstellernamen; so heißen sie in der Oberfläche des Touch.
    "54/44": "SGR-Anforderung Einmalladung",
    # Ohne Namen in der Gerätetabelle; so heißen sie in Windhagers Texten zu dieser Baureihe.
    "50/44": "Zustand Umschaltventil Hybrid",
    "54/42": "Stellgrad Pumpe",
    "54/47": "Stellgrad Spreizung",
    "54/48": "Stellgrad Volumenstrom",
}

NUR_BUS: tuple[str, ...] = ()
ENTITAETEN: list[dict] = []

# Die Herstellerdatei führt für den Zustand der Bivalenz keine Tabelle.
TABELLEN: dict[str, dict[int, str]] = {
    "54/21": {
        0: "Keiner",
        1: "Wechsel zur Wärmepumpe",
        2: "Nur Wärmepumpe",
        3: "Beide",
        4: "Nur BioWIN oder E-Heizung",
    }
}

# Wählbare Werte, wie der Touch sie anbietet: 10 Aktorentest gehört auf die Aktortestseite.
WAEHLBAR: dict[str, tuple[int, ...]] = {"50/5": (1, 2, 3, 4, 5, 7)}
