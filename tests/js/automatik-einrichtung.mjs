/**
 * Dialog „Automatik einrichten“: Werte der Listen, Bauart der Wärmequellen, Haupttaste, Abschnitt Fremdwärme.
 *
 * Aufruf: `node automatik-einrichtung.mjs <panel.js>`. Die Listen werden direkt gebaut, der Dialog über `_automatikDialog`.
 */

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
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
const text = (knoten) => String((knoten && knoten.textContent) || "");

const STAATEN = {
  "climate.bad": { state: "heat", attributes: { current_temperature: 21.6, temperature: 21.5 } },
  "binary_sensor.ofen": { state: "on", attributes: {} },
};
const KANDIDATEN = {
  temperatur: [{ entity_id: "climate.bad", name: "Bad", bereich: "", art: "thermostat", wert: "21.6 °C → 21.5 °C" }],
  wetter: [{ entity_id: "weather.test", name: "Wetter", bereich: "" }],
  pv: [],
  pv_ist: [],
  personen: [],
  fenster: [],
  vorrang: [{ entity_id: "binary_sensor.ofen", name: "Kaminofen Wärmelieferung", bereich: "Keller", wert: "on", bauart: "Ofen" }],
};

const panel = (sprache) => {
  const element = new klasse();
  element._hass = {
    states: STAATEN,
    entities: { "binary_sensor.ofen": { platform: "heatnexus" } },
    locale: { language: sprache, number_format: "language" },
    language: sprache,
    callWS: async (nachricht) => (nachricht.type === "heatnexus/automatik/kandidaten" ? KANDIDATEN : {}),
  };
  element._sprache = sprache;
  if (sprache !== "de") element._texte = JSON.parse(readFileSync(join(dirname(pfadPanel), "..", "sprachen", `${sprache}.json`), "utf-8"));
  element._anordnung = { einstellungen: {} };
  element._zeichnen = () => {};
  element._melden = () => {};
  return element;
};
const zeilen = (element, liste) => element._automatikHaken(liste).querySelectorAll("label").map(text);

{
  const de = panel("de");
  const [thermostat] = zeilen(de, KANDIDATEN.temperatur);
  pruefen(thermostat.includes("21,6\u202f°C → 21,5\u202f°C"), "Liste: Thermostat in de mit Komma", thermostat);
  const [ofen] = zeilen(de, KANDIDATEN.vorrang);
  pruefen(ofen.includes(" · Ofen · ") && ofen.endsWith("Ein") && !ofen.includes("on"), "Liste: Ofen mit Bauart und Zustand in de", ofen);
  const en = panel("en");
  pruefen(zeilen(en, KANDIDATEN.temperatur)[0].includes("21.6\u202f°C"), "Liste: Thermostat in en mit Punkt", zeilen(en, KANDIDATEN.temperatur));
  const [ofenEn] = zeilen(en, KANDIDATEN.vorrang);
  pruefen(ofenEn.includes("Stove") && ofenEn.endsWith("On"), "Liste: Ofen mit Bauart und Zustand in en", ofenEn);
}

{
  const de = panel("de");
  await de._automatikDialog({ heizkreis: "hk", name: "Heizkreis Süd", eingerichtet: true, konfig: { raeume: [], vorrang: [], heizkurve: {} } });
  const wurzel = de.shadowRoot || de;
  const dialog = wurzel.querySelector(".automatik-dialog");
  const tasten = dialog.querySelectorAll("button").filter((t) => ["Übernehmen", "Abbrechen"].includes(text(t)));
  const haupt = tasten.find((t) => text(t) === "Übernehmen");
  const neben = tasten.find((t) => text(t) === "Abbrechen");
  pruefen(haupt.className.includes("akzent") && !neben.className.includes("akzent"), "Dialog: „Übernehmen“ ist die gefüllte Haupttaste", [haupt.className, neben.className]);
  const abschnitt = dialog.querySelectorAll("section").find((s) => text(s.querySelector("h4")).includes("Fremdwärme"));
  const absaetze = abschnitt.querySelectorAll(".automatik-unter").map(text);
  pruefen(absaetze.length >= 4, "Dialog: Fremdwärme in kurzen Absätzen", absaetze);
  pruefen(absaetze.some((a) => a.includes("an seinem Gerät fest")), "Dialog: Fremdwärme nennt, wo der Bereich des Ofens steht", absaetze);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
