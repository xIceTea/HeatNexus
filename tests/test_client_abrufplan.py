"""Was wann gelesen wird – der Abrufplan des Clients.

Nicht jeder Wert ändert sich im selben Takt. Die Kesseltemperatur gehört alle
30 s abgefragt, „Betriebsstunden gesamt" nicht; ein standardmäßig
deaktivierter Fachparameter gar nicht, solange ihn niemand einschaltet. Diese
Einstufung entscheidet über die Last auf der Steuerung – bei zwei Anlagen
waren es einmal 8900 Anfragen je Stunde.

Alles hier kommt ohne Netz aus: geprüft wird die Rechnung, nicht die Leitung.
"""

from __future__ import annotations

import time

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def client_module():
    from custom_components.heatnexus import client

    return client


@pytest.fixture
def client(client_module):
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")
    c.neuron_by_node = {"60": "0000ABCD1234", "15": "0000ABCD5678"}

    # Ohne Anlage im Netz: Jeder Zugriff, den ein Test nicht selbst vorgibt,
    # läuft ins Leere statt in eine echte Verbindung.
    async def ohne_anlage(url, semaphore=None, frist=None):
        return None, 599

    c._get = ohne_anlage
    return c


# ---------------------------------------------------------------------------
# Poll-Klasse: was der Wert *ist*, nicht wo er steht
# ---------------------------------------------------------------------------
def test_ein_zaehlerstand_wird_traege_gelesen(client_module):
    beschreibung = {"name": "Betriebsstunden gesamt", "state_class": "total_increasing"}
    assert client_module.WindhagerHttpClient._poll_klasse(beschreibung) == "slow"


def test_eine_arbeitseinheit_wird_traege_gelesen(client_module):
    """Kilowattstunden bewegen sich in Stunden, nicht in Sekunden."""
    assert client_module.WindhagerHttpClient._poll_klasse({"unit": "kWh"}) == "slow"


async def test_systemuhr_und_systemdatum_werden_nicht_von_selbst_angelegt(client):
    """Einstellwerte, die man einmal im Leben anfasst.

    Standardmäßig angelegt füllten sie die Entitätsliste und kosteten in jedem
    Durchlauf eine Anfrage an eine Anlage, die knapp zwei Sekunden je Anfrage
    braucht. Wer sie braucht, schaltet sie einzeln ein.
    """
    client.oids = {"/1/15/0/2/70/0", "/1/15/0/2/72/0"}
    client.menu_meta = {
        "/1/15/0/2/70/0": {"writeProt": False, "value": "24.12.2026"},
        "/1/15/0/2/72/0": {"writeProt": False, "value": "06:30"},
    }
    client.devices = [
        {"oid": oid, "name": name, "type": "auto", "level": "operate"}
        for oid, name in (("/1/15/0/2/70/0", "Datum"), ("/1/15/0/2/72/0", "Uhrzeit"))
    ]

    await client._apply_metadata()

    assert {d["type"] for d in client.devices} == {"date", "time"}
    assert all(d["enabled_default"] is False for d in client.devices)


async def test_auch_die_schreibgeschuetzte_systemuhr_bleibt_aus(client):
    """Schreibgeschützt wird sie als Text gelesen – die Auswahl gilt trotzdem."""
    client.oids = {"/1/15/0/2/70/0", "/1/15/0/2/72/0"}
    client.menu_meta = {
        "/1/15/0/2/70/0": {"writeProt": True, "value": "24.12.2026"},
        "/1/15/0/2/72/0": {"writeProt": True, "value": "06:30"},
    }
    client.devices = [
        {"oid": oid, "name": name, "type": "auto", "level": "operate"}
        for oid, name in (("/1/15/0/2/70/0", "Datum"), ("/1/15/0/2/72/0", "Uhrzeit"))
    ]

    await client._apply_metadata()

    assert {d["type"] for d in client.devices} == {"string_sensor"}
    assert all(d["enabled_default"] is False for d in client.devices)


async def test_ein_betriebswert_mit_datum_bleibt_an(client):
    """Nur die Systemuhr wird ausgeblendet, nicht jedes Feld mit Datum darin.

    „Urlaubsprogramm bis" und die Zirkulationszeiten sind Betriebswerte: Wer
    sie einstellt, will sie danach auch sehen.
    """
    client.oids = {"/1/15/0/3/78/0", "/1/15/0/5/70/0", "/1/15/0/0/7/0"}
    client.menu_meta = {
        "/1/15/0/3/78/0": {"writeProt": False, "value": "24.12.2026"},
        "/1/15/0/5/70/0": {"writeProt": False, "value": "06:30"},
        "/1/15/0/0/7/0": {"writeProt": True, "unit": "°C", "value": "45.7"},
    }
    client.devices = [
        {"oid": oid, "name": name, "type": "auto", "level": "operate"}
        for oid, name in (
            ("/1/15/0/3/78/0", "Urlaubsprogramm bis Datum"),
            ("/1/15/0/5/70/0", "WW-Zirkulation Einschaltzeit"),
            ("/1/15/0/0/7/0", "Kesseltemperatur Ist"),
        )
    ]

    await client._apply_metadata()

    assert all(d.get("enabled_default", True) is True for d in client.devices)


async def test_wer_die_systemzeit_will_bekommt_sie(client_module):
    """Ein Haken bei der Einrichtung statt beide Entitäten einzeln einschalten."""
    client = client_module.WindhagerHttpClient("192.0.2.10", "geheim", zeitwerte=True)
    client.neuron_by_node = {"15": "0000ABCD5678"}
    client.oids = {"/1/15/0/2/70/0", "/1/15/0/2/72/0"}
    client.menu_meta = {
        "/1/15/0/2/70/0": {"writeProt": False, "value": "24.12.2026"},
        "/1/15/0/2/72/0": {"writeProt": False, "value": "06:30"},
    }
    client.devices = [
        {"oid": oid, "name": name, "type": "auto", "level": "operate"}
        for oid, name in (("/1/15/0/2/70/0", "Datum"), ("/1/15/0/2/72/0", "Uhrzeit"))
    ]

    await client._apply_metadata()

    assert all(d["enabled_default"] is True for d in client.devices)


def test_ein_abgewaehlter_fachparameter_wird_traege_gelesen(client_module):
    """Er ändert sich nur, wenn ihn jemand ändert."""
    beschreibung = {"name": "Kesselsolltemperatur Minimum", "enabled_default": False}
    assert client_module.WindhagerHttpClient._poll_klasse(beschreibung) == "slow"


@pytest.mark.parametrize(
    "name",
    [
        "Energiezähler Wärmepumpe Wirkleistung",
        "Energiezähler PV-Überschuss Wirkleistung",
        "Aktuelle Leistungsaufnahme",
    ],
)
def test_eine_leistung_wird_schnell_gelesen(client_module, name):
    """Eine Leistung ist ein Augenblickswert, auch wenn ihr Name einen Zähler nennt."""
    beschreibung = {"type": "sensor", "name": name, "unit": "kW", "device_class": "power"}
    assert client_module.WindhagerHttpClient._poll_klasse(beschreibung) == "fast"


def test_eine_abgewaehlte_leistung_bleibt_traege(client_module):
    beschreibung = {
        "type": "sensor",
        "name": "Leistung Heizen",
        "unit": "kW",
        "device_class": "power",
        "enabled_default": False,
    }
    assert client_module.WindhagerHttpClient._poll_klasse(beschreibung) == "slow"


def test_eine_temperatur_wird_schnell_gelesen(client_module):
    assert client_module.WindhagerHttpClient._poll_klasse({"type": "temperature"}) == "fast"


@pytest.mark.parametrize(
    ("name", "name_de", "takt"),
    [
        ("Heating circuit pump", "Heizkreispumpe", "fast"),
        ("Operating phase", "Betriebsphase", "fast"),
        ("Burner starts", "Brennerstarts", "slow"),
    ],
)
def test_ein_englischer_name_laeuft_im_takt_des_deutschen(client_module, name, name_de, takt):
    klasse = client_module.WindhagerHttpClient._poll_klasse
    assert klasse({"name": name_de}) == takt
    assert klasse({"name": name, "name_de": name_de}) == takt


async def test_die_englische_systemuhr_bleibt_ebenfalls_aus(client):
    """Erkannt wird sie am deutschen Namen, nicht an „Date" und „Time"."""
    client.oids = {"/1/15/0/2/70/0", "/1/15/0/2/72/0"}
    client.menu_meta = {
        "/1/15/0/2/70/0": {"writeProt": False, "value": "24.12.2026"},
        "/1/15/0/2/72/0": {"writeProt": False, "value": "06:30"},
    }
    client.devices = [
        {"oid": oid, "name": name, "name_de": name_de, "type": "auto", "level": "operate"}
        for oid, name, name_de in (
            ("/1/15/0/2/70/0", "Date", "Datum"),
            ("/1/15/0/2/72/0", "Time", "Uhrzeit"),
        )
    ]

    await client._apply_metadata()

    assert all(d["enabled_default"] is False for d in client.devices)


def test_im_zweifel_bleibt_es_beim_mittleren_takt(client_module):
    """Lieber einmal zu oft gelesen als eine Anzeige, die nachhinkt."""
    assert client_module.WindhagerHttpClient._poll_klasse({"name": "Rätsel"}) == "normal"


# ---------------------------------------------------------------------------
# Poll-Menge
# ---------------------------------------------------------------------------
def test_abgewaehlte_entitaeten_kosten_keinen_abruf(client):
    """Sie melden ihre OID erst an, wenn der Nutzer sie in HA einschaltet."""
    client.devices = [
        {"oid": "/1/60/0/0/7/0", "name": "Kesseltemperatur Ist", "type": "temperature"},
        {"oid": "/1/60/0/9/31/0", "name": "Mindestlaufzeit", "enabled_default": False},
    ]
    client._compute_poll_oids()
    assert client.poll_oids == {"/1/60/0/0/7/0"}
    # Die Klasse steht trotzdem bereit – sonst fehlte sie beim Anmelden.
    assert client.poll_class["/1/60/0/9/31/0"] == "slow"


