/**
 * Die Lovelace-Karte im Node-Durchlauf.
 *
 * Geprüft wird der Vertrag, den Home Assistant an eine Karte stellt: sofortige
 * Registrierung, `setConfig` vor `hass`, und ein Bild, sobald Daten da sind.
 */

import { readFileSync } from "node:fs";
import { browserAttrappe } from "./dom-attrappe.mjs";

const [, , modulPfad, datenPfad] = process.argv;
browserAttrappe();

const anlagen = JSON.parse(readFileSync(datenPfad, "utf-8"));
const bilanz = {};

// Das Modul definiert beim Laden, ohne Umweg über ein `await`.
await import(modulPfad);
bilanz.sofortRegistriert = !!customElements.get("heatnexus-schaubild");
bilanz.inKartenauswahl = (window.customCards || []).some((k) => k.type === "heatnexus-schaubild");

const Klasse = customElements.get("heatnexus-schaubild");
bilanz.stubHatTyp = Klasse.getStubConfig().type === "custom:heatnexus-schaubild";
const editor = await Klasse.getConfigElement();
bilanz.editorElement = editor.tagName.toLowerCase();
editor.setConfig({});
editor.hass = { states: {}, callWS: async () => anlagen };
await editor._laden;
bilanz.editorFelder = editor._schema().map((f) => f.name);
bilanz.editorAnlagen = editor._schema()[0].selector.select.options.map((o) => o.label);
// Ein misslungener Abruf steht im Editor; der nächste Zustand nach der Pause holt die Anlagen nach.
const uhr = Date.now;
const spaeter = await Klasse.getConfigElement();
spaeter.setConfig({});
let versuche = 0;
const callWS = async ({ type }) => {
  if (type === "heatnexus/texte") return {};
  versuche += 1;
  if (versuche === 1) throw new Error("nicht bereit");
  return anlagen;
};
spaeter.hass = { states: {}, callWS };
await spaeter._laden;
bilanz.editorFehler = spaeter._hinweisText();
spaeter.hass = { states: {}, callWS };
bilanz.editorSofortNeu = versuche;
Date.now = () => uhr() + 11000;
spaeter.hass = { states: {}, callWS };
await spaeter._laden;
Date.now = uhr;
bilanz.editorNachgeholt = spaeter._anlagen.length;
bilanz.editorOhneFehler = spaeter._hinweisText() !== bilanz.editorFehler;
// Je Anlagenteil ein Abschnitt mit Kästchen, vorbelegt mit der Vorgabe.
editor.setConfig({ anlage: anlagen[0].id });
const bildAb = editor._schema().find((f) => f.name === "bild_ab");
const jeTeil = bildAb.schema.find((f) => f.name === "werte");
bilanz.abschnitteJeTeil = jeTeil.schema.map((f) => editor._beschriftung(f));
bilanz.werteAuswaehlbar = jeTeil.schema[0].selector.select.multiple === true;
bilanz.vorbelegt = (editor._daten().werte[jeTeil.schema[0].name] || []).length > 0;
bilanz.zusatzwerteVorrat = editor
  ._schema()
  .find((f) => f.name === "liste_ab")
  .schema[0].selector.select.options.length;

const karte = new Klasse();
// Reihenfolge wie in Home Assistant: erst die Konfiguration, dann `hass`.
karte.setConfig({ farbsatz: "petrol" });
bilanz.groesseOhneHass = karte.getCardSize();
bilanz.rasterOhneHass = karte.getGridOptions();

const hass = {
  states: {},
  themes: { darkMode: true },
  callWS: async () => anlagen,
};
karte.hass = hass;
await karte._laden;

// Eine zweite Karte mit demselben Zuschnitt: Sie zeichnet aus dem gemerkten
// Aufbau, bevor ihre eigene Abfrage zurück ist.
const zweite = new Klasse();
zweite.setConfig({ farbsatz: "petrol" });
let freigeben;
const langsam = new Promise((aufloesen) => {
  freigeben = aufloesen;
});
zweite.hass = { states: {}, themes: { darkMode: true }, callWS: () => langsam };
bilanz.sofortAusSpeicher = !!zweite.shadowRoot.querySelector("img");
freigeben(anlagen);
await zweite._laden;

