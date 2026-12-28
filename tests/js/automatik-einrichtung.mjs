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
  de._hass.config = { unit_system: { temperature: "°F" } };
  pruefen(!zeilen(de, KANDIDATEN.temperatur)[0].includes("°C"), "Liste: Thermostat in der Einheit von Home Assistant", zeilen(de, KANDIDATEN.temperatur));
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
  const felder = [...dialog.querySelectorAll("select"), ...dialog.querySelectorAll("input").filter((e) => e.type !== "checkbox")];
  const namenlos = felder.filter((e) => !e.getAttribute("aria-label"));
  pruefen(felder.length >= 6 && !namenlos.length, "Dialog: jedes Feld nennt seinen Namen", namenlos.map((e) => e.outerHTML || e.tagName));
  const abschnitt = dialog.querySelectorAll("section").find((s) => text(s.querySelector("h4")).includes("Fremdwärme"));
  const absaetze = abschnitt.querySelectorAll(".automatik-unter").map(text);
  pruefen(absaetze.length >= 4, "Dialog: Fremdwärme in kurzen Absätzen", absaetze);
  pruefen(absaetze.some((a) => a.includes("an seinem Gerät fest")), "Dialog: Fremdwärme nennt, wo der Bereich des Ofens steht", absaetze);
}

{
  const de = panel("de");
  const raeume = ["Bad", "Esszimmer", "Küche", "Kinderzimmer", "Schlafzimmer", "Wohnzimmer", "Büro"].map((name) => ({
    entity_id: `climate.${name.toLowerCase()}`,
    name,
    bereich: name === "Büro" ? "Dachgeschoss" : "",
    art: "thermostat",
  }));
  const kurz = de._automatikHaken(raeume.slice(0, 6));
  pruefen(!kurz.querySelector(".automatik-suche"), "Liste: kurze Liste ohne Suchfeld", kurz.className);
  const lang = de._automatikHaken(raeume, ["climate.wohnzimmer"]);
  const feld = lang.querySelector(".automatik-suche");
  pruefen(!!feld, "Liste: lange Liste mit Suchfeld", lang.className);
  const namen = () => lang.querySelectorAll(".automatik-haken-zeile").filter((z) => !z.hidden).map(text);
  pruefen(namen()[0].startsWith("Wohnzimmer"), "Liste: gewählte Einträge stehen oben", namen());
  feld.value = "dach";
  feld.dispatchEvent(new Event("input"));
  pruefen(namen().length === 1 && namen()[0].startsWith("Büro"), "Liste: Suche findet über den Bereich", namen());
  const gewaehlt = lang.querySelectorAll("input").filter((e) => e.checked).map((e) => e.value);
  pruefen(gewaehlt.includes("climate.wohnzimmer"), "Liste: ausgeblendeter Haken bleibt gewählt", gewaehlt);
  feld.value = "keller";
  feld.dispatchEvent(new Event("input"));
  const leer = lang.querySelector(".automatik-suche-leer");
  pruefen(!namen().length && !leer.hidden, "Liste: ohne Treffer steht ein Hinweis", text(leer));
}

{
  const de = panel("de");
  de._hass.states = {
    ...STAATEN,
    "sensor.abgas": { state: "58.7", attributes: { friendly_name: "BioWIN Abgastemperatur", unit_of_measurement: "°C" } },
  };
  const liste = de._automatikHaken(KANDIDATEN.temperatur, ["sensor.abgas", "sensor.weg"]);
  const [abgas, weg] = liste.querySelectorAll("label").map(text);
  pruefen(abgas.startsWith("BioWIN Abgastemperatur · 58"), "Liste: gespeicherte Wahl außerhalb der Vorschläge mit Name und Wert", abgas);
  pruefen(weg.startsWith("sensor.weg"), "Liste: gespeicherte Wahl ohne Entität bleibt sichtbar", weg);
  const gewaehlt = liste.querySelectorAll("input").filter((e) => e.checked).map((e) => e.value);
  pruefen(gewaehlt.join() === "sensor.abgas,sensor.weg", "Liste: gespeicherte Wahl bleibt gewählt", gewaehlt);
}

{
  const de = panel("de");
  const fenster = (n) => ({ raeume: ["climate.a"], fenster: Array.from({ length: n }, (_, i) => `binary_sensor.f${i}`) });
  pruefen(de._automatikZuviel(fenster(20)) === null, "Grenze: zwanzig Fensterkontakte gehen", null);
  const text21 = de._automatikZuviel(fenster(21));
  pruefen(text21 === "Fensterkontakte: höchstens 20 Einträge wählen.", "Grenze: der einundzwanzigste wird benannt", text21);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
