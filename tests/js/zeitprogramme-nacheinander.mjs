/**
 * Zwei Zeilen eines Zeitprogramms kurz nacheinander speichern: Die zweite schreibt nicht über die erste hinweg.
 *
 * Aufruf: `node zeitprogramme-nacheinander.mjs <frontend-ordner>`
 * Ausgabe: ein JSON-Objekt; geprüft wird in `test_oberflaeche_zeitprogramme_nacheinander.py`.
 */

import { join } from "node:path";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [ordner] = process.argv.slice(2);
const zeit = browserAttrappe();
console.warn = () => {};

await import(pathToFileURL(join(ordner, "heatnexus-panel.js")).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const abwarten = async () => {
  for (let runde = 0; runde < 8; runde++) await Promise.resolve();
};
const punkte = (...paare) => paare.map(([time, value]) => ({ time, value }));
const PROGRAMM = "sensor.heizprogramm";
const BLOECKE = [
  { weekdays: ["Mo", "Tu", "We", "Th", "Fr"], switchPoints: punkte(["00:00", 16], ["06:00", 21]) },
  { weekdays: ["Sa", "Su"], switchPoints: punkte(["00:00", 16], ["08:00", 21]) },
];

const flaeche = new klasse();
const aufrufe = [];
let antworten = null;
let abweisen = null;
flaeche._reiter = "zeitprogramme";
flaeche._jetzt = () => new Date("2026-11-18T10:00:00Z");
flaeche.hass = {
  states: { [PROGRAMM]: { entity_id: PROGRAMM, state: "", attributes: { blocks: BLOECKE } } },
  user: { is_admin: true },
  language: "de",
  locale: { language: "de" },
  config: { time_zone: "UTC" },
  callWS: async () => ({}),
  // Die Anlage braucht für das Schreiben einige Sekunden; so lange bleibt der Aufruf offen.
  callService: (bereich, dienst, angaben) => {
    if (dienst !== "set_time_program") return Promise.resolve(true);
    aufrufe.push(angaben.blocks);
    return new Promise((fertig, ablehnen) => ([antworten, abweisen] = [fertig, ablehnen]));
  },
};
const programm = { entity: PROGRAMM, titel: "Heizprogramm", anlagenteil: "Heizkreis", teil: "heizkreis", gruppe: "heizen", art: "raum" };
flaeche.panel = { config: { daten: { anlagen: [{ id: "a", name: "Anlage A", zeitprogramme: [programm] }] } } };
flaeche._gebaut = false;
flaeche._zeichnen();
flaeche._aktualisieren();

const wurzel = flaeche.shadowRoot;
/** Die Zeile öffnen, die letzte Temperatur ihres Editors ändern und speichern. */
const zeileSpeichern = (stelle, wert) => {
  // Ein offener Editor bleibt; ein Klick auf seine Zeile schlösse ihn.
  if (!wurzel.querySelector(".zp-zeileneditor")) {
    const zeile = () => wurzel.querySelectorAll(".zp-zeile")[stelle];
    if (zeile().getAttribute("aria-expanded") !== "true") zeile().ausloesen("click");
    const schluessel = zeile().dataset.zeile;
    const kinder = [...zeile().parentElement.children];
    const nach = kinder.slice(kinder.findIndex((kind) => kind.dataset.zeile === schluessel) + 1);
    nach.find((kind) => kind.classList.contains("zp-detail")).querySelector(".zp-bearbeiten").ausloesen("click");
  }
  const editor = wurzel.querySelector(".zp-zeileneditor");
  const felder = editor.querySelectorAll(".zp-wert");
  const feld = felder[felder.length - 1];
  feld.value = String(wert);
  feld.ausloesen("change");
  editor.querySelector(".zp-speichern").ausloesen("click");
};
const tagwert = (bloecke, tag) => {
  const block = (bloecke || []).find((eintrag) => eintrag.weekdays.includes(tag));
  return block ? block.switch_points[block.switch_points.length - 1].value : null;
};

zeileSpeichern(0, 22);
await abwarten();
// Die Antwort der Anlage steht noch aus, da speichert der Nutzer schon das Wochenende.
zeileSpeichern(1, 23);
await abwarten();
const offen = wurzel.querySelector(".zp-zeileneditor");
const befund = {
  aufrufeWaehrendDesSchreibens: aufrufe.length,
  // Was zuletzt an die Anlage ging, trägt die erste Änderung noch.
  werktagZuletzt: tagwert(aufrufe[aufrufe.length - 1], "Mo"),
  editorBleibtOffen: Boolean(offen),
  meldung: offen ? String(offen.querySelector(".zp-meldung").textContent || "") : "",
  entwurfBleibt: offen ? [...offen.querySelectorAll(".zp-wert")].pop().value : "",
};
// Die Anlage meldet den geschriebenen Stand, dann antwortet der Dienst.
const gemeldet = aufrufe[0].map((block) => ({ weekdays: block.weekdays, switchPoints: block.switch_points }));
flaeche.hass = { ...flaeche._hass, states: { [PROGRAMM]: { entity_id: PROGRAMM, state: "", attributes: { blocks: gemeldet } } } };
antworten(true);
await abwarten();
zeit.zeitLaufenLassen();
const danach = wurzel.querySelector(".zp-zeileneditor");
befund.entwurfNachEigenem = danach ? [...danach.querySelectorAll(".zp-wert")].pop().value : "";
zeileSpeichern(1, 23);
await abwarten();
befund.aufrufeDanach = aufrufe.length;
befund.danach = [tagwert(aufrufe[aufrufe.length - 1], "Mo"), tagwert(aufrufe[aufrufe.length - 1], "Sa")];

// Angenommen, aber noch nicht zurückgelesen: Auch dann schreibt nichts über die erste Änderung hinweg.
const vorgang = { kennung: PROGRAMM };
const vorherWartend = flaeche._wartend;
flaeche._wartend = [vorgang];
befund.unbestaetigt = flaeche._zpUnterwegs(PROGRAMM);
// Ein Neuaufbau, etwa beim Wechsel des Reiters, hebt den Schutz nicht auf.
flaeche._wartend = [vorgang, { anzeige: null }];
flaeche._aufbauen();
befund.nachNeuaufbau = flaeche._wartend.length === 1 && flaeche._zpUnterwegs(PROGRAMM);
flaeche._wartend = vorherWartend;

// Lehnt die Steuerung ab, steht der Editor mit den Eingaben wieder da.
befund.geschlossenBisZurAntwort = !wurzel.querySelector(".zp-zeileneditor");
abweisen(new Error("abgelehnt"));
await abwarten();
const wieder = wurzel.querySelector(".zp-zeileneditor");
befund.nachAblehnung = wieder ? [...wieder.querySelectorAll(".zp-wert")].pop().value : null;
befund.ablehnung = wieder ? String(wieder.querySelector(".zp-meldung").textContent || "") : "";

// Ohne Antwort steht dort, dass der Stand offen ist; dasselbe gilt für das ganze Programm.
flaeche._zpOffen = null;
const ganz = () => wurzel.querySelectorAll(".zp-dialog").at(-1);
const haupttaste = () => ganz().querySelectorAll(".dialog-taste").find((taste) => taste.classList.contains("akzent"));
flaeche._zeitprogrammBearbeiten(programm, document.createElement("div"));
haupttaste().ausloesen("click");
const letzterWert = [...ganz().querySelectorAll(".zp-wert")].at(-1);
letzterWert.value = "24";
letzterWert.ausloesen("change");
haupttaste().ausloesen("click");
await abwarten();
befund.dialogZuBisZurAntwort = !ganz();
abweisen(Object.assign(new Error("Zeit abgelaufen"), { translation_key: "schreiben_nicht_erreichbar" }));
await abwarten();
befund.dialogWieder = ganz() ? [...ganz().querySelectorAll(".zp-wert")].at(-1).value : null;
befund.dialogHinweis = ganz() ? String(ganz().querySelector(".zp-meldung").textContent || "") : "";

// Wer das Panel inzwischen verlassen hat, bekommt kein Fenster hinter der neuen Seite.
haupttaste().ausloesen("click");
await abwarten();
flaeche.disconnectedCallback();
abweisen(new Error("abgelehnt"));
await abwarten();
befund.dialogNachVerlassen = Boolean(ganz());

console.log(JSON.stringify(befund));
