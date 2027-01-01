"""Die schreibenden Plattformen.

**Warum es diese Datei gibt.** Bis 1.5.0-beta.1 hatte keine einzige Plattform,
die auf die Heizung *schreibt*, einen Test: `select`, `number`, `switch`,
`time`, `date` und `button` standen bei null Prozent Abdeckung. Bei einer
Integration, die einen Kessel steuert, ist das die falsche Stelle für eine
Lücke – geprüft war ausgerechnet das Ungefährliche (Schaubild 96 %,
Hilfsfunktionen 98 %).

Geprüft wird hier die **Umrechnung zwischen Home Assistant und der Anlage**:
Welche Zeichenkette geht an das Gerät, und was macht die Entität aus dem, was
zurückkommt. Das ist der Teil, an dem ein Fehler still bleibt und trotzdem
etwas verstellt.

Nicht geprüft wird die Home-Assistant-Verdrahtung (Plattform-Setup,
Entity-Registry) – dafür bräuchte es eine laufende Instanz, und die deckt
`test_client` bereits ab.
"""

from __future__ import annotations

import asyncio
from datetime import date as dt_date
from datetime import time as dt_time
from datetime import timedelta

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


class FakeClient:
    """Merkt sich, was geschrieben wurde – mehr braucht es nicht."""

    def __init__(self) -> None:
        """Leere Aufzeichnung anlegen."""
        self.geschrieben: list[tuple[str, str]] = []
        self.angemeldet: list[str] = []
        self.abgeschaltet: list[str] = []
        self.nach_dem_schreiben = None

    async def update(self, oid: str, wert: str) -> None:
        self.geschrieben.append((oid, wert))
        if self.nach_dem_schreiben is not None:
            self.nach_dem_schreiben(oid, wert)

    def steuerung_kennung(self) -> str:
        """Die Kennung aus den Seriennummern, wie sie der echte Client bildet."""
        return "SN1"

    def climate_oids(self, prefix: str) -> list[str]:
        return [f"{prefix}/1/1/0"]

    def leseabstand(self, oid: str) -> timedelta:
        return timedelta(minutes=1)

    def register_poll_oid(self, oid: str, klasse: str | None = None) -> None:
        self.angemeldet.append(oid)

    def unregister_poll_oid(self, oid: str, klasse: str | None = None) -> None:
        self.angemeldet.remove(oid)

    def entitaet_abgeschaltet(self, kennung: str) -> None:
        self.abgeschaltet.append(kennung)


class FakeCoordinator:
    """Das Nötigste, damit `CoordinatorEntity` und `geraet_info` laufen."""

    def __init__(self, werte: dict[str, str | None] | None = None) -> None:
        """Koordinator mit einem festen Satz Rohwerte."""
        self.client = FakeClient()
        self.erste_antwort = asyncio.Event()
        self.erste_antwort.set()
        self.data = {"oids": dict(werte or {}), "devices": [], "objects": {}, "status": {}}
        # Wie am echten Koordinator steht Geschriebenes sofort im Bestand.
        self.client.nach_dem_schreiben = self.data["oids"].__setitem__
        self.label = "Heizhaus"
        self.host = "192.0.2.10"
        self.neuron_id = "SN1"
        self.nachgefasst: list[list[str]] = []
        self.nachgelesen: list[list[str]] = []

    async def werte_nachlesen(self, oids) -> dict:
        self.nachgelesen.append(list(oids))
        return {}

    def nachfassen(self, oids, *_args, **_kwargs) -> None:
        self.nachgefasst.append(list(oids))

    def async_add_listener(self, *_args, **_kwargs):
        return lambda: None

    async def async_request_refresh(self) -> None:
        return None

    def meldungen_nachfassen(self) -> None:
        self.nachgefasst.append(["meldungsliste"])


def _beschreibung(**felder) -> dict:
    grund = {
        "id": "SN1-3-0-9-75-0",
        "oid": "/1/60/0/9/75/0",
        "name": "Prüfwert",
        "device_id": "SN1-3-0",
        "device_name": "PuroWIN",
    }
    grund.update(felder)
    return grund


def _entitaet(klasse, werte=None, **felder):
    koordinator = FakeCoordinator(werte)
    objekt = klasse(koordinator, _beschreibung(**felder))
    return objekt, koordinator


# ---------------------------------------------------------------------------
# select – Enums mit Lücken
# ---------------------------------------------------------------------------
@pytest.fixture
def select_klasse():
    from custom_components.heatnexus.select import WindhagerSelect

    return WindhagerSelect


def test_select_schreibt_die_zahl_nicht_die_beschriftung(select_klasse):
    """An das Gerät geht der Zahlenwert, nicht der Text der Auswahlliste."""
    entity, koordinator = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "1"},
        type="select",
        enum="3/50",
    )
    asyncio.run(entity.async_select_option("Standby"))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "0")]


def test_eine_einstellung_mit_neustart_sagt_es_im_attribut(select_klasse):
    entity, _ = _entitaet(select_klasse, {"/1/60/0/42/18/0": "1"}, type="select", neustart=True)
    assert entity.extra_state_attributes == {"neustart_erforderlich": True}


