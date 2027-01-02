/**
 * Unterseite „Einzelne Werte“: Suche, Haken, Umfang im Entwurf, Prüfung einer Adresse und Speicherleiste.
 *
 * Aufruf: `node einzelwerte-seite.mjs <panel.js>`. Der Server ist eine Attrappe; Zeitgeber laufen auf Zuruf.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const abwarten = async () => {
  for (let i = 0; i < 20; i++) await Promise.resolve();
};
const HOST = "192.0.2.10";
const WERTE = "heatnexus/einstellungen/werte";
const PRUEFEN = `${WERTE}/pruefen`;
const SPEICHERN = "heatnexus/einstellungen/speichern";

const oid = (adresse, knoten = 60) => `/1/${knoten}/0/${adresse}/0`;
const wert = (adresse, name, ebene, zustand, mehr = {}) => ({
  oid: oid(adresse, mehr.knoten), name, bereich: null, ebene, zustand, von_hand_aus: false, gemerkt: false, bleibt: false, grundbestand: false,
  vorhanden: true, kosten: zustand === "aus" || zustand === "ohne" ? 1 : null, ...mehr,
});
const KESSEL = [
  wert("41/66", "Zündphase Saugzuggebläse Drehzahl", "oem", "ohne", { vorhanden: null }),
  wert("41/60", "Förderzeit Zündphase", "service", "aus", { bereich: "Verbrennung" }),
  wert("12/106", "Minimale Abgastemperatur", "service", "an", { gemerkt: true, bleibt: true }),
  wert("41/28", "Zündphase Warmstart", "oem", "ohne", { vorhanden: false }),
];
const HEIZKREIS = [wert("3/21", "Neigung", "service", "aus", { knoten: 15, kosten: 0.5 })];
const liste = (mehr = {}) => ({ touch: true, geraete: [{ name: "Kessel", werte: KESSEL }, { name: "Heizkreis EG", werte: HEIZKREIS }], ...mehr });

const feld = (kennung, bereich, art, wertJetzt, mehr = {}) => ({ kennung, bereich, art, name: kennung, wert: wertJetzt, auswahl: null, grenzen: null, stand: null, ...mehr });
const EINZELN = feld("einzelwerte", "werte", "einzelwerte", {}, { name: "Einzelne Werte", stand: { anzahl: 1 } });
const STUFEN = {
  alltag: { ebenen: ["service"], aktiv: false },
  fachparameter: { ebenen: ["service"], aktiv: true },
  herstellerparameter: { ebenen: ["service", "oem"], aktiv: true },
};
const wahl = (...werte) => werte.map((w) => ({ wert: w, name: w }));
function daten({ umfang = "alltag", einzeln = EINZELN, zustand = "verbunden", ebenen = ["info", "service"], aktiv = umfang !== "alltag" } = {}) {
  const felder = [
    feld("umfang", "werte", "auswahl", umfang, { auswahl: wahl("alltag", "fachparameter", "herstellerparameter"), stand: { alltag: 104, fachparameter: 88 }, stufen: STUFEN }),
    feld("writable_advanced", "werte", "schalter", false),
    feld("levels", "erweitert", "mehrfach", ebenen, { auswahl: wahl("info", "operator", "service", "oem") }),
    feld("enable_advanced", "erweitert", "schalter", aktiv),
    ...(einzeln ? [einzeln] : []),
  ];
  const kurz = { verbindung: "", abruf: "", werte: "", erweitert: 0 };
  const steuerungen = [{ name: "Heizraum", adresse: HOST, port: 80, zugang: "", modell: "", software: "", zustand, kurz, felder }];
  return { eintraege: [{ entry_id: "e1", titel: "Heizung", kurz: { oberflaeche: "", erweitert: 0 }, alle: [], steuerungen }] };
}

const abgelehnt = (code, stelle) => Promise.reject(Object.assign(new Error(stelle), { code }));
const SEITE = { eintrag: "e1", stelle: 0, bereich: "werte" };

/** Wie der Server: Eine abgeschaltete Entität lädt Home Assistant später, ein Wert ohne Entität gleich neu. */
const gespeichert = ({ steuerungen }) => {
  const an = Object.entries((steuerungen[HOST] || {}).einzelwerte || {}).flatMap(([adresse, ja]) => (ja ? [adresse] : []));
  const ruht = an.some((adresse) => [...KESSEL, ...HEIZKREIS].some((w) => w.oid === adresse && w.zustand === "aus"));
  return { folge: "sofort", anzahl: 0, ...(an.length ? { neuladen: ruht ? "spaeter" : "gleich" } : {}) };
};

