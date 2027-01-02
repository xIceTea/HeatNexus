"""Einzelne Werte speichern: Haken je Adresse, die Liste danach und was der Eintrag dabei neu lädt."""

from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
from types import SimpleNamespace

import pytest

from . import test_aufnehmen_einrichtung as _einrichtung
from . import test_einzelwerte as _liste
from .anlagenkatalog import HOST, erkennen
from .conftest import requires_ha
from .test_aufnehmen_einrichtung import _menues
from .test_ebene_auf_zeit import AUSWAHL, BETREIBER, HYSTERESE, KESSEL, WERK
from .test_einzelwerte import PLUS, _abschalten, _entitaet

pytestmark = requires_ha()
geladen = _liste.aufbau
eingerichtet = _einrichtung.eingerichtet
ALLTAG = ["info", "operate", "service"]
ALLES = [*ALLTAG, "oem"]
# So lange wartet Home Assistant nach dem Einschalten einer Entität, bevor es den Eintrag neu lädt.
NEULADEN_S = 31
ZWEITE = "192.0.2.99"


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


@pytest.fixture
def aufbau(geladen):
    """Die geladene Steuerung aus `test_einzelwerte.py` mit dem, was die Felder der Seite sonst noch lesen."""

    async def _bauen(*args, **kwargs):
        anlage = await geladen(*args, **kwargs)
        koordinator = anlage.eintrag.runtime_data["coordinators"][HOST]
        koordinator.takt, koordinator.host, koordinator.protokoll = 60, HOST, None
        koordinator.data = {"devices": anlage.client.devices}
        return anlage

    return _bauen


@pytest.fixture
def speichern(hass, hass_ws_client):
    """Über den Befehl der Seite speichern und abwarten, was daraus folgt."""
    from custom_components.heatnexus.einlesen import MELDUNG_VERZOEGERUNG
    from custom_components.heatnexus.einstellungen_befehle import async_register_einstellungen

    async def _speichern(eintrag, werte: object, adresse: str = HOST, felder=None, **daten) -> dict:
        async_register_einstellungen(hass)
        # Erst mit der Meldung danach gilt eine Steuerung als eingelesen.
        await _spaeter(hass, MELDUNG_VERZOEGERUNG + 1)
        ws = await hass_ws_client(hass)
        await ws.send_json(
            {
                "id": 5,
                "type": "heatnexus/einstellungen/speichern",
                "entry_id": eintrag.entry_id,
                "steuerungen": {adresse: {"einzelwerte": werte, **(felder or {})}},
                **daten,
            }
        )
        antwort = await ws.receive_json()
        await hass.async_block_till_done(wait_background_tasks=True)
        return antwort

    return _speichern


async def _spaeter(hass, sekunden: float) -> None:
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=sekunden))
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
def neu_geladen(hass, monkeypatch):
    """Die Einträge, die sofort neu laden sollen."""
    gerufen: list[str] = []
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", gerufen.append)
    return gerufen


def _von(name: str):
    from homeassistant.helpers import entity_registry as er

    return er.RegistryEntryDisabler[name]


def _je_domaene(hass, eintrag, kennung: str) -> dict:
    from homeassistant.helpers import entity_registry as er

    alle = er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
    return {e.domain: e for e in alle if e.unique_id == kennung}


def _feld(hass, eintrag):
    from custom_components.heatnexus.einstellungen_felder import steuerungsfelder

    return steuerungsfelder(hass, eintrag, HOST, {}).get("einzelwerte")


# --- Feld und Prüfung ---------------------------------------------------------