def _abgeschaltet_ab_werk_an(client):
    client.devices = [
        {"id": "A-0-7", "oid": "/1/60/0/0/7/0", "name": "Kesseltemperatur Ist"},
        {"id": "A-43-34", "oid": "/1/60/0/43/34/0", "name": "Sonde 1"},
    ]
    client.abgeschaltet = {"A-43-34"}
    client._compute_poll_oids()


def test_eine_abgeschaltete_entitaet_kostet_keinen_abruf(client):
    """Auch wenn sie ab Werk eingeschaltet ist: Wer sie abschaltet, will die Anfrage sparen."""
    _abgeschaltet_ab_werk_an(client)
    assert client.poll_oids == {"/1/60/0/0/7/0"}


def test_eine_geteilte_adresse_bleibt_fuer_die_eingeschaltete_entitaet(client):
    client.devices = [
        {"id": "Z", "oid": "/1/60/0/2/80/0", "name": "Brennerstarts"},
        {"id": "Z-heute", "oid": "/1/60/0/2/80/0", "name": "Brennerstarts heute"},
    ]
    client.abgeschaltet = {"Z-heute"}
    client._compute_poll_oids()
    assert client.poll_oids == {"/1/60/0/2/80/0"}


def _mit_leser(client):
    client.interne_leser = (lambda beschreibungen: ["/1/60/0/43/34/0"],)


def test_ein_interner_leser_steht_vor_dem_ersten_abruf_im_plan(client):
    """Anlagenzustand und Prüfungen lesen Werte, deren Entität abgeschaltet sein kann."""
    _mit_leser(client)
    _abgeschaltet_ab_werk_an(client)
    assert "/1/60/0/43/34/0" in client.poll_oids
    assert client._ruhend == set()


def test_abschalten_im_betrieb_laesst_dem_internen_leser_seinen_wert(client):
    """Fällt die Adresse aus dem Plan, löscht der Abruf ihren letzten Wert; ein Leser braucht ihn."""
    _mit_leser(client)
    client.devices = [{"id": "A-43-34", "oid": "/1/60/0/43/34/0", "name": "Sonde 1"}]
    client._compute_poll_oids()
    client.entitaet_abgeschaltet("A-43-34")
    assert client.abrufplan == {"/1/60/0/43/34/0"}


def test_abschalten_waehrend_des_einlesens_wartet_auf_dessen_ende(client):
    """Die Deskriptoren sind dann halb gebaut; ein Plan daraus verlöre Werte."""
    client.devices = [
        {"id": "A-0-7", "oid": "/1/60/0/0/7/0", "name": "Kesseltemperatur Ist"},
        {"id": "A-43-34", "oid": "/1/60/0/43/34/0", "name": "Sonde 1"},
    ]
    client._compute_poll_oids()
    client._geraete_waehrend_einlesen = list(client.devices)
    client.devices = []
    client.entitaet_abgeschaltet("A-43-34")
    assert client.abrufplan == {"/1/60/0/0/7/0", "/1/60/0/43/34/0"}
    client.devices = list(client._geraete_waehrend_einlesen)
    client._geraete_waehrend_einlesen = None
    assert client.abrufplan == {"/1/60/0/0/7/0"}


def test_ein_interner_leser_fragt_keine_unbekannte_adresse_an(client):
    _mit_leser(client)
    client.oids = {"/1/60/0/0/7/0"}
    _abgeschaltet_ab_werk_an(client)
    assert client.poll_oids == {"/1/60/0/0/7/0"}


def test_abschalten_im_laufenden_betrieb_nimmt_die_adresse_heraus(client):
    client.devices = [{"id": "A-43-34", "oid": "/1/60/0/43/34/0", "name": "Sonde 1"}]
    client._compute_poll_oids()
    client.entitaet_abgeschaltet("A-43-34")
    assert client.abrufplan == set()


def _versionen_eines_moduls(client, objekt: bool) -> None:
    from custom_components.heatnexus import INTERNE_LESER

    client.interne_leser = INTERNE_LESER
    client.devices = [
        {"id": f"A-4-{mn}", "oid": f"/1/60/0/4/{mn}/0", "type": "string_sensor", "objekt": objekt}
        for mn in (92, 93)
    ]
    client._compute_poll_oids()


def test_versionen_aus_dem_objektendpunkt_stehen_nicht_im_abruf(client):
    """Der Objektendpunkt liest sie beim Start und einmal am Tag; `lookup` brächte keinen Wert."""
    _versionen_eines_moduls(client, objekt=True)
    assert client.abrufplan == set()


def test_versionen_im_abruf_werden_nur_einmal_am_tag_gelesen(client):
    _versionen_eines_moduls(client, objekt=False)
    client.update_interval = 60
    versionen = {"/1/60/0/4/92/0", "/1/60/0/4/93/0"}
    assert client.abrufplan == versionen
    assert {client.abrufklasse(oid) for oid in versionen} == {"taeglich"}
    assert client._takte()["taeglich"] == 1440
    assert client._faellig(0) == versionen
    assert not any(client._faellig(tick) for tick in range(1, 1440))
    assert client._faellig(1440) == versionen
    # Zwei Adressen einmal am Tag kosten je Durchlauf fast nichts.
    werte = client.abrufumfang()["je_geraet"]
    assert sum(z["anfragen_je_durchlauf"] for z in werte) < 0.01


def _thermostat_mit_sensor(client) -> None:
    client.devices = [
        {"type": "climate", "id": "HK", "prefix": "/1/15/0"},
        {"type": "temperature", "id": "RT", "oid": "/1/15/0/0/1/0", "name": "Raumtemperatur"},
    ]


def test_ein_abgeschalteter_thermostat_liest_seine_adressen_nicht(client):
    _thermostat_mit_sensor(client)
    client.abgeschaltet = {"HK"}
    client._compute_poll_oids()
    # Die eingeschaltete Raumtemperatur bleibt, ebenso was ein anderer Leser anmeldet.
    assert client.abrufplan == {"/1/15/0/0/1/0"}
    client.register_poll_oid("/1/15/0/1/1/0", "befund")
    assert client.abrufplan == {"/1/15/0/0/1/0", "/1/15/0/1/1/0"}
    assert client.abrufklasse("/1/15/0/1/1/0") == "befund"


def test_ein_im_betrieb_abgeschalteter_thermostat_verlaesst_den_plan(client):
    _thermostat_mit_sensor(client)
    client._compute_poll_oids()
    assert len(client.abrufplan) == 6
    client.entitaet_abgeschaltet("HK")
    assert client.abrufplan == {"/1/15/0/0/1/0"}


def test_die_integration_meldet_ihre_internen_leser_an():
    """Geräteinfo, Anlagenzustand und Zirkulationsprüfung lesen vor dem ersten Abruf mit."""
    from custom_components.heatnexus import INTERNE_LESER

    beschreibungen = [
        {"oid": "/1/60/0/4/92/0", "type": "string_sensor"},
        {"oid": "/1/60/0/2/59/0", "type": "enum_sensor", "fct_type": 25},
        {"oid": "/1/15/0/5/65/0", "type": "time_program"},
    ]
    gelesen = {oid for leser in INTERNE_LESER for oid in leser(beschreibungen)}
    assert {"/1/60/0/4/92/0", "/1/60/0/2/59/0", "/1/60/0/9/75/0", "/1/15/0/5/6/0"} <= gelesen


def test_das_ferienende_bleibt_ohne_entitaet_im_plan(client):
    """Die Betriebswahl beendet ein Ferienprogramm nur, wenn `3/78` gelesen ist."""
    from custom_components.heatnexus import INTERNE_LESER

    client.interne_leser = INTERNE_LESER
    client.devices = [
        {"type": "climate", "id": "HK", "prefix": "/1/15/0", "ferien_ende": "01.01.2000"},
        {"type": "select", "id": "WW", "oid": "/1/15/1/3/50/0", "ferien_ende": "01.01.2000"},
        {"type": "sensor", "id": "U1", "oid": "/1/15/0/3/78/0"},
        {"type": "sensor", "id": "U2", "oid": "/1/15/1/3/78/0"},
    ]
    client.oids = {"/1/15/0/3/78/0", "/1/15/1/3/78/0", "/1/15/1/3/50/0"}
    client._compute_poll_oids()
    for kennung in ("U1", "U2", "WW"):
        client.entitaet_abgeschaltet(kennung)
    assert {"/1/15/0/3/78/0", "/1/15/1/3/78/0"} <= client.abrufplan


def test_ein_thermostat_zieht_seine_hilfswerte_mit(client):
    """Ohne sie zeigte die Klimakarte Soll- und Istwert nicht an."""
    client.devices = [{"type": "climate", "prefix": "/1/15/0"}]
    client._compute_poll_oids()
    assert client.poll_oids == set(client.climate_oids("/1/15/0"))
    # Das Thermostat ist das Bedienelement der Anlage und darf nicht nachhinken.
    assert set(client.poll_class.values()) == {"fast"}


def test_zeitprogramme_laufen_nicht_ueber_den_abruf(client):
    """Sie kommen über den object-Endpunkt, nicht über lookup."""
    client.devices = [{"oid": "/1/15/0/5/64/0", "name": "WW-Programm", "type": "time_program"}]
    client._compute_poll_oids()
    assert client.poll_oids == set()
    assert len(client.time_programs) == 1


async def test_neu_hinzugekommene_zeitprogramme_werden_sofort_gelesen(client, monkeypatch):
    """Zeitprogramme entstehen erst im Vollabzug, also nach dem ersten Durchlauf.

    Sie laufen im trägen Takt mit. Ohne den Vorgriff blieben sie bis zum
    nächsten trägen Durchlauf – bei 30 s Intervall eine Viertelstunde – ohne
    Wert und damit in Home Assistant nicht verfügbar.
    """
    programm = [{"weekdays": ["Mo"], "switchPoints": [{"time": "06:00", "value": 21}]}]
    abrufe = []

    async def fetch_object(oid):
        abrufe.append(oid)
        return {"value": programm}, 200

    monkeypatch.setattr(client, "fetch_object", fetch_object)
    client.oids = set()
    client._tick = 3  # kein träger Durchlauf
    client.time_programs = [{"oid": "/1/15/0/5/64/0", "type": "time_program"}]

    daten = await client.fetch_all()

    assert abrufe == ["/1/15/0/5/64/0"]
    assert daten["objects"] == {"/1/15/0/5/64/0": programm}


