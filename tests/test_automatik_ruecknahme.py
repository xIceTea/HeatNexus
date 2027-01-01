"""Nur Warmwasser (`3/50`) läuft an der Steuerung nicht ab: Rücknahme nach dem Start, beim Ausschalten und Entfernen."""

from __future__ import annotations

import asyncio
import copy
from dataclasses import replace
from datetime import timedelta

import pytest

from . import test_automatik_ha as ha
from .conftest import requires_ha

pytestmark = requires_ha()

anlage = ha.anlage
szenario = ha.szenario
HEIZKREIS = ha.HEIZKREIS
BETRIEBSWAHL = f"{ha.PREFIX}/3/50/0"
HOST = "192.0.2.10"


def _nur_ww(laufzeit, vorher: int = 2) -> None:
    """Die Automatik hat `3/50` = 6 geschrieben und sich die Betriebswahl davor gemerkt."""
    from custom_components.heatnexus.automatik import regel

    seit = ha._jetzt() - timedelta(hours=1)
    laufzeit.gedaechtnis = regel.Gedaechtnis(
        saison=regel.NUR_WW, saison_seit=seit, saison_soll=21.0
    )
    stand = laufzeit.steller.stand
    laufzeit.steller.stand = replace(stand, betriebswahl_vorher=vorher, erwartet=6)


async def _neu_gestartet(hass, sz, zustand):
    sz.geschrieben.clear()
    laufzeit = await sz.neu_starten(zustand)
    await hass.async_block_till_done(wait_background_tasks=True)
    return laufzeit


@pytest.mark.parametrize(("steht", "geschrieben"), [("6", [(BETRIEBSWAHL, "2")]), ("3", [])])
async def test_ausgeschaltet_nach_dem_start_kommt_die_betriebswahl_zurueck(
    hass, szenario, steht, geschrieben
):
    """Nur eine Betriebswahl, die noch auf dem eigenen Wert steht, wird zurückgestellt."""
    from custom_components.heatnexus.automatik import regel

    sz = await szenario(ws=False, modus="schalten")
    await sz.verwaltung.einstellen(HEIZKREIS, {"aktiv": False})
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = steht

    laufzeit = await _neu_gestartet(hass, sz, sz.laufzeit.als_dict())

    assert sz.geschrieben == geschrieben
    assert laufzeit.gedaechtnis.saison == regel.HEIZEN


async def test_nach_dem_start_endet_nur_ww_sofort_wenn_die_regel_nicht_mehr_gilt(hass, szenario):
    """Seit einer Stunde unter der Einschaltschwelle: Der erste Lauf stellt zurück, ohne Takte zu zählen."""
    sz = await szenario(ws=False, modus="schalten")
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = "6"
    zustand = sz.laufzeit.als_dict()
    stunde = str(ha._jetzt().hour - 1)
    zustand["verlauf"] = {
        "datum": ha._jetzt().date().isoformat(),
        "stunden": {stunde: {"at": 11.0}},
    }

    await _neu_gestartet(hass, sz, zustand)

    assert sz.geschrieben == [(BETRIEBSWAHL, "2")]


@pytest.mark.parametrize(("steht", "geschrieben"), [("6", [(BETRIEBSWAHL, "2")]), ("3", [])])
async def test_ausschalten_stellt_nur_die_eigene_betriebswahl_zurueck(szenario, steht, geschrieben):
    from custom_components.heatnexus.automatik import regel

    sz = await szenario(ws=False, modus="schalten")
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = steht
    sz.geschrieben.clear()

    await sz.verwaltung.einstellen(HEIZKREIS, {"aktiv": False})

    assert sz.geschrieben == geschrieben
    assert sz.laufzeit.gedaechtnis.saison == regel.HEIZEN
    assert sz.laufzeit.steller.stand.erwartet is None


