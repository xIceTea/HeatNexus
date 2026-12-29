/**
 * Eingaben der Auswertung: Befüllung, Bestand und Datum der letzten Pflege.
 *
 * Aufruf: `node befund-eingabe.mjs <panel.js>`. Geprüft wird, welcher Dienst mit
 * welchen Daten gerufen wird und dass ungültige Eingaben und Abbruch nichts schreiben.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
if (!klasse) throw new Error("Die Oberfläche hat kein Element angemeldet");

const VORRAT = "number.purowin_brennstoffvorrat";
const DATUM = "date.purowin_letzte_hauptreinigung";
const QUITTUNG = "button.purowin_hauptreinigung_erledigt";

function panelBauen() {
  const element = new klasse();
  const gerufen = [];
  element._hass = {
    states: { [DATUM]: { entity_id: DATUM, state: "2026-10-24", attributes: {} } },
    callService: async (bereich, dienst, daten, ziel) => {
      gerufen.push({ bereich, dienst, daten, ziel });
    },
    callWS: async () => ({ anlagen: {} }),
  };
  return { element, gerufen };
}

const BRENNSTOFF = { art: "brennstoff", angaben: { einheit: "Srm", bestand: 15 }, eingabe: { art: "vorrat", entity: VORRAT } };
const BRENNSTOFF_T = { art: "brennstoff", angaben: { einheit: "t" }, eingabe: { art: "vorrat", entity: VORRAT } };
const PFLEGE = { art: "pflege_hauptreinigung", angaben: {}, eingabe: { art: "datum", entity: DATUM, pflege: "hauptreinigung" } };

const MIT_QUITTUNG = { ...PFLEGE, wert: 61, angaben: { rest_h: 900 }, eingabe: { ...PFLEGE.eingabe, zuruecksetzen: QUITTUNG } };
const BEREIT = { [QUITTUNG]: { entity_id: QUITTUNG, state: "unknown", attributes: {} } };

const abwarten = async () => {
  for (let runde = 0; runde < 16; runde++) await Promise.resolve();
};
const taste = (wurzel, text) => wurzel.querySelectorAll("button").find((t) => t.textContent === text);
// Der Tag der letzten Pflege ist eine Zeile mit Wert, keine benannte Taste.
const pflegezeile = (wurzel) => wurzel.querySelectorAll(".bf-zeile").find((z) => z.tagName === "BUTTON");
const felder = (element) => element.shadowRoot.querySelectorAll("input");

/** Das Feld zu einer Beschriftung im offenen Fenster. */
const feldZu = (element, name) =>
  element.shadowRoot.querySelectorAll(".dialog-zahl-zeile").find((z) => z.children[0].textContent === name).children[1];

function oeffnen(befund, beschriftung, states = {}) {
  const { element, gerufen } = panelBauen();
  Object.assign(element._hass.states, states);
  const leiste = document.createElement("div");
  leiste.append(element._befundHaupttaste(befund) || "", element._befundLetzterTag(befund) || "");
  (beschriftung === "Letzter Tag" ? pflegezeile(leiste) : taste(leiste, beschriftung)).ausloesen("click");
  return { element, gerufen, leiste };
}

async function speichern(element) {
  (taste(element.shadowRoot, "Speichern") || taste(element.shadowRoot, "Eintragen")).ausloesen("click");
  await abwarten();
}

/** Der Inhalt des Fensters zu einem Kennwert, in einem Knoten zum Durchsuchen. */
function fenster(element, abschnitt, b) {
  const huelle = document.createElement("div");
  huelle.append(...element._befundDetail({ abschnitt, b, anlageId: "a", ort: "" }));
  return huelle;
}

const faelle = [];

{
  const { element, gerufen } = oeffnen(BRENNSTOFF, "Anpassen");
  felder(element)[0].value = "12";
  await speichern(element);
  const ruf = gerufen[0];
  if (gerufen.length !== 1 || ruf.dienst !== "brennstoff_geliefert") throw new Error(JSON.stringify(gerufen));
  if (JSON.stringify(ruf.daten) !== '{"menge":12}' || ruf.ziel.entity_id !== VORRAT) throw new Error(JSON.stringify(ruf));
  faelle.push("Befüllung ohne Rest: nur die Menge");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF, "Anpassen");
  felder(element)[0].value = "12";
  feldZu(element, "Rest vor der Lieferung").value = "3";
  await speichern(element);
  if (JSON.stringify(gerufen[0].daten) !== '{"menge":12,"rest":3}') throw new Error(JSON.stringify(gerufen));
  faelle.push("Befüllung mit Rest: Menge und Rest");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF, "Anpassen");
  await speichern(element);
  const fehler = element.shadowRoot.querySelector(".befund-fehler");
  if (gerufen.length || !fehler || fehler.hidden) throw new Error("leere Menge wurde geschrieben oder nicht gemeldet");
  faelle.push("Befüllung ohne Menge: kein Aufruf, Hinweis");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF_T, "Anpassen");
  const modus = element.shadowRoot.querySelector(".befund-modus");
  if (!modus.children[0].className.includes("befund-umschalter") || taste(modus.querySelector(".befund-mehr"), "Säcke")) throw new Error("Säcke nicht neben der Menge");
  taste(element.shadowRoot, "Säcke").ausloesen("click");
  element.shadowRoot.querySelector(".befund-saecke-anzahl").value = "3";
  await speichern(element);
  // Drei Säcke zu 15 kg sind 0,045 t; die Anzahl geht für die Lieferliste mit.
  if (JSON.stringify(gerufen[0].daten) !== '{"menge":0.045,"saecke":3}') throw new Error(JSON.stringify(gerufen));
  faelle.push("Befüllung in Säcken: Anzahl mal Gewicht ergibt die Menge in Tonnen");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF_T, "Anpassen");
  taste(element.shadowRoot, "Säcke").ausloesen("click");
  element.shadowRoot.querySelector(".befund-saecke-anzahl").value = "4";
  element.shadowRoot.querySelector(".befund-saecke-gewicht").value = "12.5";
  await speichern(element);
  // Vier Säcke zu 12,5 kg sind 0,05 t.
  if (JSON.stringify(gerufen[0].daten) !== '{"menge":0.05,"saecke":4}') throw new Error(JSON.stringify(gerufen));
  faelle.push("Befüllung in Säcken zu 12,5 kg");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF_T, "Anpassen");
  taste(element.shadowRoot, "Säcke").ausloesen("click");
  const gewicht = element.shadowRoot.querySelector(".befund-saecke-gewicht");
  const eigenesZeile = () => element.shadowRoot.querySelectorAll(".dialog-zahl-zeile").find((z) => z.dataset.gruppe === "saecke_frei");
  if (!eigenesZeile().hidden) throw new Error("eigenes Gewicht sichtbar, ohne gewählt zu sein");
  gewicht.value = "frei";
  gewicht.ausloesen("change");
  if (eigenesZeile().hidden) throw new Error("eigenes Gewicht bleibt verborgen");
  element.shadowRoot.querySelector(".befund-saecke-anzahl").value = "2";
  eigenesZeile().querySelector("input").value = "20";
  await speichern(element);
  if (JSON.stringify(gerufen[0].daten) !== '{"menge":0.04,"saecke":2}') throw new Error(JSON.stringify(gerufen));
  faelle.push("Befüllung in Säcken mit eigenem Gewicht");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF, "Anpassen");
  if (taste(element.shadowRoot, "Säcke")) throw new Error("Säcke bei Raummeter angeboten");
  faelle.push("Befüllung in Raummeter: keine Säcke");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF, "Anpassen");
  felder(element)[0].value = "12";
  feldZu(element, "Preis").value = "600";
  element.shadowRoot.querySelector(".befund-text").value = " Firma A ";
  await speichern(element);
  if (JSON.stringify(gerufen[0].daten) !== '{"menge":12,"preis":600,"notiz":"Firma A"}') throw new Error(JSON.stringify(gerufen));
  faelle.push("Befüllung mit Preis und Notiz");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF, "Anpassen");
  felder(element)[0].value = "4";
  const tag = element.shadowRoot.querySelector(".befund-liefertag");
  if (!tag || tag.value !== tag.max) throw new Error("Liefertag ohne Vorgabe heute");
  tag.value = "2026-10-30";
  await speichern(element);
  if (JSON.stringify(gerufen[0].daten) !== '{"menge":4,"tag":"2026-10-30"}') throw new Error(JSON.stringify(gerufen));
  faelle.push("Befüllung mit älterem Liefertag");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF, "Anpassen");
  felder(element)[0].value = "4";
  const rest = feldZu(element, "Rest vor der Lieferung");
  rest.value = "1";
  const tag = element.shadowRoot.querySelector(".befund-liefertag");
  tag.value = "2026-10-30";
  tag.ausloesen("change");
  // Der Rest ist ein Stand von heute; an einem älteren Liefertag ist er gesperrt und leer.
  if (!rest.disabled || rest.value !== "") throw new Error("Rest bei älterem Liefertag offen");
  await speichern(element);
  if (JSON.stringify(gerufen[0].daten) !== '{"menge":4,"tag":"2026-10-30"}') throw new Error(JSON.stringify(gerufen));
  tag.value = tag.max;
  tag.ausloesen("change");
  if (rest.disabled) throw new Error("Rest bleibt bei heute gesperrt");
  faelle.push("Befüllung mit älterem Liefertag: Rest gesperrt");
}

