/**
 * Karte „Zu tun“ im Reiter „Wartung“: welche Punkte sie nennt, in welcher Folge, und was ihre Tasten tun.
 *
 * Aufruf: `node wartung-zutun.mjs <panel.js>`. Die Karte wird direkt gebaut; die Zustände kommen als Attrappe.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();
globalThis.history = { pushState: () => {} };
await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const befund = (art, status, wert, angaben = {}, eingabe = null) => ({ art, status, wert, einheit: "d", stufe: "belastbar", angaben, eingabe, grund: null, vergleich: {} });
const stelle = (b, titel = "BioWIN") => ({ b, abschnitt: { kennung: "k", titel }, anlageId: "a", gruppe: "a|pflege|k", ort: titel });
const protokoll = (dringend) => ({ hinweis_erreicht: true, dringend });

function bauen({ pflege = [], lager = [], abruf = null, stoerung = null, admin = true, stand = {} } = {}) {
  const element = new klasse();
  element._befund = { a: stand };
  element._hass = { states: {}, user: { is_admin: admin } };
  if (stoerung) {
    element._hass.states["sensor.klartext"] = { state: stoerung, attributes: { stoerung_aktiv: true, meldungen: [{ code: 1, kind: "Fehler" }] } };
  }
  element._bindungen = [];
  element.gerufen = [];
  for (const name of ["_befundBefuellung", "_befundErledigtDruecken", "_befundFensterOeffnen", "_zeichnen"]) {
    element[name] = () => element.gerufen.push(name);
  }
  const anlage = { id: "a", wartung: { abruf }, stoerungen: [{ entity: "sensor.klartext" }] };
  const karte = element._zuTun(anlage, pflege.map((b) => stelle(b)), lager.map((b) => stelle(b)));
  const binden = () => element._bindungen.forEach((bindung) => bindung());
  binden();
  return { element, karte, binden };
}

const faelle = [];
const MIT_LISTE = { id: "a", stoerspeicher: "sensor.liste", stoerungen: [{ entity: "sensor.klartext" }] };
const gleich = (fall, ist, soll) => {
  if (JSON.stringify(ist) !== JSON.stringify(soll)) throw new Error(`${fall}: ${JSON.stringify(ist)} statt ${JSON.stringify(soll)}`);
  faelle.push(fall);
};
const text = (knoten) => String((knoten && knoten.textContent) || "");
const titel = (karte) => karte.querySelectorAll(".befund-band-titel").map(text);
const angaben = (karte) => karte.querySelectorAll(".befund-band-angabe").map(text);
const tasten = (karte) => karte.querySelectorAll(".zp-taste").map(text);
const abzeichen = (karte) => karte.querySelector(".abzeichen");

const REINIGUNG = befund("pflege_reinigung", "hinweis", 3, { rest_h: 21 });
const WARTUNG = befund("pflege_wartung", "unauffaellig", 90, { rest_h: 1690 });

{
  const { karte } = bauen({ pflege: [WARTUNG, REINIGUNG] });
  gleich("Pflege: nur Fälliges steht da", titel(karte), ["Reinigung in 3 Tagen fällig"]);
  gleich("Pflege: Gerät und Rest darunter", angaben(karte), ["BioWIN · Rest 21\u202fh"]);
  const { karte: woche } = bauen({ pflege: [befund("pflege_asche", "hinweis", -4, { zuletzt: "2026-12-01" })] });
  const liegt = bauen({ pflege: [befund("pflege_reinigung", "hinweis", 0, { rest_h: 0, notbetrieb: true, notbetrieb_in_h: 60 })] }).karte;
  gleich("Pflege: Stunden bis zum Notbetrieb", angaben(liegt), ["BioWIN · Notbetrieb in etwa 60\u202fh"]);
  const offen = bauen({ pflege: [befund("pflege_asche", "hinweis", 0, { rest_h: 0, notbetrieb: true })] }).karte;
  gleich("Pflege: Notbetrieb ohne bekannte Stunden", angaben(offen), ["BioWIN · Notbetrieb möglich"]);
  gleich("Pflege: ohne Rest der Tag der letzten", angaben(woche)[0].startsWith("BioWIN · zuletzt am "), true);
  gleich("Kopf: zählt die Punkte", [text(abzeichen(karte)), abzeichen(karte).hidden], ["1 Hinweis", false]);
}
{
  const frist = (wert) => titel(bauen({ pflege: [befund("pflege_reinigung", "hinweis", wert)] }).karte)[0];
  gleich("Pflege: Frist in Worten", [1, 0, -1, -4].map(frist), [
    "Reinigung morgen fällig",
    "Reinigung heute fällig",
    "Reinigung seit gestern fällig",
    "Reinigung seit 4 Tagen fällig",
  ]);
}
{
  const { karte } = bauen({ pflege: [WARTUNG, befund("pflege_hauptreinigung", "unauffaellig", 40, { rest_h: 500 })] });
  gleich("Leer: nennt die nächste Pflege", [titel(karte), angaben(karte), abzeichen(karte).hidden], [["Nichts zu tun"], ["Nächste Pflege: Hauptreinigung in 40 Tagen"], true]);
  const { karte: rest } = bauen({ pflege: [befund("pflege_reinigung", "sammelt", null, { rest_h: 248 })] });
  gleich("Leer: ohne Termin der Rest", angaben(rest), ["Nächste Pflege: Reinigung, Rest 248\u202fh"]);
  gleich("Leer: am Tag davor „morgen“", angaben(bauen({ pflege: [befund("pflege_asche", "unauffaellig", 1)] }).karte)[0].endsWith(" morgen"), true);
  const ohneDatum = bauen({ pflege: [{ ...befund("pflege_asche", "braucht_daten", null), grund: "zuletzt" }] }).karte;
  gleich("Leer: ohne Datum kein Grün", [titel(ohneDatum), ohneDatum.querySelectorAll(".st-unauffaellig").length], [["Datum der letzten Pflege fehlt"], 0]);
  const gemischt = bauen({ pflege: [WARTUNG, { ...befund("pflege_asche", "braucht_daten", null), grund: "zuletzt" }] }).karte;
  gleich("Leer: nennt neben dem nächsten Termin das fehlende Datum", angaben(gemischt)[1], "Datum fehlt: Asche entleeren");
  gleich("Ohne Pflege, Vorrat und Anlass keine Karte", bauen().karte, null);
}
{
  const quelle = befund("pflege_reinigung", "hinweis", 2, { rest_h: 10 }, { art: "datum", entity: "date.q", erledigt: "button.q" });
  const vorrat = befund("brennstoff", "hinweis", 5, { bestand: 0.4, einheit: "t", datum: "2099-01-01" }, { art: "vorrat", entity: "number.v" });
  const { element, karte } = bauen({ pflege: [REINIGUNG, quelle], lager: [vorrat] });
  gleich("Tasten: je nach Punkt", tasten(karte), ["Reinigung erledigt", "Ansehen", "Lieferung eintragen"]);
  karte.querySelectorAll(".zp-taste").forEach((taste) => taste.ausloesen("click"));
  gleich("Tasten: öffnen die vorhandenen Fenster", element.gerufen, ["_befundErledigtDruecken", "_befundFensterOeffnen", "_befundBefuellung"]);
  gleich("Vorrat: Reichweite im Titel", titel(karte)[2], "Der Vorrat im Lager reicht noch 5 Tage");
  const leer = bauen({ lager: [befund("brennstoff", "hinweis", 0, { bestand: 0, einheit: "t", leer: true })] });
  gleich("Vorrat: aufgebraucht", titel(leer.karte), ["Der Vorrat im Lager ist rechnerisch aufgebraucht"]);
}
{
  const { element, karte, binden } = bauen({ pflege: [WARTUNG], stoerung: "Verkleidungstür offen" });
  gleich("Meldung: steht statt „Nichts zu tun“", [titel(karte), angaben(karte)], [["Fehler-Meldung anliegend"], ["Verkleidungstür offen"]]);
  const zeile = karte.querySelector(".zutun-zeile");
  binden();
  gleich("Unverändert: die Zeile bleibt stehen", karte.querySelector(".zutun-zeile") === zeile, true);
  karte.querySelector(".zp-taste").ausloesen("click");
  gleich("Meldung: Taste führt zur Übersicht", [element._reiter, element.gerufen], ["uebersicht", ["_zeichnen"]]);
  element._hass.states["sensor.klartext"] = { state: "Keine", attributes: { stoerung_aktiv: false } };
  binden();
  gleich("Meldung: verschwindet, sobald sie behoben ist", titel(karte), ["Nichts zu tun"]);
}
{
  const { element } = bauen({ stoerung: "Zündung" });
  const taste = (anordnung, anlage = MIT_LISTE) => {
    element._anordnung = anordnung;
    return element._zuTunMeldung(anlage)[0].taste;
  };
  const weg = (...args) => (taste(...args) || {}).text;
  const versteckt = { einstellungen: { reiter_versteckt: ["uebersicht"] } };
  gleich("Meldung: ohne sichtbare Übersicht öffnet die Taste die Liste", [
    weg({}), weg(versteckt), weg({ uebersicht: { versteckt: ["a|stoerungen"] } }), weg(versteckt, { ...MIT_LISTE, stoerspeicher: null }),
  ], ["Zur Übersicht", "Meldungsliste öffnen", "Meldungsliste öffnen", undefined]);
  element._stoerspeicherFenster = (anlage) => element.gerufen.push(anlage.id);
  element._zuTunAusfuehren({ taste: taste(versteckt) });
  gleich("Meldung: das Fenster der Anlage", element.gerufen.at(-1), "a");
}
{
  const abruf = { touch: true, protokoll: protokoll(true), modbus: { ausfall: true } };
  const { karte } = bauen({ pflege: [REINIGUNG], abruf });
  gleich("Abruf: dringender Neustart zuerst, Ausfall von Modbus dabei", titel(karte), ["Neustart dringend", "Modbus TCP antwortet nicht", "Reinigung in 3 Tagen fällig"]);
  gleich("Abruf: Dringendes färbt den Kopf", ["alarm", "fehler"].map((art) => abzeichen(karte).classList.contains(art)), [true, false]);
  gleich("Abruf: Weg zu den Reparaturen", karte.querySelector(".ab-link").href, "/config/repairs");
  gleich("Abruf: ohne Administrator kein Weg", bauen({ abruf, admin: false }).karte.querySelector(".ab-link"), null);
}
{
  const zufuehrung = [{ geraet: "BioWIN", von: "20:00", bis: "08:45", reicht_h: 10 }];
  const { karte } = bauen({ pflege: [WARTUNG], stand: { zufuehrung } });
  gleich("Zuführung: zu lange Sperrzeit", [titel(karte), angaben(karte), tasten(karte)], [
    ["Zuführung länger gesperrt, als eine Füllung reicht"],
    ["BioWIN · gesperrt von 20:00 bis 08:45 Uhr · eine Füllung reicht bei Nennleistung 10 Stunden"],
    [],
  ]);
}
{
  const { element } = bauen();
  const karte = (meldungen) => {
    element._befund = { a: { meldungen } };
    return element._wartungMeldungen({ id: "a" });
  };
  const zeile = (code, text, anzahl, verbindung = false) => ({ code, text, anzahl, zuletzt: "2026-12-19", verbindung });
  const voll = karte({ seit: null, zeilen: [zeile("FE 346", "Verkleidungstür offen", 3), zeile("AL 187", "Keine Kommunikation", 1, true)] });
  gleich("Meldungen: Zahl je Störung", voll.querySelectorAll(".wert").map(text), ["3-mal", "1-mal"]);
  gleich("Meldungen: Verbindung mit eigenem Namen", voll.querySelectorAll(".stoerspeicher-text").map(text), ["Verkleidungstür offen", "Verbindung Bediengerät"]);
  gleich("Meldungen: ohne Störung eine Zeile", karte({ seit: null, zeilen: [] }).querySelectorAll(".stoerspeicher-herkunft").map(text), ["Keine Störung in den letzten 12 Monaten"]);
  gleich("Meldungen: ohne Zählung und Liste keine Karte", karte(null), null);
  const nurListe = element._wartungMeldungen({ id: "a", stoerspeicher: "sensor.stoerspeicher" });
  gleich("Meldungen: ohne Zählung der Weg zur Liste", nurListe.querySelectorAll(".befund-sprung").map(text), ["Meldungsliste öffnen"]);
}

console.log(JSON.stringify({ faelle }));
