"""Eine unlesbare Nebendatei darf die Einrichtung nicht aufhalten."""

from __future__ import annotations

from pathlib import Path

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.mark.parametrize("fehlerart", ["fassung", "lesen", "umstieg"])
async def test_unlesbare_datei_zaehlt_als_leer_und_bleibt_als_kopie(
    hass, monkeypatch, tmp_path, fehlerart
):
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.storage import Store

    from custom_components.heatnexus.speicher import laden_oder_leer

    fehler = {
        "fassung": HomeAssistantError("neuer"),
        "lesen": OSError("Platte"),
        "umstieg": NotImplementedError(),
    }[fehlerart]
    datei = tmp_path / "heatnexus.probe"
    await hass.async_add_executor_job(datei.write_text, "inhalt")
    # Neuere Fassungen lesen den Pfad schon beim Anlegen.
    monkeypatch.setattr(Store, "path", str(datei))
    ablage: Store = Store(hass, 1, "heatnexus.probe")

    async def laden():
        raise fehler

    monkeypatch.setattr(ablage, "async_load", laden)

    assert await laden_oder_leer(hass, ablage) is None
    kopien = await hass.async_add_executor_job(
        lambda: [k.read_text() for k in Path(tmp_path).glob("*.kaputt-*")]
    )
    assert kopien == ["inhalt"]


async def test_hybridpreis_beginnt_mit_unlesbarer_datei_nicht_leer(hass, monkeypatch, caplog):
    """In der Datei steht der Preis, der an der Steuerung zurückgestellt werden muss."""
    from homeassistant.exceptions import HomeAssistantError
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import hybridpreis

    async def laden(_ablage):
        raise HomeAssistantError("neuer")

    monkeypatch.setattr(hybridpreis.Ablage, "alle", laden)
    eintrag = MockConfigEntry(domain="heatnexus")
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {}}
    await hybridpreis.eintrag_starten(hass, eintrag)
    assert "Hybridpreis ruht" in caplog.text
    await hybridpreis.entfernen(hass, eintrag)


async def test_dieselbe_unlesbare_datei_wird_einmal_kopiert(hass, tmp_path, monkeypatch):
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus import speicher

    datei = tmp_path / "heatnexus.probe"

    def sichern() -> int:
        datei.write_text("inhalt")
        beginn = dt_util.now()
        for minute in range(3):
            monkeypatch.setattr(
                speicher.dt_util, "now", lambda m=minute: beginn + timedelta(minutes=m)
            )
            speicher.datei_sichern(str(datei))
        return len(list(tmp_path.glob("*.kaputt-*")))

    assert await hass.async_add_executor_job(sichern) == 1


async def test_hybridpreis_bleibt_beim_loeschen_als_kopie(hass, monkeypatch, tmp_path):
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.storage import Store
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import hybridpreis

    datei = tmp_path / "heatnexus.hybridpreis"
    await hass.async_add_executor_job(datei.write_text, "alter Tarif")

    async def laden(_ablage):
        raise HomeAssistantError("neuer")

    monkeypatch.setattr(hybridpreis.Ablage, "alle", laden)
    monkeypatch.setattr(Store, "path", str(datei))
    eintrag = MockConfigEntry(domain="heatnexus")
    eintrag.add_to_hass(hass)
    await hybridpreis.entfernen(hass, eintrag)
    kopien = await hass.async_add_executor_job(
        lambda: [k.read_text() for k in Path(tmp_path).glob("*.kaputt-*")]
    )
    assert kopien == ["alter Tarif"]


async def test_stromtarif_ruht_mit_unlesbarer_datei(hass, monkeypatch, caplog):
    """In der Datei steht die Preiskategorie, die an der Steuerung noch zurückzustellen ist."""
    from types import SimpleNamespace

    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.storage import Store
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus import stromtarif_takt

    async def laden(_ablage):
        raise HomeAssistantError("neuer")

    host = "192.0.2.10"
    eintrag = MockConfigEntry(domain="heatnexus", data={"systems": [{"host": host}]})
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {host: SimpleNamespace(client=None)}}
    monkeypatch.setattr(Store, "async_load", laden)
    await stromtarif_takt.eintrag_starten(hass, eintrag)
    assert "Stromtarif ruht" in caplog.text
    assert eintrag.runtime_data[stromtarif_takt._LAEUFE] == {}


async def test_unlesbarer_erkennungsstand_haelt_das_aufnehmen_nicht_auf(caplog):
    from homeassistant.exceptions import HomeAssistantError

    from custom_components.heatnexus.aufnehmen import nachlegen

    class Client:
        def aufgenommene_fehlen(self):
            return True

        async def aufgenommene_nachlegen(self):
            return True

        def export_discovery(self):
            return {"stand": "neu"}

    class Ablage:
        gespeichert = False

        async def async_load(self):
            raise HomeAssistantError("neuere Fassung")

        async def async_save(self, _inhalt):
            self.gespeichert = True

    ablage, mem_cache = Ablage(), {}

    assert await nachlegen(Client(), ablage, "steuerung", mem_cache)
    assert mem_cache == {"steuerung": {"stand": "neu"}}
    assert not ablage.gespeichert, "die unlesbare Datei bleibt, wie sie ist"
    assert "Erkennungsstand nicht ergänzt" in caplog.text


async def test_ein_schreibfehler_haelt_den_aufrufer_nicht_auf(hass, monkeypatch, caplog):
    """Neuere Fassungen von Home Assistant werfen ihn aus `async_save`, ältere protokollieren ihn selbst."""
    from homeassistant.helpers.storage import Store
    from homeassistant.util.file import WriteError

    from custom_components.heatnexus.speicher import ablegen

    async def scheitern(_ablage, _daten):
        raise WriteError("Platte voll")

    assert await ablegen(Store(hass, 1, "heatnexus.probe"), {}) is True
    monkeypatch.setattr(Store, "async_save", scheitern)
    assert await ablegen(Store(hass, 1, "heatnexus.probe"), {}) is False
    assert "heatnexus.probe nicht gespeichert: Platte voll" in caplog.text


async def test_sicher_ablegen_glaubt_nur_der_datei(hass, monkeypatch):
    """Bis HA 2026.12 kehrt `async_save` auch bei voller Platte normal zurück."""
    from homeassistant.helpers.storage import Store

    from custom_components.heatnexus.speicher import sicher_ablegen

    async def nur_protokolliert(_ablage, _daten):
        return None

    ablage = Store(hass, 1, "heatnexus.probe")
    assert await sicher_ablegen(ablage, {"a": 1}) is True
    monkeypatch.setattr(Store, "async_save", nur_protokolliert)
    assert await sicher_ablegen(ablage, {"a": 2}) is False


def test_gespeichert_wird_nur_ueber_ablegen():
    """Ein direkter Aufruf bräche bei voller Platte Einrichtung oder Entladen ab."""
    ordner = Path(__file__).parent.parent / "custom_components" / "heatnexus"
    direkt = [d.name for d in ordner.rglob("*.py") if ".async_save(" in d.read_text("utf-8")]
    assert direkt == ["speicher.py"]
