"""Brennstoffbuch und Reinigung an Wärmequellen ohne Werte der Steuerung (Kessel, Ofen).

Geprüft werden Eingabe, Ziele, Säcke, Laufzeit der Reinigung und die Zuordnung zum Subeintrag.
"""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from .conftest import requires_ha
from .test_waermequelle import _eintrag, _koordinator, _mock_eintrag, _vorbelegung

pytestmark = requires_ha()

HEUTE = date(2026, 12, 20)
KESSEL = {
    "id": "q1",
    "name": "FireWIN",
    "art": "kessel",
    "bedingung": {"art": "zustand", "quelle": "binary_sensor.brenner"},
}


@pytest.fixture(autouse=True)
async def eigene_integration(hass, enable_custom_integrations):
    """Ohne diese Freigabe findet Home Assistant den Ablauf der Quelle nicht."""
    yield
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=10))
    await hass.async_block_till_done()


def _anlage(*quellen):
    """Ein Koordinator mit Subeinträgen, wie ihn der Befund sieht."""
    from custom_components.heatnexus.const import SUBEINTRAG_QUELLE

    eintrag = _eintrag(
        [{k: v for k, v in q.items() if k not in ("saecke", "reinigung_h")} for q in quellen]
    )
    for sub, q in zip(eintrag.subentries.values(), quellen, strict=True):
        assert sub.subentry_type == SUBEINTRAG_QUELLE
        sub.data.update({k: q[k] for k in ("saecke", "reinigung_h") if k in q})
    koordinator = _koordinator()
    koordinator.config_entry = eintrag
    koordinator.data = {"devices": []}
    return koordinator


# --- E1 Eingabe -------------------------------------------------------------


def _eingabe(art, **felder):
    return {
        "name": "FireWIN",
        "art": art,
        "bedingung_art": "zustand",
        "quelle": "binary_sensor.brenner",
        **felder,
    }


def test_saecke_werden_zu_kg_zahlen():
    from custom_components.heatnexus.waermequelle_flow import quelle_aus_eingabe

    quelle, fehler = quelle_aus_eingabe(_eingabe("kessel", saecke="15; 12,5", reinigung_h=500))

    assert fehler == {}
    assert quelle["saecke"] == [15.0, 12.5]
    assert quelle["reinigung_h"] == 500.0


def test_leere_felder_speichern_nichts():
    from custom_components.heatnexus.waermequelle_flow import quelle_aus_eingabe

    quelle, _ = quelle_aus_eingabe(_eingabe("ofen", saecke="", reinigung_h=None))

    assert quelle["saecke"] is None and quelle["reinigung_h"] is None


def test_eine_andere_bauart_verliert_beide_felder():
    from custom_components.heatnexus.waermequelle_flow import quelle_aus_eingabe

    quelle, _ = quelle_aus_eingabe(_eingabe("solar", saecke="15", reinigung_h=500))

    assert quelle["saecke"] is None and quelle["reinigung_h"] is None


@pytest.mark.parametrize("text", ["abc", "0", "-5", "15; 1200", "1; 2; 3; 4; 5"])
def test_ungueltige_saecke_melden_einen_fehler(text):
    from custom_components.heatnexus.waermequelle_flow import quelle_aus_eingabe

    quelle, fehler = quelle_aus_eingabe(_eingabe("kessel", saecke=text))

    assert quelle is None
    assert fehler == {"saecke": "saecke_ungueltig"}


async def _bis_regel(hass, art, quelle="binary_sensor.brenner"):
    from custom_components.heatnexus.const import SUBEINTRAG_QUELLE

    eintrag = _mock_eintrag(hass, {})
    ablauf = await hass.config_entries.subentries.async_init(
        (eintrag.entry_id, SUBEINTRAG_QUELLE), context={"source": "user"}
    )
    eingabe = {"name": "Quelle", "art": art, "bedingung_art": "zustand"}
    if quelle:
        eingabe["quelle"] = quelle
    return eintrag, await hass.config_entries.subentries.async_configure(ablauf["flow_id"], eingabe)


