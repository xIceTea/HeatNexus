"""Panel und Schaubild-Karte lesen ihre Zeilen aus der Tabelle der Gerätemodule.

An einer Anlage mit einem Kessel hält der Test fest, welche Zeilen beide
Ansichten in welcher Reihenfolge zeigen.
"""

from __future__ import annotations

import pytest

from .anlagenkatalog import anlagen
from .conftest import load_standalone, requires_frontend, requires_ha, requires_moderne_ha
from .test_anlagenkatalog_ha import _abbauen, _eigene_integration, _einrichten  # noqa: F401

KESSEL = "sensor.anlage_funktion_25_0_"
AUSSEN = "sensor.anlage_funktion_14_0_aussentemperatur"

PANEL = [
    ("Betriebszustand", KESSEL + "betriebsphase"),
    ("Außentemperatur", AUSSEN),
    ("Kesselleistung", KESSEL + "kesselleistung"),
    ("Brennkammertemperatur", KESSEL + "brennkammertemperatur"),
    ("Abgastemperatur", KESSEL + "abgastemperatur"),
    ("Brennstoff", KESSEL + "aktueller_brennstoff"),
    ("Vorratsbehälter", KESSEL + "vorratsbehalter_status"),
    ("Brennerstarts", KESSEL + "brennerstarts"),
    ("Betriebsstunden", KESSEL + "betriebsstunden"),
    ("Bis Ascheentleerung", KESSEL + "laufzeit_bis_ascheentleerung"),
]

KARTE = [
    KESSEL + "aktueller_brennstoff",
    KESSEL + "betriebsphase",
    KESSEL + "kesselleistung",
    KESSEL + "vorratsbehalter_status",
    AUSSEN,
]


@requires_ha()
@requires_frontend()
@requires_moderne_ha()
async def test_einkessel_anlage_zeigt_panel_und_karte_unveraendert(hass):
    from custom_components.heatnexus.dashboard.anlage import schaubild
    from custom_components.heatnexus.dashboard.anlagen import anlagen_lesen
    from custom_components.heatnexus.panel.daten import anlage_daten

    eintrag = await _einrichten(hass, "purowin-uml-puffer", "betreiber")
    try:
        [anlage] = anlagen_lesen(hass)
        daten = anlage_daten(anlage)
        assert [(z["titel"], z["entity"]) for z in daten["status"]] == PANEL
        assert daten["regelung"] == {"hybrid": None, "zeilen": [], "automatik": None}
        karte = schaubild(anlage, als_karte=True, mit_liste=True)
        assert karte["zusatzwerte"] == KARTE
    finally:
        await _abbauen(hass, eintrag)


def test_die_direkte_waermepumpe_zeigt_leistung_vorlauf_und_starts():
    import re

    geraete = load_standalone("geraete")
    muster = [z.muster for z in geraete.STATUSZEILEN[27]]
    for name in ("aktuelle leistung", "vorlauftemperatur", "anzahl starts"):
        assert any(re.search(m, name) for m in muster), name


def test_jeder_erzeuger_im_schaubild_fuehrt_statuszeilen():
    """Ein Erzeuger ohne Zeilen fiele aus dem Systemstatus."""
    geraete = load_standalone("geraete")
    erzeuger = {f for f, art in geraete.SCHAUBILD_ARTEN.items() if art == "kessel"}
    assert erzeuger <= set(geraete.STATUSZEILEN)


def test_der_lauf_steht_vor_den_gemeinsamen_zeilen_und_den_werten():
    geraete = load_standalone("geraete")
    titel = [z.titel for z in geraete.statuszeilen.EINZELN if z.panel]
    assert titel[:7] == [
        "Betriebszustand",
        "Laufzeit",
        "Laufzeit heute",
        "Außentemperatur",
        "Beladegrad",
        "SG Ready",
        "Kesselleistung",
    ]


def _e(entity_id: str, name: str) -> dict:
    return {
        "entity_id": entity_id,
        "name": name,
        "bereich": entity_id.split(".")[0],
        "hat_wert": True,
        "schluessel": None,
        "kategorie": None,
    }


def _anlage(*teile: tuple[int, list[dict]]) -> dict:
    return {
        "teile": [
            {"id": f"teil{nummer}", "name": f"Teil {nummer}", "fct_type": fct, "entitaeten": e}
            for nummer, (fct, e) in enumerate(teile)
        ]
    }


