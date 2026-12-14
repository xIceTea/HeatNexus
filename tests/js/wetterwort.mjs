/**
 * „Sonne heute“ nennt das Wetter in der Sprache des Panels, auch wenn Home Assistant eine andere spricht.
 *
 * Aufruf: `node wetterwort.mjs <panel.js>`. Home Assistant liefert die Wörter über `frontend/get_translations`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const WORTE = {
  en: { partlycloudy: "Partly cloudy", "windy-variant": "Windy, cloudy" },
  nl: { partlycloudy: "Half bewolkt", "windy-variant": "Windy, cloudy" },
};
const anfragen = [];
let gezeichnet = 0;
const element = new klasse();
element._zeichnen = () => (gezeichnet += 1);
const kreis = { konfig: { wetter: "weather.haus" }, kennwerte: {} };
const setzen = (zustand, panel, nutzer = "de") => {
  element._hass = {
    language: nutzer,
    locale: { language: nutzer },
    states: { "weather.haus": { entity_id: "weather.haus", state: zustand, attributes: {} } },
    formatEntityState: () => `HA:${zustand}`,
    callWS: async (nachricht) => {
      anfragen.push(nachricht);
      const vorne = "component.weather.entity_component._.state.";
      return { resources: Object.fromEntries(Object.entries(WORTE[nachricht.language] || {}).map(([k, v]) => [vorne + k, v])) };
    },
  };
  element._daten = { sprache: panel };
};
const warten = async () => {
  for (let n = 0; n < 5; n += 1) await Promise.resolve();
};

setzen("partlycloudy", "en");
const vorDemLaden = element._sonneJetzt(kreis);
await warten();
const ergebnis = {
  vorDemLaden,
  neuGezeichnet: gezeichnet,
  anfrage: anfragen[0],
  englisch: element._sonneJetzt(kreis),
};
setzen("partlycloudy", "nl");
element._sonneJetzt(kreis);
await warten();
ergebnis.niederlaendisch = element._sonneJetzt(kreis);
setzen("windy-variant", "nl");
ergebnis.niederlaendischWind = element._sonneJetzt(kreis);
setzen("partlycloudy", "de");
ergebnis.gleich = element._sonneJetzt(kreis);
setzen("sonderbar", "en");
ergebnis.unbekannt = element._sonneJetzt(kreis);
ergebnis.anfragen = anfragen.length;
process.stdout.write(JSON.stringify(ergebnis), () => process.exit(0));
