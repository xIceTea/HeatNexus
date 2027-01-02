"""Einstellungen der Oberfläche je Benutzer über WebSocket: Reiterfolge, Kopfzeile, Menütaste."""

from __future__ import annotations

import asyncio

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


async def _senden(client, **nachricht) -> dict:
    await client.send_json_auto_id(nachricht)
    return await client.receive_json()


async def test_reiterfolge_und_ausgeblendete_reiter_bleiben_gespeichert(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)

    antwort = await _senden(
        client,
        type="heatnexus/anordnung/einstellungen",
        einstellungen={"reiter": ["uebersicht", "zeitprogramme"], "reiter_versteckt": ["hilfe"]},
    )
    assert antwort["success"], antwort

    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["reiter"] == ["uebersicht", "zeitprogramme"]
    assert gelesen["einstellungen"]["reiter_versteckt"] == ["hilfe"]


async def test_kopfzeile_und_menuetaste_werden_gespeichert_unbekannte_abgewiesen(
    hass, hass_ws_client
):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)

    antwort = await _senden(
        client,
        type="heatnexus/anordnung/einstellungen",
        einstellungen={
            "kopf": "farbig",
            "menue": "taste",
            "alle": "zusammen",
            "strang": "verkleinern",
            "strang_groesse": "gross",
            "werte_groesse": "klein",
            "werte_lage": "unter",
            "beschriftung_grund": "#ffffff",
            "beschriftung_deckkraft": "40",
            "beschriftung_schrift": "#ff69b4",
            "zp_farbskala": "eigene",
            "zp_farbe_kuehl": "#112233",
            "zp_farbe_normal": "#445566",
            "zp_farbe_warm": "#778899",
        },
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["kopf"] == "farbig"
    assert gelesen["einstellungen"]["menue"] == "taste"
    assert gelesen["einstellungen"]["alle"] == "zusammen"
    assert gelesen["einstellungen"]["strang"] == "verkleinern"
    assert gelesen["einstellungen"]["strang_groesse"] == "gross"
    assert gelesen["einstellungen"]["werte_groesse"] == "klein"
    assert gelesen["einstellungen"]["werte_lage"] == "unter"
    assert gelesen["einstellungen"]["beschriftung_schrift"] == "#ff69b4"
    assert gelesen["einstellungen"]["beschriftung_deckkraft"] == "40"
    assert gelesen["einstellungen"]["zp_farbskala"] == "eigene"
    assert [gelesen["einstellungen"][f"zp_farbe_{s}"] for s in ("kuehl", "normal", "warm")] == [
        "#112233",
        "#445566",
        "#778899",
    ]

    for fremd in (
        {"kopf": "bunt"},
        {"strang": "falten"},
        {"strang_groesse": "riesig"},
        {"werte_lage": "daneben"},
        {"beschriftung_grund": "pink"},
        {"beschriftung_deckkraft": "101"},
        {"zp_farbe_warm": "url(x)"},
    ):
        antwort = await _senden(
            client, type="heatnexus/anordnung/einstellungen", einstellungen=fremd
        )
        assert not antwort["success"], fremd


async def test_unbekannter_reiter_wird_abgewiesen(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)

    antwort = await _senden(
        client,
        type="heatnexus/anordnung/einstellungen",
        einstellungen={"reiter": ["gibt_es_nicht"]},
    )
    assert not antwort["success"]


async def test_offene_erzeuger_werden_je_ansicht_gespeichert(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = {"anlage:waermepumpe1": False, "alle:kessel1": True}

    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"erzeuger": wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["erzeuger"] == wahl


async def test_erzeugerwahl_ohne_ansicht_oder_ueber_der_grenze_wird_abgewiesen(
    hass, hass_ws_client
):
    from custom_components.heatnexus.anordnung import ERZEUGER_MAX, async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    zu_viele = {f"anlage:teil{nummer}": True for nummer in range(ERZEUGER_MAX + 1)}

    for wahl in ({"teil": True}, {"anlage:teil": "offen"}, zu_viele):
        antwort = await _senden(
            client, type="heatnexus/anordnung/einstellungen", einstellungen={"erzeuger": wahl}
        )
        assert not antwort["success"], wahl


async def test_die_wahl_fuer_im_blick_wird_je_anlage_gespeichert(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = {"anlage1": ["geraet1|brennstoff", "/1/60/0|laufzeit"], "anlage2": []}

    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"im_blick": wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["im_blick"] == wahl


async def test_im_blick_ueber_der_grenze_oder_in_falscher_form_wird_abgewiesen(
    hass, hass_ws_client
):
    from custom_components.heatnexus.anordnung import (
        IM_BLICK_ANLAGEN,
        IM_BLICK_MAX,
        async_register_anordnung,
    )

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    zu_viele = {"anlage1": [f"teil|art{nummer}" for nummer in range(IM_BLICK_MAX + 1)]}
    zu_viele_anlagen = {f"anlage{nummer}": [] for nummer in range(IM_BLICK_ANLAGEN + 1)}

    for wahl in (
        ["teil|art"],
        {"anlage1": "teil|art"},
        {"anlage1": [""]},
        zu_viele,
        zu_viele_anlagen,
    ):
        antwort = await _senden(
            client, type="heatnexus/anordnung/einstellungen", einstellungen={"im_blick": wahl}
        )
        assert not antwort["success"], wahl


async def test_die_wahl_fuer_den_schnellzugriff_wird_je_anlage_gespeichert(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = {"anlage1": ["SN1-16-0|betriebswahl", "SN1-14-0|warmwasser_laden"], "anlage2": []}

    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"schnellzugriff": wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["schnellzugriff"] == wahl


async def test_eine_doppelte_taste_im_schnellzugriff_wird_einmal_gespeichert(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = {"anlage1": ["teil1|art", "teil2|art", "teil1|art"]}

    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"schnellzugriff": wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["schnellzugriff"] == {"anlage1": ["teil1|art", "teil2|art"]}


async def test_schnellzugriff_ueber_der_grenze_oder_in_falscher_form_wird_abgewiesen(
    hass, hass_ws_client
):
    from custom_components.heatnexus.anordnung import (
        SCHNELLZUGRIFF_WAHL_ANLAGEN,
        SCHNELLZUGRIFF_WAHL_MAX,
        async_register_anordnung,
    )

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    assert SCHNELLZUGRIFF_WAHL_MAX == 12
    zu_viele = {"anlage1": [f"teil{nummer}|art" for nummer in range(SCHNELLZUGRIFF_WAHL_MAX + 1)]}
    zu_viele_anlagen = {f"anlage{nummer}": [] for nummer in range(SCHNELLZUGRIFF_WAHL_ANLAGEN + 1)}

    for wahl in (
        ["teil|art"],
        {"anlage1": "teil|art"},
        {"anlage1": [""]},
        zu_viele,
        zu_viele_anlagen,
    ):
        antwort = await _senden(
            client, type="heatnexus/anordnung/einstellungen", einstellungen={"schnellzugriff": wahl}
        )
        assert not antwort["success"], wahl


async def test_die_reihenfolge_im_systemstatus_wird_je_anlage_gespeichert(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import (
        STATUS_ORDNUNG_ANLAGEN,
        STATUS_ORDNUNG_MAX,
        async_register_anordnung,
    )

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = {"anlage1": ["regelung", "erzeuger:aero", "status:sensor.a", "regelung"]}
    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"status_ordnung": wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["status_ordnung"] == {
        "anlage1": ["regelung", "erzeuger:aero", "status:sensor.a"]
    }
    zu_viele = {"anlage1": [f"status:sensor.{nummer}" for nummer in range(STATUS_ORDNUNG_MAX + 1)]}
    zu_viele_anlagen = {f"anlage{nummer}": [] for nummer in range(STATUS_ORDNUNG_ANLAGEN + 1)}
    for falsch in (["regelung"], {"anlage1": "regelung"}, zu_viele, zu_viele_anlagen):
        antwort = await _senden(
            client,
            type="heatnexus/anordnung/einstellungen",
            einstellungen={"status_ordnung": falsch},
        )
        assert not antwort["success"], falsch


async def test_ausgeblendete_gruppen_der_auswertung_werden_je_nutzer_gespeichert(
    hass, hass_ws_client
):
    from custom_components.heatnexus.anordnung import GRUPPEN_MAX, async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = ["anlage1|heizkreis|/1/15/0", "anlage1|kessel|"]
    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"gruppen_versteckt": wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["gruppen_versteckt"] == wahl

    zu_viele = [f"anlage|heizkreis|{nummer}" for nummer in range(GRUPPEN_MAX + 1)]
    for falsch in ("anlage1|kessel|", [""], zu_viele):
        antwort = await _senden(
            client,
            type="heatnexus/anordnung/einstellungen",
            einstellungen={"gruppen_versteckt": falsch},
        )
        assert not antwort["success"], falsch


async def test_reiter_auswertung_zuruecksetzen_blendet_die_gruppen_wieder_ein(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = ["anlage1|kessel|"]
    await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"gruppen_versteckt": wahl}
    )
    await _senden(client, type="heatnexus/anordnung/zuruecksetzen", reiter="uebersicht")
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["gruppen_versteckt"] == wahl

    await _senden(client, type="heatnexus/anordnung/zuruecksetzen", reiter="befund")
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert "gruppen_versteckt" not in (gelesen.get("einstellungen") or {})


async def test_reiter_auswertung_zuruecksetzen_macht_kacheln_schmal(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    einstellungen = {
        "kacheln_breit": ["anlage1|/1/60/0|energie"],
        "kacheln_schmal": ["anlage1|/1/60/0|laufzeit"],
        "hinweise_versteckt": ["anlage1|hk|raeume"],
    }
    await _senden(client, type="heatnexus/anordnung/einstellungen", einstellungen=einstellungen)
    await _senden(client, type="heatnexus/anordnung/zuruecksetzen", reiter="befund")
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]["einstellungen"]
    assert "kacheln_breit" not in gelesen and "kacheln_schmal" not in gelesen
    assert gelesen["hinweise_versteckt"] == einstellungen["hinweise_versteckt"]


async def test_reiter_uebersicht_zuruecksetzen_nimmt_schnellzugriff_und_im_blick_mit(
    hass, hass_ws_client
):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    einstellungen = {
        "schnellzugriff": {"anlage1": ["kessel|kaminkehrer"]},
        "im_blick": {"anlage1": ["hk|raeume"]},
        "status_ordnung": {"anlage1": ["regelung"]},
        "status_wahl": {"anlage1": ["status:sensor.a"]},
        "status_bestand": True,
        "kreis_wahl": {"anlage1": ["weg:kreis:climate.a"]},
        "kopf": "farbig",
    }
    await _senden(client, type="heatnexus/anordnung/einstellungen", einstellungen=einstellungen)
    await _senden(
        client, type="heatnexus/anordnung/setzen", reiter="uebersicht", anordnung={"spalten": 2}
    )
    await _senden(client, type="heatnexus/anordnung/zuruecksetzen", reiter="uebersicht")
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert "uebersicht" not in gelesen
    assert gelesen["einstellungen"] == {"kopf": "farbig"}


async def test_alle_reiter_zuruecksetzen_behaelt_die_darstellung(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    einstellungen = {"kopf": "farbig", "menue": "taste", "kacheln_breit": ["a|b|c"]}
    await _senden(client, type="heatnexus/anordnung/einstellungen", einstellungen=einstellungen)
    for reiter in ("uebersicht", "befund"):
        await _senden(
            client, type="heatnexus/anordnung/setzen", reiter=reiter, anordnung={"spalten": 1}
        )
    await _senden(client, type="heatnexus/anordnung/zuruecksetzen")
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen == {"einstellungen": {"kopf": "farbig", "menue": "taste"}}


async def test_breite_kacheln_der_auswertung_werden_je_nutzer_gespeichert(
    hass, hass_ws_client, hass_admin_user, hass_read_only_user, hass_read_only_access_token
):
    from custom_components.heatnexus.anordnung import KACHELN_BREIT_MAX, async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = ["anlage1|/1/60/0|laufzeit", "anlage1|/1/15/0|raeume"]
    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"kacheln_breit": wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["kacheln_breit"] == wahl

    # Ein zweiter Benutzer sieht die Wahl nicht und behält seine eigene.
    assert hass_admin_user.id != hass_read_only_user.id
    andere = await hass_ws_client(hass, hass_read_only_access_token)
    fremd = (await _senden(andere, type="heatnexus/anordnung"))["result"]
    assert "kacheln_breit" not in (fremd.get("einstellungen") or {})
    eigene = ["anlage1|/1/15/0|raeume"]
    antwort = await _senden(
        andere, type="heatnexus/anordnung/einstellungen", einstellungen={"kacheln_breit": eigene}
    )
    assert antwort["success"], antwort
    fremd = (await _senden(andere, type="heatnexus/anordnung"))["result"]
    assert fremd["einstellungen"]["kacheln_breit"] == eigene
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["kacheln_breit"] == wahl

    zu_viele = [f"anlage|teil|art{nummer}" for nummer in range(KACHELN_BREIT_MAX + 1)]
    for falsch in ("anlage1|/1/60/0|laufzeit", [""], zu_viele):
        antwort = await _senden(
            client,
            type="heatnexus/anordnung/einstellungen",
            einstellungen={"kacheln_breit": falsch},
        )
        assert not antwort["success"], falsch


async def test_ausgeblendete_hinweise_der_auswertung_werden_je_nutzer_gespeichert(
    hass, hass_ws_client, hass_admin_user, hass_read_only_user, hass_read_only_access_token
):
    from custom_components.heatnexus.anordnung import HINWEISE_MAX, async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = ["anlage1|/1/15/0|raeume"]
    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"hinweise_versteckt": wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["hinweise_versteckt"] == wahl

    # Ein zweiter Benutzer sieht die Wahl nicht und behält seine eigene.
    assert hass_admin_user.id != hass_read_only_user.id
    andere = await hass_ws_client(hass, hass_read_only_access_token)
    fremd = (await _senden(andere, type="heatnexus/anordnung"))["result"]
    assert "hinweise_versteckt" not in (fremd.get("einstellungen") or {})
    eigene = ["anlage1|kessel|laufzeit"]
    antwort = await _senden(
        andere,
        type="heatnexus/anordnung/einstellungen",
        einstellungen={"hinweise_versteckt": eigene},
    )
    assert antwort["success"], antwort
    fremd = (await _senden(andere, type="heatnexus/anordnung"))["result"]
    assert fremd["einstellungen"]["hinweise_versteckt"] == eigene
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["hinweise_versteckt"] == wahl

    zu_viele = [f"anlage|teil|art{nummer}" for nummer in range(HINWEISE_MAX + 1)]
    for falsch in ("anlage1|/1/15/0|raeume", [""], zu_viele):
        antwort = await _senden(
            client,
            type="heatnexus/anordnung/einstellungen",
            einstellungen={"hinweise_versteckt": falsch},
        )
        assert not antwort["success"], falsch


async def test_gewaehlter_heizkreis_der_automatik_wird_je_nutzer_gespeichert(
    hass, hass_ws_client, hass_admin_user, hass_read_only_user, hass_read_only_access_token
):
    from custom_components.heatnexus.anordnung import HEIZKREISWAHL_MAX, async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = {"anlage1": "geraet-hk2", "*alle": "geraet-hk1"}
    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"heizkreis_wahl": wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["heizkreis_wahl"] == wahl

    # Ein zweiter Benutzer sieht die Wahl nicht und behält seine eigene.
    assert hass_admin_user.id != hass_read_only_user.id
    andere = await hass_ws_client(hass, hass_read_only_access_token)
    fremd = (await _senden(andere, type="heatnexus/anordnung"))["result"]
    assert "heizkreis_wahl" not in (fremd.get("einstellungen") or {})
    eigene = {"anlage1": "geraet-hk1"}
    antwort = await _senden(
        andere, type="heatnexus/anordnung/einstellungen", einstellungen={"heizkreis_wahl": eigene}
    )
    assert antwort["success"], antwort
    fremd = (await _senden(andere, type="heatnexus/anordnung"))["result"]
    assert fremd["einstellungen"]["heizkreis_wahl"] == eigene
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["heizkreis_wahl"] == wahl

    zu_viele = {f"anlage{nummer}": "hk" for nummer in range(HEIZKREISWAHL_MAX + 1)}
    for falsch in ("geraet-hk2", {"anlage1": ""}, zu_viele):
        antwort = await _senden(
            client,
            type="heatnexus/anordnung/einstellungen",
            einstellungen={"heizkreis_wahl": falsch},
        )
        assert not antwort["success"], falsch


async def test_farbsatz_und_helligkeit_werden_gespeichert(hass, hass_ws_client):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)

    neu = {"farbsatz": "windhager", "helligkeit": "dunkel"}
    antwort = await _senden(client, type="heatnexus/anordnung/einstellungen", einstellungen=neu)
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]["einstellungen"]
    assert {k: gelesen[k] for k in neu} == neu

    falsch = {"farbsatz": "windhager", "helligkeit": "grell"}
    antwort = await _senden(client, type="heatnexus/anordnung/einstellungen", einstellungen=falsch)
    assert not antwort["success"]


async def test_ein_alter_farbsatz_vom_offenen_browser_wird_uebersetzt(hass, hass_ws_client):
    """Ein Browser mit dem Stand vor dem Update schickt bis zum Neuladen noch den alten Wert."""
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)

    alt = {"farbsatz": "hell"}
    antwort = await _senden(client, type="heatnexus/anordnung/einstellungen", einstellungen=alt)
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]["einstellungen"]
    assert (gelesen["farbsatz"], gelesen["helligkeit"]) == ("heatnexus", "hell")


async def test_der_gespeicherte_alte_farbsatz_wird_beim_laden_uebersetzt(
    hass, hass_ws_client, hass_storage, hass_admin_user
):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    hass_storage["heatnexus.anordnung"] = {
        "version": 1,
        "minor_version": 1,
        "key": "heatnexus.anordnung",
        "data": {"benutzer": {hass_admin_user.id: {"einstellungen": {"farbsatz": "terrakotta"}}}},
    }
    async_register_anordnung(hass)
    client = await hass_ws_client(hass)

    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]["einstellungen"]
    assert (gelesen["farbsatz"], gelesen["helligkeit"]) == ("terrakotta", "dunkel")


async def test_farbskala_der_zeitprogramme_wird_gespeichert_unbekannte_abgewiesen(
    hass, hass_ws_client
):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)

    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={"zp_farbskala": "blaurot"}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"]["zp_farbskala"] == "blaurot"

    antwort = await _senden(
        client,
        type="heatnexus/anordnung/einstellungen",
        einstellungen={"zp_farbskala": "regenbogen"},
    )
    assert not antwort["success"]


