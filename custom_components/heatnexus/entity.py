"""Shared base entity for the Windhager integration."""

from __future__ import annotations

from collections.abc import Callable
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback, async_get_current_platform
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import freigabe, texte
from .client.gemeinsam import steuerung_name
from .client.transport import host_trennen, netzadresse, schreibkontext
from .const import (
    DOMAIN,
    OID_HARDWAREVERSION,
    OID_SOFTWAREVERSION,
    SIGNAL_NEUE_ENTITAETEN,
)
from .error_texts import parse_messages
from .exceptions import WindhagerWriteError, mit_text
from .geraete import modell
from .helpers import enum_texte, geraeteklassen, modul_stumm, parse_value
from .lon import ungueltig as lon_ungueltig
from .registrierung import uebergeordnet

if TYPE_CHECKING:
    from .coordinator import WindhagerDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

CATEGORY_MAP = {
    "diagnostic": EntityCategory.DIAGNOSTIC,
    "config": EntityCategory.CONFIG,
}

# Nur lesbare Entitäten dürfen nicht als "Konfiguration" eingeordnet werden –
# Home Assistant weist sie sonst beim Anlegen zurück.
NUR_LESEND = {
    "sensor",
    "temperature",
    "enum_sensor",
    "string_sensor",
    "time_program",
    "device_status",
    "message_text",
    "stoerung",
    "binary_sensor",
    "total",
    "total_increasing",
    "zaehler_heute",
    "zaehler_start",
    "laufzeit",
    "laufzeit_heute",
    "kessel_am_bus",
}


# Welche Domäne eine Art von Datenpunkt bekommt. Wird beim Anlegen der
# Plattformen gefüllt, damit die Zuordnung nicht doppelt gepflegt wird.
TYP_DOMAENE: dict[str, str] = {}


@callback
def async_setup_entities(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
    klassen: dict[str, Callable[[Any, dict], Entity]],
) -> None:
    """Entitäten einer Plattform anlegen – auch später nachgemeldete.

    Beim Einrichten sind zunächst nur die Kerndatenpunkte bekannt; der
    vollständige Abzug der Anlage läuft im Hintergrund weiter. Sobald er
    fertig ist, werden die zusätzlich gefundenen Entitäten nachgereicht.
    """
    # Die Domäne kommt von der Plattform, die gerade anlegt – nicht vom Modul
    # der Klasse, denn das kann in einem Unterpaket der Plattform liegen.
    domaene = async_get_current_platform().domain
    for typ in klassen:
        TYP_DOMAENE[typ] = domaene

    coordinators = entry.runtime_data["coordinators"]
    bekannt: set[str] = set()

    @callback
    def _anlegen() -> None:
        neu = []
        for coordinator in coordinators.values():
            for beschreibung in (coordinator.data or {}).get("devices", []):
                klasse = klassen.get(beschreibung.get("type"))
                kennung = beschreibung.get("id")
                if klasse is None or not kennung or kennung in bekannt:
                    continue
                bekannt.add(kennung)
                neu.append(klasse(coordinator, beschreibung))
        if neu:
            async_add_entities(neu)

    _anlegen()
    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_NEUE_ENTITAETEN.format(entry.entry_id), _anlegen)
    )


def _funktionspraefix(beschreibung: dict) -> str | None:
    """Der Funktionspräfix `/1/<Knoten>/<Funktion>` einer Beschreibung.

    Das Feld ``prefix`` führt nur die Thermostat-Beschreibung; alle übrigen
    tragen ihre Adresse allein in der OID. Sie hat die Form
    `/1/<Knoten>/<Funktion>/<gn>/<mn>/<idx>` – ein knotenweiter Datenpunkt
    dagegen `/1/<Knoten>/<gn>/<mn>/<idx>` und damit **keinen** Funktionsteil.
    Genau daran wird unterschieden.
    """
    if prefix := beschreibung.get("prefix"):
        return prefix
    teile = str(beschreibung.get("oid") or "").strip("/").split("/")
    return "/" + "/".join(teile[:3]) if len(teile) == 6 else None


