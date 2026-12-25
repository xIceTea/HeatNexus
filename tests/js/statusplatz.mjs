/** Reine Logik `statusplatz.js`: wann eine Zeile den Systemstatus verlässt und was die Wahl festhält. */

import { pathToFileURL } from "node:url";

const { andererPlatz, kachelZurZeile, pflegeDerZeilen, statusAuswahl, wahlUmschalten } = await import(pathToFileURL(process.argv[2]).href);

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const gleich = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const kachel = (geraet, art, mehr = {}) => ({ kennung: `${geraet}|${art}`, geraet, art, leer: false, verborgen: false, entitaeten: [], ...mehr });
const KENNWERTE = [kachel("k1", "pflege_reinigung"), kachel("k2", "pflege_reinigung"), kachel("k1", "brennstoff"), kachel("wp", "starts", { entitaeten: ["sensor.starts"] })];
const QUELLEN = new Map([
  ["sensor.rest1", { geraet: "k1", adresse: "20/61" }],
  ["sensor.rest2", { geraet: "k2", adresse: "20/61" }],
  ["sensor.asche1", { geraet: "k1", adresse: "39/91" }],
  ["sensor.lager", { geraet: "k1", adresse: "43/78" }],
]);
const lage = (mehr = {}) => ({
  aussen: "sensor.aussen", zaehler: new Set(["sensor.zaehler"]), quellen: QUELLEN, kennwerte: KENNWERTE, blick: new Set(KENNWERTE.map((k) => k.kennung)), ...mehr,
});
const zeile = (entity, rolle) => ({ entity, rolle });
const ort = (z, l = lage()) => (andererPlatz(z, l) || {}).ort || null;

pruefen(ort(zeile("sensor.x")) === null && ort(zeile("sensor.x", "zustand")) === null, "Ohne Rolle und als Zustand bleibt die Zeile", null);
pruefen(ort(zeile("sensor.x", "neu")) === null, "Eine unbekannte Rolle bleibt", null);
pruefen(ort(zeile("sensor.aussen", "aussen")) === "kopf" && ort(zeile("sensor.aussen2", "aussen")) === null, "Außen: nur die Entität der Kopfzeile geht", null);
pruefen(ort(zeile("sensor.zaehler", "zaehler")) === "wartung" && ort(zeile("sensor.zaehler", "zaehler"), lage({ zaehler: new Set() })) === null, "Zähler: nur mit sichtbaren Zählerständen", null);
pruefen(ort(zeile("number.zusatzkessel_stunden", "zaehler")) === null, "Zusatzkessel: Betriebsstunden als Zahlenfeld stehen nicht unter Zählerständen und bleiben", null);
pruefen(ort(zeile("sensor.rest1", "pflege")) === "fenster" && ort(zeile("sensor.rest1", "pflege"), lage({ blick: new Set(["k2|pflege_reinigung"]) })) === null, "Pflege: nur mit der Kachel in „Im Blick“", null);
pruefen(kachelZurZeile(zeile("sensor.rest2", "pflege"), QUELLEN.get("sensor.rest2"), KENNWERTE).kennung === "k2|pflege_reinigung", "Kaskade: jede Zeile findet die Kachel ihres Kessels", null);
pruefen(ort(zeile("sensor.asche1", "pflege")) === null, "Pflege: eine Kachel für eine andere Arbeit zählt nicht", null);
pruefen(ort(zeile("sensor.lager", "vorrat")) === "fenster", "Vorrat: mit bekanntem Bestand in der Kachel", null);
const leer = KENNWERTE.map((k) => ({ ...k, leer: true }));
pruefen(ort(zeile("sensor.lager", "vorrat"), lage({ kennwerte: leer })) === null && ort(zeile("sensor.rest1", "pflege"), lage({ kennwerte: leer })) === null, "Eine Kachel ohne Ergebnis ersetzt keine Zeile", null);
pruefen(ort(zeile("sensor.starts", "grenze")) === "blick" && ort(zeile("sensor.andere", "grenze")) === null, "Grenze: nur dieselbe Entität", null);
pruefen(ort(zeile("sensor.unbekannt", "pflege")) === null, "Ohne Gerät in der Wartung bleibt die Pflege stehen", null);

const pflege = ["sensor.rest1", "sensor.rest2", "sensor.asche1"].map((e) => zeile(e, "pflege"));
pruefen(gleich(pflegeDerZeilen(pflege, QUELLEN, KENNWERTE), ["k1|pflege_reinigung", "k2|pflege_reinigung"]), "„Im Blick“ ab Werk: die Pflege je Kessel", null);
pruefen(gleich(pflegeDerZeilen(pflege, QUELLEN, KENNWERTE.map((k) => ({ ...k, verborgen: true }))), []), "„Im Blick“ ab Werk: keine ausgeblendete Pflege", null);

const ZEILEN = [
  { kennung: "a", standard: true, verlegt: false },
  { kennung: "b", standard: true, verlegt: false },
  { kennung: "z", standard: false, verlegt: true },
  { kennung: "bild", standard: false, verlegt: false },
];
const stand = (liste, bestand = false) => {
  const s = statusAuswahl(ZEILEN, liste, bestand);
  return [[...s.gezeigt], [...s.hinzugefuegt], s.entfernt];
};
pruefen(gleich(stand(undefined), [["a", "b"], [], []]), "Ohne Wahl gilt der Standard", stand(undefined));
pruefen(gleich(stand(undefined, true), [["a", "b", "z"], ["z"], []]), "Bestand: alle Zeilen, die verlegte als hinzugefügt", stand(undefined, true));
pruefen(gleich(stand([], true), [["a", "b"], [], []]), "Bestand: eine leere Wahl ist der neue Standard", stand([], true));
const ohneA = wahlUmschalten(ZEILEN, undefined, false, "a");
pruefen(gleich(stand(ohneA), [["b"], [], ["a"]]), "Entfernen: steht unter Entfernt", ohneA);
pruefen(gleich(wahlUmschalten(ZEILEN, ohneA, false, "a"), []), "Zurückholen: keine Abweichung bleibt", null);
const mitBild = wahlUmschalten(ZEILEN, ohneA, false, "bild");
pruefen(gleich(stand(mitBild), [["b", "bild"], ["bild"], ["a"]]), "Hinzufügen: ein Wert aus dem Schaubild erscheint doppelt", mitBild);
const bestandOhneA = wahlUmschalten(ZEILEN, undefined, true, "a");
pruefen(gleich(stand(bestandOhneA, true), [["b", "z"], ["z"], ["a"]]), "Bestand: der erste Griff behält die übrigen Zeilen", bestandOhneA);
const neueZeile = statusAuswahl([...ZEILEN, { kennung: "neu", standard: true }], ohneA);
pruefen(neueZeile.gezeigt.has("neu"), "Ein neues Anlagenteil erscheint trotz eigener Wahl", null);
pruefen(!statusAuswahl(ZEILEN.map((z) => (z.kennung === "z" ? { ...z, standard: true, verlegt: false } : z)), ["z"]).hinzugefuegt.size, "Hinzugefügt entfällt, wenn der Wert ab Werk zurückkehrt", null);

process.stdout.write(JSON.stringify({ faelle }));
