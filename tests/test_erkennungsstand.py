"""Wann der gespeicherte Erkennungsstand noch gilt.

Ein voller Erkennungslauf kostet 30 bis 120 Sekunden, in denen kaum etwas
dasteht. Die Regeln, wann er wiederholt werden muss, sind deshalb keine
Nebensache – und sie sind einmal falsch gewesen: Bis 1.1.0-beta.2 verwarf jede
neue Fassung der Integration den Stand, also lief nach *jeder* Aktualisierung
ein voller Abzug.

Ebenfalls hier: die Unterscheidung zwischen „der Nutzer hat etwas abgewählt"
und „die Anlage liefert etwas nicht mehr". Nur das erste ist eine Entscheidung
und rechtfertigt, Entitäten samt Namen, Bereich und Verlauf zu löschen.
"""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

HOST = "192.0.2.10"
# Schlüssel aus `homeassistant.const`, hier ohne Home-Assistant-Import.
CONF_HOST = "host"
CONF_USERNAME = "username"


@pytest.fixture(scope="module")
def erkennungsstand():
    from custom_components.heatnexus import erkennungsstand

    return erkennungsstand


@pytest.fixture(scope="module")
def stilllegung():
    from custom_components.heatnexus import stilllegung

    return stilllegung


@pytest.fixture(scope="module")
def einlesen():
    from custom_components.heatnexus import einlesen

    return einlesen


@pytest.fixture(scope="module")
def const():
    from custom_components.heatnexus import const

    return const


def _hass(sprache: str = "de", eintraege=()):
    """Home Assistant nur so weit, wie der Umfang davon braucht."""
    return SimpleNamespace(
        config=SimpleNamespace(language=sprache),
        config_entries=SimpleNamespace(async_entries=lambda _domain: list(eintraege)),
    )


def _eintrag(const, optionen=None, systeme=None):
    return SimpleNamespace(
        entry_id="eintrag1",
        title="HeatNexus",
        data={const.CONF_SYSTEMS: systeme if systeme is not None else [{CONF_HOST: HOST}]},
        options=optionen or {},
    )


def _stand(erkennungsstand, const, **abweichend):
    from homeassistant.util import dt as dt_util

    stand = {
        "data": {"devices": []},
        "host": HOST,
        "scope": erkennungsstand.umfang_fingerprint(
            erkennungsstand.umfang_der_anlage(_hass(), _eintrag(const), HOST)
        ),
        "saved": dt_util.utcnow().isoformat(),
        "version": "1.5.0",
        "sprache": "de",
    }
    stand.update(abweichend)
    return stand


# ---------------------------------------------------------------------------
# Umfang
# ---------------------------------------------------------------------------
def test_ohne_optionen_gilt_die_voreinstellung(erkennungsstand, const):
    umfang = erkennungsstand.umfang_der_anlage(_hass(), _eintrag(const), HOST)
    assert umfang["levels"] == list(const.DEFAULT_LEVELS)
    assert umfang["enable_advanced"] is False
    assert umfang["username"] == const.DEFAULT_USERNAME


def test_die_optionen_haengen_an_der_anlage_nicht_am_eintrag(erkennungsstand, const):
    """Zwei Anlagen in einem Eintrag: Was für die eine gilt, gilt nicht für die andere."""
    eintrag = _eintrag(
        const,
        optionen={HOST: {const.CONF_LEVELS: ["info"], const.CONF_ENABLE_ADVANCED: True}},
        systeme=[{CONF_HOST: HOST}, {CONF_HOST: "192.0.2.11"}],
    )
    assert erkennungsstand.umfang_der_anlage(_hass(), eintrag, HOST)["levels"] == ["info"]
    assert erkennungsstand.umfang_der_anlage(_hass(), eintrag, "192.0.2.11")["levels"] == list(
        const.DEFAULT_LEVELS
    )


def test_der_zugang_gehoert_zum_umfang(erkennungsstand, const):
    """Ein Wechsel des Zugangs liest die Anlage neu ein."""
    eintrag = _eintrag(const, systeme=[{CONF_HOST: HOST, CONF_USERNAME: "Service"}])
    assert erkennungsstand.umfang_der_anlage(_hass(), eintrag, HOST)["username"] == "Service"
    assert "Service" in erkennungsstand.umfang_fingerprint(
        erkennungsstand.umfang_der_anlage(_hass(), eintrag, HOST)
    )


