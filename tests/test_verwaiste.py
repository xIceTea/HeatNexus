"""Registrierte Entitäten, zu denen es keinen Datenpunkt mehr gibt.

Stillgelegt werden sie von selbst – niemand hat sie abgewählt, also bleiben
Name, Bereich und Verlauf erhalten. Entfernt werden sie erst, wenn der Nutzer
den Reparatureintrag bestätigt.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def modul():
    from custom_components.heatnexus import verwaiste

    return verwaiste


def _koordinator(kennungen):
    """Ein vollständig eingelesener Koordinator mit diesen Kennungen."""
    devices = [{"id": kennung, "enabled_default": True} for kennung in kennungen]
    client = SimpleNamespace(
        steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
    )
    return SimpleNamespace(data={"devices": devices}, client=client)


def _eintrag_mit_entitaet(hass, kennung="SN1-0-0-7-0"):
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, title="HeatNexus", data={}, options={})
    eintrag.add_to_hass(hass)
    entitaet = er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, kennung, config_entry=eintrag
    )
    return eintrag, entitaet.entity_id


def _hinweis(hass, eintrag, modul):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.heatnexus.const import DOMAIN

    return ir.async_get(hass).async_get_issue(
        DOMAIN, modul.HINWEIS.format(entry_id=eintrag.entry_id)
    )


def test_ein_fehlender_datenpunkt_gilt_als_verwaist(modul, hass):
    eintrag, entitaet = _eintrag_mit_entitaet(hass)

    gefunden = modul.finden(hass, eintrag, {"a": _koordinator(["ein-anderer"])})

    assert [e.entity_id for e in gefunden] == [entitaet]


def test_ein_vorhandener_datenpunkt_zaehlt_nicht(modul, hass):
    eintrag, _ = _eintrag_mit_entitaet(hass)

    assert not modul.finden(hass, eintrag, {"a": _koordinator(["SN1-0-0-7-0"])})


def test_ohne_vollstaendigen_abzug_wird_nichts_gemeldet(modul, hass):
    """Ein Abruf ohne Daten heißt nicht, dass es keine Datenpunkte gibt."""
    eintrag, _ = _eintrag_mit_entitaet(hass)
    unfertig = SimpleNamespace(
        data=None,
        client=SimpleNamespace(
            steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
        ),
    )

    assert not modul.finden(hass, eintrag, {"a": unfertig})


def test_eine_stumme_anlage_schuetzt_die_andere(modul, hass):
    """Beide Anlagen füllen dieselbe Liste; fehlt eine, fehlt die Hälfte."""
    eintrag, _ = _eintrag_mit_entitaet(hass)
    koordinatoren = {
        "a": _koordinator(["ein-anderer"]),
        "b": SimpleNamespace(
            data=None,
            client=SimpleNamespace(
                steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
            ),
        ),
    }

    assert not modul.finden(hass, eintrag, koordinatoren)


def test_der_hinweis_kommt_und_geht(modul, hass):
    eintrag, _ = _eintrag_mit_entitaet(hass)

    modul.hinweis_pflegen(hass, eintrag, 3)
    hinweis = _hinweis(hass, eintrag, modul)
    assert hinweis is not None
    assert hinweis.translation_placeholders == {"anzahl": "3"}
    assert hinweis.is_fixable

    modul.hinweis_pflegen(hass, eintrag, 0)
    assert _hinweis(hass, eintrag, modul) is None


def test_entfernen_loescht_nur_die_verwaiste(modul, hass):
    from homeassistant.helpers import entity_registry as er

    eintrag, verwaist = _eintrag_mit_entitaet(hass)
    registry = er.async_get(hass)
    from custom_components.heatnexus.const import DOMAIN

    bleibt = registry.async_get_or_create(
        "sensor", DOMAIN, "SN1-0-0-8-0", config_entry=eintrag
    ).entity_id
    modul.hinweis_pflegen(hass, eintrag, 1)

    assert modul.entfernen(hass, eintrag, {"a": _koordinator(["SN1-0-0-8-0"])}) == 1

    assert registry.async_get(verwaist) is None
    assert registry.async_get(bleibt) is not None
    assert _hinweis(hass, eintrag, modul) is None


def test_entfernen_ohne_bestand_ruehrt_nichts_an(modul, hass):
    """Kommt der Klick, während keine Anlage antwortet, bleibt alles stehen."""
    from homeassistant.helpers import entity_registry as er

    eintrag, entitaet = _eintrag_mit_entitaet(hass)
    unfertig = SimpleNamespace(
        data=None,
        client=SimpleNamespace(
            steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
        ),
    )

    assert modul.entfernen(hass, eintrag, {"a": unfertig}) == 0
    assert er.async_get(hass).async_get(entitaet) is not None


async def test_der_reparaturablauf_loescht_auf_wunsch(hass):
    from homeassistant.data_entry_flow import FlowResultType
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import repairs, verwaiste

    eintrag, verwaist = _eintrag_mit_entitaet(hass)
    eintrag.runtime_data = {"coordinators": {"a": _koordinator(["ein-anderer"])}}
    ablauf = await repairs.async_create_fix_flow(
        hass, verwaiste.HINWEIS.format(entry_id=eintrag.entry_id), {"entry_id": eintrag.entry_id}
    )
    ablauf.hass = hass

    formular = await ablauf.async_step_init()
    assert formular["type"] is FlowResultType.MENU
    assert formular["step_id"] == "confirm"
    assert formular["menu_options"] == ["loeschen", "behalten"]
    platzhalter = formular["description_placeholders"]
    assert platzhalter["anzahl"] == "1"
    assert platzhalter["liste_anfang"] == "<details><summary>"
    assert platzhalter["liste_ende"].startswith("</summary>\n\n")
    assert f"- `{verwaist}`" in platzhalter["liste_ende"]
    assert platzhalter["liste_ende"].endswith("\n\n</details>")

    ergebnis = await ablauf.async_step_loeschen()
    assert ergebnis["type"] is FlowResultType.CREATE_ENTRY
    assert er.async_get(hass).async_get(verwaist) is None


async def test_der_ablauf_bricht_ab_wenn_der_eintrag_nicht_geladen_ist(hass):
    from homeassistant.data_entry_flow import FlowResultType

    from custom_components.heatnexus import repairs, verwaiste

    eintrag, _ = _eintrag_mit_entitaet(hass)
    ablauf = await repairs.async_create_fix_flow(
        hass, verwaiste.HINWEIS.format(entry_id=eintrag.entry_id), {"entry_id": eintrag.entry_id}
    )
    ablauf.hass = hass

    ergebnis = await ablauf.async_step_init()
    assert ergebnis["type"] is FlowResultType.ABORT
    assert ergebnis["reason"] == "nicht_geladen"


def test_die_stilllegung_meldet_den_hinweis(hass, modul):
    """Der Weg, den der Nutzer wirklich geht: Abgleich beim Laden."""
    from custom_components.heatnexus import stilllegung

    eintrag, _entitaet = _eintrag_mit_entitaet(hass)
    koordinatoren = {"a": _koordinator(["ein-anderer"])}

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, koordinatoren)

    hinweis = _hinweis(hass, eintrag, modul)
    assert hinweis is not None
    assert hinweis.translation_placeholders == {"anzahl": "1"}


@pytest.mark.parametrize(
    ("kennung", "bestand", "gemeldet"),
    [
        ("SN1-60-43-95-0-heute", "SN1-60-43-95-0", False),
        ("SN1-60-43-95-0-start", "SN1-60-43-95-0", False),
        # Fehlt auch der Zählerstand selbst, liefert die Anlage ihn nicht mehr.
        ("SN1-60-43-95-0-heute", "SN1-60-0-7-0", True),
    ],
)
def test_ein_zuwachs_ohne_zaehler_ruht_ohne_hinweis(hass, modul, kennung, bestand, gemeldet):
    """Ohne ausdrückliche Einstufung als Messwert ruhen „heute“ und „seit Start“ nur."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import stilllegung

    eintrag, entitaet = _eintrag_mit_entitaet(hass, kennung)
    koordinatoren = {"a": _koordinator([bestand])}

    for _start in range(2):
        stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, koordinatoren)
        zeile = er.async_get(hass).async_get(entitaet)
        assert zeile.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        assert (_hinweis(hass, eintrag, modul) is not None) is gemeldet
    assert bool(modul.finden(hass, eintrag, koordinatoren)) is gemeldet


