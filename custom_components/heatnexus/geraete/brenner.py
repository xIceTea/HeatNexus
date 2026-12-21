"""„Brenner in Betrieb“ an BioWIN, PuroWIN und Holzkessel: an, solange im Kessel eine Flamme brennt."""

from __future__ import annotations

# Zündphase bzw. Anheizen: Am Holzkessel brennt dabei schon Holz.
ANHEIZEN = 0x0340
# `2/1` Betriebsphase mit Flamme: Stabilisierung, Modulation und Ausbrand; auch die Laufliste rechnet damit.
BETRIEBSPHASEN = (7, 8, 17)
# Am Holzkessel zusätzlich Anheizvorgang und Schichtladung.
BETRIEBSPHASEN_HOLZ = (7, 8, 15, 16, 17)
# Flammenstabilisierung, Betrieb und Ausbrand; Standby mit Anforderung zählt nicht, dort steht der Brenner.
FLAMME = (
    *(0x0350, 0x0400, 0x0410, 0x0420, 0x0421, 0x0422, 0x0430),
    *(0x0510, 0x0511, 0x0512, 0x0513),
)


def sensor(festbrennstoff: bool = False, klassen: tuple[str, ...] | None = None) -> dict:
    """Der Eintrag je Baureihe, aus `2/1` Betriebsphase; `20/108` Betriebszustand geht vor.

    Stabilisierung, Modulation und Ausbrand zählen, am Holzkessel auch Anheizen und Schichtladung.
    """
    eintrag = {
        "oid": "/2/1/0",
        "name": "Brenner in Betrieb",
        "platform": "binary_sensor",
        "an_bei": BETRIEBSPHASEN_HOLZ if festbrennstoff else BETRIEBSPHASEN,
        "phase": {
            "adresse": "20/108",
            "an": (ANHEIZEN, *FLAMME) if festbrennstoff else FLAMME,
        },
        "key_suffix": "brenner",
        "device_class": "running",
        "poll_class": "fast",
    }
    return eintrag | ({"klassen": klassen} if klassen else {})
