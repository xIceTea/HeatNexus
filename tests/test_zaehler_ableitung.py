"""Abgeleitete Zähler: Zuwachs heute und seit dem letzten Brennerstart.

Die Anlage führt nur Gesamtstände. Geprüft wird, wann der Bezugspunkt
weiterrückt und wann er stehen bleibt – daran hängt, ob die Zahl stimmt.
"""

from __future__ import annotations

from homeassistant.util import dt as dt_util
import pytest

from .conftest import requires_ha
from .test_plattformen import _entitaet

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def sensoren():
    from custom_components.heatnexus import sensor

    return sensor


ZAEHLER = "/1/60/0/2/81/0"
STARTS = "/1/60/0/2/80/0"


def _ableitung(sensoren, werte, **felder):
    entity, koordinator = _entitaet(
        sensoren.WindhagerAbleitungSensor,
        werte,
        oid=ZAEHLER,
        name="Betriebsstunden heute",
        unit="h",
        **felder,
    )
    return entity, koordinator


def _fortschreiben(entity, koordinator, wert, starts=None):
    koordinator.data["oids"][ZAEHLER] = wert
    if starts is not None:
        koordinator.data["oids"][STARTS] = starts
    entity._bezugspunkt_pruefen()


# ---------------------------------------------------------------------------
# Tagesbezug
# ---------------------------------------------------------------------------
def test_der_erste_wert_setzt_den_bezugspunkt(sensoren):
    """Vor dem ersten Abruf gibt es keinen Zuwachs, nur einen Anfang."""
    entity, _ = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    assert entity.native_value == 0
    # Der Tag richtet sich nach der Zeitzone von Home Assistant, nicht nach der
    # des Rechners – sonst schlägt der Test abends um zwei Stunden fehl.
    assert entity._marke == dt_util.now().date().isoformat()


def test_der_zuwachs_zaehlt_ab_dem_bezugspunkt(sensoren):
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "1207.5")
    assert entity.native_value == 7.5


def test_ein_neuer_tag_setzt_den_bezugspunkt_neu(sensoren):
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "1210")
    entity._marke = "2020-01-01"
    _fortschreiben(entity, koordinator, "1210")
    assert entity.native_value == 0


def test_der_zuwachs_ueber_mitternacht_zaehlt_zum_neuen_tag(sensoren):
    """Zwischen dem letzten Abruf des alten und dem ersten des neuen Tags läuft der Zähler weiter."""
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "1210")
    entity._marke = "2020-01-01"
    _fortschreiben(entity, koordinator, "1210.5")
    assert entity.native_value == 0.5
    assert entity._marke == dt_util.now().date().isoformat()


def test_ein_alter_stand_gilt_am_neuen_tag_nicht(sensoren, monkeypatch):
    """Nach einer langen Lücke gehört der Zuwachs nicht mehr zum neuen Tag."""
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "1210")
    entity._marke = "2020-01-01"
    spaeter = dt_util.utcnow() + sensoren.ableitungen.LUECKE_TAGESWECHSEL * 2
    monkeypatch.setattr(sensoren.ableitungen.dt_util, "utcnow", lambda: spaeter)
    _fortschreiben(entity, koordinator, "1230")
    assert entity.native_value == 0


def test_ein_kleinerer_stand_gilt_als_neuanfang(sensoren):
    """Tauscht jemand die Steuerung, beginnt ihr Zählwerk von vorn."""
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    vorher = entity._attr_last_reset
    _fortschreiben(entity, koordinator, "5")
    assert entity.native_value == 0
    # Ohne neuen Beginn zöge Home Assistant den Zuwachs des Tages von der Summe ab.
    assert entity._attr_last_reset > vorher


def test_ohne_wert_bleibt_die_ableitung_leer(sensoren):
    entity, _ = _ableitung(sensoren, {}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    assert entity.native_value is None


# ---------------------------------------------------------------------------
# Brennerstart als Bezugspunkt
# ---------------------------------------------------------------------------
def test_ohne_gelesenen_ausloeser_entsteht_kein_bezugspunkt(sensoren):
    """Erst wenn der Stand der Brennerstarts vorliegt, beginnt die Zählung."""
    entity, _ = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_start", ausloeser_oid=STARTS)
    entity._bezugspunkt_pruefen()
    assert entity.native_value is None


def test_ein_neuer_brennerstart_setzt_den_bezugspunkt_neu(sensoren):
    entity, koordinator = _ableitung(
        sensoren, {ZAEHLER: "1200", STARTS: "40"}, type="zaehler_start", ausloeser_oid=STARTS
    )
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "1203", starts="40")
    assert entity.native_value == 3

    _fortschreiben(entity, koordinator, "1203", starts="41")
    assert entity.native_value == 0


