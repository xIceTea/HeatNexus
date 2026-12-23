"""Wahl des Abrufs in Einrichtung und Optionen: Profil und, am InfoWIN Touch, die Laufzeit.

Am Touch verbindet eine Liste beides; eine Tabelle im Text nennt je Zeile, wie alt Mess-,
Betriebs- und Einstellwerte damit werden. An anderen Steuerungen gibt es nur das Profil.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from .client.abrufumfang import laufzeit_gueltig, rechnung, schaetzung
from .const import (
    AUTOMATISCH,
    CONF_ABRUF,
    CONF_ABRUF_TOUCH,
    CONF_LAUFZEIT,
    CONF_PROFIL,
    LAUFZEIT_VORGABE,
    LAUFZEITEN_TAGE,
    POLL_FAST,
    POLL_NORMAL,
    POLL_SLOW,
    POLL_TAKTE_UNTER_BUDGET,
    PROFIL_SCHONGANG,
    PROFIL_STANDARD,
    PROFILE,
    UPDATE_INTERVAL,
)
from .helpers import poll_takte

MINUTE_S = 60
STUNDE_S = 3600


def dauer(sekunden: float) -> str:
    """Eine Dauer ohne Nachkommastelle; die Zeichen s, min und h lauten in jeder Sprache gleich."""
    if sekunden < 2 * MINUTE_S:
        return f"{round(sekunden)} s"
    if sekunden < 90 * MINUTE_S:
        return f"{round(sekunden / MINUTE_S)} min"
    return f"{round(sekunden / STUNDE_S)} h"


def einstelltakt(intervall: int) -> dict[str, str]:
    """Platzhalter für den Text zum Abfrageintervall: wie oft Einstellwerte je Profil laufen."""
    takte = poll_takte(intervall)
    return {
        "intervall": dauer(intervall),
        "einstell_standard": dauer(intervall * takte[POLL_NORMAL]),
        "einstell_schongang": dauer(intervall * takte[POLL_SLOW]),
    }


def _tage(tage: float) -> str:
    return "< 1" if tage < 1 else str(round(tage))


def wahl_wert(profil: str, tage: int | None) -> str:
    """Der Wert einer Zeile der Liste: das Profil, im Schongang mit Laufzeit."""
    if profil != PROFIL_SCHONGANG or tage is None:
        return profil
    return f"{PROFIL_SCHONGANG}_{tage}"


def wahl_lesen(wert: object) -> tuple[str | None, int | None]:
    """Profil und Laufzeit aus einem Wert der Liste; Unbekanntes ergibt (None, None)."""
    text = str(wert or "")
    if text in (*PROFILE, AUTOMATISCH):
        return text, None
    profil, _, tage = text.partition("_")
    if profil == PROFIL_SCHONGANG and tage.isdigit() and int(tage) in LAUFZEITEN_TAGE:
        return profil, int(tage)
    return None, None


def uebernehmen(alt: Mapping[str, Any], neu: dict[str, Any], wahl: object) -> None:
    """Profil und Laufzeit der Wahl in die Optionen der Anlage schreiben.

    „Automatisch“ schreibt kein Profil. Ohne Laufzeit in der Wahl (automatisch, Standard, andere
    Steuerung) bleibt die gespeicherte; ohne gültige Wahl bleibt beides, wie es war.
    """
    profil, tage = wahl_lesen(wahl)
    if profil is None:
        neu.update({k: alt[k] for k in (CONF_PROFIL, CONF_LAUFZEIT) if k in alt})
        return
    if profil != AUTOMATISCH:
        neu[CONF_PROFIL] = profil
    neu[CONF_LAUFZEIT] = tage if tage is not None else laufzeit_gueltig(alt.get(CONF_LAUFZEIT))


def tabelle_touch(schongang: float, standard: float, intervall: int) -> dict[str, str]:
    """Platzhalter der Tabelle am InfoWIN Touch: Alter der Werte und Tage bis zum Hinweis je Zeile."""
    werte: dict[str, str] = {}
    for tage in LAUFZEITEN_TAGE:
        gerechnet = rechnung(schongang, intervall, POLL_TAKTE_UNTER_BUDGET, tage)
        alter = gerechnet["alter_s"]
        gehalten = gerechnet["laufzeit_gehalten"] is not False
        werte |= {
            f"mess_{tage}": dauer(alter[POLL_FAST]),
            f"betrieb_{tage}": dauer(alter[POLL_NORMAL]),
            f"einstell_{tage}": dauer(alter[POLL_SLOW]),
            f"tage_{tage}": str(tage) if gehalten else _tage(gerechnet["tage_bis_hinweis"] or 0),
        }
    gerechnet = rechnung(standard, intervall, poll_takte(intervall))
    return werte | {
        "standard_mess": dauer(gerechnet["alter_s"][POLL_FAST]),
        "standard_einstell": dauer(gerechnet["alter_s"][POLL_NORMAL]),
        "standard_tage": _tage(gerechnet["tage_bis_hinweis"] or 0),
    }


def vorschau_touch(funktionstypen: list[int]) -> dict[str, str]:
    """Platzhalter vor dem ersten Einlesen: Abfragen je Durchlauf im Schongang und was daraus folgt."""
    schongang = schaetzung(funktionstypen, POLL_TAKTE_UNTER_BUDGET, schongang=True)
    gerechnet = rechnung(schongang, UPDATE_INTERVAL, POLL_TAKTE_UNTER_BUDGET, LAUFZEIT_VORGABE)
    gehalten = gerechnet["laufzeit_gehalten"] is not False
    return {
        "schongang": str(round(schongang)),
        "mess": dauer(gerechnet["alter_s"][POLL_FAST]),
        "einstell": dauer(gerechnet["alter_s"][POLL_SLOW]),
        "tage": str(LAUFZEIT_VORGABE) if gehalten else _tage(gerechnet["tage_bis_hinweis"] or 0),
    }


def _liste(feld: str, vorgabe: str, werte: list[str], schluessel: str) -> dict:
    """Eine Auswahl als Liste; die Beschriftung kommt aus `translations/*/selector`."""
    return {
        vol.Required(feld, default=vorgabe): SelectSelector(
            SelectSelectorConfig(
                options=werte, mode=SelectSelectorMode.LIST, translation_key=schluessel
            )
        )
    }


def optionswert(profil_wahl: str | None, tage: int | None) -> str:
    """Die vorgewählte Zeile in den Optionen: die gespeicherte Abweichung, sonst „automatisch“."""
    return wahl_wert(profil_wahl, tage) if profil_wahl else AUTOMATISCH


def feld_touch(vorgabe: str, feld: str) -> dict:
    """Die Liste am InfoWIN Touch: automatisch, fünf Laufzeiten im Schongang und der Standard."""
    werte = [wahl_wert(PROFIL_SCHONGANG, tage) for tage in LAUFZEITEN_TAGE]
    return _liste(feld, vorgabe, [AUTOMATISCH, *werte, PROFIL_STANDARD], "abruf_optionen")


def feld_profil(vorgabe: str, feld: str = CONF_ABRUF) -> dict:
    """Das Profil an einer Steuerung, die kein InfoWIN Touch ist."""
    return _liste(feld, vorgabe, [AUTOMATISCH, PROFIL_STANDARD, PROFIL_SCHONGANG], "profil")


def ersparnis(standard: float | None, schongang: float | None) -> str:
    """Wie viel weniger Abfragen der Schongang braucht, in ganzen Prozent; ohne Ersparnis leer."""
    if not standard or schongang is None:
        return ""
    anteil = round((standard - schongang) / standard * 100)
    return str(anteil) if anteil > 0 else ""


def feld_der_optionen(touch: bool, *, ersparnis: bool, gezaehlt: bool, zweier: bool) -> str:
    """Name des Felds, dessen Erklärung in translations/ genau die gegebene Lage beschreibt."""
    if not touch:
        return CONF_ABRUF if ersparnis else f"{CONF_ABRUF}_ohne_ersparnis"
    zaehlung = "" if gezaehlt else "_ohne_zaehlung"
    return f"{CONF_ABRUF_TOUCH}{zaehlung}{'_2x' if zweier else ''}"


def fassung(geraeteinfo: Mapping[str, Any] | None) -> str:
    """Softwarestand aus der Auskunft der Steuerung, ohne vorangestelltes „v“."""
    return str((geraeteinfo or {}).get("version") or "").lstrip("vV") or "?"


def software_2x(geraeteinfo: Mapping[str, Any] | None) -> bool:
    """Ob das InfoWIN Touch Software 2.x trägt; sie startet nicht verlässlich selbst neu."""
    return fassung(geraeteinfo).startswith("2.")
