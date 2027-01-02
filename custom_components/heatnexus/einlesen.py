"""Der Vollabzug im Hintergrund und die Meldungen dazu.

`async_setup_entry` liest nur den Kern; hier läuft der Rest, legt den
Erkennungsstand ab und meldet, wenn alle Anlagen durch sind.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from functools import partial
import logging

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import UNDEFINED
from homeassistant.util import dt as dt_util

from .befund.laufzeit import befund_holen
from .const import (
    AUSSTEHEND_PAUSE,
    BACKOFF_MAX,
    CONF_LABEL,
    CONF_MELDUNG_EINLESEN,
    DOMAIN,
    OID_SOFTWAREVERSION,
    SIGNAL_NEUE_ENTITAETEN,
)
from .coordinator import stoerung_melden
from .entity import modulstand, steuerung_info, steuerung_kennung
from .erkennungsstand import (
    ausstehend,
    laufzeitdaten,
    stumme_teile_melden,
    systems,
    umfang_der_anlage,
)
from .migration import async_entity_ids_umstellen
from .registrierung import geraet_suchen
from .sparbestand import hinweise_pflegen
from .speicher import ablegen, laden_oder_leer
from .stilllegung import abgewaehlte_entitaeten_stilllegen
from .texte import woerterbuch

_LOGGER = logging.getLogger(__name__)


# Sekunden, die die Erfolgsmeldung dem Anlegen der nachgemeldeten Entitäten
# einräumt.
MELDUNG_VERZOEGERUNG = 10

# Wartezeiten (s) vor dem zweiten und dritten Versuch, die Anlage vollständig einzulesen.
VOLLABZUG_PAUSEN = (60, 300)

EINLESEN_VOLL = "voll"
EINLESEN_LUECKEN = "luecken"
EINLESEN_FEHLER = "fehler"
# Gründe eines Laufs mit Lücken; sie gehen nur ins Protokoll.
GRUND_METADATEN = "Metadaten unvollständig"
GRUND_MAGERSCHUTZ = "Magerschutz, der bekannte Stand bleibt"

TEXT_LAEUFT = (
    "**{titel}** wird gerade vollständig eingelesen.\n\n"
    "Bisher angelegt: {anzahl} Entitäten. "
    "Das Einlesen dauert meist bis zu zwei Minuten, bei älteren Steuerungen auch länger. "
    "Es ist nichts zu tun; diese Meldung zeigt danach das Ergebnis."
)
TEXT_FERTIG = (
    "**{titel}** ist vollständig eingelesen: {anzahl} Entitäten.\n\n"
    "Fachparameter der Service- und Werksebene sind bewusst "
    "deaktiviert angelegt; sie lassen sich einzeln einschalten."
)


def _einsetzen(text: str, titel: str, anzahl: int) -> str:
    return text.replace("{titel}", titel).replace("{anzahl}", str(anzahl))


def meldungs_id(entry: ConfigEntry) -> str:
    """Kennung der Einlese-Meldung dieses Eintrags."""
    return f"{DOMAIN}_einlesen_{entry.entry_id}"


def meldung_erwuenscht(optionen) -> bool:
    """Prüfen, ob die Meldungen zum Einlesen erscheinen sollen.

    Beide Meldungen – „liest die Anlage ein" und „ist bereit" – hängen an
    derselben Option und teilen sich eine Kennung: Die zweite *ersetzt* die
    erste. Prüft nur eine von beiden die Option, erscheint die andere aus dem
    Nichts.
    """
    return bool((optionen or {}).get(CONF_MELDUNG_EINLESEN, False))


def _entitaeten_anzahl(hass: HomeAssistant, entry: ConfigEntry) -> int:
    """Wie viele Entitäten dieser Eintrag angelegt hat."""
    return len(er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id))


def einlesen_melden(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Ankündigen, dass die Anlage noch eingelesen wird.

    Eine Anlage liefert ihre Datenpunkte nicht auf einen Schlag: Zuerst
    entsteht der Grundstock, der Rest kommt über den Vollabzug im Hintergrund
    nach. Ohne Hinweis sieht der Nutzer eine Handvoll Entitäten und hält die
    Einrichtung für gescheitert.
    """
    if not meldung_erwuenscht(entry.options):
        return
    uebersetzt = woerterbuch(hass)
    persistent_notification.async_create(
        hass,
        _einsetzen(uebersetzt(TEXT_LAEUFT), entry.title, _entitaeten_anzahl(hass, entry)),
        title=uebersetzt("HeatNexus liest die Anlage ein"),
        notification_id=meldungs_id(entry),
    )


