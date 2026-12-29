/**
 * Abbrechen einer laufenden Warmwasserladung – der Tastendruck, nicht der Aufbau.
 *
 * Aufruf: `node ladung-abbrechen.mjs <panel.js>`
 *
 * **Der Anlass.** Bis 1.5.0 hing der Abbruchzweig zusätzlich an der
 * Betriebswahl und ihrem Rückkehrmuster. Fehlte eines von beiden, fiel der
 * Druck durch bis zum Auslöser und startete die Ladung noch einmal. Am Gerät
 * sah das aus, als passierte gar nichts: „lädt gerade" stand sofort wieder da.
 *
 * Geprüft wird deshalb genau das, was man von außen sieht: Welcher Dienst wird
 * gerufen, wenn die Ladung läuft – und welcher auf keinen Fall.
 *
 * Ausgegeben wird eine Zeile je Fall; ein Fehlschlag bricht ab.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
const zeit = browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
if (!klasse) throw new Error("Die Oberfläche hat kein Element angemeldet");

const BETRIEBSWAHL = "select.betriebswahl";
const AUSLOESER = "switch.ww_einmalladung";
const BETRIEBSART = "sensor.betriebsart";
const LADEPUMPE = "binary_sensor.ww_ladepumpe";

/** Ein Panel mit nachgebildeten Zuständen und mitschreibendem Dienstaufruf. */
function panelBauen({ laedt, optionen, betriebswahl = BETRIEBSWAHL, zusatz = {} }) {
  const element = new klasse();
  const gerufen = [];
  element._hass = {
    states: {
      [BETRIEBSART]: {
        entity_id: BETRIEBSART,
        state: laedt ? "Warmwasser Einmalladung" : "Heizbetrieb",
        attributes: {},
      },
      [BETRIEBSWAHL]: {
        entity_id: BETRIEBSWAHL,
        state: "WW-Betrieb",
        attributes: { options: optionen },
      },
      [AUSLOESER]: { entity_id: AUSLOESER, state: "off", attributes: {} },
      [LADEPUMPE]: { entity_id: LADEPUMPE, state: laedt ? "on" : "off", attributes: {} },
    },
    callService: async (bereich, dienst, daten) => {
      gerufen.push({ bereich, dienst, daten });
    },
  };
  const eintrag = {
    entity: AUSLOESER,
    titel: "Warmwasser laden",
    titel_abbrechen: "Warmwasser laden abbrechen",
    symbol: "mdi:water-boiler",
    betriebswahl,
    betriebswahl_zurueck: "^programm",
    zustand_an: BETRIEBSART,
    zustand_wenn: ["Warmwasser Einmalladung"],
    zustand_pumpe: LADEPUMPE,
    ...zusatz,
  };
  const taste = element._bedientaste(eintrag, false);
  return { element, taste, gerufen };
}

/** Der Klickbehandler ist asynchron – ihm ein paar Runden Zeit lassen. */
const abwarten = async () => {
  for (let runde = 0; runde < 8; runde++) await Promise.resolve();
};

const faelle = [];

// --- Der gemeldete Fehler: Abbruch startete die Ladung neu ------------------
{
  const { element, taste, gerufen } = panelBauen({
    laedt: true,
    optionen: ["Standby", "Programm 1", "Programm 2", "Heizbetrieb", "WW-Betrieb"],
  });
  // Wie nach einem Start über dieselbe Taste: Der Zustand von vorher steht.
  element._wahlVorLadung[BETRIEBSWAHL] = "Programm 2";
  taste.ausloesen("click");
  await abwarten();
  const wahl = gerufen.find((r) => r.dienst === "select_option");
  if (!wahl) throw new Error("Abbruch schrieb die Betriebswahl nicht");
  if (wahl.daten.option !== "Programm 2") {
    throw new Error(`Abbruch stellte auf ${wahl.daten.option} statt auf Programm 2`);
  }
  if (gerufen.some((r) => r.dienst === "turn_on" || r.dienst === "press")) {
    throw new Error("Abbruch löste die Ladung erneut aus");
  }
  faelle.push("laufende Ladung: zurück auf den Zustand von vorher");
}