async function seite({ antwort = daten(), werte = () => liste(), probe = () => ({ vorhanden: true }), speichern = gespeichert, offen = true, vorher = null } = {}) {
  // Mit `vorher` baut Home Assistant die Seite nach einem Wechsel neu auf.
  if (vorher) vorher.disconnectedCallback();
  const element = new klasse();
  const zeit = [];
  const gerufen = [];
  const gemeldet = [];
  element._zeitgeber = (ruf) => zeit.push(ruf);
  element._zeitgeberLoesen = (kennung) => kennung && (zeit[kennung - 1] = null);
  element.addEventListener("hass-notification", (ereignis) => gemeldet.push(ereignis.detail.message));
  element._hass = {
    user: { is_admin: true },
    states: {},
    callWS: async (nachricht) => {
      gerufen.push(JSON.parse(JSON.stringify(nachricht)));
      const kopie = (inhalt) => JSON.parse(JSON.stringify(inhalt));
      if (nachricht.type === "heatnexus/einstellungen") return kopie(typeof antwort === "function" ? antwort() : antwort);
      if (nachricht.type === WERTE) return kopie(await werte());
      if (nachricht.type === PRUEFEN) return probe(nachricht);
      if (nachricht.type === SPEICHERN) return speichern(nachricht);
      return {};
    },
  };
  element._daten = { anlagen: [] };
  if (vorher) element._zeichnen();
  else element._einstellungenOeffnen(SEITE);
  await abwarten();
  const baum = element.shadowRoot;
  const s = {
    element, baum, gerufen, gemeldet,
    ablaufen: async () => {
      zeit.splice(0).forEach((ruf) => ruf && ruf());
      await abwarten();
    },
    titel: () => baum.querySelector("h1").textContent,
    text: () => baum.querySelector(".es-koerper").textContent,
    zeile: () => baum.querySelector(".es-einzelwerte"),
    taste: (text) => baum.querySelectorAll("button").find((k) => k.textContent === text),
    leiste: () => baum.querySelector(".es-fuss"),
    haken: (name) => baum.querySelectorAll("input").find((k) => k.type === "checkbox" && (k.getAttribute("aria-label") || "").startsWith(name)),
    namen: () => baum.querySelectorAll("input").filter((k) => k.type === "checkbox").map((k) => k.getAttribute("aria-label")),
    neben: (name) => s.haken(name).parentElement.textContent,
    suchen: (text) => {
      const suche = baum.querySelector(".hilfe-suche");
      suche.value = text;
      suche.ausloesen("input");
      return suche;
    },
    anhaken: async (name, an = true) => {
      const haken = s.haken(name);
      haken.checked = an;
      haken.ausloesen("change");
      await abwarten();
    },
    druecken: async (knoten) => {
      knoten.ausloesen("click");
      await abwarten();
    },
    befehle: (art) => gerufen.filter((n) => n.type === art),
    gespeichert: () => gerufen.filter((n) => n.type === SPEICHERN && !n.nur_pruefen),
  };
  if (offen) await s.druecken(s.zeile());
  return s;
}