{
  // Das gesperrte Feld sagt selbst, warum es leer bleibt.
  const { element } = oeffnen(BRENNSTOFF, "Anpassen");
  const rest = feldZu(element, "Rest vor der Lieferung");
  const tag = element.shadowRoot.querySelector(".befund-liefertag");
  tag.value = "2026-10-30";
  tag.ausloesen("change");
  if (rest.placeholder !== "nur am Liefertag") throw new Error(`Platzhalter „${rest.placeholder}“`);
  // Am schmalen Feld kürzt der Browser den Platzhalter; der Tooltip trägt ihn ganz.
  if (rest.title !== rest.placeholder) throw new Error(`Tooltip „${rest.title}“`);
  tag.value = tag.max;
  tag.ausloesen("change");
  if (rest.placeholder) throw new Error("Platzhalter bleibt bei heute stehen");
  faelle.push("Rest gesperrt: Platzhalter nennt den Grund");
}

{
  const { element } = panelBauen();
  const mitRest = { ...BRENNSTOFF, angaben: { einheit: "t", lieferungen: [{ tag: "2026-11-18", menge: 2, rest: 1, id: 5 }] } };
  taste(element._befundLieferungen(mitRest), "Bearbeiten").ausloesen("click");
  if (!element.shadowRoot.querySelector(".befund-liefertag").disabled) throw new Error("Liefertag mit Rest änderbar");
  faelle.push("Lieferung mit Rest: Liefertag fest");
}

const LIEFERUNGEN = {
  ...BRENNSTOFF,
  angaben: {
    einheit: "t",
    // Neueste zuerst, wie der Befund sie liefert.
    lieferungen: [
      { tag: "2026-11-18", menge: 2, preis: 640, id: 4 },
      { tag: "2026-11-01", menge: 3, id: 2 },
    ],
    kosten: { 2026: { preis: 640, menge: 2, je_einheit: 320 } },
  },
};

{
  const { element, gerufen } = panelBauen();
  const block = element._befundLieferungen(LIEFERUNGEN);
  if (!block) throw new Error("keine Lieferliste");
  // Erste Zeile ist die neueste Lieferung; sie trägt die Kennung 4.
  taste(block, "Bearbeiten").ausloesen("click");
  const preisFeld = felder(element)[1];
  if (preisFeld.value !== "640") throw new Error(`Vorgabe Preis ${preisFeld.value}`);
  preisFeld.value = "700";
  await speichern(element);
  const ruf = gerufen[0];
  if (gerufen.length !== 1 || ruf.dienst !== "brennstoff_lieferung_aendern") throw new Error(JSON.stringify(gerufen));
  if (JSON.stringify(ruf.daten) !== '{"lieferung":4,"menge":2,"preis":700,"notiz":""}') throw new Error(JSON.stringify(ruf));
  faelle.push("Lieferung bearbeiten: Kennung und neue Werte");
}

{
  const { element, gerufen } = panelBauen();
  taste(element._befundLieferungen(LIEFERUNGEN), "Bearbeiten").ausloesen("click");
  const tag = element.shadowRoot.querySelector(".befund-liefertag");
  if (tag.value !== "2026-11-18") throw new Error(`Vorgabe Liefertag ${tag.value}`);
  tag.value = "2026-11-10";
  await speichern(element);
  if (gerufen[0].daten.tag !== "2026-11-10") throw new Error(JSON.stringify(gerufen));
  faelle.push("Lieferung bearbeiten: Liefertag änderbar");
}

{
  const { element, gerufen } = panelBauen();
  taste(element._befundLieferungen(LIEFERUNGEN), "Bearbeiten").ausloesen("click");
  felder(element)[1].value = "";
  await speichern(element);
  // Ein geleertes Preisfeld geht als `null` mit; der Dienst entfernt damit den Preis.
  if (gerufen[0].daten.preis !== null) throw new Error(JSON.stringify(gerufen));
  faelle.push("Lieferung bearbeiten: geleerter Preis entfernt ihn");
}

{
  const { element, gerufen } = panelBauen();
  taste(element._befundLieferungen(LIEFERUNGEN), "Bearbeiten").ausloesen("click");
  // So meldet der Browser „420 €“: leerer Text und `badInput`.
  felder(element)[1].value = "";
  felder(element)[1].validity = { badInput: true };
  await speichern(element);
  if (gerufen.length) throw new Error(JSON.stringify(gerufen));
  if (element.shadowRoot.querySelector(".befund-fehler").hidden) throw new Error("ohne Fehlerzeile");
  faelle.push("Lieferung bearbeiten: unlesbarer Preis entfernt ihn nicht");
}

{
  const { element } = panelBauen();
  const viele = Array.from({ length: 7 }, (_, i) => ({ tag: `2026-0${i + 1}-01`, menge: 1, id: i + 1 })).reverse();
  const block = element._befundLieferungen({ ...LIEFERUNGEN, angaben: { einheit: "t", lieferungen: viele } });
  const klappe = block.querySelector(".befund-aeltere");
  const offen = block.querySelectorAll(".befund-lieferzeile").length - klappe.querySelectorAll(".befund-lieferzeile").length;
  if (offen !== 5 || !klappe.textContent.includes("2 ältere")) throw new Error(`${offen} offen, ${klappe.textContent}`);
  faelle.push("Lange Liste: fünf offen, ältere eingeklappt");
}

{
  const { element, gerufen } = panelBauen();
  const block = element._befundLieferungen(LIEFERUNGEN);
  const zeilen = block.querySelectorAll(".befund-lieferzeile");
  taste(zeilen[1], "Löschen").ausloesen("click");
  await abwarten();
  taste(element.shadowRoot, "Löschen").ausloesen("click");
  await abwarten();
  const ruf = gerufen[0];
  if (gerufen.length !== 1 || ruf.dienst !== "brennstoff_lieferung_loeschen" || ruf.daten.lieferung !== 2) throw new Error(JSON.stringify(gerufen));
  faelle.push("Lieferung löschen: erst Rückfrage, dann Kennung");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF, "Anpassen");
  taste(element.shadowRoot, "Im Lager").ausloesen("click");
  const vorrat = feldZu(element, "Vorrat");
  if (vorrat.value !== "15") throw new Error(`Vorgabe ${vorrat.value} statt des gerechneten Vorrats`);
  vorrat.value = "7.5";
  await speichern(element);
  const ruf = gerufen[0];
  if (gerufen.length !== 1 || ruf.bereich !== "number" || ruf.daten.entity_id !== VORRAT || ruf.daten.value !== 7.5) {
    throw new Error(JSON.stringify(gerufen));
  }
  faelle.push("Bestand: Vorgabe gerechnet, Zahl auf den Vorrat");
}

for (const [eingabe, erwartet] of [[null, 4.764], ["4.735", 4.735]]) {
  const { element, gerufen } = oeffnen({ ...BRENNSTOFF_T, angaben: { einheit: "t", bestand: 4.764 } }, "Anpassen");
  taste(element.shadowRoot, "Im Lager").ausloesen("click");
  const vorrat = feldZu(element, "Vorrat");
  if (vorrat.value !== "4.8") throw new Error(`Vorgabe ${vorrat.value} statt einer Nachkommastelle`);
  if (eingabe !== null) vorrat.value = eingabe;
  await speichern(element);
  if (gerufen.length !== 1 || gerufen[0].daten.value !== erwartet) throw new Error(JSON.stringify(gerufen));
  faelle.push(`Bestand: eine Stelle als Vorgabe, gespeichert ${erwartet}`);
}

