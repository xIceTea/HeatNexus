/** Fährt die gestapelte Übersicht im Betrieb: Breite, Wachsen, Klappen, mehrere Raster. Gerufen von `test_oberflaeche_stapeln.py`. */
const [, , anordnenDatei] = process.argv;
const { AnordnenMixin } = await import(anordnenDatei);
const ergebnis = {};
const LUECKE = 16;

// Uhr, Bilder und Zeitgeber laufen nur, wenn der Test sie weiterstellt.
let uhr = 1e6;
let bilder = [];
let zeitgeber = [];
let beobachter = [];
const schaubilder = [];
Date.now = () => uhr;
globalThis.requestAnimationFrame = (f) => bilder.push(f);
globalThis.ResizeObserver = class {
  constructor(ruf) { this.ruf = ruf; this.ziele = []; beobachter.push(this); }
  observe(ziel) { this.ziele.push(ziel); }
  disconnect() { this.ziele = []; }
};
/** Ein Bild: Browser meldet Größen, fällige Zeitgeber und Bilder laufen. */
function bild(anzahl = 1) {
  for (let nr = 0; nr < anzahl; nr += 1) {
    uhr += 16;
    beobachter.forEach((b) => b.ziele.length && b.ruf([]));
    const faellig = zeitgeber.filter((z) => z.wann <= uhr);
    zeitgeber = zeitgeber.filter((z) => z.wann > uhr);
    faellig.forEach((z) => z.ruf());
    const jetzt = bilder;
    bilder = [];
    jetzt.forEach((f) => f());
    // Ein Schaubild zeichnet sich ein Bild nach seiner neuen Breite neu.
    schaubilder.forEach((b) => b.einpassen());
  }
}

let ohneHalt = 0;
/** Eine Karte aus Text: je schmaler, desto höher. `text` ist ihre Fläche, `kopf` der feste Teil. */
class Knoten {
  constructor({ kopf = 60, text = 0, zu = false, klassen = [] } = {}) {
    Object.assign(this, { kopf, text, zu, children: [], dataset: {}, klassen: new Set(klassen), werte: {}, bild: null });
    this.style = { setProperty: (k, v) => (this.werte[k] = v) };
    this.classList = {
      toggle: (k, an) => (an ? this.klassen.add(k) : this.klassen.delete(k)),
      add: (k) => this.klassen.add(k),
      remove: (k) => this.klassen.delete(k),
      contains: (k) => this.klassen.has(k),
    };
  }
  appendChild(k) { this.children.push(k); k.eltern = this; return k; }
  get childElementCount() { return this.children.length; }
  matches() { return this.zu; }
  // Die Klappzeile „Weitere Werte“ in der Karte, wenn sie offen ist.
  querySelector() { return this.innenOffen ? {} : null; }
  querySelectorAll() { return this.bild ? [this.bild] : []; }
  getClientRects() { return [1]; }
  get weite() {
    if (this.style.position === "absolute") {
      if (!this.eltern.style.minHeight) ohneHalt += 1;
      return parseInt(this.style.width, 10);
    }
    if (!this.eltern.klassen.has("gestapelt")) return 320;
    const [, von, , bis] = this.werte["--stapel-platz"].split(" / ").map(Number);
    return Math.floor(((this.eltern.breite - 2 * LUECKE + LUECKE) * (bis - von)) / this.eltern.werte["--stapel-spalten"] - LUECKE);
  }
  getBoundingClientRect() {
    if (this.raster) return { height: 700 };
    const offen = this.children.some((kind) => kind.matches()) ? this.children.every((kind) => kind.zu) === false : !this.zu;
    return { height: this.kopf + (offen ? this.text / (this.bild ? this.bild.gezeichnet : this.weite) : 0) };
  }
}
/** Ein Schaubild, dessen Höhe an der Breite hängt, für die es gezeichnet ist. */
function mitBild(knoten, gezeichnet) {
  knoten.bild = {
    gezeichnet,
    einpassen() { this.gezeichnet = knoten.weite; },
    proben() { const vorher = this.gezeichnet; this.gezeichnet = knoten.weite; return () => (this.gezeichnet = vorher); },
  };
  schaubilder.push(knoten.bild);
  return knoten;
}

let breite = 1360;
let angehaengt = 0;
globalThis.document = {
  createElement: () => {
    const raster = new Knoten();
    raster.raster = true;
    Object.defineProperties(raster, { clientWidth: { get: () => breite }, breite: { get: () => breite } });
    return raster;
  },
};
const passen = () => Math.floor((breite - LUECKE) / (320 + LUECKE));
globalThis.getComputedStyle = () => ({
  gridTemplateColumns: Array(passen() + angehaengt).fill("320px").join(" "), columnGap: "16px", paddingLeft: "16px", paddingRight: "16px",
});
class Flaeche extends AnordnenMixin(class {}) {
  _zeitgeber(ruf, ms) { zeitgeber.push({ ruf, wann: uhr + ms }); }
}