@pytest.mark.parametrize(
    ("deaktiviert", "geschrieben"), [(True, [(BETRIEBSWAHL, "2")]), (False, [])]
)
async def test_deaktivieren_des_eintrags_stellt_nur_ww_zurueck(szenario, deaktiviert, geschrieben):
    """Ein Entladen beim Neustart lässt nur Warmwasser stehen; das Deaktivieren nicht."""
    from homeassistant.config_entries import ConfigEntryDisabler

    sz = await szenario(ws=False, modus="schalten")
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = "6"
    sz.geschrieben.clear()
    if deaktiviert:
        object.__setattr__(sz.eintrag, "disabled_by", ConfigEntryDisabler.USER)

    await sz.verwaltung.eintrag_stoppen(sz.eintrag)

    assert sz.geschrieben == geschrieben


class _Anlage:
    """Eine eigene Verbindung zur Steuerung, wie sie das Entfernen des Eintrags aufbaut."""

    def __init__(self, steht: str | None) -> None:
        self.werte = {} if steht is None else {BETRIEBSWAHL: steht}
        self.ablehnen = False
        self.geschrieben: list[tuple[str, str]] = []
        self.geschlossen = False

    async def fetch_oids(self, oids) -> dict:
        return {oid: self.werte.get(oid) for oid in oids}

    async def update(self, oid: str, wert: str) -> None:
        if self.ablehnen:
            raise RuntimeError("abgelehnt")
        self.geschrieben.append((oid, wert))

    async def close(self) -> None:
        self.geschlossen = True


@pytest.mark.parametrize(
    ("steht", "geschrieben"),
    [("6", [(BETRIEBSWAHL, "2")]), ("2", [(BETRIEBSWAHL, "2")]), ("3", [])],
)
async def test_entfernen_des_eintrags_stellt_nur_ww_zurueck(
    hass, szenario, monkeypatch, steht, geschrieben
):
    from custom_components.heatnexus.automatik import ruecknahme

    sz = await szenario(ws=False, modus="schalten")
    sz.coordinator.host = HOST
    hass.config_entries.async_update_entry(
        sz.eintrag, data={"systems": [{"host": HOST, "port": 8080, "password": "geheim"}]}
    )
    _nur_ww(sz.laufzeit)
    verbindung = _Anlage(steht)
    zugaenge = []

    def bauen(host, port, passwort, benutzer):
        zugaenge.append((host, port, passwort, benutzer))
        return verbindung

    monkeypatch.setattr(ruecknahme, "_verbindung", bauen)
    await sz.verwaltung.eintrag_stoppen(sz.eintrag)

    await sz.verwaltung.eintrag_entfernt(sz.eintrag)

    assert zugaenge == [(HOST, 8080, "geheim", "USER")]
    assert verbindung.geschrieben == geschrieben
    assert verbindung.geschlossen
    assert sz.verwaltung.konfig(HEIZKREIS) is None


async def test_entfernen_ohne_eigenes_nur_ww_baut_keine_verbindung_auf(hass, szenario, monkeypatch):
    from custom_components.heatnexus.automatik import ruecknahme

    sz = await szenario(ws=False, modus="schalten")
    sz.coordinator.host = HOST
    monkeypatch.setattr(ruecknahme, "_verbindung", pytest.fail)
    await sz.verwaltung.eintrag_stoppen(sz.eintrag)

    await sz.verwaltung.eintrag_entfernt(sz.eintrag)

    assert sz.verwaltung.konfig(HEIZKREIS) is None


# --- Gescheiterte Rücknahme ---------------------------------------------------
async def _gescheitert(szenario, **aenderung):
    """Nur Warmwasser steht an der Steuerung, sie lehnt die Rücknahme beim Umstellen ab."""
    sz = await szenario(ws=False, modus="schalten")
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = "6"
    sz.geschrieben.clear()
    sz.coordinator.client.ablehnen = True
    await sz.verwaltung.einstellen(HEIZKREIS, aenderung)
    return sz


async def test_entfernen_abgelehnt_laesst_die_reparaturmeldung_stehen(hass, szenario):
    sz = await szenario(ws=False, modus="schalten")
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = "6"
    sz.coordinator.client.ablehnen = True

    await sz.verwaltung.entfernen(HEIZKREIS)

    assert sz.verwaltung.konfig(HEIZKREIS) is None
    assert ha._issue(hass, "automatik_ruecknahme").is_persistent


