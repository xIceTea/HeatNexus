/**
 * Farben der Spuren und Bilder in der Auswertung: eine Menge in der Mengenfarbe, eine Bewertung in
 * Grün, Gelb, Blau (zu kalt) und Orange (zu warm), nirgends Rot.
 *
 * Aufruf: `node befund-spurfarben.mjs <panel.js>`. Ausgabe: je Kennwert die Töne seiner Spur und
 * die Klassen der Balken und Punkte im Fenster.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const element = new klasse();
element._hass = { states: {}, config: { time_zone: "Europe/Berlin" }, callWS: async () => ({ anlagen: {} }) };

const tage = (anzahl, wert) => Array.from({ length: anzahl }, (_, i) => [`2026-10-${String(i + 1).padStart(2, "0")}`, wert(i)]);
const befund = (art, angaben, extra = {}) => ({ art, status: "unauffaellig", wert: 1, einheit: "", angaben, vergleich: {}, ...extra });

const kennwerte = {
  raeume: befund("raeume", { je_raum: { "sensor.raum": { stunden: 10, unter: 10, am: 60, leicht: 20, ueber: 10 } } }),
  naechte: befund("naechte", { naechte: [["2026-10-01", 0.2], ["2026-10-02", 1.4], ["2026-10-03", -1.1]] }),
  heizgrenze: befund("heizgrenze", {}, { wert: 16.9, vergleich: { eingestellt: 15 } }),
  energie: befund("energie", { punkte: [[0.5, 40], [2.5, 30], [5, 20]] }),
  starts: befund("starts", { starts: { schreibt: 0.1, haette: 0.25, prozent: -60, spanne: [-70, -50] } }),
  vorlauf: befund("vorlauf", { je_tag: tage(5, (i) => i) }),
  laufzeit: befund("laufzeit", { je_tag: tage(5, (i) => i + 2) }),
  abgas: befund("abgas", { je_tag: tage(5, (i) => 50 + i) }),
  arbeitszahl: befund("arbeitszahl", { je_tag: tage(5, (i) => 0.3 + i / 20) }),
  pflege_offen: befund("pflege_reinigung", { zuletzt: "2026-01-01", datum: "2027-06-01" }),
  pflege_knapp: befund("pflege_reinigung", { zuletzt: "2026-01-01", datum: "2027-01-10" }, { status: "hinweis" }),
  vorrat: befund("brennstoff", { bestand: 3, voll: 4, voll_seit: "2026-09-01", einheit: "t" }),
};

const spuren = Object.fromEntries(
  Object.entries(kennwerte).map(([name, b]) => [name, element._befundSpur(b).stuecke.map((stueck) => stueck.ton)])
);

// SVG-Teile tragen ihre Klasse als Attribut; die Trefferflächen sind unsichtbar und zählen nicht.
const klassen = (bild, tag) =>
  bild.querySelectorAll(tag).map((teil) => teil.getAttribute("class")).filter((klasse) => klasse !== "treffer");
const lang = (art, wert) => element._befundBild(befund(art, { je_tag: tage(20, wert) }));
const fenster = {
  vorlauf: klassen(lang("vorlauf", (i) => i % 4), "rect"),
  laufzeit: klassen(lang("laufzeit", (i) => i + 1), "rect"),
  abgas: klassen(lang("abgas", (i) => 50 + i), "rect"),
  arbeitszahl: klassen(lang("arbeitszahl", (i) => 0.3 + i / 100), "rect"),
  energie: klassen(element._befundBild(kennwerte.energie), "circle"),
  naechte: klassen(element._befundBild(befund("naechte", { naechte: tage(20, (i) => [0.2, 1.4, -1.1][i % 3]) })), "circle"),
};

// Nur mit gemessenem Strom ist das Verhältnis eine Arbeitszahl.
const leistungszahl = [true, false].map(
  (inkl_warmwasser) => element._befundVergleichszeilen(befund("arbeitszahl", { arbeitszahl_jetzt: 3.2, inkl_warmwasser }))[0][0]
);

process.stdout.write(JSON.stringify({ spuren, fenster, leistungszahl }, null, 2), () => process.exit(0));
