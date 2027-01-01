"""Energy Pilot in Home Assistant: Merker im Speicher, Ablauf im Hintergrund, Zurückstellen bei Start und Stopp."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import contextlib
from dataclasses import dataclass
from functools import partial
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from . import hinweise, texte
from .client.transport import schreibherkunft
from .const import CONF_LABEL, DOMAIN
from .energy_pilot_lauf import AKTIVIEREN, Abbruch, Umstellung, adresse
from .erkennungsstand import ausstehend, laufzeitdaten, systems
from .speicher import UNLESBAR, sicher_ablegen

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
_DATEN = "energy_pilot"
_STOPP = "energy_pilot_stopp"
HINWEIS = "energy_pilot_gescheitert"
# Herkunft der Schreibvorgänge im Befund; sie zählen dort nicht als Umstellung.
HERKUNFT = "energy_pilot"
# Die Einrichtung merkt hier vor, wo der Energy Pilot nach dem Laden einzuschalten ist.
EINSCHALTEN = "_energy_pilot_einschalten"
# Beim Entladen und beim HA-Stopp so lange versuchen; der Merker hält den Rest bis zum Start.
STOPP_FRIST_S = 20.0
# Der ganze Stopp einer Anlage samt Stromtarif; Home Assistant wartet beim Stopp höchstens 100 s.
STOPP_GRENZE_S = 60.0
# Eine abgebrochene Umstellung läuft nach dem Start nur so lange danach weiter.
FORTSETZEN_S = 3600.0
# Text der Reparaturmeldung je Grund eines Abbruchs.
GRUENDE = {
    "grundzustand": "Die Wärmepumpe stand nicht im Grundzustand.",
    "nicht_erreichbar": "Die Wärmepumpe hat nicht geantwortet.",
    "zeitueberschreitung": (
        "Die Wärmepumpe hat den Einstellmodus nicht innerhalb von 25 Minuten erreicht."
    ),
    "nicht_uebernommen": "Die Wärmepumpe hat den neuen Wert nicht übernommen.",
    "nicht_gespeichert": (
        "Home Assistant konnte nicht speichern. Deshalb wurde die Wärmepumpe nicht umgestellt."
    ),
    "fehler": "Die Wärmepumpe hat einen Schreibvorgang abgelehnt.",
    "abgebrochen": (
        "Die Umstellung wurde beim Neuladen der Integration oder beim Neustart von Home Assistant"
        " unterbrochen."
    ),
    "veraltet": (
        "Die Umstellung wurde vor mehr als einer Stunde unterbrochen und deshalb nicht fortgesetzt."
    ),
}


class EintragsMerker:
    """Alle Merker eines Eintrags in einer Ablage: Kennung der Funktion → Funktionspräfix.

    Daneben `offen`: beim Neuladen oder Neustart abgebrochene Umstellungen mit Anlage, Präfix,
    Ziel und Zeitpunkt.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._ablage: Store[dict[str, Any]] = Store(
            hass, STORE_VERSION, f"{DOMAIN}.energy_pilot_{entry.entry_id}"
        )
        self._sperre = asyncio.Lock()

    async def _laden(self) -> dict[str, Any]:
        daten = await self._ablage.async_load()
        return daten if isinstance(daten, dict) else {}

    async def _aendern(self, teil: str, kennung: str, wert: Any) -> bool:
        """Ob der neue Stand in der Datei steht."""
        async with self._sperre:
            daten = await self._laden()
            eintraege = dict(daten.get(teil) or {})
            if eintraege.get(kennung) == (wert or None):
                return True
            if wert:
                eintraege[kennung] = wert
            else:
                eintraege.pop(kennung, None)
            daten[teil] = eintraege
            daten = {k: v for k, v in daten.items() if v}
            if daten:
                return await sicher_ablegen(self._ablage, daten)
            await self._ablage.async_remove()
            return True

    async def alle(self) -> dict[str, str]:
        merker = (await self._laden()).get("merker")
        return {str(k): str(v) for k, v in (merker or {}).items() if v}

    async def aendern(self, kennung: str, praefix: str | None) -> bool:
        return await self._aendern("merker", kennung, praefix)

    async def offene(self) -> dict[str, dict[str, Any]]:
        """Abgebrochene Umstellungen; ein unvollständiger Eintrag zählt nicht."""
        offen = (await self._laden()).get("offen") or {}
        return {
            str(k): v
            for k, v in offen.items()
            if isinstance(v, dict)
            and v.get("host")
            and v.get("praefix")
            and v.get("ziel") in (0, 1)
        }

    async def offen_aendern(self, kennung: str, eintrag: dict[str, Any] | None) -> bool:
        return await self._aendern("offen", kennung, eintrag)

    async def entfernen(self) -> None:
        await self._ablage.async_remove()


