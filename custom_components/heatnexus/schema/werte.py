"""Welche Werte, Pumpen und Mischer ein Anlagenteil im Schaubild zeigt.

Die Zuordnung läuft über kanonische Schlüssel und Namensmuster; je Art gibt
es eine Vorlage, aus der `module` die zeichenbaren Anlagenteile bildet.
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import re
from typing import Any

from .. import geraete
from ..const import (
    KESSELART_AUTO,
    QUELLE_FREMD,
    QUELLE_SOLAR,
    QUELLE_WAERMEPUMPE,
    QUELLEN_ARTEN,
    QUELLEN_TEMPERATUREN,
)
from ..helpers import mustername
from ..symbole import symbol_fuer_wert, symbol_je_fct

# Woran ein Heizkreis (fctType 14) Warmwasser und Zirkulation erkennen lässt.
# Am Gerät gehören beide Datenpunkte zum Heizkreis, im Schaubild werden sie
# eigenständige Teile; eine ZSP-Funktion liefert nicht immer eine Temperatur.
#
# Je zwei Schreibweisen, weil die kuratierten Tabellen anders benennen als die
# Geräte-Datenbank: „Warmwasser Ist-Temperatur" gegen „WW-Temperatur Aktueller
# Wert", „WW-Zirkulation Ist-Temperatur" gegen „WW-Zirkulationstemperatur
# Aktueller Wert". Der Sollwert darf dabei nicht mitgehen.
WARMWASSER_IST = r"\bww[- ]temperatur aktueller|\bwarmwasser ist[- ]?temperatur"


ZIRKULATION_IST = r"\bww-zirkulations?[- ]?(ist[- ])?temperatur(?!.*soll)"


# Der Stellwert des Heizkreismischers. „Laufzeit" muss draußen bleiben: Die
# Mischerlaufzeit ist eine Einstellung in Minuten, keine Stellung in Prozent.
MISCHER_IST = r"^mischer( stellwert)?$"


# Der Mischer je Art: am Heizkreis das Stellglied des Kreises, am Kessel der
# Mischer des Wärmeerzeugers. Beide zeigen ihre Stellung in Prozent.
MISCHER_JE_ART: dict[str, tuple[str, tuple[str, ...]]] = {
    "heizkreis": (MISCHER_IST, ("mixer_position",)),
    "kessel": (r"^mischer w(ä|ae)rmeerzeuger$", ("boiler_mixer_position",)),
}


# Die gemessene Vorlauftemperatur eines Heizkreises – die Wärme, die wirklich
# im Heizkörper ankommt. Der Sollwert darf nicht mitgehen.
VORLAUF_IST = r"^vorlauftemperatur ist$"


# Die Brennkammertemperatur: wahlweise zweiter Wert am Kessel und Ersatzskala
# für das Glutbett, wenn keine Leistung gemeldet wird.
BRENNKAMMER_IST = r"brennerkammertemperatur|brennkammertemperatur"


# Der Analog-Sollwert des Pumpen-/Relaismoduls (0/95): die angeforderte
# Temperatur, über null heißt Anforderung. Er hat Vorrang vor 0/7, denn dessen
# Fühler misst bei einer Fernwärmeübergabe den Speicher der anderen Seite.
ANALOG_SOLLWERT = r"^analog[- ]sollwert$"


# Ist `0/1` Raumtemperatur Aktueller Wert abgeschaltet, liest der Thermostat sie trotzdem;
# das Schaubild zeigt dann sein Attribut.
RAUM_AUS_KLIMA = "current_temperature"


KESSELLEISTUNG_IST = r"kesselleistung"
WP_LEISTUNG_IST = r"^aktuelle leistung$"


# Mittlerer Fühler und Beladegrad des Puffers. Die Mitte färbt die Schichtung und
# steht nur auf Wunsch als Zahl im Bild; der Beladegrad erscheint im Tooltip.
# Der Wert der Transferfunktion zählt nicht: Ohne Transferpumpe meldet der Bus dort 0 °C.
PUFFER_MITTE = r"^puffer(temperatur)?[ -]?mitte(?! \(transfer)|puffertemperatur tpm"
BELADEGRAD = r"beladegrad"


# Eine Wärmequelle meldet keinen Messwert, sondern ob sie gerade liefert.
# Daran hängen ihre Lampe und der Fluss in ihrer Stichleitung.
LIEFERUNG = r"wärmelieferung"


# Unter dieser Temperatur glimmt nichts, darüber wird es voll.
BRENNKAMMER_KALT = 100


BRENNKAMMER_HEISS = 500


# Welcher Wert eines Anlagenteils wo im Schaubild steht.
# (Muster, Beschriftung, kanonische Schlüssel) – die Reihenfolge bestimmt die
# Position von oben. Der Schlüssel steht hinten und gewinnt, wo es ihn gibt;
# ohne ihn bliebe das Schaubild in einer fremden Sprache leer.
Wert = tuple[str, str, tuple[str, ...]]


WERTE_JE_ART: dict[str, tuple[Wert, ...]] = {
    # Der zweite Wert am Kessel ist wählbar (Option „kesselwert"); hier steht
    # die Vorgabe. `_werte_je_art` tauscht ihn gegebenenfalls aus.
    "kessel": (
        (r"kesseltemperatur ist", "Kessel", ("boiler_temperature",)),
        (r"kesselleistung", "Leistung", ("boiler_power",)),
    ),
    # Zwei Schreibweisen: die kuratierte Tabelle nennt sie „Puffer oben
    # Temperatur (TPE)", die Geräte-Datenbank „Puffertemperatur TPE" bzw.
    # „Puffertemperatur oben". Beide müssen treffen.
    "puffer": (
        (r"puffer(temperatur)?[ -]?oben|puffertemperatur tpe", "oben", ("buffer_top",)),
        (r"puffer(temperatur)?[ -]?unten|puffertemperatur tpa", "unten", ("buffer_bottom",)),
    ),
    "heizkreis": (
        (r"vorlauftemperatur ist", "Vorlauf", ("flow_temperature",)),
        (r"raumtemperatur ist", "Raum", ("room_temperature",)),
    ),
    # Das Pumpen-/Relaismodul (ZSP, fctType 20). Es ist keine Zirkulation: Es
    # kann eine Pumpe regeln, eine externe Wärmeanforderung entgegennehmen oder
    # einen Sammelalarm schalten – was davon, sagt `29/0..29/3`.
    # Bewusst leer: siehe `module`. Was das Modul tut, zeigen seine Lampen.
    "pumpenmodul": (),
    # Nur der Istwert. Ein Sollwert an der Stelle, an der beim Puffer die
    # zweite *gemessene* Temperatur steht, liest sich wie ein Messwert und
    # verwirrt mehr, als er nützt.
    "wasser": (
        (r"\bww[- ]temperatur aktueller|\bwarmwasser ist", "Warmwasser", ("dhw_temperature",)),
    ),
    # Die Warmwasser-Zirkulation.
    "zirkulation": ((ZIRKULATION_IST, "Zirkulation", ("dhw_circulation_temperature",)),),
    "solar": (
        (r"^kollektortemperatur$", "Kollektor", ("collector_temperature",)),
        (
            r"ww[- ]temperatur solar|puffertemperatur tps",
            "Speicher",
            ("solar_storage_temperature",),
        ),
    ),
    # Der Hybridmanager speichert nichts; seine Puffertemperatur gehört dem Puffer.
    "hybridmanager": (),
    # Eine Wärmepumpe hat weder Kesseltemperatur noch Kesselleistung; sie steht
    # mit Vorlauf und Leistungszahl im Bild. Kein Schlüssel `flow_temperature`:
    # der gehört dem Heizkreis.
    "waermepumpe": (
        (r"^vorlauftemperatur( inneneinheit)?$", "Vorlauf", ()),
        (r"^cop aktuell$", "COP", ()),
    ),
    # Die E-Heizung regelt auf ihre Vorlauftemperatur.
    "heizstab": ((r"^vorlauftemperatur$", "Vorlauf", ()),),
}


# Beschriftung der Temperaturen, die eine angelegte Wärmequelle mitbringt.
QUELLENTEMPERATUR = {QUELLE_SOLAR: "Kollektor"}
QUELLENLEITUNGEN = {"vorlauf": "Vorlauf", "ruecklauf": "Rücklauf"}


# Arten, die auch ohne Messwert im Bild stehen; ihren Zustand zeigen Lampen.
OHNE_MESSWERT_GEZEICHNET = frozenset({"pumpenmodul", "hybridmanager"})


# Die Pumpe eines Anlagenteils; sie dreht sich im Schaubild, solange sie läuft.
# Der Schlüssel trägt auch ohne deutschen Namen, das Muster fängt den Rest.
PUMPE_JE_ART: dict[str, tuple[str, tuple[str, ...]]] = {
    "kessel": (r"kesselpumpe|\bpumpe\b", ("boiler_pump",)),
    # Am Puffermodul fct 15 zeigt die Betriebsart die Ladung verlässlicher als die Pumpenbits.
    "puffer": (r"pufferladepumpe", ("buffer_charging", "buffer_charge_pump")),
    "heizkreis": (r"heizkreispumpe", ("circuit_pump",)),
    "wasser": (r"\bww-ladepumpe", ("dhw_charge_pump",)),
    # Das ZSP-Modul meldet keinen Pumpenzustand, sondern seine Drehzahl.
    "pumpenmodul": (r"pumpendrehzahl|zirkulationspumpe(?!.*modus)", ("pump_speed",)),
    "zirkulation": (r"\bww-zirkulationspumpe(?!.*modus)", ("dhw_circulation_pump",)),
    "solar": (r"solarpumpe|pumpensteuerung drehzahl", ("pump_speed",)),
    "hybridmanager": (r"kessel-/bypasspumpe", ()),
}


# Manche Pumpen melden keinen Zustand, sondern ihre Drehzahl in Prozent – die
# Pufferladepumpe etwa. Sie zählt genauso; „läuft" heißt dann „über null".
PUMPE_BEREICHE = ("binary_sensor", "switch", "sensor")


# Funktionstyp -> Art im Schaubild.
#
# **Diese Zuordnung ist nicht geraten.** Sie stammt aus den offiziellen
# Windhager-Dateien: `parameterLayer.json` führt je Funktionstyp die Liste
# seiner Datenpunkte, `de-parameters.json` deren Namen. Wer sie ändern will,
# lese sie dort nach – aus Namen abgeleitet gerät die Zuordnung falsch.
#
# Kurzform des Belegs je Typ:
#   1  Heizkurve, Kühlgrenzen, Estrich; Zeitprogramme 3/61..3/63 (Heizprogramme)
#   2  0/4 WW-Temperatur, Hygiene-Programm; Zeitprogramme 5/61, 5/62, 5/64
#   4  „Kaskadenmanager" – so nennt die Anlage ihn selbst; Folgeschaltung, ZSK
#   5  58/56 Kollektortemperatur, Kollektor spülen, Hydraulikschema Solar
#  13  „Solar ES" – ebenfalls von der Anlage benannt
#   6  60/30 Ionisationsstrom, 60/27 Anlagendruck, Netzbetriebsstunden
#   7  52/40 COP, Silentmode, Betriebsstunden Heizen/Warmwasser
#   8  56/5 Aktuelle Stufe E-Heizung, Betriebsstunden Stufe 1..3
#   9  Laufzeit bis Reinigung, Brennstoffverbrauch, Sondenumschaltung (BioWIN)
#  10  Startverzögerung Automatikkessel, O2-Signal, Puffertemperaturen
#  14  wie 1, aber ältere Baureihe (1/20 Heizkreispumpe) samt Warmwasser
#  15  Automatikkessel / Festbrennstoff / Pufferspeicher, Umschaltventil
#  16  21/65 TPE, 21/66 TPA, Pufferladepumpe
#  20  Pumpensteuerung, Ext. Wärmeanforderung, Summenstörmeldung
#  21  Puffertemperatur oben/mitte/unten, Beladegrad, Kälte-Puffertemperatur
#  24  58/12 Pumpe Wärmeerzeuger, Schichtladung, Rücklaufhochhaltung
#  25  PuroWIN
#  26  Kosten Strom, PV-Eingang, SG Ready, Bivalenztemperatur (Wärmepumpe)
#  27  50/70 Betriebsphase, Wärmemenge Heizen/Kühlen, E-Heizung (Wärmepumpe)
#
ART_JE_FCT: dict[int, str] = geraete.SCHAUBILD_ARTEN


ART_UNBEKANNT = "modul"


# Alle Arten, für die es eine Bauteilzeichnung geben muss. `zirkulation` steht
# in keinem Funktionstyp: Sie entsteht in `module` aus den Datenpunkten eines
# Heizkreises.
ALLE_ARTEN = set(ART_JE_FCT.values()) | {"zirkulation", ART_UNBEKANNT}


# Wer Wärme erzeugt, strömt andersherum als wer sie abnimmt: Beim Kessel kommt
# das kalte Wasser von unten herauf und das heiße verlässt ihn nach oben in den
# Vorlauf. Der Puffer entscheidet es je Zustand und steht deshalb nicht hier.
ERZEUGER_ARTEN = {"kessel", "solar"} | set(QUELLEN_ARTEN)


def _art(fct_type: Any, klasse: str | None = None) -> str:
    return geraete.schaubild_art(fct_type, klasse) or ART_UNBEKANNT


# ---------------------------------------------------------------------------
# Art des Wärmeerzeugers
# ---------------------------------------------------------------------------
# Erste Quelle: der Funktionstyp, wo er die Art schon festlegt. Eine
# Wärmepumpe verbrennt nichts – bei ihr braucht es keinen Brennstoff und keinen
# Namen, um die Zeichnung zu wählen.
KESSELART_JE_FCT: dict[int, str] = geraete.KESSELARTEN


# Zweite Quelle: der Brennstoff, den die Anlage selbst meldet (`38/126`,
# `38/127`). Er ist eindeutig – ein PuroWIN kann Hackgut *oder* Pellets
# verbrennen, die Baureihe allein verrät es nicht.
BRENNSTOFF_ENTITAET = re.compile(r"(aktueller|gew(ä|ae)hlter) brennstoff", re.IGNORECASE)
BRENNSTOFF_ADRESSEN = frozenset({"38/126", "38/127"})
BRENNSTOFF_SCHLUESSEL = ("fuel_current", "fuel_selected")

# Der Wert gilt in jeder Sprache: In der Auswahl der Anlage steht nur 2 für Pellets.
BRENNSTOFF_PELLETS_WERT = 2

# Rückfall auf den Text, wenn keine Auswahltexte vorliegen; Wörter aus den
# Herstellertexten auf Deutsch, Englisch und Niederländisch.
BRENNSTOFF_ART: tuple[tuple[str, str], ...] = (
    (r"pellet", "pellets"),
    (r"hackgut|hackschnitzel|wood\s?chip|houtsnipper", "hackgut"),
    (r"scheitholz|st(ü|ue)ckholz|stueckholz", "scheitholz"),
)


# Dritte Quelle: die Geräteklasse (`geraete.KESSELART_JE_KLASSE`).

# Zuletzt das Modell der Baureihe, dann der Gerätename. Das Modell ist
# deutsch und fest; der Name folgt der Sprache und jeder Umbenennung, deshalb
# kennen die Muster auch die englischen und niederländischen Bezeichnungen.
NAME_ART: tuple[tuple[str, str], ...] = (
    (r"aerowin|w(ä|ae)rmepumpe|heat\s?pump|warmtepomp", "waermepumpe"),
    (r"purowin|hackgut|hackschnitzel|wood\s?chip|houtsnipper", "hackgut"),
    (r"biowin|pelletswin|vario\s?win|pelletskessel|\bpellet", "pellets"),
    (r"logwin|scheitholz|st(ü|ue)ckholz|holzvergaser|log\s?wood|houtvergasser", "scheitholz"),
    (r"gas|\b(ö|oe)l|\boil\b|\bolie|brennwert|therme", "gas_oel"),
)


def _ist_brennstoff(eintrag: dict[str, Any]) -> bool:
    """Ob der Eintrag den gemeldeten Brennstoff trägt: Adresse, Schlüssel, deutscher Name."""
    return (
        eintrag.get("adresse") in BRENNSTOFF_ADRESSEN
        or traegt(eintrag, BRENNSTOFF_SCHLUESSEL)
        or bool(BRENNSTOFF_ENTITAET.search(mustername(eintrag)))
    )


def _art_des_brennstoffs(eintrag: dict[str, Any]) -> str | None:
    """Art aus dem Auswahlwert, sonst aus dem angezeigten Text."""
    text = str(eintrag.get("text") or "")
    if not text:
        return None
    wert = next((w for w, t in (eintrag.get("optionen") or {}).items() if t == text), None)
    if wert is not None and eintrag.get("adresse") in BRENNSTOFF_ADRESSEN:
        return "pellets" if str(wert) == str(BRENNSTOFF_PELLETS_WERT) else "hackgut"
    return next((art for m, art in BRENNSTOFF_ART if re.search(m, text, re.IGNORECASE)), None)


def _art_aus_namen(*namen: object) -> str | None:
    """Erste Art, deren Muster in einem der Namen greift, in dieser Reihenfolge."""
    for name in namen:
        for muster, art in NAME_ART:
            if re.search(muster, str(name or ""), re.IGNORECASE):
                return art
    return None


def ist_waermepumpe_als_quelle(teil: dict[str, Any]) -> bool:
    """Ob eine angelegte Wärmequelle eine Wärmepumpe ist: nach ihrer Art, sonst nach dem Namen."""
    art = teil.get("art")
    if art == QUELLE_WAERMEPUMPE:
        return True
    return art == QUELLE_FREMD and _art_aus_namen(teil.get("name")) == "waermepumpe"


def kesselart_des_teils(teil: dict[str, Any]) -> str | None:
    """Art eines Wärmeerzeugers: Funktionstyp, Brennstoff, Geräteklasse, Modell, Name.

    ``None`` heißt „neutral zeichnen" – nicht raten. Wirkt nur auf die Zeichnung.
    """
    if ist_waermepumpe_als_quelle(teil):
        return "waermepumpe"
    if _art(teil.get("fct_type"), teil.get("klasse")) != "kessel":
        return None
    with contextlib.suppress(TypeError, ValueError):
        if art := KESSELART_JE_FCT.get(int(teil.get("fct_type"))):
            return art
    for eintrag in teil.get("entitaeten", []):
        if _ist_brennstoff(eintrag) and (art := _art_des_brennstoffs(eintrag)):
            return art
    if art := geraete.KESSELART_JE_KLASSE.get(str(teil.get("klasse") or "")):
        return art
    return _art_aus_namen(teil.get("modell"), teil.get("name"))


def _kesselart(teil: dict[str, Any]) -> str | None:
    """Die Wahl am Gerät, sonst die erkannte Art dieses Kessels."""
    wahl = teil.get("kesselart_wahl")
    return wahl if wahl and wahl != KESSELART_AUTO else kesselart_des_teils(teil)


def passt(name: str, muster: tuple[re.Pattern, ...]) -> bool:
    """Ob einer der Namensausdrücke greift."""
    return any(m.search(name) for m in muster)


def traegt(eintrag: dict, schluessel: tuple[str, ...]) -> bool:
    """Ob der Eintrag einen der gesuchten kanonischen Schlüssel trägt."""
    return bool(schluessel) and eintrag.get("schluessel") in schluessel


def treffer(
    entitaeten: list[dict[str, Any]], muster: tuple[re.Pattern, ...], *schluessel: str
) -> list[dict[str, Any]]:
    """Passende Einträge, die verlässlichsten zuerst.

    Die Adresse eines Datenpunkts ist eindeutig, sein Name nicht: Ein Einsteller
    der Serviceebene kann so heißen wie der Messwert, den er begrenzt. Wer über
    den Schlüssel passt, steht deshalb vorn.
    """
    ueber_schluessel = [e for e in entitaeten if traegt(e, schluessel)]
    ueber_namen = [
        e for e in entitaeten if not traegt(e, schluessel) and passt(mustername(e), muster)
    ]
    return ueber_schluessel + ueber_namen


def finde(entitaeten: list[dict[str, Any]], muster: str, *schluessel: str) -> dict[str, Any] | None:
    """Erste passende Entität; eine mit Wert hat Vorrang.

    Ein Wert ist keine Bedingung: Das Schaubild entsteht, während die Anlage
    noch eingelesen wird, und bliebe sonst leer.
    """
    gefunden = treffer(entitaeten, (re.compile(muster, re.IGNORECASE),), *schluessel)
    if not gefunden:
        return None
    return next((e for e in gefunden if e.get("hat_wert")), gefunden[0])


def _vorlagenart(teil: dict[str, Any], art: str) -> str:
    """Welche Wertevorlage ein Teil bekommt: die Wärmepumpe ihre eigene."""
    if art == "kessel" and kesselart_des_teils(teil) == "waermepumpe":
        return "waermepumpe"
    return art


def _werte_je_art(art: str, kesselwert: str | None) -> tuple[Wert, ...]:
    """Die Wertevorlage einer Art, mit dem gewählten zweiten Kesselwert."""
    vorlage = WERTE_JE_ART.get(art, ())
    if art != "kessel" or kesselwert != "brennkammer":
        return vorlage
    return (vorlage[0], (BRENNKAMMER_IST, "Brennkammer", ("combustion_chamber_temperature",)))


def _werte(
    entitaeten: list[dict[str, Any]], art: str, kesselwert: str | None = None
) -> list[dict[str, Any]]:
    """Die Messwerte eines Anlagenteils in der Reihenfolge des Schaubilds."""
    werte = []
    for muster, beschriftung, schluessel in _werte_je_art(art, kesselwert):
        if (treffer := finde(entitaeten, muster, *schluessel)) is not None:
            werte.append({"entity_id": treffer["entity_id"], "beschriftung": beschriftung})
    if art == "heizkreis" and not any(w["beschriftung"] == "Raum" for w in werte):
        werte += _raum_aus_klima(entitaeten)
    return werte


def _raum_aus_klima(entitaeten: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Die Raumtemperatur des Thermostats, wenn der Heizkreis keine eigene Entität dafür führt."""
    klima = next((e for e in entitaeten if e.get("bereich") == "climate"), None)
    if klima is None:
        return []
    return [{"entity_id": klima["entity_id"], "beschriftung": "Raum", "attribut": RAUM_AUS_KLIMA}]