// Scheitert der erste Abruf, bleibt das gemerkte Bild stehen, und nach einer Pause fragt die Karte neu.
const gestoert = new Klasse();
gestoert.setConfig({ farbsatz: "petrol" });
let kartenabrufe = 0;
const kartenWS = async ({ type }) => {
  if (type !== "heatnexus/schaubild") return {};
  kartenabrufe += 1;
  if (kartenabrufe === 1) throw new Error("nicht bereit");
  return anlagen;
};
const kartenHass = () => ({ states: {}, themes: { darkMode: true }, callWS: kartenWS });
gestoert.hass = kartenHass();
await gestoert._laden;
bilanz.bildNachFehler = !!gestoert.shadowRoot.querySelector("img");
gestoert.hass = kartenHass();
bilanz.karteSofortNeu = kartenabrufe;
Date.now = () => uhr() + 11000;
gestoert.hass = kartenHass();
await gestoert._laden;
Date.now = uhr;
bilanz.karteNachgeholt = [kartenabrufe, gestoert._abrufFehler];

// Der gemerkte Aufbau einer älteren Fassung hält die Karte nicht auf, auch wenn er sich nicht zeichnen lässt.
const alterAufbau = async (gemerkt) => {
  const alt = new Klasse();
  alt.setConfig({ farbsatz: "petrol" });
  alt._inSpeicher(gemerkt);
  let abrufe = 0;
  alt.hass = {
    states: {},
    themes: { darkMode: true },
    callWS: async ({ type }) => (type === "heatnexus/schaubild" ? ((abrufe += 1), anlagen) : {}),
  };
  await alt._laden;
  return [abrufe, !!alt.shadowRoot.querySelector("img")];
};
bilanz.alterAufbau = await alterAufbau(
  anlagen.map((a) => ({ ...a, schema_speicher: [{ kessel: "sensor.kessel", oben: "sensor.oben" }] }))
);
bilanz.unlesbarerAufbau = await alterAufbau([{ schema_speicher: 5, schema: 7 }]);

// Scheitern nur die Texte, holt die Karte sie nach der Pause nach.
const ohneTexte = new Klasse();
ohneTexte.setConfig({ farbsatz: "petrol" });
let textabrufe = 0;
const textHass = () => ({
  states: {},
  themes: { darkMode: true },
  callWS: async ({ type }) => {
    if (type === "heatnexus/schaubild") return anlagen;
    if (type !== "heatnexus/texte") return {};
    textabrufe += 1;
    if (textabrufe === 1) throw new Error("nicht bereit");
    return { texte: {}, sprache: "en" };
  },
});
ohneTexte.hass = textHass();
await ohneTexte._laden;
Date.now = () => uhr() + 11000;
ohneTexte.hass = textHass();
await ohneTexte._laden;
Date.now = uhr;
bilanz.texteNachgeholt = [textabrufe, !!ohneTexte._texte];

// Während des Einlesens ist die Liste leer; nach der Pause fragt die Karte von selbst neu.
const wartend = new Klasse();
wartend.setConfig({ farbsatz: "petrol" });
let leereAbrufe = 0;
const leerHass = () => ({
  states: {},
  themes: { darkMode: true },
  callWS: async ({ type }) => (type === "heatnexus/schaubild" && ++leereAbrufe > 1 ? anlagen : type === "heatnexus/schaubild" ? [] : {}),
});
wartend.hass = leerHass();
await wartend._laden;
bilanz.bildNachLeererAntwort = !!wartend.shadowRoot.querySelector("img");
Date.now = () => uhr() + 11000;
wartend.hass = leerHass();
await wartend._laden;
wartend.hass = leerHass();
await wartend._laden;
Date.now = uhr;
bilanz.nachLeererAntwort = [leereAbrufe, wartend._anlagen.length > 0];

