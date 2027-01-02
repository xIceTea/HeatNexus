/**
 * Meldungen in der Leiste von Home Assistant erscheinen in der eingestellten Sprache, auch bei Fehlern.
 *
 * Aufruf: `node panel-meldungen.mjs <panel.js>`. Geprüft wird der Text des Ereignisses `hass-notification`.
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

const element = new klasse();
element._texte = {
  "Die Anordnung konnte nicht gespeichert werden.": "The layout could not be saved.",
  "Die Automatik hat die Änderung nicht übernommen.": "The automation did not accept the change.",
};
const gemeldet = [];
element.addEventListener("hass-notification", (ereignis) => gemeldet.push(ereignis.detail.message));

element._melden("Die Anordnung konnte nicht gespeichert werden.");
pruefen(gemeldet.at(-1) === "The layout could not be saved.", "Meldung: deutscher Text wird übersetzt", gemeldet);

element._melden("The layout could not be saved.");
pruefen(gemeldet.at(-1) === "The layout could not be saved.", "Meldung: schon übersetzter Text bleibt", gemeldet);

element._hass = { callService: () => Promise.reject(new Error("nicht erreichbar")) };
const taste = element._empfehlungsTaste("button.hk_vorschlag_uebernehmen", "uebernehmen");
taste.ausloesen("click");
// Die Ablehnung kommt über zwei Mikroaufgaben an: abgelehntes Versprechen, dann `catch`.
await Promise.resolve();
await Promise.resolve();
pruefen(
  gemeldet.at(-1) === "The automation did not accept the change.",
  "Schaubild: abgelehnte Taste meldet den Fehler",
  gemeldet
);

const mitMelder = (state, zustand) => {
  element._hass = { states: { "sensor.melder": { state, attributes: {} }, "sensor.zustand": { state: zustand, attributes: {} } } };
  element._reiter = "zeitprogramme";
  element._zeitprogrammeReiter = () => [];
  const anlage = { anlagenzustand: "sensor.zustand", stoerungen: [{ entity: "sensor.melder" }] };
  element._bindungen = [];
  const plakette = element._plaketten(anlage).children[0];
  element._bindungen.forEach((binden) => binden());
  return { leer: element._reiterKarten(anlage).leer, warnt: plakette.classList.contains("fehler") };
};
const still = mitMelder("unavailable", "nicht_erreichbar");
pruefen(still.leer === "Die Steuerung antwortet nicht.", "Leerer Reiter: nennt die stille Steuerung", still);
pruefen(still.warnt, "Plakette: ohne Meldungsstand in Warnfarbe", still);
const stumm = mitMelder("unavailable", "in_ordnung");
pruefen(stumm.leer === "Diese Anlage meldet keine Zeitprogramme.", "Leerer Reiter: ohne Meldungen, aber mit Antwort", stumm);
const da = mitMelder("0", "in_ordnung");
pruefen(da.leer === "Diese Anlage meldet keine Zeitprogramme." && !da.warnt, "Leerer Reiter: eigener Text bei Antwort", da);

const kreise = [{ titel: "EG", automatik: "sensor.eg" }, { titel: "OG", automatik: "sensor.og" }];
const kreiseText = (eg, og) => {
  element._hass = { states: { "sensor.eg": { state: eg, attributes: {} }, "sensor.og": { state: og, attributes: {} } } };
  return element._kreiseText(kreise);
};
const texte = [kreiseText("unavailable", "unavailable"), kreiseText("programm", "unavailable")];
pruefen(texte[0] === "–" && texte[1] === "Heizen nach Programm", "Heizkreise: ohne Stand ein Strich", texte);

const tasten = (gesperrt) => {
  element._daten = { anlagen: [{ stoerspeicher: "sensor.speicher", loeschen_gesperrt: gesperrt }] };
  element._hass = { states: { "sensor.speicher": { state: "1", attributes: {} } } };
  const eintrag = { id: 1, text: "Alt", loeschbar: true, aktiv: false };
  const liste = element._stoerspeicherListe([eintrag], "sensor.speicher");
  const zaehlen = (k) => (k.tagName === "BUTTON" ? 1 : 0) + [...(k.children || [])].reduce((n, kind) => n + zaehlen(kind), 0);
  return liste.reduce((n, k) => n + zaehlen(k), 0);
};
const loeschtasten = [tasten(false), tasten(true)];
pruefen(loeschtasten[0] === 2 && loeschtasten[1] === 0, "Meldungsliste: ohne Löschrecht keine Taste", loeschtasten);

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
