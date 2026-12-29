"""Die einmalige Umstellung auf dauerhafte Kennungen.

`migration.py` ist der gefährlichste Code des Projekts: Er schreibt die
Entity-Registry von Home Assistant um. Geht dabei etwas schief, verliert der
Nutzer eigene Namen, Bereichszuordnung, Verlauf und Automationen – und merkt
es erst Wochen später.

Bis heute stand die Datei bei 19 % Abdeckung. Geprüft wird deshalb vor allem,
was **nicht** passieren darf:

* nichts anlegen, nichts löschen – nur umbenennen,
* eine bereits umgestellte Anlage nicht ein zweites Mal anfassen,
* eine vom Nutzer selbst benannte Entität in Ruhe lassen,
* bei belegtem Zielnamen lieber nichts tun als einen Zähler anhängen.

Gearbeitet wird mit den echten Registries von Home Assistant, nicht mit
Attrappen: Eine nachgebaute Registry würde genau die Eigenschaften nicht
haben, um die es hier geht.
"""

from __future__ import annotations

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.fixture
def migration():
    """Das Modul – es zieht Home Assistant nach."""
    from custom_components.heatnexus import migration as modul

    return modul


def _beschreibung(alt_geraet, neu_geraet, alt_id, neu_id) -> dict:
    return {
        "alt_device_id": alt_geraet,
        "device_id": neu_geraet,
        "alt_id": alt_id,
        "id": neu_id,
        "name": "Kesseltemperatur Ist",
        "device_name": "PuroWIN",
    }


class FakeCoordinator:
    """Nur die Beschreibungen, mehr liest die Umstellung nicht."""

    def __init__(self, beschreibungen):
        """Beschreibungen bereitstellen."""
        self.data = {"devices": list(beschreibungen)}


# ---------------------------------------------------------------------------
# Beschreibungen einsammeln
# ---------------------------------------------------------------------------
def test_ohne_beschreibungen_passiert_nichts(migration, hass):
    """Solange die Anlage nicht gelesen ist, wird nichts umgestellt.

    Sonst liefe die Umstellung auf einem halb gefüllten Stand und ließe die
    Hälfte der Entitäten mit der alten Kennung zurück.
    """
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraete = dr.async_get(hass)
    entitaeten = er.async_get(hass)
    geraete.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "192-168-178-100-1-60-0")},
        name="PuroWIN",
    )
    entitaeten.async_get_or_create(
        "sensor", DOMAIN, "192-168-178-100-1-60-0-0-7-0", config_entry=eintrag
    )

    def stand():
        return (
            sorted(
                (g.id, sorted(g.identifiers))
                for g in dr.async_entries_for_config_entry(geraete, eintrag.entry_id)
            ),
            sorted(
                (e.entity_id, e.unique_id)
                for e in er.async_entries_for_config_entry(entitaeten, eintrag.entry_id)
            ),
        )

    vorher = stand()
    migration.async_kennungen_umstellen(hass, eintrag, {"a": FakeCoordinator([])})

    assert stand() == vorher


def test_beschreibungen_kommen_aus_allen_koordinatoren(migration):
    """Zwei Anlagen, zwei Koordinatoren – beide zählen."""
    a = FakeCoordinator([_beschreibung("alt1", "neu1", "e_alt1", "e_neu1")])
    b = FakeCoordinator([_beschreibung("alt2", "neu2", "e_alt2", "e_neu2")])
    alle = migration._beschreibungen({"a": a, "b": b})
    assert len(alle) == 2


def test_koordinator_ohne_daten_wird_uebergangen(migration):
    """`data` ist None, solange der erste Abruf läuft."""

    class Leer:
        data = None

    assert migration._beschreibungen({"a": Leer()}) == []


# ---------------------------------------------------------------------------
# Geräte
# ---------------------------------------------------------------------------
def _config_entry(hass):
    """Ein Konfigurationseintrag, wie Home Assistant ihn anlegt.

    Bewusst `MockConfigEntry` statt `ConfigEntry` von Hand: Dessen Signatur
    ändert sich mit fast jeder Home-Assistant-Fassung (zuletzt kam
    `subentries_data` dazu), und ein Test, der daran zerbricht, prüft nichts
    über HeatNexus.
    """
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, title="PuroWin40", data={}, options={})
    eintrag.add_to_hass(hass)
    return eintrag


