"""Kaskade (fctType 4).

Ohne gepflegte Datenpunkttabelle: Name, Rang und Symbol sind belegt, die
Datenpunkte kommen aus den Menü-Ebenen der Anlage. Im Schaubild steht sie nicht,
weil sie die Kessel regelt, ohne selbst in der Leitung zu sitzen.
"""

from __future__ import annotations

FCT_TYPE = 4
MODELL = "Kaskade"
RANG = 16
SYMBOL = "mdi:layers-triple"
SCHAUBILD = None

# Betriebsart und Anzahl der Kessel in Betrieb führt das Modul, nennt sie aber in keiner Ebene.
EXTRA_OIDS: tuple[str, ...] = ("2/9", "23/83")
KESSELART: str | None = None

# Namen, die erst im Zusammenhang dieser Baureihe eindeutig sind.
NAMEN: dict[str, str] = {
    # Minimalwert und Hysterese gibt es je für den Zusatzkessel und die Weiche; ihre Gruppe trennt sie.
    "6/6": "Zusatzkessel ZSK Minimalwert",
    "9/19": "Zusatzkessel ZSK Hysterese",
    "9/32": "Weichen-/Puffertemperatur Minimalwert",
    "9/35": "Weichen-/Puffertemperatur Hysterese",
}

NUR_BUS: tuple[str, ...] = ()

# Die Herstellerdatei zeigt an der Kaskade Brenner und Pumpe des Zusatzkessels aus `2/2` an.
ENTITAETEN: list[dict] = [
    {
        "oid": "/2/2/0",
        "name": "Brenner ZSK",
        "platform": "binary_sensor",
        "bit": 12,
        "key_suffix": "brenner_zsk",
        "device_class": "running",
    },
    {
        "oid": "/2/2/0",
        "name": "Pumpe ZSK",
        "platform": "binary_sensor",
        "bit": 13,
        "key_suffix": "pumpe_zsk",
        "device_class": "running",
    },
]