// Bleibt die Liste leer, ist die Anlage entfernt: Bild und Speicher gelten dann nicht mehr.
const entfernt = new Klasse();
entfernt.setConfig({ farbsatz: "petrol" });
const ohneAnlage = () => ({ states: {}, themes: { darkMode: true }, callWS: async ({ type }) => (type === "heatnexus/schaubild" ? [] : {}) });
entfernt.hass = ohneAnlage();
await entfernt._laden;
const erstesBild = entfernt.shadowRoot.querySelector("img");
Date.now = () => uhr() + 11000;
entfernt.hass = ohneAnlage();
await entfernt._laden;
const nochDasselbe = !!erstesBild && entfernt.shadowRoot.querySelector("img") === erstesBild;
Date.now = () => uhr() + 16 * 60 * 1000;
entfernt.hass = ohneAnlage();
await entfernt._laden;
Date.now = uhr;
bilanz.nachDemEntfernen = [nochDasselbe, !!entfernt.shadowRoot.querySelector("img"), entfernt._ausSpeicher().length];
wartend._inSpeicher(anlagen);

const bild = karte.shadowRoot.querySelector("img");
bilanz.bildVorhanden = !!bild;
// Die Plaketten der Übersicht hängt das Panel an; die Karte zeigt nur das Bild.
bilanz.plaketten = karte.shadowRoot.querySelectorAll(".plaketten").length + karte.shadowRoot.querySelectorAll(".abzeichen").length;
bilanz.kopfInhalt = karte.shadowRoot.querySelectorAll(".kartenkopf").map((kopf) => kopf.children.map((kind) => kind.tagName));
bilanz.bildAdresse = bild ? String(bild.src).slice(0, 30) : null;

// Maßstab und Laufrad: Die Überlagerungen sollen mit dem Bild wachsen, und
// das Rad ist eine eigene Zeichnung in einem Kasten, der die Drehung trägt.
const huelle = karte.shadowRoot.querySelector(".schaubild");
bilanz.einheitGesetzt = !!huelle && String(huelle.style["--hn-einheit"] || "").endsWith("cqw");
const pumpe = karte.shadowRoot.querySelector(".pumpe");
const drehkasten = pumpe && pumpe.children[0];
bilanz.laufradIstZeichnung =
  !!drehkasten &&
  drehkasten.className === "rad" &&
  drehkasten.children[0].tagName === "SVG";

// Eine zweite Anlage wird über die Kennung gewählt, nicht über die Lage.
karte.setConfig({ anlage: anlagen[1].id, farbsatz: "dunkel" });
const zweites = karte.shadowRoot.querySelector("img");
bilanz.zweiteAnlageAnders = !!zweites && String(zweites.src) !== String(bild.src);

// Abgeschaltete Bewegung: die Zustände bleiben, nur die Animation geht.
karte.setConfig({ animation: false });
const ruhig = karte.shadowRoot.querySelector(".schaubild");
bilanz.ohneAnimationRuhig = !!ruhig && String(ruhig.className).includes("ruhig");
karte.setConfig({ animation: true });
const bewegt = karte.shadowRoot.querySelector(".schaubild");
bilanz.mitAnimationBewegt = !!bewegt && !String(bewegt.className).includes("ruhig");

// Unbekannter Farbsatz: Home Assistant erwartet einen Fehler, damit der
// Editor auf YAML zurückfällt.
try {
  karte.setConfig({ farbsatz: "gibtsnicht" });
  bilanz.unbekannterSatzWirft = false;
} catch {
  bilanz.unbekannterSatzWirft = true;
}
try {
  karte.setConfig({ schrift: "gibtsnicht" });
  bilanz.unbekanntesMassWirft = false;
} catch {
  bilanz.unbekanntesMassWirft = true;
}

// Das Schriftmaß der Marken: eine Einstellung der Karte, kein fester Wert.
karte.setConfig({ schrift: "gross" });
const grosseSchrift = karte.shadowRoot.querySelector(".schaubild");
bilanz.schriftmass = grosseSchrift ? grosseSchrift.style["--hn-schrift"] : null;
karte.setConfig({ schrift: "normal" });

