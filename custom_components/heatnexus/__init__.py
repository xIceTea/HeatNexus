"""HeatNexus – Heizungen in Home Assistant."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from contextlib import suppress
from copy import deepcopy
from functools import partial
import logging

# Nur die Funktion, nicht das Modul: Diese Datei *ist* der Namensraum des
# Pakets. Sobald Home Assistant die Plattform `heatnexus.time` lädt, setzt
# Python sie als Attribut `time` auf das Paket – und überschreibt damit ein
# hier stehendes `import time`. Danach zeigt `time.monotonic` auf die
# Plattformdatei und der Aufruf scheitert. Ob das passiert, hing bisher am
# Wettlauf zwischen Plattform-Import und Einrichtung.
from time import monotonic
from types import MappingProxyType
from typing import NamedTuple

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigSubentry
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration

from . import (
    aufnehmen,
    device_db,
    energy_pilot,
    error_texts,
    hybridpreis,
    protokoll,
    sparbestand,
    stromtarif_takt,
    verwaiste,
    waermequelle,
)
from .aenderungsfolge import (
    ANZEIGE,
    LAGERSENSOR,
    LAUFZEIT,
    NEULADEN,
    OBERFLAECHE,
    SPARBESTAND,
    STROMTARIF,
    aenderungsart,
)
from .auslieferung import karte_ressource_entfernen
from .automatik.verwaltung import verwaltung_holen
from .befund.brennstoff_entitaeten import dienst_anmelden as brennstoffdienste
from .befund.brennstoff_entitaeten import dienst_anmelden_taste as sackdienste
from .befund.laufzeit import befund_holen, ruecknahmen_vormerken
from .befund.laufzeit import eintrag_entfernt as befund_entfernen
from .befund.pflege_entitaeten import dienst_anmelden as pflegedienste
from .blueprints import async_install_blueprints
from .client import WindhagerHttpClient
from .client.lonbridge import LonBridgeClient
from .client.transport import hinter_bridge, netzadresse, port_von
from .climate import dienste_anmelden as klimadienste
from .const import (
    AUTH_FEHLER_GRENZE,
    CONF_DASHBOARD,
    CONF_KNOTEN,
    CONF_LABEL,
    CONF_MARKEN,
    CONF_PANEL,
    CONF_QUELLEN,
    CONF_STARTWERTE,
    CONF_UPDATE_INTERVAL,
    CONF_VORLAGEN,
    DISCOVERY_STORE_VERSION,
    DOMAIN,
    EINRICHTUNG_FRIST,
    INIT_TIMEOUT,
    MIN_UPDATE_INTERVAL,
    NACHZUEGLER_FRIST,
    OHNE_STAND_FRIST,
    STARTWERTE_VORGABE,
    SUBEINTRAG_QUELLE,
    VORABSTAND_FRIST,
)
from .coordinator import WindhagerDataUpdateCoordinator, lon_zurueckgelesen
from .dashboard import async_remove_dashboard, async_setup_dashboard
from .dienste import (
    async_register_dashboard_export,
    async_register_rediscover_service,
    entitaetsdienste_anmelden,
)
from .einlesen import (
    ausstehende_nachholen,
    meldungs_id,
    neu_anmelden,
    software_pruefen,
    strukturpruefung_anschliessen,
    vollabzuege_starten,
)
from .entity import steuerung_info, steuerung_kennung
from .erkennungsstand import (
    abgleich_noetig,
    abrufvorgaben_ergaenzen,
    ausstehend,
    bus_abgewaehlt,
    discovery_cache_valid,
    laufzeit_der_anlage,
    laufzeitdaten,
    laufzeitdaten_anlegen,
    neustart_hinweis,
    nur_automatik_untereintrag_geaendert,
    stand_vergessen,
    store_key,
    systems,
    umfang_der_anlage,
    umfang_fingerprint,
    untereintraege_abzug,
)
from .exceptions import InvalidAuth, mit_text
from .ferienprogramm import adressen as ferien_adressen
from .helpers import modul_adressen
from .karte import async_setup_karte
from .migration import (
    async_entity_ids_umstellen,
    async_kennungen_umstellen,
    geraetenamen_angleichen,
    steuerung_umstellen,
)
from .optionsformular import mit_gemeinsamen
from .registrierung import uebergeordnet
from .repairs import adresshinweise_entfernen, kennungen_umstellen
from .sensor import dienste_anmelden as sensordienste
from .sensor.anlagenzustand import adressen as kesselzustand_adressen
from .speicher import laden_oder_leer
from .stilllegung import (
    abgeschaltete_kennungen,
    abgewaehlte_entitaeten_stilllegen,
    abgewaehlte_kennungen,
    abwahl_aus_stand,
    abwahl_vormerken,
    ruhe_festhalten,
    ruhe_vormerken,
    ruhende_aus_stand,
    ruhende_kennungen,
    umfang_verkleinert,
)
from .texte import sprachwahl_umstellen, vorladen, woerterbuch_des_eintrags
from .verbindung_lauf import STORE_VERSION as VERBINDUNG_STORE_VERSION
from .verbindung_lauf import VerbindungLauf
from .verbindung_lauf import store_key as verbindung_store_key
from .verweise import verweise_verfolgen
from .zirkulation import modus_adressen

_LOGGER = logging.getLogger(__name__)


# Was die Integration selbst liest; diese Adressen bleiben im Abruf, auch wenn ihre Entität aus ist.
INTERNE_LESER = (modul_adressen, kesselzustand_adressen, modus_adressen, ferien_adressen)


PLATFORMS: list[Platform] = [
    Platform.CLIMATE,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.BUTTON,
    Platform.TIME,
    Platform.DATE,
    Platform.UPDATE,
]


# Die Entitätsdienste je Domäne; jeder erreicht nur die Entitäten dieser Plattform.
ENTITAETSDIENSTE = {
    Platform.CLIMATE: klimadienste,
    Platform.SENSOR: sensordienste,
    Platform.NUMBER: brennstoffdienste,
    Platform.DATE: pflegedienste,
    Platform.BUTTON: sackdienste,
}


def _preload_data() -> None:
    """Geräte-Datenbank und Störungstexte in den Zwischenspeicher holen."""
    device_db.preload()
    error_texts.preload()


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Wärmequellen aus den Optionen in eigene Subeinträge überführen.

    Ihre Kennung wandert mit; an ihr hängt die Entität, und ein neuer Wert
    würde Name, Bereich und Verlauf verlieren.
    """
    if entry.version != 2 or entry.minor_version >= 2:
        return True

    optionen = dict(entry.options)
    for host, je_anlage in list(optionen.items()):
        if not isinstance(je_anlage, dict) or CONF_QUELLEN not in je_anlage:
            continue
        for quelle in waermequelle.quellen_pruefen(je_anlage.get(CONF_QUELLEN)):
            hass.config_entries.async_add_subentry(
                entry,
                ConfigSubentry(
                    data=MappingProxyType(
                        {
                            CONF_HOST: host,
                            "id": quelle["id"],
                            "art": quelle["art"],
                            "pumpe": quelle["pumpe"],
                            "bedingung": quelle["bedingung"],
                        }
                    ),
                    subentry_type=SUBEINTRAG_QUELLE,
                    title=quelle["name"],
                    unique_id=None,
                ),
            )
        optionen[host] = {k: v for k, v in je_anlage.items() if k != CONF_QUELLEN}

    hass.config_entries.async_update_entry(entry, options=optionen, minor_version=2)
    return True


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Die Dienste anmelden, bevor eine Anlage eingerichtet ist.

    Sie hängen nicht an einem einzelnen Konfigurationseintrag: `rediscover`
    liest alle ein. Angemeldet in `async_setup_entry` gäbe es den Dienst ohne
    eingerichtete Anlage gar nicht – eine Automation, die ihn aufruft, wäre
    schon beim Speichern ungültig.
    """
    hass.data.setdefault(DOMAIN, {})
    await hass.async_add_executor_job(vorladen)
    _sprachwahl_umstellen(hass)
    await kennungen_umstellen(hass)
    async_register_rediscover_service(hass)
    async_register_dashboard_export(hass)
    entitaetsdienste_anmelden(hass, ENTITAETSDIENSTE)
    verweise_verfolgen(hass)
    # Das Kartenmodul steht vor jeder Anlage bereit: Eine Seite, die während der
    # Einrichtung lädt, kennt es sonst nicht. Es hängt nicht am Panel-Schalter.
    integration = await async_get_integration(hass, DOMAIN)
    await async_setup_karte(hass, str(integration.version))
    return True


def _sprachwahl_umstellen(hass: HomeAssistant) -> None:
    """Die Sprachwahl einmalig auf gemeinsam und je Anlage umstellen.

    Vor jedem Eintrag: So lädt keiner mit der alten Wahl, und das Schreiben löst kein Neuladen aus.
    """
    eintraege = hass.config_entries.async_entries(DOMAIN)
    neu = sprachwahl_umstellen([dict(e.options or {}) for e in eintraege], hass.config.language)
    for eintrag, optionen in zip(eintraege, neu or [None] * len(eintraege), strict=True):
        if optionen is not None:
            hass.config_entries.async_update_entry(eintrag, options=optionen)


@callback
def _funde_schliessen(hass: HomeAssistant, entry: ConfigEntry, systeme: list[dict]) -> None:
    """Offene Funde für Adressen dieses Eintrags schließen, etwa nach dem Wiedereinschalten.

    Der Dialog, der den Eintrag gerade anlegt, trägt dessen Kennung und bleibt offen.
    """
    adressen = {s.get(CONF_HOST) for s in systeme}
    for fund in hass.config_entries.flow.async_progress_by_handler(
        DOMAIN, include_uninitialized=True
    ):
        kontext = fund["context"]
        if kontext.get("host") in adressen and kontext.get("unique_id") != entry.unique_id:
            hass.config_entries.flow.async_abort(fund["flow_id"])


def _marken_je_anlage_uebernehmen(
    hass: HomeAssistant, entry: ConfigEntry, systeme: list[dict]
) -> None:
    """Eine allgemeine Labelauswahl in die Anlagen übernehmen.

    Die Auswahl gehört zur Anlage; gemeinsam gewählt stünde dieselbe Karte
    an jeder Anlage.
    """
    optionen = dict(entry.options or {})
    gewaehlt = optionen.pop(CONF_MARKEN, None)
    if not gewaehlt:
        return
    for system in systeme:
        host = system.get(CONF_HOST)
        je_anlage = dict(optionen.get(host) or {})
        je_anlage.setdefault(CONF_MARKEN, list(gewaehlt))
        optionen[host] = je_anlage
    hass.config_entries.async_update_entry(entry, options=optionen)


def _intervall_anheben(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Ein gespeichertes Abfrageintervall unter der Untergrenze einmal auf sie heben."""
    intervall = (entry.options or {}).get(CONF_UPDATE_INTERVAL)
    if isinstance(intervall, int | float) and intervall < MIN_UPDATE_INTERVAL:
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, CONF_UPDATE_INTERVAL: MIN_UPDATE_INTERVAL}
        )


