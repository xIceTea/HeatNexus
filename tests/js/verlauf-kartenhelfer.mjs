/**
 * Verlauf ohne vorher geöffnetes Dashboard: Die Kartenhelfer werden nachgeladen.
 *
 * Aufruf: `node verlauf-kartenhelfer.mjs <panel.js>`. Ausgabe: JSON mit den geprüften Fällen.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
if (!klasse) throw new Error("Die Oberfläche hat kein Element angemeldet");

const geladen = [];
// Wie in Home Assistant: Erst das Dashboard-Modul setzt `window.loadCardHelpers`.
globalThis.customElements.define(
  "partial-panel-resolver",
  class {
    _getRoutes(panels) {
      const routes = {};
      for (const panel of panels) {
        routes[panel.url_path] = {
          load: async () => {
            geladen.push(panel.component_name);
            window.loadCardHelpers = async () => ({
              createCardElement: (konfig) => Object.assign(document.createElement("div"), { konfig }),
            });
          },
        };
      }
      return { routes };
    }
  }
);

const faelle = [];
delete window.loadCardHelpers;
const element = new klasse();
element._hass = { states: {} };
element._verlaufskarten = [];
const platz = document.createElement("div");
platz.dataset.stunden = "48";
element.shadowRoot.appendChild(platz);
await element._verlaufNeuLaden(platz, new Set(["sensor.kessel"]));
const karte = element._verlaufskarten[0];
if (geladen.join() !== "lovelace") throw new Error(`Dashboard-Modul nicht geladen: ${geladen}`);
if (!karte || karte.konfig.type !== "history-graph") throw new Error("Keine Verlaufskarte gebaut");
if (JSON.stringify(karte.konfig.entities) !== '["sensor.kessel"]') throw new Error("Falsche Linien");
faelle.push("ohne Dashboard: Kartenhelfer nachgeladen, Verlaufskarte gebaut");

platz.dataset.namen = JSON.stringify({ "sensor.puffer": "Puffer oben" });
await element._verlaufNeuLaden(platz, new Set(["sensor.puffer"]));
if (JSON.stringify(element._verlaufskarten[0].konfig.entities) !== '[{"entity":"sensor.puffer","name":"Puffer oben"}]') {
  throw new Error("Die Legende nennt nicht den Titel der Linie");
}
if (element._verlaufskarten.length !== 1) throw new Error("Die ersetzte Karte blieb in der Liste");
if (geladen.length !== 1) throw new Error("Dashboard-Modul doppelt geladen");
faelle.push("zweiter Aufruf: Kartenhelfer stehen schon bereit");

await element._verlaufNeuLaden(platz, new Set());
if (platz.children.length || element._verlaufskarten.length) throw new Error("Ohne Linie blieb eine Verlaufskarte");
platz.dataset.verlauf = "1";
// Die Attrappe kennt keine Auswahl mit Komma; hier zählt nur der Verlauf mit wählbaren Linien.
element.shadowRoot.querySelectorAll = (wahl) => element.shadowRoot._alle(wahl.split(",")[0], []);
await element._verlaufKarteLaden();
if (platz.children.length) throw new Error("Ohne Linie entstand beim Aufbau eine Verlaufskarte");
faelle.push("ohne Linie: keine Verlaufskarte");

// Ein Reiter ohne Diagramm und ein Wechsel während des Ladens lassen keine Karte zurück.
const neuerPlatz = () => {
  const neu = document.createElement("div");
  neu.dataset.verlauf = "1";
  neu.dataset.stunden = "48";
  neu.dataset.entities = '["sensor.kessel"]';
  element.shadowRoot.replaceChildren(neu);
  return neu;
};
neuerPlatz();
await element._verlaufKarteLaden();
if (element._verlaufskarten.length !== 1) throw new Error("Keine Verlaufskarte beim Aufbau");
element.shadowRoot.replaceChildren();
await element._verlaufKarteLaden();
if (element._verlaufskarten.length) throw new Error("Ohne Platz blieb die alte Karte in der Liste");
faelle.push("Reiter ohne Diagramm: keine Karte bleibt zurück");

neuerPlatz();
const laden = element._verlaufKarteLaden();
element.shadowRoot.replaceChildren();
await laden;
const alterPlatz = neuerPlatz();
const neuLaden = element._verlaufNeuLaden(alterPlatz, new Set(["sensor.kessel"]));
element.shadowRoot.replaceChildren();
await neuLaden;
if (element._verlaufskarten.length) throw new Error("Eine Karte ohne Platz bekommt weiter Werte");
faelle.push("Wechsel beim Laden: keine Karte ohne Platz");

console.log(JSON.stringify({ faelle }));
