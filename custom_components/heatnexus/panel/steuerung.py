"""Der Reiter „Steuerung" und die Bedienung, die er mit der Übersicht teilt."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection
import contextlib
import re
from typing import Any

from ..const import PROGRAMMART, PROGRAMMGRENZEN
from ..dashboard.anlagen import trifft
from ..dashboard.muster import (
    namensmuster,
    rueckfrage,
)
from ..geraete import heizkreis
from ..helpers import mustername
from ..schema import passt as _passt
from .hilfe import HILFE_KARTEN, hilfe_zu
from .muster import (
    BEHAGLICHKEIT,
    BETRIEBSART,
    BETRIEBSART_KESSEL,
    BETRIEBSART_URLAUB,
    BETRIEBSWAHL,
    BETRIEBSWAHL_STANDBY,
    BETRIEBSWAHL_STANDBY_WERT,
    BETRIEBSWAHL_WW,
    BETRIEBSWAHL_WW_WERT,
    BETRIEBSWAHL_ZURUECK,
    EINMALLADUNG,
    EINMALLADUNG_TEMPERATUR,
    HEIZPROGRAMM,
    KAMINKEHRER,
    KAMINKEHRER_BEENDEN,
    KAMINKEHRER_LAUFZEIT,
    KAMINKEHRER_LEISTUNG,
    KESSEL_BEDIENUNG,
    LAGERRAUM_ANFORDERN,
    LAGERRAUM_BEENDEN,
    LAGERRAUM_ZEILEN,
    ROTE_RUECKFRAGE,
    SILENTMODE,
    SILENTMODE_FAKTOR,
    SILENTMODE_PROGRAMM,
    UEBERSTEUERUNG_DAUER,
    UEBERSTEUERUNG_TEMPERATUR,
    WARMWASSER,
    WARMWASSER_ABSTAND,
    WARMWASSER_GESPERRT_ART,
    WARMWASSER_GESPERRT_WAHL,
    WARMWASSER_HYSTERESE,
    WARMWASSER_HYSTERESE_MUSTER,
    WARMWASSER_IST,
    WARMWASSER_IST_KENNWERT,
    WARMWASSER_KREIS,
    WARMWASSER_LADEPUMPE,
    WARMWASSER_LAEDT,
    WARMWASSER_LAEDT_WERTE,
    WARMWASSER_MAX,
    WARMWASSER_NICHT_GESPERRT_ART,
    WARMWASSER_SCHLUESSEL,
    WARMWASSER_SOLL,
    WARMWASSERPROGRAMM,
    ZEITPROGRAMM,
)
from .programme import HEIZPROGRAMM_ADRESSEN, WW_PROGRAMM_ADRESSE, heizkreis_wirkung
from .suche import eintrag_suchen, erster, kennung_suchen


def bereitet_warmwasser(entitaeten: list[dict[str, Any]]) -> bool:
    """Prüfen, ob diese Anlage überhaupt Warmwasser bereitet.

    Zwei Belege lässt die Anlage zu: eine gemessene Warmwassertemperatur oder
    einen gemeldeten Warmwasserkreis ungleich null. Solange der Vollabzug noch
    läuft, hat der Istwert womöglich noch keinen Wert – vorhanden sein reicht
    deshalb, ein Wert ist nicht nötig.
    """
    for eintrag in entitaeten:
        if trifft(eintrag, WARMWASSER_IST, "dhw_temperature"):
            return True
        if trifft(eintrag, WARMWASSER_KREIS, "dhw_circuit") and (eintrag.get("wert") or 0) != 0:
            return True
    return False


def anlagenteil_bei_gleichem_titel(zeilen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Den Anlagenteil nur dort lassen, wo derselbe Titel mehrfach vorkommt."""
    titel = Counter(zeile["titel"] for zeile in zeilen)
    for zeile in zeilen:
        if titel[zeile["titel"]] == 1:
            del zeile["anlagenteil"]
    return zeilen


def _mit_geraetenamen(paare: list[tuple[dict[str, Any], dict[str, Any]]]) -> list[dict[str, Any]]:
    """Den Karten gleicher Art den Namen ihres Geräts geben; gleiche Namen bekommen eine Nummer."""
    if len(paare) > 1:
        namen = Counter(teil["name"] for teil, _ in paare)
        nummern: Counter[str] = Counter()
        for teil, karte in paare:
            name = teil["name"]
            nummern[name] += 1
            karte["anlagenteil"] = f"{name} {nummern[name]}" if namen[name] > 1 else name
    return [karte for _, karte in paare]