class SpeicherMerker:
    """Merker einer Anlage; die Kennung hängt an der Seriennummer, nicht an der Adresse."""

    def __init__(self, ablage: EintragsMerker, client: Any) -> None:
        self._ablage = ablage
        self._client = client

    def kennung(self, praefix: str) -> str:
        """`<neuronId>-<fctId>` der Funktion, wie in den Kennungen der Entitäten."""
        return self._client._geraetekennung(praefix)

    async def _eigene(self) -> dict[str, str]:
        return {k: p for k, p in (await self._ablage.alle()).items() if self.kennung(p) == k}

    async def setzen(self, praefix: str) -> None:
        # Ohne gespeicherten Merker stellte nach einem Absturz niemand `50/59` zurück.
        if not await self._ablage.aendern(self.kennung(praefix), praefix):
            raise Abbruch("nicht_gespeichert")

    async def loeschen(self) -> None:
        for kennung in await self._eigene():
            await self._ablage.aendern(kennung, None)

    async def lesen(self) -> str | None:
        return next(iter((await self._eigene()).values()), None)


@dataclass
class Steuerung:
    """Ablauf einer Anlage und die Aufgabe, die ihn gerade ausführt."""

    umstellung: Umstellung
    coordinator: Any
    ablage: EintragsMerker
    aufgabe: asyncio.Task | None = None
    praefix: str | None = None
    # Das Ziel des laufenden Ablaufs; `None` beim bloßen Zurückstellen.
    ziel: int | None = None
    # Der Ablauf wartet auf die erste Antwort der Anlage und hat noch nichts geschrieben.
    wartet: bool = False


def steuerung(entry: ConfigEntry | None, host: str) -> Steuerung | None:
    """Der Ablauf einer Anlage, solange der Eintrag geladen ist."""
    daten = laufzeitdaten(entry) if entry is not None else None
    return ((daten or {}).get(_DATEN) or {}).get(host)


def hinweis_kennung(entry: ConfigEntry, host: str) -> str:
    """Kennung der Reparaturmeldung einer Anlage."""
    return hinweise.hinweis_kennung(HINWEIS, host, entry.entry_id)


def einschalten_vormerken(hass: HomeAssistant, kennung: str, je_anlage: dict[str, str]) -> None:
    """Aus der Einrichtung: nach dem Laden des Eintrags `60/5` = 1, je Anlage mit Funktionspräfix."""
    if je_anlage:
        hass.data.setdefault(DOMAIN, {}).setdefault(EINSCHALTEN, {})[kennung] = dict(je_anlage)


