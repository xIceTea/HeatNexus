"""Profil „Individuell“ mit eigenen Minuten und der Schongang ohne InfoWIN Touch."""

from __future__ import annotations

import pytest

from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():
    from custom_components.heatnexus import _client_bauen
    from custom_components.heatnexus.client.abrufumfang import (
        abrufminuten,
        grundtakt_s,
        ziele_im_profil,
    )
    from custom_components.heatnexus.const import (
        POLL_BEFUND,
        POLL_FAST,
        POLL_NORMAL,
        POLL_SLOW,
        PROFIL_INDIVIDUELL,
        PROFIL_SCHONGANG,
    )
    from custom_components.heatnexus.erkennungsstand import umfang_der_anlage
    from custom_components.heatnexus.helpers import poll_takte

    from .anlagenkatalog import erkennen
    from .test_einstellungen_befehle import (
        HOST,
        PLUS,
        TOUCH,
        _eintrag,
        _je_kennung,
        _lesen,
        _speichern,
    )


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return


def _abstaende(profil: str, touch: bool, minuten: tuple[int, ...], intervall: int) -> dict:
    takte = poll_takte(intervall, ziele_im_profil(profil, touch, minuten))
    return {klasse: takt * intervall for klasse, takt in takte.items()}


@pytest.mark.parametrize(
    "minuten", [(1, 2, 15), (2, 5, 15), (3, 7, 20), (10, 30, 60), (30, 60, 180)]
)
def test_die_minuten_gelten_genau_und_die_auswertung_behaelt_ihren_takt(minuten):
    abstaende = _abstaende(PROFIL_INDIVIDUELL, True, minuten, grundtakt_s(minuten))

    assert tuple(abstaende[k] // 60 for k in (POLL_FAST, POLL_NORMAL, POLL_SLOW)) == minuten
    assert abstaende[POLL_BEFUND] == 300


async def test_der_schongang_ohne_touch_liest_alle_zwei_fuenf_und_fuenfzehn_minuten():
    client, _, _ = await erkennen("biowin-1415-puffer", "betreiber")
    client.geraeteinfo = {"device": "MB6600"}
    client.update_interval = 60
    client.profil_waehlen(PROFIL_SCHONGANG)
    takte = client._takte()

    assert [takte[k] for k in (POLL_FAST, POLL_NORMAL, POLL_BEFUND, POLL_SLOW)] == [2, 5, 5, 15]


def test_kuerzere_werte_werden_angehoben_und_grenzen_gelten():
    def minuten(mess, betrieb, einstell):
        return abrufminuten(
            {
                "abruf_messwerte": mess,
                "abruf_betriebswerte": betrieb,
                "abruf_einstellwerte": einstell,
            }
        )

    assert abrufminuten({}) == (1, 2, 15)
    assert minuten(10, 5, 8) == (10, 10, 10)
    assert minuten(0, 90, 999) == (1, 60, 180)


async def test_individuell_speichert_minuten_und_stellt_den_abruf_um(hass, hass_ws_client):
    eintrag = await _eintrag(hass, PLUS)
    wahl = {"abruf": "individuell", "abruf_messwerte": 10, "abruf_betriebswerte": 5}
    antwort = await _speichern(
        hass, hass_ws_client, eintrag, steuerungen={HOST: wahl | {"abruf_einstellwerte": 30}}
    )
    await hass.async_block_till_done()

    assert antwort["success"]
    gespeichert = eintrag.options[HOST]
    assert gespeichert["profil"] == "individuell"
    assert abrufminuten(gespeichert) == (10, 10, 30)
    assert gespeichert["abruf_betriebswerte"] == 10
    client = _client_bauen({"host": HOST, "password": "x"}, umfang_der_anlage(hass, eintrag, HOST))
    assert (client.profil, client.update_interval) == ("individuell", 300)
    assert [client._takte()[k] for k in (POLL_FAST, POLL_NORMAL, POLL_SLOW)] == [2, 2, 6]


async def test_ausgeblendete_minuten_tragen_keinen_gelben_punkt(hass, hass_ws_client):
    """Sie kämen erst mit „Individuell“ ins Bild; der Punkt am Menü ginge sonst nie weg."""
    await _eintrag(hass, PLUS)
    felder = _je_kennung((await _lesen(hass, hass_ws_client))["steuerungen"][0]["felder"])
    assert not any(felder[f"abruf_{art}"]["neu"] for art in ("messwerte", "einstellwerte"))


def test_eine_hinzugefuegte_steuerung_erbt_die_minuten_nicht():
    from custom_components.heatnexus.const import ABRUFMINUTEN
    from custom_components.heatnexus.steuerungen import EIGENE_OPTIONEN

    assert {s for s, *_ in ABRUFMINUTEN} <= set(EIGENE_OPTIONEN)


async def test_am_touch_nennt_die_pruefung_die_tage_bis_zum_hinweis(hass, hass_ws_client):
    eintrag = await _eintrag(hass, TOUCH)
    felder = _je_kennung((await _lesen(hass, hass_ws_client))["steuerungen"][0]["felder"])
    assert felder["abruf_messwerte"]["nur_bei"] == {"abruf": "individuell"}
    tage = []
    for minuten in ((1, 2, 15), (5, 15, 30), (30, 60, 180)):
        namen = ("abruf_messwerte", "abruf_betriebswerte", "abruf_einstellwerte")
        eingabe = {"abruf": "individuell", **dict(zip(namen, minuten, strict=True))}
        antwort = await _speichern(
            hass, hass_ws_client, eintrag, steuerungen={HOST: eingabe}, nur_pruefen=True
        )
        tage.append(antwort["result"]["hinweis_tage"][HOST])

    assert felder["abruf_einstellwerte"]["stand"]["tage"] == tage[0]
    assert float(tage[0].lstrip("< ")) < float(tage[1]) < float(tage[2])