@pytest.mark.parametrize("weg", ["automatik", "eintrag"])
@pytest.mark.parametrize(
    ("steht", "ablehnen", "gemeldet"),
    [("6", True, True), (None, False, True), ("6", False, False), ("3", False, False)],
    ids=["abgelehnt", "ohne_antwort", "angenommen", "von_hand"],
)
async def test_entfernen_ohne_laufende_automatik_meldet_den_fehlschlag(
    hass, szenario, monkeypatch, weg, steht, ablehnen, gemeldet
):
    from custom_components.heatnexus.automatik import ruecknahme

    sz = await szenario(ws=False, modus="schalten")
    sz.coordinator.host = HOST
    hass.config_entries.async_update_entry(
        sz.eintrag, data={"systems": [{"host": HOST, "port": 8080, "password": "geheim"}]}
    )
    _nur_ww(sz.laufzeit)
    verbindung = _Anlage(steht)
    verbindung.ablehnen = ablehnen
    monkeypatch.setattr(ruecknahme, "_verbindung", lambda *_: verbindung)
    await sz.verwaltung.eintrag_stoppen(sz.eintrag)

    if weg == "automatik":
        await sz.verwaltung.entfernen(HEIZKREIS)
    else:
        await sz.verwaltung.eintrag_entfernt(sz.eintrag)

    meldung = ha._issue(hass, "automatik_ruecknahme")
    assert (meldung is not None and meldung.is_persistent) is gemeldet
    assert sz.verwaltung.konfig(HEIZKREIS) is None


@pytest.mark.parametrize("neustart", [False, True], ids=["laeuft_weiter", "neustart"])
@pytest.mark.parametrize(
    "aenderung",
    [{"modus": "beobachten"}, {"modus": "empfehlen"}, {"aktiv": False, "modus": "beobachten"}],
    ids=["beobachten", "empfehlen", "aus"],
)
async def test_gescheiterte_ruecknahme_wird_wiederholt(hass, szenario, aenderung, neustart):
    """Auch wenn die Regel selbst zurück ins Programm will, zählt nur die angenommene Rücknahme."""
    from custom_components.heatnexus.automatik import regel

    sz = await _gescheitert(szenario, **aenderung)
    hass.states.async_set("sensor.wohnzimmer", "17.0", {"device_class": "temperature"})
    sz.oids[f"{ha.PREFIX}/0/0/0"] = "2.0"
    if neustart:
        await _neu_gestartet(hass, sz, sz.laufzeit.als_dict())
    await sz.takte(3)
    assert sz.geschrieben == []
    assert sz.laufzeit.gedaechtnis.saison == regel.NUR_WW
    assert ha._issue(hass, "automatik_ruecknahme") is not None

    sz.coordinator.client.ablehnen = False
    await sz.takte(1)
    assert sz.geschrieben == [(BETRIEBSWAHL, "2")]
    assert sz.laufzeit.gedaechtnis.saison == regel.HEIZEN
    assert ha._issue(hass, "automatik_ruecknahme") is None

    sz.oids[BETRIEBSWAHL] = "2"
    await sz.takte(8)
    assert sz.geschrieben == [(BETRIEBSWAHL, "2")]


@pytest.mark.parametrize("modus", ["beobachten", "empfehlen"])
async def test_wiederholte_ruecknahme_laesst_die_betriebswahl_von_hand_stehen(
    hass, szenario, modus
):
    """Vor jedem Versuch wird nachgelesen; der Bestand kann eine Umstellung am Gerät noch nicht kennen."""
    sz = await _gescheitert(szenario, modus=modus)
    sz.coordinator.client.ablehnen = False

    async def nachlesen(oids) -> dict:
        sz.oids[BETRIEBSWAHL] = "3"
        return {oid: sz.oids.get(oid) for oid in oids}

    sz.coordinator.werte_nachlesen = nachlesen
    await sz.takte(3)

    assert sz.geschrieben == []
    assert ha._issue(hass, "automatik_ruecknahme") is None