def _einlesen_abgeschlossen(
    hass: HomeAssistant, entry: ConfigEntry, host: str, erfolgreich: bool = True
) -> None:
    """Eine Anlage ist durch; sind alle durch, das Ergebnis melden.

    Ist eine nicht vollständig eingelesen, verschwindet die Meldung, statt Erfolg zu behaupten.
    """
    daten = laufzeitdaten(entry)
    if not isinstance(daten, dict):
        return
    offen = daten.get("einlesen_offen")
    if not isinstance(offen, set):
        return
    offen.discard(host)
    gescheitert = daten.setdefault("einlesen_gescheitert", set())
    if erfolgreich:
        gescheitert.discard(host)
    else:
        gescheitert.add(host)
    if offen or not meldung_erwuenscht(entry.options):
        return
    if daten.get("einlesen_gescheitert") or ausstehend(entry):
        persistent_notification.async_dismiss(hass, meldungs_id(entry))
        return

    uebersetzt = woerterbuch(hass)
    persistent_notification.async_create(
        hass,
        _einsetzen(uebersetzt(TEXT_FERTIG), entry.title, _entitaeten_anzahl(hass, entry)),
        title=uebersetzt("HeatNexus ist bereit"),
        notification_id=meldungs_id(entry),
    )


def _meldung_planen(hass: HomeAssistant, entry: ConfigEntry, host: str, vollstaendig: bool) -> None:
    """Das Ergebnis nach der Verzögerung melden; der Zeitgeber endet mit dem Eintrag."""

    @callback
    def _melden(_jetzt) -> None:
        # Nachgemeldete Entitäten gelten erst danach als fertig benannt; eine spätere eigene ID bleibt.
        async_entity_ids_umstellen(hass, entry)
        _einlesen_abgeschlossen(hass, entry, host, vollstaendig)
        # Nach einem Einlesen mit Lücken kann der Kessel fehlen; die Nachrechnung wartet auf ein vollständiges.
        if vollstaendig:
            befund_holen(hass).eingelesen(entry, host)

    entry.async_on_unload(async_call_later(hass, MELDUNG_VERZOEGERUNG, _melden))


async def vollabzug(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator,
    client,
    store: Store,
    host: str,
    fingerprint: str,
    cache_key: str,
    mem_cache: dict,
    version: str,
    war_im_cache: bool = False,
) -> None:
    """Die Anlage im Hintergrund vollständig einlesen.

    Home Assistant läuft zu diesem Zeitpunkt bereits; die zusätzlich
    gefundenen Entitäten werden anschließend nachgemeldet.

    Mit ``war_im_cache`` ist es kein Ersteinlesen, sondern der Abgleich nach
    einer Aktualisierung: Die Anzeige steht schon, hier kommt nur dazu, was
    die neue Fassung zusätzlich erkennt.
    """
    ergebnis = await _einlesen_mit_wiederholung(client, host, war_im_cache)
    _software_nachziehen(hass, entry, coordinator)
    if ergebnis == EINLESEN_FEHLER:
        _einlesen_abgeschlossen(hass, entry, host, erfolgreich=False)
        return
    vollstaendig = ergebnis == EINLESEN_VOLL
    stumme_teile_melden(hass, entry, host, client.stumme_teile)

    programme_folgen = getattr(client, "programme_folgen", False)
    await coordinator.async_refresh()
    _modulstand_nachziehen(hass, entry, coordinator)
    async_dispatcher_send(hass, SIGNAL_NEUE_ENTITAETEN.format(entry.entry_id))
    daten = laufzeitdaten(entry)
    if daten:
        abgewaehlte_entitaeten_stilllegen(hass, entry, daten["coordinators"])

    # Die nachgemeldeten Entitäten werden erst angelegt, nachdem dieser Ablauf
    # den Dispatcher verlassen hat – die Erfolgsmeldung wartet das ab, sonst
    # nennt sie eine zu kleine Zahl.
    _meldung_planen(hass, entry, host, vollstaendig)
    # Ein Stand mit Lücken bleibt im Speicher; der nächste Start liest neu ein.
    if vollstaendig:
        data = client.export_discovery()
        mem_cache[cache_key] = data
        await ablegen(
            store,
            {
                "version": version,
                "host": host,
                "scope": fingerprint,
                # Der Umfang zusätzlich zum Fingerabdruck: Die Zeichenkette sagt,
                # *dass* sich etwas geändert hat, das Wörterbuch sagt *was*.
                "umfang": umfang_der_anlage(hass, entry, host),
                # Die Sprache steht hier und nicht im Fingerabdruck: Ein Wechsel
                # macht den Stand nicht ungültig, er löst nur den Abgleich aus.
                "sprache": client.sprache,
                "saved": dt_util.utcnow().isoformat(),
                "data": data,
            },
        )
    if programme_folgen:
        await coordinator.async_refresh()


