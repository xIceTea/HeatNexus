/**
 * Service- und Werksebene auf Zeit im Panel: Einstieg, Öffnen, Lesen, Schreiben, Schließen.
 *
 * Aufruf: `node ebene-auf-zeit.mjs <panel.js> <daten.json>`
 *
 * Die WebSocket-Befehle beantwortet eine Attrappe; geprüft wird, was das Panel ruft und zeigt.
 * Ausgegeben wird eine Zeile je Fall; ein Fehlschlag bricht ab.
 */

import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, pfadDaten] = process.argv.slice(2);
const zeit = browserAttrappe();
const daten = JSON.parse(readFileSync(pfadDaten, "utf-8"));

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const GERAET = "SN1-25-0";
const OID = "/1/15/0/20/10/0";
const ESTRICH = "/1/15/0/4/60/0";
const SPERRE = "/1/15/0/39/90/0";

function eintrag(oid, name, wert, mehr = {}) {
  return { oid, name, ebene: "service", bereich: "Parameter", wert, text: null, einheit: "°C", art: "wert", schreibbar: false, nur_lesen: "ohne_bereich", ...mehr };
}

function antwortLesen(ebene = "service", versatz = 0) {
  const jetzt = Date.now() + versatz;
  const bereiche =
    ebene === "service"
      ? [
          {
            name: "Parameter",
            werte: [
              eintrag(OID, "Solltemperatur ext. Wärmeanforderung", "75.0", {
                art: "zahl", min: 35, max: 85, schritt: 1, schreibbar: true, nur_lesen: null,
              }),
              eintrag("/1/15/0/20/11/0", "Hysterese", "6.0"),
              // Auswahl ohne `enum`: Die Texte stammen aus der Tabelle der Baureihe.
              eintrag(SPERRE, "Brenner sperren", "0", {
                art: "auswahl", einheit: null, schreibbar: true, nur_lesen: null,
                auswahl: [{ wert: 0, text: "Aus" }, { wert: 1, text: "Ein" }],
              }),
            ],
          },
          { name: "Estrich", werte: [eintrag(ESTRICH, "Estrichprogramm", "0", { nur_lesen: "estrich" })] },
        ]
      : [];
  return {
    geraet: GERAET,
    jetzt: new Date(jetzt).toISOString(),
    endet: new Date(jetzt + 15 * 60000).toISOString(),
    spaetestens: new Date(jetzt + 60 * 60000).toISOString(),
    ebene,
    anzahl: { service: 3, oem: 0 },
    stand: new Date(jetzt).toISOString(),
    bereiche,
  };
}

function panelBauen({ admin = true, antworten = {} } = {}) {
  const element = new klasse();
  const gerufen = [];
  const states = {};
  element.hass = {
    states,
    user: admin ? { is_admin: true } : { is_admin: false },
    callService: async () => true,
    callWS: async (nachricht) => {
      gerufen.push(nachricht);
      const art = String(nachricht.type || "").replace("heatnexus/service/", "");
      if (art in antworten) return antworten[art](nachricht);
      if (art === "oeffnen") return antwortLesen("service");
      if (art === "lesen") return antwortLesen(nachricht.ebene);
      if (art === "verlaengern") return { endet: antwortLesen().endet, spaetestens: antwortLesen().spaetestens };
      if (art === "schliessen") return { ok: true };
      return {};
    },
  };
  element.panel = { config: { daten } };
  element._reiter = "wartung";
  element._gebaut = false;
  element._zeichnen();
  return { element, gerufen };
}

const abwarten = async () => {
  for (let runde = 0; runde < 12; runde++) await Promise.resolve();
};
const wurzel = (element) => element.shadowRoot;
const knopf = (element, text) => wurzel(element).querySelectorAll(".dialog-taste").find((taste) => taste.textContent === text);
const reiter = (element, schluessel) => wurzel(element).querySelector(`[data-reiter="${schluessel}"]`);
const arten = (gerufen) => gerufen.map((nachricht) => nachricht.type.replace("heatnexus/service/", ""));

async function oeffnen(optionen) {
  const panel = panelBauen(optionen);
  const zeile = wurzel(panel.element).querySelector(".eb-eintrag");
  zeile.ausloesen("click");
  knopf(panel.element, "Öffnen").ausloesen("click");
  await abwarten();
  return panel;
}

const faelle = [];

