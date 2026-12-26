/**
 * Klappkarten im Reiter „Wartung“ und die Verdampferreinigung der AeroWIN in der Karte „Pflege“.
 *
 * Aufruf: `node wartung-klappkarten.mjs <panel.js>`; ausgegeben werden die bestandenen Fälle, ein Fehlschlag bricht ab.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

browserAttrappe();
await import(pathToFileURL(process.argv[2]).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const zahl = (state) => ({ state, attributes: { unit_of_measurement: "h" } });
const STATES = {
  "sensor.stunden": zahl("7787"),
  "sensor.starts": { state: "3698", attributes: {} },
  "sensor.wp_stunden": zahl("1204"),
  "sensor.pumpe": zahl("88"),
};
const STUNDEN = { entity: "sensor.stunden", titel: "Betriebsstunden", teil: "BioWIN", geraet: "K1", adresse: "2/81" };
const BRENNER = { entity: "sensor.starts", titel: "Anzahl der Brennerstarts", teil: "BioWIN", geraet: "K1", adresse: "2/80" };
const HEIZEN = { entity: "sensor.wp_stunden", titel: "Betriebsstunden Heizen", teil: "AeroWIN", geraet: "W1", adresse: "52/50" };
const PUMPE = { entity: "sensor.pumpe", titel: "Pumpe", teil: "BioWIN", geraet: "K1", adresse: "2/86" };

function abruf({ modbus = null, erreicht = false, dringend = false, profil = "standard" } = {}) {
  return {
    profil,
    touch: true,
    laufzeit_tage: null,
    alter_s: { messwerte: 60, betriebswerte: 120, einstellwerte: 120 },
    anfragen_je_durchlauf: 40,
    nebenher_je_durchlauf: 2,
    je_geraet: [],
    protokoll: { anfragen: 10, seit: null, hinweis_am: null, hinweis_erreicht: erreicht, dringend, hinweis_ab: 100, dringend_ab: 200 },
    modbus,
  };
}

const reinigung = (tag, erledigt = "button.verdampfer") => ({
  art: "pflege",
  kennung: "W1",
  titel: "AeroWIN",
  befunde: [
    {
      art: "pflege_verdampfer",
      status: tag ? "unauffaellig" : "braucht_daten",
      wert: null,
      einheit: "",
      stufe: "",
      angaben: { gereinigt_am: tag },
      grund: tag ? null : "zuletzt",
      eingabe: { art: "datum", entity: "date.verdampfer", pflege: "verdampfer", erledigt },
    },
  ],
});

/** Ein Panel mit einer Anlage im Reiter „Wartung“; jede Anlage hat eine eigene Kennung und damit eigene Klappzustände. */
function panel(id, { wartung = {}, abschnitte = [], geladen = true, anlagen = null } = {}) {
  const element = new klasse();
  element.gerufen = [];
  const callService = async (...werte) => element.gerufen.push(werte);
  element.hass = { states: STATES, user: { is_admin: true }, callService, callWS: async () => ({}) };
  element._reiter = "wartung";
  element.stellen = (neu, stand = abschnitte) => {
    const eine = { id, name: id, teile: [], geraete: [{ kennung: "K1", name: "BioWIN" }], wartung: neu };
    element._daten = { anlagen: anlagen || [eine] };
    element._befund = geladen ? { [id]: { lage: {}, abschnitte: stand } } : undefined;
    element._befundZeit = Date.now();
    element._befundLaeuft = Promise.resolve();
    element._gebaut = false;
    element._zeichnen();
  };
  element.stellen({ abruf: abruf(), ...wartung });
  return element;
}

const karte = (element, titel) => element.shadowRoot.querySelectorAll(".karte").find((k) => ((k.querySelector("h2") || {}).textContent || "") === titel);
const taste = (k) => k.querySelector(".falt-taste");
const offen = (k) => taste(k).getAttribute("aria-expanded") === "true" && !k.querySelector(".falt-inhalt").hidden;
const stand = (k) => k.querySelector(".falt-stand").children.map((teil) => teil.textContent).join(" | ");
const klick = (k) => taste(k).ausloesen("click");
const faelle = [];
function erwarten(bedingung, text) {
  if (!bedingung) throw new Error(text);
}

