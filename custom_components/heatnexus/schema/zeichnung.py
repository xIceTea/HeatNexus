"""Das Schaubild zeichnen: Layoutmaße, Kästen, Rohre, Beschriftungen.

Die Maße gelten je Anlagenart; daraus entstehen SVG-Text und die
`state-label`-Elemente an derselben Stelle.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from itertools import pairwise
import re
from typing import Any

from ..const import QUELLE_IM_RAUM
from .bauteile import aus_datei
from .farben import FARBE_RAHMEN, FARBE_RUECKLAUF, FARBE_TITEL, FARBE_VORLAUF, FARBEN, SCHRIFT
from .werte import WERTE_JE_ART

# Maße des Schaubilds. Die Karte skaliert es auf ihre Breite, die Angaben
# sind also Verhältnisse, keine Bildpunkte.
HOEHE = 392


MODUL_BREITE = 200


RAND = 24


VORLAUF_Y = 92


RUECKLAUF_Y = 318

# Grundlinie eines einzeiligen Namens. Eine Zeile bleibt im Modul und berührt den Nachbarn nicht.
NAME_Y = RUECKLAUF_Y + 58
NAME_BREITE = MODUL_BREITE - 8
NAME_ZEILENABSTAND = 22
_SCHMALE_ZEICHEN = frozenset("fijlrtI.,:;'!|-/ ")


# Lage der Live-Werte je Anlagenart. Zwei Werte stehen ober- und unterhalb der
# Mitte, einer mittig. Bauteile mit anderer Form dürfen abweichen.
WERT_HOEHEN: dict[str, tuple[int, ...]] = {
    "puffer": (168, 258),
    "pumpenmodul": (186, 246),
    "solar": (158, 252),
}


WERT_HOEHEN_STANDARD = (170, 250)


WERT_HOEHE_EINZELN = 206

# Drei Werte einer Wärmequelle: Temperatur, Vorlauf und Rücklauf untereinander.
WERT_HOEHEN_DREI = (150, 206, 262)

# Feste Stellen (x im Modul, y) je Kesselart und Beschriftung, wo die Zeichnung
# dafür freie Fläche hat: an der Wärmepumpe über dem Lüfter und im Anzeigefeld.
WERT_STELLEN: dict[str, dict[str, tuple[int, int]]] = {
    "waermepumpe": {"Vorlauf": (100, 140), "COP": (118, 266)},
}

# So weit liegen zwei Zahlen am selben Anlagenteil mindestens auseinander, sonst verdecken sie sich.
WERT_ABSTAND = 26

# Der Befüllgrad steht mittig über dem Vorratsbehälter, abseits der Leitungen.
FUELLGRAD_STELLE = (19, 127)

# Übersetzt einen deutschen Text; was das Wörterbuch nicht kennt, bleibt stehen.
Buch = Callable[[str], str]


def _gleich(text: str) -> str:
    return text


def _escape(text: str) -> str:
    """Text für die Verwendung in SVG entschärfen."""
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def speicherfuehler(modul: dict[str, Any]) -> tuple[str | None, str | None]:
    """Die Fühler, aus denen sich die Farbe des Speicherinhalts ergibt.

    Rückgabe ist ``(oben, unten)``. Der Puffer hat zwei echte Fühler
    (`21/65` TPE, `21/66` TPA) und zeigt damit eine Schichtung: Ist er
    durchgeladen, steht er durchgehend in einer Farbe; steht unten kaltes
    Wasser, sieht man die Grenze. Der Boiler meldet nur einen Istwert und wird
    deshalb gleichmäßig eingefärbt – eine zweite Temperatur zu erfinden wäre
    schlimmer als keine: Er sähe halb geladen aus, ohne dass es jemand
    gemessen hätte.
    """
    art = modul.get("art")
    if art not in SPEICHER_ARTEN:
        return None, None

    def suche(*beschriftungen: str) -> str | None:
        for wert in modul.get("werte", []):
            if wert.get("beschriftung") in beschriftungen:
                return wert.get("entity_id")
        return None

    if art == "puffer":
        oben, unten = suche("oben"), suche("unten")
        # Ein einzelner Pufferfühler ergibt keine Schichtung. Dann bleibt es
        # bei der gezeichneten Füllung.
        return (oben, unten) if oben and unten else (None, None)
    return suche("Warmwasser"), None


def hat_speicherfarbe(modul: dict[str, Any]) -> bool:
    """Ob die Oberfläche den Inhalt dieses Speichers einfärbt.

    Eine Stelle für zwei Entscheidungen: ob der Körper in der Zeichnung
    ungefüllt bleibt und ob eine Farbfläche darunter kommt. Liefen die
    auseinander, stünde entweder ein farbloses Loch im Bild oder wieder ein
    Farbklotz über der Zeichnung.
    """
    return speicherfuehler(modul)[0] is not None


# ---------------------------------------------------------------------------
# Zeichnen
# ---------------------------------------------------------------------------
def angeschlossen(modul: dict[str, Any]) -> bool:
    """Ob ein Anlagenteil an Vor- und Rücklauf hängt; ein Ofen heizt den Raum."""
    return modul["art"] not in QUELLE_IM_RAUM


def rohrlaenge(module: list[dict[str, Any]], breite: int) -> int:
    """Vor- und Rücklauf enden vor Anlagenteilen ohne Anschluss, die hinten stehen."""
    hinten = 0
    for modul in reversed(module):
        if angeschlossen(modul):
            break
        hinten += 1
    if hinten in (0, len(module)):
        return breite - 2 * RAND
    return (len(module) - hinten) * MODUL_BREITE


def _rohre(laenge: int) -> str:
    """Vor- und Rücklauf als durchgehende Linien."""
    return (
        f'<rect x="{RAND}" y="{VORLAUF_Y - 3}" width="{laenge}" height="6" rx="3" '
        f'fill="{FARBE_VORLAUF}" opacity="0.85"/>'
        f'<rect x="{RAND}" y="{RUECKLAUF_Y - 3}" width="{laenge}" height="6" rx="3" '
        f'fill="{FARBE_RUECKLAUF}" opacity="0.85"/>'
    )


# Mitte eines Bauteilfeldes in dessen eigenem Koordinatensystem. Bauteile
# zeichnen bei 0…MODUL_BREITE; erst das Gesamtbild schiebt sie an ihren Platz.
MITTE = MODUL_BREITE // 2


# Ober- und Unterkante der Bauteilzeichnung je Art; die Anschlussstutzen reichen
# bis dorthin, weil die Bauteile verschieden hoch anfangen. Zu tief schadet nicht:
# Der Stutzen liegt hinter dem Bauteil.
KANTEN_JE_ART: dict[str, tuple[int, int]] = {
    "kessel": (126, 288),
    "puffer": (116, 296),
    "heizkreis": (132, 278),
    "wasser": (124, 292),
    "zirkulation": (148, 264),
    "pumpenmodul": (150, 266),
    "solar": (158, 244),
    "hybridmanager": (140, 282),
    "modul": (132, 280),
    "heizstab": (150, 270),
    "fremdquelle": (152, 264),
}


KANTEN_STANDARD = (126, 288)


# Lage des Glutbetts im Kessel. Dort legt die Oberfläche einen Schein darüber,
# solange der Kessel Leistung bringt. Die Werte stammen aus den Zeichnungen
# `kessel-*.svg`, in denen der Brennraum bei y = 230…282 sitzt.
GLUTBETT_Y = 258


GLUTBETT_BREITE = 76


# Lage des Mischers im Heizkreis – dieselbe Stelle, an der `heizkreis.svg` das
# Ventil zeichnet. Darüber liegt der Stellungsanzeiger, darunter das Stück
# Vorlauf in der Farbe seiner Temperatur.
MISCHER_Y = 112


# Je Art: Mitte des Ventils und Ende des Vorlaufstücks darüber. Der Kesselkörper
# beginnt bei y = 120, höher als der Heizkörper; das Ventil rückt dort nach oben.
MISCHER_JE_ART: dict[str, tuple[int, int]] = {"heizkreis": (MISCHER_Y, 132), "kessel": (108, 120)}


MISCHER_MARKE = 26


# Der Körper des Heizkörpers: die fünf Glieder aus `heizkreis.svg`, von x = 50
# bis x = 152 und von y = 140 bis y = 272. Die Zeichnung füllt sie mit einem
# festen Verlauf – ein Heizkörper, der immer gleich glüht, auch wenn 27 °C
# durchlaufen. Darüber liegt deshalb eine eigene Ebene, die ihre Farbe aus der
# Vorlauftemperatur nimmt.
HEIZKOERPER_X = 50


HEIZKOERPER_BREITE = 102


HEIZKOERPER_Y = 140


HEIZKOERPER_HOEHE = 132


# Das Raster der Glieder, ebenfalls aus `heizkreis.svg`: jedes Glied 14 breit,
# der Abstand von Glied zu Glied 22. Fünf Glieder ergeben 5 × 22 − 8 = 102 und
# damit genau HEIZKOERPER_BREITE.
#
# **Diese beiden Zahlen gehören als Anteil in die Ansicht, nicht als
# Bildpunkte.** Die Karte skaliert das Bild auf ihre Breite; ein Streifenmuster
# in festen Bildpunkten sitzt danach neben den gezeichneten Gliedern, und
# dazwischen blitzt die rote Füllung der Zeichnung durch – der Heizkörper sah
# blau-rot gestreift aus.
HEIZKOERPER_GLIED = 14


HEIZKOERPER_RASTER = 22


HEIZKOERPER_ANZAHL = 5


# Die Glanzkante in jedem Glied, aus derselben Datei: 4 breit, 3 vom linken
# Rand des Glieds entfernt. Sie liegt in der Zeichnung *über* der Füllung und
# wird von der Ebene verdeckt – deshalb malt die Ebene sie mit.
HEIZKOERPER_GLANZ_VON = 3


HEIZKOERPER_GLANZ_BIS = 7


# Die Skala dafür. Unten die Farbe des Rücklaufs, oben die des Vorlaufs –
# dieselben beiden Farben, die auch die Leitungen tragen, damit das Bild eine
# Sprache spricht.
#
# Die Grenzen sind keine Erfindung: Die Anlage meldet als Bereich für „Vorlauf
# min." 10–50 °C und für „Vorlauf max." 30–90 °C. 25 °C ist damit sicher kalt,
# 65 °C sicher heiß, und dazwischen liegt der Bereich, in dem sich ein
# Heizkreis tatsächlich bewegt.
HEIZKOERPER_KALT = 25.0


HEIZKOERPER_HEISS = 65.0


# Speicher, deren Inhalt eingefärbt wird: Puffer und Warmwasserboiler.
#
# Die Farbe liegt **unter** der Zeichnung. Das Bauteil lässt seinen Körper
# ungefüllt (`{{koerper}}` wird zu `none`), die Oberfläche legt die gemessene
# Temperatur darunter, und alles Gezeichnete – Kontur, Dämmnähte, Stutzen,
# Register – bleibt darüber sichtbar. Läge die Farbe oben, deckte sie das zu.
#
# Je Art die Geometrie ihres Körpers, wörtlich aus der Bauteildatei:
#   Puffer  `puffer.svg`  x = 42…158, y = 116…296, Eckradius 30
#   Boiler  `wasser.svg`  x = 48…152, y = 124…292, Eckradius 48
#
# `kalt`/`heiss` spannen die Skala. Weiter gefasst als beim Heizkörper: Ein
# Puffer wird bis 75…85 °C geladen (so melden es die beiden geprüften Anlagen
# als „Puffer Maximaltemperatur") und kann unten auf Rücklaufniveau abkühlen.
# Der Boiler bleibt darunter – 60 °C ist die übliche Solltemperatur, darüber
# liegt nur noch die Legionellenschaltung.
#
# `grund` ist der Verlauf, den die Fläche ohne Messwerte trägt: derselbe, den
# die Zeichnung sonst selbst gemalt hätte. Ohne ihn klaffte beim Laden ein
# Loch im Bauteil.
SPEICHER_ARTEN: dict[str, dict[str, Any]] = {
    "puffer": {
        "x": 42,
        "y": 116,
        "breite": 116,
        "hoehe": 180,
        "ecke": 30,
        "kalt": 25.0,
        "heiss": 80.0,
        "fuellung": "url(#schichtung)",
        "grund": f"linear-gradient(to bottom, {FARBEN['korpus_hell']} 0%, "
        f"{FARBEN['korpus_dunkel']} 100%)",
    },
    "wasser": {
        "x": 48,
        "y": 124,
        "breite": 104,
        "hoehe": 168,
        "ecke": 48,
        "kalt": 20.0,
        "heiss": 65.0,
        "fuellung": "url(#boiler)",
        "grund": f"linear-gradient(to bottom, {FARBEN['warm']} 0%, "
        f"{FARBEN['warm']} 70%, {FARBEN['kalt']} 100%)",
    },
}


# Zwischen den beiden Temperaturen des Puffers ist Platz für ein Wort.
# `WERT_HOEHEN["puffer"]` setzt sie auf 168 und 258.
SPEICHER_Y = 213


# Zeigt der Puffer drei Zahlen, steht die mittlere auf SPEICHER_Y und das Wort in der Kuppel.
SPEICHER_DREI_Y = 134


# Wie viel wärmer als der untere Fühler der Kessel sein muss, damit die Ladung
# gilt. Dort holt die Ladepumpe ihr Wasser; liegt der Kessel darüber, trägt sie
# Wärme ein – auch wenn der obere Bereich längst wärmer ist als der Kessel.
LADE_TOLERANZ = 0.5


# Die Lampen des Pumpen-/Relaismoduls, aus `pumpenmodul.svg`: fünf Klemmen
# oben, eine Betriebslampe rechts unten. Liegt eine Wärmeanforderung an,
# blinken die Klemmen grün und die Betriebslampe wechselt von Rot auf Grün –
# so sieht man am Bild selbst, dass gerade angefordert wird.
# Die Radien sind größer als die gezeichneten Punkte darunter: Die grüne
# Lampe muss die rote vollständig verdecken, sonst schimmert Rot am Rand
# durch.
ZSP_KLEMMEN = ((72, 164, 4), (86, 164, 4), (100, 164, 4), (114, 164, 4), (128, 164, 4))


ZSP_BETRIEBSLAMPE = (136, 252, 6)


# Gehäuse und gezeichnete Pumpe des Moduls, wörtlich aus `pumpenmodul.svg`.
# Liegt eine Wärmeanforderung an, legt die Oberfläche darüber die Wärme im
# Gehäuse, ein langsam drehendes Laufrad und die Abgabe nach außen.
ZSP_GEHAEUSE = (52, 150, 96, 116)


ZSP_PUMPE = (100, 212, 26)


# Dreiwegeventil und Lampen des Hybridmanagers, wörtlich aus `hybridmanager.svg`:
# je Rolle das Rechteck um ihr Dreieck (x, y, Breite, Höhe) und die Spitze.
HYBRID_DREIECKE = {
    "kessel": (60, 172, 40, 32, "rechts"),
    "waermepumpe": (100, 172, 40, 32, "links"),
    "ausgang": (84, 188, 32, 36, "oben"),
}


HYBRID_LAMPEN = {"kessel": (70, 268, 5), "waermepumpe": (134, 268, 5)}


# Fläche um Antrieb und Ventil, über die man die Betriebsart öffnet.
HYBRID_VENTIL = (56, 146, 88, 80)


# Ventilatorgitter und Flügel der Wärmepumpe, wörtlich aus `kessel-waermepumpe.svg`.
WP_LUEFTER = (110, 196, 44, 34)


# Arten, deren Pumpe dem Speicher Wärme entnimmt.
ENTNAHME_ARTEN = ("heizkreis", "wasser", "zirkulation", "pumpenmodul")


def _ersatzform(art: str) -> str:
    """Gezeichnete Form, wenn es für ein Anlagenteil keine Datei gibt.

    Bewusst schlicht: Sie ist der Rückfall, nicht die Gestaltung. Ein fehlendes
    Bauteil darf das Schaubild nicht zerreißen.
    """
    if art == "puffer":
        return (
            f'<rect x="{MITTE - 58}" y="118" width="116" height="176" rx="26" '
            f'fill="{FARBEN["warm"]}" stroke="{FARBE_RAHMEN}" stroke-width="2"/>'
        )
    if art == "zirkulation":
        return (
            f'<circle cx="{MITTE}" cy="206" r="52" fill="{FARBEN["korpus_dunkel"]}" '
            f'stroke="{FARBE_RAHMEN}" stroke-width="2"/>'
        )
    return (
        f'<rect x="{MITTE - 56}" y="126" width="112" height="160" rx="12" '
        f'fill="{FARBEN["korpus"]}" stroke="{FARBE_RAHMEN}" stroke-width="2"/>'
    )


def _namensbreite(text: str) -> float:
    """Breite eines Namens; die Schrift wählt das Gerät, darum nur eine Schätzung."""
    return sum(
        6.2 if zeichen in _SCHMALE_ZEICHEN else 13 if zeichen.isupper() or zeichen in "mw" else 10.2
        for zeichen in text
    )


def _gekuerzt(text: str) -> str:
    """Der Text, mit „…“ in der Mitte auf die Breite einer Namenszeile gekürzt.

    Der Schluss unterscheidet oft zwei Namen; er beginnt an einem Wort, wenn eines in die halbe Zeile passt.
    """
    if _namensbreite(text) <= NAME_BREITE:
        return text
    halb = (NAME_BREITE - _namensbreite("…")) / 2
    enden = [text[stelle:] for stelle in range(1, len(text))]
    enden = [ende for ende in enden if _namensbreite(ende) <= halb]
    worte = [ende for ende in enden if ende.startswith(" ")]
    schluss = (worte or enden)[0]
    anfang = text
    while _namensbreite(f"{anfang}…{schluss}") > NAME_BREITE:
        anfang = anfang[:-1]
    return f"{anfang.rstrip()}…{schluss}"


def _namenszeilen(name: str) -> list[str]:
    """Bricht einen langen Namen um; unter der Leitung ist Platz für zwei Zeilen."""
    if _namensbreite(name) <= NAME_BREITE:
        return [name]
    stuecke = re.findall(r"\S+?(?:-(?=\S)|\s+|$)", name)
    erste = ""
    while stuecke and _namensbreite(erste + stuecke[0].rstrip()) <= NAME_BREITE:
        erste += stuecke.pop(0)
    if not erste:
        return [_gekuerzt(name)]
    return [erste.rstrip(), _gekuerzt("".join(stuecke).rstrip())]


def _name(platz: int, x: int, name: str) -> str:
    """Name eines Anlagenteils; `data-teil` lässt den Strang ihn aus der Zeichnung nehmen."""
    # Größer als die Messwerte darüber: Der Name ist das erste, wonach man im Schaubild
    # sucht, und die Karte skaliert das Bild auf ihre Breite.
    zeilen = _namenszeilen(name)
    y = NAME_Y if len(zeilen) == 1 else NAME_Y - NAME_ZEILENABSTAND // 2
    inhalt = _escape(zeilen[0])
    if len(zeilen) > 1:
        inhalt = (
            f'<tspan x="{x}">{inhalt}</tspan>'
            f'<tspan x="{x}" dy="{NAME_ZEILENABSTAND}">{_escape(zeilen[1])}</tspan>'
        )
    return (
        f'<text data-teil="{platz}" x="{x}" y="{y}" text-anchor="middle" '
        f'fill="{FARBE_TITEL}" font-size="19" font-weight="600" font-family="{SCHRIFT}">'
        f"{inhalt}</text>"
    )


def _kasten(
    x: int, platz: int, modul: dict[str, Any], mischer: bool = True, buch: Buch | None = None
) -> str:
    """Ein Anlagenteil an seinem Platz im Gesamtbild, beschriftet über `buch`."""
    art = modul["art"]
    # Der Speicherkörper bleibt leer, wenn die Oberfläche die gemessene
    # Temperatur darunterlegt – sonst deckt sie die Zeichnung zu.
    # Den gezeichneten Brennstoff ersetzt die Oberfläche, sobald sie den Behälter selbst füllt.
    zusatz = {"vorrat": "0"} if modul.get("behaelter") or modul.get("fuellgrad") else {}
    if modul.get("ohne_behaelter"):
        zusatz["behaelter"] = "none"
    if (masse := SPEICHER_ARTEN.get(art)) is not None:
        zusatz["koerper"] = "none" if hat_speicherfarbe(modul) else masse["fuellung"]
    inhalt = aus_datei(
        art,
        modul.get("kesselart") if art == "kessel" else None,
        f"t{platz}-",
        zusatz,
        modul.get("zeichnung"),
    )
    if inhalt is None:
        inhalt = _ersatzform(art)
    # Das Stellglied steht in einer eigenen Datei: Wer es nicht
    # sehen will, bekommt das Bild ohne Ventil.
    if (
        mischer
        and art in MISCHER_JE_ART
        and modul.get("mischer")
        and (zeichen := aus_datei(art, None, f"t{platz}-m", None, "heizkreis-mischer")) is not None
    ):
        versatz = MISCHER_JE_ART[art][0] - MISCHER_Y
        inhalt += f'<g transform="translate(0,{versatz})">{zeichen}</g>' if versatz else zeichen

    oben, unten = KANTEN_JE_ART.get(art, KANTEN_STANDARD)
    anschluss = (
        f'<rect x="{MITTE - 2}" y="{VORLAUF_Y}" width="4" height="{oben - VORLAUF_Y}" '
        f'fill="{FARBE_VORLAUF}" opacity="0.7"/>'
        f'<rect x="{MITTE - 2}" y="{unten}" width="4" height="{RUECKLAUF_Y - unten}" '
        f'fill="{FARBE_RUECKLAUF}" opacity="0.7"/>'
        if angeschlossen(modul)
        else ""
    )
    titel = _name(platz, x + MITTE, (buch or _gleich)(modul["titel"]))
    return f'<g transform="translate({x},0)">{anschluss}{inhalt}</g>{titel}'


# Arten, deren Werte ihre kurze Beschriftung mittragen: Am Heizkreis stehen
# Vorlauf und Raum als zwei ähnliche Temperaturen übereinander. Selbst gewählte
# Werte tragen ihren langen Namen und bleiben ohne.
BESCHRIFTETE_ARTEN = {art: frozenset(b for _, b, _ in WERTE_JE_ART[art]) for art in ("heizkreis",)}


# Eine Zahl ohne Einheit braucht ihren Namen, gleich an welchem Anlagenteil.
IMMER_BESCHRIFTET = frozenset({"COP"})


def _wert_hoehen(modul: dict[str, Any]) -> tuple[int, ...]:
    """Zwei Werte ober- und unterhalb der Mitte, einer mittig, drei untereinander."""
    anzahl = len(modul["werte"])
    if anzahl > 2:
        return WERT_HOEHEN_DREI
    if anzahl == 2:
        return WERT_HOEHEN.get(modul["art"], WERT_HOEHEN_STANDARD)
    return (WERT_HOEHE_EINZELN,)


def beschriftungen(
    x: int, modul: dict[str, Any], breite: int, buch: Buch | None = None
) -> list[dict[str, Any]]:
    """Die Live-Werte eines Anlagenteils als picture-elements-Einträge."""
    kurz = BESCHRIFTETE_ARTEN.get(modul["art"], frozenset()) | IMMER_BESCHRIFTET
    # Mehrere Werte einer Quelle sind sonst nicht zu unterscheiden.
    if modul.get("quelle") and len(modul["werte"]) > 1:
        kurz = kurz | {w["beschriftung"] for w in modul["werte"]}
    hoehen = _wert_hoehen(modul)

    feste = WERT_STELLEN.get(modul.get("kesselart") or "", {})
    gewoehnlich = [(MODUL_BREITE // 2, y) for y in hoehen]
    werte = modul["werte"][: len(hoehen)]
    stellen = [
        feste.get(wert.get("beschriftung"), stelle)
        for wert, stelle in zip(werte, gewoehnlich, strict=False)
    ]
    lagen = sorted(y for _, y in stellen)
    if any(b - a < WERT_ABSTAND for a, b in pairwise(lagen)):
        stellen = gewoehnlich
    return [
        _wertmarke(x + dx, y, wert, wert.get("beschriftung") in kurz, breite, buch)
        for wert, (dx, y) in zip(werte, stellen, strict=False)
    ]


def mittenwerte(
    x: int, modul: dict[str, Any], breite: int, buch: Buch | None = None
) -> list[dict[str, Any]]:
    """Der mittlere Pufferfühler als Marke an der Stelle des Worts „lädt“.

    Die Oberfläche zeigt ihn nur, wenn die Darstellung drei Pufferwerte verlangt.
    """
    if modul["art"] != "puffer" or not modul.get("mitte"):
        return []
    wert = {"entity_id": modul["mitte"], "beschriftung": "mitte"}
    return [_wertmarke(x + MODUL_BREITE // 2, SPEICHER_Y, wert, False, breite, buch)]


def _wertmarke(
    x: float, y: float, wert: dict[str, Any], kurz: bool, breite: int, buch: Buch | None
) -> dict[str, Any]:
    """Ein Live-Wert als picture-elements-Eintrag an der Stelle (x, y) des Gesamtbilds."""
    name = (buch or _gleich)(wert["beschriftung"]) if wert.get("beschriftung") else None
    return {
        "type": "state-label",
        "entity": wert["entity_id"],
        # Die Raumtemperatur vom Thermostat steht in einem Attribut; `picture-elements` liest es selbst.
        **({"attribute": wert["attribut"]} if wert.get("attribut") else {}),
        "prefix": f"{name} " if kurz else "",
        # Der kurze Name des Werts; unter dem Bild steht jede Zahl mit ihm.
        "name": name,
        # Temperatur, Vorlauf oder Rücklauf einer Wärmequelle; am Handy bleibt nur die erste stehen.
        **({"quelle": wert["quelle"]} if wert.get("quelle") else {}),
        "style": {
            "top": f"{y / HOEHE * 100:.1f}%",
            "left": f"{x / breite * 100:.1f}%",
            "transform": "translate(-50%, -50%)",
            "color": "#ffffff",
            "font-size": "15px",
            "font-weight": "600",
            "background": "rgba(10, 14, 19, 0.72)",
            "padding": "3px 9px",
            "border-radius": "8px",
            "white-space": "nowrap",
        },
    }


def schaubild_svg(
    module: list[dict[str, Any]], mischer: bool = True, buch: Buch | None = None
) -> tuple[str, int]:
    """Das Schaubild als SVG-Text und seine Breite, beschriftet in der Sprache von `buch`."""
    breite = max(2 * RAND + len(module) * MODUL_BREITE, 400)
    teile = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {breite} {HOEHE}" '
        f'width="{breite}" height="{HOEHE}">',
        _rohre(rohrlaenge(module, breite)),
    ]
    for platz, modul in enumerate(module):
        teile.append(_kasten(RAND + platz * MODUL_BREITE, platz, modul, mischer, buch))
    teile.append("</svg>")
    return "".join(teile), breite


def datenadresse(svg: str) -> str:
    """Ein fertiges SVG als `data:`-Adresse für ein `<img>`."""
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