@pytest.mark.parametrize(("art", "mit"), [("kessel", True), ("ofen", True), ("solar", False)])
async def test_die_felder_stehen_nur_bei_kessel_und_ofen(hass, art, mit):
    hass.states.async_set("binary_sensor.brenner", "on")
    _, regel = await _bis_regel(hass, art)

    felder = {str(m) for m in regel["data_schema"].schema}
    assert ({"saecke", "reinigung_h"} <= felder) is mit


async def test_der_ablauf_speichert_die_sackgroessen(hass):
    hass.states.async_set("binary_sensor.brenner", "on")
    _, regel = await _bis_regel(hass, "kessel")

    ergebnis = await hass.config_entries.subentries.async_configure(
        regel["flow_id"], {"saecke": "15; 12,5", "reinigung_h": 500}
    )

    assert ergebnis["data"]["saecke"] == [15.0, 12.5]
    assert ergebnis["data"]["reinigung_h"] == 500.0


# --- E7 Vorschlag der Bedingung ------------------------------------------------


async def test_ein_neuer_kessel_ohne_entitaet_nimmt_die_kesselleistung(hass, monkeypatch):
    from custom_components.heatnexus import waermequelle

    felder = []
    monkeypatch.setattr(
        waermequelle, "kessel_am_bus", lambda *a: felder.append(a[3:]) or "sensor.leistung"
    )
    _, regel = await _bis_regel(hass, "kessel", quelle=None)

    assert regel["step_id"] == "regel"
    assert ("kesselleistung",) in felder
    assert _vorbelegung(regel["data_schema"], "ein") == 0.5
    ergebnis = await hass.config_entries.subentries.async_configure(regel["flow_id"], {"ein": 0.5})
    assert ergebnis["data"]["bedingung"] == {
        "art": "schwelle",
        "quelle": "sensor.leistung",
        "ein": 0.5,
    }


async def test_ohne_kesselstatus_fehlt_die_entitaet(hass, monkeypatch):
    from custom_components.heatnexus import waermequelle

    monkeypatch.setattr(waermequelle, "kessel_am_bus", lambda *_: None)
    _, ergebnis = await _bis_regel(hass, "kessel", quelle=None)

    assert ergebnis["step_id"] == "quelle"
    assert ergebnis["errors"] == {"quelle": "quelle_fehlt"}


async def test_eine_gewaehlte_differenz_wird_nicht_ueberschrieben(hass, monkeypatch):
    from custom_components.heatnexus import waermequelle
    from custom_components.heatnexus.const import SUBEINTRAG_QUELLE

    monkeypatch.setattr(waermequelle, "kessel_am_bus", lambda *_: "sensor.leistung")
    eintrag = _mock_eintrag(hass, {})
    ablauf = await hass.config_entries.subentries.async_init(
        (eintrag.entry_id, SUBEINTRAG_QUELLE), context={"source": "user"}
    )
    ergebnis = await hass.config_entries.subentries.async_configure(
        ablauf["flow_id"], {"name": "Quelle", "art": "kessel", "bedingung_art": "differenz"}
    )

    assert ergebnis["errors"] == {"quelle": "quelle_fehlt"}


