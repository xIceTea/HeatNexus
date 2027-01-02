"""Steuerungen eines Eintrags unterscheiden, nachträglich hinzufügen und entfernen.

Eine Steuerung ist eine Adresse mit ihren Geräten; an ihr hängen die Automatiken
ihrer Heizkreise und ihre Wärmequellen.
"""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from . import hybridpreis, protokoll, stromtarif_takt, verbindung_lauf, waermequelle
from .automatik.verwaltung import verwaltung_holen
from .befund.laufzeit import befund_holen
from .befund.laufzeit import speicher as befund_speicher
from .client.lonbridge import LonBridgeClient
from .const import (
    CONF_ABRUF_BETRIEBSWERTE,
    CONF_ABRUF_EINSTELLWERTE,
    CONF_ABRUF_MESSWERTE,
    CONF_AUFGENOMMEN,
    CONF_HYBRIDPREIS,
    CONF_KESSELART,
    CONF_KESSELWERT,
    CONF_KNOTEN,
    CONF_LAGERSENSOREN,
    CONF_LON,
    CONF_MARKEN,
    CONF_MARKEN_STATUS,
    CONF_MODBUS,
    CONF_MODBUS_PORT,
    CONF_MODULPUMPE,
    CONF_PROFIL,
    CONF_STROMTARIF,
    CONF_STROMTARIF_QUELLE,
    CONF_SYSTEMS,
    CONF_WP_STROMZAEHLER,
    CONF_ZUSATZWERTE,
    DISCOVERY_STORE_VERSION,
    DOMAIN,
)
from .entity import steuerung_kennung
from .erkennungsstand import Umzug, beiseitelegen, stand_vergessen, store_key, systems
from .registrierung import geraet_suchen
from .repairs import adresshinweise_entfernen, kennungen_umstellen
from .sparbestand import CONF_FUNKTIONEN_AUS
from .speicher import laden_oder_leer

_LOGGER = logging.getLogger(__name__)

# Hängen an einer bestimmten Anlage und gehen nicht auf eine neue über. Profil, Bus und Modbus
# wählt jede Steuerung selbst; eine Abweichung gehört zu dem Gerät, an dem sie gewählt wurde.
EIGENE_OPTIONEN = (
    CONF_MARKEN,
    CONF_MARKEN_STATUS,
    CONF_ZUSATZWERTE,
    CONF_AUFGENOMMEN,
    CONF_PROFIL,
    CONF_ABRUF_MESSWERTE,
    CONF_ABRUF_BETRIEBSWERTE,
    CONF_ABRUF_EINSTELLWERTE,
    CONF_LAGERSENSOREN,
    CONF_LON,
    CONF_MODBUS,
    CONF_MODBUS_PORT,
    CONF_STROMTARIF,
    CONF_STROMTARIF_QUELLE,
    CONF_WP_STROMZAEHLER,
    CONF_HYBRIDPREIS,
    CONF_FUNKTIONEN_AUS,
    CONF_KESSELART,
    CONF_KESSELWERT,
    CONF_MODULPUMPE,
)
STEUERUNG_SPERRE = f"{DOMAIN}_steuerung_entfernen"
GESCHEITERT = (ConfigEntryState.SETUP_ERROR, ConfigEntryState.SETUP_RETRY)


@dataclass(frozen=True)
class Folgen:
    """Was beim Entfernen einer Steuerung mitgeht."""

    geraete: int = 0
    automatiken: list[str] = field(default_factory=list)
    quellen: list[str] = field(default_factory=list)


def kennung_des_eintrags(systeme: list[dict[str, Any]]) -> str:
    """Kennung des Eintrags aus den Seriennummern seiner Steuerungen; ohne sie zählt die Adresse."""
    return "-".join(sorted(s.get("kennung") or s["host"] for s in systeme))


def kennungsteile(entry: ConfigEntry) -> set[str]:
    """Die Seriennummern in der Kennung des Eintrags; eine Adresse zählt nicht dazu."""
    hosts = {s["host"] for s in systems(entry)}
    teile = set(str(entry.unique_id or "").split("-")) - hosts - {""}
    return {teil for teil in teile if "." not in teil and ":" not in teil}


