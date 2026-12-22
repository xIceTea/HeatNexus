/**
 * Die Vorschau im Fenster „Darstellung“: Sie zeigt jede Wahl sofort, klappt ein und merkt sich das je Benutzer.
 *
 * Aufruf: `node darstellung-vorschau.mjs <panel.js>`. Ausgabe: die Namen der bestandenen Fälle.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
const attrappe = browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const gesendet = [];
const element = new klasse();
element._hass = {
  states: {},
  config: { time_zone: "Europe/Berlin" },
  callWS: async (nachricht) => {
    gesendet.push(nachricht);
    return {};
  },
};
element._daten = { anlagen: [{ id: "a", name: "Anlage" }], sprache: "de" };
element._anordnung = { einstellungen: { kopf: "standard", zp_farbskala: "waerme", zeitprogramme: "tabelle" } };
element._zeichnen = () => {};

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};

const oeffnen = () => {
  const vorher = element.shadowRoot.querySelectorAll(".schleier").length;
  element._darstellungOeffnen();
  return element.shadowRoot.querySelectorAll(".schleier")[vorher];
};
const muster = (fenster, gruppe, wert) =>
  fenster.querySelectorAll(".darstellung-wahl").find((g) => g.getAttribute("aria-label") === gruppe)
    .querySelectorAll(".darstellung-muster").find((k) => k.dataset.wert === wert);
const schliessen = (fenster) => fenster.querySelector(".dialog-leiste").querySelector(".dialog-taste").ausloesen("click");

{
  const fenster = oeffnen();
  const dialog = fenster.querySelector(".dialog");
  const spalte = dialog.querySelector(".dv");
  const streifen = dialog.querySelector(".dv-streifen");
  pruefen(dialog.classList.contains("mit-vorschau") && spalte && streifen, "Spalte und Streifen stehen im Fenster", dialog.className);
  pruefen(dialog.children.length === 3 && dialog.children[2] === spalte, "Die Spalte steht neben der Auswahl", dialog.children.map((k) => k.className));
  pruefen(dialog.children[0] === streifen && dialog.children[1].className === "d-inhalt", "Der Streifen steht über der Auswahl", dialog.children.map((k) => k.className));
  pruefen(streifen.querySelector(".dv-kopf")?.textContent === "Vorschau", "Der Streifen heißt Vorschau", streifen.querySelector(".dv-kopf")?.textContent);
  pruefen(fenster.classList.contains("mit-vorschau"), "Der Schleier misst den Platz des Fensters", fenster.className);
  const flaeche = spalte.querySelector(".dv-flaeche");
  pruefen(flaeche.getAttribute("aria-hidden") === "true", "Die Vorschau bleibt für Vorleser verborgen", null);
  pruefen(spalte.querySelector(".dv-kopf").textContent === "Vorschau", "Die Spalte heißt Vorschau", spalte.querySelector(".dv-kopf").textContent);
  pruefen(
    flaeche.querySelector(".markenblock") && flaeche.querySelector(".dv-reiter") && flaeche.querySelector(".zp-spur") &&
      flaeche.querySelector(".befund-kachel") && flaeche.querySelector(".zp-aktivieren"),
    "Kopfzeile, Reiter, Zeitprogramm, Kachel und Tasten",
    null
  );
  pruefen(!spalte.querySelector(".darstellung-wahl") && !spalte.querySelectorAll(".zp-taste").some((k) => k.tagName === "BUTTON"), "In der Vorschau lässt sich nichts bedienen", null);
  const kachelton = flaeche.querySelector(".befund-kachel").querySelector(".zp-stueck").style["--zp-ton"];
  pruefen(kachelton.includes("--hn-menge"), "Die Kachel zeigt die Mengenfarbe", kachelton);

  // Jede Wahl wirkt sofort in Spalte und Streifen.
  muster(fenster, "Kopfzeile", "farbig").ausloesen("click");
  const marke = (wo) => dialog.querySelector(wo).querySelector(".markenblock");
  pruefen(marke(".dv").classList.contains("farbig") && marke(".dv-streifen").classList.contains("farbig"), "Kopfzeile wirkt sofort", marke(".dv").className);
  muster(fenster, "Farben", "akzent").ausloesen("click");
  const toene = (wo) => dialog.querySelector(wo).querySelector(".zp-spur").querySelectorAll(".zp-stueck").map((s) => s.style["--zp-ton"]);
  pruefen(toene(".dv").every((ton) => ton.includes("--hn-akzent")) && toene(".dv-streifen").every((ton) => ton.includes("--hn-akzent")), "Farbskala wirkt sofort", toene(".dv"));
  const tabelle = () => dialog.querySelector(".dv").querySelector(".zp-tabelle");
  pruefen(tabelle() && tabelle().querySelectorAll(".zp-feld")[0].style.background.includes("--hn-akzent"), "Die Tabelle folgt der Farbskala", null);
  muster(fenster, "Schaltzeiten", "spur").ausloesen("click");
  const beschriftet = dialog.querySelector(".dv").querySelector(".zp-spur").querySelectorAll(".zp-stueck").filter((s) => s.textContent);
  pruefen(!tabelle() && beschriftet.length > 0, "Werte im Balken wirken sofort", beschriftet.map((s) => s.textContent));
  muster(fenster, "Seitenleiste", "taste").ausloesen("click");
  pruefen(marke(".dv").querySelector("ha-icon"), "Die Menütaste steht vor dem Zeichen", null);
  pruefen(element._vorschau && element._vorschau.kopf === "farbig", "Die Oberfläche dahinter zeigt die Wahl weiter", element._vorschau);

  // Die runde Taste klappt die Spalte ein und merkt es sich, ohne die Oberfläche neu zu bauen.
  const klappe = spalte.querySelector(".dv-klappe");
  pruefen(klappe.getAttribute("aria-expanded") === "true" && klappe.getAttribute("aria-label") === "Vorschau einklappen", "Offen: die Taste nennt das Einklappen", klappe.getAttribute("aria-label"));
  klappe.ausloesen("click");
  pruefen(dialog.classList.contains("zu") && klappe.getAttribute("aria-expanded") === "false", "Die Taste klappt ein", dialog.className);
  pruefen(klappe.getAttribute("aria-label") === "Vorschau ausklappen", "Zu: die Taste nennt das Ausklappen", klappe.getAttribute("aria-label"));
  const letzte = gesendet[gesendet.length - 1];
  pruefen(
    letzte && letzte.type === "heatnexus/anordnung/einstellungen" && JSON.stringify(letzte.einstellungen) === '{"vorschau_zu":true}',
    "Eingeklappt wird je Benutzer gespeichert",
    letzte
  );
  pruefen(!("kopf" in letzte.einstellungen), "Das Einklappen speichert keine Wahl aus dem Entwurf", letzte);
  schliessen(fenster);
}

{
  const fenster = oeffnen();
  const dialog = fenster.querySelector(".dialog");
  pruefen(dialog.classList.contains("zu"), "Das nächste Fenster beginnt eingeklappt", dialog.className);
  dialog.querySelector(".dv-klappe").ausloesen("click");
  pruefen(!dialog.classList.contains("zu") && gesendet[gesendet.length - 1].einstellungen.vorschau_zu === false, "Ausklappen wird gespeichert", gesendet[gesendet.length - 1]);
  schliessen(fenster);
}

{
  // Ganz unten eine Farbe wählen: Das Neuzeichnen dahinter darf die Liste nicht verschieben,
  // weder sofort noch im nächsten Bild (Safari setzt die Stelle beim Neuzeichnen zurück).
  const fenster = oeffnen();
  const dialog = fenster.querySelector(".dialog");
  const inhalt = dialog.querySelector(".d-inhalt");
  const zeichnen = element._zeichnen;
  element._zeichnen = () => {
    inhalt.scrollTop = 400;
    requestAnimationFrame(() => (inhalt.scrollTop = 300));
  };
  inhalt.scrollTop = 2500;
  muster(fenster, "Farben", "akzent").ausloesen("click");
  pruefen(inhalt.scrollTop === 2500, "Die Liste bleibt nach einer Wahl an ihrer Stelle", inhalt.scrollTop);
  attrappe.bilderLaufenLassen();
  pruefen(inhalt.scrollTop === 2500, "Die Liste bleibt auch im nächsten Bild an ihrer Stelle", inhalt.scrollTop);
  element._zeichnen = zeichnen;
  schliessen(fenster);
}

{
  // „Eigene Farben“: Die Felder erscheinen mit der Wahl, färben Kachel und Vorschau und werden gespeichert.
  const fenster = oeffnen();
  const block = fenster.querySelector(".eigene-skala");
  pruefen(block.hidden === true, "Ohne eigene Farben bleiben die Farbfelder weg", block.hidden);
  muster(fenster, "Farben", "eigene").ausloesen("click");
  pruefen(block.hidden === false && block.querySelectorAll(".beschriftung-farbzeile").length === 3, "Eigene Farben zeigen drei Farbfelder", block.hidden);
  const [kuehl] = block.querySelectorAll(".beschriftung-farbzeile");
  kuehl.querySelectorAll(".beschriftung-farbe").find((t) => t.dataset.wert === "#9065c9").ausloesen("click");
  const kachel = muster(fenster, "Farben", "eigene").querySelectorAll("i");
  pruefen(kachel.length === 6 && kachel[0].style.background === "#9065c9", "Die Kachel zeigt die gewählte Farbe", kachel[0]?.style.background);
  const ton = fenster.querySelector(".dv").querySelector(".zp-spur").querySelectorAll(".zp-stueck").map((s) => s.style["--zp-ton"]);
  pruefen(ton.some((t) => t.includes("#")), "Eigene Farben wirken in der Vorschau", ton);
  const uebernehmen = fenster.querySelector(".dialog-leiste").querySelector(".akzent");
  uebernehmen.ausloesen("click");
  const { einstellungen } = gesendet[gesendet.length - 1];
  pruefen(einstellungen.zp_farbskala === "eigene" && einstellungen.zp_farbe_kuehl === "#9065c9", "Eigene Farben werden gespeichert", einstellungen);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
