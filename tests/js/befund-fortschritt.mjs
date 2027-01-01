/**
 * Kennwerte ohne Ergebnis: Balken mit Stand und Ziel, Gründe im Fenster, gemerkte Klappzeile.
 *
 * Aufruf: `node befund-fortschritt.mjs <panel.js>`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

const panel = pathToFileURL(pfadPanel).href;
await import(panel);
const { GRUND_KURZ, fortschrittKnoten } = await import(new URL("./teile/fortschritt.js", panel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const ANLAGE = { id: "anlage-1", name: "Testhaus" };
const befund = (art, wert, mehr = {}) => ({ art, status: wert === null ? "sammelt" : "unauffaellig", wert, einheit: "%", stufe: "belastbar", angaben: {}, grund: null, fortschritt: null, vergleich: {}, ...mehr });

const element = new klasse();
const gesendet = [];
element._hass = { states: {}, callWS: async (nachricht) => (gesendet.push(nachricht.einstellungen), {}) };
element._anlagen = () => [ANLAGE];
element._befundZeit = Date.now();
element._anordnung = { einstellungen: {} };
element._zeichnen = () => {};
element._melden = () => {};

const t = (text) => element._t(text);
const zeigen = (stand, ziel, art) => {
  const knoten = fortschrittKnoten({ stand, ziel, art }, t);
  const balken = knoten.querySelector(".fortschritt-balken");
  return [String(knoten.querySelector(".fortschritt-text").textContent), balken.children[0].style.width, balken.getAttribute("aria-hidden")];
};
const bilanz = {
  knoten: { tage: zeigen(5, 7, "tage"), heiztage: zeigen(5, 7, "heiztage"), sommertage: zeigen(0, 14, "sommertage"), vergleichstage: zeigen(13, 14, "vergleichstage") },
  ohne: [fortschrittKnoten(null, t), fortschrittKnoten(undefined, t)],
  uebersetzt: String(fortschrittKnoten({ stand: 5, ziel: 7, art: "heiztage" }, () => "{n} of {m} heating days").querySelector(".fortschritt-text").textContent),
  fenster: {
    speicher: element._befundGrund(befund("waermespeicher", null, { fortschritt: { stand: 1, ziel: 14, art: "vergleichstage" } })),
    energie: element._befundGrund(befund("energie", null, { fortschritt: { stand: 5, ziel: 14, art: "sommertage" } })),
    pflege: element._befundGrund(befund("pflege_hauptreinigung", null, { fortschritt: { stand: 3, ziel: 7, art: "tage" } })),
    sockel: element._befundGrund(befund("energie", null, { grund: "sockel" })),
  },
  kurz: Object.keys(GRUND_KURZ),
  lang: Object.keys(GRUND_KURZ).map((grund) => element._befundGrund(befund("energie", null, { grund }))),
};

const zeile = (befunde) => {
  element._befund = { [ANLAGE.id]: { lage: { seit: "2026-08-01" }, abschnitte: [{ art: "heizkreis", kennung: "hk", titel: "Heizkreis Süd", befunde }] } };
  return element._befundReiter(ANLAGE)[0].knoten.querySelector(".befund-ohneliste");
};
const gemischt = [befund("vorlauf", 3), befund("naechte", null)];
const nurLeer = [befund("naechte", null)];
const klappe = { ohneWahl: zeile(gemischt).open, ohneErgebnis: zeile(nurLeer).open, nachher: [] };
for (let runde = 0; runde < 2; runde++) {
  // Der Browser klappt nach dem Klick selbst; der nächste Aufbau liest die gespeicherte Wahl.
  zeile(gemischt).querySelector("summary").ausloesen("click");
  klappe.nachher.push(zeile(gemischt).open);
}
klappe.zuTrotzLeer = zeile(nurLeer).open;
klappe.gesendet = gesendet;
bilanz.klappe = klappe;

process.stdout.write(JSON.stringify(bilanz, null, 2), () => process.exit(0));