async def seriennummern(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, str]:
    """Je Adresse die Seriennummer ihrer Steuerung; eine nicht feststellbare fehlt.

    Sie steht im Eintrag, beim laufenden Abruf oder im Erkennungsstand. Fehlt genau eine, bleibt
    für sie die Nummer aus der Kennung des Eintrags übrig, die keine andere Steuerung trägt.
    """
    koordinatoren = _koordinatoren(entry)
    hosts, bekannt = [], {}
    for system in systems(entry):
        hosts.append(host := system["host"])
        client = getattr(koordinatoren.get(host), "client", None)
        nummer = system.get("kennung") or _kleinste(getattr(client, "neuron_by_node", None))
        if not nummer:
            ablage: Store = Store(hass, DISCOVERY_STORE_VERSION, store_key(entry, host))
            stand = await laden_oder_leer(hass, ablage)
            nummer = _kleinste(((stand or {}).get("data") or {}).get("neuron_by_node"))
        if nummer:
            bekannt[host] = nummer
    offen = [host for host in hosts if host not in bekannt]
    rest = kennungsteile(entry) - set(bekannt.values())
    if len(offen) == 1 and len(rest) == 1:
        bekannt[offen[0]] = rest.pop()
    return bekannt


def laufende_seriennummern(entry: ConfigEntry, host: str = "") -> set[str]:
    """Die Seriennummern aller Knoten beim laufenden Abruf, auf Wunsch nur unter dieser Adresse.

    Am LON-Bus zählen auch die gespeicherten: Dort kann ein Gerät bei der Suche schweigen.
    """
    gespeichert = {
        knoten["neuronId"]
        for system in systems(entry)
        if not host or system["host"] == host
        for knoten in system.get(CONF_KNOTEN) or ()
    }
    return gespeichert | {
        str(nummer)
        for adresse, koordinator in _koordinatoren(entry).items()
        if not host or adresse == host
        for nummer in (
            getattr(getattr(koordinator, "client", None), "neuron_by_node", None) or {}
        ).values()
    }


def _kleinste(neuronen: dict[str, Any] | None) -> str:
    return min((str(n) for n in (neuronen or {}).values()), default="")


def _systeme_schreiben(
    hass: HomeAssistant,
    entry: ConfigEntry,
    systeme: list[dict[str, Any]],
    nummern: dict[str, str],
    optionen: dict[str, Any],
    entfallen: str = "",
) -> None:
    """Steuerungen, Optionen und Kennung des Eintrags zusammen schreiben.

    Fehlt eine Seriennummer, bleibt die bisherige Kennung; nur die entfernte Steuerung geht hinaus.
    """
    systeme = [
        {**s, "kennung": nummern[s["host"]]} if s["host"] in nummern else dict(s) for s in systeme
    ]
    if all(s.get("kennung") for s in systeme):
        kennung = kennung_des_eintrags(systeme)
    else:
        teile = str(entry.unique_id or "").split("-")
        kennung = "-".join(t for t in teile if t != entfallen) or entry.unique_id
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_SYSTEMS: systeme}, options=optionen, unique_id=kennung
    )
    # Ein geladener Eintrag lädt über das Update neu, ein gescheiterter hört nicht darauf.
    if getattr(entry, "state", None) in GESCHEITERT:
        hass.config_entries.async_schedule_reload(entry.entry_id)


def optionen_fuer_neue(entry: ConfigEntry) -> dict[str, Any]:
    """Der Umfang der ersten Steuerung als Vorgabe für eine neue, ohne Labels und Einzelwerte."""
    systeme = systems(entry)
    vorbild = entry.options.get(systeme[0]["host"], {}) if systeme else {}
    return {k: v for k, v in vorbild.items() if k not in EIGENE_OPTIONEN}


def sperre(hass: HomeAssistant) -> asyncio.Lock:
    """Hinzufügen, Umziehen und Entfernen laufen nacheinander; jedes prüft erst und schreibt dann."""
    return hass.data.setdefault(STEUERUNG_SPERRE, asyncio.Lock())


async def reste_beiseitelegen(hass: HomeAssistant, entry: ConfigEntry, host: str) -> None:
    """Archive einer entfernten Steuerung umbenennen, die unter dieser Adresse lief.

    Beim Entfernen selbst schreiben die laufenden Teile sie während des Neuladens noch einmal.
    """
    # Die Dateinamen tragen `_` statt `.`; was einer eingerichteten Steuerung gehört, bleibt.
    name = host.replace(".", "_")
    if any(s["host"].replace(".", "_") == name for s in systems(entry)):
        return
    for ablage in (
        befund_speicher(hass, entry.entry_id, host),
        stromtarif_takt.tagesablage(hass, entry, host),
        verbindung_lauf.speicher(hass, entry.entry_id, host),
        protokoll.speicher(hass, entry.entry_id, host),
    ):
        if not await beiseitelegen(ablage):
            raise AbortFlow("ablage_gesperrt")