// --- Die Karte im Reiter „Wartung“ führt jedes Gerät mit Kennung -------------
{
  const { element } = panelBauen();
  const karte = wurzel(element).querySelector(".eb-einstieg");
  if (!karte) throw new Error("keine Karte „Service- und Werksebene“ im Reiter Wartung");
  const zeilen = karte.querySelectorAll(".eb-eintrag");
  if (!zeilen.length || zeilen.some((zeile) => zeile.disabled)) throw new Error("die Einträge fehlen oder sind gesperrt");
  if (!reiter(element, "wartung").classList.contains("eb-halten")) throw new Error("der Reiter Wartung hält nicht");
  faelle.push("Wartung: Karte mit Gerät, Reiter mit langem Druck");
}

// --- Ohne Administrator: gesperrt, kein langer Druck --------------------------
{
  const { element } = panelBauen({ admin: false });
  const karte = wurzel(element).querySelector(".eb-einstieg");
  const zeilen = karte.querySelectorAll(".eb-eintrag");
  if (!zeilen.every((zeile) => zeile.disabled)) throw new Error("ohne Administrator ist ein Eintrag bedienbar");
  if (!karte.textContent.includes("Nur Administratoren")) throw new Error("der Hinweis für Nicht-Administratoren fehlt");
  if (reiter(element, "wartung").classList.contains("eb-halten")) throw new Error("ohne Administrator hält der Reiter");
  faelle.push("ohne Administrator: gesperrt, kein langer Druck");
}

// --- Öffnen ruft den Server und zeigt den Reiter „Service“ --------------------
{
  const { element, gerufen } = await oeffnen();
  const auf = gerufen.find((nachricht) => nachricht.type === "heatnexus/service/oeffnen");
  if (!auf || auf.geraet !== GERAET) throw new Error(`Öffnen rief ${JSON.stringify(gerufen)}`);
  if (element._reiter !== "service" || !reiter(element, "service")) throw new Error("kein Reiter Service nach dem Öffnen");
  const zeilen = wurzel(element).querySelectorAll(".eb-zeile");
  if (zeilen.length !== 3) throw new Error(`${zeilen.length} Wertzeilen statt drei im ersten Menü`);
  const stellbar = wurzel(element).querySelector(`[data-oid="${OID}"]`);
  if (!stellbar || stellbar.tagName !== "BUTTON") throw new Error("der Einstellwert steht nicht als Taste da");
  if (!stellbar.textContent.includes("75")) throw new Error(`Wert lautet ${stellbar.textContent}`);
  faelle.push("Öffnen: Befehl mit Gerät, Reiter Service, Werte gelesen");
}

// --- Lesen nur, solange die Ansicht offen ist ---------------------------------
{
  const { element, gerufen } = await oeffnen();
  zeit.takteAusloesen(30000);
  await abwarten();
  if (!arten(gerufen).includes("lesen")) throw new Error("der Takt im Reiter Service liest nicht");
  reiter(element, "wartung").ausloesen("click", { detail: 1 });
  const vorher = gerufen.length;
  zeit.takteAusloesen(30000);
  await abwarten();
  if (gerufen.slice(vorher).some((nachricht) => nachricht.type.endsWith("/lesen"))) {
    throw new Error("auf einem anderen Reiter liest das Panel weiter");
  }
  const rest = reiter(element, "service").querySelector(".eb-restzeit");
  if (!rest || !/15 min/.test(rest.textContent)) throw new Error(`Restzeit am Reiter lautet ${rest && rest.textContent}`);
  faelle.push("Lesen: nur im Reiter Service, sonst Restzeit am Reiter");
}

// --- Schreiben mit Rücklesen: Eingabe, Rückfrage, Meldung ---------------------
{
  const antworten = {
    schreiben: (nachricht) => ({
      geschrieben: true,
      bestaetigt: true,
      alt: "75.0",
      wert: { ...antwortLesen().bereiche[0].werte[0], wert: `${nachricht.wert}.0` },
    }),
  };
  const { element, gerufen } = await oeffnen({ antworten });
  wurzel(element).querySelector(`[data-oid="${OID}"]`).ausloesen("click");
  wurzel(element).querySelector(".eb-zahlfeld").querySelector("input").value = "70";
  knopf(element, "Weiter").ausloesen("click");
  if (!wurzel(element).querySelector(".eb-vergleich")) throw new Error("keine Rückfrage vor dem Schreiben");
  knopf(element, "Ändern").ausloesen("click");
  await abwarten();
  const schreiben = gerufen.find((nachricht) => nachricht.type === "heatnexus/service/schreiben");
  if (!schreiben || schreiben.oid !== OID || schreiben.wert !== 70 || schreiben.geraet !== GERAET) {
    throw new Error(`Schreiben rief ${JSON.stringify(schreiben)}`);
  }
  const meldung = wurzel(element).querySelector(".eb-meldung");
  if (!meldung || !meldung.classList.contains("gut") || !meldung.textContent.includes("Geändert auf 70")) {
    throw new Error(`Meldung lautet ${meldung && meldung.textContent}`);
  }
  if (!wurzel(element).querySelector(`[data-oid="${OID}"]`).textContent.includes("70")) throw new Error("die Zeile zeigt den alten Wert");
  faelle.push("Schreiben: Rückfrage, Befehl mit Zahl, Meldung und neuer Wert");
}