@pytest.mark.parametrize(
    ("kennung", "einstufung", "geloescht"),
    [
        ("SN1-60-43-95-0-heute", "measurement", True),
        ("SN1-60-43-95-0-start", "measurement", True),
        # Nur der Startzähler antwortet nicht: Der Zähler selbst zählt weiter.
        ("SN1-60-43-95-0-start", "total_increasing", False),
        ("SN1-60-43-95-0-heute", None, False),
        # Die Laufzeit hängt an „…-laufzeit“, nicht am Messwert.
        ("SN1-60-43-95-0-laufzeit-heute", "measurement", False),
        # Ein anderer verwaister Wert neben einem Messwert.
        ("SN1-60-43-95-0-text", "measurement", False),
    ],
)
def test_ein_zuwachs_zu_einem_messwert_wird_geloescht(hass, modul, kennung, einstufung, geloescht):
    """HeatNexus stuft den Wert nicht mehr als Zähler ein; der Wert selbst bleibt."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import stilllegung
    from custom_components.heatnexus.const import DOMAIN

    quelle = "SN1-60-43-95-0"
    eintrag, entitaet = _eintrag_mit_entitaet(hass, kennung)
    registry = er.async_get(hass)
    wert = registry.async_get_or_create("sensor", DOMAIN, quelle, config_entry=eintrag).entity_id
    koordinator = _koordinator([quelle])
    koordinator.data["devices"][0]["state_class"] = einstufung

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": koordinator})

    assert (registry.async_get(entitaet) is None) is geloescht
    assert registry.async_get(wert).disabled_by is None


def test_der_anlagenzustand_ist_weder_verwaist_noch_hindert_er_die_stilllegung(hass, modul):
    """Er hängt an der Steuerung, nicht an einem Datenpunkt der Anlage."""
    from custom_components.heatnexus import stilllegung

    eintrag, _entitaet = _eintrag_mit_entitaet(hass, "steuerung-SN1-anlagenzustand")
    koordinatoren = {"a": _koordinator(["SN1-0-0-7-0"])}

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, koordinatoren)

    assert modul.finden(hass, eintrag, koordinatoren) == []
    assert _hinweis(hass, eintrag, modul) is None


def test_der_hinweis_geht_zurueck_wenn_der_datenpunkt_wiederkommt(hass, modul):
    """Über den echten Weg, nicht über den direkten Aufruf."""
    from custom_components.heatnexus import stilllegung

    eintrag, _entitaet = _eintrag_mit_entitaet(hass)
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": _koordinator(["fremd"])})
    assert _hinweis(hass, eintrag, modul) is not None

    stilllegung.abgewaehlte_entitaeten_stilllegen(
        hass, eintrag, {"a": _koordinator(["SN1-0-0-7-0"])}
    )

    assert _hinweis(hass, eintrag, modul) is None


def test_ein_abruf_ohne_daten_nimmt_den_hinweis_zurueck(hass, modul):
    """Eine Zahl, die niemand nachrechnen kann, bleibt nicht stehen."""
    from custom_components.heatnexus import stilllegung

    eintrag, _entitaet = _eintrag_mit_entitaet(hass)
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": _koordinator(["fremd"])})
    assert _hinweis(hass, eintrag, modul) is not None

    stumm = SimpleNamespace(
        data=None,
        client=SimpleNamespace(
            steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
        ),
    )
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": stumm})

    assert _hinweis(hass, eintrag, modul) is None


def test_eine_von_hand_abgeschaltete_entitaet_zaehlt_mit(modul, hass):
    """Ohne Datenpunkt ist sie verwaist, gleich wer sie abgeschaltet hat."""
    from homeassistant.helpers import entity_registry as er

    eintrag, entitaet = _eintrag_mit_entitaet(hass)
    registry = er.async_get(hass)
    registry.async_update_entity(entitaet, disabled_by=er.RegistryEntryDisabler.USER)

    gefunden = modul.finden(hass, eintrag, {"a": _koordinator(["fremd"])})

    assert [e.entity_id for e in gefunden] == [entitaet]


async def test_eine_fremde_kennung_bekommt_keinen_ablauf(hass):
    """Sonst löschte ein künftiger zweiter Hinweis Entitäten."""
    import pytest as _pytest

    from custom_components.heatnexus import repairs

    with _pytest.raises(ValueError):
        await repairs.async_create_fix_flow(hass, "irgendein_anderer_hinweis", {})


# Wechselt ein Datenpunkt die Plattform, bleibt die Zeile der alten Domäne
# liegen: Die Kennung steht weiter im Bestand, nur unter `switch.` statt
# `sensor.`. Ohne Domänenvergleich sieht der Reparatureintrag sie nie.
def test_eine_zeile_der_falschen_domaene_gilt_als_verwaist(modul, hass):
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.entity import TYP_DOMAENE

    # Die Zuordnung ist Modulzustand; ohne Aufräumen wirkte sie in jeden
    # folgenden Test hinein.
    vorher = dict(TYP_DOMAENE)
    TYP_DOMAENE["sensor"] = "sensor"
    eintrag = MockConfigEntry(domain=DOMAIN, title="HeatNexus", data={}, options={})
    eintrag.add_to_hass(hass)
    registry = er.async_get(hass)
    alt = registry.async_get_or_create("switch", DOMAIN, "SN1-0-0-9-90-0", config_entry=eintrag)
    neu = registry.async_get_or_create("sensor", DOMAIN, "SN1-0-0-9-90-0", config_entry=eintrag)

    koordinator = SimpleNamespace(
        data={"devices": [{"id": "SN1-0-0-9-90-0", "type": "sensor", "enabled_default": True}]},
        client=SimpleNamespace(
            steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
        ),
    )
    gefunden = [e.entity_id for e in modul.finden(hass, eintrag, {"a": koordinator})]

    TYP_DOMAENE.clear()
    TYP_DOMAENE.update(vorher)

    assert alt.entity_id in gefunden
    assert neu.entity_id not in gefunden


def test_ein_unbekannter_typ_gilt_nicht_als_verwaist(modul, hass):
    """Ist die Plattform noch nicht angelegt, wird nichts unterstellt."""
    from custom_components.heatnexus.entity import TYP_DOMAENE

    TYP_DOMAENE.pop("kuenftig", None)
    eintrag, _entitaet = _eintrag_mit_entitaet(hass, "SN1-0-0-7-0")
    koordinator = SimpleNamespace(
        data={"devices": [{"id": "SN1-0-0-7-0", "type": "kuenftig", "enabled_default": True}]},
        client=SimpleNamespace(
            steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
        ),
    )

    assert not modul.finden(hass, eintrag, {"a": koordinator})


def test_die_stilllegung_zaehlt_die_falsche_domaene_mit(hass, modul):
    """Sonst meldet der Hinweis null, während die alte Zeile stehen bleibt."""
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import stilllegung
    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.entity import TYP_DOMAENE

    vorher = dict(TYP_DOMAENE)
    TYP_DOMAENE["sensor"] = "sensor"
    eintrag = MockConfigEntry(domain=DOMAIN, title="HeatNexus", data={}, options={})
    eintrag.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create("switch", DOMAIN, "SN1-0-0-9-90-0", config_entry=eintrag)
    registry.async_get_or_create("sensor", DOMAIN, "SN1-0-0-9-90-0", config_entry=eintrag)
    koordinator = SimpleNamespace(
        data={"devices": [{"id": "SN1-0-0-9-90-0", "type": "sensor", "enabled_default": True}]},
        client=SimpleNamespace(
            steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
        ),
    )

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": koordinator})

    TYP_DOMAENE.clear()
    TYP_DOMAENE.update(vorher)
    hinweis = _hinweis(hass, eintrag, modul)
    assert hinweis is not None
    assert hinweis.translation_placeholders == {"anzahl": "1"}


async def test_ein_wieder_eingeschalteter_wert_wird_sofort_gemeldet(hass):
    """Sonst entstünde er erst beim nächsten Laden des Eintrags."""
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers.dispatcher import async_dispatcher_connect
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import stilllegung
    from custom_components.heatnexus.const import DOMAIN, SIGNAL_NEUE_ENTITAETEN

    eintrag = MockConfigEntry(domain=DOMAIN, title="HeatNexus", data={}, options={})
    eintrag.add_to_hass(hass)
    registry = er.async_get(hass)
    entitaet = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-0-2-1-0-laufzeit",
        config_entry=eintrag,
        disabled_by=er.RegistryEntryDisabler.INTEGRATION,
    )
    koordinator = SimpleNamespace(
        data={
            "devices": [{"id": "SN1-0-2-1-0-laufzeit", "type": "laufzeit", "enabled_default": True}]
        },
        client=SimpleNamespace(
            steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
        ),
    )

    gerufen = []
    async_dispatcher_connect(
        hass, SIGNAL_NEUE_ENTITAETEN.format(eintrag.entry_id), lambda: gerufen.append(1)
    )
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": koordinator})
    await hass.async_block_till_done()

    assert registry.async_get(entitaet.entity_id).disabled_by is None
    assert gerufen, "Die Plattformen wurden nicht benachrichtigt"


async def test_die_entitaeten_einer_automatik_sind_nicht_verwaist(modul, hass):
    """Sie hängen an keinem Datenpunkt, sondern an einer eingerichteten Automatik."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.automatik.verwaltung import verwaltung_holen
    from custom_components.heatnexus.const import DOMAIN

    eintrag, _ = _eintrag_mit_entitaet(hass)
    verwaltung = verwaltung_holen(hass)
    await verwaltung.laden()
    verwaltung._daten["heizkreise"]["SN1-2-0"] = {
        "konfig": {"entry_id": eintrag.entry_id},
        "zustand": {},
    }
    register = er.async_get(hass)
    for domaene, art in (("select", "modus"), ("sensor", "zustand")):
        register.async_get_or_create(
            domaene, DOMAIN, f"SN1-2-0-automatik-{art}", config_entry=eintrag
        )

    gefunden = modul.finden(hass, eintrag, {"a": _koordinator(["SN1-0-0-7-0"])})

    assert gefunden == []
    assert modul.bekannte_kennungen(eintrag, {"a": _koordinator([])}, hass)[
        "SN1-2-0-automatik-zustand"
    ]