class _Anlage(NamedTuple):
    """Eine verbundene Anlage mit allem, was Plattformen und Vollabzug brauchen."""

    host: str
    label: str
    coordinator: WindhagerDataUpdateCoordinator
    client: WindhagerHttpClient
    store: Store
    fingerprint: str
    cache_key: str
    restored: bool
    abgleichen: bool
    # Läuft neben der Einrichtung her und bei einer stillen Anlage darüber hinaus.
    erstabruf: asyncio.Task | None = None


def _zwischenspeicher_schluessel(system: dict, fingerprint: str, sprache: str) -> str:
    """Schlüssel des Erkennungsstands im Arbeitsspeicher, gemeinsam für alle Einträge.

    Der Port gehört dazu, weil zwei Steuerungen hinter einem Router dieselbe Adresse teilen.
    Die Sprache steht im Schlüssel, damit ein Wechsel den Stand von der Platte abgleicht.
    """
    adresse = netzadresse(system[CONF_HOST], port_von(system))
    return f"{adresse}|{fingerprint}|{sprache}"


def _client_bauen(system: dict, scope: dict) -> WindhagerHttpClient:
    """Den Client einer Anlage mit ihrem Umfang anlegen, über das Netzwerk oder die LON-Bridge."""
    ueber_bus = hinter_bridge(system)
    client = (
        partial(
            LonBridgeClient,
            struktur=system.get(CONF_KNOTEN),
            seriennummer=system.get("kennung") or "",
        )
        if ueber_bus
        else WindhagerHttpClient
    )(
        host=system[CONF_HOST],
        port=port_von(system),
        password=system[CONF_PASSWORD],
        username=scope["username"],
        levels=scope["levels"],
        enable_advanced=scope["enable_advanced"],
        writable_advanced=scope["writable_advanced"],
        zeitwerte=scope["zeitwerte"],
        zusatzwerte=scope["zusatzwerte"],
        lon=scope["lon"],
        lon_grundumfang=scope["lon_grundumfang"],
        update_interval=scope["update_interval"],
        sprache=scope["sprache"],
    )
    client.profil_waehlen(scope.get("profil"))
    client.abrufminuten = scope["abrufminuten"]
    client.aufgenommen = frozenset(scope.get("aufgenommen") or ())
    client.modbus = bool(scope.get("modbus")) and not ueber_bus
    if ueber_bus:
        client.schreiben_erlaubt = bool(scope.get("lon_schreiben"))
    client.modbus_port = scope.get("modbus_port")
    return client