// --- Ohne gemerkten Zustand: den Auslöser zurücknehmen ---------------------
//
// Der gemeldete Fehler „geht erst beim zweiten Klick". Ist der Zustand von vor
// der Ladung unbekannt, fällt `_rueckkehrWahl` auf die *aktuelle* Betriebswahl
// zurück – und die noch einmal zu schreiben ändert an der Anlage nichts. Bis
// 1.5.0-beta.10 war das der ganze Abbruch: ein Schreibvorgang ohne Wirkung.
{
  const { taste, gerufen } = panelBauen({
    laedt: true,
    optionen: ["Standby", "Programm 1", "Heizbetrieb", "WW-Betrieb"],
  });
  taste.ausloesen("click");
  await abwarten();
  if (!gerufen.some((r) => r.dienst === "turn_off" && r.daten.entity_id === AUSLOESER)) {
    throw new Error("unbekannter Rückkehrpunkt nahm den Auslöser nicht zurück");
  }
  const wahl = gerufen.find((r) => r.dienst === "select_option");
  if (wahl) {
    throw new Error(`wirkungsloser Schreibvorgang auf ${wahl.daten.option}`);
  }
  if (gerufen.some((r) => r.dienst === "turn_on" || r.dienst === "press")) {
    throw new Error("Abbruch löste die Ladung erneut aus");
  }
  faelle.push("unbekannter Rückkehrpunkt: Auslöser zurückgenommen");
}

// --- Ohne Betriebswahl darf die Ladung nicht erneut starten -----------------
{
  const { taste, gerufen } = panelBauen({ laedt: true, optionen: [], betriebswahl: null });
  taste.ausloesen("click");
  await abwarten();
  if (gerufen.some((r) => r.dienst === "turn_on" || r.dienst === "press")) {
    throw new Error("ohne Betriebswahl wurde die Ladung erneut ausgelöst");
  }
  if (!gerufen.some((r) => r.dienst === "turn_off")) {
    throw new Error("ohne Betriebswahl blieb der Auslöser stehen");
  }
  faelle.push("ohne Betriebswahl: Auslöser zurück, kein zweiter Start");
}

// --- Betriebswahl ohne lesbaren Zustand: nur der Auslöser ------------------
{
  const { element, taste, gerufen } = panelBauen({
    laedt: true,
    optionen: ["Standby", "Heizbetrieb", "WW-Betrieb"],
  });
  element._hass.states[BETRIEBSWAHL].state = "unavailable";
  taste.ausloesen("click");
  await abwarten();
  if (gerufen.some((r) => r.dienst === "select_option")) {
    throw new Error("ohne lesbaren Zustand wurde die Betriebswahl geschrieben");
  }
  if (gerufen.some((r) => r.dienst === "turn_on" || r.dienst === "press")) {
    throw new Error("ohne lesbaren Zustand wurde die Ladung erneut ausgelöst");
  }
  faelle.push("Betriebswahl ohne Zustand: nur der Auslöser, kein zweiter Start");
}

// --- Steht sie still, löst dieselbe Taste die Ladung aus --------------------
{
  const { taste, gerufen } = panelBauen({
    laedt: false,
    optionen: ["Standby", "Programm 1", "WW-Betrieb"],
  });
  taste.ausloesen("click");
  await abwarten();
  if (!gerufen.some((r) => r.dienst === "turn_on" || r.dienst === "press")) {
    throw new Error("ohne laufende Ladung wurde nicht ausgelöst");
  }
  faelle.push("ruhende Anlage: Ladung wird ausgelöst");
}

// --- Ohne gemerkten Zustand wird nichts geraten -----------------------------
//
// Der gemeldete Fehler: Beim zweiten Druck war der gemerkte Zustand
// verbraucht, die Ladung noch als laufend gemeldet – und die Taste stellte die
// Anlage auf „Heizprogramm 1", das nie jemand gewählt hatte.
{
  const { taste, gerufen } = panelBauen({
    laedt: true,
    optionen: ["Standby", "Heizprogramm 1", "Heizprogramm 2", "Heizbetrieb", "WW-Betrieb"],
  });
  taste.ausloesen("click");
  await abwarten();
  taste.ausloesen("click");
  await abwarten();
  const geraten = gerufen.find(
    (r) => r.dienst === "select_option" && r.daten.option !== "WW-Betrieb"
  );
  if (geraten) {
    throw new Error(`zweiter Druck stellte auf ${geraten.daten.option}`);
  }
  faelle.push("zweiter Druck: kein geratenes Programm");
}

