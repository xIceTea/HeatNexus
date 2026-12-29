/**
 * Fenster „Zählerstand nachtragen“ in den Sondereinstellungen: Rechnen, Rotschaltung, Dienstaufruf, Abweisung des Servers,
 * dazu die Liste der Nachträge und ihre Rücknahme.
 *
 * Aufruf: `node zaehler-nachtragen.mjs <panel.js> <zaehler.js>`. Ausgegeben wird eine Liste der Fälle; ein Fehlschlag bricht ab.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, pfadZaehler] = process.argv.slice(2);
const uhr = globalThis.setTimeout;
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const { zahlLesen, zaehlerPruefen } = await import(pathToFileURL(pfadZaehler).href);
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
  for (let runde = 0; runde < 16; runde++) await Promise.resolve();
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
  erwarten(pruefen("23900", "endstand", { hoechst: 22500 }).grund === "zaehler_ueber_hoechstwert", "Stand im letzten Zehntel des Bereichs");
  erwarten(pruefen("70000", "endstand", { hoechst: 1 }).grund === null, "ein Höchstwert unter dem Stand gilt nicht");
  erwarten(pruefen("24500", "endstand", { beschreibbar: false }).grund === "zaehler_schreibgeschuetzt", "schreibgeschützt");
  erwarten(zaehlerPruefen({ stand: "unavailable", eingabe: "5", modus: "endstand" }).grund === "zaehler_stand_unbekannt", "Stand unbekannt");
  faelle.push("Rechnen: Endstand, Zuschlag in Schritten des Stands, jeder Grund");
}

// --- Trennzeichen: gelesen wird nur, was eindeutig ist ------------------------------
{
  const lesen = [
    // Eingabe, Nachkommastellen des Stands, Dezimalzeichen der Anzeige, gelesen
    ["18.200", 0, ",", "18200"],
    ["18,200", 0, ".", "18200"],
    ["18,200", 0, ",", null],
    ["18.200", 0, ".", null],
    ["18.200", 3, ",", null],
    ["18,200", 3, ".", null],
    ["42,500", 3, ",", "42.500"],
    ["42.500", 3, ".", "42.500"],
    ["0.500", 3, ",", "0.500"],
    ["1.234.567", 0, ",", "1234567"],
    ["1,234,567", 0, ",", "1234567"],
    ["1.234,5", 3, ",", "1234.5"],
    ["1,234.5", 3, ",", "1234.5"],
    ["18\u202f200", 0, ",", "18200"],
    ["18\u00a0200,5", 3, ",", "18200.5"],
    ["18’200", 0, ".", "18200"],
    ["+18.200", 0, ",", "+18200"],
    ["43.5", 3, ",", "43.5"],
  ];
  for (const [eingabe, nachkomma, dezimal, soll] of lesen) {
    const ist = zahlLesen(eingabe, nachkomma, dezimal);
    erwarten(ist === soll, `${eingabe} bei ${nachkomma} Stellen und „${dezimal}“: ${ist}`);
  }
  for (const kaputt of ["18.20.0", "1.8200.000", "18 20", "1.234.56", "18.200.5"]) {
    const { grund } = zaehlerPruefen({ stand: "23800", eingabe: kaputt, modus: "endstand" });
    erwarten(grund === "keine_zahl", `${kaputt}: ${grund}`);
  }
  faelle.push("Trennzeichen: eindeutig gelesen oder abgewiesen");
}

const PHASE = "sensor.biowin_betriebsphase";

// Was der Server zu jedem Zähler nennt: Stand und Einheit der Steuerung.
const staende = (stunden) => ({
  [STUNDEN]: { stand: stunden, einheit: "h", anlage: "Scheune" },
  [BRENNSTOFF]: { stand: "42.004", einheit: "t", anlage: "Haus" },
});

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
    callWS: async () => ({ zaehler: {}, staende: staende(stunden) }),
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
  await abwarten();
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
  await abwarten();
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
  await abwarten();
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

// --- Tausenderpunkt: wie angezeigt eingegeben, in jeder Sprache -----------------------
for (const [sprache, eingabe, zeile] of [
  ["de", "24.500", "Ist 23.800\u202fh → neu 24.500\u202fh"],
  ["nl", "24.500", "Ist 23.800\u202fh → neu 24.500\u202fh"],
  ["en", "24,500", "Ist 23,800\u202fh → neu 24,500\u202fh"],
]) {
  const { element, gerufen, karte } = panelBauen();
  element._hass.locale.language = sprache;
  stifte(karte)[0].ausloesen("click");
  await abwarten();
  const dialog = dialogVon(element);
  tippen(dialog, eingabe);
  const gut = zustandVon(dialog);
  erwarten(gut.zeile === zeile && !gut.gesperrt, `${sprache}: ${JSON.stringify(gut)}`);
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  erwarten(JSON.stringify(gerufen[0].daten) === '{"wert":24500}', `${sprache}: ${JSON.stringify(gerufen[0].daten)}`);
}
{
  const { element, gerufen, karte } = panelBauen();
  stifte(karte)[0].ausloesen("click");
  await abwarten();
  let dialog = dialogVon(element);
  taste(dialog, "Erhöhen um").ausloesen("click");
  tippen(dialog, "1.200");
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  erwarten(JSON.stringify(gerufen[0].daten) === '{"dazu":1200}', `Zuschlag: ${JSON.stringify(gerufen[0].daten)}`);
  stifte(karte)[1].ausloesen("click");
  await abwarten();
  dialog = dialogVon(element);
  tippen(dialog, "43.500");
  const unklar = zustandVon(dialog);
  const satz = "Das Trennzeichen ist nicht eindeutig. Bitte lass das Tausendertrennzeichen weg, zum Beispiel 42,004.";
  erwarten(unklar.rot && unklar.gesperrt && unklar.grund === satz, JSON.stringify(unklar));
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  erwarten(gerufen.length === 1, "mehrdeutige Eingabe geschrieben");
  faelle.push("Tausenderpunkt: gelesen wie angezeigt, Mehrdeutiges gesperrt");
}

// --- Kleiner Betrag: das Fenster sagt vorher, dass er endgültig ist --------------------
{
  const { element, karte } = panelBauen();
  const mitGrenze = { [STUNDEN]: { stand: "23800", einheit: "h", klein: 2 }, [BRENNSTOFF]: { stand: "42.004", einheit: "t", klein: 0.1 } };
  element._hass.callWS = async () => ({ zaehler: {}, staende: mitGrenze });
  const hinweis = async (nr, modus, eingabe) => {
    stifte(karte)[nr].ausloesen("click");
    await abwarten();
    const dialog = dialogVon(element);
    taste(dialog, modus).ausloesen("click");
    tippen(dialog, eingabe);
    const { hidden, textContent } = dialog.querySelector(".zn-endgueltig");
    taste(dialog, "Abbrechen").ausloesen("click");
    await abwarten();
    return hidden ? "" : textContent;
  };
  const satz = "Ein so kleiner Betrag lässt sich danach nicht rückgängig machen.";
  erwarten((await hinweis(0, "Erhöhen um", "2")) === satz && (await hinweis(0, "Neuer Stand", "23801")) === satz, "kleiner Betrag ohne Hinweis");
  erwarten((await hinweis(1, "Erhöhen um", "0,1")) === satz, "0,1 t ohne Hinweis");
  for (const [nr, modus, eingabe] of [[0, "Erhöhen um", "3"], [1, "Erhöhen um", "0,101"], [0, "Neuer Stand", ""], [0, "Neuer Stand", "5"]]) {
    erwarten((await hinweis(nr, modus, eingabe)) === "", `Hinweis bei ${modus} ${eingabe}`);
  }
  faelle.push("Kleiner Betrag: Hinweis vor dem Bestätigen");
}

// --- Während der Übertragung: Zeile „Wird übertragen …“ bis zur Antwort ----------------
{
  let antworten;
  const warten = new Promise((fertig) => {
    antworten = fertig;
  });
  const { element, karte } = panelBauen({ warten });
  stifte(karte)[0].ausloesen("click");
  await abwarten();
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
  await abwarten();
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
  await abwarten();
  const dialog = dialogVon(element);
  const faelleRot = [
    ["23500", "Der neue Wert 23.500\u202fh muss über dem aktuellen Stand 23.800\u202fh liegen."],
    ["70000", "Der Wert 70.000\u202fh liegt über 65.534\u202fh"],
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
  await abwarten();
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
  await abwarten();
  const dialog = dialogVon(element);
  tippen(dialog, "24500");
  taste(dialog, "Nachtragen").ausloesen("click");
  await abwarten();
  const abgewiesen = zustandVon(dialog);
  erwarten(gerufen.length === 1 && abgewiesen.rot, `Abweisung: ${JSON.stringify(abgewiesen)}`);
  erwarten(abgewiesen.grund.includes("aktuellen Stand 24.600\u202fh") && !abgewiesen.grund.includes("/1/60"), abgewiesen.grund);
  faelle.push("Abweisung: Text des Servers ohne Datenpunkt");
}

// --- Nachträge unter dem Zähler: wann, wer, von → auf, Taste nur am neuesten offenen ------------
const NACHTRAEGE = [
  { zeit: "2026-12-03T10:00:00+00:00", benutzer: "Alex", von: 23300, auf: 23700, zurueck: null, zurueck_benutzer: null },
  { zeit: "2026-12-02T10:00:00+00:00", benutzer: "Alex", von: 100, auf: 23200, zurueck: "2026-12-02T11:00:00+00:00", zurueck_benutzer: "" },
  { zeit: "2026-12-01T10:00:00+00:00", benutzer: null, von: 0, auf: 100, zurueck: null, zurueck_benutzer: null },
];

async function mitNachtraegen({ zaehler = { [STUNDEN]: NACHTRAEGE }, antworten = null, stunden = "23800", anlagen = null } = {}) {
  const { element, gerufen } = panelBauen({ stunden });
  const rufe = [];
  element._es = { offen: new Set() };
  if (anlagen) element._anlagen = () => anlagen;
  element._hass.callWS = async (nachricht) => {
    rufe.push(nachricht);
    return nachricht.type === "heatnexus/nachtraege" ? { zaehler, staende: staende(stunden) } : antworten();
  };
  let karte = null;
  let gezeichnet = 0;
  element._esNeuZeichnen = () => {
    gezeichnet++;
    element._bindungen = [];
    [karte] = element._sonderkarte();
    element._bindungen.forEach((binden) => binden());
  };
  element._esNeuZeichnen();
  await abwarten();
  return { element, gerufen, rufe, karte: () => karte, gezeichnet: () => gezeichnet };
}

{
  const { karte, rufe, gezeichnet } = await mitNachtraegen();
  const zeilen = karte().querySelectorAll(".es-nachtrag");
  const texte = zeilen.map((zeile) => [zeile.querySelector(".es-name").textContent, ...zeile.querySelectorAll(".es-unter").map((u) => u.textContent)]);
  erwarten(zeilen.length === 3 && rufe.length === 1 && gezeichnet() === 2, `Zeilen: ${zeilen.length}, Rufe: ${rufe.length}, gezeichnet: ${gezeichnet()}`);
  erwarten(texte[0][0] === "23.300\u202fh → 23.700\u202fh" && /3\.12\.2026 .* · Alex$/.test(texte[0][1]), JSON.stringify(texte[0]));
  erwarten(texte[1].length === 3 && /^Rückgängig gemacht: .* · gelöschter Benutzer$/.test(texte[1][2]), JSON.stringify(texte[1]));
  erwarten(/ · Automation$/.test(texte[2][1]), JSON.stringify(texte[2]));
  erwarten(JSON.stringify(zeilen.map((zeile) => stifte(zeile).length)) === "[1,0,0]", "Taste nur am neuesten offenen Nachtrag");
  const hinweis = karte().querySelector(".es-sonderwarnung").textContent;
  erwarten(["nur erhöhen", "Je größer der Betrag", "sehr kleine Beträge gar nicht", "Garantie und Wartung", "Langzeitstatistik"].every((teil) => hinweis.includes(teil)), hinweis);
  const nurZahlenfeld = await mitNachtraegen({ anlagen: [{ name: "Haus" }] });
  const tasten = stifte(nurZahlenfeld.karte()).map((t) => t.textContent);
  erwarten(JSON.stringify(tasten) === '["Rückgängig machen"]', `Zähler mit Zahlenfeld: ${JSON.stringify(tasten)}`);
  faelle.push("Nachträge: Zeit, Benutzer, Stände, Taste am neuesten offenen");
}

// --- Rücknahme: Rückfrage mit Ist und neuem Stand, dann die neue Liste -----------------
{
  const danach = NACHTRAEGE.map((n, i) => (i ? n : { ...n, zurueck: "2026-12-04T10:00:00+00:00", zurueck_benutzer: "Alex" }));
  const { element, gerufen, rufe, karte } = await mitNachtraegen({ antworten: () => ({ zaehler: { [STUNDEN]: danach } }) });
  taste(karte(), "Rückgängig machen").ausloesen("click");
  await abwarten();
  const dialog = dialogVon(element);
  erwarten(dialog.querySelector(".zn-ergebnis").textContent === "Ist 23.800\u202fh → neu 23.400\u202fh", dialog.querySelector(".zn-ergebnis").textContent);
  erwarten(rufe.every(({ type }) => type === "heatnexus/nachtraege"), "ohne Bestätigung geschrieben");
  taste(dialog, "Rückgängig machen").ausloesen("click");
  await abwarten();
  erwarten(JSON.stringify(rufe[2]) === JSON.stringify({ type: "heatnexus/nachtraege/zuruecknehmen", entity_id: STUNDEN, zeit: NACHTRAEGE[0].zeit }), JSON.stringify(rufe[2]));
  erwarten(!dialogVon(element) && gerufen.length === 0, "Fenster offen oder Dienst gerufen");
  erwarten(JSON.stringify(karte().querySelectorAll(".es-nachtrag").map((zeile) => stifte(zeile).length)) === "[0,0,1]", "die Taste rückt zum nächsten offenen");
  faelle.push("Rücknahme: Rückfrage, Aufruf, neue Liste");
}
{
  const antworten = () => {
    throw Object.assign(new Error("x"), { translation_key: "nachtrag_nicht_bestaetigt" });
  };
  const { element, karte } = await mitNachtraegen({ antworten });
  taste(karte(), "Rückgängig machen").ausloesen("click");
  await abwarten();
  taste(dialogVon(element), "Rückgängig machen").ausloesen("click");
  await abwarten();
  const grund = dialogVon(element).querySelector(".zn-grund");
  erwarten(!grund.hidden && grund.textContent === "Die Anlage hat den alten Zählerstand noch nicht bestätigt. HeatNexus prüft weiter.", grund.textContent);
  const kleiner = await mitNachtraegen({ stunden: "12" });
  taste(kleiner.karte(), "Rückgängig machen").ausloesen("click");
  await abwarten();
  const dialog = dialogVon(kleiner.element);
  erwarten(taste(dialog, "Rückgängig machen").disabled && dialog.querySelector(".zn-grund").textContent.startsWith("Der Zähler stand schon auf 23.700\u202fh und steht jetzt auf 12\u202fh."), dialog.querySelector(".zn-grund").textContent);
  faelle.push("Rücknahme: Abweisung im Fenster, gesperrt bei neu begonnenem Zähler");
}

// --- Andere Einheit an der Entität: Fenster und Liste bleiben bei der Einheit der Steuerung ------------
{
  const inTagen = (element) => {
    element._hass.states[STUNDEN] = { entity_id: STUNDEN, state: "991.667", attributes: { unit_of_measurement: "d" } };
  };
  const { element, gerufen, karte } = panelBauen();
  inTagen(element);
  stifte(karte)[0].ausloesen("click");
  await abwarten();
  const dialog = dialogVon(element);
  tippen(dialog, "24500");
  const gut = zustandVon(dialog);
  erwarten(gut.zeile === "Ist 23.800\u202fh → neu 24.500\u202fh" && !gut.gesperrt, `nachtragen: ${JSON.stringify(gut)}`);
  erwarten(dialog.querySelector(".dialog-zahl-zeile").textContent.endsWith("h"), "Einheit am Feld");
  tippen(dialog, "1000");
  erwarten(zustandVon(dialog).gesperrt && gerufen.length === 0, "1000 d gälten der Steuerung als 1000 h");

  const liste = await mitNachtraegen();
  inTagen(liste.element);
  erwarten(liste.karte().querySelector(".es-nachtrag").querySelector(".es-name").textContent === "23.300\u202fh → 23.700\u202fh", "Liste");
  taste(liste.karte(), "Rückgängig machen").ausloesen("click");
  await abwarten();
  const ergebnis = dialogVon(liste.element).querySelector(".zn-ergebnis").textContent;
  erwarten(ergebnis === "Ist 23.800\u202fh → neu 23.400\u202fh" && !taste(dialogVon(liste.element), "Rückgängig machen").disabled, ergebnis);
  faelle.push("Einheit: Stand und Einheit der Steuerung in Fenster und Liste");
}

// --- Zwei Klicks, während der Server noch antwortet: ein Fenster ---------------------------------
{
  const { element, karte } = panelBauen();
  stifte(karte)[0].ausloesen("click");
  stifte(karte)[0].ausloesen("click");
  await abwarten();
  erwarten(element.shadowRoot.querySelectorAll(".zn-dialog").length === 1, "zwei Fenster");
  faelle.push("Fenster: zwei Klicks öffnen eines");
}

// --- Verfallene Nachträge, Ladefehler, Name der Anlage ------------------------------------------
{
  const verfallen = NACHTRAEGE.map((n, i) => (i ? n : { ...n, verfallen: true }));
  const { karte } = await mitNachtraegen({ zaehler: { [STUNDEN]: verfallen } });
  const zeilen = karte().querySelectorAll(".es-nachtrag");
  const hinweis = zeilen[0].querySelectorAll(".es-unter").map((u) => u.textContent)[1];
  erwarten(hinweis === "Lässt sich nicht mehr rückgängig machen.", `Hinweis: ${hinweis}`);
  erwarten(JSON.stringify(zeilen.map((zeile) => stifte(zeile).length)) === "[0,0,1]", "Taste an einem verfallenen Nachtrag");
  faelle.push("Verfallen: Hinweis statt Taste");
}
{
  const { element, karte } = await mitNachtraegen();
  element._hass.callWS = async () => {
    throw new Error("weg");
  };
  await element._nachtraegeLaden();
  await abwarten();
  const texte = karte().querySelectorAll(".es-sonderwarnung").map((p) => p.textContent);
  erwarten(texte.includes("Die Nachträge konnten nicht geladen werden."), JSON.stringify(texte));
  const gemeldet = [];
  element._melden = (text) => gemeldet.push(text);
  stifte(karte())[0].ausloesen("click");
  await abwarten();
  erwarten(!dialogVon(element) && gemeldet.join() === "Die Nachträge konnten nicht geladen werden.", `Fehler: ${gemeldet}`);

  // Ohne Verbindung antwortet Home Assistant gar nicht; danach geht die Taste wieder.
  const attrappe = globalThis.setTimeout;
  globalThis.setTimeout = (ruf) => uhr(ruf, 0);
  element._hass.callWS = () => new Promise(() => {});
  for (const mal of [2, 3]) {
    stifte(karte())[0].ausloesen("click");
    await new Promise((weiter) => uhr(weiter, 20));
    erwarten(!dialogVon(element) && gemeldet.length === mal, `ohne Antwort: ${gemeldet.length}`);
  }
  globalThis.setTimeout = attrappe;
  faelle.push("Ladefehler: Zeile in der Karte, Meldung statt Fenster");
}
{
  const { karte } = await mitNachtraegen({ anlagen: [{ name: "Haus" }, { name: "Scheune" }] });
  const unter = karte().querySelectorAll(".es-unter")[0].textContent;
  erwarten(unter.startsWith("Scheune · "), `Zahlenfeld bei zwei Anlagen: ${unter}`);
  faelle.push("Zahlenfeld: Name der Anlage");
}

console.log(JSON.stringify({ faelle }));
