/**
 * Auswertung: Karte „Strompreis“, ihre Kachel und ihr Fenster.
 *
 * Aufruf: `node strompreis-karte.mjs <panel.js>`.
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
const zwei = (n) => String(n).padStart(2, "0");
const tag = (datum, preise, stufen, laufend = -1) =>
  preise.map((preis, i) => [`${datum}T${zwei(i)}:00:00+01:00`, preis, stufen ? stufen[i] : null, i === laufend]);
const acht = (a, b, c) => [...Array(8).fill(a), ...Array(8).fill(b), ...Array(8).fill(c)];
const befund = (angaben) => ({ art: "strompreis", status: "unauffaellig", wert: angaben.jetzt, einheit: "ct/kWh", stufe: "", angaben });
const zeilen = (inhalt) => inhalt.querySelectorAll(".sp-zeile").map((z) => z.children.map(text).join(": "));

const pumpe = {
  fest: false, hybrid: false, jetzt: 24, mittel: 26,
  heute: tag("2026-01-05", acht(18, 24, 36), acht(0, 1, 2), 14),
  morgen: tag("2026-01-06", acht(18, 24, 36), acht(0, 1, 2)),
  guenstig: [["2026-01-05T23:00:00+01:00", "2026-01-06T06:00:00+01:00"]],
  beste: { zeit: "2026-01-05T02:00:00+01:00", preis: 18 },
};
const karte = element._spInhalt(befund(pumpe));
pruefen(text(karte.querySelector(".sp-kopf")).startsWith("24,0ct/kWhmittel"), "Der Preis jetzt trägt seine Einstufung", text(karte.querySelector(".sp-kopf")));
pruefen(
  zeilen(karte).join("|") === "Nächste günstige Stunden: heute 23:00 bis morgen 06:00|Günstigste Stunde heute: 02:00, 18,0 ct|Mittel heute: 26,0 ct",
  "Das Fenster über Mitternacht nennt beide Tage",
  zeilen(karte)
);
const [heute, morgen] = karte.querySelectorAll(".sp-tag");
pruefen(heute.querySelectorAll(".vorbei").length === 14 && heute.querySelectorAll(".sp-pfeil").length === 1, "Vergangene Stunden sind blass, die laufende trägt den Pfeil", null);
pruefen(!heute.classList.contains("abgewaehlt") && morgen.classList.contains("abgewaehlt"), "Schmal beginnt mit heute", null);
karte.querySelectorAll(".befund-umschalt")[1].ausloesen("click");
pruefen(heute.classList.contains("abgewaehlt") && !morgen.classList.contains("abgewaehlt"), "Der Umschalter zeigt morgen", null);
element._spTag = undefined;

const vorhersage = element._spInhalt(befund({ ...pumpe, morgen_prognose: true, prognose: [["2026-01-07", 22.1, "2026-01-07T13:00:00+01:00", 14]] }));
pruefen(
  zeilen(vorhersage).at(-1) === "Prognose Mittwoch: Ø 22,1 ct, Tief um 13:00" && text(vorhersage.querySelector(".befund-leise")).includes("noch eine Prognose"),
  "Weitere Tage stehen als Prognose darunter",
  zeilen(vorhersage)
);

const laufend = { ...pumpe, guenstig: [["2026-01-05T14:00:00+01:00", "2026-01-06T00:00:00+01:00"]] };
pruefen(zeilen(element._spInhalt(befund(laufend)))[0] === "Nächste günstige Stunden: jetzt bis 24:00", "Ein laufendes Fenster nennt nur sein Ende", zeilen(element._spInhalt(befund(laufend))));
const ohneMorgen = { ...pumpe, morgen: [], guenstig: [] };
const einTag = element._spInhalt(befund(ohneMorgen));
pruefen(zeilen(einTag)[0].endsWith("Preise für morgen fehlen noch") && !einTag.querySelector(".befund-umschalter"), "Ohne Preise für morgen gibt es keinen Umschalter", zeilen(einTag));

const hybrid = {
  fest: false, hybrid: true, jetzt: 37.3, mittel: 34.5, gleichstand: 30, cop: 3, fehlt: [], abstand: -4.5,
  tarif: { nummer: 1, preis: 30 },
  heute: tag("2026-01-05", acht(18, 37.3, 28), null, 14),
  morgen: tag("2026-01-06", acht(18, 24, 36), null),
  guenstig: [["2026-01-05T16:00:00+01:00", "2026-01-06T00:00:00+01:00"]],
};
const spur = element._spSpur({ ...hybrid, gleichstand: null }).stuecke;
pruefen(spur.length === 1 && spur[0].tipp === "ab 00:00", "Ohne Gleichstand nennt die Kachel keine Einstufung", spur);
const mix = element._spInhalt(befund(hybrid));
pruefen(text(mix.querySelector(".sp-marke")) === "Pellets günstiger", "Über dem Gleichstand sind die Pellets günstiger", text(mix.querySelector(".sp-marke")));
pruefen(mix.querySelectorAll(".sp-gleichstand").length === 1, "Die Linie steht nur heute", null);
const [mixHeute, mixMorgen] = mix.querySelectorAll(".sp-tag");
pruefen(mixHeute.querySelectorAll(".wp").length === 16 && mixMorgen.querySelectorAll(".wp").length === 0, "Morgen bleibt ohne Vergleich", null);
pruefen(zeilen(mix).join("|") === "Wärmepumpe heute noch günstiger: 16:00\u2060–\u206024:00|Tarif 1 an der Steuerung: 30,0 ct|Mittel heute: 34,5 ct", "Zeilen am Hybridmanager", zeilen(mix));
pruefen(text(mix.querySelector(".sp-hinweis")).includes("4,5 ct unter dem Mittel von heute"), "Der Hinweis nennt den Abstand des Tarifs", text(mix.querySelector(".sp-hinweis")));
element._zeichnen = () => {};
mix.querySelector(".sp-hinweis").querySelector(".zp-taste").ausloesen("click");
pruefen(element._reiter === "steuerung", "Die Taste führt zum Tarif in der Steuerung", element._reiter);
element._einstellungen = () => ({ reiter_versteckt: ["steuerung"] });
const ohneReiter = element._spInhalt(befund(hybrid)).querySelector(".sp-hinweis");
pruefen(ohneReiter && !ohneReiter.querySelector(".zp-taste"), "Bei ausgeblendeter Steuerung fehlt die Taste zum Tarif", text(ohneReiter));
delete element._einstellungen;

const fehlt = element._spInhalt(befund({ ...hybrid, gleichstand: null, fehlt: ["heizwert", "cop"], abstand: null }));
pruefen(text(fehlt).includes("fehlt: Wärmemenge Pellets, COP Heizen.") && !fehlt.querySelector(".sp-marke") && !fehlt.querySelector(".wp"), "Ohne Heizwert gibt es weder Linie noch Farben", text(fehlt));
const fest = element._spInhalt(befund({ fest: true, hybrid: true, jetzt: 32, mittel: null, gleichstand: 30, fehlt: [], abstand: -12, tarif: { nummer: 1, preis: 20 }, heute: [], morgen: [] }));
pruefen(!fest.querySelector(".sp-tage") && zeilen(fest)[0] === "Gleichstand: 30,0 ct" && text(fest).includes("unter dem eingetragenen Strompreis"), "Ein fester Preis kommt ohne Balken", text(fest));
const leer = element._spInhalt(befund({ fest: false, hybrid: false, jetzt: null, heute: [], morgen: [] }));
pruefen(text(leer) === "Die Preis-Entität meldet gerade keinen Preis.", "Ohne Preis steht der Grund", text(leer));

const minus = element._spInhalt(befund({ ...pumpe, morgen: [], heute: tag("2026-01-05", acht(-4, 24, 36), acht(0, 1, 2), 14) }));
const balken = minus.querySelectorAll(".sp-stunde").map((s) => s.children[0].style);
pruefen(balken[0].bottom === "0%" && parseFloat(balken[23].bottom) > 0, "Ein negativer Preis hängt unter der Nulllinie", balken[0]);

element._anlagen = () => [{ id: "a", name: "Haus" }, { id: "b", name: "Stall" }];
const abschnitt = { art: "strom", kennung: "strom", titel: "", befunde: [befund(hybrid)] };
element._befund = { a: { lage: {}, abschnitte: [abschnitt] }, b: { lage: {}, abschnitte: [] } };
element._befundZeit = Date.now();
pruefen(element._spKarten(null).map((k) => k.id).join() === "kosten" && element._spKarten({ id: "b" }).length === 0, "Eine Karte je Anlage mit Strompreis", element._spKarten(null).map((k) => k.id));
const [stelle] = element._imBlickStellen({ id: "a", name: "Haus" });
pruefen(stelle && stelle.ort === "Strom", "„Im Blick“ kann den Strompreis anheften", stelle && stelle.ort);
const kachel = element._befundKachel(stelle);
pruefen(text(kachel).includes("37,3 ct/kWh") && text(kachel).includes("Pellets günstiger") && kachel.querySelectorAll(".zp-stueck").length === 3 && !kachel.querySelector(".befund-punkt"), "Die Kachel zeigt Preis, Einstufung und den Tag", text(kachel));
pruefen(element._befundDetail(stelle).some((teil) => teil.classList.contains("sp-inhalt")), "Das Fenster zeigt dasselbe Bild", null);

const uebergabe = (u) => zeilen(element._spInhalt(befund({ ...hybrid, uebergabe: u }))).find((z) => z.startsWith("Übergabe"));
pruefen(
  uebergabe({ preis: 31, grund: null }).endsWith(": 31,0 ct") && uebergabe({ preis: null, grund: "betriebsart" }).endsWith("wartet auf den Eco-Betrieb") && !uebergabe(null),
  "Die Übergabe nennt den Preis oder den Grund",
  uebergabe({ preis: 31, grund: null })
);

element._hass = { ...element._hass, config: { currency: "NOK" } };
pruefen(
  text(element._spInhalt(befund(hybrid))).startsWith("37,3øre/kWh") && text(element._befundKachel(stelle)).includes("37,3 øre/kWh") && uebergabe({ preis: 31, grund: null }).endsWith("31,0 øre"),
  "Mit norwegischen Kronen steht der Preis in Øre",
  text(element._befundKachel(stelle))
);

console.log(JSON.stringify({ faelle }));