// --- Der Druck wirkt sofort, nicht erst beim nächsten Abruf ----------------
//
// Die Anlage wird alle 30 s abgefragt. Bis dahin stand unverändert „läuft" und
// dieselbe Beschriftung da – es sah aus, als sei nichts passiert, und man
// drückte noch einmal. Der zweite Druck traf dann auf den alten Zustand.
{
  const { element, taste, gerufen } = panelBauen({
    laedt: true,
    optionen: ["Standby", "Programm 1", "Heizbetrieb", "WW-Betrieb"],
  });
  element._wahlVorLadung[BETRIEBSWAHL] = "Programm 1";
  // Einmal zeichnen, wie es die Oberfläche beim Aufbau tut.
  element._bindungen.forEach((bindung) => bindung());
  const vorher = taste.querySelector(".beschriftung").textContent;
  if (vorher !== "Warmwasser laden abbrechen") {
    throw new Error(`Die laufende Ladung wird nicht angeboten: "${vorher}"`);
  }
  taste.ausloesen("click");
  await abwarten();

  // Ohne neue Zustände von der Anlage: allein der Druck muss die Anzeige
  // umstellen.
  const nachher = taste.querySelector(".beschriftung").textContent;
  if (vorher === nachher) {
    throw new Error(`Beschriftung blieb nach dem Druck auf "${nachher}"`);
  }
  if (!taste.disabled) {
    throw new Error("Taste liess sich sofort erneut druecken");
  }

  const vorZweitem = gerufen.length;
  taste.ausloesen("click");
  await abwarten();
  if (gerufen.length !== vorZweitem) {
    throw new Error("Ein zweiter Druck ging trotzdem an die Anlage");
  }
  faelle.push("Druck wirkt sofort, zweiter Druck ist gesperrt");
}

// --- Meldet die Anlage dasselbe, gibt die Annahme die Taste wieder frei -----
{
  const { element, taste } = panelBauen({
    laedt: true,
    optionen: ["Standby", "Programm 1", "Heizbetrieb", "WW-Betrieb"],
  });
  element._wahlVorLadung[BETRIEBSWAHL] = "Programm 1";
  taste.ausloesen("click");
  await abwarten();
  if (!taste.disabled) throw new Error("Taste war nach dem Druck nicht gesperrt");

  // Die Anlage bestätigt: Sie lädt nicht mehr.
  element._hass.states[BETRIEBSART].state = "Heizbetrieb";
  element._bindungen.forEach((bindung) => bindung());
  if (taste.disabled) {
    throw new Error("Taste blieb gesperrt, obwohl die Anlage bestaetigt hat");
  }
  faelle.push("bestaetigte Bedienung gibt die Taste sofort wieder frei");
}

// --- Die nachlaufende Ladepumpe ist keine laufende Ladung ------------------
//
// Der gemeldete Fehler: Nach dem Abbrechen schaltete die Anlage sofort um, die
// Ladepumpe lief aber weiter (`5/5` Modus Ladepumpennachlauf). Weil die Pumpe
// vor der Betriebsart abgefragt wurde, meldete die Taste wieder "laeuft" und
// bot ein zweites Mal Abbrechen an - fuer eine Ladung, die es nicht mehr gab.
{
  const { element, taste } = panelBauen({
    laedt: false,
    optionen: ["Standby", "Programm 1", "WW-Betrieb"],
  });
  // Anlage: Heizbetrieb. Pumpe: laeuft noch nach.
  element._hass.states[LADEPUMPE].state = "on";
  element._bindungen.forEach((bindung) => bindung());

  const beschriftung = taste.querySelector(".beschriftung").textContent;
  if (beschriftung !== "Warmwasser laden") {
    throw new Error(`Nachlaufende Pumpe gilt als Ladung: "${beschriftung}"`);
  }
  faelle.push("nachlaufende Pumpe gilt nicht als laufende Ladung");
}

