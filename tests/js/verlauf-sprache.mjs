// Diagramme von Home Assistant im Panel formatieren nach der Sprache ihrer Anlage.
// Aufruf: node verlauf-sprache.mjs <Pfad zu teile/verlauf.js> <Pfad zu teile/werte.js>
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const { VerlaufMixin } = await import(pathToFileURL(process.argv[2]).href);
const { WerteMixin } = await import(pathToFileURL(process.argv[3]).href);
const flaeche = new (VerlaufMixin(WerteMixin(class {})))();
const hass = { locale: { language: "de", number_format: "language", date_format: "DMY" }, states: {} };
flaeche._hass = hass;
flaeche._daten = { sprache: "en" };

const englisch = flaeche._kartenHass({ dataset: { sprache: "en" } });
assert.equal(englisch.locale.language, "en");
assert.equal(englisch.locale.date_format, "DMY");
assert.equal(englisch.states, hass.states);
assert.equal(flaeche._kartenHass({ dataset: { sprache: "en" } }), englisch);
assert.equal(flaeche._kartenHass({ dataset: { sprache: "" } }).locale.language, "en");
assert.equal(flaeche._kartenHass({ dataset: { sprache: "de" } }), hass);
console.log("ok");
