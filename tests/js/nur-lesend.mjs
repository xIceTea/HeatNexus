/**
 * Eine Anlage hinter der LON-Bridge: Werte statt Regler, und die Ursache eines Ausfalls im Klartext.
 *
 * Aufruf: `node nur-lesend.mjs <panel.js>`; gibt je Lage die Bedienelemente und Texte als JSON aus.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

browserAttrappe();
await import(pathToFileURL(process.argv[2]).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const BLOECKE = [{ days: [0, 1, 2, 3, 4, 5, 6], points: [{ time: "06:00", value: 21 }, { time: "22:00", value: 16 }] }];
const anlage = (nurLesend, korrektur = false) => ({
  id: "a",
  name: "Haus",
  nur_lesend: nurLesend,
  korrektur_stellbar: korrektur,
  anlagenzustand: "sensor.zustand",
  heizkreise: [{ entity: "climate.hk", titel: "Kreis" }],
  steuerung: {
    heizkreise: [{
      entity: "climate.hk", titel: "Kreis", betriebswahl: "select.wahl", dauerhaft: "number.korrektur",
      uebersteuerung_temperatur: "number.grad", uebersteuerung_dauer: "number.dauer",
    }],
    warmwasser: { ist: "sensor.ww", hysterese: "number.hysterese", taste: { entity: "switch.laden", titel: "Warmwasser laden", frage: "?" } },
    warmwasser_weitere: [],
    kessel: [{ entity: "select.kessel", titel: "Betriebswahl" }],
  },
  zeitprogramme: [{
    entity: "sensor.programm", titel: "Programm 1", teil: "Kreis", anlagenteil: "Kreis", nur_lesend: nurLesend,
    wirkung: { entity: "select.wahl", ziel: "Heizprogramm 1", optionen: ["Heizprogramm 1"] },
  }],
});
const ZUSTAENDE = {
  "climate.hk": { state: "heat", attributes: { temperature: 21, current_temperature: 20, target_temp_step: 0.5 } },
  "select.wahl": { state: "Absenkbetrieb", attributes: { options: ["Absenkbetrieb", "Heizprogramm 1"] } },
  "select.kessel": { state: "Auto", attributes: { options: ["Aus", "Auto"] } },
  "number.korrektur": { state: "1", attributes: { unit_of_measurement: "K", min: -3, max: 3, step: 0.5 } },
  "number.hysterese": { state: "5", attributes: { unit_of_measurement: "K", min: 1, max: 9, step: 1 } },
  "sensor.ww": { state: "46", attributes: { unit_of_measurement: "°C" } },
  "switch.laden": { state: "off", attributes: {} },
  "sensor.programm": { state: "x", attributes: { blocks: BLOECKE } },
};

const element = (nurLesend, grund, korrektur) => {
  const panel = new klasse();
  const zustand = grund ? { state: "nicht_erreichbar", attributes: { grund } } : { state: "in_ordnung", attributes: {} };
  panel._hass = { language: "de", locale: { language: "de" }, states: { ...ZUSTAENDE, "sensor.zustand": zustand }, entities: {} };
  panel._daten = { anlagen: [anlage(nurLesend, korrektur)], uebersteuerung: {} };
  panel._anordnung = { einstellungen: {} };
  panel._bindungen = [];
  return panel;
};
const alle = (knoten) => [knoten, ...(knoten.children || []).flatMap(alle)];
const reiter = (name, nurLesend, korrektur) => {
  const panel = element(nurLesend, undefined, korrektur);
  panel._reiter = name;
  const karten = panel._reiterKarten(panel._daten.anlagen[0]).karten.filter((karte) => karte.knoten);
  panel._bindungen.forEach((binden) => binden());
  const knoten = karten.flatMap((karte) => alle(karte.knoten));
  const bedienung = knoten.filter((k) => ["BUTTON", "SELECT", "INPUT"].includes(String(k.tagName).toUpperCase()) && !String(k.className).includes("hilfe"));
  const eingaben = knoten.filter((k) => String(k.tagName).toUpperCase() === "INPUT").map((k) => k.getAttribute("aria-label"));
  return { eingaben, ids: karten.map((karte) => karte.id), bedienung: bedienung.length, text: karten.map((karte) => karte.knoten.textContent).join(" | ") };
};

const ergebnis = { ausfall: {} };
{
  // Eine selbst gewählte Reihenfolge und das Anordnen lassen die Zeile oben stehen.
  const panel = element(true);
  panel._reiter = "steuerung";
  panel._reiterAnordnung = () => ({ ordnung: ["a|kessel", "a|nur-lesend", "a|warmwasser"] });
  panel._anordnen = true;
  const [erste] = panel._inhalt(panel._daten.anlagen[0]).children;
  ergebnis.oben = { klasse: String(erste.className), griffe: erste.querySelectorAll("button").length };
}
{
  // Das laufende Programm rückt nach vorn, aber nie vor die Zeile.
  const panel = element(true);
  panel._reiter = "zeitprogramme";
  panel._hass.states = { ...panel._hass.states, "select.wahl": { state: "Heizprogramm 1", attributes: { options: ["Heizprogramm 1"] } } };
  const [programm] = panel._daten.anlagen[0].zeitprogramme;
  panel._daten.anlagen[0].zeitprogramme = [
    { ...programm, teil: "Ruhend", anlagenteil: "Ruhend", wirkung: { ...programm.wirkung, muster: "programm 2" } },
    { ...programm, wirkung: { ...programm.wirkung, muster: "programm 1" } },
  ];
  const raster = panel._inhalt(panel._daten.anlagen[0]);
  panel._bindungen.forEach((binden) => binden());
  ergebnis.laufend = raster.children.map((karte) => (String(karte.className).includes("nur-lesend") ? "zeile" : karte.dataset.kartenkennung));
}
for (const name of ["steuerung", "zeitprogramme", "automatik"]) ergebnis[name] = { lesend: reiter(name, true), bedienbar: reiter(name, false) };
ergebnis.korrektur = reiter("steuerung", true, true);
for (const grund of ["lon_sender_aus", "lon_abgelehnt", "lon_keine_antwort", "anmeldung"]) {
  const panel = element(true, grund);
  const ausfall = panel._ausfall(panel._daten.anlagen[0]);
  const link = panel._bridgeLink({ ...panel._daten.anlagen[0], bridge_seite: "http://bridge.test" });
  panel._bindungen.forEach((binden) => binden());
  panel._hass.user = { is_admin: true };
  const [zeile] = panel._zuTunAusfall({ ...panel._daten.anlagen[0], bridge_seite: "http://bridge.test" });
  const ziele = alle(panel._zuTunZeile(zeile)).map((k) => k.href).filter(Boolean);
  ergebnis.wege = { ...ergebnis.wege, [grund]: ziele };
  ergebnis.link = { ...ergebnis.link, [grund]: !link.hidden };
  ergebnis.ausfall[grund] = [panel._ausfallTitel(ausfall, "Sonst"), panel._ausfallSatz(ausfall, "Seit {zeit}", "Ohne")];
}
console.log(JSON.stringify(ergebnis));