async def _einlesen_mit_wiederholung(client, host: str, erzwingen: bool) -> str:
    """Die Anlage vollständig einlesen, bei Fehler oder Lücken nach einer Pause erneut.

    Zurück kommt `EINLESEN_VOLL`, `EINLESEN_LUECKEN` (gelesen, aber mit Lücken) oder `EINLESEN_FEHLER`.
    """
    ergebnis = EINLESEN_FEHLER
    for versuch, pause in enumerate((*VOLLABZUG_PAUSEN, None), start=1):
        try:
            await client.async_init(erzwingen=erzwingen or versuch > 1)
        except asyncio.CancelledError:
            # Der Eintrag wird gerade entladen – kein Grund für eine Warnung.
            raise
        except Exception as err:
            grund = str(err) or type(err).__name__
        else:
            if not client.erkennung_unvollstaendig:
                return EINLESEN_VOLL
            grund = GRUND_MAGERSCHUTZ if client.magerlauf else GRUND_METADATEN
            ergebnis = EINLESEN_LUECKEN
        if pause is None:
            _LOGGER.warning("%s konnte nicht vollständig eingelesen werden: %s", host, grund)
            return ergebnis
        _LOGGER.info(
            "%s: Einlesen gescheitert (%s), Versuch %d folgt in %d s",
            host,
            grund,
            versuch + 1,
            pause,
        )
        await asyncio.sleep(pause)
    return ergebnis


def vollabzuege_starten(
    hass: HomeAssistant, entry: ConfigEntry, anlagen: list, mem_cache: dict, version: str
) -> list[asyncio.Task]:
    """Den Vollabzug jeder Anlage als Hintergrundaufgabe des Eintrags starten."""
    # Gemeldet wird nur das echte Ersteinlesen, nicht der Abgleich nach einem
    # Update – und auch das nur, wenn der Nutzer es eingeschaltet hat.
    if any(not anlage.restored for anlage in anlagen):
        einlesen_melden(hass, entry)

    async def _nach_der_ersten_antwort(anlage) -> None:
        # Der Abgleich einer stillen Anlage liefe sonst in seine Wiederholungen und gäbe auf.
        await anlage.coordinator.erste_antwort.wait()
        await vollabzug(
            hass,
            entry,
            anlage.coordinator,
            anlage.client,
            anlage.store,
            anlage.host,
            anlage.fingerprint,
            anlage.cache_key,
            mem_cache,
            version,
            anlage.restored,
        )

    return [
        entry.async_create_background_task(
            hass, _nach_der_ersten_antwort(anlage), name=f"{DOMAIN}_vollabzug_{anlage.host}"
        )
        for anlage in anlagen
    ]


