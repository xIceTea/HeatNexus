/**
 * Marke im Kopf der Automatik und Zeile „Heizkreise“ im Systemstatus, wenn die Steuerung den Kreis abschaltet.
 *
 * Aufruf: `node automatik-marke.mjs <panel.js>`. Nur die Marke und der Text der Zeile werden geprüft.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const element = new klasse();
element._hass = { states: {}, callWS: async () => ({}) };
element._anordnung = { einstellungen: {} };
element._zeichnen = () => {};
element._melden = () => {};

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const kreis = (extra = {}) => ({ heizkreis: "hk", name: "Heizkreis Süd", konfig: { aktiv: true, modus: "schalten" }, zustand: "programm", begruendung: "", kern: {}, entitaeten: {}, ...extra });
const marke = (k) => element._automatikKarte(k, { darf_aendern: true }).querySelector(".automatik-marke");

{
  const m = marke(kreis());
  pruefen(m.textContent === "Heizen nach Programm" && m.className.includes("z-programm"), "Marke: im Programm „Heizen nach Programm“", m.textContent);
}
{
  const m = marke(kreis({ heizkreis_aus: true }));
  pruefen(m.textContent === "Heizkreis aus" && !m.className.includes("z-programm"), "Marke: an der Steuerung aus „Heizkreis aus“", [m.textContent, m.className]);
}
{
  const m = marke(kreis({ zustand: "sonnentag", heizkreis_aus: true }));
  pruefen(m.textContent === "Sonnentag", "Marke: ein Eingriff der Automatik bleibt stehen", m.textContent);
}

const zustand = (state, attributes = {}) => ({ state, attributes });
const kreise = [
  { titel: "HK1", automatik: "sensor.hk1" },
  { titel: "HK2", automatik: "sensor.hk2" },
];
element._hass.states = { "sensor.hk1": zustand("programm"), "sensor.hk2": zustand("programm") };
pruefen(element._kreiseText(kreise) === "Heizen nach Programm", "Systemstatus: alle im Programm", element._kreiseText(kreise));
element._hass.states["sensor.hk2"] = zustand("programm", { heizkreis_aus: true });
pruefen(element._kreiseText(kreise) === "HK2: aus", "Systemstatus: ein abgeschalteter Kreis steht mit Namen", element._kreiseText(kreise));
element._hass.states["sensor.hk1"] = zustand("programm", { heizkreis_aus: true });
pruefen(element._kreiseText(kreise) === "HK1: aus\nHK2: aus", "Systemstatus: je Kreis eine Zeile", element._kreiseText(kreise));
element._hass.states["sensor.hk2"] = zustand("aus", { heizkreis_aus: true });
pruefen(element._kreiseText(kreise) === "HK1: aus\nHK2: aus", "Systemstatus: abgeschaltet auch ohne Automatik", element._kreiseText(kreise));
element._hass.states["sensor.hk1"] = zustand("programm");
element._hass.states["sensor.hk2"] = zustand("aus", { heizkreis_aus: false });
pruefen(element._kreiseText(kreise) === "Heizen nach Programm", "Systemstatus: heizt ohne Automatik nach Programm", element._kreiseText(kreise));

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