@pytest.mark.parametrize("name", ["vorschau_zu", "lon_bridge"])
async def test_ein_schalter_der_oberflaeche_wird_je_benutzer_gespeichert(
    hass, hass_ws_client, name
):
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)

    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={name: True}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"][name] is True
    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={name: "zu"}
    )
    assert not antwort["success"], antwort


async def test_zwei_gleichzeitige_erste_zugriffe_behalten_beide_aenderungen(hass, monkeypatch):
    """Beide warten auf dasselbe Laden; der zweite darf die Änderung des ersten nicht verdecken."""
    from custom_components.heatnexus.anordnung import _store, anordnung_lesen, anordnung_setzen

    async def laden():
        await asyncio.sleep(0)
        return {"benutzer": {}}

    monkeypatch.setattr(_store(hass), "async_load", laden)
    await asyncio.gather(
        anordnung_setzen(hass, "a", "uebersicht", {"spalten": 1}),
        anordnung_setzen(hass, "b", "uebersicht", {"spalten": 2}),
    )

    assert (await anordnung_lesen(hass, "a")) == {"uebersicht": {"spalten": 1}}
    assert (await anordnung_lesen(hass, "b")) == {"uebersicht": {"spalten": 2}}


@pytest.mark.parametrize("schluessel", ["status_wahl", "kreis_wahl"])
async def test_die_auswahl_der_werte_wird_je_anlage_gespeichert(hass, hass_ws_client, schluessel):
    from custom_components.heatnexus.anordnung import (
        STATUS_ORDNUNG_ANLAGEN,
        STATUS_WAHL_MAX,
        async_register_anordnung,
    )

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = {"anlage1": ["status:sensor.b", "status:sensor.a", "status:sensor.b"], "anlage2": []}
    antwort = await _senden(
        client, type="heatnexus/anordnung/einstellungen", einstellungen={schluessel: wahl}
    )
    assert antwort["success"], antwort
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]["einstellungen"]
    assert gelesen == {
        schluessel: {"anlage1": ["status:sensor.b", "status:sensor.a"], "anlage2": []}
    }

    zu_viele = {"anlage1": [f"status:sensor.{nummer}" for nummer in range(STATUS_WAHL_MAX + 1)]}
    zu_viele_anlagen = {f"anlage{nummer}": [] for nummer in range(STATUS_ORDNUNG_ANLAGEN + 1)}
    for falsch in (["a"], {"anlage1": "a"}, {"anlage1": [""]}, zu_viele, zu_viele_anlagen):
        antwort = await _senden(
            client, type="heatnexus/anordnung/einstellungen", einstellungen={schluessel: falsch}
        )
        assert not antwort["success"], falsch