def test_der_stoerspeicher_der_steuerung_ist_nicht_verwaist(modul, hass):
    """Er hängt an der Steuerung, nicht an einem Datenpunkt eines Geräts."""
    eintrag, entitaet = _eintrag_mit_entitaet(hass, "steuerung-SN1-stoerspeicher")
    koordinator = _koordinator(["SN1-0-0-7-0"])
    koordinator.data["stoerspeicher"] = []
    koordinator.client.steuerung_kennung = lambda: "steuerung-SN1"

    assert modul.finden(hass, eintrag, {"a": koordinator}) == []

    koordinator.data["stoerspeicher"] = None
    assert [e.entity_id for e in modul.finden(hass, eintrag, {"a": koordinator})] == [entitaet]


@pytest.mark.parametrize("kennung", ["SN1-0-9-75-0", "SN1-0-39-94-0"])
def test_eine_bewusst_entfallene_auswahl_wird_geloescht(hass, modul, kennung):
    """`9/75` und `39/94` bietet HeatNexus nicht als Auswahl an; das ist kein Fall für den Hinweis."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import stilllegung
    from custom_components.heatnexus.const import DOMAIN

    eintrag, messwert = _eintrag_mit_entitaet(hass)
    registry = er.async_get(hass)
    auswahl = registry.async_get_or_create(
        "select", DOMAIN, kennung, config_entry=eintrag
    ).entity_id

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": _koordinator(["fremd"])})

    assert registry.async_get(auswahl) is None
    assert registry.async_get(messwert).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert _hinweis(hass, eintrag, modul).translation_placeholders == {"anzahl": "1"}


def _registereintrag(domaene, adresse):
    return SimpleNamespace(domain=domaene, unique_id=f"SN1-25-{adresse.replace('/', '-')}-0")


@pytest.mark.parametrize(
    ("domaene", "adresse", "erwartet"),
    [
        ("select", "9/75", True),
        ("number", "43/42", True),
        ("number", "43/78", True),
        ("number", "43/45", True),
        ("button", "43/45", False),
        ("button", "9/75", False),
        ("switch", "9/75", False),
        ("sensor", "43/42", False),
        # Die Anzeige `60/5` Energy Pilot aktivieren ist zur Auswahl geworden.
        ("sensor", "60/5", True),
        ("select", "60/5", False),
        # Leere Uhrzeiten sind vom Sensor zum Uhrzeitfeld geworden.
        ("sensor", "14/72", True),
        ("sensor", "14/73", True),
        ("sensor", "14/79", True),
        ("time", "14/72", False),
    ],
)
def test_bewusst_entfallene_zeilen_werden_nur_in_ihrer_domaene_geloescht(
    domaene, adresse, erwartet
):
    from custom_components.heatnexus import stilllegung

    assert stilllegung.endgueltig_weg(_registereintrag(domaene, adresse), {}) is erwartet


@pytest.mark.parametrize(
    ("domaene", "kennung", "erwartet"),
    [
        ("switch", "SN1-2-0-automatik-schalter", True),
        ("switch", "SN1-25-9-75-0-kaminkehrer", True),
        ("switch", "SN1-25-9-75-0-befuellen", True),
        ("button", "SN1-25-9-75-0-kaminkehrer", False),
        ("switch", "SN1-25-9-75-0-ein_aus", False),
        ("select", "SN1-2-0-automatik-modus", False),
        ("sensor", "SN1-2-0-automatik-schalter", False),
        ("sensor", "SN1-27-52-56-0-start", True),
        ("sensor", "SN1-27-52-49-0-start", False),
        ("sensor", "SN1-27-52-56-0-heute", False),
        # Der Fehlertext auf `0/97` entfällt, der Sollwert derselben Adresse bleibt.
        ("sensor", "SN1-25-0-97-0-text", True),
        ("sensor", "SN1-25-0-97-0", False),
    ],
)
def test_ein_ersetzter_eintrag_wird_geloescht(domaene, kennung, erwartet):
    """Ersetzte Schalter sind kein Fall für den Hinweis; ihr Nachfolger bleibt."""
    from custom_components.heatnexus import stilllegung

    eintrag = SimpleNamespace(domain=domaene, unique_id=kennung)
    assert stilllegung.endgueltig_weg(eintrag, {}) is erwartet


def test_die_liste_nennt_jede_entitaet_mit_namen(modul):
    eintraege = [
        SimpleNamespace(entity_id="sensor.b", name=None, original_name="Vorlauf"),
        SimpleNamespace(entity_id="sensor.a", name="Eigener Name", original_name="Rücklauf"),
        SimpleNamespace(entity_id="switch.c", name=None, original_name=None),
    ]

    assert (
        modul.liste(eintraege)
        == "- `sensor.a` – Eigener Name\n- `sensor.b` – Vorlauf\n- `switch.c`"
    )


def test_die_liste_zeigt_sonderzeichen_im_namen_als_text(modul):
    eintrag = SimpleNamespace(
        entity_id="sensor.p", name="Puffer *oben* [alt] <3", original_name=None
    )

    assert modul.liste([eintrag]) == r"- `sensor.p` – Puffer \*oben\* \[alt\] \<3"


async def test_ohne_verwaiste_nimmt_der_ablauf_den_hinweis_zurueck(hass, modul):
    """Zwischen Hinweis und Klick kann der Datenpunkt zurückgekommen sein."""
    from homeassistant.data_entry_flow import FlowResultType

    from custom_components.heatnexus import repairs

    eintrag, _ = _eintrag_mit_entitaet(hass)
    eintrag.runtime_data = {"coordinators": {"a": _koordinator(["SN1-0-0-7-0"])}}
    modul.hinweis_pflegen(hass, eintrag, 3)
    ablauf = await repairs.async_create_fix_flow(
        hass, modul.HINWEIS.format(entry_id=eintrag.entry_id), {"entry_id": eintrag.entry_id}
    )
    ablauf.hass = hass

    ergebnis = await ablauf.async_step_init()
    assert ergebnis["type"] is FlowResultType.ABORT
    assert ergebnis["reason"] == "nichts_verwaist"
    assert _hinweis(hass, eintrag, modul) is None


def test_ein_kessel_ohne_wert_im_abruf_behaelt_seine_kennwerte(hass):
    from custom_components.heatnexus.befund import laufzeit

    starts = {"id": "SN1-0-2-80-0", "oid": "/1/60/0/2/80/0", "device_id": "SN1-0"}
    koordinator = SimpleNamespace(data={"devices": [starts], "oids": {}})
    eintrag = SimpleNamespace(runtime_data={"coordinators": {"a": koordinator}})
    assert "SN1-0-befund-starts" in laufzeit.kennungen(eintrag)


async def _geraet_mit_entitaet(hass, kennung, unique_id=None):
    """Eintrag, geladene Automatik und ein Gerät, optional mit einer Entität daran."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus.automatik.verwaltung import verwaltung_holen
    from custom_components.heatnexus.const import DOMAIN

    eintrag, _ = _eintrag_mit_entitaet(hass, "SN1-0-0-7-0")
    await verwaltung_holen(hass).laden()
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, kennung)}
    )
    if unique_id:
        er.async_get(hass).async_get_or_create(
            "sensor", DOMAIN, unique_id, config_entry=eintrag, device_id=geraet.id
        )
    return eintrag, geraet