@pytest.mark.parametrize(("abgeschaltet", "erwartet"), [("user", ["SN1-3-0-9-75-0"]), (None, [])])
async def test_abschalten_legt_die_adresse_still(select_klasse, abgeschaltet, erwartet):
    """Nur abschalten, nicht entladen: Beim Neuladen bleibt die Adresse im Abruf."""
    from types import SimpleNamespace

    entity, koordinator = _entitaet(select_klasse, {}, type="select")
    entity.registry_entry = SimpleNamespace(disabled_by=abgeschaltet)
    koordinator.client.angemeldet.append("/1/60/0/9/75/0")
    await entity.async_will_remove_from_hass()
    assert koordinator.client.abgeschaltet == erwartet


def test_eine_gewoehnliche_einstellung_traegt_kein_neustart_attribut(select_klasse):
    entity, _ = _entitaet(select_klasse, {"/1/60/0/9/75/0": "1"}, type="select", enum="3/50")
    assert not entity.extra_state_attributes


def test_select_haelt_die_luecken_im_enum_aus(select_klasse):
    """Betriebswahl Puffer (20/15) kennt keinen Wert 5.

    Deshalb ist die Zuordnung ein Wörterbuch und keine Liste – über den Index
    gelesen wäre „Handbetrieb" (6) zu „Auto mit Zeitprogramm" (4) geworden.
    """
    entity, koordinator = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "6"},
        type="select",
        enum="20/15",
    )
    assert entity.current_option == "Handbetrieb"
    assert "Handbetrieb" in entity.options

    asyncio.run(entity.async_select_option("Pufferbetrieb"))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "3")]


def test_select_beschraenkt_sich_auf_die_gemeldeten_werte(select_klasse):
    """Meldet die Anlage `allowed`, gilt nur das – der Rest existiert dort nicht."""
    entity, _ = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "0"},
        type="select",
        enum="3/50",
        allowed=[0, 1, 4],
    )
    assert entity.options == ["Standby", "Programm 1", "Heizbetrieb"]
    assert "WW-Betrieb" not in entity.options


def test_select_waehlt_auch_einen_gemeldeten_wert_ohne_text(select_klasse):
    """Was die Anlage zulässt und die Tabelle nicht benennt, steht als „Wert n“ da."""
    entity, koordinator = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "9"},
        type="select",
        enum="9/75",
        allowed=[0, 1, 9],
    )
    assert entity.current_option == "Wert 9"
    assert entity.options == ["AUS", "EIN", "Wert 9"]

    asyncio.run(entity.async_select_option("Wert 9"))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "9")]


def test_select_nennt_einen_wert_ohne_text_in_seiner_sprache(select_klasse):
    entity, koordinator = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "9"},
        type="select",
        enum="9/75",
        allowed=[0, 1, 9],
        sprache="en",
    )
    assert entity.current_option == "Value 9"
    asyncio.run(entity.async_select_option("Value 9"))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "9")]


def test_select_schreibt_nichts_bei_unbekannter_option(select_klasse):
    """Eine Option, die es nicht gibt, geht nicht an die Anlage und wird gemeldet."""
    from custom_components.heatnexus.exceptions import WindhagerValueError

    entity, koordinator = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "0"},
        type="select",
        enum="3/50",
    )
    with pytest.raises(WindhagerValueError):
        asyncio.run(entity.async_select_option("Gibt es nicht"))
    assert koordinator.client.geschrieben == []


def test_select_ohne_wert_meldet_keine_auswahl(select_klasse):
    """Solange die Anlage schweigt, steht dort nichts – nicht der erste Eintrag."""
    entity, _ = _entitaet(select_klasse, {}, type="select", enum="3/50")
    assert entity.current_option is None
    assert not entity.extra_state_attributes


def test_select_fuehrt_einen_nicht_angebotenen_wert_als_attribut(select_klasse):
    """Home Assistant zeigt nur angebotene Optionen; der gemeldete Wert steht im Attribut."""
    entity, _ = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "0"},
        type="select",
        enum="3/50",
        allowed=[1, 4],
        neustart=True,
    )
    assert entity.current_option is None
    assert entity.extra_state_attributes == {
        "neustart_erforderlich": True,
        "rohwert": 0,
        "rohwert_text": "Standby",
    }


def test_select_ohne_klartext_fuer_einen_unbekannten_wert(select_klasse):
    """Kennt die Gerätedatenbank den Wert nicht, bleibt es bei der Zahl."""
    entity, _ = _entitaet(
        select_klasse, {"/1/60/0/9/75/0": "42"}, type="select", enum="3/50", allowed=[1, 4]
    )
    assert entity.extra_state_attributes == {"rohwert": 42}


def test_select_ohne_rohwert_bei_angebotenem_wert(select_klasse):
    entity, _ = _entitaet(
        select_klasse, {"/1/60/0/9/75/0": "1"}, type="select", enum="3/50", allowed=[1, 4]
    )
    assert entity.current_option == "Programm 1"
    assert not entity.extra_state_attributes


def test_select_protokolliert_jeden_fremden_wert_einmal(select_klasse, caplog):
    import logging

    entity, koordinator = _entitaet(
        select_klasse, {"/1/60/0/9/75/0": "0"}, type="select", enum="3/50", allowed=[1, 4]
    )
    with caplog.at_level(logging.INFO, logger="custom_components.heatnexus.select"):
        for wert in ("0", "7", "0", "7"):
            koordinator.data["oids"]["/1/60/0/9/75/0"] = wert
            assert entity.current_option is None
    gemeldet = [r for r in caplog.records if r.name == "custom_components.heatnexus.select"]
    assert [r.levelno for r in gemeldet] == [logging.INFO, logging.INFO]
    assert [r.args[0] for r in gemeldet] == [0, 7]


