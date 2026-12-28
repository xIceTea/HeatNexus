/**
 * Auswertung: Ändert sich ein Sensor der Pflege, lädt das Panel den Stand kurz danach neu.
 *
 * Aufruf: `node befund-nachladen.mjs <panel.js>`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
const zeit = browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const STAND = {
  abschnitte: [
    { art: "pflege", kennung: "SN1-1-0", befunde: [{ art: "pflege_asche", entity: "sensor.asche", eingabe: { entity: "date.asche_zuletzt" } }] },
    { art: "brennstoff", kennung: "SN1-1-0", befunde: [{ art: "brennstoff", entity: "sensor.vorrat" }] },
    { art: "kessel", kennung: "/1/15/1", befunde: [{ art: "takt", entity: "sensor.takt" }] },
  ],
};
const zustaende = (werte) => Object.fromEntries(Object.entries(werte).map(([kennung, state]) => [kennung, { entity_id: kennung, state, attributes: {} }]));
const GRUND = { "sensor.asche": "2026-12-20", "date.asche_zuletzt": "2026-11-01", "sensor.vorrat": "40", "sensor.takt": "3" };

const element = new klasse();
const gefragt = [];
element._befund = { "anlage-1": STAND };
element._befundLaden = () => gefragt.push("befund");
const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const melden = (alt, neu) => element._befundBeobachten({ states: zustaende(alt) }, { states: zustaende(neu) });

melden(GRUND, { ...GRUND, "sensor.takt": "4" });
zeit.zeitLaufenLassen();
pruefen(gefragt.length === 0, "Andere Sensoren laden nichts nach", gefragt);

melden(GRUND, { ...GRUND, "date.asche_zuletzt": "2026-12-10" });
melden(GRUND, { ...GRUND, "sensor.asche": "2027-02-01" });
pruefen(gefragt.length === 0, "Erst nach der Pause", gefragt);
zeit.zeitLaufenLassen();
pruefen(gefragt.length === 1, "Quittierte Pflege lädt den Stand einmal nach", gefragt);

melden(GRUND, { ...GRUND, "sensor.vorrat": "95" });
zeit.zeitLaufenLassen();
pruefen(gefragt.length === 1, "Vorrat lädt nichts nach, das macht der Dialog der Lieferung", gefragt);

element._zeitgeberListe.forEach((auftrag) => auftrag.loesen());
melden(GRUND, { ...GRUND, "sensor.asche": "2027-03-01" });
element._zeitgeberListe.forEach((auftrag) => auftrag.loesen());
element._zeitgeberListe.clear();
melden(GRUND, { ...GRUND, "sensor.asche": "2027-04-01" });
zeit.zeitLaufenLassen();
pruefen(gefragt.length === 2, "Nach dem Abbau des Panels wartet nichts mehr", gefragt);

// Ein misslungenes Laden lässt den letzten Stand stehen und versucht es nach einer Pause erneut.
{
  const wieder = new klasse();
  let abrufe = 0;
  let geht = false;
  wieder._hass = {
    states: {},
    callWS: async () => {
      abrufe += 1;
      if (!geht) throw new Error("Verbindung getrennt");
      return { anlagen: { "anlage-1": STAND } };
    },
  };
  wieder._zeichnen = () => {};
  wieder._befund = { "anlage-1": STAND };
  const warnen = console.warn;
  console.warn = () => {};
  wieder._befundLaden();
  await wieder._befundLaeuft;
  console.warn = warnen;
  pruefen(wieder._befund["anlage-1"] === STAND, "Nach einem Fehler bleibt der letzte Stand", wieder._befund);
  geht = true;
  zeit.zeitLaufenLassen();
  await wieder._befundLaeuft;
  pruefen(abrufe === 2, "Nach einem Fehler folgt ein neuer Versuch", abrufe);
}

// Ohne Stand bleibt der Reiter beim Laden, sagt es und fragt bis zum nächsten Versuch nicht noch einmal.
{
  const leer = new klasse();
  let abrufe = 0;
  let geht = false;
  leer._hass = {
    states: {},
    callWS: async () => {
      abrufe += 1;
      if (!geht) throw new Error("Verbindung getrennt");
      return { anlagen: { "anlage-1": STAND } };
    },
  };
  leer._zeichnen = () => {};
  const warnen = console.warn;
  console.warn = () => {};
  leer._befundLaden();
  await leer._befundLaeuft;
  leer._befundBrauchen();
  pruefen(abrufe === 1 && leer._befund === undefined, "Ohne Stand wartet der Aufbau auf den angesetzten Versuch", abrufe);
  pruefen(leer._ladetext("befund", "lädt") !== "lädt", "Der Hinweis nennt den neuen Versuch", leer._ladetext("befund", "lädt"));
  zeit.zeitBis(3000);
  await leer._befundLaeuft;
  pruefen(abrufe === 2, "Der zweite Versuch folgt nach drei Sekunden", abrufe);
  zeit.zeitBis(3000);
  pruefen(abrufe === 2, "Der dritte Versuch wartet länger", abrufe);
  geht = true;
  leer._versucheVorziehen();
  await leer._befundLaeuft;
  console.warn = warnen;
  pruefen(abrufe === 3 && Boolean(leer._befund), "Steht die Verbindung wieder, lädt der Stand sofort", abrufe);
  pruefen(leer._ladetext("befund", "lädt") === "lädt", "Danach gilt wieder der gewöhnliche Hinweis", leer._versuche.size);
}

// Eine Anfrage ohne jede Antwort hält den Reiter nicht fest.
{
  const stumm = new klasse();
  stumm._hass = { states: {}, callWS: () => new Promise(() => {}) };
  stumm._zeichnen = () => {};
  const warnen = console.warn;
  console.warn = () => {};
  stumm._befundLaden();
  for (let runde = 0; runde < 4; runde++) await Promise.resolve();
  zeit.zeitBis(30000);
  await stumm._befundLaeuft;
  console.warn = warnen;
  pruefen(stumm._versuchWartet("befund"), "Nach der Frist folgt ein neuer Versuch", [...stumm._versuche.keys()]);
  stumm._versuchAbsagen("befund");
}

// Nach langer Pause des Fensters baut Home Assistant die Verbindung erst wieder auf.
{
  const zurueck = new klasse();
  const gemeldet = [];
  let abrufe = 0;
  let geht = false;
  zurueck._hass = {
    states: {},
    connected: true,
    callWS: async () => {
      abrufe += 1;
      if (!geht) throw new Error("Connection lost");
      return { anlagen: [{ id: "anlage-1" }] };
    },
  };
  zurueck._zeichnen = () => {};
  zurueck._neuesFortsetzen = () => {};
  zurueck._melden = (text) => gemeldet.push(text);
  const abwarten = async () => {
    for (let runde = 0; runde < 12; runde++) await Promise.resolve();
  };
  const warnen = console.warn;
  console.warn = () => {};
  await zurueck._datenHolen();
  pruefen(!gemeldet.length, "Der erste Fehlschlag bleibt still", gemeldet);
  zurueck._hass.connected = false;
  zeit.zeitBis(3000);
  await abwarten();
  pruefen(abrufe === 2 && !gemeldet.length, "Ohne Verbindung meldet das Panel nichts, das tut Home Assistant", gemeldet);
  zurueck._hass.connected = true;
  zeit.zeitBis(6000);
  await abwarten();
  zeit.zeitBis(12000);
  await abwarten();
  pruefen(abrufe === 4 && gemeldet.length === 1, "Ein anhaltender Fehler wird einmal gemeldet", [abrufe, gemeldet]);
  geht = true;
  zurueck.disconnectedCallback();
  zurueck.connectedCallback();
  await abwarten();
  console.warn = warnen;
  pruefen(abrufe === 5 && zurueck._daten.anlagen.length === 1, "Nach dem Wiedereinsetzen folgt der ausstehende Versuch", abrufe);
}

// Gespeichert wird, während ein Abruf mit dem alten Stand unterwegs ist.
{
  const mitten = new klasse();
  const stand = (bestand) => ({ anlagen: { "anlage-1": { bestand } } });
  const antworten = [];
  mitten._hass = { states: {}, callWS: () => new Promise((fertig) => antworten.push(fertig)) };
  mitten._zeichnen = () => {};
  mitten._befund = stand(1).anlagen;
  const abwarten = async () => {
    for (let runde = 0; runde < 12; runde++) await Promise.resolve();
  };
  mitten._befundLaden();
  await abwarten();
  mitten._befundNachSchreiben();
  antworten[0](stand(2));
  await abwarten();
  pruefen(antworten.length === 2, "Nach dem Speichern folgt dem laufenden Abruf ein zweiter", antworten.length);
  pruefen(mitten._befund["anlage-1"].bestand === 1, "Bis dahin bleibt der gezeigte Stand stehen", mitten._befund);
  antworten[1](stand(5));
  await abwarten();
  pruefen(mitten._befund["anlage-1"].bestand === 5 && antworten.length === 2, "Danach steht der gespeicherte Stand da", mitten._befund);
}

// Solange die Anordnung fehlt, geht keine Änderung hinaus; sie ersetzte den gespeicherten Reiter.
{
  const ohne = new klasse();
  const gesendet = [];
  let geht = false;
  ohne._hass = {
    states: {},
    connected: true,
    callWS: async (nachricht) => {
      gesendet.push(nachricht.type);
      if (!geht) throw new Error("Connection lost");
      return { uebersicht: { versteckt: ["a", "b"] } };
    },
  };
  ohne._zeichnen = ohne._zeichnenAnOrt = () => {};
  ohne._melden = () => {};
  const warnen = console.warn;
  console.warn = () => {};
  await ohne._anordnungHolen();
  geht = true;
  ohne._reiter = "uebersicht";
  ohne._anordnungSetzen({ versteckt: ["c"] });
  await ohne._anordnungSchreiben();
  pruefen(!gesendet.includes("heatnexus/anordnung/setzen"), "Ohne geladene Anordnung wird keine gespeichert", gesendet);
  pruefen(!ohne._anordnung.uebersicht, "Eine gesperrte Änderung wird nicht erst gezeigt", ohne._anordnung);
  await ohne._anordnungHolen();
  pruefen(ohne._anordnung.uebersicht.versteckt.length === 2, "Die gespeicherte Anordnung gilt nach dem Laden wieder", ohne._anordnung);
  ohne._anordnungSetzen({ versteckt: ["a", "b", "c"] });
  await ohne._anordnungSchreiben();
  console.warn = warnen;
  pruefen(gesendet.includes("heatnexus/anordnung/setzen"), "Danach speichert eine Änderung wieder", gesendet);
}

// Dasselbe gilt für Einstellungen je Anlage; einzelne Schalter ersetzen nur sich selbst.
{
  const ohne = new klasse();
  const server = { im_blick: { haus1: ["a", "b"], haus2: ["c"] }, schnellzugriff: { haus1: ["x"] }, erzeuger: { haus1: true } };
  const vorher = JSON.stringify(server);
  let geht = false;
  ohne._hass = {
    states: {},
    connected: true,
    callWS: async (nachricht) => {
      if (nachricht.type === "heatnexus/anordnung") {
        if (!geht) throw new Error("Connection lost");
        return { einstellungen: { ...server } };
      }
      Object.assign(server, nachricht.einstellungen);
    },
  };
  ohne._zeichnen = ohne._zeichnenAnOrt = () => {};
  const gemeldet = [];
  ohne._melden = (text) => gemeldet.push(text);
  const warnen = console.warn;
  console.warn = () => {};
  await ohne._anordnungHolen();
  console.warn = warnen;
  ohne._imBlickSetzen("haus2", ["c", "d"]);
  ohne._wahlSpeichern("schnellzugriff", { id: "haus2" }, ["y"], "");
  ohne._erzeugerMerken("haus2", false);
  pruefen(JSON.stringify(server) === vorher, "Ohne geladene Anordnung bleibt die Wahl anderer Anlagen stehen", server);
  pruefen(gemeldet.length === 3 && !ohne._einstellungen().im_blick, "Die gesperrte Wahl wird gemeldet und nicht gezeigt", gemeldet);
  ohne._einstellungSetzen({ einstellungen_ansicht: "liste" }, "");
  pruefen(server.einstellungen_ansicht === "liste", "Ein einzelner Schalter wird auch ohne geladene Anordnung gespeichert", server);
  geht = true;
  await ohne._anordnungHolen();
  ohne._imBlickSetzen("haus2", ["c", "d"]);
  pruefen(server.im_blick.haus1.length === 2 && server.im_blick.haus2.length === 2, "Nach dem Laden ergänzt die Wahl die der anderen Anlagen", server);
}

// Ein dauernd offener Reiter erneuert den Stand, ein verdeckter nicht.
{
  const offen = new klasse();
  let abrufe = 0;
  offen._befundLaden = () => (abrufe += 1);
  offen._reiter = "befund";
  offen._befundZeit = Date.now();
  offen._befundAltern();
  pruefen(abrufe === 0, "Ein frischer Stand bleibt", abrufe);
  offen._befundZeit = Date.now() - 6 * 60 * 1000;
  document.visibilityState = "hidden";
  offen._befundAltern();
  pruefen(abrufe === 0, "Verdeckt lädt nichts", abrufe);
  document.visibilityState = "visible";
  offen._befundAltern();
  pruefen(abrufe === 1, "Ein alter Stand lädt auch ohne Bedienung neu", abrufe);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
