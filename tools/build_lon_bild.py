"""Bild der Bridge-Seite vor dem Einschalten des Senders, hell und dunkel, für die LON-Anleitung.

    python tools/build_lon_bild.py [<Ordner der Seite>]

Aufgenommen wird die echte Seite aus `firmware/lon-bridge/seite` mit einem erfundenen Zustand.
Voraussetzung ist Playwright mit Chrome.
"""

from __future__ import annotations

from collections.abc import Callable
import importlib.util
import io
import json
from pathlib import Path
import sys

from PIL import Image
from playwright.sync_api import Route, sync_playwright

WURZEL = Path(__file__).resolve().parents[1]
SEITE = WURZEL / "firmware" / "lon-bridge" / "seite"
ZIEL = WURZEL / "docs" / "assets" / "bilder"
BREITE = 420
STAND = {
    "name": "heatnexus-lon-1a2b",
    "fassung": "0.1.0",
    "platz": "ota_0",
    "probe": False,
    "board": "devkit",
    "boards": [
        {"kennung": "devkit", "name": "ESP32-Board (DevKitC)"},
        {"kennung": "core2", "name": "M5Stack Core2"},
    ],
    "wlan": {
        "eingerichtet": True,
        "verbunden": True,
        "eigenes": False,
        "grund": "",
        "probe": "",
        "probeName": "",
        "probeGrund": "",
    },
    "adresse": "192.0.2.20",
    "signal": -58,
    "sender": "aus",
    "wartet": 0,
    "stille": 1,
    "heatnexus": False,
    "gekoppelt": False,
    "rahmen": 240,
    "fehler": 0,
    "gesendet": 0,
    "fristen": 0,
    "bitrate": 0,
    "ohneEcho": 0,
    "belegt": 0,
    "sucht": False,
    "geraete": [],
    "neustart": "strom",
    "speicher": 200000,
    "speicherMin": 180000,
    "laeuft": 600,
}


def seite_bauen(ordner: Path) -> str:
    spec = importlib.util.spec_from_file_location("seite_bauen", ordner / "bauen.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul.zusammensetzen("seite.html")


def antworten(html: str, stand: str) -> Callable[[Route], None]:
    """Jede Abfrage der Seite bekommt denselben Stand, alles andere die Seite selbst."""

    def antwort(weg: Route) -> None:
        if "/api/" in weg.request.url:
            weg.fulfill(body=stand, content_type="application/json")
        else:
            weg.fulfill(body=html, content_type="text/html")

    return antwort


def aufnehmen(html: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for sprache, zusatz, netz in (("de", "", "Heimnetz"), ("en", "_en", "Home")):
            stand = json.dumps(STAND | {"wlan": STAND["wlan"] | {"name": netz}})
            for ton, schema in (("hell", "light"), ("dunkel", "dark")):
                blatt = browser.new_page(
                    viewport={"width": BREITE, "height": 900},
                    device_scale_factor=2,
                    color_scheme=schema,
                    locale=sprache,
                )
                # Ohne gemerkten Schlüssel zeigt die Seite nur die Anmeldung.
                blatt.add_init_script("sessionStorage.setItem('schluessel', 'bild')")
                blatt.route("**/*", antworten(html, stand))
                blatt.goto("http://bridge.test/")
                blatt.wait_for_selector("#heizung-ein:visible")
                ende = blatt.locator("#s-heatnexus").bounding_box()
                bild = blatt.screenshot(
                    clip={
                        "x": 0,
                        "y": 0,
                        "width": BREITE,
                        "height": round(ende["y"] + ende["height"]) + 16,
                    }
                )
                datei = ZIEL / f"lon-seite-{ton}{zusatz}.webp"
                Image.open(io.BytesIO(bild)).save(datei, quality=88, method=6)
                print(datei.name, Image.open(datei).size, datei.stat().st_size)
                blatt.close()
        browser.close()


if __name__ == "__main__":
    aufnehmen(seite_bauen(Path(sys.argv[1]) if len(sys.argv) > 1 else SEITE))