async def test_leere_objektantwort_wird_kein_text(client, monkeypatch):
    """Antwortet die Anlage mit einem leeren Wert, entsteht kein Textsensor.

    Als Text geführt stünde dort der Zustand „None"; die Entität soll
    stattdessen leer bleiben, bis ein Wert kommt.
    """

    async def fetch_object(oid):
        return {"value": None}, 200

    monkeypatch.setattr(client, "fetch_object", fetch_object)
    client.oids = set()
    client._tick = 3
    client.objekt_texte = [{"oid": "/1/15/0/3/61/0", "type": "string_sensor", "objekt": True}]

    daten = await client.fetch_all()

    assert "/1/15/0/3/61/0" not in daten["oids"]


@pytest.mark.parametrize("leer", ["", [], {}])
async def test_ein_leerer_wert_laesst_das_zeitprogramm_eins_bleiben(client, monkeypatch, leer):
    """Eine leere Antwort ist kein Textwert.

    Die Umstufung zum Textsensor bliebe sonst dauerhaft bestehen.
    """

    async def fetch_object(oid):
        return {"value": leer}, 200

    monkeypatch.setattr(client, "fetch_object", fetch_object)
    client.oids = set()
    client._tick = 3
    beschreibung = {"oid": "/1/15/0/5/64/0", "type": "time_program"}
    client.time_programs = [beschreibung]

    daten = await client.fetch_all()

    assert beschreibung["type"] == "time_program"
    assert client.time_programs == [beschreibung]
    assert daten["objects"] == {}


async def test_gelesene_zeitprogramme_warten_wieder_auf_den_traegen_takt(client, monkeypatch):
    """Der Vorgriff gilt dem Nachzügler, nicht jedem Durchlauf.

    Sonst kostete jedes Zeitprogramm in jedem Durchlauf eine eigene Anfrage.
    """
    abrufe = []

    async def fetch_object(oid):
        abrufe.append(oid)
        return {"value": [{"weekdays": ["Mo"], "switchPoints": []}]}, 200

    monkeypatch.setattr(client, "fetch_object", fetch_object)
    client.oids = set()
    client._tick = 3
    client.time_programs = [{"oid": "/1/15/0/5/64/0", "type": "time_program"}]

    await client.fetch_all()
    await client.fetch_all()

    assert abrufe == ["/1/15/0/5/64/0"]


def test_eine_eingeschaltete_entitaet_meldet_sich_selbst_an(client):
    client.devices = [{"oid": "/1/60/0/9/31/0", "name": "X", "enabled_default": False}]
    client._compute_poll_oids()
    client.register_poll_oid("/1/60/0/9/31/0")
    assert "/1/60/0/9/31/0" in client._faellig()
    client.unregister_poll_oid("/1/60/0/9/31/0")
    assert client._faellig() == set()


def test_ein_befundwert_kommt_im_takt_des_befunds(client):
    """Ein abgeschalteter Fachparameter, den der Befund braucht, läuft im Fünf-Minuten-Takt."""
    oid = "/1/60/0/0/42/0"
    client.devices = [{"oid": oid, "name": "O2", "enabled_default": False}]
    client._compute_poll_oids()
    client.register_poll_oid(oid, "befund")
    client._rest = set()
    takt = client._takte()["befund"]
    assert takt * client.update_interval == 300
    client._tick = takt
    assert oid in client._faellig()
    client._tick = 1
    assert oid not in client._faellig()


def test_der_schnellere_takt_einer_entitaet_bleibt(client):
    oid = "/1/60/0/0/7/0"
    client.devices = [{"oid": oid, "name": "Kesseltemperatur", "type": "sensor"}]
    client._compute_poll_oids()
    client.register_poll_oid(oid, "befund")
    client._rest = set()
    client._tick = 1
    assert oid in client._faellig()


def test_der_befundtakt_endet_mit_der_abmeldung(client):
    oid = "/1/60/0/0/42/0"
    client.register_poll_oid(oid, "befund")
    client.unregister_poll_oid(oid)
    client.register_poll_oid(oid)
    assert client.abrufklasse(oid) == "normal"


def test_der_befundtakt_endet_auch_wenn_eine_entitaet_bleibt(client):
    oid = "/1/60/0/0/42/0"
    client.register_poll_oid(oid, "befund")
    client.register_poll_oid(oid)
    client.unregister_poll_oid(oid, "befund")
    assert client.abrufklasse(oid) == "normal"
    assert oid in client.abrufplan


def test_nach_der_abmeldung_gilt_die_schnellste_verbleibende_klasse(client):
    oid = "/1/60/0/0/42/0"
    client.register_poll_oid(oid, "befund")
    client.register_poll_oid(oid, "fast")
    client.unregister_poll_oid(oid, "fast")
    assert client.abrufklasse(oid) == "befund"


def test_eine_abgelehnte_adresse_verliert_ihre_klasse(client):
    from custom_components.heatnexus.client.abruf import ABLEHNUNGEN_BIS_ABMELDEN

    oid = "/1/60/0/0/42/0"
    client.register_poll_oid(oid, "befund")
    for _ in range(ABLEHNUNGEN_BIS_ABMELDEN):
        client._abmelden(oid, {"reason": "invalid Identifier"}, 409)
    assert oid not in client._dynamic_klassen


# ---------------------------------------------------------------------------
# Fälligkeit: der Takt hängt am eingestellten Intervall
# ---------------------------------------------------------------------------
def test_beim_ersten_durchlauf_ist_alles_faellig(client):
    """Sonst stünde ein träger Wert bis zu einer Viertelstunde ohne Anzeige da."""
    client.poll_oids = {"/schnell", "/traege"}
    client.poll_class = {"/schnell": "fast", "/traege": "slow"}
    client._tick = 0
    assert client._faellig() == {"/schnell", "/traege"}


def test_ein_traeger_wert_setzt_durchlaeufe_aus(client):
    client.poll_oids = {"/schnell", "/traege"}
    client.poll_class = {"/schnell": "fast", "/traege": "slow"}
    client._tick = 1
    assert client._faellig() == {"/schnell"}


def test_der_takt_folgt_dem_eingestellten_intervall(client_module):
    """„Alle 15 Minuten" heißt bei 30 s jeden 30. Durchlauf, bei 300 s jeden 3."""
    schnell = client_module.WindhagerHttpClient("h", "p", update_interval=30)
    langsam = client_module.WindhagerHttpClient("h", "p", update_interval=300)
    assert schnell._takte()["slow"] == 30
    assert langsam._takte()["slow"] == 3


# ---------------------------------------------------------------------------
# Zeitbudget: ein Durchlauf, der nicht fertig wird, muss trotzdem vorankommen
# ---------------------------------------------------------------------------
@pytest.fixture
def uhr(monkeypatch):
    """Eine gestellte Uhr. Sonst hinge die Prüfung an echter Wartezeit."""
    stand = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: stand[0])
    return stand


@pytest.fixture
def langsame_anlage(client, monkeypatch, uhr):
    """Eine Anlage, die für jeden Datenpunkt eine Sekunde braucht."""
    gelesen: list[str] = []

    async def fetch_oid(oid):
        uhr[0] += 1.0
        gelesen.append(oid)
        return oid, "1"

    monkeypatch.setattr(client, "_fetch_oid", fetch_oid)
    client.oids = set()
    client.poll_oids = {f"/oid/{nummer:02d}" for nummer in range(40)}
    client.poll_class = dict.fromkeys(client.poll_oids, "fast")
    return gelesen


async def test_ein_zu_grosser_durchlauf_behaelt_was_er_gelesen_hat(
    client, client_module, langsame_anlage
):
    """Der Fall aus #2: mehr Datenpunkte, als in das Zeitfenster passen.

    Vorher lief der Abruf in die Zeitüberschreitung des Coordinators. Damit
    war alles Gelesene verloren *und* der Zähler der Poll-Klassen blieb
    stehen – derselbe zu große Durchlauf stand danach unverändert wieder an,
    dauerhaft. Jetzt hört der Abruf von selbst auf und zählt weiter.
    """
    from custom_components.heatnexus.const import POLL_BLOCK

    daten = await client.fetch_all(budget=10)

    assert len(langsame_anlage) == POLL_BLOCK
    assert client._rest == client.poll_oids - set(langsame_anlage)
    assert client._tick == 1
    assert len(daten["oids"]) == POLL_BLOCK


async def test_der_rest_kommt_im_naechsten_durchlauf_zuerst(client, langsame_anlage):
    """Ohne Vorrang stünden dieselben Werte immer wieder hinten an."""
    from custom_components.heatnexus.const import POLL_BLOCK

    await client.fetch_all(budget=10)
    rest = set(client._rest)

    await client.fetch_all(budget=10)

    zweiter_durchlauf = langsame_anlage[POLL_BLOCK:]
    assert set(zweiter_durchlauf) <= rest


async def test_ohne_zeitgrenze_wird_alles_gelesen(client, langsame_anlage):
    """Die Grenze ist eine Notbremse, keine Drosselung."""
    await client.fetch_all()

    assert len(langsame_anlage) == 40
    assert client._rest == set()


