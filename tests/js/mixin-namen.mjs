/**
 * Methodennamen, die zwei Mixins der Oberfläche zugleich belegen.
 *
 * Aufruf: `node mixin-namen.mjs <modul.js> [mehr.js …]`
 * Ausgabe: je Element die Zahl seiner Stufen und die verdeckten Namen. Wer `super.<name>`
 * aufruft, ergänzt die Methode darunter und verdeckt sie nicht.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

browserAttrappe();
console.warn = () => {};
for (const pfad of process.argv.slice(2)) await import(pathToFileURL(pfad).href);

/** Der Quelltext hinter einem Namen, auch bei `get` und `set`. */
const quelle = ({ value, get, set }) => [value, get, set].filter((f) => typeof f === "function").join("\n");

function verdeckt(klasse) {
  const gesehen = new Map();
  const doppelt = [];
  let stufen = 0;
  for (let p = klasse.prototype; p && p !== globalThis.HTMLElement.prototype; p = Object.getPrototypeOf(p)) {
    stufen++;
    for (const [name, eintrag] of Object.entries(Object.getOwnPropertyDescriptors(p))) {
      if (name === "constructor") continue;
      if (gesehen.has(name) && !gesehen.get(name).includes(`super.${name}`)) doppelt.push(name);
      gesehen.set(name, quelle(eintrag));
    }
  }
  return { stufen, doppelt };
}

const befund = {};
for (const [name, klasse] of globalThis.customElements._klassen) befund[name] = verdeckt(klasse);
console.log(JSON.stringify(befund));
