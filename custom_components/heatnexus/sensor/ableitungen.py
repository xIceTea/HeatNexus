"""Sensoren für abgeleitete Werte: Zuwächse, Laufzeiten, Schaltpunkte, Abstände.

Sie leben von einem anderen Datenpunkt und merken sich ihren Bezug über den
Neustart; `endliche_zahl` liest den gespeicherten Zustand zurück.
"""

from __future__ import annotations

from collections.abc import Mapping
import contextlib
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity
from homeassistant.util import dt as dt_util

from ..befund.kessellauf import lauf_luecke
from ..client.gemeinsam import endliche_zahl
from ..const import SIGNAL_ZAEHLER_NACHGETRAGEN
from ..entity import WindhagerEntity
from ..helpers import MitWaehrung, get_oid_raw, get_oid_value
from ..lon import pmx_status
from .gemeinsam import DEVICE_CLASSES, anzeigezahl

# Ältere Stände gelten am Tageswechsel nicht mehr als der Stand um Mitternacht.
LUECKE_TAGESWECHSEL = timedelta(hours=2)


class _StandMerker(RestoreEntity):
    """Legt den Stand auch dann für den Neustart ab, wenn die Entität gerade nicht verfügbar ist.

    Home Assistant lässt die Attribute einer nicht verfügbaren Entität weg.
    """

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        return RestoredExtraData(dict(self.extra_state_attributes or {}))

    async def _gemerkter_stand(self) -> Mapping[str, Any] | None:
        """Der abgelegte Stand; Bestände früherer Fassungen stehen nur in den Attributen."""
        if (daten := await self.async_get_last_extra_data()) is not None:
            return daten.as_dict()
        alt = await self.async_get_last_state()
        return None if alt is None else alt.attributes


