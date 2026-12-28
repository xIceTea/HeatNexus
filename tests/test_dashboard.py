"""Aufbau des mitgelieferten Dashboards.

Geprüft werden die Bausteine, die die Reihenfolge und die Kartenwahl
bestimmen – ohne laufende Home-Assistant-Instanz.
"""

from __future__ import annotations

import re

import pytest

from .conftest import auf_englisch, requires_ha, zurueck_auf_deutsch

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def dashboard():
    from custom_components.heatnexus import dashboard as modul

    return modul


@pytest.fixture(scope="module")
def muster(dashboard):
    return dashboard.muster


@pytest.fixture(scope="module")
def anlagen(dashboard):
    return dashboard.anlagen


@pytest.fixture(scope="module")
def details(dashboard):
    from custom_components.heatnexus.dashboard import details as modul

    return modul


@pytest.fixture(scope="module")
def auswahl(dashboard):
    from custom_components.heatnexus.dashboard import auswahl as modul

    return modul


@pytest.fixture(scope="module")
def karten(dashboard):
    from custom_components.heatnexus.dashboard import karten as modul

    return modul


@pytest.fixture(scope="module")
def anlagenseite(dashboard):
    from custom_components.heatnexus.dashboard import anlage as modul

    return modul


@pytest.fixture(scope="module")
def uebersichtsseite(dashboard):
    from custom_components.heatnexus.dashboard import uebersicht as modul

    return modul


@pytest.fixture(scope="module")
def badges(dashboard):
    from custom_components.heatnexus.dashboard import badges as modul

    return modul


@pytest.fixture(scope="module")
def wartungsseite(dashboard):
    from custom_components.heatnexus.dashboard import wartung as modul

    return modul


def test_kurzname_entfernt_steuerungspraefix(anlagen):
    assert anlagen.kurzname("Kesselhaus · PuroWIN") == "PuroWIN"
    assert anlagen.kurzname("PuroWIN") == "PuroWIN"
    assert anlagen.kurzname(None) == ""
    assert anlagen.kurzname("Keller · Heizk./WW  (1)") == "Heizk./WW (1)"


def test_kessel_steht_vor_puffer_und_heizkreis(anlagen):
    kessel = anlagen.rang(25)
    puffer = anlagen.rang(16)
    heizkreis = anlagen.rang(14)
    zirkulation = anlagen.rang(20)
    assert kessel < puffer < heizkreis < zirkulation


def test_unbekannter_funktionstyp_kommt_zuletzt(muster, anlagen):
    assert anlagen.rang(None) == muster.RANG_UNBEKANNT
    assert anlagen.rang("keine Zahl") == muster.RANG_UNBEKANNT
    assert anlagen.rang(999) == muster.RANG_UNBEKANNT
    assert anlagen.rang(25) < anlagen.rang(999)


def test_ein_lon_kessel_steht_und_heisst_wie_ein_kessel(anlagen):
    """Ohne Funktion nennt die Geräteklasse den Kessel: Rang, Symbol und Statuszeilen."""
    assert anlagen.rang(-1, klasse="1404") == anlagen.rang(10)
    assert anlagen.symbol(-1, klasse="1403") == anlagen.symbol(9) == "mdi:fire"
    teil = {"fct_type": -1, "klasse": "1403", "entitaeten": []}
    assert anlagen.statuszeilen_von(teil) == anlagen.statuszeilen_von({"fct_type": 9})
    assert anlagen.statuszeilen_von(teil)


def test_betriebsphase_steht_vor_beliebigem_wert(anlagen):
    assert anlagen.vorrang({"name": "Betriebsphase"}) < anlagen.vorrang({"name": "Nachstellzeit"})


def test_der_vorrang_gilt_auch_ohne_deutschen_namen(anlagen):
    """Sonst rutschte die Betriebsphase in einer fremden Sprache ans Ende."""
    fremd = {"name": "Operating phase", "schluessel": "operating_phase"}
    assert anlagen.vorrang(fremd) < anlagen.vorrang({"name": "Nachstellzeit"})


def test_thermostat_bekommt_eigene_karte(karten):
    eintrag = {"entity_id": "climate.heizkreis", "name": "Heizkreis", "bereich": "climate"}
    assert karten.kachel(eintrag)["type"] == "thermostat"


def test_leerer_abschnitt_entfaellt(karten):
    assert karten.abschnitt("Messwerte", []) == []
    abschnitt = karten.abschnitt("Messwerte", [{"type": "tile"}])
    assert abschnitt[0]["cards"][0]["heading"] == "Messwerte"


def test_skala_rundet_auf_hunderter(anlagen):
    assert anlagen.skala(None) == 100
    assert anlagen.skala(0) == 100
    assert anlagen.skala(37) == 100
    assert anlagen.skala(101) == 200
    assert anlagen.skala(1180) == 1200


def test_anlage_steht_vor_dem_anlagenteil(anlagen):
    anlage = {"name": "Kesselhaus"}
    assert anlagen.voller_name(anlage, {"name": "PuroWIN"}) == "Kesselhaus · PuroWIN"
    assert anlagen.voller_name({"name": ""}, {"name": "PuroWIN"}) == "PuroWIN"


def test_symbol_je_anlagenteil(anlagen):
    assert anlagen.symbol(25) == "mdi:fire"
    assert anlagen.symbol(16) == "mdi:storage-tank"
    assert anlagen.symbol(None) == "mdi:heating-coil"


# ---------------------------------------------------------------------------
# Rückfragen vor Eingriffen
# ---------------------------------------------------------------------------
def test_rueckfrage_kaminkehrer_nennt_keine_feste_dauer(muster):
    """Die Laufzeit ist einstellbar; eine feste Zahl wäre an mancher Anlage falsch."""
    assert "Minuten" not in muster.rueckfrage("Kaminkehrer starten")
    assert muster.rueckfrage("Kaminkehrer starten")


def test_rueckfrage_kessel_warnt_vor_fehlendem_frostschutz(muster):
    """Bei ausgeschaltetem Kessel ist sein Frostschutz laut Anleitung nicht aktiv."""
    from custom_components.heatnexus.panel.hilfe import HILFE

    texte = (muster.rueckfrage("Kessel"), next(e[1] for e in HILFE if e[0] == r"^kessel$"))
    for text in texte:
        assert "Frostschutz" in text and "nicht aktiv" in text
        assert "bleibt aktiv" not in text


def test_rueckfrage_nur_bei_eingriffen(muster):
    assert muster.rueckfrage("Serviceausbrand")
    assert muster.rueckfrage("Reinigung bestätigt")
    assert muster.rueckfrage("Gewählter Brennstoff")
    # Harmlose Werte bleiben ohne Nachfrage – sonst klickt man sie blind weg.
    assert muster.rueckfrage("WW Einmalladung") == ""
    # Der Satz schließt wie jeder deutsche Text mit dem Zeichen U+201C.
    assert not [text for _, text in muster.RUECKFRAGE if "\u201d" in text]
    assert muster.rueckfrage("Kesseltemperatur Ist") == ""


def test_gefaehrliche_taste_bekommt_bestaetigung(karten):
    eintrag = {
        "entity_id": "button.serviceausbrand",
        "name": "Serviceausbrand",
        "bereich": "button",
    }
    karte = karten.kachel(eintrag)
    aktion = karte["icon_tap_action"]
    assert aktion["perform_action"] == "button.press"
    assert aktion["confirmation"]["text"]
    # Das Tippen auf die Kachel selbst bleibt die Detailansicht.
    assert "tap_action" not in karte


def test_schalter_wird_umgeschaltet_statt_ausgeloest(karten):
    eintrag = {"entity_id": "switch.estrich", "name": "Estrichprogramm", "bereich": "switch"}
    assert karten.kachel(eintrag)["icon_tap_action"]["action"] == "toggle"


def test_harmlose_kachel_bleibt_unveraendert(karten):
    eintrag = {
        "entity_id": "sensor.kesseltemperatur_ist",
        "name": "Kesseltemperatur Ist",
        "bereich": "sensor",
    }
    assert "icon_tap_action" not in karten.kachel(eintrag)


def test_ohne_schaltbare_plattform_keine_bestaetigung(karten):
    """Ein Anzeigewert mit brenzligem Namen bekommt keine Schaltaktion."""
    eintrag = {
        "entity_id": "sensor.serviceausbrand_zaehler",
        "name": "Serviceausbrand Zähler",
        "bereich": "sensor",
    }
    assert "icon_tap_action" not in karten.kachel(eintrag)


# ---------------------------------------------------------------------------
# Export: das erzeugte Dashboard zum Selberbauen
# ---------------------------------------------------------------------------
def test_der_export_ist_gueltiges_yaml():
    """Der Text muss sich unverändert wieder einlesen lassen."""
    import yaml

    from custom_components.heatnexus.dashboard import als_yaml

    konfiguration = {
        "title": "Heizung",
        "views": [
            {"title": "Übersicht", "path": "uebersicht", "cards": [{"type": "tile"}]},
        ],
    }
    text = als_yaml(konfiguration)
    assert yaml.safe_load(text) == konfiguration


def test_der_export_behaelt_die_reihenfolge():
    """Alphabetisch sortiert stünde `views` vor `title` – schlecht zu lesen."""
    from custom_components.heatnexus.dashboard import als_yaml

    text = als_yaml({"title": "Heizung", "views": []})
    assert text.index("title:") < text.index("views:")


def test_der_export_schreibt_umlaute_aus():
    """Entwichene Zeichen wären im Rohkonfigurations-Editor unlesbar."""
    from custom_components.heatnexus.dashboard import als_yaml

    assert "Übersicht" in als_yaml({"title": "Übersicht"})


def _anlage_mit_teilen():
    return {
        "id": "anlage-1",
        "name": "Kesselhaus",
        "teile": [
            {
                "name": "PuroWIN",
                "id": "teil-1",
                "fct_type": 25,
                "symbol": "mdi:fire",
                "rang": 0,
                "entitaeten": [
                    {
                        "entity_id": "sensor.purowin_betriebsphase",
                        "name": "Betriebsphase",
                        "bereich": "sensor",
                        "hat_wert": True,
                        "kategorie": None,
                        "state_class": None,
                        "abgeleitet": False,
                    },
                    {
                        "entity_id": "sensor.purowin_kesseltemperatur_ist",
                        "name": "Kesseltemperatur Ist",
                        "bereich": "sensor",
                        "hat_wert": True,
                        "kategorie": None,
                        "state_class": None,
                        "abgeleitet": False,
                    },
                ],
            }
        ],
    }


