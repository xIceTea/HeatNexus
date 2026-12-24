"""Änderungen an der Anlage oder in der App und Softwarewechsel: Logbuch und Liste der Auswertung."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import re
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .. import texte
from ..client.ebene_auf_zeit import anzeige
from ..const import DOMAIN, OID_SOFTWAREVERSION
from ..helpers import enum_texte
from ..registrierung import geraet_suchen
from .pflegelauf import beschreibungen, geraetename

LISTE_TAGE = 14
ANLAGE = "anlage"
SOFTWARE = "software"
_ENDUNG = f"/{OID_SOFTWAREVERSION}/0"


def beschreibung(coordinator: Any, adresse: str) -> dict[str, Any]:
    """Die Beschreibung einer Adresse; leer, wenn die Anlage sie nicht mehr meldet."""
    return next((b for b in beschreibungen(coordinator) if b.get("oid") == adresse), {})


def werttext(angabe: dict[str, Any], roh: Any, woerter: texte.Woerterbuch) -> str:
    """Ein Rohwert zum Lesen: Auswahl und Schalter als Text, Zahlen mit Einheit."""
    art = angabe.get("type")
    if art == "switch" and str(roh) in ("0", "1"):
        return woerter("Ein" if str(roh) == "1" else "Aus")
    if art in ("select", "switch"):
        auswahl = [{"wert": w, "text": woerter(t)} for w, t in enum_texte(angabe).items()]
        return anzeige({"art": "auswahl", "auswahl": auswahl}, str(roh), woerter.sprache)
    if art == "number":
        zahl = {"art": "zahl", "schritt": angabe.get("step"), "einheit": angabe.get("unit")}
        return anzeige(zahl, str(roh), woerter.sprache)
    return str(roh)


@callback
def ins_logbuch(
    hass: HomeAssistant, entry: Any, coordinator: Any, adresse: str, alt: Any, neu: Any
) -> None:
    """Ein Logbucheintrag am Gerät: „Betriebswahl von … auf … geändert“, mit der Herkunft."""
    angabe = beschreibung(coordinator, adresse)
    if not angabe:
        return
    woerter = texte.woerterbuch_des_eintrags(hass, entry)
    satz = texte.fuellen(
        woerter("{name} an der Anlage oder in der App von {alt} auf {neu} geändert"),
        name=woerter(str(angabe.get("name") or adresse)),
        alt=werttext(angabe, alt, woerter),
        neu=werttext(angabe, neu, woerter),
    )
    _eintragen(hass, _geraet(hass, entry, coordinator, angabe), satz)


@callback
def software_ins_logbuch(
    hass: HomeAssistant, entry: Any, coordinator: Any, adresse: str, alt: str, neu: str
) -> None:
    """Ein Logbucheintrag am Gerät, wenn ein Modul eine andere Software meldet."""
    woerter = texte.woerterbuch_des_eintrags(hass, entry)
    satz = texte.fuellen(woerter("Software von {alt} auf {neu} gewechselt"), alt=alt, neu=neu)
    angabe = beschreibung(coordinator, adresse)
    _eintragen(hass, _geraet(hass, entry, coordinator, angabe) or woerter("Modul"), satz)


def zaehlerbeschreibung(coordinator: Any, adresse: str) -> dict[str, Any]:
    """Die Beschreibung eines Gesamtzählers; „heute“ und „seit Start“ tragen dieselbe Adresse."""
    return next(
        (
            b
            for b in beschreibungen(coordinator)
            if b.get("oid") == adresse and b.get("type") in ("sensor", "number")
        ),
        {},
    )


@callback
def nachtrag_ins_logbuch(
    hass: HomeAssistant,
    entry: Any,
    coordinator: Any,
    adresse: str,
    staende: tuple[Any, Any],
    zurueck: bool,
    kontext: Any,
) -> None:
    """Nachtrag oder Rücknahme eines Gesamtzählers mit altem und neuem Stand und dem Benutzer."""
    angabe = zaehlerbeschreibung(coordinator, adresse)
    woerter = texte.woerterbuch_des_eintrags(hass, entry)
    vorlage = (
        woerter("Nachtrag bei {name} rückgängig gemacht: von {alt} auf {neu}")
        if zurueck
        else woerter("{name} von {alt} auf {neu} nachgetragen")
    )
    alt, neu = (werttext(angabe | {"type": "number"}, stand, woerter) for stand in staende)
    satz = texte.fuellen(
        vorlage, name=woerter(str(angabe.get("name") or adresse)), alt=alt, neu=neu
    )
    _eintragen(hass, _geraet(hass, entry, coordinator, angabe) or "HeatNexus", satz, kontext)


def _eintragen(hass: HomeAssistant, name: str, satz: str, kontext: Any = None) -> None:
    if "logbook" not in hass.config.components:
        return
    from homeassistant.components.logbook import async_log_entry

    async_log_entry(hass, name, satz, DOMAIN, context=kontext)


def _geraet(hass: HomeAssistant, entry: Any, coordinator: Any, angabe: dict[str, Any]) -> str:
    """Der Name des Geräts wie in Home Assistant, auch nach dem Umbenennen."""
    kennung = angabe.get("device_id") or ""
    geraet = geraet_suchen(dr.async_get(hass), kennung, entry.entry_id) if kennung else None
    name = (geraet.name_by_user or geraet.name) if geraet else None
    return name or geraetename(coordinator, kennung)


def _modul(adresse: str) -> str:
    """Das Modul einer Adresse; seine Funktionen melden dieselbe Software."""
    return "/".join(adresse.split("/")[:3])


def softwarewechsel(coordinator: Any, archiv: Any) -> list[tuple[str, str, str]]:
    """Module mit anderer Software als zuletzt gemerkt, je Modul einmal, als `(Adresse, alt, neu)`."""
    gefunden: dict[str, tuple[str, str, str]] = {}
    # Fassungen je Modul vor diesem Takt: Eine Funktion, die später gelesen wird, meldet nicht noch einmal.
    gemeldet = {(_modul(adresse), fassung) for adresse, fassung in archiv.software.items()}
    for adresse, roh in sorted(((coordinator.data or {}).get("oids") or {}).items()):
        neu = str(roh or "").strip()
        if not adresse.endswith(_ENDUNG) or not re.search(r"\d+\.\d+", neu):
            continue
        alt = archiv.software.get(adresse)
        archiv.software[adresse] = neu
        if alt and alt != neu and (_modul(adresse), neu) not in gemeldet:
            gefunden.setdefault(_modul(adresse), (adresse, alt, neu))
    return list(gefunden.values())


def liste(
    hass: HomeAssistant, entry: Any, coordinator: Any, archiv: Any, heute: date
) -> list[dict[str, Any]]:
    """Die Änderungen der letzten Tage und jeder Softwarewechsel im Archiv, neueste zuerst."""
    woerter = texte.woerterbuch(hass)
    ab = (heute - timedelta(days=LISTE_TAGE - 1)).isoformat()
    angaben = {b.get("oid"): b for b in beschreibungen(coordinator)}
    zeilen = []
    for tag, eintraege in archiv.umstellungen.items():
        for zeit, adresse, neu, quelle, alt in eintraege:
            if quelle != SOFTWARE and (quelle != ANLAGE or tag < ab):
                continue
            angabe = angaben.get(adresse, {})
            zeile = {"datum": tag, "zeit": zeit, "art": quelle}
            zeile["geraet"] = _geraet(hass, entry, coordinator, angabe)
            if quelle == SOFTWARE:
                zeilen.append(zeile | {"name": woerter("Software"), "alt": alt, "neu": neu})
            elif angabe:
                zeile["name"] = woerter(str(angabe.get("name") or adresse))
                zeile["alt"] = None if alt is None else werttext(angabe, alt, woerter)
                zeilen.append(zeile | {"neu": werttext(angabe, neu, woerter)})
    return sorted(zeilen, key=lambda z: (z["datum"], z["zeit"]), reverse=True)


def softwaretage(archiv: Any, prefix: str) -> list[list[str]]:
    """Die Tage, an denen das Modul eines Kessels eine andere Software bekam, mit der neuen Fassung."""
    return [
        [tag, str(neu)]
        for tag, eintraege in sorted(archiv.umstellungen.items())
        for _, adresse, neu, quelle, _ in eintraege
        if quelle == SOFTWARE and _modul(adresse) == _modul(prefix)
    ]


def software_vermerken(
    hass: HomeAssistant, entry: Any, coordinator: Any, archiv: Any, zeit: datetime
) -> bool:
    """Einen Softwarewechsel in Archiv und Logbuch schreiben; wahr, wenn sich der gemerkte Stand ändert."""
    vorher = dict(archiv.software)
    for adresse, alt, neu in softwarewechsel(coordinator, archiv):
        archiv.umstellen(zeit, adresse, neu, SOFTWARE, alt)
        software_ins_logbuch(hass, entry, coordinator, adresse, alt, neu)
    return archiv.software != vorher