// --- Ablehnung: Grund und Status der Anlage, alter Wert gilt weiter -----------
{
  const antworten = {
    schreiben: () => ({
      geschrieben: false,
      status: 409,
      grund: "invalid Value",
      schluessel: "wert_abgelehnt",
      wert: antwortLesen().bereiche[0].werte[0],
    }),
  };
  const { element } = await oeffnen({ antworten });
  wurzel(element).querySelector(`[data-oid="${OID}"]`).ausloesen("click");
  wurzel(element).querySelector(".eb-zahlfeld").querySelector("input").value = "80";
  knopf(element, "Weiter").ausloesen("click");
  knopf(element, "Ändern").ausloesen("click");
  await abwarten();
  const text = (wurzel(element).querySelector(".eb-meldung") || {}).textContent || "";
  if (!text.includes("„invalid Value“") || !text.includes("HTTP 409") || !text.includes("Es gilt weiter 75")) {
    throw new Error(`Ablehnung lautet ${text}`);
  }
  faelle.push("Ablehnung: Grund, Status und geltender Wert");
}

// --- Angenommen, aber nicht zurückgelesen: geschrieben, noch nicht bestätigt --
{
  const antworten = {
    schreiben: () => ({ geschrieben: true, bestaetigt: false, alt: "75.0", wert: antwortLesen().bereiche[0].werte[0] }),
  };
  const { element } = await oeffnen({ antworten });
  wurzel(element).querySelector(`[data-oid="${OID}"]`).ausloesen("click");
  wurzel(element).querySelector(".eb-zahlfeld").querySelector("input").value = "72";
  knopf(element, "Weiter").ausloesen("click");
  knopf(element, "Ändern").ausloesen("click");
  await abwarten();
  const meldung = wurzel(element).querySelector(".eb-meldung");
  const text = (meldung && meldung.textContent) || "";
  if (!text.includes("72") || !text.includes("noch nicht bestätigt")) throw new Error(`unbestätigt lautet ${text}`);
  if (meldung.classList.contains("warm") || meldung.classList.contains("gut")) throw new Error("unbestätigt steht als Fehler oder Erfolg da");
  faelle.push("unbestätigt: geschrieben, noch nicht bestätigt, kein Fehler");
}

// --- Auswahl: Liste der Anlage, geschrieben wird die Zahl ---------------------
{
  const antworten = {
    schreiben: (nachricht) => ({
      geschrieben: true,
      bestaetigt: true,
      alt: "0",
      wert: { ...antwortLesen().bereiche[0].werte[2], wert: String(nachricht.wert) },
    }),
  };
  const { element, gerufen } = await oeffnen({ antworten });
  const zeile = wurzel(element).querySelector(`[data-oid="${SPERRE}"]`);
  if (!zeile || !zeile.textContent.includes("Aus")) throw new Error("die Auswahl zeigt nicht ihren Text");
  zeile.ausloesen("click");
  const wahl = wurzel(element).querySelector("select");
  if (!wahl || wahl.children.length !== 2) throw new Error("keine Liste für die Auswahl");
  wahl.value = "1";
  knopf(element, "Weiter").ausloesen("click");
  knopf(element, "Ändern").ausloesen("click");
  await abwarten();
  const schreiben = gerufen.find((nachricht) => nachricht.type === "heatnexus/service/schreiben");
  if (!schreiben || schreiben.oid !== SPERRE || schreiben.wert !== 1) throw new Error(`Auswahl schrieb ${JSON.stringify(schreiben)}`);
  if (!wurzel(element).querySelector(".eb-meldung").textContent.includes("Geändert auf Ein")) throw new Error("die Meldung nennt nicht den Text");
  faelle.push("Auswahl: Liste, Zahl geschrieben, Text gemeldet");
}

// --- Außerhalb des Bereichs schreibt nichts -----------------------------------
{
  const { element, gerufen } = await oeffnen();
  wurzel(element).querySelector(`[data-oid="${OID}"]`).ausloesen("click");
  wurzel(element).querySelector(".eb-zahlfeld").querySelector("input").value = "99";
  knopf(element, "Weiter").ausloesen("click");
  if (wurzel(element).querySelector(".eb-vergleich")) throw new Error("ein Wert außerhalb des Bereichs kam bis zur Rückfrage");
  if (!wurzel(element).querySelector(".eb-fehler").textContent) throw new Error("kein Hinweis auf den Bereich");
  if (arten(gerufen).includes("schreiben")) throw new Error("ein Wert außerhalb des Bereichs wurde geschrieben");
  faelle.push("Bereich: außerhalb keine Rückfrage, kein Schreiben");
}

