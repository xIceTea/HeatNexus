"""Einen Rundgang durch die Oberfläche aufnehmen.

**Was hier entsteht.** Ein GIF, das durch die Reiter der eigenen Oberfläche
führt: Übersicht mit Schaubild, Plaketten und Systemstatus, eine
anliegende Störung, die Steuerung, die Automatik mit ihrem Tagesverlauf, die Wartung mit ihren Restlaufzeiten, das
Wochenraster der Zeitprogramme und der Verlauf. Wer vor der Installation wissen
will, was die Integration eigentlich zeigt, sieht es damit.

**Wie es entsteht.** Nicht nachgebaut: Aufgenommen wird `heatnexus-panel.js`
selbst, mit `stil.js`, in einem kopflosen Browser. Das Panel hängt an genau
einem fremden Element – `ha-icon` – und holt seine Aufteilung über
``panel.config.daten``. Beides lässt sich stellen:

* Die Aufteilung kommt aus ``panel.panel_daten``-Bausteinen, gerechnet über
  dieselbe Beispielanlage wie das Schaubild (`tools/beispielanlage.py`).
* Die Zustandstabelle von Home Assistant wird nachgebildet; je Auftritt lassen
  sich einzelne Zustände überschreiben – so entsteht die Störung.
* ``ha-icon`` wird aus den Symbolpfaden bedient, die das installierte
  Home-Assistant-Frontend mitbringt. Die Symbole sind damit die echten.

    python tools/build_panel_rundgang.py [--sprache en]

Mit `--sprache en` entsteht dieselbe Folge auf Englisch, abgelegt als `<name>_en.<endung>`.

Voraussetzung ist eine Umgebung mit Home Assistant **und** dessen
Frontend-Paket sowie Playwright mit Chrome, Edge oder Chromium. Ins Repository
kommen nur das fertige GIF und die Standbilder der Reiter.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import glob
import json
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from beispielanlage import KOMPONENTE, SPRACHEN, WURZEL, anlage, text_in, zustaende
from beispielautomatik import automatik_daten

ZIEL = WURZEL / "assets" / "panel_rundgang.gif"


def ziel(datei: Path, sprache: str = "de") -> Path:
    """Wohin ein Bild in dieser Sprache kommt: Deutsch ohne Zusatz, sonst `<name>_<sprache>`."""
    return datei if sprache == "de" else datei.with_stem(f"{datei.stem}_{sprache}")


BREITE, HOEHE = 1900, 1060
GIF_BREITE = 1200
# Standbilder für die README, zwei nebeneinander: `assets/reiter_<name>.png`.
STANDBILD_BREITE = 960
FARBEN = 160
# Nur ein Name: `_datei_liefern` beantwortet die Anfragen, nichts geht ins Netz.
ADRESSE = "http://localhost/index.html"
# Ein Werktag zur Stunde, die der Tagesverlauf der Beispielautomatik hervorhebt.
UHRZEIT = datetime(2026, 12, 16, 13, 35)

# Die Störung, die im Rundgang auftritt. Text und Kennung stammen aus der
# Störungstabelle des Herstellers (`AL 071`), der Zustand ist erfunden.
STOERUNG = {
    "sensor.meldung_klartext": {
        "state": "Aschelade voll. Aschelade entleeren.",
        "attributes": {"stoerung_aktiv": True},
    }
}

# Die laufende Warmwasser-Einmalladung. Die Oberfläche erkennt sie an der
# **Betriebsart** (`2/9`), nicht am Auslöser: Der fällt zurück, sobald die
# Anlage den Auftrag angenommen hat. Dazu die befristete Vorgabe am Thermostat,
# damit die Restzeit im Bild steht.
EINMALLADUNG = {
    "sensor.betriebsart": {"state": "Warmwasser Einmalladung"},
    "switch.ww_einmalladung": {"state": "on"},
    "binary_sensor.ww_ladepumpe": {"state": "on"},
    "sensor.ww_temperatur": {"state": "57.8"},
}

# Eine laufende, befristete Vorgabe am Heizkreis. Sie ist der Grund, warum die
# Karte eine Restzeit und ein „beenden" zeigt: Wer den Sollwert von Hand
# verschiebt, überstimmt das Zeitprogramm nur auf Zeit.
VORGABE = {
    "climate.umlz_heizkreis": {
        "attributes": {
            "temperature": 22.5,
            "override_aktiv": True,
            "override_restzeit_min": 143,
        }
    },
}

# Der Rundgang. Je Auftritt: Reiter, wie lange er steht, auf welche Karte die
# Seite gerollt wird und was an der Anlage gerade anders ist.
#
# `ziel` nennt die Überschrift der Karte, die oben stehen soll – nicht eine
# Bildpunktzahl. Feste Abstände verrutschen, sobald eine Karte eine Zeile mehr
# bekommt, und dann steht im Bild oben ein leerer Streifen.
#
# `bilder` macht aus einem Auftritt eine Bewegung: So viele Aufnahmen im Abstand
# `takt`, die Bewegung der Oberfläche jeweils um denselben Schritt weitergestellt.
# Jeder Auftritt mit dem Schaubild bewegt sich, denn Pumpen und Strömung laufen immer.
AUFTRITTE = [
    {
        "reiter": "uebersicht",
        "bilder": 24,
        "takt": 110,
        "titel": "Übersicht",
        "standbild": "uebersicht",
    },
    {
        "reiter": "uebersicht",
        "ziel": "Anlagenübersicht",
        "bilder": 16,
        "takt": 110,
        "titel": "Schaubild in Bewegung",
    },
    {
        "reiter": "uebersicht",
        "bilder": 28,
        "takt": 110,
        "zustand": STOERUNG,
        "titel": "Störung anliegend",
    },
    {
        "reiter": "steuerung",
        "dauer": 3000,
        "zustand": VORGABE,
        "titel": "Steuerung",
        "standbild": "steuerung",
    },
    {
        "reiter": "steuerung",
        "dauer": 3200,
        "ziel": "Warmwasser",
        "zustand": EINMALLADUNG,
        "titel": "Einmalladung läuft",
    },
    {"reiter": "automatik", "dauer": 3600, "titel": "Automatik"},
    {
        "reiter": "automatik",
        "ziel": "Tagesverlauf",
        "dauer": 3200,
        "titel": "Tagesverlauf",
        "standbild": "automatik",
    },
    {"reiter": "wartung", "dauer": 2400, "titel": "Wartung"},
    {
        "reiter": "zeitprogramme",
        "dauer": 2800,
        "titel": "Zeitprogramme",
        "standbild": "zeitprogramme",
    },
    # Der Reiter „Verlauf" fehlt mit Absicht: Er zeichnet mit der
    # Verlaufskarte von Home Assistant, und die kommt über `loadCardHelpers`
    # aus dem Frontend. Außerhalb einer laufenden Instanz gibt es sie nicht –
    # eine leere Karte im Rundgang wäre eine Falschaussage.
    {"reiter": "uebersicht", "dialog": True, "bilder": 32, "takt": 110, "titel": "Darstellung"},
    {"reiter": "uebersicht", "ziel": "Systemstatus", "dauer": 2600, "titel": "Systemstatus"},
]


def _mdi_verzeichnis() -> Path:
    """Der Ordner mit den Symbolpfaden im installierten Frontend."""
    try:
        import hass_frontend
    except ImportError as err:  # pragma: no cover - Umgebungsfrage
        raise SystemExit(
            "hass_frontend fehlt – ohne das Frontend-Paket gibt es keine Symbole. "
            "Abhilfe: pip install -r requirements_test.txt"
        ) from err
    return Path(hass_frontend.__file__).parent / "static" / "mdi"


def symbolpfade(namen: set[str]) -> dict[str, str]:
    """Zu jedem Symbolnamen den SVG-Pfad – aus dem Frontend, nicht geraten."""
    gefunden: dict[str, str] = {}
    for datei in glob.glob(str(_mdi_verzeichnis() / "*.json")):
        with open(datei, encoding="utf-8") as f:
            teil = json.load(f)
        for name in namen - gefunden.keys():
            if name in teil:
                gefunden[name] = teil[name]
    return gefunden


def _symbolnamen(daten: dict) -> set[str]:
    """Alle `mdi:`-Namen aus den Daten und aus der Oberfläche selbst."""
    namen: set[str] = set()

    def sammeln(gegenstand) -> None:
        if isinstance(gegenstand, dict):
            for wert in gegenstand.values():
                sammeln(wert)
        elif isinstance(gegenstand, list):
            for wert in gegenstand:
                sammeln(wert)
        elif isinstance(gegenstand, str) and gegenstand.startswith("mdi:"):
            namen.add(gegenstand[4:])

    sammeln(daten)
    # Die Oberfläche setzt weitere Symbole selbst – sie stehen im Quelltext.
    frontend = KOMPONENTE / "frontend"
    for datei in [*sorted(frontend.glob("*.js")), *sorted((frontend / "teile").glob("*.js"))]:
        text = datei.read_text(encoding="utf-8")
        for stelle in range(len(text)):
            if text.startswith("mdi:", stelle):
                ende = stelle + 4
                while ende < len(text) and (text[ende].isalnum() or text[ende] == "-"):
                    ende += 1
                namen.add(text[stelle + 4 : ende])
    return {n for n in namen if n}


def presets(sprache: str = "de") -> dict[str, str]:
    """Die Klartexte der Betriebsarten aus der Übersetzung der Integration.

    Home Assistant setzt sie über `formatEntityAttributeValue` ein; ohne sie
    stünde am Thermostat die nackte Zahl, die die Anlage liefert.
    """
    datei = KOMPONENTE / "translations" / f"{sprache}.json"
    texte = json.loads(datei.read_text(encoding="utf-8"))
    pfad = texte.get("entity", {}).get("climate", {}).get("heatnexus_climate", {})
    return pfad.get("state_attributes", {}).get("preset_mode", {}).get("state", {})


def woerterbuch(sprache: str = "de"):
    """Das Wörterbuch der Oberfläche, wie `heatnexus/panel_daten` es benutzt."""
    from custom_components.heatnexus.texte import Woerterbuch

    return Woerterbuch(sprache)


def panel_daten(sprache: str = "de") -> dict:
    """Die Aufteilung, die die Oberfläche sonst über den Websocket holt.

    Übersetzt wie in `panel.panel_daten`: die Nutzlast im Baum, der Rest reist als Wörterbuch mit.
    """
    from custom_components.heatnexus.dashboard.anlagen import anlage_in_sprache
    from custom_components.heatnexus.panel import anlage_daten

    buch = woerterbuch(sprache)
    nutzdaten = anlage_daten(anlage(sprache), "sensor.aussentemperatur", buch=buch)
    return {
        "anlagen": [anlage_in_sprache(nutzdaten, buch, buch)],
        "uebersteuerung": {},
        "aussentemperatur": "sensor.aussentemperatur",
        "texte": buch.fuer_frontend,
        "zustaende": buch.zustaende,
        "sprache": buch.sprache,
    }


def automatik(sprache: str = "de") -> dict:
    """Die Antwort von `heatnexus/automatik`; Begründungen übersetzt wie in `automatik/laufzeit.py`."""
    from custom_components.heatnexus.texte import uebersetze_baum

    daten = uebersetze_baum(automatik_daten(UHRZEIT), woerterbuch(sprache), {"begruendung", "text"})
    # Anlage und Räume tragen Namen, die der Nutzer vergibt; sie kommen in seiner Sprache.
    for kreis in daten["heizkreise"]:
        kreis["anlage"] = text_in(sprache, kreis["anlage"])
        for raum in kreis["kennwerte"]["raeume"]:
            raum["name"] = text_in(sprache, raum["name"])
    return daten


SEITE = """<!doctype html><meta charset="utf-8">
<style>
  html, body { margin: 0; padding: 0; background: #0e1419; color: #e6edf3;
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  /* Die Bewegung wird angehalten und um einen festen Schritt vorgestellt:
     Eine Aufnahme soll denselben Zustand zeigen, egal wie lange der Browser
     bis dahin gebraucht hat – und mehrere Aufnahmen hintereinander ergeben
     die Bewegung. Der Schritt steht in `PHASE`, gesetzt wird er unten. */
  * { animation-play-state: paused !important; transition: none !important; }
</style>
<div id="halter"></div>
<script type="module">
import { DATEN, STATES, MDI, REITER, ZIEL, DIALOG, PHASE, PRESETS, AUTOMATIK, SPRACHE, VERLAUF } from "./auftritt.js";

// Die Bewegung an dieselbe Stelle stellen wie beim bewegten Schaubild.
const halt = document.createElement("style");
halt.textContent = "* { animation-delay: -" + PHASE + "s !important; }";
document.head.appendChild(halt);

/** Ersatz für `ha-icon`: dieselben Pfade, die Home Assistant ausliefert. */
class HeatNexusIcon extends HTMLElement {
  static get observedAttributes() { return ["icon"]; }
  connectedCallback() { this._zeichnen(); }
  attributeChangedCallback() { this._zeichnen(); }
  _zeichnen() {
    const name = (this.getAttribute("icon") || "").replace("mdi:", "");
    const pfad = MDI[name];
    this.style.display = "inline-flex";
    this.style.alignItems = "center";
    this.style.justifyContent = "center";
    this.style.width = "var(--mdc-icon-size, 24px)";
    this.style.height = "var(--mdc-icon-size, 24px)";
    this.innerHTML = pfad
      ? '<svg viewBox="0 0 24 24" width="100%" height="100%">'
        + '<path fill="currentColor" d="' + pfad + '"/></svg>'
      : "";
  }
}
customElements.define("ha-icon", HeatNexusIcon);

await import("./frontend/heatnexus-panel.js");

const SCHALTWORTE = {
  de: { on: "Ein", off: "Aus" },
  en: { on: "On", off: "Off" },
  nl: { on: "Aan", off: "Uit" },
};
const hass = {
  states: STATES,
  language: SPRACHE,
  locale: { language: SPRACHE, number_format: "language", time_format: "24" },
  themes: { darkMode: true },
  callWS: async (nachricht) =>
    ({ "heatnexus/panel_daten": DATEN, "heatnexus/automatik": AUTOMATIK })[nachricht.type] || {},
  callService: async () => {},
  // Wie Home Assistant in der Sprache: Nur Englisch hat den Dezimalpunkt.
  formatEntityState: (zustand) => {
    const einheit = zustand.attributes && zustand.attributes.unit_of_measurement;
    const roh = String(zustand.state);
    const komma = SPRACHE !== "en";
    const zahl = komma && /^-?[0-9]+[.][0-9]+$/.test(roh) ? roh.replace(".", ",") : roh;
    const wert = SCHALTWORTE[SPRACHE][zahl] || zahl;
    return einheit ? wert + " " + einheit : wert;
  },
  localize: (schluessel) => schluessel,
  // Die Betriebsarten heissen am Gerät "0".."7"; die Klartexte kommen aus der
  // Übersetzung der Integration – genau wie in Home Assistant.
  formatEntityAttributeValue: (zustand, merkmal) =>
    merkmal === "preset_mode"
      ? PRESETS[zustand.attributes.preset_mode] || zustand.attributes.preset_mode
      : zustand.attributes[merkmal],
};

const element = document.createElement("heatnexus-panel");
document.getElementById("halter").appendChild(element);
element.panel = { config: { daten: DATEN } };
element.hass = hass;
// Den Reiter setzen wie ein Klick auf die Leiste – die Oberfläche baut sich
// daraufhin neu auf.
// **Erst die eigene Abfrage abwarten.** `set hass` stößt `_datenHolen()` an;
// das ist asynchron und baut die Oberfläche hinterher neu auf. Wer vorher
// eingreift, dessen Änderungen sind gleich wieder weg.
await new Promise((fertig) => setTimeout(fertig, 250));

element._reiter = REITER;
element._gebaut = false;
element._zeichnen();
// Manche Reiter holen ihre Daten erst beim Öffnen; erst danach stehen ihre Karten.
await new Promise((fertig) => setTimeout(fertig, 300));

// Die Oberfläche wohnt im Schattenbaum; Regeln aus dem Dokument erreichen sie nicht.
const schritt = document.createElement("style");
schritt.textContent =
  "* { animation-play-state: paused !important; transition: none !important;" +
  " animation-delay: -" + PHASE + "s !important; }";
(element.shadowRoot || element).appendChild(schritt);

// Die Verlaufskarte braucht das Frontend von Home Assistant; leer stünde sie als Falschaussage im Bild.
for (const karte of (element.shadowRoot || element).querySelectorAll(".karte")) {
  const kopf = karte.querySelector("h2, h3");
  if (kopf && kopf.textContent.trim().startsWith(VERLAUF)) karte.remove();
}

// **Eine Karte nach oben holen, ohne zu rollen.** Gerollt wurde vorher mit
// festen Bildpunktzahlen; die verrutschen, sobald eine Karte eine Zeile mehr
// bekommt, und dann steht im Bild oben ein leerer Streifen. Statt zu rollen
// werden die Karten davor ausgeblendet – die gesuchte steht damit unter der
// Kopfleiste, und die bleibt sichtbar.
if (ZIEL) {
  // Die Oberfläche wohnt in einem Schattenbaum – `document.querySelectorAll`
  // findet darin nichts.
  const wurzel = element.shadowRoot || element;
  const karten = [...wurzel.querySelectorAll(".karte")];
  const gesucht = karten.find((karte) => {
    const kopf = karte.querySelector("h2, h3");
    return kopf && kopf.textContent.trim().startsWith(ZIEL);
  });
  if (gesucht) {
    for (const karte of karten) {
      if (karte === gesucht) break;
      karte.style.display = "none";
    }
  }
}

// Das Fenster „Darstellung“ öffnen und bis zur Beschriftung rollen.
if (DIALOG) {
  element._darstellungOeffnen();
  const fenster = (element.shadowRoot || element).querySelector(".dialog.darstellung");
  fenster.scrollTop = fenster.scrollHeight;
}
// Die Karten ordnen sich nach dem Ausblenden kurz darauf neu an.
await new Promise((fertig) => setTimeout(fertig, 600));
document.body.dataset.fertig = "1";
</script>
"""


def _auftritt_schreiben(
    ordner: Path,
    daten: dict,
    auftritt: dict,
    mdi: dict,
    klartexte: dict,
    phase: float,
    sprache: str = "de",
) -> None:
    """Die Datei mit Daten, Zuständen, Reiter und Bewegungsschritt."""
    buch = woerterbuch(sprache)
    gesucht = auftritt.get("ziel")
    (ordner / "auftritt.js").write_text(
        "export const DATEN = " + json.dumps(daten, ensure_ascii=False) + ";\n"
        "export const STATES = "
        + json.dumps(zustaende(auftritt.get("zustand"), sprache), ensure_ascii=False)
        + ";\n"
        "export const MDI = " + json.dumps(mdi, ensure_ascii=False) + ";\n"
        "export const REITER = " + json.dumps(auftritt["reiter"]) + ";\n"
        "export const ZIEL = " + json.dumps(buch(gesucht) if gesucht else None) + ";\n"
        "export const DIALOG = " + json.dumps(auftritt.get("dialog", False)) + ";\n"
        "export const PHASE = " + json.dumps(round(phase, 2)) + ";\n"
        "export const PRESETS = " + json.dumps(klartexte, ensure_ascii=False) + ";\n"
        "export const AUTOMATIK = " + json.dumps(automatik(sprache), ensure_ascii=False) + ";\n"
        "export const SPRACHE = " + json.dumps(sprache) + ";\n"
        "export const VERLAUF = " + json.dumps(buch("Verlauf") + " (", ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )


def _schritte(auftritt: dict) -> list[tuple[float, int]]:
    """Die Aufnahmen eines Auftritts: je Bewegungsschritt und Standzeit.

    Ohne ``bilder`` ist es ein Standbild; mit ``bilder`` wird die Bewegung der
    Oberfläche Schritt für Schritt weitergestellt.
    """
    if not (anzahl := auftritt.get("bilder", 0)):
        return [(0.0, auftritt["dauer"])]
    takt = auftritt.get("takt", 110)
    return [(nummer * takt / 1000, takt) for nummer in range(anzahl)]


def _browser(playwright):
    """Der installierte Chrome oder Edge, kopflos; sonst das Chromium von Playwright."""
    from playwright.sync_api import Error

    for kanal in ("chrome", "msedge", None):
        try:
            return playwright.chromium.launch(channel=kanal, headless=True)
        except Error:
            continue
    raise SystemExit("Kein kopfloser Browser gefunden (Chrome, Edge oder Chromium).")


def _datei_liefern(ordner: Path):
    """Beantwortet jede Anfrage der Seite aus dem Ordner; ES-Module lädt der Browser nicht über `file:`."""
    arten = {".html": "text/html", ".js": "text/javascript"}

    def liefern(route) -> None:
        datei = ordner / urlsplit(route.request.url).path.lstrip("/")
        if datei.is_file():
            route.fulfill(body=datei.read_bytes(), content_type=arten.get(datei.suffix))
        else:
            route.fulfill(status=404)

    return liefern


def _aufnehmen(browser, ordner: Path, aufnahme: Path):
    """Eine Aufnahme, sobald die Seite fertig aufgebaut ist; bleibt sie stehen, bricht der Lauf ab."""
    from PIL import Image
    from playwright.sync_api import TimeoutError

    seite = browser.new_page(viewport={"width": BREITE, "height": HOEHE})
    try:
        fehler: list[str] = []
        seite.on("pageerror", lambda meldung: fehler.append(str(meldung)))
        seite.clock.set_fixed_time(UHRZEIT)
        seite.route("**/*", _datei_liefern(ordner))
        seite.goto(ADRESSE, wait_until="networkidle")
        try:
            seite.wait_for_selector("body[data-fertig]", state="attached")
        except TimeoutError as err:
            raise SystemExit(
                f"{aufnahme.name}: {(fehler or ['Seite wurde nicht fertig'])[0]}"
            ) from err
        seite.screenshot(path=aufnahme)
    finally:
        seite.close()
    with Image.open(aufnahme) as bild:
        return bild.convert("RGB")


def _standbild_schreiben(bild, name: str, sprache: str = "de") -> None:
    from PIL import Image

    hoehe = round(HOEHE * STANDBILD_BREITE / BREITE)
    datei = ziel(WURZEL / "assets" / f"reiter_{name}.png", sprache)
    bild.convert("RGB").resize((STANDBILD_BREITE, hoehe), Image.LANCZOS).save(datei, optimize=True)
    print(f"geschrieben: {datei.relative_to(WURZEL)} ({datei.stat().st_size / 1024:.0f} kB)")


def main(sprache: str = "de") -> None:
    from PIL import Image
    from playwright.sync_api import sync_playwright

    daten = panel_daten(sprache)
    mdi = symbolpfade(_symbolnamen(daten))
    klartexte = presets(sprache)
    print(f"Symbole aus dem Frontend: {len(mdi)}")
    bilder: list[Image.Image] = []
    dauern: list[int] = []
    szenen: list[Image.Image] = []

    with sync_playwright() as playwright, tempfile.TemporaryDirectory() as ordnername:
        browser = _browser(playwright)
        ordner = Path(ordnername)
        shutil.copytree(KOMPONENTE / "frontend", ordner / "frontend")
        (ordner / "index.html").write_text(SEITE, encoding="utf-8")

        for nummer, auftritt in enumerate(AUFTRITTE):
            for schritt, (phase, dauer) in enumerate(_schritte(auftritt)):
                _auftritt_schreiben(ordner, daten, auftritt, mdi, klartexte, phase, sprache)
                bild = _aufnehmen(browser, ordner, ordner / f"auftritt_{nummer}_{schritt}.png")
                hoehe = round(HOEHE * GIF_BREITE / BREITE)
                bilder.append(bild.resize((GIF_BREITE, hoehe), Image.LANCZOS))
                dauern.append(dauer)
                if schritt == 0 and "standbild" in auftritt:
                    _standbild_schreiben(bild, auftritt["standbild"], sprache)
            szenen.append(bilder[-1])
            print(f"aufgenommen: {auftritt['titel']}")
        browser.close()

    # Gemeinsame Farbtafel wie beim Schaubild: Sie hält das GIF klein, weil
    # die Farbnummern über die Auftritte hinweg dieselben bleiben. Je Auftritt zählt ein Bild,
    # und auch seltene Farben bekommen einen Platz; sonst wird das Grün der Plaketten grau.
    auswahl = Image.new("RGB", (bilder[0].width, bilder[0].height * len(szenen)))
    for platz, bild in enumerate(szenen):
        auswahl.paste(bild, (0, platz * bilder[0].height))
    tafel = auswahl.quantize(colors=FARBEN, method=Image.Quantize.MAXCOVERAGE, kmeans=1)
    gemeinsam = [b.quantize(palette=tafel, dither=Image.Dither.NONE) for b in bilder]

    gif = ziel(ZIEL, sprache)
    gemeinsam[0].save(
        gif,
        save_all=True,
        append_images=gemeinsam[1:],
        duration=dauern,
        loop=0,
        optimize=True,
    )
    print(f"geschrieben: {gif.relative_to(WURZEL)} ({gif.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    befehl = argparse.ArgumentParser(description="Rundgang durch die Oberfläche aufnehmen.")
    befehl.add_argument("--sprache", choices=SPRACHEN, default="de")
    main(befehl.parse_args().sprache)
