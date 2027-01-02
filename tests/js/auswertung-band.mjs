/**
 * Auswertung: breite Kacheln in der Anordnung und das Band mit den Hinweisen oben in der Karte.
 *
 * Aufruf: `node auswertung-band.mjs <panel.js>`. Die Karte wird direkt gebaut; ein Neuaufbau ist ein neuer Aufruf.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
const attrappe = browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const ANLAGE = { id: "anlage-1", name: "Testhaus" };
const befund = (art, status, wert, einheit = "", angaben = {}, stufe = "belastbar") => ({ art, status, wert, einheit, stufe, angaben, grund: null, vergleich: {} });
const TAGE = [["2026-08-01", 2], ["2026-08-02", 3], ["2026-12-02", 1]];
const STAND = {
  lage: { seit: "2026-08-01" },
  abschnitte: [
    {
      art: "heizkreis",
      kennung: "hk",
      titel: "Heizkreis Süd",
      befunde: [befund("vorlauf", "hinweis", 12, "%", { je_tag: TAGE }, "vorlaeufig"), befund("raeume", "hinweis", 54, "%", { anlass: { art: "warm", anteil: 41 } }), befund("naechte", "unauffaellig", 0.2, "K")],
    },
    { art: "kessel", kennung: "/1/60/0", titel: "Testhaus", befunde: [befund("laufzeit", "hinweis", 2.4, "h", { je_tag: TAGE }), befund("starts", "unauffaellig", 4, "%")] },
  ],
};

const element = new klasse();
const gesendet = [];
element._hass = { states: {}, callWS: async (nachricht) => (gesendet.push(nachricht), {}) };
element._anlagen = () => [ANLAGE];
element._befund = { [ANLAGE.id]: STAND };
element._befundZeit = Date.now();
element._anordnung = { einstellungen: {} };
element._zeichnen = () => {};
element._melden = () => {};

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const text = (knoten) => String((knoten && knoten.textContent) || "");
const klassen = (knoten) => String(knoten.className || "").split(" ");
const karte = () => element._befundReiter(ANLAGE)[0].knoten;
const kachel = (k, art) => k.querySelectorAll(".befund-kachel").find((x) => x.dataset.kennwert.endsWith(`|${art}`));
const LAUFZEIT = `${ANLAGE.id}|/1/60/0|laufzeit`;
const wurzel = (knoten) => knoten.getRootNode().activeElement;

{
  // Breite Kacheln: je Nutzer gemerkt, breit mit Zeitraum unter der Spur.
  element._anordnen = false;
  const k = karte();
  pruefen(!k.querySelector(".befund-breite") && !k.querySelector(".befund-allebreit"), "Breite: ohne Bearbeiten keine Tasten", null);
  pruefen(!klassen(kachel(k, "vorlauf")).includes("breit") && !kachel(k, "vorlauf").querySelector(".befund-achse"), "Breite: schmal ohne Zeitraum", null);
  pruefen(klassen(kachel(k, "laufzeit")).includes("breit"), "Breite: „Brennerläufe“ ist ab Werk breit", klassen(kachel(k, "laufzeit")));

  element._anordnen = true;
  const bearbeitet = karte();
  const tasten = bearbeitet.querySelectorAll(".befund-breite");
  pruefen(tasten.length === 5 && tasten.every((t) => (t.getAttribute("aria-pressed") === "true") === (t.dataset.breite === LAUFZEIT)), "Breite: jede Kachel trägt die Taste", tasten.length);
  const alle = bearbeitet.querySelector(".befund-allebreit");
  pruefen(alle && text(alle) === "Alle breiter", "Breite: „Alle breiter“ im Kartenkopf", text(alle));
  const laufzeit = tasten.find((t) => t.getAttribute("aria-label").includes("Brennerläufe"));
  laufzeit.ausloesen("click");
  pruefen(JSON.stringify(gesendet.at(-1).einstellungen.kacheln_schmal) === JSON.stringify([LAUFZEIT]) && !klassen(kachel(karte(), "laufzeit")).includes("breit"), "Breite: eine ab Werk breite Kachel lässt sich schmal stellen", element._einstellungen());
  karte().querySelectorAll(".befund-breite").find((t) => t.dataset.breite === LAUFZEIT).ausloesen("click");
  pruefen(!element._einstellungen().kacheln_schmal.length && !element._einstellungen().kacheln_breit.length, "Breite: zurück zur Vorgabe speichert nichts", element._einstellungen());
  const vorlauf = karte().querySelectorAll(".befund-breite").find((t) => t.dataset.breite.endsWith("|vorlauf"));
  vorlauf.ausloesen("click");
  pruefen(gesendet.at(-1).einstellungen.kacheln_breit.join() === `${ANLAGE.id}|hk|vorlauf`, "Breite: Taste an der Ecke macht breit und speichert", element._einstellungen());
  karte().querySelectorAll(".befund-breite").find((t) => t.dataset.breite.endsWith("|vorlauf")).ausloesen("click");
  laufzeit.ausloesen("click");
  karte().querySelectorAll(".befund-breite").find((t) => t.dataset.breite === LAUFZEIT).ausloesen("click");
  const neueTaste = karte().querySelectorAll(".befund-breite").find((t) => t.dataset.breite === LAUFZEIT);
  pruefen(element._tastaturFokus === `[data-breite="${LAUFZEIT}"]` && neueTaste && neueTaste.getAttribute("aria-pressed") === "true", "Fokus: die Breite-Taste behält den Fokus", element._tastaturFokus);

  element._anordnen = false;
  const breit = kachel(karte(), "laufzeit");
  const achse = breit.querySelector(".befund-achse");
  pruefen(klassen(breit).includes("breit") && achse && text(achse) === "01.08.02.12.", "Breite: breit zeigt den Zeitraum unter der Spur", text(achse));

  element._anordnen = true;
  karte().querySelector(".befund-allebreit").ausloesen("click");
  pruefen(element._tastaturFokus === '[data-breite="alle"]' && karte().querySelector(".befund-allebreit").dataset.breite === "alle", "Fokus: „Alle breiter“ behält den Fokus", element._tastaturFokus);
  pruefen(element._einstellungen().kacheln_breit.length === 4 && !element._einstellungen().kacheln_schmal.length, "Breite: „Alle breiter“ macht jede Kachel breit", element._einstellungen().kacheln_breit);
  const nachher = karte().querySelector(".befund-allebreit");
  pruefen(text(nachher) === "Alle schmal", "Breite: danach heißt die Taste „Alle schmal“", text(nachher));
  nachher.ausloesen("click");
  pruefen(element._einstellungen().kacheln_breit.length === 0 && element._einstellungen().kacheln_schmal.join() === LAUFZEIT, "Breite: „Alle schmal“ nimmt alle zurück", element._einstellungen().kacheln_breit);
  element._anordnen = false;
  element._anordnung = { einstellungen: { kacheln_breit: [LAUFZEIT], kacheln_schmal: [LAUFZEIT], hinweise_versteckt: [`${ANLAGE.id}|hk|raeume`] } };
  await element._zuruecksetzen("befund");
  const nachReset = element._einstellungen();
  pruefen(!nachReset.kacheln_breit && !nachReset.kacheln_schmal && nachReset.hinweise_versteckt.length === 1, "Breite: Reiter zurücksetzen macht Kacheln schmal, Hinweise bleiben aus", nachReset);
}

{
  // Band mit den Hinweisen oben in der Karte.
  element._anordnung = { einstellungen: {} };
  const band = (k) => k.querySelector(".befund-band");
  const zeilen = (k) => band(k).querySelector(".befund-band-liste").children;
  const sichtbare = (k) => zeilen(k).filter((z) => !z.hidden);
  const name = (z) => text(z.querySelector(".befund-band-name"));
  const kopfzahl = (k) => text(k.querySelector(".befund-kopfzahl"));
  let k = karte();
  pruefen(JSON.stringify(sichtbare(k).map(name)) === JSON.stringify(["Räume am Ziel", "Brennerläufe", "Vorlauf unter Soll"]) && !band(k).querySelector(".befund-band-taste"), "Band: drei Hinweise stehen alle da, belastbare zuerst", sichtbare(k).map(name));
  const raeume = zeilen(k)[0];
  pruefen(text(raeume.querySelector(".befund-band-angabe")) === "Heizkreis Süd · 41\u202f% der Heizstunden mehr als 1\u202fK über dem Ziel", "Band: Zeile nennt Ort und Kurzgrund", text(raeume.querySelector(".befund-band-angabe")));
  // Ein einzelner Raum löst den Hinweis aus: Das Band nennt ihn mit seinem Anteil.
  const raumBefund = STAND.abschnitte[0].befunde[1];
  raumBefund.angaben.anlass = { art: "unter", anteil: 25, raum: "climate.bad" };
  element._hass.states["climate.bad"] = { state: "heat", attributes: { friendly_name: "Bad" } };
  pruefen(text(zeilen(karte())[0].querySelector(".befund-band-angabe")) === "Heizkreis Süd · Bad: 25\u202f% der Heizstunden mehr als 1\u202fK unter dem Ziel", "Band: ein kalter Raum steht mit Namen und Anteil", text(zeilen(karte())[0]));
  raumBefund.angaben.anlass = { art: "warm", anteil: 41 };
  pruefen(text(zeilen(k)[2]).includes("vorläufig") && !text(raeume).includes("vorläufig"), "Band: „vorläufig“ steht nur am vorläufigen Hinweis", text(zeilen(k)[2]));
  raeume.querySelector(".befund-band-sprung").ausloesen("click");
  const ziel = kachel(k, "raeume");
  pruefen(klassen(ziel).includes("angesprungen") && wurzel(ziel) === ziel, "Band: Tipp springt zur Kachel", klassen(ziel));
  pruefen(kopfzahl(k) === "3 Hinweise", "Band: Kopfzahl zählt jeden Hinweis", kopfzahl(k));
  // Zu warme Stunden zählen als „am Ziel“; die Kachel sagt es neben der Zahl.
  const beisatz = () => text(kachel(karte(), "raeume").querySelector(".befund-kachelzeile"));
  pruefen(beisatz().includes("zu warm"), "Kachel: „zu warm“ steht neben der Zahl", beisatz());
  raumBefund.angaben.anlass = { art: "unter", anteil: 25, raum: "climate.bad" };
  pruefen(!beisatz().includes("zu warm"), "Kachel: ein kalter Raum heißt nicht „zu warm“", beisatz());
  raumBefund.angaben.anlass = { art: "warm", anteil: 41 };

  raeume.querySelector(".befund-band-weg").ausloesen("click");
  pruefen(element._tastaturFokus === `[data-hinweis="${LAUFZEIT}"]`, "Fokus: Ausblenden führt zum nächsten Auge im Band", element._tastaturFokus);
  pruefen(JSON.stringify(element._einstellungen().hinweise_versteckt) === JSON.stringify([`${ANLAGE.id}|hk|raeume`]) && gesendet.at(-1).einstellungen.hinweise_versteckt.length === 1, "Ausblenden: speichert den Hinweis je Nutzer", element._einstellungen());
  k = karte();
  pruefen(JSON.stringify(sichtbare(k).map(name)) === JSON.stringify(["Brennerläufe", "Vorlauf unter Soll"]), "Ausblenden: der Hinweis fehlt im Band", sichtbare(k).map(name));
  pruefen(kopfzahl(k) === "2 Hinweise", "Ausblenden: zählt nicht in der Kopfzahl", kopfzahl(k));
  const vorgabe = element._imBlickVorgabe(element._imBlickStellen(ANLAGE));
  pruefen(!vorgabe.includes("hk|raeume") && vorgabe.includes("/1/60/0|laufzeit"), "Ausblenden: zählt nicht für die Vorgabe von „Im Blick“", vorgabe);
  const ausTaste = band(k).querySelectorAll(".befund-band-taste").find((t) => t.dataset.band === "aus");
  pruefen(ausTaste && text(ausTaste) === "1 ausgeblendet" && !band(k).querySelector(".befund-band-ausliste"), "Ausblenden: das Band nennt die Zahl der ausgeblendeten", text(ausTaste));
  ausTaste.ausloesen("click");
  k = karte();
  const aus = band(k).querySelector(".befund-band-ausliste");
  pruefen(aus && text(aus).includes("Räume am Ziel") && text(aus.querySelector(".befund-band-zeigen")) === "Wieder zeigen", "Ausblenden: Liste „ausgeblendet“ mit „Wieder zeigen“", text(aus));
  aus.querySelector(".befund-band-zeigen").ausloesen("click");
  pruefen(element._tastaturFokus === `[data-hinweis="${ANLAGE.id}|hk|raeume"]`, "Fokus: „Wieder zeigen“ führt zum Auge der Zeile, wenn nichts mehr ausgeblendet ist", element._tastaturFokus);
  pruefen(element._einstellungen().hinweise_versteckt.length === 0 && sichtbare(karte()).length === 3, "Wieder zeigen: der Hinweis steht wieder im Band", element._einstellungen());
  element._befundBandAusOffen = false;

  // Am letzten Auge gibt es kein nächstes; der Fokus geht an „ausgeblendet“.
  const letzte = zeilen(karte()).at(-1);
  letzte.querySelector(".befund-band-weg").ausloesen("click");
  pruefen(element._tastaturFokus === '[data-band="aus"]' && band(karte()).querySelectorAll(".befund-band-taste").some((t) => t.dataset.band === "aus"), "Fokus: Ausblenden am letzten Auge führt zu „ausgeblendet“", element._tastaturFokus);
  element._anordnung = { einstellungen: { hinweise_versteckt: [`${ANLAGE.id}|hk|raeume`, LAUFZEIT] } };
  element._befundBandAusOffen = true;
  band(karte()).querySelector(".befund-band-zeigen").ausloesen("click");
  pruefen(element._tastaturFokus === '[data-band="aus"]', "Fokus: „Wieder zeigen“ führt zu „ausgeblendet“, solange weitere ausgeblendet sind", element._tastaturFokus);
  element._befundBandAusOffen = false;

  // Gespeicherte Einträge ohne Hinweis fallen beim nächsten Speichern weg; unbekannte bleiben.
  element._anordnung = { einstellungen: { hinweise_versteckt: [`${ANLAGE.id}|hk|naechte`, "andere|teil|art"] } };
  zeilen(karte())[0].querySelector(".befund-band-weg").ausloesen("click");
  pruefen(JSON.stringify(element._einstellungen().hinweise_versteckt) === JSON.stringify(["andere|teil|art", `${ANLAGE.id}|hk|raeume`]), "Ausblenden: Einträge ohne Hinweis fallen weg", element._einstellungen().hinweise_versteckt);

  // Vier Hinweise: zwei Zeilen und „Alle 4 Hinweise“.
  element._anordnung = { einstellungen: {} };
  STAND.abschnitte[1].befunde[1].status = "hinweis";
  k = karte();
  const mehr = band(k).querySelectorAll(".befund-band-taste").find((t) => t.dataset.band === "mehr");
  pruefen(sichtbare(k).length === 2 && zeilen(k).length === 4 && mehr && text(mehr) === "Alle 4 Hinweise", "Band: bei vier Hinweisen zwei Zeilen und „Alle 4 Hinweise“", text(mehr));
  mehr.ausloesen("click");
  k = karte();
  const weniger = band(k).querySelectorAll(".befund-band-taste").find((t) => t.dataset.band === "mehr");
  pruefen(sichtbare(k).length === 4 && text(weniger) === "Weniger anzeigen" && weniger.getAttribute("aria-expanded") === "true", "Band: „Alle“ klappt die volle Liste auf", text(weniger));
  element._befundBandOffen = false;
  STAND.abschnitte[1].befunde[1].status = "unauffaellig";

  // Steht ein ausgeblendeter Hinweis nicht mehr an, fällt sein Eintrag nach dem Zeichnen weg.
  const takt = () => attrappe.zeitLaufenLassen();
  takt();
  element._anordnung = { einstellungen: { hinweise_versteckt: [`${ANLAGE.id}|hk|raeume`, "andere|teil|art"] } };
  STAND.abschnitte[0].befunde[1].status = "unauffaellig";
  karte();
  takt();
  pruefen(JSON.stringify(element._einstellungen().hinweise_versteckt) === JSON.stringify(["andere|teil|art"]) && gesendet.at(-1).einstellungen.hinweise_versteckt.length === 1, "Ausblenden: ohne anstehenden Hinweis fällt der Eintrag beim Zeichnen weg", element._einstellungen());
  STAND.abschnitte[0].befunde[1].status = "hinweis";
  pruefen(sichtbare(karte()).map(name).includes("Räume am Ziel"), "Ausblenden: kehrt der Hinweis zurück, steht er wie neu im Band", sichtbare(karte()).map(name));
  takt();

  element._anordnung = { einstellungen: { gruppen_versteckt: [`${ANLAGE.id}|heizkreis|hk`] } };
  pruefen(JSON.stringify(sichtbare(karte()).map(name)) === JSON.stringify(["Brennerläufe"]), "Band: zählt nur sichtbare Gruppen", sichtbare(karte()).map(name));

  element._anordnung = { einstellungen: { gruppen_versteckt: [`${ANLAGE.id}|heizkreis|hk`, `${ANLAGE.id}|kessel|`] } };
  pruefen(!band(karte()), "Band: ohne Hinweis kein Band", null);
  element._anordnung = { einstellungen: {} };
}

{
  // Die Wirkung der Automatik ohne Ergebnis: Die Kachel nennt den Grund, nicht „Sammelt noch Tage“.
  const starts = STAND.abschnitte[1].befunde[1];
  const vorher = { ...starts };
  const grund = () => text(kachel(karte(), "starts").querySelector(".befund-kachelgrund"));
  Object.assign(starts, { status: "sammelt", wert: null, einheit: null, grund: "messung" });
  pruefen(grund() === "Messung ist aus", "Kachel: ohne Messung „Messung ist aus“", grund());
  const fenster = element._befundGrund(starts);
  pruefen(fenster.includes("Einstellungen › Wirkung"), "Fenster: nennt den Ort des Schalters", fenster);
  const sprung = element._befundHaupttaste(starts);
  pruefen(text(sprung) === "Zur Automatik", "Fenster: ohne Messung springt eine Taste zur Automatik", text(sprung));
  starts.grund = "wochen";
  pruefen(grund() === "Sammelt noch Wochen", "Kachel: mit Messung „Sammelt noch Wochen“", grund());
  Object.assign(starts, vorher);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