# ---------------------------------------------------------------------------
# Abgelehnte Datenpunkte
# ---------------------------------------------------------------------------
async def test_ein_abgelehnter_datenpunkt_wird_nicht_wieder_gefragt(client, monkeypatch):
    """Die Anlage lehnt Positionen ab, die sie nicht führt.

    Beim Einlesen der Metadaten wurden sie schon bisher verworfen. Positionen
    aus den Menü-Ebenen liefen daran vorbei und wurden anschließend in jedem
    Durchlauf erneut angefragt, obwohl die Antwort feststeht (#2).
    """

    async def _get(url, semaphore=None, frist=None):
        return {"code": 409, "reason": "Target returns invalid Identifier: 63-127"}, 409

    from custom_components.heatnexus.client.abruf import ABLEHNUNGEN_BIS_ABMELDEN

    monkeypatch.setattr(client, "_get", _get)
    client.poll_oids = {"/1/15/0/1/20/0"}
    client.poll_class = {"/1/15/0/1/20/0": "fast"}

    for _ in range(ABLEHNUNGEN_BIS_ABMELDEN):
        oid, wert = await client._fetch_oid("/1/15/0/1/20/0")

    assert (oid, wert) == ("/1/15/0/1/20/0", None)
    assert client.poll_oids == set()
    assert client._faellig() == set()


async def test_eine_entitaet_kann_einen_abgelehnten_datenpunkt_nicht_zurueckholen(client):
    """Sonst meldete sie ihn beim nächsten Start gleich wieder an."""
    client._abgemeldet = {"/1/16/0/1/20/0"}

    client.register_poll_oid("/1/16/0/1/20/0")

    assert client._faellig() == set()


def test_ein_neues_einlesen_holt_abgelehnte_datenpunkte_nicht_zurueck(client):
    """Die Climate-Endungen kommen ungeprüft dazu, auch die Heizkreispumpe.

    Führt eine Anlage sie nicht, lehnt sie jede Anfrage darauf ab. Ohne diesen
    Abzug stünde die Position nach jedem Neustart und jedem `rediscover`
    wieder im Abruf.
    """
    client.devices = [{"prefix": "/1/16/0", "name": "HK2", "type": "climate"}]
    client._abgemeldet = {"/1/16/0/1/20/0"}

    client._compute_poll_oids()

    assert "/1/16/0/1/20/0" not in client.poll_oids
    assert "/1/16/0/0/1/0" in client.poll_oids


# ---------------------------------------------------------------------------
# Namen und Kennungen
# ---------------------------------------------------------------------------
def test_gleichnamige_datenpunkte_bekommen_ihre_adresse(client):
    """„Betriebswahl" gibt es als Bedienung (3/50) und als Anzeige (4/14)."""
    client.devices = [
        {"oid": "/1/15/0/3/50/0", "name": "Betriebswahl", "device_id": "g1"},
        {"oid": "/1/15/0/4/14/0", "name": "Betriebswahl", "device_id": "g1"},
        {"oid": "/1/60/0/0/7/0", "name": "Kesseltemperatur Ist", "device_id": "g2"},
    ]
    client._namen_vereindeutigen()
    assert [d["name"] for d in client.devices] == [
        "Betriebswahl (3/50)",
        "Betriebswahl (4/14)",
        "Kesseltemperatur Ist",
    ]


def test_der_einzige_eingeschaltete_wert_behaelt_seinen_namen(client):
    """Die Adresse hilft nur zu unterscheiden, was der Nutzer nebeneinander sieht."""
    client.devices = [
        {"oid": "/1/60/0/2/59/0", "name": "Betriebsart", "device_id": "g1"},
        {
            "oid": "/1/60/0/20/64/0",
            "name": "Betriebsart",
            "device_id": "g1",
            "enabled_default": False,
        },
    ]
    client._namen_vereindeutigen()
    assert [d["name"] for d in client.devices] == ["Betriebsart", "Betriebsart (20/64)"]


@pytest.mark.parametrize(("sprache", "name"), [("en", "Operating mode"), ("nl", "Bedrijfskeuze")])
def test_betriebsart_und_betriebswahl_trennen_sich_ohne_adresse(client, sprache, name):
    """Heißen beide Datenpunkte in der fremden Sprache gleich, trennt sie ihr deutscher Name."""
    client.sprache = sprache
    client.devices = [
        {"oid": "/1/60/0/50/7/0", "name": name, "name_de": "Betriebsart", "device_id": "g1"},
        {"oid": "/1/60/0/50/68/0", "name": name, "name_de": "Betriebswahl", "device_id": "g1"},
    ]
    client._namen_vereindeutigen()
    namen = [d["name"] for d in client.devices]
    assert len(set(namen)) == 2
    assert not any("(" in n for n in namen), namen


def test_gleiche_namen_an_verschiedenen_geraeten_bleiben_gleich(client):
    """Der Gerätename steht in HA davor – dort ist nichts zu verwechseln."""
    client.devices = [
        {"oid": "/1/15/0/0/1/0", "name": "Raumtemperatur Ist", "device_id": "kreis1"},
        {"oid": "/1/16/0/0/1/0", "name": "Raumtemperatur Ist", "device_id": "kreis2"},
    ]
    client._namen_vereindeutigen()
    assert {d["name"] for d in client.devices} == {"Raumtemperatur Ist"}


def test_die_steuerung_nimmt_die_kleinste_seriennummer(client):
    """Sie ändert sich nur, wenn genau dieser Baustein getauscht wird."""
    assert client.steuerung_kennung() == "steuerung-0000ABCD1234"


def test_ohne_bekannte_knoten_gibt_es_keine_steuerungskennung(client_module):
    assert client_module.WindhagerHttpClient("h", "p").steuerung_kennung() is None


def test_die_datenpunktadresse_ist_relativ_zum_praefix(client_module):
    gnmn = client_module.WindhagerHttpClient._gnmn
    assert gnmn("/1/15/0", "/1/15/0/3/50/0") == "3/50"
    # Passt der Präfix nicht, bleibt die OID stehen statt falsch zu raten.
    assert gnmn("/1/15/0", "/1") == "/1"


# ---------------------------------------------------------------------------
# Beschreibungen aus den kuratierten Tabellen
# ---------------------------------------------------------------------------
def test_eine_kuratierte_beschreibung_traegt_beide_kennungen(client):
    """Beide Kennungen, neue und alte.

    `alt_id` ist der Weg für Bestandsinstallationen: Ohne ihn verlören sie bei
    der Umstellung Namen, Bereich und Verlauf jeder Entität.
    """
    client.oids = set()
    client.devices = []
    client._add_entity(
        {"oid": "/0/7/0", "name": "Kesseltemperatur Ist", "platform": "temperature"},
        "/1/60/0",
        "/1/60",
        {"name": "PuroWIN", "fctType": 25},
    )
    (beschreibung,) = client.devices
    assert beschreibung["oid"] == "/1/60/0/0/7/0"
    assert beschreibung["id"] == "0000ABCD1234-0-0-7-0"
    assert beschreibung["alt_id"] == "192-0-2-10-1-60-0-0-7-0"
    assert beschreibung["device_id"] == "0000ABCD1234-0"
    assert beschreibung["fct_type"] == 25
    assert client.oids == {"/1/60/0/0/7/0"}


def test_eigene_schaltwerte_ueberstehen_die_beschreibung(client):
    """Ohne sie fiele ein Schalter auf 1/0 zurück und schriebe den falschen Wert."""
    client.oids = set()
    client.devices = []
    client._add_entity(
        {
            "oid": "/9/75/0",
            "name": "Kaminkehrerbetrieb",
            "platform": "switch",
            "ein_wert": "3",
            "aus_wert": "1",
        },
        "/1/60/0",
        "/1/60",
        {"name": "PuroWIN", "fctType": 25},
    )
    (beschreibung,) = client.devices
    assert beschreibung["ein_wert"] == "3"
    assert beschreibung["aus_wert"] == "1"


def test_der_kesselschalter_liest_seinen_zustand_aus_der_betriebsart(client):
    """Die Kennung bleibt an `9/75`; der Zustand kommt aus `2/59` desselben Kessels."""
    from custom_components.heatnexus.geraete import purowin

    client.oids = set()
    client.devices = []
    schalter = next(d for d in purowin.ENTITAETEN if d.get("key_suffix") == "ein_aus")
    client._add_entity(schalter, "/1/60/0", "/1/60", {"name": "PuroWIN", "fctType": 25})
    (beschreibung,) = client.devices
    assert beschreibung["oid"] == "/1/60/0/9/75/0"
    assert beschreibung["id"] == "0000ABCD1234-0-9-75-0-ein_aus"
    assert beschreibung["zustand_oid"] == "/1/60/0/2/59/0"
    assert set(beschreibung["zustand_aus"]) == {0, 1}


def test_die_pufferladepumpe_des_puffermoduls_ist_ab_werk_deaktiviert(client):
    """Das Bit blieb an einer Anlage während der Ladung aus; die Ventile bleiben aktiv."""
    from custom_components.heatnexus.geraete import umschaltung

    client.oids = set()
    client.devices = []
    fct = {"name": "Puffermodul", "fctType": 15}
    for eintrag in umschaltung.ENTITAETEN[:2]:
        client._add_entity(eintrag, "/1/17/0", "/1/17", fct)
    pumpe, ventil = client.devices
    assert pumpe["id"].endswith("-pufferladepumpe")
    assert pumpe["enabled_default"] is False
    assert ventil["enabled_default"] is True


def test_ein_knotenweiter_datenpunkt_haengt_am_knoten_nicht_an_der_funktion(client):
    """Sonst bekäme jede Funktion desselben Knotens ihre eigene Meldung."""
    client.oids = set()
    client.devices = []
    client._add_entity(
        {"oid": "/2/1/0", "name": "Meldung", "platform": "sensor", "node_level": True},
        "/1/60/0",
        "/1/60",
        {"name": "PuroWIN", "fctType": 25},
    )
    assert client.devices[0]["oid"] == "/1/60/2/1/0"


def test_ein_namenszusatz_landet_in_beiden_kennungen(client):
    """Zwei Entitäten auf derselben OID – ohne Zusatz teilten sie sich die Kennung."""
    client.oids = set()
    client.devices = []
    client._add_entity(
        {"oid": "/0/7/0", "name": "X", "platform": "sensor", "key_suffix": "text"},
        "/1/60/0",
        "/1/60",
        {"name": "PuroWIN", "fctType": 25},
    )
    (beschreibung,) = client.devices
    assert beschreibung["id"].endswith("-text")
    assert beschreibung["alt_id"].endswith("-text")


