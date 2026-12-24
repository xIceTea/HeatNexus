"""Die Punkte der Karte „HeatNexus vervollständigen“: was zur Anlage passt und was davon eingerichtet ist.

Ein Punkt fragt nach etwas, das HeatNexus nicht selbst erkennt. Eine Vorgabe, die von sich aus passt, ist keiner.
"""

from __future__ import annotations

from collections.abc import Container, Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from . import strompreis, strompreis_stand, waermequelle
from .automatik.verwaltung import verwaltung_holen
from .befund.brennstofflauf import ziele_von as brennstoffziele
from .befund.laufzeit import befund_holen
from .const import CONF_AUSSENTEMPERATUR
from .erkennungsstand import laufzeitdaten, systems
from .kanonisch import schluessel
from .optionsformular import mit_gemeinsamen
from .registrierung import geraet_suchen

QUELLEN = "quellen"
STROMPREIS = "strompreis"
AUTOMATIK = "automatik"
BRENNSTOFF = "brennstoff"
AUSSENTEMPERATUR = "aussentemperatur"
PUNKTE = (QUELLEN, STROMPREIS, AUTOMATIK, BRENNSTOFF, AUSSENTEMPERATUR)


def merkname(entry_id: str, punkt: str) -> str:
    """Unter diesem Namen steht ein ignorierter Punkt beim Benutzer."""
    return f"{entry_id}|{punkt}"


def _misst_aussen(coordinator: Any) -> bool:
    """Ob die Steuerung selbst eine Außentemperatur meldet."""
    return any(
        schluessel(b.get("id") or "", "sensor") == "outdoor_temperature"
        for b in (coordinator.data or {}).get("devices") or []
    )


def _brennstoff(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any] | None:
    """Ob ein Vorrat eingetragen ist; `anlage` nennt die erste Anlage mit Lager. Ohne Lager `None`."""
    lager = [
        (sammler.anlage_id, sammler.archiv.lager(ziel.device_id))
        for sammler in befund_holen(hass).sammler.values()
        if sammler.entry.entry_id == entry.entry_id
        for ziel in brennstoffziele(sammler.coordinator)
    ]
    if not lager:
        return None
    eingetragen = any(stand.get("bestand") is not None for _, stand in lager)
    return {"punkt": BRENNSTOFF, "eingerichtet": eingetragen, "anlage": lager[0][0]}


def _anlage_des_ersten(hass: HomeAssistant, entry: ConfigEntry, kreise: list) -> str | None:
    """Die Anlage im Panel, zu der der erste Heizkreis des Eintrags gehört."""
    geraet = geraet_suchen(dr.async_get(hass), kreise[0][1]["device_id"], entry.entry_id)
    return geraet.via_device_id if geraet else None


async def vorschlaege(
    hass: HomeAssistant, entry: ConfigEntry, felder: Container[str], ignoriert: frozenset[str]
) -> list[dict[str, Any]]:
    """Je passendem Punkt, ob er eingerichtet ist; was der Benutzer ignoriert, fehlt.

    `felder` sind die Kennungen der Seite: Ohne Feld führte „Einrichten“ ins Leere.
    """
    optionen: Mapping[str, Any] = entry.options or {}
    coordinators = list(((laufzeitdaten(entry) or {}).get("coordinators") or {}).values())
    verwaltung = verwaltung_holen(hass)
    await verwaltung.laden()

    # Holzofen, Solaranlage oder Heizstab meldet keine Steuerung; davon weiß nur der Nutzer.
    stand: dict[str, bool] = {
        QUELLEN: any(waermequelle.der_anlage(entry, s[CONF_HOST]) for s in systems(entry))
    }
    if strompreis.CONF_ART in felder and any(map(strompreis_stand.anlage_von, coordinators)):
        stand[STROMPREIS] = strompreis.eingetragen(optionen)
    punkte: list[dict[str, Any]] = [
        {"punkt": punkt, "eingerichtet": fertig} for punkt, fertig in stand.items()
    ]
    # Eine Automatik braucht Räume; welche zu einem Heizkreis gehören, erkennt HeatNexus nicht.
    if kreise := verwaltung.heizkreise(entry):
        fertig = bool(verwaltung.eingerichtet(entry.entry_id))
        anlage = _anlage_des_ersten(hass, entry, kreise)
        punkte.append({"punkt": AUTOMATIK, "eingerichtet": fertig, "anlage": anlage})
    if vorrat := _brennstoff(hass, entry):
        punkte.append(vorrat)
    if not any(_misst_aussen(c) for c in coordinators):
        gewaehlt = bool(mit_gemeinsamen(hass, optionen).get(CONF_AUSSENTEMPERATUR))
        punkte.append({"punkt": AUSSENTEMPERATUR, "eingerichtet": gewaehlt})
    return [p for p in punkte if merkname(entry.entry_id, p["punkt"]) not in ignoriert]