async def test_beim_aendern_bleibt_die_bedingung(hass, monkeypatch):
    from custom_components.heatnexus import waermequelle
    from custom_components.heatnexus.const import SUBEINTRAG_QUELLE

    hass.states.async_set("binary_sensor.brenner", "on")
    eintrag, regel = await _bis_regel(hass, "kessel")
    await hass.config_entries.subentries.async_configure(regel["flow_id"], {})
    felder = []
    monkeypatch.setattr(
        waermequelle, "kessel_am_bus", lambda *a: felder.append(a[3:]) or "sensor.leistung"
    )
    sub = next(s for s in eintrag.subentries.values() if s.subentry_type == SUBEINTRAG_QUELLE)
    ablauf = await hass.config_entries.subentries.async_init(
        (eintrag.entry_id, SUBEINTRAG_QUELLE),
        context={"source": "reconfigure", "subentry_id": sub.subentry_id},
    )
    regel = await hass.config_entries.subentries.async_configure(
        ablauf["flow_id"], {"name": "Quelle", "art": "kessel", "bedingung_art": "zustand"}
    )
    await hass.config_entries.subentries.async_configure(regel["flow_id"], {})

    assert felder == []
    bedingung = eintrag.subentries[sub.subentry_id].data["bedingung"]
    assert bedingung == {"art": "zustand", "quelle": "binary_sensor.brenner"}


async def test_eine_andere_bauart_ohne_entitaet_bekommt_keinen_vorschlag(hass, monkeypatch):
    from custom_components.heatnexus import waermequelle

    monkeypatch.setattr(waermequelle, "kessel_am_bus", lambda *_: "sensor.leistung")
    _, ergebnis = await _bis_regel(hass, "solar", quelle=None)

    assert ergebnis["errors"] == {"quelle": "quelle_fehlt"}


# --- E2 Ziele ---------------------------------------------------------------------


def test_nur_quellen_mit_feldern_bekommen_ziele():
    from custom_components.heatnexus.befund import brennstofflauf, pflegelauf

    koordinator = _anlage(
        {**KESSEL, "saecke": [15.0, 12.5], "reinigung_h": 500.0},
        {**KESSEL, "id": "q2", "name": "Ofen", "art": "ofen", "saecke": [15.0]},
        {**KESSEL, "id": "q3", "name": "Leer", "art": "kessel"},
        {**KESSEL, "id": "q4", "name": "Solar", "art": "solar", "saecke": [15.0]},
    )

    brennstoff = brennstofflauf.ziele_von(koordinator)
    pflege = pflegelauf.pflegeziele_von(koordinator)

    assert [z.prefix for z in brennstoff] == ["quelle:sub0", "quelle:sub1"]
    assert [(z.prefix, z.max_feld, z.subentry_id) for z in pflege] == [
        ("quelle:sub0", 500.0, "sub0")
    ]
    assert brennstofflauf.vorgabe(koordinator, brennstoff[0]) == {
        "art": "pellets",
        "weise": "zaehler",
        "von_hand": True,
    }
    assert brennstofflauf.einstellung(koordinator, brennstoff[0]) is None


def test_eine_quelle_fragt_nichts_an_der_steuerung_ab():
    from custom_components.heatnexus.befund import abgaslauf, brennstofflauf

    koordinator = _anlage({**KESSEL, "saecke": [15.0]})

    assert brennstofflauf.abruf(koordinator) == set()
    assert abgaslauf.ziele_von(koordinator) == []


def test_der_name_der_quelle_benennt_ihre_abschnitte():
    from custom_components.heatnexus.befund import pflegelauf

    koordinator = _anlage({**KESSEL, "reinigung_h": 500.0})

    assert pflegelauf.geraete(koordinator)[0].name == "FireWIN"


def test_die_kennungen_der_quelle():
    from custom_components.heatnexus.befund import brennstofflauf, pflegelauf

    koordinator = _anlage({**KESSEL, "saecke": [15.0, 12.5], "reinigung_h": 500.0})
    basis = "SN1-waermequelle-q1"

    assert brennstofflauf.kennungen(koordinator) == {
        f"{basis}-befund-brennstoff": "sensor",
        f"{basis}-brennstoff-energie": "sensor",
        f"{basis}-brennstoffvorrat": "number",
        f"{basis}-brennstoff-sack-15000": "button",
        f"{basis}-brennstoff-sack-12500": "button",
    }
    assert pflegelauf.kennungen(koordinator) == {
        f"{basis}-befund-pflege-reinigung": "sensor",
        f"{basis}-pflege-reinigung-zuletzt": "date",
        f"{basis}-pflege-reinigung-erledigt": "button",
        f"{basis}-pflege-reinigung-rest": "number",
    }


