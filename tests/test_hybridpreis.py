"""Der Tagespreis im Hybridmanager: ein Schreibvorgang am Tag, mit Sicherung und nur im Eco-Betrieb."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

HYBRID, PUMPE = "/1/60/2", "/1/60/1"
TARIF = f"{HYBRID}/54/9/0"
PROGRAMM = [{"weekdays": ["Mo", "So"], "switchPoints": [{"time": "00:00", "value": 1}]}]
TAG, MORGEN = "2026-01-05", "2026-01-06"


class Steuerung:
    """Merkt sich jeden Schreibvorgang; `taub` nimmt ihn an, ohne den Wert zu ändern."""

    def __init__(self, tarif="0.35") -> None:
        """Leer beginnen."""
        self.werte = {TARIF: tarif}
        self.geschrieben = []
        self.taub = self.bricht_ab = self.stumm = False
        self.gelesen = 0
        self.programm, self.betriebsart = PROGRAMM, "7"

    async def nachlesen(self, oid):
        self.gelesen += 1
        if self.stumm:
            return None
        return self.betriebsart if oid.endswith("/50/7/0") else self.werte.get(oid)

    async def refresh_object(self, oid):
        return self.programm

    async def update(self, oid, wert):
        from custom_components.heatnexus.exceptions import WindhagerError

        self.geschrieben.append((oid, wert))
        if self.bricht_ab:
            raise WindhagerError("weg")
        if not self.taub:
            self.werte[oid] = wert

    def _geraetekennung(self, prefix):
        return f"SN1-{prefix[-1]}"


class Ablage:
    """Der Speicher; `beim_sichern` hält fest, was vor dem ersten Schreiben darin steht."""

    def __init__(self, client) -> None:
        """Leer beginnen."""
        self.daten, self.client, self.beim_sichern = None, client, []
        self.voll = False

    async def alle(self):
        return {self.daten["kennung"]: self.daten} if self.daten else {}

    async def eigener(self, _client, _host, _prefix):
        return self.daten or {}

    async def sichern(self, daten):
        if self.voll:
            return False
        self.daten = dict(daten)
        self.beim_sichern.append((dict(daten), len(self.client.geschrieben)))
        return True

    async def loeschen(self, _kennung):
        self.daten = None


def _lauf(betriebsart="7", programm=None, erlaubt=(1, 2, 3, 4, 7)):
    from custom_components.heatnexus import hybridpreis

    client = Steuerung()
    client.betriebsart = betriebsart
    client.programm = PROGRAMM if programm is None else programm
    beschreibungen = [
        {"oid": f"{HYBRID}/50/5/0", "prefix": HYBRID, "fct_type": 26, "allowed": list(erlaubt)},
        *({"oid": f"{HYBRID}/54/{n}/0", "prefix": HYBRID, "fct_type": 26} for n in (0, 7)),
        {"oid": f"{PUMPE}/52/60/0", "prefix": PUMPE, "fct_type": 7},
    ]
    coordinator = SimpleNamespace(
        client=client,
        last_update_success=True,
        data={
            "devices": beschreibungen,
            "oids": {},
            "objects": {},
        },
    )
    return hybridpreis.Lauf("192.0.2.10", coordinator, Ablage(client)), client


@pytest.fixture(autouse=True)
def ohne_pause(monkeypatch):
    from custom_components.heatnexus import hybridpreis

    monkeypatch.setattr(hybridpreis, "RUECKLESEN_PAUSE_S", 0)


async def test_ohne_gesicherten_tarif_geht_kein_preis_hinaus():
    """Nach einem Neustart kennte sonst niemand den alten Tarif; der nächste Takt versucht es neu."""
    from custom_components.heatnexus.hybridpreis import GRUND_FEHLER, uebergeben

    lauf, client = _lauf()
    lauf.ablage.voll = True
    assert await uebergeben(lauf, 0.31, TAG) == GRUND_FEHLER
    assert client.geschrieben == []

    lauf.ablage.voll = False
    assert await uebergeben(lauf, 0.31, TAG) is None
    assert client.geschrieben == [(TARIF, "0.31")]
    assert lauf.ablage.daten["vorher"] == 0.35

    # Am nächsten Tag gilt weiter der gesicherte Merker mit dem ersten Tarif.
    lauf.ablage.voll = True
    assert await uebergeben(lauf, 0.28, MORGEN) == GRUND_FEHLER
    assert client.geschrieben == [(TARIF, "0.31")]
    assert (lauf.merker, lauf.ruhe > 0) == (lauf.ablage.daten, True)


async def test_ein_schreibvorgang_am_tag_und_der_alte_tarif_kommt_zurueck():
    from custom_components.heatnexus.hybridpreis import uebergeben, zuruecksetzen

    lauf, client = _lauf()
    assert await uebergeben(lauf, 0.31, TAG) is None
    assert await uebergeben(lauf, 0.28, TAG) is None
    assert client.geschrieben == [(TARIF, "0.31")]
    # Der alte Tarif ist gespeichert, bevor der neue hinausgeht.
    gesichert, geschrieben = lauf.ablage.beim_sichern[0]
    assert (gesichert["vorher"], geschrieben) == (0.35, 0)

    assert await uebergeben(lauf, 0.28, MORGEN) is None
    assert lauf.merker["vorher"] == 0.35
    assert await zuruecksetzen(lauf, MORGEN)
    assert client.werte[TARIF] == "0.35" and lauf.ablage.daten is None


async def test_ein_gleicher_preis_schreibt_nicht():
    from custom_components.heatnexus.hybridpreis import uebergeben, zuruecksetzen

    lauf, client = _lauf()
    assert await uebergeben(lauf, 0.35, TAG) is None
    assert await zuruecksetzen(lauf, MORGEN)
    assert client.geschrieben == []


async def test_ein_an_der_steuerung_geaenderter_tarif_wird_die_neue_sicherung():
    from custom_components.heatnexus.hybridpreis import uebergeben, zuruecksetzen

    lauf, client = _lauf()
    await uebergeben(lauf, 0.31, TAG)
    client.werte[TARIF] = "0.40"
    # Beim Ausschalten bleibt der Wert des Nutzers stehen.
    kopie = dict(lauf.merker)
    assert await zuruecksetzen(lauf, MORGEN)
    assert client.werte[TARIF] == "0.40"
    lauf.merker = kopie
    await uebergeben(lauf, 0.29, MORGEN)
    assert lauf.merker["vorher"] == 0.40


@pytest.mark.parametrize(
    ("aufbau", "preis", "grund"),
    [
        ({"betriebsart": "2"}, 0.31, "betriebsart"),
        ({"programm": []}, 0.31, "zeitprogramm"),
        (
            {
                "programm": [
                    {
                        "weekdays": ["Mo"],
                        "switchPoints": [
                            {"time": "00:00", "value": 0},
                            {"time": "06:00", "value": 1},
                        ],
                    }
                ]
            },
            0.31,
            "zeitprogramm",
        ),
        ({}, None, "preis"),
        ({"erlaubt": (1, 2, 3, 4)}, 0.31, "nicht_lesbar"),
    ],
)
async def test_ohne_eco_betrieb_oder_mit_mehreren_tarifen_schreibt_nichts(aufbau, preis, grund):
    from custom_components.heatnexus.hybridpreis import uebergeben

    lauf, client = _lauf(**aufbau)
    assert await uebergeben(lauf, preis, TAG) == grund
    assert client.geschrieben == [] and lauf.ablage.daten is None


async def test_ein_nicht_uebernommener_preis_wird_am_selben_tag_nicht_wiederholt():
    from custom_components.heatnexus.hybridpreis import uebergeben

    lauf, client = _lauf()
    client.taub = True
    assert await uebergeben(lauf, 0.31, TAG) == "fehler"
    assert await uebergeben(lauf, 0.31, TAG) == "fehler"
    assert len(client.geschrieben) == 1
    client.taub = False
    assert await uebergeben(lauf, 0.31, MORGEN) is None
    assert lauf.merker["vorher"] == 0.35


async def test_wechselt_der_tarif_im_programm_kommt_der_erste_am_naechsten_tag_zurueck():
    from custom_components.heatnexus.hybridpreis import uebergeben

    lauf, client = _lauf()
    await uebergeben(lauf, 0.31, TAG)
    client.werte[f"{HYBRID}/54/8/0"] = "0.20"
    client.programm = [{"weekdays": ["Mo"], "switchPoints": [{"time": "00:00", "value": 0}]}]
    assert await uebergeben(lauf, 0.31, TAG) is None
    assert len(client.geschrieben) == 1
    assert await uebergeben(lauf, 0.31, MORGEN) is None
    assert client.werte == {TARIF: "0.35", f"{HYBRID}/54/8/0": "0.31"}
    # Nutzt das Programm danach mehrere Tarife, gilt wieder überall der alte Wert.
    client.programm = [{"switchPoints": [{"value": 0}, {"value": 1}]}]
    assert await uebergeben(lauf, 0.31, "2026-01-07") == "zeitprogramm"
    assert client.werte == {TARIF: "0.35", f"{HYBRID}/54/8/0": "0.20"}


@pytest.mark.parametrize("fehler", ["taub", "bricht_ab"])
async def test_ein_gescheiterter_zweiter_tag_verliert_den_alten_tarif_nicht(fehler):
    from custom_components.heatnexus.exceptions import WindhagerError
    from custom_components.heatnexus.hybridpreis import uebergeben, zuruecksetzen

    lauf, client = _lauf()
    await uebergeben(lauf, 0.31, TAG)
    setattr(client, fehler, True)
    try:
        assert await uebergeben(lauf, 0.28, MORGEN) == "fehler"
    except WindhagerError:
        assert fehler == "bricht_ab"
    setattr(client, fehler, False)
    kopie = dict(lauf.ablage.daten)
    assert await zuruecksetzen(lauf, MORGEN)
    assert client.werte[TARIF] == "0.35"
    # Bleibt die Funktion an, gilt auch am dritten Tag noch die erste Sicherung.
    client.werte[TARIF], lauf.merker = "0.31", kopie
    assert await uebergeben(lauf, 0.29, "2026-01-07") is None
    assert lauf.merker["vorher"] == 0.35


async def test_ein_spaet_uebernommener_preis_gilt_ohne_zweites_schreiben():
    from custom_components.heatnexus.hybridpreis import uebergeben

    lauf, client = _lauf()
    client.taub = True
    assert await uebergeben(lauf, 0.31, TAG) == "fehler"
    client.werte[TARIF] = "0.31"
    assert await uebergeben(lauf, 0.31, TAG) is None
    assert len(client.geschrieben) == 1


@pytest.mark.parametrize("fehler", ["taub", "stumm"])
async def test_das_zurueckstellen_endet_nach_drei_versuchen_am_tag(fehler):
    from custom_components.heatnexus.hybridpreis import uebergeben, zuruecksetzen

    lauf, client = _lauf()
    await uebergeben(lauf, 0.31, TAG)
    setattr(client, fehler, True)
    for _ in range(3):
        assert not await zuruecksetzen(lauf, MORGEN)
    anfragen = client.gelesen
    assert not await zuruecksetzen(lauf, MORGEN)
    assert client.gelesen == anfragen
    assert len(client.geschrieben) == (4 if fehler == "taub" else 1)
    setattr(client, fehler, False)
    assert await zuruecksetzen(lauf, "2026-01-07")
    assert client.werte[TARIF] == "0.35"


async def test_ein_unbestaetigter_preis_wird_erst_im_zweiten_takt_vergessen():
    from custom_components.heatnexus.hybridpreis import uebergeben, zuruecksetzen

    lauf, client = _lauf()
    client.taub = True
    assert await uebergeben(lauf, 0.31, TAG) == "fehler"
    client.taub = False
    assert not await zuruecksetzen(lauf, TAG)
    client.werte[TARIF] = "0.31"
    assert await zuruecksetzen(lauf, TAG)
    assert client.werte[TARIF] == "0.35"


async def test_eine_wieder_angelegte_steuerung_behaelt_ihren_alten_tarif(hass):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import hybridpreis

    lauf, client = _lauf()
    eintrag = _eintrag({}, lauf.coordinator)
    datei = hybridpreis.Ablage(hass, eintrag)
    # Die Steuerung lief früher unter anderer Adresse und mit anderer Knotennummer.
    await datei.sichern(_merker(host="192.0.2.99", adresse="/1/77/2/54/9/0"))
    client._geraetekennung = lambda p: {HYBRID: "SN1-2"}.get(p, "anders")
    lauf.ablage, client.werte[TARIF], client.taub = datei, "0.31", True
    eintrag.runtime_data["hybridpreis"] = {"192.0.2.10": lauf}
    await hybridpreis.steuerung_entfernen(hass, eintrag, "192.0.2.10")
    assert len(ir.async_get(hass).issues) == 1
    client.taub, eintrag.runtime_data["hybridpreis"] = False, {}
    await hybridpreis.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.werte[TARIF] == "0.35"
    assert not ir.async_get(hass).issues
    assert await hybridpreis.Ablage(hass, eintrag).alle() == {}
    await eintrag._async_process_on_unload(hass)


async def test_eine_getauschte_steuerung_meldet_die_alte_sicherung(hass):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import hybridpreis

    lauf, client = _lauf()
    eintrag = _eintrag({}, lauf.coordinator)
    await hybridpreis.Ablage(hass, eintrag).sichern(_merker("SN9-2"))
    await hybridpreis.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(ir.async_get(hass).issues) == 1 and client.geschrieben == []
    await eintrag._async_process_on_unload(hass)


async def test_beim_entfernen_kommt_der_alte_tarif_zurueck_oder_ein_hinweis(hass):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus import hybridpreis
    from custom_components.heatnexus.const import DOMAIN

    host, eintrag, hinweise = "192.0.2.10", _eintrag(), ir.async_get(hass).issues
    for taub, tarif, anzahl in ((False, "0.35", 0), (True, "0.31", 1)):
        lauf, client = _lauf()
        await hybridpreis.uebergeben(lauf, 0.31, TAG)
        client.taub = taub
        eintrag.runtime_data = {"hybridpreis": {host: lauf}}
        await hybridpreis.steuerung_entfernen(hass, eintrag, host)
        assert client.werte[TARIF] == tarif and bool(lauf.ablage.daten) is taub
        assert len(hinweise) == anzahl
    [hinweis] = hinweise.values()
    angaben = {"anlage": "Haus", "tarif": "2", "preis": "0.35"}
    assert hinweis.translation_placeholders == angaben
    # Nicht geladen oder ganz gelöscht: Dann bleibt nur der Hinweis.
    eintrag.runtime_data = None
    for entfernen in (
        lambda: hybridpreis.steuerung_entfernen(hass, eintrag, host),
        lambda: hybridpreis.entfernen(hass, eintrag),
    ):
        ir.async_delete_issue(hass, DOMAIN, hinweis.issue_id)
        await hybridpreis.Ablage(hass, eintrag).sichern(_merker())
        await entfernen()
        assert len(hinweise) == 1
    assert await hybridpreis.Ablage(hass, eintrag).alle() == {}


async def test_der_takt_uebergibt_nur_eingeschaltet_und_raeumt_nach_dem_ausschalten_auf(hass):
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import hybridpreis
    from custom_components.heatnexus.const import DOMAIN

    lauf, client = _lauf()
    host = "192.0.2.10"

    async def laden(optionen):
        eintrag = MockConfigEntry(
            domain=DOMAIN,
            entry_id="eintrag",
            state=ConfigEntryState.LOADED,
            data={"systems": [{"host": host}]},
            options=optionen,
        )
        eintrag.runtime_data = {"coordinators": {host: lauf.coordinator}}
        await hybridpreis.eintrag_starten(hass, eintrag)
        await hass.async_block_till_done(wait_background_tasks=True)
        stand = hybridpreis.stand(eintrag, host)
        await eintrag._async_process_on_unload(hass)
        return stand

    an = {"strompreis_fest": 31.4, host: {"hybridpreis": True}}
    assert await laden({"strompreis_fest": 31.4, host: {}}) is None
    assert client.geschrieben == []
    assert await laden(an) == {"preis": 31.0, "grund": None}
    # Ein Neuladen am selben Tag schreibt nicht noch einmal.
    assert await laden(an) == {"preis": 31.0, "grund": None}
    assert client.geschrieben == [(TARIF, "0.31")]
    assert await laden({"strompreis_fest": 31.4, host: {}}) is None
    assert client.werte[TARIF] == "0.35"


@pytest.mark.parametrize("weg", ["geloescht", "deaktiviert"])
async def test_nach_gescheitertem_entladen_schreibt_der_takt_nicht_mehr(
    hass, monkeypatch, freezer, weg
):
    from datetime import timedelta
    from unittest.mock import AsyncMock

    from homeassistant.config_entries import ConfigEntryDisabler
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_fire_time_changed,
    )

    import custom_components.heatnexus as modul
    from custom_components.heatnexus import hybridpreis
    from custom_components.heatnexus.const import DOMAIN

    lauf, client = _lauf()
    host = "192.0.2.10"
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        data={"systems": [{"host": host}]},
        options={"strompreis_fest": 31.4, host: {"hybridpreis": True}},
    )
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {host: lauf.coordinator}}
    for name in ("_ablaeufe_stoppen", "_anlage_schliessen"):
        monkeypatch.setattr(modul, name, AsyncMock())
    monkeypatch.setattr(hybridpreis, "entfernen", AsyncMock())
    monkeypatch.setattr(
        hass.config_entries, "async_unload_platforms", AsyncMock(return_value=False)
    )
    await hybridpreis.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.geschrieben == [(TARIF, "0.31")]

    if weg == "deaktiviert":
        object.__setattr__(eintrag, "disabled_by", ConfigEntryDisabler.USER)
        assert await modul.async_unload_entry(hass, eintrag) is False
    else:
        await modul.async_remove_entry(hass, eintrag)
    # Am nächsten Tag stünde mit neuem Preis der nächste Schreibvorgang an.
    hass.config_entries.async_update_entry(
        eintrag, options={**eintrag.options, "strompreis_fest": 28}
    )
    freezer.tick(timedelta(days=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    await eintrag._async_process_on_unload(hass)

    assert client.geschrieben == [(TARIF, "0.31")]


def _merker(kennung="SN1-2", **mehr):
    werte = {"vorher": 0.35, "neu": 0.31, "zuletzt": 0.31, "tag": TAG, "grund": None}
    return {"kennung": kennung, "host": "192.0.2.10", "adresse": TARIF, **werte, **mehr}


def _eintrag(options=None, coordinator=None):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN

    systeme = [{"host": "192.0.2.10", "label": "Haus"}]
    eintrag = MockConfigEntry(
        domain=DOMAIN, entry_id="eintrag", data={CONF_SYSTEMS: systeme}, options=options or {}
    )
    eintrag.runtime_data = {
        "coordinators": {"192.0.2.10": coordinator} if coordinator is not None else {}
    }
    return eintrag


async def test_zwei_steuerungen_teilen_die_ablage_ohne_sich_zu_ueberschreiben(hass):
    from custom_components.heatnexus.hybridpreis import Ablage as Datei

    datei = Datei(hass, _eintrag())
    await datei.sichern(_merker())
    await datei.sichern(_merker("SN2-2", vorher=0.28))
    assert (await datei.eigener(Steuerung(), "192.0.2.10", None))["vorher"] == 0.35
    await datei.loeschen("SN1-2")
    assert await datei.eigener(Steuerung(), "192.0.2.10", None) == {}
    assert list(await datei.alle()) == ["SN2-2"]
    await datei.loeschen("SN2-2")
    assert await datei.alle() == {}


async def test_ein_anfangs_leeres_geraet_bekommt_den_preis_nach_dem_einlesen(hass):
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.heatnexus import hybridpreis

    lauf, client = _lauf()
    geraete = lauf.coordinator.data["devices"]
    lauf.coordinator.data["devices"] = []
    eintrag = _eintrag(
        {"strompreis_fest": 31.4, "192.0.2.10": {"hybridpreis": True}}, lauf.coordinator
    )
    await hybridpreis.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.geschrieben == []
    lauf.coordinator.data["devices"] = geraete
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=11))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.geschrieben == [(TARIF, "0.31")]
    # Beim Entfernen endet der Takt; der alte Tarif bleibt danach stehen.
    await hybridpreis.steuerung_entfernen(hass, eintrag, "192.0.2.10")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=22))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.werte[TARIF] == "0.35" and len(client.geschrieben) == 2
    await eintrag._async_process_on_unload(hass)


async def test_ausgeschaltet_kommt_der_alte_tarif_auch_ohne_erkannten_hybridmanager_zurueck(hass):
    from custom_components.heatnexus import hybridpreis

    lauf, client = _lauf()
    client.werte[TARIF], lauf.coordinator.data["devices"] = "0.31", []
    eintrag = _eintrag({}, lauf.coordinator)
    await hybridpreis.Ablage(hass, eintrag).sichern(_merker())
    await hybridpreis.eintrag_starten(hass, eintrag)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert client.werte[TARIF] == "0.35"
    await eintrag._async_process_on_unload(hass)


async def test_der_bestand_spart_die_anfragen_ausserhalb_des_eco_betriebs():
    from custom_components.heatnexus.hybridpreis import uebergeben

    lauf, client = _lauf()
    lauf.coordinator.data["oids"][f"{HYBRID}/50/7/0"] = "2"
    client.nachlesen = client.refresh_object = None
    assert await uebergeben(lauf, 0.31, TAG) == "betriebsart"
    assert await uebergeben(lauf, None, TAG) == "preis"


def test_ab_werk_ist_die_uebergabe_aus():
    from custom_components.heatnexus.formulare import normalize_options

    assert "hybridpreis" not in normalize_options({})
    assert normalize_options({"hybridpreis": True})["hybridpreis"] is True


async def test_nur_ein_hybridmanager_mit_eco_betrieb_zeigt_den_schalter(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.optionsformular import system_schema

    host = "192.0.2.10"
    eintrag = MockConfigEntry(domain=DOMAIN, data={CONF_SYSTEMS: [{"host": host, "label": "Haus"}]})
    for erlaubt, sichtbar in (((1, 2, 7), True), ((1, 2), False)):
        lauf, client = _lauf(erlaubt=erlaubt)
        client.devices = lauf.coordinator.data["devices"]
        eintrag.runtime_data = {"coordinators": {host: lauf.coordinator}}
        felder = {str(f) for f in system_schema(eintrag, host, {}, {}).schema}
        assert ("hybridpreis" in felder) is sichtbar