// --- Zeile unter „Umfang der Werte“ und Unterseite ------------------------------------------
{
  const s = await seite({ offen: false });
  const namen = s.baum.querySelectorAll(".es-name").map((k) => k.textContent);
  pruefen(namen[1] === "Einzelne Werte" && s.zeile().textContent.includes("1"), "Zeile: steht unter dem Umfang mit der Anzahl", namen);
  pruefen(!s.befehle(WERTE).length, "Zeile: die Liste wird erst beim Öffnen geholt", s.gerufen);
  await s.druecken(s.zeile());
  pruefen(s.titel() === "Einzelne Werte" && s.befehle(WERTE).length === 1, "Unterseite: öffnet mit der Liste", s.titel());
  pruefen(s.namen().join() === "Minimale Abgastemperatur, Kessel, Fachparameter, 12/106", "Ausgewählt: steht oben, Geräte sind zugeklappt", s.namen());
  pruefen(s.text().includes("Kessel4") && s.text().includes("Heizkreis EG1"), "Geräte: nennen ihre Anzahl", s.text());
  const geraet = s.baum.querySelectorAll("details")[0];
  geraet.open = true;
  geraet.ausloesen("toggle");
  const zeilen = geraet.querySelectorAll("input").map((k) => k.getAttribute("aria-label").split(",")[0]);
  pruefen(zeilen.join() === "Förderzeit Zündphase,Minimale Abgastemperatur,Zündphase Saugzuggebläse Drehzahl,Zündphase Warmstart", "Gerät: Fach- vor Herstellerparametern, alphabetisch", zeilen);
  pruefen(geraet.querySelectorAll(".es-gruppe").map((k) => k.textContent).join() === "Fachparameter,Herstellerparameter", "Gerät: Zwischentitel je Ebene", geraet.textContent);
}
{
  const s = await seite({ antwort: daten({ einzeln: { ...EINZELN, stand: { anzahl: null } }, zustand: "liest_ein" }), offen: false });
  pruefen(s.zeile().disabled, "Zeile: beim Einlesen gesperrt", s.zeile().textContent);
}

// --- Suche -------------------------------------------------------------------------------------
{
  const s = await seite();
  const treffer = (text) => (s.suchen(text), s.namen().map((n) => n.split(",")[0]));
  pruefen(treffer("saugzug zündphase").join() === "Zündphase Saugzuggebläse Drehzahl", "Suche: jedes Wort muss vorkommen", s.namen());
  pruefen(treffer("41/6").length === 2, "Suche: nach Adresse", s.namen());
  pruefen(treffer("heizkreis").join() === "Neigung", "Suche: nach Gerät", s.namen());
  pruefen(treffer("verbrennung").join() === "Förderzeit Zündphase", "Suche: nach Bereich", s.namen());
  pruefen(!treffer("gibtesnicht").length && s.text().includes("Keine Treffer"), "Suche: ohne Treffer steht es da", s.text());
  const suche = s.suchen("förderzeit");
  await s.anhaken("Förderzeit");
  s.suchen("neigung");
  s.suchen("förderzeit");
  pruefen(s.haken("Förderzeit").checked && s.baum.querySelector(".hilfe-suche") === suche, "Haken: bleibt beim Tippen in der Suche", s.namen());
  suche.focus();
  s.element._esNeuZeichnen();
  pruefen(s.haken("Förderzeit").checked && s.baum.querySelector(".hilfe-suche").value === "förderzeit", "Haken und Suche: überstehen das Neuzeichnen", s.namen());
  pruefen(s.baum.querySelector(".hilfe-suche").getRootNode().activeElement === s.baum.querySelector(".hilfe-suche"), "Suche: behält den Fokus beim Neuzeichnen", null);
  let verhindert = false;
  s.baum.querySelector(".hilfe-suche").ausloesen("keydown", { key: "Escape", preventDefault: () => (verhindert = true) });
  pruefen(verhindert && s.baum.querySelector(".hilfe-suche").value === "" && s.titel() === "Einzelne Werte", "Suche: Escape leert sie zuerst", s.titel());
  pruefen(s.namen().length === 2, "Ausgewählt: ein neuer Haken steht nach der Suche oben", s.namen());
  await s.druecken(s.baum.querySelector(".menue-taste"));
  pruefen(s.titel() === "Werte" && s.zeile().textContent.includes("2") && !s.leiste().hidden, "Zurück: führt zu „Werte“, der Entwurf bleibt", s.zeile().textContent);
}

