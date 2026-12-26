/**
 * Modus- und Stilwahl der Automatik: „gewählt“ ist die Wahl des Nutzers, „gilt“ der wirksame Modus.
 *
 * Aufruf: `node automatik-gilt.mjs <panel.js>`. Geprüft werden `aria-pressed` und die Klasse `gilt` je Taste.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const element = new klasse();
element._hass = { states: {}, callWS: async () => ({}) };
element._anordnung = { einstellungen: {} };
element._zeichnen = () => {};
element._melden = () => {};

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const kreis = (konfig = {}, extra = {}) => ({
  heizkreis: "hk",
  name: "Heizkreis Süd",
  konfig: { aktiv: true, modus: "schalten", ausrichtung: "eco", ...konfig },
  zustand: "programm",
  begruendung: "",
  kern: {},
  entitaeten: {},
  ...extra,
});
const MODI = ["aus", "beobachten", "empfehlen", "schalten"];
const STILE = ["eco", "ausgewogen", "komfort"];
/** Je Segment der Schlüssel der gewählten und der geltenden Taste; `null`, wenn keine. */
const lesen = (k) => {
  const [modus, stil] = element._automatikSteuerzeile(k, true).querySelectorAll(".automatik-segment");
  const auswerten = (segment, schluessel) => {
    const tasten = segment.querySelectorAll("button");
    const finde = (treffer) => {
      const stelle = tasten.findIndex(treffer);
      return stelle < 0 ? null : schluessel[stelle];
    };
    return {
      gewaehlt: finde((t) => t.getAttribute("aria-pressed") === "true"),
      gilt: finde((t) => t.classList.contains("gilt")),
      punkte: tasten.filter((t) => t.querySelector(".automatik-punkt-gilt")).length,
    };
  };
  return { modus: auswerten(modus, MODI), stil: auswerten(stil, STILE) };
};

{
  const { modus, stil } = lesen(kreis());
  pruefen(modus.gewaehlt === "schalten" && modus.gilt === "schalten" && modus.punkte === 1, "Gilt: ohne Messung gilt der gewählte Modus", modus);
  pruefen(stil.gewaehlt === "eco" && stil.gilt === "eco" && stil.punkte === 1, "Gilt: der gewählte Stil gilt", stil);
}
{
  const { modus, stil } = lesen(kreis({ messung: true }, { messblock: "haette" }));
  pruefen(modus.gewaehlt === "schalten" && modus.gilt === "beobachten", "Gilt: in einer Rechenwoche gilt „Beobachten“", modus);
  pruefen(stil.gilt === "eco", "Gilt: in einer Rechenwoche gilt der Stil weiter", stil);
}
{
  const { modus } = lesen(kreis({ messung: true }, { messblock: "schreibt" }));
  pruefen(modus.gilt === "schalten", "Gilt: in einer Schreibwoche gilt der gewählte Modus", modus);
}
{
  const { modus, stil } = lesen(kreis({}, { zustand: "pausiert" }));
  pruefen(modus.gewaehlt === "schalten" && modus.gilt === null && modus.punkte === 0, "Gilt: pausiert gilt kein Modus", modus);
  pruefen(stil.gewaehlt === "eco" && stil.gilt === null && stil.punkte === 0, "Gilt: pausiert gilt kein Stil", stil);
}
{
  const { modus, stil } = lesen(kreis({}, { zustand: "fenster" }));
  pruefen(modus.gilt === null && modus.punkte === 0, "Gilt: offenes Fenster gilt kein Modus", modus);
  pruefen(stil.gilt === null && stil.punkte === 0, "Gilt: offenes Fenster gilt kein Stil", stil);
}
{
  const { modus, stil } = lesen(kreis({ messung: true }, { zustand: "sicherheit", messblock: "haette" }));
  pruefen(modus.gilt === null && modus.punkte === 0, "Gilt: bei einer Störung gilt kein Modus", modus);
  pruefen(stil.gilt === null && stil.punkte === 0, "Gilt: bei einer Störung gilt kein Stil", stil);
}
{
  const { modus, stil } = lesen(kreis({ messung: true }, { zustand: "sonnentag", nicht_geschrieben: { grund: "ohne_antwort", ab: null }, messblock: "haette" }));
  pruefen(modus.gilt === null && modus.punkte === 0, "Gilt: nicht geschrieben gilt kein Modus", modus);
  pruefen(stil.gilt === null && stil.punkte === 0, "Gilt: nicht geschrieben gilt kein Stil", stil);
}
{
  const { modus, stil } = lesen(kreis({ aktiv: false }, { zustand: "pausiert" }));
  pruefen(modus.gewaehlt === "aus" && modus.gilt === "aus", "Gilt: ausgeschaltet und pausiert gilt „Aus“", modus);
  pruefen(stil.gilt === null, "Gilt: ausgeschaltet und pausiert gilt kein Stil", stil);
}
{
  const { modus, stil } = lesen(kreis({ aktiv: false }));
  pruefen(modus.gewaehlt === "aus" && modus.gilt === "aus", "Gilt: ausgeschaltet gilt „Aus“", modus);
  pruefen(stil.gewaehlt === "eco" && stil.gilt === null, "Gilt: ausgeschaltet gilt kein Stil", stil);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