def test_der_bezugspunkt_steht_im_zustand(sensoren):
    """Nur so übersteht er einen Neustart von Home Assistant."""
    entity, _ = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    attribute = entity.extra_state_attributes
    assert attribute["basis"] == 1200
    assert attribute["marke"] == dt_util.now().date().isoformat()
    assert attribute["last_reset"]


# ---------------------------------------------------------------------------
# Was der Client daraus anlegt
# ---------------------------------------------------------------------------
@pytest.fixture
def client():
    from custom_components.heatnexus import client as modul

    c = modul.WindhagerHttpClient("192.0.2.10", "geheim")
    c.devices = [
        {
            "id": "SN1-stunden",
            "oid": ZAEHLER,
            "name": "Betriebsstunden",
            "state_class": "total_increasing",
            "unit": "h",
            "device_id": "SN1-3-0",
        },
        {
            "id": "SN1-starts",
            "oid": STARTS,
            "name": "Brennerstarts",
            "state_class": "total_increasing",
            "device_id": "SN1-3-0",
        },
        {"id": "SN1-kessel", "oid": "/1/60/0/0/7/0", "name": "Kesseltemperatur", "unit": "°C"},
    ]
    return c


def test_je_zaehler_entstehen_beide_ableitungen(client):
    """Nur der Bezugszähler selbst bekommt keinen Bezug auf sich."""
    client._abgeleitete_zaehler()
    neue = {d["id"]: d for d in client.devices if str(d.get("type", "")).startswith("zaehler_")}
    assert set(neue) == {"SN1-stunden-heute", "SN1-stunden-start", "SN1-starts-heute"}
    assert neue["SN1-stunden-heute"]["name"] == "Betriebsstunden heute"
    assert neue["SN1-stunden-start"]["name"] == "Betriebsstunden seit Start"
    assert neue["SN1-stunden-start"]["ausloeser_oid"] == STARTS


def test_eine_englische_ableitung_traegt_den_deutschen_namen_weiter(client):
    client.devices[0] = {
        **client.devices[0],
        "name": "Operating hours",
        "name_de": "Betriebsstunden",
    }
    client._abgeleitete_zaehler()
    heute = next(d for d in client.devices if d["id"] == "SN1-stunden-heute")
    assert heute["name"] == "Operating hours heute"
    assert heute["name_de"] == "Betriebsstunden heute"


def test_ableitungen_entstehen_abgeschaltet(client):
    """Sie kosten keinen Abruf, bis jemand sie einschaltet."""
    client._abgeleitete_zaehler()
    client.oids = {ZAEHLER, STARTS}
    client._compute_poll_oids()
    abgeleitet = [d for d in client.devices if str(d.get("type", "")).startswith("zaehler_")]
    assert abgeleitet and all(d["enabled_default"] is False for d in abgeleitet)


def test_eine_ableitung_bremst_ihre_quelle_nicht_aus(client):
    """Teilen sich zwei Deskriptoren eine Adresse, gilt die schnellste Klasse.

    Die Ableitung entsteht abgeschaltet und damit träge; ihre Quelle wird alle
    30 s gelesen und muss das bleiben.
    """
    client.devices = [
        {
            "id": "SN1-phase",
            "oid": "/1/60/0/2/1/0",
            "name": "Betriebsphase",
            "device_id": "SN1-3-0",
        },
        {
            "id": "SN1-phase-betriebsdauer",
            "oid": "/1/60/0/2/1/0",
            "name": "Betriebsdauer",
            "type": "betriebsdauer",
            "enabled_default": False,
            "device_id": "SN1-3-0",
        },
    ]
    client.oids = {"/1/60/0/2/1/0"}
    client._compute_poll_oids()
    assert client.poll_class["/1/60/0/2/1/0"] == "fast"

    # Derselbe Stand aus dem Zwischenspeicher darf nichts anderes ergeben.
    client.restore_discovery({"devices": client.devices, "poll_oids": list(client.poll_oids)})
    assert client.poll_class["/1/60/0/2/1/0"] == "fast"


