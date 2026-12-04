"""Adaptive Heizkurve zur Laufzeit: Thermostate lesen, Regel rechnen, Vorgabe als unterste Stufe.

Mixin der `Laufzeit`. Die Rechnung steht in `heizkurve.py`; hier entsteht aus der Verschiebung
eine Vorgabe `3/4` + `2/10`, die am nächsten Schaltpunkt des Zeitprogramms endet.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import eingaben, heizkurve, regel, zeitprogramm

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

# So lange hält eine Vorgabe höchstens, wie die Klima-Entität; erneuert wird kurz vor Ablauf.
DAUER_MAX = 180
ERNEUERN_REST = timedelta(minutes=10)
# Bis zum Schaltpunkt kürzer als das: keine neue Vorgabe, die Steuerung wechselt gleich selbst.
DAUER_MIN = 15
# So weit darf `1/1` vom Programm-Soll abweichen, bevor die Heizkurve auf den nächsten Abruf wartet.
RAUMSOLL_ABWEICHUNG = 0.3
RAUMFUEHLER = "/0/1/0"
KOMPENSATION = "/3/7/0"
FENSTERKLASSEN = frozenset({"window", "door", "opening"})
# Welcher andere Eingriff die Heizkurve ersetzt, für die Begründung.
_ANDERE = {
    regel.Zustand.SONNENTAG: "Sonnentag geht vor",
    regel.Zustand.NUR_WW: "Nur Warmwasser geht vor",
    regel.Zustand.HEIZPAUSE: "Heizpause geht vor",
    regel.Zustand.ABWESEND: "Abwesend geht vor",
    regel.Zustand.SICHERHEIT: "Sicherheit geht vor",
    regel.Zustand.KEINE_DATEN: "Raumwerte fehlen",
}
_WARTEN = {
    regel.Zustand.PAUSIERT: "Automatik pausiert",
    regel.Zustand.FENSTER: "Fenster offen",
    regel.Zustand.KEINE_DATEN: "Daten fehlen",
}
# Diese Aktionen ersetzen oder beenden eine laufende Vorgabe schon selbst.
_ERSETZT_VORGABE = frozenset({"absenken", "pause", "kurve", "absenkung_ende"})


def kurve_konfig(konfig: dict[str, Any]) -> dict[str, Any]:
    """Die Einstellungen der Heizkurve; ohne Eintrag aus."""
    roh = konfig.get("heizkurve")
    return roh if isinstance(roh, dict) else {}


def kurve_an(konfig: dict[str, Any]) -> bool:
    """Ob die Option an ist und Räume hat."""
    k = kurve_konfig(konfig)
    return bool(k.get("aktiv")) and bool(k.get("raeume"))


def _bereich(hass: HomeAssistant, kennung: str) -> str | None:
    """Bereich der Entität, sonst der ihres Geräts."""
    eintrag = er.async_get(hass).async_get(kennung)
    if eintrag is None or eintrag.area_id:
        return eintrag.area_id if eintrag else None
    geraet = dr.async_get(hass).async_get(eintrag.device_id) if eintrag.device_id else None
    return geraet.area_id if geraet else None


def _probe(zustand: Any, jetzt: datetime, fenster: bool, fremd: bool) -> heizkurve.Probe:
    """Ein Thermostat als Probe; ohne Prozentwert zählt `hvac_action` als 0 oder 100 %."""
    if zustand is None:
        return heizkurve.Probe(None, None, None, gueltig=False)
    a = zustand.attributes
    erneuert = getattr(zustand, "last_reported", None) or zustand.last_updated
    frisch = jetzt - erneuert <= heizkurve.VERALTET
    gueltig = frisch and zustand.state not in (*eingaben.NICHT_ERREICHBAR, "off")
    anforderung = eingaben.zahl(a.get("heating_power"))
    if anforderung is None and a.get("hvac_action") is not None:
        anforderung = 100.0 if a.get("hvac_action") == "heating" else 0.0
    return heizkurve.Probe(
        eingaben.zahl(a.get("current_temperature")),
        eingaben.zahl(a.get("temperature")),
        anforderung,
        gueltig=gueltig,
        fenster=fenster,
        fremdwaerme=fremd,
    )


class KurveMixin:
    """Adaptive Heizkurve als Teil der Laufzeit eines Heizkreises."""

    hass: HomeAssistant
    konfig: dict[str, Any]
    gedaechtnis: regel.Gedaechtnis
    coordinator: Any
    prefix: str
    steller: Any
    _fremdwaerme_im_raum: Callable[[], list[str]]
    vorrang_liefert: Callable[[], list[str]]

    def _kurve_laden(self, z: dict[str, Any]) -> None:
        self.kurve = heizkurve.stand_aus_dict(z.get("heizkurve"))
        self.kurve_spuren = heizkurve.Spuren()
        self.kurve_ergebnis: heizkurve.Ergebnis | None = None
        self.kurve_wartet: str | None = None

    def kurve_als_dict(self) -> dict[str, Any]:
        return heizkurve.stand_als_dict(self.kurve)

    # --- Eingänge ----------------------------------------------------------
    def _kurve_fenster(self, kennung: str, gemeinsam: bool) -> bool:
        """Fensterkontakt am Gerät des Thermostats; ohne eigenen gilt die gemeinsame Fensterliste."""
        register = er.async_get(self.hass)
        eintrag = register.async_get(kennung)
        eigene = []
        if eintrag is not None and eintrag.device_id:
            for e in er.async_entries_for_device(register, eintrag.device_id):
                klasse = e.device_class or e.original_device_class
                if e.domain == "binary_sensor" and klasse in FENSTERKLASSEN:
                    eigene.append(e.entity_id)
        if not eigene:
            return gemeinsam
        return any((z := self.hass.states.get(e)) is not None and z.state == "on" for e in eigene)

    def _kurve_fremdwaerme(self, raeume: list[str]) -> set[str]:
        """Räume im Bereich eines liefernden Ofens; ein Ofen ohne Bereich gilt für alle Räume."""
        oefen = set(self._fremdwaerme_im_raum()) & set(self.vorrang_liefert())
        bereiche = {_bereich(self.hass, ofen) for ofen in oefen}
        if None in bereiche:
            return set(raeume)
        return {raum for raum in raeume if bereiche and _bereich(self.hass, raum) in bereiche}

    def _kurve_proben(self, jetzt: datetime) -> dict[str, heizkurve.Probe]:
        gemeinsam = any(
            (z := self.hass.states.get(e)) is not None and z.state == "on"
            for e in self.konfig.get("fenster") or ()
        )
        raeume = list(kurve_konfig(self.konfig).get("raeume") or ())
        fremd = self._kurve_fremdwaerme(raeume)
        return {
            kennung: _probe(
                self.hass.states.get(kennung),
                jetzt,
                self._kurve_fenster(kennung, gemeinsam),
                kennung in fremd,
            )
            for kennung in raeume
        }

    def _kurve_namen(self) -> dict[str, str]:
        namen = {}
        for kennung in kurve_konfig(self.konfig).get("raeume") or ():
            zustand = self.hass.states.get(kennung)
            namen[kennung] = (
                str(zustand.attributes.get("friendly_name") or kennung) if zustand else kennung
            )
        return namen

    def kurve_schreibt(self, jetzt: datetime) -> bool:
        """Ob die Heizkurve jetzt schreiben darf: Modus „Schalten“ und die sieben Tage vorbei."""
        ab = heizkurve.schreibt_ab(self._kurve_seit())
        schalten = self.konfig.get("modus") == "schalten" and not self.beobachten
        return schalten and ab is not None and jetzt >= ab

    def _kurve_seit(self) -> datetime | None:
        seit = kurve_konfig(self.konfig).get("seit")
        try:
            zeit = datetime.fromisoformat(seit) if isinstance(seit, str) else None
        except ValueError:
            return None
        return zeit if zeit is not None and zeit.tzinfo is not None else None

    def _raumeinfluss(self) -> bool:
        """Ob die Steuerung den Kreis selbst nach einem Raumfühler führt (`3/7` > 0 oder unlesbar)."""
        if self._wert(RAUMFUEHLER) is None:
            return False
        kompensation = self._wert(KOMPENSATION)
        return kompensation is None or kompensation > 0

    def _kurve_wartet(self, lage: regel.Lage, bloecke: Any) -> str | None:
        """Warum die Heizkurve jetzt keinen Schritt macht; ihre Verschiebung bleibt."""
        gruende = (
            (self._raumeinfluss(), "Raumeinfluss der Steuerung aktiv"),
            (lage.betriebswahl not in regel.PROGRAMMWAHL, "Kein Zeitprogramm gewählt"),
            (lage.betriebsart == regel.ABSENKBETRIEB, "Absenkbetrieb"),
            (bloecke is None, "Zeitprogramm nicht gelesen"),
            (lage.vl_soll is not None and lage.vl_soll <= 0, "Heizkreis an der Steuerung aus"),
            (not lage.absenkung_moeglich, "Vorgabe an der Steuerung nicht möglich"),
        )
        return next((text for trifft, text in gruende if trifft), None)

    def _kurve_anders(self, entscheidung: regel.Entscheidung, lage: regel.Lage) -> str | None:
        """Ein anderer Eingriff ersetzt die Heizkurve; danach beginnt sie bei null."""
        g = entscheidung.gedaechtnis
        eigene_aktionen = all(a.art == "kurve" for a in entscheidung.aktionen)
        # Auch ohne Aktion: Sonst beendete der nächste Takt der Sicherheit die neue Vorgabe wieder.
        if entscheidung.zustand == regel.Zustand.SICHERHEIT:
            return _ANDERE[regel.Zustand.SICHERHEIT]
        if entscheidung.aktionen and not eigene_aktionen:
            return _ANDERE.get(entscheidung.zustand, "Anderer Eingriff geht vor")
        if g.saison == regel.NUR_WW:
            return _ANDERE[regel.Zustand.NUR_WW]
        if g.absenkung_art not in (None, regel.KURVE) and regel.absenkung_laeuft(g, lage.jetzt):
            return _ANDERE.get(
                regel.ZUSTAND_JE_ART.get(g.absenkung_art), "Anderer Eingriff geht vor"
            )
        if regel.nur_ww_in_reichweite(lage, g, self.werte):
            return "Nur Warmwasser in Reichweite"
        return None

    def _kurve_umfeld(
        self, entscheidung: regel.Entscheidung, lage: regel.Lage, bloecke: Any
    ) -> heizkurve.Umfeld:
        k = kurve_konfig(self.konfig)
        jetzt = lage.jetzt
        warten = _WARTEN.get(entscheidung.zustand) or self._kurve_wartet(lage, bloecke)
        return heizkurve.Umfeld(
            jetzt=jetzt,
            grenze_k=heizkurve.spielraum(
                len(k.get("raeume") or ()), bool(k.get("alle")), self.kurve.erstes_schreiben, jetzt
            ),
            at_gedaempft=lage.at_gedaempft,
            warten=warten,
            zuruecksetzen=self._kurve_anders(entscheidung, lage),
            raum_fehlt=timedelta(minutes=self.werte.raum_fehlt_min),
            schreibt=self.kurve_schreibt(jetzt),
            namen=self._kurve_namen(),
        )

    # --- Ablauf ------------------------------------------------------------
    def _kurve_rechnen(
        self, entscheidung: regel.Entscheidung, lage: regel.Lage
    ) -> regel.Entscheidung:
        """Die Heizkurve rechnen und, wenn sie schreibt, ihre Vorgabe in die Entscheidung legen."""
        eigen = self.gedaechtnis.absenkung_art == regel.KURVE
        if not kurve_an(self.konfig):
            # Ausgeschaltet beginnt sie beim nächsten Einschalten neu; die Kennzahlen bleiben.
            self.kurve, self.kurve_ergebnis = heizkurve.Stand(tage=self.kurve.tage), None
            self._kurve_abmelden()
            if eigen and regel.absenkung_laeuft(self.gedaechtnis, lage.jetzt):
                return self._kurve_ende(
                    entscheidung, "Adaptive Heizkurve ausgeschaltet – Vorgabe beendet."
                )
            return entscheidung
        self._kurve_erstes_merken()
        bloecke = self._zeitprogramm(lage.betriebswahl)
        umfeld = self._kurve_umfeld(entscheidung, lage, bloecke)
        ergebnis = heizkurve.takt(
            self.kurve, self.kurve_spuren, self._kurve_proben(lage.jetzt), umfeld
        )
        self.kurve, self.kurve_spuren, self.kurve_ergebnis = (
            ergebnis.stand,
            ergebnis.spuren,
            ergebnis,
        )
        self._kurve_poll()
        laeuft = eigen and regel.absenkung_laeuft(self.gedaechtnis, lage.jetzt)
        if entscheidung.aktionen:
            return entscheidung
        if laeuft and self._kurve_auf_null(entscheidung, lage, umfeld, ergebnis):
            return self._kurve_ende(entscheidung, ergebnis.begruendung)
        if umfeld.zuruecksetzen is not None:
            return entscheidung
        if not umfeld.schreibt:
            self._kurve_haette(lage, ergebnis)
            return entscheidung
        if umfeld.warten is not None:
            # Wartet sie mit Verschiebung, beginnt sie nichts; die laufende Vorgabe läuft aus.
            return (
                replace(entscheidung, zustand=regel.Zustand.HEIZKURVE) if laeuft else entscheidung
            )
        return self._kurve_vorgabe(entscheidung, lage, bloecke, ergebnis)

    def _kurve_auf_null(
        self,
        entscheidung: regel.Entscheidung,
        lage: regel.Lage,
        umfeld: heizkurve.Umfeld,
        ergebnis: heizkurve.Ergebnis,
    ) -> bool:
        """Ob die laufende Vorgabe jetzt endet: Die Kurve steht wartend auf null oder weicht."""
        if entscheidung.zustand in _WARTEN or not lage.absenkung_moeglich:
            return False
        warten_auf_null = umfeld.warten is not None and ergebnis.verschiebung >= 0
        return umfeld.zuruecksetzen is not None or warten_auf_null

    def _kurve_erstes_merken(self) -> None:
        """Die erste angenommene Vorgabe beginnt die Woche mit kleinem Spielraum."""
        g = self.gedaechtnis
        if self.kurve.erstes_schreiben is None and g.absenkung_art == regel.KURVE:
            self.kurve = replace(self.kurve, erstes_schreiben=g.absenkung_von)

    def _kurve_poll(self) -> None:
        """`3/7` zählt nur mit eigenem Raumfühler; dann wird er mitgelesen."""
        if self._wert(RAUMFUEHLER) is not None and not getattr(self, "_kompensation_an", False):
            self.coordinator.client.register_poll_oid(f"{self.prefix}{KOMPENSATION}")
            self._kompensation_an = True

    def _kurve_abmelden(self) -> None:
        if getattr(self, "_kompensation_an", False):
            self.coordinator.client.unregister_poll_oid(f"{self.prefix}{KOMPENSATION}")
            self._kompensation_an = False

    def _kurve_haette(self, lage: regel.Lage, ergebnis: heizkurve.Ergebnis) -> None:
        """Ohne Schreiben: jeder Schritt steht als „hätte“ im Protokoll."""
        if ergebnis.schritt is None or (bezug := regel.soll_bezug(lage, self.gedaechtnis)) is None:
            return
        soll = round(bezug + heizkurve.wirksam(ergebnis.verschiebung, bezug, lage.at_steuerung), 1)
        aktion = regel.Aktion("kurve", soll=soll, minuten=DAUER_MAX)
        paare = self.steller.schreibvorgaenge(aktion) if ergebnis.verschiebung < 0 else []
        self.steller.vermerken(lage.jetzt, "haette", ergebnis.begruendung, paare, (aktion,))

    def _kurve_ende(self, entscheidung: regel.Entscheidung, text: str) -> regel.Entscheidung:
        """Die laufende Vorgabe beenden; Aktionen eines anderen Eingriffs im selben Takt bleiben."""
        if any(a.art in _ERSETZT_VORGABE for a in entscheidung.aktionen):
            return entscheidung
        neu = regel.ohne_absenkung(entscheidung.gedaechtnis)
        aktion = regel.Aktion("absenkung_ende")
        if entscheidung.aktionen:
            return replace(entscheidung, aktionen=(aktion, *entscheidung.aktionen), gedaechtnis=neu)
        return regel.Entscheidung(regel.Zustand.PROGRAMM, (aktion,), text, neu)

    def _kurve_vorgabe(
        self,
        entscheidung: regel.Entscheidung,
        lage: regel.Lage,
        bloecke: Any,
        ergebnis: heizkurve.Ergebnis,
    ) -> regel.Entscheidung:
        """Verschiebung in eine Vorgabe bis höchstens zum nächsten Schaltpunkt übersetzen."""
        g, jetzt = entscheidung.gedaechtnis, lage.jetzt
        laeuft = g.absenkung_art == regel.KURVE and regel.absenkung_laeuft(g, jetzt)
        bezug = self._kurve_bezug(bloecke, jetzt)
        # Zeigt die Steuerung noch einen anderen Raumsoll, hat sie den Schaltpunkt noch nicht gemeldet.
        gemeldet = lage.soll if not laeuft else None
        if (
            bezug is not None
            and gemeldet is not None
            and abs(gemeldet - bezug) > RAUMSOLL_ABWEICHUNG
        ):
            return entscheidung
        ziel = (
            0.0
            if bezug is None
            else heizkurve.wirksam(ergebnis.verschiebung, bezug, lage.at_steuerung)
        )
        if ziel >= 0 or bezug is None:
            if laeuft:
                return self._kurve_ende(entscheidung, ergebnis.begruendung)
            return entscheidung
        soll = round(bezug + ziel, 1)
        wechsel = zeitprogramm.naechster_wechsel(bloecke, jetzt)
        bis_wechsel = DAUER_MAX if wechsel is None else int((wechsel - jetzt).total_seconds() // 60)
        minuten = min(DAUER_MAX, bis_wechsel)
        gleich = laeuft and g.absenkung_soll is not None and abs(g.absenkung_soll - soll) < 0.05
        knapp = not laeuft or regel.dauer(jetzt, g.absenkung_bis) < ERNEUERN_REST
        if (gleich and not knapp) or minuten < DAUER_MIN:
            zustand = regel.Zustand.HEIZKURVE if laeuft else entscheidung.zustand
            return replace(entscheidung, zustand=zustand, begruendung=ergebnis.begruendung)
        neu = replace(
            g if laeuft else regel.ohne_absenkung(g),
            absenkung_art=regel.KURVE,
            absenkung_von=g.absenkung_von if laeuft else jetzt,
            absenkung_bis=regel.nach_minuten(jetzt, minuten),
            absenkung_basis=bezug,
            absenkung_soll=soll,
        )
        aktion = regel.Aktion("kurve", soll=soll, minuten=minuten, erneuern=gleich)
        bis = regel.nach_minuten(jetzt, minuten).strftime("%H:%M")
        wert = f"{soll:.1f}".replace(".", ",")
        text = f"Heizkurve {heizkurve.kelvin(ziel)} – {wert}\u202f°C bis {bis}."
        if ergebnis.schritt:
            text = ergebnis.begruendung
        return regel.Entscheidung(regel.Zustand.HEIZKURVE, (aktion,), text, neu)

    def _kurve_bezug(self, bloecke: Any, jetzt: datetime) -> float | None:
        """Der Programm-Soll zur Zeit samt Behaglichkeit, wie ihn `1/1` ohne Vorgabe zeigt."""
        programm = zeitprogramm.soll_um(bloecke, jetzt)
        return None if programm is None else round(programm + self._behaglichkeit(), 1)

    def kurve_anzeige(self) -> dict[str, Any]:
        """Was Panel und Diagnose über die Heizkurve zeigen."""
        k = kurve_konfig(self.konfig)
        e = self.kurve_ergebnis
        jetzt = dt_util.now()
        seit = self._kurve_seit()
        ab = heizkurve.schreibt_ab(seit)
        namen = self._kurve_namen()
        return {
            "aktiv": bool(k.get("aktiv")),
            "raeume": list(k.get("raeume") or ()),
            "alle": bool(k.get("alle")),
            "seit": seit.isoformat() if seit else None,
            "schreibt_ab": ab.isoformat() if ab else None,
            "schreibt": self.kurve_schreibt(jetzt),
            "verschiebung": self.kurve.verschiebung,
            "grenze_k": heizkurve.spielraum(
                len(k.get("raeume") or ()), bool(k.get("alle")), self.kurve.erstes_schreiben, jetzt
            ),
            "boden": self.kurve.boden,
            "gesperrt": self.kurve.gesperrt_tag == jetzt.date().isoformat(),
            "begruendung": e.begruendung if e else None,
            "fuehrend": namen.get(e.fuehrend, e.fuehrend) if e and e.fuehrend else None,
            "fuehrend_anteil": round(e.fuehrend_anteil)
            if e and e.fuehrend_anteil is not None
            else None,
            "hinweise": [
                {"art": art, "raum": namen.get(kennung, kennung) if kennung else None}
                for art, kennung in (e.hinweise if e else ())
            ],
            "tage": list(self.kurve.tage[-14:]),
            "raumfuehler": self._wert(RAUMFUEHLER) is not None,
        }
