/**
 * Bedienen in der Übersicht: Rückfrage am Auswahlfeld, Grenzen im Zahlenfenster, laufende Einmalladung,
 * Sperre der Taste, Schreiben beim Verlassen der Seite und Vorlesenamen der Ordnungstasten.
 *
 * Aufruf: `node uebersicht-bedienung.mjs <panel.js>`; ausgegeben werden die Ergebnisse als JSON.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const BRENNSTOFF = "select.brennstoff";
const LADEN = "switch.ww_laden";
const LADETEMPERATUR = "number.ww_laden";
const KREIS = "climate.hk";

function bauen({ laedt = false } = {}) {
  const element = new klasse();
  const gerufen = [];
  const zustand = (entity_id, state, attributes = {}) => [entity_id, { entity_id, state, attributes }];
  element._hass = {
    states: Object.fromEntries([
      zustand(BRENNSTOFF, "Holz", { options: ["Holz", "Hackgut feucht"] }),
      zustand(LADEN, laedt ? "on" : "off"),
      zustand(LADETEMPERATUR, "70", { unit_of_measurement: "°C", min: 10, max: 75, step: 1 }),
      zustand("sensor.ww_ist", "62.7", { unit_of_measurement: "°C" }),
      zustand("sensor.art", "Absenkbetrieb"),
      zustand(KREIS, "heat", { temperature: 21, min_temp: 10, max_temp: 30, target_temp_step: 0.5 }),
    ]),
    callService: async (bereich, dienst, daten) => {
      gerufen.push([bereich, dienst, daten]);
    },
  };
  return { element, gerufen };
}

const abwarten = async () => {
  for (let runde = 0; runde < 12; runde++) await Promise.resolve();
};
const knopf = (element, text) => element.shadowRoot.querySelectorAll(".dialog-taste").find((taste) => taste.textContent === text);
const hinweise = (element) => element.shadowRoot.querySelectorAll(".dialog-hinweis").filter((zeile) => !zeile.hidden).map((zeile) => zeile.textContent);
const ergebnis = {};

// Auswahlfeld mit Frage: Abbrechen schreibt nichts und stellt den alten Wert wieder ein.
{
  const { element, gerufen } = bauen();
  const feld = element._auswahlFeld("Brennstoff wählen", BRENNSTOFF, "", undefined, "Brennstoff wählen", "Wirklich umstellen?");
  element._aktualisieren();
  const auswahl = feld.querySelector("select");
  const text = () => feld.querySelector(".auswahl-text").textContent;
  const waehlen = async (antwort) => {
    auswahl.value = "Hackgut feucht";
    auswahl.ausloesen("change");
    await abwarten();
    const vorher = gerufen.length;
    knopf(element, antwort).ausloesen("click");
    await abwarten();
    return { vorher, gerufen: gerufen.length, wert: auswahl.value, text: text() };
  };
  ergebnis.auswahl = { abgebrochen: await waehlen("Abbrechen"), bestaetigt: await waehlen("Umstellen"), dienst: gerufen[0] };
}

// Ladetemperatur: außerhalb der Grenzen oder unter dem Istwert bleibt das Fenster mit der Eingabe offen.
{
  const { element, gerufen } = bauen();
  const taste = element._bedientaste({
    kennung: "SN|warmwasser_laden", entity: LADEN, titel: "Laden", frage: "Jetzt laden?", ist: "sensor.ww_ist", soll: LADETEMPERATUR, abstand: 5,
    laden_temperatur: LADETEMPERATUR, titel_abbrechen: "Beenden", zustand_an: "sensor.art", zustand_wenn: ["Einmalladung"],
  }, false);
  taste.ausloesen("click");
  await abwarten();
  const feld = element.shadowRoot.querySelector(".dialog-zahl");
  const starten = element.shadowRoot.querySelectorAll(".dialog-taste")[1];
  const pausen = [];
  const zeitgeber = element._zeitgeber.bind(element);
  element._zeitgeber = (ruf, ms, nachholen) => {
    pausen.push(ms);
    return zeitgeber(ruf, ms, nachholen);
  };
  const mit = async (wert) => {
    feld.value = wert;
    feld.ausloesen("input");
    const nachEingabe = hinweise(element).length;
    starten.ausloesen("click");
    await abwarten();
    return { nachEingabe, hinweise: hinweise(element), wert: feld.value, gerufen: gerufen.length };
  };
  ergebnis.grenze = { zuHoch: await mit("999"), leer: await mit(""), zuKalt: await mit("40"), gut: await mit("72") };
  ergebnis.sperre = { wartet: element._ladungWartet(LADEN), neuGezeichnet: pausen.includes(5100) };
}

// Eine laufende Einmalladung hebt „Warmwasser gesperrt“ auf.
{
  const sperre = { ist: "sensor.ww_ist", art: "sensor.art", art_offen: [], art_gesperrt: ["Absenkbetrieb"], wahl_gesperrt: [] };
  const zeile = (laedt) => bauen({ laedt }).element._ladezeile({ sperre, taste: { entity: LADEN } });
  ergebnis.sperrzeile = { ruht: zeile(false), laedt: zeile(true) };
}

// Verdeckte Seite: Der wartende Sollwert geht sofort hinaus und überdauert das Schließen.
{
  const { element, gerufen } = bauen();
  const anfragen = [];
  element._hass.fetchWithAuth = async (pfad, daten) => {
    anfragen.push({ pfad, keepalive: daten.keepalive, body: JSON.parse(daten.body) });
    return { ok: true };
  };
  element._sollStellen({ entity: KREIS }, 1);
  const vorher = anfragen.length;
  globalThis.document.visibilityState = "hidden";
  element._nachholen();
  await abwarten();
  globalThis.document.visibilityState = "visible";
  ergebnis.verlassen = { vorher, anfragen, gerufen };
}

// Die Tasten im Rahmen nennen ihren Eintrag, „+ Wert“ seine Karte.
{
  const { element } = bauen();
  const rahmen = element._schieberahmen(globalThis.document.createElement("div"), { kennung: "a", name: "Vorlauf", sichtbar: ["a", "b"], schieben: () => {}, entfernen: () => {} });
  ergebnis.namen = [...rahmen.querySelectorAll(".reiter-griff"), element._plusTaste("+ Wert", "Wert hinzufügen", () => {}, "Im Blick")].map((taste) => taste.getAttribute("aria-label"));
}

// Ein Wahlfenster, das nur „Weitere Werte“ hat, zeigt sie gleich.
{
  const offen = (passt) => {
    const { element } = bauen();
    const zeile = () => [globalThis.document.createElement("button"), "k"];
    element._wahlfenster({ titel: "Im Blick", hinweis: "", gewaehlt: () => new Set(), gruppen: element._wahlgruppen(passt ? [zeile()] : [], [zeile()]) });
    return Boolean(element.shadowRoot.querySelector(".imblick-weitere").open);
  };
  ergebnis.weitere = { allein: offen(false), daneben: offen(true) };
}

// Das Eingabefenster nennt das fehlerhafte Feld; die nächste Eingabe räumt die Meldung.
{
  const { element, gerufen } = bauen();
  element._vorratAnpassen("number.vorrat", { art: "brennstoff", angaben: { einheit: "t", bestand: 3 }, eingabe: { entity: "number.vorrat" } });
  const dialog = element.shadowRoot.querySelector(".befund-form");
  const fehler = dialog.querySelector(".befund-fehler");
  dialog.querySelectorAll(".dialog-taste")[1].ausloesen("click");
  await abwarten();
  const gemeldet = fehler.hidden ? null : fehler.textContent;
  dialog.ausloesen("input");
  ergebnis.eingabe = { gemeldet, danach: fehler.hidden, gerufen: gerufen.length, menge: element._vorratText(1234567, "t"), klein: element._vorratText(3.5, "t") };
}

process.stdout.write(JSON.stringify(ergebnis));
process.exit(0);
