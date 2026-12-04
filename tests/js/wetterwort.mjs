/**
 * „Sonne heute“ nennt das Wetter in der Sprache des Panels, auch wenn Home Assistant eine andere spricht.
 *
 * Aufruf: `node wetterwort.mjs <panel.js>`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const element = new klasse();
const kreis = { konfig: { wetter: "weather.haus" }, kennwerte: {} };
const jetzt = (zustand, panel, nutzer = "de") => {
  element._hass = {
    language: nutzer,
    locale: { language: nutzer },
    states: { "weather.haus": { entity_id: "weather.haus", state: zustand, attributes: {} } },
    formatEntityState: () => `HA:${zustand}`,
  };
  element._daten = { sprache: panel };
  return element._sonneJetzt(kreis);
};

const ergebnis = {
  englisch: jetzt("partlycloudy", "en"),
  niederlaendisch: jetzt("partlycloudy", "nl"),
  ohneNiederlaendisch: jetzt("windy-variant", "nl"),
  gleich: jetzt("partlycloudy", "de"),
  unbekannt: jetzt("sonderbar", "en"),
};
process.stdout.write(JSON.stringify(ergebnis), () => process.exit(0));