def _mit_steuerung(koordinator):
    koordinator.client.steuerung_kennung = lambda: "steuerung-SN1"
    return koordinator


async def test_ein_geraet_ohne_gemeldeten_datenpunkt_darf_weg(modul, hass):
    eintrag, geraet = await _geraet_mit_entitaet(hass, "SN9-0", "SN9-0-0-7-0")
    koordinator = _mit_steuerung(_koordinator(["SN1-0-0-7-0"]))

    assert modul.geraet_entfernbar(hass, eintrag, {"a": koordinator}, geraet)


async def test_ein_geraet_mit_gemeldetem_datenpunkt_bleibt(modul, hass):
    eintrag, geraet = await _geraet_mit_entitaet(hass, "SN9-0", "SN9-0-0-7-0")
    koordinator = _mit_steuerung(_koordinator(["SN9-0-0-7-0"]))

    assert not modul.geraet_entfernbar(hass, eintrag, {"a": koordinator}, geraet)


async def test_die_steuerung_bleibt_auch_ohne_entitaet(modul, hass):
    eintrag, geraet = await _geraet_mit_entitaet(hass, "steuerung-SN1")
    koordinator = _mit_steuerung(_koordinator(["SN1-0-0-7-0"]))

    assert not modul.geraet_entfernbar(hass, eintrag, {"a": koordinator}, geraet)