async def archive_kopieren(
    hass: HomeAssistant, entry: ConfigEntry, alt: str, neu: str
) -> list[Umzug]:
    """Was je Adresse gespeichert ist, unter die neue kopieren; laufende Teile schreiben ab jetzt dort.

    Scheitert eine Kopie, bleibt alles bei der alten Adresse. Die alten Dateien löscht `abschliessen`.
    """
    lauf = getattr(_koordinatoren(entry).get(alt), "verbindung", None)
    umzuege = [
        protokoll.umzug(hass, entry.entry_id, alt, neu),
        befund_holen(hass).umzug(entry, alt, neu),
        verbindung_lauf.umzug(hass, entry.entry_id, alt, neu, lauf),
        stromtarif_takt.umzug(hass, entry, alt, neu),
    ]
    try:
        for umzug in umzuege:
            # Zuerst umhängen: Was während des Kopierens dazukommt, steht dann schon am neuen Ort.
            umzug.umhaengen(umzug.neu)
            await umzug.kopieren()
    except BaseException:
        for umzug in umzuege:
            umzug.umhaengen(umzug.alt)
        raise
    return umzuege


async def hinzufuegen(hass: HomeAssistant, entry: ConfigEntry, neu: dict[str, Any]) -> None:
    """Die Steuerung anhängen; danach lädt der Eintrag neu und liest sie ein."""
    async with sperre(hass):
        # Ein zweites Fenster kann dieselbe Adresse während der Prüfung hinzugefügt haben.
        if any(s["host"] == neu["host"] for s in systems(entry)):
            raise AbortFlow("already_configured")
        await reste_beiseitelegen(hass, entry, neu["host"])
        nummern = await seriennummern(hass, entry)
        _systeme_schreiben(
            hass,
            entry,
            [*systems(entry), neu],
            nummern,
            {**entry.options, neu["host"]: optionen_fuer_neue(entry)},
        )


@asynccontextmanager
async def bus_freigeben(hass: HomeAssistant):
    """Laufende Abrufe an LON-Bridges anhalten, solange die Einrichtung eine prüft."""
    async with AsyncExitStack() as offen:
        for entry in hass.config_entries.async_entries(DOMAIN):
            for koordinator in _koordinatoren(entry).values():
                client = getattr(koordinator, "client", None)
                if isinstance(client, LonBridgeClient):
                    await offen.enter_async_context(client.bridge.anhalten())
        yield