def _pumpe(entitaeten: list[dict[str, Any]], art: str) -> str | None:
    """Die Pumpe eines Anlagenteils, sofern sie als Zustand gemeldet wird."""
    muster, schluessel = PUMPE_JE_ART.get(art, ("", ()))
    if not muster:
        return None
    treffer = finde(
        [e for e in entitaeten if e.get("bereich") in PUMPE_BEREICHE], muster, *schluessel
    )
    return treffer["entity_id"] if treffer else None


def _modulpumpe(teil: dict[str, Any], art: str, modulpumpe: bool) -> str | None:
    """Die Pumpe im Kasten eines Anlagenteils; im Nebengebäude lädt die der Primärsteuerung.

    Am Pumpen-/Relaismodul entscheidet die Option, ob eine angeschlossen ist, nicht der Datenpunkt.
    """
    if art == "pumpenmodul" and not modulpumpe:
        return None
    if art == "puffer" and (uebergabe := teil.get("uebergabepumpe")):
        return uebergabe["entity_id"]
    return _pumpe(teil["entitaeten"], teil.get("art") or art)


def _mischer(entitaeten: list[dict[str, Any]], art: str = "heizkreis") -> str | None:
    """Der Stellwert des Mischers in Prozent, sofern gemeldet.

    Die Anlage nennt den Datenpunkt `1/21` „Mischer"; die kuratierte Tabelle
    „Mischer Stellwert". Beide Schreibweisen zählen.
    """
    if art not in MISCHER_JE_ART:
        return None
    muster, schluessel = MISCHER_JE_ART[art]
    treffer = finde(
        [e for e in entitaeten if (e.get("unit") or "") == "%" or e.get("bereich") == "sensor"],
        muster,
        *schluessel,
    )
    return treffer["entity_id"] if treffer else None


