/**
 * Karte „Im Blick“ in der Anordnung: Taste „+“, Auswahl aller Kennwerte, Entfernen, Ziehen.
 *
 * Aufruf: `node imblick-bearbeiten.mjs <panel.js>`. Die Karte wird direkt gebaut; ein Neuaufbau der
 * Seite ist hier ein neuer Aufruf von `_imBlick`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const ANLAGE = { id: "anlage-1", name: "Testhaus" };
const befund = (art, status, wert, einheit = "") => ({ art, status, wert, einheit, stufe: "belastbar", angaben: {}, grund: null, vergleich: {} });
const STAND = {
  lage: { seit: "2026-08-01" },
  abschnitte: [
    { art: "heizkreis", kennung: "hk", titel: "Heizkreis Süd", befunde: [befund("vorlauf", "unauffaellig", 3.5, "%"), befund("raeume", "hinweis", 54, "%")] },
    { art: "kessel", kennung: "/1/60/0", titel: "Testhaus", befunde: [befund("laufzeit", "unauffaellig", 2.4, "h")] },
  ],
};

const element = new klasse();
const gesendet = [];
element._hass = { states: {}, callWS: async (nachricht) => (gesendet.push(nachricht), {}) };
element._anlagen = () => [ANLAGE];
element._befund = { [ANLAGE.id]: STAND };
element._befundZeit = Date.now();
element._anordnung = { einstellungen: { im_blick: { [ANLAGE.id]: ["hk|raeume", "/1/60/0|laufzeit"] } } };
element._zeichnen = () => {};
element._melden = () => {};

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const text = (knoten) => String((knoten && knoten.textContent) || "");
const namen = (karte) => karte.querySelectorAll(".befund-kachelname").map(text);
const eigene = () => element._einstellungen().im_blick[ANLAGE.id];
const wurzel = element.shadowRoot;

{
  element._anordnen = false;
  const karte = element._imBlick(ANLAGE);
  pruefen(!karte.querySelector(".befund-plus") && !karte.querySelector(".schiebeleiste"), "Ohne Bearbeiten: kein „+“, kein Entfernen", null);
  pruefen(JSON.stringify(namen(karte)) === JSON.stringify(["Räume am Ziel", "Brennerläufe"]), "Ohne Bearbeiten: Kacheln wie bisher", namen(karte));
  pruefen(!karte.querySelectorAll(".befund-kachel").some((k) => k.className.split(" ").includes("plus")), "Ohne Bearbeiten: keine leere Kachel", null);
}

element._anordnen = true;
{
  // Vor dem Laden ist die Vorgabe leer; der erste Tipp speicherte sie sonst als eigene Wahl.
  const { _befund: geladen, _anordnung: eigen } = element;
  element._befund = undefined;
  const plus = () => element._imBlick(ANLAGE).querySelector(".befund-plus");
  pruefen(!plus().hidden, "Vor dem Laden: mit eigener Wahl bleibt „+ Wert“ da", null);
  element._anordnung = { einstellungen: {} };
  pruefen(plus().hidden, "Vor dem Laden: ohne eigene Wahl kein „+ Wert“", null);
  element._befund = geladen;
  pruefen(!plus().hidden, "Nach dem Laden: „+ Wert“ ist wieder da", null);
  element._anordnung = eigen;
}

element._anordnen = true;
{
  // Am Ende der Reihe steht beim Bearbeiten eine leere Kachel; ein Tipp öffnet die Auswahl.
  const kacheln = element._imBlick(ANLAGE).querySelector(".befund-kacheln").children;
  const letzte = kacheln[kacheln.length - 1];
  pruefen(letzte.className.split(" ").includes("plus") && text(letzte).includes("Wert hinzufügen"), "Bearbeiten: leere Kachel am Ende der Reihe", letzte.className);
  letzte.ausloesen("click");
  const auswahl = wurzel.querySelector(".imblick-auswahl");
  pruefen(auswahl, "Leere Kachel öffnet die Auswahl", null);
  auswahl.querySelectorAll(".dialog-taste").at(-1).ausloesen("click");
}

element._anordnen = true;
{
  const karte = element._imBlick(ANLAGE);
  const plus = karte.querySelector(".kartenkopf").querySelector(".befund-plus");
  pruefen(plus && plus.getAttribute("aria-label") === "Wert hinzufügen: Im Blick", "Bearbeiten: „+“ im Kopf der Karte", plus && plus.getAttribute("aria-label"));
  pruefen(text(plus).trim() === "+ Wert", "Bearbeiten: „+“ trägt die Beschriftung „Wert“", text(plus));
  const weg = karte.querySelectorAll(".reiter-griff").filter((taste) => taste.title === "Entfernen");
  pruefen(weg.length === 2, "Bearbeiten: jede Kachel hat Entfernen", weg.length);

  // Wie am Reiter: ein Rahmen um Kachel und Leiste; die Leiste trägt Pfeile, Trenner und Entfernen.
  const eintraege = karte.querySelectorAll(".befund-imblick-eintrag");
  const klassen = (knoten) => String((knoten && knoten.className) || "").split(" ");
  const aufbau = eintraege.map((e) => e.children.map((kind) => klassen(kind)[0]).filter((k) => k !== "marke-dazu"));
  pruefen(eintraege.length === 2 && eintraege.every((e) => klassen(e).includes("schieberahmen")) && aufbau.every((a) => JSON.stringify(a) === '["befund-kachel","schiebeleiste"]'), "Bearbeiten: ein Rahmen umschließt Kachel und Leiste", aufbau);
  const leiste = eintraege[0].querySelector(".schiebeleiste").children.map((kind) => `${kind.className}:${kind.title || ""}`);
  pruefen(JSON.stringify(leiste) === JSON.stringify(["reiter-griff:Nach vorn", "reiter-griff:Nach hinten", "trenner:", "reiter-griff:Entfernen"]), "Bearbeiten: Leiste wie am Reiter mit Pfeilen, Trenner und Entfernen", leiste);

  plus.ausloesen("click");
  const auswahl = wurzel.querySelector(".imblick-auswahl");
  pruefen(auswahl, "„+“ öffnet die Auswahl", null);
  const gruppen = auswahl.querySelectorAll(".imblick-gruppe").map(text);
  pruefen(JSON.stringify(gruppen) === JSON.stringify(["Passt zu dieser Karte", "Weitere Werte2"]), "Auswahl: Passendes oben, Weiteres darunter", gruppen);
  pruefen(text(auswahl.querySelector(".befund-ort")) === "Testhaus", "Auswahl: nennt die Anlage", text(auswahl.querySelector(".befund-ort")));
  const zeilen = () => auswahl.querySelectorAll(".imblick-zeile");
  const zeile = (name) => zeilen().find((z) => text(z.querySelector(".imblick-name").firstChild) === name);
  pruefen(zeilen().length === 3, "Auswahl: jeder Kennwert der Anlage", zeilen().length);
  pruefen(text(zeile("Vorlauf unter Soll").querySelector(".imblick-wert")) === "3,5\u202f%", "Auswahl: mit aktuellem Wert", text(zeile("Vorlauf unter Soll")));
  pruefen(zeile("Räume am Ziel").getAttribute("aria-pressed") === "true" && zeile("Vorlauf unter Soll").getAttribute("aria-pressed") === "false", "Auswahl: Häkchen an den angehefteten", null);

  zeile("Vorlauf unter Soll").ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["hk|raeume", "/1/60/0|laufzeit", "hk|vorlauf"]), "Antippen heftet an", eigene());
  pruefen(gesendet.at(-1).type === "heatnexus/anordnung/einstellungen", "Antippen speichert", gesendet.at(-1));
  pruefen(zeile("Vorlauf unter Soll").getAttribute("aria-pressed") === "true", "Antippen setzt das Häkchen", null);
  zeile("Räume am Ziel").ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["/1/60/0|laufzeit", "hk|vorlauf"]) && zeile("Räume am Ziel").getAttribute("aria-pressed") === "false", "Erneutes Antippen heftet ab", eigene());
  const standard = auswahl.querySelector(".wahl-standard");
  pruefen(standard && text(standard) === "Standard wiederherstellen" && standard.disabled === false, "Auswahl: „Standard wiederherstellen“ bei eigener Wahl", text(standard));
  standard.ausloesen("click");
  pruefen(eigene() === undefined && standard.disabled === true && JSON.stringify(gesendet.at(-1).einstellungen) === '{"im_blick":{}}', "„Standard wiederherstellen“ verwirft die eigene Wahl", gesendet.at(-1));
  element._anordnung = { einstellungen: { im_blick: { [ANLAGE.id]: ["/1/60/0|laufzeit", "hk|vorlauf"] } } };
  auswahl.querySelectorAll(".dialog-taste").at(-1).ausloesen("click");
  pruefen(!wurzel.querySelector(".imblick-auswahl"), "Schließen schließt die Auswahl", null);
}

{
  const karte = element._imBlick(ANLAGE);
  const eintraege = karte.querySelectorAll(".befund-imblick-eintrag");
  pruefen(eintraege.every((e) => e.draggable === true), "Bearbeiten: Kacheln lassen sich ziehen", eintraege.map((e) => e.draggable));
  // Ziehen: die zweite Kachel vor die erste.
  let angehalten = false;
  const daten = { setData() {}, effectAllowed: "" };
  eintraege[1].ausloesen("dragstart", { stopPropagation: () => (angehalten = true), dataTransfer: daten });
  pruefen(angehalten, "Ziehen: die Karte darum zieht nicht mit", null);
  eintraege[0].getBoundingClientRect = () => ({ left: 0, width: 100 });
  eintraege[0].ausloesen("dragover", { clientX: 10, dataTransfer: daten });
  eintraege[0].ausloesen("drop", {});
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["hk|vorlauf", "/1/60/0|laufzeit"]), "Ziehen ordnet die Kacheln", eigene());

  // Tastatur: die Pfeiltasten schieben die Kachel mit dem Fokus um einen Platz.
  const kachel = (stelle) => element._imBlick(ANLAGE).querySelectorAll(".befund-imblick-eintrag")[stelle].querySelector(".befund-kachel");
  pruefen(kachel(0).getAttribute("aria-keyshortcuts") === "ArrowLeft ArrowRight", "Tastatur: die Kachel nennt die Pfeiltasten", kachel(0).getAttribute("aria-keyshortcuts"));
  let abgefangen = false;
  kachel(0).ausloesen("keydown", { key: "ArrowRight", preventDefault: () => (abgefangen = true) });
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["/1/60/0|laufzeit", "hk|vorlauf"]) && abgefangen, "Tastatur: Pfeil nach rechts schiebt nach hinten", eigene());
  pruefen(element._tastaturFokus === '.befund-imblick-eintrag [data-kennwert="hk|vorlauf"]', "Tastatur: der Fokus bleibt an der Kachel", element._tastaturFokus);
  const vorher = gesendet.length;
  kachel(0).ausloesen("keydown", { key: "ArrowLeft" });
  pruefen(gesendet.length === vorher && eigene()[0] === "/1/60/0|laufzeit", "Tastatur: am Rand bleibt alles, wie es ist", eigene());
  kachel(1).ausloesen("keydown", { key: "ArrowLeft" });
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["hk|vorlauf", "/1/60/0|laufzeit"]), "Tastatur: Pfeil nach links schiebt nach vorn", eigene());

  // Tasten ohne Maus und ohne Ziehen: „Nach vorn“ und „Nach hinten“ wie am Griff der Karten.
  const schieben = (stelle) => element._imBlick(ANLAGE).querySelectorAll(".befund-imblick-eintrag")[stelle].querySelector(".schiebeleiste").querySelectorAll("button");
  const [vorn0, hinten0, weg0] = schieben(0);
  pruefen(vorn0.title === "Nach vorn" && hinten0.title === "Nach hinten", "Tasten: Nach vorn und Nach hinten an jeder Kachel", [vorn0.getAttribute("aria-label"), hinten0.getAttribute("aria-label")]);
  const [vorn1, hinten1, weg1] = schieben(1);
  pruefen(vorn0.disabled === true && hinten1.disabled === true && hinten0.disabled === false && vorn1.disabled === false, "Tasten: am Rand gesperrt", [vorn0.disabled, hinten0.disabled, vorn1.disabled, hinten1.disabled]);
  pruefen(weg0.disabled === false && weg1.disabled === false, "Tasten: Entfernen ist am Rand nicht gesperrt", [weg0.disabled, weg1.disabled]);
  hinten0.ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["/1/60/0|laufzeit", "hk|vorlauf"]), "Tasten: Nach hinten tauscht mit der Nachbarin", eigene());
  pruefen(element._tastaturFokus === '[data-schieben="hk|vorlauf|-1"]', "Tasten: am Rand geht der Fokus an die andere Taste", element._tastaturFokus);
  schieben(1)[0].ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["hk|vorlauf", "/1/60/0|laufzeit"]), "Tasten: Nach vorn tauscht zurück", eigene());
  pruefen(element._tastaturFokus === '[data-schieben="hk|vorlauf|1"]', "Tasten: der Fokus bleibt an der Kachel", element._tastaturFokus);

  schieben(0)[2].ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["/1/60/0|laufzeit"]), "Entfernen heftet ab", eigene());
  pruefen(!wurzel.querySelector(".befund-fenster"), "Entfernen öffnet kein Fenster", null);
}

{
  element._anordnung = { einstellungen: { im_blick: { [ANLAGE.id]: [] } } };
  const karte = element._imBlick(ANLAGE);
  const leer = karte.querySelector(".befund-ohne");
  pruefen(leer && leer.querySelector(".befund-plus") && karte.querySelector(".kartenkopf").querySelector(".befund-plus").hidden === true, "Leer: nur das „+“ mit Hinweis", text(leer));
  pruefen(text(leer).includes("Kennwerte aus Auswertung und Wartung hier anheften."), "Leer: kurzer Hinweis", text(leer));
  element._anordnen = false;
  const ohne = element._imBlick(ANLAGE);
  pruefen(text(ohne.querySelector(".befund-ohne")).startsWith("Noch nichts gewählt."), "Leer ohne Bearbeiten: wie bisher", text(ohne));
  element._anordnung = { einstellungen: { im_blick: { [ANLAGE.id]: ["fehlt|art"] } } };
  pruefen(element._imBlick(ANLAGE).hidden === true, "Gewählte Kachel ohne Werte: Die Karte bleibt weg", null);
  pruefen(element._tastenZustand("button", { state: "unavailable" }) === "", "Taste ohne Verbindung: kein „noch nie ausgelöst“", null);
  pruefen(element._tastenZustand("button", { state: "unknown" }) !== "", "Taste, die nie lief: „noch nie ausgelöst“", null);
}

{
  // Volle Liste: Anheften ändert nichts und sagt, warum.
  const voll = Array.from({ length: 24 }, (_, nr) => `teil${nr}|art`);
  element._anordnung = { einstellungen: { im_blick: { [ANLAGE.id]: voll } } };
  const gemeldet = [];
  element._melden = (meldung) => gemeldet.push(meldung);
  const stelle = element._imBlickStellen(ANLAGE).find((s) => element._befundKennung(s) === "hk|vorlauf");
  element._imBlickUmschalten(stelle, { melden: false });
  pruefen(JSON.stringify(eigene()) === JSON.stringify(voll), "Volle Liste: nichts fällt heraus", eigene());
  pruefen(gemeldet[0] === "„Im Blick“ zeigt höchstens 24 Kennwerte. Erst einen entfernen, dann anheften.", "Volle Liste: Meldung nennt die Grenze", gemeldet);
}

{
  // Kachel mit Spur und ein gespeicherter Kennwert ohne Kachel: Pfeile schieben nur zwischen sichtbaren.
  element._befund = {
    [ANLAGE.id]: {
      ...STAND,
      abschnitte: [{ art: "kessel", kennung: "k", titel: "Kessel", befunde: [befund("heizgrenze", "unauffaellig", 14.5, "°C"), befund("laufzeit", "unauffaellig", 2.4, "h")] }],
    },
  };
  element._anordnung = { einstellungen: { im_blick: { [ANLAGE.id]: ["k|heizgrenze", "weg|art", "k|laufzeit"] } } };
  element._anordnen = false;
  const ansicht = element._imBlick(ANLAGE).querySelector('[data-kennwert="k|heizgrenze"]');
  pruefen(ansicht.querySelector(".zp-spur") && ansicht.hoererZahl("keydown") === 1, "Ohne Bearbeiten: die Pfeile laufen über die Spur", ansicht.hoererZahl("keydown"));
  element._anordnen = true;
  const kachel = element._imBlick(ANLAGE).querySelector('[data-kennwert="k|heizgrenze"]');
  pruefen(kachel.hoererZahl("keydown") === 1, "Bearbeiten: die Spur nimmt keine Pfeile an", kachel.hoererZahl("keydown"));
  kachel.ausloesen("keydown", { key: "ArrowRight" });
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["weg|art", "k|laufzeit", "k|heizgrenze"]), "Tastatur: ein Druck tauscht mit der nächsten sichtbaren Kachel", eigene());
}

{
  // Gruppen der Auswertung ausblenden: je Nutzer, ohne Zählung im Kopf und ohne Platz in der Vorgabe für „Im Blick“.
  element._befund = { [ANLAGE.id]: STAND };
  const HK = `${ANLAGE.id}|heizkreis|hk`;
  const KESSEL = `${ANLAGE.id}|kessel|`;
  const karte = () => element._befundReiter(ANLAGE)[0].knoten;
  const gruppen = (k) => k.querySelectorAll(".befund-gruppe");
  const kopfzahl = (k) => text(k.querySelector(".befund-kopfzahl"));
  element._anordnen = false;
  element._anordnung = { einstellungen: {} };
  pruefen(kopfzahl(karte()) === "1 Hinweis" && gruppen(karte()).length === 2, "Gruppen: ohne Wahl alle sichtbar", kopfzahl(karte()));
  const vorgabe = () => element._imBlickKennungen(ANLAGE.id, element._imBlickStellen(ANLAGE));
  pruefen(vorgabe().includes("hk|raeume"), "Gruppen: Vorgabe nimmt den Hinweis", vorgabe());

  element._anordnung = { einstellungen: { gruppen_versteckt: [HK] } };
  pruefen(gruppen(karte()).length === 1 && kopfzahl(karte()) === "", "Gruppen: ausgeblendete fehlt und zählt nicht", kopfzahl(karte()));
  pruefen(!vorgabe().includes("hk|raeume"), "Gruppen: Vorgabe für Im Blick ohne ausgeblendete Gruppe", vorgabe());

  element._anordnen = true;
  const bearbeitet = karte();
  const felder = gruppen(bearbeitet);
  const blass = felder.filter((f) => f.className.split(" ").includes("versteckt"));
  pruefen(felder.length === 2 && blass.length === 1 && text(blass[0]).includes("ausgeblendet"), "Gruppen: beim Bearbeiten blass mit Hinweis", felder.map((f) => f.className));
  const augen = bearbeitet.querySelectorAll(".befund-gruppenauge");
  pruefen(augen.length === 2 && augen[0].getAttribute("aria-label").startsWith("Gruppe einblenden"), "Gruppen: Auge im Rahmen nennt die Wirkung", augen.map((a) => a.getAttribute("aria-label")));
  augen[1].ausloesen("click");
  const gespeichert = element._einstellungen().gruppen_versteckt;
  pruefen(JSON.stringify(gespeichert) === JSON.stringify([HK, KESSEL]) && gesendet.at(-1).einstellungen.gruppen_versteckt.length === 2, "Gruppen: Auge blendet aus und speichert", gespeichert);
  pruefen(element._tastaturFokus === `[data-gruppe="${KESSEL}"]`, "Gruppen: der Fokus bleibt am Auge", element._tastaturFokus);
  element._anordnen = false;
  pruefen(text(karte()).includes("Alle Gruppen sind ausgeblendet."), "Gruppen: alle ausgeblendet nennt den Weg zurück", text(karte()));
  await element._zuruecksetzen("befund");
  pruefen(!element._einstellungen().gruppen_versteckt && gruppen(karte()).length === 2, "Gruppen: Reiter zurücksetzen blendet sie wieder ein", element._einstellungen());
}

{
  // Ein ausgeblendeter Heizkreis zählt nicht mehr zu „Alle Heizkreise“.
  const kreis = (kennung) => ({ art: "heizkreis", kennung, titel: `Heizkreis ${kennung}`, befunde: [befund("vorlauf", "unauffaellig", 3.5, "%"), befund("raeume", "unauffaellig", null, "%")] });
  element._befund = { [ANLAGE.id]: { ...STAND, abschnitte: [kreis("a"), kreis("b")] } };
  element._anordnen = false;
  const karte = () => element._befundReiter(ANLAGE)[0].knoten;
  element._anordnung = { einstellungen: {} };
  pruefen(text(karte()).includes("Alle Heizkreise"), "Gruppen: gemeinsame Lücke steht unter „Alle Heizkreise“", text(karte()));
  element._anordnung = { einstellungen: { gruppen_versteckt: [`${ANLAGE.id}|heizkreis|b`] } };
  const rest = karte();
  pruefen(!text(rest).includes("Alle Heizkreise") && rest.querySelectorAll(".befund-gruppe").length === 2, "Gruppen: ausgeblendeter Heizkreis fehlt auch in „Alle Heizkreise“", text(rest));
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