@requires_ha()
def test_eine_anlage_nur_mit_waermepumpe_bleibt_wie_sie_ist():
    """Die Zeilen der Wärmepumpe gelten nur in ihrem Block; flach bleibt es bei denen eines Kessels."""
    from custom_components.heatnexus.dashboard.anlage import zustandswerte
    from custom_components.heatnexus.panel.daten import systemstatus

    anlage = _anlage(
        (
            7,
            [
                _e("sensor.wp_phase", "Betriebsphase"),
                _e("sensor.wp_leistung", "Aktuelle Leistung"),
                _e("sensor.wp_cop", "COP aktuell"),
                _e("sensor.wp_vorlauf", "Vorlauftemperatur"),
            ],
        ),
        (
            14,
            [_e("sensor.aussen", "Außentemperatur"), _e("sensor.hk_vorlauf", "Vorlauftemperatur")],
        ),
    )
    status, erzeuger = systemstatus(anlage)
    assert erzeuger == []
    assert [z["titel"] for z in status] == ["Betriebszustand", "Außentemperatur"]
    assert [e["entity_id"] for e in zustandswerte(anlage)] == ["sensor.wp_phase", "sensor.aussen"]


@requires_ha()
def test_ein_teil_ohne_treffer_zaehlt_nicht_als_erzeuger():
    """Kessel und Heizstab ohne passende Werte ergeben keinen Block nur mit Namen."""
    from custom_components.heatnexus.dashboard.anlage import zustandswerte
    from custom_components.heatnexus.panel.daten import systemstatus

    anlage = _anlage(
        (9, [_e("sensor.phase", "Betriebsphase"), _e("sensor.leistung", "Kesselleistung")]),
        (8, [_e("sensor.heizstab", "Heizstab Freigabe")]),
    )
    status, erzeuger = systemstatus(anlage)
    assert erzeuger == []
    assert [z["titel"] for z in status] == ["Betriebszustand", "Kesselleistung"]
    assert [e["entity_id"] for e in zustandswerte(anlage)] == ["sensor.phase", "sensor.leistung"]


@requires_ha()
def test_sg_ready_steht_auch_mit_einem_erzeuger_in_der_regelung():
    from custom_components.heatnexus.panel.daten import systemstatus
    from custom_components.heatnexus.panel.regelung import abschliessen, regelung

    anlage = _anlage(
        (9, [_e("sensor.phase", "Betriebsphase"), _e("sensor.sg", "SG Ready Status")]),
    )
    status, _ = systemstatus(anlage)
    assert [z["titel"] for z in status] == ["Betriebszustand"]
    ergebnis = abschliessen(regelung(anlage), None)
    assert [(z["titel"], z["entity"]) for z in ergebnis["zeilen"]] == [("SG Ready", "sensor.sg")]


@requires_ha()
def test_ein_erzeuger_mit_automatik_bekommt_die_regelung():
    from custom_components.heatnexus.panel.regelung import abschliessen, regelung

    anlage = _anlage(
        (9, [_e("sensor.phase", "Betriebsphase"), _e("sensor.kl", "Kesselleistung")]),
        (14, [_e("sensor.hk_vorlauf", "Vorlauftemperatur")]),
    )
    ergebnis = abschliessen(regelung(anlage), "sensor.automatik_status")
    assert ergebnis == {"hybrid": None, "zeilen": [], "automatik": "sensor.automatik_status"}


@requires_ha()
def test_eine_anlage_ohne_erzeuger_mit_automatik_bekommt_die_regelung():
    from custom_components.heatnexus.panel.regelung import abschliessen, regelung

    anlage = _anlage((14, [_e("sensor.hk_vorlauf", "Vorlauftemperatur")]))
    assert abschliessen(regelung(anlage), "sensor.automatik_status")["automatik"]


@requires_ha()
def test_ohne_regelndes_bleibt_die_regelung_weg():
    from custom_components.heatnexus.panel.regelung import abschliessen, regelung

    anlage = _anlage(
        (9, [_e("sensor.phase", "Betriebsphase"), _e("sensor.kl", "Kesselleistung")]),
        (14, [_e("sensor.hk_vorlauf", "Vorlauftemperatur")]),
    )
    assert abschliessen(regelung(anlage), None) is None


