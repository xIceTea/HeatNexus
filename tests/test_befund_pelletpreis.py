"""Pelletpreis am Lager: Einheit, Vergleich, Lieferungen und Bestelltag, dazu der Weg durch Home Assistant."""

from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from .conftest import load_standalone, requires_ha
from .test_befund_lagerprognose import befund, reihen, vorrat_bis

PREIS = "sensor.pelletpreis"
OPTIONEN = {"pelletpreis_entitaet": PREIS}


@pytest.fixture(scope="module")
def pp():
    load_standalone("befund")
    return load_standalone("pelletpreis")


@pytest.fixture(scope="module")
def m():
    load_standalone("befund")
    return load_standalone("befund.lagerprognose"), load_standalone("befund.brennstoff")


@pytest.mark.parametrize(
    ("einheit", "waehrung", "wahl", "erwartet"),
    [
        ("€/t", "EUR", None, 1.0),
        ("EUR / kg", "EUR", None, 1000.0),
        ("CHF/t", "CHF", None, 1.0),
        # Eine erkannte Einheit geht der Wahl vor.
        ("€/kg", "EUR", "t", 1000.0),
        ("€", "EUR", "t", 1.0),
        ("€", "EUR", "kg", 1000.0),
        (None, "EUR", "t", 1.0),
        ("€", "EUR", None, None),
        # Eine andere Währung und eine fremde Einheit passen nicht, auch nicht mit Wahl.
        ("CHF/t", "EUR", "t", None),
        ("€/t", "CHF", "t", None),
        ("€", "CHF", "t", None),
        ("ct/kWh", "EUR", "t", None),
    ],
)
def test_die_einheit_bestimmt_den_faktor(pp, einheit, waehrung, wahl, erwartet):
    assert pp.faktor(einheit, waehrung, wahl) == erwartet


def test_vergleich_erst_ab_neunzig_tagen(pp):
    werte = [380.0] * 60 + [410.0] * 30
    assert pp.vergleich(werte[1:]) is None
    assert pp.vergleich(werte) == {"tief": 380.0, "mittel": 390.0, "hoch": 410.0}


def test_ein_ausfall_der_preisquelle_verfaelscht_den_vergleich_nicht(pp):
    assert pp.vergleich([400.0] * 90 + [0.0])["tief"] == 400.0
    assert pp.vergleich([400.0] * 89 + [0.0]) is None


def test_die_letzte_lieferung_ohne_preis_zaehlt_nur_fuer_die_kosten(pp, m):
    lager = {
        "lieferungen": [
            {"id": 1, "tag": "2026-03-14", "menge": 5.0, "preis": 1900.0},
            # Nachgetragen: Der Liefertag ordnet, nicht die Eintragung.
            {"id": 2, "tag": "2025-10-01", "menge": 6.0, "preis": 3000.0},
            {"id": 3, "tag": "2026-10-02", "menge": 4.0},
            {"id": 4, "tag": "2026-11-01", "menge": 0, "bestand": 3.0},
            {"id": 5, "tag": "2026-12-01", "menge": 0, "gemessen": "min"},
        ]
    }
    ergebnis = pp.lieferungen(m[1].lieferliste(lager), 418.0)
    assert ergebnis == {
        "lieferung": {"tag": "2026-03-14", "abstand": 10.0},
        "kosten": {"menge": 4.0, "preis": 1672.0},
    }
    assert pp.lieferungen([], 418.0) == {}


def test_bestelltag_aus_dem_kalten_verlauf_sonst_aus_der_vorschau(pp):
    assert pp.bestellen_bis({"datum": "2027-01-20", "kalt": "2027-01-05"}, 14) == date(2026, 12, 22)
    assert pp.bestellen_bis({"datum": "2027-01-20"}, 0) == date(2027, 1, 20)
    assert pp.bestellen_bis({}, 14) is None
    # Ein leeres Lager meldet jeden Tag „heute“; einen Bestelltag gibt es dann nicht mehr.
    assert pp.bestellen_bis({"leer": True, "datum": "2026-12-29"}, 14) is None


@pytest.mark.parametrize("anzahl", [120, 380])
@pytest.mark.parametrize("leer", [date(2027, 10, 20), date(2027, 12, 5), date(2028, 1, 16)])
def test_der_bestelltag_springt_am_ersten_september_nicht(pp, m, anzahl, leer):
    """Die gezeigte Spanne beginnt erst im September, der Bestelltag rechnet schon davor mit ihr."""
    tage = []
    for heute in (date(2027, 8, 31), date(2027, 9, 1)):
        b = befund(m[1], vorrat_bis(heute, leer), *reihen(heute, anzahl), heute)
        tage.append(pp.bestellen_bis(b.angaben, 14))
        assert tage[-1] < date.fromisoformat(b.angaben["datum"]) - timedelta(days=14)
    assert abs((tage[1] - tage[0]).days) <= 2