/** Die Übersicht mit je einem Raster je Eintrag in `anlagen`; ein Eintrag nennt seine Karten `{ id, knoten, breite }`. */
function aufbau(anlagen, { anordnung = {}, laedt = false } = {}) {
  beobachter = []; bilder = []; zeitgeber = [];
  const f = new Flaeche();
  Object.assign(f, { _reiter: "uebersicht", _anordnung: { uebersicht: anordnung }, _aufbauAbbruch: new AbortController(), _stapelRaster: [], _befund: laedt ? undefined : {} });
  const raster = anlagen.map((karten, nr) => f._raster({ id: `a${nr}` }, karten, ""));
  f._stapelBeginnen();
  return { f, raster };
}
/** Spaltenzahl, Gesamthöhe und je Karte Spalte, Breite, Oberkante. */
function lage(raster) {
  if (!raster.klassen.has("gestapelt")) return { spalten: 0 };
  const zeilen = [...raster.werte["--stapel-zeilen"].matchAll(/minmax\(([\d.]+)px/g)].map((t) => Number(t[1]));
  const bis = (nr) => zeilen.slice(0, nr).reduce((a, b) => a + b, 0);
  return {
    spalten: Number(raster.werte["--stapel-spalten"]), hoehe: bis(zeilen.length),
    karten: raster.children.map((k) => { const [o, l, , r] = k.werte["--stapel-platz"].split(" / ").map(Number); return [l, r - l, bis(o - 1)]; }),
  };
}
const plaetze = (raster) => JSON.stringify(lage(raster).karten.map(([l, b]) => [l, b]).concat(lage(raster).spalten));

// Wiederholbarer Zufall für Karten einer erfundenen Anlage.
let saat = 7;
const zufall = () => (saat = (saat * 16807) % 2147483647) / 2147483647;
const karten = (anzahl, mehr = []) => [
  ...Array.from({ length: anzahl }, (_, nr) => ({ id: `k${nr}`, breite: nr ? 1 : 2, dehnt: !nr, knoten: new Knoten({ text: Math.round((60 + zufall() * 340) * 400) }) })),
  ...mehr,
];
const verlauf = (kopf = 50) => ({ id: "verlauf", breite: 2, knoten: new Knoten({ kopf, text: 380 * 700, zu: true }) });
const FAELLE = 60;
const BREITEN = [1040, 1360, 1700, 2560];

// Am Fenster ziehen: Am Ende steht, was ein Neuaufbau ergäbe, und dazwischen wird nicht in jedem Bild gerechnet.
ergebnis.ziehen = [[1300, 2560], [2560, 1300], [600, 1700]].map(([von, nach]) => {
  breite = von;
  const k = karten(8);
  const { f, raster } = aufbau([k]);
  let laeufe = 0;
  const setzen = f._stapelSetzen;
  f._stapelSetzen = function zaehlen(...a) { laeufe += 1; return setzen.apply(this, a); };
  for (let nr = 1; nr <= 40; nr += 1) { breite = Math.round(von + ((nach - von) * nr) / 40); bild(); }
  bild(30);
  const steht = lage(raster[0]);
  const frisch = lage(aufbau([k]).raster[0]);
  return { laeufe, steht: steht.spalten, moeglich: passen(), hoehe: steht.hoehe, frisch: frisch.hoehe };
});

// Beim Messen bleibt die Höhe des Rasters stehen und ist danach wieder frei.
breite = 1360;
ohneHalt = 0;
let a = aufbau([karten(8)]);
breite = 1700;
bild(3);
ergebnis.halt = { ohneHalt, danach: a.raster[0].style.minHeight || "" };

// Eine Karte wächst und schrumpft zurück: Gerechnet wird mit den Höhen von jetzt.
ergebnis.veraltet = 0;
ergebnis.nachLaden = 0;
ergebnis.zeile = 0;
for (let fall = 0; fall < FAELLE; fall += 1) {
  breite = BREITEN[fall % 4];
  const k = karten(7);
  mitBild(k[0].knoten, 400);
  a = aufbau([k]);
  bild(20);
  const erste = plaetze(a.raster[0]);
  const opfer = k[1 + (fall % 6)].knoten;
  const text = opfer.text;
  opfer.text = text * 6;
  bild(20);
  opfer.text = text;
  bild(20);
  const steht = lage(a.raster[0]);
  const neu = aufbau([k]).raster[0];
  if (steht.hoehe > lage(neu).hoehe + 160) ergebnis.veraltet += 1;
  if (plaetze(neu) !== erste) ergebnis.nachLaden += 1;
  // Eine Textzeile mehr stellt nichts um.
  const vorher = plaetze(neu);
  opfer.kopf += 20;
  bild(20);
  if (plaetze(neu) !== vorher) ergebnis.zeile += 1;
}

// „Alle“ getrennt: Beide Anlagen haben gleich viele Spalten.
ergebnis.ungleich = 0;
for (let fall = 0; fall < FAELLE; fall += 1) {
  breite = BREITEN[1 + (fall % 3)];
  const { raster } = aufbau([karten(8), karten(4)]);
  if (lage(raster[0]).spalten !== lage(raster[1]).spalten) ergebnis.ungleich += 1;
}

// Auf- und zuklappen: Weder die Karte selbst noch eine andere wechselt den Platz, auch wenn danach eine Karte wächst.
ergebnis.klappen = { selbst: 0, andere: 0, danach: 0 };
for (let fall = 0; fall < FAELLE; fall += 1) {
  breite = BREITEN[fall % 4];
  const k = karten(7, [verlauf()]);
  const { raster } = aufbau([k]);
  const stelle = fall % 2 ? 7 : 3;
  const karte = k[stelle].knoten;
  bild(20);
  const vorher = lage(raster[0]);
  const alt = plaetze(raster[0]);
  [0, 1].forEach(() => {
    karte.zu = !karte.zu;
    bild(20);
    if (JSON.stringify(lage(raster[0]).karten[stelle]) !== JSON.stringify(vorher.karten[stelle])) ergebnis.klappen.selbst += 1;
    if (plaetze(raster[0]) !== alt) ergebnis.klappen.andere += 1;
  });
  k[1].knoten.kopf += 20;
  bild(20);
  if (plaetze(raster[0]) !== alt) ergebnis.klappen.danach += 1;
}

// Eine Klappzeile in der Karte auf und zu: Auch dabei wechselt keine Karte den Platz.
ergebnis.klappzeile = 0;
for (let fall = 0; fall < FAELLE; fall += 1) {
  breite = BREITEN[fall % 4];
  const k = karten(7, [verlauf()]);
  const { raster } = aufbau([k]);
  const karte = k[3].knoten;
  bild(20);
  const alt = plaetze(raster[0]);
  [0, 1].forEach(() => {
    karte.innenOffen = !karte.innenOffen;
    karte.kopf += karte.innenOffen ? 400 : -400;
    bild(20);
    if (plaetze(raster[0]) !== alt) ergebnis.klappzeile += 1;
  });
}

// „Alle“ zusammen: Die gemeinsame Karte gilt als zugeklappt, wenn alle eingebetteten es sind.
const verschmolzen = (...zu) => {
  const huelle = new Knoten({ kopf: 90, text: 200 * 400, klassen: ["verschmolzen"] });
  zu.forEach((wert) => huelle.appendChild(new Knoten({ zu: wert, klassen: ["eingebettet"] })));
  return { id: "verlauf", breite: 1, knoten: huelle };
};
breite = 1360;
const letzte = (k) => { const l = lage(aufbau([k]).raster[0]); return l.karten.at(-1)[1] === l.spalten && l.karten.at(-1)[2] > Math.max(...l.karten.slice(0, -1).map((x) => x[2])); };
const text = [900, 200, 240, 180].map((t, nr) => ({ id: `k${nr}`, breite: 1, knoten: new Knoten({ text: t * 400 }) }));
ergebnis.gemeinsam = { zu: letzte([...text, verschmolzen(true, true)]), offen: letzte([...text, verschmolzen(true, false)]) };

// Eine Karte über drei Spalten hängt dem Raster eine an, obwohl nur zwei passen.
breite = 930;
angehaengt = 1;
ergebnis.breiteKarte = lage(aufbau([karten(5)], { anordnung: { breite: { "a0|k1": 3 } } }).raster[0]).spalten;
angehaengt = 0;

// Solange die Auswertung lädt, füllt sich „Im Blick“ noch: Danach steht dieselbe Lage wie nach einem Neuaufbau.
ergebnis.ladereihenfolge = 0;
for (let fall = 0; fall < FAELLE; fall += 1) {
  breite = BREITEN[fall % 4];
  const k = karten(7);
  const voll = k[2].knoten.text;
  k[2].knoten.text = 20 * 400;
  const { f, raster } = aufbau([k], { laedt: true });
  bild(20);
  f._befund = {};
  k[2].knoten.text = voll;
  bild(20);
  if (plaetze(raster[0]) !== plaetze(aufbau([k]).raster[0])) ergebnis.ladereihenfolge += 1;
}

console.log(JSON.stringify(ergebnis));