def test_die_feste_zeichnung_traegt_nur_was_lovelace_liest(uebersichtsseite):
    """Zeichnung und Hilfslisten der Oberfläche gehören nicht in die Lovelace-Konfiguration."""
    seite = uebersichtsseite.uebersicht([_anlage_mit_teilen()], als_karte=False, badges=[])
    karten = [k for abschnitt in seite["sections"] for k in abschnitt["cards"]]
    [bild] = [k for k in karten if k.get("type") == "picture-elements"]
    assert set(bild) == {"type", "image", "dark_mode_image", "elements"}


def test_die_rolle_der_quellenwerte_bleibt_in_der_oberflaeche(uebersichtsseite):
    """Lovelace bekommt die Werte einer Wärmequelle ohne ihre Rolle; die braucht nur das Panel."""
    anlage = _anlage_mit_teilen()
    anlage["teile"].append(
        {
            "name": "Solaranlage",
            "fct_type": None,
            "art": "solar",
            "temperatur": "sensor.kollektor",
            "vorlauf": "sensor.solar_vl",
            "entitaeten": [],
        }
    )
    seite = uebersichtsseite.uebersicht([anlage], als_karte=False, badges=[])
    karten = [k for abschnitt in seite["sections"] for k in abschnitt["cards"]]
    [bild] = [k for k in karten if k.get("type") == "picture-elements"]
    quellenwerte = [
        e for e in bild["elements"] if e.get("entity") in {"sensor.kollektor", "sensor.solar_vl"}
    ]
    assert len(quellenwerte) == 2
    assert not any("quelle" in e or "name" in e for e in quellenwerte)


def _kartentypen(konfiguration: dict) -> list[str]:
    return [
        str(karte.get("type", ""))
        for ansicht in konfiguration["views"]
        for abschnitt in ansicht.get("sections", [])
        for karte in abschnitt.get("cards", [])
    ]


async def test_das_dashboard_nimmt_die_karte_sobald_das_modul_angemeldet_ist(
    dashboard, hass, monkeypatch
):
    """Sonst bliebe das mitgelieferte Dashboard ohne Animation und ohne Editor."""
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [_anlage_mit_teilen()])
    hass.data["heatnexus_karte_js"] = True

    typen = _kartentypen(dashboard.dashboard_konfiguration(hass))

    assert "custom:heatnexus-schaubild" in typen
    assert "picture-elements" not in typen


async def test_ohne_angemeldetes_modul_baut_das_dashboard_die_zeichnung(
    dashboard, hass, monkeypatch
):
    """Schlägt die Anmeldung fehl, zeigt die Ansicht ein Bild statt eines Fehlers."""
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [_anlage_mit_teilen()])
    hass.data.pop("heatnexus_karte_js", None)

    typen = _kartentypen(dashboard.dashboard_konfiguration(hass))

    assert "picture-elements" in typen
    assert "custom:heatnexus-schaubild" not in typen


async def test_das_geraet_einer_quelle_traegt_ihre_bauart(hass, anlagen):
    """Ohne die Bauart zeichnete das Schaubild die Quelle wie einen Anlagenteil."""
    from types import SimpleNamespace

    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import async_migrate_entry
    from custom_components.heatnexus.const import CONF_QUELLEN, CONF_SYSTEMS, DOMAIN

    quelle = {
        "id": "q1",
        "name": "Solaranlage",
        "art": "solar",
        "pumpe": True,
        "bedingung": {"art": "zustand", "quelle": "binary_sensor.solar"},
    }
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=1,
        data={CONF_SYSTEMS: [{"host": "192.0.2.10", "label": "Anlage 1"}]},
        options={"192.0.2.10": {CONF_QUELLEN: [quelle]}},
    )
    eintrag.add_to_hass(hass)
    await async_migrate_entry(hass, eintrag)
    eintrag.runtime_data = {
        "coordinators": {
            "192.0.2.10": SimpleNamespace(
                host="192.0.2.10",
                label="Anlage 1",
                client=SimpleNamespace(steuerung_kennung=lambda: "SN1"),
            )
        }
    }

    zuordnung = anlagen.quellen_nach_geraet(hass)

    assert zuordnung["SN1-waermequelle-q1"] == {
        "art": "solar",
        "pumpe": True,
        "temperatur": None,
        "vorlauf": None,
        "ruecklauf": None,
    }


@pytest.mark.parametrize(
    ("geraete", "erwartet"),
    [([], "pellets"), ([{"device_id": "SN1-60-0", "fct_type": 25}], None)],
)
async def test_ein_kessel_als_quelle_traegt_die_kesselart_der_anlage(
    hass, anlagen, geraete, erwartet
):
    """Ohne eigenen Kessel wählt die Anlage die Brennstoffart; neben einem Kessel bleibt die Quelle neutral."""
    from types import SimpleNamespace

    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import async_migrate_entry
    from custom_components.heatnexus.const import CONF_QUELLEN, CONF_SYSTEMS, DOMAIN

    quelle = {
        "id": "q1",
        "name": "FireWIN",
        "art": "kessel",
        "bedingung": {"art": "zustand", "quelle": "sensor.brenner"},
    }
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=1,
        data={CONF_SYSTEMS: [{"host": "192.0.2.10", "label": "Anlage 1"}]},
        options={"192.0.2.10": {CONF_QUELLEN: [quelle], "kesselart": "pellets"}},
    )
    eintrag.add_to_hass(hass)
    await async_migrate_entry(hass, eintrag)
    eintrag.runtime_data = {
        "coordinators": {
            "192.0.2.10": SimpleNamespace(
                host="192.0.2.10",
                label="Anlage 1",
                data={"devices": geraete},
                client=SimpleNamespace(steuerung_kennung=lambda: "SN1", geraeteklasse={}),
            )
        }
    }

    wahl = anlagen._schaubildwahl_je_geraet(hass)

    assert wahl.get("SN1-waermequelle-q1", (None,))[0] == erwartet


async def test_das_geraet_einer_quelle_steht_in_der_anlage(hass, anlagen):
    """Die Quelle hängt nur an ihrem Subeintrag und zählt als eigenes Gerät."""
    from types import SimpleNamespace

    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import async_migrate_entry
    from custom_components.heatnexus.const import CONF_QUELLEN, CONF_SYSTEMS, DOMAIN

    quelle = {
        "id": "q1",
        "name": "Solaranlage",
        "art": "solar",
        "pumpe": True,
        "bedingung": {"art": "zustand", "quelle": "binary_sensor.solar"},
    }
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        minor_version=1,
        data={CONF_SYSTEMS: [{"host": "192.0.2.10", "label": "Anlage 1"}]},
        options={"192.0.2.10": {CONF_QUELLEN: [quelle]}},
    )
    eintrag.add_to_hass(hass)
    await async_migrate_entry(hass, eintrag)
    eintrag.runtime_data = {
        "coordinators": {
            "192.0.2.10": SimpleNamespace(
                host="192.0.2.10",
                label="Anlage 1",
                data={},
                client=SimpleNamespace(steuerung_kennung=lambda: "SN1"),
            )
        }
    }
    [sub] = eintrag.subentries.values()
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        config_subentry_id=sub.subentry_id,
        identifiers={(DOMAIN, "SN1-waermequelle-q1")},
        name="Anlage 1 · Solaranlage",
    )
    er.async_get(hass).async_get_or_create(
        "binary_sensor",
        DOMAIN,
        "SN1-waermequelle-q1",
        config_entry=eintrag,
        config_subentry_id=sub.subentry_id,
        device_id=geraet.id,
    )

    [anlage] = anlagen.anlagen_lesen(hass)
    [teil] = anlage["teile"]
    assert (teil["name"], teil["art"], teil["quellenpumpe"]) == ("Solaranlage", "solar", True)


@pytest.mark.parametrize("kennungen", [{("fremd", "a", "b")}, {("fremd",)}, {"fremd", "abc"}])
async def test_fremde_geraetekennung_ohne_paarform_stoert_nicht(hass, anlagen, kennungen):
    """Home Assistant prüft die Form fremder Gerätekennungen nicht nach."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN

    geraete = dr.async_get(hass)
    fremd = MockConfigEntry(domain="fremd")
    fremd.add_to_hass(hass)
    geraete.async_get_or_create(config_entry_id=fremd.entry_id, identifiers=kennungen)
    eigen = MockConfigEntry(domain=DOMAIN)
    eigen.add_to_hass(hass)
    kessel = geraete.async_get_or_create(
        config_entry_id=eigen.entry_id, identifiers={(DOMAIN, "SN1-0")}, name="Kessel"
    )
    er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, "SN1-0-0-1-0", config_entry=eigen, device_id=kessel.id
    )

    [anlage] = anlagen.anlagen_lesen(hass)
    assert [teil["name"] for teil in anlage["teile"]] == ["Kessel"]


async def test_abgeschaltete_entitaeten_stehen_als_ruhend_beim_teil(hass, anlagen):
    """Abgeschaltet bleibt im Register und wird gemeldet; was gelöscht ist, fehlt ganz."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN

    eigen = MockConfigEntry(domain=DOMAIN)
    eigen.add_to_hass(hass)
    puffer = dr.async_get(hass).async_get_or_create(
        config_entry_id=eigen.entry_id, identifiers={(DOMAIN, "SN1-16")}, name="Puffer"
    )
    register = er.async_get(hass)

    def neu(bereich: str, kennung: str, **rest):
        return register.async_get_or_create(
            bereich, DOMAIN, kennung, config_entry=eigen, device_id=puffer.id, **rest
        )

    neu("sensor", "SN1-16-0-1-0", original_name="Puffertemperatur oben")
    abgeschaltet = neu("select", "SN1-16-0-20-15", disabled_by=er.RegistryEntryDisabler.USER)
    geloescht = neu("switch", "SN1-16-0-2-16")
    register.async_remove(geloescht.entity_id)

    [anlage] = anlagen.anlagen_lesen(hass)
    [teil] = anlage["teile"]
    assert [e["entity_id"] for e in teil["ruhend"]] == [abgeschaltet.entity_id]
    gelesen = [e["entity_id"] for e in teil["entitaeten"] + teil["ruhend"]]
    assert geloescht.entity_id not in gelesen