def test_ein_anderer_zugang_ergibt_eine_andere_kennung(erkennungsstand, const):
    mit_user = erkennungsstand.umfang_fingerprint(
        erkennungsstand.umfang_der_anlage(_hass(), _eintrag(const), HOST)
    )
    mit_service = erkennungsstand.umfang_fingerprint(
        erkennungsstand.umfang_der_anlage(
            _hass(),
            _eintrag(const, systeme=[{CONF_HOST: HOST, "username": "Service"}]),
            HOST,
        )
    )
    assert mit_user != mit_service


def test_eine_andere_sprache_verwirft_den_stand_nicht(erkennungsstand, const):
    """Sie ändert Bezeichnungen, nicht den Bestand an Datenpunkten.

    Stünde sie im Fingerabdruck, läse jede Anlage bei der Umstellung minutenlang
    neu ein – genau das Verhalten, das seit 1.1.0-beta.2 abgeschafft ist.
    """
    deutsch = erkennungsstand.umfang_fingerprint(
        erkennungsstand.umfang_der_anlage(_hass("de"), _eintrag(const), HOST)
    )
    franzoesisch = erkennungsstand.umfang_fingerprint(
        erkennungsstand.umfang_der_anlage(_hass("fr"), _eintrag(const), HOST)
    )
    assert deutsch == franzoesisch


def test_eine_andere_sprache_loest_den_abgleich_aus(erkennungsstand, const):
    """Sofort da sein und nachziehen – wie bei einem Fassungswechsel."""
    stand = _stand(erkennungsstand, const, sprache="de")

    assert erkennungsstand.abgleich_noetig(stand, "1.5.0", "fr")
    assert not erkennungsstand.abgleich_noetig(stand, "1.5.0", "de")


def test_ein_stand_ohne_sprache_gilt_als_deutsch(erkennungsstand, const):
    """Stände aus einer Fassung vor der Sprachwahl tragen den Schlüssel nicht."""
    ohne = _stand(erkennungsstand, const)
    ohne.pop("sprache", None)

    assert not erkennungsstand.abgleich_noetig(ohne, "1.5.0", "de")
    assert erkennungsstand.abgleich_noetig(ohne, "1.5.0", "en")


def test_die_gewaehlte_sprache_schlaegt_die_von_home_assistant(erkennungsstand, const):
    eintrag = _eintrag(const, optionen={const.CONF_SPRACHE: "nl"})
    assert (
        erkennungsstand.umfang_der_anlage(_hass("fr", [eintrag]), eintrag, HOST)["sprache"] == "nl"
    )


def test_die_sprache_der_anlage_gilt_fuer_ihre_namen(erkennungsstand, const):
    eintrag = _eintrag(const, optionen={const.CONF_SPRACHE: "de", const.CONF_SPRACHE_ANLAGE: "nl"})
    assert (
        erkennungsstand.umfang_der_anlage(_hass("de", [eintrag]), eintrag, HOST)["sprache"] == "nl"
    )


def test_automatisch_folgt_home_assistant_auch_bei_den_namen(erkennungsstand, const):
    eintrag = _eintrag(const, optionen={const.CONF_SPRACHE: "auto"})
    assert (
        erkennungsstand.umfang_der_anlage(_hass("nl", [eintrag]), eintrag, HOST)["sprache"] == "nl"
    )


def test_automatisch_auf_dieselbe_sprache_aendert_die_kennung_nicht(erkennungsstand, const):
    # „auto" wird aufgelöst gespeichert. Wer von „auto" auf genau die Sprache
    # umstellt, die ohnehin galt, soll keinen Neuabzug auslösen.
    automatisch = _eintrag(const, optionen={const.CONF_SPRACHE: "auto"})
    ausdruecklich = _eintrag(const, optionen={const.CONF_SPRACHE: "nl"})
    umfang_auto = erkennungsstand.umfang_der_anlage(_hass("nl", [automatisch]), automatisch, HOST)
    umfang_nl = erkennungsstand.umfang_der_anlage(_hass("nl", [ausdruecklich]), ausdruecklich, HOST)
    assert umfang_auto == umfang_nl
    assert erkennungsstand.umfang_fingerprint(umfang_auto) == erkennungsstand.umfang_fingerprint(
        umfang_nl
    )