async def test_ein_gemeldetes_geraet_bleibt_auch_ohne_entitaet(modul, hass):
    eintrag, geraet = await _geraet_mit_entitaet(hass, "SN1-0")
    koordinator = _mit_steuerung(_koordinator(["SN1-0-0-7-0"]))
    koordinator.data["devices"][0]["device_id"] = "SN1-0"

    assert not modul.geraet_entfernbar(hass, eintrag, {"a": koordinator}, geraet)


async def test_vor_dem_vollabzug_bleibt_jedes_geraet(modul, hass):
    eintrag, geraet = await _geraet_mit_entitaet(hass, "SN9-0", "SN9-0-0-7-0")
    koordinator = _mit_steuerung(_koordinator(["SN1-0-0-7-0"]))
    koordinator.client._vollstaendig = False

    assert not modul.geraet_entfernbar(hass, eintrag, {"a": koordinator}, geraet)


async def test_das_loeschen_eines_geraets_zaehlt_den_hinweis_neu(modul, hass):
    """Hingen alle Verwaisten am gelöschten Gerät, verschwindet der Hinweis."""
    eintrag, geraet = await _geraet_mit_entitaet(hass, "SN9-0", "SN9-0-0-7-0")
    koordinator = _mit_steuerung(_koordinator(["SN1-0-0-7-0"]))
    modul.hinweis_pflegen(hass, eintrag, 1)

    modul.hinweis_ohne_geraet(hass, eintrag, {"a": koordinator}, geraet)

    assert _hinweis(hass, eintrag, modul) is None


