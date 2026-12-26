"""Der gemeinsame Schreibweg: sofort anzeigen, nachlesen, Folgewerte und im Schongang die Gruppe mitlesen.

Echter Client an einer Testanlage des Katalogs, echter Koordinator, ohne Netz.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from .anlagenkatalog import HOST, erkennen
from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():
    from custom_components.heatnexus import schreibfolge
    from custom_components.heatnexus.const import (
        NACHFASS_ANZAHL,
        PROFIL_SCHONGANG,
        PROFIL_STANDARD,
    )
    from custom_components.heatnexus.coordinator import WindhagerDataUpdateCoordinator

HEIZKREIS = "/1/15/0"
HEIZBETRIEB, ABSENKBETRIEB = f"{HEIZKREIS}/3/51/0", f"{HEIZKREIS}/3/53/0"
VORGABE, DAUER = f"{HEIZKREIS}/3/4/0", f"{HEIZKREIS}/2/10/0"
BETRIEBSWAHL = f"{HEIZKREIS}/3/50/0"
BEHAGLICHKEIT = f"{HEIZKREIS}/3/58/0"
RAUMSOLL, VORLAUFSOLL = f"{HEIZKREIS}/1/1/0", f"{HEIZKREIS}/1/2/0"
KESSEL = "/1/60/0"
HEIZGRENZEN = [f"{HEIZKREIS}/{adresse}/0" for adresse in ("7/8", "7/2", "3/21", "3/2")]


@pytest.fixture
async def anlage(hass, monkeypatch):
    client, spiel, daten = await erkennen("purowin-uml-puffer", "betreiber")
    client.update_interval = 60
    # Die Anlage nimmt einen Auftrag an und meldet den Wert ab der Lesung `ab_runde`,
    # auf Wunsch in ihrer eigenen Stufung (`meldet`).
    auftrag = SimpleNamespace(offen={}, runde=0, ab_runde=1, meldet={})

    async def schreiben(url, rumpf, oid):
        wert = json.loads(rumpf)["value"]
        auftrag.offen[oid] = auftrag.meldet.get(wert, wert)
        return 200, ""

    async def warten(dauer):
        # Nur die Pause vor einer Lesung zählt; Home Assistant wartet selbst mit Dauer null.
        auftrag.runde += bool(dauer)
        if auftrag.runde >= auftrag.ab_runde:
            for oid, wert in auftrag.offen.items():
                spiel.einzel[oid] = ({**spiel.einzel[oid][0], "value": wert}, 200)
            auftrag.offen.clear()
        await pause(0)

    pause = asyncio.sleep
    client._put = schreiben
    eintrag = MagicMock()
    eintrag.entry_id = "abc123"
    eintrag.async_create_background_task = lambda h, coro, name: h.async_create_task(coro)
    koordinator = WindhagerDataUpdateCoordinator(
        hass, client, eintrag, HOST, "Heizhaus", MagicMock()
    )
    koordinator.data = daten
    monkeypatch.setattr(schreibfolge.asyncio, "sleep", warten)
    spiel.anfragen.clear()
    return SimpleNamespace(client=client, spiel=spiel, koordinator=koordinator, auftrag=auftrag)


def lesungen(spiel, oid: str) -> int:
    return sum(1 for pfad, _ in spiel.anfragen if pfad.endswith(oid))


@pytest.mark.parametrize("profil", ["standard", "schongang"])
async def test_ein_wert_der_entitaet_steht_sofort_da_und_bleibt_nach_der_vormerkung(
    hass, anlage, profil
):
    from custom_components.heatnexus.number import WindhagerNumber

    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(profil)
    assert client.abrufklasse(HEIZBETRIEB) == ("slow" if profil == PROFIL_SCHONGANG else "normal")
    beschreibung = next(d for d in client.devices if d.get("oid") == HEIZBETRIEB)
    entitaet = WindhagerNumber(anlage.koordinator, beschreibung)
    entitaet.hass = hass

    await entitaet.async_set_native_value(21.5)

    assert anlage.koordinator.data["oids"][HEIZBETRIEB] == "21.5"
    await hass.async_block_till_done()
    # Der Wert ist einmal gelesen; im Schongang auch der zweite seiner Gruppe, der träge läuft.
    assert lesungen(spiel, HEIZBETRIEB) == 1
    assert lesungen(spiel, ABSENKBETRIEB) == (1 if profil == PROFIL_SCHONGANG else 0)
    assert client._letzte_werte[HEIZBETRIEB] == "21.5"
    # Der nächste Durchlauf liest den Wert nicht; es bleibt der neue, auch ohne Vormerkung.
    client._vorgemerkt.clear()
    stand = await client.fetch_all()
    assert lesungen(spiel, HEIZBETRIEB) == 1
    assert stand["oids"][HEIZBETRIEB] == "21.5"


async def test_ein_bestaetigter_wert_der_menueansicht_loest_eine_aeltere_vormerkung_ab(
    hass, anlage
):
    """Sonst zeigt der nächste Durchlauf wieder den Wert, den die Entität kurz zuvor schrieb."""
    client = anlage.client
    client.vormerken(HEIZBETRIEB, "21.5")

    anlage.koordinator.wert_uebernehmen(HEIZBETRIEB, "19.0")

    stand = await client.fetch_all()
    assert stand["oids"][HEIZBETRIEB] == "19.0"


async def test_setzt_die_anlage_den_auftrag_spaeter_um_liest_der_schreibweg_weiter(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(PROFIL_SCHONGANG)
    anlage.auftrag.ab_runde = 3

    await client.update(HEIZBETRIEB, "21.5")
    await hass.async_block_till_done()

    # Zwei Lesungen melden noch den alten Wert, die dritte den neuen; die Gruppe kostet eine.
    assert (lesungen(spiel, HEIZBETRIEB), lesungen(spiel, ABSENKBETRIEB)) == (3, 1)
    assert client._letzte_werte[HEIZBETRIEB] == "21.5"


async def test_was_unbestaetigt_bleibt_liest_der_naechste_durchlauf(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(PROFIL_SCHONGANG)
    anlage.auftrag.ab_runde = NACHFASS_ANZAHL + 1
    alt = client._letzte_werte[HEIZBETRIEB]

    await client.update(HEIZBETRIEB, "21.5")
    await hass.async_block_till_done()
    assert lesungen(spiel, HEIZBETRIEB) == NACHFASS_ANZAHL
    assert client._letzte_werte[HEIZBETRIEB] == alt

    # Der träge Wert wäre in diesem Durchlauf nicht an der Reihe; gelesen wird er trotzdem.
    spiel.einzel[HEIZBETRIEB] = ({**spiel.einzel[HEIZBETRIEB][0], "value": "21.5"}, 200)
    client._vorgemerkt.clear()
    stand = await client.fetch_all()
    assert lesungen(spiel, HEIZBETRIEB) == NACHFASS_ANZAHL + 1
    assert stand["oids"][HEIZBETRIEB] == "21.5"


async def test_ein_takt_der_denselben_wert_wiederholt_kostet_keine_lesung(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(PROFIL_SCHONGANG)

    for _ in range(3):
        await client.update(HEIZBETRIEB, "21.5")
        await hass.async_block_till_done()

    assert (lesungen(spiel, HEIZBETRIEB), lesungen(spiel, ABSENKBETRIEB)) == (1, 1)


async def test_die_eigene_stufung_der_anlage_gilt_als_antwort(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(PROFIL_SCHONGANG)
    anlage.auftrag.meldet = {"21.34": "21.5"}

    for _ in range(3):
        await client.update(HEIZBETRIEB, "21.34")
        await hass.async_block_till_done()

    # Eine frische, andere Antwort schließt ab; weder der Durchlauf noch die Wiederholung liest noch einmal.
    assert (lesungen(spiel, HEIZBETRIEB), lesungen(spiel, ABSENKBETRIEB)) == (1, 1)
    assert client._letzte_werte[HEIZBETRIEB] == "21.5"
    assert HEIZBETRIEB not in client._rest


async def test_ohne_bekannten_stand_liest_jedes_schreiben_die_gruppe(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    nachbar, befehl = HEIZGRENZEN[0], HEIZGRENZEN[3]
    client.profil_waehlen(PROFIL_SCHONGANG)
    client.register_poll_oid(nachbar, "slow")
    anlage.koordinator.data = await client.fetch_all()
    spiel.anfragen.clear()
    assert client.gemeldeter_wert(befehl) is None

    # Etwa eine Taste zweimal gedrückt: Ohne Stand ist das keine Wiederholung.
    for _ in range(2):
        await client.update(befehl, "12.0")
        await hass.async_block_till_done()
    assert lesungen(spiel, nachbar) == 2


async def test_eine_wiederholung_nach_laengerer_zeit_liest_wieder(hass, anlage, monkeypatch):
    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(PROFIL_SCHONGANG)
    for _ in range(2):
        await client.update(HEIZBETRIEB, "21.5")
        await hass.async_block_till_done()
    assert lesungen(spiel, ABSENKBETRIEB) == 1

    client._letzte_werte[HEIZBETRIEB] = "20.0"
    await client.update(HEIZBETRIEB, "21.5")
    await hass.async_block_till_done()
    assert lesungen(spiel, ABSENKBETRIEB) == 2


async def test_das_zurueckstellen_vor_der_lesung_hebt_den_auftrag_auf(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(PROFIL_SCHONGANG)
    alt = client._letzte_werte[HEIZBETRIEB]

    await client.update(HEIZBETRIEB, "21.5")
    await client.update(HEIZBETRIEB, alt)
    await hass.async_block_till_done()

    # Die Anlage führt wieder, was sie zuletzt gemeldet hat; nur die Gruppe wird einmal gelesen.
    assert (lesungen(spiel, HEIZBETRIEB), lesungen(spiel, ABSENKBETRIEB)) == (0, 1)
    assert anlage.koordinator.data["oids"][HEIZBETRIEB] == alt


async def test_die_vorgabe_des_thermostats_wird_mit_ihrer_dauer_nachgelesen(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(PROFIL_SCHONGANG)

    await client.update(VORGABE, "23.0")
    await client.update(DAUER, "120")
    await hass.async_block_till_done()

    assert client._letzte_werte[VORGABE] == "23.0"
    assert client._letzte_werte[DAUER] == "120"
    # Beide sind eben geschrieben und lesen sich selbst nach; die Gruppe kostet keine zweite Lesung.
    assert (lesungen(spiel, VORGABE), lesungen(spiel, DAUER)) == (1, 1)


@pytest.mark.parametrize("profil", ["standard", "schongang"])
async def test_eingriff_und_ruecknahme_der_automatik_stehen_im_bestand(hass, anlage, profil):
    from custom_components.heatnexus.automatik.laufzeit import _als_automatik

    client = anlage.client
    client.profil_waehlen(profil)
    schreiben = _als_automatik(anlage.koordinator.client.update)
    vorher = client._letzte_werte[BETRIEBSWAHL]
    eingriff = "6" if str(vorher) != "6" else "1"

    await schreiben(BETRIEBSWAHL, eingriff)
    await hass.async_block_till_done()
    assert client._letzte_werte[BETRIEBSWAHL] == eingriff

    await schreiben(BETRIEBSWAHL, str(vorher))
    await hass.async_block_till_done()
    assert client._letzte_werte[BETRIEBSWAHL] == str(vorher)
    assert anlage.koordinator.data["oids"][BETRIEBSWAHL] == str(vorher)


async def test_eine_heizgrenze_zieht_die_angemeldeten_ihrer_gruppe_nach(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    assert all(grenze in spiel.einzel for grenze in HEIZGRENZEN)
    client.profil_waehlen(PROFIL_SCHONGANG)
    # Die Automatik meldet ihre Heizgrenzen an; die vierte liest niemand.
    for grenze in HEIZGRENZEN[:3]:
        client.register_poll_oid(grenze, "slow")
    anlage.koordinator.data = await client.fetch_all()
    spiel.anfragen.clear()

    await anlage.koordinator.client.update(HEIZGRENZEN[0], "17.0")
    await hass.async_block_till_done()

    assert [lesungen(spiel, grenze) for grenze in HEIZGRENZEN] == [1, 1, 1, 0]
    assert client._letzte_werte[HEIZGRENZEN[0]] == "17.0"


async def test_ein_wert_ausserhalb_des_abrufs_wird_weder_gezeigt_noch_gelesen(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    fremd = HEIZGRENZEN[3]
    assert fremd not in client.abrufplan

    await client.update(fremd, "12.0")
    await hass.async_block_till_done()

    assert fremd not in anlage.koordinator.data["oids"]
    assert not spiel.anfragen


@pytest.mark.parametrize(("status", "nachholen"), [(504, True), (500, True), (400, False)])
async def test_ein_schreiben_ohne_antwort_liest_der_naechste_durchlauf(
    hass, anlage, status, nachholen
):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(PROFIL_SCHONGANG)
    client._put = AsyncMock(return_value=(status, ""))

    with pytest.raises(WindhagerWriteError):
        await client.update(HEIZBETRIEB, "21.5")
    await hass.async_block_till_done()

    # Gelesen wird erst im nächsten Durchlauf, gleich welcher Klasse; abgelehnt heißt: nichts.
    assert not spiel.anfragen
    assert (HEIZBETRIEB in client._rest) is nachholen


async def test_eine_zeitueberschreitung_beim_schreiben_liest_der_naechste_durchlauf(hass, anlage):
    from contextlib import asynccontextmanager

    from custom_components.heatnexus.client import WindhagerHttpClient
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = anlage.client
    client._put = WindhagerHttpClient._put.__get__(client)

    @asynccontextmanager
    async def haengt(*_args, **_kwargs):
        raise TimeoutError
        yield

    client._anfrage = haengt
    with pytest.raises(WindhagerWriteError):
        await client.update(HEIZBETRIEB, "21.5")
    assert HEIZBETRIEB in client._rest


async def test_derselbe_wert_weckt_die_zuhoerer_nicht_noch_einmal(hass, anlage):
    client = anlage.client
    await client.update(HEIZBETRIEB, "21.5")
    await hass.async_block_till_done()

    anlage.koordinator.async_update_listeners = MagicMock()
    await client.update(HEIZBETRIEB, "21.5")
    await hass.async_block_till_done()
    anlage.koordinator.async_update_listeners.assert_not_called()


async def test_ein_schreiben_waehrend_der_letzten_runde_bekommt_eine_eigene(hass, anlage):
    client, koordinator = anlage.client, anlage.koordinator
    anlage.auftrag.ab_runde = NACHFASS_ANZAHL + 1
    lesen = koordinator.werte_nachlesen
    runden = []

    async def werte_nachlesen(oids):
        runden.append(oids)
        if len(runden) == NACHFASS_ANZAHL:
            await client.update(ABSENKBETRIEB, "16.5")
        return await lesen(oids)

    koordinator.werte_nachlesen = werte_nachlesen
    await client.update(HEIZBETRIEB, "21.5")
    await hass.async_block_till_done()

    assert ABSENKBETRIEB in runden[-1]
    assert client._letzte_werte[ABSENKBETRIEB] == "16.5"


async def test_ein_unbekannter_vorwert_beendet_das_nachlesen_nicht(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    client._letzte_werte.pop(HEIZBETRIEB)
    anlage.auftrag.ab_runde = 2

    await client.update(HEIZBETRIEB, "21.5")
    await hass.async_block_till_done()

    assert lesungen(spiel, HEIZBETRIEB) == 2
    assert client._letzte_werte[HEIZBETRIEB] == "21.5"


@pytest.mark.parametrize(
    ("profil", "adresse", "wert", "anfragen"),
    [
        (PROFIL_STANDARD, HEIZBETRIEB, "21.5", 1),
        (PROFIL_SCHONGANG, HEIZBETRIEB, "21.5", 2),
        (PROFIL_STANDARD, BEHAGLICHKEIT, "1.0", 3),
        (PROFIL_SCHONGANG, BEHAGLICHKEIT, "1.0", 3),
        (PROFIL_STANDARD, BETRIEBSWAHL, "1", 2),
        (PROFIL_SCHONGANG, BETRIEBSWAHL, "1", 2),
    ],
)
async def test_anfragen_je_bedienung(hass, anlage, profil, adresse, wert, anfragen):
    client, spiel = anlage.client, anlage.spiel
    client.profil_waehlen(profil)
    for folgewert in (RAUMSOLL, VORLAUFSOLL):
        anlage.auftrag.offen[folgewert] = "30.0"

    await client.update(adresse, wert)
    await hass.async_block_till_done()

    # Der Wert selbst, seine Folgewerte bis sie sich bewegen, die Gruppe nur im Schongang.
    assert len(spiel.anfragen) == anfragen


async def test_die_behaglichkeit_liest_raum_und_vorlaufsoll_bis_sie_sich_bewegen(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    anlage.auftrag.ab_runde = 2

    await client.update(BEHAGLICHKEIT, "1.0")
    anlage.auftrag.offen[RAUMSOLL] = "22.5"
    await hass.async_block_till_done()

    # Das Raumsoll bewegt sich mit der zweiten Lesung; das Vorlaufsoll bleibt und wird nicht nachgeholt.
    assert lesungen(spiel, RAUMSOLL) == 2
    assert lesungen(spiel, VORLAUFSOLL) == NACHFASS_ANZAHL
    assert client._letzte_werte[RAUMSOLL] == "22.5"
    assert VORLAUFSOLL not in client._rest


async def test_ein_unbekannter_folgewert_ist_mit_der_ersten_lesung_beantwortet(hass, anlage):
    client, spiel = anlage.client, anlage.spiel
    for folgewert in (RAUMSOLL, VORLAUFSOLL):
        client._letzte_werte.pop(folgewert)

    await client.update(BEHAGLICHKEIT, "1.0")
    await hass.async_block_till_done()

    assert (lesungen(spiel, RAUMSOLL), lesungen(spiel, VORLAUFSOLL)) == (1, 1)


async def test_ein_befehl_mit_schon_gemeldetem_wert_liest_die_betriebsart(hass, anlage):
    """`9/75` Betriebswahl behält den letzten Befehl; 0 AUS steht dort auch bei laufendem Kessel."""
    client, spiel = anlage.client, anlage.spiel
    wahl, betriebsart = f"{KESSEL}/9/75/0", f"{KESSEL}/2/59/0"
    client._letzte_werte[wahl] = "0"

    await client.update(wahl, "0")
    await hass.async_block_till_done()

    assert lesungen(spiel, betriebsart) >= 1


async def test_die_taste_bestimmt_mit_ihrem_wert_die_folgewerte(anlage):
    client = anlage.client
    befehl = f"{KESSEL}/9/75/0"
    adressen = {f"{KESSEL}/{a}/0" for a in ("2/59", "2/1", "9/90", "39/5", "39/107")}
    assert adressen <= client.abrufplan

    # Kaminkehrer starten (3) nennt seine Folgewerte, Kessel AUS (0) nur den Zustand `2/59`.
    assert client.mitzulesen(befehl, "3")[1] == {f"{KESSEL}/{a}/0" for a in ("9/90", "2/1", "2/59")}
    assert client.mitzulesen(befehl, "0")[1] == {f"{KESSEL}/2/59/0"}
    # Die 1 beendet Kaminkehrer und Lagerraumbefüllung und schaltet den Kessel ein.
    assert client.mitzulesen(befehl, "1")[1] == adressen
    reinigung = {f"{KESSEL}/39/{mn}/0" for mn in (91, 92, 93)}
    assert client.mitzulesen(f"{KESSEL}/39/94/0", "1") == (set(), reinigung)


async def test_der_thermostat_liest_nicht_doppelt(hass, anlage):
    from custom_components.heatnexus.climate import WindhagerThermostatClimate

    client, spiel, koordinator = anlage.client, anlage.spiel, anlage.koordinator
    for daten in (koordinator.data["oids"], client._letzte_werte):
        daten[BETRIEBSWAHL] = "1"
    spiel.einzel[BETRIEBSWAHL] = ({**spiel.einzel[BETRIEBSWAHL][0], "value": "1"}, 200)
    klima = WindhagerThermostatClimate(
        koordinator, {"id": "SN1-15-0", "name": "Heizkreis", "prefix": HEIZKREIS}
    )
    klima.hass = hass
    klima.async_write_ha_state = MagicMock()
    klima._ablauf_planen = MagicMock()
    raumsoll = f"{HEIZKREIS}/1/1/0"

    await klima.async_set_vorgabe(23.0, 120)
    # Die Regelung zieht das Raumsoll nach; danach ist nichts mehr nachzufassen.
    anlage.auftrag.offen[raumsoll] = "23.0"
    await hass.async_block_till_done()

    assert (lesungen(spiel, VORGABE), lesungen(spiel, DAUER)) == (1, 1)
    assert lesungen(spiel, raumsoll) == 1
    assert lesungen(spiel, f"{HEIZKREIS}/0/1/0") == 0


async def test_entladen_waehrend_des_nachlesens_gibt_den_rest_dem_durchlauf(hass, anlage):
    client = anlage.client
    anlage.auftrag.ab_runde = NACHFASS_ANZAHL + 1

    await client.update(HEIZBETRIEB, "21.5")
    lauf = anlage.koordinator.schreibfolge._lauf
    await asyncio.sleep(0)
    lauf.cancel()
    with pytest.raises(asyncio.CancelledError):
        await lauf

    assert HEIZBETRIEB in client._rest


async def test_schreiben_ohne_koordinator_bleibt_moeglich():
    client, _, _ = await erkennen("purowin-uml-puffer", "betreiber")
    client._put = AsyncMock(return_value=(200, ""))

    await client.update(HEIZBETRIEB, "21.5")

    client._put.assert_awaited_once()


def test_datenpunkte_schreibt_nur_der_client():
    wurzel = Path(__file__).resolve().parent.parent / "custom_components" / "heatnexus"
    fundorte = {
        datei.relative_to(wurzel).as_posix()
        for datei in wurzel.rglob("*.py")
        if "._put(" in datei.read_text(encoding="utf-8")
    }
    assert fundorte == {"client/transport.py"}


@pytest.mark.parametrize("weg", ["update", "_schreiben_roh"])
async def test_ein_nachtrag_geht_mit_seinem_sprung_an_die_gespeicherten_staende(
    hass, anlage, monkeypatch, weg
):
    """Dienst, Zahlenfeld und Menüansicht melden Anlage, Adresse, Sprung und Auftraggeber, dann den Stand."""
    from homeassistant.core import callback
    from homeassistant.helpers.dispatcher import async_dispatcher_connect

    from custom_components.heatnexus.client import transport
    from custom_components.heatnexus.const import SIGNAL_ZAEHLER_NACHGETRAGEN

    monkeypatch.setattr(transport, "NACHFASS_INTERVALL", 0)
    oid = f"{KESSEL}/2/81/0"
    werte = anlage.koordinator.data.setdefault("oids", {})
    werte[oid] = "1200"
    gehoert = []

    def hoeren(*a):
        gehoert.append((*a, werte.get(oid)))

    async_dispatcher_connect(hass, SIGNAL_ZAEHLER_NACHGETRAGEN, callback(hoeren))
    stand = {"value": "1200", "writeProt": False}

    async def lesen(adresse):
        return dict(stand), 200

    async def schreiben(url, rumpf, adresse):
        stand["value"] = json.loads(rumpf)["value"]
        return 200, ""

    anlage.client._datapoint_lesen, anlage.client._put = lesen, schreiben
    kontext = object()
    with transport.schreibkontext(kontext):
        await getattr(anlage.client, weg)(oid, "9400")
    await hass.async_block_till_done()
    assert gehoert == [(anlage.koordinator, oid, 8200, "9400", kontext, False, "1200")], (
        "erst verschieben, dann zeigen"
    )
    assert werte[oid] == "9400"


async def test_ein_schreiben_waehrend_der_uhrenpruefung_bleibt_stehen(hass, anlage, monkeypatch):
    """Die Moduluhren kosten nach dem Lesen bis zu 20 s; ein Schreiben darin gilt dem neuen Stand."""

    async def pruefen(_daten):
        await anlage.client.update(HEIZBETRIEB, "21.5")

    anlage.koordinator.erste_antwort.set()
    monkeypatch.setattr(anlage.koordinator, "_moduluhren_pruefen", pruefen)
    stand = await anlage.koordinator._async_update_data()

    assert stand["oids"][HEIZBETRIEB] == "21.5"
    await hass.async_block_till_done()


async def test_ein_schreiben_am_ende_des_ersten_abrufs_bleibt_stehen(hass, anlage, monkeypatch):
    """Am Touch lädt der erste Abruf noch den Anfragezähler; bedienen lässt sich die Anlage da schon."""

    async def fuehren(_vorher):
        await anlage.client.update(HEIZBETRIEB, "21.5")

    monkeypatch.setattr(anlage.koordinator, "_protokoll_fuehren", fuehren)
    stand = await anlage.koordinator._async_update_data()

    assert stand["oids"][HEIZBETRIEB] == "21.5"
    await hass.async_block_till_done()