# ---------------------------------------------------------------------------
# Gültigkeit des gespeicherten Stands
# ---------------------------------------------------------------------------
def test_ein_frischer_stand_derselben_anlage_gilt(erkennungsstand, const):
    kennung = erkennungsstand.umfang_fingerprint(
        erkennungsstand.umfang_der_anlage(_hass(), _eintrag(const), HOST)
    )
    assert erkennungsstand.discovery_cache_valid(_stand(erkennungsstand, const), HOST, kennung)


def test_eine_neue_fassung_verwirft_den_stand_nicht(erkennungsstand, const):
    """Sonst läge die Anlage nach jeder Aktualisierung minutenlang brach."""
    kennung = erkennungsstand.umfang_fingerprint(
        erkennungsstand.umfang_der_anlage(_hass(), _eintrag(const), HOST)
    )
    alt = _stand(erkennungsstand, const, version="0.9.0")
    assert erkennungsstand.discovery_cache_valid(alt, HOST, kennung)
    # Sie löst aber einen Abgleich im Hintergrund aus.
    assert erkennungsstand.abgleich_noetig(alt, "1.5.0", "de")
    assert not erkennungsstand.abgleich_noetig(_stand(erkennungsstand, const), "1.5.0", "de")


def test_eine_andere_anlage_verwirft_den_stand(erkennungsstand, const):
    kennung = erkennungsstand.umfang_fingerprint(
        erkennungsstand.umfang_der_anlage(_hass(), _eintrag(const), HOST)
    )
    assert not erkennungsstand.discovery_cache_valid(
        _stand(erkennungsstand, const), "192.0.2.11", kennung
    )


def test_ein_geaenderter_umfang_verwirft_den_stand(erkennungsstand, const):
    assert not erkennungsstand.discovery_cache_valid(
        _stand(erkennungsstand, const), HOST, "ganz anders"
    )


def test_ein_zu_alter_stand_gilt_nur_als_ersatz(erkennungsstand, const):
    from homeassistant.util import dt as dt_util

    kennung = erkennungsstand.umfang_fingerprint(
        erkennungsstand.umfang_der_anlage(_hass(), _eintrag(const), HOST)
    )
    zu_alt = dt_util.utcnow() - timedelta(days=const.DISCOVERY_MAX_AGE_DAYS + 1)
    stand = _stand(erkennungsstand, const, saved=zu_alt.isoformat())
    assert not erkennungsstand.discovery_cache_valid(stand, HOST, kennung)
    assert erkennungsstand.discovery_cache_valid(stand, HOST, kennung, auch_alt=True)


@pytest.mark.parametrize(
    "kaputt",
    [None, "kein Wörterbuch", {}, {"data": {}, "host": HOST, "scope": "x", "saved": "gestern"}],
)
def test_ein_unbrauchbarer_stand_gilt_nicht(erkennungsstand, kaputt):
    """Lieber neu einlesen als auf halben Daten aufbauen."""
    assert not erkennungsstand.discovery_cache_valid(kaputt, HOST, "x")


# ---------------------------------------------------------------------------
# Abwahl: löschen oder nur stilllegen
# ---------------------------------------------------------------------------
def _umfang(levels, **schalter):
    """Umfang in der Form, die `scope` liefert.

    Die Schalter stehen vollständig da, auch wenn ein Test nur einen davon
    verstellt: Die Prüfung leitet die Abwahl aus dem Umfang selbst ab, und ein
    fehlender Schlüssel wäre etwas anderes als ein abgeschalteter.
    """
    umfang = {
        "levels": levels,
        "enable_advanced": False,
        "writable_advanced": False,
        "zeitwerte": False,
        "lon": False,
        "update_interval": 30,
        "username": "USER",
        "sprache": "de",
    }
    umfang.update(schalter)
    return umfang


