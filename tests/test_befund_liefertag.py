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


def schalten(haus: Haus, art: str, stand: float) -> None:
    """„Min“ oder „Max“ schaltet jetzt, nach einem Tag im anderen Zustand; der wahre Vorrat ist `stand`."""
    from custom_components.heatnexus.befund import brennstoff, brennstofflauf

    def werten(erreicht: bool, seit: datetime) -> None:
        lager = haus.vorgabe | haus.archiv.lager(KESSEL)
        heute = haus.zeit.date()
        neu = brennstoff.schalter_werten(
            lager,
            art,
            erreicht,
            "binary_sensor.lager",
            seit,
            haus.zeit,
            stand,
            lambda: brennstofflauf.verbrauch_roh(haus.archiv, KESSEL, lager, heute),
        )
        brennstofflauf.ablegen(haus.archiv, KESSEL, haus.vorgabe, neu)

    werten(False, haus.zeit - timedelta(days=1))
    werten(True, haus.zeit - timedelta(minutes=10))
    haus.wahr = stand


@pytest.mark.parametrize("weise", ["zaehler", "waerme"])
@pytest.mark.parametrize("art", ["min", "max"])
def test_nach_einem_schalter_zaehlt_nur_der_rest_des_tages(weise, art):
    haus = Haus(weise)
    haus.stunden(24 + 8)
    haus.liefern(3.0, rest=0.0)
    haus.stunden(24 * 20 + 9)
    schalten(haus, art, 2.0)
    haus.stunden(7 + 48)

    # Was „Min“ dabei lernt, gehört nicht zur Frage.
    lager = haus.archiv.lager(KESSEL) | {"korrekturen": []}
    haus.archiv.lager_setzen(KESSEL, lager)
    assert haus.gerechnet == pytest.approx(haus.wahr, abs=0.005)


@pytest.mark.parametrize("weise", ["zaehler", "waerme"])
@pytest.mark.parametrize("menge", [0.5, 3.0])
def test_eine_lieferung_nach_max_zaehlt_ab_ihrer_stunde(weise, menge):
    haus = Haus(weise)
    haus.stunden(24 + 8)
    haus.liefern(1.0, rest=0.0)
    haus.stunden(24 * 3 + 5)
    schalten(haus, "max", 4.0)
    haus.stunden(24 * 10 + 3)
    haus.liefern(menge)
    # Mehr als „voll“ passt nicht hinein.
    haus.wahr = min(haus.wahr, 4.0)
    haus.stunden(8 + 48)

    assert haus.gerechnet == pytest.approx(haus.wahr, abs=0.005)


@pytest.mark.parametrize("weise", ["zaehler", "waerme"])
def test_eine_lieferung_nach_messwert_zieht_den_tag_einmal_ab(weise):
    from custom_components.heatnexus.befund import brennstofflauf, lagersensor

    haus = Haus(weise)
    haus.stunden(24 + 8)
    haus.liefern(3.0, rest=0.0)
    haus.stunden(24 * 5 + 15)
    # Gemessen um 23 Uhr, geliefert am nächsten Tag um 14 Uhr.
    lager = haus.vorgabe | haus.archiv.lager(KESSEL)
    gemessen = lagersensor.messen(lager, round(haus.wahr, 3), haus.zeit)
    brennstofflauf.ablegen(haus.archiv, KESSEL, haus.vorgabe, gemessen)
    haus.stunden(15)
    haus.liefern(1.0)
    haus.stunden(10 + 24)

    assert haus.gerechnet == pytest.approx(haus.wahr, abs=0.005)


def test_min_lernt_erst_ab_nennenswertem_verbrauch():
    haus = Haus("zaehler")
    haus.stunden(24 + 8)
    haus.liefern(3.0, rest=0.0)
    haus.stunden(48)
    schalten(haus, "min", round(haus.wahr - 0.05, 3))

    assert haus.archiv.lager(KESSEL)["lieferungen"][-1]["gemessen"] == "min"
    assert haus.archiv.lager(KESSEL)["korrekturen"] == []
