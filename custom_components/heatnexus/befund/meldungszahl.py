"""Häufigkeit je Störung: HeatNexus zählt im Archiv mit, unabhängig von der Liste am Bediengerät.

Am Bediengerät lassen sich Einträge löschen; das Archiv behält sie. Ohne Störspeicher zählt jeder
neue `2/0` Alarmcode eines Kessels.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from ..client.gemeinsam import alarmcode_stoerung
from ..client.stoerspeicher import STOERARTEN
from ..error_texts import (
    art_des_codes,
    artname,
    parse_messages,
    texte_des_knotens,
    unbekannt,
)
from ..helpers import get_oid_value

ALARMCODE = "/2/0/0"
ZEITRAUM = timedelta(days=365)
# Meldungen zwischen Bediengerät und Feuerungsautomat; über den Kessel sagen sie nichts.
VERBINDUNG = {("A", 187), ("E", 387)}


def aus_speicher(eintraege: list[dict[str, Any]]) -> list[tuple[str, str, str, int, int]]:
    """Tag, Uhrzeit, Art, Code und Knoten je Störung; Einträge ohne lesbare Zeit fehlen."""
    gefunden = []
    for e in eintraege:
        try:
            zeit = datetime.fromisoformat(str(e.get("zuerst")).strip())
            code = int(e.get("code") or 0)
        except ValueError:
            continue
        art = e.get("symbol") or art_des_codes(code)
        if code and art in STOERARTEN:
            tag, uhr = zeit.date().isoformat(), zeit.strftime("%H:%M:%S")
            gefunden.append((tag, uhr, art, code, int(e["knoten"])))
    return gefunden


def alarmcode(coordinator: Any, prefix: str) -> int | None:
    """`2/0` Alarmcode einer Funktion: 0 ohne Störung oder bei einer Info, `None` ohne Zahl."""
    wert = get_oid_value(coordinator, ALARMCODE, prefix)
    stoerung = alarmcode_stoerung(wert)
    if stoerung is None:
        return None
    return int(wert) if stoerung and art_des_codes(int(wert)) in STOERARTEN else 0


def aus_alarmcode(code: int, prefix: str, zeit: datetime) -> tuple[str, str, str, int, int]:
    """Die Störung zu einem Alarmcode; als Zeit gilt der Abruf."""
    art = art_des_codes(code)
    tag, uhr = zeit.date().isoformat(), zeit.strftime("%H:%M:%S")
    return tag, uhr, art, code, int(prefix.split("/")[2])


def _aus_alarmcode(
    coordinator: Any, archiv: Any, kessel: list[str], zeit: datetime
) -> list[tuple[str, str, str, int, int]]:
    """Ein neuer Code je Kessel; der letzte steht im Archiv, damit ein Neustart nicht noch einmal zählt."""
    gefunden = []
    for prefix in kessel:
        code = alarmcode(coordinator, prefix)
        if code is None or code == archiv.alarmcodes.get(prefix, 0):
            continue
        # Kessel und Wärmepumpe an einem Knoten melden dieselbe Störung, auch in verschiedenen Abrufen.
        knoten = f"{prefix.rpartition('/')[0]}/"
        bekannt = any(
            alarmcode(coordinator, p) == archiv.alarmcodes.get(p) == code
            for p in kessel
            if p != prefix and p.startswith(knoten)
        )
        archiv.alarmcodes[prefix] = code
        if code and not bekannt:
            gefunden.append(aus_alarmcode(code, prefix, zeit))
    return gefunden


def messen(coordinator: Any, archiv: Any, kessel: list[str], zeit: datetime) -> bool:
    """Neue Störungen ins Archiv; wahr, wenn sich etwas geändert hat."""
    speicher = (coordinator.data or {}).get("stoerspeicher")
    if speicher is not None:
        neue, geaendert = aus_speicher(speicher), False
    elif getattr(coordinator.client, "stoerspeicher_vorhanden", None) is False:
        vorher = dict(archiv.alarmcodes)
        neue = _aus_alarmcode(coordinator, archiv, kessel, zeit)
        geaendert = archiv.alarmcodes != vorher
    else:
        # Noch nicht gefragt oder gerade ohne Antwort.
        return False
    if archiv.meldungen_seit is None:
        archiv.meldungen_seit = zeit.date().isoformat()
        geaendert = True
    ab = (zeit.date() - ZEITRAUM).isoformat()
    for tag, *eintrag in neue:
        if tag >= ab:
            geaendert |= archiv.meldung_merken(tag, eintrag)
    return geaendert


def liste(coordinator: Any, archiv: Any, heute: date) -> dict[str, Any] | None:
    """Je Störung Anzahl und letzter Tag, die häufigste zuerst; `None`, solange nichts gezählt wurde.

    `seit` nennt den ersten gezählten Tag, solange noch keine zwölf Monate beisammen sind.
    """
    if archiv.meldungen_seit is None:
        return None
    ab = (heute - ZEITRAUM).isoformat()
    gruppen: dict[tuple[str, int] | None, dict[str, Any]] = {}
    for tag, eintraege in archiv.meldungen.items():
        if tag < ab:
            continue
        for _, art, code, knoten in eintraege:
            verbindung = (art, code) in VERBINDUNG
            zeile = gruppen.setdefault(
                None if verbindung else (art, code),
                {"codes": set(), "anzahl": 0, "zuletzt": tag, "verbindung": verbindung},
            )
            zeile["codes"].add((art, code))
            zeile["anzahl"] += 1
            if tag >= zeile["zuletzt"]:
                zeile |= {"zuletzt": tag, "knoten": knoten}
    zeilen = [_zeile(coordinator.client, z) for z in gruppen.values()]
    zeilen.sort(key=lambda z: z["zuletzt"], reverse=True)
    zeilen.sort(key=lambda z: (z["verbindung"], -z["anzahl"]))
    seit = min([archiv.meldungen_seit, *(t for t in archiv.meldungen if t >= ab)])
    return {"zeilen": zeilen, "seit": seit if seit > ab else None}


def _zeile(client: Any, gruppe: dict[str, Any]) -> dict[str, Any]:
    codes = sorted(gruppe["codes"])
    art, code = codes[0]
    zusatz, sprache = texte_des_knotens(client, gruppe["knoten"])
    meldung = next(iter(parse_messages(f"{art}{code:03d}", zusatz, sprache)), None) or {}
    return {
        "code": " · ".join(f"{artname(a, sprache)} {c}" for a, c in codes),
        "text": meldung.get("text") or unbekannt(code, sprache),
        "anzahl": gruppe["anzahl"],
        "zuletzt": gruppe["zuletzt"],
        "verbindung": gruppe["verbindung"],
    }
