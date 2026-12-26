/** Wischen zwischen den Reitern. Aufruf: `node wischen.mjs <wischen.js>`. */

import { pathToFileURL } from "node:url";

const { WischenMixin } = await import(pathToFileURL(process.argv[2]).href);
globalThis.window = { innerWidth: 390 };
globalThis.getComputedStyle = (knoten) => knoten.stil || {};

const element = new (WischenMixin(class {}))();
const geoeffnet = [];
const tasten = ["uebersicht", "zeitprogramme", "wartung"].map((reiter) => ({
  dataset: { reiter },
  click: () => (geoeffnet.push(reiter), (element._reiter = reiter)),
}));
element.shadowRoot = { querySelectorAll: (wahl) => (wahl === "[data-reiter]" ? tasten : []) };
const hoerer = {};
const flaeche = { classList: { add() {} }, addEventListener: (art, ruf) => (hoerer[art] = ruf) };
element._wischenAnmelden(flaeche);

/** Ein Wisch von `x` um `quer` und `hoch`; liefert den Reiter danach. */
function wisch(reiter, quer, { x = 200, hoch = 0, ziel = { tagName: "DIV" }, finger = 1 } = {}) {
  element._reiter = reiter;
  const punkt = { clientX: x, clientY: 300 };
  hoerer.touchstart({ touches: Array(finger).fill(punkt), target: { isConnected: true, parentElement: flaeche, ...ziel } });
  hoerer.touchend({ changedTouches: [{ clientX: x + quer, clientY: 300 + hoch }] });
  return element._reiter;
}

const ergebnis = {
  links: wisch("uebersicht", -120),
  rechts: wisch("wartung", 120),
  anfang: wisch("uebersicht", 120),
  ende: wisch("wartung", -120),
  kurz: wisch("uebersicht", -40),
  schraeg: wisch("uebersicht", -120, { hoch: 90 }),
  vom_rand: wisch("zeitprogramme", 120, { x: 10 }),
  zwei_finger: wisch("uebersicht", -120, { finger: 2 }),
  rollbereich: wisch("uebersicht", -120, { ziel: { stil: { overflowX: "auto" }, scrollWidth: 900, clientWidth: 300 } }),
  diagramm: wisch("uebersicht", -120, { ziel: { stil: { touchAction: "pan-y" } } }),
  verlauf: wisch("uebersicht", -120, { ziel: { tagName: "HUI-HISTORY-GRAPH-CARD", parentElement: { dataset: { verlauf: "1" } } } }),
  hybridkarte: wisch("uebersicht", -120, { ziel: { dataset: { karte: "{}" } } }),
  feld: wisch("uebersicht", -120, { ziel: { tagName: "INPUT" } }),
  neu_gebaut: wisch("uebersicht", -120, { ziel: { isConnected: false, tagName: "DIV" } }),
};
element._anordnen = true;
ergebnis.anordnen = wisch("uebersicht", -120);
console.log(JSON.stringify(ergebnis));