async def test_ein_ganz_abgeschaltetes_geraet_behaelt_seine_taste_im_schnellzugriff(hass, anlagen):
    """Ohne sichtbare Entität ist das Gerät kein Teil der Anlage; seine Taste bleibt in der Wahl."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.panel.daten import anlage_daten

    eigen = MockConfigEntry(domain=DOMAIN)
    eigen.add_to_hass(hass)
    geraete = dr.async_get(hass)

    def geraet(kennung: str, name: str, **rest):
        neu = geraete.async_get_or_create(
            config_entry_id=eigen.entry_id, identifiers={(DOMAIN, kennung)}, name=name
        )
        return geraete.async_update_device(neu.id, **rest) if rest else neu

    steuerung = geraet("SN1", "Heizhaus")
    kreis = geraet("SN1-14-0", "Heizkreis", via_device_id=steuerung.id)
    puffer = geraet(
        "SN1-16-0", "Puffer", via_device_id=steuerung.id, disabled_by=dr.DeviceEntryDisabler.USER
    )
    register = er.async_get(hass)
    register.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-14-0-1-0",
        config_entry=eigen,
        device_id=kreis.id,
        original_name="Vorlauftemperatur Ist",
    )
    register.async_get_or_create(
        "select",
        DOMAIN,
        "SN1-16-20-15-0",
        config_entry=eigen,
        device_id=puffer.id,
        original_name="Betriebswahl",
        disabled_by=er.RegistryEntryDisabler.DEVICE,
    )

    [anlage] = anlagen.anlagen_lesen(hass)
    assert anlage["id"] == steuerung.id
    assert [teil["name"] for teil in anlage["teile"]] == ["Heizkreis"]
    ruhend = anlage_daten(anlage)["schnellzugriff_ruhend"]
    assert [(e["kennung"], e["teilname"]) for e in ruhend] == [("SN1-16-0|betriebswahl", "Puffer")]


async def test_die_bezeichnung_eines_programms_kommt_mit(hass, anlagen):
    """Der Name bleibt der des Geräts; die Bezeichnung steht daneben."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN

    eigen = MockConfigEntry(domain=DOMAIN)
    eigen.add_to_hass(hass)
    kreis = dr.async_get(hass).async_get_or_create(
        config_entry_id=eigen.entry_id, identifiers={(DOMAIN, "SN1-0")}, name="Heizkreis"
    )
    register = er.async_get(hass)
    programm = register.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-0-3-62-0",
        config_entry=eigen,
        device_id=kreis.id,
        original_name="Heizprogramm 2",
    )
    register.async_update_entity_options(
        programm.entity_id, DOMAIN, {"bezeichnung": "Übergangszeit"}
    )

    [anlage] = anlagen.anlagen_lesen(hass)
    [eintrag] = anlage["teile"][0]["entitaeten"]
    assert eintrag["name"] == "Heizprogramm 2"
    assert eintrag["bezeichnung"] == "Übergangszeit"


def test_meldungen_zeigen_text_und_abhilfe(uebersichtsseite):
    """Die Abhilfe steht nur im Attribut; die Kachel zeigte sie nicht."""
    seite = uebersichtsseite.uebersicht([_anlage(_kessel())], als_karte=False, badges=[])
    karten = [
        karte
        for abschnitt in seite["sections"]
        for karte in abschnitt["cards"]
        if karte.get("type") == "markdown"
    ]
    assert len(karten) == 1
    inhalt = karten[0]["content"]
    assert "state_attr('sensor.klartext', 'meldungen')" in inhalt
    assert "e.text" in inhalt and "e.info" in inhalt
    # Zwei Anlagen melden dieselben Teile; der Titel sagt, welches.
    assert karten[0]["title"] == "Kesselhaus · PuroWIN"


