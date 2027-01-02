"""Wer Einträge der Meldungsliste löschen darf."""

from types import SimpleNamespace

import pytest

from .conftest import requires_ha
from .test_einstellungen_befehle import PLUS, _eintrag, _lesen, _speichern
from .test_stoerspeicher import _jetzt, _koordinator, _meldungsliste, _roh, _sensor, speicher

__all__ = ["speicher"]

FELD = "meldungen_loeschen_nutzer"
pytestmark = [requires_ha(), pytest.mark.usefixtures("enable_custom_integrations")]


async def _benutzer(hass, name, *, admin=False):
    """Ein Benutzer; den ersten machte Home Assistant zum Besitzer, deshalb gibt es vorher einen."""
    if not await hass.auth.async_get_users():
        await hass.auth.async_create_user("Besitzer", group_ids=["system-admin"])
    gruppe = "system-admin" if admin else "system-users"
    return await hass.auth.async_create_user(name, group_ids=[gruppe])


def _feld(gelesen: dict) -> dict | None:
    return next((f for f in gelesen["alle"] if f["kennung"] == FELD), None)


@pytest.mark.parametrize("bauen", [_sensor, _meldungsliste])
async def test_nur_gewaehlte_benutzer_loeschen(hass, speicher, bauen):
    """Administratoren und Automationen löschen immer, ein nicht gewählter Benutzer nie."""
    from homeassistant.core import Context

    from custom_components.heatnexus.exceptions import WindhagerValueError

    anna, ben = await _benutzer(hass, "Anna"), await _benutzer(hass, "Ben")
    chef = await _benutzer(hass, "Chef", admin=True)

    async def loeschen(kontext, **optionen) -> list:
        koordinator = _koordinator(speicher, _jetzt(), _roh(id=153, active=False))
        koordinator.config_entry = SimpleNamespace(options=optionen, entry_id="e1")
        sensor = bauen(koordinator)
        sensor.hass = hass
        sensor._context = kontext
        await sensor.leeren()
        return koordinator.client.aktionen

    for kontext in (None, Context(), *(Context(user_id=n.id) for n in (anna, ben, chef))):
        assert await loeschen(kontext) == [("loeschen", 153)]
    for kontext in (None, Context(), Context(user_id=anna.id), Context(user_id=chef.id)):
        assert await loeschen(kontext, **{FELD: [anna.id]}) == [("loeschen", 153)]
    with pytest.raises(WindhagerValueError) as fehler:
        await loeschen(Context(user_id=ben.id), **{FELD: [anna.id]})
    assert fehler.value.translation_key == "loeschen_nicht_erlaubt"


async def test_auch_ein_einzelner_eintrag_ist_gesperrt(hass, speicher):
    from homeassistant.core import Context

    from custom_components.heatnexus.exceptions import WindhagerValueError

    ben = await _benutzer(hass, "Ben")
    koordinator = _koordinator(speicher, _roh(id=153, active=False))
    koordinator.config_entry = SimpleNamespace(options={FELD: []}, entry_id="e1")
    sensor = _sensor(koordinator)
    sensor.hass, sensor._context = hass, Context(user_id=ben.id)
    with pytest.raises(WindhagerValueError):
        await sensor.async_loeschen(153)
    assert koordinator.client.aktionen == []


async def test_die_auswahl_nennt_benutzer_ohne_administratorrechte(hass, hass_ws_client):
    """Ohne Einschränkung sind alle angehakt; „alle“ bleibt ungespeichert, damit es für neue gilt."""
    eintrag = await _eintrag(hass, PLUS)
    assert _feld(await _lesen(hass, hass_ws_client)) is None

    anna, ben = await _benutzer(hass, "Anna"), await _benutzer(hass, "Ben")
    feld = _feld(await _lesen(hass, hass_ws_client))
    assert {a["name"] for a in feld["auswahl"]} == {"Anna", "Ben"}
    assert set(feld["wert"]) == {anna.id, ben.id}

    # Das erste Speichern schreibt auch Vorgaben aus; geprüft wird die Folge dieses Felds.
    await _speichern(hass, hass_ws_client, eintrag, alle={"hilfe": False})
    assert FELD not in eintrag.options
    antwort = await _speichern(hass, hass_ws_client, eintrag, alle={FELD: [anna.id]})
    assert antwort["result"]["folge"] == "sofort"
    assert eintrag.options[FELD] == [anna.id]

    await _speichern(hass, hass_ws_client, eintrag, alle={FELD: []})
    assert eintrag.options[FELD] == []

    await _speichern(hass, hass_ws_client, eintrag, alle={FELD: [ben.id, anna.id]})
    assert FELD not in eintrag.options


async def test_ohne_waehlbare_benutzer_bleibt_die_einschraenkung(hass):
    """Ein Speichern ohne das Feld darf das Löschen nicht für alle freigeben."""
    from custom_components.heatnexus.loeschrecht import uebernehmen

    options = {FELD: []}
    uebernehmen(options, {}, {})
    uebernehmen(options, {}, {"a": "Anna"})
    assert options == {FELD: []}


async def test_das_panel_kennt_die_sperre_des_benutzers(hass, monkeypatch):
    from custom_components.heatnexus import panel

    eintrag = await _eintrag(hass, PLUS)
    ben = await _benutzer(hass, "Ben")
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, FELD: []})
    anlage = {"id": "a", "eintrag": eintrag.entry_id}
    monkeypatch.setattr(panel, "anlagen_lesen", lambda *_: [anlage])
    monkeypatch.setattr(panel, "anlage_daten", lambda *_, **__: {"wartung": {}})
    assert panel.panel_daten(hass, ben)["anlagen"][0]["loeschen_gesperrt"] is True
    assert "loeschen_gesperrt" not in panel.panel_daten(hass)["anlagen"][0]