// Ohne Anlage bleibt ein Hinweis stehen, keine leere Fläche.
// Ohne gemerktes Bild; mit einem bliebe es bis zum Ende des Einlesens stehen.
const leer = new Klasse();
leer.setConfig({ werte: { "ohne-bild": [] } });
leer.hass = { states: {}, callWS: async () => [] };
await leer._laden;
bilanz.hinweisOhneAnlage = (leer.shadowRoot.textContent || "").includes("Noch keine Anlage");

// Der Speicher: Beim Entnehmen kehrt sich die Strömung in den Stichleitungen
// um, beim Laden nicht.
const strom = new Klasse();
strom.setConfig({});
const zustaende = {
  "switch.pufferladepumpe": { state: "off", attributes: {} },
  "switch.heizkreispumpe": { state: "on", attributes: {} },
  "sensor.kessel": { state: "80", attributes: {} },
  "sensor.tpe": { state: "50", attributes: {} },
};
strom.hass = { states: zustaende, themes: { darkMode: true }, callWS: async () => anlagen };
await strom._laden;
const senkrechte = (teil) =>
  Array.from(strom.shadowRoot.querySelectorAll(".fluss")).filter(
    (b) =>
      String(b.className).includes("senkrecht") && (!teil || b.dataset.teil === teil)
  );
const rueckwaerts = (teil) =>
  senkrechte(teil).map((b) => String(b.className).includes("rueckwaerts"));
bilanz.senkrechteVorhanden = senkrechte().length;
// Die Ladung zählt gegen den unteren Fühler: Dort holt die Pumpe ihr Wasser.
// Im Nachlauf ist der obere Bereich längst wärmer als der Kessel.
zustaende["sensor.tpa"] = { state: "71.2", attributes: {} };
zustaende["sensor.kalter_kessel"] = { state: "25", attributes: {} };
const speicher = {
  laden: "switch.pufferladepumpe",
  // Der erste Erzeuger ist kalt; geladen wird aus dem zweiten.
  kessel: ["sensor.kalter_kessel", "sensor.kessel"],
  oben: "sensor.tpe",
  unten: "sensor.tpa",
  toleranz: 0.5,
  entnahme: [],
};
zustaende["switch.pufferladepumpe"].state = "on";
zustaende["sensor.kessel"].state = "77.4";
zustaende["sensor.tpe"].state = "77.9";
bilanz.laedtImNachlauf = strom._speicherzustand(speicher).laedt;
zustaende["sensor.kessel"].state = "60";
bilanz.kalterKesselLaedtNicht = strom._speicherzustand(speicher).laedt === false;
// Ohne eigene Ladepumpe laden die Kesselpumpen, jede mit der Temperatur ihres Kessels.
zustaende["sensor.kessel"].state = "77.4";
zustaende["sensor.pumpe_kalt"] = { state: "0", attributes: {} };
zustaende["sensor.pumpe_warm"] = { state: "100", attributes: {} };
const geteilt = {
  ...speicher,
  laden: null,
  kesselpumpen: [["sensor.pumpe_kalt", "sensor.kalter_kessel"], ["sensor.pumpe_warm", "sensor.kessel"]],
  entnahme: ["sensor.pumpe_heizkreis"],
};
zustaende["sensor.pumpe_heizkreis"] = { state: "40", attributes: {} };
bilanz.kesselpumpen = [];
for (const [kalt, warm] of [["0", "100"], ["100", "0"], ["0", "0"]]) {
  zustaende["sensor.pumpe_kalt"].state = kalt;
  zustaende["sensor.pumpe_warm"].state = warm;
  const stand = strom._speicherzustand(geteilt);
  bilanz.kesselpumpen.push([stand.laedt, stand.zieht]);
}
zustaende["sensor.kessel"].state = "80";
zustaende["sensor.tpe"].state = "50";
zustaende["switch.pufferladepumpe"].state = "off";
bilanz.beimEntnehmenRueckwaerts = rueckwaerts("B-PLMi PUFFER").some(Boolean);
// Jetzt lädt der Kessel den Puffer: keine Umkehr mehr.
zustaende["switch.pufferladepumpe"].state = "on";
zustaende["switch.heizkreispumpe"].state = "off";
strom.hass = { states: zustaende, themes: { darkMode: true }, callWS: async () => anlagen };
bilanz.beimLadenVorwaerts = rueckwaerts("B-PLMi PUFFER").every((r) => !r);
// Der Wärmeerzeuger strömt immer nach oben – ob der Puffer lädt oder nicht.
bilanz.kesselImmerAufwaerts =
  rueckwaerts("PuroWIN").length > 0 && rueckwaerts("PuroWIN").every(Boolean);