// --- Speicherleiste und Speichern ------------------------------------------------------------------
{
  const s = await seite();
  s.suchen("e");
  await s.anhaken("Förderzeit");
  await s.anhaken("Neigung");
  await s.ablaufen();
  const text = () => s.leiste().textContent;
  pruefen(text().includes("2 Änderungen") && text().includes("Neue Werte erscheinen in etwa einer Minute."), "Leiste: jeder Haken ist eine Änderung", text());
  pruefen(text().includes("+1,5 Abfragen je Durchlauf"), "Leiste: Kosten am Touch", text());
  await s.anhaken("Neigung", false);
  await s.ablaufen();
  pruefen(text().includes("1 Änderung") && text().includes("+1 Abfrage je Durchlauf"), "Leiste: eine einzelne Abfrage", text());
  await s.anhaken("Förderzeit", false);
  pruefen(s.leiste().hidden, "Leiste: zurückgestellt gilt nicht als Änderung", text());
  await s.anhaken("Minimale", false);
  await s.ablaufen();
  pruefen(text().includes("Gilt sofort nach dem Speichern.") && !text().includes("Durchlauf"), "Leiste: Herausnehmen wirkt sofort", text());
  pruefen(s.haken("Minimale"), "Ausgewählt: Abgehaktes bleibt bis zum Speichern stehen", s.namen());
  await s.anhaken("Förderzeit");
  await s.druecken(s.taste("Speichern"));
  const [gesendet] = s.gespeichert();
  pruefen(
    JSON.stringify(gesendet.steuerungen) === JSON.stringify({ [HOST]: { einzelwerte: { [oid("12/106")]: false, [oid("41/60")]: true } } }),
    "Speichern: nur die geänderten Adressen", gesendet
  );
  pruefen(s.leiste().hidden && s.gemeldet.includes("Einstellungen gespeichert."), "Speichern: danach ist nichts mehr offen", s.gemeldet);
  pruefen(s.befehle(WERTE).length === 2, "Speichern: holt die Liste neu", s.befehle(WERTE).length);
}
{
  const s = await seite({ werte: () => liste({ touch: false }) });
  s.suchen("förder");
  await s.anhaken("Förderzeit");
  await s.ablaufen();
  pruefen(!s.leiste().textContent.includes("Durchlauf"), "Leiste: ohne Touch keine Kosten", s.leiste().textContent);
}

// --- Prüfung einer Adresse ----------------------------------------------------------------------------
for (const [vorhanden, text, an, gesperrt] of [[true, "", true, false], [false, "Nicht vorhanden", false, true], [null, "Keine Antwort", false, false]]) {
  let fertig;
  const s = await seite({ probe: () => new Promise((ruf) => (fertig = () => ruf({ vorhanden }))) });
  s.suchen("saugzug");
  await s.anhaken("Zündphase Saug");
  pruefen(s.neben("Zündphase Saug").includes("Wird geprüft …") && s.leiste().hidden, `Prüfung: wartet auf die Anlage (${vorhanden})`, s.neben("Zündphase Saug"));
  await s.anhaken("Zündphase Saug");
  s.suchen("zündphase");
  pruefen(s.befehle(PRUEFEN).length === 1 && s.neben("Zündphase Saug").includes("Wird geprüft …"), `Prüfung: fragt nur einmal und übersteht das Tippen (${vorhanden})`, s.befehle(PRUEFEN));
  fertig();
  await abwarten();
  const haken = s.haken("Zündphase Saug");
  pruefen(haken.checked === an && haken.disabled === gesperrt && s.neben("Zündphase Saug").includes(text) && s.leiste().hidden !== an, `Prüfung: Ergebnis steht an der Zeile (${vorhanden})`, s.neben("Zündphase Saug"));
  await s.ablaufen();
  if (an) pruefen(s.leiste().textContent.includes("HeatNexus lädt neu."), "Leiste: ohne Entität lädt HeatNexus neu", s.leiste().textContent);
}
{
  const s = await seite({ probe: () => abgelehnt("liest_ein", HOST) });
  s.suchen("zündphase");
  pruefen(s.haken("Zündphase Warm").disabled && s.neben("Zündphase Warm").includes("Nicht vorhanden"), "Nicht vorhanden: gesperrt", s.neben("Zündphase Warm"));
  await s.anhaken("Zündphase Saug");
  pruefen(!s.haken("Zündphase Saug").checked && s.neben("Zündphase Saug").includes("Die Steuerung wird gerade eingelesen."), "Prüfung: nennt das Einlesen", s.neben("Zündphase Saug"));
}