def test_geraet_wird_umbenannt_nicht_neu_angelegt(migration, hass):
    """Die Kennung wechselt, das Gerät bleibt dasselbe.

    Daran hängt alles: Ein neu angelegtes Gerät hätte weder die Zuordnung zum
    Bereich noch die eigenen Namen des Nutzers.
    """
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.registrierung import geraet_suchen

    eintrag = _config_entry(hass)
    registry = dr.async_get(hass)
    geraet = registry.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "192-168-178-100-1-60-0")},
        name="PuroWIN",
    )
    vorher = geraet.id

    anzahl = migration._geraete_umstellen(
        hass, eintrag.entry_id, [_beschreibung("192-168-178-100-1-60-0", "SN1-3-0", "x", "y")]
    )

    assert anzahl == 1
    nachher = geraet_suchen(registry, "SN1-3-0", eintrag.entry_id)
    assert nachher is not None
    assert nachher.id == vorher, "Das Gerät wurde ersetzt statt umbenannt"
    assert geraet_suchen(registry, "192-168-178-100-1-60-0", eintrag.entry_id) is None


def test_zweiter_lauf_stellt_nichts_mehr_um(migration, hass):
    """Die Umstellung läuft bei jedem Start – danach findet sie nichts mehr."""
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "192-168-178-100-1-60-0")},
        name="PuroWIN",
    )
    beschreibungen = [_beschreibung("192-168-178-100-1-60-0", "SN1-3-0", "x", "y")]

    assert migration._geraete_umstellen(hass, eintrag.entry_id, beschreibungen) == 1
    assert migration._geraete_umstellen(hass, eintrag.entry_id, beschreibungen) == 0


def test_belegtes_ziel_bleibt_unangetastet(migration, hass):
    """Gibt es die neue Kennung schon, ist die Umstellung gelaufen.

    Beide zusammenzuführen wäre gefährlich – dabei ginge eines der beiden
    Geräte samt seiner Zuordnungen verloren.
    """
    from homeassistant.helpers import device_registry as dr

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.registrierung import geraet_suchen

    eintrag = _config_entry(hass)
    registry = dr.async_get(hass)
    registry.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "192-168-178-100-1-60-0")},
        name="alt",
    )
    registry.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="neu",
    )

    assert (
        migration._geraete_umstellen(
            hass,
            eintrag.entry_id,
            [_beschreibung("192-168-178-100-1-60-0", "SN1-3-0", "x", "y")],
        )
        == 0
    )
    assert geraet_suchen(registry, "192-168-178-100-1-60-0", eintrag.entry_id) is not None


def test_gleiche_kennung_ist_kein_paar(migration, hass):
    """Alt und neu identisch heißt: nichts zu tun."""
    assert (
        migration._geraete_umstellen(hass, "", [_beschreibung("SN1-3-0", "SN1-3-0", "x", "y")]) == 0
    )


# ---------------------------------------------------------------------------
# Entitäten
# ---------------------------------------------------------------------------
def test_entitaet_behaelt_ihre_id_beim_kennungswechsel(migration, hass):
    """Die `unique_id` wechselt, die `entity_id` bleibt.

    Wechselte auch die `entity_id`, zeigten alle Automationen ins Leere.
    """
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    registry = er.async_get(hass)
    entitaet = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "192-168-178-100-1-60-0-0-7-0",
        config_entry=eintrag,
        suggested_object_id="purowin_kesseltemperatur_ist",
    )
    vorher = entitaet.entity_id

    anzahl = migration._entitaeten_umstellen(
        hass,
        eintrag,
        [_beschreibung("a", "b", "192-168-178-100-1-60-0-0-7-0", "SN1-3-0-0-7-0")],
    )

    assert anzahl == 1
    nachher = registry.async_get(vorher)
    assert nachher is not None, "Die entity_id hat sich geändert"
    assert nachher.unique_id == "SN1-3-0-0-7-0"


