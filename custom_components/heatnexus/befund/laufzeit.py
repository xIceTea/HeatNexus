"""Befund in Home Assistant: je Anlage alle fünf Minuten sammeln, stündlich verdichten, speichern."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from functools import partial
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, UnitOfTemperature
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .. import strompreis, strompreis_stand, waermequelle
from ..automatik.eingaben import RAUM_BEREICH, raum_messung, raumwert, temperatur, zahl
from ..automatik.seitenleiste import entfernen as meldung_entfernen
from ..automatik.seitenleiste import melden as meldung_setzen
from ..automatik.tagesansicht import hausmodell_stand
from ..automatik.verwaltung import Verwaltung, verwaltung_holen
from ..client.gemeinsam import endliche_zahl
from ..const import (
    CONF_HEIZRAUM,
    DOMAIN,
    POLL_BEFUND,
    QUELLE_ERZEUGER,
    RUECKNAHME_UNGEKLAERT,
    SIGNAL_ZAEHLER_NACHGETRAGEN,
)
from ..erkennungsstand import Umzug, systems
from ..helpers import get_oid_value
from ..registrierung import geraet_suchen
from ..sparbestand import BEFUND, aus_der_anlage, ist_waermeerzeuger
from ..speicher import ablegen, datei_sichern
from ..texte import woerterbuch
from . import (
    abgaslauf,
    aenderungen,
    auswertung,
    brennstoff,
    brennstofflauf,
    entitaetskennung,
    heizkostenlauf,
    kessellauf,
    laufliste,
    meldungszahl,
    messgrundlage,
    momentaufnahme,
    pflegelauf,
    pufferlauf,
    ruecknahme,
    statistik,
    waermepumpelauf,
    wirkung,
    zufuehrung,
)
from .archiv import STUNDE, Archiv
from .lagerbeobachter import Lagerbeobachter

_LOGGER = logging.getLogger(__name__)
TAKT = timedelta(minutes=5)
TAKT_H = TAKT.total_seconds() / 3600
SPEICHERN_S = 60
NACHRECHNEN_TAGE = 400
# Je Teil die Fassung seiner Nachrechnung; eine höhere rechnet nur diesen Teil neu.
NACHRECHNEN = {"stunden": 6, "pflege": 7, "abgas": 5}
# Statistikarten der Stundenreihen von Heizkreis und Kessel; die Spanne zeigt Schalten und Umstellen.
STUNDEN_ARTEN = frozenset({"mean", "state", "min", "max"})
HEIZKREIS = {"at": "/0/0/0", "vl": "/1/2/0", "vi": "/0/2/0", "soll": "/1/1/0"}
# Von diesen Reihen hält eine Stunde auch Minimum und Maximum.
SPANNE = ("vl", "soll")
RESTZEIT = "/2/10/0"
BETRIEBSWAHL = "/3/50/0"
TA_HEIZ = "/3/21/0"
TA_ABSENK = "/3/2/0"
STARTS = "/2/80/0"
BH = "/2/81/0"
LEISTUNG = "/0/9/0"
# Mindestlaufzeit des Kessels, geführt am Puffer derselben Steuerung.
MINDESTLAUFZEIT = "/20/28/0"
# Nennleistung: PuroWIN führt sie unter `39/61`, andere Wärmeerzeuger unter `11/2`.
NENN = ("/39/61/0", "/11/2/0")
KESSEL = {"starts": STARTS, "bh": BH, "leistung": LEISTUNG}
# Gesamtzähler, deren Stände das Archiv je Kessel speichert.
KESSELZAEHLER = {STARTS: "starts", BH: "bh"}
# `2/0` Alarmcode: Tage mit Notbetrieb oder gesperrtem Brenner zählen nicht zur Laufzeit je Start.
ALARMCODE = "/2/0/0"
SCHLUESSEL = f"{DOMAIN}_befund"
# Neue Sammler eines Eintrags; neuer Stand einer Anlage.
SIGNAL_NEU = f"{DOMAIN}_befund_neu_{{}}"
SIGNAL_STAND = f"{DOMAIN}_befund_stand_{{}}"
ARTEN_KREIS = ("waermespeicher", "heizgrenze", "raeume", "naechte", "vorlauf")
# Diese brauchen die Räume oder die Starts der Automatik; ohne Schreibweg gibt es keine.
NUR_MIT_AUTOMATIK = frozenset({"waermespeicher", "raeume", "naechte", "starts"})
ARTEN_KESSEL = ("laufzeit", "starts", "energie")
# Namen wie im Reiter; in der Seitenleiste nennt die Meldung, wozu es einen Hinweis gibt.
TITEL = {
    "waermespeicher": "Wärmespeicher des Hauses",
    "heizgrenze": "Gemessene Heizgrenze",
    "raeume": "Räume am Ziel",
    "naechte": "Nachtabsenkung",
    "vorlauf": "Vorlauf unter Soll",
    "laufzeit": "Brennerläufe",
    "starts": "Starts mit Automatik",
    "energie": "Energie je Heizgradtag",
}
# Zustände der Automatik, in denen sie an der Steuerung etwas verändert hat.
EINGRIFFE = frozenset({"sonnentag", "nur_ww", "heizpause", "abwesend"})
# Der Sensor hinter dem Bild eines Befunds; Heizkreis oder Kessel.
QUELLE = {
    "vorlauf": HEIZKREIS["vi"],
    "laufzeit": BH,
    "energie": LEISTUNG,
    "abgas": abgaslauf.ABGAS,
    "arbeitszahl": waermepumpelauf.TAGESZAEHLER["cop"],
}


def befund_holen(hass: HomeAssistant) -> BefundVerwaltung:
    """Die eine Verwaltung des Befunds."""
    if SCHLUESSEL not in hass.data:
        hass.data[SCHLUESSEL] = BefundVerwaltung(hass)
    return hass.data[SCHLUESSEL]


def speicher(hass: HomeAssistant, entry_id: str, host: str) -> Store:
    """Der Speicher einer Anlage; der Schlüssel trägt Eintrag und Adresse ohne Punkte."""
    return Store(hass, 1, f"{DOMAIN}.befund_{entry_id}_{host.replace('.', '_')}")


async def ruecknahmen_vormerken(hass: HomeAssistant, entry_id: str, host: str, client: Any) -> None:
    """Zähler mit begonnener Rücknahme zurückhalten, bis der Sammler zuhört.

    Der erste Abruf nähme den kleineren Stand sonst als Neubeginn des Zählers.
    """
    try:
        archiv = Archiv.aus_dict(await speicher(hass, entry_id, host).async_load())
    except Exception:  # den unlesbaren Speicher meldet und sichert der Sammler
        _LOGGER.debug("Befund %s: Speicher nicht lesbar", host, exc_info=True)
        return
    client.zurueckgehalten = {a for a in archiv.nachtraege if archiv.begonnene_ruecknahme(a)}


async def eintrag_entfernt(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Die Archive eines gelöschten Eintrags verwerfen."""
    for system in systems(entry):
        await speicher(hass, entry.entry_id, str(system.get(CONF_HOST) or "")).async_remove()


def kessel_mit_startzaehler(coordinator: Any) -> list[str]:
    """Die Kessel mit Brennerstarts `2/80`; nur sie tragen Laufzeit, Starts und Energie.

    Es zählt die Beschreibung, nicht der Wert: Fehlt er in einem Abruf, bleibt der Kessel ein Kessel.
    """
    daten = coordinator.data or {}
    adressen = set(daten.get("oids") or {}) | {
        d.get("oid") or "" for d in daten.get("devices") or []
    }
    return sorted({k[: -len(STARTS)] for k in adressen if k.endswith(STARTS)})


