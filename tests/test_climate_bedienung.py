"""Bedienung am Thermostat: Merker, optimistische Anzeige und Schreibfehler."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from .conftest import requires_ha
from .test_plattformen import _entitaet

pytestmark = requires_ha()


class _Hass:
    """Hält Hintergrundaufgaben fest, statt sie laufen zu lassen."""

    def __init__(self) -> None:
        """Leere Aufzeichnung."""
        self.aufgaben: list[str] = []

    def async_create_task(self, coro, *_args, **_kwargs):
        self.aufgaben.append(coro.__name__)
        coro.close()

    def async_create_background_task(self, coro, name, *_args, **_kwargs):
        self.async_create_task(coro)


class _Eintrag:
    def __init__(self) -> None:
        """Leere Aufzeichnung."""
        self.hintergrund: list[str] = []

    def async_create_background_task(self, hass, coro, name, *_args, **_kwargs):
        self.hintergrund.append(name)
        coro.close()


class _Plattform:
    def __init__(self) -> None:
        """Eine Plattform mit Konfigurationseintrag."""
        self.config_entry = _Eintrag()


@pytest.fixture
def thermostat(monkeypatch):
    from custom_components.heatnexus import climate as modul

    entitaet, koordinator = _entitaet(
        modul.WindhagerThermostatClimate,
        {"/1/15/0/3/50/0": "6", "/1/15/0/2/10/0": "0"},
        prefix="/1/15/0",
        id="SN1-15-0-1-1-0",
    )
    entitaet.hass = _Hass()
    # Ohne Registry; die Fixture `meldungen` zeichnet Meldungen auf, wo sie zählen.
    monkeypatch.setattr(
        modul, "ir", SimpleNamespace(async_delete_issue=lambda *_: None), raising=False
    )
    entitaet.platform = _Plattform()
    entitaet.async_write_ha_state = lambda: None
    geplant: list[float] = []

    def _spaeter(_hass, verzoegerung, _aktion):
        geplant.append(verzoegerung)
        return lambda: None

    monkeypatch.setattr(modul, "async_call_later", _spaeter)
    monkeypatch.setattr(modul, "async_dispatcher_connect", lambda *_: lambda: None)
    entitaet.geplant = geplant
    return entitaet, koordinator, modul


async def test_eine_gewaehlte_voreinstellung_loescht_den_ruecksprung(thermostat):
    entitaet, _, _ = thermostat
    entitaet._modus_davor = 6
    await entitaet.async_set_preset_mode("4")
    assert entitaet._modus_davor is None


async def test_ein_gewaehlter_modus_loescht_den_ruecksprung(thermostat):
    entitaet, _, _ = thermostat
    entitaet._modus_davor = 6
    await entitaet.async_set_hvac_mode("off")
    assert entitaet._modus_davor is None


@pytest.mark.parametrize("modus", ["2", "3", "4", "5", "7"])
async def test_heizen_laesst_einen_heizenden_kreis_in_seiner_betriebswahl(thermostat, modus):
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"]["/1/15/0/3/50/0"] = modus
    await entitaet.async_set_hvac_mode("heat")
    assert koordinator.client.geschrieben == []
    assert entitaet.preset_mode == modus


@pytest.mark.parametrize("modus", ["0", "6"])
async def test_heizen_schaltet_einen_ausgeschalteten_kreis_auf_programm_1(thermostat, modus):
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"]["/1/15/0/3/50/0"] = modus
    await entitaet.async_set_hvac_mode("heat")
    assert koordinator.client.geschrieben == [("/1/15/0/3/50/0", "1")]


async def test_heizen_waehrend_einer_vorgabe_verwirft_den_ruecksprung(thermostat):
    """Der Kreis heizt weiter, nachdem die Vorgabe endet."""
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"]["/1/15/0/3/50/0"] = "1"
    entitaet._modus_davor = 6
    await entitaet.async_set_hvac_mode("heat")
    assert koordinator.client.geschrieben == []
    assert entitaet._modus_davor is None


async def test_ein_schreibfehler_nimmt_die_anzeige_zurueck(thermostat):
    entitaet, koordinator, _ = thermostat
    entitaet._modus_davor = 0

    async def kaputt(_oid, _wert):
        raise RuntimeError("409")

    koordinator.client.update = kaputt
    with pytest.raises(RuntimeError):
        await entitaet.async_set_preset_mode("4")
    assert entitaet._optimistic_mode is None
    assert entitaet._modus_davor == 0
    assert entitaet.preset_mode == "6"


async def test_eine_fehlgeschlagene_vorgabe_hinterlaesst_keinen_merker(thermostat):
    entitaet, koordinator, _ = thermostat

    async def kaputt(_oid, _wert):
        raise RuntimeError("Zeitüberschreitung")

    koordinator.client.update = kaputt
    with pytest.raises(RuntimeError):
        await entitaet.async_set_vorgabe(21.0, 60)
    assert entitaet._modus_davor is None
    assert entitaet._optimistic_target is None
    assert entitaet._optimistic_mode is None


async def test_die_optimistische_anzeige_laeuft_auch_ohne_abruf_ab(thermostat):
    entitaet, _, modul = thermostat
    await entitaet.async_set_preset_mode("4")
    assert entitaet.geplant
    assert min(entitaet.geplant) > modul.OPTIMISTIC_MAX_AGE_S


async def test_die_bedienung_ueberlaesst_das_nachlesen_dem_schreibweg(thermostat):
    entitaet, koordinator, _ = thermostat
    await entitaet.async_set_preset_mode("4")
    # Raumsoll und Betriebswahl liest die Schreibfolge nach (test_nachfassen_schreibweg).
    assert koordinator.client.geschrieben
    assert not koordinator.nachgefasst


async def test_eine_laufende_vorgabe_meldet_die_echte_betriebswahl(thermostat):
    """Voreinstellung 7 ist der Handbetrieb, nicht die befristete Vorgabe."""
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"].update({"/1/15/0/3/50/0": "1", "/1/15/0/2/10/0": "120"})
    assert entitaet.preset_mode == "1"
    assert entitaet.extra_state_attributes["override_aktiv"] is True
    assert entitaet.extra_state_attributes["override_restzeit_min"] == 120


async def test_eine_vorgabe_mit_dauer_null_schaltet_nicht_um(thermostat):
    """Dauer 0 beendet eine Vorgabe; der ausgeschaltete Kreis bleibt aus."""
    entitaet, koordinator, _ = thermostat
    await entitaet.async_set_vorgabe(21.0, 0)
    assert ("/1/15/0/3/50/0", "1") not in koordinator.client.geschrieben
    assert entitaet._modus_davor is None


async def test_ausschalten_beendet_eine_laufende_vorgabe(thermostat):
    """Sonst gälte sie nach dem Einschalten für ihre Restzeit weiter."""
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"].update({"/1/15/0/3/50/0": "1", "/1/15/0/2/10/0": "120"})
    await entitaet.async_set_hvac_mode("off")
    assert koordinator.client.geschrieben == [("/1/15/0/3/50/0", "0"), ("/1/15/0/2/10/0", "0")]


async def test_eine_beendete_vorgabe_zeigt_den_sollwert_der_anlage(thermostat):
    """Mit Dauer 0 gilt die mitgegebene Temperatur nicht, auch nicht für die Anzeige."""
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"].update({"/1/15/0/3/50/0": "1", "/1/15/0/1/1/0": "20.0"})
    await entitaet.async_set_vorgabe(25.0, 120)
    assert entitaet._solltemperatur() == 25.0
    await entitaet.async_set_vorgabe(25.0, 0)
    assert entitaet._solltemperatur() == 20.0


def _scheitert_bei(koordinator, adresse, *, auch_beim_zuruecknehmen=False):
    schreiben = koordinator.client.update

    async def update(oid, wert):
        if oid.endswith(adresse) or (auch_beim_zuruecknehmen and wert == "6"):
            raise RuntimeError("409")
        await schreiben(oid, wert)

    koordinator.client.update = update


async def test_eine_gescheiterte_vorgabe_nimmt_die_umschaltung_zurueck(thermostat):
    entitaet, koordinator, _ = thermostat
    _scheitert_bei(koordinator, "/3/4/0")
    with pytest.raises(RuntimeError):
        await entitaet.async_set_vorgabe(21.0, 60)
    assert koordinator.client.geschrieben[-1] == ("/1/15/0/3/50/0", "6")
    assert entitaet._modus_davor is None


async def test_scheitert_auch_das_zuruecknehmen_bleibt_der_ruecksprung(thermostat):
    entitaet, koordinator, _ = thermostat
    _scheitert_bei(koordinator, "/3/4/0", auch_beim_zuruecknehmen=True)
    with pytest.raises(RuntimeError):
        await entitaet.async_set_vorgabe(21.0, 60)
    assert koordinator.client.geschrieben == [("/1/15/0/3/50/0", "1")]
    koordinator.data["oids"]["/1/15/0/3/50/0"] = "1"
    entitaet._ruecksprung_pruefen()
    assert [n for n in entitaet.platform.config_entry.hintergrund if "ruecksprung" in n]


@pytest.fixture
def meldungen(monkeypatch, thermostat):
    """Reparaturmeldungen des Thermostats: angelegt und entfernt, je mit Kennung."""
    from homeassistant.helpers import issue_registry

    _, _, modul = thermostat
    stand = {"angelegt": [], "entfernt": []}
    ir = SimpleNamespace(
        IssueSeverity=issue_registry.IssueSeverity,
        async_create_issue=lambda _h, _d, kennung, **kw: stand["angelegt"].append((kennung, kw)),
        async_delete_issue=lambda _h, _d, kennung: stand["entfernt"].append(kennung),
    )
    monkeypatch.setattr(modul, "ir", ir, raising=False)
    return stand


async def _zurueckschalten(entitaet):
    # Wie `_ruecksprung_pruefen`: Merker leeren, dann schreiben.
    entitaet._modus_davor, entitaet._vorgabe_gesehen = None, False
    await entitaet._modus_schreiben(6)


async def test_ein_gescheiterter_ruecksprung_wird_wiederholt(thermostat, meldungen):
    """Scheitert das Zurückschalten, versucht es der nächste Abruf noch einmal."""
    entitaet, koordinator, modul = thermostat
    _scheitert_bei(koordinator, "/3/50/0")
    for _ in range(modul.RUECKSPRUNG_VERSUCHE - 1):
        await _zurueckschalten(entitaet)
        assert entitaet._modus_davor == 6
        assert entitaet._vorgabe_gesehen is True
        assert entitaet._optimistic_mode is None
    assert meldungen["angelegt"] == []


async def test_nach_dem_letzten_versuch_bleibt_der_merker_mit_reparaturmeldung(
    thermostat, meldungen
):
    """Der Kreis darf nicht still im Heizprogramm bleiben: Meldung, Merker bleibt, langsamer Takt."""
    from custom_components.heatnexus.hinweise import hinweis_kennung

    entitaet, koordinator, modul = thermostat
    _scheitert_bei(koordinator, "/3/50/0")
    for _ in range(modul.RUECKSPRUNG_VERSUCHE):
        await _zurueckschalten(entitaet)
    assert entitaet._modus_davor == 6
    assert entitaet._vorgabe_gesehen is True
    [(kennung, angaben)] = meldungen["angelegt"]
    assert kennung == hinweis_kennung("ruecksprung", "SN1-15-0-1-1-0")
    assert angaben["translation_key"] == "ruecksprung_gescheitert"

    # Im langsamen Takt prüft der nächste Abruf nicht sofort wieder.
    koordinator.data["oids"]["/1/15/0/3/50/0"] = "1"
    entitaet._ruecksprung_pruefen()
    assert not [n for n in entitaet.platform.config_entry.hintergrund if "ruecksprung" in n]
    entitaet._ruecksprung_naechster = 0.0
    entitaet._ruecksprung_pruefen()
    assert [n for n in entitaet.platform.config_entry.hintergrund if "ruecksprung" in n]

    # Weitere Fehlschläge melden sich nicht noch einmal.
    await _zurueckschalten(entitaet)
    assert len(meldungen["angelegt"]) == 1


async def test_ein_spaeter_gelungener_ruecksprung_entfernt_die_meldung(thermostat, meldungen):
    from custom_components.heatnexus.hinweise import hinweis_kennung

    entitaet, _, modul = thermostat
    entitaet._ruecksprung_fehler = modul.RUECKSPRUNG_VERSUCHE
    entitaet._ruecksprung_naechster = 1e12
    await entitaet._modus_schreiben(6)
    assert meldungen["entfernt"] == [hinweis_kennung("ruecksprung", "SN1-15-0-1-1-0")]
    assert entitaet._ruecksprung_fehler == 0
    assert entitaet._ruecksprung_naechster == 0.0


async def test_neuladen_raeumt_eine_alte_ruecksprungmeldung(thermostat, meldungen, monkeypatch):
    """Nach dem Neuladen fehlt der Zähler; eine stehengebliebene Meldung darf nicht hängen bleiben."""
    from custom_components.heatnexus.hinweise import hinweis_kennung

    entitaet, _, modul = thermostat

    async def nichts(_self) -> None:
        return None

    async def kein_zustand():
        return None

    monkeypatch.setattr(modul.CoordinatorEntity, "async_added_to_hass", nichts)
    entitaet.async_get_last_state = kein_zustand
    await entitaet.async_added_to_hass()
    assert meldungen["entfernt"] == [hinweis_kennung("ruecksprung", "SN1-15-0-1-1-0")]


async def test_ein_abbruch_beim_schreiben_behaelt_den_merker(thermostat):
    entitaet, koordinator, _ = thermostat

    async def update(oid, wert):
        raise asyncio.CancelledError

    koordinator.client.update = update
    entitaet._modus_davor, entitaet._vorgabe_gesehen = None, False
    with pytest.raises(asyncio.CancelledError):
        await entitaet._modus_schreiben(6)
    assert entitaet._modus_davor == 6
    assert entitaet._vorgabe_gesehen is True


async def test_eine_eigene_wahl_entfernt_die_meldung(thermostat, meldungen):
    from custom_components.heatnexus.hinweise import hinweis_kennung

    entitaet, _, modul = thermostat
    entitaet._modus_davor = 6
    entitaet._ruecksprung_fehler = modul.RUECKSPRUNG_VERSUCHE
    await entitaet.async_set_preset_mode("4")
    assert meldungen["entfernt"] == [hinweis_kennung("ruecksprung", "SN1-15-0-1-1-0")]


async def test_ein_gelungener_ruecksprung_setzt_die_versuche_zurueck(thermostat):
    entitaet, koordinator, modul = thermostat
    entitaet._ruecksprung_fehler = modul.RUECKSPRUNG_VERSUCHE - 1
    await entitaet._modus_schreiben(6)
    assert entitaet._ruecksprung_fehler == 0
    assert koordinator.client.geschrieben[-1] == ("/1/15/0/3/50/0", "6")


@pytest.mark.parametrize("modus", ["2", "3", "4", "5", "7"])
async def test_einschalten_stellt_die_betriebswahl_vor_dem_ausschalten_wieder_her(
    thermostat, modus
):
    entitaet, koordinator, modul = thermostat
    koordinator.data["oids"]["/1/15/0/3/50/0"] = modus
    await entitaet.async_set_hvac_mode("off")
    assert entitaet.extra_state_attributes[modul.ATTR_MODUS_VOR_AUS] == int(modus)
    await entitaet.async_set_hvac_mode("heat")
    assert koordinator.client.geschrieben == [("/1/15/0/3/50/0", "0"), ("/1/15/0/3/50/0", modus)]
    assert modul.ATTR_MODUS_VOR_AUS not in entitaet.extra_state_attributes


async def test_ausschalten_aus_dem_ww_betrieb_merkt_keine_betriebswahl(thermostat):
    entitaet, koordinator, _ = thermostat
    await entitaet.async_set_hvac_mode("off")
    await entitaet.async_set_hvac_mode("heat")
    assert koordinator.client.geschrieben[-1] == ("/1/15/0/3/50/0", "1")


async def test_das_heizprogramm_einer_vorgabe_gilt_nicht_als_betriebswahl_vor_dem_ausschalten(
    thermostat,
):
    """Die Vorgabe hat nur befristet eingeschaltet; davor war der Kreis aus."""
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"]["/1/15/0/3/50/0"] = "3"
    await entitaet.async_set_hvac_mode("off")
    entitaet._modus_davor = 0
    koordinator.data["oids"]["/1/15/0/3/50/0"] = "1"
    entitaet._optimistic_mode = None
    await entitaet.async_set_hvac_mode("off")
    assert entitaet._modus_vor_aus == 3


async def test_eine_gewaehlte_voreinstellung_loescht_die_betriebswahl_vor_dem_ausschalten(
    thermostat,
):
    entitaet, _, _ = thermostat
    entitaet._modus_vor_aus = 3
    await entitaet.async_set_preset_mode("6")
    assert entitaet._modus_vor_aus is None


async def test_scheitert_das_ausschalten_bleibt_die_alte_betriebswahl_gemerkt(thermostat):
    entitaet, koordinator, _ = thermostat
    entitaet._modus_vor_aus = 2
    koordinator.data["oids"]["/1/15/0/3/50/0"] = "4"
    _scheitert_bei(koordinator, "/3/50/0")
    with pytest.raises(RuntimeError):
        await entitaet.async_set_hvac_mode("off")
    assert entitaet._modus_vor_aus == 2


async def test_die_betriebswahl_vor_dem_ausschalten_uebersteht_einen_neustart(
    thermostat, monkeypatch
):
    entitaet, koordinator, modul = thermostat

    async def nichts(_self) -> None:
        return None

    async def letzter_zustand():
        return SimpleNamespace(attributes={modul.ATTR_MODUS_VOR_AUS: 3})

    monkeypatch.setattr(modul.CoordinatorEntity, "async_added_to_hass", nichts)
    entitaet.async_get_last_state = letzter_zustand
    await entitaet.async_added_to_hass()
    koordinator.data["oids"]["/1/15/0/3/50/0"] = "0"
    await entitaet.async_set_hvac_mode("heat")
    assert koordinator.client.geschrieben == [("/1/15/0/3/50/0", "3")]
    assert entitaet._modus_davor is None


@pytest.mark.parametrize(
    ("gemerkt", "erlaubt"),
    [(9, None), (-1, None), (5, [0, 1, 2, 3, 6]), (3, [0, 1, 2, 3, 6])],
    ids=["ausserhalb", "negativ", "an_der_anlage_nicht_angeboten", "angeboten"],
)
async def test_eine_gemerkte_betriebswahl_gilt_nur_mit_erlaubtem_wert(
    thermostat, monkeypatch, gemerkt, erlaubt
):
    """Der gespeicherte Zustand ist keine Quelle der Anlage; an `3/50` geht nur ein angebotener Wert."""
    entitaet, koordinator, modul = thermostat
    if erlaubt is not None:
        entitaet._preset_modes = [str(v) for v in erlaubt]

    async def nichts(_self) -> None:
        return None

    async def letzter_zustand():
        return SimpleNamespace(
            attributes={modul.ATTR_MODUS_VOR_AUS: gemerkt, modul.ATTR_MODUS_DAVOR: gemerkt}
        )

    monkeypatch.setattr(modul.CoordinatorEntity, "async_added_to_hass", nichts)
    entitaet.async_get_last_state = letzter_zustand
    await entitaet.async_added_to_hass()
    angeboten = str(gemerkt) in entitaet._preset_modes
    assert entitaet._modus_davor == (gemerkt if angeboten else None)
    koordinator.data["oids"]["/1/15/0/3/50/0"] = "0"
    await entitaet.async_set_hvac_mode("heat")
    erwartet = str(gemerkt) if angeboten else "1"
    assert koordinator.client.geschrieben == [("/1/15/0/3/50/0", erwartet)]


async def test_temperatur_mit_modus_heizen_schaltet_dauerhaft_ein(thermostat):
    """Ein mitgegebenes Heizen gilt über die Vorgabe hinaus; es folgt kein Rücksprung."""
    entitaet, koordinator, _ = thermostat
    await entitaet.async_set_temperature(temperature=21.0, hvac_mode="heat")
    assert koordinator.client.geschrieben[0] == ("/1/15/0/3/50/0", "1")
    assert ("/1/15/0/3/4/0", "21.0") in koordinator.client.geschrieben
    assert entitaet._modus_davor is None


async def test_temperatur_mit_modus_aus_schaltet_nur_aus(thermostat):
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"]["/1/15/0/3/50/0"] = "1"
    await entitaet.async_set_temperature(temperature=21.0, hvac_mode="off")
    assert koordinator.client.geschrieben == [("/1/15/0/3/50/0", "0")]


@pytest.mark.parametrize("modus", ["0", "6"])
async def test_ausschalten_laesst_einen_ausgeschalteten_kreis_in_ruhe(thermostat, modus):
    """In Standby lädt die Steuerung kein Warmwasser, im WW-Betrieb schon."""
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"]["/1/15/0/3/50/0"] = modus
    await entitaet.async_set_hvac_mode("off")
    assert koordinator.client.geschrieben == []


async def test_ausschalten_waehrend_einer_vorgabe_geht_auf_die_wahl_davor(thermostat):
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"].update({"/1/15/0/3/50/0": "1", "/1/15/0/2/10/0": "120"})
    entitaet._modus_davor = 6
    await entitaet.async_set_hvac_mode("off")
    assert koordinator.client.geschrieben == [("/1/15/0/3/50/0", "6"), ("/1/15/0/2/10/0", "0")]
    assert entitaet._modus_davor is None


async def test_nach_angenommener_betriebswahl_bleibt_der_ruecksprung_verworfen(thermostat):
    """Scheitert nur das Beenden der Vorgabe, gilt die neue Wahl trotzdem."""
    entitaet, koordinator, _ = thermostat
    koordinator.data["oids"].update({"/1/15/0/3/50/0": "1", "/1/15/0/2/10/0": "120"})
    entitaet._modus_davor = 6
    _scheitert_bei(koordinator, "/2/10/0")
    with pytest.raises(RuntimeError):
        await entitaet.async_set_preset_mode("1")
    assert entitaet._modus_davor is None


@pytest.mark.parametrize(("vorher", "danach"), [(None, None), (1, None), (3, 3)])
async def test_die_automatik_ersetzt_den_ruecksprung(thermostat, vorher, danach):
    """Nach eigenem nur Warmwasser gilt das Heizprogramm davor."""
    entitaet, koordinator, _ = thermostat
    entitaet._modus_davor = 6
    entitaet._betriebswahl_gewaehlt(koordinator, "/1/15/0", vorher)
    assert entitaet._modus_davor == danach
