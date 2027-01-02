"""Ein Modul am Bus antwortet nicht mehr, die Steuerung und die übrigen Module schon."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

KESSEL = "/1/60/0/0/7/0"
KESSEL_SOLL = "/1/60/0/1/7/0"
KREIS = "/1/61/0/1/1/0"


@pytest.fixture
def uhr(monkeypatch):
    """Die Uhr der Bewertung, in Sekunden gestellt."""
    from custom_components.heatnexus.client import modulstille

    stand = SimpleNamespace(jetzt=1000.0)
    monkeypatch.setattr(modulstille, "time", SimpleNamespace(monotonic=lambda: stand.jetzt))
    return stand


@pytest.fixture
def anlage(hass):
    """Ein Client mit Kessel (Knoten 60) und Heizkreis (Knoten 61); `status` je Knoten stellt den Ausfall nach."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    c = WindhagerHttpClient("192.0.2.10", "geheim")
    c.neuron_by_node = {"60": "0000ABCD1234", "61": "0000ABCD5678"}
    c.status, c.gefragt = {}, []

    async def get(url, semaphore=None, frist=None):
        if "/datapoint" not in url:
            return [], 200
        oid = url.split("/datapoint")[1].split("?")[0]
        c.gefragt.append(oid)
        status = c.status.get(oid.split("/")[2], 200)
        return ({"value": "42"}, 200) if status == 200 else (None, status)

    c._get = get
    c.oids = {KESSEL, KESSEL_SOLL, KREIS}
    c.poll_oids = set(c.oids)
    c.poll_class = dict.fromkeys(c.oids, "fast")
    c.devices = [
        {"id": "a", "oid": KESSEL, "type": "sensor", "device_name": "BioWIN"},
        {"id": "b", "oid": KESSEL_SOLL, "type": "sensor", "device_name": "BioWIN"},
        {"id": "c", "oid": KREIS, "type": "sensor", "device_name": "EG"},
    ]
    return c


async def _durchlaeufe(c, uhr, anzahl: int, abstand: float = 400.0) -> dict:
    for _ in range(anzahl):
        daten = await c.fetch_all()
        uhr.jetzt += abstand
    return daten


@pytest.mark.parametrize("status", [504, 404])
async def test_ein_modul_verstummt_und_kehrt_zurueck(anlage, uhr, status):
    """Nach drei Durchläufen und 15 Minuten sind seine Werte leer, mit der Rückkehr sind alle da."""
    await _durchlaeufe(anlage, uhr, 1)
    anlage.status["60"] = status
    daten = await _durchlaeufe(anlage, uhr, 3)
    assert daten["oids"][KESSEL] == "42" and not daten["stumme_module"]

    daten = await _durchlaeufe(anlage, uhr, 1)
    assert daten["oids"] == {KESSEL: None, KESSEL_SOLL: None, KREIS: "42"}
    assert daten["stumme_module"] == {"60": "BioWIN"}
    assert anlage.modul_stumm(KESSEL) and not anlage.modul_stumm(KREIS)
    assert not anlage._abgemeldet

    anlage.status.clear()
    daten = await _durchlaeufe(anlage, uhr, 2)
    assert set(daten["oids"].values()) == {"42"} and not daten["stumme_module"]


async def test_nach_der_rueckkehr_gilt_jeder_wert_erst_neu_gelesen(anlage, uhr):
    """Der Durchlauf, der das Modul wiederfindet, liest nur eine Adresse; die andere ist noch alt."""
    anlage.poll_class = {KESSEL: "fast", KESSEL_SOLL: "slow", KREIS: "fast"}
    await _durchlaeufe(anlage, uhr, 1)
    anlage.status["60"] = 504
    await _durchlaeufe(anlage, uhr, 6)
    anlage.status.clear()
    werte = (await _durchlaeufe(anlage, uhr, 1))["oids"]
    assert sorted(map(str, (werte[KESSEL], werte[KESSEL_SOLL]))) == ["42", "None"]
    assert not anlage.modul_stumm(KESSEL_SOLL)
    assert set((await _durchlaeufe(anlage, uhr, 1))["oids"].values()) == {"42"}


async def test_eine_einzelne_gestoerte_adresse_macht_kein_modul_stumm(anlage, uhr):
    """Wird in den schnellen Durchläufen nur sie gefragt, liefert eine zweite Adresse den Gegenbeweis."""
    await _durchlaeufe(anlage, uhr, 1)
    anlage.poll_class = {KESSEL: "fast", KESSEL_SOLL: "slow", KREIS: "fast"}
    lesen = anlage._get

    async def get(url, semaphore=None, frist=None):
        return (None, 504) if KESSEL in url else await lesen(url, semaphore, frist)

    anlage._get = get
    for _ in range(8):
        assert not (await _durchlaeufe(anlage, uhr, 1))["stumme_module"]