{
  const { element, gerufen } = oeffnen(MIT_QUITTUNG, "Letzter Tag", BEREIT);
  felder(element)[0].value = "2026-09-15";
  await speichern(element);
  const ruf = gerufen[0];
  if (gerufen.length !== 1 || ruf.bereich !== "date" || ruf.daten.entity_id !== DATUM || ruf.daten.date !== "2026-09-15") {
    throw new Error(JSON.stringify(gerufen));
  }
  faelle.push("Datum: ein weiterer Tag lässt den eingetragenen stehen");
}

{
  const { element, gerufen } = oeffnen(MIT_QUITTUNG, "Letzter Tag", BEREIT);
  taste(element.shadowRoot, "Ändern").ausloesen("click");
  if (element.shadowRoot.querySelector(".dialog-text").textContent !== "Der neue Tag ersetzt den 24.10.2026.") throw new Error("Hinweis fehlt");
  const feld = felder(element)[1];
  if (feld.value !== "2026-10-24") throw new Error(`Vorgabe ${feld.value}`);
  feld.value = "2026-11-01";
  await speichern(element);
  const ruf = gerufen[0];
  if (gerufen.length !== 1 || ruf.dienst !== "pflege_erledigung_aendern" || ruf.ziel.entity_id !== DATUM) throw new Error(JSON.stringify(gerufen));
  if (JSON.stringify(ruf.daten) !== '{"tag":"2026-10-24","neuer_tag":"2026-11-01"}') throw new Error(JSON.stringify(ruf));
  faelle.push("Datum: der richtige Tag ersetzt den eingetragenen");
}

{
  const leer = { ...BEREIT, [DATUM]: { entity_id: DATUM, state: "unknown", attributes: {} } };
  const verdampfer = { art: "arbeitszahl", angaben: {}, eingabe: { art: "datum", entity: DATUM, pflege: "verdampfer" } };
  for (const [befund, states] of [[MIT_QUITTUNG, leer], [verdampfer, {}]]) {
    const { element, gerufen } = oeffnen(befund, "Letzter Tag", states);
    felder(element)[0].value = "2026-11-01";
    await speichern(element);
    const ruf = gerufen[0];
    if (gerufen.length !== 1 || ruf.bereich !== "date" || ruf.daten.entity_id !== DATUM || ruf.daten.date !== "2026-11-01") {
      throw new Error(JSON.stringify(gerufen));
    }
  }
  faelle.push("Datum: ohne Eintrag und am Verdampfer auf die Datumsentität");
}

{
  const { element, gerufen } = oeffnen(MIT_QUITTUNG, "Letzter Tag", BEREIT);
  felder(element)[0].value = "2999-01-01";
  await speichern(element);
  if (gerufen.length) throw new Error("ein Tag in der Zukunft wurde geschrieben");
  faelle.push("Datum in der Zukunft: kein Aufruf");
}

{
  const { element, gerufen } = oeffnen(BRENNSTOFF, "Anpassen");
  taste(element.shadowRoot, "Im Lager").ausloesen("click");
  taste(element.shadowRoot, "Abbrechen").ausloesen("click");
  await abwarten();
  if (gerufen.length || element.shadowRoot.querySelector(".schleier")) throw new Error("Abbruch schrieb oder blieb offen");
  faelle.push("Abbruch: kein Aufruf");
}

{
  const { element } = panelBauen();
  if (element._befundHaupttaste({ art: "laufzeit", angaben: {}, wert: 1 }) !== null) throw new Error("Karte ohne Eingabe zeigt Tasten");
  faelle.push("ohne Eingabe: keine Tasten");
}

{
  const { element } = panelBauen();
  const abschnitt = { art: "pflege", kennung: "k", titel: "PuroWIN" };
  const kaminkehrer = (erledigt) => ({
    art: "pflege_kaminkehrer",
    status: "unauffaellig",
    stufe: "belastbar",
    angaben: { ereignis: true, erledigt },
  });
  const einsatz = kaminkehrer([{ tag: "2026-11-20", quelle: "sprung" }]);
  const mit = fenster(element, abschnitt, einsatz);
  if (!mit.textContent.includes("20.11.2026") || !mit.textContent.includes("automatisch")) throw new Error(mit.textContent);
  const kachel = element._befundKachel({ abschnitt, b: einsatz, anlageId: "a" });
  if (kachel.querySelector(".leer") || kachel.querySelector(".befund-kachelzahl").textContent !== "20.11.2026") throw new Error(kachel.textContent);
  // Ohne Einsatz bleibt eine kleine gestrichelte Kachel; den ganzen Satz nennt das Fenster.
  const leereKachel = element._befundKachel({ abschnitt, b: kaminkehrer([]), anlageId: "a" });
  if (!leereKachel.querySelector(".leer") || !leereKachel.textContent.includes("Noch kein Einsatz")) throw new Error(leereKachel.textContent);
  const leer = fenster(element, abschnitt, kaminkehrer([]));
  if (!leer.textContent.includes("Noch kein Kaminkehrer-Einsatz.")) throw new Error(leer.textContent);
  const beisatz = element._befundBeisatz(einsatz);
  if (beisatz !== "zuletzt am 20.11.2026") throw new Error(beisatz);
  faelle.push("Kaminkehrer: Kachel mit dem letzten Einsatz, ohne Einsatz gestrichelt");
}

{
  // Auch ohne Ergebnis trägt das Fenster die Listen; sonst gingen Bearbeiten und Löschen verloren.
  const { element } = panelBauen();
  const abschnitt = { art: "pflege", kennung: "k", titel: "PuroWIN", befunde: [] };
  const brennstoff = { ...LIEFERUNGEN, art: "brennstoff", status: "sammelt", stufe: "sammelt", wert: null };
  const pflege = {
    art: "pflege_reinigung",
    status: "unauffaellig",
    stufe: "vorlaeufig",
    wert: null,
    angaben: { ueber_jahr: true, rest_h: 900, erledigt: [{ tag: "2026-10-02", quelle: "taste" }] },
  };
  const kachel = element._befundKachel({ abschnitt, b: pflege, anlageId: "a" });
  if (kachel.querySelector(".leer") || kachel.querySelector(".befund-kachelzahl").textContent !== "über 1 Jahr") throw new Error(kachel.textContent);
  const karte = fenster(element, abschnitt, pflege);
  if (!karte.querySelector(".befund-erledigt") || !karte.textContent.includes("Fällig in mehr als einem Jahr.")) throw new Error(karte.textContent);
  const lager = element._befundKachel({ abschnitt, b: brennstoff, anlageId: "a" });
  if (!lager.querySelector(".leer")) throw new Error("Lager ohne Vorrat zeigt eine Zahl");
  if (!fenster(element, abschnitt, brennstoff).querySelector(".befund-lieferungen")) throw new Error("Lieferliste fehlt");
  faelle.push("Ohne Ergebnis, aber mit Liste: das Fenster trägt Grund und Liste");
}

{
  // Die Ascheaustragung läuft von selbst: kg statt Stunden, keine Frist und nie „die nächste Pflege“ im Blick.
  const { element } = panelBauen();
  const abschnitt = { art: "pflege", kennung: "k", titel: "BioWIN", befunde: [] };
  const austragung = (wert, angaben) => ({ art: "pflege_ascheaustragung", status: "unauffaellig", stufe: "belastbar", wert, angaben: { rest_kg: 12, kg_je_tag: 20, zuletzt: "2026-10-02", ...angaben } });
  const zahl = (b) => element._befundKachel({ abschnitt, b, anlageId: "a" }).querySelector(".befund-kachelzahl").textContent;
  const texte = [zahl(austragung(0, { datum: "2026-10-04" })), zahl(austragung(null, { gesperrt: true })), zahl(austragung(null, { ruht: true }))];
  if (texte.join("|") !== "heute|gesperrt|Rest 12\u202fkg") throw new Error(texte.join("|"));
  const text = fenster(element, abschnitt, austragung(null, { gesperrt: true })).textContent;
  if (!text.includes("Im Notbetrieb") || !text.includes("12\u202fkg") || text.includes("12\u202fh")) throw new Error(text);
  const wartung = { art: "pflege_wartung", status: "unauffaellig", stufe: "belastbar", wert: 90, angaben: { rest_h: 900, datum: "2027-01-01", zuletzt: "2026-01-01" } };
  const ohneTermin = (angaben) => fenster(element, abschnitt, { ...wartung, wert: null, angaben: { rest_h: 0, zuletzt: "2026-01-01", ...angaben } }).textContent;
  if (!ohneTermin({ abgestellt: true }).includes("Wartungsmeldung ausgeschaltet")) throw new Error("abgestellt ohne Grund");
  if (!ohneTermin({ quittiert: true }).includes("noch nicht zurückgesetzt")) throw new Error("quittiert ohne Grund");
  const stellen = [austragung(1, { datum: "2026-10-05" }), wartung].map((b) => ({ abschnitt, b, anlageId: "a", gruppe: "a|pflege" }));
  const vorgabe = element._imBlickVorgabe(stellen);
  if (vorgabe.length !== 1 || !vorgabe[0].includes("pflege_wartung")) throw new Error(JSON.stringify(vorgabe));
  faelle.push("Ascheaustragung in kg ohne Frist, Wartung ohne Termin mit Grund");
}

