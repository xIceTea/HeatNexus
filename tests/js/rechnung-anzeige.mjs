/**
 * Rechnungen und Schreibweisen des Panels gegen Werte, die hier von Hand feststehen.
 *
 * Aufruf: `node rechnung-anzeige.mjs <panel.js> <fall>`; ein falsches Ergebnis bricht mit Beleg ab.
 */

import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, fall] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const { zahl } = await import(new URL("./teile/automatik.js", pathToFileURL(pfadPanel)).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
const text = (knoten) => String((knoten && knoten.textContent) || "");

function panel({ sprache = "de", format = "language", zeit = "language", grad = "°C", states = {} } = {}) {
  const element = new klasse();
  element._hass = {
    language: sprache,
    config: { time_zone: "Europe/Vienna", unit_system: { temperature: grad } },
    locale: { language: sprache, number_format: format, time_format: zeit, date_format: "language", time_zone: "server" },
    states,
  };
  element._daten = { sprache, anlagen: [] };
  element._bindungen = [];
  element._hilfe = {};
  element._aktualisieren = () => element._bindungen.forEach((bindung) => bindung());
  return element;
}

const FAELLE = {
  /** 12345 kWh sind in jedem Zahlenformat zwölftausend und nicht zwölf. */
  tausender() {
    const zeile = (wahl, kwh) => panel(wahl)._hkWaerme({ kwh, je_kwh: 9.5 });
    const soll = [
      [{ sprache: "de" }, "12.345\u202fkWh Wärme zu 9,5\u202fct"],
      [{ sprache: "nl" }, "12.345\u202fkWh Wärme zu 9,5\u202fct"],
      [{ sprache: "en" }, "12,345\u202fkWh Wärme zu 9.5\u202fct"],
      [{ sprache: "de", format: "comma_decimal" }, "12,345\u202fkWh Wärme zu 9.5\u202fct"],
      [{ sprache: "en", format: "decimal_comma" }, "12.345\u202fkWh Wärme zu 9,5\u202fct"],
      [{ sprache: "en", format: "none" }, "12345\u202fkWh Wärme zu 9.5\u202fct"],
    ];
    soll.forEach(([wahl, erwartet]) => assert.equal(zeile(wahl, 12345), erwartet, JSON.stringify(wahl)));
    assert.match(zeile({ sprache: "en" }, 1234567), /^1,234,567\u202f/);
    // Ein Dezimalkomma mit drei Stellen bleibt eines, solange keine Tausender davorstehen können.
    assert.equal(panel({ sprache: "en" })._dezimal("0,125 kg, 21,5 °C"), "0.125 kg, 21.5 °C");
    assert.equal(panel({ sprache: "en" })._dezimal("1234,567 kWh"), "1234.567 kWh");
  },

  /** Was auf null gerundet ist, trägt kein Minus; eine echte negative Zahl behält es. */
  minus_null() {
    const element = panel({
      states: {
        "sensor.aussen": { state: "-0.0", attributes: { unit_of_measurement: "°C" } },
        "sensor.kalt": { state: "-0.5", attributes: { unit_of_measurement: "°C" } },
      },
    });
    assert.equal(element._festeZahl(-0.04, 1), "0,0");
    assert.equal(element._spCent(-0.04), "0,0\u202fct");
    assert.equal(element._zahlText(-0.04), "0,0");
    assert.equal(zahl(-0.4, 0), "0");
    assert.equal(element._text("sensor.aussen"), "0.0\u202f°C");
    assert.equal(element._text("sensor.kalt"), "−0.5\u202f°C");
    assert.equal(element._festeZahl(-0.05, 2), "−0,05");
    assert.equal(element._festeZahl(-0.25, 1), "−0,3");
    assert.equal(element._festeZahl(-1000, 0), "−1.000");
    assert.equal(panel({ sprache: "en" })._festeZahl(-0.04, 1), "0.0");
  },
};

FAELLE[fall]();
console.log("in Ordnung");
