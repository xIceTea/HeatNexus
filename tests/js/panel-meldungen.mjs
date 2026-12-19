/**
 * Meldungen in der Leiste von Home Assistant erscheinen in der eingestellten Sprache, auch bei Fehlern.
 *
 * Aufruf: `node panel-meldungen.mjs <panel.js>`. Geprüft wird der Text des Ereignisses `hass-notification`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};

const element = new klasse();
element._texte = {
  "Die Anordnung konnte nicht gespeichert werden.": "The layout could not be saved.",
  "Die Automatik hat die Änderung nicht übernommen.": "The automation did not accept the change.",
};
const gemeldet = [];
element.addEventListener("hass-notification", (ereignis) => gemeldet.push(ereignis.detail.message));

element._melden("Die Anordnung konnte nicht gespeichert werden.");
pruefen(gemeldet.at(-1) === "The layout could not be saved.", "Meldung: deutscher Text wird übersetzt", gemeldet);

element._melden("The layout could not be saved.");
pruefen(gemeldet.at(-1) === "The layout could not be saved.", "Meldung: schon übersetzter Text bleibt", gemeldet);

element._hass = { callService: () => Promise.reject(new Error("nicht erreichbar")) };
const taste = element._empfehlungsTaste("button.hk_vorschlag_uebernehmen", "uebernehmen");
taste.ausloesen("click");
// Die Ablehnung kommt über zwei Mikroaufgaben an: abgelehntes Versprechen, dann `catch`.
await Promise.resolve();
await Promise.resolve();
pruefen(
  gemeldet.at(-1) === "The automation did not accept the change.",
  "Schaubild: abgelehnte Taste meldet den Fehler",
  gemeldet
);

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