def _software_nachziehen(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Modell und Software der Steuerung auf ihre Geräteseite; danach die Hinweise, die daran hängen."""
    registry = dr.async_get(hass)
    if geraet := geraet_suchen(registry, steuerung_kennung(coordinator), entry.entry_id):
        registry.async_update_device(geraet.id, **steuerung_info(coordinator))
    hinweise_pflegen(hass, entry, {coordinator.host: coordinator})


def _modulstand_nachziehen(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Fassungen an Geräten ergänzen, die schon vor dem vollständigen Einlesen angelegt waren.

    Die des Kessels bringt erst ein späterer Abruf; bis dahin sieht jeder Abruf nach.
    """
    registry = dr.async_get(hass)
    offen = {
        kennung
        for beschreibung in (coordinator.data or {}).get("devices", [])
        if (kennung := beschreibung.get("device_id"))
        and str(beschreibung.get("oid")).endswith(f"/{OID_SOFTWAREVERSION}/0")
    }

    @callback
    def _nachsehen() -> None:
        for beschreibung in (coordinator.data or {}).get("devices", []) if offen else ():
            kennung = beschreibung.get("device_id")
            stand = modulstand(coordinator, beschreibung) if kennung in offen else {}
            if "sw_version" not in stand:
                continue
            if geraet := geraet_suchen(registry, kennung, entry.entry_id):
                registry.async_update_device(
                    geraet.id,
                    sw_version=stand["sw_version"],
                    hw_version=stand.get("hw_version", UNDEFINED),
                )
                offen.discard(kennung)

    _nachsehen()
    entry.async_on_unload(coordinator.async_add_listener(_nachsehen))


async def software_pruefen(
    hass: HomeAssistant, entry: ConfigEntry, anlage, mem_cache: dict
) -> None:
    """Einmal je Laden, nach der ersten Antwort: Neue Software gilt auch ohne neues Einlesen.

    In den Erkennungsstand geht nur die Auskunft; sein Datum bleibt.
    """
    await anlage.coordinator.erste_antwort.wait()
    client = anlage.client
    if client.geraeteinfo_gelesen or not await client.geraeteinfo_auffrischen():
        return
    _software_nachziehen(hass, entry, anlage.coordinator)
    neu = {"geraeteinfo": dict(client.geraeteinfo)}
    if data := mem_cache.get(anlage.cache_key):
        mem_cache[anlage.cache_key] = {**data, **neu}
    if gespeichert := await laden_oder_leer(hass, anlage.store):
        await ablegen(anlage.store, {**gespeichert, "data": {**gespeichert["data"], **neu}})


def strukturpruefung_anschliessen(
    hass: HomeAssistant, entry: ConfigEntry, anlagen: list, mem_cache: dict, version: str
) -> None:
    """Jeder Anlage den Vollabzug zuordnen, den ein geänderter Aufbau auslöst."""
    for anlage in anlagen:
        anlage.coordinator.bei_strukturaenderung = partial(
            _nach_strukturaenderung, hass, entry, anlage, mem_cache, version
        )


def _nach_strukturaenderung(
    hass: HomeAssistant, entry: ConfigEntry, anlage, mem_cache: dict, version: str
) -> None:
    """Den Vollabzug einer Anlage mit geändertem Aufbau starten, sofern keiner läuft.

    Er gleicht wie nach einer Aktualisierung ab: Der bekannte Stand bleibt, Neues kommt dazu.
    """
    daten = laufzeitdaten(entry)
    if not daten:
        return
    offen = daten.get("einlesen_offen")
    hintergrund = daten.get("hintergrund")
    if not isinstance(offen, set) or not isinstance(hintergrund, list):
        return
    name = f"{DOMAIN}_vollabzug_{anlage.host}"
    if anlage.host in offen or any(
        not aufgabe.done() and aufgabe.get_name() == name for aufgabe in hintergrund
    ):
        anlage.client.strukturaenderung_zurueckstellen()
        return
    offen.add(anlage.host)
    hintergrund[:] = [aufgabe for aufgabe in hintergrund if not aufgabe.done()]
    hintergrund.extend(
        vollabzuege_starten(hass, entry, [anlage._replace(restored=True)], mem_cache, version)
    )


def neu_anmelden(hass: HomeAssistant, entry: ConfigEntry, host: str) -> None:
    """Nach dem Passwort dieser Steuerung fragen, je Laden einmal; der Eintrag bleibt geladen."""
    # Beim Entladen laufen die Aufgaben noch kurz weiter.
    abgewiesen = (laufzeitdaten(entry) or {}).get("abgewiesen")
    if abgewiesen is not None and host not in abgewiesen:
        abgewiesen.add(host)
        entry.async_start_reauth(hass)


def ausstehende_nachholen(
    hass: HomeAssistant,
    entry: ConfigEntry,
    abgewiesen: Iterable[str],
    nachlesen: Callable[[dict], Awaitable[None]],
) -> list[asyncio.Task]:
    """Jede ausstehende Steuerung im Hintergrund weiter anfragen; antwortet sie, lädt der Eintrag neu.

    Die Aufgaben gehören dem Eintrag und enden mit ihm. `rediscover` wartet nicht auf sie.
    """
    for host in abgewiesen:
        neu_anmelden(hass, entry, host)
    offen = ausstehend(entry)
    return [
        entry.async_create_background_task(
            hass,
            _nachholen(hass, entry, system, nachlesen),
            name=f"{DOMAIN}_nachholen_{system[CONF_HOST]}",
        )
        for system in systems(entry)
        if system[CONF_HOST] in offen
    ]


async def _nachholen(
    hass: HomeAssistant,
    entry: ConfigEntry,
    system: dict,
    nachlesen: Callable[[dict], Awaitable[None]],
) -> None:
    """Warten und anfragen, bis `nachlesen` die Grunddaten hat, dann neu laden.

    Das Laden beginnt mit ihnen; es muss auf eine langsame Steuerung nicht noch einmal warten.
    """
    host = system[CONF_HOST]
    pause = AUSSTEHEND_PAUSE
    # Der erste Fehlschlag war das Laden selbst.
    fehlschlaege = 1
    while True:
        await asyncio.sleep(pause)
        try:
            await nachlesen(system)
        except ConfigEntryAuthFailed:
            neu_anmelden(hass, entry, host)
        except ConfigEntryNotReady as fehler:
            _LOGGER.debug("%s antwortet noch nicht: %s", host, fehler.__cause__ or fehler)
            fehlschlaege += 1
            if fehlschlaege >= 3:
                label = system.get(CONF_LABEL) or host
                stoerung_melden(hass, entry, host, label, fehler.__cause__)
        else:
            break
        pause = min(pause * 2, BACKOFF_MAX)
    _LOGGER.info("%s antwortet wieder, der Eintrag lädt neu", host)
    hass.config_entries.async_schedule_reload(entry.entry_id)
