"""Die zwei Zeichnungen der LON-Anleitung: Aufbau der Bridge und Anschluss an die Klemmen des Kessels.

Aufruf: `python tools/build_lon_plan.py`. Farben und Schrift kommen aus `heatnexus.css`, deshalb stehen die
Zeichnungen als SVG im Text und folgen der hellen und dunklen Darstellung.
"""

from __future__ import annotations

from pathlib import Path

ZIEL = Path(__file__).resolve().parents[1] / "docs" / "_includes"

# Anschluss am ESP32 zu Anschluss am Baustein; die Nummern stehen so in `firmware/lon-bridge/main/leitung.c`.
EMPFANG, SENDEN, SENDER_EIN = "GPIO 34", "GPIO 25", "GPIO 26"

TEXTE = {
    "de": {
        "baustein": "RS-485",
        "aufbau": "Aufbau der Bridge",
        "aufbau_text": (
            f"3V3 geht an VCC, {EMPFANG} an RO, {SENDEN} an DI und GND an GND. {SENDER_EIN} geht über 1 Kiloohm und "
            "1 Mikrofarad in Reihe an DE. Von DE gehen 22 Kiloohm und eine Diode 1N5817 nach GND, die Kathode liegt "
            "an DE. Der Anschluss /RE liegt an GND. A, B und GND des Bausteins führen zum Kessel."
        ),
        "klemme": "Anschluss am Kessel",
        "klemme_text": (
            "GND des Bausteins geht an GND der Klemme, A an LON+ oder LON A, B an LON− oder LON B. "
            "Die Klemme mit 12 V ist nicht für die Bridge."
        ),
        "kessel": "Kessel",
        "frei": "nicht für die Bridge",
        "laenge": "unter 30 cm",
        "zum_kessel": "zum Kessel",
    },
    "en": {
        "baustein": "RS-485",
        "aufbau": "Layout of the bridge",
        "aufbau_text": (
            f"3V3 goes to VCC, {EMPFANG} to RO, {SENDEN} to DI and GND to GND. {SENDER_EIN} goes to DE through 1 kiloohm "
            "and 1 microfarad in series. From DE, 22 kiloohms and a 1N5817 diode go to GND, with the cathode at DE. "
            "The /RE connection is tied to GND. A, B and GND of the module lead to the boiler."
        ),
        "klemme": "Connection to the boiler",
        "klemme_text": (
            "GND of the module goes to GND of the terminal, A to LON+ or LON A, B to LON− or LON B. "
            "The 12 V terminal is not for the bridge."
        ),
        "kessel": "Boiler",
        "frei": "not for the bridge",
        "laenge": "under 30 cm",
        "zum_kessel": "to the boiler",
    },
}


def text(x: float, y: float, inhalt: str, klasse: str = "", anker: str = "start") -> str:
    return f'<text x="{x}" y="{y}" text-anchor="{anker}" class="{klasse}">{inhalt}</text>'


def weg(d: str, klasse: str = "") -> str:
    return f'<path class="draht {klasse}" d="{d}"/>'


def punkt(x: float, y: float, klasse: str = "") -> str:
    return f'<circle class="pin {klasse}" cx="{x}" cy="{y}" r="5"/>'


def kasten(x: float, y: float, breite: float, hoehe: float, titel: str) -> str:
    return f'<rect class="teil" x="{x}" y="{y}" width="{breite}" height="{hoehe}" rx="14"/>' + text(
        x + breite / 2, y + 28, titel, "titel", "middle"
    )


def huelle(name: str, breite: int, hoehe: int, titel: str, beschreibung: str, inhalt: str) -> str:
    return (
        f'<svg class="lonplan" viewBox="0 0 {breite} {hoehe}" role="img" aria-labelledby="{name}-t {name}-b">'
        f'<title id="{name}-t">{titel}</title><desc id="{name}-b">{beschreibung}</desc>{inhalt}</svg>'
    )


