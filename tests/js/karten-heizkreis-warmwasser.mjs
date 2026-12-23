/**
 * Heizkreiskarte der Steuerung, Warmwasserkarte und Betriebsphase der Übersicht.
 *
 * Aufruf: `node karten-heizkreis-warmwasser.mjs <panel.js>`. Die Karten werden direkt gebaut.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const text = (knoten) => String((knoten && knoten.textContent) || "");

const PHASE = { phase: "sensor.phase", regeln: [{ quelle: "phase", wenn: ["Brenner gesperrt"] }] };
const thermostat = (mehr = {}) => ({ state: "heat", attributes: { current_temperature: 20.4, temperature: 20.5, ...mehr } });

const panel = (states, hilfe = { Heizkreise: "Erklärung" }) => {
  const element = new klasse();
  element._hass = { states, language: "de", locale: { language: "de", number_format: "language" } };
  element._daten = { anlagen: [{ id: "a", kesselzustand: PHASE }], sollwert_dauer: 180 };
  element._hilfe = hilfe;
  element._bindungen = [];
  return element;
};
const binden = (element) => element._bindungen.forEach((bindung) => bindung());

const KREIS = { id: "hk", titel: "Heizkreis Süd", entity: "climate.hk", betriebswahl: "select.hk" };
const heizkreis = (states, kreis = KREIS, hilfe = undefined) => {
  const element = panel(states, hilfe);
  const karte = element._heizkreisKarte(kreis);
  binden(element);
  return { karte, hinweis: karte.querySelector(".regler-dauer") };
};
const wahl = (state) => ({ state, attributes: { options: ["Standby", "Programm 1"] } });

{
  const { karte, hinweis } = heizkreis({ "climate.hk": thermostat(), "select.hk": wahl("Programm 1") });
  pruefen(text(hinweis) === "Änderung gilt 3 Stunden, danach wieder Programm 1" && !hinweis.hidden, "Heizkreis: Dauer und Rückkehr stehen am Sollwert", text(hinweis));
  pruefen(!!karte.querySelector(".kartenkopf").querySelector(".fragezeichen"), "Heizkreis: Karte mit „?“", text(karte.querySelector(".kartenkopf")));
}
{
  const { hinweis } = heizkreis({ "climate.hk": thermostat() }, { ...KREIS, betriebswahl: null });
  pruefen(text(hinweis) === "Änderung gilt 3 Stunden", "Heizkreis: ohne Betriebswahl nur die Dauer", text(hinweis));
}
{
  const laeuft = thermostat({ override_aktiv: true, override_restzeit_min: 90 });
  const { hinweis } = heizkreis({ "climate.hk": laeuft, "select.hk": wahl("Programm 1") });
  pruefen(hinweis.hidden, "Heizkreis: während einer Vorgabe steht nur die Restzeit", text(hinweis));
}
{
  const { karte } = heizkreis({ "climate.hk": thermostat() }, KREIS, {});
  pruefen(!karte.querySelector(".kartenkopf").querySelector(".fragezeichen"), "Heizkreis: abgewählte Hilfe ohne „?“", null);
}
{
  const programm = (nummer) => ({ entity: `sensor.p${nummer}`, wirkung: { entity: "select.hk", muster: `programm ${nummer}` } });
  const kreis = { ...KREIS, programm: "sensor.p1", programme: [programm(1), programm(2)] };
  const gezeigt = (betriebswahl) => {
    const stand = { state: "heizen", attributes: {} };
    const { karte } = heizkreis({ "climate.hk": thermostat(), "select.hk": wahl(betriebswahl), "sensor.p1": stand, "sensor.p2": stand }, kreis);
    return karte.querySelectorAll(".status-zeile").map((zeile) => zeile.style.display !== "none");
  };
  pruefen(gezeigt("Programm 2").join() === "false,true", "Heizkreis: Zeile folgt dem gewählten Programm", gezeigt("Programm 2"));
  pruefen(gezeigt("Standby").join() === "true,false", "Heizkreis: ohne gewähltes Programm das erste", gezeigt("Standby"));
}
{
  const element = panel({ "button.a": { state: "unknown", attributes: {} } });
  const karte = element._kesselKarte([{ entity: "button.a", titel: "Reinigung erledigt", anlagenteil: "Nord" }]);
  pruefen(text(karte.querySelector(".beschriftung")).includes("Nord"), "Kessel: gleicher Titel nennt den Kessel", text(karte));
}
{
  const element = panel({ "sensor.a": { state: "35.5", attributes: {} }, "sensor.b": { state: "11.7", attributes: {} } });
  const karte = element._warmwasserkarte(
    {
      warmwasser: [
        { entity: "sensor.a", titel: "Warmwasser Soll-Temperatur", anlagenteil: "HK2" },
        { entity: "sensor.b", titel: "Warmwasser Ist-Temperatur" },
      ],
    },
    new Set()
  );
  const [mit, ohne] = karte.querySelectorAll(".status-zeile").map((zeile) => zeile.querySelector(".titel"));
  pruefen(text(mit.querySelector("span")) === "HK2" && mit.querySelector("span").dataset.roh === "", "Warmwasser: gleicher Titel nennt den Heizkreis", text(mit));
  pruefen(!ohne.querySelector("span"), "Warmwasser: eindeutiger Titel bleibt allein", text(ohne));
}
{
  const farbe = (state, entity = "sensor.phase") => {
    const element = panel({ [entity]: { state, attributes: {} } });
    const zeile = element._statuszeile(entity, "Betriebszustand");
    binden(element);
    return zeile.querySelector(".wert").className;
  };
  pruefen(farbe("Brenner gesperrt") === "wert gesperrt", "Betriebsphase: gesperrt in der Farbe der Plakette", farbe("Brenner gesperrt"));
  pruefen(farbe("Modulation") === "wert zustand", "Betriebsphase: im Betrieb grün", farbe("Modulation"));
  pruefen(farbe("Brenner gesperrt", "sensor.andere") === "wert zustand", "Betriebsphase: nur an der Phase des Kessels", null);
}

{
  const wert = { state: "0.5", attributes: { min: -3, max: 3, step: 0.1, unit_of_measurement: "K" } };
  const zeile = ({ karte }) => karte.querySelectorAll(".status-zeile").find((z) => text(z.querySelector(".titel")).startsWith("Behaglichkeits\u00adkorrektur"));
  const kreis = { ...KREIS, dauerhaft: "number.dauerhaft", dauerhaft_hilfe: "Gilt weiter" };
  const mit = zeile(heizkreis({ "climate.hk": thermostat(), "number.dauerhaft": wert }, kreis));
  const feld = mit.querySelector("input");
  pruefen(feld.value === "0.5" && feld.min === "-3" && feld.max === "3", "Behaglichkeitskorrektur: Feld mit Wert und Grenzen der Anlage", feld.value);
  pruefen(!!mit.querySelector(".fragezeichen"), "Behaglichkeitskorrektur: Zeile mit „?“", null);
  pruefen(!zeile(heizkreis({ "climate.hk": thermostat() })), "Behaglichkeitskorrektur: ohne Einsteller keine Zeile", null);
}

{
  const SPERRE = {
    ist: "sensor.ww",
    wahl: "select.hk",
    wahl_gesperrt: ["Standby", "Absenkbetrieb"],
    art: "sensor.art",
    art_gesperrt: ["Urlaubsprogramm", "Estrich"],
    art_offen: ["WW-Ladung", "Eco / Comfort"],
  };
  const zeigen = (wahlwert, art, ww = "48.5") => {
    const element = panel({
      "climate.hk": thermostat(),
      "sensor.ww": { state: ww, attributes: {} },
      "select.hk": { state: wahlwert, attributes: {} },
      "sensor.art": { state: art, attributes: {} },
    });
    const zeile = element._heizkreiszeile({ titel: "Heizkreis Süd", entity: "climate.hk", warmwasser_sperre: SPERRE });
    const karte = element._warmwasserKarte({ ist: "sensor.ww", sperre: SPERRE });
    binden(element);
    const hinweis = karte.querySelector(".hinweis");
    return { zeile: text(zeile.querySelector(".betriebsart-klein")), hinweis: hinweis.hidden ? "" : text(hinweis) };
  };
  const absenkung = zeigen("Absenkbetrieb", "Absenkbetrieb");
  pruefen(absenkung.zeile.endsWith("Warmwasser gesperrt"), "Warmwasser gesperrt: steht am Heizkreis der Übersicht", absenkung);
  pruefen(absenkung.hinweis.startsWith("Bei „Absenkbetrieb“ lädt die Steuerung kein Warmwasser."), "Warmwasser gesperrt: die Karte nennt die Betriebswahl", absenkung);
  const urlaub = zeigen("Programm 1", "Urlaubsprogramm");
  pruefen(urlaub.hinweis.startsWith("Bei „Urlaubsprogramm“"), "Warmwasser gesperrt: Urlaubsprogramm trotz Programm 1", urlaub);
  const frei = [zeigen("Programm 1", "Absenkbetrieb"), zeigen("Standby", "WW-Ladung"), zeigen("Standby", "Standby", "unknown")];
  pruefen(frei.every((f) => !f.hinweis && !f.zeile.includes("gesperrt")), "Warmwasser frei: Nachtabsenkung im Programm, laufende Ladung, ohne Speicher", frei);
}

{
  const element = panel({});
  element._reiter = "zeitprogramme";
  const titel = text(element._raster(null, [], "Diese Anlage meldet keine Zeitprogramme.").querySelector("h2"));
  pruefen(titel === "Zeitprogramme", "Leerer Reiter: Karte trägt seinen Namen", titel);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
