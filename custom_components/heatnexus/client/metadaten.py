"""Metadaten der Datenpunkte: was das Gerät über sich selbst sagt.

Jede Adresse wird einmal gelesen; daraus entstehen Grenzen, Einheit, Auswahl
und die endgültige Plattform. Fehlende Adressen fallen weg, schreibgeschützte
werden auf ihr lesendes Gegenstück zurückgestuft.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable, Mapping
import contextlib
import json
import logging
import re as _re

from .. import ferienprogramm, geraete, texte
from ..const import (
    ADVANCED_LEVELS,
    GATEWAY_FEHLER,
    LEVEL_OEM,
    OID_HARDWAREVERSION,
    OID_SOFTWAREVERSION,
    ROLLEN_FILTER,
    SYSTEMZEIT_NAMEN,
    ZUSTAND_IM_ERSTEN_BYTE,
)
from ..const import ENUMS as ENUMS_FALLBACK
from ..device_db import get_conditions, get_enum, get_neustart, get_programme
from ..helpers import READONLY_FALLBACK, lesetyp, messgroesse, mustername
from ..kanonisch import ist_ableitung
from .gemeinsam import endliche_zahl, gnmn_aus_oid, im_grundbestand
from .schreibsperre import NUR_AUFWAERTS
from .transport import antwortgrund

_LOGGER = logging.getLogger(__name__)

# So viele Läufe in Folge darf ein Programm scheitern; danach liest die Anlage seinetwegen nicht erneut ein.
PROGRAMM_VERSUCHE = 3


def _herstellerprogramm(d: dict) -> bool:
    """Ob der Hersteller die Adresse dieses Datenpunkts als Zeitprogramm führt."""
    return gnmn_aus_oid(d.get("oid")) in get_programme(d.get("fct_type"))


def _nur_anzeige(d: dict) -> bool:
    """Ob die Baureihe die Adresse als Anzeige führt, gleich was `writeProt` meldet."""
    return gnmn_aus_oid(d.get("oid")) in geraete.NUR_ANZEIGE.get(d.get("fct_type"), ())


# Was von den Metadaten eines Schaltwerts für die Neubewertung gebraucht wird.
_SCHALTFELDER = ("value", "enum", "minValue", "maxValue")


def angebotene_werte(
    m: dict, texte: Mapping[int, str], fct_type: int | None, gnmn: str | None
) -> list[int]:
    """Die Auswahl, die die Anlage anbietet; die Baureihe grenzt weiter ein (`geraete.WAEHLBAR`).

    Ohne Liste `enum` gelten die Werte der Tabelle zwischen `minValue` und `maxValue`.
    """
    werte = _enum_werte(m.get("enum"))
    if not werte:
        unten, oben = endliche_zahl(m.get("minValue")), endliche_zahl(m.get("maxValue"))
        if unten is not None and oben is not None:
            werte = [w for w in texte if int(unten) <= w <= int(oben)]
    if waehlbar := geraete.WAEHLBAR.get(fct_type, {}).get(gnmn or ""):
        werte = [w for w in werte if w in waehlbar]
    return werte


def _enum_werte(roh: object) -> list[int]:
    """Die Werte der Liste `enum`, etwa „[1,2]“; unlesbar ist leer."""
    if not roh:
        return []
    try:
        return [int(v) for v in json.loads(roh)]  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return []


def zahlenbereich(m: dict) -> tuple[float | None, float | None, float | None]:
    """Grenzen und Schritt einer Zahl aus den Metadaten; Grenzen nur mit `min < max`, Schritt über 0."""
    unten, oben = endliche_zahl(m.get("minValue")), endliche_zahl(m.get("maxValue"))
    if unten is None or oben is None or unten >= oben:
        unten = oben = None
    schritt = endliche_zahl(m.get("step"))
    return unten, oben, schritt if schritt and schritt > 0 else None


def _abdruck(weg_je_praefix: dict[str, set[str]]) -> list[str]:
    """Die entfallenen Adressen als vergleichbare, speicherbare Liste."""
    return sorted(f"{p}|{a}" for p, adressen in weg_je_praefix.items() for a in adressen)


class MetadatenMixin:
    """Was das Gerät über seine Datenpunkte sagt, und was daraus folgt."""

    # writeProt=True turns a writable platform into its read-only sibling
    _READONLY_FALLBACK = READONLY_FALLBACK

    # Stand der Sichtbarkeitsregeln beim Einlesen; der langsame Takt vergleicht dagegen.
    _schaltstand: dict | None = None
    _schalt_kandidat: list[str] | None = None
    _schalt_gemeldet: list[str] | None = None
    # Adressen aus `geraete.NACHSUCHEN`, die schon ein Einlesen ausgelöst haben; jede nur einmal.
    _nachsuche_ausgeloest: frozenset[str] = frozenset()
    # Die Adressen „Vorratsbehälter Status“ der Kessel, die belegt keinen Behälter haben.
    ohne_behaelter: frozenset[str] = frozenset()

    async def _apply_metadata(self):
        """Read metadata for every OID once and refine the descriptors.

        - min/max/step/unit reported by the device override the static defaults
        - writeProt=True converts writable entities into read-only ones
        - OIDs answered with 404 are dropped entirely (e.g. Sonden ohne Saugzuführung)
        """
        # Alles, was schon aus den Menü-Ebenen bekannt ist, muss nicht erneut
        # gelesen werden – das spart den Großteil der Anfragen beim Start.
        meta = {oid: m for oid, m in self.menu_meta.items() if oid in self.oids}
        offen = [oid for oid in self.oids if oid not in meta]
        _LOGGER.debug(
            "Metadaten: %d aus Menü-Ebenen, %d werden einzeln gelesen", len(meta), len(offen)
        )
        gelesen, missing, self._metadaten_luecken = await self._metadaten_lesen(offen)
        meta.update(gelesen)
        self.modbus_erkannt(meta)
        await self._programme_am_objekt(meta, missing, self._metadaten_luecken)

        # Ohne Antwort der Anlage bleibt ein schon bekannter Datenpunkt, wie er war.
        vorher = {d.get("id"): d for d in self._geraete_waehrend_einlesen or ()}
        kept = []
        for d in self.devices:
            oid = d.get("oid")
            if oid in missing and d["type"] != "climate":
                _LOGGER.debug("%s (%s) entfällt: an dieser Anlage nicht vorhanden", d["name"], oid)
                continue
            if oid in self._metadaten_luecken and d["type"] == "auto" and d.get("id") in vorher:
                kept.append(dict(vorher[d["id"]]))
                continue
            if self._deskriptor_verfeinern(d, meta.get(oid), meta):
                kept.append(d)
        self.devices = kept
        self.oids -= missing
        await self._behaelter_pruefen(meta)
        await self._nachbearbeiten(meta)
        self._wurzel_luecken_ueberbruecken()

    async def _nachsuchen(self, praefixe: dict[str, int], quellen: dict[str, dict]) -> bool:
        """Eine fehlende Adresse aus `geraete.NACHSUCHEN`, deren Bedingung gilt, erneut lesen.

        True heißt: Sie antwortet jetzt, die Anlage wird neu eingelesen. Steht sie danach in der
        Anlage oder fällt ihre Bedingung wieder weg, darf die Suche später erneut auslösen.
        """
        vorhanden = {d.get("oid") for d in self.devices}
        weg = self._wegnahme(praefixe, quellen.get)
        for p, fct in sorted(praefixe.items()):
            for gnmn in sorted(geraete.NACHSUCHEN.get(fct, ())):
                oid = f"{p}/{gnmn}/0"
                if oid in vorhanden or gnmn in weg.get(p, ()):
                    self._nachsuche_ausgeloest -= {oid}
                    continue
                if oid in self._nachsuche_ausgeloest:
                    continue
                if await self._antwortet(oid):
                    self.wieder_anmelden(oid)
                    self._nachsuche_ausgeloest |= {oid}
                    _LOGGER.info(
                        "%s: %s antwortet jetzt; die Anlage wird neu eingelesen.", self.host, oid
                    )
                    return True
        return False

    async def _antwortet(self, oid: str) -> bool:
        """Ob die Anlage die Adresse jetzt kennt; ohne Antwort gilt: nein."""
        try:
            _daten, status = await self._datapoint_lesen(oid)
        except Exception as fehler:
            _LOGGER.debug("%s nicht lesbar: %r", oid, fehler)
            return False
        return status == 200

    def _wurzel_luecken_ueberbruecken(self) -> None:
        """Die bekannten Beschreibungen eines Teils behalten, dessen Menüwurzel schwieg.

        Eine Lücke bleibt nur, wo vorher etwas bekannt war; was nie da war, geht nicht verloren.
        """
        behalten: set[str] = set()
        vorhanden = {d.get("id") for d in self.devices}
        for d in self._geraete_waehrend_einlesen or ():
            if d.get("id") in vorhanden or not (teile := self._ohne_antwort_zu(d)):
                continue
            behalten |= teile
            self.devices.append(dict(d))
            if oid := d.get("oid"):
                self.oids.add(oid)
        self._wurzel_luecken &= behalten

    def _ohne_antwort_zu(self, d: dict) -> set[str]:
        """Die schweigenden Wurzeln, zu denen eine Beschreibung gehört.

        Eine ungemeldete Funktion steht für ihr ganzes Gerät, ein LON-Adressraum nur für seine Adressen.
        """
        oid = d.get("oid") or ""
        teile = {
            p for p in self._wurzel_luecken | self._wurzel_ueberbrueckt if oid.startswith(f"{p}/")
        }
        teile |= {p for p in self._wurzel_luecken if d.get("device_id") == self._geraetekennung(p)}
        return teile

    async def _behaelter_pruefen(self, meta: dict) -> None:
        """Kessel ohne Vorratsbehälter merken; ihr Behälterstatus meldet dauernd einen Fehler.

        Ohne Antwort gilt ein belegtes Ergebnis weiter; sonst ist es eine Lücke, und das Einlesen folgt erneut.
        """
        ohne: set[str] = set()
        for d in self.devices:
            oid, fct = d.get("oid"), d.get("fct_type")
            satz = geraete.OHNE_BEHAELTER.get(fct)
            if satz is None or self._kennung_aus_oid(oid) != geraete.BEHAELTER.get(fct):
                continue
            quelle = f"{self._praefix_aus_oid(oid)}/{satz['oid']}/0"
            wert = meta.get(quelle)
            if wert is None:
                # Die Einstellung steht nur in der Werksebene; ohne diese Ebene kostet sie je Einlesen eine Anfrage.
                gelesen, _fehlt, luecken = await self._metadaten_lesen([quelle])
                if luecken:
                    if oid in self.ohne_behaelter:
                        ohne.add(oid)
                    else:
                        self._metadaten_luecken |= luecken
                    continue
                wert = gelesen.get(quelle)
            if geraete.satz_widerspricht(wert, satz):
                ohne.add(oid)
        self.ohne_behaelter = frozenset(ohne)

    async def _metadaten_lesen(self, offen: list[str]) -> tuple[dict, set[str], set[str]]:
        """Metadaten einzeln lesen: zurück kommen Metadaten, fehlende Adressen und Lücken.

        Eine Anfrage ohne Antwort wird einmal wiederholt; bleibt sie ohne, ist es eine Lücke.
        """
        results = await asyncio.gather(*(self._fetch_json(oid) for oid in offen))
        ohne_antwort = [
            oid for oid, _data, status in results if status == 0 or status in GATEWAY_FEHLER
        ]
        if ohne_antwort:
            results = [r for r in results if r[2] != 0 and r[2] not in GATEWAY_FEHLER]
            results += await asyncio.gather(*(self._fetch_json(oid) for oid in ohne_antwort))
        meta: dict = {}
        missing: set[str] = set()
        luecken: set[str] = set()
        for oid, data, status in results:
            reason = antwortgrund(data)
            if status == 0 or status in GATEWAY_FEHLER:
                luecken.add(oid)
            elif status == 404 or (status == 409 and "invalid Identifier" in reason):
                # Datenpunkt existiert auf dieser Anlage nicht
                missing.add(oid)
            elif isinstance(data, dict) and "code" not in data:
                meta[oid] = data
        if luecken:
            _LOGGER.warning(
                "%s: %d Datenpunkte ohne Antwort beim Einlesen der Metadaten",
                self.host,
                len(luecken),
            )
        return meta, missing, luecken

    def _deskriptor_verfeinern(self, d: dict, m: dict | None, meta: dict) -> bool:
        """Einen Deskriptor nach den Metadaten ausrichten; False heißt: er entfällt."""
        oid = d.get("oid")
        if d["type"] == "auto" and not self._auto_aufloesen(d, m):
            return False
        if m and not self._schreibwerte_angeboten(d, m):
            _LOGGER.debug("%s (%s) entfällt: Wert vom Gerät nicht angeboten", d["name"], oid)
            return False
        if m and not self._metadaten_anwenden(d, m):
            return False
        if not self._fachtaste_bedienbar(d):
            return False
        self._fachebene_nur_lesend(d)
        if d["type"] == "climate":
            m50 = meta.get(f"{d['prefix']}/3/50/0")
            if m50 and m50.get("enum"):
                with contextlib.suppress(ValueError, TypeError):
                    d["preset_allowed"] = [int(v) for v in json.loads(m50["enum"])]
        self._ferienende_merken(d, meta)
        # Zum Schluss, wenn der endgültige Typ feststeht: Einheit in die
        # HA-Schreibweise bringen und Geräte-/Statistikklasse setzen.
        messgroesse(d)
        return True

    @staticmethod
    def _ferienende_merken(d: dict, meta: dict) -> None:
        """Wer die Betriebswahl schreibt, beendet danach das Ferienprogramm mit diesem Wert."""
        if d["type"] == "climate":
            praefix = d.get("prefix")
        elif d["type"] == "select" and gnmn_aus_oid(d.get("oid")) == ferienprogramm.BETRIEBSWAHL:
            praefix = str(d["oid"]).rsplit("/", 3)[0]
        else:
            return
        m78 = meta.get(f"{praefix}/{ferienprogramm.URLAUB_BIS}/0")
        if ende := ferienprogramm.ende_aus_metadaten(m78):
            d["ferien_ende"] = ende

    def _auto_aufloesen(self, d: dict, m: dict | None) -> bool:
        """Einem automatisch erkannten Datenpunkt seine Plattform geben."""
        oid = d.get("oid")
        if not m:
            _LOGGER.debug("%s (%s) entfällt: keine Metadaten", d["name"], oid)
            return False
        resolved = self._resolve_auto_type(d, m)
        if not resolved:
            _LOGGER.debug("%s (%s) entfällt: unlesbare Datenpunktart", d["name"], oid)
            return False
        d["type"] = resolved
        if d["type"] == "time_program":
            # Gelesen/geschrieben über ?OID=<vollständige OID>.
            d["enabled_default"] = True
            # für den PUT-Envelope beim Schreiben merken
            d["typeId"] = m.get("typeId", 30)
            d["subtypeId"] = m.get("subtypeId", 14)
            d["write_prot"] = m.get("writeProt")
        elif d["type"] in ("select", "number", "switch", "time", "date") and d.get("level") in (
            "operate",
            "service",
        ):
            d["category"] = "config"
        # `string_sensor` gehört dazu: Eine schreibgeschützte Systemuhr
        # wird als Text gelesen und liefe sonst an der Auswahl vorbei.
        if d["type"] in ("time", "date", "string_sensor") and (mustername(d) in SYSTEMZEIT_NAMEN):
            # **Systemuhr und Systemdatum sind Einstellwerte, keine
            # Messwerte.** Man stellt sie einmal und danach jahrelang
            # nicht mehr. Standardmäßig angelegt füllten sie die
            # Entitätsliste und kosteten in jedem Durchlauf eine
            # Anfrage an eine träge Anlage.
            #
            # Nur diese beiden: Ein Feld mit Datum darin ist noch kein
            # Systemdatum. „Urlaubsprogramm bis" und die
            # Zirkulationszeiten stellt man ein, um sie danach
            # anzusehen.
            d["enabled_default"] = self.zeitwerte
        return True

    def _metadaten_anwenden(self, d: dict, m: dict) -> bool:
        """Was die Anlage über den Datenpunkt meldet, in den Deskriptor übernehmen."""
        # Text aus dem object-Endpunkt, gleich ob der Typ aus der
        # kuratierten Tabelle oder aus den Metadaten stammt. Die Marke
        # hält die Adresse aus dem lookup-Abruf heraus.
        if d["type"] == "string_sensor" and m.get("typeId") == 30:
            d["objekt"] = True
            d["typeId"] = 30
            d["subtypeId"] = m.get("subtypeId", 9)
            d["write_prot"] = m.get("writeProt")
        self._auswahl_eingrenzen(d, m)
        self._zahlenbereich(d, m)
        if m.get("unit") and d["type"] in ("number", "sensor"):
            gnmn = gnmn_aus_oid(d.get("oid")) or ""
            d["unit"] = geraete.EINHEITEN.get(d.get("fct_type"), {}).get(gnmn, m["unit"])
        self._schreibschutz_anwenden(d, m)
        # Ein Fühlereingang ohne Fühler meldet die Leermarke und entsteht abgeschaltet statt dauerhaft
        # „nicht verfügbar“; wer ihn einschaltet oder aufnimmt, behält ihn. Netzwerkvariablen melden hier
        # immer „-“, sie prüft der Einzelabruf.
        if (
            not d.get("nv_name")
            and m.get("value") in ("-.-", "-")
            and d["type"] not in ("select", "number", "switch", "time", "date", "button")
            and d.get("enabled_default", True)
            and d.get("id") not in self.aufgenommen
        ):
            d["enabled_default"] = False
            d["leer_beim_einlesen"] = True
        # read-only-Punkt ganz ohne Wert (z.B. Softwareversion).
        # Objekte ausgenommen: Sie tragen im lookup nie einen Wert;
        # ohne die Ausnahme fiele der Gerätetyp jeder Baureihe weg.
        if (
            "value" not in m
            and m.get("writeProt") is True
            and not d.get("objekt")
            and d["type"] not in ("select", "number", "switch", "time", "button", "time_program")
        ):
            _LOGGER.debug("%s (%s) entfällt: kein Wert geliefert", d["name"], d.get("oid"))
            return False
        return True

    @staticmethod
    def _auswahl_eingrenzen(d: dict, m: dict) -> None:
        """Die Werte, die die Anlage für eine Auswahl tatsächlich anbietet; die Baureihe grenzt weiter ein."""
        typ = d["type"]
        if typ not in ("select", "enum_sensor", "switch"):
            return
        # Den Bereich deutet die Tabelle nur, wenn noch keine Auswahl feststeht; ein Schalter nur über `enum`.
        texte = {}
        if typ != "switch" and not d.get("allowed"):
            schluessel = d.get("enum") or ""
            texte = ENUMS_FALLBACK.get(schluessel) or get_enum(schluessel) or {}
        fct_type = d.get("fct_type") if typ == "select" else None
        if werte := angebotene_werte(m, texte, fct_type, gnmn_aus_oid(d.get("oid"))):
            d["allowed"] = werte

    @staticmethod
    def _zahlenbereich(d: dict, m: dict) -> None:
        """Grenzen und Schrittweite einer Zahl aus den Metadaten.

        Ein Messwert übernimmt nur die Schrittweite; aus ihr folgen seine Nachkommastellen.
        """
        if d["type"] not in ("sensor", "number"):
            return
        unten, oben, schritt = zahlenbereich(m)
        if d["type"] == "number" and unten is not None:
            d["min"], d["max"] = unten, oben
        # Mit dem Höchstwert prüft das Panel einen Nachtrag am Gesamtzähler schon vor dem Dienst.
        elif d["type"] == "sensor" and gnmn_aus_oid(d.get("oid")) in NUR_AUFWAERTS:
            d["max"] = oben
        if schritt:
            d["step"] = schritt

    def _schreibschutz_anwenden(self, d: dict, m: dict) -> None:
        """Ein schreibgeschützter Datenpunkt wird nur angezeigt."""
        if m.get("writeProt") is True and d["type"] in self._READONLY_FALLBACK:
            fallback = lesetyp(d["type"], m.get("unit") or d.get("unit"))
            _LOGGER.debug(
                "%s (%s) ist schreibgeschützt und wird nur angezeigt", d["name"], d.get("oid")
            )
            d["type"] = fallback
            # Nur bedienbare Entitäten dürfen die Kategorie
            # "Konfiguration" tragen; Home Assistant lehnt sie
            # bei reinen Sensoren ab.
            if d.get("category") == "config":
                d["category"] = None
        d["write_prot"] = m.get("writeProt")

    def _fachtaste_bedienbar(self, d: dict) -> bool:
        """Eine Taste hat keine Anzeige; ohne Freigabe der Service- und Werksebene entfällt sie.

        Eine einzeln aufgenommene Taste der Werksebene braucht dazu die ganze Ebene, wie Werte dieser Ebene.
        """
        if d["type"] == "button" and self._fachebene_gesperrt(d):
            _LOGGER.debug("%s (%s) entfällt: Fachebene nicht bedienbar", d["name"], d.get("oid"))
            return False
        return True

    def _fachebene_gesperrt(self, d: dict) -> bool:
        """Ob ein Wert der Service- oder Werksebene nur lesbar bleibt, weil der Nutzer ihn nicht freigibt.

        Einzeln aufgenommene Werkswerte folgen der Bedienung erst, wenn auch die Werksebene gewählt ist;
        der Grundbestand gehört auch ohne Aufnahme dazu.
        """
        if d.get("level") not in ADVANCED_LEVELS:
            return False
        if not self.writable_advanced:
            return True
        kennungen = {d.get("id"), self._kennung(d["oid"]) if d.get("oid") else None}
        einzeln = d["level"] == LEVEL_OEM and LEVEL_OEM not in self.levels
        aufgenommen = einzeln and not kennungen.isdisjoint(self.aufgenommen)
        return aufgenommen and not im_grundbestand(d)

    def _fachebene_nur_lesend(self, d: dict) -> None:
        """Service- und Werksebene bleiben nur lesbar, solange der Nutzer sie nicht freigibt."""
        if self._fachebene_gesperrt(d) and d["type"] in self._READONLY_FALLBACK:
            d["type"] = lesetyp(d["type"], d.get("unit"))
            if d.get("category") == "config":
                d["category"] = None

    async def _nachbearbeiten(self, meta: dict) -> None:
        """Die Schritte nach dem Abgleich: Markierungen, Filter, abgeleitete Werte."""
        self._neustart_markieren()
        self._rollen_filter(meta)
        self._spiegel_verwerfen()
        # Erst die Doppelten heraus, dann der Fühlertest: Er kostet eine Anfrage
        # je Netzwerkvariable, und was ein Datenpunkt schon führt, wird nicht
        # erst gemessen und dann verworfen.
        self._nv_doppelte_stilllegen()
        await self._nv_ohne_fuehler_verwerfen()
        # Die alte Liste bleibt stehen, bis die neue vollständig ist: Ein
        # Optionsdialog, der währenddessen offen ist, sähe sonst keine
        # Zusatzwerte und verlöre beim Bestätigen die Auswahl.
        self._zusatz_neu, self._zusatz_lauft = [], True
        try:
            self._abgeleitete_zaehler()
            self._schaltpunkte(meta)
            self._verbraucherabstand(meta)
            self._laufzeit()
            self._ruecksetztasten()
            self._namen_vereindeutigen()
        finally:
            self._zusatz_lauft = False
        # Erst nach dem letzten Schritt: Bricht einer ab, bleibt die alte
        # Liste stehen statt einer halben.
        self.zusatzkandidaten = self._zusatz_neu

    async def _programme_am_objekt(self, meta: dict, missing: set, luecken: set) -> None:
        """Zeitprogramme ohne lookup-Antwort am object-Endpunkt nachlesen.

        Der Hersteller liest sie dort; manche Steuerungen kennen sie unter lookup nicht.
        Scheitern beide am Gerät, ist es eine Lücke; nach `PROGRAMM_VERSUCHE` Läufen gilt das Programm als nicht vorhanden.
        """
        offen = [
            d["oid"]
            for d in self.devices
            if d.get("type") == "auto" and d.get("oid") not in meta and _herstellerprogramm(d)
        ]
        antworten = await asyncio.gather(*(self.fetch_object(oid) for oid in offen))
        gescheitert: dict[str, int] = {}
        for oid, (data, status) in zip(offen, antworten, strict=True):
            if status == 200 and isinstance(data, dict) and data.get("typeId") == 30:
                meta[oid] = data
                missing.discard(oid)
            elif oid not in missing and (status == 0 or status >= 500):
                laeufe = self._programm_gescheitert.get(oid, 0) + 1
                if laeufe < PROGRAMM_VERSUCHE:
                    gescheitert[oid] = laeufe
        self._programm_gescheitert = gescheitert
        luecken.update(gescheitert)

    @staticmethod
    def _schreibwerte_angeboten(d: dict, m: dict) -> bool:
        """Ob das Gerät jeden festen Wert anbietet, den eine Taste oder ein Schalter schreibt."""
        if d["type"] == "button":
            werte = [d.get("press_value")]
        elif d["type"] == "switch":
            werte = [d.get("ein_wert"), d.get("aus_wert")]
        else:
            return True
        try:
            angeboten = {int(v) for v in json.loads(m.get("enum") or "[]")}
        except (ValueError, TypeError):
            return True
        return not angeboten or all(int(w) in angeboten for w in werte if w not in (None, ""))

    def _neustart_markieren(self) -> None:
        """Einstellungen markieren, deren Änderung die Steuerung neu startet."""
        for d in self.devices:
            if gnmn_aus_oid(d.get("oid")) in get_neustart(d.get("fct_type")):
                d["neustart"] = True

    @staticmethod
    def _auswahl_oder_zeit(d: dict, m: dict, writable: bool) -> str | None:
        """Plattform für Auswahl, Uhrzeit und Datum; sonst `None`."""
        value = m.get("value")
        # Ein Zustandsbyte trägt nur der achtstellige Hexadezimaltext (`typeId` 29); sonst die Zahl.
        if d.get("enum") in ZUSTAND_IM_ERSTEN_BYTE:
            if m.get("typeId") == 29:
                return "enum_sensor"
            d["enum"] = None
        if m.get("enum") or get_enum(d.get("enum") or ""):
            return "select" if writable else "enum_sensor"
        # Ohne eingestellten Wert („-“) zeigt der Mindestwert, ob es eine Uhrzeit oder ein Datum ist.
        leer = value in (None, "", "-", "-.-") and m.get("typeId") != 30
        muster = m.get("minValue") if leer else value
        if isinstance(muster, str) and _re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", muster):
            return "time" if writable else "string_sensor"
        if isinstance(muster, str) and _re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", muster):
            return "date" if writable else "string_sensor"
        return None

    @staticmethod
    def _resolve_auto_type(d: dict, m: dict) -> str | None:
        """Map an auto-discovered datapoint to a HA platform via metadata."""
        writable = m.get("writeProt") is False and not _nur_anzeige(d)
        value = m.get("value")
        unit = m.get("unit") or ""
        if art := MetadatenMixin._auswahl_oder_zeit(d, m, writable):
            return art
        # Die Funktionsliste (30/10) ist Struktur, kein Wert – auch wo die Baureihe sie mitschickt.
        if m.get("typeId") == 30 and m.get("subtypeId") == 10:
            return None
        if m.get("typeId") == 30 and (
            "value" not in m or m.get("subtypeId") == 14 or _herstellerprogramm(d)
        ):
            # `typeId 30` heißt „über den object-Endpunkt lesen"; erst
            # `subtypeId` sagt was: 9 Text, 10 Funktionsliste (unlesbar), 14
            # Zeitprogramm – auch wo die Baureihe ein leeres `value` mitschickt.
            if m.get("subtypeId") == 10:
                return None
            if m.get("subtypeId") == 9:
                return "string_sensor"
            return "time_program"
        if writable:
            try:
                if float(m.get("minValue")) < float(m.get("maxValue")):
                    return "number"
            except (TypeError, ValueError):
                pass
        if m.get("typeId") == 30:
            return "string_sensor"
        # Eine Fassungsnummer ist keine Messgröße. Manche Baureihen melden sie
        # als gewöhnlichen Datenpunkt, dessen Wert wie eine Kommazahl aussieht.
        if d.get("oid", "").endswith((f"/{OID_SOFTWAREVERSION}/0", f"/{OID_HARDWAREVERSION}/0")):
            return "string_sensor"
        # Ein Ausgang, der nur 0 oder 1 kennt, ist ein Schaltzustand. Die
        # Steuerung führt Schaltzustände und Drehzahlen unter derselben
        # `typeId`; erst Bereich und fehlende Einheit trennen sie.
        if (
            not writable
            and not unit
            and str(m.get("minValue")) == "0"
            and str(m.get("maxValue")) == "1"
        ):
            return "binary_sensor"
        try:
            if value not in (None, "-.-", "-", ""):
                float(value)
            return "temperature" if unit == "°C" else "sensor"
        except (TypeError, ValueError):
            return "string_sensor"

    def _schaltpraefixe(self) -> dict[str, int]:
        """Je Funktionspräfix der Funktionstyp, dessen Sichtbarkeitsregeln dort gelten."""
        return {
            p: d["fct_type"]
            for d in self.devices
            if d.get("fct_type") and (p := self._praefix_aus_oid(d.get("oid")))
        }

    @staticmethod
    def _regeln(fct: int) -> tuple[dict[str, list[dict]], dict | None]:
        """Bedingungssätze und Rollenregel eines Funktionstyps."""
        return {**get_conditions(fct), **geraete.BEDINGUNGEN.get(fct, {})}, ROLLEN_FILTER.get(fct)

    @classmethod
    def _wegnahme(
        cls, praefixe: dict[str, int], quelle: Callable[[str], dict | None]
    ) -> dict[str, set[str]]:
        """Je Präfix die Adressen ohne Aufgabe; `quelle` liefert die Metadaten einer OID."""
        return {
            p: geraete.wegnahme(*cls._regeln(fct), lambda adresse, p=p: quelle(f"{p}/{adresse}/0"))
            for p, fct in praefixe.items()
        }

    def _schaltstand_merken(self, praefixe: dict[str, int], meta: dict, weg: dict) -> None:
        """Festhalten, welche Schaltwerte die Sichtbarkeit bestimmt haben und was entfiel."""
        quellen = {}
        for p, fct in praefixe.items():
            bedingungen, rolle = self._regeln(fct)
            adressen = {s["oid"] for saetze in bedingungen.values() for s in saetze}
            for oid in {f"{p}/{a}/0" for a in adressen | ({rolle["quelle"]} if rolle else set())}:
                if isinstance(m := meta.get(oid), dict):
                    quellen[oid] = {k: m[k] for k in _SCHALTFELDER if m.get(k) is not None}
        self._schaltstand = {
            "praefixe": praefixe,
            "quellen": quellen,
            "weg": _abdruck(weg),
            # Die Regeln, die eine vorhandene Entität getroffen haben, als `praefix|adresse`.
            "entfallen": [],
        }
        self._schalt_kandidat = self._schalt_gemeldet = None

    def wegnahmebericht(self) -> list[dict] | None:
        """Welche Entitäten die Sichtbarkeitsregeln beim Einlesen weggenommen haben, mit Regel und Schaltwert.

        `None`, solange kein Stand der Regeln vorliegt; eine leere Liste heißt: nichts entfiel.
        """
        if not (stand := self._schaltstand):
            return None
        quellen = stand.get("quellen") or {}
        # Ein Stand ohne diese Liste stammt von einer älteren Fassung; er nennt jede Regel, die greift.
        entfallen = stand.get("entfallen")
        bericht = []
        for p, fct in sorted((stand.get("praefixe") or {}).items()):
            gruende = geraete.wegnahme_gruende(
                *self._regeln(fct), lambda adresse, p=p: quellen.get(f"{p}/{adresse}/0")
            )
            eigene = geraete.BEDINGUNGEN.get(fct, {})
            for adresse, liste in sorted(gruende.items()):
                if entfallen is not None and f"{p}|{adresse}" not in entfallen:
                    continue
                # Eine Bedingung der Baureihe ersetzt die der Herstellerdatei für dieselbe Adresse.
                herkunft = "baureihe" if adresse in eigene else "hersteller"
                liste = [
                    {**g, "regel": herkunft} if g["regel"] == "bedingung" else g for g in liste
                ]
                bericht.append(
                    {"praefix": p, "fct_type": fct, "adresse": adresse, "gruende": liste}
                )
        return bericht

    async def _schaltwerte_pruefen(self) -> None:
        """Schaltwerte nachlesen; zweimal dieselbe neue Wirkung löst ein Einlesen aus.

        Nur ein lesbarer, gemeldeter Wert zählt; ohne Antwort gilt der Wert vom Einlesen.
        """
        stand = self._schaltstand
        if not stand or not stand["quellen"] or self._geraete_waehrend_einlesen is not None:
            return
        quellen = {oid: dict(m) for oid, m in stand["quellen"].items()}
        offen = [oid for oid in quellen if oid not in self._letzte_werte]
        antworten = await asyncio.gather(
            *(self._datapoint_lesen(oid) for oid in offen), return_exceptions=True
        )
        frisch = {oid: self._letzte_werte[oid] for oid in quellen if oid in self._letzte_werte}
        for oid, antwort in zip(offen, antworten, strict=True):
            if isinstance(antwort, BaseException):
                # Ein Abbruch geht weiter; Netz- und Zeitfehler gelten als fehlende Antwort.
                if not isinstance(antwort, Exception):
                    raise antwort
                _LOGGER.debug("Schaltwert %s nicht lesbar: %r", oid, antwort)
                continue
            daten, status = antwort
            if status == 200 and isinstance(daten, dict):
                frisch[oid] = daten.get("value")
        for oid, wert in frisch.items():
            if geraete.schaltwert({**quellen[oid], "value": wert}) is not None:
                quellen[oid]["value"] = wert
        if await self._nachsuchen(stand["praefixe"], quellen):
            self._struktur_geaendert = True
            return
        abdruck = _abdruck(self._wegnahme(stand["praefixe"], quellen.get))
        if abdruck == stand["weg"]:
            self._schalt_kandidat = None
            return
        if abdruck == self._schalt_gemeldet:
            return
        if abdruck != self._schalt_kandidat:
            self._schalt_kandidat = abdruck
            return
        self._schalt_gemeldet, self._struktur_geaendert = abdruck, True
        _LOGGER.info(
            "%s: Nach einer geänderten Einstellung wird die Anlage neu eingelesen.", self.host
        )

    def _rollen_filter(self, meta: dict) -> None:
        """Datenpunkte verwerfen, die an dieser Anlage belegt keine Aufgabe haben.

        Zwei Quellen: die Bedingungen der Herstellerdatei und `ROLLEN_FILTER`
        für das, was dort fehlt. Beide brauchen einen lesbaren, gemeldeten
        Schaltwert — ohne ihn bleibt alles stehen.
        """
        praefixe = self._schaltpraefixe()
        weg_je_praefix = self._wegnahme(praefixe, meta.get)
        self._schaltstand_merken(praefixe, meta, weg_je_praefix)
        if not any(weg_je_praefix.values()):
            return
        behalten, entfallen, getroffen = [], [], set()
        for d in self.devices:
            praefix = self._praefix_aus_oid(d.get("oid"))
            kennung = self._kennung_aus_oid(d.get("oid"))
            weg = () if d.get("id") in self.aufgenommen else weg_je_praefix.get(praefix, ())
            # Eine Bedingung auf `gn/mn:zusatz` trifft nur die eine Entität auf der Adresse.
            treffer = [k for k in (kennung, f"{kennung}:{d.get('zusatz')}") if k in weg]
            if treffer:
                _LOGGER.debug(
                    "%s (%s) entfällt: an dieser Anlage ohne Aufgabe", d["name"], d.get("oid")
                )
                entfallen.append(d.get("oid"))
                getroffen.add(f"{praefix}|{treffer[0]}")
                continue
            behalten.append(d)
        self.devices = behalten
        # Eine Adresse bleibt im Abruf, solange eine andere Entität auf ihr sitzt.
        self.oids -= set(entfallen) - {d.get("oid") for d in behalten}
        self._schaltstand["entfallen"] = sorted(getroffen)

    def _spiegel_verwerfen(self) -> None:
        """Gespiegelte Werte verwerfen, wenn das Modul an der Anlage dieselbe Adresse selbst führt."""
        gefuehrt = {(d.get("fct_type"), gnmn_aus_oid(d.get("oid"))) for d in self.devices}
        weg = {
            (an, adresse)
            for modul, spiegel in geraete.SPIEGEL.items()
            for an, adressen in spiegel.items()
            for adresse in adressen
            if (modul, adresse) in gefuehrt
        }
        if not weg:
            return
        behalten = [
            d
            for d in self.devices
            if (d.get("fct_type"), gnmn_aus_oid(d.get("oid"))) not in weg
            or d.get("id") in self.aufgenommen
        ]
        if len(behalten) == len(self.devices):
            return
        entfallen = {d.get("oid") for d in self.devices} - {d.get("oid") for d in behalten}
        _LOGGER.debug("%d gespiegelte Werte verworfen", len(self.devices) - len(behalten))
        self.devices = behalten
        self.oids -= entfallen

    def _nach_praefix(self) -> dict[str, dict[str, dict]]:
        """Deskriptoren nach Funktionspräfix und Kennung sortiert.

        Ableitungen bleiben draußen: Sie tragen die Adresse ihrer Quelle und
        verdrängten sie sonst unter demselben Schlüssel.
        """
        sortiert: dict[str, dict[str, dict]] = {}
        for d in self.devices:
            if not d.get("oid") or ist_ableitung(d.get("id")):
                continue
            praefix = self._praefix_aus_oid(d["oid"])
            if praefix:
                sortiert.setdefault(praefix, {})[self._kennung_aus_oid(d["oid"])] = d
        return sortiert

    def _namen_vereindeutigen(self) -> None:
        """Gleichnamige Datenpunkte eines Geräts unterscheidbar machen.

        Die Parameterliste des Herstellers vergibt denselben Namen mehrfach:
        „Betriebswahl" gibt es als Bedienung (3/50) und als Anzeige der
        Serviceebene (4/14), „WW-Zirkulationsprogramm" zweimal (5/64, 5/65).
        Bei Gleichstand wird die Datenpunktadresse angehängt. Ist nur einer der Werte
        eingeschaltet, behält er seinen Namen.
        """
        namen_je_geraet: dict[tuple, list] = {}
        for d in self.devices:
            if not d.get("oid") or not d.get("name"):
                continue
            # Verglichen wird vereinheitlicht: Die kuratierte Tabelle schreibt
            # „Außentemperatur", die Gerätetabelle „Aussentemperatur" – für den
            # Leser derselbe Name, für einen Zeichenvergleich nicht.
            schluessel = (d.get("device_id"), d["name"].casefold().replace("ß", "ss"))
            namen_je_geraet.setdefault(schluessel, []).append(d)

        for (_geraet, _name), gruppe in namen_je_geraet.items():
            if len(gruppe) < 2:
                continue
            gruppe = self._ueber_deutsch_trennen(gruppe)
            sichtbar = [d for d in gruppe if d.get("enabled_default", True)]
            for d in gruppe:
                if sichtbar == [d]:
                    continue
                praefix = d["oid"].rsplit("/", 3)[0]
                d["name"] = f"{d['name']} ({self._gnmn(praefix, d['oid'])})"

    def _ueber_deutsch_trennen(self, gruppe: list[dict]) -> list[dict]:
        """Was nur in fremder Sprache gleich heißt, bekommt die Fassung seines deutschen Namens.

        Zurück kommt, was danach noch gleich heißt und die Adresse braucht.
        """
        if self.sprache == "de" or len({d.get("name_de") for d in gruppe}) < 2:
            return gruppe
        for d in gruppe:
            if fassung := texte.eigene_fassung(self.sprache, d.get("name_de") or ""):
                d["name"] = fassung
        zahl = Counter(d["name"].casefold() for d in gruppe)
        return [d for d in gruppe if zahl[d["name"].casefold()] > 1]

    def _zusatzwerte_uebernehmen(self, kandidaten: list[dict]) -> None:
        """Angekreuzte Werte einschalten, die übrigen abgeschaltet anlegen.

        Wie beim Schalter für die Zeitwerte: Ein weggenommenes Häkchen schaltet
        ab und wirft nichts weg – Verlauf und eigener Name bleiben.
        """
        for kandidat in kandidaten:
            kandidat["enabled_default"] = kandidat["id"] in self.zusatzwerte
        self._zusatz_neu += kandidaten
        # Während eines Einlesens sammelt `_zusatz_neu`; ein einzelner Aufruf
        # schreibt sofort in die gültige Liste.
        if not self._zusatz_lauft:
            self.zusatzkandidaten += kandidaten
        self.devices += kandidaten