def warmwasser_zeilen(
    teile: list[dict[str, Any]], im_status: Collection[str] = ()
) -> list[dict[str, str]]:
    """Zeilen der Warmwasserkarte – leer, wo es kein Warmwasser gibt.

    `im_status` sind Entitäten, die schon im Block eines Erzeugers stehen.
    """
    if not bereitet_warmwasser([e for teil in teile for e in teil["entitaeten"]]):
        return []
    paare = [
        (teil, {"entity": e["entity_id"], "titel": e["name"], "anlagenteil": teil["name"]})
        for teil in teile
        for e in teil["entitaeten"]
        if e["kategorie"] is None
        and e["bereich"] != "climate"
        and not e.get("abgeleitet")
        and trifft(e, WARMWASSER, *WARMWASSER_SCHLUESSEL)
    ]
    # Erst benennen, dann kürzen: Der Name eines Speichers hängt nicht davon ab, welche Zeilen passen.
    anlagenteil_bei_gleichem_titel([zeile for _, zeile in paare])
    # Teile ohne eigenen Speicher, etwa Zähler der Wärmepumpe, teilen sich eine Grenze.
    kreise = {id(teil) for teil in teile if bereitet_warmwasser(teil["entitaeten"])}
    belegt: Counter[int | None] = Counter()
    zeilen = []
    for teil, zeile in paare:
        if zeile["entity"] in im_status:
            continue
        kreis = id(teil) if id(teil) in kreise else None
        belegt[kreis] += 1
        if belegt[kreis] <= WARMWASSER_MAX:
            zeilen.append(zeile)
    return zeilen


def _ladeschwelle(entitaeten: list[dict[str, Any]]) -> dict[str, Any]:
    """Ab wann die Anlage eine Einmalladung überhaupt annimmt.

    Drei Werte, und der mittlere ist leicht zu verwechseln:

    * **Ist** – die gemessene Warmwassertemperatur.
    * **Soll** – die Temperatur, auf die die *Einmalladung* lädt (``5/51``).
      **Nicht** der gewöhnliche Warmwasser-Sollwert (``1/4``): Der liegt
      niedriger, und die Taste verweigerte damit Ladungen, die die Anlage
      klaglos ausgeführt hätte. Der Abstand sah dann nach der Hysterese aus,
      war aber die Differenz der beiden Sollwerte.
    * **Abstand** – „Hysterese EIN". Die Anleitung nennt 5 K als Werkswert bei
      einem Bereich von 1 bis 20 K; meldet die Anlage den Parameter (``5/0``,
      Serviceebene), gilt ihr eigener Wert.
    """
    ist = erster(entitaeten, WARMWASSER_IST_KENNWERT, "dhw_temperature")
    soll = kennung_suchen(
        entitaeten, EINMALLADUNG_TEMPERATUR, ("number", "sensor")
    ) or kennung_suchen(entitaeten, WARMWASSER_SOLL, ("number", "sensor"), "dhw_temperature_target")
    abstand = WARMWASSER_ABSTAND
    if (hysterese := erster(entitaeten, WARMWASSER_HYSTERESE)) is not None:
        with contextlib.suppress(TypeError, ValueError):
            if (gemeldet := hysterese.get("wert")) is not None:
                abstand = float(gemeldet)
    return {
        "ist": ist["entity_id"] if ist else None,
        "soll": soll,
        "abstand": abstand,
        # Im Browser gilt der aktuelle Zustand; `abstand` ist nur der Rückfall.
        "abstand_entity": hysterese["entity_id"] if hysterese else None,
    }


def _optionstexte(eintrag: dict[str, Any] | None, *werte: int) -> list[str]:
    """Die Texte, die eine Entität für diese Werte anzeigt, soweit bekannt."""
    optionen = (eintrag or {}).get("optionen") or {}
    texte = (optionen.get(w) or optionen.get(str(w)) for w in werte)
    return [t for t in texte if t]


def _wahlmuster(eintrag: dict[str, Any] | None, wert: int, muster: str) -> str:
    """Muster für einen Eintrag der Betriebswahl: sein Text, das deutsche Wort als Rückfall."""
    texte = [f"^{re.escape(t)}$" for t in _optionstexte(eintrag, wert)]
    return "|".join([*texte, muster])


# Funktionstypen, die laut Herstellerdaten `2/16` „Freigabe starten" führen.
WW_FREIGABE_TYPEN = (2, 14)
# Betriebswahl des Warmwassermoduls: Standby oder Automatik.
WW_BETRIEBSWAHL = "58/38"
WW_BETRIEBSWAHL_STANDBY_WERT = 1


def ww_ausloeser(teil: dict[str, Any]) -> dict[str, Any] | None:
    """Der Auslöser der Einmalladung: am Namen, sonst an der Adresse `2/16`."""
    treffer = eintrag_suchen(teil["entitaeten"], EINMALLADUNG, ("switch", "button"))
    if treffer is None and teil.get("fct_type") in WW_FREIGABE_TYPEN:
        treffer = next(
            (
                e
                for e in teil["entitaeten"]
                if e.get("adresse") == "2/16" and e["bereich"] in ("switch", "select")
            ),
            None,
        )
    return treffer


def _ww_ladetemperatur(entitaeten: list[dict[str, Any]], fct_type: Any) -> str | None:
    """Die Temperatur der Einmalladung: am Namen, sonst an der Adresse `5/51`."""
    if kennung := kennung_suchen(entitaeten, EINMALLADUNG_TEMPERATUR, ("number",)):
        return kennung
    if fct_type not in WW_FREIGABE_TYPEN:
        return None
    treffer = next(
        (e for e in entitaeten if e.get("adresse") == "5/51" and e["bereich"] == "number"), None
    )
    return treffer["entity_id"] if treffer else None