{
  // Ohne eingetragenen Vorrat steht keine leere Kachel in der Übersicht; „+ Wert“ bietet sie weiter an.
  const { element } = panelBauen();
  const abschnitt = { art: "brennstoff", kennung: "k", titel: "BioWIN", befunde: [] };
  const stelle = (b) => ({ abschnitt, b: { art: "brennstoff", ...b }, anlageId: "a", gruppe: "a|brennstoff" });
  const ohne = element._imBlickVorgabe([stelle({ status: "braucht_daten", grund: "vorrat", wert: null, angaben: {} })]);
  const mit = element._imBlickVorgabe([stelle({ status: "unauffaellig", stufe: "belastbar", wert: 40, angaben: { bestand: 3 } })]);
  if (ohne.length !== 0 || mit.length !== 1) throw new Error(JSON.stringify([ohne, mit]));
  faelle.push("Im Blick: Vorrat erst, wenn einer eingetragen ist");
}

{
  // Vor der ersten Befüllung kennt die Karte die Lagereinheit trotzdem; Säcke gehen auch dann.
  const { element } = oeffnen({ art: "brennstoff", grund: "vorrat", angaben: { einheit: "t" }, eingabe: { art: "vorrat", entity: VORRAT } }, "Lieferung eintragen");
  if (!taste(element.shadowRoot, "Säcke")) throw new Error("keine Säcke vor der ersten Befüllung");
  faelle.push("Erste Befüllung: Säcke ohne bekannten Vorrat");
}

{
  const { element, gerufen } = panelBauen();
  const b = {
    art: "pflege_hauptreinigung",
    angaben: { erledigt: [{ tag: "2026-10-02", quelle: "sprung" }] },
    eingabe: { art: "datum", entity: DATUM, pflege: "hauptreinigung" },
  };
  taste(element._befundErledigt(b), "Löschen").ausloesen("click");
  await abwarten();
  taste(element.shadowRoot, "Löschen").ausloesen("click");
  await abwarten();
  const ruf = gerufen[0];
  if (!ruf || ruf.dienst !== "pflege_erledigung_loeschen" || ruf.daten.tag !== "2026-10-02" || ruf.ziel.entity_id !== DATUM) {
    throw new Error(JSON.stringify(gerufen));
  }
  // Ohne Pflegedatum (Kaminkehrer) gibt es nichts zu löschen.
  const ohne = element._befundErledigt({ ...b, eingabe: null });
  if (taste(ohne, "Löschen")) throw new Error("Löschen ohne Pflegedatum");
  faelle.push("Erledigung löschen: Rückfrage, dann Tag an das Pflegedatum");
}

const dialogtext = (element) => element.shadowRoot.querySelector(".dialog").textContent;
// Der Umschalter und die Felder sagen schon, was gefragt ist.
const frageVerborgen = (element) => element.shadowRoot.querySelector(".dialog-text").hidden === true;
const titel = (element) => element.shadowRoot.querySelector(".dialog-titel").textContent;
const danach = (element) => element.shadowRoot.querySelectorAll(".befund-danach").filter((z) => !z.parentNode.hidden).map((z) => z.children[1].textContent).join("|");

{
  // Ein Fenster für beide Fälle; „Vorrat danach“ rechnet wie der Server: Rest, sonst gerechneter Vorrat, plus Menge.
  const { element } = oeffnen(BRENNSTOFF, "Anpassen");
  const dialog = element.shadowRoot.querySelector(".dialog");
  if (titel(element) !== "Vorrat anpassen" || !frageVerborgen(element)) throw new Error(dialogtext(element));
  if (danach(element) !== "–") throw new Error(`ohne Menge: ${danach(element)}`);
  feldZu(element, "Menge").value = "5";
  dialog.ausloesen("input");
  if (danach(element) !== "20\u202fSrm") throw new Error(danach(element));
  feldZu(element, "Rest vor der Lieferung").value = "3";
  dialog.ausloesen("input");
  if (danach(element) !== "8\u202fSrm") throw new Error(danach(element));
  taste(element.shadowRoot, "Im Lager").ausloesen("click");
  if (!frageVerborgen(element) || danach(element) !== "15\u202fSrm") throw new Error(danach(element));
  const klappe = element.shadowRoot.querySelector(".befund-mehr");
  if (klappe.open || !klappe.textContent.includes("Preis")) throw new Error("weitere Angaben nicht eingeklappt");
  faelle.push("Vorrat anpassen: Umschalter und Vorrat danach");
}

{
  // Der Verbrauch in Prozent: Minus und Plus, der Vorrat danach rechnet seit der letzten Befüllung.
  const b = structuredClone(BRENNSTOFF);
  b.angaben.anpassung = { prozent: 25, gebucht: 20, verbraucht: 4 };
  b.angaben.je_tag = 0.5;
  const { element, gerufen } = oeffnen(b, "Anpassen");
  taste(element.shadowRoot, "Verbrauch").ausloesen("click");
  if (danach(element) !== "0,50\u202fSrm|15\u202fSrm") throw new Error(danach(element));
  const huelle = element.shadowRoot.querySelector(".zahl-feld");
  const feld = huelle.querySelector("input");
  feld.value = "45";
  huelle.querySelectorAll(".zahl-taste")[1].ausloesen("click");
  element.shadowRoot.querySelector(".dialog").ausloesen("input");
  if (feld.value !== "50" || danach(element) !== "0,60\u202fSrm|14\u202fSrm") throw new Error(`${feld.value} ${danach(element)}`);
  taste(element.shadowRoot, "Speichern").ausloesen("click");
  await abwarten();
  if (gerufen.length !== 1 || gerufen[0].dienst !== "brennstoff_verbrauch_anpassen" || gerufen[0].daten.prozent !== 50) throw new Error(JSON.stringify(gerufen));
  faelle.push("Vorrat anpassen: Verbrauch in Prozent");
}

{
  // Der Kessel zählt: nach Bestätigung genau ein Druck, auch bei Doppelklick; das Datum trägt der Server ein.
  const { element, gerufen } = oeffnen(MIT_QUITTUNG, "Erledigt", BEREIT);
  if (titel(element) !== "Zähler zurücksetzen?" || danach(element) !== "in 61 Tagen") throw new Error(dialogtext(element));
  if (taste(element.shadowRoot, "Reststunden") || felder(element).length) throw new Error("Umschalter oder Feld beim Zähler am Kessel");
  if (gerufen.length) throw new Error("geschrieben vor der Bestätigung");
  const ja = taste(element.shadowRoot, "Zurücksetzen");
  ja.ausloesen("click");
  ja.ausloesen("click");
  await abwarten();
  ja.ausloesen("click");
  await abwarten();
  if (gerufen.length !== 1 || gerufen[0].bereich !== "button" || gerufen[0].dienst !== "press" || gerufen[0].daten.entity_id !== QUITTUNG) {
    throw new Error(JSON.stringify(gerufen));
  }
  if (element.shadowRoot.querySelector(".schleier")) throw new Error("Fenster bleibt offen");
  faelle.push("Zähler zurücksetzen: ein Druck auf die Taste der Steuerung");
}

{
  // Ohne Taste führt der Kessel eine Auswahl Nein/Ja; bestätigt wird mit ihrem zweiten Eintrag.
  const wahl = "select.biowin_reinigung_bestaetigen";
  const befund = { ...MIT_QUITTUNG, eingabe: { ...MIT_QUITTUNG.eingabe, zuruecksetzen: wahl } };
  const { element, gerufen } = oeffnen(befund, "Erledigt", { [wahl]: { entity_id: wahl, state: "No", attributes: { options: ["No", "Yes"] } } });
  taste(element.shadowRoot, "Zurücksetzen").ausloesen("click");
  await abwarten();
  const [ruf] = gerufen;
  if (gerufen.length !== 1 || ruf.bereich !== "select" || ruf.dienst !== "select_option" || ruf.daten.entity_id !== wahl || ruf.daten.option !== "Yes") {
    throw new Error(JSON.stringify(gerufen));
  }
  faelle.push("Zähler zurücksetzen: Auswahl Nein/Ja der Steuerung");
}