async def test_das_feld_nennt_die_zahl_der_ausgesuchten_werte(hass, aufbau):
    anlage = await aufbau(umfang="alltag", gemerkt=(WERK, HYSTERESE, AUSWAHL))
    _entitaet(anlage, HYSTERESE)
    _abschalten(anlage, _entitaet(anlage, AUSWAHL), _von("USER"))
    feld = _feld(hass, anlage.eintrag)
    assert (feld.angaben["art"], feld.angaben["bereich"]) == ("einzelwerte", "werte")
    assert feld.angaben["wert"] == {}
    assert feld.angaben["stand"] == {"anzahl": 2}, "WERK wartet, HYSTERESE ist an, AUSWAHL ist aus"

    anlage.eintrag.runtime_data["einlesen_offen"] = {HOST}
    assert _feld(hass, anlage.eintrag).angaben["stand"] == {"anzahl": None}
    anlage.eintrag.runtime_data = {}
    assert _feld(hass, anlage.eintrag) is None


async def test_was_der_umfang_schon_enthaelt_zaehlt_nicht(hass, aufbau):
    anlage = await aufbau(umfang="alles", gemerkt=(HYSTERESE,))
    _entitaet(anlage, HYSTERESE)
    _entitaet(anlage, AUSWAHL)
    optionen = {HOST: {"levels": ALLES, "enable_advanced": True}}
    hass.config_entries.async_update_entry(anlage.eintrag, options=optionen)
    assert _feld(hass, anlage.eintrag).angaben["stand"] == {"anzahl": 0}


@pytest.mark.parametrize(
    ("werte", "fehler", "stelle"),
    [
        ([HYSTERESE], "falscher_typ", "einzelwerte"),
        ({HYSTERESE: "ja"}, "falscher_typ", "einzelwerte"),
        ({HYSTERESE: True, BETREIBER: True}, "wert_unbekannt", BETREIBER),
        ({HYSTERESE: True}, "zu_viele_werte", "einzelwerte"),
    ],
)
async def test_falsche_haken_speichern_nichts(hass, aufbau, speichern, werte, fehler, stelle):
    anlage = await aufbau()
    voll = {HOST: {"aufgenommen": [f"SN1-0-1-2-{i}" for i in range(500)]}}
    hass.config_entries.async_update_entry(anlage.eintrag, options=deepcopy(voll))
    antwort = await speichern(anlage.eintrag, werte)
    assert antwort["error"] == {"code": fehler, "message": stelle}
    assert dict(anlage.eintrag.options) == voll


async def test_abgewaehltes_macht_an_der_grenze_platz(hass, aufbau, speichern):
    """Die Liste behält eine abgeschaltete Entität; zur Auswahl zählt sie nicht mehr."""
    anlage = await aufbau(gemerkt=(HYSTERESE,))
    _entitaet(anlage, HYSTERESE)
    kennung = anlage.client._kennung
    fremde = [f"SN1-0-1-2-{i}" for i in range(499)]
    voll = {HOST: {"aufgenommen": [*fremde, kennung(HYSTERESE)]}}
    hass.config_entries.async_update_entry(anlage.eintrag, options=voll)
    antwort = await speichern(anlage.eintrag, {HYSTERESE: False, AUSWAHL: True})
    assert antwort["success"], antwort
    assert kennung(AUSWAHL) in anlage.eintrag.options[HOST]["aufgenommen"]


async def test_ohne_fertige_steuerung_wird_abgelehnt(hass, aufbau, speichern):
    from homeassistant.config_entries import ConfigEntryState

    anlage = await aufbau()
    anlage.eintrag.runtime_data["einlesen_offen"] = {HOST}
    antwort = await speichern(anlage.eintrag, {HYSTERESE: True})
    assert antwort["error"] == {"code": "liest_ein", "message": HOST}
    anlage.eintrag.runtime_data["einlesen_offen"] = set()
    anlage.eintrag.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    antwort = await speichern(anlage.eintrag, {HYSTERESE: True})
    assert antwort["error"] == {"code": "nicht_geladen", "message": HOST}


# --- Nur Haken, ohne andere Änderung ------------------------------------------