def test_entitaet_mit_belegter_zielkennung_bleibt(migration, hass):
    """Zwei Entitäten dürfen nie dieselbe `unique_id` bekommen."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create("sensor", DOMAIN, "alt", config_entry=eintrag)
    registry.async_get_or_create("sensor", DOMAIN, "neu", config_entry=eintrag)

    assert (
        migration._entitaeten_umstellen(hass, eintrag, [_beschreibung("a", "b", "alt", "neu")]) == 0
    )


def test_zwei_alte_kennungen_mit_derselben_neuen_brechen_nichts_ab(migration, hass, caplog):
    """Die erste wird umgestellt, die zweite bleibt mit Warnung; die Registry wird nicht erst gefragt."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    registry = er.async_get(hass)
    erste = registry.async_get_or_create("sensor", DOMAIN, "alt1", config_entry=eintrag)
    zweite = registry.async_get_or_create("sensor", DOMAIN, "alt2", config_entry=eintrag)
    beschreibungen = [
        _beschreibung("a", "b", "alt1", "neu"),
        _beschreibung("a", "b", "alt2", "neu"),
    ]

    assert migration._entitaeten_umstellen(hass, eintrag, beschreibungen) == 1
    assert registry.async_get(erste.entity_id).unique_id == "neu"
    assert registry.async_get(zweite.entity_id).unique_id == "alt2"
    assert "Entitätskennung alt2 bleibt" in caplog.text


def test_eine_fremd_belegte_zielkennung_warnt_statt_abzubrechen(migration, hass, caplog):
    """Die Registry kennt die Zielkennung aus einem anderen Eintrag; umgestellt wird nichts."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    fremd = _config_entry(hass)
    registry = er.async_get(hass)
    alt = registry.async_get_or_create("sensor", DOMAIN, "alt", config_entry=eintrag)
    registry.async_get_or_create("sensor", DOMAIN, "neu", config_entry=fremd)

    migration.async_kennungen_umstellen(
        hass, eintrag, {"a": FakeCoordinator([_beschreibung("a", "b", "alt", "neu")])}
    )

    assert registry.async_get(alt.entity_id).unique_id == "alt"
    assert "Entitätskennung alt bleibt" in caplog.text


# ---------------------------------------------------------------------------
# Entitäts-IDs
# ---------------------------------------------------------------------------
def test_selbst_benannte_entitaet_wird_nicht_umbenannt(migration, hass):
    """Ein eigener Name ist eine Entscheidung, keine Altlast."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Heizhaus · PuroWIN",
    )
    registry = er.async_get(hass)
    entitaet = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-3-0-0-7-0",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name="Kesseltemperatur Ist",
        suggested_object_id="irgendwas_altes",
    )
    registry.async_update_entity(entitaet.entity_id, name="Mein Kessel")

    assert migration._entity_ids_umstellen(hass, eintrag) == 0
    assert registry.async_get(entitaet.entity_id) is not None


def test_entitaet_ohne_geraet_wird_uebergangen(migration, hass):
    """Ohne Gerät gibt es keinen Namen, aus dem sich eine ID bilden ließe."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    er.async_get(hass).async_get_or_create("sensor", DOMAIN, "SN1-3-0-0-7-0", config_entry=eintrag)
    assert migration._entity_ids_umstellen(hass, eintrag) == 0


def test_die_angleichung_benennt_die_entitaet_um(migration, hass):
    """Der Zielname ist frei, also zieht die Kennung nach."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Beispielhaus · Musterkessel",
    )
    registry = er.async_get(hass)
    entitaet = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-3-0-0-7-0",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name="Kesseltemperatur Ist",
        suggested_object_id="irgendwas_altes",
    )

    assert migration._entity_ids_umstellen(hass, eintrag) == 1
    assert registry.async_get("sensor.beispielhaus_musterkessel_kesseltemperatur_ist") is not None
    assert registry.async_get(entitaet.entity_id) is None


