"""Lokaler Stromtarif in Home Assistant: Takt je Anlage, gespeicherte Tageslisten, Reparaturmeldung."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import hinweise
from .client.transport import schreibherkunft
from .const import CONF_LABEL, CONF_STROMTARIF, CONF_STROMTARIF_QUELLE, DOMAIN
from .erkennungsstand import Umzug, laufzeitdaten, systems
from .preisabruf import tagespreise
from .speicher import UNLESBAR, ablegen
from .stromtarif_lauf import TAKT, Lieferung, Quelle, kategorien_lesen

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
HINWEIS = "stromtarif_pruefung"
# Herkunft der Schreibvorgänge im Befund; sie zählen dort nicht als Umstellung.
HERKUNFT = "stromtarif"
_LAEUFE = "stromtarif"
_STOPP = "stromtarif_stopp"
_KATEGORIEN = "kategorien"
# Alle Anlagen zusammen; die Stopp-Phase von Home Assistant wartet höchstens 100 s.
STOPP_GRENZE_S = 60.0
# So oft wird ein offenes Neutralstellen bei ausgeschalteter Lieferung erneut versucht.
NACHHOLEN_TAKT = timedelta(minutes=10)


def signal(entry_id: str, host: str) -> str:
    """Der Takt meldet sich nach jedem Durchlauf; der Sensor „Preisquelle“ wartet so nicht auf den Abruf."""
    return f"{DOMAIN}_preisquelle_{entry_id}_{host}"


@dataclass
class Lauf:
    """Takt, Lieferung und Ablage einer Anlage."""

    lieferung: Lieferung
    quelle: str
    ablage: Store
    # Was zuletzt in die Ablage ging; gespeichert wird nur, was sich geändert hat.
    gesichert: dict[str, Any] = field(default_factory=dict)
    begonnen: float = field(default_factory=time.monotonic)
    abmelden: CALLBACK_TYPE | None = None


def _inhalt(lieferung: Lieferung) -> dict[str, Any]:
    """Was von einer Anlage gespeichert wird: Tageslisten und die zuletzt geschriebene Kategorie."""
    return {"tage": dict(lieferung.tage), _KATEGORIEN: list(lieferung.kategorien)}


async def _sichern(lauf: Lauf) -> None:
    inhalt = _inhalt(lauf.lieferung)
    if inhalt != lauf.gesichert:
        await ablegen(lauf.ablage, inhalt)
        lauf.gesichert = inhalt


def einstellung(entry: ConfigEntry, host: str) -> str | None:
    """Die gewählte Preis-Entität, wenn die Funktion für diese Anlage eingeschaltet ist."""
    je_anlage = (entry.options or {}).get(host) or {}
    if not je_anlage.get(CONF_STROMTARIF):
        return None
    return str(je_anlage.get(CONF_STROMTARIF_QUELLE) or "").strip() or None


def hinweis_kennung(entry: ConfigEntry, host: str) -> str:
    """Kennung der Reparaturmeldung einer Anlage."""
    return hinweise.hinweis_kennung(HINWEIS, host, entry.entry_id)


def tagesablage(hass: HomeAssistant, entry: ConfigEntry, host: str) -> Store:
    """Der Speicher mit den Tageslisten einer Anlage."""
    return Store(hass, STORE_VERSION, f"{DOMAIN}.stromtarif_{entry.entry_id}_{host}")


async def eintrag_starten(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Je Anlage mit eingeschalteter Funktion und Wärmepumpe einen Takt starten."""
    daten = laufzeitdaten(entry)
    if not daten:
        return
    laeufe: dict[str, Lauf] = daten.setdefault(_LAEUFE, {})
    _verwaiste_meldungen_loeschen(hass, entry)
    for system in systems(entry):
        host = system[CONF_HOST]
        coordinator = (daten.get("coordinators") or {}).get(host)
        if host in laeufe or coordinator is None:
            continue
        quelle = einstellung(entry, host)
        client = coordinator.client
        ablage = tagesablage(hass, entry, host)
        try:
            gespeichert = await ablage.async_load() or {}
        except UNLESBAR as fehler:
            # Die Datei nennt die Preiskategorie, die an der Steuerung noch zurückzustellen ist.
            _LOGGER.error("%s: Stromtarif ruht, Datei nicht lesbar: %s", host, fehler)
            continue
        # Während des Ladens kann das Entladen begonnen haben: `eintrag_stoppen` nimmt die Läufe heraus.
        if daten.get(_LAEUFE) is not laeufe:
            return
        # Oder eine weitere Änderung der Optionen ist eingetroffen.
        if host in laeufe or einstellung(entry, host) != quelle:
            continue
        lieferung = Lieferung(
            client,
            dt_util.get_default_time_zone(),
            gespeichert.get("tage"),
            kategorien_lesen(gespeichert.get(_KATEGORIEN)),
            nur_neutral=quelle is None,
        )
        if quelle is not None:
            client.stromtarif = lieferung
        elif not lieferung.ausstehend:
            continue
        lauf = Lauf(lieferung, quelle or "", ablage, _inhalt(lieferung))
        laeufe[host] = lauf

        async def takt(
            jetzt: datetime | None = None, _lauf=lauf, _host=host, _coordinator=coordinator
        ) -> None:
            # Solange die Steuerung nach dem Start schweigt, zählt kein Versuch zum Neutralstellen.
            if _lauf.lieferung.nur_neutral and not _coordinator.erste_antwort.is_set():
                if jetzt is not None:
                    return
                await _coordinator.erste_antwort.wait()
            await _takt(hass, entry, _host, _lauf)

        lauf.abmelden = async_track_time_interval(hass, takt, TAKT if quelle else NACHHOLEN_TAKT)
        entry.async_create_background_task(hass, takt(), f"{DOMAIN} Stromtarif {host}")
    if laeufe and _STOPP not in daten:
        _stopp_anmelden(hass, entry, daten)