{
  const { element, gerufen } = oeffnen(MIT_QUITTUNG, "Erledigt", BEREIT);
  taste(element.shadowRoot, "Abbrechen").ausloesen("click");
  await abwarten();
  if (gerufen.length) throw new Error(JSON.stringify(gerufen));
  faelle.push("Zähler zurücksetzen: Abbruch schreibt nichts");
}

{
  // Fällt die Steuerung bei offenem Fenster aus, geht nichts hinaus.
  const { element, gerufen } = oeffnen(MIT_QUITTUNG, "Erledigt", BEREIT);
  element._hass.states = { ...element._hass.states, [QUITTUNG]: { state: "unavailable", attributes: {} } };
  taste(element.shadowRoot, "Zurücksetzen").ausloesen("click");
  await abwarten();
  if (gerufen.length || element.shadowRoot.querySelector(".befund-fehler").hidden) throw new Error(JSON.stringify(gerufen));
  faelle.push("Zähler zurücksetzen: Steuerung weg, kein Aufruf");
}

{
  // Ohne Taste oder mit einer nicht verfügbaren bleibt die Eingabe des Datums.
  for (const [b, states] of [[MIT_QUITTUNG, {}], [MIT_QUITTUNG, { [QUITTUNG]: { state: "unavailable", attributes: {} } }], [{ ...PFLEGE, angaben: { rest_h: 900 } }, BEREIT]]) {
    const { element, gerufen } = oeffnen(b, "Erledigt", states);
    if (taste(element.shadowRoot, "Zurücksetzen")) throw new Error("Zurücksetzen ohne Taste angeboten");
    if (!dialogtext(element).includes("Bitte setze auch den Zähler am Kessel zurück.")) throw new Error(dialogtext(element));
    await speichern(element);
    if (gerufen.length !== 1 || gerufen[0].bereich !== "date" || gerufen[0].daten.entity_id !== DATUM) throw new Error(JSON.stringify(gerufen));
  }
  faelle.push("Ohne Taste der Steuerung: nur das Datum");
}

{
  // Nach dem Zurücksetzen sagt die Taste, dass der neue Stand geholt wird, bis der Kessel ihn meldet.
  const { element } = panelBauen();
  Object.assign(element._hass.states, BEREIT);
  let stand = MIT_QUITTUNG;
  const laden = () => ({ anlagen: { a: { lage: {}, abschnitte: [{ art: "pflege", kennung: "k", titel: "PuroWIN", befunde: [stand] }] } } });
  let geladen = 0;
  element._hass.callWS = async () => (geladen++, laden());
  const kachel = () => element._befundKachel({ abschnitt: { art: "pflege", kennung: "k", titel: "PuroWIN" }, b: { status: "unauffaellig", stufe: "belastbar", ...stand }, anlageId: "a" });
  const alt = element.shadowRoot.appendChild(kachel()).querySelector(".kachel-fuss");
  alt.ausloesen("click");
  taste(element.shadowRoot, "Zurücksetzen").ausloesen("click");
  await abwarten();
  if (alt.textContent !== "wird aktualisiert …" || !alt.disabled) throw new Error(`Taste nach dem Zurücksetzen: ${alt.textContent}`);
  // Auch eine neu gebaute Kachel zeigt den laufenden Vorgang.
  if (kachel().querySelector(".kachel-fuss").textContent !== "wird aktualisiert …") throw new Error("Vorgang geht beim Neubau verloren");
  if (!geladen) throw new Error("kein neuer Stand geholt");
  stand = { ...MIT_QUITTUNG, angaben: { rest_h: 1500 } };
  element._befundLaden();
  await abwarten();
  if (alt.textContent !== "aktualisiert ✓") throw new Error(`Taste nach dem neuen Stand: ${alt.textContent}`);
  // Home Assistant hängt das Panel aus, bevor die Bestätigung abläuft: danach ist die Taste wieder frei.
  element.disconnectedCallback();
  const danach = kachel().querySelector(".kachel-fuss");
  if (danach.disabled || danach.textContent !== "Erledigt") throw new Error(`Taste nach dem Wiedereinhängen: ${danach.textContent}`);
  faelle.push("Zähler zurücksetzen: Taste zeigt das Holen des neuen Stands");
}

{
  // Eine langsame Steuerung: Bis sie annimmt, sagt die Bestätigung, was geschieht; nach einer Ablehnung geht es erneut.
  const { element } = oeffnen(MIT_QUITTUNG, "Erledigt", BEREIT);
  let ablehnen;
  element._hass.callService = () => new Promise((_, nein) => (ablehnen = nein));
  const ja = taste(element.shadowRoot, "Zurücksetzen");
  ja.ausloesen("click");
  await abwarten();
  if (ja.textContent !== "wird übertragen …" || !ja.disabled) throw new Error(ja.textContent);
  ablehnen(new Error("abgelehnt"));
  await abwarten();
  if (ja.textContent !== "Zurücksetzen" || ja.disabled || element._vorgaenge.size) throw new Error("nach der Ablehnung nicht wieder bereit");
  faelle.push("Zähler zurücksetzen: Übertragung und Ablehnung sichtbar");
}

const ZAEHLT = {
  art: "pflege_reinigung",
  wert: 20,
  angaben: { laufzeit: true, rest_h: 120, zuletzt: "2026-10-01", verlauf_ab: "2026-11-01" },
  eingabe: { art: "datum", entity: DATUM, pflege: "reinigung", rest: "number.rest", erledigt: "button.erledigt" },
};
const REST = { "number.rest": { state: "120", attributes: {} } };

{
  // HeatNexus zählt: heute drückt die Taste, ein früherer Tag geht an das Datum, Reststunden an die Zahl.
  const heute = oeffnen(ZAEHLT, "Erledigt", REST);
  if (!dialogtext(heute.element).includes("Der Zähler startet dann neu.")) throw new Error(dialogtext(heute.element));
  await speichern(heute.element);
  if (heute.gerufen.length !== 1 || heute.gerufen[0].daten.entity_id !== "button.erledigt") throw new Error(JSON.stringify(heute.gerufen));

  const frueher = oeffnen(ZAEHLT, "Erledigt", REST);
  const dialog = frueher.element.shadowRoot.querySelector(".dialog");
  feldZu(frueher.element, "Datum").value = "2026-10-20";
  dialog.ausloesen("input");
  if (!dialogtext(frueher.element).includes("Die Reststunden bleiben unverändert.")) throw new Error(dialogtext(frueher.element));
  feldZu(frueher.element, "Datum").value = "2026-11-02";
  dialog.ausloesen("input");
  if (!dialogtext(frueher.element).includes("Der Zähler startet dann neu.")) throw new Error(dialogtext(frueher.element));
  await speichern(frueher.element);
  if (frueher.gerufen.length !== 1 || frueher.gerufen[0].bereich !== "date" || frueher.gerufen[0].daten.date !== "2026-11-02") throw new Error(JSON.stringify(frueher.gerufen));

  const rest = oeffnen(ZAEHLT, "Erledigt", REST);
  taste(rest.element.shadowRoot, "Reststunden").ausloesen("click");
  if (feldZu(rest.element, "Noch").value !== "120") throw new Error("Rest ohne Vorgabe");
  feldZu(rest.element, "Noch").value = "80";
  await speichern(rest.element);
  if (rest.gerufen.length !== 1 || rest.gerufen[0].bereich !== "number" || rest.gerufen[0].daten.value !== 80) throw new Error(JSON.stringify(rest.gerufen));
  faelle.push("HeatNexus zählt: Erledigt und Reststunden");

  const ohneTaste = oeffnen({ ...ZAEHLT, eingabe: { ...ZAEHLT.eingabe, erledigt: null } }, "Erledigt", REST);
  await speichern(ohneTaste.element);
  if (ohneTaste.gerufen.length !== 1 || ohneTaste.gerufen[0].bereich !== "date") throw new Error(JSON.stringify(ohneTaste.gerufen));
  faelle.push("Erledigt ohne Taste: heute geht an das Datum");
}