// --- Ohne lesbare Betriebsart: Freigabe vor Pumpe --------------------------
//
// An einem Kreis mit nur einem zulaessigen Wert meldet die Betriebsart den
// Ladezustand gar nicht. Ein Schalter meldet die Einmalladung selbst; die
// Pumpe läuft auch bei einer Ladung nach Programm und zählt nur bei einer Taste.
{
  const { element, taste } = panelBauen({
    laedt: false,
    optionen: ["Standby", "WW-Betrieb"],
  });
  element._hass.states[BETRIEBSART].state = "unavailable";
  element._hass.states[LADEPUMPE].state = "on";
  element._bindungen.forEach((bindung) => bindung());

  const beschriftung = taste.querySelector(".beschriftung").textContent;
  if (beschriftung !== "Warmwasser laden") {
    throw new Error(`Pumpe ueberstimmte den Schalter: "${beschriftung}"`);
  }
  faelle.push("Schalter aus, Pumpe an: keine Einmalladung");
}
{
  const TASTE = "button.ww_einmalladung";
  const { element, taste } = panelBauen({
    laedt: false,
    optionen: ["Standby", "WW-Betrieb"],
    zusatz: { entity: TASTE, abbrechen: "button.ww_einmalladung_abbrechen" },
  });
  element._hass.states[TASTE] = { entity_id: TASTE, state: "unknown", attributes: {} };
  element._hass.states[BETRIEBSART].state = "unavailable";
  element._hass.states[LADEPUMPE].state = "on";
  element._bindungen.forEach((bindung) => bindung());

  const beschriftung = taste.querySelector(".beschriftung").textContent;
  if (beschriftung !== "Warmwasser laden abbrechen") {
    throw new Error(`Bei einer Taste zaehlt die Pumpe nicht: "${beschriftung}"`);
  }
  faelle.push("Taste ohne Zustand: die Pumpe bleibt der Beleg");
}

// --- Eine Ladung nach Programm ist keine Einmalladung ----------------------
{
  const { element, taste } = panelBauen({
    laedt: false,
    optionen: ["Standby", "Programm 1", "WW-Betrieb"],
    zusatz: { zustand_wenn: ["Warmwasser Einmalladung"] },
  });
  element._hass.states[BETRIEBSART].state = "WW-Ladung";
  element._hass.states[LADEPUMPE].state = "on";
  element._bindungen.forEach((bindung) => bindung());

  const beschriftung = taste.querySelector(".beschriftung").textContent;
  if (beschriftung !== "Warmwasser laden") {
    throw new Error(`Programmladung bot einen Abbruch an: "${beschriftung}"`);
  }
  faelle.push("Ladung nach Programm: Einmalladung bleibt startbar");
}

// --- Auswahl Nein/Ja ohne Betriebsart: die Pumpe bleibt der Beleg ----------
{
  const FREIGABE = "select.ww_freigabe_starten";
  const { element, taste } = panelBauen({
    laedt: false,
    optionen: [],
    betriebswahl: null,
    zusatz: { entity: FREIGABE, zustand_an: null, ein_option: "Ja", aus_option: "Nein" },
  });
  element._hass.states[FREIGABE] = { entity_id: FREIGABE, state: "Nein", attributes: {} };
  element._hass.states[LADEPUMPE].state = "on";
  element._bindungen.forEach((bindung) => bindung());

  const beschriftung = taste.querySelector(".beschriftung").textContent;
  if (beschriftung !== "Warmwasser laden abbrechen") {
    throw new Error(`Bei einer Auswahl zaehlt die Pumpe nicht: "${beschriftung}"`);
  }
  faelle.push("Auswahl ohne Betriebsart: die Pumpe bleibt der Beleg");
}

