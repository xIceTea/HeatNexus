"""Wahl des Abrufs in Einrichtung und Optionen: Profil und, am InfoWIN Touch, die Laufzeit.

Am Touch verbindet eine Liste beides; jede Zeile nennt, wie alt Mess-, Betriebs- und
Einstellwerte damit werden. An anderen Steuerungen gibt es nur das Profil.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from .client.abrufumfang import TAG_S, laufzeit_gueltig, rechnung
from .const import (
    CONF_ABRUF,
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
)
from .helpers import poll_takte
from .texte import fuellen

Buch = Callable[[str], str]

MINUTE_S = 60
STUNDE_S = 3600


def dauer(sekunden: float, buch: Buch) -> str:
    """Eine Dauer ohne Nachkommastelle, die Einheit als Wort; die Grenzen lassen keine Einzahl zu."""
    if sekunden < 2 * MINUTE_S:
        anzahl, vorlage = round(sekunden), buch("{anzahl} Sekunden")
    elif sekunden < 90 * MINUTE_S:
        anzahl, vorlage = round(sekunden / MINUTE_S), buch("{anzahl} Minuten")
    elif sekunden < 3 * TAG_S:
        anzahl, vorlage = round(sekunden / STUNDE_S), buch("{anzahl} Stunden")
    else:
        anzahl, vorlage = round(sekunden / TAG_S), buch("{anzahl} Tage")
    return fuellen(vorlage, anzahl=anzahl)


def einstelltakt(buch: Buch, intervall: int) -> dict[str, str]:
    """Platzhalter für den Text zum Abfrageintervall: wie oft Einstellwerte je Profil laufen."""
    takte = poll_takte(intervall)
    return {
        "intervall": dauer(intervall, buch),
        "einstell_standard": dauer(intervall * takte[POLL_NORMAL], buch),
        "einstell_schongang": dauer(intervall * takte[POLL_SLOW], buch),
    }


def datum(tag: date, sprache: str) -> str:
    """Ein Datum in der Schreibweise der Sprache."""
    return tag.strftime("%Y-%m-%d" if sprache == "en" else "%d.%m.%Y")


def wahl_wert(profil: str, tage: int | None) -> str:
    """Der Wert einer Zeile der Liste: das Profil, im Schongang mit Laufzeit."""
    if profil != PROFIL_SCHONGANG or tage is None:
        return profil
    return f"{PROFIL_SCHONGANG}_{tage}"


def wahl_lesen(wert: object) -> tuple[str | None, int | None]:
    """Profil und Laufzeit aus einem Wert der Liste; Unbekanntes ergibt (None, None)."""
    text = str(wert or "")
    if text in PROFILE:
        return text, None
    profil, _, tage = text.partition("_")
    if profil == PROFIL_SCHONGANG and tage.isdigit() and int(tage) in LAUFZEITEN_TAGE:
        return profil, int(tage)
    return None, None


def uebernehmen(alt: Mapping[str, Any], neu: dict[str, Any], wahl: object) -> None:
    """Profil und Laufzeit der Wahl in die Optionen der Anlage schreiben, immer beide.

    Ohne Laufzeit in der Wahl (Standard, andere Steuerung) bleibt die gespeicherte; ohne
    gültige Wahl bleibt beides, wie es war.
    """
    profil, tage = wahl_lesen(wahl)
    if profil is None:
        neu.update({k: alt[k] for k in (CONF_PROFIL, CONF_LAUFZEIT) if k in alt})
        return
    neu[CONF_PROFIL] = profil
    neu[CONF_LAUFZEIT] = tage if tage is not None else laufzeit_gueltig(alt.get(CONF_LAUFZEIT))


def _zeile_schongang(buch: Buch, tage: int, anfragen: float, intervall: int) -> str:
    gerechnet = rechnung(anfragen, intervall, POLL_TAKTE_UNTER_BUDGET, tage)
    alter = gerechnet["alter_s"]
    text = fuellen(
        buch(
            "Schongang, {tage} Tage{empfohlen}: Messwerte rund alle {mess}, "
            "Betriebswerte alle {betrieb}, Einstellwerte alle {einstell}"
        ),
        tage=tage,
        empfohlen=" " + buch("(empfohlen)") if tage == LAUFZEIT_VORGABE else "",
        mess=dauer(alter[POLL_FAST], buch),
        betrieb=dauer(alter[POLL_NORMAL], buch),
        einstell=dauer(alter[POLL_SLOW], buch),
    )
    if gerechnet["laufzeit_gehalten"] is False and gerechnet["tage_bis_hinweis"]:
        reicht = fuellen(buch("reicht {tage} Tage"), tage=int(gerechnet["tage_bis_hinweis"]))
        text = f"{text} ({reicht})"
    return text


def _zeile_standard_touch(buch: Buch, anfragen: float, intervall: int) -> str:
    gerechnet = rechnung(anfragen, intervall, poll_takte(intervall))
    tage = gerechnet["tage_bis_hinweis"]
    return fuellen(
        buch(
            "Standard: Messwerte alle {mess}, Betriebs- und Einstellwerte alle {einstell}, "
            "rund {dauer} bis zum Neustart-Hinweis"
        ),
        mess=dauer(gerechnet["alter_s"][POLL_FAST], buch),
        einstell=dauer(gerechnet["alter_s"][POLL_NORMAL], buch),
        dauer=dauer((tage or 0) * TAG_S, buch),
    )


def feld_touch(buch: Buch, vorgabe: str, schongang: float, standard: float, intervall: int) -> dict:
    """Die Liste am InfoWIN Touch: fünf Laufzeiten im Schongang und der Standard."""
    optionen = [
        SelectOptionDict(
            value=wahl_wert(PROFIL_SCHONGANG, tage),
            label=_zeile_schongang(buch, tage, schongang, intervall),
        )
        for tage in LAUFZEITEN_TAGE
    ]
    optionen.append(
        SelectOptionDict(
            value=PROFIL_STANDARD, label=_zeile_standard_touch(buch, standard, intervall)
        )
    )
    return {
        vol.Required(CONF_ABRUF, default=vorgabe): SelectSelector(
            SelectSelectorConfig(options=optionen, mode=SelectSelectorMode.LIST)
        )
    }


def feld_profil(
    buch: Buch, vorgabe: str, standard: float | None, schongang: float | None, intervall: int
) -> dict:
    """Das Profil an einer Steuerung, die kein InfoWIN Touch ist; mit Ersparnis, wenn bekannt."""
    takt = einstelltakt(buch, intervall)
    zeile_standard = fuellen(
        buch("Standard: Einstellwerte alle {dauer}"), dauer=takt["einstell_standard"]
    )
    zeile_schongang = fuellen(
        buch("Schongang: Einstellwerte alle {dauer}"), dauer=takt["einstell_schongang"]
    )
    if standard and schongang is not None and standard > schongang:
        anteil = round((standard - schongang) / standard * 100)
        weniger = fuellen(buch("rund {anteil} % weniger Abfragen"), anteil=anteil)
        zeile_schongang = f"{zeile_schongang}, {weniger}"
    return {
        vol.Required(CONF_ABRUF, default=vorgabe): SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=PROFIL_STANDARD, label=zeile_standard),
                    SelectOptionDict(value=PROFIL_SCHONGANG, label=zeile_schongang),
                ],
                mode=SelectSelectorMode.LIST,
            )
        )
    }


def software_hinweis(
    buch: Buch, geraeteinfo: Mapping[str, Any] | None, *, in_der_einrichtung: bool = True
) -> str:
    """Absatz für Software 2.x des InfoWIN Touch mit dem Weg zum Sparbestand, sonst leer."""
    if not fassung(geraeteinfo).startswith("2."):
        return ""
    neustart = buch(
        "**Software 2.x:** Das Gerät startet nicht verlässlich selbst neu. "
        "Nach dem Hinweis die Heizung kurz stromlos machen."
    )
    if in_der_einrichtung:
        sparbestand = buch(
            "Nach der Einrichtung lassen sich im Reiter „Wartung“, Karte „Abruf“, "
            "einzelne Funktionen für einen Sparbestand abwählen. Das spart Abfragen."
        )
    else:
        sparbestand = buch(
            "Im Reiter „Wartung“, Karte „Abruf“, lassen sich einzelne Funktionen "
            "für einen Sparbestand abwählen. Das spart Abfragen."
        )
    return f"\n\n{neustart} {sparbestand}"


def fassung(geraeteinfo: Mapping[str, Any] | None) -> str:
    """Softwarestand aus der Auskunft der Steuerung, ohne vorangestelltes „v“."""
    return str((geraeteinfo or {}).get("version") or "").lstrip("vV") or "?"
