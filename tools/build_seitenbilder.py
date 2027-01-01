"""Bilder der Oberfläche für die Projektseite: Geräte, Ausschnitte und bewegtes Schaubild, hell und dunkel.

Aufgenommen wird das echte Panel mit der Beispielanlage, wie in `build_panel_rundgang.py`.

    python tools/build_seitenbilder.py [--sprache en] [--nur uebersicht]

Voraussetzung sind Home Assistant samt Frontend-Paket und Playwright mit Chrome, Edge oder Chromium.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import shutil
import tempfile

from beispielanlage import KOMPONENTE, SPRACHEN, WURZEL
import build_panel_rundgang as rundgang

ZIEL = WURZEL / "docs" / "assets" / "bilder"
GERAETE = {"computer": (1280, 800), "tablet": (820, 1180), "handy": (390, 844)}
PUFFER = {"de": "Puffer", "en": "Buffer", "nl": "Buffer"}
HEIZKREIS = {"de": "Erdgeschoss", "en": "Ground floor", "nl": "Begane grond"}
TOENE = ("hell", "dunkel")
SCHRIFT = {"hell": "#141c27", "dunkel": "#f3f6fa"}
# Das Schaubild samt Stil und aufgelösten Farben. Auf einer eigenen Seite baut es das Panel
# während der Aufnahme nicht um. Erst ab einer gewissen Breite stehen die Werte im Bild.
SCHAUBILD = """() => {
  let bild = null;
  const suche = wurzel => {
    for (const e of wurzel.querySelectorAll("*")) {
      if (!bild && e.matches(".schaubild-strang")) bild = e;
      if (e.shadowRoot) suche(e.shadowRoot);
    }
  };
  suche(document);
  const wurzel = bild.getRootNode();
  const regeln = blatt => [...blatt.cssRules].map(r => r.cssText).join("\\n");
  const stil = [...wurzel.querySelectorAll("style")].map(e => e.textContent)
    .concat([...(wurzel.adoptedStyleSheets || [])].map(regeln)).join("\\n");
  const werte = getComputedStyle(bild);
  const namen = new Set([...(stil + bild.outerHTML).matchAll(/var\\((--[\\w-]+)/g)].map(m => m[1]));
  const farben = [...namen].filter(n => werte.getPropertyValue(n))
    .map(n => n + ":" + werte.getPropertyValue(n).replaceAll('"', "'")).join(";");
  const namen_ = [...bild.querySelectorAll(".fluss.senkrecht.vorlauf")]
    .map(e => `<b class="teilname" style="left:${e.style.left}">${e.dataset.teil}</b>`).join("");
  return { html: bild.outerHTML, stil, farben, namen: namen_ };
}"""
SCHAUBILDSEITE = """<!doctype html><meta charset="utf-8"><body style="margin:0">
<div id="halter" style="display:block;width:1200px;height:472px;min-height:0;padding:0;overflow:hidden;background:none;container-type:inline-size;color:{schrift}"><template shadowrootmode="open"><style>{stil}</style>
<div class="bild" style="width:600px;height:236px;overflow:hidden;transform:scale(2);transform-origin:0 0;font-family:system-ui,sans-serif;{farben}">{html}</div>
</template></div>"""
# Am Handy ist das Schaubild ein Drittel so breit. Zahlen und Namen sind dafür größer.
SCHMAL = """
.schaubild .marke-wert { font-size: 17px !important; padding: .1em .4em; }
.schaubild .speicher { font-size: 14px !important; padding: 0 .6em; }
.schaubild .marke-name, .strang-schrift img { display: none !important; }
.teilname { position: absolute; top: 90%; transform: translateX(-50%); font-size: 17px; font-weight: 600; }
"""
SCHAUBILDFASSUNGEN = {"": "", "-schmal": SCHMAL}
# Alle Bewegungen auf denselben Anteil ihrer Dauer, damit die Schleife ohne Sprung schließt.
# Kurze Bewegungen laufen je Durchgang zweimal.
STELLEN = """anteil => {
  for (const bewegung of document.querySelector("#halter").shadowRoot.getAnimations()) {
    const dauer = bewegung.effect.getComputedTiming().duration;
    bewegung.pause();
    bewegung.currentTime = ((dauer < 1500 ? anteil * 2 : anteil) % 1) * dauer;
  }
}"""
FILMBILDER = 44
# Reiter und die Geräte, in deren Rahmen die Startseite ihn zeigt
ANSICHTEN = {
    "uebersicht": ("computer",),
    "steuerung": ("handy",),
    "automatik": ("computer", "tablet"),
    "wartung": (),
    "zeitprogramme": (),
}
# Einzelne Karten: Name des Bilds, Breite des Fensters und Stelle der Karte im Reiter
AUSSCHNITTE = {
    "wartung": (("pflege", 390, 1),),
    "zeitprogramme": (("zeitprogramm", 620, 0), ("zeitprogramm-schmal", 390, 0)),
}
# Der Rand der Karte gehört nicht ins Bild.
RAND = 6


def _kennwert(art: str, wert: float, stufe: str, angaben: dict, **weiteres) -> dict:
    """Ein Kennwert in der Form, in der `befund/` ihn an das Panel gibt."""
    leer = {"grund": None, "fortschritt": None, "vergleich": {}, "entity": None, "quelle": None}
    grund = {"art": art, "status": "unauffaellig", "wert": wert, "einheit": "d", "stufe": stufe}
    return grund | leer | {"eingabe": None, "angaben": angaben} | weiteres


def wartung() -> dict:
    """Pflege und Vorrat der Beispielanlage; die Reststunden sind die ihrer Sensoren."""

    def pflege(art: str, rest: int, tage: int, datum: str, zuletzt: str) -> dict:
        angaben = {"rest_h": rest, "zuletzt": zuletzt, "erledigt": [], "datum": datum}
        eingabe = {"art": "datum", "entity": f"date.{art}", "pflege": art}
        return _kennwert(f"pflege_{art}", tage, "belastbar", angaben, eingabe=eingabe)

    vorrat = {
        "bestand": 21.0,
        "voll": 30.0,
        "voll_seit": "2026-10-20",
        "einheit": "Srm",
        "je_tag": 0.21,
        "lieferungen": [],
        "kosten": {},
        "datum": "2027-03-26",
    }
    # Die Beispielanlage kennt keine Gerätekennung; ohne sie finden Pflege und Restlaufzeit zueinander.
    abschnitte = {
        "pflege": [
            pflege("asche", 62, 6, "2026-12-22", "2026-11-28"),
            pflege("hauptreinigung", 310, 28, "2027-01-13", "2026-10-12"),
            pflege("wartung", 780, 71, "2027-02-25", "2026-03-09"),
        ],
        "brennstoff": [
            _kennwert(
                "brennstoff",
                100,
                "belastbar",
                vorrat,
                eingabe={"art": "vorrat", "entity": "number.brennstoffvorrat"},
            )
        ],
    }
    return {
        "anlagen": {
            "anlage_kesselhaus": {
                "lage": {"befunde": 4, "seit": "2026-03-01", "unauffaellig": 4, "hinweise": 0},
                "abschnitte": [
                    {"art": art, "kennung": None, "titel": "PuroWIN", "befunde": befunde}
                    for art, befunde in abschnitte.items()
                ],
                "aenderungen": [],
                "zufuehrung": [],
            }
        }
    }


def seite(hell: bool, befund: dict | None = None) -> str:
    """Die Seite des Rundgangs in der verlangten Helligkeit, auf Wunsch mit Kennwerten."""
    ton = "hell" if hell else "dunkel"
    tausch = {
        "element._gebaut = false;": "element._anordnung = { einstellungen: { helligkeit: "
        + f'"{ton}", farbsatz: "heatnexus" }} }};\nelement._gebaut = false;',
        '"heatnexus/automatik": AUTOMATIK': '"heatnexus/automatik": AUTOMATIK, "heatnexus/befund": '
        + json.dumps(befund or {}),
    }
    if hell:
        tausch |= {"#0e1419": "#f4f6f9", "#e6edf3": "#141c27", "darkMode: true": "darkMode: false"}
    text = rundgang.SEITE
    for alt, neu in tausch.items():
        if text.count(alt) != 1:
            raise SystemExit(f"{alt} steht nicht genau einmal in der Seite des Rundgangs")
        text = text.replace(alt, neu)
    return text


def heizkreis_umbenennen(ordner: Path, sprache: str) -> None:
    """Der Heizkreis trägt auf der Projektseite einen Namen, den jeder versteht."""
    datei = ordner / "auftritt.js"
    text = datei.read_text(encoding="utf-8")
    text = text.replace("B-PLMi PUFFER", PUFFER[sprache])
    for alt in ("UMLZ HEIZKREIS", "UMLZ HEATING CIRCUIT"):
        text = text.replace(alt, HEIZKREIS[sprache])
    datei.write_text(text, encoding="utf-8")


def _blatt(browser, ordner: Path, ton: str, breite: int, hoehe: int):
    """Die geladene Panelseite in der verlangten Größe und Helligkeit."""
    blatt = browser.new_page(
        viewport={"width": breite, "height": hoehe},
        device_scale_factor=2,
        color_scheme="light" if ton == "hell" else "dark",
    )
    blatt.clock.set_fixed_time(rundgang.UHRZEIT)
    blatt.route("**/*", rundgang._datei_liefern(ordner))
    blatt.goto(rundgang.ADRESSE, wait_until="networkidle")
    blatt.wait_for_selector("body[data-fertig]", state="attached")
    return blatt


def _bild(roh: bytes):
    from PIL import Image

    return Image.open(io.BytesIO(roh))


def _ziel(name: str, ton: str, sprache: str) -> Path:
    return rundgang.ziel(ZIEL / f"{name}-{ton}.webp", sprache)


def geraet_aufnehmen(browser, ordner: Path, ansicht: str, geraet: str, ton: str, sprache: str):
    blatt = _blatt(browser, ordner, ton, *GERAETE[geraet])
    bild = _bild(blatt.screenshot()).convert("RGB")
    bild.save(_ziel(f"{ansicht}-{geraet}", ton, sprache), quality=86, method=6)
    blatt.close()


def ausschnitte_aufnehmen(browser, ordner: Path, ansicht: str, ton: str, sprache: str) -> None:
    for name, breite, stelle in AUSSCHNITTE.get(ansicht, ()):
        blatt = _blatt(browser, ordner, ton, breite, 1800)
        bild = _bild(blatt.locator(".karte").nth(stelle).screenshot())
        bild = bild.crop((RAND, RAND, bild.width - RAND, bild.height - RAND)).convert("RGB")
        bild.save(_ziel(name, ton, sprache), quality=88, method=6)
        blatt.close()


def schaubild_aufnehmen(browser, ordner: Path, ton: str, sprache: str) -> None:
    """Das Schaubild in Bewegung und als Standbild für Geräte mit reduzierter Bewegung."""
    panel = _blatt(browser, ordner, ton, 1500, 1400)
    # Die Werte stehen erst im Bild, wenn das Panel sie vermessen hat.
    panel.wait_for_timeout(600)
    teile = panel.evaluate(SCHAUBILD)
    panel.close()
    for endung, zusatz in SCHAUBILDFASSUNGEN.items():
        fassung = teile | {"stil": teile["stil"] + zusatz}
        if zusatz:
            ebene = '<div class="schaubild strang-schrift"'
            kopf, rest = teile["html"].split(ebene, 1)
            oeffner, inhalt = rest.split(">", 1)
            fassung["html"] = f"{kopf}{ebene}{oeffner}>{teile['namen']}{inhalt}"
        _film_aufnehmen(browser, ordner, ton, sprache, endung, fassung)


def _film_aufnehmen(browser, ordner: Path, ton: str, sprache: str, endung: str, teile: dict):
    datei = ordner / "schaubild.html"
    datei.write_text(SCHAUBILDSEITE.format(schrift=SCHRIFT[ton], **teile), encoding="utf-8")
    blatt = browser.new_page(viewport={"width": 1200, "height": 472})
    blatt.goto(datei.as_uri())
    blatt.wait_for_timeout(600)
    bilder = []
    for nummer in range(FILMBILDER):
        blatt.evaluate(STELLEN, nummer / FILMBILDER)
        bilder.append(_bild(blatt.screenshot(omit_background=True)).convert("RGBA"))
    bilder[0].save(_ziel(f"schaubild-stand{endung}", ton, sprache), quality=88, method=6)
    bilder[0].save(
        _ziel(f"schaubild-film{endung}", ton, sprache),
        save_all=True,
        append_images=bilder[1:],
        duration=50,
        loop=0,
        quality=80,
        method=3,
        allow_mixed=True,
    )
    blatt.close()


def main(sprache: str, nur: str | None) -> None:
    from playwright.sync_api import sync_playwright

    daten = rundgang.panel_daten(sprache)
    mdi = rundgang.symbolpfade(rundgang._symbolnamen(daten))
    klartexte = rundgang.presets(sprache)
    ZIEL.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright, tempfile.TemporaryDirectory() as name:
        ordner = Path(name)
        shutil.copytree(KOMPONENTE / "frontend", ordner / "frontend")
        browser = rundgang._browser(playwright)
        for ansicht, geraete in ANSICHTEN.items():
            if nur and ansicht != nur:
                continue
            auftritt = {"reiter": ansicht, "ziel": None}
            rundgang._auftritt_schreiben(ordner, daten, auftritt, mdi, klartexte, 0.4, sprache)
            heizkreis_umbenennen(ordner, sprache)
            for ton in TOENE:
                befund = wartung() if ansicht == "wartung" else None
                (ordner / "index.html").write_text(seite(ton == "hell", befund), encoding="utf-8")
                for geraet in geraete:
                    geraet_aufnehmen(browser, ordner, ansicht, geraet, ton, sprache)
                ausschnitte_aufnehmen(browser, ordner, ansicht, ton, sprache)
                if ansicht == "uebersicht":
                    schaubild_aufnehmen(browser, ordner, ton, sprache)
            print(f"geschrieben: {ansicht}")
        browser.close()


if __name__ == "__main__":
    befehl = argparse.ArgumentParser(
        description="Bilder der Oberfläche für die Projektseite aufnehmen."
    )
    befehl.add_argument("--sprache", choices=(*SPRACHEN, "nl"), default="de")
    befehl.add_argument("--nur", choices=list(ANSICHTEN))
    argumente = befehl.parse_args()
    main(argumente.sprache, argumente.nur)