@requires_ha()
def test_ab_zwei_erzeugern_zieht_sg_ready_in_die_regelung():
    """Der Hybridmanager nennt seine Betriebsart und je Erzeuger die Leistung, an der er liefert."""
    from custom_components.heatnexus.panel.daten import systemstatus
    from custom_components.heatnexus.panel.regelung import regelung

    anlage = _anlage(
        (9, [_e("sensor.phase", "Betriebsphase"), _e("sensor.kl", "Kesselleistung")]),
        (7, [_e("sensor.wp_phase", "Betriebsphase"), _e("sensor.wp", "Aktuelle Leistung")]),
        (26, [_e("select.art", "Betriebsart"), _e("sensor.sg", "SG Ready Status")]),
    )
    status, erzeuger = systemstatus(anlage)
    assert len(erzeuger) == 2
    assert "SG Ready" not in [z["titel"] for z in status]
    ergebnis = regelung(anlage)
    assert [(z["titel"], z["entity"]) for z in ergebnis["zeilen"]] == [("SG Ready", "sensor.sg")]
    assert ergebnis["hybrid"] == {
        "betriebsart": "select.art",
        "lieferanten": [
            {"name": "Teil 0", "entity": "sensor.kl"},
            {"name": "Teil 1", "entity": "sensor.wp"},
        ],
    }
    assert ergebnis["automatik"] is None


AERO = "sensor.anlage_funktion_7_1_"
BIO = "sensor.anlage_funktion_9_0_"


@requires_ha()
@requires_frontend()
@requires_moderne_ha()
async def test_ab_zwei_erzeugern_hat_jeder_kopf_und_eigene_zeilen(hass):
    """Die BioWIN Hybrid: Kopfwerte stehen nur im Kopf, jeder Erzeuger sucht bei sich."""
    from custom_components.heatnexus.dashboard.anlagen import anlagen_lesen
    from custom_components.heatnexus.panel.daten import anlage_daten

    eintrag = await _einrichten(hass, "biowin-hybrid", "betreiber")
    try:
        [anlage] = anlagen_lesen(hass)
        daten = anlage_daten(anlage)
        assert [z["titel"] for z in daten["status"]] == ["Außentemperatur"]
        regelung = daten["regelung"]
        assert [z["titel"] for z in regelung["zeilen"]] == ["SG Ready"]
        assert regelung["hybrid"]["betriebsart"]
        # Die BioWIN steht vor der AeroWIN, wie die Eingänge am Ventil des Hybridmanagers.
        assert [e["entity"] for e in regelung["hybrid"]["lieferanten"]] == [
            BIO + "kesselleistung",
            AERO + "aktuelle_leistung",
        ]
        bio, aero = daten["erzeuger"]
        assert [(z["entity"], z.get("vorsatz")) for z in aero["kopf"]] == [
            (AERO + "betriebsphase", None),
            (AERO + "aktuelle_leistung", None),
            (AERO + "cop_aktuell", "COP"),
        ]
        assert [z["titel"] for z in aero["zeilen"]] == [
            "COP heute Heizen",
            "COP heute Warmwasser",
            "Vorlauf",
            "Starts",
            "Betriebsstunden Heizen",
            "Wärmemenge Heizen",
        ]
        assert [z["entity"] for z in bio["kopf"]] == [BIO + "betriebsphase", BIO + "kesselleistung"]
        assert all(z["entity"].startswith(BIO) for z in bio["zeilen"])
    finally:
        await _abbauen(hass, eintrag)


@requires_ha()
@requires_frontend()
@requires_moderne_ha()
async def test_ab_zwei_erzeugern_zeigt_die_karte_je_erzeuger_seine_werte(hass):
    from custom_components.heatnexus.dashboard.anlage import schaubild
    from custom_components.heatnexus.dashboard.anlagen import anlagen_lesen

    eintrag = await _einrichten(hass, "biowin-hybrid", "betreiber")
    try:
        [anlage] = anlagen_lesen(hass)
        werte = schaubild(anlage, als_karte=True, mit_liste=True)["zusatzwerte"]
        assert {AERO + "aktuelle_leistung", AERO + "cop_aktuell"} <= set(werte)
        assert BIO + "kesselleistung" in werte
        assert not any(e.startswith(AERO) and "kessel" in e for e in werte)
    finally:
        await _abbauen(hass, eintrag)


@requires_ha()
@requires_frontend()
@requires_moderne_ha()
async def test_der_zweite_kessel_zeigt_seine_eigenen_werte(hass):
    """Ab zwei Erzeugern sucht auch der Zusatzkessel der DuoWIN seine Zeilen nur bei sich."""
    from custom_components.heatnexus.dashboard.anlagen import anlagen_lesen
    from custom_components.heatnexus.panel.daten import anlage_daten

    eintrag = await _einrichten(hass, "duowin", "betreiber")
    try:
        [anlage] = anlagen_lesen(hass)
        _, zusatz = anlage_daten(anlage)["erzeuger"]
        assert {z["titel"] for z in zusatz["zeilen"]} >= {"Abgastemperatur", "Betriebsstunden"}
        assert all("funktion_10_0" in z["entity"] for z in zusatz["zeilen"])
    finally:
        await _abbauen(hass, eintrag)


