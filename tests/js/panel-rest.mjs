/**
 * Einzelne Stellen der Oberfläche: Spaltenwahl der Anordnung, Kachel „Außentemperatur“, Abruf der Automatik.
 *
 * Aufruf: `node panel-rest.mjs <panel.js>`. Ausgabe: die Namen der bestandenen Fälle.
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
const bauen = (texte) => {
  const element = new klasse();
  element._hass = { states: {}, callWS: async () => ({}) };
  element._anordnung = { einstellungen: {} };
  element._zeichnen = () => {};
  element._melden = () => {};
  if (texte) element._texte = texte;
  return element;
};
const spalten = (element) =>
  element._anordnenLeiste().querySelector(".spaltenwahl").querySelectorAll("button").map((taste) => taste.title);

{
  const titel = spalten(bauen());
  pruefen(titel[1] === "1 Spalte" && titel[2] === "2 Spalten" && titel[4] === "4 Spalten", "Eine Spalte steht in der Einzahl", titel);
}
{
  const titel = spalten(bauen({ "1 Spalte": "1 column", "{n} Spalten": "{n} columns", "So viele Spalten, wie nebeneinander passen": "As many as fit" }));
  pruefen(titel.join("|") === "As many as fit|1 column|2 columns|3 columns|4 columns", "Die Spaltenwahl folgt der Sprache", titel);
}
{
  const element = bauen();
  const kreis = (kennwerte) => ({ heizkreis: "hk", kennwerte: { heizgrenze: 17, hysterese: 1, ...kennwerte }, entitaeten: { gedaempft: "sensor.gedaempft" } });
  const mit = element._kachelAussen(kreis({ at: 4.5, at_gedaempft: 6.2 })).querySelector(".neben");
  pruefen(mit && mit.textContent === "gedämpft 6,2\u202f°C", "Der gedämpfte Wert steht neben der Außentemperatur", mit && mit.textContent);
  const ohne = element._kachelAussen(kreis({ at: 4.5 })).querySelector(".neben");
  pruefen(!ohne, "Ohne gedämpften Wert steht kein Beisatz", ohne && ohne.textContent);
}
{
  // Zwei erzwungene Abrufe warten auf denselben laufenden; danach läuft immer nur einer.
  const element = bauen();
  let offen = 0;
  let zugleich = 0;
  let aufrufe = 0;
  element._hass.callWS = async () => {
    aufrufe += 1;
    offen += 1;
    zugleich = Math.max(zugleich, offen);
    for (let runde = 0; runde < 5; runde += 1) await Promise.resolve();
    offen -= 1;
    return { heizkreise: [] };
  };
  const erster = element._automatikHolen();
  await Promise.all([erster, element._automatikHolen(true), element._automatikHolen(true)]);
  pruefen(zugleich === 1 && aufrufe === 3, "Erzwungene Abrufe der Automatik laufen nacheinander", { zugleich, aufrufe });
  pruefen(element._automatikLaeuft === null, "Nach dem letzten Abruf läuft keiner mehr", null);
}

console.log(JSON.stringify(faelle));