def test_die_laufzeit_behaelt_ihre_entity_id(migration, hass):
    """Sie steckt in fremden Automationen und darf nicht wandern."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Beispielhaus · Musterkessel",
    )
    registry = er.async_get(hass)
    entitaet = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-3-0-2-1-0-laufzeit",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name="Laufzeit Zyklus",
        suggested_object_id="beispielhaus_musterkessel_laufzeit",
    )

    assert migration._entity_ids_umstellen(hass, eintrag) == 0
    assert registry.async_get(entitaet.entity_id) is not None


def test_eine_taste_mit_zusatz_behaelt_ihre_entity_id(migration, hass):
    """Der eigene Name einer Quittungstaste ändert den Anzeigenamen, nicht die Kennung."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Beispielhaus · Musterkessel",
    )
    registry = er.async_get(hass)
    entitaet = registry.async_get_or_create(
        "button",
        DOMAIN,
        "SN1-3-0-39-94-0-hauptreinigung",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name="Hauptreinigung durchgeführt",
        suggested_object_id="beispielhaus_musterkessel_reinigung_bestaetigen_2",
    )

    assert migration._entity_ids_umstellen(hass, eintrag) == 0
    assert registry.async_get(entitaet.entity_id) is not None


@pytest.mark.parametrize(
    "kennung", ["{eintrag}-automatik-system-status", "SN1-15-0-automatik-status"]
)
def test_eine_gleiche_endung_ohne_adresse_wird_angeglichen(migration, hass, kennung):
    """Nur `…-<gn>-<mn>-<idx>-<zusatz>` ist eine Taste mit Zusatz; `-status` allein zählt nicht."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-15-0")},
        name="Beispielhaus · Heizkreis",
    )
    er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        kennung.format(eintrag=eintrag.entry_id),
        config_entry=eintrag,
        device_id=geraet.id,
        original_name="Automatik",
        suggested_object_id="irgendwas_altes",
    )

    assert migration._entity_ids_umstellen(hass, eintrag) == 1


class AlteRegistry:
    """Eine Registry ohne die neuere Funktion und ohne das Schlüsselwort."""

    def async_generate_entity_id(self, domain, gewuenscht, **rest):
        """Ältere Fassungen kennen `current_entity_id` nicht."""
        if rest:
            raise TypeError("current_entity_id")
        return f"{domain}.{gewuenscht.lower().replace(' ', '_')}"


class AlterEintrag:
    """Nur die zwei Felder, die `_freie_kennung` liest."""

    domain = "sensor"
    entity_id = "sensor.irgendwas_altes"


def test_eine_aeltere_registry_bekommt_den_aufruf_ohne_schluesselwort(migration):
    """Sonst bräche die Angleichung auf älteren Fassungen beim Start."""
    kennung = migration._freie_kennung(AlteRegistry(), AlterEintrag(), "Musterkessel Temperatur")

    assert kennung == "sensor.musterkessel_temperatur"


def test_der_name_kommt_spaeter_und_die_angleichung_holt_ihn(migration, hass):
    """Beim ersten Lauf steht der Anzeigename noch nicht in der Registrierung.

    Deshalb läuft die Angleichung ein zweites Mal, sobald Home Assistant steht.
    """
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Beispielhaus · Musterkessel",
    )
    registry = er.async_get(hass)
    entitaet = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-3-0-0-11-0",
        config_entry=eintrag,
        device_id=geraet.id,
        suggested_object_id="beispielhaus_musterkessel",
    )

    assert migration._entity_ids_umstellen(hass, eintrag) == 0

    registry.async_update_entity(entitaet.entity_id, original_name="Abgastemperatur")

    assert migration._entity_ids_umstellen(hass, eintrag) == 1
    assert "abgastemperatur" in registry.async_get_entity_id("sensor", DOMAIN, "SN1-3-0-0-11-0")


def test_ein_spaeterer_name_aendert_die_angeglichene_kennung_nicht(migration, hass):
    """Ein Sprachwechsel benennt die Entität um, ihre ``entity_id`` bleibt."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Beispielhaus · Musterkessel",
    )
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-3-0-0-7-0",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name="Kesseltemperatur Ist",
        suggested_object_id="irgendwas_altes",
    )
    assert migration._entity_ids_umstellen(hass, eintrag) == 1
    kennung = "sensor.beispielhaus_musterkessel_kesseltemperatur_ist"

    registry.async_update_entity(kennung, original_name="Boiler temperature")

    assert migration._entity_ids_umstellen(hass, eintrag) == 0
    assert registry.async_get(kennung) is not None


