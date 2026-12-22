/**
 * Karte „An der Anlage geändert“ im Reiter „Auswertung“.
 *
 * Aufruf: `node befund-aenderungen.mjs <panel.js>`; ein Fehlschlag bricht ab.
 */

import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

browserAttrappe();
await import(pathToFileURL(process.argv[2]).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
const element = new klasse();
element._hass = { states: {}, locale: { language: "de" }, config: { time_zone: "Europe/Vienna" } };

const zeile = (datum, zeit, name, alt, neu) => ({ datum, zeit, art: "anlage", geraet: "Heizkreis", name, alt, neu });
const anlage = { id: "A", name: "Haus" };
element._daten = { anlagen: [anlage] };

element._befund = { A: { aenderungen: [] } };
assert.equal(element._aenderungskarte(anlage), null, "ohne Änderung keine Karte");

element._befund = {
  A: { aenderungen: [zeile("2026-12-20", "08:15", "Betriebswahl", "Programm 1", "Programm 2"), zeile("2026-12-18", "17:00", "Heizgrenze", null, "15,0 °C")] },
};
const karte = element._aenderungskarte(anlage);
assert.ok(karte.querySelector(".falt-inhalt").hidden, "zugeklappt");
assert.ok(karte.querySelector(".falt-text").textContent.startsWith("2 Änderungen · "));
const werte = karte.querySelectorAll(".befund-aenderungswert").map((el) => el.textContent);
assert.deepEqual(werte, ["von Programm 1 auf Programm 2", "auf 15,0 °C"]);
assert.equal(karte.querySelectorAll(".befund-lauftag").length, 2);

const viele = Array.from({ length: 12 }, (_, i) => zeile(`2026-12-${20 - i}`, "08:00", "Heizgrenze", "14", "15"));
element._befund = { A: { aenderungen: viele } };
assert.ok(element._aenderungskarte(anlage).querySelector("summary").textContent.startsWith("4"), "ältere eingeklappt");
// Der Punkt einer Softwarefassung bleibt, auch wenn das Zahlenformat ein Dezimalkomma schreibt.
element._panelSprache = () => "en";
element._hass.locale = { language: "en", number_format: "decimal_comma" };
element._befund = { A: { aenderungen: [{ ...zeile("2026-12-20", "08:15", "Software", "V 3.43", "V 9.98"), art: "software" }, zeile("2026-12-19", "08:15", "Heizgrenze", "14.5", "15.5")] } };
const englisch = element._aenderungskarte(anlage).querySelectorAll(".befund-aenderungswert").map((el) => el.textContent);
assert.deepEqual(englisch, ["von V 3.43 auf V 9.98", "von 14,5 auf 15,5"]);
console.log("ok");