bilanz.verbraucherAbwaerts = rueckwaerts("UML Heizkreis").every((r) => !r);



// Die Überlagerungen liegen über dem Bild und müssen den Farbsatz mitmachen.
const bunt = new Klasse();
bunt.setConfig({ farbsatz: "terrakotta" });
bunt.hass = { states: { "sensor.mischer": { state: "50", attributes: {} } },
  themes: { darkMode: true }, callWS: async () => anlagen };
await bunt._laden;
const grundfarben = anlagen[0].schema_grundfarben || {};
const stutzen = bunt.shadowRoot.querySelector(".mischer-stutzen");
bilanz.stutzenVorhanden = !!stutzen;
// Der Stutzen mischt Vor- und Rücklauf. Beide sind in jedem Satz derselbe
// Wert – hier muss also genau der dunkle Wert stehen.
const stutzenfarbe = String((stutzen && stutzen.style.background) || "");
bilanz.stutzenMitLeitungsfarben =
  stutzenfarbe.includes(grundfarben.vorlauf) && stutzenfarbe.includes(grundfarben.ruecklauf);
// Mit Vorlauftemperatur zählt sie statt der Stellung: 65 °C ist heiß, auch bei halb offenem Mischer.
const vorlaufrot = new Klasse();
vorlaufrot.setConfig({});
vorlaufrot.hass = { states: { "sensor.mischer": { state: "50", attributes: {} }, "sensor.vorlauf": { state: "65", attributes: {} } },
  themes: { darkMode: true }, callWS: async () => anlagen };
await vorlaufrot._laden;
bilanz.stutzenNachVorlauf = [stutzenfarbe, vorlaufrot.shadowRoot.querySelector(".mischer-stutzen").style.background].map((f) => Number(/(\d+)%/.exec(f)[1]));
// Die Schichtung mischt warm und kalt – die folgen dem Satz.
const schichtung = bunt.shadowRoot.querySelector(".schichtung");
const schichtfarbe = String((schichtung && schichtung.style.background) || "");
bilanz.schichtungOhneDunkelwert =
  !!schichtung &&
  !schichtfarbe.includes(grundfarben.warm) &&
  !schichtfarbe.includes(grundfarben.kalt);
bilanz.grundfarbenMitgeliefert = Object.keys(grundfarben).length;

// Die Werteliste: Aufbau der Zeile, eigene Angaben je Wert, fremde Entität.
const liste = new Klasse();
liste.setConfig({
  anlage: anlagen[0].id,
  titel_bild: "",
  titel_liste: "Meine Werte",
  pumpen: false,
  zusatzwerte: [
    "sensor.kessel",
    { entity: "sensor.leistung", name: "Leistung oben", symbol: "mdi:gauge", teil: "aus" },
    { entity: "sensor.fremd", beschriftung: "Heizhaus" },
  ],
});
liste.hass = {
  states: {
    "sensor.kessel": { state: "68", attributes: { unit_of_measurement: "°C" } },
    "sensor.leistung": { state: "40", attributes: { unit_of_measurement: "%" } },
    "sensor.fremd": {
      state: "7",
      attributes: { friendly_name: "Solarertrag", icon: "mdi:solar-power" },
    },
  },
  themes: { darkMode: true },
  callWS: async () => anlagen,
};
await liste._laden;
const zeilen = liste.shadowRoot.querySelectorAll(".zeile");
const inhalt = (zeile, wahl) => {
  const knoten = zeile.querySelector(wahl);
  return knoten ? knoten.textContent : null;
};
bilanz.zeilenAnzahl = zeilen.length;
bilanz.nameLinks = inhalt(zeilen[0], ".titel");
bilanz.teilAmWert = inhalt(zeilen[0], ".bezeichnung");
bilanz.zeileMitSymbol = !!zeilen[0].querySelector("ha-icon");
bilanz.eigenerName = inhalt(zeilen[1], ".titel");
bilanz.teilAbgewaehlt = inhalt(zeilen[1], ".bezeichnung") === "";
bilanz.fremdeEntitaet = inhalt(zeilen[2], ".titel");
bilanz.eigeneBeschriftung = inhalt(zeilen[2], ".bezeichnung");
bilanz.ueberschriften = liste.shadowRoot.querySelectorAll("h2").map((h) => h.textContent);
bilanz.ohnePumpenmarke = !liste.shadowRoot.querySelector(".pumpe");

