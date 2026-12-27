/** Stapelt erfundene Karten und gibt je Fall das Ergebnis als JSON aus; gerufen von `test_oberflaeche_stapeln.py`. */
const [, , ordnungDatei, anordnenDatei] = process.argv;
const { stapeln, stapelWaehlen } = await import(ordnungDatei);
const { AnordnenMixin } = await import(anordnenDatei);

const hoehen = (tabelle) => (id) => tabelle[id];
const karte = (id, breite = 1, mehr = {}) => ({ id, breite, ...mehr });
const ergebnis = {};

// Reine Rechnung.
ergebnis.stapel = stapeln(
  [karte("bild", 2, { dehnt: true }), karte("status"), karte("blick"), karte("kreise"), karte("meldung", 1, { zu: true })],
  4,
  hoehen({ bild: 500, status: 480, blick: 200, kreise: 220, meldung: 50 })
);
// Wie in der Wartung: Zugeklappte Karten füllen die Lücken neben der hohen Pflege.
ergebnis.eingereiht = stapeln(
  [karte("pflege"), karte("brennstoff"), karte("meldungen"), ...["zaehler", "abruf", "ebene"].map((id) => karte(id, 1, { zu: true, eingereiht: true }))],
  3,
  hoehen({ pflege: 415, brennstoff: 300, meldungen: 150, zaehler: 55, abruf: 55, ebene: 55 })
);
ergebnis.voll = stapeln([karte("a"), karte("b")], 3, hoehen({ a: 100, b: 100 }));
ergebnis.mindestbreite = stapeln([karte("a", 2), karte("b", 1), karte("c", 3)], 3, hoehen({ a: 100, b: 100, c: 100 }));
ergebnis.zuBreit = stapeln([karte("a", 4)], 2, hoehen({ a: 100 }));
ergebnis.breitenabhaengig = stapeln([karte("a"), karte("b")], 3, (id, breite) => (breite > 1 ? 120 : 200));
const waehlen = (karten, zahl, hoeheVon, fest = false) => stapelWaehlen([{ karten, hoeheVon }], zahl, { fest });
ergebnis.wahlFrei = waehlen([karte("a"), karte("b"), karte("c")], 5, () => 100).spalten;
ergebnis.wahlFest = waehlen([karte("a"), karte("b")], 4, () => 100, true).spalten;
// Eine lange Karte unter einer kurzen: Der größere Überhang spart eine halb leere Reihe.
ergebnis.ueberhang = waehlen([karte("a"), karte("b"), karte("c"), karte("d"), karte("e"), karte("f")], 3, hoehen({ a: 500, b: 400, c: 100, d: 700, e: 100, f: 100 }), true);
ergebnis.leer = stapeln([], 3, () => 0);

// Messen und Setzen an einer Attrappe: Höhe je Karte, frei änderbar.
class Knoten {
  constructor(name, hoehe = 0) {
    Object.assign(this, { name, hoehe, children: [], dataset: {}, klassen: new Set(), werte: {}, versteckt: false });
    this.style = { setProperty: (k, v) => (this.werte[k] = v) };
    this.classList = {
      toggle: (k, an) => (an ? this.klassen.add(k) : this.klassen.delete(k)),
      add: (...k) => k.forEach((x) => this.klassen.add(x)),
      remove: (...k) => k.forEach((x) => this.klassen.delete(x)),
      contains: (k) => this.klassen.has(k),
    };
  }
  appendChild(k) { this.children.push(k); return k; }
  get childElementCount() { return this.children.length; }
  matches() { return this.zu === true; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
  getClientRects() { return this.versteckt ? [] : [1]; }
  getBoundingClientRect() { return { height: this.versteckt ? 0 : this.hoehe }; }
}
let spalten = 4;
let breite = 1360;
globalThis.document = { createElement: () => { const k = new Knoten("raster"); Object.defineProperty(k, "clientWidth", { get: () => breite }); return k; } };
globalThis.getComputedStyle = () => ({
  gridTemplateColumns: Array(spalten).fill("320px").join(" "), columnGap: "16px", paddingLeft: "16px", paddingRight: "16px",
});
let bilder = [];
globalThis.requestAnimationFrame = (f) => bilder.push(f);
const bild = () => { const jetzt = bilder; bilder = []; jetzt.forEach((f) => f()); };
let beobachter = [];
class Beobachter {
  constructor(ruf) { this.ruf = ruf; this.ziele = []; beobachter.push(this); }
  observe(z) { this.ziele.push(z); }
  disconnect() { this.ziele = []; }
}
class Flaeche extends AnordnenMixin(class {}) {
  _anordner(k) { return k.knoten; }
  _zeitgeber(ruf) { ruf(); }
}

function aufbau({ reiter = "uebersicht", anordnen = false, waechter = true, hoehe = 1, anordnung = {} } = {}) {
  globalThis.ResizeObserver = waechter ? Beobachter : undefined;
  beobachter = [];
  bilder = [];
  const f = new Flaeche();
  Object.assign(f, { _reiter: reiter, _anordnen: anordnen, _anordnung: { [reiter]: anordnung }, _aufbauAbbruch: new AbortController(), _stapelRaster: [], _befund: {} });
  const k = Object.fromEntries([["bild", 500], ["status", 480], ["blick", 200], ["kreise", 220]].map(([n, h]) => [n, new Knoten(n, h * hoehe)]));
  const raster = f._raster({ id: "a" }, Object.entries(k).map(([id, knoten]) => ({ id, knoten, breite: id === "bild" ? 2 : 1 })), "");
  f._stapelBeginnen();
  return { f, k, raster, gestapelt: () => raster.classList.contains("gestapelt"), plaetze: () => raster.children.map((n) => n.werte["--stapel-platz"]) };
}

let a = aufbau({ anordnung: { ordnung: ["a|kreise", "a|bild"], breite: { "a|status": 2 } } });
ergebnis.gestapelt = a.gestapelt();
ergebnis.dom = a.raster.children.map((n) => n.name);
ergebnis.breiten = a.raster.children.map((n) => n.werte["--breite"]);
ergebnis.andererReiter = aufbau({ reiter: "steuerung" }).gestapelt();
ergebnis.wartung = aufbau({ reiter: "wartung" }).gestapelt();
ergebnis.imAnordnen = aufbau({ anordnen: true }).gestapelt();
ergebnis.ohneWaechter = aufbau({ waechter: false }).gestapelt();
ergebnis.hoeheNull = aufbau({ hoehe: 0 }).gestapelt();
spalten = 1;
ergebnis.handy = aufbau().gestapelt();
spalten = 4;

// Eine Karte wächst nach: ein Durchlauf je Bild, danach Ruhe.
a = aufbau();
const vorher = a.plaetze().join("|");
let gesetzt = 0;
const setzen = a.f._stapelSetzen.bind(a.f);
a.f._stapelSetzen = (s) => { gesetzt += 1; return setzen(s); };
const melden = () => beobachter.forEach((b) => b.ruf([]));
melden(); melden();
ergebnis.gebuendelt = bilder.length;
bild();
ergebnis.ohneAenderung = gesetzt;
a.k.blick.hoehe = 900;
melden(); bild(); melden(); bild(); melden(); bild();
ergebnis.nachWachsen = gesetzt;
ergebnis.neueLage = a.plaetze().join("|") !== vorher;
a.k.blick.versteckt = true;
melden(); bild(); melden(); bild();
ergebnis.nachVerschwinden = gesetzt;

a.f._aufbauAbbruch.abort();
ergebnis.abgemeldet = beobachter.every((b) => !b.ziele.length);

console.log(JSON.stringify(ergebnis));