// --- Aus einem Programm heraus wird nichts gemerkt -------------------------
//
// Die Anlage stellt die Betriebswahl während einer Ladung selbst auf WW-Betrieb
// und kehrt danach allein zurück; zum Abbrechen genügt die Freigabe auf Nein.
// Ein gemerkter Rückkehrpunkt schickte hinterher noch eine Betriebswahl und
// machte den Abbruch damit unwirksam.
{
  const zusatz = { betriebswahl_aus: "^standby", betriebswahl_ww: "ww" };
  const { element, taste, gerufen } = panelBauen({
    laedt: false,
    optionen: ["Standby", "Programm 1", "Heizbetrieb", "WW-Betrieb"],
    zusatz,
  });
  element._hass.states[BETRIEBSWAHL].state = "Programm 1";
  taste.ausloesen("click");
  await abwarten();
  if (gerufen.some((r) => r.dienst === "select_option")) {
    throw new Error("aus einem Programm heraus wurde die Betriebswahl verstellt");
  }
  if (element._wahlVorLadung[BETRIEBSWAHL] !== undefined) {
    throw new Error("gemerkt, obwohl nichts verstellt wurde");
  }
  faelle.push("Start aus einem Programm: nichts verstellt, nichts gemerkt");

  // Jetzt läuft die Ladung, die Anlage meldet von sich aus WW-Betrieb.
  element._hass.states[BETRIEBSART].state = "Warmwasser Einmalladung";
  element._hass.states[BETRIEBSWAHL].state = "WW-Betrieb";
  element._ladungAnnahmen = {};
  gerufen.length = 0;
  element._bindungen.forEach((bindung) => bindung());
  taste.ausloesen("click");
  await abwarten();
  if (!gerufen.some((r) => r.dienst === "turn_off" && r.daten.entity_id === AUSLOESER)) {
    throw new Error("Abbruch nahm die Freigabe nicht zurück");
  }
  if (gerufen.some((r) => r.dienst === "select_option")) {
    throw new Error("Abbruch schickte eine überflüssige Betriebswahl hinterher");
  }
  faelle.push("Abbruch aus einem Programm: nur die Freigabe zurück");
}

// --- Übergangener Abbruch wird nachgesetzt ---------------------------------
//
// Übernimmt die Anlage den Abbruch nicht, lief die Ladung bis zu einem zweiten
// Druck weiter. Nachgesetzt wird nur nach einer Prüfung und nur die Freigabe;
// ein zusätzlicher Betriebswahl-Befehl macht den Abbruch unwirksam.
const abschaltungen = (gerufen) =>
  gerufen.filter((r) => r.dienst === "turn_off" && r.daten.entity_id === AUSLOESER).length;

{
  const { element, taste, gerufen } = panelBauen({
    laedt: true,
    optionen: ["Standby", "Programm 1", "Heizbetrieb", "WW-Betrieb"],
  });
  element._wahlVorLadung[BETRIEBSWAHL] = "Programm 1";
  taste.ausloesen("click");
  await abwarten();
  const zuerst = abschaltungen(gerufen);
  if (zuerst !== 1) throw new Error(`Abbruch schaltete ${zuerst}-mal ab statt einmal`);

  // Die Anlage bleibt auf Ladung stehen – der Befehl kam nicht an.
  for (let runde = 0; runde < 4; runde++) {
    zeit.zeitLaufenLassen();
    await abwarten();
  }
  const danach = abschaltungen(gerufen);
  if (danach <= zuerst) throw new Error("übergangener Abbruch wurde nicht nachgesetzt");
  if (gerufen.filter((r) => r.dienst === "select_option").length > 1) {
    throw new Error("beim Nachsetzen ging eine Betriebswahl mit");
  }
  faelle.push("übergangener Abbruch wird nachgesetzt");
}

{
  const { element, taste, gerufen } = panelBauen({
    laedt: true,
    optionen: ["Standby", "Programm 1", "Heizbetrieb", "WW-Betrieb"],
  });
  element._wahlVorLadung[BETRIEBSWAHL] = "Programm 1";
  taste.ausloesen("click");
  await abwarten();
  const zuerst = abschaltungen(gerufen);

  // Die Anlage bestätigt: Sie lädt nicht mehr.
  element._hass.states[BETRIEBSART].state = "Heizbetrieb";
  for (let runde = 0; runde < 4; runde++) {
    zeit.zeitLaufenLassen();
    await abwarten();
  }
  if (abschaltungen(gerufen) !== zuerst) {
    throw new Error("bestätigter Abbruch wurde trotzdem nachgesetzt");
  }
  faelle.push("bestätigter Abbruch wird nicht nachgesetzt");
}

