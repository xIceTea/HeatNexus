"""Erkennung: welche Geräte und Datenpunkte die Anlage hat.

Aus Struktur (`GET /1`), kuratierten Tabellen, Menü-Ebenen und Netzwerkvariablen
entsteht die flache Deskriptorliste, die alle Plattformen lesen.
`DESKRIPTOR_VORGABE` nennt die Felder, die jeder Deskriptor trägt.
"""

from __future__ import annotations

import asyncio
from copy import copy
import logging
import re as _re
from xml.etree import ElementTree

import aiohttp

from .. import geraete, geraetetexte, texte
from ..const import (
    ADRESSFELDER,
    ADVANCED_LEVELS,
    EXTRA_OIDS_BY_FCT,
    FCT_CLIMATE_TYPES,
    FCT_ENTITY_MAP,
    FCT_NV,
    NUR_BUS_JE_FCT,
    ZUSTANDSSCHLUESSEL,
)
from ..device_db import get_enum, get_layers, get_name, get_programme, hat_tabelle
from ..exceptions import CannotConnect, InvalidAuth, WindhagerError, mit_text
from ..helpers import messgroesse
from . import gemeinsam, instanzen
from .gemeinsam import EBENENFOLGE, MELDUNGS_SENSOREN, gelesene_ebenen

_LOGGER = logging.getLogger(__name__)


# Die Felder eines Datenpunkt-Deskriptors und ihre Vorgabe. Plattformen, Panel,
# Dashboard und Diagnose lesen sie; fehlt eines, fällt das erst dort auf.
DESKRIPTOR_VORGABE: dict = {
    "id": None,
    "alt_id": None,
    "oid": None,
    "name": None,
    "type": "auto",
    # Die Bedienebene des Datenpunkts. `None` heißt: Die Herstellerliste führt
    # den kuratierten Eintrag in keiner Ebene.
    "level": None,
    "enabled_default": True,
    "enum": None,
    "enum_texte": None,
    "unit": None,
    "device_class": None,
    "state_class": None,
    "kanonisch": None,
    "category": None,
    "icon": None,
    "min": None,
    "max": None,
    "step": None,
    "press_value": None,
    # Bedienbar nur bei diesen Werten der Anlage: {"gn/mn": (Werte, ...)}.
    "freigabe": None,
    # Ein Bit des Werts statt des ganzen Werts (Bitmaske wie `2/2`).
    "bit": None,
    # Werte, bei denen ein Ein/Aus-Wert „an“ heißt, wo er auf einer Aufzählung sitzt.
    "an_bei": None,
    # Weitere Adressen derselben Funktion, die den Ein/Aus-Wert ebenfalls einschalten:
    # [{"adresse": "gn/mn", "bit": n}], ohne `bit` zählt jeder Wert über null.
    "oder": None,
    # Eine Zustandsadresse, deren Brennerphase vor dem eigenen Wert gilt:
    # {"adresse": "gn/mn", "an": (Phasen, ...)}.
    "phase": None,
    # Kennungszusatz aus `key_suffix`; trennt Entitäten auf derselben Adresse.
    "zusatz": None,
    # Schaltwerte eines Schalters auf einer Betriebswahl. Ohne Angabe gelten
    # 1 und 0.
    "ein_wert": None,
    "aus_wert": None,
    # Wo der Zustand steht, wenn er nicht an der eigenen Adresse liegt, und
    # welche Werte dort für einen Schalter „aus“ heißen.
    "zustand_oid": None,
    "zustand_aus": None,
    "write_prot": None,
    # Eigener Schreibweg statt PUT auf die Adresse, etwa „energy_pilot“ für `60/5`.
    "schreibweg": None,
    # Eine Änderung startet die Steuerung neu (Merkmal `restart` des Herstellers).
    "neustart": None,
    "nv_name": None,
    # Abgeleitete Werte: Bezugsadresse bzw. die Codes, die als Lauf gelten.
    "ausloeser_oid": None,
    # Bruchteil und Vorzeichen der Hysterese bei einem Schaltpunkt, dazu ihr
    # beim Einlesen gelesener Wert als Rückfall.
    "anteil": None,
    "hysterese_vorgabe": None,
    "laufphasen": None,
    "gruppe": None,
    # Beim Einlesen meldete die Anlage keinen Wert – der Eingang ist frei.
    "leer_beim_einlesen": None,
    "device_id": None,
    "alt_device_id": None,
    "device_name": None,
    "fct_type": None,
}


# Klarere, gruppierende Namen für einzelne auto-entdeckte Datenpunkte.
# HA sortiert Entities auf der Geräteseite nach dem Namen – mit gemeinsamem
# Präfix landen zusammengehörige Werte (z.B. WW-Zirkulation) beieinander.
NAME_OVERRIDES = {
    "5/6": "WW-Zirkulationspumpe Modus",
    # 39/107 meldet, ob das Befüllen gerade freigegeben ist; die Anforderung
    # läuft über die Betriebswahl des Kessels. Ohne eigenen Namen hießen beide
    # gleich und bekämen ihre Adresse angehängt.
    "39/107": "Lagerraum befüllen Freigabe",
    "39/5": "Lagerraumbefüllung Restlaufzeit",
    "5/70": "WW-Zirkulation Einschaltzeit",
    "5/71": "WW-Zirkulation Ausschaltzeit",
    # Die Herstellertabelle nennt 5/0 nur „Hysterese Ein". Sie gehört zur
    # Warmwasserladung: Geladen wird ab Sollwert minus diesem Wert.
    "5/0": "WW-Hysterese Ein",
    # 2/10 und 3/4 heißen in der Tabelle nur „Dauer" und „Temperatur". Sie sind
    # die beiden Einsteller der Funktion, die die Anleitung „Eco / Comfort"
    # nennt: eine Raumtemperatur, die für die eingestellte Zeit gilt.
    "2/10": "Eco/Comfort Dauer",
    "3/4": "Eco/Comfort Temperatur",
    # Ohne Eintrag in der Herstellertabelle; die Namen stehen in der Registertabelle
    # der Windhager-Anleitung „MODBUS-TCP Schnittstellenbeschreibung“.
    "20/116": "Entriegeln",
    "39/118": "Softwareversion dezimal",
    "39/119": "Hardwareversion dezimal",
    "46/100": "Zündung Kommando",
}


# Dasselbe je Funktionstyp, wo eine Adresse nur dort eindeutig ist. Die
# Herstellertabelle führt Namen ohne den Menütitel, unter dem sie am Gerät
# stehen – am Heizkreis heißt der Grenzwert sonst wie sein Messwert.
NAME_OVERRIDES_JE_FCT: dict[int, dict[str, str]] = geraete.NAMEN


def name_override(fct_type: object, gnmn: str) -> str | None:
    """Gepflegter Name eines Datenpunkts, Funktionstyp vor flacher Tabelle."""
    je_fct = NAME_OVERRIDES_JE_FCT.get(fct_type) or {}
    return je_fct.get(gnmn) or NAME_OVERRIDES.get(gnmn)