def test_der_lagerraum_steht_mit_namen_unter_dem_vorratsbehaelter():
    """Das Schaubild zeigt nur den Behälter am Kessel; der Lagerraum braucht eine eigene Zeile."""
    import re

    geraete = load_standalone("geraete")
    titel = [z.titel for z in geraete.statuszeilen.KESSEL]
    assert titel.index("Lagerraum") == titel.index("Vorratsbehälter") + 1
    [lager] = [z for z in geraete.statuszeilen.KESSEL if z.titel == "Lagerraum"]
    treffer = [
        n
        for n in ("Befüllgrad Lagerraum", "Vulniveau bunker", "Befüllgrad Vorratsbehälter")
        if re.search(lager.muster, n, re.IGNORECASE)
    ]
    assert treffer == ["Befüllgrad Lagerraum", "Vulniveau bunker"]


def test_die_zeile_lagerraum_zeigt_den_befuellgrad_nicht_die_fehlerschwelle():
    """Steht die Schwelle zuerst in der Liste, trägt die Zeile trotzdem den Befüllgrad."""
    import re

    geraete = load_standalone("geraete")
    schema = load_standalone("schema")
    [lager] = [z for z in geraete.statuszeilen.KESSEL if z.titel == "Lagerraum"]
    entitaeten = [
        {
            "entity_id": "number.schwelle",
            "name": "Schwelle Befüllgrad Lagerraum für Error",
            "hat_wert": True,
        },
        {"entity_id": "sensor.lagerraum", "name": "Befüllgrad Lagerraum", "hat_wert": True},
    ]
    treffer = schema.treffer(entitaeten, (re.compile(lager.muster, re.IGNORECASE),))
    assert [e["entity_id"] for e in treffer] == ["sensor.lagerraum"]


@requires_ha()
def test_der_beladegrad_steht_einmal_im_systemstatus():
    """Kessel und Puffermodul eines LogWIN melden ihn beide; der Systemstatus zeigt ihn einmal."""
    from custom_components.heatnexus.panel.daten import systemstatus

    anlage = _anlage(
        (
            10,
            [
                _e("sensor.kessel_phase", "Betriebsphase"),
                _e("sensor.kessel_beladegrad", "Puffer-Beladegrad"),
            ],
        ),
        (15, [_e("sensor.puffer_beladegrad", "Puffer-Beladegrad")]),
        (14, [_e("sensor.aussen", "Außentemperatur")]),
    )
    status, _ = systemstatus(anlage)
    assert [z["titel"] for z in status] == ["Betriebszustand", "Außentemperatur", "Beladegrad"]


ROLLE_JE_TITEL = {
    "Außentemperatur": "aussen",
    "Lagerraum": "vorrat",
    **dict.fromkeys(("Bis Ascheentleerung", "Bis Reinigung"), "pflege"),
    **dict.fromkeys(
        (
            "Brennerstarts",
            "Betriebsstunden",
            "Starts",
            "Betriebsstunden Heizen",
            "Wärmemenge Heizen",
        ),
        "zaehler",
    ),
    **dict.fromkeys(
        (
            "Betriebszustand",
            "Laufzeit",
            "Laufzeit heute",
            "Meldung",
            "Beladegrad",
            "SG Ready",
            "Kesselleistung",
            "Brennkammertemperatur",
            "Abgastemperatur",
            "Brennstoff",
            "Vorratsbehälter",
            "Brennerstarts heute",
            "Betriebsstunden heute",
            "Leistung",
            "COP aktuell",
            "COP heute Heizen",
            "COP heute Warmwasser",
            "Vorlauf",
        ),
        "zustand",
    ),
}


def test_jede_statuszeile_traegt_ihre_rolle():
    """Eine neue Zeile gehört in diese Tabelle, sonst bleibt ihr Platz ab Werk ungeklärt."""
    geraete = load_standalone("geraete")
    zeilen = {*geraete.statuszeilen.EINZELN, *geraete.statuszeilen.GEMEINSAM}
    zeilen |= {z for liste in geraete.STATUSZEILEN.values() for z in liste}
    assert {z.titel: z.rolle for z in zeilen} == ROLLE_JE_TITEL
    assert set(ROLLE_JE_TITEL.values()) <= set(geraete.statuszeilen.ROLLEN)


