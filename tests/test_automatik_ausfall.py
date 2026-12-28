"""Antwortet die Steuerung nicht, rechnet die Automatik nicht mit ihren letzten Werten weiter."""

from __future__ import annotations

from datetime import timedelta

import pytest

from . import test_automatik_ha as ha
from . import test_automatik_kurve_ha as kurve_ha
from .conftest import requires_ha

pytestmark = requires_ha()

anlage = ha.anlage
szenario = ha.szenario
AUSSEN = f"{ha.PREFIX}/0/0/0"
VORLAUF = f"{ha.PREFIX}/1/2/0"
RAUMSOLL = f"{ha.PREFIX}/1/1/0"
RESTZEIT = f"{ha.PREFIX}/2/10/0"
PAUSE = [(f"{ha.PREFIX}/3/4/0", "18.0"), (RESTZEIT, "400")]


def _antwortet(sz, ja: bool) -> None:
    """Ein Abruf, der gelingt oder nach mehreren Fehlschlägen als Ausfall gilt."""
    sz.coordinator.last_update_success = ja
    sz.coordinator.antwortet = ja
    sz.laufzeit._merken()


async def _takte(sz, freezer, anzahl: int) -> None:
    for _ in range(anzahl):
        freezer.tick(timedelta(minutes=5))
        sz.laufzeit._prognose_zeit = ha._jetzt()
        await sz.laufzeit.auswerten(takt=True)


def _messwerte(laufzeit) -> dict[str, float]:
    stunden = laufzeit.verlauf["stunden"]
    return {stunde: werte["at"] for stunde, werte in stunden.items() if "at" in werte}


async def test_im_ausfall_bleiben_daempfung_tagesverlauf_und_korrektur_stehen(szenario, freezer):
    sz = await szenario(ws=False)
    laufzeit = sz.laufzeit
    laufzeit.stufen = (10.0, 10.0)
    sz.oids[AUSSEN] = "16.0"
    _antwortet(sz, False)
    gemessen, fehler = _messwerte(laufzeit), list(laufzeit.temperatur._fehler)

    await _takte(sz, freezer, 30)

    assert laufzeit.stufen == (10.0, 10.0)
    assert _messwerte(laufzeit) == gemessen
    assert laufzeit.temperatur._fehler == fehler
    # Die Räume liefern weiter; ihr Verlauf bekommt keine Lücke.
    assert laufzeit.verlauf["stunden"]["10"]["raum"] == 21.4

    # Für die Lücke steht das Tagesmittel von 10 °C, danach zählt der Messwert.
    _antwortet(sz, True)
    await _takte(sz, freezer, 2)
    assert laufzeit.stufen[0] > 10.0
    assert _messwerte(laufzeit) == {**gemessen, "10": 16.0}


@pytest.mark.parametrize(
    ("tiefst", "unter"), [(8.0, 11.5), (None, 9.5)], ids=["tagesmittel", "ohne_prognose"]
)
async def test_der_erste_wert_nach_langem_ausfall_zaehlt_nicht_fuer_die_ganze_luecke(
    szenario, freezer, tiefst, unter
):
    """14 Stunden Ausfall über Nacht, danach 18 °C am Nachmittag."""
    laufzeit = (sz := await szenario(ws=False)).laufzeit
    laufzeit.stufen, laufzeit.stufen_zeit = (8.0, 8.0), ha._jetzt()
    _antwortet(sz, False)
    freezer.tick(timedelta(hours=14))
    laufzeit._daempfen(ha._jetzt())
    assert laufzeit.stufen == (8.0, 8.0)

    laufzeit._tage = [(ha._jetzt().date(), 18.0, tiefst)] if tiefst else []
    sz.oids[AUSSEN] = "18.0"
    _antwortet(sz, True)
    laufzeit._daempfen(ha._jetzt())
    assert 8.0 < laufzeit.stufen[1] < laufzeit.stufen[0] < unter


async def test_nach_tagen_ohne_werte_und_prognose_beginnt_die_daempfung_neu(szenario, freezer):
    """Vier Tage Ausfall mit Kälteeinbruch; das Nachtragen darf den Startwert danach ersetzen."""
    laufzeit = (sz := await szenario(ws=False)).laufzeit
    laufzeit.stufen, laufzeit.stufen_zeit = (18.0, 18.0), ha._jetzt()
    laufzeit.stufen_start = ha._jetzt()
    freezer.tick(timedelta(days=4))
    laufzeit._tage = []
    sz.oids[AUSSEN] = "3.0"
    laufzeit._daempfen(ha._jetzt())
    assert laufzeit.stufen == (3.0, 3.0)
    laufzeit.stufen_uebernehmen((4.0, 5.0), ha._jetzt())
    assert laufzeit.stufen == (4.0, 5.0)