class WindhagerAbleitungSensor(_StandMerker, MitWaehrung, WindhagerEntity, SensorEntity):
    """Zuwachs eines Zählerstands seit einem Bezugspunkt.

    Bezug ist der Tagesbeginn oder der letzte Brennerstart; die Anlage selbst
    führt nur Gesamtstände. Gelesen wird die Adresse des Zählers, ohne einen
    zusätzlichen Abruf.
    """

    _attr_state_class = SensorStateClass.TOTAL
    # Vor dem ersten Bezugspunkt gibt es keinen; ohne Vorgabe scheitert das erste Schreiben.
    _attr_last_reset: datetime | None = None
    # Angaben für den Neustart, nicht für den Verlauf: Sie ändern sich bei
    # jedem Abruf. Angezeigt werden sie weiterhin, den Stand nach einem
    # Neustart holt `RestoreEntity` und nicht die Datenbank.
    _unrecorded_attributes = frozenset({"basis", "marke"})
    # Der Bezugspunkt steht in den Attributen, und Home Assistant schreibt
    # Attribute nur, solange eine Entität verfügbar ist. Ohne dies verlöre sie
    # ihn, sobald die Anlage einen Abruf lang keinen Wert liefert.
    _require_value_for_available = False

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._attr_native_unit_of_measurement = device_info.get("unit")
        device_class = device_info.get("device_class")
        if device_class in DEVICE_CLASSES:
            self._attr_device_class = SensorDeviceClass(device_class)
        self._ausloeser_oid = device_info.get("ausloeser_oid")
        self._basis: float | None = None
        self._marke: str | None = None
        # Letzter gelesener Stand mit seiner Zeit, für den Wechsel des Tages.
        self._letzter: tuple[float, datetime] | None = None

    @property
    def _bezugsmarke(self) -> str | None:
        """Woran der Bezugspunkt hängt: Tagesdatum oder Stand der Brennerstarts."""
        if self._ausloeser_oid is None:
            return dt_util.now().date().isoformat()
        stand = get_oid_value(self.coordinator, self._ausloeser_oid)
        return None if stand is None else str(stand)

    async def async_added_to_hass(self) -> None:
        """Bezugspunkt aus dem letzten Zustand übernehmen, Auslöser anmelden."""
        await super().async_added_to_hass()
        if self._ausloeser_oid:
            self.coordinator.client.register_poll_oid(self._ausloeser_oid)
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_ZAEHLER_NACHGETRAGEN, self.zaehler_nachgetragen
            )
        )
        alt = await self._gemerkter_stand()
        if alt is None:
            return
        self._basis = endliche_zahl(alt.get("basis"))
        self._marke = alt.get("marke")
        with contextlib.suppress(TypeError, ValueError):
            self._attr_last_reset = dt_util.parse_datetime(alt.get("last_reset") or "")
        # Schon der erste Zustand gilt für heute, nicht für den Tag vor dem Neustart.
        self._bezugspunkt_pruefen()

    async def async_will_remove_from_hass(self) -> None:
        """Den Auslöser wieder abmelden."""
        if self._ausloeser_oid:
            self.coordinator.client.unregister_poll_oid(self._ausloeser_oid)
        await super().async_will_remove_from_hass()

    @callback
    def zaehler_nachgetragen(self, coordinator: Any, oid: str, sprung: float, *_: Any) -> None:
        """Nachtrag und Rücknahme verschieben Bezugspunkt oder Marke; der Zuwachs bleibt, wie er war."""
        if coordinator is not self.coordinator:
            return
        if oid == self._oid and self._basis is not None:
            self._basis = round(self._basis + sprung, 6)
        if oid == self._oid and self._letzter is not None:
            self._letzter = (round(self._letzter[0] + sprung, 6), self._letzter[1])
        if oid == self._ausloeser_oid and (marke := endliche_zahl(self._marke)) is not None:
            self._marke = str(float(marke + sprung))

    @callback
    def _handle_coordinator_update(self) -> None:
        """Vor dem Schreiben prüfen, ob der Bezugspunkt weiterrückt."""
        self._bezugspunkt_pruefen()
        super()._handle_coordinator_update()

    def _bezugspunkt_pruefen(self) -> None:
        wert = self.float_value
        if wert is None:
            return
        # Ohne gelesenen Auslöser gibt es keinen Bezugspunkt.
        marke = self._bezugsmarke
        if marke is None:
            return
        # Ein kleinerer Stand heißt: Der Zähler der Anlage hat neu begonnen.
        if self._basis is None or marke != self._marke or wert < self._basis:
            neubeginn = self._basis is not None and wert < self._basis
            self._basis = self._stand_davor(wert)
            self._marke = marke
            self._attr_last_reset = (
                dt_util.utcnow()
                if self._ausloeser_oid or neubeginn
                else dt_util.start_of_local_day()
            )
        self._letzter = (wert, dt_util.utcnow())

    def _stand_davor(self, wert: float) -> float:
        """Am Tageswechsel der Stand des letzten Abrufs: Der Zuwachs seither zählt zum neuen Tag."""
        if self._ausloeser_oid or self._basis is None or self._letzter is None:
            return wert
        davor, um = self._letzter
        frisch = dt_util.utcnow() - um <= LUECKE_TAGESWECHSEL
        return davor if frisch and self._basis <= davor <= wert else wert

    @property
    def native_value(self) -> int | float | None:
        wert = anzeigezahl(self.raw_value)
        if wert is None or self._basis is None:
            return None
        zuwachs = round(wert - self._basis, 3)
        return int(zuwachs) if isinstance(wert, int) and zuwachs.is_integer() else zuwachs

    @property
    def extra_state_attributes(self):
        """Der Bezugspunkt überlebt einen Neustart nur, wenn er im Zustand steht."""
        return {
            "basis": self._basis,
            "marke": self._marke,
            "last_reset": self._attr_last_reset.isoformat() if self._attr_last_reset else None,
        }