def kessel_mit_alarmcode(coordinator: Any) -> list[str]:
    """Die Kessel, deren Störungen zählen; ein Kessel von Hand beschickt hat keine Brennerstarts."""
    erzeuger = {
        "/".join(d["oid"].split("/")[:4])
        for d in (coordinator.data or {}).get("devices") or []
        if d.get("oid") and ist_waermeerzeuger(coordinator, d)
    }
    return sorted(erzeuger.union(kessel_mit_startzaehler(coordinator)))


def hat_kessel(coordinator: Any) -> bool:
    """Ob an der Steuerung ein eigener Wärmeerzeuger hängt; nach Funktionstyp und Klasse wie im Schaubild."""
    beschreibungen = (coordinator.data or {}).get("devices") or []
    return (
        any(ist_waermeerzeuger(coordinator, d) for d in beschreibungen)
        or bool(kessel_mit_startzaehler(coordinator))
        or erzeugende_quelle(coordinator)
    )


def erzeugende_quelle(coordinator: Any) -> bool:
    """Ob an der Steuerung eine angelegte Wärmequelle hängt, die den Kessel ersetzt."""
    return any(q["art"] in QUELLE_ERZEUGER for q in waermequelle.der_anlage_von(coordinator))


def abruf(coordinator: Any) -> set[str]:
    """Was Heizkreise und Kessel im Takt lesen; auch ohne eingeschaltete Entität, soweit beschrieben."""
    daten = coordinator.data or {}
    beschreibungen = daten.get("devices") or []
    vorhanden = {str(d.get("oid") or "") for d in beschreibungen}
    kreise = {d.get("prefix") for d in beschreibungen if d.get("type") == "climate"}
    je_kreis = (*HEIZKREIS.values(), RESTZEIT, BETRIEBSWAHL)
    adressen = {f"{p}{a}" for p in kreise if p for a in je_kreis}
    for p in kessel_mit_startzaehler(coordinator):
        einstellungen = laufliste.der_baureihe(coordinator, p, "takt").get("einstellungen", ())
        adressen |= {f"{p}{a}" for a in (*KESSEL.values(), *NENN, ALARMCODE, *einstellungen)}
    if getattr(getattr(coordinator, "client", None), "stoerspeicher_vorhanden", None) is False:
        adressen |= {f"{p}{ALARMCODE}" for p in kessel_mit_alarmcode(coordinator)}
    adressen |= {a for a in vorhanden if a.endswith(MINDESTLAUFZEIT)}
    return (adressen & vorhanden) | messgrundlage.abruf(daten)


def abruf_je_teil(coordinator: Any) -> dict[str, set[str]]:
    """Was Befund, Brennstoff und Pflege im Takt lesen, je Teil; abwählbar sind die ersten beiden."""
    return {
        "befund": abruf(coordinator)
        | abgaslauf.abruf(coordinator)
        | waermepumpelauf.abruf(coordinator)
        | pufferlauf.abruf(coordinator),
        "brennstoff": brennstofflauf.abruf(coordinator) | zufuehrung.abruf(coordinator),
        "pflege": pflegelauf.abruf(coordinator),
    }


def kessel_geraet(coordinator: Any, prefix: str) -> str | None:
    """Das Gerät eines Kessels; Sensor-Beschreibungen tragen nur ihre volle Adresse."""
    oid = f"{prefix}{STARTS}"
    geraete = (coordinator.data or {}).get("devices") or []
    return next((d["device_id"] for d in geraete if d.get("oid") == oid), None)


def ohne_automatik(coordinator: Any) -> frozenset[str]:
    """Die Auswertungen, die es an dieser Anlage mangels Automatik nicht geben kann."""
    nur_lesend = getattr(getattr(coordinator, "client", None), "nur_lesend", False)
    return NUR_MIT_AUTOMATIK if nur_lesend else frozenset()


def geraete_der_anlage(
    coordinator: Any, archiv: Any = None
) -> list[tuple[str, str, tuple[str, ...]]]:
    """Je Heizkreis und Kessel: Kennung im Befund, Gerät, Arten der Sensoren."""
    entfaellt = ohne_automatik(coordinator)
    arten_kreis = tuple(a for a in ARTEN_KREIS if a not in entfaellt)
    arten_kessel = tuple(a for a in ARTEN_KESSEL if a not in entfaellt)
    liste = [
        (b["device_id"], b["device_id"], arten_kreis)
        for b in (coordinator.data or {}).get("devices") or []
        if b.get("type") == "climate" and b.get("device_id")
    ]
    for p in kessel_mit_startzaehler(coordinator):
        if (device_id := kessel_geraet(coordinator, p)) is not None:
            liste.append((p, device_id, arten_kessel))
    return liste + abgaslauf.arten(coordinator, archiv) + waermepumpelauf.arten(coordinator)


def kennungen(entry: ConfigEntry, hass: HomeAssistant | None = None) -> dict[str, str]:
    """Kennung -> Domäne aller Befund-Entitäten; ohne sie gälten sie beim Aufräumen als verwaist."""
    coordinators = ((getattr(entry, "runtime_data", None) or {}).get("coordinators")) or {}
    verwaltung = hass.data.get(SCHLUESSEL) if hass is not None else None
    sammler = list(verwaltung.sammler.values()) if verwaltung is not None else []

    def archiv(coordinator: Any) -> Archiv | None:
        return next((s.archiv for s in sammler if s.coordinator is coordinator), None)

    gefunden: dict[str, str] = {}
    for coordinator in coordinators.values():
        gefunden |= _kennungen_der_anlage(coordinator, archiv(coordinator))
    return gefunden


def momentaufnahmen(hass: HomeAssistant, coordinator: Any) -> dict[str, list[dict[str, Any]]]:
    """Die Aufnahmen einer Anlage je Kesselknoten; leer ohne Befund."""
    verwaltung = hass.data.get(SCHLUESSEL)
    sammler = verwaltung.sammler.values() if verwaltung is not None else ()
    archiv = next((s.archiv for s in sammler if s.coordinator is coordinator), None)
    return archiv.momentaufnahmen if archiv is not None else {}


def _kennungen_der_anlage(coordinator: Any, archiv: Any = None) -> dict[str, str]:
    """Kennung -> Domäne der Befund-Entitäten einer Anlage."""
    gefunden = {
        unique_id(device_id, art): "sensor"
        for _, device_id, arten in geraete_der_anlage(coordinator, archiv)
        for art in arten
    }
    gefunden |= pflegelauf.kennungen(coordinator) | brennstofflauf.kennungen(coordinator)
    return gefunden | waermepumpelauf.kennungen(coordinator)


def teilkennungen(coordinator: Any, archiv: Any = None) -> dict[str, set[str]]:
    """Die Kennungen der Befund-Entitäten einer Anlage je Teil: Befund, Brennstoff, Pflege."""
    pflege_ = set(pflegelauf.kennungen(coordinator))
    brennstoff = set(brennstofflauf.kennungen(coordinator))
    alle = set(_kennungen_der_anlage(coordinator, archiv))
    return {"befund": alle - pflege_ - brennstoff, "brennstoff": brennstoff, "pflege": pflege_}


def unique_id(device_id: str, art: str) -> str:
    """Kennung eines Befund-Sensors am Gerät des Heizkreises oder Kessels."""
    return entitaetskennung.befund(device_id, art)


def quelle_entitaet(register: Any, device_id: str, adresse: str) -> str | None:
    """Die Sensor-Entität einer Adresse am Gerät, nach dem Kennungsschema der Integration."""
    return _entitaet(register, device_id, adresse)


def _entitaet(register: Any, device_id: str, adresse: str) -> str | None:
    kennung = f"{device_id}-{adresse.strip('/').replace('/', '-')}"
    return register.async_get_entity_id("sensor", DOMAIN, kennung)