// Der alte Aufbau bleibt erreichbar: Anlagenteil links, Datenpunkt am Wert.
liste.setConfig({
  anlage: anlagen[0].id,
  zeilen: { aufbau: "wert_rechts" },
  zusatzwerte: ["sensor.kessel"],
});
const altezeile = liste.shadowRoot.querySelector(".zeile");
bilanz.altTeilLinks = inhalt(altezeile, ".titel");
bilanz.altNameAmWert = inhalt(altezeile, ".bezeichnung");

// Einheit, Symbolfarbe und Klick je Zeile.
liste.setConfig({
  anlage: anlagen[0].id,
  zusatzwerte: [
    { entity: "sensor.kessel", einheit: false, klick: false, farbe: "red" },
  ],
});
const knapp = liste.shadowRoot.querySelector(".zeile");
bilanz.ohneEinheit = knapp.querySelector(".wert").textContent;
bilanz.ohneKlick = !String(knapp.className).includes("klickbar");
bilanz.symbolfarbe = knapp.querySelector("ha-icon").style.color;

// Umsortieren im Editor: der Eintrag wandert, die Angaben bleiben.
editor.setConfig({
  anlage: anlagen[0].id,
  zusatzwerte: ["sensor.kessel", { entity: "sensor.leistung", name: "Leistung" }],
});
editor._verschieben(1, 0);
bilanz.umsortiert = editor._config.zusatzwerte.map((e) => (typeof e === "string" ? e : e.entity));
bilanz.umsortiertName = editor._config.zusatzwerte[0].name;
// Eine andere Einstellung lässt die Mischung aus Anlagenwerten und eigenen Sensoren stehen.
const gemischt = (config, aendern = {}) => {
  editor.setConfig({ anlage: anlagen[0].id, ...config });
  editor._hauptGeaendert({ ...editor._daten(), schrift: "gross", ...aendern });
  return editor._config.zusatzwerte.map((e) => e.entity || e);
};
const mischung = { zusatzwerte: ["sensor.fremd", "sensor.kessel", "sensor.leistung"] };
bilanz.mischungBleibt = gemischt(mischung);
bilanz.mischungSortiert = gemischt(mischung, { zusatzwerte: ["sensor.leistung", "sensor.kessel"] });
bilanz.mischungErgaenzt = gemischt(mischung, { zusatzwerte: ["sensor.kessel"], weitere: ["sensor.fremd", "sensor.neu"] });
// Ein Wert, der in beiden Auswahllisten steht, kommt einmal in die Karte.
bilanz.mischungDoppelt = gemischt(mischung, { weitere: ["sensor.kessel", "sensor.fremd"] });
// Angaben aus YAML bleiben stehen, die vorbelegte Überschrift wird nicht mitgespeichert.
const nachAenderung = (config, aendern = {}) => {
  gemischt(config, aendern);
  const { titel_bild: bild = null, titel_liste: werte = null, zeilen } = editor._config;
  return { bild, werte, zeilen };
};
bilanz.editorBewahrt = {
  zeilen: nachAenderung({ zeilen: { teil: "aus", einheit: false, klick: false, farbe: "red" } }).zeilen,
  vorbelegt: nachAenderung({}).bild,
  eigen: nachAenderung({ titel_bild: "Keller" }).bild,
  neu: nachAenderung({}, { titel_liste: "Messwerte" }).werte,
  geleert: nachAenderung({}, { titel_bild: undefined }).bild,
};
// Vorbelegte Werte eines Anlagenteils gelten nicht als eigene Wahl; eine Abwahl bleibt gespeichert.
{
  const teil = jeTeil.schema[0].name;
  editor.setConfig({ anlage: anlagen[0].id });
  editor._hauptGeaendert({ ...editor._daten(), schrift: "gross" });
  const unberuehrt = editor._config.werte === undefined && editor._config.schrift === "gross";
  editor._hauptGeaendert({ ...editor._daten(), werte: { ...editor._daten().werte, [teil]: [] } });
  bilanz.editorWerte = { unberuehrt, abgewaehlt: editor._config.werte };
  bilanz.editorWerteTeil = teil;
}
// Das Symbol der Anlage füllt das Formular, wird aber erst nach eigener Wahl gespeichert.
const symbolNach = (config, aendern) => {
  editor.setConfig({ anlage: anlagen[0].id, zusatzwerte: ["sensor.kessel"], ...config });
  const [eintrag] = editor._eintraege();
  editor._eintragGeaendert(eintrag.entity, { ...editor._eintragDaten(eintrag, editor._angaben(eintrag.entity)), ...aendern });
  return editor._eintraege()[0].symbol || null;
};
const vorgabe = editor._angaben("sensor.kessel").symbol;
bilanz.symbolGespeichert = {
  vorhanden: Boolean(vorgabe),
  unveraendert: symbolNach({}, { name: "Kessel" }),
  gewaehlt: symbolNach({}, { symbol: "mdi:star" }),
  eigenes: symbolNach({ zusatzwerte: [{ entity: "sensor.kessel", symbol: vorgabe }] }, { name: "Kessel" }) === vorgabe,
  ohneSymbole: symbolNach({ zeilen: { symbol: "aus" } }, { name: "Kessel" }),
};
// Die Leertaste öffnet eine Zeile der Liste, ohne die Seite zu blättern; andere Tasten bleiben frei.
editor.setConfig({ anlage: anlagen[0].id, zusatzwerte: ["sensor.kessel"] });
bilanz.listeTasten = [" ", "Enter", "Tab"].map((key) => {
  let gehalten = false;
  editor._offen = null;
  editor._liste().children[1].ausloesen("keydown", { key, preventDefault: () => (gehalten = true) });
  return [gehalten, editor._offen === "sensor.kessel"];
});
editor._offen = null;
// Eine neue Karte zeigt die erste Anlage; das Formular ändert daran nichts.
editor.setConfig({});
bilanz.neueKarteAnlage = editor._daten().anlage === anlagen[0].id;
editor.setConfig({ zusatzwerte: ["sensor.kessel", "sensor.leistung"] });
// Die Überschrift „Anordnung“ steht nur über gewählten Werten.
bilanz.listeMitWerten = editor._liste().children.map((kind) => String(kind.textContent || "").trim());
editor.setConfig({ anlage: anlagen[0].id });
bilanz.listeOhneWerte = editor._liste().children.length;
// Der Editor nennt, was die Karte aus der Darstellung des Panels übernimmt.
bilanz.hinweis = editor._hinweisText();
// Ein geleertes Textfeld meldet `undefined`; gespeichert wird der leere Text, der die Überschrift ausblendet.
editor.setConfig({ anlage: anlagen[0].id });
editor._hauptGeaendert({ ...editor._daten(), titel_bild: undefined });
bilanz.titelGeleert = [editor._config.titel_bild, editor._config.titel_liste];
// Die Liste nennt Namen und Anlagenteil aus der gewählten Anlage; ein Wechsel der Anlage zeichnet sie neu.
editor._config = { anlage: "fremd", zusatzwerte: ["sensor.kessel"] };
editor._listeKnoten = editor._liste();
editor._listeStand = undefined;
editor._listeAuffrischen();
editor._config = { ...editor._config, anlage: anlagen[0].id };
editor._listeAuffrischen();
bilanz.listeNachAnlagenwechsel = String(editor._listeKnoten.children[1].textContent || "");
editor.setConfig({ anlage: anlagen[0].id });