def warmwasser_rueckfrage(entitaeten: list[dict[str, Any]], fct_type: Any) -> dict[str, Any]:
    """Vor dem Laden fragt die Taste nach; die Ladetemperatur steht vorbelegt im selben Dialog."""
    return {
        "frage": "Warmwasser jetzt einmal laden?",
        "laden_temperatur": _ww_ladetemperatur(entitaeten, fct_type),
    }


def rueckfrage_zu(name: str) -> dict[str, Any]:
    """Der Rückfragetext und, wo ein Eingriff rot bestätigt wird, die Art der Taste."""
    art = {"frage_art": "verwerfen"} if _passt(name, ROTE_RUECKFRAGE) else {}
    return {"frage": rueckfrage(name), **art}


def ausloeser_optionen(ausloeser: dict[str, Any] | None) -> dict[str, Any]:
    """Bei einer Auswahl Nein/Ja die Texte für Starten und Beenden."""
    if not ausloeser or ausloeser["bereich"] != "select":
        return {}
    ja, nein = _optionstexte(ausloeser, 1), _optionstexte(ausloeser, 0)
    return {"ein_option": ja[0], "aus_option": nein[0]} if ja and nein else {}


def warmwasser_bedienung(alle: list[dict[str, Any]], kreis: list[dict[str, Any]]) -> dict[str, Any]:
    """Alles, was die Taste „Warmwasser laden" über die Anlage wissen muss.

    **Eine Beschreibung für beide Tasten.** Übersicht und Steuerung bauen ihre
    Taste aus denselben Angaben. Zwei getrennte Fassungen hießen: Ladeschwelle,
    Betriebswahl oder Abbruch fehlen in einer davon, und dieselbe Ladung ließe
    sich in der einen Ansicht beenden und in der anderen nicht.

    Die Anlage trennt dabei dreierlei:

    * ``2/16`` „Freigabe starten" – Nein/Ja. Er bleibt auf Ja, solange die
      Ladung läuft, auch wenn eine Vorgabe auf Zeit die Betriebsart belegt.
    * ``3/50`` „Betriebswahl" – die dauerhafte Wahl.
    * ``2/9``  „Betriebsart" – was gerade läuft. Dort steht „Warmwasser
      Einmalladung", und dort steht auch „Urlaubsprogramm".
    """
    # Zustand nur aus dem Teil des Auslösers: Kessel und Puffer führen eine eigene „Betriebsart".
    art = eintrag_suchen(kreis, BETRIEBSART, ("sensor",), "operating_mode")
    wahl = eintrag_suchen(kreis, BETRIEBSWAHL, ("select",), "mode_selection")
    laedt = _optionstexte(art, *WARMWASSER_LAEDT_WERTE)
    return {
        "zustand_an": art["entity_id"] if art else None,
        "zustand_wenn": [*laedt, *(t for t in WARMWASSER_LAEDT if t not in laedt)],
        # Rückfall für Kreise ohne Betriebsart und ohne Schalter `2/16`. Die
        # Pumpe läuft auch bei einer Ladung nach Programm, ist also nur dort
        # ein Beleg, wo sonst nichts die Einmalladung meldet.
        "zustand_pumpe": kennung_suchen(
            kreis, WARMWASSER_LADEPUMPE, ("binary_sensor",), "dhw_charge_pump"
        ),
        # Die Betriebswahl gehört zur Ladung dazu: Auf Standby ist der Kreis
        # abgeschaltet und nimmt den Auftrag nicht an, im Urlaubsprogramm
        # ebenso wenig. Nur dann wird auf WW-Betrieb umgeschaltet – und
        # hinterher genau auf den Wert zurück, der vorher stand.
        "betriebswahl": wahl["entity_id"] if wahl else None,
        "betriebswahl_aus": _wahlmuster(wahl, BETRIEBSWAHL_STANDBY_WERT, BETRIEBSWAHL_STANDBY),
        "betriebswahl_ww": _wahlmuster(wahl, BETRIEBSWAHL_WW_WERT, BETRIEBSWAHL_WW),
        "betriebswahl_zurueck": BETRIEBSWAHL_ZURUECK,
        # „Urlaubsprogramm" ist kein Eintrag der Betriebswahl (3/50 kennt ihn
        # nicht), sondern ein Zustand der Betriebsart. Erkennbar ist er nur
        # dort – deshalb ein eigenes Muster statt eines weiteren
        # Betriebswahl-Eintrags.
        "zustand_urlaub": BETRIEBSART_URLAUB,
        "titel_abbrechen": "Warmwasser laden abbrechen",
        **_ladeschwelle(
            kreis if erster(kreis, WARMWASSER_IST_KENNWERT, "dhw_temperature") else alle
        ),
    }