def test_der_rohwert_der_auswahl_ist_in_allen_sprachen_benannt(select_klasse):
    import json
    from pathlib import Path

    entity, _ = _entitaet(select_klasse, {}, type="select", enum="3/50")
    schluessel = entity.translation_key
    wurzel = Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus"
    for datei in ("strings.json", *sorted((wurzel / "translations").glob("*.json"))):
        texte = json.loads((wurzel / datei).read_text(encoding="utf-8"))
        attribute = texte["entity"]["select"][schluessel]["state_attributes"]
        assert attribute["rohwert"]["name"], datei
        assert attribute["rohwert_text"]["name"], datei


# ---------------------------------------------------------------------------
# number – Grenzen und Zahlenformat
# ---------------------------------------------------------------------------
@pytest.fixture
def number_klasse():
    from custom_components.heatnexus.number import WindhagerNumber

    return WindhagerNumber


def test_number_schreibt_ganze_zahlen_ohne_komma(number_klasse):
    """Schrittweite 1 heißt: „180", nicht „180.0".

    Die Anlage nimmt beides an, aber im Verlauf von Home Assistant stünde
    sonst ein anderer Text als der, den das Bediengerät zeigt.
    """
    entity, koordinator = _entitaet(
        number_klasse, {}, type="number", min=0, max=400, step=1, unit="min"
    )
    asyncio.run(entity.async_set_native_value(180.0))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "180")]


def test_number_kennt_keine_brennstofflieferung(number_klasse):
    """Eine Zahl der Anlage trägt das Merkmal Lieferung nicht und keinen Lieferdienst."""
    from custom_components.heatnexus.befund.brennstoff_entitaeten import VorratMerkmal

    entity, _ = _entitaet(number_klasse, {}, type="number", min=0, max=400, step=1)
    assert not (entity.supported_features or 0) & VorratMerkmal.LIEFERUNG
    assert not hasattr(entity, "async_geliefert")


def test_number_haelt_die_nachkommastelle_bei_feiner_schrittweite(number_klasse):
    """Behaglichkeit geht in 0,1 K – da darf nicht gerundet werden."""
    entity, koordinator = _entitaet(
        number_klasse, {}, type="number", min=-3, max=3, step=0.1, unit="K"
    )
    asyncio.run(entity.async_set_native_value(-1.5))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "-1.5")]


@pytest.mark.parametrize(
    ("eingabe", "erwartet"),
    [(999.0, "400"), (-50.0, "0"), (400.0, "400"), (0.0, "0")],
)
def test_number_beschneidet_auf_die_grenzen_der_anlage(number_klasse, eingabe, erwartet):
    """Über die Grenze hinaus wird nicht geschrieben, sondern gekappt.

    Die Oberfläche hält sie zwar ein, ein Dienstaufruf aus einer Automation
    aber nicht – und die Anlage quittiert einen Wert außerhalb ihres Bereichs
    mit einem Fehler, nicht mit einer Korrektur.
    """
    entity, koordinator = _entitaet(number_klasse, {}, type="number", min=0, max=400, step=1)
    asyncio.run(entity.async_set_native_value(eingabe))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", erwartet)]


def test_number_ohne_grenzen_der_anlage_bleibt_benutzbar(number_klasse):
    """Fehlen min/max/step, stehen sie als None im Deskriptor.

    `float(None)` würde beim Anlegen abbrechen und die ganze Plattform
    mitreißen – deshalb die Vorgabewerte.
    """
    from custom_components.heatnexus.number import OHNE_GRENZE

    entity, _ = _entitaet(number_klasse, {}, type="number", min=None, max=None, step=None)
    assert entity.native_min_value == -OHNE_GRENZE
    assert entity.native_max_value == OHNE_GRENZE
    assert entity.native_step == 1


@pytest.mark.parametrize(("eingabe", "erwartet"), [(150.0, "150"), (-5.0, "-5"), (2.4, "2")])
def test_number_ohne_bereich_schreibt_den_verlangten_wert(number_klasse, eingabe, erwartet):
    """Ohne gemeldeten Bereich entscheidet die Anlage; ein erfundener Bereich 0…100 kappt nicht."""
    entity, koordinator = _entitaet(number_klasse, {}, type="number", min=None, max=None, step=None)
    asyncio.run(entity.async_set_native_value(eingabe))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", erwartet)]


def test_number_weist_keine_zahl_ab(number_klasse):
    from homeassistant.exceptions import ServiceValidationError

    entity, koordinator = _entitaet(number_klasse, {}, type="number", min=None, max=None, step=None)
    with pytest.raises(ServiceValidationError):
        asyncio.run(entity.async_set_native_value(float("nan")))
    assert koordinator.client.geschrieben == []


def test_number_mit_nur_einer_grenze_kappt_nur_dort(number_klasse):
    entity, koordinator = _entitaet(number_klasse, {}, type="number", min=10, max=None, step=1)
    asyncio.run(entity.async_set_native_value(5.0))
    asyncio.run(entity.async_set_native_value(500.0))
    assert koordinator.client.geschrieben == [
        ("/1/60/0/9/75/0", "10"),
        ("/1/60/0/9/75/0", "500"),
    ]


def test_number_haelt_die_obergrenze_null(number_klasse):
    """Ein Bereich von -20 bis 0 endet bei 0, nicht bei der Vorgabe 100."""
    entity, koordinator = _entitaet(number_klasse, {}, type="number", min=-20, max=0, step=1)
    assert entity.native_max_value == 0
    asyncio.run(entity.async_set_native_value(50.0))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "0")]