async def test_kreisfarbe_und_klappzeile_werden_gespeichert_und_richtig_zurueckgesetzt(
    hass, hass_ws_client
):
    """Die Farbe gehört zur Darstellung und bleibt; die Klappzeile geht mit der Auswertung zurück."""
    from custom_components.heatnexus.anordnung import async_register_anordnung

    async_register_anordnung(hass)
    client = await hass_ws_client(hass)
    wahl = {"kreisfarbe": "temperatur", "kennwerte_offen": True}
    antwort = await _senden(client, type="heatnexus/anordnung/einstellungen", einstellungen=wahl)
    assert antwort["success"], antwort
    for falsch in ({"kreisfarbe": "bunt"}, {"kennwerte_offen": "ja"}, {"status_bestand": "ja"}):
        antwort = await _senden(
            client, type="heatnexus/anordnung/einstellungen", einstellungen=falsch
        )
        assert not antwort["success"], falsch
    await _senden(client, type="heatnexus/anordnung/zuruecksetzen", reiter="uebersicht")
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"] == wahl
    await _senden(client, type="heatnexus/anordnung/zuruecksetzen")
    gelesen = (await _senden(client, type="heatnexus/anordnung"))["result"]
    assert gelesen["einstellungen"] == {"kreisfarbe": "temperatur"}