async def _erkennungsstand_laden(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: WindhagerHttpClient,
    store: Store,
    host: str,
    scope: dict,
    fingerprint: str,
    cache_key: str,
    mem_cache: dict,
    version: str,
    auch_alt: bool = False,
) -> tuple[bool, bool]:
    """Den Erkennungsstand übernehmen: erst Arbeitsspeicher, dann Platte.

    Liefert, ob ein voller Stand übernommen wurde und ob er im Hintergrund gegen die
    Anlage abzugleichen ist – das gilt nach einer Aktualisierung und mit `auch_alt`.
    """
    cached = mem_cache.get(cache_key)
    if cached is not None and not bus_abgewaehlt(cached, scope):
        client.restore_discovery(cached)
        await ruhe_festhalten(store, await laden_oder_leer(hass, store), scope)
        if not cached.get("vollstaendig", True):
            # Nur die Grunddaten: Der Client überspringt ihr Lesen, der Vollabzug folgt.
            return False, False
        if auch_alt:
            return True, True
        nachgelegt = await aufnehmen.nachlegen(client, store, cache_key, mem_cache)
        return True, client.bus_fehlt or not nachgelegt
    stored = await laden_oder_leer(hass, store)
    # Ein kleiner gewordener Umfang verwirft den Stand – und genau
    # hier ist die Abwahl noch ablesbar.
    if abgewaehlt := abwahl_aus_stand(stored, scope):
        abwahl_vormerken(hass, entry, abgewaehlt)
    if ruhende := ruhende_aus_stand(stored, scope, version):
        ruhe_vormerken(hass, entry, ruhende)
    await ruhe_festhalten(store, stored, scope)
    if not discovery_cache_valid(stored, host, fingerprint, auch_alt) or bus_abgewaehlt(
        stored["data"], scope
    ):
        return False, False
    client.restore_discovery(stored["data"])
    if not auch_alt:
        mem_cache[cache_key] = stored["data"]
    # Aus der Menüansicht Aufgenommenes ohne Deskriptor fragt die Anlage einzeln ab, ohne volle Erkennung.
    abgleichen = auch_alt or abgleich_noetig(stored, version, scope["sprache"])
    abgleichen = abgleichen or not await aufnehmen.nachlegen(client, store, cache_key, mem_cache)
    neustart_hinweis(hass, entry, host, stored.get("sprache", "de") != scope["sprache"])
    if client.bus_fehlt:
        return True, True
    if abgleichen:
        _LOGGER.info(
            "%s: Erkennungsstand stammt aus Fassung %s und Sprache %s – die "
            "Werte sind sofort da, der Abgleich mit der Anlage läuft im "
            "Hintergrund.",
            host,
            stored.get("version"),
            stored.get("sprache", "de"),
        )
    return True, abgleichen


async def _grunddaten_lesen(client: WindhagerHttpClient, host: str) -> None:
    """Nur die Grunddaten abwarten – der Vollabzug folgt im Hintergrund."""
    try:
        async with asyncio.timeout(INIT_TIMEOUT):
            await client.async_init_basic()
    except TimeoutError as err:
        await client.close()
        raise mit_text(ConfigEntryNotReady, "verbinden_zeitueberschreitung", anlage=host) from err
    except InvalidAuth as err:
        await client.close()
        raise mit_text(ConfigEntryAuthFailed, "anmeldung_abgewiesen", anlage=host) from err
    except Exception as err:
        await client.close()
        raise mit_text(ConfigEntryNotReady, "verbinden_fehler", anlage=host, fehler=err) from err


def _grunddaten_merken(client: WindhagerHttpClient, mem_cache: dict, cache_key: str) -> None:
    """Das nächste Laden beginnt mit diesen Grunddaten, bis ein Vollabzug sie ablöst."""
    if client.devices:
        mem_cache[cache_key] = client.export_discovery()


async def _grunddaten_nachlesen(
    hass: HomeAssistant, entry: ConfigEntry, mem_cache: dict, system: dict
) -> None:
    """Die Grunddaten einer ausstehenden Steuerung für das nächste Laden holen."""
    host = system[CONF_HOST]
    scope = umfang_der_anlage(hass, entry, host)
    client = _client_bauen(system, scope)
    try:
        await _grunddaten_lesen(client, host)
        schluessel = _zwischenspeicher_schluessel(
            system, umfang_fingerprint(scope), scope["sprache"]
        )
        _grunddaten_merken(client, mem_cache, schluessel)
    finally:
        await protokoll.nachzaehlen(hass, entry.entry_id, host, client)
        await client.close()


async def _geraeteinfo_nachholen(
    client: WindhagerHttpClient, mem_cache: dict, cache_key: str
) -> None:
    """Modell und Firmwarestand zu einem Erkennungsstand ohne sie nachlesen.

    Zwei Anfragen genügen, statt bis zum nächsten Neu-Einlesen ein Gerät ohne
    diese Angaben zu zeigen.
    """
    try:
        await client._lese_geraeteinfo()
        await client._lese_knotendaten()
    except Exception as fehler:
        _LOGGER.debug("Modell und Firmwarestand nicht nachgelesen: %s", fehler)
        return
    # Gleich in den Zwischenspeicher zurück, sonst zahlt jedes
    # weitere Laden dieselben zwei Anfragen erneut.
    mem_cache[cache_key] = client.export_discovery()


async def _vorabstand_setzen(
    entry: ConfigEntry,
    client: WindhagerHttpClient,
    coordinator: WindhagerDataUpdateCoordinator,
    host: str,
) -> None:
    """Den ersten Stand aus dem Lesespeicher der Anlage übernehmen.

    Damit entstehen die Entitäten gleich mit Wert; der erste Abruf
    überschreibt ihn wenige Sekunden später.
    """
    try:
        stand = await client.vorabstand(
            int((entry.options or {}).get(CONF_STARTWERTE, STARTWERTE_VORGABE))
        )
    except Exception as fehler:
        # Der Vorabstand ist eine Beigabe; ein Fehler darf die Einrichtung
        # nicht anhalten, aber auch nicht spurlos bleiben.
        _LOGGER.debug("%s: kein Vorabstand: %s", host, fehler)
    else:
        # Mit gespeichertem Stand kann der Takt schon alles gelesen haben.
        if stand and not coordinator.erste_antwort.is_set():
            if not coordinator.last_update_success:
                # Home Assistant schreibt die Rückkehr nur nach einem Abruf ins Protokoll.
                _LOGGER.info("%s antwortet wieder", host)
            coordinator.async_set_updated_data(stand)


async def _erster_abruf(
    entry: ConfigEntry,
    client: WindhagerHttpClient,
    coordinator: WindhagerDataUpdateCoordinator,
    mem_cache: dict,
    cache_key: str,
    restored: bool,
) -> None:
    """Fehlende Geräteangaben, Vorabstand und den ersten Abruf einer Anlage holen."""
    try:
        async with asyncio.timeout(VORABSTAND_FRIST):
            if restored and not client.geraeteinfo:
                await _geraeteinfo_nachholen(client, mem_cache, cache_key)
            await _vorabstand_setzen(entry, client, coordinator, coordinator.host)
    except TimeoutError:
        _LOGGER.debug("%s: kein Vorabstand in %d s", coordinator.host, VORABSTAND_FRIST)
    if entry.state is ConfigEntryState.SETUP_IN_PROGRESS:
        await coordinator.async_config_entry_first_refresh()
    elif not coordinator.erste_antwort.is_set():
        # Nach der Frist ist der Eintrag geladen; Home Assistant lässt den ersten Abruf dann nicht mehr zu.
        await coordinator.async_refresh()