def test_eine_abgewaehlte_ebene_ist_eine_entscheidung(stilllegung):
    alt = {HOST: _umfang(["info", "operate", "service"])}
    neu = {HOST: _umfang(["info", "operate"])}
    assert stilllegung.umfang_verkleinert(alt, neu)


def test_eine_zusaetzliche_ebene_ist_keine_abwahl(stilllegung):
    alt = {HOST: _umfang(["info"])}
    neu = {HOST: _umfang(["info", "operate"])}
    assert not stilllegung.umfang_verkleinert(alt, neu)


@pytest.mark.parametrize(
    "schalter", ["enable_advanced", "writable_advanced", "zeitwerte", "lon", "kuenftige_option"]
)
def test_ein_abgeschalteter_schalter_zaehlt_als_abwahl(stilllegung, schalter):
    """Jeder Schalter zählt, auch einer, den der Umfang hier noch nicht führt."""
    alt = {HOST: _umfang(["info"], **{schalter: True})}
    neu = {HOST: _umfang(["info"], **{schalter: False})}
    assert stilllegung.umfang_verkleinert(alt, neu)


@pytest.mark.parametrize("schalter", ["enable_advanced", "writable_advanced", "zeitwerte", "lon"])
def test_ein_eingeschalteter_schalter_ist_keine_abwahl(stilllegung, schalter):
    alt = {HOST: _umfang(["info"], **{schalter: False})}
    neu = {HOST: _umfang(["info"], **{schalter: True})}
    assert not stilllegung.umfang_verkleinert(alt, neu)


def test_eine_ebene_getauscht_bleibt_eine_abwahl(stilllegung):
    """Gleichzeitig abwählen und hinzunehmen ist trotzdem eine Abwahl."""
    alt = {HOST: _umfang(["info", "operate"])}
    neu = {HOST: _umfang(["operate", "service"])}
    assert stilllegung.umfang_verkleinert(alt, neu)


@pytest.mark.parametrize(
    ("feld", "wert"), [("update_interval", 120), ("username", "Service"), ("sprache", "en")]
)
def test_was_keinen_datenpunkt_entfernt_ist_keine_abwahl(stilllegung, feld, wert):
    """Intervall, Zugang und Sprache ändern den Bestand nicht.

    Sie stehen im selben Umfang und dürfen die Ableitung nicht auslösen –
    sonst löschte ein Sprachwechsel die Anlage.
    """
    alt = {HOST: _umfang(["info"])}
    neu = {HOST: _umfang(["info"], **{feld: wert})}
    assert not stilllegung.umfang_verkleinert(alt, neu)


def test_eine_entfernte_anlage_zaehlt_als_abwahl(stilllegung):
    assert stilllegung.umfang_verkleinert({HOST: _umfang(["info"])}, {})


def test_die_vormerkung_gilt_genau_einmal(stilllegung, const, hass):
    """Sonst räumte auch der übernächste Ladevorgang noch auf."""
    eintrag = _eintrag(const)
    assert not stilllegung.abwahl_abholen(hass, eintrag)
    stilllegung.abwahl_vormerken(hass, eintrag, {"SN1-0-9-1-0": "SN1-0"})
    assert stilllegung.abwahl_abholen(hass, eintrag) == {"SN1-0-9-1-0": "SN1-0"}
    assert not stilllegung.abwahl_abholen(hass, eintrag)


_ALTE_BESCHREIBUNGEN = [
    {"id": "SN1-0-0-7-0", "level": "info", "device_id": "SN1-0"},
    {"id": "SN1-0-9-1-0", "level": "service", "device_id": "SN1-0"},
    {"id": "SN1-nv-0-1-nvostatus", "device_id": "SN1-nv"},
]


def test_nur_die_beschreibungen_der_abgewaehlten_ebene_gelten(stilllegung):
    alt = _umfang(["info", "service"])
    neu = _umfang(["info"])
    assert stilllegung.abgewaehlte_kennungen(alt, neu, _ALTE_BESCHREIBUNGEN) == {
        "SN1-0-9-1-0": "SN1-0"
    }