def nachtrag_verbuchen(archiv: Archiv, oid: str, sprung: float) -> bool:
    """Nachtrag oder Rücknahme verschiebt die gespeicherten Stände des Zählers; ob einer betroffen war."""
    for endung, feld in KESSELZAEHLER.items():
        if oid.endswith(endung):
            archiv.kessel_verschieben(oid[: -len(endung)], feld, sprung)
            return True
    for endung in set(brennstoff.ZAEHLER.values()):
        if oid.endswith(endung):
            archiv.brennstoff_verschieben(oid[: -len(endung)], sprung)
            return True
    return False


def _stunde(zeile: dict[str, Any]) -> str:
    start = zeile["start"]
    zeit = dt_util.utc_from_timestamp(start) if isinstance(start, int | float) else start
    return dt_util.as_local(zeit).strftime(STUNDE)


class Sammler:
    """Eine Anlage, also ein Coordinator: Heizkreise und Kessel, ein Archiv, ein Store."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, coordinator: Any, anlage_id: str
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.coordinator = coordinator
        self.anlage_id = anlage_id
        self.archiv = Archiv()
        self.letzter: dict[str, Any] | None = None
        # Für diese Befund-Entitäten ist `letzter` berechnet.
        self._gerechnet_fuer: frozenset[str] | None = None
        # Je Heizkreis die Befunde, deren Hinweis zuletzt in der Seitenleiste stand.
        self._gemeldet: dict[str, frozenset[str]] = {}
        # Die übrigen Sammler desselben Eintrags; die Verwaltung setzt sie.
        self.nachbarn: Any = list
        self._host = str(getattr(coordinator, "host", "") or anlage_id)
        self._store = speicher(hass, entry.entry_id, self._host)
        self._aufgabe: Any = None
        # Seit wann je Kessel Modulation läuft; nur im Speicher, ein Neustart beginnt von vorn.
        self._abgas_lauf: dict[str, dict[str, Any]] = {}
        self._wp_lauf: dict[str, float | None] = {}
        # Adressen, die der Befund selbst zum Lesen angemeldet hat; `beenden` meldet sie ab.
        self._abruf: set[str] = set()
        # Ein unlesbarer Store ohne Kopie bleibt unberührt; der Befund läuft nur im Speicher.
        self._schreibschutz = False
        # Teile des Takts, deren Fehler schon als Warnung im Protokoll steht.
        self._gewarnt: set[str] = set()
        self._umstellungen = messgrundlage.Umstellungen()
        # Je Kessel die laufende Phase; nur im Speicher, ein Neustart beginnt von vorn.
        self._verfolger: dict[str, kessellauf.Verfolger] = {}
        self._beobachter = momentaufnahme.Beobachter()
        # Je Puffer die Temperaturen der letzten halben Stunde; nur im Speicher.
        self._puffer: dict[str, Any] = {}
        # Im Sparbestand abgewählte Teile: Sie melden nichts zum Abruf an, der Befund meldet keinen Hinweis.
        self.aus: frozenset[str] = frozenset()
        self.lagerbeobachter = Lagerbeobachter(self)
        self._zuhoeren_ende: Callable[[], None] | None = None
        self._nachtrag_ende: Callable[[], None] | None = None
        # Laufzeituhr je Nachtrag dieses Laufs, nach seiner Zeit; nach einem Neustart zählt die Wanduhr.
        self._nachtrag_beginn: dict[str, float] = {}

    # --- Speicher -----------------------------------------------------------
    async def laden(self) -> None:
        try:
            self.archiv = Archiv.aus_dict(await self._store.async_load())
            self.nachtraege_ablaufen()
        except Exception:  # ein defekter Befund darf die Einrichtung nicht aufhalten
            _LOGGER.warning(
                "Befund %s: Speicher nicht lesbar, beginne leer", self.anlage_id, exc_info=True
            )
            await self._unlesbar_sichern()
        self.nachrechnen_starten()

    def nachrechnen_starten(self) -> None:
        """Nachrechnen, sobald die Anlage ganz eingelesen ist; vorher fehlen Kessel und Fühler."""
        if self._aufgabe is not None and not self._aufgabe.done():
            return
        client = getattr(self.coordinator, "client", None)
        if self._veraltet() and getattr(client, "_vollstaendig", True):
            self._aufgabe = self.hass.async_create_background_task(
                self.nachrechnen(), f"heatnexus_befund_{self.anlage_id}"
            )

    @property
    def host(self) -> str:
        """Die Adresse der Steuerung, wie sie geladen wurde."""
        return self._host

    def umzug(self, ziel: Store) -> Umzug:
        """Der Umzug des laufenden Archivs; ein unlesbares zieht als Datei um."""
        daten = None if self._schreibschutz else self.archiv.als_dict
        return Umzug(self._store, ziel, daten, partial(setattr, self, "_store"))

    async def _unlesbar_sichern(self) -> None:
        """Wie die Automatik: Die unlesbare Datei bleibt als Kopie, bevor ein Speichern sie ersetzt."""
        try:
            await self.hass.async_add_executor_job(datei_sichern, self._store.path)
        except OSError as fehler:
            _LOGGER.error("Befund %s: Speicher nicht gesichert: %s", self.anlage_id, fehler)
            self._schreibschutz = True

    def speichern(self) -> None:
        if not self._schreibschutz:
            self._store.async_delay_save(self.archiv.als_dict, SPEICHERN_S)

    async def sichern(self) -> None:
        """Sofort speichern: Ein Nachtrag und seine Rücknahme müssen einen Absturz überstehen."""
        if not self._schreibschutz:
            await ablegen(self._store, self.archiv.als_dict())

    async def beenden(self) -> None:
        if self._aufgabe is not None and not self._aufgabe.done():
            self._aufgabe.cancel()
        for ende in (self._zuhoeren_ende, self._nachtrag_ende):
            if ende is not None:
                ende()
        self._zuhoeren_ende = self._nachtrag_ende = None
        self.lagerbeobachter.beenden()
        if abmelden := getattr(self._client(), "unregister_poll_oid", None):
            for oid in self._abruf:
                abmelden(oid, POLL_BEFUND)
        self._abruf = set()
        await self.sichern()

    # --- Quellen ------------------------------------------------------------
    def kreise(self) -> list[dict[str, Any]]:
        """Die Klima-Beschreibungen der Heizkreise dieser Anlage."""
        return [b for c, b in Verwaltung.heizkreise(self.entry) if c is self.coordinator]

    def geraete(self) -> list[tuple[str, str, tuple[str, ...]]]:
        return geraete_der_anlage(self.coordinator, self.archiv)

    def _client(self) -> Any:
        return getattr(self.coordinator, "client", None)

    def _abruf_anmelden(self) -> None:
        """Was die gewählten Teile brauchen, wird gelesen, auch ohne aktive Entität."""
        if (anmelden := getattr(self._client(), "register_poll_oid", None)) is None:
            return
        noetig = {
            oid
            for teil, adressen in abruf_je_teil(self.coordinator).items()
            if teil not in self.aus
            for oid in adressen
        }
        if BEFUND not in self.aus:
            noetig |= strompreis_stand.abruf(self.coordinator, self.entry.options or {})
        for oid in sorted(noetig - self._abruf):
            anmelden(oid, POLL_BEFUND)
            self._abruf.add(oid)

    def _heizraum(self) -> float | None:
        """Die Raumluft am Kessel aus dem gewählten Fühler; ohne Wahl oder Wert `None`."""
        entity_id = (self.entry.options or {}).get(CONF_HEIZRAUM)
        zustand = self.hass.states.get(entity_id) if entity_id else None
        if zustand is None:
            return None
        einheit = zustand.attributes.get("unit_of_measurement")
        grad = zahl(zustand.state)
        if grad is None or einheit not in TemperatureConverter.VALID_UNITS:
            messung = raum_messung(entity_id, zustand.state, zustand.attributes)
            return messung.ist if messung else None
        # Siegert rechnet in °C; ein Fühler in °F oder K wird umgerechnet.
        celsius = TemperatureConverter.convert(grad, einheit, UnitOfTemperature.CELSIUS)
        return temperatur(celsius, RAUM_BEREICH)

    def _wert(self, prefix: str, adresse: str) -> float | None:
        return get_oid_value(self.coordinator, adresse, prefix)

    def _nenn(self, prefix: str) -> float | None:
        return next((w for a in NENN if (w := self._wert(prefix, a))), None)

    def _raeume(self, device_id: str) -> dict[str, list[float | None]]:
        """Ist und Ziel je Raum; ein Fühler ohne eigenes Ziel nimmt das Raumziel der Automatik."""
        konfig = verwaltung_holen(self.hass).konfig(device_id) or {}
        raeume = {}
        for kennung in konfig.get("raeume", []):
            zustand = self.hass.states.get(kennung)
            if zustand is None:
                continue
            messung = raum_messung(kennung, zustand.state, zustand.attributes)
            if messung is not None and not messung.aus:
                ziel = messung.ziel if messung.ziel is not None else konfig.get("raum_ziel")
                raeume[kennung] = [messung.ist, ziel]
        return raeume

    def _anforderung(self, device_id: str) -> dict[str, float]:
        """Wärmeanforderung je Thermostat des Heizkreises in Prozent."""
        konfig = verwaltung_holen(self.hass).konfig(device_id) or {}
        werte = {}
        for kennung in konfig.get("raeume", []):
            if (zustand := self.hass.states.get(kennung)) is None:
                continue
            wert = messgrundlage.anforderung(kennung, zustand.state, zustand.attributes)
            if wert is not None:
                werte[kennung] = wert
        return werte

    def _mindestlaufzeit(self) -> float | None:
        """`20/28` Minimale Laufzeit am Puffer dieser Steuerung, in Minuten."""
        oids = (self.coordinator.data or {}).get("oids") or {}
        adresse = next((a for a in sorted(oids) if a.endswith(MINDESTLAUFZEIT)), None)
        return get_oid_value(self.coordinator, adresse) if adresse else None

    def _umstellungen_vermerken(self, zeit: datetime) -> None:
        daten = self.coordinator.data or {}
        for adresse, wert, quelle, alt in self._umstellungen.pruefen(
            self._client(), daten, time.monotonic(), zeit.date()
        ):
            self.archiv.umstellen(zeit, adresse, wert, quelle, alt)
            if quelle == "anlage":
                aenderungen.ins_logbuch(self.hass, self.entry, self.coordinator, adresse, alt, wert)

    def _automatik_greift(self, device_id: str) -> bool:
        """Ob die Automatik dieses Heizkreises gerade schaltet und etwas verändert hat."""
        laufzeit = verwaltung_holen(self.hass).laufzeiten.get(device_id)
        if laufzeit is None or laufzeit.konfig.get("modus") != "schalten":
            return False
        return str(getattr(laufzeit.zustand, "value", laufzeit.zustand)) in EINGRIFFE

    # --- Sammeln ------------------------------------------------------------
    async def messen(self, jetzt: datetime) -> None:
        """Ein Wert je Heizkreis und Kessel; nach jeder abgeschlossenen Stunde speichern."""
        zeit = dt_util.as_local(jetzt).replace(tzinfo=None)
        lager_neu = self._schritt("lagersensor", self.lagerbeobachter.auswerten, False)
        if not getattr(self.coordinator, "last_update_success", True):
            self._ohne_anlage(zeit)
            if lager_neu:
                self.speichern()
                self.aktualisieren()
            return
        geschlossen = False
        for b in self.kreise():
            p = b.get("prefix", "")
            werte: dict[str, Any] = {n: self._wert(p, a) for n, a in HEIZKREIS.items()}
            werte["eingriff"] = (self._wert(p, RESTZEIT) or 0) > 0
            werte["bw"] = self._wert(p, BETRIEBSWAHL)
            werte["automatik"] = self._automatik_greift(b["device_id"])
            werte["raeume"] = self._raeume(b["device_id"])
            werte["anforderung"] = self._anforderung(b["device_id"])
            # Das Schreiben des letzten Takts; die Umstellungen laufen nach den Heizkreisen.
            werte["eingriffe"] = messgrundlage.eingriffe(self._umstellungen.automatik, p)
            laufzeit = verwaltung_holen(self.hass).laufzeiten.get(b["device_id"])
            werte |= messgrundlage.automatik(laufzeit, dt_util.as_local(jetzt))
            geschlossen |= self.archiv.messen(b["device_id"], zeit, werte)
        for p in kessel_mit_startzaehler(self.coordinator):
            nenn, leistung = self._nenn(p), self._wert(p, LEISTUNG)
            kw = leistung / 100 * nenn if leistung is not None and nenn else None
            zaehler = {"starts": self._wert(p, STARTS), "bh": self._wert(p, BH), "kw": kw}
            zaehler["stoerung"] = kessellauf.haelt_den_brenner_auf(self._wert(p, ALARMCODE))
            geschlossen |= self.archiv.messen_kessel(p, zeit, zaehler)
        self._laeufe_messen()
        self._schritt(
            "kesselzaehler",
            lambda: laufliste.zaehler_messen(
                self.coordinator,
                self.archiv,
                kessel_mit_startzaehler(self.coordinator),
                zeit.date().isoformat(),
            ),
            None,
        )
        self._schritt("umstellung", lambda: self._umstellungen_vermerken(zeit), None)
        software = self._schritt(
            "software",
            lambda: aenderungen.software_vermerken(
                self.hass, self.entry, self.coordinator, self.archiv, zeit
            ),
            False,
        )
        liefernd = hat_kessel(self.coordinator)
        self._puffer = self._schritt(
            "puffer",
            lambda: pufferlauf.messen(self.coordinator, self._puffer, zeit, liefernd),
            self._puffer,
        )
        c, archiv = self.coordinator, self.archiv
        self._schritt("pflege", lambda: pflegelauf.messen(c, archiv, zeit.date()), None)
        gezaehlt = self._quellen_zaehlen(zeit)
        self._schritt("brennstoff", lambda: brennstofflauf.messen(c, archiv, zeit.date()), None)
        self._schritt("abruf", self._abruf_anmelden, None)
        self._abgas_lauf = self._schritt(
            "abgas",
            lambda: abgaslauf.messen(c, archiv, self._abgas_lauf, zeit, self._heizraum()),
            self._abgas_lauf,
        )
        self._wp_lauf = self._schritt(
            "waermepumpe",
            lambda: waermepumpelauf.messen(c, archiv, self._wp_lauf, zeit),
            self._wp_lauf,
        )
        self._schritt("heizkosten", lambda: self._kosten_buchen(jetzt, zeit), None)
        if geschlossen or lager_neu:
            self.archiv.kuerzen(zeit.date())
            self.speichern()
            self.aktualisieren()
        elif gezaehlt or software:
            # Gezählte Laufzeit und ein Softwarewechsel lassen sich nach einem Neustart nicht nachholen.
            self.speichern()

    def stromzaehler(self) -> str | None:
        """Der gewählte Stromzähler der Wärmepumpe dieser Anlage."""
        return heizkostenlauf.zaehler_der_anlage(self.entry.options or {}, self._host)

    def _kosten_buchen(self, jetzt: datetime, zeit: datetime) -> None:
        """Wärme und Kosten je Erzeuger; ohne Strompreis oder Wärmepumpe zählt nichts."""
        optionen = self.entry.options or {}
        preise = strompreis.lesen(self.hass, optionen, jetzt)
        if (
            BEFUND in self.aus
            or preise is None
            or strompreis_stand.anlage_von(self.coordinator) is None
        ):
            # Der alte Stand verfällt; sonst zählte die Pause später auf einen Tag.
            self.archiv.kosten_stand = {}
            return
        zaehler = self.stromzaehler()
        strom = heizkostenlauf.zaehlerstand(self.hass, zaehler)
        heizkostenlauf.messen(self.coordinator, self.archiv, preise.jetzt, strom, zeit, zaehler)

    def _ohne_anlage(self, zeit: datetime) -> None:
        """Antwortet die Anlage nicht, sind ihre Werte alt; gezählt werden nur eigene Wärmequellen."""
        self._abgas_lauf, self._wp_lauf = {}, {}
        if self._quellen_zaehlen(zeit):
            self.speichern()

    def _quellen_zaehlen(self, zeit: datetime) -> bool:
        """Betriebsstunden eigener Wärmequellen bis zur Reinigung; ob sich ein Rest geändert hat."""
        return self._schritt(
            "pflege",
            lambda: pflegelauf.laufzeit_zaehlen(
                self.coordinator, self.archiv, zeit.date(), TAKT_H, self._liefert
            ),
            False,
        )

    def _liefert(self, kennung: str) -> bool:
        """Ob die Wärmelieferung einer Quelle an ist; abgeschaltet oder ohne Wert zählt nicht."""
        entity_id = er.async_get(self.hass).async_get_entity_id("binary_sensor", DOMAIN, kennung)
        zustand = self.hass.states.get(entity_id) if entity_id else None
        return zustand is not None and zustand.state == "on"

    def zuhoeren(self) -> None:
        """Jeden neuen Abruf auf Kesselphase und erledigte Pflege prüfen, nicht erst im Takt."""
        if (anmelden := getattr(self.coordinator, "async_add_listener", None)) is not None:
            self._zuhoeren_ende = anmelden(self._abgerufen)
        self._schritt("lagersensor", self.lagerbeobachter.starten, None)
        self._nachtrag_ende = async_dispatcher_connect(
            self.hass, SIGNAL_ZAEHLER_NACHGETRAGEN, self._nachgetragen
        )
        self._ruecknahmen_uebernehmen()

    @callback
    def _nachgetragen(
        self, coordinator: Any, oid: str, sprung: float, wert: str, kontext: Any, spaet: bool
    ) -> None:
        """Nachtrag oder Rücknahme an dieser Anlage: Stände verschieben, festhalten, ins Logbuch."""
        if coordinator is not self.coordinator:
            return
        if sprung == RUECKNAHME_UNGEKLAERT:
            self.archiv.ruecknahme_beenden(oid, {"verfallen": True})
            self.speichern()
            return
        nachtrag_verbuchen(self.archiv, oid, sprung)
        vorher = round(float(wert) - sprung, 6)
        zeit, benutzer = dt_util.utcnow().isoformat(), getattr(kontext, "user_id", None)
        if sprung > 0:
            # Hat der Zähler vor diesem Nachtrag neu begonnen, gelten die älteren nicht mehr.
            self.zaehlerstand_merken(oid, vorher)
            neu = {"zeit": zeit, "benutzer": benutzer, "vorher": vorher, "sprung": sprung}
            neu["kennung"] = self._zaehlerkennung(oid)
            # Spät gemeldet kann der Sprung auch echt gezählt sein; abziehen ließe er sich nicht sicher.
            zu = spaet or not ruecknahme.gross_genug(oid, sprung)
            self._nachtrag_beginn[zeit] = time.monotonic()
            self.archiv.nachtrag_merken(oid, neu | ({"verfallen": True} if zu else {}))
        else:
            self.archiv.ruecknahme_beenden(oid, {"zurueck": zeit, "zurueck_benutzer": benutzer})
        self.archiv.zaehlerstaende[oid] = float(wert)
        self.hass.async_create_task(self.sichern(), f"heatnexus_nachtrag_{self.anlage_id}")
        aenderungen.nachtrag_ins_logbuch(
            self.hass, self.entry, coordinator, oid, (vorher, wert), sprung < 0, kontext
        )

    def nachtraege_ablaufen(self) -> None:
        """Nachträge schließen, deren Betrag die Anlage inzwischen selbst gezählt haben könnte."""
        if self.archiv.nachtraege_schliessen(
            lambda adresse, n: ruecknahme.abgelaufen(
                adresse, n, self._nachtrag_beginn.get(n["zeit"])
            )
        ):
            self.speichern()

    def _zaehlerkennung(self, adresse: str) -> str | None:
        return aenderungen.zaehlerbeschreibung(self.coordinator, adresse).get("id")

    def zaehlerstand_merken(self, adresse: str, stand: float | None) -> None:
        """Zählt er neu, an einem anderen Gerät oder mehr als möglich, verfallen offene Nachträge."""
        if (offen := self.archiv.offener_nachtrag(adresse)) is None:
            return
        beginn = self._nachtrag_beginn.get(offen["zeit"])
        hoechstens = ruecknahme.hoechstens(adresse, offen, beginn)
        kennung = self._zaehlerkennung(adresse)
        if self.archiv.zaehler_fortschreiben(adresse, stand, kennung, hoechstens):
            self.speichern()

    def _zaehlerstaende_merken(self) -> None:
        """Was Anzeige und Bestand gleich melden; während eines Nachtrags weichen sie kurz ab."""
        werte = (self.coordinator.data or {}).get("oids") or {}
        for adresse in self.archiv.nachtraege:
            stand = endliche_zahl(werte.get(adresse))
            if stand is not None and self._client().gemeldet(adresse, werte[adresse]):
                self.zaehlerstand_merken(adresse, stand)

    def _ruecknahmen_uebernehmen(self) -> None:
        """Vor dem Neustart begonnene Rücknahmen prüft der Client weiter."""
        for adresse in self.archiv.nachtraege:
            self.zaehlerstand_merken(adresse, None)
            if (nachtrag := self.archiv.begonnene_ruecknahme(adresse)) is None:
                continue
            b = nachtrag["begonnen"]
            zeit = dt_util.parse_datetime(str(b.get("zeit")))
            alter = max((dt_util.utcnow() - zeit).total_seconds(), 0) if zeit else 0
            self._client().ruecknahme_uebernehmen(
                adresse, b["stand"], b["ziel"], alter, Context(user_id=b.get("benutzer"))
            )
        if (client := self._client()) is not None:
            client.zurueckgehalten = set()

    async def ruecknahme_beginnen(
        self, adresse: str, stand: float, ziel: float, benutzer: str | None
    ) -> bool:
        """Den Beginn sichern, bevor geschrieben wird: Nach einem Absturz zöge ein zweiter Versuch doppelt ab."""
        nachtrag = self.archiv.offener_nachtrag(adresse)
        if nachtrag is None:
            return False
        zeit = dt_util.utcnow().isoformat()
        nachtrag["begonnen"] = {"zeit": zeit, "stand": stand, "ziel": ziel, "benutzer": benutzer}
        gesichert = False
        try:
            await self.sichern()
            # Einen Schreibfehler meldet `ablegen` nur im Protokoll; ein eigener Store liest die Datei.
            datei: Store = Store(self.hass, self._store.version, self._store.key)
            abgelegt = ((await datei.async_load()) or {}).get("nachtraege") or {}
            gesichert = abgelegt.get(adresse) == self.archiv.nachtraege[adresse]
        except Exception:  # ohne gesicherten Beginn wird nicht geschrieben
            _LOGGER.warning("Befund %s: Rücknahme nicht gesichert", self.anlage_id, exc_info=True)
        finally:
            # Auch nach einem Abbruch: Bis hierher ist nichts an die Anlage gegangen.
            if not gesichert:
                self.archiv.ruecknahme_beenden(adresse)
                self.speichern()
        return gesichert

    @callback
    def _abgerufen(self) -> None:
        """Zündung und Ausbrand dauern Minuten; der Takt des Befunds wäre dafür zu grob."""
        self._laeufe_messen()
        self._pflege_pruefen()
        self._meldungen_zaehlen()
        self._schritt("nachtraege", self._zaehlerstaende_merken, None)

    def _meldungen_zaehlen(self) -> None:
        """Neue Störungen sofort merken; bis zum nächsten Takt könnte der Eintrag gelöscht sein."""
        c, zeit = self.coordinator, dt_util.now().replace(tzinfo=None)
        kessel = kessel_mit_alarmcode(c)
        if self._schritt(
            "meldungen", lambda: meldungszahl.messen(c, self.archiv, kessel, zeit), False
        ):
            self.speichern()
        if self._schritt(
            "momentaufnahme",
            lambda: momentaufnahme.messen(c, self.archiv, self._beobachter, zeit),
            False,
        ):
            self.speichern()

    def _laeufe_messen(self) -> None:
        """Die Phase jedes Kessels fortschreiben; neu ist sie nur mit einem neuen Abruf."""
        c = self.coordinator
        self._schritt(
            "laufliste",
            lambda: laufliste.messen(
                c,
                self.archiv,
                self._verfolger,
                kessel_mit_startzaehler(c),
                self._mindestlaufzeit(),
            ),
            None,
        )

    @callback
    def _pflege_pruefen(self) -> None:
        """Springt ein Restzähler wie nach einer Quittung, gilt die Pflege sofort als erledigt."""
        c, archiv = self.coordinator, self.archiv
        if not self._schritt("pflege", lambda: pflegelauf.erledigt(c, archiv), False):
            return
        self.pflege_messen()

    @callback
    def pflege_messen(self) -> None:
        """Die gelesenen Restwerte außer der Reihe übernehmen; gezählt wird dabei keine Laufzeit."""
        if not getattr(self.coordinator, "last_update_success", True):
            return
        c, archiv = self.coordinator, self.archiv
        self._schritt("pflege", lambda: pflegelauf.messen(c, archiv, dt_util.now().date()), None)
        self.speichern()
        self.aktualisieren()

    def _schritt[T](self, art: str, schritt: Callable[[], T], sonst: T) -> T:
        """Ein Teil des Takts; scheitert er, laufen die übrigen weiter, gewarnt wird einmal je Teil."""
        try:
            return schritt()
        except Exception:  # der Befund ist eine Zugabe; ein Teil hält die Stunde nicht auf
            stufe = logging.DEBUG if art in self._gewarnt else logging.WARNING
            self._gewarnt.add(art)
            _LOGGER.log(stufe, "Befund %s: %s fehlgeschlagen", self.anlage_id, art, exc_info=True)
            return sonst

    # --- Nachrechnen ----------------------------------------------------------
    def _reihen(self) -> dict[tuple[str, str], dict[str, str]]:
        """Je Heizkreis und Kessel die Entitäten, deren Langzeitstatistik nachgetragen wird."""
        register = er.async_get(self.hass)
        reihen: dict[tuple[str, str], dict[str, str]] = {}
        for b in self.kreise():
            felder = {n: _entitaet(register, b["device_id"], a) for n, a in HEIZKREIS.items()}
            reihen[("hk", b["device_id"])] = {n: e for n, e in felder.items() if e}
        for p in kessel_mit_startzaehler(self.coordinator):
            if device_id := kessel_geraet(self.coordinator, p):
                felder = {n: _entitaet(register, device_id, a) for n, a in KESSEL.items()}
                reihen[("k", p)] = {n: e for n, e in felder.items() if e}
        return reihen

    async def _statistik(self, ids: set[str], arten: set[str]) -> dict[str, list[dict[str, Any]]]:
        return await statistik.lesen(self.hass, ids, arten, NACHRECHNEN_TAGE)

    def _stunden_aus(
        self, art: str, felder: dict[str, str], statistik: dict[str, list[dict[str, Any]]]
    ) -> dict[str, dict[str, Any]]:
        stunden: dict[str, dict[str, Any]] = {}
        for name, entity_id in felder.items():
            for zeile in statistik.get(entity_id, []):
                wert = zeile.get("mean") if zeile.get("mean") is not None else zeile.get("state")
                stunde = stunden.setdefault(_stunde(zeile), {})
                stunde[name] = wert
                if art == "hk" and name in SPANNE:
                    stunde |= {f"{name}_min": zeile.get("min"), f"{name}_max": zeile.get("max")}
        if art == "hk":
            for stunde in stunden.values():
                stunde |= {"eingriff": False, "raeume": {}}
        return stunden

    def _kessel_stunden(self, prefix: str, stunden: dict[str, dict[str, Any]]) -> None:
        nenn = self._nenn(prefix)
        for stunde in stunden.values():
            leistung = stunde.pop("leistung", None)
            stunde["kwh"] = leistung / 100 * nenn if leistung is not None and nenn else None

    def _veraltet(self) -> list[str]:
        """Die Teile, deren Nachrechnung älter ist als ihre aktuelle Fassung."""
        stand = self.archiv.nachgerechnet
        return [teil for teil, fassung in NACHRECHNEN.items() if stand.get(teil, 0) < fassung]

    async def nachrechnen(self) -> int:
        """Vergangene Stunden aus der Langzeitstatistik; vorhandene bleiben, Räume füllen sich live."""
        if "recorder" not in self.hass.config.components:
            return 0
        teile = self._veraltet()
        register = er.async_get(self.hass)

        def entitaet_von(device_id: str, adresse: str) -> str | None:
            return _entitaet(register, device_id, adresse)

        reihen = self._reihen() if "stunden" in teile else {}
        pflege = (
            pflegelauf.offen(self.coordinator, self.archiv, entitaet_von)
            if "pflege" in teile
            else []
        )
        abgas = abgaslauf.reihen_von(self.coordinator, entitaet_von) if "abgas" in teile else {}
        ids = {e for felder in (*reihen.values(), *abgas.values()) for e in felder.values()}
        ids |= {e for _, e in pflege if e}
        arten = STUNDEN_ARTEN | (abgaslauf.ARTEN if abgas else frozenset())
        zeilen = await self._statistik(ids, set(arten)) if ids else {}
        neu = self._stunden_eintragen(reihen, zeilen)
        neu += pflegelauf.eintragen(pflege, self.archiv, zeilen, _stunde)
        neu += abgaslauf.eintragen(
            abgas, self.archiv, zeilen, _stunde, dt_util.now().date().isoformat()
        )
        self.archiv.nachgerechnet = self.archiv.nachgerechnet | {t: NACHRECHNEN[t] for t in teile}
        self.archiv.kuerzen(dt_util.now().date())
        self.speichern()
        self.aktualisieren()
        return neu

    def _stunden_eintragen(
        self,
        reihen: dict[tuple[str, str], dict[str, str]],
        statistik: dict[str, list[dict[str, Any]]],
    ) -> int:
        neu = 0
        for (art, kennung), felder in reihen.items():
            stunden = self._stunden_aus(art, felder, statistik)
            if art == "hk":
                neu += self.archiv.nachtragen(kennung, stunden)
            else:
                self._kessel_stunden(kennung, stunden)
                neu += self.archiv.nachtragen_kessel(kennung, stunden)
        return neu

    # --- Auswerten ------------------------------------------------------------
    def _kreis(self, b: dict[str, Any]) -> auswertung.Kreis:
        verwaltung = verwaltung_holen(self.hass)
        p, device_id = b.get("prefix", ""), b["device_id"]
        konfig = verwaltung.konfig(device_id) or {}
        laufzeit = verwaltung.laufzeiten.get(device_id)
        ist = [paar[0] for paar in self._raeume(device_id).values()]
        return auswertung.Kreis(
            kennung=device_id,
            name=b.get("device_name") or device_id,
            raeume=list(konfig.get("raeume", [])),
            modell=hausmodell_stand(laufzeit) if laufzeit is not None else None,
            raum=raumwert(ist, konfig.get("raum_art", "mittel")) if ist else None,
            ta_heiz=self._wert(p, TA_HEIZ),
            ta_absenk=self._wert(p, TA_ABSENK),
            ta_heiz_seit=self.archiv.zuletzt_umgestellt(f"{p}{TA_HEIZ}"),
        )

    def _kessel(self, prefix: str) -> auswertung.Kessel:
        starts, bh = self._wert(prefix, STARTS), self._wert(prefix, BH)
        takt = laufliste.der_baureihe(self.coordinator, prefix, "takt")
        lauf = laufliste.der_baureihe(self.coordinator, prefix, "lauf")
        mindest = lauf.get("mindesttemperatur", {}).values()
        return auswertung.Kessel(
            kennung=prefix,
            name=getattr(self.coordinator, "label", "") or prefix,
            nennleistung=self._nenn(prefix),
            zaehler=(starts, bh) if starts and bh else None,
            taktgrenze_h=takt.get("grenze_h"),
            mindest_c=lauf.get("kessel_mindest_c"),
            einstellungen=self._einstellungen(prefix, takt) if takt else (),
            mindesttemperatur=self._beschrieben(
                [
                    f"{prefix}{a}"
                    for a in mindest
                    if messgrundlage.im_abruf(self.coordinator, prefix, a)
                ]
            ),
            zaehlernamen=laufliste.zaehlernamen(self.coordinator, prefix),
            laeuft=laufliste.laufender(self.coordinator, self.archiv, prefix),
        )

    def _einstellungen(
        self, prefix: str, takt: dict[str, Any]
    ) -> tuple[tuple[str, float, str], ...]:
        """Gelesene Einstellungen zum Takt mit Namen und Einheit der Erkennung; ohne Wert entfällt eine."""
        oids = (self.coordinator.data or {}).get("oids") or {}
        eigene = f"{prefix}{MINDESTLAUFZEIT}"
        mindest = (
            [eigene]
            if eigene in oids
            else [a for a in sorted(oids) if a.endswith(MINDESTLAUFZEIT)][:1]
        )
        return self._beschrieben(
            [*mindest, *(f"{prefix}{a}" for a in takt.get("einstellungen", ()))]
        )

    def _beschrieben(self, adressen: list[str]) -> tuple[tuple[str, float, str], ...]:
        """Gelesene Adressen als `(Name, Wert, Einheit)`."""
        beschrieben = {d.get("oid"): d for d in (self.coordinator.data or {}).get("devices") or []}
        gelesen = []
        for adresse in adressen:
            d, wert = beschrieben.get(adresse), get_oid_value(self.coordinator, adresse)
            if d and d.get("name") and wert is not None:
                gelesen.append((d["name"], wert, d.get("unit") or ""))
        return tuple(gelesen)

    def heiztage(self) -> dict[str, bool]:
        kennungen = [b["device_id"] for b in self.kreise()]
        return auswertung.heiztage(self.archiv, kennungen)

    def aussentage(self) -> dict[str, float]:
        return auswertung.aussentage(self.archiv, [b["device_id"] for b in self.kreise()])

    def wirkungstage(self) -> dict[str, dict[str, Any]]:
        return auswertung.wirkungstage(self.archiv, [b["device_id"] for b in self.kreise()])

    def messung(self) -> bool:
        """Ob an einem Heizkreis dieser Anlage die Messung der Wirkung eingeschaltet ist."""
        verwaltung = verwaltung_holen(self.hass)
        return any((verwaltung.konfig(b["device_id"]) or {}).get("messung") for b in self.kreise())

    def _versorgte_heiztage(self) -> dict[str, bool]:
        """Heiztage der Anlagen ohne eigenen Kessel; ihre Wärme kommt aus diesem."""
        versorgt: dict[str, bool] = {}
        for nachbar in self.nachbarn():
            if hat_kessel(nachbar.coordinator):
                continue
            for datum, geheizt in nachbar.heiztage().items():
                versorgt[datum] = versorgt.get(datum, False) or geheizt
        return versorgt

    def _versorgte_at(self) -> dict[str, float]:
        """Tagesmittel außen der Anlagen ohne eigenen Kessel; je Tag das kälteste."""
        versorgt: dict[str, float] = {}
        for nachbar in self.nachbarn():
            if hat_kessel(nachbar.coordinator):
                continue
            for datum, at in nachbar.aussentage().items():
                versorgt[datum] = min(at, versorgt.get(datum, at))
        return versorgt

    def kontext(self) -> auswertung.Kontext:
        kessel = [self._kessel(p) for p in kessel_mit_startzaehler(self.coordinator)]
        eigener = hat_kessel(self.coordinator)
        kreise = [self._kreis(b) for b in self.kreise()]
        land = getattr(self.hass.config, "country", None)
        versorgt = self._versorgte_heiztage() if kessel else {}
        return auswertung.Kontext(
            land,
            kreise,
            kessel,
            waermequelle_extern=not eigener,
            versorgte_heiztage=versorgt,
            versorgte_wirkung=self._versorgte_wirkung() if kessel else {},
            messung=bool(kessel) and self._messung_versorgt(),
            versorgte_at=self._versorgte_at() if kessel else {},
            pflege=pflegelauf.geraete(self.coordinator),
            abgas=abgaslauf.geraete(self.coordinator, self.archiv),
            brennstoff=brennstofflauf.geraete(self.coordinator, self.archiv),
            waermepumpe=waermepumpelauf.geraete(self.coordinator, self.archiv),
            puffer=pufferlauf.geraete(self.coordinator, self._puffer, eigener),
            heute=dt_util.now().date(),
        )

    def _messung_versorgt(self) -> bool:
        """Ob an einem Heizkreis dieser oder einer mitgeheizten Anlage die Messung läuft."""
        mitgeheizt = (n for n in self.nachbarn() if not hat_kessel(n.coordinator))
        return self.messung() or any(n.messung() for n in mitgeheizt)

    def _versorgte_wirkung(self) -> dict[str, dict[str, Any]]:
        """Tage der Anlagen ohne eigenen Kessel, die dieser mitheizt, für die Wirkung der Automatik."""
        return wirkung.zusammenfuehren(
            *(n.wirkungstage() for n in self.nachbarn() if not hat_kessel(n.coordinator))
        )

    def stand(self, kontext: auswertung.Kontext | None = None) -> dict[str, Any]:
        kontext = kontext or self.kontext()
        ergebnis = auswertung.anlage(self.archiv, kontext)
        entfaellt = ohne_automatik(self.coordinator)
        if kontext.messung or kontext.versorgte_wirkung:
            # Der Kessel heizt eine Anlage mit, an der es die Automatik gibt.
            entfaellt -= {"starts"}
        for abschnitt in ergebnis["abschnitte"] if entfaellt else ():
            abschnitt["befunde"] = [b for b in abschnitt["befunde"] if b["art"] not in entfaellt]
        return ergebnis | {"anlage": self.anlage_id, "stand": dt_util.now().isoformat()}

    def aktualisieren(self) -> None:
        """Den Stand für die Sensoren neu rechnen; sie lesen ihn über das Signal."""
        try:
            self.letzter = self.stand()
        except Exception:  # die Sensoren behalten den letzten Stand
            _LOGGER.debug("Befund %s: Auswertung fehlgeschlagen", self.anlage_id, exc_info=True)
            return
        self._gerechnet_fuer = self._entitaeten()
        async_dispatcher_send(self.hass, SIGNAL_STAND.format(self.anlage_id))

    def nachziehen(self) -> None:
        """Rechnet neu, wenn die Anlage seit dem letzten Stand andere Befund-Entitäten hat.

        Ein später erkanntes Gerät fehlt sonst im Stand, bis die nächste Stunde schließt.
        """
        jetzt = self._entitaeten()
        if jetzt is not None and jetzt != self._gerechnet_fuer:
            self.aktualisieren()

    def _entitaeten(self) -> frozenset[str] | None:
        """Die Kennungen der Befund-Entitäten; None, wenn sie sich nicht ermitteln lassen."""
        try:
            return frozenset(_kennungen_der_anlage(self.coordinator, self.archiv))
        except Exception:  # das Anlegen der Entitäten darf daran nicht scheitern
            _LOGGER.debug("Befund %s: Kennungen nicht ermittelbar", self.anlage_id, exc_info=True)
            return None

    def melden(self) -> None:
        """Hinweise je Heizkreis in die Seitenleiste, wenn er es will; nur bei geänderten Hinweisen."""
        verwaltung = verwaltung_holen(self.hass)
        for b in self.kreise():
            device_id = b["device_id"]
            konfig = verwaltung.konfig(device_id) or {}
            hinweise = (
                frozenset(
                    x["art"]
                    for a in (self.letzter or {}).get("abschnitte", [])
                    if a["kennung"] == device_id
                    for x in a["befunde"]
                    if x["status"] == "hinweis"
                )
                if konfig.get("befund_melden") and BEFUND not in self.aus
                else frozenset()
            )
            if hinweise == self._gemeldet.get(device_id, frozenset()):
                continue
            self._gemeldet[device_id] = hinweise
            if not hinweise:
                meldung_entfernen(self.hass, "befund", device_id)
                continue
            w = woerterbuch(self.hass)
            namen = ", ".join(w(TITEL[art]) for art in sorted(hinweise))
            name = b.get("device_name") or device_id
            text = w("{name}: Die Auswertung meldet einen Hinweis zu {befunde}.").replace(
                "{name}", name
            )
            meldung_setzen(
                self.hass,
                "befund",
                device_id,
                w("Auswertung"),
                text.replace("{befunde}", namen),
                w("Zur Auswertung"),
            )

    def befund(self, kennung: str, art: str) -> dict[str, Any] | None:
        """Haus und Heizkreis tragen dieselbe Kennung; gesucht wird über beide Abschnitte."""
        abschnitte = (self.letzter or {}).get("abschnitte", [])
        befunde = (b for a in abschnitte if a["kennung"] == kennung for b in a["befunde"])
        return next((b for b in befunde if b["art"] == art), None)


class BefundVerwaltung:
    """Alle Sammler; ein gemeinsamer Takt je Eintrag."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.sammler: dict[str, Sammler] = {}
        self._abmelden: dict[str, Any] = {}

    def anlagen(self) -> list[str]:
        return list(self.sammler)

    def stand(self, anlage_id: str) -> dict[str, Any] | None:
        sammler = self.sammler.get(anlage_id)
        return sammler.stand() if sammler else None

    def _anlage_id(self, entry: ConfigEntry, coordinator: Any) -> str:
        """Wie im Panel das Gerät der Steuerung; ohne Gerät Eintrag und Adresse."""
        register = dr.async_get(self.hass)
        for b in (coordinator.data or {}).get("devices") or []:
            geraet = geraet_suchen(register, b.get("device_id") or "", entry.entry_id)
            if geraet is not None and geraet.via_device_id:
                return geraet.via_device_id
        return f"{entry.entry_id}_{getattr(coordinator, 'host', '') or id(coordinator)}"

    async def eintrag_starten(self, entry: ConfigEntry) -> None:
        coordinators = ((getattr(entry, "runtime_data", None) or {}).get("coordinators")) or {}
        neu: list[Sammler] = []
        for host, coordinator in coordinators.items():
            sammler = Sammler(self.hass, entry, coordinator, self._anlage_id(entry, coordinator))
            sammler.nachbarn = self._nachbarn(sammler)
            sammler.aus = aus_der_anlage(entry, host)
            try:
                await sammler.laden()
            except Exception:  # ein defekter Befund darf die Einrichtung nicht aufhalten
                _LOGGER.warning(
                    "Befund %s: Speicher nicht lesbar", sammler.anlage_id, exc_info=True
                )
            self.sammler[sammler.anlage_id] = sammler
            sammler.zuhoeren()
            neu.append(sammler)
        # Erst rechnen, wenn alle Sammler eingetragen sind: Dann zählen die Nachbarn mit,
        # und bestehende Sensoren lesen den Stand über ihren Sammler.
        for sammler in neu:
            sammler.aktualisieren()
        async_dispatcher_send(self.hass, SIGNAL_NEU.format(entry.entry_id))
        if entry.entry_id not in self._abmelden:
            takt = partial(self._takt, entry.entry_id)
            self._abmelden[entry.entry_id] = async_track_time_interval(self.hass, takt, TAKT)

    def eingelesen(self, entry: ConfigEntry, host: str) -> None:
        """Die Steuerung ist ganz eingelesen; was darauf gewartet hat, beginnt."""
        for sammler in self.sammler.values():
            if sammler.entry.entry_id == entry.entry_id and sammler.host == host:
                sammler.pflege_messen()
                sammler.nachrechnen_starten()

    def _nachbarn(self, sammler: Sammler) -> Any:
        eintrag = sammler.entry.entry_id
        return lambda: [
            s for s in self.sammler.values() if s.entry.entry_id == eintrag and s is not sammler
        ]

    async def _takt(self, eintrag_id: str, jetzt: datetime) -> None:
        # Jeder Eintrag hat seinen Takt; liefe er über alle, zählte die Laufzeit je Eintrag mehrfach.
        eigene = [s for s in self.sammler.values() if s.entry.entry_id == eintrag_id]
        for sammler in eigene:
            try:
                await sammler.messen(jetzt)
                sammler.melden()
            except Exception:  # der Befund ist eine Zugabe; der Betrieb läuft weiter
                _LOGGER.debug("Befund %s: Messung fehlgeschlagen", sammler.anlage_id, exc_info=True)

    def lagersensoren_neu(self, entry: ConfigEntry) -> None:
        """Eine geänderte Zuordnung am Lager gilt sofort, ohne den Eintrag neu zu laden."""
        for sammler in self.sammler.values():
            if sammler.entry.entry_id == entry.entry_id:
                sammler.lagerbeobachter.starten()
                sammler.speichern()
                sammler.aktualisieren()

    def neu_rechnen(self, entry: ConfigEntry) -> None:
        """Die Sensoren lesen Optionen, etwa den Vorlauf der Bestellung, erst mit einem neuen Stand."""
        for sammler in self.sammler.values():
            if sammler.entry.entry_id == entry.entry_id:
                sammler.aktualisieren()

    def umzug(self, entry: ConfigEntry, alt: str, neu: str) -> Umzug:
        """Der Umzug des Archivs einer Steuerung auf ihre neue Adresse, geladen oder nicht."""
        ziel = speicher(self.hass, entry.entry_id, neu)
        for sammler in self.sammler.values():
            if sammler.entry.entry_id == entry.entry_id and sammler.host == alt:
                return sammler.umzug(ziel)
        return Umzug(speicher(self.hass, entry.entry_id, alt), ziel)

    async def eintrag_stoppen(self, entry: ConfigEntry) -> None:
        if (abmelden := self._abmelden.pop(entry.entry_id, None)) is not None:
            abmelden()
        for anlage_id, sammler in list(self.sammler.items()):
            if sammler.entry.entry_id == entry.entry_id:
                await sammler.beenden()
                del self.sammler[anlage_id]
