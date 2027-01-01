"""Adaptive Heizkurve in Home Assistant: erst rechnen, dann schreiben, ausgeschaltet sofort zurück."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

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


def _programm_fest(monkeypatch, bis_wechsel: timedelta | None, soll: float = 21.0) -> None:
    """Programm-Soll und nächsten Schaltpunkt unabhängig von der Uhrzeit des Laufs."""
    from custom_components.heatnexus.automatik import zeitprogramm

    monkeypatch.setattr(zeitprogramm, "soll_um", lambda _b, _j: soll)
    monkeypatch.setattr(
        zeitprogramm,
        "naechster_wechsel",
        lambda _b, jetzt: None if bis_wechsel is None else jetzt + bis_wechsel,
    )


@pytest.mark.parametrize(
    ("bis_wechsel", "erwartet"),
    [
        (timedelta(minutes=40), [(f"{PREFIX}/3/4/0", "20.0"), (f"{PREFIX}/2/10/0", "40")]),
        (timedelta(minutes=10), []),
        (None, [(f"{PREFIX}/3/4/0", "20.0"), (f"{PREFIX}/2/10/0", "180")]),
    ],
)
async def test_die_vorgabe_endet_am_naechsten_schaltpunkt(
    hass, szenario, monkeypatch, bis_wechsel, erwartet
):
    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, bis_wechsel)
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == erwartet


@pytest.mark.parametrize(("rest", "erneuert"), [(5, True), (30, False)])
async def test_erneuert_wird_erst_kurz_vor_ablauf(hass, szenario, monkeypatch, rest, erneuert):
    from homeassistant.util import dt as dt_util

    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    await sz.laufzeit.auswerten()
    sz.geschrieben.clear()
    bis = dt_util.now() + timedelta(minutes=rest)
    sz.laufzeit.gedaechtnis = replace(sz.laufzeit.gedaechtnis, absenkung_bis=bis)
    await sz.laufzeit.auswerten()
    neu = [(f"{PREFIX}/3/4/0", "20.0"), (f"{PREFIX}/2/10/0", "180")]
    assert sz.geschrieben == (neu if erneuert else [])


@pytest.mark.parametrize(
    ("oids", "grund"),
    [
        ({"/2/9/0": "2"}, "Absenkbetrieb"),
        ({"/0/1/0": "20.5", "/3/7/0": "2"}, "Raumeinfluss der Steuerung aktiv"),
        ({"/0/1/0": "20.5"}, "Raumeinfluss der Steuerung aktiv"),
    ],
)
async def test_absenkbetrieb_und_raumeinfluss_lassen_sie_warten(
    hass, szenario, monkeypatch, oids, grund
):
    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    for adresse, wert in oids.items():
        sz.oids[f"{PREFIX}{adresse}"] = wert
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []
    assert sz.laufzeit.kurve_ergebnis.begruendung.startswith(grund)
    assert sz.laufzeit.kurve.verschiebung == -1.0


async def test_ohne_kompensation_zaehlt_der_raumfuehler_nicht(hass, szenario, monkeypatch):
    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    sz.oids[f"{PREFIX}/0/1/0"] = "20.5"
    sz.oids[f"{PREFIX}/3/7/0"] = "0"
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [(f"{PREFIX}/3/4/0", "20.0"), (f"{PREFIX}/2/10/0", "180")]


async def test_weicht_der_raumsoll_vom_programm_ab_beginnt_sie_nichts(hass, szenario, monkeypatch):
    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    sz.oids[f"{PREFIX}/1/1/0"] = "19.0"
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []


async def test_automatik_aus_beendet_die_vorgabe_der_heizkurve(hass, szenario, monkeypatch):
    from custom_components.heatnexus.automatik import regel

    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    await sz.laufzeit.auswerten()
    sz.geschrieben.clear()
    sz.laufzeit.konfig = {**sz.laufzeit.konfig, "aktiv": False}
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [ha.ENDE]
    assert sz.laufzeit.zustand == regel.Zustand.AUS


async def test_beim_einrichten_mit_heizkurve_beginnen_die_sieben_tage(hass, szenario):
    from datetime import datetime

    from homeassistant.util import dt as dt_util

    sz = await szenario(einrichten=False)
    _thermostate(hass)
    await sz.einrichten(heizkurve={"aktiv": True, "raeume": RAEUME})
    gespeichert = sz.verwaltung._daten["heizkreise"][ha.HEIZKREIS]["konfig"]["heizkurve"]
    assert datetime.fromisoformat(gespeichert["seit"]) == dt_util.now()
    assert sz.laufzeit.kurve_anzeige()["schreibt_ab"] is not None


def test_zusammenfuehren_setzt_den_beginn_nur_beim_einschalten():
    from datetime import UTC, datetime

    from custom_components.heatnexus.automatik.verwaltung import _kurve_zusammenfuehren

    jetzt = datetime(2026, 12, 3, 10, tzinfo=UTC)
    an = {"heizkurve": {"aktiv": True, "raeume": RAEUME}}
    neu = _kurve_zusammenfuehren({}, an, jetzt)
    assert neu["heizkurve"]["seit"] == jetzt.isoformat()
    frueher = {"heizkurve": {**an["heizkurve"], "seit": "2026-11-01T10:00:00+00:00"}}
    weiter = _kurve_zusammenfuehren(frueher, {"heizkurve": {"alle": True}}, jetzt)
    assert weiter["heizkurve"]["seit"] == "2026-11-01T10:00:00+00:00"
    assert _kurve_zusammenfuehren({}, {"modus": "schalten"}, jetzt) == {"modus": "schalten"}


def test_aus_und_wieder_an_verwirft_das_nachspiel():
    """Alte Tage gelten nicht für einen neuen Beginn; ohne neues Nachspiel sind es sieben Tage."""
    from datetime import UTC, datetime

    from custom_components.heatnexus.automatik.verwaltung import _kurve_zusammenfuehren

    jetzt = datetime(2026, 12, 9, 10, tzinfo=UTC)
    vorlauf = {
        "von": "2026-11-24T10:00:00+00:00",
        "bis": "2026-12-01T10:00:00+00:00",
        "tage": 7,
        "grund": None,
    }
    an = {"aktiv": True, "raeume": RAEUME, "seit": vorlauf["bis"], "vorlauf": vorlauf}
    weiter = _kurve_zusammenfuehren({"heizkurve": an}, {"heizkurve": {"alle": True}}, jetzt)
    assert weiter["heizkurve"]["vorlauf"] == vorlauf
    aus = _kurve_zusammenfuehren({"heizkurve": an}, {"heizkurve": {"aktiv": False}}, jetzt)
    wieder = _kurve_zusammenfuehren(aus, {"heizkurve": {"aktiv": True}}, jetzt)
    assert "vorlauf" not in wieder["heizkurve"]
    neu_an = {**an, "aktiv": True}
    direkt = _kurve_zusammenfuehren(
        {"heizkurve": {**an, "aktiv": False}}, {"heizkurve": neu_an}, jetzt
    )
    assert "vorlauf" not in direkt["heizkurve"]
    assert direkt["heizkurve"]["seit"] == jetzt.isoformat()


async def test_sicherheit_ohne_eingriff_haelt_die_heizkurve_an(hass, szenario, monkeypatch):
    from custom_components.heatnexus.automatik import regel

    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    hass.states.async_set("sensor.wohnzimmer", "15.0", {"device_class": "temperature"})
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []
    assert sz.laufzeit.zustand == regel.Zustand.SICHERHEIT
    assert sz.laufzeit.kurve.verschiebung == 0.0


async def test_ausgeschaltet_liest_sie_die_kompensation_nicht_mehr(hass, szenario, monkeypatch):
    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    sz.oids[f"{PREFIX}/0/1/0"] = "20.5"
    sz.oids[f"{PREFIX}/3/7/0"] = "0"
    abgemeldet: list[str] = []
    monkeypatch.setattr(
        sz.coordinator.client,
        "unregister_poll_oid",
        lambda oid, klasse=None: abgemeldet.append(oid),
    )
    await sz.laufzeit.auswerten()
    sz.laufzeit.konfig = {**sz.laufzeit.konfig, "heizkurve": {"aktiv": False, "raeume": RAEUME}}
    await sz.laufzeit.auswerten()
    assert abgemeldet == [f"{PREFIX}/3/7/0"]


def _bereich_zuweisen(hass, kennung: str, bereich: str | None) -> None:
    from homeassistant.helpers import area_registry as ar
    from homeassistant.helpers import entity_registry as er

    register = er.async_get(hass)
    domain, name = kennung.split(".")
    if register.async_get(kennung) is None:
        # Ein vorhandener Zustand belegt die Kennung; ohne ihn bekommt der Eintrag genau sie.
        zustand = hass.states.get(kennung)
        hass.states.async_remove(kennung)
        register.async_get_or_create(domain, "test", name, suggested_object_id=name)
        if zustand is not None:
            hass.states.async_set(kennung, zustand.state, zustand.attributes)
    area_id = None
    if bereich is not None:
        bereiche = ar.async_get(hass)
        area_id = (bereiche.async_get_area_by_name(bereich) or bereiche.async_create(bereich)).id
    register.async_update_entity(kennung, area_id=area_id)


@pytest.mark.parametrize(
    ("ofen_bereich", "zustand", "erwartet"),
    [
        ("Bad", "on", {"climate.bad"}),
        ("Bad", "off", set()),
        (None, "on", set(RAEUME)),
    ],
)
async def test_ein_liefernder_ofen_markiert_die_raeume_seines_bereichs(
    hass, szenario, monkeypatch, ofen_bereich, zustand, erwartet
):
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus import waermequelle

    sz = await _mit_kurve(hass, szenario, tage=8)
    ofen = ha._quelle(hass, zustand)
    monkeypatch.setattr(waermequelle, "bauart", lambda _hass, k: "ofen" if k == ofen else None)
    sz.laufzeit.konfig = {**sz.laufzeit.konfig, "vorrang": [ofen]}
    _bereich_zuweisen(hass, ofen, ofen_bereich)
    _bereich_zuweisen(hass, "climate.bad", "Bad")
    _bereich_zuweisen(hass, "climate.kueche", "Küche")

    proben = sz.laufzeit._kurve_proben(dt_util.now())

    assert {k for k, p in proben.items() if p.fremdwaerme} == erwartet


async def test_eine_andere_fremdwaerme_markiert_keinen_raum(hass, szenario, monkeypatch):
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus import waermequelle

    sz = await _mit_kurve(hass, szenario, tage=8)
    solar = ha._quelle(hass, "on")
    monkeypatch.setattr(waermequelle, "bauart", lambda _hass, k: "solar" if k == solar else None)
    sz.laufzeit.konfig = {**sz.laufzeit.konfig, "vorrang": [solar]}

    proben = sz.laufzeit._kurve_proben(dt_util.now())

    assert not any(p.fremdwaerme for p in proben.values())


def _geraet_im_bereich(hass, kennung: str, bereich: str) -> None:
    """Die Entität ohne eigenen Bereich an einem Gerät, das im Bereich steht."""
    from homeassistant.helpers import area_registry as ar
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    _bereich_zuweisen(hass, kennung, None)
    eintrag = MockConfigEntry(domain="test")
    eintrag.add_to_hass(hass)
    bereiche = ar.async_get(hass)
    area_id = (bereiche.async_get_area_by_name(bereich) or bereiche.async_create(bereich)).id
    geraete = dr.async_get(hass)
    geraet = geraete.async_get_or_create(
        config_entry_id=eintrag.entry_id, identifiers={("test", kennung)}
    )
    geraete.async_update_device(geraet.id, area_id=area_id)
    er.async_get(hass).async_update_entity(kennung, device_id=geraet.id)


async def _ofen_szenario(hass, szenario, monkeypatch, oefen: dict[str, str]):
    """Kurve mit den Öfen `{kennung: zustand}` als Vorrang."""
    from custom_components.heatnexus import waermequelle

    sz = await _mit_kurve(hass, szenario, tage=8)
    for kennung, zustand in oefen.items():
        hass.states.async_set(kennung, zustand)
    monkeypatch.setattr(waermequelle, "bauart", lambda _hass, k: "ofen" if k in oefen else None)
    sz.laufzeit.konfig = {**sz.laufzeit.konfig, "vorrang": list(oefen)}
    return sz


def _ofenraeume(sz) -> set[str]:
    from homeassistant.util import dt as dt_util

    return {k for k, p in sz.laufzeit._kurve_proben(dt_util.now()).items() if p.fremdwaerme}


async def test_der_bereich_am_geraet_genuegt_fuer_ofen_und_thermostat(hass, szenario, monkeypatch):
    sz = await _ofen_szenario(hass, szenario, monkeypatch, {"binary_sensor.kachelofen": "on"})
    _geraet_im_bereich(hass, "binary_sensor.kachelofen", "Bad")
    _geraet_im_bereich(hass, "climate.bad", "Bad")
    _bereich_zuweisen(hass, "climate.kueche", "Küche")

    assert _ofenraeume(sz) == {"climate.bad"}


@pytest.mark.parametrize("registriert", [True, False])
async def test_ein_thermostat_ohne_bereich_ist_kein_ofenraum(
    hass, szenario, monkeypatch, registriert
):
    sz = await _ofen_szenario(hass, szenario, monkeypatch, {"binary_sensor.kachelofen": "on"})
    _bereich_zuweisen(hass, "binary_sensor.kachelofen", "Bad")
    if registriert:
        _bereich_zuweisen(hass, "climate.bad", None)
    _bereich_zuweisen(hass, "climate.kueche", "Küche")

    assert _ofenraeume(sz) == set()


@pytest.mark.parametrize(("zweiter", "erwartet"), [("on", set(RAEUME)), ("off", {"climate.bad"})])
async def test_ein_liefernder_ofen_ohne_bereich_unter_mehreren_gilt_fuer_alle(
    hass, szenario, monkeypatch, zweiter, erwartet
):
    oefen = {"binary_sensor.kachelofen": "on", "binary_sensor.kaminofen": zweiter}
    sz = await _ofen_szenario(hass, szenario, monkeypatch, oefen)
    _bereich_zuweisen(hass, "binary_sensor.kachelofen", "Bad")
    _bereich_zuweisen(hass, "binary_sensor.kaminofen", None)
    _bereich_zuweisen(hass, "climate.bad", "Bad")
    _bereich_zuweisen(hass, "climate.kueche", "Küche")

    assert _ofenraeume(sz) == erwartet


async def test_nach_geloeschtem_bereich_gilt_der_ofen_fuer_alle_raeume(hass, szenario, monkeypatch):
    from homeassistant.helpers import area_registry as ar

    sz = await _ofen_szenario(hass, szenario, monkeypatch, {"binary_sensor.kachelofen": "on"})
    _bereich_zuweisen(hass, "binary_sensor.kachelofen", "Wohnen")
    _bereich_zuweisen(hass, "climate.bad", "Bad")
    _bereich_zuweisen(hass, "climate.kueche", "Küche")
    assert _ofenraeume(sz) == set()

    bereiche = ar.async_get(hass)
    bereiche.async_delete(bereiche.async_get_area_by_name("Wohnen").id)
    await hass.async_block_till_done()

    assert _ofenraeume(sz) == set(RAEUME)


# --- Nachspiel aus dem Verlauf --------------------------------------------------


def _verlauf(hass, monkeypatch, vorher=None) -> list:
    """Der Rekorder hält zwölf Tage ruhige Thermostate und den Heizbetrieb; `vorher` läuft beim Lesen."""
    from homeassistant.core import State
    from homeassistant.helpers import entity_registry as er
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.automatik import kurvenachspiel

    betriebsart = (
        er.async_get(hass)
        .async_get_or_create("sensor", "heatnexus", f"{ha.HEIZKREIS}-2-9-0")
        .entity_id
    )
    alt = dt_util.utcnow() - timedelta(days=12)
    attribute = {"current_temperature": 21.0, "temperature": 21.0, "heating_power": 20.0}
    zeilen = {k: [State(k, "heat", attribute, last_updated=alt)] for k in RAEUME}
    zeilen[betriebsart] = [State(betriebsart, "Heizbetrieb", last_updated=alt)]
    aufrufe = []

    async def lesen(_hass, eingaben):
        aufrufe.append(eingaben)
        if vorher is not None and len(aufrufe) == 1:
            vorher()
        return zeilen

    monkeypatch.setattr(kurvenachspiel, "lesen", lesen)
    hass.config.components.add("recorder")
    return aufrufe


async def _nachspielen(hass, sz) -> None:
    await sz.laufzeit.auswerten()
    await hass.async_block_till_done(wait_background_tasks=True)


def _nachgespielt(sz) -> list[dict]:
    return [e for e in sz.laufzeit.steller.stand.protokoll if e.get("nachgespielt")]


def _zusammenfassungen(sz) -> list[str]:
    return [
        e["text"]
        for e in sz.laufzeit.steller.stand.protokoll
        if e["text"].startswith(("Aus dem Verlauf", "Kein Rekorder"))
    ]


async def test_mit_sieben_tagen_verlauf_schreibt_sie_sofort(hass, szenario, monkeypatch):
    from datetime import datetime

    from homeassistant.util import dt as dt_util

    sz = await _mit_kurve(hass, szenario, tage=0)
    _programm_fest(monkeypatch, None)
    _verlauf(hass, monkeypatch)
    await _nachspielen(hass, sz)

    assert sz.laufzeit.konfig["heizkurve"]["vorlauf"]["tage"] == 7
    assert sz.laufzeit.kurve_schreibt(dt_util.now()) is True
    assert sz.laufzeit.kurve.verschiebung == -1.0
    eintraege = _nachgespielt(sz)
    assert eintraege and {e["art"] for e in eintraege} == {"haette"}
    zeiten = [datetime.fromisoformat(e["zeit"]) for e in sz.laufzeit.steller.stand.protokoll]
    assert zeiten == sorted(zeiten, reverse=True)
    assert _zusammenfassungen(sz)[0].endswith(
        "Ab sofort stellt die Automatik die Heizkurve selbst."
    )
    gespeichert = sz.verwaltung._daten["heizkreise"][ha.HEIZKREIS]["konfig"]["heizkurve"]
    assert gespeichert["vorlauf"]["tage"] == 7


async def test_ohne_rekorder_bleiben_sieben_tage_und_ein_neustart_spielt_nicht_neu(hass, szenario):
    sz = await _mit_kurve(hass, szenario, tage=0)
    await _nachspielen(hass, sz)

    vorlauf = sz.laufzeit.konfig["heizkurve"]["vorlauf"]
    assert (vorlauf["tage"], vorlauf["grund"]) == (0, "rekorder")
    assert sz.laufzeit.kurve_anzeige()["schreibt"] is False
    neu = await sz.neu_starten(sz.laufzeit.als_dict())
    await neu.auswerten()
    assert len(_zusammenfassungen(sz)) == 1


async def test_eine_laufende_woche_wird_einmal_nachgespielt_und_behaelt_ihren_stand(
    hass, szenario, monkeypatch
):
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.automatik import heizkurve

    sz = await _mit_kurve(hass, szenario, tage=3, modus="beobachten")
    sz.laufzeit.kurve = heizkurve.Stand(verschiebung=-0.5, letzter_schritt=dt_util.now())
    aufrufe = _verlauf(hass, monkeypatch)
    await _nachspielen(hass, sz)
    await _nachspielen(hass, sz)

    assert len(aufrufe) == 1
    assert sz.laufzeit.kurve.verschiebung == -0.5
    assert _nachgespielt(sz)
    assert sz.laufzeit.kurve_anzeige()["schreibt_ab"] == sz.laufzeit.kurve_anzeige()["seit"]


async def test_ein_raumwechsel_waehrend_des_nachspiels_verwirft_es(hass, szenario, monkeypatch):
    sz = await _mit_kurve(hass, szenario, tage=0)

    def wechseln():
        k = sz.laufzeit.konfig["heizkurve"]
        sz.laufzeit.konfig["heizkurve"] = {**k, "raeume": ["climate.bad"]}

    aufrufe = _verlauf(hass, monkeypatch, vorher=wechseln)
    await _nachspielen(hass, sz)

    assert [e.raeume for e in aufrufe] == [tuple(RAEUME), ("climate.bad",)]
    assert len(_zusammenfassungen(sz)) == 1
    assert sz.laufzeit.konfig["heizkurve"]["vorlauf"]["tage"] == 7


async def test_eine_abgelaufene_woche_liest_nichts_und_schreibt_nichts_ins_protokoll(
    hass, szenario, monkeypatch
):
    from homeassistant.util import dt as dt_util

    sz = await _mit_kurve(hass, szenario, tage=7)
    aufrufe = _verlauf(hass, monkeypatch)
    await _nachspielen(hass, sz)

    vorlauf = sz.laufzeit.konfig["heizkurve"]["vorlauf"]
    assert (aufrufe, vorlauf["tage"], vorlauf["grund"]) == ([], 0, "abgelaufen")
    assert [e["art"] for e in sz.laufzeit.steller.stand.protokoll] == ["geschrieben"]
    assert sz.laufzeit.kurve_schreibt(dt_util.now()) is True


async def test_heute_gelten_nur_betriebswahl_und_raumeinfluss(hass, szenario, monkeypatch):
    sz = await _mit_kurve(hass, szenario, tage=0)
    sz.oids[f"{PREFIX}/1/2/0"] = "0"
    aufrufe = _verlauf(hass, monkeypatch)
    await _nachspielen(hass, sz)

    assert aufrufe[0].warten_heute is None
    assert {"Absenkbetrieb", "Setback mode", "Nachtverlaging"} <= aufrufe[0].absenkbetrieb
    assert _nachgespielt(sz)


@pytest.mark.parametrize(
    ("lesen_wirft", "grund"), [(False, "frist"), (True, "fehler")], ids=["frist", "fehler"]
)
async def test_frist_und_lesefehler_lassen_sieben_tage(
    hass, szenario, monkeypatch, caplog, lesen_wirft, grund
):
    from custom_components.heatnexus.automatik import kurvenachspiel

    sz = await _mit_kurve(hass, szenario, tage=0)
    _verlauf(hass, monkeypatch)

    async def lesen(_hass, _eingaben):
        # So endet `asyncio.timeout` nach Ablauf der Frist.
        raise OSError("Rekorder belegt") if lesen_wirft else TimeoutError

    monkeypatch.setattr(kurvenachspiel, "lesen", lesen)
    await _nachspielen(hass, sz)

    vorlauf = sz.laufzeit.konfig["heizkurve"]["vorlauf"]
    assert (vorlauf["tage"], vorlauf["grund"]) == (0, grund)
    assert _nachgespielt(sz) == []
    assert ("Verlauf der Heizkurve nicht lesbar" in caplog.text) is lesen_wirft


async def test_ein_fehler_beim_uebernehmen_gilt_als_grund_ohne_neuen_versuch(
    hass, szenario, monkeypatch, caplog
):
    from custom_components.heatnexus.automatik import kurvenachspiel

    def zusammenfassung(*_args):
        raise ValueError("kaputt")

    sz = await _mit_kurve(hass, szenario, tage=0)
    aufrufe = _verlauf(hass, monkeypatch)
    monkeypatch.setattr(kurvenachspiel, "zusammenfassung", zusammenfassung)
    await _nachspielen(hass, sz)
    await _nachspielen(hass, sz)

    vorlauf = sz.laufzeit.konfig["heizkurve"]["vorlauf"]
    assert (vorlauf["tage"], vorlauf["grund"]) == (0, "fehler")
    assert len(aufrufe) == 1
    assert "Nachspiel der Heizkurve nicht übernommen: kaputt" in caplog.text


@pytest.mark.parametrize(("minuten", "verschiebung"), [(110, -1.0), (130, -0.5)])
async def test_nur_in_den_ersten_zwei_stunden_ersetzt_das_nachspiel_den_stand(
    hass, szenario, monkeypatch, minuten, verschiebung
):
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.automatik import heizkurve

    sz = await _mit_kurve(hass, szenario, tage=0)
    seit = dt_util.now() - timedelta(minutes=minuten)
    sz.laufzeit.konfig["heizkurve"]["seit"] = seit.isoformat()
    sz.laufzeit.kurve = heizkurve.Stand(verschiebung=-0.5, letzter_schritt=dt_util.now())
    _verlauf(hass, monkeypatch)
    await _nachspielen(hass, sz)

    assert sz.laufzeit.konfig["heizkurve"]["vorlauf"]["tage"] == 7
    assert sz.laufzeit.kurve.verschiebung == verschiebung


async def test_im_fruehjahr_endet_die_vorgabe_am_schaltpunkt(hass, szenario):
    """Um 2 Uhr fehlt eine Stunde: Bis zum Schaltpunkt um 4 Uhr sind es ab 1 Uhr zwei Stunden."""
    from zoneinfo import ZoneInfo

    from custom_components.heatnexus.automatik import heizkurve, regel

    sz = await _mit_kurve(hass, szenario, tage=8)
    laufzeit = sz.laufzeit
    jetzt = datetime(2026, 3, 29, 1, 0, tzinfo=ZoneInfo("Europe/Berlin"))
    alle = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
    punkte = [{"time": "04:00", "value": 20}, {"time": "22:00", "value": 21}]
    lage = regel.Lage(jetzt=jetzt, soll=21.0, at_steuerung=5.0)
    ruhe = regel.Entscheidung(regel.Zustand.PROGRAMM, (), "", regel.Gedaechtnis())
    kurve = heizkurve.Ergebnis(heizkurve.Stand(verschiebung=-1.0), heizkurve.Spuren(), "")
    e = laufzeit._kurve_vorgabe(ruhe, lage, [{"weekdays": alle, "switchPoints": punkte}], kurve)

    assert e.aktionen[0].minuten == 120
    assert e.gedaechtnis.absenkung_bis == jetzt.replace(hour=4)


async def test_nach_dem_absenkbetrieb_schreibt_sie_erst_nach_dem_aufheizen(
    hass, szenario, monkeypatch, freezer
):
    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    sz.oids[f"{PREFIX}/2/9/0"] = "2"
    await sz.laufzeit.auswerten()
    sz.oids[f"{PREFIX}/2/9/0"] = "1"
    freezer.tick(timedelta(minutes=5))
    _thermostate(hass)
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == []
    freezer.tick(timedelta(hours=2))
    _thermostate(hass, 21.0)
    await sz.laufzeit.auswerten()
    assert sz.geschrieben == [(f"{PREFIX}/3/4/0", "20.0"), (f"{PREFIX}/2/10/0", "180")]


@pytest.mark.parametrize(("raumsoll", "verschiebung"), [("22.0", -0.5), ("18.0", -1.0)])
async def test_nur_waermer_von_hand_nimmt_eine_stufe_zurueck(
    hass, szenario, monkeypatch, freezer, raumsoll, verschiebung
):
    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    await sz.laufzeit.auswerten()
    freezer.tick(timedelta(minutes=10))
    sz.oids[f"{PREFIX}/1/1/0"] = raumsoll
    sz.laufzeit._merken()
    await sz.laufzeit.auswerten(takt=True)
    assert sz.laufzeit.pausiert_bis is not None
    assert sz.laufzeit.kurve.verschiebung == verschiebung


async def test_die_behaglichkeit_gilt_an_der_heizkurve_nicht_als_waermer_gestellt(
    hass, szenario, monkeypatch, freezer
):
    """Von Hand ist nur die Dauer verlängert; `1/1` liegt um `3/58` über der eigenen Vorgabe."""
    sz = await _mit_kurve(hass, szenario, tage=8)
    _programm_fest(monkeypatch, None)
    await sz.laufzeit.auswerten()
    g = sz.laufzeit.gedaechtnis
    sz.laufzeit.gedaechtnis = replace(g, absenkung_korrektur=0.5)
    sz.laufzeit._korrektur_zaehlt = True
    freezer.tick(timedelta(minutes=10))
    sz.oids[f"{PREFIX}/1/1/0"] = f"{g.absenkung_soll + 0.5:.1f}"
    sz.oids[f"{PREFIX}/2/10/0"] = "700"
    sz.laufzeit._merken()
    await sz.laufzeit.auswerten(takt=True)
    assert sz.laufzeit.pausiert_bis is not None
    assert sz.laufzeit.kurve.verschiebung == -1.0