# Woran ein Pumpen-/Relaismodul erkennen lässt, dass es eine Aufgabe hat: ein
# eigener **Messwert** oder eine der Funktionen aus Gruppe 29. Sollwerte zählen
# ausdrücklich nicht – „Solltemperatur ext. Wärmeanforderung" und
# „Digital-Sollwert WWK" meldet auch ein Modul, an dem nichts hängt. Deshalb
# sind alle Muster verankert: unverankert fischte
# `ext. wärmeanforderung` genau diesen Sollwert mit heraus.
MODUL_AUFGABE: tuple[tuple[str, tuple[str, ...]], ...] = (
    (r"^kesseltemperatur$", ("boiler_temperature",)),
    (r"^temperatur ist$", ()),
    (r"^ext\.? w(ä|ae)rmeanforderung$", ()),
    (r"^pumpensteuerung$", ()),
    (r"^relaisfunktion$", ()),
)


def modul_in_betrieb(entitaeten: list[dict[str, Any]]) -> bool:
    """Ob ein Pumpen-/Relaismodul an dieser Anlage überhaupt eine Aufgabe hat.

    Der ZSP ist ein Universalmodul: Es kann eine Pumpe regeln, eine externe
    Wärmeanforderung entgegennehmen oder einen Sammelalarm schalten – oder als
    Klemmenkasten dasitzen und nichts davon. Welche Aufgabe verdrahtet ist,
    sagt die Anlage nicht als Wert; sie sagt es dadurch, **welche Datenpunkte
    sie überhaupt beantwortet**. Fehlende beantwortet sie mit 404 bzw. 409, und
    die fliegen schon in `client._apply_metadata` heraus.

    Ein verdrahtetes Modul führt Kesseltemperatur (``0/7``), Pumpendrehzahl
    (``0/22``) oder externe Anforderung (``29/2``); ein unbenutztes meldet
    davon keinen einzigen, sondern nur Sollwerte und den Aktorentest. Ohne
    diese Unterscheidung stünde es im Schaubild als Kasten in der Leitung, durch
    den nichts fließt, mit Lampen, die nie angehen.
    """
    return _pumpe(entitaeten, "pumpenmodul") is not None or any(
        finde(entitaeten, muster, *schluessel) is not None for muster, schluessel in MODUL_AUFGABE
    )


