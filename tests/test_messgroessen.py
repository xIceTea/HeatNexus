"""Einheiten, Geräteklassen, Statistik und Poll-Takt.

Vor 1.1.0 bekam nur ein °C-Wert eine Geräteklasse; alles andere lief als
namenloser Zahlensensor ohne Langzeitverlauf. Und der Poll-Takt stimmte nur
beim voreingestellten Intervall von 30 Sekunden.
"""

from __future__ import annotations

import pytest


def _sensor(**felder):
    beschreibung = {"type": "sensor", "name": "Wert", "unit": None}
    beschreibung.update(felder)
    return beschreibung


# ---------------------------------------------------------------------------
# Einheiten
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("geraet", "erwartet"),
    [
        ("m^3/h", "m³/h"),
        ("U/min", "rpm"),
        ("°C", "°C"),
        ("%", "%"),
        ("h", "h"),
        ("L/h", "L/h"),
        ("g", "g"),
        ("ms", "ms"),
    ],
)
def test_einheit_wird_auf_ha_schreibweise_gebracht(helpers, geraet, erwartet):
    assert helpers.messgroesse(_sensor(unit=geraet))["unit"] == erwartet


def test_ziffernfolge_ist_keine_einheit(helpers):
    """Die Anlage meldet für Datum und Uhrzeit die Formatkennungen 20 und 21."""
    assert helpers.messgroesse(_sensor(unit="20"))["unit"] is None


def test_unbekannte_einheit_bleibt_stehen(helpers):
    """Lieber die Angabe der Anlage als gar keine."""
    beschreibung = helpers.messgroesse(_sensor(unit="Impulse"))
    assert beschreibung["unit"] == "Impulse"
    assert beschreibung.get("device_class") is None


# ---------------------------------------------------------------------------
# Geräteklasse und Statistik
# ---------------------------------------------------------------------------
def test_leistung_bekommt_geraeteklasse_und_statistik(helpers):
    beschreibung = helpers.messgroesse(_sensor(name="Kesselleistung", unit="kW"))
    assert beschreibung["device_class"] == "power"
    assert beschreibung["state_class"] == "measurement"


def test_kelvin_ist_keine_temperatur(helpers):
    """K steht hier für eine Überhöhung, nicht für eine absolute Temperatur."""
    beschreibung = helpers.messgroesse(_sensor(name="WW-Überhöhung", unit="K"))
    assert beschreibung["device_class"] is None
    assert beschreibung["state_class"] == "measurement"


@pytest.mark.parametrize("typ", ["sensor", "number"])
def test_eine_hysterese_in_grad_celsius_ist_eine_differenz_in_kelvin(helpers, typ):
    beschreibung = helpers.messgroesse(_sensor(name="Hysterese Ausschalten", unit="°C", type=typ))
    assert beschreibung["unit"] == "K"
    assert beschreibung["device_class"] is None


def test_jede_einheit_passt_zu_ihrer_geraeteklasse():
    """Die ganze Tabelle gegen die Vorgaben von Home Assistant halten.

    Eine Geräteklasse erlaubt nur bestimmte Einheiten. Passt beides nicht
    zusammen, meldet Home Assistant das erst beim Start einer echten Anlage
    als Warnung — hier fiel es niemandem auf, weil unsere Prüfungen die
    Tabelle nur gegen sich selbst hielten. Diese Prüfung vergleicht sie mit
    dem, was Home Assistant tatsächlich zulässt.
    """
    from homeassistant.components.sensor.const import DEVICE_CLASS_UNITS, SensorDeviceClass

    from custom_components.heatnexus.const import EINHEITEN

    for geraeteeinheit, (einheit, klasse, _statistik, _stellen) in EINHEITEN.items():
        if klasse is None:
            continue
        erlaubt = DEVICE_CLASS_UNITS.get(SensorDeviceClass(klasse))
        if erlaubt is None:
            continue
        assert einheit in {str(e) for e in erlaubt}, (
            f"{geraeteeinheit} -> {einheit} ist für die Geräteklasse {klasse} nicht zulässig"
        )


def test_tonnen_bleiben_ohne_geraeteklasse(helpers):
    """Home Assistant lässt für `weight` nur bis Kilogramm zu.

    Mit Geräteklasse wies es den Brennstoffverbrauch beim Start mit einer
    Warnung ab. Die Einheit der Anlage bleibt trotzdem stehen, sonst zeigte
    Home Assistant eine andere Zahl an als das InfoWIN.
    """
    beschreibung = helpers.messgroesse(_sensor(name="Brennstoffverbrauch gesamt", unit="t"))
    assert beschreibung["unit"] == "t"
    assert beschreibung["device_class"] is None
    assert beschreibung["state_class"] == "total_increasing"