{
  const offen = [];
  const s = await seite({ probe: () => new Promise((ruf) => offen.push(() => ruf({ vorhanden: true }))) });
  s.suchen("zünd");
  await s.anhaken("Förderzeit");
  await s.anhaken("Zündphase Saug");
  await s.druecken(s.taste("Verwerfen"));
  offen[0]();
  await abwarten();
  pruefen(!s.haken("Zündphase Saug").checked && s.leiste().hidden, "Verwerfen: eine späte Antwort setzt keinen Haken", s.leiste().textContent);
  await s.anhaken("Zündphase Saug");
  offen[1]();
  await abwarten();
  pruefen(s.haken("Zündphase Saug").checked, "Verwerfen: derselbe Wert lässt sich danach wieder prüfen", offen.length);
}

// --- Der Umfang im Entwurf ----------------------------------------------------------------------------------
{
  const s = await seite({ offen: false });
  const umfang = (n) => s.baum.querySelector(".es-wahl").children[n];
  const hinein = () => s.druecken(s.zeile());
  const zurueck = () => s.druecken(s.baum.querySelector(".menue-taste"));
  await hinein();
  s.suchen("förderzeit");
  await s.anhaken("Förderzeit");
  await zurueck();
  await s.druecken(umfang(1));
  await hinein();
  s.suchen("förderzeit");
  pruefen(s.haken("Förderzeit").checked && s.haken("Förderzeit").disabled && s.neben("Förderzeit").includes("Im Umfang"), "Im Umfang: folgt dem Entwurf", s.neben("Förderzeit"));
  await s.ablaufen();
  const probe = s.gerufen.at(-1);
  pruefen(s.leiste().textContent.includes("1 Änderung") && !("einzelwerte" in probe.steuerungen[HOST]), "Im Umfang: der Haken geht nicht an den Server", probe);
  await zurueck();
  await s.druecken(umfang(0));
  pruefen(s.leiste().textContent.includes("1 Änderung") && s.zeile().textContent.includes("2"), "Im Umfang: mit dem alten Umfang gilt der Haken wieder", s.leiste().textContent);
}
{
  const an = { zustand: "an", kosten: null };
  const werte = [
    { ...KESSEL[1], ...an },
    { ...KESSEL[2] },
    { ...KESSEL[0], ...an, vorhanden: true, bleibt: true },
    { ...KESSEL[3], ...an, vorhanden: true, bleibt: true, gemerkt: true },
  ];
  const s = await seite({
    antwort: daten({ umfang: "herstellerparameter", ebenen: ["info", "service", "oem"] }),
    werte: () => ({ touch: false, geraete: [{ name: "Kessel", werte }] }),
    offen: false,
  });
  await s.druecken(s.zeile());
  pruefen(!s.namen().length, "Ausgewählt: ohne Werte im Umfang", s.namen());
  await s.druecken(s.baum.querySelector(".menue-taste"));
  await s.druecken(s.baum.querySelector(".es-wahl").children[0]);
  await s.druecken(s.zeile());
  s.suchen("e");
  const stand = ["Förderzeit", "Minimale", "Zündphase Saug", "Zündphase Warm"].map((n) => s.haken(n).checked);
  pruefen(stand.join() === "false,true,false,true", "Kleinerer Umfang: angehakt ist, was danach bleibt", stand);
  await s.anhaken("Förderzeit");
  await s.druecken(s.taste("Speichern"));
  const { umfang, einzelwerte } = s.gespeichert()[0].steuerungen[HOST];
  pruefen(umfang === "alltag" && JSON.stringify(einzelwerte) === JSON.stringify({ [oid("41/60")]: true }), "Kleinerer Umfang: der Haken geht mit", s.gespeichert()[0]);
}