def test_ein_abgeschalteter_bus_waehlt_seine_netzwerkvariablen_ab(stilllegung):
    alt = _umfang(["info"], lon=True)
    neu = _umfang(["info"], lon=False)
    assert set(stilllegung.abgewaehlte_kennungen(alt, neu, _ALTE_BESCHREIBUNGEN)) == {
        "SN1-nv-0-1-nvostatus"
    }


def test_ein_abgewaehlter_grundumfang_nimmt_seine_netzwerkvariablen_mit(stilllegung, monkeypatch):
    alt = _umfang(["info"], lon_grundumfang=True)
    neu = _umfang(["info"], lon_grundumfang=False)
    kennung = "SN1-nv-0-1-nvostatus"
    assert set(stilllegung.abgewaehlte_kennungen(alt, neu, _ALTE_BESCHREIBUNGEN)) == {kennung}

    eintrag = SimpleNamespace(unique_id=kennung, entity_id="sensor.status", domain="sensor")
    register = SimpleNamespace(
        async_get=lambda _hass: None, async_entries_for_config_entry=lambda *_: [eintrag]
    )
    monkeypatch.setattr(stilllegung, "er", register)
    client = SimpleNamespace(
        lon=False, devices=[{"id": kennung, "nv_name": "nvoStatus", "level": "info"}]
    )
    entry = SimpleNamespace(entry_id="eintrag")
    assert stilllegung.entfallende_entitaeten(None, entry, alt, neu, client) == {"sensor.status"}
    assert stilllegung.entfallende_entitaeten(None, entry, alt, alt, client) == set()


def test_eine_entfernte_anlage_waehlt_alles_ohne_geraeteschutz_ab(stilllegung):
    kennungen = stilllegung.abgewaehlte_kennungen(_umfang(["info"]), None, _ALTE_BESCHREIBUNGEN)
    assert set(kennungen) == {d["id"] for d in _ALTE_BESCHREIBUNGEN}
    assert set(kennungen.values()) == {None}


def test_der_stand_auf_der_platte_liefert_die_abgewaehlten_kennungen(stilllegung):
    stand = {"umfang": _umfang(["info", "service"]), "data": {"devices": _ALTE_BESCHREIBUNGEN}}
    assert set(stilllegung.abwahl_aus_stand(stand, _umfang(["info"]))) == {"SN1-0-9-1-0"}
    assert not stilllegung.abwahl_aus_stand(stand, _umfang(["info", "service"]))


def _eintrag_in_hass(hass):
    """Ein Eintrag mit einer Entität in der Registry."""
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, title="PuroWin40", data={}, options={})
    eintrag.add_to_hass(hass)
    entitaet = er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, "SN1-0-0-7-0", config_entry=eintrag
    )
    return eintrag, entitaet.entity_id


def _koordinator(daten):
    """Ein Koordinator, dessen Anlage vollständig eingelesen ist."""
    return SimpleNamespace(
        data=daten,
        client=SimpleNamespace(
            steuerung_kennung=lambda: "steuerung-SN1", _vollstaendig=True, ist_touch=False
        ),
    )


def test_was_zu_einer_luecke_gehoert_wird_nicht_stillgelegt(stilllegung, hass):
    """Ohne Antwort zu ihrer Adresse fehlt die Beschreibung, nicht der Datenpunkt."""
    from homeassistant.helpers import entity_registry as er

    eintrag, entitaet = _eintrag_in_hass(hass)
    koordinator = _koordinator({"devices": [{"id": "anderer", "device_id": "geraet"}]})
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": koordinator})
    register = er.async_get(hass)
    assert register.async_get(entitaet).disabled_by is not None

    register.async_update_entity(entitaet, disabled_by=None)
    koordinator.client.luecken = {"/1/60/0/0/7/0"}
    koordinator.client.ohne_auskunft = lambda kennung: kennung == "SN1-0-0-7-0"
    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": koordinator})
    assert register.async_get(entitaet).disabled_by is None