# --- E3 Säcke ---------------------------------------------------------------------


def test_zwei_saecke_an_einem_tag():
    from custom_components.heatnexus.befund import brennstoff

    zaehler: dict[str, float] = {}
    for kg in (15.0, 12.5):
        zaehler |= brennstoff.sack_buchen(zaehler, HEUTE, kg / 1000)

    assert zaehler == {"2026-12-19": 0.0, "2026-12-20": 0.0275}
    assert brennstoff.tagesverbrauch({"weise": "zaehler"}, {}, zaehler) == {"2026-12-20": 0.0275}


def test_ohne_stand_heute_gilt_der_letzte_als_vortag():
    from custom_components.heatnexus.befund import brennstoff

    zaehler = {"2026-12-10": 0.3}

    neu = brennstoff.sack_buchen(zaehler, HEUTE, 0.015)

    assert neu == {"2026-12-20": 0.315, "2026-12-19": 0.3}


def test_ein_sack_nach_einer_pause_bleibt_am_heutigen_tag():
    from custom_components.heatnexus.befund import brennstoff

    # Home Assistant war zwei Tage aus; der Takt schrieb heute den alten Stand fort.
    zaehler = {"2026-12-17": 0.3}
    zaehler |= brennstoff.stand_fortschreiben(zaehler, HEUTE)
    zaehler |= brennstoff.sack_buchen(zaehler, HEUTE, 0.015)

    verbrauch = brennstoff.tagesverbrauch({"weise": "zaehler"}, {}, zaehler)
    assert verbrauch["2026-12-20"] == 0.015
    assert sum(verbrauch.values()) == pytest.approx(0.015)


def test_der_folgetag_ohne_sack_zaehlt_null():
    from custom_components.heatnexus.befund import brennstoff

    zaehler = {"2026-12-19": 0.0, "2026-12-20": 0.015}
    zaehler |= brennstoff.stand_fortschreiben(zaehler, date(2026, 12, 21))

    verbrauch = brennstoff.tagesverbrauch({"weise": "zaehler"}, {}, zaehler)
    assert verbrauch == {"2026-12-20": 0.015, "2026-12-21": 0.0}


def test_ruecknahme_nur_bis_zum_stand_davor():
    from custom_components.heatnexus.befund import brennstoff

    zaehler = {"2026-12-19": 0.3, "2026-12-20": 0.315}

    assert brennstoff.sack_zuruecknehmen(zaehler, HEUTE, 0.015) == {"2026-12-20": 0.3}
    assert brennstoff.sack_zuruecknehmen(zaehler, HEUTE, 0.03) is None
    assert brennstoff.sack_zuruecknehmen({"2026-12-19": 0.3}, HEUTE, 0.015) is None


def test_der_vorrat_sinkt_um_die_saecke_auch_am_liefertag():
    from custom_components.heatnexus.befund import brennstoff, brennstofflauf, quellenziele
    from custom_components.heatnexus.befund.archiv import Archiv

    archiv, prefix = Archiv(), "quelle:sub0"
    vorgabe = dict(quellenziele.VORGABE)
    # Morgens ein Sack, dann die Lieferung, danach zwei Säcke am selben Tag.
    for tag, wert in brennstoff.sack_buchen({}, HEUTE, 0.015).items():
        archiv.zaehler_setzen(prefix, tag, wert)
    brennstofflauf.liefern(archiv, prefix, vorgabe, 1.0, None, HEUTE)
    for _ in range(2):
        neu = brennstoff.sack_buchen(archiv.zaehler(prefix), HEUTE, 0.015)
        for tag, wert in neu.items():
            archiv.zaehler_setzen(prefix, tag, wert)

    assert brennstofflauf.vorrat_jetzt(archiv, prefix, vorgabe) == 0.97