async def test_ohne_gelesene_betriebswahl_wartet_die_ruecknahme(hass, szenario):
    sz = await _gescheitert(szenario, modus="beobachten")
    sz.coordinator.client.ablehnen = False

    async def nachlesen(_oids) -> None:
        return None

    sz.coordinator.werte_nachlesen = nachlesen
    await sz.takte(2)

    assert sz.geschrieben == []
    assert sz.laufzeit.ruecknahme_offen
    assert ha._issue(hass, "automatik_ruecknahme") is not None


@pytest.mark.parametrize(
    ("raumsoll", "geschrieben"), [("19.5", [ha.ENDE]), ("22.0", [])], ids=["eigene", "von_hand"]
)
async def test_offene_absenkung_endet_nur_wenn_sie_die_eigene_ist(
    szenario, freezer, raumsoll, geschrieben
):
    sz = await szenario(ws=False, modus="schalten", takte=True)
    assert sz.geschrieben == ha.ABSENKUNG
    sz.oids[f"{ha.PREFIX}/2/10/0"] = "400"
    sz.oids[f"{ha.PREFIX}/1/1/0"] = "19.5"
    sz.geschrieben.clear()
    sz.coordinator.client.ablehnen = True
    await sz.modus("beobachten")
    sz.coordinator.client.ablehnen = False
    freezer.tick(timedelta(minutes=5))
    sz.oids[f"{ha.PREFIX}/2/10/0"] = "395"
    sz.oids[f"{ha.PREFIX}/1/1/0"] = raumsoll
    sz.laufzeit._merken()

    await sz.takte(1)

    assert sz.geschrieben == geschrieben
    assert not sz.laufzeit.ruecknahme_offen


async def test_ohne_betriebsart_gelingt_die_wiederholte_ruecknahme(hass, szenario):
    """Nicht jede Steuerung meldet `2/9` Betriebsart; ihr Fehlen hält die Rücknahme nicht auf."""
    sz = await _gescheitert(szenario, modus="beobachten")
    sz.coordinator.client.ablehnen = False
    sz.oids[f"{ha.PREFIX}/2/9/0"] = None

    await sz.takte(1)

    assert sz.geschrieben == [(BETRIEBSWAHL, "2")]
    assert not sz.laufzeit.ruecknahme_offen


async def test_wiederholung_nach_versuch_ohne_antwort_schont_die_vorgabe_von_hand(
    szenario, freezer
):
    """Der letzte volle Abruf liegt vor dem Versuch; das Nachlesen zeigt trotzdem die Handvorgabe."""
    sz = await _eigene_absenkung(szenario, freezer)
    steller = sz.laufzeit.steller
    echt = steller._schreiben

    async def stumm(_oid, _wert) -> None:
        raise ha._OhneAntwort("keine Antwort")

    steller._schreiben = stumm
    await sz.modus("beobachten")
    assert sz.laufzeit.ruecknahme_offen
    steller._schreiben = echt
    sz.laufzeit._abgerufen = ha._jetzt()
    freezer.tick(timedelta(minutes=5))
    sz.oids[f"{ha.PREFIX}/2/10/0"] = "120"
    sz.oids[f"{ha.PREFIX}/1/1/0"] = "22.0"

    await sz.laufzeit.auswerten()

    assert sz.geschrieben == []
    assert not sz.laufzeit.ruecknahme_offen


ZURUECKNEHMEN = {
    "beobachten": lambda sz: sz.modus("beobachten"),
    "empfehlen": lambda sz: sz.modus("empfehlen"),
    "aus": lambda sz: sz.verwaltung.einstellen(HEIZKREIS, {"aktiv": False}),
    "entfernen": lambda sz: sz.verwaltung.entfernen(HEIZKREIS),
}