async def test_ohne_hinweis_legt_das_loeschen_keinen_an(modul, hass):
    eintrag, geraet = await _geraet_mit_entitaet(hass, "SN9-0", "SN9-0-0-7-0")
    koordinator = _mit_steuerung(_koordinator(["SN1-0-0-7-0"]))

    modul.hinweis_ohne_geraet(hass, eintrag, {"a": koordinator}, geraet)

    assert _hinweis(hass, eintrag, modul) is None


def test_ein_lesefehler_der_uhr_verwaist_ihren_sensor_nicht(monkeypatch):
    from custom_components.heatnexus.sensor import uhrzeit

    monkeypatch.setattr(uhrzeit, "steuerung_kennung", lambda c: c.kennung)
    unbekannt = SimpleNamespace(kennung="a", data={}, client=SimpleNamespace())
    ohne_uhr = SimpleNamespace(
        kennung="b", data={}, client=SimpleNamespace(systemzeit_vorhanden=False)
    )

    assert uhrzeit.kennungen({"a": unbekannt, "b": ohne_uhr}) == {"a-uhrabweichung"}


async def _behalten_waehlen(hass, eintrag, koordinatoren):
    """Den Reparaturablauf bis „Behalten“ durchgehen."""
    from custom_components.heatnexus import repairs, verwaiste

    eintrag.runtime_data = {"coordinators": koordinatoren}
    ablauf = await repairs.async_create_fix_flow(
        hass, verwaiste.HINWEIS.format(entry_id=eintrag.entry_id), {"entry_id": eintrag.entry_id}
    )
    ablauf.hass = hass
    await ablauf.async_step_init()
    return await ablauf.async_step_behalten()


