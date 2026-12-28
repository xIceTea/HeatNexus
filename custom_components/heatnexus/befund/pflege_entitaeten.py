"""Pflege als Entitäten: Termin als Datumssensor, letzte Erledigung als Datum, Taste am LogWIN."""

from __future__ import annotations

from datetime import date
from enum import IntFlag
from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.components.date import DateEntity
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util
import voluptuous as vol

from ..dienste import Anmelden
from ..exceptions import mit_text
from . import entitaetskennung, pflege
from .entitaeten import ZielEntitaet, je_ziel_anmelden
from .pflegelauf import ziele_mit_entitaet
from .pflegeziele import Ziel


class PflegeMerkmal(IntFlag):
    """Merkmal des Pflegedatums; die Dienste für Erledigungen gelten nur dort."""

    ERLEDIGUNG = 1


@callback
def dienst_anmelden(anmelden: Anmelden) -> None:
    """An der Datumsplattform: einen Tag der Erledigungen durch den richtigen ersetzen oder löschen."""
    anmelden(
        "pflege_erledigung_aendern",
        {vol.Required("tag"): cv.date, vol.Required("neuer_tag"): cv.date},
        "async_erledigung_aendern",
        required_features=[PflegeMerkmal.ERLEDIGUNG],
    )
    anmelden(
        "pflege_erledigung_loeschen",
        {vol.Required("tag"): cv.date},
        "async_erledigung_loeschen",
        required_features=[PflegeMerkmal.ERLEDIGUNG],
    )


class _Pflege(ZielEntitaet):
    """Gemeinsamer Teil: Pflegestand des Ziels im Archiv."""

    _ziel: Ziel

    def _eintrag(self) -> dict[str, Any]:
        s = self._sammler
        return s.archiv.pflege_eintrag(self._ziel.prefix, self._ziel.pflege.art) if s else {}

    def _zuletzt_setzen(self, tag: date, quelle: str) -> None:
        self._eintrag_setzen(pflege.zuletzt_gesetzt(self._eintrag(), tag.isoformat(), quelle))

    def _eintrag_setzen(self, eintrag: dict[str, Any]) -> None:
        if (s := self._sammler) is None:
            return
        s.archiv.pflege_setzen(self._ziel.prefix, self._ziel.pflege.art, eintrag)
        s.speichern()
        s.aktualisieren()


class PflegeTermin(_Pflege, SensorEntity):
    """Wann die Pflege fällig ist; Rest, Abnahme und Verlässlichkeit als Attribute."""

    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, anlage_id: str, ziel: Ziel) -> None:
        super().__init__(anlage_id, ziel)
        self._attr_unique_id = pflege.befund_kennung(ziel.device_id, f"pflege_{ziel.pflege.art}")
        self._attr_translation_key = f"befund_pflege_{ziel.pflege.art}"

    @property
    def _befund(self) -> dict[str, Any]:
        s = self._sammler
        art = f"pflege_{self._ziel.pflege.art}"
        return (s.befund(self._ziel.device_id, art) if s else None) or {}

    @property
    def native_value(self) -> date | None:
        datum = (self._befund.get("angaben") or {}).get("datum")
        return date.fromisoformat(datum) if datum else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        b = self._befund
        a = b.get("angaben") or {}
        selbst = self._ziel.pflege.weise == pflege.SELBST
        felder = ("rest_kg", "kg_je_tag") if selbst else ("rest_h", "abnahme_je_tag")
        if self._ziel.pflege.turnus_monate:
            felder += ("grenze",)
        return {
            "status": b.get("status"),
            "verlaesslichkeit": b.get("stufe"),
            **{feld: a.get(feld) for feld in felder},
            "zuletzt": a.get("zuletzt"),
        }


def nicht_in_der_zukunft(tag: date) -> None:
    """Eine Erledigung nach heute ist ein Tippfehler."""
    if tag > dt_util.now().date():
        raise mit_text(ServiceValidationError, "erledigung_zukunft", tag=tag.isoformat())