def test_ein_messwert_bekommt_keine_ableitung(client):
    client._abgeleitete_zaehler()
    assert not any(d["id"].startswith("SN1-kessel-") for d in client.devices)


def test_ohne_startzaehler_gibt_es_nur_den_tageswert(client):
    """An einem Gerät ohne Startzähler fehlt der Bezugspunkt."""
    client.devices = [d for d in client.devices if d["id"] != "SN1-starts"]
    client._abgeleitete_zaehler()
    neue = [d["id"] for d in client.devices if str(d.get("type", "")).startswith("zaehler_")]
    assert neue == ["SN1-stunden-heute"]


# ---------------------------------------------------------------------------
# Andere Aggregate: Der Bezug hängt an der Datenpunktkennung, nicht am Kessel
# ---------------------------------------------------------------------------
@pytest.fixture
def waermepumpe():
    from custom_components.heatnexus import client as modul

    c = modul.WindhagerHttpClient("192.0.2.10", "geheim")
    c.devices = [
        {
            "id": "SN1-heizen",
            "oid": "/1/70/0/52/50/0",
            "name": "Betriebsstunden Heizen",
            "state_class": "total_increasing",
            "unit": "h",
            "device_id": "SN1-70-0",
        },
        {
            "id": "SN1-heizen-tag",
            "oid": "/1/70/0/52/51/0",
            "name": "Betriebsstunden Heizen heute",
            "state_class": "total_increasing",
            "unit": "h",
            "device_id": "SN1-70-0",
        },
        {
            "id": "SN1-starts",
            "oid": "/1/70/0/52/56/0",
            "name": "Anzahl Starts",
            "state_class": "total_increasing",
            "device_id": "SN1-70-0",
        },
    ]
    return c


def test_der_startzaehler_der_waermepumpe_ist_der_bezug(waermepumpe):
    """`52/56` zählt dort die Läufe, nicht `2/80`."""
    waermepumpe._abgeleitete_zaehler()
    neue = {
        d["id"]: d for d in waermepumpe.devices if str(d.get("type", "")).startswith("zaehler_")
    }
    assert neue["SN1-heizen-start"]["ausloeser_oid"] == "/1/70/0/52/56/0"


def _waermepumpe_mit(client_module, adressen: dict[str, str]):
    """Eine Wärmepumpe mit den genannten Zählern, in der Reihenfolge der Steuerung."""
    c = client_module.WindhagerHttpClient("192.0.2.10", "geheim")
    c.devices = [
        {
            "id": f"SN1-{adresse.replace('/', '-')}",
            "oid": f"/1/70/0/{adresse}/0",
            "name": name,
            "state_class": "total_increasing",
            "device_id": "SN1-70-0",
        }
        for adresse, name in adressen.items()
    ]
    c._abgeleitete_zaehler()
    return {
        d["oid"].split("/")[4] + "/" + d["oid"].split("/")[5]: d["ausloeser_oid"].split("/")[4:6]
        for d in c.devices
        if d.get("type") == "zaehler_start"
    }


def test_seit_start_folgt_der_betriebsart_des_zaehlers():
    """Der Kühlstart steht hinter „Anzahl Starts“; Heizen und Warmwasser zählen ab jedem Start."""
    from custom_components.heatnexus import client as modul

    bezug = _waermepumpe_mit(
        modul,
        {
            "52/56": "Anzahl Starts",
            "52/59": "Wärmemenge Heizen",
            "52/61": "Wärmemenge Warmwasser",
            "52/63": "Energiemenge Kühlen",
            "52/57": "Anzahl Starts Kühlen",
        },
    )
    assert bezug == {"52/59": ["52", "56"], "52/61": ["52", "56"], "52/63": ["52", "57"]}