def _abgelegt(einstellungen: dict, unterfassung: int = 1) -> dict:
    return {
        "version": 2,
        "minor_version": unterfassung,
        "key": "heatnexus.anordnung",
        "data": {"benutzer": einstellungen},
    }


async def test_das_update_kennzeichnet_nur_wer_den_systemstatus_schon_geordnet_hat(
    hass, hass_storage
):
    from custom_components.heatnexus.anordnung import anordnung_lesen

    geordnet = {"status_ordnung": {"anlage1": ["regelung"]}, "kopf": "farbig"}
    hass_storage["heatnexus.anordnung"] = _abgelegt(
        {
            "alt": {"einstellungen": geordnet, "uebersicht": {"spalten": 2}},
            "leer": {"einstellungen": {"status_ordnung": {"anlage1": []}}},
            "ohne": {"uebersicht": {"spalten": 2}},
        }
    )
    assert await anordnung_lesen(hass, "alt") == {
        "einstellungen": {**geordnet, "status_bestand": True},
        "uebersicht": {"spalten": 2},
    }
    assert "status_bestand" not in (await anordnung_lesen(hass, "leer"))["einstellungen"]
    assert await anordnung_lesen(hass, "ohne") == {"uebersicht": {"spalten": 2}}
    # Die Hauptfassung bleibt, damit ein älterer Stand der Integration die Datei noch lädt.
    gesichert = hass_storage["heatnexus.anordnung"]
    assert (gesichert["version"], gesichert["minor_version"]) == (2, 2)
    assert gesichert["data"]["benutzer"]["alt"]["einstellungen"]["status_bestand"] is True