# Werte der Betriebsart `2/59`, solange der Eingriff läuft; der Text dient als Rückfall.
# Während der Befüllung steht dort 14 (direkt) oder 15 (Saug).
KAMINKEHRER_WERTE, KAMINKEHRER_TEXT = (9,), "Kaminkehrerfunktion"
BEFUELLEN_WERTE, BEFUELLEN_TEXT = (14, 15), "Lagerraum befüllen"


def eingriff_bedienung(
    entitaeten: list[dict[str, Any]], beenden: tuple, werte: tuple[int, ...], text: str
) -> dict[str, Any]:
    """Die Taste, die einen Eingriff beendet, und woran die Kachel erkennt, dass er läuft."""
    taste = kennung_suchen(entitaeten, beenden, ("button",))
    art = next(
        (
            e
            for e in entitaeten
            if e["bereich"] == "sensor" and e.get("adresse") == BETRIEBSART_KESSEL
        ),
        None,
    )
    if taste is None or art is None:
        return {}
    texte = list(dict.fromkeys(_optionstexte(art, *werte)))
    return {
        "abbrechen": taste,
        "zustand_an": art["entity_id"],
        "zustand_wenn": [*texte, *([text] if text not in texte else [])],
    }


def kaminkehrer_bedienung(entitaeten: list[dict[str, Any]]) -> dict[str, Any]:
    """Die Leistung, mit der die Kaminkehrerfunktion fährt.

    Sie wird vor dem Auslösen abgefragt: Die Abgasmessung gilt für genau
    diesen Wert, und nachträglich verstellen hieße neu messen.
    """
    # Solange die Messung läuft, beendet ein Druck sie. Ohne die zweite
    # Beschriftung steht auf der Kachel weiter „Kaminkehrer".
    bedienung: dict[str, Any] = {
        "titel_abbrechen": "Kaminkehrer beenden",
        "frage_abbrechen": (
            "Der Kessel kehrt in den normalen Betrieb zurück. "
            "Eine laufende Abgasmessung gilt danach nicht mehr."
        ),
    }
    bedienung.update(
        eingriff_bedienung(entitaeten, KAMINKEHRER_BEENDEN, KAMINKEHRER_WERTE, KAMINKEHRER_TEXT)
    )
    if leistung := kennung_suchen(entitaeten, KAMINKEHRER_LEISTUNG, ("number",)):
        bedienung["leistung"] = leistung
    # Die Laufzeit steht nur dann als Feld im Dialog, wenn die Anlage sie
    # schreiben lässt; sonst demotiert die Erkennung sie zum Sensor.
    if laufzeit := kennung_suchen(entitaeten, KAMINKEHRER_LAUFZEIT, ("number",)):
        bedienung["laufzeit"] = laufzeit
    return bedienung


def _heizprogramme(teil: dict[str, Any]) -> dict[str, Any]:
    """Die Heizprogramme eines Kreises samt der Betriebswahl, bei der jedes gilt.

    Warmwasser- und Zirkulationsprogramme hängen am selben Kreis und zählen hier nicht.
    """
    sensoren = [e for e in teil["entitaeten"] if e["bereich"] == "sensor"]
    je_adresse = {e.get("adresse"): e for e in sensoren}
    programme = [je_adresse[a] for a in HEIZPROGRAMM_ADRESSEN if a in je_adresse]
    erstes = programme[0] if programme else eintrag_suchen(sensoren, HEIZPROGRAMM)
    return {
        "programm": erstes["entity_id"] if erstes else None,
        "programme": [
            {"entity": e["entity_id"], "wirkung": wirkung}
            for e in programme
            if (wirkung := heizkreis_wirkung(e, teil)) is not None
        ],
    }


def _warmwasser_programm(kreis: list[dict[str, Any]]) -> str | None:
    """Das Warmwasserprogramm `5/61`; die Zirkulationsprogramme tragen dasselbe Kürzel im Namen."""
    treffer = next(
        (e for e in kreis if e["bereich"] == "sensor" and e.get("adresse") == WW_PROGRAMM_ADRESSE),
        None,
    ) or eintrag_suchen(kreis, WARMWASSERPROGRAMM, ("sensor",))
    return treffer["entity_id"] if treffer else None


