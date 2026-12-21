/**
 * Auswertung: Das Fenster „Laufzeit je Start“ zeigt die letzten Brennerläufe.
 *
 * Aufruf: `node befund-laufliste.mjs <panel.js>`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const element = new klasse();
element._hass = { states: {}, language: "de", locale: { language: "de" } };
const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const befund = (angaben, vergleich = {}) => ({ art: "laufzeit", status: "unauffaellig", wert: 2, einheit: "h", stufe: "belastbar", angaben, vergleich });
const zeilen = (b) => element._befundLaeufe(b).querySelectorAll(".befund-erledigt-zeile").map((zeile) => zeile.children.map((feld) => feld.textContent.replaceAll("\u202f", " ")));

const LISTE = [
  ["2026-10-02", "05:00", 154, { ursache: "hoechstlaufzeit" }],
  ["2026-10-01", "17:30", 40, { ursache: "stoerung" }],
  ["2026-10-01", "06:06", 60, {}],
];

const drei = zeilen(befund({ laufliste: LISTE }));
pruefen(drei.length === 3 && drei[0][0].includes("05:00"), "Je Lauf eine Zeile mit Tag und Beginn", drei);
pruefen(drei.map((z) => z[2]).join() === "2 h 34 min,40 min,1 h 0 min", "Dauer in Stunden und Minuten", drei);
pruefen(drei.map((z) => z[1]).join() === "Höchstlaufzeit erreicht,Störung,", "Die Ursache steht neben dem Lauf", drei);

const mitDauer = zeilen(befund({ laufliste: [["2026-10-01", "06:06", 60, { zuendung: 6.5, ausbrand: 11.8, ursache: "umstellung" }]] }));
pruefen(mitDauer[0][1] === "Zündphase 7 min · Ausbrand 12 min · von Hand umgestellt", "Zündphase und Ausbrand mit Dauer", mitDauer);
const tabelle = element._befundVergleichszeilen(befund({ zuendung_min: 6.4, ausbrand_min: null })).map(([text, wert]) => `${text} ${wert.replaceAll("\u202f", " ")}`);
pruefen(tabelle.includes("Zündphase, Median 6,4 min") && !tabelle.some((z) => z.startsWith("Ausbrand")), "Median nur mit Wert", tabelle);

const frost = zeilen(befund({ laufliste: [["2026-10-01", "06:06", 60, { zuendung: 6, frost: true }]] }));
pruefen(frost[0][1] === "Frostschutzstart · Zündphase 6 min", "Ein Frostschutzstart steht vorn", frost);

const wochen = element._befundVergleichszeilen(befund({}, { zaehlerwochen: [["Blockade Entaschung", 0, 2], ["Blockade Stokerschnecke", 3, null]] })).map(([text, wert]) => `${text}: ${wert}`);
pruefen(wochen.join("|") === "Blockade Entaschung: 0 in 7 Tagen, davor 2|Blockade Stokerschnecke: 3 in 7 Tagen", "Zähler mit Zuwachs je Woche", wochen);

const kessel = { art: "kesseltemperatur", status: "hinweis", wert: 57, einheit: "°C", stufe: "vorlaeufig", angaben: { je_tag: [["2026-10-01", 55], ["2026-10-02", 57]] } };
const spur = element._spurFolge(kessel);
pruefen(spur.stuecke.length === 2 && spur.stuecke[1].tipp.includes("57") && element._befundBeisatz(kessel).includes("Modulation") && element._befundHilfe(kessel).includes("60\u202f°C"), "Kesseltemperatur mit Spur, Beisatz und Erklärung", spur);

const viele = element._befundLaeufe(befund({ laufliste: Array.from({ length: 12 }, () => LISTE[2]) }));
pruefen(viele.querySelector(".befund-aeltere") !== null, "Ältere Läufe stehen eingeklappt", null);

pruefen(element._befundLaeufe(befund({ laufliste: [] })) === null && element._befundLaeufe(befund({})) === null, "Ohne Läufe keine Liste", null);
pruefen(element._befundHilfe(befund({ laufliste: LISTE })).includes("Brennerlauf") && !element._befundHilfe(befund({})).includes("Brennerlauf"), "Die Erklärung nennt die Liste nur mit Läufen", null);

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
