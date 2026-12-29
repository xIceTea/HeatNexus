"""Vorrat gegen einen Nachrechner: Der Verbrauch nach einer Befüllung zählt noch am selben Tag."""

from __future__ import annotations

from datetime import datetime, timedelta
import random

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

KESSEL = "/1/60/0"
BEGINN = datetime(2026, 12, 1)
HEIZWERT, WIRKUNGSGRAD = 4800.0, 0.8


class Haus:
    """Ein Pelletkessel, dessen wahrer Vorrat Stunde für Stunde mitläuft."""

    def __init__(self, weise: str) -> None:
        """Leeres Lager am 1. Dezember, 0 Uhr."""
        from custom_components.heatnexus.befund.archiv import Archiv

        self.archiv, self.zufall = Archiv(), random.Random(7)
        self.vorgabe = {"art": "pellets", "weise": weise}
        self.vorgabe |= {"heizwert": HEIZWERT, "wirkungsgrad": WIRKUNGSGRAD}
        self.zeit, self.zaehler, self.wahr = BEGINN, 10.0, 0.0

    def stunden(self, anzahl: int) -> None:
        for _ in range(anzahl):
            menge = self.zufall.uniform(0.001, 0.003)
            self.zaehler, self.wahr = self.zaehler + menge, self.wahr - menge
            werte = {"kw": menge * HEIZWERT * WIRKUNGSGRAD, "bh": None, "starts": None}
            self.archiv.messen_kessel(KESSEL, self.zeit, werte)
            tag = self.zeit.date().isoformat()
            self.archiv.zaehler_setzen(KESSEL, tag, round(self.zaehler, 4))
            self.zeit += timedelta(hours=1)
        # Der erste Wert der neuen Stunde schließt die alte ab.
        self.archiv.messen_kessel(KESSEL, self.zeit, {"kw": None, "bh": None, "starts": None})

    def liefern(self, menge: float, rest: float | None = None) -> None:
        from custom_components.heatnexus.befund.brennstofflauf import liefern

        liefern(self.archiv, KESSEL, self.vorgabe, menge, rest, self.zeit.date())
        self.wahr = (self.wahr if rest is None else rest) + menge

    @property
    def gerechnet(self) -> float:
        from custom_components.heatnexus.befund.brennstofflauf import vorrat_jetzt

        return vorrat_jetzt(self.archiv, KESSEL, self.vorgabe)


@pytest.mark.parametrize("weise", ["zaehler", "waerme"])
@pytest.mark.parametrize("abstand", [1, 3, 7])
def test_haeufiges_nachfuellen_verfaelscht_den_vorrat_nicht(weise, abstand):
    haus = Haus(weise)
    haus.stunden(24 + 8)
    haus.liefern(1.0, rest=0.0)
    for _ in range(42 // abstand):
        haus.stunden(24 * abstand)
        haus.liefern(round(0.048 * abstand, 3))
    haus.stunden(16)

    assert haus.gerechnet == pytest.approx(haus.wahr, abs=0.005)


@pytest.mark.parametrize("weise", ["zaehler", "waerme"])
def test_zwei_befuellungen_am_selben_tag(weise):
    haus = Haus(weise)
    haus.stunden(24 + 6)
    haus.liefern(0.5, rest=0.1)
    haus.stunden(5)
    haus.liefern(0.2)
    haus.stunden(5)
    haus.liefern(0.2)
    haus.stunden(8 + 24)

    assert haus.gerechnet == pytest.approx(haus.wahr, abs=0.005)


@pytest.mark.parametrize("weise", ["zaehler", "waerme"])
def test_ein_genau_gezaehlter_rest_lernt_keine_korrektur(weise):
    """Rechnung und Messung stimmen überein; das Verhältnis ist 1, auch bei kurzem Abstand."""
    haus = Haus(weise)
    haus.stunden(24 + 8)
    haus.liefern(1.0, rest=0.0)
    for _ in range(3):
        haus.stunden(48)
        haus.liefern(0.1, rest=round(haus.wahr, 3))

    for korrektur in haus.archiv.lager(KESSEL)["korrekturen"]:
        assert korrektur == pytest.approx(1.0, abs=0.03)