// --- Eine Vorgabe auf Zeit verdeckt die Ladung in der Betriebsart ----------
{
  const { element, taste, gerufen } = panelBauen({
    laedt: false,
    optionen: ["Standby", "Programm 1", "WW-Betrieb"],
  });
  element._hass.states[BETRIEBSART].state = "Eco / Comfort";
  element._hass.states[AUSLOESER].state = "on";
  element._hass.states[LADEPUMPE].state = "on";
  taste.ausloesen("click");
  await abwarten();
  if (gerufen.some((r) => r.dienst === "turn_on" || r.dienst === "press")) {
    throw new Error("bei Eco / Comfort wurde die laufende Ladung erneut ausgelöst");
  }
  if (!gerufen.some((r) => r.dienst === "turn_off" && r.daten.entity_id === AUSLOESER)) {
    throw new Error("bei Eco / Comfort bot die Taste keinen Abbruch an");
  }
  faelle.push("Freigabe auf Ja bei Eco / Comfort: Taste bricht ab");
}

// --- Nachlauf der Pumpe ohne Freigabe ist keine Ladung ----------------------
{
  const { element, taste, gerufen } = panelBauen({
    laedt: false,
    optionen: ["Standby", "Programm 1", "WW-Betrieb"],
  });
  element._hass.states[LADEPUMPE].state = "on";
  element._hass.states[BETRIEBSWAHL].state = "Programm 1";
  element._hass.states["sensor.ww_ist"] = { entity_id: "sensor.ww_ist", state: "40", attributes: {} };
  taste.ausloesen("click");
  await abwarten();
  if (gerufen.some((r) => r.dienst === "turn_off")) {
    throw new Error("nachlaufende Pumpe galt als laufende Ladung");
  }
  faelle.push("nachlaufende Pumpe ohne Freigabe: keine Ladung");
}

// --- Auslöser als Auswahl Nein/Ja, ohne Betriebsart -------------------------
{
  const AUSWAHL = "select.ww_freigabe";
  const bauen = (stand) => {
    const { element, gerufen } = panelBauen({
      laedt: false,
      optionen: [],
      betriebswahl: null,
      zusatz: { entity: AUSWAHL, zustand_an: null, ein_option: "Ja", aus_option: "Nein" },
    });
    element._hass.states[AUSWAHL] = { entity_id: AUSWAHL, state: stand, attributes: {} };
    return { element, gerufen };
  };
  const laufend = bauen("Ja");
  laufend.element._bedientaste(
    { entity: AUSWAHL, titel: "Warmwasser laden", titel_abbrechen: "Warmwasser laden abbrechen", zustand_wenn: ["Warmwasser Einmalladung"], ein_option: "Ja", aus_option: "Nein" },
    false
  ).ausloesen("click");
  await abwarten();
  const aus = laufend.gerufen.find((r) => r.dienst === "select_option");
  if (!aus || aus.daten.option !== "Nein") throw new Error("laufende Ladung über Auswahl nicht mit Nein beendet");
  const ruhend = bauen("Nein");
  ruhend.element._bedientaste(
    { entity: AUSWAHL, titel: "Warmwasser laden", titel_abbrechen: "Warmwasser laden abbrechen", zustand_wenn: ["Warmwasser Einmalladung"], ein_option: "Ja", aus_option: "Nein" },
    false
  ).ausloesen("click");
  await abwarten();
  const ein = ruhend.gerufen.find((r) => r.dienst === "select_option");
  if (!ein || ein.daten.option !== "Ja") throw new Error("ruhende Ladung über Auswahl nicht mit Ja gestartet");
  if (ruhend.gerufen.some((r) => r.dienst === "toggle" || r.dienst === "turn_on")) {
    throw new Error("Auswahl wurde wie ein Schalter bedient");
  }
  faelle.push("Auswahl Nein/Ja: Ja startet, Nein beendet");
}