def test_mit_heizstarts_zaehlt_heizen_ab_dem_heizstart():
    from custom_components.heatnexus import client as modul

    bezug = _waermepumpe_mit(
        modul,
        {
            "52/49": "Anzahl Starts Heizen",
            "52/59": "Wärmemenge Heizen",
            "52/61": "Wärmemenge Warmwasser",
            "52/57": "Anzahl Starts Kühlen",
        },
    )
    assert bezug == {"52/59": ["52", "49"], "52/61": ["52", "49"]}


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_ab_dem_heizstart_heisst_der_zusatz_seit_heizstart(sprache):
    """Die E-Heizung zählt ab dem Heizstart der Wärmepumpe; „seit Start“ hieße ihr eigener."""
    from custom_components.heatnexus import client as modul

    c = modul.WindhagerHttpClient("192.0.2.10", "geheim", sprache=sprache)
    c.devices = [
        {
            "id": f"SN1-{adresse.replace('/', '-')}",
            "oid": f"/1/70/0/{adresse}/0",
            "name": name,
            "state_class": "total_increasing",
            "device_id": "SN1-70-0",
        }
        for adresse, name in {
            "52/49": "Anzahl Starts Heizen",
            "52/59": "Wärmemenge Heizen",
            "52/57": "Anzahl Starts Kühlen",
            "52/63": "Energiemenge Kühlen",
            "59/71": "Anzahl Starts E-Heizung",
            "56/29": "Betriebsstunden E-Heizung",
        }.items()
    ]
    c._abgeleitete_zaehler()
    namen = {
        d["id"]: d.get("name_de") or d["name"]
        for d in c.devices
        if d.get("type") == "zaehler_start"
    }
    assert namen == {
        "SN1-52-59-start": "Wärmemenge Heizen seit Heizstart",
        "SN1-59-71-start": "Anzahl Starts E-Heizung seit Heizstart",
        "SN1-56-29-start": "Betriebsstunden E-Heizung seit Heizstart",
        "SN1-52-63-start": "Energiemenge Kühlen seit Start",
    }
    zusatz = {"de": "seit Heizstart", "en": "since heating start", "nl": "sinds start verwarming"}
    assert all(
        d["name"].endswith(zusatz[sprache])
        for d in c.devices
        if d.get("type") == "zaehler_start" and d["id"] != "SN1-52-63-start"
    )


def test_kein_zweiter_tageswert_neben_dem_der_anlage(waermepumpe):
    """Die Wärmepumpe führt „Betriebsstunden Heizen heute" selbst."""
    waermepumpe._abgeleitete_zaehler()
    neue = {d["id"] for d in waermepumpe.devices if str(d.get("type", "")).startswith("zaehler_")}
    assert "SN1-heizen-heute" not in neue
    assert "SN1-heizen-start" in neue


def test_ein_tageswert_der_anlage_bekommt_keine_ableitung(waermepumpe):
    """Er beginnt ohnehin jeden Tag von vorn."""
    waermepumpe._abgeleitete_zaehler()
    neue = {d["id"] for d in waermepumpe.devices if str(d.get("type", "")).startswith("zaehler_")}
    assert not any(kennung.startswith("SN1-heizen-tag") for kennung in neue)


# ---------------------------------------------------------------------------
# Auswahl: was angekreuzt ist, entsteht eingeschaltet
# ---------------------------------------------------------------------------
def test_ohne_auswahl_entstehen_alle_abgeschaltet(client):
    client._abgeleitete_zaehler()
    abgeleitet = [d for d in client.devices if str(d.get("type", "")).startswith("zaehler_")]
    assert abgeleitet and not any(d["enabled_default"] for d in abgeleitet)
    assert {k["id"] for k in client.zusatzkandidaten} == {d["id"] for d in abgeleitet}


def test_angekreuztes_entsteht_eingeschaltet(client):
    client.zusatzwerte = {"SN1-stunden-heute"}
    client._abgeleitete_zaehler()
    je_kennung = {
        d["id"]: d for d in client.devices if str(d.get("type", "")).startswith("zaehler_")
    }
    assert je_kennung["SN1-stunden-heute"]["enabled_default"] is True
    assert je_kennung["SN1-stunden-start"]["enabled_default"] is False


def test_eine_geaenderte_auswahl_wirkt_ohne_neues_einlesen(client):
    """Der Zwischenspeicher trägt alle Kandidaten; das Häkchen entscheidet beim Laden."""
    client._abgeleitete_zaehler()
    stand = client.export_discovery()

    frisch = type(client)("192.0.2.10", "geheim", zusatzwerte=["SN1-stunden-start"])
    frisch.restore_discovery(stand)
    je_kennung = {
        d["id"]: d for d in frisch.devices if str(d.get("type", "")).startswith("zaehler_")
    }
    assert je_kennung["SN1-stunden-start"]["enabled_default"] is True
    assert je_kennung["SN1-stunden-heute"]["enabled_default"] is False


