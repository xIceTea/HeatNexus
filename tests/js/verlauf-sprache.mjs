// Diagramme von Home Assistant im Panel formatieren nach der Sprache ihrer Anlage.
// Aufruf: node verlauf-sprache.mjs <Pfad zu teile/verlauf.js> <Pfad zu teile/werte.js>
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const { VerlaufMixin } = await import(pathToFileURL(process.argv[2]).href);
const { WerteMixin } = await import(pathToFileURL(process.argv[3]).href);
const flaeche = new (VerlaufMixin(WerteMixin(class {})))();
const hass = {
  locale: { language: "de", number_format: "language", date_format: "DMY" },
  states: {},
  formatEntityState: (zustand, wert) => `HA:${wert ?? zustand.state}`,
};
const aussen = { entity_id: "sensor.aussen", state: "11.7", attributes: { unit_of_measurement: "°C" } };
flaeche._hass = hass;
flaeche._daten = { sprache: "en" };

const englisch = flaeche._kartenHass({ dataset: { sprache: "en" } });
assert.equal(englisch.locale.language, "en");
assert.equal(englisch.locale.date_format, "DMY");
assert.equal(englisch.states, hass.states);
assert.equal(flaeche._kartenHass({ dataset: { sprache: "en" } }), englisch);
// Legende und Tooltip fragen `formatEntityState`, auch mit einem Wert aus dem Verlauf.
assert.equal(englisch.formatEntityState(aussen), "11.7\u202f°C");
assert.equal(englisch.formatEntityState(aussen, "1234.5"), "1,234.5\u202f°C");
assert.equal(englisch.formatEntityState({ entity_id: "sensor.phase", state: "an", attributes: {} }), "HA:an");
const niederlaendisch = flaeche._kartenHass({ dataset: { sprache: "nl" } });
assert.equal(niederlaendisch.formatEntityState(aussen, 1234.5), "1.234,5\u202f°C");
assert.equal(niederlaendisch.formatEntityState(aussen, 11.733333), "11,733\u202f°C");
assert.equal(flaeche._kartenHass({ dataset: { sprache: "" } }).locale.language, "en");
assert.equal(flaeche._kartenHass({ dataset: { sprache: "de" } }), hass);
console.log("ok");