async def test_die_automatik_ist_keine_anlage(hass, anlagen):
    """System- und Kreisgerät der Automatik erscheinen weder als Anlage noch als Teil."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.registrierung import uebergeordnet

    eintrag = MockConfigEntry(domain=DOMAIN, data={})
    eintrag.add_to_hass(hass)
    geraete, register = dr.async_get(hass), er.async_get(hass)
    system = geraete.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, f"{eintrag.entry_id}-automatik")},
        name="HeatNexus Automatik",
    )
    kreis = geraete.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-2-0-automatik")},
        name="Automatik Heizkreis",
        **uebergeordnet(hass, f"{eintrag.entry_id}-automatik", eintrag.entry_id),
    )
    for geraet, kennung in (
        (system, "e1-automatik-system-status"),
        (kreis, "SN1-2-0-automatik-zustand"),
    ):
        register.async_get_or_create(
            "sensor", DOMAIN, kennung, config_entry=eintrag, device_id=geraet.id
        )

    assert anlagen.anlagen_lesen(hass) == []


async def test_der_deutsche_name_kommt_aus_dem_deskriptor(hass, anlagen):
    """Gesucht wird am Datenpunkt, nicht an einem selbst vergebenen Namen."""
    from types import SimpleNamespace

    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_SPRACHE, DOMAIN

    # Deutsch: Der Registrierungsname ohne Beschreibung ist dann schon deutsch.
    eigen = MockConfigEntry(domain=DOMAIN, options={CONF_SPRACHE: "de"})
    eigen.add_to_hass(hass)
    eigen.runtime_data = {
        "coordinators": {
            "192.0.2.10": SimpleNamespace(
                data={
                    "devices": [
                        {
                            "id": "SN1-0-0-7-0",
                            "name": "Boiler temp. current value",
                            "name_de": "Kesseltemperatur Ist",
                        }
                    ]
                }
            )
        }
    }
    kessel = dr.async_get(hass).async_get_or_create(
        config_entry_id=eigen.entry_id, identifiers={(DOMAIN, "SN1-0")}, name="Kessel"
    )
    register = er.async_get(hass)
    for kennung, name in (
        ("SN1-0-0-7-0", "Boiler temp. current value"),
        ("SN1-0-3-62-0", "Heizprogramm 2"),
    ):
        eintrag = register.async_get_or_create(
            "sensor", DOMAIN, kennung, config_entry=eigen, device_id=kessel.id, original_name=name
        )
        register.async_update_entity(eintrag.entity_id, name=f"Eigener Name {kennung}")

    [anlage] = anlagen.anlagen_lesen(hass)
    muster = {e["name"]: e["name_de"] for e in anlage["teile"][0]["entitaeten"]}
    assert muster == {
        "Eigener Name SN1-0-0-7-0": "Kesseltemperatur Ist",
        "Eigener Name SN1-0-3-62-0": "Heizprogramm 2",
    }


async def test_ohne_deskriptor_kommt_der_deutsche_name_aus_der_adresse(hass, anlagen):
    """Bei fremder Sprache und fehlender Beschreibung gilt der Herstellername der Adresse."""
    from types import SimpleNamespace

    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_SPRACHE, DOMAIN

    eigen = MockConfigEntry(domain=DOMAIN, options={CONF_SPRACHE: "en"})
    eigen.add_to_hass(hass)
    eigen.runtime_data = {
        "coordinators": {
            "192.0.2.10": SimpleNamespace(
                data={"devices": [{"device_id": "SN1-0", "fct_type": 10, "prefix": "/1/15/0"}]},
                client=SimpleNamespace(geraeteklasse={"15": "2009"}),
            )
        }
    }
    kessel = dr.async_get(hass).async_get_or_create(
        config_entry_id=eigen.entry_id, identifiers={(DOMAIN, "SN1-0")}, name="Boiler"
    )
    er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-0-0-7-0",
        config_entry=eigen,
        device_id=kessel.id,
        original_name="Boiler temp. current value",
    )

    [anlage] = anlagen.anlagen_lesen(hass)
    [teil] = anlage["teile"]
    assert teil["modell"] == "LogWIN Holzvergaserkessel"
    assert [e["name_de"] for e in teil["entitaeten"]] == ["Kesseltemperatur"]


async def test_das_modell_kommt_auch_aus_der_adresse(hass, anlagen):
    """Die meisten Beschreibungen tragen den Knoten nur in `oid`, nicht in `prefix`."""
    from types import SimpleNamespace

    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN

    eigen = MockConfigEntry(domain=DOMAIN)
    eigen.add_to_hass(hass)
    beschreibungen = [
        {"device_id": "SN1-0", "fct_type": 10, "id": "SN1-0-status"},
        {"device_id": "SN1-0", "fct_type": 10, "oid": "/1/15/0/0/7/0", "id": "SN1-0-0-7-0"},
    ]
    eigen.runtime_data = {
        "coordinators": {
            "192.0.2.10": SimpleNamespace(
                data={"devices": beschreibungen},
                client=SimpleNamespace(geraeteklasse={"15": "2009"}),
            )
        }
    }
    kessel = dr.async_get(hass).async_get_or_create(
        config_entry_id=eigen.entry_id, identifiers={(DOMAIN, "SN1-0")}, name="Kessel"
    )
    er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, "SN1-0-0-7-0", config_entry=eigen, device_id=kessel.id
    )

    [anlage] = anlagen.anlagen_lesen(hass)
    assert anlage["teile"][0]["modell"] == "LogWIN Holzvergaserkessel"


def _dashboard_anlage():
    def eintrag(entity_id: str, name: str, **rest):
        return {
            "entity_id": entity_id,
            "name": name,
            "bereich": entity_id.split(".")[0],
            "hat_wert": True,
            "kategorie": None,
            "state_class": None,
            "abgeleitet": False,
            "schluessel": None,
            "meldungsart": None,
            "wert": 70.0,
            **rest,
        }

    anlage = _anlage_mit_teilen()
    anlage["teile"][0]["entitaeten"] = [
        # Alphabetisch: Die Ersatznamen sortieren dann wie die deutschen.
        eintrag("sensor.betriebsphase", "Betriebsphase"),
        eintrag("sensor.brennerstarts", "Brennerstarts", state_class="total_increasing"),
        eintrag("sensor.kesseltemperatur_ist", "Kesseltemperatur Ist"),
        eintrag(
            "sensor.meldung_klartext",
            "Meldung Klartext",
            kategorie="diagnostic",
            meldungsart="fe01text",
        ),
        eintrag(
            "binary_sensor.stoerung",
            "Störung gemeldet",
            kategorie="diagnostic",
            meldungsart="fe01stoerung",
        ),
        eintrag("sensor.nachstellzeit", "Nachstellzeit"),
        eintrag("button.serviceausbrand", "Serviceausbrand"),
    ]
    return anlage


def _alle_ansichten(anlage, teil, uebersichtsseite, anlagenseite, wartungsseite, details):
    """Alle Ansichten einer Anlage; fehlende (`None`) entfallen."""
    ansichten = [
        uebersichtsseite.uebersicht([anlage], als_karte=False, badges=[]),
        anlagenseite.arbeitsseite(anlage),
        wartungsseite.wartung([anlage]),
        wartungsseite.auswertung([anlage]),
        details.unteransicht(anlage, teil),
    ]
    return [a for a in ansichten if a]


def test_englische_namen_ergeben_dasselbe_dashboard(
    uebersichtsseite, anlagenseite, wartungsseite, details
):
    """Zeigerinstrument, Reihenfolge, Rückfrage und Meldungen folgen dem deutschen Namen."""
    deutsch = _dashboard_anlage()
    teile, namen = auf_englisch(deutsch["teile"])
    englisch = {**deutsch, "teile": teile}

    def ansichten_von(anlage):
        [teil] = anlage["teile"]
        return _alle_ansichten(anlage, teil, uebersichtsseite, anlagenseite, wartungsseite, details)

    assert zurueck_auf_deutsch(ansichten_von(englisch), namen) == ansichten_von(deutsch)
    kacheln = [k for a in ansichten_von(deutsch) for s in a["sections"] for k in s["cards"]]
    assert any(k.get("icon_tap_action") for k in kacheln)
    assert any(k.get("type") == "markdown" for k in kacheln)


# Merkmale deutscher Texte: Umlaute und häufige kurze Wörter.
DEUTSCH = re.compile(
    r"[äöüÄÖÜß]|\b(und|der|die|das|nicht|bis|von|mit|keine|seit|oder|für|zum|zur|Uhr|heute|"
    r"Wert|Zähler|Anlage|Heizung|Monat|dieser)\b"
)
SICHTBAR = frozenset(
    {
        "title",
        "name",
        "heading",
        "content",
        "confirmation_text",
        "text",
        "titel_bild",
        "titel_liste",
    }
)


def _sichtbare_texte(wert, schluessel=None) -> list[str]:
    if isinstance(wert, dict):
        return [t for k, v in wert.items() for t in _sichtbare_texte(v, k)]
    if isinstance(wert, list):
        return [t for v in wert for t in _sichtbare_texte(v, schluessel)]
    if isinstance(wert, str) and schluessel in SICHTBAR and "{%" not in wert:
        return [wert]
    return []


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_in_fremder_sprache_bleibt_im_dashboard_nichts_deutsch(
    sprache, uebersichtsseite, anlagenseite, wartungsseite, details, badges
):
    """Jede Überschrift, jeder Kartenname und jede Rückfrage erscheint übersetzt."""
    from custom_components.heatnexus.texte import LOVELACE_FELDER, Woerterbuch, uebersetze_baum

    anlage = _dashboard_anlage()
    anlage["teile"][0]["entitaeten"].append(
        {
            **anlage["teile"][0]["entitaeten"][0],
            "entity_id": "sensor.laufzeit_bis_reinigung",
            "name": "Laufzeit bis Reinigung",
        }
    )
    teile, _namen = auf_englisch(anlage["teile"])
    englisch = {**anlage, "teile": teile}
    [teil] = englisch["teile"]
    fertig = uebersetze_baum(
        _alle_ansichten(englisch, teil, uebersichtsseite, anlagenseite, wartungsseite, details),
        Woerterbuch(sprache),
        LOVELACE_FELDER,
    )
    eigene = {anlage["name"], teil["name"]}
    fremd = _anlage(
        {
            **_kessel(),
            "entitaeten": [
                _e("sensor.phase", "Operating phase", schluessel="operating_phase"),
                _e("sensor.ist", "Boiler temperature", schluessel="boiler_temperature"),
                _e("sensor.vorrat", "Fuel storage", schluessel="fuel_storage_status")
                | {"optionen": {0: "Error", 1: "Empty"}},
                _e("sensor.asche", "Ash", schluessel="maintenance_ash_hours"),
                _e("sensor.reinigung", "Cleaning", schluessel="maintenance_cleaning_hours"),
                _e("sensor.haupt", "Main", schluessel="maintenance_main_cleaning_hours"),
                _e("sensor.service", "Service", schluessel="maintenance_service_hours"),
            ],
        },
        name="",
    )
    zweite = _anlage(
        {**fremd["teile"][0], "id": "zweiter0123456789"},
        name="Werkstatt",
        kennung="werkst0123456789",
    )
    kopf = [
        badges.badge("sensor.x", "Außen"),
        badges.badge("sensor.y", "Automatik"),
        badges.badge("sensor.z", "Automatik · Kesselhaus"),
    ]
    woerter = Woerterbuch(sprache)
    liste = [*badges.uebersicht_anlagenbadges([fremd, zweite], uebersetze=woerter), *kopf]
    uebersetzt = uebersetze_baum({"badges": liste}, woerter, LOVELACE_FELDER)
    kurz = {b["name"].split(" · ")[-1] for b in uebersetzt["badges"]}
    feste = ("Kessel", "Vorratsbehälter", "Asche", "Reinigung", "Hauptreinigung", "Wartung")
    kurz |= {b["name"].split(" · ")[0] for b in uebersetzt["badges"]}
    deutsch = sorted(kurz & {*feste, "Außen", "Automatik"})
    assert not deutsch, f"{sprache}: Badges ohne Übersetzung: {deutsch}"
    assert {woerter(n) for n in feste} <= kurz
    fertig = {"ansichten": fertig, "badges": uebersetzt}

    def ohne_eigene(text: str) -> str:
        for name in eigene:
            text = text.replace(name, "")
        return text

    reste = sorted({t for t in _sichtbare_texte(fertig) if DEUTSCH.search(ohne_eigene(t))})
    assert not reste, f"{sprache}: noch deutsch: {reste}"


def _e(entity_id: str, name: str, **rest) -> dict:
    return {
        "entity_id": entity_id,
        "name": name,
        "bereich": entity_id.split(".")[0],
        "hat_wert": True,
        "kategorie": None,
        "state_class": None,
        "abgeleitet": False,
        "schluessel": None,
        "meldungsart": None,
        "wert": 70.0,
        **rest,
    }


def _kessel() -> dict:
    return {
        "name": "PuroWIN",
        "id": "kessel0123456789",
        "fct_type": 25,
        "symbol": "mdi:fire",
        "rang": 10,
        "entitaeten": [
            _e("sensor.betriebsphase", "Betriebsphase", schluessel="operating_phase"),
            _e("sensor.kessel_ist", "Kesseltemperatur Ist", schluessel="boiler_temperature"),
            _e("sensor.leistung", "Kesselleistung", schluessel="boiler_power"),
            _e("sensor.abgas", "Abgastemperatur", schluessel="flue_gas_temperature"),
            _e("select.betriebswahl", "Betriebswahl", schluessel="mode_selection"),
            _e("button.serviceausbrand", "Serviceausbrand"),
            _e("number.kurve", "Heizkurve", kategorie="config"),
            _e("sensor.software", "Softwareversion", kategorie="diagnostic"),
            _e(
                "sensor.klartext",
                "Meldung Klartext",
                kategorie="diagnostic",
                meldungsart="fe01text",
            ),
            _e(
                "binary_sensor.stoerung",
                "Störung gemeldet",
                kategorie="diagnostic",
                meldungsart="fe01stoerung",
            ),
        ],
    }


def test_ansicht_traegt_titel_und_kein_symbol(karten):
    ansicht = karten.ansicht("Wartung", "wartung", [])
    assert ansicht["title"] == "Wartung"
    assert "icon" not in ansicht
    assert ansicht["type"] == "sections"


def test_unteransicht_fuehrt_zurueck(karten):
    ansicht = karten.ansicht("Kesselhaus · PuroWIN", "teil-abc", [], zurueck="anlage-xyz")
    assert ansicht["subview"] is True
    assert ansicht["back_path"] == "/heatnexus/anlage-xyz"


def test_ueberschrift_mit_ziel_navigiert(karten):
    karte = karten.ueberschrift("PuroWIN", ziel="teil-abc")
    assert karte["tap_action"] == {"action": "navigate", "navigation_path": "/heatnexus/teil-abc"}


def test_auswahl_trennt_messwert_bedienung_einstellung_diagnose(auswahl):
    teil = _kessel()
    assert [e["entity_id"] for e in auswahl.bedienung(teil)] == [
        "select.betriebswahl",
        "button.serviceausbrand",
    ]
    assert "sensor.abgas" in [e["entity_id"] for e in auswahl.messwerte(teil)]
    assert [e["entity_id"] for e in auswahl.einstellungen(teil)] == ["number.kurve"]
    assert "sensor.software" in [e["entity_id"] for e in auswahl.diagnose(teil)]


def test_baureihe_ohne_eintrag_hat_keine_zeigerinstrumente(auswahl):
    teil = {**_kessel(), "fct_type": 999}
    assert auswahl.zeigerinstrumente(teil) == []


def test_zeitprogramme_stehen_nicht_unter_einstellungen(auswahl):
    teil = {
        **_kessel(),
        "entitaeten": [
            *_kessel()["entitaeten"],
            _e("sensor.heizprogramm_1", "Programm 1", kategorie="config"),
        ],
    }
    assert "sensor.heizprogramm_1" not in [e["entity_id"] for e in auswahl.einstellungen(teil)]
    assert "sensor.heizprogramm_1" in [e["entity_id"] for e in auswahl.zeitprogramme(teil)]


def test_zeigerinstrumente_nach_modul(auswahl):
    paare = auswahl.zeigerinstrumente(_kessel())
    assert [e["entity_id"] for e, _ in paare] == ["sensor.kessel_ist", "sensor.leistung"]
    assert paare[0][1]["max"] == 95


def test_meldungskarte_erscheint_nur_bei_stoerung(karten, auswahl):
    teil = _kessel()
    karte = karten.meldungskarte(auswahl.klartext(teil), "PuroWIN", auswahl.stoerung(teil))
    assert karte["visibility"] == [
        {"condition": "state", "entity": "binary_sensor.stoerung", "state": "on"}
    ]
    assert "state_attr('sensor.klartext', 'meldungen')" in karte["content"]


def test_auswahl_und_zahl_bekommen_bedienfelder(karten):
    auswahlkachel = karten.kachel(_e("select.betriebswahl", "Betriebswahl"))
    zahl = karten.kachel(_e("number.korrektur", "Komfortkorrektur"))
    assert auswahlkachel["features"] == [{"type": "select-options"}]
    assert zahl["features"] == [{"type": "numeric-input", "style": "buttons"}]


def _anlage(*teile: dict, name: str = "Kesselhaus", kennung: str = "anlage0123456789") -> dict:
    return {"id": kennung, "name": name, "teile": list(teile)}


def _kessel_mit_geraeteinfo() -> dict:
    teil = _kessel()
    teil["entitaeten"] += [
        _e("sensor.hardware", "Hardwareversion", adresse="4/93"),
        _e("sensor.mac", "MAC-Adresse", adresse="39/112"),
        _e("sensor.dp_39_14", "Datenpunkt 39/14", adresse="39/14"),
    ]
    return teil


def test_der_zustand_zeigt_keine_geraeteinfo(anlagenseite):
    """Versionen, Kennungen und namenlose Datenpunkte stehen nicht zwischen den Messwerten."""
    seite = anlagenseite.arbeitsseite(_anlage(_kessel_mit_geraeteinfo()))
    kacheln = [k["entity"] for s in seite["sections"] for k in s["cards"] if k["type"] == "tile"]
    assert "sensor.abgas" in kacheln
    assert not {"sensor.hardware", "sensor.mac", "sensor.dp_39_14"} & set(kacheln)


def test_die_geraeteinfo_steht_in_der_diagnose(details):
    teil = _kessel_mit_geraeteinfo()
    ansicht = details.unteransicht(_anlage(teil), teil)
    [diagnose] = [s for s in ansicht["sections"] if s["cards"][0]["heading"] == "Diagnose"]
    assert {"sensor.hardware", "sensor.mac"} <= {k.get("entity") for k in diagnose["cards"]}


def test_unteransicht_gliedert_nach_zweck(details):
    ansicht = details.unteransicht(_anlage(_kessel()), _kessel())
    titel = [s["cards"][0]["heading"] for s in ansicht["sections"]]
    assert titel == ["Bedienung", "Messwerte", "Einstellungen", "Diagnose"]
    assert ansicht["title"] == "Kesselhaus · PuroWIN"
    assert ansicht["path"] == "teil-kessel01"
    assert ansicht["back_path"] == "/heatnexus/anlage-anlage01"


def test_teil_ohne_werte_hat_keine_unteransicht(details):
    leer = {**_kessel(), "entitaeten": []}
    assert details.unteransicht(_anlage(leer), leer) is None


def test_unteransicht_zeigt_zeitprogramme(details):
    """Zeitprogramme erscheinen in eigener Sektion zwischen Messwerte und Einstellungen."""
    teil_mit_zeitprogramm = {
        **_kessel(),
        "entitaeten": [
            *_kessel()["entitaeten"],
            _e("sensor.heizprogramm_1", "Programm 1", schluessel="heating_program_1"),
        ],
    }
    ansicht = details.unteransicht(_anlage(teil_mit_zeitprogramm), teil_mit_zeitprogramm)
    titel = [s["cards"][0]["heading"] for s in ansicht["sections"]]
    assert titel == ["Bedienung", "Messwerte", "Zeitprogramme", "Einstellungen", "Diagnose"]
    # Programm 1 erscheint unter Zeitprogramme (Index 2), nicht unter Messwerte (Index 1)
    zeitprogramme_section = ansicht["sections"][2]
    entity_ids = [c.get("entity") for c in zeitprogramme_section["cards"]]
    assert "sensor.heizprogramm_1" in entity_ids
    kachel = next(
        c for c in zeitprogramme_section["cards"] if c.get("entity") == "sensor.heizprogramm_1"
    )
    # Der Zustand wäre ein langer Satz; die Kachel zeigt ihn nicht und führt zum Panel.
    assert kachel["state_content"] == []
    assert kachel["tap_action"]["action"] == "navigate"


def _karten(ansicht: dict) -> list[dict]:
    return [k for s in ansicht["sections"] for k in s["cards"]]


def test_arbeitsseite_zeigt_zeiger_zustand_bedienung(anlagenseite):
    seite = anlagenseite.arbeitsseite(_anlage(_kessel()))
    karten = _karten(seite)
    kopf = karten[0]
    assert kopf["heading"] == "PuroWIN"
    assert kopf["tap_action"]["navigation_path"] == "/heatnexus/teil-kessel01"
    assert [k["entity"] for k in karten if k["type"] == "gauge"] == [
        "sensor.kessel_ist",
        "sensor.leistung",
    ]
    unter = [k["heading"] for k in karten if k.get("heading_style") == "subtitle"]
    assert unter == ["Zustand", "Bedienung"]
    # Was als Zeiger steht, steht nicht noch einmal als Kachel.
    kacheln = [k["entity"] for k in karten if k["type"] == "tile"]
    assert "sensor.kessel_ist" not in kacheln and "sensor.abgas" in kacheln
    assert "icon" not in seite and seite["path"] == "anlage-anlage01"


def test_arbeitsseite_neben_der_uebersicht_ohne_meldung(anlagenseite):
    seite = anlagenseite.arbeitsseite(_anlage(_kessel()))
    assert not [k for k in _karten(seite) if k.get("type") == "markdown"]
    assert "badges" not in seite


async def test_die_seite_einer_anlage_zeigt_den_ausfall(dashboard, badges, hass, monkeypatch):
    """Dieselbe Badge wie in der Übersicht; ihr Name kommt ohne die Anlage aus."""
    eine = _anlage(_kessel())
    eine["steuerung_entitaeten"] = [
        {"entity_id": "sensor.anlagenzustand", "uebersetzung": "anlagenzustand"}
    ]
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [eine])
    [badge] = dashboard.dashboard_konfiguration(hass)["views"][1]["badges"]
    [uebersicht] = [
        b for b in badges.uebersicht_anlagenbadges([eine]) if b["entity"] == "sensor.anlagenzustand"
    ]
    # Der Name folgt der Sprache der Anlage, die Übersicht stellt die Anlage voran.
    assert badge["name"]
    assert {**badge, "name": ""} == {**uebersicht, "name": ""}


async def test_einzelanlage_traegt_die_badges(dashboard, hass, monkeypatch):
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [_anlage(_kessel())])
    seite = dashboard.dashboard_konfiguration(hass)["views"][0]
    stoerung = [b for b in seite["badges"] if b["entity"] == "binary_sensor.stoerung"]
    assert stoerung and stoerung[0]["visibility"][0]["state"] == "on"


def _automatikstatus(hass, eintrag, **rest):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.automatik.verwaltung import system_unique_id

    return er.async_get(hass).async_get_or_create(
        "sensor",
        "heatnexus",
        system_unique_id(eintrag.entry_id, "status"),
        config_entry=eintrag,
        **rest,
    )


async def test_kennwerte_nehmen_die_gewaehlte_aussentemperatur(badges, hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_AUSSENTEMPERATUR

    MockConfigEntry(domain="heatnexus", data={}).add_to_hass(hass)
    gewaehlt = MockConfigEntry(
        domain="heatnexus", data={}, options={CONF_AUSSENTEMPERATUR: "sensor.wetter"}
    )
    gewaehlt.add_to_hass(hass)
    hass.states.async_set("sensor.wetter", "12")
    status = _automatikstatus(hass, gewaehlt)
    liste = badges.uebersichtszeile(hass, [])
    assert [b["entity"] for b in liste] == ["sensor.wetter", status.entity_id]
    assert [b["name"] for b in liste] == ["Außen", "Automatik"]


async def test_eine_verschwundene_aussentemperatur_weicht_der_erkannten(badges, hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_AUSSENTEMPERATUR

    MockConfigEntry(
        domain="heatnexus", data={}, options={CONF_AUSSENTEMPERATUR: "sensor.gibt_es_nicht"}
    ).add_to_hass(hass)
    kessel = _kessel()
    kessel["entitaeten"].append(
        _e("sensor.aussen", "Außentemperatur", schluessel="outdoor_temperature")
    )
    liste = badges.uebersichtszeile(hass, [_anlage(kessel)])
    assert [b["entity"] for b in liste][:1] == ["sensor.aussen"]


@pytest.mark.parametrize("abgeschaltet", [True, False])
async def test_eine_abgeschaltete_aussentemperatur_weicht_der_erkannten(badges, hass, abgeschaltet):
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_AUSSENTEMPERATUR

    wetter = er.async_get(hass).async_get_or_create(
        "sensor",
        "wetter",
        "aussen",
        disabled_by=er.RegistryEntryDisabler.USER if abgeschaltet else None,
    )
    MockConfigEntry(
        domain="heatnexus", data={}, options={CONF_AUSSENTEMPERATUR: wetter.entity_id}
    ).add_to_hass(hass)
    kessel = _kessel()
    kessel["entitaeten"].append(
        _e("sensor.aussen", "Außentemperatur", schluessel="outdoor_temperature")
    )
    liste = badges.uebersichtszeile(hass, [_anlage(kessel)])
    assert liste[0]["entity"] == ("sensor.aussen" if abgeschaltet else wetter.entity_id)


def _kreisautomatik(hass, eintrag, device_id, name, label="Kesselhaus", **rest):
    """Laufzeit eines Heizkreises samt registriertem Zustandssensor."""
    from types import SimpleNamespace

    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.automatik.verwaltung import unique_id, verwaltung_holen

    verwaltung_holen(hass).laufzeiten[device_id] = SimpleNamespace(
        entry_id=eintrag.entry_id,
        device_id=device_id,
        name=name,
        coordinator=SimpleNamespace(label=label),
    )
    return er.async_get(hass).async_get_or_create(
        "sensor",
        "heatnexus",
        unique_id(device_id, "zustand"),
        config_entry=eintrag,
        **rest,
    )


async def test_kreisbadge_zeigt_die_kurzfassung_bei_abweichung(badges, hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(domain="heatnexus", data={})
    eintrag.add_to_hass(hass)
    status = _automatikstatus(hass, eintrag)
    zustand = _kreisautomatik(hass, eintrag, "hk1", "Heizkreis 1")
    liste = badges.uebersichtszeile(hass, [])
    assert [b["entity"] for b in liste] == [status.entity_id, zustand.entity_id]
    assert [b["name"] for b in liste] == ["Automatik", "Automatik Kesselhaus · Heizkreis 1"]
    assert liste[1]["state_content"] == "kurz"
    [sichtbar] = liste[1]["visibility"]
    assert sichtbar["condition"] == "or"
    abweichung, offen = sichtbar["conditions"]
    zustand_id = {"condition": "state", "entity": zustand.entity_id}
    assert abweichung == {**zustand_id, "state_not": ["programm", "aus"]}
    # Auch im Programm sichtbar, solange die Steuerung einen Eingriff nicht angenommen hat.
    assert offen == {
        **zustand_id,
        "attribute": "nicht_geschrieben",
        "state": ["auswahl", "budget", "ohne_antwort", "abgelehnt"],
    }
    assert "state_content" not in liste[0]


async def test_der_automatikstatus_erscheint_nur_bei_abweichung(badges, hass):
    """Bereit, beobachtend oder aus ist der Normalfall und braucht keine Badge."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(domain="heatnexus", data={})
    eintrag.add_to_hass(hass)
    status = _automatikstatus(hass, eintrag)
    [badge] = badges.uebersichtszeile(hass, [])
    assert badge["visibility"] == [
        {
            "condition": "state",
            "entity": status.entity_id,
            "state_not": ["aus", "beobachten", "bereit"],
        }
    ]