{
  // Der Fuß steht nur, wo sich etwas tun lässt; im Modus Anordnung bleibt die Kachel ohne ihn.
  const { element } = panelBauen();
  const abschnitt = { art: "pflege", kennung: "k", titel: "PuroWIN" };
  const fuss = (b, wahl) => {
    const taste = element._befundKachel({ abschnitt, b: { status: "unauffaellig", stufe: "belastbar", ...b }, anlageId: "a" }, null, wahl).querySelector(".kachel-fuss");
    return taste && taste.textContent;
  };
  const abgas = { art: "abgas", wert: 3, angaben: {}, eingabe: { art: "datum", entity: DATUM, pflege: "hauptreinigung" } };
  const texte = [fuss({ ...BRENNSTOFF, wert: 40 }), fuss(ZAEHLT), fuss(abgas), fuss({ art: "laufzeit", wert: 2, angaben: {} }), fuss(ZAEHLT, { spurTasten: false })];
  if (JSON.stringify(texte) !== '["Anpassen","Erledigt",null,null,null]') throw new Error(JSON.stringify(texte));
  // Am Messwert mit Reinigungsdatum bleibt das Nachtragen im Fenster.
  if (element._befundLetzterTag(abgas).textContent !== "Letzte Reinigung24.10.2026") throw new Error("Datum nachtragen fehlt");
  faelle.push("Fuß der Kachel: Anpassen, Erledigt oder nichts");
}

{
  // Die Pflegekarte nennt den letzten Tag nur ohne Liste; die Herkunft heißt automatisch oder von Hand.
  const { element } = panelBauen();
  const abschnitt = { art: "pflege", kennung: "k", titel: "PuroWIN" };
  const pflege = (erledigt) => ({
    art: "pflege_reinigung",
    status: "unauffaellig",
    stufe: "belastbar",
    wert: 30,
    angaben: { zuletzt: "2026-09-18", rest_h: 100, erledigt },
  });
  const mit = fenster(element, abschnitt, pflege([
    { tag: "2026-09-18", quelle: "sprung" },
    { tag: "2026-06-01", quelle: "statistik" },
    { tag: "2026-03-01", quelle: "taste" },
    { tag: "2026-01-02", quelle: "nachgetragen" },
    { tag: "2025-10-01", quelle: "uebernommen" },
  ]));
  if (mit.textContent.split("Zuletzt erledigt").length !== 2) throw new Error("„Zuletzt erledigt“ doppelt");
  if (!mit.querySelector(".bf-klappe").textContent.startsWith("Zuletzt erledigt18.09.2026")) throw new Error(mit.textContent);
  const herkunft = mit.querySelectorAll(".befund-erledigt-zeile").map((zeile) => zeile.children[1].textContent);
  if (herkunft.join() !== "automatisch,automatisch,von Hand,von Hand,von Hand") throw new Error(herkunft.join());
  const ohne = fenster(element, abschnitt, pflege([]));
  if (!ohne.textContent.includes("Zuletzt erledigt")) throw new Error("ohne Liste fehlt der letzte Tag");
  faelle.push("Pflege: „Zuletzt erledigt“ trägt die Liste, Herkunft automatisch oder von Hand");
}

{
  // Ohne Einheit endet der Wert mit der Zahl, ohne Leerzeichen dahinter.
  const { element } = panelBauen();
  const werte = (einheit) =>
    element._befundVergleichszeilen({ art: "brennstoff", angaben: { einheit, bestand: 15, je_tag: 0.25 } }).map(([, wert]) => wert);
  const ohne = werte("");
  if (!ohne.length || ohne.some((w) => /\s$/.test(w))) throw new Error(JSON.stringify(ohne));
  if (!werte("t").every((w) => w.endsWith("\u202ft"))) throw new Error(JSON.stringify(werte("t")));
  faelle.push("Vorrat ohne Einheit: kein Leerzeichen am Ende");
}

{
  // Zahlenschlüssel ordnet JavaScript aufsteigend; die Kosten stehen wie die Lieferungen neueste zuerst.
  const { element } = panelBauen();
  const kosten = { 2025: { preis: 900, menge: 3, je_einheit: 300 }, 2026: { preis: 640, menge: 2, je_einheit: 320 } };
  const block = element._befundLieferungen({ ...LIEFERUNGEN, angaben: { ...LIEFERUNGEN.angaben, kosten } });
  const summe = block.querySelectorAll(".befund-vergleich").at(-1);
  const jahre = summe.children.filter((_, n) => n % 2 === 0).map((zelle) => zelle.textContent);
  if (jahre.join() !== "2026,2025") throw new Error(jahre.join());
  faelle.push("Kosten: Jahre neueste zuerst");
}

{
  // Die Rechenweise der Vorschau steht als leiser Satz unter der Tabelle, nicht als Wert in ihr.
  const { element } = panelBauen();
  const abschnitt = { art: "pflege", kennung: "k", titel: "PuroWIN" };
  const karte = (art, vorjahr) =>
    fenster(element, abschnitt, {
      art,
      status: "unauffaellig",
      stufe: "belastbar",
      wert: 30,
      angaben: { einheit: "t", bestand: 3, je_tag: 0.02, rest_h: 100, vorjahr, datum: "2026-12-20" },
    });
  const saetze = [["brennstoff", false], ["brennstoff", true], ["pflege_reinigung", true]].map(([art, vorjahr]) => {
    const k = karte(art, vorjahr);
    const tabelle = k.querySelector(".befund-vergleich");
    if (tabelle.textContent.includes("Vorschau")) throw new Error(`Vorschau in der Tabelle: ${tabelle.textContent}`);
    const danach = tabelle.parentNode.children[tabelle.parentNode.children.indexOf(tabelle) + 1];
    if (!danach.classList.contains("befund-leise")) throw new Error("kein leiser Satz unter der Tabelle");
    return danach.textContent;
  });
  const erwartet = [
    "Die Vorschau beruht auf den letzten 14 Tagen.",
    "Die Vorschau beruht auf dem Verbrauch des Vorjahrs.",
    "Die Vorschau beruht auf den Betriebsstunden des Vorjahrs.",
  ];
  if (saetze.join("|") !== erwartet.join("|")) throw new Error(saetze.join("|"));
  const beide = element._befundVorschau({ art: "pflege_hauptreinigung", angaben: { vorjahr: false, datum: "2026-12-20", zugleich: true } }).textContent;
  if (beide !== `Der Kessel meldet die Hauptreinigung zusammen mit „Asche entleeren“. ${erwartet[0]}`) throw new Error(beide);
  faelle.push("Vorschau: leiser Satz unter der Tabelle");
}

{
  // Säcke stehen mit Anzahl in der Liste, Tonnen mit zwei Nachkommastellen.
  const { element } = panelBauen();
  const lieferungen = [
    { tag: "2026-11-18", menge: 0.99, saecke: 66, id: 4 },
    { tag: "2026-11-01", menge: 1.234, id: 2 },
  ];
  const block = element._befundLieferungen({ ...LIEFERUNGEN, angaben: { ...LIEFERUNGEN.angaben, lieferungen } });
  const angaben = block.querySelectorAll(".befund-lieferangabe").map((zeile) => zeile.textContent);
  if (angaben[0] !== "18.11.2026 · 66 Säcke · 0,99\u202ft" || angaben[1] !== "01.11.2026 · 1,23\u202ft") throw new Error(angaben.join(" | "));
  faelle.push("Lieferliste: Säcke mit Anzahl, Tonnen mit zwei Stellen");
}

{
  // Wo die Steuerung ein Warnlevel Lagerraum führt, nennt der Dialog den Wert, der dorthin geht.
  const lager = { art: "brennstoff", angaben: { einheit: "t", bestand: 2.04, lagerraum: { hoechst: 30 } }, eingabe: { art: "vorrat", entity: VORRAT } };
  const { element } = oeffnen(lager, "Anpassen");
  const dialog = element.shadowRoot.querySelector(".dialog");
  const satz = () => element.shadowRoot.querySelector(".befund-warnlevel");
  if (!satz() || !satz().hidden) throw new Error("Satz vor der Eingabe sichtbar");
  felder(element)[0].value = "4.7";
  dialog.ausloesen("input");
  if (satz().hidden || satz().textContent !== "HeatNexus stellt das Warnlevel Lagerraum der Steuerung auf 6,7\u202ft. Der Befüllgrad Lagerraum beginnt dann wieder bei 100\u202f%.") throw new Error(satz().textContent);
  felder(element)[0].value = "40";
  dialog.ausloesen("input");
  if (satz().textContent !== "HeatNexus stellt das Warnlevel Lagerraum der Steuerung auf 30\u202ft, den Höchstwert. Der Befüllgrad Lagerraum beginnt dann wieder bei 100\u202f%.") throw new Error(satz().textContent);
  faelle.push("Lagerraum: Satz nennt das Warnlevel, über 30 t den Höchstwert");
}