// --- Der Grund einer Ablehnung steht in der Sprache des Nutzers --------------
{
  const { element, taste } = panelBauen({
    laedt: true,
    optionen: [],
    betriebswahl: null,
    zusatz: { entity: "button.nur_ausloesen", zustand_wenn: ["Warmwasser Einmalladung"] },
  });
  element._hass.states["button.nur_ausloesen"] = { entity_id: "button.nur_ausloesen", state: "unknown", attributes: {} };
  element._texte = { "keine Betriebswahl gefunden": "no select mode found" };
  taste.ausloesen("click");
  await abwarten();
  const text = taste.querySelector(".rueckmeldung").textContent;
  if (text !== "no select mode found") throw new Error(`Ablehnung lautet ${JSON.stringify(text)}`);
  faelle.push("Ablehnung: Grund übersetzt");
}

// --- Der Rückkehrpunkt gehört zu genau einer Ladung --------------------------
{
  const optionen = ["Standby", "Programm 1", "Heizbetrieb", "WW-Betrieb"];
  const zusatz = { betriebswahl_aus: "^standby", betriebswahl_ww: "^ww" };
  const starten = async () => {
    const lauf = panelBauen({ laedt: false, optionen, zusatz });
    lauf.stand = (wahl, laedt) => {
      lauf.element._hass.states[BETRIEBSWAHL].state = wahl;
      lauf.element._hass.states[BETRIEBSART].state = laedt ? "Warmwasser Einmalladung" : "Heizbetrieb";
      lauf.element._ladungAnnahmen = {};
      lauf.gerufen.length = 0;
      lauf.element._bindungen.forEach((bindung) => bindung());
    };
    lauf.druecken = async () => {
      lauf.taste.ausloesen("click");
      await abwarten();
      return lauf.gerufen.filter((r) => r.dienst === "select_option").map((r) => r.daten.option);
    };
    lauf.stand("Standby", false);
    const gewaehlt = await lauf.druecken();
    if (gewaehlt.join() !== "WW-Betrieb") throw new Error(`Start aus Standby wählte ${gewaehlt}`);
    return lauf;
  };

  const spaeter = await starten();
  spaeter.stand("Heizbetrieb", false);
  await spaeter.druecken();
  spaeter.stand("WW-Betrieb", true);
  let wahl = await spaeter.druecken();
  if (wahl.length) throw new Error(`Abbruch einer späteren Ladung stellte auf ${wahl}`);
  faelle.push("spätere Ladung: alter Rückkehrpunkt gilt nicht mehr");

  const verstellt = await starten();
  verstellt.stand("Heizbetrieb", true);
  wahl = await verstellt.druecken();
  if (wahl.length) throw new Error(`Abbruch überschrieb die neue Betriebswahl mit ${wahl}`);
  faelle.push("während der Ladung umgestellt: Betriebswahl bleibt");

  const gescheitert = await starten();
  gescheitert.stand("WW-Betrieb", true);
  const rufen = gescheitert.element._hass.callService;
  gescheitert.element._hass.callService = async () => {
    throw new Error("Zeitüberschreitung");
  };
  const warnen = console.warn;
  console.warn = () => {};
  await gescheitert.druecken();
  console.warn = warnen;
  gescheitert.element._hass.callService = rufen;
  for (let runde = 0; runde < 4; runde++) {
    zeit.zeitLaufenLassen();
    await abwarten();
  }
  if (abschaltungen(gescheitert.gerufen)) throw new Error("nach einem gescheiterten Abbruch wurde nachgesetzt");
  gescheitert.stand("WW-Betrieb", true);
  wahl = await gescheitert.druecken();
  if (wahl.join() !== "Standby") throw new Error(`zweiter Abbruch stellte auf ${wahl || "nichts"} statt Standby`);
  faelle.push("gescheiterter Abbruch: der nächste stellt zurück");

  const fremd = await starten();
  // Die Ladung endet von selbst; der Nutzer heizt und wählt später selbst WW-Betrieb.
  fremd.stand("WW-Betrieb", true);
  fremd.stand("WW-Betrieb", false);
  fremd.stand("Heizbetrieb", false);
  fremd.stand("WW-Betrieb", true);
  wahl = await fremd.druecken();
  if (wahl.length) throw new Error(`Abbruch einer fremden Ladung stellte auf ${wahl}`);
  faelle.push("Ladung vom Gerät: eigene Wahl des Nutzers bleibt");

  const verspaetet = await starten();
  // Eine alte Lesung meldet noch einmal Standby, dann steht die Betriebswahl die ganze Ladung über auf WW.
  verspaetet.stand("Standby", false);
  verspaetet.stand("WW-Betrieb", true);
  wahl = await verspaetet.druecken();
  if (wahl.join() !== "Standby") throw new Error("nach einer alten Lesung fehlte der Rückkehrpunkt");
  faelle.push("alte Lesung nach dem Start: Rückkehrpunkt bleibt");

  const halb = await starten();
  halb.stand("WW-Betrieb", true);
  let versuche = 0;
  const dienst = halb.element._hass.callService;
  halb.element._hass.callService = async (bereich, name, daten) => {
    if (name === "select_option" && ++versuche === 1) throw new Error("Zeitüberschreitung");
    return dienst(bereich, name, daten);
  };
  wahl = await halb.druecken();
  if (wahl.join() !== "Standby") throw new Error("die gescheiterte Betriebswahl wurde nicht wiederholt");
  faelle.push("Betriebswahl scheitert einmal: noch einmal gestellt");

  const verloren = await starten();
  verloren.stand("WW-Betrieb", true);
  let abgeschaltet = 0;
  const weiter = verloren.element._hass.callService;
  verloren.element._hass.callService = async (bereich, name, daten) => {
    if (name === "turn_off" && ++abgeschaltet === 1) throw new Error("Zeitüberschreitung");
    return weiter(bereich, name, daten);
  };
  wahl = await verloren.druecken();
  if (wahl.join() !== "Standby") throw new Error("nach verlorener Antwort wurde nicht zurückgestellt");
  faelle.push("Antwort des Abschaltens verloren: Betriebswahl trotzdem zurück");
}

