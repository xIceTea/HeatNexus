"""Bilder der Oberfläche für die Projektseite: Computer, Tablet und Handy, hell und dunkel.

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
# Nur diese beiden Breiten zeigen das Schaubild allein.
SCHAUBILD = ("computer", "handy")
PUFFER = {"de": "Puffer", "en": "Buffer"}
HEIZKREIS = {"de": "Erdgeschoss", "en": "Ground floor"}
# Das Schaubild steht ohne Karte auf der Fläche der Projektseite (`--flaeche` in heatnexus.css).
FLAECHE = {"hell": "#f5f6f8", "dunkel": "#1d2838"}
NUR_SCHAUBILD = """(karte, farbe) => {
  for (const kind of [...karte.children]) if (!kind.querySelector(".schaubild") && !kind.matches(".schaubild")) kind.remove();
  Object.assign(karte.style, { background: farbe, border: "0", boxShadow: "none", borderRadius: "0", padding: "0", minHeight: "0", height: "auto", alignSelf: "start" });
  document.body.style.background = farbe;
}"""
# Reiter und die Geräte, in deren Rahmen die Startseite ihn zeigt
ANSICHTEN = {
    "uebersicht": ("computer",),
    "steuerung": ("handy",),
    "automatik": ("computer", "tablet", "handy"),
    "wartung": ("handy",),
    "zeitprogramme": ("handy",),
}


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


def aufnehmen(browser, ordner: Path, ansicht: str, geraet: str, ton: str) -> dict[str, bytes]:
    """Die Ansicht auf einem Gerät; aus der Übersicht kommt zusätzlich das Schaubild allein."""
    breite, hoehe = GERAETE[geraet]
    kontext = browser.new_context(
        viewport={"width": breite, "height": hoehe},
        device_scale_factor=2,
        color_scheme="light" if ton == "hell" else "dark",
    )
    try:
        blatt = kontext.new_page()
        blatt.clock.set_fixed_time(rundgang.UHRZEIT)
        blatt.route("**/*", rundgang._datei_liefern(ordner))
        blatt.goto(rundgang.ADRESSE, wait_until="networkidle")
        blatt.wait_for_selector("body[data-fertig]", state="attached")
        aufnahmen = {ansicht: blatt.screenshot()} if geraet in ANSICHTEN[ansicht] else {}
        if ansicht == "uebersicht":
            blatt.set_viewport_size(
                {"width": 1500 if geraet == "computer" else breite, "height": 1400}
            )
            blatt.wait_for_timeout(300)
            karte = blatt.locator(".karte:has(.schaubild)").first
            karte.evaluate(NUR_SCHAUBILD, FLAECHE[ton])
            aufnahmen["schaubild"] = karte.screenshot()
        return aufnahmen
    finally:
        kontext.close()


def speichern(roh: bytes, name: str, sprache: str) -> None:
    from PIL import Image

    bild = Image.open(io.BytesIO(roh)).convert("RGB")
    if name.startswith("schaubild"):
        # Unten bleibt sonst eine Haarlinie der Karte stehen.
        bild = bild.crop((0, 0, bild.width, bild.height - 6))
    bild.save(rundgang.ziel(ZIEL / name, sprache), quality=86, method=6)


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
            for ton in FLAECHE:
                befund = wartung() if ansicht == "wartung" else None
                (ordner / "index.html").write_text(seite(ton == "hell", befund), encoding="utf-8")
                for geraet in SCHAUBILD if ansicht == "uebersicht" else geraete:
                    for bild, roh in aufnehmen(browser, ordner, ansicht, geraet, ton).items():
                        speichern(roh, f"{bild}-{geraet}-{ton}.webp", sprache)
            print(f"geschrieben: {ansicht}")
        browser.close()


if __name__ == "__main__":
    befehl = argparse.ArgumentParser(
        description="Bilder der Oberfläche für die Projektseite aufnehmen."
    )
    befehl.add_argument("--sprache", choices=SPRACHEN, default="de")
    befehl.add_argument("--nur", choices=list(ANSICHTEN))
    argumente = befehl.parse_args()
    main(argumente.sprache, argumente.nur)