// Eigene Zeichnung je Anlagenteil und der Mischer als Schalter.
const gezeichnet = new Klasse();
gezeichnet.setConfig({ anlage: anlagen[0].id, mischer: false });
let gefragt = null;
gezeichnet.hass = {
  states: {},
  themes: { darkMode: true },
  callWS: async (anfrage) => {
    gefragt = anfrage;
    return anlagen;
  },
};
await gezeichnet._laden;
bilanz.ohneMischermarke = !gezeichnet.shadowRoot.querySelector(".mischer");
gezeichnet.setConfig({ anlage: anlagen[0].id, zeichnungen: { "PuroWIN": "kessel-pellets" } });
await gezeichnet._laden;
bilanz.zeichnungGefragt = gefragt && gefragt.zeichnungen ? gefragt.zeichnungen.PuroWIN : null;

// Der Editor kennt die gezeichneten Teile und die vorhandenen Zeichnungen.
editor.setConfig({ anlage: anlagen[0].id });
const bildAb2 = editor._schema().find((f) => f.name === "bild_ab");
const zeichnungen = bildAb2.schema.find((f) => f.name === "zeichnungen");
bilanz.zeichenbareTeile = zeichnungen.schema.map((f) => editor._beschriftung(f));
bilanz.zeichnungenZurWahl = zeichnungen.schema[0].selector.select.options.length;

