"""Rücksprung nach einer befristeten Vorgabe (Eco/Comfort).

Steht ein Heizkreis auf Standby oder WW-Betrieb, ist er aus: Die Anlage
übernimmt dort keinen Sollwert, sie setzt nur den Timer. Für eine Vorgabe wird
deshalb kurz in ein Heizprogramm geschaltet – und danach muss zuverlässig
zurückgesprungen werden.

Diese Automatik schreibt **von selbst** in eine laufende Heizung. Genau deshalb
steht sie hier unter Test: Sie darf nur dann zurückschalten, wenn die Vorgabe
wirklich abgelaufen ist und niemand die Betriebswahl inzwischen selbst
verstellt hat.
"""

from __future__ import annotations

import asyncio

import pytest

from .conftest import requires_ha
from .test_plattformen import FakeCoordinator, _beschreibung

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def climate():
    from custom_components.heatnexus import climate as modul

    return modul


class _Anlage:
    """Ein Thermostat, reduziert auf das, was der Rücksprung anfasst."""

    def __init__(
        self,
        climate,
        *,
        restzeit: int | None,
        betriebswahl: int | None,
        gemerkt: int | None,
        gesehen: bool = True,
    ):
        self._restzeit = restzeit
        self._betriebswahl = betriebswahl
        self._modus_davor = gemerkt
        # Ob die Vorgabe schon einmal als laufend gelesen wurde. Ohne das darf
        # eine Restzeit von 0 nicht als „abgelaufen" gelten – sie kann auch
        # heißen, dass der Wert noch gar nicht nachgezogen ist.
        self._vorgabe_gesehen = gesehen
        self.geschrieben: list[int] = []
        self.optimistisch: list[int] = []
        self._ruecksprung_fehler = 0
        self._ruecksprung_naechster = 0.0
        self._wahl_unterwegs = 0
        basis = climate.WindhagerBaseThermostat
        self._pruefen = basis._ruecksprung_pruefen.__get__(self)
        self._ruecksprung_erledigt = basis._ruecksprung_erledigt.__get__(self)

    # --- was die echte Entität liefert -------------------------------------
    def raw_custom_temp_remaining_time(self) -> int | None:
        return self._restzeit

    def get_oid_value(self, oid: str):
        if oid == "/2/10/0":
            return self._restzeit
        assert oid == "/3/50/0"
        return self._betriebswahl

    def _set_optimistic_mode(self, modus: int) -> None:
        self.optimistisch.append(modus)

    class _Hass:
        def __init__(self, ziel):
            self._ziel = ziel

        def async_create_task(self, coro):
            coro.close()  # nicht ausführen, nur den Aufruf festhalten
            self._ziel.geschrieben.append(self._ziel.optimistisch[-1])

    @property
    def hass(self):
        return self._Hass(self)

    def _im_hintergrund(self, coro, _name):
        self.hass.async_create_task(coro)

    def _modus_schreiben(self, modus):  # wird von async_create_task erwartet
        async def _leer():
            return None

        return _leer()

    def pruefen(self) -> None:
        self._pruefen()


def test_ruecksprung_erst_wenn_die_vorgabe_abgelaufen_ist(climate):
    """Solange die Vorgabe läuft, wird nichts geschrieben."""
    a = _Anlage(climate, restzeit=42, betriebswahl=climate.HEIZPROGRAMM, gemerkt=6)
    a.pruefen()
    assert a.geschrieben == []
    assert a._modus_davor == 6, "der Merker darf nicht verfallen"


def test_ruecksprung_setzt_den_alten_modus(climate):
    """Abgelaufen und noch im gesetzten Programm: zurück auf WW-Betrieb."""
    a = _Anlage(climate, restzeit=0, betriebswahl=climate.HEIZPROGRAMM, gemerkt=6)
    a.pruefen()
    assert a.geschrieben == [6]
    assert a._modus_davor is None, "der Merker gehört danach geleert"


def test_eigene_umstellung_wird_nicht_ueberschrieben(climate):
    """Hat jemand die Betriebswahl selbst verstellt, bleibt sie stehen.

    Sonst risse die Automatik einem den Heizbetrieb wieder weg, den man
    während der Vorgabe bewusst gewählt hat.
    """
    a = _Anlage(climate, restzeit=0, betriebswahl=4, gemerkt=6)  # 4 = Heizbetrieb
    a.pruefen()
    assert a.geschrieben == []
    assert a._modus_davor is None, "der Merker verfällt, ohne zu schreiben"