def test_der_stundenzaehler_tritt_zurueck_wo_die_phase_misst(client):
    """Minutengenau schlägt stundengenau – sonst stünden zwei Antworten da."""
    client.devices.append(
        {
            "id": "SN1-phase",
            "oid": "/1/60/0/2/1/0",
            "name": "Betriebsphase",
            "enum": "2/1",
            "device_id": "SN1-3-0",
        }
    )
    client._abgeleitete_zaehler()
    neue = {d["id"] for d in client.devices if str(d.get("type", "")).startswith("zaehler_")}
    assert not any(k.startswith("SN1-stunden") for k in neue)
    # Der Zähler ohne Einheit bleibt: Startzahlen misst keine Phase.
    assert "SN1-starts-heute" in neue


# Home Assistant schreibt Attribute nur, solange eine Entität verfügbar ist.
# Ohne Wert entfernt und neu angelegt, fehlten `basis` und `marke` – die
# Ableitung begänne bei null.
def test_eine_ableitung_ohne_frischen_wert_bleibt_verfuegbar(sensoren):
    """Sonst verliert sie beim Wiederanlegen ihren Bezugspunkt."""
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    assert entity.native_value == 0

    # Die Anlage liefert nichts mehr – wie während einer Neuerkennung.
    koordinator.data["oids"][ZAEHLER] = None
    koordinator.last_update_success = True

    assert entity.available, "Ohne Verfügbarkeit gehen basis und marke verloren"
    assert entity.extra_state_attributes["basis"] == 1200.0


def test_ein_ganzzahliger_zaehler_bleibt_ganzzahlig(sensoren):
    """Brennerstarts heute: 1, nicht 1.0."""
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "1201")
    assert entity.native_value == 1
    assert type(entity.native_value) is int


# ---------------------------------------------------------------------------
# Nachtrag eines Gesamtzählers
# ---------------------------------------------------------------------------
def test_ein_nachtrag_aendert_den_tageswert_nicht(sensoren):
    """Der Bezugspunkt zieht mit; heute zählt weiter nur, was der Kessel lief."""
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "1207")
    entity.zaehler_nachgetragen(koordinator, ZAEHLER, 8200)
    _fortschreiben(entity, koordinator, "9408")
    assert entity.native_value == 8
    assert entity.extra_state_attributes["basis"] == 9400


def test_die_ruecknahme_eines_nachtrags_aendert_den_tageswert_nicht(sensoren):
    """Der Bezugspunkt geht mit hinunter; sonst gälte der kleinere Stand als Neubeginn."""
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "9400"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "9407")
    entity.zaehler_nachgetragen(koordinator, ZAEHLER, -8200, "1207", None)
    _fortschreiben(entity, koordinator, "1208")
    assert entity.native_value == 8
    assert entity.extra_state_attributes["basis"] == 1200


def test_die_ruecknahme_der_starts_beginnt_keinen_neuen_lauf(sensoren):
    entity, koordinator = _ableitung(
        sensoren, {ZAEHLER: "1200", STARTS: "6040"}, type="zaehler_start", ausloeser_oid=STARTS
    )
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "1203", starts="6040")
    entity.zaehler_nachgetragen(koordinator, STARTS, -6000, "40", None)
    _fortschreiben(entity, koordinator, "1204", starts="40")
    assert entity.native_value == 4


def test_ein_nachtrag_an_anderer_stelle_laesst_den_bezugspunkt_stehen(sensoren):
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    entity._bezugspunkt_pruefen()
    entity.zaehler_nachgetragen(object(), ZAEHLER, 8200)
    entity.zaehler_nachgetragen(koordinator, "/1/61/0/2/81/0", 8200)
    assert entity.extra_state_attributes["basis"] == 1200


def test_ein_nachtrag_der_starts_beginnt_keinen_neuen_lauf(sensoren):
    entity, koordinator = _ableitung(
        sensoren, {ZAEHLER: "1200", STARTS: "40"}, type="zaehler_start", ausloeser_oid=STARTS
    )
    entity._bezugspunkt_pruefen()
    _fortschreiben(entity, koordinator, "1203", starts="40")
    entity.zaehler_nachgetragen(koordinator, STARTS, 6000)
    _fortschreiben(entity, koordinator, "1204", starts="6040")
    assert entity.native_value == 4
    _fortschreiben(entity, koordinator, "1204", starts="6041")
    assert entity.native_value == 0