def test_number_haelt_die_untergrenze_aus_text(number_klasse):
    """Grenzen kommen auch als Text; „0“ bleibt 0."""
    entity, _ = _entitaet(number_klasse, {}, type="number", min="0", max="0.5", step="0.01")
    assert (entity.native_min_value, entity.native_max_value) == (0, 0.5)
    assert entity.native_step == 0.01


@pytest.mark.parametrize(("eingabe", "erwartet"), [(0.25, "0.25"), (0.3, "0.30"), (1.0, "1.00")])
def test_number_schreibt_so_viele_stellen_wie_die_schrittweite(number_klasse, eingabe, erwartet):
    """Bei Schrittweite 0,01 wird 0,25 nicht auf 0,2 gerundet."""
    entity, koordinator = _entitaet(number_klasse, {}, type="number", min=0, max=2, step=0.01)
    asyncio.run(entity.async_set_native_value(eingabe))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", erwartet)]


# ---------------------------------------------------------------------------
# switch, button
# ---------------------------------------------------------------------------
def test_switch_schreibt_eins_und_null():
    from custom_components.heatnexus.switch import WindhagerSwitch

    entity, koordinator = _entitaet(WindhagerSwitch, {"/1/60/0/9/75/0": "0"}, type="switch")
    assert entity.is_on is False
    asyncio.run(entity.async_turn_on())
    asyncio.run(entity.async_turn_off())
    assert koordinator.client.geschrieben == [
        ("/1/60/0/9/75/0", "1"),
        ("/1/60/0/9/75/0", "0"),
    ]


def test_switch_ohne_wert_ist_weder_an_noch_aus():
    """Write-only-Datenpunkte melden nichts zurück – dann ist der Zustand offen."""
    from custom_components.heatnexus.switch import WindhagerSwitch

    entity, _ = _entitaet(WindhagerSwitch, {}, type="switch")
    assert entity.is_on is None


def test_button_schreibt_seinen_festen_wert():
    """Die Lagerraumbefüllung schreibt 7 auf 9/75, der Serviceausbrand 6.

    Beide hängen an derselben Adresse – verwechselte Werte hießen: statt zu
    befüllen brennt der Kessel eine Stunde lang aus.
    """
    from custom_components.heatnexus.button import WindhagerButton

    entity, koordinator = _entitaet(WindhagerButton, {}, type="button", press_value="7")
    asyncio.run(entity.async_press())
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "7")]


_ZUENDOPTION = "/1/65/0/46/100/0"
_ZUENDBEREIT = {"12/105": ("1",), "2/1": ("3", "6", "13")}


def _zuendtaste(werte: dict[str, str]):
    from custom_components.heatnexus.button import WindhagerButton

    return _entitaet(
        WindhagerButton,
        werte,
        type="button",
        oid=_ZUENDOPTION,
        press_value="2",
        freigabe=_ZUENDBEREIT,
    )


def test_eine_gesperrte_taste_ist_nicht_verfuegbar_und_schreibt_nichts():
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    entity, koordinator = _zuendtaste({"/1/65/0/12/105/0": "0", "/1/65/0/2/1/0": "3"})
    assert entity.available is False
    with pytest.raises(WindhagerWriteError):
        asyncio.run(entity.async_press())
    assert koordinator.client.geschrieben == []


def test_eine_freigegebene_taste_schreibt_ihren_wert():
    entity, koordinator = _zuendtaste({"/1/65/0/12/105/0": "1", "/1/65/0/2/1/0": "13"})
    asyncio.run(entity.async_press())
    assert koordinator.client.geschrieben == [(_ZUENDOPTION, "2")]


def test_die_freigabe_meldet_ihre_adressen_zum_abruf_an():
    entity, _ = _zuendtaste({})
    assert entity._freigabe_adressen == ["/1/65/0/12/105/0", "/1/65/0/2/1/0"]


@pytest.mark.parametrize(
    ("wert", "an"), [("4096", True), ("8192", False), ("12288", True), ("0", False)]
)
def test_ein_bit_der_aktorenmaske_zeigt_seinen_aktor(wert, an):
    from custom_components.heatnexus.binary_sensor import WindhagerBinarySensor

    entity, _ = _entitaet(
        WindhagerBinarySensor, {"/1/60/0/9/75/0": wert}, type="binary_sensor", bit=12
    )
    assert entity.is_on is an


@pytest.mark.parametrize(("wert", "an"), [("14", True), ("15", True), ("16", False), ("0", False)])
def test_ein_ein_aus_wert_auf_einer_aufzaehlung_folgt_seinen_werten(wert, an):
    from custom_components.heatnexus.binary_sensor import WindhagerBinarySensor

    entity, _ = _entitaet(
        WindhagerBinarySensor, {"/1/60/0/9/75/0": wert}, type="binary_sensor", an_bei=[14, 15]
    )
    assert entity.is_on is an