def test_frisch_gesetzte_vorgabe_wird_nicht_sofort_zurueckgenommen(climate):
    """Die halb frischen Daten unmittelbar nach dem Setzen.

    Wer eine Vorgabe setzt, löst ein gezieltes Nachlesen der Betriebswahl aus.
    Eine Sekunde später steht `3/50` bereits auf dem Heizprogramm, `2/10` aber
    noch auf dem alten Stand – hier 0, weil vorher keine Vorgabe lief. Beides
    zusammen las sich wie „umgeschaltet und schon abgelaufen": Der Rücksprung
    schrieb die eigene Bedienung sofort wieder zurück, und an der Anlage blieb
    alles beim Alten.
    """
    a = _Anlage(
        climate,
        restzeit=0,
        betriebswahl=climate.HEIZPROGRAMM,
        gemerkt=6,
        gesehen=False,
    )
    a.pruefen()
    assert a.geschrieben == [], "die eigene Vorgabe darf nicht zurückgenommen werden"
    assert a._modus_davor == 6, "der Merker wird noch gebraucht"


def test_laufende_vorgabe_macht_den_ruecksprung_scharf(climate):
    """Einmal laufend gelesen – danach zählt eine Restzeit von 0."""
    a = _Anlage(
        climate,
        restzeit=42,
        betriebswahl=climate.HEIZPROGRAMM,
        gemerkt=6,
        gesehen=False,
    )
    a.pruefen()
    assert a._vorgabe_gesehen is True
    a._restzeit = 0
    a.pruefen()
    assert a.geschrieben == [6]


def test_unbekannte_restzeit_gilt_nicht_als_abgelaufen(climate):
    """Ohne gelesenen Wert wird nicht geschrieben.

    Fehlt `2/10`, ist nicht bekannt, ob eine Vorgabe läuft. Eine 0 daraus zu
    machen hieße: zurückschalten, obwohl die Anlage nichts gesagt hat.
    """
    a = _Anlage(climate, restzeit=None, betriebswahl=climate.HEIZPROGRAMM, gemerkt=6)
    a.pruefen()
    assert a.geschrieben == []
    assert a._modus_davor == 6


def test_fehlende_betriebswahl_haelt_den_ruecksprung(climate):
    """Fehlt `3/50` im Abruf, holt der nächste Abruf den Rücksprung nach."""
    a = _Anlage(climate, restzeit=0, betriebswahl=None, gemerkt=6)
    a.pruefen()
    assert a.geschrieben == []
    assert a._modus_davor == 6
    a._betriebswahl = climate.HEIZPROGRAMM
    a.pruefen()
    assert a.geschrieben == [6]


def test_ohne_merker_passiert_nichts(climate):
    """Wer die Vorgabe aus einem Heizmodus heraus setzt, bekommt keinen Sprung."""
    a = _Anlage(climate, restzeit=0, betriebswahl=climate.HEIZPROGRAMM, gemerkt=None)
    a.pruefen()
    assert a.geschrieben == []


def test_standby_und_ww_betrieb_gelten_als_aus(climate):
    """Nur aus diesen beiden Modi heraus wird überhaupt umgeschaltet.

    0 ist Standby, 6 der WW-Betrieb – in beiden ist der Heizkreis aus.
    """
    assert sorted(climate.WindhagerBaseThermostat.OFF_MODES) == [0, 6]


# ---------------------------------------------------------------------------
# Ablauf der optimistischen Anzeige – seit `always_update=False`
# ---------------------------------------------------------------------------
class _Optimistisch:
    """Nur die Zeitprüfung, ohne Home Assistant darunter."""

    def __init__(self, climate):
        """Die geprüfte Methode an ein nacktes Objekt binden."""
        self._gueltig = climate.WindhagerBaseThermostat._optimistisch_gueltig.__get__(self)


