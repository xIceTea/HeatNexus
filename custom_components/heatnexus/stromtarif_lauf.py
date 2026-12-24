"""Lieferung des lokalen Stromtarifs an die Wärmepumpe: Bedingungen, Selbstprüfung, Neutralstellen.

Ohne Home Assistant: Der Takt bekommt Zustand der Preis-Entität, Uhrzeit und Laufzeit übergeben.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
import logging
import time
from typing import Any

from . import stromtarif as rechnung

_LOGGER = logging.getLogger(__name__)

FCT_TYPE = 27
MARKTPREIS, KATEGORIE, MINIMUM = "59/102", "59/103", "59/104"
GESCHRIEBEN = (MARKTPREIS, KATEGORIE, MINIMUM)
ENERGY_PILOT, BETRIEBSWAHL = "60/5", "59/99"
# Betriebswahl Energy Pilot: 2 Variable Stromtarife, 3 PV-Überschuss und variable Stromtarife.
TARIF_BETRIEB = (2, 3)
TARIFLISTE = "/api/1.0/ElectricityTariff/list"
TAKT = timedelta(seconds=60)
# Preis-Integrationen melden beim Start oft `unavailable`; so lange gilt ein Ausfall nicht.
ANLAUF_S = 600.0
# Ohne `step` in den Metadaten darf der zurückgelesene Preis so weit abweichen.
TOLERANZ_OHNE_STEP = 1.0
# Die Steuerung übernimmt einen geschriebenen Wert nicht immer bis zum nächsten Lesen.
RUECKLESEN_VERSUCHE = 3
RUECKLESEN_PAUSE_S = 1.0
# So viele Takte in Folge darf die Selbstprüfung an vorübergehenden Fehlern scheitern.
PRUEFVERSUCHE = 5
# Adresse fehlt; jeder andere Status beim Lesen der Metadaten gilt als vorübergehend.
FEHLT = (404, 409)
# Beim Beenden höchstens so lange auf einen laufenden Takt warten, dann bricht er ab.
# Eine einzelne Anfrage an die Steuerung kann bis zu `ANFRAGE_TIMEOUT` dauern.
BEENDEN_WARTEN_S = 10.0
_KEIN_ZUSTAND = (None, "", "unavailable", "unknown")

# Gründe eines Takts, für Diagnose und Protokoll.
LIEFERT = "liefert"
GRUND_BEDINGUNG = "energy_pilot_ohne_tarif"
GRUND_TOUCH = "bediengeraet_versorgt"
GRUND_KEIN_DIENST = "bediengeraet_ohne_tarifdienst"
GRUND_LISTE = "tarifliste_nicht_lesbar"
GRUND_LESEN = "bedingung_nicht_lesbar"
GRUND_ANLAUF = "quelle_startet"
GRUND_QUELLE = "quelle_aus"
GRUND_GESTOPPT = "pruefung_fehlgeschlagen"
GRUND_SCHREIBEN = "schreibfehler"
GRUND_LAEUFT = "takt_laeuft"
GRUND_KEINE_WAERMEPUMPE = "keine_waermepumpe"
GRUND_PRUEFUNG_WIEDERHOLT = "pruefung_wiederholt"
GRUND_BEENDET = "beendet"
GRUND_UMSTELLUNG = "energy_pilot_umstellung"
GRUND_NACHHOLEN = "neutral_nachholen"

# Woher die Wärmepumpe ihre Preise hat, als Zustand des Sensors „Preisquelle“.
QUELLE_HA = "home_assistant"
QUELLE_BEDIENGERAET = "bediengeraet"
QUELLE_KEINE = "keine"
QUELLE_AUS = "aus"


@dataclass(frozen=True)
class Quelle:
    """Zustand und Attribute der Preis-Entität in diesem Augenblick."""

    zustand: str | None
    einheit: str | None
    daten: Any


def praefix_der_waermepumpe(beschreibungen: Iterable[Mapping]) -> str | None:
    """Knoten und Funktion der Wärmepumpe mit Energy Pilot, als `/1/<knoten>/<fct>`."""
    for b in beschreibungen:
        if b.get("fct_type") != FCT_TYPE:
            continue
        teile = str(b.get("oid") or "").strip("/").split("/")
        if len(teile) >= 3:
            return "/" + "/".join(teile[:3])
    return None


def preisquelle(lieferung: Lieferung | None) -> str | None:
    """Woher die Wärmepumpe ihre Preise hat; `None` bis zum ersten Takt."""
    if lieferung is None or lieferung.beendet:
        return QUELLE_AUS
    if lieferung.grund is None:
        return None
    if lieferung.grund == LIEFERT:
        return QUELLE_HA
    if lieferung.grund == GRUND_TOUCH:
        return QUELLE_BEDIENGERAET
    return QUELLE_KEINE


def _ganzzahl(wert) -> int | None:
    try:
        return int(float(wert))
    except (TypeError, ValueError):
        return None


def _zahl(wert) -> float | None:
    try:
        return float(str(wert).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _abgelehnt(fehler: Exception) -> bool:
    """Die Anlage hat den Wert mit 4xx abgewiesen; Zeitüberschreitung und 5xx sind vorübergehend."""
    return getattr(fehler, "translation_key", None) == "wert_abgelehnt"


class Lieferung:
    """Ein Takt je Minute liefert Marktpreis, Kategorie und Tagesminimum an eine Wärmepumpe."""

    def __init__(
        self,
        client,
        zone: tzinfo,
        tage: dict | None = None,
        ausstehend: bool = False,
        nur_neutral: bool = False,
    ) -> None:
        self.client = client
        # Ein Neutralstellen ist gescheitert oder ausgelassen; gespeichert, bis es gelingt.
        self.ausstehend = ausstehend
        # Die Lieferung ist ausgeschaltet; offen ist nur noch das Neutralstellen.
        self.nur_neutral = nur_neutral
        # Erst nach dem vollständigen Einlesen bekannt; bis dahin wird je Takt neu gesucht.
        self.praefix: str | None = None
        self.zone = zone
        # Vollständige Tageslisten je Ortstag: [[Beginn in UTC, Preis], …].
        self.tage: dict[str, list[list]] = dict(tage or {})
        self.tage_geaendert = False
        self.gestoppt: str | None = None
        self.geprueft = False
        self.fehlversuche = 0
        self.reparatur_offen = False
        self.metadaten: dict[str, dict] = {}
        self.pruefung: dict[str, Any] = {}
        # None: seit dem Start unbekannt, ob die Werte in der Anlage von hier stammen.
        self.zuletzt_geliefert: bool | None = None
        self.geliefert_um: float | None = None
        self.quelle_gemeldet = False
        self.letzter: dict[str, Any] = {}
        # Die letzte Tarifliste war leer: Die Werte in der Anlage kann nur HeatNexus setzen.
        self.zustaendig = False
        self.beendet = False
        # Beim Beenden lief eine Umstellung des Energy Pilot; ihr Ende holt das Neutralstellen nach.
        self.neutral_offen = False
        self._sperre = asyncio.Lock()
        self._laufender: asyncio.Task | None = None
        self._gemeldet: str | None = None
        # Grund des letzten abgeschlossenen Takts; `letzter` ist während eines Takts unvollständig.
        self.grund: str | None = None

    def _oid(self, gnmn: str) -> str:
        return f"{self.praefix}/{gnmn}/0"

    async def takt(self, quelle: Quelle | None, jetzt: datetime, seit_start: float) -> str:
        """Ein Takt; ein zweiter startet nicht, solange der vorige läuft."""
        if self._sperre.locked():
            return GRUND_LAEUFT
        async with self._sperre:
            if self.beendet:
                return GRUND_BEENDET
            self.letzter = {"zeit": jetzt.isoformat()}
            self._laufender = asyncio.current_task()
            try:
                grund = await self._takt(quelle, jetzt, seit_start)
            finally:
                self._laufender = None
        self.letzter["grund"] = grund
        self.grund = grund
        self._protokollieren(grund)
        return grund

    async def _takt(self, quelle: Quelle | None, jetzt: datetime, seit_start: float) -> str:
        if getattr(self.client, "energy_pilot_umstellung", False):
            # `50/59` steht auf Einstellen; erst nach dem Zurückstellen wird wieder gelesen und geschrieben.
            return GRUND_UMSTELLUNG
        if self.gestoppt:
            if self.zuletzt_geliefert:
                # Das Neutralstellen beim Stopp ist gescheitert.
                await self._neutral()
            return GRUND_GESTOPPT
        self.praefix = self.praefix or praefix_der_waermepumpe(self.client.devices or [])
        if self.praefix is None:
            return GRUND_KEINE_WAERMEPUMPE
        liste = await self._tarifliste()
        if liste in (GRUND_TOUCH, GRUND_KEIN_DIENST):
            self.zustaendig = False
        if liste == GRUND_TOUCH:
            # Das Bediengerät liefert selbst; seine Werte bleiben unberührt.
            self.zuletzt_geliefert = False
            self.ausstehend = False
        if liste:
            return liste
        if self.nur_neutral:
            await self._neutral()
            return GRUND_NACHHOLEN
        self.zustaendig = True
        bedingung = await self._bedingung()
        if bedingung:
            if bedingung == GRUND_BEDINGUNG:
                await self._neutral()
            return bedingung
        werte = self._werte(quelle, jetzt)
        if werte is None:
            if not self.quelle_gemeldet and seit_start < ANLAUF_S:
                return GRUND_ANLAUF
            await self._neutral()
            return GRUND_QUELLE
        if not self.geprueft and (fehler := await self._metadaten_pruefen()):
            return await self._pruefung_gescheitert(*fehler)
        return await self._schreiben(werte)

    async def _tarifliste(self) -> str | None:
        """`None`, wenn das Bediengerät einen Tarifdienst ohne Tarif führt; sonst der Grund."""
        try:
            daten, status = await self.client._get(f"{self.client.basis}{TARIFLISTE}")
        except Exception as fehler:
            _LOGGER.debug("Tarifliste des Bediengeräts nicht lesbar: %s", fehler)
            return GRUND_LISTE
        self.letzter["tarifliste"] = status
        if status == 404:
            return GRUND_KEIN_DIENST
        if (
            status != 200
            or not isinstance(daten, Mapping)
            or not isinstance(daten.get("data"), list)
        ):
            return GRUND_LISTE
        return GRUND_TOUCH if daten["data"] else None

    async def _bedingung(self) -> str | None:
        """`None`, wenn Energy Pilot aktiv ist und die Betriebswahl variable Tarife nutzt."""
        pilot = _ganzzahl(await self.client.nachlesen(self._oid(ENERGY_PILOT)))
        betrieb, unbekannt = await self._betriebswahl()
        self.letzter["bedingung"] = {ENERGY_PILOT: pilot, BETRIEBSWAHL: betrieb or unbekannt}
        if unbekannt:
            return GRUND_BEDINGUNG
        if pilot is None or betrieb is None:
            return GRUND_LESEN
        return None if pilot == 1 and betrieb in TARIF_BETRIEB else GRUND_BEDINGUNG

    async def _betriebswahl(self) -> tuple[int | None, str | None]:
        """`59/99` Betriebswahl Energy Pilot; 404 heißt wie im Hersteller-Stack: Energy Pilot aus.

        Bei `60/5` Energy Pilot aktivieren = 0 kennt das Modul die Adresse nicht.
        """
        try:
            daten, status = await self.client._get(
                f"{self.client.basis}/api/1.0/datapoint{self._oid(BETRIEBSWAHL)}"
            )
        except Exception as fehler:
            _LOGGER.debug("Betriebswahl Energy Pilot nicht lesbar: %s", fehler)
            return None, None
        if status == 404:
            return None, "unbekannt"
        if status != 200 or not isinstance(daten, Mapping):
            return None, None
        return _ganzzahl(daten.get("value")), None

    def _werte(self, quelle: Quelle | None, jetzt: datetime) -> rechnung.Werte | None:
        if quelle is None or quelle.zustand in _KEIN_ZUSTAND:
            self.letzter["quelle"] = "kein_zustand"
            return None
        self.quelle_gemeldet = True
        umrechnung = rechnung.faktor(quelle.einheit)
        if umrechnung is None or not isinstance(quelle.daten, list):
            self.letzter["quelle"] = f"einheit_oder_data_fehlt: {quelle.einheit!r}"
            return None
        stunden = rechnung.stundenmittel(rechnung.eintraege_lesen(quelle.daten, umrechnung))
        heute = jetzt.astimezone(self.zone).date()
        tag = self._tag_festhalten(stunden, heute)
        if tag is None:
            self.letzter["quelle"] = "tagesliste_unvollstaendig"
            return None
        werte = rechnung.werte_jetzt(tag, jetzt)
        if werte is None:
            self.letzter["quelle"] = "laufende_stunde_fehlt"
        return werte

    def _tag_festhalten(
        self, stunden: list[rechnung.Stunde], heute
    ) -> list[rechnung.Stunde] | None:
        """Vollständige Tage aus der Quelle merken; fehlt heute dort etwas, gilt die gemerkte Liste."""
        for tag in (heute, heute + timedelta(days=1)):
            if (liste := rechnung.tag_vollstaendig(stunden, tag, self.zone)) is None:
                continue
            gespeichert = [[s.beginn.isoformat(), s.preis] for s in liste]
            if self.tage.get(tag.isoformat()) != gespeichert:
                self.tage[tag.isoformat()] = gespeichert
                self.tage_geaendert = True
        for alt in [t for t in self.tage if t < heute.isoformat()]:
            del self.tage[alt]
            self.tage_geaendert = True
        gemerkt = self.tage.get(heute.isoformat())
        if not gemerkt:
            return None
        return [rechnung.Stunde(datetime.fromisoformat(b).astimezone(UTC), p) for b, p in gemerkt]

    async def _metadaten_pruefen(self) -> tuple[str, bool] | None:
        """Vor dem ersten Schreiben prüfen, dass jede Adresse da und beschreibbar ist.

        Zurück kommen Grund und ob der Fehler dauerhaft ist.
        """
        for gnmn in GESCHRIEBEN:
            try:
                daten, status = await self.client._get(
                    f"{self.client.basis}/api/1.0/datapoint{self._oid(gnmn)}"
                )
            except Exception as fehler:
                return f"{gnmn}: {str(fehler) or type(fehler).__name__}", False
            if status != 200 or not isinstance(daten, Mapping):
                return f"{gnmn}: HTTP {status}", status in FEHLT
            self.metadaten[gnmn] = {
                k: daten.get(k)
                for k in ("writeProt", "typeId", "unitId", "unit", "step", "minValue", "maxValue")
            }
            if daten.get("writeProt") in (True, "true", 1):
                return f"{gnmn}: schreibgeschuetzt", True
        return None

    async def _pruefung_gescheitert(self, fehler: str, dauerhaft: bool) -> str:
        """Dauerhaft oder zu oft in Folge: stoppen; sonst prüft der nächste Takt erneut."""
        self.fehlversuche += 1
        if dauerhaft or self.fehlversuche >= PRUEFVERSUCHE:
            return await self._stoppen(fehler)
        self.letzter["pruefung"] = fehler
        return GRUND_PRUEFUNG_WIEDERHOLT

    def _preistext(self, gnmn: str, preis: float) -> str:
        """Der Preis in den Grenzen, die der Datenpunkt meldet."""
        meta = self.metadaten.get(gnmn) or {}
        grenzen = _zahl(meta.get("minValue")), _zahl(meta.get("maxValue"))
        return rechnung.als_text(rechnung.kappen(preis, *grenzen))

    async def _schreiben(self, werte: rechnung.Werte) -> str:
        texte = {
            MARKTPREIS: self._preistext(MARKTPREIS, werte.marktpreis),
            KATEGORIE: str(werte.kategorie),
            MINIMUM: self._preistext(MINIMUM, werte.tagesminimum),
        }
        ergebnis: dict[str, str] = {}
        abgelehnt: list[str] = []
        for gnmn, text in texte.items():
            if self.beendet:
                return GRUND_BEENDET
            try:
                await self.client.update(self._oid(gnmn), text)
            except Exception as fehler:
                ergebnis[gnmn] = str(fehler) or type(fehler).__name__
                if _abgelehnt(fehler):
                    abgelehnt.append(gnmn)
            else:
                ergebnis[gnmn] = "ok"
                self.zuletzt_geliefert = True
        if self.beendet:
            return GRUND_BEENDET
        self.letzter["geschrieben"] = texte
        self.letzter["ergebnis"] = ergebnis
        if not self.geprueft:
            ablehnung = await self._zuruecklesen(texte, ergebnis, abgelehnt)
            if self.beendet:
                return GRUND_BEENDET
            if ablehnung:
                return await self._pruefung_gescheitert(*ablehnung)
            self.geprueft = True
            self.fehlversuche = 0
        if any(e != "ok" for e in ergebnis.values()):
            return GRUND_SCHREIBEN
        self.geliefert_um = time.monotonic()
        return LIEFERT

    async def _zuruecklesen(
        self, texte: dict[str, str], ergebnis: dict[str, str], abgelehnt: list[str]
    ) -> tuple[str, bool] | None:
        """Erster Takt: jede Antwort und jeden zurückgelesenen Wert gegen das Geschriebene halten."""
        zurueck: dict[str, str | None] = {}
        if abgelehnt:
            fehler: tuple[str, bool] | None = (f"{abgelehnt[0]}: abgelehnt", True)
        elif offen := [g for g, e in ergebnis.items() if e != "ok"]:
            fehler = (f"{offen[0]}: {ergebnis[offen[0]]}", False)
        else:
            fehler = await self._werte_zuruecklesen(texte, zurueck)
        self.pruefung = {
            "metadaten": self.metadaten,
            "geschrieben": texte,
            "antwort": ergebnis,
            "zurueckgelesen": zurueck,
            "ergebnis": fehler[0] if fehler else "bestanden",
        }
        return fehler

    async def _werte_zuruecklesen(
        self, texte: dict[str, str], zurueck: dict[str, str | None]
    ) -> tuple[str, bool] | None:
        """Abweichende Werte nach kurzer Pause erneut lesen; nicht lesbar gilt als vorübergehend."""
        offen = dict(texte)
        for versuch in range(RUECKLESEN_VERSUCHE):
            if versuch:
                await asyncio.sleep(RUECKLESEN_PAUSE_S)
            for gnmn, text in list(offen.items()):
                zurueck[gnmn] = await self.client.nachlesen(self._oid(gnmn))
                if self._abweichung(gnmn, text, zurueck[gnmn]) is None:
                    del offen[gnmn]
                if self.beendet:
                    break
            if not offen or self.beendet:
                break
        if not offen:
            return None
        gnmn, text = next(iter(offen.items()))
        fehler = self._abweichung(gnmn, text, zurueck.get(gnmn)) or gnmn
        return fehler, _zahl(zurueck.get(gnmn)) is not None

    def _abweichung(self, gnmn: str, text: str, zurueck: str | None) -> str | None:
        geschrieben, gelesen = _zahl(text), _zahl(zurueck)
        # Keine Zahl (z. B. ein Platzhalter „---“) ist keine Ablehnung, sondern nicht lesbar.
        if gelesen is None or geschrieben is None:
            return f"{gnmn}: nicht_lesbar"
        if gnmn == KATEGORIE:
            return (
                None if _ganzzahl(zurueck) == int(geschrieben) else f"{gnmn}: {zurueck} != {text}"
            )
        step = _zahl((self.metadaten.get(gnmn) or {}).get("step"))
        toleranz = step if step and step > 0 else TOLERANZ_OHNE_STEP
        if abs(gelesen - geschrieben) > toleranz + 1e-9:
            return f"{gnmn}: {zurueck} != {text}"
        return None

    async def _stoppen(self, fehler: str) -> str:
        """Nicht weiter schreiben, einmal neutral stellen und eine Reparaturmeldung verlangen."""
        self.gestoppt = fehler
        self.reparatur_offen = True
        self.fehlversuche = 0
        # Auch ohne Metadaten von `59/103` Preiskategorie: Sie kann aus einem früheren Lauf stammen.
        await self._neutral()
        _LOGGER.warning("Stromtarif an %s gestoppt: %s", self.praefix, fehler)
        return GRUND_GESTOPPT

    async def _neutral(self) -> None:
        """`59/103` Preiskategorie = 1, sofern die Werte in der Anlage von hier stammen könnten."""
        self.geliefert_um = None
        if self.zuletzt_geliefert is False and not self.ausstehend:
            return
        oid = self._oid(KATEGORIE)
        if self.zuletzt_geliefert is None:
            gelesen = await self.client.nachlesen(oid)
            if gelesen is None:
                return
            if _ganzzahl(gelesen) == rechnung.MITTEL:
                self.zuletzt_geliefert = False
                self.ausstehend = False
                return
        try:
            await self.client.update(oid, str(rechnung.MITTEL))
        except Exception as fehler:
            # Der nächste Takt versucht es erneut.
            self.letzter["neutral"] = str(fehler)
            if self.nur_neutral and _abgelehnt(fehler):
                self._ablehnung_zaehlen()
            return
        self.letzter["neutral"] = "ok"
        self.zuletzt_geliefert = False
        self.ausstehend = False

    def _ablehnung_zaehlen(self) -> None:
        """Weist die Anlage das nachgeholte Neutralstellen immer wieder ab, endet der Versuch."""
        self.fehlversuche += 1
        if self.fehlversuche >= PRUEFVERSUCHE:
            _LOGGER.warning("Preiskategorie an %s nicht neutral: abgelehnt", self.praefix)
            self.ausstehend = False

    async def beenden(self) -> None:
        """Beim Entladen oder Stopp: laufenden Takt abwarten, dann einmal neutral stellen."""
        self.beendet = True
        self.geliefert_um = None
        self.ausstehend = self.ausstehend or self._von_hier()
        gesperrt = await self._takt_anhalten()
        try:
            # Steht `50/59` noch auf Einstellen, nimmt die Wärmepumpe `59/103` nicht an.
            if getattr(self.client, "energy_pilot_umstellung", False):
                self.neutral_offen = True
            else:
                await self._einmal_neutral()
        finally:
            if gesperrt:
                self._sperre.release()

    async def nach_der_umstellung(self) -> None:
        """Ein beim Beenden ausgelassenes Neutralstellen nachholen; gilt auch nach dem Beenden."""
        if not self.neutral_offen:
            return
        self.neutral_offen = False
        gesperrt = await self._takt_anhalten()
        try:
            await self._einmal_neutral()
        finally:
            if gesperrt:
                self._sperre.release()

    async def vor_der_umstellung(self, neutral: bool, beginnen: Callable[[], None]) -> None:
        """Laufenden Takt abwarten, bei `neutral` `59/103` Preiskategorie = 1, dann `beginnen()`."""
        gesperrt = await self._takt_anhalten()
        try:
            if neutral:
                self.letzter.pop("neutral", None)
                await self._einmal_neutral()
                if self.letzter.get("neutral") not in (None, "ok"):
                    _LOGGER.warning(
                        "Preiskategorie an %s nicht neutral: %s",
                        self.praefix,
                        self.letzter["neutral"],
                    )
            beginnen()
        finally:
            if gesperrt:
                self._sperre.release()

    async def _takt_anhalten(self) -> bool:
        """Die Sperre des Takts holen; hängt ein Takt länger, wird er abgebrochen."""
        gesperrt = await self._sperre_holen()
        if not gesperrt and self._laufender is not None:
            # Ein PUT, der noch unterwegs ist, käme sonst nach dem Neutralstellen an.
            _LOGGER.debug("Stromtarif an %s: laufender Takt abgebrochen", self.praefix)
            self._laufender.cancel()
            gesperrt = await self._sperre_holen()
        return gesperrt

    async def _sperre_holen(self) -> bool:
        try:
            async with asyncio.timeout(BEENDEN_WARTEN_S):
                await self._sperre.acquire()
        except TimeoutError:
            return False
        return True

    def _von_hier(self) -> bool:
        """Ob die Werte in der Anlage von hier stammen können; unbekannt nur ohne Tarif am Bediengerät."""
        if self.praefix is None:
            return False
        return self.zustaendig if self.zuletzt_geliefert is None else self.zuletzt_geliefert

    async def _einmal_neutral(self) -> None:
        if not self._von_hier():
            return
        self.ausstehend = True
        self.letzter.pop("neutral", None)
        await self._neutral()
        if self.letzter.get("neutral") not in (None, "ok"):
            _LOGGER.debug("Preiskategorie beim Beenden nicht zurückgesetzt: %s", self.letzter)
        self.zuletzt_geliefert = False

    def _protokollieren(self, grund: str) -> None:
        """Fehler einmal je Änderung protokollieren, nicht jede Minute."""
        if grund == self._gemeldet:
            return
        self._gemeldet = grund
        if grund in (
            GRUND_SCHREIBEN,
            GRUND_LISTE,
            GRUND_LESEN,
            GRUND_QUELLE,
            GRUND_PRUEFUNG_WIEDERHOLT,
        ):
            _LOGGER.warning("Stromtarif an %s: %s (%s)", self.praefix, grund, self.letzter)
        else:
            _LOGGER.debug("Stromtarif an %s: %s", self.praefix, grund)

    def diagnose(self) -> dict[str, Any]:
        """Quelle, Tageslisten mit Kategorie, Selbstprüfung und letzter Takt."""
        tage = {}
        for tag, liste in self.tage.items():
            preise = [p for _, p in liste]
            tage[tag] = [[b, p, rechnung.kategorie(p, preise)] for b, p in liste]
        return {
            "praefix": self.praefix,
            "gestoppt": self.gestoppt,
            "geprueft": self.geprueft,
            "zuletzt_geliefert": self.zuletzt_geliefert,
            "neutral_ausstehend": self.ausstehend,
            "pruefung": self.pruefung,
            "letzter_takt": self.letzter,
            "tage": tage,
        }