@pytest.mark.parametrize(
    ("werte", "an"),
    [
        ({"/1/60/0/2/9/0": "16"}, False),
        ({"/1/60/0/2/9/0": "16", "/1/60/0/2/2/0": "2"}, True),
        ({"/1/60/0/2/9/0": "16", "/1/60/0/22/50/0": "40"}, True),
        ({"/1/60/0/2/9/0": "15", "/1/60/0/22/50/0": "0"}, True),
        ({"/1/60/0/2/2/0": "0"}, False),
        ({}, None),
    ],
)
def test_weitere_quellen_schalten_den_ein_aus_wert_zusaetzlich_ein(werte, an):
    from custom_components.heatnexus.binary_sensor import WindhagerBinarySensor

    entity, _ = _entitaet(
        WindhagerBinarySensor,
        werte,
        type="binary_sensor",
        oid="/1/60/0/2/9/0",
        an_bei=[14, 15],
        oder=[{"adresse": "2/2", "bit": 1}, {"adresse": "22/50"}],
    )
    assert entity.is_on is an


def _pufferladung(werte):
    from custom_components.heatnexus.binary_sensor import WindhagerBinarySensor

    return _entitaet(
        WindhagerBinarySensor,
        werte,
        type="binary_sensor",
        oid="/1/60/0/2/9/0",
        an_bei=[14, 15],
        oder=[{"adresse": "2/2", "bit": 1}, {"adresse": "22/50"}],
    )


def test_ohne_eigenen_wert_bleibt_die_entitaet_mit_weiteren_quellen_verfuegbar():
    entity, koordinator = _pufferladung({"/1/60/0/22/50/0": "40"})
    koordinator.last_update_success = True
    assert entity.available is True
    assert entity.is_on is True


def test_nur_adressen_der_anlage_werden_zum_abruf_angemeldet():
    entity, koordinator = _pufferladung({})
    koordinator.client.oids = {"/1/60/0/2/9/0", "/1/60/0/2/2/0"}
    assert entity._zusaetzlich_im_abruf == ["/1/60/0/2/2/0"]


def test_button_ohne_angabe_schreibt_eins():
    from custom_components.heatnexus.button import WindhagerButton

    entity, koordinator = _entitaet(WindhagerButton, {}, type="button")
    asyncio.run(entity.async_press())
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "1")]


# ---------------------------------------------------------------------------
# time, date – die Formate der Anlage
# ---------------------------------------------------------------------------
def test_zeit_wird_als_hhmm_geschrieben_und_gelesen():
    from custom_components.heatnexus.time import WindhagerTime, parse_time

    assert parse_time("07:00") == dt_time(7, 0)
    assert parse_time("07:00:30") == dt_time(7, 0)
    assert parse_time("Unfug") is None
    assert parse_time(None) is None

    entity, koordinator = _entitaet(WindhagerTime, {"/1/60/0/9/75/0": "22:00"}, type="time")
    assert entity.native_value == dt_time(22, 0)

    asyncio.run(entity.async_set_value(dt_time(6, 30)))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "06:30")]


def test_datum_haelt_das_format_der_anlage():
    """Die Anlage schreibt TT.MM.JJJJ – nicht ISO.

    Ein ISO-Datum nimmt sie stillschweigend nicht an; das Urlaubsprogramm
    bliebe dann auf dem alten Stand.
    """
    from custom_components.heatnexus.date import WindhagerDate, parse_date

    assert parse_date("04.08.2026") == dt_date(2026, 8, 4)
    assert parse_date("2026-08-04") is None
    assert parse_date("-") is None
    assert parse_date(None) is None

    entity, koordinator = _entitaet(WindhagerDate, {"/1/60/0/9/75/0": "04.08.2026"}, type="date")
    assert entity.native_value == dt_date(2026, 8, 4)

    asyncio.run(entity.async_set_value(dt_date(2026, 12, 24)))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "24.12.2026")]


# ---------------------------------------------------------------------------
# binary_sensor – Drehzahl statt Zustand
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("wert", "erwartet"),
    [("0", False), ("1", True), ("100", True), ("42", True), (None, None)],
)
def test_binaersensor_zaehlt_jeden_wert_ueber_null_als_an(wert, erwartet):
    """Pumpen melden ihre Drehzahl, nicht 1 – „100" heißt läuft."""
    from custom_components.heatnexus.binary_sensor import WindhagerBinarySensor

    werte = {"/1/60/0/9/75/0": wert} if wert is not None else {}
    entity, _ = _entitaet(WindhagerBinarySensor, werte, type="binary_sensor")
    assert entity.is_on is erwartet


# ---------------------------------------------------------------------------
# Störungssensor – daran hängt die Automationsvorlage
# ---------------------------------------------------------------------------
def _stoerung(roh: str | None):
    from custom_components.heatnexus.binary_sensor import WindhagerStoerungBinarySensor

    entity, koordinator = _entitaet(
        WindhagerStoerungBinarySensor, {}, type="stoerung", node_id="60"
    )
    koordinator.data["status"] = {"60": roh}
    koordinator.last_update_success = True
    return entity


@pytest.mark.parametrize(
    ("roh", "an", "anzahl"),
    [("PUR 09  OK", False, 0), ("PUR 09E346", True, 1), (None, None, None)],
)
def test_stoerungssensor_folgt_der_meldung_der_anlage(roh, an, anzahl):
    """Kein FE01msg heißt: nichts wissen, nicht „keine Störung"."""
    entity = _stoerung(roh)
    assert entity.is_on is an
    assert (entity.extra_state_attributes or {}).get("anzahl") == anzahl


def test_stoerungssensor_nennt_den_klartext_im_attribut():
    """Die Vorlage schickt `stoerungstext` in die Benachrichtigung."""
    assert (
        _stoerung("PUR 09E346").extra_state_attributes["stoerungstext"] == "Verkleidungstür offen"
    )