def _antwort_mit(sz, **neu) -> None:
    """Das Nachlesen bringt Werte, die der letzte Abruf noch nicht kannte; ohne `neu` bleibt es stumm."""

    async def nachlesen(oids) -> dict | None:
        if not neu:
            return None
        sz.oids.update({f"{ha.PREFIX}/{k.replace('_', '/')}/0": wert for k, wert in neu.items()})
        return {oid: sz.oids.get(oid) for oid in oids}

    sz.coordinator.werte_nachlesen = nachlesen


async def _eigene_absenkung(szenario, freezer):
    """Eine eigene Absenkung läuft seit fünf Minuten, und der letzte Abruf hat sie bestätigt."""
    sz = await szenario(ws=False, modus="schalten", takte=True)
    assert sz.geschrieben == ha.ABSENKUNG
    freezer.tick(timedelta(minutes=5))
    sz.oids[f"{ha.PREFIX}/2/10/0"] = "395"
    sz.oids[f"{ha.PREFIX}/1/1/0"] = "19.5"
    sz.laufzeit._merken()
    sz.geschrieben.clear()
    return sz


@pytest.mark.parametrize("weg", ZURUECKNEHMEN)
@pytest.mark.parametrize(
    ("gelesen", "geschrieben"),
    [({"1_1": "19.5"}, [ha.ENDE]), ({"1_1": "22.0"}, []), ({}, [ha.ENDE])],
    ids=["eigene", "von_hand", "ohne_antwort"],
)
async def test_zuruecknehmen_laesst_eine_vorgabe_von_hand_stehen(
    szenario, freezer, weg, gelesen, geschrieben
):
    """Auch eine Vorgabe, die seit dem letzten Abruf am Gerät gesetzt wurde."""
    sz = await _eigene_absenkung(szenario, freezer)
    sz.laufzeit._abgerufen = None
    _antwort_mit(sz, **gelesen)

    await ZURUECKNEHMEN[weg](sz)

    assert sz.geschrieben == geschrieben


async def test_ausschalten_kurz_nach_nur_ww_stellt_trotz_alter_anzeige_zurueck(szenario):
    """Die Steuerung zeigt noch die vorherige Wahl; führt sie den Auftrag danach aus, bliebe der Kreis aus."""
    sz = await szenario(ws=False, modus="schalten")
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = "2"
    sz.geschrieben.clear()

    await sz.verwaltung.einstellen(HEIZKREIS, {"aktiv": False})

    assert sz.geschrieben == [(BETRIEBSWAHL, "2")]


@pytest.mark.parametrize("weg", ZURUECKNEHMEN)
async def test_zuruecknehmen_laesst_eine_eben_umgestellte_betriebswahl_stehen(szenario, weg):
    sz = await szenario(ws=False, modus="schalten")
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = "6"
    sz.geschrieben.clear()
    _antwort_mit(sz, **{"3_50": "3"})

    await ZURUECKNEHMEN[weg](sz)

    assert sz.geschrieben == []


@pytest.mark.parametrize("weg", ZURUECKNEHMEN)
async def test_zuruecknehmen_beendet_die_eigene_absenkung_ohne_antwort(szenario, freezer, weg):
    """Die Steuerung hat die neue Absenkung übernommen, nur die Antwort fehlte: Sie ist kein Eingriff."""
    sz = await ha._wechsel_ohne_antwort(szenario, freezer)
    _antwort_mit(sz, **{"2_10": "395", "1_1": "18.0", "2_9": "4"})

    await ZURUECKNEHMEN[weg](sz)

    assert sz.geschrieben == [ha.ENDE]


async def test_kurz_nach_dem_eigenen_schreiben_zaehlt_der_alte_wert_nicht(szenario):
    sz = await szenario(ws=False, modus="schalten", takte=True)
    sz.geschrieben.clear()
    _antwort_mit(sz, **{"2_10": "0", "1_1": "21.0"})

    await sz.modus("beobachten")

    assert sz.geschrieben == [ha.ENDE]