async def test_herausnehmen_wirkt_sofort_und_laesst_alles_andere(
    hass, aufbau, speichern, neu_geladen
):
    from homeassistant.helpers import entity_registry as er

    anlage = await aufbau(gemerkt=(HYSTERESE, WERK, AUSWAHL))
    hysterese = _entitaet(anlage, HYSTERESE)
    zweite = {"levels": ALLTAG, "aufgenommen": ["SN2-0-1-2-0"]}
    optionen = {**anlage.eintrag.options, "192.0.2.99": zweite}
    hass.config_entries.async_update_entry(anlage.eintrag, options=deepcopy(optionen))
    # Zwischen Laden und Speichern kam über die Menüansicht ein Wert dazu.
    dazu = {**optionen[HOST], "aufgenommen": [*optionen[HOST]["aufgenommen"], "SN1-0-1-2-0"]}
    hass.config_entries.async_update_entry(anlage.eintrag, options={**optionen, HOST: dazu})

    antwort = await speichern(anlage.eintrag, {HYSTERESE: False, WERK: False})
    assert antwort["result"] == {"folge": "sofort", "anzahl": 0}
    assert er.async_get(hass).async_get(hysterese.entity_id).disabled_by is _von("USER")
    kennung = anlage.client._kennung
    assert anlage.eintrag.options[HOST] == {
        "aufgenommen": [kennung(HYSTERESE), kennung(AUSWAHL), "SN1-0-1-2-0"]
    }, "nur die Liste ändert sich; HYSTERESE bleibt, solange ihre Entität besteht"
    assert anlage.eintrag.options["192.0.2.99"] == zweite
    assert neu_geladen == []


async def test_nur_pruefen_laesst_register_und_optionen(hass, aufbau, speichern, neu_geladen):
    from homeassistant.helpers import entity_registry as er

    anlage = await aufbau(gemerkt=(HYSTERESE,))
    hysterese = _entitaet(anlage, HYSTERESE)
    vorher = deepcopy(dict(anlage.eintrag.options))
    antwort = await speichern(anlage.eintrag, {HYSTERESE: False, WERK: True}, nur_pruefen=True)
    assert antwort["result"]["folge"] == "sofort"
    assert dict(anlage.eintrag.options) == vorher and neu_geladen == []
    assert er.async_get(hass).async_get(hysterese.entity_id).disabled_by is None


async def test_ein_wert_ohne_entitaet_laedt_neu_auch_wenn_er_schon_in_der_liste_steht(
    hass, aufbau, speichern, neu_geladen
):
    anlage = await aufbau(gemerkt=(WERK,))
    await speichern(anlage.eintrag, {WERK: True})
    assert neu_geladen == [anlage.eintrag.entry_id]


async def test_vormerkungen_der_menueansicht_gelten_mit_und_der_entwurf_geht_vor(
    hass, aufbau, speichern, neu_geladen
):
    anlage = await aufbau(gemerkt=(AUSWAHL,))
    fremd = SimpleNamespace(
        entry_id="fremd",
        sitzung=SimpleNamespace(client=object()),
        vormerkungen={f"{KESSEL}/9/22/0": True},
    )
    offen = SimpleNamespace(
        entry_id=anlage.eintrag.entry_id,
        sitzung=SimpleNamespace(client=anlage.client),
        vormerkungen={BETREIBER: True, HYSTERESE: False, AUSWAHL: False},
    )
    hass.data["heatnexus_ebene_auf_zeit"] = {"kessel": offen, "anderes": fremd}
    await speichern(anlage.eintrag, {HYSTERESE: True}, nur_pruefen=True)
    assert len(offen.vormerkungen) == 3, "Prüfen übernimmt nichts"

    antwort = await speichern(anlage.eintrag, {HYSTERESE: True})
    assert antwort["result"]["neuladen"] == "gleich"
    kennungen = {anlage.client._kennung(oid) for oid in (BETREIBER, HYSTERESE)}
    assert set(anlage.eintrag.options[HOST]["aufgenommen"]) == kennungen
    assert offen.vormerkungen == {} and len(fremd.vormerkungen) == 1
    hass.data.pop("heatnexus_ebene_auf_zeit")


