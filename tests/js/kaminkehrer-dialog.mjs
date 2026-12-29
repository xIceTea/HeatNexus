/**
 * Der Rückfragedialog des Kaminkehrers – mit mehr als einem Zahlenfeld.
 *
 * Aufruf: `node kaminkehrer-dialog.mjs <panel.js>`
 *
 * Leistung und Laufzeit gelten beide für die ganze Messung und stehen deshalb
 * vor dem Auslösen fest. Geprüft wird, was von außen zählt: welche Dienste in
 * welcher Reihenfolge gerufen werden und dass ein Abbruch nichts schreibt.
 *
 * Ausgegeben wird eine Zeile je Fall; ein Fehlschlag bricht ab.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
if (!klasse) throw new Error("Die Oberfläche hat kein Element angemeldet");

const AUSLOESER = "button.kaminkehrer_starten";
const BEENDEN = "button.kaminkehrer_beenden";
const ART = "sensor.betriebsart";
const LEISTUNG = "number.kaminkehrer_leistung";
const LAUFZEIT = "number.kaminkehrer_laufzeit";

function panelBauen({ laufzeit = LAUFZEIT, art = "Kessel-Temperatur" } = {}) {
  const element = new klasse();
  const gerufen = [];
  element._hass = {
    states: {
      [AUSLOESER]: { entity_id: AUSLOESER, state: "unknown", attributes: {} },
      [BEENDEN]: { entity_id: BEENDEN, state: "unknown", attributes: {} },
      [ART]: { entity_id: ART, state: art, attributes: {} },
      [LEISTUNG]: {
        entity_id: LEISTUNG,
        state: "50",
        attributes: { unit_of_measurement: "%", min: 30, max: 100, step: 1 },
      },
      [LAUFZEIT]: {
        entity_id: LAUFZEIT,
        state: "90",
        attributes: { unit_of_measurement: "min", min: 0, max: 240, step: 1 },
      },
    },
    callService: async (bereich, dienst, daten) => {
      gerufen.push({ bereich, dienst, daten });
    },
  };
  const eintrag = {
    entity: AUSLOESER,
    titel: "Kaminkehrer",
    symbol: "mdi:account-hard-hat",
    frage: "Der Kessel fährt auf feste Leistung.",
    leistung: LEISTUNG,
    titel_abbrechen: "Kaminkehrer beenden",
    frage_abbrechen: "Der Kessel kehrt in den normalen Betrieb zurück.",
    abbrechen: BEENDEN,
    zustand_an: ART,
    zustand_wenn: ["Kaminkehrerfunktion"],
    ...(laufzeit ? { laufzeit } : {}),
  };
  const taste = element._bedientaste(eintrag, false);
  return { element, taste, gerufen };
}

const abwarten = async () => {
  for (let runde = 0; runde < 8; runde++) await Promise.resolve();
};

const felder = (element) => element.shadowRoot.querySelectorAll(".dialog-zahl");
const knopf = (element, beschriftung) =>
  element.shadowRoot
    .querySelectorAll(".dialog-taste")
    .find((taste) => taste.textContent === beschriftung);

const faelle = [];

// --- Ruht die Befüllung, steht statt „bereit“ da, wann sie zuletzt lief ------
{
  const { element } = panelBauen();
  const zeile = (attributes, art) => {
    element._hass.states["sensor.frei"] = { entity_id: "sensor.frei", state: "Gesperrt", attributes };
    element._hass.states[ART] = { entity_id: ART, state: art, attributes: {} };
    const taste = element._bedientaste(
      { entity: AUSLOESER, titel: "Befüllung anfordern", zustand_an: ART, zustand_wenn: ["Lagerraum befüllen"], zuletzt: "sensor.frei" },
      true
    );
    taste._zeichnen();
    return taste.querySelector(".rueckmeldung").textContent;
  };
  const mit = zeile({ letzte_befuellung: "2026-09-16T12:44:00+00:00" }, "Normalbetrieb");
  if (!/^zuletzt 16\.0?9\.2026/.test(mit)) throw new Error(mit);
  const ohne = zeile({}, "Normalbetrieb");
  if (ohne !== "bereit") throw new Error(ohne);
  const laeuft = zeile({ letzte_befuellung: "2026-09-16T12:44:00+00:00" }, "Lagerraum befüllen");
  if (laeuft !== "läuft") throw new Error(laeuft);
  faelle.push("letzte Befüllung");
}

// --- Beide Werte stehen im selben Dialog und werden beide geschrieben -------
{
  const { element, taste, gerufen } = panelBauen();
  taste.ausloesen("click");
  await abwarten();

  const zahlen = felder(element);
  if (zahlen.length !== 2) throw new Error(`${zahlen.length} Zahlenfelder statt zwei`);
  if (zahlen[0].value !== 50 && zahlen[0].value !== "50") {
    throw new Error(`Leistung stand auf ${zahlen[0].value} statt auf dem gelesenen Wert`);
  }
  zahlen[0].value = "60";
  zahlen[1].value = "120";
  knopf(element, "Starten").ausloesen("click");
  await abwarten();

  const werte = gerufen.filter((ruf) => ruf.dienst === "set_value");
  if (werte.length !== 2) throw new Error(`${werte.length} Schreibvorgänge statt zwei`);
  const nach = Object.fromEntries(werte.map((ruf) => [ruf.daten.entity_id, ruf.daten.value]));
  if (nach[LEISTUNG] !== 60) throw new Error(`Leistung wurde als ${nach[LEISTUNG]} geschrieben`);
  if (nach[LAUFZEIT] !== 120) throw new Error(`Laufzeit wurde als ${nach[LAUFZEIT]} geschrieben`);
  if (!gerufen.some((ruf) => ruf.daten.entity_id === AUSLOESER)) {
    throw new Error("der Kaminkehrer wurde nach den Werten nicht ausgelöst");
  }
  faelle.push("zwei Felder: beide Werte geschrieben, dann ausgelöst");
}

// --- Ein geleertes Feld ist keine 0: Es wird nichts geschrieben, das Fenster bleibt offen ---
{
  const { element, taste, gerufen } = panelBauen();
  taste.ausloesen("click");
  await abwarten();
  const zahlen = felder(element);
  zahlen[1].value = "";
  knopf(element, "Starten").ausloesen("click");
  await abwarten();
  if (gerufen.length) throw new Error(`leeres Feld rief ${JSON.stringify(gerufen)}`);
  if (felder(element).length !== 2) throw new Error("das Fenster schloss sich trotz leerem Feld");

  zahlen[1].value = "120";
  knopf(element, "Starten").ausloesen("click");
  await abwarten();
  if (gerufen.filter((ruf) => ruf.dienst === "set_value").length !== 2) throw new Error("nach dem Ausfüllen fehlt ein Wert");
  faelle.push("leeres Feld: nichts geschrieben, Fenster offen");
}

// --- Abbrechen schreibt nichts ---------------------------------------------
{
  const { element, taste, gerufen } = panelBauen();
  taste.ausloesen("click");
  await abwarten();
  knopf(element, "Abbrechen").ausloesen("click");
  await abwarten();

  if (gerufen.length) throw new Error(`Abbruch rief ${gerufen[0].dienst}`);
  faelle.push("Abbruch: kein Schreibvorgang");
}

// --- Ohne schreibbare Laufzeit bleibt es beim einen Feld --------------------
{
  const { element, taste, gerufen } = panelBauen({ laufzeit: null });
  taste.ausloesen("click");
  await abwarten();

  const zahlen = felder(element);
  if (zahlen.length !== 1) throw new Error(`${zahlen.length} Zahlenfelder statt eines`);
  zahlen[0].value = "70";
  knopf(element, "Starten").ausloesen("click");
  await abwarten();

  const werte = gerufen.filter((ruf) => ruf.dienst === "set_value");
  if (werte.length !== 1 || werte[0].daten.entity_id !== LEISTUNG) {
    throw new Error("ohne Laufzeit wurde etwas anderes als die Leistung geschrieben");
  }
  faelle.push("ohne Laufzeit: nur die Leistung");
}

// --- Läuft der Kaminkehrer, drückt die Kachel die Taste zum Beenden ----------
{
  const { element, taste, gerufen } = panelBauen({ art: "Kaminkehrerfunktion" });
  taste.ausloesen("click");
  await abwarten();
  knopf(element, "Kaminkehrer beenden").ausloesen("click");
  await abwarten();

  const gedrueckt = gerufen.filter((ruf) => ruf.bereich === "button" && ruf.dienst === "press");
  if (gedrueckt.length !== 1 || gedrueckt[0].daten.entity_id !== BEENDEN) {
    throw new Error(`Beenden drückte ${JSON.stringify(gedrueckt)}`);
  }
  if (gerufen.some((ruf) => ruf.dienst === "set_value")) throw new Error("Beenden schrieb Werte");
  faelle.push("läuft: Beenden drückt die Gegentaste");
}

// --- Rot bestätigt nur, was etwas löscht, zurücksetzt, abbricht oder die Heizung stilllegt ---
{
  const farbe = async (oeffnen, ...umgebung) => {
    const bau = panelBauen(...umgebung);
    oeffnen(bau);
    await abwarten();
    const klassen = bau.element.shadowRoot.querySelectorAll(".dialog-taste").at(-1).classList;
    return klassen.contains("verwerfen") ? "rot" : klassen.contains("akzent") ? "akzent" : "ohne";
  };
  const taste = (mehr) => ({ element }) => element._bedientaste({ entity: AUSLOESER, titel: "Taste", frage: "Wirklich?", ...mehr }, false).ausloesen("click");
  const wert = (oid, neu) => ({ element }) => {
    element._ebene = { name: "Gerät", ebene: "service" };
    element._ebeneAendernFragen({ oid, name: "Wert", wert: "1", art: "zahl" }, neu);
  };
  const farben = {
    ohneAngabe: await farbe(({ element }) => element._bestaetigen("Titel", "Frage")),
    kaminkehrerStarten: await farbe((bau) => bau.taste.ausloesen("click")),
    kaminkehrerBeenden: await farbe((bau) => bau.taste.ausloesen("click"), { art: "Kaminkehrerfunktion" }),
    harmlos: await farbe(taste({})),
    zaehler: await farbe(taste({ frage_art: "verwerfen" })),
    meldungLoeschen: await farbe(({ element }) => element._stoerspeicherAktion("loeschen", { id: "1" }, "sensor.x")),
    brennerSperren: await farbe(wert("/1/60/0/39/90/0", 1)),
    brennerFreigeben: await farbe(wert("/1/60/0/39/90/0", 0)),
    heizkreisStandby: await farbe(wert("/1/15/0/3/50/0", 0)),
    heizkreisProgramm: await farbe(wert("/1/15/0/3/50/0", 2)),
  };
  const rot = Object.keys(farben).filter((name) => farben[name] === "rot").join();
  const akzent = Object.keys(farben).filter((name) => farben[name] === "akzent").join();
  if (rot !== "kaminkehrerBeenden,zaehler,meldungLoeschen,brennerSperren,heizkreisStandby") throw new Error(`rot sind ${rot}`);
  if (akzent !== "ohneAngabe,kaminkehrerStarten,harmlos,brennerFreigeben,heizkreisProgramm") throw new Error(`im Akzent sind ${akzent}`);
  faelle.push("Farbe der Bestätigung: rot nur bei Verlust oder Stillstand");
}

// --- Zahlenfelder der Rückfrage: Einheit am Wert, Tasten auf beiden Seiten ------
{
  const { element } = panelBauen();
  const antwort = element._bestaetigen("Titel", "Frage", [
    { beschriftung: "Soll", einheit: "°C", wert: 20 },
    { beschriftung: "Leistung", einheit: "%", wert: 50 },
  ]);
  await abwarten();
  const zeilen = element.shadowRoot.querySelectorAll(".dialog-zahl-zeile").map((zeile) => zeile.textContent);
  if (zeilen[0] !== "Soll−°C+") throw new Error(`°C-Zeile lautet ${JSON.stringify(zeilen[0])}`);
  if (zeilen[1] !== "Leistung−%+") throw new Error(`%-Zeile lautet ${JSON.stringify(zeilen[1])}`);
  const erste = element.shadowRoot.querySelector(".dialog-zahl-zeile");
  erste.querySelectorAll(".zahl-taste").at(-1).ausloesen("click");
  if (Number(erste.querySelector("input").value) !== 21) throw new Error(`Plus ergibt ${erste.querySelector("input").value}`);
  knopf(element, "Abbrechen").ausloesen("click");
  await antwort;
  faelle.push("Zahlenfeld: Einheit am Wert, Plus zählt einen Schritt weiter");
}

// Das Nachsetzen des Abbruchs wartet auf Zeitgeber; die Fälle stehen fest.
process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