def _knoten(beschreibung: dict) -> str | None:
    """Die Knotennummer, an der diese Beschreibung hängt."""
    quelle = beschreibung.get("prefix") or beschreibung.get("oid") or ""
    teile = str(quelle).strip("/").split("/")
    if len(teile) >= 2:
        return teile[1]
    # Status, Meldung und Abfragetaste tragen keine Adresse, nur den Knoten.
    knoten = beschreibung.get("node_id")
    return str(knoten) if knoten is not None else None


def _modulwert(coordinator: Any, beschreibung: dict, gn_mn: str) -> str | None:
    """Einen Datenpunkt lesen, den jedes Modul über sich selbst führt.

    Software- und Hardwarestand stehen als Text im Abruf. Fehlt der Wert – etwa
    weil die Anlage noch eingelesen wird –, bleibt das Feld leer, statt eine
    Null zu behaupten.
    """
    prefix = _funktionspraefix(beschreibung)
    if not prefix or not getattr(coordinator, "data", None):
        return None
    wert = coordinator.data.get("oids", {}).get(f"{prefix}/{gn_mn}/0")
    return str(wert).strip() or None if wert not in (None, "") else None


def _seriennummer(coordinator: Any, beschreibung: dict) -> str | None:
    """Die `neuronId` des Knotens, an dem diese Funktion hängt.

    Sie bildet ohnehin jede Entitätskennung; an der Geräteseite lässt sie sich ablesen.
    """
    if (knoten := _knoten(beschreibung)) is None:
        return None
    return (getattr(coordinator.client, "neuron_by_node", None) or {}).get(knoten)


def _geraeteklasse(coordinator: Any, beschreibung: dict) -> str | None:
    """Geräteklasse des Bausteins, an dem diese Funktion hängt."""
    if (knoten := _knoten(beschreibung)) is None:
        return None
    return geraeteklassen(coordinator).get(knoten)


def _werksbezeichnung(coordinator: Any, beschreibung: dict) -> str | None:
    """Wie der Hersteller den Baustein nennt, an dem diese Funktion hängt."""
    if (knoten := _knoten(beschreibung)) is None:
        return None
    return (getattr(coordinator.client, "werksbezeichnung", None) or {}).get(knoten)


def modulstand(coordinator: Any, beschreibung: dict) -> dict[str, str]:
    """Software- und Hardwarestand des Bausteins für seine Geräteseite, soweit schon gelesen."""
    stand = {
        "sw_version": _modulwert(coordinator, beschreibung, OID_SOFTWAREVERSION),
        "hw_version": _modulwert(coordinator, beschreibung, OID_HARDWAREVERSION),
    }
    return {feld: wert for feld, wert in stand.items() if wert}


def geraet_info(coordinator: Any, beschreibung: dict) -> DeviceInfo:
    """Gerätezuordnung einer Entität.

    Aufbau: Heizungsanlage (Konfigurationseintrag) → Steuerung (Adresse) →
    Funktion (Kessel, Heizkreis, Puffer …), an der die Entität hängt.
    """
    funktion = (beschreibung.get("device_name") or "").strip()
    steuerung = (getattr(coordinator, "label", "") or "").strip()
    # Der Steuerungsname vorne hält die Geräteliste sortiert und macht
    # gleichnamige Funktionen zweier Steuerungen unterscheidbar.
    name = f"{steuerung} · {funktion}" if steuerung and steuerung != funktion else funktion
    fct_type = beschreibung.get("fct_type")
    # Ab HA 2026.12 ist DeviceInfo eine Datenklasse; alle Felder gehen in einem Aufruf hinein.
    zusatz = modulstand(coordinator, beschreibung)
    if nummer := _seriennummer(coordinator, beschreibung):
        zusatz["serial_number"] = nummer
    return DeviceInfo(
        identifiers={(DOMAIN, beschreibung.get("device_id"))},
        name=name,
        manufacturer="Windhager",
        # Der von Hand vergebene Anlagenname steht schon oben; als Modell
        # gehört dorthin, **was** das Gerät ist. Kennt die kuratierte Tabelle
        # den Funktionstyp nicht, nennt die Anlage selbst die Werksbezeichnung
        # ihres Bausteins – für fremde Baureihen die einzige belastbare Angabe.
        model=texte.woerterbuch_des_koordinators(coordinator)(
            modell(fct_type, _geraeteklasse(coordinator, beschreibung))
            or _werksbezeichnung(coordinator, beschreibung)
            or funktion
        ),
        **steuerung_verweis(coordinator),
        **zusatz,
    )


