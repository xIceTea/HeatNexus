"""Brennstoff als Entitäten: Vorrat mit Lieferdienst, Heizwert bzw. Füllmenge, Datum, Energie."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from enum import IntFlag
from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfEnergy
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .. import pelletpreis
from ..dienste import Anmelden
from ..exceptions import mit_text
from ..pelletpreis_felder import vorlauf
from ..texte import sprache_des_eintrags
from . import brennstoff, entitaetskennung, lagerraum, quellenziele
from .abgasziele import AbgasZiel
from .brennstofflauf import (
    brennstoff_unbekannt,
    einstellung,
    kesselwerte,
    liefern,
    lieferung_aendern,
    verbrauch_roh,
    vorgabe,
    vorgabe_mit_stand,
    vorrat_jetzt,
    ziele_von,
)
from .entitaeten import ZielEntitaet, je_ziel_anmelden
from .laufzeit import Sammler


class VorratMerkmal(IntFlag):
    """Merkmal des Vorrats; Home Assistant ruft `brennstoff_geliefert` nur an Zahlen mit LIEFERUNG."""

    LIEFERUNG = 1


# Wie die Eingabefelder in `services.yaml`; die Grenze hält `inf` aus Vorrat und Archiv.
HOECHST_ZAHL = 100000.0
HOECHST_SAECKE = 10000


def _zahl(*, null_erlaubt: bool = True) -> vol.All:
    return vol.All(vol.Coerce(float), vol.Range(min=0, max=HOECHST_ZAHL, min_included=null_erlaubt))


def _ganze_zahl(schluessel: str, platzhalter: str) -> Callable[[Any], int]:
    """Anzahl und Kennung sind ganz; 2,5 wird nicht still zu 2, unendlich nicht zum Überlauf.

    Der Fehler kommt übersetzt; eine Meldung von `vol.Invalid` bliebe in jeder Sprache deutsch.
    """

    def pruefen(wert: Any) -> int:
        zahl = vol.Coerce(float)(wert)
        if not zahl.is_integer():
            raise mit_text(ServiceValidationError, schluessel, **{platzhalter: wert})
        return int(zahl)

    return pruefen


_LIEFERUNG = vol.All(_ganze_zahl("lieferung_unbekannt", "lieferung"), vol.Range(min=1))


@callback
def dienst_anmelden(anmelden: Anmelden) -> None:
    """`brennstoff_geliefert` an der Zahlenplattform; `rest` ist der Vorrat vor der Lieferung."""
    anmelden(
        "brennstoff_geliefert",
        {
            vol.Required("menge"): _zahl(),
            vol.Optional("rest"): _zahl(),
            vol.Optional("preis"): _zahl(),
            vol.Optional("notiz"): vol.All(str, vol.Length(max=80)),
            vol.Optional("tag"): cv.date,
            vol.Optional("saecke"): vol.All(
                _ganze_zahl("saecke_keine_ganze_zahl", "wert"), vol.Range(min=1, max=HOECHST_SAECKE)
            ),
        },
        "async_geliefert",
        required_features=[VorratMerkmal.LIEFERUNG],
    )
    anmelden(
        "brennstoff_lieferung_aendern",
        {
            vol.Required("lieferung"): _LIEFERUNG,
            # Eine Menge von null wäre ein eingetragener Bestand, keine Lieferung mehr.
            vol.Optional("menge"): _zahl(null_erlaubt=False),
            vol.Optional("preis"): vol.Any(None, _zahl()),
            vol.Optional("notiz"): vol.All(str, vol.Length(max=80)),
            vol.Optional("tag"): cv.date,
        },
        "async_lieferung_aendern",
        required_features=[VorratMerkmal.LIEFERUNG],
    )
    anmelden(
        "brennstoff_lieferung_loeschen",
        {vol.Required("lieferung"): _LIEFERUNG},
        "async_lieferung_loeschen",
        required_features=[VorratMerkmal.LIEFERUNG],
    )
    anmelden(
        "brennstoff_verbrauch_anpassen",
        {
            vol.Required("prozent"): vol.All(
                vol.Coerce(int),
                vol.Range(
                    min=round((brennstoff.KORREKTUR_MIN - 1) * 100),
                    max=round((brennstoff.KORREKTUR_MAX - 1) * 100),
                ),
            )
        },
        "async_verbrauch_anpassen",
        required_features=[VorratMerkmal.LIEFERUNG],
    )


class SackMerkmal(IntFlag):
    """Merkmal der Sacktaste; `brennstoff_sack_zuruecknehmen` gilt nur dort."""

    RUECKNAHME = 1


@callback
def dienst_anmelden_taste(anmelden: Anmelden) -> None:
    """`brennstoff_sack_zuruecknehmen` an der Tastenplattform: ein Fehldruck von heute."""
    anmelden(
        "brennstoff_sack_zuruecknehmen",
        {},
        "async_zuruecknehmen",
        required_features=[SackMerkmal.RUECKNAHME],
    )


def gewicht_text(kg: float, sprache: str) -> str:
    """Das Sackgewicht im Namen: Punkt im Englischen, sonst Komma, ohne Nullen am Ende."""
    text = f"{kg:g}"
    return text if sprache == "en" else text.replace(".", ",")


def _nicht_in_der_zukunft(tag: date | None, heute: date) -> None:
    """Ein Liefertag nach heute ist ein Tippfehler; er landete sonst im falschen Kostenjahr."""
    if tag is not None and tag > heute:
        raise mit_text(ServiceValidationError, "lieferdatum_zukunft", tag=tag.isoformat())


def _rest_nur_heute(rest: float | None, tag: date | None, heute: date) -> None:
    """Der Rest ist der Stand beim Eintragen; an einem älteren Liefertag verfälschte er Vorrat und Korrektur."""
    if rest is not None and tag is not None and tag != heute:
        raise mit_text(ServiceValidationError, "rest_nur_heute")


class _Lager(ZielEntitaet):
    """Gemeinsamer Teil: Kessel, Lager und Befund im Archiv."""

    _ziel: AbgasZiel

    def _vorgabe(self) -> dict[str, Any]:
        s = self._sammler
        return vorgabe_mit_stand(s.coordinator, s.archiv, self._ziel) if s else {}

    def _lager(self) -> dict[str, Any]:
        s = self._sammler
        return self._vorgabe() | (s.archiv.lager(self._ziel.prefix) if s else {})

    def _befund(self) -> dict[str, Any]:
        s = self._sammler
        return (s.befund(self._ziel.device_id, "brennstoff") if s else None) or {}

    def _speichern(self, lager: dict[str, Any]) -> None:
        if (s := self._sammler) is None:
            return
        s.archiv.lager_setzen(self._ziel.prefix, lager)
        s.speichern()
        s.aktualisieren()


class BrennstoffReichweite(_Lager, SensorEntity):
    """Bis wann der Vorrat reicht; Vorrat, Verbrauch und Korrektur als Attribute."""

    _attr_device_class = SensorDeviceClass.DATE
    # Die Lieferliste nennt die Kennungen für die Dienste; in den Verlauf gehört sie nicht.
    _unrecorded_attributes = frozenset({"lieferungen"})

    def __init__(self, anlage_id: str, ziel: AbgasZiel) -> None:
        super().__init__(anlage_id, ziel)
        self._attr_unique_id = entitaetskennung.befund(ziel.device_id, "brennstoff")
        self._attr_translation_key = "befund_brennstoff"

    @property
    def native_value(self) -> date | None:
        datum = (self._befund().get("angaben") or {}).get("datum")
        return date.fromisoformat(datum) if datum else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        b = self._befund()
        a = b.get("angaben") or {}
        return {
            "status": b.get("status"),
            "verlaesslichkeit": b.get("stufe"),
            **{k: a.get(k) for k in ("bestand", "einheit", "je_tag", "korrektur")},
            "fruehestens": a.get("frueh"),
            "spaetestens": a.get("spaet"),
            **self._bestellen_bis(a),
            "lieferungen": [
                {
                    k: eintrag[k]
                    for k in ("id", "tag", "menge", "saecke", "preis", "notiz", "gemessen")
                    if k in eintrag
                }
                for eintrag in a.get("lieferungen") or []
            ],
        }

    def _bestellen_bis(self, angaben: dict[str, Any]) -> dict[str, str | None]:
        """Der Bestelltag, nur an Kesseln mit Pellets."""
        if isinstance(self._ziel, quellenziele.QuellenZiel) or (s := self._sammler) is None:
            return {}
        if self._vorgabe()["art"] != "pellets":
            return {}
        tag = pelletpreis.bestellen_bis(angaben, vorlauf(s.entry.options or {}))
        return {"bestellen_bis": tag.isoformat() if tag else None}


class BrennstoffEnergie(_Lager, RestoreEntity, SensorEntity):
    """Energie im verbrauchten Brennstoff als Zähler für das Energie-Dashboard."""

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 0

    def __init__(self, anlage_id: str, ziel: AbgasZiel) -> None:
        super().__init__(anlage_id, ziel)
        self._attr_unique_id = entitaetskennung.energie(ziel.device_id)
        self._attr_translation_key = "brennstoff_energie"
        self._stand: dict[str, Any] = {}

    @property
    def native_value(self) -> float | None:
        return self._stand.get("kwh")

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        return RestoredExtraData(self._stand)

    async def async_added_to_hass(self) -> None:
        if (daten := await self.async_get_last_extra_data()) is not None:
            self._stand = daten.as_dict()
        self._buchen()
        await super().async_added_to_hass()

    @callback
    def _stand_neu(self) -> None:
        self._buchen()
        super()._stand_neu()

    def _buchen(self) -> None:
        if (s := self._sammler) is None:
            return
        # Fehlt ein Wert des Kessels, gilt der zuletzt gelesene; auch er übersteht einen Neustart.
        werte = kesselwerte(s.coordinator, self._ziel, self._stand.get("kessel") or {})
        prefix = self._ziel.prefix
        lager = vorgabe(s.coordinator, self._ziel, werte) | s.archiv.lager(prefix)
        roh = verbrauch_roh(s.archiv, prefix, lager)
        stand = brennstoff.energie_buchen(self._stand, lager, roh, dt_util.now().date())
        self._stand = stand | {"kessel": werte}


class BrennstoffVorrat(_Lager, NumberEntity):
    """Der Vorrat im Lager; ein gezählter Stand und der Dienst `brennstoff_geliefert` lernen dazu."""

    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0.0
    _attr_native_max_value = 100000.0
    _attr_native_step = 0.01
    _attr_supported_features = VorratMerkmal.LIEFERUNG

    def __init__(self, anlage_id: str, ziel: AbgasZiel) -> None:
        super().__init__(anlage_id, ziel)
        self._attr_unique_id = entitaetskennung.vorrat(ziel.device_id)
        self._attr_translation_key = "brennstoffvorrat"

    @property
    def native_unit_of_measurement(self) -> str | None:
        return brennstoff.EINHEIT.get(self._vorgabe().get("art", "pellets"))

    @property
    def native_value(self) -> float | None:
        return (self._befund().get("angaben") or {}).get("bestand")

    async def async_set_native_value(self, value: float) -> None:
        # Ein gezählter Stand ist eine Befüllung ohne Menge: Der Rest korrigiert die Rechnung.
        await self.async_geliefert(menge=0.0, rest=float(value))

    async def async_geliefert(
        self,
        menge: float,
        rest: float | None = None,
        preis: float | None = None,
        notiz: str | None = None,
        tag: date | None = None,
        saecke: int | None = None,
    ) -> None:
        if (s := self._sammler) is None:
            return
        heute = dt_util.now().date()
        _nicht_in_der_zukunft(tag, heute)
        _rest_nur_heute(rest, tag, heute)
        if brennstoff_unbekannt(s.coordinator, s.archiv, self._ziel):
            raise mit_text(ServiceValidationError, "brennstoff_unbekannt")
        neuer_stand = liefern(
            s.archiv,
            self._ziel.prefix,
            self._vorgabe(),
            menge,
            rest,
            heute,
            preis,
            notiz,
            tag,
            saecke,
        )
        s.speichern()
        s.aktualisieren()
        # Das Warnlevel setzt den Befüllgrad auf 100 %: nicht nach einem gezählten Stand und nicht,
        # wenn eine Lieferung vor „Min“ nachgetragen ist.
        if menge > 0 and neuer_stand:
            await self._warnlevel_abgleichen()

    async def async_lieferung_aendern(self, lieferung: int, **felder: Any) -> None:
        # Nur genannte Felder ändern sich; ein genannter leerer Preis entfernt ihn.
        if (tag := felder.get("tag")) is not None:
            _nicht_in_der_zukunft(tag, dt_util.now().date())
            felder["tag"] = tag.isoformat()
        await self._korrigieren(lieferung, felder)

    async def async_lieferung_loeschen(self, lieferung: int) -> None:
        await self._korrigieren(lieferung, None)

    async def async_verbrauch_anpassen(self, prozent: int) -> None:
        """Nur die Rechnung ändert sich; an die Steuerung geht nichts."""
        if self._lager().get("von_hand"):
            raise mit_text(ServiceValidationError, "verbrauch_gezaehlt")
        if (s := self._sammler) is not None:
            lager = s.archiv.lager(self._ziel.prefix)
            self._speichern(brennstoff.mit_anpassung(lager, prozent))

    async def _korrigieren(self, lieferung: int, felder: dict[str, Any] | None) -> None:
        """Das Warnlevel setzt den Befüllgrad Lagerraum auf 100 %; deshalb nur bei der letzten Befüllung."""
        s = self._sammler
        letzte = (
            s is not None
            and brennstoff.zuletzt_eingetragen(s.archiv.lager(self._ziel.prefix)) == lieferung
        )
        vorher = self._vorrat_jetzt()
        neu_gebucht = self._lieferung_setzen(lieferung, felder)
        if letzte or neu_gebucht:
            await self._warnlevel_abgleichen(vorher)

    def _vorrat_jetzt(self) -> float | None:
        s = self._sammler
        return vorrat_jetzt(s.archiv, self._ziel.prefix, self._vorgabe()) if s else None

    async def _warnlevel_abgleichen(self, vorher: float | None = None) -> None:
        """Nach einer Lageränderung das Warnlevel Lagerraum auf den Vorrat; nur wenn er sich ändert.

        Erst ist der Vorrat gespeichert; ein Fehler an der Steuerung nimmt ihn nicht zurück.
        """
        if (s := self._sammler) is None or not self._vorgabe().get("lagerraum"):
            return
        if (jetzt := self._vorrat_jetzt()) is None or jetzt == vorher:
            return
        await lagerraum.warnlevel_setzen(s.coordinator, self._ziel.prefix, jetzt)

    def _lieferung_setzen(self, lieferung: int, neu: dict[str, Any] | None) -> bool:
        """Die Änderung ablegen; ob die Lieferung dabei neu gebucht wurde."""
        if (s := self._sammler) is None:
            return False
        lager = s.archiv.lager(self._ziel.prefix)
        # „Min“ lässt sich löschen, aber nicht ändern.
        if (nr := brennstoff.platz_der_lieferung(lager, lieferung, auch_min=neu is None)) is None:
            raise mit_text(ServiceValidationError, "lieferung_unbekannt", lieferung=lieferung)
        eintrag = lager["lieferungen"][nr]
        if (
            neu
            and neu.get("tag") not in (None, eintrag.get("tag"))
            and eintrag.get("rest") is not None
        ):
            raise mit_text(ServiceValidationError, "rest_nur_heute")
        heute = dt_util.now().date()
        neu_gebucht = lieferung_aendern(
            s.archiv, self._ziel.prefix, self._vorgabe(), nr, neu, heute
        )
        s.speichern()
        s.aktualisieren()
        return neu_gebucht


class BrennstoffEinstellung(_Lager, NumberEntity):
    """Heizwert je Lagereinheit oder, am LogWIN, Füllmenge je Anheizvorgang."""

    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 1.0
    _attr_native_max_value = 10000.0
    _attr_native_step = 1.0

    def __init__(self, anlage_id: str, ziel: AbgasZiel) -> None:
        super().__init__(anlage_id, ziel)
        self._schluessel = "fuellmenge" if ziel.ohne_leistung else "heizwert"
        self._attr_unique_id = entitaetskennung.einstellung(ziel.device_id, self._schluessel)
        self._attr_translation_key = f"brennstoff_{self._schluessel}"

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self._ziel.ohne_leistung:
            return "kg"
        return f"kWh/{brennstoff.EINHEIT.get(self._vorgabe().get('art', 'pellets'))}"

    @property
    def native_value(self) -> float | None:
        lager = self._lager()
        if self._schluessel in lager:
            return lager[self._schluessel]
        return brennstoff.HEIZWERT.get(lager.get("art", "pellets"))

    async def async_set_native_value(self, value: float) -> None:
        lager = self._sammler.archiv.lager(self._ziel.prefix) if self._sammler else {}
        self._speichern(lager | {self._schluessel: float(value)})


class BrennstoffSack(_Lager, ButtonEntity):
    """Ein Sack ist eingefüllt: Der Tageszähler der Quelle steigt um seine Masse."""

    _attr_supported_features = SackMerkmal.RUECKNAHME

    def __init__(self, anlage_id: str, ziel: Any, kg: float) -> None:
        super().__init__(anlage_id, ziel)
        self._kg = kg
        self._attr_unique_id = entitaetskennung.sack(ziel.device_id, kg)
        self._attr_translation_key = "brennstoff_sack"
        self._attr_translation_placeholders = {"gewicht": gewicht_text(kg, "de")}
        self._attr_extra_state_attributes = {"gewicht_kg": kg}

    @property
    def name(self) -> Any:
        # Home Assistant setzt Platzhalter nur in seiner eigenen Sprache ein; hier die des Eintrags.
        vorlage = super().name
        if not isinstance(vorlage, str):
            return vorlage
        eintrag = getattr(getattr(self, "platform", None), "config_entry", None)
        sprache = sprache_des_eintrags(self.hass, eintrag) if self.hass else "de"
        text = gewicht_text(self._kg, sprache)
        return vorlage.replace("{gewicht}", text).replace(gewicht_text(self._kg, "de"), text)

    def _zaehler_setzen(self, neu: dict[str, float]) -> None:
        if (s := self._sammler) is None:
            return
        for tag, wert in neu.items():
            s.archiv.zaehler_setzen(self._ziel.prefix, tag, wert)
        s.speichern()
        s.aktualisieren()

    async def async_press(self) -> None:
        if (s := self._sammler) is None:
            return
        zaehler = s.archiv.zaehler(self._ziel.prefix)
        self._zaehler_setzen(brennstoff.sack_buchen(zaehler, dt_util.now().date(), self._kg / 1000))

    async def async_zuruecknehmen(self) -> None:
        if (s := self._sammler) is None:
            return
        zaehler = s.archiv.zaehler(self._ziel.prefix)
        neu = brennstoff.sack_zuruecknehmen(zaehler, dt_util.now().date(), self._kg / 1000)
        if neu is None:
            raise mit_text(ServiceValidationError, "sack_nicht_zurueck")
        self._zaehler_setzen(neu)


@callback
def anmelden_taste(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    """Je Quelle mit Säcken eine Taste je Sackgröße."""
    je_ziel_anmelden(
        hass,
        entry,
        add,
        quellenziele.brennstoff,
        lambda s, z: [BrennstoffSack(s.anlage_id, z, kg) for kg in z.saecke],
    )


@callback
def anmelden_sensor(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    """Je Kessel mit Lager das Datum „reicht bis“ und der Energiezähler."""
    je_ziel_anmelden(
        hass,
        entry,
        add,
        ziele_von,
        lambda s, z: [BrennstoffReichweite(s.anlage_id, z), BrennstoffEnergie(s.anlage_id, z)],
    )


@callback
def anmelden_number(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    """Je Kessel mit Lager Vorrat und Heizwert bzw. Füllmenge."""
    je_ziel_anmelden(hass, entry, add, ziele_von, _zahlen)


def _zahlen(sammler: Sammler, ziel: AbgasZiel) -> list[Any]:
    """Der Vorrat immer; Heizwert bzw. Füllmenge nur, wo die Rechnung sie braucht."""
    zahlen: list[Any] = [BrennstoffVorrat(sammler.anlage_id, ziel)]
    if einstellung(sammler.coordinator, ziel):
        zahlen.append(BrennstoffEinstellung(sammler.anlage_id, ziel))
    return zahlen