def test_optimistische_anzeige_laeuft_nach_zeit_ab(climate):
    """Der Ablauf darf nicht am Takt des Coordinators hängen.

    Bis 1.5.0 wurde er nur in `_handle_coordinator_update` geprüft. Seit der
    Coordinator unveränderte Daten stillschweigend verwirft
    (`always_update=False`), gibt es diesen Takt nicht mehr zwangsläufig:
    Nimmt die Anlage einen Schreibvorgang **nicht** an, ändert sich nichts, es
    feuert nichts – und der optimistisch angezeigte Sollwert bliebe für immer
    stehen. Also genau der Fall, den die Zeitgrenze abfangen soll.
    """
    import time

    entity = _Optimistisch(climate)
    jetzt = time.monotonic()

    assert entity._gueltig(jetzt) is True, "frisch gesetzt muss gelten"
    assert entity._gueltig(jetzt - climate.OPTIMISTIC_MAX_AGE_S + 1) is True
    assert entity._gueltig(jetzt - climate.OPTIMISTIC_MAX_AGE_S - 1) is False, (
        "nach der Zeitgrenze darf die optimistische Anzeige nicht mehr gelten"
    )


def test_zeitgrenze_ist_kuerzer_als_der_nachlade_burst_lang(climate):
    """Der Burst muss innerhalb der Gültigkeit fertig sein.

    Sonst verfiele die Anzeige, während die Anlage noch nachzieht – und der
    Regler spränge genau in dem Moment zurück, in dem der Nutzer hinsieht.
    """
    from custom_components.heatnexus.const import NACHFASS_ANZAHL, NACHFASS_INTERVALL

    burst = NACHFASS_ANZAHL * NACHFASS_INTERVALL
    assert burst < climate.OPTIMISTIC_MAX_AGE_S


# ---------------------------------------------------------------------------
# Neue Betriebswahl über die Auswahl-Entität
# ---------------------------------------------------------------------------
KREIS, NACHBAR = "/1/15/0", "/1/16/0"


@pytest.fixture
async def kreise(hass, climate):
    """Zwei Heizkreise im Standby mit laufender Vorgabe, dazu die Auswahl des ersten."""
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry, MockEntityPlatform

    from custom_components.heatnexus.select import WindhagerSelect

    koordinator = FakeCoordinator({f"{p}/3/50/0": "0" for p in (KREIS, NACHBAR)})
    koordinator.last_update_success = True
    eintrag = MockConfigEntry(domain="heatnexus")
    eintrag.add_to_hass(hass)
    dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id, identifiers={("heatnexus", "SN1")}
    )
    # Darüber findet die Entität das Gerät der Steuerung, an dem ihres hängt.
    koordinator.hass, koordinator.config_entry = hass, eintrag
    thermostate = [
        climate.WindhagerThermostatClimate(koordinator, _beschreibung(id=f"SN1{p}", prefix=p))
        for p in (KREIS, NACHBAR)
    ]
    auswahl = WindhagerSelect(
        koordinator, _beschreibung(oid=f"{KREIS}/3/50/0", type="select", enum="3/50")
    )
    plattformen = [
        MockEntityPlatform(hass, domain=domaene, platform_name="heatnexus")
        for domaene in ("climate", "select")
    ]
    for plattform in plattformen:
        plattform.config_entry = eintrag
    await plattformen[0].async_add_entities(thermostate)
    await plattformen[1].async_add_entities([auswahl])
    for thermostat in thermostate:
        await thermostat.async_set_vorgabe(21.0, 120)
        thermostat._handle_coordinator_update()
    koordinator.client.geschrieben.clear()
    yield koordinator, thermostate, auswahl
    for plattform in plattformen:
        await plattform.async_reset()


async def _programm_1_waehlen(hass, thermostate, auswahl) -> None:
    await auswahl.async_select_option(auswahl._value_to_label[1])
    for thermostat in thermostate:
        thermostat._handle_coordinator_update()
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_programm_1_ueber_die_auswahl_bleibt_nach_einer_vorgabe_stehen(hass, climate, kreise):
    """Die Auswahl beendet die Vorgabe; das Thermostat stellt den Standby davor nicht zurück."""
    koordinator, thermostate, auswahl = kreise
    await _programm_1_waehlen(hass, thermostate, auswahl)

    assert koordinator.client.geschrieben == [(f"{KREIS}/3/50/0", "1"), (f"{KREIS}/2/10/0", "0")]
    # Der gespeicherte Zustand trägt den Merker nicht mehr über einen Neustart.
    zustand = hass.states.get(thermostate[0].entity_id)
    assert climate.ATTR_MODUS_DAVOR not in zustand.attributes
    assert thermostate[1]._modus_davor == 0, "der andere Heizkreis springt weiter zurück"