async def _anlage_vorbereiten(
    hass: HomeAssistant,
    entry: ConfigEntry,
    system: dict,
    mem_cache: dict,
    version: str,
    ersatz: bool = False,
) -> _Anlage:
    """Eine Anlage verbinden und ihren ersten Abruf anstoßen.

    Mit `ersatz` ohne Anfrage aus dem gespeicherten Stand, gleich wie alt er ist.

    Bewusst als eigene Aufgabe: Nacheinander eingerichtet wartet jede
    Anlage, bis die vorige ihren vollständigen Erstabruf hinter sich hat.
    Da sie über getrennte Verbindungen laufen, gibt es keinen Grund dafür.
    """
    scope = umfang_der_anlage(hass, entry, system[CONF_HOST])
    client = _client_bauen(system, scope)
    if isinstance(client, LonBridgeClient):
        label = system.get(CONF_LABEL) or system[CONF_HOST]
        client.nach_zuruecklesen = partial(
            lon_zurueckgelesen, hass, entry, system[CONF_HOST], label
        )
    try:
        return await _anlage_verbinden(
            hass, entry, system, client, scope, mem_cache, version, ersatz
        )
    except BaseException:
        # Auch ein Abbruch, weil eine andere Anlage scheiterte, schließt die Verbindung.
        await client.close()
        raise


async def _anlage_verbinden(
    hass: HomeAssistant,
    entry: ConfigEntry,
    system: dict,
    client: WindhagerHttpClient,
    scope: dict,
    mem_cache: dict,
    version: str,
    ersatz: bool,
) -> _Anlage:
    """Erkennungsstand laden oder Grunddaten lesen und den ersten Abruf anstoßen.

    Der Abruf läuft als eigene Aufgabe: Geräte und Kennungen stehen auch ohne ihn fest.
    """
    host = system[CONF_HOST]
    label = system.get(CONF_LABEL) or host
    fingerprint = umfang_fingerprint(scope)
    store = Store(hass, DISCOVERY_STORE_VERSION, store_key(entry, host))
    # Vor dem Abrufplan: Abgeschaltete Entitäten kosten keine Anfrage, interne Leser bleiben versorgt.
    client.abgeschaltet = abgeschaltete_kennungen(hass, entry)
    client.interne_leser = INTERNE_LESER
    cache_key = _zwischenspeicher_schluessel(system, fingerprint, scope["sprache"])
    try:
        restored, abgleichen = await _erkennungsstand_laden(
            hass,
            entry,
            client,
            store,
            host,
            scope,
            fingerprint,
            cache_key,
            mem_cache,
            version,
            auch_alt=ersatz,
        )
        if ersatz and not restored:
            raise mit_text(ConfigEntryNotReady, "verbinden_zeitueberschreitung", anlage=host)
        if not restored:
            await _grunddaten_lesen(client, host)
            _grunddaten_merken(client, mem_cache, cache_key)
        verbindung = await VerbindungLauf.laden(hass, entry.entry_id, host, label)
        await ruecknahmen_vormerken(hass, entry.entry_id, host, client)
    except BaseException:
        # Den Zähler sichert sonst der Koordinator, und den gibt es hier noch nicht.
        await protokoll.nachzaehlen(hass, entry.entry_id, host, client)
        raise
    coordinator = WindhagerDataUpdateCoordinator(
        hass, client, entry, host, label, verbindung, scope["update_interval"]
    )
    anlage = _Anlage(
        host, label, coordinator, client, store, fingerprint, cache_key, restored, abgleichen
    )
    # Zum Ersatz liest der Vollabzug alles neu; nachgelesene Geräteangaben machten ihn im Speicher frisch.
    frisch = restored and not ersatz
    abruf = _erster_abruf(entry, client, coordinator, mem_cache, cache_key, frisch)
    name = f"{DOMAIN}_erstabruf_{host}"
    return anlage._replace(erstabruf=entry.async_create_background_task(hass, abruf, name))


def _heizungsanlage_anmelden(
    hass: HomeAssistant, registry: dr.DeviceRegistry, entry: ConfigEntry, hub_name: str
) -> None:
    """Das übergeordnete Gerät anmelden: die Heizungsanlage als Ganzes."""
    registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=hub_name,
        manufacturer="Windhager",
        model=woerterbuch_des_eintrags(hass, entry)("Heizungsanlage"),
    )


def _steuerung_anmelden(
    hass: HomeAssistant, registry: dr.DeviceRegistry, entry: ConfigEntry, anlage: _Anlage
) -> None:
    """Die Steuerung als Untergerät der Heizungsanlage anmelden.

    Ihre Kennung stammt aus den Seriennummern und übersteht einen Wechsel der
    IP-Adresse; die alte, adressgebundene Kennung wird vorher umgeschrieben.
    """
    alte_kennung = f"{entry.entry_id}_{anlage.host}"
    kennung = steuerung_kennung(anlage.coordinator)
    if kennung != alte_kennung:
        steuerung_umstellen(registry, entry.entry_id, alte_kennung, kennung)
    registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, kennung)},
        name=anlage.label,
        **uebergeordnet(hass, entry.entry_id, entry.entry_id),
        **steuerung_info(anlage.coordinator),
    )