async def test_der_stand_aus_dem_lesespeicher_zaehlt_nicht_als_messwert(szenario, freezer):
    sz = await szenario(ws=False)
    sz.laufzeit.stufen = (10.0, 10.0)
    sz.coordinator.erste_antwort.clear()

    await _takte(sz, freezer, 3)

    assert sz.laufzeit.stufen == (10.0, 10.0)


async def test_ein_eigener_aussenfuehler_daempft_im_ausfall_weiter(hass, szenario, freezer):
    hass.states.async_set("sensor.aussen", "16.0", {"device_class": "temperature"})
    sz = await szenario(ws=False, aussen="sensor.aussen")
    sz.laufzeit.stufen = (10.0, 10.0)
    _antwortet(sz, False)

    await _takte(sz, freezer, 13)

    assert sz.laufzeit.stufen[0] > 10.0
    assert _messwerte(sz.laufzeit)["9"] == 16.0


@pytest.mark.parametrize("at", ["12.0", "19.5"])
async def test_erst_nach_einem_frischen_abruf_beginnt_ein_eingriff(szenario, freezer, at):
    """Die Steuerung nimmt das Schreiben schon an, ihre Werte sind aber noch die alten."""
    sz = await szenario(ws=False, modus="schalten")
    sz.oids[AUSSEN] = at
    _antwortet(sz, False)
    beginn = sz.laufzeit.werte.beginn_laeufe

    await _takte(sz, freezer, 2 * beginn)
    assert sz.geschrieben == []
    assert sz.laufzeit.zustand.value == "programm"

    _antwortet(sz, True)
    # Was im Ausfall gezählt wurde, gilt nicht; ein Beginn braucht alle Takte mit frischen Werten.
    await _takte(sz, freezer, beginn - 1)
    assert sz.geschrieben == []
    await _takte(sz, freezer, 1)
    assert sz.geschrieben == (PAUSE if at == "19.5" else ha.ABSENKUNG)


@pytest.mark.parametrize(("at", "zustand"), [("12.0", "sonnentag"), ("19.5", "heizpause")])
async def test_ein_laufender_eingriff_uebersteht_den_ausfall(szenario, freezer, at, zustand):
    sz = await szenario(ws=False, modus="schalten")
    sz.oids[AUSSEN] = at
    await _takte(sz, freezer, sz.laufzeit.werte.beginn_laeufe)
    assert sz.laufzeit.zustand.value == zustand
    gemerkt = sz.laufzeit.gedaechtnis
    # Der letzte Abruf vor dem Ausfall zeigt die eigene Vorgabe.
    soll = f"{gemerkt.absenkung_soll:.1f}"
    sz.oids.update({RAUMSOLL: soll, RESTZEIT: "400"})
    if zustand == "heizpause":
        sz.oids[VORLAUF] = "0.0"
    _antwortet(sz, True)
    sz.geschrieben.clear()

    _antwortet(sz, False)
    await _takte(sz, freezer, 30)
    sz.oids[RESTZEIT] = "250"
    _antwortet(sz, True)
    await _takte(sz, freezer, 1)

    assert sz.geschrieben == []
    assert sz.laufzeit.gedaechtnis == gemerkt
    assert sz.laufzeit.zustand.value == zustand


async def test_nur_warmwasser_uebersteht_den_ausfall(szenario, freezer):
    from custom_components.heatnexus.automatik import regel

    sz = await szenario(ws=False, modus="schalten")
    sz.oids.update({AUSSEN: "19.5", f"{ha.PREFIX}/3/50/0": "6"})
    laufzeit = sz.laufzeit
    laufzeit.gedaechtnis = gemerkt = regel.Gedaechtnis(
        saison=regel.NUR_WW, saison_seit=ha._jetzt() - timedelta(hours=1), saison_soll=21.0
    )
    _antwortet(sz, False)

    await _takte(sz, freezer, 30)

    assert (sz.geschrieben, laufzeit.gedaechtnis) == ([], gemerkt)
    assert laufzeit.zustand.value == "nur_ww"


async def test_im_ausfall_endet_die_pause_ohne_folgeeingriff(szenario, freezer):
    """Das Ende der Heizpause geht hinaus wie sonst; der Sonnentag danach wartet auf frische Werte."""
    sz = await ha._pause_dann_kalt(szenario, freezer)
    _antwortet(sz, False)

    await _takte(sz, freezer, sz.laufzeit.werte.ende_laeufe)

    assert sz.geschrieben == [ha.ENDE]
    assert sz.laufzeit.zustand.value == "programm"