def _mit_bausteinen(fassung: str, auskunft: dict) -> str:
    """Die Fassung der Steuerung, dahinter Stack und LON-Anwendung, soweit sie gemeldet sind."""
    teile = [
        f"{name} {wert}"
        for name, schluessel in (("Stack", "vsnStack"), ("LON", "lonapp"))
        if (wert := str(auskunft.get(schluessel) or "").strip()) and wert != fassung
    ]
    return f"{fassung} ({', '.join(teile)})" if teile else fassung


def bridge_fassung(coordinator: Any) -> str | None:
    """Firmware der LON-Bridge aus ihrer Begrüßung; ohne Bridge oder vor der ersten Verbindung `None`."""
    fassung = getattr(getattr(coordinator.client, "bridge", None), "fassung", None)
    return fassung if isinstance(fassung, str) and fassung else None


def steuerung_info(coordinator: Any) -> dict[str, Any]:
    """Modell und Firmwarestand der Steuerung für ihre Geräteseite.

    Ohne die Seriennummer aus `info/deviceinfo`: Sie identifiziert die Anlage, und Abzüge der
    Seite wandern in Fehlerberichte. Die `neuronId` an den Funktionsgeräten steckt dagegen
    ohnehin in jeder Entitätskennung.
    """
    auskunft = getattr(coordinator.client, "geraeteinfo", None) or {}
    geraet = str(auskunft.get("device") or "").strip()
    info = {"manufacturer": "Windhager", "model": geraet or "Steuerung"}
    if name := steuerung_name(auskunft):
        # Die Gerätekennung nennt Platine und Baustein; der Name sagt dem Nutzer mehr.
        info["model"] = name
        if geraet:
            info["model_id"] = geraet
    if fassung := str(auskunft.get("version") or "").strip():
        info["sw_version"] = _mit_bausteinen(fassung, auskunft)
    if fassung := bridge_fassung(coordinator):
        info |= {"manufacturer": "HeatNexus", "model": "LON-Bridge", "sw_version": fassung}
    # Steuerung und LON-Bridge bringen eine eigene Weboberfläche mit, die Bridge immer auf Port 80.
    host = (getattr(coordinator, "host", "") or "").strip()
    if host:
        port = getattr(coordinator.client, "port", None)
        if getattr(coordinator.client, "nur_lesend", False):
            host, port = host_trennen(host)[0], None
        info["configuration_url"] = f"http://{netzadresse(host, port)}"
    return info


def steuerung_kennung(coordinator: Any) -> str:
    """Kennung des Steuerungs-Geräts, an dem die Funktionen hängen.

    Vorzugsweise aus den Seriennummern der Anlage; erst wenn die noch nicht
    gelesen sind, bleibt die Adresse als Rückfall.
    """
    eigene = getattr(coordinator.client, "steuerung_kennung", None)
    if callable(eigene) and (kennung := eigene()):
        return kennung
    return f"{coordinator.config_entry.entry_id}_{coordinator.host}"


def steuerung_verweis(coordinator: Any) -> dict[str, Any]:
    """Der Verweis eines Anlagenteils auf seine Steuerung, für die Geräteangaben."""
    eintrag = getattr(coordinator, "config_entry", None)
    return uebergeordnet(
        getattr(coordinator, "hass", None),
        steuerung_kennung(coordinator),
        getattr(eintrag, "entry_id", ""),
    )


# Felder eines Deskriptors, die weitere Adressen für denselben Wert nennen.
WEITERE_ADRESSEN = ("ausloeser_oid", "bezugs_oid", "soll_oid", "hysterese_oid", "zustand_oid")