def test_ein_abruf_ohne_daten_legt_nichts_still(stilllegung, hass):
    """Eine Zeitüberschreitung ist kein weggefallener Datenpunkt.

    Der Erkennungsstand kommt aus dem Zwischenspeicher, die Anlage gilt damit
    als vollständig eingelesen – aber der erste Abruf lief in die
    Zeitüberschreitung und ``coordinator.data`` blieb leer. Die Liste der
    bekannten Datenpunkte war dann leer, und **jede** Entität des Eintrags
    galt als abgewählt: In 1.5.0-beta.9 lagen danach 285 Entitäten still und
    kein einziger Wert stand mehr da.
    """
    from homeassistant.helpers import entity_registry as er

    eintrag, entitaet = _eintrag_in_hass(hass)

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": _koordinator(None)})

    assert er.async_get(hass).async_get(entitaet).disabled_by is None


def test_eine_anlage_ohne_daten_schuetzt_auch_die_andere(stilllegung, hass):
    """Zwei Anlagen: Antwortet eine nicht, wird für keine aufgeräumt.

    Die Deskriptoren beider Anlagen landen in derselben Liste. Fehlt die eine,
    fehlt in der Liste die Hälfte – und die Entitäten der stummen Anlage
    stünden als abgewählt da, obwohl niemand etwas abgewählt hat.
    """
    from homeassistant.helpers import entity_registry as er

    eintrag, entitaet = _eintrag_in_hass(hass)
    koordinatoren = {
        "a": _koordinator({"devices": [{"id": "irgendwas", "enabled_default": True}]}),
        "b": _koordinator(None),
    }

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, koordinatoren)

    assert er.async_get(hass).async_get(entitaet).disabled_by is None


def test_ein_wirklich_weggefallener_datenpunkt_wird_stillgelegt(stilllegung, hass):
    """Die Gegenprobe: Antwortet die Anlage und fehlt der Datenpunkt, gilt er als weg."""
    from homeassistant.helpers import entity_registry as er

    eintrag, entitaet = _eintrag_in_hass(hass)
    koordinator = _koordinator({"devices": [{"id": "ein-anderer", "enabled_default": True}]})

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": koordinator})

    assert (
        er.async_get(hass).async_get(entitaet).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    )


def _beschreibung(kennung, geraet="SN1-0"):
    return {"id": kennung, "enabled_default": True, "device_id": geraet}


def test_eine_abgewaehlte_entitaet_wird_geloescht(stilllegung, hass):
    from homeassistant.helpers import entity_registry as er

    eintrag, entitaet = _eintrag_in_hass(hass)
    stilllegung.abwahl_vormerken(hass, eintrag, {"SN1-0-0-7-0": "SN1-0"})
    koordinator = _koordinator({"devices": [_beschreibung("SN1-0-0-8-0")]})

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": koordinator})

    assert er.async_get(hass).async_get(entitaet) is None


def test_eine_fehlende_entitaet_ausserhalb_der_abwahl_bleibt(stilllegung, hass):
    """Abgewählt ist eine andere Kennung; die fehlende behält Name und Verlauf."""
    from homeassistant.helpers import entity_registry as er

    eintrag, entitaet = _eintrag_in_hass(hass)
    stilllegung.abwahl_vormerken(hass, eintrag, {"SN1-0-9-1-0": "SN1-0"})
    koordinator = _koordinator({"devices": [_beschreibung("SN1-0-0-8-0")]})

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": koordinator})

    assert er.async_get(hass).async_get(entitaet) is not None


def test_ein_stummes_geraet_schuetzt_seine_abgewaehlten_entitaeten(stilllegung, hass):
    """Ohne einen Datenpunkt des Geräts ist nicht belegt, dass die Abwahl es traf."""
    from homeassistant.helpers import entity_registry as er

    eintrag, entitaet = _eintrag_in_hass(hass)
    stilllegung.abwahl_vormerken(hass, eintrag, {"SN1-0-0-7-0": "SN1-0"})
    koordinator = _koordinator({"devices": [_beschreibung("SN1-1-0-8-0", "SN1-1")]})

    stilllegung.abgewaehlte_entitaeten_stilllegen(hass, eintrag, {"a": koordinator})

    assert er.async_get(hass).async_get(entitaet) is not None