async def test_wer_nach_dem_update_ordnet_gilt_auch_nach_einem_rueckweg_nicht_als_bestand(
    hass, hass_storage
):
    from custom_components.heatnexus.anordnung import (
        anordnung_lesen,
        anordnung_zuruecksetzen,
        einstellungen_setzen,
    )

    ordnung = {"status_ordnung": {"anlage1": ["regelung"]}}
    hass_storage["heatnexus.anordnung"] = _abgelegt({"alt": {"einstellungen": ordnung}})

    def neu_laden() -> None:
        hass.data.pop("heatnexus_anordnung")
        hass.data.pop("heatnexus_anordnung_store")

    async def bestand(benutzer: str) -> bool | None:
        return (await anordnung_lesen(hass, benutzer))["einstellungen"].get("status_bestand")

    assert await bestand("alt") is True
    await einstellungen_setzen(hass, "neu", ordnung)
    assert await bestand("neu") is False
    # Weiteres Ordnen nimmt dem Bestand nichts.
    await einstellungen_setzen(hass, "alt", {"status_ordnung": {"anlage1": ["erzeuger:a"]}})
    neu_laden()
    assert (await bestand("alt"), await bestand("neu")) == (True, False)

    # Ein älterer Stand legt die Datei wieder mit Unterfassung 1 ab.
    stand = hass_storage["heatnexus.anordnung"]["data"]["benutzer"]
    hass_storage["heatnexus.anordnung"] = _abgelegt(
        {**stand, "dazwischen": {"einstellungen": ordnung}}
    )
    neu_laden()
    assert (await bestand("alt"), await bestand("neu")) == (True, False)
    assert await bestand("dazwischen") is True

    await anordnung_zuruecksetzen(hass, "alt", "uebersicht")
    await einstellungen_setzen(hass, "alt", ordnung)
    assert await bestand("alt") is False
