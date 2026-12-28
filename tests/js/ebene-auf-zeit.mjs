/**
 * Menüansicht auf Zeit im Panel: Einstieg, Öffnen, Ebenen, Lesen, Schreiben, Aufnehmen, Schließen.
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
// Die Fristen zählen nach `performance.now()`; der Test stellt diese Uhr selbst.
const uhr = { ms: 1_000_000 };
Object.defineProperty(globalThis, "performance", { value: { now: () => uhr.ms }, configurable: true, writable: true });

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const GERAET = "SN1-25-0";
const OID = "/1/15/0/20/10/0";
const ESTRICH = "/1/15/0/4/60/0";
const SPERRE = "/1/15/0/39/90/0";
const BETREIBER = "/1/15/0/14/80/0";
const HYSTERESE = "/1/15/0/20/11/0";

function eintrag(oid, name, wert, mehr = {}) {
  return { oid, name, ebene: "service", bereich: "Parameter", wert, text: null, einheit: "°C", art: "wert", schreibbar: false, nur_lesen: "ohne_bereich", ...mehr };
}

function antwortLesen(ebene = "service") {
  const jetzt = Date.now();
  const bereiche =
    ebene === "service"
      ? [
          {
            name: "Parameter",
            werte: [
              eintrag(OID, "Solltemperatur ext. Wärmeanforderung", "75.0", {
                art: "zahl", min: 35, max: 85, schritt: 1, schreibbar: true, nur_lesen: null,
                bereich_text: "35 bis 85 °C in Schritten von 1 °C",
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
      : ebene === "operate"
        ? [
            {
              name: "Reinigung",
              werte: [
                eintrag(BETREIBER, "Heizflächenreinigung Dauer", "2", {
                  ebene, art: "zahl", min: 0, max: 10, schritt: 1, einheit: "min", schreibbar: true, nur_lesen: null,
                }),
              ],
            },
          ]
        : ebene === "info"
          ? [
              { name: "Messwerte", werte: [eintrag("/1/15/0/0/1/0", "Kesseltemperatur", "71.0", { ebene, nur_lesen: "infoebene" })] },
              { name: "Modulinfo", werte: [eintrag("/1/15/0/5/1/0", "Softwareversion", "2.1", { ebene, einheit: null, nur_lesen: "infoebene" })] },
            ]
          : [];
  return {
    geraet: GERAET,
    endet: new Date(jetzt + 15 * 60000).toISOString(),
    spaetestens: new Date(jetzt + 60 * 60000).toISOString(),
    rest_s: 900,
    rest_spaetestens_s: 3600,
    ebene,
    anzahl: { service: 3, oem: 0 },
    stand: new Date(jetzt).toISOString(),
    bereiche,
  };
}

function panelBauen({ admin = true, antworten = {}, reiter: start = "wartung", daten: eigene = daten } = {}) {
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
      if (art === "oeffnen") return antwortLesen(nachricht.ebene || "service");
      if (art === "lesen") return { ...antwortLesen(nachricht.ebene), nachgelesen: "bereich" in nachricht ? new Date().toISOString() : null };
      if (art === "verlaengern") return { rest_s: 900, rest_spaetestens_s: 3600 };
      if (art === "schliessen") return { ok: true };
      return {};
    },
  };
  element.panel = { config: { daten: eigene } };
  element._reiter = start;
  element._gebaut = false;
  element._zeichnen();
  return { element, gerufen };
}

const abwarten = async () => {
  for (let runde = 0; runde < 20; runde++) await Promise.resolve();
};
// Eine Antwort, die erst kommt, wenn der Test sie freigibt.
function aufschub() {
  const auf = {};
  auf.versprechen = new Promise((loesen, ablehnen) => Object.assign(auf, { loesen, ablehnen }));
  return auf;
}
const halten = (taste, x = 10) => taste.ausloesen("pointerdown", { button: 0, isPrimary: true, clientX: x, clientY: 10 });
const zeilenVon = (element) => wurzel(element).querySelector(".eb-werte").querySelectorAll(".status-zeile");
const wurzel = (element) => element.shadowRoot;
const knopf = (element, text) => wurzel(element).querySelectorAll(".dialog-taste").find((taste) => taste.textContent === text);
const reiter = (element, schluessel) => wurzel(element).querySelector(`[data-reiter="${schluessel}"]`);
const arten = (gerufen) => gerufen.map((nachricht) => nachricht.type.replace("heatnexus/service/", ""));

/** Die Karte öffnet die Infoebene; der Wechsel in die Serviceebene fragt einmal nach. */
async function oeffnen(optionen) {
  const panel = panelBauen(optionen);
  wurzel(panel.element).querySelector(".eb-eintrag").ausloesen("click");
  await abwarten();
  if (panel.element._ebene && panel.element._ebene.ebene !== "service") {
    wurzel(panel.element).querySelector('[data-ebene="service"]').ausloesen("click");
    await abwarten();
    knopf(panel.element, "Öffnen").ausloesen("click");
    await abwarten();
  }
  return panel;
}

const faelle = [];

// --- Die Karte im Reiter „Wartung“ führt jedes Gerät mit Kennung -------------
{
  const { element } = panelBauen();
  const karte = wurzel(element).querySelector(".eb-einstieg");
  if (!karte) throw new Error("keine Karte „Menüansicht“ im Reiter Wartung");
  const zeilen = karte.querySelectorAll(".eb-eintrag");
  if (!zeilen.length || zeilen.some((zeile) => zeile.disabled)) throw new Error("die Einträge fehlen oder sind gesperrt");
  if (!reiter(element, "wartung").classList.contains("eb-halten")) throw new Error("der Reiter Wartung hält nicht");
  faelle.push("Wartung: Karte mit Gerät, Reiter mit langem Druck");
}