async def test_kreisbadges_je_heizkreis(badges, hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(domain="heatnexus", data={})
    eintrag.add_to_hass(hass)
    _automatikstatus(hass, eintrag)
    erster = _kreisautomatik(hass, eintrag, "hk1", "Heizkreis 1")
    zweiter = _kreisautomatik(hass, eintrag, "hk2", "Heizkreis 2", label="")
    liste = badges.uebersichtszeile(hass, [])
    assert [b["entity"] for b in liste[1:]] == [erster.entity_id, zweiter.entity_id]
    assert [b["name"] for b in liste[1:]] == [
        "Automatik Kesselhaus · Heizkreis 1",
        "Automatik Heizkreis 2",
    ]


async def test_kreisbadges_gleichnamiger_heizkreise_tragen_die_kennung(badges, hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(domain="heatnexus", data={})
    eintrag.add_to_hass(hass)
    _kreisautomatik(hass, eintrag, "hk1", "Heizkreis")
    _kreisautomatik(hass, eintrag, "hk2", "Heizkreis")
    namen = [b["name"] for b in badges.uebersichtszeile(hass, [])]
    assert namen == [
        "Automatik Kesselhaus · Heizkreis (hk1)",
        "Automatik Kesselhaus · Heizkreis (hk2)",
    ]


async def test_zwei_automatiksysteme_tragen_den_eintrag_im_namen(badges, hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    erster = MockConfigEntry(domain="heatnexus", data={}, title="Kesselhaus")
    zweiter = MockConfigEntry(domain="heatnexus", data={}, title="Werkstatt")
    erster.add_to_hass(hass)
    zweiter.add_to_hass(hass)
    status_eins = _automatikstatus(hass, erster)
    status_zwei = _automatikstatus(hass, zweiter)
    kreis = _kreisautomatik(hass, zweiter, "hk1", "Heizkreis 1", label="Werkstatt")
    liste = badges.uebersichtszeile(hass, [])
    assert [b["entity"] for b in liste] == [
        status_eins.entity_id,
        status_zwei.entity_id,
        kreis.entity_id,
    ]
    assert [b["name"] for b in liste] == [
        "Automatik · Kesselhaus",
        "Automatik · Werkstatt",
        "Automatik Werkstatt · Heizkreis 1",
    ]


async def test_kreisbadge_fehlt_wenn_abgeschaltet(badges, hass):
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(domain="heatnexus", data={})
    eintrag.add_to_hass(hass)
    _automatikstatus(hass, eintrag)
    _kreisautomatik(hass, eintrag, "hk1", "Heizkreis 1", disabled_by=er.RegistryEntryDisabler.USER)
    zweiter = _kreisautomatik(hass, eintrag, "hk2", "Heizkreis 2")
    liste = badges.uebersichtszeile(hass, [])
    assert [b["name"] for b in liste] == ["Automatik", "Automatik Kesselhaus · Heizkreis 2"]
    assert liste[1]["entity"] == zweiter.entity_id


async def test_kennwerte_ohne_abgeschaltete_automatik(badges, hass):
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    eintrag = MockConfigEntry(domain="heatnexus", data={})
    eintrag.add_to_hass(hass)
    _automatikstatus(hass, eintrag, disabled_by=er.RegistryEntryDisabler.USER)
    assert badges.uebersichtszeile(hass, []) == []


async def test_einzelanlage_beginnt_mit_der_uebersicht(dashboard, hass, monkeypatch):
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [_anlage(_kessel())])
    erste, zweite, *_ = dashboard.dashboard_konfiguration(hass)["views"]
    assert erste["path"] == "uebersicht"
    assert [s["cards"][0].get("heading") for s in erste["sections"]][-1] == "Kesselhaus"
    assert zweite["path"] == "anlage-anlage01"
    assert "badges" not in zweite
    assert not [k for k in _karten(zweite) if str(k.get("type", "")).startswith("custom:")]
    assert not [k for k in _karten(zweite) if k.get("type") == "markdown"]


async def test_zwei_anlagen_melden_nur_in_der_uebersicht(dashboard, hass, monkeypatch):
    zweite = _anlage(
        {**_kessel(), "id": "zweiter0123456789"}, name="Werkstatt", kennung="werkst0123456789"
    )
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [_anlage(_kessel()), zweite])
    views = dashboard.dashboard_konfiguration(hass)["views"]
    for seite in (v for v in views if v["path"].startswith("anlage-")):
        assert not [k for k in _karten(seite) if k.get("type") == "markdown"]
        assert "badges" not in seite


def _abschnitt_mit(seite: dict, titel: str) -> list[dict]:
    return next(s["cards"] for s in seite["sections"] if s["cards"][0].get("heading") == titel)


def test_uebersicht_je_anlage_schaubild_leitwert_navigation(uebersichtsseite):
    zweite = {**_kessel(), "id": "zweiter0123456789"}
    anlagen = [_anlage(_kessel()), _anlage(zweite, name="Werkstatt", kennung="werkst0123456789")]
    seite = uebersichtsseite.uebersicht(anlagen, als_karte=True, badges=[])
    koepfe = [s["cards"][0] for s in seite["sections"] if "tap_action" in s["cards"][0]]
    assert [k["heading"] for k in koepfe] == ["Kesselhaus", "Werkstatt"]
    assert koepfe[0]["tap_action"]["navigation_path"] == "/heatnexus/anlage-anlage01"
    erste = _abschnitt_mit(seite, "Kesselhaus")
    bild = [k for k in erste if str(k.get("type", "")).startswith("custom:")]
    assert bild and "zusatzwerte" not in bild[0]
    [leitwert] = [k for k in erste if k.get("type") == "custom:heatnexus-leitwert"]
    assert (leitwert["zustand"], leitwert["gross"]) == ("sensor.betriebsphase", "sensor.kessel_ist")


def test_zusammengesetzte_namen_bleiben_beim_uebersetzen_stehen():
    from custom_components.heatnexus.texte import LOVELACE_FELDER, Woerterbuch, uebersetze_baum

    karte = {"type": "tile", "name": "Heating circuit 1 · Flow temperature"}
    for sprache in ("en", "nl"):
        assert uebersetze_baum(karte, Woerterbuch(sprache), LOVELACE_FELDER) == karte


def test_meldung_steht_nur_bei_stoerung_oben(uebersichtsseite):
    seite = uebersichtsseite.uebersicht([_anlage(_kessel())], als_karte=False, badges=[])
    erste = seite["sections"][0]
    kopf, meldung = erste["cards"][0], erste["cards"][1]
    assert kopf["heading"] == "Meldungen"
    assert meldung["type"] == "markdown"
    bedingung = [{"condition": "state", "entity": "binary_sensor.stoerung", "state": "on"}]
    assert meldung["visibility"] == bedingung
    # Die Überschrift verschwindet mit der Meldung.
    assert kopf["visibility"] == bedingung
    assert erste["column_span"] == 3


def _kessel_mit_wartung() -> dict:
    teil = _kessel()
    teil["entitaeten"] = [
        *teil["entitaeten"],
        _e("sensor.vorrat", "Vorratsbehälter", schluessel="fuel_storage_status"),
        _e(
            "sensor.bis_reinigung",
            "Laufzeit bis Reinigung",
            schluessel="maintenance_cleaning_hours",
            wert=120.0,
        ),
        _e(
            "sensor.bis_asche",
            "Laufzeit bis Asche",
            schluessel="maintenance_ash_hours",
            hat_wert=False,
        ),
    ]
    return teil


def test_jede_badge_traegt_einen_namen(badges):
    liste = badges.uebersicht_anlagenbadges([_anlage(_kessel_mit_wartung())])
    assert [(b["entity"], b["name"]) for b in liste] == [
        ("sensor.betriebsphase", "Kesselhaus"),
        ("sensor.bis_reinigung", "Kesselhaus · Reinigung"),
        ("binary_sensor.stoerung", "Kesselhaus · PuroWIN"),
    ]
    assert all(b["show_name"] is True and b["type"] == "entity" for b in liste)


def test_wartung_erscheint_erst_unter_der_grenze(badges):
    liste = badges.uebersicht_anlagenbadges([_anlage(_kessel_mit_wartung())])
    [reinigung] = [b for b in liste if b["entity"] == "sensor.bis_reinigung"]
    assert reinigung["visibility"] == [
        {"condition": "numeric_state", "entity": "sensor.bis_reinigung", "below": 50}
    ]


def test_stoerungsbadge_nur_solange_eine_anliegt(badges):
    liste = badges.uebersicht_anlagenbadges([_anlage(_kessel())])
    [stoerung] = [b for b in liste if b["entity"] == "binary_sensor.stoerung"]
    assert stoerung["visibility"] == [
        {"condition": "state", "entity": "binary_sensor.stoerung", "state": "on"}
    ]


def test_ohne_vorratsbehaelter_keine_vorrat_badge(badges):
    liste = badges.uebersicht_anlagenbadges([_anlage(_kessel())])
    assert not [b for b in liste if b["entity"] == "sensor.vorrat"]


def test_bei_zwei_anlagen_steht_der_anlagenname_davor(badges):
    zweite = _anlage(
        {**_kessel(), "id": "zweiter0123456789"}, name="Werkstatt", kennung="werkst0123456789"
    )
    namen = [b["name"] for b in badges.uebersicht_anlagenbadges([_anlage(_kessel()), zweite])]
    assert "Kesselhaus · PuroWIN" in namen and "Werkstatt · PuroWIN" in namen
    assert "PuroWIN" not in namen


def _teil_mit_phase(name: str, fct_type: int, entity_id: str) -> dict:
    return {
        "name": name,
        "id": f"{name.lower()}0123456789",
        "fct_type": fct_type,
        "entitaeten": [_e(entity_id, "Betriebsphase", schluessel="operating_phase")],
    }


def test_zwei_kessel_bekommen_je_eine_badge_mit_teilnamen(badges):
    biowin = _teil_mit_phase("BioWIN", 9, "sensor.phase_biowin")
    biowin["entitaeten"].append(_e("sensor.ist_biowin", "Kessel", schluessel="boiler_temperature"))
    anlage = _anlage(_kessel(), biowin)
    phasen = [
        (b["entity"], b["name"])
        for b in badges.uebersicht_anlagenbadges([anlage])
        if b["entity"] in {"sensor.betriebsphase", "sensor.phase_biowin"}
    ]
    assert phasen == [
        ("sensor.betriebsphase", "Kesselhaus · PuroWIN"),
        ("sensor.phase_biowin", "Kesselhaus · BioWIN"),
    ]


def test_betriebsphase_ausserhalb_des_kessels_bleibt_ohne_badge(badges):
    anlage = _anlage(_teil_mit_phase("Erzeugerpumpe", 24, "sensor.phase_pumpe"), _kessel())
    liste = badges.uebersicht_anlagenbadges([anlage])
    assert "sensor.phase_pumpe" not in [b["entity"] for b in liste]
    assert ("sensor.betriebsphase", "Kesselhaus") in [(b["entity"], b["name"]) for b in liste]


async def test_kopfzeile_uebersetzt_die_namen_mehrerer_anlagen(badges, hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_SPRACHE

    MockConfigEntry(domain="heatnexus", data={}, options={CONF_SPRACHE: "en"}).add_to_hass(hass)
    zweite = _anlage(
        {**_kessel_mit_wartung(), "id": "zweiter0123456789"},
        name="Werkstatt",
        kennung="werkst0123456789",
    )
    namen = [b["name"] for b in badges.uebersichtszeile(hass, [_anlage(_kessel()), zweite])]
    assert "Werkstatt · Cleaning" in namen
    assert not [n for n in namen if n.endswith("· Reinigung")]


async def test_aussen_und_automatik_bleiben_bei_zwei_anlagen_ohne_anlagennamen(badges, hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_AUSSENTEMPERATUR

    eintrag = MockConfigEntry(
        domain="heatnexus", data={}, options={CONF_AUSSENTEMPERATUR: "sensor.wetter"}
    )
    eintrag.add_to_hass(hass)
    hass.states.async_set("sensor.wetter", "12")
    status = _automatikstatus(hass, eintrag)
    zweite = _anlage(
        {**_kessel(), "id": "zweiter0123456789"}, name="Werkstatt", kennung="werkst0123456789"
    )
    liste = badges.uebersichtszeile(hass, [_anlage(_kessel()), zweite])
    namen = {b["entity"]: b["name"] for b in liste}
    assert namen["sensor.wetter"] == "Außen"
    assert namen[status.entity_id] == "Automatik"


async def test_eine_anlage_hat_reiter_ohne_symbol(dashboard, hass, monkeypatch):
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [_anlage(_kessel())])
    hass.data["heatnexus_karte_js"] = True
    views = dashboard.dashboard_konfiguration(hass)["views"]
    assert [v["path"] for v in views][:2] == ["uebersicht", "anlage-anlage01"]
    assert all("icon" not in v for v in views)


async def test_zwei_anlagen_uebersicht_zuerst_ohne_bild_im_anlagenreiter(
    dashboard, hass, monkeypatch
):
    zweite = _anlage(
        {**_kessel(), "id": "zweiter0123456789"}, name="Werkstatt", kennung="werkst0123456789"
    )
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [_anlage(_kessel()), zweite])
    hass.data["heatnexus_karte_js"] = True
    views = dashboard.dashboard_konfiguration(hass)["views"]
    assert [v["path"] for v in views][:3] == ["uebersicht", "anlage-anlage01", "anlage-werkst01"]
    anlagenreiter = views[1]
    assert not [
        k
        for s in anlagenreiter["sections"]
        for k in s["cards"]
        if str(k.get("type", "")).startswith("custom:")
    ]


async def test_jedes_ziel_ist_eine_ansicht(dashboard, hass, monkeypatch):
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [_anlage(_kessel())])
    views = dashboard.dashboard_konfiguration(hass)["views"]
    pfade = {f"/heatnexus/{v['path']}" for v in views}
    ziele = {
        k["tap_action"]["navigation_path"]
        for v in views
        for s in v.get("sections", [])
        for k in s["cards"]
        if k.get("tap_action", {}).get("action") == "navigate"
    } | {v["back_path"] for v in views if v.get("subview")}
    assert ziele and ziele <= pfade


