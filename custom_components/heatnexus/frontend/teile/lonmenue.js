/**
 * Karte „LON-Bridge“ am Ende der Einstellungen: Anleitung, Installationsseite und Firmware. Mixin von `heatnexus-panel.js`.
 * Erst mit eingeschalteter Karte fragt der Browser die Projektseite ab; sonst bleibt HeatNexus im Heimnetz.
 */

import { knoten, roh } from "./einstellungsfelder.js";

const t = (text) => text;

const SEITE = "https://xicetea.github.io/HeatNexus/lon-bridge/";
const DATEIEN = `${SEITE}firmware/`;
const FIRMWARE = [
  ["bridge", t("Firmware für ESP32-Board")],
  ["core2", t("Firmware für M5Stack Core2")],
];
// Hier beginnt das Programm im Speicher des ESP32; diese Datei nimmt auch die Seite der Bridge für ein Update.
const PROGRAMM_AB = 0x10000;
const WARTET = "wartet";
const FEHLT = "fehlt";
const KEIN_NETZ = "kein_netz";
const LAGE = {
  [WARTET]: t("Wird abgefragt …"),
  [FEHLT]: t("Noch nicht veröffentlicht."),
  [KEIN_NETZ]: t("Nicht erreichbar. Internetverbindung prüfen."),
};

/** Version und Adresse der Datei aus dem Manifest eines Boards, sonst warum es sie nicht gibt. */
async function firmwareLesen(ziel) {
  let antwort;
  try {
    antwort = await fetch(`${DATEIEN}manifest-${ziel}.json`, { cache: "no-cache" });
  } catch (_err) {
    return KEIN_NETZ;
  }
  if (!antwort.ok) return antwort.status === 404 ? FEHLT : KEIN_NETZ;
  const manifest = await antwort.json().catch(() => null);
  const teile = ((manifest && manifest.builds) || []).flatMap((bau) => bau.parts || []);
  const datei = teile.find((teil) => teil.offset === PROGRAMM_AB);
  if (!datei || !/^[\w.-]+\.bin$/.test(datei.path)) return FEHLT;
  return { version: String(manifest.version || ""), adresse: DATEIEN + datei.path };
}

export const LonMenueMixin = (Basis) =>
  class extends Basis {
    /** Eingerichtete Bridges; mit einer davon ist das Menü ohne Zutun offen. */
    _lonBridges() {
      return ((this._es && this._es.eintraege) || []).flatMap((eintrag) => eintrag.steuerungen.filter((steuerung) => steuerung.lon_bridge));
    }

    _lonAn() {
      const gewaehlt = this._einstellungen().lon_bridge;
      return typeof gewaehlt === "boolean" ? gewaehlt : this._lonBridges().length > 0;
    }

    _lonKarte() {
      const an = this._lonAn();
      const karte = knoten("section", "karte es-karte es-lon");
      const schalter = knoten("button", "automatik-schalter es-schalter");
      schalter.type = "button";
      schalter.dataset.feld = "lon_bridge";
      schalter.setAttribute("role", "switch");
      schalter.setAttribute("aria-label", this._t("LON-Bridge"));
      schalter.setAttribute("aria-checked", String(an));
      schalter.classList.toggle("an", an);
      schalter.appendChild(document.createElement("i"));
      schalter.addEventListener("click", () => this._einstellungSetzen({ lon_bridge: !an }, "Die Auswahl konnte nicht gespeichert werden."));
      const unter = knoten("div", "es-unter", this._t("Für Kessel ohne Netzwerkanschluss. Werte werden nur gelesen."));
      const kopf = this._esZeile(knoten("div", "es-name", this._t("LON-Bridge")), [unter], schalter);
      kopf.insertBefore(this._symbolKnoten("mdi:chip"), kopf.children[0]);
      karte.appendChild(kopf);
      if (an) karte.append(...this._lonZeilen());
      return karte;
    }

    _lonZeilen() {
      const deutsch = this._panelSprache().startsWith("de");
      const ordner = SEITE + (deutsch ? "" : "en/");
      const hilfe = ordner + (deutsch ? "anleitung" : "guide");
      const bridges = this._lonBridges().map(({ name, adresse }) =>
        this._lonZeile(roh("div", "es-name", name), this._t("WLAN, Passwort, Sicherung und Diagnose"), "Öffnen", `http://${adresse.includes(":") ? `[${adresse}]` : adresse}/`)
      );
      const anleitung = this._lonZeile(
        knoten("div", "es-name", this._t("Anleitung")), this._t("Passender Kessel, Anschluss und Einrichtung"), "Öffnen", hilfe
      );
      const ablage = this._lonZeile(
        knoten("div", "es-name", this._t("Einstellungen und Sicherung")), this._t("Was auf der Bridge liegt und was in Home Assistant"), "Öffnen", `${hilfe}#${deutsch ? "was-liegt-wo" : "what-is-stored-where"}`
      );
      const firmware = knoten("div", "es-lonfirmware");
      firmware.setAttribute("aria-live", "polite");
      this._lonFirmware(firmware, ordner);
      return [...bridges, anleitung, ablage, firmware];
    }

    /** Die Zeilen der Firmware; gefragt wird einmal je geöffneter Seite, ohne Netz bei jedem Neuaufbau. */
    _lonFirmware(huelle, ordner) {
      const lon = (this._es.lon ??= { stand: null });
      const stellen = () => {
        if (!(lon.stand || []).some(({ adresse }) => adresse)) {
          const lage = !lon.stand ? WARTET : lon.stand.includes(KEIN_NETZ) ? KEIN_NETZ : FEHLT;
          huelle.replaceChildren(this._esZeile(knoten("div", "es-name", this._t("Firmware")), [knoten("div", "es-unter", this._t(LAGE[lage]))], null));
          return;
        }
        huelle.replaceChildren(
          this._lonZeile(knoten("div", "es-name", this._t("Firmware installieren")), this._t("Beim ersten Mal, am Computer über USB"), "Öffnen", ordner),
          ...lon.stand.map((stand, i) => {
            const name = knoten("div", "es-name", this._t(FIRMWARE[i][1]));
            if (!stand.adresse) return this._esZeile(name, [knoten("div", "es-unter", this._t(LAGE[stand]))], null);
            return this._lonZeile(name, this._tRoh("Version {version}, zum Aktualisieren", { version: stand.version }), "Herunterladen", stand.adresse);
          })
        );
      };
      stellen();
      if (lon.stand && !lon.stand.includes(KEIN_NETZ)) return;
      lon.frage ??= Promise.all(FIRMWARE.map(([ziel]) => firmwareLesen(ziel))).then((stand) => {
        lon.stand = stand;
        lon.frage = null;
      });
      lon.frage.then(stellen);
    }

    _lonZeile(name, unter, taste, adresse) {
      const verweis = knoten("a", "dialog-taste es-taste", this._t(taste));
      verweis.href = adresse;
      verweis.target = "_blank";
      verweis.rel = "noopener noreferrer";
      verweis.setAttribute("aria-label", `${name.textContent}: ${this._t(taste)}`);
      return this._esZeile(name, [knoten("div", "es-unter", unter)], verweis);
    }
  };