{
  const element = panel("ruhe", { wartung: { zaehler: [PUMPE, STUNDEN, BRENNER], restlaufzeiten: [PUMPE] } });
  const titel = ["Zählerstände", "Abruf", "Menüansicht"];
  titel.forEach((name) => {
    const k = karte(element, name);
    erwarten(k && !offen(k), `„${name}“ ist nicht zugeklappt`);
    erwarten(taste(k).type === "button" && taste(k).getAttribute("aria-label") === name, `Taste von „${name}“ ohne Namen`);
    erwarten(taste(k).getAttribute("aria-controls") === k.querySelector(".falt-inhalt").id, `„${name}“ nennt ihren Inhalt nicht`);
  });
  const staende = titel.map((name) => stand(karte(element, name)));
  erwarten(JSON.stringify(staende) === JSON.stringify(["7.787\u202fh · 3.698 Starts", "Standard", "Info- und Betreiberebene"]), `Stände: ${JSON.stringify(staende)}`);
  faelle.push("Klappkarten: zugeklappt mit Stand im Kopf und Taste");

  klick(karte(element, "Abruf"));
  erwarten(offen(karte(element, "Abruf")) && !offen(karte(element, "Zählerstände")), "ein Klick klappt nicht genau eine Karte auf");
  element.stellen({ abruf: abruf({ profil: "schongang" }), zaehler: [STUNDEN], restlaufzeiten: [PUMPE] });
  erwarten(offen(karte(element, "Abruf")), "ein neuer Stand klappt die Karte zu");
  erwarten(offen(karte(panel("ruhe"), "Abruf")), "nach einem Seitenwechsel ist die Karte wieder zu");
  klick(karte(element, "Abruf"));
  erwarten(!offen(karte(element, "Abruf")), "der zweite Klick klappt nicht zu");
  faelle.push("Klappkarten: der Zustand bleibt über neue Daten und Seitenwechsel");
}

{
  const gemischt = panel("gemischt", { wartung: { zaehler: [STUNDEN, BRENNER, HEIZEN], restlaufzeiten: [PUMPE] } });
  erwarten(stand(karte(gemischt, "Zählerstände")) === "3 Zähler", `Kessel und Wärmepumpe: ${stand(karte(gemischt, "Zählerstände"))}`);
  const wp = panel("wp", { wartung: { zaehler: [HEIZEN], restlaufzeiten: [PUMPE] } });
  erwarten(stand(karte(wp, "Zählerstände")) === "1.204\u202fh Heizen", `Wärmepumpe: ${stand(karte(wp, "Zählerstände"))}`);
  faelle.push("Zählerstände: mehrere Wärmeerzeuger nennen die Zahl der Zähler");
}

{
  const mit = (modbus, mehr = {}) => karte(panel(`modbus-${JSON.stringify(modbus)}`, { wartung: { abruf: abruf({ modbus, ...mehr }) } }), "Abruf");
  const ausfall = mit({ werte: 0, ausfall: true });
  erwarten(stand(ausfall) === "Ausfall, Abruf über HTTP | Standard" && !offen(ausfall), `Ausfall: ${stand(ausfall)}`);
  erwarten(stand(mit({ werte: 25, ausfall: false })) === "Standard · Modbus aktiv", "Modbus aktiv fehlt");
  const gruende = { server_aus: "Modbus aus", server_aus_ohne_register: "Modbus aus", ohne_register: "Modbus ohne Register", port_zu: "Modbus ohne Verbindung", weiterleitung: "Modbus-Port fehlt" };
  Object.entries(gruende).forEach(([hinweis, text]) => {
    const k = mit({ werte: 0, ausfall: false, hinweis, port: 502 });
    erwarten(stand(k) === `1 Hinweis | Standard · ${text}`, `${hinweis}: ${stand(k)}`);
  });
  erwarten(stand(mit({ werte: 0, ausfall: false, hinweis: null })) === "Standard", "Modbus im Kopf, obwohl er nichts brächte");
  faelle.push("Abruf: der Kopf nennt Ausfall und Grund beim Namen");
}