def test_wartung_je_anlage_gegliedert(wartungsseite):
    teil = {**_kessel()}
    teil["entitaeten"] = [
        *teil["entitaeten"],
        _e(
            "sensor.bis_reinigung",
            "Laufzeit bis Reinigung",
            schluessel="maintenance_cleaning_hours",
            wert=120.0,
        ),
    ]
    ansicht = wartungsseite.wartung([_anlage(teil)])
    assert "icon" not in ansicht
    assert ansicht["sections"][0]["cards"][0]["heading"] == "Kesselhaus · PuroWIN"


async def test_die_vorlage_enthaelt_die_unteransichten(dashboard, hass, monkeypatch):
    """Wer das Dashboard kopiert, bekommt auch die Details je Anlagenteil."""
    import yaml

    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [_anlage(_kessel())])
    views = yaml.safe_load(dashboard.dashboard_als_yaml(hass))["views"]
    assert [v["path"] for v in views if v.get("subview")] == ["teil-kessel01"]


def _puffer_anlage() -> dict:
    """Ein Puffer mit drei Fühlern, englisch benannt: Getroffen wird am Schlüssel."""

    def fuehler(entity_id: str, name: str, schluessel: str) -> dict:
        return {
            "entity_id": entity_id,
            "name": name,
            "bereich": "sensor",
            "hat_wert": True,
            "kategorie": None,
            "state_class": None,
            "abgeleitet": False,
            "schluessel": schluessel,
            "wert": 50.0,
        }

    anlage = _anlage_mit_teilen()
    anlage["teile"][0].update(name="Puffer", fct_type=21)
    anlage["teile"][0]["entitaeten"] = [
        fuehler("sensor.oben", "Accumulator top", "buffer_top"),
        fuehler("sensor.mitte", "Accumulator centre", "buffer_middle"),
        fuehler("sensor.unten", "Accumulator bottom", "buffer_bottom"),
    ]
    return anlage