def test_eine_frisch_eingeschaltete_ableitung_hat_noch_keinen_bezugspunkt(sensoren):
    """Ohne gespeicherten Zustand und vor dem ersten Abruf steht nur der leere Bezugspunkt da."""
    entity, _ = _ableitung(sensoren, {}, type="zaehler_heute")
    assert entity.extra_state_attributes == {"basis": None, "marke": None, "last_reset": None}


# ---------------------------------------------------------------------------
# Neustart
# ---------------------------------------------------------------------------
async def _anmelden(hass, entity):
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    entity.entity_id = "sensor.pruefwert"
    entity.coordinator.config_entry = None
    # Ohne Konfigurationseintrag darf Home Assistant kein Gerät anlegen.
    entity._attr_device_info = None
    entity.coordinator.last_update_success = True
    plattform = MockEntityPlatform(hass, domain="sensor", platform_name="heatnexus")
    await plattform.async_add_entities([entity])
    entity._handle_coordinator_update()


@pytest.mark.parametrize("erreichbar", [True, False])
async def test_der_tageswert_uebersteht_den_neustart(hass, sensoren, erreichbar):
    """Nicht verfügbare Entitäten speichert Home Assistant ohne Attribute."""
    entity, koordinator = _ableitung(sensoren, {ZAEHLER: "1200"}, type="zaehler_heute")
    await _anmelden(hass, entity)
    koordinator.data["oids"][ZAEHLER] = "1207"
    koordinator.last_update_success = erreichbar
    entity._handle_coordinator_update()
    await entity.async_remove()

    danach, _ = _ableitung(sensoren, {ZAEHLER: "1208"}, type="zaehler_heute")
    await _anmelden(hass, danach)
    assert danach.native_value == 8


async def test_die_laufzeit_uebersteht_den_neustart_ohne_verbindung(hass, sensoren):
    def laufzeit():
        return _entitaet(
            sensoren.WindhagerLaufzeitSensor,
            {ZAEHLER: "3"},
            oid=ZAEHLER,
            type="laufzeit_heute",
            name="Laufzeit heute",
            laufphasen=[8],
        )

    entity, koordinator = laufzeit()
    await _anmelden(hass, entity)
    entity._heute = 42.0
    koordinator.last_update_success = False
    entity._handle_coordinator_update()
    await entity.async_remove()

    danach, _ = laufzeit()
    await _anmelden(hass, danach)
    assert danach.native_value == 42.0


@pytest.mark.parametrize(
    ("typ", "danach", "erwartet"),
    [
        ("laufzeit", "8", 0.0),
        ("laufzeit", "3", 30.0),
        ("laufzeit_heute", "8", 0.0),
        ("laufzeit_heute", "3", 0.0),
    ],
)
async def test_die_laufzeit_zaehlt_den_stillstand_nicht_mit(
    hass, sensoren, freezer, typ, danach, erwartet
):
    """Schon der erste Zustand nach dem Neustart stimmt, nicht erst der nach dem nächsten Abruf."""
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    await hass.config.async_set_time_zone("Europe/Berlin")

    async def start(phase):
        felder = {"oid": ZAEHLER, "type": typ, "name": "Laufzeit", "laufphasen": [8]}
        entity, _ = _entitaet(sensoren.WindhagerLaufzeitSensor, {ZAEHLER: phase}, **felder)
        entity.entity_id, entity._attr_device_info = "sensor.pruefwert", None
        entity.coordinator.config_entry, entity.coordinator.last_update_success = None, True
        plattform = MockEntityPlatform(hass, domain="sensor", platform_name="heatnexus")
        await plattform.async_add_entities([entity])
        return entity

    freezer.move_to("2026-12-31 21:00:00+01:00")
    entity = await start("8")
    for minute in range(0, 31, 10):
        freezer.move_to(f"2026-12-31 21:{minute:02d}:00+01:00")
        entity._handle_coordinator_update()
    await entity.async_remove()

    freezer.move_to("2027-01-01 09:00:00+01:00")
    await start(danach)

    assert float(hass.states.get("sensor.pruefwert").state) == erwartet


