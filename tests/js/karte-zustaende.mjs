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

// HeatNexus auf Deutsch, Profil auf Englisch: Zahlen stehen wie die Beschriftung auf Deutsch.
const deutsch = new Klasse();
deutsch.setConfig({});
deutsch.hass = {
  locale: { language: "en", number_format: "language" },
  states: { "sensor.temp": { state: "21.5", attributes: { unit_of_measurement: "°C" } } },
  entities: {},
  themes: { darkMode: false },
  formatEntityState: () => "21.5 °C",
  callWS: async ({ type, mit_sprache }) =>
    type === "heatnexus/texte" && mit_sprache ? { texte: {}, sprache: "de" } : antworten[type],
};
await deutsch._laden;
assert.equal(deutsch._text("sensor.temp"), "21,5\u202f°C");
// Eine fremde Entität rechnet nichts neu, eine gelesene und eine geänderte Umgebung schon.
let durchlaeufe = 0;
deutsch._bindungen = [() => { durchlaeufe += 1; }];
const setzen = (neu) => { deutsch.hass = { ...deutsch._hass, ...neu }; return durchlaeufe; };
const zustand = (state) => ({ state, attributes: { unit_of_measurement: "°C" } });
assert.equal(setzen({ states: { ...deutsch._hass.states, "light.fremd": { state: "on", attributes: {} } } }), 0);
assert.equal(setzen({ states: { ...deutsch._hass.states, "sensor.temp": zustand("22") } }), 1);
assert.equal(setzen({ themes: { darkMode: true } }), 2);
assert.equal(setzen({ formatEntityState: () => "22,0 °C" }), 3);
// Bis zur ersten Antwort ist offen, ob es Anlagen gibt.
let antworte;
const ladend = new Klasse();
ladend.setConfig({});
ladend._zeichnen();
const hinweis = () => ladend.shadowRoot.querySelector(".hinweis").textContent;
assert.equal(hinweis(), "Das Schaubild wird geladen.");
// Ohne Wörterbuch gilt die Sprache des Nutzers, auch wenn der Abruf scheitert.
document.documentElement = { lang: "nl" };
ladend._gebaut = false;
ladend._zeichnen();
assert.equal(hinweis(), "Het schema wordt geladen.");
ladend._abrufFehler = true;
ladend._gebaut = false;
ladend._zeichnen();
assert.equal(hinweis(), "Het schema kon niet worden geladen.");
document.documentElement = undefined;
ladend._abrufFehler = false;
ladend._gebaut = false;
ladend._zeichnen();
ladend.hass = {
  states: {},
  entities: {},
  themes: { darkMode: false },
  callWS: ({ type }) =>
    type === "heatnexus/schaubild" ? new Promise((fertig) => { antworte = () => fertig([]); }) : Promise.resolve({}),
};
assert.equal(hinweis(), "Das Schaubild wird geladen.");
antworte();
await ladend._laden;
assert.equal(hinweis(), "Noch keine Anlage eingelesen.");
// Zwei Wechsel der Konfiguration kurz nacheinander: Die spätere Antwort auf die ältere Anfrage gilt nicht.
const wechselnd = new Klasse();
const offeneAntworten = [];
wechselnd.setConfig({});
wechselnd.hass = {
  states: {},
  entities: {},
  themes: { darkMode: false },
  callWS: ({ type }) =>
    type === "heatnexus/schaubild" ? new Promise((fertig) => { offeneAntworten.push(fertig); }) : Promise.resolve({}),
};
const erste = wechselnd._laden;
wechselnd.setConfig({ werte: ["sensor.neu"] });
offeneAntworten[1]([{ id: "neu" }]);
wechselnd._zeichnen = () => {};
await wechselnd._laden;
offeneAntworten[0]([{ id: "alt" }]);
await erste;
assert.deepEqual(wechselnd._anlagen, [{ id: "neu" }]);
console.log("ok");