class WindhagerLaufzeitSensor(_StandMerker, WindhagerEntity, SensorEntity):
    """Wie lange das Aggregat läuft: der laufende Lauf oder die Tagessumme.

    Gemessen wird an der Betriebsphase: Verlässt sie die Ruhe, läuft die Uhr;
    kehrt sie zurück, steht sie. Verglichen werden die Zahlencodes der
    Enum-Tabelle, weil Beschriftungen mit Sprache und Baureihe wechseln.
    """

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = "min"
    _attr_suggested_display_precision = 0
    _unrecorded_attributes = frozenset(
        {"laeuft", "beginn", "zuletzt", "letzte_dauer", "heute", "tag"}
    )
    # Stand und Tagesmarke stehen in den Attributen, und die schreibt Home
    # Assistant nur bei verfügbarer Entität. Ohne dies ginge die Tagessumme
    # verloren, sobald die Anlage einen Abruf lang schweigt.
    _require_value_for_available = False

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._laufphasen = set(device_info.get("laufphasen") or ())
        self._tageswert = device_info.get("type") == "laufzeit_heute"
        self._attr_state_class = (
            SensorStateClass.TOTAL if self._tageswert else SensorStateClass.MEASUREMENT
        )
        self._beginn: datetime | None = None
        # Letzter gelesener Takt des laufenden Brands.
        self._zuletzt: datetime | None = None
        self._letzte: float = 0.0
        self._heute: float = 0.0
        self._tag: str | None = None

    @property
    def _laeuft(self) -> bool | None:
        """Ob die Anlage gerade brennt – None, solange keine Phase vorliegt."""
        wert = self.int_value
        return None if wert is None else wert in self._laufphasen

    async def async_added_to_hass(self) -> None:
        """Den angefangenen Brand und die Tagessumme wieder aufnehmen."""
        await super().async_added_to_hass()
        alt = await self._gemerkter_stand()
        if alt is None:
            return
        with contextlib.suppress(TypeError, ValueError):
            self._beginn = dt_util.parse_datetime(alt.get("beginn") or "")
            self._zuletzt = dt_util.parse_datetime(alt.get("zuletzt") or "")
        self._letzte = endliche_zahl(alt.get("letzte_dauer")) or 0.0
        self._heute = endliche_zahl(alt.get("heute")) or 0.0
        self._tag = alt.get("tag")
        # Schon der erste Zustand zählt den Stillstand von Home Assistant nicht als Laufzeit.
        # Ein gemerkter Abruf beginnt keinen Lauf; er kann von vor dem Stillstand stammen.
        self._fortschreiben(beginnen=self.coordinator.erste_antwort.is_set())

    @callback
    def _handle_coordinator_update(self) -> None:
        """Den Lauf fortschreiben, bevor der Zustand geschrieben wird."""
        self._fortschreiben()
        super()._handle_coordinator_update()

    def _fortschreiben(self, beginnen: bool = True) -> None:
        laeuft = self._laeuft
        if laeuft is None:
            return
        jetzt = dt_util.utcnow()
        tag = dt_util.now().date().isoformat()
        if tag != self._tag:
            self._tag = tag
            self._heute = 0.0
        if self._beginn and self._zuletzt and jetzt - self._zuletzt > self._luecke:
            # Nach einem Ausfall ist unbekannt, wann der Brand endete.
            self._beenden(self._zuletzt)
        if laeuft and self._beginn is None:
            if beginnen:
                self._beginn = jetzt
        elif not laeuft and self._beginn is not None:
            self._beenden(jetzt)
        self._zuletzt = jetzt if laeuft else None

    @property
    def _luecke(self) -> timedelta:
        return lauf_luecke(self.coordinator.client.leseabstand(self._oid))

    def _beenden(self, ende: datetime) -> None:
        self._letzte = self._minuten(ende)
        self._heute += self._minuten(ende, seit_mitternacht=True)
        self._beginn = None

    def _minuten(self, ende: datetime | None = None, seit_mitternacht: bool = False) -> float:
        """Dauer des laufenden Brands; für den Tageswert nur der Teil seit Mitternacht."""
        if not self._beginn:
            return 0.0
        beginn = self._beginn
        if seit_mitternacht:
            beginn = max(beginn, dt_util.start_of_local_day())
        sekunden = ((ende or dt_util.utcnow()) - beginn).total_seconds()
        return round(max(sekunden, 0.0) / 60, 1)

    @property
    def last_reset(self) -> datetime | None:
        """Der Tageswert beginnt um Mitternacht neu; der Zykluswert kennt keinen Rücksetzpunkt."""
        if not self._tageswert or not self._tag:
            return None
        with contextlib.suppress(ValueError):
            return dt_util.start_of_local_day(date.fromisoformat(self._tag))
        return None

    @property
    def native_value(self) -> float | None:
        if self._laeuft is None:
            return None
        if self._tageswert:
            heute = self._heute if self._tag == dt_util.now().date().isoformat() else 0.0
            return round(heute + self._minuten(seit_mitternacht=True), 1)
        laufend = self._minuten()
        # Läuft gerade nichts, bleibt der letzte Lauf stehen – eine Null sagte
        # nur, dass es still ist, und das steht im Attribut.
        return laufend if self._beginn else self._letzte

    @property
    def extra_state_attributes(self):
        """Der Stand überlebt einen Neustart nur, wenn er im Zustand steht."""
        return {
            "laeuft": bool(self._beginn),
            "beginn": self._beginn.isoformat() if self._beginn else None,
            "zuletzt": self._zuletzt.isoformat() if self._zuletzt else None,
            "letzte_dauer": self._letzte,
            "heute": round(self._heute, 1),
            "tag": self._tag,
        }