async def eintrag_starten(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Je Anlage den Ablauf anlegen; jeder Merker des Eintrags stellt `50/59` sofort zurück."""
    daten = laufzeitdaten(entry)
    if not daten:
        return
    ablage = EintragsMerker(hass, entry)
    je_anlage: dict[str, Steuerung] = daten.setdefault(_DATEN, {})
    for host, coordinator in (daten.get("coordinators") or {}).items():
        if host not in je_anlage:
            merker = SpeicherMerker(ablage, coordinator.client)
            umstellung = Umstellung(coordinator.client, merker, coordinator.async_update_listeners)
            je_anlage[host] = Steuerung(umstellung, coordinator, ablage)
    try:
        offen = await _frische_offene(hass, entry, ablage)
    except UNLESBAR as fehler:
        # Leer beginnen hieße, eine offene Umstellung zu vergessen; die übrige Anlage läuft weiter.
        _LOGGER.error("%s: Energy Pilot ruht, Datei nicht lesbar: %s", entry.title, fehler)
        return
    await _merker_auswerten(hass, entry, ablage, je_anlage, offen)
    await _offene_fortsetzen(hass, entry, ablage, je_anlage, offen)
    _vormerkung_einloesen(hass, entry, je_anlage)
    if je_anlage and _STOPP not in daten:

        async def beim_stopp(_event: Event) -> None:
            daten.pop(_STOPP, None)
            await eintrag_stoppen(hass, entry)

        daten[_STOPP] = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, beim_stopp)


async def _frische_offene(
    hass: HomeAssistant, entry: ConfigEntry, ablage: EintragsMerker
) -> dict[str, dict[str, Any]]:
    """Abgebrochene Umstellungen bis `FORTSETZEN_S` danach; ältere als Reparatur, ohne Schreiben."""
    frisch = {}
    for kennung, eintrag in (await ablage.offene()).items():
        seit = eintrag.get("seit")
        if isinstance(seit, (int, float)) and 0 <= time.time() - seit <= FORTSETZEN_S:
            frisch[kennung] = eintrag
            continue
        _LOGGER.warning("Energy Pilot: abgebrochene Umstellung zu alt, verworfen: %s", kennung)
        _hinweis_setzen(hass, entry, str(eintrag["host"]), Abbruch("veraltet"))
        await ablage.offen_aendern(kennung, None)
    return frisch


async def _merker_auswerten(
    hass: HomeAssistant, entry: ConfigEntry, ablage: EintragsMerker, je_anlage: dict, offen: dict
) -> None:
    """Jeder Merker gehört zu genau einer Anlage; deren Ablauf stellt `50/59` zurück.

    Wartet an derselben Funktion eine abgebrochene Umstellung, folgt sie im selben Ablauf.
    """
    for kennung, praefix in (await ablage.alle()).items():
        host = next(
            (h for h, st in je_anlage.items() if st.umstellung.merker.kennung(praefix) == kennung),
            None,
        )
        if host is None:
            _LOGGER.warning("Offene Umstellung des Energy Pilot ohne geladene Anlage: %s", kennung)
            continue
        st = je_anlage[host]
        if st.aufgabe is not None and not st.aufgabe.done():
            continue
        _LOGGER.info("Grundzustand an %s wird nach einer offenen Umstellung zurückgestellt", host)
        eintrag = offen.pop(kennung, None) or {}
        ziel, seit = eintrag.get("ziel"), eintrag.get("seit")
        _aufgabe(hass, entry, host, praefix, ziel, zurueck_zuerst=ziel is not None, seit=seit)


async def _offene_fortsetzen(
    hass: HomeAssistant, entry: ConfigEntry, ablage: EintragsMerker, je_anlage: dict, offen: dict
) -> None:
    """Eine abgebrochene Umstellung läuft nach dem Start weiter; ohne ihre Anlage als Reparatur.

    Der Eintrag bleibt stehen, bis der Ablauf endet; bricht ihn das nächste Neuladen ab, gilt er weiter.
    """
    for kennung, eintrag in offen.items():
        praefix = str(eintrag["praefix"])
        host = next(
            (h for h, st in je_anlage.items() if st.umstellung.merker.kennung(praefix) == kennung),
            None,
        )
        if host is None and ausstehend(entry):
            # Sie kann zur fehlenden Steuerung gehören; das nächste Laden wertet sie neu aus.
            continue
        if host is None:
            _LOGGER.warning("Abgebrochene Umstellung des Energy Pilot ohne Anlage: %s", kennung)
            _hinweis_setzen(hass, entry, str(eintrag["host"]), Abbruch("abgebrochen"))
            await ablage.offen_aendern(kennung, None)
            continue
        _LOGGER.info("Energy Pilot an %s: abgebrochene Umstellung wird fortgesetzt", host)
        _aufgabe(hass, entry, host, praefix, int(eintrag["ziel"]), seit=eintrag["seit"])


def _vormerkung_einloesen(hass: HomeAssistant, entry: ConfigEntry, je_anlage: dict) -> None:
    """Ein „Ja“ aus der Einrichtung; die Vormerkung fällt erst nach dem Anstoß."""
    vorgemerkt = (hass.data.get(DOMAIN) or {}).get(EINSCHALTEN) or {}
    offen = vorgemerkt.get(entry.unique_id or "") or {}
    for host, praefix in list(offen.items()):
        if (st := je_anlage.get(host)) is None:
            continue
        if not st.coordinator.erste_antwort.is_set() and (st.aufgabe is None or st.aufgabe.done()):
            # Bricht ein Neuladen das Warten ab, gilt das „Ja“ weiter.
            faellt = partial(_vormerkung_faellt, hass, entry, host)
            _aufgabe(hass, entry, host, praefix, 1, begonnen=faellt)
            continue
        try:
            anstossen(hass, entry, host, praefix, 1)
        except Abbruch as abbruch:
            _LOGGER.warning("Energy Pilot an %s nicht eingeschaltet: %s", host, abbruch)
            # Eine fortgesetzte Umstellung hat ein eigenes Ziel; die Vormerkung käme später veraltet.
            if st.ziel is None:
                continue
        _vormerkung_faellt(hass, entry, host)


def _vormerkung_faellt(hass: HomeAssistant, entry: ConfigEntry, host: str) -> None:
    vorgemerkt = (hass.data.get(DOMAIN) or {}).get(EINSCHALTEN) or {}
    offen = vorgemerkt.get(entry.unique_id or "") or {}
    offen.pop(host, None)
    if not offen:
        vorgemerkt.pop(entry.unique_id or "", None)


def anstossen(hass: HomeAssistant, entry: ConfigEntry, host: str, praefix: str, ziel: int) -> None:
    """Den Ablauf im Hintergrund starten; läuft schon einer oder schweigt die Anlage, `Abbruch`."""
    st = steuerung(entry, host)
    if st is None:
        return
    if st.umstellung.laeuft or (st.aufgabe is not None and not st.aufgabe.done()):
        raise Abbruch("laeuft")
    if not st.coordinator.erste_antwort.is_set():
        raise Abbruch("nicht_erreichbar")
    _aufgabe(hass, entry, host, praefix, ziel)


def _aufgabe(
    hass: HomeAssistant,
    entry: ConfigEntry,
    host: str,
    praefix: str,
    ziel: int | None,
    zurueck_zuerst: bool = False,
    seit: float | None = None,
    begonnen: Callable[[], None] | None = None,
) -> None:
    """Den Ablauf starten; `seit` ist der Abbruch einer Umstellung, `begonnen` folgt auf die erste Antwort."""
    st = steuerung(entry, host)
    if st is None:
        return
    st.praefix, st.ziel = praefix, ziel

    async def lauf() -> None:
        # Eine stille Anlage nähme nichts an, und die Umstellung gälte danach als erledigt.
        st.wartet = True
        if ziel is None or zurueck_zuerst:
            st.umstellung.vormerken(praefix)
        await st.coordinator.erste_antwort.wait()
        st.wartet = False
        if begonnen is not None:
            begonnen()
        try:
            with schreibherkunft(HERKUNFT):
                if ziel is None or zurueck_zuerst:
                    await st.umstellung.zurueckstellen(praefix)
                if ziel is not None:
                    if seit is not None and time.time() - seit > FORTSETZEN_S:
                        raise Abbruch("veraltet")
                    await st.umstellung.ausfuehren(praefix, ziel)
                    ir.async_delete_issue(hass, DOMAIN, hinweis_kennung(entry, host))
        except Abbruch as abbruch:
            _LOGGER.warning("Energy Pilot an %s nicht umgestellt: %s", host, abbruch)
            _hinweis_setzen(hass, entry, host, abbruch)
        except Exception:
            _LOGGER.exception("Energy Pilot an %s nicht umgestellt", host)
            _hinweis_setzen(hass, entry, host, Abbruch("fehler"))
        finally:
            # Den neuen Wert sofort lesen; der Takt käme sonst erst später.
            with contextlib.suppress(Exception):
                st.coordinator.nachfassen([adresse(praefix, AKTIVIEREN)], anzahl=1, abstand=0)
        # Nur ein zu Ende gelaufener Ablauf erledigt eine abgebrochene Umstellung.
        if ziel is not None:
            await _offen_erledigt(st, host, praefix)

    st.aufgabe = entry.async_create_background_task(hass, lauf(), f"{DOMAIN} Energy Pilot {host}")


def _hinweis_setzen(hass: HomeAssistant, entry: ConfigEntry, host: str, abbruch: Abbruch) -> None:
    system = next((s for s in systems(entry) if s.get(CONF_HOST) == host), {})
    woerterbuch = texte.woerterbuch_des_eintrags(hass, entry)
    ir.async_create_issue(
        hass,
        DOMAIN,
        hinweis_kennung(entry, host),
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=HINWEIS,
        translation_placeholders={
            "anlage": str(system.get(CONF_LABEL) or host),
            "grund": woerterbuch(GRUENDE.get(abbruch.grund, GRUENDE["fehler"])),
        },
        **hinweise.eintragsbezug(hass, entry.entry_id),
    )


async def eintrag_stoppen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Laufende Abläufe beenden und `50/59` zurückstellen, solange die Verbindung noch offen ist.

    Danach gibt es keinen Ablauf mehr; ein neuer Start legt ihn an und wertet die Merker neu aus.
    """
    daten = laufzeitdaten(entry) or {}
    if abmelden := daten.pop(_STOPP, None):
        abmelden()
    je_anlage: dict[str, Steuerung] = daten.pop(_DATEN, None) or {}
    await asyncio.gather(*(_anhalten(hass, entry, h, st) for h, st in je_anlage.items()))


async def _anhalten(hass: HomeAssistant, entry: ConfigEntry, host: str, st: Steuerung) -> None:
    try:
        async with asyncio.timeout(STOPP_GRENZE_S):
            await _anhalten_in_frist(hass, entry, host, st)
    except TimeoutError:
        _LOGGER.warning(
            "Energy Pilot an %s: Stopp nicht in %s s abgeschlossen", host, STOPP_GRENZE_S
        )
    except UNLESBAR as fehler:
        # Das Entladen stellt danach noch den Stromtarif zurück und hält die Automatik an.
        _LOGGER.error("Energy Pilot an %s: Merker nicht lesbar: %s", host, fehler)


async def _anhalten_in_frist(
    hass: HomeAssistant, entry: ConfigEntry, host: str, st: Steuerung
) -> None:
    # Beim Herunterfahren hat Home Assistant die Aufgabe schon vor dem Stoppereignis abgebrochen.
    if st.aufgabe is not None and (st.aufgabe.cancelled() or not st.aufgabe.done()):
        st.aufgabe.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await st.aufgabe
        # Wer noch wartete, steht samt Merker in der Ablage; der nächste Start beginnt damit von vorn.
        if st.wartet:
            return
        if st.ziel is not None and st.praefix:
            await _offen_merken(hass, entry, host, st)
    gemerkt = await st.umstellung.merker.lesen()
    if (praefix := gemerkt or st.praefix) and (gemerkt or st.umstellung.laeuft):
        with schreibherkunft(HERKUNFT):
            await st.umstellung.zurueckstellen(praefix, STOPP_FRIST_S)


async def _offen_erledigt(st: Steuerung, host: str, praefix: str) -> None:
    try:
        await st.ablage.offen_aendern(st.umstellung.merker.kennung(praefix), None)
    except Exception as fehler:  # der nächste Start versucht es noch einmal
        _LOGGER.warning("Energy Pilot an %s: Vormerkung nicht gelöscht: %s", host, fehler)


async def _offen_merken(hass: HomeAssistant, entry: ConfigEntry, host: str, st: Steuerung) -> None:
    """Ein abgebrochener Ablauf mit Ziel läuft nach dem nächsten Start weiter."""
    praefix = str(st.praefix)
    eintrag = {"host": host, "praefix": praefix, "ziel": st.ziel, "seit": time.time()}
    gemerkt = False
    try:
        gemerkt = await st.ablage.offen_aendern(st.umstellung.merker.kennung(praefix), eintrag)
    except Exception as fehler:
        _LOGGER.warning("Energy Pilot an %s: Umstellung nicht vorgemerkt: %s", host, fehler)
    # Ohne Ablage bleibt nur die Meldung an den Nutzer.
    if not gemerkt:
        _hinweis_setzen(hass, entry, host, Abbruch("abgebrochen"))


async def entfernen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Die Merker und Meldungen eines gelöschten Eintrags; ohne Eintrag stellt niemand mehr zurück."""
    await EintragsMerker(hass, entry).entfernen()
    for system in systems(entry):
        ir.async_delete_issue(hass, DOMAIN, hinweis_kennung(entry, system[CONF_HOST]))