// --- Ohne Administrator: Info und Betreiber, kein langer Druck, kein Aufnehmen --
{
  const { element, gerufen } = panelBauen({ admin: false });
  const karte = wurzel(element).querySelector(".eb-einstieg");
  const zeilen = karte.querySelectorAll(".eb-eintrag");
  if (!zeilen.length || zeilen.some((zeile) => zeile.disabled)) throw new Error("ohne Administrator ist ein Eintrag gesperrt");
  if (reiter(element, "wartung").classList.contains("eb-halten")) throw new Error("ohne Administrator hält der Reiter");
  zeilen[0].ausloesen("click");
  await abwarten();
  const auf = gerufen.find((nachricht) => nachricht.type === "heatnexus/service/oeffnen");
  if (!auf || auf.ebene !== "info" || knopf(element, "Öffnen")) throw new Error(`ohne Administrator öffnete ${JSON.stringify(auf)}`);
  const ebenen = wurzel(element).querySelector(".eb-segment").querySelectorAll("button").map((taste) => taste.dataset.ebene);
  if (ebenen.join() !== "info,operate") throw new Error(`Ebenen ohne Administrator: ${ebenen}`);
  wurzel(element).querySelector('[data-ebene="operate"]').ausloesen("click");
  await abwarten();
  const stellbar = wurzel(element).querySelector(`[data-oid="${BETREIBER}"]`);
  if (!stellbar || stellbar.tagName !== "BUTTON") throw new Error("der Betreiberwert ist nicht stellbar");
  if (wurzel(element).querySelector(".eb-aufnahme")) throw new Error("ohne Administrator steht eine Taste „Aufnehmen“");
  faelle.push("ohne Administrator: Info und Betreiber stellbar, kein langer Druck");
}

// --- „Neu lesen“ liest den gezeigten Bereich, danach zehn Sekunden Pause --------
{
  const { element, gerufen } = panelBauen({ admin: false });
  wurzel(element).querySelector(".eb-eintrag").ausloesen("click");
  await abwarten();
  wurzel(element).querySelector('[data-bereich="1"]').ausloesen("click");
  gerufen.length = 0;
  const taste = () => wurzel(element).querySelector('[data-aktion="neu_lesen"]');
  if (!taste() || taste().disabled) throw new Error("ohne Administrator fehlt „Neu lesen“ auf der Infoebene");
  taste().ausloesen("click");
  if (!taste().disabled || !taste().classList.contains("laedt")) throw new Error("während des Lesens ist die Taste frei");
  await abwarten();
  const lesen = gerufen.filter((nachricht) => nachricht.type === "heatnexus/service/lesen");
  if (lesen.length !== 1 || lesen[0].ebene !== "info" || lesen[0].bereich !== "Modulinfo") throw new Error(`Neu lesen rief ${JSON.stringify(gerufen)}`);
  if (!taste().disabled || taste().classList.contains("laedt")) throw new Error("nach dem Lesen ist die Taste sofort wieder frei");
  if (!wurzel(element).querySelector(".eb-stand").textContent.startsWith("Gelesen um")) throw new Error("nach dem Lesen fehlt „Gelesen um“");
  element._ebeneNeuLesen();
  await abwarten();
  if (gerufen.length !== 1) throw new Error("ein zweiter Druck in der Sperre las erneut");
  uhr.ms += 10000;
  zeit.zeitLaufenLassen();
  if (taste().disabled) throw new Error("nach zehn Sekunden ist die Taste noch gesperrt");
  faelle.push("Neu lesen: gezeigter Bereich, Sperre, auch ohne Administrator");
}

// --- Service und Werk nur nach der Warnung ------------------------------------
{
  const { element, gerufen } = panelBauen();
  wurzel(element).querySelector(".eb-eintrag").ausloesen("click");
  await abwarten();
  const ebenen = wurzel(element).querySelector(".eb-segment").querySelectorAll("button").map((taste) => taste.dataset.ebene);
  if (ebenen.join() !== "info,operate,service,oem") throw new Error(`Ebenen für Administratoren: ${ebenen}`);
  wurzel(element).querySelector('[data-ebene="oem"]').ausloesen("click");
  await abwarten();
  if (!knopf(element, "Öffnen") || !wurzel(element).textContent.includes("Nur für Fachkundige.")) throw new Error("die Werksebene öffnet ohne Warnung");
  document.ausloesen("keydown", { key: "Escape" });
  await abwarten();
  if (element._ebene.ebene !== "info" || arten(gerufen).includes("lesen")) throw new Error("der Abbruch wechselte die Ebene");
  faelle.push("Service und Werk: Warnung vor dem Wechsel, Abbruch bleibt");
}

