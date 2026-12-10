/**
 * Karte „Systemstatus“: die Einträge in ihrer Standardfolge.
 *
 * Aufruf: `node systemstatus-anordnung.mjs <panel.js>`. Die Karte wird direkt gebaut; ein Neuaufbau der
 * Seite ist hier ein neuer Aufruf von `_statuskarte`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const zustand = (entity_id, state, unit) => ({ entity_id, state, attributes: unit ? { unit_of_measurement: unit } : {} });
const ANLAGE = {
  id: "anlage-1",
  name: "Testhaus",
  status: [{ entity: "sensor.aussen", titel: "Außentemperatur", symbol: "mdi:thermometer" }],
  erzeuger: [
    { id: "aero", name: "AeroWIN", kopf: [{ entity: "sensor.wp_phase", titel: "Betriebszustand" }], zeilen: [] },
    { id: "bio", name: "BioWIN", kopf: [{ entity: "sensor.bio_phase", titel: "Betriebszustand" }], zeilen: [] },
  ],
  kennwerte: [{ entity: "sensor.anforderung", titel: "ZSP-PTS", untertitel: "Anforderung", symbol: "mdi:fire", ersatz_unter_null: "–" }],
  regelung: { zeilen: [{ entity: "sensor.sg", titel: "SG Ready", symbol: "mdi:transmission-tower" }] },
};
const ZWEITE = { ...ANLAGE, id: "anlage-2", name: "Nebenhaus" };

const element = new klasse();
const gesendet = [];
element._hass = {
  states: Object.fromEntries(
    [
      zustand("sensor.aussen", "8.8", "°C"),
      zustand("sensor.wp_phase", "Heizen"),
      zustand("sensor.bio_phase", "Standby"),
      zustand("sensor.anforderung", "55", "°C"),
      zustand("sensor.sg", "Normalbetrieb"),
    ].map((z) => [z.entity_id, z])
  ),
  callWS: async (nachricht) => (gesendet.push(nachricht), {}),
  callService: async () => {},
};
element._daten = { anlagen: [ANLAGE, ZWEITE] };
element._anlageIndex = 0;
element._bindungen = [];
element._zeichnen = () => {};
element._melden = () => {};

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const gleich = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const wahl = (ordnung) => (element._anordnung = { einstellungen: ordnung ? { status_ordnung: ordnung } : {} });
const eigene = (anlage = ANLAGE) => (element._einstellungen().status_ordnung || {})[anlage.id];
// Was die Karte zeigt, in ihrer Folge: Zeilen mit ihrem Titel, Erzeuger mit Namen, der Kopf der Regelung.
const folge = (karte) =>
  karte.children
    .filter((k) => k.className !== "kartenkopf" && k.className !== "plaketten")
    .map((k) => {
      if (k.tagName === "DETAILS") return k.querySelector(".erzeuger-name").textContent;
      if (k.className === "status-abschnitt") return "Regelung";
      return k.querySelector(".titel").textContent;
    });
const rahmen = (karte) => karte.querySelectorAll(".status-eintrag");

{
  element._anordnen = false;
  wahl();
  const karte = element._statuskarte(ANLAGE);
  pruefen(
    gleich(folge(karte), ["Außentemperatur", "AeroWIN", "BioWIN", "ZSP-PTS · Anforderung", "Regelung", "SG Ready"]),
    "Standard: Statuszeilen, Erzeuger, Leitwerte, zuletzt die Regelung",
    folge(karte)
  );
  pruefen(!karte.querySelector(".schieberahmen"), "Ohne Anordnung: kein Rahmen", null);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