def _verlaufslinien(knoten) -> list[str]:
    if isinstance(knoten, list):
        return [e for k in knoten for e in _verlaufslinien(k)]
    if not isinstance(knoten, dict):
        return []
    if knoten.get("type") == "history-graph":
        return [e["entity"] for e in knoten["entities"]]
    return [e for k in knoten.values() for e in _verlaufslinien(k)]


def test_der_verlauf_des_puffers_zeigt_alle_drei_fuehler(wartungsseite):
    linien = _verlaufslinien(wartungsseite.auswertung([_puffer_anlage()]))
    assert linien == ["sensor.oben", "sensor.mitte", "sensor.unten"]


def _anlagen_in_zwei_sprachen(hass, monkeypatch, dashboard, *anlagen: dict) -> None:
    """Gemeinsam Deutsch; der Eintrag „nl“ spricht Niederländisch, jeder andere Deutsch."""
    from custom_components.heatnexus import texte

    hass.config.language = "de"
    monkeypatch.setattr(
        texte,
        "woerterbuch_des_eintrags",
        lambda _hass, eintrag: texte.Woerterbuch("nl" if eintrag == "nl" else "de"),
    )
    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: list(anlagen))


def _werkstatt_auf_niederlaendisch() -> dict:
    teile, _namen = auf_englisch([{**_kessel(), "id": "zweiter0123456789"}])
    return {**_anlage(*teile, name="Werkstatt", kennung="werkst0123456789"), "eintrag": "nl"}


# „die“ ist auch niederländisch und zählt dort nicht als deutsches Merkmal.
DEUTSCH_NEBEN_NL = re.compile(DEUTSCH.pattern.replace("|die|", "|"))