def test_von_hand_lernt_keine_korrektur():
    from custom_components.heatnexus.befund import brennstoff

    lager = {"von_hand": True, "bestand": 1.0, "seit": "2026-12-01"}

    neu = brennstoff.geliefert(lager, 1.0, 0.5, HEUTE, {"2026-12-10": 0.1})

    assert neu["korrekturen"] == []


# --- E4 Reinigung nach Laufzeit ---------------------------------------------------


def _reinigung(koordinator, archiv, liefert, takte=1):
    from custom_components.heatnexus.befund import pflegelauf

    for _ in range(takte):
        pflegelauf.laufzeit_zaehlen(koordinator, archiv, HEUTE, 5 / 60, lambda _k: liefert)
    return archiv.pflege_eintrag("quelle:sub0", "reinigung")


def test_der_rest_sinkt_nur_bei_waermelieferung():
    from custom_components.heatnexus.befund.archiv import Archiv

    koordinator = _anlage({**KESSEL, "reinigung_h": 500.0})
    archiv = Archiv()
    archiv.pflege_setzen("quelle:sub0", "reinigung", {"rest": 10.0})

    assert _reinigung(koordinator, archiv, False, 12)["rest"] == 10.0
    assert _reinigung(koordinator, archiv, True, 12)["rest"] == pytest.approx(9.0, abs=1e-4)


def test_ohne_gesetzten_rest_zaehlt_nichts_und_der_rest_faellt_nicht_unter_null():
    from custom_components.heatnexus.befund.archiv import Archiv

    koordinator = _anlage({**KESSEL, "reinigung_h": 500.0})
    archiv = Archiv()

    assert "rest" not in _reinigung(koordinator, archiv, True)
    archiv.pflege_setzen("quelle:sub0", "reinigung", {"rest": 0.05})
    assert _reinigung(koordinator, archiv, True)["rest"] == 0.0


def test_die_taste_setzt_den_rest_auf_das_intervall():
    from custom_components.heatnexus.befund import pflege

    eintrag = pflege.laufzeit_erledigt({"rest": 3.0}, HEUTE, 500.0)

    assert eintrag["rest"] == 500.0
    voll = {"rest": 500.0, "gelaufen": 0.0}
    assert eintrag["erledigt"] == [{"tag": "2026-12-20", "quelle": "taste", "setzpunkt": voll}]


def test_der_rest_steht_hoechstens_auf_dem_intervall():
    from custom_components.heatnexus.befund import pflege

    assert pflege.laufzeit_gesetzt({}, 800.0, HEUTE, 500.0)["rest"] == 500.0
    # Kleineres Intervall: Der Rest folgt beim nächsten Takt der neuen Obergrenze.
    assert pflege.laufzeit_abziehen({"rest": 450.0}, 0.0, HEUTE, 300.0)["rest"] == 300.0


def test_der_termin_folgt_der_abnahme():
    from custom_components.heatnexus.befund import form, pflege, quellenziele

    verlauf = {f"2026-12-{t:02d}": 100.0 - 2 * (t - 5) for t in range(5, 20)}
    eintrag = {"rest": 72.0, "hoechst": 500.0, "verlauf": verlauf}

    befund = pflege.befund(quellenziele.REINIGUNG, eintrag, HEUTE)

    assert befund.angaben["laufzeit"] is True
    assert befund.angaben["abnahme_je_tag"] == 2.0
    assert befund.angaben["datum"] == "2027-01-25"
    assert befund.status != form.BRAUCHT_DATEN


# --- E5 Entitäten -------------------------------------------------------------------


def test_nur_die_lieferung_heisst_waermelieferung():
    from custom_components.heatnexus.kanonisch import schluessel

    assert schluessel("SN1-waermequelle-q1") == "heat_delivery"
    assert schluessel("SN1-waermequelle-q1-pflege-reinigung-rest") != "heat_delivery"