# ---------------------------------------------------------------------------
# Meldungen
# ---------------------------------------------------------------------------
def test_beide_einlesemeldungen_haengen_an_derselben_option(einlesen, const):
    """Sonst erschiene die Abschlussmeldung aus dem Nichts – der Fehler aus 1.2.0-beta.4."""
    assert not einlesen.meldung_erwuenscht(None)
    assert not einlesen.meldung_erwuenscht({})
    assert einlesen.meldung_erwuenscht({const.CONF_MELDUNG_EINLESEN: True})


def test_jeder_eintrag_hat_seinen_eigenen_ablageort(erkennungsstand, const):
    """Die Adresse steckt mit drin: Ein Eintrag kann mehrere Anlagen führen."""
    eintrag = _eintrag(const)
    assert erkennungsstand.store_key(eintrag, HOST) != erkennungsstand.store_key(
        eintrag, "192.0.2.11"
    )
    assert "192_0_2_10" in erkennungsstand.store_key(eintrag, HOST)


def test_die_anlagen_kommen_aus_den_eintragsdaten(erkennungsstand, const):
    assert erkennungsstand.systems(_eintrag(const)) == [{CONF_HOST: HOST}]
    assert erkennungsstand.systems(_eintrag(const, systeme=[])) == []


# ---------------------------------------------------------------------------
# Hinweis auf den nötigen Neustart
# ---------------------------------------------------------------------------
def test_der_neustart_hinweis_kommt_und_geht(erkennungsstand, monkeypatch):
    """Er erscheint beim Sprachwechsel und löst sich beim nächsten Start auf.

    Ein Entitätsname entsteht bei der Erzeugung; der Abgleich im Hintergrund
    schreibt ihn nur in den Erkennungsstand.
    """
    from custom_components.heatnexus.hinweise import hinweis_kennung

    angelegt: list[str] = []
    geloescht: list[str] = []
    monkeypatch.setattr(
        erkennungsstand.ir,
        "async_create_issue",
        lambda hass, bereich, kennung, **rest: angelegt.append(kennung),
    )
    monkeypatch.setattr(
        erkennungsstand.ir,
        "async_delete_issue",
        lambda hass, bereich, kennung: geloescht.append(kennung),
    )
    eintrag = SimpleNamespace(entry_id="eintrag1")

    erkennungsstand.neustart_hinweis(None, eintrag, HOST, True)
    erkennungsstand.neustart_hinweis(None, eintrag, HOST, False)

    assert angelegt == [hinweis_kennung("sprache_neustart", HOST, "eintrag1")]
    assert geloescht == [hinweis_kennung("sprache_neustart", HOST, "eintrag1")]


# ---------------------------------------------------------------------------
# Abwahl über den Neustart hinaus
# ---------------------------------------------------------------------------
def test_ein_stand_mit_groesserem_umfang_zeigt_die_abwahl(stilllegung):
    """Der Vergleich im Arbeitsspeicher kennt nur den Moment der Änderung.

    Nach einem Neustart entscheidet der Stand auf der Platte – sonst blieben
    die Entitäten der abgewählten Option für immer abgeschaltet stehen.
    """
    stand = {"umfang": _umfang(["info", "operate"], lon=True)}
    assert stilllegung.abwahl_im_stand(stand, _umfang(["info", "operate"], lon=False))
    assert stilllegung.abwahl_im_stand(stand, _umfang(["info"], lon=True))


def test_ein_stand_mit_kleinerem_umfang_ist_keine_abwahl(stilllegung):
    stand = {"umfang": _umfang(["info"])}
    assert not stilllegung.abwahl_im_stand(stand, _umfang(["info", "operate"]))
    assert not stilllegung.abwahl_im_stand(stand, _umfang(["info"]))


@pytest.mark.parametrize("stand", [None, {}, {"umfang": "kein Wörterbuch"}, "kaputt"])
def test_ein_stand_ohne_umfang_loest_nichts_aus(stilllegung, stand):
    """Stände aus einer Fassung vor dieser Prüfung beweisen nichts."""
    assert not stilllegung.abwahl_im_stand(stand, _umfang(["info"]))