# ---------------------------------------------------------------------------
# Zeitprogramm oder bloß eine Liste
# ---------------------------------------------------------------------------
def test_ein_zeitprogramm_wird_erkannt(client_module):
    wert = [{"weekdays": ["Mo"], "switchPoints": [{"time": "06:00", "value": 21}]}]
    assert client_module.ist_zeitprogramm(wert)


def test_die_funktionsliste_eines_knotens_ist_keins(client_module):
    """Auch sie ist eine Liste von Objekten und ging vorher als Programm durch."""
    assert not client_module.ist_zeitprogramm([{"fctType": 25, "lock": False}])


def test_ein_text_ist_kein_zeitprogramm(client_module):
    assert not client_module.ist_zeitprogramm("PW 400")
    assert not client_module.ist_zeitprogramm([])


# ---------------------------------------------------------------------------
# Statistik
# ---------------------------------------------------------------------------
def test_ohne_anfragen_wird_nichts_gemittelt(client):
    """Kein Wert ist ehrlicher als eine Division durch null."""
    zahlen = client.statistik()
    assert zahlen["logische_anfragen"] == 0
    assert zahlen["dauer_je_anfrage_ms"] is None
    assert zahlen["wartezeit_je_anfrage_ms"] is None


def test_die_statistik_mittelt_ueber_die_anfragen(client):
    client.request_count = 4
    client.request_seconds = 2.0
    client.queue_seconds = 0.4
    zahlen = client.statistik()
    assert zahlen["dauer_je_anfrage_ms"] == 500.0
    assert zahlen["wartezeit_je_anfrage_ms"] == 100.0


# ---------------------------------------------------------------------------
# Ein misslungener Abruf ist kein Messwert
# ---------------------------------------------------------------------------
async def _einen_wert(client, monkeypatch, antwort):
    """Einen Durchlauf über genau eine OID fahren, mit vorgegebener Antwort."""

    async def get(url, semaphore=None, frist=None):
        return antwort()

    monkeypatch.setattr(client, "_get", get)
    client.oids = {"/1/60/0/2/81/0"}
    client.devices = [{"oid": "/1/60/0/2/81/0", "name": "Betriebsstunden", "type": "sensor"}]
    client._compute_poll_oids()
    return await client.fetch_all()


async def test_eine_zeitueberschreitung_loescht_den_bekannten_wert_nicht(client, monkeypatch):
    """Sonst steht ein träger Wert bis zum nächsten trägen Durchlauf leer da.

    Die Steuerung antwortet eine Anfrage nach der anderen; läuft daneben der
    Vollabzug, geht ein Abruf schon einmal in die Zeitüberschreitung. Wird
    daraus ein leerer Wert, verschwindet die Anzeige – bei der trägen Klasse
    für eine Viertelstunde.
    """
    zustand = {"antworten": True}

    def antwort():
        if not zustand["antworten"]:
            raise TimeoutError("keine Antwort")
        return {"value": "18116"}, 200

    daten = await _einen_wert(client, monkeypatch, antwort)
    assert daten["oids"]["/1/60/0/2/81/0"] == "18116"

    zustand["antworten"] = False
    client._tick = 0  # auch ein träger Wert ist wieder fällig
    # Scheitert jede Lesung, scheitert der Durchlauf; der Coordinator hält die Werte.
    with pytest.raises(TimeoutError):
        await client.fetch_all()

    assert client._letzte_werte["/1/60/0/2/81/0"] == "18116"


async def test_ein_misslungener_abruf_wird_sofort_wiederholt(client, monkeypatch):
    """Nicht erst im eigenen Takt – sonst dauert die Erholung eine Viertelstunde."""

    async def get(url, semaphore=None, frist=None):
        raise TimeoutError("keine Antwort")

    monkeypatch.setattr(client, "_get", get)
    client.oids = {"/1/60/0/2/81/0"}
    client.devices = [
        {"oid": "/1/60/0/2/81/0", "name": "Betriebsstunden", "state_class": "total_increasing"}
    ]
    client._compute_poll_oids()

    with pytest.raises(TimeoutError):
        await client.fetch_all()
    client._tick = 1  # kein träger Durchlauf

    assert "/1/60/0/2/81/0" in client._faellig()


async def test_ein_abgelehnter_datenpunkt_bleibt_ohne_wert(client, monkeypatch):
    """Die Anlage sagt, dass es ihn nicht gibt – das ist eine Auskunft, kein Ausfall."""

    def antwort():
        return {"value": "18116"}, 200

    daten = await _einen_wert(client, monkeypatch, antwort)
    assert daten["oids"]["/1/60/0/2/81/0"] == "18116"

    async def get(url, semaphore=None, frist=None):
        return {"reason": "invalid Identifier"}, 409

    monkeypatch.setattr(client, "_get", get)
    client._tick = 0
    daten = await client.fetch_all()

    assert daten["oids"].get("/1/60/0/2/81/0") is None


async def test_gezieltes_nachlesen_meldet_nur_was_ankam(client, monkeypatch):
    """Sonst überschriebe das Nachfassen einen gültigen Wert mit einem leeren."""

    async def get(url, semaphore=None, frist=None):
        if "/1/60/0/2/81/0" in url:
            raise TimeoutError("keine Antwort")
        return {"value": "42"}, 200

    monkeypatch.setattr(client, "_get", get)

    gelesen = await client.fetch_oids(["/1/60/0/2/81/0", "/1/60/0/0/7/0"])

    assert gelesen == {"/1/60/0/0/7/0": "42"}


# ---------------------------------------------------------------------------
# Abfragetaste je Anlagenteil
# ---------------------------------------------------------------------------
def test_jedes_anlagenteil_bekommt_eine_abfragetaste(client):
    client.devices = [
        {"oid": "/1/60/0/0/7/0", "device_id": "abcd-0", "device_name": "PuroWIN", "fct_type": 25},
        {"oid": "/1/60/0/2/81/0", "device_id": "abcd-0", "device_name": "PuroWIN", "fct_type": 25},
        {"oid": "/1/15/0/0/2/0", "device_id": "abcd-1", "device_name": "Heizkreis", "fct_type": 14},
    ]
    client._abfragetasten()

    tasten = [d for d in client.devices if d.get("type") == "refresh"]
    assert [t["device_id"] for t in tasten] == ["abcd-0", "abcd-1"]
    assert {t["name"] for t in tasten} == {"Werte jetzt abfragen"}
    # Ohne Kategorie steht sie im Abschnitt Steuerung, nicht in der Konfiguration.
    assert all(t.get("category") is None for t in tasten)
    assert {t["id"] for t in tasten} == {"abcd-0-abfragen", "abcd-1-abfragen"}


def test_eine_taste_ohne_datenpunkt_entsteht_nicht(client):
    """Das Steuerungsgerät führt nur Meldungen; dort gibt es nichts zu lesen."""
    client.devices = [{"type": "device_status", "device_id": "abcd-0", "device_name": "PuroWIN"}]
    client._abfragetasten()

    assert not [d for d in client.devices if d.get("type") == "refresh"]


def test_die_taste_liest_nur_das_eigene_anlagenteil(client):
    client.devices = [
        {"oid": "/1/60/0/0/7/0", "device_id": "abcd-0", "name": "Kessel", "type": "temperature"},
        {"oid": "/1/15/0/0/2/0", "device_id": "abcd-1", "name": "Vorlauf", "type": "temperature"},
    ]
    client._compute_poll_oids()

    assert client.geraet_oids("abcd-0") == ["/1/60/0/0/7/0"]


def test_die_taste_fragt_nicht_ab_was_der_abruf_auslaesst(client):
    """Ein Kessel führt mehrere hundert Positionen; gelesen wird das Aktive."""
    client.devices = [
        {
            "oid": "/1/60/0/9/31/0",
            "device_id": "abcd-0",
            "name": "Mindestlaufzeit",
            "enabled_default": False,
        }
    ]
    client._compute_poll_oids()

    assert client.geraet_oids("abcd-0") == []


# ---------------------------------------------------------------------------
# Abgleich im Hintergrund
# ---------------------------------------------------------------------------
async def test_der_abgleich_laesst_traege_werte_stehen(client, monkeypatch):
    """Ein Abgleich liest den Bestand neu ein, nicht die Werte.

    Träge Adressen sind danach bis zu eine Viertelstunde nicht fällig; fällt
    ihr Wert dabei aus dem Bestand, steht die Entität so lange leer da.
    """
    beschreibungen = [
        {
            "oid": "/1/60/0/2/81/0",
            "id": "abcd-0-2-81-0",
            "name": "Betriebsstunden",
            "type": "sensor",
            "state_class": "total_increasing",
            "device_id": "abcd-0",
            "device_name": "PuroWIN",
        },
        {
            "oid": "/1/60/0/0/7/0",
            "id": "abcd-0-0-7-0",
            "name": "Kesseltemperatur",
            "type": "temperature",
            "device_id": "abcd-0",
            "device_name": "PuroWIN",
        },
    ]

    async def get(url, semaphore=None, frist=None):
        return {"value": "18116"}, 200

    monkeypatch.setattr(client, "_get", get)
    client.restore_discovery(
        {
            "oids": [d["oid"] for d in beschreibungen],
            "devices": [dict(d) for d in beschreibungen],
            "poll_oids": [d["oid"] for d in beschreibungen],
        }
    )

    daten = await client.fetch_all()
    assert daten["oids"]["/1/60/0/2/81/0"] == "18116"

    # Der Abgleich baut Deskriptoren und Abrufsatz neu auf, wie `_discover`
    # und `_apply_metadata` es tun.
    async def discover(nur_kern=False):
        client.devices = [dict(d) for d in beschreibungen]
        client.oids = {d["oid"] for d in beschreibungen}

    async def apply_metadata():
        client.devices = [dict(d) for d in client.devices]

    monkeypatch.setattr(client, "_discover", discover)
    monkeypatch.setattr(client, "_apply_metadata", apply_metadata)
    await client.async_init(erzwingen=True)

    daten = await client.fetch_all()

    assert daten["oids"].get("/1/60/0/2/81/0") == "18116"