def test_entitaeten_der_quelle_gehoeren_ihrem_subeintrag():
    from custom_components.heatnexus.befund.entitaeten import _je_subeintrag_anlegen

    aufrufe = []
    quelle, kessel = SimpleNamespace(subeintrag="sub0"), SimpleNamespace(subeintrag=None)

    _je_subeintrag_anlegen(lambda e, **k: aufrufe.append((e, k)), [quelle, kessel])

    assert aufrufe == [([quelle], {"config_subentry_id": "sub0"}), ([kessel], {})]


async def test_abgewaehlte_entitaeten_verschwinden_still(hass):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import async_migrate_entry, waermequelle
    from custom_components.heatnexus.const import CONF_QUELLEN, DOMAIN

    eintrag = _mock_eintrag(hass, {"192.0.2.10": {CONF_QUELLEN: [KESSEL]}}, minor_version=1)
    await async_migrate_entry(hass, eintrag)
    sub = next(iter(eintrag.subentries.values()))
    register = er.async_get(hass)
    basis = "SN1-waermequelle-q1"
    for domaene, kennung in (
        ("binary_sensor", basis),
        ("button", f"{basis}-brennstoff-sack-15000"),
        ("button", f"{basis}-brennstoff-sack-12500"),
        ("number", f"{basis}-pflege-reinigung-rest"),
    ):
        register.async_get_or_create(
            domaene, DOMAIN, kennung, config_entry=eintrag, config_subentry_id=sub.subentry_id
        )

    weg = waermequelle.abgewaehlte_entfernen(hass, eintrag, sub.subentry_id, {"saecke": [15.0]})

    assert weg == 2
    bleiben = {e.unique_id for e in er.async_entries_for_config_entry(register, eintrag.entry_id)}
    assert bleiben == {basis, f"{basis}-brennstoff-sack-15000"}


async def test_eine_entfernte_quelle_raeumt_alle_ihre_entitaeten(hass):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import async_migrate_entry
    from custom_components.heatnexus.befund import quellenziele
    from custom_components.heatnexus.const import CONF_QUELLEN, DOMAIN

    eintrag = _mock_eintrag(hass, {"192.0.2.10": {CONF_QUELLEN: [KESSEL]}}, minor_version=1)
    await async_migrate_entry(hass, eintrag)
    sub = next(iter(eintrag.subentries.values()))
    register = er.async_get(hass)
    basis = "SN1-waermequelle-q1"
    for kennung in quellenziele.kennungen(basis, (15.0, 12.5), 500.0):
        register.async_get_or_create(
            "sensor", DOMAIN, kennung, config_entry=eintrag, config_subentry_id=sub.subentry_id
        )

    hass.config_entries.async_remove_subentry(eintrag, sub.subentry_id)
    await hass.async_block_till_done()

    assert er.async_entries_for_config_entry(register, eintrag.entry_id) == []


def test_der_sparbestand_brennstoff_trifft_die_quelle():
    from custom_components.heatnexus.befund import laufzeit
    from custom_components.heatnexus.befund.archiv import Archiv

    koordinator = _anlage({**KESSEL, "saecke": [15.0], "reinigung_h": 500.0})
    basis = "SN1-waermequelle-q1"

    teile = laufzeit.teilkennungen(koordinator, Archiv())

    assert teile["brennstoff"] == {
        f"{basis}-brennstoff-sack-15000",
        f"{basis}-brennstoffvorrat",
        f"{basis}-befund-brennstoff",
        f"{basis}-brennstoff-energie",
    }
    assert f"{basis}-pflege-reinigung-rest" in teile["pflege"]
    assert not any(k.startswith(basis) for k in teile["befund"])