def _heizkreis_karte(teil: dict[str, Any], thermostat: dict[str, Any]) -> dict[str, Any]:
    """Die Bedienkarte eines Heizkreises."""
    entitaeten = teil["entitaeten"]
    vorlauf = erster(entitaeten, r"vorlauftemperatur ist", "flow_temperature")
    wahl = eintrag_suchen(entitaeten, BETRIEBSWAHL, ("select",), "mode_selection")
    dauerhaft = eintrag_suchen(entitaeten, BEHAGLICHKEIT, ("number",), "comfort_offset")
    return {
        # Die Gerätekennung überlebt eine erneute Erkennung und ist damit der
        # einzige Anker, an dem eine selbst gewählte Anordnung diese Karte
        # wiedererkennt.
        "id": teil["id"],
        "entity": thermostat["entity_id"],
        "titel": teil["name"],
        "betriebswahl": wahl["entity_id"] if wahl else None,
        "betriebswahl_hilfe": hilfe_zu(wahl) if wahl else "",
        "dauerhaft": dauerhaft["entity_id"] if dauerhaft else None,
        "dauerhaft_hilfe": hilfe_zu(dauerhaft) if dauerhaft else "",
        **_heizprogramme(teil),
        # Eco und Comfort schreiben dieselbe befristete Übersteuerung wie das
        # Bediengerät: Temperatur (3/4) und Dauer (2/10). Ob sie Eco oder Comfort
        # heißt, folgt daraus, ob sie unter oder über dem Programmsollwert liegt.
        "uebersteuerung_temperatur": kennung_suchen(
            entitaeten, UEBERSTEUERUNG_TEMPERATUR, ("number",)
        ),
        "uebersteuerung_dauer": kennung_suchen(entitaeten, UEBERSTEUERUNG_DAUER, ("number",)),
        "vorlauf": vorlauf["entity_id"] if vorlauf else None,
    }


def _heizkreise(anlage: dict[str, Any]) -> list[dict[str, Any]]:
    """Die Bedienkarten aller Heizkreise, das sind die Anlagenteile mit Thermostat."""
    karten = []
    for teil in anlage["teile"]:
        thermostat = next((e for e in teil["entitaeten"] if e["bereich"] == "climate"), None)
        if thermostat is not None:
            karten.append(_heizkreis_karte(teil, thermostat))
    return karten


