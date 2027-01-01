"""Bilder der Oberfläche für die Projektseite: Computer und Handy, hell und dunkel.

Aufgenommen wird das echte Panel mit der Beispielanlage, wie in `build_panel_rundgang.py`.

    python tools/build_seitenbilder.py [--sprache en] [--nur uebersicht]

Voraussetzung sind Home Assistant samt Frontend-Paket und Playwright mit einem installierten Chrome.
"""

from __future__ import annotations

import argparse
import http.server
import io
import os
from pathlib import Path
import shutil
import tempfile
import threading

from beispielanlage import KOMPONENTE, SPRACHEN, WURZEL
import build_panel_rundgang as rundgang

ZIEL = WURZEL / "docs" / "assets" / "bilder"
GERAETE = {"computer": (1280, 800), "handy": (390, 844)}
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
    "automatik": ("computer", "handy"),
    "wartung": ("handy",),
    "zeitprogramme": ("handy",),
}


def seite(hell: bool) -> str:
    """Die Seite des Rundgangs in der verlangten Helligkeit."""
    ton = "hell" if hell else "dunkel"
    tausch = {
        "element._gebaut = false;": "element._anordnung = { einstellungen: { helligkeit: "
        + f'"{ton}", farbsatz: "heatnexus" }} }};\nelement._gebaut = false;',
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


def main(sprache: str, nur: str | None) -> None:
    from PIL import Image
    from playwright.sync_api import sync_playwright

    daten = rundgang.panel_daten(sprache)
    mdi = rundgang.symbolpfade(rundgang._symbolnamen(daten))
    klartexte = rundgang.presets(sprache)
    ZIEL.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as name, sync_playwright() as p:
        ordner = Path(name)
        shutil.copytree(KOMPONENTE / "frontend", ordner / "frontend")
        vorher = os.getcwd()
        os.chdir(ordner)
        browser = p.chromium.launch(channel="chrome")
        try:
            with http.server.ThreadingHTTPServer(("127.0.0.1", 0), rundgang._Stiller) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                adresse = f"http://127.0.0.1:{server.server_address[1]}/index.html"
                for ansicht, geraete in ANSICHTEN.items():
                    if nur and ansicht != nur:
                        continue
                    auftritt = {"reiter": ansicht, "ziel": None}
                    rundgang._auftritt_schreiben(
                        ordner, daten, auftritt, mdi, klartexte, 0.4, sprache
                    )
                    heizkreis_umbenennen(ordner, sprache)
                    for ton in ("hell", "dunkel"):
                        (ordner / "index.html").write_text(seite(ton == "hell"), encoding="utf-8")
                        for geraet, (breite, hoehe) in GERAETE.items():
                            if geraet not in geraete and ansicht != "uebersicht":
                                continue
                            kontext = browser.new_context(
                                viewport={"width": breite, "height": hoehe},
                                device_scale_factor=2,
                                color_scheme="light" if ton == "hell" else "dark",
                            )
                            blatt = kontext.new_page()
                            blatt.goto(adresse, wait_until="networkidle")
                            blatt.wait_for_timeout(900)
                            aufnahmen = {ansicht: blatt.screenshot()} if geraet in geraete else {}
                            if ansicht == "uebersicht":
                                blatt.set_viewport_size(
                                    {
                                        "width": 1500 if geraet == "computer" else breite,
                                        "height": 1400,
                                    }
                                )
                                blatt.wait_for_timeout(300)
                                karte = blatt.locator(".karte:has(.schaubild)").first
                                karte.evaluate(NUR_SCHAUBILD, FLAECHE[ton])
                                aufnahmen["schaubild"] = karte.screenshot()
                            for name_bild, roh in aufnahmen.items():
                                bild = Image.open(io.BytesIO(roh)).convert("RGB")
                                if name_bild == "schaubild":
                                    # Unten bleibt sonst eine Haarlinie der Karte stehen.
                                    bild = bild.crop((0, 0, bild.width, bild.height - 6))
                                datei = rundgang.ziel(
                                    ZIEL / f"{name_bild}-{geraet}-{ton}.webp", sprache
                                )
                                bild.save(datei, quality=86, method=6)
                            kontext.close()
                    print(f"geschrieben: {ansicht}")
                server.shutdown()
        finally:
            os.chdir(vorher)
            browser.close()


if __name__ == "__main__":
    befehl = argparse.ArgumentParser(
        description="Bilder der Oberfläche für die Projektseite aufnehmen."
    )
    befehl.add_argument("--sprache", choices=SPRACHEN, default="de")
    befehl.add_argument("--nur", choices=list(ANSICHTEN))
    argumente = befehl.parse_args()
    main(argumente.sprache, argumente.nur)
