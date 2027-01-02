"""Der zyklische Abruf: Poll-Klassen, Fälligkeit, Zeitbudget, Zeitprogramme.

Die Steuerung beantwortet Anfragen nacheinander; Parallelität verkürzt keinen
Durchlauf. Die Adressen werden nach Klasse gestaffelt gelesen, und ein Durchlauf
endet mit dem Zeitbudget – der Rest kommt beim nächsten zuerst.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
import re as _re
import time
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .. import geraete
from ..const import (
    ABRUFMINUTEN_VORGABE,
    AUTOMATIK_ABRUF,
    BETRIEBSWERTE,
    BLOCK_MINDESTFRIST,
    FCT_CLIMATE_TYPES,
    FCT_ENTITY_MAP,
    FETCH_CONCURRENCY,
    FOLGEWERTE,
    GERAETEINFO_ADRESSEN,
    POLL_BEFUND,
    POLL_BLOCK,
    POLL_CONCURRENCY,
    POLL_EINHEITEN_TRAEGE,
    POLL_FAST,
    POLL_GERAETEKLASSEN_SCHNELL,
    POLL_KLASSEN,
    POLL_NORMAL,
    POLL_SLOW,
    POLL_TAEGLICH,
    POLL_TYPEN_SCHNELL,
    POLL_TYPEN_STELLWERT,
    POLL_WOERTER_SCHNELL,
    POLL_WOERTER_SOLL,
    POLL_WOERTER_TRAEGE,
    PROFILE,
    PROFILE_EINSTELLWERTE_TRAEGE,
    SYSTEMZEIT_NAMEN,
    TAGESWERTE,
    UHR_TIMEOUT,
    VORMERK_MAX_ALTER_S,
)
from ..device_db import get_layers, get_ruecksetzwerte
from ..error_texts import art_des_codes
from ..exceptions import CannotConnect, mit_text
from ..helpers import mustername, poll_takte
from ..lon import zuordnen as lon_zuordnen
from . import schreibsperre
from .abrufumfang import TAG_S, takte_im_budget, umfang, ziele_im_profil
from .gemeinsam import (
    FEHLGESCHLAGEN,
    MELDUNGS_SENSOREN,
    alarmcode_stoerung,
    endliche_zahl,
    gleicher_wert,
    gnmn_aus_oid,
    profil_ohne_wahl,
)
from .modulstille import Weg, knoten_aus_oid
from .stoerspeicher import NEU_PRUEFEN_NACH, stoercode
from .transport import antwortgrund

if TYPE_CHECKING:
    from ..protokoll import Protokollbudget

_LOGGER = logging.getLogger(__name__)

# Zeitprogramme je Stapel: so viele, wie die Steuerung ohnehin gleichzeitig bedient.
OBJEKTE_JE_STAPEL = 3
# Anteil des Zeitfensters, den die Zeitprogramme höchstens bekommen.
OBJEKTE_ANTEIL = 0.5
# `2/0` Alarmcode ohne Störung; die Touch-Anlage meldet „00000“, also 0.
KEIN_ALARMCODE = "0"
# Takt einer Nebenanfrage: in jedem Durchlauf oder nur im trägen.
JE_DURCHLAUF = "je_durchlauf"
IM_TRAEGEN = "im_traegen"
# Erst so viele Ablehnungen in Folge (404, 409 unbekannte Kennung) nehmen eine Adresse aus dem Abruf.
ABLEHNUNGEN_BIS_ABMELDEN = 3


def ist_zeitprogramm(wert) -> bool:
    """Prüfen, ob die Antwort ein Zeitprogramm ist und nicht irgendeine Liste.

    Der object-Endpunkt liefert für `typeId 30` je nach `subtypeId`
    Verschiedenes: ein Zeitprogramm (Blöcke aus Wochentagen und Schaltpunkten),
    einen Text (Gerätetyp „PW 400") oder die Funktionsliste eines Knotens
    (`[{"fctType": 25, "lock": false}]`). Die letzte ist ebenfalls eine Liste
    von Objekten und ging vorher als Zeitprogramm durch.
    """
    return (
        isinstance(wert, list)
        and bool(wert)
        and all(isinstance(b, dict) and ("weekdays" in b or "switchPoints" in b) for b in wert)
    )


class AbrufMixin:
    """Zyklischer Abruf und gezielte Lesevorgänge."""

    # Je schneller die Klasse, desto kleiner der Rang.
    _KLASSEN_RANG = {POLL_FAST: 0, POLL_NORMAL: 1, POLL_BEFUND: 2, POLL_SLOW: 3, POLL_TAEGLICH: 4}

    # Gewähltes Profil des Abrufs; `None` überlässt die Wahl der Art der Steuerung.
    profil_wahl: str | None = None
    # Minuten je Art der Werte im Profil „Individuell“.
    abrufminuten: tuple[int, ...] = ABRUFMINUTEN_VORGABE
    # Nur am InfoWIN Touch, gesetzt vom Coordinator; im Schongang bestimmt es die Takte.
    zugriffsprotokoll: Protokollbudget | None = None

    # OIDs, die statisch immer mitgepollt werden müssen, weil eine
    # Climate-Entity sie für Anzeige/Berechnung braucht.
    _CLIMATE_POLL_SUFFIXES = (
        "/0/1/0",  # Raumtemperatur Ist
        "/1/1/0",  # Raumtemperatur Soll (aktiv) = angezeigter Sollwert
        "/3/50/0",  # Betriebswahl
        "/2/10/0",  # Override-Restzeit (Timer) für Anzeige/Feedback
        "/3/58/0",  # Behaglichkeitskorrektur
        "/1/20/0",  # Heizkreispumpe (für hvac_action)
    )
    _THERMOSTATWERTE = frozenset(gnmn_aus_oid(s) for s in _CLIMATE_POLL_SUFFIXES)

    # Alle Meldungsfelder eines Geräts (FE01msg, FE02msg, …) – mehrere
    # gleichzeitige Störungen reihen sich aneinander.
    _FEMSG_RE = _re.compile(r"^FE\d+msg$")

    _ZEITSTEMPEL = "%Y-%m-%d %H:%M:%S"

    # Die Steuerung liefert Datum und Uhrzeit als Text. Welche Schreibweise
    # sie wählt, ist nicht für jede Baureihe belegt; deshalb mehrere.
    _DATUMSFORMATE = ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y")

    _UHRZEITFORMATE = ("%H:%M:%S", "%H:%M")

    @classmethod
    def _klasse_eintragen(cls, klassen: dict[str, str], oid: str, klasse: str) -> None:
        """Teilen sich mehrere Deskriptoren eine Adresse, gilt die schnellste.

        Ein abgeleiteter Wert ist abgeschaltet und damit träge eingestuft; er
        darf seine Quelle nicht ausbremsen.
        """
        if cls._KLASSEN_RANG.get(klasse, 9) < cls._KLASSEN_RANG.get(klassen.get(oid, ""), 9):
            klassen[oid] = klasse

    @property
    def geraeteliste(self) -> list[dict]:
        """Die Deskriptoren für den Abruf; während eines Erkennungslaufs die bisherigen."""
        if self._geraete_waehrend_einlesen is not None:
            return self._geraete_waehrend_einlesen
        return self.devices

    @property
    def abrufplan(self) -> set[str]:
        """Alle Adressen, die zyklisch gelesen werden.

        Fest angemeldete, von Entitäten nachgemeldete, abzüglich der von der
        Anlage abgelehnten und der aus dem Störspeicher. Die eine Stelle, an der das steht.
        """
        return self._plan_bestimmen()[0]

    @property
    def _aus_stoerspeicher(self) -> frozenset[str]:
        """Die Adressen, die statt eines Abrufs der Störspeicher liefert."""
        return self._plan_bestimmen()[1]

    def _plan_bestimmen(self) -> tuple[frozenset[str], frozenset[str]]:
        """Plan und ersetzte Adressen, neu nur bei geändertem Stand; dann fällt aus `_rest`, was wegfiel."""
        self._plan_auffrischen()
        mengen = (self.poll_oids, self._dynamic_oids, self._abgemeldet)
        ersetzen = self._alarmcode_aus_stoerspeicher(self.profil)
        stand = (self._planstand, ersetzen, *((id(m), len(m)) for m in mengen))
        if self._plan_zwischenstand is None or self._plan_zwischenstand[0] != stand:
            plan, ersetzt = self._plan_im_profil(self.poll_oids, self.profil)
            self._plan_zwischenstand = (stand, plan, ersetzt)
            self._rest &= plan | self._ruhend
        return self._plan_zwischenstand[1], self._plan_zwischenstand[2]

    def _plan_im_profil(
        self, poll_oids: set[str], profil: str
    ) -> tuple[frozenset[str], frozenset[str]]:
        """Plan und ersetzte Adressen zu `poll_oids` im Profil; liest nur, ändert nichts."""
        roh = (poll_oids | self._dynamic_oids) - self._abgemeldet
        ersetzen = self._alarmcode_aus_stoerspeicher(profil)
        ersetzt = frozenset(o for o in roh if ersetzen and self._alarmcode_ersetzt(o))
        return frozenset(roh - ersetzt), ersetzt

    def _funktionstyp(self, oid: str | None) -> int | None:
        """Der Funktionstyp der Funktion, zu der die Adresse gehört."""
        return self._funktionstypen.get(self._praefix_aus_oid(oid))

    def _alarmcode_aus_stoerspeicher(self, profil: str) -> bool:
        """Mit trägen Einstellwerten, sobald der Störspeicher antwortet; er sammelt die `FE01msg` aller Knoten."""
        return profil in PROFILE_EINSTELLWERTE_TRAEGE and self.stoerspeicher_vorhanden is True

    def _alarmcode_ersetzt(self, oid: str) -> bool:
        """Ob die Funktion die Adresse aus dem Störspeicher bezieht (`AUS_STOERSPEICHER`)."""
        felder = geraete.AUS_STOERSPEICHER.get(self._funktionstyp(oid), ())
        return gnmn_aus_oid(oid) in felder

    def _alarmcodes(self, eintraege: list[dict] | None) -> dict[str, str]:
        """`2/0` Alarmcode der Kesselregler aus dem jüngsten anliegenden Störeintrag ihrer Funktion.

        Ohne Eintrag gilt der zuletzt gelesene Wert, wenn er keine Störung meldet, sonst 0.
        """
        if eintraege is None or not self._alarmcode_aus_stoerspeicher(self.profil):
            return {}
        codes: dict[tuple[int, int | None], str] = {}
        for eintrag in eintraege:
            if (code := stoercode(eintrag)) is not None:
                codes.setdefault((eintrag.get("knoten"), eintrag.get("funktionstyp")), str(code))
        ergebnis: dict[str, str] = {}
        for oid in self._aus_stoerspeicher:
            knoten = int(self._praefix_aus_oid(oid).split("/")[2])
            gelesen = self._letzte_werte.get(oid)
            ruhe = gelesen if alarmcode_stoerung(gelesen) is False else KEIN_ALARMCODE
            fct = self._funktionstyp(oid)
            ergebnis[oid] = codes.get((knoten, fct)) or codes.get((knoten, None)) or ruhe
        return ergebnis

    def meldungen_ergaenzen(self, status: dict, eintraege: list[dict] | None) -> dict:
        """Ohne Gerätemeldungen und Störspeicher die Meldung je Kesselregler aus `2/0` Alarmcode."""
        if status or eintraege is not None or self.stoerspeicher_vorhanden is not False:
            return status
        codes: dict[str, list[str]] = {}
        for oid, wert in self._letzte_werte.items():
            if not self._alarmcode_ersetzt(oid) or (stoerung := alarmcode_stoerung(wert)) is None:
                continue
            anliegend = codes.setdefault(self._praefix_aus_oid(oid).split("/")[2], [])
            if stoerung:
                code = int(wert)
                anliegend.append(f"{art_des_codes(code)}{code:03d}")
        return {knoten: "  ".join(liste) or "OK" for knoten, liste in codes.items()}

    def _plan_auffrischen(self) -> None:
        """Adressen und Klassen neu bestimmen, wenn eine Abschaltung oder das Profil sie ändert."""
        # Während des Einlesens sind die Deskriptoren halb gebaut; das Ende rechnet ohnehin neu.
        if self._geraete_waehrend_einlesen is not None:
            return
        if self._plan_veraltet or self._plan_profil not in (None, self.profil):
            self._compute_poll_oids()

    def register_poll_oid(self, oid: str, klasse: str | None = None) -> None:
        """Eine Entity meldet ihre OID zum zyklischen Polling an.

        Eine eben angemeldete Adresse wird einmal gelesen, gleich welcher
        Klasse: Entities melden sich erst nach dem ersten Durchlauf an, und ein
        träger Wert stünde sonst bis zum nächsten langsamen Takt ohne Zahl da.
        Eine mitgegebene Klasse gilt, solange keine Entität einen schnelleren Takt hat.
        """
        if oid and oid not in self._abgemeldet:
            if klasse:
                anmeldungen = self._dynamic_klassen.setdefault(oid, {})
                anmeldungen[klasse] = anmeldungen.get(klasse, 0) + 1
            neu = oid not in self._dynamic_oids
            self._dynamic_oids.add(oid)
            self._planstand += neu
            self._oid_nutzer[oid] = self._oid_nutzer.get(oid, 0) + 1
            if neu and oid not in self._letzte_werte:
                self._rest.add(oid)

    def unregister_poll_oid(self, oid: str, klasse: str | None = None) -> None:
        """Eine entfernte/deaktivierte Entity meldet ihre OID ab.

        Gezählt wird, wer sie braucht: Ein Zählerstand und seine Ableitungen
        lesen dieselbe Adresse, und die eine abzuschalten darf die andere nicht
        blind stellen. Wer mit Klasse angemeldet hat, meldet mit derselben ab.
        """
        self._klasse_austragen(oid, klasse)
        offen = self._oid_nutzer.get(oid, 0) - 1
        if offen > 0:
            self._oid_nutzer[oid] = offen
            return
        self._oid_nutzer.pop(oid, None)
        self._dynamic_oids.discard(oid)
        self._dynamic_klassen.pop(oid, None)
        self._planstand += 1
        # Auch das vorgemerkte Erstlesen entfällt: Niemand wartet mehr darauf.
        self._rest.discard(oid)

    def _intern_gelesen(self) -> set[str]:
        """Was Anlagenzustand, Geräteinfo und Prüfungen lesen, gleich ob ihre Entität an ist."""
        bekannt = self.oids or set()
        return {
            oid
            for leser in self.interne_leser
            for oid in leser(self.devices)
            if not bekannt or oid in bekannt
        }

    def entitaet_abgeschaltet(self, kennung: str) -> None:
        """Eine Entität wurde in HA abgeschaltet; der Plan entsteht beim nächsten Abruf einmal neu."""
        self.abgeschaltet.add(kennung)
        self._plan_veraltet = True

    def _klasse_austragen(self, oid: str, klasse: str | None) -> None:
        """Nimmt eine Anmeldung mit Klasse zurück; danach gilt die schnellste übrige Klasse."""
        anmeldungen = self._dynamic_klassen.get(oid)
        if not klasse or not anmeldungen or klasse not in anmeldungen:
            return
        anmeldungen[klasse] -= 1
        if anmeldungen[klasse] <= 0:
            del anmeldungen[klasse]
        if not anmeldungen:
            del self._dynamic_klassen[oid]

    def _abmelden(self, oid: str, data, status: int) -> bool:
        """Einen abgelehnten Datenpunkt aus dem zyklischen Abruf nehmen.

        Die Anlage antwortet auf Positionen, die sie nicht führt, mit `404`
        oder mit `409` und unbekannter Kennung. Beim Einlesen der Metadaten
        wurden sie schon bisher verworfen – Positionen aus den Menü-Ebenen
        laufen daran jedoch vorbei und wurden anschließend in jedem Durchlauf
        erneut angefragt, obwohl die Antwort feststeht.

        Eine einzelne Ablehnung kann vorübergehend sein; abgemeldet wird erst
        nach mehreren in Folge, eine gelungene Antwort beginnt die Zählung neu.
        """
        grund = antwortgrund(data)
        if status == 404:
            self._nicht_gefunden.add(oid)
        elif status < 500:
            self._nicht_gefunden.discard(oid)
        if status != 404 and not (status == 409 and "invalid Identifier" in grund):
            if 200 <= status < 300:
                self._ablehnungen.pop(oid, None)
            return False
        if oid not in self._abgemeldet:
            ablehnungen = self._ablehnungen.pop(oid, 0) + 1
            # Schweigt das ganze Modul, sagt die Ablehnung nichts über die einzelne Adresse.
            if ablehnungen < ABLEHNUNGEN_BIS_ABMELDEN or self._modul_offen(oid):
                self._ablehnungen[oid] = ablehnungen
                _LOGGER.debug("Datenpunkt %s abgelehnt (%d. Mal): %s", oid, ablehnungen, grund)
                return True
            self._abgemeldet.add(oid)
            _LOGGER.info("Datenpunkt %s wird nicht mehr abgefragt: %s", oid, grund or status)
        self.poll_oids.discard(oid)
        self._dynamic_oids.discard(oid)
        self._oid_nutzer.pop(oid, None)
        self._dynamic_klassen.pop(oid, None)
        self._rest.discard(oid)
        self._planstand += 1
        return True

    def wieder_anmelden(self, oid: str) -> None:
        """Eine früher abgelehnte Adresse, die jetzt antwortet, wieder in den Abruf lassen."""
        if oid in self._abgemeldet:
            self._abgemeldet.discard(oid)
            self._planstand += 1

    @staticmethod
    def _poll_klasse(beschreibung: dict) -> str:
        """In welchem Takt ein Datenpunkt gelesen werden muss.

        Die Einstufung folgt dem, was der Wert *ist*, nicht wo er steht:
        Zählerstände und Restlaufzeiten bewegen sich in Stunden, Temperaturen
        und Betriebszustände in Sekunden. Im Zweifel bleibt es beim mittleren
        Takt – lieber einmal zu oft gelesen als eine Anzeige, die nachhinkt.
        """
        # Netzwerkvariablen sind die zweite Quelle, nie die erste: Was sie
        # führen, steht meist schon als Datenpunkt da. Sie laufen deshalb
        # langsam, außer die Namenstabelle nennt einen anderen Takt – Pumpe
        # und Ventil zeigt das Schaubild. Ohne diese Regel griffe die
        # Einstufung unten: „Temperatur" und „Pumpe" gälten als laufende
        # Betriebswerte und kämen auf 120 Anfragen je Stunde und Wert.
        # Der Kesselstatus am Modul ersetzt die fehlende Kesseltemperatur.
        if beschreibung.get("type") == "kessel_am_bus":
            return POLL_NORMAL
        if nv_name := beschreibung.get("nv_name"):
            return (lon_zuordnen(nv_name) or {}).get("poll_class", POLL_SLOW)

        typ = beschreibung.get("type") or ""
        if typ in POLL_TYPEN_SCHNELL:
            return POLL_FAST
        # „Energiezähler Wärmepumpe Wirkleistung“ ist eine Leistung, kein Zählerstand.
        if (
            beschreibung.get("device_class") in POLL_GERAETEKLASSEN_SCHNELL
            and typ not in POLL_TYPEN_STELLWERT
            and beschreibung.get("enabled_default", True)
        ):
            return POLL_FAST

        name = mustername(beschreibung).lower()
        if any(wort in name for wort in POLL_WOERTER_TRAEGE):
            return POLL_SLOW
        if beschreibung.get("state_class") in ("total", "total_increasing"):
            return POLL_SLOW
        if (beschreibung.get("unit") or "") in POLL_EINHEITEN_TRAEGE:
            return POLL_SLOW
        # Fachparameter der Service- und Werksebene werden standardmäßig
        # deaktiviert angelegt. Sie ändern sich nur, wenn jemand sie ändert.
        if not beschreibung.get("enabled_default", True):
            return POLL_SLOW

        # Vor der Namensprüfung: „Raumtemperatur Heizbetrieb" ist ein Sollwert,
        # kein Messwert. Der eigene Schreibvorgang liest sofort nach, eine
        # Änderung am Bediengerät steht im mittleren Takt an.
        if typ in POLL_TYPEN_STELLWERT:
            return POLL_NORMAL
        if any(wort in name for wort in POLL_WOERTER_SCHNELL):
            return POLL_FAST
        return POLL_NORMAL

    @property
    def profil(self) -> str:
        """Das Profil des Abrufs: die Wahl, sonst die Vorgabe."""
        return self.profil_wahl if self.profil_wahl in PROFILE else self.profil_vorgabe

    @property
    def profil_vorgabe(self) -> str:
        """Das Profil ohne eigene Wahl: am InfoWIN Touch der Schongang."""
        return profil_ohne_wahl(self.geraeteinfo)

    def profil_waehlen(self, wahl: str | None) -> None:
        """Das Profil festlegen; ohne gültige Wahl entscheidet die Art der Steuerung."""
        self.profil_wahl = wahl if wahl in PROFILE else None

    @staticmethod
    def _kuratierte_klasse(beschreibung: dict) -> str | None:
        """Der Takt, den die kuratierte Tabelle für den Datenpunkt festlegt, sonst None.

        Art und Name treffen einen Eingriff in die Betriebswahl nicht: Er ist Stellwert und Zustand.
        """
        oid = str(beschreibung.get("oid") or "")
        for definition in FCT_ENTITY_MAP.get(beschreibung.get("fct_type"), ()):
            if (
                definition.get("poll_class") in POLL_KLASSEN
                and oid.endswith(definition["oid"])
                and definition.get("key_suffix") == beschreibung.get("zusatz")
            ):
                return definition["poll_class"]
        return None

    def _klasse_im_profil(self, beschreibung: dict, profil: str) -> str:
        """Die Klasse eines Datenpunkts; außer im Standard laufen Einstellwerte träge.

        Im mittleren Takt bleibt, was die Steuerung selbst umstellt (`BETRIEBSWERTE`).
        """
        if gnmn_aus_oid(beschreibung.get("oid")) in GERAETEINFO_ADRESSEN:
            return POLL_TAEGLICH
        if kuratiert := self._kuratierte_klasse(beschreibung):
            return kuratiert
        klasse = self._poll_klasse(beschreibung)
        traege = profil in PROFILE_EINSTELLWERTE_TRAEGE
        if traege and klasse == POLL_FAST:
            return self._schnell_im_schongang(beschreibung)
        if (
            traege
            and klasse == POLL_NORMAL
            and beschreibung.get("type") in POLL_TYPEN_STELLWERT
            and gnmn_aus_oid(beschreibung.get("oid")) not in BETRIEBSWERTE
        ):
            return POLL_SLOW
        return klasse

    @classmethod
    def _schnell_im_schongang(cls, beschreibung: dict) -> str:
        """Schnell bleibt, was sich laufend bewegt; am Heizkreis Thermostat- und Automatikwerte immer.

        Vom Regler gerechnete Sollwerte und ihre Schaltpunkte laufen im mittleren Takt, Festwerte träge.
        """
        gnmn = gnmn_aus_oid(beschreibung.get("oid"))
        if beschreibung.get("fct_type") in FCT_CLIMATE_TYPES and (
            gnmn in cls._THERMOSTATWERTE or gnmn in AUTOMATIK_ABRUF
        ):
            return POLL_FAST
        typ = beschreibung.get("type")
        name = mustername(beschreibung).lower()
        if typ == "schaltpunkt" or (
            typ not in POLL_TYPEN_STELLWERT and any(wort in name for wort in POLL_WOERTER_SOLL)
        ):
            return POLL_NORMAL
        return POLL_FAST

    def mitzulesen(self, oid: str, wert: str) -> tuple[set[str], set[str]]:
        """Was nach dem Schreiben von `wert` auf `oid` mitgelesen wird, soweit es im Abruf steht.

        Die Gruppe der Herstellerliste einmal, außer im Standard und nur ihre trägen Stellwerte;
        ohne Beschreibung, wie die Heizgrenzen der Automatik, gilt eine Adresse als Stellwert.
        Die Folgewerte, bis sie sich bewegen.
        """
        gnmn = gnmn_aus_oid(oid)
        if not gnmn:
            return set(), set()
        plan = self.abrufplan
        praefix = self._praefix_aus_oid(oid)
        typ = self._funktionstyp(oid)
        folgen = set(FOLGEWERTE.get(gnmn, ()))
        for definition in FCT_ENTITY_MAP.get(typ, ()):
            if definition["oid"] != f"/{gnmn}/0":
                continue
            # Mehrere Tasten teilen sich eine Adresse; der geschriebene Wert trennt sie.
            if definition.get("platform") != "button" or definition.get("press_value", "1") == wert:
                folgen.update(definition.get("nachlesen", ()))
            if zustand := definition.get("zustand"):
                folgen.add(zustand)
        folgen_oids = {f"{praefix}/{f}/0" for f in folgen - {gnmn}} & plan
        if self.profil not in PROFILE_EINSTELLWERTE_TRAEGE:
            return set(), folgen_oids
        gruppe = {
            nachbar
            for mitglieder in ((get_layers(typ) or {}).get("groups") or {}).values()
            if gnmn in mitglieder
            for g in mitglieder
            if (nachbar := f"{praefix}/{g}/0") not in self._messwerte
            and nachbar in plan
            and self.abrufklasse(nachbar) == POLL_SLOW
        }
        return gruppe - folgen_oids - {oid}, folgen_oids

    def _compute_poll_oids(self) -> None:
        """Statisches Poll-Set: aktive Entities + Climate-Hilfs-OIDs.

        Service-/standardmäßig deaktivierte Entities landen NICHT hier –
        sie werden erst gepollt, wenn der Nutzer sie in HA aktiviert und
        die Entity sich per register_poll_oid() dynamisch anmeldet.
        """
        self._plan_veraltet = False
        self._plan_profil = self.profil
        self._planstand += 1
        self._funktionstypen = {}
        beschrieben, stellwerte = set(), set()
        for d in self.devices:
            if d.get("fct_type") is not None and d.get("oid"):
                self._funktionstypen.setdefault(self._praefix_aus_oid(d["oid"]), d["fct_type"])
                beschrieben.add(d["oid"])
                if d.get("type") in POLL_TYPEN_STELLWERT:
                    stellwerte.add(d["oid"])
        self._messwerte = beschrieben - stellwerte
        # Rücksetzbare Zähler und Tageswerte der Steuerung dürfen jederzeit fallen, ebenso
        # Restmengen in kg; der Gesamtverbrauch steht in `NUR_AUFWAERTS`.
        self._zaehler = {
            d["oid"]
            for d in self.devices
            if d.get("oid")
            and d["oid"] not in stellwerte
            and d.get("state_class") == "total_increasing"
            and d.get("unit") != "kg"
            and gnmn_aus_oid(d["oid"]) not in TAGESWERTE
            and gnmn_aus_oid(d["oid"]) not in get_ruecksetzwerte(d.get("fct_type"))
        }
        self.poll_oids, self._ruhend, self.poll_class = self._adressen_im_profil(
            self.devices, self.profil
        )
        self.time_programs = [d for d in self.devices if d.get("type") == "time_program"]
        self.objekt_texte = [
            d for d in self.devices if d.get("objekt") and d.get("type") != "time_program"
        ]

    def _adressen_im_profil(
        self, geraete: list[dict], profil: str
    ) -> tuple[set[str], set[str], dict[str, str]]:
        """Abruf, ruhende Adressen und Klassen im Profil; liest nur, ändert nichts."""
        poll: set = set()
        ruhend: set = set()
        objekte: set = set()
        klassen: dict[str, str] = {}
        for d in geraete:
            if d.get("type") == "climate":
                self._thermostat_eintragen(d, poll, ruhend, klassen)
                continue
            if d.get("type") == "time_program" or d.get("objekt"):
                # wird über den object-Endpunkt gelesen, nicht über lookup
                objekte.add(d.get("oid"))
                continue
            if d.get("type") == "button":
                # Eine Taste zeigt nichts an; ihre Adresse wird nur beschrieben.
                continue
            if not d.get("oid"):
                continue
            self._klasse_eintragen(klassen, d["oid"], self._klasse_im_profil(d, profil))
            if d.get("enabled_default", True):
                (ruhend if d.get("id") in self.abgeschaltet else poll).add(d["oid"])
        # Ein Objekt liest der object-Endpunkt, auch für die internen Leser; `lookup` trägt keinen Wert.
        poll |= self._intern_gelesen() - objekte
        # Die Climate-Endungen kommen ungeprüft dazu – ob eine Anlage die
        # Heizkreispumpe führt, weiß erst ihre Antwort. Ohne diesen Abzug
        # stünden abgelehnte Positionen nach jedem Neustart und jedem neuen
        # Einlesen wieder im Abruf, bis die Anlage sie erneut ablehnt.
        return poll - self._abgemeldet, ruhend - poll, klassen

    def _thermostat_eintragen(
        self, d: dict, poll: set, ruhend: set, klassen: dict[str, str]
    ) -> None:
        """Die Adressen eines Thermostats; abgeschaltet ruhen sie, was andere Leser anmelden, bleibt."""
        if d.get("id") in self.abgeschaltet:
            ruhend.update(self.climate_oids(d.get("prefix", "")))
            return
        for oid in self.climate_oids(d.get("prefix", "")):
            poll.add(oid)
            # Das Thermostat ist das Bedienelement der Anlage; es darf nicht hinterherlaufen.
            klassen[oid] = POLL_FAST

    def climate_oids(self, prefix: str) -> list:
        """Vollständige Climate-OIDs für einen Heizkreis-Prefix."""
        return [f"{prefix}{s}" for s in self._CLIMATE_POLL_SUFFIXES]

    async def fetch_oids(self, oids) -> dict:
        """Nur eine gezielte OID-Menge abfragen (für schnellen Burst-Refresh).

        Was die Anlage nicht beantwortet hat, fehlt im Ergebnis. Gelesene Werte
        des Abrufplans gehen in den Bestand, sonst ersetzte der nächste Durchlauf
        sie durch den älteren Stand.
        """
        beginn = self.naechste_folge()
        results = await asyncio.gather(*(self._fetch_oid(o) for o in oids))
        self._gelesenes_uebernehmen(results, nur_plan=True, beginn=beginn)
        gelesen = {
            oid: wert
            for oid, wert in results
            if wert is not FEHLGESCHLAGEN
            and not self._ueberholt(oid, beginn)
            and oid not in self._rueckschritte
        }
        return self.ueberlagern(gelesen)

    def naechste_folge(self) -> int:
        """Laufende Nummer für den Beginn einer Lesung und für jedes Schreiben."""
        self._folge += 1
        return self._folge

    def _ueberholt(self, oid: str, beginn: int) -> bool:
        """Ob die Adresse seit `beginn` geschrieben oder von einer später begonnenen Lesung gelesen ist."""
        return beginn < self._gilt_ab.get(oid, 0)

    def _gelesenes_uebernehmen(
        self, ergebnisse, nur_plan: bool = False, beginn: int | None = None
    ) -> set[str]:
        """Gelesene Werte in den Bestand legen; zurück kommen die misslungenen Adressen.

        `beginn` ist die Folgenummer der Lesung; ohne sie gelten die Werte als eben gelesen.

        Springt ein Wert von bekannt auf leer, bleibt die Adresse offen und wird einmal
        nachgelesen: Unter Last meldet die Steuerung für eine gültige Adresse ihre Leermarke.
        """
        plan = self.abrufplan if nur_plan else None
        beginn = self.naechste_folge() if beginn is None else beginn
        misslungen: set[str] = set()
        jetzt = dt_util.utcnow()
        for oid, wert in ergebnisse:
            if wert is FEHLGESCHLAGEN:
                misslungen.add(oid)
                continue
            if self._abgelehnt(oid, wert):
                if oid in self._letzte_werte and oid not in self._abgemeldet:
                    self._rest.add(oid)
                    continue
            else:
                self._stille.antwort(self._weg(oid))
            if oid in self.zurueckgehalten:
                self._rest.add(oid)
                continue
            if self._ueberholt(oid, beginn):
                continue
            if oid in self._nachtraege:
                self._nachtrag_pruefen(oid, wert)
            if plan is not None and oid not in plan:
                continue
            self._gilt_ab[oid] = beginn
            if self._rueckschritt_abwarten(oid, wert):
                self._rest.add(oid)
                continue
            verloren = wert is None and self._letzte_werte.get(oid) is not None
            self._letzte_werte[oid] = wert
            self._veraltet.discard(oid)
            self.gelesen[oid] = jetzt
            if verloren and oid not in self._abgemeldet:
                self._rest.add(oid)
            else:
                self._rest.discard(oid)
        return misslungen

    def _abgelehnt(self, oid: str, wert: object) -> bool:
        """Ob die Steuerung die Adresse eben nicht fand (404); das ist keine Antwort des Moduls."""
        return wert is None and oid in self._nicht_gefunden

    def _weg(self, oid: str) -> Weg:
        """Modul und Leseweg einer Adresse."""
        return knoten_aus_oid(oid), bool(self.modbus and self.modbus_gelesen((oid,)))

    def _modul_offen(self, oid: str) -> bool:
        """Ob vom Modul dieser Adresse in den letzten Durchläufen nichts kam."""
        return self._stille.offen(self._weg(oid))

    def modul_stumm(self, oid: str) -> bool:
        """Ob das Modul dieser Adresse nicht mehr antwortet."""
        return self._stille.stumm(self._weg(oid))

    def wert_ungueltig(self, oid: str) -> bool:
        """Ob der letzte Wert nicht mehr gilt: Das Modul schweigt, oder er stammt aus der Zeit davor.

        Was die Steuerung selbst aus dem Störspeicher liefert, hängt nicht am Modul.
        """
        if oid in self._aus_stoerspeicher:
            return False
        return oid in self._veraltet or self.modul_stumm(oid)

    @property
    def stumme_module(self) -> dict[str, str]:
        """Knotennummer und Name der Module, die nicht mehr antworten."""
        namen = {}
        for knoten in sorted(self._stille.stumme_knoten()):
            teile = (
                d.get("device_name")
                for d in self.geraeteliste
                if knoten_aus_oid(d.get("oid") or d.get("prefix") or "") == knoten
            )
            namen[knoten] = ", ".join(dict.fromkeys(t for t in teile if t)) or knoten
        return namen

    def _gegenproben(self, faellig: set[str]) -> set[str]:
        """Je Modul, das noch nicht als stumm gilt, aber zuletzt nicht antwortete, eine weitere Adresse.

        Scheitert immer nur dieselbe Adresse, hielte das sonst das ganze Modul für stumm.
        """
        weitere: dict[Weg, list[str]] = {}
        for oid in sorted(self.abrufplan - faellig):
            weg = self._weg(oid)
            if self._stille.offen(weg) and not self._stille.stumm(weg):
                weitere.setdefault(weg, []).append(oid)
        return {
            self._stille.probe(
                weg, [o for o in adressen if self._letzte_werte.get(o) is not None] or adressen
            )
            for weg, adressen in weitere.items()
        }

    def _stumme_zurueckstellen(self, faellig: set[str]) -> set[str]:
        """Ein stummes Modul mit einer Adresse je Durchlauf fragen; die übrigen folgen nach seiner Antwort."""
        je_weg: dict[Weg, list[str]] = {}
        for oid in sorted(faellig):
            if self.modul_stumm(oid):
                je_weg.setdefault(self._weg(oid), []).append(oid)
        zurueck = {
            oid
            for weg, adressen in je_weg.items()
            for oid in adressen
            if oid != self._stille.probe(weg, adressen)
        }
        self._rest |= zurueck
        return faellig - zurueck

    def _stille_zaehlen(self) -> None:
        """Nach einem Durchlauf festhalten, von welchen Modulen keine Lesung gelang."""
        plan = self.abrufplan
        self._stille.nur_diese({self._weg(oid) for oid in plan})
        self._stille.durchlauf(self._weg(oid) for oid in self._erfolglos)
        self._veraltet &= plan
        if self._stille.stumme_knoten():
            self._veraltet |= {
                oid for oid in plan & set(self._letzte_werte) if self.modul_stumm(oid)
            }
        self._rest |= self._veraltet - self._abgemeldet

    def _ohne_stumme(self, werte: dict[str, str | None]) -> dict[str, str | None]:
        """Die Werte stummer Module sind leer, bis sie neu gelesen sind; der Bestand bleibt stehen."""
        if not self._veraltet and not self._stille.stumme_knoten():
            return werte
        return {oid: None if self.wert_ungueltig(oid) else wert for oid, wert in werte.items()}

    def _rueckschritt_abwarten(self, oid: str, wert: str | None) -> bool:
        """Ob ein Zähler rückwärts läuft und die nächste Lesung das erst bestätigen muss.

        Home Assistant hielte eine einzelne falsche 0 für einen Neubeginn und zählte danach den
        ganzen Stand noch einmal. Verglichen wird mit der letzten Zahl, auch über eine Leermarke hinweg.
        """
        if oid not in self._zaehler and gnmn_aus_oid(oid) not in schreibsperre.NUR_AUFWAERTS:
            return False
        if (neu := endliche_zahl(wert)) is None:
            return False
        alt = self._zaehlerstand.get(oid)
        bestaetigt = oid in self._rueckschritte or oid in self._nachtraege
        if alt is not None and neu < alt and not bestaetigt:
            self._rueckschritte.add(oid)
            return True
        self._rueckschritte.discard(oid)
        self._zaehlerstand[oid] = neu
        return False

    def vormerken(self, oid: str, wert: str) -> None:
        """Einen geschriebenen Wert bis zur Bestätigung durch die Anlage anzeigen.

        Die Anlage nimmt den Auftrag entgegen und arbeitet ihn ab; bis dahin
        meldet sie den alten Wert. Ohne Vormerkung springt ein Schalter erst
        zurück und Sekunden später wieder um.
        """
        self._vorgemerkt[oid] = (str(wert), time.monotonic())
        self._gilt_ab[oid] = self.naechste_folge()

    def ueberlagern(self, werte: dict[str, str | None]) -> dict[str, str | None]:
        """Vorgemerkte Werte über die gelesenen legen.

        Die Vormerkung endet, sobald die Anlage denselben Wert meldet oder
        `VORMERK_MAX_ALTER_S` verstrichen ist. Sie sitzt an der Adresse, weil
        auf der Betriebswahl des Kessels mehrere Entitäten hängen.
        """
        if not self._vorgemerkt:
            return werte
        jetzt = time.monotonic()
        for oid, (wert, seit) in list(self._vorgemerkt.items()):
            if jetzt - seit > VORMERK_MAX_ALTER_S or (
                oid in werte and gleicher_wert(werte[oid], wert)
            ):
                del self._vorgemerkt[oid]
                continue
            werte[oid] = wert
        return werte

    def gemeldeter_wert(self, oid: str) -> str | None:
        """Was die Anlage für die Adresse zuletzt selbst gemeldet hat; eine Vormerkung zählt nicht."""
        return self._letzte_werte.get(oid)

    def gemeldet(self, oid: str, wert: str) -> bool:
        """Ob die Anlage diesen Wert zuletzt selbst gemeldet hat, gleich in welcher Schreibweise."""
        return gleicher_wert(self._letzte_werte.get(oid), wert)

    def nachholen(self, oids) -> None:
        """Adressen des Abrufplans im nächsten Durchlauf lesen, gleich welcher Klasse."""
        self._rest.update(set(oids) & self.abrufplan)

    def programm_nachholen(self, oid: str) -> None:
        """Ein Zeitprogramm im nächsten Durchlauf lesen, statt erst im trägen Takt."""
        if any(tp["oid"] == oid for tp in self.time_programs):
            self._programme_nachlesen.add(oid)

    async def _programme_nachholen(self, letzter_versuch: bool) -> None:
        """Offene Zeitprogramme lesen, bis die Anlage antwortet oder der träge Takt ohnehin alle liest."""
        for oid in list(self._programme_nachlesen):
            if await self.refresh_object(oid) is not None or letzter_versuch:
                self._programme_nachlesen.discard(oid)

    async def _fetch_time_programs(self, ende: float | None = None) -> dict:
        """Read the known time programs via the object endpoint, within `ende`.

        Was bis `ende` nicht gelesen ist, kommt im nächsten Durchlauf dran.
        Prüft beim ersten Lesen, ob das Gerät den object-Endpunkt lokal führt.
        """
        objekte = self.time_programs + self.objekt_texte
        if self._objects_supported is False or not objekte:
            self._objekte_offen = []
            return {}
        if not self._objekte_offen:
            self._objekte_offen = self.time_programs + self._faellige_texte()
            self._objekte_status = []

        # Ungelesene behalten ihren letzten Stand; nur eine Absage nimmt ein Objekt weg.
        ausgang = dict(self._letzte_objekte)
        objects = dict(ausgang)
        any_ok = False
        while self._objekte_offen and (ende is None or time.monotonic() < ende):
            stapel = self._objekte_offen[:OBJEKTE_JE_STAPEL]
            del self._objekte_offen[:OBJEKTE_JE_STAPEL]
            results = await asyncio.gather(*(self.fetch_object(tp["oid"]) for tp in stapel))
            for tp, (data, st) in zip(stapel, results, strict=False):
                self._objekte_versucht.add(tp["oid"])
                self._objekte_status.append(st)
                self._text_nachlesen_merken(tp, st)
                if st != 200 or not isinstance(data, dict) or "value" not in data:
                    if st in self._OBJEKT_ABSAGE:
                        objects.pop(tp["oid"], None)
                    continue
                any_ok = True
                self._objekt_einordnen(tp, data["value"], objects)

        # Ein Programm, das der Nutzer währenddessen gespeichert hat, ist neuer als der Durchlauf.
        objects |= {o: w for o, w in self._letzte_objekte.items() if ausgang.get(o) is not w}
        # Eine Absage entscheidet erst, wenn der Durchlauf alle Objekte gesehen hat.
        status = [] if self._objekte_offen else self._objekte_status
        objekte = self._objektendpunkt_entscheiden(objekte, status, any_ok)
        if objekte:
            # Das Einlesen im Hintergrund kann die Listen während des Lesens erneuert haben.
            objekte = self.time_programs + self.objekt_texte
        else:
            self._objekte_offen = []
        self.time_programs = [tp for tp in objekte if tp.get("type") == "time_program"]
        self.objekt_texte = [tp for tp in objekte if tp.get("type") != "time_program"]
        # Ein neues Einlesen kann Objekte gestrichen haben.
        bekannt = {tp["oid"] for tp in objekte}
        return {oid: wert for oid, wert in objects.items() if oid in bekannt}

    # Antworten, mit denen die Anlage ein Objekt ausdrücklich nicht führt.
    _OBJEKT_ABSAGE = (404, 409)

    def _text_nachlesen_merken(self, tp: dict, status: int) -> None:
        """Ein Textobjekt ohne Antwort oder mit Fehler liest der nächste träge Takt erneut."""
        if tp.get("type") == "time_program":
            return
        if status == 200 or status in self._OBJEKT_ABSAGE:
            self._texte_nachlesen.discard(tp["oid"])
        else:
            self._texte_nachlesen.add(tp["oid"])

    def _faellige_texte(self) -> list[dict]:
        """Textobjekte beim Start und einmal am Tag; ein neues oder gescheitertes im trägen Takt."""
        jetzt = time.monotonic()
        if self._texte_angestanden is None or jetzt - self._texte_angestanden >= TAG_S:
            self._texte_angestanden = jetzt
            return list(self.objekt_texte)
        erledigt = self._objekte_versucht - self._texte_nachlesen
        return [d for d in self.objekt_texte if d["oid"] not in erledigt]

    def _objekt_einordnen(self, tp: dict, wert, objects: dict) -> None:
        """Ein gelesenes Objekt als Zeitprogramm oder als Textwert ablegen."""
        if wert is None or (isinstance(wert, str | list | dict) and not wert):
            # Eine leere Antwort ist kein Textwert. Als Text geführt stünde
            # „None" in der Entität, und ein Zeitprogramm bliebe umgestuft.
            return
        if ist_zeitprogramm(wert):
            objects[tp["oid"]] = wert
            return
        # Kein Zeitprogramm, sondern ein einfacher Wert (Modulinfo,
        # Software-/Hardwarestand). Als Textsensor führen.
        self._object_texts[tp["oid"]] = str(wert)
        tp["type"] = "string_sensor"
        tp["objekt"] = True
        _LOGGER.debug(
            "%s (%s) ist kein Zeitprogramm, sondern ein Textwert", tp.get("name"), tp["oid"]
        )

    def _objektendpunkt_entscheiden(self, objekte: list, status: list, any_ok: bool) -> list:
        """Beim ersten Lesen festhalten, ob die Anlage den object-Endpunkt führt.

        Ein `200` entscheidet sofort. Absagen (4xx außer Anmeldung) entscheiden nur, wenn
        jedes Objekt eines vollen Durchlaufs eine bekam; ohne Antwort bleibt es offen.
        """
        if self._objects_supported is not None:
            return objekte
        if any_ok:
            self._objects_supported = True
            return objekte
        if not status or not all(400 <= st < 500 and st not in (401, 403) for st in status):
            return objekte
        self._objects_supported = False
        _LOGGER.info("object-Endpunkt lokal nicht verfügbar – Zeitprogramme werden übersprungen")
        tp_oids = {tp["oid"] for tp in objekte}
        self.devices = [d for d in self.devices if d.get("oid") not in tp_oids]
        return []

    async def refresh_object(self, oid: str):
        """Ein einzelnes Zeitprogramm sofort neu lesen.

        Zeitprogramme laufen im langsamen Takt mit – wer eines schreibt, sähe
        seinen eigenen Stand sonst bis zu mehrere Minuten lang nicht. Nach dem
        Schreiben wird deshalb genau dieses eine Objekt nachgelesen, nicht
        alle: Jedes kostet eine eigene Anfrage an der Anlage.

        Zurück kommen die Blöcke, oder ``None``, wenn die Anlage nichts
        Brauchbares liefert – dann bleibt der zuletzt bekannte Stand stehen.
        """
        data, status = await self.fetch_object(oid)
        if status != 200 or not isinstance(data, dict) or "value" not in data:
            return None
        wert = data["value"]
        if not ist_zeitprogramm(wert):
            return None
        self._letzte_objekte[oid] = wert
        return wert

    async def _fetch_status(self) -> dict:
        """Aktuelle Geräte-Meldungen (FExxmsg) je Knoten neu lesen."""
        return (await self._meldungen_lesen())[0]

    @property
    def meldungen_gelesen(self) -> bool:
        """Ob ein Durchlauf die Meldungen aus `/1` liest: nur mit einem Meldungs-/Klartext-Sensor."""
        typen = {typ for _, typ, _, _ in MELDUNGS_SENSOREN}
        return any(d.get("type") in typen for d in self.geraeteliste)

    async def _meldungen_lesen(self) -> tuple[dict, list | None]:
        """Meldungen je Knoten und die rohe `/1`-Antwort, die je Gerät FE01msg mitliefert.

        Gelesen wird nur, wenn ein Meldungs-/Klartext-Sensor existiert; sonst ist die Antwort `None`.
        """
        if not self.meldungen_gelesen:
            return {}, None
        try:
            devs = await self.fetch("/1")
        except Exception as e:
            _LOGGER.debug("Meldungen nicht lesbar: %s", e)
            devs = None
        if not isinstance(devs, list):
            # Wie bei den Werten: Ein Fehlschlag lässt den letzten Stand stehen.
            return dict(self._letzte_meldungen), None
        out: dict = {}
        genannt: set[str] = set()
        for dev in devs:
            nid = dev.get("nodeId") if isinstance(dev, dict) else None
            if nid is None:
                continue
            genannt.add(str(nid))
            msgs = [str(v) for k, v in dev.items() if self._FEMSG_RE.match(k) and v]
            if msgs:
                out[str(nid)] = "  ".join(msgs)
        # Fehlt ein Knoten zum ersten Mal, ist das noch keine Auskunft über seine Meldung.
        fehlt = self._letzte_meldungen.keys() - genannt
        out.update({nid: self._letzte_meldungen[nid] for nid in fehlt - self._knoten_vermisst})
        self._knoten_vermisst = fehlt
        self._letzte_meldungen = out
        return out, devs

    @property
    def noch_offen(self) -> int:
        """Fällige Adressen, die der letzte Abruf in seiner Zeit nicht mehr gelesen hat."""
        return self._ungelesen

    def statistik(self) -> dict:
        """Kennzahlen des Abrufverhaltens – für die Diagnose.

        Erst mit diesen Zahlen lässt sich beurteilen, ob eine Änderung am
        Abrufverhalten etwas gebracht hat. Vorher war jede Aussage dazu
        geschätzt.
        """
        laufzeit = max(time.monotonic() - self.gestartet, 1.0)
        return {
            # Logische Anfragen seit dem letzten Einlesen, das sie nullt; ohne Wiederholung und
            # Anmeldung. Was die Anlage tatsächlich erreicht, zählt `sendeversuche`.
            "logische_anfragen": self.request_count,
            "logische_anfragen_je_stunde": round(self.request_count / laufzeit * 3600),
            "anfragen_fehlgeschlagen": self.request_errors,
            # Jeder Sendeversuch samt Aufforderung zur Anmeldung (401); auch einer, der die Anlage
            # nie erreicht und deshalb nicht im Protokoll des Webservers steht.
            "sendeversuche": self.anfragen_insgesamt,
            "anmeldeaufforderungen": self.anmeldeaufforderungen,
            # Antworten wie 502 oder 504: Die Steuerung antwortete, lieferte aber keinen Wert.
            "fehlantworten": dict(sorted(self.fehlantworten.items())),
            "dauer_je_anfrage_ms": (
                round(self.request_seconds / self.request_count * 1000, 1)
                if self.request_count
                else None
            ),
            # Wartezeit in der eigenen Warteschlange. Ist sie groß gegenüber
            # der Antwortzeit, hilft nicht eine schnellere Anlage, sondern
            # weniger Anfragen oder mehr gleichzeitige.
            "wartezeit_je_anfrage_ms": (
                round(self.queue_seconds / self.request_count * 1000, 1)
                if self.request_count
                else None
            ),
            "abrufe": self.poll_count,
            "dauer_je_abruf_s": (
                round(self.poll_seconds / self.poll_count, 2) if self.poll_count else None
            ),
            "laufzeit_min": round(laufzeit / 60, 1),
            "gleichzeitige_anfragen": FETCH_CONCURRENCY,
            "gleichzeitige_abfragen": POLL_CONCURRENCY,
            # Was der letzte Durchlauf gekostet hat.
            "anfragen_je_abruf": self._poll_anfragen,
            # Was er nicht mehr geschafft hat. Dauerhaft hohe Werte heißen:
            # Das Zeitfenster ist für diese Anlage zu knapp.
            "noch_offen": len(self._rest),
            "abgemeldet": len(self._abgemeldet),
            "stumme_module": len(self._stille.stumme_knoten()),
        }

    @property
    def _unter_budget(self) -> bool:
        """Ob das Zugriffsprotokoll des Touch die Takte bestimmt."""
        return self.zugriffsprotokoll is not None and self.zugriffsprotokoll.unter_budget

    def _takte(self) -> dict[str, int]:
        """Wie viele Durchläufe eine Poll-Klasse aussetzt; unter dem Budget fest, nur der Tag folgt dem Abstand."""
        if self._unter_budget:
            return takte_im_budget(self._abstand_s())
        ziele = ziele_im_profil(self.profil, self.ist_touch, self.abrufminuten)
        return poll_takte(self.update_interval, ziele)

    def _abstand_s(self) -> float:
        """Abstand zweier Durchläufe: unter dem Budget der gerechnete, sonst das Intervall."""
        return (self._unter_budget and self.zugriffsprotokoll.abstand_s) or self.update_interval

    def leseabstand(self, oid: str) -> timedelta:
        """Planmäßiger Abstand zwischen zwei Abrufen einer Adresse."""
        return timedelta(seconds=self._takte().get(self.abrufklasse(oid), 1) * self._abstand_s())

    def abrufumfang(self) -> dict:
        """Anfragen je Durchlauf aus dem Abrufplan, je Klasse und je Gerät; dazu die gemessenen."""
        ergebnis = self._umfang_aus(self.abrufplan, self.poll_class, self._takte())
        # Gegenprobe: alle Sendeversuche der Durchläufe, samt dem ersten, der alles liest.
        ergebnis["gemessen_je_durchlauf"] = (
            round(self.anfragen_im_abruf / self.poll_count, 1) if self.poll_count else None
        )
        return ergebnis

    def abrufumfang_im_profil(self, profil: str, takte: dict[str, int]) -> dict:
        """Der Umfang, als liefe das Profil mit diesen Takten; Plan, Klassen und Rest bleiben unberührt."""
        poll, _ruhend, klassen = self._adressen_im_profil(self.geraeteliste, profil)
        plan, _ersetzt = self._plan_im_profil(poll, profil)
        return self._umfang_aus(plan, klassen, takte)

    @staticmethod
    def _liest_lookup(d: dict) -> bool:
        """Ob eine Entität ihre Adresse über `lookup` liest: keine Taste, kein Objekt, kein Thermostat."""
        return d.get("type") not in ("button", "time_program", "climate") and not d.get("objekt")

    def abrufumfang_wenn(
        self,
        profil: str,
        takte: dict[str, int],
        abgeschaltet: set[str],
        anmeldungen: dict[str, str | None],
        ohne: set[str],
    ) -> dict:
        """Der Umfang, wären `abgeschaltet` aus und statt der Anmeldungen in `ohne` nur `anmeldungen` da.

        Für die Wahl des Sparbestands; Plan, Klassen und Anmeldungen bleiben unberührt.
        """
        bisher, self.abgeschaltet = self.abgeschaltet, abgeschaltet
        try:
            poll, _ruhend, klassen = self._adressen_im_profil(self.geraeteliste, profil)
        finally:
            self.abgeschaltet = bisher
        # Eine Entität meldet ihre Adresse selbst an; was die Wahl aus- oder einschaltet, folgt.
        weg = {d.get("oid") for d in self.geraeteliste if d.get("id") in abgeschaltet - bisher}
        dazu = {
            d["oid"]
            for d in self.geraeteliste
            if d.get("id") in bisher - abgeschaltet and d.get("oid") and self._liest_lookup(d)
        }
        dynamisch = (self._dynamic_oids - ohne - weg) | dazu | set(anmeldungen)
        ersetzen = self._alarmcode_aus_stoerspeicher(profil)
        plan = {
            o
            for o in (poll | dynamisch) - self._abgemeldet
            if not (ersetzen and self._alarmcode_ersetzt(o))
        }
        geraete = self._geraet_je_oid()
        adressen = {}
        for oid in plan:
            # An den Adressen in `ohne` melden mit Klasse nur Befund und Automatik an.
            gemeldet = set(self._dynamic_klassen.get(oid, ())) - (
                {POLL_BEFUND, POLL_FAST} if oid in ohne else set()
            )
            kandidaten = {klassen.get(oid), anmeldungen.get(oid), *gemeldet} - {None}
            klasse = min(
                kandidaten, key=lambda k: self._KLASSEN_RANG.get(k, 9), default=POLL_NORMAL
            )
            adressen[oid] = (klasse, geraete.get(oid))
        nebenher = self._nebenher_je_durchlauf(takte)
        return umfang(adressen, takte, nebenher, self.modbus_gelesen(adressen))

    def _umfang_aus(
        self, plan: frozenset[str] | set[str], klassen: dict[str, str], takte: dict[str, int]
    ) -> dict:
        """Anfragen je Durchlauf zu Plan und Klassen, je Klasse und je Gerät."""
        geraete = self._geraet_je_oid()
        adressen = {oid: (self._klasse_aus(oid, klassen), geraete.get(oid)) for oid in plan}
        nebenher = self._nebenher_je_durchlauf(takte)
        return umfang(adressen, takte, nebenher, self.modbus_gelesen(adressen))

    def _geraet_je_oid(self) -> dict[str, str]:
        """Gerät je Adresse; die Hilfsadressen des Thermostats gehören zu seinem Heizkreis."""
        geraete: dict[str, str] = {}
        for d in self.geraeteliste:
            if d.get("type") == "climate":
                for oid in self.climate_oids(d.get("prefix", "")):
                    geraete.setdefault(oid, d.get("device_id"))
            elif d.get("oid"):
                geraete.setdefault(d["oid"], d.get("device_id"))
        return geraete

    def nebenanfragen(self) -> dict[str, tuple[str, float]]:
        """Anfragen neben den Werten je Art, mit Takt; ohne Abruf vorhersagbar.

        `fetch_all` liest nach denselben Bedingungen. Offen sind die Schaltquellen außerhalb des Plans.
        """
        stand = self._schaltstand or {}
        quellen = set(stand.get("quellen") or ()) - self.abrufplan
        mit_objekten = self._objects_supported is not False
        # Textobjekte beim Start und einmal am Tag, verteilt auf die Durchläufe eines Tages.
        texte = len(self.objekt_texte) * min(1.0, self._abstand_s() / TAG_S)
        return {
            "meldungen": (JE_DURCHLAUF, int(self.meldungen_gelesen)),
            "stoerspeicher": (
                JE_DURCHLAUF,
                1 if self.stoerspeicher_vorhanden is not False else 1 / NEU_PRUEFEN_NACH,
            ),
            "objekte": (IM_TRAEGEN, len(self.time_programs) if mit_objekten else 0),
            "texte": (JE_DURCHLAUF, texte if mit_objekten else 0),
            # Ohne Meldungen fragt die Strukturprüfung `/1` selbst ab.
            "struktur": (IM_TRAEGEN, 0 if self.meldungen_gelesen else 1),
            "schaltwerte": (IM_TRAEGEN, len(quellen)),
            "systemzeit": (IM_TRAEGEN, int(self.systemzeit_vorhanden is not False)),
        }

    def _nebenher_je_durchlauf(self, takte: dict[str, int]) -> float:
        """Nebenanfragen im Mittel je Durchlauf; die des trägen Takts verteilt auf seine Länge."""
        summe = {JE_DURCHLAUF: 0.0, IM_TRAEGEN: 0.0}
        for takt, anzahl in self.nebenanfragen().values():
            summe[takt] += anzahl
        return summe[JE_DURCHLAUF] + summe[IM_TRAEGEN] / takte.get(POLL_SLOW, 1)

    def abrufklasse(self, oid: str) -> str:
        """Die schnellere Klasse aus Beschreibung und Anmeldung; ohne beide der mittlere Takt."""
        self._plan_auffrischen()
        return self._klasse_aus(oid, self.poll_class)

    def _klasse_aus(self, oid: str, beschrieben: dict[str, str]) -> str:
        """Die schnellere Klasse aus `beschrieben` und den Anmeldungen der Entitäten."""
        klassen = set(self._dynamic_klassen.get(oid, ()))
        if klasse := beschrieben.get(oid):
            klassen.add(klasse)
        return min(klassen, key=lambda k: self._KLASSEN_RANG.get(k, 9), default=POLL_NORMAL)

    def _faellig(self, tick: int | None = None) -> set:
        """OIDs, die in diesem Durchlauf an der Reihe sind.

        Nicht jeder Wert ändert sich im selben Takt: Die Kesseltemperatur
        gehört alle 30 s abgefragt, „Betriebsstunden gesamt" nicht. Jede OID
        trägt eine Poll-Klasse; langsame Klassen kommen nur jeden n-ten
        Durchlauf dran. Das senkt die Last auf der Steuerung erheblich, ohne
        dass an der Anzeige etwas fehlt – die zuletzt gelesenen Werte bleiben
        stehen.
        """
        takte = self._takte()
        tick = self._tick if tick is None else tick
        faellig = set()
        for oid in self.abrufplan:
            takt = takte.get(self.abrufklasse(oid), 1)
            # Beim ersten Durchlauf ist alles fällig, sonst stünde eine
            # langsame Entität bis zu 15 Minuten ohne Wert da.
            if tick == 0 or tick % takt == 0:
                faellig.add(oid)
        # Was beim letzten Mal nicht mehr in die Zeit passte, ist weiterhin
        # fällig – unabhängig von seiner Klasse.
        return faellig | (self._rest - self._abgemeldet)

    async def _lese_faellige(self, faellig: set, ende: float | None = None) -> tuple[set, int]:
        """Die fälligen OIDs lesen – jede einzeln, bis die Zeit aufgebraucht ist.

        Eine Menü-Ebene lässt sich mit `count`/`offset` in einer Anfrage
        lesen, und lange galt das als der schnelle Weg. Gemessen ist es der
        langsame: Ein Fenster mit zehn Positionen kostet ein Vielfaches von
        zehn Einzelabrufen über `datapoint`. Nicht die Zahl der Anfragen
        kostet, sondern das Zusammenstellen der Metadaten, die dabei
        anfallen und beim Abruf niemand braucht.

        Gelesen wird in Blöcken; jeder geht sofort in den Bestand. Bis dahin
        gilt alles Fällige als offen: Endet der Durchlauf vorzeitig oder wird er
        abgebrochen, kommt der Rest im nächsten zuerst. Zurück kommen die
        misslungenen Adressen und die Zahl der Lesungen.
        """
        # Der Rest des letzten Durchlaufs zuerst: Seine Werte sind die
        # ältesten, und ohne Vorrang käme er bei knapper Zeit nie an die Reihe.
        # Was eben nicht antwortete, wartet einmal hinten: Es hielte die übrigen sonst jedes Mal auf.
        hinten, self._ohne_antwort = self._ohne_antwort, set()
        self._erfolglos = set()
        reihenfolge = sorted(faellig, key=lambda oid: (oid in hinten, oid not in self._rest, oid))
        self._rest |= faellig - self._abgemeldet
        self._ungelesen = len(reihenfolge)
        misslungen: set[str] = set()
        anzahl = 0
        while anzahl < len(reihenfolge):
            groesse = self._blockgroesse(ende, len(reihenfolge) - anzahl, erster=not anzahl)
            if not groesse:
                _LOGGER.debug(
                    "Poll: Zeit reicht für %d von %d OIDs, %d kommen im nächsten Durchlauf zuerst",
                    anzahl,
                    len(faellig),
                    len(reihenfolge) - anzahl,
                )
                break
            block = reihenfolge[anzahl : anzahl + groesse]
            begonnen = time.monotonic()
            beginn = self.naechste_folge()
            ergebnisse = await self._block_lesen(block, ende, erster=not anzahl)
            self._sekunden_je_wert = (time.monotonic() - begonnen) / max(1, len(ergebnisse))
            misslungen |= self._gelesenes_uebernehmen(ergebnisse, beginn=beginn)
            anzahl += len(ergebnisse)
            self._ungelesen = len(reihenfolge) - anzahl
            offen = set(block) - {oid for oid, _wert in ergebnisse}
            abgelehnt = {oid for oid, wert in ergebnisse if self._abgelehnt(oid, wert)}
            self._ohne_antwort |= offen | misslungen | abgelehnt
            # Nur die ersten offenen waren unterwegs, die übrigen standen noch in der Warteschlange.
            unterwegs = [oid for oid in block if oid in offen][:POLL_CONCURRENCY]
            self._erfolglos |= misslungen | abgelehnt | set(unterwegs)
            if not anzahl:
                raise TimeoutError
            if offen:
                break
        self._poll_anfragen = anzahl
        _LOGGER.debug("Poll: %d OIDs einzeln", anzahl)
        return misslungen, anzahl

    async def _block_lesen(
        self, block: list[str], ende: float | None, erster: bool
    ) -> list[tuple[str, object]]:
        """Einen Block lesen; zurück kommen die Antworten bis `ende`, der Rest bleibt fällig."""
        frist = None
        if ende is not None:
            frist = max(ende - time.monotonic(), BLOCK_MINDESTFRIST if erster else 0)
        aufgaben = [asyncio.create_task(self._fetch_oid(oid)) for oid in block]
        try:
            fertig, offen = await asyncio.wait(aufgaben, timeout=frist)
        except asyncio.CancelledError:
            for aufgabe in aufgaben:
                aufgabe.cancel()
            raise
        for aufgabe in offen:
            aufgabe.cancel()
        # Erst wenn die Anfragen beendet sind, ist ihr Platz in der Warteschlange frei.
        await asyncio.gather(*offen, return_exceptions=True)
        return [aufgabe.result() for aufgabe in aufgaben if aufgabe in fertig]

    def _blockgroesse(self, ende: float | None, offen: int, erster: bool) -> int:
        """Wie viele Werte der nächste Block liest: höchstens so viele, wie in die Zeit passen.

        Geschätzt wird nach der zuletzt gemessenen Dauer je Wert. Der erste Block eines
        Durchlaufs liest mindestens eine Runde, sonst käme eine knappe Anlage nie voran.
        """
        groesse = min(POLL_BLOCK, offen)
        if ende is None or self._sekunden_je_wert is None:
            passend = groesse
        elif self._sekunden_je_wert <= 0:
            passend = groesse if time.monotonic() < ende else 0
        else:
            passend = int((ende - time.monotonic()) / self._sekunden_je_wert)
        if erster:
            passend = max(passend, POLL_CONCURRENCY)
        return max(0, min(groesse, passend))

    async def _startwerte_lesen(self, max_alter_min: int, bezugszeit=None) -> int:
        """Den Lesespeicher der Anlage einmal auswerten.

        Er liefert bis zu 256 zuletzt gelesene Werte in einer Anfrage, jeden
        mit Zeitstempel. Übernommen wird nur, was jünger ist als die Grenze:
        Der Speicher füllt sich nicht selbst, seine Werte können alt sein.
        """
        if max_alter_min <= 0:
            return 0
        try:
            daten, status = await self._get(f"{self.basis}/api/1.0/datapoints")
        except Exception as err:
            _LOGGER.debug("Lesespeicher nicht verfügbar: %s", err)
            return 0
        if status != 200 or not isinstance(daten, list):
            return 0

        # Ohne Uhr der Steuerung gilt die Ortszeit von Home Assistant; die Prozesszeit steht oft auf UTC.
        jetzt = bezugszeit or dt_util.now().replace(tzinfo=None)
        grenze = timedelta(minutes=max_alter_min)
        gebraucht = self.abrufplan - self.zurueckgehalten
        uebernommen = 0
        for eintrag in daten:
            if not isinstance(eintrag, dict):
                continue
            oid = eintrag.get("OID")
            if oid not in gebraucht or oid in self._letzte_werte:
                continue
            if self._ohne_speicher(oid):
                continue  # Hier kann noch der Stand von vor einem Nachtrag stehen.
            gemessen = self._zeitstempel(eintrag.get("timestamp"))
            # Ein Zeitstempel in der Zukunft ist keine Frische, sondern eine
            # Uhr, die vorgeht. Der Wert bleibt liegen.
            if gemessen is None or not timedelta(0) <= jetzt - gemessen <= grenze:
                continue
            self._letzte_werte[oid] = self._wert_oder_none(eintrag.get("value"))
            uebernommen += 1

        _LOGGER.info(
            "%s: %d von %d Werten aus dem Lesespeicher der Anlage",
            self.host,
            uebernommen,
            len(gebraucht),
        )
        return uebernommen

    async def vorabstand(self, max_alter_min: int):
        """Erster Stand aus dem Lesespeicher, noch vor dem ersten Abruf.

        Zeitprogramme und Meldungen bleiben leer – sie stehen nicht im
        Speicher und kommen mit dem ersten Durchlauf.
        """
        if max_alter_min <= 0:
            return None
        bezugszeit = await self._steuerungszeit()
        if await self._startwerte_lesen(max_alter_min, bezugszeit) == 0:
            return None
        return {
            "devices": self.geraeteliste,
            "oids": dict(self._letzte_werte),
            "objects": {},
            "status": {},
        }

    async def _steuerungszeit(self):
        """Datum und Uhrzeit der Steuerung als ein Zeitpunkt.

        Die Zeitstempel des Lesespeichers stammen aus dieser Uhr. Gegen sie
        gerechnet stimmt das Alter auch dann, wenn sie falsch gestellt ist.
        """
        # Beide aus derselben Funktion: Eine Anlage mit mehreren Heizkreisen
        # führt den Namen mehrfach, und zwei Hälften verschiedener Herkunft
        # ergäben einen zusammengesetzten Zeitpunkt.
        adressen = {}
        for teile in self._nach_praefix().values():
            paar = {
                mustername(d): d["oid"]
                for d in teile.values()
                if mustername(d) in SYSTEMZEIT_NAMEN and d.get("oid")
            }
            if len(paar) == 2:
                adressen = paar
                break
        if not adressen:
            return None
        try:
            # Frist für beide zusammen: Der Vorabstand darf die Einrichtung
            # nicht aufhalten. Läuft sie ab, gilt die Serverzeit.
            gelesen = await asyncio.wait_for(
                asyncio.gather(
                    self._fetch_oid(adressen["Datum"]),
                    self._fetch_oid(adressen["Uhrzeit"]),
                ),
                timeout=UHR_TIMEOUT,
            )
        except Exception as err:
            _LOGGER.debug("Uhr der Steuerung nicht lesbar: %s", err)
            return None

        werte = {oid: wert for oid, wert in gelesen}
        tag = self._nach_format(werte.get(adressen["Datum"]), self._DATUMSFORMATE)
        stunde = self._nach_format(werte.get(adressen["Uhrzeit"]), self._UHRZEITFORMATE)
        if tag is None or stunde is None:
            _LOGGER.debug("Uhr der Steuerung in unbekannter Schreibweise")
            return None
        return datetime.combine(tag.date(), stunde.time())

    @staticmethod
    def _nach_format(roh, formate):
        """Text in ein Datum wandeln, das erste passende Format gewinnt."""
        if not isinstance(roh, str):
            return None
        for form in formate:
            try:
                return datetime.strptime(roh.strip(), form)
            except ValueError:
                continue
        return None

    @classmethod
    def _zeitstempel(cls, roh):
        """Zeitstempel des Lesespeichers in ein Datum wandeln."""
        if not isinstance(roh, str):
            return None
        try:
            return datetime.strptime(roh.strip(), cls._ZEITSTEMPEL)
        except ValueError:
            return None

    async def fetch_all(self, budget: float | None = None):
        """Poll the currently relevant OIDs in parallel and return coordinator data.

        Gelesen wird, was im Abrufplan fällig ist. Nach `budget` Sekunden endet der Durchlauf mit dem
        Gelesenen; bräche ihn der Coordinator ab, stünde derselbe zu große Durchlauf wieder an.
        """
        if self.oids is None:
            # Fallback, falls async_init noch nicht lief (sollte nicht passieren).
            await self.async_init()

        poll_begonnen = time.monotonic()
        rest_vorher = self._rest_zaehler()
        self._ungelesen = 0
        ende = poll_begonnen + budget if budget else None
        # Der Zähler rückt zu Beginn weiter; ein abgebrochener Durchlauf stünde
        # sonst ohne Ende wieder an. Nur der erste zählt erst, wenn er fertig ist.
        tick = self._tick
        if tick:
            self._tick += 1
        try:
            mit_stoerspeicher, systemzeit = await self._vor_den_werten(tick, poll_begonnen, budget)
        except BaseException:
            # Der Zähler steht schon weiter: Ohne den Vermerk warteten die trägen Adressen eine Runde.
            self._rest |= self._faellig(tick) - self._abgemeldet
            raise
        faellig = self._faellig(tick)
        # Ein misslungener Abruf ist kein Messwert: Der zuletzt gelesene Wert
        # bleibt stehen, und die Adresse ist im nächsten Durchlauf wieder
        # fällig – unabhängig von ihrer Poll-Klasse.
        faellig = self._stumme_zurueckstellen(faellig | self._gegenproben(faellig))
        andere = False
        try:
            misslungen, anzahl = await self._lese_faellige(faellig, ende)
        except TimeoutError:
            # Ein Modul kann auch ohne jede Antwort schweigen; dann endet schon der erste Block so.
            if not (andere := await self._anderes_modul_antwortet(faellig)):
                raise
            misslungen, anzahl = set(), 0
        if anzahl and len(misslungen) == anzahl:
            andere = await self._anderes_modul_antwortet(faellig)
        self._ausfall_pruefen(misslungen, anzahl, rest_vorher, andere)
        self._stille_zaehlen()
        # Erst jetzt gebildet: Eine Störung kann während des Lesens zurückgesetzt worden sein.
        meldungen = dict(self._letzte_meldungen) if self.meldungen_gelesen else {}
        status, stoerspeicher = self.stromtarif_ueberdecken(
            meldungen, self._stoerspeicher if mit_stoerspeicher else None
        )
        # Abgemeldete Entities dürfen nicht ewig als alter Wert weiterleben.
        aktuell = self.abrufplan | self._aus_stoerspeicher
        for oid in list(self._letzte_werte):
            if oid not in aktuell and oid not in self._object_texts:
                del self._letzte_werte[oid]

        if not tick:
            self._tick = 1
        self.poll_count += 1
        self.poll_seconds += time.monotonic() - poll_begonnen
        status = self.meldungen_ergaenzen(status, stoerspeicher)
        alarmcodes = self._alarmcodes(stoerspeicher)
        werte = self._ohne_stumme({**self._letzte_werte, **self._object_texts}) | alarmcodes
        return {
            "devices": self.geraeteliste,
            "oids": self.ueberlagern(werte),
            "objects": dict(self._letzte_objekte),
            "status": status,
            "stoerspeicher": stoerspeicher,
            "systemzeit": systemzeit,
            "stumme_module": self.stumme_module,
        }

    async def _vor_den_werten(
        self, tick: int, poll_begonnen: float, budget: float | None
    ) -> tuple[bool, dict | None]:
        """Zeitprogramme, Meldungen, Störspeicher und Uhr; zurück kommt, ob es einen Störspeicher gibt."""
        # Zeitprogramme und Status ändern sich selten und kosten je eine
        # eigene Anfrage – sie laufen im langsamen Takt mit. Sie kommen vor den
        # Werten an die Reihe: Sonst bliebe bei knapper Zeit für sie nie
        # welche übrig.
        langsamer_takt = self._takte()[POLL_SLOW]
        langsam_faellig = tick == 0 or tick % langsamer_takt == 0
        # Objekte entstehen erst im Vollabzug, also nach dem ersten Durchlauf.
        # Gezählt wird jede Adresse einzeln: Ein gelesenes Zeitprogramm sagt
        # nichts über einen Textwert, der erst später dazukommt.
        # Ohne den Endpunkt gibt es nichts zu lesen; sonst wäre jeder Durchlauf ein träger.
        if self._objects_supported is not False and any(
            d["oid"] not in self._objekte_versucht for d in self.time_programs + self.objekt_texte
        ):
            langsam_faellig = True
        await self._programme_nachholen(letzter_versuch=langsam_faellig)
        if langsam_faellig or self._objekte_offen:
            # Höchstens die Hälfte des Zeitfensters; der Rest gehört den Werten.
            objekt_ende = poll_begonnen + budget * OBJEKTE_ANTEIL if budget else None
            self._letzte_objekte = await self._fetch_time_programs(objekt_ende)
        status, antwort = await self._meldungen_lesen()
        if langsam_faellig:
            await self._struktur_pruefen(antwort)
            await self._schaltwerte_pruefen()
        mit_stoerspeicher = await self._fetch_stoerspeicher(status) is not None
        systemzeit = await self._systemzeit_lesen() if langsam_faellig else self._systemzeit
        return mit_stoerspeicher, systemzeit

    def _rest_zaehler(self) -> tuple[int, int]:
        """Alle REST-Anfragen und die davon ohne brauchbare Antwort."""
        return self.request_count, self.request_errors + sum(self.fehlantworten.values())

    async def _anderes_modul_antwortet(self, gefragt: set[str]) -> bool:
        """Gegenprobe, wenn jede Lesung scheiterte: eine Adresse eines Moduls, das nicht an der Reihe war.

        Antwortet es, schweigen nur die gefragten Module. Gewählt wird, wer zuletzt geantwortet hat.
        """
        wege = {self._weg(oid) for oid in gefragt}
        adressen = [
            oid
            for oid in self.abrufplan
            if self._letzte_werte.get(oid) is not None
            and (weg := self._weg(oid)) not in wege
            and not self._stille.offen(weg)
        ]
        if not adressen:
            return False
        # Eine Adresse über HTTP zuerst: Sie belegt auch, dass die Steuerung selbst antwortet.
        oid = min(adressen, key=lambda o: (self._weg(o)[1], o))
        beginn = self.naechste_folge()
        ergebnisse = await self._block_lesen(
            [oid], time.monotonic() + BLOCK_MINDESTFRIST, erster=False
        )
        misslungen = self._gelesenes_uebernehmen(ergebnisse, beginn=beginn)
        return any(not self._abgelehnt(o, wert) for o, wert in ergebnisse) and not misslungen

    def _rest_ausfall_pruefen(self, vorher: tuple[int, int]) -> None:
        """Ohne eine einzige REST-Antwort ist der Durchlauf gescheitert, auch wenn Modbus Werte liefert.

        Meldungen, Störspeicher und Werte ohne Register stünden sonst unbemerkt still.
        """
        anfragen, fehler = (n - v for n, v in zip(self._rest_zaehler(), vorher, strict=True))
        # Ein Einlesen dazwischen setzt die Zähler zurück; dann sagt die Differenz nichts.
        if anfragen > 0 and fehler >= anfragen:
            raise mit_text(CannotConnect, "werte_nicht_lesbar", anlage=self.host)

    def _ausfall_pruefen(
        self,
        misslungen: set[str],
        gelesen: int,
        rest_vorher: tuple[int, int],
        andere: bool,
    ) -> None:
        """Scheitert jede Lesung, ist der Durchlauf gescheitert; ein Teilausfall meldet sich einmal.

        Den Totalausfall behandelt der Coordinator: Abstand, Reparatureintrag, Verfügbarkeit.
        `andere` sagt, ob die Gegenprobe an einem nicht gefragten Modul gelang.
        """
        if gelesen and len(misslungen) == gelesen and not andere:
            raise self._letzter_lesefehler or mit_text(
                CannotConnect, "werte_nicht_lesbar", anlage=self.host
            )
        self._rest_ausfall_pruefen(rest_vorher)
        if not misslungen:
            self._teilausfall_gemeldet = False
            return
        melden = _LOGGER.debug if self._teilausfall_gemeldet else _LOGGER.warning
        self._teilausfall_gemeldet = True
        melden(
            "%s: %d von %d Werten nicht lesbar, zuletzt: %s",
            self.host,
            len(misslungen),
            gelesen,
            self._letzter_lesefehler,
        )

    def geraet_oids(self, device_id: str) -> list[str]:
        """Die zyklisch abgefragten Adressen eines Anlagenteils, für „Werte jetzt abfragen“.

        Nur diese, nicht jeden Datenpunkt: Ein Kessel führt mehrere hundert.
        """
        aktiv = self.abrufplan
        return [
            d["oid"]
            for d in self.geraeteliste
            if d.get("device_id") == device_id and d.get("oid") in aktiv
        ]
