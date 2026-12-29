"""Was der Reiter je Tag zeigt: Sonnenbogen, Stundenraster, Vorschau der Entscheidung.

Liest nur aus der Laufzeit und rechnet die Vorschau mit derselben Regel wie
der Betrieb; geschrieben wird hier nichts.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta
import math
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from . import dynamik, eingaben, hausmodell, regel, stundenmodus
from .steller import nur_ww_wert

if TYPE_CHECKING:
    from .laufzeit import Laufzeit

VORSCHAU_TAGE = 2
TITEL = {0: "Heute", 1: "Morgen", 2: "Übermorgen"}


def stunde_als_zahl(zeit: datetime | None, tag: date) -> float | None:
    """Uhrzeit als Kommazahl am Tag `tag`; davor 0, danach 24."""
    if zeit is None:
        return None
    lokal = dt_util.as_local(zeit)
    if lokal.date() != tag:
        return 24.0 if lokal.date() > tag else 0.0
    return lokal.hour + lokal.minute / 60


def sonnenanteil(stunde: int, auf: float, unter: float, wolken: float | None) -> float:
    """Relative Einstrahlung einer Stunde; ohne Bewölkungswert gilt halb bewölkt."""
    if not auf < stunde < unter:
        return 0.0
    bogen = math.sin(math.pi * (stunde - auf) / (unter - auf))
    anteil = 1 - (50.0 if wolken is None else float(wolken)) / 100
    return round(max(0.0, bogen * anteil), 3)


def sonne(laufzeit: Laufzeit, tag: date) -> list[float]:
    """Relative Einstrahlung je Stunde: Tagbogen mal (1 − Bewölkung)."""
    aufgang, untergang = laufzeit.sonne(tag)
    prognose = laufzeit.stundenprognose(tag)
    if not aufgang or not untergang or not prognose:
        return []
    auf = aufgang.hour + aufgang.minute / 60
    unter = untergang.hour + untergang.minute / 60
    return [
        sonnenanteil(stunde, auf, unter, (prognose.get(stunde) or {}).get("wolken"))
        for stunde in range(25)
    ]


def tageslicht(laufzeit: Laufzeit, tag: date) -> dict[str, float | None]:
    """Auf- und Untergang als Stundenzahl; das Raster zeigt danach Tag oder Nacht."""
    aufgang, untergang = laufzeit.sonne(tag)
    return {"aufgang": stunde_als_zahl(aufgang, tag), "untergang": stunde_als_zahl(untergang, tag)}


def aktion(g: regel.Gedaechtnis, stunde: int, tag: date) -> str:
    """Was das Gedächtnis für eine Stunde vorsieht: nur_ww, heizpause, absenkung oder programm."""
    if g.saison == regel.NUR_WW:
        return "nur_ww"
    # Die Heizkurve verschiebt das Programm nur; im Stundenraster bleibt es Programm.
    if g.absenkung_art == regel.KURVE:
        return "programm"
    von = stunde_als_zahl(g.absenkung_von, tag)
    bis = stunde_als_zahl(g.absenkung_ziel or g.absenkung_bis, tag)
    if von is not None and bis is not None and von <= stunde < bis:
        return "heizpause" if g.absenkung_art == regel.PAUSE else "absenkung"
    return "programm"


def stunden(laufzeit: Laufzeit, tag: date, g: regel.Gedaechtnis) -> list[dict[str, Any]]:
    """24 Stunden mit Prognose, Messwerten und dem, was die Automatik tut."""
    prognose = laufzeit.stundenprognose(tag)
    gemessen = laufzeit.verlauf["stunden"] if laufzeit.verlauf["datum"] == tag.isoformat() else {}
    jetzt = dt_util.now()
    vorbei = jetzt.hour if tag == jetzt.date() else (24 if tag < jetzt.date() else 0)
    leer = {"roh": None, "korrigiert": None, "wolken": None}
    vermerke = {
        int(s): w["aktion"] for s, w in gemessen.items() if isinstance(w, dict) and w.get("aktion")
    }
    ergaenzt = stundenmodus.ergaenzen(
        vermerke,
        laufzeit.steller.stand.protokoll,
        tag,
        vorbei,
        nur_ww_wert(laufzeit.steller.angeboten),
        dt_util.DEFAULT_TIME_ZONE,
    )
    return [
        {
            "stunde": stunde,
            **(prognose.get(stunde) or leer),
            "at": (gemessen.get(str(stunde)) or {}).get("at"),
            "raum": (gemessen.get(str(stunde)) or {}).get("raum"),
            "gedaempft": (gemessen.get(str(stunde)) or {}).get("gedaempft"),
            "vorrang": bool((gemessen.get(str(stunde)) or {}).get("vorrang")),
            # Vergangene Stunden zeigen, was galt; Lücken erben den vorigen Modus.
            "aktion": (gemessen.get(str(stunde)) or {}).get("aktion")
            or ergaenzt.get(stunde)
            or aktion(g, stunde, tag),
        }
        for stunde in range(24)
    ]


def vorhersage_kurve(laufzeit: Laufzeit, tag: date) -> list[list[float]]:
    """Die Raumkurve der letzten Vorhersage als [Stunde, Wert]; Punkte nach Mitternacht entfallen."""
    v = laufzeit.vorhersage_zuletzt
    if v is None:
        return []
    punkte = [(dt_util.parse_datetime(zeit), wert) for zeit, wert in v.kurve]
    return [
        [stunde_als_zahl(zeit, tag), wert]
        for zeit, wert in punkte
        if zeit is not None and dt_util.as_local(zeit).date() == tag
    ]


def _gerundet(wert: float | None, stellen: int) -> float | None:
    return None if wert is None else round(wert, stellen)


def hausmodell_stand(laufzeit: Laufzeit) -> dict[str, Any]:
    """Das Hausmodell für die Kachel „Haus“: lernt noch, beobachtet oder aktiv."""
    modell = laufzeit.hausmodell
    if modell is None:
        return {"status": "lernt", "grund": laufzeit.lern_grund}
    return {
        "auskuehlzeit_h": round(modell.auskuehlzeit_h, 0),
        "sonne_k_h": round(modell.sonne_k_h, 2),
        "heizwirkung": round(modell.heizwirkung, 2),
        "fehler": _gerundet(hausmodell.mittlerer_fehler(modell), 2),
        "fehler_bleibt": _gerundet(hausmodell.mittlerer_fehler_bleibt(modell), 2),
        "vergleiche": len(modell.fehler),
        "tage": modell.tage,
        "status": "aktiv" if laufzeit.modell_steuert() else "beobachtet",
    }


def _band(g: regel.Gedaechtnis, tag: date) -> dict[str, float | None]:
    return {
        "absenkung_von": stunde_als_zahl(g.absenkung_von, tag),
        "absenkung_bis": stunde_als_zahl(g.absenkung_bis, tag),
        "absenkung_ziel": stunde_als_zahl(g.absenkung_ziel, tag),
    }


def heute(laufzeit: Laufzeit, jetzt: datetime) -> dict[str, Any]:
    """Der laufende Tag mit Messwerten und dem tatsächlichen Gedächtnis."""
    werte, tag, g = laufzeit.werte, jetzt.date(), laufzeit.gedaechtnis
    beginn = dynamik.fruehester_beginn(werte, jetzt, laufzeit.sonne(tag)[0])
    return {
        "sonne": sonne(laufzeit, tag),
        **tageslicht(laufzeit, tag),
        **_band(g, tag),
        "beginn": stunde_als_zahl(beginn, tag),
        "jetzt": jetzt.hour + jetzt.minute / 60,
        "stunden": stunden(laufzeit, tag, g),
        "vorhersage": vorhersage_kurve(laufzeit, tag),
    }


def _pv_sensor(laufzeit: Laufzeit, abstand: int) -> str | None:
    # Forecast.Solar und Solcast benennen die Folgetage nach demselben Muster.
    heute_sensor = laufzeit.konfig.get("pv")
    if not heute_sensor or "today" not in heute_sensor:
        return heute_sensor if abstand == 0 else None
    namen = {0: "today", 1: "tomorrow", 2: "day_3"}
    kennung = heute_sensor.replace("today", namen.get(abstand, ""))
    return kennung if laufzeit.hass.states.get(kennung) is not None else None


def _stundenwerte(laufzeit: Laufzeit, tag: date) -> list[tuple[datetime, float | None]]:
    """Die angepasste Prognose eines Tages und des Morgens danach."""
    return [
        (dt_util.start_of_local_day(t).replace(hour=stunde), werte["korrigiert"])
        for t in (tag, tag + timedelta(days=1))
        for stunde, werte in laufzeit.stundenprognose(t).items()
    ]


def vorschau(laufzeit: Laufzeit, jetzt: datetime) -> list[dict[str, Any]]:
    """Morgen und übermorgen: was die Regel voraussichtlich entscheidet, Raum am Sollwert."""
    werte, g = laufzeit.werte, laufzeit.gedaechtnis
    soll, _ = regel.raeume_zum_ziel(laufzeit.lage, g)
    wahl = laufzeit.lage.betriebswahl if laufzeit.lage else None
    tage = []
    for abstand in range(1, VORSCHAU_TAGE + 1):
        tag = jetzt.date() + timedelta(days=abstand)
        quote = laufzeit.sonnenquote(tag, _pv_sensor(laufzeit, abstand))
        # Für einen kommenden Tag steht die gedämpfte AT noch nicht fest; das Mittel aus
        # Vortag und Tag laut angepasster Prognose kommt ihr am nächsten.
        mittel = [
            m
            for m in (laufzeit.tagesmittel(tag - timedelta(days=1)), laufzeit.tagesmittel(tag))
            if m is not None
        ]
        aufgang = laufzeit.sonne(tag)[0]
        mitternacht = dt_util.start_of_local_day(tag)
        beginn = dynamik.fruehester_beginn(werte, mitternacht, aufgang)
        ab = beginn or mitternacht.replace(hour=9)
        # Läuft „Nur Warmwasser“, endet es an einem kalten Tag wie im Betrieb.
        kalt = laufzeit.tagesmittel(tag) if g.saison == regel.NUR_WW else None
        lage = regel.Lage(
            jetzt=ab,
            at=kalt,
            at_vor_einer_stunde=kalt,
            minimum_bis_morgen=eingaben.minimum_bis_morgen(_stundenwerte(laufzeit, tag), ab),
            sonnenaufgang=aufgang,
            fruehester_beginn=beginn,
            at_gedaempft=sum(mittel) / len(mittel) if mittel else None,
            raeume=() if soll is None else ((soll, None),),
            soll=soll,
            sonnenquote=quote,
            mittel_heute=laufzeit.tagesmittel(tag),
            mittel_morgen=laufzeit.tagesmittel(tag + timedelta(days=1)),
            sonnenuntergang=laufzeit.sonne(tag)[1],
            betriebswahl=6 if g.saison == regel.NUR_WW else 1,
            grenze_steuerung=laufzeit.lage.grenze_steuerung if laufzeit.lage else None,
            # Mit freigegebenem Modell beginnt die bisherige Regel keine Heizpause und keinen Sonnentag.
            modell_freigegeben=laufzeit.modell_steuert(),
            sonne_gelernt=laufzeit.sonne_gelernt(),
        )
        ausgang = regel.Gedaechtnis(saison=g.saison, saison_soll=g.saison_soll)
        if soll is None and wahl is not None and wahl not in regel.PROGRAMMWAHL:
            # Von Hand ohne Heizen: Es fehlt kein Fühler, die Automatik greift nur nicht ein.
            aus = replace(lage, betriebswahl=wahl, at=laufzeit.tagesmittel(tag))
            entscheidung = regel.ohne_eingriff(aus, ausgang)
        else:
            entscheidung = regel.entscheiden(lage, ausgang, werte)
        begruendung = entscheidung.begruendung
        if entscheidung.aktionen and eingaben.hat_thermostat(laufzeit.konfig["raeume"]):
            begruendung += " Vorausgesetzt, die Räume fordern keine Wärme an."
        tage.append(
            {
                "datum": tag.isoformat(),
                "titel": TITEL[abstand],
                "zustand": entscheidung.zustand.value,
                "begruendung": begruendung,
                "sonnenquote": quote,
                "tag": {
                    "sonne": sonne(laufzeit, tag),
                    **tageslicht(laufzeit, tag),
                    **_band(entscheidung.gedaechtnis, tag),
                    "beginn": stunde_als_zahl(beginn, tag),
                    "jetzt": None,
                    "stunden": stunden(laufzeit, tag, entscheidung.gedaechtnis),
                },
            }
        )
    return tage


def raumwerte(laufzeit: Laufzeit) -> list[dict[str, Any]]:
    """Jeder gewählte Raum mit Name und aktuellem Wert."""
    ergebnis = []
    for entity_id in laufzeit.konfig["raeume"]:
        zustand = laufzeit.hass.states.get(entity_id)
        name = zustand.attributes.get("friendly_name") if zustand else None
        seit = laufzeit.seit(entity_id)
        ist, ziel, heizt, aus = laufzeit.messung(entity_id) or (None, None, None, False)
        ergebnis.append(
            {
                "entity_id": entity_id,
                "name": name or entity_id,
                "wert": ist,
                "ziel": ziel,
                "heizt": heizt,
                "aus": aus,
                "veraltet": laufzeit.veraltet(entity_id),
                "seit": seit.isoformat() if seit else None,
            }
        )
    return ergebnis