class PflegeZuletzt(_Pflege, DateEntity):
    """Wann die Pflege zuletzt erledigt wurde, der jüngste Tag der Liste.

    Setzen trägt immer eine Erledigung ein und ersetzt keine: So geht kein Eintrag verloren.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_supported_features = PflegeMerkmal.ERLEDIGUNG

    def __init__(self, anlage_id: str, ziel: Ziel) -> None:
        super().__init__(anlage_id, ziel)
        self._attr_unique_id = entitaetskennung.pflege_teil(
            ziel.device_id, ziel.pflege.art, "zuletzt"
        )
        self._attr_translation_key = f"pflege_{ziel.pflege.art}_zuletzt"

    @property
    def native_value(self) -> date | None:
        zuletzt = self._eintrag().get("zuletzt")
        return date.fromisoformat(zuletzt) if zuletzt else None

    async def async_set_value(self, value: date) -> None:
        nicht_in_der_zukunft(value)
        if self._ziel.pflege.weise == pflege.LAUFZEIT:
            heute, intervall = dt_util.now().date(), self._ziel.max_feld
            neu = pflege.laufzeit_nachgetragen(self._eintrag(), value, heute, intervall)
            self._eintrag_setzen(neu)
            return
        self._zuletzt_setzen(value, "nachgetragen")

    def _eintrag_mit(self, tag: date) -> dict[str, Any]:
        """Der Pflegestand, wenn der Tag darin als Erledigung steht."""
        eintrag = self._eintrag()
        if not pflege.erledigung_bekannt(eintrag, tag.isoformat()):
            raise mit_text(ServiceValidationError, "erledigung_unbekannt", tag=tag.isoformat())
        return eintrag

    async def async_erledigung_aendern(self, tag: date, neuer_tag: date) -> None:
        """Einen falschen Tag durch den richtigen ersetzen."""
        nicht_in_der_zukunft(neuer_tag)
        eintrag, alt = self._eintrag_mit(tag), tag.isoformat()
        if self._ziel.pflege.weise == pflege.LAUFZEIT:
            heute, intervall = dt_util.now().date(), self._ziel.max_feld
            neu = pflege.laufzeit_geaendert(eintrag, alt, neuer_tag, heute, intervall)
        else:
            neu = pflege.erledigung_geaendert(eintrag, alt, neuer_tag.isoformat())
        self._eintrag_setzen(neu)

    async def async_erledigung_loeschen(self, tag: date) -> None:
        eintrag, alt = self._eintrag_mit(tag), tag.isoformat()
        if self._ziel.pflege.weise == pflege.LAUFZEIT:
            heute = dt_util.now().date()
            neu = pflege.laufzeit_geloescht(eintrag, alt, heute, self._ziel.max_feld)
        else:
            neu = pflege.erledigung_entfernt(eintrag, alt)
        self._eintrag_setzen(neu)


class PflegeErledigt(_Pflege, ButtonEntity):
    """Pflege ohne Zähler der Steuerung: die Taste trägt heute als letzte Erledigung ein.

    Nach Laufzeit setzt sie dazu den Rest auf das Intervall.
    """

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, anlage_id: str, ziel: Ziel) -> None:
        super().__init__(anlage_id, ziel)
        self._attr_unique_id = entitaetskennung.pflege_teil(
            ziel.device_id, ziel.pflege.art, "erledigt"
        )
        self._attr_translation_key = f"pflege_{ziel.pflege.art}_erledigt"

    async def async_press(self) -> None:
        heute = dt_util.now().date()
        if self._ziel.pflege.weise == pflege.LAUFZEIT:
            self._eintrag_setzen(
                pflege.laufzeit_erledigt(self._eintrag(), heute, self._ziel.max_feld)
            )
            return
        self._zuletzt_setzen(heute, "taste")


class PflegeRest(_Pflege, NumberEntity):
    """Betriebsstunden bis zur Reinigung; setzen bucht keine Erledigung."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0.0
    _attr_native_max_value = 10000.0
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = UnitOfTime.HOURS

    def __init__(self, anlage_id: str, ziel: Ziel) -> None:
        super().__init__(anlage_id, ziel)
        self._attr_unique_id = entitaetskennung.pflege_teil(ziel.device_id, ziel.pflege.art, "rest")
        self._attr_translation_key = f"pflege_{ziel.pflege.art}_rest"

    @property
    def native_value(self) -> float | None:
        # Gezählt wird auf den Takt genau; angezeigt und eingestellt werden ganze Stunden.
        rest = pflege.zahl(self._eintrag().get("rest"))
        return None if rest is None else round(rest)

    async def async_set_native_value(self, value: float) -> None:
        heute = dt_util.now().date()
        neu = pflege.laufzeit_gesetzt(self._eintrag(), float(value), heute, self._ziel.max_feld)
        self._eintrag_setzen(neu)


def _taste(anlage_id: str, ziel: Ziel) -> list[PflegeErledigt]:
    mit_taste = ziel.pflege.weise in (pflege.KALENDER, pflege.LAUFZEIT)
    return [PflegeErledigt(anlage_id, ziel)] if mit_taste else []


@callback
def anmelden_sensor(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    """Je Pflege einen Datumssensor mit dem Termin."""
    je_ziel_anmelden(
        hass, entry, add, ziele_mit_entitaet, lambda s, z: [PflegeTermin(s.anlage_id, z)]
    )


@callback
def anmelden_datum(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    """Je Pflege ein Datum der letzten Erledigung; was der Kessel selbst erledigt, trägt niemand ein."""
    je_ziel_anmelden(
        hass,
        entry,
        add,
        ziele_mit_entitaet,
        lambda s, z: [PflegeZuletzt(s.anlage_id, z)] if z.pflege.weise != pflege.SELBST else [],
    )


@callback
def anmelden_taste(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    """Eine Taste je Pflege ohne Zähler."""
    je_ziel_anmelden(hass, entry, add, ziele_mit_entitaet, lambda s, z: _taste(s.anlage_id, z))


@callback
def anmelden_zahl(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    """Je Pflege nach Laufzeit eine Zahl für den Rest."""
    je_ziel_anmelden(
        hass,
        entry,
        add,
        ziele_mit_entitaet,
        lambda s, z: [PflegeRest(s.anlage_id, z)] if z.pflege.weise == pflege.LAUFZEIT else [],
    )
