/**
 * Das Zahlenfeld der Steuerung: was es sendet und was danach darin steht.
 *
 * Aufruf: `node zahlenfeld.mjs <panel.js>`; ausgegeben wird das Ergebnis je Fall.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
const uhr = browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
console.warn = () => {};

const KENNUNG = "number.probe";
const abwarten = async () => {
  for (let runde = 0; runde < 12; runde++) await Promise.resolve();
};

function bauen(state, attributes, ablehnen = false) {
  const element = new klasse();
  const gesendet = [];
  element._hass = {
    states: { [KENNUNG]: { entity_id: KENNUNG, state, attributes } },
    callService: async (bereich, dienst, daten) => {
      gesendet.push(daten.value);
      if (ablehnen) throw new Error("out of range");
    },
  };
  element._bindungen = [];
  element._wartend = [];
  const zeile = element._zahlFeld("Probe", KENNUNG);
  element.shadowRoot.appendChild(zeile);
  element._aktualisieren = () => element._bindungen.forEach((bindung) => bindung());
  element._aktualisieren();
  return { element, zeile, feld: zeile.querySelectorAll("input")[0], gesendet };
}

const ergebnis = {};

{
  const { feld, gesendet } = bauen("1.5", { min: -3, max: 3, step: 0.5 });
  feld.focus();
  feld.value = "";
  feld.ausloesen("input");
  uhr.zeitBis(2500);
  await abwarten();
  ergebnis.leer_gesendet = [...gesendet];
  feld.ausloesen("change");
  feld.blur();
  feld.ausloesen("blur");
  await abwarten();
  ergebnis.leer_verlassen = [gesendet.length, String(feld.value)];
}

{
  const { feld, gesendet } = bauen("55", { min: 30, max: 75, step: 1 }, true);
  feld.focus();
  feld.value = "90";
  feld.ausloesen("change");
  feld.blur();
  await abwarten();
  ergebnis.abgelehnt = [[...gesendet], String(feld.value)];
}

{
  const { element, feld, gesendet } = bauen("55", { min: 30, max: 75, step: 1 });
  feld.focus();
  feld.value = "60";
  element._aktualisieren();
  ergebnis.beim_tippen = String(feld.value);
  feld.ausloesen("change");
  feld.blur();
  await abwarten();
  element._aktualisieren();
  ergebnis.angenommen = [[...gesendet], String(feld.value)];
}

{
  const { feld, zeile, gesendet } = bauen("55", { min: 30, max: 75, step: 1 });
  feld.focus();
  feld.value = "";
  zeile.querySelectorAll("button")[1].ausloesen("click");
  ergebnis.leer_erhoeht = String(feld.value);
  uhr.zeitBis(9000);
  await abwarten();
  ergebnis.leer_erhoeht_gesendet = [...gesendet];
}

{
  const { feld, zeile, gesendet } = bauen("unknown", { min: 30, max: 75, step: 1 });
  feld.value = "";
  zeile.querySelectorAll("button")[1].ausloesen("click");
  uhr.zeitBis(12000);
  await abwarten();
  ergebnis.ohne_wert = [[...gesendet], String(feld.value)];
}

{
  const element = new klasse();
  const grenzen = {};
  const zeile = element._automatikGrenzZeile("Heizbetrieb bis", null, 0, 30, true, grenzen, "heizbetrieb");
  zeile.querySelectorAll(".zahl-taste").at(-1).ausloesen("click");
  ergebnis.grenze_ohne_wert = String(grenzen.heizbetrieb.value);
}

{
  const { feld, gesendet } = bauen("10", { min: 0, max: 60, step: 1 });
  feld.focus();
  feld.value = "15";
  feld.ausloesen("input");
  uhr.zeitBis(15000);
  await abwarten();
  feld.ausloesen("change");
  await abwarten();
  ergebnis.einmal_gesendet = [...gesendet];
}

{
  const { element, zeile, gesendet } = bauen("10", { min: 0, max: 60, step: 1 });
  zeile.querySelectorAll("button")[1].ausloesen("click");
  element.disconnectedCallback();
  await abwarten();
  ergebnis.beim_verlassen = [...gesendet];
}

{
  const element = new klasse();
  element._hass = { states: { [KENNUNG]: { state: "10", attributes: {} } } };
  element._aktualisieren = () => {};
  const anzeige = document.createElement("div");
  const steht = (wert) => () => Number(element._hass.states[KENNUNG].state) === wert;
  const fertig = [];
  const senden = (wert) =>
    element._uebertragen(anzeige, () => new Promise((weiter) => fertig.push(weiter)), steht(wert), KENNUNG);
  senden(15);
  senden(16);
  for (const weiter of fertig) {
    weiter();
    await abwarten();
  }
  ergebnis.ueberholt_wartend = element._wartend.length;
}

// Der Zeitgeber des ersten Befehls räumt die Anzeige des zweiten nicht ab.
{
  const element = new klasse();
  element._hass = { states: {} };
  element._aktualisieren = () => {};
  const rufe = [];
  element._zeitgeber = (ruf) => rufe.push(ruf);
  const anzeige = document.createElement("div");
  await element._uebertragen(anzeige, async () => {}, null, KENNUNG);
  await element._uebertragen(anzeige, async () => {}, () => false, KENNUNG);
  rufe[0]();
  ergebnis.zweiter_befehl = anzeige.textContent;
}

process.stdout.write(JSON.stringify(ergebnis), () => process.exit(0));
