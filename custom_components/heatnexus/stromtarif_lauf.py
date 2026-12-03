"""Lieferung des lokalen Stromtarifs an die Wärmepumpe: Bedingungen, Selbstprüfung, Neutralstellen.

Ohne Home Assistant: Der Takt bekommt Zustand der Preis-Entität, Uhrzeit und Laufzeit übergeben.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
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


class Lieferung:
    """Ein Takt je Minute liefert Marktpreis, Kategorie und Tagesminimum an eine Wärmepumpe."""

    def __init__(self, client, zone: tzinfo, tage: dict | None = None) -> None:
        self.client = client
        # Erst nach dem vollständigen Einlesen bekannt; bis dahin wird je Takt neu gesucht.
        self.praefix: str | None = None
        self.zone = zone
        # Vollständige Tageslisten je Ortstag: [[Beginn in UTC, Preis], …].
        self.tage: dict[str, list[list]] = dict(tage or {})
        self.tage_geaendert = False
        self.gestoppt: str | None = None
        self.geprueft = False
        self.reparatur_offen = False
        self.metadaten: dict[str, dict] = {}
        self.pruefung: dict[str, Any] = {}
        # None: seit dem Start unbekannt, ob die Werte in der Anlage von hier stammen.
        self.zuletzt_geliefert: bool | None = None
        self.geliefert_um: float | None = None
        self.quelle_gemeldet = False
        self.letzter: dict[str, Any] = {}
        self._laeuft = False
        self._gemeldet: str | None = None

    def _oid(self, gnmn: str) -> str:
        return f"{self.praefix}/{gnmn}/0"

    async def takt(self, quelle: Quelle | None, jetzt: datetime, seit_start: float) -> str:
        """Ein Takt; ein zweiter startet nicht, solange der vorige läuft."""
        if self._laeuft:
            return GRUND_LAEUFT
        self._laeuft = True
        self.letzter = {"zeit": jetzt.isoformat()}
        try:
            grund = await self._takt(quelle, jetzt, seit_start)
        finally:
            self._laeuft = False
        self.letzter["grund"] = grund
        self._protokollieren(grund)
        return grund

    async def _takt(self, quelle: Quelle | None, jetzt: datetime, seit_start: float) -> str:
        if self.gestoppt:
            return GRUND_GESTOPPT
        self.praefix = self.praefix or praefix_der_waermepumpe(self.client.devices or [])
        if self.praefix is None:
            return GRUND_KEINE_WAERMEPUMPE
        liste = await self._tarifliste()
        if liste == GRUND_TOUCH:
            # Das Bediengerät liefert selbst; seine Werte bleiben unberührt.
            self.zuletzt_geliefert = False
        if liste:
            return liste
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
            return await self._stoppen(fehler)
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
        betrieb = _ganzzahl(await self.client.nachlesen(self._oid(BETRIEBSWAHL)))
        self.letzter["bedingung"] = {ENERGY_PILOT: pilot, BETRIEBSWAHL: betrieb}
        if pilot is None or betrieb is None:
            return GRUND_LESEN
        return None if pilot == 1 and betrieb in TARIF_BETRIEB else GRUND_BEDINGUNG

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

    async def _metadaten_pruefen(self) -> str | None:
        """Vor dem ersten Schreiben prüfen, dass jede Adresse da und beschreibbar ist."""
        for gnmn in GESCHRIEBEN:
            try:
                daten, status = await self.client._get(
                    f"{self.client.basis}/api/1.0/datapoint{self._oid(gnmn)}"
                )
            except Exception as fehler:
                return f"{gnmn}: {fehler}"
            if status != 200 or not isinstance(daten, Mapping):
                return f"{gnmn}: HTTP {status}"
            self.metadaten[gnmn] = {
                k: daten.get(k)
                for k in ("writeProt", "typeId", "unitId", "unit", "step", "minValue", "maxValue")
            }
            if daten.get("writeProt") in (True, "true", 1):
                return f"{gnmn}: schreibgeschuetzt"
        return None

    def _untergrenze(self, gnmn: str) -> float | None:
        return _zahl((self.metadaten.get(gnmn) or {}).get("minValue"))

    async def _schreiben(self, werte: rechnung.Werte) -> str:
        texte = {
            MARKTPREIS: rechnung.als_text(
                rechnung.kappen(werte.marktpreis, self._untergrenze(MARKTPREIS))
            ),
            KATEGORIE: str(werte.kategorie),
            MINIMUM: rechnung.als_text(
                rechnung.kappen(werte.tagesminimum, self._untergrenze(MINIMUM))
            ),
        }
        ergebnis: dict[str, str] = {}
        for gnmn, text in texte.items():
            try:
                await self.client.update(self._oid(gnmn), text)
            except Exception as fehler:
                ergebnis[gnmn] = str(fehler) or type(fehler).__name__
            else:
                ergebnis[gnmn] = "ok"
                self.zuletzt_geliefert = True
        self.letzter["geschrieben"] = texte
        self.letzter["ergebnis"] = ergebnis
        if not self.geprueft:
            if fehler := await self._zuruecklesen(texte, ergebnis):
                return await self._stoppen(fehler)
            self.geprueft = True
        if any(e != "ok" for e in ergebnis.values()):
            return GRUND_SCHREIBEN
        self.geliefert_um = time.monotonic()
        return LIEFERT

    async def _zuruecklesen(self, texte: dict[str, str], ergebnis: dict[str, str]) -> str | None:
        """Erster Takt: jede Antwort und jeden zurückgelesenen Wert gegen das Geschriebene halten."""
        zurueck: dict[str, str | None] = {}
        fehler = next((f"{g}: abgelehnt" for g, e in ergebnis.items() if e != "ok"), None)
        if fehler is None:
            for gnmn, text in texte.items():
                zurueck[gnmn] = await self.client.nachlesen(self._oid(gnmn))
                fehler = fehler or self._abweichung(gnmn, text, zurueck[gnmn])
        self.pruefung = {
            "metadaten": self.metadaten,
            "geschrieben": texte,
            "antwort": ergebnis,
            "zurueckgelesen": zurueck,
            "ergebnis": fehler or "bestanden",
        }
        return fehler

    def _abweichung(self, gnmn: str, text: str, zurueck: str | None) -> str | None:
        geschrieben, gelesen = _zahl(text), _zahl(zurueck)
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
        self.geliefert_um = None
        if KATEGORIE in self.metadaten:
            await self._neutral()
        self.zuletzt_geliefert = False
        _LOGGER.warning("Stromtarif an %s gestoppt: %s", self.praefix, fehler)
        return GRUND_GESTOPPT

    async def _neutral(self) -> None:
        """`59/103` Preiskategorie = 1, sofern die Werte in der Anlage von hier stammen könnten."""
        self.geliefert_um = None
        if self.zuletzt_geliefert is False:
            return
        oid = self._oid(KATEGORIE)
        if self.zuletzt_geliefert is None:
            gelesen = await self.client.nachlesen(oid)
            if gelesen is None:
                return
            if _ganzzahl(gelesen) == rechnung.MITTEL:
                self.zuletzt_geliefert = False
                return
        try:
            await self.client.update(oid, str(rechnung.MITTEL))
        except Exception as fehler:
            # Der nächste Takt versucht es erneut.
            self.letzter["neutral"] = str(fehler)
            return
        self.letzter["neutral"] = "ok"
        self.zuletzt_geliefert = False

    async def beenden(self) -> None:
        """Beim Entladen oder Abschalten: genau ein Versuch, neutral zu stellen."""
        self.geliefert_um = None
        if self.zuletzt_geliefert is not True:
            return
        try:
            await self.client.update(self._oid(KATEGORIE), str(rechnung.MITTEL))
        except Exception as fehler:
            _LOGGER.debug("Preiskategorie beim Beenden nicht zurückgesetzt: %s", fehler)
        self.zuletzt_geliefert = False

    def _protokollieren(self, grund: str) -> None:
        """Fehler einmal je Änderung protokollieren, nicht jede Minute."""
        if grund == self._gemeldet:
            return
        self._gemeldet = grund
        if grund in (GRUND_SCHREIBEN, GRUND_LISTE, GRUND_LESEN, GRUND_QUELLE):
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
            "pruefung": self.pruefung,
            "letzter_takt": self.letzter,
            "tage": tage,
        }
