"""Aufgenommene Kennungen in der Erkennung: Deskriptor nach Schema, auch außerhalb der gewählten Ebenen."""

from __future__ import annotations

import pytest

from .anlagenkatalog import HOST, UMFAENGE, Nachspiel
from .conftest import requires_ha
from .test_ebene_auf_zeit import ANLAGE, HYSTERESE, WERK

pytestmark = requires_ha()

ALLE_EBENEN = ("info", "operate", "service", "oem")


async def _erkennen(aufgenommen: tuple[str, ...], **umfang):
    """Wie `anlagenkatalog.erkennen` mit Betreiberumfang; die Kennungen stehen vor dem Einlesen fest."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(HOST, "x", **{**UMFAENGE["betreiber"], **umfang})
    Nachspiel(ANLAGE).einsetzen(client)
    await client.async_init_basic()
    client.aufgenommen = frozenset(client._kennung(oid) for oid in aufgenommen)
    await client.async_init()
    return client


def _deskriptor(client, oid: str) -> dict | None:
    return next((d for d in client.devices if d.get("oid") == oid), None)


async def test_aufgenommene_adresse_bekommt_deskriptor_nach_schema():
    client = await _erkennen((WERK, HYSTERESE))
    werk, service = _deskriptor(client, WERK), _deskriptor(client, HYSTERESE)
    assert werk is not None and service is not None, "auch ohne gewählte Ebene"
    assert werk["id"] == client._kennung(WERK) and werk["id"].endswith("-0-40-92-0")
    assert werk["level"] == "oem" and werk["enabled_default"] is True
    assert werk["type"] not in ("number", "select"), "Werksebene bleibt nur lesbar"
    assert service["enabled_default"] is True
    assert not client.aufgenommene_fehlen()


@pytest.mark.parametrize(
    ("ebenen", "bedienung", "bedienbar"),
    [(ALLE_EBENEN, True, True), (ALLE_EBENEN, False, False), (ALLE_EBENEN[:-1], True, False)],
)
async def test_ein_angehakter_werkswert_folgt_der_freigabe(ebenen, bedienung, bedienbar):
    """Mit Herstellerparametern und Bedienung stellt der Nutzer ihn wie jeden anderen Werkswert."""
    umfang = {"levels": ebenen, "enable_advanced": True, "writable_advanced": bedienung}
    mit = _deskriptor(await _erkennen((WERK,), **umfang), WERK)
    assert (mit["type"] in ("number", "select")) is bedienbar
    if "oem" in ebenen:
        ohne = _deskriptor(await _erkennen((), **umfang), WERK)
        assert mit["type"] == ohne["type"], "vor und nach dem Einlesen gleich"


async def test_ohne_aufnahme_bleibt_die_werksebene_weg():
    client = await _erkennen(())
    assert _deskriptor(client, WERK) is None and _deskriptor(client, HYSTERESE) is None


async def test_aus_dem_zwischenspeicher_fehlt_sie_bis_zur_naechsten_erkennung():
    """Ein Stand ohne die neue Kennung verlangt einen Abgleich; einmal gesucht, verlangt er keinen mehr."""
    vorher = await _erkennen(())
    stand = vorher.export_discovery()
    vorher.aufgenommen = frozenset({vorher._kennung(WERK)})
    vorher.restore_discovery(stand)
    assert vorher.aufgenommene_fehlen()

    gesucht = await _erkennen((WERK,))
    nachher = gesucht.export_discovery()
    assert nachher["aufgenommen_geprueft"] == [gesucht._kennung(WERK)]
    gesucht.devices = [d for d in gesucht.devices if d.get("oid") != WERK]
    assert not gesucht.aufgenommene_fehlen(), "gesucht und nicht gefunden: kein neuer Abgleich"


async def test_aus_dem_zwischenspeicher_fragt_sie_nur_die_aufgenommene_adresse():
    """C9: Statt der vollen Erkennung eine Anfrage für die Adresse; der Deskriptor gleicht dem der Erkennung."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    stand = (await _erkennen(())).export_discovery()
    client = WindhagerHttpClient(HOST, "x", **UMFAENGE["betreiber"])
    spiel = Nachspiel(ANLAGE)
    spiel.einsetzen(client)
    client.restore_discovery(stand)
    client.aufgenommen = frozenset({client._kennung(WERK)})

    assert await client.aufgenommene_nachlegen()
    assert {pfad for pfad, _status in spiel.anfragen} == {f"/api/1.0/lookup{WERK}"}
    assert _deskriptor(client, WERK) == _deskriptor(await _erkennen((WERK,)), WERK)
    assert WERK in client.poll_oids and not client.aufgenommene_fehlen()


