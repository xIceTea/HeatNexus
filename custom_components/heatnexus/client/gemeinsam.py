"""Was mehrere Teile des Client-Pakets brauchen."""

from __future__ import annotations

import contextlib
import math

from ..const import EXTRA_OIDS_BY_FCT, FCT_ENTITY_MAP, PROFIL_SCHONGANG, PROFIL_STANDARD

# Die Ebenenliste in der Reihenfolge, in der eine Adresse ihre Ebene bekommt.
# `overview` ist die Titelseite des Herstellers: Sie hebt eine Adresse aus
# Service- oder Werksebene auf `info`, an info und operate ändert sie nichts.
EBENENFOLGE: tuple[tuple[str, str], ...] = (
    ("info", "info"),
    ("operate", "operate"),
    ("overview", "info"),
    ("service", "service"),
    ("oem", "oem"),
)


def gnmn_aus_oid(oid: str | None) -> str | None:
    """`gn/mn` aus einer vollständigen OID, mit oder ohne Funktionsteil."""
    teile = str(oid or "").strip("/").split("/")
    return "/".join(teile[-3:-1]) if len(teile) >= 3 else None


def praefix_aus_oid(oid: str | None) -> str:
    """Knoten und Funktion aus einer vollständigen OID, also `/1/16/1`; sonst leer."""
    teile = str(oid or "").strip("/").split("/")
    return "/" + "/".join(teile[:3]) if len(teile) >= 6 else ""


def endliche_zahl(text: object) -> float | None:
    """Eine endliche Zahl aus Text oder Zahl; `bool`, NaN und Unendlich zählen nicht."""
    if isinstance(text, bool):
        return None
    with contextlib.suppress(TypeError, ValueError, OverflowError):
        if math.isfinite(zahl := float(text)):  # type: ignore[arg-type]
            return zahl
    return None


# `2/0` Alarmcode ohne Störung: 0, oder 65535 über dem gemeldeten Bereich für „kein Code“.
ALARMCODE_OHNE_STOERUNG = (0, 65535)


def alarmcode_stoerung(wert: object) -> bool | None:
    """Ob ein `2/0` Alarmcode eine Störung meldet; ohne Zahl None."""
    zahl = endliche_zahl(wert)
    return None if zahl is None else int(zahl) not in ALARMCODE_OHNE_STOERUNG


def kuratierte_adressen(fct_type: int | None) -> set[str]:
    """`gn/mn` der kuratierten Datenpunkte einer Funktion samt der einzeln gelesenen Zusätze."""
    return {d["oid"].strip("/").rsplit("/", 1)[0] for d in FCT_ENTITY_MAP.get(fct_type, [])} | set(
        EXTRA_OIDS_BY_FCT.get(fct_type, ())
    )


def ist_touch(geraeteinfo: object) -> bool:
    """Ob die Auskunft der Steuerung ein InfoWIN Touch nennt."""
    return "mb6620" in _kennung(geraeteinfo)


def ist_webserver(geraeteinfo: object) -> bool:
    """Ob die Auskunft den Webserver nennt; nur er beantwortet `datapoint` aus einem Zwischenspeicher."""
    return _kennung(geraeteinfo) == "mb6621"


def steuerung_name(geraeteinfo: object) -> str | None:
    """Der Produktname zur gemeldeten Kennung; eine unbekannte bekommt keinen."""
    if ist_touch(geraeteinfo):
        return "InfoWIN Touch"
    if ist_webserver(geraeteinfo):
        return "Webserver"
    kennung = _kennung(geraeteinfo)
    return "InfoWIN Plus" if "infowin-nand" in kennung or "iwp05" in kennung else None


def _kennung(geraeteinfo: object) -> str:
    """`device` aus der Auskunft der Steuerung in Kleinschreibung, sonst leer."""
    info = geraeteinfo if isinstance(geraeteinfo, dict) else {}
    return str(info.get("device") or "").strip().lower()


def profil_ohne_wahl(geraeteinfo: object) -> str:
    """Das Profil ohne eigene Wahl: am InfoWIN Touch der Schongang, sonst der Standard."""
    return PROFIL_SCHONGANG if ist_touch(geraeteinfo) else PROFIL_STANDARD


def gleicher_wert(a: object, b: object) -> bool:
    """Gleich als Zahl, sonst als Text; die Steuerung meldet „15.0“, wo „15“ geschrieben wurde."""
    if a is None or b is None:
        return a is b
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a) == str(b)


def _wert_als_text(wert: object) -> str:
    zahl = endliche_zahl(wert.replace(",", ".") if isinstance(wert, str) else wert)
    return f"{zahl:g}" if zahl is not None else str(wert)


def _uhrzeit(zeit: object) -> str:
    """„7:00“ und „07:00:00“ sind dieselbe Uhrzeit wie „07:00“."""
    teile = str(zeit).strip().split(":")
    try:
        return f"{int(teile[0]):02d}:{int(teile[1]):02d}"
    except (IndexError, ValueError):
        return str(zeit).strip()


def _schaltpunkte_je_tag(bloecke: list, codes: dict[str, str]) -> dict[str, list[tuple[str, str]]]:
    tage: dict[str, list[tuple[str, str]]] = {}
    for block in (b for b in bloecke if isinstance(b, dict)):
        punkte = sorted(
            (_uhrzeit(p.get("time")), _wert_als_text(p.get("value")))
            for p in block.get("switchPoints") or []
            if isinstance(p, dict)
        )
        for tag in block.get("weekdays") or []:
            tage[codes.get(str(tag).strip().lower(), str(tag))] = punkte
    return tage


def programm_uebernommen(gesendet: list, gelesen: list, codes: dict[str, str]) -> bool:
    """Ob die Steuerung jeden geschriebenen Tag mit denselben Schaltpunkten zurückliefert.

    Je Wochentag verglichen, weil die Steuerung Blöcke anders zusammenfassen darf;
    `codes` führt Tagesnamen jeder Sprache auf den Code der Schnittstelle.
    """
    soll = _schaltpunkte_je_tag(gesendet, codes)
    ist = _schaltpunkte_je_tag(gelesen, codes)
    return all(ist.get(tag, []) == punkte for tag, punkte in soll.items())


def gelesene_ebenen(levels) -> list[str]:
    """Die Listen der Datenbank, die zu den gewählten Ebenen gehören."""
    return [*levels, "overview"] if "info" in levels else list(levels)


# Rückgabe eines Abrufs, der die Anlage nicht erreicht hat. Zu unterscheiden
# von ``None``: Das ist die Auskunft der Anlage, dass sie keinen Wert führt.
FEHLGESCHLAGEN = object()

# Was ein Knoten aus seiner Meldung (`FExxmsg`) hergibt: Kennungs-Endung,
# Typ, Name, Symbol. Das Ja/Nein neben dem Klartext macht die Störung für
# Automationen auswählbar – eine Entitätsauswahl filtert nach Geräteklasse.
MELDUNGS_SENSOREN = (
    ("fe01", "device_status", "Meldung", "mdi:message-alert-outline"),
    ("fe01text", "message_text", "Meldung Klartext", "mdi:alert-circle-outline"),
    ("fe01stoerung", "stoerung", "Störung gemeldet", "mdi:alert"),
    ("fe01liste", "message_list", "Meldungsliste", "mdi:format-list-bulleted"),
)
