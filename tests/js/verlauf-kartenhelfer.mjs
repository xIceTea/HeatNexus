/**
 * Verlauf ohne vorher geöffnetes Dashboard: Die Kartenhelfer werden nachgeladen.
 *
 * Aufruf: `node verlauf-kartenhelfer.mjs <panel.js>`. Ausgabe: JSON mit den geprüften Fällen.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
const zeit = browserAttrappe();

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

// Mit `IntersectionObserver` lädt ein Diagramm erst in der Nähe des Bildrands.
const waechter = [];
globalThis.IntersectionObserver = class {
  constructor(ruf) {
    this.ruf = ruf;
    this.ziele = new Set();
    waechter.push(this);
  }
  observe(ziel) {
    this.ziele.add(ziel);
  }
  unobserve(ziel) {
    this.ziele.delete(ziel);
  }
  disconnect() {
    this.ziele.clear();
    this.getrennt = true;
  }
};
const abwarten = async () => {
  for (let runde = 0; runde < 8; runde++) await Promise.resolve();
};
const beobachtet = async (anzahl, zu = []) => {
  if (element._aufbauAbbruch) element._aufbauAbbruch.abort();
  element._aufbauAbbruch = new AbortController();
  const plaetze = Array.from({ length: anzahl }, (_, nummer) => {
    const neu = neuerPlatz();
    const closest = neu.closest.bind(neu);
    neu.closest = (wahl) => (wahl === "details:not([open])" ? (zu.includes(nummer) ? neu : null) : closest(wahl));
    return neu;
  });
  element.shadowRoot.replaceChildren(...plaetze);
  await element._verlaufKarteLaden();
  await abwarten();
  return { plaetze, wache: waechter.at(-1), karten: () => plaetze.map((einer) => einer.children.length).join() };
};
{
  const { plaetze, wache, karten } = await beobachtet(2);
  if (karten() !== "0,0") throw new Error(`Diagramm außerhalb des Bilds geladen: ${karten()}`);
  wache.ruf([{ isIntersecting: false, target: plaetze[0] }, { isIntersecting: true, target: plaetze[1] }]);
  await abwarten();
  if (karten() !== "0,1" || wache.ziele.has(plaetze[1])) throw new Error(`Nur das sichtbare Diagramm lädt: ${karten()}`);
  await element._verlaufNeuLaden(plaetze[0], new Set(["sensor.puffer"]));
  const [eigene] = plaetze[0].children;
  wache.ruf([{ isIntersecting: true, target: plaetze[0] }]);
  await abwarten();
  if (plaetze[0].children[0] !== eigene) throw new Error("Die Karte nach einer Linienwahl entstand doppelt");
  faelle.push("in Sichtnähe: nur das sichtbare Diagramm lädt, und nur einmal");
}
{
  const { plaetze, wache, karten } = await beobachtet(2, [1]);
  zeit.zeitLaufenLassen();
  await abwarten();
  if (karten() !== "1,0") throw new Error(`Für den Ausdruck fehlt ein aufgeklapptes Diagramm: ${karten()}`);
  wache.ruf([{ isIntersecting: true, target: plaetze[1] }]);
  await abwarten();
  if (karten() !== "1,1") throw new Error("Nach dem Aufklappen fehlt das Diagramm");
  faelle.push("Ausdruck und eingeklappte Karte: aufgeklappte laden nach, eingeklappte beim Aufklappen");
}
{
  const { wache, karten } = await beobachtet(1);
  element.disconnectedCallback();
  zeit.zeitLaufenLassen();
  await abwarten();
  if (!wache.getrennt || karten() !== "0") throw new Error("Nach dem Verlassen lädt noch ein Diagramm");
  faelle.push("Verlassen: Beobachter getrennt");
}
delete globalThis.IntersectionObserver;

// Die freigehaltene Höhe folgt der Zahl der Einheiten.
{
  const wert = (einheit) => ({ state: "1", attributes: { unit_of_measurement: einheit } });
  element._hass = { states: { "sensor.a": wert("°C"), "sensor.b": wert("°C"), "sensor.c": wert("%"), "sensor.d": { state: "on", attributes: {} } } };
  const neu = document.createElement("div");
  const anzahl = (...kennungen) => {
    element._diagrammPlatz(neu, kennungen);
    return neu.style["--diagramme"];
  };
  const stand = [anzahl("sensor.a", "sensor.b"), anzahl("sensor.a", "sensor.c", "sensor.d", "sensor.fehlt"), anzahl()].join();
  if (stand !== "1,2,0" || !neu.classList.contains("diagrammplatz")) throw new Error(`Falsche Höhe für das Diagramm: ${stand}`);
  faelle.push("Höhe: ein Diagramm je Einheit");
}

console.log(JSON.stringify({ faelle }));