async def test_eine_gescheiterte_auswahl_laesst_den_ruecksprung_stehen(hass, kreise, monkeypatch):
    koordinator, thermostate, auswahl = kreise

    async def ablehnen(*_args, **_angaben) -> None:
        raise OSError("keine Antwort")

    monkeypatch.setattr(koordinator.client, "update", ablehnen)
    with pytest.raises(OSError):
        await _programm_1_waehlen(hass, thermostate, auswahl)

    assert thermostate[0]._modus_davor == 0


@pytest.mark.parametrize("gelingt", [True, False])
async def test_der_ruecksprung_wartet_auf_die_antwort_zur_auswahl(
    hass, kreise, monkeypatch, gelingt
):
    """Die Vorgabe läuft ab, während die Auswahl noch schreibt."""
    koordinator, thermostate, auswahl = kreise
    schreiben, antwort = koordinator.client.update, asyncio.Event()

    async def verzoegert(oid, wert, **angaben):
        if (oid, wert) == (f"{KREIS}/3/50/0", "1"):
            await antwort.wait()
            if not gelingt:
                raise OSError("keine Antwort")
        await schreiben(oid, wert, **angaben)

    monkeypatch.setattr(koordinator.client, "update", verzoegert)
    wahl = hass.async_create_task(auswahl.async_select_option(auswahl._value_to_label[1]))
    await asyncio.sleep(0)
    koordinator.data["oids"][f"{KREIS}/2/10/0"] = "0"
    thermostate[0]._handle_coordinator_update()
    await asyncio.sleep(0)
    assert koordinator.client.geschrieben == [], "der Rücksprung wartet"

    antwort.set()
    await asyncio.gather(wahl, return_exceptions=True)
    thermostate[0]._handle_coordinator_update()
    await hass.async_block_till_done(wait_background_tasks=True)

    # Scheitert die Wahl, holt das Thermostat den Rücksprung nach.
    erwartet = "1" if gelingt else "0"
    assert koordinator.client.geschrieben == [(f"{KREIS}/3/50/0", erwartet)]
    assert thermostate[0]._modus_davor is None
    assert thermostate[0].raw_selected_mode() == int(erwartet)


async def test_eine_gescheiterte_auswahl_holt_den_ruecksprung_ohne_abruf_nach(
    hass, kreise, monkeypatch
):
    """Ohne geänderte Werte meldet sich der Abruf nicht noch einmal."""
    koordinator, thermostate, auswahl = kreise
    schreiben = koordinator.client.update

    async def verzoegert(oid, wert, **angaben):
        if (oid, wert) == (f"{KREIS}/3/50/0", "1"):
            koordinator.data["oids"][f"{KREIS}/2/10/0"] = "0"
            thermostate[0]._handle_coordinator_update()
            raise OSError("keine Antwort")
        await schreiben(oid, wert, **angaben)

    monkeypatch.setattr(koordinator.client, "update", verzoegert)
    with pytest.raises(OSError):
        await auswahl.async_select_option(auswahl._value_to_label[1])
    await hass.async_block_till_done(wait_background_tasks=True)

    assert koordinator.client.geschrieben == [(f"{KREIS}/3/50/0", "0")]


async def test_ein_gescheiterter_ruecksprung_ueberstimmt_die_neue_wahl_nicht(
    hass, kreise, monkeypatch
):
    """Die Vorgabe ist abgelaufen, der Rücksprung wartet noch auf die Antwort der Anlage."""
    koordinator, thermostate, auswahl = kreise
    schreiben, antwort = koordinator.client.update, asyncio.Event()

    async def verzoegert(oid, wert, **angaben):
        if (oid, wert) == (f"{KREIS}/3/50/0", "0"):
            await antwort.wait()
            raise OSError("keine Antwort")
        return await schreiben(oid, wert, **angaben)

    monkeypatch.setattr(koordinator.client, "update", verzoegert)
    koordinator.data["oids"][f"{KREIS}/2/10/0"] = "0"
    thermostate[0]._handle_coordinator_update()
    await auswahl.async_select_option(auswahl._value_to_label[1])
    antwort.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    monkeypatch.setattr(koordinator.client, "update", schreiben)
    thermostate[0]._handle_coordinator_update()
    await hass.async_block_till_done(wait_background_tasks=True)

    assert koordinator.client.geschrieben == [(f"{KREIS}/3/50/0", "1")]
    assert thermostate[0]._modus_davor is None
    assert thermostate[0].raw_selected_mode() == 1