def _deutsche_reste(ansichten: list[dict]) -> list[str]:
    texte = _sichtbare_texte(ansichten)
    return sorted({t for t in texte if DEUTSCH_NEBEN_NL.search(t.replace("Werkstatt", ""))})


async def test_ansichten_einer_anlage_stehen_in_ihrer_sprache(dashboard, karten, hass, monkeypatch):
    """Übersicht, Wartung und Statistik bleiben gemeinsam; Seite und Teile der Anlage wechseln."""
    werkstatt = _werkstatt_auf_niederlaendisch()
    kesselhaus = {**_anlage(_kessel()), "eintrag": "de"}
    _anlagen_in_zwei_sprachen(hass, monkeypatch, dashboard, kesselhaus, werkstatt)

    views = dashboard.dashboard_konfiguration(hass)["views"]
    pfad = karten.pfad_anlage(werkstatt)
    eigene = [v for v in views if pfad in (v["path"], v.get("back_path", "").split("/")[-1])]
    gemeinsame = [v for v in views if v not in eigene]

    assert len(eigene) == 2
    assert not _deutsche_reste(eigene), _deutsche_reste(eigene)
    assert "Bediening" in _sichtbare_texte(eigene)
    assert {"Übersicht", "Wartung", "Kesselhaus"} <= {v["title"] for v in gemeinsame}
    assert "Bedienung" in _sichtbare_texte(gemeinsame)


async def test_eine_anlage_in_eigener_sprache_traegt_die_badges_in_der_uebersicht(
    dashboard, hass, monkeypatch
):
    from custom_components.heatnexus.texte import Woerterbuch

    _anlagen_in_zwei_sprachen(hass, monkeypatch, dashboard, _werkstatt_auf_niederlaendisch())

    [uebersicht, seite, *_] = dashboard.dashboard_konfiguration(hass)["views"]

    assert uebersicht["title"] == Woerterbuch("nl")("Übersicht")
    assert uebersicht["badges"] and "badges" not in seite


async def test_leere_ansicht_unterscheidet_laden_von_fehlender_einrichtung(
    dashboard, hass, monkeypatch
):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    monkeypatch.setattr(dashboard, "anlagen_lesen", lambda _hass: [])

    def inhalt() -> str:
        return dashboard.dashboard_konfiguration(hass)["views"][0]["cards"][0]["content"]

    assert "Keine Anlage gefunden" in inhalt()
    MockConfigEntry(domain="heatnexus", data={}).add_to_hass(hass)
    assert "System is loading" in inhalt()


def test_gleichnamige_kreise_stehen_in_der_reihenfolge_ihrer_kennung(anlagen):
    gruppe = {
        "teile": [
            {"rang": 1, "name": "Heizkreis", "kennung": "SN1-16-0-10"},
            {"rang": 1, "name": "Heizkreis", "kennung": "SN1-16-0-2"},
        ],
        "kesselwert": None,
    }
    anlagen._gruppe_abschliessen(gruppe)
    assert [t["kennung"] for t in gruppe["teile"]] == ["SN1-16-0-2", "SN1-16-0-10"]


def test_kesselzustand_erscheint_als_badge_nur_im_sonderbetrieb(badges):
    """Sonderbetrieb, Serviceausbrand und Ausfall je eine Badge mit Bedingung."""
    kessel = {
        **_kessel(),
        "entitaeten": [
            _e(
                "sensor.art",
                "Betriebsart",
                adresse="2/59",
                optionen={
                    0: "Ausgeschaltet",
                    1: "Abschaltvorgang",
                    5: "Kessel-Temperatur",
                    9: "Kaminkehrerfunktion",
                },
            ),
            _e(
                "sensor.wahl",
                "Betriebswahl Kessel",
                adresse="9/75",
                optionen={1: "EIN", 6: "Serviceausbrand"},
            ),
        ],
    }
    liste = badges.uebersicht_anlagenbadges([_anlage(kessel)])
    je_entitaet = {b["entity"]: b for b in liste if b["entity"] in ("sensor.art", "sensor.wahl")}
    art_bedingungen = [b for b in liste if b["entity"] == "sensor.art"]
    ausfall = next(b for b in art_bedingungen if b["visibility"][0].get("state") == "unavailable")
    sonder = next(b for b in art_bedingungen if b is not ausfall)
    assert set(sonder["visibility"][0]["state"]) == {
        "Ausgeschaltet",
        "Abschaltvorgang",
        "Kaminkehrerfunktion",
    }
    assert sonder["visibility"][1] == {
        "condition": "state",
        "entity": "sensor.wahl",
        "state_not": ["Serviceausbrand"],
    }
    assert je_entitaet["sensor.wahl"]["visibility"] == [
        {"condition": "state", "entity": "sensor.wahl", "state": ["Serviceausbrand"]}
    ]


def test_anlage_ohne_kessel_bekommt_nur_die_ausfall_badge(badges):
    kreis = {
        **_kessel(),
        "entitaeten": [_e("sensor.hk", "Betriebsart", adresse="2/9", optionen={3: "WW-Ladung"})],
    }
    eigene = [
        b for b in badges.uebersicht_anlagenbadges([_anlage(kreis)]) if b["entity"] == "sensor.hk"
    ]
    assert [b["visibility"] for b in eigene] == [
        [{"condition": "state", "entity": "sensor.hk", "state": "unavailable"}]
    ]


def test_die_ausfall_badge_zeigt_den_anlagenzustand(badges):
    """Er bleibt verfügbar; ein Klick zeigt den Verlauf der Ausfälle."""
    kreis = {
        **_kessel(),
        "entitaeten": [_e("sensor.hk", "Betriebsart", adresse="2/9", optionen={3: "WW-Ladung"})],
    }
    anlage = _anlage(kreis)
    anlage["steuerung_entitaeten"] = [
        {"entity_id": "sensor.anlagenzustand", "uebersetzung": "anlagenzustand"}
    ]
    eigene = [
        b
        for b in badges.uebersicht_anlagenbadges([anlage])
        if b["entity"] == "sensor.anlagenzustand"
    ]
    assert [b["visibility"] for b in eigene] == [
        [
            {
                "condition": "state",
                "entity": "sensor.anlagenzustand",
                "state": ["nicht_erreichbar", "unavailable"],
            }
        ]
    ]


def test_auch_eine_anlage_ohne_betriebsart_meldet_den_ausfall(badges):
    """Ohne Kessel und Betriebsart bleibt der Anlagenzustand als Bezug."""
    anlage = _anlage({**_kessel(), "entitaeten": []})
    anlage["steuerung_entitaeten"] = [
        {"entity_id": "sensor.anlagenzustand", "uebersetzung": "anlagenzustand"}
    ]
    eigene = [
        b
        for b in badges.uebersicht_anlagenbadges([anlage])
        if b["entity"] == "sensor.anlagenzustand"
    ]
    assert len(eigene) == 1


@pytest.mark.parametrize(
    ("sprache", "erwartet"),
    [("en", "Connection to controller"), ("nl", "Verbinding met regelaar")],
)
def test_die_ausfall_badge_nennt_die_verbindung_zur_steuerung(badges, sprache, erwartet):
    from custom_components.heatnexus.texte import Woerterbuch

    kreis = {
        **_kessel(),
        "entitaeten": [_e("sensor.hk", "Betriebsart", adresse="2/9", optionen={3: "WW-Ladung"})],
    }
    liste = badges.uebersicht_anlagenbadges([_anlage(kreis)], uebersetze=Woerterbuch(sprache))
    namen = [b["name"] for b in liste if b["entity"] == "sensor.hk"]
    assert [n.split(" · ")[-1] for n in namen] == [erwartet]


def test_das_kuehlprogramm_ist_ein_zeitprogramm(muster):
    assert any(m.search("kühlprogramm") for m in muster.ZEITPROGRAMM)
    # Das Estrichprogramm heißt schlicht „Programm“ und hat keine Schaltzeiten.
    assert not any(m.search("programm") for m in muster.ZEITPROGRAMM)


def test_der_verlauf_nimmt_messwerte_und_die_hauptwerte_zuerst(wartungsseite):
    """Programme sind Text; Sollwerte mit ähnlichem Namen kommen nach den Fühlern."""
    anlage = _puffer_anlage()
    teil = anlage["teile"][0]
    vorne = [
        {**teil["entitaeten"][0], "entity_id": f"sensor.p{i}", "name": f"Puffer oben Soll {i}"}
        | {"schluessel": None, "wert": 60.0}
        for i in range(6)
    ]
    text = {**vorne[0], "entity_id": "sensor.programm", "name": "Programm 1 Vorlauftemperatur"}
    teil["entitaeten"] = [text | {"wert": None}, *vorne, *teil["entitaeten"]]
    linien = _verlaufslinien(wartungsseite.auswertung([anlage]))
    assert linien[:3] == ["sensor.oben", "sensor.mitte", "sensor.unten"]
    assert "sensor.programm" not in linien


def test_einstellwerte_sind_keine_restlaufzeit(wartungsseite):
    kessel = _kessel_mit_wartung()
    kessel["entitaeten"].append(
        _e("number.takt", "Primärzündung Laufzeit bis Takt", kategorie="config", wert=4.0)
    )
    seite = wartungsseite.wartung([_anlage(kessel)])
    zeiger = [k["entity"] for s in seite["sections"] for k in s["cards"] if k["type"] == "gauge"]
    assert zeiger == ["sensor.bis_reinigung"]


def test_zwei_kessel_bekommen_je_eine_wartungsbadge(badges):
    zweiter = _kessel_mit_wartung() | {"name": "BioWIN", "id": "zweiter0123456789"}
    zweiter["entitaeten"] = [
        e | {"entity_id": e["entity_id"] + "_2"} for e in zweiter["entitaeten"]
    ]
    liste = badges.uebersicht_anlagenbadges([_anlage(_kessel_mit_wartung(), zweiter)])
    namen = {b["entity"]: b["name"] for b in liste}
    assert namen["sensor.bis_reinigung"] == "Kesselhaus · PuroWIN · Reinigung"
    assert namen["sensor.bis_reinigung_2"] == "Kesselhaus · BioWIN · Reinigung"