def test_kilogramm_behaelt_seine_geraeteklasse(helpers):
    """Die Grenze liegt bei der Einheit, nicht bei der Größe."""
    beschreibung = helpers.messgroesse(_sensor(name="Pelletsvorrat", unit="kg"))
    assert beschreibung["device_class"] == "weight"


@pytest.mark.parametrize(
    ("name", "klasse"),
    [
        ("Soll-Brennstoffmenge", "measurement"),
        ("Brennstoffmenge bis Reinigung", "measurement"),
        ("Datenpunkt 43/15", "measurement"),
        ("Brennstoffmenge seit letzter Reinigung", "total_increasing"),
        ("Brennstoffverbrauch gesamt", "total_increasing"),
    ],
)
def test_kilogramm_zaehlen_nur_bei_einem_zaehler_hoch(helpers, name, klasse):
    """Eine sinkende Restmenge gälte als Zähler bei jedem Abruf als zurückgesetzt."""
    assert helpers.messgroesse(_sensor(name=name, unit="kg"))["state_class"] == klasse


def test_zaehler_wird_zur_summe(helpers):
    beschreibung = helpers.messgroesse(_sensor(name="Betriebsstunden gesamt", unit="h"))
    assert beschreibung["state_class"] == "total_increasing"


def test_ein_zaehler_ohne_einheit_zaehlt_trotzdem(helpers):
    """Brennerstarts haben keine Einheit – und sind trotzdem ein Zählerstand.

    Ohne Statistikklasse führt der Rekorder keinen Langzeitverlauf; „wie oft
    hat der Kessel diesen Monat gestartet" wäre dann nicht zu beantworten.
    """
    beschreibung = helpers.messgroesse(_sensor(name="Brennerstarts", unit=None))
    assert beschreibung["state_class"] == "total_increasing"


def test_ein_englischer_zaehler_wird_am_deutschen_namen_erkannt(helpers):
    """Der angezeigte Name folgt der Sprache, die Einstufung dem deutschen Namen."""
    starts = helpers.messgroesse(_sensor(name="Burner starts", name_de="Brennerstarts"))
    stunden = helpers.messgroesse(
        _sensor(name="Operating hours total", name_de="Betriebsstunden gesamt", unit="h")
    )
    assert starts["state_class"] == "total_increasing"
    assert stunden["state_class"] == "total_increasing"


def test_ein_messwert_ohne_einheit_bleibt_ohne_statistik(helpers):
    """Ein Zustand ohne Einheit ist kein Zähler."""
    assert helpers.messgroesse(_sensor(name="Betriebsphase", unit=None)).get("state_class") is None


@pytest.mark.parametrize("name", ["COP aktuell", "Ø COP Heizen heute", "Grenz-COP"])
def test_eine_leistungszahl_ohne_einheit_ist_ein_messwert(helpers, name):
    """Ohne Statistikklasse zeigt Home Assistant „3.6“ als Text und zeichnet keine Kurve."""
    beschreibung = helpers.messgroesse(_sensor(name=name, unit=None))
    assert beschreibung["state_class"] == "measurement"
    assert beschreibung["precision"] == 1


def test_restlaufzeit_bleibt_messwert(helpers):
    """Sie zählt herunter – als Summe wäre ihr Verlauf unbrauchbar."""
    beschreibung = helpers.messgroesse(_sensor(name="Laufzeit bis Ascheentleerung", unit="h"))
    assert beschreibung["state_class"] == "measurement"


@pytest.mark.parametrize(
    ("name", "einheit", "erwartet"),
    [
        ("Betriebsstunden bis Wartung", "h", "measurement"),
        ("Betriebsstunden bis Hauptreinigung", "h", "measurement"),
        ("Betriebsstunden bis Reinigungsausbrand", "h", "measurement"),
        ("Durchfluss Wärmemengenzähler", "l/h", "measurement"),
        ("Durchfluss Wärmemengenzähler", None, None),
        ("Temperatur Verbraucher unten TUx", "°C", "measurement"),
        ("Energiezähler Wärmepumpe Wirkleistung", "kW", "measurement"),
        ("Bitmuster für Auswahl Wärmemengenzähler (43-103)", None, None),
        ("Offset FLOW Wärmemengenzähler", "%", "measurement"),
        ("Länge Solarleitung gesamt", None, None),
    ],
)
def test_kein_zaehler_trotz_zaehlerwort(helpers, name, einheit, erwartet):
    """Restzeiten, Raten, Temperaturen und Einstellwerte laufen nicht nur nach oben."""
    assert helpers.messgroesse(_sensor(name=name, unit=einheit)).get("state_class") == erwartet