// --- Schließen beendet die Sitzung am Server ----------------------------------
{
  const { element, gerufen } = await oeffnen();
  wurzel(element).querySelector('[data-aktion="schliessen"]').ausloesen("click");
  await abwarten();
  if (!arten(gerufen).includes("schliessen")) throw new Error("Schließen rief den Server nicht");
  if (reiter(element, "service") || element._reiter !== "wartung") throw new Error("der Reiter Service bleibt nach dem Schließen");
  faelle.push("Schließen: Befehl an den Server, zurück in die Wartung");
}

// --- Abgelaufen: Der Server kennt die Sitzung nicht mehr ----------------------
{
  const antworten = {
    lesen: () => {
      throw { code: "keine_sitzung", message: "keine_sitzung" };
    },
  };
  const { element } = await oeffnen({ antworten });
  zeit.takteAusloesen(30000);
  await abwarten();
  if (element._ebene || reiter(element, "service")) throw new Error("eine abgelaufene Sitzung bleibt offen");
  if (element._reiter !== "wartung" || !wurzel(element).querySelector(".eb-eintrag")) throw new Error("nach dem Ende fehlt der Weg zum Öffnen");
  faelle.push("abgelaufen: Reiter weg, Sitzung zu");
}

// --- Die Uhr des Servers geht 20 min nach: Fristen zählen ab seiner Zeit ------
{
  const nach = () => antwortLesen("service", -20 * 60000);
  // `verlaengern` liefert kein `jetzt`; es gilt der Versatz der letzten Antwort, samt 2 s Laufzeit.
  const spaeter = () => antwortLesen("service", -20 * 60000 + 2000);
  const verlaengern = () => ({ endet: spaeter().endet, spaetestens: spaeter().spaetestens });
  const { element } = await oeffnen({ antworten: { oeffnen: nach, lesen: nach, verlaengern } });
  zeit.takteAusloesen(15000);
  await abwarten();
  if (!element._ebene) throw new Error("der Uhrversatz beendet die Sitzung");
  wurzel(element).querySelector('[data-aktion="verlaengern"]').ausloesen("click");
  await abwarten();
  const frist = wurzel(element).querySelector(".eb-frist-text");
  if (!element._ebene || !frist || !frist.textContent.startsWith("Noch 60 min")) throw new Error(`Frist nach der Uhr des Browsers: ${frist && frist.textContent}`);
  faelle.push("Uhrversatz: Fristen nach der Uhr des Servers");
}

// --- Abbau der Oberfläche schließt die Sitzung --------------------------------
{
  const { element, gerufen } = await oeffnen();
  element.disconnectedCallback();
  await abwarten();
  if (!arten(gerufen).includes("schliessen")) throw new Error("der Abbau ließ die Sitzung offen");
  faelle.push("Abbau: Sitzung geschlossen");
}

// --- Langer Druck auf „Wartung“ öffnet die Rückfrage --------------------------
{
  const { element } = panelBauen();
  const taste = reiter(element, "wartung");
  taste.ausloesen("pointerdown", { button: 0, isPrimary: true, clientX: 10, clientY: 10 });
  if (!wurzel(element).querySelector(".eb-blase")) throw new Error("beim Halten fehlt die Blase");
  zeit.zeitLaufenLassen();
  if (!knopf(element, "Öffnen")) throw new Error("nach dem Halten keine Rückfrage");
  taste.ausloesen("pointerup");
  taste.ausloesen("click", { detail: 1 });
  if (!knopf(element, "Öffnen")) throw new Error("der Klick beim Loslassen schloss die Rückfrage");
  faelle.push("langer Druck: Rückfrage, Loslassen lässt sie stehen");
}

// --- Loslassen vor der Zeit bricht ab -----------------------------------------
{
  const { element } = panelBauen();
  const taste = reiter(element, "wartung");
  taste.ausloesen("pointerdown", { button: 0, isPrimary: true, clientX: 10, clientY: 10 });
  taste.ausloesen("pointerup");
  zeit.zeitLaufenLassen();
  if (knopf(element, "Öffnen") || wurzel(element).querySelector(".eb-blase")) throw new Error("Loslassen brach nicht ab");
  faelle.push("kurzer Druck: keine Rückfrage");
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