# ---------------------------------------------------------------------------
# Waisen einer abgeschalteten Quelle
# ---------------------------------------------------------------------------
def test_netzwerkvariablen_bei_abgeschaltetem_bus_gelten_als_abgewaehlt(stilllegung):
    umfaenge = {HOST: _umfang(["info"], lon=False)}
    assert stilllegung.quelle_abgeschaltet("0702ab12cd34-nv-0-1-nvostatus", umfaenge)


def test_netzwerkvariablen_bei_eingeschaltetem_bus_bleiben(stilllegung):
    """Sie fehlen dann aus einem anderen Grund und behalten Name und Verlauf."""
    umfaenge = {HOST: _umfang(["info"], lon=True)}
    assert not stilllegung.quelle_abgeschaltet("0702ab12cd34-nv-0-1-nvostatus", umfaenge)


def test_eine_zweite_anlage_mit_bus_schuetzt_die_kennungen(stilllegung):
    umfaenge = {HOST: _umfang(["info"], lon=False), "192.0.2.11": _umfang(["info"], lon=True)}
    assert not stilllegung.quelle_abgeschaltet("0702ab12cd34-nv-0-1-nvostatus", umfaenge)


@pytest.mark.parametrize("kennung", [None, "", "0702ab12cd34-0-39-91-0"])
def test_ein_gewoehnlicher_datenpunkt_wird_nur_stillgelegt(stilllegung, kennung):
    """Kein Bus-Wert – über ihn entscheidet allein der Umfangsvergleich."""
    assert not stilllegung.quelle_abgeschaltet(kennung, {HOST: _umfang(["info"], lon=False)})


# ---------------------------------------------------------------------------
# Eine magere Erkennung darf den bekannten Stand nicht abräumen
# ---------------------------------------------------------------------------
def test_ein_magerer_lauf_wird_verworfen():
    """Eine schwächelnde Steuerung meldet weniger – der alte Stand bleibt."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.oids = {f"/1/60/0/9/{n}/0" for n in range(30)}
    vorher = {"oids": sorted(f"/1/60/0/9/{n}/0" for n in range(100))}
    assert client._erkennung_zu_mager(vorher) is True


def test_ein_vollstaendiger_lauf_gilt():
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.oids = {f"/1/60/0/9/{n}/0" for n in range(95)}
    vorher = {"oids": sorted(f"/1/60/0/9/{n}/0" for n in range(100))}
    assert client._erkennung_zu_mager(vorher) is False


def _zwei_heizkreise() -> dict:
    """Vorheriger Stand: zwei gleich große Heizkreise an Knoten 15."""
    oids = [f"/1/15/{fct}/0/{n}/0" for fct in (0, 1) for n in range(30)]
    return {"oids": sorted(oids), "struktur": ["15", "15/0/14", "15/1/14"]}


def test_eine_entfernte_funktion_macht_den_lauf_nicht_mager():
    """Fehlt ein Heizkreis in `/1`, fehlen seine Datenpunkte zu Recht."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.oids = {f"/1/15/0/0/{n}/0" for n in range(30)}
    client._struktur = ["15", "15/0/14"]
    assert client._erkennung_zu_mager(_zwei_heizkreise()) is False


def test_bei_gleicher_struktur_bleibt_der_schutz():
    """Meldet `/1` beide Heizkreise, fehlt der zweite nicht zu Recht."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.oids = {f"/1/15/0/0/{n}/0" for n in range(30)}
    client._struktur = ["15", "15/0/14", "15/1/14"]
    assert client._erkennung_zu_mager(_zwei_heizkreise()) is True


def test_ohne_vorherigen_stand_gilt_jeder_lauf():
    """Beim Ersteinlesen gibt es nichts zu vergleichen."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.oids = {"/1/60/0/0/7/0"}
    assert client._erkennung_zu_mager(None) is False


def test_eine_kleine_anlage_wird_nicht_geschuetzt():
    """Unter der Mindestzahl ist jeder Vergleich Zufall."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.oids = {"/1/60/0/0/7/0"}
    assert client._erkennung_zu_mager({"oids": ["/1/60/0/0/7/0", "/1/60/0/0/8/0"]}) is False