def _verwaiste_meldungen_loeschen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Meldungen von Anlagen ohne eingeschalteten Tarif, auch von entfernten Anlagen löschen."""
    aktiv = {
        hinweis_kennung(entry, s[CONF_HOST])
        for s in systems(entry)
        if einstellung(entry, s[CONF_HOST])
    }
    praefix = f"{HINWEIS}_{entry.entry_id}_"
    for bereich, kennung in list(ir.async_get(hass).issues):
        if bereich == DOMAIN and kennung.startswith(praefix) and kennung not in aktiv:
            ir.async_delete_issue(hass, DOMAIN, kennung)


def _stopp_anmelden(hass: HomeAssistant, entry: ConfigEntry, daten: dict) -> None:
    """Beim Stopp oder Neustart entlädt Home Assistant nicht; die Takte enden dann hier."""

    async def beim_stopp(_event: Event) -> None:
        daten.pop(_STOPP, None)
        await eintrag_stoppen(hass, entry)

    daten[_STOPP] = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, beim_stopp)


async def _takt(hass: HomeAssistant, entry: ConfigEntry, host: str, lauf: Lauf) -> None:
    zustand = hass.states.get(lauf.quelle)
    quelle = (
        Quelle(
            zustand.state,
            zustand.attributes.get("unit_of_measurement"),
            tagespreise(hass, lauf.quelle),
        )
        if zustand
        else None
    )
    lieferung = lauf.lieferung
    try:
        with schreibherkunft(HERKUNFT):
            await lieferung.takt(quelle, dt_util.utcnow(), time.monotonic() - lauf.begonnen)
    except Exception:
        _LOGGER.exception("Stromtarif-Takt für %s gescheitert", host)
    if lieferung.beendet:
        # Nach dem Beenden zählt weder Lieferung noch Reparatur; der Eintrag ist schon abgeräumt.
        return
    if lieferung.nur_neutral:
        if lieferung.aufgegeben or not lieferung.ausstehend:
            await _nachholen_beenden(entry, host, lauf)
        return
    async_dispatcher_send(hass, signal(entry.entry_id, host))
    lieferung.client.stromtarif_geliefert = lieferung.geliefert_um
    await _sichern(lauf)
    if lieferung.reparatur_offen:
        lieferung.reparatur_offen = False
        _hinweis_setzen(hass, entry, host, lieferung.gestoppt or "")
    elif lieferung.geprueft:
        ir.async_delete_issue(hass, DOMAIN, hinweis_kennung(entry, host))


async def _nachholen_beenden(entry: ConfigEntry, host: str, lauf: Lauf) -> None:
    """Das offene Neutralstellen ist erledigt oder aufgegeben: Takt anhalten, Stand speichern."""
    laeufe = (laufzeitdaten(entry) or {}).get(_LAEUFE) or {}
    if laeufe.get(host) is lauf:
        laeufe.pop(host)
    if lauf.abmelden:
        lauf.abmelden()
    await _sichern(lauf)


def _hinweis_setzen(hass: HomeAssistant, entry: ConfigEntry, host: str, grund: str) -> None:
    system = next((s for s in systems(entry) if s.get(CONF_HOST) == host), {})
    ir.async_create_issue(
        hass,
        DOMAIN,
        hinweis_kennung(entry, host),
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=HINWEIS,
        translation_placeholders={
            "anlage": str(system.get(CONF_LABEL) or host),
            "adresse": grund.split(":", 1)[0],
        },
        **hinweise.eintragsbezug(hass, entry.entry_id),
    )


async def eintrag_stoppen(
    hass: HomeAssistant, entry: ConfigEntry, nur: set[str] | None = None
) -> None:
    """Die Takte anhalten (alle oder die der genannten Anlagen) und je einmal neutral stellen."""
    daten = laufzeitdaten(entry) or {}
    if nur is None and (abmelden := daten.pop(_STOPP, None)):
        abmelden()
    laeufe: dict[str, Lauf] = (
        daten.pop(_LAEUFE, None) if nur is None else daten.get(_LAEUFE)
    ) or {}
    gestoppt = {h: laeufe.pop(h) for h in list(laeufe) if nur is None or h in nur}
    for lauf in gestoppt.values():
        if lauf.abmelden:
            lauf.abmelden()
    try:
        async with asyncio.timeout(STOPP_GRENZE_S):
            await asyncio.gather(*(_beenden(h, lauf) for h, lauf in gestoppt.items()))
    except TimeoutError:
        _LOGGER.warning("Stromtarif: Preiskategorie nicht in %s s neutral gestellt", STOPP_GRENZE_S)
    for host, lauf in gestoppt.items():
        await _sichern(lauf)
        lauf.lieferung.client.stromtarif_geliefert = None
        async_dispatcher_send(hass, signal(entry.entry_id, host))


async def _beenden(host: str, lauf: Lauf) -> None:
    try:
        with schreibherkunft(HERKUNFT):
            await lauf.lieferung.beenden()
    except Exception as fehler:
        _LOGGER.debug("Stromtarif für %s ließ sich nicht beenden: %s", host, fehler)


def neu_pruefen(hass: HomeAssistant, entry: ConfigEntry, host: str) -> None:
    """Nach erneutem Speichern der Optionen: Stopp aufheben, Selbstprüfung von vorn."""
    laeufe = (laufzeitdaten(entry) or {}).get(_LAEUFE) or {}
    if (lauf := laeufe.get(host)) is not None:
        lauf.lieferung.gestoppt = None
        lauf.lieferung.geprueft = False
        lauf.lieferung.fehlversuche = 0
        lauf.lieferung.neutral_fehler = 0
    ir.async_delete_issue(hass, DOMAIN, hinweis_kennung(entry, host))


def nur_stromtarif_geaendert(alt: dict[str, Any], neu: dict[str, Any]) -> set[str]:
    """Die Anlagen, an denen sich nur die Felder des Stromtarifs geändert haben; leer bei mehr."""
    if alt == neu or set(alt) != set(neu):
        return set()

    def ohne(optionen: dict[str, Any]) -> dict[str, Any]:
        return {
            k: (
                {f: w for f, w in v.items() if f not in (CONF_STROMTARIF, CONF_STROMTARIF_QUELLE)}
                if isinstance(v, dict)
                else v
            )
            for k, v in optionen.items()
        }

    if ohne(alt) != ohne(neu):
        return set()
    return {k for k in neu if alt.get(k) != neu.get(k)}


def umzug(hass: HomeAssistant, entry: ConfigEntry, alt: str, neu: str) -> Umzug:
    """Der Umzug der Tageslisten auf die neue Adresse, mit laufendem Takt oder ohne."""
    ziel = tagesablage(hass, entry, neu)
    lauf = ((laufzeitdaten(entry) or {}).get(_LAEUFE) or {}).get(alt)
    if lauf is None:
        return Umzug(tagesablage(hass, entry, alt), ziel)
    return Umzug(
        lauf.ablage, ziel, lambda: _inhalt(lauf.lieferung), partial(setattr, lauf, "ablage")
    )


async def entfernen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Gespeicherte Tageslisten des Eintrags löschen."""
    for system in systems(entry):
        await tagesablage(hass, entry, system[CONF_HOST]).async_remove()