def test_der_bestelltag_bleibt_wenn_der_kessel_im_sommer_steht(pp, m):
    """Ohne volles Vorjahr und ohne Verbrauch fehlt die Vorschau, der kalte Verlauf aber nicht."""
    ende = date(2027, 4, 20)
    verbrauch, at = reihen(ende, 95)
    heute = date(2027, 6, 20)
    still = {(ende + timedelta(days=i)).isoformat(): 0.0 for i in range((heute - ende).days)}
    b = befund(m[1], 3.0, verbrauch | still, at, heute)
    assert b.angaben["ruht"] is True and "datum" not in b.angaben
    assert pp.bestellen_bis(b.angaben, 14) > heute


# --- Home Assistant ----------------------------------------------------------


def _anlage(art: str = "pellets", angaben: dict | None = None, optionen: dict | None = None):
    """Ein Sammler mit einem Kessel und einem Pelletofen als eigener Wärmequelle, samt Stand."""
    stand = {
        "abschnitte": [
            {"art": "brennstoff", "kennung": k, "befunde": [{"angaben": dict(angaben or {})}]}
            for k in ("kessel", "ofen")
        ]
    }
    ziel = SimpleNamespace(device_id="kessel", art=art)
    entry = SimpleNamespace(options=OPTIONEN if optionen is None else optionen)
    return SimpleNamespace(coordinator=[ziel], archiv=None, entry=entry), stand


@pytest.fixture
def lauf(monkeypatch):
    from custom_components.heatnexus.befund import brennstofflauf, pelletpreislauf

    monkeypatch.setattr(brennstofflauf, "kesselziele", lambda c: c)
    monkeypatch.setattr(brennstofflauf, "vorgabe_mit_stand", lambda _c, _a, z: {"art": z.art})
    return pelletpreislauf


@pytest.fixture
def verlauf(hass, monkeypatch):
    """Die Langzeitstatistik: 100 Tage zu 0,4; notiert jede Abfrage."""
    from custom_components.heatnexus.befund import statistik

    hass.config.components.add("recorder")
    stand = SimpleNamespace(werte=[0.3, *[0.4] * 98, 0.5], einheit="€/kg", abfragen=[])

    async def lesen(_hass, ids, arten, tage, schritt):
        stand.abfragen.append((*ids, *arten, tage, schritt))
        return {e: [{"mean": w} for w in stand.werte] for e in ids}

    async def einheit(_hass, _entity_id):
        return stand.einheit

    monkeypatch.setattr(statistik, "lesen", lesen)
    monkeypatch.setattr(statistik, "einheit", einheit)
    return stand


def _preis(hass, wert="0.42", einheit="€/kg", entity_id=PREIS, **attribute) -> None:
    attribute = {"state_class": "measurement", "unit_of_measurement": einheit} | attribute
    hass.states.async_set(entity_id, wert, attribute)


async def _einsetzen(hass, lauf, sammler, stand) -> dict | None:
    await lauf.einsetzen(hass, sammler, stand)
    kessel, ofen = (a["befunde"][0]["angaben"] for a in stand["abschnitte"])
    assert "pelletpreis" not in ofen
    return kessel.get("pelletpreis")


@requires_ha()
async def test_preis_vergleich_lieferung_und_bestelltag_je_kessel(hass, lauf, verlauf, freezer):
    freezer.move_to("2026-12-29 12:00:00+00:00")
    _preis(hass)
    angaben = {
        "datum": "2027-02-01",
        "kalt": "2027-01-10",
        "lieferungen": [{"id": 1, "tag": "2026-03-14", "menge": 5.0, "preis": 2000.0}],
    }
    preis = await _einsetzen(hass, lauf, *_anlage(angaben=angaben))
    jahr = preis.pop("jahr")
    assert {k: round(w) for k, w in jahr.items()} == {"tief": 300, "mittel": 400, "hoch": 500}
    assert preis == {
        "jetzt": 420.0,
        "lieferung": {"tag": "2026-03-14", "abstand": 5.0},
        "kosten": {"menge": 5.0, "preis": 2100.0},
        "bestellen_bis": "2026-12-27",
        "vorbei": True,
    }


@requires_ha()
@pytest.mark.parametrize(
    ("art", "optionen"), [("hackgut", OPTIONEN), ("pellets", {"pelletpreis_vorlauf": 7})]
)
async def test_hackgut_und_ohne_entitaet_zeigen_nichts(hass, lauf, verlauf, art, optionen):
    _preis(hass)
    anlage = _anlage(art, {"datum": "2027-02-01"}, optionen)
    assert await _einsetzen(hass, lauf, *anlage) is None
    assert not verlauf.abfragen


@requires_ha()
@pytest.mark.parametrize("wert", ["unavailable", "unknown", "0", None])
async def test_ohne_preis_bleibt_der_bestelltag(hass, lauf, verlauf, wert):
    if wert is not None:
        _preis(hass, wert, state_class=None)
    angaben = {"datum": "2099-02-01", "lieferungen": [{"tag": "2026-03-14", "menge": 5.0}]}
    preis = await _einsetzen(hass, lauf, *_anlage(angaben=angaben))
    assert preis == {"bestellen_bis": "2099-01-18", "vorbei": False}


