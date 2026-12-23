"""Die Aufteilung, die die Oberfläche darstellt.

**Hier entsteht die Struktur, nicht im Browser.** Python sucht die Entitäten
zusammen und legt sie als fertiges Gebilde ab; die Datei im Browser stellt es
nur dar und holt sich die aktuellen Werte aus ``hass.states``. Damit bleibt die
gesamte Gerätekenntnis an einer Stelle, und im Browser liegt nichts, was bei
einer neuen Anlage angepasst werden müsste.

Woran ein Datenpunkt erkannt wird, steht in :mod:`.muster`; was er bedeutet, in
:mod:`.hilfe`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..client.ebene_auf_zeit import ebene_je_adresse
from ..dashboard.anlagen import erzeuger_von, statuszeilen_von, steuerungsentitaet, trifft
from ..dashboard.kesselzustand import kesselzustand
from ..geraete.statuszeilen import EINZELN, GEMEINSAM, Statuszeile
from ..helpers import mustername
from ..schema import schaubild_nutzdaten
from . import uebersicht
from .hilfe import HILFE_KARTEN, hilfe_zu, karte_vorhanden, suchwoerter
from .hybrid import hybrid
from .muster import (
    AUSSENTEMPERATUR,
    VERLAUF,
    VERLAUF_MAX,
    VERLAUF_SCHLUESSEL,
    Zeile,
)
from .programme import zeitprogramme
from .regelung import regelung
from .steuerung import (
    steuerung,
    warmwasser_zeilen,
)
from .suche import kennung_suchen, zeilen_aus
from .wartung import wartung


def _hilfe_liste(anlage: dict[str, Any], nutzdaten: dict[str, Any]) -> list[dict[str, str]]:
    """Alle Erklärungen, die an dieser Anlage überhaupt greifen.

    Zwei Quellen: die Muster, die auf einen erkannten Datenpunkt passen, und
    die Kartentexte, deren Karte hier auch gebaut wird. Beides über dieselbe
    Zuordnung wie das Fragezeichen an der Karte – ein zweiter Weg liefe
    auseinander.
    """
    gefunden: dict[str, tuple[str, str]] = {}
    for teil in anlage["teile"]:
        for eintrag in teil["entitaeten"]:
            name = eintrag["name"]
            if name not in gefunden and (text := hilfe_zu(eintrag)):
                gefunden[name] = (text, suchwoerter(mustername(eintrag)))
    for titel, text in HILFE_KARTEN.items():
        if karte_vorhanden(titel, nutzdaten):
            gefunden.setdefault(titel, (text, suchwoerter(titel)))
    return [
        {"titel": titel, "hilfe": text, "suchwoerter": worte}
        for titel, (text, worte) in sorted(gefunden.items())
    ]


# Die Zeilen des Systemstatus mit höchstens einem Erzeuger; SG Ready steht im Abschnitt „Regelung“.
STATUS_EINZELN: tuple[Zeile, ...] = tuple(z.zeile for z in EINZELN if z.panel and not z.regelung)


def _zeilen(entitaeten: list[dict[str, Any]], zeilen: list[Statuszeile]) -> list[dict[str, str]]:
    """Je Statuszeile der erste Treffer, mit dem Vorsatz für die Kopfzeile."""
    gefunden = []
    for z in zeilen:
        for treffer in zeilen_aus(entitaeten, (z.zeile,)):
            gefunden.append({**treffer, "vorsatz": z.vorsatz} if z.vorsatz else treffer)
    return gefunden


def systemstatus(
    anlage: dict[str, Any], marken_status: list[dict[str, str]] | None = None
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """Die Zeilen des Systemstatus und, ab zwei Erzeugern, je Erzeuger Kopf und Zeilen.

    Ab zwei Erzeugern sucht jeder seine Zeilen nur unter seinen eigenen
    Entitäten; oben bleibt, was für die ganze Anlage gilt.
    """
    alle = [e for teil in anlage["teile"] for e in teil["entitaeten"]]
    marken = list(marken_status or [])
    erzeuger = erzeuger_von(anlage["teile"])
    if len(erzeuger) < 2:
        return zeilen_aus(alle, STATUS_EINZELN) + marken, []
    bloecke = []
    for teil in erzeuger:
        zeilen = [z for z in statuszeilen_von(teil) if z.panel]
        bloecke.append(
            {
                "id": teil["id"],
                "name": teil["name"],
                "kopf": _zeilen(teil["entitaeten"], [z for z in zeilen if z.kopf]),
                "zeilen": _zeilen(teil["entitaeten"], [z for z in zeilen if not z.kopf]),
            }
        )
    oben = [z for z in GEMEINSAM if z.panel and not z.regelung]
    return _zeilen(alle, oben) + marken, bloecke


def _zirkulation_mit_wirkung(
    zeilen: list[dict[str, Any]], programme: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Zirkulationsprogramme tragen ihre Wirkung; die Übersicht zeigt nur das geltende."""
    wirkung = {
        p["entity"]: p["wirkung"]
        for p in programme
        if p.get("gruppe") == "zirkulation" and p.get("wirkung")
    }
    return [{**z, "wirkung": wirkung[z["entity"]]} if z["entity"] in wirkung else z for z in zeilen]