async def test_nur_das_schweigende_modul_faellig_ist_kein_totalausfall(anlage, uhr):
    """Ein anderes Modul dient als Gegenprobe, auch wenn sonst keine Anfrage ansteht."""
    await _durchlaeufe(anlage, uhr, 1)
    anlage.poll_class = {KESSEL: "fast", KESSEL_SOLL: "fast", KREIS: "slow"}
    anlage.status["60"] = 504

    async def vor_den_werten(tick, begonnen, budget):
        return False, None

    anlage._vor_den_werten = vor_den_werten
    assert (await _durchlaeufe(anlage, uhr, 4))["stumme_module"] == {"60": "BioWIN"}


async def test_ein_haengendes_modul_ist_kein_totalausfall(anlage, uhr, monkeypatch):
    """Kommt auf keine Anfrage etwas zurück, entscheidet dieselbe Gegenprobe."""
    await _durchlaeufe(anlage, uhr, 1)
    anlage.poll_class = {KESSEL: "fast", KESSEL_SOLL: "fast", KREIS: "slow"}
    lesen = anlage._block_lesen

    async def block_lesen(block, ende, erster):
        return (
            await lesen([oid for oid in block if "/60/" not in oid], ende, erster)
            if KREIS in block
            else []
        )

    monkeypatch.setattr(anlage, "_block_lesen", block_lesen)
    assert (await _durchlaeufe(anlage, uhr, 4))["stumme_module"] == {"60": "BioWIN"}


async def test_wartende_anfragen_zaehlen_nicht_als_erfolglos(anlage, uhr):
    """Bricht die Zeit ab, waren nur so viele Adressen unterwegs, wie gleichzeitig gefragt werden."""
    hinten = [f"/1/62/0/1/{n}/0" for n in range(6)]
    anlage.oids |= set(hinten)
    anlage.poll_oids |= set(hinten)

    async def block_lesen(block, ende, erster):
        return [(KESSEL, "42")]

    anlage._block_lesen = block_lesen
    await anlage._lese_faellige({KESSEL, KESSEL_SOLL, KREIS, *hinten})
    assert len(anlage._erfolglos) == 3


def test_beim_wechsel_des_lesewegs_zieht_die_stille_um(uhr):
    from custom_components.heatnexus.client.modulstille import Modulstille

    stille = Modulstille()
    for _ in range(4):
        stille.durchlauf([("60", True)])
        uhr.jetzt += 400
    stille.nur_diese({("60", False)})
    assert stille.stumm(("60", False))
    stille.antwort(("60", False))
    stille.nur_diese({("60", False)})
    assert not stille.stumme_knoten()


async def test_der_alarmcode_der_steuerung_bleibt(anlage, uhr, monkeypatch):
    """Er kommt aus dem Störspeicher der Steuerung, nicht vom Modul."""
    code = "/1/60/0/2/0/0"
    anlage.status["60"] = 504
    monkeypatch.setattr(anlage, "_alarmcodes", lambda speicher: {code: "171"})
    monkeypatch.setattr(type(anlage), "_aus_stoerspeicher", frozenset({code}))
    daten = await _durchlaeufe(anlage, uhr, 4)
    assert daten["stumme_module"] and daten["oids"][code] == "171"
    assert not anlage.wert_ungueltig(code)


async def test_kurzer_ausfall_aendert_nichts(anlage, uhr):
    """Viele Durchläufe in kurzer Zeit genügen nicht, ebenso wenig zwei nach langer Zeit."""
    await _durchlaeufe(anlage, uhr, 1)
    anlage.status["60"] = 504
    assert (await _durchlaeufe(anlage, uhr, 20, abstand=30))["oids"][KESSEL] == "42"

    anlage.status.clear()
    await _durchlaeufe(anlage, uhr, 1)
    anlage.status["60"] = 504
    daten = await _durchlaeufe(anlage, uhr, 2, abstand=3600)
    assert daten["oids"][KESSEL] == "42"


async def test_eine_einzelne_abgelehnte_adresse_wird_weiter_abgemeldet(anlage, uhr):
    """Antwortet das Modul sonst, betrifft die Ablehnung nur diese Adresse."""
    lesen = anlage._get

    async def get(url, semaphore=None, frist=None):
        if KESSEL_SOLL in url:
            return None, 404
        return await lesen(url, semaphore, frist)

    anlage._get = get
    await _durchlaeufe(anlage, uhr, 4)
    assert anlage._abgemeldet == {KESSEL_SOLL}
    assert not anlage.modul_stumm(KESSEL)