class MeldungsQuelle:
    """Entitäten, deren Wert aus der Gerätemeldung (`FExxmsg`) entsteht.

    Der Rohtext kommt aus der /1-Discovery, nicht aus dem OID-Abruf, und wird
    je Abruf einmal ausgewertet. Vor `WindhagerEntity` einordnen, damit
    `available` hier greift.
    """

    _register_poll_oid = False

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._node_id = str(device_info.get("node_id"))
        self._roh_zuletzt: str | None = None
        self._meldungen_zuletzt: list[dict] = []

    @property
    def _raw(self) -> str | None:
        """`FExxmsg` des Knotens; fehlt das Feld, die aktiven Einträge des Störspeichers."""
        if not self.coordinator.data:
            return None
        roh = self.coordinator.data.get("status", {}).get(self._node_id)
        return roh if roh is not None else self._aus_stoerspeicher

    @property
    def _aus_stoerspeicher(self) -> str | None:
        """Aktive Einträge dieses Knotens im Code-Muster der `FE01msg`; leer ohne Eintrag."""
        eintraege = self.coordinator.data.get("stoerspeicher")
        if eintraege is None:
            return None
        return "  ".join(
            e.get("meldung") or f"{e.get('symbol') or 'E'}{e['code']}"
            for e in eintraege
            if e.get("aktiv")
            and str(e.get("knoten")) == self._node_id
            and (e.get("meldung") or e.get("code") is not None)
        )

    @property
    def _meldungen(self) -> list[dict]:
        roh = self._raw
        if roh != self._roh_zuletzt:
            self._roh_zuletzt = roh
            self._meldungen_zuletzt = parse_messages(
                roh, self._descriptor.get("stoerungstexte"), self._sprache
            )
        return self._meldungen_zuletzt

    @property
    def available(self) -> bool:
        if not self.coordinator.last_update_success or self._raw is None:
            return False
        # Eine anliegende Meldung führt die Steuerung selbst; ohne Meldung sagt ein stummes Modul nichts.
        return bool(self._meldungen) or not modul_stumm(self.coordinator, f"/1/{self._node_id}/")