@pytest.mark.parametrize(
    ("name", "einheit"),
    [
        ("Betriebsstunden", "h"),
        ("Brennerstunden", "h"),
        ("Brennstoffverbrauch gesamt", "t"),
        ("Wärmemengenzähler", "kWh"),
        ("Laufzeit Sekundärzündung gesamt", "h"),
        ("Staubabscheider Kurzschlusszähler", None),
    ],
)
def test_echte_zaehler_bleiben_summe(helpers, name, einheit):
    assert (
        helpers.messgroesse(_sensor(name=name, unit=einheit))["state_class"] == "total_increasing"
    )


def test_kuratierte_angabe_hat_vorrang(helpers):
    beschreibung = helpers.messgroesse(
        _sensor(name="Brennstoffverbrauch", unit="h", state_class="total")
    )
    assert beschreibung["state_class"] == "total"


def test_zahlenfeld_bekommt_keine_statistik(helpers):
    """Ein bedienbares Feld ist kein Messwert."""
    beschreibung = helpers.messgroesse(
        {"type": "number", "name": "Sollwert", "unit": "°C", "step": 0.5}
    )
    assert beschreibung["device_class"] == "temperature"
    assert beschreibung.get("state_class") is None


def test_enum_bleibt_unberuehrt(helpers):
    beschreibung = helpers.messgroesse({"type": "enum_sensor", "name": "Betriebsart", "unit": "%"})
    assert beschreibung["unit"] == "%"
    assert beschreibung.get("device_class") is None


# ---------------------------------------------------------------------------
# Anzeigegenauigkeit
# ---------------------------------------------------------------------------
def test_genauigkeit_folgt_der_schrittweite(helpers):
    beschreibung = helpers.messgroesse(_sensor(name="Strom", unit="A", step="0.01"))
    assert beschreibung["precision"] == 2


def test_genauigkeit_ohne_schrittweite_aus_der_tabelle(helpers):
    assert helpers.messgroesse(_sensor(name="Drehzahl", unit="U/min"))["precision"] == 0


# ---------------------------------------------------------------------------
# Schreibschutz
# ---------------------------------------------------------------------------
def test_schreibgeschuetzte_temperatur_bleibt_temperatur(helpers):
    """Der häufigste Fall: Die Anlage meldet fast alles als Zahlenbereich."""
    assert helpers.lesetyp("number", "°C") == "temperature"


def test_schreibgeschuetzte_zahl_wird_sensor(helpers):
    assert helpers.lesetyp("number", "%") == "sensor"
    assert helpers.lesetyp("number", None) == "sensor"


def test_schalter_mit_einheit_ist_ein_zaehler(helpers):
    assert helpers.lesetyp("switch", "min") == "sensor"
    assert helpers.lesetyp("switch", None) == "binary_sensor"


@pytest.mark.parametrize(
    ("typ", "erwartet"),
    [("select", "enum_sensor"), ("time", "string_sensor")],
)
def test_uebrige_ruecksstufungen(helpers, typ, erwartet):
    assert helpers.lesetyp(typ, None) == erwartet


# ---------------------------------------------------------------------------
# Poll-Takt
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("intervall", "schnell", "normal", "langsam"),
    [
        (30, 1, 4, 30),  # Voreinstellung: 30 s, 2 min, 15 min
        (15, 2, 8, 60),
        (60, 1, 2, 15),
        (300, 1, 1, 3),  # nicht 30 – das wären zweieinhalb Stunden gewesen
    ],
)
def test_poll_takt_haengt_am_intervall(helpers, intervall, schnell, normal, langsam):
    takte = helpers.poll_takte(intervall)
    assert (takte["fast"], takte["normal"], takte["slow"]) == (schnell, normal, langsam)


def test_poll_takt_ohne_angabe_nutzt_die_voreinstellung(helpers):
    assert helpers.poll_takte(None) == helpers.poll_takte(helpers.UPDATE_INTERVAL)


@pytest.mark.parametrize("intervall", [15, 30, 60, 120, 300])
def test_langsame_klasse_bleibt_unter_einer_stunde(helpers, intervall):
    """Egal wie eingestellt: Ein träger Wert darf nicht veralten."""
    assert helpers.poll_takte(intervall)["slow"] * intervall <= 3600