@pytest.mark.parametrize(
    ("danach_um", "starts", "typ", "erwartet"),
    [
        ("2026-12-31 22:00:00+01:00", "40", "zaehler_heute", 9.0),
        ("2027-01-01 09:00:00+01:00", "40", "zaehler_heute", 0.0),
        ("2027-01-01 09:00:00+01:00", "40", "zaehler_start", 9.0),
        ("2027-01-01 09:00:00+01:00", "41", "zaehler_start", 0.0),
    ],
)
async def test_nach_dem_neustart_gilt_der_bezug_sofort(
    hass, sensoren, freezer, danach_um, starts, typ, erwartet
):
    """Der erste Zustand am neuen Tag zeigt nicht den Zuwachs seit gestern."""
    from pytest_homeassistant_custom_component.common import MockEntityPlatform

    await hass.config.async_set_time_zone("Europe/Berlin")

    async def start(stunden, starts):
        felder = {"ausloeser_oid": STARTS} if typ == "zaehler_start" else {}
        entity, koordinator = _ableitung(
            sensoren, {ZAEHLER: stunden, STARTS: starts}, type=typ, **felder
        )
        entity.entity_id, entity._attr_device_info = "sensor.pruefwert", None
        koordinator.config_entry, koordinator.last_update_success = None, True
        plattform = MockEntityPlatform(hass, domain="sensor", platform_name="heatnexus")
        await plattform.async_add_entities([entity])
        return entity, koordinator

    freezer.move_to("2026-12-31 08:00:00+01:00")
    entity, koordinator = await start("1200", "40")
    entity._handle_coordinator_update()
    freezer.move_to("2026-12-31 21:00:00+01:00")
    koordinator.data["oids"][ZAEHLER] = "1207"
    entity._handle_coordinator_update()
    await entity.async_remove()

    freezer.move_to(danach_um)
    await start("1209", starts)

    assert float(hass.states.get("sensor.pruefwert").state) == erwartet


async def test_der_bezugspunkt_einer_frueheren_fassung_bleibt(hass, sensoren):
    from homeassistant.core import State
    from pytest_homeassistant_custom_component.common import mock_restore_cache

    marke = dt_util.now().date().isoformat()
    alt = State("sensor.pruefwert", "7", {"basis": 1200.0, "marke": marke})
    mock_restore_cache(hass, [alt])
    entity, _ = _ableitung(sensoren, {ZAEHLER: "1208"}, type="zaehler_heute")
    await _anmelden(hass, entity)
    assert entity.native_value == 8


@pytest.mark.parametrize("erreichbar", [True, False])
async def test_die_eigene_meldungsliste_uebersteht_den_neustart(hass, sensoren, erreichbar):
    """Gerade nach einem Ausfall sieht man nach, was war."""

    def liste():
        return _entitaet(
            sensoren.WindhagerMessageListSensor, {}, type="message_list", node_id="60", oid=None
        )

    entity, koordinator = liste()
    koordinator.data["status"] = {"60": "PUR 09E346"}
    await _anmelden(hass, entity)
    koordinator.last_update_success = erreichbar
    entity._handle_coordinator_update()
    await entity.async_remove()

    danach, _ = liste()
    await _anmelden(hass, danach)
    assert [m["code"] for m in danach.extra_state_attributes["meldungen"]] == [346]


@pytest.mark.parametrize(("vorher", "neu"), [("1", False), ("0", True)])
async def test_die_letzte_befuellung_uebersteht_einen_ausfall(hass, sensoren, vorher, neu):
    """Eine Freigabe, die schon vor dem Ausfall lief, beginnt danach nicht neu."""
    oid = "/1/60/0/39/107/0"

    def befuellung(wert):
        return _entitaet(
            sensoren.enum_sensor, {oid: wert}, type="enum_sensor", enum="39/107", oid=oid
        )

    entity, koordinator = befuellung("1")
    await _anmelden(hass, entity)
    beginn = entity._beginn
    koordinator.data["oids"][oid] = vorher
    entity._handle_coordinator_update()
    koordinator.last_update_success = False
    entity._handle_coordinator_update()
    await entity.async_remove()

    danach, _ = befuellung("1")
    await _anmelden(hass, danach)
    assert (danach._beginn != beginn) is neu


def test_eine_leere_tagesliste_ist_kein_taegliches_programm():
    import voluptuous as vol

    from custom_components.heatnexus.sensor.zeitprogramm import BLOCK_SCHEMA

    punkte = [{"time": "06:00", "value": 21}]
    assert "weekdays" not in BLOCK_SCHEMA({"switch_points": punkte})
    with pytest.raises(vol.Invalid):
        BLOCK_SCHEMA({"weekdays": [], "switch_points": punkte})
