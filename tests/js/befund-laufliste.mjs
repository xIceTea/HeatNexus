/**
 * Auswertung: Kachel und Fenster „Brennerläufe“ mit den letzten Läufen.
 *
 * Aufruf: `node befund-laufliste.mjs <panel.js>`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const { heuteServer } = await import(new URL("./teile/zeit.js", pathToFileURL(pfadPanel)).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const element = new klasse();
element._hass = { states: {}, language: "de", locale: { language: "de" } };
const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const befund = (angaben, vergleich = {}) => ({ art: "laufzeit", status: "unauffaellig", wert: 2, einheit: "h", stufe: "belastbar", angaben, vergleich });
const text = (knoten) => String((knoten && knoten.textContent) || "").replaceAll("\u202f", " ");
const zeilen = (b) =>
  element._befundLaeufe(b).querySelectorAll(".befund-lauf").map((zeile) => ({
    beginn: text(zeile.querySelector(".befund-laufbeginn")),
    dauer: text(zeile.querySelector(".befund-laufdauer")),
    merkmale: (zeile.querySelector(".befund-laufmerkmale") || { children: [] }).children.map(text).join(" · "),
    kurz: Boolean(zeile.querySelector(".kurz")),
  }));

const LISTE = [
  ["2026-10-02", "05:00", 154, { ursache: "hoechstlaufzeit" }],
  ["2026-10-01", "17:30", 40, { ursache: "stoerung" }],
  ["2026-10-01", "06:06", 60, {}],
];

const drei = zeilen(befund({ laufliste: LISTE }));
pruefen(drei.length === 3 && drei.map((z) => z.beginn).join() === "05:00,17:30,06:06", "Je Lauf eine Zeile mit Beginn", drei);
pruefen(drei.map((z) => z.dauer).join() === "2 h 34 min,40 min,1 h 00 min", "Dauer in Stunden und Minuten", drei);
pruefen(drei.map((z) => z.merkmale).join() === "Höchstlaufzeit erreicht,Störung,", "Die Ursache steht unter dem Lauf", drei);

const tage = element._befundLaeufe(befund({ laufliste: LISTE, laeufe: [["2026-10-01", 4, 200, null], ["2026-10-02", 1, 154, null]] })).querySelectorAll(".befund-lauftag").map((tag) => tag.children.map(text).join(": "));
pruefen(tage.join("|") === "02.10.2026: 1 Lauf · 2 h 34 min|01.10.2026: 4 Läufe · 3 h 20 min", "Je Tag die Summe aller Läufe", tage);
const heute = heuteServer(element._hass);
const laufend = befund({ laufliste: LISTE, laeuft: [heute, "14:05", 20, { zuendung: 4 }], kurz_min: 60 });
const mitLaufendem = zeilen(laufend);
pruefen(mitLaufendem.length === 4 && mitLaufendem[0].dauer === "läuft, 20 min" && !mitLaufendem[0].kurz && text(element._befundLaeufe(laufend).querySelector(".befund-lauftag").children[0]) === "Heute", "Der laufende Lauf steht vorn und gilt nicht als kurz", mitLaufendem);

const KURZ = [["2026-10-02", "05:00", 22, {}], ["2026-10-01", "17:30", 22, { ursache: "stoerung" }], ["2026-10-01", "06:06", 60, {}]];
const mitGrenze = zeilen(befund({ laufliste: KURZ, kurz_min: 60 }));
pruefen(mitGrenze.map((z) => z.kurz).join() === "true,false,false" && mitGrenze[0].merkmale === "kürzer als 60 min", "Kurz ist ein Lauf nur unter der belegten Grenze und ohne Ursache", mitGrenze);
pruefen(!zeilen(befund({ laufliste: KURZ, kurz_min: null })).some((z) => z.kurz), "Ohne belegte Grenze ist kein Lauf gelb", null);

const laufspur = element._befundSpur(befund({ laufliste: KURZ, kurz_min: 60, je_tag: [["2026-10-01", 2]] }));
pruefen(laufspur.stuecke.length === 3 && laufspur.stuecke[0].tipp.includes("06:06") && laufspur.stuecke[2].ton.includes("hinweis"), "Die Spur zeigt die Läufe, links den ältesten", laufspur);

const mitTagen = befund({ laufliste: LISTE, je_tag: [["2026-10-01", 2], ["2026-10-02", 3]] });
const tagesbild = element._befundEinBild(mitTagen);
pruefen(tagesbild.querySelectorAll(".ablesbar").length === 2, "Das Fenster zeigt die Betriebsstunden je Tag", null);
const klappen = element._befundZeilen({ b: mitTagen, abschnitt: { kennung: "k" }, anlageId: "a" }).querySelectorAll(".bf-klappe");
pruefen(text(klappen[0]).startsWith("Letzte Läufe3") && klappen[0].querySelectorAll(".befund-lauf").length === 3, "Die Läufe klappen darunter auf", text(klappen[0]));

const kachel = element._befundKachel({ abschnitt: { kennung: "k" }, b: laufend, anlageId: "a" }, null, { breit: true });
pruefen(text(kachel).includes("je Start · 1 Lauf seit gestern"), "Die breite Kachel nennt die Läufe seit gestern", text(kachel));
const frueh = element._befundKachel({ abschnitt: { kennung: "k" }, b: { ...befund({ laufliste: LISTE }), wert: null, status: "sammelt" }, anlageId: "a" });
pruefen(frueh.querySelectorAll(".zp-stueck").length === 3 && text(frueh).includes("Sammelt noch Tage"), "Ohne Ergebnis zeigt die Kachel die Läufe schon", text(frueh));

const mitDauer = zeilen(befund({ laufliste: [["2026-10-01", "06:06", 60, { zuendung: 6.5, ausbrand: 11.8, tk_max: 71.2, ursache: "umstellung" }]] }));
pruefen(mitDauer[0].merkmale === "Zündphase 7 min · Ausbrand 12 min · höchste Kesseltemperatur 71 °C · von Hand umgestellt", "Zündphase, Ausbrand und Kesseltemperatur je Lauf", mitDauer);
const ueblich = text(element._befundLaeufe(befund({ laufliste: LISTE, zuendung_min: 6.4, ausbrand_min: null })).querySelector(".befund-leise"));
pruefen(ueblich === "Üblich: Zündphase 6 min", "Übliche Dauer nur mit Wert", ueblich);

const frost = zeilen(befund({ laufliste: [["2026-10-01", "06:06", 60, { zuendung: 6, frost: true }]] }));
pruefen(frost[0].merkmale === "Frostschutzstart · Zündphase 6 min", "Ein Frostschutzstart steht vorn", frost);
const anlass = zeilen(befund({ laufliste: [["2026-10-02", "05:00", 90, { frost: true, anlass: ["puffer", "warmwasser"], zuendung: 6 }]] }));
pruefen(anlass[0].merkmale === "Anforderung: Puffer, Warmwasser · Zündphase 6 min", "Fordert ein Verbraucher an, steht er statt des Frostschutzes", anlass);

const wochen = element._befundVergleichszeilen(befund({}, { zaehlerwochen: [["Blockade Entaschung", 0, 2], ["Blockade Stokerschnecke", 3, null]] })).map(([text, wert]) => `${text}: ${wert}`);
pruefen(wochen.join("|") === "Blockade Entaschung: 0 in 7 Tagen, davor 2|Blockade Stokerschnecke: 3 in 7 Tagen", "Zähler mit Zuwachs je Woche", wochen);

const kessel = { art: "kesseltemperatur", status: "hinweis", wert: 57, einheit: "°C", stufe: "vorlaeufig", angaben: { je_tag: [["2026-10-01", 55], ["2026-10-02", 57]] } };
const spur = element._spurFolge(kessel);
pruefen(spur.stuecke.length === 2 && spur.stuecke[1].tipp.includes("57") && element._befundBeisatz(kessel).includes("Modulation") && element._befundHilfe(kessel).includes("60\u202f°C"), "Kesseltemperatur mit Spur, Beisatz und Erklärung", spur);

// Vierzehn Tage ergeben sieben Stücke zu zwei Tagen.
const grenzwert = (art, werte) => element._spurFolge({ art, status: "unauffaellig", angaben: { je_tag: werte.map((w, i) => [`2026-10-${String(i + 1).padStart(2, "0")}`, w]) } }).stuecke;
for (const art of ["wp_starts", "wp_volumenstrom", "wp_eheizung"]) {
  const ruhig = grenzwert(art, Array(14).fill(0));
  pruefen(ruhig.length === 7 && ruhig.every((s) => s.ton === "var(--zp-aus)"), `${art}: Tage mit 0 bleiben leer`, ruhig);
  const hoch = grenzwert(art, [0, 4, ...Array(12).fill(0)]);
  pruefen(hoch[0].tipp.includes(" 4") && hoch[0].ton.includes("100%") && hoch[1].ton === "var(--zp-aus)", `${art}: ein Stück zeigt den höchsten Tag`, hoch);
}

const kalt = { ...kessel, angaben: { ...kessel.angaben, kalt: ["2026-10-02", 90] }, vergleich: { einstellungen: [["Sollwert für Error 3980", 50, "°C"]] } };
const kaltZeile = element._befundVergleichszeilen(kalt).map(([name, wert]) => `${name}: ${wert}`);
pruefen(element._befundBeisatz(kalt) === "zuletzt 90\u202fmin nahe der Mindesttemperatur" && kaltZeile.join() === "Nahe der Mindesttemperatur: 90\u202fmin am 02.10.2026" && element._befundHilfe(kalt).includes("Sollwert für Error 3980 50") && element._befundHilfe(kalt).includes("Kessel-Minimaltemperatur wird nicht erreicht") && !element._befundHilfe(kessel).includes("Minimaltemperatur"), "Ein Kessel nahe der Mindesttemperatur nennt Dauer, Tag und Einstellung", [element._befundBeisatz(kalt), kaltZeile, element._befundHilfe(kalt)]);
const kaltLauf = zeilen(befund({ laufliste: [["2026-10-01", "06:06", 100, { tk_max: 52, kalt_min: 90 }]] }));
pruefen(kaltLauf[0].merkmale === "höchste Kesseltemperatur 52 °C · 90 min nahe der Mindesttemperatur", "Der Lauf nennt die Zeit nahe der Mindesttemperatur", kaltLauf);

const viele = element._befundLaeufe(befund({ laufliste: Array.from({ length: 12 }, (_, i) => [`2026-10-${20 - i}`, "06:06", 60, {}]) }));
pruefen(text(viele.querySelector(".befund-aeltere > summary") || viele.querySelector("summary")) === "7 ältere", "Ältere Läufe stehen eingeklappt", null);

pruefen(element._befundLaeufe(befund({ laufliste: [] })) === null && element._befundLaeufe(befund({})) === null, "Ohne Läufe keine Liste", null);
pruefen(element._befundHilfe(befund({ laufliste: LISTE })).includes("stehen die Brennerläufe") && !element._befundHilfe(befund({})).includes("stehen die Brennerläufe"), "Die Erklärung nennt die Liste nur mit Läufen", null);

const wirkung = { art: "starts", status: "unauffaellig", angaben: { laufzeit: { prozent: -5 }, starts: { prozent: -12 } } };
pruefen(!element._befundHilfe(wirkung).includes("bis zur nächsten Reinigung") && element._befundHilfe(wirkung) !== "", "„Wirkung der Automatik“ behält die eigene Erklärung", element._befundHilfe(wirkung));

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