// --- Abbrechen und gleich neu laden: Das Nachsetzen beendet die neue Ladung nicht ---
{
  const { element, taste, gerufen } = panelBauen({ laedt: true, optionen: ["Standby", "Programm 1", "WW-Betrieb"] });
  element._wahlVorLadung[BETRIEBSWAHL] = "Programm 1";
  taste.ausloesen("click");
  await abwarten();
  // Die Anlage hat abgebrochen; der zweite Druck startet neu, bevor das Nachsetzen prüft.
  element._hass.states[BETRIEBSART].state = "Heizbetrieb";
  element._hass.states[LADEPUMPE].state = "off";
  element._ladungAnnahmen = {};
  element._bindungen.forEach((binden) => binden());
  taste.ausloesen("click");
  await abwarten();
  if (!gerufen.some((r) => r.dienst === "turn_on")) throw new Error("der zweite Druck startete nicht");
  element._hass.states[BETRIEBSART].state = "Warmwasser Einmalladung";
  for (let runde = 0; runde < 4; runde++) {
    zeit.zeitLaufenLassen();
    await abwarten();
  }
  if (abschaltungen(gerufen) !== 1) throw new Error("das Nachsetzen beendete die neue Ladung");
  faelle.push("Abbruch, dann Neustart: neue Ladung läuft weiter");
}

// --- Start aus Standby scheitert: Die Betriebswahl geht zurück ---------------
{
  const { element, taste, gerufen } = panelBauen({
    laedt: false,
    optionen: ["Standby", "Programm 1", "WW-Betrieb"],
    zusatz: { betriebswahl_aus: "^standby", betriebswahl_ww: "^ww" },
  });
  element._hass.states[BETRIEBSWAHL].state = "Standby";
  const dienst = element._hass.callService;
  element._hass.callService = async (bereich, name, daten) => {
    if (name === "turn_on") throw new Error("abgelehnt");
    return dienst(bereich, name, daten);
  };
  const warnen = console.warn;
  console.warn = () => {};
  taste.ausloesen("click");
  await abwarten();
  console.warn = warnen;
  const wahl = gerufen.filter((r) => r.dienst === "select_option").map((r) => r.daten.option);
  if (wahl.join() !== "WW-Betrieb,Standby") throw new Error(`nach gescheitertem Start: ${wahl.join()}`);
  faelle.push("gescheiterter Start aus Standby: Betriebswahl zurück");
}

console.log(JSON.stringify({ faelle }, null, 1));
