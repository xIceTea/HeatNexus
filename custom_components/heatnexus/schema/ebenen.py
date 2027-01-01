"""Die Überlagerungen des Schaubilds: Lage und Daten je Bauteil in Prozent des Bildes.

Ein Standbild kann sich nicht drehen und kennt keine Zustände aus Home Assistant.
Pumpen, Glutbett, Mischer, Heizkörper, Lampen und Speicher liegen deshalb als eigene
Ebenen über der Zeichnung; jede Funktion hier liefert eine davon.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .bauteile import kessellampe, lampenpunkt, vorratsflaeche, waermeflaeche
from .werte import (
    ANALOG_SOLLWERT,
    BRENNKAMMER_HEISS,
    BRENNKAMMER_KALT,
    ERZEUGER_ARTEN,
    finde,
    traegt,
)
from .zeichnung import (
    ENTNAHME_ARTEN,
    FUELLGRAD_STELLE,
    GLUTBETT_BREITE,
    GLUTBETT_Y,
    HEIZKOERPER_ANZAHL,
    HEIZKOERPER_BREITE,
    HEIZKOERPER_GLANZ_BIS,
    HEIZKOERPER_GLANZ_VON,
    HEIZKOERPER_GLIED,
    HEIZKOERPER_HEISS,
    HEIZKOERPER_HOEHE,
    HEIZKOERPER_KALT,
    HEIZKOERPER_RASTER,
    HEIZKOERPER_X,
    HEIZKOERPER_Y,
    HOEHE,
    HYBRID_DREIECKE,
    HYBRID_LAMPEN,
    HYBRID_VENTIL,
    KANTEN_JE_ART,
    KANTEN_STANDARD,
    LADE_TOLERANZ,
    MISCHER_JE_ART,
    MISCHER_MARKE,
    MODUL_BREITE,
    RAND,
    RUECKLAUF_Y,
    SPEICHER_ARTEN,
    SPEICHER_DREI_Y,
    SPEICHER_Y,
    VORLAUF_Y,
    WP_LUEFTER,
    ZSP_BETRIEBSLAMPE,
    ZSP_GEHAEUSE,
    ZSP_KLEMMEN,
    ZSP_PUMPE,
    angeschlossen,
    rohrlaenge,
    speicherfuehler,
)

Ebene = list[dict[str, Any]]


# Der Hybridmanager fördert die Wärme seiner Erzeuger in die Anlage und strömt
# deshalb wie ein Erzeuger: vom Rücklauf hinauf in den Vorlauf.
STROEMT_WIE_ERZEUGER = frozenset(ERZEUGER_ARTEN | {"hybridmanager"})


@dataclass(frozen=True)
class Rahmen:
    """Was mehrere Ebenen gemeinsam brauchen: die Bildbreite und die Wärmewege am Speicher."""

    breite: float
    # Wer dem Speicher Wärme entnimmt: alle Pumpen der Verbraucher.
    entnahme: tuple[str, ...]
    # Wer dem Speicher Wärme zuführt, ohne an der Steuerung zu hängen. Eine
    # liefernde Quelle lädt ihn, auch wenn die Ladepumpe steht.
    lieferungen: tuple[str, ...]
    # Länge von Vor- und Rücklauf; ohne Angabe über die ganze Breite.
    rohre: float | None = None

    @classmethod
    def aus_modulen(cls, module: list[dict[str, Any]], breite: float) -> Rahmen:
        """Die gemeinsamen Angaben aus den gezeichneten Anlagenteilen."""
        return cls(
            breite=breite,
            entnahme=tuple(
                m["pumpe"] for m in module if m.get("pumpe") and m["art"] in ENTNAHME_ARTEN
            ),
            lieferungen=tuple(
                m["lieferung"] for m in module if m.get("lieferung") and angeschlossen(m)
            ),
            rohre=rohrlaenge(module, int(breite)),
        )


def _pct(wert: float, gesamt: float, stellen: int = 2) -> str:
    """Ein Maß als Anteil am Bild; sonst verzieht es sich, sobald die Karte skaliert."""
    return f"{wert / gesamt * 100:.{stellen}f}%"


def _links(platz: int) -> int:
    return RAND + platz * MODUL_BREITE


def _mitte(platz: int) -> int:
    return _links(platz) + MODUL_BREITE // 2


def _marke(entity: str, mitte: float, y: float, titel: str, rahmen: Rahmen) -> dict[str, Any]:
    """Entität, Lage und Titel einer Marke, die auf der Mitte eines Anlagenteils sitzt."""
    return {
        "entity": entity,
        "left": _pct(mitte, rahmen.breite),
        "top": _pct(y, HOEHE),
        "titel": titel,
    }


def _stichleitungen(art: str) -> dict[str, str]:
    """Die beiden senkrechten Stichleitungen eines Anlagenteils.

    Sie strömen nur, solange **seine** Pumpe fördert – daran sieht man, wohin die
    Wärme gerade geht. Die waagrechten Leitungen strömen dagegen immer, sobald
    irgendwo etwas läuft: Dort steht das Wasser ja auch nicht still.
    """
    oben, unten = KANTEN_JE_ART.get(art, KANTEN_STANDARD)
    return {
        "vorlauf_top": _pct(VORLAUF_Y, HOEHE),
        "vorlauf_hoehe": _pct(oben - VORLAUF_Y, HOEHE),
        "ruecklauf_top": _pct(unten, HOEHE),
        "ruecklauf_hoehe": _pct(RUECKLAUF_Y - unten, HOEHE),
    }


def _stelle(x: float, y: float, rahmen: Rahmen) -> dict[str, str]:
    """Position einer Marke innerhalb eines Anlagenteils."""
    return {"left": _pct(x, rahmen.breite), "top": _pct(y, HOEHE)}


def _pumpe(modul: dict[str, Any], mitte: float, rahmen: Rahmen) -> dict[str, Any]:
    """Die Pumpe sitzt im Rücklauf, unterhalb ihres Anlagenteils."""
    puffer = modul["art"] == "puffer"
    return {
        **_marke(modul["pumpe"], mitte, RUECKLAUF_Y, modul["titel"], rahmen),
        **_stichleitungen(modul["art"]),
        # Ein Speicher strömt in beide Richtungen: Seine eigene Pumpe lädt ihn,
        # entnommen wird ihm von den Pumpen der Verbraucher – und dabei dreht
        # die Ladepumpe nicht.
        "entnahme": list(rahmen.entnahme) if puffer else [],
        # Eine Quelle lädt den Speicher, ohne dass seine Ladepumpe fördert. Ohne
        # sie stünde die Stichleitung still, während der Speicher „lädt" anzeigt.
        "quellen": list(rahmen.lieferungen) if puffer else [],
        "erzeuger": modul["art"] in STROEMT_WIE_ERZEUGER,
    }


def _strang(entity: str, modul: dict[str, Any], mitte: float, rahmen: Rahmen, **extra) -> dict:
    """Nur die Leitung eines Erzeugers, ohne drehende Pumpenmarke."""
    return {
        **_marke(entity, mitte, RUECKLAUF_Y, modul["titel"], rahmen),
        **extra,
        "erzeuger": True,
        **_stichleitungen(modul["art"]),
    }


def _kesselstrang(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Die Leitung eines Kessels ohne eigene Pumpe.

    Sein Wasser bewegt die Pufferladepumpe. Nur die Leitung, keine Pumpenmarke:
    An dieser Stelle sitzt keine Pumpe.
    """
    ladepumpe = next((m["pumpe"] for m in module if m["art"] == "puffer" and m.get("pumpe")), None)
    # Am Hybridmanager strömt nur der Erzeuger, der Leistung bringt; die
    # Ladepumpe liefe auch für den, der gerade steht.
    hybrid = any(m["art"] == "hybridmanager" for m in module)
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        # Eine Quelle, die als Erzeuger steht, treibt ihren Strang selbst.
        if modul["art"] != "kessel" or modul.get("pumpe") or modul.get("lieferung"):
            continue
        antrieb = modul.get("leistung") if hybrid else ladepumpe
        if antrieb:
            ergebnis.append(_strang(antrieb, modul, _mitte(platz), rahmen, nur_strang=True))
    return ergebnis


