/** Karte „Heizkreise und Warmwasser“: „+ Wert“, Entfernen und Zurückholen, Marken, Standard, Folgen für andere Karten. */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

browserAttrappe();
await import(pathToFileURL(process.argv[2]).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const gleich = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const text = (knoten) => String((knoten && knoten.textContent) || "");

const SPERRE = { ist: "sensor.ww", wahl: "select.wahl", wahl_gesperrt: ["Standby"], art: null, art_gesperrt: [], art_offen: [] };
const ANLAGE = {
  id: "a",
  name: "Anlage",
  heizkreise: [{ entity: "climate.hk", titel: "Süd", warmwasser_sperre: SPERRE }, { entity: "climate.nord", titel: "Nord" }],
  steuerung: {
    heizkreise: [{ entity: "climate.hk", titel: "Süd", vorlauf: "sensor.vorlauf" }],
    warmwasser: { ist: "sensor.ww", soll: "sensor.soll", sperre: SPERRE, taste: { entity: "switch.laden", titel: "Warmwasser laden", frage: "?" } },
  },
  warmwasser: [{ entity: "sensor.ww", titel: "Ist" }, { entity: "sensor.soll", titel: "Soll-Temperatur" }, { entity: "sensor.pumpe", titel: "Ladepumpe" }],
  status: [{ entity: "sensor.phase", titel: "Betriebszustand", symbol: "mdi:fire", rolle: "zustand" }],
  wartung: { weitere: [{ entity: "sensor.zug", titel: "Kaminzug" }, { entity: "button.start", titel: "Ausbrand starten" }] },
  schnellzugriff: [{ kennung: "t1|warmwasser_laden", entity: "switch.laden", titel: "Warmwasser laden", vorgabe: true }],
};
const element = new klasse();
const gesendet = [];
const zustand = (state, attributes = {}) => ({ state, attributes });
element._hass = {
  states: {
    "climate.hk": zustand("heat", { current_temperature: 20.6, temperature: 21 }),
    "climate.nord": zustand("heat", { current_temperature: 19, temperature: 20 }),
    "select.wahl": zustand("Standby"),
    "switch.laden": zustand("off"),
    ...Object.fromEntries(["ww", "soll", "pumpe", "phase", "vorlauf"].map((name) => [`sensor.${name}`, zustand("41")])),
  },
  callWS: async (nachricht) => (gesendet.push(nachricht), {}),
};
element._daten = { anlagen: [ANLAGE] };
element._anlageIndex = 0;
element._reiter = "uebersicht";
element._bindungen = [];
element._hilfe = {};
element._befund = {};
element._befundZeit = Date.now();
element._zeichnen = () => {};
const meldungen = [];
element._melden = (satz) => meldungen.push(satz);
const setzen = (kreisWahl, versteckt = []) => {
  element._anordnung = { einstellungen: kreisWahl ? { kreis_wahl: { a: kreisWahl } } : {}, uebersicht: { versteckt: versteckt.map((id) => `a|${id}`) } };
};
const wahl = () => (element._einstellungen().kreis_wahl || {}).a;
const karten = (anlage = ANLAGE, imBild = new Set()) => {
  element._bindungen = [];
  element._statusImBild = () => imBild;
  const gebaut = element._kreiskarten(anlage);
  element._bindungen.forEach((binden) => binden());
  return gebaut;
};
const karte = () => karten()[0].knoten;
const namen = (k) => k.querySelectorAll(".kreiskachel-name").map(text);
const offen = (k) => ((k.querySelector(".kreis-dazu") || {}).children || []).map((z) => text((z.className.includes("status-zeile") ? z : z.querySelector(".status-zeile")).querySelector(".titel")));
const klappe = (k) => k.querySelector(".kreiskachel-weitere").querySelectorAll(".status-zeile").map((z) => text(z.querySelector(".titel")));
const rahmen = (k, kennung) => k.querySelectorAll(".kreis-eintrag").find((r) => r.dataset.kreis === `a|${kennung}`);
const weg = (k, kennung) => rahmen(k, kennung).querySelectorAll(".reiter-griff").find((t) => t.title === "Entfernen").ausloesen("click");
const fenster = () => element.shadowRoot.querySelector(".imblick-auswahl");
const wahlzeile = (name) => fenster().querySelectorAll(".imblick-zeile").find((z) => text(z.querySelector(".imblick-name")).startsWith(name));
const zu = () => fenster().querySelectorAll(".dialog-taste").at(-1).ausloesen("click");

element._anordnen = false;
setzen();
pruefen(!karte().querySelector(".befund-plus") && !karte().querySelector(".kreis-eintrag"), "Außerhalb der Anordnung: kein „+ Wert“, kein Rahmen", null);

element._anordnen = true;
{
  const k = karte();
  pruefen(k.querySelector(".befund-plus") && !k.querySelector(".karte-angepasst") && !k.querySelector(".hinzugefuegt") && !k.querySelector(".entfernt-liste"), "Standard: „+ Wert“ ohne Marken", null);
  pruefen(k.querySelectorAll(".kreiskachel").every((kachel) => kachel.getAttribute("inert") === ""), "In der Anordnung verstellt kein Klick auf eine Kachel etwas", null);
  k.querySelector(".befund-plus").ausloesen("click");
  const oben = fenster().querySelector(".imblick-liste").children.filter((z) => z.className === "imblick-zeile").map((z) => text(z.querySelector(".imblick-name").children[0]));
  pruefen(gleich(oben, ["Süd", "Nord", "Warmwasser", "Ist", "Soll-Temperatur", "Ladepumpe", "Vorlauf · Süd"]), "Fenster: oben, was zur Karte passt", oben);
  pruefen(!fenster().querySelector(".imblick-weitere").open && text(wahlzeile("Betriebszustand").querySelector(".imblick-ort")) === "im Systemstatus", "Fenster: weitere Werte eingeklappt mit ihrem Ort", null);
  pruefen(text(wahlzeile("Ist").querySelector(".imblick-ort")) === "auf der Kachel „Warmwasser“", "Fenster: der Istwert steht schon auf der Kachel", null);
  pruefen(wahlzeile("Kaminzug") && !wahlzeile("Ausbrand starten"), "Fenster: Tasten sind keine Werte", null);
  wahlzeile("Vorlauf").ausloesen("click");
  wahlzeile("Betriebszustand").ausloesen("click");
  pruefen(gleich(wahl(), ["wert:sensor.vorlauf", "wert:sensor.phase"]) && gesendet.at(-1).type === "heatnexus/anordnung/einstellungen", "Hinzufügen speichert nur die Abweichung", wahl());
  pruefen(wahlzeile("Vorlauf").getAttribute("aria-pressed") === "true", "Hinzufügen setzt das Häkchen", null);
  zu();
}
{
  const k = karte();
  pruefen(gleich(offen(k), ["Vorlauf · Süd", "Betriebszustand"]) && gleich(klappe(k), ["Soll-Temperatur", "Ladepumpe"]), "Hinzugefügtes steht sichtbar unter den Kacheln, nicht in der Klappzeile", offen(k));
  pruefen(text(k.querySelector(".karte-angepasst")) === "Angepasst" && k.querySelectorAll(".marke-dazu").length === 2, "Marken „Angepasst“ und „Hinzugefügt“", null);
  element._anordnen = false;
  pruefen(gleich(offen(karte()), ["Vorlauf · Süd", "Betriebszustand"]) && !karte().querySelector(".marke-dazu"), "Außerhalb der Anordnung stehen sie ohne Marke da", null);
  element._anordnen = true;
  weg(k, "wert:sensor.phase");
  pruefen(gleich(wahl(), ["wert:sensor.vorlauf"]) && element._tastaturFokus === '[data-plus="kreis|a"]', "Hinzugefügtes verschwindet ganz, der Fokus bleibt an „+ Wert“", element._tastaturFokus);
}
{
  setzen();
  weg(karte(), "kreis:climate.nord");
  pruefen(gleich(wahl(), ["weg:kreis:climate.nord"]) && element._tastaturFokus === '[data-zurueck="kreis|a|kreis:climate.nord"]', "Entfernen: der Fokus geht an den Eintrag unter „Entfernt“", element._tastaturFokus);
  weg(karte(), "wasser:sensor.pumpe");
  let k = karte();
  const entfernt = k.querySelectorAll(".entfernt-zeile");
  pruefen(gleich(namen(k), ["Süd", "Warmwasser"]) && gleich(klappe(k), ["Soll-Temperatur"]), "Entfernte Kachel und Zeile fehlen", namen(k));
  pruefen(gleich(entfernt.map((z) => z.getAttribute("aria-label")), ["Wieder anzeigen: Nord", "Wieder anzeigen: Ladepumpe"]), "Beide stehen unter „Entfernt“", null);
  entfernt[1].ausloesen("click");
  k = karte();
  pruefen(rahmen(k, "wasser:sensor.pumpe") && k.querySelector(".kreiskachel-weitere").open, "Zurückgeholt steht die Zeile sichtbar in der Klappzeile", null);
  element._anordnung.einstellungen.kreis_wahl.b = ["weg:kreis:climate.x"];
  element._anordnung.einstellungen.status_wahl = { a: ["status:x"] };
  k.querySelector(".befund-plus").ausloesen("click");
  fenster().querySelector(".wahl-standard").ausloesen("click");
  zu();
  pruefen(gleich(element._einstellungen(), { kreis_wahl: { b: ["weg:kreis:climate.x"] }, status_wahl: { a: ["status:x"] } }), "Standard: nur diese Karte dieser Anlage", element._einstellungen());
}
{
  element._anordnen = false;
  const tasten = () => element._schnellzugriffKennungen(ANLAGE);
  const gesperrt = () => text(karte().querySelector(".kreiskachel-unter")).includes("Warmwasser gesperrt");
  setzen();
  pruefen(!tasten().length && !gesperrt(), "Mit Kachel: Laden und Sperre stehen am Speicher", tasten());
  setzen(["weg:speicher:sensor.ww"]);
  pruefen(gleich(tasten(), ["t1|warmwasser_laden"]), "Kachel entfernt: „Warmwasser laden“ steht wieder im Schnellzugriff", tasten());
  pruefen(gesperrt(), "Kachel entfernt: die Sperre steht am Heizkreis", null);
  setzen(["weg:speicher:sensor.ww", "weg:wasser:sensor.soll", "weg:wasser:sensor.pumpe"]);
  pruefen(karten()[0].titel === "Heizkreise" && gleich(karten()[0].umfasst, ["warmwasser"]), "Ohne Warmwasser heißt die Karte „Heizkreise“ und bleibt eine Karte", karten()[0].titel);
  const alles = ["weg:kreis:climate.hk", "weg:kreis:climate.nord", ...wahl()];
  setzen(alles);
  pruefen(!karten().length, "Alles entfernt: die Karte fehlt", karten().length);
  element._anordnen = true;
  const [leer] = karten();
  pruefen(leer.titel === "Heizkreise und Warmwasser" && leer.knoten.querySelector(".befund-plus") && leer.knoten.querySelectorAll(".entfernt-zeile").length === 5, "Alles entfernt: in der Anordnung bleibt sie erreichbar", leer.titel);
}
{
  setzen(["wert:sensor.phase"], ["heizkreise"]);
  const getrennt = Object.fromEntries(karten().map((k) => [k.id, [!!k.knoten.querySelector(".befund-plus"), offen(k.knoten).length]]));
  pruefen(gleich(getrennt, { heizkreise: [false, 0], warmwasser: [true, 1] }), "Getrennt trägt die sichtbare Karte „+ Wert“ und die hinzugefügten Werte", getrennt);
  setzen(["wasser:sensor.pumpe"]);
  pruefen(!karte().querySelector(".kreis-dazu"), "Ein Wert, der ab Werk hier steht, zählt nicht als hinzugefügt", null);
  const imBild = karten(ANLAGE, new Set(["sensor.pumpe"]))[0].knoten;
  pruefen(gleich(offen(imBild), ["Ladepumpe"]), "Was das Schaubild zeigt, steht hinzugefügt trotzdem hier", offen(imBild));
  setzen(Array.from({ length: 256 }, (_, nummer) => `wert:sensor.alt${nummer}`));
  element._kreisUmschalten(ANLAGE, "kreis:climate.hk");
  pruefen(wahl().length === 256 && meldungen.at(-1).includes("256"), "Über der Grenze wird nichts gespeichert, sondern gemeldet", meldungen);
}
{
  element._anordnen = false;
  setzen(["wert:sensor.spaet"]);
  karten();
  let gebaut = 0;
  element._zeichnenAnOrt = () => (gebaut += 1);
  element._gebaut = true;
  element._imBlickAlle();
  const vorher = gebaut;
  element._hass.states["sensor.spaet"] = zustand("3");
  element._statusKennwerte = () => [{ entity: "sensor.spaet", titel: "Spät", symbol: "mdi:chart-line" }];
  element._imBlickAlle();
  pruefen(vorher === 0 && gebaut === 1, "Ein Kennwert der Auswertung erscheint, sobald sie geladen ist", [vorher, gebaut]);
}

process.stdout.write(JSON.stringify({ faelle }), () => process.exit(0));