async def _zweite_steuerung(hass, anlage):
    """Eine zweite geladene Steuerung am selben Eintrag, mit eigenen Kennungen."""
    client, _spiel, _ = await erkennen(PLUS, "alltag")
    client.neuron_by_node = dict.fromkeys(client.neuron_by_node, "SN2")
    systeme = [*anlage.eintrag.data["systems"], {"host": ZWEITE, "label": "Hof", "password": "x"}]
    optionen = {**anlage.eintrag.options, ZWEITE: {"levels": ALLTAG}}
    hass.config_entries.async_update_entry(
        anlage.eintrag, data={"systems": systeme}, options=optionen
    )
    anlage.eintrag.runtime_data["coordinators"][ZWEITE] = SimpleNamespace(
        client=client,
        takt=60,
        host=ZWEITE,
        protokoll=None,
        last_update_success=True,
        data={"devices": client.devices},
    )
    return SimpleNamespace(client=client, eintrag=anlage.eintrag, hass=hass)


@pytest.mark.parametrize("umgekehrt", [False, True])
@pytest.mark.parametrize(
    ("abgeschaltet", "neuladen", "sofort"), [(True, "spaeter", 0), (False, "gleich", 1)]
)
async def test_zwei_steuerungen_laden_den_eintrag_einmal(
    hass, aufbau, speichern, neu_geladen, umgekehrt, abgeschaltet, neuladen, sofort
):
    """Schaltet eine Steuerung eine Entität ein, lädt Home Assistant selbst; sonst HeatNexus genau einmal."""
    anlage = await aufbau()
    zweite = await _zweite_steuerung(hass, anlage)
    assert zweite.client._kennung(HYSTERESE) != anlage.client._kennung(HYSTERESE)
    if abgeschaltet:
        _abschalten(zweite, _entitaet(zweite, HYSTERESE), _von("INTEGRATION"))
    haken = {HOST: {"einzelwerte": {WERK: True}}, ZWEITE: {"einzelwerte": {HYSTERESE: True}}}
    if umgekehrt:
        haken = dict(reversed(haken.items()))
    neu_geladen.clear()
    probe = await speichern(anlage.eintrag, {}, steuerungen=haken, nur_pruefen=True)
    assert probe["result"]["neuladen"] == neuladen and neu_geladen == []
    antwort = await speichern(anlage.eintrag, {}, steuerungen=haken)
    assert antwort["result"] == {"folge": "sofort", "anzahl": 0, "neuladen": neuladen}
    assert neu_geladen == [anlage.eintrag.entry_id] * sofort


# --- Zählung ------------------------------------------------------------------


