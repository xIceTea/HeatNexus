"""Adaptive Heizkurve in Home Assistant: erst rechnen, dann schreiben, ausgeschaltet sofort zurück."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from . import test_automatik_ha as ha
from .conftest import requires_ha

pytestmark = requires_ha()

anlage = ha.anlage
szenario = ha.szenario
PREFIX = ha.PREFIX
RAEUME = ["climate.bad", "climate.kueche"]
# Komfort 21 °C von 05:00 bis 22:00, sonst 19 °C; die Attrappe zeigt 21 °C.
PROGRAMM = [
    {
        "weekdays": ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"],
        "switchPoints": [{"time": "05:00", "value": 21}, {"time": "22:00", "value": 19}],
    }
]


def _thermostate(hass, anforderung: float = 20.0) -> None:
    for kennung in RAEUME:
        hass.states.async_set(
            kennung,
            "heat",
            {
                "current_temperature": 21.0,
                "temperature": 21.0,
                "heating_power": anforderung,
                "hvac_action": "heating" if anforderung else "idle",
            },
        )


async def _mit_kurve(hass, szenario, tage: int, modus: str = "schalten"):
    """Eine Automatik ohne Sonnentag, deren Heizkurve seit `tage` Tagen läuft und −1 K hält."""
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.automatik import heizkurve

    sz = await szenario(ws=False)
    await hass.async_block_till_done(wait_background_tasks=True)
    _thermostate(hass)
    jetzt = dt_util.now()
    sz.laufzeit.konfig = {
        **sz.laufzeit.konfig,
        "modus": modus,
        "eigene": {"sonnentag": False},
        "heizkurve": {
            "aktiv": True,
            "raeume": RAEUME,
            "alle": True,
            "seit": (jetzt - timedelta(days=tage)).isoformat(),
        },
    }
    sz.verwaltung._daten["heizkreise"][ha.HEIZKREIS]["konfig"] = sz.laufzeit.konfig
    sz.laufzeit._zeitprogramm = lambda _wahl: PROGRAMM
    sz.laufzeit.kurve = heizkurve.Stand(verschiebung=-1.0, letzter_schritt=jetzt)
    sz.geschrieben.clear()
    return sz


async def test_in_den_ersten_sieben_tagen_schreibt_die_heizkurve_nichts(hass, szenario):
    sz = await _mit_kurve(hass, szenario, tage=3)
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []
    assert sz.laufzeit.kurve_anzeige()["schreibt"] is False
    assert sz.laufzeit.kurve_anzeige()["verschiebung"] == -1.0


async def test_nach_sieben_tagen_schreibt_sie_bis_hoechstens_drei_stunden(hass, szenario):
    from custom_components.heatnexus.automatik import regel

    sz = await _mit_kurve(hass, szenario, tage=8)
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [(f"{PREFIX}/3/4/0", "20.0"), (f"{PREFIX}/2/10/0", "180")]
    assert sz.laufzeit.gedaechtnis.absenkung_art == regel.KURVE
    assert sz.laufzeit.gedaechtnis.absenkung_basis == 21.0
    assert sz.laufzeit.zustand == regel.Zustand.HEIZKURVE
    assert sz.laufzeit.steller.stand.eingriffe == 0


async def test_im_modus_empfehlen_rechnet_sie_nur(hass, szenario):
    sz = await _mit_kurve(hass, szenario, tage=8, modus="empfehlen")
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []


async def test_ausgeschaltet_endet_die_vorgabe_sofort(hass, szenario):
    sz = await _mit_kurve(hass, szenario, tage=8)
    await sz.laufzeit.auswerten()
    sz.geschrieben.clear()
    sz.laufzeit.konfig = {**sz.laufzeit.konfig, "heizkurve": {"aktiv": False, "raeume": RAEUME}}
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [ha.ENDE]
    assert sz.laufzeit.gedaechtnis.absenkung_art is None
    assert sz.laufzeit.kurve.verschiebung == 0.0


async def test_der_stand_der_heizkurve_steht_im_store(hass, szenario):
    sz = await _mit_kurve(hass, szenario, tage=8)
    await sz.laufzeit.auswerten()
    zustand = sz.laufzeit.als_dict()
    neu = await sz.neu_starten(zustand)
    assert neu.kurve.verschiebung == -1.0
    assert neu.gedaechtnis.absenkung_art == "heizkurve"
    assert neu.kurve_anzeige()["schreibt"] is True


@pytest.mark.parametrize(
    ("andere", "erwartet"),
    [(("nur_ww",), ["absenkung_ende", "nur_ww"]), (("absenken",), ["absenken"])],
)
async def test_ausgeschaltet_bleibt_die_aktion_eines_anderen_eingriffs(
    hass, szenario, andere, erwartet
):
    from custom_components.heatnexus.automatik import regel

    sz = await _mit_kurve(hass, szenario, tage=8)
    await sz.laufzeit.auswerten()
    sz.laufzeit.konfig = {**sz.laufzeit.konfig, "heizkurve": {"aktiv": False, "raeume": RAEUME}}
    aktionen = tuple(regel.Aktion(art, soll=19.0, minuten=60) for art in andere)
    anderer = regel.Entscheidung(
        regel.Zustand.NUR_WW, aktionen, "Anderer Eingriff.", sz.laufzeit.gedaechtnis
    )
    e = sz.laufzeit._kurve_rechnen(anderer, sz.laufzeit.lage)
    assert [a.art for a in e.aktionen] == erwartet
    assert e.zustand == regel.Zustand.NUR_WW
    assert e.begruendung == "Anderer Eingriff."


async def test_nur_warmwasser_in_reichweite_beendet_die_laufende_vorgabe(
    hass, szenario, monkeypatch
):
    from custom_components.heatnexus.automatik import regel

    sz = await _mit_kurve(hass, szenario, tage=8)
    await sz.laufzeit.auswerten()
    sz.geschrieben.clear()
    monkeypatch.setattr(regel, "nur_ww_in_reichweite", lambda *_: True)
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [ha.ENDE]
    assert sz.laufzeit.gedaechtnis.absenkung_art is None
    assert sz.laufzeit.kurve.verschiebung == 0.0


async def test_geht_die_kurve_beim_warten_auf_null_endet_die_vorgabe(hass, szenario):
    from homeassistant.util import dt as dt_util

    sz = await _mit_kurve(hass, szenario, tage=8)
    await sz.laufzeit.auswerten()
    sz.geschrieben.clear()
    heute = dt_util.now().date().isoformat()
    sz.laufzeit.kurve = replace(sz.laufzeit.kurve, gesperrt_tag=heute)
    sz.laufzeit._kurve_wartet = lambda _lage, _bloecke: "Absenkbetrieb"
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [ha.ENDE]
    assert sz.laufzeit.gedaechtnis.absenkung_art is None


async def test_wartet_sie_mit_verschiebung_laeuft_die_vorgabe_aus(hass, szenario):
    from custom_components.heatnexus.automatik import regel

    sz = await _mit_kurve(hass, szenario, tage=8)
    await sz.laufzeit.auswerten()
    sz.geschrieben.clear()
    sz.laufzeit._kurve_wartet = lambda _lage, _bloecke: "Absenkbetrieb"
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []
    assert sz.laufzeit.zustand == regel.Zustand.HEIZKURVE


async def test_die_erste_schreibwoche_zaehlt_ab_dem_ersten_schreiben(hass, szenario):
    sz = await _mit_kurve(hass, szenario, tage=20)
    assert sz.laufzeit.kurve_anzeige()["grenze_k"] == -1.0
    await sz.laufzeit.auswerten()
    geschrieben = sz.laufzeit.gedaechtnis.absenkung_von
    assert geschrieben is not None
    await sz.laufzeit.auswerten()
    assert sz.laufzeit.kurve.erstes_schreiben == geschrieben
    assert sz.laufzeit.kurve_anzeige()["grenze_k"] == -1.0
    sz.laufzeit.kurve = replace(sz.laufzeit.kurve, erstes_schreiben=geschrieben - timedelta(days=8))
    assert sz.laufzeit.kurve_anzeige()["grenze_k"] == -2.0