class _BezugMerker(_StandMerker):
    """Merkt den letzten Bezugswert ungleich null.

    Ohne Anforderung meldet die Anlage null; der Schaltpunkt der letzten
    Ladung bleibt trotzdem die beste Auskunft.
    """

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._gehalten: float | None = None
        self._seit: datetime | None = None

    @property
    def _anstehend(self) -> float | None:
        """Der Wert, den die Anlage gerade meldet. Jede Klasse liest anders."""
        raise NotImplementedError

    @property
    def _bezug(self) -> float | None:
        """Der anstehende Wert, sonst der zuletzt gesehene."""
        return self._anstehend or self._gehalten

    async def async_added_to_hass(self) -> None:
        """Den letzten Bezug aus dem gespeicherten Zustand aufnehmen."""
        await super().async_added_to_hass()
        alt = await self._gemerkter_stand()
        if alt is None:
            return
        self._gehalten = endliche_zahl(alt.get("bezug"))
        with contextlib.suppress(TypeError, ValueError):
            self._seit = dt_util.parse_datetime(alt.get("seit") or "")

    @callback
    def _handle_coordinator_update(self) -> None:
        self._bezug_merken()
        super()._handle_coordinator_update()

    def _bezug_merken(self) -> None:
        wert = self._anstehend
        if wert and wert != self._gehalten:
            self._gehalten = wert
            self._seit = dt_util.utcnow()

    @property
    def _merk_attribute(self) -> dict[str, Any]:
        """Bezug, ob er gehalten wird, und seit wann."""
        anstehend = self._anstehend
        return {
            "bezug": anstehend or self._gehalten,
            "gehalten": not anstehend and self._gehalten is not None,
            "seit": self._seit.isoformat() if self._seit else None,
        }