def _warmwasser_kreis(anlage: dict[str, Any], alle: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Die Entitäten des Kreises, an dem das Warmwasser hängt.

    Seine Betriebswahl ist die, die für die Ladung umgeschaltet und hinterher
    wiederhergestellt wird.
    """
    return next(
        (
            teil["entitaeten"]
            for teil in anlage["teile"]
            if erster(teil["entitaeten"], WARMWASSER_IST_KENNWERT, "dhw_temperature") is not None
        ),
        alle,
    )


def warmwasser_sperre(teil: dict[str, Any] | None) -> dict[str, Any] | None:
    """Woran das Panel erkennt, dass die Betriebswahl die Warmwasserladung sperrt.

    Nur für Heizkreismodule: AeroWIN EVO und Infinity PLUS führen das Warmwasser mit eigener Betriebswahl.
    """
    if not teil or teil.get("fct_type") != heizkreis.FCT_TYPE:
        return None
    if teil.get("klasse") in heizkreis.MODELLE_JE_KLASSE:
        return None
    entitaeten = teil["entitaeten"]
    ist = erster(entitaeten, WARMWASSER_IST_KENNWERT, "dhw_temperature")
    wahl = eintrag_suchen(entitaeten, BETRIEBSWAHL, ("select",), "mode_selection")
    art = eintrag_suchen(entitaeten, BETRIEBSART, ("sensor",), "operating_mode")
    if ist is None or (wahl is None and art is None):
        return None
    return {
        "ist": ist["entity_id"],
        "wahl": wahl["entity_id"] if wahl else None,
        "wahl_gesperrt": _optionstexte(wahl, *WARMWASSER_GESPERRT_WAHL),
        "art": art["entity_id"] if art else None,
        "art_gesperrt": _optionstexte(art, *WARMWASSER_GESPERRT_ART),
        "art_offen": _optionstexte(art, *WARMWASSER_NICHT_GESPERRT_ART),
    }


def ladeteil(anlage: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Der Teil mit dem Auslöser der Ladung; führen mehrere `2/16`, zählt der mit Istwert.

    Steuerung und Schnellzugriff laden über diesen einen Teil.
    """
    kandidaten = [
        (teil, ausloeser)
        for teil in anlage["teile"]
        if (ausloeser := ww_ausloeser(teil)) is not None
    ]
    mit_ist = (
        kandidat
        for kandidat in kandidaten
        if erster(kandidat[0]["entitaeten"], WARMWASSER_IST_KENNWERT, "dhw_temperature") is not None
    )
    return next(mit_ist, kandidaten[0] if kandidaten else (None, None))


def _warmwasser_taste(
    ausloeser: dict[str, Any],
    alle: list[dict[str, Any]],
    kreis: list[dict[str, Any]],
    fct_type: Any,
) -> dict[str, Any]:
    """Dieselbe Taste wie in der Übersicht.

    Beschreibung, Ladeschwelle und Abbruch kommen aus einer Quelle; die Ansicht
    baut daraus nur noch die Schaltfläche.
    """
    return {
        "entity": ausloeser["entity_id"],
        "titel": "Warmwasser laden",
        "symbol": "mdi:water-boiler",
        "hilfe": hilfe_zu(ausloeser, "Einmalladung"),
        **warmwasser_rueckfrage(kreis, fct_type),
        **warmwasser_bedienung(alle, kreis),
        **ausloeser_optionen(ausloeser),
    }


def _eigene_ww_betriebswahl(entitaeten: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Nur ein eigenes Warmwassermodul führt `58/38`; sonst gilt die Betriebswahl des Heizkreises."""
    return next(
        (e for e in entitaeten if e["bereich"] == "select" and e.get("adresse") == WW_BETRIEBSWAHL),
        None,
    )


def _warmwasser_geraete(anlage: dict[str, Any]) -> list[dict[str, Any]]:
    """Die Teile mit eigenem Warmwasser: ein Istwert und dazu Auslöser oder Betriebswahl.

    Heizkreise ohne Speicher führen den Auslöser auch, aber keinen Istwert.
    """
    return [
        teil
        for teil in anlage["teile"]
        if erster(teil["entitaeten"], WARMWASSER_IST_KENNWERT, "dhw_temperature") is not None
        and (ww_ausloeser(teil) or _eigene_ww_betriebswahl(teil["entitaeten"])) is not None
    ]


def _warmwasser_karten(anlage: dict[str, Any], alle: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Je Gerät mit eigenem Warmwasser eine Karte; ohne Warmwasserbereitung keine.

    Vorn steht der Teil, über den auch der Schnellzugriff lädt.
    """
    if not bereitet_warmwasser(alle):
        return []
    # Die Ladung gehört zum Teil, der ihren Auslöser führt; dort stehen Betriebsart und Pumpe.
    ww_teil, ausloeser = ladeteil(anlage)
    kreis = _warmwasser_kreis(anlage, alle) if ww_teil is None else ww_teil["entitaeten"]
    geraete = _warmwasser_geraete(anlage)
    # Bei mehreren Geräten zeigt jede Karte nur eigene Werte.
    eigene = len(geraete) > 1 and any(teil["entitaeten"] is kreis for teil in geraete)
    erste = _warmwasser_karte(ww_teil, ausloeser, kreis, kreis if eigene else alle)
    if len(geraete) < 2:
        return [erste]
    # Das Gerät, dessen Istwert die erste Karte zeigt, bekommt keine zweite.
    gezeigt = next(
        (
            teil
            for teil in anlage["teile"]
            if any(e["entity_id"] == erste["ist"] for e in teil["entitaeten"])
        ),
        geraete[0],
    )
    paare = [(gezeigt, erste)]
    for teil in geraete:
        if teil is not gezeigt:
            entitaeten = teil["entitaeten"]
            karte = _warmwasser_karte(teil, ww_ausloeser(teil), entitaeten, entitaeten)
            paare.append((teil, {"id": teil["id"], **karte}))
    return _mit_geraetenamen(paare)


def _warmwasser_karte(
    ww_teil: dict[str, Any] | None,
    ausloeser: dict[str, Any] | None,
    kreis: list[dict[str, Any]],
    alle: list[dict[str, Any]],
) -> dict[str, Any]:
    """Die Bedienkarte eines Warmwassers; `alle` springt ein, wo der Kreis einen Wert nicht führt."""
    laden = ausloeser["entity_id"] if ausloeser else None
    wahl = _eigene_ww_betriebswahl(kreis)
    # Auch ein Kreis ohne Speicher meldet einen Sollwert; der Kreis mit der Ladung geht vor.
    muster = r"\bww[- ]temperatur aktueller|\bwarmwasser ist"
    ist = erster(kreis, muster, "dhw_temperature") or erster(alle, muster, "dhw_temperature")
    return {
        "ist": ist["entity_id"] if ist else None,
        "soll": kennung_suchen(kreis, WARMWASSER_SOLL) or kennung_suchen(alle, WARMWASSER_SOLL),
        "laden": laden,
        # Die Temperatur der Einmalladung ist an der Anlage Teil derselben
        # Bedienung; ohne sie lädt man auf einen Wert, den man nicht sieht.
        "laden_temperatur": _ww_ladetemperatur(kreis, (ww_teil or {}).get("fct_type")),
        # Die Einschalthysterese entscheidet mit, ob ein Ladeauftrag angenommen
        # wird – deshalb gehört sie neben die Taste und nicht in die Serviceebene.
        "hysterese": kennung_suchen(kreis, WARMWASSER_HYSTERESE_MUSTER, ("number",)),
        # Was die Anlage gerade tut – daran hängt die Rückmeldung.
        "betriebsart": kennung_suchen(kreis, BETRIEBSART, ("sensor",), "operating_mode"),
        "programm": _warmwasser_programm(kreis),
        "sperre": warmwasser_sperre(ww_teil),
        "betriebswahl": wahl["entity_id"] if wahl else None,
        "betriebswahl_aus": _wahlmuster(wahl, WW_BETRIEBSWAHL_STANDBY_WERT, BETRIEBSWAHL_STANDBY),
        "betriebswahl_hilfe": HILFE_KARTEN["Betriebswahl Warmwasser"] if wahl else "",
        "taste": _warmwasser_taste(ausloeser, alle, kreis, (ww_teil or {}).get("fct_type"))
        if ausloeser
        else None,
    }


def _kessel_karten(anlage: dict[str, Any]) -> list[dict[str, Any]]:
    """Die Tasten und Schalter am Kessel."""
    karten = []
    for teil in anlage["teile"]:
        for muster, beschriftung, symbol, schluessel in KESSEL_BEDIENUNG:
            treffer = eintrag_suchen(
                teil["entitaeten"],
                namensmuster(muster),
                ("switch", "button", "select"),
                *schluessel,
            )
            if treffer is None:
                continue
            karte = {
                "entity": treffer["entity_id"],
                "titel": beschriftung,
                "symbol": symbol,
                **rueckfrage_zu(mustername(treffer)),
                "hilfe": hilfe_zu(treffer) or hilfe_zu(treffer, beschriftung),
            }
            if _passt(mustername(treffer), KAMINKEHRER):
                karte.update(kaminkehrer_bedienung(teil["entitaeten"]))
            karten.append(karte | {"anlagenteil": teil["name"]})
    return anlagenteil_bei_gleichem_titel(karten)


def _lagerraum_karten(anlage: dict[str, Any], alle: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Je Kessel mit eigener Lagerraumbefüllung eine Karte.

    Ohne die Anforderungstaste hat die Karte keinen Zweck.
    """
    kessel = [
        (teil, anfordern)
        for teil in anlage["teile"]
        if (
            anfordern := kennung_suchen(
                teil["entitaeten"], LAGERRAUM_ANFORDERN, ("switch", "button")
            )
        )
    ]
    paare = []
    for teil, anfordern in kessel:
        entitaeten = teil["entitaeten"]
        # Bei mehreren Kesseln zeigt jede Karte nur eigene Werte.
        rest = entitaeten if len(kessel) > 1 else alle
        karte = _lagerraum_karte(anfordern, entitaeten, rest)
        paare.append((teil, {"id": teil["id"], **karte} if paare else karte))
    return _mit_geraetenamen(paare)


def _lagerraum_karte(
    anfordern: str, kessel: list[dict[str, Any]], alle: list[dict[str, Any]]
) -> dict[str, Any]:
    """Lagerraumbefüllung: anfordern und dann ablesen, ob freigegeben ist.

    Betriebsart und Zeilen gehören zum Kessel der Taste; `alle` springt ein, wo er einen Wert nicht führt.
    """
    zeilen = [
        {"entity": treffer["entity_id"], "titel": beschriftung}
        for muster, beschriftung, schluessel in LAGERRAUM_ZEILEN
        if (treffer := erster(kessel, muster, *schluessel) or erster(alle, muster, *schluessel))
        is not None
    ]
    return {
        "anfordern": anfordern,
        # Die Freigabe trägt den Beginn der letzten Befüllung als Attribut.
        "zuletzt": next((z["entity"] for z in zeilen if z["titel"] == "Lagerraum befüllen"), None),
        **eingriff_bedienung(kessel, LAGERRAUM_BEENDEN, BEFUELLEN_WERTE, BEFUELLEN_TEXT),
        "titel_abbrechen": "Befüllung beenden",
        "frage_abbrechen": (
            "Erst beenden, wenn die Befüllung abgeschlossen ist. Das Rührwerk steht danach still."
        ),
        "frage": rueckfrage("Lagerraumbefüllung anfordern"),
        "hilfe": HILFE_KARTEN.get("Lagerraum befüllen", ""),
        "zeilen": zeilen,
    }


# Das Silentmode-Programm `50/14` schaltet nur ein und aus.
SILENTMODE_ADRESSE = "50/14"


def _silentmode_art(programm: dict[str, Any] | None) -> dict[str, Any]:
    """Art und Wertebereich des Programms nach seiner Adresse; ohne Adresse die von `50/14`."""
    adresse = (programm or {}).get("adresse") or SILENTMODE_ADRESSE
    art = PROGRAMMART.get(adresse, PROGRAMMART[SILENTMODE_ADRESSE])
    bereich = PROGRAMMGRENZEN.get(adresse, PROGRAMMGRENZEN[SILENTMODE_ADRESSE])
    return {"programm_art": art, "programm_bereich": list(bereich)}


def _waermepumpen_karten(anlage: dict[str, Any]) -> list[dict[str, Any]]:
    """Je Wärmepumpe mit Silentmode eine Karte: Modus, Faktor und Zeitprogramm.

    Der Silentmode gehört zur Wärmepumpe selbst, nicht zum Hybridmanager; die
    Karte erscheint deshalb an jeder Wärmepumpe, die ihn führt.
    """
    karten = []
    for teil in anlage["teile"]:
        entitaeten = teil["entitaeten"]
        modus = eintrag_suchen(entitaeten, SILENTMODE, ("select",))
        if modus is None:
            continue
        programm = eintrag_suchen(entitaeten, SILENTMODE_PROGRAMM, ("sensor",))
        karten.append(
            {
                "id": teil["id"],
                "titel": teil["name"],
                "silentmode": modus["entity_id"],
                "silentmode_hilfe": hilfe_zu(modus, "Silentmode"),
                "faktor": kennung_suchen(entitaeten, SILENTMODE_FAKTOR, ("number",)),
                "programm": programm["entity_id"] if programm else None,
                # Der Dialog zeigt die Bezeichnung aus dem Reiter Zeitprogramme.
                "programm_bezeichnung": (programm or {}).get("bezeichnung"),
                **_silentmode_art(programm),
            }
        )
    return karten


# Puffermodule mit eigener Karte; die Kaskade (fct 4) führt `20/15` für mehrere Kessel.
PUFFER_TYPEN = (15, 16, 21)


def _puffer_eintrag(
    entitaeten: list[dict[str, Any]],
    schluessel: tuple[str, ...],
    adressen: tuple[str, ...] = (),
    bereich: str = "sensor",
) -> dict[str, Any] | None:
    """Die erste Entität mit diesem Schlüssel oder dieser Adresse."""
    return next(
        (
            e
            for e in entitaeten
            if e["bereich"] == bereich
            and (e.get("schluessel") in schluessel or e.get("adresse") in adressen)
        ),
        None,
    )


def _puffer_kennung(
    entitaeten: list[dict[str, Any]],
    schluessel: tuple[str, ...],
    adressen: tuple[str, ...] = (),
    bereich: str = "sensor",
) -> str | None:
    eintrag = _puffer_eintrag(entitaeten, schluessel, adressen, bereich)
    return eintrag["entity_id"] if eintrag else None


def puffer_hilfe(eintrag: dict[str, Any], teil: dict[str, Any]) -> str:
    """Der Text am „?“ der Betriebswahl eines Puffers, auf seiner Karte wie im Schnellzugriff."""
    wahl = teil.get("fct_type") in PUFFER_TYPEN and trifft(
        eintrag, BETRIEBSWAHL, "buffer_mode_selection"
    )
    return HILFE_KARTEN["Betriebswahl Puffer"] if wahl else ""


def _puffer_zeilen(entitaeten: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Die Werte unter der Betriebswahl, soweit das Modul sie meldet.

    `1/7` und die Pumpe heißen je Baureihe und Rolle anders; sie behalten den Namen der Anlage.
    """
    zeilen = (
        ("Puffer mitte", _puffer_eintrag(entitaeten, ("buffer_middle",))),
        ("Puffer unten", _puffer_eintrag(entitaeten, ("buffer_bottom",))),
        (None, _puffer_eintrag(entitaeten, (), ("1/7",))),
        # Das Zeitprogramm greift nur bei „Auto mit Zeitprogramm“; es gehört deshalb hierher.
        ("Zeitprogramm", eintrag_suchen(entitaeten, ZEITPROGRAMM, ("sensor",))),
        (None, _puffer_eintrag(entitaeten, ("buffer_charge_pump",), ("22/50",))),
    )
    return [{"entity": e["entity_id"], "titel": titel or e["name"]} for titel, e in zeilen if e]


def _puffer_karten(anlage: dict[str, Any]) -> list[dict[str, Any]]:
    """Je Puffermodul mit schreibbarer Betriebswahl `20/15` eine Karte."""
    karten = []
    for teil in anlage["teile"]:
        entitaeten = teil["entitaeten"]
        wahl = _puffer_kennung(entitaeten, ("buffer_mode_selection",), bereich="select")
        if teil.get("fct_type") not in PUFFER_TYPEN or wahl is None:
            continue
        karten.append(
            {
                "id": teil["id"],
                "titel": teil["name"],
                "betriebsart": _puffer_kennung(entitaeten, ("operating_mode",), ("2/9",)),
                "laedt": _puffer_kennung(entitaeten, ("buffer_charging",), bereich="binary_sensor"),
                "oben": _puffer_kennung(entitaeten, ("buffer_top",)),
                "beladegrad": _puffer_kennung(entitaeten, ("buffer_charge_level",)),
                "betriebswahl": wahl,
                "betriebswahl_hilfe": HILFE_KARTEN["Betriebswahl Puffer"],
                "zeilen": _puffer_zeilen(entitaeten),
            }
        )
    return karten


def steuerung(anlage: dict[str, Any]) -> dict[str, Any]:
    """Der Reiter „Steuerung": alles, was man an der Anlage wirklich verstellt.

    Vorbild ist die Bedienung der Anlage selbst – Heizkreis, Warmwasser,
    Kessel. Was nur abgelesen wird, gehört in die Übersicht.
    """
    alle = [e for teil in anlage["teile"] for e in teil["entitaeten"]]
    # Das erste Gerät behält sein Feld und damit seine gespeicherte Stelle in der Anordnung.
    warmwasser = _warmwasser_karten(anlage, alle)
    lagerraum = _lagerraum_karten(anlage, alle)
    return {
        "heizkreise": _heizkreise(anlage),
        "warmwasser": warmwasser[0] if warmwasser else None,
        "warmwasser_weitere": warmwasser[1:],
        "puffer": _puffer_karten(anlage),
        "kessel": _kessel_karten(anlage),
        "lagerraum": lagerraum[0] if lagerraum else None,
        "lagerraum_weitere": lagerraum[1:],
        "waermepumpen": _waermepumpen_karten(anlage),
    }