async def test_aufgenommenes_ist_auch_aus_dem_zwischenspeicher_an():
    """Der Stand je Umfang kann älter sein als die Aufnahme; sonst ruhte der Wert nach dem Rückweg."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    umfang = {"levels": ("info", "operate", "service"), "enable_advanced": False}
    client = WindhagerHttpClient(HOST, "x", **umfang)
    Nachspiel(ANLAGE).einsetzen(client)
    await client.async_init_basic()
    await client.async_init()
    assert _deskriptor(client, HYSTERESE)["enabled_default"] is False
    stand = client.export_discovery()

    client.aufgenommen = frozenset({client._kennung(HYSTERESE)})
    client.restore_discovery(stand)
    assert _deskriptor(client, HYSTERESE)["enabled_default"] is True


async def test_aufgenommener_fuehler_ohne_messwert_ist_an():
    """Wer einen Wert einzeln aufnimmt, will ihn sehen, auch wenn gerade kein Fühler antwortet."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(HOST, "x")
    kennung = client._kennung(WERK)
    for aufgenommen, an in ((frozenset(), False), (frozenset({kennung}), True)):
        client.aufgenommen = aufgenommen
        d = {
            "id": kennung,
            "oid": WERK,
            "name": "Fühler",
            "type": "sensor",
            "enabled_default": True,
        }
        assert client._metadaten_anwenden(d, {"value": "-.-"})
        assert d["enabled_default"] is an


async def test_ohne_antwort_bleibt_die_adresse_offen():
    from custom_components.heatnexus.client import WindhagerHttpClient

    stand = (await _erkennen(())).export_discovery()
    client = WindhagerHttpClient(HOST, "x", **UMFAENGE["betreiber"])
    spiel = Nachspiel(ANLAGE)
    spiel.einsetzen(client)
    spiel.einzel[WERK] = (None, 0)
    client.restore_discovery(stand)
    client.aufgenommen = frozenset({client._kennung(WERK)})

    assert await client.aufgenommene_nachlegen(), "keine volle Erkennung"
    assert _deskriptor(client, WERK) is None and WERK not in client.oids
    assert client.aufgenommene_fehlen(), "der nächste Start fragt erneut"


async def test_an_unbekannter_funktion_bleibt_die_volle_erkennung():
    client = await _erkennen(())
    fremd = client._kennung("/1/60/9/40/92/0")
    client.aufgenommen = frozenset({fremd})
    assert not await client.aufgenommene_nachlegen()
    assert client.aufgenommene_fehlen()


def test_optionen_behalten_die_liste():
    from custom_components.heatnexus import aufnehmen
    from custom_components.heatnexus.erkennungsstand import nur_geaendert

    neu: dict = {"levels": ["info"]}
    aufnehmen.behalten({"aufgenommen": ["a-0-1-2-0"]}, neu)
    assert neu["aufgenommen"] == ["a-0-1-2-0"]
    alt = {"anlage": {"levels": ["info"], "aufgenommen": []}}
    jetzt = {"anlage": {"levels": ["info"], "aufgenommen": ["a-0-1-2-0"]}}
    assert nur_geaendert(alt, jetzt, aufnehmen.NUR_LISTE), "nur die Liste: kein Neuladen"