def _heizstart_eintrag(hass, name, objekt=None):
    """Ein Zusatzwert „seit Start“ der Wärmepumpe, wie ihn die Angleichung früher benannte."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from homeassistant.util import slugify

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-27-0")},
        name="Beispielhaus · Wärmepumpe",
    )
    alt = name.replace("seit Heizstart", "seit Start")
    alt = alt.replace("since heating start", "since start")
    alt = alt.replace("sinds start verwarming", "sinds start")
    registry = er.async_get(hass)
    entitaet = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-27-52-59-0-start",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name=name,
        suggested_object_id=objekt or slugify(f"Beispielhaus · Wärmepumpe {alt}"),
    )
    return eintrag, registry, entitaet


@pytest.mark.parametrize(
    ("name", "neu"),
    [
        ("Wärmemenge Heizen seit Heizstart", "warmemenge_heizen_seit_heizstart"),
        ("Heat quantity heating since heating start", "heat_quantity_heating_since_heating_start"),
        (
            "Warmtehoeveelheid verwarmen sinds start verwarming",
            "warmtehoeveelheid_verwarmen_sinds_start_verwarming",
        ),
    ],
)
def test_seit_heizstart_zieht_die_gebildete_kennung_einmal_nach(migration, hass, name, neu):
    """Der Zusatz „seit Heizstart“ ersetzt „seit Start“; die gebildete ID folgt einmal."""
    eintrag, registry, _ = _heizstart_eintrag(hass, name)

    assert migration._heizstart_nachziehen(hass, eintrag) == 1
    assert registry.async_get(f"sensor.beispielhaus_warmepumpe_{neu}") is not None
    assert migration._heizstart_nachziehen(hass, eintrag) == 0


def test_eine_zurueckbenannte_kennung_bleibt(migration, hass):
    """Nennt der Nutzer die ID nach dem Update zurück, bleibt seine Wahl."""
    eintrag, registry, entitaet = _heizstart_eintrag(hass, "Wärmemenge Heizen seit Heizstart")
    assert migration._heizstart_nachziehen(hass, eintrag) == 1

    neu = "sensor.beispielhaus_warmepumpe_warmemenge_heizen_seit_heizstart"
    registry.async_update_entity(neu, new_entity_id=entitaet.entity_id)

    assert migration._heizstart_nachziehen(hass, eintrag) == 0
    assert registry.async_get(entitaet.entity_id) is not None


def test_eine_selbst_gewaehlte_kennung_bleibt(migration, hass):
    """Eine ID, die HeatNexus so nicht gebildet hat, ist eine Wahl des Nutzers."""
    eintrag, registry, _ = _heizstart_eintrag(
        hass, "Wärmemenge Heizen seit Heizstart", objekt="mein_zaehler_seit_start"
    )

    assert migration._heizstart_nachziehen(hass, eintrag) == 0
    assert registry.async_get("sensor.mein_zaehler_seit_start") is not None


def test_ein_belegtes_ziel_laesst_die_kennung_stehen(migration, hass):
    """Ein Zustand ohne Registereintrag unter der neuen ID bricht das Laden nicht ab."""
    eintrag, registry, entitaet = _heizstart_eintrag(hass, "Wärmemenge Heizen seit Heizstart")
    hass.states.async_set("sensor.beispielhaus_warmepumpe_warmemenge_heizen_seit_heizstart", "1")

    assert migration._heizstart_nachziehen(hass, eintrag) == 0
    assert registry.async_get(entitaet.entity_id) is not None


def test_der_ladeweg_zieht_eine_feste_kennung_nach(migration, hass):
    """Über `async_entity_ids_umstellen`: die alte ID ist schon fest und folgt trotzdem einmal."""
    from custom_components.heatnexus.const import DOMAIN

    eintrag, registry, entitaet = _heizstart_eintrag(hass, "Wärmemenge Heizen seit Heizstart")
    registry.async_update_entity_options(entitaet.entity_id, DOMAIN, {migration.KENNUNG_FEST: True})

    migration.async_entity_ids_umstellen(hass, eintrag)

    neu = registry.async_get("sensor.beispielhaus_warmepumpe_warmemenge_heizen_seit_heizstart")
    assert neu is not None
    assert neu.options[DOMAIN][migration.KENNUNG_FEST] is True


def test_ein_vom_nutzer_umbenanntes_geraet_laesst_die_kennung_stehen(migration, hass):
    """Passt die alte ID nicht zum heutigen Gerätenamen, war sie eine Wahl; sie bleibt."""
    from homeassistant.helpers import device_registry as dr

    eintrag, registry, entitaet = _heizstart_eintrag(hass, "Wärmemenge Heizen seit Heizstart")
    geraete = dr.async_get(hass)
    geraete.async_update_device(entitaet.device_id, name_by_user="Keller")

    assert migration._heizstart_nachziehen(hass, eintrag) == 0
    assert registry.async_get(entitaet.entity_id) is not None


def test_seit_start_ohne_heizstart_behaelt_die_kennung(migration, hass):
    """Ein Zähler, der weiter ab jedem Start zählt, bleibt."""
    eintrag, registry, entitaet = _heizstart_eintrag(hass, "Betriebsstunden seit Start")

    assert migration._heizstart_nachziehen(hass, eintrag) == 0
    assert registry.async_get(entitaet.entity_id) is not None


def test_ein_frei_gewordenes_ziel_wird_spaeter_genommen(migration, hass):
    """Ist der Zielname belegt, bleibt die Entität offen für einen späteren Lauf."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Beispielhaus · Musterkessel",
    )
    registry = er.async_get(hass)
    ziel = "sensor.beispielhaus_musterkessel_kesseltemperatur_ist"
    blocker = registry.async_get_or_create("sensor", "fremd", "x", suggested_object_id=ziel[7:])
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-3-0-0-7-0",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name="Kesseltemperatur Ist",
        suggested_object_id="irgendwas_altes",
    )
    assert migration._entity_ids_umstellen(hass, eintrag) == 0

    registry.async_remove(blocker.entity_id)

    assert migration._entity_ids_umstellen(hass, eintrag) == 1
    assert registry.async_get(ziel) is not None