async def test_ein_leer_gewordener_wert_wird_einmal_nachgelesen(client, monkeypatch):
    """Die Leermarke der Anlage darf einen trägen Wert nicht für eine Viertelstunde tilgen.

    `-` und `-.-` heißen „kein Messwert". Antwortet die Steuerung unter Last
    so auf eine Adresse, die eben noch einen Wert hatte, ist die Anzeige sonst
    bis zum nächsten Durchlauf ihrer Klasse leer.
    """
    antwort = {"wert": "18116"}

    async def get(url, semaphore=None, frist=None):
        return {"value": antwort["wert"]}, 200

    monkeypatch.setattr(client, "_get", get)
    client.oids = {"/1/60/0/2/81/0"}
    client.devices = [
        {"oid": "/1/60/0/2/81/0", "name": "Betriebsstunden", "state_class": "total_increasing"}
    ]
    client._compute_poll_oids()

    await client.fetch_all()
    antwort["wert"] = "-"
    client._tick = 0
    daten = await client.fetch_all()

    assert daten["oids"]["/1/60/0/2/81/0"] is None
    client._tick = 1  # kein träger Durchlauf
    assert "/1/60/0/2/81/0" in client._faellig()


async def test_ein_dauerhaft_leerer_wert_wird_nicht_ewig_nachgelesen(client, monkeypatch):
    """Ein nicht angeschlossener Fühler bleibt leer – ein Nachlesen genügt."""

    async def get(url, semaphore=None, frist=None):
        return {"value": "-.-"}, 200

    monkeypatch.setattr(client, "_get", get)
    client.oids = {"/1/60/0/2/81/0"}
    client.devices = [
        {"oid": "/1/60/0/2/81/0", "name": "Betriebsstunden", "state_class": "total_increasing"}
    ]
    client._compute_poll_oids()

    await client.fetch_all()
    client._tick = 0
    await client.fetch_all()

    client._tick = 1
    assert "/1/60/0/2/81/0" not in client._faellig()


def test_ein_lueckenhafter_abrufplan_ueberlebt_den_neustart_nicht(client_module):
    """Der Plan entsteht aus den Deskriptoren, nicht aus dem Zwischenspeicher.

    Ein abgebrochener Erkennungslauf hinterlässt einen halben Plan; übernommen
    statt neu bestimmt, blieben seine Datenpunkte dauerhaft ungelesen.
    """
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")

    c.restore_discovery(
        {
            "oids": ["/1/60/0/2/81/0"],
            "devices": [
                {
                    "id": "SN1-3-0-2-81-0",
                    "oid": "/1/60/0/2/81/0",
                    "name": "Betriebsstunden",
                    "type": "sensor",
                    "enabled_default": True,
                }
            ],
            "poll_oids": [],
        }
    )

    assert "/1/60/0/2/81/0" in c.poll_oids


async def test_die_sammelseite_wird_nur_einmal_ausprobiert(client, monkeypatch):
    """Antwortet die Steuerung leer, kostet jeder weitere Versuch eine Anfrage."""
    anfragen: list[str] = []

    async def antwort(url, semaphore=None, frist=None):
        anfragen.append(url)
        if "count=-1" in url:
            return [], 200
        if "offset=" in url:
            return [], 200
        return [{"OID": f"{url[-2:]}/0"}], 200

    monkeypatch.setattr(client, "_get", antwort)

    for menu in ("97", "98"):
        await client._read_menu("/1/60/0", menu, 50, None)

    assert sum(1 for u in anfragen if "count=-1" in u) == 1


async def test_ein_gateway_fehler_wird_wiederholt(client, monkeypatch):
    """Eine Ebene, die erst mit 502 abbricht und dann antwortet, zählt nicht als Lücke."""
    from custom_components.heatnexus.client import menues

    monkeypatch.setattr(menues, "MENU_WIEDERHOLPAUSE_S", 0)
    versuche: list[str] = []

    async def antwort(url, semaphore=None, frist=None):
        versuche.append(url)
        if len(versuche) == 1:
            return {"code": 502, "message": "Bad Gateway"}, 502
        return [{"OID": "/1/60/0/0/7/0"}], 200

    monkeypatch.setattr(client, "_get", antwort)

    items = await client._read_menu("/1/60/0", "104", 1, None)
    assert [i["OID"] for i in items] == ["/1/60/0/0/7/0"]
    assert len(versuche) == 2
    assert client._menue_luecken == {}


async def test_ein_bleibender_gateway_fehler_endet_nach_den_wiederholungen(client, monkeypatch):
    """Antwortet die Ebene nie, bleibt es bei drei Abrufen und einer Lücke."""
    from custom_components.heatnexus.client import menues

    monkeypatch.setattr(menues, "MENU_WIEDERHOLPAUSE_S", 0)
    versuche: list[str] = []

    async def antwort(url, semaphore=None, frist=None):
        versuche.append(url)
        return None, 504

    monkeypatch.setattr(client, "_get", antwort)

    assert await client._menue_ebenen("/1/65/0") is None
    assert len(versuche) == 1 + menues.MENU_WIEDERHOLUNGEN


async def test_ein_gateway_fehler_beim_metadatenlesen_ist_eine_luecke(client, monkeypatch):
    """Ein 504 sagt nicht, dass der Datenpunkt fehlt; er wird einmal nachgefragt."""
    abrufe: list[str] = []

    async def fetch(oid):
        abrufe.append(oid)
        return oid, {"code": 504, "reason": "No response from Device"}, 504

    monkeypatch.setattr(client, "_fetch_json", fetch)

    meta, fehlt, luecken = await client._metadaten_lesen(["/1/65/0/0/7/0"])
    assert meta == {}
    assert fehlt == set()
    assert luecken == {"/1/65/0/0/7/0"}
    assert len(abrufe) == 2


async def test_eine_ebene_ohne_antwort_gilt_als_luecke(client, monkeypatch):
    """Eine Seite mit 502 bricht die Ebene ab; die Erkennung muss davon wissen."""
    from custom_components.heatnexus.client import menues

    monkeypatch.setattr(menues, "MENU_WIEDERHOLPAUSE_S", 0)

    async def antwort(url, semaphore=None, frist=None):
        if url.endswith("/103") or "/103?" in url:
            return {"code": 502, "message": "Bad Gateway"}, 502
        return [{"OID": "/1/60/0/0/7/0"}], 200

    monkeypatch.setattr(client, "_get", antwort)

    await client._read_menu("/1/60/0", "98", 1, None)
    assert client._menue_luecken == {}

    await client._read_menu("/1/60/0", "103", 85, None)
    assert client._menue_luecken == {"/1/60/0": None}


async def test_eine_ebene_mit_fehlenden_plaetzen_merkt_ihre_adressen(client, monkeypatch):
    """Liefert die Ebene weniger Datenpunkte als angekündigt, liest die Erkennung ihre Bereiche nach."""

    async def antwort(url, semaphore=None, frist=None):
        return [{"OID": "/1/60/0/0/7/0"}, {"OID": "/1/60/0/0/8/0"}], 200

    monkeypatch.setattr(client, "_get", antwort)

    await client._read_menu("/1/60/0", "98", 2, None)
    assert client._menue_luecken == {}

    await client._read_menu("/1/60/0", "103", 3, None)
    assert client._menue_luecken == {"/1/60/0": {"0/7", "0/8"}}


def test_eine_ausgefallene_ebene_bleibt_fuer_die_ganze_funktion(client):
    """Eine kurze Ebene grenzt eine Funktion mit ausgefallener Ebene nicht wieder ein."""
    client.levels = ["info"]
    layers = {"info": ["0/7", "3/50"], "groups": {"A": ["0/7"]}}
    menue = {"/1/60/0/0/7/0": {}}
    assert client._nachzulesen("/1/60/0", menue, layers) == []

    client._luecke_merken("/1/60/0", {"0/7"})
    assert client._nachzulesen("/1/60/0", menue, layers) == ["0/7"]

    client._luecke_merken("/1/60/0")
    client._luecke_merken("/1/60/0", {"0/8"})
    assert client._menue_luecken == {"/1/60/0": None}
    assert client._nachzulesen("/1/60/0", menue, layers) == ["0/7", "3/50"]


async def test_eine_leere_kurze_ebene_gilt_fuer_die_ganze_funktion(client, monkeypatch):
    """Ohne gelieferte Adresse ist die Ebene keinem Bereich zuzuordnen."""

    async def antwort(url, semaphore=None, frist=None):
        return [], 200

    monkeypatch.setattr(client, "_get", antwort)

    await client._read_menu("/1/60/0", "103", 3, None)
    assert client._menue_luecken == {"/1/60/0": None}


async def test_eine_bewusst_uebersprungene_ebene_ist_keine_luecke(client, monkeypatch):
    """Enthält die erste Seite nichts Gewünschtes, fehlen die übrigen Plätze absichtlich."""

    async def antwort(url, semaphore=None, frist=None):
        return [{"OID": f"/1/60/0/9/{n}/0"} for n in range(10)], 200

    monkeypatch.setattr(client, "_get", antwort)

    await client._read_menu("/1/60/0", "103", 85, lambda gnmn: False)
    assert client._menue_luecken == {}


def test_eine_taste_kostet_keinen_abruf(client):
    """Sie zeigt nichts an; ihre Adresse wird nur beschrieben."""
    client.devices = [
        {"oid": "/1/60/0/0/7/0", "name": "Kesseltemperatur Ist", "type": "temperature"},
        {"oid": "/1/60/0/9/75/0", "name": "Serviceausbrand starten", "type": "button"},
    ]

    client._compute_poll_oids()

    assert client.poll_oids == {"/1/60/0/0/7/0"}