def pumpen(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Die Pumpen und die Stränge der Erzeuger.

    Eine Wärmequelle führt keinen Pumpendatenpunkt, speist aber ein. Stichleitung,
    Lampe und Laufrad hängen deshalb an ihrer Wärmelieferung.
    """
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        mitte = _mitte(platz)
        if modul.get("pumpe"):
            ergebnis.append(_pumpe(modul, mitte, rahmen))
        if modul.get("lieferung") and angeschlossen(modul):
            ergebnis.append(
                _strang(
                    modul["lieferung"],
                    modul,
                    mitte,
                    rahmen,
                    nur_strang=not modul.get("quellenpumpe"),
                )
            )
    return ergebnis + _kesselstrang(module, rahmen)


def waerme(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Die Wärme im Bauteil einer Quelle, solange sie liefert.

    Sie sagt, dass die Quelle arbeitet, ohne eine Temperatur zu behaupten.
    """
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        if not modul.get("lieferung"):
            continue
        flaeche = waermeflaeche(modul["art"], modul.get("zeichnung"))
        if flaeche is None:
            continue
        ergebnis.append(
            {
                "entity": modul["lieferung"],
                **_stelle(_links(platz) + flaeche["x"], flaeche["y"], rahmen),
                "breite": _pct(flaeche["breite"], rahmen.breite),
                "hoehe": _pct(flaeche["hoehe"], HOEHE),
                "ecke": f"{_pct(flaeche['ecke'], flaeche['breite'])} / "
                f"{_pct(flaeche['ecke'], flaeche['hoehe'])}",
                "dreh": flaeche["dreh"],
                "titel": modul["titel"],
            }
        )
    return ergebnis


def _lampe(entity: str, punkt: tuple[float, float, float], links: float, rahmen: Rahmen) -> dict:
    """Die gemeinsamen Felder einer Betriebslampe: Lage und Größe."""
    lx, ly, lr = punkt
    return {
        "entity": entity,
        **_stelle(links + lx, ly, rahmen),
        "groesse": _pct(2 * lr, rahmen.breite),
    }


def lampen_der_erzeuger(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Die Betriebslampen der Wärmequellen und der Kessel.

    Die Lampe des Kessels sitzt über dem gezeichneten roten Punkt. Sie leuchtet
    grün, solange der Erzeuger läuft, und deckt das Rot dabei ab.
    """
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        links = _links(platz)
        if modul.get("lieferung"):
            punkt = lampenpunkt(modul["art"], modul.get("kesselart"), modul.get("zeichnung"))
            if punkt is not None:
                lampe = _lampe(modul["lieferung"], punkt, links, rahmen)
                # Eine Quelle, die als Erzeuger steht, zeigt ihren Betrieb wie dieser.
                zweck = "erzeuger" if modul["art"] == "kessel" else "quelle"
                lampe.update({"art": "betrieb", "zweck": zweck, "titel": modul["titel"]})
                ergebnis.append(lampe)
        if modul["art"] != "kessel":
            continue
        leistung, ersatz = modul.get("leistung"), modul.get("brennkammer")
        if not (leistung or ersatz):
            continue
        punkt = kessellampe(modul.get("kesselart"), modul.get("zeichnung"))
        if punkt is not None:
            lampe = _lampe(leistung, punkt, links, rahmen)
            ergebnis.append(
                {
                    "entity": leistung,
                    "ersatz": ersatz,
                    "ersatz_min": BRENNKAMMER_KALT,
                    "left": lampe["left"],
                    "top": lampe["top"],
                    "groesse": lampe["groesse"],
                    "art": "betrieb",
                    "zweck": "erzeuger",
                    "titel": modul["titel"],
                }
            )
    return ergebnis


# Rohwerte des Vorratsbehälters (`39/76`) und ihre Stufe im Bild.
BEHAELTER_STUFEN = {0: "fehler", 1: "leer", 2: "teil", 3: "voll"}


def _fuellflaeche(
    entity: str, modul: dict[str, Any], flaeche: dict[str, Any], links: float, rahmen: Rahmen
) -> dict[str, Any]:
    """Lage und Bild der Fläche, die sich im Vorratsbehälter füllt."""
    return {
        "art": "behaelter",
        "entity": entity,
        "titel": modul["titel"],
        **_stelle(links + flaeche["x"], flaeche["y"], rahmen),
        "breite": _pct(flaeche["breite"], rahmen.breite),
        "hoehe": _pct(flaeche["hoehe"], HOEHE),
        "bild": flaeche["bild"],
    }


def vorrat(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Füllstand des Vorratsbehälters am Kessel, in Stufen oder in Prozent mit Zahl darüber.

    Der Behälter füllt sich nur, wo die Zeichnung seine Innenfläche markiert. Die
    Stufe folgt dem Text des Zustands; `stufen` ordnet jeden Text seiner Stufe zu.
    """
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        links = _links(platz)
        behaelter, fuellgrad = modul.get("behaelter"), modul.get("fuellgrad")
        flaeche = vorratsflaeche(modul.get("kesselart"), modul.get("zeichnung"))
        if behaelter and flaeche:
            optionen = behaelter.get("optionen") or {}
            stufen = {
                text: BEHAELTER_STUFEN[int(wert)]
                for wert, text in optionen.items()
                if str(wert).isdigit() and int(wert) in BEHAELTER_STUFEN
            }
            fuellung = _fuellflaeche(behaelter["entity_id"], modul, flaeche, links, rahmen)
            ergebnis.append({**fuellung, "stufen": stufen})
        elif fuellgrad and flaeche:
            # Ohne Füllgrad steht der Brennstoff wie in der Zeichnung bis zur festen Höhe.
            fuellung = _fuellflaeche(fuellgrad["entity_id"], modul, flaeche, links, rahmen)
            ergebnis.append({**fuellung, "anteil": True, "fest": _pct(flaeche["fest"], 1)})
        if fuellgrad:
            ergebnis.append(
                {
                    "art": "fuellgrad",
                    "entity": fuellgrad["entity_id"],
                    "titel": modul["titel"],
                    **_stelle(links + FUELLGRAD_STELLE[0], FUELLGRAD_STELLE[1], rahmen),
                }
            )
    return ergebnis


def mischer(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Der Mischer zeigt seine Stellung, nicht Bewegung.

    Ein dauernd drehendes Ventil läse sich wie eine Pumpe, und die dreht sich im
    Bild schon. Der Anzeiger schwenkt, das Stück Vorlauf darüber färbt sich wie
    der Heizkörper; ohne Vorlauftemperatur nach der Stellung.
    """
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        if not (modul.get("mischer") and modul["art"] in MISCHER_JE_ART):
            continue
        ventil, oben = MISCHER_JE_ART[modul["art"]]
        ergebnis.append(
            {
                **_marke(modul["mischer"], _mitte(platz), ventil, modul["titel"], rahmen),
                "groesse": _pct(MISCHER_MARKE, rahmen.breite),
                # Das Stück Vorlauf zwischen Leitung und Ventil.
                "stutzen_top": _pct(VORLAUF_Y, HOEHE),
                "stutzen_hoehe": _pct(oben - VORLAUF_Y, HOEHE),
                "vorlauf": modul.get("vorlauf") if modul["art"] == "heizkreis" else None,
                "kalt": HEIZKOERPER_KALT,
                "heiss": HEIZKOERPER_HEISS,
            }
        )
    return ergebnis


def heizkoerper(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Der Heizkörper färbt sich nach dem, was durch ihn fließt.

    Kalt in der Farbe des Rücklaufs, heiß in der des Vorlaufs. Ohne gemessene
    Vorlauftemperatur bleibt es bei der Zeichnung.
    """
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        if not (modul["art"] == "heizkreis" and modul.get("vorlauf")):
            continue
        ergebnis.append(
            {
                "entity": modul["vorlauf"],
                **_stelle(_links(platz) + HEIZKOERPER_X, HEIZKOERPER_Y, rahmen),
                "breite": _pct(HEIZKOERPER_BREITE, rahmen.breite),
                "hoehe": _pct(HEIZKOERPER_HOEHE, HOEHE),
                # Anteile der Ebenenbreite, nicht Bildpunkte – siehe HEIZKOERPER_GLIED.
                "glied": _pct(HEIZKOERPER_GLIED, HEIZKOERPER_BREITE, 4),
                "raster": _pct(HEIZKOERPER_RASTER, HEIZKOERPER_BREITE, 4),
                "glanz_von": _pct(HEIZKOERPER_GLANZ_VON, HEIZKOERPER_BREITE, 4),
                "glanz_bis": _pct(HEIZKOERPER_GLANZ_BIS, HEIZKOERPER_BREITE, 4),
                "anzahl": HEIZKOERPER_ANZAHL,
                "kalt": HEIZKOERPER_KALT,
                "heiss": HEIZKOERPER_HEISS,
                "titel": modul["titel"],
            }
        )
    return ergebnis


def brenner(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Das Glutbett des Wärmeerzeugers, das mitgeht, solange er Leistung bringt.

    Maßgeblich ist die Kesselleistung: Die Betriebsphase heißt auf jeder Baureihe
    anders, eine Zahl über null nicht. Fehlt die Leistung, dient die
    Brennkammertemperatur als Ersatzskala – dort heißt kalt 100 °C und voll 500 °C.
    """
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        # Die Wärmepumpe verbrennt nichts; ihren Betrieb zeigen Lüfter und Lampe.
        if modul["art"] != "kessel" or modul.get("kesselart") == "waermepumpe":
            continue
        leistung, ersatz = modul.get("leistung"), modul.get("brennkammer")
        if not (leistung or ersatz):
            continue
        ergebnis.append(
            {
                "entity": leistung,
                "ersatz": ersatz,
                "ersatz_min": BRENNKAMMER_KALT,
                "ersatz_max": BRENNKAMMER_HEISS,
                **_stelle(_mitte(platz), GLUTBETT_Y, rahmen),
                "breite": _pct(GLUTBETT_BREITE, rahmen.breite),
                "titel": modul["titel"],
            }
        )
    return ergebnis


def pumpenmodule(module: list[dict[str, Any]], rahmen: Rahmen) -> tuple[Ebene, Ebene]:
    """Die Lampen des Pumpen-/Relaismoduls am Analog-Sollwert, die Übergabe an der Drehzahl.

    Ohne `0/22` Pumpensteuerung Drehzahl folgt auch die Übergabe der Anforderung. Das
    gezeichnete Laufrad steht still; darüber liegt ein eigenes, das sich dreht.
    """
    lampen: Ebene = []
    uebergabe: Ebene = []
    for platz, modul in enumerate(module):
        if modul["art"] != "pumpenmodul":
            continue
        entitaeten = modul.get("entitaeten") or []
        soll = finde(entitaeten, ANALOG_SOLLWERT, "analog_setpoint")
        if soll is None:
            continue
        drehzahl = next((e for e in entitaeten if traegt(e, ("pump_speed",))), None)
        x = _links(platz)
        for punkt in (*ZSP_KLEMMEN, ZSP_BETRIEBSLAMPE):
            lampe = _lampe(soll["entity_id"], punkt, x, rahmen)
            lampe.update(
                {
                    "art": "betrieb" if punkt == ZSP_BETRIEBSLAMPE else "klemme",
                    "zweck": "anforderung",
                    "titel": modul["titel"],
                }
            )
            lampen.append(lampe)
        gx, gy, gb, gh = ZSP_GEHAEUSE
        px, py, pr = ZSP_PUMPE
        uebergabe.append(
            {
                "entity": (drehzahl or soll)["entity_id"],
                # Nur neben einer Drehzahl: die Temperatur, die das Modul anfordert.
                "soll": soll["entity_id"] if drehzahl else None,
                **_stelle(x + gx, gy, rahmen),
                "breite": _pct(gb, rahmen.breite),
                "hoehe": _pct(gh, HOEHE),
                "ecke": f"{_pct(12, gb)} / {_pct(12, gh)}",
                "rad_left": _pct(x + px, rahmen.breite),
                "rad_top": _pct(py, HOEHE),
                "rad_groesse": _pct(2 * pr, rahmen.breite),
                "titel": modul["titel"],
            }
        )
    return lampen, uebergabe


def luefter(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Der Lüfter der Wärmepumpe: Er leuchtet und dreht sich, solange sie Leistung bringt.

    Eine fremde Wärmepumpe meldet statt der Leistung ihre Wärmelieferung. Nur über
    der eigenen Zeichnung; eine von Hand gewählte hat den Lüfter woanders.
    """
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        if not (modul["art"] == "kessel" and modul.get("kesselart") == "waermepumpe"):
            continue
        betrieb = modul.get("leistung") or modul.get("lieferung")
        if not betrieb or modul.get("zeichnung") not in (None, "kessel-waermepumpe"):
            continue
        x = _links(platz)
        lx, ly, gitter, fluegel = WP_LUEFTER
        ergebnis.append(
            {
                "entity": betrieb,
                **_stelle(x + lx - gitter, ly - gitter, rahmen),
                "breite": _pct(2 * gitter, rahmen.breite),
                "hoehe": _pct(2 * gitter, HOEHE),
                "rad_left": _pct(x + lx, rahmen.breite),
                "rad_top": _pct(ly, HOEHE),
                "rad_groesse": _pct(2 * fluegel, rahmen.breite),
                "titel": modul["titel"],
            }
        )
    return ergebnis


def _leistungen(module: list[dict[str, Any]], waermepumpe: bool) -> list[str]:
    return [
        m["leistung"]
        for m in module
        if m["art"] == "kessel" and m.get("leistung") and m["waermepumpe"] == waermepumpe
    ]


def hybrid(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Das Ventil des Hybridmanagers: Es leuchtet zum Erzeuger hin, der gerade Leistung bringt.

    Laufen beide, leuchten beide Eingänge. Die Stellung `50/45` ist nicht belegt.
    """
    ergebnis: Ebene = []
    kessel, waermepumpe = _leistungen(module, False), _leistungen(module, True)
    rollen = {"kessel": kessel, "waermepumpe": waermepumpe, "ausgang": kessel + waermepumpe}
    for platz, modul in enumerate(module):
        if modul["art"] != "hybridmanager" or modul.get("zeichnung") not in (None, "hybridmanager"):
            continue
        x = _links(platz)
        teile = [
            {
                "rolle": rolle,
                "form": spitze,
                "entities": rollen[rolle],
                **_stelle(x + dx, dy, rahmen),
                "breite": _pct(breite, rahmen.breite),
                "hoehe": _pct(hoehe, HOEHE),
            }
            for rolle, (dx, dy, breite, hoehe, spitze) in HYBRID_DREIECKE.items()
        ]
        teile += [
            {
                "rolle": rolle,
                "form": "lampe",
                "entities": rollen[rolle],
                **_stelle(x + lx, ly, rahmen),
                "breite": _pct(2 * lr, rahmen.breite),
            }
            for rolle, (lx, ly, lr) in HYBRID_LAMPEN.items()
        ]
        betriebsart = finde(modul.get("entitaeten") or [], r"^betriebsart$")
        vx, vy, vb, vh = HYBRID_VENTIL
        ergebnis.append(
            {
                "titel": modul["titel"],
                "entity": betriebsart["entity_id"] if betriebsart else None,
                "ventil": {
                    **_stelle(x + vx, vy, rahmen),
                    "breite": _pct(vb, rahmen.breite),
                    "hoehe": _pct(vh, HOEHE),
                },
                "teile": teile,
            }
        )
    return ergebnis


def schichtung(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Der eingefärbte Inhalt von Puffer und Boiler.

    Beide laufen über dieselbe Ebene: Der Puffer hat zwei Fühler und zeigt damit
    eine Schichtung, der Boiler einen und wird gleichmäßig eingefärbt.
    """
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        masse = SPEICHER_ARTEN.get(modul["art"])
        if masse is None:
            continue
        oben, unten = speicherfuehler(modul)
        if oben is None:
            continue
        ergebnis.append(
            {
                "oben": oben,
                "unten": unten,
                # Ein gemessener mittlerer Fühler ersetzt die gemittelte Farbe dazwischen.
                "mitte": modul.get("mitte") if unten else None,
                "beladegrad": modul.get("beladegrad"),
                **_stelle(_links(platz) + masse["x"], masse["y"], rahmen),
                "breite": _pct(masse["breite"], rahmen.breite),
                "hoehe": _pct(masse["hoehe"], HOEHE),
                # Der Eckradius als Anteil je Achse – sonst verzieht er sich,
                # sobald die Karte das Bild skaliert.
                "ecke": f"{_pct(masse['ecke'], masse['breite'])} / "
                f"{_pct(masse['ecke'], masse['hoehe'])}",
                "kalt": masse["kalt"],
                "heiss": masse["heiss"],
                # Ohne Messwerte trägt die Fläche denselben Verlauf, den die
                # Zeichnung sonst selbst gemalt hätte.
                "grund": masse["grund"],
                "titel": modul["titel"],
            }
        )
    return ergebnis


def _erzeugertemperatur(modul: dict[str, Any]) -> str | None:
    """Die Temperatur eines Wärmeerzeugers; an der Wärmepumpe ist es der Vorlauf."""
    return modul["fuehler"].get("Vorlauf" if modul["waermepumpe"] else "Kessel")


def _erzeugertemperaturen(module: list[dict[str, Any]]) -> list[str]:
    """Die Temperaturen aller Wärmeerzeuger.

    Ohne sie ließe sich nicht sagen, ob die laufende Ladepumpe wirklich Wärme in
    den Puffer bringt oder nur umwälzt.
    """
    return [
        temperatur
        for m in module
        if m["art"] == "kessel" and (temperatur := _erzeugertemperatur(m))
    ]


def speicher(module: list[dict[str, Any]], rahmen: Rahmen) -> Ebene:
    """Ob der Puffer gerade lädt oder entlädt.

    „Lädt" braucht eine fördernde Ladepumpe und einen Erzeuger, der wärmer ist als der
    untere Bereich. Läuft zugleich ein Verbraucher, bleibt es bei „lädt".
    """
    erzeuger = _erzeugertemperaturen(module)
    # Ein Puffer ohne eigene Pumpe wird von den Kesselpumpen geladen; jede zählt mit der Temperatur ihres Kessels.
    kesselpumpen = [
        [m["pumpe"], _erzeugertemperatur(m)]
        for m in module
        if m["art"] == "kessel" and m.get("pumpe")
    ]
    ergebnis: Ebene = []
    for platz, modul in enumerate(module):
        if modul["art"] != "puffer":
            continue
        ergebnis.append(
            {
                "laden": modul.get("pumpe"),
                "kesselpumpen": [] if modul.get("pumpe") else kesselpumpen,
                "quellen": list(rahmen.lieferungen),
                "kessel": erzeuger,
                "oben": modul["fuehler"].get("oben"),
                "unten": modul["fuehler"].get("unten"),
                "toleranz": LADE_TOLERANZ,
                "entnahme": list(rahmen.entnahme),
                **_stelle(_mitte(platz), SPEICHER_Y, rahmen),
                # Mit drei Zahlen am Puffer weicht das Wort der mittleren nach oben aus.
                "mitte": modul.get("mitte"),
                "top_drei": _pct(SPEICHER_DREI_Y, HOEHE),
                "titel": modul["titel"],
            }
        )
    return ergebnis


def leitungen(rahmen: Rahmen) -> dict[str, str]:
    """Lage der beiden Leitungen in Prozent des Bildes.

    Die Oberfläche legt darüber eine bewegte Ebene: Ein Bild als Daten-URL kennt
    keine Zustände aus Home Assistant, es kann also nicht selbst anzeigen, ob
    etwas fließt.
    """
    return {
        "left": _pct(RAND, rahmen.breite),
        "width": _pct(
            rahmen.breite - 2 * RAND if rahmen.rohre is None else rahmen.rohre, rahmen.breite
        ),
        "vorlauf_top": _pct(VORLAUF_Y, HOEHE),
        "ruecklauf_top": _pct(RUECKLAUF_Y, HOEHE),
    }
