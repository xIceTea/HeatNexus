/**
 * Auswertung: Karte „Heizkosten“, ihre Kachel und ihr Fenster.
 *
 * Aufruf: `node heizkosten-karte.mjs <panel.js>`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const element = new klasse();
element._hass = { states: {}, language: "de", locale: { language: "de" } };
const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const text = (knoten) => String((knoten && knoten.textContent) || "").replaceAll("\u202f", " ");
const wp = (kosten, kwh, je_kwh, mehr = {}) => ({ art: "waermepumpe", geschaetzt: true, name: null, kosten, kwh, je_kwh, kuehlt: false, ...mehr });
const pellets = (kosten, kwh, je_kwh) => ({ art: "pellets", geschaetzt: true, name: null, kosten, kwh, je_kwh, kuehlt: false });
const befund = (angaben) => ({ art: "heizkosten", status: "unauffaellig", wert: angaben.zeitraeume.heute.kosten, einheit: "€", stufe: "", angaben });
const angaben = {
  zeitraeume: {
    heute: { kosten: 6.86, seit: null, erzeuger: [wp(3.82, 31.2, 12.3), pellets(3.04, 22, 13.8)] },
    monat: { kosten: 80, seit: "2026-01-05", erzeuger: [wp(20, 160, 12.5), pellets(60, 430, 14)] },
    jahr: { kosten: 187.4, seit: "2026-01-05", erzeuger: [wp(20, 160, 12.5), pellets(60, 430, 14)] },
  },
  pelletpreise: null,
  ohne_preis: [],
};

const karte = element._hkInhalt(befund(angaben));
const reihen = () => karte.querySelectorAll(".hk-erzeuger").map((e) => e.children.map(text).filter(Boolean).join(" | "));
pruefen(text(karte.querySelector(".sp-kopf")).startsWith("6,86€Ø 12,9 ct/kWh"), "Oben stehen Summe und Preis je kWh von heute", text(karte.querySelector(".sp-kopf")));
pruefen(reihen()[0] === "Wärmepumpe3,82 € | 31 kWh Wärme zu 12,3 ct, geschätzt", "Gerechneter Strom ist gekennzeichnet", reihen());
pruefen(reihen()[1] === "Pellets3,04 € | 22 kWh Wärme zu 13,8 ct, geschätzt", "Der Kessel nennt Wärme und Preis", reihen());
pruefen(!karte.querySelector(".befund-leise"), "Ein voller Zeitraum nennt keinen Beginn", null);
karte.querySelectorAll(".befund-umschalt")[1].ausloesen("click");
pruefen(text(karte.querySelector(".sp-kopf")).startsWith("80,00€"), "Der Umschalter zeigt den Monat", text(karte.querySelector(".sp-kopf")));
pruefen(text(karte.querySelector(".befund-leise")).startsWith("Gezählt seit"), "Ein angebrochener Zeitraum nennt den ersten Tag", null);
karte.querySelectorAll(".befund-umschalt")[2].ausloesen("click");
pruefen(text(karte.querySelector(".sp-kopf")).startsWith("187,40€"), "Auch große Summen nennen die Cent", text(karte.querySelector(".sp-kopf")));
const [balkenWp, balkenPellets] = karte.querySelectorAll(".hk-spur").map((s) => s.children[0].style.width);
pruefen(parseFloat(balkenWp) < 34 && balkenPellets === "100%", "Die Balken vergleichen die Kosten", [balkenWp, balkenPellets]);
element._hkRaum = undefined;

const kuehlend = { ...angaben, zeitraeume: { ...angaben.zeitraeume, heute: { kosten: 1, seit: null, erzeuger: [wp(1, 0, null, { geschaetzt: false, kuehlt: true })] } } };
const zeile = text(element._hkInhalt(befund(kuehlend)).querySelector(".hk-erzeuger"));
pruefen(zeile.startsWith("Heizen und Kühlen1,00 €") && zeile.endsWith("0,0 kWh Wärme"), "Mit Kühlen heißt die Zeile anders und nennt keinen Preis je kWh", zeile);

const hinweise = element._hkInhalt(befund({ ...angaben, pelletpreise: { steuerung: 400, lieferung: 480 }, ohne_preis: ["scheitholz"] })).querySelectorAll(".sp-hinweis").map(text);
pruefen(hinweise.length === 2 && hinweise[0].startsWith("Scheitholz:") && hinweise[1].includes("400,00 €"), "Fehlende und abweichende Preise stehen als Hinweis", hinweise);

const anlage = { id: "a1", name: "Haus" };
element._anlagen = () => [anlage];
element._befund = { a1: { abschnitte: [{ art: "strom", kennung: "strom", befunde: [befund(angaben)] }] } };
const karten = element._spKarten(null);
pruefen(karten.length === 1 && karten[0].id === "kosten" && karten[0].titel === "Heizkosten", "Ohne Preisverlauf heißt die Karte „Heizkosten“", karten.map((k) => k.id));
const preis = { art: "strompreis", status: "unauffaellig", wert: null, angaben: { jetzt: null } };
element._befund.a1.abschnitte[0].befunde.unshift(preis);
const [beide] = element._spKarten(null);
pruefen(
  beide.titel === "Strom und Heizkosten" && beide.knoten.querySelectorAll("h3").map(text).join() === "Strompreis,Heizkosten",
  "Strompreis und Heizkosten stehen in einer Karte",
  beide.titel
);
pruefen(element._befundKachelwert(befund(angaben)).replaceAll("\u202f", " ") === "6,86 €", "Die Kachel nennt die Kosten von heute", null);

element._hass = { ...element._hass, config: { currency: "SEK" } };
const kronen = element._hkInhalt(befund(angaben));
pruefen(
  text(kronen.querySelector(".sp-kopf")).startsWith("6,86SEKØ 12,9 öre/kWh") && text(kronen.querySelector(".hk-zeile")).endsWith("3,82 SEK") && !/€|\bct\b/.test(text(kronen)),
  "Mit Kronen steht nirgends Euro oder Cent",
  text(kronen)
);

element._hass = { ...element._hass, config: { currency: "PLN" } };
const zloty = element._hkInhalt(befund(angaben));
pruefen(
  text(zloty.querySelector(".sp-kopf")).startsWith("6,86PLNØ 12,9 PLN-ct/kWh") && !/€/.test(text(zloty)),
  "Eine Währung ohne eigenen Namen steht mit ihrem Code",
  text(zloty)
);

console.log(JSON.stringify({ faelle }));