async def test_der_erste_abruf_nimmt_den_lesespeicher_mit(client, monkeypatch):
    """Sonst steht die Anzeige zwanzig Sekunden lang leer."""
    from datetime import datetime

    client.devices = [{"oid": "/1/60/0/0/7/0", "name": "Kesseltemperatur Ist"}]
    client.oids = {"/1/60/0/0/7/0"}
    client._compute_poll_oids()
    jetzt = datetime(2026, 8, 18, 12, 0, 0)

    async def speicher(url, semaphore=None, frist=None):
        assert url.endswith("/api/1.0/datapoints")
        return [
            {
                "OID": "/1/60/0/0/7/0",
                "value": "63.5",
                "timestamp": "2026-08-18 11:58:00",
            }
        ], 200

    monkeypatch.setattr(client, "_get", speicher)
    await client._startwerte_lesen(15, jetzt)

    assert client._letzte_werte == {"/1/60/0/0/7/0": "63.5"}


async def test_der_lesespeicher_ueberschreibt_nichts(client, monkeypatch):
    """Was der Abruf gelesen hat, gilt – der Speicher ist nur der Anfang."""
    from datetime import datetime

    client.devices = [{"oid": "/1/60/0/0/7/0", "name": "Kesseltemperatur Ist"}]
    client.oids = {"/1/60/0/0/7/0"}
    client._compute_poll_oids()
    client._letzte_werte["/1/60/0/0/7/0"] = "70.0"

    async def speicher(url, semaphore=None, frist=None):
        return [
            {
                "OID": "/1/60/0/0/7/0",
                "value": "63.5",
                "timestamp": "2026-08-18 11:58:00",
            }
        ], 200

    monkeypatch.setattr(client, "_get", speicher)
    await client._startwerte_lesen(15, datetime(2026, 8, 18, 12, 0, 0))

    assert client._letzte_werte["/1/60/0/0/7/0"] == "70.0"


def test_ein_sollwert_laeuft_nicht_im_schnellen_takt(client_module):
    """Sein Name klingt nach Messwert, geändert wird er trotzdem nur von Hand."""
    beschreibung = {"name": "Raumtemperatur Heizbetrieb", "type": "number"}
    assert client_module.WindhagerHttpClient._poll_klasse(beschreibung) == "normal"


def test_eine_neu_angemeldete_adresse_wird_sofort_gelesen(client):
    """Sonst stünde ein träger Wert nach dem Start bis zum nächsten Takt leer."""
    client.register_poll_oid("/1/16/1/9/35/0")
    assert "/1/16/1/9/35/0" in client._faellig()


def test_eine_bekannte_adresse_draengelt_sich_nicht_vor(client):
    """Wer schon einen Wert hat, wartet auf seinen Takt."""
    client._letzte_werte["/1/16/1/9/35/0"] = "17.0"
    client.register_poll_oid("/1/16/1/9/35/0")
    assert "/1/16/1/9/35/0" not in (client._rest or set())


async def test_ein_textobjekt_ueberlebt_den_fehlenden_wert(client):
    """Der Gerätetyp kommt über den object-Endpunkt, nicht über lookup.

    Die Metadaten nennen deshalb keinen Wert. Wer ihn wie einen leeren
    Messwert behandelt, wirft die Baureihenkennung jeder Anlage weg.
    """
    client.oids = {"/1/60/0/12/38/0"}
    client.menu_meta = {"/1/60/0/12/38/0": {"writeProt": True, "typeId": 30, "subtypeId": 9}}
    client.devices = [
        {"oid": "/1/60/0/12/38/0", "name": "Gerätetyp", "type": "auto", "level": "info"}
    ]

    await client._apply_metadata()

    assert [d["type"] for d in client.devices] == ["string_sensor"]


async def test_ein_textobjekt_wird_nicht_ueber_lookup_gelesen(client):
    """Der Gerätetyp steht im Objekt, nicht im Datenpunkt.

    Über lookup käme er ohne Wert zurück und kostete in jedem Durchlauf eine
    Anfrage.
    """
    client.oids = {"/1/60/0/12/38/0"}
    client.menu_meta = {"/1/60/0/12/38/0": {"writeProt": True, "typeId": 30, "subtypeId": 9}}
    client.devices = [
        {"oid": "/1/60/0/12/38/0", "name": "Gerätetyp", "type": "auto", "level": "info"}
    ]

    await client._apply_metadata()
    client._compute_poll_oids()

    assert [d["type"] for d in client.devices] == ["string_sensor"]
    assert client.devices[0]["objekt"] is True
    assert client.poll_oids == set()
    assert [d["oid"] for d in client.objekt_texte] == ["/1/60/0/12/38/0"]


async def test_ein_kuratierter_text_wird_ebenfalls_ueber_das_objekt_gelesen(client):
    """Die Softwareversion des Kessels steht in der kuratierten Tabelle.

    Ihr Typ steht damit schon fest, die Marke für den Objektabruf fehlt ihr
    aber. Über lookup kommt sie ohne Wert zurück und fiele als leerer Messwert
    aus dem Bestand.
    """
    client.oids = {"/1/60/0/4/92/0"}
    client.menu_meta = {"/1/60/0/4/92/0": {"writeProt": True, "typeId": 30, "subtypeId": 9}}
    client.devices = [
        {
            "oid": "/1/60/0/4/92/0",
            "name": "Softwareversion",
            "type": "string_sensor",
            "level": "info",
        }
    ]

    await client._apply_metadata()
    client._compute_poll_oids()

    assert [d["oid"] for d in client.devices] == ["/1/60/0/4/92/0"]
    assert client.devices[0]["objekt"] is True
    assert client.poll_oids == set()
    assert [d["oid"] for d in client.objekt_texte] == ["/1/60/0/4/92/0"]


async def test_eine_version_als_zahl_bleibt_text(client):
    """Andere Baureihen führen die Version als gewöhnlichen Datenpunkt.

    Der Wert sieht aus wie eine Kommazahl und stünde sonst als Messwert da.
    """
    client.oids = {"/1/60/0/4/92/0"}
    client.menu_meta = {"/1/60/0/4/92/0": {"writeProt": True, "typeId": 16, "value": "6.21"}}
    client.devices = [
        {"oid": "/1/60/0/4/92/0", "name": "Softwareversion", "type": "auto", "level": "info"}
    ]

    await client._apply_metadata()

    assert [d["type"] for d in client.devices] == ["string_sensor"]
    assert client.devices[0].get("objekt") is not True


async def test_ein_neues_textobjekt_wartet_nicht_auf_den_traegen_takt(client):
    """Zeitprogramme kommen früher herein als die Textobjekte.

    Zählt nur, ob überhaupt schon ein Objekt gelesen wurde, bleibt der später
    entdeckte Textwert bis zum nächsten trägen Durchlauf leer.
    """
    client.oids = set()
    client.devices = [
        {"oid": "/1/15/0/3/61/0", "name": "Programm 1", "type": "time_program"},
        {"oid": "/1/60/0/12/38/0", "name": "Gerätetyp", "type": "string_sensor", "objekt": True},
    ]
    client._compute_poll_oids()

    async def objekt(oid):
        if oid.endswith("12/38/0"):
            return {"value": "PW 400"}, 200
        return {"value": [{"weekdays": [1], "switchPoints": [{"time": "06:00", "value": 1}]}]}, 200

    client.fetch_object = objekt
    client._letzte_objekte = {"/1/15/0/3/61/0": "gelesen"}
    client._objekte_versucht = {"/1/15/0/3/61/0"}
    client._tick = 1

    daten = await client.fetch_all()

    assert daten["oids"]["/1/60/0/12/38/0"] == "PW 400"


def test_die_tabelle_darf_den_takt_selbst_setzen(client_module):
    """Ein Eingriff in die Betriebswahl ist Stellwert und Zustand zugleich.

    Nach Art allein käme er auf den mittleren Takt und stünde nach dem
    Schalten zwei Minuten falsch da.
    """
    from custom_components.heatnexus.const import FCT_ENTITY_MAP

    typ, eintrag = next(
        (typ, d) for typ, ds in FCT_ENTITY_MAP.items() for d in ds if d.get("poll_class") == "fast"
    )
    beschreibung = {
        "type": "switch",
        "name": "Kessel",
        "fct_type": typ,
        "oid": f"/1/60/0{eintrag['oid']}",
        "zusatz": eintrag.get("key_suffix"),
    }
    client = client_module.WindhagerHttpClient("192.0.2.10", "geheim")
    assert client._poll_klasse(beschreibung) == "normal"
    assert client._klasse_im_profil(beschreibung, client.profil) == "fast"
    # Ein anderer Eintrag an derselben Adresse bleibt bei der Einstufung nach Art.
    assert (
        client._klasse_im_profil({**beschreibung, "zusatz": "kaminkehrer"}, client.profil)
        == "normal"
    )


def test_betriebswahl_und_restlaufzeit_laufen_schnell(client_module):
    """Beides sagt, was die Anlage gerade tut."""
    klasse = client_module.WindhagerHttpClient._poll_klasse
    assert klasse({"type": "enum_sensor", "name": "Betriebswahl Kessel"}) == "fast"
    assert klasse({"type": "sensor", "name": "Kaminkehrer", "unit": "min"}) == "fast"
    # Die Leistung ist ein Stellwert und ändert sich nicht von allein.
    assert klasse({"type": "number", "name": "Kaminkehrer Leistung", "unit": "%"}) == "normal"


async def test_ein_zeitprogramm_ohne_lookup_kommt_ueber_das_objekt(client):
    """Manche Steuerungen führen Zeitprogramme nur am object-Endpunkt.

    Unter lookup antworten sie mit 404; das Objekt liefert das Programm.
    Eine Adresse, die auch dort fehlt, entfällt.
    """
    programm = {
        "value": [{"switchPoints": [{"time": "05:00", "value": 30}], "weekdays": ["Mo"]}],
        "OID": "/1/60/5/5/61/0",
        "typeId": 30,
        "subtypeId": 14,
        "writeProt": False,
    }

    async def objekt(oid):
        return (programm, 200) if oid == "/1/60/5/5/61/0" else (None, 404)

    async def lookup(url, semaphore=None, frist=None):
        return {"code": 404}, 404

    client._get = lookup
    client.fetch_object = objekt
    oids = ("/1/60/5/5/61/0", "/1/60/5/5/64/0")
    client.oids = set(oids)
    client.menu_meta = {}
    client.devices = [
        {"oid": oid, "name": "WW-Programm", "type": "auto", "level": "operate", "fct_type": 14}
        for oid in oids
    ]

    await client._apply_metadata()

    assert [(d["oid"], d["type"]) for d in client.devices] == [("/1/60/5/5/61/0", "time_program")]
    assert client.devices[0]["write_prot"] is False