async def test_behalten_merkt_die_entitaet_und_der_hinweis_bleibt_weg(hass, modul):
    from homeassistant.data_entry_flow import FlowResultType
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import stilllegung

    eintrag, entitaet = _eintrag_mit_entitaet(hass)
    koordinatoren = {"a": _koordinator(["fremd"])}
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, koordinatoren)
    assert _hinweis(hass, eintrag, modul) is not None

    ergebnis = await _behalten_waehlen(hass, eintrag, koordinatoren)
    assert ergebnis["type"] is FlowResultType.CREATE_ENTRY

    zeile = er.async_get(hass).async_get(entitaet)
    assert modul.behalten(zeile)
    assert modul.finden(hass, eintrag, koordinatoren) == []
    assert [e.entity_id for e in modul.finden(hass, eintrag, koordinatoren, behaltene=True)] == [
        entitaet
    ]
    # Nach dem Abschluss nimmt Home Assistant den Hinweis zurück.
    modul.hinweis_pflegen(hass, eintrag, 0)
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, koordinatoren)
    assert _hinweis(hass, eintrag, modul) is None
    assert zeile.disabled_by is er.RegistryEntryDisabler.INTEGRATION


@pytest.mark.parametrize("wahl", ["behalten", "loeschen"])
async def test_die_wahl_gilt_nur_fuer_die_gezeigten(hass, modul, wahl):
    """Eine Waise, die erst nach dem Öffnen des Dialogs entsteht, bleibt gemeldet und bestehen."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import repairs
    from custom_components.heatnexus.const import DOMAIN

    eintrag, gezeigt = _eintrag_mit_entitaet(hass)
    eintrag.runtime_data = {"coordinators": {"a": _koordinator(["fremd"])}}
    ablauf = await repairs.async_create_fix_flow(
        hass, modul.HINWEIS.format(entry_id=eintrag.entry_id), {"entry_id": eintrag.entry_id}
    )
    ablauf.hass = hass
    await ablauf.async_step_init()
    registry = er.async_get(hass)
    spaeter = registry.async_get_or_create(
        "sensor", DOMAIN, "SN1-0-0-9-0", config_entry=eintrag
    ).entity_id

    await getattr(ablauf, f"async_step_{wahl}")()

    if wahl == "behalten":
        assert modul.behalten(registry.async_get(gezeigt))
    else:
        assert registry.async_get(gezeigt) is None
    assert not modul.behalten(registry.async_get(spaeter))


async def test_ein_zurueckgekehrter_datenpunkt_loescht_das_merkmal(hass, modul):
    """Dieselbe Zeile läuft weiter; fällt der Datenpunkt erneut weg, meldet der Hinweis ihn."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import stilllegung
    from custom_components.heatnexus.const import DOMAIN

    eintrag, entitaet = _eintrag_mit_entitaet(hass)
    registry = er.async_get(hass)
    ohne = {"a": _koordinator(["fremd"])}
    mit = {"a": _koordinator(["SN1-0-0-7-0"])}
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, ohne)
    kennung = registry.async_get(entitaet).unique_id
    await _behalten_waehlen(hass, eintrag, ohne)

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, mit)

    zeile = registry.async_get(entitaet)
    assert zeile.unique_id == kennung
    assert zeile.disabled_by is None
    assert not modul.behalten(zeile)
    assert DOMAIN not in zeile.options

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, ohne)
    assert _hinweis(hass, eintrag, modul).translation_placeholders == {"anzahl": "1"}