async def _entitaeten_einrichten(
    hass: HomeAssistant,
    entry: ConfigEntry,
    registry: dr.DeviceRegistry,
    coordinators: dict[str, WindhagerDataUpdateCoordinator],
) -> None:
    """Die Registrierung umstellen und die Plattformen anlegen."""
    # Erst die Kennungen umstellen, dann die Plattformen anlegen: Sonst
    # entstünden neben den umbenannten Einträgen zusätzlich neue.
    # Auch neben einer ausstehenden Steuerung: Die Paare stammen nur aus den geladenen.
    async_kennungen_umstellen(hass, entry, coordinators)
    # Vor den Plattformen: Ein Gerät, das noch am Haupteintrag hängt, stünde
    # sonst neben seinem Subeintrag ein zweites Mal in der Übersicht.
    if not ausstehend(entry):
        waermequelle.geraete_entflechten(registry, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Nur was angelegt ist, darf der Rückbau entladen; sonst wirft Home Assistant.
    entry.runtime_data["plattformen"] = True
    geraetenamen_angleichen(registry, entry, coordinators)
    await verwaltung_holen(hass).eintrag_starten(entry)
    await befund_holen(hass).eintrag_starten(entry)
    await stromtarif_takt.eintrag_starten(hass, entry)
    await energy_pilot.eintrag_starten(hass, entry)
    await hybridpreis.eintrag_starten(hass, entry)
    async_entity_ids_umstellen(hass, entry)
    # Beim ersten Lauf steht in der Registrierung noch der alte Anzeigename –
    # die Plattformen melden ihn erst danach an. Ein zweiter Lauf, sobald Home
    # Assistant steht, spart den Umweg über einen weiteren Start.
    entry.async_on_unload(
        async_at_started(hass, callback(lambda _hass: async_entity_ids_umstellen(hass, entry)))
    )
    abgewaehlte_entitaeten_stilllegen(hass, entry, coordinators)
    sparbestand.hinweise_pflegen(hass, entry, coordinators)


# So lange nach einem abgebrochenen Laden folgt der nächste Versuch.
NACH_ABBRUCH_S = 2


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Einen Konfigurationseintrag mit einer oder mehreren Anlagen einrichten."""
    systeme = systems(entry)
    if not systeme:
        raise mit_text(ConfigEntryNotReady, "keine_anlage_im_eintrag")

    _funde_schliessen(hass, entry, systeme)
    _marken_je_anlage_uebernehmen(hass, entry, systeme)
    _intervall_anheben(hass, entry)

    hass.data.setdefault(DOMAIN, {})
    await hass.async_add_executor_job(_preload_data)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    integration = await async_get_integration(hass, DOMAIN)
    version = str(integration.version)
    # Der Ordner der Vorlagen gehört allen Einträgen, deshalb gilt auch die Wahl für alle.
    wahl = mit_gemeinsamen(hass, entry.options or {}).get(CONF_VORLAGEN)
    await async_install_blueprints(hass, version, wahl)
    mem_cache = hass.data[DOMAIN].setdefault("_discovery_cache", {})
    hub_name = entry.data.get(CONF_NAME) or entry.title

    registry = dr.async_get(hass)
    _heizungsanlage_anmelden(hass, registry, entry, hub_name)

    begonnen = monotonic()
    try:
        anlagen, abgewiesen = await _anlagen_vorbereiten(hass, entry, systeme, mem_cache, version)
    except asyncio.CancelledError:
        _nach_abbruch_laden(hass, entry)
        raise
    try:
        await _anlagen_einbinden(
            hass, entry, registry, anlagen, (hub_name, version, begonnen), mem_cache
        )
    except BaseException as fehler:
        try:
            await _einrichtung_zuruecknehmen(hass, entry, anlagen)
        finally:
            # Erst jetzt: Solange das Aufräumen läuft, gilt der Eintrag noch nicht als gescheitert.
            if isinstance(fehler, asyncio.CancelledError):
                _nach_abbruch_laden(hass, entry)
        raise
    nachlesen = partial(_grunddaten_nachlesen, hass, entry, mem_cache)
    # Gemerkt, denn nach gescheitertem Entladen bricht Home Assistant sie beim Löschen nicht selbst ab.
    entry.runtime_data["nachholen"] = ausstehende_nachholen(hass, entry, abgewiesen, nachlesen)
    return True


def _nach_abbruch_laden(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Ein abgebrochenes Laden nachholen; sonst bliebe der Eintrag bis zum Neustart gescheitert.

    Home Assistant bricht ab, wenn der Nutzer die Seite verlässt, während die Einrichtung noch lädt.
    """
    # Auch das Herunterfahren bricht ab, dann gibt es nichts nachzuholen.
    if hass.is_stopping:
        return

    async def _laden(_jetzt) -> None:
        bekannt = hass.config_entries.async_get_entry(entry.entry_id)
        if bekannt and bekannt.state is ConfigEntryState.SETUP_ERROR and not hass.is_stopping:
            # Nach dem Abbruch hat Home Assistant den neuen Eintrag nicht gespeichert; das tut es
            # nur bei einer Änderung.
            titel = bekannt.title
            hass.config_entries.async_update_entry(bekannt, title=f"{titel} ")
            hass.config_entries.async_update_entry(bekannt, title=titel)
            hass.config_entries.async_schedule_reload(entry.entry_id)

    async_call_later(hass, NACH_ABBRUCH_S, _laden)


def _startfehler(aufgabe: asyncio.Task, host: str) -> BaseException | None:
    """Woran Vorbereitung oder erster Abruf scheiterte; was nicht fertig wurde, gilt als Schweigen."""
    if not aufgabe.done() or aufgabe.cancelled():
        return mit_text(ConfigEntryNotReady, "verbinden_zeitueberschreitung", anlage=host)
    return aufgabe.exception()


def _abruffehler(anlage: _Anlage) -> BaseException | None:
    """Woran der erste Abruf scheiterte; genug abgewiesene Anfragen heißen, dass das Passwort nicht stimmt."""
    if anlage.client.auth_errors >= AUTH_FEHLER_GRENZE:
        return mit_text(ConfigEntryAuthFailed, "anmeldung_abgewiesen", anlage=anlage.host)
    return _startfehler(anlage.erstabruf, anlage.host)


def _wichtigster_fehler(fehler: Iterable[BaseException | None]) -> BaseException:
    """Ein abgewiesenes Passwort vor allem anderen: Nur so fragt Home Assistant neu danach."""
    gruende = [f for f in fehler if f is not None]
    return next((f for f in gruende if isinstance(f, ConfigEntryAuthFailed)), gruende[0])


async def _anlagen_vorbereiten(
    hass: HomeAssistant, entry: ConfigEntry, systeme: list[dict], mem_cache: dict, version: str
) -> tuple[list[_Anlage], list[str]]:
    """Alle Anlagen gleichzeitig verbinden und auf ihre ersten Abrufe warten.

    Zurück kommen die, mit denen der Eintrag lädt, und die Adressen der übrigen, die das
    Passwort abwiesen. Antwortet keine, scheitert die Einrichtung.
    """
    aufgaben = {
        system[CONF_HOST]: asyncio.create_task(
            _anlage_vorbereiten(hass, entry, system, mem_cache, version)
        )
        for system in systeme
    }
    vorbereitungen = list(aufgaben.values())
    ersatz: dict[str, _Anlage] = {}
    try:
        geantwortet = await _antworten_abwarten(vorbereitungen)
        await _aufgaben_beenden(vorbereitungen)
        fehler = {host: _startfehler(aufgabe, host) for host, aufgabe in aufgaben.items()}
        anlagen = {host: a.result() for host, a in aufgaben.items() if fehler[host] is None}
        abruffehler = [_abruffehler(anlage) for anlage in anlagen.values()]
        if not geantwortet and all(abruffehler):
            raise _wichtigster_fehler([*fehler.values(), *abruffehler])
        for system in systeme:
            if isinstance(fehler[host := system[CONF_HOST]], ConfigEntryNotReady):
                with suppress(ConfigEntryNotReady):
                    ersatz[host] = await _anlage_vorbereiten(
                        hass, entry, system, mem_cache, version, ersatz=True
                    )
    except BaseException:
        await _aufgaben_beenden(vorbereitungen)
        fertig = [a for a in vorbereitungen if not a.cancelled() and a.exception() is None]
        await _anlagen_schliessen([*(a.result() for a in fertig), *ersatz.values()])
        raise
    anlagen |= ersatz
    _stille_starten(anlagen, fehler)
    abgewiesen = [h for h, grund in fehler.items() if isinstance(grund, ConfigEntryAuthFailed)]
    return [anlagen[host] for host in aufgaben if host in anlagen], abgewiesen


async def _antworten_abwarten(vorbereitungen: Iterable[asyncio.Task]) -> bool:
    """Warten, bis jede Anlage ihren ersten Abruf hinter sich hat; zurück, ob einer gelang.

    Ab der ersten Antwort bekommen die übrigen nur noch `NACHZUEGLER_FRIST`, ohne gespeicherten
    Stand `OHNE_STAND_FRIST`. Laufende Aufgaben bleiben danach stehen.
    """
    ende = monotonic() + EINRICHTUNG_FRIST
    geantwortet: float | None = None
    # Zur Vorbereitung gehört `None`, zum ersten Abruf seine Anlage.
    laufend: dict[asyncio.Task, _Anlage | None] = dict.fromkeys(vorbereitungen)
    while laufend:
        bis = ende
        if geantwortet is not None:
            mit_stand = all(anlage and anlage.restored for anlage in laufend.values())
            bis = min(ende, geantwortet + (NACHZUEGLER_FRIST if mit_stand else OHNE_STAND_FRIST))
        fertig, _ = await asyncio.wait(
            laufend, timeout=max(0.0, bis - monotonic()), return_when=asyncio.FIRST_COMPLETED
        )
        if not fertig:
            break
        for aufgabe in fertig:
            anlage = laufend.pop(aufgabe)
            ursache = aufgabe.exception()
            if ursache is None and anlage is None:
                neue = aufgabe.result()
                laufend[neue.erstabruf] = neue
            elif ursache is None:
                geantwortet = geantwortet or monotonic()
            elif not isinstance(ursache, (ConfigEntryAuthFailed, ConfigEntryNotReady)):
                raise ursache
    return geantwortet is not None


def _stille_starten(anlagen: dict[str, _Anlage], fehler: dict[str, BaseException | None]) -> None:
    """Anlagen ohne erste Antwort mit ihrer Geräteliste beginnen lassen; die ausstehenden nennen."""
    for host, grund in fehler.items():
        if host not in anlagen:
            _LOGGER.warning(
                "%s ist noch nicht eingelesen; der Eintrag lädt ohne sie: %s",
                host,
                grund.__cause__ or grund,
            )
    for host, anlage in anlagen.items():
        if anlage.coordinator.erste_antwort.is_set():
            continue
        # Ein Vorabstand bleibt stehen, bis der volle Abruf ihn ablöst; die Anlage gilt als erreichbar.
        if anlage.coordinator.data:
            continue
        _LOGGER.info("%s antwortet noch nicht und startet ohne Werte", host)
        anlage.coordinator.ohne_antwort_starten()


async def _nachzuegler_abwarten(hass: HomeAssistant, entry: ConfigEntry, anlage: _Anlage) -> None:
    """Den ersten Abruf zu Ende laufen lassen; scheitert er, fragt der Koordinator im Takt weiter."""
    try:
        await anlage.erstabruf
    except (ConfigEntryAuthFailed, ConfigEntryNotReady) as fehler:
        _LOGGER.debug("Erster Abruf von %s gescheitert: %s", anlage.host, fehler.__cause__)
        if isinstance(_abruffehler(anlage), ConfigEntryAuthFailed):
            neu_anmelden(hass, entry, anlage.host)


async def _anlagen_einbinden(
    hass: HomeAssistant,
    entry: ConfigEntry,
    registry: dr.DeviceRegistry,
    anlagen: list[_Anlage],
    kopf: tuple[str, str, float],
    mem_cache: dict,
) -> None:
    """Steuerungen anmelden, Plattformen und Oberflächen einrichten, Vollabzug starten."""
    hub_name, version, begonnen = kopf
    coordinators: dict[str, WindhagerDataUpdateCoordinator] = {}
    nachzuladen: list[_Anlage] = []
    for anlage in anlagen:
        coordinators[anlage.host] = anlage.coordinator
        _steuerung_anmelden(hass, registry, entry, anlage)
        if not anlage.restored or anlage.abgleichen:
            nachzuladen.append(anlage)

    _LOGGER.info(
        "%d Anlage(n) verbunden in %.1f s (%s)",
        sum(c.erste_antwort.is_set() for c in coordinators.values()),
        monotonic() - begonnen,
        ", ".join(f"{c.host}: {c.client.request_count} Anfragen" for c in coordinators.values()),
    )

    hintergrund: list = []
    # Am Konfigurationseintrag, nicht in `hass.data`: Der Eintrag räumt seine
    # Laufzeitdaten selbst ab. In `hass.data` bleibt nur, was mehreren
    # Einträgen gehört (Erkennungsstände, vorgemerkte Abwahl).
    entry.runtime_data = laufzeitdaten_anlegen(
        hass,
        entry,
        hub_name,
        version,
        coordinators,
        hintergrund,
        {anlage.host for anlage in nachzuladen},
        {system[CONF_HOST] for system in systems(entry)} - set(coordinators),
        {anlage.host for anlage in nachzuladen if not anlage.restored},
    )
    hintergrund.extend(
        entry.async_create_background_task(
            hass,
            _nachzuegler_abwarten(hass, entry, anlage),
            name=f"{DOMAIN}_nachzuegler_{anlage.host}",
        )
        for anlage in anlagen
    )
    await _entitaeten_einrichten(hass, entry, registry, coordinators)

    await _oberflaechen_einrichten(hass, entry, version)

    hintergrund.extend(vollabzuege_starten(hass, entry, nachzuladen, mem_cache, version))
    hintergrund.extend(
        entry.async_create_background_task(
            hass,
            software_pruefen(hass, entry, anlage, mem_cache),
            name=f"{DOMAIN}_software_{anlage.host}",
        )
        for anlage in anlagen
        if anlage not in nachzuladen
    )
    strukturpruefung_anschliessen(hass, entry, anlagen, mem_cache, version)


async def _einrichtung_zuruecknehmen(
    hass: HomeAssistant, entry: ConfigEntry, anlagen: list[_Anlage]
) -> None:
    """Nach einem Fehler mitten im Setup aufräumen; Home Assistant ruft dann kein Entladen auf."""
    daten = laufzeitdaten(entry) or {}
    await energy_pilot.eintrag_stoppen(hass, entry)
    await stromtarif_takt.eintrag_stoppen(hass, entry)
    for name, holen in (("Automatik", verwaltung_holen), ("Befund", befund_holen)):
        try:
            await holen(hass).eintrag_stoppen(entry)
        except Exception as fehler:
            _LOGGER.debug("%s ließ sich nicht anhalten: %s", name, fehler)
    if daten.get("plattformen"):
        try:
            await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        except Exception as fehler:
            _LOGGER.debug("Plattformen ließen sich nicht entladen: %s", fehler)
    await _aufgaben_beenden(daten.get("hintergrund", []))
    await _anlagen_schliessen(anlagen)
    entry.runtime_data = None


async def _anlagen_schliessen(anlagen: list[_Anlage]) -> None:
    """Laufende erste Abrufe abbrechen, dann jede Anlage schließen; sonst wartete das auf sie."""
    await _aufgaben_beenden([a.erstabruf for a in anlagen if a.erstabruf is not None])
    for anlage in anlagen:
        await _anlage_schliessen(anlage.coordinator)


async def _anlage_schliessen(coordinator: WindhagerDataUpdateCoordinator) -> None:
    """Den Abruf einstellen und abwarten, die Bewertung sichern, dann die Verbindung schließen."""
    await coordinator.async_shutdown()
    await coordinator.verbindung.async_entladen()
    await coordinator.client.close()


async def _aufgaben_beenden(aufgaben: list[asyncio.Task]) -> None:
    """Hintergrundaufgaben abbrechen und auf sie warten.

    `gather` sammelt ihre Abbrüche und Fehler ein; ein Abbruch der eigenen Aufgabe geht weiter.
    """
    for aufgabe in aufgaben:
        aufgabe.cancel()
    await asyncio.gather(*aufgaben, return_exceptions=True)


def _gemeinsam_gewuenscht(
    hass: HomeAssistant, entry: ConfigEntry | None, schluessel: str, vorgabe: bool
) -> bool:
    """Ob dieser oder ein anderer laufender Eintrag Dashboard oder Panel will.

    Beide gibt es nur einmal; ein Eintrag mit „aus“ nimmt sie keinem anderen weg.
    """
    # Eine Steuerung, die gerade nicht antwortet, will ihre Oberfläche weiter behalten.
    laufend = (
        ConfigEntryState.LOADED,
        ConfigEntryState.SETUP_IN_PROGRESS,
        ConfigEntryState.SETUP_RETRY,
    )
    return any(
        bool((e.options or {}).get(schluessel, vorgabe))
        for e in hass.config_entries.async_entries(DOMAIN)
        if (entry is not None and e.entry_id == entry.entry_id) or e.state in laufend
    )


async def _oberflaechen_einrichten(
    hass: HomeAssistant, entry: ConfigEntry | None, version: str = ""
) -> None:
    """Dashboard und eigene Oberfläche anmelden, solange ein Eintrag sie will, sonst abmelden."""
    if _gemeinsam_gewuenscht(hass, entry, CONF_DASHBOARD, True):
        await async_setup_dashboard(hass)
    else:
        await async_remove_dashboard(hass)

    panel = _gemeinsam_gewuenscht(hass, entry, CONF_PANEL, False)
    if panel and not version:
        # Ohne Fassung bekäme das Panel einen anderen Namen, und offene Seiten würden es neu laden.
        version = str((await async_get_integration(hass, DOMAIN)).version)
    await _oberflaeche_anwenden(hass, panel, version)


async def _oberflaeche_anwenden(hass: HomeAssistant, gewuenscht: bool, version: str = "") -> None:
    """Die eigene Oberfläche an- oder abmelden.

    Erst hier importiert: Sie ist eine Beigabe, und ein Problem mit ihr darf
    nicht die ganze Integration lahmlegen. Fehlt die Datei – etwa weil eine
    Aktualisierung unvollständig kopiert wurde –, laufen Entitäten und
    Dashboard trotzdem weiter.
    """
    try:
        from .panel import async_remove_panel, async_setup_panel
    except ImportError as err:
        _LOGGER.warning("Eigene Oberfläche nicht verfügbar: %s", err)
        return

    if gewuenscht:
        await async_setup_panel(hass, version)
    else:
        await async_remove_panel(hass)


def _abwahl_vor_dem_neuladen(
    hass: HomeAssistant, entry: ConfigEntry, daten: dict, alt: dict, neu: dict
) -> None:
    """Abgewählte und künftig ruhende Kennungen aus den noch geladenen Beschreibungen vormerken."""
    for host, alt_umfang in alt.items():
        coordinator = (daten.get("coordinators") or {}).get(host)
        beschreibungen = list(getattr(getattr(coordinator, "client", None), "devices", None) or [])
        umfang = neu.get(host)
        abwahl_vormerken(hass, entry, abgewaehlte_kennungen(alt_umfang, umfang, beschreibungen))
        ruhe_vormerken(hass, entry, ruhende_kennungen(alt_umfang, umfang, beschreibungen))


def _laufzeit_anwenden(entry: ConfigEntry, daten: dict) -> None:
    """Neue Laufzeit an jedes Budget; der nächste Durchlauf rechnet den Abstand danach."""
    for host, coordinator in (daten.get("coordinators") or {}).items():
        tage = laufzeit_der_anlage(entry, host)
        if coordinator.protokoll is not None:
            coordinator.protokoll.laufzeit_tage = tage
        if host in (daten.get("umfang") or {}):
            daten["umfang"][host]["laufzeit_tage"] = tage


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Nach geänderten Optionen neu laden (anderer Umfang = andere Entitäten).

    Vorher wird festgehalten, ob dabei etwas *abgewählt* wurde: Nur dann darf
    der nächste Ladevorgang die betroffenen Entitäten wirklich entfernen.
    """
    daten = laufzeitdaten(entry) or {}
    untereintraege = untereintraege_abzug(entry)
    if dict(entry.options or {}) == daten.get("optionen") and nur_automatik_untereintrag_geaendert(
        daten.get("untereintraege") or {}, untereintraege
    ):
        daten["untereintraege"] = untereintraege
        await verwaltung_holen(hass).untereintrag_pruefen(entry)
        return
    # Die Laufzeit schreibt jedes Speichern aus; beide Seiten vergleichen ergänzt.
    koordinatoren = daten.get("coordinators") or {}
    vorher = abrufvorgaben_ergaenzen(daten.get("optionen") or {}, koordinatoren)
    jetzt = abrufvorgaben_ergaenzen(dict(entry.options or {}), koordinatoren)
    if vorher == jetzt and dict(entry.options or {}) != daten.get("optionen"):
        daten["optionen"] = deepcopy(dict(entry.options or {}))
        return
    art = aenderungsart(vorher, jetzt)
    # Läuft schon ein Neuladen, liest das Setup die Optionen selbst; ein hier gestarteter Takt bliebe übrig.
    if art != NEULADEN and daten.get("neuladen"):
        return
    if art == STROMTARIF:
        geaendert = stromtarif_takt.nur_stromtarif_geaendert(vorher, jetzt)
        # Schalter oder Preis-Entität: nur der Takt dieser Anlagen beginnt neu, ohne Neuladen.
        daten["optionen"] = deepcopy(dict(entry.options or {}))
        await stromtarif_takt.eintrag_stoppen(hass, entry, geaendert)
        await stromtarif_takt.eintrag_starten(hass, entry)
        return
    if art == ANZEIGE:
        # Das Dashboard wird bei jedem Öffnen neu gebaut, die Oberfläche nicht:
        # Sie trägt einen Abzug aus dem Augenblick der Anmeldung. Ohne
        # Auffrischen zeigte ihr erster Aufbau noch die alte Zeichnung.
        daten["optionen"] = deepcopy(dict(entry.options or {}))
        if _gemeinsam_gewuenscht(hass, entry, CONF_PANEL, False):
            integration = await async_get_integration(hass, DOMAIN)
            await _oberflaeche_anwenden(hass, True, str(integration.version))
        return
    if art == LAGERSENSOR:
        daten["optionen"] = deepcopy(dict(entry.options or {}))
        befund_holen(hass).lagersensoren_neu(entry)
        return
    if art == OBERFLAECHE:
        # Die Oberfläche liest Eco, Comfort und Erklärungen je Aufruf; die Menüansicht schaltet selbst.
        daten["optionen"] = deepcopy(dict(entry.options or {}))
        befund_holen(hass).neu_rechnen(entry)
        return
    if art == LAUFZEIT:
        daten["optionen"] = deepcopy(dict(entry.options or {}))
        _laufzeit_anwenden(entry, daten)
        return
    if art == SPARBESTAND:
        # Eine Wahl ohne Wirkung, etwa „alle an“ beim ersten Mal, nimmt nur das Angebot zurück.
        daten["optionen"] = deepcopy(dict(entry.options or {}))
        sparbestand.hinweise_pflegen(hass, entry, koordinatoren)
        return
    alt = daten.get("umfang") or {}
    neu = {
        system[CONF_HOST]: umfang_der_anlage(hass, entry, system[CONF_HOST])
        for system in systems(entry)
    }
    if alt and umfang_verkleinert(alt, neu):
        _abwahl_vor_dem_neuladen(hass, entry, daten, alt, neu)
    # Mehrere Änderungen in Folge laden einmal neu: Das Setup liest sie erst nach dem Entladen.
    if daten.get("neuladen"):
        return
    daten["neuladen"] = True
    try:
        await hass.config_entries.async_reload(entry.entry_id)
    finally:
        daten.pop("neuladen", None)


async def _ablaeufe_stoppen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Alles anhalten, was von selbst an die Steuerung schreibt oder auswertet."""
    # Zuerst über die noch offene Verbindung: `50/59` in den Grundzustand, dann die Preiskategorie neutral.
    await energy_pilot.eintrag_stoppen(hass, entry)
    await stromtarif_takt.eintrag_stoppen(hass, entry)
    await verwaltung_holen(hass).eintrag_stoppen(entry)
    await befund_holen(hass).eintrag_stoppen(entry)


async def _betrieb_beenden(entry: ConfigEntry) -> None:
    """Den Vollabzug beenden, die Verbindungen schließen und die Laufzeitdaten abräumen."""
    daten = laufzeitdaten(entry) or {}
    # Erst den Vollabzug beenden, dann die Verbindung schließen. Andersherum
    # läuft die Hintergrundaufgabe in eine geschlossene Verbindung und
    # meldet „Connector is closed".
    await _aufgaben_beenden([*daten.get("hintergrund", []), *daten.get("nachholen", [])])
    for coordinator in daten.get("coordinators", {}).values():
        await _anlage_schliessen(coordinator)
    # Die Laufzeitdaten ausdrücklich abräumen. An ihnen hängen der
    # Zeitgeber der Einlese-Meldung und die Geräteliste des Dashboards;
    # bleiben sie stehen, meldet HeatNexus eine Anlage als bereit, die es
    # nicht mehr gibt.
    entry.runtime_data = None


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Einen Konfigurationseintrag entladen."""
    await _ablaeufe_stoppen(hass, entry)
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await _betrieb_beenden(entry)
        # Panel und Dashboard bleiben nur, wenn ein anderer Eintrag sie will.
        await _oberflaechen_einrichten(hass, None)
    elif entry.disabled_by is not None:
        # Deaktiviert startet nichts neu; nur die Plattformen bleiben bis zum Neustart stehen.
        hybridpreis.eintrag_stoppen(entry)
    else:
        # Der Eintrag bleibt geladen; dann läuft auch weiter, was zu ihm gehört.
        await verwaltung_holen(hass).eintrag_starten(entry)
        await befund_holen(hass).eintrag_starten(entry)
        await stromtarif_takt.eintrag_starten(hass, entry)
        await energy_pilot.eintrag_starten(hass, entry)
    return unload_ok


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: ConfigEntry, geraet: dr.DeviceEntry
) -> bool:
    """Das Löschen eines Geräts zulassen, das die Anlage nicht mehr meldet."""
    coordinators = (laufzeitdaten(entry) or {}).get("coordinators") or {}
    if not verwaiste.geraet_entfernbar(hass, entry, coordinators, geraet):
        return False
    verwaiste.hinweis_ohne_geraet(hass, entry, coordinators, geraet)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Gespeicherten Erkennungsstand und Dashboard abräumen."""
    # Ist der Eintrag deaktiviert, lief `async_setup` nicht.
    await kennungen_umstellen(hass)
    # Home Assistant entfernt den Eintrag auch nach gescheitertem Entladen; dann läuft noch alles.
    if laufzeitdaten(entry):
        await _ablaeufe_stoppen(hass, entry)
        hybridpreis.eintrag_stoppen(entry)
        await _betrieb_beenden(entry)
    await verwaltung_holen(hass).eintrag_entfernt(entry)
    await befund_entfernen(hass, entry)
    await stromtarif_takt.entfernen(hass, entry)
    await energy_pilot.entfernen(hass, entry)
    await hybridpreis.entfernen(hass, entry)
    persistent_notification.async_dismiss(hass, meldungs_id(entry))
    verwaiste.hinweis_pflegen(hass, entry, 0)
    adresshinweise_entfernen(hass, entry.entry_id)
    for system in systems(entry):
        await stand_vergessen(hass, entry, system)
        await Store(
            hass, VERBINDUNG_STORE_VERSION, verbindung_store_key(entry.entry_id, system[CONF_HOST])
        ).async_remove()
        await protokoll.entfernen(hass, entry.entry_id, system[CONF_HOST])
    if hass.config_entries.async_entries(DOMAIN):
        # Dashboard und Panel bleiben nur, wenn ein verbliebener Eintrag sie will.
        await _oberflaechen_einrichten(hass, None)
    else:
        await async_remove_dashboard(hass)
        await karte_ressource_entfernen(hass)
        await _oberflaeche_anwenden(hass, False)
