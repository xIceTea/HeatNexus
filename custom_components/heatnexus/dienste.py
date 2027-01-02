"""Die Dienste der Integration: `rediscover`, `dashboard_ausgeben` und die Anmeldung der Entitätsdienste."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from functools import partial
from typing import Any

from homeassistant.config_entries import OperationNotAllowed
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_platform, service
from homeassistant.helpers.service import async_register_admin_service

from .const import DOMAIN
from .dashboard import dashboard_als_yaml
from .erkennungsstand import laufzeitdaten, stand_vergessen, systems
from .exceptions import mit_text
from .steuerungen import geraete_am_bus_auffrischen

# Ab 2025.10 gehören Entitätsdienste in `async_setup`; ältere Fassungen kennen nur die Plattform.
# Erkannt an der Schnittstelle, nicht an der Fassungsnummer.
PLATTFORMDIENST = getattr(service, "async_register_platform_entity_service", None)

# Meldet einen Entitätsdienst an, aufgerufen wie an der Plattform: Name, Schema, Methode, Merkmale.
Anmelden = Callable[..., None]


def entitaetsdienste_anmelden(
    hass: HomeAssistant, je_domaene: Mapping[str, Callable[[Anmelden], None]]
) -> None:
    """Die Entitätsdienste in `async_setup` anmelden; jeder erreicht die Entitäten seiner Domäne.

    Ohne die neue Schnittstelle meldet sie jede Plattform beim Einrichten an.
    """
    if PLATTFORMDIENST is None:
        return
    for domaene, anmeldung in je_domaene.items():
        anmeldung(partial(_plattformdienst, PLATTFORMDIENST, hass, domaene))


def _plattformdienst(
    dienst: Callable[..., None],
    hass: HomeAssistant,
    domaene: str,
    name: str,
    schema: Any,
    methode: str,
    required_features: list[int] | None = None,
) -> None:
    """Einen Entitätsdienst über `async_register_platform_entity_service` anmelden."""
    dienst(
        hass,
        DOMAIN,
        name,
        entity_domain=domaene,
        func=methode,
        required_features=required_features,
        schema=schema,
    )


def an_der_plattform_anmelden(anmeldung: Callable[[Anmelden], None]) -> None:
    """Ohne die neue Schnittstelle meldet die Plattform beim Einrichten ihre Entitätsdienste an."""
    if PLATTFORMDIENST is None:
        anmeldung(entity_platform.async_get_current_platform().async_register_entity_service)


def async_register_dashboard_export(hass: HomeAssistant) -> None:
    """Dienst heatnexus.dashboard_ausgeben: das Dashboard als YAML zum Kopieren."""
    if hass.services.has_service(DOMAIN, "dashboard_ausgeben"):
        return

    async def _handle_export(call: ServiceCall) -> dict[str, Any]:
        """Das erzeugte Dashboard als Text zurückgeben.

        Es entsteht bei jedem Öffnen neu und lässt sich deshalb nicht bearbeiten.
        Wer es anpassen will, legt mit diesem Text ein eigenes Dashboard an.
        """
        if not hass.config_entries.async_entries(DOMAIN):
            raise mit_text(ServiceValidationError, "keine_anlage")
        return {"yaml": dashboard_als_yaml(hass)}

    # Nur für Administratoren, wie der WebSocket-Befehl `dashboard_yaml` mit demselben Inhalt.
    async_register_admin_service(
        hass,
        DOMAIN,
        "dashboard_ausgeben",
        _handle_export,
        supports_response=SupportsResponse.ONLY,
    )


# So lange wartet `rediscover` auf den Vollabzug; danach meldet es den Stand bis dahin.
WARTEZEIT_VOLLABZUG = 300


def async_register_rediscover_service(hass: HomeAssistant) -> None:
    """Dienst heatnexus.rediscover: Erkennungsstand verwerfen und neu lesen."""
    if hass.services.has_service(DOMAIN, "rediscover"):
        return

    async def _handle_rediscover(call: ServiceCall) -> dict[str, Any]:
        """Erkennungsstand verwerfen, neu einlesen und sagen, was dabei herauskam.

        Gewartet wird auf den Vollabzug, höchstens `WARTEZEIT_VOLLABZUG`.
        `vollstaendig` sagt je Anlage, ob er in dieser Zeit fertig wurde.
        """
        eintraege = hass.config_entries.async_entries(DOMAIN)
        if not eintraege:
            raise mit_text(ServiceValidationError, "keine_anlage_zum_einlesen")
        hass.data.get(DOMAIN, {}).get("_discovery_cache", {}).clear()
        absagen: list[str] = []
        for eintrag in eintraege:
            try:
                # Vor dem Löschen: Ein Vollabzug, der währenddessen endet, schriebe den alten Stand zurück.
                await geraete_am_bus_auffrischen(hass, eintrag)
                for system in systems(eintrag):
                    await stand_vergessen(hass, eintrag, system)
                await hass.config_entries.async_reload(eintrag.entry_id)
            except OperationNotAllowed as absage:
                # Die übrigen Einträge lesen trotzdem neu ein.
                absagen.append(str(absage))
        if absagen:
            raise OperationNotAllowed("; ".join(absagen))
        aufgaben = [
            aufgabe
            for eintrag in eintraege
            for aufgabe in (laufzeitdaten(eintrag) or {}).get("hintergrund", [])
        ]
        if aufgaben:
            await asyncio.wait(aufgaben, timeout=WARTEZEIT_VOLLABZUG)
        return {"anlagen": [_bericht(h, c) for e in eintraege for h, c in _koordinatoren(e)]}

    # Nur für Administratoren: Ein Vollabzug ist die schwerste Last für die Steuerung.
    async_register_admin_service(
        hass,
        DOMAIN,
        "rediscover",
        _handle_rediscover,
        supports_response=SupportsResponse.OPTIONAL,
    )


def _koordinatoren(eintrag) -> list[tuple[str, Any]]:
    """Adresse und Koordinator jeder Anlage eines geladenen Eintrags."""
    daten = laufzeitdaten(eintrag) or {}
    return [
        (host, coordinator)
        for host, coordinator in (daten.get("coordinators") or {}).items()
        if getattr(coordinator, "client", None) is not None
    ]


def _bericht(host: str, coordinator: Any) -> dict[str, Any]:
    """Was das Einlesen einer Anlage ergab."""
    client = getattr(coordinator, "client", None)
    return {
        "anlage": getattr(coordinator, "label", None) or host,
        "entitaeten": len(getattr(client, "devices", []) or []),
        "zyklisch_abgefragt": len(getattr(client, "poll_oids", None) or []),
        "zeitprogramme": len(getattr(client, "time_programs", []) or []),
        "vollstaendig": bool(getattr(client, "_vollstaendig", False)),
    }