{
  const { element } = oeffnen(BRENNSTOFF_T, "Anpassen");
  if (element.shadowRoot.querySelector(".befund-warnlevel")) throw new Error("Warnlevel ohne Lagerraum");
  faelle.push("Lagerraum: ohne Warnlevel an der Steuerung kein Satz");
}

{
  // Scheitert nur das Warnlevel, ist die Lieferung gespeichert: Fenster zu, Meldung dazu.
  const lager = { art: "brennstoff", angaben: { einheit: "t", bestand: 1, lagerraum: { hoechst: 30 } }, eingabe: { art: "vorrat", entity: VORRAT } };
  const { element } = oeffnen(lager, "Anpassen");
  const gemeldet = [];
  element._melden = (text) => gemeldet.push(text);
  element._hass.callService = async () => {
    throw { code: "home_assistant_error", translation_key: "warnlevel_nicht_geschrieben" };
  };
  felder(element)[0].value = "5";
  await speichern(element);
  if (element.shadowRoot.querySelector(".dialog")) throw new Error("Fenster bleibt offen");
  if (gemeldet[0] !== "Die Lieferung ist gespeichert. Das Warnlevel Lagerraum ließ sich nicht an die Steuerung schreiben.") throw new Error(gemeldet.join("|"));
  faelle.push("Lagerraum: Schreibfehler meldet die gespeicherte Lieferung");
}

{
  const { element } = panelBauen();
  const zeile = (saecke) =>
    element._lieferzeile({ angaben: { einheit: "t" } }, { tag: "2026-11-01", saecke, menge: 0.5 }, {}).querySelector(".befund-lieferangabe").textContent;
  if (!zeile(1).includes("1 Sack ·")) throw new Error(zeile(1));
  if (!zeile(2).includes("2 Säcke ·")) throw new Error(zeile(2));
  faelle.push("Lieferliste: ein Sack in der Einzahl");
}

{
  // Ohne Datum gibt es keine Vorschau und keinen Satz dazu; ebenso bei leerem Lager.
  const { element } = panelBauen();
  const abschnitt = { art: "brennstoff", kennung: "k", titel: "PuroWIN" };
  const ohne = fenster(element, abschnitt, { art: "brennstoff", status: "sammelt", stufe: "sammelt", wert: null, angaben: { einheit: "Srm", bestand: 4, vorjahr: false } });
  const leer = fenster(element, abschnitt, { art: "brennstoff", status: "hinweis", stufe: "vorlaeufig", wert: 0, angaben: { einheit: "Srm", bestand: 0, vorjahr: false, leer: true, datum: "2026-12-02" } });
  for (const k of [ohne, leer]) if (k.textContent.includes("Die Vorschau beruht")) throw new Error(k.textContent);
  faelle.push("Vorschau: Satz nur mit Vorschau");
}

{
  // Datum mit Spanne, nur mit frühestem Tag und ohne Spanne; der Satz nennt, was das Datum bestimmt.
  const { element } = panelBauen();
  const abschnitt = { art: "brennstoff", kennung: "k", titel: "PuroWIN" };
  const karte = (mehr) => {
    const b = { art: "brennstoff", status: "unauffaellig", stufe: "belastbar", wert: 30, angaben: { einheit: "Srm", bestand: 4, vorjahr: false, datum: "2026-12-21", ...mehr } };
    return [element._befundBeisatz(b), element._befundVorschau(b).textContent, fenster(element, abschnitt, b).textContent];
  };
  const spanne = "Die Spanne reicht von";
  const [voll, vollSatz, dialog] = karte({ grundlage: "aussen", frueh: "2026-12-12", spaet: "2027-01-03" });
  if (!/^reicht etwa bis .+ \(.+ bis .+\)$/.test(voll) || !vollSatz.includes("je Grad Kälte") || !vollSatz.includes(spanne)) throw new Error(`${voll}|${vollSatz}`);
  if (!dialog.includes(vollSatz)) throw new Error(dialog);
  const [frueh, fruehSatz] = karte({ frueh: "2026-12-12" });
  if (!/\(frühestens .+\)$/.test(frueh) || !fruehSatz.includes("letzten 14 Tagen") || !fruehSatz.includes(spanne)) throw new Error(`${frueh}|${fruehSatz}`);
  const [ohneSpanne, satz] = karte({ vorjahr: true });
  if (ohneSpanne.includes("(") || !satz.includes("Verbrauch des Vorjahrs") || satz.includes(spanne)) throw new Error(`${ohneSpanne}|${satz}`);
  const [, ohneFuehler] = karte({ grundlage: "jahresgang" });
  if (!ohneFuehler.includes("ein passender Außenwert fehlt")) throw new Error(ohneFuehler);
  faelle.push("Vorschau: Spanne und Grundlage des Datums");
}

{
  // Ein leeres Lager nennt neben der Zahl den Hinweis.
  const { element } = panelBauen();
  const abschnitt = { art: "brennstoff", kennung: "k", titel: "PuroWIN" };
  const leer = fenster(element, abschnitt, { art: "brennstoff", status: "hinweis", stufe: "vorlaeufig", wert: 0, angaben: { einheit: "Srm", bestand: 0, vorjahr: false, leer: true, datum: "2026-12-02" } });
  if (!leer.textContent.includes("Lager leer?")) throw new Error(leer.textContent);
  faelle.push("Leeres Lager: Hinweis „Lager leer?“");
}

{
  // Alle Mengen einer Liste mit gleich vielen Stellen; ganze Zahlen ohne.
  const { element } = panelBauen();
  const liste = (einheit, mengen) =>
    element
      ._befundLieferungen({ ...LIEFERUNGEN, angaben: { einheit, lieferungen: mengen.map((menge, i) => ({ tag: "2026-12-01", menge, id: i + 1 })) } })
      .querySelectorAll(".befund-lieferangabe")
      .map((zeile) => zeile.textContent.split(" · ")[1]);
  const t = liste("t", [2, 4.7]);
  if (t.join("|") !== "2,00\u202ft|4,70\u202ft") throw new Error(t.join("|"));
  const srm = liste("Srm", [10, 12]);
  if (srm.join("|") !== "10\u202fSrm|12\u202fSrm") throw new Error(srm.join("|"));
  faelle.push("Lieferliste: gleich viele Nachkommastellen");
}

{
  // Der Satz zum Warnlevel steht über den Tasten, in normaler Schrift.
  const lager = { art: "brennstoff", angaben: { einheit: "t", bestand: 2, lagerraum: { hoechst: 30 } }, eingabe: { art: "vorrat", entity: VORRAT } };
  const { element } = oeffnen(lager, "Anpassen");
  const satz = element.shadowRoot.querySelector(".befund-warnlevel");
  if (!satz.parentNode.classList.contains("befund-modus") || satz.classList.contains("befund-leise")) throw new Error("Satz nicht über den Tasten");
  faelle.push("Lagerraum: Satz über den Tasten");
}

const MIT_LAGERRAUM = {
  ...BRENNSTOFF,
  angaben: {
    einheit: "t",
    bestand: 8.5,
    lagerraum: { hoechst: 30, gebucht: 8.7, verbraucht: 0.2 },
    lieferungen: [
      { tag: "2026-12-01", menge: 2, id: 5, danach: [], ohne: 6.5, zuletzt_eingetragen: true },
      { tag: "2026-11-01", menge: 3, id: 4, danach: null },
    ],
  },
};