def _entitaet_mit_ziffer(hass, original_name="Vorlauftemperatur 2"):
    """Eine Entität, deren Datenpunktname auf eine Ziffer endet."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Beispielhaus · Heizkreis 1",
    )
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-3-0-0-7-0",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name=original_name,
        suggested_object_id="irgendwas_altes",
    )
    return eintrag, registry


def test_eine_ziffer_am_namensende_ist_kein_zaehler(migration, hass):
    """Endet der Name selbst auf eine Ziffer, zieht die Kennung nach."""
    eintrag, registry = _entitaet_mit_ziffer(hass)

    assert migration._entity_ids_umstellen(hass, eintrag) == 1
    assert registry.async_get("sensor.beispielhaus_heizkreis_1_vorlauftemperatur_2") is not None


def test_ein_zaehler_hinter_einer_ziffer_bleibt_ein_zaehler(migration, hass):
    """Ist der Name mit Ziffer belegt, hängt HA einen Zähler an; dann bleibt die ID."""
    from homeassistant.helpers import entity_registry as er

    ziel = "beispielhaus_heizkreis_1_vorlauftemperatur_2"
    er.async_get(hass).async_get_or_create("sensor", "fremd", "x", suggested_object_id=ziel)
    eintrag, registry = _entitaet_mit_ziffer(hass)

    assert migration._entity_ids_umstellen(hass, eintrag) == 0
    assert registry.async_get("sensor.irgendwas_altes") is not None


def _steuerung_mit_entitaeten(hass, *kennungen):
    """Ein Gerät „Beispielhaus · Musterkessel“ mit Sensoren unter den angegebenen IDs."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Beispielhaus · Musterkessel",
    )
    registry = er.async_get(hass)
    for nummer, kennung in enumerate(kennungen):
        registry.async_get_or_create(
            "sensor",
            DOMAIN,
            f"SN1-3-0-0-{nummer}-0",
            config_entry=eintrag,
            device_id=geraet.id,
            suggested_object_id=kennung,
        )
    return eintrag, registry


def test_die_ids_ziehen_mit_der_neuen_bezeichnung_um(migration, hass):
    eintrag, registry = _steuerung_mit_entitaeten(
        hass, "beispielhaus_musterkessel_kesseltemperatur", "eigener_name"
    )

    umbenannt = migration.entity_ids_umbenennen(hass, eintrag, "Beispielhaus", "Keller")

    assert umbenannt == {
        "sensor.beispielhaus_musterkessel_kesseltemperatur": "sensor.keller_musterkessel_kesseltemperatur"
    }
    assert registry.async_get("sensor.keller_musterkessel_kesseltemperatur") is not None
    assert registry.async_get("sensor.eigener_name") is not None