async def geraete_am_bus_auffrischen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Am LON-Bus nach neuen Geräten suchen und den Fund im Eintrag ablegen; bekannte bleiben.

    Der Eintrag ist danach entladen, damit das Speichern ihn nicht schon einmal neu lädt.
    """
    funde: dict[str, list[dict]] = {}
    for host, koordinator in _koordinatoren(entry).items():
        client = getattr(koordinator, "client", None)
        if not isinstance(client, LonBridgeClient):
            continue
        try:
            funde[host] = await client.neu_suchen()
        except Exception as fehler:
            _LOGGER.warning(
                "%s: Die Suche am LON-Bus ist gescheitert, die bekannten Geräte bleiben: %s",
                host,
                str(fehler) or type(fehler).__name__,
            )
    if not funde or not await hass.config_entries.async_unload(entry.entry_id):
        return
    systeme = [
        {**s, CONF_KNOTEN: funde[s["host"]]} if s["host"] in funde else s for s in systems(entry)
    ]
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_SYSTEMS: systeme})


def _steuerungsgeraet(
    hass: HomeAssistant, entry: ConfigEntry, host: str, nummern: dict[str, str]
) -> Any:
    """Das Gerät der Steuerung; ohne laufenden Abruf über Seriennummer oder Adresse.

    Fehlt es, während ein Steuerungsgerät keiner Adresse zuzuordnen ist, bricht der Ablauf ab.
    """
    register = dr.async_get(hass)
    if (koordinator := _koordinatoren(entry).get(host)) is not None:
        return geraet_suchen(register, steuerung_kennung(koordinator), entry.entry_id)
    je_host = {
        s["host"]: {f"steuerung-{nummern.get(s['host'])}", f"{entry.entry_id}_{s['host']}"}
        for s in systems(entry)
    }
    eigene = je_host.pop(host, set())
    geraete = {
        wert: geraet
        for geraet in dr.async_entries_for_config_entry(register, entry.entry_id)
        for bereich, wert in geraet.identifiers
        if bereich == DOMAIN and wert.startswith(("steuerung-", f"{entry.entry_id}_"))
    }
    if gefunden := eigene & set(geraete):
        return geraete[gefunden.pop()]
    if set(geraete) - set().union(*je_host.values()):
        raise AbortFlow("steuerung_nicht_zuzuordnen")
    return None


def geraete_der_steuerung(
    hass: HomeAssistant, entry: ConfigEntry, host: str, nummern: dict[str, str]
) -> list[Any]:
    """Alle Geräte unterhalb der Steuerung, das Steuerungsgerät zuletzt."""
    wurzel = _steuerungsgeraet(hass, entry, host, nummern)
    if wurzel is None:
        return []
    eigene = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    darunter: list[Any] = []
    offen = [wurzel.id]
    while offen:
        eltern = offen.pop()
        kinder = [g for g in eigene if g.via_device_id == eltern]
        darunter.extend(kinder)
        offen.extend(g.id for g in kinder)
    return [*darunter, wurzel]


def _entfernbar(entry: ConfigEntry, host: str) -> None:
    """Den Ablauf abbrechen, wenn die Steuerung inzwischen fehlt oder die letzte ist."""
    hosts = [s["host"] for s in systems(entry)]
    if len(hosts) < 2:
        raise AbortFlow("letzte_steuerung")
    if host not in hosts:
        raise AbortFlow("steuerung_fehlt")


async def folgen(hass: HomeAssistant, entry: ConfigEntry, host: str) -> Folgen:
    """Geräte, Automatiken und Wärmequellen, die mit der Steuerung gehen."""
    _entfernbar(entry, host)
    geraete = geraete_der_steuerung(hass, entry, host, await seriennummern(hass, entry))
    namen = _namen(geraete)
    kreise = await _automatik_kreise(hass, entry, set(namen))
    return Folgen(
        geraete=len(geraete),
        automatiken=sorted(namen[k] for k in kreise),
        quellen=sorted(q["name"] for q in waermequelle.der_anlage(entry, host)),
    )


async def entfernen(hass: HomeAssistant, entry: ConfigEntry, host: str) -> None:
    """Die Steuerung mit allem entfernen, was an ihr hängt; danach lädt der Eintrag neu."""
    # Nacheinander: Zwei bestätigte Fenster ließen sonst keine Steuerung übrig.
    async with sperre(hass):
        _entfernbar(entry, host)
        await kennungen_umstellen(hass)
        await _entfernen(hass, entry, host)


async def _entfernen(hass: HomeAssistant, entry: ConfigEntry, host: str) -> None:
    nummern = await seriennummern(hass, entry)
    geraete = geraete_der_steuerung(hass, entry, host, nummern)
    await hybridpreis.steuerung_entfernen(hass, entry, host)
    verwaltung = verwaltung_holen(hass)
    for kreis in await _automatik_kreise(hass, entry, set(_namen(geraete))):
        await verwaltung.entfernen(kreis)
    register, entitaeten = dr.async_get(hass), er.async_get(hass)
    for geraet in geraete:
        # Die Automatik hat ihre Geräte schon selbst entfernt.
        if register.async_get(geraet.id) is None:
            continue
        for eintrag in er.async_entries_for_device(
            entitaeten, geraet.id, include_disabled_entities=True
        ):
            entitaeten.async_remove(eintrag.entity_id)
        register.async_remove_device(geraet.id)
    await stand_vergessen(hass, entry, next(s for s in systems(entry) if s["host"] == host))
    await protokoll.entfernen(hass, entry.entry_id, host)
    adresshinweise_entfernen(hass, entry.entry_id, host)
    # Erst hier und ohne Pause bis zum Schreiben: Das Entfernen einer Quelle lädt schon neu.
    for quelle in waermequelle.der_anlage(entry, host):
        hass.config_entries.async_remove_subentry(entry, quelle["subentry_id"])
    _systeme_schreiben(
        hass,
        entry,
        [s for s in systems(entry) if s["host"] != host],
        nummern,
        {k: v for k, v in entry.options.items() if k != host},
        entfallen=nummern.get(host) or host,
    )


def _koordinatoren(entry: ConfigEntry) -> dict[str, Any]:
    daten = getattr(entry, "runtime_data", None)
    return (daten.get("coordinators") if isinstance(daten, dict) else None) or {}


def _namen(geraete: list[Any]) -> dict[str, str]:
    return {
        wert: geraet.name_by_user or geraet.name or wert
        for geraet in geraete
        for bereich, wert in geraet.identifiers
        if bereich == DOMAIN
    }


async def _automatik_kreise(
    hass: HomeAssistant, entry: ConfigEntry, kennungen: set[str]
) -> list[str]:
    verwaltung = verwaltung_holen(hass)
    # Kein Eintrag war bisher geladen: Dann stehen die Automatiken nur in der Ablage.
    await verwaltung.laden()
    return [k for k in verwaltung.eingerichtet(entry.entry_id) if k in kennungen]