{
  // Ändern: Der Dialog nennt das neue Warnlevel, solange die Menge den Vorrat ändert.
  const { element, gerufen } = panelBauen();
  taste(element._befundLieferungen(MIT_LAGERRAUM).querySelectorAll(".befund-lieferzeile")[0], "Bearbeiten").ausloesen("click");
  const dialog = element.shadowRoot.querySelector(".dialog");
  const satz = () => element.shadowRoot.querySelector(".befund-warnlevel");
  if (!satz() || !satz().hidden) throw new Error("Satz ohne Änderung sichtbar");
  felder(element)[0].value = "3";
  dialog.ausloesen("input");
  if (satz().hidden || satz().textContent !== "HeatNexus stellt das Warnlevel Lagerraum der Steuerung auf 9,5\u202ft. Der Befüllgrad Lagerraum beginnt dann wieder bei 100\u202f%.") throw new Error(satz().textContent);
  await speichern(element);
  if (gerufen[0].dienst !== "brennstoff_lieferung_aendern") throw new Error(JSON.stringify(gerufen));
  // Hinter einem späteren Rest ändert die Menge den Vorrat nicht; dann kein Satz.
  const zweites = panelBauen();
  taste(zweites.element._befundLieferungen(MIT_LAGERRAUM).querySelectorAll(".befund-lieferzeile")[1], "Bearbeiten").ausloesen("click");
  felder(zweites.element)[0].value = "5";
  zweites.element.shadowRoot.querySelector(".dialog").ausloesen("input");
  if (zweites.element.shadowRoot.querySelector(".befund-warnlevel")) throw new Error("Satz bei älterer Lieferung");
  faelle.push("Lieferung ändern: Satz nennt das neue Warnlevel");
}

{
  // Eine früher eingetragene Lieferung gab der Steuerung kein Warnlevel; es bleibt, wie es ist.
  const aelter = {
    ...MIT_LAGERRAUM,
    angaben: {
      ...MIT_LAGERRAUM.angaben,
      lieferungen: [
        { tag: "2026-12-01", menge: 2, id: 5, danach: [], ohne: 6.5, zuletzt_eingetragen: true },
        { tag: "2026-11-01", menge: 3, id: 4, danach: [6.7], ohne: 5.5 },
      ],
    },
  };
  const { element } = panelBauen();
  taste(element._befundLieferungen(aelter).querySelectorAll(".befund-lieferzeile")[1], "Bearbeiten").ausloesen("click");
  felder(element)[0].value = "5";
  element.shadowRoot.querySelector(".dialog").ausloesen("input");
  if (element.shadowRoot.querySelector(".befund-warnlevel")) throw new Error("Satz bei älterer Lieferung");
  const zweites = panelBauen();
  taste(zweites.element._befundLieferungen(aelter).querySelectorAll(".befund-lieferzeile")[1], "Löschen").ausloesen("click");
  await abwarten();
  const text = zweites.element.shadowRoot.querySelector(".dialog-text").textContent;
  if (!text.includes("Das Warnlevel Lagerraum der Steuerung bleibt unverändert.") || text.includes("HeatNexus stellt")) throw new Error(text);
  faelle.push("Früher eingetragene Lieferung: Ändern ohne Warnlevel, Löschen nennt es unverändert");
}

{
  // Die Überhänge späterer Lieferungen fangen eine Änderung ab, wie auf dem Server.
  const { element } = panelBauen();
  const b = { angaben: { bestand: 3, lagerraum: { hoechst: 30, gebucht: 3, verbraucht: 0 } } };
  const l = { menge: 2, danach: [-0.5] };
  if (element._vorratNachMenge(b, l, 4) !== 4.5) throw new Error(String(element._vorratNachMenge(b, l, 4)));
  if (element._vorratNachMenge(b, l, 1) !== null) throw new Error("Überhang fängt die Minderung nicht ab");
  if (element._vorratNachMenge(b, l, 2) !== null) throw new Error("ohne Änderung ein Wert");
  faelle.push("Lieferung ändern: Überhang späterer Lieferungen");
}

{
  // Löschen: Die Rückfrage nennt das Warnlevel nach dem Löschen.
  const { element, gerufen } = panelBauen();
  taste(element._befundLieferungen(MIT_LAGERRAUM).querySelectorAll(".befund-lieferzeile")[0], "Löschen").ausloesen("click");
  await abwarten();
  const text = element.shadowRoot.querySelector(".dialog-text").textContent;
  if (!text.includes("HeatNexus stellt das Warnlevel Lagerraum der Steuerung auf 6,5\u202ft. Der Befüllgrad Lagerraum beginnt dann wieder bei 100\u202f%.")) throw new Error(text);
  taste(element.shadowRoot, "Löschen").ausloesen("click");
  await abwarten();
  if (gerufen[0].dienst !== "brennstoff_lieferung_loeschen" || gerufen[0].daten.lieferung !== 5) throw new Error(JSON.stringify(gerufen));
  faelle.push("Lieferung löschen: Rückfrage nennt das Warnlevel");
}

{
  // Scheitert beim Löschen nur das Warnlevel, meldet die Oberfläche die gespeicherte Änderung.
  const { element } = panelBauen();
  const gemeldet = [];
  element._melden = (text) => gemeldet.push(text);
  element._hass.callService = async () => {
    throw { code: "home_assistant_error", translation_key: "warnlevel_nicht_geschrieben" };
  };
  taste(element._befundLieferungen(MIT_LAGERRAUM).querySelectorAll(".befund-lieferzeile")[0], "Löschen").ausloesen("click");
  await abwarten();
  taste(element.shadowRoot, "Löschen").ausloesen("click");
  await abwarten();
  if (gemeldet[0] !== "Die Änderung ist gespeichert. Das Warnlevel Lagerraum ließ sich nicht an die Steuerung schreiben.") throw new Error(gemeldet.join("|"));
  faelle.push("Lieferung löschen: Schreibfehler meldet die gespeicherte Änderung");
}

{
  // Der Kopf der Karte Brennstoff: ohne Vorrat „Vorrat fehlt“, bei leerem Lager ein Hinweis.
  const { element } = panelBauen();
  const abschnitt = { art: "brennstoff", kennung: "k", titel: "PuroWIN" };
  const kopf = (b) => {
    const karte = element._wartungBrennstoff([{ art: "brennstoff", name: "PuroWIN", stellen: [{ abschnitt, b, anlageId: "a" }] }], {});
    return karte.querySelector(".befund-kopfzahl").textContent;
  };
  const ohne = kopf({ art: "brennstoff", status: "braucht_daten", grund: "vorrat", angaben: { einheit: "Srm" } });
  if (ohne !== "Vorrat fehlt") throw new Error(ohne);
  const leer = kopf({ art: "brennstoff", status: "hinweis", stufe: "vorlaeufig", wert: 0, angaben: { einheit: "Srm", bestand: 0, leer: true, datum: "2026-12-02" } });
  if (leer !== "1 Hinweis") throw new Error(leer);
  faelle.push("Karte Brennstoff: Kopf nennt fehlenden Vorrat und leeres Lager");
}

{
  // Nur der Vorrat ist eine Kachel; Werte der Steuerung stehen als Zeilen darunter.
  const { element } = panelBauen();
  const abschnitt = { art: "brennstoff", kennung: "k", titel: "PuroWIN" };
  const b = { art: "brennstoff", status: "braucht_daten", grund: "vorrat", angaben: { einheit: "Srm" } };
  const brennstoff = [{ entity: "sensor.verbrauch", titel: "Verbrauch seit Befüllung", geraet: "k", teil: "PuroWIN" }];
  const karte = element._wartungBrennstoff([{ art: "brennstoff", name: "PuroWIN", stellen: [{ abschnitt, b, anlageId: "a" }] }], { brennstoff });
  const zeilen = karte.querySelectorAll(".status-zeile");
  if (karte.querySelectorAll(".befund-kachel").length !== 1 || zeilen.length !== 1) throw new Error(karte.textContent);
  if (!zeilen[0].textContent.includes("Verbrauch seit Befüllung")) throw new Error(zeilen[0].textContent);
  faelle.push("Karte Brennstoff: Werte der Steuerung als Zeilen");
}

{
  // Ohne Ergebnis steht der Fortschritt statt des Grunds; ohne Tagesziel der kurze Grund.
  const { element } = panelBauen();
  const abschnitt = { art: "kessel", kennung: "k", titel: "PuroWIN" };
  const kachel = (mehr) => element._befundKachel({ abschnitt, b: { art: "energie", status: "sammelt", stufe: "sammelt", wert: null, angaben: {}, ...mehr }, anlageId: "a" });
  const mit = kachel({ fortschritt: { stand: 5, ziel: 7, art: "heiztage" } });
  if (!mit.querySelector(".fortschritt-balken") || !mit.textContent.includes("5 von 7 Heiztagen") || mit.querySelector(".befund-kachelgrund")) throw new Error(mit.textContent);
  const ohne = kachel({ grund: "sockel" });
  if (ohne.querySelector(".fortschritt") || ohne.querySelector(".befund-kachelgrund").textContent !== "Zuletzt kaum geheizt") throw new Error(ohne.textContent);
  faelle.push("Ohne Ergebnis: Fortschritt oder kurzer Grund");
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
