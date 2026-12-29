/**
 * Schaltzeiten, die erst nach dem Öffnen des Reiters „Zeitprogramme“ eintreffen.
 *
 * Aufruf: `node zeitprogramme-nachgereicht.mjs <frontend-ordner>`
 * Ausgabe: ein JSON-Objekt; geprüft wird in `test_oberflaeche_zeitprogramme_nachgereicht.py`.
 */

import { join } from "node:path";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [ordner] = process.argv.slice(2);
const zeit = browserAttrappe();
console.warn = () => {};

await import(pathToFileURL(join(ordner, "heatnexus-panel.js")).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const BLOECKE = [{ weekdays: ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], switchPoints: [{ time: "06:00", value: 21 }] }];
const TEILE = ["Heizkreis", "Puffer"];
const programme = TEILE.map((anlagenteil) => ({ entity: `sensor.${anlagenteil.toLowerCase()}`, titel: "Programm", anlagenteil, teil: anlagenteil, gruppe: "heizen", art: "raum" }));

/** Home Assistant mit Schaltzeiten für die ersten `anzahl` Teile. */
const hass = (anzahl) => ({
  states: Object.fromEntries(
    programme.map(({ entity }, stelle) => [entity, { entity_id: entity, state: "", attributes: stelle < anzahl ? { blocks: BLOECKE } : {} }])
  ),
  user: { is_admin: true },
  language: "de",
  locale: { language: "de" },
  config: { time_zone: "UTC" },
  callWS: async () => ({}),
});

const flaeche = new klasse();
flaeche._reiter = "zeitprogramme";
flaeche._jetzt = () => new Date("2026-11-18T10:00:00Z");
flaeche.hass = hass(0);
flaeche.panel = { config: { daten: { anlagen: [{ id: "a", name: "Anlage A", zeitprogramme: programme }] } } };
flaeche._gebaut = false;
flaeche._zeichnen();

let bauten = 0;
const aufbauen = flaeche._aufbauen;
flaeche._aufbauen = function (...angaben) {
  bauten += 1;
  return aufbauen.apply(this, angaben);
};
const lage = (anzahl) => {
  flaeche.hass = hass(anzahl);
  flaeche._aktualisieren();
  zeit.zeitBis(1);
  return {
    karten: flaeche.shadowRoot.querySelectorAll(".zp-karte").length,
    leer: String(flaeche.shadowRoot.textContent || "").includes("Zeitprogramme wurden noch nicht gelesen"),
    keine: String(flaeche.shadowRoot.textContent || "").includes("meldet keine Zeitprogramme"),
    bauten,
  };
};

console.log(JSON.stringify({ ohne: lage(0), eines: lage(1), beide: lage(2), danach: lage(2) }));
process.exit(0);