async def test_ein_stummes_modul_wird_nur_mit_einer_adresse_gefragt(anlage, uhr):
    """Reihum, damit eine dauerhaft abgelehnte Adresse die Rückkehr nicht verdeckt."""
    anlage.status["60"] = 504
    await _durchlaeufe(anlage, uhr, 4)
    runden = []
    for _ in range(2):
        anlage.gefragt.clear()
        await anlage.fetch_all()
        runden.append([oid for oid in anlage.gefragt if oid != KREIS])
    assert sorted(map(len, runden)) == [1, 1]
    assert runden[0] != runden[1]


async def test_nur_stumme_module_faellig_ist_kein_totalausfall(anlage, uhr):
    from custom_components.heatnexus.exceptions import CannotConnect

    anlage.status["60"] = 504
    await _durchlaeufe(anlage, uhr, 4)
    anlage.poll_class = {KESSEL: "fast", KESSEL_SOLL: "fast", KREIS: "slow"}
    anlage._tick = 1
    assert (await anlage.fetch_all())["stumme_module"] == {"60": "BioWIN"}

    # Schweigt danach auch das andere Modul, ist es wieder ein Totalausfall.
    anlage.status["61"] = 504
    anlage._tick = 0
    with pytest.raises(CannotConnect):
        await anlage.fetch_all()


async def test_ein_totalausfall_zaehlt_keinem_modul(anlage, uhr):
    """Nach der Rückkehr der Steuerung gilt sonst sofort ein Modul als stumm, das nur noch nicht dran war."""
    from custom_components.heatnexus.exceptions import WindhagerError

    anlage.status = {"60": 504, "61": 504}
    for _ in range(5):
        with pytest.raises(WindhagerError):
            await _durchlaeufe(anlage, uhr, 1)
        uhr.jetzt += 400
    assert not anlage._stille.offene_knoten()


async def test_ueber_modbus_gelesene_adressen_bleiben_gueltig(anlage, uhr, monkeypatch):
    """Antwortet das Modul über Modbus, gelten nur seine Adressen ohne Register als stumm."""
    anlage.status["60"] = 504
    anlage.modbus = True

    async def modbus_lesen(oid):
        return "55" if oid == KESSEL else anlage.MODBUS_REST

    monkeypatch.setattr(anlage, "_modbus_lesen", modbus_lesen)
    monkeypatch.setattr(anlage, "modbus_gelesen", lambda oids: {o for o in oids if o == KESSEL})
    daten = await _durchlaeufe(anlage, uhr, 4)
    assert daten["oids"] == {KESSEL: "55", KREIS: "42"}
    assert anlage.modul_stumm(KESSEL_SOLL) and not anlage.modul_stumm(KESSEL)


async def test_ein_stummes_modul_nimmt_nichts_an(anlage, uhr):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    anlage.status["60"] = 504
    await _durchlaeufe(anlage, uhr, 4)
    for schreiben in (anlage.update(KESSEL_SOLL, "60"), anlage.write_object(KESSEL_SOLL, {})):
        with pytest.raises(WindhagerWriteError) as fehler:
            await schreiben
        assert fehler.value.translation_key == "modul_stumm"
        assert fehler.value.translation_placeholders["modul"] == "BioWIN"


async def test_ein_zurueckgekehrtes_modul_nimmt_sofort_wieder_an(anlage, uhr, monkeypatch):
    """Vor der Absage wird einmal nachgelesen, sonst wartet das Schreiben auf den nächsten Durchlauf."""
    anlage.status["60"] = 504
    await _durchlaeufe(anlage, uhr, 4)
    anlage.status.clear()
    await anlage._stummes_modul_sperrt(KESSEL_SOLL)
    assert not anlage.modul_stumm(KESSEL_SOLL)


async def test_ein_schweigendes_modul_behaelt_beim_einlesen_seine_datenpunkte(anlage, uhr):
    """Fehlt es in `/1`, bleibt der bekannte Stand; antwortete es zuletzt, ist es ausgebaut."""
    vorher = {"struktur": ["60", "60/0/14", "61", "61/0/25"]}
    anlage._struktur = ["61", "61/0/25"]
    assert not anlage._stummes_modul_entfallen(vorher)
    anlage.status["60"] = 404
    await _durchlaeufe(anlage, uhr, 1)
    assert anlage._stummes_modul_entfallen(vorher)
    assert not anlage._stummes_modul_entfallen(None)


# ---------------------------------------------------------------------------
# Entitäten
# ---------------------------------------------------------------------------


