// Die Karte beschriftet Zustände eigener Entitäten in der Sprache von HeatNexus, wie das Panel.
// Aufruf: node karte-zustaende.mjs <Pfad zu heatnexus-schaubild-karte.js>
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

browserAttrappe();
await import(pathToFileURL(process.argv[2]).href);
const Klasse = customElements.get("heatnexus-schaubild");

const antworten = {
  "heatnexus/schaubild": [],
  "heatnexus/anordnung": {},
  "heatnexus/texte": {},
  "heatnexus/zustaende": { automatik_system_status: { bereit: "Active" } },
};
const karte = new Klasse();
karte.setConfig({});
karte.hass = {
  states: { "sensor.status": { state: "bereit", attributes: {} } },
  entities: { "sensor.status": { platform: "heatnexus", translation_key: "automatik_system_status" } },
  themes: { darkMode: false },
  // Home Assistant auf Deutsch, HeatNexus auf Englisch.
  formatEntityState: () => "Aktiv",
  callWS: async ({ type }) => antworten[type],
};
await karte._laden;
assert.equal(karte._text("sensor.status"), "Active");
console.log("ok");