async def test_der_merker_uebersteht_ein_neuladen_bei_stiller_anlage(hass, climate, kreise):
    """Nicht verfügbar sichert Home Assistant keine Attribute; der Rücksprung bleibt trotzdem vorgemerkt."""
    koordinator, thermostate, _auswahl = kreise
    alt = thermostate[0]
    koordinator.last_update_success = False
    alt.async_write_ha_state()
    assert climate.ATTR_MODUS_DAVOR not in hass.states.get(alt.entity_id).attributes

    plattform = alt.platform
    await plattform.async_remove_entity(alt.entity_id)
    neu = climate.WindhagerThermostatClimate(
        koordinator, _beschreibung(id=f"SN1{KREIS}", prefix=KREIS)
    )
    await plattform.async_add_entities([neu])

    assert neu.entity_id == alt.entity_id
    assert neu._modus_davor == 0
    assert neu._vorgabe_gesehen


async def test_eine_abgebrochene_vorgabe_laesst_das_heizprogramm_nicht_stehen(
    hass, kreise, monkeypatch
):
    """Bricht der Aufruf nach der Umschaltung ab, stellt der nächste Abruf den Standby wieder her."""
    koordinator, thermostate, _auswahl = kreise
    kreis = thermostate[0]
    kreis._ruecksprung_verwerfen()
    koordinator.data["oids"].update({f"{KREIS}/3/50/0": "0", f"{KREIS}/2/10/0": "0"})
    schreiben = koordinator.client.update

    async def abbrechen(oid, wert, **angaben):
        if oid == f"{KREIS}/3/4/0":
            raise asyncio.CancelledError
        await schreiben(oid, wert, **angaben)

    monkeypatch.setattr(koordinator.client, "update", abbrechen)
    with pytest.raises(asyncio.CancelledError):
        await kreis.async_set_vorgabe(21.0, 120)
    assert koordinator.client.geschrieben == [(f"{KREIS}/3/50/0", "1")]

    kreis._handle_coordinator_update()
    await hass.async_block_till_done(wait_background_tasks=True)

    assert koordinator.client.geschrieben[-1] == (f"{KREIS}/3/50/0", "0")
    assert kreis._modus_davor is None


@pytest.mark.parametrize("abbruch_bei", ["3/50", "3/4", "2/10"])
async def test_eine_nach_dem_abbruch_wiederholte_vorgabe_heizt(
    hass, kreise, monkeypatch, abbruch_bei
):
    """Ein neu gestartetes Skript wiederholt den Aufruf sofort; ein Abruf dazwischen springt nicht zurück."""
    koordinator, thermostate, _auswahl = kreise
    kreis = thermostate[0]
    kreis._ruecksprung_verwerfen()
    koordinator.data["oids"].update({f"{KREIS}/3/50/0": "6", f"{KREIS}/2/10/0": "0"})
    schreiben = koordinator.client.update
    abgebrochen = []

    async def update(oid, wert, **angaben):
        if not abgebrochen and oid == f"{KREIS}/{abbruch_bei}/0":
            abgebrochen.append(oid)
            raise asyncio.CancelledError
        await schreiben(oid, wert, **angaben)
        if abgebrochen and oid == f"{KREIS}/3/4/0":
            kreis._handle_coordinator_update()
            await asyncio.sleep(0.01)

    monkeypatch.setattr(koordinator.client, "update", update)
    with pytest.raises(asyncio.CancelledError):
        await kreis.async_set_vorgabe(21.0, 120)
    vorher = len(koordinator.client.geschrieben)
    await kreis.async_set_vorgabe(21.0, 120)
    await hass.async_block_till_done(wait_background_tasks=True)

    wahl = [wert for oid, wert in koordinator.client.geschrieben if oid == f"{KREIS}/3/50/0"]
    assert wahl and set(wahl) == {"1"}
    assert koordinator.client.geschrieben[vorher:][-1] == (f"{KREIS}/2/10/0", "120")
    assert kreis._modus_davor == 6
