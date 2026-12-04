/**
 * Reiter „Automatik“ mit mehreren Heizkreisen: Chips wählen einen Kreis, nur er steht darunter.
 *
 * Aufruf: `node automatik-kreiswahl.mjs <panel.js>`. Bereich, Protokoll und Einladung sind Attrappen;
 * geprüft wird, welche Karten der Reiter liefert und was die Wahl speichert.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const ANLAGE = { id: "anlage-1", name: "Testhaus" };
const kreis = (heizkreis, name, eingerichtet = true, extra = {}) => ({ heizkreis, name, anlage: "Testhaus", anlage_id: ANLAGE.id, eingerichtet, konfig: { aktiv: true, modus: "beobachten" }, ...extra });
const element = new klasse();
const gesendet = [];
element._hass = { states: {}, callWS: async (nachricht) => (gesendet.push(nachricht), {}) };
element._anlagen = () => [ANLAGE];
element._automatikHolen = () => {};
element._automatikUhrStellen = () => {};
element._anordnung = { einstellungen: {} };
element._zeichnen = () => {};
element._melden = () => {};
const knoten = (klasse) => {
  const k = document.createElement("div");
  k.className = klasse;
  return k;
};
element._automatikBereich = (k) => {
  const b = knoten("automatik-bereich");
  b.dataset.kreis = k.heizkreis;
  return b;
};
element._automatikProtokoll = () => knoten("karte");
element._automatikEinladung = (k) => {
  const e = knoten("karte automatik-einladungskarte");
  e.dataset.kreis = k.heizkreis;
  return e;
};

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const text = (k) => String((k && k.textContent) || "");
const ids = (karten) => karten.map((k) => k.id);

{
  element._automatik = { darf_aendern: true, heizkreise: [kreis("hk1", "Heizkreis Süd")] };
  const karten = element._automatikReiter(ANLAGE);
  pruefen(JSON.stringify(ids(karten)) === JSON.stringify(["automatik:hk1", "automatik-protokoll:hk1"]) && !karten[0].knoten.querySelector(".automatik-kreiswahl"), "Ein Heizkreis: keine Wahl, Karten wie bisher", ids(karten));
}

const DREI = [kreis("hk1", "Heizkreis Süd"), kreis("hk2", "Heizkreis Nord", true, { empfehlung: { begruendung: "x" }, konfig: { aktiv: true, modus: "empfehlen" } }), kreis("hk3", "Hebebühne", false)];
{
  element._automatik = { darf_aendern: true, heizkreise: DREI };
  const karten = element._automatikReiter(ANLAGE);
  pruefen(JSON.stringify(ids(karten)) === JSON.stringify(["automatik:hk1", "automatik-protokoll:hk1"]), "Drei Heizkreise: nur der erste Block steht da", ids(karten));
  const wahl = karten[0].knoten.querySelector(".automatik-kreiswahl");
  const chips = wahl ? wahl.querySelectorAll('[role="tab"]') : [];
  pruefen(chips.length === 3 && chips.map(text).join("|") === "Heizkreis Süd|Heizkreis Nord|Hebebühne" && karten[0].knoten.firstChild === wahl, "Drei Heizkreise: Chips oben im Block", chips.map(text));
  pruefen(chips[0].getAttribute("aria-selected") === "true" && chips[1].getAttribute("aria-selected") === "false", "Wahl: der gezeigte Kreis ist gewählt", chips.map((c) => c.getAttribute("aria-selected")));
  pruefen(chips[1].className.split(" ").includes("punkt") && !chips[0].className.split(" ").includes("punkt"), "Wahl: offene Empfehlung trägt einen Punkt", chips[1].className);
  chips[1].ausloesen("click", { detail: 1 });
  pruefen(JSON.stringify(element._einstellungen().heizkreis_wahl) === JSON.stringify({ [ANLAGE.id]: "hk2" }) && gesendet.at(-1).einstellungen.heizkreis_wahl[ANLAGE.id] === "hk2", "Wahl: Chip speichert je Nutzer und Anlage", element._einstellungen());
  const danach = element._automatikReiter(ANLAGE);
  pruefen(JSON.stringify(ids(danach)) === JSON.stringify(["automatik:hk2", "automatik-protokoll:hk2"]), "Wahl: danach steht der gewählte Block da", ids(danach));
}

{
  element._anordnung = { einstellungen: { heizkreis_wahl: { [ANLAGE.id]: "hk3" } } };
  const karten = element._automatikReiter(ANLAGE);
  const huelle = karten[0].knoten;
  pruefen(karten.length === 1 && huelle.className === "automatik-bereich" && huelle.firstChild.className.includes("automatik-kreiswahl") && huelle.children[1].dataset.kreis === "hk3", "Wahl: ein nicht eingerichteter Kreis zeigt die Einladung unter den Chips", ids(karten));
  element._anordnung = { einstellungen: { heizkreis_wahl: { [ANLAGE.id]: "weg" } } };
  pruefen(element._automatikReiter(ANLAGE)[0].id === "automatik:hk1", "Wahl: ein verschwundener Kreis fällt auf den ersten zurück", null);
}

{
  // Chips steuern den Block darunter wie Reiter ihre Fläche.
  element._anordnung = { einstellungen: {} };
  element._automatik = { darf_aendern: true, heizkreise: DREI };
  const huelle = element._automatikReiter(ANLAGE)[0].knoten;
  const chips = huelle.querySelector(".automatik-kreiswahl").querySelectorAll('[role="tab"]');
  pruefen(huelle.getAttribute("role") === "tabpanel" && huelle.id && chips.every((c) => c.getAttribute("aria-controls") === huelle.id) && huelle.getAttribute("aria-labelledby") === chips[0].id && new Set(chips.map((c) => c.id)).size === 3, "Wahl: Chips steuern den Block als tabpanel", { id: huelle.id, von: huelle.getAttribute("aria-labelledby"), chips: chips.map((c) => [c.id, c.getAttribute("aria-controls")]) });
}

// Unter „Alle“: zwei Anlagen, deren Kreise gleich heißen.
const HAUS_A = { id: "haus-a", name: "Haus A" };
const HAUS_B = { id: "haus-b", name: "Haus B", sprache: "nl", texte: { "Heizkreis": "Verwarmingscircuit", "Heizkreis wählen": "Verwarmingscircuit kiezen", "Empfehlung offen": "Aanbeveling open" } };
const imHaus = (haus, heizkreis, extra = {}) => ({ ...kreis(heizkreis, "Heizkreis"), anlage: haus.name, anlage_id: haus.id, ...extra });
{
  element._anlagen = () => [HAUS_A, { ...HAUS_B, sprache: undefined, texte: undefined }];
  element._automatik = { darf_aendern: true, heizkreise: [imHaus(HAUS_A, "a-hk"), imHaus(HAUS_B, "b-hk")] };
  element._anordnung = { einstellungen: {} };
  let wahl = element._automatikReiter(null)[0].knoten.querySelector(".automatik-kreiswahl");
  let chips = wahl.querySelectorAll('[role="tab"]');
  pruefen(chips.map(text).join("|") === "Haus A · Heizkreis|Haus B · Heizkreis" && chips[0].id !== chips[1].id, "Alle: gleich benannte Kreise tragen ihre Anlage und eigene Kennungen", chips.map((c) => [text(c), c.id]));
  chips[1].ausloesen("click", { detail: 1 });
  const danach = element._automatikReiter(null);
  wahl = danach[0].knoten.querySelector(".automatik-kreiswahl");
  chips = wahl.querySelectorAll('[role="tab"]');
  pruefen(JSON.stringify(element._einstellungen().heizkreis_wahl) === JSON.stringify({ "*alle": "b-hk" }) && danach[0].id === "automatik:b-hk" && chips[1].getAttribute("aria-selected") === "true", "Alle: der gleich benannte Kreis der zweiten Anlage lässt sich wählen", { wahl: element._einstellungen().heizkreis_wahl, id: danach[0].id });
}

{
  // Die Leiste spricht die Sprache des Panels, jeder Name die seiner Anlage.
  element._anlagen = () => [HAUS_A, HAUS_B];
  element._automatik = { darf_aendern: true, heizkreise: [imHaus(HAUS_A, "a-hk"), imHaus(HAUS_B, "b-hk", { empfehlung: { begruendung: "x" }, konfig: { aktiv: true, modus: "empfehlen" } })] };
  element._anordnung = { einstellungen: { heizkreis_wahl: { "*alle": "b-hk" } } };
  const huelle = element._automatikReiter(null)[0].knoten;
  const wahl = huelle.querySelector(".automatik-kreiswahl");
  const chips = wahl.querySelectorAll('[role="tab"]');
  pruefen(wahl.getAttribute("aria-label") === "Heizkreis wählen" && wahl.getAttribute("lang") === element._panelSprache() && chips[1].title === "Empfehlung offen", "Sprache: die Leiste spricht die Sprache des Panels", { label: wahl.getAttribute("aria-label"), lang: wahl.getAttribute("lang"), titel: chips[1].title });
  pruefen(text(chips[0]) === "Haus A · Heizkreis" && text(chips[1]) === "Haus B · Verwarmingscircuit" && chips[1].getAttribute("lang") === "nl", "Sprache: jeder Chip nennt den Kreis in der Sprache seiner Anlage", chips.map(text));
  element._anlagen = () => [ANLAGE];
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
