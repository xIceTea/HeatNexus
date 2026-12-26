"""Wahl des Abrufs in Einrichtung und Optionen: Profil und, am InfoWIN Touch, die Laufzeit.

Am Touch verbindet eine Liste beides; eine Tabelle im Text nennt je Zeile, wie alt Mess-,
Betriebs- und Einstellwerte damit werden. An anderen Steuerungen gibt es nur das Profil.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from .client.abrufumfang import (
    TAG_S,
    abrufminuten,
    grundtakt_s,
    laufzeit_gueltig,
    rechnung,
    schaetzung,
    takte_im_budget,
    ziele_im_profil,
)
from .const import (
    ABRUFMINUTEN,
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
    POLL_ZIEL_SCHONGANG,
    PROFIL_INDIVIDUELL,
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
    schonend = poll_takte(intervall, POLL_ZIEL_SCHONGANG)
    return {
        "intervall": dauer(intervall),
        "einstell_standard": dauer(intervall * takte[POLL_NORMAL]),
        "mess_schongang": dauer(intervall * schonend[POLL_FAST]),
        "betrieb_schongang": dauer(intervall * schonend[POLL_NORMAL]),
        "einstell_schongang": dauer(intervall * schonend[POLL_SLOW]),
    }


def tage_text(tage: float) -> str:
    """Ganze Tage; unter einem Tag „< 1“."""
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


def uebernehmen(
    alt: Mapping[str, Any], neu: dict[str, Any], wahl: object, minuten: Mapping[str, Any]
) -> None:
    """Profil und Laufzeit der Wahl in die Optionen der Anlage schreiben.

    „Automatisch“ schreibt kein Profil. Ohne Laufzeit in der Wahl (automatisch, Standard, andere
    Steuerung) bleibt die gespeicherte; ohne gültige Wahl bleibt beides, wie es war.
    Die Minuten gelten nur im Profil „Individuell“; sonst bleiben die gespeicherten.
    """
    schluessel = [s for s, *_ in ABRUFMINUTEN]
    neu.update({s: alt[s] for s in schluessel if s in alt})
    profil, tage = wahl_lesen(wahl)
    if profil is None:
        neu.update({k: alt[k] for k in (CONF_PROFIL, CONF_LAUFZEIT) if k in alt})
        return
    if profil != AUTOMATISCH:
        neu[CONF_PROFIL] = profil
    if profil == PROFIL_INDIVIDUELL:
        neu.update(zip(schluessel, abrufminuten({**alt, **minuten}), strict=True))
    neu[CONF_LAUFZEIT] = tage if tage is not None else laufzeit_gueltig(alt.get(CONF_LAUFZEIT))


def _laufzeit_text(gerechnet: Mapping[str, Any], tage: int) -> str:
    """Die gewählte Laufzeit, wenn der Schongang sie hält, sonst die gerechneten Tage."""
    if gerechnet["laufzeit_gehalten"] is not False:
        return str(tage)
    return tage_text(gerechnet["tage_bis_hinweis"] or 0)


def tabelle_touch(schongang: float, standard: float, intervall: int) -> dict[str, str]:
    """Platzhalter der Tabelle am InfoWIN Touch: Alter der Werte und Tage bis zum Hinweis je Zeile."""
    werte: dict[str, str] = {}
    for tage in LAUFZEITEN_TAGE:
        gerechnet = rechnung(schongang, intervall, POLL_TAKTE_UNTER_BUDGET, tage)
        alter = gerechnet["alter_s"]
        werte |= {
            f"mess_{tage}": dauer(alter[POLL_FAST]),
            f"betrieb_{tage}": dauer(alter[POLL_NORMAL]),
            f"einstell_{tage}": dauer(alter[POLL_SLOW]),
            f"tage_{tage}": _laufzeit_text(gerechnet, tage),
        }
    gerechnet = rechnung(standard, intervall, poll_takte(intervall))
    return werte | {
        "standard_mess": dauer(gerechnet["alter_s"][POLL_FAST]),
        "standard_einstell": dauer(gerechnet["alter_s"][POLL_NORMAL]),
        "standard_tage": tage_text(gerechnet["tage_bis_hinweis"] or 0),
    }


def takte_am_touch(client: Any, intervall: int, laufzeit_tage: int) -> dict[str, int]:
    """Takte des Schongangs; der Abstand für die Tagesklasse kommt aus einem Durchgang ohne sie."""
    vorab = client.abrufumfang_im_profil(PROFIL_SCHONGANG, takte_im_budget(TAG_S))
    gerechnet = rechnung(
        vorab["anfragen_je_durchlauf"], intervall, POLL_TAKTE_UNTER_BUDGET, laufzeit_tage
    )
    return takte_im_budget(gerechnet["abstand_s"])


def tage_individuell(client, minuten: tuple[int, ...]) -> float | None:
    """Tage bis zum Neustart-Hinweis mit diesen Minuten; ohne InfoWIN Touch None."""
    if not client.ist_touch:
        return None
    grundtakt = grundtakt_s(minuten)
    takte = poll_takte(grundtakt, ziele_im_profil(PROFIL_INDIVIDUELL, True, minuten))
    umfang = client.abrufumfang_im_profil(PROFIL_INDIVIDUELL, takte)
    return rechnung(umfang["anfragen_je_durchlauf"], grundtakt, takte)["tage_bis_hinweis"]


def zeile_individuell(je_anlage: Mapping[str, Any], client: Any) -> dict[str, str]:
    """Platzhalter der Tabellenzeile „Individuell“ mit den gespeicherten Minuten."""
    minuten = abrufminuten(je_anlage)
    mess, betrieb, einstell = (dauer(MINUTE_S * m) for m in minuten)
    return {
        "individuell_mess": mess,
        "individuell_betrieb": betrieb,
        "individuell_einstell": einstell,
        "individuell_tage": tage_text(tage_individuell(client, minuten) or 0),
    }


def vorschau_touch(funktionstypen: list[int]) -> dict[str, str]:
    """Platzhalter vor dem ersten Einlesen: Abfragen je Durchlauf im Schongang und was daraus folgt."""
    schongang = schaetzung(funktionstypen, POLL_TAKTE_UNTER_BUDGET, schongang=True)
    gerechnet = rechnung(schongang, UPDATE_INTERVAL, POLL_TAKTE_UNTER_BUDGET, LAUFZEIT_VORGABE)
    return {
        "schongang": str(round(schongang)),
        "mess": dauer(gerechnet["alter_s"][POLL_FAST]),
        "einstell": dauer(gerechnet["alter_s"][POLL_SLOW]),
        "tage": _laufzeit_text(gerechnet, LAUFZEIT_VORGABE),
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
    """Die Liste am InfoWIN Touch: automatisch, fünf Laufzeiten im Schongang, der Standard und eigene Minuten."""
    werte = [wahl_wert(PROFIL_SCHONGANG, tage) for tage in LAUFZEITEN_TAGE]
    return _liste(
        feld, vorgabe, [AUTOMATISCH, *werte, PROFIL_STANDARD, PROFIL_INDIVIDUELL], "abruf_optionen"
    )


def feld_profil(vorgabe: str, feld: str = CONF_ABRUF) -> dict:
    """Das Profil an einer Steuerung, die kein InfoWIN Touch ist."""
    werte = [AUTOMATISCH, PROFIL_STANDARD, PROFIL_SCHONGANG, PROFIL_INDIVIDUELL]
    return _liste(feld, vorgabe, werte, "profil")


def minutenfelder(je_anlage: Mapping[str, Any]) -> dict:
    """Die Minuten für Mess-, Betriebs- und Einstellwerte im Profil „Individuell“."""
    werte = abrufminuten(je_anlage)
    return {
        vol.Required(schluessel, default=wert): NumberSelector(
            NumberSelectorConfig(
                min=1,
                max=hoechstens,
                step=1,
                unit_of_measurement="min",
                mode=NumberSelectorMode.BOX,
            )
        )
        for (schluessel, _, hoechstens), wert in zip(ABRUFMINUTEN, werte, strict=True)
    }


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
    return str((geraeteinfo or {}).get("version") or "").lstrip("vV").strip() or "?"


def software_2x(geraeteinfo: Mapping[str, Any] | None) -> bool:
    """Ob das InfoWIN Touch Software 2.x trägt; sie startet nicht verlässlich selbst neu."""
    return fassung(geraeteinfo).startswith("2.")