# Bereiche, deren Zustand sich als Beschriftung im Bild lesen lässt.
WERT_BEREICHE = ("sensor", "number", "binary_sensor", "select")


def teil_kennung(teil: dict[str, Any]) -> str:
    """Stabile Kennung eines Anlagenteils für die Auswahl."""
    return str(teil.get("id") or teil.get("name") or "")


def waehlbare_werte(
    teile: list[dict[str, Any]],
    kesselwert: str | None = None,
    buch: Callable[[str], str] | None = None,
) -> list[dict[str, Any]]:
    """Je Anlagenteil die Werte, die zur Auswahl stehen, samt Vorgabe.

    Die Liste kommt aus der Erkennung, nicht aus einer gepflegten Tabelle – nur
    so trägt sie auch auf Baureihen, für die es hier kein Namensmuster gibt.
    """
    liste = []
    for teil in teile:
        art = _art(teil.get("fct_type"), teil.get("klasse"))
        fct = geraete.einordnung(teil.get("fct_type"), teil.get("klasse"))
        werte = [
            {
                "entity": e["entity_id"],
                "name": e.get("name") or e["entity_id"],
                "symbol": symbol_fuer_wert(e, fct),
            }
            for e in teil["entitaeten"]
            if e.get("bereich") in WERT_BEREICHE and e.get("kategorie") != "config"
        ]
        if not werte:
            continue
        vorgabe = _werte(teil["entitaeten"], _vorlagenart(teil, art), kesselwert)
        # Die Raumtemperatur vom Thermostat lässt sich abwählen wie jeder andere Wert.
        werte += [
            {
                "entity": w["entity_id"],
                "name": (buch or str)("Raumtemperatur"),
                "symbol": symbol_fuer_wert({"schluessel": "room_temperature"}),
                "attribut": w["attribut"],
            }
            for w in vorgabe
            if w.get("attribut")
        ]
        liste.append(
            {
                "id": teil_kennung(teil),
                "titel": teil.get("name") or "",
                "art": art,
                "symbol": symbol_je_fct(fct),
                "werte": sorted(werte, key=lambda w: w["name"]),
                "vorgabe": [w["entity_id"] for w in vorgabe],
            }
        )
    return liste