// --- Aufnehmen: vormerken, Zustand an der Taste, Zahl beim Schließen -----------
{
  const mitAufnahme = (ebene) => {
    const antwort = antwortLesen(ebene);
    (antwort.bereiche[0] || { werte: [] }).werte.forEach((e) => (e.aufnahme = { zustand: "ohne", vorgemerkt: null, kosten: 0.05 }));
    return antwort;
  };
  const antworten = {
    oeffnen: (nachricht) => mitAufnahme(nachricht.ebene),
    lesen: (nachricht) => mitAufnahme(nachricht.ebene),
    aufnehmen: (nachricht) => ({ oid: nachricht.oid, aufnahme: { zustand: "ohne", vorgemerkt: true, kosten: 0.05 }, vorgemerkt: 1 }),
  };
  const { element, gerufen } = await oeffnen({ antworten });
  const taste = () => wurzel(element).querySelector(`[data-aufnahme="${HYSTERESE}"]`);
  if (!taste() || taste().getAttribute("aria-pressed") !== "false") throw new Error("die Taste „Aufnehmen“ fehlt");
  if (!wurzel(element).querySelector(`[data-oid="${HYSTERESE}"]`).textContent.includes("+0,05 Abfragen je Durchlauf")) {
    throw new Error("die Kosten stehen nicht an der Zeile");
  }
  taste().ausloesen("click");
  await abwarten();
  const auf = gerufen.find((nachricht) => nachricht.type === "heatnexus/service/aufnehmen");
  if (!auf || auf.oid !== HYSTERESE || auf.an !== true || auf.geraet !== GERAET) throw new Error(`Aufnehmen rief ${JSON.stringify(auf)}`);
  if (taste().getAttribute("aria-pressed") !== "true" || !taste().classList.contains("vorgemerkt")) throw new Error("die Taste zeigt die Vormerkung nicht");
  if (!wurzel(element).querySelector(".eb-vorgemerkt")) throw new Error("der Hinweis auf das Ende der Sitzung fehlt");
  if (!element._ebeneSchlusstext(element._ebene).includes("übernimmt 1")) throw new Error("Schließen nennt die Vormerkungen nicht");
  faelle.push("Aufnehmen: Kosten, Vormerkung an der Taste, Zahl beim Schließen");
}

// --- Öffnen ruft den Server und zeigt den Reiter „Service“ --------------------
{
  const { element, gerufen } = await oeffnen();
  const auf = gerufen.find((nachricht) => nachricht.type === "heatnexus/service/oeffnen");
  if (!auf || auf.geraet !== GERAET || auf.ebene !== "info") throw new Error(`Öffnen rief ${JSON.stringify(gerufen)}`);
  if (element._reiter !== "service" || !reiter(element, "service")) throw new Error("kein Reiter Service nach dem Öffnen");
  const zeilen = zeilenVon(element);
  if (zeilen.length !== 3) throw new Error(`${zeilen.length} Wertzeilen statt drei im ersten Menü`);
  if (!zeilen.every((zeile) => zeile.dataset.oid)) throw new Error("eine Wertzeile ohne OID");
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
  if (!rest || !/15\u202fmin/.test(rest.textContent)) throw new Error(`Restzeit am Reiter lautet ${rest && rest.textContent}`);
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
  await abwarten();
  if (!wurzel(element).querySelector(".dialog-vergleich")) throw new Error("keine Rückfrage vor dem Schreiben");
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
  await abwarten();
  knopf(element, "Ändern").ausloesen("click");
  await abwarten();
  const text = (wurzel(element).querySelector(".eb-meldung") || {}).textContent || "";
  if (!text.includes("„invalid Value“") || !text.includes("HTTP 409") || !text.includes("Es gilt weiter 75")) {
    throw new Error(`Ablehnung lautet ${text}`);
  }
  faelle.push("Ablehnung: Grund, Status und geltender Wert");
}

// --- Gesamtzähler: der Grund der Abweisung statt „wurde nicht geschrieben“ ------
{
  const antworten = {
    schreiben: () => ({
      geschrieben: false,
      status: null,
      grund: null,
      schluessel: "zaehler_nur_aufwaerts",
      stand: "90",
      max: null,
      wert: antwortLesen().bereiche[0].werte[0],
    }),
  };
  const { element } = await oeffnen({ antworten });
  wurzel(element).querySelector(`[data-oid="${OID}"]`).ausloesen("click");
  wurzel(element).querySelector(".eb-zahlfeld").querySelector("input").value = "80";
  knopf(element, "Weiter").ausloesen("click");
  await abwarten();
  knopf(element, "Ändern").ausloesen("click");
  await abwarten();
  const text = (wurzel(element).querySelector(".eb-meldung") || {}).textContent || "";
  if (!text.includes("läuft nur vorwärts") || !/80\s*°C/.test(text) || !/90\s*°C/.test(text) || text.includes("nicht geschrieben")) {
    throw new Error(`Abweisung des Zählers lautet ${text}`);
  }
  faelle.push("Zähler: Grund der Abweisung mit neuem Wert und Stand");
}