@requires_ha()
@pytest.mark.parametrize("einheit", ["CHF/t", "€/Palette", "€"])
async def test_eine_fremde_oder_offene_einheit_ergibt_keinen_preis(hass, lauf, verlauf, einheit):
    _preis(hass, einheit=einheit)
    assert await _einsetzen(hass, lauf, *_anlage()) == {}


@requires_ha()
async def test_die_statistik_wird_einmal_am_tag_je_entitaet_und_einheit_gelesen(
    hass, lauf, verlauf, freezer
):
    freezer.move_to("2026-12-29 12:00:00+00:00")
    _preis(hass)
    for _ in range(2):
        await _einsetzen(hass, lauf, *_anlage())
    assert verlauf.abfragen == [(PREIS, "mean", 365, "day")]

    andere = "sensor.anderer_preis"
    _preis(hass, entity_id=andere)
    await _einsetzen(hass, lauf, *_anlage(optionen={"pelletpreis_entitaet": andere}))
    assert len(verlauf.abfragen) == 2
    # Eine neue Einheit fragt neu ab und vergleicht nicht mit Werten der alten.
    _preis(hass, "420", "€/t")
    assert "jahr" not in await _einsetzen(hass, lauf, *_anlage())
    assert len(verlauf.abfragen) == 3

    freezer.move_to("2026-12-30 12:00:00+00:00")
    _preis(hass)
    await _einsetzen(hass, lauf, *_anlage())
    assert len(verlauf.abfragen) == 4


@requires_ha()
@pytest.mark.parametrize(
    ("aenderung", "zustand", "grund"),
    [
        ({}, {}, None),
        ({}, {"state_class": "total"}, "ohne_mittel"),
        ({}, {"state_class": None}, "ohne_mittel"),
        ({"einheit": "€"}, {}, "andere_einheit"),
        ({"werte": [0.4] * 89}, {}, "zu_kurz"),
        ({"werte": [None] * 200}, {}, "zu_kurz"),
    ],
)
async def test_der_grund_ohne_vergleich(hass, lauf, verlauf, aenderung, zustand, grund):
    vars(verlauf).update(aenderung)
    _preis(hass, **zustand)
    assert await lauf.grund_ohne_vergleich(hass, OPTIONEN) == grund
    preis = await _einsetzen(hass, lauf, *_anlage())
    assert ("jahr" in preis) is (grund is None)


@requires_ha()
async def test_eine_behobene_einheit_gilt_sofort_und_eur_ist_dasselbe_wie_das_zeichen(
    hass, lauf, verlauf
):
    verlauf.einheit = "€/t"
    _preis(hass)
    assert await lauf.grund_ohne_vergleich(hass, OPTIONEN) == "andere_einheit"
    verlauf.einheit = "EUR/kg"
    assert await lauf.grund_ohne_vergleich(hass, OPTIONEN) is None


@requires_ha()
async def test_ein_unlesbarer_rekorder_nimmt_den_preis_nicht_mit(
    hass, lauf, verlauf, monkeypatch, caplog
):
    from custom_components.heatnexus.befund import statistik

    async def scheitern(*_args, **_kwargs):
        raise OSError

    monkeypatch.setattr(statistik, "lesen", scheitern)
    _preis(hass)
    assert await _einsetzen(hass, lauf, *_anlage()) == {"jetzt": 420.0}
    assert await lauf.grund_ohne_vergleich(hass, OPTIONEN) is None
    # Das Panel fragt alle paar Minuten; gewarnt wird einmal am Tag.
    assert caplog.text.count("Statistik des Pelletpreises nicht lesbar") == 1


@requires_ha()
@pytest.mark.parametrize("art", ["pellets", "hackgut", "ofen"])
async def test_bestelltag_am_sensor_folgt_dem_vorlauf(monkeypatch, art):
    from custom_components.heatnexus.befund import brennstoff_entitaeten as be
    from custom_components.heatnexus.befund.quellenziele import QuellenZiel

    entry = SimpleNamespace(options={})
    sensor = object.__new__(be.BrennstoffReichweite)
    sensor._ziel = QuellenZiel("quelle:x", "ofen", "Ofen", "x") if art == "ofen" else None
    monkeypatch.setattr(be.BrennstoffReichweite, "_sammler", SimpleNamespace(entry=entry))
    sensor._befund = lambda: {"angaben": {"datum": "2027-02-01", "kalt": "2027-01-15"}}
    sensor._vorgabe = lambda: {"art": "hackgut" if art == "hackgut" else "pellets"}
    if art != "pellets":
        assert "bestellen_bis" not in sensor.extra_state_attributes
        return
    assert sensor.extra_state_attributes["bestellen_bis"] == "2027-01-01"
    entry.options = {"pelletpreis_vorlauf": 30}
    assert sensor.extra_state_attributes["bestellen_bis"] == "2026-12-16"
    sensor._befund = dict
    assert sensor.extra_state_attributes["bestellen_bis"] is None
