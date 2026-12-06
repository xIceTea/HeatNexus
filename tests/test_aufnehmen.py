"""Aufgenommene Kennungen in der Erkennung: Deskriptor nach Schema, auch außerhalb der gewählten Ebenen."""

from __future__ import annotations

from .anlagenkatalog import HOST, UMFAENGE, Nachspiel
from .conftest import requires_ha
from .test_ebene_auf_zeit import ANLAGE, HYSTERESE, WERK

pytestmark = requires_ha()


async def _erkennen(aufgenommen: tuple[str, ...]):
    """Wie `anlagenkatalog.erkennen` mit Betreiberumfang; die Kennungen stehen vor dem Einlesen fest."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(HOST, "x", **UMFAENGE["betreiber"])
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


def test_optionen_behalten_die_liste():
    from custom_components.heatnexus import aufnehmen
    from custom_components.heatnexus.erkennungsstand import nur_geaendert

    neu: dict = {"levels": ["info"]}
    aufnehmen.behalten({"aufgenommen": ["a-0-1-2-0"]}, neu)
    assert neu["aufgenommen"] == ["a-0-1-2-0"]
    alt = {"anlage": {"levels": ["info"], "aufgenommen": []}}
    jetzt = {"anlage": {"levels": ["info"], "aufgenommen": ["a-0-1-2-0"]}}
    assert nur_geaendert(alt, jetzt, aufnehmen.NUR_LISTE), "nur die Liste: kein Neuladen"