{
  const element = panel("neustart", { wartung: { abruf: abruf() } });
  const setzen = (lage) => element.stellen({ abruf: abruf(lage) });
  setzen({ erreicht: true });
  erwarten(offen(karte(element, "Abruf")) && stand(karte(element, "Abruf")).startsWith("Neustart fällig"), "„Neustart fällig“ öffnet die Karte nicht");
  setzen({});
  erwarten(offen(karte(element, "Abruf")), "die Karte schließt beim Lesen, sobald der Hinweis endet");
  setzen({ erreicht: true });
  klick(karte(element, "Abruf"));
  setzen({ erreicht: true });
  erwarten(!offen(karte(element, "Abruf")), "eine zugeklappte Karte geht beim nächsten Stand wieder auf");
  setzen({ erreicht: true, dringend: true });
  erwarten(offen(karte(element, "Abruf")) && stand(karte(element, "Abruf")).startsWith("Neustart dringend"), "„Neustart dringend“ öffnet die Karte nicht");
  faelle.push("Abruf: ein fälliger Neustart öffnet die Karte einmal je Stufe");
}

{
  const allein = { wartung: { zaehler: [HEIZEN] } };
  erwarten(!offen(karte(panel("laedt", { ...allein, geladen: false }), "Zählerstände")), "die Zählerstände öffnen sich, bevor die Auswertung geladen ist");
  const element = panel("allein", allein);
  erwarten(offen(karte(element, "Zählerstände")), "der Reiter besteht nur aus zugeklappten Karten");
  klick(karte(element, "Zählerstände"));
  element.stellen({ zaehler: [HEIZEN] });
  erwarten(!offen(karte(element, "Zählerstände")), "die zugeklappten Zählerstände gehen wieder auf");
  faelle.push("Zählerstände: offen, wenn sonst nichts im Reiter steht");
}

