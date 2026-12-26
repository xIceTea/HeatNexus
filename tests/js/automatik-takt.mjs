/**
 * Der Takt des Reiters „Automatik“ über Abbau und Rückkehr derselben Oberfläche hinweg.
 *
 * Aufruf: `node automatik-takt.mjs <panel.js>`
 * Ausgabe: ein JSON-Objekt; geprüft wird in `test_oberflaeche_automatik_takt.py`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
const zeit = browserAttrappe();
console.warn = () => {};

await import(pathToFileURL(pfadPanel).href);
const { AUTOMATIK_TAKT_MS } = await import(new URL("teile/automatik.js", pathToFileURL(pfadPanel)).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const abwarten = async () => {
  for (let runde = 0; runde < 8; runde++) await Promise.resolve();
};

const flaeche = new klasse();
flaeche.isConnected = true;
flaeche._reiter = "automatik";
let abrufe = 0;
flaeche.hass = {
  states: {},
  user: { is_admin: true },
  language: "de",
  locale: { language: "de" },
  callWS: async (nachricht) => {
    if (nachricht.type === "heatnexus/automatik") abrufe += 1;
    return nachricht.type === "heatnexus/automatik" ? { heizkreise: [] } : {};
  },
  callService: async () => true,
};
flaeche.panel = { config: { daten: { anlagen: [{ id: "a", name: "Anlage A" }] } } };
await abwarten();

/** Eine Minute später: Der Takt fragt nach, sofern er noch läuft. */
const eineMinuteSpaeter = async () => {
  const vorher = abrufe;
  flaeche._automatikZeit = 0;
  zeit.takteAusloesen(AUTOMATIK_TAKT_MS);
  await abwarten();
  return abrufe - vorher;
};

const befund = { vorDemAbbau: await eineMinuteSpaeter() };
flaeche.disconnectedCallback();
befund.abgebaut = await eineMinuteSpaeter();
flaeche.connectedCallback();
await abwarten();
befund.nachDerRueckkehr = await eineMinuteSpaeter();

// Bricht der Abruf ab, folgt der nächste Versuch nach Sekunden und nicht erst mit dem Takt.
const antworten = flaeche._hass.callWS;
flaeche._hass.callWS = async (nachricht) => {
  if (nachricht.type !== "heatnexus/automatik") return antworten(nachricht);
  abrufe += 1;
  throw new Error("Verbindung getrennt");
};
await eineMinuteSpaeter();
const abgebrochen = abrufe;
flaeche._automatikHolen();
await abwarten();
befund.vorDemVersuch = abrufe - abgebrochen;
flaeche._hass.callWS = antworten;
zeit.zeitBis(3000);
await abwarten();
befund.nachDreiSekunden = abrufe - abgebrochen;

console.log(JSON.stringify(befund));