def test_stoerungssensor_traegt_die_geraeteklasse_problem():
    """Nur damit lässt sich die Auswahl in der Vorlage darauf einschränken."""
    from homeassistant.components.binary_sensor import BinarySensorDeviceClass

    assert _stoerung("PUR 09  OK").device_class is BinarySensorDeviceClass.PROBLEM


def test_stoerungssensor_wird_nicht_gepollt():
    """Die Quelle ist die /1-Discovery; eine OID hat dieser Wert nicht."""
    from custom_components.heatnexus.binary_sensor import WindhagerStoerungBinarySensor

    assert WindhagerStoerungBinarySensor._register_poll_oid is False


# ---------------------------------------------------------------------------
# Gemeinsames Verhalten aller schreibenden Plattformen
# ---------------------------------------------------------------------------
def test_schreiben_wartet_keinen_vollen_durchlauf_ab():
    """Die eigene Adresse liest der Abruf nach; die Entität fordert weder sie noch einen Durchlauf an."""
    from custom_components.heatnexus.switch import WindhagerSwitch

    entity, koordinator = _entitaet(WindhagerSwitch, {}, type="switch")
    entity.hass = object()
    gerufen: list[str] = []
    koordinator.async_request_refresh = _merker(gerufen)
    koordinator.async_update_listeners = lambda: None
    koordinator.nachfassen = lambda oids, *_a, **_k: gerufen.append(oids[0])

    asyncio.run(entity.async_turn_on())
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "1")]
    assert gerufen == []


def _merker(liste: list[str]):
    async def _ruf() -> None:
        liste.append("refresh")

    return _ruf


def test_bedienbare_entitaeten_stellen_keinen_alten_wert_wieder_her():
    """Ein wiederhergestellter Sollwert wäre schlimmer als ein leeres Feld.

    Er sähe aus wie der Stand der Anlage, wäre aber der von vor dem Neustart.
    """
    from custom_components.heatnexus.number import WindhagerNumber
    from custom_components.heatnexus.select import WindhagerSelect
    from custom_components.heatnexus.switch import WindhagerSwitch

    for klasse in (WindhagerNumber, WindhagerSelect, WindhagerSwitch):
        assert klasse._wiederherstellbar is False, klasse.__name__


def test_alter_zustand_gilt_nur_bis_zum_ersten_eigenen_wert():
    """Fällt der Fühler nach dem ersten Wert aus, zeigt die Entität nicht mehr den Wert von vorher."""
    from custom_components.heatnexus.sensor import WindhagerTemperatureSensor

    sensor, koordinator = _entitaet(WindhagerTemperatureSensor, type="temperature")
    sensor.async_write_ha_state = lambda: None
    sensor._alter_zustand = "41.5"
    assert sensor.native_value == 41.5

    koordinator.data["oids"]["/1/60/0/9/75/0"] = "55.0"
    sensor._handle_coordinator_update()
    assert sensor.native_value == 55.0

    koordinator.data["oids"]["/1/60/0/9/75/0"] = None
    sensor._handle_coordinator_update()
    assert sensor.native_value is None


# `None` ist die Leermarke „-.-“ der Steuerung.
@pytest.mark.parametrize("marke", ["327.6", "-51.0", None])
def test_eine_ungueltig_marke_beendet_den_alten_zustand(marke):
    """Meldet die Anlage nach dem Neustart „Fühler fehlt“, gilt der Wert von vorher nicht mehr."""
    from custom_components.heatnexus.sensor import WindhagerTemperatureSensor

    sensor, koordinator = _entitaet(WindhagerTemperatureSensor, type="temperature")
    sensor.async_write_ha_state = lambda: None
    sensor._alter_zustand = "41.5"
    koordinator.last_update_success = True
    koordinator.data["oids"]["/1/60/0/9/75/0"] = marke
    sensor._handle_coordinator_update()
    assert sensor.native_value is None
    assert sensor.available is False


def test_bedienbare_entitaeten_bleiben_ohne_rueckmeldung_verfuegbar():
    """Write-only-Datenpunkte antworten beim Lesen mit 409.

    Wären sie deshalb „nicht verfügbar", ließe sich die Lagerraumbefüllung
    nie auslösen.
    """
    from custom_components.heatnexus.button import WindhagerButton
    from custom_components.heatnexus.number import WindhagerNumber
    from custom_components.heatnexus.select import WindhagerSelect
    from custom_components.heatnexus.switch import WindhagerSwitch

    for klasse in (WindhagerButton, WindhagerNumber, WindhagerSelect, WindhagerSwitch):
        assert klasse._require_value_for_available is False, klasse.__name__


def test_select_nimmt_die_zustandstexte_der_anlage(select_klasse):
    """Bei fremder Sprache benennt die Steuerung ihre Zustände selbst."""
    entity, _ = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "6"},
        type="select",
        enum="20/15",
        enum_texte={4: "Auto with timer", 6: "Manual"},
    )
    assert entity.current_option == "Manual"


def test_zustandstexte_ueberstehen_den_erkennungsstand(select_klasse):
    """Nach dem Ablegen als JSON sind die Schlüssel Text, nicht Zahl."""
    entity, _ = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "6"},
        type="select",
        enum="20/15",
        enum_texte={"4": "Auto with timer", "6": "Manual"},
    )
    assert entity.current_option == "Manual"