async def test_ein_gewoehnlicher_datenpunkt_ohne_lookup_fragt_kein_objekt(client):
    """Das Objekt wird nur für Zeitprogramm-Adressen des Herstellers gefragt."""
    gefragt = []

    async def objekt(oid):
        gefragt.append(oid)
        return None, 404

    async def lookup(url, semaphore=None, frist=None):
        return {"code": 404}, 404

    client._get = lookup
    client.fetch_object = objekt
    client.oids = {"/1/60/5/0/4/0"}
    client.menu_meta = {}
    client.devices = [
        {"oid": "/1/60/5/0/4/0", "name": "Wert", "type": "auto", "level": "info", "fct_type": 14}
    ]

    await client._apply_metadata()

    assert client.devices == []
    assert gefragt == []


async def test_ohne_lookup_kommen_die_metadaten_ueber_datapoint(client):
    """Manche Steuerungen beantworten lookup nur für Struktur und Menü-Ebenen.

    Eine Einzeladresse außerhalb der Ebenen antwortet dort mit 404, unter
    datapoint aber mit dem vollen Metadatensatz.
    """
    betriebsart = {
        "enum": "[0,1,2]",
        "value": "1",
        "OID": "/1/60/5/2/9/0",
        "typeId": 9,
        "writeProt": False,
    }

    async def get(url, semaphore=None, frist=None):
        if url.endswith("/api/1.0/datapoint/1/60/5/2/9/0"):
            return betriebsart, 200
        return {"code": 404, "message": "Not Found", "reason": None}, 404

    client._get = get
    client.oids = {"/1/60/5/2/9/0", "/1/60/5/0/118/0"}
    client.menu_meta = {}
    client.devices = [
        {"oid": "/1/60/5/2/9/0", "name": "Betriebsart", "type": "auto", "level": "operate"},
        {"oid": "/1/60/5/0/118/0", "name": "Zirkulation", "type": "auto", "level": "info"},
    ]

    await client._apply_metadata()

    assert [(d["oid"], d["type"]) for d in client.devices] == [("/1/60/5/2/9/0", "select")]
    assert client.devices[0]["allowed"] == [0, 1, 2]
    assert client.oids == {"/1/60/5/2/9/0"}


async def test_datapoint_wird_nur_nach_einem_404_gefragt(client):
    """Liefert lookup die Metadaten, bleibt es bei einer Anfrage je Adresse."""
    gefragt = []

    async def get(url, semaphore=None, frist=None):
        gefragt.append(url)
        return {"value": "45.0", "unit": "°C", "writeProt": True}, 200

    client._get = get
    client.oids = {"/1/60/5/0/4/0"}
    client.menu_meta = {}
    client.devices = [
        {"oid": "/1/60/5/0/4/0", "name": "Wert", "type": "auto", "level": "info", "fct_type": 14}
    ]

    await client._apply_metadata()

    assert gefragt == ["http://192.0.2.10/api/1.0/lookup/1/60/5/0/4/0"]


async def test_der_rueckfall_auf_datapoint_wird_einmal_gelernt(client):
    """Antwortet lookup einmal mit Metadaten, kostet ein späteres 404 keine zweite Anfrage."""
    gefragt = []

    async def get(url, semaphore=None, frist=None):
        gefragt.append(url)
        if url.endswith("/0/7/0"):
            return {"value": "45.0", "unit": "°C"}, 200
        return {"code": 404, "message": "Not Found", "reason": None}, 404

    client._get = get
    await client._fetch_json("/1/60/5/0/7/0")
    await client._fetch_json("/1/60/5/3/99/0")

    assert not any("/datapoint" in u for u in gefragt)


async def test_ohne_lookup_geht_es_gleich_zu_datapoint(client):
    """Hat datapoint einmal statt lookup geantwortet, entfällt der vergebliche Versuch."""
    gefragt = []

    async def get(url, semaphore=None, frist=None):
        gefragt.append(url)
        if "/datapoint" in url:
            return {"value": "1", "typeId": 9}, 200
        return {"code": 404, "message": "Not Found", "reason": None}, 404

    client._get = get
    await client._fetch_json("/1/60/5/2/9/0")
    gefragt.clear()
    _oid, _daten, status = await client._fetch_json("/1/60/5/5/6/0")

    assert gefragt == ["http://192.0.2.10/api/1.0/datapoint/1/60/5/5/6/0"]
    assert status == 200


async def test_ein_gescheiterter_strukturabruf_laesst_die_meldung_stehen(client):
    """Wie bei den Werten: Ein Fehlschlag ist keine neue Auskunft."""
    client.devices = [{"type": "message_text", "node_id": "60"}]
    antworten = [
        [{"nodeId": 60, "FE01msg": "FMP 09E245"}],
        {"code": 504, "reason": "No response from Device"},
    ]

    async def struktur(url, semaphore=None, frist=None):
        return antworten.pop(0)

    client.fetch = struktur

    assert await client._fetch_status() == {"60": "FMP 09E245"}
    assert await client._fetch_status() == {"60": "FMP 09E245"}


def _strukturantworten(client, *antworten) -> None:
    client.devices = [{"type": "message_text", "node_id": "60"}]
    offen = list(antworten)

    async def struktur(url, semaphore=None, frist=None):
        return offen.pop(0)

    client.fetch = struktur


STOERUNG = {"nodeId": 60, "FE01msg": "PUR 09E346"}
EIGENER_KNOTEN = {"nodeId": 90, "FE01msg": "MB1 00  OK"}


async def test_ein_einmal_fehlender_knoten_behaelt_seine_stoerung(client):
    """Fehlt der Steuerung ihre Knotenliste, nennt `/1` nur sie selbst."""
    voll = [STOERUNG, EIGENER_KNOTEN]
    _strukturantworten(client, voll, [EIGENER_KNOTEN], voll, [EIGENER_KNOTEN], [EIGENER_KNOTEN])

    for _ in range(4):
        assert (await client._fetch_status())["60"] == "PUR 09E346"

    # Fehlt er auch in der zweiten Antwort in Folge, ist er weg.
    assert await client._fetch_status() == {"90": "MB1 00  OK"}


@pytest.mark.parametrize("danach", [{"nodeId": 60}, {"nodeId": 60, "FE01msg": "PUR 09  OK"}])
async def test_eine_behobene_stoerung_verschwindet_sofort(client, danach):
    _strukturantworten(client, [STOERUNG], [danach])
    await client._fetch_status()
    assert "PUR 09E346" not in (await client._fetch_status()).values()


async def test_ein_eintrag_ohne_objekt_laesst_den_abruf_bestehen(client):
    _strukturantworten(client, [None, "x", STOERUNG])
    assert await client._fetch_status() == {"60": "PUR 09E346"}


def _programme(anzahl: int) -> list[dict]:
    return [{"oid": f"/1/15/0/5/{60 + n}/0", "type": "time_program"} for n in range(anzahl)]


async def test_ein_abgebrochener_durchlauf_steht_nicht_wieder_an(client, monkeypatch):
    """Bricht der Coordinator den trägen Durchlauf ab, rückt der Takt trotzdem weiter.

    Sonst stünde derselbe träge Durchlauf wieder an, und eine Anlage mit vielen
    Zeitprogrammen fragte ihn ohne Ende erneut ab, bis die Integration neu lud.
    """
    import asyncio

    async def haengt(oid):
        await asyncio.sleep(10)

    monkeypatch.setattr(client, "fetch_object", haengt)
    client.oids = set()
    client._tick = 30  # träger Durchlauf bei 30 s Intervall
    client.time_programs = _programme(2)
    client._objekte_versucht = {tp["oid"] for tp in client.time_programs}

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05):
            await client.fetch_all()

    assert client._tick == 31


async def test_zeitprogramme_bleiben_im_zeitfenster(client, monkeypatch):
    """Viele Zeitprogramme bekommen höchstens die Hälfte des Fensters; der Rest folgt danach."""
    import asyncio

    abrufe = []

    async def langsam(oid):
        abrufe.append(oid)
        await asyncio.sleep(0.2)
        return {"value": [{"weekdays": ["Mo"], "switchPoints": []}]}, 200

    monkeypatch.setattr(client, "fetch_object", langsam)
    client.oids = set()
    client._tick = 30
    client.time_programs = _programme(7)
    client._objekte_versucht = {tp["oid"] for tp in client.time_programs}

    daten = await client.fetch_all(budget=0.2)

    assert len(abrufe) == 3
    assert len(daten["objects"]) == 3
    assert len(client._objekte_offen) == 4

    await client.fetch_all(budget=10)

    assert len(abrufe) == 7
    assert client._objekte_offen == []


async def test_ungelesene_zeitprogramme_behalten_ihren_stand(client, monkeypatch):
    """Was im Fenster nicht mehr drankommt, zeigt bis zum nächsten Lesen den letzten Stand."""
    import asyncio

    async def langsam(oid):
        await asyncio.sleep(0.2)
        return {"value": [{"weekdays": ["Di"], "switchPoints": []}]}, 200

    monkeypatch.setattr(client, "fetch_object", langsam)
    client.oids = set()
    client._tick = 30
    client.time_programs = _programme(4)
    client._objekte_versucht = {tp["oid"] for tp in client.time_programs}
    alt = [{"weekdays": ["Mo"], "switchPoints": []}]
    client._letzte_objekte = {tp["oid"]: alt for tp in client.time_programs}

    daten = await client.fetch_all(budget=0.2)

    assert daten["objects"]["/1/15/0/5/63/0"] == alt
    assert daten["objects"]["/1/15/0/5/60/0"] != alt
