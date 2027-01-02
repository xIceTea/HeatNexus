/**
 * Themen im Reiter „Hilfe“: was sie zeigen und wohin ein Eintrag führt.
 *
 * Aufruf: `node hilfe-themen.mjs <panel.js>`; geprüft wird in `test_hilfe_themen.py`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();
console.warn = () => {};
await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const zustand = (entity_id, state, attributes = {}) => ({ entity_id, state, attributes });
const block = [{ tage: ["mo"], punkte: [{ zeit: "06:00", wert: 21 }] }];
const states = Object.fromEntries(
  [
    zustand("climate.a", "heat", { temperature: 21 }),
    zustand("climate.b", "heat", { temperature: 21 }),
    zustand("select.kessel", "EIN", { options: ["AUS", "EIN"] }),
    zustand("switch.ww", "off"),
    zustand("sensor.zp", "x", { blocks: block, art: "raum" }),
  ].map((z) => [z.entity_id, z])
);

const kreis = (id, entity) => ({ id, entity, titel: `Kreis ${id}` });
const ladetaste = { entity: "switch.ww", titel: "Warmwasser laden", symbol: "mdi:water-boiler" };
const anlage = (name, id, mehr = {}) => ({
  id,
  name,
  hilfe_liste: [
    { titel: "Betriebsphase", hilfe: "Was der Kessel gerade tut." },
    { titel: "Heizgrenze", hilfe: "Ab dieser Außentemperatur heizt der Kreis." },
  ],
  heizkreise: [],
  stoerungen: [],
  zeitprogramme: [],
  schnellzugriff: [
    { ...ladetaste, kennung: "T|warmwasser_laden", teilname: "Warmwasser", vorgabe: true },
    { entity: "select.kessel", titel: "Betriebswahl", symbol: "mdi:tune", kennung: "K|betriebswahl", teilname: "Kessel", vorgabe: true, kesselwahl: true },
  ],
  steuerung: { heizkreise: [kreis(`${id}1`, "climate.a")], kessel: [], warmwasser: { taste: ladetaste } },
  wartung: {},
  ...mehr,
});

function bauen(anlagen, einstellungen = {}, mehr = {}) {
  const dienste = [];
  const flaeche = new klasse();
  flaeche._anordnung = { einstellungen, ...mehr.anordnung };
  flaeche._befund = mehr.befund || {};
  flaeche._befundZeit = Date.now();
  flaeche._anordnungHolen = async () => {};
  flaeche.hass = {
    states,
    language: "de",
    locale: { language: "de" },
    callWS: async (nachricht) => (mehr.ws ? mehr.ws(nachricht) : {}),
    callService: async (...ruf) => dienste.push(ruf),
  };
  flaeche.panel = { config: { daten: { anlagen, ...mehr.daten } } };
  flaeche._anordnung = { einstellungen, ...mehr.anordnung };
  flaeche._befund = mehr.befund || {};
  // Reiter und Anlage merkt sich die Oberfläche für die Sitzung; jede Prüfung beginnt neu.
  flaeche._reiter = "hilfe";
  flaeche._anlageIndex = -1;
  flaeche._gebaut = false;
  flaeche._zeichnen();
  return { flaeche, dienste, wurzel: flaeche.shadowRoot };
}

const text = (knoten) => String(knoten.textContent);
const themen = ({ wurzel }) => wurzel.querySelectorAll(".hilfe-kachel").map(text);
const fensterzeilen = ({ wurzel }) => {
  const fenster = wurzel.querySelectorAll(".hilfe-fenster");
  return fenster.length ? fenster[fenster.length - 1].querySelectorAll(".hilfe-zeile") : [];
};
const oeffnen = (seite, thema) => {
  seite.wurzel.querySelectorAll(".hilfe-kachel").find((k) => text(k) === thema).ausloesen("click");
  return fensterzeilen(seite).map(text);
};
const waehlen = (seite, eintrag) => fensterzeilen(seite).find((z) => text(z) === eintrag).ausloesen("click");
const lage = ({ flaeche, wurzel }) => {
  const leuchtet = wurzel.querySelector(".angesprungen");
  const karte = leuchtet && (leuchtet.dataset.kartenkennung ? leuchtet : leuchtet.closest("[data-kartenkennung]"));
  return { reiter: flaeche._reiter, anlage: flaeche._anlageIndex, karte: karte ? karte.dataset.kartenkennung : null, fenster: wurzel.querySelectorAll(".schleier").length };
};
const suchen = (seite, wort) => {
  const feld = seite.wurzel.querySelector(".hilfe-suche");
  feld.value = wort;
  feld.ausloesen("input");
  const sichtbar = (wahl) => !seite.wurzel.querySelector(wahl).hidden;
  return {
    eintraege: sichtbar(".hilfe-karte") ? seite.wurzel.querySelector(".hilfe-karte").querySelectorAll(".hilfe-zeile").map((z) => z.querySelector("span").children.map(text)) : [],
    kacheln: sichtbar(".hilfe-gitter"),
    begriffe: seite.wurzel.querySelectorAll(".hilfe-eintrag").length,
    leer: sichtbar(".hilfe-leer"),
  };
};
const abwarten = async () => {
  for (let runde = 0; runde < 12; runde++) await Promise.resolve();
};

const befund = {};

// Eine Anlage: Themen, ein Sprung ohne Zwischenfrage, die Erklärung.
{
  const seite = bauen([anlage("Haus", "a")]);
  befund.themen = themen(seite);
  befund.raum = oeffnen(seite, "Raumtemperatur");
  waehlen(seite, "Vorübergehend ändern");
  befund.sprung = lage(seite);
  // `data-karte` trägt die Einstellungen eines Diagramms; ohne Diagramm darf es nirgends stehen.
  befund.diagrammplaetze = seite.wurzel.querySelectorAll("[data-karte]").length;
}
{
  const seite = bauen([anlage("Haus", "a")]);
  oeffnen(seite, "Kessel");
  waehlen(seite, "Betriebsphasen");
  befund.phasen = { ...lage(seite), text: text(seite.wurzel.querySelector(".dialog-text")) };
}
{
  const seite = bauen([anlage("Haus", "a")]);
  oeffnen(seite, "Kessel");
  waehlen(seite, "Ein- und ausschalten");
  befund.kessel = { ...lage(seite), dienste: seite.dienste.length };
}

// Suche.
{
  const seite = bauen([anlage("Haus", "a")]);
  befund.duschen = suchen(seite, "duschen");
  befund.begriff = suchen(seite, "Heizgrenze");
  befund.nichts = suchen(seite, "Dampfmaschine");
  befund.geleert = suchen(seite, "");
}

// Ausgeblendetes: Reiter, Karte, Anlage ohne alles.
{
  const ohne = bauen([anlage("Haus", "a")], { reiter_versteckt: ["steuerung"] });
  befund.ohneSteuerung = { themen: themen(ohne), wasser: oeffnen(ohne, "Warmwasser") };
  waehlen(ohne, "Jetzt laden");
  befund.ohneSteuerung.laden = lage(ohne);
  const karte = bauen([anlage("Haus", "a")], {}, { anordnung: { steuerung: { versteckt: ["a|heizkreis:a1"] } } });
  befund.ohneKreis = themen(karte);
  const leer = bauen([anlage("Haus", "a", { steuerung: {}, schnellzugriff: [], hilfe_liste: [] })]);
  befund.leereAnlage = themen(leer);
}

// Eine nur lesbare Anlage bietet nichts zum Verstellen an; steht eine andere daneben, führt der Eintrag nur dorthin.
{
  const lesbar = anlage("Kessel", "l", { nur_lesend: true });
  befund.nurLesend = themen(bauen([lesbar]));
  const korrektur = bauen([anlage("Kessel", "l", { nur_lesend: true, korrektur_stellbar: true, steuerung: { heizkreise: [{ ...kreis("l1", "climate.a"), dauerhaft: "number.k" }] } })]);
  befund.korrektur = { themen: themen(korrektur), wahl: oeffnen(korrektur, "Raumtemperatur") };
  const beide = bauen([lesbar, anlage("Haus", "a")]);
  oeffnen(beide, "Raumtemperatur");
  waehlen(beide, "Vorübergehend ändern");
  befund.nurLesendDaneben = lage(beide);
}

// Meldung zurücksetzen geht nur mit einem Störspeicher.
{
  const seite = bauen([anlage("Haus", "a", { stoerspeicher: "sensor.speicher" })]);
  befund.meldungen = oeffnen(seite, "Meldungen");
}

// Mehrere Heizkreise und Anlagen: Erst die Wahl, dann die richtige Anlage.
{
  const zwei = anlage("Nebenhaus", "b", { steuerung: { heizkreise: [kreis("b1", "climate.a"), kreis("b2", "climate.b")] } });
  for (const alle of ["getrennt", "zusammen"]) {
    const seite = bauen([anlage("Haus", "a"), zwei], { alle });
    oeffnen(seite, "Raumtemperatur");
    waehlen(seite, "Vorübergehend ändern");
    const orte = fensterzeilen(seite).map(text);
    waehlen(seite, "Nebenhaus · Kreis b2");
    befund[`alle_${alle}`] = { orte, ...lage(seite) };
  }
}

// Die Kachel in der Wartung; der Stand kommt erst nach dem Öffnen der Hilfe.
{
  const stand = {
    a: { lage: {}, abschnitte: [{ art: "pflege", kennung: "K", titel: "Kessel", befunde: [{ art: "pflege_asche", status: "sammelt", wert: null, angaben: {} }] }] },
  };
  const seite = bauen([anlage("Haus", "a")]);
  befund.vorStand = themen(seite);
  seite.flaeche._befund = undefined;
  seite.flaeche._hass.callWS = async (nachricht) => (nachricht.type === "heatnexus/befund" ? { anlagen: stand } : {});
  seite.flaeche._befundLaden();
  await abwarten();
  befund.nachStand = themen(seite);
  oeffnen(seite, "Wartung");
  waehlen(seite, "Asche entleeren");
  befund.asche = lage(seite);
}

// Fehlt die Karte beim Sprung noch, wartet das Ziel auf den nächsten Aufbau.
{
  const seite = bauen([anlage("Haus", "a")]);
  const { flaeche } = seite;
  flaeche._befund = undefined;
  flaeche._befundLaeuft = Promise.resolve();
  flaeche._hilfeSpringen({ anlage: flaeche._anlagen()[0], reiter: "wartung", karte: "pflege" });
  const vorher = lage(seite);
  // So steht es nach dem Laden: der Abruf ist beendet, der Stand da.
  flaeche._befundLaeuft = null;
  flaeche._befund = { a: { lage: {}, abschnitte: [{ art: "pflege", kennung: "K", titel: "Kessel", befunde: [{ art: "pflege_asche", status: "sammelt", wert: null, angaben: {} }] }] } };
  flaeche._befundZeit = Date.now();
  flaeche._gebaut = false;
  flaeche._zeichnen();
  befund.spaeter = { vorher, nachher: lage(seite) };
}

// Trifft die Auswertung nach dem Tippen ein, kommen ihre Aufgaben zur Trefferliste dazu.
{
  const seite = bauen([anlage("Haus", "a")]);
  befund.ascheVorher = suchen(seite, "Asche").eintraege;
  seite.flaeche._befund = { a: { lage: {}, abschnitte: [{ art: "pflege", kennung: "K", titel: "Kessel", befunde: [{ art: "pflege_asche", status: "sammelt", wert: null, angaben: {} }] }] } };
  seite.flaeche._aktualisieren();
  befund.ascheNachher = seite.wurzel.querySelector(".hilfe-karte").querySelectorAll(".hilfe-zeile").length;
}

// Automatik: Der Sprung wartet auf den geladenen Stand und zeigt den gewählten Heizkreis.
{
  const heizkreis = (kennung) => ({ heizkreis: kennung, anlage_id: "a", name: `Kreis ${kennung}`, eingerichtet: true, zustand: "programm", konfig: { aktiv: true, modus: "schalten" } });
  const daten = { darf_aendern: true, heizkreise: [heizkreis("k1"), heizkreis("k2")] };
  let antworten;
  const ws = (nachricht) => (nachricht.type === "heatnexus/automatik" ? new Promise((fertig) => (antworten = () => fertig(daten))) : {});
  const seite = bauen([anlage("Haus", "a", { heizkreise: [{ automatik: "sensor.a" }] })], {}, { ws });
  await abwarten();
  antworten();
  await abwarten();
  oeffnen(seite, "Automatik");
  waehlen(seite, "Modus wählen");
  // Bis zum Sprung ist der Stand veraltet; der Reiter holt ihn neu.
  seite.flaeche._automatikZeit = 1;
  waehlen(seite, "Kreis k2");
  const vorher = lage(seite).karte;
  antworten();
  await abwarten();
  befund.automatik = { vorher, nachher: lage(seite).karte, stelle: (seite.wurzel.querySelector(".angesprungen") || { dataset: {} }).dataset.stelle, gespeichert: seite.flaeche._einstellungen().heizkreis_wahl ?? null };
}

// Alter Stand: Der Sprung wartet, bis er neu geladen ist, und leuchtet auch nach einem Fehlschlag auf.
const altern = async (art, ziel, stand, gelingt) => {
  let antworten;
  const ws = (nachricht) => (nachricht.type === `heatnexus/${art}` ? new Promise((fertig, scheitern) => (antworten = () => (gelingt ? fertig(stand) : scheitern(new Error("weg"))))) : {});
  const seite = bauen([anlage("Haus", "a", { heizkreise: [{ automatik: "sensor.a" }] })], {}, { ws });
  await abwarten();
  if (antworten) antworten();
  await abwarten();
  seite.flaeche[`_${art}`] = art === "befund" ? stand.anlagen : stand;
  seite.flaeche[`_${art}Zeit`] = 1;
  seite.flaeche._versuchAbsagen(art);
  seite.flaeche._hilfeSpringen({ anlage: seite.flaeche._anlagen()[0], ...ziel });
  await abwarten();
  const vorher = lage(seite).karte;
  antworten();
  await abwarten();
  return [vorher, lage(seite).karte];
};
{
  const asche = { art: "pflege_asche", status: "sammelt", wert: null, angaben: {} };
  const wartung = { anlagen: { a: { lage: {}, abschnitte: [{ art: "pflege", kennung: "K", titel: "Kessel", befunde: [asche] }] } } };
  const kreise = { darf_aendern: true, heizkreise: [{ heizkreis: "k1", anlage_id: "a", name: "Kreis", eingerichtet: true, zustand: "programm", konfig: { aktiv: true, modus: "schalten" } }] };
  const zurPflege = { reiter: "wartung", karte: "pflege" };
  befund.alterStand = {
    auswertung: await altern("befund", zurPflege, wartung, true),
    auswertungFehler: await altern("befund", zurPflege, wartung, false),
    automatikFehler: await altern("automatik", { reiter: "automatik", karte: "automatik:k1", heizkreis: "k1" }, kreise, false),
  };
}

// Unter „Alle“ ausgeblendet, an der einzelnen Anlage sichtbar: Es zählt die Ansicht, in die der Sprung führt.
{
  const seite = bauen([anlage("Haus", "a"), anlage("Hof", "b")]);
  const sicht = [];
  seite.flaeche._hilfeWasser = (gemeint) => (sicht.push([gemeint.id, seite.flaeche._anlageIndex]), []);
  seite.flaeche._hilfeThemen(seite.flaeche._anlagen());
  befund.sicht = { gesucht: [...new Set(sicht.map(String))], danach: seite.flaeche._anlageIndex };
}

// Ein Neuaufbau, etwa am Ende des Einlesens, behält die Suche; ein Reiterwechsel leert sie.
{
  const seite = bauen([anlage("Haus", "a")]);
  const wort = () => seite.wurzel.querySelector(".hilfe-suche").value;
  suchen(seite, "Heizgrenze");
  seite.flaeche._gebaut = false;
  seite.flaeche._zeichnen();
  const neu = [wort(), seite.wurzel.querySelectorAll(".hilfe-eintrag").length];
  ["uebersicht", "hilfe"].forEach((reiter) => seite.wurzel.querySelector(`[data-reiter="${reiter}"]`).ausloesen("click"));
  befund.neuaufbau = { neu, danach: wort() };
}

console.log(JSON.stringify(befund));
process.exit(0);