def test_der_kaminkehrer_schreibt_drei_auf_die_betriebswahl():
    """Betriebswahl 3 startet die Funktion; 6 und 7 sind andere Vorgänge."""
    from custom_components.heatnexus.button import WindhagerButton

    entity, koordinator = _entitaet(WindhagerButton, {}, type="button", press_value="3")
    asyncio.run(entity.async_press())
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "3")]


async def test_ein_schalter_mit_eigenen_werten(schalter_modul):
    """Eine Betriebswahl als Schalter: 3 heißt ein, 1 heißt aus."""
    entitaet, koordinator = _entitaet(
        schalter_modul.WindhagerSwitch,
        {"/1/60/0/9/75/0": "3"},
        oid="/1/60/0/9/75/0",
        name="Kaminkehrerbetrieb",
        type="switch",
        ein_wert="3",
        aus_wert="1",
    )

    assert entitaet.is_on is True

    await entitaet.async_turn_off()
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "1")]

    await entitaet.async_turn_on()
    assert koordinator.client.geschrieben[-1] == ("/1/60/0/9/75/0", "3")


async def test_ein_gewoehnlicher_schalter_bleibt_bei_eins_und_null(schalter_modul):
    """Ohne eigene Werte gilt weiterhin 1 und 0."""
    entitaet, koordinator = _entitaet(
        schalter_modul.WindhagerSwitch,
        {"/1/60/0/39/57/0": "0"},
        oid="/1/60/0/39/57/0",
        name="Aschetonne entleeren",
        type="switch",
    )

    assert entitaet.is_on is False

    await entitaet.async_turn_on()
    assert koordinator.client.geschrieben == [("/1/60/0/39/57/0", "1")]


KESSEL = "/1/60/0/9/75/0"
BETRIEBSART = "/1/60/0/2/59/0"


def _kesselschalter(schalter_modul, werte):
    """Der Schalter „Kessel“: schreibt die Betriebswahl, liest die Betriebsart."""
    entitaet, koordinator = _entitaet(
        schalter_modul.WindhagerSwitch,
        werte,
        oid=KESSEL,
        name="Kessel",
        type="switch",
        zustand_oid=BETRIEBSART,
        zustand_aus=[0, 1],
    )
    koordinator.async_update_listeners = lambda: None
    return entitaet, koordinator


@pytest.mark.parametrize(
    ("betriebsart", "an"),
    [("5", True), ("9", True), ("14", True), ("0", False), ("1", False)],
)
def test_der_kesselschalter_folgt_der_betriebsart(schalter_modul, betriebsart, an):
    """Die Betriebswahl meldet „-“; Ausgeschaltet (0) und Abschaltvorgang (1) heißen aus."""
    entitaet, _ = _kesselschalter(schalter_modul, {KESSEL: None, BETRIEBSART: betriebsart})
    assert entitaet.is_on is an


def test_eine_stehengebliebene_betriebswahl_ueberstimmt_die_betriebsart_nicht(schalter_modul):
    entitaet, _ = _kesselschalter(schalter_modul, {KESSEL: "3", BETRIEBSART: "0"})
    assert entitaet.is_on is False


def test_ohne_betriebsart_gilt_die_betriebswahl(schalter_modul):
    entitaet, _ = _kesselschalter(schalter_modul, {KESSEL: "0", BETRIEBSART: None})
    assert entitaet.is_on is False


async def test_der_kesselschalter_zeigt_das_ausschalten_bis_die_betriebsart_folgt(schalter_modul):
    """Bis die Anlage den Auftrag umsetzt, steht der Schalter auf dem geschriebenen Wert."""
    entitaet, koordinator = _kesselschalter(schalter_modul, {KESSEL: None, BETRIEBSART: "5"})

    await entitaet.async_turn_off()
    assert koordinator.client.geschrieben == [(KESSEL, "0")]
    assert entitaet.is_on is False

    koordinator.data["oids"].update({KESSEL: None, BETRIEBSART: "1"})
    assert entitaet.is_on is False


async def test_nimmt_die_anlage_das_ausschalten_nicht_an_gilt_wieder_die_betriebsart(
    schalter_modul, monkeypatch
):
    monkeypatch.setattr(schalter_modul, "VORMERK_MAX_ALTER_S", 0)
    entitaet, _ = _kesselschalter(schalter_modul, {KESSEL: None, BETRIEBSART: "5"})

    await entitaet.async_turn_off()
    assert entitaet.is_on is True


async def test_der_kesselschalter_meldet_die_betriebsart_zum_abruf_an(schalter_modul, monkeypatch):
    """Auch wenn der Sensor „Betriebsart“ abgeschaltet ist, wird sie gelesen."""

    async def nichts(_self) -> None:
        return None

    monkeypatch.setattr(schalter_modul.WindhagerEntity, "async_added_to_hass", nichts)
    monkeypatch.setattr(schalter_modul.WindhagerEntity, "async_will_remove_from_hass", nichts)
    entitaet, koordinator = _kesselschalter(schalter_modul, {})

    await entitaet.async_added_to_hass()
    assert koordinator.client.angemeldet == [BETRIEBSART]
    await entitaet.async_will_remove_from_hass()
    assert koordinator.client.angemeldet == []


def _kesselwahl(werte, *, betriebsart_bekannt=True):
    """Die Auswahl „Betriebswahl“ des Kessels, wie die Plattform sie anlegt."""
    from custom_components.heatnexus import select

    entitaet, koordinator = _entitaet(
        select._auswahl, werte, oid=KESSEL, type="select", enum="9/75", allowed=[0, 1, 2, 3, 4, 5]
    )
    if betriebsart_bekannt:
        koordinator.data["devices"] = [{"oid": BETRIEBSART}]
    return entitaet, koordinator