class WindhagerEntity(CoordinatorEntity, RestoreEntity):
    """Base entity bound to one OID descriptor from the client.

    ``has_entity_name`` bedeutet: Der hier gesetzte Name ist der Name des
    Datenpunkts allein ("Kesseltemperatur Ist"). Den Gerätenamen stellt Home
    Assistant selbst voran – in der Anzeige wie in der ``entity_id``. Erst
    dadurch heißt eine Entität ``sensor.heizhaus_purowin_kesseltemperatur_ist``
    statt ``sensor.kesseltemperatur_ist_4``.
    """

    coordinator: WindhagerDataUpdateCoordinator
    _attr_has_entity_name = True

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator)
        self._descriptor = device_info
        self._alter_zustand: str | None = None
        self._oid = device_info.get("oid")
        self._attr_unique_id = device_info.get("id")
        self._attr_name = device_info.get("name")
        if device_info.get("icon"):
            self._attr_icon = device_info["icon"]
        if device_info.get("enabled_default") is False:
            self._attr_entity_registry_enabled_default = False
        category = device_info.get("category")
        if category == "config" and device_info.get("type") in NUR_LESEND:
            # Nur lesbare Werte dürfen nicht als "Konfiguration" gelten – und
            # sie sind auch keine Gerätediagnose, sondern ganz normale
            # Messwerte (Heizkurve, Grenzwerte). Also ohne Einordnung.
            category = None
        if category in CATEGORY_MAP:
            self._attr_entity_category = CATEGORY_MAP[category]
        if device_info.get("neustart"):
            self._attr_extra_state_attributes = {"neustart_erforderlich": True}
        self._attr_device_info = geraet_info(coordinator, device_info)

    # Zeitprogramme werden über den object-Endpunkt gelesen, nicht über das
    # OID-Polling – solche Entities setzen das Flag auf False.
    _register_poll_oid = True

    # Nur-lesende Sensoren zeigen nach einem Neustart ihren letzten Wert, bis
    # der erste Abruf durch ist. Für bedienbare Entitäten ist das nichts: Ein
    # wiederhergestellter Sollwert, der nicht dem der Anlage entspricht, ist
    # schlimmer als ein leeres Feld.
    _wiederherstellbar = False

    # ------------------------------------------------------------------
    async def async_added_to_hass(self) -> None:
        """Beim Aktivieren der Entity ihre OID zum Polling anmelden.

        HA fügt nur tatsächlich aktivierte Entities hinzu – deaktivierte
        (z.B. Service-Datenpunkte) registrieren sich daher nicht und werden
        nicht gepollt. Aktiviert der Nutzer eine Service-Entity, wird ihre
        OID hier registriert und ab dem nächsten Poll mit abgefragt.

        Außerdem wird hier der zuletzt bekannte Zustand geholt: Nach einem
        Neustart von Home Assistant stünde sonst bis zum ersten Abruf überall
        „nicht verfügbar".
        """
        await super().async_added_to_hass()
        for adresse in self._freigabe_adressen:
            self.coordinator.client.register_poll_oid(adresse)
        if self._register_poll_oid and self._oid and not self._descriptor.get("objekt"):
            self.coordinator.client.register_poll_oid(self._oid)
            # Den einen Wert sofort holen: Wer eine Entität einschaltet, lädt den Eintrag
            # neu, und sie stünde sonst bis zum nächsten Takt ohne Wert da.
            self._wert_sofort_holen()
        if not self._wiederherstellbar:
            return
        alt = await self.async_get_last_state()
        if alt is not None and alt.state not in (None, "", "unknown", "unavailable"):
            self._alter_zustand = alt.state

    # ------------------------------------------------------------------
    @property
    def letzter_zustand(self) -> str | None:
        """Der Zustand vor dem Neustart – nur solange die Anlage schweigt.

        Sobald ein eigener Wert vorliegt, gilt ausschließlich dieser. Ein
        gespeicherter Zustand darf einen frischen niemals überstimmen.
        """
        if self._anlage_antwortet:
            return None
        return self._alter_zustand

    @property
    def _anlage_antwortet(self) -> bool:
        """Ob die Adresse gelesen ist; auch „kein Wert“ (`None`) ist eine Antwort."""
        return self._oid in (self.coordinator.data or {}).get("oids", {})

    def _handle_coordinator_update(self) -> None:
        # Nach der ersten eigenen Antwort gilt der alte Zustand nicht mehr, auch wenn sie eine
        # Ungültig-Marke ist; sonst stünde der Wert von vor dem Neustart für immer da.
        if self._alter_zustand is not None and self._anlage_antwortet:
            self._alter_zustand = None
        super()._handle_coordinator_update()

    async def async_will_remove_from_hass(self) -> None:
        """Beim Entfernen/Deaktivieren die OID wieder abmelden."""
        for adresse in self._freigabe_adressen:
            self.coordinator.client.unregister_poll_oid(adresse)
        if self._register_poll_oid and self._oid and not self._descriptor.get("objekt"):
            self.coordinator.client.unregister_poll_oid(self._oid)
            # Beim Abschalten lädt HA den Eintrag nicht neu; der feste Abruf muss es selbst erfahren.
            if (eintrag := self.registry_entry) is not None and eintrag.disabled_by is not None:
                self.coordinator.client.entitaet_abgeschaltet(self.unique_id)
        await super().async_will_remove_from_hass()

    async def async_update(self) -> None:
        """Nur diesen einen Datenpunkt neu lesen.

        `homeassistant.update_entity` landet über `CoordinatorEntity` sonst bei
        `async_request_refresh` – und das ist ein **vollständiger** Durchlauf
        über alle aktiven OIDs. Auf einer trägen Anlage dauert er viele Sekunden.

        Genau darauf wartet aber die Oberfläche, wenn sie nach einer Bedienung
        nachfasst. Ein gezielter Abruf braucht eine Anfrage.
        """
        if not self._oid or self.coordinator.data is None:
            await super().async_update()
            return
        await self.coordinator.werte_nachlesen([self._oid])

    @property
    def _sprache(self) -> str:
        """Sprache der Datenpunkte: die des Deskriptors, sonst die der Anlage."""
        return (
            self._descriptor.get("sprache")
            or getattr(self.coordinator.client, "sprache", None)
            or "de"
        )

    def _ersatztext(self, muster: str, wert: object) -> str:
        """Ein Rückfalltext wie „Wert {wert}“ in der Sprache der Datenpunkte."""
        return texte.Woerterbuch(self._sprache)(muster).replace("{wert}", str(wert))

    @property
    def raw_value(self) -> str | None:
        """Raw string value of this entity's OID.

        Ein nicht angeschlossener Fühler meldet keinen leeren Wert, sondern die
        Ungültig-Marke seines LonMark-Typs (327,67 °C, 163,835 %). Sie gilt
        deshalb als kein Wert – bei Netzwerkvariablen wie bei Temperaturen; bei
        Temperaturen auch −51 °C, die Marke eines defekten Raumfühlers.
        """
        if not self.coordinator.data:
            return None
        wert = self.coordinator.data.get("oids", {}).get(self._oid)
        temperatur = self._descriptor.get("type") == "temperature"
        marke_moeglich = self._descriptor.get("nv_name") or temperatur
        if marke_moeglich and lon_ungueltig(wert, temperatur):
            return None
        return wert

    @property
    def float_value(self) -> float | None:
        return parse_value(self.raw_value, float, self._oid)

    @property
    def int_value(self) -> int | None:
        return parse_value(self.raw_value, int, self._oid)

    @property
    def enum_map(self) -> dict[int, str]:
        return enum_texte(self._descriptor)

    # Writable platforms set this to False so write-only datapoints
    # (readable only with 409/Conflict, e.g. 39/95) stay operable.
    _require_value_for_available = True

    @property
    def _praefix_der_funktion(self) -> str | None:
        """Der Funktionspräfix `/1/<Knoten>/<Funktion>` dieser Entität."""
        return _funktionspraefix(self._descriptor)

    @property
    def _freigabe_praefix(self) -> str | None:
        """Funktionspräfix, wenn die Bedienung an Freigaben hängt; sonst `None`."""
        if not self._descriptor.get("freigabe"):
            return None
        return _funktionspraefix(self._descriptor)

    @property
    def _freigabe_adressen(self) -> list[str]:
        """Die Adressen, von denen die Freigabe dieser Bedienung abhängt."""
        if (praefix := self._freigabe_praefix) is None:
            return []
        return freigabe.adressen(self._descriptor["freigabe"], praefix)

    @property
    def freigegeben(self) -> bool:
        """Ob die Anlage diese Bedienung im aktuellen Zustand zulässt."""
        if (praefix := self._freigabe_praefix) is None:
            return True
        werte = (self.coordinator.data or {}).get("oids", {})
        return freigabe.freigegeben(self._descriptor["freigabe"], praefix, werte)

    @property
    def _modul_stumm(self) -> bool:
        """Ob eines der Module schweigt, aus denen der Wert dieser Entität entsteht."""
        weitere = (self._descriptor.get(feld) for feld in WEITERE_ADRESSEN)
        return modul_stumm(self.coordinator, self._oid, *weitere)

    @property
    def available(self) -> bool:
        if not self.freigegeben or self._modul_stumm:
            return False
        if not self._require_value_for_available:
            return super().available
        if self.raw_value is not None:
            return super().available
        # Der wiederhergestellte Zustand ist ein Wert – sonst wäre die Entität
        # nach einem Neustart „nicht verfügbar" und zeigte ihn gar nicht erst.
        return super().available and self._alter_zustand is not None

    async def _async_write(self, value: str | None, **zuschlag: float) -> None:
        """Einen Wert schreiben; der Abruf zeigt ihn sofort und liest ihn samt Gruppe nach.

        Kein voller Durchlauf: Ein Dienstaufruf wartete sonst, bis die ganze Anlage gelesen ist.
        """
        if not self.freigegeben:
            raise mit_text(WindhagerWriteError, "bedienung_gesperrt", oid=self._oid)
        with schreibkontext(self._context):
            await self.coordinator.client.update(self._oid, value, **zuschlag)

    # ------------------------------------------------------------------
    def _wert_sofort_holen(self) -> None:
        """Die eigene Adresse einmal lesen, ohne auf den Takt zu warten.

        Nur, wenn noch kein Wert vorliegt: Nach einem gewöhnlichen Neustart
        steht er längst in den Abrufdaten, und ein zweiter Zugriff wäre eine
        Anfrage an die Anlage ohne jeden Gewinn.
        """
        if not self.hass or not self._oid:
            return
        vorhanden = (self.coordinator.data or {}).get("oids", {})
        # Bis zum ersten vollen Abruf käme sonst je Entität eine Anfrage dazu; er liest ohnehin alles.
        if self._oid in vorhanden or not self.coordinator.erste_antwort.is_set():
            return
        self.coordinator.nachfassen([self._oid], anzahl=1, abstand=0)
