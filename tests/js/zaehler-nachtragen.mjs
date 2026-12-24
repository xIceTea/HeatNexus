/**
 * Fenster „Zählerstand nachtragen“ in den Sondereinstellungen: Rechnen, Rotschaltung, Dienstaufruf, Abweisung des Servers.
 *
 * Aufruf: `node zaehler-nachtragen.mjs <panel.js> <zaehler.js>`. Ausgegeben wird eine Liste der Fälle; ein Fehlschlag bricht ab.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, pfadZaehler] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const { zaehlerPruefen } = await import(pathToFileURL(pfadZaehler).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const STUNDEN = "sensor.biowin_betriebsstunden";
const BRENNSTOFF = "sensor.biowin_brennstoffverbrauch_gesamt";
const STARTS = "sensor.biowin_brennerstarts";
const ZEILEN = [
  { entity: STUNDEN, titel: "Betriebsstunden", teil: "BioWIN", nachtrag: { hoechst: 65534, beschreibbar: true } },
  { entity: BRENNSTOFF, titel: "Brennstoffverbrauch gesamt", teil: "BioWIN", nachtrag: { hoechst: 655, beschreibbar: true } },
  { entity: STARTS, titel: "Brennerstarts", teil: "BioWIN" },
];

function erwarten(bedingung, text) {
  if (!bedingung) throw new Error(text);
}
const abwarten = async () => {
  for (let runde = 0; runde < 8; runde++) await Promise.resolve();
};
const faelle = [];

// --- Rechnen und Gründe ohne Panel ------------------------------------------------
{
  const pruefen = (eingabe, modus = "endstand", mehr = {}) => zaehlerPruefen({ stand: "23800", eingabe, modus, hoechst: 65534, ...mehr });
  const gut = pruefen("24500");
  erwarten(gut.grund === null && gut.neu === 24500, `Endstand: ${JSON.stringify(gut)}`);
  const zuschlag = zaehlerPruefen({ stand: "42.004", eingabe: "12", modus: "zuschlag" });
  erwarten(zuschlag.grund === null && zuschlag.neu === 54.004 && zuschlag.stellen === 3, `Zuschlag: ${JSON.stringify(zuschlag)}`);
  erwarten(zaehlerPruefen({ stand: "42.004", eingabe: "43,5", modus: "endstand" }).neu === 43.5, "ein Komma gilt als Dezimalzeichen");
  // Wie am Server: Der Stand zählt in Schritten seiner Nachkommastellen; was dazwischen liegt, wird abgewiesen.
  const halb = pruefen("2,5", "zuschlag");
  erwarten(halb.grund === "zaehler_schritt" && halb.schritt === 1 && halb.neu === null, `Zuschlag zwischen zwei Schritten: ${JSON.stringify(halb)}`);
  erwarten(pruefen("24500,5").grund === "zaehler_schritt", "Endstand zwischen zwei Schritten");
  erwarten(pruefen("24500,0").grund === null && pruefen("2.00", "zuschlag").neu === 23802, "Nullen am Ende liegen im Schritt");
  erwarten(pruefen("").grund === "leer", "leeres Feld");
  erwarten(pruefen("abc").grund === "keine_zahl" && pruefen("1e5").grund === "keine_zahl", "keine Zahl");
  erwarten(pruefen("0", "zuschlag").grund === "zuschlag_positiv" && pruefen("-3", "zuschlag").grund === "zuschlag_positiv", "Zuschlag ≤ 0");
  erwarten(pruefen("23800").grund === "zaehler_nur_aufwaerts" && pruefen("100").grund === "zaehler_nur_aufwaerts", "Endstand ≤ Ist");
  erwarten(pruefen("70000").grund === "zaehler_ueber_hoechstwert", "über dem Höchstwert");
  erwarten(pruefen("70000", "endstand", { hoechst: 1 }).grund === null, "ein Höchstwert unter dem Stand gilt nicht");
  erwarten(pruefen("24500", "endstand", { beschreibbar: false }).grund === "zaehler_schreibgeschuetzt", "schreibgeschützt");
  erwarten(zaehlerPruefen({ stand: "unavailable", eingabe: "5", modus: "endstand" }).grund === "zaehler_stand_unbekannt", "Stand unbekannt");
  faelle.push("Rechnen: Endstand, Zuschlag in Schritten des Stands, jeder Grund");
}

const PHASE = "sensor.biowin_betriebsphase";

function panelBauen({ fehler = null, warten = null, stunden = "23800" } = {}) {
  const element = new klasse();
  const gerufen = [];
  const zustand = (entity, state, einheit, mehr = {}) => ({
    entity_id: entity,
    state,
    attributes: { unit_of_measurement: einheit, ...mehr },
  });
  element._hass = {
    states: {
      [STUNDEN]: zustand(STUNDEN, stunden, "h"),
      [BRENNSTOFF]: zustand(BRENNSTOFF, "42.004", "t"),
      [STARTS]: zustand(STARTS, "7903", undefined, { state_class: "total_increasing" }),
      [PHASE]: { entity_id: PHASE, state: "Heizen", attributes: {} },
    },
    locale: { language: "de", number_format: "language" },
    callService: async (bereich, dienst, daten, ziel) => {
      gerufen.push({ bereich, dienst, daten, ziel });
      if (warten) await warten;
      if (fehler) throw fehler;
    },
    callWS: async () => ({}),
  };
  element._bindungen = [];
  element._es = { offen: new Set() };
  element._anlagen = () => [{ name: "Haus", wartung: { zaehler: [ZEILEN[0], ZEILEN[2]], brennstoff: [ZEILEN[1]] } }];
  const wartung = document.createElement("div");
  element._wartungZeilen(wartung, ZEILEN);
  wartung.append(element._statuszeile(PHASE, "Betriebsphase"), element._wartungWertkachel(ZEILEN[1]));
  const [karte] = element._sonderkarte();
  element._bindungen.forEach((binden) => binden());
  return { element, gerufen, karte, wartung };
}

const stifte = (karte) => karte.querySelectorAll("button");
const dialogVon = (element) => element.shadowRoot.querySelector(".zn-dialog");
const taste = (wurzel, text) => wurzel.querySelectorAll("button").find((t) => t.textContent === text);
function tippen(dialog, text) {
  const feld = dialog.querySelector(".zn-feld");
  feld.value = text;
  feld.ausloesen("input");
}
const zustandVon = (dialog) => ({
  zeile: dialog.querySelector(".zn-ergebnis").textContent,
  grund: dialog.querySelector(".zn-grund").hidden ? "" : dialog.querySelector(".zn-grund").textContent,
  rot: dialog.classList.contains("falsch"),
  gesperrt: taste(dialog, "Nachtragen").disabled,
});

// --- Sondereinstellungen: je Zähler mit Angaben eine Zeile, die Wartung zeigt nur an ---------------
{
  const { karte, wartung } = panelBauen();
  const tasten = stifte(karte);
  erwarten(tasten.length === 2 && tasten.every((t) => t.textContent === "Nachtragen" && !t.disabled), `Tasten: ${tasten.length}`);
  erwarten(karte.querySelector(".es-sonderwarnung").textContent.startsWith("Auf eigene Gefahr."), "Karte ohne Warnung");
  erwarten(!karte.open, "Karte steht offen");
  erwarten(karte.querySelectorAll(".es-unter")[0].textContent === "BioWIN · 23800\u202fh", karte.querySelectorAll(".es-unter")[0].textContent);
  erwarten(stifte(wartung).length === 0, "die Wartung trägt noch eine Taste");
  const weg = panelBauen({ stunden: "unavailable" });
  erwarten(JSON.stringify(stifte(weg.karte).map((t) => Boolean(t.disabled))) === "[true,false]", "Taste am nicht verfügbaren Zähler");
  const zwei = panelBauen().element;
  zwei._anlagen = () => ["Haus", "Scheune"].map((name) => ({ name, wartung: { zaehler: [ZEILEN[0]] } }));
  stifte(zwei._sonderkarte()[0])[1].ausloesen("click");
  const ort = dialogVon(zwei).querySelector(".dialog-text").textContent;
  erwarten(ort === "Scheune · BioWIN · Betriebsstunden", `Fenster bei zwei Anlagen: ${ort}`);
  const ohne = panelBauen().element;
  ohne._anlagen = () => [{ name: "Haus", wartung: { zaehler: [ZEILEN[2]] } }, { name: "Ohne Wartung" }];
  erwarten(ohne._sonderkarte().length === 0, "Karte ohne Zähler");
  faelle.push("Sondereinstellungen: Warnung, Zeile je Zähler, Wartung ohne Taste");
}

// --- Zählerstände und Zustände in Textfarbe ---------------------------------------
{
  const { wartung } = panelBauen();
  const werte = wartung.querySelectorAll(".wert");
  const gruen = werte.filter((wert) => wert.classList.contains("zustand")).map((wert) => wert.textContent);
  erwarten(werte.length === 5 && JSON.stringify(gruen) === "[]", `grün: ${JSON.stringify(gruen)}`);
  faelle.push("Farbe: Zähler und Zustand in Textfarbe");
}

// --- Gültiger Endstand: Zeile rechnet live, Dienst bekommt den Wert -----------------
{
  const { element, gerufen, karte } = panelBauen();
  stifte(karte)[0].ausloesen("click");
  const dialog = dialogVon(element);
  erwarten(dialog, "kein Fenster nach dem Stift");
  const leer = zustandVon(dialog);
  erwarten(leer.zeile === "Ist 23.800\u202fh → neu –" && !leer.rot && leer.gesperrt, `leer: ${JSON.stringify(leer)}`);
  tippen(dialog, "24500");
  const gut = zustandVon(dialog);
  erwarten(gut.zeile === "Ist 23.800\u202fh → neu 24.500\u202fh" && !gut.rot && !gut.gesperrt, `gültig: ${JSON.stringify(gut)}`);
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  const ruf = gerufen[0];
  erwarten(gerufen.length === 1 && ruf.dienst === "zaehler_nachtragen" && ruf.ziel.entity_id === STUNDEN, JSON.stringify(gerufen));
  erwarten(JSON.stringify(ruf.daten) === '{"wert":24500}', `Daten: ${JSON.stringify(ruf.daten)}`);
  faelle.push("Endstand: Ist → neu live, Dienst mit wert");
}

// --- Zuschlag: Umschalter, Stellen des Stands, Dienst bekommt dazu -------------------
{
  const { element, gerufen, karte } = panelBauen();
  stifte(karte)[1].ausloesen("click");
  const dialog = dialogVon(element);
  taste(dialog, "Erhöhen um").ausloesen("click");
  tippen(dialog, "12");
  const stand = zustandVon(dialog);
  erwarten(stand.zeile === "Ist 42,004\u202ft → neu 54,004\u202ft" && !stand.gesperrt, `Zuschlag: ${JSON.stringify(stand)}`);
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  erwarten(JSON.stringify(gerufen[0].daten) === '{"dazu":12}', `Daten: ${JSON.stringify(gerufen[0].daten)}`);
  faelle.push("Zuschlag: Umschalter, Stellen des Stands, Dienst mit dazu");
}

// --- Während der Übertragung: Zeile „Wird übertragen …“ bis zur Antwort ----------------
{
  let antworten;
  const warten = new Promise((fertig) => {
    antworten = fertig;
  });
  const { element, karte } = panelBauen({ warten });
  stifte(karte)[0].ausloesen("click");
  const dialog = dialogVon(element);
  const lage = () => {
    const zeile = dialog.querySelector(".zn-lage");
    return zeile && !zeile.hidden ? zeile.textContent : "";
  };
  erwarten(lage() === "", `vor dem Tippen: ${lage()}`);
  tippen(dialog, "24500");
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  erwarten(lage() === "Wird übertragen …" && taste(dialog, "Nachtragen").disabled, `während: ${lage()}`);
  antworten();
  await abwarten();
  erwarten(!dialogVon(element), "Fenster nach der Antwort offen");
  faelle.push("Übertragung: Zeile bis zur Antwort");
}
{
  const fehler = Object.assign(new Error("x"), { translation_key: "zaehler_nur_aufwaerts", translation_placeholders: { stand: "24600", wert: "24500" } });
  const { element, karte } = panelBauen({ fehler });
  stifte(karte)[0].ausloesen("click");
  const dialog = dialogVon(element);
  tippen(dialog, "24500");
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  erwarten(dialog.querySelector(".zn-lage").hidden, "Zeile bleibt nach der Abweisung stehen");
  faelle.push("Übertragung: Zeile weg nach Abweisung");
}

// --- Rot: Grund in einem Satz, Taste gesperrt, nichts geschrieben --------------------
{
  const { element, gerufen, karte } = panelBauen();
  stifte(karte)[0].ausloesen("click");
  const dialog = dialogVon(element);
  const faelleRot = [
    ["23500", "Der neue Wert 23.500\u202fh muss über dem aktuellen Stand 23.800\u202fh liegen."],
    ["70000", "Der Wert 70.000\u202fh liegt über dem Höchstwert 65.534\u202fh"],
    ["12x", "Der Wert ist keine Zahl."],
  ];
  for (const [eingabe, satz] of faelleRot) {
    tippen(dialog, eingabe);
    const rot = zustandVon(dialog);
    erwarten(rot.rot && rot.gesperrt && rot.grund.includes(satz), `${eingabe}: ${JSON.stringify(rot)}`);
  }
  taste(dialog, "Erhöhen um").ausloesen("click");
  tippen(dialog, "0");
  erwarten(zustandVon(dialog).grund === "Der Betrag muss über null liegen.", "Zuschlag 0 ohne Grund");
  tippen(dialog, "2,5");
  const halb = zustandVon(dialog);
  erwarten(halb.gesperrt && halb.grund === "Dieser Zähler läuft in Schritten von 1\u202fh. Der Wert 2,5\u202fh passt nicht dazu.", `2,5: ${JSON.stringify(halb)}`);
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  erwarten(gerufen.length === 0, "trotz roter Eingabe geschrieben");
  faelle.push("Rot: Grund, gesperrte Taste, kein Aufruf");
}

// --- Schreibgeschützt: rot schon beim Öffnen -----------------------------------------
{
  const { element } = panelBauen();
  element._zaehlerFenster({ ...ZEILEN[0], nachtrag: { hoechst: 65534, beschreibbar: false } });
  const zu = zustandVon(dialogVon(element));
  erwarten(zu.rot && zu.gesperrt && zu.grund === "Die Anlage meldet diesen Zähler als schreibgeschützt.", JSON.stringify(zu));
  faelle.push("Schreibgeschützt: rot beim Öffnen");
}

// --- Abweisung des Servers: ihr Text im Fenster --------------------------------------
{
  const fehler = Object.assign(new Error("x"), {
    translation_key: "zaehler_nur_aufwaerts",
    translation_placeholders: { oid: "/1/60/0/2/81/0", stand: "24600", wert: "24500" },
  });
  const { element, gerufen, karte } = panelBauen({ fehler });
  stifte(karte)[0].ausloesen("click");
  const dialog = dialogVon(element);
  tippen(dialog, "24500");
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  const abgewiesen = zustandVon(dialog);
  erwarten(gerufen.length === 1 && abgewiesen.rot, `Abweisung: ${JSON.stringify(abgewiesen)}`);
  erwarten(abgewiesen.grund.includes("aktuellen Stand 24.600\u202fh") && !abgewiesen.grund.includes("/1/60"), abgewiesen.grund);
  faelle.push("Abweisung: Text des Servers ohne Datenpunkt");
}

console.log(JSON.stringify({ faelle }));
