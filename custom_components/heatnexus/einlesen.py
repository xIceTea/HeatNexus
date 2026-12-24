"""Der Vollabzug im Hintergrund und die Meldungen dazu.

`async_setup_entry` liest nur den Kern; hier läuft der Rest, legt den
Erkennungsstand ab und meldet, wenn alle Anlagen durch sind.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from functools import partial
import logging
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import protokoll
from .const import (
    ABRUF_RESERVE,
    AUSSTEHEND_PAUSE,
    AUSSTEHEND_PAUSE_MAX,
    BACKOFF_MAX,
    CONF_LABEL,
    CONF_MELDUNG_EINLESEN,
    DOMAIN,
    ERSTABRUF_TIMEOUT,
    INIT_TIMEOUT,
    SIGNAL_NEUE_ENTITAETEN,
)
from .coordinator import stoerung_melden
from .erkennungsstand import (
    ausstehend,
    laufzeitdaten,
    stumme_teile_melden,
    systems,
    umfang_der_anlage,
)
from .exceptions import InvalidAuth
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
    "Je nach Anlage dauert es 30 bis 120 Sekunden, bis alle Werte da "
    "sind. Es ist nichts zu tun; diese Meldung zeigt danach das Ergebnis."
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
        _einlesen_abgeschlossen(hass, entry, host, vollstaendig)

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
    if ergebnis == EINLESEN_FEHLER:
        _einlesen_abgeschlossen(hass, entry, host, erfolgreich=False)
        return
    vollstaendig = ergebnis == EINLESEN_VOLL
    stumme_teile_melden(hass, entry, host, client.stumme_teile)

    await coordinator.async_refresh()
    async_dispatcher_send(hass, SIGNAL_NEUE_ENTITAETEN.format(entry.entry_id))
    daten = laufzeitdaten(entry)
    if daten:
        abgewaehlte_entitaeten_stilllegen(hass, entry, daten["coordinators"])

    # Die nachgemeldeten Entitäten werden erst angelegt, nachdem dieser Ablauf
    # den Dispatcher verlassen hat – die Erfolgsmeldung wartet das ab, sonst
    # nennt sie eine zu kleine Zahl.
    _meldung_planen(hass, entry, host, vollstaendig)
    # Ein Stand mit Lücken bleibt im Speicher; der nächste Start liest neu ein.
    if not vollstaendig:
        return

    data = client.export_discovery()
    mem_cache[cache_key] = data
    await store.async_save(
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
        }
    )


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


def ausstehende_nachholen(
    hass: HomeAssistant, entry: ConfigEntry, client_bauen: Callable[[dict], Any]
) -> None:
    """Jede ausstehende Steuerung im Hintergrund weiter anfragen; antwortet sie, lädt der Eintrag neu.

    Die Aufgaben gehören dem Eintrag und enden mit ihm. `rediscover` wartet nicht auf sie.
    """
    offen = ausstehend(entry)
    neuladungen = hass.data[DOMAIN].setdefault("_nachgeholt", {})
    for system in systems(entry):
        host = system[CONF_HOST]
        if host not in offen:
            neuladungen.pop((entry.entry_id, host), None)
            continue
        entry.async_create_background_task(
            hass,
            _nachholen(hass, entry, system, client_bauen, neuladungen),
            name=f"{DOMAIN}_nachholen_{host}",
        )


async def _nachholen(
    hass: HomeAssistant,
    entry: ConfigEntry,
    system: dict,
    client_bauen: Callable[[dict], Any],
    neuladungen: dict[tuple[str, str], int],
) -> None:
    """Warten, anfragen und nach der ersten vollen Antwort neu laden.

    `neuladungen` übersteht das Laden: Schweigt die Steuerung danach wieder, beginnt es mit längerer Pause.
    """
    host = system[CONF_HOST]
    bisher = neuladungen.get((entry.entry_id, host), 0)
    pause = min(AUSSTEHEND_PAUSE * 2**bisher, AUSSTEHEND_PAUSE_MAX)
    # Der erste Fehlschlag war das Laden selbst.
    fehlschlaege = 1
    while True:
        await asyncio.sleep(pause)
        if await _antwortet(hass, entry, host, client_bauen(system)):
            break
        fehlschlaege += 1
        if fehlschlaege >= 3:
            grund = woerterbuch(hass)("Sie antwortet nicht mehr.")
            stoerung_melden(hass, entry, host, system.get(CONF_LABEL) or host, grund)
        pause = max(pause, min(pause * 2, BACKOFF_MAX))
    neuladungen[(entry.entry_id, host)] = bisher + 1
    _LOGGER.info("%s antwortet wieder, der Eintrag lädt neu", host)
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def _antwortet(hass: HomeAssistant, entry: ConfigEntry, host: str, client: Any) -> bool:
    """Ob die Steuerung liefert, was das Laden braucht: Grunddaten und einen ersten Abruf.

    Auch eine Abweisung ist eine Antwort; nach dem Passwort fragt Home Assistant erst beim Laden.
    """
    try:
        async with asyncio.timeout(INIT_TIMEOUT + ERSTABRUF_TIMEOUT):
            await client.async_init_basic()
            await client.fetch_all(budget=ERSTABRUF_TIMEOUT - ABRUF_RESERVE)
    except InvalidAuth:
        return True
    except Exception as fehler:
        _LOGGER.debug("%s antwortet noch nicht: %s", host, fehler)
        return False
    finally:
        await protokoll.nachzaehlen(hass, entry.entry_id, host, client)
        await client.close()
    return True