@pytest.mark.parametrize(("haken", "anzahl"), [({WERK: True}, 1), ({}, 1)])
async def test_das_eingabefeld_eines_werkswerts_zaehlt_als_entfernt(
    hass, aufbau, speichern, haken, anzahl
):
    """Fund 5: Aufgenommen bleibt ein Werkswert nur lesbar; sein Eingabefeld entfällt samt Namen."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    anlage = await aufbau(umfang="nur_gelesen")
    er.async_get(hass).async_get_or_create(
        "number", DOMAIN, anlage.client._kennung(WERK), config_entry=anlage.eintrag
    )
    optionen = {HOST: {"levels": ALLES, "enable_advanced": True, "writable_advanced": True}}
    hass.config_entries.async_update_entry(anlage.eintrag, options=deepcopy(optionen))
    antwort = await speichern(anlage.eintrag, haken, felder={"umfang": "alltag"})
    assert antwort["result"] == {"folge": "entfernt_entitaeten", "anzahl": anzahl}
    assert dict(anlage.eintrag.options) == optionen, "erst nach der Bestätigung"


async def test_ein_nur_lesbarer_werkswert_mit_haken_zaehlt_nicht(hass, aufbau, speichern):
    anlage = await aufbau(umfang="nur_gelesen")
    _entitaet(anlage, WERK)
    optionen = {HOST: {"levels": ALLES, "enable_advanced": True, "writable_advanced": True}}
    hass.config_entries.async_update_entry(anlage.eintrag, options=optionen)
    antwort = await speichern(
        anlage.eintrag, {WERK: True}, felder={"umfang": "alltag"}, nur_pruefen=True
    )
    assert (antwort["result"]["folge"], antwort["result"]["anzahl"]) == ("liest_neu_ein", 0)


async def test_eine_fachtaste_ohne_freigabe_zaehlt_als_entfernt(hass, aufbau, speichern):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    anlage = await aufbau(umfang="alles")
    taste = next(
        d for d in anlage.client.devices if d["type"] == "button" and d.get("level") == "service"
    )
    er.async_get(hass).async_get_or_create(
        "button", DOMAIN, taste["id"], config_entry=anlage.eintrag
    )
    optionen = {HOST: {"levels": ALLES, "enable_advanced": True, "writable_advanced": True}}
    hass.config_entries.async_update_entry(anlage.eintrag, options=optionen)
    antwort = await speichern(anlage.eintrag, {}, felder={"writable_advanced": False})
    assert antwort["result"] == {"folge": "entfernt_entitaeten", "anzahl": 1}


# --- Mit echtem Laden ---------------------------------------------------------


def _volle_laeufe(spiele: list) -> int:
    return sum(bool(_menues(spiel.anfragen)) for spiel in spiele)


async def test_haken_mit_und_ohne_entitaet_ohne_volles_einlesen(hass, eingerichtet, speichern):
    """Ein Haken an einem abgeschalteten Fachwert und an einem Werkswert, den noch niemand gelesen hat."""
    eintrag, spiele = eingerichtet
    await speichern(eintrag, {}, felder={"umfang": "alltag"})
    kennung = eintrag.runtime_data["coordinators"][HOST].client._kennung
    fach = _je_domaene(hass, eintrag, kennung(HYSTERESE))
    assert fach and all(e.disabled_by is _von("INTEGRATION") for e in fach.values())
    spiele.clear()

    antwort = await speichern(eintrag, {HYSTERESE: True, WERK: True})
    assert antwort["result"] == {"folge": "sofort", "anzahl": 0, "neuladen": "spaeter"}
    assert "einzelwerte" not in eintrag.options[HOST]
    await _spaeter(hass, NEULADEN_S)
    assert len(spiele) == 1 and _volle_laeufe(spiele) == 0
    for oid in (HYSTERESE, WERK):
        neu = _je_domaene(hass, eintrag, kennung(oid))
        assert neu and all(e.disabled_by is None for e in neu.values()), oid


async def test_zurueck_zum_alltag_behaelt_nur_den_haken(hass, eingerichtet, speichern):
    """Umfang und Haken lesen einmal ein; von Hand Abgeschaltetes kommt danach mit seinem Haken zurück."""
    from homeassistant.helpers import entity_registry as er

    eintrag, spiele = eingerichtet
    await speichern(eintrag, {}, felder={"umfang": "fachparameter"})
    kennung = eintrag.runtime_data["coordinators"][HOST].client._kennung
    for entitaet in _je_domaene(hass, eintrag, kennung(AUSWAHL)).values():
        er.async_get(hass).async_update_entity(entitaet.entity_id, disabled_by=_von("USER"))
    spiele.clear()

    antwort = await speichern(
        eintrag, {HYSTERESE: True, AUSWAHL: True}, felder={"umfang": "alltag"}
    )
    assert antwort["result"] == {"folge": "liest_neu_ein", "anzahl": 0}
    await _spaeter(hass, NEULADEN_S)
    assert _volle_laeufe(spiele) == 1

    def fachwerte_an() -> set[str]:
        client = eintrag.runtime_data["coordinators"][HOST].client
        fach = {d["id"] for d in client.devices if d.get("level") == "service"}
        alle = er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
        return {e.unique_id for e in alle if e.unique_id in fach and e.disabled_by is None}

    grund = fachwerte_an() - {kennung(HYSTERESE), kennung(AUSWAHL)}
    assert {kennung(HYSTERESE), kennung(AUSWAHL)} <= fachwerte_an()
    assert not grund & {kennung(oid) for oid in (WERK,)} and len(grund) < 10, grund

    await speichern(eintrag, {}, felder={"umfang": "fachparameter"})
    assert len(fachwerte_an()) > len(grund) + 2
    await speichern(eintrag, {}, felder={"umfang": "alltag"})
    await _spaeter(hass, NEULADEN_S)
    assert fachwerte_an() == grund | {kennung(HYSTERESE), kennung(AUSWAHL)}


async def test_ein_haken_mit_groesserem_umfang_schaltet_von_hand_abgeschaltetes_ein(
    hass, eingerichtet, speichern
):
    """Der Umfang allein lässt eine Abschaltung des Nutzers stehen; erst der Haken hebt sie auf."""
    from homeassistant.helpers import entity_registry as er

    eintrag, _spiele = eingerichtet
    await speichern(eintrag, {}, felder={"umfang": "alltag"})
    kennung = eintrag.runtime_data["coordinators"][HOST].client._kennung
    for oid in (HYSTERESE, AUSWAHL):
        for entitaet in _je_domaene(hass, eintrag, kennung(oid)).values():
            er.async_get(hass).async_update_entity(entitaet.entity_id, disabled_by=_von("USER"))

    await speichern(eintrag, {AUSWAHL: True}, felder={"umfang": "fachparameter"})
    await _spaeter(hass, NEULADEN_S)
    ohne, mit = (_je_domaene(hass, eintrag, kennung(oid)) for oid in (HYSTERESE, AUSWAHL))
    assert ohne and all(e.disabled_by is _von("USER") for e in ohne.values())
    assert mit and all(e.disabled_by is None for e in mit.values())


@pytest.mark.parametrize("felder", [{}, {"writable_advanced": True}])
async def test_der_haken_hebt_die_abwahl_im_sparbestand_auf(
    hass, eingerichtet, speichern, monkeypatch, felder
):
    """Der Haken ist die jüngste Wahl, mit und ohne Neuladen durch dasselbe Speichern."""
    from custom_components.heatnexus import sparbestand

    eintrag, _spiele = eingerichtet
    await speichern(eintrag, {}, felder={"umfang": "alltag"})
    kennung = eintrag.runtime_data["coordinators"][HOST].client._kennung
    gespart = {kennung(HYSTERESE), kennung(WERK)}
    monkeypatch.setattr(sparbestand, "kennungen_aus", lambda *_: set(gespart))
    await speichern(eintrag, {HYSTERESE: True, WERK: True}, felder=felder)
    await _spaeter(hass, NEULADEN_S)
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    for eine in gespart:
        # Wird der Wert bedienbar, bleibt sein alter Sensor als abgeschaltete Waise stehen.
        an = [e for e in _je_domaene(hass, eintrag, eine).values() if e.disabled_by is None]
        assert len(an) == 1 and sparbestand.vom_nutzer_behalten(an[0]), eine


async def test_eine_geloeschte_entitaet_kommt_wieder_eingeschaltet(hass, eingerichtet, speichern):
    """Home Assistant stellt die Abschaltung eines gelöschten Eintrags mit her; der Haken geht vor."""
    from homeassistant.helpers import entity_registry as er

    eintrag, _spiele = eingerichtet
    kennung = eintrag.runtime_data["coordinators"][HOST].client._kennung(WERK)
    await speichern(eintrag, {WERK: True})
    [entitaet] = _je_domaene(hass, eintrag, kennung).values()
    register = er.async_get(hass)
    register.async_update_entity(entitaet.entity_id, disabled_by=_von("USER"))
    register.async_remove(entitaet.entity_id)
    await hass.async_block_till_done()

    await speichern(eintrag, {WERK: True})
    [wieder] = _je_domaene(hass, eintrag, kennung).values()
    assert wieder.disabled_by is None