async def test_eine_offene_empfehlung_und_ihre_bestaetigung_warten_den_ausfall_ab(
    szenario, freezer
):
    sz = await szenario(ws=False, modus="empfehlen")
    laufzeit = sz.laufzeit
    await _takte(sz, freezer, laufzeit.werte.beginn_laeufe)
    seit = laufzeit.empfehlung["seit"]
    _antwortet(sz, False)

    await _takte(sz, freezer, laufzeit.werte.ende_laeufe + 1)
    await laufzeit.empfehlung_uebernehmen()
    assert laufzeit.empfehlung["seit"] == seit
    assert sz.geschrieben == []

    _antwortet(sz, True)
    await _takte(sz, freezer, 1)
    assert sz.geschrieben == ha.ABSENKUNG
    assert laufzeit.empfehlung is None


async def test_die_heizkurve_macht_im_ausfall_keinen_schritt(hass, szenario):
    sz = await kurve_ha._mit_kurve(hass, szenario, tage=8)
    _antwortet(sz, False)
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []
    assert sz.laufzeit.kurve.verschiebung == -1.0

    _antwortet(sz, True)
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [(f"{ha.PREFIX}/3/4/0", "20.0"), (RESTZEIT, "180")]


async def test_ein_tagesmittel_von_null_grad_ist_ein_startwert(szenario):
    """Höchstwert 5 °C, Tiefstwert −5 °C: Die Dämpfung beginnt bei 0 °C, nicht beim Messwert."""
    laufzeit = (sz := await szenario(ws=False)).laufzeit
    laufzeit._tage = [(ha._jetzt().date(), 5.0, -5.0)]
    laufzeit.stufen = laufzeit.stufen_zeit = None
    sz.oids[AUSSEN] = "5.0"
    laufzeit._daempfen(ha._jetzt())
    assert laufzeit.stufen == (0.0, 0.0)


async def test_nach_mitternacht_gilt_die_aussentemperatur_von_23_uhr(szenario):
    """„Seit einer Stunde“ heißt auch um 0 Uhr: der Wert der vorigen Stunde, nicht der eben gemessene."""
    laufzeit = (sz := await szenario(ws=False)).laufzeit
    abends = ha._jetzt().replace(hour=23, minute=0)
    nachts = abends + timedelta(hours=1)
    laufzeit.verlauf = {"datum": abends.date().isoformat(), "stunden": {}}
    sz.oids[AUSSEN] = "16.5"
    laufzeit._lernen(abends)
    sz.oids[AUSSEN] = "14.0"
    laufzeit._lernen(nachts)

    assert laufzeit._at_vorstunde(nachts) == 16.5
    laufzeit._lernen(nachts + timedelta(hours=1))
    assert laufzeit._at_vorstunde(nachts + timedelta(hours=1)) == 14.0
    # Fehlt der Vortag, etwa nach einem Ausfall, gibt es keinen Wert der vorigen Stunde.
    laufzeit._lernen(nachts + timedelta(days=3))
    assert laufzeit._at_vorstunde(nachts + timedelta(days=3)) is None


async def test_spaeter_aussenwert_fuellt_die_laufende_stunde(szenario, freezer):
    """Ein eigener Außenfühler kann beim ersten Lauf der Stunde noch fehlen."""
    laufzeit = (await szenario(ws=False)).laufzeit
    stunde = str(ha._jetzt().hour)
    laufzeit.verlauf["stunden"][stunde] = {"at": None, "raum": 21.0}

    await laufzeit.auswerten(takt=True)

    assert laufzeit.verlauf["stunden"][stunde]["at"] is not None


async def test_schweigt_nur_der_heizkreis_gelten_seine_werte_als_alt(szenario):
    """Der Abruf gelingt durch die übrigen Module; die Betriebswahl stammt von vorher."""
    sz = await szenario(ws=False)
    laufzeit, client = sz.laufzeit, sz.coordinator.client
    alt = ha._jetzt() - timedelta(minutes=4)
    wahl, art = f"{ha.PREFIX}/3/50/0", f"{ha.PREFIX}/2/9/0"
    client.gelesen = {wahl: alt, art: ha._jetzt()}
    client.abrufplan = {wahl, art}
    laufzeit._merken()
    assert laufzeit._abgerufen == alt

    # Eine abgemeldete Adresse behält ihren letzten Zeitpunkt; sie zählt nicht.
    client.abrufplan = {art}
    laufzeit._merken()
    assert laufzeit._abgerufen > alt