async def test_eine_neue_waise_meldet_der_hinweis_neben_einer_behaltenen(hass, modul):
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import stilllegung
    from custom_components.heatnexus.const import DOMAIN

    eintrag, behalten = _eintrag_mit_entitaet(hass)
    registry = er.async_get(hass)
    neu = registry.async_get_or_create(
        "sensor", DOMAIN, "SN1-0-0-8-0", config_entry=eintrag
    ).entity_id
    vorher = {"a": _koordinator(["SN1-0-0-8-0"])}
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, vorher)
    await _behalten_waehlen(hass, eintrag, vorher)

    nachher = {"a": _koordinator(["fremd"])}
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, nachher)

    assert [e.entity_id for e in modul.finden(hass, eintrag, nachher)] == [neu]
    assert _hinweis(hass, eintrag, modul).translation_placeholders == {"anzahl": "1"}
    assert modul.behalten(registry.async_get(behalten))


def test_eine_abwahl_loescht_auch_eine_behaltene(hass, modul):
    """Die Abwahl ist eine bewusste Entscheidung; das Behalten galt dem fehlenden Datenpunkt."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import stilllegung

    eintrag, entitaet = _eintrag_mit_entitaet(hass)
    modul.merken(hass, [er.async_get(hass).async_get(entitaet)])
    hass.data.setdefault("heatnexus", {})["_abwahl"] = {eintrag.entry_id: {"SN1-0-0-7-0": None}}

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": _koordinator(["fremd"])})

    assert er.async_get(hass).async_get(entitaet) is None


def test_abgeschaltete_kennungen_kommen_aus_der_registry(hass):
    """Der Abruf lässt beim Start die Adressen abgeschalteter Entitäten ruhen."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatnexus import stilllegung

    eintrag, entity_id = _eintrag_mit_entitaet(hass, "SN1-0-43-34-0")
    _eintrag_mit_entitaet(hass, "SN1-0-0-7-0")
    er.async_get(hass).async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.USER)
    assert stilllegung.abgeschaltete_kennungen(hass, eintrag) == {"SN1-0-43-34-0"}


def test_die_preisquelle_der_waermepumpe_gilt_nicht_als_verwaist():
    from custom_components.heatnexus import verwaiste

    koordinator = _koordinator([])
    koordinator.client.devices = [{"oid": "/1/60/0/59/102/0", "fct_type": 27, "device_id": "SN6-0"}]
    eintrag = SimpleNamespace(entry_id="abc123", options={}, data={}, subentries={})

    assert verwaiste.bekannte_kennungen(eintrag, {"a": koordinator})["SN6-0-preisquelle"] is True
    assert (
        verwaiste.erwartete_domaenen(eintrag, {"a": koordinator})["SN6-0-preisquelle"] == "sensor"
    )