// --- Angenommen, aber nicht zurückgelesen: geschrieben, noch nicht bestätigt --
{
  const antworten = {
    schreiben: () => ({ geschrieben: true, bestaetigt: false, alt: "75.0", wert: { ...antwortLesen().bereiche[0].werte[0], unbestaetigt: true } }),
  };
  const { element } = await oeffnen({ antworten });
  wurzel(element).querySelector(`[data-oid="${OID}"]`).ausloesen("click");
  wurzel(element).querySelector(".eb-zahlfeld").querySelector("input").value = "72";
  knopf(element, "Weiter").ausloesen("click");
  await abwarten();
  knopf(element, "Ändern").ausloesen("click");
  await abwarten();
  const meldung = wurzel(element).querySelector(".eb-meldung");
  const text = (meldung && meldung.textContent) || "";
  if (!text.includes("72") || !text.includes("noch nicht bestätigt")) throw new Error(`unbestätigt lautet ${text}`);
  if (meldung.classList.contains("warm") || meldung.classList.contains("gut")) throw new Error("unbestätigt steht als Fehler oder Erfolg da");
  faelle.push("unbestätigt: geschrieben, noch nicht bestätigt, kein Fehler");
  const zeile = wurzel(element).querySelector(`[data-oid="${OID}"]`).textContent;
  if (!zeile.includes("Nicht bestätigt") || !zeile.includes("75") || zeile.includes("72")) throw new Error(`die Zeile lautet ${zeile}`);
  faelle.push("unbestätigt: die Zeile zeigt den gelesenen Wert als nicht bestätigt");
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
  await abwarten();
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
  await abwarten();
  if (wurzel(element).querySelector(".dialog-vergleich")) throw new Error("ein Wert außerhalb des Bereichs kam bis zur Rückfrage");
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

// --- Fristen zählen ab Empfang der Antwort, ohne Uhr des Servers ------------
{
  const verlaengern = () => ({ rest_s: 900, rest_spaetestens_s: 3000 });
  const { element, gerufen } = await oeffnen({ antworten: { verlaengern } });
  const frist = () => wurzel(element).querySelector(".eb-frist-text").textContent;
  if (!frist().startsWith("Noch 60\u202fmin")) throw new Error(`Frist nach dem Öffnen: ${frist()}`);
  uhr.ms += 10 * 60000;
  zeit.takteAusloesen(15000);
  if (!frist().startsWith("Noch 50\u202fmin")) throw new Error(`Frist nach 10 min: ${frist()}`);
  wurzel(element).querySelector('[data-aktion="verlaengern"]').ausloesen("click");
  await abwarten();
  reiter(element, "wartung").ausloesen("click", { detail: 1 });
  const rest = () => reiter(element, "service").querySelector(".eb-restzeit").textContent;
  if (!/15\u202fmin/.test(rest())) throw new Error(`Restzeit nach dem Verlängern: ${rest()}`);
  uhr.ms += 15 * 60000 + 1000;
  zeit.takteAusloesen(15000);
  await abwarten();
  if (element._ebene || !arten(gerufen).includes("schliessen")) throw new Error("die abgelaufene Frist schloss die Sitzung nicht");
  faelle.push("Fristen: Rest ab Empfang, Ablauf schließt");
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
  if (wurzel(element).querySelector(".eb-blase") || taste.classList.contains("eb-haelt")) throw new Error("die Blase kam vor der halben Sekunde");
  zeit.zeitBis(500);
  const blase = wurzel(element).querySelector(".eb-blase");
  if (!blase || !taste.classList.contains("eb-haelt")) throw new Error("nach einer halben Sekunde fehlen Ring und Blase");
  if (!blase.textContent.includes("3 s")) throw new Error(`Restzeit nach einer halben Sekunde: ${blase.textContent}`);
  if (knopf(element, "Öffnen")) throw new Error("die Rückfrage kam vor drei Sekunden");
  zeit.zeitBis(3000);
  if (!knopf(element, "Öffnen")) throw new Error("nach drei Sekunden keine Rückfrage");
  taste.ausloesen("pointerup");
  taste.ausloesen("click", { detail: 1 });
  if (!knopf(element, "Öffnen")) throw new Error("der Klick beim Loslassen schloss die Rückfrage");
  faelle.push("langer Druck: Rückfrage, Loslassen lässt sie stehen");
}

// --- Loslassen vor der Zeit bricht ab -----------------------------------------
{
  const { element } = panelBauen();
  const taste = reiter(element, "wartung");
  const { element: panel } = panelBauen({ reiter: "uebersicht" });
  const tipp = reiter(panel, "wartung");
  let haelt = false;
  tipp.classList.add = ((hinzu) => (name) => ((haelt ||= name === "eb-haelt"), hinzu(name)))(tipp.classList.add.bind(tipp.classList));
  halten(tipp);
  tipp.ausloesen("pointerup");
  tipp.ausloesen("click", { detail: 1 });
  zeit.zeitLaufenLassen();
  if (haelt || wurzel(panel).querySelector(".eb-blase")) throw new Error("ein kurzer Tipp zeigte den Ring");
  if (panel._reiter !== "wartung") throw new Error("ein kurzer Tipp wechselte den Reiter nicht");
  faelle.push("kurzer Druck: keine Rückfrage, kein Ring, Reiter wechselt");
}

// --- Abgebrochener langer Druck wechselt den Reiter nicht ----------------------
for (const [art, abbruch] of [
  ["Loslassen nach 1,5 s", (taste) => taste.ausloesen("pointerup")],
  ["Wegziehen", (taste) => { taste.ausloesen("pointerleave"); zeit.fenster.ausloesen("pointerup"); }],
]) {
  const { element } = panelBauen({ reiter: "uebersicht" });
  const taste = reiter(element, "wartung");
  halten(taste);
  zeit.zeitBis(1500);
  abbruch(taste);
  taste.ausloesen("click", { detail: 1 });
  zeit.zeitLaufenLassen();
  if (knopf(element, "Öffnen")) throw new Error(`${art}: Rückfrage trotz Abbruch`);
  if (element._reiter !== "uebersicht") throw new Error(`${art}: der Reiter wechselte`);
  faelle.push(`abgebrochener langer Druck (${art}): Reiter bleibt`);
}

// --- Verschieben beim Halten bricht ab ----------------------------------------
{
  const { element } = panelBauen();
  const taste = reiter(element, "wartung");
  halten(taste);
  taste.ausloesen("pointermove", { clientX: 25, clientY: 10 });
  zeit.zeitLaufenLassen();
  if (knopf(element, "Öffnen") || wurzel(element).querySelector(".eb-blase")) throw new Error("Verschieben brach das Halten nicht ab");
  faelle.push("Verschieben beim Halten: keine Rückfrage");
}

// --- Neuaufbau beim Halten bricht ab ------------------------------------------
{
  const { element } = panelBauen();
  halten(reiter(element, "wartung"));
  element._gebaut = false;
  element._zeichnen();
  zeit.zeitLaufenLassen();
  if (knopf(element, "Öffnen") || wurzel(element).querySelector(".eb-blase")) throw new Error("nach dem Neuaufbau öffnete die Rückfrage ohne Finger");
  faelle.push("Neuaufbau beim Halten: keine Rückfrage");
}

// --- Der Klick beim Loslassen wechselt den Reiter nicht -----------------------
{
  const { element } = panelBauen({ reiter: "uebersicht" });
  const taste = reiter(element, "wartung");
  halten(taste);
  zeit.zeitLaufenLassen();
  if (!knopf(element, "Öffnen")) throw new Error("nach dem Halten keine Rückfrage");
  taste.ausloesen("pointerup");
  taste.ausloesen("click", { detail: 1 });
  if (element._reiter !== "uebersicht") throw new Error("der Klick beim Loslassen wechselte den Reiter");
  taste.ausloesen("click", { detail: 1 });
  if (element._reiter !== "wartung") throw new Error("nach dem Halten wechselt die Taste nicht mehr");
  faelle.push("langer Druck auf anderem Reiter: Loslassen wechselt nicht");
}

// --- Verborgene Seite liest nicht ---------------------------------------------
{
  const { element, gerufen } = await oeffnen();
  gerufen.length = 0;
  document.visibilityState = "hidden";
  zeit.takteAusloesen(30000);
  await abwarten();
  document.visibilityState = "visible";
  if (arten(gerufen).includes("lesen")) throw new Error("auf einer verborgenen Seite liest das Panel");
  if (!element._ebene) throw new Error("die verborgene Seite schloss die Sitzung");
  faelle.push("verborgene Seite: kein Lesen");
}

// --- Neuaufbau liest nicht, der Wechsel in den Reiter holt nach ----------------
{
  const { element, gerufen } = await oeffnen();
  gerufen.length = 0;
  uhr.ms += 10000;
  element._gebaut = false;
  element._zeichnen();
  await abwarten();
  if (arten(gerufen).includes("lesen")) throw new Error("der Neuaufbau löste eine Lesung aus");
  reiter(element, "wartung").ausloesen("click", { detail: 1 });
  reiter(element, "service").ausloesen("click", { detail: 1 });
  await abwarten();
  if (arten(gerufen).filter((art) => art === "lesen").length !== 1) throw new Error(`Wechsel in den Reiter: ${arten(gerufen)}`);
  faelle.push("Takte: Neuaufbau liest nicht, Wechsel in den Reiter liest nach");
}

// --- Abbruch während des Öffnens schließt die neue Sitzung --------------------
{
  const auf = aufschub();
  const { element, gerufen } = panelBauen({ antworten: { oeffnen: () => auf.versprechen } });
  halten(reiter(element, "wartung"));
  zeit.zeitLaufenLassen();
  knopf(element, "Öffnen").ausloesen("click");
  await abwarten();
  document.ausloesen("keydown", { key: "Escape" });
  auf.loesen(antwortLesen("service"));
  await abwarten();
  if (element._ebene || reiter(element, "service")) throw new Error("nach dem Abbruch blieb die Sitzung offen");
  if (!gerufen.some((nachricht) => nachricht.type.endsWith("/schliessen") && nachricht.geraet === GERAET)) {
    throw new Error("nach dem Abbruch fehlt das Schließen am Server");
  }
  faelle.push("Abbruch beim Öffnen: Sitzung wieder geschlossen");
}

// --- Abbruch lässt eine schon offene Sitzung stehen ---------------------------
{
  const auf = aufschub();
  let erstes = true;
  const antworten = { oeffnen: () => (erstes ? ((erstes = false), antwortLesen("service")) : auf.versprechen) };
  const { element, gerufen } = await oeffnen({ antworten });
  halten(reiter(element, "wartung"));
  zeit.zeitLaufenLassen();
  knopf(element, "Öffnen").ausloesen("click");
  await abwarten();
  document.ausloesen("keydown", { key: "Escape" });
  auf.loesen(antwortLesen("service"));
  await abwarten();
  if (!element._ebene) throw new Error("die offene Sitzung ging verloren");
  if (arten(gerufen).includes("schliessen")) throw new Error("der Abbruch schloss die schon offene Sitzung");
  faelle.push("Abbruch bei offener Sitzung: Sitzung bleibt");
}

// --- Die Antwort einer alten Sitzung beendet die neue nicht -------------------
{
  const auf = aufschub();
  const { element, gerufen } = await oeffnen({ antworten: { verlaengern: () => auf.versprechen } });
  wurzel(element).querySelector('[data-aktion="verlaengern"]').ausloesen("click");
  await abwarten();
  const neue = { ...element._ebene };
  element._ebene = neue;
  auf.ablehnen({ code: "keine_sitzung", message: "keine_sitzung" });
  await abwarten();
  if (element._ebene !== neue || arten(gerufen).includes("schliessen")) throw new Error("die Antwort der alten Sitzung beendete die neue");
  faelle.push("Verlängern: Antwort einer alten Sitzung lässt die neue offen");
}

// --- Lesefehler stehen in der Sprache der Anlage ------------------------------
{
  const englisch = structuredClone(daten);
  englisch.anlagen[0].sprache = "en";
  englisch.anlagen[0].texte = { "Die Steuerung antwortet nicht.": "The controller is not responding." };
  const antworten = {
    lesen: () => {
      throw { code: "nicht_erreichbar", message: "nicht_erreichbar" };
    },
  };
  const { element } = await oeffnen({ antworten, daten: englisch });
  zeit.takteAusloesen(30000);
  await abwarten();
  const text = (wurzel(element).querySelector(".eb-meldung") || {}).textContent;
  if (text !== "The controller is not responding.") throw new Error(`Lesefehler lautet ${text}`);
  faelle.push("Lesefehler: Text in der Sprache der Anlage");
}

// --- Pfeil hoch und runter in der Menüliste -----------------------------------
{
  const { element } = await oeffnen();
  const menues = wurzel(element).querySelector(".eb-menues");
  const tasten = menues.querySelectorAll('[role="tab"]');
  tasten[0].focus();
  menues.ausloesen("keydown", { key: "ArrowDown", target: tasten[0] });
  if (wurzel(element).activeElement !== tasten[1]) throw new Error("Pfeil runter bewegt den Fokus nicht");
  menues.ausloesen("keydown", { key: "ArrowUp", target: tasten[1] });
  if (wurzel(element).activeElement !== tasten[0]) throw new Error("Pfeil hoch bewegt den Fokus nicht");
  faelle.push("Menüliste: Pfeil hoch und runter");
}

// --- Der Grund für „nur lesbar“ steht an der Zeile, ein gemeinsamer einmal ----
{
  const { element } = await oeffnen();
  const zeile = wurzel(element).querySelector('[data-oid="/1/15/0/20/11/0"]');
  const grund = zeile && zeile.querySelector(".eb-grund");
  if (!grund || grund.textContent !== "Kein Bereich von der Steuerung") throw new Error(`Grund an der Zeile: ${grund && grund.textContent}`);
  if (wurzel(element).querySelector(`[data-oid="${OID}"]`).querySelector(".eb-grund")) throw new Error("ein stellbarer Wert trägt einen Grund");
  wurzel(element).querySelector('[data-bereich="1"]').ausloesen("click");
  const gruende = wurzel(element).querySelector(".eb-werte").querySelectorAll(".eb-grund");
  if (gruende.length !== 1 || gruende[0].tagName !== "P" || gruende[0].textContent !== "Estrichprogramm nur lesbar") {
    throw new Error(`gemeinsamer Grund: ${gruende.map((el) => el.textContent)}`);
  }
  faelle.push("nur lesbar: Grund an der Zeile, gemeinsamer Grund einmal");
}

// --- Auswahl außerhalb der Liste schreibt nicht -------------------------------
{
  const { element, gerufen } = await oeffnen();
  wurzel(element).querySelector(`[data-oid="${SPERRE}"]`).ausloesen("click");
  wurzel(element).querySelector("select").value = "7";
  knopf(element, "Weiter").ausloesen("click");
  await abwarten();
  if (wurzel(element).querySelector(".dialog-vergleich")) throw new Error("eine Auswahl außerhalb der Liste kam bis zur Rückfrage");
  if (!wurzel(element).querySelector(".eb-fehler").textContent) throw new Error("kein Hinweis zur Auswahl");
  if (arten(gerufen).includes("schreiben")) throw new Error("eine Auswahl außerhalb der Liste wurde geschrieben");
  faelle.push("Auswahl außerhalb der Liste: Hinweis, keine Rückfrage");
}

// --- Der aktuelle Wert liegt außerhalb des Bereichs ---------------------------
{
  const ausserhalb = () => {
    const antwort = antwortLesen("service");
    antwort.bereiche[0].werte[0].wert = "90.0";
    return antwort;
  };
  const { element } = await oeffnen({ antworten: { oeffnen: ausserhalb, lesen: ausserhalb } });
  wurzel(element).querySelector(`[data-oid="${OID}"]`).ausloesen("click");
  const hinweis = wurzel(element).querySelector(".eb-hinweis");
  if (!hinweis || !hinweis.textContent.includes("90")) throw new Error(`Hinweis lautet ${hinweis && hinweis.textContent}`);
  faelle.push("Wert außerhalb des Bereichs: Hinweis in der Eingabe");
}

// --- Lesen ohne Änderung lässt die Karte stehen, neue Werte an Ort und Stelle --
{
  let wert = "75.0";
  const lesen = () => {
    const antwort = antwortLesen("service");
    antwort.bereiche[0].werte[0].wert = wert;
    return antwort;
  };
  const { element, gerufen } = await oeffnen({ antworten: { oeffnen: lesen, lesen } });
  const vorher = wurzel(element).querySelector(`[data-oid="${OID}"]`);
  zeit.takteAusloesen(30000);
  await abwarten();
  if (!arten(gerufen).includes("lesen")) throw new Error("der Takt las nicht");
  if (wurzel(element).querySelector(`[data-oid="${OID}"]`) !== vorher) throw new Error("ohne Änderung baute das Lesen die Zeile neu");
  wert = "76.0";
  zeit.takteAusloesen(30000);
  await abwarten();
  const nachher = wurzel(element).querySelector(`[data-oid="${OID}"]`);
  if (nachher !== vorher || !nachher.textContent.includes("76")) throw new Error(`neuer Wert: ${nachher.textContent}`);
  nachher.ausloesen("click");
  if (wurzel(element).querySelector(".eb-zahlfeld").querySelector("input").value !== "76") throw new Error("die Eingabe beginnt beim alten Wert");
  faelle.push("Lesen: ohne Änderung bleibt die Karte, neue Werte an Ort und Stelle");
}

// --- Bereich und Schritt kommen vom Server, in der Sprache der Sitzung --------
{
  const englisch = () => {
    const antwort = antwortLesen("service");
    antwort.bereiche[0].werte[0].bereich_text = "35 to 85 °C in steps of 1 °C";
    return antwort;
  };
  const { element } = await oeffnen({ antworten: { oeffnen: englisch, lesen: englisch } });
  wurzel(element).querySelector(`[data-oid="${OID}"]`).ausloesen("click");
  const neben = wurzel(element).querySelector(".eb-dialog").querySelector(".eb-neben");
  if (!neben || neben.textContent !== "35 to 85 °C in steps of 1 °C") throw new Error(`Bereich lautet ${neben && neben.textContent}`);
  faelle.push("Eingabe: Bereich und Schritt vom Server");
}

// --- Gerundet wird in Schritten ab dem Minimum, wie am Server -----------------
{
  const zwei = () => {
    const antwort = antwortLesen("service");
    Object.assign(antwort.bereiche[0].werte[0], { schritt: 2 });
    return antwort;
  };
  const antworten = {
    oeffnen: zwei,
    lesen: zwei,
    schreiben: (nachricht) => ({ geschrieben: true, bestaetigt: true, wert: { ...zwei().bereiche[0].werte[0], wert: `${nachricht.wert}.0` } }),
  };
  const { element, gerufen } = await oeffnen({ antworten });
  wurzel(element).querySelector(`[data-oid="${OID}"]`).ausloesen("click");
  wurzel(element).querySelector(".eb-zahlfeld").querySelector("input").value = "40";
  knopf(element, "Weiter").ausloesen("click");
  await abwarten();
  knopf(element, "Ändern").ausloesen("click");
  await abwarten();
  const schreiben = gerufen.find((nachricht) => nachricht.type === "heatnexus/service/schreiben");
  if (!schreiben || schreiben.wert !== 41) throw new Error(`Rundung schrieb ${JSON.stringify(schreiben)}`);
  faelle.push("Rundung: Schritte ab dem Minimum wie am Server");
}

// --- Erstes Lesen: Gerüst sofort, Fortschritt, Takt von einer Sekunde ---------
{
  let stand = { liest: true, fortschritt: { gelesen: 0, menues: 4 } };
  const mitStand = (ebene = "service") => {
    const antwort = { ...antwortLesen(ebene), ...stand };
    if (stand.liest && antwort.bereiche.length) {
      antwort.bereiche[0].werte = antwort.bereiche[0].werte.map((e) => ({ ...e, wert: null, gelesen: false, schreibbar: false, nur_lesen: null }));
    }
    return antwort;
  };
  const { element, gerufen } = await oeffnen({ antworten: { oeffnen: () => mitStand(), lesen: (n) => mitStand(n.ebene) } });
  const fortschritt = () => wurzel(element).querySelector(".eb-fortschritt");
  const lesungen = () => arten(gerufen).filter((art) => art === "lesen").length;
  if (!fortschritt() || fortschritt().textContent !== "0 von 4 Menüs gelesen") throw new Error(`Fortschritt: ${fortschritt() && fortschritt().textContent}`);
  if (zeilenVon(element).length !== 3) throw new Error("das Gerüst steht nicht sofort da");
  if (wurzel(element).querySelector(".eb-nurlesen")) throw new Error("ungelesene Werte tragen „Nur lesen“");
  if (wurzel(element).querySelector(`[data-oid="${OID}"]`).tagName === "BUTTON") throw new Error("ein ungelesener Wert ist stellbar");
  stand = { liest: true, fortschritt: { gelesen: 3, menues: 4 } };
  zeit.takteAusloesen(1000);
  await abwarten();
  if (lesungen() !== 1) throw new Error(`der Takt von einer Sekunde las ${lesungen()}-mal`);
  if (fortschritt().textContent !== "3 von 4 Menüs gelesen") throw new Error(`Fortschritt: ${fortschritt().textContent}`);
  if (fortschritt().querySelector(".eb-balken").firstChild.style.width !== "75%") throw new Error("der Balken folgt nicht");
  stand = { liest: false, fortschritt: { gelesen: 4, menues: 4 } };
  zeit.takteAusloesen(1000);
  await abwarten();
  if (fortschritt()) throw new Error("der Fortschritt bleibt nach dem Lesen stehen");
  if (wurzel(element).querySelector(`[data-oid="${OID}"]`).tagName !== "BUTTON") throw new Error("der gelesene Wert ist nicht stellbar");
  const danach = lesungen();
  zeit.takteAusloesen(1000);
  await abwarten();
  if (lesungen() !== danach) throw new Error("nach dem ersten Lesen fragt das Panel weiter jede Sekunde");
  faelle.push("erstes Lesen: Gerüst sofort, Fortschritt, Takt von einer Sekunde");
}

// --- Abgerissene Verbindung: eigener Text, die nächste Antwort nimmt ihn weg ----
{
  let weg = false;
  const lesen = (nachricht) => {
    if (weg) throw { type: "result", success: false, error: { code: 3, message: "Connection lost" } };
    return antwortLesen(nachricht.ebene);
  };
  const { element } = await oeffnen({ antworten: { lesen } });
  weg = true;
  zeit.takteAusloesen(30000);
  await abwarten();
  const text = (wurzel(element).querySelector(".eb-meldung") || {}).textContent;
  if (text !== "Die Verbindung zu Home Assistant ist unterbrochen.") throw new Error(`Abriss lautet ${text}`);
  if (!element._ebene) throw new Error("der Abriss schloss die Sitzung");
  if (element._ebeneCode(3) !== "verbindung_weg") throw new Error("ohne Verbindung (Zahl 3) gilt nicht als Abriss");
  weg = false;
  zeit.takteAusloesen(30000);
  await abwarten();
  if (wurzel(element).querySelector(".eb-meldung")) throw new Error("nach dem Wiederverbinden bleibt die Meldung");
  faelle.push("Verbindung weg: eigener Text, nächste Antwort nimmt ihn weg");
}

// --- Das erste Lesen scheitert an der Zeitgrenze ------------------------------
{
  const antwort = () => ({ ...antwortLesen("service"), liest: false, fehler: "zeitueberschreitung" });
  const { element } = await oeffnen({ antworten: { oeffnen: antwort, lesen: antwort } });
  const text = (wurzel(element).querySelector(".eb-meldung") || {}).textContent;
  if (text !== "Die Steuerung hat nicht alle Menüs rechtzeitig geliefert.") throw new Error(`Zeitgrenze lautet ${text}`);
  faelle.push("Zeitgrenze: Text in der Ansicht");
}

// --- Gerätewechsel in der Ansicht: alte Sitzung zu, Ebene und Bereich bleiben ---
{
  const drei = structuredClone(daten);
  drei.anlagen[0].geraete = [
    { kennung: GERAET, name: "Kessel" },
    { kennung: "SN1-14-0", name: "Heizkreis" },
    { kennung: "SN1-16-1", name: "Puffer" },
  ];
  const antworten = { oeffnen: (nachricht) => ({ ...antwortLesen(nachricht.ebene || "service"), geraet: nachricht.geraet }) };
  const { element, gerufen } = await oeffnen({ antworten, daten: drei });
  const leiste = () => wurzel(element).querySelector(".eb-karte").querySelector(".eb-geraete");
  if (!leiste() || leiste().querySelectorAll("button").length !== 3) throw new Error("in der Ansicht fehlt die Wahl der Geräte");
  wurzel(element).querySelector('[data-bereich="1"]').ausloesen("click");
  leiste().querySelectorAll("button")[1].ausloesen("click");
  await abwarten();
  const auf = gerufen.filter((nachricht) => nachricht.type.endsWith("/oeffnen")).pop();
  if (auf.geraet !== "SN1-14-0" || auf.ebene !== "service") throw new Error(`Wechsel öffnete ${JSON.stringify(auf)}`);
  if (!gerufen.some((nachricht) => nachricht.type.endsWith("/schliessen") && nachricht.geraet === GERAET)) throw new Error("der Wechsel ließ die alte Sitzung offen");
  if (element._ebene.geraet !== "SN1-14-0" || element._reiter !== "service") throw new Error("der Wechsel verließ die Ansicht");
  if (wurzel(element).querySelector('[data-bereich="1"]').getAttribute("aria-selected") !== "true") throw new Error("der gleichnamige Bereich blieb nicht gewählt");
  if (leiste().querySelectorAll("button")[1].getAttribute("aria-selected") !== "true") throw new Error("die Leiste markiert das neue Gerät nicht");
  wurzel(element).querySelector('[data-ebene="oem"]').ausloesen("click");
  await abwarten();
  leiste().querySelectorAll("button")[2].ausloesen("click");
  await abwarten();
  const zweiter = gerufen.filter((nachricht) => nachricht.type.endsWith("/oeffnen")).pop();
  if (zweiter.ebene !== "oem" || element._ebene.ebene !== "oem") throw new Error("der Wechsel ließ die Werksebene nicht stehen");
  faelle.push("Gerätewechsel: alte Sitzung zu, Ebene und Bereich bleiben");
}

// --- Die Leiste markiert ein Gerät erst, wenn der Wechsel gelungen ist ---------
{
  const drei = structuredClone(daten);
  drei.anlagen[0].geraete = [
    { kennung: GERAET, name: "Kessel" },
    { kennung: "SN1-14-0", name: "Heizkreis" },
    { kennung: "SN1-16-1", name: "Puffer" },
  ];
  const offen = { [GERAET]: null };
  const antworten = {
    oeffnen: (nachricht) => {
      const antwort = { ...antwortLesen(nachricht.ebene || "service"), geraet: nachricht.geraet };
      if (nachricht.geraet === GERAET) return antwort;
      offen[nachricht.geraet] = aufschub();
      return offen[nachricht.geraet].versprechen.then(() => antwort);
    },
  };
  const { element } = await oeffnen({ antworten, daten: drei });
  const markiert = () =>
    wurzel(element).querySelector(".eb-karte").querySelector(".eb-geraete").querySelectorAll("button")
      .map((taste) => taste.getAttribute("aria-selected"));
  const tasten = () => wurzel(element).querySelector(".eb-karte").querySelector(".eb-geraete").querySelectorAll("button");
  tasten()[1].ausloesen("click");
  await abwarten();
  if (markiert().join() !== "true,false,false") throw new Error(`während des Wechsels markiert: ${markiert()}`);
  tasten()[2].ausloesen("click");
  await abwarten();
  if (markiert().join() !== "true,false,false") throw new Error(`zweiter Tipp während des Wechsels markiert: ${markiert()}`);
  offen["SN1-14-0"].loesen();
  await abwarten();
  if (markiert().join() !== "false,true,false") throw new Error(`nach dem Wechsel markiert: ${markiert()}`);
  faelle.push("Gerätewechsel: Markierung erst nach gelungenem Wechsel");
}

// --- Mit einem Gerät steht keine Wahl in der Ansicht --------------------------
{
  const eins = structuredClone(daten);
  eins.anlagen[0].geraete = [{ kennung: GERAET, name: "Kessel" }];
  const { element } = await oeffnen({ daten: eins });
  if (wurzel(element).querySelector(".eb-karte").querySelector(".eb-geraete")) throw new Error("ein einzelnes Gerät steht als Wahl da");
  faelle.push("ein Gerät: keine Wahl in der Ansicht");
}

// --- Ein Lesefehler geht der alten Meldung vom Schreiben vor -------------------
{
  const { element } = await oeffnen({
    antworten: { lesen: () => Promise.reject({ code: "nicht_erreichbar" }), oeffnen: () => ({ ...antwortLesen("service"), vorgemerkt: 2 }) },
  });
  const offen = element._ebene;
  if (offen.vorgemerkt !== 2) throw new Error(`vorgemerkt nach dem Öffnen: ${offen.vorgemerkt}`);
  offen.meldung = { art: "gut", text: "Geändert auf 70 °C." };
  await element._ebeneLesen();
  const text = String(element._ebeneMeldung(offen).textContent);
  if (text !== "Die Steuerung antwortet nicht.") throw new Error(`nach dem Lesefehler steht: ${text}`);
  faelle.push("Lesefehler: verdeckt keine alte Meldung");
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