def aufbau(t: dict[str, str]) -> str:
    """Links das Board, rechts der Baustein, dazwischen die Zeitabschaltung zwischen GPIO 26 und DE."""
    links, rechts = 122, 318
    plus, ro, di, de, re, gnd = 66, 106, 146, 206, 306, 346
    teile = [kasten(6, 6, 116, 404, "ESP32"), kasten(318, 6, 96, 404, t["baustein"])]
    for y, kopf, fuss, klasse in (
        (plus, "3V3", "VCC", "plus"),
        (ro, EMPFANG, "RO", ""),
        (di, SENDEN, "DI", ""),
        (gnd, "GND", "GND", "masse"),
    ):
        teile += [
            weg(f"M{links} {y}H{rechts}", klasse),
            punkt(links, y, klasse),
            punkt(rechts, y, klasse),
        ]
        teile += [text(links - 14, y + 5, kopf, "", "end"), text(rechts + 14, y + 5, fuss)]
    for x, name, klasse in ((334, "A", "busplus"), (359, "B", "busminus"), (389, "GND", "masse")):
        teile += [weg(f"M{x} 410V436", klasse), punkt(x, 410, klasse)]
        teile.append(text(x, 394, name, "", "middle"))
    teile.append(text(414, 456, t["zum_kessel"], "wert", "end"))
    knoten_x, widerstand_x, diode_x, re_x = 222, 194, 250, 300
    teile += [
        # Reihe aus Widerstand und Kondensator
        weg(f"M{links} {de}H140M172 {de}H194M202 {de}H{rechts}"),
        f'<rect class="bauteil" x="140" y="{de - 8}" width="32" height="16" rx="3"/>',
        weg(f"M194 {de - 13}V{de + 13}M202 {de - 13}V{de + 13}", "platte"),
        text(156, de - 20, "1 kΩ", "wert", "middle"),
        text(200, de - 20, "1 µF", "wert", "middle"),
        # Von DE nach Masse: Widerstand und Diode
        weg(f"M{knoten_x} {de}V232M{widerstand_x} 232H{diode_x}"),
        weg(
            f"M{widerstand_x} 232V252M{widerstand_x} 284V{gnd}M{diode_x} 232V258M{diode_x} 276V{gnd}"
        ),
        f'<rect class="bauteil" x="{widerstand_x - 8}" y="252" width="16" height="32" rx="3"/>',
        f'<path class="bauteil voll" d="M{diode_x - 10} 276H{diode_x + 10}L{diode_x} 259Z"/>',
        weg(f"M{diode_x - 10} 258H{diode_x + 10}", "platte"),
        text(widerstand_x - 14, 273, "22 kΩ", "wert", "end"),
        text(diode_x + 15, 273, "1N5817", "wert"),
        # /RE an Masse
        weg(f"M{rechts} {re}H{re_x}V{gnd}", "masse"),
        punkt(rechts, re, "masse"),
        text(rechts + 14, re + 5, "/RE"),
        punkt(links, de),
        punkt(rechts, de),
        text(links - 14, de + 5, SENDER_EIN, "", "end"),
        text(rechts + 14, de + 5, "DE"),
    ]
    teile += [
        f'<circle class="knoten" cx="{x}" cy="{y}" r="3.5"/>'
        for x, y in (
            (knoten_x, de),
            (knoten_x, 232),
            (widerstand_x, gnd),
            (diode_x, gnd),
            (re_x, gnd),
        )
    ]
    return huelle("lon-aufbau", 420, 462, t["aufbau"], t["aufbau_text"], "".join(teile))


def klemme(t: dict[str, str]) -> str:
    """Drei Adern vom Baustein zur LON-Klemme; die Klemme mit 12 V steht daneben und gehört nicht dazu."""
    links, rechts = 112, 262
    teile = [kasten(6, 6, 106, 244, t["baustein"]), kasten(262, 6, 152, 244, t["kessel"])]
    for y, kopf, fuss, klasse in (
        (118, "GND", "GND", "masse"),
        (164, "A", "LON+ / LON A", "busplus"),
        (210, "B", "LON− / LON B", "busminus"),
    ):
        teile += [
            weg(f"M{links} {y}H{rechts}", klasse),
            punkt(links, y, klasse),
            punkt(rechts, y, klasse),
        ]
        teile += [text(links - 14, y + 5, kopf, "", "end"), text(rechts + 14, y + 5, fuss)]
    teile += [
        punkt(rechts, 72, "frei"),
        text(rechts + 14, 77, "12 V", "leise"),
        text(rechts - 14, 77, t["frei"], "wert", "end"),
        weg(f"M{links} 232V246M{rechts} 232V246M{links} 239H{rechts}", "mass"),
        '<rect class="grund" x="142" y="228" width="90" height="22"/>',
        text((links + rechts) / 2, 244, t["laenge"], "wert", "middle"),
    ]
    return huelle("lon-klemme", 420, 256, t["klemme"], t["klemme_text"], "".join(teile))


def dateien() -> dict[str, str]:
    """Je Zeichnung eine Datei mit beiden Sprachen."""
    return {
        name: "{::nomarkdown}\n<figure class=\"zeichnung\">{% if page.sprache == 'en' %}"
        + f"{bauen(TEXTE['en'])}{{% else %}}{bauen(TEXTE['de'])}{{% endif %}}</figure>\n{{:/nomarkdown}}\n"
        for name, bauen in (("lon_aufbau.html", aufbau), ("lon_klemme.html", klemme))
    }


if __name__ == "__main__":
    for name, inhalt in dateien().items():
        (ZIEL / name).write_text(inhalt, encoding="utf-8", newline="\n")