@pytest.mark.parametrize(
    ("zustand", "zaehlt"), [("on", True), ("off", False), ("unavailable", False), (None, False)]
)
async def test_nur_eine_eingeschaltete_waermelieferung_zaehlt(hass, zustand, zaehlt):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.befund.laufzeit import Sammler
    from custom_components.heatnexus.const import DOMAIN

    eintrag = _mock_eintrag(hass, {})
    eintrag_reg = er.async_get(hass).async_get_or_create(
        "binary_sensor", DOMAIN, "SN1-waermequelle-q1", config_entry=eintrag
    )
    if zustand is not None:
        hass.states.async_set(eintrag_reg.entity_id, zustand)

    assert Sammler._liefert(SimpleNamespace(hass=hass), "SN1-waermequelle-q1") is zaehlt


@pytest.mark.parametrize(("sprache", "text"), [("de", "12,5"), ("en", "12.5"), ("nl", "12,5")])
def test_der_name_der_sacktaste_folgt_der_sprache_des_eintrags(monkeypatch, sprache, text):
    from homeassistant.helpers.entity import Entity

    from custom_components.heatnexus.befund import brennstoff_entitaeten as be
    from custom_components.heatnexus.befund.quellenziele import QuellenZiel

    ziel = QuellenZiel("quelle:sub0", "SN1-waermequelle-q1", "FireWIN", "sub0", (12.5,))
    taste = be.BrennstoffSack("a", ziel, 12.5)
    taste.hass = object()
    monkeypatch.setattr(be, "sprache_des_eintrags", lambda *_: sprache)
    # Home Assistant liefert die Vorlage mit schon eingesetztem deutschem Gewicht oder roh.
    for vorlage in ("Sack {gewicht} kg", "Sack 12,5 kg"):
        monkeypatch.setattr(Entity, "name", property(lambda _s, v=vorlage: v))
        assert taste.name == f"Sack {text} kg"
    assert be.gewicht_text(15.0, sprache) == "15"


async def test_der_takt_eines_eintrags_misst_nur_dessen_sammler(hass):
    from custom_components.heatnexus.befund.laufzeit import BefundVerwaltung

    gemessen = []

    def sammler(eintrag_id):
        async def messen(_jetzt):
            gemessen.append(eintrag_id)

        return SimpleNamespace(
            entry=SimpleNamespace(entry_id=eintrag_id), messen=messen, melden=lambda: None
        )

    verwaltung = BefundVerwaltung(hass)
    verwaltung.sammler = {"a": sammler("e1"), "b": sammler("e2")}

    await verwaltung._takt("e1", None)

    # Liefe der Takt über alle Einträge, zählte die Laufzeit je weiterem Eintrag einmal mehr.
    assert gemessen == ["e1"]


@pytest.mark.parametrize(
    ("eingabe", "erwartet"),
    [("12,5; 12,5004", (12.5,)), ("15; 0,0004", None), ("0,0015", (0.002,))],
)
def test_sackgroessen_gelten_auf_ganze_gramm(eingabe, erwartet):
    from custom_components.heatnexus.waermequelle_flow import saecke_lesen

    # Die Kennung der Taste trägt das Gewicht in Gramm; zwei Größen dürfen nicht auf dieselbe fallen.
    assert saecke_lesen(eingabe) == erwartet


def test_der_takt_meldet_ob_sich_ein_rest_aenderte():
    from custom_components.heatnexus.befund import pflegelauf
    from custom_components.heatnexus.befund.archiv import Archiv

    koordinator = _anlage({**KESSEL, "reinigung_h": 500.0})
    archiv = Archiv()
    archiv.pflege_setzen("quelle:sub0", "reinigung", {"rest": 10.0})

    assert not pflegelauf.laufzeit_zaehlen(koordinator, archiv, HEUTE, 5 / 60, lambda _k: False)
    assert pflegelauf.laufzeit_zaehlen(koordinator, archiv, HEUTE, 5 / 60, lambda _k: True)
    # Auch jenseits des Intervalls zählt und speichert er weiter.
    archiv.pflege_setzen("quelle:sub0", "reinigung", {"rest": 0.0})
    assert pflegelauf.laufzeit_zaehlen(koordinator, archiv, HEUTE, 5 / 60, lambda _k: True)