@pytest.mark.parametrize(
    ("betriebswahl", "betriebsart", "text"),
    [
        ("0", "5", "EIN"),
        ("3", "5", "EIN"),
        ("1", "0", "AUS"),
        ("1", "1", "AUS"),
        ("0", "8", "Handbetrieb"),
        ("1", "9", "Kaminkehrer"),
        ("0", "2", "AUS"),
        ("1", "2", "EIN"),
        ("0", None, "AUS"),
    ],
)
def test_die_betriebswahl_des_kessels_folgt_der_betriebsart(betriebswahl, betriebsart, text):
    """`9/75` behält einen alten Befehl; bei Pufferbetrieb (2) und ohne Betriebsart gilt sie selbst."""
    entitaet, _ = _kesselwahl({KESSEL: betriebswahl, BETRIEBSART: betriebsart})
    assert entitaet.current_option == text


async def test_die_betriebswahl_des_kessels_zeigt_das_geschriebene_bis_zum_ablauf(monkeypatch):
    from custom_components.heatnexus import select

    entitaet, koordinator = _kesselwahl({KESSEL: "0", BETRIEBSART: "5"})
    await entitaet.async_select_option("AUS")
    assert koordinator.client.geschrieben == [(KESSEL, "0")]
    assert entitaet.current_option == "AUS"

    monkeypatch.setattr(select, "VORMERK_MAX_ALTER_S", 0)
    assert entitaet.current_option == "EIN"


@pytest.mark.parametrize("plattform", ["select", "switch"])
async def test_nach_abgelehntem_schreiben_gilt_weiter_die_betriebsart(
    schalter_modul, monkeypatch, plattform
):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    async def ablehnen(_oid, _wert):
        raise WindhagerWriteError

    werte = {KESSEL: "0", BETRIEBSART: "5"}
    if plattform == "select":
        entitaet, koordinator = _kesselwahl(werte)
        schreiben = entitaet.async_select_option("Handbetrieb")
    else:
        entitaet, koordinator = _kesselschalter(schalter_modul, werte)
        schreiben = entitaet.async_turn_on()
    monkeypatch.setattr(koordinator.client, "update", ablehnen)
    with pytest.raises(WindhagerWriteError):
        await schreiben
    if plattform == "select":
        assert entitaet.current_option == "EIN"
    else:
        assert entitaet.is_on is True


@pytest.mark.parametrize(("bekannt", "erwartet"), [(True, [BETRIEBSART]), (False, [])])
async def test_die_betriebswahl_des_kessels_meldet_die_betriebsart_an(
    monkeypatch, bekannt, erwartet
):
    """Nur eine Betriebsart, die die Anlage führt, kommt in den Abruf."""
    from custom_components.heatnexus import select

    async def nichts(_self) -> None:
        return None

    monkeypatch.setattr(select.WindhagerEntity, "async_added_to_hass", nichts)
    monkeypatch.setattr(select.WindhagerEntity, "async_will_remove_from_hass", nichts)
    entitaet, koordinator = _kesselwahl({}, betriebsart_bekannt=bekannt)

    await entitaet.async_added_to_hass()
    assert koordinator.client.angemeldet == erwartet
    await entitaet.async_will_remove_from_hass()
    assert koordinator.client.angemeldet == []


@pytest.fixture(scope="module")
def schalter_modul():
    from custom_components.heatnexus import switch

    return switch


# ---------------------------------------------------------------------------
# Climate: gezielt nachlesen statt vollem Durchlauf
# ---------------------------------------------------------------------------
async def test_die_climate_entitaet_liest_nur_ihre_eigenen_werte_nach():
    """Die Oberfläche fasst nach einer Bedienung mehrfach nach.

    Ein vollständiger Durchlauf dauert auf einer trägen Anlage deutlich länger.
    """
    from custom_components.heatnexus import climate as modul

    entitaet, koordinator = _entitaet(
        modul.WindhagerThermostatClimate, {}, prefix="/1/15/0", id="SN1-15-0-1-1-0"
    )
    await entitaet.async_update()

    assert koordinator.nachgelesen == [["/1/15/0/1/1/0"]]


def test_select_macht_doppelte_beschriftungen_unterscheidbar(select_klasse):
    entity, koordinator = _entitaet(
        select_klasse,
        {"/1/60/0/9/75/0": "6"},
        type="select",
        enum_texte={4: "Auto", 6: "Auto"},
    )
    assert len(set(entity.options)) == len(entity.options) == 2
    assert entity.current_option == "Auto (6)"
    asyncio.run(entity.async_select_option("Auto (6)"))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", "6")]


@pytest.mark.parametrize(
    ("schritt", "eingabe", "erwartet"),
    [(5, 12.0, "10"), (5, 13.0, "15"), (0.5, 20.3, "20.5"), (0.1, 0.30000000000000004, "0.3")],
)
def test_number_rundet_auf_die_schrittweite(number_klasse, schritt, eingabe, erwartet):
    """Ein Dienstaufruf hält die Schrittweite nicht ein; die Anlage lehnt Zwischenwerte ab."""
    entity, koordinator = _entitaet(number_klasse, {}, type="number", min=0, max=100, step=schritt)
    asyncio.run(entity.async_set_native_value(eingabe))
    assert koordinator.client.geschrieben == [("/1/60/0/9/75/0", erwartet)]