def _geraete(anlage: dict[str, Any]) -> list[dict[str, str]]:
    """Die Geräte für die Menüansicht: Teile, deren Funktion laut Herstellerliste Bedienebenen führt.

    Steuerung, fremde Wärmequellen und LON-Knoten führen keine; der lange Druck braucht die Liste je Anlage.
    """
    return [
        {"kennung": teil["kennung"], "name": teil["name"]}
        for teil in anlage["teile"]
        if teil.get("kennung") and ebene_je_adresse(teil.get("fct_type"))
    ]


def anlage_daten(
    anlage: dict[str, Any],
    aussen_gewaehlt: str | None = None,
    marken: list[dict[str, Any]] | None = None,
    marken_status: list[dict[str, str]] | None = None,
    buch: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """Alles, was die Oberfläche für eine Anlage braucht.

    `marken` sind die Karten aus den Labels, die für genau diese Anlage
    gewählt sind; `buch` beschriftet das Schaubild in ihrer Sprache.
    """
    alle = [e for teil in anlage["teile"] for e in teil["entitaeten"]]

    # **Jede Anlage behält ihren eigenen Messwert.** Die in den Optionen
    # gewählte Entität gilt nur für die Ansicht „Alle" – dort gibt es keine
    # einzelne Anlage, deren Fühler man nehmen könnte. Überschriebe sie jede
    # Anlage, zeigte eine plötzlich den Fühler der anderen.
    aussen = (
        kennung_suchen(alle, AUSSENTEMPERATUR, ("sensor",), "outdoor_temperature")
        or aussen_gewaehlt
    )
    status, erzeuger = systemstatus(anlage, marken_status)
    bedienung = steuerung(anlage)
    programme = zeitprogramme(anlage)
    nutzdaten = {
        # Die Anordnung der Karten wird je Anlage gespeichert. Ohne eigene
        # Kennung teilten sich zwei Anlagen eines Eintrags eine Reihenfolge.
        "id": anlage.get("id") or anlage["name"],
        "name": anlage["name"],
        # Karten aus den Labels dieser Anlage. Die Auswahl gehört zur Anlage,
        # nicht zum Abzug als Ganzem.
        "marken": marken or [],
        # Erklärungen je Karte – im Browser als „?" neben der Überschrift.
        "hilfe": dict(HILFE_KARTEN),
        # Die Außentemperatur gilt für die ganze Anlage und steht deshalb oben,
        # nicht in der Liste der Anlagenteile.
        "aussentemperatur": aussen,
        "steuerung": bedienung,
        "zeitprogramme": programme,
        "wartung": wartung(anlage),
        "geraete": _geraete(anlage),
        # Karte „Hybridmanager“ und ihre Diagramme; ohne Hybridmanager `None`.
        "hybrid": hybrid(anlage),
        "kennwerte": uebersicht.kennwerte(anlage),
        "status": status,
        "erzeuger": erzeuger,
        # Abschnitt „Regelung“ unter den Erzeugern; das Panel trägt die Automatik ein.
        "regelung": regelung(anlage),
        "heizkreise": uebersicht.heizkreise(anlage),
        "warmwasser": _zirkulation_mit_wirkung(warmwasser_zeilen(anlage["teile"]), programme),
        "stoerungen": uebersicht.stoerungen(anlage),
        "kesselzustand": kesselzustand(anlage),
        "stoerspeicher": steuerungsentitaet(anlage, "stoerspeicher"),
        "anlagenzustand": steuerungsentitaet(anlage, "anlagenzustand"),
        "verbindung": steuerungsentitaet(anlage, "verbindung"),
        "schnellzugriff": (tasten := uebersicht.schnellzugriff(anlage, alle)),
        # Gewählte Tasten mit abgeschalteter Entität: Sie bleiben in der Wahl, gezeigt nur im Bearbeiten.
        "schnellzugriff_ruhend": uebersicht.schnellzugriff_ruhend(anlage, tasten),
        # Nur Messwerte: Ein Einsteller trägt oft denselben Namen wie der
        # Wert, den er begrenzt, und gehört nicht als Linie in den Verlauf.
        "verlauf": [
            e["entity_id"]
            for e in alle
            if e["kategorie"] is None and trifft(e, VERLAUF, *VERLAUF_SCHLUESSEL)
        ][:VERLAUF_MAX],
        # Alles, was sich sonst noch als Linie eignet – in der Ansicht
        # dazuwaehlbar.
        "verlauf_moeglich": [
            {"entity": e["entity_id"], "titel": e["name"]}
            for e in alle
            if e["kategorie"] is None and e["bereich"] == "sensor"
        ],
        # Bilder, Lagen und Bewegung des Schaubilds, wie die Lovelace-Karte sie bekommt.
        **schaubild_nutzdaten(anlage, buch=buch),
    }
    # Braucht die fertigen Nutzdaten: Ob eine Karte gebaut wird, steht erst
    # darin.
    nutzdaten["hilfe_liste"] = _hilfe_liste(anlage, nutzdaten)
    return nutzdaten