// Die Vorbelegung der Überschriften folgt der Sprache.
const englisch = await Klasse.getConfigElement();
englisch.setConfig({});
englisch.hass = {
  states: {},
  callWS: async ({ type }) =>
    type === "heatnexus/texte" ? { "Werte": "Values", "Anlagenübersicht": "Plant overview" } : anlagen,
};
await englisch._laden;
const vorbelegung = englisch._daten();
bilanz.vorbelegtEnglisch = [vorbelegung.titel_bild, vorbelegung.titel_liste];

// Eine Anlage mit eigener Sprache beschriftet Bild und Liste mit ihrem Wörterbuch.
const eigene = anlagen.map((anlage, stelle) =>
  stelle === 1 ? { ...anlage, sprache: "nl", texte: { Werte: "Waarden", "Anlagenübersicht": "Overzicht" } } : anlage
);
const niederlaendisch = new Klasse();
niederlaendisch.setConfig({ anlage: anlagen[1].id, zusatzwerte: ["sensor.kessel"] });
niederlaendisch.hass = {
  states: { "sensor.kessel": { state: "70", attributes: {} } },
  themes: { darkMode: true },
  callWS: async ({ type }) => (type === "heatnexus/texte" ? {} : eigene),
};
await niederlaendisch._laden;
const sprachteile = niederlaendisch.shadowRoot.querySelectorAll("[lang]");
bilanz.eigeneSprache = {
  lang: sprachteile.map((teil) => teil.getAttribute("lang")),
  titel: niederlaendisch.shadowRoot.querySelectorAll("h2").map((titel) => titel.textContent),
};

// Die Wahlen aus „Darstellung“ in der Seitenleiste gelten auch in der Karte.
const mitDarstellung = new Klasse();
mitDarstellung.setConfig({ anlage: anlagen[0].id });
mitDarstellung.hass = {
  states: {},
  themes: { darkMode: true },
  callWS: async (anfrage) =>
    anfrage.type === "heatnexus/anordnung" ? { einstellungen: { puffer_werte: "drei", werte_lage: "unter" } } : anlagen,
};
await mitDarstellung._laden;
bilanz.darstellung = {
  puffer: mitDarstellung._stilwahl("puffer_werte"),
  lage: mitDarstellung._stilwahl("werte_lage"),
  ohne: karte._stilwahl("puffer_werte"),
};

console.log(JSON.stringify(bilanz));