async def test_halbe_antwort_waehrend_der_ladung_stellt_die_betriebswahl_zurueck(szenario):
    """Die Steuerung hat `3/50` zur Ladung selbst umgestellt; ohne `2/9` ist das nicht zu erkennen."""
    sz = await szenario(ws=False, modus="schalten")
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = "6"
    sz.geschrieben.clear()
    betriebsart = f"{ha.PREFIX}/2/9/0"

    async def nachlesen(_oids) -> dict:
        halb = {BETRIEBSWAHL: "3", betriebsart: None}
        sz.oids.update(halb)
        return halb

    sz.coordinator.werte_nachlesen = nachlesen
    await sz.verwaltung.einstellen(HEIZKREIS, {"aktiv": False})

    assert sz.geschrieben == [(BETRIEBSWAHL, "2")]
    assert sz.oids[betriebsart] == "1"


async def test_eine_stumme_steuerung_haelt_das_entfernen_nicht_auf(szenario, freezer, monkeypatch):
    from custom_components.heatnexus.automatik import laufzeit

    sz = await _eigene_absenkung(szenario, freezer)
    monkeypatch.setattr(laufzeit, "NACHLESEN_S", 0)

    async def nachlesen(_oids) -> dict:
        await asyncio.Event().wait()

    sz.coordinator.werte_nachlesen = nachlesen
    await sz.verwaltung.entfernen(HEIZKREIS)

    assert sz.geschrieben == [ha.ENDE]


async def test_waehrend_der_warmwasserladung_wartet_die_wiederholung(hass, szenario):
    """In der Ladung ist eine Umstellung von Hand nicht zu erkennen; geschrieben wird erst danach."""
    sz = await _gescheitert(szenario, modus="beobachten")
    sz.coordinator.client.ablehnen = False
    sz.oids[BETRIEBSWAHL] = "3"
    sz.oids[f"{ha.PREFIX}/2/9/0"] = "3"
    await sz.takte(2)
    assert sz.geschrieben == []
    assert sz.laufzeit.ruecknahme_offen

    sz.oids[f"{ha.PREFIX}/2/9/0"] = "1"
    await sz.takte(1)
    assert sz.geschrieben == []
    assert ha._issue(hass, "automatik_ruecknahme") is None


async def test_nach_dem_ende_der_absenkung_ist_nichts_mehr_offen(szenario, freezer):
    sz = await szenario(ws=False, modus="schalten", takte=True)
    sz.coordinator.client.ablehnen = True
    await sz.modus("beobachten")
    assert sz.laufzeit.ruecknahme_offen

    async def nachlesen(_oids) -> dict:
        return {}

    sz.coordinator.werte_nachlesen = nachlesen
    freezer.tick(timedelta(days=3))
    await sz.takte(1)

    assert not sz.laufzeit.ruecknahme_offen


async def test_neuer_modus_steht_schon_waehrend_des_neustarts_im_speicher(szenario):
    """Sonst fände ein Neustart von Home Assistant „Beobachten“ ohne offene Rücknahme vor."""
    sz = await _gescheitert(szenario, modus="beobachten")
    holen = sz.laufzeit._prognose_holen
    abzug = {}

    async def zwischendurch():
        abzug.update(copy.deepcopy(sz.verwaltung._abzug()["heizkreise"][HEIZKREIS]))
        return await holen()

    sz.laufzeit._prognose_holen = zwischendurch
    await sz.modus("schalten")

    assert abzug["zustand"]["ruecknahme_offen"] is False
    assert abzug["konfig"]["modus"] == "schalten"


@pytest.mark.parametrize("raum", ["19.0", "15.0"], ids=["regel", "sicherheit"])
async def test_automatisch_fuehrt_den_offenen_eingriff_weiter(hass, szenario, freezer, raum):
    """Zurück auf „Automatisch“ kennt die Regel ihren Eingriff noch und beendet ihn selbst."""
    sz = await _gescheitert(szenario, modus="beobachten")
    await sz.takte(6)
    sz.coordinator.client.ablehnen = False
    freezer.tick(timedelta(minutes=20))
    hass.states.async_set("sensor.wohnzimmer", raum, {"device_class": "temperature"})

    await sz.modus("schalten")
    await sz.takte(8)

    assert sz.geschrieben[:1] == [(BETRIEBSWAHL, "2")]
    assert ha._issue(hass, "automatik_ruecknahme") is None