{
  // Von Hand Abgeschaltetes schaltet der größere Umfang nicht ein; das tut nur der Haken.
  const werte = () => ({ touch: false, geraete: [{ name: "Kessel", werte: [{ ...KESSEL[1], von_hand_aus: true }, { ...KESSEL[1], oid: oid("41/61"), name: "Ab Werk aus" }] }] });
  const s = await seite({ werte, offen: false });
  await s.druecken(s.baum.querySelector(".es-wahl").children[1]);
  await s.druecken(s.zeile());
  s.suchen("a");
  pruefen(!s.haken("Förderzeit").checked && !s.haken("Förderzeit").disabled && s.haken("Ab Werk aus").disabled, "Von Hand abgeschaltet: steht nicht „Im Umfang“", s.neben("Förderzeit"));
  await s.anhaken("Förderzeit");
  pruefen(s.haken("Förderzeit").checked, "Von Hand abgeschaltet: bleibt wählbar", s.neben("Förderzeit"));
  await s.druecken(s.taste("Speichern"));
  const { umfang, einzelwerte } = s.gespeichert()[0].steuerungen[HOST];
  pruefen(umfang === "fachparameter" && JSON.stringify(einzelwerte) === JSON.stringify({ [oid("41/60")]: true }), "Von Hand abgeschaltet: der Haken geht mit dem Umfang", s.gespeichert()[0]);
}

// --- Folge vom Server, Seitenwechsel, Einlesen ---
for (const [neuladen, text, wartet] of [["gleich", "HeatNexus lädt neu.", true], ["spaeter", "Neue Werte erscheinen in etwa einer Minute.", false]]) {
  // Auch ein vorgemerkter Wert der Menüansicht kann neu laden; das weiß nur der Server.
  const s = await seite({ speichern: () => ({ folge: "sofort", anzahl: 0, neuladen }) });
  await s.anhaken("Minimale", false);
  await s.ablaufen();
  pruefen(s.leiste().textContent.includes(text), `Folge: nennt, was der Server meldet (${neuladen})`, s.leiste().textContent);
  await s.druecken(s.taste("Speichern"));
  pruefen(Boolean(s.element._es.wartetBis) === wartet, `Folge: wartet nur auf das sofortige Neuladen (${neuladen})`, s.element._es.wartetBis);
  s.element._es = null;
}
{
  const alt = await seite();
  alt.suchen("förder");
  await alt.anhaken("Förderzeit");
  await alt.druecken(alt.baum.querySelector(".menue-taste"));
  const s = await seite({ vorher: alt.element, offen: false });
  await s.ablaufen();
  const text = s.leiste().textContent;
  pruefen(s.titel() === "Werte" && text.includes("+1 Abfrage je Durchlauf") && text.includes("in etwa einer Minute"), "Seitenwechsel: Kosten und Dauer stehen wieder da", text);
  s.element._es = null;
}
{
  const alt = await seite({ probe: () => new Promise(() => {}) });
  alt.suchen("saugzug");
  await alt.anhaken("Zündphase Saug");
  let fertig;
  const s = await seite({ vorher: alt.element, offen: false, probe: () => new Promise((ruf) => (fertig = () => ruf({ vorhanden: true }))) });
  pruefen(s.befehle(PRUEFEN).length === 1 && s.neben("Zündphase Saug").includes("Wird geprüft …"), "Seitenwechsel: die laufende Prüfung geht weiter", s.gerufen);
  fertig();
  await abwarten();
  pruefen(s.haken("Zündphase Saug").checked && s.leiste().textContent.includes("1 Änderung"), "Seitenwechsel: das Ergebnis setzt den Haken", s.leiste().textContent);
  s.element._es = null;
}
{
  let stand = daten({ zustand: "liest_ein" });
  const s = await seite({ antwort: () => stand, offen: false, speichern: (n) => (stand.eintraege[0].steuerungen[0].zustand === "liest_ein" ? abgelehnt("liest_ein", HOST) : gespeichert(n)) });
  await s.druecken(s.baum.querySelector(".es-wahl").children[1]);
  await s.ablaufen();
  pruefen(s.gemeldet.at(-1) === "Die Steuerung wird gerade eingelesen.", "Einlesen: die Folge ist noch offen", s.gemeldet);
  stand = daten();
  await s.element._esLesen();
  await s.ablaufen();
  pruefen(s.leiste().textContent.includes("Gilt sofort nach dem Speichern."), "Einlesen: danach steht die Folge da", s.leiste().textContent);
  s.element._es = null;
}