# Adressangaben in der statischen Navigation der Steuerung. Zwei Schreibweisen
# für dasselbe: `oidextension="4/80/0"` in der Zuordnung, `gnmn="03:61"` in der
# Navigation selbst.
_STATISCHE_ADRESSE = _re.compile(r"^0*(\d+)[:/]0*(\d+)(?:/\d+)?$")


def statische_positionen(xml: str) -> set[str]:
    """Adressen aus einer Ressourcendatei der statischen Navigation lesen.

    Die Steuerung führt einige Datenpunkte ausschließlich hier – der Menü-Abzug
    kennt sie nicht. Gelesen wird jedes Element, das eine Adresse trägt; welche
    Art dahinter steckt, entscheidet später die Metadatenabfrage.

    Fehlt oder taugt die Datei nichts, bleibt die Menge leer: Die Erkennung
    verliert dann nur diese Ergänzung, statt abzubrechen.
    """
    try:
        wurzel = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        return set()

    positionen = set()
    for element in wurzel.iter():
        for schluessel in ("oidextension", "gnmn"):
            if (treffer := _STATISCHE_ADRESSE.match(element.get(schluessel, ""))) is not None:
                positionen.add(f"{treffer.group(1)}/{treffer.group(2)}")
    return positionen


class ErkennungMixin:
    """Geräte und Datenpunkte der Anlage ermitteln."""

    # Ressourcendateien der statischen Navigation. Die erste ordnet die
    # Positionen den Funktionsarten zu, die zweite benennt sie; welche eine
    # Steuerung ausliefert, hängt an ihrer Fassung.
    _STATISCHE_RESSOURCEN = ("xml/StaticNavAssignment.xml", "xml/StaticNav.xml")
    # Kennungen aus der Menüansicht: Sie entstehen auch außerhalb der gewählten Ebenen und Filter.
    aufgenommen: frozenset[str] = frozenset()
    # Was die letzte volle Erkennung davon schon gesucht hat; Fehlendes darüber hinaus liest sie nach.
    aufgenommen_geprueft: frozenset[str] = frozenset()
    # Ob die Geräteauskunft seit dem Laden von der Steuerung kam, nicht nur aus dem gespeicherten Stand.
    geraeteinfo_gelesen = False
    # Gehört Nachbarklassen; die Typprüfung braucht die Angabe auch hier.
    modbus_typen: dict[str, int]
    ohne_behaelter: frozenset[str]
    _modbus_ziele: dict[str, tuple[str, int, int, bool, int]] | None
    _schaltstand: dict | None
    _schalt_kandidat: list[str] | None
    _schalt_gemeldet: list[str] | None
    _struktur_geaendert: bool

    def aufgenommen_in(self, prefix: str) -> set[str]:
        """Die aufgenommenen Adressen (`gn/mn`) einer Funktion."""
        anfang = f"{self._kennung(prefix)}-"
        return {
            f"{teile[0]}/{teile[1]}"
            for kennung in self.aufgenommen
            if kennung.startswith(anfang)
            and len(teile := kennung[len(anfang) :].split("-")) == 3
            and teile[2] == "0"
        }

    def aufgenommene_fehlen(self) -> bool:
        """Ob eine aufgenommene Kennung ohne Deskriptor ist, die noch keine Erkennung gesucht hat."""
        vorhanden = {d.get("id") for d in self.devices}
        return bool(self.aufgenommen - vorhanden - self.aufgenommen_geprueft)

    def funktionen_der_geraete(self) -> dict[str, dict]:
        """Typ und Name jeder Funktion mit Datenpunkten, auch der nur am Fingerabdruck erkannten.

        LON-Werte tragen eine eigene Funktion in der Adresse, gehören aber zum Gerät einer anderen.
        """
        return {
            praefix: {"fctType": d.get("fct_type"), "name": d.get("device_name")}
            for d in self.devices
            if d.get("oid")
            and d.get("device_name")
            and (praefix := self._praefix_aus_oid(d["oid"]))
            and str(d.get("device_id")).rpartition("-")[2] == praefix.rpartition("/")[2]
        }

    async def adresse_pruefen(self, oid: str) -> bool | None:
        """Ob das Aufnehmen der Adresse einen Wert anlegte; gefragt wird nur sie, der Bestand bleibt.

        None heißt: keine Antwort oder ein Fehler, der über die Adresse nichts sagt.
        """
        kennung = self._kennung(oid)
        if any(d.get("id") == kennung for d in self.devices):
            return True
        praefix = self._praefix_aus_oid(oid)
        if (funktion := self.funktionen_der_geraete().get(praefix)) is None:
            return False
        meta, fehlt, _luecken = await self._metadaten_lesen([oid])
        if oid not in meta:
            return False if oid in fehlt else None
        probe = copy(self)
        probe.devices, probe.oids, probe.aufgenommen = [], set(), frozenset({kennung})
        layers = get_layers(funktion["fctType"]) or {}
        probe._kandidaten_anlegen({oid: self._gnmn(praefix, oid)}, set(), layers, funktion, praefix)
        return any(probe._deskriptor_verfeinern(d, meta[oid], meta) for d in probe.devices)

    async def aufgenommene_nachlegen(self) -> bool:
        """Aufgenommene Adressen ohne Deskriptor einzeln anlegen, ohne die Menüs der Anlage zu lesen.

        False heißt: Eine Adresse liegt an keiner bekannten Funktion; das klärt nur die volle Erkennung.
        """
        offen = self.aufgenommen - {d.get("id") for d in self.devices} - self.aufgenommen_geprueft
        funktionen = self.funktionen_der_geraete()
        je_funktion = {
            praefix: {
                oid: gnmn
                for gnmn in self.aufgenommen_in(praefix)
                if self._kennung(oid := f"{praefix}/{gnmn}/0") in offen
            }
            for praefix in funktionen
        }
        zugeordnet = {self._kennung(oid) for k in je_funktion.values() for oid in k}
        if zugeordnet and not self._texte.namen:
            self._texte = await self._lade_geraetetexte()
        for praefix, kandidaten in je_funktion.items():
            fct_type = funktionen[praefix]["fctType"]
            ergaenzt = {*EXTRA_OIDS_BY_FCT.get(fct_type, ()), *get_programme(fct_type)}
            layers = get_layers(fct_type) or {}
            self._kandidaten_anlegen(kandidaten, ergaenzt, layers, funktionen[praefix], praefix)
        ohne_antwort: set[str] = set()
        if neu := [d for d in self.devices if d.get("id") in offen]:
            try:
                ohne_antwort = {self._kennung(o) for o in await self._nachgelegte_pruefen(neu)}
            except BaseException:
                self._nachgelegte_verwerfen(neu)
                raise
        # Ohne Antwort bleibt die Kennung offen; der nächste Start fragt sie wieder einzeln.
        self.aufgenommen_geprueft |= zugeordnet - ohne_antwort
        return offen <= zugeordnet

    def _nachgelegte_verwerfen(self, neu: list[dict]) -> None:
        """Halb angelegte Deskriptoren wieder entfernen; der nächste Start versucht es erneut."""
        kennungen = {d["id"] for d in neu}
        self.devices = [d for d in self.devices if d.get("id") not in kennungen]
        self.oids -= {d["oid"] for d in neu}

    async def _nachgelegte_pruefen(self, neu: list[dict]) -> set[str]:
        """Die neuen Deskriptoren nach ihren Metadaten ausrichten; zurück kommen die Adressen ohne Antwort."""
        meta, fehlt, luecken = await self._metadaten_lesen([d["oid"] for d in neu])
        await self._programme_am_objekt(meta, fehlt, luecken)
        weg = fehlt | luecken
        behalten = [
            d
            for d in neu
            if d["oid"] not in weg and self._deskriptor_verfeinern(d, meta.get(d["oid"]), meta)
        ]
        self._nachgelegte_verwerfen(neu)
        self.devices += behalten
        self.oids |= {d["oid"] for d in behalten}
        if behalten:
            self._namen_vereindeutigen()
        self._compute_poll_oids()
        return luecken

    async def _lade_geraetetexte(self) -> geraetetexte.Texte:
        """Das Textwerk der Steuerung lesen.

        Die Klartexte der Datenpunkte passen zur Fassung der Anlage und zur
        gewählten Sprache; die mitgelieferte Datenbank kennt nur Deutsch.

        Wie die statischen Positionen gehört das **nicht** in den
        Kurzdurchlauf: Der soll mit wenigen Anfragen stehen.
        """
        return await geraetetexte.laden(self._ressource, self.sprache)

    async def _statische_adressen(self) -> set[str]:
        """Positionen ermitteln, die die Anlage außerhalb der Menüs führt.

        Die Menü-Abfrage ist die Hauptquelle der Erkennung, aber nicht die
        einzige: Sonderzeitprogramm, Störspeicher und Passwort stehen in keiner
        Menü-Ebene. Die Anlage benennt sie selbst, deshalb steht hier keine
        gepflegte Liste – eine neuere Fassung bringt ihre Ergänzungen mit.
        """
        dateien = await asyncio.gather(
            *(self._ressource(pfad) for pfad in self._STATISCHE_RESSOURCEN)
        )
        adressen: set[str] = set()
        for xml in dateien:
            if xml:
                adressen |= statische_positionen(xml)
        _LOGGER.debug("Statische Navigation nennt %d Positionen", len(adressen))
        return adressen

    async def _lese_geraeteinfo(self) -> None:
        """Modell und Firmwarestand der Steuerung holen; `lookup /1` nennt nur die Knoten.

        Ältere Fassungen kennen den Endpunkt nicht, dann bleibt die Auskunft leer.
        Eine Antwort ohne bekannte Angaben lässt die bisherige stehen.
        """
        neu, bisher = await self.geraeteinfo_holen(), self.geraeteinfo
        # Bleibt die Auskunft leer, fragt der nächste Lauf neu; die LON-Fassung allein füllte sie.
        if not neu or any(bisher.get(f) and not neu.get(f) for f in ("device", "version")):
            return
        self.geraeteinfo_gelesen = True
        if bisher and bisher | neu == bisher:
            return
        # Die LON-Fassung gehört zum Webserver; nach einem Tausch der Steuerung gilt sie nicht mehr.
        gleich = bisher.get("device") == neu.get("device")
        self.geraeteinfo = {k: w for k, w in bisher.items() if k == "lonapp" and gleich} | neu
        self.modbus_neu_bilden()
        # Der Webserver 0.10.x nennt die Fassung seiner LON-Anwendung nur hier.
        lon, status = await self._get(f"{self.basis}/WsFUP7030/api/1.0/info/LONApp")
        if status == 200 and isinstance(lon, dict) and lon.get("version"):
            self.geraeteinfo["lonapp"] = str(lon["version"]).strip()

    async def geraeteinfo_auffrischen(self) -> bool:
        """Die Auskunft neu lesen und sagen, ob sie sich geändert hat; ein Fehlschlag lässt sie stehen."""
        bisher = self.geraeteinfo
        try:
            await self._lese_geraeteinfo()
        except (WindhagerError, aiohttp.ClientError, OSError, TimeoutError) as fehler:
            _LOGGER.debug("Auskunft von %s nicht aufgefrischt: %s", self.host, fehler)
        return self.geraeteinfo != bisher

    async def geraeteinfo_holen(self) -> dict:
        """Nur `info/deviceinfo`: Modell und Softwarestand, ohne die LON-Fassung; sonst leer."""
        daten, status = await self._get(f"{self.basis}/api/1.0/info/deviceinfo")
        return daten if status == 200 and isinstance(daten, dict) else {}

    @property
    def ist_touch(self) -> bool:
        """Ob sich die Steuerung als InfoWIN Touch zu erkennen gegeben hat."""
        return gemeinsam.ist_touch(self.geraeteinfo)

    async def _lese_knotendaten(self) -> None:
        """Die Werksbezeichnung je Knoten holen.

        `lookup /1` nennt unter `device` nur eine Zahl und unter `name` den
        vergebenen Namen; `nodes` nennt zusätzlich, wie der Hersteller den
        Baustein nennt. Für Baureihen, die die kuratierte Tabelle nicht kennt,
        ist das die einzige belastbare Modellangabe.
        """
        daten, status = await self._get(f"{self.basis}/api/1.0/nodes")
        if status != 200 or not isinstance(daten, list):
            self.werksbezeichnung = {}
            return
        self.werksbezeichnung = {
            str(knoten["nodeId"]): str(bezeichnung).strip()
            for knoten in daten
            if isinstance(knoten, dict)
            and knoten.get("nodeId") is not None
            and (bezeichnung := (knoten.get("device") or {}).get("name"))
        }

    def _name_fuer(self, gnmn: str, vorgabe: str | None, gepflegt: str | None = None) -> str | None:
        """Anzeigename eines Datenpunkts.

        Auf Deutsch führt die gepflegte Bezeichnung; der Gerätetext springt nur
        dort ein, wo keine vorliegt. Bei fremder Sprache ist es umgekehrt –
        sonst stünde die halbe Oberfläche weiter deutsch da.
        """
        geraet = self._texte.namen.get(gnmn)
        if self.sprache == "de":
            return vorgabe or geraet
        # Ein gepflegter Name trennt, was Gerät und Herstellertabelle gleich nennen.
        if gepflegt and (fassung := texte.eigene_fassung(self.sprache, gepflegt)):
            return fassung
        # Liefert die Steuerung kein Textwerk, springt die Herstellertabelle ein;
        # deren Lücken füllt, wie im Wörterbuch, die englische.
        englisch = get_name(gnmn, "en") if hat_tabelle(self.sprache) else None
        return geraet or get_name(gnmn, self.sprache) or englisch or vorgabe

    def _namensfelder(
        self,
        gnmn: str,
        vorgabe: str | None,
        rueckfall: str | None = None,
        gepflegt: str | None = None,
    ) -> dict:
        """Anzeigename, bei fremder Sprache dazu der deutsche als `name_de`.

        Poll-Takt, Statistikklasse und Oberfläche erkennen Datenpunkte an deutschen Wörtern.
        """
        name = self._name_fuer(gnmn, vorgabe, gepflegt)
        if self.sprache == "de":
            return {"name": name or rueckfall}
        woerterbuch = texte.Woerterbuch(self.sprache)
        if not name and rueckfall == f"Datenpunkt {gnmn}":
            name = woerterbuch("Datenpunkt {gnmn}").replace("{gnmn}", gnmn)
        elif not name and rueckfall and rueckfall.endswith(f" {gnmn}"):
            # Rückfall „<Bereich> <Adresse>“: Der Bereich steht im Wörterbuch.
            name = f"{woerterbuch(rueckfall.removesuffix(f' {gnmn}'))} {gnmn}"
        return {"name": name or rueckfall, "name_de": vorgabe or rueckfall}

    def _eigener_name(self, deutsch: str) -> dict:
        """Ein Name, den HeatNexus selbst vergibt: übersetzt, der deutsche daneben."""
        if self.sprache == "de":
            return {"name": deutsch}
        return {"name": texte.Woerterbuch(self.sprache)(deutsch), "name_de": deutsch}

    def _enum_texte_fuer(self, gnmn: str, fct_type: int | None = None) -> dict[int, str] | None:
        """Zustandstexte, die die Baureihe oder die Anlage selbst für diesen Datenpunkt führt.

        Auf Deutsch gilt sonst die gepflegte Tabelle, die mehr Datenpunkte abdeckt als das Textwerk.
        """
        if eigene := geraete.AUSWAHLTEXTE.get(fct_type, {}).get(gnmn):
            woerter = texte.Woerterbuch(self.sprache) if self.sprache != "de" else str
            # Werte ohne eigenen Text behalten den der Herstellerdatei.
            basis = get_enum(gnmn, self.sprache) or {}
            return basis | {wert: woerter(text) for wert, text in eigene.items()}
        if self.sprache == "de":
            return None
        if eigene := geraete.TABELLEN.get(gnmn):
            woerter = texte.Woerterbuch(self.sprache)
            return {wert: woerter(text) for wert, text in eigene.items()}
        return self._texte.enums.get(gnmn) or get_enum(gnmn, self.sprache)

    def _stoerungstexte(self) -> dict[int, str] | None:
        """Störungstexte der Anlage, für die Meldungssensoren.

        Nur bei fremder Sprache. Die gepflegte deutsche Tabelle führt deutlich
        mehr Codes als das Textwerk der Steuerung; auf Deutsch wäre der
        Wechsel ein Rückschritt.

        Sie hängt am Deskriptor und nicht an einem eigenen Speicher: So trägt
        der Erkennungsstand sie mit, und nach einem Neustart aus dem
        Zwischenspeicher steht sie ohne neuen Abruf wieder da.
        """
        if self.sprache == "de":
            return None
        return self._texte.stoerungen or None

    @staticmethod
    def _deskriptor(**felder) -> dict:
        """Ein Datenpunkt-Deskriptor mit allen Feldern, die er führen muss.

        Die Beschreibung entstand an drei Stellen – kuratierte Tabelle, Menü-
        Erkennung, LON-Adressraum – und lief auseinander: Die eine führte
        `level` und `enabled_default`, die andere nicht. Ein neues Feld musste
        dreimal nachgezogen werden, und wer eines vergaß, merkte es erst an
        einer Anlage.

        Was hier steht, ist die Form. Was ein Aufrufer nicht nennt, bleibt auf
        der Vorgabe.
        """
        return {**DESKRIPTOR_VORGABE, **felder}

    def _add_entity(
        self,
        definition: dict,
        prefix: str,
        device_id: str,
        fct: dict,
        level_of: dict[str, str] | None = None,
    ):
        """Create a device/entity descriptor from a curated table entry."""
        base = device_id if definition.get("node_level") else prefix
        oid = f"{base}{definition['oid']}"
        unique_id = self._kennung(oid)
        alt = self._alte_kennung(oid)
        if definition.get("key_suffix"):
            unique_id = f"{unique_id}-{definition['key_suffix']}"
            alt = f"{alt}-{definition['key_suffix']}"
        descriptor = self._deskriptor(
            id=unique_id,
            alt_id=alt,
            oid=oid,
            # `base`, nicht `prefix`: Knotenweite Datenpunkte hängen am Gerät,
            # nicht an der Funktion – sonst schneidet `_gnmn` die falsche
            # Länge ab.
            # Ein Eintrag mit Zusatz ist ein eigener Wert an derselben Adresse; der gepflegte
            # Name der Adresse gälte sonst auch für ihn.
            **self._namensfelder(
                self._gnmn(base, oid),
                definition["name"],
                gepflegt=definition["name"]
                if definition.get("key_suffix")
                else name_override(fct.get("fctType"), self._gnmn(base, oid)),
            ),
            type=definition["platform"],
            # Die Ebene des Herstellers gilt auch hier: Sie entscheidet, ob ein
            # Fachparameter ohne Freigabe nur lesbar bleibt.
            level=definition.get("ebene") or (level_of or {}).get(self._gnmn(base, oid)),
            unit=definition.get("unit"),
            enum=definition.get("enum"),
            enum_texte=self._enum_texte_fuer(self._gnmn(base, oid)),
            device_class=definition.get("device_class"),
            state_class=definition.get("state_class"),
            category=definition.get("category"),
            icon=definition.get("icon"),
            min=definition.get("min"),
            max=definition.get("max"),
            step=definition.get("step"),
            press_value=definition.get("press_value"),
            freigabe=definition.get("freigabe"),
            bit=definition.get("bit"),
            an_bei=definition.get("an_bei"),
            oder=definition.get("oder"),
            phase=definition.get("phase"),
            zusatz=definition.get("key_suffix"),
            ein_wert=definition.get("ein_wert"),
            aus_wert=definition.get("aus_wert"),
            zustand_oid=f"{base}/{zustand}/0" if (zustand := definition.get("zustand")) else None,
            zustand_aus=definition.get("zustand_aus"),
            schreibweg=definition.get("schreibweg"),
            # Wie die Menüwerte der Fachebene: ohne „Fachebene anzeigen“ ab Werk abgeschaltet.
            enabled_default=definition.get("enabled_default", True)
            and (definition.get("ebene") not in ADVANCED_LEVELS or self.enable_advanced),
            device_id=self._geraetekennung(prefix),
            alt_device_id=self._alte_kennung(prefix),
            device_name=fct["name"],
            fct_type=fct.get("fctType"),
        )
        self.devices.append(descriptor)
        self.oids.add(oid)

    async def _struktur_lesen(self) -> list[dict]:
        """Knoten und Funktionen der Anlage (`/1`); eine Absage wird zum passenden Fehler."""
        daten = await self.fetch("/1")
        if isinstance(daten, list):
            return daten
        if self._letzter_status in (401, 403):
            raise mit_text(InvalidAuth, "anmeldung_abgewiesen", anlage=self.host)
        raise mit_text(
            CannotConnect, "struktur_unlesbar", anlage=self.host, status=self._letzter_status
        )

    async def _discover(self, nur_kern: bool = False):
        """Geräte und Datenpunkte der Anlage ermitteln.

        Mit ``nur_kern`` werden ausschließlich die kuratierten Datenpunkte
        angelegt – ohne die Menü-Ebenen zu lesen.
        """
        self.oids = set()
        self.devices = []
        self._menue_luecken = {}
        self._wurzel_luecken = set()
        self._wurzel_ueberbrueckt = set()
        self._wurzel_ohne_antwort = set()
        json_devices = await self._struktur_lesen()
        self._struktur = self._strukturabdruck(json_devices)
        self._teilnamen = self._teilnamen_lesen(json_devices)
        if not self.geraeteinfo:
            await self._lese_geraeteinfo()
        elif not nur_kern:
            await self.geraeteinfo_auffrischen()
        if not self.werksbezeichnung:
            await self._lese_knotendaten()
        if nur_kern:
            statisch = set()
        else:
            statisch = await self._statische_adressen()
            self._texte = await self._lade_geraetetexte()

        self._seriennummern_sammeln(json_devices)
        typen: set[int] = set()
        adressraeume: list[tuple[str, tuple | None]] = []
        knoten = [d for d in json_devices if d.get("nodeId") is not None]
        for nummer, device in enumerate(knoten, 1):
            if not nur_kern:
                self.einlesen_geraet = (nummer, len(knoten))
            gefunden = await self._knoten_erkennen(device, statisch, nur_kern)
            typen |= gefunden[0]
            adressraeume += gefunden[1]
        if not nur_kern:
            self.mit_adressraum = bool(adressraeume)
            self._bus_entscheiden(typen)
            # Ob der Adressraum im Abdruck zählt, steht erst jetzt fest.
            self._struktur = self._strukturabdruck(json_devices)
            await self._adressraeume_lesen(adressraeume)
            self.bus_fehlt = False

        self._abfragetasten()

    def _funktion_zaehlt(self, fct_type) -> bool:
        """Sagen, ob die Erkennung eine Funktion dieser Art auswertet."""
        if fct_type == FCT_NV:
            return bool(self.lon or self.lon_grundumfang)
        return _typ_bekannt(fct_type)

    def _bus_entscheiden(self, typen: set[int]) -> None:
        """Ohne Wahl des Nutzers: Der Bus wird gelesen, wo nur er Werte einer Baureihe liefert."""
        if self.lon_wahl is None:
            self.lon = self.mit_adressraum and not typen.isdisjoint(NUR_BUS_JE_FCT)

    async def _adressraeume_lesen(self, adressraeume: list[tuple[str, tuple | None]]) -> None:
        """Die LON-Adressräume lesen, jeder mit dem Primärgerät seines Knotens.

        Ein Knoten ohne brauchbare Funktion – das Bedienteil – bekommt darüber sein eigenes
        Gerät; einen Kessel ergänzen die Werte an seinem.
        """
        if self.lon or self.lon_grundumfang:
            for prefix, primaer in adressraeume:
                await self._lese_nv(prefix, *(primaer or (None,) * 3))

    def _strukturabdruck(self, json_devices: list) -> list[str]:
        """Knoten und freie, auswertbare Funktionen aus `/1` als sortierte Liste.

        Gesperrte Funktionen zählen nicht; sie legt auch die Erkennung nicht an.
        """
        abdruck: set[str] = set()
        for knoten in json_devices:
            if not isinstance(knoten, dict) or knoten.get("nodeId") is None:
                continue
            abdruck.add(str(knoten["nodeId"]))
            for fct in knoten.get("functions") or ():
                if fct.get("lock") or not self._funktion_zaehlt(fct.get("fctType")):
                    continue
                abdruck.add(f"{knoten['nodeId']}/{fct.get('fctId')}/{fct.get('fctType')}")
        return sorted(abdruck)

    def _teilnamen_lesen(self, json_devices: list) -> dict[str, str]:
        """Die freien, auswertbaren Funktionen aus `/1` mit Knoten- und Funktionsnamen.

        LON-Adressräume fehlen: Ihr Schweigen ist häufig und gilt als überbrückt.
        """
        namen: dict[str, str] = {}
        knotennummern: dict[str, str] = {}
        buch = texte.Woerterbuch(self.sprache)
        for knoten in json_devices:
            if not isinstance(knoten, dict) or knoten.get("nodeId") is None:
                continue
            knotenname = str(knoten.get("name") or "").strip()
            for fct in knoten.get("functions") or ():
                art = fct.get("fctType")
                if fct.get("lock") or art == FCT_NV or not self._funktion_zaehlt(art):
                    continue
                teile = [knotenname, str(fct.get("name") or "").strip()]
                teile = [
                    t
                    for i, t in enumerate(teile)
                    if t not in geraete.OHNE_NAMEN and t not in teile[:i]
                ]
                prefix = f"/1/{knoten['nodeId']}/{fct.get('fctId')}"
                klasse = self.geraeteklasse.get(str(knoten["nodeId"]))
                bauart = geraete.funktionsname(fct, klasse, buch)
                namen[prefix] = " ".join(teile) or bauart or prefix
                knotennummern[prefix] = str(knoten["nodeId"])
        return self._gleiche_namen_trennen(namen, knotennummern)

    def _gleiche_namen_trennen(
        self, namen: dict[str, str], knotennummern: dict[str, str]
    ) -> dict[str, str]:
        """Gleich benannte Teile mit ihrer Knotennummer unterscheidbar machen."""
        anzahl: dict[str, int] = {}
        for name in namen.values():
            anzahl[name] = anzahl.get(name, 0) + 1
        vorlage = texte.Woerterbuch(self.sprache)("Knoten {knoten}")
        return {
            prefix: (
                f"{name} ({texte.fuellen(vorlage, knoten=knotennummern[prefix])})"
                if anzahl[name] > 1
                else name
            )
            for prefix, name in namen.items()
        }

    async def _struktur_pruefen(self, antwort: list | None = None) -> None:
        """`/1` mit dem Erkennungsstand vergleichen; erst zwei gleiche Abweichungen zählen.

        Ohne mitgegebene Antwort fragt der Client selbst; ein Fehlschlag ändert nichts.
        Während eines Einlesens setzt dessen Lauf den Abdruck; verglichen wird nicht.
        """
        if self.oids is None or self._geraete_waehrend_einlesen is not None:
            return
        if antwort is None:
            try:
                antwort = await self.fetch("/1")
            except Exception as fehler:
                _LOGGER.debug("Struktur von %s nicht lesbar: %s", self.host, fehler)
                return
        if not antwort or not isinstance(antwort, list):
            return
        abdruck = self._strukturabdruck(antwort)
        if self._struktur is None:
            # Ein Stand ohne Abdruck übernimmt die erste Antwort als Vergleichsstand.
            self._struktur = abdruck
            return
        if abdruck == self._struktur:
            self._struktur_kandidat = None
            self._struktur_pause = self._struktur_wartetakte = 0
            return
        if self._struktur_wartetakte:
            self._struktur_wartetakte -= 1
            return
        if abdruck == self._struktur_gemeldet:
            return
        if abdruck != self._struktur_kandidat:
            # Ein Busteilnehmer kann kurz fehlen; ein Vollabzug ist dafür zu teuer.
            self._struktur_kandidat = abdruck
            return
        self._struktur_gemeldet = abdruck
        self._struktur_geaendert = True
        _LOGGER.info(
            "%s: Der Aufbau der Anlage hat sich geändert; sie wird neu eingelesen.", self.host
        )

    def strukturaenderung_abholen(self) -> bool:
        """Sagen, ob seit der letzten Frage eine geänderte Struktur auffiel, und quittieren."""
        geaendert, self._struktur_geaendert = self._struktur_geaendert, False
        return geaendert

    def strukturaenderung_zurueckstellen(self) -> None:
        """Eine abgeholte Meldung liegen lassen; der nächste Takt meldet die Abweichung erneut."""
        self._struktur_gemeldet = None

    def _seriennummern_sammeln(self, json_devices: list[dict]) -> None:
        """Erst die Seriennummern einsammeln – alle Kennungen hängen daran."""
        for device in json_devices:
            if device.get("nodeId") is None:
                continue
            knoten = str(device["nodeId"])
            if neuron := device.get("neuronId"):
                self.neuron_by_node[knoten] = str(neuron)
            if klasse := geraete.geraeteklasse(device.get("programId")):
                self.geraeteklasse[knoten] = klasse
                self.programm_id[knoten] = str(device["programId"])

    async def _knoten_erkennen(
        self, device: dict, statisch: set[str], nur_kern: bool
    ) -> tuple[set[int], list[tuple[str, tuple | None]]]:
        """Die Funktionen eines Knotens und seine Meldungen anlegen.

        Zurück kommen die erkannten Funktionstypen und die LON-Adressräume mit dem Primärgerät.
        """
        node_id = device["nodeId"]
        device_id = f"/1/{node_id}"
        # Präfix, Name und Typ der ersten verwertbaren Funktion des Knotens = Primärgerät
        # (daran hängen die Meldungssensoren des Knotens)
        primaer: tuple | None = None
        nv_funktionen: list[dict] = []
        typen: set[int] = set()
        for fct in await self._funktionen_des_knotens(device, device_id, nur_kern):
            fct_type = fct.get("fctType")
            if fct.get("lock"):
                continue
            if fct_type == FCT_NV:
                # Der LON-Adressraum hat weder Bedienebenen noch eine kuratierte Tabelle.
                # Gelesen wird er nach allen Funktionen: Seine Werte gehören an deren Gerät,
                # und ob der Bus zählt, sagen erst die Baureihen.
                nv_funktionen.append(fct)
                continue
            if not _typ_bekannt(fct_type):
                continue
            typen.add(fct_type)
            prefix = f"{device_id}/{fct['fctId']}"
            primaer = primaer or (prefix, fct["name"], fct_type)
            await self._funktion_erkennen(fct, prefix, device_id, statisch, nur_kern)

        # Nicht an `FE01msg` dieses einen Abzugs knüpfen: Fehlt das Feld beim
        # Einlesen, bliebe der Knoten bis zur nächsten Erkennung ohne Störmeldung.
        if primaer is not None:
            self._meldungssensoren_anlegen(node_id, device_id, primaer)
        return typen, [(f"{device_id}/{fct['fctId']}", primaer) for fct in nv_funktionen]

    async def _funktionen_des_knotens(
        self, device: dict, device_id: str, nur_kern: bool
    ) -> list[dict]:
        """Die gemeldeten Funktionen mit Namen, bei Bedarf ergänzt um die nicht gemeldeten."""
        funktionen = list(device.get("functions", []))
        brauchbar = any(not f.get("lock") and _typ_bekannt(f.get("fctType")) for f in funktionen)
        if not brauchbar and not nur_kern:
            funktionen += await self._ungemeldete_funktionen(device_id, funktionen)
        klasse = self.geraeteklasse.get(str(device["nodeId"]))
        buch = texte.Woerterbuch(self.sprache)
        return [
            {**f, "name": geraete.funktionsname(f, klasse, buch) or f"Funktion {f.get('fctType')}"}
            for f in funktionen
        ]

    async def _funktion_erkennen(
        self, fct: dict, prefix: str, device_id: str, statisch: set[str], nur_kern: bool
    ) -> None:
        """Die Datenpunkte einer Funktion anlegen: kuratiert, aus den Menüs, ergänzt."""
        fct_type = fct.get("fctType")
        # Kuratierte Tabellen: beim Kurzdurchlauf übersprungen, damit
        # die Einrichtung nur wenige Anfragen kostet. Thermostat und
        # Meldungen entstehen weiter unten und reichen für den Start.
        layers = get_layers(fct_type) or {}
        if not nur_kern:
            level_of, _ = self._ebenen_und_gruppen(layers)
            klasse = self.geraeteklasse.get(prefix.split("/")[2])
            for definition in FCT_ENTITY_MAP.get(fct_type, []):
                if (klassen := definition.get("klassen")) and klasse not in klassen:
                    continue
                # Ausdrücklich der Fachebene zugeordnet: nur, wenn sie gelesen wird.
                if (
                    ebene := definition.get("ebene")
                ) in ADVANCED_LEVELS and ebene not in self.levels:
                    continue
                self._add_entity(definition, prefix, device_id, fct, level_of)

        # Sammel-Lesezugriff: Die Menü-Ebenen der Funktion liefern
        # sämtliche vorhandenen Datenpunkte inklusive Metadaten in
        # wenigen Anfragen. Das ist die Hauptquelle der Erkennung.
        # Eine nicht gemeldete Funktion wurde schon gelesen – ihr Typ
        # stammt aus genau diesen Datenpunkten. Ein zweiter Abruf
        # brächte nichts und kostete die Anlage ein Menü mehr.
        menu_data = fct.get("_menus")
        if menu_data is None:
            menu_data = {} if nur_kern else await self._read_function_menus(prefix, fct_type)
        self.menu_meta.update(menu_data)

        candidates, ergaenzt = self._kandidaten(
            prefix, fct_type, menu_data, layers, statisch, nur_kern
        )
        self._kandidaten_anlegen(candidates, ergaenzt, layers, fct, prefix)

        # Heizkreis additionally gets a climate entity
        if fct_type in FCT_CLIMATE_TYPES:
            self._thermostat_anlegen(fct, prefix, device_id)

    def _kandidaten(
        self,
        prefix: str,
        fct_type,
        menu_data: dict,
        layers: dict,
        statisch: set[str],
        nur_kern: bool,
    ) -> tuple[dict[str, str], set[str]]:
        """Die Adressen einer Funktion, die als Datenpunkt in Frage kommen, und die ergänzten."""
        # Datenpunkte, die die Anlage meldet, plus die bekannten
        # Ergänzungen, die in keinem Menü stehen (Zeitprogramme u. a.).
        candidates = {oid: self._gnmn(prefix, oid) for oid in menu_data}
        # Die Ergänzungen stehen in keiner Bedienebene – sonst wären sie
        # im Menü. Ohne eigenen Vermerk fielen sie deshalb gleich unten
        # als „Werksebene" wieder heraus, und das war kein theoretischer
        # Fall: `39/107` („Lagerraum befüllen: freigegeben/gesperrt")
        # und `39/5` (Restlaufzeit der Freigabe) wurden abgefragt,
        # angelegt wurden sie nie. Die Karte „Lagerraum befüllen" zeigte
        # deshalb weder Freigabe noch Restzeit – genau die zwei Angaben,
        # wegen derer man beim Befüllen überhaupt hinschaut.
        ergaenzt: set[str] = set()
        if nur_kern:
            return candidates, ergaenzt
        # Die statische Navigation gilt für die ganze Anlage und
        # nennt nicht, an welcher Funktion eine Position tatsächlich
        # sitzt. Sie wird deshalb überall angeboten; wo es sie nicht
        # gibt, antwortet die Anlage mit 404 oder 409 und die
        # Metadatenabfrage wirft den Datenpunkt wieder heraus.
        for gnmn in (
            *EXTRA_OIDS_BY_FCT.get(fct_type, ()),
            *statisch,
            *sorted(get_programme(fct_type)),
        ):
            candidates.setdefault(f"{prefix}/{gnmn}/0", gnmn)
            ergaenzt.add(gnmn)

        for gnmn in (*self._nachzulesen(prefix, menu_data, layers), *self.aufgenommen_in(prefix)):
            candidates.setdefault(f"{prefix}/{gnmn}/0", gnmn)
        return candidates, ergaenzt

    def _nachzulesen(self, prefix: str, menu_data: dict, layers: dict) -> list[str]:
        """Die Adressen der gewählten Ebenen, die die Erkennung einzeln prüft.

        Ohne Menüliste oder mit ausgefallener Ebene alle. Bei einer kurzen Ebene nur die Bereiche, aus denen sie lieferte.
        """
        gewaehlt = [g for liste in gelesene_ebenen(self.levels) for g in layers.get(liste, [])]
        anker = self._menue_luecken.get(prefix, set())
        if not menu_data or anker is None:
            return gewaehlt
        if not anker:
            return []
        # Eine Bedienebene der Datenbank umfasst mehrere Menüs; erst ihre Bereiche grenzen eines ein.
        bereiche = {
            g
            for adressen in (layers.get("groups") or {}).values()
            if anker & set(adressen)
            for g in adressen
        }
        return [g for g in gewaehlt if g in bereiche]

    @staticmethod
    def _ebenen_und_gruppen(layers: dict) -> tuple[dict[str, str], dict[str, str]]:
        """Bedienebene und Bereichsname je Adresse aus der Herstellerliste."""
        # Die Herstellerliste führt Datenpunkte mehrfach: `9/57` steht
        # an der Serviceebene *und* an der Werksebene. Es gilt die
        # zugänglichste, sonst verschluckt die Werksebene sie alle.
        level_of: dict[str, str] = {}
        for liste, level in EBENENFOLGE:
            for gnmn in layers.get(liste, []):
                level_of.setdefault(gnmn, level)
        # Bereichsnamen der Bedienebenen als Rückfall für Datenpunkte
        # ohne eigenen Namen (z.B. "Zündung 39/4").
        gruppe_of = {
            gnmn: bereich
            for bereich, adressen in (layers.get("groups") or {}).items()
            for gnmn in adressen
        }
        return level_of, gruppe_of

    def _kandidaten_anlegen(
        self, candidates: dict[str, str], ergaenzt: set[str], layers: dict, fct: dict, prefix: str
    ) -> None:
        """Je Kandidat in einer gewählten Ebene einen Deskriptor anlegen."""
        fct_type = fct.get("fctType")
        level_of, gruppe_of = self._ebenen_und_gruppen(layers)
        for oid, gnmn in candidates.items():
            if oid in self.oids:
                continue
            # Datenpunkte, die keiner Bedienebene zugeordnet sind,
            # gehören zur Werksebene: Sie erscheinen nur, wenn diese
            # ausdrücklich gewählt wurde. Die ausdrücklich ergänzten
            # sind davon ausgenommen – sie stehen von Hand in
            # `EXTRA_OIDS_BY_FCT`, gerade *weil* die Anlage sie in
            # keiner Ebene führt, und das ist eine Entscheidung und
            # kein Zufall.
            level = level_of.get(gnmn) or ("operate" if gnmn in ergaenzt else "oem")
            instanz = instanzen.instanz(fct_type, self.menu_meta.get(oid, {}).get("_ebenen"))
            if instanz is not None:
                level = "info" if instanz.messwerte else "operate"
            aufgenommen = self._kennung(oid) in self.aufgenommen
            if level not in self.levels and not aufgenommen:
                continue
            namen = self._namensfelder(
                gnmn,
                name_override(fct_type, gnmn) or get_name(gnmn),
                (f"{gruppe_of[gnmn]} {gnmn}" if gnmn in gruppe_of else None)
                or f"Datenpunkt {gnmn}",
                gepflegt=name_override(fct_type, gnmn),
            )
            # Service- und Werksebene sind vorhanden, aber standardmäßig deaktiviert
            # (pro Entity in Home Assistant aktivierbar oder über die Optionen).
            ein = level not in ADVANCED_LEVELS or self.enable_advanced
            if instanz is not None:
                namen = self._mit_instanz(namen, instanz)
                ein = instanz.messwerte and self._benannt(gnmn)
            self.devices.append(
                self._deskriptor(
                    id=self._kennung(oid),
                    alt_id=self._alte_kennung(oid),
                    oid=oid,
                    **namen,
                    level=level,
                    enabled_default=ein or aufgenommen,
                    enum=gnmn if get_enum(gnmn) or gnmn in ZUSTANDSSCHLUESSEL else None,
                    enum_texte=self._enum_texte_fuer(gnmn, fct_type),
                    device_id=self._geraetekennung(prefix),
                    alt_device_id=self._alte_kennung(prefix),
                    device_name=fct["name"],
                    fct_type=fct_type,
                )
                | ADRESSFELDER.get(gnmn, {})
            )
            self.oids.add(oid)

    def _mit_instanz(self, namen: dict, instanz: instanzen.Ebene) -> dict:
        """Den Namen um die Instanz ergänzen, etwa „Kollektortemperatur (Kollektor 2)“."""
        deutsch = f"{instanz.art} {instanz.nummer}"
        if self.sprache == "de":
            return {**namen, "name": f"{namen['name']} ({deutsch})"}
        fremd = f"{texte.Woerterbuch(self.sprache)(instanz.art)} {instanz.nummer}"
        return {"name": f"{namen['name']} ({fremd})", "name_de": f"{namen['name_de']} ({deutsch})"}

    def _benannt(self, gnmn: str) -> bool:
        """Ob Steuerung oder Herstellerdaten den Datenpunkt benennen; sonst ist er nicht belegt."""
        return bool(self._texte.namen.get(gnmn) or get_name(gnmn))

    def _thermostat_anlegen(self, fct: dict, prefix: str, device_id: str) -> None:
        """Ein Heizkreis bekommt zusätzlich ein Thermostat und dessen Hilfsadressen."""
        self.devices.append(
            {
                "id": f"{self._geraetekennung(prefix)}-thermostat",
                "alt_id": self._alte_kennung(device_id),
                "name": fct["name"],
                "type": "climate",
                "prefix": prefix,
                "device_id": self._geraetekennung(prefix),
                "alt_device_id": self._alte_kennung(prefix),
                "device_name": fct["name"],
                "fct_type": fct.get("fctType"),
            }
        )
        self.oids.update(
            [
                f"{prefix}/0/1/0",  # Raumtemperatur Ist
                f"{prefix}/1/1/0",  # Raumtemperatur Soll
                f"{prefix}/3/50/0",  # Betriebswahl
                f"{prefix}/2/10/0",  # Dauer Eco/Party (Resthandzeit)
                f"{prefix}/3/58/0",  # Behaglichkeitskorrektur
            ]
        )

    def _meldungssensoren_anlegen(self, node_id, device_id: str, primaer: tuple) -> None:
        """Geräte-Meldung (FE01msg, z.B. "PUR 09  OK") als Sensoren je Knoten.

        Angehängt an das Primärgerät. Quelle ist die /1-Discovery selbst.
        """
        primary_prefix, primary_name, primary_type = primaer
        for suffix, typ, name, icon in MELDUNGS_SENSOREN:
            self.devices.append(
                self._deskriptor(
                    id=f"{self._neuron(node_id)}-{suffix}",
                    alt_id=self._alte_kennung(f"{device_id}-{suffix}"),
                    type=typ,
                    node_id=str(node_id),
                    **self._eigener_name(name),
                    stoerungstexte=self._stoerungstexte(),
                    sprache=self.sprache,
                    category="diagnostic",
                    icon=icon,
                    device_id=self._geraetekennung(primary_prefix),
                    alt_device_id=self._alte_kennung(primary_prefix),
                    device_name=primary_name,
                    fct_type=primary_type,
                )
            )

    def _abfragetasten(self) -> None:
        """Je Anlagenteil eine Taste, die seine Werte sofort liest.

        Der zyklische Abruf staffelt nach Poll-Klasse; ein Zählerstand ist erst
        nach einer Viertelstunde wieder frisch.
        """
        for kennung, muster in {
            d["device_id"]: d
            for d in self.devices
            if d.get("device_id") and d.get("device_name") and d.get("oid")
        }.items():
            self.devices.append(
                {
                    "id": f"{kennung}-abfragen",
                    "alt_id": f"{muster.get('alt_device_id') or kennung}-abfragen",
                    "type": "refresh",
                    **self._eigener_name("Werte jetzt abfragen"),
                    # Ohne Kategorie steht die Taste im Abschnitt Steuerung,
                    # und der liegt auf der Geräteseite ganz oben.
                    "icon": "mdi:refresh",
                    "enabled_default": True,
                    "device_id": kennung,
                    "alt_device_id": muster.get("alt_device_id"),
                    "device_name": muster["device_name"],
                    "fct_type": muster.get("fct_type"),
                    "node_id": muster["oid"].strip("/").split("/")[1],
                }
            )

    def export_discovery(self) -> dict:
        """Discovery-Ergebnis für die Wiederverwendung (RAM- und Platten-Cache).

        Bewusst JSON-tauglich (Listen statt Sets), damit es per HA-Store
        persistiert werden kann.
        """
        return {
            "oids": sorted(self.oids) if self.oids is not None else None,
            "devices": [dict(d) for d in self.devices],
            "poll_oids": sorted(self.poll_oids),
            "objects_supported": self._objects_supported,
            "neuron_by_node": dict(self.neuron_by_node),
            "geraeteinfo": dict(self.geraeteinfo),
            "werksbezeichnung": dict(self.werksbezeichnung),
            "geraeteklasse": dict(self.geraeteklasse),
            "programm_id": dict(self.programm_id),
            "zusatzkandidaten": list(self.zusatzkandidaten),
            "struktur": list(self._struktur) if self._struktur is not None else None,
            "schaltstand": self._schaltstand,
            "ohne_behaelter": sorted(self.ohne_behaelter),
            "aufgenommen_geprueft": sorted(self.aufgenommen_geprueft),
            "modbus_typen": dict(self.modbus_typen),
            "lon": self.lon and not self.bus_fehlt,
            "adressraum": self.mit_adressraum,
            "vollstaendig": self._vollstaendig,
        }

    def restore_discovery(self, data: dict) -> None:
        """Discovery-Ergebnis aus dem Cache übernehmen (überspringt async_init)."""
        self.oids = set(data["oids"]) if data.get("oids") is not None else set()
        # Einheiten und Klassen werden neu bestimmt, nicht aus dem Cache
        # übernommen: Ein gespeicherter Stand kann von einer Fassung stammen,
        # die die Einheitentabelle noch nicht kannte. Der Aufruf ist
        # wiederholbar und ändert an einem aktuellen Stand nichts.
        self.devices = [messgroesse(dict(d)) for d in data.get("devices", [])]
        self.neuron_by_node = dict(data.get("neuron_by_node") or {})
        self.geraeteinfo = dict(data.get("geraeteinfo") or {})
        self.werksbezeichnung = dict(data.get("werksbezeichnung") or {})
        self.geraeteklasse = dict(data.get("geraeteklasse") or {})
        self.programm_id = dict(data.get("programm_id") or {})
        self.modbus_typen = dict(data.get("modbus_typen") or {})
        self._modbus_ziele = None
        self.zusatzkandidaten = [dict(k) for k in data.get("zusatzkandidaten") or []]
        self.aufgenommen_geprueft = frozenset(data.get("aufgenommen_geprueft") or ())
        # Fehlt der Abdruck, setzt ihn die nächste Strukturprüfung, ohne Einlesen.
        struktur = data.get("struktur")
        self._struktur = list(struktur) if isinstance(struktur, list) else None
        self._struktur_gemeldet = None
        self.mit_adressraum = bool(data.get("adressraum"))
        self._bus_entscheiden({d.get("fct_type") for d in self.devices})
        self.bus_fehlt = self.lon_wahl is None and self.lon and not data.get("lon")
        # Ohne gespeicherten Stand vergleicht erst das nächste Einlesen die Schaltwerte.
        schaltstand = data.get("schaltstand")
        self._schaltstand = schaltstand if isinstance(schaltstand, dict) else None
        self._schalt_kandidat = self._schalt_gemeldet = None
        self.ohne_behaelter = frozenset(data.get("ohne_behaelter") or ())
        # Die Auswahl kann sich seit dem Speichern geändert haben.
        for d in self.devices:
            if d.get("type") in self.ZUSATZTYPEN:
                d["enabled_default"] = d["id"] in self.zusatzwerte
            elif d.get("id") in self.aufgenommen:
                # Der Stand kann vor der Aufnahme entstanden sein; sonst schaltete der Abgleich den Wert ab.
                d["enabled_default"] = True
        # Abrufplan, Poll-Klassen und Zeitprogramme leiten sich aus den
        # Deskriptoren ab und werden deshalb neu bestimmt. Aus dem Zwischen-
        # speicher übernommen überlebte ein lückenhafter Plan jeden Neustart.
        self._compute_poll_oids()
        # object-Unterstützung aus dem Cache übernehmen (kein erneutes Probing).
        self._objects_supported = data.get("objects_supported")
        self._vollstaendig = bool(data.get("vollstaendig", True))


def _typ_bekannt(fct_type) -> bool:
    """Ob die Erkennung Datenpunkte dieses Typs anlegt: kuratiert, aus Ebenen oder je Instanz."""
    return fct_type in FCT_ENTITY_MAP or bool(get_layers(fct_type)) or fct_type in instanzen.EBENEN