def _gewaehlte_werte(
    teil: dict[str, Any], art: str, kesselwert: str | None, gewaehlt: list[str]
) -> list[dict[str, Any]]:
    """Die gewählten Werte in ihrer Reihenfolge, mit bekannter Beschriftung.

    Was das Schaubild ohnehin kennt, behält seine Rolle (`oben`, `unten`); alles
    Übrige bekommt seinen Namen. Ohne die Rolle wüsste der Puffer nicht mehr,
    welcher Fühler oben sitzt.
    """
    bekannt = {
        w["entity_id"]: w for w in _werte(teil["entitaeten"], _vorlagenart(teil, art), kesselwert)
    }
    namen = {e["entity_id"]: e.get("name") or e["entity_id"] for e in teil["entitaeten"]}
    raum = _raum_statt_klima(teil["entitaeten"], bekannt)
    werte: list[dict[str, Any]] = []
    for entity in gewaehlt:
        wert = bekannt.get(entity) or raum.get(entity)
        if wert is None and entity in namen:
            wert = {"entity_id": entity, "beschriftung": namen[entity]}
        if wert is not None and wert not in werte:
            werte.append(wert)
    return werte


def _raum_statt_klima(
    entitaeten: list[dict[str, Any]], bekannt: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Wofür ein gewählter Thermostat steht: den Raumfühler, sonst sein Attribut.

    Gespeichert ist er, solange `0/1` Raumtemperatur Aktueller Wert aus war; sein
    Zustand („Heizen“) gehört nicht ins Bild.
    """
    fuehler = next((w for w in bekannt.values() if w["beschriftung"] == "Raum"), None)
    return {
        e["entity_id"]: fuehler
        or {"entity_id": e["entity_id"], "beschriftung": "Raum", "attribut": RAUM_AUS_KLIMA}
        for e in entitaeten
        if e.get("bereich") == "climate"
    }


def _quellentemperatur(teil: dict[str, Any]) -> list[dict[str, Any]]:
    """Die Temperaturen, die in den Optionen einer Wärmequelle gewählt sind."""
    if not teil.get("art"):
        return []
    namen = {"temperatur": QUELLENTEMPERATUR.get(teil["art"], "Temperatur"), **QUELLENLEITUNGEN}
    return [
        {"entity_id": teil[feld], "beschriftung": namen[feld], "quelle": feld}
        for feld in QUELLEN_TEMPERATUREN
        if teil.get(feld)
    ]


def _entitaet_wenn(
    bedingung: bool, entitaeten: list[dict[str, Any]], muster: str, *schluessel: str
) -> str | None:
    """Die Kennung der passenden Entität, sofern die Bedingung gilt."""
    if not bedingung:
        return None
    gefunden = finde(entitaeten, muster, *schluessel)
    return gefunden["entity_id"] if gefunden else None


def _an_adresse(teil: dict[str, Any], tabelle: dict[int, str]) -> dict[str, Any] | None:
    """Die Entität an der Adresse, die die Baureihe in `tabelle` nennt."""
    adresse = tabelle.get(teil.get("fct_type"))
    if adresse is None:
        return None
    return next((e for e in teil["entitaeten"] if e.get("adresse") == adresse), None)


def _bildart(teil: dict[str, Any]) -> str:
    """Art im Schaubild. Jede Wärmepumpe steht dort als Wärmeerzeuger, auch eine fremde."""
    if ist_waermepumpe_als_quelle(teil):
        return "kessel"
    # Eine Wärmequelle bringt ihre Bauart selbst mit; sie hat keinen Funktionstyp.
    return teil.get("art") or _art(teil.get("fct_type"), teil.get("klasse"))


def _fuehler(teil: dict[str, Any], art: str) -> dict[str, str]:
    """Beschriftung → Fühler, unabhängig davon, welche Werte im Bild stehen."""
    werte = _werte(teil["entitaeten"], _vorlagenart(teil, art)) + _quellentemperatur(teil)
    return {w["beschriftung"]: w["entity_id"] for w in reversed(werte)}


def _hauptmodul(
    teil: dict[str, Any],
    art: str,
    werte: list[dict[str, Any]],
    zeichnungen: dict[str, str] | None,
    modulpumpe: bool,
) -> dict[str, Any]:
    """Der Kasten eines Anlagenteils mit allem, woran Lampen und Flüsse hängen."""
    entitaeten = teil["entitaeten"]
    kennung = teil_kennung(teil)
    # Ein Solarkreis der Steuerung trägt dieselbe Bauart wie eine
    # angelegte Solaranlage. Nur die mitgebrachte Bauart trennt beide.
    ist_quelle = bool(teil.get("art"))
    return {
        "kennung": kennung,
        "zeichnung": (zeichnungen or {}).get(kennung),
        "titel": teil["name"],
        "art": art,
        # Jeder Kessel trägt seine eigene Zeichnung, auch zwei an einer Steuerung.
        "kesselart": _kesselart(teil) if art == "kessel" else None,
        # Die gewählte Kesselart ändert nur die Zeichnung, die erkannte sagt, was hier heizt.
        "waermepumpe": _vorlagenart(teil, art) == "waermepumpe",
        "werte": werte,
        "fuehler": _fuehler(teil, art),
        "pumpe": _modulpumpe(teil, art, modulpumpe),
        # Die Wärmelieferung tritt bei einer Quelle an die Stelle der
        # Pumpe: An ihr hängen Lampe und Fluss.
        "lieferung": _entitaet_wenn(ist_quelle, entitaeten, LIEFERUNG, "heat_delivery"),
        # Ob die Quelle ein Laufrad bekommt, sagt ihre Einstellung:
        # Eine Solaranlage hat eine Pumpe, ein Heizstab nicht.
        "quellenpumpe": ist_quelle and bool(teil.get("quellenpumpe")),
        "quelle": ist_quelle,
        "mischer": _mischer(entitaeten, art),
        # Die Temperatur, die tatsächlich in den Heizkörper geht.
        # Nicht der Sollwert: Der steht auch dann auf 45 °C, wenn
        # der Kreis abgeschaltet ist und der Körper kalt hängt.
        "vorlauf": _entitaet_wenn(art == "heizkreis", entitaeten, VORLAUF_IST, "flow_temperature"),
        "mitte": _entitaet_wenn(art == "puffer", entitaeten, PUFFER_MITTE, "buffer_middle"),
        "beladegrad": _entitaet_wenn(art == "puffer", entitaeten, BELADEGRAD),
        # Für Auswertungen, die über die angezeigten Werte
        # hinausgehen – etwa die Lampen des Pumpen-/Relaismoduls.
        "entitaeten": entitaeten,
        # Für das Glutbett, unabhängig davon, welcher Wert im Bild
        # steht: Leistung zuerst, Brennkammertemperatur als Ersatz.
        # Die Wärmepumpe meldet ihre Leistung als „Aktuelle Leistung“.
        "leistung": _entitaet_wenn(art == "kessel", entitaeten, KESSELLEISTUNG_IST, "boiler_power")
        or _entitaet_wenn(art == "kessel", entitaeten, WP_LEISTUNG_IST),
        "brennkammer": _entitaet_wenn(
            art == "kessel", entitaeten, BRENNKAMMER_IST, "combustion_chamber_temperature"
        ),
        # Füllstand des Vorratsbehälters: in Stufen (PuroWIN) oder in Prozent (BioWIN).
        "behaelter": _an_adresse(teil, geraete.BEHAELTER) if art == "kessel" else None,
        "fuellgrad": _an_adresse(teil, geraete.FUELLGRAD) if art == "kessel" else None,
        "ohne_behaelter": bool(teil.get("ohne_behaelter")),
    }


def _angehaengt(
    teil: dict[str, Any], art: str, zeichnungen: dict[str, str] | None
) -> dict[str, Any] | None:
    """Warmwasser oder Zirkulation, die als Datenpunkte an einem Kreis hängen."""
    werte = _werte(teil["entitaeten"], art)
    if not werte:
        return None
    kennung = f"{teil_kennung(teil)}-{art}"
    return {
        "kennung": kennung,
        "zeichnung": (zeichnungen or {}).get(kennung),
        "titel": "Warmwasser" if art == "wasser" else "Zirkulation",
        "art": art,
        "werte": werte,
        "pumpe": _pumpe(teil["entitaeten"], art),
    }


def _nebenmodule(
    teil: dict[str, Any], art: str, zeichnungen: dict[str, str] | None
) -> list[dict[str, Any]]:
    """Was an einem Kreis hängt und als eigener Anlagenteil dahinter steht."""
    neben = []
    # Hängt an diesem Kreis eine Warmwasserbereitung, wird sie als eigener
    # Anlagenteil dahinter gezeichnet.
    if art == "heizkreis" and finde(teil["entitaeten"], WARMWASSER_IST, "dhw_temperature"):
        neben.append(_angehaengt(teil, "wasser", zeichnungen))
    # Auch an einer eigenständigen Warmwasserfunktion (fctType 2) hängt die
    # Zirkulation als Datenpunkt, nicht als eigene Funktion.
    if art in ("heizkreis", "wasser") and finde(
        teil["entitaeten"], ZIRKULATION_IST, "dhw_circulation_temperature"
    ):
        neben.append(_angehaengt(teil, "zirkulation", zeichnungen))
    return [modul for modul in neben if modul]


def zeichenbare_module(
    teile: list[dict[str, Any]],
    kesselwert: str | None = None,
    auswahl: dict[str, list[str]] | None = None,
    teile_aus: list[str] | tuple[str, ...] = (),
    zeichnungen: dict[str, str] | None = None,
    modulpumpe: bool = False,
) -> list[dict[str, Any]]:
    """Anlagenteile, die sich zeichnen lassen, mit ihren Werten.

    Warmwasser bekommt einen eigenen Kasten, obwohl seine Datenpunkte am
    Heizkreis hängen – auf dem Display der Anlage steht es genauso.
    """
    module: list[dict[str, Any]] = []
    for teil in teile:
        art = _bildart(teil)
        kennung = teil_kennung(teil)
        if kennung in set(teile_aus or ()):
            continue
        gewaehlt = (auswahl or {}).get(kennung)
        werte = (
            _gewaehlte_werte(teil, art, kesselwert, gewaehlt)
            if gewaehlt is not None
            else _werte(teil["entitaeten"], _vorlagenart(teil, art), kesselwert)
        ) + _quellentemperatur(teil)
        # Das Pumpen-/Relaismodul wird auch ohne Messwert gezeichnet: Seine
        # Kesseltemperatur misst bei einer Fernwärmeübergabe den Speicher auf
        # der anderen Seite – im Schaubild sagt die Zahl nichts. Dass das Modul
        # in der Leitung sitzt, muss man trotzdem sehen; seinen Zustand zeigen
        # die Lampen. Ein Modul ohne Aufgabe bleibt aber draußen, siehe
        # `modul_in_betrieb`.
        if art == "pumpenmodul" and not modul_in_betrieb(teil["entitaeten"]):
            continue
        # Eine Wärmequelle wird auch ohne Messwert gezeichnet: Dass sie in der
        # Anlage steht, ist die Aussage; ob sie liefert, sagt ihre Lampe.
        if werte or art in OHNE_MESSWERT_GEZEICHNET or teil.get("art"):
            module.append(_hauptmodul(teil, art, werte, zeichnungen, modulpumpe))
        module.extend(_nebenmodule(teil, art, zeichnungen))
    return module
