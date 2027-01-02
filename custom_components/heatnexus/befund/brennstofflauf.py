"""Brennstoff im Takt des Befunds: Zählerstände je Tag, Vorgaben der Anlage, Lieferungen."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from ..helpers import get_oid_value
from . import brennstoff, entitaetskennung, lagerraum, quellenziele
from .abgaslauf import ziele_von as kesselziele
from .abgasziele import BRENNSTOFF_PUROWIN, AbgasZiel
from .auswertung import Brennstoffgeraet
from .pflegelauf import beschreibungen, beschrieben, geraetename

HEIZWERT_BIOWIN = "/43/104/0"
NENN = ("/39/61/0", "/11/2/0")
# Der Hybridmanager führt den Wirkungsgrad des Pelletskessels für seinen Kostenvergleich.
WIRKUNGSGRAD_HYBRID = "/54/2/0"


def ziele_von(coordinator: Any) -> list[Any]:
    """Kessel mit Abgaswächter und Wärmequellen, an denen der Nutzer Säcke zählt."""
    return [*kesselziele(coordinator), *quellenziele.brennstoff(coordinator)]


def _wirkungsgrad(coordinator: Any) -> float | None:
    for oid in (coordinator.data or {}).get("oids") or {}:
        if oid.endswith(WIRKUNGSGRAD_HYBRID):
            return get_oid_value(coordinator, oid)
    return None


def kesselwerte(coordinator: Any, z: Any, letzte: Mapping[str, float]) -> dict[str, float]:
    """Je Adresse der Wert der Anlage; fehlt er gerade, gilt der aus `letzte`."""
    if isinstance(z, quellenziele.QuellenZiel):
        return {}
    werte = {
        a: get_oid_value(coordinator, a, z.prefix)
        for a in (BRENNSTOFF_PUROWIN, HEIZWERT_BIOWIN, *NENN)
    }
    werte[WIRKUNGSGRAD_HYBRID] = _wirkungsgrad(coordinator)
    ergaenzt = {a: letzte.get(a) if w is None else w for a, w in werte.items()}
    return {a: w for a, w in ergaenzt.items() if w is not None}


def abruf(coordinator: Any) -> set[str]:
    """Was Vorgabe und Zählerstand lesen; auch ohne eingeschaltete Entität, soweit beschrieben."""
    adressen = {
        f"{z.prefix}{a}"
        for z in kesselziele(coordinator)
        for a in (BRENNSTOFF_PUROWIN, HEIZWERT_BIOWIN, *NENN, brennstoff.ZAEHLER.get(z.fct_type))
        if a
    }
    adressen |= {
        oid
        for b in beschreibungen(coordinator)
        if (oid := b.get("oid") or "").endswith(WIRKUNGSGRAD_HYBRID)
    }
    return {oid for oid in adressen if beschrieben(coordinator, oid)}


def vorgabe(coordinator: Any, z: Any, werte: Mapping[str, float] | None = None) -> dict[str, Any]:
    """Art, Weise und Werte, die die Anlage selbst meldet; eingetragene Werte gehen vor.

    `werte` kommt aus `kesselwerte`, wo zuletzt gelesene Werte einspringen sollen.
    """
    if isinstance(z, quellenziele.QuellenZiel):
        return dict(quellenziele.VORGABE)
    wert = (kesselwerte(coordinator, z, {}) if werte is None else werte).get
    code = wert(BRENNSTOFF_PUROWIN) if z.fct_type == 25 else None
    art = brennstoff.art_von(z.fct_type, code)
    zaehler = brennstoff.ZAEHLER.get(z.fct_type)
    hat_zaehler = bool(zaehler) and beschrieben(coordinator, f"{z.prefix}{zaehler}")
    ergebnis: dict[str, Any] = {"art": art, "weise": brennstoff.weise_von(z.fct_type, hat_zaehler)}
    if (heizwert := wert(HEIZWERT_BIOWIN)) and art == "pellets":
        ergebnis["heizwert"] = heizwert * 1000
    if grad := wert(WIRKUNGSGRAD_HYBRID):
        ergebnis["wirkungsgrad"] = grad / 100
    nenn = next((w for a in NENN if (w := wert(a))), None)
    if nenn:
        # Mit ihr prüft die Rechnung, ob die Betriebsstunden die Wärme eines Tages tragen.
        ergebnis["nennleistung"] = nenn
    if z.ohne_leistung:
        ergebnis["fuellmenge"] = brennstoff.fuellmenge(nenn)
    if raum := lagerraum.angaben(coordinator, z.prefix):
        ergebnis["lagerraum"] = raum
    return ergebnis


def vorgabe_mit_stand(coordinator: Any, archiv: Any, z: Any) -> dict[str, Any]:
    """`vorgabe`; fehlt ein Wert der Anlage gerade, gilt der zuletzt gelesene aus dem Archiv."""
    return vorgabe(coordinator, z, kesselwerte(coordinator, z, archiv.kesselwerte(z.prefix)))


def pelletkessel(coordinator: Any, archiv: Any) -> set[str]:
    """Die Geräte der Kessel, die Pellets verbrennen; eigene Wärmequellen mit Sackware zählen nicht."""
    return {
        z.device_id
        for z in kesselziele(coordinator)
        if vorgabe_mit_stand(coordinator, archiv, z)["art"] == "pellets"
    }


def brennstoff_unbekannt(coordinator: Any, archiv: Any, z: Any) -> bool:
    """Ob die PuroWIN ihren Brennstoff führt, ihn seit der Einrichtung aber noch nie gemeldet hat."""
    return (
        z.fct_type == 25
        and beschrieben(coordinator, f"{z.prefix}{BRENNSTOFF_PUROWIN}")
        and BRENNSTOFF_PUROWIN not in kesselwerte(coordinator, z, archiv.kesselwerte(z.prefix))
    )


def messen(coordinator: Any, archiv: Any, heute: date) -> None:
    """Zählerstand je Tag und Kesselwerte merken; Säcke fortschreiben."""
    for z in kesselziele(coordinator):
        if werte := kesselwerte(coordinator, z, archiv.kesselwerte(z.prefix)):
            archiv.kesselwerte_setzen(z.prefix, werte)
        adresse = brennstoff.ZAEHLER.get(z.fct_type)
        if adresse and (wert := get_oid_value(coordinator, adresse, z.prefix)) is not None:
            archiv.zaehler_setzen(z.prefix, heute.isoformat(), wert)
    for q in quellenziele.brennstoff(coordinator):
        for tag, wert in brennstoff.stand_fortschreiben(archiv.zaehler(q.prefix), heute).items():
            archiv.zaehler_setzen(q.prefix, tag, wert)


def geraete(coordinator: Any, archiv: Any) -> list[Brennstoffgeraet]:
    """Je Kessel mit Lager, was die Auswertung braucht."""
    return [
        Brennstoffgeraet(
            z.device_id,
            geraetename(coordinator, z.device_id),
            z.prefix,
            vorgabe_mit_stand(coordinator, archiv, z),
        )
        for z in ziele_von(coordinator)
    ]


def einstellung(coordinator: Any, z: AbgasZiel) -> str | None:
    """Welche Einstellung die Rechnung braucht: Füllmenge am LogWIN, Heizwert ohne Zähler."""
    if z.ohne_leistung:
        return "fuellmenge"
    return "heizwert" if vorgabe(coordinator, z)["weise"] == "waerme" else None


def kennungen(coordinator: Any) -> dict[str, str]:
    """Kennung → Domäne der Brennstoff-Entitäten; ohne sie gälten sie als verwaist."""
    gefunden: dict[str, str] = {}
    for z in ziele_von(coordinator):
        gefunden |= entitaetskennung.brennstoff(z.device_id, einstellung(coordinator, z))
    for q in quellenziele.brennstoff(coordinator):
        gefunden |= entitaetskennung.saecke(q.device_id, q.saecke)
    return gefunden


def verbrauch_roh(
    archiv: Any, prefix: str, lager: dict[str, Any], heute: date | None = None
) -> dict[str, float]:
    """Der Verbrauch je Tag ohne die gelernte Korrektur; mit `heute` samt den Stunden von heute."""
    tage_k = archiv.tage_k.get(prefix, {})
    if heute is not None and lager.get("weise") == "waerme":
        tage_k = tage_k | archiv.kesseltag_bisher(prefix, heute)
    return brennstoff.tagesverbrauch(lager, tage_k, archiv.zaehler(prefix), mit_korrektur=False)


def vorrat_jetzt(archiv: Any, prefix: str, vorgabe_: dict[str, Any]) -> float | None:
    """Der Vorrat heute, gerechnet wie im Befund; ohne Eintragung `None`."""
    lager = vorgabe_ | archiv.lager(prefix)
    verbrauch = brennstoff.tagesverbrauch(
        lager, archiv.tage_k.get(prefix, {}), archiv.zaehler(prefix)
    )
    return brennstoff.bestand(lager, verbrauch)


def ablegen(archiv: Any, prefix: str, vorgabe_: dict[str, Any], lager: dict[str, Any]) -> None:
    """Werte der Anlage bleiben Vorgabe; ins Lager kommt nur, was eingetragen, gemessen oder gelernt ist."""
    eigen = archiv.lager(prefix)
    neu = {k: v for k, v in lager.items() if k in eigen or k not in vorgabe_}
    if neu != eigen:
        archiv.lager_setzen(prefix, neu)


def liefern(
    archiv: Any,
    prefix: str,
    vorgabe_: dict[str, Any],
    menge: float,
    rest: float | None,
    heute: date,
    preis: float | None = None,
    notiz: str | None = None,
    tag: date | None = None,
    saecke: int | None = None,
) -> bool:
    """Eine Lieferung eintragen; ohne `rest` gilt der gerechnete Vorrat als Rest.

    Gibt zurück, ob sie den Stand gebucht hat; vor „Min“ nachgetragen bleibt er.
    """
    lager = vorgabe_ | archiv.lager(prefix)
    tage_k, zaehler = archiv.tage_k.get(prefix, {}), archiv.zaehler(prefix)
    roh = verbrauch_roh(archiv, prefix, lager, heute)
    # Ungeklemmt: Die Lieferliste braucht den Überhang, um spätere Änderungen richtig nachzurechnen.
    aktuell = brennstoff.bestand(
        lager, brennstoff.tagesverbrauch(lager, tage_k, zaehler), klemmen=False
    )
    neu = brennstoff.geliefert(lager, menge, rest, heute, roh, aktuell, preis, notiz, tag, saecke)
    ablegen(archiv, prefix, vorgabe_, neu)
    # Auch derselbe Stand ist eine Befüllung; nachgetragen steht die Lieferung nicht am Ende.
    return neu["lieferungen"][-1]["id"] == neu["lieferung_zaehler"]


def lieferung_aendern(
    archiv: Any,
    prefix: str,
    vorgabe_: dict[str, Any],
    nr: int,
    neu: dict[str, Any] | None,
    heute: date,
) -> bool:
    """Eine Lieferung ändern (`neu`) oder löschen (`None`); ob die Rechnung sie neu gebucht hat.

    Schiebt der neue Liefertag sie über einen Sensoreintrag, wird sie gelöscht und neu eingetragen.
    """
    lager = vorgabe_ | archiv.lager(prefix)
    alt = lager["lieferungen"][nr]
    ziel = brennstoff.mit_angaben(alt, neu or {})
    if neu is None or not brennstoff.ueber_sensor(lager, alt["tag"], ziel["tag"]):
        ablegen(archiv, prefix, vorgabe_, brennstoff.lieferung_bearbeiten(lager, nr, neu))
        return False
    ablegen(archiv, prefix, vorgabe_, brennstoff.lieferung_bearbeiten(lager, nr, None))
    return liefern(
        archiv,
        prefix,
        vorgabe_,
        ziel["menge"],
        None,
        heute,
        ziel.get("preis"),
        ziel.get("notiz"),
        date.fromisoformat(ziel["tag"]),
        ziel.get("saecke"),
    )