// --- Fehler beim Speichern ---------------------------------------------------------------------------------------
{
  let fehler = ["zu_viele_werte", "einzelwerte"];
  const s = await seite({ speichern: () => (fehler ? abgelehnt(...fehler) : { folge: "sofort", anzahl: 0 }) });
  s.suchen("e");
  await s.anhaken("Förderzeit");
  await s.ablaufen();
  pruefen(s.leiste().textContent.includes("Höchstens 500 einzelne Werte sind möglich.") && s.taste("Speichern").disabled, "Fehler: zu viele Werte", s.leiste().textContent);
  for (const [code, text] of [["liest_ein", "Die Steuerung wird gerade eingelesen."], ["nicht_geladen", "Die Steuerung ist gerade nicht verbunden."]]) {
    fehler = null;
    await s.anhaken("Neigung", !s.haken("Neigung").checked);
    fehler = [code, HOST];
    await s.druecken(s.taste("Speichern"));
    pruefen(s.gemeldet.at(-1) === text && !s.leiste().hidden && !s.taste("Speichern").disabled, `Fehler: ${code} behält den Entwurf`, [s.gemeldet, s.leiste().textContent]);
  }
  fehler = null;
  await s.anhaken("Neigung", true);
  fehler = ["wert_unbekannt", oid("41/60")];
  await s.druecken(s.taste("Speichern"));
  pruefen(s.gemeldet.at(-1) === "„Förderzeit Zündphase“ ist nicht mehr wählbar." && s.leiste().textContent.includes("1 Änderung"), "Fehler: ein unbekannter Wert fällt aus dem Entwurf", [s.gemeldet, s.leiste().textContent]);
}

// --- Liste nicht abrufbar, Steuerung nicht geladen ------------------------------------------------------------------
{
  let da = false;
  const s = await seite({ werte: () => (da ? liste() : abgelehnt("nicht_geladen", HOST)) });
  pruefen(s.text().includes("Die Steuerung ist gerade nicht verbunden."), "Liste: nennt den Grund", s.text());
  da = true;
  await s.druecken(s.taste("Erneut versuchen"));
  pruefen(s.namen().length === 1, "Liste: ein neuer Versuch holt sie", s.text());
}
{
  let stand = daten();
  const s = await seite({ antwort: () => stand });
  s.suchen("förder");
  await s.anhaken("Förderzeit");
  stand = daten({ einzeln: null, zustand: "nicht_verbunden" });
  await s.element._esLesen();
  await abwarten();
  pruefen(s.titel() === "Werte" && s.element._es.entwurf.size === 1, "Nicht geladen: zurück zu „Werte“, der Entwurf wartet", s.titel());
  stand = daten();
  await s.element._esLesen();
  await abwarten();
  pruefen(s.leiste().textContent.includes("1 Änderung") && s.zeile(), "Wieder verbunden: der Entwurf ist noch da", s.leiste().textContent);
  s.element._es = null;
}

process.stdout.write(JSON.stringify({ faelle }));