@pytest.mark.parametrize("modus", ["beobachten", "schalten"])
async def test_beobachtetes_nur_ww_wird_beim_ausschalten_nicht_geschrieben(hass, szenario, modus):
    sz = await szenario(ws=False)
    _nur_ww(sz.laufzeit)
    sz.laufzeit.steller.freigeben()

    await sz.verwaltung.einstellen(HEIZKREIS, {"aktiv": False, "modus": modus})
    await sz.takte(2)

    assert sz.geschrieben == []
    assert ha._issue(hass, "automatik_ruecknahme") is None


async def test_umstellen_waehrend_des_entladens_startet_die_automatik_nicht_wieder(szenario):
    sz = await szenario(ws=False, modus="schalten")
    _nur_ww(sz.laufzeit)
    sz.oids[BETRIEBSWAHL] = "6"
    laufzeit = sz.laufzeit
    begonnen, weiter = asyncio.Event(), asyncio.Event()

    async def langsam(oid: str, wert: str) -> None:
        begonnen.set()
        await weiter.wait()
        await sz.coordinator.client.update(oid, wert)

    laufzeit.steller._schreiben = langsam
    umstellen = asyncio.create_task(sz.verwaltung.einstellen(HEIZKREIS, {"modus": "empfehlen"}))
    await begonnen.wait()
    entladen = asyncio.create_task(sz.verwaltung.eintrag_stoppen(sz.eintrag))
    await asyncio.sleep(0)
    weiter.set()
    await asyncio.gather(umstellen, entladen)

    laeuft = not laufzeit._gestoppt, list(laufzeit._abmelden)
    laufzeit.stoppen()
    assert laeuft == (False, [])
    assert HEIZKREIS not in sz.verwaltung.laufzeiten
    assert sz.verwaltung.konfig(HEIZKREIS)["modus"] == "empfehlen"


async def test_neu_einrichten_stellt_nur_ww_der_nicht_gestarteten_automatik_zurueck(
    hass, szenario, monkeypatch
):
    """Startet die Automatik nicht, bietet das Panel das Einrichten an; ihr Eingriff bliebe sonst stehen."""
    from custom_components.heatnexus.automatik import ruecknahme
    from custom_components.heatnexus.automatik.laufzeit import Laufzeit

    sz = await szenario(ws=False, modus="schalten")
    sz.coordinator.host = HOST
    hass.config_entries.async_update_entry(
        sz.eintrag, data={"systems": [{"host": HOST, "port": 8080, "password": "geheim"}]}
    )
    _nur_ww(sz.laufzeit)
    verbindung = _Anlage("6")
    lesen = verbindung.fetch_oids

    async def langsam(oids) -> dict:
        await asyncio.sleep(0)
        return await lesen(oids)

    verbindung.fetch_oids = langsam
    monkeypatch.setattr(ruecknahme, "_verbindung", lambda *_: verbindung)
    zustand = sz.laufzeit.als_dict()

    async def scheitert(*_, **__) -> None:
        raise RuntimeError("Start gescheitert")

    with monkeypatch.context() as einmal:
        einmal.setattr(Laufzeit, "starten", scheitert)
        assert await sz.neu_starten(zustand) is None

    # Zweimal „Einrichten“ zugleich: Während der Rücknahme entsteht keine zweite Laufzeit.
    felder = {"heizkreis": HEIZKREIS, "raeume": ["sensor.wohnzimmer"], "wetter": "weather.home"}
    erste, zweite = await asyncio.gather(
        sz.verwaltung.einrichten(sz.eintrag, felder),
        sz.verwaltung.einrichten(sz.eintrag, dict(felder)),
        return_exceptions=True,
    )

    assert verbindung.geschrieben[0] == (BETRIEBSWAHL, "2")
    assert isinstance(zweite, ValueError), (erste, zweite)
    assert sz.laufzeit.konfig is erste
    assert sz.laufzeit.konfig["modus"] == "beobachten"
