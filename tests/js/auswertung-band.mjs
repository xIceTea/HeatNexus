/**
 * Auswertung: breite Kacheln unter „Ansicht bearbeiten“ und das Band mit den Hinweisen oben in der Karte.
 *
 * Aufruf: `node auswertung-band.mjs <panel.js>`. Die Karte wird direkt gebaut; ein Neuaufbau ist ein neuer Aufruf.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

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
      befunde: [befund("vorlauf", "hinweis", 12, "%", { je_tag: TAGE }, "vorlaeufig"), befund("raeume", "hinweis", 54, "%"), befund("naechte", "unauffaellig", 0.2, "K")],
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

{
  // Breite Kacheln: je Nutzer gemerkt, breit mit Zeitraum unter der Spur.
  element._anordnen = false;
  const k = karte();
  pruefen(!k.querySelector(".befund-breite") && !k.querySelector(".befund-allebreit"), "Breite: ohne Bearbeiten keine Tasten", null);
  pruefen(!klassen(kachel(k, "laufzeit")).includes("breit") && !kachel(k, "laufzeit").querySelector(".befund-achse"), "Breite: schmal ohne Zeitraum", null);

  element._anordnen = true;
  const bearbeitet = karte();
  const tasten = bearbeitet.querySelectorAll(".befund-breite");
  pruefen(tasten.length === 5 && tasten.every((t) => t.getAttribute("aria-pressed") === "false"), "Breite: jede Kachel trägt die Taste", tasten.length);
  const alle = bearbeitet.querySelector(".befund-allebreit");
  pruefen(alle && text(alle) === "Alle breiter", "Breite: „Alle breiter“ im Kartenkopf", text(alle));
  const laufzeit = tasten.find((t) => t.getAttribute("aria-label").includes("Laufzeit je Start"));
  laufzeit.ausloesen("click");
  pruefen(JSON.stringify(element._einstellungen().kacheln_breit) === JSON.stringify([LAUFZEIT]) && gesendet.at(-1).einstellungen.kacheln_breit.length === 1, "Breite: Taste an der Ecke macht breit und speichert", element._einstellungen());

  element._anordnen = false;
  const breit = kachel(karte(), "laufzeit");
  const achse = breit.querySelector(".befund-achse");
  pruefen(klassen(breit).includes("breit") && achse && text(achse) === "01.08.02.12.", "Breite: breit zeigt den Zeitraum unter der Spur", text(achse));

  element._anordnen = true;
  karte().querySelector(".befund-allebreit").ausloesen("click");
  pruefen(element._einstellungen().kacheln_breit.length === 5, "Breite: „Alle breiter“ macht jede Kachel breit", element._einstellungen().kacheln_breit);
  const nachher = karte().querySelector(".befund-allebreit");
  pruefen(text(nachher) === "Alle schmal", "Breite: danach heißt die Taste „Alle schmal“", text(nachher));
  nachher.ausloesen("click");
  pruefen(element._einstellungen().kacheln_breit.length === 0, "Breite: „Alle schmal“ nimmt alle zurück", element._einstellungen().kacheln_breit);
  element._anordnen = false;
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
