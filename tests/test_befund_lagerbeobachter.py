"""Eigene Sensoren am Lager: Zuordnung in den Optionen, Beobachtung im Takt, kein Schreiben an die Anlage."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta

import pytest

from . import test_befund_ha as _b
from . import test_befund_lagersensor as _l
from .conftest import requires_ha

pytestmark = requires_ha()

anlage = _b.anlage
KESSEL, WARNLEVEL = _b.KESSEL, _b.WARNLEVEL
MIN, MAX, MESSWERT = "input_boolean.min", "input_boolean.max", "input_number.lager"
KG = {"unit_of_measurement": "kg"}


@pytest.fixture(autouse=True)
def _zeit(freezer):
    """Vor dem ersten Zustand: Home Assistant stempelt ihn mit der Uhr des Tests."""
    freezer.move_to("2026-12-10T10:00:00+00:00")


async def _beobachtet(hass, anlage, **zuordnung):
    """Eine BioWIN mit 4 t im Lager; `zuordnung` steht in den Optionen ihrer Steuerung."""
    client = _b._Lagerclient()
    sammler, vorrat = await _b._biowin_vorrat(hass, anlage, client)
    sammler.archiv.lager_setzen(KESSEL, {"bestand": 4.0, "seit": "2026-12-01"})
    await _zuordnen(hass, sammler, **zuordnung)
    return sammler, vorrat, client


async def _zuordnen(hass, sammler, **zuordnung):
    from custom_components.heatnexus.befund.laufzeit import befund_holen

    je_anlage = {"lagersensoren": {KESSEL: zuordnung}} if zuordnung else {}
    hass.config_entries.async_update_entry(sammler.entry, options={sammler.host: je_anlage})
    befund_holen(hass).lagersensoren_neu(sammler.entry)
    await hass.async_block_till_done()


async def _takte(hass, sammler, freezer, minuten: int) -> None:
    from homeassistant.util import dt as dt_util

    for _ in range(0, minuten, 5):
        freezer.tick(timedelta(minutes=5))
        await sammler.messen(dt_util.utcnow())


def _bestand(sammler):
    from custom_components.heatnexus.befund import brennstoff

    lager = sammler.archiv.lager(KESSEL)
    from homeassistant.util import dt as dt_util

    return brennstoff.vorrat(lager, {}, dt_util.now().date())


async def test_min_setzt_den_bestand_nach_zehn_minuten(hass, anlage, freezer):
    hass.states.async_set(MIN, "off")
    sammler, _, client = await _beobachtet(hass, anlage, min=MIN, min_bestand=0.8)
    await _takte(hass, sammler, freezer, 30)
    assert _bestand(sammler) == 4.0

    hass.states.async_set(MIN, "on")
    await _takte(hass, sammler, freezer, 5)
    assert _bestand(sammler) == 4.0
    await _takte(hass, sammler, freezer, 10)
    assert _bestand(sammler) == 0.8
    assert client.geschrieben == []


async def test_der_schaltsinn_dreht_die_meldung(hass, anlage, freezer):
    hass.states.async_set(MIN, "on")
    sammler, *_ = await _beobachtet(hass, anlage, min=MIN, min_sinn="aus", min_bestand=0.8)
    await _takte(hass, sammler, freezer, 15)
    hass.states.async_set(MIN, "off")
    await _takte(hass, sammler, freezer, 15)
    assert _bestand(sammler) == 0.8


async def test_max_heisst_voll(hass, anlage, freezer):
    hass.states.async_set(MAX, "off")
    sammler, _, client = await _beobachtet(hass, anlage, max=MAX, voll=6.0)
    await _takte(hass, sammler, freezer, 15)
    hass.states.async_set(MAX, "on")
    await _takte(hass, sammler, freezer, 15)
    assert _bestand(sammler) == 6.0
    assert client.geschrieben == []


async def test_der_messwert_gilt_sofort_und_schreibt_nicht(hass, anlage, freezer):
    sammler, _, client = await _beobachtet(hass, anlage, messwert=MESSWERT)
    assert _bestand(sammler) == 4.0
    hass.states.async_set(MESSWERT, "2500", KG)
    await hass.async_block_till_done()
    assert _bestand(sammler) == 2.5
    await _takte(hass, sammler, freezer, 70)
    assert client.geschrieben == []


async def test_prozent_rechnet_gegen_den_vollen_bestand(hass, anlage, freezer):
    hass.states.async_set(MESSWERT, "50", {"unit_of_measurement": "%"})
    sammler, *_ = await _beobachtet(hass, anlage, messwert=MESSWERT, voll=6.0)
    assert _bestand(sammler) == 3.0
    # Ein anderer voller Bestand rechnet neu, sobald er gespeichert ist.
    await _zuordnen(hass, sammler, messwert=MESSWERT, voll=8.0)
    assert _bestand(sammler) == 4.0


async def test_nach_einer_lieferung_geht_der_gerechnete_stand_hinaus(hass, anlage, freezer):
    """`43/77` Warnlevel Lagerraum: Messwert vom Tag davor plus Menge, nie der Messwert selbst."""
    hass.states.async_set(MESSWERT, "2000", KG)
    _, vorrat, client = await _beobachtet(hass, anlage, messwert=MESSWERT)
    freezer.move_to("2026-12-11T10:00:00+00:00")
    hass.states.async_set(MESSWERT, "4900", KG)
    await hass.async_block_till_done()
    assert client.geschrieben == []

    await vorrat.async_geliefert(menge=3.0)
    assert client.geschrieben == [(WARNLEVEL, "5.0")]


async def _neustart(hass, sammler, wert: str | None):
    """Home Assistant startet neu und stellt die Entität mit neuer Zeit her."""
    from custom_components.heatnexus.befund.lagerbeobachter import Lagerbeobachter

    sammler.lagerbeobachter.beenden()
    hass.states.async_remove(MESSWERT)
    sammler.lagerbeobachter = Lagerbeobachter(sammler)
    sammler.lagerbeobachter.starten()
    if wert is not None:
        hass.states.async_set(MESSWERT, wert, KG)
    await hass.async_block_till_done()


async def test_ein_wiederhergestellter_messwert_zaehlt_nicht(hass, anlage, freezer):
    hass.states.async_set(MESSWERT, "2500", KG)
    sammler, *_ = await _beobachtet(hass, anlage, messwert=MESSWERT)
    vorher = sammler.archiv.lager(KESSEL)["gemessen"]

    freezer.move_to("2026-12-13T10:00:00+00:00")
    await _neustart(hass, sammler, "2500")
    await _takte(hass, sammler, freezer, 10)
    assert sammler.archiv.lager(KESSEL)["gemessen"] == vorher

    # Meldet der Sensor denselben Wert noch einmal, lebt er.
    hass.states.async_set(MESSWERT, "2500", KG)
    await _takte(hass, sammler, freezer, 5)
    assert sammler.archiv.lager(KESSEL)["gemessen"] != vorher


async def test_nach_lieferung_und_neustart_gilt_kein_alter_messwert(hass, anlage, freezer):
    hass.states.async_set(MESSWERT, "2000", KG)
    sammler, vorrat, _ = await _beobachtet(hass, anlage, messwert=MESSWERT)
    freezer.move_to("2026-12-11T10:00:00+00:00")
    await vorrat.async_geliefert(menge=3.0)
    await _neustart(hass, sammler, "2000")
    await _takte(hass, sammler, freezer, 10)
    assert _bestand(sammler) == 5.0

    hass.states.async_set(MESSWERT, "4900", KG)
    await hass.async_block_till_done()
    assert _bestand(sammler) == 4.9


@pytest.mark.parametrize("ausfall", ["unavailable", "unknown", None])
async def test_ausfall_und_loeschen_aendern_nichts(hass, anlage, freezer, ausfall):
    hass.states.async_set(MESSWERT, "2500", KG)
    hass.states.async_set(MIN, "off")
    sammler, *_ = await _beobachtet(hass, anlage, messwert=MESSWERT, min=MIN, min_bestand=0.8)
    await _takte(hass, sammler, freezer, 15)
    vorher = sammler.archiv.lager(KESSEL)
    for entitaet in (MESSWERT, MIN):
        if ausfall is None:
            hass.states.async_remove(entitaet)
        else:
            hass.states.async_set(entitaet, ausfall)
    await _takte(hass, sammler, freezer, 30)
    assert sammler.archiv.lager(KESSEL) == vorher


async def test_eine_umbenannte_entitaet_bleibt_dieselbe(hass, anlage, freezer):
    """Die Marke im Lager hängt am Register: „Min“ wird nach dem Umbenennen nicht neu gemerkt."""
    from homeassistant.helpers import entity_registry as er

    register = er.async_get(hass)
    alt = register.async_get_or_create("binary_sensor", "test", "min").entity_id
    hass.states.async_set(alt, "off")
    sammler, *_ = await _beobachtet(hass, anlage, min=alt, min_bestand=0.8)
    await _takte(hass, sammler, freezer, 15)

    neu = "binary_sensor.pellets_min"
    register.async_update_entity(alt, new_entity_id=neu)
    hass.states.async_remove(alt)
    hass.states.async_set(neu, "on")
    await _zuordnen(hass, sammler, min=neu, min_bestand=0.8)
    await _takte(hass, sammler, freezer, 15)
    assert _bestand(sammler) == 0.8


async def test_eine_entfernte_zuordnung_wirkt_nicht_weiter(hass, anlage, freezer):
    hass.states.async_set(MESSWERT, "2500", KG)
    hass.states.async_set(MIN, "off")
    sammler, *_ = await _beobachtet(
        hass, anlage, messwert=MESSWERT, voll=6.0, min=MIN, min_bestand=0.8
    )
    await _takte(hass, sammler, freezer, 15)
    await _zuordnen(hass, sammler)
    assert sammler.archiv.lager(KESSEL) == {"bestand": 4.0, "seit": "2026-12-01"}


async def test_ohne_zuordnung_bleibt_das_lager_unberuehrt(hass, anlage, freezer):
    sammler, *_ = await _beobachtet(hass, anlage)
    await _takte(hass, sammler, freezer, 70)
    assert sammler.archiv.lager(KESSEL) == {"bestand": 4.0, "seit": "2026-12-01"}


async def test_ohne_antwort_der_steuerung_zaehlt_der_sensor_weiter(hass, anlage, freezer):
    hass.states.async_set(MIN, "off")
    sammler, *_ = await _beobachtet(hass, anlage, min=MIN, min_bestand=0.8)
    await _takte(hass, sammler, freezer, 15)
    sammler.coordinator.last_update_success = False
    hass.states.async_set(MIN, "on")
    await _takte(hass, sammler, freezer, 15)
    assert _bestand(sammler) == 0.8


async def test_eine_fremde_einheit_wird_gemeldet_bis_sie_wieder_passt(hass, anlage, freezer):
    hass.states.async_set(MESSWERT, "2500", KG)
    sammler, *_ = await _beobachtet(hass, anlage, messwert=MESSWERT)
    hass.states.async_set(MESSWERT, "180", {"unit_of_measurement": "cm"})
    await hass.async_block_till_done()
    assert sammler.archiv.lager(KESSEL)["einheit_fremd"] is True
    assert _bestand(sammler) == 2.5
    # Ein Ausfall sagt nichts über die Einheit.
    hass.states.async_set(MESSWERT, "unavailable")
    await hass.async_block_till_done()
    assert sammler.archiv.lager(KESSEL)["einheit_fremd"] is True
    hass.states.async_set(MESSWERT, "2400", KG)
    await hass.async_block_till_done()
    assert "einheit_fremd" not in sammler.archiv.lager(KESSEL)


async def test_prozent_ohne_vollen_bestand_wird_gemeldet(hass, anlage, freezer):
    hass.states.async_set(MESSWERT, "2500", KG)
    sammler, *_ = await _beobachtet(hass, anlage, messwert=MESSWERT)
    hass.states.async_set(MESSWERT, "40", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert sammler.archiv.lager(KESSEL)["voll_fehlt"] is True
    assert _bestand(sammler) == 2.5
    hass.states.async_set(MESSWERT, "2400", KG)
    await hass.async_block_till_done()
    assert "voll_fehlt" not in sammler.archiv.lager(KESSEL)


async def test_ein_falsches_min_laesst_sich_loeschen(hass, anlage, freezer):
    """Der Dienst löscht den Eintrag von „Min“; ändern lässt er sich nicht, und geschrieben wird nichts."""
    from homeassistant.exceptions import ServiceValidationError

    hass.states.async_set(MIN, "off")
    sammler, vorrat, client = await _beobachtet(hass, anlage, min=MIN, min_bestand=0.5)
    davor = _bestand(sammler)
    await _takte(hass, sammler, freezer, 15)
    hass.states.async_set(MIN, "on")
    await _takte(hass, sammler, freezer, 15)
    assert _bestand(sammler) == 0.5 != davor
    kennung = sammler.archiv.lager(KESSEL)["lieferungen"][-1]["id"]
    with pytest.raises(ServiceValidationError):
        await vorrat.async_lieferung_aendern(kennung, menge=2.0)
    await vorrat.async_lieferung_loeschen(kennung)
    assert _bestand(sammler) == davor and client.geschrieben == []


async def test_eine_lieferung_auf_den_alten_stand_geht_hinaus(hass, anlage, freezer):
    """Mit Rest und Menge steht am selben Tag wieder derselbe Bestand; befüllt ist das Lager trotzdem."""
    _, vorrat, client = await _beobachtet(hass, anlage)
    for _ in range(2):
        await vorrat.async_geliefert(menge=3.0, rest=2.0)
    assert client.geschrieben == [(WARNLEVEL, "5.0")] * 2


async def test_vor_min_nachgetragen_geht_nichts_an_die_steuerung(hass, anlage, freezer):
    """`43/77` Warnlevel Lagerraum setzte den Befüllgrad sonst auf 100 %, obwohl fast nichts da ist."""
    hass.states.async_set(MIN, "off")
    sammler, vorrat, client = await _beobachtet(hass, anlage, min=MIN, min_bestand=0.5)
    # 7,0 t in neun Tagen gerechnet; „Min“ lernt aus 3,5 t.
    waerme = {"kwh": 7 / 9 * 4800 * 0.8}
    sammler.archiv.tage_k[KESSEL] = {f"2026-12-{tag:02}": waerme for tag in range(2, 11)}
    await _takte(hass, sammler, freezer, 15)
    hass.states.async_set(MIN, "on")
    await _takte(hass, sammler, freezer, 15)
    assert _bestand(sammler) == 0.5
    [gelernt] = sammler.archiv.lager(KESSEL)["korrekturen"]

    await vorrat.async_geliefert(menge=3.0, tag=date(2026, 12, 5))
    [neu] = sammler.archiv.lager(KESSEL)["korrekturen"]
    assert neu > gelernt and _bestand(sammler) == 0.5
    kennung = sammler.archiv.lager(KESSEL)["lieferungen"][0]["id"]
    await vorrat.async_lieferung_aendern(kennung, menge=2.0)
    await vorrat.async_lieferung_loeschen(kennung)
    assert sammler.archiv.lager(KESSEL)["korrekturen"] == [gelernt]
    assert client.geschrieben == []

    # Eine Lieferung nach „Min“ geht hinaus.
    freezer.move_to("2026-12-11T10:00:00+00:00")
    await vorrat.async_geliefert(menge=3.0)
    assert client.geschrieben == [(WARNLEVEL, "3.5")]


async def test_die_lieferung_zu_max_geht_hinaus(hass, anlage, freezer):
    """„Max“ schreibt nichts; von der Befüllung erfährt die Steuerung erst mit der Eintragung."""
    hass.states.async_set(MAX, "off")
    sammler, vorrat, client = await _beobachtet(hass, anlage, max=MAX, voll=5.0)
    await _takte(hass, sammler, freezer, 15)
    hass.states.async_set(MAX, "on")
    await _takte(hass, sammler, freezer, 15)
    assert client.geschrieben == []
    await vorrat.async_geliefert(menge=3.0)
    assert client.geschrieben == [(WARNLEVEL, "5.0")]


async def test_nach_der_lieferung_gemessen_geht_der_messwert_hinaus(hass, anlage, freezer):
    sammler, vorrat, client = await _beobachtet(hass, anlage, messwert=MESSWERT)
    sammler.archiv.lager_setzen(KESSEL, {})
    for tag, wert in (("10T18", "5500"), ("11T10", "5450"), ("12T10", "5400")):
        freezer.move_to(f"2026-12-{tag}:00:00+00:00")
        hass.states.async_set(MESSWERT, wert, KG)
        await hass.async_block_till_done()
    await vorrat.async_geliefert(menge=4.0, tag=date(2026, 12, 10))
    assert client.geschrieben == [(WARNLEVEL, "5.4")]


async def test_ein_ueberholtes_max_faellt_beim_start_weg(hass, anlage, freezer):
    hass.states.async_set(MAX, "off")
    sammler, _, _ = await _beobachtet(hass, anlage, max=MAX, voll=5.0)
    alt = {"bestand": 2.0, "seit": "2026-12-09", "lieferung_zaehler": 1}
    voll = {"bestand": 5.0, "seit": "2026-12-01", "zaehler": 0}
    sammler.archiv.lager_setzen(KESSEL, alt | {"max": voll})
    await _zuordnen(hass, sammler, max=MAX, voll=5.0)
    assert _bestand(sammler) == 2.0


def _min_erreicht(a):
    """3 t am Start, „Min“ am Tag 80 mit 0,5 t: gelernt 0,625."""
    a.liefern(0, 3.0)
    a.melden(0, "min", False, 0.5)
    a.melden(79.5, "min", False, 0.5)
    a.melden(80, "min", True, 0.5)


def _hinter_min(a):
    _min_erreicht(a)
    a.liefern(81, 3.0)


def _vor_min(a):
    _min_erreicht(a)
    a.liefern(81, 3.0, liefertag=30)


def _max_erreicht(a):
    """„Max“ am Tag 80 mit 6 t; gerechnet lag noch 1 t im Lager."""
    a.liefern(0, 5.0)
    a.melden(79.9, "max", False, 6.0)
    a.melden(80, "max", True, 6.0)


def _hinter_max(a):
    _max_erreicht(a)
    a.liefern(81, 5.0)


def _vor_max(a):
    _max_erreicht(a)
    a.liefern(82, 5.0, liefertag=80)


def _max_vor_min(a):
    """Die Lieferung zu „Max“; „Min“ am Tag 160 lernte ab „Max“."""
    _max_erreicht(a)
    a.liefern(80, 2.0)
    a.melden(80.5, "min", False, 1.6)
    a.melden(159.6, "min", False, 1.6)
    a.melden(160, "min", True, 1.6)


def _gemessen(a, *werte):
    from custom_components.heatnexus.befund import lagersensor

    for nr, wert in werte:
        a.lager = lagersensor.messen(a.lager, wert, _l.tag(nr))


def _heute_statt_vorgestern(a):
    """5 t am Tag 80 geliefert, am Tag 82 mit diesem Datum eingetragen; danach wieder gemessen."""
    _gemessen(a, (79, 1.0), (80.1, 6.0), (81, 5.95), (82, 5.9))
    a.liefern(82, 5.0)
    _gemessen(a, (82.1, 5.9))


def _vorgestern_statt_gestern(a):
    _gemessen(a, (79, 1.0), (80, 0.95), (81, 5.9), (82, 5.85))
    a.liefern(82, 5.0, liefertag=80)


@pytest.mark.parametrize(
    ("aufbau", "heute", "nach", "vorrat_neu", "gelernt"),
    [
        (_hinter_min, 82, 30, 0.4, [1.375]),
        (_vor_min, 82, 81, 3.44, [0.625]),
        (_hinter_max, 82, 80, 5.9, []),
        (_vor_max, 82, 81, 6.0, []),
        (_max_vor_min, 160, 100, 1.6, [1.6]),
        (_heute_statt_vorgestern, 82, 80, 5.9, []),
        (_vorgestern_statt_gestern, 82, 81, 5.85, []),
    ],
    ids=lambda wert: wert.__name__.strip("_") if callable(wert) else None,
)
async def test_ein_liefertag_ueber_den_sensor_hinweg_zaehlt_wie_neu_eingetragen(
    hass, anlage, freezer, aufbau, heute, nach, vorrat_neu, gelernt
):
    from custom_components.heatnexus.befund import brennstoff

    sammler, vorrat, _ = await _beobachtet(hass, anlage)
    archiv, werte = sammler.archiv, sammler.coordinator.data["oids"]
    a = _l.Anlage(brennstoff)
    aufbau(a)
    freezer.move_to(f"{_l.tag(heute).date()}T10:00:00+00:00")
    for nr in range(heute + 1):
        archiv.zaehler_setzen(KESSEL, _l.tag(nr).date().isoformat(), nr * _l.JE_TAG)
    kennung = max(e["id"] for e in a.lager["lieferungen"] if e["menge"])
    menge = next(e["menge"] for e in a.lager["lieferungen"] if e["id"] == kennung)

    async def danach(*schritte):
        archiv.lager_setzen(KESSEL, deepcopy(a.lager))
        werte[WARNLEVEL] = "1.7"
        for schritt in schritte:
            await schritt()
        return archiv.lager(KESSEL), werte[WARNLEVEL]

    tag = _l.tag(nach).date()
    geaendert, warnlevel = await danach(lambda: vorrat.async_lieferung_aendern(kennung, tag=tag))
    neu, warnlevel_neu = await danach(
        lambda: vorrat.async_lieferung_loeschen(kennung),
        lambda: vorrat.async_geliefert(menge=menge, tag=tag),
    )
    assert geaendert == neu
    assert geaendert["korrekturen"] == gelernt
    verbrauch = {t: v * brennstoff.korrektur(geaendert) for t, v in _l.roh(heute).items()}
    assert brennstoff.bestand(geaendert, verbrauch) == pytest.approx(vorrat_neu, abs=0.01)
    # Neu eingetragen geht der Stand immer hinaus, beim Ändern nur ein anderer.
    unveraendert = brennstoff.bestand(a.lager, a.verbrauch(heute)) == vorrat_neu
    assert warnlevel == ("1.7" if unveraendert else warnlevel_neu)


async def test_ohne_sensor_aendert_ein_neuer_liefertag_nur_den_tag(hass, anlage, freezer):
    from custom_components.heatnexus.befund import brennstoff

    sammler, vorrat, client = await _beobachtet(hass, anlage)
    a = _l.Anlage(brennstoff)
    a.liefern(0, 3.0)
    a.liefern(50, 0.0, rest=1.0)
    a.liefern(60, 4.0)
    freezer.move_to(f"{_l.tag(82).date()}T10:00:00+00:00")
    sammler.archiv.lager_setzen(KESSEL, deepcopy(a.lager))
    await vorrat.async_lieferung_aendern(3, tag=_l.tag(20).date())
    neu = sammler.archiv.lager(KESSEL)
    assert neu["lieferungen"][2].pop("tag") == _l.tag(20).date().isoformat()
    alt = deepcopy(a.lager)
    del alt["lieferungen"][2]["tag"]
    assert neu == alt and client.geschrieben == []


async def test_ohne_gemeldeten_brennstoff_wartet_der_sensor(hass, anlage, freezer, monkeypatch):
    """Eine PuroWIN ohne gemeldeten Brennstoff: Die Lagereinheit steht noch nicht fest."""
    from custom_components.heatnexus.befund import brennstofflauf

    unbekannt = True
    monkeypatch.setattr(brennstofflauf, "brennstoff_unbekannt", lambda *_: unbekannt)
    hass.states.async_set(MESSWERT, "2500", KG)
    sammler, *_ = await _beobachtet(hass, anlage, messwert=MESSWERT)
    assert "gemessen" not in sammler.archiv.lager(KESSEL)

    unbekannt = False
    await _takte(hass, sammler, freezer, 5)
    assert _bestand(sammler) == 2.5


async def test_bei_ausfall_gilt_der_zuletzt_gemeldete_brennstoff(
    hass, anlage, freezer, monkeypatch
):
    """Der Sensor misst in Srm; ohne Antwort der Steuerung passte die Einheit sonst nicht zu Pellets."""
    from custom_components.heatnexus.befund import brennstofflauf

    echt = brennstofflauf.vorgabe_mit_stand
    monkeypatch.setattr(
        brennstofflauf, "vorgabe_mit_stand", lambda *a: echt(*a) | {"art": "hackgut"}
    )
    hass.states.async_set(MESSWERT, "12", {"unit_of_measurement": "Srm"})
    sammler, *_ = await _beobachtet(hass, anlage, messwert=MESSWERT)
    assert "einheit_fremd" not in sammler.archiv.lager(KESSEL)
    assert _bestand(sammler) == 12.0