@requires_ha()
def test_ein_label_auf_einer_statuszeile_bekommt_eine_eigene_kennung():
    from custom_components.heatnexus.panel.daten import systemstatus

    kessel = (9, [_e("sensor.phase", "Betriebsphase"), _e("sensor.kl", "Kesselleistung")])
    pumpe = (7, [_e("sensor.wp_phase", "Betriebsphase"), _e("sensor.wp", "Aktuelle Leistung")])
    marken = [
        {"entity": e, "titel": e, "symbol": "mdi:tag"} for e in ("sensor.phase", "sensor.fremd")
    ]
    for teile in ((kessel,), (kessel, pumpe)):
        status, _ = systemstatus(_anlage(*teile), marken)
        assert [z["kennung"] for z in status[-2:]] == [
            "label:status:sensor.phase",
            "status:sensor.fremd",
        ]
        assert not any("rolle" in z for z in status[-2:])


@pytest.mark.parametrize("name", anlagen())
@requires_ha()
@requires_frontend()
@requires_moderne_ha()
async def test_jeder_wert_kommt_mit_rolle_und_kennung_im_panel_an(hass, name):
    """Je Baureihe: Was eine Statuszeile trifft, steht im Panel, mit Rolle und eindeutiger Kennung."""
    from custom_components.heatnexus.dashboard.anlagen import (
        anlagen_lesen,
        erzeuger_von,
        statuszeilen_von,
    )
    from custom_components.heatnexus.geraete.statuszeilen import EINZELN, GEMEINSAM, ROLLEN
    from custom_components.heatnexus.panel import panel_daten
    from custom_components.heatnexus.panel.suche import erster

    def erwartet(entitaeten, zeilen) -> set[tuple[str, str]]:
        treffer = {z: erster(entitaeten, z.muster, *z.schluessel) for z in zeilen if z.panel}
        return {(z.titel, e["entity_id"]) for z, e in treffer.items() if e}

    eintrag = await _einrichten(hass, name, "alles")
    try:
        [anlage] = anlagen_lesen(hass)
        [daten] = panel_daten(hass)["anlagen"]
        alle = [e for teil in anlage["teile"] for e in teil["entitaeten"]]
        erzeuger = erzeuger_von(anlage["teile"])
        soll = erwartet(alle, EINZELN if len(erzeuger) < 2 else GEMEINSAM)
        if len(erzeuger) > 1:
            for teil in erzeuger:
                soll |= erwartet(teil["entitaeten"], statuszeilen_von(teil))
        gezeigt = [
            *daten["status"],
            *(z for b in daten["erzeuger"] for z in (*b["kopf"], *b["zeilen"])),
            *((daten["regelung"] or {}).get("zeilen") or []),
        ]
        # Ein Solarmodul allein hat keinen Wärmeerzeuger und damit keine Statuszeile.
        assert soll or not erzeuger
        assert {(z["titel"], z["entity"]) for z in gezeigt} == soll
        assert {z["rolle"] for z in gezeigt} <= set(ROLLEN)
        assert len({z["kennung"] for z in gezeigt}) == len(gezeigt)
    finally:
        await _abbauen(hass, eintrag)


@requires_ha()
def test_der_cop_fuer_warmwasser_steht_nur_im_systemstatus():
    """Dieselbe Entität steht nicht zusätzlich in der Warmwasserkarte; ohne Block bleibt sie dort."""
    from custom_components.heatnexus.panel.daten import anlage_daten

    waermepumpe = [
        _e("sensor.wp_phase", "Betriebsphase"),
        _e("sensor.wp_cop_ww", "Ø COP Warmwasser heute"),
        _e("sensor.wp_ww", "Warmwasser Ist-Temperatur"),
    ]
    teile = [
        {"name": f"Teil {nr}", "id": f"g{nr}", "fct_type": fct, "entitaeten": entitaeten}
        for nr, (fct, entitaeten) in enumerate(
            [(27, waermepumpe), (9, [_e("sensor.kessel", "Betriebsphase")])]
        )
    ]
    daten = anlage_daten({"name": "Anlage", "teile": teile})
    im_block = [z["entity"] for b in daten["erzeuger"] for z in b["zeilen"]]
    assert "sensor.wp_cop_ww" in im_block
    assert [z["entity"] for z in daten["warmwasser"]] == ["sensor.wp_ww"]

    allein = anlage_daten({"name": "Anlage", "teile": teile[:1]})
    assert "sensor.wp_cop_ww" in [z["entity"] for z in allein["warmwasser"]]