{
  const rest = { entity: "sensor.pumpe", titel: "Restlaufzeit", teil: "AeroWIN", geraet: "W1", adresse: "60/29" };
  const element = panel("aerowin", { wartung: { zaehler: [HEIZEN], restlaufzeiten: [rest] }, abschnitte: [reinigung("2026-04-18")] });
  const pflege = karte(element, "Pflege");
  erwarten(pflege && !pflege.querySelector(".falt-taste"), "die Karte „Pflege“ fehlt oder ist zugeklappt");
  erwarten(pflege.querySelector(".befund-kachelname").textContent === "Verdampfer zuletzt gereinigt", "Name der Kachel");
  erwarten(pflege.querySelector(".befund-kachelzahl").textContent === "18.04.2026", "Datum der Kachel");
  erwarten(karte(element, "Restlaufzeiten"), "die Restlaufzeiten der Wärmepumpe fehlen");
  erwarten(!offen(karte(element, "Zählerstände")), "neben der Pflege sind die Zählerstände offen");
  const knopf = pflege.querySelector(".kachel-fuss");
  erwarten(knopf && knopf.textContent === "Erledigt", "die Taste „Erledigt“ fehlt");
  knopf.ausloesen("click");
  erwarten(element.shadowRoot.querySelector(".dialog-titel").textContent === "Reinigung des Verdampfers eintragen", "das Fenster nennt den Verdampfer nicht");
  erwarten(!element.gerufen.length, "geschrieben ohne Bestätigung");
  element.shadowRoot.querySelectorAll(".dialog-taste").find((k) => k.textContent === "Eintragen").ausloesen("click");
  for (let i = 0; i < 5; i += 1) await Promise.resolve();
  const [ruf] = element.gerufen;
  erwarten(ruf && ruf[0] === "button" && ruf[1] === "press" && ruf[2].entity_id === "button.verdampfer", `Dienst: ${JSON.stringify(element.gerufen)}`);

  const leer = karte(panel("aerowin-leer", { abschnitte: [reinigung(null)] }), "Pflege");
  erwarten(leer.querySelector(".befund-kachelgrund").textContent === "Datum fehlt", "ohne Datum nennt die Kachel es nicht");
  erwarten(leer.querySelector(".befund-kopfzahl").textContent.includes("Datum fehlt") || leer.querySelector(".befund-kopfzahl").children.at(-1).textContent === "Datum fehlt", "ohne Datum steht im Kopf „unauffällig“");
  faelle.push("AeroWIN: Pflege zeigt die letzte Verdampferreinigung mit Taste");

  const ohneDatum = ["pflege_asche", "pflege_jahresreinigung"].map((art) => ({ art, status: "braucht_daten", wert: null, einheit: "d", grund: "zuletzt", angaben: {}, vergleich: {} }));
  const logwin = karte(panel("logwin", { abschnitte: [{ art: "pflege", kennung: "L1", titel: "LogWIN", befunde: ohneDatum }] }), "Pflege");
  erwarten(logwin.querySelector(".befund-kopfzahl").children.at(-1).textContent === "Datum fehlt", "LogWIN: ohne Datum steht im Kopf „unauffällig“");
  const mitTermin = { ...ohneDatum[1], status: "unauffaellig", wert: 90, grund: null, angaben: { datum: "2027-01-01" } };
  const gemischt = karte(panel("logwin-gemischt", { abschnitte: [{ art: "pflege", kennung: "L1", titel: "LogWIN", befunde: [ohneDatum[0], mitTermin] }] }), "Pflege");
  erwarten(gemischt.querySelector(".befund-kopfzahl").children.at(-1).textContent === "Datum fehlt", "LogWIN: neben einem Termin steht im Kopf „unauffällig“");
  faelle.push("LogWIN: ohne Datum meldet der Kopf der Pflege es");
}

{
  const eine = (id) => ({ id, name: id, teile: [], geraete: [], wartung: { abruf: abruf(), zaehler: [STUNDEN], restlaufzeiten: [PUMPE] } });
  const element = panel("a", { anlagen: [eine("Nord"), eine("Süd")] });
  element._anordnung = { einstellungen: { alle: "zusammen" } };
  element._alleStil = () => "zusammen";
  element._gebaut = false;
  element._zeichnen();
  const verschmolzen = karte(element, "Abruf");
  const teile = verschmolzen.querySelectorAll(".faltkarte");
  erwarten(teile.length === 2, `Abschnitte: ${teile.length}`);
  erwarten(teile.map((k) => taste(k).getAttribute("aria-label")).join() === "Abruf · Nord,Abruf · Süd", "die Tasten nennen ihre Anlage nicht");
  klick(teile[1]);
  erwarten(!offen(teile[0]) && offen(teile[1]), "die Anlagen klappen zusammen");
  faelle.push("Alle zusammen: jede Anlage klappt für sich");
  const gezaehlt = { abschnitte: [], meldungen: { seit: null, zeilen: [] } };
  element._befund = { Nord: gezaehlt, Süd: gezaehlt };
  element._gebaut = false;
  element._zeichnen();
  let erklaert = "";
  element._erklaeren = (_titel, text) => (erklaert = text);
  karte(element, "Meldungen").querySelector(".fragezeichen").ausloesen("click", { stopPropagation: () => {} });
  erwarten(erklaert.startsWith("Wie oft jede Störung"), `Erklärung: ${erklaert}`);
  faelle.push("Alle zusammen: „Meldungen“ erklärt die Zählung");
}

console.log(JSON.stringify({ faelle }));
