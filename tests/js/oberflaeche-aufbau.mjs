/**
 * Jeden Reiter der Oberfläche mit echten Panel-Daten und Zuständen aufbauen.
 *
 * Aufruf: `node oberflaeche-aufbau.mjs <panel.js> <eingabe.json>`
 * Eingabe: `{ daten, states }` aus einer eingerichteten Anlage. Ausgabe: Karten
 * je Reiter. Jede Ausnahme und jede Meldung auf `console.error` bricht ab.
 */

import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, pfadEingabe] = process.argv.slice(2);
browserAttrappe();

const fehler = [];
const meldeFehler = console.error;
console.error = (...teile) => {
  fehler.push(teile.map(String).join(" "));
  meldeFehler(...teile);
};
// Ohne Server scheitern die Nachladeaufrufe; das ist hier gewollt und keine Störung.
console.warn = () => {};

const { daten, states } = JSON.parse(readFileSync(pfadEingabe, "utf-8"));

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
if (!klasse) throw new Error("Die Oberfläche hat kein Element angemeldet");

const dienste = [];
const hass = {
  states,
  language: "de",
  locale: { language: "de" },
  callWS: async () => {
    throw new Error("kein Server im Test");
  },
  callService: async (...ruf) => {
    dienste.push(ruf);
    return true;
  },
  formatEntityState: (zustand) => String(zustand.state),
};

const flaeche = new klasse();
flaeche.panel = { config: { daten } };
flaeche.hass = hass;

const bilanz = {};
for (const reiter of ["uebersicht", "steuerung", "wartung", "verlauf", "zeitprogramme"]) {
  flaeche._reiter = reiter;
  flaeche._gebaut = false;
  flaeche._zeichnen();
  flaeche._aktualisieren();
  bilanz[reiter] = { karten: flaeche.shadowRoot.querySelectorAll(".karte").length };
}

// Die ersten Abrufe enden lassen; solange einer läuft, wartet ein Sprung.
for (let runde = 0; runde < 20; runde++) await Promise.resolve();
// Jeden Eintrag der Hilfe antippen: Er zeigt eine Karte oder eine Erklärung und bedient nichts.
flaeche._befund = Object.fromEntries(
  daten.anlagen.map(({ id }) => [
    id,
    {
      lage: {},
      abschnitte: ["K1", "K2"].flatMap((kennung) => [
        { art: "pflege", kennung, titel: kennung, befunde: ["asche", "hauptreinigung", "kaminkehrer"].map((art) => ({ art: `pflege_${art}`, status: "sammelt", wert: null, angaben: {} })) },
        { art: "brennstoff", kennung, titel: kennung, befunde: [{ art: "brennstoff", status: "sammelt", wert: null, angaben: {}, eingabe: { art: "vorrat", entity: "number.vorrat" } }] },
      ]),
    },
  ])
);
flaeche._befundZeit = Date.now();
const wurzel = flaeche.shadowRoot;
const zurHilfe = () => {
  flaeche._dialogeSchliessen();
  flaeche._reiter = "hilfe";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  return wurzel.querySelectorAll(".hilfe-kachel");
};
const zeilen = () => {
  const fenster = wurzel.querySelectorAll(".hilfe-fenster");
  return fenster.length ? fenster[fenster.length - 1].querySelectorAll(".hilfe-zeile") : [];
};
const text = (knoten) => String(knoten.textContent);
bilanz.hilfe = [];
for (let k = 0; k < zurHilfe().length; k++) {
  const oeffnen = () => {
    const kachel = zurHilfe()[k];
    kachel.ausloesen("click");
    return text(kachel);
  };
  oeffnen();
  const eintraege = zeilen().length;
  for (let e = 0; e < eintraege; e++) {
    const wahl = () => {
      const thema = oeffnen();
      const eintrag = text(zeilen()[e]);
      zeilen()[e].ausloesen("click");
      return { thema, eintrag };
    };
    wahl();
    const orte = zeilen().map(text);
    (orte.length ? orte : [null]).forEach((ort, o) => {
      const ziel = { ...wahl(), ort };
      if (ort !== null) zeilen()[o].ausloesen("click");
      const leuchtet = wurzel.querySelector(".angesprungen");
      const karte = leuchtet && (leuchtet.dataset.kartenkennung !== undefined ? leuchtet : leuchtet.closest("[data-kartenkennung]"));
      bilanz.hilfe.push({
        ...ziel,
        reiter: flaeche._reiter,
        karte: karte ? karte.dataset.kartenkennung.split("|").slice(1).join("|") : null,
        genau: Boolean(leuchtet && leuchtet !== karte),
        erklaert: Boolean(wurzel.querySelector(".erklaerung")),
      });
    });
  }
}
bilanz.hilfeDienste = dienste.length;
for (let runde = 0; runde < 8; runde++) await Promise.resolve();

if (fehler.length) {
  meldeFehler(`Fehler beim Aufbau:\n${fehler.join("\n")}`);
  process.exit(1);
}
console.log(JSON.stringify(bilanz));
process.exit(0);