def test_ein_belegtes_ziel_bleibt_beim_alten_namen(migration, hass):
    from homeassistant.helpers import entity_registry as er

    eintrag, registry = _steuerung_mit_entitaeten(hass, "beispielhaus_musterkessel_abgas")
    er.async_get(hass).async_get_or_create(
        "sensor", "andere", "fremd", suggested_object_id="keller_musterkessel_abgas"
    )

    assert migration.entity_ids_umbenennen(hass, eintrag, "Beispielhaus", "Keller") == {}
    assert registry.async_get("sensor.beispielhaus_musterkessel_abgas") is not None


def test_ein_ziel_ohne_registereintrag_gilt_als_belegt(migration, hass):
    """Eine Vorlage in YAML hat ohne `unique_id` nur einen Zustand; die übrigen IDs ziehen um."""
    hass.states.async_set("sensor.keller_musterkessel_abgas", "1")
    eintrag, registry = _steuerung_mit_entitaeten(
        hass, "beispielhaus_musterkessel_abgas", "beispielhaus_musterkessel_puffer"
    )

    umbenannt = migration.entity_ids_umbenennen(hass, eintrag, "Beispielhaus", "Keller")

    assert list(umbenannt) == ["sensor.beispielhaus_musterkessel_puffer"]
    assert registry.async_get("sensor.beispielhaus_musterkessel_abgas") is not None


def test_ein_fremdes_geraet_mit_gleichem_anfang_bleibt(migration, hass):
    """Nur Geräte, deren Name mit der alten Bezeichnung beginnt, gehören zu dieser Steuerung."""
    eintrag, _ = _steuerung_mit_entitaeten(hass, "beispiel_musterkessel_abgas")

    assert migration.entity_ids_umbenennen(hass, eintrag, "Beispiel", "Keller") == {}


@pytest.mark.parametrize("name", ["Haus · -", "Haus · ", "Haus ·", "-"])
def test_bekommt_ein_geraet_ohne_namen_seine_bauart_bleiben_die_ids(migration, hass, name):
    """„-“ ergab IDs nur aus Steuerung und Datenpunkt; auch eine mit Zähler bleibt."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraete, registry = dr.async_get(hass), er.async_get(hass)
    geraet = geraete.async_get_or_create(
        config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, "SN1-1-0")}, name=name
    )
    entitaet = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-1-0-0-7-0",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name="Kesseltemperatur",
        suggested_object_id="haus_kesseltemperatur_2",
    )

    migration.async_kennungen_umstellen(hass, eintrag, {})
    geraete.async_update_device(geraet.id, name="Haus · Gas-/Ölkessel")
    migration.async_entity_ids_umstellen(hass, eintrag)

    assert registry.async_get(entitaet.entity_id).unique_id == "SN1-1-0-0-7-0"


@pytest.mark.parametrize("name", ["-", ""])
def test_die_automatik_eines_heizkreises_ohne_namen_behaelt_ihre_ids(migration, hass, name):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.const import DOMAIN

    eintrag = _config_entry(hass)
    geraete, registry = dr.async_get(hass), er.async_get(hass)
    for kennung, geraetename in (("SN1-1-0", f"Haus · {name}"), ("SN1-1-0-automatik", None)):
        geraet = geraete.async_get_or_create(
            config_entry_id=eintrag.entry_id,
            identifiers={(DOMAIN, kennung)},
            name=geraetename or f"Haus · Automatik {name}",
        )
    entitaet = registry.async_get_or_create(
        "select",
        DOMAIN,
        "SN1-1-0-automatik-modus",
        config_entry=eintrag,
        device_id=geraet.id,
        original_name="Automatik-Modus",
        suggested_object_id="haus_automatik_automatik_modus",
    )

    migration.async_kennungen_umstellen(hass, eintrag, {})
    geraete.async_update_device(geraet.id, name="Haus · Automatik Heizkreis")
    migration.async_entity_ids_umstellen(hass, eintrag)

    assert registry.async_get(entitaet.entity_id) is not None
