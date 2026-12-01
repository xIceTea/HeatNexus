// Zustandstexte eigener Entitäten folgen der Sprache des Panels, nicht der des HA-Nutzers.
// Aufruf: node zustandstext-test.mjs <Pfad zu teile/werte.js>
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const { WerteMixin } = await import(pathToFileURL(process.argv[2]).href);
const flaeche = new (WerteMixin(class {}))();
flaeche._hass = {
  states: {
    "sensor.status": { state: "bereit", attributes: {} },
    "sensor.fremd": { state: "bereit", attributes: {} },
    "sensor.temperatur": { state: "21.5", attributes: { unit_of_measurement: "°C" } },
  },
  entities: {
    "sensor.status": { platform: "heatnexus", translation_key: "automatik_system_status" },
    "sensor.fremd": { platform: "andere", translation_key: "automatik_system_status" },
    "sensor.temperatur": { platform: "heatnexus" },
  },
  // Home Assistant auf Deutsch, das Panel auf Englisch.
  formatEntityState: (zustand) => (zustand.state === "bereit" ? "Aktiv" : `${zustand.state} °C`),
};
flaeche._zustaende = { automatik_system_status: { bereit: "Active" } };

assert.equal(flaeche._text("sensor.status"), "Active");
assert.equal(flaeche._text("sensor.fremd"), "Aktiv");
assert.equal(flaeche._text("sensor.temperatur"), "21.5 °C");
flaeche._zustaende = undefined;
assert.equal(flaeche._text("sensor.status"), "Aktiv");
console.log("ok");