class WindhagerSchaltpunktSensor(_BezugMerker, WindhagerEntity, SensorEntity):
    """Die Temperatur, bei der die Anlage schaltet.

    Sollwert und Hysterese führt die Steuerung getrennt; wann tatsächlich
    geschaltet wird, ergibt sich erst aus beiden.
    """

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _unrecorded_attributes = frozenset(
        {"sollwert", "hysterese", "anteil", "bezug", "gehalten", "seit"}
    )
    # Der Sollwert steht nur an, solange etwas angefordert wird. Dazwischen
    # bleibt der Schaltpunkt leer, die Entität aber bedienbar.
    _require_value_for_available = False

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._hysterese_oid = device_info.get("ausloeser_oid")
        self._anteil = float(device_info.get("anteil") or 0)
        self._hysterese_vorgabe = endliche_zahl(device_info.get("hysterese_vorgabe"))

    @property
    def _anstehend(self) -> float | None:
        return self.float_value

    async def async_added_to_hass(self) -> None:
        """Die Hysterese mit abrufen, sie steht sonst auf der Serviceebene still."""
        await super().async_added_to_hass()
        if self._hysterese_oid:
            self.coordinator.client.register_poll_oid(self._hysterese_oid)

    async def async_will_remove_from_hass(self) -> None:
        if self._hysterese_oid:
            self.coordinator.client.unregister_poll_oid(self._hysterese_oid)
        await super().async_will_remove_from_hass()

    @property
    def _hysterese(self) -> float | None:
        """Der abgerufene Wert, sonst der beim Einlesen gelesene."""
        live = endliche_zahl(get_oid_value(self.coordinator, self._hysterese_oid))
        return live if live is not None else self._hysterese_vorgabe

    @property
    def native_value(self) -> float | None:
        """Bezug plus Anteil der Hysterese, auf ein Zehntel gerundet."""
        bezug = self._bezug
        hysterese = self._hysterese
        if not bezug or hysterese is None:
            return None
        return round(bezug + self._anteil * hysterese, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Woraus sich der Wert ergibt, damit er nachvollziehbar bleibt."""
        return {
            "sollwert": self.float_value,
            "hysterese": self._hysterese,
            "anteil": self._anteil,
            **self._merk_attribute,
        }


class WindhagerSchaltpunktAbstandSensor(_BezugMerker, WindhagerEntity, SensorEntity):
    """Wie weit die gemessene Temperatur noch vom Schaltpunkt entfernt ist.

    Der Schaltpunkt sagt, *wo* geschaltet wird; für eine Automation zählt,
    *wie weit* es noch dahin ist. Negativ heißt: Die Schwelle ist überschritten.
    """

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "K"
    _attr_suggested_display_precision = 1
    _unrecorded_attributes = frozenset({"gemessen", "schaltpunkt", "bezug", "gehalten", "seit"})
    # Der Bezug steht nur an, solange angefordert wird. Ohne ihn bleibt der
    # Abstand leer, die Entität aber bedienbar.
    _require_value_for_available = False

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._bezugs_oid = device_info.get("bezugs_oid")
        self._hysterese_oid = device_info.get("ausloeser_oid")
        self._anteil = float(device_info.get("anteil") or 0)
        self._hysterese_vorgabe = endliche_zahl(device_info.get("hysterese_vorgabe"))

    @property
    def _anstehend(self) -> float | None:
        """Eigene Adresse statt der Nachbarentität: Die ist dazuwählbar."""
        return endliche_zahl(get_oid_value(self.coordinator, self._bezugs_oid))

    async def async_added_to_hass(self) -> None:
        """Bezug und Hysterese mit abrufen, sie liegen auf der Serviceebene."""
        await super().async_added_to_hass()
        for oid in (self._bezugs_oid, self._hysterese_oid):
            if oid:
                self.coordinator.client.register_poll_oid(oid)

    async def async_will_remove_from_hass(self) -> None:
        for oid in (self._bezugs_oid, self._hysterese_oid):
            if oid:
                self.coordinator.client.unregister_poll_oid(oid)
        await super().async_will_remove_from_hass()

    @property
    def _schaltpunkt(self) -> float | None:
        """Bezugswert plus Anteil der Hysterese – dieselbe Rechnung wie dort."""
        bezug = self._bezug
        hysterese = endliche_zahl(get_oid_value(self.coordinator, self._hysterese_oid))
        if hysterese is None:
            hysterese = self._hysterese_vorgabe
        if not bezug or hysterese is None:
            return None
        return bezug + self._anteil * hysterese

    @property
    def native_value(self) -> float | None:
        gemessen = self.float_value
        schaltpunkt = self._schaltpunkt
        if gemessen is None or schaltpunkt is None:
            return None
        return round(gemessen - schaltpunkt, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Woraus sich der Abstand ergibt."""
        return {
            "gemessen": self.float_value,
            "schaltpunkt": self._schaltpunkt,
            **self._merk_attribute,
        }


class WindhagerWarmwasserAbstandSensor(WindhagerEntity, SensorEntity):
    """Abstand bis zum nächsten Schaltpunkt der Warmwasserbereitung.

    Positiv heißt: so viele Kelvin bis zum nächsten Schaltpunkt. Negativ
    heißt: Die Schwelle ist überschritten.
    """

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "K"
    _attr_suggested_display_precision = 1
    # Ohne Sollwert bleibt der Wert leer, die Entität aber bedienbar.
    _require_value_for_available = False

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._soll_oid = device_info.get("soll_oid")
        self._hysterese_oid = device_info.get("hysterese_oid")
        self._zustand_oid = device_info.get("zustand_oid")
        self._hysterese_vorgabe = endliche_zahl(device_info.get("hysterese_vorgabe"))

    async def async_added_to_hass(self) -> None:
        """Die drei Hilfsadressen mit abrufen."""
        await super().async_added_to_hass()
        for oid in (self._soll_oid, self._hysterese_oid, self._zustand_oid):
            if oid:
                self.coordinator.client.register_poll_oid(oid)

    async def async_will_remove_from_hass(self) -> None:
        for oid in (self._soll_oid, self._hysterese_oid, self._zustand_oid):
            if oid:
                self.coordinator.client.unregister_poll_oid(oid)
        await super().async_will_remove_from_hass()

    @property
    def _laedt(self) -> bool:
        """Ob die Ladepumpe läuft. Ohne Wert gilt die wartende Phase.

        Der Rohwert, nicht die Zahl: Die Anlage meldet `0`/`1`, und daraus
        eine Fließkommazahl zu machen verlöre den Vergleich.
        """
        roh = get_oid_raw(self.coordinator, self._zustand_oid)
        if roh is None:
            return False
        return str(roh).strip().lower() in ("1", "on", "true", "ja")

    @property
    def native_value(self) -> float | None:
        ist = self.float_value
        soll = endliche_zahl(get_oid_value(self.coordinator, self._soll_oid))
        if ist is None or soll is None:
            return None
        # Eine Regel für beide Abstände: Kelvin bis zum nächsten Schaltpunkt,
        # negativ heißt überschritten. Während der Ladung ist das der Sollwert,
        # davor der Sollwert abzüglich der Hysterese.
        if self._laedt:
            return round(soll - ist, 1)
        hysterese = endliche_zahl(get_oid_value(self.coordinator, self._hysterese_oid))
        if hysterese is None:
            hysterese = self._hysterese_vorgabe
        if hysterese is None:
            return None
        return round(ist - (soll - hysterese), 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Woraus sich der Abstand ergibt."""
        return {
            "ist": self.float_value,
            "soll": endliche_zahl(get_oid_value(self.coordinator, self._soll_oid)),
            "laedt": self._laedt,
        }


class WindhagerKesselAmBusSensor(WindhagerEntity, SensorEntity):
    """Temperatur oder Leistung aus dem Status, den ein Modul vom gebundenen Kessel empfängt."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: Any, device_info: dict) -> None:
        super().__init__(coordinator, device_info)
        self._feld = device_info.get("feld") or "kesseltemperatur"
        if self._feld == "kesseltemperatur":
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
        else:
            self._attr_native_unit_of_measurement = PERCENTAGE

    @property
    def native_value(self) -> float | None:
        """Das Feld aus dem Status; leer, solange der Kessel keinen Wert meldet."""
        return (pmx_status(self.raw_value) or {}).get(self._feld)

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None