def _koordinator(stumm: set[str], **daten):
    client = SimpleNamespace(wert_ungueltig=lambda oid: oid.split("/")[2] in stumm)
    return SimpleNamespace(client=client, data=daten, last_update_success=True)


def _beschreibung(**felder) -> dict:
    return {"id": "x", "oid": KESSEL, "name": "X", "device_id": "g", "device_name": "G"} | felder


def _verfuegbar(klasse, koordinator, beschreibung: dict) -> bool:
    entitaet = klasse.__new__(klasse)
    entitaet.coordinator = koordinator
    entitaet._descriptor = beschreibung
    entitaet._oid = beschreibung["oid"]
    entitaet._alter_zustand = None
    return entitaet.available


def test_eine_entitaet_aus_zwei_modulen_braucht_beide():
    from custom_components.heatnexus.entity import WindhagerEntity

    d = _beschreibung(bezugs_oid=KREIS)
    werte = {KESSEL: "1", KREIS: "2"}
    assert _verfuegbar(WindhagerEntity, _koordinator(set(), oids=werte), d)
    assert not _verfuegbar(WindhagerEntity, _koordinator({"60"}, oids=werte), d)
    assert not _verfuegbar(WindhagerEntity, _koordinator({"61"}, oids=werte), d)


def test_eine_taste_ohne_eigenen_wert_ist_am_stummen_modul_nicht_verfuegbar():
    from custom_components.heatnexus.button import WindhagerButton

    for stumm, erwartet in ((set(), True), ({"60"}, False)):
        assert (
            _verfuegbar(WindhagerButton, _koordinator(stumm, oids={}), _beschreibung()) is erwartet
        )


@pytest.mark.parametrize(("roh", "verfuegbar"), [("", False), ("BIO 03E171", True)])
def test_eine_anliegende_meldung_bleibt_sichtbar(roh, verfuegbar):
    """Die Meldung führt die Steuerung; ohne Meldung ist „keine Störung“ nicht belegt."""
    from custom_components.heatnexus.entity import MeldungsQuelle

    quelle = MeldungsQuelle.__new__(MeldungsQuelle)
    quelle.coordinator = _koordinator({"60"}, status={"60": roh})
    quelle._descriptor, quelle._sprache, quelle._node_id = {}, "de", "60"
    quelle._roh_zuletzt, quelle._meldungen_zuletzt = None, []
    assert quelle.available is verfuegbar


def test_der_anlagenzustand_nennt_das_modul():
    from custom_components.heatnexus.sensor.anlagenzustand import ermitteln

    daten = {"status": {"61": ""}, "oids": {}, "stumme_module": {"60": "BioWIN"}}
    zustand, _, attribute = ermitteln(daten, [], True)
    assert zustand == "modul_stumm" and attribute["stumme_module"] == ["BioWIN"]
    zustand, _, attribute = ermitteln(daten | {"status": {"61": "BIO 03E171"}}, [], True)
    assert zustand == "fehler" and attribute["stumme_module"] == ["BioWIN"]


def test_die_eigene_meldung_der_steuerung_ersetzt_den_hinweis():
    from custom_components.heatnexus.error_texts import busausfall_gemeldet

    assert not busausfall_gemeldet({"status": {"60": "BIO 03E186"}})
    assert busausfall_gemeldet({"status": {"60": "MES 03A186"}})
    assert busausfall_gemeldet({"stoerspeicher": [{"aktiv": True, "symbol": "A", "code": 186}]})
    assert not busausfall_gemeldet(
        {"stoerspeicher": [{"aktiv": False, "symbol": "A", "code": 186}]}
    )


def test_der_hinweis_kommt_und_geht(hass):
    """Er nennt Anlage und Module; mit AL 186 meldet die Steuerung den Ausfall selbst."""
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.coordinator import WindhagerDataUpdateCoordinator

    k = WindhagerDataUpdateCoordinator.__new__(WindhagerDataUpdateCoordinator)
    k.hass, k.host, k.label = hass, "192.0.2.10", "Haus"
    k.config_entry = SimpleNamespace(entry_id="e1")
    stumm = {"stumme_module": {"60": "BioWIN", "61": "EG"}}

    def hinweise() -> list:
        return [i for i in ir.async_get(hass).issues.values() if i.translation_key == "modul_stumm"]

    k._stumme_module_melden(stumm)
    assert hinweise()[0].translation_placeholders == {"anlage": "Haus", "module": "BioWIN, EG"}
    k._stumme_module_melden(stumm | {"status": {"1": "MES 03A186"}})
    assert not hinweise()
    k._stumme_module_melden(stumm)
    k._stumme_module_melden({"stumme_module": {}})
    assert not hinweise()
